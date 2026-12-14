"""Verifiche locali della 2.0 senza invii o scritture nello storico."""
import sys
import json
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, UTC, timedelta

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'scripts'))
import diario, strategia, arbitro, verifica
from test_verifiche import get


def test_v2():
    oggi = datetime(2026,12,14).date()
    giorni = [(oggi-timedelta(days=1, weeks=i)).isoformat() for i in reversed(range(223))]
    crescente = list(zip(giorni, range(1,224)))
    fase = strategia.fase(crescente, oggi)
    assert fase['medie'] == {'5':221, '10':218.5, '20':213.5, '60':193.5, '223':112}
    assert fase['fase'] == 'rialzista'
    assert strategia.fase(crescente[1:], oggi) is None
    assert strategia.fase(list(zip(giorni,range(223,0,-1))), oggi)['fase'] == 'ribassista'
    assert strategia.fase([(d,100) for d in giorni], oggi)['fase'] == 'mista'
    hist = json.loads((root/'history.json').read_text())['p']
    r = dict(price=90,groups=[])
    ora = datetime(2026,12,14,6,3,tzinfo=UTC)
    with patch.object(verifica,'datetime',wraps=datetime) as clock, patch.object(verifica,'load',return_value={}):
        clock.now.return_value = ora
        v = verifica.update(hist, [],90,50,{},None,[], '2026-12-14',None,None,r,get,False,'mattina')
    assert v['prezzo_base']==102 and v['at']==ora.isoformat()
    a = v['analisi']
    assert a['fase']['al']=='2026-12-13'
    assert a['fase']==strategia.fase(hist[:-1],ora.date())
    assert a['prove']['fissa']['soglia']==.01
    assert a['prove']['dinamica']['soglia'] != .01
    for prova in a['prove'].values():
        assert abs(sum(prova['modello'])-1)<1e-8
    registro = {'items':[], 'checks':[]}
    for h in (0,14,24):
        at = ora+timedelta(hours=h)
        registro['items'].append(dict(at=at.isoformat(),turno='sera',p0=102,analisi=a,
            scadenze={str(n):(at+timedelta(days=n)).isoformat() for n in (1,30,90)},
            band=v['band'],direzione=None,segnali={}))
    arbitro.verifica(registro,ora+timedelta(days=91),get)
    assert len(registro['checks'])==9
    assert strategia.punteggi(registro)['dinamica']['n']==2
    r['verifica']=v
    for sera in (False,True):
        testo=diario.report_mattino(r,sera=sera)
        assert '102 $' in testo and 'favorito' not in testo and '24 ore' in testo
    assert strategia.punteggi({'items':[], 'checks':[]})=={}
    assert strategia.classe(.99,.01)==strategia.classe(1.01,.01)==1


if __name__=='__main__':
    test_v2()
