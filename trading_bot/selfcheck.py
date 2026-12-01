"""Daten-Selbstprüfung: testet jede Datenquelle einzeln und meldet in einfachen Sätzen, was funktioniert. Nur Lesen, es wird nichts gekauft oder verkauft."""
import os
import tempfile
import time

OK, WARN, FAIL = "ok", "warn", "fail"


def friendly_error(e) -> str:
    t = str(e)
    low = t.lower()
    if "-2015" in t or "invalid api-key" in low or "ip" in low and "permission" in low:
        return "Der API-Schlüssel wird abgelehnt: Schlüssel oder Secret falsch, die Berechtigung „Lesen“ fehlt oder die IP-Beschränkung passt nicht zu deinem Anschluss."
    if "-1021" in t:
        return "Die Uhr deines PCs weicht zu stark von Binance ab. Bitte die Windows-Uhrzeit synchronisieren."
    if "-2014" in t or "-1022" in t:
        return "API-Schlüssel oder Secret sind nicht korrekt eingetragen (Tippfehler oder Leerzeichen?)."
    if "451" in t or "restricted location" in low:
        return "Binance blockiert diesen Standort (Region gesperrt)."
    if "timed out" in low or "timeout" in low or "connection" in low or "resolve" in low:
        return "Keine Verbindung zum Internet oder die Seite antwortet nicht."
    if "402" in t or "403" in t:
        return "Zugriff nicht erlaubt (Berechtigung fehlt)."
    return t[:160]


def run(cfg, client, news=None, coin=None, fear_greed=None, now_ms: int | None = None) -> list:
    """Gibt [(Name, Stufe, Text)] zurück. Stufen: ok · warn (eingeschränkt, Programm läuft weiter) · fail (Problem)."""
    now = now_ms or int(time.time() * 1000)
    day = 86_400_000
    out = []

    def add(name, level, text):
        out.append((name, level, text))

    # 1) öffentliche Marktdaten
    try:
        p = client.price("BTCUSDT")
        add("Marktdaten (Binance)", OK, f"Kurse werden gelesen (Bitcoin ≈ {p:,.0f} USDT).")
    except Exception as e:
        add("Marktdaten (Binance)", FAIL, friendly_error(e))
    # 2) Uhrzeit
    try:
        d = client.clock_drift_ms()
        add("Uhrzeit deines PCs", OK if d < 3000 else WARN, "Die Uhr stimmt mit Binance überein." if d < 3000 else f"Deine Uhr weicht um {d / 1000:.0f} Sekunden von Binance ab – bitte Windows-Uhrzeit synchronisieren.")
    except Exception:
        add("Uhrzeit deines PCs", WARN, "Konnte nicht geprüft werden.")
    # 3) Konto
    keyed = bool(getattr(client, "api_key", ""))
    if not keyed:
        add("Binance-Konto lesen", WARN, "Kein API-Schlüssel eingetragen – das Programm kennt deine Coins nicht. Trage ihn unter Einstellungen ein (nur „Lesen“).")
    else:
        try:
            bal = client.balances()
            add("Binance-Konto lesen", OK, f"{len(bal)} Bestände gefunden.")
        except Exception as e:
            add("Binance-Konto lesen", FAIL, friendly_error(e))
        try:
            w = client.withdrawals_enabled()
            if w:
                add("Sicherheit des Schlüssels", FAIL, "Dieser Schlüssel darf AUSZAHLEN. Das Programm lehnt ihn ab. Erstelle bei Binance einen neuen Schlüssel ohne dieses Recht.")
            elif w is None:
                add("Sicherheit des Schlüssels", WARN, "Die Rechte konnten nicht geprüft werden.")
            else:
                add("Sicherheit des Schlüssels", OK, "Keine Auszahlungsrechte – gut so.")
        except Exception as e:
            add("Sicherheit des Schlüssels", WARN, friendly_error(e))
        # 4) Kauf-Verlauf (Einstiegspreis, Steuer-Haltefrist)
        for name, fn, unit, hint in (
                ("Apple-Pay-/Karten-Käufe", lambda: client.fiat_buys(now - 90 * day, now), "in den letzten 90 Tagen",
                 "Einstiegspreis und Kaufdatum solcher Käufe musst du dann selbst unter Positionen eintragen."),
                ("Convert-Verlauf", lambda: client.convert_trades(now - 30 * day, now), "in den letzten 30 Tagen",
                 "Einstiegspreis und Kaufdatum solcher Käufe musst du dann selbst eintragen.")):
            try:
                rows = fn()
                add(name, OK, f"Abruf funktioniert ({len(rows)} Einträge {unit}).")
            except Exception as e:
                add(name, WARN, f"Nicht abrufbar: {friendly_error(e)} {hint}")
        try:
            apr = client.earn_flexible()
            add("Earn-Zinsen", OK, f"Abruf funktioniert ({len(apr)} Coins in Earn).")
        except Exception as e:
            add("Earn-Zinsen", WARN, f"Nicht abrufbar: {friendly_error(e)} Es fehlt dann nur die Zinsanzeige.")
    # 5) Nachrichten, Steckbrief, Stimmung
    try:
        n = news
        if n is None:
            from .news import NewsProvider
            n = NewsProvider()
        try:
            n.refresh(force=True)
        except TypeError:
            n.refresh()
        add("Nachrichten & Binance-Ankündigungen", OK if n.items or n.headlines or "erreichbar" in n.status else WARN,
            f"{n.status}." if n.status else "Abruf funktioniert.")
    except Exception as e:
        add("Nachrichten & Binance-Ankündigungen", WARN, f"Nicht erreichbar: {friendly_error(e)} Es fehlen dann nur die Warnungen.")
    try:
        c = coin
        if c is None:
            from .coininfo import CoinInfoProvider
            c = CoinInfoProvider()
        c.refresh(force=True)
        add("Coin-Steckbrief (CoinGecko)", OK if c.by_symbol else WARN, f"{len(c.by_symbol)} Coins geladen." if c.by_symbol else "Keine Daten erhalten (Limit erreicht oder offline). Es fehlt dann nur der Steckbrief.")
    except Exception as e:
        add("Coin-Steckbrief (CoinGecko)", WARN, f"Nicht erreichbar: {friendly_error(e)}")
    try:
        fg = fear_greed() if callable(fear_greed) else fear_greed
        if fg is None and fear_greed is None:
            from .market_data import ContextProvider
            fg = ContextProvider(client, "1h").fear_greed()
        add("Stimmung der Anleger", OK if fg is not None else WARN, f"Aktueller Wert: {fg} von 100." if fg is not None else "Nicht erreichbar – die Gier-Sperre kann dann nicht greifen.")
    except Exception:
        add("Stimmung der Anleger", WARN, "Nicht erreichbar – die Gier-Sperre kann dann nicht greifen.")
    # 6) Datenordner
    try:
        d = os.path.dirname(cfg.holdings_file) or "."
        os.makedirs(d, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=d, delete=True):
            pass
        add("Datenordner", OK, f"Schreiben möglich ({d}).")
    except Exception as e:
        add("Datenordner", FAIL, f"Nicht beschreibbar: {friendly_error(e)} Einstellungen und Verlauf können nicht gespeichert werden.")
    return out


def summary(results: list) -> str:
    bad = [r for r in results if r[1] == FAIL]
    warn = [r for r in results if r[1] == WARN]
    if bad:
        return f"{len(bad)} Problem(e) – bitte beheben."
    if warn:
        return f"Alles Wichtige funktioniert, {len(warn)} Funktion(en) sind eingeschränkt."
    return "Alles funktioniert."
