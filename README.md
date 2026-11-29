# Krypto-Trading-Bot für Binance (Spot)

Holt pro Coin Marktdaten (Kerzen + 24h-Ticker), bewertet sie mit EMA, MACD, RSI und Bollinger-Bändern und kauft/verkauft automatisch.

## Ablauf pro Coin
1. Kerzen + 24h-Statistik (Preis, Volumen, Änderung) von Binance laden
2. Score berechnen → `BUY` / `SELL` / `HOLD` (kein Kauf bei Abwärtstrend oder zu wenig Volumen)
3. Offene Position: Stop-Loss, Take-Profit, Trailing-Stop oder Verkaufssignal
4. Kauf mit fixem USDT-Betrag, max. `MAX_OPEN_POSITIONS` gleichzeitig; Zustand in `data/state.json`

## Start
```bash
pip install -r requirements.txt
cp .env.example .env     # anpassen
python main.py
pytest                   # Tests
```

## Betrieb bei nur gelegentlich laufendem PC
Der Bot ist dafür ausgelegt, dass der PC nur ein paar Mal pro Woche an ist:

| Problem | Lösung |
|---|---|
| Stop-Loss/Take-Profit greifen nicht, wenn der PC aus ist | **Live/Testnet:** Nach jedem Kauf wird ein OCO-Auftrag (SL + TP) direkt bei Binance hinterlegt. Der Stop wird bei jedem Lauf nachgezogen. Schlägt das fehl, wird sofort wieder verkauft (nie ungeschützt). |
| Was ist in der Offline-Zeit passiert? | **Beim Start** (`reconcile`) wird mit Binance abgeglichen: ausgeführte SL/TP werden verbucht, stornierte Aufträge neu gesetzt. **Paper:** verpasste Kerzen werden nachgespielt. |
| Zustand geht verloren | `data/state.json` (atomar geschrieben): Positionen, Tagesstand, Cooldowns, OCO-IDs |
| Zeitplan statt Dauerbetrieb | `python main.py --once` = Abgleich + ein Durchlauf, dann Ende (z. B. Windows-Aufgabenplanung / cron) |
| Kerzenintervall | `INTERVAL=1h` oder `4h` passt zu seltenem Laufen besser als 15m |

Wichtig: Trailing-Stops lassen sich bei ausgeschaltetem PC nicht nachziehen – dann gilt der zuletzt hinterlegte Stop. Das Risiko pro Position ist damit auf `STOP_LOSS_PCT` begrenzt (Gap-Risiko bei Crash bleibt).

## Backtest
```bash
python backtest.py BTCUSDT 3000   # 3000 Kerzen historisch testen
```
Zeigt Trades, Trefferquote, Rendite vs. Buy&Hold und Max-Drawdown. Vergleich mit Freqtrade, Hummingbot & Co.: siehe [docs/VERGLEICH.md](docs/VERGLEICH.md).

## Schutzmechanismen
- Tagesverlust-Limit (`MAX_DAILY_LOSS_PCT`) → keine neuen Käufe mehr
- Notbremse: Datei `data/STOP` anlegen
- Cooldown nach Verkauf, Blacklist, Stop-Loss/Take-Profit/Trailing
- Optional Telegram-Meldungen, CSV-Journal `data/trades.csv`

## Modi (Sicherheit zuerst!)
| DRY_RUN | USE_TESTNET | Wirkung |
|---|---|---|
| true | – | Paper-Trading: echte Marktdaten, simulierte Orders (Standard) |
| false | true | Echte Orders auf dem Binance Spot Testnet |
| false | false | **Live mit echtem Geld** (Bestätigung per `JA`) |

Empfehlung: erst Paper → Testnet → dann Live mit kleinem Betrag. API-Key nur mit Spot-Trading-Recht, **ohne Withdrawal**, mit IP-Whitelist.

## Hinweis
Keine Anlageberatung. Die Strategie ist ein einfaches Grundgerüst und garantiert keine Gewinne; Verluste bis zum Totalverlust sind möglich. Vor Live-Betrieb unbedingt Backtests/Langzeit-Paper-Tests durchführen.
