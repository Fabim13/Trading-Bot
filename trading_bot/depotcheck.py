"""Depot-Check: eine Ampel in einfachen Sätzen für dein Depot als Ganzes (Streuung, Konzentration, kleine Coins, Verlustpositionen, Steuer-Termine).
Beschreibend – keine Anlageberatung und keine Prognose."""
from .portfolio import portfolio_risk

DAY = 86_400_000


def check(advices, coininfo: dict | None, eur_rate: float | None, budget_eur: float, now_ms: int) -> list:
    """[(Stufe 'ok'|'warn'|'bad'|'info', Titel, Satz)] – leer, wenn es keine Positionen gibt."""
    if not advices:
        return []
    out = []
    pr = portfolio_risk(advices)
    if pr is None:
        return []
    n = len(pr.shares)
    top_name, top = pr.shares[0]
    # Streuung / Konzentration
    if n == 1:
        out.append(("bad", "Keine Streuung", f"Dein ganzes Depot steckt in einem Coin ({top_name}). Fällt er stark, trifft dich das voll."))
    elif top > 70:
        out.append(("bad", "Sehr stark konzentriert", f"{top_name} macht {top:.0f} % deines Depots aus – ein Absturz dieses Coins würde dich stark treffen."))
    elif top > 50:
        out.append(("warn", "Stark konzentriert", f"{top_name} macht {top:.0f} % deines Depots aus. Mehr Streuung senkt das Risiko eines einzelnen Absturzes."))
    elif n >= 3:
        out.append(("ok", "Gute Streuung", f"Dein Depot verteilt sich auf {n} Coins, der größte ({top_name}) macht {top:.0f} % aus."))
    else:
        out.append(("info", "Wenig Streuung", f"Nur {n} Coins – mit 3 bis 5 Coins wäre das Risiko eines einzelnen Absturzes geringer."))
    # Große vs. kleine Coins (Marktrang aus dem Steckbrief)
    ci = coininfo or {}
    value = {a.symbol[:-4]: a.qty * a.price for a in advices}
    total = sum(value.values()) or 1.0
    small = sum(v for b, v in value.items() if ci.get(b) and ci[b].rank and ci[b].rank > 100)
    big = sum(v for b, v in value.items() if b in ("BTC", "ETH"))
    if small / total > 0.30:
        out.append(("warn", "Viele kleine Coins", f"{small / total * 100:.0f} % deines Depots liegen in Coins außerhalb der Top 100 nach Marktwert – sie schwanken meist stärker und sind schwerer zu verkaufen."))
    if big / total < 0.20 and n >= 1:
        out.append(("info", "Wenig Bitcoin/Ethereum", f"Nur {big / total * 100:.0f} % liegen in Bitcoin und Ethereum. Andere Coins schwanken meist stärker."))
    # Verwässerung
    dil = [b for b, v in value.items() if ci.get(b) and ci[b].float_pct is not None and ci[b].float_pct < 50 and v / total > 0.15]
    if dil:
        out.append(("warn", "Viele Coins noch nicht im Umlauf", f"Bei {', '.join(dil)} ist erst weniger als die Hälfte der Gesamtmenge im Umlauf – weitere Coins können noch auf den Markt kommen."))
    # Gesamtrisiko bei allen Stops
    if budget_eur and eur_rate:
        loss_eur = pr.stop_loss / eur_rate
        if loss_eur / budget_eur > 0.10:
            out.append(("warn", "Hohes Risiko bei den Notfall-Stops", f"Lösen alle Notfall-Stops aus, verlierst du ca. {loss_eur:,.0f} € – das sind {loss_eur / budget_eur * 100:.0f} % deines Budgets."))
    # Verlustpositionen
    bad = [a.symbol[:-4] for a in advices if a.pnl_pct <= -30]
    if bad:
        out.append(("warn", "Positionen mit großem Minus", f"{', '.join(bad)} liegen mehr als 30 % unter deinem Einstieg. Prüfe, ob der Coin noch zu deinem Plan passt (das Programm verkauft nur an der Notfall-Grenze)."))
    # Steuer-Termine
    for a in advices:
        t = getattr(a, "tax", None)
        if t and t.young_qty > 0 and t.next_free_ts and 0 < t.next_free_ts - now_ms <= 45 * DAY:
            d = int((t.next_free_ts - now_ms) / DAY) + 1
            out.append(("info", "Bald steuerfrei", f"{a.symbol[:-4]}: Ein Teil wird in {d} Tagen steuerfrei (Haltefrist von einem Jahr). Verkaufst du vorher, kann der Gewinn steuerpflichtig sein."))
    if not [o for o in out if o[0] in ("warn", "bad")]:
        out.append(("ok", "Keine auffälligen Risiken", "Bei den geprüften Punkten (Streuung, Konzentration, Verluste) fällt nichts Besonderes auf. Das ist keine Garantie."))
    order = {"bad": 0, "warn": 1, "info": 2, "ok": 3}
    return sorted(out, key=lambda x: order[x[0]])
