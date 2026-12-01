"""Verständliche Anzeigenamen für die Anzeichen (Faktoren) hinter einer Bewertung. Die internen Namen bleiben unverändert."""
FACTOR_LABELS = {
    "Trend": "Kurstrend", "Momentum": "Schwung", "RSI": "Stark gestiegen / gefallen", "Bollinger": "Ausreißer im Kurs",
    "Volumen": "Handelsmenge", "Trendstärke": "Stärke des Trends", "Kaufdruck": "Käufer gegen Verkäufer",
    "Mehr-Zeitraum-Trend": "Trend über mehrere Zeiträume", "Volatilitätsregime": "Schwankungsstärke",
    "Übergeordneter Trend": "Größerer Zeitrahmen", "Bitcoin-Trend": "Bitcoin", "Stimmung": "Stimmung der Anleger",
    "Funding": "Wetten mit geliehenem Geld", "Orderbuch": "Kauf- und Verkaufsaufträge", "Marktbreite": "Gesamtmarkt",
    "Crash-Filter": "Absturzschutz", "Futures-Basis (Info)": "Terminmarkt (nur Info)", "Open Interest (Info)": "Offene Wetten (nur Info)",
    "Langfrist-Trend": "Langer Trend", "Mittelfrist-Trend": "Mittlerer Trend", "30-Tage-Momentum": "Letzte 30 Tage", "90-Tage-Trend": "Letzte 90 Tage",
    "Stärke vs. Bitcoin": "Im Vergleich zu Bitcoin", "Abstand zum Hoch": "Abstand zum Höchststand", "Handelsinteresse": "Interesse am Coin",
    "Kurzfrist-Trend": "Kurzer Trend", "Modell": "Rechenmodell", "Etabliert": "Lange am Markt", "Marktbedeutung": "Bedeutung im Markt",
    "Einstiegszeitpunkt": "Einstiegszeitpunkt",
}


# Kurze Erklärungen, die erscheinen, wenn man mit der Maus über eine Beschriftung fährt
TIPS = {
    "Bewertung (Summe aller Anzeichen)": "Jedes Anzeichen gibt einen Pluspunkt (spricht für einen Kauf) oder Minuspunkt (spricht dagegen). Je höher die Summe, desto mehr spricht für einen Kauf. Keine Prognose.",
    "Chance, das Gewinnziel vor der Verlustgrenze zu erreichen": "So oft ging es bei ähnlichen Situationen in der Vergangenheit gut. Eine Wahrscheinlichkeit aus Vergangenheitsdaten – keine Garantie.",
    "Erwarteter Gewinn je Trade (Durchschnitt)": "Was bei solchen Trades in der Vergangenheit im Durchschnitt nach Gebühren herauskam. Ein Wert unter 0 bedeutet: im Schnitt Verlust.",
    "Trefferqualität des Rechenmodells (0,5 = Zufall)": "Wie gut die Statistik vergangene Fälle richtig vorhergesagt hat. 0,5 entspricht reinem Raten; deutlich darüber wäre brauchbar.",
    "Frühere Signale: Trefferquote": "Wie oft dasselbe Signal bei diesem Coin früher geklappt hat, im Vergleich zu dem, was auch zufällig passiert wäre.",
    "Üblicher Schwankungsbereich (in etwa 2 von 3 Fällen)": "Der Bereich, in dem der Kurs in etwa 2 von 3 Fällen bleibt. Eine Angabe zur Unsicherheit, keine Prognose.",
    "Nur kaufen bis": "Der höchste Preis, bei dem der Vorschlag noch gilt. Ist der Kurs höher, lohnt der Kauf nach dieser Rechnung nicht mehr.",
    "Größter Verlust / Gewinnziel": "Der Verlust, wenn die Verlustgrenze (Stop-Loss) auslöst – und der Gewinn, wenn das Gewinnziel (Take-Profit) erreicht wird.",
    "Gebühren": "Beim Kauf zahlst du Gebühren. Der Kurs muss erst um diesen Wert steigen, bevor du wirklich im Plus bist (Kauf- und Verkaufsgebühr zusammen).",
    "Zuverlässigkeit des Coins": "Wertung von 0 bis 100: Wie lange gibt es den Coin, wie gut ist er handelbar, ist er im freien Fall? Ab 70 gilt er als geeignet zum Halten. Keine Renditeprognose.",
    "Kauf in Raten": "Statt alles auf einmal zu kaufen, verteilst du den Betrag auf mehrere Käufe im Abstand von Tagen. So kaufst du nicht alles zum Höchstkurs.",
    "Trend-Lage (keine Prognose)": "Beschreibt, wohin der Kurs zuletzt lief (aufwärts, seitwärts, abwärts). Es ist eine Beschreibung der Vergangenheit, keine Vorhersage.",
    "Steuer (Haltefrist)": "In Deutschland sind Gewinne aus Krypto nach einem Jahr Haltedauer steuerfrei (je Kauf einzeln). Orientierung, keine Steuerberatung.",
    "Ratenplan": "Dein Plan, einen Betrag in Teilen zu kaufen. Das Programm erkennt gekaufte Raten daran, dass dein Bestand wächst.",
    "Earn-Zins (flexibel)": "Zinsen, die Binance für Coins in „Simple Earn“ zahlt. Der Satz schwankt und ist nicht garantiert.",
    "Steckbrief": "Marktkapitalisierung (Gesamtwert aller Coins) und der Anteil, der schon im Umlauf ist. Nur zur Information.",
    "Typischer / schlimmster Rückgang": "Wie stark der Kurs in der Vergangenheit zwischendurch von einem Höchststand gefallen ist (typisch innerhalb von 180 Tagen / schlimmster Fall).",
    "Verlust bei allen Stops": "So viel würdest du verlieren, wenn bei ALLEN deinen Coins die Notfall-Verlustgrenze auslöst (Näherung, ohne Kurslücken).",
    "Langfrist-Vorschläge (90 Tage)": "Wie sich frühere Langfrist-Vorschläge nach 90 Tagen entwickelt haben – nach Gebühren und im Vergleich zu Bitcoin.",
    "Trefferquote der Vorschläge": "Wie oft frühere kurzfristige Vorschläge ihr Gewinnziel vor der Verlustgrenze erreicht haben.",
    "Budget genutzt": "Welcher Anteil deines Budgets gerade in Coins steckt.",
    "Offener Gewinn/Verlust": "Gewinn oder Verlust deiner Coins gegenüber dem Einstiegspreis – noch nicht verkauft, also nicht realisiert.",
}
