"""Backtests und Validierung auf historischen Binance-Daten.

  python backtest.py BTCUSDT [Kerzen]             eine Variante (Einstellungen aus .env)
  python backtest.py BTCUSDT 3000 --compare       Basis vs. Erweiterungen vs. +ATR-Stops (mit Deflated Sharpe)
  python backtest.py BTCUSDT 3000 --ablation      Faktor-Test: wie ändert sich das Ergebnis, wenn ein Faktor fehlt?
  python backtest.py BTCUSDT 3000 --model         Prüft, ob das Wahrscheinlichkeitsmodell echte Vorhersagekraft hat
  python backtest.py BTCUSDT 3000 --signals       Wie gut hat das Kern-Signal bei diesem Coin historisch funktioniert?
Mehrere Coins: python backtest.py ALL 3000 --ablation  (nutzt die Top-Coins aus .env/automatisch)
"""
import statistics
import sys
from dataclasses import replace

from trading_bot.backtest import run_backtest
from trading_bot.client import BinanceClient
from trading_bot.config import Config
from trading_bot.model import signal_history, train_model
from trading_bot.risk import dynamic_cfg
from trading_bot.strategy import FACTOR_NAMES
from trading_bot.universe import build_universe
from trading_bot.validation import dsr, sharpe


def verdict(n_trades: int, p: float) -> str:
    if n_trades < 30:
        return "zu wenige Trades für ein Urteil"
    return "Vorteil wahrscheinlich echt" if p >= 0.95 else "Vorteil NICHT belegt"


def table(df, variants: dict):
    res = {name: run_backtest(df, v) for name, v in variants.items()}
    srs = [sharpe(r["trade_returns"]) for r in res.values()]
    var = statistics.pvariance(srs) if len(srs) > 1 else 0.0
    print(f"  {'Variante':34}{'Trades':>7}{'Treffer':>9}{'Rendite':>9}{'Buy&Hold':>10}{'MaxDD':>8}{'DSR':>7}  Urteil")
    for name, r in res.items():
        p = dsr(r["trade_returns"], len(variants), var)
        print(f"  {name:34}{r['trades']:>7}{r['win_rate_pct']:>8}%{r['return_pct']:>8}%{r['buy_hold_pct']:>9}%{r['max_drawdown_pct']:>7}%{p:>7.2f}  {verdict(r['trades'], p)}")
    print("  DSR = Wahrscheinlichkeit, dass der Vorteil trotz der vielen getesteten Varianten echt ist (≥ 0,95 = belastbar).")
    return res


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    cfg = Config.from_env()
    client = BinanceClient()
    n = int(args[1]) if len(args) > 1 else 3000
    if args and args[0].upper() == "ALL":
        symbols = build_universe(client.all_tickers_24h(), cfg.top_coins, cfg.min_24h_quote_volume, cfg.blacklist)[:10]
    else:
        symbols = [args[0].upper()] if args else (cfg.symbols or ["BTCUSDT", "ETHUSDT"])
    for sym in symbols:
        df = client.history(sym, cfg.interval, n)
        print(f"\n== {sym} ({cfg.interval}, {len(df)} Kerzen) ==")
        d = dynamic_cfg(df, cfg)
        if "--model" in flags:
            m = train_model(df, d.take_profit_pct, d.stop_loss_pct, cfg.forecast_horizon)
            if not m:
                print("  Zu wenig Daten für das Modell (mind. ~1000 Kerzen)."); continue
            print("  Walk-Forward-Test (neueste 30 % der Daten, vom Modell nie gesehen):")
            for k, v in m.metrics.items():
                print(f"    {k:20} {v}")
            print(f"  -> Modell nützlich: {'JA' if m.useful else 'NEIN (AUC<0.54 oder kein Vorteil in den Top-25%-Signalen) – wird ignoriert'}")
        elif "--signals" in flags:
            e = signal_history(df, d.take_profit_pct, d.stop_loss_pct, cfg.forecast_horizon, cfg.min_buy_score, cfg.fee_pct * 2)
            if not e or e["hit_rate"] is None:
                print("  Keine Kern-Signale in diesem Zeitraum."); continue
            print(f"  Signale: {e['n']} (unabhängig: {e['n_eff']}) · Trefferquote {e['hit_rate'] * 100:.0f} % · Basisrate {e['base_rate'] * 100:.0f} % · Erwartungswert {e['ev_pct']:+.2f} %/Trade")
            print("  -> Vorteil nur, wenn Trefferquote deutlich über der Basisrate liegt UND genug unabhängige Signale (≥ 30) vorhanden sind.")
        elif "--ablation" in flags:
            base = replace(cfg, use_extras=True, use_atr_stops=True, disabled_factors=[])
            variants = {"ALLE Faktoren": base}
            for f in FACTOR_NAMES:
                if f in ("Übergeordneter Trend", "Bitcoin-Trend", "Stimmung", "Funding", "Orderbuch", "Marktbreite"):
                    continue                                  # historisch nicht verfügbar -> hier nicht testbar
                variants[f"ohne {f}"] = replace(base, disabled_factors=[f])
            table(df, variants)
            print("  Lesart: Wird das Ergebnis OHNE einen Faktor besser, bringt er nichts (oder schadet) → in .env unter DISABLED_FACTORS eintragen.")
        elif "--compare" in flags:
            table(df, {"Basis (nur Indikatoren)": replace(cfg, use_extras=False, use_atr_stops=False),
                       "+ Erweiterungen": replace(cfg, use_extras=True, use_atr_stops=False),
                       "+ Erweiterungen + ATR-Stops": replace(cfg, use_extras=True, use_atr_stops=True)})
            print("  Hinweis: Fear&Greed, Funding, Orderbuch, BTC-Trend, Marktbreite fehlen historisch und sind hier nicht enthalten.")
        else:
            for k, v in run_backtest(df, cfg).items():
                if k != "trade_returns":
                    print(f"  {k:18} {v}")
