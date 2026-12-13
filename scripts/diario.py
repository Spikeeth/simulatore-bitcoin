"""Testo dei report periodici. Le verifiche sono calcolate in arbitro.py."""
import json, os
from datetime import UTC, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'diario.json')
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

def dir_vera(ch): return 'rialzo' if ch > SOGLIA_MOSSA else 'ribasso' if ch < -SOGLIA_MOSSA else 'laterale'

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

def report_mattino(r, get, gate=None, oi_hist=None, eventi_ieri=(), salva=True, sera=False):
    d = carica()
    now = datetime.now(UTC)
    P = r['price']
    v = r.get('verifica') or {}; band = v.get('band') or []; m = r.get('liqmap') or {}
    oi = sorted((oi_hist or {}).items()); oi_ch = 100*(oi[-1][1]/oi[-2][1]-1) if len(oi) >= 2 else None
    try: gt = gate(get) if gate else None
    except Exception: gt = None
    da = now - timedelta(hours=24)
    try: g24 = ultime24(get, da)
    except Exception: g24 = None
    titolo = '🌙 Aggiornamento serale' if sera else '☀️ Aggiornamento del mattino'
    righe = [f"<b>{titolo} · Bitcoin a {usd(P)}</b>"]
    if g24:
        ch = 100*(g24['c']/g24['o']-1)
        periodo = "nelle ultime 24 ore circa"
        righe.append(f"Variazione su Binance {periodo}: {num(ch, 1, True)}%.")
        righe.append(f"Minimo {usd(g24['l'])} · Massimo {usd(g24['h'])} · Differenza {num(100*(g24['h']/g24['l']-1), 1)}%")
    if v.get('vecchie'):
        righe.append('⚠️ Dati meno recenti esclusi dai segnali — ' + ', '.join(v['vecchie']))
    if r.get('errors'):
        righe.append('⚠️ Alcune fonti hanno avuto problemi. Il sito riporta i dettagli.')
    ultime = v.get('ultime', {})
    from zoneinfo import ZoneInfo
    def data_italiana(at):
        return datetime.fromisoformat(at).astimezone(ZoneInfo('Europe/Rome')).strftime('%d/%m alle %H:%M')
    c = ultime.get('1')
    if c:
        righe.append(f"\n🎯 <b>Verifica a 24 ore</b> · Previsione del {data_italiana(c['at'])}")
        if c['prevista']:
            esito = '✅' if c['prevista'] == c['reale'] else '❌'
            righe.append(f"{esito} Direzione prevista — {c['prevista']}. Andamento osservato — {c['reale']}.")
        righe.append(f"• A scadenza, {usd(c['actual'])} {'nella' if c['in50'] else 'fuori dalla'} fascia centrale.")
        righe.append(f"• Minimo e massimo {'entrambi nella fascia ampia' if c['estremi'] else 'almeno in parte fuori dalla fascia ampia'}.")
    else:
        righe.append('In attesa della prima verifica completa a 24 ore.')
    if '2' in ultime:
        c = ultime['2']
        righe.append(f"Verifica a 48 ore del {data_italiana(c['at'])} — {usd(c['actual'])}, {'nella' if c['in50'] else 'fuori dalla'} fascia centrale.")
    if g24:
        t, s = cosa_successo(100*(g24['c']/g24['o']-1), oi_ch, gt, g24['buy'])
        titolo = {'LONG': '📈 Prezzo in rialzo', 'SHORT': '📉 Prezzo in calo', 'LATERALE': '↔️ Prezzo stabile'}[t]
        righe.append(f"\n<b>{titolo}</b>\n{s}")
    dd = v.get('direzione')
    if len(band) > 2:
        b2 = band[2]
        if not sera:  # guardiano notturno (in prova): solo se ha osservato la notte
            try:
                import notte; t = notte.riassunto()
                if t: righe.append(t)
            except Exception as e: righe.append(f"\n🌙 <b>La notte</b>: riassunto non disponibile ({type(e).__name__}).")
        righe.append('\n🔮 <b>Scenari di prezzo</b>')
        for h, nome in [(1,'24 ore'), (2,'48 ore'), (7,'7 giorni'), (21,'21 giorni')]:
            if len(band) > h:
                righe.append(f"• {nome} — fascia centrale tra {r100(band[h][1])} e {r100(band[h][3])}.")
        righe.append(f"A 48 ore la fascia ampia va da {r100(b2[0])} a {r100(b2[4])}.")
        righe.append('Il modello mira a includere il 50% dei prezzi finali nella fascia centrale e il 90% in quella ampia. Sono probabilità teoriche ancora da validare.')
        if dd:
            righe.append(f"Direzione attesa a 24 ore — {dd}. Una variazione entro ±1% conta come laterale.")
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
    if m.get('coverage') is not None:
        dati.append(f"Il campione copre circa il {num(100*m['coverage'])}% delle posizioni aperte su Hyperliquid, in volume.")
    for l, k, lato, btc in ((bl, 'bigLong', 'long', 2), (bs, 'bigShort', 'short', 3)):
        if not l: continue
        mid = (l[0]+l[1])/2; mln = l[btc]*mid/1e6
        prima = prec.get(k)
        simile = prima and abs(mid/((prima[0]+prima[1])/2)-1) < .01
        da = d.get(k + '_da') if simile else None
        d[k + '_da'] = da or now.isoformat()
        confronto = f" Distanza dal prezzo attuale {num(100*(mid/P-1),1,True)}%. Livello osservato dal {data_italiana(d[k + '_da'])}."
        direzione = 'al rialzo' if lato == 'long' else 'al ribasso'
        dati.append(f"Intorno a {r100(mid)}, sui conti monitorati su Hyperliquid potrebbero essere liquidate posizioni {direzione} per circa {num(mln, 0 if mln >= 10 else 1)} mln $." + confronto)
    d['mappa_prec'] = {'bigLong': bl, 'bigShort': bs}
    if r.get('extra'): dati.append('Prossimo evento: ' + r['extra'][0]['why'])
    if dati: righe.append('\n📌 <b>Dati utili</b>\n' + '\n'.join('• ' + x for x in dati))
    if salva and m:
        with open(FILE + '.tmp', 'w') as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(FILE + '.tmp', FILE)
    return '\n'.join(righe)
