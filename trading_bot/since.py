"""„Seit deinem letzten Besuch“: Der PC läuft nur ab und zu. Beim Start wird der gespeicherte Zustand des letzten Laufs mit dem
heutigen verglichen (Kurse, erreichte Stops, neue Warnungen, neue Vorschläge, verschwundene Positionen)."""
import json
import os
import time


def load(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get("ts") else None
    except (OSError, ValueError):
        return None


def save(path: str, advices, suggestions, now_ms: int | None = None) -> None:
    d = {"ts": int(now_ms or time.time() * 1000),
         "positions": {a.symbol: {"price": a.price, "qty": a.qty, "action": a.action, "stop": a.stop,
                                  "news": [f"{n.source}|{n.title}" for n in (a.news or []) if n.level in ("danger", "warn")]} for a in advices},
         "suggestions": [s.symbol for s in suggestions]}
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, path)
    except OSError:
        pass


def _ago(ms: float) -> str:
    h = ms / 3_600_000
    if h < 48:
        return f"vor {max(1, int(h))} Std."
    return f"vor {int(h / 24)} Tagen"


def summarize(prev: dict | None, advices, suggestions, now_ms: int | None = None, min_hours: float = 1.0, move_pct: float = 3.0):
    """(Titel, [(Stufe, Text)]) – leer, wenn es nichts Neues gibt oder der letzte Lauf < min_hours her ist."""
    now = int(now_ms or time.time() * 1000)
    if not prev or (now - prev["ts"]) < min_hours * 3_600_000:
        return None
    import datetime as _dt
    when = _dt.datetime.fromtimestamp(prev["ts"] / 1000).strftime("%d.%m. %H:%M")
    title = f"Seit deinem letzten Besuch ({when}, {_ago(now - prev['ts'])})"
    pos, lines = prev.get("positions", {}), []
    cur = {a.symbol: a for a in advices}
    for sym, a in cur.items():
        o = pos.get(sym)
        coin = sym[:-4]
        if o is None:
            lines.append(("info", f"{coin}: neu in deinem Bestand"))
            continue
        chg = (a.price / o["price"] - 1) * 100 if o["price"] else 0.0
        if a.stop and a.price <= a.stop:
            lines.append(("neg", f"{coin}: Kurs {a.price:,.6g} liegt auf/unter dem Stop {a.stop:,.6g} – prüfe, ob verkauft wurde"))
        elif abs(chg) >= move_pct:
            lines.append(("pos" if chg > 0 else "neg", f"{coin}: {chg:+.1f} % seit dem letzten Besuch"))
        if a.action == "VERKAUFEN" and o.get("action") != "VERKAUFEN":
            lines.append(("neg", f"{coin}: jetzt Verkaufshinweis – {a.note[:90]}"))
        seen = set(o.get("news", []))
        for n in (a.news or []):
            if n.level in ("danger", "warn") and f"{n.source}|{n.title}" not in seen:
                lines.append(("neg" if n.level == "danger" else "warn", f"{coin}: neue Warnung – {n.text or n.title} ({n.source})"))
        if o["qty"] and a.qty < o["qty"] * 0.95:
            lines.append(("warn", f"{coin}: Menge kleiner als zuvor ({o['qty']:,.6g} → {a.qty:,.6g}) – verkauft/ausgestoppt?"))
    for sym in pos:
        if sym not in cur:
            lines.append(("warn", f"{sym[:-4]}: nicht mehr im Bestand – verkauft, ausgestoppt oder in Earn/Funding verschoben?"))
    new_sug = [s.symbol[:-4] for s in suggestions if s.symbol not in set(prev.get("suggestions", []))]
    if new_sug:
        lines.append(("info", "Neuer Kaufvorschlag: " + ", ".join(new_sug)))
    if cur and pos:
        v_old = sum(o["price"] * o["qty"] for s, o in pos.items() if s in cur)
        v_new = sum(cur[s].price * cur[s].qty for s in pos if s in cur)
        if v_old and abs(v_new / v_old - 1) * 100 >= 0.5:
            lines.insert(0, ("pos" if v_new > v_old else "neg", f"Depotwert (ohne Käufe/Verkäufe): {(v_new / v_old - 1) * 100:+.1f} %"))
    return title, lines
