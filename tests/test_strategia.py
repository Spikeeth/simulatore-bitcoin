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
    assert a['fase']==strategia.fase([(d,p) for d,p in hist if d < ora.date().isoformat()],ora.date())
    assert a['prove']['fissa']['soglia']==.01
    assert a['prove']['dinamica']['soglia'] != .01
    for prova in a['prove'].values():
        assert abs(sum(prova['modello'])-1)<1e-8
    registro = {'items':[], 'checks':[]}
    for h in (0,14,24):
        at = ora+timedelta(hours=h)
        registro['items'].append(dict(at=at.isoformat(),turno='sera',p0=102,analisi=a,
            scadenze={str(n):(at+timedelta(days=n)).isoformat() for n in (1,30,90)},
            band=v['band'],direzione=None,segnali={},pubblicata=h!=14))
    arbitro.verifica(registro,ora+timedelta(days=91),get)
    assert len(registro['checks'])==6
    assert strategia.punteggi(registro)['dinamica']['n']==2
    registro['items'][1]['pubblicata'] = False  # quella delle +14 ore era già esclusa per sovrapposizione
    registro['items'][2]['pubblicata'] = False  # non pubblicata: fuori dai punteggi
    assert strategia.punteggi(registro)['dinamica']['n']==1
    v['scossone']=dict(livello='normale',percentuale=19,solito=19,casi=900)
    r['verifica']=v
    for sera in (False,True):
        testo=diario.report_mattino(r,sera=sera)
        assert 'Rischio di movimento forte' in testo and 'Rialzo ·' not in testo
        assert 'Manca un report' not in testo and 'Non sono consigli finanziari' in testo
        assert ('domani alle 07:00' if sera else 'oggi alle 21:00') in testo
        assert '102 $' in testo and 'favorito' not in testo and 'fino al' in testo
        assert 'La direzione non è prevedibile' in testo and 'mista' not in testo
    import controlli
    giusto = dict(price=47600, verifica=dict(prezzo_base=47650, at=ora.isoformat(), quote=[30,40,30],
        band=[None,[45500,47000,47650,48300,49900]],
        scossone=v['scossone'], analisi=dict(fase=dict(chiusura=47662, medie={'5':55993,'10':67868,'20':71714,'60':76084,'223':63490}))))
    assert all(label in testo for label in ('⚡','Rischio di movimento forte','di solito'))
    prima=dict(at=(ora-timedelta(hours=14)).isoformat(),p0=105,fascia=[80,103,105,107,130])
    confronto=diario.report_mattino(dict(r,verifica=dict(v,precedente=prima)))
    assert 'ancora aperta' not in confronto and 'da ieri sera' in confronto
    testo = 'Bitcoin a 47.650 $ Rialzo · 30% Laterale · 40% Ribasso · 30% Rischio di movimento forte (di solito 19%)'
    assert controlli.problemi(giusto,'Solo medie mobili','sera',ora)
    assert controlli.problemi(giusto, testo, 'mattina', ora+timedelta(minutes=5)) == []
    assert controlli.problemi(giusto, testo, 'mattina', ora+timedelta(hours=2))  # previsione vecchia
    assert controlli.problemi(dict(giusto, price=40000), testo, 'mattina', ora+timedelta(minutes=5))  # prezzi incoerenti
    assert controlli.problemi(giusto, testo + ' None', 'mattina', ora+timedelta(minutes=5))  # segnaposto
    rotta = dict(giusto, verifica=dict(giusto['verifica'], band=[None,[45500,48300,47650,47000,49900]]))
    assert controlli.problemi(rotta, testo, 'mattina', ora+timedelta(minutes=5))  # fascia non ordinata
    assert controlli.problemi(giusto, testo, 'mattina', ora+timedelta(minutes=5)) == []
    assert strategia.punteggi({'items':[], 'checks':[]})=={}
    assert strategia.classe(.99,.01)==strategia.classe(1.01,.01)==1
    giu = dict(chiusura=47662, medie={'5':55993,'10':67868,'20':71714,'60':76084,'223':63490})
    assert strategia.fase is not None and 'sotto tutte e 5' in diario.tendenza(giu)
    assert 'sotto 3 medie' in diario.tendenza(dict(giu, chiusura=65000))


if __name__=='__main__':
    test_v2()
