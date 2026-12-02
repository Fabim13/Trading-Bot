import threading
import tkinter as tk
from tkinter import messagebox, ttk

from trading_bot import settings as st

from .theme import C, font
from .widgets import Card, ScrollFrame

PROFILE_TXT = {
    "sehr vorsichtig": "Max. 0,5 % deines Budgets Verlust pro Trade · höchstens 2 Positionen · nur sehr starke Signale (Bewertung ab 4)",
    "vorsichtig": "Max. 1 % Verlust pro Trade · höchstens 2 Positionen · starke Signale (Bewertung ab 3)  – Standard",
    "ausgewogen": "Max. 1,5 % Verlust pro Trade · bis zu 3 Positionen · starke Signale (Bewertung ab 3)",
}


class SettingsView(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.sf = ScrollFrame(self)
        self.sf.pack(fill="both", expand=True)
        self.v = {}
        self._build(self.sf.inner)

    # ---- Bausteine ----
    def _sec(self, root, title, sub=""):
        tk.Label(root, text=title.upper(), font=font(9, "bold"), fg=C["mute"], bg=C["bg"]).pack(anchor="w", padx=18, pady=(20, 4))
        card = Card(root)
        card.pack(fill="x", padx=14)
        body = tk.Frame(card, bg=C["card"])
        body.pack(fill="x", padx=16, pady=12)
        body.columnconfigure(1, weight=1)
        body._r = 0
        if sub:
            tk.Label(body, text=sub, font=font(9), fg=C["mute"], bg=C["card"], wraplength=820, justify="left").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
            body._r = 1
        return body

    def _row(self, body, text, widget, hint=""):
        r = body._r
        tk.Label(body, text=text, font=font(10), fg=C["text"], bg=C["card"]).grid(row=r, column=0, sticky="w", padx=(0, 16), pady=5)
        widget.grid(row=r, column=1, sticky="w", pady=5)
        if hint:
            tk.Label(body, text=hint, font=font(9), fg=C["mute"], bg=C["card"], wraplength=520, justify="left").grid(row=r, column=2, sticky="w", padx=14)
        body._r += 1

    def _check(self, body, key, text, hint=""):
        self.v[key] = tk.BooleanVar()
        w = ttk.Checkbutton(body, text=text, variable=self.v[key])
        r = body._r
        w.grid(row=r, column=0, columnspan=2, sticky="w", pady=4)
        if hint:
            tk.Label(body, text=hint, font=font(9), fg=C["mute"], bg=C["card"], wraplength=520, justify="left").grid(row=r, column=2, sticky="w", padx=14)
        body._r += 1

    def _build(self, root):
        for k in ("budget_eur", "api_key", "api_secret", "top_coins", "symbols", "blacklist", "ignore_assets", "refresh_minutes",
                  "risk_profile", "coin_mode", "max_coin_price_eur", "prefer_coin_price_eur", "min_volume_musd", "purchase_min_eur", "purchase_max_eur", "coins_per_purchase", "buy_route", "buy_fee_pct", "longterm_mode", "longterm_assets", "longterm_stop_pct", "longterm_risk_pct", "strategy_mode", "greed_limit", "instalments", "tax_days", "freigrenze_eur", "instalment_days", "token_unlocks", "font_size", "prot_stop_count", "prot_drawdown_pct", "prot_cooldown_days", "target_weights", "savings_eur", "savings_interval"):
            self.v[k] = tk.StringVar()
        b = self._sec(root, "Darstellung", "Schriftgröße der ganzen Oberfläche. Die Änderung wirkt nach einem Neustart des Programms.")
        self._row(b, "Schriftgröße", ttk.Combobox(b, textvariable=self.v["font_size"], values=["klein", "normal", "groß", "sehr groß"], state="readonly", width=14), "„groß“ hilft bei kleinen Bildschirmen mit hoher Auflösung oder wenn dir Texte zu klein sind.")

        b = self._sec(root, "Budget & Risiko", "Daraus berechnet der Assistent jeden Kaufbetrag. Beispiel: 100 EUR Budget, Profil „vorsichtig“ → ein Stop-Loss kostet dich höchstens ca. 1 EUR.")
        self._row(b, "Budget (EUR)", ttk.Entry(b, textvariable=self.v["budget_eur"], width=12), "Gesamtbetrag, den du einsetzen willst (mind. 10).")
        cb = ttk.Combobox(b, textvariable=self.v["risk_profile"], values=list(st.RISK_PROFILES), state="readonly", width=18)
        self._row(b, "Risikoprofil", cb)
        self.prof = tk.Label(b, text="", font=font(9), fg=C["acc"], bg=C["card"], wraplength=800, justify="left")
        self.prof.grid(row=b._r, column=0, columnspan=3, sticky="w")
        b._r += 1
        cb.bind("<<ComboboxSelected>>", lambda e: self.prof.configure(text=PROFILE_TXT.get(self.v["risk_profile"].get(), "")))

        b = self._sec(root, "Strategie", "Beides (Standard): Der Assistent prüft jeden Coin – lohnt sich Halten (etablierter Coin, Verkauf nur im Notfall) oder nur ein kurzer Trade? Halten hat Vorrang. Langfristig/Kurzfristig: nur eine der beiden Arten. Für kurze Signale ist an echten Daten kein Vorteil belegt.")
        sm = ttk.Combobox(b, textvariable=self.v["strategy_mode"], values=list(st.STRATEGY_MODES), state="readonly", width=18)
        self._row(b, "Strategie", sm)
        self._row(b, "Keine Käufe bei zu großer Gier ab Stimmungswert", ttk.Entry(b, textvariable=self.v["greed_limit"], width=8), "Bei extremer Gier (über diesem Wert, Standard 75) ist der Einstieg historisch schlecht – dann kommt kein Kaufvorschlag. 0 = aus.")
        self._row(b, "Kauf in Raten", ttk.Spinbox(b, from_=1, to=6, textvariable=self.v["instalments"], width=8), "Langfrist: Betrag auf so viele Käufe verteilen (z. B. alle 1–2 Wochen), um nicht zum Höchstkurs alles zu kaufen. Mindestens 5 € pro Rate.")

        self._row(b, "Abstand zwischen Raten (Tage)", ttk.Spinbox(b, from_=1, to=60, textvariable=self.v["instalment_days"], width=8), "Wann das Programm die nächste Rate als fällig anzeigt (z. B. 7 = wöchentlich). Es kauft nie selbst.")

        b = self._sec(root, "Sparplan-Erinnerung (optional)", "Regelmäßig investieren statt auf den „richtigen Zeitpunkt“ zu warten. Das Programm erinnert dich, wenn ein Termin fällig ist, und nennt den passenden Coin. Gekauft wird von dir.")
        self._check(b, "savings_on", "Sparplan-Erinnerung einschalten", "Auf der Übersicht erscheint eine Karte, sobald der Termin da ist (und ein Hinweisfenster, wenn das Programm läuft).")
        self._row(b, "Betrag je Termin (€)", ttk.Entry(b, textvariable=self.v["savings_eur"], width=10), "Mindestens 5 €.")
        self._row(b, "Rhythmus", ttk.Combobox(b, textvariable=self.v["savings_interval"], values=["wöchentlich", "alle 2 Wochen", "monatlich"], state="readonly", width=16), "Nach „Erledigt“ beginnt der nächste Zeitraum.")

        b = self._sec(root, "Zielverteilung (optional)", "Lege fest, wie viel Prozent deines Depots in welchem Coin liegen sollen. Das Programm zeigt die Abweichung und welcher Coin als Nächstes aufgestockt werden sollte. Es kauft und verkauft nie selbst.")
        self._row(b, "Zielanteile", ttk.Entry(b, textvariable=self.v["target_weights"], width=58), "Z. B. „BTC 40; ETH 30; XRP 30“ (Coin, Prozent; Summe höchstens 100). Leer = keine Zielverteilung.")

        b = self._sec(root, "Schutzregeln für Kaufvorschläge", "Halten das Programm davon ab, in einer schlechten Phase zum Kaufen zu drängen. Sie betreffen nur Vorschläge – dein eigenes Handeln und der Wächter bleiben unberührt.")
        self._check(b, "protections_on", "Schutzregeln aktiv", "Aus = alle drei Regeln ausgeschaltet.")
        self._row(b, "Stopp-Serie (Anzahl)", ttk.Spinbox(b, from_=0, to=20, textvariable=self.v["prot_stop_count"], width=8), "So viele Notfall-Stops in 14 Tagen → 7 Tage keine Kaufvorschläge. 0 = aus.")
        self._row(b, "Drawdown-Bremse (%)", ttk.Entry(b, textvariable=self.v["prot_drawdown_pct"], width=8), "Fällt dein Depot um so viel vom 30-Tage-Höchststand (Käufe/Verkäufe herausgerechnet), pausieren die Vorschläge. 0 = aus.")
        self._row(b, "Abkühlzeit nach Verkauf (Tage)", ttk.Entry(b, textvariable=self.v["prot_cooldown_days"], width=8), "Ein von dir/vom Wächter verkaufter Coin wird so lange nicht wieder vorgeschlagen. 0 = aus.")

        b = self._sec(root, "Steuer-Hinweise (Deutschland)", "Zeigt je Position, ab wann der Gewinn steuerfrei ist (Haltefrist je Kauf, FIFO), und warnt vor dem Verkauf. Keine Steuerberatung; Gesetze können sich ändern – darum sind die Werte einstellbar.")
        self._check(b, "tax_info", "Steuer-Hinweise anzeigen", "Aus = keine Haltefrist-Anzeige und keine Verkaufswarnung.")
        self._row(b, "Haltefrist (Tage)", ttk.Entry(b, textvariable=self.v["tax_days"], width=8), "Standard 365 (§ 23 EStG: ein Jahr). Staking/Earn verlängert die Frist laut BMF-Schreiben 2022 nicht.")
        self._row(b, "Freigrenze (€ pro Jahr)", ttk.Entry(b, textvariable=self.v["freigrenze_eur"], width=8), "Standard 1 000 €: Bleiben alle privaten Veräußerungsgewinne eines Jahres darunter, sind sie steuerfrei; darüber ist der GANZE Betrag steuerpflichtig.")

        b = self._sec(root, "Kaufbetrag & Gebühren", "Standard: Du kaufst pro Kauf EINEN Coin für 15–50 €. Der Assistent schlägt den besten Coin vor, in ganzen Euro. Wählst du mehr als einen Coin pro Kauf, wird der Gesamtbetrag auf die besten Coins verteilt. Die Kaufgebühr fließt in alle Gewinnchancen ein.")
        r = tk.Frame(b, bg=C["card"])
        ttk.Entry(r, textvariable=self.v["purchase_min_eur"], width=7).pack(side="left")
        tk.Label(r, text="  bis  ", font=font(10), fg=C["mute"], bg=C["card"]).pack(side="left")
        ttk.Entry(r, textvariable=self.v["purchase_max_eur"], width=7).pack(side="left")
        tk.Label(r, text="  EUR", font=font(10), fg=C["mute"], bg=C["card"]).pack(side="left")
        self._row(b, "Betrag pro Kauf", r, "bei einem Coin: so viel kaufst du von diesem Coin (mind. 5 EUR wegen Binance-Mindestorder)")
        self._row(b, "Coins pro Kauf", ttk.Spinbox(b, from_=1, to=5, textvariable=self.v["coins_per_purchase"], width=6), "1 = ein Coin (Standard) · 2–5 = Betrag auf die besten Coins verteilen")
        rt = ttk.Combobox(b, textvariable=self.v["buy_route"], values=list(st.BUY_ROUTES), state="readonly", width=32)
        self._row(b, "Wie kaufst du?", rt)
        rt.bind("<<ComboboxSelected>>", lambda e: self.v["buy_fee_pct"].set(str(st.BUY_ROUTES[self.v["buy_route"].get()])) if st.BUY_ROUTES.get(self.v["buy_route"].get()) is not None else None)
        self._row(b, "Kaufgebühr (%)", ttk.Entry(b, textvariable=self.v["buy_fee_pct"], width=8),
                  "Apple Pay: bei dir ca. 2 % (0,30 € auf 15 €), Karten-Einzahlung 3,6–4,1 % – Anzeige vor Bestätigung prüfen. „Spot“ = Kauf vom Guthaben, das schon im Konto liegt (ca. 0,1 %): Der Assistent prüft dein Guthaben und zeigt, wie viel noch fehlt.")
        tk.Label(b, text="Hinweis: Je höher die Gebühr, desto weniger lohnen kurze Trades – ab etwa 80 % des Kursziels (bei Karten-Einzahlung 3,6–4,1 % der Fall) schlägt der Assistent nur noch langfristig sinnvolle Käufe vor (siehe Halte-Check). Gibt es bei Binance einen günstigeren Einzahlungsweg für dich, wähle „Spot (Guthaben im Konto)“.",
                 font=font(9), fg=C["warn"], bg=C["card"], wraplength=820, justify="left").grid(row=b._r, column=0, columnspan=3, sticky="w", pady=(6, 0))
        b._r += 1

        b = self._sec(root, "Binance-Zugang", "Optional, aber empfohlen: damit liest der Assistent deine Coins und Einkaufspreise selbst. Anleitung: Reiter „Hilfe“. Key NUR mit „Lesen“ (+ „Spot-Handel“ für den Wächter), NIE mit Auszahlung.")
        self._row(b, "API-Key", ttk.Entry(b, textvariable=self.v["api_key"], width=58))
        self.secret = ttk.Entry(b, textvariable=self.v["api_secret"], width=58, show="•")
        self._row(b, "API-Secret", self.secret, "Wird verschlüsselt gespeichert.")
        row = tk.Frame(b, bg=C["card"])
        self.show = tk.BooleanVar()
        ttk.Checkbutton(row, text="Secret anzeigen", variable=self.show, command=lambda: self.secret.configure(show="" if self.show.get() else "•")).pack(side="left")
        ttk.Button(row, text="Verbindung testen", command=self._test).pack(side="left", padx=14)
        ttk.Button(row, text="Alles prüfen …", command=self._selfcheck).pack(side="left")
        ttk.Button(row, text="Fehlerbericht speichern …", command=self.app.save_report).pack(side="left", padx=14)
        self._row(b, "", row)
        row2 = tk.Frame(b, bg=C["card"])
        row2.grid(row=b._r, column=0, columnspan=3, sticky="w", pady=(6, 0))
        b._r += 1
        ttk.Button(row2, text="Einstellungen & Daten sichern …", command=self.app.make_backup).pack(side="left")
        ttk.Button(row2, text="Sicherung wiederherstellen …", command=self.app.restore_backup).pack(side="left", padx=14)
        tk.Label(row2, text="Die Sicherung enthält keine API-Schlüssel.", font=font(9), fg=C["mute"], bg=C["card"]).pack(side="left")

        b = self._sec(root, "Welche Coins werden geprüft?")
        r1 = tk.Frame(b, bg=C["card"])
        ttk.Radiobutton(r1, text="Automatisch: die liquidesten Coins von Binance", variable=self.v["coin_mode"], value="auto").pack(anchor="w")
        ttk.Radiobutton(r1, text="Eigene Liste", variable=self.v["coin_mode"], value="list").pack(anchor="w")
        self._row(b, "Auswahl", r1)
        self._row(b, "Anzahl (automatisch)", ttk.Spinbox(b, from_=5, to=100, increment=5, textvariable=self.v["top_coins"], width=8), "z. B. 30 = Top 30 nach 24h-Handelsvolumen")
        pr = tk.Frame(b, bg=C["card"])
        ttk.Entry(pr, textvariable=self.v["max_coin_price_eur"], width=7).pack(side="left")
        tk.Label(pr, text=" € höchstens · bevorzugt unter ", font=font(10), fg=C["mute"], bg=C["card"]).pack(side="left")
        ttk.Entry(pr, textvariable=self.v["prefer_coin_price_eur"], width=7).pack(side="left")
        tk.Label(pr, text=" €", font=font(10), fg=C["mute"], bg=C["card"]).pack(side="left")
        self._row(b, "Preis pro Coin (Stück)", pr, "Nur Coins, bei denen EIN Stück höchstens so viel kostet (0 = keine Grenze). Bei Gleichstand der Bewertung kommen Coins unter dem bevorzugten Preis zuerst. Achtung: Der Stückpreis sagt nichts darüber, ob ein Coin „billig“ ist – siehe Hilfe.")
        self._row(b, "Mindest-Handelsvolumen", ttk.Entry(b, textvariable=self.v["min_volume_musd"], width=8), "in Mio USDT pro Tag. Standard 10. Höher = nur sehr liquide Coins (in ruhigen Märkten oft nur wenige), niedriger = mehr Coins.")
        self._row(b, "Eigene Liste", ttk.Entry(b, textvariable=self.v["symbols"], width=58), "Kommagetrennt, z. B. BTCUSDT, ETHUSDT, SOLUSDT")
        self._row(b, "Nie vorschlagen", ttk.Entry(b, textvariable=self.v["blacklist"], width=58), "z. B. DOGEUSDT")
        self._row(b, "Nie anfassen (Langzeit)", ttk.Entry(b, textvariable=self.v["ignore_assets"], width=58), "z. B. BTC, ETH – dafür gibt es weder Verkaufstipps noch automatischen Verkauf")

        b = self._sec(root, "Wächter (sichert & verkauft – kauft nie)", "Braucht einen API-Key mit „Lesen“ + „Spot-Handel“ (ohne Auszahlung).")
        pr = tk.Frame(b, bg=C["card"])
        ttk.Button(pr, text="Schutzaufträge prüfen (nichts wird aufgegeben) …", command=self._probe).pack(side="left")
        tk.Label(pr, text="Prüft bei Binance, ob die geplanten Stop-/Gewinn-Aufträge angenommen würden – vor dem Scharfschalten.", font=font(9), fg=C["mute"], bg=C["card"]).pack(side="left", padx=10)
        self._row(b, "Probelauf", pr)
        self._check(b, "guardian_on", "Wächter einschalten", "Setzt Stop-Loss + Take-Profit bei Binance für deine Coins.")
        self._check(b, "dry_run", "Testlauf: nur anzeigen, KEINE Orders senden", "Erst nach einer Testphase ausschalten!")
        self._check(b, "auto_sell_on_signal", "Bei Verkaufssignal selbst verkaufen", "Aus = nur Stop-Loss/Take-Profit bei Binance.")

        b = self._sec(root, "Langfrist-Modus", "Für Coins, die du bewusst länger hältst (z. B. weil die Kaufgebühr kurzfristige Gewinne auffrisst): weiter Schutz-Stop statt enger Stops, kein Verkauf bei Kurzfrist-Signalen, kein enges Kursziel.")
        lm = ttk.Combobox(b, textvariable=self.v["longterm_mode"], values=list(st.LONGTERM_MODES), state="readonly", width=18)
        self._row(b, "Langfrist-Modus", lm, "automatisch = wenn die Kaufgebühr das kurzfristige Ziel auffrisst (bei Kartenkauf der Fall) · immer · nie")
        self._row(b, "Weiter Stop (%)", ttk.Entry(b, textvariable=self.v["longterm_stop_pct"], width=8), "Notfall-Abstand zum Einstieg bzw. Höchstkurs. Standard 50 % – enge Stops lösten an echten Daten fast immer aus und kosteten Rendite.")
        self._row(b, "Immer Langfrist für", ttk.Entry(b, textvariable=self.v["longterm_assets"], width=40), "Optional, z. B. SOL, ETH")
        self._row(b, "Max. Verlust beim Stop (% vom Budget)", ttk.Entry(b, textvariable=self.v["longterm_risk_pct"], width=8),
                  "Bestimmt die Kaufgröße: Betrag = Budget × Risiko ÷ Stop. Beispiel: 100 € × 10 % ÷ 50 % = 20 €. Mehr Risiko = größere Käufe (max. dein Kaufbetrag-Rahmen).")
        b._r += 0

        b = self._sec(root, "Analyse")
        self._check(b, "news_on", "Nachrichten-Warnungen", "Prüft Binance-Ankündigungen (Delisting, Monitoring-Tag) und Krypto-News auf Hack, Klage, Insolvenz. Binance-Delisting sperrt den Kaufvorschlag, alles andere ist nur ein Hinweis mit Link.")
        self._row(b, "Token-Freischaltungen", ttk.Entry(b, textvariable=self.v["token_unlocks"], width=58), "Eigene Liste bekannter Termine, z. B. „SUI 15.12.2026 4; ARB 16.03.2027 2,1“ (Coin, Datum, optional % der Umlaufmenge; getrennt durch Semikolon). Termine findest du kostenlos auf defillama.com/unlocks/calendar oder tokenomist.ai – einen kostenlosen Datenfeed gibt es nicht. Das Programm warnt 30 Tage vorher.")
        self._check(b, "notify_popup", "Hinweisfenster bei wichtigen Ereignissen", "Kleines Fenster unten rechts bei neuem Kaufvorschlag, Verkaufshinweis oder Delisting-Warnung – solange das Programm läuft.")
        self._check(b, "autostart", "Beim Windows-Start öffnen (minimiert)", "Trägt das Programm im Autostart des aktuellen Benutzers ein. Nur bei der installierten .exe unter Windows.")
        self._check(b, "update_check", "Beim Start auf neue Programmversion prüfen", "Fragt öffentlich bei GitHub nach dem neuesten Release und zeigt nur einen Hinweis mit Link – es wird nichts heruntergeladen.")
        self._check(b, "coin_info", "Coin-Steckbrief (CoinGecko)", "Marktkapitalisierung, Umlaufmenge, Verwässerung und Allzeithoch je Coin – nur beschreibend. Benötigt Internet; ohne Zugriff fehlt nur der Steckbrief.")
        self._check(b, "use_extras", "Zusatzdaten nutzen", "Handelsmenge, Stärke des Trends, größerer Zeitrahmen, Bitcoin, Stimmung der Anleger, Wetten mit geliehenem Geld, Kauf- und Verkaufsaufträge")
        self._check(b, "use_model", "Wahrscheinlichkeitsmodell nutzen", "Prüft sich selbst und wird bei fehlender Güte ignoriert.")
        self._check(b, "use_atr_stops", "Stops nach Schwankung (ATR)", "Aus = feste Prozentwerte.")
        self._row(b, "Aktualisierung (Minuten)", ttk.Spinbox(b, from_=1, to=60, textvariable=self.v["refresh_minutes"], width=8))

        bar = tk.Frame(root, bg=C["bg"])
        bar.pack(fill="x", padx=14, pady=24)
        ttk.Button(bar, text="Speichern & anwenden", style="Accent.TButton", command=self._save).pack(side="left")
        ttk.Button(bar, text="Änderungen verwerfen", command=lambda: self.load(self.app.settings)).pack(side="left", padx=10)

    # ---- Laden/Speichern ----
    def load(self, s):
        for k, var in self.v.items():
            var.set(s[k] if isinstance(var, tk.BooleanVar) else str(s[k]))
        self.prof.configure(text=PROFILE_TXT.get(s["risk_profile"], ""))

    def collect(self):
        s = dict(self.app.settings)
        for k, var in self.v.items():
            s[k] = var.get() if isinstance(var, tk.BooleanVar) else var.get().strip()
        try:
            for k in ("budget_eur", "purchase_min_eur", "purchase_max_eur", "buy_fee_pct", "longterm_stop_pct", "longterm_risk_pct", "coins_per_purchase", "min_volume_musd", "max_coin_price_eur", "prefer_coin_price_eur"):
                s[k] = float(str(s[k]).replace(",", "."))
            s["top_coins"], s["refresh_minutes"] = int(float(s["top_coins"])), int(float(s["refresh_minutes"]))
        except ValueError:
            pass
        return s

    def _save(self):
        s = self.collect()
        errs = st.validate(s)
        if errs:
            messagebox.showwarning("Bitte prüfen", "\n".join("• " + e for e in errs))
            return
        if s["guardian_on"] and not s["dry_run"] and (self.app.settings["dry_run"] or not self.app.settings["guardian_on"]):
            if not messagebox.askyesno("Wächter scharf schalten?",
                                       "Der Wächter darf ab jetzt auf deinem ECHTEN Binance-Konto Stop-Loss/Take-Profit-Aufträge setzen und bei Verkaufssignal verkaufen.\n\n"
                                       "Er kauft nie. Hast du den Testlauf ausreichend beobachtet?", icon="warning"):
                return
        self.app.apply_settings(s)
        messagebox.showinfo("Gespeichert", "Einstellungen gespeichert und angewendet.")

    def _probe(self):
        s = self.collect()
        if not s["api_key"] or not s["api_secret"]:
            messagebox.showinfo("Schutzaufträge prüfen", "Bitte zuerst API-Key und Secret eintragen (mit Recht „Spot-Handel“).")
            return
        self.app.set_status("Prüfe Schutzaufträge bei Binance …")
        self.app.engine.probe()

    def _selfcheck(self):
        s = self.collect()
        self.app.set_status("Prüfe alle Datenquellen …")

        def work():
            from trading_bot import selfcheck, settings as st_
            from trading_bot.client import BinanceClient
            try:
                cfg = st_.to_config(s)
                c = BinanceClient(s["api_key"].strip(), s["api_secret"].strip(), testnet=False)
                res = selfcheck.run(cfg, c)
                self.app.q.put(("selfcheck", res))
            except Exception as e:
                self.app.q.put(("msg", "Prüfung nicht möglich", str(e)[:200]))
        threading.Thread(target=work, daemon=True).start()

    def _test(self):
        s = self.collect()
        if not s["api_key"] or not s["api_secret"]:
            messagebox.showinfo("Verbindung testen", "Bitte zuerst API-Key und Secret eintragen.")
            return
        self.app.set_status("Teste Verbindung …")

        def work():
            try:
                from trading_bot.client import BinanceClient
                c = BinanceClient(s["api_key"].strip(), s["api_secret"].strip(), testnet=False)
                bal = c.balances()
                w = c.withdrawals_enabled()
                msg = f"Verbindung OK. {len(bal)} Coin-Bestände gefunden."
                if w:
                    msg += "\n\nACHTUNG: Dieser Key erlaubt AUSZAHLUNGEN. Der Assistent lehnt ihn ab. Erstelle einen neuen Key ohne dieses Recht."
                elif w is None:
                    msg += "\n\nHinweis: Rechte konnten nicht geprüft werden."
                else:
                    msg += "\nKey-Rechte sind unbedenklich (keine Auszahlung)."
                self.app.q.put(("msg", "Verbindung testen", msg))
            except Exception as e:
                self.app.q.put(("msg", "Verbindung fehlgeschlagen", f"{str(e)[:300]}\n\nTipp: IP-Beschränkung und Berechtigung „Lesen“ prüfen (siehe Hilfe). Zeitabweichungen gleicht das Programm selbst aus; sollte die Windows-Uhr stark abweichen, bitte trotzdem synchronisieren."))
        threading.Thread(target=work, daemon=True).start()
