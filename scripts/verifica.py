"""Proiezioni e archivio delle verifiche UTC."""
import rischio
import arbitro, strategia
from datetime import datetime, UTC
import json, math, os, random
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'previsioni.json')
QS = (.05, .25, .5, .75, .95)
HORIZONS = arbitro.ORIZZONTI
# Base: volatilità attesa di Deribit (DVOL). Verificato sullo storico dal 2023 (circa 715 casi per orizzonte):
# di quanto va allargata (o stretta) la fascia esterna perché contenga davvero 9 casi su 10, e quella interna perché ne contenga metà.
# Le code di Bitcoin sono più pesanti del centro: fuori si allarga, dentro si stringe.
K90_0 = {'1': .97, '7': .96, '14': 1.08, '21': 1.24}
K50_0 = {'1': 1.07, '7': .88, '14': .86, '21': .82}

def k_at(kh, d):
    hs = HORIZONS if "2" in kh else (1, 7, 14, 21)
    if d <= 1: return kh['1']
    for a, b in zip(hs, hs[1:]):
        if d <= b: return kh[str(a)] + (kh[str(b)]-kh[str(a)])*(d-a)/(b-a)
    return kh['21']

def widen(band, k90, k50):
    out = []
    for d, row in enumerate(band):
        m, ks = row[2], (k_at(k90, d), k_at(k50, d), 1, k_at(k50, d), k_at(k90, d))
        out.append([round(m*math.exp(k*math.log(x/m))) if x > 0 and m > 0 else x for x, k in zip(row, ks)])
    return out

def returns(hist, since='2022-01-01'):
    h = [p for d, p in hist if d >= since]
    return [math.log(h[i]/h[i-1]) for i in range(1, len(h))]

def project(hist, p0, sig, days=21, n=4000, seed=1, prezzi24=None):
    r = returns(hist); m = sum(r)/len(r); sd = math.sqrt(sum((x-m)**2 for x in r)/len(r)); z = [(x-m)/sd for x in r]
    rnd = random.Random(seed); cols = [[] for _ in range(days+1)]
    for _ in range(n):
        lp, d = 0.0, 1; cols[0].append(p0)
        while d <= days:
            s = rnd.randrange(len(z)-3)
            for b in range(3):
                if d > days: break
                lp += z[s+b]*sig - sig*sig/2; cols[d].append(p0*math.exp(lp)); d += 1
    out = []
    if prezzi24 is not None:
        prezzi24.extend(cols[1])
    for c in cols:
        c.sort(); out.append([round(c[min(len(c)-1, int(q*len(c)))]) for q in QS])
    return out

def realized_sig(hist, n=30):
    r = returns(hist)[-n:]; return math.sqrt(sum(x*x for x in r)/len(r))

def segna_pubblicata(at, eventi=()):
    """Dopo l'invio nel canale: solo le previsioni pubblicate entrano nelle verifiche e nei punteggi."""
    data = load()
    for x in data.get('items', []):
        if x['at'] == at:
            x['pubblicata'] = True
            x['eventi_ema'] = list(eventi)
    with open(FILE + '.tmp', 'w') as f:
        json.dump(data, f, separators=(',', ':'))
    os.replace(FILE + '.tmp', FILE)

def load():
    if os.path.exists(FILE): return json.load(open(FILE))
    return {'k90': dict(K90_0), 'k50': dict(K50_0), 'items': [], 'checks': []}

# Ritocchi automatici sospesi il 23/12/2026 (Punto 9): con controlli sovrapposti una fascia giusta si spostava da sola.
# La copertura si continua a misurare. Per riattivarli serve la procedura a lotti separati.
RITOCCHI = False

def calibrate(data):
    """Ritocca le due fasce di ogni orizzonte al massimo una volta al giorno, guardando gli ultimi 60 controlli."""
    k90 = data.setdefault('k90', dict(K90_0)); k50 = data.setdefault('k50', dict(K50_0)); out = {}
    for h in HORIZONS:
        rec = [c for c in data['checks'] if c['h'] == h][-60:]
        if len(rec) < 30: continue
        c90 = sum(c['in90'] for c in rec)/len(rec); c50 = sum(c['in50'] for c in rec)/len(rec); out[h] = {'n': len(rec), 'cov90': round(c90, 3), 'cov50': round(c50, 3)}
        if not RITOCCHI: continue
        if data.setdefault("ultimo_controllo", {}).get(str(h)) != rec[-1]["fine"] and data.get("calibrated") != date.today().isoformat():
            data["ultimo_controllo"][str(h)] = rec[-1]["fine"]
            h_ = str(h)
            k90[h_] = round(min(2.0, max(.7, k90[h_]*(1.04 if c90 < .85 else .97 if c90 > .95 else 1))), 3)
            k50[h_] = round(min(2.0, max(.5, k50[h_]*(1.04 if c50 < .42 else .97 if c50 > .58 else 1))), 3)
    data['calibrated'] = date.today().isoformat()
    return out or None

