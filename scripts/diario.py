"""Report brevi. Gli scenari riguardano il prezzo alla fine delle 24 ore."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ROMA = ZoneInfo('Europe/Rome')
NOMI = ('rialzo', 'laterale', 'ribasso')
LINK = '📈 <a href="https://spikeeth.github.io/simulatore-bitcoin/">Grafici e analisi completa</a>'


def mercato(get, v, sera):
    """Usa lo stesso minuto Binance della previsione, inclusi i cambi d'ora italiani."""
    import arbitro
    from math import isfinite
    from datetime import UTC
    ora = datetime.fromisoformat(v['at']).astimezone(UTC)
    k = arbitro.candele(get, ora, 1441)
    prezzi = [float(x[4]) for x in k]
    alti = [float(x[2]) for x in k]
    bassi = [float(x[3]) for x in k]
    if prezzi[-1] != v['prezzo_base'] or any(
        not (0 < l <= c <= h and isfinite(h)) for l,c,h in zip(bassi,prezzi,alti)
    ):
        raise ValueError('Prezzi incoerenti con la previsione')
    locale = ora.astimezone(ROMA)
    riferimento = locale.replace(hour=7 if sera else 21, minute=0, second=0, microsecond=0)
    if riferimento >= locale:
        riferimento -= timedelta(days=1)
    minuti = int((ora-riferimento.astimezone(UTC)).total_seconds()/60)
    if not 1 <= minuti <= 1440:
        raise ValueError('Intervallo del turno non valido')
    novita = []
    if minuti > 60:
        prima = slice(-minuti, -60)
        for nome, livello, superato, fuori in (
            ('minimo', min(bassi[prima]), min(bassi[-60:]) < min(bassi[prima]), prezzi[-1] < min(bassi[prima])),
            ('massimo', max(alti[prima]), max(alti[-60:]) > max(alti[prima]), prezzi[-1] > max(alti[prima])),
        ):
            if superato:
                lato = 'sotto' if nome == 'minimo' else 'sopra'
                stato = f"resta {lato} quel livello" if fuori else f"è tornato {'a quel livello o più in alto' if lato == 'sotto' else 'a quel livello o più in basso'}"
                novita.append(f"⚡ Nell’ultima ora BTC è passato {lato} il precedente {nome} di {usd(livello)} e ora {stato}.")
    return dict(novita=novita, ieri=prezzi[0], un_ora=prezzi[-61], riferimento=prezzi[-1-minuti],
                dalle=riferimento.strftime('%H:%M'), minimo=min(bassi[-minuti:]),
                massimo=max(alti[-minuti:]), minimo1=min(bassi[-60:]), massimo1=max(alti[-60:]))


def variazione(p, base):
    delta = round(100*(p/base-1), 2)
    return (f"{delta:+.2f}%" if delta else "0,00%").replace('.', ',').replace('-', '−')


def sintesi(m, p):
    """Solo se è successo qualcosa di nuovo e controllabile nell'ultima ora."""
    if not m['novita']:
        return ''
    return '\n'.join(['🔎 <b>Da tenere d’occhio</b>', *[n.rstrip('.') + '.' for n in m['novita']]])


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


