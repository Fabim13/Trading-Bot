"""Welche Coins werden geprüft? Automatisch die liquidesten USDT-Paare von Binance (statt nur BTC/ETH)."""
from .holdings import STABLES

# Hebel-/Sondertoken und ähnliches, die für diese Strategie ungeeignet sind
EXCLUDE_BASES = {"BULL", "BEAR", "WBTC", "WBETH", "BETH", "BNSOL", "USD1", "EUR", "EURI", "AEUR", "PAXG", "XAUT"}


def stable_like(t: dict) -> bool:
    """Erkennt Dollar-gebundene Coins (auch unbekannte): Kurs ≈ 1 USDT und fast keine Tagesschwankung."""
    p = t.get("price") or 0
    if not 0.97 <= p <= 1.03:
        return False
    hi, lo = t.get("high"), t.get("low")
    rng = ((hi - lo) / p) if (hi and lo) else abs(t.get("change_pct", 0)) / 100
    return rng < 0.012


def build_universe(tickers: list, top_n: int = 30, min_quote_volume: float = 0.0,
                   blacklist=(), always=(), max_price: float = 0.0) -> list:
    """tickers: Liste von {'symbol','quote_volume','price',...}. Gibt Symbole nach 24h-Volumen sortiert zurück.
    max_price > 0: nur Coins, deren Stückpreis (in USDT) höchstens so hoch ist."""
    skip = set(blacklist)
    rows = []
    for t in tickers:
        sym = t["symbol"]
        if not sym.endswith("USDT") or sym in skip:
            continue
        base = sym[:-4]
        if base in STABLES or base in EXCLUDE_BASES or base.endswith(("UP", "DOWN")) and len(base) > 6:
            continue
        if t.get("quote_volume", 0) < min_quote_volume or stable_like(t):
            continue
        if max_price and t.get("price") and t["price"] > max_price:
            continue
        rows.append((t["quote_volume"], sym))
    rows.sort(reverse=True)
    out = [s for _, s in rows[:top_n]]
    price = {t["symbol"]: t.get("price") for t in tickers}
    for s in always:                       # eigene Pflicht-Coins immer dabei (aber nicht über der Preisgrenze)
        if s not in out and s not in skip and not (max_price and price.get(s) and price[s] > max_price):
            out.append(s)
    return out


# Wird nur genutzt, wenn Binances Gesamtliste nicht geladen werden kann (damit nicht nur 5 Coins geprüft werden)
FALLBACK_MAJORS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "TRXUSDT", "AVAXUSDT", "LINKUSDT",
                   "DOTUSDT", "LTCUSDT", "BCHUSDT", "NEARUSDT", "UNIUSDT", "ATOMUSDT", "ETCUSDT", "XLMUSDT", "FILUSDT", "APTUSDT",
                   "ARBUSDT", "OPUSDT", "INJUSDT", "SUIUSDT", "AAVEUSDT"]


def explain_no_buys(overview, top: int = 3) -> list:
    """Häufigste Gründe, warum kein Kaufvorschlag entstand (aus den Hinweisen der geprüften Coins)."""
    import re
    from collections import Counter
    cnt = Counter()
    def label(n: str) -> str:                                    # verständliche Sammelbegriffe statt roher Zahlen
        if n.startswith("Zu wenige positive Anzeichen"):
            return "Zu wenige positive Anzeichen für einen Kauf"
        if n.startswith("Überwiegend negative Anzeichen") or n.startswith("Der Kurs fällt (kurzfristiger"):
            return "Der Kurs des Coins fällt"
        if n.startswith("Der Kurs ist zuletzt stark gestiegen"):
            return "Der Kurs ist zuletzt stark gestiegen – kein Kauf auf dem Höhepunkt"
        return n
    for o in overview:
        o_note = label((getattr(o, "note", "") or "").strip())
        note = re.sub(r"(?<![A-Za-z0-9.])\d+(\.\d+)?(?![A-Za-z0-9])", "#", o_note)   # nur freistehende Zahlen (z. B. „um 12 % gestiegen“), nicht Ziffern in Wörtern
        if note and o.action != "FEHLER":
            cnt[note] += 1
    return [(n.replace("#", "…"), k) for n, k in cnt.most_common(top)]
