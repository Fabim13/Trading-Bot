# Automatischer Start (PC läuft nur gelegentlich)

Wichtig vorab: Dein Schutz hängt **nicht** davon ab, dass der PC läuft. Stop-Loss und Take-Profit liegen als OCO-Auftrag bei Binance. Der Wächter muss nur ab und zu laufen, um (1) neu gekaufte Coins abzusichern, (2) den Stop nachzuziehen und (3) bei Verkaufssignal zu verkaufen.

## Windows (Aufgabenplanung)
1. Einmalig einrichten (siehe README): `python -m venv .venv`, `.venv\Scripts\activate`, `pip install -r requirements.txt`, `.env` ausfüllen.
2. **Erst testen:** `python main.py --once` mit `DRY_RUN=true`. Erst wenn die Ausgabe passt, `DRY_RUN=false` setzen.
3. PowerShell öffnen und ausführen:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\windows\setup_tasks.ps1
   ```
   (`-GuardianEveryHours 4` ändert den Abstand; Standard 2 Stunden.)

Das richtet zwei Aufgaben ein:

| Aufgabe | Wann | Was |
|---|---|---|
| **KryptoWaechter** | bei jeder Anmeldung, danach alle 2 h, solange der PC an ist | `main.py --once --yes` (sichert ab, zieht Stop nach, verkauft bei Signal) |
| **KryptoBerater** | bei jeder Anmeldung | `advise.py --notify`: öffnet das Dashboard (`data\dashboard.html`) im Browser, optional auch Telegram |

Eigenschaften: „Sobald wie möglich nachholen“ (falls eine Ausführung verpasst wurde), läuft auch im Akkubetrieb, nur mit Internet, höchstens eine Instanz gleichzeitig, Abbruch nach 10 Minuten. Logs: `data\guardian.log`, `data\advice.log`.

Prüfen: Aufgabenplanung öffnen → „Aufgabenplanungsbibliothek“ → *KryptoWaechter* → „Ausführen“. Entfernen: `Unregister-ScheduledTask -TaskName KryptoWaechter,KryptoBerater -Confirm:$false`.

> Hinweis: Die Skripte sind für Windows geschrieben, wurden aber nicht auf Windows getestet. Wenn eine Aufgabe nicht startet: in `run_guardian.bat` den Pfad prüfen und die Batch-Datei einmal per Doppelklick ausführen – Fehler stehen dann in `data\guardian.log`.

## Linux/macOS
`scripts/unix/crontab.example` mit `crontab -e` übernehmen (Pfad anpassen).

## Gut zu wissen
- `--yes` überspringt die „JA“-Rückfrage – nötig, weil im Hintergrund niemand tippen kann. Deshalb `DRY_RUN` erst nach erfolgreichem Test ausschalten.
- Der Berater schickt nur Vorschläge; gekauft wird nichts. Das Dashboard siehst du im Browser (Telegram optional).
- Ein Vorschlag gilt für die aktuelle 1-h-Kerze. Wenn du erst Stunden später reinschaust, ruf `python advise.py` neu auf.
- Logs wachsen langsam; bei Bedarf `data\*.log` gelegentlich löschen.
- PC im Ruhezustand/ausgeschaltet: Der Wächter läuft dann nicht, die OCO-Aufträge bei Binance schützen weiter.
