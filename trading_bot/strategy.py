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
        add("Trend", 1, "Der Kurs steigt gerade (der kurzfristige Durchschnitt liegt über dem längeren)")
    else:
        add("Trend", -1, "Der Kurs fällt gerade (der kurzfristige Durchschnitt liegt unter dem längeren)")

    if hist.iloc[-1] > 0 and hist.iloc[-1] > hist.iloc[-2]:
        add("Momentum", 1, "Der Schwung nach oben nimmt zu")
    elif hist.iloc[-1] < 0 and hist.iloc[-1] < hist.iloc[-2]:
        add("Momentum", -1, "Der Schwung nach unten nimmt zu")

    if rsi_v < 35:
        add("RSI", 1, f"Der Kurs ist zuletzt stark gefallen (Überverkauft-Wert {rsi_v:.0f} von 100) – danach folgt oft eine Erholung, sicher ist das nicht")
    elif rsi_v > 70:
        add("RSI", -2, f"Der Kurs ist zuletzt stark gestiegen (Überhitzt-Wert {rsi_v:.0f} von 100) – dann sind Rückschläge häufiger")

    if price < lower.iloc[-1]:
        add("Bollinger", 1, "Der Kurs liegt ungewöhnlich weit unter seinem üblichen Schwankungsbereich")
    elif price > upper.iloc[-1]:
        add("Bollinger", -1, "Der Kurs liegt ungewöhnlich weit über seinem üblichen Schwankungsbereich")

    block = None
    ema200 = float(ind.ema(close, 200).iloc[-1]) if len(close) >= 200 else None

    # ---------- Erweiterungen ----------
    if use_extras and {"high", "low", "volume"} <= set(df.columns) and len(df) >= 40:
        vr = float(ind.volume_ratio(df).iloc[-2])           # letzte ABGESCHLOSSENE Kerze (aktuelle ist unvollständig)
        if vr > 1.5:
            up = close.iloc[-2] > close.iloc[-3]
            add("Volumen", 1 if up else -1, f"Es wird {vr:.1f}-mal so viel gehandelt wie üblich, und der Kurs {'steigt' if up else 'fällt'} dabei")
        a, pdi, mdi = ind.adx(df)
        if a.iloc[-1] > 25:
            up = pdi.iloc[-1] > mdi.iloc[-1]
            add("Trendstärke", 1 if up else -1, f"Der Trend ist ungewöhnlich stark ({'aufwärts' if up else 'abwärts'}, Stärke {a.iloc[-1]:.0f})")
    if use_extras and {"tb_quote", "quote_volume"} <= set(df.columns) and len(df) >= 40:
        w = df.iloc[-7:-1]                                   # letzte 6 abgeschlossene Kerzen
        qv = float(w["quote_volume"].sum())
        if qv > 0:
            share = float(w["tb_quote"].sum()) / qv           # Anteil aggressiver Käufer (Taker)
            if share > 0.56:
                add("Kaufdruck", 1, f"Käufer sind zurzeit aktiver als Verkäufer ({share * 100:.0f} % der letzten Umsätze sind Käufe)")
            elif share < 0.44:
                add("Kaufdruck", -1, f"Verkäufer sind zurzeit aktiver als Käufer ({(1 - share) * 100:.0f} % der letzten Umsätze sind Verkäufe)")
    if use_extras and len(close) >= 120:
        votes = 0
        horizons = (12, 24, 48, 96, 192) if len(close) >= 220 else (12, 24, 48, 96)
        for h_ in horizons:                                   # Zeitreihen-Momentum über mehrere Horizonte
            e = ind.ema(close, h_)
            votes += int(price > e.iloc[-1] and e.iloc[-1] > e.iloc[-6])
        n_h = len(horizons)
        if votes >= n_h - 1:
            add("Mehr-Zeitraum-Trend", 1, f"Der Kurs steigt auf {votes} von {n_h} geprüften Zeiträumen")
        elif votes <= 1:
            add("Mehr-Zeitraum-Trend", -1, f"Nur auf {votes} von {n_h} geprüften Zeiträumen steigt der Kurs")
    if use_extras and {"high", "low"} <= set(df.columns) and len(df) >= 120:
        atrp = (ind.atr(df) / close).tail(200)
        if len(atrp) >= 60 and float(atrp.iloc[-1]) >= float(atrp.quantile(0.9)):
            add("Volatilitätsregime", -1, "Der Kurs schwankt gerade ungewöhnlich stark – falsche Signale und ausgelöste Verlustgrenzen sind dann häufiger")
    if use_extras and ctx is not None:
        if ctx.breadth is not None:
            if ctx.breadth < 0.30:
                add("Marktbreite", -1, f"Nur {ctx.breadth * 100:.0f} % der Coins liegen über ihrem kurzfristigen Durchschnitt – der Gesamtmarkt ist schwach")
            elif ctx.breadth > 0.60:
                add("Marktbreite", 1, f"{ctx.breadth * 100:.0f} % der Coins liegen über ihrem kurzfristigen Durchschnitt – der Gesamtmarkt ist stark")
        if ctx.basis_pct is not None:
            factors.append(("Futures-Basis (Info)", 0, f"Terminmarkt: Preisaufschlag {ctx.basis_pct:+.3f} % – nur zur Information, fließt nicht in die Bewertung ein"))
        if ctx.oi_change_pct is not None:
            factors.append(("Open Interest (Info)", 0, f"Offene Wetten im Terminmarkt (24 Std.) {ctx.oi_change_pct:+.1f} % – nur zur Information, fließt nicht in die Bewertung ein"))
        if ctx.htf_up is True:
            add("Übergeordneter Trend", 1, "Auch auf dem größeren Zeitrahmen steigt der Kurs")
        elif ctx.htf_up is False:
            add("Übergeordneter Trend", -1, "Auf dem größeren Zeitrahmen fällt der Kurs")
        if ctx.btc_up is False:
            add("Bitcoin-Trend", -1, "Bitcoin fällt gerade – das zieht andere Coins meist mit nach unten")
            block = "Bitcoin fällt gerade – deshalb keine Käufe anderer Coins"
        if ctx.fear_greed is not None:
            if ctx.fear_greed <= 20 and ema200 is not None and price > ema200:
                add("Stimmung", 1, f"Die Anleger sind sehr ängstlich (Stimmungswert {ctx.fear_greed} von 100), der lange Trend des Coins zeigt aber aufwärts")
            elif ctx.fear_greed >= 80:
                add("Stimmung", -1, f"Die Anleger sind überschwänglich (Stimmungswert {ctx.fear_greed} von 100) – das war historisch ein schlechter Zeitpunkt zum Einstieg")
        if ctx.funding is not None:
            if ctx.funding > 0.0005:
                add("Funding", -1, f"Viele Anleger wetten mit geliehenem Geld auf steigende Kurse (Finanzierungsrate {ctx.funding * 100:.3f} %) – das macht Rückschläge wahrscheinlicher")
            elif ctx.funding < -0.0001:
                add("Funding", 1, f"Viele Anleger wetten mit geliehenem Geld auf fallende Kurse (Finanzierungsrate {ctx.funding * 100:.3f} %) – steigt der Kurs, müssen sie zukaufen")
        if ctx.ob_ratio is not None:
            if ctx.ob_ratio > 1.3:
                add("Orderbuch", 1, f"Im Orderbuch warten {ctx.ob_ratio:.1f}-mal mehr Kaufaufträge als Verkaufsaufträge")
            elif ctx.ob_ratio < 0.7:
                add("Orderbuch", -1, f"Im Orderbuch überwiegen die Verkaufsaufträge (Verhältnis {ctx.ob_ratio:.1f})")

    atr_pct = float(ind.atr(df).iloc[-1] / price * 100) if {"high", "low"} <= set(df.columns) else None
    lo, hi = _forecast_range(close, horizon) if use_extras else (None, None)
    extra = dict(factors=factors, prob=prob, ev_pct=ev_pct, atr_pct=atr_pct, range_low=lo, range_high=hi)

    if ticker:
        if ticker["quote_volume"] < min_volume:
            return Signal("HOLD", score, price, reasons + ["Es wird zu wenig gehandelt (zu geringes Handelsvolumen in 24 Stunden)"], why="Es wird zu wenig gehandelt (zu geringes Handelsvolumen in 24 Stunden)", **extra)
        if ticker["change_pct"] < -8:
            add("Crash-Filter", -1, f"Der Kurs ist in 24 Stunden um {abs(ticker['change_pct']):.1f} % gefallen – Absturzgefahr")
            extra["factors"] = factors

    downtrend = ema_f.iloc[-1] < ema_s.iloc[-1] and hist.iloc[-1] < 0
    if downtrend:  # kein "Fallendes Messer"-Kauf, bestehende Positionen verlassen
        action = "SELL"
    else:
        action = "BUY" if score >= min_buy_score and rsi_v < 70 else "SELL" if score <= -2 else "HOLD"

    # Harte Filter (nur gegen KÄUFE)
    why = ""
    if action == "BUY" and ema200 is not None and price < ema200:
        action = "HOLD"; why = "Der Kurs liegt unter seinem Langzeit-Durchschnitt – kein Kauf in einem langen Abwärtstrend"; reasons.append(why)
    if action == "BUY" and block:
        action = "HOLD"; why = block; reasons.append(block)
    if action == "BUY" and ticker and ticker.get("change_pct", 0) > 40:          # gepumpte Coins nicht hinterherkaufen
        action = "HOLD"; why = f"Der Kurs ist in 24 Stunden um {ticker['change_pct']:.0f} % gestiegen – kein Hinterherkaufen nach einem Kurssprung"; reasons.append(why)
    note = ""
    if prob is not None:
        if not model_useful:
            note = "Das Rechenmodell hat sich als nicht aussagekräftig erwiesen – nur zur Information"
        elif action == "BUY" and ev_pct is not None and ev_pct < min_ev_pct:
            action = "HOLD"; why = f"Das Rechenmodell erwartet im Schnitt {ev_pct:+.2f} % pro Trade – das lohnt sich nicht, kein Kauf"; reasons.append(why)
            note = "Das Rechenmodell rät vom Kauf ab"
        else:
            note = "Das Rechenmodell bestätigt das Signal" if (ev_pct or 0) >= min_ev_pct else ""
    if not why and action != "BUY":
        if action == "SELL":
            why = "Der Kurs fällt (kurzfristiger Durchschnitt unter dem längeren, Schwung negativ)" if downtrend else f"Überwiegend negative Anzeichen (Bewertung {score:+d})"
        elif rsi_v >= 70 and score >= min_buy_score:
            why = "Der Kurs ist zuletzt stark gestiegen – kein Kauf auf dem Höhepunkt"
        else:
            why = f"Zu wenige positive Anzeichen (Bewertung {score:+d}, für einen Kauf nötig: {min_buy_score:+d})"
    return Signal(action, score, price, reasons, model_note=note, why=why, **extra)
