"""Statistisches Wahrscheinlichkeitsmodell (nur numpy, läuft lokal und im .exe).

Lernt aus der Kurshistorie EINES Coins: "Wie wahrscheinlich erreicht der Kurs das Take-Profit,
bevor der Stop-Loss greift (innerhalb von H Kerzen)?" (Triple-Barrier-Methode).
Qualitätskontrolle: Walk-Forward – trainiert auf den ältesten 70 %, getestet auf den neuesten 30 %.
Hat das Modell dort keine Vorhersagekraft, wird es als "nicht nützlich" markiert und ignoriert.
"""
import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import indicators as ind

FEATURES = ["r1", "r6", "r24", "rsi", "ema_spread", "ema50_dist", "macd", "bb", "atr_pct", "vol", "adx"]


def features(df: pd.DataFrame) -> pd.DataFrame:
    c = df["close"]
    lc = np.log(c)
    f = pd.DataFrame(index=df.index)
    f["r1"], f["r6"], f["r24"] = lc.diff(1), lc.diff(6), lc.diff(24)
    f["rsi"] = (ind.rsi(c) - 50) / 50
    f["ema_spread"] = ind.ema(c, 9) / ind.ema(c, 21) - 1
    f["ema50_dist"] = c / ind.ema(c, 50) - 1
    f["macd"] = ind.macd(c)[2] / c
    lo, mid, up = ind.bollinger(c)
    f["bb"] = (c - mid) / (up - lo).replace(0, np.nan) * 2
    f["atr_pct"] = ind.atr(df) / c
    f["vol"] = np.log(ind.volume_ratio(df).clip(lower=0.05, upper=20)) if "volume" in df else 0.0
    f["adx"] = ind.adx(df)[0] / 100
    return f.replace([np.inf, -np.inf], np.nan)


def label_barriers(df: pd.DataFrame, tp_pct: float, sl_pct: float, horizon: int) -> np.ndarray:
    """1 = Take-Profit zuerst erreicht, 0 = Stop zuerst oder Zeitablauf (pessimistisch). NaN = Zukunft unbekannt."""
    h, l, c = df["high"].values, df["low"].values, df["close"].values
    n, y = len(df), np.full(len(df), np.nan)
    for i in range(n - horizon):
        tp, sl = c[i] * (1 + tp_pct / 100), c[i] * (1 - sl_pct / 100)
        y[i] = 0.0
        for j in range(i + 1, i + horizon + 1):
            if l[j] <= sl:            # bei Gleichzeitigkeit gewinnt der Stop (pessimistisch)
                break
            if h[j] >= tp:
                y[i] = 1.0
                break
    return y


def _sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def _fit(X: np.ndarray, y: np.ndarray, l2: float = 5.0, iters: int = 30) -> np.ndarray:
    Xb = np.c_[np.ones(len(X)), X]
    w = np.zeros(Xb.shape[1])
    reg = l2 * np.eye(len(w)); reg[0, 0] = 0
    for _ in range(iters):
        p = _sigmoid(Xb @ w)
        g = Xb.T @ (p - y) + reg @ w
        H = (Xb.T * (p * (1 - p))) @ Xb + reg + 1e-6 * np.eye(len(w))
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-6:
            break
    return w


def _auc(y: np.ndarray, p: np.ndarray) -> float:
    pos, neg = (y == 1).sum(), (y == 0).sum()
    if pos == 0 or neg == 0:
        return 0.5
    r = pd.Series(p).rank().values
    return float((r[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg))


@dataclass
class ProbModel:
    w: np.ndarray
    mu: np.ndarray
    sd: np.ndarray
    tp_pct: float
    sl_pct: float
    metrics: dict = field(default_factory=dict)
    useful: bool = False
    trained_at: float = field(default_factory=time.time)

    def predict(self, df: pd.DataFrame) -> float | None:
        row = features(df).iloc[-1]
        if row.isna().any():
            return None
        x = (row[FEATURES].values.astype(float) - self.mu) / self.sd
        return float(_sigmoid(np.r_[1.0, x] @ self.w))

    def ev_pct(self, p: float, fee_roundtrip_pct: float = 0.2) -> float:
        """Erwartungswert pro Trade in % (Timeouts als voller Stop gerechnet = konservativ)."""
        return p * self.tp_pct - (1 - p) * self.sl_pct - fee_roundtrip_pct


def train_model(df: pd.DataFrame, tp_pct: float, sl_pct: float, horizon: int = 24, min_samples: int = 400):
    if not {"high", "low", "close"} <= set(df.columns) or len(df) < min_samples + horizon + 60:
        return None
    X = features(df)
    y = label_barriers(df, tp_pct, sl_pct, horizon)
    ok = X.notna().all(axis=1).values & ~np.isnan(y)
    Xv, yv = X[FEATURES].values[ok].astype(float), y[ok]
    m = len(yv)
    if m < min_samples:
        return None
    cut = int(m * 0.7)
    tr, te = slice(0, max(1, cut - horizon)), slice(cut, m)          # Lücke = keine Überlappung der Labels
    mu, sd = Xv[tr].mean(axis=0), Xv[tr].std(axis=0) + 1e-9
    w_tr = _fit((Xv[tr] - mu) / sd, yv[tr])
    p_te = _sigmoid(np.c_[np.ones(m - cut), (Xv[te] - mu) / sd] @ w_tr)
    y_te = yv[te]
    top = p_te >= np.quantile(p_te, 0.75)
    base = float(y_te.mean())
    metrics = {"auc": round(_auc(y_te, p_te), 3), "base_rate": round(base, 3), "n_test": int(len(y_te)),
               "top_quartile_rate": round(float(y_te[top].mean()), 3) if top.any() else None, "n_samples": m}
    useful = (metrics["auc"] >= 0.54 and metrics["top_quartile_rate"] is not None
              and metrics["top_quartile_rate"] > base * 1.1 and len(y_te) >= 150)
    mu2, sd2 = Xv.mean(axis=0), Xv.std(axis=0) + 1e-9               # Endmodell auf allen Daten
    return ProbModel(_fit((Xv - mu2) / sd2, yv), mu2, sd2, tp_pct, sl_pct, metrics, useful)


class ModelCache:
    """Hält pro Coin ein Modell und trainiert nur alle `ttl` Sekunden neu."""

    def __init__(self, ttl: int = 6 * 3600):
        self.ttl, self.models = ttl, {}

    def get(self, key, fn):
        hit = self.models.get(key)
        if hit and time.time() - hit[0] < self.ttl:
            return hit[1]
        m = fn()
        self.models[key] = (time.time(), m)
        return m
