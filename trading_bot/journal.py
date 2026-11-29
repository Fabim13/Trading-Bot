"""CSV-Trade-Journal für Auswertung (Freqtrade-Prinzip: jede Order nachvollziehbar)."""
import csv
import os
import time

FIELDS = ["time", "symbol", "side", "qty", "price", "reason", "pnl_usdt"]


def log_trade(path: str, symbol: str, side: str, qty: float, price: float, reason: str = "", pnl: float = 0.0):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(FIELDS)
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), symbol, side, qty, round(price, 8), reason, round(pnl, 4)])