def report_mattino(r, get=None, gate=None, oi_hist=None, eventi_ieri=(), salva=True, sera=False, medie='', trade=''):
    """Report breve: prima cosa è successo e cosa aspettarsi, poi i dettagli. Un numero, la sua fonte e la sua ora."""
    import etf, liquidazioni
    v = r.get('verifica') or {}
    p = v.get('prezzo_base', r['price'])
    if not v.get('analisi'):
        return ''
    ora = datetime.fromisoformat(v['at'])
    titolo = '🌙 Bitcoin · Report serale' if sera else '☀️ Bitcoin · Report del mattino'
    righe = [f"<b>{titolo} del {ora.astimezone(ROMA):%d/%m · ore %H:%M}</b>"]
    m = r.get('mercato_breve')
    prima = v.get('precedente')
    rispetto = 'dal report precedente' if sera else 'da ieri sera'
    cambio = ''
    if m and m.get('riferimento'):
        cambio = f"{variazione(p, m['riferimento'])} {'dalle ' + m.get('dalle', '07:00') if sera else rispetto}"
    elif prima and prima.get('p0') and ora-datetime.fromisoformat(prima['at']) < timedelta(hours=18):
        cambio = f"{variazione(p, prima['p0'])} {rispetto}"
    righe.append(f"Prezzo attuale <b>{usd(p)}</b>" + (f" · {cambio}" if cambio else ''))

    scadenza = (ora+timedelta(days=1)).astimezone(ROMA)
    x, banda = v.get('scossone'), v.get('band')
    if x and banda:
        fascia = banda[1]
        righe.append(f"\n⚡ <b>Rischio di movimento forte</b> (oltre 3%, in su o in giù) fino al {scadenza:%d/%m alle %H:%M}")
        righe.append(f"Oggi: <b>{x['livello']}</b>, {x['percentuale']}% (di solito {x['solito']}%)")
        righe.append(f"1 volta su 2 il prezzo fra 24 ore sarà fra {usd(fascia[1])} e {usd(fascia[3])}.")
        righe.append("<i>La percentuale è una frequenza storica: quante volte è successo in giorni simili, fra una chiusura giornaliera e la successiva. La direzione non è prevedibile.</i>")

    c = v.get('ultime', {}).get('1')
    if c and c.get('fascia'):
        data = datetime.fromisoformat(c['at']).astimezone(ROMA)
        f = c['fascia']
        dove = 'dentro la' if c['in50'] else 'fuori dalla'
        frase = f"\n🎯 Report del {data:%d/%m alle %H:%M}, dopo 24 ore: {usd(c['actual'])}, {dove} fascia fra {usd(f[1])} e {usd(f[3])}."
        righe.append(frase)

    for blocco in (liquidazioni.zone(r.get('liqmap'), p), liquidazioni.fatte(r.get('liquidati'), r.get('gate'))):
        if blocco:
            righe.append('\n' + blocco)
    if r.get('etf'):
        righe.append('\n' + etf.frase(r['etf']))

    rapporto = v['analisi']['misure']['vol7_30']
    if rapporto and rapporto >= 1.25:
        righe.append("\n⚠️ Negli ultimi 7 giorni le oscillazioni sono state più forti del solito.")
    for evento in r.get('extra', []):
        quando = datetime.fromisoformat(evento['at'].replace('Z','+00:00'))
        if quando.tzinfo and ora < quando <= ora+timedelta(days=1):
            from html import escape
            righe.append(f"📅 Da seguire: {escape(evento['why'])}.")
            break
    if ora.astimezone(ROMA).weekday() == 6 and not sera:
        settimana, mese = v['band'][7], v['analisi']['fasce']['30']
        righe.append(f"\nFra 7 giorni · 1 probabilità su 2 tra {usd(settimana[1])} e {usd(settimana[3])}.")
        righe.append(f"Fra 30 giorni · tra {usd(mese[1])} e {usd(mese[3])}. È un esperimento non ancora verificato.")
    if sera and ora.astimezone(ROMA).weekday() == 6 and v.get('settimana'):
        casi = v['settimana']
        righe.append(f"\nUltimi 7 giorni · dentro la fascia in {sum(x['in50'] for x in casi)} verifiche su {len(casi)} (dovrebbero essere circa la metà).")
    if m and sintesi(m, p):
        righe.append('\n' + sintesi(m, p))
    if medie:
        righe.append(medie)
    if trade:
        righe.append('\n' + trade)
    prossimo = "domani alle 07:00" if sera else "oggi alle 21:00"
    righe.extend([f"\n🕒 Prossimo report: {prossimo}", LINK, '<i>Non sono consigli finanziari.</i>'])
    return '\n'.join(righe)
