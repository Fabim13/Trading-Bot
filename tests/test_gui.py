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


def test_gui_builds_and_renders_demo(tmp_path, monkeypatch):
    _tk_or_skip()
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    from krypto_ui.demo import demo_snapshot
    from krypto_ui.main import MainWindow
    w = MainWindow(start_engine=False)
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
    from krypto_ui.main import MainWindow
    from krypto_ui.views import AccountDialog
    w = MainWindow(start_engine=False)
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
