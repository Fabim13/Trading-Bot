"""Einheitliche Zahlenformate: Kurse mit genug Stellen auch bei Kleinstpreisen (PEPE 0.00000374), Mengen ohne Exponentialschreibweise."""
import math


def price(p) -> str:
    p = float(p or 0)
    if p >= 1000:
        return f"{p:,.2f}"
    if p >= 1:
        return f"{p:,.4f}"
    if not p:
        return "0"
    dec = max(4, 3 - int(math.floor(math.log10(abs(p)))))             # mind. 4 wertige Stellen
    return f"{p:.{dec}f}".rstrip("0").rstrip(".")


def qty(q) -> str:
    q = float(q or 0)
    if abs(q) >= 1000:
        return f"{q:,.0f}"
    if abs(q) >= 1:
        return f"{q:,.4f}".rstrip("0").rstrip(".")
    return price(q) if q else "0"
