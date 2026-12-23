"""«Trade (test)»: una posizione FINTA a ogni report delle 7 e delle 21. Nessun ordine vero.

Regole scritte prima di partire (Punto 11 di revisione/DISCUSSIONE.md, versione 1):
- direzione: quella dei segnali pesati; se è laterale o manca, il verso delle ultime 24 ore; in parità, moneta fissa;
- 200 $ di margine a leva 5 (1.000 $ di posizione);
- stop: la distanza dal bordo sfavorevole della fascia «1 probabilità su 2» a 24 ore; take profit a 1,5 volte;
- entrata: apertura del primo minuto intero dopo la conferma di Telegram (perpetuo Binance);
- al massimo 24 ore; se la stessa candela tocca stop e take profit conta lo stop;
- commissioni 0,05% per lato e funding veri.
Long e short si calcolano sempre tutti e due: servono per confrontare il bot con «sempre long», «sempre short» e «a caso».
"""
import hashlib, json, os
from datetime import datetime, UTC, timedelta
from zoneinfo import ZoneInfo

ROMA = ZoneInfo('Europe/Rome')
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'trade_test.json')
VERSIONE = 1
MARGINE, LEVA, COMMISSIONE, RAPPORTO = 200, 5, .0005, 1.5
MINUTI = 1440
FONTI = {'perpetuo': 'https://fapi.binance.com/fapi/v1/klines', 'spot': 'https://data-api.binance.vision/api/v3/klines'}
FUNDING = 'https://fapi.binance.com/fapi/v1/fundingRate'


def carica():
    if os.path.exists(FILE):
        with open(FILE) as f:
            return json.load(f)
    return {'versione': VERSIONE, 'trades': [], 'bozza': None}


def salva_file(d):
    with open(FILE + '.tmp', 'w') as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(FILE + '.tmp', FILE)


def moneta(chiave):
    return 'long' if hashlib.sha256(chiave.encode()).digest()[0] % 2 == 0 else 'short'


def decidi(r, chiave):
    v = r['verifica']
    d = v.get('direzione')
    if d == 'rialzo':
        return 'long', 'i segnali pesati dicono rialzo'
    if d == 'ribasso':
        return 'short', 'i segnali pesati dicono ribasso'
    m = r.get('mercato_breve') or {}
    p = v['prezzo_base']
    if m.get('ieri') and p != m['ieri']:
        lato = 'long' if p > m['ieri'] else 'short'
        return lato, f"segnali senza direzione: segue le ultime 24 ore, in {'salita' if lato == 'long' else 'discesa'}"
    return moneta('spareggio ' + chiave), 'nessun segnale e prezzo fermo: scelta a sorte'


def distanze(r, lato):
    v = r['verifica']
    p, b = v['prezzo_base'], v['band'][1]
    stop = (p-b[1])/p if lato == 'long' else (b[3]-p)/p
    stop = min(.12, max(.005, stop))  # mai sotto lo 0,5% né vicino alla liquidazione (circa 20% con leva 5)
    return stop, stop*RAPPORTO


def usd(x, segno=False):
    s = f'{abs(x):,.0f}'.replace(',', '.') + ' $'
    return (('+' if x > 0 else '−' if x < 0 else '') if segno else ('−' if x < 0 else '')) + s


def pct(x):
    return f'{100*x:.1f}%'.replace('.', ',')


def bilancio(d):
    chiusi = [t for t in d['trades'] if (t.get('esito') or {}).get('netto') is not None]
    caso = [t['confronti'] for t in chiusi if t.get('confronti')]
    return dict(chiusi=len(chiusi), vinti=sum(t['esito']['netto'] > 0 for t in chiusi),
                stop=sum(t['esito']['motivo'] == 'stop' for t in chiusi),
                target=sum(t['esito']['motivo'] == 'take profit' for t in chiusi),
                tempo=sum(t['esito']['motivo'] == 'scadenza' for t in chiusi),
                saldo=sum(t['esito']['netto'] for t in chiusi), aperti=len(d['trades'])-len(chiusi),
                confronti={k: sum(c[k] for c in caso) for k in ('sempre long', 'sempre short', 'a caso')}, n_confronti=len(caso))


def esito_testo(t):
    e = t['esito']
    quando = datetime.fromisoformat(t['at']).astimezone(ROMA)
    segno = '✅' if e['netto'] > 0 else '❌'
    motivo = {'stop': 'ha preso lo stop loss', 'take profit': 'ha preso il take profit', 'scadenza': 'chiusa a scadenza'}[e['motivo']]
    return f"{segno} {t['lato'].upper()} del {quando:%d/%m %H:%M}: {motivo}, {usd(e['netto'], True)}. {e['perche']}"


