"""Backtests auf historischen Binance-Daten.

  python backtest.py BTCUSDT [Kerzen]            eine Strategie-Variante (Einstellungen aus .env)
  python backtest.py BTCUSDT 3000 --compare      Basis vs. Erweiterungen vs. Erweiterungen+ATR-Stops
  python backtest.py BTCUSDT 3000 --model        Prüft, ob das Wahrscheinlichkeitsmodell echte Vorhersagekraft hat
"""
import sys
from dataclasses import replace

from trading_bot.backtest import run_backtest
from trading_bot.client import BinanceClient
from trading_bot.config import Config
from trading_bot.model import train_model
from trading_bot.risk import dynamic_cfg

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    cfg = Config.from_env()
    symbols = [args[0].upper()] if args else cfg.symbols
    n = int(args[1]) if len(args) > 1 else 3000
    client = BinanceClient()
    for sym in symbols:
        df = client.history(sym, cfg.interval, n)
        print(f"\n== {sym} ({cfg.interval}, {len(df)} Kerzen) ==")
        if "--model" in flags:
            d = dynamic_cfg(df, cfg)
            m = train_model(df, d.take_profit_pct, d.stop_loss_pct, cfg.forecast_horizon)
            if not m:
                print("  Zu wenig Daten für das Modell (mind. ~1000 Kerzen)."); continue
            print(f"  Walk-Forward-Test (neueste 30 % der Daten, vom Modell nie gesehen):")
            for k, v in m.metrics.items():
                print(f"    {k:20} {v}")
            print(f"  -> Modell nützlich: {'JA' if m.useful else 'NEIN (AUC<0.54 oder kein Vorteil in den Top-25%-Signalen) – wird ignoriert'}")
        elif "--compare" in flags:
            variants = {"Basis (nur Indikatoren)": replace(cfg, use_extras=False, use_atr_stops=False),
                        "+ Erweiterungen": replace(cfg, use_extras=True, use_atr_stops=False),
                        "+ Erweiterungen + ATR-Stops": replace(cfg, use_extras=True, use_atr_stops=True)}
            print(f"  {'Variante':32}{'Trades':>7}{'Trefferq.':>10}{'Rendite':>9}{'Buy&Hold':>10}{'MaxDD':>8}")
            for name, v in variants.items():
                r = run_backtest(df, v)
                print(f"  {name:32}{r['trades']:>7}{r['win_rate_pct']:>9}%{r['return_pct']:>8}%{r['buy_hold_pct']:>9}%{r['max_drawdown_pct']:>7}%")
            print("  Hinweis: Fear&Greed, Funding, Orderbuch und BTC-Trend fehlen historisch und sind hier nicht enthalten.")
        else:
            for k, v in run_backtest(df, cfg).items():
                print(f"  {k:18} {v}")
