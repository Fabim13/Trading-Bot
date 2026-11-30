"""Langfrist-Auswertung an ECHTEN Binance-Tageskerzen (walk-forward, nur Daten bis zum jeweiligen Stichtag).
Nutzung: BINANCE_DATA_URL=https://data-api.binance.vision python -u scripts/real_eval_longterm.py
Fragen: (1) Wählt der Halte-Check später bessere Coins aus? (2) Wie weit sollte ein Notfall-Stop sein?
ACHTUNG Survivorship-Bias: Es werden die HEUTE liquiden Coins betrachtet (Überlebende) – absolute Renditen sind zu optimistisch;
aussagekräftig ist nur der VERGLEICH Auswahl vs. alle Coins desselben Universums."""
import os
import pickle
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
from trading_bot.client import BinanceClient
from trading_bot.holdcheck import hold_check
from trading_bot.holdings import STABLES
from trading_bot.universe import build_universe

UNIV = int(os.environ.get("UNIV", "100"))
CACHE = f"/tmp/lt_cache_{UNIV}.pkl"
c = BinanceClient()
if os.path.exists(CACHE):
    data = pickle.load(open(CACHE, "rb"))
else:
    syms = build_universe(c.all_tickers_24h(), UNIV, 2e6)
    data = {}
    for s in syms:
        try:
            df = c.history(s, "1d", 2000)
        except Exception:
            continue
        if len(df) >= 700:
            data[s] = df.reset_index(drop=True)
    pickle.dump(data, open(CACHE, "wb"))
btc = data.get("BTCUSDT")
print(f"Universum: {len(data)} Coins mit ≥ 700 Tageskerzen")
print(f"Zeitraum BTC: {pd.to_datetime(btc.open_time.iloc[0], unit='ms').date()} … {pd.to_datetime(btc.open_time.iloc[-1], unit='ms').date()} ({len(btc)} Tage)\n")

# ---- Stichtage: alle 14 Tage, mind. 400 Tage Vorlauf, 180 Tage Nachlauf ----
ts_index = {s: pd.Series(range(len(df)), index=df.open_time) for s, df in data.items()}
btc_times = btc.open_time.values
rows = []
for k in range(400, len(btc) - 180, 14):
    t = btc_times[k]
    for s, df in data.items():
        if s == "BTCUSDT" and False:
            continue
        i = ts_index[s].get(t)
        if i is None or i < 400 or i + 180 >= len(df):
            continue
        past = df.iloc[: i + 1]
        bpast = btc.iloc[: k + 1]
        hv = hold_check(past.tail(400), bpast.tail(400), is_btc=(s == "BTCUSDT"))
        close = df.close.values
        f = {h: close[i + h] / close[i] - 1 for h in (30, 90, 180)}
        # Überhitzung am Stichtag
        c50 = past.close.ewm(span=50, adjust=False).mean().iloc[-1]
        ext = close[i] / c50 - 1
        r7 = close[i] / close[i - 7] - 1
        rows.append(dict(t=t, s=s, score=hv.score, verdict=hv.verdict, ext=ext, r7=r7, f30=f[30], f90=f[90], f180=f[180]))
R = pd.DataFrame(rows)
print(f"Beobachtungen (Coin × Stichtag): {len(R)} | Stichtage: {R.t.nunique()}\n")

print("== 1) Halte-Check-Score → spätere Rendite (alle Coin-Stichtage, ohne Gebühren) ==")
bins = [(-99, -2, "Score ≤ −2 (Eher verkaufen)"), (-1, 0, "Score −1…0 (Neutral)"), (1, 2, "Score 1…2 (Eher halten)"), (3, 99, "Score ≥ 3 (Halten lohnt sich)")]
print(f"{'Gruppe':34}{'n':>6}{'Ø 30 T':>9}{'Ø 90 T':>9}{'Ø 180 T':>9}{'Median 90T':>12}{'% Plus 90T':>11}")
for lo, hi, name in bins:
    g = R[(R.score >= lo) & (R.score <= hi)]
    if len(g):
        print(f"{name:34}{len(g):>6}{g.f30.mean()*100:>8.1f}%{g.f90.mean()*100:>8.1f}%{g.f180.mean()*100:>8.1f}%{g.f90.median()*100:>11.1f}%{(g.f90>0).mean()*100:>10.0f}%")
