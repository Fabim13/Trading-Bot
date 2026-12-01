"""Trend-Lage (früher „Halte-Check“): beschreibt den Kurstrend eines Coins – KEINE Prognose.

Kombiniert den langfristigen Tages-Trend, Momentum über 30/90 Tage, relative Stärke gegenüber Bitcoin,
Abstand zum Jahreshoch, Handelsinteresse und das kurzfristige Signal/Modell zu einem Urteil.
Eine Auswertung an echten Daten (50 Coins, ~4000 Beobachtungen) fand KEINEN Zusammenhang zwischen dieser Trend-Lage und der späteren
Rendite – sie ist deshalb nur Beschreibung und kein Kauf- oder Verkaufsgrund."""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import indicators as ind

LEVELS = {"Trend klar aufwärts": "pos", "Trend aufwärts": "pos2", "Trend seitwärts": "mid",
          "Trend abwärts": "mid", "Zu wenig Daten": "na"}      # abwärts bewusst neutral (nicht rot): kein Verkaufsgrund


@dataclass
class HoldVerdict:
    verdict: str
    score: int = 0
    factors: list = field(default_factory=list)       # [(Name, Punkte, Text)]
    summary: str = ""
    ret30: float | None = None
    ret90: float | None = None
    rel_btc90: float | None = None                    # Prozentpunkte gegenüber Bitcoin
    from_high: float | None = None                    # % unter dem 1-Jahres-Hoch (negativ)
    vol_ann: float | None = None                      # jährliche Schwankung in %

    @property
    def level(self) -> str:
        return LEVELS.get(self.verdict, "mid")


def _ret(close: pd.Series, n: int) -> float | None:
    return float(close.iloc[-1] / close.iloc[-1 - n] - 1) * 100 if len(close) > n else None


