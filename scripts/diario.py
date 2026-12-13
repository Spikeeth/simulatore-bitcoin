"""Diario delle aspettative e report del mattino.

Ogni mattina salva cosa si aspetta il report (fasce di prezzo a 1 e 2 giorni e direzione dei segnali).
La mattina dopo lo confronta con le ultime 24 ore vere, dà un voto alle aspettative, segna quali segnali
hanno indovinato la direzione e ne aggiorna il peso: chi sbaglia spesso conta meno nelle aspettative successive.
È una statistica a regole fisse, non un'intelligenza artificiale: con pochi giorni di storico conta poco.
Non sono consigli finanziari.
"""
import json, os
from datetime import UTC, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'diario.json')
FINESTRA = 30          # quanti esiti recenti contano per il peso di un segnale
SOGLIA_MOSSA = 1.0     # sotto questa variazione in % le 24 ore contano come laterali

def num(x, d=0, segno=False):
    t = f'{abs(x):,.{d}f}'.replace(',', '_').replace('.', ',').replace('_', '.')
    return (('+' if x > 0 else '−' if x < 0 else '') if segno else ('−' if x < 0 else '')) + t
usd = lambda x: num(x) + ' $'
r100 = lambda x: usd(round(x/100)*100)

def carica():
    if os.path.exists(FILE):
        try: return json.load(open(FILE))
        except Exception: pass
    return {'attese': {}, 'esiti': []}

def segnali(r):
    """I segnali del report: +1 dice rialzo, −1 ribasso (i neutri non votano)."""
    out = {}
    for g in r.get('groups', []):
        for row in g['rows']:
            if len(row) > 3 and row[3] in ('up', 'down'): out[f"{g['name']}: {row[0]}"] = 1 if row[3] == 'up' else -1
    return out

def precisione(d, nome):
    """Quante volte il segnale ha indovinato la direzione negli ultimi esiti (con un aggiustamento verso il 50% se sono pochi)."""
    voti = [e['segnali'][nome] for e in d['esiti'][-FINESTRA:] if nome in e.get('segnali', {})]
    return (sum(voti)+1)/(len(voti)+2), len(voti)

def pendenza(d, sg):
    """Direzione pesata: ogni segnale pesa quanto ha indovinato finora (al quadrato, così chi sbaglia spesso conta poco)."""
    tot = pes = 0.0
    for nome, v in sg.items():
        w = precisione(d, nome)[0]**2; tot += v*w; pes += w
    return tot/pes if pes else 0.0

def dir_attesa(t): return 'rialzo' if t > .15 else 'ribasso' if t < -.15 else 'laterale'
def dir_vera(ch): return 'rialzo' if ch > SOGLIA_MOSSA else 'ribasso' if ch < -SOGLIA_MOSSA else 'laterale'

def voto(att, o, h, l, c):
    """Voto 0-100 alle aspettative: direzione 40 punti, chiusura dentro la fascia 30, escursione dentro i casi estremi 30."""
    b = att['band1']; ch = 100*(c/o-1); a, v = dir_attesa(att['tilt']), dir_vera(ch)  # stessa variazione mostrata in alto
    pd = 40 if a == v else 20 if a == 'laterale' and abs(ch) < 2.5 else 15 if v == 'laterale' else 0
    pc = 30 if b[1] <= c <= b[3] else 15 if b[0] <= c <= b[4] else 0
    pe = 30 - 15*(h > b[4]) - 15*(l < b[0])
    return pd+pc+pe, ch, a, v

def ultime24(get, da):
    """Massimo, minimo, apertura, chiusura e quota di acquisti aggressivi dalle candele orarie di Binance."""
    k = get('https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1h&startTime=%d&limit=30' % int(da.timestamp()*1000))
    if not k: return None
    vol = sum(float(x[5]) for x in k); buy = sum(float(x[9]) for x in k)
    return {'o': float(k[0][1]), 'h': max(float(x[2]) for x in k), 'l': min(float(x[3]) for x in k), 'c': float(k[-1][4]), 'buy': 100*buy/vol if vol else 50}

