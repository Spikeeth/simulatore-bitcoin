"""Report brevi. Gli scenari riguardano il prezzo alla fine delle 24 ore."""
from datetime import datetime, timedelta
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
    p = v.get('prezzo_base', r['price'])
    titolo = '🌙 Bitcoin · Sera' if sera else '☀️ Bitcoin · Mattino'
    righe = [f'<b>{titolo} · {usd(p)}</b>']
    if not v.get('analisi'):
        return righe[0] + '\nAnalisi 2.0 in attesa di dati aggiornati.\n\n' + LINK
    ora = datetime.fromisoformat(v['at'])
    prima = v.get('precedente')
    if prima:
        data = datetime.fromisoformat(prima['at']).astimezone(ROMA)
        cambio = f"{100*(p/prima['p0']-1):+.1f}".replace('.', ',')
        righe.append(f"Dal {data:%d/%m alle %H:%M} la variazione è stata del {cambio}%.")
    c = v.get('ultime', {}).get('1')
    if c and c.get('fascia'):
        data = datetime.fromisoformat(c['at']).astimezone(ROMA)
        b = c['fascia']
        dove = 'nella' if c['in50'] else 'fuori dalla'
        righe.append(f"\n🎯 <b>Verifica del report del {data:%d/%m alle %H:%M}</b>")
        righe.append(f"Dopo 24 ore Bitcoin era a {usd(c['actual'])}, {dove} fascia stimata di {usd(b[1])}–{usd(b[3])}.")
        if c['minimo'] < b[1] or c['massimo'] > b[3]:
            righe.append(f"Durante le 24 ore ha oscillato tra {usd(c['minimo'])} e {usd(c['massimo'])}.")
    fase = v['analisi']['fase']
    if fase:
        righe.append(f"\n📊 Tendenza settimanale {fase['fase']} secondo le medie a 50 e 200 settimane.")
    scadenza = (ora+timedelta(days=1)).astimezone(ROMA)
    b = v['band'][1]
    righe.append(f"\n<b>Tra 24 ore · {scadenza:%d/%m alle %H:%M}</b>")
    righe.append(f"La fascia centrale stimata va da {usd(b[1])} a {usd(b[3])}.")
    rapporto = v['analisi']['misure']['vol7_30']
    if rapporto and rapporto >= 1.25:
        righe.append("⚠️ Negli ultimi 7 giorni le oscillazioni sono state più forti del solito.")
    for evento in r.get('extra', []):
        quando = datetime.fromisoformat(evento['at'].replace('Z','+00:00'))
        if quando.tzinfo and ora < quando <= ora+timedelta(days=1):
            from html import escape
            righe.append(f"📅 Evento da seguire — {escape(evento['why'])}.")
            break
    if ora.astimezone(ROMA).weekday() == 6 and not sera:
        settimana = v['band'][7]
        mese = v['analisi']['fasce']['30']
        righe.append(f"\nFascia a 7 giorni · {usd(settimana[1])}–{usd(settimana[3])}")
        righe.append(f"Stima sperimentale a 30 giorni · {usd(mese[1])}–{usd(mese[3])}")
    if sera and ora.astimezone(ROMA).weekday() == 6 and v.get('settimana'):
        casi = v['settimana']
        righe.append(f"\nUltimi 7 giorni · Prezzo finale nella fascia centrale in {sum(x['in50'] for x in casi)} verifiche su {len(casi)}.")
    righe.extend(['\n<i>Fascia stimata per il prezzo finale. Durante la giornata sono possibili oscillazioni più ampie.</i>', LINK])
    return '\n'.join(righe)
