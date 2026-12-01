"""„Erste Schritte“: eine kurze Checkliste, bis alles Wichtige eingerichtet ist (reihenfolge = empfohlene Reihenfolge)."""


def steps(settings: dict, cfg) -> list:
    """[(Schlüssel, erledigt, Titel, Hinweis, Pflicht)]"""
    return [
        ("key", bool(cfg.api_key), "Binance-API-Schlüssel eintragen (nur „Lesen“)", "Einstellungen → Binance-Zugang. Damit kennt das Programm deine Coins und Kaufpreise. Ohne Schlüssel sind nur Kaufvorschläge möglich.", True),
        ("selfcheck", bool(settings.get("selfcheck_done")), "„Alles prüfen“ ausführen", "Einstellungen → „Alles prüfen …“ zeigt, ob Konto, Kaufverlauf, Nachrichten und Co. bei dir funktionieren.", True),
        ("probe", bool(settings.get("probe_done")), "Schutzaufträge prüfen lassen", "Einstellungen → Wächter → „Schutzaufträge prüfen“. Braucht das Recht „Spot-Handel“; es wird nichts aufgegeben.", False),
        ("guardian", bool(cfg.run_guardian), "Wächter einschalten (zuerst im Testlauf)", "Einstellungen → Wächter. Im Testlauf zeigt das Protokoll nur, was er tun würde – es werden keine Aufträge gesendet.", False),
        ("live", bool(cfg.run_guardian and not cfg.dry_run), "Wächter scharf schalten (erst nach einer Testphase)", "Einstellungen → Testlauf ausschalten. Dann liegen Stop-Loss/Gewinnziel wirklich bei Binance – auch bei ausgeschaltetem PC.", False),
    ]


def pending(settings: dict, cfg) -> bool:
    """Soll die Karte angezeigt werden? Nein, wenn ausgeblendet oder alle Pflichtschritte erledigt."""
    if settings.get("onboarding_hidden"):
        return False
    return any(not done for _, done, _, _, must in steps(settings, cfg) if must) or any(not done for _, done, _, _, _ in steps(settings, cfg)[:4])