def cosa_successo(ch, oi_ch, gt, buy):
    if ch < -SOGLIA_MOSSA:
        if oi_ch is not None and oi_ch >= 1: t, s = 'SHORT', 'prezzo giù e posizioni aperte in aumento: sono entrati nuovi short.'
        else: t, s = 'SHORT', 'prezzo giù con posizioni aperte in calo: la discesa è venuta soprattutto da long chiusi o liquidati.'
    elif ch > SOGLIA_MOSSA:
        if oi_ch is not None and oi_ch >= 1: t, s = 'LONG', 'prezzo su e posizioni aperte in aumento: sono entrati nuovi long.'
        else: t, s = 'LONG', 'prezzo su con posizioni aperte in calo: la salita è venuta soprattutto da short chiusi o liquidati (short squeeze).'
    else: t, s = 'LATERALE', 'nessuna delle due parti ha preso il controllo.'
    extra = f" Acquisti aggressivi {num(buy)}% degli scambi su Binance" + (' (compratori più decisi).' if buy > 52 else ' (venditori più decisi).' if buy < 48 else ' (equilibrio).')
    if gt and gt['long_liq'] + gt['short_liq']:
        mil = lambda x: num(x/1e6, 1) + ' mln $'
        extra += f" Liquidati {mil(gt['long_liq'])} di long e {mil(gt['short_liq'])} di short (Gate.io)."
    if gt:
        from verifica import testo_okx
        if testo_okx(gt, lambda x: num(x/1e6, 1) + ' mln $'): extra += ' ' + testo_okx(gt, lambda x: num(x/1e6, 1) + ' mln $')
    return t, s + extra

def lezione(att, v, a, ok, oi_ch, gt, eventi):
    """Perché è andata diversamente, solo con dati misurati, e cosa cambia nei pesi."""
    sb = [n.split(': ', 1)[1] for n, giusto in ok.items() if not giusto]; gi = [n.split(': ', 1)[1] for n, giusto in ok.items() if giusto]
    if a == v: frase = 'la direzione attesa era giusta.'
    else:
        cause = []
        if oi_ch is not None and abs(oi_ch) >= 2: cause.append(f"posizioni con leva {'in aumento' if oi_ch > 0 else 'in calo'} del {num(abs(oi_ch), 1)}%")
        if gt and gt['long_liq'] > 2*gt['short_liq'] and v == 'ribasso': cause.append('liquidazioni a catena dei long')
        if gt and gt['short_liq'] > 2*gt['long_liq'] and v == 'rialzo': cause.append('liquidazioni a catena degli short')
        if eventi: cause.append('evento: ' + ', '.join(eventi))
        frase = f"atteso {a}, è stato {v}" + (': ' + '; '.join(cause) + '.' if cause else ': nessuna causa chiara nei dati letti.')
    out = frase
    if sb: out += ' Hanno sbagliato: ' + ', '.join(sb[:4]) + ' → contano di meno.'
    if gi and a != v: out += ' Avevano ragione: ' + ', '.join(gi[:3]) + ' → contano di più.'
    return out

def shock(get, da):
    """Quanta parte dell'escursione del giorno è avvenuta in una sola candela da 15 minuti (1 = tutto in un colpo)."""
    k = get('https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=15m&startTime=%d&limit=100' % int(da.timestamp()*1000))
    if not k: return 0, None
    hi = max(float(x[2]) for x in k); lo = min(float(x[3]) for x in k); tot = hi-lo
    big = max(k, key=lambda x: float(x[2])-float(x[3]))
    return ((float(big[2])-float(big[3]))/tot if tot else 0), datetime.fromtimestamp(big[0]/1000, UTC)

def allarmi_ieri(da):
    """Allarmi "momento caldo" scattati nella finestra (file del server di casa, se c'è)."""
    try: st = json.load(open(os.environ.get('CALDO_STATO', os.path.expanduser('~/bots/caldo-stato.json'))))
    except Exception: return []
    return [x['tipo'] for x in st.get('inviati', []) if x['t'] >= da.isoformat()]

def causa(a, v, sc, ok, eventi, quota_shock, ch, allarmi):
    """Classifica l'errore: giusta / prevedibile / imprevedibile (cigno nero) / dato mancante. Solo regole fisse sui dati."""
    if a == v and sc >= 60: return 'giusta', ''
    giusti = [n.split(': ', 1)[1] for n, g in ok.items() if g]
    if eventi: return 'prevedibile', f"c'era in calendario {', '.join(eventi)}: andava data più cautela"
    if giusti: return 'prevedibile', f"alcuni segnali indicavano la direzione giusta ({', '.join(giusti[:3])}) ma pesavano poco"
    if quota_shock >= .5 and abs(ch) >= 2: return 'imprevedibile', "gran parte del movimento è avvenuta in 15 minuti senza segnali prima: probabile notizia inattesa (cigno nero)" + (' — l’allarme momento caldo l’ha segnalato' if allarmi else '')
    return 'dato mancante', 'nessuno dei dati che leggiamo lo indicava: ci manca una fonte (da valutare nella revisione mensile)'

