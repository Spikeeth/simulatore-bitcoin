"""«Trade (test)»: una posizione FINTA alla volta, decisa al report delle 7 o delle 21. Nessun ordine vero.

Regole versione 2 (Punto 14 di revisione/DISCUSSIONE.md):
- una sola posizione aperta; finché è aperta non se ne aprono altre; nessuna scadenza;
- direzione: quella dei segnali pesati; se è laterale o manca, il verso delle ultime 24 ore; in parità, moneta fissa;
- 200 $ di margine a leva 5 (1.000 $ di posizione);
- stop: un movimento «tipico» di un giorno (volatilità giornaliera, fra 1% e 6%); take profit a 1,5 volte.
  Senza un vantaggio sulla direzione nessun livello rende: conta solo quanto pesano commissioni e funding rispetto
  al rischio. Stop stretti pagano molto in commissioni (1%: un decimo del rischio), stop larghi in funding;
  fra 1 e 2 volte la volatilità giornaliera il costo è quasi al minimo;
- entrata: apertura del primo minuto intero dopo la conferma di Telegram, perpetuo Binance;
- se la stessa candela tocca stop e take profit conta lo stop;
- commissioni 0,05% per lato e funding veri.
Per ogni ingresso si seguono long e short fino all'uscita di tutti e due: servono per confrontare il solo verso
scelto con «sempre long», «sempre short» e «a caso».
"""
import copy, hashlib, json, os
from datetime import datetime, UTC, timedelta
from zoneinfo import ZoneInfo

ROMA = ZoneInfo('Europe/Rome')
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'trade_test.json')
VERSIONE = 2
MARGINE, LEVA, COMMISSIONE, RAPPORTO = 200, 5, .0005, 1.5
PREZZI = 'https://fapi.binance.com/fapi/v1/klines'
FUNDING = 'https://fapi.binance.com/fapi/v1/fundingRate'
AVVISO = '(Attenzione: la posizione è un esperimento, non è un consiglio, non copiatela.)'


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


def usd(x, segno=False):
    s = f'{abs(x):,.0f}'.replace(',', '.') + ' $'
    return (('+' if x > 0 else '−' if x < 0 else '') if segno else ('−' if x < 0 else '')) + s


def pct(x):
    return ('+' if x > 0 else '−' if x < 0 else '') + f'{abs(100*x):.1f}%'.replace('.', ',')


def decidi(r, chiave):
    """Lato e spiegazione: prima il dato che ha deciso, poi quello che va in senso contrario."""
    v = r['verifica']
    d, p = v.get('direzione'), v['prezzo_base']
    ieri = (r.get('mercato_breve') or {}).get('ieri')
    if d in ('rialzo', 'ribasso'):
        lato = 'long' if d == 'rialzo' else 'short'
        favore = 1 if lato == 'long' else -1
        nomi = [k.split(': ', 1)[-1].lower() for k, x in (v.get('segnali') or {}).items() if x == favore]
        perche = f"decidono i segnali pesati, che dicono {d}" + (f" ({', '.join(nomi[:3])})" if nomi else '')
    elif ieri and p != ieri:
        lato = 'long' if p > ieri else 'short'
        perche = f"i segnali non danno un verso, quindi decide l’andamento delle ultime 24 ore ({pct(p/ieri-1)})"
    else:
        lato = moneta('spareggio ' + chiave)
        perche = 'nessun dato dà un verso: la scelta è a sorte'
    segno = 1 if lato == 'long' else -1
    contro = []
    if ieri and d in ('rialzo', 'ribasso') and segno*(p-ieri) < 0:
        contro.append(f"il prezzo in 24 ore ({pct(p/ieri-1)})")
    netto = (r.get('etf') or {}).get('netto')
    if netto and segno*netto < 0:
        contro.append(f"gli ETF, con {'uscite' if netto < 0 else 'entrate'} per {abs(netto)/1e6:.0f} milioni $ nell’ultima seduta")
    if contro:
        perche += '. In senso contrario: ' + ' e '.join(contro)
    return lato, perche


def distanze(r):
    stop = min(.06, max(.01, r['verifica']['sig']))  # con leva 5 lo stop vale al massimo il 30% dei 200 $
    return stop, stop*RAPPORTO


def livelli(entrata, lato, stop, target):
    segno = 1 if lato == 'long' else -1
    return entrata*(1-segno*stop), entrata*(1+segno*target)


