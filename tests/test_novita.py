"""Modifiche del 23/12/2026. Eseguire con python3 tests/test_novita.py, senza rete né Telegram."""
import json, sys, tempfile
from datetime import datetime, UTC, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import trade_test as t, liquidazioni, liqmap, etf, verifica, genera_report as g, problemi

INVIO = datetime(2026, 12, 24, 6, 0, 20, tzinfo=UTC)
MINUTO = int(INVIO.timestamp())//60+1


def report(direzione='rialzo', ieri=99000):
    return dict(verifica=dict(at='2026-12-24T06:00:00+00:00', direzione=direzione, prezzo_base=100000,
                              band={1: [95000, 98000, 100000, 102000, 105000]}, sig=.02), mercato_breve=dict(ieri=ieri), extra=[])


def serie(candela, minuti_funding=()):
    """candela(i) -> (apertura, massimo, minimo, chiusura), i = minuti dall'entrata"""
    def get(url):
        q = parse_qs(urlparse(url).query)
        a = int(q['startTime'][0])
        if 'fundingRate' in url:
            fine = int(q['endTime'][0])
            return [{'fundingRate': '0.0001', 'markPrice': '100000', 'fundingTime': (MINUTO+m)*60000}
                    for m in minuti_funding if a <= (MINUTO+m)*60000 <= fine]
        n = int(q['limit'][0])
        return [[a+i*60000, *candela((a+i*60000)//60000-MINUTO)] for i in range(n)]
    return get


PIATTA = (100000, 100100, 99900, 100000)


def posizione(d, direzione='rialzo'):
    t.FILE = d+'/trade.json'
    r = report(direzione)
    testo = t.prepara(r, 'mattina')
    t.conferma(r['verifica']['at'], INVIO.isoformat(), 7)
    t.conferma(r['verifica']['at'], INVIO.isoformat(), 7)  # ripetuta: nessun doppione
    assert len(t.carica()['trades']) == 1
    return testo


def sera():
    return dict(report('ribasso'), verifica=dict(report('ribasso')['verifica'], at='2026-12-24T20:00:00+00:00'))


def test_trade():
    assert t.decidi(report('rialzo'), 'x')[0] == 'long'
    assert t.decidi(report('ribasso'), 'x')[0] == 'short'
    assert t.decidi(report('laterale', 99000), 'x')[0] == 'long'
    assert t.decidi(report(None, 101000), 'x')[0] == 'short'
    assert t.decidi(report(None, 100000), 'x')[0] in ('long', 'short')
    assert 'In senso contrario: gli ETF' in t.decidi(dict(report(), etf=dict(netto=-5e7)), 'x')[1]
    assert t.distanze(report()) == (.02, .03)
    with tempfile.TemporaryDirectory() as d:
        testo = posizione(d)
        assert '−2,0% dal prezzo (−10,0% con leva 5)' in testo and '+3,0% dal prezzo (+15,0% con leva 5)' in testo
        assert '🟢 LONG · 200 $ a leva 5' in testo and '98.000 $' in testo and '103.000 $' in testo and t.AVVISO in testo
        # resta aperta per giorni, senza scadenza, e il turno dopo non ne apre un'altra
        t.aggiorna(serie(lambda i: PIATTA, (100, 3000)), INVIO+timedelta(days=3))
        x = t.carica()['trades'][0]
        assert 'esito' not in x and x['lati']['long']['funding'] == .2
        aggiornata = t.prepara(sera(), 'sera')
        assert '🟢 LONG' in aggiornata and 'Adesso 100.000 $' in aggiornata and '2 giorni' in aggiornata
        t.conferma('2026-12-24T20:00:00+00:00', INVIO.isoformat(), 8)
        assert len(t.carica()['trades']) == 1
        # stop e take profit nella stessa candela: conta lo stop; il funding si somma una volta sola
        dopo = 3*1440+60
        t.aggiorna(serie(lambda i: (100000, 104000, 97000, 100000) if i == dopo else PIATTA, (100, 3000, dopo+500)), INVIO+timedelta(days=4))
        x = t.carica()['trades'][0]
        assert x['esito']['motivo'] == 'stop' and x['esito']['ambiguo'] and x['esito']['funding'] == .2
        assert x['esito']['netto'] == -21.19 and '+0,1% a favore' in x['esito']['perche'] and 'confronti' in x
        # chiusa: al turno successivo se ne apre una nuova e la vecchia viene raccontata una volta sola
        nuova = t.prepara(sera(), 'sera')
        assert 'Chiuse dall’ultimo report' in nuova and '🔴 SHORT' in nuova and 'Storico: 1 chiuse' in nuova
        t.conferma('2026-12-24T20:00:00+00:00', (INVIO+timedelta(days=4)).isoformat())
        assert len(t.carica()['trades']) == 2
        assert 'Chiuse dall’ultimo report' not in t.prepara(sera(), 'mattina')
    with tempfile.TemporaryDirectory() as d:  # senza conferma di Telegram non entra nello storico
        t.FILE = d+'/trade.json'
        t.prepara(report(), 'mattina')
        t.conferma('altro', INVIO.isoformat())
        assert t.carica()['trades'] == []
    with tempfile.TemporaryDirectory() as d:  # prezzi mancanti: rinvio, niente numeri inventati
        posizione(d)
        t.aggiorna(lambda url: [], INVIO+timedelta(hours=3))
        x = t.carica()['trades'][0]
        assert 'esito' not in x and 'visto' not in x


def test_prova_ufficiale():
    import genera_report as g
    alle = lambda h, m, g=24: datetime(2026, 12, g, h, m, tzinfo=UTC)-timedelta(hours=1)  # ora italiana
    assert g.prova_ufficiale(alle(13, 55), {}) and g.prova_ufficiale(alle(14, 30), {})
    assert not g.prova_ufficiale(alle(13, 40), {}) and not g.prova_ufficiale(alle(16, 0), {})
    assert not g.prova_ufficiale(alle(14, 0, 25), {})
    assert not g.prova_ufficiale(alle(14, 5), {'test': '2026-12-24'})


def test_rischio():
    import rischio
    from datetime import date
    giorni, p = [], 100.0
    for i in range(800):
        calmo = (i//40) % 2 == 0
        salto = (.05 if i % 5 == 0 else .001) if not calmo else .001
        p *= 1 + (salto if i % 2 else -salto)
        giorni.append([(date(2024, 1, 1)+timedelta(days=i)).isoformat(), p])
    oggi = (date(2024, 1, 1)+timedelta(days=800)).isoformat()
    x = rischio.calcola(giorni, oggi)
    assert x['livello'] in ('basso', 'normale', 'alto') and 0 <= x['percentuale'] <= 100 and x['casi'] >= 50
    assert rischio.calcola(giorni + [[oggi, p*3]], oggi) == x  # la giornata in corso non conta
    assert rischio.calcola(giorni[:100], oggi) is None
    assert rischio.calcola(giorni, '2027-01-01') is None  # storico vecchio: niente cifre


def test_correzioni():
    assert t.durata(1) == '1 minuto' and t.durata(60) == '1 ora' and t.durata(3000) == '2 giorni'
    with tempfile.TemporaryDirectory() as d:
        t.FILE = d+'/trade.json'
        r = report('laterale')
        r.pop('mercato_breve', None)
        assert t.prepara(r, 'mattina') == ''  # dati mancanti: non si tira a sorte
        posizione(d, 'ribasso')
        t.aggiorna(serie(lambda i: (100000, 100100, 98000, 98000)), INVIO+timedelta(hours=2))
        x = t.carica()['trades'][0]
        ora = datetime.fromtimestamp(x['visto']/1000, UTC)
        assert 'Bitcoin −2,0%' in t.testo(x, t.carica(), [], ora)
        assert 'non aggiornato' in t.testo(x, t.carica(), [], ora+timedelta(days=1))
    m = dict(levels=[1], at='2026-12-23T12:00:00Z', coverage=.27, nearLong=[99500, 100500, 80, 0], bigLong=[94000, 95000, 2000, 0])
    assert '2.000 BTC' in liquidazioni.zone(m, 99400)


def test_coinalyze():
    import coinalyze
    sedi = [{'code': 'A', 'name': 'Binance'}, {'code': 'Y', 'name': 'Gate.io'}, {'code': 'Z', 'name': 'Ignota'}]
    mercati = [dict(symbol=s, exchange=e, base_asset='BTC', quote_asset='USDT', is_perpetual=True)
               for s, e in (('b', 'A'), ('g', 'Y'), ('z', 'Z'))]
    def chiedi(barre):
        return lambda p: mercati if p == '/future-markets' else sedi if p == '/exchanges' else \
            [{'symbol': s, 'history': [{'t': 3600*23, 'l': l, 's': sh}, {'t': 3600*24, 'l': 999, 's': 999}]} for s, l, sh in barre]
    x = coinalyze.leggi(dict(long_liq=10, short_liq=100), ora=3600*24+5, chiedi=chiedi([('b', 1000, 2000), ('g', 11, 99)]))
    assert (x['long_liq'], x['short_liq'], x['sedi']) == (1011, 2099, ['Binance', 'Gate.io'])  # barra in corso esclusa
    for barre in ([('g', 100, 10)], []):
        try:
            coinalyze.leggi(dict(long_liq=10, short_liq=100), ora=3600*24+5, chiedi=chiedi(barre), chiedi_okx=lambda u: {'data': [{'ctVal': '1', 'details': []}]})
        except ValueError:
            continue
        raise AssertionError('dati sbagliati accettati')
    assert 'Binance' in liquidazioni.fatte(x) and 'Solo Gate.io' in liquidazioni.fatte(None, dict(long_liq=1e6, short_liq=2e6))


def test_coinalyze_okx():
    """Gate.io assente su Coinalyze: decide OKX, e nel dubbio non si pubblica."""
    import coinalyze
    fine = 3600*48
    sedi = [{'code': 'A', 'name': 'Binance'}, {'code': 'Y', 'name': 'Gate.io'}, {'code': 'O', 'name': 'OKX'}]
    mercati = [dict(symbol=s, exchange=e, base_asset='BTC', quote_asset='USDT', is_perpetual=True)
               for s, e in (('b', 'A'), ('g', 'Y'), ('o', 'O'))]
    def prova(okx_l, okx_s, long_, short, ore=24, gate_history=None):
        barre = lambda l, s: [{'t': fine-3600*(i+1), 'l': l/24, 's': s/24} for i in range(24)]
        storia = [{'symbol': 'b', 'history': barre(2400, 240)}, {'symbol': 'o', 'history': barre(okx_l, okx_s)}]
        if gate_history is not None:
            storia.append({'symbol': 'g', 'history': gate_history})
        ordini = [{'ts': str((fine-3600*i-1800)*1000), 'posSide': p, 'sz': str(v), 'bkPx': '1'}
                  for i in range(ore) for p, v in (('long', long_), ('short', short))]
        def okx(u):
            if 'instruments' in u: return {'data': [{'ctVal': '1'}]}
            return {'data': [{'details': [] if '&after=' in u else ordini}]}
        return coinalyze.leggi(dict(long_liq=10, short_liq=1), ora=fine+5, chiedi_okx=okx,
                               chiedi=lambda p: mercati if p == '/future-markets' else sedi if p == '/exchanges' else storia)
    x = prova(800, 200, 30, 6)
    for history in ([], [{'t': fine, 'l': 10, 's': 1}], [{'t': fine-3600, 'l': 0, 's': 0}]):
        assert prova(800, 200, 30, 6, gate_history=history)['long_liq'] == 3200
        try:
            prova(200, 800, 30, 6, gate_history=history)
        except ValueError as errore:
            assert 'diversi da quelli di OKX' in str(errore)
        else:
            raise AssertionError('Gate.io vuoto ha escluso il controllo OKX')
    assert x['sedi'] == ['Binance', 'OKX'] and x['long_liq'] == 3200
    for caso in ((200, 800, 30, 6), (800, 200, 10, 10), (0, 0, 30, 6), (800, 200, 0, 0), (800, 200, 30, 6, 3)):
        try: prova(*caso)
        except ValueError: continue
        raise AssertionError(f'dati da bloccare accettati: {caso}')


def test_ricevuta():
    with tempfile.TemporaryDirectory() as d, patch.object(g, 'STATE', d+'/stato.json'), patch.object(g, 'RICEVUTA', d+'/ricevuta.json'), \
         patch.object(verifica, 'FILE', d+'/previsioni.json'), patch.object(t, 'FILE', d+'/trade.json'):
        r = report()
        verifica_at = r['verifica']['at']
        Path(verifica.FILE).write_text(json.dumps({'items': [{'at': verifica_at}], 'checks': []}))
        t.prepara(r, 'mattina')
        ricevuta = dict(turno='mattina', giorno='2026-12-24', at=verifica_at, eventi=[], chiavi=['a'], messaggio=9, inviato=INVIO.isoformat())
        g.scrivi(g.RICEVUTA, ricevuta)
        with patch.object(t, 'conferma', side_effect=OSError('disco')), patch.object(problemi, 'esito'):
            g.applica_ricevuta()
        assert Path(g.RICEVUTA).exists()  # registrazione fallita: la ricevuta resta
        g.applica_ricevuta()
        g.scrivi(g.RICEVUTA, ricevuta)  # arresto prima di cancellarla: si riapplica senza doppioni
        g.applica_ricevuta()
        st = json.loads(Path(g.STATE).read_text())
        assert st['mattina'] == '2026-12-24' and st['medie_scritte'] == ['a'] and not Path(g.RICEVUTA).exists()
        assert json.loads(Path(verifica.FILE).read_text())['items'][0]['pubblicata']
        assert len(t.carica()['trades']) == 1


def test_liquidazioni():
    livelli = [(38000, 500), (45500, 1246), (46500, 60), (46900, 10)]
    pos = [('long', p, q) for p, q in livelli]
    def get(url, body=None, **k):
        if body is None:
            return {'leaderboardRows': [{'ethAddress': str(i), 'accountValue': 1} for i in range(len(pos))]}
        _, prezzo, btc = pos[int(body['user'])]
        return {'assetPositions': [{'position': {'coin': 'BTC', 'szi': str(btc), 'liquidationPx': str(prezzo), 'leverage': {}}}]}
    m = liqmap.build(get, 47100, 50000)
    assert m['nearLong'][2] == 60 and m['bigLong'][2] == 1246  # la fascia da 10 BTC è sotto soglia, quella a -19% fuori dal 10%
    testo = liquidazioni.zone(m, 47100)
    assert 'Long liquidabili più vicini' in testo and 'il blocco più grande' in testo and 'solo Hyperliquid' in testo and '1.246 BTC' in testo
    due = liquidazioni.zone(dict(m, nearShort=[47300, 47700, 0, 500], bigShort=None), 47100)
    assert due.index('Short liquidabili') < due.index('Long liquidabili')  # prima il lato con più BTC
    assert liquidazioni.zone(None, 47100) == ''
    assert 'il prezzo è già dentro' in liquidazioni._zona([47000, 47200, 80, 0], 2, 47100)
    assert '0,2%' in liquidazioni._zona([46500, 47000, 80, 0], 2, 47100)


def test_etf():
    d = dict(updatedThrough='2026-12-21', latestSession=dict(date='2026-12-21', netFlowUsd=-216714055.46),
             recentSessions=[dict(date='2026-12-21', netFlowUsd=-216714055.46), dict(date='2026-12-18', netFlowUsd=12551830)])
    with patch.dict('os.environ', {}, clear=True):
        e = etf.leggi(lambda url: d)
    assert e['data'] == '2026-12-21' and e['n'] == 2 and '−217 milioni' in etf.frase(e) and 'usciti' in etf.frase(e)
    assert etf.riga(e)['rows'][0][3] == 'neutral'
    assert etf.sessioni_soso({'data': [{'date': '2026-12-22', 'total_net_inflow': -77000000}]}) == {'2026-12-22': -77000000.0}
    try:
        etf.leggi(lambda url: {})
    except ValueError:
        pass
    else:
        raise AssertionError('risposta vuota accettata')


def test_borsa_e_calibrazione():
    pts = [('2026-12-22', 1), ('2026-12-23', 2)]
    assert g.chiuse(pts, datetime(2026, 12, 23, 20, 0, tzinfo=UTC)) == pts[:1]  # 15:00 a New York
    assert g.chiuse(pts, datetime(2026, 12, 23, 21, 5, tzinfo=UTC)) == pts
    data = dict(k90={h: 1.0 for h in ('1', '2', '7', '14', '21')}, k50={h: 1.0 for h in ('1', '2', '7', '14', '21')},
                checks=[dict(h=1, in90=False, in50=False, fine=str(i)) for i in range(40)])
    stats = verifica.calibrate(data)
    assert stats[1]['cov90'] == 0 and data['k90']['1'] == 1.0


def test_promemoria():
    inviati = []
    with tempfile.TemporaryDirectory() as d, patch.object(problemi, 'FILE', d+'/p.json'), \
         patch.object(problemi, '_invia', side_effect=lambda x: inviati.append(x) or True), patch.object(problemi.time, 'time') as ora:
        for quando in (0, 1, 2, 6*86400, 8*86400, 9*86400):
            ora.return_value = quando
            problemi.esito('FRED', 'timeout')
    assert len(inviati) == 2 and 'Ancora' in inviati[1]


if __name__ == '__main__':
    for nome, f in list(globals().items()):
        if nome.startswith('test_'):
            f()
    print('test_novita: tutto ok')
