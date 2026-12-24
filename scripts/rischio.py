"""Rischio di un movimento forte nelle 24 ore: oltre il 3%, in su o in giù.

La direzione non si riesce a prevedere (vedi revisione/DISCUSSIONE.md). Quanto il mercato è agitato invece conta:
dopo giorni agitati i movimenti oltre il 3% sono stati più frequenti che dopo giorni calmi.
Agitazione = ampiezza dei movimenti degli ultimi 7 giorni divisa per quella degli ultimi 90.
La percentuale è la quota di casi simili negli ultimi 1800 giorni. Usa solo chiusure già passate.
"""
import math
from datetime import date

SOGLIA = .03
GIORNI = 1800


def calcola(hist, oggi):
    """hist: [[data, chiusura], ...] in ordine. None se i dati sono pochi o vecchi."""
    righe = [(d, float(p)) for d, p in hist if str(d)[:10] < oggi and float(p) > 0]
    if len(righe) < 600 or (date.fromisoformat(oggi)-date.fromisoformat(str(righe[-1][0])[:10])).days > 5:
        return None
    P = [p for _, p in righe]
    r = [0.0] + [math.log(P[i]/P[i-1]) for i in range(1, len(P))]
    sd = lambda i, k: math.sqrt(sum(x*x for x in r[i-k+1:i+1])/k)

    def livello(i):
        lungo = sd(i, 90)
        q = sd(i, 7)/lungo if lungo else 1
        return 'basso' if q < .7 else 'alto' if q > 1.3 else 'normale'

    casi = [(livello(i), abs(P[i+1]/P[i]-1) > SOGLIA) for i in range(max(90, len(P)-1-GIORNI), len(P)-1)]
    ora = livello(len(P)-1)
    simili = [forte for l, forte in casi if l == ora]
    if len(simili) < 50:
        return None
    return dict(livello=ora, percentuale=round(100*sum(simili)/len(simili)),
                solito=round(100*sum(f for _, f in casi)/len(casi)), casi=len(simili))
