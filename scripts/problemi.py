"""Problemi delle fonti dati: mai in silenzio.

Ogni lettura di una fonte (Binance, Hyperliquid, Gate.io, Deribit, FRED, ...) chiama esito(): None se è andata bene,
altrimenti l'errore. Ogni errore va nel log subito. Se la stessa fonte fallisce DOPO volte di fila (formato cambiato,
fonte giù, dati vuoti), parte un messaggio privato al proprietario (FEEDBACK_ADMIN) con fonte, errore e da quando:
da lì si sistema la lettura del nuovo formato o si passa a un'altra fonte con gli stessi dati. Quando la fonte torna,
arriva un secondo messaggio. Lo stato resta sul server (PROBLEMI_FILE), non nel repository.
Anche i messaggi del canale dicono quali fonti non si leggono in quel momento (non_letti()).
"""
import json, os, time, urllib.request

FILE = os.environ.get('PROBLEMI_FILE', os.path.expanduser('~/bots/problemi-fonti.json'))
PROMEMORIA = 7*86400  # un guasto che dura si ricorda una volta a settimana
DOPO = 2  # fallimenti di fila prima del messaggio privato (allarme ogni 5 min ≈ 10 minuti); il log li ha tutti

def _carica():
    try: return json.load(open(FILE, encoding='utf-8'))
    except Exception: return {}

def _salva(st):
    tmp = FILE + '.tmp'; json.dump(st, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); os.replace(tmp, FILE)

def _invia(testo):
    token, admin = os.environ.get('TELEGRAM_CANALE_TOKEN'), os.environ.get('FEEDBACK_ADMIN')
    if not token or not admin:
        print('AVVISO PROBLEMA NON INVIATO (mancano TELEGRAM_CANALE_TOKEN o FEEDBACK_ADMIN):', testo.replace('\n', ' | ')); return False
    try:
        req = urllib.request.Request(f'https://api.telegram.org/bot{token}/sendMessage', data=json.dumps({'chat_id': admin, 'text': testo}).encode(),
                                     headers={'Content-Type': 'application/json'})
        urllib.request.urlopen(req, timeout=20).read(); return True
    except Exception as e:
        print('AVVISO PROBLEMA NON INVIATO:', type(e).__name__, testo.replace('\n', ' | ')); return False

def esito(fonte, errore=None, chi='allarme momento caldo'):
    """Registra com'è andata la lettura di una fonte. errore=None: letta bene."""
    try: st = _carica()
    except Exception: st = {}
    s = st.get(fonte) or {'fila': 0, 'avvisato': False}
    if errore is None:
        if s.get('avvisato'): _invia(f"✅ Fonte di nuovo leggibile ({chi}): {fonte}, dopo {s['fila']} tentativi falliti di fila (dal {s.get('dal')}).")
        if s.get('fila'): print(f'Fonte di nuovo leggibile: {fonte}')
        st.pop(fonte, None)
    else:
        err = f'{type(errore).__name__}: {errore}' if isinstance(errore, BaseException) else str(errore)
        s.update(fila=s.get('fila', 0)+1, ultimo=err[:300], dal=s.get('dal') or time.strftime('%d/%m %H:%M'), chi=chi)
        print(f"PROBLEMA FONTE {fonte} ({s['fila']}° di fila): {err[:300]}")
        if s['fila'] >= DOPO and not s.get('avvisato'):
            s['ricordato'] = time.time()
            s['avvisato'] = _invia(f"⚠️ Fonte dati che non si legge ({chi})\nFonte: {fonte}\nErrore: {err[:300]}\n"
                                   f"Fallisce dal {s['dal']} ({s['fila']} volte di fila). Finché non si sistema, i controlli che usano questa fonte NON funzionano.\n"
                                   "Da fare: leggere il nuovo formato o prendere gli stessi dati da un'altra fonte.")
        elif s.get('avvisato') and time.time()-s.get('ricordato', 0) >= PROMEMORIA:
            if _invia(f"⏰ Ancora non si legge ({chi}): {fonte}, dal {s['dal']} ({s['fila']} volte di fila). Ultimo errore: {err[:200]}"):
                s['ricordato'] = time.time()
        st[fonte] = s
    try: _salva(st)
    except Exception as e: print('Stato dei problemi non salvato:', type(e).__name__, e)

def non_letti(chi=None):
    """Le fonti che in questo momento non si leggono (per scriverlo anche nei messaggi del canale)."""
    return [f for f, s in _carica().items() if s.get('fila') and (chi is None or s.get('chi') == chi)]
