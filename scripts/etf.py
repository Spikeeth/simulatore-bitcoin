"""Flussi netti degli ETF spot Bitcoin americani.

Fonte principale: TFTC (JSON libero, cifre di SoSoValue). Se c'è la chiave SOSOVALUE_KEY si legge anche SoSoValue
e si tiene il dato più recente. La Borsa americana chiude alle 22 italiane (le 21 per noi in alcune settimane di
cambio ora): alle 21 il dato del giorno non esiste, al mattino di solito c'è quello del giorno prima.
Il dato si mostra con la sua data. Non vota nella direzione finché non è provato.
"""
import json, math, os, urllib.request
from datetime import date

TFTC = 'https://www.tftc.io/bitcoin-etf-flows/latest.json'
SOSO = 'https://openapi.sosovalue.com/openapi/v1/etfs/summary-history?symbol=BTC&country_code=US&limit=10'
MESI = 'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split()


def sessioni_tftc(d):
    return {x['date'][:10]: float(x['netFlowUsd']) for x in [*d.get('recentSessions', []), d.get('latestSession') or {}]
            if x.get('date') and x.get('netFlowUsd') is not None}


def sessioni_soso(d):
    righe = d.get('data', []) if isinstance(d, dict) else d
    if isinstance(righe, dict):
        righe = righe.get('list', [])
    return {str(x['date'])[:10]: float(x['total_net_inflow']) for x in righe
            if x.get('date') and x.get('total_net_inflow') is not None}


def _soso(chiave):
    req = urllib.request.Request(SOSO, headers={'x-soso-api-key': chiave, 'User-Agent': 'simulatore-bitcoin'})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())


def leggi(get):
    """Ultime sedute disponibili: {'data', 'netto', 'somma5', 'n', 'fonte'}. Errore se nessuna fonte risponde."""
    lette, errori = [], []
    try:
        lette.append((sessioni_tftc(get(TFTC)), 'TFTC, dati SoSoValue'))
    except Exception as e:
        errori.append(f'TFTC {type(e).__name__}')
    if os.environ.get('SOSOVALUE_KEY'):
        try:
            lette.append((sessioni_soso(_soso(os.environ['SOSOVALUE_KEY'])), 'SoSoValue'))
        except Exception as e:
            errori.append(f'SoSoValue {type(e).__name__}')
    oggi = date.today().isoformat()
    lette = [({g: v for g, v in s.items() if g <= oggi and math.isfinite(v)}, f) for s, f in lette]
    lette = [x for x in lette if x[0]]
    if not lette:
        raise ValueError('flussi ETF non letti: ' + (', '.join(errori) or 'risposta vuota'))
    s, fonte = max(lette, key=lambda x: (max(x[0]), len(x[0])))
    giorni = sorted(s)
    return dict(data=giorni[-1], netto=s[giorni[-1]], somma5=sum(s[g] for g in giorni[-5:]), n=len(giorni[-5:]), fonte=fonte)


def milioni(x):
    return f"{'+' if x > 0 else '−' if x < 0 else ''}{abs(x)/1e6:,.0f}".replace(',', '.') + ' milioni $'


def parole(x):
    """Senza segni: «usciti 77 milioni $» si legge meglio di «−77 milioni $»."""
    return ('entrati ' if x > 0 else 'usciti ' if x < 0 else 'netto nullo, ') + milioni(abs(x)).lstrip('+')


def frase(e):
    d = date.fromisoformat(e['data'])
    return (f"🏦 <b>ETF americani</b> (fondi in Borsa che comprano Bitcoin) · {d.day} {MESI[d.month-1]}: {parole(e['netto'])}. "
            f"Nelle ultime {e['n']} sedute: {parole(e['somma5'])}. Fonte: {e['fonte']}.")


def riga(e):
    """Riga per la pagina e il report: informativa, voto neutro."""
    return dict(at=e['data'], rows=[['Flussi netti degli ETF', milioni(e['netto']),
                f"Ultime {e['n']} sedute: {milioni(e['somma5'])}. Fonte: {e['fonte']}. Per ora non vota: va prima provato.", 'neutral']])
