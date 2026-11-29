"""Eigene (manuell gekaufte) Positionen. Der Berater kennt sie nur, wenn du sie einträgst."""
import json
import os
import time


def load(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)


def _save(path: str, d: dict):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=2)
    os.replace(tmp, path)


def add(path: str, symbol: str, entry: float, qty: float, ts_ms: int | None = None):
    d = load(path)
    d[symbol.upper()] = {"entry": entry, "qty": qty, "ts": ts_ms or int(time.time() * 1000)}
    _save(path, d)


def remove(path: str, symbol: str) -> dict | None:
    d = load(path)
    h = d.pop(symbol.upper(), None)
    _save(path, d)
    return h
