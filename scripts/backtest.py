"""Simulazione retrospettiva giornaliera su chiusure definitive, senza DVOL ricostruita."""
import json
from pathlib import Path
from datetime import date, timedelta
import verifica


def run():
    serie = json.loads((Path(__file__).resolve().parents[1]/'history.json').read_text())['p']
    serie = [(date.fromisoformat(d), p) for d,p in serie[:-1] if d >= '2022-01-01']
    for i in range(365, len(serie)-2):
        giorno, prezzo = serie[i]
        passato = [(d.isoformat(), p) for d,p in serie[:i+1]]
        sigma = verifica.realized_sig(passato)
        bande = verifica.project(passato, prezzo, sigma, days=2, seed=int(prezzo))
        for h in (1, 2):
            data, reale = serie[i+h]
            if data == giorno+timedelta(days=h):
                b = bande[h]
                yield h, b[1] <= reale <= b[3], b[0] <= reale <= b[4]


if __name__ == '__main__':
    risultati = list(run())
    for h in (1, 2):
        casi = [r for r in risultati if r[0] == h]
        if casi:
            print(h*24, 'ore', len(casi), 'casi, copertura centrale e ampia',
                  *(f'{sum(r[j] for r in casi)/len(casi):.1%}' for j in (1, 2)))
