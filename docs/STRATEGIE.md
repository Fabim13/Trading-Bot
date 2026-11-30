# Wie der Bot rechnet – und was er nicht kann

**Kein Programm kann Kurse exakt vorhersagen.** Der Bot schätzt *Wahrscheinlichkeiten* und *Schwankungsbreiten* und kauft nur, wenn viele unabhängige Hinweise zusammenpassen und die Rechnung nach Gebühren positiv ausfällt. Alle Zahlen sind Schätzungen, keine Zusagen.

## 0. Welche Coins?
Standard: automatisch die liquidesten USDT-Paare (Top 30 nach 24h-Volumen, ohne Stablecoins/Sondertoken). **Zweistufig:** Alle Coins bekommen eine schnelle Vorprüfung (Kerzen + Kern-Indikatoren, parallel); nur die aussichtsreichsten (Standard 8) werden tief analysiert – Zusatzdaten, Wahrscheinlichkeitsmodell, ATR-Stops. Die Vorschläge werden nach Erwartungswert und Score gereiht; die Positionsgröße richtet sich nach dem Risikoprofil.

## 1. Datenquellen (alle kostenlos, alle optional außer Kerzen)
| Daten | Quelle | Aussage |
|---|---|---|
| Kerzen (OHLCV), 24h-Ticker, Orderbuch | Binance Spot (öffentlich) | Kurs, Volumen, Kauf-/Verkaufsdruck |
| Funding-Rate | Binance Futures (öffentlich) | Überhitzung bei gehebelten Longs |
| Fear & Greed Index | alternative.me | Marktstimmung 0–100 |
| Höherer Zeitrahmen, Bitcoin-Trend | Binance Kerzen (4h) | Übergeordnete Richtung |
Fällt eine Quelle aus (Region, Netz), wird der Faktor einfach übersprungen – der Bot läuft weiter.

## 2. Score aus Faktoren (jeder mit ±1, RSI überkauft −2)
Trend (EMA9/21) · MACD-Momentum · RSI · Bollinger · **Volumen** (≥1,5× Durchschnitt, bestätigt Richtung) · **Trendstärke ADX** (>25) · **Übergeordneter Trend** (4h über EMA50) · **Bitcoin-Trend** (fällt BTC → keine Alt-Käufe) · **Stimmung** (extreme Angst bei langfristigem Aufwärtstrend = Chance; extreme Gier = Überhitzung) · **Funding** · **Orderbuch** (Kauf-/Verkaufsdruck ±1 %). Kauf ab Score ≥ 3, nur über EMA200, nie bei RSI > 70.

## 3. Schwankungsbasierte Stops (ATR)
Stop = 2,5 × ATR (zwischen 1 % und 5 %), Ziel = 2 × Stop, Trailing = 0,7 × Stop. Volatile Coins bekommen weitere Stops – und wegen der risikobasierten Größe (max. ~1 % des Budgets Verlust pro Trade) automatisch **kleinere Positionen**. Der Wächter zieht Stops nur nach, lockert sie nie.

## 4. Wahrscheinlichkeitsmodell
Für jeden Coin lernt eine logistische Regression (nur numpy) aus bis zu ~1500 Kerzen Historie: *„Wie wahrscheinlich erreicht der Kurs das Ziel, bevor der Stop greift (innerhalb von 24 Kerzen)?"* (Triple-Barrier-Labeling; bei Gleichzeitigkeit gewinnt der Stop, Zeitablauf zählt als Verlust – konservativ).
- Features: Renditen (1/6/24 Kerzen), RSI, EMA-Abstände, MACD, Bollinger-Lage, ATR, Volumen, ADX.
- **Selbstprüfung (Walk-Forward):** Training auf den ältesten 70 %, Test auf den neuesten 30 %. Nur bei AUC ≥ 0,54 *und* spürbar besserer Trefferquote der Top-25-%-Signale gilt das Modell als „nützlich". Sonst wird es **ignoriert** und nur zur Info angezeigt.
- Ausgabe: Chance „Ziel vor Stop", **Erwartungswert pro Trade** (nach Gebühren) – ist er negativ, wird nicht gekauft.
- Neu-Training alle 6 Stunden pro Coin.

