"""Nutzung: python backtest.py BTCUSDT [Kerzenanzahl]"""
import sys

from trading_bot.backtest import run_backtest
from trading_bot.client import BinanceClient
from trading_bot.config import Config

if __name__ == "__main__":
    cfg = Config.from_env()
    symbols = [sys.argv[1].upper()] if len(sys.argv) > 1 else cfg.symbols
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
    client = BinanceClient()
    for sym in symbols:
        res = run_backtest(client.history(sym, cfg.interval, n), cfg)
        print(f"\n== {sym} ({cfg.interval}, {n} Kerzen) ==")
        for k, v in res.items():
            print(f"  {k:18} {v}")
