"""Langfrist-Empfehlung: Welche Coins eignen sich, um sie über Monate/Jahre zu HALTEN (Verkauf nur im Notfall)?

Wichtig und ehrlich: Es gibt keinen belegten Weg, die besten Coins vorherzusagen (siehe docs/STRATEGIE.md, Abschnitt 9).
Deshalb bewertet dieses Modul ROBUSTHEIT statt Renditeprognose: etabliert (lange Historie), liquide, hohe Marktbedeutung (Volumen-Rang),
kein freier Fall. Dazu gehört ehrliche Risikoaufklärung: wie tief der Coin in der Vergangenheit typischerweise gefallen ist."""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class LongTermView:
    eligible: bool
    verdict: str                       # "Geeignet zum Halten" / "Mit Vorsicht" / "Nicht geeignet"
    quality: int = 0                   # 0–100 (Robustheit, KEINE Renditeprognose)
    reasons: list = field(default_factory=list)      # [(Name, ok(+1/0/-1), Text)]
    history_days: int = 0
    vol_rank: int | None = None
    ret_30: float | None = None
    ret_90: float | None = None
    ret_365: float | None = None
    from_high: float | None = None     # % unter dem 1-Jahres-Hoch
    typical_dd: float | None = None    # typischer größter Rückgang innerhalb von 180 Tagen (%), Median der Historie
    worst_dd: float | None = None      # schlimmster größter Rückgang in der Historie (%)
    vol_ann: float | None = None
    stretched: bool = False            # Kurs aktuell stark gestiegen -> besser in Raten kaufen


def rolling_drawdowns(close: np.ndarray, window: int = 180, step: int = 7) -> np.ndarray:
    """Größter Rückgang (Höchststand→Tief) innerhalb jedes `window`-Tage-Fensters."""
    out = []
    for i in range(0, len(close) - window, step):
        w = close[i:i + window + 1]
        out.append((w / np.maximum.accumulate(w) - 1).min())
    return np.array(out)


def assess(daily: pd.DataFrame | None, vol_rank: int | None = None, max_rank: int = 60, min_days: int = 730) -> LongTermView:
    if daily is None or len(daily) < 120:
        return LongTermView(False, "Nicht geeignet", reasons=[("Historie", -1, "Zu wenig Kurshistorie")])
    close = daily["close"].astype(float).values
    n, p = len(close), float(close[-1])
    reasons, quality = [], 0

    def ret(k):
        return (p / close[-1 - k] - 1) * 100 if n > k else None

    hi = float(np.max(daily["high"].astype(float).tail(365))) if "high" in daily else float(np.max(close[-365:]))
    from_high = (p / hi - 1) * 100
    lr = np.diff(np.log(close[-90:]))
    vol = float(lr.std() * np.sqrt(365) * 100) if len(lr) > 20 else None
    dds = rolling_drawdowns(close[-min(n, 1500):])
    typical = float(np.median(dds) * 100) if len(dds) else None
    worst = float(dds.min() * 100) if len(dds) else None

    ok_hist = n >= min_days
    reasons.append(("Etabliert", 1 if ok_hist else -1, f"{n / 365:.1f} Jahre Kurshistorie" + ("" if ok_hist else f" (mind. {min_days / 365:.0f} Jahre gewünscht)")))
    quality += 30 if ok_hist else (12 if n >= 365 else 0)
    if vol_rank is not None:
        ok_rank = vol_rank <= max_rank
        reasons.append(("Marktbedeutung", 1 if ok_rank else -1, f"Platz {vol_rank} beim Handelsumsatz unter allen Coins (je weiter vorn, desto leichter handelbar)" + ("" if ok_rank else f" (Top {max_rank} gewünscht)")))
        quality += int(35 * max(0.0, 1 - (vol_rank - 1) / (max_rank * 1.5)))
    else:
        ok_rank = True
        quality += 15
    free_fall = from_high <= -75 or (ret(90) is not None and ret(90) <= -50)
    reasons.append(("Kein freier Fall", -1 if free_fall else 1,
                    f"{abs(from_high):.0f} % unter dem Höchststand des letzten Jahres" + (" – schwerer Absturz, ob und wann er sich erholt, ist ungewiss" if free_fall else "")))
    quality += 0 if free_fall else 20
    calm = vol is not None and vol <= 110
    reasons.append(("Schwankung", 1 if calm else 0, f"Jährliche Schwankung ca. {vol:.0f} %" + ("" if calm else " – sehr hoch: lieber einen kleineren Betrag wählen") if vol is not None else "unbekannt"))
    quality += 15 if calm else 5
    stretched = False
    if n > 60:
        e50 = pd.Series(close).ewm(span=50, adjust=False).mean().iloc[-1]
        r7 = (p / close[-8] - 1) if n > 8 else 0
        stretched = bool(p > e50 * 1.35 or r7 > 0.35)
        if stretched:
            reasons.append(("Einstiegszeitpunkt", 0, "Der Kurs ist zuletzt stark gestiegen – besser in mehreren Teilbeträgen (Raten) kaufen"))

    eligible = ok_hist and ok_rank and not free_fall
    verdict = "Geeignet zum Halten" if (eligible and quality >= 70) else "Mit Vorsicht" if eligible else "Nicht geeignet"
    return LongTermView(eligible, verdict, min(100, quality), reasons, n, vol_rank, ret(30), ret(90), ret(365), from_high, typical, worst, vol, stretched)
