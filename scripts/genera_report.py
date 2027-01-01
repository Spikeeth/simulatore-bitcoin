"""Rifà report.json con dati gratuiti. Ogni fonte è facoltativa: se una non risponde,
la sua sezione resta quella di prima, con la sua data. Non sono consigli finanziari."""
import csv, io, json, math, os, sys, urllib.request
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

ROME = ZoneInfo('Europe/Rome')
HERE = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.join(HERE, '..', 'report.json')
EVENTS = os.path.join(HERE, 'events.json')
STATE = os.path.join(HERE, 'stato.json')
RICEVUTA = os.path.join(HERE, 'ricevuta.json')
HISTORY = os.path.join(HERE, '..', 'history.json')
MESI = 'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split()
# Esiti storici per livello (Coin Metrics, ribassi dal 2012): rendimento a 6 mesi e calo massimo prima di risalire.
LEVELS = [(.90, '10% sotto la media del mercato', [159, -11, 90, 104, -12], -39),
          (.85, '15% sotto la media del mercato', [186, -3, 107, -9], -33),
          (.80, '20% sotto la media del mercato', [39, 107, 76], -22),
          (.75, '25% sotto la media, dove si fermò il ribasso del 2022', [39, 118], -22),
          (.69, '31% sotto la media, dove si fermò il ribasso del 2018', [67], 0)]

def get(url, body=None, text=False, tries=3):
    for k in range(tries):
        try: return _get(url, body, text)
        except Exception:
            if k == tries-1: raise

def _get(url, body=None, text=False):
    testate = {'User-Agent': 'simulatore-bitcoin', 'Content-Type': 'application/json'}
    if url.startswith('https://fred.stlouisfed.org/'): testate = {}  # dal 25/12/2026 FRED non risponde a quel nome: si usa quello normale di Python
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=testate)
    with urllib.request.urlopen(req, timeout=25) as r:
        raw = r.read().decode()
    return raw if text else json.loads(raw)

def it(n, dec=0):
    s = f'{abs(n):,.{dec}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('−' if n < 0 else '') + s
usd = lambda n: it(round(n)) + ' $'
sign = lambda n, dec=0: ('+' if n > 0 else '') + it(n, dec)
giorno = lambda d: f'{d.day} {MESI[d.month-1]}'

def bitcoin():
    k = get('https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1d&limit=64')
    days = [(datetime.fromtimestamp(x[0]/1000, UTC).date(), float(x[1]), float(x[3]), float(x[4]), float(x[2])) for x in k]
    price, prev = days[-1][3], days[-2][3]
    last30 = days[-30:]
    drops = [round(100*(o-l)/o, 1) for _, o, l, *_ in last30]
    worst = max(range(30), key=lambda i: drops[i])
    low = min(last30, key=lambda d: d[2])
    hist = get('https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=PriceUSD&frequency=1d&start_time=2015-01-01&page_size=10000')['data']
    pts = [[r['time'][:10], round(float(r['PriceUSD']), 2 if float(r['PriceUSD']) < 100 else 0)] for r in hist]
    known = {d for d, _ in pts}; pts += [[d.isoformat(), round(c)] for d, _, _, c, *_ in days if d.isoformat() not in known]
    pts = [x for x in pts if x[0] < datetime.now(UTC).date().isoformat()]
    scrivi(HISTORY, {'source': 'Coin Metrics e Binance, chiusure giornaliere in dollari', 'p': sorted(pts)}, separators=(',', ':'))
    top = max(hist, key=lambda r: float(r['PriceUSD']))
    tp, td = float(top['PriceUSD']), date.fromisoformat(top['time'][:10])
    if price > tp: tp, td = price, days[-1][0]
    periodo = ' in 24 ore. '
    try: d1 = float(get('https://data-api.binance.vision/api/v3/ticker/24hr?symbol=BTCUSDT')['priceChangePercent'])
    except Exception as e: periodo = ' dalla chiusura di ieri. '; d1 = 100*(price/prev-1); AVVISI.append(f'Binance 24 ore non letto ({type(e).__name__}): variazione calcolata dalla chiusura di ieri')
    wd = drops[worst]
    rows = [['Prezzo', usd(price), sign(d1, 1) + '%' + periodo + ('Nel breve il prezzo sale.' if d1 > 2 else 'Nel breve il prezzo scende.' if d1 < -2 else 'Poco mosso rispetto a ieri.'), 'up' if d1 > 2 else 'down' if d1 < -2 else 'neutral'],
            ['Dal massimo giornaliero rilevato' if td == days[-1][0] else 'Dalla massima chiusura giornaliera', sign(round(100*(price/tp-1))) + '%', f'{usd(tp)}, {giorno(td)} {td.year}. Dice quanto è lontano il record, non dove andrà.', 'neutral'],
            ['Minimo recente', usd(low[2]), giorno(low[0]) + '. Minimo osservato negli ultimi 30 giorni, inclusa la giornata in corso.', 'neutral'],
            ['Calo maggiore degli ultimi 30 giorni', '−' + it(round(wd)) + '%', giorno(last30[worst][0]) + ', dall’apertura al minimo. ' + ('Cali così forti in un giorno mostrano un mercato nervoso.' if wd >= 8 else 'Nessun crollo forte nell’ultimo mese.'), 'down' if wd >= 8 else 'neutral']]
    ohlc = [{'d': d.isoformat(), 'o': o, 'l': l, 'c': c, 'h': h} for d, o, l, c, h in days[-22:]]
    return dict(price=round(price), ohlc=ohlc, series=[[d.isoformat(), round(c)] for d, _, _, c, *_ in days], drops=drops,
                worstDay={'pct': drops[worst], 'date': last30[worst][0].isoformat()}, rows=rows)

