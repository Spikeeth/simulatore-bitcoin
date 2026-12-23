"""Controllo obbligatorio prima di ogni invio nel canale (regola di Eric del 14/12/2026).

Se un controllo fallisce il messaggio NON parte: il turno non viene segnato come fatto, quindi al giro successivo
del report i dati vengono raccolti di nuovo e il messaggio riparte solo se è a posto, anche in ritardo.
Ogni blocco finisce nel log e, dal secondo di fila, in un messaggio privato a Eric (problemi.esito).
"""
import math
import re
from datetime import datetime, UTC, timedelta

ETA_MASSIMA = timedelta(minutes=45)   # oltre, il prezzo base è vecchio: si rifà la previsione
SCARTO_PREZZO = .03                    # prezzo base contro prezzo del report
VUOTI = re.compile(r'\b(None|nan|NaN|inf|null|undefined)\b|\{|\}')


def _numero(x):
    return isinstance(x, (int, float)) and math.isfinite(x)


def problemi(r, testo, turno=None, ora=None):
    """Elenco dei problemi trovati. Lista vuota: si può inviare."""
    ora = ora or datetime.now(UTC)
    out = []
    p = r.get('price')
    if not _numero(p) or not 1000 < p < 10_000_000:
        out.append(f'prezzo del report non plausibile: {p}')
    if VUOTI.search(re.sub(r'<[^>]+>', '', testo or '')):
        out.append('nel testo ci sono valori vuoti o segnaposto (None, nan, parentesi graffe)')
    if not testo or len(testo) > 4000:
        out.append('testo vuoto o oltre il limite di Telegram')
    if turno not in ('mattina', 'sera'):
        return out
    v = r.get('verifica') or {}
    a = v.get('analisi')
    if not a:
        return out + ['manca l’analisi della previsione']
    p0 = v.get('prezzo_base')
    if not _numero(p0) or p0 <= 0:
        return out + [f'prezzo base non valido: {p0}']
    if _numero(p) and abs(p0/p - 1) > SCARTO_PREZZO:
        out.append(f'prezzo base {p0:.0f} e prezzo del report {p:.0f} differiscono di oltre il {SCARTO_PREZZO:.0%}')
    try:
        emessa = datetime.fromisoformat(v['at'])
        if not timedelta(0) <= ora - emessa <= ETA_MASSIMA:
            out.append(f'previsione emessa alle {emessa:%H:%M} UTC: troppo vecchia o nel futuro')
    except Exception:
        out.append('orario della previsione mancante o illeggibile')
    band = v.get('band')
    try:
        b = band[1] if isinstance(band, list) else (band or {}).get('1')
    except IndexError:
        b = None
    if not b or len(b) != 5 or not all(_numero(x) for x in b):
        out.append('fascia a 24 ore mancante')
    else:
        if not all(x < y for x, y in zip(b, b[1:])):
            out.append(f'fascia a 24 ore non ordinata: {b}')
        if not b[0] <= p0 <= b[4]:
            out.append('il prezzo base è fuori dalla fascia ampia a 24 ore')
        larga = (b[3] - b[1]) / p0
        if not .002 <= larga <= .2:
            out.append(f'fascia «1 probabilità su 2» larga {larga:.1%}: non plausibile')
    for e in r.get('medie_eventi') or []:
        if not _numero(e.get('media')) or not .5 <= e['media']/p0 <= 1.5:
            out.append(f"media mobile {e.get('n')} ({e.get('tf')}) non plausibile: {e.get('media')}")
    q = v.get('quote')
    if not q or not all(parola in (testo or '') for parola in ('Rialzo ·', 'Laterale ·', 'Ribasso ·', '1 probabilità su 2')):
        out.append('report incompleto: mancano gli scenari o la fascia centrale')
    if q is not None and (not isinstance(q, list) or len(q) != 3 or not all(_numero(x) and 0 <= x <= 100 for x in q) or sum(q) != 100):
        out.append(f'percentuali degli scenari non valide: {q}')
    f = a.get('fase')
    if f:
        medie = list((f.get('medie') or {}).values())
        if not medie or not all(_numero(m) and m > 0 for m in medie):
            out.append('medie settimanali mancanti o non valide')
        elif _numero(f.get('chiusura')) and not .5 < f['chiusura']/p0 < 2:
            out.append('chiusura settimanale incoerente con il prezzo di oggi')
    return out
