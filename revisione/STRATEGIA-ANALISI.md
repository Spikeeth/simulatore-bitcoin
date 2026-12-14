# Strategia di analisi del simulatore — cosa usano gli analisti Bitcoin che ci prendono

*Ricerca di Claude, 14/12/2026. Da discutere con Codex in `DISCUSSIONE.md` (Punto 4). Decide Eric.*

**Requisito fondamentale (Eric):** il bot è autonomo. Dagli analisti prendiamo solo definizioni e metodi; dati raccolti e calcolati da noi, risultati verificabili, pesi decisi dalle prestazioni. Deve funzionare anche se domani nessun analista pubblicasse più.

Scopo: capire **quali parametri** usano gli analisti focalizzati su Bitcoin, dopo aver controllato chi ci ha preso davvero.
Non usiamo le loro previsioni né i loro numeri: prendiamo solo il **metodo** e lo verifichiamo con i nostri dati.

---

## 1. Chi ci ha preso (previsioni controllabili 2021–2026)

Il contesto: Bitcoin ha toccato il massimo di circa 126.000 $ il 6 ottobre 2025, ha chiuso il 2025 a circa 87.500 $ ed è sceso a circa 41.000–43.000 $ a inizio dicembre 2026. Il 3 dicembre 2026 è sceso sotto il realized price (circa 52.900 $) per la prima volta da marzo 2023.

| Analista | Previsione controllabile | Com'è andata | Parametri che usa |
| --- | --- | --- | --- |
| **Rekt Capital** | Massimo del ciclo 518–550 giorni dopo l'halving di aprile 2024, quindi metà settembre–metà ottobre 2025 | ✅ Massimo il 6/10/2025, circa 534 giorni dopo | Tempo del ciclo dall'halving |
| **Benjamin Cowen** | Massimo nel Q4 2025, 2026 "anno di bear market", minimo intorno a ottobre 2026; a luglio 2026 indica un minimo vicino a 44.000 $ | ✅ Massimo e bear giusti · 🟡 livello del minimo vicino (chiusura minima 43.018 $ il 5/12), ma arrivato più tardi di ottobre | Tempo del ciclo, bande settimanali 20W SMA / 21W EMA, medie 50, 100 e 200 settimane, regressione logaritmica |
| **Peter Brandt** | 120.000 $ entro settembre 2025; poi minimo il 4/10/2026 tra 40.000 e 50.000 $ | ✅ 120.000 $ superati · ❌ data del minimo sbagliata: il 28/11/2026 dice che per lui il ciclo di 4 anni è "out the window" | Figure grafiche, canale parabolico, power law, ciclo dell'halving |
| **Willy Woo** | Febbraio 2026: minimo del bear verso 45.000 $ (30.000 $ se la macro peggiora), fine del ribasso nel Q4 2026 o nel 2027 | 🟡 Livello vicino a dove siamo; la fine del ribasso è ancora da vedere | Flussi di capitale in entrata e in uscita (liquidità spot e futures), CVDD, prezzi di costo on-chain |
| **Glassnode (Checkmate e team)** | Nessun prezzo obiettivo: dicono in che "regime" è il mercato. A novembre 2025: "sotto Active Investors Mean e True Market Mean = conferma di un bear più profondo". Rottura sotto la True Market Mean a fine gennaio 2026 | ✅ Il regime ribassista indicato si è confermato per tutto il 2026 | Prezzi di costo: Short-Term Holder Cost Basis, Active Investors Mean, True Market Mean, Realized Price; perdite realizzate dagli holder di lungo periodo |
| **Ki Young Ju (CryptoQuant)** | Marzo 2025: "il bull è finito, 6–12 mesi di ribasso"; luglio 2025: "la teoria dei cicli è morta" | ❌ Due volte su due sbagliato: BTC salì a 123.000 $ dopo la prima, e il ciclo si ripeté dopo la seconda. Si è scusato pubblicamente | Indice PnL on-chain, flussi tra balene e piccoli investitori |
| **PlanB (stock-to-flow)** | 98.000 $ a novembre 2021, 100.000 $ a dicembre 2021 | ❌ Mancati; a giugno 2022 il prezzo è sceso sotto la banda minima del modello | Solo scarsità (offerta esistente / nuova offerta) |
| **Grandi società (VanEck, Bitwise, Standard Chartered…)** | Obiettivi 2025 tra 180.000 e 250.000 $ | ❌ Tutti sopra la realtà; VanEck 1 previsione giusta su 10, Bitwise 5 su 10 | ETF, adozione istituzionale, politica |

