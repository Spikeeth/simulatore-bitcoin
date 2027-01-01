# Simulatore Bitcoin

Pagina per ragionare su un investimento in Bitcoin: report della situazione, capitale, ingressi con o senza leva, liquidazioni e valore del portafoglio.
I dati che inserisci restano nel tuo browser.

Il report si aggiorna da solo sul server di casa (Redmi 9, ogni 10 minuti controlla se è ora; `.github/workflows/report.yml` resta per gli avvii a mano): ogni giorno alle 7 e alle 21 italiane, un'ora dopo gli eventi in `scripts/events.json` e quando Bitcoin si muove più del 5%.

**Non sono consigli finanziari.**

## Grafico a quattro ore

[Grafico interattivo](grafico.html) con EMA 5, 10, 20, 60 e 223 sulle candele chiuse di Binance. Gli avvisi usano lo spot, senza EMA 5. Il perpetuo è consultabile separatamente. Le medie settimanali del report sono semplici. La copia spot inclusa nel report serve se il browser non raggiunge Binance.

## Verifiche locali

Dalla radice eseguire `python tests/test_medie.py`, `python tests/test_verifiche.py` e `python tests/test_strategia.py`. Per il browser installare Playwright e impostare CHROME sul percorso di Chromium, quindi eseguire `python tests/test_audit.py` e `python tests/test_sito.py`. Le prove del browser escludono le API esterne.

## Squeeze · prova privata

Il [caso del 14 dicembre](revisione/CASO-01.md) descrive regole e limiti. Per attivare il ciclo sul Redmi serve il riavvio del servizio che esegue `python scripts/caldo.py --ciclo` con codice aggiornato. Non lanciare una seconda copia del servizio pubblico. Il processo deve disporre di TELEGRAM_CANALE_TOKEN e FEEDBACK_ADMIN (ID numerico positivo della chat privata). Senza destinazione valida l'esperimento rimane spento. Nessun invio sperimentale al canale. Gli avvisi pubblici preesistenti restano separati.

Il controllo privato gira ogni minuto. Il ciclo riutilizza la mappa del report e, dopo 70 minuti, può ricampionare Hyperliquid in background (fino a 1.800 conti per scansione, evitando gli orari dei report ordinari). Con esecuzioni singole il controllo avviene solo all'invocazione, senza ricampionamento. La modalità --prova non avvia il monitor. Per un test offline usare `python tests/test_squeeze.py`.

Registro locale in ~/.local/state/btc-squeeze/ fuori dal repository. Contiene ID privati, tentativi e risultati, da non pubblicare. Massimo due tentativi in sette giorni, almeno quattro ore di pausa. Nessun reinvio automatico dopo una risposta di rete incerta. In caso di dati mancanti la verifica riprova per 15 minuti.
