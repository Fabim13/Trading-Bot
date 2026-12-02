import csv
import os
import time
import tkinter as tk
from tkinter import messagebox, ttk

from trading_bot import holdings as hold
from trading_bot import coininfo as coininfo_mod
from trading_bot import depotcheck, rebalance
from trading_bot import onboarding
from trading_bot.plain import FACTOR_LABELS, TIPS
from trading_bot import plan as plan_mod
from trading_bot.portfolio import portfolio_risk

from .theme import C, blend, font
from .widgets import Card, CardGrid, ScrollFrame, badge, draw_spark, fmt_price, fmt_qty, kv_row, levels, signed_color, smooth_text, spark, tip

SIGNAL_TXT = {"KAUFEN": "KAUFEN", "BUY-Signal": "Kauf (Limit)", "HOLD": "abwarten", "SELL": "meiden/verkaufen", "FEHLER": "Fehler"}


def section(parent, text, count=None):
    f = tk.Frame(parent, bg=C["bg"])
    f.pack(fill="x", padx=14, pady=(22, 2))
    tk.Label(f, text=text.upper(), font=font(9, "bold"), fg=C["mute"], bg=C["bg"]).pack(side="left")
    if count is not None:
        badge(f, str(count), "mute").pack(side="left", padx=8)


HOLD_COLOR = {"pos": C["pos"], "pos2": C["pos"], "mid": C["mute"], "neg": C["neg"], "na": C["mute"]}
HOLD_BADGE = {"pos": "pos", "pos2": "pos", "mid": "mute", "neg": "neg", "na": "mute"}


def hold_text(hv) -> str:
    return f"{hv.verdict}  ({hv.score:+d})" if hv.verdict != "Zu wenig Daten" else hv.verdict


# ------------------------------------------------------------------ Übersicht
def news_block(body, items):
    """Warnhinweise aus Nachrichten (Überschrift klickbar -> Browser). Beschreibend, keine Prognose."""
    import webbrowser
    for n in (items or [])[:2]:
        danger = n.level == "danger"
        box = tk.Frame(body, bg=C["negbg"] if danger else C["warnbg"])
        box.pack(fill="x", pady=(6, 0))
        tk.Label(box, text=("⛔ " if danger else "⚠ ") + (n.text or "Nachricht"), font=font(9, "bold"), fg=C["neg"] if danger else C["warn"],
                 bg=box["bg"], anchor="w", padx=8, pady=2, wraplength=330, justify="left").pack(fill="x")
        t = tk.Label(box, text=f"{n.source}: {n.title}", font=font(8), fg=C["mute"], bg=box["bg"], anchor="w", padx=8, wraplength=330, justify="left",
                     cursor="hand2" if n.url else "")
        t.pack(fill="x", pady=(0, 3))
        if n.url:
            t.bind("<Button-1>", lambda e, u=n.url: webbrowser.open(u))


