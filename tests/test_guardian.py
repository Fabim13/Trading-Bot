import numpy as np
import pandas as pd

from trading_bot.config import Config
from trading_bot.guardian import Guardian, compute_levels
from trading_bot.risk import Position


class GClient:
    """Fake-Binance. Hat ABSICHTLICH keine Kauf-Methode: ein Kaufversuch würde sofort scheitern."""
    api_key = "k"

    def __init__(self, series, balances, trades=None, oco=None):
        self.series, self._b, self._t, self.oco = series, balances, trades or {}, oco
        self.placed, self.cancelled, self.sold = [], [], []

    def balances(self): return self._b
    def all_prices(self): return {s: float(v[-1]) for s, v in self.series.items()}
    def my_trades(self, sym, limit=1000): return self._t.get(sym, [])
    def ticker_24h(self, s): return {"price": float(self.series[s][-1]), "change_pct": 0, "quote_volume": 1e9}
    def round_qty(self, s, q): return int(q * 1e5) / 1e5
    def min_notional(self, s): return 5.0

    def klines(self, s, i, n):
        c = np.array(self.series[s], dtype=float)
        return pd.DataFrame({"open_time": np.arange(len(c)) * 3_600_000 + 1_000, "open": c,
                             "high": c * 1.001, "low": c * 0.999, "close": c})

    def place_oco_sell(self, s, qty, tp, stop):
        self.placed.append((s, qty, tp, stop)); return {"orderListId": 42}

    def cancel_oco(self, s, lid): self.cancelled.append(lid)
    def oco_result(self, s, lid): return self.oco

    def market_sell(self, s, qty):
        self.sold.append((s, qty)); p = self.series[s][-1]
        return {"executedQty": str(qty), "cummulativeQuoteQty": str(qty * p)}


def _cfg(tmp_path, **kw):
    kw.setdefault("dry_run", False)
    return Config(state_file=str(tmp_path / "g.json"), journal_file=str(tmp_path / "t.csv"),
                  stop_file=str(tmp_path / "STOP"), holdings_file=str(tmp_path / "h.json"), **kw)


UP = list((100 + np.arange(250) * 0.2 + 2 * np.sin(np.arange(250) / 3))[:244])
DOWN = list(np.linspace(200, 120, 250))
BUYTRADE = lambda p: {"AAAUSDT": [{"time": 10, "isBuyer": True, "qty": "1", "price": str(p), "commissionAsset": "BNB"}]}


def test_guardian_protects_new_holding_with_oco(tmp_path):
    price = UP[-1]
    cl = GClient({"AAAUSDT": UP}, {"AAA": 1.0}, BUYTRADE(price))
    g = Guardian(_cfg(tmp_path), cl)
    g.run_once()
    assert cl.placed and cl.placed[0][0] == "AAAUSDT" and cl.sold == []
    s, qty, tp, stop = cl.placed[0]
    assert stop < price < tp and g.state["AAAUSDT"]["oco_id"] == 42


def test_guardian_dry_run_places_nothing(tmp_path):
    cl = GClient({"AAAUSDT": UP}, {"AAA": 1.0}, BUYTRADE(UP[-1]))
    Guardian(_cfg(tmp_path, dry_run=True), cl).run_once()
    assert cl.placed == [] and cl.sold == [] and cl.cancelled == []


def test_guardian_sells_on_sell_signal_and_cancels_oco(tmp_path):
    cl = GClient({"AAAUSDT": DOWN}, {"AAA": 1.0}, BUYTRADE(150))
    g = Guardian(_cfg(tmp_path), cl)
    g.state["AAAUSDT"] = {"oco_id": 7, "oco_stop": 100.0, "oco_tp": 300.0, "high": 150, "last_check": 10}
    g.run_once()
    assert cl.cancelled == [7] and cl.sold == [("AAAUSDT", 1.0)] and "AAAUSDT" not in g.state
    assert "Verkaufssignal" in open(tmp_path / "t.csv").read()


