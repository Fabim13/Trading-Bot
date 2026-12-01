from trading_bot import selfcheck


class Cfg:
    holdings_file = ""


class Good:
    api_key = "k"
    def price(self, s): return 90000.0
    def clock_drift_ms(self): return 200
    def balances(self): return {"XRP": 20.0, "USDT": 5.0}
    def withdrawals_enabled(self): return False
    def fiat_buys(self, b, e): return [{"x": 1}]
    def convert_trades(self, b, e): return []
    def earn_flexible(self): return {"XRP": 1.2}


class FakeNews:
    status, items, headlines = "4 Quellen erreichbar", [1], []
    def refresh(self, force=False): pass


class FakeCoin:
    by_symbol = {"BTC": 1}
    def refresh(self, force=False): pass


def levels(res):
    return {n: l for n, l, _ in res}


def test_selfcheck_all_good(tmp_path):
    cfg = Cfg(); cfg.holdings_file = str(tmp_path / "h.json")
    res = selfcheck.run(cfg, Good(), news=FakeNews(), coin=FakeCoin(), fear_greed=42)
    assert all(l == "ok" for _, l, _ in res), res
    assert selfcheck.summary(res) == "Alles funktioniert."


def test_selfcheck_reports_problems_in_plain_language(tmp_path):
    class Bad(Good):
        def balances(self): raise RuntimeError('400 {"code":-2015,"msg":"Invalid API-key, IP, or permissions for action"}')
        def withdrawals_enabled(self): return True
        def fiat_buys(self, b, e): raise RuntimeError("403 Forbidden")
        def earn_flexible(self): raise RuntimeError("timed out")
        def clock_drift_ms(self): return 9000
    cfg = Cfg(); cfg.holdings_file = str(tmp_path / "h.json")
    res = selfcheck.run(cfg, Bad(), news=FakeNews(), coin=FakeCoin(), fear_greed=lambda: None)
    lv = levels(res)
    assert lv["Binance-Konto lesen"] == "fail" and lv["Sicherheit des Schlüssels"] == "fail"
    assert lv["Apple-Pay-/Karten-Käufe"] == "warn" and lv["Earn-Zinsen"] == "warn" and lv["Uhrzeit deines PCs"] == "warn" and lv["Stimmung der Anleger"] == "warn"
    text = " ".join(t for _, _, t in res)
    assert "Berechtigung „Lesen“" in text and "AUSZAHLEN" in text and "Keine Verbindung zum Internet" in text and "Problem" in selfcheck.summary(res)


def test_selfcheck_without_key_and_unwritable_folder(tmp_path):
    class NoKey(Good):
        api_key = ""
    blocker = tmp_path / "datei.txt"                                     # Ordner unter einer Datei lässt sich auf jedem System nicht anlegen
    blocker.write_text("x", encoding="utf-8")
    cfg = Cfg(); cfg.holdings_file = str(blocker / "unter" / "h.json")
    res = selfcheck.run(cfg, NoKey(), news=FakeNews(), coin=FakeCoin(), fear_greed=50)
    lv = levels(res)
    assert lv["Binance-Konto lesen"] == "warn" and lv["Datenordner"] == "fail" and "Apple-Pay-/Karten-Käufe" not in lv