def onchain():
    d = get('https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=PriceUSD,CapMVRVCur&frequency=1d&page_size=400&paging_from=end')['data']
    d = [r for r in d if r.get('CapMVRVCur')]
    last = d[-1]; mvrv = float(last['CapMVRVCur']); realized = float(last['PriceUSD'])/mvrv
    below = 0
    for r in reversed(d):
        if float(r['CapMVRVCur']) >= 1: break
        below += 1
    when = date.fromisoformat(last['time'][:10])
    rows = [['Prezzo medio del mercato', usd(realized), 'Quanto hanno pagato in media, tutti insieme, i possessori di Bitcoin. ' + ('Il prezzo è sotto: in passato, nel lungo periodo, è stata spesso una buona zona per comprare.' if mvrv < 1 else 'Il prezzo è sopra: il mercato nel suo insieme è in guadagno.'), 'up' if mvrv < 1 else 'neutral'],
            ['Prezzo diviso media', it(mvrv, 2), 'Sotto 1 il mercato è in perdita e di solito c’è paura. Sopra 2,5 in passato c’era euforia, spesso vicino ai massimi.', 'up' if mvrv < 1 else 'down' if mvrv > 2.5 else 'neutral'],
            ['Giorni di fila sotto la media', str(below), ('Da quanti giorni il prezzo resta sotto la media pagata dal mercato. Non indica una direzione.' if below else 'Oggi il prezzo è sopra la media pagata dal mercato.'), 'neutral']]
    return dict(realized=round(realized), mvrv=mvrv, below=below, at=when.isoformat(), rows=rows)

def leva(state):
    m, ctx = get('https://api.hyperliquid.xyz/info', {'type': 'metaAndAssetCtxs'})
    i = [a['name'] for a in m['universe']].index('BTC'); c = ctx[i]
    oi, fund = float(c['openInterest']), float(c['funding'])
    today = datetime.now(UTC).date().isoformat(); hist = state.setdefault('oi', {}); hist[today] = oi
    for k in sorted(hist)[:-40]: del hist[k]
    old = [k for k in sorted(hist) if k <= (datetime.now(UTC).date()-timedelta(days=30)).isoformat()]
    change = 100*(oi/hist[old[-1]]-1) if old else None
    lean_oi = 'neutral' if change is None or abs(change) <= 10 else 'down' if change > 10 else 'up'
    rows = [['Posizioni aperte su Hyperliquid', it(oi) + ' BTC', 'Sono le scommesse aperte con la leva. ' + ('La variazione mensile comparirà dopo 30 giorni di dati.' if change is None else sign(round(change)) + '% in un mese: ' + ('più leva vuol dire più rischio di chiusure forzate a catena.' if lean_oi == 'down' else 'la leva si è ridotta, il mercato è più pulito.' if lean_oi == 'up' else 'poco cambiata.')), lean_oi],
            ['Funding, all’ora', it(100*fund, 4) + '%', 'È quanto si pagano a vicenda chi scommette al rialzo e chi al ribasso. Positivo: pagano quelli al rialzo. ' + ('Sotto zero: c’è paura, e spesso è stato un segnale contrario, al rialzo.' if fund < 0 else 'Molto alto: euforia, spesso prima di un calo.' if fund > 0.00003 else 'Basso: né euforia né panico.'), 'up' if fund < 0 else 'down' if fund > 0.00003 else 'neutral']]
    return dict(fund=fund, change=change, rows=rows, oi_hist=dict(hist))

FRED_DOWN = []
AVVISI = []  # ripieghi e dati non letti: finiscono in r['errors'] (pagina) e nei problemi delle fonti, mai in silenzio
def funding_history():
    now = datetime.now(UTC); start = int((now-timedelta(days=365)).timestamp()*1000); rows = []
    while start < now.timestamp()*1000 and len(rows) < 9000:
        part = get('https://api.hyperliquid.xyz/info', {'type': 'fundingHistory', 'coin': 'BTC', 'startTime': start})
        if not part: break
        rows += part; start = part[-1]['time']+1
    r = [float(x['fundingRate']) for x in rows]
    if len(r) < 24*30: raise RuntimeError('storico funding troppo corto')
    month = 24*30; worst = max(sum(r[i:i+month])/month for i in range(0, len(r)-month, 24))
    return {'now': r[-1], 'avg': sum(r)/len(r), 'worst': worst, 'hours': len(r)}

def eurusd():
    d = get('https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?lastNObservations=1&format=jsondata')
    obs = d['dataSets'][0]['series']['0:0:0:0:0']['observations']; k = sorted(obs, key=int)[-1]
    when = d['structure']['dimensions']['observation'][0]['values'][int(k)]['id']
    return {'rate': float(obs[k][0]), 'date': when, 'source': 'BCE'}

def fred(series, start):
    if FRED_DOWN: raise RuntimeError('FRED non risponde')  # se non risponde una volta, non si perde tempo con le altre serie
    try: t = get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd={start}', text=True, tries=2)
    except Exception: FRED_DOWN.append(series); raise
    out = [(r[0], float(r[1])) for r in list(csv.reader(io.StringIO(t)))[1:] if r[1] not in ('', '.')]
    return out

