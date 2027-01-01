"""Mappa delle liquidazioni di Bitcoin su Hyperliquid, dalle posizioni vere (non stimata).

Hyperliquid è on-chain: per ogni conto l'API pubblica dà la posizione e il suo prezzo di liquidazione.
Non c'è un elenco di tutti i conti, quindi si leggono i conti della classifica pubblica: i più ricchi
e i più attivi del mese. La copertura (quanti BTC delle posizioni aperte totali abbiamo visto) va sempre mostrata.
"""
import time, threading

LB = 'https://stats-data.hyperliquid.xyz/Mainnet/leaderboard'
INFO = 'https://api.hyperliquid.xyz/info'

def pick(rows, n=900):
    by_val = sorted(rows, key=lambda r: -float(r.get('accountValue') or 0))[:n]
    vol = lambda r: max((float(w[1].get('vlm') or 0) for w in r.get('windowPerformances', []) if w[0] == 'month'), default=0)
    by_vol = sorted(rows, key=lambda r: -vol(r))[:n]
    seen, out = set(), []
    for r in by_val + by_vol:
        a = r['ethAddress']
        if a not in seen: seen.add(a); out.append(a)
    return out

SOGLIA_BTC = 50  # sotto questa quantità un gruppo non si segnala (decisione del 23/12: 50 BTC)

def build(get, price, oi_total, step_pct=1.0, span_pct=30, budget_s=330):
    rows = get(LB)['leaderboardRows']; users = pick(rows)
    pos, t0, asked, lock = [], time.time(), [0], threading.Lock()
    def worker(part):  # 4 richieste in parallelo, ognuna ogni 0,45 s: circa 500 al minuto, sotto il limite pubblico di Hyperliquid
        for u in part:
            if time.time()-t0 > budget_s: return
            try: c = get(INFO, {'type': 'clearinghouseState', 'user': u}, tries=1)
            except Exception: time.sleep(1); continue
            got = [(float(p['position']['szi']), float(p['position']['liquidationPx']) if p['position'].get('liquidationPx') else None, p['position'].get('leverage', {}).get('type', ''))
                   for p in c.get('assetPositions', []) if p['position'].get('coin') == 'BTC']
            with lock: asked[0] += 1; pos.extend(got)
            time.sleep(.45)
    th = [threading.Thread(target=worker, args=(users[i::4],)) for i in range(4)]
    for t in th: t.start()
    for t in th: t.join()
    asked = asked[0]
    seen = sum(abs(s) for s, _, _ in pos)
    step = price*step_pct/100; bins = {}
    for sz, lp, _ in pos:
        if not lp or abs(lp/price-1)*100 > span_pct: continue
        b = round((lp-price)/step); k = 'long' if sz > 0 else 'short'
        bins.setdefault(b, {'long': 0.0, 'short': 0.0})[k] += abs(sz)
    levels = [[round(price+b*step-step/2), round(price+b*step+step/2), round(v['long'], 2), round(v['short'], 2)] for b, v in sorted(bins.items())]
    def biggest(side, below):
        c = [l for l in levels if (l[1] <= price if below else l[0] >= price) and abs((l[0]+l[1])/2/price-1) <= .10 and l[2 if side == 'long' else 3] > 0]
        return max(c, key=lambda l: l[2 if side == 'long' else 3]) if c else None
    def nearest(side, below):
        col = 2 if side == 'long' else 3
        c = [l for l in levels if (l[0] < price if below else l[1] > price) and l[col] >= SOGLIA_BTC and min(abs(l[0]/price-1), abs(l[1]/price-1)) <= .10]
        return (max if below else min)(c, key=lambda l: l[0]) if c else None
    tot_long = sum(l[2] for l in levels if l[1] <= price); tot_short = sum(l[3] for l in levels if l[0] >= price)
    return {'at': time.strftime('%Y-%m-%dT%H:%M:00Z', time.gmtime()), 'price': price, 'accounts': asked, 'positions': len(pos),
            'seen_btc': round(seen, 1), 'oi_btc': round(oi_total, 1) if oi_total else None,
            'coverage': round(seen/oi_total/2, 3) if oi_total else None,  # le posizioni aperte contano un lato solo: long = short
            'levels': levels, 'longBelow': round(tot_long, 1), 'shortAbove': round(tot_short, 1),
            'bigLong': biggest('long', True), 'bigShort': biggest('short', False),
            'nearLong': nearest('long', True), 'nearShort': nearest('short', False)}
