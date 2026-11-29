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

## Grenzen – bitte ernst nehmen
- Märkte sind überwiegend effizient: Indikator-Vorteile sind klein und verschwinden. Das Modell zeigt oft „keine Vorhersagekraft" – das ist eine ehrliche Antwort.
- Mehr Faktoren ≠ bessere Signale: zusätzliche Faktoren können Rauschen addieren. Deshalb gibt es `python backtest.py BTCUSDT 3000 --compare` (Basis vs. Erweiterungen vs. +ATR) und `--model` (Modellgüte). **Entscheide anhand dieser Zahlen** und schalte per `.env` Bausteine ab, die nichts bringen (`USE_EXTRAS`, `USE_MODEL`, `USE_ATR_STOPS`).
- Fear&Greed, Funding, Orderbuch und BTC-Trend gibt es nicht historisch → sie sind im Backtest nicht enthalten und ihr Nutzen ist ungetestet.
- Nachrichten/Social Media wurden bewusst nicht aufgenommen: Stichwort-Auswertung ist verrauscht und leicht manipulierbar. Plötzliche Ereignisse (Hacks, Regulierung) kann kein Modell vorhersehen – dafür gibt es Stop-Loss.
- Keine Anlageberatung; Verluste bis zum Totalverlust sind möglich.
