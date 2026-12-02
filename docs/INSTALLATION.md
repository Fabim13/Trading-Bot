# Krypto-Assistent – Installation & Einführung (Windows)

Ein eigenständiges Windows-Programm mit **eigener Oberfläche**. Es braucht **keinen Browser** (auch nicht Firefox) und kein Python – du installierst es wie jedes andere Programm.

![Übersicht](img/uebersicht.png)

Beim ersten Start zeigt die Übersicht oben eine **Erste-Schritte-Liste** (Schlüssel eintragen, „Alles prüfen“, Schutzaufträge prüfen, Wächter einschalten). Sie hakt sich selbst ab und lässt sich ausblenden:

![Erste Schritte](img/erste_schritte.png)

## Was das Programm macht
- Prüft laufend **viele Coins** bei Binance (standardmäßig die 30 liquidesten USDT-Paare, nicht nur Bitcoin) und schlägt dir **Käufe** vor: Betrag, Höchstpreis, Stop-Loss, Ziel, Gewinnchance und alle Gründe.
- Liest (mit API-Key) deine **Bestände** und sagt dir, ob du halten oder verkaufen solltest.
- Optional: der **Wächter** sichert deine Coins bei Binance mit Stop-Loss/Take-Profit ab und darf verkaufen.
- **Du kaufst immer selbst** (z. B. per Apple Pay). Das Programm kann nicht kaufen – im Code gibt es keine Kauf-Funktion.

## 1. Voraussetzungen
| Was | Details |
|---|---|
| Windows | 10 oder 11, 64 Bit |
| Internet | dauerhaft, solange das Programm läuft |
| Binance-Konto | Pflicht für Käufe; der API-Key ist optional (siehe unten) |
| Browser | Firefox o. ä. nur, um bei Binance den API-Key anzulegen – das Programm selbst nutzt keinen |

## 2. Installieren
1. Installationsdatei **`KryptoAssistent-Setup.exe`** herunterladen: GitHub-Projekt → **Releases** (oder → **Actions** → „Windows-Programm bauen“ → letzter grüner Lauf → unten *Artifacts* → `KryptoAssistent-Windows`, entpacken).
2. Doppelklick auf die Setup-Datei. Es sind **keine Administratorrechte** nötig (Installation in deinen Benutzerordner).
3. **Windows-Warnung „Der Computer wurde geschützt“?** Das Programm ist nicht digital signiert. Klicke auf **„Weitere Informationen“ → „Trotzdem ausführen“**. (Firefox/Edge können beim Download ebenfalls warnen: „Behalten“ wählen.)
4. Im Setup optional ankreuzen:
   - **Symbol auf dem Desktop**
   - **Mit Windows starten** – empfohlen, wenn der Wächter regelmäßig laufen soll.
5. „Fertigstellen“ → das Programm startet.

Ohne Installer: `KryptoAssistent-portabel.zip` entpacken (z. B. nach `C:\Users\<du>\KryptoAssistent`) und `KryptoAssistent.exe` im entpackten Ordner starten. Nicht aus der ZIP-Vorschau starten.

## 3. Erster Start: der Einrichtungsassistent
Beim ersten Start führt dich ein Assistent in 6 Schritten durch die Einrichtung (alles später änderbar im Reiter **Einstellungen**).

![Einrichtung](img/wizard2.png)

