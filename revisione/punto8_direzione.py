"""Prova: i dati oggettivi semplici spostano la direzione a 24 ore di BTC?
Chiusure giornaliere CoinMetrics (UTC). Classi: rialzo > +1%, ribasso < -1%, laterale in mezzo.
Frequenze condizionate stimate sul 2015-2021, provate sul 2022-oggi (fuori campione).
Punteggio: Brier a 3 classi; skill = 1 - Brier(segnale)/Brier(frequenze storiche senza segnale).

Uso:
  curl -s "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=PriceUSD,CapMVRVCur&frequency=1d&start_time=2015-01-01&page_size=10000" -o cm.json
  python revisione/punto8_direzione.py cm.json
Risultati del 18/12/2026 (dati fino al 17/12) nel Punto 8 di DISCUSSIONE.md."""
import json, sys, math, random
from statistics import mean

d = json.load(open(sys.argv[1]))['data']
P = [float(x['PriceUSD']) for x in d]
M = [float(x['CapMVRVCur']) if x.get('CapMVRVCur') else None for x in d]
T = [x['time'][:10] for x in d]

def cls(r): return 0 if r > 1.01 else 2 if r < .99 else 1
def brier(q, y): return sum((p - (i == y))**2 for i, p in enumerate(q))

def feats(i):
    f = {}
    f['mom1'] = 'su' if P[i] > P[i-1] else 'giu'
    f['mom7'] = 'su' if P[i] > P[i-7] else 'giu'
    f['mom30'] = 'su' if P[i] > P[i-30] else 'giu'
    ma200 = mean(P[i-199:i+1]); f['ma200'] = 'sopra' if P[i] > ma200 else 'sotto'
    m = M[i]; f['mvrv'] = None if m is None else ('<1' if m < 1 else '>2.5' if m > 2.5 else '1-2.5')
    r = [math.log(P[j]/P[j-1]) for j in range(i-29, i+1)]
    v30 = math.sqrt(mean(x*x for x in r)); v7 = math.sqrt(mean(x*x for x in r[-7:]))
    f['vol7_30'] = 'alta' if v7/v30 > 1.25 else 'bassa' if v7/v30 < .8 else 'normale'
    hi, lo = max(P[i-19:i+1]), min(P[i-19:i+1])
    c = (P[i]-lo)/(hi-lo) if hi > lo else .5
    f['canale20'] = 'alto' if c > .8 else 'basso' if c < .2 else 'centro'
    return f

rows = []
for i in range(200, len(P)-1):
    rows.append((T[i], feats(i), cls(P[i+1]/P[i]), P[i+1]/P[i]-1))
train = [r for r in rows if r[0] < '2022-01-01']
test = [r for r in rows if r[0] >= '2022-01-01']

def freq(rs):
    n = len(rs); return [sum(r[2] == k for r in rs)/n for k in range(3)] if n else None

base = freq(train)
bb = mean(brier(base, r[2]) for r in test)
print(f'casi: train {len(train)}, test {len(test)}')
print('frequenze senza segnale (train):', [round(100*x, 1) for x in base], ' (test):', [round(100*x, 1) for x in freq(test)])
print('Brier test senza segnale:', round(bb, 4))

def boot_ci(diffs, n=2000):
    rnd = random.Random(1); k = len(diffs); out = []
    for _ in range(n):
        # blocchi di 30 giorni per la dipendenza nel tempo
        s = []
        while len(s) < k:
            a = rnd.randrange(k-30); s.extend(diffs[a:a+30])
        out.append(mean(s[:k]))
    out.sort(); return out[int(.025*n)], out[int(.975*n)]

keys = list(rows[0][1])
print('\nsegnale | gruppi (test: % rialzo/laterale/ribasso, n) | skill fuori campione [IC95 a blocchi]')
for k in keys + ['tutti']:
    def key(f): return tuple(f[x] for x in keys) if k == 'tutti' else f[k]
    groups = {}
    for r in train: groups.setdefault(key(r[1]), []).append(r)
    q = {g: freq(rs) for g, rs in groups.items() if len(rs) >= 30}
    diffs = []
    for r in test:
        p = q.get(key(r[1]), base)
        diffs.append(brier(base, r[2]) - brier(p, r[2]))
    sk = mean(diffs)/bb
    lo, hi = boot_ci(diffs)
    tg = {}
    for r in test: tg.setdefault(key(r[1]), []).append(r)
    desc = '' if k == 'tutti' else ' | '.join(f"{g}: {'/'.join(str(round(100*x)) for x in freq(rs))} n={len(rs)}" for g, rs in sorted(tg.items(), key=lambda z: str(z[0])))
    print(f'{k:9s} | {desc} | {100*sk:+.2f}% [{100*lo/bb:+.2f}%, {100*hi/bb:+.2f}%]')

# quanto si sbilancia al massimo la previsione condizionata, sul test
print('\nmassima differenza rialzo-ribasso nelle previsioni condizionate (train, gruppi n>=30):')
for k in keys:
    groups = {}
    for r in train: groups.setdefault(r[1][k], []).append(r)
    ds = [100*(freq(rs)[0]-freq(rs)[2]) for rs in groups.values() if len(rs) >= 30]
    print(f'  {k}: da {min(ds):+.1f} a {max(ds):+.1f} punti')