def testo(t, d):
    """Blocco da aggiungere al report. I prezzi sono indicativi: l'entrata vera è il primo prezzo dopo l'invio."""
    p, segno = t['base'], 1 if t['lato'] == 'long' else -1
    stop, target = p*(1-segno*t['stop']), p*(1+segno*t['target'])
    costi = 2*COMMISSIONE*MARGINE*LEVA
    scade = (datetime.fromisoformat(t['at'])+timedelta(days=1)).astimezone(ROMA)
    righe = ['🧪 <b>Trade (test)</b> · posizione finta',
             f"{'🟢 LONG' if segno > 0 else '🔴 SHORT'} · {MARGINE} $ a leva {LEVA}",
             f"Entrata: primo prezzo dopo questo messaggio (circa {usd(p)})",
             f"Stop loss circa {usd(stop)} ({usd(-(MARGINE*LEVA*t['stop']+costi), True)}) · Take profit circa {usd(target)} ({usd(MARGINE*LEVA*t['target']-costi, True)})",
             f"Si chiude al più tardi il {scade:%d/%m alle %H:%M}.",
             f"Perché: {t['perche']}."]
    visti = set(d.get('detti', []))
    nuovi = [x for x in d['trades'] if x.get('esito') and x['id'] not in visti]
    if nuovi:
        righe.append('\n<b>Chiuse dall’ultimo report</b>')
        righe.extend(esito_testo(x) for x in nuovi[-3:])
    b = bilancio(d)
    if b['chiusi']:
        righe.append(f"\nStorico: {b['chiusi']} chiuse, {b['vinti']} in guadagno ({b['stop']} stop, {b['target']} take profit, {b['tempo']} a scadenza). Saldo {usd(b['saldo'], True)}.")
    else:
        righe.append('\nStorico: nessuna posizione ancora chiusa.')
    righe.append('<i>Posizione finta per un esperimento. Non è un consiglio: non copiatela.</i>')
    return '\n'.join(righe)


def prepara(r, turno, salva=True):
    """Prima dell'invio: decide la posizione, la tiene come bozza e restituisce il testo."""
    d = carica()
    v = r['verifica']
    chiave = f"{datetime.fromisoformat(v['at']).astimezone(ROMA):%Y-%m-%d} {turno} v{VERSIONE}"
    if any(t['id'] == chiave for t in d['trades']):
        return ''  # quel turno ha già la sua posizione
    lato, perche = decidi(r, chiave)
    stop, target = distanze(r, lato)
    bozza = dict(id=chiave, versione=VERSIONE, turno=turno, at=v['at'], lato=lato, perche=perche, base=v['prezzo_base'],
                 stop=round(stop, 5), target=round(target, 5),
                 dati=dict(direzione=v.get('direzione'), quote=v.get('quote'), etf=(r.get('etf') or {}).get('netto'),
                           funding=v.get('fund'), eventi=[dict(at=e['at'], why=e['why']) for e in r.get('extra', [])
                                          if datetime.fromisoformat(v['at']) < datetime.fromisoformat(e['at'].replace('Z', '+00:00'))
                                          <= datetime.fromisoformat(v['at'])+timedelta(days=1)]))
    out = testo(bozza, d)
    bozza['detti'] = [t['id'] for t in d['trades'] if t.get('esito')]
    if salva:
        d['bozza'] = bozza
        salva_file(d)
    return out


def conferma(at, inviato, messaggio=None):
    """Solo dopo la risposta di Telegram la bozza entra nello storico. Ripetibile senza doppioni."""
    d = carica()
    b = d.get('bozza')
    if not b or b['at'] != at:
        return
    d['detti'] = b.pop('detti', d.get('detti', []))
    if not any(t['id'] == b['id'] for t in d['trades']):
        d['trades'].append(dict(b, inviato=inviato, messaggio=messaggio))
    d['bozza'] = None
    salva_file(d)