def num(x, d=0, sign=False):
    t = f'{abs(x):,.{d}f}'.replace(',', '_').replace('.', ',').replace('_', '.')
    return (('+' if x > 0 else '−' if x < 0 else '') if sign else ('−' if x < 0 else '')) + t

def fmt(n): return num(n) + ' $'

def review(data, ohlc, oi_hist, fund_now, events):
    """Racconta cosa è successo dall'ultima proiezione di ieri: dentro o fuori il ventaglio e perché, solo con dati misurati."""
    if not ohlc or len(ohlc) < 2: return []
    y = ohlc[-2]
    out = []
    mv = 100*(y['c']/y['o']-1); rg = 100*(y['h']/y['l']-1)
    out.append(f'Nella giornata il prezzo è andato da {fmt(y["o"])} a {fmt(y["c"])} ({num(mv, 1, True)}%), con un massimo di {fmt(y["h"])} e un minimo di {fmt(y["l"])}: escursione del {num(rg, 1)}%.')
    ks = sorted(oi_hist)
    if len(ks) >= 2:
        o0, o1 = oi_hist[ks[-2]], oi_hist[ks[-1]]; dc = 100*(o1/o0-1)
        why = ''
        if dc <= -3 and abs(mv) >= 2: why = ' Calo forte delle posizioni insieme a un movimento ampio: con buona probabilità ci sono state chiusure forzate (liquidazioni) ' + ('dei long.' if mv < 0 else 'degli short.')
        elif dc >= 3: why = ' Sono entrate molte posizioni nuove con la leva: ' + ('scommesse al rialzo.' if mv > 0 else 'scommesse al ribasso.')
        out.append(f'Posizioni aperte su Hyperliquid: da {num(o0)} a {num(o1)} BTC ({num(dc, 1, True)}%).' + why)
    if 'fund' in data and fund_now is not None:
        f0 = data['fund']; out.append(f'Funding all’ora: da {num(100*f0, 4)}% a {num(100*fund_now, 4)}%.' + (' Ha cambiato segno.' if (f0 < 0) != (fund_now < 0) else ''))
    ev = [e['why'] for e in events if e.get('update_at', '')[:10] == y['d']]
    if ev: out.append('Ieri c’era: ' + ', '.join(ev) + '.')
    return out

def gate(get):
    """Liquidazioni e conti long/short dell'ultimo giorno da Gate.io (perpetuo BTC_USDT), ora per ora."""
    g = get('https://api.gateio.ws/api/v4/futures/usdt/contract_stats?contract=BTC_USDT&interval=1h&limit=24')
    lo = sum(float(x.get('long_liq_usd_new', x.get('long_liq_usd', 0))) for x in g); sh = sum(float(x.get('short_liq_usd_new', x.get('short_liq_usd', 0))) for x in g)
    return {'long_liq': round(lo), 'short_liq': round(sh), 'lsr': round(float(g[-1]['lsr_account']), 3)}