**Cosa insegna la tabella**

1. **Nessuno indovina i prezzi precisi con costanza.** Chi ha dato obiettivi di prezzo a lungo termine ha sbagliato quasi sempre.
2. **Chi ci ha preso di più ha detto "in che fase siamo", non "quanto varrà".** Glassnode, Cowen e Rekt hanno letto bene la fase (fine del rialzo, inizio del ribasso).
3. **Il tempo del ciclo ha funzionato per il massimo, non per il minimo.** Il massimo di ottobre 2025 è arrivato nella finestra storica; il minimo previsto a ottobre 2026 no. Va usato come contesto, non come orologio.
4. **Chi usava un solo parametro è caduto** (PlanB con la scarsità, Ki Young Ju con i flussi delle balene).
5. **Il campione è piccolo:** Bitcoin ha 3–4 cicli completi. Anche chi ci ha preso può averlo fatto in parte per fortuna.

---

## 2. Cosa dicono gli studi indipendenti

- **Prevedere i rendimenti di Bitcoin è difficile.** Uno studio su 141 variabili usate per prevedere Bitcoin (dati giornalieri 2014–aprile 2025) trova che 67 funzionano sui dati del passato, ma solo 29 danno un vantaggio su dati nuovi ad almeno un orizzonte, e solo 4 battono i modelli di confronto.
- **Stock-to-flow e legge di Metcalfe** spiegano il passato ma non prevedono su dati nuovi.
- **I prezzi di costo on-chain funzionano sui cicli lunghi.** Regole semplici su NUPL, MVRV Z-score e CVDD (dicembre 2013–aprile 2025, tre cicli) hanno reso più del comprare e tenere, senza usare dati del futuro. Attenzione: sono solo tre cicli.
- **Il rapporto tra prezzo e media mobile** prevede i rendimenti giornalieri anche su dati nuovi: è uno dei pochi segnali di breve periodo con prove accademiche.
- **Funding e posizioni con leva danno risultati misti.** Storicamente lunghi periodi di funding negativo sono stati seguiti da rialzi a 90 giorni; nel 2026 però il funding è rimasto negativo per mesi mentre il prezzo continuava a scendere. Un test su 197 casi trova che il funding estremo ha fatto più spesso da segnale di continuazione che di inversione.

---

## 3. I parametri che contano, per orizzonte

| Famiglia | Esempi | Orizzonte in cui serve | Prova | Nel simulatore oggi |
| --- | --- | --- | --- | --- |
| **Prezzi di costo on-chain** | Realized Price, Short-Term Holder Cost Basis, True Market Mean, MVRV, NUPL, CVDD | Settimane–mesi: in che fase siamo, zone di valore | Forte (Glassnode 2025–26, studio su 3 cicli) | Solo Realized Price e MVRV |
| **Medie mobili settimanali** | 20W SMA / 21W EMA, 50W, 200W, prezzo/media | Settimane–mesi: trend | Buona (studio prezzo/media, Cowen) | ❌ Mancano |
| **Tempo del ciclo** | Giorni dall'halving, durata dei bear passati (~1 anno) | Mesi: contesto | Giusta sul massimo 2025, sbagliata sul minimo 2026 | ❌ Manca |
| **Liquidità e flussi** | Flussi ETF, stablecoin, flussi di capitale | Giorni–settimane | Media | ✅ ETF e stablecoin |
| **Derivati** | Funding, posizioni aperte, liquidazioni, volatilità attesa (DVOL) | Ore–giorni: rischio di movimento, non direzione | Mista | ✅ Funding, OI, mappa liquidazioni, DVOL |
| **Macro** | Fed, inflazione, borsa USA, rendimenti a 10 anni | Settimane | Media; Woo avverte che il prossimo bear può nascere dalla macro | ✅ |
| **Modelli di scarsità** | Stock-to-flow | — | Smentiti | ❌ Bene così |

