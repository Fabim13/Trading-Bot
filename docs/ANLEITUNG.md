# Anleitung: So benutzt du den Krypto-Assistenten – und so verkaufst du einen Coin

Der Assistent **schlägt vor, überwacht und sichert ab** – **gekauft wird immer von dir** in der Binance-App. Verkaufen geht entweder **automatisch** (Wächter, nur wenn scharf geschaltet) oder **von Hand** in der Binance-App. Einen „Verkaufen“-Knopf im Programm gibt es bewusst nicht.

## 1. Einmalig einrichten
1. `KryptoAssistent-Setup.exe` installieren und starten (Windows-Warnung: „Weitere Informationen → Trotzdem ausführen“).
2. Einrichtungsassistent: Budget (z. B. 100 €), Betrag pro Kauf (15–50 €), Kaufgebühr (Apple Pay 2 %), Risikoprofil, Coins (automatisch), Binance-API-Key + Secret (nur *Lesen*; für den Wächter zusätzlich *Spot-Handel*, **nie Auszahlung**).
3. *Einstellungen → Verbindung testen*. Erst wenn „Verbindung OK“ erscheint, werden deine Bestände gelesen.
4. Der Wächter startet im **Testlauf** (sendet keine Orders). Das ist gewollt.

## 2. Täglich benutzen
1. Programm öffnen (es aktualisiert sich alle 5 Minuten selbst; „Jetzt aktualisieren“ löst sofort aus).
2. **Übersicht → Kaufvorschläge:** Gibt es eine Karte, siehst du *Kaufbetrag*, *Nur kaufen bis*, *Stop*, Ziel/Gebühren-Hürde und **Details & Gründe**. Gibt es keine Karte, ist **Abwarten** die Empfehlung (unter *Märkte* steht, warum).
3. **Kaufen (du, in der Binance-App):** Coin und Betrag wie auf der Karte, Preis nicht über „Nur kaufen bis“. Danach im Programm „Jetzt aktualisieren“ – der Coin erscheint unter **Positionen**.
4. **Absichern:** Ist der Wächter scharf (siehe 4.), setzt er automatisch Stop-Loss/Take-Profit bei Binance – das wirkt auch bei ausgeschaltetem PC. Im Testlauf steht im *Protokoll* nur „würde …“.
5. **Beobachten:** *Positionen* zeigt je Coin **HALTEN / VERKAUFEN**, den **Halte-Check** („Lohnt sich Halten?“) und den Stop. Stimmt der Einstiegspreis nicht (Convert/Apple Pay): Coin auswählen → *Einstiegspreis korrigieren*.
6. Fehlt ein Coin: **Positionen → Konto-Diagnose**.

## 3. Einen Coin verkaufen

### Wann?
- Die Positionskarte zeigt **VERKAUFEN** (Stop/Ziel erreicht, oder Verkaufssignal bei kurzfristigen Positionen).
- Der Halte-Check sagt **„Eher verkaufen“** (nur ein Hinweis, kein Zwang).
- Du willst Gewinn mitnehmen oder das Geld brauchen.

### Weg A – von Hand in der Binance-App (immer möglich)
1. **Prüfe, ob offene Aufträge des Wächters laufen:** Binance → *Trade (Spot)* → *Offene Aufträge*. Ein OCO-Auftrag (Stop + Ziel) **bindet deine Coins** – verkaufen geht erst, wenn du ihn **abbrichst**.
2. **Verkaufen:** *Trade → Spot* → Paar z. B. **XRP/USDT** → Reiter **Verkaufen** → **Market (Markt)** → Menge 100 % → *XRP verkaufen*. Alternativ **Convert** (XRP → USDT oder EUR; ohne Gebühr, aber mit Preisaufschlag – Angebot vor Bestätigung ansehen).
3. **Sofort danach** im Programm „Jetzt aktualisieren“ – die Position verschwindet, der Wächter räumt seinen Eintrag auf.
4. ⚠ **Hast du den Stop-Auftrag abgebrochen, aber nicht verkauft**, setzt der Wächter ihn beim nächsten Lauf (alle 5 Min) wieder. Entweder gleich verkaufen oder den Wächter vorher unter *Einstellungen → Wächter* ausschalten.

### Weg B – automatisch durch den Wächter
- **Scharf schalten:** *Einstellungen → Wächter*: Testlauf abwählen → *Speichern & anwenden* → Sicherheitsabfrage bestätigen. Voraussetzung: API-Key mit „Spot-Handel“ (ohne Auszahlung), die Coins liegen im **Spot-Wallet** (nicht in Earn/Funding).
- **Was er dann tut:** Er legt Stop-Loss + Take-Profit bei Binance ab; wird einer erreicht, verkauft **Binance** selbst. Bei **kurzfristigen** Positionen verkauft er zusätzlich per Marktorder, wenn das Verkaufssignal erscheint. Bei **Langfrist**-Positionen (weiter Stop, Standard 15 %) verkauft er nur über den Stop.
- Jeder Wächter-Verkauf steht im *Protokoll* (Reiter oben) mit Grund und Ergebnis.
- Notbremse: *Einstellungen → Wächter* ausschalten.

### Und danach? (Geld auf dem Konto)
- Verkauft du gegen **USDT**, liegt das Geld als USDT bei Binance – du kannst damit später **ohne Kartengebühr** kaufen (Einstellung „Kaufweg: Spot (Guthaben im Konto)“, Gebühr ca. 0,1 %).
- Auszahlung in Euro: *Auszahlen/Withdraw* bei Binance – welche Wege für dich angeboten werden, siehst du dort (Einzahlungswege waren bei dir eingeschränkt, bei Auszahlungen kann es ähnlich sein).
- Verkäufe können **steuerlich relevant** sein (in Deutschland u. a. Haltefristen). Das ist keine Steuerberatung – dokumentiere deine Geschäfte (Binance bietet einen Transaktionsverlauf zum Export).

## 4. Wächter: Testlauf oder scharf?
| | Testlauf (Standard) | Scharf |
|---|---|---|
| Orders an Binance | keine | Stop-Loss/Take-Profit, ggf. Verkauf |
| Protokoll | „[DRY-RUN] würde …“ | „Schutz gesetzt“, „VERKAUFT …“ |
| Empfehlung | mehrere Tage beobachten | danach mit kleinen Beträgen |

## 5. Häufige Fragen
- **Kauft das Programm selbst?** Nie.
- **Ich habe von Hand verkauft – muss ich im Programm etwas tun?** Nein, nur aktualisieren.
- **PC aus?** Bereits hinterlegte Stop-/Ziel-Aufträge bei Binance bleiben aktiv; neue Käufe werden erst bei laufendem Programm abgesichert.
- **Fehler „Timestamp … ahead of server time“?** Ab v1.1.2 behoben; ältere Version: Windows-Uhr synchronisieren.

Keine Anlageberatung. Verluste bis zum Totalverlust sind möglich.
