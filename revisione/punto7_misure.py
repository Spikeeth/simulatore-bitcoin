"""Punto 7: misura le regole candidate e il filtro v1 di scripts/squeeze.py su dati pubblici Binance.
Uso: python revisione/punto7_misure.py  (serve curl; circa 10 minuti; non salva dati, non invia messaggi).
Fine del campione fissata al 14/12/2026 00:00 UTC. L'API delle posizioni aperte copre solo 30 giorni:
la parte "REGOLA COMPLETA" non sara' piu' ripetibile dopo metà gennaio 2027."""
import bisect, json, statistics, subprocess, sys, time
sys.stdout.reconfigure(line_buffering=True)
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

def get(url):
    for k in range(5):
        try:
            out = subprocess.run(['curl', '-sf', '--compressed', '-m', '60', '-A', 'analisi', url], capture_output=True, check=True).stdout
            return json.loads(out)
        except Exception:
            if k == 4: raise
            time.sleep(2*(k+1))

MIN = 60000
END = 1797206400*1000                             # 14/12/2026 00:00 UTC
START = END - 395*1440*MIN                        # 30 giorni di avvio + 365 di prova
starts = list(range(START, END, 1000*MIN))
with ThreadPoolExecutor(8) as ex:
    parts = list(ex.map(lambda s: get(f'https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1m&startTime={s}&endTime={min(s+1000*MIN, END)-1}&limit=1000'), starts))
K = [x for p in parts for x in p]
T = [x[0] for x in K]; O = [float(x[1]) for x in K]; H = [float(x[2]) for x in K]; L = [float(x[3]) for x in K]
C = [float(x[4]) for x in K]; V = [float(x[5]) for x in K]; B = [float(x[9]) for x in K]
n = len(K)
gaps = sum(1 for i in range(1, n) if T[i]-T[i-1] != MIN)
print('candele 1m:', n, 'buchi:', gaps, 'dal', datetime.fromtimestamp(T[0]/1000, UTC).date(), 'al', datetime.fromtimestamp(T[-1]/1000, UTC).date())

F = []; s = START - 100*86400000
while True:
    p = get(f'https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&startTime={s}&endTime={END}&limit=1000')
    if not p: break
    F += [(x['fundingTime'], float(x['fundingRate'])) for x in p]; s = p[-1]['fundingTime']+1
    if len(p) < 1000: break
FT = [a for a, _ in F]

OI = []; s = int(time.time()*1000) - 29*86400000
while s < END:
    p = get(f'https://fapi.binance.com/futures/data/openInterestHist?symbol=BTCUSDT&period=5m&limit=500&startTime={s}&endTime={min(s+499*300000, END)}')
    if p: OI += [(x['timestamp'], float(x['sumOpenInterest'])) for x in p]
    s += 500*300000
OI = sorted(set(OI)); OT = [a for a, _ in OI]
print('funding:', len(F), '| OI 5m:', len(OI), 'righe, dal', datetime.fromtimestamp(OT[0]/1000, UTC).date())

def quantile(xs, q): return xs[min(len(xs)-1, int(q*len(xs)))]

# --- funding: parita' sul decimo superiore
year = [r for t, r in F if t >= END-365*86400000]
ys = sorted(year)
print('\n== FUNDING ultimi 365 giorni ==')
print('valori:', len(year), '| esattamente 0,0100%:', sum(abs(r-0.0001) < 1e-9 for r in year), '| negativi:', sum(r < 0 for r in year))
for q in (.10, .50, .90): print(f'  quantile {q:.0%}: {100*quantile(ys, q):.5f}%')
print('  massimo: %.5f%%' % (100*ys[-1]))

def funding_dec(t):
    i = bisect.bisect_right(FT, t) - 1
    win = sorted(r for _, r in F[max(0, i-269):i+1])   # 90 giorni di regolamenti
    return F[i][1], quantile(win, .10), quantile(win, .90)

# --- serie per minuto
def rng30(i):   # range dei 30 minuti che precedono gli ultimi 5 (i = ultima candela chiusa)
    hi = max(H[i-34:i-4]); lo = min(L[i-34:i-4]); return hi, lo, (hi-lo)/C[i-5]

