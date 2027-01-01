"""Verifica indipendente delle previsioni con candele BTCUSDT chiuse, in UTC."""
from datetime import datetime, timedelta, UTC, date
from zoneinfo import ZoneInfo
from statistics import mean

ORIZZONTI = (1, 2, 7, 14, 21)
URL = 'https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1m'


def scadute(r, ora):
    def festivo(d):
        # Festività ordinarie NYSE, inclusi i giorni di osservanza.
        y = d.year
        for m, g in [(1, 1), (6, 19), (7, 4), (12, 25)]:
            f = date(y, m, g)
            if f.weekday() == 6:
                f += timedelta(days=1)
            elif f.weekday() == 5 and m != 1:
                f -= timedelta(days=1)
            if f == d:
                return True
        if d.weekday() == 0:
            return ((d.month in (1, 2) and 15 <= d.day <= 21)
                    or (d.month == 5 and d.day >= 25) or (d.month == 9 and d.day <= 7))
        if d.month == 11 and d.weekday() == 3 and 22 <= d.day <= 28:
            return True
        # Venerdì santo (Pasqua gregoriana, anni 1900-2099).
        a = y % 19
        b = (19*a + 24) % 30
        c = (2*(y%4) + 4*(y%7) + 6*b + 5) % 7
        return d == date(y, 3, 20) + timedelta(days=b+c-(7 if c == 6 and (b == 29 or b == 28 and a > 10) else 0))

    ny = ora.astimezone(ZoneInfo('America/New_York'))
    seduta = ny.date() - timedelta(days=int(ny.hour < 16))
    while seduta.weekday() >= 5 or festivo(seduta):
        seduta -= timedelta(days=1)
    vecchie = []
    for g in r['groups']:
        nome = g['name']
        if nome in ('ETF americani', 'Borsa americana'):
            limite = seduta
        else:
            limite = ora.date() - timedelta(days=1)
        if not g.get('at') or g['at'][:10] < limite.isoformat():
            vecchie.append(nome)
    return vecchie


def previsione(r, ora, checks):
    vecchie = scadute(r, ora)
    segnali = {}
    for g in r['groups']:
        if g['name'] in vecchie:
            continue
        for row in g['rows']:
            if len(row) < 4 or row[3] not in ('up', 'down') or row[0] == 'Prezzo medio del mercato':
                continue
            segnali[g['name'] + ': ' + row[0]] = 1 if row[3] == 'up' else -1
    pesi = {}
    for nome in segnali:
        voti = [c['segnali'][nome] for c in checks if nome in c.get('segnali', {})]
        # I primi 30 casi servono da avvio. Poi il peso varia gradualmente.
        n = len(voti)
        pesi[nome] = 1 + max(0, n-30)/(n+100) * (2*mean(voti)-1) if n else 1
    indice = sum(pesi[k]*v for k, v in segnali.items()) / (sum(pesi.values()) or 1)
    direzione = 'rialzo' if indice > .15 else 'ribasso' if indice < -.15 else 'laterale'
    return dict(segnali=segnali, direzione=direzione if segnali else None, vecchie=vecchie)


def candele(get, fine, minuti):
    inizio = int(fine.timestamp())*1000 - minuti*60000
    righe = []
    for i in range(0, minuti, 720):
        start = inizio + i*60000
        n = min(720, minuti-i)
        blocco = get(f'{URL}&startTime={start}&endTime={start+n*60000-1}&limit={n}')
        if len(blocco) != n or any(x[0] != start+j*60000 for j,x in enumerate(blocco)):
            raise ValueError('serie Binance incompleta')
        righe.extend(blocco)
    return righe


def annota_esito(esito, previsione):
    """Descrive lo scarto osservato senza attribuire una causa al movimento."""
    prevista = esito.get('prevista')
    reale = esito.get('reale')
    if not reale:
        return
    if not prevista:
        tipo = 'dato mancante'
        testo = 'Direzione assente al momento del report.'
    elif prevista == reale:
        tipo = 'giusta'
        testo = f'Direzione confermata ({reale}).'
    else:
        tipo = 'da verificare'
        testo = f'Previsto {prevista}, osservato {reale}.'
    if previsione.get('p0') and esito.get('actual'):
        variazione = 100 * (esito['actual'] / previsione['p0'] - 1)
        testo += f' Variazione a 24 ore {variazione:+.2f}%.'
    if previsione.get('vecchie'):
        testo += ' Gruppi esclusi per dati scaduti: ' + ', '.join(previsione['vecchie']) + '.'
    esito.setdefault('tipo', tipo)
    esito.setdefault('perche', testo)


def verifica(data, ora, get):
    fatti = {(c['at'], c['h']) for c in data['checks']}
    from strategia import pubblicata
    pubblicate = {p['at']: p for p in data['items'] if pubblicata(p)}
    for esito in data['checks']:
        if esito['h'] == 1 and esito['at'] in pubblicate and ('tipo' not in esito or 'perche' not in esito):
            annota_esito(esito, pubblicate[esito['at']])
    for p in data['items']:
        if not pubblicata(p):
            continue
        for h in map(int, p['scadenze']):
            fine = datetime.fromisoformat(p['scadenze'][str(h)])
            if fine > ora or (p['at'], h) in fatti:
                continue
            try:
                k = candele(get, fine, 1440 if h == 1 else 1)
                prezzo = float(k[-1][4])
                b = p['band'][h] if h in ORIZZONTI else p['analisi']['fasce'][str(h)]
                esito = dict(at=p['at'], fine=fine.isoformat(), h=h, actual=prezzo,
                             in50=b[1] <= prezzo <= b[3], in90=b[0] <= prezzo <= b[4])
                if h == 1:
                    minimo = min(float(x[3]) for x in k)
                    massimo = max(float(x[2]) for x in k)
                    ch = round(100*(prezzo/p['p0']-1), 8)
                    reale = 'rialzo' if ch > 1 else 'ribasso' if ch < -1 else 'laterale'
                    esito.update(prevista=p['direzione'], reale=reale, minimo=minimo, massimo=massimo,
                                 estremi=b[0] <= minimo and massimo <= b[4],
                                 segnali={k: (v > 0) == (ch > 0) for k,v in p['segnali'].items() if abs(ch)>1})
                    annota_esito(esito, p)
                data['checks'].append(esito)
            except Exception as errore:
                print('Verifica rinviata', p['at'], h, type(errore).__name__)
