"""Pulsanti "👍 Utile / 👎 Non utile" sotto i messaggi del canale.

Resta in ascolto del bot (getUpdates, lungo polling) e a ogni voto aggiorna i numeri sui pulsanti:
così si vede direttamente su Telegram quanto è stato utile ogni messaggio. Un voto per persona per
messaggio (si può cambiare). I voti restano solo sul server di casa (FEEDBACK_FILE), mai nel repository:
contengono gli ID degli utenti Telegram. Per ogni messaggio salva anche il titolo, per capire poi
quali tipi di report e allarmi piacciono e quali no.
"""
import json, os, sys, time, urllib.request

TOKEN = os.environ['TELEGRAM_CANALE_TOKEN']
FILE = os.environ.get('FEEDBACK_FILE', os.path.expanduser('~/bots/feedback.json'))
API = f'https://api.telegram.org/bot{TOKEN}/'
# Approvazione dei punti della revisione mensile: solo dalla chat privata del proprietario (FEEDBACK_ADMIN).
ADMIN = os.environ.get('FEEDBACK_ADMIN', '')
REV = os.environ.get('REVISIONE_FILE', os.path.expanduser('~/bots/revisione-approvazione.json'))
ESITI = {'ok': '✅ Approvati', 'mod': '✏️ Da modificare', 'no': '❌ Non approvati'}

def revisione(q):
    """Pulsanti Approva / Modifica / Non approva sotto l'elenco dei punti della revisione."""
    m = q['message']
    if not ADMIN or str(m['chat']['id']) != ADMIN or str(q['from']['id']) != ADMIN:
        call('answerCallbackQuery', {'callback_query_id': q['id'], 'text': 'Solo il proprietario può decidere.'}); return
    scelta = q['data'][4:]
    try: rv = json.load(open(REV))
    except Exception: rv = {}
    rv.update(stato=scelta, quando=time.strftime('%Y-%m-%dT%H:%M'), messaggio=m['message_id'], attende_testo=scelta == 'mod')
    if scelta != 'mod': rv['modifiche'] = rv.get('modifiche', '') if scelta == 'ok' else ''
    json.dump(rv, open(REV, 'w'), ensure_ascii=False, indent=1)
    call('editMessageReplyMarkup', {'chat_id': m['chat']['id'], 'message_id': m['message_id'], 'reply_markup': {'inline_keyboard': [[{'text': ESITI[scelta] + ' — cambia', 'callback_data': 'rev:ok' if scelta != 'ok' else 'rev:no'}]]} if False else revtastiera(scelta)})
    call('answerCallbackQuery', {'callback_query_id': q['id'], 'text': ESITI[scelta]})
    if scelta == 'mod': call('sendMessage', {'chat_id': ADMIN, 'text': '✏️ Scrivi qui sotto, in un messaggio, cosa vuoi cambiare nei punti (aggiungere, togliere, controllare meglio). Lo passo a Claude e a Codex.'})
    print(time.strftime('%d/%m %H:%M'), 'revisione:', scelta)

def revtastiera(scelta=None):
    b = lambda k, t: {'text': ('● ' if scelta == k else '') + t, 'callback_data': 'rev:' + k}
    return {'inline_keyboard': [[b('ok', '✅ Approva'), b('mod', '✏️ Modifica'), b('no', '❌ Non approva')]]}

def testo_admin(msg):
    """Il messaggio scritto dopo "Modifica" diventa la nota per la revisione."""
    if not ADMIN or str(msg['chat']['id']) != ADMIN or not msg.get('text'): return
    try: rv = json.load(open(REV))
    except Exception: return
    if not rv.get('attende_testo'): return
    rv['modifiche'] = (rv.get('modifiche', '') + '\n' + msg['text']).strip(); rv['attende_testo'] = False
    json.dump(rv, open(REV, 'w'), ensure_ascii=False, indent=1)
    call('sendMessage', {'chat_id': ADMIN, 'text': '👍 Modifica salvata: Claude e Codex la useranno nella prossima revisione.'})
    print(time.strftime('%d/%m %H:%M'), 'revisione: modifica ricevuta')

def call(method, body):
    req = urllib.request.Request(API + method, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=70) as r: return json.loads(r.read())

def tastiera(u=0, n=0):
    return {'inline_keyboard': [[{'text': f'👍 Utile' + (f' ({u})' if u else ''), 'callback_data': 'fb:u'},
                                 {'text': f'👎 Non utile' + (f' ({n})' if n else ''), 'callback_data': 'fb:n'}]]}

def carica():
    try: return json.load(open(FILE))
    except Exception: return {'offset': 0, 'messaggi': {}}

def salva(d):
    tmp = FILE + '.tmp'; json.dump(d, open(tmp, 'w'), ensure_ascii=False); os.replace(tmp, FILE)

def gestisci(d, q):
    if q.get('data', '').startswith('rev:') and 'message' in q: return revisione(q)
    if not q.get('data', '').startswith('fb:') or 'message' not in q: return
    m = q['message']; chiave = f"{m['chat']['id']}:{m['message_id']}"
    rec = d['messaggi'].setdefault(chiave, {'titolo': (m.get('text') or '').split('\n')[0][:120], 'data': m.get('date'), 'voti': {}})
    voto = q['data'][3:]; uid = str(q['from']['id'])
    if rec['voti'].get(uid) == voto: call('answerCallbackQuery', {'callback_query_id': q['id'], 'text': 'Hai già votato così. Grazie!'}); return
    rec['voti'][uid] = voto
    u = sum(v == 'u' for v in rec['voti'].values()); n = sum(v == 'n' for v in rec['voti'].values())
    try: call('editMessageReplyMarkup', {'chat_id': m['chat']['id'], 'message_id': m['message_id'], 'reply_markup': tastiera(u, n)})
    except Exception as e: print('Numeri non aggiornati:', type(e).__name__)
    call('answerCallbackQuery', {'callback_query_id': q['id'], 'text': 'Grazie, voto registrato!'})
    print(time.strftime('%d/%m %H:%M'), 'voto', voto, '→', rec['titolo'][:60], f'({u} utile, {n} non utile)')

def main():
    d = carica(); print('In ascolto dei voti…')
    while True:
        try:
            r = call('getUpdates', {'offset': d['offset'], 'timeout': 50, 'allowed_updates': ['callback_query', 'message']})
            for up in r.get('result', []):
                d['offset'] = up['update_id'] + 1
                if 'message' in up:
                    try: testo_admin(up['message'])
                    except Exception as e: print('Messaggio non gestito:', type(e).__name__)
                if 'callback_query' in up:
                    try: gestisci(d, up['callback_query'])
                    except Exception as e: print('Voto non gestito:', type(e).__name__, e)
            if r.get('result'): salva(d)
        except Exception as e:
            print('Collegamento a Telegram:', type(e).__name__); time.sleep(15)

if __name__ == '__main__':
    if '--riepilogo' in sys.argv:  # tabella dei messaggi con i voti, dal più votato
        d = carica()
        for k, r in sorted(d['messaggi'].items(), key=lambda x: -len(x[1]['voti'])):
            u = sum(v == 'u' for v in r['voti'].values()); print(f"👍{u:3} 👎{len(r['voti'])-u:3}  {r['titolo']}")
    else: main()