def yahoo(sym):
    d = get(f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1mo&interval=1d')['chart']['result'][0]
    ts, cl = d['timestamp'], d['indicators']['quote'][0]['close']; pts = [(datetime.fromtimestamp(t, UTC).date().isoformat(), c) for t, c in zip(ts, cl) if c]
    return chiuse(pts, datetime.now(UTC))

def chiuse(pts, ora):
    """Toglie la seduta di oggi finché a New York non sono le 16: non è ancora «l'ultima seduta»."""
    ny = ora.astimezone(ZoneInfo('America/New_York'))
    return [p for p in pts if p[0] < ny.date().isoformat() or (p[0] == ny.date().isoformat() and ny.hour >= 16)]

def borsa():
    try: return _borsa(fred)
    except Exception as e:
        AVVISI.append(f'FRED non risponde ({type(e).__name__}): Borsa e titoli di Stato presi da Yahoo Finance')
        # Yahoo dà un mese intero: si parte da 'start' come con FRED, altrimenti «in tre settimane» non è vero
        return _borsa(lambda sid, start: [p for p in yahoo({'SP500': '%5EGSPC', 'NASDAQCOM': '%5EIXIC', 'DGS10': '%5ETNX'}[sid]) if p[0] >= start])

def _borsa(src):
    start = (date.today()-timedelta(days=20)).isoformat()
    sp, nq, y = src('SP500', start), src('NASDAQCOM', start), src('DGS10', start)
    ch = lambda s: 100*(s[-1][1]/s[-2][1]-1)
    L = lambda c: 'up' if c >= 1 else 'down' if c <= -1 else 'neutral'; dy = y[-1][1]-y[0][1]
    rows = [['S&P 500', it(sp[-1][1]), sign(ch(sp), 1) + '% nell’ultima seduta. Bitcoin spesso segue la Borsa americana.', L(ch(sp))],
            ['Nasdaq', it(nq[-1][1]), sign(ch(nq), 1) + '% nell’ultima seduta: sono i titoli tecnologici, i più vicini a Bitcoin.', L(ch(nq))],
            ['Titoli di Stato a 10 anni', it(y[-1][1], 2) + '%', f'Rendimento, {sign(dy, 2)} punti in tre settimane. ' + ('Se sale, le obbligazioni attirano soldi che altrimenti andrebbero su Bitcoin.' if dy > 0.1 else 'Se scende, chi investe torna a cercare rendimenti più alti.' if dy < -0.1 else 'Quasi fermo.'), 'down' if dy > 0.1 else 'up' if dy < -0.1 else 'neutral']]
    return dict(sp=ch(sp), at=sp[-1][0], rows=rows)

def economia(events):
    start = (date.today()-timedelta(days=450)).isoformat()
    try: lo, hi, cpi = fred('DFEDTARL', start), fred('DFEDTARU', start), fred('CPIAUCSL', start)
    except Exception as e:
        AVVISI.append(f'FRED non risponde ({type(e).__name__}): inflazione dal BLS, tassi Fed dal report precedente')
        return economia_bls(events)
    moved = hi[-1][1]-hi[-60][1] if len(hi) > 60 else 0
    yoy = 100*(cpi[-1][1]/cpi[-13][1]-1); m = date.fromisoformat(cpi[-1][0])
    nxt = [datetime.fromisoformat(e['update_at'].replace('Z', '+00:00')) for e in events if e['update_at'] > datetime.now(UTC).isoformat()]
    rows = [['Tassi Fed', it(lo[-1][1], 2) + '–' + it(hi[-1][1], 2) + '%', ('Alzati' if moved > 0 else 'Abbassati' if moved < 0 else 'Fermi') + ' negli ultimi due mesi. ' + ('Il denaro costa di più e chi investe rischia meno.' if moved > 0 else 'Il denaro costa meno e chi investe rischia di più.' if moved < 0 else 'Nessuna spinta nuova.'), 'down' if moved > 0 else 'up' if moved < 0 else 'neutral'],
            ['Inflazione USA', it(yoy, 1) + '%', f'{MESI[m.month-1]}, annua. La Fed punta al 2%: ' + ('se resta alta, i tassi restano alti più a lungo.' if yoy > 3 else 'vicina all’obiettivo, spazio per tassi più bassi.' if yoy < 2.5 else 'non lontana dall’obiettivo.'), 'down' if yoy > 3 else 'up' if yoy < 2.5 else 'neutral']]
    if nxt: rows.append(['Prossime date', ', '.join(str(d.astimezone(ROME).day) for d in nxt[:3]) + ' ' + MESI[nxt[0].astimezone(ROME).month-1], 'Lavoro, inflazione, decisione Fed. In quei giorni il prezzo si muove di più, in un senso o nell’altro.', 'neutral'])
    return dict(moved=moved, yoy=yoy, rows=rows)

def sentimento():
    rows = []
    f = get('https://api.alternative.me/fng/?limit=1')['data'][0]; v = int(f['value'])
    rows.append(['Indice paura e avidità', f'{v} su 100', 'Misura l’umore del mercato. ' + ('Paura forte: in passato spesso un buon momento per chi compra con calma.' if v <= 25 else 'Avidità forte: spesso vicino a un massimo.' if v >= 75 else 'Umore nella media.'), 'up' if v <= 25 else 'down' if v >= 75 else 'neutral'])
    try:
        c = get('https://stablecoins.llama.fi/stablecoincharts/all'); now_, old_ = c[-1]['totalCirculatingUSD']['peggedUSD'], c[-31]['totalCirculatingUSD']['peggedUSD']; ch = 100*(now_/old_-1)
        rows.append(['Stablecoin in circolazione', it(now_/1e9) + ' miliardi\u00a0$', sign(ch, 1) + '% in un mese. Sono dollari digitali pronti a comprare crypto: ' + ('se crescono, c’è più liquidità in arrivo.' if ch > 1 else 'se calano, la liquidità esce.' if ch < -1 else 'quasi fermi.'), 'up' if ch > 1 else 'down' if ch < -1 else 'neutral'])
    except Exception as e: AVVISI.append(f'Stablecoin (DefiLlama) non lette: {type(e).__name__}: {e}'[:200])
    try:
        d = fred('DTWEXBGS', (date.today()-timedelta(days=45)).isoformat()); ch = 100*(d[-1][1]/d[0][1]-1)
        rows.append(['Forza del dollaro', sign(ch, 1) + '%', 'Variazione in sei settimane. ' + ('Quando il dollaro si rafforza, di solito Bitcoin soffre.' if ch > 1 else 'Un dollaro più debole di solito aiuta Bitcoin.' if ch < -1 else 'Quasi fermo.'), 'down' if ch > 1 else 'up' if ch < -1 else 'neutral'])
    except Exception as e: AVVISI.append(f'Forza del dollaro (FRED) non letta: {type(e).__name__}: {e}'[:200])
    return dict(rows=rows)

def economia_bls(events):
    # FRED non risponde: inflazione dal Bureau of Labor Statistics; i tassi Fed restano quelli dell'ultimo report, con la loro data
    d = [x for x in get('https://api.bls.gov/publicAPI/v1/timeseries/data/CUUR0000SA0')['Results']['series'][0]['data'] if x['period'] != 'M13']  # M13 = media annuale, non un mese
    cur, prev = d[0], next(x for x in d if x['year'] == str(int(d[0]['year'])-1) and x['period'] == d[0]['period'])
    yoy = 100*(float(cur['value'])/float(prev['value'])-1); m = int(cur['period'][1:])
    old = json.load(open(REPORT)); eco = next((g for g in old['groups'] if g['name'] == 'Economia'), {})
    # i tassi restano quelli vecchi: lo si dice nella riga, con la data del dato, invece di presentarli come di oggi
    quando = giorno(date.fromisoformat(eco['at'][:10])) if eco.get('at') else 'un report precedente'
    # se la riga era già di ripiego tiene la sua data vera (non quella dell'ultimo report); un dato vecchio non vota (neutral)
    rows = [[r[0], r[1], r[2] if r[2].startswith('Dato del ') else f'Dato del {quando}: FRED non risponde e i tassi non sono stati ricontrollati. ' + r[2].split('. ', 1)[-1], 'neutral'] for r in eco.get('rows', []) if r[0] == 'Tassi Fed']
    rows.append(['Inflazione USA', it(yoy, 1) + '%', f'{MESI[m-1]}, annua (BLS). La Fed punta al 2%: ' + ('se resta alta, i tassi restano alti più a lungo.' if yoy > 3 else 'vicina all’obiettivo, spazio per tassi più bassi.' if yoy < 2.5 else 'non lontana dall’obiettivo.'), 'down' if yoy > 3 else 'up' if yoy < 2.5 else 'neutral'])
    nxt = [datetime.fromisoformat(e['update_at'].replace('Z', '+00:00')) for e in events if e['update_at'] > datetime.now(UTC).isoformat()]
    if nxt: rows.append(['Prossime date', ', '.join(str(x.astimezone(ROME).day) for x in nxt[:3]) + ' ' + MESI[nxt[0].astimezone(ROME).month-1], 'Lavoro, inflazione, decisione Fed. In quei giorni il prezzo si muove di più, in un senso o nell’altro.', 'neutral'])
    return dict(moved=0, yoy=yoy, rows=rows)

def build(force=False, turno=None):
    old = json.load(open(REPORT)); events = json.load(open(EVENTS))['events']
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    now = datetime.now(UTC); r = dict(old); groups = {g['name']: g for g in old['groups']}; got = {}; errors = []
    for name, fn in [('Bitcoin', bitcoin), ('On-chain', onchain), ('Leva nel mercato', lambda: leva(state)),
                     ('Borsa americana', borsa), ('Umore e liquidità', sentimento), ('Economia', lambda: economia(events))]:
        try: got[name] = fn()
        except Exception as e: errors.append(f'{name}: {e}')
    try:
        import etf
        r['etf'] = etf.leggi(get)
        got['ETF americani'] = etf.riga(r['etf'])
    except Exception as e: r.pop('etf', None); errors.append(f'ETF americani: {e}')
    for key, fn in (('funding', funding_history), ('eurusd', eurusd)):
        try: r[key] = fn()
        except Exception as e: errors.append(f'{key}: {e}')
    if 'Bitcoin' not in got:
        import problemi; problemi.esito('report: prezzo Bitcoin', '; '.join(errors), chi='report Bitcoin')
        sys.exit('Prezzo non disponibile, report non aggiornato: ' + '; '.join(errors))
    b = got['Bitcoin']; r.update(price=b['price'], series=b['series'], drops=b['drops'], worstDay=b['worstDay'], updated=now.strftime('%Y-%m-%dT%H:%M:00Z'))
    stamp = {'Bitcoin': r['updated'], 'Leva nel mercato': r['updated'], 'On-chain': got.get('On-chain', {}).get('at'),
             'Borsa americana': got.get('Borsa americana', {}).get('at'), 'ETF americani': got.get('ETF americani', {}).get('at'), 'Economia': now.date().isoformat(), 'Umore e liquidità': now.date().isoformat()}
    for name, g in got.items(): groups[name] = {'name': name, 'rows': g['rows'], 'at': stamp[name], 'fast': name in ('Bitcoin', 'Leva nel mercato')}
    # sezioni senza fonte automatica (per esempio gli ETF): restano con la loro data finché hanno meno di 7 giorni
    keep = lambda g: g['name'] in got or (now.date()-date.fromisoformat(g['at'][:10])).days <= 7
    r['groups'] = [g for g in groups.values() if keep(g)]
    if 'On-chain' in got:
        r['realized'] = got['On-chain']['realized']
        for row in groups['On-chain']['rows']:  # il rapporto si calcola con il prezzo di adesso, non con quello di ieri
            if row[0] == 'Prezzo medio del mercato': row[3] = 'neutral'
            if row[0] == 'Prezzo diviso media': m = r['price']/r['realized']; row[1] = it(m, 2); row[3] = 'up' if m < 1 else 'down' if m > 2.5 else 'neutral'
    P, M = r['price'], r['realized']; gap = 100*(1-P/M)
    r['headline'] = f'Bitcoin a {usd(P)} al momento del report'
    r['summary'] = f'Prezzo realizzato {usd(M)}. Scostamento di Bitcoin {sign(-gap, 1)}%. Il prezzo realizzato stima il valore medio a cui i bitcoin si sono mossi per l’ultima volta.'
    pro, con = [], []
    (pro if P < M else con).append('Prezzo sotto la media pagata dal mercato.' if P < M else f'Prezzo sopra la media pagata dal mercato del {it(round(-gap))}%.')
    if 'Leva nel mercato' in got:
        f = got['Leva nel mercato']['fund']; c = got['Leva nel mercato']['change']
        if f <= 0: pro.append('Funding a zero o negativo: poca euforia, molti scommettono al ribasso.')
        elif f > 0.00003: con.append('Funding alto: molti pagano per stare al rialzo, segno di euforia.')
        else: pro.append('Il costo orario per mantenere una posizione long è basso.')
        if c is not None and c > 10: con.append(f'Le posizioni aperte con la leva sono cresciute del {it(round(c))}% in un mese: più rischio di chiusure forzate.')
    if 'Borsa americana' in got:
        s = got['Borsa americana']['sp']
        if s <= -1.5: con.append(f'Borsa americana in calo del {it(abs(s),1)}% nell’ultima seduta.')
        elif s >= 1: pro.append(f'Borsa americana in rialzo del {it(s,1)}% nell’ultima seduta.')
    if 'Economia' in got:
        e = got['Economia']
        if e['moved'] > 0: con.append('La Fed ha alzato i tassi negli ultimi due mesi.')
        elif e['moved'] < 0: pro.append('La Fed ha abbassato i tassi negli ultimi due mesi.')
        if e['yoy'] > 3: con.append(f'Inflazione americana al {it(e["yoy"],1)}%, lontana dall’obiettivo del 2%.')
    for g in r['groups']:  # i segnali delle sezioni rimaste dal report precedente contano lo stesso
        if g['name'] not in got and g['name'] != 'Prezzo':
            for row in g['rows']:
                if len(row) > 3 and row[3] in ('up', 'down') and len(pro)+len(con) < 8: (pro if row[3] == 'up' else con).append(f"{g['name']}, {row[0][0].lower() + row[0][1:]} {row[1]}: {row[2].split('. ')[-1].rstrip('.')[0].lower() + row[2].split('. ')[-1].rstrip('.')[1:]} (dato " + ('dell’' if giorno(date.fromisoformat(g['at'][:10]))[:2] in ('1 ','8 ','11') else 'del ') + giorno(date.fromisoformat(g['at'][:10])) + ").")
    r['pro'], r['con'] = pro or ['Nessun segnale chiaro a favore oggi.'], con or ['Nessun segnale chiaro contro oggi.']
    r['unknown'] = ['Il prezzo realizzato non identifica un minimo di mercato.', 'Nei nostri test nessuna regola d’ingresso è risultata affidabile.', 'Il report è scritto da regole fisse sui numeri, non da una persona.']
    r['levels'] = [{'price': round(M*k/50)*50, 'ratio': k, 'why': w, 'after': a, 'low': l} for k, w, a, l in LEVELS]
    r['sources'] = 'Prezzi Binance. Massimo storico e media del mercato Coin Metrics. Leva e funding Hyperliquid. Borsa, tassi, inflazione e dollaro FRED (St. Louis Fed). Paura e avidità alternative.me. Stablecoin DefiLlama. Flussi ETF TFTC (dati SoSoValue). Liquidazioni già avvenute Gate.io, zone Hyperliquid. Storico dei ribassi calcolato su Coin Metrics.'
    r['extra'] = [{'at': e['update_at'], 'why': e['why']} for e in events if e['update_at'] > now.isoformat()]
    try:
        r.pop("verifica", None)
        r.pop("liqmap", None)
        import verifica
        try: dv = get('https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC&resolution=3600&start_timestamp=%d&end_timestamp=%d' % ((now.timestamp()-86400)*1000, now.timestamp()*1000))['result']['data'][-1][4]
        except Exception as e: dv = None; AVVISI.append(f'Deribit DVOL non letto ({type(e).__name__}): fasce calcolate con la volatilità degli ultimi 30 giorni')
        hist = json.load(open(HISTORY))['p']; lv = got.get('Leva nel mercato', {})
        try: gt = verifica.gate(get)
        except Exception as e: gt = None; errors.append(f'Gate.io: {e}')
        r['gate'] = gt
        r.pop('liquidati', None)
        try:
            import coinalyze
            if coinalyze.chiave(): r['liquidati'] = coinalyze.leggi(gt)
        except Exception as e: errors.append(f'Coinalyze: {e}')
        try:
            import liqmap
            r['liqmap'] = liqmap.build(get, P, (lv.get('oi_hist') or {}).get(now.date().isoformat()))
        except Exception as e: errors.append(f'mappa liquidazioni: {e}')
        r['verifica'] = verifica.update(hist, b.get('ohlc'), P, dv, lv.get('oi_hist', state.get('oi', {})), lv.get('fund'), events, now.date().isoformat(), gt, r.get('liqmap'), r, get, salva='--prova' not in sys.argv, turno=turno)
    except Exception as e: errors.append(f'verifica: {e}')
    if (r.get('verifica') or {}).get('vecchie'):
        for lato in ('pro','con'):
            r[lato] = [t for t in r[lato] if not any(t.startswith(nome+',') for nome in r['verifica']['vecchie'])] or ['Nessun altro segnale recente.']
        errors.append('Fonti escluse dai segnali per ritardo — ' + ', '.join(r['verifica']['vecchie']))
    import medie
    try:
        chiuse4h = medie.chiuse(get, '4h')
        r['spot4h'] = [[t, o, h, l, c] for t, h, l, c, o in chiuse4h]
    except Exception as e:
        errors.append(f'Candele del grafico a 4 ore: {e}')
    errors += AVVISI
    yb, bl = any('presi da Yahoo' in a for a in AVVISI), any('inflazione dal BLS' in a for a in AVVISI)
    if yb or bl:  # la riga delle fonti dice da dove vengono davvero i numeri di oggi
        r['sources'] = r['sources'].replace('Borsa, tassi, inflazione e dollaro FRED (St. Louis Fed).', 'FRED (St. Louis Fed) non rispondeva: ' + ('Borsa e titoli di Stato da Yahoo Finance' if yb else 'Borsa FRED') + ', ' + ('inflazione dal BLS e tassi Fed del report precedente' if bl else 'tassi e inflazione FRED') + ', dollaro FRED se letto.')
    import problemi  # ogni sezione: letta bene o no, e il proprietario lo sa (messaggio privato dopo 2 fallimenti di fila)
    for f in ('Bitcoin', 'On-chain', 'Leva nel mercato', 'Borsa americana', 'Umore e liquidità', 'Economia', 'ETF americani', 'funding', 'eurusd', 'Gate.io', 'mappa liquidazioni', 'Coinalyze', 'verifica'):
        problemi.esito('report: ' + f, next((x for x in errors if x.startswith(f + ':')), None), chi='report Bitcoin')
    for k in ('Binance 24 ore', 'FRED non risponde', 'Stablecoin (DefiLlama)', 'Forza del dollaro (FRED)', 'Deribit DVOL'):
        problemi.esito('report: ' + k, next((a for a in AVVISI if a.startswith(k)), None), chi='report Bitcoin')
    r['auto'] = True; r['dailyAt'] = '07:00'; r['errors'] = errors
    state['last'] = r['updated']; scrivi(STATE, state)
    scrivi(REPORT, r, ensure_ascii=False, indent=1)  # per ultimo: se qualcosa fallisce prima, due() rifà il report
    print('Report aggiornato', r['updated'], 'prezzo', P, 'media', M, 'errori:', errors or 'nessuno')

PAGE = 'https://spikeeth.github.io/simulatore-bitcoin/'
# Pulsanti di voto sotto ogni messaggio: i numeri li aggiorna scripts/feedback.py, che gira sul server di casa.
PULSANTI = {'inline_keyboard': [[{'text': '👍 Utile', 'callback_data': 'fb:u'}, {'text': '👎 Non utile', 'callback_data': 'fb:n'}]]}
def telegram(text):
    """Avvisi nel canale pubblico: uguali per tutti, nessun dato personale. Restituisce il numero del messaggio, o False."""
    token, chat = os.environ.get('TELEGRAM_CANALE_TOKEN'), os.environ.get('TELEGRAM_CANALE')
    if not token or not chat: print('Canale Telegram non configurato: nessun avviso inviato.'); return False
    try:
        risposta = get(f'https://api.telegram.org/bot{token}/sendMessage', {'chat_id': chat, 'text': text, 'parse_mode': 'HTML', 'disable_web_page_preview': True, 'reply_markup': PULSANTI}, tries=1)
        if risposta.get('ok') is not True: return False
        return (risposta.get('result') or {}).get('message_id') or True
    except Exception as e: print('Avviso non inviato:', type(e).__name__); return False

def scrivi(path, data, **formato):
    """Scrittura atomica: un arresto a metà o il disco pieno non lasciano file rotti."""
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(data, f, **(formato or {'indent': 1}))
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + '.tmp', path)