print(f"{'ALLE':34}{len(R):>6}{R.f30.mean()*100:>8.1f}%{R.f90.mean()*100:>8.1f}%{R.f180.mean()*100:>8.1f}%{R.f90.median()*100:>11.1f}%{(R.f90>0).mean()*100:>10.0f}%")

print("\n== 2) Auswahl (Score ≥ 3, nicht überhitzt) vs. alle Coins am selben Stichtag (90 Tage) ==")
R["ok"] = (R.score >= 3) & (R.ext <= 0.35) & (R.r7 <= 0.35)
ex, wins, npk = [], 0, []
for t, g in R.groupby("t"):
    pk = g[g.ok]
    if len(pk) == 0:
        continue
    d = pk.f90.mean() - g.f90.mean()
    ex.append(d); wins += d > 0; npk.append(len(pk))
if ex:
    print(f"Stichtage mit Auswahl: {len(ex)} | Ø Anzahl Picks: {np.mean(npk):.1f} | Ø Überrendite 90 T: {np.mean(ex)*100:+.1f} Prozentpunkte | Auswahl besser an {wins}/{len(ex)} Stichtagen ({wins/len(ex)*100:.0f}%)")
    pk = R[R.ok]; print(f"Auswahl: Ø 90 T {pk.f90.mean()*100:+.1f}% | Median {pk.f90.median()*100:+.1f}% | % im Plus {(pk.f90>0).mean()*100:.0f}% | schlechtester {pk.f90.min()*100:.0f}%   ||   Alle Coins: Ø {R.f90.mean()*100:+.1f}% | % im Plus {(R.f90>0).mean()*100:.0f}%")
else:
    print("Keine Auswahl in diesem Zeitraum.")
oh = R[(R.score >= 3) & ~((R.ext <= 0.35) & (R.r7 <= 0.35))]
if len(oh):
    print(f"Überhitzte Kandidaten (Score ≥ 3, aber >35 % über EMA50 oder +35 % in 7 T): n={len(oh)} | Ø 90 T {oh.f90.mean()*100:+.1f}% | % im Plus {(oh.f90>0).mean()*100:.0f}%")

print("\n== 3) Notfall-Stop: 180 Tage halten mit Trailing-Stop X % vom Höchststand (Schlusskurse), Einstieg alle 14 Tage ==")
res = {x: [] for x in ("ohne", 15, 25, 35, 50)}
stopped = {x: 0 for x in res}
maxdd = {x: [] for x in res}
for s, df in data.items():
    cl = df.close.values
    for i in range(400, len(df) - 180, 14):
        path = cl[i:i + 181] / cl[i]
        for x in res:
            if x == "ohne":
                r = path[-1] - 1
            else:
                run = np.maximum.accumulate(path)
                hit = np.where(path <= run * (1 - x / 100))[0]
                if len(hit):
                    r = path[hit[0]] * 1.0 - 1; stopped[x] += 1
                else:
                    r = path[-1] - 1
            res[x].append(r)
        run = np.maximum.accumulate(path)
        maxdd["ohne"].append((path / run - 1).min())
n = len(res["ohne"])
print(f"{'Stop':8}{'Ø Rendite 180 T':>17}{'Median':>9}{'% im Plus':>11}{'schlechtester':>15}{'ausgestoppt':>13}")
for x, v in res.items():
    v = np.array(v)
    print(f"{str(x) + (' %' if x != 'ohne' else ''):8}{v.mean()*100:>16.1f}%{np.median(v)*100:>8.1f}%{(v>0).mean()*100:>10.0f}%{v.min()*100:>14.0f}%{(stopped[x]/n*100 if x != 'ohne' else 0):>12.0f}%")
