"""Testo delle liquidazioni per i messaggi: fonte, ora e copertura sempre scritte."""
from datetime import datetime
from zoneinfo import ZoneInfo

ROMA = ZoneInfo('Europe/Rome')


def _usd(x):
    return f'{x:,.0f}'.replace(',', '.') + ' $'


def _zona(z, col, prezzo):
    btc = f'{z[col]:,.0f}'.replace(',', '.')
    if z[0] <= prezzo <= z[1]:
        dove = 'il prezzo è già dentro'
    else:
        d = 100*min(abs(z[0]/prezzo-1), abs(z[1]/prezzo-1))
        dove = 'a ' + f'{d:.1f}'.replace('.', ',') + '%'
    return f"fra {_usd(z[0])} e {_usd(z[1])} ({btc} BTC, {dove})"


def fatte(dati, gate=None):
    """Liquidazioni già avvenute nelle ultime 24 ore: più exchange se disponibili, altrimenti solo Gate.io."""
    q = dati or gate
    if not q:
        return ''
    m = lambda x: f'{x/1e6:.1f}'.replace('.', ',') + ' milioni $'
    # Coinalyze chiede di citare la fonte con un collegamento
    fonte = f"Fonte <a href=\"https://coinalyze.net\">Coinalyze</a>: {', '.join(dati['sedi'])}." if dati else 'Solo Gate.io.'
    return (f"💥 <b>Già liquidati in 24 ore</b>\nLong: {m(q['long_liq'])} · Short: {m(q['short_liq'])}\n<i>{fonte}</i>")


def zone(lm, prezzo):
    """Gruppo più vicino per lato (prima il lato con più BTC) e più grande entro il 10%."""
    if not lm or not lm.get('levels'):
        return ''
    lati = []
    for nome, col, vicino, grande in (('Long', 2, 'nearLong', 'bigLong'), ('Short', 3, 'nearShort', 'bigShort')):
        superata = (lambda z: z[0] > prezzo) if nome == 'Long' else (lambda z: z[1] < prezzo)
        v, g = (z if z and not superata(z) else None for z in (lm.get(vicino), lm.get(grande)))
        v, g = v or g, g if v else None
        if not v:
            continue
        riga = f"{'⬇️' if nome == 'Long' else '⬆️'} {nome} liquidabili più vicini: {_zona(v, col, prezzo)}"
        if g and g != v:
            riga += f"\n     il blocco più grande: {_zona(g, col, prezzo)}"
        lati.append((v[col], riga))
    ora = datetime.fromisoformat(lm['at'].replace('Z', '+00:00')).astimezone(ROMA)
    cop = f", circa il {100*lm['coverage']:.0f}% delle posizioni aperte lì" if lm.get('coverage') else ', copertura non nota'
    return '\n'.join([f"🧲 <b>Zone di liquidazione</b> (solo Hyperliquid, ore {ora:%H:%M}{cop})",
                      *([riga for _, riga in sorted(lati, key=lambda x: -x[0])]
                        or ['Nessun gruppo di almeno 50 BTC entro il 10% dal prezzo.']),
                      '<i>Se il prezzo entra in una di queste fasce, quelle posizioni possono essere chiuse a forza e il movimento può accelerare.</i>'])