## 5. Prognose-Spanne
Aus der Schwankung der letzten 100 Kerzen: Bereich, in dem der Kurs mit ~68 % Wahrscheinlichkeit nach 24 Kerzen liegt (1σ). Das ist eine Unsicherheitsangabe, **keine Kursprognose** mit Richtung.

## 6. Halte-Check: Lohnt es sich, den Coin zu halten?
Eigene Bewertung für **deine Bestände** (und als „Langfrist-Check“ für Kaufkandidaten), unabhängig vom Kurzfrist-Signal. Datenbasis: 400 Tageskerzen.
| Faktor | Punkte |
|---|---|
| Kurs über/unter 200-Tage-Durchschnitt | +1 / −1 |
| Kurs über/unter 50-Tage-Durchschnitt | +1 / −1 |
| 30-Tage-Rendite (> +5 % / < −10 %) | +1 / −1 |
| 90-Tage-Rendite (> +10 % / < −15 %) | +1 / −1 |
| Stärke vs. Bitcoin über 90 Tage (> +5 / < −10 Prozentpunkte) | +1 / −1 |
| Mehr als 50 % unter dem Jahreshoch | −1 |
| Handelsvolumen 30 Tage vs. 90 Tage (< 50 % / > 130 %) | −1 / +1 |
| Kurzfrist-Trend (EMA9/21) und – falls nützlich – Modell-Erwartungswert | ±1 |
Urteil: ≥ 3 *Halten lohnt sich* · 1–2 *Eher halten* · −1…0 *Neutral – beobachten* · ≤ −2 *Eher verkaufen*. Zusätzlich werden 30/90-Tage-Rendite, Abstand zum Hoch und Schwankung angezeigt. Das Urteil verkauft nichts automatisch; ein „Eher verkaufen“ bei einer sonst gehaltenen Position erscheint als Warnhinweis.
Grenzen: Trendfolge funktioniert in Trendphasen, nicht an Wendepunkten; ein starker 90-Tage-Lauf kann bereits „eingepreist“ sein. Es ist eine Einschätzung aus der Vergangenheit.

## 7. Weitere Auswertungen (aus Recherche, Stand Nov 2026)
Gezielt gesucht wurde nach Signalen, für die es Belege gibt **und** die sich kostenlos und – wenn möglich – an der Vergangenheit prüfen lassen.

| Auswertung | Beleg / Begründung | Umsetzung |
|---|---|---|
| **Mehr-Zeitraum-Trend** (Zeitreihen-Momentum über 5 EMA-Horizonte) | Studie zu Krypto-Momentum: Zeitreihen-Momentum schlägt das Ranking der Coins untereinander risikoadjustiert; Querschnitts-Momentum hat deutlich höhere Drawdowns | Faktor „Mehr-Zeitraum-Trend“ (±1) – im Backtest prüfbar |
| **Kaufdruck (Taker-Anteil)** | Aggressive Käufer vs. Verkäufer ist ein direktes Orderfluss-Signal; steckt bereits in Binance-Kerzen | Faktor „Kaufdruck“ (±1) + Modell-Feature – im Backtest prüfbar |
| **Volatilitäts-Regime** | Momentum-Strategien leiden unter Crashs in unruhigen Phasen | Faktor „Volatilitätsregime“ (−1 in den obersten 10 % der Schwankung) – prüfbar |
| **Marktbreite** | Der Markt-Faktor sagt Krypto-Renditen voraus (empirische Asset-Pricing-Studie); Breite = Anteil der Coins über EMA50 | Faktor „Marktbreite“ (±1), aus den geprüften Coins berechnet |
| **Signal-Historie je Coin** | Statt nur zu behaupten: „So oft hat genau dieses Signal bei diesem Coin das Ziel vor dem Stop erreicht" (Triple-Barrier, unabhängige Signale gezählt) | Karte zeigt Trefferquote vs. Basisrate und Anzahl unabhängiger Signale |
| **Perpetual-Basis, Open-Interest-Änderung** | In Marktanalysen als Überhitzungs-Indikatoren genannt (neben Funding) | **Nur Information (0 Punkte)**: Binance liefert Open Interest, Long/Short- und Taker-Futures-Daten nur für die letzten 30 Tage → nicht an der Vergangenheit testbar |
| **Deflated Sharpe Ratio / Faktor-Test** | Wer viele Varianten testet und die beste wählt, überschätzt ihren Vorteil (Bailey & López de Prado) | `backtest.py --compare` und `--ablation` zeigen den DSR (≥ 0,95 = belastbar) und was passiert, wenn ein Faktor fehlt |

