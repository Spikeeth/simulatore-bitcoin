"""Medie mobili esponenziali ed eventi (incrocio, tocco ripetuto, vicino) su candele finte."""
import sys
from pathlib import Path
from datetime import datetime, UTC

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import medie


def candele(chiusure, alti=None, bassi=None, passo=86_400_000):
    return [(i*passo, (alti or chiusure)[i], (bassi or chiusure)[i], c) for i, c in enumerate(chiusure)]


def test_ema():
    v = [float(x) for x in range(1, 11)]
    e = medie.ema(v, 3)
    assert e[:2] == [None, None] and e[2] == 2.0
    atteso = 2.0
    for x in v[3:]:
        atteso += (x - atteso)*0.5
    assert abs(e[-1] - atteso) < 1e-12
    assert medie.ema([1, 2], 3) == [None, None]


def test_eventi():
    piatto = [100.0]*700
    # incrocio: tutto a 100, poi l'ultima chiusura a 103 (la EMA 5 resta sotto)
    ev = medie.eventi(candele(piatto[:-2] + [99.0, 103.0]), '1d', 103)
    assert any(e['tipo'] == 'incrocio' and e['n'] == 10 and e['verso'] == 'sopra' for e in ev)
    # tocco ripetuto: chiusure sotto la media, massimi che la toccano due volte
    c = [100.0]*690 + [99.0]*10
    alti = list(c)
    alti[-5] = alti[-1] = 100.5
    ev = medie.eventi(candele(c, alti=alti), '1d', 99)
    t = [e for e in ev if e['tipo'] == 'tocco' and e['n'] == 223]
    assert t and t[0]['verso'] == 'sotto' and t[0]['volte'] == 2
    # vicino: prezzo a 0,2% dalla media giornaliera
    ev = medie.eventi(candele(piatto), '1d', 100.2)
    assert all(e['tipo'] == 'tocco' or e['tipo'] == 'vicino' for e in ev)
    # niente frase se non succede niente
    lontano = [100.0 - i*0.1 for i in range(700)]
    assert medie.frasi(medie.eventi(candele(lontano), '1d', 20), str) == ''


def test_frasi_e_ripetizioni():
    e = dict(tf='4h', n=60, media=47900.0, candela=1, tipo='tocco', verso='sotto', volte=2)
    testo = medie.frasi([e], lambda x: f'{x:.0f} $')
    assert '2ª volta' in testo and 'da 4 ore' in testo and '47900 $' in testo
    assert medie.nuovi([e], [medie.chiave(e)]) == []
    assert medie.frasi([dict(e, volte=1)], str) == ''  # un solo tocco non basta


def test_candela_aperta_scartata():
    ora = datetime(2026, 12, 14, 12, tzinfo=UTC)
    ms = int(ora.timestamp()*1000)
    righe = [[ms - (700-i)*86_400_000, '1', '2', '0.5', '1.5', '0', ms - (700-i)*86_400_000 + 86_399_999] for i in range(700)]
    righe.append([ms - 3_600_000, '1', '2', '0.5', '1.5', '0', ms + 3_600_000])
    assert len(medie.chiuse(lambda url: righe, '1d', ora)) == 700


def test_incrocio_non_conta_come_tocco():
    prezzi = [100.0]*697 + [101.0,99.0,99.0]
    alti = prezzi[:-2]+[101.0,101.0]
    ev = medie.eventi(candele(prezzi, alti=alti), '1d', 98)
    assert not any(e['tipo']=='tocco' for e in ev)
    eventi = [dict(tf='1d', n=n, candela=1, tipo='incrocio') for n in medie.PERIODI]
    assert len(medie.nuovi(eventi, [])) == 4


def test_soglie():
    dati = candele([100.0]*700)
    for tf, limite in [('1d',100.5),('4h',100.3)]:
        assert len(medie.eventi(dati, tf, limite)) == 4
        assert all(e['n'] != 5 for e in medie.eventi(dati, tf, limite))
        assert medie.eventi(dati, tf, limite+.001) == []


def test_grafico(tmp='/tmp/grafico-prova.png'):
    try:
        import PIL  # noqa: F401
    except ImportError:
        return
    import grafico
    c = [(i*14_400_000, 101.0+i*.01, 99.0, 100.0+i*.01, 100.0) for i in range(700)]
    grafico.disegna(c, 107, '14/12 21:03', lambda x: f'{x:.0f} $', tmp)
    assert open(tmp, 'rb').read(8) == b'\x89PNG\r\n\x1a\n'


if __name__ == '__main__':
    for nome, f in list(globals().items()):
        if nome.startswith('test_'):
            f()
    print('test_medie: tutto ok')
