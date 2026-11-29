"""Erzeugt docs/dashboard_demo.html mit ERFUNDENEN Beispieldaten (zur Ansicht des Designs)."""
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from trading_bot.advisor import HoldingAdvice, Overview, Suggestion
from trading_bot.config import Config
from trading_bot.dashboard import build_dashboard
from trading_bot.journal import log_trade


def series(start, drift, amp, n=48, phase=0.0):
    return [start * (1 + drift * i / n + amp * math.sin(i / 4 + phase)) for i in range(n)]


tmp = tempfile.mkdtemp()
cfg = Config(budget_eur=100, journal_file=os.path.join(tmp, "t.csv"), state_file=os.path.join(tmp, "s.json"),
             stop_file=os.path.join(tmp, "STOP"))
for t in [("SOLUSDT", "SELL", 0.4, 151.2, "Take-Profit (Börse)", 1.9), ("ETHUSDT", "SELL", 0.01, 3101.0, "Stop-Loss (Börse)", -0.46),
          ("BTCUSDT", "SELL", 0.0004, 97800.0, "Verkaufssignal: EMA9<EMA21", 0.62)]:
    log_trade(cfg.journal_file, *t[:5], pnl=t[5])
import json
json.dump({"ETHUSDT": {"oco_id": 5, "oco_stop": 3010.0, "oco_tp": 3290.0}}, open(cfg.state_file, "w"))

eth, btc, sol, xrp = series(3120, .02, .006), series(98000, -.01, .004, phase=1), series(150, .03, .012, phase=2), series(2.4, -.03, .01)
sug = [Suggestion("SOLUSDT", sol[-1], 4, sol[-1] * 1.002, sol[-1] * .985, sol[-1] * 1.03, 24.8, 0.164, .37, .74,
                  ["EMA9>EMA21 (Aufwärtstrend)", "MACD-Momentum steigt", "RSI 33 überverkauft"], sol,
                  2.1, 4.2, 0.46, 0.62, "Modell bestätigt", {"auc": 0.583, "base_rate": 0.34},
                  [("Trend", 1, "EMA9>EMA21 (Aufwärtstrend)"), ("Momentum", 1, "MACD-Momentum steigt"), ("RSI", 1, "RSI 33 überverkauft"),
                   ("Volumen", 1, "Volumen 2.1× Durchschnitt bei steigender Kerze"), ("Übergeordneter Trend", 1, "Übergeordneter Trend (höherer Zeitrahmen) aufwärts"),
                   ("Stimmung", 0, "Fear&Greed 28 (Angst)"), ("Funding", -1, "Funding-Rate 0.062% (viele gehebelte Longs)")],
                  sol[-1] * 0.955, sol[-1] * 1.05, 1.05)]
adv = [HoldingAdvice("ETHUSDT", 3085.0, eth[-1], 0.0072, (eth[-1] / 3085 - 1) * 100, "HALTEN",
                     "Stop-Loss bei Binance auf 3010.0000 setzen/nachziehen", 3010.0, 3290.0, eth),
       HoldingAdvice("XRPUSDT", 2.55, xrp[-1], 9.0, (xrp[-1] / 2.55 - 1) * 100, "VERKAUFEN",
                     "Verkaufssignal: EMA9<EMA21 (Abwärtstrend); MACD-Momentum fällt", 2.51, 2.63, xrp)]
ov = [Overview("BTCUSDT", btc[-1], "HOLD", -1, "RSI 72 überkauft", btc, 0.31)]
html = build_dashboard(cfg, sug, adv, ov, source="automatisch von Binance gelesen (DEMO-DATEN)",
                       notes=["DEMO mit erfundenen Daten – nur zur Ansicht des Designs"], eur_rate=1.08, market={"fear_greed": 28, "btc_up": True})
out = os.path.join(os.path.dirname(__file__), "..", "docs", "dashboard_demo.html")
open(out, "w", encoding="utf-8").write(html)
print(os.path.abspath(out))