def netto(lato, entrata, uscita, funding):
    q = MARGINE*LEVA/entrata
    lordo = (1 if lato == 'long' else -1)*q*(uscita-entrata)
    commissioni = COMMISSIONE*q*(entrata+uscita)
    return dict(lordo=round(lordo, 2), commissioni=round(commissioni, 2), funding=round(funding, 2),
                netto=round(lordo-commissioni-funding, 2))


def aperta(d):
    return next((t for t in d['trades'] if not t.get('esito')), None)


def bilancio(d):
    chiusi = [t for t in d['trades'] if t.get('esito')]
    conf = [t['confronti'] for t in d['trades'] if t.get('confronti')]
    return dict(chiusi=len(chiusi), vinti=sum(t['esito']['netto'] > 0 for t in chiusi),
                stop=sum(t['esito']['motivo'] == 'stop' for t in chiusi),
                target=sum(t['esito']['motivo'] == 'take profit' for t in chiusi),
                saldo=sum(t['esito']['netto'] for t in chiusi),
                confronti={k: sum(c[k] for c in conf) for k in ('sempre long', 'sempre short', 'a caso')}, n_confronti=len(conf))


def durata(minuti):
    n, uno, tanti = ((minuti, 'minuto', 'minuti') if minuti < 60 else
                     (minuti//60, 'ora', 'ore') if minuti < 48*60 else (minuti//1440, 'giorno', 'giorni'))
    return f'{n} {uno if n == 1 else tanti}'


def esito_testo(t):
    e = t['esito']
    quando = datetime.fromisoformat(t['at']).astimezone(ROMA)
    motivo = 'ha preso lo stop loss' if e['motivo'] == 'stop' else 'ha preso il take profit'
    return f"{'✅' if e['netto'] > 0 else '❌'} {t['lato'].upper()} del {quando:%d/%m %H:%M}: {motivo}, {usd(e['netto'], True)}. {e['perche']}"


def testo(t, d, nuovi, adesso=None):
    """Blocco del report. t è la posizione aperta o quella che si sta per aprire."""
    emoji = '🟢 LONG' if t['lato'] == 'long' else '🔴 SHORT'
    costi = 2*COMMISSIONE*MARGINE*LEVA
    entrata = t.get('entrata')
    stop, target = livelli(entrata or t['base'], t['lato'], t['stop'], t['target'])
    righe = ['🧪 <b>Trade (test)</b> · posizione finta', f"{emoji} · {MARGINE} $ a leva {LEVA}"]
    circa = '' if entrata else 'circa '
    if entrata:
        quando = datetime.fromisoformat(t['inviato']).astimezone(ROMA)
        righe.append(f"Aperta il {quando:%d/%m alle %H:%M}, entrata {usd(entrata)}.")
        fresco = t.get('ultimo') and (not adesso or adesso.timestamp()-t['visto']/1000 <= 3600)
        if not fresco:
            righe.append('Prezzo della posizione non aggiornato: verifica rinviata.')
        else:
            segno = 1 if t['lato'] == 'long' else -1
            ora = netto(t['lato'], entrata, t['ultimo'], t['lati'][t['lato']]['funding'])['netto']
            righe.append(f"Adesso {usd(t['ultimo'])}: <b>{usd(ora, True)}</b> al netto dei costi (Bitcoin {pct(t['ultimo']/entrata-1)} dall’entrata, {pct(LEVA*segno*(t['ultimo']/entrata-1))} con leva {LEVA}), dopo {durata(t['minuti'])}.")
    else:
        righe.append(f"Entrata: primo prezzo dopo {'questo messaggio' if t.get('nuova') else 'l’apertura, in registrazione'} (circa {usd(t['base'])})")
    for nome, prezzo, quota in (('Stop loss', stop, -t['stop']), ('Take profit', target, t['target'])):
        righe.append(f"{nome} {circa}{usd(prezzo)}: {pct(quota)} dal prezzo ({pct(LEVA*quota)} con leva {LEVA})")
    righe.append(f"In dollari, costi compresi: {usd(-(MARGINE*LEVA*t['stop']+costi), True)} allo stop, {usd(MARGINE*LEVA*t['target']-costi, True)} al take profit.")
    righe.append(f"Perché {t['lato'].upper()}: {t['perche']}.")
    if nuovi:
        righe.append('\n<b>Chiuse dall’ultimo report</b>')
        righe.extend(esito_testo(x) for x in nuovi)
    b = bilancio(d)
    if b['chiusi']:
        righe.append(f"\nStorico: {b['chiusi']} chiuse, {b['vinti']} in guadagno ({b['stop']} stop loss, {b['target']} take profit). Saldo {usd(b['saldo'], True)}.")
    else:
        righe.append('\nStorico: nessuna posizione ancora chiusa.')
    righe.append(f'<i>{AVVISO}</i>')
    return '\n'.join(righe)


def prepara(r, turno, salva=True):
    """Prima dell'invio: aggiorna la posizione aperta oppure ne decide una nuova, e la tiene come bozza."""
    d = carica()
    v = r['verifica']
    chiave = f"{datetime.fromisoformat(v['at']).astimezone(ROMA):%Y-%m-%d} {turno} v{VERSIONE}"
    detti = d.get('detti', [])
    nuovi = [x for x in d['trades'] if x.get('esito') and x['id'] not in detti][-3:]
    t, nuova = aperta(d), None
    if not t:
        if any(x['id'] == chiave for x in d['trades']):
            return ''
        if v.get('direzione') not in ('rialzo', 'ribasso') and not (r.get('mercato_breve') or {}).get('ieri'):
            return ''  # manca l'andamento delle 24 ore: meglio non aprire che tirare a sorte
        lato, perche = decidi(r, chiave)
        stop, target = distanze(r)
        nuova = t = dict(id=chiave, versione=VERSIONE, turno=turno, at=v['at'], lato=lato, perche=perche, base=v['prezzo_base'],
                         stop=round(stop, 5), target=round(target, 5),
                         dati=dict(direzione=v.get('direzione'), quote=v.get('quote'), segnali=v.get('segnali'),
                                   etf=(r.get('etf') or {}).get('netto'), funding=v.get('fund'),
                                   eventi=[dict(at=e['at'], why=e['why']) for e in r.get('extra', [])[:5]]))
    out = testo(dict(t, nuova=bool(nuova)), d, nuovi, datetime.fromisoformat(v['at']))
    if salva:
        d['bozza'] = dict(at=v['at'], nuova=nuova, detti=detti + [x['id'] for x in nuovi])
        salva_file(d)
    return out


def conferma(at, inviato, messaggio=None):
    """Solo dopo la risposta di Telegram la bozza entra nello storico. Ripetibile senza doppioni."""
    d = carica()
    b = d.get('bozza')
    if not b or b['at'] != at:
        return
    d['detti'] = b['detti']
    n = b.get('nuova')
    if n and not aperta(d) and not any(t['id'] == n['id'] for t in d['trades']):
        d['trades'].append(dict(n, inviato=inviato, messaggio=messaggio))
    d['bozza'] = None
    salva_file(d)


def candele(get, inizio_ms, fine_ms):
    """Candele da 1 minuto continue, [apertura, massimo, minimo, chiusura]. Errore se ci sono buchi."""
    out, t = [], inizio_ms
    while t < fine_ms:
        n = min(1000, (fine_ms-t)//60000)
        blocco = get(f"{PREZZI}?symbol=BTCUSDT&interval=1m&startTime={t}&endTime={t+n*60000-1}&limit={n}")
        if len(blocco) != n or any(x[0] != t+i*60000 for i, x in enumerate(blocco)):
            raise ValueError('serie di prezzi incompleta')
        out.extend([float(x[1]), float(x[2]), float(x[3]), float(x[4])] for x in blocco)
        t += n*60000
    return out


def addebiti(get, inizio_ms, fine_ms):
    """Tutti i regolamenti del funding nell'intervallo, anche se sono settimane."""
    out, t = [], inizio_ms
    while t < fine_ms:
        blocco = get(f"{FUNDING}?symbol=BTCUSDT&startTime={t}&endTime={fine_ms-1}&limit=1000")
        out.extend(blocco)
        if len(blocco) < 1000:
            break
        t = int(blocco[-1]['fundingTime'])+1
    return out


def spiega(motivo, minuti, meglio, peggio, eventi, da, a):
    """Descrizione dei fatti, non una causa dimostrata. meglio e peggio escludono il minuto di uscita."""
    if motivo == 'stop':
        s = f"Dopo {durata(minuti)} il prezzo è andato contro; prima era arrivato a {pct(meglio) if meglio else '0%'} a favore."
    else:
        s = f"Dopo {durata(minuti)} ha raggiunto l’obiettivo; il punto peggiore era {pct(peggio) if peggio else '0%'}."
    for ev in eventi or []:
        if da < datetime.fromisoformat(ev['at'].replace('Z', '+00:00')) <= a:
            s += f" Mentre era aperta è uscito: {ev['why']}."
            break
    return s


def avanza(get, t, ora):
    """Legge solo i minuti nuovi. Tutto o niente: se manca un dato la posizione resta com'era."""
    inizio = (int(datetime.fromisoformat(t['inviato']).timestamp())//60+1)*60000
    da = t.get('visto', inizio)
    fine = int(ora.timestamp())//60*60000
    fine = min(fine, da+7*1440*60000)  # al più una settimana per giro
    if fine <= da:
        return None
    k = candele(get, da, fine)
    regolamenti = addebiti(get, da, fine)
    t = copy.deepcopy(t)
    t.setdefault('entrata', k[0][0])
    entrata = t['entrata']
    lati = t.setdefault('lati', {l: dict(meglio=0, peggio=0, funding=0) for l in ('long', 'short')})
    for lato, x in lati.items():
        if x.get('chiuso'):
            continue
        segno = 1 if lato == 'long' else -1
        stop, target = livelli(entrata, lato, t['stop'], t['target'])
        uscita = None
        for i, (o, h, l, c) in enumerate(k):
            perso = l <= stop if segno > 0 else h >= stop
            vinto = h >= target if segno > 0 else l <= target
            if perso or vinto:
                prezzo = (min(o, stop) if segno > 0 else max(o, stop)) if perso else target
                uscita = dict(motivo='stop' if perso else 'take profit', uscita=prezzo, ambiguo=perso and vinto,
                              alle=da+i*60000)
                break
            x['meglio'] = max(x['meglio'], segno*((h if segno > 0 else l)/entrata-1))
            x['peggio'] = min(x['peggio'], segno*((l if segno > 0 else h)/entrata-1))
        limite = uscita['alle'] if uscita else fine-1
        x['funding'] += sum(segno*MARGINE*LEVA/entrata*float(f.get('markPrice') or entrata)*float(f['fundingRate'])
                            for f in regolamenti if int(f['fundingTime']) <= limite)
        if uscita:
            uscita.update(netto(lato, entrata, uscita['uscita'], x['funding']), minuti=(uscita['alle']-inizio)//60000)
            x['chiuso'] = uscita
    t['visto'], t['ultimo'], t['minuti'] = fine, k[-1][3], (fine-inizio)//60000
    mio = lati[t['lato']].get('chiuso')
    if mio and not t.get('esito'):
        x = lati[t['lato']]
        t['esito'] = dict(mio, perche=spiega(mio['motivo'], mio['minuti'], x['meglio'], x['peggio'], t['dati'].get('eventi'),
                                             datetime.fromtimestamp(inizio/1000, UTC), datetime.fromtimestamp(mio['alle']/1000, UTC)))
    if all(x.get('chiuso') for x in lati.values()):
        caso = moneta('caso ' + t['id'])
        t['confronti'] = {'sempre long': lati['long']['chiuso']['netto'], 'sempre short': lati['short']['chiuso']['netto'],
                          'a caso': lati[caso]['chiuso']['netto']}
    return t


def aggiorna(get, ora=None):
    """Aggiorna le posizioni ancora da seguire. Un dato mancante rinvia, non inventa."""
    d = carica()
    ora = ora or datetime.now(UTC)
    cambiato, guasto = False, None
    for i, t in enumerate(d['trades']):
        if t.get('confronti'):
            continue
        try:
            nuovo = avanza(get, t, ora)
            if nuovo:
                d['trades'][i], cambiato = nuovo, True
        except Exception as errore:
            guasto = errore
            print('Trade test: verifica rinviata', t['id'], type(errore).__name__)
    if any(not t.get('confronti') for t in d['trades']):
        import problemi
        problemi.esito('Trade test: prezzi', guasto, chi='report Bitcoin')
    if cambiato:
        salva_file(d)
    return cambiato


if __name__ == '__main__':
    print(json.dumps(bilancio(carica()), indent=1, ensure_ascii=False))
