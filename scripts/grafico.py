"""Immagine del grafico Bitcoin a 4 ore con le EMA 5, 10, 20, 60 e 223, allegata al report del mattino e della sera.

Solo candele vere: le stesse candele chiuse da 4 ore di Binance (BTCUSDT) che medie.py usa per gli eventi.
Nessun dato stimato o ricostruito. Serve Pillow (sul Redmi: pkg install python-pillow). Se manca, il report esce
senza immagine e il problema finisce in problemi.esito.
"""
from medie import ema, PERIODI

LARGO, ALTO = 1280, 720
VISIBILI = 72                        # 72 candele da 4 ore = 12 giorni, come la vista che usa Eric su TradingView
# Stessi colori dell'indicatore Scalping The Bull su TradingView: 5 rossa sottile, 10 gialla, 20 arancione, 60 azzurra, 223 viola
COLORI = {5: (242, 54, 69), 10: (255, 235, 59), 20: (255, 152, 0), 60: (0, 188, 212), 223: (156, 39, 176)}
SPESSORI = {5: 1, 10: 2, 20: 2, 60: 3, 223: 3}
SU, GIU = (38, 166, 154), (239, 83, 80)
SFONDO, GRIGLIA, TESTO, TENUE = (19, 23, 34), (42, 46, 57), (230, 232, 238), (140, 145, 160)


def _font(dim, grassetto=False):
    from PIL import ImageFont
    for nome in (('DejaVuSans-Bold.ttf' if grassetto else 'DejaVuSans.ttf'),
                 '/system/fonts/Roboto-Regular.ttf', '/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf'):
        try:
            return ImageFont.truetype(nome, dim)
        except OSError:
            pass
    return ImageFont.load_default(size=dim)


def disegna(candele, prezzo, quando, usd, file, fonte='Binance BTCUSDT'):
    """candele: (apertura ms, massimo, minimo, chiusura, apertura prezzo) chiuse, in ordine. Scrive un PNG in 'file'."""
    from PIL import Image, ImageDraw
    chiusure = [c[3] for c in candele]
    linee = {n: ema(chiusure, n)[-VISIBILI:] for n in PERIODI}
    vis = candele[-VISIBILI:]
    lo = min(c[2] for c in vis)
    hi = max(c[1] for c in vis)
    # Le medie dentro una fascia ragionevole allargano la scala; quelle lontane restano fuori e si dice in legenda.
    for n, s in linee.items():
        if s[-1] is not None and lo*.85 <= s[-1] <= hi*1.15:
            lo, hi = min(lo, min(x for x in s if x)), max(hi, max(x for x in s if x))
    marg = (hi - lo)*.06
    lo, hi = lo - marg, hi + marg

    img = Image.new('RGB', (LARGO, ALTO), SFONDO)
    d = ImageDraw.Draw(img)
    x0, x1, y0, y1 = 30, LARGO - 130, 90, ALTO - 60
    y = lambda p: y1 - (p - lo)/(hi - lo)*(y1 - y0)
    passo = (x1 - x0)/len(vis)

    for k in range(6):
        p = lo + (hi - lo)*k/5
        d.line([(x0, y(p)), (x1, y(p))], fill=GRIGLIA)
        d.text((x1 + 10, y(p) - 9), usd(round(p)), font=_font(16), fill=TENUE)

    for i, (t, h, l, c, o) in enumerate(vis):
        xc = x0 + (i + .5)*passo
        col = SU if c >= o else GIU
        d.line([(xc, y(h)), (xc, y(l))], fill=col, width=1)
        a, b = sorted((y(o), y(c)))
        d.rectangle([xc - passo*.35, a, xc + passo*.35, max(b, a + 1)], fill=col)

    for n, s in linee.items():
        punti = [(x0 + (i + .5)*passo, y(v)) for i, v in enumerate(s) if v is not None and lo <= v <= hi]
        if len(punti) > 1:
            d.line(punti, fill=COLORI[n], width=SPESSORI[n])

    d.text((x0, 22), f'Bitcoin · TF4H · {usd(prezzo)}', font=_font(34, True), fill=TESTO)
    xl = x0
    for n, s in linee.items():
        dentro = s[-1] is not None and lo <= s[-1] <= hi
        etichetta = f'EMA {n} {usd(round(s[-1]))}' + ('' if dentro else ' (fuori grafico)')
        d.rectangle([xl, 70, xl + 14, 80], fill=COLORI[n])
        d.text((xl + 20, 64), etichetta, font=_font(16), fill=TESTO)
        xl += 20 + d.textlength(etichetta, font=_font(16)) + 22
    d.text((x0, ALTO - 40), f'Candele da 4 ore {fonte}, ultime {len(vis)} chiuse · aggiornato {quando}',
           font=_font(16), fill=TENUE)
    img.save(file, 'PNG')
    return file
