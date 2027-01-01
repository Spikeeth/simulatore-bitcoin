"""Allarme "momento caldo": controlla il mercato ogni 5 minuti e pubblica un messaggio breve nel canale
solo quando succede qualcosa di grosso. Gira sul server di casa (Redmi 9), non su GitHub.

Scatta per: notizia economica in arrivo (30 minuti prima) e appena uscita (20 minuti dopo), movimento brusco
del prezzo, liquidazioni a catena, leva che esplode o funding estremo, volatilità attesa che schizza.
Le soglie sono state scelte sugli ultimi 90 giorni (vedi SOGLIE). Ricontato il 12/12/2026 su 90 giorni di candele Binance
a 5 minuti con le regole di questo file: il solo allarme prezzo scatta circa 4 volte a settimana (15 e 60 minuti insieme).
Per non fare spam: ogni tipo di allarme al massimo una volta ogni 2 ore, e non più di 5 allarmi al giorno.
Non sono consigli finanziari.
"""
import json, os, sys, time
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from genera_report import get, telegram, controllato, scrivi, usd, it, EVENTS, REPORT  # stesse funzioni del report
from problemi import esito, non_letti  # ogni fonte che non si legge va detta, mai in silenzio

ROME = ZoneInfo('Europe/Rome')
STATO = os.environ.get('CALDO_STATO', os.path.join(HERE, 'caldo_stato.json'))
SOGLIE = {
    'prezzo15': 2.0,     # % di escursione in 15 minuti (90 giorni fino al 12/12/2026: ~3,3 volte a settimana)
    'prezzo60': 3.0,     # % di escursione in 1 ora (~3,3 a settimana; insieme alla soglia dei 15 minuti ~4,1)
    'liq': 8e6,          # $ liquidati in un'ora su Gate.io da una parte sola (oltre il 98° percentile)
    'oi60': 4.0,         # % di variazione delle posizioni aperte su Hyperliquid in un'ora
    'fund_alto': 5e-5,   # funding all'ora: 0,005% = euforia forte al rialzo
    'fund_basso': -2e-5, # funding all'ora: −0,002% = molti pagano per stare al ribasso
    'dvol60': 6.0,       # punti di volatilità attesa (Deribit) guadagnati in un'ora (~2% delle ore)
}
PAUSA = timedelta(hours=2); MAX_GIORNO = 5

def carica():
    try: return json.load(open(STATO))
    except Exception: return {'inviati': [], 'oi': [], 'dvol': [], 'eventi': {}}

def candele():
    k = get('https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=5m&limit=12')
    if not k or (time.time()*1000 - k[-1][0]) > 15*60*1000: raise RuntimeError('candele vuote o vecchie: ultima %s' % (k[-1][0] if k else 'nessuna'))
    c = [(float(x[1]), float(x[2]), float(x[3]), float(x[4])) for x in k]
    rng = lambda xs: (max(x[1] for x in xs), min(x[2] for x in xs), xs[0][0], xs[-1][3])
    return rng(c[-3:]), rng(c), c[-1][3]

