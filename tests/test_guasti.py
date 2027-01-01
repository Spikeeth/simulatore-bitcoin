"""Guasto del 24-25/12/2026 (disco pieno). Eseguire con python3 tests/test_guasti.py, senza rete né Telegram."""
import json, subprocess, sys, tempfile
from pathlib import Path
from unittest.mock import patch

RADICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE/'scripts'))
import diario, genera_report as g, problemi, trade_test, verifica


def test_scrittura_interrotta():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d)/'report.json'
        g.scrivi(str(f), {'a': 1})
        for guasto in ('json.dump', 'os.fsync'):
            with patch(guasto, side_effect=OSError(28, 'No space left on device')):
                try: g.scrivi(str(f), {'a': 2})
                except OSError: pass
                else: raise AssertionError('errore nascosto')
            assert json.loads(f.read_text()) == {'a': 1}


def test_recupero():
    with tempfile.TemporaryDirectory() as d, patch.object(problemi, '_invia') as avviso:
        git = lambda *a: subprocess.run(['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True)
        f = Path(d)/'report.json'
        git('init', '-q')
        buono = {'updated': 'è buono', 'price': 1, 'levels': [1], 'groups': [1]}
        for testo in (json.dumps(buono), '{}', ''):  # le ultime versioni salvate sono rotte, come in 4f1ff9d
            f.write_text(testo, encoding='utf-8'); git('add', 'report.json'); git('commit', '-qm', 'x')
        assert g.recupera(str(f)) and json.loads(f.read_text(encoding='utf-8')) == buono
        assert not g.recupera(str(f)) and avviso.call_count == 1


def test_recupero_impossibile():
    with tempfile.TemporaryDirectory() as d, patch.object(g, 'REPORT', d+'/report.json'), patch.object(g, 'HISTORY', d+'/history.json'):
        g.ripristina()  # nessun file e nessuna cronologia: si prosegue


def test_valida():
    with tempfile.TemporaryDirectory() as d:
        buono, rotto = Path(d)/'a.json', Path(d)/'b.json'
        buono.write_text('{}'); rotto.write_text('')
        prova = lambda *f: subprocess.run([sys.executable, str(RADICE/'scripts/valida.py'), *map(str, f)], capture_output=True).returncode
        assert prova(buono) == 0 and prova(buono, rotto) != 0 and prova(Path(d)/'manca.json') != 0
        for nome, testo in (('report.json', '{}'), ('history.json', '{"p": []}'), ('history.json', '{"p": true}'),
                            ('report.json', '{"updated": "x", "price": 1, "levels": [1]}'), ('x.json', '{"a": NaN}')):
            (Path(d)/nome).write_text(testo)
            assert prova(Path(d)/nome) != 0
    assert prova(*(RADICE/n for n in ('report.json', 'history.json', 'scripts/diario.json', 'scripts/previsioni.json', 'scripts/stato.json', 'scripts/trade_test.json'))) == 0


def test_prova_fuori_dai_punteggi():
    for turno, attesa in (('test', False), ('sera', True)):
        with tempfile.TemporaryDirectory() as d, patch.object(g, 'STATE', d+'/s.json'), patch.object(g, 'RICEVUTA', d+'/r.json'), \
             patch.object(verifica, 'FILE', d+'/p.json'), patch.object(trade_test, 'conferma'), patch.object(problemi, 'esito'):
            Path(verifica.FILE).write_text(json.dumps({'items': [{'at': 'x'}], 'checks': []}))
            g.scrivi(g.RICEVUTA, dict(turno=turno, giorno='2026-12-24', at='x', eventi=[], chiavi=[], messaggio=1, inviato='y'))
            g.applica_ricevuta()
            assert json.loads(Path(verifica.FILE).read_text())['items'][0].get('pubblicata', False) is attesa


def test_frasi():
    r = json.loads((RADICE/'report.json').read_text(encoding='utf-8'))
    p = r['verifica']['prezzo_base']
    r['mercato_breve'] = dict(riferimento=p*1.01, dalle='07:00', novita=[])
    testo = diario.report_mattino(r, sera=True)
    assert 'dalle 07:00' in testo and 'da stamattina' not in testo
    assert 'il prezzo fra 24 ore sarà fra' in testo and 'il prezzo resta fra' not in testo
    assert 'frequenza storica' in testo and 'di solito' in testo


if __name__ == '__main__':
    for nome, prova in list(globals().items()):
        if nome.startswith('test_'): prova(); print('ok', nome)
