"""Ratenplan, der sich merkt: Bei einem Langfrist-Vorschlag mit mehreren Raten wird ein Plan angelegt. Käufe erkennt das Programm
am Zuwachs der Menge im Konto (nicht an Zusagen). Zeigt „Rate x von n“ und wann die nächste Rate fällig ist. Es wird nie gekauft."""
import json
import os
from dataclasses import dataclass

DAY = 86_400_000


@dataclass
class PlanStatus:
    done: int
    n: int
    next_ts: int | None        # ab wann die nächste Rate sinnvoll ist
    inst_eur: float
    due: bool
    finished: bool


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
            json.dump(d, f, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


def update(path: str, advices, suggestions, now_ms: int, gap_days: int = 7, min_value_usdt: float = 4.0) -> dict:
    """Aktualisiert die Pläne und gibt {Symbol: PlanStatus} für gehaltene Coins mit Plan zurück."""
    plans = _load(path)
    held = {a.symbol: a for a in advices}
    for s in suggestions:                                            # neuer Plan bei Vorschlag mit mehreren Raten
        if getattr(s, "instalments", 0) > 1 and s.symbol not in plans:
            plans[s.symbol] = {"n": int(s.instalments), "inst_eur": float(s.instalment_eur), "created": now_ms,
                               "qty_last": held[s.symbol].qty if s.symbol in held else 0.0, "bought": []}
    out = {}
    for sym in list(plans):
        p, a = plans[sym], held.get(sym)
        q = a.qty if a else 0.0
        if a and q > p["qty_last"] * 1.02 and (q - p["qty_last"]) * a.price >= min_value_usdt:
            p["bought"].append(now_ms)                               # Kauf erkannt (Menge gewachsen)
            p["qty_last"] = q
        elif q < p["qty_last"]:
            p["qty_last"] = q                                        # teilweise verkauft -> neue Basis
        done = len(p["bought"])
        finished = done >= p["n"]
        stale = (not done and now_ms - p["created"] > 30 * DAY and sym not in {s.symbol for s in suggestions}) or \
                (finished and now_ms - p["bought"][-1] > 30 * DAY)
        if stale:
            del plans[sym]
            continue
        if a and done:
            nxt = None if finished else p["bought"][-1] + gap_days * DAY
            out[sym] = PlanStatus(done, p["n"], nxt, p["inst_eur"], bool(nxt and now_ms >= nxt), finished)
    _save(path, plans)
    return out


def describe(st: PlanStatus, now_ms: int):
    """(Text, Stufe 'ok'|'due'|'wait')"""
    import datetime as _dt
    if st.finished:
        return f"Ratenplan abgeschlossen ({st.done} von {st.n})", "ok"
    if st.due:
        return f"Rate {st.done + 1} von {st.n} jetzt fällig (ca. {st.inst_eur:.0f} €) – {st.done} gekauft", "due"
    return (f"{st.done} von {st.n} Raten gekauft – nächste ab {_dt.datetime.fromtimestamp(st.next_ts / 1000).strftime('%d.%m.%Y')} (ca. {st.inst_eur:.0f} €)", "wait")