R = [None]*n
for i in range(34, n): R[i] = rng30(i)

q25 = [None]*n; win = []; hist = deque()
W30 = 30*1440
for i in range(34, n):
    if len(win) >= W30*0.9: q25[i] = quantile(win, .25), quantile(win, .75)
    v = R[i][2]; bisect.insort(win, v); hist.append(v)
    if len(hist) > W30: del win[bisect.bisect_left(win, hist.popleft())]

def oi_growth(t):
    i = bisect.bisect_right(OT, t) - 1
    if i < 6 or t - OT[i] > 600000: return None
    return OI[i][1]/OI[i-6][1] - 1
oig = [(t, OI[i][1]/OI[i-6][1]-1) for i, t in enumerate(OT) if i >= 6]
oi_sorted_all = sorted(g for _, g in oig)

def outcome(i, side, hi, lo, horizon=60):
    """Messaggio alla chiusura della candela i. Ritorna (esito, minuti alla conferma o None)."""
    w = hi - lo; level = hi if side > 0 else lo; stop = lo if side > 0 else hi; target = level + side*w
    conf = None
    for j in range(i+1, min(n, i+horizon+1)):
        stop_hit = L[j] <= stop if side > 0 else H[j] >= stop
        tgt_hit = H[j] >= target if side > 0 else L[j] <= target
        if conf is None:
            if stop_hit: return 'invalidato prima', None
            if (C[j] > level) if side > 0 else (C[j] < level):
                conf = j - i
                if tgt_hit: return 'obiettivo', conf
            continue
        if tgt_hit and stop_hit: return 'ambiguo', conf
        if tgt_hit: return 'obiettivo', conf
        if stop_hit: return 'invalidato dopo', conf
    return ('scaduto' if conf else 'mai confermato'), conf

def flags(i, side):
    hi, lo, _ = R[i]
    sell_or_buy = sum(V[i-4:i+1]); taker_buy = sum(B[i-4:i+1])
    share = (sell_or_buy-taker_buy)/sell_or_buy if side > 0 else taker_buy/sell_or_buy
    absorb = share >= .60 and ((C[i] >= O[i-4]) if side > 0 else (C[i] <= O[i-4]))
    pos = (C[i]-lo)/(hi-lo) if hi > lo else .5
    half = (pos >= .5) if side > 0 else (pos <= .5)
    intact = (max(H[i-4:i+1]) <= hi) if side > 0 else (min(L[i-4:i+1]) >= lo)
    return absorb, half, intact and lo <= C[i] <= hi

def funding_ok(i, side):
    r, a, b = funding_dec(T[i]+MIN)
    return (r < 0 and r <= a) if side > 0 else (r > 0 and r >= b)

def report(label, first, use_oi):
    oi90 = quantile(oi_sorted_all, .90)
    names = ['compressione', 'assorbimento 60%+chiusura', 'meta+livello intatto', 'funding estremo'] + (['OI top decile'] if use_oi else [])
    days = (T[-1]-T[first])/86400000
    for side, nome in ((1, 'LONG'), (-1, 'SHORT')):
        single = {k: 0 for k in names}; funnel = {k: 0 for k in names}; hits = []; tot = 0; last = -10**9
        for i in range(first, n-61):
            if q25[i] is None: continue
            tot += 1
            absorb, half, intact = flags(i, side)
            comp = R[i][2] <= q25[i][0]
            c = {'compressione': comp, 'assorbimento 60%+chiusura': absorb, 'meta+livello intatto': half and intact}
            if use_oi:
                g = oi_growth(T[i]+MIN); c['OI top decile'] = g is not None and g > 0 and g >= oi90
            if i % 5 == 0 or (comp and absorb): c['funding estremo'] = funding_ok(i, side)
            else: c['funding estremo'] = None
            for k in names:
                if c[k]: single[k] += 5 if (k == 'funding estremo') else 1
            alive = True
            for k in ['compressione'] + (['OI top decile'] if use_oi else []) + ['assorbimento 60%+chiusura', 'meta+livello intatto', 'funding estremo']:
                if alive and k == 'funding estremo' and c[k] is None: c[k] = funding_ok(i, side)
                alive = alive and bool(c[k])
                if alive: funnel[k] += 1
            if alive and i - last >= 60: hits.append(i); last = i
        print(f'\n== {label} {nome}: {tot} minuti, {days:.0f} giorni ==')
        print('  quota di minuti che passa la singola condizione:', {k: f'{100*v/tot:.2f}%' for k, v in single.items()})
        print('  imbuto cumulato (minuti):', funnel)
        print(f'  EPISODI (distanti >=60 min): {len(hits)}  = {7*len(hits)/days:.2f} a settimana')
        if hits: summary([outcome(i, side, *R[i][:2]) for i in hits], [R[i][2] for i in hits])

