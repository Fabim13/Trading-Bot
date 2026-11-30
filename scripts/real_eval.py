"""Auswertung der Strategie an ECHTEN Binance-Daten über mehrere Coins.
Nutzung: BINANCE_DATA_URL=https://data-api.binance.vision python scripts/real_eval.py [Kerzen] [Gebühr_%]
Zeigt je Coin und gesamt: Basis vs. Erweiterungen, Kern-Signal-Trefferquote, Modell-Güte – inkl. Gebühr pro Seite."""
import statistics
import sys
import warnings
from dataclasses import replace

warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
from trading_bot.backtest import run_backtest
from trading_bot.client import BinanceClient
from trading_bot.config import Config
from trading_bot.model import signal_history, train_model
from trading_bot.risk import dynamic_cfg
from trading_bot.universe import build_universe
from trading_bot.validation import dsr, sharpe

n = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
fee = float(sys.argv[2]) if len(sys.argv) > 2 else 0.1
cfg = replace(Config(), fee_pct=fee, use_extras=False, use_atr_stops=False, trade_usdt=25.0)
c = BinanceClient()
syms = build_universe(c.all_tickers_24h(), 12, 5e7)[:10]
print(f"Coins: {syms}\nKerzen je Coin: {n} (1h) | Gebühr je Seite: {fee} %\n")
variants = {"Basis": cfg, "+Extras": replace(cfg, use_extras=True), "+Extras+ATR": replace(cfg, use_extras=True, use_atr_stops=True)}
tot = {k: {"trades": 0, "pnl": 0.0, "wins": 0, "rets": [], "ret_sum": 0.0, "bh": 0.0} for k in variants}
sig_all, auc_all = [], []
for s in syms:
    df = c.history(s, "1h", n)
    line = f"{s:10}"
    for k, v in variants.items():
        r = run_backtest(df, v)
        t = tot[k]
        t["trades"] += r["trades"]; t["wins"] += round(r["win_rate_pct"] / 100 * r["trades"]); t["rets"] += r["trade_returns"]
        t["ret_sum"] += r["return_pct"]; t["bh"] += r["buy_hold_pct"]
        line += f" | {k}: {r['trades']:>3}T {r['return_pct']:>+6.2f}%"
    line += f" | B&H {r['buy_hold_pct']:+6.1f}%"
    d = dynamic_cfg(df, replace(cfg, use_atr_stops=True))
    e = signal_history(df, d.take_profit_pct, d.stop_loss_pct, 24, cfg.min_buy_score, 2 * fee)
    if e and e["hit_rate"] is not None:
        sig_all.append((e["n_eff"], e["hit_rate"], e["base_rate"], e["ev_pct"]))
    m = train_model(df, d.take_profit_pct, d.stop_loss_pct, 24)
    if m:
        auc_all.append((m.metrics["auc"], m.useful))
    print(line)
print("\n== Summe über alle Coins ==")
srs = [sharpe(t["rets"]) for t in tot.values()]
var = statistics.pvariance(srs) if len(srs) > 1 else 0.0
for k, t in tot.items():
    hit = t["wins"] / t["trades"] * 100 if t["trades"] else 0
    p = dsr(t["rets"], len(tot), var)
    avg = (sum(t["rets"]) / len(t["rets"]) * 100) if t["rets"] else 0
    print(f"{k:12} Trades {t['trades']:>4} | Trefferquote {hit:5.1f}% | Ø je Trade {avg:+.2f}% | Σ Rendite {t['ret_sum']:+.2f}% (Buy&Hold Σ {t['bh']:+.1f}%) | DSR {p:.2f}")
if sig_all:
    w = sum(x[0] for x in sig_all)
    print(f"\nKern-Signal (unabhängige Signale {w}): Trefferquote {sum(x[0]*x[1] for x in sig_all)/w*100:.1f}% vs. Basisrate {sum(x[0]*x[2] for x in sig_all)/w*100:.1f}% | Erwartungswert/Trade {sum(x[0]*x[3] for x in sig_all)/w:+.2f}%")
if auc_all:
    print(f"Modell: Ø AUC {sum(a for a,_ in auc_all)/len(auc_all):.3f} | nützlich bei {sum(1 for _,u in auc_all if u)}/{len(auc_all)} Coins")
