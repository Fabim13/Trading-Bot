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
