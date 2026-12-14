"""Medie mobili esponenziali (EMA) 5, 10, 20, 60 e 223 su candele giornaliere e da 4 ore di Binance.

Origine (richiesta di Eric, 14/12/2026): set di medie del trader «Scalping The Bull» (indicatori open source su
TradingView, EMA 5, 10, 60, 223 più una media aggiuntiva a 20). Nel canale si scrive solo quando succede qualcosa:
- incrocio: l'ultima candela chiusa ha chiuso dall'altra parte della media rispetto alla precedente;
- tocco: la candela è arrivata sulla media (minimo o massimo) ma ha chiuso dalla stessa parte; conta quante volte
  è successo nelle ultime TOCCHI_FINESTRA candele (la seconda volta è il segnale che interessa a Eric);
- vicino: il prezzo di adesso è entro VICINO della media.
Niente frase se il prezzo sta semplicemente sotto o sopra tutte le medie: non è una notizia.
Le soglie sono provvisorie e registrate nel protocollo. Peso direzionale zero: sono fatti, non previsioni.
"""
from datetime import datetime, UTC
from math import isfinite

PERIODI = (5, 10, 20, 60, 223)
# Eventi nel canale senza la EMA 5: sta così vicina al prezzo che la tocca quasi sempre (decisione di Eric, 14/12).
# La EMA 5 resta nel grafico.
PERIODI_EVENTI = (10, 20, 60, 223)
INTERVALLI = {'1d': 'giornaliere', '4h': 'da 4 ore'}
URL = 'https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval={}&limit=1000'
VICINO = {'1d': .005, '4h': .003}
TOCCHI_FINESTRA = 10


def ema(valori, n):
    """EMA classica (alfa = 2/(n+1)), partenza dalla media semplice delle prime n chiusure. None finché non ci sono n valori."""
    if len(valori) < n:
        return [None]*len(valori)
    a = 2/(n+1)
    out = [None]*(n-1) + [sum(valori[:n])/n]
    for v in valori[n:]:
        out.append(out[-1] + a*(v - out[-1]))
    return out


def chiuse(get, intervallo, ora=None):
    """Candele chiuse: (apertura ms, massimo, minimo, chiusura). L'ultima, ancora aperta, si scarta."""
    ora = ora or datetime.now(UTC)
    k = get(URL.format(intervallo))
    # (apertura ms, massimo, minimo, chiusura, prezzo di apertura): il quinto valore serve solo al grafico
    righe = [(int(x[0]), float(x[2]), float(x[3]), float(x[4]), float(x[1])) for x in k if int(x[6]) < ora.timestamp()*1000]
    if len(righe) < 3*max(PERIODI):
        raise ValueError(f'candele {intervallo} insufficienti: {len(righe)}')
    passo = 86400000 if intervallo == '1d' else 14400000
    if not passo <= ora.timestamp()*1000 - righe[-1][0] < 2*passo:
        raise ValueError('ultima candela mancante')
    for i, (t,h,l,c,o) in enumerate(righe):
        if not (0 < l <= min(o, c) and max(o, c) <= h and isfinite(h)) or (i and t-righe[i-1][0] != passo):
            raise ValueError('serie Binance irregolare')
    return righe


def eventi(candele, intervallo, prezzo):
    """Eventi sull'ultima candela chiusa per ciascuna media."""
    chiusure = [c[3] for c in candele]
    out = []
    for n in PERIODI_EVENTI:
        m = ema(chiusure, n)
        t, h, l, c = candele[-1][:4]
        mm, mp, cp = m[-1], m[-2], chiusure[-2]
        base = dict(tf=intervallo, n=n, media=round(mm, 2), candela=t)
        if (cp - mp)*(c - mm) < 0:
            out.append(dict(base, tipo='incrocio', verso='sopra' if c > mm else 'sotto'))
            continue
        # Un incrocio non è un tocco. Le due chiusure devono stare dallo stesso lato.
        def tocco(i):
            return (candele[i][2] <= m[i] <= candele[i][1]
                    and (chiusure[i-1]-m[i-1])*(chiusure[i]-m[i]) > 0)

        if tocco(-1):
            volte = sum(tocco(i) and (chiusure[i] > m[i]) == (c > mm)
                        for i in range(-TOCCHI_FINESTRA, 0))
            if volte >= 2:
                out.append(dict(base, tipo='tocco', verso='sopra' if c > mm else 'sotto', volte=volte))
                continue
        if abs(prezzo-mm) <= mm*VICINO[intervallo] + 1e-10:
            out.append(dict(base, tipo='vicino', verso='sopra' if prezzo > mm else 'sotto'))
    return out


def leggi(get, prezzo, ora=None, candele=None):
    """Eventi su 1d e 4h. Se 'candele' è un dizionario, ci lascia le candele lette (servono al grafico)."""
    tutti = []
    for intervallo in INTERVALLI:
        k = chiuse(get, intervallo, ora)
        if candele is not None:
            candele[intervallo] = k
        tutti += eventi(k, intervallo, prezzo)
    return tutti


def chiave(e):
    return f"{e['tf']}-{e['n']}-{e['tipo']}-{e['candela']}"


def nuovi(tutti, gia):
    """Solo gli eventi non ancora scritti nel canale (stessa media, stesso tipo, stessa candela)."""
    scritti = set(gia)
    ordine = {'incrocio': 0, 'tocco': 1, 'vicino': 2}
    candidati = [e for e in tutti if chiave(e) not in scritti]
    return sorted(candidati, key=lambda e: (ordine[e['tipo']], -e['n'], e['tf'] != '1d'))[:4]


def frasi(ev, usd):
    """Testo per chi non è esperto. Incroci prima, poi tocchi ripetuti, poi vicinanze. Massimo 4 righe."""
    ordine = {'incrocio': 0, 'tocco': 1, 'vicino': 2}
    ev = sorted(ev, key=lambda e: (ordine[e['tipo']], -e['n'], e['tf'] != '1d'))
    righe = []
    for e in ev:
        nome = (f"media a {e['n']} giorni" if e['tf'] == '1d' else f"media a {e['n']} candele da 4 ore") + f" ({usd(e['media'])})"
        if e['tipo'] == 'incrocio':
            righe.append(f"• Bitcoin ha chiuso {'sopra' if e['verso'] == 'sopra' else 'sotto'} la {nome}: "
                         + ('il prezzo l’ha superata verso l’alto.' if e['verso'] == 'sopra' else 'il prezzo l’ha rotta verso il basso.'))
        elif e['tipo'] == 'tocco' and e['volte'] >= 2:
            righe.append(f"• Bitcoin ha toccato la {nome} per la {e['volte']}ª volta nelle ultime {TOCCHI_FINESTRA} candele, senza superarla: "
                         + ('per ora la media fa da pavimento.' if e['verso'] == 'sopra' else 'per ora la media fa da tetto.'))
        elif e['tipo'] == 'vicino':
            righe.append(f"• Bitcoin è a un passo dalla {nome}, {'appena sopra' if e['verso'] == 'sopra' else 'appena sotto'}: livello da guardare.")
        if len(righe) == 4:
            break
    if not righe:
        return ''
    return ('\n📏 <b>Medie mobili</b> (prezzo medio delle ultime candele: molti trader le usano come riferimento, '
            'per questo segnaliamo quando il prezzo le supera, le tocca più volte o ci arriva vicino)\n' + '\n'.join(righe))