def candele(get, fonte, inizio_ms, fine_ms):
    """Candele da 1 minuto continue, [apertura, massimo, minimo, chiusura]. Errore se ci sono buchi."""
    out, t = [], inizio_ms
    while t < fine_ms:
        n = min(1000, (fine_ms-t)//60000)
        blocco = get(f"{FONTI[fonte]}?symbol=BTCUSDT&interval=1m&startTime={t}&endTime={t+n*60000-1}&limit={n}")
        if len(blocco) != n or any(x[0] != t+i*60000 for i, x in enumerate(blocco)):
            raise ValueError('serie di prezzi incompleta')
        out.extend([float(x[1]), float(x[2]), float(x[3]), float(x[4])] for x in blocco)
        t += n*60000
    return out


def chiusura(k, lato, stop, target):
    """Primo livello toccato. None se la posizione è ancora aperta."""
    segno = 1 if lato == 'long' else -1
    entrata = k[0][0]
    liv_stop, liv_target = entrata*(1-segno*stop), entrata*(1+segno*target)
    for i, (o, h, l, c) in enumerate(k):
        perso = l <= liv_stop if segno > 0 else h >= liv_stop
        vinto = h >= liv_target if segno > 0 else l <= liv_target
        if perso:
            uscita = min(o, liv_stop) if segno > 0 else max(o, liv_stop)  # salto oltre lo stop: prezzo peggiore
            return dict(motivo='stop', uscita=uscita, minuti=i, ambiguo=vinto)
        if vinto:
            return dict(motivo='take profit', uscita=liv_target, minuti=i, ambiguo=False)
    if len(k) >= MINUTI:
        return dict(motivo='scadenza', uscita=k[MINUTI-1][3], minuti=MINUTI-1, ambiguo=False)


def conti(e, lato, entrata, funding):
    segno = 1 if lato == 'long' else -1
    q = MARGINE*LEVA/entrata
    lordo = segno*q*(e['uscita']-entrata)
    commissioni = COMMISSIONE*q*(entrata+e['uscita'])
    costo = sum(segno*q*float(f.get('markPrice') or entrata)*float(f['fundingRate']) for f in funding)
    return dict(lordo=round(lordo, 2), commissioni=round(commissioni, 2), funding=round(costo, 2),
                netto=round(lordo-commissioni-costo, 2))


def spiega(k, e, lato, t, uscita_alle=None):
    """Descrizione dei fatti, non una causa dimostrata."""
    segno = 1 if lato == 'long' else -1
    tratto = k[:e['minuti']] or [[k[0][0]]*4]  # solo i minuti prima di quello d'uscita: dopo non conta
    meglio = max(segno*((x[1] if segno > 0 else x[2])/k[0][0]-1) for x in tratto)
    peggio = min(segno*((x[2] if segno > 0 else x[1])/k[0][0]-1) for x in tratto)
    ore = e['minuti']/60
    durata = f"{e['minuti']} minuti" if ore < 1 else f"{ore:.0f} ore"
    if e['motivo'] == 'stop':
        s = f"Dopo {durata} il prezzo è andato contro; prima era arrivato a +{pct(max(0, meglio))} a favore."
    elif e['motivo'] == 'take profit':
        s = f"Dopo {durata} ha raggiunto l’obiettivo; il punto peggiore era {pct(peggio).replace('-', '−')}."
    else:
        s = f"In 24 ore nessun livello toccato: massimo a favore +{pct(max(0, meglio))}, contro {pct(min(0, peggio)).replace('-', '−')}."
    for ev in t['dati'].get('eventi') or []:
        if uscita_alle and datetime.fromisoformat(ev['at'].replace('Z', '+00:00')) <= uscita_alle:
            s += f" Mentre era aperta è uscito: {ev['why']}."
            break
    return s


def aggiorna(get, ora=None):
    """Chiude le posizioni che hanno toccato un livello o sono scadute. Un dato mancante rinvia, non inventa."""
    d = carica()
    ora = ora or datetime.now(UTC)
    cambiato = False
    for t in d['trades']:
        if t.get('confronti'):
            continue
        inizio = (int(datetime.fromisoformat(t['inviato']).timestamp())//60+1)*60000
        fine = min(inizio+MINUTI*60000, int(ora.timestamp())//60*60000)
        if fine <= inizio:
            continue
        try:
            fonte = t.get('fonte')
            if not fonte:
                try:
                    k, fonte = candele(get, 'perpetuo', inizio, fine), 'perpetuo'
                except Exception:
                    t['errori_perpetuo'] = t.get('errori_perpetuo', 0)+1
                    cambiato = True
                    if t['errori_perpetuo'] < 3:
                        raise
                    k, fonte = candele(get, 'spot', inizio, fine), 'spot'
                t['fonte'], t['entrata'], cambiato = fonte, k[0][0], True
            else:
                k = candele(get, fonte, inizio, fine)
            esiti = {}
            for lato in ('long', 'short'):
                e = chiusura(k, lato, t['stop'], t['target'])
                if not e:
                    continue
                pagato = []
                if fonte == 'perpetuo':
                    pagato = get(f"{FUNDING}?symbol=BTCUSDT&startTime={inizio}&endTime={inizio+e['minuti']*60000}&limit=10")
                esiti[lato] = dict(e, **conti(e, lato, k[0][0], pagato))
            if t['lato'] in esiti and not t.get('esito'):
                t['esito'] = dict(esiti[t['lato']], perche=spiega(k, esiti[t['lato']], t['lato'], t,
                                                                datetime.fromtimestamp(inizio/1000+esiti[t['lato']]['minuti']*60, UTC)))
                cambiato = True
            if len(esiti) == 2:
                t['confronti'] = {'sempre long': esiti['long']['netto'], 'sempre short': esiti['short']['netto'],
                                  'a caso': esiti[moneta('caso ' + t['id'])]['netto']}
                cambiato = True
        except Exception as errore:
            print('Trade test: verifica rinviata', t['id'], type(errore).__name__)
    if cambiato:
        salva_file(d)
    return cambiato


if __name__ == '__main__':
    print(json.dumps(bilancio(carica()), indent=1, ensure_ascii=False))