### Alle Angaben im Überblick
| Angabe | Pflicht? | Beispiel / Standard | Bedeutung |
|---|---|---|---|
| **Budget (EUR)** | **ja** | 100 | Gesamtbetrag, den du einsetzen willst (mind. 10). Daraus werden alle Kaufbeträge berechnet. |
| **Risikoprofil** | ja | vorsichtig | *sehr vorsichtig* 0,5 % / *vorsichtig* 1 % / *ausgewogen* 1,5 % Verlust pro Trade (vom Budget), 2–3 Positionen, Mindest-Score 4/3/3. |
| **Betrag pro Kauf** | ja | 15 bis 50 EUR | Standard: **ein Coin pro Kauf**, und du investierst dafür 15–50 € (ganze Euro). Der Assistent schlägt den **besten** Coin vor; weitere Kandidaten stehen unter *Märkte* als Alternativen. Erlaubt das Risiko-Limit für den Coin weniger als 15 €, gibt es keinen Vorschlag. Risiko pro Trade und Budget bleiben begrenzt. |
| **Coins pro Kauf** | nein | 1 | Mit 2–5 wird der Betrag stattdessen auf die besten Coins verteilt (zusammen innerhalb von 15–50 €, je Coin mind. ca. 5 €). |
| **Kaufgebühr (%)** | ja | 2,0 (Apple Pay, bei dir 0,30 € auf 15 €); Karten-Einzahlung 3,6–4,1 | Fließt in alle Gewinnchancen ein. Spot-Handel vom Guthaben im Konto: ca. 0,1 %. Die echte Gebühr zeigt Binance vor der Bestätigung. |
| Binance **API-Key** + **Secret** | optional, empfohlen | – | Damit liest das Programm deine Coins + Einkaufspreise selbst. Ohne Key trägst du Käufe im Reiter *Positionen* von Hand ein. Anleitung unten. |
| **Coins** | ja | automatisch, Top 30 | *Automatisch*: liquideste Coins nach 24h-Volumen (Anzahl 5–100). Oder eigene Liste, z. B. `BTCUSDT, ETHUSDT, SOLUSDT`. |
| **Preis pro Coin (Stück)** | nein | 5 € höchstens, bevorzugt unter 1 € | Filter für den **Stückpreis** (nicht den Kaufbetrag!): Nur Coins, bei denen ein Stück höchstens so viel kostet, werden geprüft. Bei gleicher Bewertung kommen Coins unter dem bevorzugten Preis zuerst. `0` = keine Grenze. Ein niedriger Stückpreis heißt nicht „billig“ – entscheidend ist die Marktgröße (Stückpreis × Anzahl Coins). |
| **Mindest-Handelsvolumen** | nein | 10 Mio USDT/Tag | Nur Coins mit mindestens diesem Tagesvolumen werden geprüft. In ruhigen Märkten erreichen bei hohen Werten (z. B. 50) nur wenige Coins die Grenze → weniger Auswahl. Niedriger = mehr Coins, aber etwas weniger liquide. |
| Nie vorschlagen | nein | – | Coins, die nie vorgeschlagen werden, z. B. `DOGEUSDT`. |
| Nie anfassen (Langzeit) | nein | – | z. B. `BTC, ETH`: für diese Coins gibt es weder Verkaufstipps noch automatische Verkäufe. |
| **Wächter** an / Testlauf / Verkauf bei Signal | nein | an, **Testlauf**, an | Testlauf = es werden **keine Orders** gesendet. Scharf schalten erst nach einer Testphase. |
| Zusatzdaten / Modell / ATR-Stops | nein | alle an | Erweiterte Analyse (siehe Hilfe-Reiter). |
| Aktualisierung (Minuten) | nein | 5 | Wie oft Markt und Wächter laufen. |

### Bei kleinen Beträgen (15–50 €) zählen die Gebühren
Beispiel Apple Pay: 15 € kosten bei dir 0,30 € Gebühr (2 %) – der Kurs muss erst um ca. 2,1 % steigen (Kauf- plus Verkaufsgebühr), bevor du im Plus bist. Bei der **Karten-Einzahlung** (3,6–4,1 %) sind es ca. 4 %. Typische Ziele kurzfristiger Signale liegen bei 3–6 %. Deshalb:
- **Gebühr ≥ 80 % des Ziels:** Dann schlägt der Assistent **keinen kurzfristigen Kauf** vor (unter *Märkte* steht der Grund). Ausnahme: Der Coin besteht den Langfrist-Qualitätscheck – dann erscheint der Vorschlag mit dem Vermerk **„nur langfristig sinnvoll“**.
- Der Assistent rechnet die Gebühr in „Chance“ und „Erwartungswert“ ein und zeigt sie auf der Karte als **Gebühren-Hürde**. Ist der Erwartungswert nach Gebühren negativ, rät das Modell vom Kauf ab.
- **Günstiger wäre ein anderer Einzahlungsweg.** Bei Binance zeigt dir *Einzahlen → Fiat (EUR)*, welche Wege für dich gerade verfügbar sind. Bei dir: **Karten-Einzahlung (3,6–4,1 %, sofort)**; die Banküberweisung (SWIFT) war „vorübergehend ausgesetzt“. Apple Pay kostet dich 2 % (bestätigt: 0,30 € auf 15 €, 1,00 € auf 50 €). Wird später ein günstigerer Weg angeboten, lohnt sich der Wechsel (Beispiel: 0,1 % statt 2 % spart bei 50 € rund 0,95 € pro Kauf). Andere Möglichkeiten (eigene Prüfung nötig – Gebühren, Netzwerkgebühren und Sicherheit vergleichen): Guthaben bei einem anderen Anbieter günstig kaufen und als Krypto an dein Binance-Konto senden, oder Binance P2P. Bei 15–50 € können feste Netzwerkgebühren den Vorteil wieder auffressen.
  - Liegt schon **Guthaben im Konto**, wähle unter *Wie kaufst du?* **„Spot (Guthaben im Konto)“** (ca. 0,1 %). Das Programm liest dann (mit API-Key) dein kaufbares Guthaben (USDT + EUR), zeigt es als Kachel „Guthaben im Konto“ und schreibt auf die Karte **„Konto aufladen: noch ca. X € einzahlen“**, wenn es nicht reicht. Mehrere Vorschläge teilen sich das Guthaben.
  - Mit „Apple Pay / Karte“ wird das Guthaben nicht geprüft (du zahlst direkt beim Kauf).
