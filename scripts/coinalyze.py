"""Liquidazioni delle ultime 24 ore su più exchange, da Coinalyze (chiave COINALYZE_KEY).

Somma i perpetui BTC in USDT, USD e USDC, su 24 barre orarie chiuse. l = long liquidati, s = short liquidati.
La convenzione si controlla ogni volta con Gate.io, che i lati li dichiara: se risultano invertiti non si pubblica.
Se Coinalyze non dà Gate.io (succede dal 25/12/2026) il controllo si fa con gli ordini pubblici di OKX, sulle stesse ore.
Eseguito da solo (python coinalyze.py) stampa i contratti letti e il confronto.
"""
import json, math, os, time, urllib.request

BASE = 'https://api.coinalyze.net/v1'
# in ordine di importanza; massimo 20 contratti per richiesta, ognuno vale una chiamata (limite 40 al minuto)
SEDI = ('binance', 'bybit', 'okx', 'bitget', 'hyperliquid', 'gate', 'htx', 'huobi', 'bitmex', 'deribit', 'kraken', 'bitfinex')
MASSIMO = 20


def chiave():
    """Dall'ambiente, altrimenti dal file privato del telefono (mai nel repository)."""
    if os.environ.get('COINALYZE_KEY'):
        return os.environ['COINALYZE_KEY']
    try:
        with open(os.path.expanduser('~/bots/simulatore.env')) as f:
            for riga in f:
                nome, _, valore = riga.strip().removeprefix('export ').partition('=')
                if nome == 'COINALYZE_KEY':
                    return valore.strip().strip('"\'')
    except OSError:
        pass
    return ''


def get(percorso):
    req = urllib.request.Request(BASE + percorso, headers={'api_key': chiave(), 'User-Agent': 'simulatore-bitcoin'})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())


def scegli(mercati, sedi):
    """Perpetui BTC in dollari o stablecoin delle sedi principali, uno per exchange e quotazione."""
    nomi = {x['code']: x['name'] for x in sedi}
    ordine = lambda nome: next((i for i, s in enumerate(SEDI) if nome.lower().startswith(s)), None)
    out, visti = [], set()
    for m in mercati:
        nome = nomi.get(m.get('exchange'), m.get('exchange') or '')
        chiave = (nome, m.get('quote_asset'))
        if (m.get('base_asset') == 'BTC' and m.get('is_perpetual') and m.get('quote_asset') in ('USDT', 'USD', 'USDC')
                and ordine(nome) is not None and chiave not in visti):
            visti.add(chiave)
            out.append((ordine(nome), ('USDT', 'USD', 'USDC').index(m['quote_asset']), m['symbol'], nome, m['quote_asset']))
    return [dict(symbol=s, sede=n, quota=q) for _, _, s, n, q in sorted(out)[:MASSIMO]]


def somma(storia, simboli, inizio, fine):
    """Totali per contratto sulle sole barre chiuse dell'intervallo."""
    out = {}
    for x in storia:
        if x.get('symbol') not in simboli:
            continue
        barre = [b for b in x.get('history', []) if inizio <= b['t'] < fine]
        l, s = sum(float(b['l']) for b in barre), sum(float(b['s']) for b in barre)
        if not (math.isfinite(l) and math.isfinite(s) and l >= 0 and s >= 0):
            raise ValueError('cifre non valide')
        out[x['symbol']] = (l, s)
    return out


def invertiti(totali, contratti, gate):
    """Vero se i lati di Gate.io su Coinalyze combaciano chiaramente meglio al contrario. Errore se non si può controllare."""
    c = next((c for c in contratti if c['sede'].lower().startswith('gate') and c['quota'] == 'USDT'), None)
    if not gate or not c or c['symbol'] not in totali or not gate['long_liq']+gate['short_liq'] > 0:
        raise ValueError('lati non controllabili con Gate.io: cifre non pubblicate')
    l, s = totali[c['symbol']]
    a, b = gate['long_liq'], gate['short_liq']
    dritto, rovescio = abs(l-a)+abs(s-b), abs(l-b)+abs(s-a)
    return rovescio < .5*dritto


def okx_diretto(fine, chiedi, ore=24, pagine=30):
    """Liquidazioni BTC-USDT dichiarate da OKX, ordine per ordine: (long $, short $, inizio), solo ore lette per intero."""
    base = 'https://www.okx.com/api/v5/public/'
    ct = float(chiedi(base + 'instruments?instType=SWAP&instId=BTC-USDT-SWAP')['data'][0]['ctVal'])
    inizio, ordini, vecchio, dopo = fine-ore*3600, [], None, ''
    for _ in range(pagine):
        d = chiedi(base + 'liquidation-orders?instType=SWAP&uly=BTC-USDT&state=filled&limit=100' + dopo)
        det = d['data'][0]['details'] if d.get('data') else []
        if not det:
            break
        ordini += [(int(x['ts'])/1000, x['posSide'], float(x['sz'])*ct*float(x['bkPx'])) for x in det]
        vecchio = min(t for t, _, _ in ordini)
        if vecchio < inizio:
            break
        dopo = f'&after={round(vecchio*1000)}'
    if vecchio is None:
        raise ValueError('OKX non ha dato ordini')
    da = max(inizio, math.ceil(vecchio/3600)*3600)
    lato = lambda nome: sum(v for t, s, v in ordini if s == nome and da <= t < fine)
    return lato('long'), lato('short'), da


