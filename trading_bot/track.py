"""Vorschlags-Bilanz: Jeder Kaufvorschlag wird protokolliert und später automatisch bewertet
(Ziel oder Stop zuerst erreicht? Pessimistisch: bei Gleichzeitigkeit gewinnt der Stop), abzüglich Gebühren.
So entsteht aus ECHTEN Marktdaten eine ehrliche Trefferquote – unabhängig von Backtests. Es werden keine Orders gesendet."""
import json
import logging
import os

from .logutil import warn_once

log = logging.getLogger("track")

INTERVAL_MS = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}
DEDUPE_MS = 24 * 3_600_000          # derselbe Coin wird höchstens einmal pro 24 h neu erfasst


def interval_ms(iv: str) -> int:
    return int(iv[:-1]) * INTERVAL_MS[iv[-1]]


def _load(path: str) -> list:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _save(path: str, rows: list) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows[-500:], f, indent=1)            # nur die letzten 500 behalten
    os.replace(tmp, path)


def record(path: str, sug, now_ms: int, fee_roundtrip_pct: float, interval: str, horizon_bars: int, long_horizon_days: int = 30) -> bool:
    # Langfrist-Vorschläge werden mit Tageskerzen über long_horizon_days bewertet (der Aufrufer übergibt dafür interval="1d")
    """Erfasst einen Vorschlag (außer es gibt für den Coin schon einen offenen/frischen Eintrag). True = neu erfasst."""
    rows = _load(path)
    for r in rows:
        if r["symbol"] == sug.symbol and (r["status"] == "open" or now_ms - r["ts"] < DEDUPE_MS):
            return False
    ms = interval_ms(interval)
    bars = int(long_horizon_days * 86_400_000 / ms) if sug.long_term_only else int(horizon_bars)
    rows.append({"symbol": sug.symbol, "ts": int(now_ms), "price": float(sug.price), "stop": float(sug.stop), "tp": float(sug.tp),
                 "long_term": bool(sug.long_term_only), "fee_pct": float(fee_roundtrip_pct), "interval": interval,
                 "bars": bars, "status": "open", "ret_pct": None, "closed_ts": None})
    _save(path, rows)
    return True


def _judge(r: dict, candles) -> None:
    """Bewertet einen offenen Eintrag anhand der Kerzen NACH dem Vorschlag (aufsteigend: (open_time, high, low, close))."""
    n = 0
    for ot, high, low, close in candles:
        if ot <= r["ts"]:
            continue
        n += 1
        if low <= r["stop"]:                                           # pessimistisch: Stop zuerst
            r.update(status="stop", ret_pct=(r["stop"] / r["price"] - 1) * 100 - r["fee_pct"], closed_ts=ot)
            return
        if high >= r["tp"]:
            r.update(status="ziel", ret_pct=(r["tp"] / r["price"] - 1) * 100 - r["fee_pct"], closed_ts=ot)
            return
        if n >= r["bars"]:
            r.update(status="abgelaufen", ret_pct=(close / r["price"] - 1) * 100 - r["fee_pct"], closed_ts=ot)
            return


def evaluate_open(path: str, fetch, now_ms: int) -> int:
    """Bewertet alle offenen Einträge. `fetch(symbol, interval, limit)` liefert ein DataFrame mit open_time/high/low/close."""
    rows, changed = _load(path), 0
    for r in rows:
        if r["status"] != "open":
            continue
        try:
            need = int((now_ms - r["ts"]) / interval_ms(r["interval"])) + 3
            df = fetch(r["symbol"], r["interval"], max(5, min(1000, need)))
            candles = list(zip(df["open_time"], df["high"], df["low"], df["close"]))
        except Exception:
            continue                                                    # nächster Lauf versucht es erneut
        before = r["status"]
        _judge(r, [(int(a), float(b), float(c), float(d)) for a, b, c, d in candles])
        changed += r["status"] != before
        if r["status"] != "open" and r.get("long_term") and r.get("btc_ret_pct") is None and r["symbol"] != "BTCUSDT":
            try:                                                        # Vergleich: dasselbe Zeitfenster bei Bitcoin (gleiche Gebühr)
                bd = fetch("BTCUSDT", r["interval"], max(5, min(1000, need)))
                if "open" in bd:
                    bc = [(int(a), float(o), float(c)) for a, o, c in zip(bd["open_time"], bd["open"], bd["close"])]
                    start = next((o for ot, o, c in bc if ot > r["ts"]), None)
                    end = next((c for ot, o, c in bc if ot == r["closed_ts"]), None)
                    if start and end:
                        r["btc_ret_pct"] = (end / start - 1) * 100 - r["fee_pct"]
                        changed += 1
            except Exception as e:
                warn_once(log, "track-btc", "Bitcoin-Vergleich für die Langfrist-Bilanz nicht möglich: %s", str(e)[:80])
    if changed:
        _save(path, rows)
    return changed


def summary(path: str, short_only: bool = True, recent: int = 8) -> dict:
    rows = _load(path)
    pool = [r for r in rows if not (short_only and r["long_term"])]
    closed = [r for r in pool if r["status"] != "open"]
    wins = [r for r in closed if r["ret_pct"] is not None and r["ret_pct"] > 0]
    rets = [r["ret_pct"] for r in closed if r["ret_pct"] is not None]
    lrows = [r for r in rows if r["long_term"]]
    lclosed = [r for r in lrows if r["status"] != "open" and r["ret_pct"] is not None]
    lb = [r for r in lclosed if r.get("btc_ret_pct") is not None]
    long = {"n_total": len(lrows), "n_closed": len(lclosed), "n_open": sum(1 for r in lrows if r["status"] == "open"),
            "avg_ret": (sum(r["ret_pct"] for r in lclosed) / len(lclosed)) if lclosed else None,
            "n_vs_btc": len(lb), "avg_btc": (sum(r["btc_ret_pct"] for r in lb) / len(lb)) if lb else None,
            "beat_btc": sum(1 for r in lb if r["ret_pct"] > r["btc_ret_pct"])}
    return {"long": long, "n_short": sum(1 for r in rows if not r["long_term"]), "n_total": len(rows), "n_closed": len(closed), "n_open": sum(1 for r in pool if r["status"] == "open"),
            "wins": len(wins), "hit_rate": (len(wins) / len(closed)) if closed else None,
            "avg_ret": (sum(rets) / len(rets)) if rets else None,
            "targets": sum(1 for r in closed if r["status"] == "ziel"), "stops": sum(1 for r in closed if r["status"] == "stop"),
            "recent": sorted([r for r in rows if r["status"] != "open"], key=lambda r: -(r["closed_ts"] or 0))[:recent]}