class OverviewView(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.sf = ScrollFrame(self)
        self.sf.pack(fill="both", expand=True)

    def render(self, snap, cfg):
        y = self.sf.cv.yview()[0]
        sf = self.sf
        sf.clear()
        root = sf.inner
        for n in snap.notes:
            tk.Label(root, text="⚠  " + n, font=font(9), fg=C["warn"], bg=C["warnbg"], anchor="w", padx=12, pady=6,
                     wraplength=1000, justify="left").pack(fill="x", padx=14, pady=(10, 0))
        if getattr(snap, "pause", None):
            tk.Label(root, text="⏸  Kaufvorschläge pausieren: " + snap.pause[0], font=font(10, "bold"), fg=C["warn"], bg=C["warnbg"], anchor="w", padx=12, pady=8,
                     wraplength=1000, justify="left").pack(fill="x", padx=14, pady=(10, 0))
        sp = self.app.savings_status() if cfg.savings_on else None
        if sp:
            box = tk.Frame(root, bg=C["card"], highlightthickness=1, highlightbackground=C["pos"] if sp["due"] else C["line"])
            box.pack(fill="x", padx=14, pady=(10, 0))
            hd = tk.Frame(box, bg=C["card"])
            hd.pack(fill="x")
            if sp["due"]:
                best = snap.suggestions[0] if snap.suggestions else None
                rows_, nxt_ = rebalance.plan(snap.advices, rebalance.parse(cfg.target_weights)[0], snap.eur_rate)
                tk.Label(hd, text=f"💰 Sparplan fällig: {sp['eur']:.0f} €", font=font(11, "bold"), fg=C["pos"], bg=C["card"], padx=12, pady=8).pack(side="left")
                ttk.Button(hd, text="Später erinnern", command=lambda: self.app.savings_done(snooze=True)).pack(side="right", padx=6, pady=4)
                ttk.Button(hd, text="Erledigt – ich habe gekauft", style="Accent.TButton", command=self.app.savings_done).pack(side="right", padx=6, pady=4)
                if best:
                    msg = f"Passender Coin laut Programm: {best.symbol[:-4]} ({best.horizon and ('zum Halten' if best.horizon == 'lang' else 'kurzer Trade') or 'Vorschlag'}) – siehe Kaufvorschläge unten. Betrag: {sp['eur']:.0f} € (der Vorschlag nennt seinen eigenen Rahmen)."
                elif nxt_:
                    msg = f"Kein Kaufvorschlag im Moment. Laut Zielverteilung wäre {nxt_['coin']} dran (ca. {nxt_['buy_eur']:.0f} € bis zum Ziel)."
                else:
                    msg = "Im Moment gibt es keinen Kaufvorschlag, der alle Prüfungen besteht (oder Kaufpause). Das ist in Ordnung: Warte auf den nächsten Lauf oder kaufe ohne Vorschlag nur, wenn du es dir bewusst überlegt hast."
                tk.Label(box, text=msg, font=font(9), fg=C["text"], bg=C["card"], anchor="w", wraplength=960, justify="left", padx=14).pack(fill="x", pady=(0, 10))
            else:
                tk.Label(hd, text=f"💰 Sparplan: nächster Termin am {time.strftime('%d.%m.%Y', time.localtime(sp['next_ts'] / 1000))} ({sp['eur']:.0f} €)", font=font(10), fg=C["mute"], bg=C["card"], padx=12, pady=8).pack(side="left")
        if onboarding.pending(self.app.settings, cfg):
            box = tk.Frame(root, bg=C["card"], highlightthickness=1, highlightbackground=C["acc"])
            box.pack(fill="x", padx=14, pady=(10, 0))
            hd = tk.Frame(box, bg=C["card"])
            hd.pack(fill="x")
            tk.Label(hd, text="🚀 Erste Schritte", font=font(11, "bold"), fg=C["acc"], bg=C["card"], padx=12, pady=8).pack(side="left")
            ttk.Button(hd, text="Nicht mehr anzeigen", command=lambda: self.app.mark_done("onboarding_hidden")).pack(side="right", padx=10, pady=4)
            for key, done, title, hint, must in onboarding.steps(self.app.settings, cfg):
                row = tk.Frame(box, bg=C["card"])
                row.pack(fill="x", padx=12, pady=1)
                tk.Label(row, text="✔" if done else "○", font=font(11, "bold"), fg=C["pos"] if done else C["mute"], bg=C["card"], width=3).pack(side="left", anchor="n")
                col = tk.Frame(row, bg=C["card"])
                col.pack(side="left", fill="x", expand=True)
                tk.Label(col, text=title + ("" if must else "  (empfohlen)"), font=font(10, "bold" if not done else "normal"), fg=C["text"] if not done else C["mute"], bg=C["card"], anchor="w").pack(fill="x")
                if not done:
                    tk.Label(col, text=hint, font=font(9), fg=C["mute"], bg=C["card"], anchor="w", wraplength=900, justify="left").pack(fill="x")
            tk.Frame(box, height=8, bg=C["card"]).pack()
        if snap.since and snap.since[1] and not getattr(self, "_since_off", False):
            title, rows = snap.since
            box = tk.Frame(root, bg=C["accbg"])
            box.pack(fill="x", padx=14, pady=(10, 0))
            hd = tk.Frame(box, bg=C["accbg"])
            hd.pack(fill="x")
            tk.Label(hd, text="🕘 " + title, font=font(10, "bold"), fg=C["acc"], bg=C["accbg"], anchor="w", padx=12, pady=6).pack(side="left")
            ttk.Button(hd, text="Ausblenden", command=lambda: (setattr(self, "_since_off", True), self.render(snap, cfg))).pack(side="right", padx=10, pady=4)
            colors = {"pos": C["pos"], "neg": C["neg"], "warn": C["warn"], "info": C["text"]}
            for lvl, txt in rows[:12]:
                tk.Label(box, text="•  " + txt, font=font(9), fg=colors.get(lvl, C["text"]), bg=C["accbg"], anchor="w", padx=14, wraplength=1000, justify="left").pack(fill="x")
            tk.Frame(box, height=6, bg=C["accbg"]).pack()
        if snap.error:
            tk.Label(root, text="Daten gerade nicht abrufbar: " + snap.error + "  – nächster Versuch automatisch.",
                     font=font(10), fg=C["neg"], bg=C["negbg"], anchor="w", padx=12, pady=8, wraplength=1000, justify="left").pack(fill="x", padx=14, pady=(10, 0))
        u = snap.universe or {}
        if u.get("max_price_eur"):
            tk.Label(root, text=f"ℹ  Preisgrenze aktiv: nur Coins bis {u['max_price_eur']:g} € pro Stück. {u.get('price_filtered', 0)} liquide Coins wurden wegen des höheren Stückpreises ausgelassen "
                                f"(Einstellungen → Coins → Preis pro Coin).", font=font(9), fg=C["acc"], bg=C["accbg"], anchor="w", padx=12, pady=6,
                     wraplength=1000, justify="left").pack(fill="x", padx=14, pady=(10, 0))
        else:
            pass
        if u.get("mode") == "auto" and u.get("wanted") and snap.scanned < u["wanted"] * 0.7 and not u.get("fallback"):
            tk.Label(root, text=f"ℹ  Nur {snap.scanned} Coins geprüft (eingestellt: Top {u['wanted']}): Es erreichen aktuell nur {u.get('above_volume', snap.scanned)} Coins das Mindest-Handelsvolumen von "
                                f"{u['min_volume'] / 1e6:.0f} Mio USDT/Tag. Mehr Coins: Einstellungen → Coins → Mindest-Handelsvolumen senken.",
                     font=font(9), fg=C["acc"], bg=C["accbg"], anchor="w", padx=12, pady=6, wraplength=1000, justify="left").pack(fill="x", padx=14, pady=(10, 0))
        elif u.get("mode") == "list":
            tk.Label(root, text=f"ℹ  Es wird deine eigene Coin-Liste geprüft ({snap.scanned} Coins). Für mehr Auswahl: Einstellungen → Coins → „Automatisch“.",
                     font=font(9), fg=C["acc"], bg=C["accbg"], anchor="w", padx=12, pady=6, wraplength=1000, justify="left").pack(fill="x", padx=14, pady=(10, 0))
        eur = lambda usdt: f"≈ {usdt / snap.eur_rate:,.2f} €" if snap.eur_rate else ""
        value = sum(a.qty * a.price for a in snap.advices)
        cost = sum(a.qty * a.entry for a in snap.advices)
        pnl = value - cost
        budget = cfg.budget_eur * snap.eur_rate if (cfg.budget_eur and snap.eur_rate) else cfg.max_capital_usdt
        used = min(100, value / budget * 100) if budget else 0
        n_sell = sum(a.action == "VERKAUFEN" for a in snap.advices)

        k = tk.Frame(root, bg=C["bg"])
        k.pack(fill="x", padx=8, pady=(10, 0))
        kpis = [("Positionswert", f"{value:,.2f} USDT", eur(value) + f" · {len(snap.advices)} Position(en)", C["text"]),
                ("Offener Gewinn/Verlust", f"{pnl:+,.2f} USDT", f"{(pnl / cost * 100 if cost else 0):+.2f} % auf Einstand", signed_color(pnl)),
                ("Budget genutzt", f"{used:.0f} %", f"von {budget:,.0f} USDT {eur(budget)}", C["text"]),
                *([("Guthaben im Konto", f"{snap.cash_usdt:,.2f} USDT", eur(snap.cash_usdt) + " kaufbar", C["text"] if snap.cash_usdt >= 15 else C["warn"])]
                  if snap.cash_usdt is not None and cfg.buy_from_balance else []),
                ("Signale", f"{len(snap.suggestions)} Kauf · {n_sell} Verkauf", f"{snap.scanned} Coins geprüft", C["pos"] if snap.suggestions else C["text"])]
        pr = portfolio_risk(snap.advices)
        if pr:
            pct = pr.stop_loss / budget * 100 if budget else 0
            kpis.append(("Verlust bei allen Stops", f"−{pr.stop_loss:,.2f} USDT", (eur(pr.stop_loss) + f" · {pct:.0f} % des Budgets").strip(" ·"), C["warn"]))
        tr = snap.track or {}
        lg = tr.get("long") or {}
        if lg.get("n_total"):
            if lg.get("n_vs_btc", 0) >= 1:
                ok = lg["n_vs_btc"] >= 10
                kpis.append(("Langfrist-Vorschläge (90 Tage)", f"{lg['avg_ret']:+.1f} % vs. BTC {lg['avg_btc']:+.1f} %",
                             f"nach Gebühren · schlägt Bitcoin: {lg['beat_btc']} von {lg['n_vs_btc']}" + ("" if ok else " – erst ab ca. 10 aussagekräftig") + f" · {lg['n_open']} offen",
                             signed_color(lg["avg_ret"] - lg["avg_btc"]) if ok else C["mute"]))
            else:
                kpis.append(("Langfrist-Vorschläge (90 Tage)", "noch keine Bewertung", f"{lg['n_open']} Vorschlag/Vorschläge werden 90 Tage beobachtet und mit Bitcoin verglichen", C["mute"]))
        if tr.get("n_short"):
            if tr["n_closed"] >= 1:
                ok = tr["n_closed"] >= 10
                kpis.append(("Trefferquote der Vorschläge", f"{tr['hit_rate'] * 100:.0f} %" if ok else f"{tr['hit_rate'] * 100:.0f} % (n={tr['n_closed']})",
                             (f"Ø {tr['avg_ret']:+.2f} % je Vorschlag nach Gebühren · {tr['n_open']} offen" if ok else
                              f"erst {tr['n_closed']} bewertet – noch nicht aussagekräftig · {tr['n_open']} offen"),
                             (signed_color(tr["avg_ret"]) if ok else C["mute"])))
            else:
                kpis.append(("Trefferquote der Vorschläge", "noch keine", f"{tr['n_open']} Vorschlag/Vorschläge werden beobachtet", C["mute"]))
        per_row = 4 if len(kpis) > 4 else len(kpis)                          # ab 6 Kacheln in zwei Reihen, damit nichts abgeschnitten wird
        for i, (t, v, h, col) in enumerate(kpis):
            k.columnconfigure(i % per_row, weight=1, uniform="k")
            c = Card(k)
            c.grid(row=i // per_row, column=i % per_row, sticky="nsew", padx=6, pady=6)
            tip(tk.Label(c, text=t, font=font(9), fg=C["mute"], bg=C["card"]), TIPS.get(t)).pack(anchor="w", padx=14, pady=(12, 0))
            tk.Label(c, text=v, font=font(17 if len(v) <= 15 else 12, "bold"), fg=col, bg=C["card"]).pack(anchor="w", padx=14)
            tk.Label(c, text=h, font=font(9), fg=C["mute"], bg=C["card"], wraplength=230, justify="left").pack(anchor="w", padx=14, pady=(0, 12))
            if t == "Budget genutzt":
                bar = tk.Canvas(c, height=5, bg=C["card"], highlightthickness=0)
                bar.pack(fill="x", padx=14, pady=(0, 10))
                bar.bind("<Configure>", lambda e, b=bar, u=used: (b.delete("all"), b.create_rectangle(0, 0, e.width, 5, fill=C["card2"], outline=""),
                                                                     b.create_rectangle(0, 0, e.width * u / 100, 5, fill=C["acc"], outline="")))

        if pr and len(pr.shares) >= 1:
            txt = "Verteilung: " + " · ".join(f"{n} {p:.0f} %" for n, p in pr.shares[:6])
            if pr.concentrated:
                txt += f"   ⚠ {pr.shares[0][0]} macht {pr.top_share:.0f} % des Depots aus – ein Absturz dieses Coins trifft dich stark."
            tk.Label(root, text=txt, font=font(9), fg=C["warn"] if pr.concentrated else C["mute"], bg=C["bg"], anchor="w", wraplength=1000, justify="left").pack(fill="x", padx=16, pady=(0, 2))

        section(root, "Kaufvorschläge", len(snap.suggestions))
        tot = sum(x.eur_amount or 0 for x in snap.suggestions)
        if tot:
            lim = f" (Rahmen pro Kauf: {cfg.purchase_min_eur:.0f}–{cfg.purchase_max_eur:.0f} €)" if cfg.purchase_max_eur else ""
            tk.Label(root, text=(f"Kauf: {tot:.0f} € in {snap.suggestions[0].symbol[:-4]}{lim}" if len(snap.suggestions) == 1 else f"Einkaufsrunde: insgesamt {tot:.0f} € auf {len(snap.suggestions)} Coins verteilt{lim}"), font=font(10, "bold"),
                     fg=C["acc"], bg=C["bg"]).pack(anchor="w", padx=16, pady=(2, 4))
        if snap.suggestions:
            g = CardGrid(root, 400)
            g.pack(fill="x", padx=8)
            for s in snap.suggestions:
                g.add(self._suggestion_card(g, s, eur))
            g.relayout(force=True)
        else:
            c = Card(root)
            c.pack(fill="x", padx=14, pady=6)
            tk.Label(c, text="Aktuell kein Kaufvorschlag", font=font(12, "bold"), bg=C["card"], fg=C["text"]).pack(pady=(18, 2))
            tk.Label(c, text="Abwarten ist eine Entscheidung – es werden nur starke Signale vorgeschlagen.", font=font(10), fg=C["mute"], bg=C["card"]).pack(pady=(0, 6 if snap.no_buy_reasons else 18))
            if snap.no_buy_reasons:
                tk.Label(c, text=f"Häufigste Gründe bei {snap.scanned} geprüften Coins:", font=font(9, "bold"), fg=C["mute"], bg=C["card"]).pack()
                for note, n in snap.no_buy_reasons:
                    tk.Label(c, text=f"{n}× {note}", font=font(9), fg=C["mute"], bg=C["card"]).pack()
                tk.Label(c, text="Alle Coins mit Begründung: Reiter „Märkte“.", font=font(9), fg=C["mute"], bg=C["card"]).pack(pady=(4, 14))

        section(root, "Deine Positionen", len(snap.advices))
        if snap.advices:
            g = CardGrid(root, 400)
            g.pack(fill="x", padx=8)
            for a in snap.advices:
                g.add(self._position_card(g, a))
            g.relayout(force=True)
        else:
            tk.Label(root, text="Keine Positionen im Bestand.", font=font(10), fg=C["mute"], bg=C["bg"]).pack(padx=16, pady=8, anchor="w")
        if snap.advices:
            section(root, "Auswertung deines Depots")
        self._analysis_cards(root, snap, cfg)
        tk.Label(root, text="Keine Anlageberatung. Vorschläge gelten für die aktuelle Kerze; Gewinne sind nicht garantiert. Der Assistent kauft nie selbst – du entscheidest.",
                 font=font(8), fg=C["mute"], bg=C["bg"], wraplength=900, justify="left").pack(anchor="w", padx=16, pady=(26, 22))
        sf.update_idletasks()
        sf.cv.yview_moveto(y)

    def _suggestion_card(self, parent, s, eur):
        c = Card(parent, accent=blend(C["pos"], C["card"], 0.6))
        body = tk.Frame(c, bg=C["card"])
        body.pack(fill="both", expand=True, padx=14, pady=12)
        top = tk.Frame(body, bg=C["card"])
        top.pack(fill="x")
        l = tk.Frame(top, bg=C["card"])
        l.pack(side="left")
        tk.Label(l, text=s.symbol[:-4], font=font(16, "bold"), fg=C["text"], bg=C["card"]).pack(side="left")
        tk.Label(l, text=" /USDT", font=font(9), fg=C["mute"], bg=C["card"]).pack(side="left", pady=(5, 0))
        if s.horizon:
            badge(l, "Zum Halten" if s.horizon == "lang" else "Kurzer Trade", "acc" if s.horizon == "lang" else "warn").pack(side="left", padx=(8, 0))
        badge(l, f"Bewertung {s.score:+d}", "pos").pack(side="left", padx=8)
        spark(top, s.spark, 120, 38).pack(side="right")
        per = f"Kurs {fmt_price(s.price)} USDT" + (f"  ·  ≈ {s.price / self.app.snap.eur_rate:,.3f} € pro Stück" if (self.app.snap and self.app.snap.eur_rate) else "")
        tk.Label(body, text=per, font=font(9), fg=C["mute"], bg=C["card"]).pack(anchor="w")
        if s.eur_amount:
            kv_row(body, "Kaufbetrag (Apple Pay)", f"{s.eur_amount:.0f} €   (≈ {s.size_usdt:,.2f} USDT)", bold=True)
        else:
            kv_row(body, "Kaufbetrag", f"{s.size_usdt:,.2f} USDT  {eur(s.size_usdt)}", bold=True)
        kv_row(body, "Menge", f"{fmt_qty(s.qty)} {s.symbol[:-4]}")
        kv_row(body, "Nur kaufen bis", fmt_price(s.entry_max))
        if s.long_term_only:
            kv_row(body, f"Größter Verlust bei der Notfall-Verlustgrenze (−{s.sl_pct:.0f} %)", f"−{s.risk_usdt:,.2f} USDT", C["warn"])
            tk.Label(body, text=f"Notfall-Stop bei {fmt_price(s.stop)} · kein Kursziel – zum Halten gedacht", font=font(9), fg=C["mute"], bg=C["card"]).pack(anchor="w", pady=(4, 0))
            if s.instalments > 1:
                kv_row(body, "Kauf in Raten", f"{s.instalments} × ca. {s.instalment_eur:.0f} €", bold=True)
            v = s.lv
            if v:
                kv_row(body, "Zuverlässigkeit des Coins", f"{v.quality} von 100 · {v.history_days / 365:.1f} Jahre am Markt · Handelsrang {v.vol_rank}", C["pos"] if v.quality >= 70 else C["warn"], True)
                if v.typical_dd is not None and v.worst_dd is not None:
                    kv_row(body, "Typischer / schlimmster Rückgang", f"−{abs(v.typical_dd):.0f} % / −{abs(v.worst_dd):.0f} %", C["warn"])
            if s.greed is not None and s.greed >= 60:
                tk.Label(body, text=f"Stimmung: Gier ({s.greed}) – etwas warten kann sinnvoll sein.", font=font(9), fg=C["warn"], bg=C["card"]).pack(anchor="w")
        else:
            kv_row(body, "Größter Verlust / Gewinnziel", f"−{s.risk_usdt:,.2f} / +{s.reward_usdt:,.2f} USDT")
            levels(body, s.stop, s.price, s.price, s.tp, 340).pack(pady=(6, 0))
            if s.prob is not None:
                kv_row(body, "Chance, das Gewinnziel vor der Verlustgrenze zu erreichen", f"{s.prob * 100:.0f} %", bold=True)
                kv_row(body, "Erwarteter Gewinn je Trade (Durchschnitt)", f"{(s.ev_pct or 0):+.2f} %", signed_color(s.ev_pct or 0), True)
        if s.horizon == "kurz":
            tk.Label(body, text="Kurzer Trade (Tage): Der Coin besteht den Langfrist-Check nicht. Für kurze Signale ist an echten Daten kein Vorteil belegt – nur mit Geld, dessen Verlust du verkraftest.",
                     font=font(9), fg=C["warn"], bg=C["warnbg"], anchor="w", padx=8, pady=4, wraplength=340, justify="left").pack(fill="x", pady=(8, 0))
        if s.long_term_only and s.horizon != "lang":
            tk.Label(body, text="⚠ Nur langfristig sinnvoll – Gebühren ≈ kurzfristiges Ziel. Der Wächter sichert im Langfrist-Modus (weiter Stop, kein enges Ziel).", font=font(9, "bold"), fg=C["warn"],
                     bg=C["warnbg"], anchor="w", padx=8, pady=4, wraplength=340, justify="left").pack(fill="x", pady=(8, 0))
        if s.topup_eur > 0.5:
            kv_row(body, "Konto aufladen", f"noch ca. {s.topup_eur:.0f} € einzahlen", C["warn"], True)
        if s.breakeven_pct > 0.5:
            kv_row(body, "Gebühren", (f"≈ {s.buy_fee_eur:.2f} € · der Kurs muss erst um {s.breakeven_pct:.1f} % steigen, bis du im Plus bist" if s.buy_fee_eur
                                           else f"der Kurs muss erst um {s.breakeven_pct:.1f} % steigen, bis du im Plus bist"), C["warn"] if s.breakeven_pct > 1.0 else C["mute"])
        e = s.edge
        if e and e.get("hit_rate") is not None and not s.long_term_only:
            ok = e["n_eff"] >= 15
            kv_row(body, "Frühere Signale bei diesem Coin", f"{e['hit_rate'] * 100:.0f} % Treffer (Basis {e['base_rate'] * 100:.0f} %, n={e['n_eff']})" if ok
                   else f"nur {e['n_eff']} Signale – zu wenig", signed_color((e['hit_rate'] - e['base_rate']) if ok else 0), ok)
        if s.lt:
            kv_row(body, "Trend-Lage (keine Prognose)", hold_text(s.lt), HOLD_COLOR[s.lt.level], True)
        ci_ = (self.app.snap.coininfo or {}).get(s.symbol[:-4]) if self.app.snap else None
        if ci_ and ci_.market_cap_eur:
            kv_row(body, "Steckbrief", coininfo_mod.describe(ci_)[0][1] + (f" · {ci_.float_pct:.0f} % im Umlauf" if ci_.float_pct is not None else ""), C["warn"] if any(n[0] == "warn" for n in ci_.notes) else None)
        news_block(body, s.news)
        tk.Label(body, text="  ·  ".join(s.reasons[:3]), font=font(9), fg=C["mute"], bg=C["card"], wraplength=340, justify="left").pack(anchor="w", pady=(8, 6))
        ttk.Button(body, text="Details & Gründe", command=lambda: self.app.show_detail(s.symbol)).pack(anchor="w")
        return c

    def _analysis_cards(self, root, snap, cfg):
        """Auswertungs-Karten (Verlauf, Zielverteilung, Depot-Check) – stehen BEWUSST unter den Kaufvorschlägen und Positionen."""
        if getattr(snap, "perf", None):
            self._perf_card(root, snap.perf)
        targets = rebalance.parse(cfg.target_weights)[0]
        rows, nxt = rebalance.plan(snap.advices, targets, snap.eur_rate)
        if rows:
            c = Card(root)
            c.pack(fill="x", padx=14, pady=(8, 4))
            body = tk.Frame(c, bg=C["card"])
            body.pack(fill="x", padx=14, pady=10)
            tk.Label(body, text="Zielverteilung", font=font(11, "bold"), fg=C["text"], bg=C["card"]).pack(anchor="w")
            if nxt:
                tk.Label(body, text=f"Als Nächstes aufstocken laut Zielverteilung: {nxt['coin']} (ca. {nxt['buy_eur']:.0f} €) – er liegt {abs(nxt['drift']):.0f} Prozentpunkte unter seinem Ziel.",
                         font=font(10, "bold"), fg=C["pos"], bg=C["card"], wraplength=980, justify="left").pack(anchor="w", pady=(2, 4))
            else:
                tk.Label(body, text="Deine Verteilung liegt im Rahmen deiner Ziele (±5 Prozentpunkte) oder es fehlt ein sinnvoller Kaufbetrag.", font=font(10), fg=C["mute"], bg=C["card"]).pack(anchor="w", pady=(2, 4))
            for r in rows:
                line = tk.Frame(body, bg=C["card"])
                line.pack(fill="x", pady=1)
                col = {"under": C["warn"], "over": C["acc"], "ok": C["pos"], "none": C["mute"]}[r["state"]]
                tk.Label(line, text=r["coin"], font=font(10, "bold"), fg=C["text"], bg=C["card"], width=8, anchor="w").pack(side="left")
                tk.Label(line, text=f"ist {r['current']:.0f} %", font=font(9), fg=C["text"], bg=C["card"], width=10, anchor="w").pack(side="left")
                tk.Label(line, text=(f"Ziel {r['target']:.0f} %" if r["target"] is not None else "kein Ziel"), font=font(9), fg=C["mute"], bg=C["card"], width=12, anchor="w").pack(side="left")
                tx = {"under": f"{abs(r['drift']):.0f} PP unter Ziel – aufstocken ca. {r['buy_eur']:.0f} €", "over": f"{r['drift']:.0f} PP über Ziel – vorerst nicht nachkaufen",
                      "ok": "im Rahmen", "none": "nicht in der Zielverteilung"}[r["state"]]
                tk.Label(line, text=tx, font=font(9), fg=col, bg=C["card"], anchor="w").pack(side="left")
            tk.Label(body, text="Zielanteile unter Einstellungen → Zielverteilung. Das Programm verkauft nichts, um das Ziel zu erreichen; es zeigt nur, wohin neues Geld sinnvoll fließt.",
                     font=font(8), fg=C["mute"], bg=C["card"], wraplength=980, justify="left").pack(anchor="w", pady=(4, 0))
        items = depotcheck.check(snap.advices, snap.coininfo, snap.eur_rate, cfg.budget_eur, int(time.time() * 1000))
        if items:
            c = Card(root)
            c.pack(fill="x", padx=14, pady=(8, 4))
            body = tk.Frame(c, bg=C["card"])
            body.pack(fill="x", padx=14, pady=10)
            tk.Label(body, text="Depot-Check", font=font(11, "bold"), fg=C["text"], bg=C["card"]).pack(anchor="w")
            icon = {"ok": ("✔", C["pos"]), "info": ("ℹ", C["acc"]), "warn": ("⚠", C["warn"]), "bad": ("⛔", C["neg"])}
            for lvl, title, txt in items:
                row = tk.Frame(body, bg=C["card"])
                row.pack(fill="x", pady=2)
                sym, col = icon[lvl]
                tk.Label(row, text=sym, font=font(11, "bold"), fg=col, bg=C["card"], width=3).pack(side="left", anchor="n")
                tk.Label(row, text=f"{title}: ", font=font(10, "bold"), fg=col, bg=C["card"]).pack(side="left", anchor="n")
                tk.Label(row, text=txt, font=font(9), fg=C["text"], bg=C["card"], wraplength=820, justify="left", anchor="w").pack(side="left", fill="x", expand=True)
            tk.Label(body, text="Beschreibend – keine Anlageberatung und keine Prognose.", font=font(8), fg=C["mute"], bg=C["card"]).pack(anchor="w", pady=(4, 0))

    def _perf_card(self, root, p):
        """Entwicklung des Depots (Kursveränderung deiner Coins, Käufe/Verkäufe herausgerechnet) im Vergleich zu „nur Bitcoin“."""
        c = Card(root)
        c.pack(fill="x", padx=14, pady=(8, 4))
        body = tk.Frame(c, bg=C["card"])
        body.pack(fill="x", padx=14, pady=10)
        since = time.strftime("%d.%m.%Y", time.localtime(p["since"] / 1000))
        diff = p["depot"] - p["btc"]
        tk.Label(body, text="Entwicklung deines Depots", font=font(11, "bold"), fg=C["text"], bg=C["card"]).pack(anchor="w")
        tk.Label(body, text=f"Seit {since}: Depot {p['depot']:+.1f} %  ·  hättest du nur Bitcoin gehalten: {p['btc']:+.1f} %  →  {abs(diff):.1f} Prozentpunkte {'besser' if diff >= 0 else 'schlechter'} als Bitcoin",
                 font=font(10, "bold"), fg=C["pos"] if diff >= 0 else C["warn"], bg=C["card"], wraplength=980, justify="left").pack(anchor="w", pady=(2, 4))
        cv = tk.Canvas(body, height=90, bg=C["card"], highlightthickness=0)
        cv.pack(fill="x")
        ser = p["series"]

        def draw(_e=None):
            cv.delete("all")
            w, h = max(cv.winfo_width(), 300), 90
            lo, hi = min(min(s[1], s[2]) for s in ser), max(max(s[1], s[2]) for s in ser)
            rng = (hi - lo) or 1.0
            t0, t1 = ser[0][0], ser[-1][0]
            for k, col in ((2, C["mute"]), (1, C["acc"])):
                pts = []
                for s in ser:
                    pts += [10 + (s[0] - t0) / ((t1 - t0) or 1) * (w - 20), h - 8 - (s[k] - lo) / rng * (h - 16)]
                cv.create_line(*pts, fill=col, width=2, smooth=False)
            cv.create_text(14, 8, text="Depot", anchor="w", fill=C["acc"], font=font(8, "bold"))
            cv.create_text(70, 8, text="Bitcoin", anchor="w", fill=C["mute"], font=font(8, "bold"))
        cv.bind("<Configure>", draw)
        if p["periods"]:
            txt = "   ·   ".join(f"{('%d Tage' % w) if abs(d - w) < 2 else ('ca. %d Tage' % round(d))}: Depot {dp:+.1f} % / Bitcoin {bt:+.1f} %" for w, d, dp, bt in p["periods"])
            tk.Label(body, text=txt, font=font(9), fg=C["mute"], bg=C["card"], wraplength=980, justify="left").pack(anchor="w", pady=(4, 0))
        tk.Label(body, text="Nur die Kursveränderung deiner Coins zählt – Käufe und Verkäufe sind herausgerechnet. Zwischen zwei Programmläufen wird linear verbunden. Keine Prognose, ohne Gebühren/Steuern.",
                 font=font(8), fg=C["mute"], bg=C["card"], wraplength=980, justify="left").pack(anchor="w", pady=(2, 0))

    def _position_card(self, parent, a):
        sell = a.action == "VERKAUFEN"
        c = Card(parent, accent=blend(C["neg"] if sell else C["pos"], C["card"], 0.6))
        body = tk.Frame(c, bg=C["card"])
        body.pack(fill="both", expand=True, padx=14, pady=12)
        top = tk.Frame(body, bg=C["card"])
        top.pack(fill="x")
        l = tk.Frame(top, bg=C["card"])
        l.pack(side="left")
        tk.Label(l, text=a.symbol[:-4], font=font(16, "bold"), fg=C["text"], bg=C["card"]).pack(side="left")
        badge(l, a.action, "neg" if sell else "pos").pack(side="left", padx=8)
        if a.longterm:
            badge(l, "Langfrist", "acc").pack(side="left")
        spark(top, a.spark, 120, 38).pack(side="right")
        tk.Label(body, text=f"{fmt_qty(a.qty)} Stück · Einstieg {fmt_price(a.entry)}", font=font(9), fg=C["mute"], bg=C["card"]).pack(anchor="w")
        kv_row(body, "Aktuell", f"{fmt_price(a.price)}  ({a.pnl_pct:+.2f} %)", signed_color(a.pnl_pct), True)
        val, res = a.qty * a.price, (a.price - a.entry) * a.qty
        rate = self.app.snap.eur_rate if self.app.snap else None
        kv_row(body, "Wert / Ergebnis", (f"{val / rate:,.2f} €  ·  {res / rate:+,.2f} €" if rate else f"{val:,.2f} USDT  ·  {res:+,.2f}"), signed_color(res))
        if rate:
            tk.Label(body, text=f"≈ {val:,.2f} USDT · {res:+,.2f} USDT", font=font(8), fg=C["mute"], bg=C["card"]).pack(anchor="e")
        levels(body, a.stop, a.entry, a.price, a.tp, 340).pack(pady=(6, 0))
        if a.hold:
            hb = tk.Frame(body, bg=C["card"])
            hb.pack(fill="x", pady=(10, 0))
            tk.Label(hb, text="Trend-Lage (keine Prognose)", font=font(9), fg=C["mute"], bg=C["card"]).pack(side="left")
            badge(hb, hold_text(a.hold), HOLD_BADGE[a.hold.level]).pack(side="right")
            tk.Label(body, text=a.hold.summary, font=font(9), fg=C["mute"], bg=C["card"], wraplength=340, justify="left").pack(anchor="w", pady=(4, 0))
        news_block(body, a.news)
        ts_ = hold.tax_summary(a.tax, int(time.time() * 1000))
        if ts_:
            kv_row(body, "Steuer (Haltefrist)", ts_[0], C["pos"] if ts_[1] == "ok" else C["warn"], True)
        if a.earn_apr is not None:
            kv_row(body, "Earn-Zins (flexibel)", f"ca. {a.earn_apr:.2f} % pro Jahr (schwankt)", C["pos"] if a.earn_apr >= 0.5 else C["mute"])
        if a.plan:
            ptxt, plv = plan_mod.describe(a.plan, int(time.time() * 1000))
            kv_row(body, "Ratenplan", ptxt, C["pos"] if plv in ("ok", "due") else C["mute"], plv == "due")
        ad = a.addon
        if ad:
            box = tk.Frame(body, bg=C["posbg"])
            box.pack(fill="x", pady=(8, 0))
            tk.Label(box, text=("➕ Nachkaufen: Kurs unter deinem Einstieg" if ad.kind == "guenstiger" else "➕ Nachkaufen möglich (Position noch klein)"),
                     font=font(9, "bold"), fg=C["pos"], bg=C["posbg"], anchor="w", padx=8, pady=3).pack(fill="x")
            plan = f"{ad.instalments} × ca. {ad.instalment_eur:.0f} €" if ad.instalments > 1 else f"{ad.eur:.0f} €"
            tk.Label(box, text=f"{plan} (zusammen {ad.eur:.0f} €) · neuer Durchschnitts-Einstieg {fmt_price(ad.new_entry)} (bisher {fmt_price(a.entry)})",
                     font=font(9), fg=C["text"], bg=C["posbg"], anchor="w", padx=8, wraplength=330, justify="left").pack(fill="x")
            tk.Label(box, text="  ·  ".join(ad.reasons) + "  ·  Kein Beleg, dass der Kurs wieder steigt – nur Geld, das du lange entbehren kannst.",
                     font=font(8), fg=C["mute"], bg=C["posbg"], anchor="w", padx=8, wraplength=330, justify="left").pack(fill="x", pady=(0, 3))
        tk.Label(body, text=a.note, font=font(9), fg=C["mute"], bg=C["card"], wraplength=340, justify="left").pack(anchor="w", pady=(8, 6))
        ttk.Button(body, text="Details & Gründe", command=lambda: self.app.show_detail(a.symbol)).pack(anchor="w")
        return c


# ------------------------------------------------------------------ Märkte
class MarketView(tk.Frame):
    COLS = [("coin", "Coin", 90, "w"), ("price", "Kurs (USDT)", 120, "e"), ("chg", "24h", 80, "e"), ("signal", "Signal", 150, "w"),
            ("score", "Bewertung", 80, "e"), ("prob", "Chance", 80, "e"), ("ev", "Ø Gewinn", 80, "e"), ("note", "Hinweis", 380, "w")]

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app, self.rows, self.sort_key, self.sort_rev = app, [], "score", True
        bar = tk.Frame(self, bg=C["bg"])
        bar.pack(fill="x", padx=14, pady=(14, 8))
        tk.Label(bar, text="Suche:", font=font(9), fg=C["mute"], bg=C["bg"]).pack(side="left")
        self.q = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.q, width=18)
        e.pack(side="left", padx=8)
        self.q.trace_add("write", lambda *_: self._fill())
        self.count = tk.Label(bar, text="", font=font(9), fg=C["mute"], bg=C["bg"])
        self.count.pack(side="right")
        tk.Label(bar, text="Doppelklick auf einen Coin = Details", font=font(9), fg=C["mute"], bg=C["bg"]).pack(side="right", padx=16)
        wrap = tk.Frame(self, bg=C["card"], highlightthickness=1, highlightbackground=C["line"])
        wrap.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.tv = ttk.Treeview(wrap, columns=[c[0] for c in self.COLS], show="headings", selectmode="browse")
        for key, text, w, anchor in self.COLS:
            self.tv.heading(key, text=text, command=lambda k=key: self._sort(k))
            self.tv.column(key, width=w, anchor=anchor, stretch=(key == "note"))
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tv.tag_configure("buy", foreground=C["pos"])
        self.tv.tag_configure("sell", foreground=C["neg"])
        self.tv.tag_configure("hold", foreground=C["text"])
        self.tv.bind("<Double-1>", lambda e: self._open())

    def render(self, snap):
        rows = []
        for s in snap.suggestions:
            rows.append(dict(coin=s.symbol, price=s.price, chg=None, signal="KAUFEN", score=s.score, prob=s.prob, ev=s.ev_pct, note="Siehe Kaufvorschlag"))
        seen = {r["coin"] for r in rows}
        for o in snap.overview:
            if o.symbol in seen:
                continue
            seen.add(o.symbol)
            rows.append(dict(coin=o.symbol, price=o.price, chg=o.change_pct if o.price else None, signal=o.action, score=o.score, prob=o.prob, ev=o.ev_pct, note=o.note))
        self.rows = rows
        self._fill()

    def _sort(self, key):
        self.sort_rev = not self.sort_rev if key == self.sort_key else (key in ("score", "prob", "ev", "chg"))
        self.sort_key = key
        self._fill()

    def _fill(self):
        self.tv.delete(*self.tv.get_children())
        q = self.q.get().strip().upper()
        rows = [r for r in self.rows if q in r["coin"]]
        k = self.sort_key
        rows.sort(key=lambda r: (r[k] is None, r[k] if r[k] is not None else 0), reverse=self.sort_rev)
        for r in rows:
            tag = "buy" if r["signal"] in ("KAUFEN", "BUY-Signal") else "sell" if r["signal"] == "SELL" else "hold"
            self.tv.insert("", "end", iid=r["coin"], tags=(tag,), values=(
                r["coin"][:-4], fmt_price(r["price"]) if r["price"] else "–", f"{r['chg']:+.1f} %" if r["chg"] is not None else "–",
                SIGNAL_TXT.get(r["signal"], r["signal"]), f"{r['score']:+d}", f"{r['prob'] * 100:.0f} %" if r["prob"] is not None else "–",
                f"{r['ev']:+.2f} %" if r["ev"] is not None else "–", r["note"]))
        self.count.configure(text=f"{len(rows)} von {len(self.rows)} Coins")

    def _open(self):
        sel = self.tv.selection()
        if sel:
            self.app.show_detail(sel[0])


# ------------------------------------------------------------------ Positionen
class PositionsView(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        top = tk.Frame(self, bg=C["bg"])
        top.pack(fill="x", padx=16, pady=(14, 6))
        ttk.Button(top, text="Konto-Diagnose", command=self._diagnose).pack(side="right")
        ttk.Button(top, text="Export (CSV) …", command=self._export).pack(side="right", padx=8)
        ttk.Button(top, text="Steuerjahr …", command=self._taxyear).pack(side="right")
        ttk.Button(top, text="Kauf nachtragen …", command=self._manual_buy).pack(side="right", padx=8)
        self.sell_btn = ttk.Button(top, text="Ausgewählte jetzt verkaufen …", style="Danger.TButton", command=self._sell)
        self.sell_btn.pack(side="right", padx=8)
        self.info = tk.Label(top, text="", font=font(9), fg=C["mute"], bg=C["bg"], anchor="w", justify="left", wraplength=900)
        self.info.pack(side="left", fill="x", expand=True)
        self.snap = None
        wrap = tk.Frame(self, bg=C["card"], highlightthickness=1, highlightbackground=C["line"])
        wrap.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        cols = [("coin", "Coin", 80), ("qty", "Menge", 110), ("entry", "Einstieg", 110), ("price", "Aktuell", 110), ("pnl", "Ergebnis", 90), ("eur", "Wert (€)", 100),
                ("action", "Empfehlung", 110), ("hold", "Trend-Lage", 190), ("stop", "Stop", 100), ("note", "Hinweis", 330)]
        self.tv = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings", selectmode="browse", height=4)
        for k, t, w in cols:
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor="w" if k in ("coin", "note", "action", "hold") else "e", stretch=(k == "note"))
        self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("sell", foreground=C["neg"])
        self.tv.tag_configure("hold", foreground=C["pos"])
        self.advices: dict = {}
        self.detail = tk.Label(self, text="Position auswählen, um den vollständigen Hinweis zu lesen (Doppelklick = alle Faktoren).", font=font(10),
                               fg=C["mute"], bg=C["card"], anchor="nw", justify="left", padx=14, pady=10, wraplength=1000,
                               highlightthickness=1, highlightbackground=C["line"])
        self.detail.pack(fill="x", padx=14, pady=(0, 10))
        self.detail.bind("<Configure>", lambda e: self.detail.configure(wraplength=max(300, e.width - 30)))
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._show_detail())
        self.tv.bind("<Double-1>", lambda e: self._open())
        self.form = Card(self)
        self.form.pack(fill="x", padx=14, pady=(0, 14))
        tk.Label(self.form, text="Position manuell eintragen (nur nötig ohne API-Key)", font=font(10, "bold"), fg=C["text"], bg=C["card"]).grid(row=0, column=0, columnspan=8, sticky="w", padx=14, pady=(12, 6))
        self.v = {k: tk.StringVar() for k in ("sym", "price", "qty")}
        for i, (lab, key, w) in enumerate([("Coin (z. B. SOL)", "sym", 12), ("Einstiegspreis (USDT)", "price", 14), ("Menge", "qty", 14)]):
            tk.Label(self.form, text=lab, font=font(9), fg=C["mute"], bg=C["card"]).grid(row=1, column=i * 2, sticky="w", padx=(14, 4))
            ttk.Entry(self.form, textvariable=self.v[key], width=w).grid(row=2, column=i * 2, sticky="w", padx=(14, 4), pady=(0, 12))
        ttk.Button(self.form, text="Hinzufügen", style="Accent.TButton", command=self._add).grid(row=2, column=6, padx=8, pady=(0, 12))
        ttk.Button(self.form, text="Ausgewählte entfernen", command=self._remove).grid(row=2, column=7, padx=4, pady=(0, 12))
        self.fix = Card(self)
        self.fix.pack(fill="x", padx=14, pady=(0, 14))
        tk.Label(self.fix, text="Einstiegspreis korrigieren", font=font(10, "bold"), fg=C["text"], bg=C["card"]).grid(row=0, column=0, columnspan=6, sticky="w", padx=14, pady=(12, 2))
        tk.Label(self.fix, text="Käufe per Convert/Apple Pay fehlen in Binances Trade-Historie. Wähle oben eine Position aus und trage deinen Einstiegspreis (USDT pro Stück) ein – Binance zeigt ihn als „Cost Price“.",
                 font=font(9), fg=C["mute"], bg=C["card"], wraplength=900, justify="left").grid(row=1, column=0, columnspan=6, sticky="w", padx=14)
        self.fixv = tk.StringVar()
        ttk.Entry(self.fix, textvariable=self.fixv, width=14).grid(row=2, column=0, sticky="w", padx=14, pady=(8, 12))
        ttk.Button(self.fix, text="Für Auswahl übernehmen", style="Accent.TButton", command=self._fix_entry).grid(row=2, column=1, padx=6, pady=(8, 12))
        ttk.Button(self.fix, text="Zurücksetzen", command=lambda: self._fix_entry(reset=True)).grid(row=2, column=2, padx=6, pady=(8, 12))

    def render(self, snap, cfg):
        keep = self.tv.selection()
        self.tv.delete(*self.tv.get_children())
        self.advices = {a.symbol: a for a in snap.advices}
        for a in snap.advices:
            short = a.note.split("  ·  ")[0]
            if len(short) > 70:
                short = short[:67] + "…"
            self.tv.insert("", "end", iid=a.symbol, tags=("sell" if a.action == "VERKAUFEN" else "hold",), values=(
                a.symbol[:-4], f"{fmt_qty(a.qty)}", fmt_price(a.entry), fmt_price(a.price), f"{a.pnl_pct:+.2f} %",
                (f"{a.qty * a.price / snap.eur_rate:,.2f}" if snap.eur_rate else "–"), a.action,
                hold_text(a.hold) if a.hold else "–", fmt_price(a.stop), short))
        for k in keep:
            if k in self.advices:
                self.tv.selection_set(k)
        self._show_detail()
        self.snap = snap
        wanted = bool(cfg.api_key and cfg.use_exchange_holdings)
        read_ok = "Binance" in (snap.source or "")
        auto = wanted and read_ok
        if wanted and not read_ok:
            self.info.configure(fg=C["neg"], text="Dein Binance-Konto konnte NICHT gelesen werden – deshalb fehlen Bestände. Prüfe unter Einstellungen → „Verbindung testen“ (API-Key, IP-Beschränkung, Berechtigung „Lesen“). Details: Konto-Diagnose.")
        else:
            self.info.configure(fg=C["mute"], text=("Bestände werden automatisch von deinem Binance-Konto gelesen. Fehlt ein Coin? → Konto-Diagnose zeigt, warum." if auto else
                                                    "Ohne API-Key kennt der Assistent deine Käufe nicht – trage sie unten ein, damit er Verkaufstipps geben kann."))
        for w in self.form.winfo_children():
            if isinstance(w, (ttk.Entry, ttk.Button)):
                w.state(["disabled"] if auto else ["!disabled"])

    def _show_detail(self):
        sel = self.tv.selection()
        a = self.advices.get(sel[0]) if sel else None
        if not a:
            self.detail.configure(text="Position auswählen, um den vollständigen Hinweis zu lesen (Doppelklick = alle Faktoren).", fg=C["mute"])
            return
        parts = [f"{a.symbol[:-4]}: {a.note}"]
        if a.addon:
            parts.append(f"Nachkaufen lohnt sich: ca. {a.addon.eur:.0f} € ({'; '.join(a.addon.reasons)}) → neuer Durchschnitts-Einstieg {fmt_price(a.addon.new_entry)}. Kein Beleg, dass der Kurs wieder steigt.")
        if a.hold:
            parts.append(f"Trend-Lage: {a.hold.verdict} (Bewertung {a.hold.score:+d}) – {a.hold.summary}")
        self.detail.configure(text="\n\n".join(parts), fg=C["text"])

    def _open(self):
        sel = self.tv.selection()
        if sel:
            self.app.show_detail(sel[0])

    def _sell(self):
        sel = self.tv.selection()
        if not sel or self.snap is None:
            messagebox.showinfo("Verkaufen", "Bitte zuerst oben in der Liste eine Position auswählen.")
            return
        sym = sel[0]
        a = next((x for x in self.snap.advices if x.symbol == sym), None)
        cfg = self.app.cfg
        if not (cfg.api_key and cfg.api_secret):
            messagebox.showinfo("Verkaufen", "Zum Verkaufen aus dem Programm braucht es einen API-Key mit dem Recht „Spot-Handel“ (Einstellungen → Binance-Zugang).\n\nAlternativ verkaufst du in der Binance-App (siehe Hilfe).")
            return
        if a is None:
            return
        value = a.qty * a.price
        eur = f" (≈ {value / self.snap.eur_rate:,.2f} €)" if self.snap.eur_rate else ""
        ts_ = hold.tax_summary(getattr(a, "tax", None), int(time.time() * 1000))
        tax_txt = f"• Steuer: {ts_[0]}" + (f"\n  {ts_[2]}" if ts_[2] else "") + "\n" if ts_ else ""
        if not messagebox.askyesno(
                f"{sym[:-4]} jetzt verkaufen?",
                f"ECHTE ORDER bei Binance:\n\n• Verkauf von {fmt_qty(a.qty)} {sym[:-4]} zum aktuellen Marktpreis\n• Wert ca. {value:,.2f} USDT{eur}\n• Ergebnis vs. Einstieg: {(a.price - a.entry) * a.qty:+,.2f} USDT ({a.pnl_pct:+.1f} %)\n"
                f"• Ein Stop-/Ziel-Auftrag des Wächters für diesen Coin wird vorher abgebrochen\n• Gebühr ca. 0,1 %\n{tax_txt}\nDas lässt sich nicht rückgängig machen. Jetzt verkaufen?", icon="warning"):
            return
        self.app.set_status(f"Verkaufe {sym[:-4]} …")
        self.app.engine.sell_now(sym)

    def _fix_entry(self, reset=False):
        sel = self.tv.selection()
        if not sel:
            messagebox.showinfo("Einstiegspreis", "Bitte zuerst oben eine Position auswählen.")
            return
        try:
            price = None if reset else float(self.fixv.get().replace(",", "."))
            if price is not None and price <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Einstiegspreis", "Bitte einen Preis als Zahl eingeben, z. B. 0,9448.")
            return
        hold.set_override(self.app.cfg.holdings_file, sel[0], price)
        self.fixv.set("")
        self.app.engine.refresh()

    def _manual_buy(self):
        ManualBuyDialog(self.app, self.app.cfg.holdings_file, [a.symbol[:-4] for a in (self.snap.advices if self.snap else [])])

    def _taxyear(self):
        from tkinter import simpledialog
        if self.snap is None or not self.app.cfg.api_key:
            messagebox.showinfo("Steuerjahr", "Die Steuerjahr-Übersicht braucht einen Binance-API-Key (nur „Lesen“) unter Einstellungen.")
            return
        year = simpledialog.askinteger("Steuerjahr", "Für welches Jahr?", initialvalue=time.localtime().tm_year, minvalue=2017, maxvalue=2100, parent=self.app)
        if year:
            bases = {a.symbol[:-4] for a in self.snap.advices} | {r["asset"] for r in (self.snap.account_rows or []) if r.get("asset")}
            self.app.set_status("Berechne Steuerjahr …")
            self.app.engine.tax_year(year, bases)

    def _export(self):
        from tkinter import filedialog
        if self.snap is None or not self.app.cfg.api_key:
            messagebox.showinfo("Export", "Der Export braucht einen Binance-API-Key (nur „Lesen“) unter Einstellungen.")
            return
        bases = {a.symbol[:-4] for a in self.snap.advices} | {r["asset"] for r in (self.snap.account_rows or []) if r.get("asset")}
        path = filedialog.asksaveasfilename(title="Käufe/Verkäufe exportieren", defaultextension=".csv", initialfile="krypto-kaeufe-verkaeufe.csv",
                                            filetypes=[("CSV (Excel)", "*.csv")])
        if path:
            self.app.set_status("Exportiere Käufe/Verkäufe …")
            self.app.engine.export_trades(path, bases)

    def _diagnose(self):
        if self.snap is not None:
            AccountDialog(self.app, self.snap)

    def _add(self):
        try:
            sym = self.v["sym"].get().strip().upper()
            sym = sym if sym.endswith("USDT") else sym + "USDT"
            hold.add(self.app.cfg.holdings_file, sym, float(self.v["price"].get().replace(",", ".")), float(self.v["qty"].get().replace(",", ".")))
        except ValueError:
            messagebox.showwarning("Eingabe", "Bitte Einstiegspreis und Menge als Zahl eingeben.")
            return
        for k in self.v.values():
            k.set("")
        self.app.engine.refresh()

    def _remove(self):
        for iid in self.tv.selection():
            hold.remove(self.app.cfg.holdings_file, iid)
        self.app.engine.refresh()


