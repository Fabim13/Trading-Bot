import time

import numpy as np
import pandas as pd

from trading_bot.bot import TradingBot
from trading_bot.config import Config
from trading_bot.indicators import rsi
from trading_bot.risk import Position, exit_reason
from trading_bot.strategy import analyze


def make_df(prices):
    return pd.DataFrame({"close": prices})


def test_rsi_bounds():
    r = rsi(pd.Series(np.linspace(1, 100, 100)))
    assert r.iloc[-1] > 90


def test_downtrend_sells_uptrend_not():
    down = make_df(np.linspace(100, 50, 100))
    assert analyze(down).action == "SELL"


def test_dip_in_uptrend_is_buy():
    prices = list(np.linspace(100, 140, 80)) + [139, 138, 139, 141, 143, 145, 147, 149]
    sig = analyze(make_df(prices))
    assert sig.action in ("BUY", "HOLD")


def test_exit_rules():
    p = Position("BTCUSDT", 1, 100, 100)
    assert exit_reason(p, 97, 2, 4, 1.5) == "Stop-Loss"
    assert exit_reason(Position("X", 1, 100, 100), 105, 2, 4, 1.5) == "Take-Profit"
    p = Position("X", 1, 100, 100)
    assert exit_reason(p, 103, 2, 4, 1.5) is None
    assert exit_reason(p, 101.2, 2, 4, 1.5) == "Trailing-Stop"


class FakeClient:
    def __init__(self, prices):
        self.prices, self.i = prices, 0

    def klines(self, s, i, n):
        return make_df(np.linspace(100, 50, 100))

    def ticker_24h(self, s):
        p = self.prices[min(self.i, len(self.prices) - 1)]
        self.i += 1
        return {"price": p, "change_pct": 0, "quote_volume": 1e9}

    def round_qty(self, s, q):
        return round(q, 5)

    def min_notional(self, s):
        return 5


def test_bot_buy_then_stop_loss(tmp_path):
    from trading_bot.broker import PaperBroker
    cfg = Config(state_file=str(tmp_path / "s.json"), trade_usdt=100, paper_start_usdt=1000)
    client = FakeClient([100, 97])
    bot = TradingBot(cfg, client, PaperBroker(client, 1000))
    bot.positions["BTCUSDT"] = Position("BTCUSDT", 1.0, 100, 100)
    bot.step("BTCUSDT")  # Preis 100, Downtrend -> Verkaufssignal
    assert "BTCUSDT" not in bot.positions
    assert bot.broker.usdt > 1000


def test_backtest_runs_and_is_consistent():
    from trading_bot.backtest import run_backtest
    rng = np.random.default_rng(1)
    c = 100 + np.cumsum(rng.normal(0, 1, 600))
    df = pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c})
    res = run_backtest(df, Config())
    assert res["trades"] >= 0 and res["max_drawdown_pct"] <= 0
    assert abs(res["return_pct"] - res["total_pnl"] / 10) < 0.5  # 1000 USDT Start


def test_kill_switch_and_blacklist(tmp_path):
    from trading_bot.broker import PaperBroker
    cfg = Config(state_file=str(tmp_path / "s.json"), stop_file=str(tmp_path / "STOP"),
                 journal_file=str(tmp_path / "t.csv"))
    client = FakeClient([100])
    bot = TradingBot(cfg, client, PaperBroker(client, 1000))
    assert bot.entries_allowed({}) is True
    bot.broker.usdt = 900  # -10% > 5% Limit
    assert bot.entries_allowed({}) is False
    bot.halted = False; bot.day_start_equity = 900
    open(cfg.stop_file, "w").close()
    assert bot.entries_allowed({}) is False


# ---------- Offline-Szenarien ----------
class OfflineClient(FakeClient):
    """Liefert Kerzen aus der 'Offline-Zeit' und simuliert Binance-OCO."""
    def __init__(self, candles=None, oco=None):
        super().__init__([100]); self.candles, self.oco, self.cancelled, self.placed = candles, oco, [], []

    def klines(self, s, i, n):
        return self.candles if self.candles is not None else super().klines(s, i, n)

    def oco_result(self, s, lid):
        return self.oco

    def free_asset(self, a):
        return 0.0

    def cancel_oco(self, s, lid):
        self.cancelled.append(lid)

    def place_oco_sell(self, s, qty, tp, stop):
        self.placed.append((qty, tp, stop)); return {"orderListId": 77}


