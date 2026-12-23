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
                              band={1: [95000, 98000, 100000, 102000, 105000]}), mercato_breve=dict(ieri=ieri), extra=[])


def serie(candela):
    """candela(i) -> (apertura, massimo, minimo, chiusura)"""
    def get(url):
        q = parse_qs(urlparse(url).query)
        if 'fundingRate' in url:
            return [{'fundingRate': '0.0001', 'markPrice': '100000'}]
        a, n = int(q['startTime'][0]), int(q['limit'][0])
        return [[a+i*60000, *candela((a+i*60000)//60000-MINUTO)] for i in range(n)]
    return get


def posizione(d, direzione='rialzo'):
    t.FILE = d+'/trade.json'
    r = report(direzione)
    testo = t.prepara(r, 'mattina')
    t.conferma(r['verifica']['at'], INVIO.isoformat(), 7)
    t.conferma(r['verifica']['at'], INVIO.isoformat(), 7)  # ripetuta: nessun doppione
    assert len(t.carica()['trades']) == 1
    return testo


def test_trade():
    assert t.decidi(report('rialzo'), 'x')[0] == 'long'
    assert t.decidi(report('ribasso'), 'x')[0] == 'short'
    assert t.decidi(report('laterale', 99000), 'x')[0] == 'long'
    assert t.decidi(report(None, 101000), 'x')[0] == 'short'
    assert t.decidi(report(None, 100000), 'x')[0] in ('long', 'short')
    assert t.distanze(report(), 'long') == (.02, .03)
    with tempfile.TemporaryDirectory() as d:
        testo = posizione(d)
        assert '🟢 LONG · 200 $ a leva 5' in testo and '98.000 $' in testo and '103.000 $' in testo and 'non copiatela' in testo
        assert t.prepara(report(), 'mattina') == ''  # stesso turno: una sola posizione
        # ancora aperta
        assert t.aggiorna(serie(lambda i: (100000, 100100, 99900, 100000)), INVIO+timedelta(hours=1))
        assert 'esito' not in t.carica()['trades'][0]
        # stop e take profit nella stessa candela: conta lo stop
        t.aggiorna(serie(lambda i: (100000, 104000, 97000, 100000) if i == 5 else (100000, 100100, 99900, 100000)), INVIO+timedelta(hours=2))
        x = t.carica()['trades'][0]
        assert x['fonte'] == 'perpetuo' and x['esito']['motivo'] == 'stop' and x['esito']['ambiguo']
        assert x['esito']['lordo'] == -20 and x['esito']['netto'] == -21.09  # commissioni 0,99 e funding 0,10
        assert '+0,1% a favore' in x['esito']['perche']  # il massimo dopo lo stop non conta
    with tempfile.TemporaryDirectory() as d:
        posizione(d)
        t.aggiorna(serie(lambda i: (100000, 100100, 99900, 100000)), INVIO+timedelta(days=2))
        x = t.carica()['trades'][0]
        assert x['esito']['motivo'] == 'scadenza' and x['confronti']['sempre long'] < 0 and x['confronti']['sempre short'] < 0
        assert t.bilancio(t.carica())['chiusi'] == 1
        dopo = t.prepara(dict(report(), verifica=dict(report()['verifica'], at='2026-12-24T20:00:00+00:00')), 'sera')
        assert 'Chiuse dall’ultimo report' in dopo and 'Storico: 1 chiuse' in dopo
    with tempfile.TemporaryDirectory() as d:  # senza conferma di Telegram non entra nello storico
        t.FILE = d+'/trade.json'
        t.prepara(report(), 'mattina')
        t.conferma('altro', INVIO.isoformat())
        assert t.carica()['trades'] == []
    with tempfile.TemporaryDirectory() as d:  # prezzi mancanti: rinvio, niente numeri inventati
        posizione(d)
        t.aggiorna(lambda url: [], INVIO+timedelta(hours=3))
        assert 'esito' not in t.carica()['trades'][0]


def test_ricevuta():
    with tempfile.TemporaryDirectory() as d, patch.object(g, 'STATE', d+'/stato.json'), patch.object(g, 'RICEVUTA', d+'/ricevuta.json'), \
         patch.object(verifica, 'FILE', d+'/previsioni.json'), patch.object(t, 'FILE', d+'/trade.json'):
        r = report()
        verifica_at = r['verifica']['at']
        Path(verifica.FILE).write_text(json.dumps({'items': [{'at': verifica_at}], 'checks': []}))
        t.prepara(r, 'mattina')
        ricevuta = dict(turno='mattina', giorno='2026-12-24', at=verifica_at, eventi=[], chiavi=['a'], messaggio=9, inviato=INVIO.isoformat())
        g.scrivi(g.RICEVUTA, ricevuta)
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
    assert 'più vicino' in testo and 'più grande' in testo and 'solo Hyperliquid' in testo and '60 BTC' in testo and '1.246 BTC' in testo
    assert liquidazioni.zone(None, 47100) == ''
    assert '46.000' not in liquidazioni.zone(m, 45000).split('⬇️')[-1] or '⬇️' not in liquidazioni.zone(dict(m, nearLong=m['nearLong'], bigLong=None), 45000)
    assert '. ' not in liquidazioni._zona('long', [46000, 46500, 1234, 0], 2, 47100).split('BTC')[0] and '(1.234 BTC, 2%)' in liquidazioni._zona('long', [46000, 46500, 1234, 0], 2, 47100)
    assert '4,7 milioni' in liquidazioni.fatte(dict(long_liq=4700000, short_liq=19600000))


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
