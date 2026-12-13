"""Mappa delle liquidazioni di Bitcoin su Hyperliquid, dalle posizioni vere (non stimata).

Hyperliquid è on-chain: per ogni conto l'API pubblica dà la posizione e il suo prezzo di liquidazione.
Non c'è un elenco di tutti i conti, quindi si leggono i conti della classifica pubblica: i più ricchi
e i più attivi del mese. La copertura (quanti BTC delle posizioni aperte totali abbiamo visto) va sempre mostrata.
"""
import time, threading

def copertura(m):
    """Frase breve sulla copertura, da mettere accanto ai numeri della mappa (anche nei messaggi Telegram)."""
    m = m or {}; c, q = m.get('coverage'), m.get('market_share')
    t = f"circa il {round(100*c)}% delle posizioni aperte su Hyperliquid" if c else 'una parte non misurata delle posizioni aperte su Hyperliquid'
    if c and q: t += f", cioè circa il {it_pct(100*c*q)}% di quelle dei grandi exchange letti"
    elif m.get('market_errore'): t += ' (quota sul resto del mercato non letta)'
    return t

def it_pct(x): return (f'{x:.1f}' if x < 10 else f'{x:.0f}').replace('.', ',')

def mercato(get, oi_hl):
    """Posizioni aperte in BTC sui perpetui BTC-USDT dei grandi exchange (API pubbliche gratuite), per dire quanto pesa Hyperliquid.
    Se uno non risponde si salta e si scrive quale: la quota è calcolata solo su quelli letti."""
    oi, mancano = {'Hyperliquid': oi_hl}, []
    for nome, f in (('Binance', lambda: float(get('https://fapi.binance.com/fapi/v1/openInterest?symbol=BTCUSDT')['openInterest'])),
                    ('Bybit', lambda: float(get('https://api.bybit.com/v5/market/open-interest?category=linear&symbol=BTCUSDT&intervalTime=5min&limit=1')['result']['list'][0]['openInterest'])),
                    ('OKX', lambda: float(get('https://www.okx.com/api/v5/public/open-interest?instType=SWAP&instId=BTC-USDT-SWAP')['data'][0]['oiCcy']))):
        try: oi[nome] = f()
        except Exception as e: mancano.append(f'{nome} ({type(e).__name__})')
    return {k: round(v, 1) for k, v in oi.items()}, mancano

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
        c = [l for l in levels if (l[1] <= price if below else l[0] >= price) and abs((l[0]+l[1])/2/price-1) <= .15 and l[2 if side == 'long' else 3] > 0]
        return max(c, key=lambda l: l[2 if side == 'long' else 3]) if c else None
    tot_long = sum(l[2] for l in levels if l[1] <= price); tot_short = sum(l[3] for l in levels if l[0] >= price)
    try:
        oi_mkt, mancano = mercato(get, oi_total) if oi_total else ({}, ['Hyperliquid'])
        share = round(oi_total/sum(oi_mkt.values()), 3) if oi_total and len(oi_mkt) > 1 else None
        merr = ('non letti: ' + ', '.join(mancano)) if mancano else None
    except Exception as e: oi_mkt, share, merr = {}, None, f'{type(e).__name__}: {e}'[:200]
    return {'market_oi': oi_mkt, 'market_share': share, 'market_errore': merr,
            'at': time.strftime('%Y-%m-%dT%H:%M:00Z', time.gmtime()), 'price': price, 'accounts': asked, 'positions': len(pos),
            'seen_btc': round(seen, 1), 'oi_btc': round(oi_total, 1) if oi_total else None,
            'coverage': round(seen/oi_total/2, 3) if oi_total else None,  # le posizioni aperte contano un lato solo: long = short
            'levels': levels, 'longBelow': round(tot_long, 1), 'shortAbove': round(tot_short, 1),
            'bigLong': biggest('long', True), 'bigShort': biggest('short', False)}
