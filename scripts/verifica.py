"""Proiezioni a breve del prezzo e loro verifica il giorno dopo.

Ogni report salva un ventaglio di 4.000 percorsi possibili per le prossime 3 settimane
(pezzi di 3 giorni dei movimenti veri di Bitcoin dal 2022, senza tendenza, portati alla volatilità
attesa di oggi). Ai report successivi confronta il ventaglio con le chiusure vere:
se il prezzo esce dalla fascia "9 su 10" più spesso di 1 volta su 10, allarga i ventagli futuri (k),
se non ci esce quasi mai, li stringe. Scrive anche cosa è successo nelle ultime 24 ore.
"""
import json, math, os, random
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'previsioni.json')
QS = (.05, .25, .5, .75, .95)
HORIZONS = (1, 7, 14, 21)
# Base: volatilità attesa di Deribit (DVOL). Verificato sullo storico dal 2023 (circa 715 casi per orizzonte):
# di quanto va allargata (o stretta) la fascia esterna perché contenga davvero 9 casi su 10, e quella interna perché ne contenga metà.
# Le code di Bitcoin sono più pesanti del centro: fuori si allarga, dentro si stringe.
K90_0 = {'1': .97, '7': .96, '14': 1.08, '21': 1.24}
K50_0 = {'1': 1.07, '7': .88, '14': .86, '21': .82}

def k_at(kh, d):
    hs = [1, 7, 14, 21]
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

def project(hist, p0, sig, days=21, n=4000, seed=1):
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
    for c in cols:
        c.sort(); out.append([round(c[min(len(c)-1, int(q*len(c)))]) for q in QS])
    return out

def realized_sig(hist, n=30):
    r = returns(hist)[-n:]; return math.sqrt(sum(x*x for x in r)/len(r))

def load():
    if os.path.exists(FILE): return json.load(open(FILE))
    return {'k90': dict(K90_0), 'k50': dict(K50_0), 'items': [], 'checks': []}

def check(data, closes):
    """Confronta le proiezioni passate con le chiusure vere. Il giorno h è la chiusura del giorno (data + h - 1)."""
    done = {(c['date'], c['h']) for c in data['checks']}
    for it in data['items']:
        d0 = date.fromisoformat(it['date'])
        for h in HORIZONS:
            day = (d0 + timedelta(days=h-1)).isoformat()
            if (it['date'], h) in done or day not in closes or day == max(closes): continue  # l'ultima chiusura del giorno in corso non è definitiva
            b, a = it['band'][h], closes[day]
            data['checks'].append({'date': it['date'], 'h': h, 'actual': a, 'in50': b[1] <= a <= b[3], 'in90': b[0] <= a <= b[4],
                                   'side': 'su' if a > b[4] else 'giù' if a < b[0] else ''})
    data['checks'] = data['checks'][-400:]

def calibrate(data):
    """Ritocca le due fasce di ogni orizzonte al massimo una volta al giorno, guardando gli ultimi 60 controlli."""
    k90 = data.setdefault('k90', dict(K90_0)); k50 = data.setdefault('k50', dict(K50_0)); out = {}
    for h in HORIZONS:
        rec = [c for c in data['checks'] if c['h'] == h][-60:]
        if len(rec) < 10: continue
        c90 = sum(c['in90'] for c in rec)/len(rec); c50 = sum(c['in50'] for c in rec)/len(rec); out[h] = {'n': len(rec), 'cov90': round(c90, 3), 'cov50': round(c50, 3)}
        if data.get('calibrated') != date.today().isoformat():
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
    y = ohlc[-2]; yd = y['d']; item = next((i for i in data['items'] if i['date'] == yd), None)
    out = []
    if item:
        b = item['band'][1]; a = y['c']
        where = 'dentro la fascia di metà dei percorsi' if b[1] <= a <= b[3] else 'dentro la fascia 9 su 10' if b[0] <= a <= b[4] else ('sopra' if a > b[4] else 'sotto') + ' tutto il ventaglio: un movimento più grande del normale'
        out.append(f'Ieri la proiezione a 1 giorno diceva metà dei percorsi fra {fmt(b[1])} e {fmt(b[3])}, 9 su 10 fra {fmt(b[0])} e {fmt(b[4])}. La chiusura è stata {fmt(a)}: {where}.')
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
    ev = [e['why'] for e in events if e.get('update_at', '')[:10] == yd]
    if ev: out.append('Ieri c’era: ' + ', '.join(ev) + '.')
    return out