- **Länger halten:** Je länger du hältst, desto weniger fällt die einmalige Gebühr ins Gewicht – der **Langfrist-Qualitätscheck** zeigt, ob ein Coin dafür robust genug ist.

### Betrag pro Kauf, Stückpreis und Menge – so hängt es zusammen
- **Betrag pro Kauf** (15–50 €) = das Geld, das du ausgibst. **Menge = Betrag ÷ Stückpreis** (Bruchteile sind möglich).
- **Vorgeschlagener Betrag** = der kleinste Wert aus Betragsrahmen, Risiko je Trade (Budget × Risiko % ÷ Stop %), max. Anteil je Position und freiem Budget, abgerundet auf ganze Euro.
- **Preis pro Coin** ist ein **Filter auf den Stückpreis** und ändert den Betrag nicht.

### Vorschlags-Bilanz: Funktionieren die Vorschläge wirklich?
Das Programm protokolliert jeden Kaufvorschlag (`suggestions.json` im Datenordner) und bewertet ihn später automatisch mit echten Kursen: **Ziel zuerst, Stop zuerst oder abgelaufen**, jeweils nach Gebühren (bei Gleichzeitigkeit zählt der Stop – pessimistisch). Ergebnis: Kachel **„Trefferquote der Vorschläge“** auf der Übersicht und eine Tabelle im Reiter *Protokoll*. Ab ca. 30 bewerteten Vorschlägen ist die Quote aussagekräftig. Das ist die ehrlichste Antwort auf die Frage, ob sich das Programm für dich lohnt – ganz ohne Geld einzusetzen.

### Langfrist-Modus (für Käufe mit hoher Gebühr)
Weil ein kurzer Trade bei ca. 4 % Gebühr nicht lohnt, kauft man mit der Karte sinnvollerweise nur für **längeres Halten**. Der Assistent unterstützt das:
- Vorschläge mit dem Vermerk **„Nur langfristig sinnvoll“** erscheinen nur, wenn der Langfrist-Qualitätscheck besteht. Auf der Karte stehen statt Kursziel und Gewinnchance der **weite Stop** und der **maximale Verlust**.
- Der **Wächter** sichert solche Positionen mit einem **weiten Stop (Standard 15 %)** bei Binance ab, der erst bei größeren Gewinnen nachgezogen wird. Er verkauft **nicht** bei kurzfristigen Verkaufssignalen und setzt kein enges Kursziel.
- Einstellungen: *Einstellungen → Langfrist-Modus* (automatisch bei hoher Gebühr / immer / nie, Stop-Abstand, feste Langfrist-Coins).
- **Risiko:** Ein weiter Stop kann pro Coin bis zu ca. **3 % deines Budgets** kosten (einstellbar unter *Langfrist-Modus*). Kaufbetrag = Budget × Risiko ÷ Stop, z. B. 100 € × 3 % ÷ 15 % = **ca. 20 €** – passend zu deinem üblichen Betrag. Ein höheres Risiko (z. B. 5 % ⇒ ca. 33 €) erlaubt größere Käufe; 15 € Mindestbetrag brauchen mindestens 2,25 % bei 100 € Budget.
- Die Bewertung beruht auf vergangenen Kursen; auch langfristig sind Verluste bis zum Totalverlust möglich.

