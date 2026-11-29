"""Backtester auf historischen Kerzen mit derselben Strategie/Risikoregeln wie der Live-Bot.

Look-ahead-sicher: Das Signal entsteht aus Kerze i (nur Daten bis i), die Order wird zur
Eröffnung von Kerze i+1 ausgeführt. SL/TP/Trailing werden pessimistisch über Low/High geprüft.
"""
import pandas as pd

from .config import Config
from .risk import Position, exit_reason
from .strategy import analyze


def run_backtest(df: pd.DataFrame, cfg: Config, start_usdt: float = 1000.0, warmup: int = 60) -> dict:
    fee = cfg.fee_pct / 100
    cash, pos, pending = start_usdt, None, None
    trades, equity = [], []

    def close(price, reason):
        nonlocal cash, pos
        cash += pos.qty * price * (1 - fee)
        pnl = (price - pos.entry) * pos.qty - pos.qty * price * fee - pos.qty * pos.entry * fee
        trades.append({"entry": pos.entry, "exit": price, "pnl": pnl, "reason": reason})
        pos = None

    for i in range(warmup, len(df)):
        row = df.iloc[i]
        # 1) Ausstehende Order zur Eröffnung dieser Kerze ausführen
        if pending == "BUY" and pos is None and cash >= cfg.trade_usdt:
            qty = cfg.trade_usdt * (1 - fee) / row.open
            cash -= cfg.trade_usdt
            pos = Position("BT", qty, row.open, row.open)
        elif pending == "SELL" and pos:
            close(row.open, "Verkaufssignal")
        pending = None

        # 2) Risikoregeln intrabar (pessimistisch: erst Low, dann High)
        if pos:
            reason = exit_reason(pos, row.low, cfg.stop_loss_pct, cfg.take_profit_pct, cfg.trailing_stop_pct)
            price = row.low
            if not reason:
                reason = exit_reason(pos, row.high, cfg.stop_loss_pct, cfg.take_profit_pct, cfg.trailing_stop_pct)
                price = row.high
            if reason:
                if reason == "Stop-Loss":
                    price = min(row.open, pos.entry * (1 - cfg.stop_loss_pct / 100))
                elif reason == "Take-Profit":
                    price = max(row.open, pos.entry * (1 + cfg.take_profit_pct / 100)) if row.open < row.high else row.open
                    price = min(price, row.high)
                else:
                    price = max(min(pos.high * (1 - cfg.trailing_stop_pct / 100), row.open), row.low)
                close(price, reason)

        equity.append(cash + (pos.qty * row.close if pos else 0))

        # 3) Signal aus der geschlossenen Kerze -> Order für nächste Eröffnung
        if i < len(df) - 1:
            action = analyze(df.iloc[: i + 1]).action
            if action == "BUY" and pos is None:
                pending = "BUY"
            elif action == "SELL" and pos:
                pending = "SELL"

    if pos:
        close(df.iloc[-1].close, "Backtest-Ende")
        equity[-1] = cash

    eq = pd.Series(equity)
    wins = [t for t in trades if t["pnl"] > 0]
    return {
        "trades": len(trades),
        "win_rate_pct": round(100 * len(wins) / len(trades), 1) if trades else 0.0,
        "total_pnl": round(sum(t["pnl"] for t in trades), 2),
        "return_pct": round(100 * (cash / start_usdt - 1), 2),
        "buy_hold_pct": round(100 * (df.iloc[-1].close / df.iloc[warmup].close - 1), 2),
        "max_drawdown_pct": round(float(((eq / eq.cummax()) - 1).min() * 100), 2) if len(eq) else 0.0,
        "by_reason": pd.Series([t["reason"] for t in trades]).value_counts().to_dict() if trades else {},
    }