class AccountDialog(tk.Toplevel):
    """Konto-Diagnose: alle gefundenen Bestände mit Status – erklärt, warum ein Coin (nicht) angezeigt wird."""
    def __init__(self, app, snap):
        super().__init__(app)
        from trading_bot.holdings import STATUS_TEXT
        self.title("Konto-Diagnose")
        self.configure(bg=C["bg"])
        self.geometry("820x520")
        self.transient(app)
        failed = [n for n in snap.notes if "nicht lesbar" in n]
        tk.Label(self, text="Was der Assistent in deinem Binance-Konto gefunden hat", font=font(13, "bold"), fg=C["text"], bg=C["bg"]).pack(anchor="w", padx=18, pady=(16, 2))
        msg = ("Konto konnte nicht gelesen werden: " + failed[0] if failed else
               "Geprüft werden Spot-Wallet, Binance Earn (flexibel, Token „LD…“) und das Funding-Wallet. Nur „wird überwacht“ erscheint unter Positionen.")
        tk.Label(self, text=msg, font=font(9), fg=C["neg"] if failed else C["mute"], bg=C["bg"], wraplength=780, justify="left").pack(anchor="w", padx=18, pady=(0, 8))
        wrap = tk.Frame(self, bg=C["card"], highlightthickness=1, highlightbackground=C["line"])
        wrap.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        cols = [("asset", "Coin", 80), ("qty", "Menge", 110), ("where", "Wo?", 190), ("value", "Wert (USDT)", 100), ("status", "Status", 300)]
        tv = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings")
        for k, t, w in cols:
            tv.heading(k, text=t)
            tv.column(k, width=w, anchor="e" if k in ("qty", "value") else "w", stretch=(k == "status"))
        tv.tag_configure("ok", foreground=C["pos"])
        tv.tag_configure("skip", foreground=C["mute"])
        for r in snap.account_rows:
            where = ", ".join(f"{n} {fmt_qty(v)}" for n, v in (("Spot", r["spot"]), ("Earn", r["earn"]), ("Funding", r["funding"])) if v > 0)
            tv.insert("", "end", tags=("ok" if r["status"] == "ok" else "skip",),
                      values=(r["asset"], fmt_qty(r['qty']), where, f"{r['value_usdt']:,.2f}", STATUS_TEXT.get(r["status"], r["status"])))
        if not snap.account_rows:
            tv.insert("", "end", values=("–", "", "", "", "keine Bestände gelesen"))
        tv.pack(fill="both", expand=True)
        if snap.cash_usdt is not None:
            tk.Label(self, text=f"Kaufbares Guthaben (USDT + EUR): {snap.cash_usdt:,.2f} USDT", font=font(10), fg=C["text"], bg=C["bg"]).pack(anchor="w", padx=18)
        ttk.Button(self, text="Schließen", command=self.destroy).pack(pady=12)


