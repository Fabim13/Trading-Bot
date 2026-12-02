"""Oberflächen- und Motor-Tests. Die GUI-Tests werden übersprungen, wenn kein Tk/Bildschirm vorhanden ist."""
import queue

import pytest


def test_engine_produces_snapshots_and_survives_errors(monkeypatch):
    from krypto_ui.engine import Engine
    from trading_bot.config import Config
    calls = {"n": 0}

    class FakeAdv:
        notes, source, eur_rate, market, scanned = [], "test", 1.1, {"fear_greed": 40}, 3

        def scan(self):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("Netz weg")
            return [], [], []
    q = queue.Queue()
    e = Engine(Config(refresh_minutes=1), q)

    def fake_build():
        e.adv, e.guardian, e.guard_msg, e.reload_flag = FakeAdv(), None, "Wächter aus", False
    monkeypatch.setattr(e, "_build", fake_build)
    e.start()
    first = q.get(timeout=5)[1]
    assert first.error == "Netz weg" and first.guardian == "Wächter aus"        # Fehler -> Snapshot mit Fehlertext, kein Absturz
    e.refresh()
    second = q.get(timeout=5)[1]
    assert second.error == "" and second.market["fear_greed"] == 40 and second.scanned == 3
    e.stop()


def _tk_or_skip():
    tkinter = pytest.importorskip("tkinter")
    try:
        r = tkinter.Tk()
        r.destroy()
    except tkinter.TclError:
        pytest.skip("kein Bildschirm verfügbar")


def _window():
    """Hauptfenster erzeugen; fällt Tk auf dem Testrechner zufällig aus (z. B. „Can't find a usable init.tcl“), wird der Test übersprungen."""
    from krypto_ui.main import MainWindow
    import tkinter
    try:
        return MainWindow(start_engine=False)
    except tkinter.TclError as e:
        pytest.skip(f"Tk nicht verfügbar: {str(e)[:60]}")


