# Krypto-Assistent für Binance (Windows-Programm mit eigener Oberfläche)

Prüft viele Coins (standardmäßig die 30 liquidesten, nicht nur Bitcoin), schlägt dir **Käufe** vor und kümmert sich optional um **Verkauf/Absicherung** deiner Bestände. **Du kaufst immer selbst** (z. B. per Apple Pay) – im Code gibt es keine Kauf-Funktion (ein Test stellt das sicher). Auf dem Binance-Konto muss kein Guthaben liegen.

**➡ Installation & Einführung mit allen nötigen Angaben: [docs/INSTALLATION.md](docs/INSTALLATION.md)**

![Übersicht](docs/img/uebersicht.png)

* **Eigene Oberfläche** (kein Browser, kein Firefox nötig): Übersicht, Märkte, Positionen, Protokoll, Einstellungen, Hilfe, Einrichtungsassistent.
* **Installer** `KryptoAssistent-Setup.exe` (ohne Admin-Rechte) – gebaut von GitHub Actions („Windows-Programm bauen“) bzw. unter *Releases*.
* **Sicher:** API-Secret mit Windows-DPAPI verschlüsselt, Schlüssel mit Auszahlungsrecht werden abgelehnt, Wächter startet im Testlauf.

## Entwickler-Werkzeuge (Kommandozeile)
| Befehl | Zweck |
|---|---|
| `python run_gui.py` | Oberfläche starten (`--selftest` für einen Testlauf mit Demo-Daten) |
| `python advise.py --open` | Bericht + HTML-Dashboard (`data/dashboard.html`) |
| `python main.py --once` | Wächter ohne Oberfläche (CLI) |
| `python backtest.py BTCUSDT 3000 --compare` / `--model` | Strategie bzw. Modellgüte an historischen Daten prüfen |

## Wie die Signale entstehen
Technische Indikatoren (EMA, MACD, RSI, Bollinger) **plus** Volumen, Trendstärke (ADX), übergeordneter Trend, Bitcoin-Trend, Fear&Greed, Funding-Rate und Orderbuch, ATR-basierte Stops und ein selbstprüfendes Wahrscheinlichkeitsmodell. Jeder Faktor ist im Dashboard unter „Warum?“ aufgeschlüsselt. Details und Grenzen: [docs/STRATEGIE.md](docs/STRATEGIE.md). Prüfen, ob die Erweiterungen wirklich helfen: `python backtest.py BTCUSDT 3000 --compare` und `--model`.

## Hinweis
Keine Anlageberatung. Die Strategie garantiert keine Gewinne; Verluste bis zum Totalverlust sind möglich. Details zur Rechenweise: [docs/STRATEGIE.md](docs/STRATEGIE.md). Vergleich mit anderen Bots: [docs/VERGLEICH.md](docs/VERGLEICH.md).