# ------------------------------------------------------------------ Protokoll
class LogView(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        tk.Label(self, text="WÄCHTER-TRADES", font=font(9, "bold"), fg=C["mute"], bg=C["bg"]).pack(anchor="w", padx=16, pady=(14, 4))
        wrap = tk.Frame(self, bg=C["card"], highlightthickness=1, highlightbackground=C["line"])
        wrap.pack(fill="x", padx=14)
        cols = [("time", "Zeit", 150), ("coin", "Coin", 80), ("qty", "Menge", 110), ("price", "Preis", 110), ("pnl", "Ergebnis (USDT)", 120), ("reason", "Grund", 400)]
        self.tv = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings", height=3)
        for k, t, w in cols:
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor="w" if k in ("time", "coin", "reason") else "e", stretch=(k == "reason"))
        self.tv.pack(fill="x")
        self.tv.tag_configure("pos", foreground=C["pos"])
        self.tv.tag_configure("neg", foreground=C["neg"])
        tk.Label(self, text="VORSCHLAGS-BILANZ (wie liefen die Kaufvorschläge wirklich?)", font=font(9, "bold"), fg=C["mute"], bg=C["bg"]).pack(anchor="w", padx=16, pady=(16, 4))
        wrap2 = tk.Frame(self, bg=C["card"], highlightthickness=1, highlightbackground=C["line"])
        wrap2.pack(fill="x", padx=14)
        cols2 = [("time", "Bewertet am", 150), ("coin", "Coin", 80), ("status", "Ergebnis", 110), ("ret", "Ergebnis nach Gebühren", 170), ("kind", "Art", 140)]
        self.tv2 = ttk.Treeview(wrap2, columns=[c[0] for c in cols2], show="headings", height=4)
        for k, t, w in cols2:
            self.tv2.heading(k, text=t)
            self.tv2.column(k, width=w, anchor="e" if k == "ret" else "w")
        self.tv2.tag_configure("pos", foreground=C["pos"])
        self.tv2.tag_configure("neg", foreground=C["neg"])
        self.tv2.pack(fill="x")
        self.bilanz = tk.Label(self, text="", font=font(9), fg=C["mute"], bg=C["bg"], anchor="w")
        self.bilanz.pack(fill="x", padx=16, pady=(2, 0))
        tk.Label(self, text="PROGRAMM-PROTOKOLL", font=font(9, "bold"), fg=C["mute"], bg=C["bg"]).pack(anchor="w", padx=16, pady=(16, 4))
        box = tk.Frame(self, bg=C["card"], highlightthickness=1, highlightbackground=C["line"])
        box.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.text = tk.Text(box, bg=C["card"], fg=C["text"], bd=0, padx=12, pady=10, wrap="word", font=("Consolas", 9) if os.name == "nt" else ("DejaVu Sans Mono", 9), state="disabled")
        sb = ttk.Scrollbar(box, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("WARNING", foreground=C["warn"])
        self.text.tag_configure("ERROR", foreground=C["neg"])
        self.text.tag_configure("INFO", foreground=C["text"])
        smooth_text(self.text)

    def add(self, level, ts, msg):
        self.text.configure(state="normal")
        self.text.insert("end", f"{ts}  {msg}\n", level)
        if int(self.text.index("end-1c").split(".")[0]) > 600:
            self.text.delete("1.0", "100.0")
        self.text.configure(state="disabled")
        self.text.see("end")

    def render_track(self, tr):
        import time as _t
        self.tv2.delete(*self.tv2.get_children())
        for r in (tr or {}).get("recent", []):
            ret = r.get("ret_pct") or 0.0
            self.tv2.insert("", "end", tags=("pos" if ret > 0 else "neg",), values=(
                _t.strftime("%d.%m. %H:%M", _t.localtime((r.get("closed_ts") or 0) / 1000)), r["symbol"][:-4],
                {"ziel": "Ziel erreicht", "stop": "Stop ausgelöst", "abgelaufen": "abgelaufen"}.get(r["status"], r["status"]),
                f"{ret:+.2f} %", "langfristig" if r.get("long_term") else "kurzfristig"))
        if tr and tr.get("n_total"):
            hr = f"{tr['hit_rate'] * 100:.0f} % im Plus" if tr.get("hit_rate") is not None else "noch keine Bewertung"
            self.bilanz.configure(text=f"{tr['n_total']} Vorschläge erfasst · {tr['n_closed']} bewertet ({tr.get('targets', 0)}× Ziel, {tr.get('stops', 0)}× Stop) · {hr} · {tr['n_open']} noch offen. Aussagekräftig erst ab ca. 30 bewerteten Vorschlägen.")
        else:
            self.bilanz.configure(text="Noch keine Vorschläge erfasst. Sobald es Kaufvorschläge gibt, wird hier automatisch ausgewertet, wie sie liefen (Ziel/Stop, nach Gebühren).")

    def render_trades(self, cfg):
        self.tv.delete(*self.tv.get_children())
        if not os.path.exists(cfg.journal_file):
            return
        with open(cfg.journal_file, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))[-30:][::-1]
        for r in rows:
            p = float(r.get("pnl_usdt") or 0)
            self.tv.insert("", "end", tags=("pos" if p > 0 else "neg" if p < 0 else "",),
                           values=(r["time"], r["symbol"][:-4], r["qty"], fmt_price(float(r["price"])), f"{p:+.2f}", r["reason"]))


