"""Eseguire con python tests/test_report_breve.py, senza accesso a Telegram o Binance."""
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import diario

def test_mercato():
    k=[[0,100,101,99,100] for _ in range(1441)]
    k[-61][4]=99
    k[-20][2]=103
    for ora,sera,ore,inizio in [
        ('2026-12-14T19:58:00+00:00',True,14,'07:00'),
        ('2026-03-29T04:58:00+00:00',False,9,'21:00'),
        ('2026-10-25T05:58:00+00:00',False,11,'21:00'),
    ]:
        v=dict(at=ora,prezzo_base=100)
        i=-1-(ore*60-2)
        k[i][4]=99.5
        with patch('arbitro.candele',return_value=k):
            m=diario.mercato(None,v,sera)
        assert m['dalle']==inizio and m['riferimento']==99.5
        assert m['ieri']==100 and m['un_ora']==99
        assert 'precedente massimo' in diario.sintesi(m,100)
        k[i][4]=100
    with patch('arbitro.candele',return_value=k):
        try:
            diario.mercato(None,dict(v,prezzo_base=110),False)
        except ValueError:
            pass
        else:
            raise AssertionError('prezzo incoerente accettato')

if __name__=='__main__':
    test_mercato()