def controlla_okx(storia, contratti, fine, chiedi):
    """Errore se i lati di OKX su Coinalyze non combaciano con quelli dichiarati da OKX. Conta la quota dei long, non l'importo."""
    c = next((c for c in contratti if c['sede'].lower().startswith('okx') and c['quota'] == 'USDT'), None)
    a, b, da = okx_diretto(fine, chiedi)
    l, s = somma(storia, {c['symbol']}, da, fine).get(c['symbol'], (0, 0)) if c else (0, 0)
    if not l+s > 0 or not a+b > 0 or fine-da < 6*3600:
        raise ValueError('lati non controllabili né con Gate.io né con OKX: cifre non pubblicate')
    vera, letta = a/(a+b), l/(l+s)
    if abs(vera-.5) < .1:
        raise ValueError('lati non controllabili: su OKX long e short quasi pari, cifre non pubblicate')
    if (vera > .5) != (letta > .5) or abs(letta-vera) > .25:
        raise ValueError('lati long e short diversi da quelli di OKX: cifre non pubblicate')
    return f"OKX diretto, ultime {(fine-da)//3600:.0f} ore: long {a/1e6:.2f} · short {b/1e6:.2f} milioni; Coinalyze long {l/1e6:.2f} · short {s/1e6:.2f}"


def get_pubblico(url):
    """Senza la chiave di Coinalyze: va mandata solo a Coinalyze."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'simulatore-bitcoin'}), timeout=25) as r:
        return json.loads(r.read().decode())


def leggi(gate=None, ora=None, chiedi=get, note=None, chiedi_okx=get_pubblico):
    fine = int(ora or time.time())//3600*3600
    note = [] if note is None else note  # appunti per la prova privata: nessuna chiave, solo contratti e cifre
    contratti = scegli(chiedi('/future-markets'), chiedi('/exchanges'))
    note.append(f"{len(contratti)} contratti scelti: " + ', '.join(f"{c['sede']} {c['quota']}" for c in contratti))
    if not contratti:
        raise ValueError('nessun contratto BTC trovato')
    simboli = {c['symbol'] for c in contratti}
    storia = chiedi(f"/liquidation-history?symbols={','.join(c['symbol'] for c in contratti)}&interval=1hour"
                    f"&from={fine-86400}&to={fine-1}&convert_to_usd=true")
    totali = somma(storia, simboli, fine-86400, fine)
    for c in contratti:
        if c['symbol'] in totali:
            l, s = totali[c['symbol']]
            note.append(f"{c['sede']} {c['quota']}: l {l/1e6:.2f} · s {s/1e6:.2f} milioni")
    note.append('senza risposta: ' + (', '.join(f"{c['sede']} {c['quota']}" for c in contratti if c['symbol'] not in totali) or 'nessuno'))
    if gate:
        note.append(f"Gate.io diretto: long {gate['long_liq']/1e6:.2f} · short {gate['short_liq']/1e6:.2f} milioni")
    gate_usdt = {c['symbol'] for c in contratti if c['sede'].lower().startswith('gate') and c['quota'] == 'USDT'}
    gate_leggibile = any(sum(totali.get(simbolo, (0, 0))) > 0 for simbolo in gate_usdt)
    if not gate_leggibile or not gate or not gate['long_liq'] + gate['short_liq'] > 0:
        note.append(controlla_okx(storia, contratti, fine, chiedi_okx))
    elif invertiti(totali, contratti, gate):
        raise ValueError('lati long e short invertiti rispetto a Gate.io: cifre non pubblicate')
    long_, short = sum(v[0] for v in totali.values()), sum(v[1] for v in totali.values())
    if not long_+short > 0:
        raise ValueError('nessuna liquidazione nei dati: risposta vuota o incompleta')
    sedi = []
    for c in contratti:
        if sum(totali.get(c['symbol'], (0, 0))) > 0 and c['sede'] not in sedi:
            sedi.append(c['sede'])
    return dict(long_liq=round(long_), short_liq=round(short), sedi=sedi, contratti=len(totali),
                dettaglio={c['sede']+' '+c['quota']: totali.get(c['symbol'], (0, 0)) for c in contratti})


if __name__ == '__main__':
    g = json.load(urllib.request.urlopen(urllib.request.Request(
        'https://api.gateio.ws/api/v4/futures/usdt/contract_stats?contract=BTC_USDT&interval=1h&limit=25',
        headers={'User-Agent': 'simulatore-bitcoin'}), timeout=25))
    fine = time.time()//3600*3600
    g = [x for x in g if fine-86400 <= x['time'] < fine]
    gate = dict(long_liq=sum(float(x.get('long_liq_usd_new', x.get('long_liq_usd', 0))) for x in g),
                short_liq=sum(float(x.get('short_liq_usd_new', x.get('short_liq_usd', 0))) for x in g))
    r = leggi(gate)
    print('Gate.io diretto: long %.0f  short %.0f' % (gate['long_liq'], gate['short_liq']))
    for nome, (l, s) in r['dettaglio'].items():
        print(f'{nome}: long {l:.0f}  short {s:.0f}')
    print('TOTALE long %d  short %d, contratti %d' % (r['long_liq'], r['short_liq'], r['contratti']))