def recupera(path):
    """Se il file non si legge, rimette l'ultima versione buona salvata in git e avvisa Eric in privato."""
    import valida
    try:
        with open(path, encoding='utf-8') as f: valida.controlla(f.read(), path)
        return False
    except (OSError, ValueError) as e: errore = e
    import subprocess, problemi
    cartella, nome = os.path.split(os.path.abspath(path))
    git = lambda *a: subprocess.run(['git', '-C', cartella, *a], capture_output=True, check=True, timeout=60).stdout.decode('utf-8')
    for c in git('log', '-20', '--format=%H', '--', nome).split():
        try: data = valida.controlla(git('show', f'{c}:./{nome}'), nome)
        except (ValueError, subprocess.CalledProcessError): continue
        scrivi(path, data, ensure_ascii=False, **({'separators': (',', ':')} if path == HISTORY else {'indent': 1}))
        problemi._invia(f'⚠️ {nome} era illeggibile ({type(errore).__name__}): ripristinata la copia salvata {c[:7]}.')
        return True
    raise errore

def ripristina():
    """Un recupero fallito non ferma il giro: lo storico si riscarica da solo in bitcoin()."""
    for file in (REPORT, HISTORY):
        try: recupera(file)
        except Exception as e: print('Recupero non riuscito:', os.path.basename(file), type(e).__name__, e)

