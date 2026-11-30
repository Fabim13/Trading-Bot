"""Score-basierte Strategie. Kern: EMA-Trend, MACD, RSI, Bollinger, 24h-Marktdaten.
Erweiterungen (use_extras=True): Volumen, Trendstärke (ADX), übergeordneter Trend, Bitcoin-Trend,
Fear&Greed, Funding-Rate, Orderbuch – plus optional ein statistisches Wahrscheinlichkeitsmodell als Filter."""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import indicators as ind


# Alle Faktornamen (für den Faktor-Test `backtest.py --ablation` und die Einstellung DISABLED_FACTORS)
FACTOR_NAMES = ["Volumen", "Trendstärke", "Kaufdruck", "Mehr-Zeitraum-Trend", "Volatilitätsregime", "Übergeordneter Trend",
                "Bitcoin-Trend", "Stimmung", "Funding", "Orderbuch", "Marktbreite"]


@dataclass
class Signal:
    action: str          # BUY / SELL / HOLD
    score: int
    price: float
    reasons: list
    factors: list = field(default_factory=list)   # [(Name, Punkte, Text)] – Aufschlüsselung für das Dashboard
    prob: float | None = None                     # Modell: P(Take-Profit vor Stop)
    ev_pct: float | None = None                   # Modell: Erwartungswert pro Trade in %
    atr_pct: float | None = None                  # typische Schwankung pro Kerze in %
    range_low: float | None = None                # 1σ-Spanne für den Prognosehorizont
    range_high: float | None = None
    model_note: str = ""
    why: str = ""                                 # Hauptgrund, warum es (noch) kein Kaufsignal gibt


def _forecast_range(close: pd.Series, horizon: int):
    r = np.log(close).diff().tail(100).dropna()
    if len(r) < 30:
        return None, None
    s = float(r.std()) * np.sqrt(horizon)
    p = float(close.iloc[-1])
    return p * float(np.exp(-s)), p * float(np.exp(s))