**Bewusst nicht umgesetzt:**
- **On-Chain-Kennzahlen** (MVRV, aktive/neue Adressen): In einer ML-Studie die wichtigsten Prädiktoren – aber nur über kostenpflichtige oder eingeschränkte Datenanbieter verfügbar und nicht für alle Coins.
- **Stablecoin-Zuflüsse, Optionen-Skew, Börsen-Volumenbreite:** nicht über die freie Binance-API verfügbar bzw. nicht historisch testbar.
- **Querschnitts-Momentum-Ranking:** laut Studie riskanter (hohe Korrelation der Coins, große Drawdowns).
- **Nachrichten/Social Media:** verrauscht, manipulierbar.

**Langfrist-Modus:** Ist die Kaufgebühr (Kauf + Verkauf) mindestens 80 % des kurzfristigen Ziels, gelten Kurzfrist-Signale nicht mehr als Kaufgrund. Käufe kommen dann nur noch mit „Halten lohnt sich“ und werden mit weitem Stop (15 %) und eigenem Risikobudget (Standard 3 % des Budgets ⇒ bei 100 € Budget und 15 % Stop ca. 20 €) dimensioniert; der Wächter nutzt für sie weite, bei Gewinn nachgezogene Stops und verkauft nicht nach Kurzfrist-Signalen.

**Wichtig – Auto-Verkauf:** Der Wächter verkauft automatisch **nur nach den bewährten Kern-Signalen** (Trend, MACD, RSI, Bollinger) sowie Stop/Ziel. Die neuen Zusatzfaktoren sind beratend und beeinflussen nur Kaufvorschläge und Anzeige.

### So prüfst du, ob die Zusatzfaktoren wirklich helfen
```bash
python backtest.py BTCUSDT 3000 --compare     # Basis vs. Erweiterungen vs. +ATR  (mit DSR)
python backtest.py BTCUSDT 3000 --ablation    # Ergebnis ohne jeweils einen Faktor
python backtest.py ALL 3000 --ablation        # dasselbe für die 10 liquidesten Coins
python backtest.py ETHUSDT 3000 --signals     # Trefferquote des Kern-Signals bei diesem Coin
python backtest.py SOLUSDT 3000 --model       # Modellgüte (Walk-Forward)
```
Faktoren, die ohne sie bessere Ergebnisse liefern, trägst du in `.env` unter `DISABLED_FACTORS=Kaufdruck,Volumen` ein.
Mit vielen getesteten Varianten steigt die Gefahr, ein Zufallsergebnis zu „entdecken" – deshalb zählt der DSR und nicht die höchste Rendite. Weniger als 30 Trades = kein belastbares Urteil.

## 8. Ergebnis an ECHTEN Daten (Nov 2026) – ehrlich
Auswertung mit `scripts/real_eval.py` an echten Binance-Kerzen (1 h, je 3000 Kerzen ≈ 125 Tage; BTC, ETH, ZEC, SOL, XRP, BNB – mehr Coins erreichten das Mindestvolumen nicht), Gebühr 0,1 % je Seite:

