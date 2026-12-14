# Versione 2.0 · protocollo del 14 dicembre 2026

Eric ha approvato lo sviluppo del Punto 4. Durante il confronto il canale usa la versione attiva. Le prove locali non inviano messaggi.

## Prova esplorativa sui prezzi

Si usa la chiusura UTC fino a ieri. Lo storico parte dal 2015, quindi la media a 223 settimane esiste solo da aprile 2019: l’addestramento parte da lì. I punteggi si calcolano solo sulle origini dal 1° gennaio 2024. Dalla 2.0.2 le origini sono giornaliere (finestre sovrapposte) e a ogni origine i si impara solo dalle origini k con esito già maturato (k + h ≤ i). Con `--separate` si riproduce la prova della 2.0.1, con origini distanti h. Queste date sono già state esplorate, quindi il test serve a scartare idee, non ad autorizzare la pubblicazione di segnali.

Per ogni orizzonte h, soglia fissa 1% × √h e soglia dinamica 0,3 × volatilità giornaliera degli ultimi 30 giorni × √h. La volatilità è la radice della media dei rendimenti logaritmici al quadrato. Ogni esito usa la soglia dell’origine. Confrontare le frequenze passate con le frequenze condizionate a un parametro alla volta, aggiungendo un caso per classe. Parametri binari (per la storia delle scelte vedi «Registro delle prove» in fondo):

- chiusura sopra ciascuna media mobile semplice a 5, 10, 20, 60 e 223 settimane, valutata singolarmente sulle domeniche concluse
- pendenza della media a 60 settimane positiva su 4 settimane
- perdita dal massimo di 52 settimane superiore al 20%
- volatilità a 7 giorni superiore a quella a 30 giorni

Brier multiclasse, skill rispetto alle frequenze storiche e intervallo percentile al 95% da 1000 ricampionamenti di blocchi consecutivi lunghi almeno 30 giorni e almeno h giorni. Gli intervalli sono descrittivi. Nessuna promozione automatica. Prima di assegnare peso servono dati nuovi tenuti da parte, verifica della calibrazione e vantaggio robusto anche rispetto al modello di sola volatilità e alla classe laterale. Una soglia diversa definisce un esperimento distinto.

## Verifiche dal vivo

24 ore, soglie registrate all’emissione: ±1% (`fissa`), ±0,3σ con σ realizzata a 30 giorni come nella prova storica (`dinamica`) e, se c’è DVOL, ±0,3σ con σ da DVOL (`dinamica_dvol`, esperimento separato). I punteggi dal vivo si raggruppano per `modello` (cambia solo se cambia il calcolo delle probabilità), non per versione. Confronto Monte Carlo con frequenze delle ultime 365 variazioni giornaliere alla soglia corrente, sempre laterale e uniforme. Si considera il primo report periodico utile dopo ogni scadenza. La fascia centrale riguarda il prezzo finale. Le fasce a 30 e 90 giorni sono sperimentali e prive di calibrazione. Le medie settimanali descrivono il mercato. Nessun peso viene attribuito ai nuovi indicatori. Canale a 20 giorni e rapporto DVOL/volatilità realizzata vengono raccolti per verifiche future. Le serie on-chain prive di storico delle versioni restano escluse.

## Riproduzione

- `python3 scripts/confronto_v2.py` esegue il confronto offline.
- `python3 tests/test_strategia.py` e `python3 tests/test_verifiche.py` simulano le scadenze.
- `python3 scripts/genera_report.py --prova` richiede Binance e usa lo storico locale. Aggiungere `--sera` per il formato serale. Nessun invio o salvataggio.

Sul campione chiuso il 13 dicembre 2026, con origini giornaliere, sono disponibili 1077, 1071, 1048 e 988 origini a 1, 7, 30 e 90 giorni (equivalenti a circa 1077, 153, 35 e 11 finestre indipendenti). Nei 64 confronti il limite inferiore dell’intervallo di skill non supera mai zero. La fase è rialzista se chiusura > SMA5 > SMA10 > SMA20 > SMA60 > SMA223, ribassista con ordine inverso e mista negli altri casi. Il test valuta le singole medie. La fase combinata resta descrittiva. Nel canale si scrive quante medie stanno sopra il prezzo (es. «sotto tutte e 5 le medie»), perché la catena stretta dà «mista» quasi sempre.


