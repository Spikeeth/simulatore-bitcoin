"""Punto 9: quanto si sposta da sola la calibrazione delle fasce (scripts/verifica.py, calibrate)?

Dati SIMULATI, non di mercato: passeggiata casuale gaussiana con volatilità nota e fasce già perfette.
Il coefficiente giusto è quindi sempre 1: ogni spostamento è un errore della calibrazione.
Due previsioni al giorno, come nel bot. Nessuna rete, nessun file scritto.
Uso: python3 revisione/punto9_calibrazione.py [prove=200]
"""
import datetime as dt
import math
import os
import random
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import verifica as V

Z90, Z50 = 1.6449, .6745
HS = (1, 7, 21)


class Data(dt.date):
    oggi = None

    @classmethod
    def today(cls):
        return cls.oggi


V.date = Data


def prudente(data):
    """Alternativa: si ritocca solo dopo 30 finestre separate nate DOPO l'ultimo ritocco."""
    for h in HS:
        nuovi = [c for c in data['checks'] if c['h'] == h and c['o'] % (2*h) == 0
                 and c['o'] > data.setdefault('da', {}).get(h, -1)]
        if len(nuovi) < 30:
            continue
        for k, campo, basso, alto, lim in (('k90', 'in90', .85, .95, .7), ('k50', 'in50', .42, .58, .5)):
            q = sum(c[campo] for c in nuovi)/len(nuovi)
            data[k][str(h)] = min(2., max(lim, data[k][str(h)]*(1.04 if q < basso else .97 if q > alto else 1)))
        data['da'][h] = data['t']


def prova(seme, giorni, alternativa):
    r = random.Random(seme)
    w = [0.]
    for _ in range(2*giorni):
        w.append(w[-1] + r.gauss(0, math.sqrt(.5)))
    data = dict(k90={str(h): 1. for h in V.HORIZONS}, k50={str(h): 1. for h in V.HORIZONS}, checks=[])
    ks = []
    for t in range(2*giorni):
        Data.oggi = dt.date(2026, 12, 14) + dt.timedelta(days=t//2)
        data['t'] = t
        for h in HS:
            o = t - 2*h
            if o >= 0:
                z = abs(w[t]-w[o])/math.sqrt(h)
                a, b = ks[o][h]
                data['checks'].append(dict(h=h, o=o, in90=z <= Z90*a, in50=z <= Z50*b, fine=str(t)))
        (prudente if alternativa else V.calibrate)(data)
        ks.append({h: (data['k90'][str(h)], data['k50'][str(h)]) for h in HS})
    return ks[-1]


if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    for giorni in (60, 180):
        for alt in (False, True):
            ris = [prova(s, giorni, alt) for s in range(n)]
            print(f'\n{giorni} giorni · {"alternativa prudente" if alt else "codice di oggi"} · {n} prove')
            for h in HS:
                for j, nome in enumerate(('k90', 'k50')):
                    x = sorted(q[h][j] for q in ris)
                    print(f'  {h:2} giorni {nome}: 9 prove su 10 fra {x[int(.05*n)]:.2f} e {x[int(.95*n)-1]:.2f}; '
                          f'lontano oltre il 10% dal valore giusto nel {100*sum(abs(v-1) > .1 for v in x)/n:.0f}%')