def test_auto_sell_can_be_disabled(tmp_path):
    cl = GClient({"AAAUSDT": DOWN}, {"AAA": 1.0}, BUYTRADE(150))
    Guardian(_cfg(tmp_path, auto_sell_on_signal=False), cl).run_once()
    assert cl.sold == [] and cl.placed             # nur absichern, nicht verkaufen


def test_guardian_records_exchange_fill_and_forgets_manual_sale(tmp_path):
    cl = GClient({"AAAUSDT": UP}, {"AAA": 1.0}, BUYTRADE(UP[-1]),
                 oco={"filled": True, "qty": 1.0, "price": 999.0, "kind": "Take-Profit"})
    g = Guardian(_cfg(tmp_path), cl)
    g.state["AAAUSDT"] = {"oco_id": 7, "oco_stop": 1.0, "oco_tp": 2.0, "high": 1, "last_check": 10}
    g.state["GONEUSDT"] = {"oco_id": 8, "oco_stop": 1.0, "oco_tp": 2.0, "high": 1, "last_check": 10}
    g.run_once()
    assert "AAAUSDT" not in g.state and "GONEUSDT" not in g.state
    assert "Take-Profit (Börse)" in open(tmp_path / "t.csv").read()
    assert 8 in cl.cancelled                        # Rest-Auftrag nach manuellem Verkauf entfernt


def test_trailing_stop_is_raised(tmp_path):
    cl = GClient({"AAAUSDT": UP}, {"AAA": 1.0}, BUYTRADE(UP[-1] * 0.9))
    g = Guardian(_cfg(tmp_path), cl)
    g.state["AAAUSDT"] = {"oco_id": 7, "oco_stop": 1.0, "oco_tp": 500.0, "high": UP[-1], "last_check": 10}
    cl.oco = None
    g.run_once()
    assert cl.cancelled == [7] and cl.placed[-1][3] > 1.0


def test_emergency_stop_for_old_losing_position(tmp_path):
    cfg = Config()
    pos = Position("X", 1, entry=200, high=200)          # gekauft bei 200, jetzt 120 -> Stop (197) läge über dem Kurs
    lv = compute_levels(pos, 120, cfg)
    assert lv.emergency and abs(lv.stop - 120 * (1 - cfg.stop_loss_pct / 100)) < 1e-9 and lv.tp > 120


def test_ignored_and_stop_file_respected(tmp_path):
    cl = GClient({"AAAUSDT": UP}, {"AAA": 1.0}, BUYTRADE(UP[-1]))
    Guardian(_cfg(tmp_path, ignore_assets=["AAA"]), cl).run_once()
    assert cl.placed == []
    open(tmp_path / "STOP", "w").close()
    Guardian(_cfg(tmp_path), cl).run_once()
    assert cl.placed == []


def test_guardian_has_no_buy_capability():
    import trading_bot.client as c, trading_bot.guardian as g, trading_bot.manual as m
    src = open(c.__file__).read() + open(g.__file__).read() + open(m.__file__).read()
    assert "market_buy" not in src and '"side": "BUY"' not in src and "side='BUY'" not in src


# ---------- Langfrist-Modus ----------
def test_longterm_mode_selection():
    from dataclasses import replace
    from trading_bot.risk import effective_cfg, fee_gate_active, is_longterm
    df = pd.DataFrame({"close": [100.0] * 60, "high": [101.0] * 60, "low": [99.0] * 60})
    cheap, card = Config(buy_fee_pct=0.1), Config(buy_fee_pct=3.9)
    assert not fee_gate_active(cheap, cheap) and fee_gate_active(card, card)         # 4,0 % >= 80 % von 3 %
    assert not is_longterm(cheap, "SOLUSDT", cheap) and is_longterm(card, "SOLUSDT", card)
    assert is_longterm(replace(cheap, longterm_assets=["SOL"]), "SOLUSDT", cheap)      # Liste erzwingt den Modus
    assert not is_longterm(replace(card, longterm_mode="never"), "SOLUSDT", card)
    assert is_longterm(replace(cheap, longterm_mode="always"), "ETHUSDT", cheap)
    eff, lt = effective_cfg(df, card, "SOLUSDT")
    assert lt and eff.stop_loss_pct == 15.0 and eff.take_profit_pct == 100.0 and eff.risk_per_trade_pct == 3.0