# ------------------------------------------------------------------ Detail-Fenster
class DetailDialog(tk.Toplevel):
    @staticmethod
    def _factor_tree(parent, factors, height, empty=""):
        tv = ttk.Treeview(parent, columns=("n", "p", "t"), show="headings", height=height)
        for k, t, w in (("n", "Anzeichen", 190), ("p", "Punkte", 60), ("t", "Begründung", 520)):
            tv.heading(k, text=t)
            tv.column(k, width=w, anchor="w" if k != "p" else "e", stretch=(k == "t"))
        tv.tag_configure("pos", foreground=C["pos"])
        tv.tag_configure("neg", foreground=C["neg"])
        for n, p, t in factors or []:
            tv.insert("", "end", tags=("pos" if p > 0 else "neg" if p < 0 else "",), values=(FACTOR_LABELS.get(n, n), f"{p:+d}", t))
        if not factors and empty:
            tv.insert("", "end", values=("–", "", empty))
        tv.pack(fill="both", expand=True, padx=8, pady=8)

    def __init__(self, app, d: dict):
        super().__init__(app)
        self.title(f"{d['symbol'][:-4]}/USDT – Details")
        self.configure(bg=C["bg"])
        self.geometry("680x920")
        self.transient(app)
        top = tk.Frame(self, bg=C["bg"])
        top.pack(fill="x", padx=18, pady=(16, 4))
        tk.Label(top, text=d["symbol"][:-4], font=font(20, "bold"), fg=C["text"], bg=C["bg"]).pack(side="left")
        tk.Label(top, text=f"  {fmt_price(d['price'])} USDT", font=font(13), fg=C["mute"], bg=C["bg"]).pack(side="left", pady=(7, 0))
        badge(top, SIGNAL_TXT.get(d["signal"], d["signal"]), "pos" if d["signal"] in ("KAUFEN", "BUY-Signal") else "neg" if d["signal"] == "SELL" else "mute").pack(side="right")
        chart = Card(self)
        chart.pack(fill="x", padx=18, pady=8)
        cv = tk.Canvas(chart, width=592, height=150, bg=C["card"], highlightthickness=0)
        cv.pack(padx=8, pady=8)
        v = d["spark"]
        if len(v) > 1:
            draw_spark(cv, v, 592, 150, C["card"])
            cv.create_text(8, 10, text=fmt_price(max(v)), anchor="w", fill=C["mute"], font=font(8))
            cv.create_text(8, 140, text=fmt_price(min(v)), anchor="w", fill=C["mute"], font=font(8))
            cv.create_text(584, 10, text="letzte 48 Kerzen", anchor="e", fill=C["mute"], font=font(8))
        info = Card(self)
        info.pack(fill="x", padx=18, pady=4)
        body = tk.Frame(info, bg=C["card"])
        body.pack(fill="x", padx=14, pady=8)
        if d.get("change") is not None:
            kv_row(body, "Änderung 24h", f"{d['change']:+.2f} %", signed_color(d["change"]))
        if d.get("volume"):
            kv_row(body, "Handelsvolumen 24h", f"{d['volume'] / 1e6:,.1f} Mio USDT")
        kv_row(body, "Bewertung (Summe aller Anzeichen)", f"{d['score']:+d}")
        if d.get("prob") is not None:
            kv_row(body, "Chance, das Gewinnziel vor der Verlustgrenze zu erreichen", f"{d['prob'] * 100:.0f} %", bold=True)
        if d.get("ev") is not None:
            kv_row(body, "Erwarteter Gewinn je Trade (Durchschnitt)", f"{d['ev']:+.2f} %", signed_color(d["ev"]), True)
        if d.get("model"):
            kv_row(body, "Trefferqualität des Rechenmodells (0,5 = Zufall)", str(d["model"].get("auc", "–")))
        e = d.get("edge")
        if e and e.get("hit_rate") is not None:
            kv_row(body, "Frühere Signale: Trefferquote", f"{e['hit_rate'] * 100:.0f} %  (zufällig wären {e['base_rate'] * 100:.0f} % zu erwarten)", bold=True)
            kv_row(body, "Frühere Signale: voneinander unabhängige Fälle", f"{e['n_eff']}  (gesamt {e['n']}) · im Schnitt {e['ev_pct']:+.2f} % pro Trade",
                   signed_color(e['ev_pct'] or 0))
        if d.get("range"):
            kv_row(body, "Üblicher Schwankungsbereich (in etwa 2 von 3 Fällen)", f"{fmt_price(d['range'][0])} – {fmt_price(d['range'][1])}")
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=18, pady=(10, 4))
        hv = d.get("hold")
        if hv:
            hf = tk.Frame(nb, bg=C["card"])
            top = tk.Frame(hf, bg=C["card"])
            top.pack(fill="x", padx=12, pady=(10, 2))
            tk.Label(top, text="Trend-Lage (beschreibend, keine Prognose)", font=font(10, "bold"), fg=C["text"], bg=C["card"]).pack(side="left")
            badge(top, hold_text(hv), HOLD_BADGE[hv.level]).pack(side="right")
            tk.Label(hf, text=hv.summary, font=font(9), fg=C["mute"], bg=C["card"], wraplength=560, justify="left").pack(anchor="w", padx=12, pady=(0, 6))
            for lab, val in (("Veränderung in 30 Tagen", hv.ret30), ("Veränderung in 90 Tagen", hv.ret90), ("Im Vergleich zu Bitcoin (90 Tage, in Prozentpunkten)", hv.rel_btc90), ("Abstand zum Höchststand des letzten Jahres", hv.from_high)):
                if val is not None:
                    kv_row(hf, lab, f"{val:+.0f} %", signed_color(val), bg=C["card"])
            if hv.vol_ann is not None:
                kv_row(hf, "Wie stark der Kurs schwankt (pro Jahr)", f"{hv.vol_ann:.0f} %", bg=C["card"])
            self._factor_tree(hf, hv.factors, 7)
            nb.add(hf, text="  Trend-Lage (langfristig)  ")
        ci = d.get("info")
        if ci:
            cf = tk.Frame(nb, bg=C["card"])
            tk.Label(cf, text=f"{ci.name} – Steckbrief (beschreibend, keine Prognose)", font=font(10, "bold"), fg=C["text"], bg=C["card"]).pack(anchor="w", padx=12, pady=(10, 4))
            for lab, val, lv in coininfo_mod.describe(ci):
                kv_row(cf, lab, val, C["warn"] if lv == "warn" else None, bg=C["card"])
            for lv, txt in ci.notes:
                tk.Label(cf, text=("⚠ " if lv == "warn" else "ℹ ") + txt, font=font(9), fg=C["warn"] if lv == "warn" else C["mute"], bg=C["card"],
                         anchor="w", wraplength=560, justify="left").pack(anchor="w", padx=12, pady=2)
            tk.Label(cf, text="Quelle: CoinGecko. Zuordnung über das Kürzel; bei gleichen Kürzeln gilt der größere Coin.", font=font(8), fg=C["mute"], bg=C["card"]).pack(anchor="w", padx=12, pady=(8, 8))
            nb.add(cf, text="  Steckbrief  ")
        sf = tk.Frame(nb, bg=C["card"])
        self._factor_tree(sf, d["factors"], 8, "Für diesen Coin wurde nur die schnelle Vorprüfung gemacht (kein aussichtsreiches Signal).")
        nb.add(sf, text="  Kurzfrist-Signal  ")
        ttk.Button(self, text="Schließen", command=self.destroy).pack(pady=(4, 14))


