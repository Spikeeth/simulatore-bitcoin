"""Report brevi. Gli scenari riguardano il prezzo alla fine delle 24 ore."""
from datetime import datetime
from zoneinfo import ZoneInfo

ROMA = ZoneInfo('Europe/Rome')
NOMI = ('rialzo', 'laterale', 'ribasso')
LINK = '<a href="https://spikeeth.github.io/simulatore-bitcoin/">Grafici e analisi completa</a>'


def usd(x):
    return f'{x:,.0f}'.replace(',', '.') + ' $'


def percentuali(prezzi, base):
    su = sum(x > base * 1.01 for x in prezzi)
    giu = sum(x < base * .99 for x in prezzi)
    n = len(prezzi)
    quote = [100 * x / n for x in (su, n-su-giu, giu)]
    intere = [int(x) for x in quote]
    ordine = sorted(range(3), key=lambda i: quote[i]-intere[i], reverse=True)
    for i in ordine[:100-sum(intere)]:
        intere[i] += 1
    return intere


def favorito(q):
    if q and q.count(max(q)) == 1:
        return NOMI[q.index(max(q))]


def report_mattino(r, get=None, gate=None, oi_hist=None, eventi_ieri=(), salva=True, sera=False):
    v = r.get('verifica') or {}
    p = r['price']
    titolo = '🌙 Bitcoin · Sera' if sera else '☀️ Bitcoin · Mattino'
    righe = [f'<b>{titolo} · {usd(p)}</b>']
    q = v.get('quote')
    if not q:
        return righe[0] + '\nScenari temporaneamente indisponibili.\n\n' + LINK
    ora = datetime.fromisoformat(v['at']).astimezone(ROMA)
    prima = v.get('precedente')
    if prima:
        data = datetime.fromisoformat(prima['at']).astimezone(ROMA)
        cambio = f"{100*(p/prima['p0']-1):+.1f}".replace('.', ',')
        righe.append(f"Dal report del {data:%d/%m alle %H:%M} Bitcoin ha segnato {cambio}%.")
    c = v.get('ultime', {}).get('1')
    if c:
        data = datetime.fromisoformat(c['at']).astimezone(ROMA)
        atteso = c.get('favorito', c.get('prevista'))
        previsione = f"Previsione — {atteso}." if atteso else 'Scenari alla pari.'
        righe.append(f"\n🎯 <b>Verifica a 24 ore del {data:%d/%m alle %H:%M}</b>")
        righe.append(f"{previsione} Risultato — {c['reale']}, a {usd(c['actual'])}.")
    else:
        righe.append('In attesa della prima verifica completa a 24 ore.')
    righe.extend(['\n<b>Tra 24 ore</b>',
                  f'🟢 {q[0]}% · Rialzo oltre {usd(p*1.01)}',
                  f'🟡 {q[1]}% · Prezzo tra {usd(p*.99)} e {usd(p*1.01)}',
                  f'🔴 {q[2]}% · Ribasso sotto {usd(p*.99)}'])
    ordine = sorted(q, reverse=True)
    if ordine[0]-ordine[1] < 5:
        sintesi = 'I due scenari più frequenti sono vicini. La direzione resta incerta.'
    elif favorito(q) == 'laterale':
        sintesi = "Lo scenario favorito è la stabilità." + (" Rialzo e ribasso sono quasi alla pari." if abs(q[0]-q[2]) < 5 else "")
    else:
        sintesi = f'Lo scenario più frequente è il {favorito(q)}.'
    righe.append('\n' + sintesi)
    if prima and prima.get('quote'):
        vecchie = prima['quote']
        i = max(range(3), key=lambda j: abs(q[j]-vecchie[j]))
        if abs(q[i]-vecchie[i]) >= 2:
            righe.append(f"Rispetto al report precedente, lo scenario {NOMI[i]} passa dal {vecchie[i]}% al {q[i]}% su una nuova finestra di 24 ore.")
    if sera and ora.weekday() == 6 and v.get('settimana'):
        casi = v['settimana']
        validi = [x for x in casi if x['favorito']]
        corretti = sum(x['favorito'] == x['reale'] for x in validi)
        righe.append(f"\n📊 Ultimi 7 giorni · Scenario favorito corretto in {corretti} casi su {len(validi)}." if validi else '\n📊 Ultimi 7 giorni · Solo scenari a pari merito.')
        righe.append(f"Prezzo nella fascia centrale in {sum(x['in50'] for x in casi)} casi su {len(casi)}.")
    righe.extend(['\n<i>Stime su 4.000 simulazioni, ancora da validare.</i>', LINK])
    return '\n'.join(righe)