def test_guardian_longterm_uses_wide_stop_and_ignores_short_term_sell_signal(tmp_path):
    price = DOWN[-1]
    cl = GClient({"AAAUSDT": DOWN}, {"AAA": 1.0}, BUYTRADE(price * 1.02))
    g = Guardian(_cfg(tmp_path, buy_fee_pct=3.9), cl)                                 # hohe Gebühr -> Langfrist-Modus
    g.run_once()
    assert cl.sold == [] and cl.placed                                                # Kurzfrist-Verkaufssignal wird ignoriert
    s, qty, tp, stop = cl.placed[0]
    assert abs(stop - price * 0.85) / price < 0.02 or stop < price * 0.9               # weiter Stop (~15 % unter dem Kurs/Einstieg)
    assert tp > price * 1.5 and g.state["AAAUSDT"]["longterm"] is True
    # Gegenprobe: ohne hohe Gebühr verkauft der Wächter bei demselben Signal
    cl2 = GClient({"AAAUSDT": DOWN}, {"AAA": 1.0}, BUYTRADE(150))
    Guardian(_cfg(tmp_path, buy_fee_pct=0.1), cl2).run_once()
    assert cl2.sold == [("AAAUSDT", 1.0)]


def test_guardian_does_not_protect_coins_outside_spot_wallet(tmp_path):
    cl = GClient({"AAAUSDT": UP}, {"LDAAA": 1.0}, BUYTRADE(UP[-1]))             # nur im Earn-Produkt (LD-Token)
    g = Guardian(_cfg(tmp_path), cl)
    g.run_once()
    assert cl.placed == [] and cl.sold == []                                     # keine Spot-Menge -> keine Orders


def test_guardian_uses_corrected_entry_price(tmp_path):
    from trading_bot import holdings
    price = UP[-1]
    cl = GClient({"AAAUSDT": UP}, {"AAA": 1.0}, {})                              # keine Trade-Historie (Convert/Apple Pay)
    cfg = _cfg(tmp_path)
    holdings.set_override(cfg.holdings_file, "AAAUSDT", price * 0.80)           # dein Einstiegspreis liegt 20 % unter dem Kurs
    g = Guardian(cfg, cl)
    g.run_once()
    assert cl.placed and cl.placed[0][2] > price * 1.0                           # Ziel (Take-Profit) richtet sich nach DEINEM Einstieg


def test_failed_protection_is_reported_as_unprotected(tmp_path):
    from trading_bot.client import BinanceError
    price = UP[-1]

    class Failing(GClient):
        def place_oco_sell(self, s, qty, tp, stop):
            raise BinanceError('400 {"code":-2010,"msg":"insufficient balance"}')
    cl = Failing({"AAAUSDT": UP}, {"AAA": 1.0}, BUYTRADE(price))
    g = Guardian(_cfg(tmp_path), cl)
    g.run_once()
    assert g.unprotected == {"AAAUSDT"} and cl.sold == []                          # gemeldet, nie „aus Verzweiflung“ verkauft
    ok = GClient({"AAAUSDT": UP}, {"AAA": 1.0}, BUYTRADE(price))
    g.client = ok
    g.run_once()
    assert g.unprotected == set() and ok.placed                                     # nach erfolgreichem Setzen wieder ungeschützt=leer
    cl2 = Failing({"AAAUSDT": UP}, {"AAA": 1.0}, BUYTRADE(price))
    g2 = Guardian(_cfg(tmp_path, dry_run=True), cl2)
    g2.run_once()
    assert g2.unprotected == set()                                                  # im Testlauf wird nichts versucht
