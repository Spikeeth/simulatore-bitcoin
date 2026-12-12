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
# Decisioni di Eric dalla sua chat privata (FEEDBACK_ADMIN): punti delle revisioni mensili e proposte di correzione.
# Ogni decisione appartiene a UNA sola AI (claude o codex): approvazioni e modifiche vanno solo a lei.
ADMIN = os.environ.get('FEEDBACK_ADMIN', '')
DEC = os.environ.get('DECISIONI_FILE', os.path.expanduser('~/bots/decisioni.json'))
ESITI = {'ok': '✅ Approvato', 'mod': '✏️ Da modificare', 'no': '❌ Non approvato'}
NOMI = {'claude': 'Claude', 'codex': 'Codex'}
SIM = os.path.expanduser('~/bots/simulatore-bitcoin')

def dec_carica():
    try: return json.load(open(DEC))
    except Exception: return {'items': {}, 'attende': None}

def dec_salva(d):
    tmp = DEC + '.tmp'; json.dump(d, open(tmp, 'w'), ensure_ascii=False, indent=1); os.replace(tmp, DEC)

def dec_tastiera(i, scelta=None):
    b = lambda k, t: {'text': ('● ' if scelta == k else '') + t, 'callback_data': f'dec:{i}:{k}'}
    return {'inline_keyboard': [[b('ok', '✅ Approva'), b('mod', '✏️ Modifica'), b('no', '❌ Non approva')]]}

def invia(tipo, ai, titolo, testo, repo='', branch=''):
    """Manda a Eric una decisione da prendere (punti della revisione o proposta di correzione) e la registra."""
    d = dec_carica(); i = time.strftime('%y%m%d%H%M%S'); num = None; rifatta = False
    if tipo == 'proposta':
        prec = [v for v in d['items'].values() if v['tipo'] == 'proposta' and branch and v['branch'] == branch and v.get('num')]
        if prec:  # versione rifatta di una correzione già numerata: tiene il suo numero, la vecchia è sostituita
            num = prec[-1]['num']; rifatta = True
            for v in prec: v['gestito'] = True; v['sostituita'] = True
        else: num = d['prossimo'] = d.get('prossimo', 1)
        if not prec: d['prossimo'] = num + 1
    testa = (f"🔎 Punti della revisione di {NOMI.get(ai, ai)}: {titolo}" if tipo == 'punti'
             else f"🛠️ Correzione n.{num}{' (versione rifatta)' if rifatta else ''} di {NOMI.get(ai, ai)}: {titolo}")
    if repo and branch: testa += f"\n📂 {repo} · ramo {branch}"
    r = call('sendMessage', {'chat_id': ADMIN, 'text': (testa + '\n\n' + testo.strip())[:4000], 'reply_markup': dec_tastiera(i)})
    d['items'][i] = {'tipo': tipo, 'ai': ai, 'titolo': titolo, 'repo': repo, 'branch': branch, 'stato': 'in attesa',
                     'modifiche': '', 'msg': r['result']['message_id'], 'quando': time.strftime('%Y-%m-%dT%H:%M'), 'gestito': False, 'num': num}
    dec_salva(d); print(i)

def unisci(it):
    """Approvata una correzione del simulatore: il server la unisce su main da solo (ha la chiave in scrittura)."""
    import subprocess
    cmd = f"cd {SIM} && git pull -q --rebase origin main && git fetch -q origin +{it['branch']}:refs/remotes/origin/{it['branch']} && git merge -q --no-ff -m 'Correzione approvata da Eric: {it['titolo'][:60]}' origin/{it['branch']} && git merge-base --is-ancestor origin/{it['branch']} HEAD && git push -q origin main"
    r = subprocess.run(['bash', '-c', cmd], capture_output=True, text=True, timeout=120)
    if r.returncode == 0:  # l'allarme gira sempre: va riavviato per usare il codice nuovo (il report si rilegge da solo)
        subprocess.run(['bash', '-c', 'SVDIR=$PREFIX/var/service sv restart caldo'], capture_output=True, timeout=30)
    return r.returncode == 0, (r.stderr or r.stdout)[-300:]

def manda(body):
    """Messaggio a Eric che non blocca mai il resto: se Telegram non risponde lo si scrive nel registro."""
    try: call('sendMessage', dict(body, chat_id=ADMIN))
    except Exception as e: print('Messaggio non inviato:', type(e).__name__)

