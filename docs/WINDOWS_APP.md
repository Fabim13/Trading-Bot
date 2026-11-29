# Krypto-Assistent als Windows-Programm

Ein Doppelklick genügt: Es öffnet sich ein eigenes Fenster mit dem Dashboard. Es **lädt sich selbst neu** (Ansicht jede Minute, Marktdaten + Wächter alle `REFRESH_MINUTES`, Standard 5). Der Bot **kauft nie selbst**.

## Programm bekommen
**Variante A – fertig herunterladen (empfohlen):** GitHub → Reiter *Actions* → „Windows-Programm bauen“ → letzten grünen Lauf öffnen → unten unter *Artifacts* `KryptoAssistent-Windows` herunterladen und entpacken. (Neu bauen: *Run workflow*.)

**Variante B – selbst bauen:** Python installieren, dann `scripts\windows\build_exe.bat` doppelklicken → `dist\KryptoAssistent.exe`.

## Erster Start
1. `KryptoAssistent.exe` in einen eigenen Ordner legen (z. B. `C:\Krypto\`) und starten.
2. Beim ersten Start legt das Programm eine Datei `.env` neben sich an – öffne sie mit Notepad und trage ein: `BUDGET_EUR`, optional den Binance-API-Key (nur *Lesen* für den Berater; *Lesen + Spot-Handel*, nie Auszahlung, für den Wächter). Danach das Programm neu starten.
3. Windows SmartScreen zeigt bei unbekannten Programmen evtl. „Der Computer wurde geschützt“ → *Weitere Informationen → Trotzdem ausführen* (das Programm ist nicht signiert).

## Bedienung
- Fenster zeigt das Dashboard; **↻ Jetzt aktualisieren** holt sofort neue Daten, **Beenden** schließt das Programm.
- Das kleine schwarze Konsolenfenster zeigt den Status des Wächters – offen lassen. Schließt du es, endet das Programm; die **Stop-Aufträge bei Binance bleiben aktiv**.
- Der Wächter läuft mit: `DRY_RUN=true` (Standard) = nur Anzeige. Erst nach Testphase `DRY_RUN=false` setzen.
- Autostart: Verknüpfung zur `.exe` in den Ordner `shell:startup` legen (Windows-Taste + R → `shell:startup`).
- Ein zweiter Start öffnet nur das vorhandene Fenster.

## Fehlersuche
- „Daten gerade nicht abrufbar“: Internet/VPN prüfen – die Seite versucht es automatisch erneut.
- Fenster bleibt leer/startet nicht: Antivirus-Ausnahme für die `.exe` setzen; Port belegt → in `.env` `PORT=8766` ändern.
- Die frühere Aufgabenplanung (`docs/AUTOSTART.md`) brauchst du mit dem Programm nicht mehr.