| Variante | Trades | Trefferquote | Ø je Trade | Σ Rendite | Deflated Sharpe |
|---|---|---|---|---|---|
| Basis (nur Kern-Indikatoren) | **0** | – | – | 0 % | – |
| + Erweiterungen | 574 | 41,5 % | −0,21 % | −3,0 % | 0,00 |
| + Erweiterungen + ATR-Stops | 396 | 39,9 % | −0,18 % | −1,8 % | 0,01 |
| Buy & Hold (zum Vergleich) | – | – | – | +14,1 % (Summe) | – |

- **Kein nachweisbarer Vorteil.** Die Basis-Strategie löste in 125 Tagen nie ein Signal aus. Die Erweiterungen handeln oft, aber ohne Gewinn: vor Gebühren etwa ±0, nach 0,2 % Gebühren leicht negativ. Der Deflated Sharpe (0,00 – 0,01) liegt weit unter der Belastbarkeitsgrenze von 0,95.
- **Mit deiner Apple-Pay-Gebühr (≈ 2,1 % Kauf + Verkauf) wären diese Trades klar verlustreich** (Ø ca. −2,1 % je Trade).
- **Das Wahrscheinlichkeitsmodell** hatte im Schnitt AUC 0,576 und war nur bei 2 von 6 Coins nützlich – knapp über Zufall.
- **Einschränkungen:** nur ~125 Tage eines **fallenden Marktes** (Buy & Hold meist negativ), 6 Coins; Fear & Greed, Funding, BTC-Trend und Marktbreite fehlen historisch im Backtest (im Live-Betrieb sperren BTC-Trend und Stimmung zusätzlich Käufe, es würde also noch seltener gehandelt).
- **Schluss:** Die kurzfristigen Signale sind **nicht als gewinnbringend belegt**. Nutze die Vorschläge nicht als Handelsempfehlung. Verlässlicher als jeder Backtest ist die **Vorschlags-Bilanz** der App (echte Vorschläge, echte Kurse) – erst bei ca. 30 bewerteten Vorschlägen mit positivem Durchschnitt nach Gebühren wäre ein Vorteil plausibel.

## 9. Langfrist-Modus – Ergebnis an ECHTEN Daten (Nov 2026)

Auswertung: 50 Coins, bis zu 5 Jahre Tageskerzen (Binance), 3943 Beobachtungen (Coin × Stichtag, alle 14 Tage), ohne Gebühren. Skript: `scripts/real_eval_longterm.py`.

| Frage | Ergebnis |
|---|---|
| Trend-Score → spätere Rendite? | Kein Vorhersagewert (Score ≥ 3: Ø 90 T +5,5 %, Median −9,6 %; Score ≤ −2: Ø +6,4 %). Deshalb heißt es „Trend-Lage“, nicht „Halte-Check“. |
| Momentum / EMA200 des Coins? | Kein stabiler Zusammenhang. |
| Notfall-Stop beim Halten (180 T) | Enge Stops (15 %: 99 % ausgestoppt, Ø +3,9 %) schaden; **50 %** ist günstige Absicherung (Ø +13,0 % vs. +11,6 % ohne Stop, schlechtester −69 % statt −87 %). |
| Typischer Rückgang innerhalb von 180 T | Ø −48 %, schlimmster −88 %. |
| Fear & Greed | Einziges klares Signal: Extreme Gier (>75): Ø 90 T −19,8 %, nur 17 % im Plus. → Gier-Sperre. |
| Median | Median-Coin verliert über 90–180 T (−7,7 % / −10 %); Durchschnitt wird von wenigen Gewinnern getragen. Das Universum hat Überlebensverzerrung (nur heutige Top-Coins). |

Folgerung für das Design: Qualitätsfilter (Alter, Marktbedeutung, kein Absturz) statt Trend-Prognose; weiter 50-%-Stop; Gier-Sperre; Kauf in Raten; ehrliche Anzeige von typischem/schlimmstem Rückgang. Kein Gewinnversprechen.

