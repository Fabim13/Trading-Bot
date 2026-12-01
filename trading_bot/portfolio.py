"""Gesamtbild des Depots: Verteilung auf Coins und Verlust, wenn ALLE Notfall-Stops auslösen (Näherung, ohne Lücken/Slippage)."""
from dataclasses import dataclass, field


@dataclass
class PortfolioRisk:
    value: float                                   # Positionswert in USDT
    stop_loss: float                               # Verlust in USDT, wenn alle Stops zum Stop-Kurs ausgeführt werden (>= 0)
    shares: list = field(default_factory=list)     # [(Coin, Anteil in %)] absteigend
    top_share: float = 0.0
    concentrated: bool = False


def portfolio_risk(advices, concentration_pct: float = 50.0) -> PortfolioRisk | None:
    rows = [(a.symbol[:-4], a.qty * a.price, a.qty * max(0.0, a.price - a.stop) if a.stop and a.stop > 0 else 0.0) for a in advices]
    value = sum(v for _, v, _ in rows)
    if value <= 0:
        return None
    shares = sorted(((n, v / value * 100) for n, v, _ in rows), key=lambda x: -x[1])
    top = shares[0][1] if shares else 0.0
    return PortfolioRisk(value, sum(x for _, _, x in rows), shares, top, len(shares) >= 2 and top > concentration_pct)