def hold_check(daily: pd.DataFrame | None, btc_daily: pd.DataFrame | None = None, short: pd.DataFrame | None = None,
               price: float | None = None, prob: float | None = None, ev_pct: float | None = None,
               model_useful: bool = False, is_btc: bool = False) -> HoldVerdict:
    if daily is None or len(daily) < 60:
        return HoldVerdict("Zu wenig Daten", summary="Für diesen Coin liegt noch keine ausreichende Kurshistorie vor.")
    close = daily["close"].astype(float).copy()
    if price:
        close.iloc[-1] = price                                   # aktuelle (noch laufende) Tageskerze mit Live-Preis
    p = float(close.iloc[-1])
    factors = []

    def add(name, pts, text):
        factors.append((name, pts, text))

    r30, r90 = _ret(close, 30), _ret(close, 90)
    ema50 = float(ind.ema(close, 50).iloc[-1])
    ema200 = float(ind.ema(close, 200).iloc[-1]) if len(close) >= 200 else None

    if ema200 is not None:
        up = p > ema200
        add("Langfrist-Trend", 1 if up else -1, f"Der Kurs liegt {'über' if up else 'unter'} seinem Durchschnitt der letzten 200 Tage ({(p / ema200 - 1) * 100:+.0f} %)")
    up50 = p > ema50
    add("Mittelfrist-Trend", 1 if up50 else -1, f"Der Kurs liegt {'über' if up50 else 'unter'} seinem Durchschnitt der letzten 50 Tage ({(p / ema50 - 1) * 100:+.0f} %)")
    if r30 is not None:
        if r30 > 5:
            add("30-Tage-Momentum", 1, f"{r30:+.0f} % in 30 Tagen")
        elif r30 < -10:
            add("30-Tage-Momentum", -1, f"{r30:+.0f} % in 30 Tagen")
        else:
            add("30-Tage-Momentum", 0, f"{r30:+.0f} % in 30 Tagen (kaum Bewegung)")
    if r90 is not None:
        if r90 > 10:
            add("90-Tage-Trend", 1, f"{r90:+.0f} % in 90 Tagen")
        elif r90 < -15:
            add("90-Tage-Trend", -1, f"{r90:+.0f} % in 90 Tagen")
        else:
            add("90-Tage-Trend", 0, f"{r90:+.0f} % in 90 Tagen")
    rel = None
    if not is_btc and btc_daily is not None and len(btc_daily) > 90 and r90 is not None:
        rel = r90 - _ret(btc_daily["close"].astype(float), 90)
        if rel > 5:
            add("Stärke vs. Bitcoin", 1, f"{rel:+.0f} Prozentpunkte besser als Bitcoin (90 Tage)")
        elif rel < -10:
            add("Stärke vs. Bitcoin", -1, f"{rel:+.0f} Prozentpunkte schwächer als Bitcoin (90 Tage)")
        else:
            add("Stärke vs. Bitcoin", 0, f"{rel:+.0f} Prozentpunkte gegenüber Bitcoin (90 Tage)")
    hi = float(daily["high"].astype(float).tail(365).max())
    from_high = (p / hi - 1) * 100 if hi else None
    if from_high is not None and from_high <= -50:
        add("Abstand zum Hoch", -1, f"{abs(from_high):.0f} % unter dem Höchststand des letzten Jahres – seit langem im Abwärtstrend")
    elif from_high is not None:
        add("Abstand zum Hoch", 0, f"{abs(from_high):.0f} % unter dem Höchststand des letzten Jahres")
    if "quote_volume" in daily and len(daily) >= 91:
        qv = daily["quote_volume"].astype(float)
        v30, v90 = qv.iloc[-31:-1].mean(), qv.iloc[-91:-1].mean()
        if v90 > 0:
            ratio = v30 / v90
            if ratio < 0.5:
                add("Handelsinteresse", -1, f"Es wird deutlich weniger gehandelt (nur noch {ratio * 100:.0f} % der üblichen Menge der letzten 90 Tage) – das Interesse schwindet")
            elif ratio > 1.3:
                add("Handelsinteresse", 1, f"Es wird mehr gehandelt als üblich ({ratio * 100:.0f} % der üblichen Menge der letzten 90 Tage) – das Interesse wächst")
    lr = np.log(close).diff().tail(30).dropna()
    vol = float(lr.std() * np.sqrt(365) * 100) if len(lr) > 10 else None
    if vol is not None:
        add("Schwankung", 0, f"Jährliche Schwankung ca. {vol:.0f} %" + (" – sehr hoch: lieber einen kleineren Betrag wählen" if vol > 120 else ""))
    if short is not None and len(short) >= 30:
        c = short["close"]
        e9, e21 = float(ind.ema(c, 9).iloc[-1]), float(ind.ema(c, 21).iloc[-1])
        add("Kurzfrist-Trend", 1 if e9 > e21 else -1, "Kurzfristig " + ("steigt der Kurs" if e9 > e21 else "fällt der Kurs") + " (kurzer Durchschnitt " + ("über" if e9 > e21 else "unter") + " dem längeren)")
    if prob is not None and ev_pct is not None and model_useful:
        add("Modell", 1 if ev_pct > 0 else -1, f"Rechenmodell: {prob * 100:.0f} % Chance, das Ziel vor der Verlustgrenze zu erreichen (im Schnitt {ev_pct:+.2f} % pro Trade)")

    score = sum(p_ for _, p_, _ in factors)
    verdict = ("Trend klar aufwärts" if score >= 3 else "Trend aufwärts" if score >= 1 else
               "Trend seitwärts" if score >= -1 else "Trend abwärts")
    pos = [t for _, p_, t in factors if p_ > 0][:2]
    neg = [t for _, p_, t in factors if p_ < 0][:2]
    summary = ("Dafür: " + "; ".join(pos) + ". " if pos else "") + ("Dagegen: " + "; ".join(neg) + "." if neg else "")
    return HoldVerdict(verdict, score, factors, summary.strip() or "Keine klaren Argumente in eine Richtung.",
                       r30, r90, rel, from_high, vol)