Zusatz-Test Kurzfrist (6 Coins, 1 h, 3000 Kerzen): nach Gebühren −3,0 % (mit ATR −1,8 %) gegenüber Buy&Hold +14,1 %; Kern-Signal-Trefferquote 0 % vs. Basisrate 9,8 %.

### 9a. Prüfung des Qualitätsfilters selbst (Nov 2026)

Walk-forward-Test von `assess()` (Skript `scripts/real_eval_filter.py`): 50 Coins, Tageskerzen, 78 Stichtage (Juni 2023 – Mai 2026), 3531 Beobachtungen, nur Daten bis zum Stichtag, Volumen-Rang aus dem damaligen 30-Tage-Volumen, ohne Gebühren.

| Gruppe | Ø 180 T | Median 180 T | im Plus | Ø Tiefpunkt in 180 T |
|---|---|---|---|---|
| Geeignet (Robustheit ≥ 70) | +21,7 % | −6,8 % | 45 % | −31 % |
| Nicht geeignet | +1,7 % | −25,2 % | 32 % | −44 % |
| Alle | +15,0 % | −13,4 % | 41 % | −36 % |

- Am selben Stichtag lag die Auswahl im Schnitt **+3,1 Prozentpunkte** über allen Coins und war an **76 % der Stichtage besser**; der tiefste Rückgang war im Schnitt 3,9 PP geringer.
- Je Jahr: 2024 (+14 % vs. −0,4 %), 2025 (−11 % vs. −28 %) und 2026 (+5 % vs. −4 %) war die Auswahl besser; **2023 schlechter** (+105 % vs. +163 %: junge Coins liefen im Aufschwung davon).
- Der Filter wirkt vor allem über den **Marktrang** (Rang 1–10: Median +1,6 %; Rang 31–60: Median −20 %).

**Einordnung:** Der Filter senkt Risiko (weniger Totalverluste, weniger tiefe Rückgänge), er sagt aber keine Rendite voraus. Auch „Geeignet“ hatte einen **negativen Median** (−6,8 % nach 180 Tagen, nur 45 % im Plus); der Durchschnitt wird von wenigen Gewinnern getragen. Grenzen: Überlebens-Verzerrung (Universum = heute liquide Coins), nur ein Marktzyklus (3 Jahre), stark überlappende 180-Tage-Fenster (effektiv wenige unabhängige Beobachtungen), keine Gebühren.

### 9b. Gegenprobe OHNE Überlebens-Verzerrung (Nov 2026)

Skript `scripts/real_eval_survivor.py`: **582 Coins**, davon **214 inzwischen von Binance entfernte** (Kursreihe endet vor dem Ende; Binance führt entfernte Paare weiter in der Ticker-Liste, sie werden deshalb an der Kursreihe erkannt). Stichtage alle 14 Tage von Juni 2020 bis Sept. 2026 (166 Stichtage, 22 855 Beobachtungen; **inkl. Bullenmarkt 2021 und Absturz 2022**), Volumen-Rang aus dem damaligen 30-Tage-Volumen, ohne Gebühren. Endet ein Coin im Fenster, zählt der letzte Kurs als Ausstieg (eher optimistisch). Mittelwerte sind bei Kursen > +300 % gekappt, weil einzelne Kleinst-Coins (+3000 %) sie sonst verzerren; der **Median** ist die verlässlichere Zahl.

| Gruppe (nach 180 Tagen) | Median | im Plus | < −50 % | Ø Tiefpunkt |
|---|---|---|---|---|
| Geeignet (Robustheit ≥ 70) | −12,3 % | 41 % | 20 % | −36 % |
| Nicht geeignet | −27,1 % | 32 % | 29 % | −45 % |
| Alle | −24,6 % | 34 % | 28 % | −43 % |

