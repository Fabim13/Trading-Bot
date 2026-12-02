"""Wichtige Ereignisse für das Hinweisfenster: neuer Kaufvorschlag, Verkaufshinweis bei einer Position, neue Delisting-/Gefahren-Warnung.
Jedes Ereignis erscheint nur einmal (bis es verschwindet und neu auftritt)."""


def events(prev_keys: set | None, advices, suggestions, savings_due: dict | None = None):
    """(Liste [(Stufe, Titel, Text)], neue Schlüsselmenge). prev_keys=None = erster Lauf: nur merken, nichts melden."""
    cur, items = set(), []
    for s in suggestions:
        k = f"buy:{s.symbol}"
        cur.add(k)
        if prev_keys is not None and k not in prev_keys:
            how = "Zum Halten" if getattr(s, "horizon", "") == "lang" else "Kurzer Trade" if getattr(s, "horizon", "") == "kurz" else "Kaufvorschlag"
            items.append(("pos", f"Neuer Kaufvorschlag: {s.symbol[:-4]}", f"{how} – ca. {s.eur_amount:.0f} €" if getattr(s, "eur_amount", None) else how))
    for a in advices:
        k = f"sell:{a.symbol}"
        if a.action == "VERKAUFEN":
            cur.add(k)
            if prev_keys is not None and k not in prev_keys:
                items.append(("neg", f"{a.symbol[:-4]}: Verkaufshinweis", (a.note or "")[:140]))
        for n in (a.news or []):
            if n.level == "danger":
                k = f"news:{a.symbol}:{n.title}"
                cur.add(k)
                if prev_keys is not None and k not in prev_keys:
                    items.append(("neg", f"{a.symbol[:-4]}: Warnung", f"{n.text or n.title} ({n.source})"))
    if savings_due and savings_due.get("due"):
        cur.add("savings")
        if prev_keys is not None and "savings" not in prev_keys:
            items.append(("pos", "Sparplan fällig", f"Heute wäre dein Sparplan-Termin ({savings_due['eur']:.0f} €)."))
    return items, cur