def controlla(st, now):
    """Restituisce gli allarmi del momento: (tipo, titolo, righe di dettaglio)."""
    out, ctx = [], {}
    try: (h15, l15, o15, c15), (h60, l60, o60, c60), P = candele(); esito('Binance (prezzo a 5 minuti)')
    except Exception as e: esito('Binance (prezzo a 5 minuti)', e); raise  # senza prezzo il giro non ha senso: si riprova fra 5 minuti
    ctx['P'] = P
    for tipo, (h, l, o, c), soglia, quando in (('prezzo15', (h15, l15, o15, c15), SOGLIE['prezzo15'], '15 minuti'), ('prezzo60', (h60, l60, o60, c60), SOGLIE['prezzo60'], 'un’ora')):
        if 100*(h/l-1) >= soglia:
            ch, esc = 100*(c/o-1), 100*(h/l-1)
            # la soglia guarda l'escursione: se il prezzo è tornato indietro il titolo dice quella, non la differenza finale
            titolo = f"Bitcoin {'+' if ch > 0 else '−'}{it(abs(ch), 1)}% in {quando}" if abs(ch) >= soglia else f"Bitcoin ha oscillato del {it(esc, 1)}% in {quando}"
            out.append(('prezzo', titolo, [f"Escursione {usd(l)} → {usd(h)} ({it(100*(h/l-1), 1)}%)."])); break
    try:
        m, cx = get('https://api.hyperliquid.xyz/info', {'type': 'metaAndAssetCtxs'}); i = [a['name'] for a in m['universe']].index('BTC')
        oi, fund = float(cx[i]['openInterest']), float(cx[i]['funding']); ctx['fund'] = fund
        st['oi'] = [x for x in st['oi'] if now.timestamp()-x[0] < 3900] + [[now.timestamp(), oi]]
        old = [x for x in st['oi'] if now.timestamp()-x[0] >= 3300]
        if old:
            d = 100*(oi/old[0][1]-1); ctx['oi60'] = d
            if abs(d) >= SOGLIE['oi60']: out.append(('leva', f"Posizioni con leva {'+' if d > 0 else '−'}{it(abs(d), 1)}% in un’ora", ['Entrano molte scommesse nuove: più carburante per un movimento forte.' if d > 0 else 'Si chiudono molte posizioni, anche forzatamente.']))
        if fund >= SOGLIE['fund_alto']: out.append(('funding', 'Funding molto alto', [f"{it(100*fund, 4)}% all’ora: molti pagano per stare al rialzo. In passato spesso prima di discese."]))
        elif fund <= SOGLIE['fund_basso']: out.append(('funding', 'Funding molto negativo', [f"{it(100*fund, 4)}% all’ora: molti pagano per stare al ribasso. Rischio di short squeeze."]))
        esito('Hyperliquid (posizioni aperte e funding)')
    except Exception as e: esito('Hyperliquid (posizioni aperte e funding)', e)
    try:
        g = get('https://api.gateio.ws/api/v4/futures/usdt/contract_stats?contract=BTC_USDT&interval=1h&limit=1')[-1]
        if now.timestamp() - float(g['time']) > 2*3600: raise RuntimeError(f"dato vecchio: ultima ora disponibile {datetime.fromtimestamp(float(g['time']), ROME):%d/%m %H:%M}")
        # stessi campi di verifica.gate (prima i nuovi "_new"); se Gate.io li toglie tutti è un errore (formato cambiato), non 0 in silenzio
        lo, sh = (float(g[k + '_new'] if k + '_new' in g else g[k]) for k in ('long_liq_usd', 'short_liq_usd'))
        for lato, v in (('long', lo), ('short', sh)):
            if v >= SOGLIE['liq']: out.append(('liq', f"Liquidazioni a catena dei {lato}", [f"{it(v/1e6, 1)} milioni $ di {lato} chiusi forzatamente nell’ultima ora su Gate.io."]))
        esito('Gate.io (liquidazioni)')
    except Exception as e: esito('Gate.io (liquidazioni)', e)
    try:
        dv = get('https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC&resolution=60&start_timestamp=%d&end_timestamp=%d' % ((now.timestamp()-4000)*1000, now.timestamp()*1000))['result']['data']
        if not dv: raise RuntimeError('nessun dato DVOL nell’ultima ora')
        if dv[-1][4]-dv[0][4] >= SOGLIE['dvol60']: out.append(('vol', 'Volatilità attesa in forte salita', [f"Indice DVOL di Deribit da {it(dv[0][4])} a {it(dv[-1][4])} in un’ora: il mercato delle opzioni si prepara a un movimento grande."]))
        esito('Deribit (volatilità attesa DVOL)')
    except Exception as e: esito('Deribit (volatilità attesa DVOL)', e)
    for e in json.load(open(EVENTS))['events']:  # update_at è un'ora dopo l'evento
        t = datetime.fromisoformat(e['update_at'].replace('Z', '+00:00')) - timedelta(hours=1); ora = t.astimezone(ROME).strftime('%H:%M')
        if t-timedelta(minutes=35) <= now < t-timedelta(minutes=20) and not st['eventi'].get(e['update_at'] + ':prima'):
            st['eventi'][e['update_at'] + ':prima'] = 1; out.append(('evento-prima', f"Alle {ora} esce {e['why']}", ['Nei minuti dopo il dato Bitcoin si muove spesso in fretta, in entrambe le direzioni.']))
        if t+timedelta(minutes=15) <= now < t+timedelta(minutes=40) and not st['eventi'].get(e['update_at'] + ':dopo'):
            st['eventi'][e['update_at'] + ':dopo'] = 1; out.append(('evento-dopo', f"È uscito {e['why']}", [f"Reazione dei primi minuti: prezzo {'+' if c15 > o15 else '−'}{it(abs(100*(c15/o15-1)), 1)}% negli ultimi 15 minuti."]))
    return out, ctx

