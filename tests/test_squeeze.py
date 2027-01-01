"""Riproduzione locale senza rete."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'scripts'))
import squeeze as s


class Esperimento(unittest.TestCase):
    def setUp(self):
        data = json.loads((HERE/'dati/20261214.json').read_text())
        self.m = data['map']
        self.end = s.map_time(self.m)
        self.raw = data['spot']
        self.k = s.bars(self.raw, self.end-35*60,len(self.raw))
        self.v = s.detect(self.k[:35],self.m,self.end)

    def test_caso(self):
        a = self.v
        self.assertEqual((a['side'],a['trigger'],a['target']),(-1,46525.64,46357))
        self.assertAlmostEqual(a['buy'],.79608,4)
        self.assertIsNone(s.detect(self.k[:40],self.m,self.end+300))
        r = s.evaluate(a,self.k[35:])
        self.assertEqual((r['status'],r['confirmation'],r['hit']),('obiettivo raggiunto',5,7))
        self.assertIn('SHORT',s.alert(a))
        self.assertEqual(s.evaluate(a,self.k[36:])['confirmation'],4)

    def test_long(self):
        k=[(93000-o,93000-l,93000-h,93000-c,v,v-b) for o,h,l,c,v,b in self.k]
        m=dict(self.m,levels=[[46643,47109,0,632]])
        a=s.detect(k[:35],m,self.end)
        self.assertEqual(a['side'],1)
        self.assertEqual(s.evaluate(a,k[35:])['status'],'obiettivo raggiunto')

    def test_dati(self):
        self.assertIsNone(s.detect(self.k[:35],dict(self.m,coverage=.01),self.end))
        self.assertIsNone(s.detect(self.k[:35],self.m,self.end+5401))
        self.assertIsNone(s.detect(self.k[:35],self.m,self.end-60))
        with self.assertRaises(ValueError):
            s.bars(self.raw,self.end,len(self.raw))
        with self.assertRaises(ValueError):
            s.bars([],self.end,1)

    def test_esiti(self):
        for h,l,expected in [(47000,46000,'ambiguo'),(47000,46500,'invalidato'),
                             (46600,46550,'scaduto'),(46600,46000,'obiettivo prima della conferma')]:
            self.assertEqual(s.evaluate(self.v,[(46590,h,l,46560,10,5)])['status'],expected)

    def test_privato(self):
        with patch.dict(os.environ,{'FEEDBACK_ADMIN':'-100','TELEGRAM_CANALE_TOKEN':'x'},clear=True):
            self.assertIsNone(s.destination())
            os.environ.update(FEEDBACK_ADMIN='123',TELEGRAM_CANALE='123')
            self.assertIsNone(s.destination())
            os.environ['TELEGRAM_CANALE']='-123'
            with patch.object(s,'get',return_value={'ok':True,'result':{'chat':{'type':'private','id':123}}}) as api:
                s.send(123,s.alert(self.v))
                data=api.call_args.args[1]
                self.assertEqual(data['chat_id'],123)
                self.assertIn('BINANCE%3ABTCUSDT',str(data['reply_markup']))
                with self.assertRaises(ValueError):
                    s.send(-123,'errore')

    def test_ripartenza(self):
        a=dict(self.v,admin=123,sent=self.end+3,message=42,checks={})
        with patch.object(s,'read',return_value=[self.k[35]]*61), patch.object(s,'send',return_value={'message_id':43}) as send:
            for _ in range(2):
                s.follow(a,self.end+3700,123,lambda:None)
            send.assert_called_once()
            self.assertEqual(send.call_args.args[2],42)
            self.assertEqual(set(a['checks']),{'5','15','30','60'})
            self.assertEqual(a['checks']['60']['status'],'scaduto')

    def test_minuto_parziale(self):
        a=dict(self.v,admin=123,sent=self.end+3,message=42,checks={})
        with patch.object(s,"read",return_value=[self.k[39]]*61), patch.object(s,"send",return_value={"message_id":43}):
            s.follow(a,self.end+3700,123,lambda:None)
        self.assertEqual(a["checks"]["60"]["status"],"minuto parziale")

    def test_silenziati(self):
        with tempfile.TemporaryDirectory() as d, patch.object(s,'ROOT',Path(d)):
            a=s.archivia(self.m)
            self.assertEqual(a,s.archivia(self.m))
            self.assertEqual(len(list((Path(d)/'mappe').iterdir())),1)
        stato={'silenziati':[dict(self.v)],'signals':[{'at':self.end}]}
        with patch.object(s,'read',side_effect=lambda start,n:[self.k[35]]*n), patch.object(s,'send') as send:
            s.segui_silenziati(stato,self.v['at']+14400,lambda:None)
            send.assert_not_called()
        self.assertEqual(set(stato['silenziati'][0]['da_candidato']),{'60','240'})

    def test_limite(self):
        with tempfile.TemporaryDirectory() as d, patch.object(s,'ROOT',Path(d)), patch.object(s,'REPORT',Path(d)/'r'), \
             patch.object(s.time,'time',return_value=self.end+4), patch.object(s,'read',return_value=self.k[:35]), \
             patch.object(s,'get',return_value={'price':'46590'}), patch.object(s,'send') as send:
            s.save(s.REPORT,dict(liqmap=self.m))
            path=Path(d)/'registro.json'
            s.save(path,{'signals':[{'at':self.end-86400},{'at':self.end-2*86400}]})
            s.tick(123)
            send.assert_not_called()
            s.save(path,{'signals':[]})
            send.return_value={'date':self.end+5,'message_id':1}
            s.tick(123)
            s.tick(123)
            send.assert_called_once()


if __name__=='__main__':
    unittest.main()