def applica_ricevuta():
    """Riporta nello stato, nelle verifiche e nel Trade test un invio confermato. Si può ripetere senza danni."""
    if not os.path.exists(RICEVUTA): return
    with open(RICEVUTA) as f: x = json.load(f)
    st = json.load(open(STATE)) if os.path.exists(STATE) else {}
    st[x['turno']] = max(st.get(x['turno'], ''), x['giorno'])
    viste = st.get('medie_scritte', [])
    st['medie_scritte'] = (viste + [k for k in x['chiavi'] if k not in viste])[-300:]
    scrivi(STATE, st)
    import verifica
    if x['turno'] != 'test':  # le prove non entrano nelle verifiche e nei punteggi
        verifica.segna_pubblicata(x['at'], x['eventi'])
    import problemi
    try:
        import trade_test
        trade_test.conferma(x['at'], x['inviato'], x['messaggio'])
    except Exception as e:  # il Trade test non ferma i report; la ricevuta resta e si riprova al giro dopo
        problemi.esito('Trade test: registrazione', e, chi='report Bitcoin')
        return
    problemi.esito('Trade test: registrazione', None, chi='report Bitcoin')
    os.remove(RICEVUTA)

def controllato(r, testo, turno=None):
    """Regola di Eric: nessun messaggio esce senza controllo. Se qualcosa non torna non si invia e si riprova al giro dopo."""
    import controlli, problemi
    trovati = controlli.problemi(r, testo, turno)
    problemi.esito(f"controllo prima dell'invio ({turno or 'avviso'})", '; '.join(trovati) or None, chi='report Bitcoin')
    if trovati:
        print('INVIO BLOCCATO:', ' | '.join(trovati))
        return False
    return True

