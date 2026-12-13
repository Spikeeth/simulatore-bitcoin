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
    t = {'ribasso': 'SHORT', 'rialzo': 'LONG', 'laterale': 'LATERALE'}[dir_vera(ch)]
    frasi = []
    if oi_ch is not None:
        frasi.append(f"Variazione delle posizioni aperte tra le ultime due rilevazioni: {num(oi_ch, 1, True)}%.")
    frasi.append(f"Su Binance gli acquirenti hanno avviato il {num(buy)}% degli scambi per volume e i venditori il {num(100-buy)}%.")
    if gt and gt['long_liq'] + gt['short_liq']:
        mil = lambda x: num(x/1e6, 1) + ' mln $'
        frasi.append(f"Su Gate.io sono state chiuse forzatamente posizioni al rialzo (long) per {mil(gt['long_liq'])} e al ribasso (short) per {mil(gt['short_liq'])}.")
    return t, '\n'.join(frasi)

def lezione(att, v, a, ok, oi_ch, gt, eventi):
    """Perché è andata diversamente, solo con dati misurati, e cosa cambia nei pesi."""
    sb = [n.split(': ', 1)[1] for n, giusto in ok.items() if not giusto]; gi = [n.split(': ', 1)[1] for n, giusto in ok.items() if giusto]
    if a == v: frase = 'la direzione attesa era giusta.'
    else:
        cause = []
        if oi_ch is not None and abs(oi_ch) >= 2: cause.append(f"posizioni con leva {'in aumento' if oi_ch > 0 else 'in calo'} del {num(abs(oi_ch), 1)}%")
        if gt and gt['long_liq'] > 2*gt['short_liq'] and v == 'ribasso': cause.append('prevalenza di liquidazioni dei long')
        if gt and gt['short_liq'] > 2*gt['long_liq'] and v == 'rialzo': cause.append('liquidazioni a catena degli short')
        if eventi: cause.append('evento: ' + ', '.join(eventi))
        frase = "la direzione prevista non si è confermata" + ('. Tra i dati del periodo troviamo ' + ', '.join(cause) + '.' if cause else ': nessuna causa chiara nei dati letti.')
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
    titolo = '🌙 Aggiornamento serale' if sera else '☀️ Aggiornamento del mattino'
    righe = [f"<b>{titolo} · Bitcoin a {usd(P)}</b>"]
    if g24:
        ch = 100*(g24['c']/g24['o']-1)
        periodo = 'da stamattina' if sera and att else 'dall’ultimo report mattutino' if att else 'nelle ultime 24 ore'
        righe.append(f"Variazione su Binance {periodo}: {num(ch, 1, True)}%.")
        righe.append(f"Minimo {usd(g24['l'])} · Massimo {usd(g24['h'])} · Differenza {num(100*(g24['h']/g24['l']-1), 1)}%")
    esito = None
    if att and g24:
        sc, chv, a, vv = voto(att, g24['o'], g24['h'], g24['l'], g24['c'])
        ok = {n: (s > 0) == (chv > 0) for n, s in att['segnali'].items() if abs(chv) > SOGLIA_MOSSA}
        b = att['band1']
        attesa = {'rialzo': 'un rialzo', 'ribasso': 'un ribasso', 'laterale': 'un prezzo stabile'}[a]
        andamento = {'rialzo': 'è salito', 'ribasso': 'è sceso', 'laterale': 'è rimasto pressoché stabile'}[vv]
        fascia = 'dentro la' if b[1] <= g24['c'] <= b[3] else 'al di fuori della'
        righe.append(f"\n🎯 <b>Verifica della previsione {'di stamattina' if sera else 'del ' + datetime.fromisoformat(ieri).strftime('%d/%m')}</b>")
        righe.append(f"Il modello prevedeva {attesa}. Su Binance il prezzo {andamento}.")
        righe.append(f"Per la verifica usiamo la quotazione di Binance, {usd(g24['c'])}. Il valore è {fascia} fascia prevista, tra {r100(b[1])} e {r100(b[3])}.")
        righe.append(f"Punteggio{' provvisorio' if sera else ''} <b>{sc}/100</b>. Contano la direzione (40 punti), il prezzo finale (30) e l’intervallo tra minimo e massimo (30).")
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
        titolo = {'LONG': '📈 Prezzo in rialzo', 'SHORT': '📉 Prezzo in calo', 'LATERALE': '↔️ Prezzo stabile'}[t]
        righe.append(f"\n<b>{titolo}</b>\n{s}")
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
        righe.append('\n🔮 <b>Quanto potrebbe valere Bitcoin tra due giorni?</b>')
        righe.append(f"Secondo il modello, c’è il 50% di probabilità che il prezzo sia tra {r100(b2[1])} e {r100(b2[3])}, il 25% che sia più basso e il 25% che sia più alto.")
        righe.append(f"La fascia più ampia, da {r100(b2[0])} a {r100(b2[4])}, copre circa il 90% degli scenari.")
        righe.append('Considerando il peso di ciascun indicatore, ' + ('non emerge una direzione chiara.' if dd == 'laterale' else f'prevalgono i segnali di {dd}.'))
    dati = []
    lv = next((g for g in r.get('groups', []) if g['name'] == 'Leva nel mercato'), None)
    if lv:
        for row in lv['rows']:
            if row[0].startswith('Funding'):
                tasso = row[1]
                verso = 'chi punta sul ribasso paga chi punta sul rialzo' if tasso.startswith(('−', '-')) else 'chi punta sul rialzo paga chi punta sul ribasso'
                if not tasso.strip('−-+0,.% '): verso = 'il tasso è vicino a zero'
                dati.append(f"Tasso di finanziamento orario (funding) {tasso}. {verso.capitalize()}.")
    um = next((g for g in r.get('groups', []) if g['name'].startswith('Umore')), None)
    if um: dati += [f"Indice di paura e avidità {row[1]} (0 = paura estrema, 100 = euforia)" for row in um['rows'] if 'paura' in row[0].lower()]
    if gt:
        q = gt['lsr']
        dati.append(f"Su Gate.io, per ogni 100 conti che puntano sul ribasso, circa {num(q*100)} puntano sul rialzo.")
    bl, bs = m.get('bigLong'), m.get('bigShort')
    prec = d.get('mappa_prec') or {}
    stabile = lambda l, k: bool(prec.get(k)) and abs((l[0]+l[1])/2/((prec[k][0]+prec[k][1])/2)-1) < .01
    for l, k, lato, btc in ((bl, 'bigLong', 'long', 2), (bs, 'bigShort', 'short', 3)):
        if not l: continue
        mid = (l[0]+l[1])/2; mln = l[btc]*mid/1e6
        confronto = ''
        if prec.get(k):
            confronto = ' Il livello è simile al precedente.' if stabile(l, k) else ' Il livello è cambiato rispetto al report precedente.'
        direzione = 'al rialzo' if lato == 'long' else 'al ribasso'
        dati.append(f"Intorno a {r100(mid)}, sui conti monitorati su Hyperliquid potrebbero essere liquidate posizioni {direzione} per circa {num(mln, 0 if mln >= 10 else 1)} mln $." + confronto)
    d['mappa_prec'] = {'bigLong': bl, 'bigShort': bs}
    if r.get('extra'): dati.append('Prossimo evento: ' + r['extra'][0]['why'])
    if dati: righe.append('\n📌 <b>Dati utili</b>\n' + '\n'.join('• ' + x for x in dati))
    if len(band) > 2:
        livelli = [f"• {r100(b2[1])} e {r100(b2[3])} delimitano la fascia centrale prevista."]
        for zona, lato in ((bl, 'long'), (bs, 'short')):
            if zona:
                prezzo = (zona[0]+zona[1])/2
                if (lato == 'long' and prezzo < P) or (lato == 'short' and prezzo > P):
                    livelli.append(f"• A {r100(prezzo)} potrebbero scattare liquidazioni di posizioni {lato}.")
        righe.append('\n🎚️ <b>Livelli da osservare</b>\n' + '\n'.join(livelli))
    n = len(d['esiti'])
    if n:
        media = sum(e['voto'] for e in d['esiti'][-FINESTRA:])/min(n, FINESTRA)
        tipi = [e.get('tipo') for e in d['esiti'][-FINESTRA:] if e.get('tipo') and e.get('tipo') != 'giusta']
        mem = (' Errori recenti: ' + ', '.join(f"{tipi.count(t)} {t}" for t in ('prevedibile', 'imprevedibile', 'dato mancante') if tipi.count(t)) + '.') if tipi else ''
        periodo = 'su una sola previsione' if n == 1 else f'sulle ultime {min(n, FINESTRA)} previsioni'
        righe.append(f"\n<i>Punteggio medio {periodo}: {num(media)}/100." + mem + (' È ancora presto per valutare l’affidabilità del modello.' if n < 20 else '') + '</i>')
    if sera: return '\n'.join(righe)
    d['attese'][oggi] = {'at': now.strftime('%Y-%m-%dT%H:%M:00Z'), 'p0': P, 'band1': band[1] if len(band) > 1 else [P]*5,
                        'band2': band[2] if len(band) > 2 else [P]*5, 'tilt': round(tilt, 3), 'segnali': sg}
    d['attese'] = dict(sorted(d['attese'].items())[-40:])
    if salva: json.dump(d, open(FILE, 'w'), ensure_ascii=False, separators=(',', ':'))
    return '\n'.join(righe)
