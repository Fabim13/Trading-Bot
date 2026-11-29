from dataclasses import dataclass


@dataclass
class Position:
    symbol: str
    qty: float
    entry: float
    high: float


def exit_reason(pos: Position, price: float, sl_pct: float, tp_pct: float, trail_pct: float) -> str | None:
    """Gibt den Exit-Grund zurück oder None. Aktualisiert pos.high."""
    pos.high = max(pos.high, price)
    if price <= pos.entry * (1 - sl_pct / 100):
        return "Stop-Loss"
    if price >= pos.entry * (1 + tp_pct / 100):
        return "Take-Profit"
    # Trailing-Stop greift erst, wenn der Trade im Plus war
    if pos.high > pos.entry * (1 + trail_pct / 100) and price <= pos.high * (1 - trail_pct / 100):
        return "Trailing-Stop"
    return None