class SelfCheckDialog(tk.Toplevel):
    """Ergebnis der Daten-Selbstprüfung in einfachen Sätzen."""
    def __init__(self, app, results, title="Alles prüfen", head="Prüfung aller Datenquellen", summary=None, foot=""):
        super().__init__(app)
        from trading_bot import selfcheck
        self.title(title)
        self.configure(bg=C["bg"])
        self.geometry("720x620")
        self.transient(app)
        tk.Label(self, text=head, font=font(14, "bold"), fg=C["text"], bg=C["bg"]).pack(anchor="w", padx=18, pady=(16, 2))
        bad = any(r[1] == "fail" for r in results)
        tk.Label(self, text=summary or selfcheck.summary(results), font=font(10, "bold"), fg=C["neg"] if bad else C["pos"], bg=C["bg"]).pack(anchor="w", padx=18, pady=(0, 8))
        sf = ScrollFrame(self)
        sf.pack(fill="both", expand=True, padx=12, pady=4)
        icon = {"ok": ("✔", C["pos"]), "warn": ("●", C["warn"]), "fail": ("✖", C["neg"])}
        for name, lvl, txt in results:
            row = tk.Frame(sf.inner, bg=C["card"])
            row.pack(fill="x", padx=6, pady=3)
            sym, col = icon.get(lvl, ("•", C["mute"]))
            tk.Label(row, text=sym, font=font(12, "bold"), fg=col, bg=C["card"], width=3).pack(side="left", anchor="n", pady=8)
            box = tk.Frame(row, bg=C["card"])
            box.pack(side="left", fill="x", expand=True, pady=6)
            tk.Label(box, text=name, font=font(10, "bold"), fg=C["text"], bg=C["card"], anchor="w").pack(fill="x")
            tk.Label(box, text=txt, font=font(9), fg=C["mute"], bg=C["card"], anchor="w", justify="left", wraplength=560).pack(fill="x")
        if foot:
            tk.Label(self, text=foot, font=font(9), fg=C["mute"], bg=C["bg"]).pack(anchor="w", padx=18)
        ttk.Button(self, text="Schließen", command=self.destroy).pack(pady=(6, 14))


