"""Anteprima privata richiesta il 14 dicembre 2026, solo sul server del bot."""
import json
import os
from pathlib import Path
from datetime import datetime, UTC
import diario
import verifica


def esempio(cartella):
    r = json.loads((cartella/'report.json').read_text())
    hist = json.loads((cartella/'history.json').read_text())['p']
    v = r['verifica']
    prezzi = []
    base = v.get('prezzo_base', r['price'])
    verifica.project(hist, base, v['sig'], seed=int(base), prezzi24=prezzi)
    v['quote'] = diario.percentuali(prezzi, base)
    data = datetime.fromisoformat(v['at']).astimezone(diario.ROMA)
    titolo = f"🧪 <b>Anteprima privata · dati del {data:%d/%m alle %H:%M}</b>\n\n"
    return titolo + diario.report_mattino(r, sera=data.hour >= 18)


def invia(get, cartella, marca):
    admin = os.getenv('FEEDBACK_ADMIN', '')
    token = os.getenv('TELEGRAM_CANALE_TOKEN')
    if not token or not admin.isdecimal() or int(admin) <= 0 or marca.exists():
        return
    testo = esempio(cartella)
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
    if datetime.now(UTC).date().isoformat() <= '2026-12-16':
        invia(get, Path(__file__).resolve().parents[1], Path.home()/'.simulatore-bitcoin'/'anteprima-20261214')
