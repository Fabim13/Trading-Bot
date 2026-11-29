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
