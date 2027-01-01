"""Esperimento privato BTC. Il canale pubblico non è mai una destinazione."""
import fcntl
import hashlib
import json
import math
import os
import time
from datetime import datetime, UTC
from pathlib import Path
from threading import Thread
from zoneinfo import ZoneInfo

from arbitro import URL
from genera_report import get, REPORT, usd, it

ROME = ZoneInfo('Europe/Rome')
ROOT = Path.home() / '.local' / 'state' / 'btc-squeeze'
TV = 'https://www.tradingview.com/chart/?symbol=BINANCE%3ABTCUSDT&interval=5'
CHECKS = (5, 15, 30, 60, 120, 240)
WEEK = 7*86400
TTL = 90*60


def stamp(t):
    return datetime.fromtimestamp(t, ROME).strftime('%d/%m %H:%M')


def map_time(m):
    return int(datetime.fromisoformat(m['at']).timestamp())


def bars(raw, start, n):
    if len(raw) != n:
        raise ValueError('serie incompleta')
    result = []
    for i, x in enumerate(raw):
        o, h, l, c, volume, buy = map(float, [*x[1:6], x[9]])
        if (x[0] != (start+i*60)*1000 or x[6] != x[0]+59999 or
                not (0 < l <= min(o,c) <= max(o,c) <= h < math.inf and 0 <= buy <= volume < math.inf)):
            raise ValueError('candela non valida')
        result.append((o,h,l,c,volume,buy))
    return result


def read(start, n):
    url = f'{URL}&startTime={start*1000}&endTime={(start+60*n)*1000-1}&limit={n}'
    return bars(get(url, tries=1), start, n)