def avvisi(r, old_price, why):
    def invia(testo):
        if controllato(r, testo):
            telegram(testo)
    note = '\n\n<i>Non sono consigli finanziari: sono dati messi in fila.</i>\n' + PAGE
    crossed = [l for l in r['levels'] if old_price > l['price'] >= r['price']]
    for l in crossed: invia(f"🎯 <b>Bitcoin a {usd(r['price'])}</b>: ha raggiunto la zona {l['why'].lower()} ({usd(l['price'])}).\nIn passato da qui, sei mesi dopo: " + ', '.join(sign(a) + '%' for a in l['after']) + '.' + note)
    if why.startswith('movimento'):
        ch = 100*(r['price']/old_price-1); invia(f"⚡ <b>Bitcoin {'su' if ch > 0 else 'giù'} del {it(abs(ch), 1)}%</b> dall’ultimo report: ora {usd(r['price'])}." + note)
    elif why in ('mattina', 'sera', 'test'):
        import diario
        st = json.load(open(STATE)) if os.path.exists(STATE) else {}
        import medie, problemi
        try:
            tutti = medie.leggi(get, r['verifica'].get('prezzo_base', r['price']))
            problemi.esito('Binance candele 1d e 4h (medie mobili)', None, chi='report Bitcoin')
        except Exception as e:
            tutti = []
            problemi.esito('Binance candele 1d e 4h (medie mobili)', e, chi='report Bitcoin')
        r['medie_eventi'] = medie.nuovi(tutti, st.get('medie_scritte', []))
        avvisi_privati = []
        if not (r.get('verifica') or {}).get('precedente'):
            avvisi_privati.append('Nessun report precedente con invio confermato. Confronto omesso.')
        try:
            r['mercato_breve'] = diario.mercato(get, r['verifica'], why == 'sera')
        except Exception as errore:
            avvisi_privati.append(f'Candele Binance non verificabili ({type(errore).__name__}). Variazioni e sintesi omesse.')
        import trade_test
        blocco = ''
        try:
            blocco = trade_test.prepara(r, why, salva='--prova' not in sys.argv)
        except Exception as errore:
            avvisi_privati.append(f'Trade test non preparato ({type(errore).__name__}: {errore}).')
        testo = diario.report_mattino(r, sera=why == 'sera', medie=medie.frasi(r['medie_eventi'], usd), trade=blocco)
        if why == 'test':
            testo = '🆕 <b>NUOVO REPORT TEST</b>\n\n' + testo.replace('☀️ Bitcoin · Report del mattino', '📊 Bitcoin · Report', 1)
        if not controllato(r, testo, why):
            return  # turno non segnato: al prossimo giro si rifanno dati, previsione e controllo
        inviato = telegram(testo)
        if not inviato:
            return  # invio fallito: si riprova al prossimo giro
        if '--prova' not in sys.argv:
            scrivi(RICEVUTA, dict(turno=why, giorno=datetime.now(ROME).date().isoformat(), at=r['verifica']['at'],
                                  eventi=r['medie_eventi'], chiavi=[medie.chiave(e) for e in r['medie_eventi']],
                                  messaggio=None if inviato is True else inviato, inviato=datetime.now(UTC).isoformat()))
            try:
                applica_ricevuta()
            except Exception as errore:
                avvisi_privati.append(f'Ricevuta non applicata ({type(errore).__name__}): si riprova al prossimo giro.')
            if avvisi_privati:
                problemi._invia(f"Report {why} · " + " ".join(avvisi_privati))
    elif not crossed:
        t = datetime.fromisoformat(r['updated'].replace('Z', '+00:00')).astimezone(ROME).strftime('%H:%M')
        invia(f"📊 <b>Report Bitcoin delle {t}</b>" + (f" ({why.split(': ', 1)[1]})" if why.startswith('evento') else '') + f"\n{r['headline']}.\nPrezzo {usd(r['price'])}, media pagata dal mercato {usd(r['realized'])}.\nZone proposte: " + ', '.join(usd(l['price']) for l in r['levels']) + '.' + extra(r) + note)

