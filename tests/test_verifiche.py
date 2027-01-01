import json
import sys
import tempfile
from pathlib import Path
from datetime import datetime, UTC, timedelta
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'scripts'))
import verifica, diario, arbitro


def get(url):
    q = parse_qs(urlparse(url).query)
    start = int(q['startTime'][0])
    return [[start+i*60000,100,103,97,102,1,0,0,0,.5] for i in range(int(q['limit'][0]))]


def test_scadenze():
    r = json.loads((root/'report.json').read_text())
    r['groups'] = [dict(name='ETF americani', at='2026-12-09', rows=[])]
    hist = json.loads((root/'history.json').read_text())['p']
    with tempfile.TemporaryDirectory() as tmp, patch.object(verifica, 'FILE', tmp+'/registro'):
        Path(verifica.FILE).write_text('{"items":[{}],"checks":[{}]}')
        def aggiorna():
            return verifica.update(hist, [{'d':'2026-01-01','o':100,'c':102,'h':103,'l':97},{}],
                                   100,50,{},None,[], '2026-12-13',None,None,r,get)
        r['verifica'] = aggiorna()
        d = verifica.load()
        assert len(d['items']) == 1 and not d['checks']
        p = d['items'][0]
        p['pubblicata'] = True
        ora = datetime.fromisoformat(p['at'])
        arbitro.verifica(d, ora+timedelta(hours=23, minutes=59), get)
        assert not d['checks']
        arbitro.verifica(d, ora+timedelta(days=1), lambda url: [])
        assert not d['checks']
        for ore in [24, 24, 48, 504]:
            arbitro.verifica(d, ora+timedelta(hours=ore), get)
        assert [x['h'] for x in d['checks']] == [1,2,7,14,21]
        assert d['checks'][0]['reale'] == 'rialzo'
        esito = d['checks'][0]
        assert esito['tipo'] == 'dato mancante' and 'Direzione assente' in esito['perche']
        assert all('tipo' not in c for c in d['checks'][1:])
        del esito['tipo'], esito['perche']
        esito['prevista'] = 'ribasso'
        arbitro.verifica(d, ora+timedelta(days=21), get)
        assert esito['tipo'] == 'da verificare' and 'osservato rialzo' in esito['perche']
        esito['perche'] = 'Annotazione manuale'
        arbitro.verifica(d, ora+timedelta(days=21), get)
        assert esito['perche'] == 'Annotazione manuale'
        esito['prevista'] = p['direzione']
        r['verifica']['ultime'] = {str(c['h']):c for c in d['checks']}
        r['verifica']['scossone'] = dict(livello='alto', percentuale=28, solito=19, casi=290)
        for sera in (True, False):
            testo = diario.report_mattino(r,get,salva=False,sera=sera)
            assert 'fino al' in testo and 'Rischio di movimento forte' in testo and '28%' in testo and 'Punteggio' not in testo and len(testo)<3800
        assert sum(r['verifica']['quote']) == 100
        assert diario.percentuali([99,101,102,98], 100) == [25,50,25]
        assert 'ETF americani' in arbitro.scadute(r,datetime(2026,12,13,tzinfo=UTC))


if __name__ == '__main__':
    test_scadenze()
