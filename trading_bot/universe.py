"""Welche Coins werden geprüft? Automatisch die liquidesten USDT-Paare von Binance (statt nur BTC/ETH)."""
from .holdings import STABLES

# Hebel-/Sondertoken und ähnliches, die für diese Strategie ungeeignet sind
EXCLUDE_BASES = {"BULL", "BEAR", "WBTC", "WBETH", "BETH", "BNSOL", "USD1", "EUR", "EURI", "AEUR", "PAXG", "XAUT"}


def build_universe(tickers: list, top_n: int = 30, min_quote_volume: float = 0.0,
                   blacklist=(), always=()) -> list:
    """tickers: Liste von {'symbol','quote_volume',...}. Gibt Symbole nach 24h-Volumen sortiert zurück."""
    skip = set(blacklist)
    rows = []
    for t in tickers:
        sym = t["symbol"]
        if not sym.endswith("USDT") or sym in skip:
            continue
        base = sym[:-4]
        if base in STABLES or base in EXCLUDE_BASES or base.endswith(("UP", "DOWN")) and len(base) > 6:
            continue
        if t.get("quote_volume", 0) < min_quote_volume:
            continue
        rows.append((t["quote_volume"], sym))
    rows.sort(reverse=True)
    out = [s for _, s in rows[:top_n]]
    for s in always:                       # eigene Pflicht-Coins immer dabei
        if s not in out and s not in skip:
            out.append(s)
    return out
