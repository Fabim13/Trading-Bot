"""Score-basierte Strategie aus EMA-Trend, MACD, RSI, Bollinger und 24h-Marktdaten."""
from dataclasses import dataclass

import pandas as pd

from . import indicators as ind


@dataclass
class Signal:
    action: str          # BUY / SELL / HOLD
    score: int
    price: float
    reasons: list


def analyze(df: pd.DataFrame, ticker: dict | None = None, min_volume: float = 0.0, min_buy_score: int = 2) -> Signal:
    close = df["close"]
    price = float(close.iloc[-1])
    ema_f, ema_s = ind.ema(close, 9), ind.ema(close, 21)
    _, _, hist = ind.macd(close)
    rsi_v = float(ind.rsi(close).iloc[-1])
    lower, _, upper = ind.bollinger(close)

    score, reasons = 0, []
    if ema_f.iloc[-1] > ema_s.iloc[-1]:
        score += 1; reasons.append("EMA9>EMA21 (Aufwärtstrend)")
    else:
        score -= 1; reasons.append("EMA9<EMA21 (Abwärtstrend)")

    if hist.iloc[-1] > 0 and hist.iloc[-1] > hist.iloc[-2]:
        score += 1; reasons.append("MACD-Momentum steigt")
    elif hist.iloc[-1] < 0 and hist.iloc[-1] < hist.iloc[-2]:
        score -= 1; reasons.append("MACD-Momentum fällt")

    if rsi_v < 35:
        score += 1; reasons.append(f"RSI {rsi_v:.0f} überverkauft")
    elif rsi_v > 70:
        score -= 2; reasons.append(f"RSI {rsi_v:.0f} überkauft")

    if price < lower.iloc[-1]:
        score += 1; reasons.append("Kurs unter unterem Bollinger-Band")
    elif price > upper.iloc[-1]:
        score -= 1; reasons.append("Kurs über oberem Bollinger-Band")

    if ticker:
        if ticker["quote_volume"] < min_volume:
            return Signal("HOLD", score, price, reasons + ["24h-Volumen zu gering"])
        if ticker["change_pct"] < -8:
            score -= 1; reasons.append(f"24h {ticker['change_pct']:.1f}% (Crash-Risiko)")

    downtrend = ema_f.iloc[-1] < ema_s.iloc[-1] and hist.iloc[-1] < 0
    if downtrend:  # kein "Fallendes Messer"-Kauf, bestehende Positionen verlassen
        action = "SELL"
    else:
        action = "BUY" if score >= min_buy_score and rsi_v < 70 else "SELL" if score <= -2 else "HOLD"
    # Langfristiger Trendfilter: nie gegen den großen Abwärtstrend kaufen
    if action == "BUY" and len(close) >= 200 and price < float(ind.ema(close, 200).iloc[-1]):
        action = "HOLD"; reasons.append("Kurs unter EMA200 (kein Kauf im Abwärtstrend)")
    return Signal(action, score, price, reasons)