def livelli(P):
    """Livelli vicini dall'ultimo report: gruppi di liquidazioni e fascia a 2 giorni."""
    try: r = json.load(open(REPORT, encoding='utf-8'))
    except Exception: return ''
    m, b = mappa_recente(r.get('liqmap') or {}, P), ((r.get('verifica') or {}).get('band') or [None]*3)[2]
    import liquidazioni
    out = liquidazioni.zone(m, P)
    if b: out += f"\n📐 Fascia a 2 giorni: {usd(round(b[1]/100)*100)} – {usd(round(b[3]/100)*100)}"
    return ('\n\n' + out.lstrip('\n')) if out else ''

def mappa_recente(m, P, ora=None):
    """La mappa del report vale 60 minuti. Dopo, si rifà (lettura breve); se non riesce non si mostra."""
    ora = ora or datetime.now(UTC)
    try:
        if ora-datetime.fromisoformat(m['at'].replace('Z', '+00:00')) <= timedelta(minutes=60): return m
    except Exception: pass
    try:
        import liqmap
        meta, cx = get('https://api.hyperliquid.xyz/info', {'type': 'metaAndAssetCtxs'})
        i = [a['name'] for a in meta['universe']].index('BTC')
        return liqmap.build(get, P, float(cx[i]['openInterest']), budget_s=90)
    except Exception as e:
        print('Mappa liquidazioni non rifatta', type(e).__name__)
        return {}

def main(prova=False):
    st = carica(); now = datetime.now(UTC); oggi = now.astimezone(ROME).date().isoformat()
    allarmi, ctx = controlla(st, now)
    fatti = [x for x in st['inviati'] if x['d'] == oggi]
    nuovi = []
    for tipo, titolo, righe in allarmi:
        ultimo = max((datetime.fromisoformat(x['t']) for x in st['inviati'] if x['tipo'] == tipo), default=None)
        if not tipo.startswith('evento') and ultimo and now-ultimo < PAUSA: continue
        if len(fatti)+len(nuovi) >= MAX_GIORNO: print('Tetto giornaliero raggiunto:', titolo); continue
        nuovi.append((tipo, titolo, righe))
    if nuovi:
        P = ctx['P']; titolo = nuovi[0][1] if len(nuovi) == 1 else ' · '.join(t for _, t, _ in nuovi[:2])
        testo = f"🔥 <b>Momento caldo: {titolo}</b>\nPrezzo {usd(P)}"
        for _, _, righe in nuovi: testo += '\n' + ' '.join(righe)
        extra = [f"funding {it(100*ctx['fund'], 4)}%/h"] if 'fund' in ctx else []
        if 'oi60' in ctx: extra.append(f"posizioni aperte {'+' if ctx['oi60'] > 0 else '−'}{it(abs(ctx['oi60']), 1)}% in un’ora")
        if extra: testo += '\n' + ' · '.join(extra)
        testo += livelli(P)
        giu = non_letti('allarme momento caldo')
        if giu: testo += '\n⚠️ Non lette in questo momento: ' + ', '.join(giu) + '. I controlli che le usano sono fermi.'
        testo += '\n\n<i>Non sono consigli finanziari: sono dati messi in fila.</i>'
        if not prova and (not controllato({"price": P}, testo) or not telegram(testo)):
            return
        if not prova: st['inviati'] = [x for x in st['inviati'] if now-datetime.fromisoformat(x['t']) < timedelta(days=7)] + [{'tipo': t, 't': now.isoformat(), 'd': oggi} for t, _, _ in nuovi]
        print('Allarme:', titolo)
    else: print(now.astimezone(ROME).strftime('%H:%M'), 'calmo')
    if not prova: scrivi(STATO, st)  # scrittura atomica: col disco pieno resta lo stato di prima (pausa e tetto giornaliero)

if __name__ == '__main__':
    if '--prova' not in sys.argv:
        try:
            import squeeze
            if '--ciclo' in sys.argv:
                from threading import Thread
                Thread(target=squeeze.run, daemon=True).start()
            else:
                squeeze.run(once=True)
        except Exception as exc:
            print('Esperimento privato non avviato', type(exc).__name__)
    if '--ciclo' in sys.argv:
        while True:
            try: main(); esito('allarme momento caldo (giro completo)')
            except Exception as e: print('Errore:', type(e).__name__, e); esito('allarme momento caldo (giro completo)', e)
            time.sleep(300)
    else: main(prova='--prova' in sys.argv)