class TaxYearDialog(tk.Toplevel):
    """Steuerjahr-Übersicht: realisierte Gewinne innerhalb/außerhalb der Haltefrist und Freigrenzen-Verbrauch (Näherung, keine Steuerberatung)."""
    def __init__(self, app, d: dict):
        super().__init__(app)
        self.title(f"Steuerjahr {d['year']}")
        self.configure(bg=C["bg"])
        self.geometry("760x640")
        self.transient(app)
        tk.Label(self, text=f"Steuerjahr {d['year']} – deine Verkäufe", font=font(14, "bold"), fg=C["text"], bg=C["bg"]).pack(anchor="w", padx=18, pady=(16, 6))
        colors = {"pos": C["pos"], "neg": C["neg"], "warn": C["warn"], "info": C["mute"]}
        for lvl, txt in hold.tax_year_text(d):
            tk.Label(self, text=txt, font=font(10 if lvl != "info" else 9), fg=colors.get(lvl, C["text"]), bg=C["bg"], anchor="w", justify="left", wraplength=700).pack(fill="x", padx=18, pady=3)
        if d["rows"]:
            tv = ttk.Treeview(self, columns=("c", "q", "t", "f"), show="headings", height=min(12, len(d["rows"])))
            for k, t, w, a in (("c", "Coin", 110, "w"), ("q", "Verkaufte Menge", 150, "e"), ("t", "Gewinn innerhalb der Frist (€)", 230, "e"), ("f", "Gewinn nach der Frist (€)", 200, "e")):
                tv.heading(k, text=t)
                tv.column(k, width=w, anchor=a)
            tv.tag_configure("pos", foreground=C["pos"])
            tv.tag_configure("neg", foreground=C["neg"])
            for r in d["rows"]:
                tv.insert("", "end", tags=("pos" if r["taxable_eur"] > 0 else "neg" if r["taxable_eur"] < 0 else "",),
                          values=(r["coin"], fmt_qty(r["sold_qty"]), f"{r['taxable_eur']:+,.2f}", f"{r['free_eur']:+,.2f}"))
            tv.pack(fill="both", expand=True, padx=18, pady=10)
        bar = tk.Frame(self, bg=C["bg"])
        bar.pack(pady=(4, 14))
        if d.get("details"):
            ttk.Button(bar, text="Tabelle für die Steuererklärung speichern (CSV) …", command=lambda: self._save(d)).pack(side="left", padx=6)
        ttk.Button(bar, text="Schließen", command=self.destroy).pack(side="left", padx=6)

    def _save(self, d):
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(title="Steuer-Tabelle speichern", defaultextension=".csv", initialfile=f"steuer-{d['year']}-verkaeufe.csv", filetypes=[("CSV (Excel)", "*.csv")])
        if path:
            try:
                n = hold.write_tax_details_csv(path, d["details"])
                messagebox.showinfo("Steuer-Tabelle", f"{n} Zeile(n) gespeichert:\n{path}\n\nNäherung, keine Steuerberatung – bitte mit deinen Unterlagen abgleichen.")
            except OSError as e:
                messagebox.showwarning("Steuer-Tabelle", f"Konnte nicht gespeichert werden: {e}")


