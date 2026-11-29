import csv

from trading_bot import manual
from trading_bot.client import BinanceError
from trading_bot.config import Config


class SellClient:
    """Fake-Binance für den manuellen Verkauf. Hat ABSICHTLICH keine Kauf-Methode."""
    api_key, api_secret = "k" * 64, "s" * 64

    def __init__(self, free=16.2215575643, balances=None, withdraw=False, reject=False, price=0.95):
        self.free, self.withdraw, self.reject, self._price = free, withdraw, reject, price
        self._bal = balances if balances is not None else {"XRP": free}
        self.cancelled, self.sold = [], []

    def withdrawals_enabled(self): return self.withdraw
    def balances(self): return self._bal
    def all_prices(self): return {"XRPUSDT": self._price, "AAAUSDT": 1.0}
    def my_trades(self, s, limit=1000): return []
    def price(self, s): return self._price
    def free_asset(self, a): return self.free
    def round_qty(self, s, q): return int(q * 10) / 10                       # Schrittweite 0,1
    def min_notional(self, s): return 5.0
    def cancel_oco(self, s, lid): self.cancelled.append(lid)

    def market_sell(self, s, q):
        if self.reject:
            raise BinanceError('400 {"code":-2010,"msg":"insufficient balance"}')
        self.sold.append((s, q))
        return {"executedQty": str(q), "cummulativeQuoteQty": str(q * self._price)}


def _cfg(tmp_path):
    return Config(journal_file=str(tmp_path / "t.csv"), holdings_file=str(tmp_path / "h.json"), state_file=str(tmp_path / "s.json"))


def test_sell_all_cancels_oco_sells_free_amount_and_logs(tmp_path):
    from trading_bot import holdings
    cfg = _cfg(tmp_path)
    holdings.set_override(cfg.holdings_file, "XRPUSDT", 0.9448)               # dein Cost Price
    cl = SellClient()
    state = {"XRPUSDT": {"oco_id": 77, "oco_stop": 0.9}, "OTHERUSDT": {"oco_id": 5}}
    res = manual.sell_all(cl, cfg, "xrpusdt", state)
    assert res.ok and cl.cancelled == [77] and cl.sold == [("XRPUSDT", 16.2)]       # abgerundet auf die Schrittweite
    assert "XRPUSDT" not in state and "OTHERUSDT" in state                          # nur dieser Schutz-Eintrag entfernt
    assert abs(res.pnl - (0.95 - 0.9448) * 16.2) < 1e-9
    rows = list(csv.DictReader(open(cfg.journal_file, encoding="utf-8")))
    assert rows[-1]["side"] == "SELL" and "Manueller Verkauf" in rows[-1]["reason"]


def test_sell_all_refuses_unsafe_or_missing_key(tmp_path):
    cfg = _cfg(tmp_path)
    cl = SellClient(withdraw=True)
    r = manual.sell_all(cl, cfg, "XRPUSDT", {})
    assert not r.ok and "Auszahlungen" in r.message and cl.sold == []                # Key mit Auszahlungsrecht: nie verkaufen
    none = SellClient(); none.api_key = ""
    r2 = manual.sell_all(none, cfg, "XRPUSDT", {})
    assert not r2.ok and "API-Key" in r2.message and none.sold == []
    unknown = SellClient(); unknown.withdrawals_enabled = lambda: None               # Rechte nicht prüfbar
    assert not manual.sell_all(unknown, cfg, "XRPUSDT", {}).ok


def test_sell_all_explains_locked_or_earn_coins_and_other_failures(tmp_path):
    cfg = _cfg(tmp_path)
    earn = SellClient(free=0.0, balances={"LDXRP": 16.2})                            # nur im Earn-Produkt
    r = manual.sell_all(earn, cfg, "XRPUSDT", {})
    assert not r.ok and "Earn" in r.message and earn.sold == []
    locked = SellClient(free=0.0, balances={"XRP": 16.2})                            # in fremdem Auftrag gebunden
    assert "gebunden" in manual.sell_all(locked, cfg, "XRPUSDT", {}).message
    tiny = SellClient(free=1.0, balances={"XRP": 1.0}, price=2.0)                    # 2 USDT < Minimum
    assert "zu klein" in manual.sell_all(tiny, cfg, "XRPUSDT", {}).message
    gone = SellClient(balances={"BTC": 0.0})
    assert "Kein Bestand" in manual.sell_all(gone, cfg, "XRPUSDT", {}).message
    rej = SellClient(reject=True)
    r2 = manual.sell_all(rej, cfg, "XRPUSDT", {"XRPUSDT": {"oco_id": 1}})
    assert not r2.ok and "abgelehnt" in r2.message


def test_manual_module_cannot_buy():
    import inspect
    src = inspect.getsource(manual)
    assert "market_buy" not in src and '"BUY"' not in src


def test_state_roundtrip(tmp_path):
    p = str(tmp_path / "x" / "s.json")
    assert manual.load_state(p) == {}
    manual.save_state(p, {"A": {"oco_id": 1}})
    assert manual.load_state(p) == {"A": {"oco_id": 1}}
