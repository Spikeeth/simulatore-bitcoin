# Caso 1 · Bitcoin, 14 dicembre 2026

Orari italiani. Caso usato per progettare il filtro, da escludere dai risultati fuori campione. Nessun avviso effettivamente inviato per questo episodio.

## Quattro candele, dalle 21:59 alle 22:02

Minimi di ciascun minuto di apertura. Quotazioni in USDT per Binance, in USD per gli altri due mercati.

| Mercato | 21:59 | 22:00 | 22:01 | 22:02 |
|---|---:|---:|---:|---:|
| Binance spot BTCUSDT | 46.488,73 | 46.416,12 | 46.213,02 | 46.150,00 |
| Binance perpetuo BTCUSDT | 46.470,00 | 46.383,00 | 46.192,90 | 46.123,60 |
| Hyperliquid BTC | 46.481 | 46.371 | 46.182 | 46.123 |
| Coinbase BTC-USD | 46.455 | 46.385 | 46.175,63 | 46.100 |

Eric ha osservato su TradingView un minimo di 46.128 su BTC/USD e sul perpetuo un passaggio da 46.488 a 46.079 (−0,88%). Manca il simbolo completo della piattaforma per riprodurre le due letture. Non usiamo quei prezzi per valutare la strategia. Su Hyperliquid il massimo del minuto delle 22:10 è stato 46.439, circa +0,69% dal minimo.

Alle 21:55 la mappa del [report archiviato](https://github.com/Spikeeth/simulatore-bitcoin/blob/4fe507c7b27635957b9a8754359f72b294d81eae/report.json) mostra 631,81 BTC long potenzialmente liquidabili tra 45.891 e 46.357, con copertura stimata del 25,2% e 1.636 conti letti. È una scansione di più minuti. Il prezzo ha attraversato solo parte della fascia. Gate.io registra circa 11,45 milioni di dollari di long liquidati nei cinque minuti delle 22. Non quantifica le liquidazioni su Hyperliquid e non prova la causa del ribasso.

## Riproduzione

Eseguire `python tests/test_squeeze.py`. Il campione in `tests/dati/20261214.json` contiene la mappa e i primi dieci campi delle [candele Binance spot](https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1m&startTime=1797279600000&limit=45). Solo le prime 35 candele entrano nel segnale. Per gli altri minimi sono state consultate le API Binance Futures klines, Hyperliquid candleSnapshot e Coinbase Exchange candles a un minuto.

Alle 21:55, se la mappa fosse già stata disponibile, il 79,6% di acquisti aggressivi in cinque minuti con prezzo quasi fermo avrebbe prodotto un candidato SHORT. Il minimo dei 30 minuti precedenti era 46.525,64. La candela delle 21:55 lo ha perforato senza chiudere sotto. Prima conferma alla chiusura delle 22:00 (candela delle 21:59). La zona 46.357 viene raggiunta nel minuto delle 22:01. Invalidazione fissata a 46.654,50. Gli orari di disponibilità della mappa sul Redmi e di consegna non sono noti. Anche pochi secondi dopo le 21:55 lasciano meno di cinque minuti interi. Nessun vantaggio temporale dimostrato.

## Protocollo sperimentale v1

- Solo spot Binance per prezzo, livelli e verifica. Ogni minuto chiuso si leggono 91 candele. Riferimento di 30 minuti prima delle ultime cinque, escursione tra 0,1% e 1,5%. Il prezzo deve essere ancora entro il range e a non più dello 0,3% dal bordo da rompere.
- SHORT se almeno il 65% del volume è di acquisti aggressivi con variazione tra −0,20% e +0,05%. LONG speculare con vendite aggressive. Nessuna chiusura fuori dal range durante i cinque minuti. L'open interest non è obbligatorio per questa variante.
- Mappa Hyperliquid con copertura almeno 10%, al massimo 90 minuti di età. Almeno 500 BTC nella zona oltre il bordo, ingresso tra 0,3% e 1% dal prezzo. Esclusa una zona già toccata dopo la rilevazione. Sono soglie da testare, non stime di probabilità.
- Obiettivo sul bordo vicino della zona, invalidazione sul lato opposto del range. Conferma alla prima chiusura oltre la soglia. Se arriva prima l'obiettivo, nessuna conferma anticipata. Risposta dopo 60 minuti completi dalla consegna, controlli locali a 5, 15, 30, 60, 120 e 240. I casi ambigui e mancanti restano separati. Registrare come tempestivi solo gli obiettivi dopo una conferma con almeno cinque minuti interi di anticipo.
- Nessuna promozione pubblica automatica. Prima di stimare efficacia servono confronti indipendenti con orari simili e semplici rotture del range.
