# Krypto-Trading-Bot für Binance (Spot)

## Empfohlen: Berater-Modus (du kaufst selbst)
Der Berater prüft den Markt und sagt dir, **was du kaufen könntest** – inklusive Betrag, Limit-Preis, Stop-Loss und Take-Profit. Er sendet **keine Orders** und braucht **keinen API-Key**.
```bash
python advise.py                                  # Markt prüfen -> Vorschläge
python advise.py --bought BTCUSDT 65000 0.0003    # nach deinem Kauf eintragen
python advise.py                                  # zeigt nun auch: HALTEN / VERKAUFEN + Stop nachziehen
python advise.py --sold BTCUSDT                   # nach Verkauf austragen
python advise.py --notify                         # Bericht zusätzlich per Telegram
```
Beim nächsten Lauf bewertet er deine eingetragenen Positionen (auch die Zeit, in der der PC aus war: wurde Stop-Loss/Take-Profit zwischenzeitlich erreicht?). Setze Stop-Loss und Take-Profit als OCO-Order direkt in der Binance-App – das schützt dich auch bei ausgeschaltetem PC. Alle Risiko-Limits (Budget, Positionsgröße, Max. Positionen, EMA200-Filter) gelten auch für die Vorschläge.

**Bestände automatisch lesen:** Trage in `.env` einen Binance-API-Key **nur mit Leserechten** ein (Binance → API-Verwaltung → nur „Lesen aktivieren“, kein Handel, keine Auszahlung, am besten IP-Whitelist). Dann liest `advise.py` deine Coins selbst, berechnet den durchschnittlichen Einkaufspreis aus deiner Trade-Historie und kennt dein freies USDT (Vorschläge übersteigen es nie). Ohne Key nutzt er die manuelle Liste (`--bought`). Der Berater warnt, falls der Key Auszahlungen erlauben würde.
- Staub (< `MIN_HOLDING_USDT`) und Stablecoins werden ignoriert.
- Langzeit-Bestände, zu denen du keine Verkaufstipps willst: `IGNORE_ASSETS=BTC,ETH` setzen.
- Coins aus Binance Earn (z. B. `LDBTC`) und Coins ohne USDT-Paar werden nicht erfasst. Ist der Einkaufspreis unbekannt (Einzahlung), wird der aktuelle Kurs als Einstieg angenommen – der Bericht weist darauf hin.

Der automatische Handels-Bot (`main.py`) bleibt optional erhalten, ist aber nicht nötig.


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

## Minimal-Risiko-Profil (Standard)
Ausgelegt für kleine Beträge (Beispiel 100 USDT). Alle Werte stehen in `.env`:

| Schutz | Standard | Wirkung |
|---|---|---|
| `MAX_CAPITAL_USDT` | 100 | Harte Obergrenze – auch bei mehr Guthaben auf dem Konto setzt der Bot nie mehr ein |
| `RISK_PER_TRADE_PCT` | 1 % | Positionsgröße so, dass ein Stop-Loss nur ~1 % des Kapitals kostet (Größe = Risiko ÷ Stop-Abstand) |
| `MAX_POSITION_PCT` / `TRADE_USDT` | 30 % / 25 | Max. Anteil bzw. absoluter Betrag pro Kauf |
| `MAX_EXPOSURE_PCT` | 60 % | Mindestens 40 % bleiben immer in USDT |
| `MAX_OPEN_POSITIONS` | 2 | Nie mehr als 2 Coins gleichzeitig |
| Stop-Loss / Take-Profit / Trailing | 1,5 % / 3 % / 1 % | Enge Verlustbegrenzung, Chance-Risiko 2:1 |
| `MAX_DAILY_LOSS_PCT` | 2 % | Danach keine neuen Käufe bis morgen |
| `MAX_DRAWDOWN_PCT` | 10 % | **Dauer-Notstopp** ab Höchststand; bleibt auch nach Neustart gesperrt bis `python main.py --reset-lock` |
| `MAX_CONSECUTIVE_LOSSES` | 3 | 3 Verluste in Folge → 24 h Pause |
| `MIN_BUY_SCORE` + EMA200-Filter | 3 | Nur starke Signale, nie Käufe im großen Abwärtstrend |
| Nur BTC/ETH, hohes Mindestvolumen | – | Nur hochliquide Coins (geringeres Slippage-/Manipulationsrisiko) |
| API-Key-Prüfung | an | Live-Start wird verweigert, wenn der Key Auszahlungen erlaubt |

Bei 100 USDT ist der maximale Verlust pro Trade etwa 0,4–1 USDT, der Notstopp greift bei ca. −10 USDT. Binance verlangt je Order ca. 5 USDT Minimum – bei sehr kleinem Kapital kann der Bot Käufe daher auslassen.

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