def nome_corr(it): return f"Correzione n.{it.get('num', '?')}"

def stato_correzioni():
    """Una riga per sapere a che punto è ogni correzione (ultimi 45 giorni, versioni sostituite escluse)."""
    d = dec_carica(); lim = time.strftime('%Y-%m-%d', time.localtime(time.time() - 45*86400)); g = {}
    for it in d['items'].values():
        if it['tipo'] != 'proposta' or not it.get('num') or it.get('sostituita') or it['quando'][:10] < lim: continue
        k = ('integrate' if it.get('unita') or (it['stato'] == 'ok' and it['gestito']) else 'approvate, da integrare' if it['stato'] == 'ok'
             else f"in lavorazione da {NOMI.get(it['ai'], it['ai'])} (modifica chiesta)" if it['stato'] == 'mod' else 'non approvate' if it['stato'] == 'no'
             else 'in attesa di una tua decisione')
        g.setdefault(k, []).append(it['num'])
    if not g: return ''
    tot = sum(len(v) for v in g.values())
    return '📋 Stato correzioni: ' + '; '.join(f"{len(v)} su {tot} {k} (n.{', '.join(map(str, sorted(v)))})" for k, v in g.items()) + '.'

def unioni_in_sospeso():
    """Correzioni approvate ma non ancora unite (es. rete caduta): si riprova a ogni giro, al massimo 5 volte."""
    d = dec_carica(); cambiato = False
    for i, it in d['items'].items():
        if it['tipo'] == 'proposta' and it['stato'] == 'ok' and it['repo'].endswith('simulatore-bitcoin') and it['branch'] \
                and not it.get('unita') and it.get('tentativi', 0) < 5:
            ok, err = unisci(it); it['tentativi'] = it.get('tentativi', 0) + 1; cambiato = True
            if ok: it['unita'] = True
            print(time.strftime('%d/%m %H:%M'), 'unione', i, 'ok' if ok else 'fallita: ' + err[:100])
            if ok or it['tentativi'] >= 5:
                dec_salva(d)
                manda({'text': (f"✅ {nome_corr(it)} integrata: è su main e già attiva ({it['titolo']})." if ok
                                 else f"⚠️ {nome_corr(it)} NON integrata: l'unione non riesce ({err[:150]}). Ci pensa {NOMI.get(it['ai'], it['ai'])} alla prossima revisione.")
                                + '\n' + stato_correzioni()})
    if cambiato: dec_salva(d)

def decisione(q):
    m = q['message']; _, i, scelta = q['data'].split(':')
    if not ADMIN or str(m['chat']['id']) != ADMIN or str(q['from']['id']) != ADMIN:
        call('answerCallbackQuery', {'callback_query_id': q['id'], 'text': 'Solo il proprietario può decidere.'}); return
    d = dec_carica(); it = d['items'].get(i)
    if not it: call('answerCallbackQuery', {'callback_query_id': q['id'], 'text': 'Decisione non trovata.'}); return
    it.update(stato=scelta, deciso=time.strftime('%Y-%m-%dT%H:%M'))
    if scelta == 'no': it['gestito'] = True
    d['attende'] = i if scelta == 'mod' else (None if d.get('attende') == i else d.get('attende'))
    dec_salva(d)
    for metodo, corpo in (('answerCallbackQuery', {'callback_query_id': q['id'], 'text': ESITI[scelta]}),
                          ('editMessageReplyMarkup', {'chat_id': ADMIN, 'message_id': m['message_id'], 'reply_markup': dec_tastiera(i, scelta)})):
        try: call(metodo, corpo)
        except Exception as e: print('Telegram non ha risposto a', metodo, type(e).__name__)
    chi = NOMI.get(it['ai'], it['ai'])
    nc = nome_corr(it) if it['tipo'] == 'proposta' else 'Punti della revisione'
    if scelta == 'mod':
        manda({'text': f"✏️ {nc}: scrivi cosa cambiare rispondendo a quel messaggio (o qui sotto). Lo passo solo a {chi}."})
    elif scelta == 'no':
        manda({'text': f"❌ {nc} non approvata: resta ferma." + ('\n' + stato_correzioni() if it['tipo'] == 'proposta' else '')})
    elif scelta == 'ok' and it['tipo'] == 'proposta' and it['repo'].endswith('simulatore-bitcoin') and it['branch']:
        unioni_in_sospeso()
    elif scelta == 'ok' and it['tipo'] == 'proposta':
        manda({'text': f"👍 {nc} approvata: la integra {chi} alla prossima revisione, e te lo scrivo quando è fatta.\n" + stato_correzioni()})
    elif scelta == 'ok':
        manda({'text': f"👍 {nc} approvati."})
    print(time.strftime('%d/%m %H:%M'), 'decisione', i, it['tipo'], it['ai'], scelta)

