"""Export deiner Käufe und Verkäufe als CSV (z. B. als Grundlage für die Steuererklärung, Anlage SO). Nur Lesen.
Quellen: Spot-Trades (USDT-/EUR-/USDC-/FDUSD-Paare der angegebenen Coins), Karten-/Apple-Pay-Käufe, Convert."""
import csv
import datetime as _dt

from .holdings import purchase_history

HEADER = ["Datum", "Coin", "Art", "Menge", "Preis", "Währung", "Wert", "Gebühr", "Gebühr-Währung", "Quelle"]


def collect(client, bases, now_ms: int | None = None) -> list:
    rows = []
    for base in sorted(set(bases)):
        for quote in ("USDT", "EUR", "USDC", "FDUSD"):
            try:
                trades = client.my_trades(base + quote)
            except Exception:
                continue                                                  # Paar existiert nicht / keine Trades
            for t in trades:
                q, p = float(t["qty"]), float(t["price"])
                rows.append({"ts": int(t["time"]), "coin": base, "side": "Kauf" if t["isBuyer"] else "Verkauf", "qty": q, "price": p, "cur": quote,
                             "value": q * p, "fee": float(t.get("commission", 0) or 0), "fee_cur": t.get("commissionAsset", ""), "src": "Spot-Handel"})
    hist = purchase_history(client, now_ms)
    for p in hist.get("fiat", []):
        try:
            if str(p.get("status", "")).lower() != "completed":
                continue
            got, src = float(p["obtainAmount"]), float(p["sourceAmount"])
            rows.append({"ts": int(p.get("createTime", 0)), "coin": p["cryptoCurrency"], "side": "Kauf", "qty": got, "price": src / got if got else 0.0,
                         "cur": p.get("fiatCurrency", ""), "value": src, "fee": float(p.get("totalFee", 0) or 0), "fee_cur": p.get("fiatCurrency", ""),
                         "src": "Karte/Apple Pay"})
        except (TypeError, ValueError, KeyError):
            continue
    for t in hist.get("convert", []):
        try:
            if str(t.get("orderStatus", "")).upper() != "SUCCESS":
                continue
            fa, ta, fm, tm = t["fromAsset"], t["toAsset"], float(t["fromAmount"]), float(t["toAmount"])
            ts = int(t.get("createTime", 0))
            rows.append({"ts": ts, "coin": ta, "side": "Kauf (Convert)", "qty": tm, "price": fm / tm if tm else 0.0, "cur": fa, "value": fm, "fee": 0.0, "fee_cur": "", "src": "Convert"})
            rows.append({"ts": ts, "coin": fa, "side": "Verkauf (Convert)", "qty": fm, "price": tm / fm if fm else 0.0, "cur": ta, "value": tm, "fee": 0.0, "fee_cur": "", "src": "Convert"})
        except (TypeError, ValueError, KeyError):
            continue
    rows.sort(key=lambda r: r["ts"])
    return rows


def _num(x: float) -> str:
    s = f"{x:.10f}".rstrip("0").rstrip(".")
    return (s or "0").replace(".", ",")                                    # deutsches Zahlenformat für Excel


def write_csv(path: str, rows: list) -> int:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:            # UTF-8 mit BOM, Semikolon: öffnet in deutschem Excel direkt
        w = csv.writer(f, delimiter=";")
        w.writerow(HEADER)
        for r in rows:
            w.writerow([_dt.datetime.fromtimestamp(r["ts"] / 1000).strftime("%d.%m.%Y %H:%M:%S"), r["coin"], r["side"], _num(r["qty"]), _num(r["price"]),
                        r["cur"], _num(r["value"]), _num(r["fee"]), r["fee_cur"], r["src"]])
    return len(rows)