## 4. API-Einstellungen bei Binance – genau das musst du einstellen
| Einstellung bei Binance | Wert | Warum |
|---|---|---|
| Schlüsseltyp | **„Vom System generiert“ (HMAC)** | Das Programm signiert mit HMAC. „Selbst generiert“ (Ed25519/RSA) funktioniert **nicht**. |
| Name | frei, z. B. `Krypto-Assistent` | nur zur Übersicht |
| **Lesen aktivieren** | ✔ **an** | Bestände, Guthaben, Trade-Historie, Preise |
| **Spot- und Margin-Handel aktivieren** | ✔ **an** – nur für Wächter und „Jetzt verkaufen“ | Stop-/Ziel-Aufträge setzen, verkaufen. Nur zum Anschauen/Berater: **aus lassen**. |
| **Auszahlungen aktivieren** | ✘ **AUS – niemals** | Das Programm lehnt Keys mit Auszahlungsrecht ab (Wächter und Verkauf). |
| Futures, Margin-Kredit, Universal-Transfer, Internal Transfer, Optionen usw. | ✘ aus | werden nicht gebraucht |
| IP-Zugriff | **„Nur vertrauenswürdige IPs“** + deine öffentliche IP | schützt den Key, falls er gestohlen wird. Ändert sich deine IP, muss sie bei Binance nachgetragen werden (sonst Fehler -2015). |

**Im Programm eintragen** (*Einstellungen → Binance-Zugang*): API-Key und Secret (Secret wird nur einmal bei Binance angezeigt), dann **„Verbindung testen“**. Erscheint „Verbindung OK … Key-Rechte sind unbedenklich (keine Auszahlung)“, passt alles.

**Was welches Recht kann:**
- *Nur „Lesen“*: Berater, Konto-Diagnose, Trend-Lage, Positionen/Guthaben automatisch – kein Absichern, kein Verkaufen.
- *„Lesen“ + „Spot-Handel“*: zusätzlich Wächter (Stop-Loss/Take-Profit, automatischer Verkauf) und der Knopf **„Jetzt verkaufen“**.
- Gekauft wird **nie** vom Programm – auch mit „Spot-Handel“ nicht.

## 5. Binance-API-Key anlegen (Schritt für Schritt)
Die Beschriftungen bei Binance können leicht abweichen.

1. Bei **binance.com** anmelden (im Browser, z. B. Firefox) → Profil-Symbol → **„API-Verwaltung“**.
2. **„API erstellen“** → **„Vom System generiert“** → Namen vergeben (z. B. `Krypto-Assistent`) → mit 2FA bestätigen.
3. **Berechtigungen:**
   - ✔ **„Lesen aktivieren“** – immer.
   - ✔ **„Spot- und Margin-Handel aktivieren“** – **nur**, wenn der Wächter für dich Stop-Loss/Take-Profit setzen und verkaufen soll.
   - ✘ **„Auszahlungen aktivieren“ – NIEMALS.** Das Programm lehnt Schlüssel mit Auszahlungsrecht ab.
4. **„IP-Zugriff beschränken“ → „Nur vertrauenswürdige IPs“** und deine öffentliche IP eintragen (im Browser „wie ist meine IP“ suchen). Ändert dein Anbieter die IP, musst du sie bei Binance aktualisieren.
5. **API-Key** und **Secret** kopieren – das Secret wird **nur einmal** angezeigt.
6. Im Programm: *Einstellungen → Binance-Zugang* einfügen → **„Verbindung testen“**. Erscheint „Verbindung OK“, passt alles.

Das Secret wird auf deinem PC mit **Windows-DPAPI verschlüsselt** gespeichert (nur dein Windows-Benutzer kann es lesen).

![Einstellungen](img/einstellungen.png)

## 6. So arbeitest du mit dem Programm
**Übersicht:** Kennzahlen, **Kaufvorschläge** als Karten, deine **Positionen**. Die Seite aktualisiert sich selbst (Standard alle 5 Minuten; „Jetzt aktualisieren“ löst sofort aus). Bei einem neuen Kaufvorschlag ertönt ein Signal und der Fenstertitel zeigt `(!)`.