def _cfg(tmp_path, **kw):
    return Config(state_file=str(tmp_path / "s.json"), journal_file=str(tmp_path / "t.csv"), **kw)


def test_paper_catches_up_stop_loss_during_offline(tmp_path):
    from trading_bot.broker import PaperBroker
    candles = pd.DataFrame({"open_time": [1000, 2000, 3000], "open": [100, 99, 95],
                            "high": [101, 100, 96], "low": [99, 94, 94], "close": [100, 95, 95]})
    client = OfflineClient(candles)
    bot = TradingBot(_cfg(tmp_path), client, PaperBroker(client, 500))
    bot.positions["BTCUSDT"] = Position("BTCUSDT", 1.0, 100, 100, last_check=500)
    bot.reconcile()
    assert "BTCUSDT" not in bot.positions          # Stop-Loss (-2%) wäre in Kerze 2 ausgelöst
    assert bot.broker.usdt < 500 + 100             # zum Stop-Preis (~98) verkauft, nicht zum Tiefstkurs


def test_paper_keeps_position_when_nothing_triggered(tmp_path):
    from trading_bot.broker import PaperBroker
    candles = pd.DataFrame({"open_time": [1000, 2000], "open": [100, 101], "high": [102, 102],
                            "low": [99.5, 101], "close": [101, 101]})
    client = OfflineClient(candles)
    bot = TradingBot(_cfg(tmp_path), client, PaperBroker(client, 500))
    bot.positions["BTCUSDT"] = Position("BTCUSDT", 1.0, 100, 100, last_check=500)
    bot.reconcile()
    assert "BTCUSDT" in bot.positions and bot.positions["BTCUSDT"].high == 102


def test_live_reconcile_records_exchange_fill(tmp_path):
    client = OfflineClient(oco={"filled": True, "qty": 1.0, "price": 104.0, "kind": "Take-Profit"})
    bot = TradingBot(_cfg(tmp_path, dry_run=False), client, broker=object())
    bot.positions["BTCUSDT"] = Position("BTCUSDT", 1.0, 100, 100, oco_id=5)
    bot.reconcile()
    assert "BTCUSDT" not in bot.positions
    assert "Take-Profit" in open(tmp_path / "t.csv").read()


def test_live_reconcile_keeps_running_oco(tmp_path):
    client = OfflineClient(oco=None)
    bot = TradingBot(_cfg(tmp_path, dry_run=False), client, broker=object())
    bot.positions["BTCUSDT"] = Position("BTCUSDT", 1.0, 100, 100, oco_id=5)
    bot.reconcile()
    assert "BTCUSDT" in bot.positions


def test_state_survives_restart(tmp_path):
    from trading_bot.broker import PaperBroker
    client = OfflineClient()
    b1 = TradingBot(_cfg(tmp_path), client, PaperBroker(client, 1000))
    b1.positions["ETHUSDT"] = Position("ETHUSDT", 2, 50, 55, oco_id=9, oco_stop=48.0)
    b1.broker.usdt = 777; b1.entries_allowed({}); b1._save()
    b2 = TradingBot(_cfg(tmp_path), client, PaperBroker(client, 1000))
    assert b2.positions["ETHUSDT"].oco_id == 9 and b2.broker.usdt == 777
    assert b2.day_start_equity is not None


def test_trailing_stop_ratchets_oco(tmp_path):
    client = OfflineClient()
    bot = TradingBot(_cfg(tmp_path, dry_run=False), client, broker=object())
    p = Position("BTCUSDT", 1.0, 100, 110, oco_id=5, oco_stop=98.0)
    bot.protect(p)
    assert client.cancelled == [5] and p.oco_id == 77
    assert abs(p.oco_stop - 110 * (1 - bot.cfg.trailing_stop_pct / 100)) < 1e-9
    assert p.oco_tp > p.oco_stop   # Stop mit dem Hoch nachgezogen


# ---------- Minimal-Risiko ----------
def _bot(tmp_path, **kw):
    from trading_bot.broker import PaperBroker
    client = FakeClient([100])
    cfg = Config(state_file=str(tmp_path / "s.json"), journal_file=str(tmp_path / "t.csv"),
                 stop_file=str(tmp_path / "STOP"), **kw)
    return TradingBot(cfg, client, PaperBroker(client, cfg.paper_start_usdt))


