# Simulatore Bitcoin

Pagina per ragionare su un investimento in Bitcoin: report della situazione, capitale, ingressi con o senza leva, liquidazioni e valore del portafoglio.
I dati che inserisci restano nel tuo browser.

Il report si aggiorna da solo sul server di casa (Redmi 9, ogni 10 minuti controlla se è ora; `.github/workflows/report.yml` resta per gli avvii a mano): ogni giorno alle 7 e alle 21 italiane, un'ora dopo gli eventi in `scripts/events.json` e quando Bitcoin si muove più del 5%.

**Non sono consigli finanziari.**

## Grafico a quattro ore

[Grafico interattivo](grafico.html) con EMA 5, 10, 20, 60 e 223 sulle candele chiuse di Binance. Gli avvisi usano lo spot, senza EMA 5. Il perpetuo è consultabile separatamente. Le medie settimanali del report sono semplici. La copia spot inclusa nel report serve se il browser non raggiunge Binance.

## Verifiche locali

Dalla radice eseguire `python tests/test_medie.py`, `python tests/test_verifiche.py` e `python tests/test_strategia.py`. Per il browser installare Playwright e impostare CHROME sul percorso di Chromium, quindi eseguire `python tests/test_audit.py` e `python tests/test_sito.py`. Le prove del browser escludono le API esterne.
