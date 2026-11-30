"""Prüft den Langfrist-Qualitätsfilter OHNE Überlebens-Verzerrung.
Universum = ALLE heute handelbaren USDT-Paare  PLUS  alle von Binance angekündigten, inzwischen entfernten (delisteten) Coins
(Ticker aus den Delisting-Ankündigungen; Kursdaten entfernter Paare bleiben bei Binance abrufbar).
Zeitraum ab 2020 -> enthält Bullenmarkt 2021 UND den Absturz 2022. Endet die Kursreihe eines Coins innerhalb des 180-Tage-Fensters
(Delisting), zählt der letzte Kurs als Ausstieg (eher optimistisch: reale Ausstiege waren oft schlechter).
Nutzung: BINANCE_DATA_URL=https://data-api.binance.vision python -u scripts/real_eval_survivor.py"""
import json
import os
import pickle
import re
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests

warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
from trading_bot.client import BinanceClient
from trading_bot.holdings import STABLES
from trading_bot.longterm import assess
from trading_bot.news import BN_DETAIL, BN_LIST, UA, _flatten
from trading_bot.universe import stable_like

CACHE = "/tmp/surv_cache.pkl"
c = BinanceClient()


def harvest_delisted():
    toks, det = set(), []
    for page in range(1, 40):
        try:
            j = requests.get(BN_LIST, params={"type": 1, "catalogId": 161, "pageNo": page, "pageSize": 50}, headers=UA, timeout=20).json()
            arts = j["data"]["catalogs"][0]["articles"]
        except Exception:
            break
        if not arts:
            break
        for a in arts:
            t = a.get("title", "")
            low = t.lower()
            if any(w in low for w in ("futures", "margin", "loan", "alpha", "convert", "fiat", "uah", "pair")) and "removal of spot" not in low:
                continue
            if "removal of spot trading pairs" in low:
                det.append(a["code"])
            elif "delist" in low:
                head = re.split(r"\bon\b|\(", t.split("Delist", 1)[-1])[0]
                toks |= {x for x in re.findall(r"\b[A-Z0-9]{2,10}\b", head)}
        time.sleep(0.2)
    for code in det:
        try:
            d = requests.get(BN_DETAIL, params={"articleCode": code}, headers=UA, timeout=20).json()["data"]
            body = _flatten(json.loads(d["body"]))
            toks |= {m.group(1) for m in re.finditer(r"\b([A-Z0-9]{2,12})/USDT\b", body)}
        except Exception:
            pass
        time.sleep(0.2)
    return {t for t in toks if t not in {"AND", "THE", "ON", "ALL", "USDT", "BUSD", "FDUSD", "USDC", "TUSD", "SPOT"}}


if os.path.exists(CACHE):
    data, meta = pickle.load(open(CACHE, "rb"))
else:
    tick = c.all_tickers_24h()
    live = {t["symbol"] for t in tick if t["symbol"].endswith("USDT") and t["symbol"][:-4] not in STABLES and not stable_like(t)}
    dead = {t + "USDT" for t in harvest_delisted()} - live
    print(f"Heute handelbar: {len(live)} | Delisting-Kandidaten: {len(dead)}", flush=True)

    def load(s):
        try:
            df = c.history(s, "1d", 3500)
            return s, (df.reset_index(drop=True) if len(df) >= 400 else None)
        except Exception:
            return s, None
    data = {}
    with ThreadPoolExecutor(6) as ex:
        for s, df in ex.map(load, sorted(live | dead)):
            if df is not None:
                data[s] = df
    meta = {"live": live, "dead": set(s for s in data if s in dead)}
    pickle.dump((data, meta), open(CACHE, "wb"))
end = max(df.open_time.iloc[-1] for df in data.values())
# „delistet“ = Kursreihe endet deutlich vor dem letzten Datum (Binance listet entfernte Paare weiter in der Ticker-Liste, daher NICHT über die Liste erkennen)
dead = {s for s, df in data.items() if df.open_time.iloc[-1] < end - 7 * 86_400_000}
print(f"Geladen: {len(data)} Coins (davon {len(dead)} inzwischen delistet)", flush=True)