def summary(res, widths):
    c = {}
    for e, _ in res: c[e] = c.get(e, 0)+1
    conf = [m for _, m in res if m]
    good = sum(e == 'obiettivo' and m >= 5 for e, m in res)
    print('   esiti 60 min:', c)
    if conf: print(f'   confermati {len(conf)}/{len(res)}; mediana minuti alla conferma {statistics.median(conf)}; con >=5 min: {sum(m >= 5 for m in conf)}')
    print(f'   MISURA PRINCIPALE (>=5 min e obiettivo): {good}/{len(res)} = {100*good/len(res):.1f}% | ampiezza mediana obiettivo {100*statistics.median(widths):.3f}%')

first_year = n - 365*1440
first_month = bisect.bisect_left(T, OT[0] + 86400000)
report('REGOLA COMPLETA (30 giorni, con OI)', first_month, True)
report('SENZA OI (365 giorni)', first_year, False)

# --- la compressione annuncia movimenti grandi?
print('\n== Movimento nei 60 minuti successivi (365 giorni, un campione ogni 60 min) ==')
def fut(i): return (max(H[i+1:i+61]) - min(L[i+1:i+61]))/C[i]
groups = {'tutti': [], 'compressione (quarto basso)': [], 'quarto alto': []}
for i in range(first_year, n-61, 60):
    if q25[i] is None: continue
    f = fut(i); groups['tutti'].append(f)
    if R[i][2] <= q25[i][0]: groups['compressione (quarto basso)'].append(f)
    if R[i][2] >= q25[i][1]: groups['quarto alto'].append(f)
for k, v in groups.items():
    print(f'  {k}: n={len(v)} escursione mediana {100*statistics.median(v):.2f}% | >=1%: {100*sum(x >= .01 for x in v)/len(v):.1f}% | >=2%: {100*sum(x >= .02 for x in v)/len(v):.1f}%')
print('  OI top decile (30 giorni):')
oi90 = quantile(oi_sorted_all, .90); a = []; b = []
for i in range(first_month, n-61, 15):
    g = oi_growth(T[i]+MIN)
    if g is None: continue
    (a if g > 0 and g >= oi90 else b).append(fut(i))
for k, v in (('si', a), ('no', b)):
    print(f'    {k}: n={len(v)} mediana {100*statistics.median(v):.2f}% | >=1%: {100*sum(x >= .01 for x in v)/len(v):.1f}%')

# --- riferimento: nessun filtro, solo posizione nel range
print('\n== RIFERIMENTO senza alcun filtro (365 giorni, un minuto ogni 30) ==')
for label, cond in (('meta verso la direzione', lambda p: p >= .5), ('ultimo quarto verso il livello', lambda p: p >= .75), ('meta opposta', lambda p: p < .5)):
    res = []; wid = []
    for i in range(first_year, n-61, 30):
        hi, lo, w = R[i]
        for side in (1, -1):
            if hi <= lo: continue
            pos = (C[i]-lo)/(hi-lo); pos = pos if side > 0 else 1-pos
            if not flags(i, side)[2] or not cond(pos): continue
            res.append(outcome(i, side, hi, lo)); wid.append(w)
    print(f' {label}: n={len(res)}'); summary(res, wid)