def analyze(df: pd.DataFrame, ticker: dict | None = None, min_volume: float = 0.0, min_buy_score: int = 2,
            ctx=None, use_extras: bool = False, prob: float | None = None, ev_pct: float | None = None,
            model_useful: bool = False, min_ev_pct: float = 0.0, horizon: int = 24,
            skip=frozenset()) -> Signal:
    close = df["close"]
    price = float(close.iloc[-1])
    ema_f, ema_s = ind.ema(close, 9), ind.ema(close, 21)
    _, _, hist = ind.macd(close)
    rsi_v = float(ind.rsi(close).iloc[-1])
    lower, _, upper = ind.bollinger(close)

    score, reasons, factors = 0, [], []

    def add(name, pts, text):
        nonlocal score
        if name in skip:                     # Faktor im Test/Einstellungen abgeschaltet
            return
        score += pts
        reasons.append(text)
        factors.append((name, pts, text))

    if ema_f.iloc[-1] > ema_s.iloc[-1]:
        add("Trend", 1, "EMA9>EMA21 (Aufwärtstrend)")
    else:
        add("Trend", -1, "EMA9<EMA21 (Abwärtstrend)")

    if hist.iloc[-1] > 0 and hist.iloc[-1] > hist.iloc[-2]:
        add("Momentum", 1, "MACD-Momentum steigt")
    elif hist.iloc[-1] < 0 and hist.iloc[-1] < hist.iloc[-2]:
        add("Momentum", -1, "MACD-Momentum fällt")

    if rsi_v < 35:
        add("RSI", 1, f"RSI {rsi_v:.0f} überverkauft")
    elif rsi_v > 70:
        add("RSI", -2, f"RSI {rsi_v:.0f} überkauft")

    if price < lower.iloc[-1]:
        add("Bollinger", 1, "Kurs unter unterem Bollinger-Band")
    elif price > upper.iloc[-1]:
        add("Bollinger", -1, "Kurs über oberem Bollinger-Band")

    block = None
    ema200 = float(ind.ema(close, 200).iloc[-1]) if len(close) >= 200 else None

    # ---------- Erweiterungen ----------
    if use_extras and {"high", "low", "volume"} <= set(df.columns) and len(df) >= 40:
        vr = float(ind.volume_ratio(df).iloc[-2])           # letzte ABGESCHLOSSENE Kerze (aktuelle ist unvollständig)
        if vr > 1.5:
            up = close.iloc[-2] > close.iloc[-3]
            add("Volumen", 1 if up else -1, f"Volumen {vr:.1f}× Durchschnitt bei {'steigender' if up else 'fallender'} Kerze")
        a, pdi, mdi = ind.adx(df)
        if a.iloc[-1] > 25:
            up = pdi.iloc[-1] > mdi.iloc[-1]
            add("Trendstärke", 1 if up else -1, f"ADX {a.iloc[-1]:.0f}: starker {'Aufwärts' if up else 'Abwärts'}trend")
    if use_extras and {"tb_quote", "quote_volume"} <= set(df.columns) and len(df) >= 40:
        w = df.iloc[-7:-1]                                   # letzte 6 abgeschlossene Kerzen
        qv = float(w["quote_volume"].sum())
        if qv > 0:
            share = float(w["tb_quote"].sum()) / qv           # Anteil aggressiver Käufer (Taker)
            if share > 0.56:
                add("Kaufdruck", 1, f"Aggressive Käufer dominieren ({share * 100:.0f} % des Volumens)")
            elif share < 0.44:
                add("Kaufdruck", -1, f"Aggressive Verkäufer dominieren ({(1 - share) * 100:.0f} % des Volumens)")
    if use_extras and len(close) >= 120:
        votes = 0
        horizons = (12, 24, 48, 96, 192) if len(close) >= 220 else (12, 24, 48, 96)
        for h_ in horizons:                                   # Zeitreihen-Momentum über mehrere Horizonte
            e = ind.ema(close, h_)
            votes += int(price > e.iloc[-1] and e.iloc[-1] > e.iloc[-6])
        n_h = len(horizons)
        if votes >= n_h - 1:
            add("Mehr-Zeitraum-Trend", 1, f"Trend auf {votes} von {n_h} Zeithorizonten aufwärts")
        elif votes <= 1:
            add("Mehr-Zeitraum-Trend", -1, f"Nur {votes} von {n_h} Zeithorizonten im Aufwärtstrend")
    if use_extras and {"high", "low"} <= set(df.columns) and len(df) >= 120:
        atrp = (ind.atr(df) / close).tail(200)
        if len(atrp) >= 60 and float(atrp.iloc[-1]) >= float(atrp.quantile(0.9)):
            add("Volatilitätsregime", -1, "Ungewöhnlich hohe Schwankung (oberste 10 %) – Fehlausbrüche und Stops häufiger")
    if use_extras and ctx is not None:
        if ctx.breadth is not None:
            if ctx.breadth < 0.30:
                add("Marktbreite", -1, f"Nur {ctx.breadth * 100:.0f} % der Coins über dem 50er-Durchschnitt – Marktschwäche")
            elif ctx.breadth > 0.60:
                add("Marktbreite", 1, f"{ctx.breadth * 100:.0f} % der Coins über dem 50er-Durchschnitt – breiter Markt")
        if ctx.basis_pct is not None:
            factors.append(("Futures-Basis (Info)", 0, f"Perpetual-Basis {ctx.basis_pct:+.3f} % – fließt nicht in den Score ein"))
        if ctx.oi_change_pct is not None:
            factors.append(("Open Interest (Info)", 0, f"Open Interest 24h {ctx.oi_change_pct:+.1f} % – fließt nicht in den Score ein"))
        if ctx.htf_up is True:
            add("Übergeordneter Trend", 1, "Übergeordneter Trend (höherer Zeitrahmen) aufwärts")
        elif ctx.htf_up is False:
            add("Übergeordneter Trend", -1, "Übergeordneter Trend (höherer Zeitrahmen) abwärts")
        if ctx.btc_up is False:
            add("Bitcoin-Trend", -1, "Bitcoin im Abwärtstrend")
            block = "Bitcoin im Abwärtstrend – keine Käufe von Altcoins"
        if ctx.fear_greed is not None:
            if ctx.fear_greed <= 20 and ema200 is not None and price > ema200:
                add("Stimmung", 1, f"Fear&Greed {ctx.fear_greed} (extreme Angst) bei langfristigem Aufwärtstrend")
            elif ctx.fear_greed >= 80:
                add("Stimmung", -1, f"Fear&Greed {ctx.fear_greed} (extreme Gier – Überhitzung)")
        if ctx.funding is not None:
            if ctx.funding > 0.0005:
                add("Funding", -1, f"Funding-Rate {ctx.funding * 100:.3f}% (viele gehebelte Longs)")
            elif ctx.funding < -0.0001:
                add("Funding", 1, f"Funding-Rate {ctx.funding * 100:.3f}% (Short-Überhang)")
        if ctx.ob_ratio is not None:
            if ctx.ob_ratio > 1.3:
                add("Orderbuch", 1, f"Orderbuch: {ctx.ob_ratio:.1f}× mehr Kauf- als Verkaufsdruck")
            elif ctx.ob_ratio < 0.7:
                add("Orderbuch", -1, f"Orderbuch: Verkaufsdruck überwiegt ({ctx.ob_ratio:.1f}×)")

    atr_pct = float(ind.atr(df).iloc[-1] / price * 100) if {"high", "low"} <= set(df.columns) else None
    lo, hi = _forecast_range(close, horizon) if use_extras else (None, None)
    extra = dict(factors=factors, prob=prob, ev_pct=ev_pct, atr_pct=atr_pct, range_low=lo, range_high=hi)

    if ticker:
        if ticker["quote_volume"] < min_volume:
            return Signal("HOLD", score, price, reasons + ["24h-Volumen zu gering"], why="24h-Volumen zu gering", **extra)
        if ticker["change_pct"] < -8:
            add("Crash-Filter", -1, f"24h {ticker['change_pct']:.1f}% (Crash-Risiko)")
            extra["factors"] = factors

    downtrend = ema_f.iloc[-1] < ema_s.iloc[-1] and hist.iloc[-1] < 0
    if downtrend:  # kein "Fallendes Messer"-Kauf, bestehende Positionen verlassen
        action = "SELL"
    else:
        action = "BUY" if score >= min_buy_score and rsi_v < 70 else "SELL" if score <= -2 else "HOLD"

    # Harte Filter (nur gegen KÄUFE)
    why = ""
    if action == "BUY" and ema200 is not None and price < ema200:
        action = "HOLD"; why = "Kurs unter EMA200 (kein Kauf im Abwärtstrend)"; reasons.append(why)
    if action == "BUY" and block:
        action = "HOLD"; why = block; reasons.append(block)
    if action == "BUY" and ticker and ticker.get("change_pct", 0) > 40:          # gepumpte Coins nicht hinterherkaufen
        action = "HOLD"; why = f"+{ticker['change_pct']:.0f} % in 24 h – Kauf auf Pump-Hochs vermeiden"; reasons.append(why)
    note = ""
    if prob is not None:
        if not model_useful:
            note = "Modell ohne nachweisbare Vorhersagekraft – nur zur Information"
        elif action == "BUY" and ev_pct is not None and ev_pct < min_ev_pct:
            action = "HOLD"; why = f"Modell: Erwartungswert {ev_pct:+.2f}% pro Trade – kein Kauf"; reasons.append(why)
            note = "Modell rät vom Kauf ab"
        else:
            note = "Modell bestätigt" if (ev_pct or 0) >= min_ev_pct else ""
    if not why and action != "BUY":
        if action == "SELL":
            why = "Abwärtstrend (EMA9 < EMA21 und MACD negativ)" if downtrend else f"Score {score:+d} – bearish"
        elif rsi_v >= 70 and score >= min_buy_score:
            why = f"RSI {rsi_v:.0f} überkauft – kein Kauf auf Hochs"
        else:
            why = f"Score {score:+d} – nötig sind {min_buy_score:+d}"
    return Signal(action, score, price, reasons, model_note=note, why=why, **extra)
