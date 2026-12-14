"""Report brevi. Gli scenari riguardano il prezzo alla fine delle 24 ore."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ROMA = ZoneInfo('Europe/Rome')
NOMI = ('rialzo', 'laterale', 'ribasso')
LINK = ('📈 <a href="https://spikeeth.github.io/simulatore-bitcoin/grafico.html">Grafico a 4 ore con le medie (si può zoomare)</a>\n'
        '<a href="https://spikeeth.github.io/simulatore-bitcoin/">Grafici e analisi completa</a>')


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


def tendenza(fase):
    """Frase per il canale: quante medie settimanali stanno sopra il prezzo. La catena completa resta sul sito."""
    n = fase.get('sotto')
    if n is None:
        n = sum(fase['chiusura'] < m for m in fase['medie'].values())
    tot = len(fase['medie'])
    spiega = ' (Una media mobile è il prezzo medio delle ultime settimane: stare sotto vuol dire che oggi Bitcoin vale meno di quanto valeva in media in quel periodo.)'
    if n == tot:
        return f"📊 Bitcoin è sotto tutte e {tot} le medie settimanali (5, 10, 20, 60 e 223 settimane): la tendenza di fondo è al ribasso." + spiega
    if n == 0:
        return f"📊 Bitcoin è sopra tutte e {tot} le medie settimanali (5, 10, 20, 60 e 223 settimane): la tendenza di fondo è al rialzo." + spiega
    return f"📊 Bitcoin è sotto {n} medie settimanali su {tot}: la tendenza di fondo non è chiara." + spiega


def report_mattino(r, get=None, gate=None, oi_hist=None, eventi_ieri=(), salva=True, sera=False, medie=''):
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
        righe.append(f"Dopo 24 ore Bitcoin era a {usd(c['actual'])}, {dove} fascia in cui lo davamo con 1 probabilità su 2 ({usd(b[1])}–{usd(b[3])}).")
        if c['minimo'] < b[1] or c['massimo'] > b[3]:
            righe.append(f"Durante le 24 ore ha oscillato tra {usd(c['minimo'])} e {usd(c['massimo'])}.")
    # Richiesta di Eric: la posizione rispetto alle medie settimanali non si ripete a ogni report.
    # Si scrivono solo incroci, tocchi ripetuti e avvicinamenti sulle medie giornaliere e da 4 ore (medie.py).
    scadenza = (ora+timedelta(days=1)).astimezone(ROMA)
    b = v['band'][1]
    righe.append(f"\n<b>Tra 24 ore · {scadenza:%d/%m alle %H:%M}</b>")
    righe.append(f"1 probabilità su 2 che Bitcoin sia tra {usd(b[1])} e {usd(b[3])}. Nell’altra metà dei casi sarà sopra o sotto questa fascia.")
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
        righe.append(f"\nFra 7 giorni · 1 probabilità su 2 tra {usd(settimana[1])} e {usd(settimana[3])}.")
        righe.append(f"Fra 30 giorni · tra {usd(mese[1])} e {usd(mese[3])}. È un esperimento: questa stima non l’abbiamo ancora verificata, non usatela per decidere.")
    if sera and ora.astimezone(ROMA).weekday() == 6 and v.get('settimana'):
        casi = v['settimana']
        righe.append(f"\nUltimi 7 giorni · Il prezzo è finito dentro la fascia «1 probabilità su 2» in {sum(x['in50'] for x in casi)} verifiche su {len(casi)}. Se le stime sono giuste, deve succedere circa la metà delle volte.")
    if medie:
        righe.append(medie)
    righe.extend(['\n<i>La fascia riguarda il prezzo alla scadenza. Durante la giornata il prezzo può uscirne e rientrare: succede quasi tutti i giorni.</i>', LINK])
    return '\n'.join(righe)
