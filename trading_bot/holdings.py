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


STABLES = {"USDT", "USDC", "FDUSD", "BUSD", "TUSD", "DAI", "USDP"}


def cost_basis(trades: list, base: str):
    """Durchschnittlicher Einkaufspreis aus der Trade-Historie (Gebühren in Basiswährung abgezogen,
    Verkäufe reduzieren zum Durchschnittspreis). Gibt (menge, durchschnittspreis, zeit_letzter_kauf_ms)."""
    qty = cost = 0.0
    last_buy = 0
    for t in sorted(trades, key=lambda x: x["time"]):
        q, price = float(t["qty"]), float(t["price"])
        if t["isBuyer"]:
            if t.get("commissionAsset") == base:
                q -= float(t.get("commission", 0))
            qty += q; cost += q * price; last_buy = t["time"]
        elif qty > 0:
            sold = min(q, qty)
            cost -= cost * sold / qty
            qty -= sold
    return (qty, cost / qty if qty > 1e-12 else 0.0, last_buy)


def from_exchange(client, ignore: set, min_value_usdt: float = 5.0):
    """Liest die Bestände direkt von Binance (read-only Key). Gibt (holdings, guthaben_in_usdt (USDT + EUR), hinweise)."""
    bal, prices, notes, out = client.balances(), client.all_prices(), [], {}
    skip = STABLES | {a.upper() for a in ignore}
    usdt = bal.get("USDT", 0.0) + bal.get("EUR", 0.0) * prices.get("EURUSDT", 0.0)   # kaufbares Guthaben in USDT
    for asset, qty in bal.items():
        if asset in skip:
            continue
        sym = asset + "USDT"
        price = prices.get(sym)
        if not price:
            notes.append(f"{asset}: kein USDT-Handelspaar – übersprungen")
            continue
        if qty * price < min_value_usdt:
            continue                                  # Staub ignorieren
        try:
            q, avg, last_buy = cost_basis(client.my_trades(sym), asset)
        except Exception:
            q, avg, last_buy = 0.0, 0.0, 0
        if avg <= 0 or q <= 0:
            avg, last_buy = price, int(time.time() * 1000)
            notes.append(f"{asset}: Einkaufspreis unbekannt (z. B. Einzahlung/Earn) – aktueller Kurs als Einstieg angenommen")
        out[sym] = {"entry": avg, "qty": qty, "ts": last_buy, "source": "binance"}
    return out, usdt, notes
