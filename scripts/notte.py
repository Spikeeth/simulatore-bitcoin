"""Guardiano notturno (IN PROVA): dall'1 alle 6 (ora italiana) guarda il mercato e la blockchain come uno spettatore.

Raccoglie solo dati veri, da fonti gratuite:
- grossi spostamenti di Bitcoin in ogni nuovo blocco (blockchain.info rawblock; si conta solo ciò che va a indirizzi
  diversi da quelli di partenza, cioè senza il "resto"). Chi sposta e verso dove NON si sa: lo si dice;
- quantità in circolazione di USDT e USDC (DefiLlama): dollari digitali creati o distrutti;
- posizioni aperte con leva su BTC (Hyperliquid);
- il prezzo minuto per minuto (candele Binance, lette alla fine della notte).
Alle 6 confronta ogni fatto notevole con il movimento del prezzo nei 60 minuti dopo, e lo mette accanto a quanto
spesso il prezzo si muove così "per caso" (la frequenza di base della stessa notte): una coincidenza non è una causa.
Lo storico di tutte le notti dice nel tempo se un tipo di fatto anticipa davvero i movimenti o no.
Nessun messaggio di notte: il riassunto entra nel report delle 7 (diario.report_mattino).
"""
import gzip, json, os, sys, time, urllib.request
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROME = ZoneInfo('Europe/Rome')
FILE = os.environ.get('NOTTE_FILE', os.path.expanduser('~/bots/notte.json'))
INIZIO, FINE = 1, 6          # ore italiane
BTC_GROSSO = 500             # BTC spostati in una transazione (si registrano da 100)
STABLE_MOSSA = 200e6         # $ creati/distrutti fra due letture (30 min)
OI_MOSSA = 3.0               # % di posizioni aperte in 30 minuti
PREZZO_MOSSA = 0.7           # % di movimento nei 60 minuti dopo per dire "seguito da un movimento"
NOTTI = 60                   # notti tenute nel file

def _get(url, body=None, gz=False):
    h = {'User-Agent': 'simulatore-bitcoin', 'Content-Type': 'application/json'}
    if gz: h['Accept-Encoding'] = 'gzip'
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=h)
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read()
        if r.headers.get('Content-Encoding') == 'gzip': raw = gzip.decompress(raw)
    return raw.decode()

def get(url, body=None, gz=False, tries=3):
    for k in range(tries):
        try: return _get(url, body, gz)
        except Exception:
            if k == tries-1: raise
            time.sleep(5)

def problema(fonte, err):
    try:
        from problemi import esito; esito(fonte, err, chi='guardiano notturno')
    except Exception: print('problema', fonte, err)

def carica():
    try: return json.load(open(FILE, encoding='utf-8'))
    except Exception: return {'notti': {}, 'blocchi_visti': []}

def salva(d):
    d['notti'] = dict(sorted(d['notti'].items())[-NOTTI:]); d['blocchi_visti'] = d['blocchi_visti'][-50:]
    tmp = FILE + '.tmp'; json.dump(d, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False); os.replace(tmp, FILE)

def notte_di(now):
    return now.astimezone(ROME).date().isoformat()

# --- raccolta -------------------------------------------------------------------------------------------------
def blocchi(d, n, now):
    try:
        tip = get('https://mempool.space/api/blocks/tip/hash').strip()
        problema('mempool.space (ultimo blocco)', None)
    except Exception as e: problema('mempool.space (ultimo blocco)', f'{type(e).__name__}: {e}'); return
    if tip in d['blocchi_visti']: return
    try:
        b = json.loads(get(f'https://blockchain.info/rawblock/{tip}', gz=True)); problema('blockchain.info (blocchi)', None)
    except Exception as e: problema('blockchain.info (blocchi)', f'{type(e).__name__}: {e}'); return
    d['blocchi_visti'].append(tip); grossi = 0
    for x in b['tx'][1:]:  # la prima è la ricompensa del minatore
        da = {i.get('prev_out', {}).get('addr') for i in x['inputs']}
        netto = sum(o['value'] for o in x['out'] if o.get('addr') not in da) / 1e8
        if netto >= 100:
            grossi += 1
            n['eventi'].append({'t': b['time'], 'tipo': 'btc', 'valore': round(netto, 1), 'tx': x['hash'][:16]})
    n['blocchi'].append([b['time'], len(b['tx']), grossi])
    print(now.astimezone(ROME).strftime('%H:%M'), 'blocco', b.get('height'), len(b['tx']), 'tx,', grossi, 'sopra 100 BTC')