**Trend-Lage:** Bei jeder Position steht „Trend klar aufwärts / aufwärts / seitwärts / abwärts“ auf Basis von Tages-Trend, 30/90-Tage-Entwicklung, Stärke gegenüber Bitcoin und Abstand zum Jahreshoch. Das ist **beschreibend, keine Prognose** (an echten Daten ohne Vorhersagewert) und verkauft nie automatisch.

![Trend-Lage einer Position](img/detail_halten.png)

**Märkte:** alle geprüften Coins mit Signal, Score, Gewinnchance. Spalten anklicken = sortieren, **Doppelklick = Details** (Kursverlauf und jede einzelne Begründung).

![Märkte](img/maerkte.png)

**Einen Vorschlag umsetzen:**
1. Auf der Karte prüfen: *Kaufbetrag*, *Nur kaufen bis*, *Stop*, *Ziel*, *Chance „Ziel vor Stop“*, *Erwartungswert*.
2. In der **Binance-App kaufen** (z. B. per Apple Pay oder im Spot-Handel). Der Coin landet im Spot-Wallet.
3. Mit API-Key erkennt das Programm den neuen Bestand automatisch. Ist der Wächter an, setzt er sofort Stop-Loss + Take-Profit bei Binance – das wirkt **auch bei ausgeschaltetem PC**.

> **Achtung Gebühren:** Käufe per Karte/Apple Pay sind bei Binance deutlich teurer als Spot-Handel (oft mehrere Prozent). Das kann den kleinen Vorteil eines Signals auffressen. Prüfe die Gebühr vor der Bestätigung.

![Details](img/detail.png)

## 7. Den Wächter scharf schalten – Checkliste
1. API-Key mit „Lesen“ + „Spot-Handel“ (ohne Auszahlung) eingetragen, **„Verbindung testen“ = OK**.
2. Mindestens einige Tage im **Testlauf** beobachtet (Reiter *Protokoll* zeigt, was er getan *hätte*).
3. *Einstellungen → Wächter*: **„Testlauf“ abwählen** → *Speichern & anwenden* → Sicherheitsabfrage bestätigen.
4. Schließt du das Programm, **bleiben die Stop-Aufträge bei Binance aktiv**. Neue Bestände sichert er aber nur ab, solange das Programm läuft.