def testo_admin(msg):
    """Il testo scritto dopo "Modifica" (meglio come risposta al messaggio) va alla decisione giusta, quindi a una sola AI."""
    if not ADMIN or str(msg['chat']['id']) != ADMIN: return
    if msg.get('voice') or msg.get('audio'):  # i vocali non si possono ancora trascrivere qui: lo si dice, niente silenzio
        call('sendMessage', {'chat_id': ADMIN, 'reply_to_message_id': msg['message_id'], 'text': '🎙️ I vocali non riesco ancora a leggerli. Rispondi al messaggio dettando con il microfono della tastiera: diventa testo e lo passo all\'AI giusta.'}); return
    if not msg.get('text'): return
    d = dec_carica(); rif = (msg.get('reply_to_message') or {}).get('message_id')
    i = next((k for k, v in d['items'].items() if v['msg'] == rif), None) if rif else d.get('attende')
    if not i or i not in d['items']: return
    it = d['items'][i]; it['modifiche'] = (it.get('modifiche', '') + '\n' + msg['text']).strip(); it['stato'] = 'mod'; it['gestito'] = False
    if d.get('attende') == i: d['attende'] = None
    dec_salva(d)
    call('sendMessage', {'chat_id': ADMIN, 'reply_to_message_id': msg['message_id'], 'text': f"👍 Modifica salvata e passata solo a {NOMI.get(it['ai'], it['ai'])}: {nome_corr(it) if it['tipo'] == 'proposta' else 'punti'} ora è in lavorazione, ti arriva rifatta con i pulsanti.\n" + stato_correzioni()})
    print(time.strftime('%d/%m %H:%M'), 'modifica per', it['ai'], i)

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
    if q.get('data', '').startswith('dec:') and 'message' in q: return decisione(q)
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
            unioni_in_sospeso()
        except Exception as e:
            print('Collegamento a Telegram:', type(e).__name__); time.sleep(15)

if __name__ == '__main__':
    if sys.argv[1:2] == ['--invia']:  # --invia <punti|proposta> <claude|codex> <titolo> [repo] [ramo]  (testo su stdin)
        a = sys.argv[2:] + ['', '']; invia(a[0], a[1], a[2], sys.stdin.read(), a[3], a[4])
    elif sys.argv[1:2] == ['--mie']:  # --mie <claude|codex>: decisioni di Eric rivolte SOLO a quella AI, ancora da gestire
        d = dec_carica(); print(json.dumps({k: v for k, v in d['items'].items() if v['ai'] == sys.argv[2] and not v['gestito']}, ensure_ascii=False, indent=1))
    elif sys.argv[1:2] == ['--gestito']:  # --gestito <id>: l'AI ha applicato la decisione
        d = dec_carica(); it = d['items'][sys.argv[2]]; it['gestito'] = True; dec_salva(d); print('ok')
        if it['tipo'] == 'proposta' and it['stato'] == 'ok' and it.get('num') and not it.get('unita'):
            manda({'text': f"✅ {nome_corr(it)} integrata da {NOMI.get(it['ai'], it['ai'])} ({it['titolo']}).\n" + stato_correzioni()})
    elif sys.argv[1:2] == ['--stato']: print(stato_correzioni())
    elif '--riepilogo' in sys.argv:  # tabella dei messaggi con i voti, dal più votato
        d = carica()
        for k, r in sorted(d['messaggi'].items(), key=lambda x: -len(x[1]['voti'])):
            u = sum(v == 'u' for v in r['voti'].values()); print(f"👍{u:3} 👎{len(r['voti'])-u:3}  {r['titolo']}")
    else: main()
