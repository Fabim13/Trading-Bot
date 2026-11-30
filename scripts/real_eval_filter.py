"""Prüft den Langfrist-Qualitätsfilter (trading_bot.longterm.assess) walk-forward an ECHTEN Binance-Tageskerzen.
Frage: Haben Coins, die der Filter als „Geeignet zum Halten“ einstuft, später bessere (oder weniger schlechte) Ergebnisse
als alle anderen Coins am selben Stichtag? Nutzung: BINANCE_DATA_URL=https://data-api.binance.vision python -u scripts/real_eval_filter.py
Nur Daten bis zum Stichtag; Volumen-Rang aus dem 30-Tage-Handelsvolumen (Kurs×Menge) des Universums zum Stichtag.
ACHTUNG Überlebens-Verzerrung: Universum = HEUTE liquide Coins. Aussagekräftig ist nur der Vergleich innerhalb desselben Universums."""
import os
import pickle
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
from trading_bot.client import BinanceClient
from trading_bot.longterm import assess
from trading_bot.universe import build_universe

UNIV = int(os.environ.get("UNIV", "100"))
CACHE = f"/tmp/lt_cache_{UNIV}.pkl"
if os.path.exists(CACHE):
    data = pickle.load(open(CACHE, "rb"))
else:
    c = BinanceClient()
    data = {}
    for s in build_universe(c.all_tickers_24h(), UNIV, 2e6):
        try:
            df = c.history(s, "1d", 2000)
        except Exception:
            continue
        if len(df) >= 400:
            data[s] = df.reset_index(drop=True)
    pickle.dump(data, open(CACHE, "wb"))
print(f"Universum: {len(data)} Coins")
btc = data["BTCUSDT"]
idx = {s: pd.Series(range(len(df)), index=df.open_time) for s, df in data.items()}
qv = {s: (df.close * df.volume).rolling(30, min_periods=10).mean().values for s, df in data.items()}

def stop_ret(close, i, h, stop):
    peak = close[i]
    for j in range(i + 1, i + h + 1):
        peak = max(peak, close[j])
        if close[j] <= peak * (1 - stop):
            return close[j] / close[i] - 1
    return close[i + h] / close[i] - 1

rows = []
for k in range(730, len(btc) - 180, 14):
    t = btc.open_time.iloc[k]
    cand = []
    for s, df in data.items():
        i = idx[s].get(t)
        if i is None or i < 120 or i + 180 >= len(df) or np.isnan(qv[s][i]):
            continue
        cand.append((s, i, qv[s][i]))
    if len(cand) < 15:
        continue
    cand.sort(key=lambda x: -x[2])
    for rank, (s, i, _) in enumerate(cand, 1):
        df = data[s]
        lv = assess(df.iloc[: i + 1].tail(1500), rank, 60, 730)
        close = df.close.values
        rows.append(dict(date=t, s=s, rank=rank, grp=("Geeignet (≥70)" if lv.eligible and lv.quality >= 70 else "Mit Vorsicht" if lv.eligible else "Nicht geeignet"),
                         r90=close[i + 90] / close[i] - 1, r180=close[i + 180] / close[i] - 1, s180=stop_ret(close, i, 180, 0.5),
                         dd=min(close[i : i + 181]) / close[i] - 1))
d = pd.DataFrame(rows)
print(f"Beobachtungen: {len(d)} | Stichtage: {d.date.nunique()} | Zeitraum {pd.to_datetime(d.date.min(), unit='ms').date()} … {pd.to_datetime(d.date.max(), unit='ms').date()}\n")

def line(name, g):
    return f"{name:<22}{len(g):>6}  Ø90T {g.r90.mean()*100:6.1f}%  Median90T {g.r90.median()*100:6.1f}%  Ø180T {g.r180.mean()*100:6.1f}%  Median180T {g.r180.median()*100:6.1f}%  im Plus {100*(g.r180>0).mean():3.0f}%  Ø180T+50%-Stop {g.s180.mean()*100:6.1f}%  schlechtester {g.r180.min()*100:5.0f}%  Ø Tief {g.dd.mean()*100:5.0f}%"

print("== 1) Filter-Gruppen → spätere Rendite (ohne Gebühren) ==")
for g in ("Geeignet (≥70)", "Mit Vorsicht", "Nicht geeignet"):
    print(line(g, d[d.grp == g]))
print(line("ALLE", d))

print("\n== 2) Stichtag-gepaart: Geeignet minus alle Coins am selben Stichtag (180 T) ==")
diffs = []
for t, g in d.groupby("date"):
    sel = g[g.grp == "Geeignet (≥70)"]
    if len(sel):
        diffs.append((sel.r180.mean() - g.r180.mean(), sel.r180.median() - g.r180.median(), sel.dd.mean() - g.dd.mean()))
x = np.array(diffs)
print(f"Stichtage mit Auswahl: {len(x)} | Ø Überrendite Ø180T {x[:,0].mean()*100:+.1f} PP | Median {np.median(x[:,1])*100:+.1f} PP | besser an {100*(x[:,0]>0).mean():.0f}% der Stichtage")
print(f"Ø Unterschied im tiefsten Rückgang (Tief): {x[:,2].mean()*100:+.1f} PP (positiv = weniger tief)")

print("\n== 3) Nach Kalenderjahr (Geeignet vs. Nicht geeignet, Ø180T) ==")
d["year"] = pd.to_datetime(d.date, unit="ms").dt.year
for y, g in d.groupby("year"):
    a, b = g[g.grp == "Geeignet (≥70)"], g[g.grp == "Nicht geeignet"]
    print(f"{y}: Geeignet n={len(a):4d} Ø {a.r180.mean()*100 if len(a) else float('nan'):6.1f}%   Nicht geeignet n={len(b):4d} Ø {b.r180.mean()*100 if len(b) else float('nan'):6.1f}%")

print("\n== 4) Nur Top-10-Coins vs. Rang 30–60 (180 T) ==")
for name, lo, hi in (("Rang 1–10", 1, 10), ("Rang 11–30", 11, 30), ("Rang 31–60", 31, 60), ("Rang >60", 61, 999)):
    print(line(name, d[(d["rank"] >= lo) & (d["rank"] <= hi)]))
print("\nENDE")