**Il punto principale:** i parametri che hanno funzionato lavorano su **settimane e mesi**. Il nostro report oggi punta soprattutto sulle **24 ore**, dove quasi nessun indicatore ha provato di funzionare. Per questo i risultati sembrano "raffazzonati": usiamo strumenti da mesi per previsioni da un giorno.

---

## 4. Strategia proposta per il simulatore

### A. Tre livelli separati, ognuno con i suoi indicatori

1. **Fase del mercato (aggiornata ogni settimana).**
   Prezzi di costo on-chain + medie settimanali + posizione nel ciclo.
   Uscita: una frase tipo "Mercato ribassista: prezzo sotto il prezzo medio pagato da tutti (52.900 $) e sotto la media di 200 settimane". Cambia di rado, ed è il dato più affidabile.
2. **Scenari a 7–30 giorni.**
   Fasce di prezzo dalla volatilità, spostate solo dagli indicatori che hanno superato la prova del punto C.
3. **Le prossime 24 ore.**
   Solo la fascia di movimento normale (dalla volatilità) e i segnali di rischio (leva, liquidazioni vicine, dati economici in arrivo). **Nessuna direzione**, finché un indicatore non dimostra di indovinarla meglio del caso.

### B. Parametri da aggiungere

- **Media di 200 settimane e di 50 settimane, banda 20W SMA / 21W EMA:** si calcolano dal prezzo che abbiamo già. Costo basso.
- **Short-Term Holder Cost Basis e True Market Mean:** sono i livelli guida di Glassnode. Serve una fonte gratuita con lo storico (da verificare: BGeometrics, Coin Metrics Community).
- **CVDD:** usata da Woo e nello studio sui cicli. Serve il Coin Days Destroyed (da verificare la fonte gratuita).
- **Giorni dall'halving e dal massimo del ciclo:** solo come contesto nel testo, mai come voto.

### C. Ogni indicatore deve meritarsi il posto

- Dati **del momento** (point-in-time): niente valori ricalcolati dopo.
- Prova **walk-forward**: si calibra sul passato e si verifica sui giorni successivi, mai sugli stessi.
- Confronto con tre modelli semplici: "domani come oggi", "sempre laterale", "a caso".
- Per le probabilità degli scenari uso il **Brier score** (misura quanto erano giuste le percentuali, non solo la direzione).
- Un indicatore che dopo un numero minimo di casi non batte i modelli semplici **scende a peso zero** e resta solo come informazione nel testo.

### D. Da togliere o ridimensionare

- **Obiettivi di prezzo precisi** e qualsiasi modello solo di scarsità.
- **Fascia "laterale" fissa a ±1%:** con una volatilità di circa il 3,5% al giorno è troppo stretta (vedi Punto 3). Va legata alla volatilità.
- **Funding e liquidazioni come segnale di direzione:** restano come segnale di rischio ("può muoversi forte"), non di direzione.

---

## 5. Ordine di lavoro proposto