# --- controllo alla pari: stessi range stretti, stessa meta e livello intatto, filtri aggiunti uno alla volta
print('\n== CONTROLLO ALLA PARI (365 giorni, episodi distanti >=60 min, LONG e SHORT insieme) ==')
def wilson(k, m):
    z = 1.96; p = k/m; d = 1+z*z/m; c = p+z*z/(2*m); e = z*((p*(1-p)+z*z/(4*m))/m)**.5
    return f'{100*p:.1f}% [{100*(c-e)/d:.1f}-{100*(c+e)/d:.1f}]'
for label, use_abs, use_fund in (('solo compressione+meta+intatto', False, False), ('+ assorbimento 60%', True, False), ('+ funding estremo', False, True), ('+ entrambi (regola senza OI)', True, True)):
    for half_year, lo_i, hi_i in (('anno intero', first_year, n-61), ('primi 6 mesi', first_year, n-182*1440), ('ultimi 6 mesi', n-182*1440, n-61)):
        res = []
        for side in (1, -1):
            last = -10**9
            for i in range(lo_i, hi_i):
                if q25[i] is None or i-last < 60 or R[i][2] > q25[i][0]: continue
                absorb, half, intact = flags(i, side)
                if not (half and intact) or (use_abs and not absorb) or (use_fund and not funding_ok(i, side)): continue
                last = i; res.append(outcome(i, side, *R[i][:2]))
        g = sum(e == 'obiettivo' for e, _ in res); m = sum(e == 'obiettivo' and c >= 5 for e, c in res)
        dec = sum(e in ('obiettivo', 'invalidato prima', 'invalidato dopo') for e, _ in res)
        print(f'  {label:32s} {half_year:13s} n={len(res):5d} | misura principale {wilson(m, len(res))} | obiettivo/(obiettivo+invalidati) {wilson(g, dec)} | a settimana {len(res)/((hi_i-lo_i)/10080):.1f}')

# --- filtro v1 (scripts/squeeze.py): flusso e prezzo fermo, con un bersaglio fisso al posto della mappa
import os, types
sys.modules.setdefault('fcntl', types.SimpleNamespace(flock=lambda *a: None, LOCK_EX=1, LOCK_NB=2))  # su Windows manca
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import squeeze as sq
bars = list(zip(O, H, L, C, V, B))

def run_v1(flow, i0, i1, dist):
    res = []
    for side in (-1, 1):
        last = -10**9
        for i in range(i0, i1):
            if i - last < 240: continue           # stessa pausa di 4 ore della v1
            price = C[i]; k = bars[i-34:i+1]
            if not flow:                          # controllo: stessa geometria, flusso imposto
                f = .7 if side == -1 else .3
                k = k[:-5] + [(o, h, l, c, v, v*f) for o, h, l, c, v, b in k[-5:]]
            end = (T[i] + MIN)//1000
            m = {'at': datetime.fromtimestamp(end, UTC).isoformat(), 'coverage': .25,
                 'levels': [[price*(1-dist-.01), price*(1-dist), 1000, 0], [price*(1+dist), price*(1+dist+.01), 0, 1000]]}
            a = sq.detect(k, m, end)
            if not a or a['side'] != side: continue
            last = i; res.append(sq.evaluate(a, bars[i+1:i+61]))
    return res

print('\n== FILTRO v1 senza mappa (bersaglio a distanza fissa) ==')
for dist in (.004, .007):
    for flow, label in ((True, 'v1: flusso 65% + prezzo fermo'), (False, 'controllo: senza flusso')):
        for name, a, b in (('anno', first_year, n-61), ('primi 6 mesi', first_year, n-182*1440), ('ultimi 6 mesi', n-182*1440, n-61)):
            r = run_v1(flow, a, b, dist); m = len(r)
            win = sum(x['status'] == 'obiettivo raggiunto' for x in r)
            early = sum(x['status'] == 'obiettivo raggiunto' and x['confirmation'] >= 5 for x in r)
            loss = sum(x['status'] == 'invalidato' for x in r)
            conf = sum(bool(x['confirmation']) for x in r)
            print(f'  dist {100*dist:.1f}% | {label:30s} {name:13s} n={m:5d} ({m/((b-a)/10080):.1f}/sett) | confermati {100*conf/m:.0f}% | tempestivi {wilson(early, m)} | obiettivo/(obiettivo+invalidati) {wilson(win, win+loss)}')
