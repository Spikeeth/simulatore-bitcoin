"""Prova privata chiesta da Eric il 24/12/2026: il report nuovo con i dati di adesso, solo sulla sua chat.

Parte una volta sola dal server del bot. Non pubblica nel canale, non salva report, previsioni o trade.
"""
import json
import os
from datetime import datetime, timedelta, UTC
from pathlib import Path

import diario

MARCA = Path.home()/'.simulatore-bitcoin'/'prova-20261224-2'
FINO_A = '2026-12-27'


def esempio(get, cartella):
    """Ogni fonte è facoltativa: quello che non si legge viene elencato in fondo, non inventato."""
    r = json.loads((cartella/'report.json').read_text())
    hist = json.loads((cartella/'history.json').read_text())['p']
    ora = datetime.now(UTC)
    sera = datetime.now(diario.ROMA).hour >= 18
    errori = []

    def leggi(nome, fn):
        try:
            return fn()
        except Exception as e:
            errori.append(f'{nome} ({type(e).__name__})')

    import verifica, liqmap, coinalyze, etf, trade_test
    P = leggi('prezzo', lambda: float(get('https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT')['price'])) or r['price']
    gate = leggi('Gate.io', lambda: verifica.gate(get))
    note, liquidati = [], None
    if not coinalyze.chiave():
        errori.append('Coinalyze (chiave non trovata)')
    else:
        try:
            liquidati = coinalyze.leggi(gate, note=note)
        except Exception as e:  # i messaggi di questi errori non contengono la chiave
            errori.append(f'Coinalyze ({type(e).__name__}: {str(e)[:200]})')

    def zone():
        meta, cx = get('https://api.hyperliquid.xyz/info', {'type': 'metaAndAssetCtxs'})
        i = [a['name'] for a in meta['universe']].index('BTC')
        return liqmap.build(get, P, float(cx[i]['openInterest']))  # lettura completa, come nel report vero
    mappa = leggi('zone Hyperliquid', zone)
    r.pop('etf', None)
    netto = leggi('ETF', lambda: etf.leggi(get))
    if netto:
        r['etf'] = netto
    r.update(price=P, gate=gate, liquidati=liquidati, liqmap=mappa)
    r['verifica'] = verifica.update(hist, None, P, None, {}, None, [], ora.date().isoformat(), gate, mappa, r, get,
                                    salva=False, turno='sera' if sera else 'mattina')
    r['mercato_breve'] = leggi('candele Binance', lambda: diario.mercato(get, r['verifica'], sera))
    blocco = leggi('Trade test', lambda: trade_test.prepara(r, 'prova', salva=False)) or ''
    testo = ('🧪 <b>PROVA PRIVATA · non pubblicata nel canale</b>\n\n'
             + diario.report_mattino(r, sera=sera, trade=blocco))
    if liquidati:
        testo += f"\n\n✔️ Coinalyze letto: {liquidati['contratti']} contratti."
    if note:
        testo += '\n\n🔧 <b>Controllo Coinalyze</b> (solo per la prova)\n' + '\n'.join(note)
    if errori:
        testo += '\n\n⚠️ Non letto in questa prova: ' + ', '.join(errori) + '.'
    return testo


def invia(get, cartella, marca):
    admin = os.getenv('FEEDBACK_ADMIN', '')
    token = os.getenv('TELEGRAM_CANALE_TOKEN')
    if not token or not admin.isdecimal() or int(admin) <= 0 or marca.exists():
        return
    testo = esempio(get, cartella)
    marca.parent.mkdir(parents=True, exist_ok=True)
    with marca.open('x') as f:
        f.write('in corso')
    risposta = get(f'https://api.telegram.org/bot{token}/sendMessage',
                   dict(chat_id=admin, text=testo, parse_mode='HTML', disable_web_page_preview=True), tries=1)
    if risposta.get('ok'):
        marca.write_text('confermato')
    else:
        marca.unlink()


def una_volta(get):
    if datetime.now(UTC).date().isoformat() <= FINO_A:
        invia(get, Path(__file__).resolve().parents[1], MARCA)