def gate(get):
    """Liquidazioni e conti long/short dell'ultimo giorno da Gate.io (perpetuo BTC_USDT), ora per ora."""
    g = get('https://api.gateio.ws/api/v4/futures/usdt/contract_stats?contract=BTC_USDT&interval=1h&limit=24')
    lo = sum(float(x.get('long_liq_usd_new', x.get('long_liq_usd', 0))) for x in g); sh = sum(float(x.get('short_liq_usd_new', x.get('short_liq_usd', 0))) for x in g)
    out = {'long_liq': round(lo), 'short_liq': round(sh), 'lsr': round(float(g[-1]['lsr_account']), 3)}
    try: out['okx'] = okx(get)
    except Exception as e: out['okx_errore'] = f'{type(e).__name__}: {e}'[:200]  # si scrive nel messaggio: OKX non letto
    return out

def okx(get, ore=24, pagine=30):
    """Liquidazioni vere dell'ultimo giorno sul perpetuo BTC-USDT di OKX (API pubblica gratuita, ordine per ordine).
    OKX ne restituisce 100 per pagina: se non bastano a coprire tutte le ore, 'ore' dice quante ne sono state lette davvero."""
    import time
    ct = float(get('https://www.okx.com/api/v5/public/instruments?instType=SWAP&instId=BTC-USDT-SWAP')['data'][0]['ctVal'])  # BTC per contratto, dalla fonte
    ora = time.time()*1000; inizio = ora - ore*3600*1000; tot = {'long': 0.0, 'short': 0.0}; dopo, vecchio = '', ora
    for _ in range(pagine):
        d = get('https://www.okx.com/api/v5/public/liquidation-orders?instType=SWAP&uly=BTC-USDT&state=filled&limit=100' + dopo)
        if d.get('code') != '0': raise RuntimeError(f"OKX risponde {d.get('code')}: {d.get('msg')}")
        det = d['data'][0]['details'] if d.get('data') else []
        if not det: break
        for x in det:
            t = int(x['ts']); vecchio = min(vecchio, t)
            if t >= inizio: tot[x['posSide']] = tot.get(x['posSide'], 0.0) + float(x['sz'])*ct*float(x['bkPx'])
        if vecchio < inizio: break
        dopo = '&after=%d' % vecchio
    return {'long_liq': round(tot['long']), 'short_liq': round(tot['short']), 'ore': round((ora-max(vecchio, inizio))/3.6e6, 1)}

def testo_okx(gt, mil):
    """Frase sulle liquidazioni di OKX, oppure che OKX non è stato letto (mai in silenzio)."""
    if 'okx' in gt:
        o = gt['okx']; quanto = 'nelle ultime 24 ore' if o['ore'] >= 23.5 else f"nelle ultime {num(o['ore'], 1)} ore (OKX non dà di più)"
        return f"OKX {quanto}: {mil(o['long_liq'])} di long e {mil(o['short_liq'])} di short."
    if 'okx_errore' in gt: return f"Liquidazioni di OKX non lette ({gt['okx_errore']})."
    return ''

def update(hist, ohlc, p0, dvol, oi_hist, fund, events, today, gt=None, lm=None):
    data = load(); closes = dict(hist)
    check(data, closes); stats = calibrate(data)
    data.setdefault('k90', dict(K90_0)); data.setdefault('k50', dict(K50_0)); data.pop('k', None); data.pop('kh', None)
    sig = dvol/100/math.sqrt(365) if dvol else realized_sig(hist)
    band = widen(project(hist, p0, sig, seed=int(p0)), data['k90'], data['k50'])
    rev = review(data, ohlc, oi_hist, fund, events)
    if gt:
        tot = gt['long_liq'] + gt['short_liq']; mil = lambda x: f'{x/1e6:.1f} milioni $'.replace('.', ',') if x >= 1e6 else f'{x/1e3:.0f} mila $'
        if tot: rev.append(f"Liquidazioni nelle ultime 24 ore su Gate.io: {mil(gt['long_liq'])} di long e {mil(gt['short_liq'])} di short" + (': hanno pagato soprattutto i long.' if gt['long_liq'] > 2.3*gt['short_liq'] else ': hanno pagato soprattutto gli short.' if gt['short_liq'] > 2.3*gt['long_liq'] else '.'))
        if testo_okx(gt, mil): rev.append(testo_okx(gt, mil))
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
    data['items'] = [i for i in data['items'] if i['date'] != today] + [{'date': today, 'p0': p0, 'sig': round(sig, 5), 'band': band}]
    data['items'] = data['items'][-40:]
    if fund is not None: data['fund'] = fund
    json.dump(data, open(FILE, 'w'), separators=(',', ':'))
    by_h = {}
    for h in HORIZONS:
        c = [x for x in data['checks'] if x['h'] == h][-60:]
        if c: by_h[h] = {'n': len(c), 'in50': round(sum(x['in50'] for x in c)/len(c), 3), 'in90': round(sum(x['in90'] for x in c)/len(c), 3)}
    return {'k90': data['k90'], 'k50': data['k50'], 'sig': round(sig, 5), 'dvol': dvol, 'volSrc': 'Deribit' if dvol else '30 giorni', 'stats': stats, 'byH': by_h, 'review': rev, 'band': band, 'date': today}
