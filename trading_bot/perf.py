"""Depotverlauf und Vergleich mit „nur Bitcoin“: Bei jedem Lauf wird der Stand (Positionen, Kurse) gespeichert. Daraus entsteht ein Index,
der Käufe und Verkäufe herausrechnet (nur Kursveränderungen der gehaltenen Mengen zählen) – so lässt er sich fair mit Bitcoin vergleichen.
Es sind nur die Läufe bekannt, bei denen das Programm geöffnet war; dazwischen wird linear verbunden. Keine Prognose."""
import json
import os

DAY = 86_400_000


def _load(path: str) -> list:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d.get("points", []) if isinstance(d, dict) else []
    except (OSError, ValueError):
        return []


def record(path: str, advices, btc_usdt: float | None, eur_rate: float | None, now_ms: int, min_gap_h: float = 20.0) -> bool:
    """Speichert einen Punkt (höchstens einen je ~20 Stunden). True = gespeichert."""
    if not advices or not btc_usdt or not eur_rate:
        return False
    pts = _load(path)
    if pts and now_ms - pts[-1]["t"] < min_gap_h * 3_600_000:
        return False
    h = {a.symbol: [float(a.qty), float(a.price)] for a in advices}
    pts.append({"t": int(now_ms), "v": sum(q * p for q, p in h.values()) / eur_rate, "b": float(btc_usdt), "h": h})
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"points": pts[-800:]}, f)
        os.replace(tmp, path)
    except OSError:
        return False
    return True


def index_series(points: list) -> list:
    """[(Zeit ms, Depot-Index, Bitcoin-Index)] – beide beginnen bei 100. Der Depot-Index zählt nur Kursveränderungen der zuvor gehaltenen Mengen."""
    if len(points) < 2:
        return []
    out, idx = [(points[0]["t"], 100.0, 100.0)], 100.0
    for a, b in zip(points, points[1:]):
        gain = sum(q * (b["h"][s][1] - p) for s, (q, p) in a["h"].items() if s in b["h"])      # Mengen des alten Punkts, neue Kurse (nur gemeinsame Coins)
        base = sum(q * p for s, (q, p) in a["h"].items() if s in b["h"])
        idx *= 1 + (gain / base if base > 0 else 0.0)
        out.append((b["t"], idx, 100.0 * b["b"] / points[0]["b"]))
    return out


def summary(path: str, now_ms: int, windows=(7, 30, 90, 365)) -> dict | None:
    pts = _load(path)
    ser = index_series(pts)
    if len(ser) < 2 or (ser[-1][0] - ser[0][0]) < 0.9 * DAY:
        return None
    periods = []
    for w in windows:
        target = ser[-1][0] - w * DAY
        ref = min(ser[:-1], key=lambda s: abs(s[0] - target))                                # Punkt, der dem Zeitraum am nächsten liegt (der PC läuft nicht täglich)
        if abs(ref[0] - target) <= (0.5 * w + 1) * DAY:
            periods.append((w, (ser[-1][0] - ref[0]) / DAY, (ser[-1][1] / ref[1] - 1) * 100, (ser[-1][2] / ref[2] - 1) * 100))
    return {"series": ser, "since": ser[0][0], "depot": ser[-1][1] - 100.0, "btc": ser[-1][2] - 100.0, "periods": periods,
            "value_eur": pts[-1]["v"], "n": len(pts)}