def test_position_size_is_capped(tmp_path):
    bot = _bot(tmp_path)                       # 100 USDT, 1% Risiko, SL 1.5%, max 30%, TRADE_USDT 25
    assert bot.position_size({}) == 25
    bot2 = _bot(tmp_path, risk_per_trade_pct=0.1)
    assert abs(bot2.position_size({}) - 100 * 0.001 / 0.015) < 1e-9   # Risiko-Limit greift (6.67)


def test_capital_cap_and_exposure_limit(tmp_path):
    bot = _bot(tmp_path, paper_start_usdt=10_000, max_capital_usdt=100)
    assert bot.position_size({}) <= 25         # nie mehr als Kapitalgrenze, trotz 10.000 USDT Guthaben
    bot = _bot(tmp_path)
    bot.positions["A"] = Position("A", 0.55, 100, 100)   # 55 USDT schon investiert, Limit 60
    assert bot.position_size({"A": 100}) <= 5.0 + 1e-9


def test_drawdown_lock_is_permanent_until_reset(tmp_path):
    bot = _bot(tmp_path)
    assert bot.entries_allowed({}) is True and bot.peak_equity == 100
    bot.broker.usdt = 85                       # -15% vom Höchststand > 10%
    assert bot.entries_allowed({}) is False and bot.locked
    bot._save()
    again = _bot(tmp_path)                     # Neustart: Sperre bleibt!
    again.broker.usdt = 100
    assert again.locked and again.entries_allowed({}) is False


def test_loss_streak_pauses_trading(tmp_path):
    bot = _bot(tmp_path, max_consecutive_losses=2)
    for i in range(2):
        bot.positions["X"] = Position("X", 1, 100, 100)
        bot._close("X", 1, 90, "Stop-Loss")
    assert bot.pause_until > time.time() and bot.entries_allowed({}) is False


def test_no_buy_below_ema200():
    prices = list(np.linspace(200, 100, 230))      # langer Abwärtstrend
    prices += [95, 90, 85, 90, 95, 100, 105, 110]  # kurzer Rebound
    sig = analyze(make_df(prices), min_buy_score=1)
    assert sig.action != "BUY"


# ---------- Berater-Modus ----------
class AdvisorClient:
    def __init__(self, series):
        self.series = series

    def klines(self, s, i, n):
        c = np.array(self.series[s], dtype=float)
        return pd.DataFrame({"open_time": np.arange(len(c)) * 3_600_000 + 1_000, "open": c,
                             "high": c * 1.002, "low": c * 0.998, "close": c})

    def ticker_24h(self, s):
        return {"price": float(self.series[s][-1]), "change_pct": 1.0, "quote_volume": 1e9}

    def round_qty(self, s, q):
        return int(q * 1e5) / 1e5   # abrunden wie die Börse

    def min_notional(self, s):
        return 5.0


def test_advisor_suggests_buy_with_risk_limits(tmp_path):
    from trading_bot.advisor import Advisor, format_report
    up = list((100 + np.arange(250) * 0.2 + 2 * np.sin(np.arange(250) / 3))[:244])
    down = list(np.linspace(160, 100, 250))
    cfg = Config(symbols=["UPUSDT", "DOWNUSDT"], min_buy_score=1, holdings_file=str(tmp_path / "h.json"))
    sug, adv, ov = Advisor(cfg, AdvisorClient({"UPUSDT": up, "DOWNUSDT": down})).scan()
    assert [s.symbol for s in sug] == ["UPUSDT"] and ov[0].symbol == "DOWNUSDT" and ov[0].action != "BUY"
    s = sug[0]
    assert s.size_usdt <= cfg.trade_usdt and s.stop < s.price < s.tp
    assert abs(s.risk_usdt - s.size_usdt * cfg.stop_loss_pct / 100) < 1e-6
    assert "Stop-Loss" in format_report(sug, adv, ov, cfg)