1. Medie settimanali (200W, 50W, banda 20W/21W) e frase sulla fase del mercato. Nessuna nuova fonte di dati.
2. Fascia "laterale" legata alla volatilità e scorecard con Brier score sugli scenari già salvati.
3. Ricerca della fonte gratuita per STH Cost Basis, True Market Mean e CVDD, poi aggiunta al livello "fase".
4. Un indicatore si promuove solo se batte i modelli semplici nel test storico su dati tenuti da parte (intervalli d'incertezza a blocchi). Il periodo dal vivo serve a controllare qualità dei dati e coerenza con il test: dopo 30 giorni, a orizzonte 30 giorni, è maturata una sola previsione.

---

## Fonti

- [DL News, previsioni 2025 di Hayes, Lee, Saylor](https://www.dlnews.com/articles/markets/hayes-saylor-lee-bitcoin-2025/)
- [BlockBeats, revisione delle previsioni 2025 (VanEck, Bitwise)](https://en.theblockbeats.news/news/60436)
- [Swan, previsioni 2025 e massimo del 6/10/2025](https://www.swanbitcoin.com/economics/bitcoin-price-prediction/)
- [Rekt Capital, finestra 518–546 giorni](https://www.newsbtc.com/news/market-expert-predicts-when-bitcoin-price-will-reach-its-cycle-highs)
- [Alphractal, massimo 534 giorni dopo l'halving](https://finance.yahoo.com/markets/crypto/articles/bitcoin-price-bottom-benjamin-cowen-223000084.html)
- [Cowen, minimo base ottobre 2026](https://beincrypto.com/bitcoin-bear-market-bottom-benjamin-cowen-prediction)
- [Cowen, memo di luglio 2026, minimo vicino a 44.000 $](https://beincrypto.com/benjamin-cowen-memo-q4-bitcoin-bottom/)
- [Cowen, banda di supporto del bull market](https://rosetta.to/u/intothecryptoverse/bitcoin-bull-market-support-band-2026-01-05)
- [Brandt, minimo ottobre 2026 tra 40.000 e 50.000 $](https://www.kucoin.com/news/flash/peter-brandt-predicts-bitcoin-bottom-near-40-000-before-multiyear-rally)
- [Brandt, 28/11/2026: ciclo "out the window"](https://stocktwits.com/news-articles/markets/cryptocurrency/peter-brandt-says-btc-s-four-year-cycle-is-out-the-window-warns-a-slide-to-the-low-30-000s-would-be-the-doom-of-bitcoin/cNRR69rR9nE)
- [Woo, minimo base 45.000 $](https://www.mexc.com/news/815467)
- [Woo, CVDD](https://threadreaderapp.com/thread/1115730399479644160.html)
- [Glassnode, The Week On-chain 46/2025](https://t.me/s/glassnode/1432)
- [Glassnode, rottura sotto la True Market Mean](https://insights.glassnode.com/the-week-onchain-week-07-2026)
- [Glassnode, The Week On-chain 27/2026](https://research.glassnode.com/the-week-onchain-week-27-2026/)
- [Prezzo sotto il realized price il 3/12/2026](https://admiralmarkets.com/analytics/traders-blog/bitcoin-price-today-8-december-2026)
- [CoinGlass, prezzi giornalieri 2026](https://www.coinglass.com/currencies/BTC/historical-data/2026)
- [Ki Young Ju, "bull cycle is over"](https://cointelegraph.com/news/bitcoin-bull-run-over-cryptoquant-ceo-sparking-debate)
- [Ki Young Ju, scuse e "cycle theory is dead"](https://forklog.com/en/cryptoquant-ceo-acknowledges-bitcoin-cycle-theorys-obsolescence/)
- [PlanB, previsioni 2021 mancate](https://fxstreet.com/cryptocurrencies/news/bitcoin-stock-to-flow-model-invalidated-as-btc-closes-2021-below-100-000-202201010939)
- [Stock-to-flow sotto la banda minima, giugno 2022](https://fxstreet.com/amp/cryptocurrencies/news/vitalik-buterin-believes-bitcoin-stock-to-flow-model-is-false-for-this-reason-202206211146)
- [Studio su 141 variabili](https://www.researchgate.net/publication/396908181_A_Comprehensive_Look_at_Bitcoin_Return_Predictability)
- [Stock-to-flow e Metcalfe fuori campione (JRFM 2024)](https://doi.org/10.3390/jrfm17100443)
- [On-chain e cicli: NUPL, MVRV Z-score, CVDD](https://iris.unito.it/retrieve/8e104076-d79e-4df7-a1fe-1f86d7630c41/1-s2.0-S0275531926002138-main.pdf)
- [Prezzo/media mobile e rendimenti giornalieri](https://www.researchgate.net/publication/376601014_Blockchain_metrics_and_indicators_in_cryptocurrency_trading)
- [Funding negativo e rendimenti a 90 giorni (K33)](https://finance.yahoo.com/markets/crypto/articles/bitcoins-81k-rally-comes-amid-124816672.html)
- [Funding negativo per mesi nel 2026 (CryptoQuant)](https://cryptoquant.com/insights/quicktake/6a06d30b2fc53918a51244c4-The-Crowd-Is-Still-Paying-to-Be-Short-Thats-Historically-Bullish)
- [Test sul funding estremo come segnale contrario](https://askrubyai.github.io/blog/posts/2026-02-14-funding-rate-contrarian)
