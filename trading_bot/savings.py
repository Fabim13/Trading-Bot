"""Sparplan-Erinnerung: Du legst Betrag und Rhythmus fest (z. B. 50 € monatlich). Wenn der Tag gekommen ist, erinnert dich das Programm und
nennt den passenden Coin. Gekauft wird weiterhin von dir (Apple Pay); mit „Erledigt“ startet der nächste Zeitraum."""
import json
import os

DAY = 86_400_000
INTERVALS = {"wöchentlich": 7, "alle 2 Wochen": 14, "monatlich": 30}


def _load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path: str, d: dict) -> None:
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, path)
    except OSError:
        pass


def status(on: bool, eur: float, days: int, path: str, now_ms: int) -> dict | None:
    """None = Sparplan aus. Sonst {due, next_ts, eur, days, first}."""
    if not on:
        return None
    st = _load(path)
    last = st.get("last_done")
    nxt = (last + days * DAY) if last else now_ms
    snooze = st.get("snooze_until", 0)
    due = now_ms >= nxt and now_ms >= snooze
    return {"due": due, "next_ts": max(nxt, snooze) if not due else nxt, "eur": eur, "days": days, "first": last is None}


def mark_done(path: str, now_ms: int) -> None:
    st = _load(path)
    st.update(last_done=int(now_ms), snooze_until=0)
    _save(path, st)


def snooze(path: str, now_ms: int, hours: int = 24) -> None:
    st = _load(path)
    st["snooze_until"] = int(now_ms + hours * 3_600_000)
    _save(path, st)