def stable(n, now):
    try:
        a = json.loads(get('https://stablecoins.llama.fi/stablecoins?includePrices=false'))['peggedAssets']
        v = {x['symbol']: x['circulating']['peggedUSD'] for x in a if x['symbol'] in ('USDT', 'USDC')}
        if len(v) < 2: raise ValueError('USDT o USDC non trovati: formato cambiato?')
        problema('DefiLlama (stablecoin)', None)
    except Exception as e: problema('DefiLlama (stablecoin)', f'{type(e).__name__}: {e}'); return
    n['stable'].append([int(now.timestamp()), round(v['USDT']), round(v['USDC'])])

def oi(n, now):
    try:
        m, cx = json.loads(get('https://api.hyperliquid.xyz/info', {'type': 'metaAndAssetCtxs'}))
        i = [a['name'] for a in m['universe']].index('BTC'); c = cx[i]
        n['oi'].append([int(now.timestamp()), round(float(c['openInterest']) * float(c['markPx'])), float(c['funding'])])
        problema('Hyperliquid (posizioni aperte, notte)', None)
    except Exception as e: problema('Hyperliquid (posizioni aperte, notte)', f'{type(e).__name__}: {e}')

# --- confronto alla fine della notte --------------------------------------------------------------------------
def prezzi(da, a):
    k = json.loads(get(f'https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1m&startTime={da*1000}&endTime={a*1000}&limit=1000'))
    return {int(x[0]) // 1000: float(x[4]) for x in k}

def mossa(px, t, minuti=60):
    """Movimento massimo (in %) del prezzo nei `minuti` dopo t, col segno."""
    base = px.get(t - t % 60)
    if not base: return None
    fut = [p for s, p in px.items() if t < s <= t + minuti*60]
    if not fut: return None
    su, giu = 100*(max(fut)/base-1), 100*(min(fut)/base-1)
    return round(su if abs(su) >= abs(giu) else giu, 2)

def analizza(d, data):
    n = d['notti'][data]
    t0 = int(datetime.fromisoformat(data).replace(hour=INIZIO, tzinfo=ROME).timestamp())
    t1 = int(datetime.fromisoformat(data).replace(hour=FINE, tzinfo=ROME).timestamp())
    try: px = prezzi(t0, t1 + 3600); problema('Binance (prezzi della notte)', None)
    except Exception as e: problema('Binance (prezzi della notte)', f'{type(e).__name__}: {e}'); n['analisi'] = {'errore': 'prezzi non letti'}; return
    fatti = [dict(e) for e in n['eventi'] if e['tipo'] == 'btc' and e['valore'] >= BTC_GROSSO]
    for a, b in zip(n['stable'], n['stable'][1:]):
        for j, nome in ((1, 'USDT'), (2, 'USDC')):
            if abs(b[j]-a[j]) >= STABLE_MOSSA: fatti.append({'t': b[0], 'tipo': 'stable', 'valore': round((b[j]-a[j])/1e6), 'nome': nome})
    oi30 = {}
    for x in n['oi']:
        prima = [y for y in n['oi'] if x[0]-1900 <= y[0] <= x[0]-1700]
        if prima and abs(100*(x[1]/prima[0][1]-1)) >= OI_MOSSA and x[0]-oi30.get('ultimo', 0) > 1800:
            fatti.append({'t': x[0], 'tipo': 'leva', 'valore': round(100*(x[1]/prima[0][1]-1), 1)}); oi30['ultimo'] = x[0]
    for f in fatti: f['dopo'] = mossa(px, f['t'])
    # frequenza di base: quante volte, in un momento qualunque della notte, il prezzo si muove così in 60 minuti
    prove = [mossa(px, t) for t in range(t0, t1, 600)]; prove = [m for m in prove if m is not None]
    base = round(100*sum(abs(m) >= PREZZO_MOSSA for m in prove)/len(prove)) if prove else None
    p_in, p_out = px.get(t0 - t0 % 60), px.get(t1 - t1 % 60)
    n['analisi'] = {'fatti': fatti, 'base_pct': base, 'prezzo': [p_in, p_out],
                    'blocchi': len(n['blocchi']), 'sopra100': sum(1 for e in n['eventi'] if e['tipo'] == 'btc')}
    print('analisi notte', data, len(fatti), 'fatti, base', base, '%')

def storico(d):
    """Per ogni tipo di fatto: quante volte è stato seguito da un movimento, contro la frequenza di base."""
    s = {}
    for n in d['notti'].values():
        a = n.get('analisi') or {}
        for f in a.get('fatti', []):
            if f.get('dopo') is None: continue
            x = s.setdefault(f['tipo'], {'n': 0, 'seguiti': 0, 'base': []})
            x['n'] += 1; x['seguiti'] += abs(f['dopo']) >= PREZZO_MOSSA
        if a.get('base_pct') is not None:
            for x in s.values(): x['base'].append(a['base_pct'])
    return s

NOMI = {'btc': 'grossi spostamenti di BTC', 'stable': 'stablecoin create/distrutte', 'leva': 'salti delle posizioni con leva'}

def riassunto(data=None):
    """Testo HTML per il report delle 7. None se la notte non è stata osservata."""
    d = carica(); data = data or notte_di(datetime.now(UTC)); n = d['notti'].get(data)
    if not n or 'analisi' not in n: return None
    a = n['analisi']
    if a.get('errore'): return f"\n🌙 <b>La notte</b> (in prova): {a['errore']}, confronto non fatto."
    r = ['\n🌙 <b>La notte, 1–6</b> (in prova, da valutare)']
    if a['prezzo'][0] and a['prezzo'][1]:
        pi, pf = (f"{x:,.0f}".replace(',', '.') for x in a['prezzo'])
        r.append(f"Prezzo da {pi} $ a {pf} $ (" + f"{100*(a['prezzo'][1]/a['prezzo'][0]-1):+.1f}".replace('.', ',') + "%).")
    r.append(f"Blocchi osservati: {a['blocchi']}, transazioni sopra 100 BTC: {a['sopra100']}.")
    for f in sorted(a['fatti'], key=lambda f: f['t'])[:6]:
        ora = datetime.fromtimestamp(f['t'], ROME).strftime('%H:%M')
        cosa = (f"spostati {f['valore']:,.0f} BTC (destinazione non nota)".replace(',', '.') if f['tipo'] == 'btc'
                else f"{f['nome']} {'creati' if f['valore'] > 0 else 'distrutti'} {abs(f['valore'])} mln $" if f['tipo'] == 'stable'
                else f"posizioni con leva " + f"{f['valore']:+.1f}".replace('.', ',') + "% in 30 min")
        dopo = 'prezzo non disponibile' if f['dopo'] is None else f"nell'ora dopo " + f"{f['dopo']:+.2f}".replace('.', ',') + "%" + (' ⚡' if abs(f['dopo']) >= PREZZO_MOSSA else '')
        r.append(f"• {ora} {cosa}: {dopo}")
    if not a['fatti']: r.append('Nessun fatto notevole.')
    if a['base_pct'] is not None:
        r.append(f"<i>Per confronto: stanotte in un'ora qualunque il prezzo si è mosso di almeno {str(PREZZO_MOSSA).replace('.', ',')}% nel {a['base_pct']}% dei casi. "
                 "Un fatto conta solo se è seguito da movimenti più spesso di così.</i>")
    st = storico(d)
    if st:
        r.append('<i>Finora: ' + '; '.join(
            f"{NOMI[k]} seguiti da un movimento {v['seguiti']} volte su {v['n']}"
            + (f" (per caso: {round(sum(v['base'])/len(v['base']))}%)" if v['base'] else '') for k, v in st.items())
            + ('. Troppo pochi casi per dire se serve.' if sum(v['n'] for v in st.values()) < 30 else '.') + '</i>')
    return '\n'.join(r)

# --- ciclo ----------------------------------------------------------------------------------------------------
def ciclo():
    print('Guardiano notturno in ascolto (1–6).')
    giro = 0
    while True:
        now = datetime.now(UTC); h = now.astimezone(ROME).hour; data = notte_di(now)
        d = carica()
        if INIZIO <= h < FINE:
            n = d['notti'].setdefault(data, {'eventi': [], 'stable': [], 'oi': [], 'blocchi': []})
            blocchi(d, n, now)
            if giro % 5 == 0: oi(n, now)
            if giro % 30 == 0: stable(n, now)
            salva(d); giro += 1
        elif h >= FINE and data in d['notti'] and 'analisi' not in d['notti'][data]:
            analizza(d, data); salva(d)
        else: giro = 0
        time.sleep(60)

if __name__ == '__main__':
    if '--riassunto' in sys.argv: print(riassunto(sys.argv[2] if len(sys.argv) > 2 else None))
    elif '--analizza' in sys.argv:
        d = carica(); analizza(d, sys.argv[2]); salva(d)
    else: ciclo()