def extra(r):
    """Tre scenari plausibili a 7 giorni, dai movimenti passati di Bitcoin: la fascia centrale contiene metà dei casi, ognuno dei due lati un quarto."""
    out, v, m = '', r.get('verifica') or {}, r.get('liqmap') or {}
    if v.get('band') and len(v['band']) > 7:
        b = v['band'][7]; r100 = lambda x: usd(round(x/100)*100)
        bl, bs = m.get('bigLong'), m.get('bigShort')
        out += '\n\n<b>Scenari plausibili a 7 giorni</b> (dai dati, non sono previsioni):'
        out += f"\n🟢⬆️ <b>Rialzo</b>, 1 caso su 4: sopra {r100(b[3])}, fino a circa {r100(b[4])} nei casi più forti."
        out += f"\n🟡↔️ <b>Laterale</b>, 1 caso su 2: fra {r100(b[1])} e {r100(b[3])}, centro {r100(b[2])}."
        out += f"\n🔴⬇️ <b>Ribasso</b>, 1 caso su 4: sotto {r100(b[1])}, fino a circa {r100(b[0])} nei casi più forti."
    import liquidazioni
    for blocco in (liquidazioni.zone(m, r['price']), liquidazioni.fatte(r.get('liquidati'), r.get('gate'))):
        if blocco: out += '\n\n' + blocco
    return out

