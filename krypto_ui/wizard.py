import tkinter as tk
from tkinter import messagebox, ttk

from trading_bot import settings as st

from .settings_view import PROFILE_TXT
from .theme import C, font
from .widgets import Card


class Wizard(tk.Toplevel):
    """Einrichtungsassistent beim ersten Start."""
    PAGES = ["Willkommen", "Budget & Risiko", "Binance-Zugang", "Coins", "Wächter", "Fertig"]

    def __init__(self, app, on_done):
        super().__init__(app)
        self.app, self.on_done = app, on_done
        self.s = dict(app.settings)
        self.title("Einrichtung – Krypto-Assistent")
        self.configure(bg=C["bg"])
        self.geometry("720x620")
        self.resizable(False, False)
        self.transient(app)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.i = 0
        self.vars = {}
        self.head = tk.Label(self, text="", font=font(9, "bold"), fg=C["acc"], bg=C["bg"])
        self.head.pack(anchor="w", padx=26, pady=(22, 0))
        self.title_l = tk.Label(self, text="", font=font(19, "bold"), fg=C["text"], bg=C["bg"])
        self.title_l.pack(anchor="w", padx=26, pady=(2, 10))
        self.body = Card(self)
        self.body.pack(fill="both", expand=True, padx=24, pady=4)
        nav = tk.Frame(self, bg=C["bg"])
        nav.pack(fill="x", padx=24, pady=16)
        self.back = ttk.Button(nav, text="Zurück", command=self._back)
        self.back.pack(side="left")
        self.next = ttk.Button(nav, text="Weiter", style="Accent.TButton", command=self._next)
        self.next.pack(side="right")
        self._show()

    def _var(self, key, kind=tk.StringVar):
        v = kind(value=self.s[key] if kind is not tk.StringVar else str(self.s[key]))
        self.vars[key] = v
        return v

    def _text(self, parent, txt, fg=None, size=10, **kw):
        tk.Label(parent, text=txt, font=font(size), fg=fg or C["text"], bg=C["card"], wraplength=620, justify="left", anchor="w", **kw).pack(anchor="w", padx=22, pady=(0, 8))

    def _show(self):
        for c in self.body.winfo_children():
            c.destroy()
        b = self.body
        self.head.configure(text=f"SCHRITT {self.i + 1} VON {len(self.PAGES)}")
        self.title_l.configure(text=self.PAGES[self.i])
        self.back.state(["disabled"] if self.i == 0 else ["!disabled"])
        self.next.configure(text="Fertigstellen" if self.i == len(self.PAGES) - 1 else "Weiter")
        tk.Frame(b, height=14, bg=C["card"]).pack()
        if self.i == 0:
            self._text(b, "Dieser Assistent prüft viele Kryptowährungen bei Binance und schlägt dir Käufe vor – mit Betrag, Höchstpreis, Stop-Loss und Ziel.")
            self._text(b, "Du entscheidest und kaufst selbst (z. B. per Apple Pay). Das Programm kann nicht kaufen.")
            self._text(b, "Die Einrichtung dauert zwei Minuten. Du brauchst: dein Budget und – optional – einen Binance-API-Key (Anleitung im Reiter „Hilfe“).")
            self._text(b, "Wichtig: Keine Anlageberatung. Kurse lassen sich nicht sicher vorhersagen, Verluste bis zum Totalverlust sind möglich. Setze nur Geld ein, dessen Verlust du verkraftest.", fg=C["warn"])
            self.vars["ok"] = tk.BooleanVar()
            ttk.Checkbutton(b, text="Ich habe das verstanden.", variable=self.vars["ok"]).pack(anchor="w", padx=22, pady=10)
        elif self.i == 1:
            self._text(b, "Wie viel Geld willst du insgesamt einsetzen? Daraus berechnet der Assistent alle Kaufbeträge.")
            f = tk.Frame(b, bg=C["card"])
            f.pack(anchor="w", padx=22, pady=6)
            tk.Label(f, text="Budget (EUR):", font=font(10), fg=C["text"], bg=C["card"]).pack(side="left")
            ttk.Entry(f, textvariable=self._var("budget_eur"), width=10).pack(side="left", padx=10)
            self._text(b, "Risikoprofil – bestimmt, wie viel du pro Trade höchstens verlierst:", pady=(14, 0)) if False else None
            f2 = tk.Frame(b, bg=C["card"])
            f2.pack(anchor="w", padx=22, pady=(10, 0))
            tk.Label(f2, text="Typischer Kaufbetrag pro Coin:", font=font(10), fg=C["text"], bg=C["card"]).pack(side="left")
            ttk.Entry(f2, textvariable=self._var("min_position_eur"), width=6).pack(side="left", padx=(10, 4))
            tk.Label(f2, text="bis", font=font(10), fg=C["mute"], bg=C["card"]).pack(side="left")
            ttk.Entry(f2, textvariable=self._var("max_position_eur"), width=6).pack(side="left", padx=4)
            tk.Label(f2, text="EUR", font=font(10), fg=C["mute"], bg=C["card"]).pack(side="left")
            f3 = tk.Frame(b, bg=C["card"])
            f3.pack(anchor="w", padx=22, pady=(8, 0))
            tk.Label(f3, text="Kaufgebühr (%):", font=font(10), fg=C["text"], bg=C["card"]).pack(side="left")
            ttk.Entry(f3, textvariable=self._var("buy_fee_pct"), width=6).pack(side="left", padx=10)
            tk.Label(f3, text="Apple Pay bei dir ca. 2 %, Karten-Einzahlung 3,6–4,1 %, Spot ca. 0,1 %", font=font(9), fg=C["mute"], bg=C["card"]).pack(side="left")
            tk.Label(b, text="Risikoprofil – bestimmt, wie viel du pro Trade höchstens verlierst:", font=font(10), fg=C["text"], bg=C["card"]).pack(anchor="w", padx=22, pady=(16, 4))
            v = self._var("risk_profile")
            self.pt = tk.Label(b, text=PROFILE_TXT[self.s["risk_profile"]], font=font(9), fg=C["acc"], bg=C["card"], wraplength=620, justify="left")
            for p in st.RISK_PROFILES:
                ttk.Radiobutton(b, text=p.capitalize(), variable=v, value=p, command=lambda: self.pt.configure(text=PROFILE_TXT[v.get()])).pack(anchor="w", padx=36, pady=2)
            self.pt.pack(anchor="w", padx=22, pady=(10, 0))
        elif self.i == 2:
            self._text(b, "Mit einem Binance-API-Key liest der Assistent deine Coins und deinen Einkaufspreis selbst. Das ist optional – ohne Key trägst du Käufe von Hand ein.")
            self._text(b, "Der Key darf NUR „Lesen“ (und für den Wächter „Spot-Handel“) erlauben – niemals Auszahlungen. Schritt-für-Schritt-Anleitung: Reiter „Hilfe“.", fg=C["warn"])
            for lab, key, show in (("API-Key", "api_key", ""), ("API-Secret", "api_secret", "•")):
                f = tk.Frame(b, bg=C["card"])
                f.pack(anchor="w", padx=22, pady=4, fill="x")
                tk.Label(f, text=lab, width=12, anchor="w", font=font(10), fg=C["text"], bg=C["card"]).pack(side="left")
                ttk.Entry(f, textvariable=self._var(key), width=52, show=show).pack(side="left")
            self._text(b, "Leer lassen = ohne Konto starten (später in den Einstellungen nachtragbar).", fg=C["mute"], size=9)
        elif self.i == 3:
            self._text(b, "Welche Coins soll der Assistent prüfen?")
            v = self._var("coin_mode")
            ttk.Radiobutton(b, text="Automatisch: die liquidesten Coins von Binance (empfohlen)", variable=v, value="auto").pack(anchor="w", padx=36, pady=3)
            f = tk.Frame(b, bg=C["card"])
            f.pack(anchor="w", padx=56, pady=2)
            tk.Label(f, text="Anzahl:", font=font(10), fg=C["text"], bg=C["card"]).pack(side="left")
            ttk.Spinbox(f, from_=5, to=100, increment=5, textvariable=self._var("top_coins"), width=6).pack(side="left", padx=8)
            ttk.Radiobutton(b, text="Eigene Liste:", variable=v, value="list").pack(anchor="w", padx=36, pady=(12, 3))
            ttk.Entry(b, textvariable=self._var("symbols"), width=56).pack(anchor="w", padx=56)
            self._text(b, "z. B. BTCUSDT, ETHUSDT, SOLUSDT", fg=C["mute"], size=9, pady=(4, 0)) if False else tk.Label(b, text="z. B. BTCUSDT, ETHUSDT, SOLUSDT", font=font(9), fg=C["mute"], bg=C["card"]).pack(anchor="w", padx=56)
        elif self.i == 4:
            has_key = bool(self.s["api_key"])
            self._text(b, "Der Wächter sichert deine Coins automatisch mit Stop-Loss und Take-Profit bei Binance ab (wirkt auch bei ausgeschaltetem PC) und darf bei Verkaufssignal verkaufen. Er kauft nie.")
            self._text(b, "Er startet im TESTLAUF: Es werden keine Orders gesendet, du siehst im Protokoll nur, was er tun würde. Scharf schalten kannst du später in den Einstellungen.")
            ttk.Checkbutton(b, text="Wächter einschalten (Testlauf)", variable=self._var("guardian_on", tk.BooleanVar)).pack(anchor="w", padx=22, pady=8)
            if not has_key:
                self._text(b, "Hinweis: Ohne API-Key hat der Wächter nichts zu tun.", fg=C["mute"], size=9)
        else:
            self._text(b, "Alles bereit! Der Assistent startet jetzt die erste Marktprüfung. Das dauert etwa eine halbe Minute.")
            s = self.s
            summary = (f"Budget: {s['budget_eur']} EUR   ·   Profil: {s['risk_profile']}\n"
                       f"Coins: {'automatisch Top ' + str(s['top_coins']) if s['coin_mode'] == 'auto' else s['symbols']}\n"
                       f"Binance-Konto: {'verbunden (Key eingetragen)' if s['api_key'] else 'ohne Key (manuelle Positionen)'}\n"
                       f"Wächter: {'an – Testlauf' if s['guardian_on'] and s['api_key'] else 'aus'}")
            tk.Label(b, text=summary, font=font(10), fg=C["text"], bg=C["card2"], justify="left", anchor="w", padx=16, pady=12).pack(fill="x", padx=22, pady=8)
            self._text(b, "Alles lässt sich jederzeit im Reiter „Einstellungen“ ändern. Die Hilfe erklärt alle Zahlen.", fg=C["mute"], size=9)

    def _collect(self):
        for k, v in self.vars.items():
            if k in self.s:
                self.s[k] = v.get() if isinstance(v, tk.BooleanVar) else v.get().strip()
        try:
            for k in ("budget_eur", "min_position_eur", "max_position_eur", "buy_fee_pct"):
                self.s[k] = float(str(self.s[k]).replace(",", "."))
            self.s["top_coins"] = int(float(self.s["top_coins"]))
        except ValueError:
            pass

    def _next(self):
        if self.i == 0 and not self.vars["ok"].get():
            messagebox.showinfo("Einrichtung", "Bitte bestätige zuerst, dass du den Hinweis verstanden hast.", parent=self)
            return
        self._collect()
        errs = [e for e in st.validate(self.s) if (self.i == 1 and ("Budget" in e or "Kauf" in e)) or (self.i == 2 and "API" in e) or (self.i == 3 and "Coin" in e)]
        if errs:
            messagebox.showwarning("Bitte prüfen", "\n".join("• " + e for e in errs), parent=self)
            return
        if self.i == len(self.PAGES) - 1:
            self.s["first_run_done"] = True
            self.grab_release()
            self.destroy()
            self.on_done(self.s)
            return
        self.i += 1
        self._show()

    def _back(self):
        self._collect()
        self.i = max(0, self.i - 1)
        self._show()

    def _cancel(self):
        if messagebox.askyesno("Einrichtung abbrechen?", "Das Programm startet dann mit Standardwerten (Testlauf, ohne Konto).", parent=self):
            self.s["first_run_done"] = True
            self.grab_release()
            self.destroy()
            self.on_done(self.s)
