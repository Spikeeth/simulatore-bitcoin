"""Eseguire con python3 scripts/confronto_v2.py. Vedi revisione/PROTOCOLLO-2.md."""
import json
from datetime import date, timedelta
from pathlib import Path
from statistics import mean
from math import log, sqrt
from random import Random
from strategia import fase, classe, brier, PERIODI

NOMI = [f"media{n}" for n in PERIODI] + ["pendenza60", "calo52", "vol7"]


def campioni(hist, esponenziali=False):
    from medie import ema
    domeniche = []
    rend = [log(b[1]/a[1]) for a,b in zip(hist,hist[1:])]
    sett = None
    for i, (d,p) in enumerate(hist):
        if esponenziali and i and date.fromisoformat(d).weekday() == 0:
            domeniche.append(hist[i-1][1])
        if d < '2019-01-01':
            continue
        giorno = date.fromisoformat(d)
        if sett is None or giorno.weekday() == 0:
            sett = fase(hist[:i], giorno)
            if sett and esponenziali:
                for n in PERIODI:
                    serie = ema(domeniche,n)
                    sett['medie'][str(n)] = serie[-1]
                    if n == 60:
                        sett['pendenza60'] = serie[-1]/serie[-5]-1
        if sett is None:
            continue
        v7, v30 = [sqrt(mean(x*x for x in rend[i-n:i])) for n in (7,30)]
        sopra = [sett['chiusura'] > sett['medie'][str(n)] for n in PERIODI]
        yield d,p,v30,(*sopra, sett['pendenza60'] > 0, sett['distanza52'] < -.2, v7 > v30)


def confronto(dati, h, dinamica, separate=False):
    """Origini giornaliere (finestre sovrapposte). L'addestramento usa solo origini il cui esito è già
    maturato alla chiusura dell'origine valutata (k + h <= i). Con separate=True: origini distanti h (versione 2.0.1)."""
    def esito(j):
        soglia = (.3*dati[j][2] if dinamica else .01)*sqrt(h)
        return classe(dati[j+h][1]/dati[j][1], soglia)
    base = [1,1,1]
    gruppi = [[[1,1,1],[1,1,1]] for _ in NOMI]
    def impara(k):
        y = esito(k)
        for c in [base]+[g[int(s)] for g,s in zip(gruppi,dati[k][3])]:
            c[y] += 1
    k = 0
    for i in range(0, len(dati)-h, h if separate else 1):
        if separate:
            pronti = range(k, i)
            k = i
            # nella versione separata si impara solo dalle origini valutate, come prima
            pronti = [j for j in pronti if j % h == 0]
        else:
            pronti = range(k, max(k, i-h+1))
            k = max(k, i-h+1)
        for j in pronti:
            impara(j)
        d,p,sig,stati = dati[i]
        y = esito(i)
        if d >= '2024-01-01':
            yield [brier([n/sum(c) for n in c],y) for c in [base]+[g[int(s)] for g,s in zip(gruppi,stati)]]


def intervallo(righe,blocco_giorni):
    rng = Random(42)
    n = len(righe)
    blocco = blocco_giorni
    stime = []
    for _ in range(1000):
        indici = []
        while len(indici)<n:
            start = rng.randrange(n)
            indici.extend((start+j)%n for j in range(blocco))
        somme = [sum(col) for col in zip(*(righe[j] for j in indici[:n]))]
        stime.append([1-x/somme[0] for x in somme[1:]])
    return [(sorted(c)[24],sorted(c)[974]) for c in zip(*stime)]


if __name__ == '__main__':
    hist = json.loads((Path(__file__).resolve().parents[1]/'history.json').read_text())['p'][:-1]
    assert all(date.fromisoformat(a[0])+timedelta(days=1)==date.fromisoformat(b[0]) for a,b in zip(hist,hist[1:]))
    import sys
    dati = list(campioni(hist, esponenziali="--ema" in sys.argv))
    separate = '--separate' in sys.argv
    for h in (1,7,30,90):
        for dinamica in (False,True):
            righe = list(confronto(dati,h,dinamica,separate))
            base,*altri = map(mean,zip(*righe))
            blocco = (30+h-1)//h if separate else max(30,h)
            print(h,'dinamica' if dinamica else 'fissa',len(righe), 'Brier base',round(base,4), f'(blocchi da {blocco} origini)')
            for nome,x,(lo,hi) in zip(NOMI,altri,intervallo(righe,blocco)):
                print(f'  {nome} {1-x/base:.2%} [{lo:.2%}, {hi:.2%}]')
