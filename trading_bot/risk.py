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


def dynamic_cfg(df, cfg):
    """ATR-basierte Stop-/Ziel-Abstände: volatile Coins bekommen weitere Stops (und dank risikobasierter
    Positionsgröße kleinere Positionen), ruhige Coins engere. Ohne USE_ATR_STOPS: feste Prozentwerte."""
    if not getattr(cfg, "use_atr_stops", False) or not {"high", "low"} <= set(df.columns) or len(df) < 30:
        return cfg
    from dataclasses import replace
    from . import indicators as ind
    atr_pct = float(ind.atr(df).iloc[-1] / df["close"].iloc[-1] * 100)
    sl = min(max(atr_pct * cfg.atr_stop_mult, cfg.atr_sl_min), cfg.atr_sl_max)
    return replace(cfg, stop_loss_pct=round(sl, 2), take_profit_pct=round(sl * cfg.reward_risk, 2),
                   trailing_stop_pct=round(sl * 0.7, 2))


def fee_gate_active(cfg, dyn) -> bool:
    """True, wenn Kauf+Verkaufsgebühr mindestens 80 % des kurzfristigen Ziels betragen (kurze Trades lohnen nicht)."""
    return ((cfg.buy_fee_pct or cfg.fee_pct) + cfg.fee_pct) >= dyn.take_profit_pct * 0.8


def longterm_cfg(cfg, base):
    """Parameter für den Langfrist-Modus: weiter Stop, Nachziehen erst bei großen Gewinnen, Ziel nur technisch."""
    from dataclasses import replace
    return replace(base, stop_loss_pct=cfg.longterm_stop_pct, trailing_stop_pct=cfg.longterm_trail_pct,
                   take_profit_pct=cfg.longterm_tp_pct, risk_per_trade_pct=cfg.longterm_risk_pct)


def is_longterm(cfg, symbol: str, dyn) -> bool:
    mode = getattr(cfg, "longterm_mode", "auto")
    if mode == "never":
        return False
    if getattr(cfg, "strategy_mode", "kurzfrist") == "langfrist":
        return True                                   # Langfrist-Strategie: ALLE Positionen nur über den weiten Notfall-Stop
    if mode == "always" or symbol[:-4] in getattr(cfg, "longterm_assets", []) or symbol in getattr(cfg, "longterm_assets", []):
        return True
    return fee_gate_active(cfg, dyn)


def effective_cfg(df, cfg, symbol: str):
    """(Konfiguration für Stops/Ziele dieses Coins, Langfrist-Modus?)"""
    dyn = dynamic_cfg(df, cfg)
    lt = is_longterm(cfg, symbol, dyn)
    return (longterm_cfg(cfg, dyn) if lt else dyn), lt