def report_mattino(r, get, gate=None, oi_hist=None, eventi_ieri=(), salva=True, sera=False):
    """Scrive il messaggio del mattino e salva le aspettative di oggi.
    Con sera=True è l'aggiornamento della sera: confronta con le aspettative di stamattina, senza voto definitivo
    né cambio dei pesi (quelli si aggiornano solo la mattina dopo, a giornata intera)."""
    d = carica(); now = datetime.now(UTC); oggi = now.date().isoformat(); P = r['price']
    v = r.get('verifica') or {}; band = v.get('band') or []; m = r.get('liqmap') or {}
    sg = segnali(r); ieri = (oggi if oggi in d['attese'] else None) if sera else max((k for k in d['attese'] if k < oggi), default=None); att = d['attese'].get(ieri) if ieri else None
    oi = sorted((oi_hist or {}).items()); oi_ch = 100*(oi[-1][1]/oi[-2][1]-1) if len(oi) >= 2 else None
    try: gt = gate(get) if gate else None
    except Exception: gt = None
    da = datetime.fromisoformat(att['at'].replace('Z', '+00:00')) if att else now - timedelta(hours=24)
    da = min(da, now - timedelta(hours=3))  # almeno qualche candela oraria
    try: g24 = ultime24(get, da)
    except Exception: g24 = None
    righe = []
    if g24:
        ch = 100*(g24['c']/g24['o']-1)
        righe.append(f"{'🌙 <b>Aggiornamento serale — ' if sera else '📊 <b>'}Bitcoin {usd(P)} ({num(ch, 1, True)}% {'da stamattina' if sera and att else 'in 24 ore'})</b>")
        righe.append(f"Escursione: {usd(g24['l'])} → {usd(g24['h'])} ({num(100*(g24['h']/g24['l']-1), 1)}%)")
    else: righe.append(f"{'🌙 <b>Aggiornamento serale — ' if sera else '📊 <b>'}Bitcoin {usd(P)}</b>")
    esito = None
    if att and g24:
        sc, chv, a, vv = voto(att, g24['o'], g24['h'], g24['l'], g24['c'])
        ok = {n: (s > 0) == (chv > 0) for n, s in att['segnali'].items() if abs(chv) > SOGLIA_MOSSA}
        b = att['band1']
        righe.append(f"\n🎯 <b>{'Aspettative di stamattina: finora rispettate' if sera else 'Aspettative di ieri: rispettate'} al {sc}%</b>")
        righe.append(f"Attese: {a}, metà dei casi fra {r100(b[1])} e {r100(b[3])}. {'Finora è' if sera else 'È stato'} {vv}: {'ora' if sera else 'chiusura'} {usd(g24['c'])}"
                     + (', dentro la fascia.' if b[1] <= g24['c'] <= b[3] else ', fuori dalla fascia centrale ma dentro i casi estremi.' if b[0] <= g24['c'] <= b[4] else ', fuori anche dai casi estremi.'))
        if not sera:
            try: qs, quando = shock(get, da)
            except Exception: qs, quando = 0, None
            tipo, perche = causa(a, vv, sc, ok, list(eventi_ieri), qs, chv, allarmi_ieri(da))
            righe.append('📚 <b>Cosa impariamo:</b> ' + lezione(att, vv, a, ok, oi_ch, gt, list(eventi_ieri)))
            if tipo != 'giusta': righe.append(f"🧭 <b>Errore {tipo}:</b> {perche}.")
            esito = {'date': ieri, 'voto': sc, 'ch': round(chv, 2), 'segnali': ok, 'tipo': tipo, 'perche': perche,
                     'shock15': round(qs, 2), 'eventi': list(eventi_ieri)}
    elif not sera: righe.append('\n🎯 <b>Aspettative</b>: primo giorno del diario, il confronto parte da domani.')
    if g24:
        t, s = cosa_successo(100*(g24['c']/g24['o']-1), oi_ch, gt, g24['buy'])
        righe.append(f"\n{'📈' if t == 'LONG' else '📉' if t == 'SHORT' else '↔️'} <b>Cosa è successo: {'mercato ' + t if t != 'LATERALE' else 'mercato laterale'}</b>\n" + s[0].upper() + s[1:])
    if esito:  # il voto di ieri entra nei pesi prima di calcolare le aspettative di oggi
        d['esiti'] = [e for e in d['esiti'] if e['date'] != ieri] + [esito]; d['esiti'] = d['esiti'][-120:]
    tilt = pendenza(d, sg); dd = dir_attesa(tilt)
    if len(band) > 2:
        b2 = band[2]
        if not sera:  # guardiano notturno (in prova): solo se ha osservato la notte
            try:
                import notte; t = notte.riassunto()
                if t: righe.append(t)
            except Exception as e: righe.append(f"\n🌙 <b>La notte</b>: riassunto non disponibile ({type(e).__name__}).")
        righe.append('\n🔮 <b>Prossimi 2 giorni</b>')
        righe.append(f"Metà dei casi fra {r100(b2[1])} e {r100(b2[3])}. Rialzo oltre {r100(b2[3])} (1 caso su 4, fino a {r100(b2[4])}), ribasso sotto {r100(b2[1])} (1 su 4, fino a {r100(b2[0])}).")
        righe.append('I segnali pesati pendono ' + ('al rialzo.' if dd == 'rialzo' else 'al ribasso.' if dd == 'ribasso' else 'da nessuna parte: più probabile un mercato laterale.'))
    dati = []
    lv = next((g for g in r.get('groups', []) if g['name'] == 'Leva nel mercato'), None)
    if lv:
        for row in lv['rows']:
            if row[0].startswith('Funding'):
                dati.append(f"Funding {row[1]} all’ora: " + ('chi scommette al rialzo paga chi scommette al ribasso' if not row[1].startswith('−') else 'chi scommette al ribasso paga chi scommette al rialzo'))
    um = next((g for g in r.get('groups', []) if g['name'].startswith('Umore')), None)
    if um: dati += [f"Paura e avidità {row[1]} (0 = paura estrema, 100 = euforia)" for row in um['rows'] if 'paura' in row[0].lower()]
    if gt:
        q = gt['lsr']
        dati.append(f"Ci sono più conti in long che in short: {num(q, 2)} long per ogni short (Gate.io)" if q >= 1.05 else
                    f"Ci sono più conti in short che in long: {num(1/q, 2)} short per ogni long (Gate.io)" if q <= .95 else
                    f"Conti in long e in short quasi alla pari: {num(q, 2)} long per ogni short (Gate.io)")
    from liqmap import copertura
    bl, bs = m.get('bigLong'), m.get('bigShort')
    prec = d.get('mappa_prec') or {}
    stabile = lambda l, k: bool(prec.get(k)) and abs((l[0]+l[1])/2/((prec[k][0]+prec[k][1])/2)-1) < .01
    for l, k, lato, btc in ((bl, 'bigLong', 'long', 2), (bs, 'bigShort', 'short', 3)):
        if not l: continue
        mid = (l[0]+l[1])/2; mln = l[btc]*mid/1e6
        dati.append(f"{lato.capitalize()} liquidabili intorno a {r100(mid)}: circa {num(mln, 0 if mln >= 10 else 1)} mln $ fra i conti letti su Hyperliquid, che sono {copertura(m)} (allo stato attuale"
                    + (', già presenti al report precedente' if stabile(l, k) else ', gruppo nuovo dal report precedente' if prec.get(k) else '') + ')')
    d['mappa_prec'] = {'bigLong': bl, 'bigShort': bs}
    if r.get('extra'): dati.append('Prossimo evento: ' + r['extra'][0]['why'])
    if dati: righe.append('\n📌 <b>Dati utili</b>\n' + '\n'.join('• ' + x for x in dati))
    if len(band) > 2:
        ing = [f"{r100(b2[1])} (bordo basso della fascia)"] + ([f"{r100((bl[0]+bl[1])/2)} (gruppo di long da liquidare)"] if bl and (bl[0]+bl[1])/2 < P else [])
        usc = [f"{r100(b2[3])} (bordo alto della fascia)"] + ([f"{r100((bs[0]+bs[1])/2)} (gruppo di short da liquidare)"] if bs and (bs[0]+bs[1])/2 > P else [])
        righe.append('\n🎚️ <b>Livelli</b> (non sono consigli)\nPossibili ingressi:\n' + '\n'.join('• ' + x for x in ing) + '\nPer chi è già dentro, possibili uscite:\n' + '\n'.join('• ' + x for x in usc))
    n = len(d['esiti'])
    if n:
        media = sum(e['voto'] for e in d['esiti'][-FINESTRA:])/min(n, FINESTRA)
        tipi = [e.get('tipo') for e in d['esiti'][-FINESTRA:] if e.get('tipo') and e.get('tipo') != 'giusta']
        mem = (' Errori recenti: ' + ', '.join(f"{tipi.count(t)} {t}" for t in ('prevedibile', 'imprevedibile', 'dato mancante') if tipi.count(t)) + '.') if tipi else ''
        righe.append(f"\n<i>Diario: {n} giorn{'o' if n == 1 else 'i'} confrontat{'o' if n == 1 else 'i'}, voto medio {num(media)}%." + mem + (' Ancora pochi per fidarsi dei pesi.' if n < 20 else '') + '</i>')
    if sera: return '\n'.join(righe)
    d['attese'][oggi] = {'at': now.strftime('%Y-%m-%dT%H:%M:00Z'), 'p0': P, 'band1': band[1] if len(band) > 1 else [P]*5,
                        'band2': band[2] if len(band) > 2 else [P]*5, 'tilt': round(tilt, 3), 'segnali': sg}
    d['attese'] = dict(sorted(d['attese'].items())[-40:])
    if salva: json.dump(d, open(FILE, 'w'), ensure_ascii=False, separators=(',', ':'))
    return '\n'.join(righe)