def test_gui_builds_and_renders_demo(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        w.apply_snapshot(demo_snapshot())
        w.update()
        assert len(w.market.tv.get_children()) >= 6 and "SOLUSDT" in w.details
        w.market.q.set("sol")                                   # Suche filtert
        assert w.market.tv.get_children() == ("SOLUSDT",)
        w.show_detail("SOLUSDT")                                # Detailfenster öffnet ohne Fehler
        assert w.settingsv.collect()["risk_profile"] == "vorsichtig"
    finally:
        w.destroy()


def test_positions_tab_warns_when_account_unreadable_and_diagnosis_opens(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from dataclasses import replace
    from krypto_ui.demo import demo_snapshot
    from krypto_ui.views import AccountDialog
    w = _window()
    try:
        snap = demo_snapshot()
        snap.source, snap.advices = "manuell (data/holdings.json)", []       # Lesen fehlgeschlagen -> manuelle Liste
        snap.notes = ["Binance-Konto nicht lesbar (400 -1021) – nutze manuelle Liste"]
        w.cfg = replace(w.cfg, api_key="K" * 64, api_secret="S" * 64)
        w.apply_snapshot(snap)
        w.update()
        assert "NICHT gelesen" in w.positions.info.cget("text")              # keine falsche Erfolgsmeldung mehr
        d = AccountDialog(w, demo_snapshot())
        w.update()
        assert len(d.winfo_children()) > 3
        d.destroy()
    finally:
        w.destroy()


def _drain(w, ms=600):
    import time
    end = time.time() + ms / 1000
    while time.time() < end:
        w.update()
        time.sleep(0.01)


def test_smooth_wheel_scrolling_handles_small_deltas_and_child_widgets(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    import tkinter as tk
    from krypto_ui.widgets import _on_wheel, _wheel_pixels
    w = _window()
    try:
        w.geometry("900x600+0+0")
        sf = w.overview.sf
        for i in range(60):                                                  # genug Inhalt zum Scrollen
            tk.Label(sf.inner, text=f"Zeile {i}", bg="#000", fg="#fff", height=2).pack(fill="x")
        w.update(); w.update_idletasks()
        assert sf.cv.yview()[0] == 0.0

        class Ev:                                                            # Touchpad: viele kleine Deltas (früher: int(-30/120) == 0 -> NICHTS)
            num, delta = 0, -30
        assert _wheel_pixels(Ev) == 15.0
        for _ in range(8):
            sf.scroll_by(_wheel_pixels(Ev))
        _drain(w)
        moved = sf.cv.yview()[0]
        assert moved > 0                                                     # kleine Schritte summieren sich jetzt
        # pixelgenau: 8 × 15 px = 120 px
        total = sf.inner.winfo_reqheight()
        assert abs(moved * total - 120) < 8

        # Rad über einem KIND-Element (früher: Scrollen fiel aus, sobald der Zeiger über einem Kind stand)
        child = sf.inner.winfo_children()[-1]
        w.nb.select(0)
        w.update()
        class E2:
            num, delta = 0, -240
            widget = child
            x_root, y_root = child.winfo_rootx() + 5, child.winfo_rooty() + 5
        before = sf.cv.yview()[0]
        res = _on_wheel(E2)
        _drain(w)
        assert res == "break" or sf.cv.yview()[0] >= before
        assert sf.cv.yview()[0] >= before

        # Kein Scrollen, wenn der Inhalt in den Bereich passt
        sf2 = w.market.tv                                                    # Treeview scrollt selbst -> Handler überlässt es ihm
        class E3:
            num, delta, widget = 0, -120, sf2
            x_root, y_root = sf2.winfo_rootx() + 5, sf2.winfo_rooty() + 5
        assert _on_wheel(E3) is None
    finally:
        w.destroy()


def test_sell_button_asks_confirmation_and_calls_engine(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from dataclasses import replace
    from krypto_ui import views
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        calls, asked = [], []
        w.engine.sell_now = lambda s: calls.append(s)
        monkeypatch.setattr(views.messagebox, "askyesno", lambda t, m, **k: (asked.append(m) or True))
        monkeypatch.setattr(views.messagebox, "showinfo", lambda *a, **k: None)
        w.apply_snapshot(demo_snapshot())
        w.update()
        w.positions._sell()                                                       # nichts ausgewählt -> kein Verkauf
        assert calls == []
        w.positions.tv.selection_set("XRPUSDT")
        w.positions._sell()                                                       # ohne API-Key -> kein Verkauf
        assert calls == []
        w.cfg = replace(w.cfg, api_key="K" * 64, api_secret="S" * 64)
        w.positions._sell()
        assert calls == ["XRPUSDT"] and "ECHTE ORDER" in asked[-1] and "9 XRP" in asked[-1]       # Rückfrage mit Details, dann Verkauf
        monkeypatch.setattr(views.messagebox, "askyesno", lambda t, m, **k: False)
        w.positions._sell()
        assert calls == ["XRPUSDT"]                                               # "Nein" -> kein zweiter Verkauf
    finally:
        w.destroy()


def test_positions_full_note_is_readable_below_table(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        snap = demo_snapshot()
        long_note = "Stop-Loss bei Binance auf 0.9267 setzen/nachziehen  ·  Zusatzinfo zur Trend-Lage: " + "Dagegen: Kurs unter dem 200-Tage-Durchschnitt. " * 4
        snap.advices[0].note = long_note
        w.apply_snapshot(snap)
        w.update()
        tv = w.positions.tv
        shown = tv.set(snap.advices[0].symbol, "note")
        assert len(shown) <= 70 and "Zusatzinfo" not in shown                 # Tabelle: kurzer Hinweis
        tv.selection_set(snap.advices[0].symbol)
        w.update()
        text = w.positions.detail.cget("text")
        assert long_note in text and "Trend-Lage:" in text                          # Feld darunter: VOLLER Hinweis + Halte-Check
        assert "automatisch von Binance gelesen (" not in w.positions.info.cget("text")   # kein doppelter Text mehr
    finally:
        w.destroy()


def test_overview_explains_few_coins_and_missing_suggestions(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        def texts():
            out = []
            def walk(x):
                for c in x.winfo_children():
                    try:
                        out.append(c.cget("text"))
                    except Exception:
                        pass
                    walk(c)
            walk(w.overview.sf.inner)
            return " | ".join(t for t in out if isinstance(t, str))
        snap = demo_snapshot()
        snap.suggestions, snap.scanned = [], 5
        snap.universe = {"mode": "auto", "wanted": 30, "min_volume": 5e7, "above_volume": 5, "fallback": ""}
        snap.no_buy_reasons = [("Bitcoin im Abwärtstrend – keine Käufe von Altcoins", 4), ("Kurs unter EMA200", 1)]
        w.apply_snapshot(snap)
        w.update()
        t = texts()
        assert "Nur 5 Coins geprüft" in t and "50 Mio USDT" in t and "Mindest-Handelsvolumen senken" in t
        assert "Häufigste Gründe" in t and "4× Bitcoin im Abwärtstrend" in t
    finally:
        w.destroy()


def test_price_cap_banner_and_per_piece_price_on_card(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        snap = demo_snapshot()
        snap.universe = {"mode": "auto", "wanted": 30, "min_volume": 1e7, "above_volume": 30, "fallback": "", "max_price_eur": 5.0, "price_filtered": 12}
        w.apply_snapshot(snap)
        w.update()
        out = []
        def walk(x):
            for c in x.winfo_children():
                try:
                    out.append(str(c.cget("text")))
                except Exception:
                    pass
                walk(c)
        walk(w.overview.sf.inner)
        text = " | ".join(out)
        assert "Preisgrenze aktiv" in text and "bis 5 € pro Stück" in text and "12 liquide Coins" in text
        assert "€ pro Stück" in text                                         # Karte zeigt den Stückpreis in Euro
    finally:
        w.destroy()


def test_engine_serialises_guardian_run_and_manual_sell(monkeypatch):
    import time as _t
    from krypto_ui.engine import Engine
    from trading_bot import manual
    from trading_bot.config import Config
    q = queue.Queue()
    e = Engine(Config(refresh_minutes=1), q)
    seen = {}

    class G:
        state = {}
        def run_once(self): seen["guardian_locked"] = e.lock._is_owned()
        def _save(self): pass

    class A:
        notes, source, eur_rate, market, scanned, client = [], "t", 1.1, {}, 0, object()
        def scan(self): return [], [], []

    def fake_build():
        e.adv, e.guardian, e.guard_msg, e.reload_flag = A(), G(), "x", False
    monkeypatch.setattr(e, "_build", fake_build)
    monkeypatch.setattr(manual, "sell_all", lambda *a, **k: (seen.__setitem__("sell_locked", e.lock._is_owned()) or manual.SellResult(False, "x")))
    e.start()
    q.get(timeout=5)                                                       # erster Snapshot -> Wächter-Lauf lief
    e.sell_now("XRPUSDT")
    for _ in range(50):
        if "sell_locked" in seen:
            break
        _t.sleep(0.05)
    e.stop()
    assert seen.get("guardian_locked") is True and seen.get("sell_locked") is True       # beide halten die gemeinsame Sperre


def test_selfcheck_dialog_renders(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.views import SelfCheckDialog
    w = _window()
    try:
        d = SelfCheckDialog(w, [("Marktdaten (Binance)", "ok", "Kurse werden gelesen."), ("Earn-Zinsen", "warn", "Nicht abrufbar."), ("Datenordner", "fail", "Nicht beschreibbar.")])
        w.update()
        d.destroy()
    finally:
        w.destroy()


def test_popup_shows_and_closes(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui import popup
    w = _window()
    try:
        p = popup.show(w, [("pos", "Neuer Kaufvorschlag: XRP", "Zum Halten – ca. 18 €"), ("neg", "ETH: Warnung", "Delisting (Binance)")], seconds=60)
        w.update()
        assert p is not None and p.winfo_exists()
        p.destroy()
        assert popup.show(w, []) is None
    finally:
        w.destroy()


def test_tax_year_dialog_renders(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.views import TaxYearDialog
    w = _window()
    try:
        d = {"year": 2025, "rows": [{"coin": "XRP", "sold_qty": 20.0, "taxable": 5.0, "free": 0.0, "unknown_qty": 0.0, "taxable_eur": 4.5, "free_eur": 0.0}],
             "taxable_eur": 4.5, "free_eur": 0.0, "unknown": False, "freigrenze": 1000.0, "days": 365, "over": False, "used_pct": 0.45}
        dlg = TaxYearDialog(w, d)
        w.update()
        dlg.destroy()
    finally:
        w.destroy()


def test_probe_dialog_renders(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.views import SelfCheckDialog
    w = _window()
    try:
        d = SelfCheckDialog(w, [("XRP", "ok", "Schutzauftrag wäre gültig."), ("PEPE", "fail", "zu klein")], title="Probelauf der Schutzaufträge",
                            head="Würde Binance die Schutzaufträge annehmen?", summary="1 Position(en) würden abgelehnt.", foot="Es wurde nichts aufgegeben.")
        w.update()
        d.destroy()
    finally:
        w.destroy()


def test_unexpected_gui_error_is_reported_not_swallowed(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    import logging
    from tkinter import messagebox
    asked = []
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: asked.append(a) or False)
    w = _window()
    recs = []

    class H(logging.Handler):
        def emit(self, r): recs.append(r.getMessage())
    h = H()
    logging.getLogger("app").addHandler(h)
    try:
        try:
            raise ValueError("kaputt im Test")
        except ValueError as e:
            w.report_callback_exception(type(e), e, e.__traceback__)
            w.report_callback_exception(type(e), e, e.__traceback__)           # zweiter Fehler direkt danach: kein zweites Fenster
        assert len(asked) == 1 and "Fehlerbericht" in asked[0][1]
        assert any("kaputt im Test" in r for r in recs) and len(recs) == 2          # beide stehen im Protokoll
    finally:
        logging.getLogger("app").removeHandler(h)
        w.destroy()


def test_positions_show_euro_values(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        snap = demo_snapshot()
        w.apply_snapshot(snap)
        w.update()
        vals = w.positions.tv.item("ETHUSDT")["values"]
        a = next(x for x in snap.advices if x.symbol == "ETHUSDT")
        assert "Wert (€)" in [w.positions.tv.heading(c)["text"] for c in w.positions.tv["columns"]]
        assert f"{a.qty * a.price / snap.eur_rate:,.2f}" in [str(v) for v in vals]
        def texts(widget):
            for c in widget.winfo_children():
                yield from texts(c)
                try:
                    yield c.cget("text")
                except Exception:
                    pass
        assert any("€  ·" in t for t in texts(w.overview))                              # Karte: Wert und Ergebnis in Euro
    finally:
        w.destroy()


def test_onboarding_card_shows_and_can_be_hidden(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        snap = demo_snapshot()
        w.apply_snapshot(snap)
        w.update()

        def texts(widget):
            for c in widget.winfo_children():
                yield from texts(c)
                try:
                    yield c.cget("text")
                except Exception:
                    pass
        assert any("Erste Schritte" in t for t in texts(w.overview))
        w.mark_done("onboarding_hidden")
        w.update()
        assert not any("Erste Schritte" in t for t in texts(w.overview))
        assert w.settings["onboarding_hidden"] is True
    finally:
        w.destroy()


def test_tooltips_show_and_hide(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    import tkinter as tk
    from krypto_ui.widgets import Tooltip, kv_row
    from trading_bot.plain import TIPS
    w = _window()
    try:
        w.update()
        lab = tk.Label(w, text="Beispiel")
        lab.pack()
        t = Tooltip(lab, "Eine Erklärung")
        w.update()
        t._show()
        w.update()
        assert t.win is not None and t.win.winfo_exists()
        t._leave()
        assert t.win is None
        # kv_row hängt Erklärungen für bekannte Fachbegriffe automatisch an
        f = tk.Frame(w, bg="#000000")
        f.pack()
        r = kv_row(f, "Gebühren", "0,30 €")
        assert "Gebühren" in TIPS and r.winfo_children()[0].bind("<Enter>")
    finally:
        w.destroy()


def test_manual_buy_dialog_adds_and_removes(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from trading_bot import holdings
    from krypto_ui.views import ManualBuyDialog
    w = _window()
    try:
        f = str(tmp_path / "h.json")
        d = ManualBuyDialog(w, f, ["XRP"])
        d.v["date"].set("05.01.2024"); d.v["qty"].set("10,5"); d.v["eur"].set("8,40"); d.v["note"].set("Geschenk")
        d._add()
        assert holdings.manual_buys(f)["XRP"][0]["qty"] == 10.5 and len(d.tv.get_children()) == 1
        d.tv.selection_set(d.tv.get_children()[0])
        d._remove()
        assert holdings.manual_buys(f) == {} and len(d.tv.get_children()) == 0
        d.destroy()
    finally:
        w.destroy()


def test_perf_card_renders(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        snap = demo_snapshot()
        w.apply_snapshot(snap)
        w.update()

        def texts(widget):
            for c in widget.winfo_children():
                yield from texts(c)
                try:
                    yield c.cget("text")
                except Exception:
                    pass
        t = " ".join(texts(w.overview))
        assert "Entwicklung deines Depots" in t and "hättest du nur Bitcoin gehalten" in t and "Prozentpunkte" in t
        snap.perf = None
        w.apply_snapshot(snap)
        w.update()
        assert "Entwicklung deines Depots" not in " ".join(texts(w.overview))                  # ohne Daten keine Karte
    finally:
        w.destroy()


def test_brake_button_toggles_stop_file(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    import os
    from tkinter import messagebox
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    w = _window()
    try:
        assert not w.brake_on() and "pausieren" in w.brake_btn.cget("text")
        w._toggle_brake()
        assert w.brake_on() and os.path.exists(w.cfg.stop_file) and "fortsetzen" in w.brake_btn.cget("text")
        w._toggle_brake()
        assert not w.brake_on() and "pausieren" in w.brake_btn.cget("text")
    finally:
        w.destroy()


def test_pause_banner_shows(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        snap = demo_snapshot()
        snap.pause = ("3 Notfall-Stops in den letzten 14 Tagen – Kaufpause bis 09.12.2026", None)

        def texts(widget):
            for c in widget.winfo_children():
                yield from texts(c)
                try:
                    yield c.cget("text")
                except Exception:
                    pass
        w.apply_snapshot(snap)
        w.update()
        assert any("Kaufvorschläge pausieren" in t and "Notfall-Stops" in t for t in texts(w.overview))
    finally:
        w.destroy()


def test_depotcheck_card_renders(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        w.apply_snapshot(demo_snapshot())
        w.update()

        def texts(widget):
            for c in widget.winfo_children():
                yield from texts(c)
                try:
                    yield c.cget("text")
                except Exception:
                    pass
        t = " ".join(texts(w.overview))
        assert "Depot-Check" in t and "keine Anlageberatung" in t
    finally:
        w.destroy()


def test_target_allocation_card_renders(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        w.cfg.target_weights = "ETH 30; XRP 30; SOL 40"
        w.apply_snapshot(demo_snapshot())
        w.update()

        def texts(widget):
            for c in widget.winfo_children():
                yield from texts(c)
                try:
                    yield c.cget("text")
                except Exception:
                    pass
        t = " ".join(texts(w.overview))
        assert "Zielverteilung" in t and "Als Nächstes aufstocken" in t and "SOL" in t
    finally:
        w.destroy()


def test_savings_card_due_and_done(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    w = _window()
    try:
        w.cfg.savings_on, w.cfg.savings_eur, w.cfg.savings_days = True, 40.0, 30
        w.apply_snapshot(demo_snapshot())
        w.update()

        def texts(widget):
            for c in widget.winfo_children():
                yield from texts(c)
                try:
                    yield c.cget("text")
                except Exception:
                    pass
        t = " ".join(texts(w.overview))
        assert "Sparplan fällig: 40 €" in t and "Passender Coin laut Programm: SOL" in t
        w.savings_done()
        w.update()
        t2 = " ".join(texts(w.overview))
        assert "Sparplan fällig" not in t2 and "nächster Termin" in t2
    finally:
        w.destroy()


def test_manual_buy_dialog_csv_import(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from tkinter import filedialog, messagebox
    from trading_bot import holdings
    from krypto_ui.demo import demo_snapshot
    from krypto_ui.views import ManualBuyDialog
    csvf = tmp_path / "trades.csv"
    csvf.write_text("Date(UTC),Pair,Side,Price,Executed,Amount,Fee\n2025-03-01 10:00:00,XRPEUR,BUY,0.5,20XRP,10EUR,0.01XRP\n", encoding="utf-8")
    monkeypatch.setattr(filedialog, "askopenfilename", lambda **k: str(csvf))
    asked = []
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    infos = []
    monkeypatch.setattr(messagebox, "showinfo", lambda *a, **k: infos.append(a))
    w = _window()
    try:
        w.apply_snapshot(demo_snapshot())
        f = str(tmp_path / "h.json")
        d = ManualBuyDialog(w, f, ["XRP"])
        d._import()
        assert asked and "1 Kauf/Käufe gefunden" in asked[0][1] and "doppelt gezählt" in asked[0][1]
        assert holdings.manual_buys(f)["XRP"][0]["eur"] == 10.0 and len(d.tv.get_children()) == 1
        d._import()                                                                      # zweiter Import derselben Datei: nichts Neues
        assert len(holdings.manual_buys(f)["XRP"]) == 1 and infos and "Keine neuen Käufe" in infos[0][1]
        d.destroy()
    finally:
        w.destroy()


def test_real_advisor_output_renders_everywhere(tmp_path, monkeypatch):
    """Integration: echter Advisor + Engine-Thread + echte Snapshot-Daten (nicht die Demo) in allen Ansichten und Dialogen."""
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    import queue as _q
    from tests.test_longterm import _lt_client, _lt_cfg
    from trading_bot import holdings as hold
    from trading_bot.advisor import Advisor
    from krypto_ui.engine import Engine
    from krypto_ui.views import AccountDialog, DetailDialog, SelfCheckDialog, TaxYearDialog
    cfg = _lt_cfg(tmp_path, budget_eur=300, news_on=False, coin_info=False, savings_on=True)
    hold.add(cfg.holdings_file, "ETHUSDT", 1.2, 20.0)
    q = _q.Queue()
    eng = Engine(cfg, q)
    adv = Advisor(cfg, _lt_client(price=1.0))
    eng.adv, eng.guardian, eng.guard_msg, eng.reload_flag = adv, None, "Wächter: Testlauf (keine Orders)", False
    eng._build = lambda: None
    eng.start()
    snap = q.get(timeout=20)[1]
    eng.stop()
    assert snap.error == "" and snap.advices and snap.advices[0].symbol == "ETHUSDT"
    w = _window()
    try:
        w.cfg = cfg
        w.apply_snapshot(snap)
        for i in range(6):
            w.nb.select(i)
            w.update()
        for sym in list(w.details)[:3]:
            d = DetailDialog(w, w.details[sym])
            w.update()
            d.destroy()
        w.positions.tv.selection_set(w.positions.tv.get_children()[0])
        w.positions._show_detail()
        AccountDialog(w, snap).destroy()
        td = TaxYearDialog(w, {"year": 2025, "rows": [], "details": [], "taxable_eur": 0.0, "free_eur": 0.0, "unknown": False, "freigrenze": 1000.0, "days": 365, "over": False, "used_pct": 0.0})
        td.destroy()
        SelfCheckDialog(w, [("X", "ok", "gut")]).destroy()
        w.update()
    finally:
        w.destroy()