PROVA_UFFICIALE = '2026-12-24'  # chiesta da Eric: un report nel canale alle 14, una volta sola

def prova_ufficiale(now, state):
    ora = now.astimezone(ROME)
    return (ora.date().isoformat() == PROVA_UFFICIALE and '13:55' <= f'{ora:%H:%M}' < '16:00'
            and state.get('test', '') < PROVA_UFFICIALE)

def due():
    """Decide se è ora: le 7 italiane, un'ora dopo un evento, o un movimento forte del prezzo."""
    old = json.load(open(REPORT)); events = json.load(open(EVENTS))['events']; now = datetime.now(UTC)
    last = datetime.fromisoformat(old['updated'].replace('Z', '+00:00'))
    local = (now + timedelta(minutes=10)).astimezone(ROME)  # parte 10 minuti prima: raccogliere i dati richiede alcuni minuti
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    if prova_ufficiale(now, state): return 'test'
    # il report del mattino si segna a parte: un report manuale dopo mezzanotte non lo deve far saltare
    if local.hour >= 21 and state.get('sera', '') < local.date().isoformat(): return 'sera'
    if 7 <= local.hour < 21 and state.get('mattina', '') < local.date().isoformat(): return 'mattina'
    for e in events:
        t = datetime.fromisoformat(e['update_at'].replace('Z', '+00:00'))
        if t <= now < t+timedelta(hours=2) and last < t: return 'evento: ' + e['why']
    try:
        p = float(get('https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT')['price'])
        if abs(p/old['price']-1) > .05 and now-last > timedelta(hours=1): return f'movimento forte: {p:.0f}'
    except Exception: pass
    return None

if __name__ == '__main__':
    if '--prova' in sys.argv:
        import diario, verifica
        with open(REPORT) as file:
            esempio = json.load(file)
        with open(HISTORY) as file:
            storico = json.load(file)['p']
        sera = '--sera' in sys.argv
        esempio['verifica'] = verifica.update(
            storico, [], esempio['price'], None, {}, None, [], datetime.now(UTC).date().isoformat(),
            None, None, esempio, get, salva=False, turno='sera' if sera else 'mattina')
        print('ANTEPRIMA · volatilità storica e ultima chiusura Binance disponibile')
        print(diario.report_mattino(esempio, sera=sera))
        sys.exit(0)
    ripristina()
    if len(sys.argv) == 1 and os.getenv('FEEDBACK_ADMIN'):
        try:
            import anteprima
            anteprima.una_volta(get)
        except Exception as errore:
            print('Anteprima privata non confermata', type(errore).__name__)
    if '--prova' not in sys.argv:
        try:
            applica_ricevuta()  # prima di tutto: recupera un invio confermato rimasto a metà
        except Exception as errore:
            import problemi
            problemi.esito('ricevuta di invio', errore, chi='report Bitcoin')
        try:
            import trade_test
            trade_test.aggiorna(get)
        except Exception as errore:
            print('Trade test non aggiornato', type(errore).__name__, errore)
    why = 'mattina' if '--mattina' in sys.argv else 'sera' if '--sera' in sys.argv else 'manuale' if '--forza' in sys.argv else due()
    if not why: print('Niente da aggiornare.'); sys.exit(0)
    print('Aggiorno:', why); before = json.load(open(REPORT))['price']; build(turno=why); avvisi(json.load(open(REPORT)), before, why)
