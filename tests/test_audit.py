"""Prove ripetibili dei punti dell'audit (1-7). Uso: python3 tests/test_audit.py [cartella della pagina]
Serve Playwright con Chromium. Ogni prova stampa valore atteso e valore ottenuto."""
import json, sys, threading, http.server, functools, os
from playwright.sync_api import sync_playwright
DIR = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..'))
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(type('Q', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None}), directory=DIR))
threading.Thread(target=srv.serve_forever, daemon=True).start(); URL = f'http://127.0.0.1:{srv.server_port}/'
K = 'simulatore-bitcoin-v1'; F = '2026-12-10'; esiti = []
def E(i, t, a, p, l, **k): return dict(id=i, type=t, amount=a, price=p, lev=l, extra=0, auto=False, filled=None, sl=None, tp=None) | k
def prova(nome, atteso, ottenuto, ok): esiti.append(ok); print(('OK  ' if ok else 'NO  ') + nome + '\n     atteso:  ' + str(atteso) + '\n     ottenuto: ' + str(ottenuto))
def hl(q, b, m, s=1): r = .0125; return (b-m)/(q*(1-r)) if s == 1 else (b+m)/(q*(1+r))
def bybit(q, b, m, s=1, mmr=.005): f = b*.00055; return (b-m+f)/(q*(1-mmr)) if s == 1 else (b+m-f)/(q*(1+mmr))
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    def pagina(stato, w=390):
        c = b.new_context(viewport={'width': w, 'height': 900}); c.add_init_script("localStorage.setItem('simulatore-bitcoin-ok','1')")
        c.route(lambda u: '127.0.0.1' not in u, lambda r: r.abort()); q = c.new_page(); q.goto(URL)
        if stato is not None: q.evaluate("([k,v])=>localStorage.setItem(k,v)", [K, json.dumps(stato)]); q.reload()
        q.wait_for_timeout(500); return q
    T = lambda q, s: q.inner_text(s).replace('\xa0', ' ')
    # 1. rischio degli short
    q = pagina(dict(deposits=[dict(amount=1000, date=F)], entries=[E('s', 'short', 100, 52000, 10)]))
    t = T(q, '#total'); prova('1a short 100 $ a leva 10', 'muovi 1.000 $ al ribasso con 100 $ di margine; se sale perdi 100 $', t[t.find('Short'):][:150], 'muovi 1.000 $ al ribasso con 100 $ di margine' in t and 'Se Bitcoin sale' in t and 'perdi 100 $' in t)
    q = pagina(dict(deposits=[dict(amount=1000, date=F)], entries=[E('l', 'lev', 200, 46000, 5), E('s', 'short', 100, 52000, 10)]))
    t = T(q, '#total'); prova('1b piano misto', 'righe separate long (1.000 $, 200 $) e short (1.000 $, 100 $)', t[:400], 'muovi 1.000 $ al rialzo con 200 $' in t and 'muovi 1.000 $ al ribasso con 100 $' in t)
    q = pagina(dict(deposits=[dict(amount=1000, date=F)], entries=[E('a', 'spot', 300, 46000, 3)]))
    t = T(q, '#total'); prova('1c solo spot', 'nessuna riga sulla leva', t[:200], 'con la leva' not in t)
    # 2. margine suggerito con lo stesso modello della soglia (anche se Bybit fosse più prudente)
    for nome, mmr in (('2a modello normale', None), ('2b Bybit più prudente (mantenimento Bybit portato al 3%)', .03)):
        q = pagina(dict(deposits=[dict(amount=5000, date=F)], entries=[E('l', 'lev', 500, 46000, 10, filled=F)]))
        if mmr: q.evaluate(f'__sim.BYBIT.mmr={mmr}'); q.evaluate('__sim.refresh()')
        q.fill('#low', '38000'); q.wait_for_timeout(100); need = float(q.locator('#low-out mark').inner_text().replace('\xa0', ' ').split(' ')[0].replace('.', '').replace(',', '.'))
        q.locator('#low-out .margin form button').click(); q.wait_for_timeout(200)
        qq = 500*10/46000; m = 500+need; ref = max(hl(qq, 5000, m), bybit(qq, 5000, m, mmr=mmr or .005)); liq = q.evaluate('__sim.positions(__sim.S.entries)[0].liq')
        prova(nome, f'liquidazione dopo +{need:.0f} $ ≤ 38.000 (verifica esterna {ref:.0f})', round(liq), liq <= 38000 and abs(liq-ref) < 1)
    # 3. import di un file difettoso
    piano = dict(deposits=[dict(amount=1000, date=F)], entries=[E('a', 'lev', 200, 46000, 5), E('b', 'spot', 300, 41000, 3)])
    q = pagina(piano); open('/tmp/bad_backup.json', 'w').write(json.dumps(dict(deposits=[dict(amount=-5, date=F)], entries=[E('x', 'spot', 100, 40000, 3)])))
    q.set_input_files('#import', '/tmp/bad_backup.json'); q.wait_for_timeout(200); msg = T(q, '#io-msg'); q.reload(); q.wait_for_timeout(400)
    st = json.loads(q.evaluate(f"localStorage.getItem('{K}')")); ok = [e['id'] for e in st['entries']] == ['a', 'b'] and st['deposits'][0]['amount'] == 1000
    prova('3 file con versamento negativo', 'errore e piano originale intatto (a, b; 1.000 $)', f"{msg[:90]} | dopo ricarica: {[e['id'] for e in st['entries']]}, {st['deposits'][0]['amount']}", ok and 'non usato' in msg)
    # 4. ordine degli eventi nel passato: long a 100 (liq ~90), acquisto a 85, chiusure 100 e 80
    q = pagina(dict(deposits=[dict(amount=1000, date=F)], entries=[E('a', 'lev', 100, 100, 10), E('b', 'lev', 100, 85, 10)]))
    ev = q.evaluate("(()=>{__sim.setHist([['2020-01-01',100],['2020-01-02',100],['2020-01-03',80]]);__sim.setPrice(100);return __sim.backtest('2020-01-01',1).events})()")
    i_liq = next((i for i, e in enumerate(ev) if 'liquidata' in e), 99); i_85 = next((i for i, e in enumerate(ev) if '85' in e and 'entra' in e), -1)
    prova('4 liquidazione prima del nuovo ordine', 'entra 100, liquidata ~90, poi entra 85', ev, 0 <= i_liq < i_85)
    # 5. DCA e acquisto unico con la stessa commissione
    r = q.evaluate("(()=>{__sim.setHist(Array.from({length:20},(_,i)=>[new Date(Date.UTC(2020,0,1+i)).toISOString().slice(0,10),100]));__sim.setPrice(100);const r=__sim.dca(1000,'m','2020-01-01');return [r.now,r.lump]})()")
    prova('5 prezzo costante, 1.000 $', '999,60 e 999,60', r, abs(r[0]-999.6) < 1e-6 and abs(r[1]-999.6) < 1e-6)
    # 6. PAC mensile dal 31 gennaio, anche negli anni bisestili
    for anno, feb in ((2025, '2025-02-28'), (2024, '2024-02-29')):
        d = q.evaluate(f"(()=>{{__sim.setHist(Array.from({{length:120}},(_,i)=>[new Date(Date.UTC({anno},0,1+i)).toISOString().slice(0,10),100]));return __sim.dca(100,'m','{anno}-01-31').dates}})()")
        prova(f'6 PAC dal 31 gennaio {anno}', [f'{anno}-01-31', feb, f'{anno}-03-31'], d[:3], d[:3] == [f'{anno}-01-31', feb, f'{anno}-03-31'])
    # 7. azzerare un ingresso
    q = pagina(dict(deposits=[dict(amount=1000, date=F)], entries=[E('a', 'spot', 200, 46000, 3), E('b', 'spot', 300, 41000, 3)]))
    q.locator('.entry').first.locator('input').first.fill('0'); q.wait_for_timeout(200); q.locator('.entry').first.locator('input').first.blur()
    st = json.loads(q.evaluate(f"localStorage.getItem('{K}')")); t = T(q, '#total'); sea = q.locator('#sea .grab').count()
    prova('7 ingresso da 200 $ portato a 0', 'impegnati 300 $, salvato 0, prezzo tenuto', f"{t[:40]} | salvato {st['entries'][0]['amount']} a {st['entries'][0]['price']}", 'Impegnati 300 $' in t and st['entries'][0]['amount'] == 0 and st['entries'][0]['price'] == 46000)
    q.locator('.entry').first.locator('input').first.fill('abc'); keep = T(q, '.entry .keep'); st2 = json.loads(q.evaluate(f"localStorage.getItem('{K}')"))
    prova('7b testo non valido', 'avviso "Nei calcoli resta 0 $", salvataggio invariato', f'{keep} | salvato {st2["entries"][0]["amount"]}', 'Nei calcoli resta' in keep and st2['entries'][0]['amount'] == 0)
print(f'\n{sum(esiti)} prove su {len(esiti)} superate'); sys.exit(0 if all(esiti) else 1)
