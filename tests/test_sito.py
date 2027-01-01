"""Verifica il sito con le fonti esterne scollegate. Eseguire dalla radice con Chromium e Playwright."""
from pathlib import Path
import json, os, sys
from datetime import date
from playwright.sync_api import sync_playwright
sys.path.insert(0,'scripts')
import medie, strategia

def prova():
    r=json.loads(Path('report.json').read_text())
    hist=json.loads(Path('history.json').read_text())['p']
    assert all(a[0]<b[0] and a[1]>0 for a,b in zip(hist,hist[1:]))
    v=r['verifica']
    if v.get('analisi',{}).get('fase'):
        assert strategia.fase(hist,date.fromisoformat(v['at'][:10]))==v['analisi']['fase']
    assert all(sorted(b)==b and min(b)>0 for b in v['band'])
    closes=[x[4] for x in r['spot4h']]
    expected=[medie.ema(closes,n)[-1] for n in medie.PERIODI]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROME','/usr/bin/chromium'),args=['--no-sandbox'])
        for width in (360,1280):
            page=browser.new_page(viewport={'width':width,'height':850})
            errors=[]
            page.on('pageerror',lambda e: errors.append(str(e)))
            def route(req):
                url=req.request.url.split('?')[0]
                if url.startswith('https://test.local/'):
                    path=url.split('/')[-1] or 'index.html'
                    if Path(path).is_file():
                        return req.fulfill(path=path)
                req.abort()
            page.route('**/*',route)
            page.set_default_timeout(6000)
            page.add_init_script("localStorage.setItem('simulatore-bitcoin-ok','1')")
            page.goto('https://test.local/')
            page.click('#start')
            page.wait_for_selector('#chart:not([hidden])')
            page.click('#r-refresh')
            page.wait_for_selector('#r-refresh:enabled')
            assert 'NaN' not in page.inner_text('body')
            assert 'Scenari del report' in page.inner_text('body')
            page.click('a[href="./grafico.html"]')
            page.wait_for_selector('#legend span')
            actual=page.evaluate('lines.map(a=>a.at(-1))')
            assert len(actual)==5 and max(abs(a-b) for a,b in zip(expected,actual))<1e-7
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.click('#plus')
            page.click('#prev')
            assert page.evaluate('count===48 && end<rows.length')
            page.select_option('select','perp')
            page.wait_for_function('document.querySelector("#status").textContent.includes("non disponibili")')
            assert not page.inner_text('#legend')
            assert not errors,errors
            print(width,'OK')
            page.close()
        browser.close()

if __name__=='__main__':
    prova()