Notbremse: Lege die Datei `STOP` in `%APPDATA%\KryptoAssistent\data\` an – dann sendet der Wächter keine Orders mehr.

## 8. Wo liegen meine Daten?
`%APPDATA%\KryptoAssistent\` (Windows-Taste + R, Pfad eingeben):
- `settings.json` – Einstellungen (Secret verschlüsselt)
- `data\trades.csv` – Wächter-Trades, `data\app.log` – Protokoll

Beim **Deinstallieren** (Windows-Einstellungen → Apps) bleiben diese Daten erhalten; zum vollständigen Entfernen den Ordner löschen.

## 9. Fehlerbehebung
| Meldung / Problem | Lösung |
|---|---|
| „Invalid API-key, IP, or permissions“ (-2015) | Berechtigung „Lesen“ aktiv? Richtige öffentliche IP bei Binance eingetragen? Key/Secret ohne Leerzeichen kopiert? |
| „Service unavailable from a restricted location“ (HTTP 451) | Binance sperrt deinen Standort für `api.binance.com`. Für reine **Marktdaten** hilft die öffentliche Spiegel-Adresse: Umgebungsvariable `BINANCE_DATA_URL=https://data-api.binance.vision` setzen (Windows: Einstellungen → System → Info → Erweiterte Systemeinstellungen → Umgebungsvariablen). Konto-Funktionen (Bestände, Verkaufen) gehen weiterhin nur über Binance selbst. |
| „Daten gerade nicht abrufbar“ | Internet/VPN prüfen. In manchen Ländern ist Binance gesperrt. Das Programm versucht es automatisch erneut. |
| Zeitfehler (-1021, „Timestamp ahead of server time“) | Ab Version 1.1.2 gleicht das Programm die Abweichung der Windows-Uhr automatisch aus. In älteren Versionen: Windows-Uhr synchronisieren (Einstellungen → Zeit & Sprache → „Jetzt synchronisieren“) oder die neueste Version installieren. |
| „WÄCHTER DEAKTIVIERT: API-Key erlaubt Auszahlungen“ | Neuen Key **ohne** Auszahlungsrecht anlegen. |
| Ein Coin fehlt unter „Positionen“ | *Positionen → Konto-Diagnose* zeigt jeden gefundenen Bestand mit Status (Spot, Earn, Funding-Wallet; „Staub“ unter 5 USDT, „Stablecoin“, „ignoriert“). Ein roter Hinweis „Konto konnte nicht gelesen werden“ bedeutet: API-Key, IP-Beschränkung oder Berechtigung „Lesen“ prüfen. Coins im Earn- oder Funding-Wallet werden angezeigt, der Wächter kann sie aber nur absichern/verkaufen, wenn sie im **Spot-Wallet** liegen. |
| Fehler „Failed to load Python DLL … python312.dll … Das angegebene Modul wurde nicht gefunden“ | Windows (meist der Virenschutz) hat eine beim Start ausgepackte Programmdatei blockiert oder gelöscht, oder die Microsoft-Visual-C++-Laufzeit fehlt. **Seit v1.2.10** wird das Programm als Ordner installiert (nichts mehr in `%TEMP%` auspacken) und am Ende des Installers nicht mehr automatisch gestartet (Haken „jetzt starten“ ist aus – Windows prüft frisch geschriebene Dateien kurz; starte das Programm danach über das Startmenü). Bei älteren Versionen: (1) Neueste Version installieren. (2) Unter *Windows-Sicherheit → Viren- & Bedrohungsschutz → Schutzverlauf* nachsehen, ob `KryptoAssistent` blockiert wurde, und den Installationsordner als Ausnahme eintragen. (3) „Microsoft Visual C++ Redistributable 2015–2022 (x64)“ von Microsoft installieren (https://aka.ms/vs/17/release/vc_redist.x64.exe). (4) Ordner `%TEMP%` öffnen und alle Ordner `_MEI…` löschen, dann neu starten. |
| Einstiegspreis stimmt nicht | Seit v1.2.3 liest das Programm Apple-Pay-/Karten-Käufe („Krypto kaufen“, inkl. Gebühr), Convert und EUR-Paare zusätzlich aus Binance (nur „Lesen“ nötig; EUR werden mit dem heutigen Kurs in USDT umgerechnet, daher ca.). Wird nichts gefunden, nimmt es den aktuellen Kurs an. *Positionen → Einstiegspreis korrigieren*: Coin auswählen, Binance-„Cost Price“ eintragen. |
| Nur wenige Coins geprüft | Auf der Übersicht steht ein Hinweis, warum (z. B. „nur 5 Coins erreichen das Mindest-Handelsvolumen“). *Einstellungen → Coins → Mindest-Handelsvolumen* senken oder „Automatisch“ statt „Eigene Liste“ wählen. Lässt sich Binances Coin-Liste nicht laden, nutzt das Programm eine feste Liste von 25 großen Coins und warnt dich. |
| Keine Kaufvorschläge | Normal: nur starke Signale werden vorgeschlagen. Unter *Märkte* siehst du, warum ein Coin keins hat. |
| Programm startet nicht / „läuft bereits“ | Es läuft schon (Taskleiste prüfen) oder wurde vom Virenscanner blockiert → Ausnahme setzen. |
| Alles zurücksetzen | Programm schließen, Ordner `%APPDATA%\KryptoAssistent` löschen. |

## 10. Wichtige Hinweise
- **Keine Anlageberatung.** Kurse lassen sich nicht sicher vorhersagen; Verluste bis zum Totalverlust sind möglich. Setze nur Geld ein, dessen Verlust du verkraftest, und beginne klein.
- **Die Strategie ist an echten Marktdaten NICHT als gewinnbringend belegt** (Auswertung Nov 2026: kein nachweisbarer Vorteil, nach Gebühren leicht negativ – siehe `docs/STRATEGIE.md`, Abschnitt 8). Nutze die Vorschläge als Ideen, nicht als Handelsempfehlung.
- Früherer Hinweis: Die Strategie ist nicht an echten Marktdaten bewiesen. Prüfe sie vorab mit dem Backtest (`python backtest.py BTCUSDT 3000 --compare`, siehe README) und beobachte den Testlauf.
- Bei sehr schnellen Kursstürzen kann ein Stop schlechter ausgeführt werden als eingestellt.
- Erste Version: Die Windows-Oberfläche wurde automatisiert gebaut und getestet (Selbsttest im Build), aber noch nicht mit deinem echten Binance-Konto erprobt. Starte deshalb mit dem Testlauf.

## 11. Für Entwickler
```bash
pip install -r requirements.txt
python run_gui.py                 # Oberfläche starten (Python 3.12 mit Tk)
python run_gui.py --selftest      # Oberfläche mit Demo-Daten aufbauen und beenden
python backtest.py BTCUSDT 3000 --compare
```
Bauen: `scripts\windows\build_exe.bat` oder GitHub Actions (Workflow „Windows-Programm bauen“; bei einem Tag `v*` entsteht automatisch ein Release mit Setup und .exe).


## Weitere Funktionen (seit v1.2.8)

Ideen aus ähnlichen Open-Source-Tools (siehe `docs/VERGLEICH.md`):
- **Steuer-Tabelle für die Steuererklärung** (Anlage SO) aus der Steuerjahr-Übersicht, als CSV.
- **Kauf nachtragen** und **CSV importieren**: fehlende Käufe (Geschenk, Übertrag, alter Kauf) ergänzen; sie zählen für Einstiegspreis, Haltefrist und Steuerjahr.
- **Depotverlauf** mit Kurve und Vergleich „nur Bitcoin“ (Käufe/Verkäufe herausgerechnet).
- **Depot-Check** (Ampel) und **Zielverteilung** mit Hinweis, welcher Coin als Nächstes aufgestockt werden sollte.
- **Schutzregeln für Kaufvorschläge:** Stopp-Serie, Drawdown-Bremse, Abkühlzeit nach Verkauf; dazu die **Notbremse** („Wächter pausieren“) oben rechts.
- **Sparplan-Erinnerung** (Betrag, Rhythmus, passender Coin).

## Weitere Funktionen (seit v1.2.7)

- **Schutzaufträge prüfen** (Einstellungen → Wächter): Binance prüft über seine Test-Schnittstelle, ob die geplanten Stop-/Gewinn-Aufträge für jede Position angenommen würden – es wird **nichts aufgegeben**. Vor dem Scharfschalten des Wächters empfohlen (braucht „Spot-Handel“).
- **Erste-Schritte-Liste** auf der Übersicht, **Erklärungen per Mauszeiger**, **Euro-Werte** bei Positionen und ein **Absturzschutz**, der Fehler meldet und einen Fehlerbericht anbietet.

- **Alles prüfen** (Einstellungen): testet jede Datenquelle einzeln und erklärt das Ergebnis in einfachen Sätzen.
- **Fehlerbericht speichern:** Textdatei ohne API-Schlüssel für den Fall, dass etwas nicht funktioniert.
- **Einstellungen & Daten sichern / wiederherstellen:** ZIP ohne API-Schlüssel (Einstellungen, Einstiegspreis-Korrekturen, Ratenpläne, Vorschlags-Bilanz, Protokoll).
- **Update-Hinweis:** Beim Start wird nur geprüft, ob es auf GitHub eine neuere Version gibt (Hinweis mit Link, keine automatische Installation).
- **Schriftgröße** (klein/normal/groß/sehr groß, nach Neustart).
- **Steuerjahr-Übersicht** (Positionen → „Steuerjahr …“): Verkäufe eines Jahres nach FIFO, Gewinne innerhalb/außerhalb der Haltefrist, Verbrauch der Freigrenze (Näherung, keine Steuerberatung).
- **Hinweisfenster** unten rechts bei wichtigen Ereignissen und **Autostart** („Beim Windows-Start öffnen“, minimiert).

## Weitere Funktionen (seit v1.2.5)

- **Steuer-Haltefrist (Deutschland):** je Position „steuerfrei ab …“ (ein Jahr, je Kauf nach FIFO), im Verkaufsdialog Gewinn der Menge innerhalb der Frist und Hinweis zur Freigrenze (1 000 €/Jahr). Einstellbar unter *Steuer-Hinweise*; keine Steuerberatung.
- **Seit deinem letzten Besuch:** Karte auf der Übersicht mit Kursänderungen, erreichten Stops, neuen Warnungen und Vorschlägen seit dem letzten Programmlauf.
- **Gesamtrisiko:** Kachel „Verlust bei allen Stops“ plus Verteilung auf deine Coins (Warnung ab 50 % in einem Coin).
- **Ratenplan:** „2 von 3 Raten gekauft – nächste ab …“, Käufe werden am gewachsenen Bestand erkannt; Abstand einstellbar.
- **Export (CSV)** unter *Positionen*: Käufe und Verkäufe für die Steuererklärung.
- **Langfrist-Bilanz:** Vorschläge werden nach 90 Tagen nach Gebühren mit Bitcoin verglichen.
- **Token-Freischaltungen:** eigene Termin-Liste (Einstellungen → Analyse) mit Warnung 30 Tage vorher; ein kostenloser Datenfeed mit Terminen existiert nicht. Im Steckbrief außerdem „noch nicht im Umlauf“ und das selbst beobachtete Mengenwachstum.
- **Coin-Steckbrief** (CoinGecko, im Detailfenster) und **Earn-Zins** deiner Coins (nur Lesen).

## Nachkaufen (seit v1.2.5)

Bei deinen Positionen zeigt der Assistent einen grünen Hinweis **„Nachkaufen“**, wenn der Coin den Langfrist-Check besteht (Robustheit ≥ 70, nicht überhitzt), keine Nachrichten-Sperre und keine extreme Gier vorliegen und im Budget Platz ist (max. Anteil je Coin). Er zeigt Betrag, Ratenplan und den **neuen Durchschnitts-Einstieg**. Auslöser: Kurs mind. 10 % unter deinem Einstieg oder Position noch klein. Nachkaufen bei fallendem Kurs ist riskant (keine belegte Erholung). Nur im Modus *Beides*/*Langfristig*.

## Nachrichten-Warnungen (seit v1.2)

Der Assistent prüft die Binance-Ankündigungen und Krypto-News (Cointelegraph, CoinDesk) auf harte Risiken. **Binance-Delisting / Monitoring-Tag:** kein Kaufvorschlag für den Coin („Nachrichten-Sperre“ unter *Märkte*). **Hack, Klage, Insolvenz in den News:** gelber Hinweis mit anklickbarer Überschrift auf der Karte – nur zur Info. Auch bei deinen Positionen. Es ist **keine Kursprognose**; abschaltbar unter *Einstellungen → Analyse → Nachrichten-Warnungen*. Es ist nur Internetzugang nötig (keine Schlüssel, keine Anmeldung); ist eine Quelle nicht erreichbar, läuft alles ohne sie weiter.

## Halten oder kurzer Trade? – „Beides“ (Standard)

Unter *Einstellungen → Strategie* steht **Beides (automatisch)**. Der Assistent prüft jeden Coin: Besteht er den Langfrist-Check (etabliert, liquide, kein Absturz), lautet der Vorschlag **„Zum Halten“** (Notfall-Stop, Ratenplan). Sonst gibt es nur bei starkem kurzfristigem Signal und tragbarer Gebühr einen **„Kurzen Trade“** mit Stop und Ziel. Pro Kauf ein Coin, Halten hat Vorrang. Für kurze Trades ist an echten Daten kein Vorteil belegt; der Wächter sichert standardmäßig mit dem weiten Notfall-Stop (Einstellung *Langfrist-Modus*). Wer nur eine Art will, wählt *langfristig* oder *kurzfristig*.

## Langfristig kaufen & halten

Unter *Einstellungen → Strategie* steht **Langfristig** als Standard. Dann gilt:
- Vorschläge nur für etablierte Coins (≥ 2 Jahre Historie, Top 60 nach Volumen, kein Absturz) und nur bei Stimmung unter „extreme Gier“ (Fear&Greed ≤ 75).
- Jede Karte zeigt Robustheit, typischen/schlimmsten Rückgang, den **Notfall-Stop (−50 %)** und einen **Ratenplan** (z. B. 3 × 17 €, 1–2 Wochen Abstand).
- Der Wächter sichert mit dem weiten Stop; er verkauft **nicht** bei Kurzfrist-Signalen. Kaufen tust weiterhin nur du.
- Neue Einstellungen: *Strategie*, *Keine Käufe ab Fear&Greed*, *Kauf in Raten*; Notfall-Stop und Risiko stehen unter *Langfrist-Modus*.
- **Ehrlich:** Der Median der Coins verlor in den Tests über 90–180 Tage; ein Coin kann 50–90 % fallen. Nur Geld einsetzen, das du lange entbehren kannst. Details: `docs/STRATEGIE.md` §9.
