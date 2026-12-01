"""Probelauf der Schutzaufträge: Für jede Position wird der geplante Schutzauftrag (Verlustgrenze + Gewinnziel) bei Binance NUR GEPRÜFT,
nicht aufgegeben (Test-Schnittstelle). So siehst du vor dem Scharfschalten des Wächters, ob Binance die Aufträge annehmen würde."""
import re

from .client import BinanceError


def explain(e) -> str:
    t = str(e)
    if "-2015" in t or "-2014" in t:
        return "Der API-Schlüssel darf keine Aufträge prüfen: Es fehlt das Recht „Spot-Handel“ (oder IP-Beschränkung/Secret falsch). Ohne dieses Recht kann der Wächter nicht schützen."
    if "NOTIONAL" in t or "MIN_NOTIONAL" in t:
        return "Der Wert der Position ist zu klein für einen Schutzauftrag (unter dem Mindestwert von Binance)."
    if "LOT_SIZE" in t:
        return "Die Menge passt nicht zu den Mengenregeln dieses Coins bei Binance."
    if "PRICE_FILTER" in t:
        return "Der geplante Preis passt nicht zu den Preisregeln dieses Coins bei Binance."
    if "PERCENT_PRICE" in t:
        return "Der geplante Preis liegt zu weit vom aktuellen Kurs entfernt (Preisregel von Binance)."
    if "-2010" in t or "insufficient" in t.lower():
        return "Es ist nicht genug des Coins frei im Spot-Wallet (evtl. in Earn/Funding oder in einer anderen Order gebunden)."
    if "-1013" in t:
        return "Binance lehnt den Auftrag wegen einer Handelsregel ab."
    m = re.search(r'"msg":"([^"]+)"', t)
    return (m.group(1) if m else t)[:160]


def run(cfg, client, advices, holdings: dict | None = None) -> list:
    """[(Coin, Stufe, Text)] – Stufen ok/warn/fail."""
    out = []
    if not advices:
        return [("Positionen", "warn", "Keine Positionen gefunden – es gibt nichts zu schützen. Prüfe unter Einstellungen → „Alles prüfen“, ob dein Konto gelesen wird.")]
    for a in advices:
        coin = a.symbol[:-4]
        try:
            h = (holdings or {}).get(a.symbol, {})
            spot = h.get("spot_qty", a.qty)
            if spot < a.qty * 0.99:
                out.append((coin, "warn", "Ein Teil liegt nicht im Spot-Wallet (Earn/Funding). Für den Schutz erst ins Spot-Wallet übertragen."))
            qty = client.round_qty(a.symbol, spot)
            if qty <= 0:
                out.append((coin, "warn", "Im Spot-Wallet ist nichts (oder zu wenig) vorhanden – kein Schutzauftrag möglich."))
                continue
            if qty * a.price < client.min_notional(a.symbol):
                out.append((coin, "warn", f"Zu klein für einen Schutzauftrag: Wert {qty * a.price:.2f} USDT, Binance verlangt mindestens {client.min_notional(a.symbol):.0f} USDT. Der Wächter überspringt diese Position."))
                continue
            if not a.stop or a.stop >= a.price:
                out.append((coin, "warn", "Der Kurs liegt schon auf oder unter der Verlustgrenze – ein Schutzauftrag ist nicht mehr möglich. Entscheide selbst, ob du verkaufst."))
                continue
            client.test_protection(a.symbol, qty, max(a.tp, a.price * 1.005), a.stop)
            out.append((coin, "ok", f"Schutzauftrag wäre gültig: Verlustgrenze {a.stop:.8g}, Gewinnziel {max(a.tp, a.price * 1.005):.8g}, Menge {qty:g}. (Nur geprüft, nichts aufgegeben.)"))
        except BinanceError as e:
            out.append((coin, "fail", explain(e)))
        except Exception as e:
            out.append((coin, "warn", f"Konnte nicht geprüft werden: {str(e)[:120]}"))
    return out


def summary(results: list) -> str:
    bad = sum(1 for r in results if r[1] == "fail")
    warn = sum(1 for r in results if r[1] == "warn")
    if bad:
        return f"{bad} Position(en) würden bei Binance abgelehnt – der Wächter kann sie so nicht schützen."
    if warn:
        return f"Schutz möglich, aber bei {warn} Position(en) gibt es Einschränkungen."
    return "Für alle Positionen wäre der Schutzauftrag gültig."
