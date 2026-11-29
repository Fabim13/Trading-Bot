from dataclasses import dataclass


@dataclass
class Position:
    symbol: str
    qty: float
    entry: float
    high: float
    last_check: int = 0        # ms-Zeitstempel der letzten Kontrolle (für Offline-Nachholen)
    oco_id: int | None = None  # Binance orderListId des Schutz-Auftrags (SL+TP direkt an der Börse)
    oco_stop: float = 0.0
    oco_tp: float = 0.0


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


def stop_level(pos: Position, sl_pct: float, trail_pct: float) -> float:
    """Aktuelles Stop-Niveau: fester Stop-Loss, nachgezogen (Trailing), sobald der Trade im Plus war."""
    stop = pos.entry * (1 - sl_pct / 100)
    if pos.high > pos.entry * (1 + trail_pct / 100):
        stop = max(stop, pos.high * (1 - trail_pct / 100))
    return stop


def intrabar_exit(pos: Position, o: float, h: float, l: float, sl_pct, tp_pct, trail_pct):
    """Prüft eine Kerze pessimistisch (erst Low, dann High). Gibt (Grund, Ausführungspreis) oder None.
    Wird vom Backtester und vom Offline-Nachholen (Paper) gemeinsam genutzt."""
    old_high = pos.high
    reason = exit_reason(pos, l, sl_pct, tp_pct, trail_pct)
    if reason == "Stop-Loss":
        return reason, min(o, pos.entry * (1 - sl_pct / 100))
    if reason == "Trailing-Stop":
        return reason, max(min(old_high * (1 - trail_pct / 100), o), l)
    if reason == "Take-Profit":
        return reason, max(o, pos.entry * (1 + tp_pct / 100))
    if exit_reason(pos, h, sl_pct, tp_pct, trail_pct) == "Take-Profit":
        return "Take-Profit", max(o, pos.entry * (1 + tp_pct / 100))
    return None


def size_usdt(capital: float, exposure: float, free: float, cfg) -> float:
    """Minimal-Risiko-Positionsgröße (gemeinsam für Bot und Berater).
    capital: einsetzbares Kapital (<= MAX_CAPITAL), exposure: bereits investiert, free: frei verfügbar."""
    capital = min(capital, cfg.max_capital_usdt)
    by_risk = capital * cfg.risk_per_trade_pct / 100 / (cfg.stop_loss_pct / 100)
    room = capital * cfg.max_exposure_pct / 100 - exposure
    return max(0.0, min(by_risk, capital * cfg.max_position_pct / 100, cfg.trade_usdt, room, free))
