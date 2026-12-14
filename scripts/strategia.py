"""Strategia 2.0. I parametri descrittivi hanno peso direzionale zero."""
from datetime import date, timedelta
from statistics import mean
from math import log, sqrt

VERSIONE = '2.0.4'
# Cambia solo quando cambia il calcolo delle probabilità a 24 ore: i punteggi dal vivo non ripartono per testi o medie descrittive.
MODELLO = 'prob24-1'
MODELLI_COMPATIBILI = {'2.0.0': MODELLO, '2.0.1': MODELLO}
PERIODI = (5, 10, 20, 60, 223)
HALVING = [date.fromisoformat(d) for d in ('2012-11-28','2016-07-09','2020-05-11','2024-04-20')]


def fase(hist, oggi):
    domenica = oggi - timedelta(days=oggi.weekday()+1)
    prezzi = dict(hist)
    settimane = [prezzi.get((domenica-timedelta(weeks=i)).isoformat()) for i in reversed(range(max(PERIODI)))]
    if not all(settimane):
        return None
    medie = {str(n): mean(settimane[-n:]) for n in PERIODI}
    p = settimane[-1]
    serie = [p, *medie.values()]
    nome = 'mista'
    if all(a > b for a,b in zip(serie, serie[1:])):
        nome = 'rialzista'
    elif all(a < b for a,b in zip(serie, serie[1:])):
        nome = 'ribassista'
    sotto = sum(p < m for m in medie.values())
    return dict(al=domenica.isoformat(), fase=nome, chiusura=p, medie=medie, sotto=sotto,
                distanza52=p/max(settimane[-52:])-1,
                pendenza60=medie['60']/mean(settimane[-64:-4])-1,
                giorni_halving=(domenica-max(d for d in HALVING if d <= domenica)).days)


def classe(valore, soglia):
    return 0 if valore > 1+soglia else 2 if valore < 1-soglia else 1


def frequenze(rapporti, soglia):
    conteggi = [0, 0, 0]
    for r in rapporti:
        conteggi[classe(r, soglia)] += 1
    return [n / len(rapporti) for n in conteggi]


def brier(q, esito):
    return sum((p - (i == esito))**2 for i, p in enumerate(q))


def esperimento(hist, prezzi24, p0, sig, dvol, ohlc, oggi):
    prezzi = [p for d,p in hist if d < oggi][-366:]
    rapporti = [b/a for a,b in zip(prezzi,prezzi[1:])]
    def vol(n):
        return sqrt(mean(log(x)**2 for x in rapporti[-n:]))
    v30 = vol(30)
    misure = dict(vol7_30=vol(7)/v30 if v30 else None,
                  implicita_realizzata=sig/v30 if dvol and v30 else None)
    giorni = [x for x in (ohlc or []) if x.get('d','9999') < oggi][-20:]
    if len(giorni) == 20:
        alto = max(x['h'] for x in giorni)
        basso = min(x['l'] for x in giorni)
        if alto > basso:
            misure['canale20'] = (p0-basso)/(alto-basso)
    prove = {}
    movimenti = [p/p0 for p in prezzi24]
    # 'dinamica' usa la stessa volatilità del confronto storico (realizzata a 30 giorni);
    # 'dinamica_dvol' è un esperimento separato con la volatilità attesa di Deribit.
    soglie = [('fissa', .01), ('dinamica', .3*v30)]
    if dvol:
        soglie.append(('dinamica_dvol', .3*sig))
    for nome, soglia in soglie:
        prove[nome] = dict(soglia=soglia, modello=frequenze(movimenti, soglia),
                           storico=frequenze(rapporti, soglia))
    return dict(versione=VERSIONE, modello=MODELLO, fase=fase(hist, date.fromisoformat(oggi)),
                misure=misure, prove=prove)


def pubblicata(p):
    """Conta solo le previsioni uscite davvero nel canale. Prima della 2.0.2 non c'era il controllo, quindi valgono tutte."""
    return p.get('pubblicata', 'modello' not in p.get('analisi', {}))


def modello_di(analisi):
    return analisi.get('modello') or MODELLI_COMPATIBILI.get(analisi.get('versione'))


def punteggi(data):
    previsioni = {p['at']:p for p in data['items'] if p.get('turno') in ('mattina','sera')
                  and modello_di(p.get('analisi', {})) == MODELLO and pubblicata(p)}
    risultati = {}
    prossima = ''
    for c in sorted(data['checks'], key=lambda x:x['at']):
        if c['h'] != 1 or c['at'] < prossima or c['at'] not in previsioni:
            continue
        p = previsioni[c['at']]
        prossima = c['fine']
        for nome, prova in p['analisi']['prove'].items():
            if 'modello' not in p['analisi'] and nome != 'fissa':
                continue  # prima della 2.0.2 la soglia dinamica usava DVOL: esperimento diverso
            y = classe(c['actual']/p['p0'], prova['soglia'])
            risultati.setdefault(nome, []).append([brier(q,y) for q in
                (prova['modello'], prova['storico'], [0,1,0], [1/3]*3)])
    out = {}
    for nome, righe in risultati.items():
        modello, storico, laterale, uniforme = map(mean, zip(*righe))
        out[nome] = dict(n=len(righe), modello=modello, storico=storico, laterale=laterale,
                         uniforme=uniforme, skill=1-modello/storico if storico else None)
    return out