class ManualBuyDialog(tk.Toplevel):
    """Fehlende Käufe nachtragen (Geschenk, Übertrag, alter Kauf): Datum, Menge, bezahlter Betrag. Fließt in Einstiegspreis, Haltefrist und Steuerjahr ein."""
    def __init__(self, app, holdings_file: str, coins):
        super().__init__(app)
        self.app, self.f = app, holdings_file
        self.title("Kauf nachtragen")
        self.configure(bg=C["bg"])
        self.geometry("720x560")
        self.transient(app)
        tk.Label(self, text="Kauf nachtragen", font=font(14, "bold"), fg=C["text"], bg=C["bg"]).pack(anchor="w", padx=18, pady=(16, 2))
        tk.Label(self, text="Für Käufe, die das Programm nicht findet (Geschenk, Übertrag von woanders, sehr alter Kauf). Sie zählen für Einstiegspreis, Haltefrist und Steuerjahr. Bei einem Geschenk/Übertrag: Betrag = Wert zum Zeitpunkt des Erhalts (oder 0 €).",
                 font=font(9), fg=C["mute"], bg=C["bg"], wraplength=660, justify="left").pack(anchor="w", padx=18)
        form = tk.Frame(self, bg=C["card"])
        form.pack(fill="x", padx=18, pady=10)
        self.v = {k: tk.StringVar() for k in ("coin", "date", "qty", "eur", "note")}
        self.v["coin"].set(coins[0] if coins else "")
        self.v["date"].set(time.strftime("%d.%m.%Y"))
        for i, (k, lab, w) in enumerate((("coin", "Coin (z. B. XRP)", 10), ("date", "Datum (TT.MM.JJJJ)", 14), ("qty", "Menge (Stück)", 14), ("eur", "Bezahlt (€, gesamt)", 14), ("note", "Notiz", 22))):
            tk.Label(form, text=lab, font=font(9), fg=C["mute"], bg=C["card"]).grid(row=0, column=i, sticky="w", padx=10, pady=(10, 0))
            ttk.Entry(form, textvariable=self.v[k], width=w).grid(row=1, column=i, padx=10, pady=(2, 10))
        ttk.Button(form, text="Hinzufügen", style="Accent.TButton", command=self._add).grid(row=1, column=5, padx=10)
        self.tv = ttk.Treeview(self, columns=("c", "d", "q", "e", "n"), show="headings", height=10, selectmode="browse")
        for k, t, w, a in (("c", "Coin", 70, "w"), ("d", "Datum", 100, "w"), ("q", "Menge", 120, "e"), ("e", "Bezahlt (€)", 110, "e"), ("n", "Notiz", 260, "w")):
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor=a)
        self.tv.pack(fill="both", expand=True, padx=18, pady=(0, 6))
        bar = tk.Frame(self, bg=C["bg"])
        bar.pack(pady=(0, 14))
        ttk.Button(bar, text="Ausgewählten entfernen", command=self._remove).pack(side="left", padx=6)
        ttk.Button(bar, text="Aus CSV importieren …", command=self._import).pack(side="left", padx=6)
        ttk.Button(bar, text="Schließen", command=self.destroy).pack(side="left", padx=6)
        self._fill()

    def _fill(self):
        self.tv.delete(*self.tv.get_children())
        for coin, rows in sorted(hold.manual_buys(self.f).items()):
            for i, m in enumerate(rows):
                self.tv.insert("", "end", iid=f"{coin}|{i}", values=(coin, time.strftime("%d.%m.%Y", time.localtime(m["ts"] / 1000)), fmt_qty(m["qty"]), f"{m['eur']:,.2f}", m.get("note", "")))

    def _add(self):
        try:
            ts = int(time.mktime(time.strptime(self.v["date"].get().strip(), "%d.%m.%Y")) * 1000)
            if not (1230768000000 <= ts <= time.time() * 1000 + 86_400_000):                 # 2009 … heute
                raise ValueError("Das Datum muss zwischen 2009 und heute liegen.")
            qty = float(self.v["qty"].get().replace(",", "."))
            eur = float(self.v["eur"].get().replace(",", ".") or 0)
            coin = self.v["coin"].get().strip().upper()
            if not coin:
                raise ValueError("Bitte einen Coin eintragen.")
            hold.add_manual_buy(self.f, coin, ts, qty, eur, self.v["note"].get())
        except (ValueError, OverflowError, OSError) as e:
            messagebox.showwarning("Kauf nachtragen", f"Bitte Datum (TT.MM.JJJJ), Menge und Betrag als Zahlen eingeben.\n({e})", parent=self)
            return
        for k in ("qty", "eur", "note"):
            self.v[k].set("")
        self._fill()
        self.app.engine.refresh()

    def _import(self):
        """Käufe aus einer CSV-Datei (z. B. Binance „Handelsverlauf“) übernehmen – mit Vorschau."""
        from tkinter import filedialog
        from trading_bot import csvimport
        path = filedialog.askopenfilename(title="CSV mit Käufen auswählen", filetypes=[("CSV", "*.csv"), ("Alle Dateien", "*.*")], parent=self)
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
        except OSError as e:
            messagebox.showwarning("CSV-Import", f"Datei nicht lesbar: {e}", parent=self)
            return
        snap = self.app.snap
        rate = snap.eur_rate if snap else None
        rows, notes = csvimport.parse(text, rate)
        rows = csvimport.new_only(rows, hold.manual_buys(self.f))
        if not rows:
            messagebox.showinfo("CSV-Import", "Keine neuen Käufe gefunden.\n\n" + "\n".join(notes), parent=self)
            return
        prev = "\n".join(f"{time.strftime('%d.%m.%Y', time.localtime(r['ts'] / 1000))}  {r['coin']}  {fmt_qty(r['qty'])} Stück  {r['eur']:,.2f} €" for r in rows[:8])
        more = f"\n… und {len(rows) - 8} weitere" if len(rows) > 8 else ""
        if not messagebox.askyesno("CSV-Import", f"{len(rows)} Kauf/Käufe gefunden:\n\n{prev}{more}\n\n" + ("\n".join(notes) + "\n\n" if notes else "") +
                                   "Wichtig: Übernimm nur Käufe, die das Programm nicht schon selbst findet – sonst werden sie doppelt gezählt.\n\nJetzt übernehmen?", parent=self):
            return
        for r in rows:
            try:
                hold.add_manual_buy(self.f, r["coin"], r["ts"], r["qty"], r["eur"], r["note"])
            except ValueError:
                continue
        self._fill()
        self.app.engine.refresh()

    def _remove(self):
        sel = self.tv.selection()
        if sel:
            coin, idx = sel[0].split("|")
            hold.remove_manual_buy(self.f, coin, int(idx))
            self._fill()
            self.app.engine.refresh()
