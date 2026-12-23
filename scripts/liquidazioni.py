"""Testo delle liquidazioni per i messaggi: fonte, ora e copertura sempre scritte."""
from datetime import datetime
from zoneinfo import ZoneInfo

ROMA = ZoneInfo('Europe/Rome')


def _usd(x):
    return f'{x:,.0f}'.replace(',', '.') + ' $'


def _zona(lato, z, col, prezzo):
    btc = f'{z[col]:,.0f}'.replace(',', '.')
    d = 0 if z[0] <= prezzo <= z[1] else 100*abs((z[0]+z[1])/2/prezzo-1)
    distanza = f'{d:.0f}%' if d >= 1 else 'meno dell’1%'
    return f"{lato} {_usd(z[0])}–{_usd(z[1])} ({btc} BTC, {distanza})"


def fatte(gate):
    """Liquidazioni già avvenute nelle ultime 24 ore (Gate.io)."""
    if not gate:
        return ''
    m = lambda x: f'{x/1e6:.1f}'.replace('.', ',') + ' milioni $'
    return f"💥 Già liquidati in 24 ore (solo Gate.io): {m(gate['long_liq'])} di long, {m(gate['short_liq'])} di short."


def zone(lm, prezzo):
    """Gruppo più vicino (almeno la soglia) e gruppo più grande entro il 10%, da una mappa Hyperliquid."""
    if not lm or not lm.get('levels'):
        return ''
    righe = []
    for lato, col, vicino, grande in (('long', 2, 'nearLong', 'bigLong'), ('short', 3, 'nearShort', 'bigShort')):
        superata = (lambda z: z[0] >= prezzo) if lato == 'long' else (lambda z: z[1] <= prezzo)
        v, g = (z if z and not superata(z) else None for z in (lm.get(vicino), lm.get(grande)))
        parti = []
        if v:
            parti.append('più vicino: ' + _zona(lato, v, col, prezzo))
        if g and g != v:
            parti.append('più grande: ' + _zona(lato, g, col, prezzo))
        if parti:
            righe.append(('⬇️ ' if lato == 'long' else '⬆️ ') + ' · '.join(parti))
    if not righe:
        return ''
    ora = datetime.fromisoformat(lm['at'].replace('Z', '+00:00')).astimezone(ROMA)
    cop = f", circa il {100*lm['coverage']:.0f}% delle posizioni aperte lì" if lm.get('coverage') else ''
    return '\n'.join([f"🧲 <b>Zone di liquidazione</b> (solo Hyperliquid, lettura delle {ora:%H:%M}{cop})", *righe])
