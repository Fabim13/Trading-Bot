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
| `python main.py --once` | Wächter ohne Oberfläche (CLI) |
| `python backtest.py BTCUSDT 3000 --compare` / `--model` | Strategie bzw. Modellgüte an historischen Daten prüfen |

## Was das Programm kann (und was nicht)
* **Kaufvorschläge in zwei Arten:** „Zum Halten“ (etablierter, gut handelbarer Coin, Notfall-Stop, Kauf in Raten) und – seltener – „Kurzer Trade“. Das Programm **kauft nie selbst**; du zahlst z. B. per Apple Pay.
* **Wächter (optional):** legt bei Binance Verlustgrenze und Gewinnziel für deine Coins an (wirkt auch bei ausgeschaltetem PC), verkauft nur, nie kauft; mit Probelauf der Aufträge, Notbremse und Testlauf als Standard.
* **Warnungen:** Binance-Delistings/Monitoring-Tag, Hack-/Klage-Meldungen, Token-Freischaltungen (eigene Liste), Gier-Sperre.
* **Für Deutschland:** Haltefrist je Kauf (FIFO), Steuerjahr-Übersicht mit Freigrenze, Tabelle für die Steuererklärung.
* **Überblick:** Depotverlauf gegen „nur Bitcoin“, Depot-Check, Zielverteilung, Sparplan-Erinnerung, Schutzregeln gegen Panik-Käufe.
* **Ehrlich:** An echten Daten haben Kurssignale **keinen belegten Vorteil**; belegt ist nur, dass der Qualitätsfilter (Marktrang, Alter, kein Absturz) Verluste verringert. Siehe [docs/STRATEGIE.md](docs/STRATEGIE.md) (§8–10). Kein Gewinnversprechen.

## Hinweis
Keine Anlageberatung. Die Strategie garantiert keine Gewinne; Verluste bis zum Totalverlust sind möglich. Details zur Rechenweise: [docs/STRATEGIE.md](docs/STRATEGIE.md). Vergleich mit anderen Bots: [docs/VERGLEICH.md](docs/VERGLEICH.md).
