"""Eseguire con python3 scripts/confronto_v2.py. Vedi revisione/PROTOCOLLO-2.md."""
import json
from datetime import date, timedelta
from pathlib import Path
from statistics import mean
from math import log, sqrt
from random import Random
from strategia import fase, classe, brier, PERIODI

NOMI = [f"media{n}" for n in PERIODI] + ["pendenza60", "calo52", "vol7"]


def campioni(hist):
    rend = [log(b[1]/a[1]) for a,b in zip(hist,hist[1:])]
    sett = None
    for i, (d,p) in enumerate(hist):
        if d < '2019-01-01':
            continue
        giorno = date.fromisoformat(d)
        if sett is None or giorno.weekday() == 0:
            sett = fase(hist[:i], giorno)
        if sett is None:
            continue
        v7, v30 = [sqrt(mean(x*x for x in rend[i-n:i])) for n in (7,30)]
        sopra = [sett['chiusura'] > sett['medie'][str(n)] for n in PERIODI]
        yield d,p,v30,(*sopra, sett['pendenza60'] > 0, sett['distanza52'] < -.2, v7 > v30)


def confronto(dati, h, dinamica):
    base = [1,1,1]
    gruppi = [[[1,1,1],[1,1,1]] for _ in NOMI]
    for i in range(0,len(dati)-h,h):
        d,p,sig,stati = dati[i]
        soglia = (.3*sig if dinamica else .01)*sqrt(h)
        y = classe(dati[i+h][1]/p,soglia)
        conti = [base]+[g[int(s)] for g,s in zip(gruppi,stati)]
        if d >= '2024-01-01':
            yield [brier([n/sum(c) for n in c],y) for c in conti]
        for c in conti:
            c[y] += 1


def intervallo(righe,h):
    rng = Random(42)
    n = len(righe)
    blocco = (30+h-1)//h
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
    dati = list(campioni(hist))
    for h in (1,7,30,90):
        for dinamica in (False,True):
            righe = list(confronto(dati,h,dinamica))
            base,*altri = map(mean,zip(*righe))
            print(h,'dinamica' if dinamica else 'fissa',len(righe), 'Brier base',round(base,4))
            for nome,x,(lo,hi) in zip(NOMI,altri,intervallo(righe,h)):
                print(f'  {nome} {1-x/base:.2%} [{lo:.2%}, {hi:.2%}]')