def update(hist, ohlc, p0, dvol, oi_hist, fund, events, today, gt, lm, report, get, salva=True, turno=None):
    data = load()
    if data.get('version') != 2:
        data = dict(version=2, archivio_precedente=data, items=[], checks=[],
                    k90=dict(K90_0), k50=dict(K50_0))
        for key in ('k50', 'k90'):
            data[key]['2'] = k_at(data[key], 2)
    arbitro.verifica(data, datetime.now(UTC), get)
    data['checks'].sort(key=lambda c: c['fine'])
    stats = calibrate(data)
    ora = datetime.now(UTC).replace(second=0, microsecond=0)
    if turno:
        p0 = float(arbitro.candele(get, ora, 1)[0][4])
        if not math.isfinite(p0) or p0 <= 0:
            raise ValueError('Prezzo Binance non valido')
    today = ora.date().isoformat()
    hist = [(d,p) for d,p in hist if d < today]
    sig = dvol/100/math.sqrt(365) if dvol else realized_sig(hist)
    import diario
    prezzi24 = []
    band = widen(project(hist, p0, sig, seed=int(p0), prezzi24=prezzi24), data['k90'], data['k50'])
    # I nuovi orizzonti restano senza coefficienti fino alla validazione.
    lungo = project(hist, p0, sig, days=90, seed=int(p0))
    analisi = strategia.esperimento(hist, prezzi24, p0, sig, dvol, ohlc, today)
    analisi['fasce'] = {'30': lungo[30], '90': lungo[90]}
    rev = review(data, ohlc, oi_hist, fund, events)
    if gt:
        tot = gt['long_liq'] + gt['short_liq']; mil = lambda x: f'{x/1e6:.1f} milioni $'.replace('.', ',') if x >= 1e6 else f'{x/1e3:.0f} mila $'
        if tot: rev.append(f"Liquidazioni nelle ultime 24 ore su Gate.io: {mil(gt['long_liq'])} di long e {mil(gt['short_liq'])} di short" + (': hanno pagato soprattutto i long.' if gt['long_liq'] > 2.3*gt['short_liq'] else ': hanno pagato soprattutto gli short.' if gt['short_liq'] > 2.3*gt['long_liq'] else '.'))
        old = [d for d in sorted(data.get('crowd', {})) if d < today]; prev = data['crowd'][old[-1]] if old else None
        if prev is not None: rev.append(f"Conti long ogni conto short (Gate.io): ieri {num(prev, 2)}, oggi {num(gt['lsr'], 2)}.")
        data.setdefault('crowd', {})[today] = gt['lsr']; data['crowd'] = dict(sorted(data['crowd'].items())[-90:])
    old_map = data.get('map')
    if old_map and ohlc and len(ohlc) >= 2 and (old_map.get('at') or '')[:10] < today:
        y = ohlc[-2]
        for side, key, hit in (('long', 'bigLong', lambda l: y['l'] <= l[1]), ('short', 'bigShort', lambda l: y['h'] >= l[0])):
            l = old_map.get(key)
            if l: rev.append(f"Ieri il gruppo più grande di {side} da liquidare su Hyperliquid era fra {fmt(l[0])} e {fmt(l[1])} ({num(l[2] if side == 'long' else l[3])} BTC fra i conti letti): il prezzo " + ('ci è arrivato.' if hit(l) else 'non ci è arrivato.'))
    if lm: data['map'] = {k: lm.get(k) for k in ('at', 'price', 'bigLong', 'bigShort', 'longBelow', 'shortAbove')}
    at = ora.isoformat()
    nuova = dict(analisi=analisi, at=at, turno=turno, quote=diario.percentuali(prezzi24, p0), date=ora.date().isoformat(), p0=p0, sig=sig, band=band,
                 scadenze={str(h): (ora+timedelta(days=h)).isoformat() for h in (*HORIZONS, 30, 90)},
                 **arbitro.previsione(report, ora, data['checks']))
    if not data['items'] or data['items'][-1]['at'] != at:
        data['items'].append(nuova)
    corrente = data['items'][-1]
    turni = [x for x in data['items'] if x.get('turno') in ('mattina', 'sera') and (strategia.pubblicata(x) or x['at'] == at)]
    prima = next((x for x in reversed(turni) if x['at'] < at), None)
    if prima:
        prima = dict(at=prima['at'], p0=prima['p0'], fascia=prima['band'][1])
    registrate = {x['at']: x for x in turni}
    esiti = []
    for c in data['checks']:
        if c['h'] == 1 and c['at'] in registrate:
            esiti.append(dict(c, fascia=registrate[c['at']]['band'][1], quote=registrate[c['at']].get('quote')))
    ultime = {str(c['h']): c for c in data['checks'] if c['h'] != 1}
    if esiti:
        ultime['1'] = esiti[-1]
    settimana = [c for c in esiti if datetime.fromisoformat(c['fine']) > ora-timedelta(days=7)]
    if fund is not None: data['fund'] = fund
    if salva:
        with open(FILE + '.tmp', 'w') as f:
            json.dump(data, f, separators=(',', ':'))
        os.replace(FILE + '.tmp', FILE)
    by_h = {}
    for h in HORIZONS:
        c = [x for x in data['checks'] if x['h'] == h][-60:]
        if c: by_h[h] = {'n': len(c), 'in50': round(sum(x['in50'] for x in c)/len(c), 3), 'in90': round(sum(x['in90'] for x in c)/len(c), 3)}
    return {'analisi': corrente.get('analisi'), 'prezzo_base': corrente['p0'], 'punteggi': strategia.punteggi(data), 'quote': corrente.get('quote'), 'precedente': prima, 'settimana': settimana, 'k90': data['k90'], 'k50': data['k50'], 'sig': round(sig, 5), 'dvol': dvol, 'volSrc': 'Deribit' if dvol else '30 giorni', 'stats': stats, 'byH': by_h, 'review': rev, 'band': corrente['band'], 'date': today, 'ultime': ultime, 'direzione': corrente['direzione'], 'fund': fund, 'segnali': corrente.get('segnali'), 'scossone': rischio.calcola(hist, today), 'vecchie': corrente['vecchie'], 'at': corrente['at']}
