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


STABLES = {"USDT", "USDC", "FDUSD", "BUSD", "TUSD", "DAI", "USDP", "RLUSD", "USD1", "USDE", "USDS", "USDG", "PYUSD", "XUSD", "UST", "FRAX", "U"}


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


STATUS_TEXT = {
    "ok": "wird überwacht",
    "stable": "Stablecoin (Guthaben, keine Position)",
    "ignored": "ignoriert (Einstellung „Nie anfassen“)",
    "dust": "Staub – unter dem Mindestwert",
    "nopair": "kein USDT-Handelspaar bei Binance",
}


def account_rows(client, ignore: set, min_value_usdt: float = 5.0):
    """Liest ALLE Bestände (Spot, Earn-Token `LD…`, Funding-Wallet) und ordnet jedem einen Status zu – so ist
    nachvollziehbar, warum ein Coin angezeigt oder übersprungen wird. Gibt (zeilen, preise, guthaben_in_usdt)."""
    bal, prices = client.balances(), client.all_prices()
    funding = {}
    try:
        funding = client.funding_balances()          # Funding-Wallet (z. B. P2P/Pay) – optional, Fehler werden ignoriert
    except Exception:
        funding = {}
    parts: dict = {}
    for asset, qty in bal.items():
        base, kind = asset, "spot"
        if asset + "USDT" not in prices and asset.startswith("LD") and asset[2:] + "USDT" in prices:
            base, kind = asset[2:], "earn"           # Binance Earn (flexibel): LDXRP = XRP im Earn-Produkt
        parts.setdefault(base, {"spot": 0.0, "earn": 0.0, "funding": 0.0})[kind] += qty
    for asset, qty in funding.items():
        parts.setdefault(asset, {"spot": 0.0, "earn": 0.0, "funding": 0.0})["funding"] += qty
    skip = {a.upper() for a in ignore}
    rows = []
    for asset, p in parts.items():
        qty = sum(p.values())
        price = prices.get(asset + "USDT")
        value = qty * price if price else 0.0
        if asset in STABLES or asset == "EUR":
            status = "stable"
        elif asset in skip:
            status = "ignored"
        elif not price:
            status = "nopair"
        elif value < min_value_usdt:
            status = "dust"
        else:
            status = "ok"
        rows.append({"asset": asset, "qty": qty, "spot": p["spot"], "earn": p["earn"], "funding": p["funding"],
                     "value_usdt": value, "status": status})
    cash = bal.get("USDT", 0.0) + bal.get("EUR", 0.0) * prices.get("EURUSDT", 0.0) + funding.get("EUR", 0.0) * prices.get("EURUSDT", 0.0)
    return sorted(rows, key=lambda r: -r["value_usdt"]), prices, cash


def _override_path(holdings_file: str) -> str:
    return os.path.join(os.path.dirname(holdings_file) or ".", "entry_overrides.json")


def overrides(holdings_file: str) -> dict:
    """Von dir korrigierte Einstiegspreise (z. B. bei Convert-/Apple-Pay-Käufen, die in der Trade-Historie fehlen)."""
    return load(_override_path(holdings_file))


def set_override(holdings_file: str, symbol: str, price: float | None):
    d = overrides(holdings_file)
    if price is None:
        d.pop(symbol.upper(), None)
    else:
        d[symbol.upper()] = float(price)
    _save(_override_path(holdings_file), d)


def from_exchange(client, ignore: set, min_value_usdt: float = 5.0, rows_out: list | None = None, entry_overrides: dict | None = None):
    """Liest die Bestände direkt von Binance (read-only Key). Gibt (holdings, guthaben_in_usdt (USDT + EUR), hinweise)."""
    rows, prices, usdt = account_rows(client, ignore, min_value_usdt)
    if rows_out is not None:
        rows_out[:] = rows
    notes, out = [], {}
    for r in rows:
        if r["status"] == "nopair":
            notes.append(f"{r['asset']}: kein USDT-Handelspaar – übersprungen")
        if r["status"] != "ok":
            continue
        asset, sym = r["asset"], r["asset"] + "USDT"
        price = prices[sym]
        try:
            q, avg, last_buy = cost_basis(client.my_trades(sym), asset)
        except Exception:
            q, avg, last_buy = 0.0, 0.0, 0
        if entry_overrides and sym in entry_overrides:
            avg = entry_overrides[sym]                                   # von dir eingetragen -> hat Vorrang
            last_buy = last_buy or int(time.time() * 1000)
        elif avg <= 0 or q <= 0:
            avg, last_buy = price, int(time.time() * 1000)
            notes.append(f"{asset}: Einkaufspreis unbekannt (Convert-/Apple-Pay-Käufe fehlen in der Trade-Historie) – aktueller Kurs als Einstieg angenommen. Du kannst ihn unter Positionen korrigieren.")
        if r["earn"] > 0 or r["funding"] > 0:
            where = ", ".join(x for x, v in (("Earn", r["earn"]), ("Funding-Wallet", r["funding"])) if v > 0)
            notes.append(f"{asset}: Teil des Bestands liegt in {where} – für Stop/Verkauf ins Spot-Wallet übertragen")
        out[sym] = {"entry": avg, "qty": r["qty"], "spot_qty": r["spot"], "ts": last_buy, "source": "binance"}
    return out, usdt, notes