print(f"\nØ maximaler Rückgang (Höchststand→Tief) innerhalb von 180 T beim Halten ohne Stop: {np.mean(maxdd['ohne'])*100:.0f}% | schlimmster: {np.min(maxdd['ohne'])*100:.0f}%")


# ================= 4) Marktphase, Stimmung, Momentum – gepoolt =================
import requests
try:
    fg = requests.get("https://api.alternative.me/fng/?limit=0&format=json", timeout=30).json()["data"]
    FG = {pd.Timestamp(int(x["timestamp"]), unit="s").normalize(): int(x["value"]) for x in fg}
except Exception as e:
    FG = {}
    print("Fear&Greed-Verlauf nicht ladbar:", e)
bcl = btc.close
bema200 = bcl.ewm(span=200, adjust=False).mean()
btc_up = {btc_times[k]: bool(bcl.iloc[k] > bema200.iloc[k]) for k in range(len(btc))}
R["btc_up"] = R.t.map(btc_up)
R["fg"] = R.t.map(lambda t: FG.get(pd.to_datetime(t, unit="ms").normalize()))
# 90-Tage-Momentum je Coin und Stichtag, Quartile innerhalb des Stichtags
mom = []
for _, r in R.iterrows():
    df = data[r.s]; i = ts_index[r.s].get(r.t)
    mom.append(df.close.iloc[i] / df.close.iloc[i - 90] - 1)
R["mom90"] = mom
R["mq"] = R.groupby("t").mom90.transform(lambda x: pd.qcut(x.rank(method="first"), 4, labels=False) if len(x) >= 8 else np.nan)
ema200c = {}
R["above200"] = [data[r.s].close.iloc[ts_index[r.s].get(r.t)] > data[r.s].close.ewm(span=200, adjust=False).mean().iloc[ts_index[r.s].get(r.t)] for _, r in R.iterrows()]

def table(title, groups):
    print(f"\n{title}")
    print(f"{'Gruppe':36}{'n':>6}{'Ø 90 T':>9}{'Median':>9}{'% Plus':>8}{'Ø 180 T':>9}")
    for name, g in groups:
        if len(g):
            print(f"{name:36}{len(g):>6}{g.f90.mean()*100:>8.1f}%{g.f90.median()*100:>8.1f}%{(g.f90>0).mean()*100:>7.0f}%{g.f180.mean()*100:>8.1f}%")

table("== 4) Bitcoin über/unter seinem 200-Tage-Schnitt am Stichtag ==", [("Bitcoin ÜBER EMA200 (Aufwärtsphase)", R[R.btc_up]), ("Bitcoin UNTER EMA200 (Abwärtsphase)", R[~R.btc_up])])
if FG:
    d = R.dropna(subset=["fg"])
    table("== 5) Fear & Greed am Stichtag ==", [("Extreme Angst (≤ 25)", d[d.fg <= 25]), ("Angst (26–45)", d[(d.fg > 25) & (d.fg <= 45)]),
                                                ("Neutral (46–55)", d[(d.fg > 45) & (d.fg <= 55)]), ("Gier (56–75)", d[(d.fg > 55) & (d.fg <= 75)]), ("Extreme Gier (> 75)", d[d.fg > 75])])
table("== 6) 90-Tage-Momentum (Quartil im Universum am Stichtag) ==", [(f"Q{q+1} ({'schwächste' if q == 0 else 'stärkste' if q == 3 else 'mittlere'})", R[R.mq == q]) for q in range(4)])
table("== 7) Coin über/unter eigenem 200-Tage-Schnitt ==", [("über EMA200", R[R.above200]), ("unter EMA200", R[~R.above200])])
print("\nENDE")