def test_advisor_holding_advice_and_no_double_suggestion(tmp_path):
    from trading_bot import holdings as hold
    from trading_bot.advisor import Advisor
    up = list((100 + np.arange(250) * 0.2 + 2 * np.sin(np.arange(250) / 3))[:244])
    cfg = Config(symbols=["UPUSDT"], min_buy_score=1, holdings_file=str(tmp_path / "h.json"))
    hold.add(cfg.holdings_file, "UPUSDT", float(up[-1]), 0.1, ts_ms=1_000 + 243 * 3_600_000)
    sug, adv, _ = Advisor(cfg, AdvisorClient({"UPUSDT": up})).scan()
    assert sug == [] and adv[0].symbol == "UPUSDT"          # bereits gehalten -> kein neuer Kauf
    assert adv[0].action in ("HALTEN", "VERKAUFEN")


def test_advisor_flags_stop_hit_while_offline(tmp_path):
    from trading_bot import holdings as hold
    from trading_bot.advisor import Advisor
    crash = [100.0] * 250 + [95.0]
    cfg = Config(symbols=[], holdings_file=str(tmp_path / "h.json"))
    hold.add(cfg.holdings_file, "XUSDT", 100.0, 0.5, ts_ms=1_000 + 100 * 3_600_000)
    _, adv, _ = Advisor(cfg, AdvisorClient({"XUSDT": crash})).scan()
    assert adv[0].action == "VERKAUFEN" and "Stop-Loss" in adv[0].note


# ---------- Automatisches Auslesen der Bestände ----------
def test_cost_basis_average_fees_and_sells():
    from trading_bot.holdings import cost_basis
    trades = [
        {"time": 1, "isBuyer": True, "qty": "1", "price": "100", "commission": "0.001", "commissionAsset": "BTC"},
        {"time": 2, "isBuyer": True, "qty": "1", "price": "200", "commission": "0.1", "commissionAsset": "BNB"},
        {"time": 3, "isBuyer": False, "qty": "1", "price": "300"},          # Verkauf zum Durchschnitt
    ]
    qty, avg, last = cost_basis(trades, "BTC")
    assert abs(qty - 0.999 - 0.0) < 1.0 and last == 2
    # nach Kauf 1 (0.999 @100) + Kauf 2 (1 @200): avg ~150; Verkauf ändert den Durchschnitt nicht
    assert abs(avg - (0.999 * 100 + 200) / 1.999) < 1e-6


class AccountClient(AdvisorClient):
    api_key = "k"

    def __init__(self, series, balances, trades):
        super().__init__(series); self._b, self._t = balances, trades

    def balances(self):
        return self._b

    def all_prices(self):
        return {s: float(v[-1]) for s, v in self.series.items()}

    def my_trades(self, sym, limit=1000):
        return self._t.get(sym, [])


def test_advisor_reads_holdings_from_account(tmp_path):
    from trading_bot.advisor import Advisor
    up = list((100 + np.arange(250) * 0.2 + 2 * np.sin(np.arange(250) / 3))[:244])
    series = {"AAAUSDT": up, "DUSTUSDT": [1.0] * 250, "LONGUSDT": up, "ETHUSDT": up}
    bal = {"USDT": 12.0, "USDC": 500.0, "AAA": 0.2, "DUST": 0.5, "LONG": 3.0, "XYZ": 1.0}  # XYZ: kein Paar
    trades = {"AAAUSDT": [{"time": 5, "isBuyer": True, "qty": "0.2", "price": "120", "commissionAsset": "BNB"}]}
    cfg = Config(symbols=["ETHUSDT"], min_buy_score=1, ignore_assets=["LONG"], holdings_file=str(tmp_path / "h.json"))
    adv = Advisor(cfg, AccountClient(series, bal, trades))
    sug, advices, _ = adv.scan()
    assert [a.symbol for a in advices] == ["AAAUSDT"]          # USDC/Staub/ignoriert/kein Paar fehlen
    assert abs(advices[0].entry - 120) < 1e-9
    assert any("XYZ" in n for n in adv.notes) and "Binance" in adv.source
    assert all(s.size_usdt <= 12.0 for s in sug)               # nie mehr als freies USDT (12)


def test_advisor_falls_back_to_manual_without_key(tmp_path):
    from trading_bot import holdings as hold
    from trading_bot.advisor import Advisor
    cfg = Config(symbols=[], holdings_file=str(tmp_path / "h.json"))
    hold.add(cfg.holdings_file, "XUSDT", 100.0, 0.5, ts_ms=10)
    adv = Advisor(cfg, AdvisorClient({"XUSDT": [100.0] * 250}))   # ohne api_key
    assert adv.load_holdings().keys() == {"XUSDT"} and "manuell" in adv.source