- Am selben Stichtag war die Auswahl im Median **+9,8 Prozentpunkte** besser als alle Coins und an **81 % der Stichtage** besser; der tiefste Rückgang war im Schnitt **8,2 PP** geringer. Das bestätigt das Ergebnis aus 9a bei breiterem Universum, mehr Zyklen und ohne Überlebens-Verzerrung.
- Nach Jahren war die Auswahl in 2022–2026 durchweg besser (Median je Jahr 3–20 PP), **2021 beim gekappten Mittelwert schlechter** (−8,8 % vs. +3,9 %: junge Coins liefen im Rausch voraus).
- **Der Filter schützt nicht vor allem:** Von allen Beobachtungen, die später im Delisting endeten, waren **15 % als „Geeignet“ eingestuft** (Ø −11 % bis zum Delisting). Etablierte Coins können also ebenfalls entfernt werden bzw. stark fallen – deshalb bleiben der Notfall-Stop und die Nachrichten-Sperre.
- Auch „Geeignet“ hatte einen **negativen Median** (−12,3 %) und nur 41 % im Plus: Der Filter reduziert Verlust-Risiko, er macht den Kauf nicht zu einer Gewinnwette. Der Rang bleibt der wichtigste Faktor (Rang 1–10: Median −3,4 %, Rang 61–150: −28,1 %).
- Verbleibende Grenzen: Delisting-Ausstiegspreise sind unbekannt (hier der letzte Kurs), Gebühren fehlen, die 180-Tage-Fenster überlappen stark.

## 10. Nachrichten (Warnschicht)

Quellen: Binance-Ankündigungen (Delisting, Monitoring-Tag; amtlich, deshalb Kaufsperre) und RSS von Cointelegraph/CoinDesk (Schlagwörter: Hack, Exploit, Klage, Insolvenz, Auszahlungsstopp, Ausfall; höchstens Hinweis). Entfernte Handelspaare ohne USDT-Paar (z. B. HBAR/BNB) sind nur ein Hinweis; Futures-/Margin-Meldungen werden ignoriert; aus dem Monitoring-Tag entfernte Coins nicht mehr gewarnt.

Bewusst **nicht** im Score: Es gibt keine historischen, zeitgestempelten Nachrichten, um einen Vorhersagewert zu prüfen, und Schlagwort-Stimmung ist ungenau. Nachrichten dienen nur dazu, seltene harte Risiken nicht zu übersehen. Bekannte Grenze: Der Coin-Treffer arbeitet mit Ticker (GROSS, ab 3 Zeichen) und Namen großer Coins; Fehlalarme (z. B. Hack bei einer Plattform, die den Coin nur erwähnt) sind möglich.

## Grenzen – bitte ernst nehmen
- Märkte sind überwiegend effizient: Indikator-Vorteile sind klein und verschwinden. Das Modell zeigt oft „keine Vorhersagekraft" – das ist eine ehrliche Antwort.
- Mehr Faktoren ≠ bessere Signale: zusätzliche Faktoren können Rauschen addieren. Deshalb gibt es `python backtest.py BTCUSDT 3000 --compare` (Basis vs. Erweiterungen vs. +ATR) und `--model` (Modellgüte). **Entscheide anhand dieser Zahlen** und schalte per `.env` Bausteine ab, die nichts bringen (`USE_EXTRAS`, `USE_MODEL`, `USE_ATR_STOPS`).
- Fear&Greed, Funding, Orderbuch und BTC-Trend gibt es nicht historisch → sie sind im Backtest nicht enthalten und ihr Nutzen ist ungetestet.
- Nachrichten/Social Media wurden bewusst nicht aufgenommen: Stichwort-Auswertung ist verrauscht und leicht manipulierbar. Plötzliche Ereignisse (Hacks, Regulierung) kann kein Modell vorhersehen – dafür gibt es Stop-Loss.
- Keine Anlageberatung; Verluste bis zum Totalverlust sind möglich.