## Registro delle prove (tutte, anche quelle superate da scelte successive)

1. **2.0.0, 14/12 mattina** — medie a 50 e 200 settimane, pendenza della 50, calo dal massimo a 52 settimane, volatilità 7/30. Origini distanti h. 32 confronti: nessun limite inferiore dell’intervallo sopra zero.
2. **2.0.1, 14/12 pomeriggio** — medie sostituite con 5, 10, 20, 60 e 223 settimane, pendenza della 60. Origini distanti h. 40 confronti: nessun limite inferiore sopra zero. La serie 5, 10, 20, 60 e 223 l’ha proposta Eric, che garantisce per la fonte: è il set del trader «Scalping The Bull» (Bullweb), pubblicato come indicatori open source su TradingView (script BWlC3Zv7 e owo7nYz4). Verificato il 14/12: lì le medie sono **esponenziali** (EMA 5, 10, 60, 223, più una media aggiuntiva a 20) e i timeframe indicati sono 1, 5 e 30 minuti e giornaliero. Non è stata scelta guardando i nostri dati, ma chi l’ha trovata può averla ricavata dallo stesso storico di Bitcoin: non è una prova indipendente.
3. **2.0.2, 14/12 sera** — stessi parametri della 2.0.1, origini giornaliere. 64 confronti: nessun limite inferiore sopra zero; a 30 giorni con soglia fissa media10, media20, media60 e calo52 peggiorano le frequenze storiche (limite superiore sotto zero).

Totale: 136 confronti, di cui 72 su campioni non sovrapposti. Con intervalli al 95% ci si aspettano alcune esclusioni dello zero per puro caso: un singolo risultato positivo non basta mai per dare peso a un parametro.

## Medie nel canale (2.0.3, 14/12/2026)

Richiesta di Eric: non ripetere a ogni report che Bitcoin è sotto (o sopra) le medie. Nel canale si scrive solo quando succede qualcosa sulle **EMA 5, 10, 20, 60 e 223 calcolate su candele giornaliere e da 4 ore** (`scripts/medie.py`, 1000 candele Binance per timeframe, così la EMA 223 parte da una base stabile):
- incrocio: l’ultima candela chiusa ha chiuso dall’altra parte della media;
- tocco ripetuto: la media è stata toccata da massimo o minimo senza chiudere oltre, almeno 2 volte nelle ultime 10 candele;
- vicino: prezzo entro 0,5% (giornaliero) o 0,3% (4 ore) dalla media.

Ogni evento si scrive una sola volta (chiave timeframe-media-tipo-candela in `stato.json`). Soglie provvisorie. Sono fatti, non previsioni: peso direzionale zero. Da misurare: cosa fa il prezzo nelle 24 ore e nei 7 giorni dopo ciascun tipo di evento, contro le frequenze storiche. Le medie settimanali del confronto storico sono ancora semplici (SMA): per fedeltà alla fonte va rifatta la prova anche con EMA.

## Revisione Codex del 14/12/2026 · 2.0.3

Su richiesta di Claude ho ripetuto il confronto settimanale con EMA (avvio dalla SMA, intera storia domenicale disponibile) oltre alla prova SMA. Comandi: `python3 scripts/confronto_v2.py --ema` e `python3 scripts/confronto_v2.py`. I risultati sono in risultati-203.txt. Per le cinque EMA, nessun limite inferiore positivo su 40 prove. Le soglie di prossimità sono inclusive. Il conteggio considera solo chiusure consecutive sullo stesso lato, senza contare come tocco la candela che attraversa la media. Aggiunto controllo di continuità e attualità delle candele. Nessun peso previsionale.
