# Versione 2.0 · protocollo del 14 dicembre 2026

Eric ha approvato lo sviluppo del Punto 4. Durante il confronto il canale usa la versione attiva. Le prove locali non inviano messaggi.

## Prova esplorativa sui prezzi

Si usa la chiusura UTC fino a ieri. Origini dal 2020, distanti quanto l’orizzonte (1, 7, 30 o 90 giorni). A ogni origine si impiegano solo esiti già maturati. Il campione di confronto parte dal 2019. Dal 2024 si riportano separatamente i risultati. Queste date sono già state esplorate, quindi il test serve a scartare idee, non ad autorizzare la pubblicazione di segnali.

Per ogni orizzonte h, soglia fissa 1% × √h e soglia dinamica 0,3 × volatilità giornaliera degli ultimi 30 giorni × √h. La volatilità è la radice della media dei rendimenti logaritmici al quadrato. Ogni esito usa la soglia dell’origine. Confrontare le frequenze passate con le frequenze condizionate a un parametro alla volta, aggiungendo un caso per classe. Parametri binari fissati prima della prova:

- chiusura sopra ciascuna media mobile semplice a 5, 10, 20, 60 e 223 settimane, valutata singolarmente sulle domeniche concluse
- pendenza della media a 60 settimane positiva su 4 settimane
- perdita dal massimo di 52 settimane superiore al 20%
- volatilità a 7 giorni superiore a quella a 30 giorni

Brier multiclasse, skill rispetto alle frequenze storiche e intervallo percentile al 95% da 1000 ricampionamenti di blocchi consecutivi lunghi almeno 30 giorni. Gli intervalli sono descrittivi. Nessuna promozione automatica. Prima di assegnare peso servono dati nuovi tenuti da parte, verifica della calibrazione e vantaggio robusto anche rispetto al modello di sola volatilità e alla classe laterale. Una soglia diversa definisce un esperimento distinto.

## Verifiche dal vivo

24 ore, soglie ±1% e ±0,3σ registrate all’emissione. σ viene da DVOL o dalla volatilità a 30 giorni. Confronto Monte Carlo con frequenze delle ultime 365 variazioni giornaliere alla soglia corrente, sempre laterale e uniforme. Si considera il primo report periodico utile dopo ogni scadenza. La fascia centrale riguarda il prezzo finale. Le fasce a 30 e 90 giorni sono sperimentali e prive di calibrazione. Le medie settimanali descrivono il mercato. Nessun peso viene attribuito ai nuovi indicatori. Canale a 20 giorni e rapporto DVOL/volatilità realizzata vengono raccolti per verifiche future. Le serie on-chain prive di storico delle versioni restano escluse.

## Riproduzione

- `python3 scripts/confronto_v2.py` esegue il confronto offline.
- `python3 tests/test_strategia.py` e `python3 tests/test_verifiche.py` simulano le scadenze.
- `python3 scripts/genera_report.py --prova` richiede Binance e usa lo storico locale. Aggiungere `--sera` per il formato serale. Nessun invio o salvataggio.

Sul campione chiuso il 13 dicembre 2026 sono disponibili 1077, 153, 35 e 11 finestre rispettivamente a 1, 7, 30 e 90 giorni. Nei 40 confronti delle cinque medie il limite inferiore dell’intervallo di skill non supera mai zero. La fase è rialzista se chiusura > SMA5 > SMA10 > SMA20 > SMA60 > SMA223, ribassista con ordine inverso e mista negli altri casi. Il test valuta le singole medie. La fase combinata resta descrittiva.