t_all = np.arange(pd.Timestamp("2020-06-01").value // 10**6, end, 86_400_000 * 14)
idx = {s: pd.Series(range(len(df)), index=df.open_time) for s, df in data.items()}
qv = {s: (df.close * df.volume).rolling(30, min_periods=10).mean().values for s, df in data.items()}


def stop_ret(close, i, j_end, stop):
    peak = close[i]
    for j in range(i + 1, j_end + 1):
        peak = max(peak, close[j])
        if close[j] <= peak * (1 - stop):
            return close[j] / close[i] - 1
    return close[j_end] / close[i] - 1


rows = []
for t in t_all:
    cand = []
    for s, df in data.items():
        i = idx[s].get(t)
        if i is None or i < 120 or np.isnan(qv[s][i]):
            continue
        cand.append((s, i, qv[s][i]))
    if len(cand) < 15:
        continue
    cand.sort(key=lambda x: -x[2])
    for rank, (s, i, _) in enumerate(cand[:150], 1):
        df = data[s]
        close = df.close.values
        j_end = min(i + 180, len(df) - 1)
        ended = i + 180 > len(df) - 1
        if ended and s not in dead:
            continue                                   # Fenster reicht in die Zukunft (noch handelbar) -> unbekannt
        if j_end <= i + 5:
            continue
        lv = assess(df.iloc[: i + 1].tail(1500), rank, 60, 730)
        h90 = min(i + 90, j_end)
        rows.append(dict(date=t, s=s, rank=rank, dead=s in dead, ended=ended,
                         grp=("Geeignet (≥70)" if lv.eligible and lv.quality >= 70 else "Mit Vorsicht" if lv.eligible else "Nicht geeignet"),
                         r90=close[h90] / close[i] - 1, r180=close[j_end] / close[i] - 1, s180=stop_ret(close, i, j_end, 0.5),
                         dd=close[i : j_end + 1].min() / close[i] - 1))
d = pd.DataFrame(rows)
d["year"] = pd.to_datetime(d.date, unit="ms").dt.year
print(f"Beobachtungen: {len(d)} | Stichtage: {d.date.nunique()} | {pd.to_datetime(d.date.min(), unit='ms').date()} … {pd.to_datetime(d.date.max(), unit='ms').date()} | davon delistete Coins: {int(d.dead.sum())} ({100*d.dead.mean():.0f} %), mit Ende im Fenster: {int(d.ended.sum())}\n")


def line(name, g):
    if not len(g):
        return f"{name:<22}     0"
    return (f"{name:<22}{len(g):>6}  Ø180T(gestutzt) {g.r180.clip(upper=3.0).mean()*100:6.1f}%  Median {g.r180.median()*100:6.1f}%  im Plus {100*(g.r180>0).mean():3.0f}%  "
            f"Ø+50%-Stop(gestutzt) {g.s180.clip(upper=3.0).mean()*100:6.1f}%  Ø Tief {g.dd.mean()*100:5.0f}%  schlechtester {g.r180.min()*100:5.0f}%  <-50%: {100*(g.r180<-0.5).mean():2.0f}%")


print("== 1) Filter-Gruppen → spätere Rendite (ohne Gebühren, inkl. delisteter Coins) ==")
for g in ("Geeignet (≥70)", "Mit Vorsicht", "Nicht geeignet"):
    print(line(g, d[d.grp == g]))
print(line("ALLE", d))
print("\n== 2) Stichtag-gepaart: Geeignet minus alle (180 T) ==")
x = []
for t, g in d.groupby("date"):
    sel = g[g.grp == "Geeignet (≥70)"]
    if len(sel):
        x.append((sel.r180.clip(upper=3.0).mean() - g.r180.clip(upper=3.0).mean(), sel.r180.median() - g.r180.median(), sel.dd.mean() - g.dd.mean()))
x = np.array(x)
print(f"Stichtage mit Auswahl: {len(x)} | Ø Überrendite {x[:,0].mean()*100:+.1f} PP | Median {np.median(x[:,1])*100:+.1f} PP | besser an {100*(x[:,0]>0).mean():.0f}% | Tief-Unterschied {x[:,2].mean()*100:+.1f} PP")
print("\n== 3) Nach Jahr (Stichtag) ==")
for y, g in d.groupby("year"):
    a, b = g[g.grp == "Geeignet (≥70)"], g[g.grp == "Nicht geeignet"]
    f = lambda z: f"n={len(z):4d} Ø(gestutzt) {z.r180.clip(upper=3.0).mean()*100:6.1f}% Median {z.r180.median()*100:6.1f}%" if len(z) else "n=   0"
    print(f"{y}: Geeignet {f(a)} | Nicht geeignet {f(b)} | Alle {f(g)}")
print("\n== 4) Rang-Gruppen ==")
for name, lo, hi in (("Rang 1–10", 1, 10), ("Rang 11–30", 11, 30), ("Rang 31–60", 31, 60), ("Rang 61–150", 61, 150)):
    print(line(name, d[(d["rank"] >= lo) & (d["rank"] <= hi)]))
print("\n== 5) Delistete Coins: wie hat der Filter sie am Stichtag eingestuft? ==")
dd = d[d.dead & d.ended]
for g in ("Geeignet (≥70)", "Nicht geeignet"):
    z = dd[dd.grp == g]
    print(f"{g:<18} n={len(z):4d}  Ø bis Delisting {z.r180.mean()*100 if len(z) else float('nan'):6.1f}%  Anteil an allen delisteten Beobachtungen {100*len(z)/max(1,len(dd)):.0f}%")
print("\nENDE")
