# Krypto-Assistent für Binance (Spot)

**Du kaufst selbst** (z. B. per Apple Pay direkt bei Binance), der Bot gibt Vorschläge und kümmert sich um Verkauf/Absicherung. **Der Bot kann nicht kaufen** – im Code existiert keine Kauf-Funktion (ein Test stellt das sicher). Auf dem Binance-Konto muss kein Guthaben liegen.

| Teil | Befehl | Aufgabe | API-Key |
|---|---|---|---|
| **Berater** | `python advise.py` | Markt prüfen → Kaufvorschläge (Betrag in EUR/USDT, Max-Preis, Stop-Loss, Take-Profit, Gründe); bewertet deine Bestände | optional, nur *Lesen* |
| **Wächter** | `python main.py` | Sichert deine Coins mit Stop-Loss + Take-Profit (OCO) bei Binance, zieht Stop nach, **verkauft** bei Verkaufssignal | *Lesen + Spot-Handel*, nie Auszahlung |
| Backtest | `python backtest.py BTCUSDT` | Strategie an historischen Daten testen | keiner |

## Wie die Signale entstehen
Technische Indikatoren (EMA, MACD, RSI, Bollinger) **plus** Volumen, Trendstärke (ADX), übergeordneter Trend, Bitcoin-Trend, Fear&Greed, Funding-Rate und Orderbuch, ATR-basierte Stops und ein selbstprüfendes Wahrscheinlichkeitsmodell. Jeder Faktor ist im Dashboard unter „Warum?“ aufgeschlüsselt. Details und Grenzen: [docs/STRATEGIE.md](docs/STRATEGIE.md). Prüfen, ob die Erweiterungen wirklich helfen: `python backtest.py BTCUSDT 3000 --compare` und `--model`.

## Windows-Programm (empfohlen)
`KryptoAssistent.exe` per Doppelklick: eigenes Fenster, Dashboard **lädt sich selbst neu**, Wächter läuft mit – siehe [docs/WINDOWS_APP.md](docs/WINDOWS_APP.md). Unter Linux/Mac: `python app.py`.

## Dashboard
`python advise.py --open` erzeugt `data/dashboard.html` und öffnet es im Browser (läuft offline, Hell-/Dunkelmodus, handytauglich): Kennzahlen (Positionswert, offener/realisierter Gewinn, Budget-Nutzung), **Kaufvorschläge als Karten** mit Mini-Chart und Stop-/Ziel-Balken, **deine Positionen** (HALTEN/VERKAUFEN, ob der Stop bei Binance aktiv ist), Markt-Übersicht und die letzten Wächter-Trades. Ansicht mit Beispieldaten: [docs/dashboard_demo.html](docs/dashboard_demo.html) (im Browser öffnen).

## Ablauf
1. `python advise.py` → Vorschlag, z. B. „ETH: ca. 25 USDT (≈ 21 EUR), nur kaufen, solange Kurs ≤ …, Stop …, Ziel …“.
2. **Du entscheidest** und kaufst per Apple Pay in der Binance-App.
3. Der Wächter erkennt den neuen Bestand **automatisch** (Bestände + durchschnittlicher Einkaufspreis werden aus deinem Konto gelesen) und legt sofort Stop-Loss + Take-Profit bei Binance an – das wirkt auch bei **ausgeschaltetem PC**.
4. Bei jedem Lauf wird der Stop nachgezogen; wird das Verkaufssignal aktiv, verkauft der Bot per Marktorder (abschaltbar: `AUTO_SELL_ON_SIGNAL=false`).
5. Hast du manuell verkauft, erkennt er das und räumt seinen Schutz-Auftrag auf.

## Start
```bash
pip install -r requirements.txt
cp .env.example .env      # Key + Budget eintragen
python advise.py          # Vorschläge
python main.py --once     # Wächter einmal (DRY_RUN=true: zeigt nur, was er tun würde)
```
Automatisch starten (Windows/Linux): siehe [docs/AUTOSTART.md](docs/AUTOSTART.md).

Wächter scharf schalten: erst nach einer Testphase `DRY_RUN=false` (Bestätigung per `JA`). `--once` eignet sich für Windows-Aufgabenplanung/cron, wenn der PC nur gelegentlich läuft.

## Sicherheit
- Kein Kauf-Code; Auszahlungs-Key wird abgelehnt (der Bot prüft das selbst); `DRY_RUN` standardmäßig an.
- Notbremse: Datei `data/STOP` anlegen → Wächter pausiert.
- `IGNORE_ASSETS=BTC,ETH` → Langzeit-Bestände werden nie angefasst (keine Tipps, kein Verkauf).
- Staub (< `MIN_HOLDING_USDT`), Stablecoins, Earn-Coins (`LD…`) und Coins ohne USDT-Paar werden ignoriert.
- Liegt eine alte Position schon unter dem Stop-Niveau, wird kein Sofort-Verkauf ausgelöst, sondern ein Notfall-Stop (−1,5 % vom aktuellen Kurs) gesetzt und du bekommst einen Hinweis.
- Sind Coins schon in eigenen Binance-Orders gebunden, kann der Wächter keinen OCO setzen und meldet das.

## Minimal-Risiko-Regeln der Vorschläge
Budget (`BUDGET_EUR`), max. 1 % Risiko pro Trade (Größe = Risiko ÷ Stop-Abstand), max. 30 % pro Position, max. 60 % investiert, max. 2 Positionen, nur BTC/ETH mit hohem Volumen, nur starke Signale (Score ≥ 3) und nur über EMA200. Strategie: EMA9/21, MACD, RSI, Bollinger.

Vergleich mit Freqtrade, Hummingbot & Co.: [docs/VERGLEICH.md](docs/VERGLEICH.md).

## Hinweis
Keine Anlageberatung. Die Strategie garantiert keine Gewinne; Verluste sind möglich. Vor dem Scharfschalten Backtest und Testphase im `DRY_RUN`.