def detect(k, m, end):
    """Trenta minuti di riferimento, cinque di osservazione. Solo candele chiuse."""
    age = end-map_time(m)
    if len(k)<35 or not 0 <= age <= TTL or not .1 <= (m.get('coverage') or 0) <= 1:
        return
    base, recent = k[-35:-5], k[-5:]
    high, low = max(x[1] for x in base), min(x[2] for x in base)
    price = recent[-1][3]
    volume = sum(x[4] for x in recent)
    if not volume or not .001 <= (high-low)/price <= .015:
        return
    buy = sum(x[5] for x in recent)/volume
    delta = price/recent[0][0]-1
    if buy >= .65 and -.002 <= delta <= .0005:
        side, trigger, stop, col = -1, low, high, 2
    elif buy <= .35 and -.0005 <= delta <= .002:
        side, trigger, stop, col = 1, high, low, 3
    else:
        return
    if not low < price < high or abs(trigger/price-1) > .003:
        return
    if any(not low < x[3] < high for x in recent):
        return
    # Non riutilizzare una zona già raggiunta dopo la rilevazione.
    since = k[-(age//60+1):]
    if len(since) < age//60:
        return
    options = []
    for zone in m['levels']:
        target = zone[0] if side == 1 else zone[1]
        if (zone[col] >= 500 and 0 < side*(target-trigger)
                and .003 <= abs(target/price-1) <= .01
                and all(x[1] < target if side == 1 else x[2] > target for x in since)):
            options.append(zone)
    if not options:
        return
    z = max(options, key=lambda x:x[col])
    return dict(at=end, price=price, buy=buy, delta=delta, side=side, trigger=trigger,
                stop=stop, target=z[0] if side==1 else z[1], zone=z[:2], btc=z[col],
                map_at=m['at'], coverage=m['coverage'], version=1)


def evaluate(s, k):
    """Ordine degli eventi su minuti interi successivi alla consegna."""
    d = s['side']
    status, confirmation, hit = 'scaduto', None, None
    for i, (_,h,l,c,*_) in enumerate(k,1):
        loss = l <= s['stop'] if d==1 else h >= s['stop']
        win = h >= s['target'] if d==1 else l <= s['target']
        if loss or win:
            hit = i
            if loss and win:
                status = 'ambiguo'
            elif loss:
                status = 'invalidato'
            elif confirmation is None:
                status = 'obiettivo prima della conferma'
            else:
                status = 'obiettivo raggiunto'
            break
        if d*(c-s['trigger']) > 0 and confirmation is None:
            confirmation = i
    return dict(status=status, confirmation=confirmation, hit=hit,
                high=max(x[1] for x in k), low=min(x[2] for x in k), close=k[-1][3])


def alert(s):
    up = s['side']==1
    label = '🟢 LONG · possibile short squeeze' if up else '🔴 SHORT · rischio di liquidazioni long'
    pressure = 'vendite' if up else 'acquisti'
    share = 1-s['buy'] if up else s['buy']
    return (f"🧪 {label}\nBTC/USDT spot Binance · {stamp(s['at'])} · {usd(s['price'])}\n\n"
            f"Ultimi 5 minuti · {pressure} aggressivi sul {it(100*share,1)}% del volume, "
            f"variazione del prezzo {it(s['delta']*100,2)}%. Possibile assorbimento.\n"
            f"Hyperliquid · {it(s['btc'],0)} BTC potenzialmente liquidabili tra {usd(s['zone'][0])} e "
            f"{usd(s['zone'][1])} nel campione del {stamp(map_time({'at':s['map_at']}))} "
            f"(copertura {it(s['coverage']*100,1)}%).\n\n"
            f"Conferma con chiusura a 1 minuto {'sopra' if up else 'sotto'} {usd(s['trigger'])}.\n"
            f"Obiettivo {usd(s['target'])} · Invalidazione {usd(s['stop'])}.\n"
            "Verifica tra 60 minuti. Ipotesi sperimentale, nessuna liquidazione confermata.")


def result(s, r):
    if r['status']=='minuto parziale':
        return '🧪 Esito ambiguo. Un livello è stato raggiunto nel minuto di invio. Non posso stabilire se prima o dopo la notifica.'
    if r['status']=='non verificabile':
        return '🧪 Esito non verificabile. Mancano candele complete dopo l’avviso.'
    delay = r['confirmation']
    detail = (f"Prima chiusura oltre il livello dopo {delay} minuti completi."
              if delay else "Nessuna chiusura di conferma prima dell’esito.")
    if delay and delay < 5:
        detail += ' Anticipo inferiore a 5 minuti.'
    if r['status']=='ambiguo':
        detail = 'Obiettivo e invalidazione nella stessa candela. Ordine sconosciuto.'
    if r['status']=='invalidato':
        detail += f" Raggiunto il limite contrario di {usd(s['stop'])} prima dell’obiettivo."
    elif r['status']=='scaduto':
        detail += ' Nessuno dei due limiti è stato raggiunto.'
    return (f"🧪 Verifica a 60 minuti · {r['status']}\n{detail}\n"
            f"Minimo {usd(r['low'])} · massimo {usd(r['high'])} · chiusura {usd(r['close'])}.\n"
            "Questi prezzi da soli non dimostrano la causa del movimento.")


def destination():
    admin = os.getenv('FEEDBACK_ADMIN','').strip()
    if not admin.isdecimal() or int(admin)<=0 or not os.getenv('TELEGRAM_CANALE_TOKEN'):
        return
    if str(int(admin)) == os.getenv('TELEGRAM_CANALE','').strip():
        return
    return int(admin)


def send(admin, text, reply=None):
    if not admin or admin != destination():
        raise ValueError('destinazione privata assente')
    data = dict(chat_id=admin, text=text, disable_web_page_preview=True)
    if reply:
        data['reply_parameters'] = {'message_id':reply}
    else:
        data['reply_markup'] = {'inline_keyboard':[[{'text':'Apri TradingView · BTC 5 min','url':TV}]]}
    response = get('https://api.telegram.org/bot'+os.environ['TELEGRAM_CANALE_TOKEN']+'/sendMessage', data, tries=1)
    msg = response['result']
    if not response['ok'] or msg['chat']['type']!='private' or msg['chat']['id']!=admin:
        raise ValueError('invio privato non confermato')
    return msg


def save(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,allow_nan=False))
    tmp.replace(path)


def follow(s, now, admin, persist):
    start = ((s['sent']+59)//60)*60
    due = [n for n in CHECKS if start+n*60<=now and str(n) not in s['checks']]
    if due:
        try:
            partial = int(start != s['sent'])
            k = read(start-partial*60, max(due)+partial)
            ambiguous = False
            if partial:
                first = k.pop(0)
                ambiguous = (first[1]>=max(s['target'],s['stop']) or
                             first[2]<=min(s['target'],s['stop']) or
                             s['side']*(first[3]-s['trigger'])>0)
            for n in due:
                s['checks'][str(n)] = {'status':'minuto parziale'} if ambiguous else evaluate(s,k[:n])
        except Exception:
            for n in due:
                if now >= start+(n+15)*60:
                    s['checks'][str(n)] = {'status':'non verificabile'}
        persist()
    if '60' in s['checks'] and not s.get('reply') and s['admin']==admin:
        s['reply'] = 'tentata'
        persist()
        s['reply'] = send(admin,result(s,s['checks']['60']),s['message'])['message_id']
        persist()


def archivia(m):
    """Conserva la mappa usata, una copia per contenuto: serve a provare la regola più avanti."""
    testo = json.dumps(m, sort_keys=True)
    impronta = hashlib.sha256(testo.encode()).hexdigest()[:16]
    cartella = ROOT/'mappe'
    cartella.mkdir(exist_ok=True)
    path = cartella/f'{impronta}.json'
    if not path.exists():
        save(path, m)
    return impronta


def segui_silenziati(state, now, persist):
    """Esito anche dei candidati non inviati, contato dal minuto del candidato. Nessun messaggio."""
    for s in [*state.get('silenziati', []), *state['signals']]:
        if 'trigger' not in s:
            continue
        fatti = s.setdefault('da_candidato', {})
        for n in (60, 240):
            if str(n) in fatti or now < s['at']+n*60:
                continue
            try:
                fatti[str(n)] = evaluate(s, read(s['at'], n))
            except Exception:
                if now < s['at']+(n+15)*60:
                    continue
                fatti[str(n)] = {'status': 'non verificabile'}
            persist()


def tick(admin):
    path = ROOT/'registro.json'
    state = json.loads(path.read_text()) if path.exists() else {'signals':[]}
    def persist():
        save(path,state)
    now = int(time.time())
    for s in state['signals']:
        if s.get('sent') and ('240' not in s['checks'] or not s.get('reply')):
            follow(s,now,admin,persist)
    segui_silenziati(state,now,persist)
    end = int(time.time())//60*60
    if state.get('last',0)>=end:
        return
    maps = [json.loads(Path(REPORT).read_text()).get('liqmap')]
    if (ROOT/'map.json').exists():
        maps.append(json.loads((ROOT/'map.json').read_text()))
    m = max((x for x in maps if x and map_time(x)<=end), key=map_time, default=None)
    if not m or end-map_time(m)>TTL:
        return
    k = read(end-91*60,91)
    s = detect(k,m,end)
    state['last'] = end
    if not s:
        persist()
        return
    s['mappa'] = archivia(m)
    recent = [x for x in state['signals'] if now-x['at']<WEEK]
    motivi = [nome for nome, vero in (
        ('tetto settimanale', len(recent)>=2),
        ('pausa di 4 ore', any(now-x['at']<4*3600 for x in recent)),
        ('stessa mappa e lato', any(s['side']==x.get('side') and s['map_at']==x.get('map_at') for x in recent))) if vero]
    blocked = bool(motivi)
    if not blocked:
        live = float(get('https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT',tries=1)['price'])
        if time.time()-end>40:
            motivi.append('in ritardo')
        if not min(s['trigger'],s['stop'])<live<max(s['trigger'],s['stop']):
            motivi.append('prezzo già fuori intervallo')
        blocked = bool(motivi)
    if blocked:
        state.setdefault('silenziati', []).append(dict(s, motivi=motivi))
        persist()
        return
    s.update(admin=admin,checks={},delivery='tentata')
    state['signals'].append(s)
    persist()  # se la risposta si perde non ripetere l'invio
    msg = send(admin,alert(s))
    s.update(sent=msg['date'],message=msg['message_id'],delivery='confermata')
    persist()


def refresh():
    import liqmap
    while True:
        try:
            now = time.time()
            m = json.loads(Path(REPORT).read_text()).get('liqmap')
            cache = ROOT/'map.json'
            latest = max(map_time(m) if m else 0,map_time(json.loads(cache.read_text())) if cache.exists() else 0)
            local = datetime.now(ROME)
            reserved = any(abs(local.hour*60+local.minute-h*60)<=15 for h in (7,21))
            if now-latest>=4200 and not reserved:
                meta,ctx = get(liqmap.INFO,{'type':'metaAndAssetCtxs'},tries=1)
                i = next(i for i,a in enumerate(meta['universe']) if a['name']=='BTC')
                m = liqmap.build(get,float(ctx[i]['markPx']),float(ctx[i]['openInterest']))
                if m.get('coverage') and m['coverage']>=.1:
                    save(cache,m)
        except Exception as exc:
            print('Mappa privata non aggiornata',type(exc).__name__)
        time.sleep(600)


def run(once=False):
    admin = destination()
    if not admin:
        return
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (ROOT/'lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if not once:
            Thread(target=refresh,daemon=True).start()
        while True:
            try:
                tick(admin)
            except Exception as exc:
                print('Controllo squeeze privato',type(exc).__name__)
            if once:
                return
            time.sleep(60-time.time()%60+3)
