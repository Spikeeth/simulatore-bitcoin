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
    ora = p/m['un_ora']-1
    turno = p/m['riferimento']-1
    if abs(ora) < .001:
        frase = "Nell’ultima ora la variazione netta è stata minima"
    elif turno < 0 < ora:
        frase = "Nell’ultima ora Bitcoin ha recuperato parte del calo"
    elif turno > 0 > ora:
        frase = "Nell’ultima ora Bitcoin ha perso parte del guadagno"
    else:
        frase = "Nell’ultima ora Bitcoin è " + ("salito" if ora > 0 else "sceso")
    if m['novita']:
        frase = '\n'.join(m['novita']).rstrip('.')
    return (f"\n🔎 <b>Cosa tenere d’occhio</b>\n"
            f"Dalle {m['dalle']} Bitcoin è passato da {usd(m['riferimento'])} a {usd(p)} "
            f"({variazione(p,m['riferimento'])}). In questo periodo ha toccato un minimo di {usd(m['minimo'])} "
            f"e un massimo di {usd(m['massimo'])}.\n"
            f"{frase}. I primi livelli da osservare sono {usd(m['minimo1'])} e {usd(m['massimo1'])}, "
            "il minimo e il massimo dell’ultima ora.")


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
    if not v.get('analisi'):
        return ''
    ora = datetime.fromisoformat(v['at'])
    titolo = '🌙 Bitcoin · Report serale' if sera else '☀️ Bitcoin · Report del mattino'
    righe = [f"<b>{titolo} del {ora.astimezone(ROMA):%d/%m · ore %H:%M} · Prezzo {usd(p)}</b>"]
    m = r.get('mercato_breve')
    prima = v.get('precedente')
    andamento = []
    if m:
        andamento.append(f"{variazione(p,m['ieri'])} nelle ultime 24 ore · {variazione(p,m['un_ora'])} nell’ultima ora.")
    if prima:
        data = datetime.fromisoformat(prima['at'])
        fascia = prima.get('fascia')
        if fascia and data < ora < data + timedelta(hours=24):
            dove = 'sotto la fascia' if p < fascia[1] else 'sopra la fascia' if p > fascia[3] else 'nella fascia'
            andamento.append(f"Bitcoin è {dove} del report delle {data.astimezone(ROMA):%H:%M} "
                             f"({usd(fascia[1])}–{usd(fascia[3])}). La verifica a 24 ore è ancora aperta.")
    if andamento:
        righe.extend(['\n📊 <b>Andamento di Bitcoin</b>', *andamento])
    c = v.get('ultime', {}).get('1')
    if c and c.get('fascia'):
        data = datetime.fromisoformat(c['at']).astimezone(ROMA)
        b = c['fascia']
        dove = 'nella' if c['in50'] else 'fuori dalla'
        righe.append(f"\n🎯 <b>Verifica del report del {data:%d/%m alle %H:%M}</b>")
        righe.append(f"Dopo 24 ore Bitcoin era a {usd(c['actual'])}, {dove} fascia in cui lo davamo con 1 probabilità su 2 ({usd(b[1])}–{usd(b[3])}).")
        if c['minimo'] < b[1] or c['massimo'] > b[3]:
            righe.append(f"Durante le 24 ore ha oscillato tra {usd(c['minimo'])} e {usd(c['massimo'])}.")
    scadenza = (ora+timedelta(days=1)).astimezone(ROMA)
    b = v['band'][1]
    righe.append(f"\n🔮 <b>Previsione a 24 ore</b>\nPrezzo stimato per il {scadenza:%d/%m alle %H:%M}")
    quote = v.get('quote')
    if quote and len(quote)==3 and sum(quote)==100:
        su, laterale, giu = quote
        basso, alto = usd(p*.99), usd(p*1.01)
        righe.extend([
            f"🟢 <b>Rialzo · {su}%</b> — oltre {alto}",
            f"🟡 <b>Laterale · {laterale}%</b> — tra {basso} e {alto}",
            f"🔴 <b>Ribasso · {giu}%</b> — sotto {basso}",
        ])
        if abs(su-giu) <= 5:
            righe.append("Le probabilità di rialzo e ribasso sono vicine. Non emerge una direzione chiara.")
        righe.append("<i>Stime del modello, ancora in verifica. Laterale significa entro ±1% dal prezzo di partenza.</i>")
    righe.append(f"\n🎯 <b>Fascia centrale</b>\nIl modello stima 1 probabilità su 2 di chiudere le 24 ore tra {usd(b[1])} e {usd(b[3])}. Durante la giornata il prezzo può uscire dalla fascia e rientrare.")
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
    if m:
        righe.append(sintesi(m, p))
    if medie:
        righe.append(medie)
    prossimo = "domani alle 07:00" if sera else "oggi alle 21:00"
    righe.extend([f"\n🕒 <b>Prossimo report programmato</b> · {prossimo} (ora italiana)", '', LINK, '<i>Non sono consigli finanziari.</i>'])
    return '\n'.join(righe)
