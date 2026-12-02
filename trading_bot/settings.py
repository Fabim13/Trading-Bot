"""Benutzer-Einstellungen der Windows-App (settings.json in %APPDATA%\\KryptoAssistent) -> Config."""
import json
import os
import sys

from .config import Config
from .secure_store import protect, unprotect

SECRET_FIELDS = ("api_secret",)

DEFAULTS = {
    "settings_version": 3,
    "first_run_done": False,
    "strategy_mode": "beides (automatisch)",   # beides = je Coin prüfen · langfristig (halten, Verkauf nur im Notfall) · kurzfristig (Vorteil nicht belegt)
    "instalment_days": 7,
    "instalments": 3,                 # Kauf in Raten (Langfrist): so viele Teilkäufe
    "greed_limit": 75,                # bei Fear&Greed darüber keine Käufe vorschlagen (0 = aus)
    "budget_eur": 100.0,
    "api_key": "",
    "api_secret": "",
    "coin_mode": "auto",            # auto = liquideste Coins automatisch, list = eigene Liste
    "top_coins": 30,
    "max_coin_price_eur": 5.0,       # nur Coins bis zu diesem Stückpreis (EUR); 0 = keine Grenze
    "prefer_coin_price_eur": 1.0,    # Coins unter diesem Stückpreis werden bei Gleichstand bevorzugt
    "min_volume_musd": 10.0,         # Mindest-Handelsvolumen pro Tag in Mio USDT
    "symbols": "BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,BNBUSDT",
    "blacklist": "",
    "risk_profile": "vorsichtig",
    "purchase_min_eur": 15.0,       # Gesamtbetrag pro Kauf (Einkaufsrunde, alle Coins zusammen)
    "purchase_max_eur": 50.0,
    "coins_per_purchase": 1,         # 1 = ein Coin pro Kauf (Standard)
    "min_position_eur": 5.0,        # Mindestbetrag je einzelnem Coin (Binance-Mindestorder ca. 5)
    "max_position_eur": 50.0,       # (wird aus purchase_max_eur abgeleitet)
    "buy_route": "apple pay / karte",
    "buy_fee_pct": 2.0,             # Gebühr beim Kauf in % (bei dir: Apple Pay ca. 2 % = 0,30 € auf 15 €)
    "guardian_on": True,
    "dry_run": True,                # Wächter nur anzeigen (Testlauf), bis du ihn scharf schaltest
    "auto_sell_on_signal": True,
    "longterm_mode": "immer",         # immer / automatisch (bei hohen Gebühren) / nie
    "longterm_assets": "",
    "longterm_stop_pct": 50.0,        # weiter Notfall-Stop (Auswertung: 50 % kostet kaum Rendite, kappt aber Totalverluste)
    "longterm_risk_pct": 10.0,        # max. Verlust beim weiten Stop in % des Budgets (10 % ÷ 50 % Stop = 20 % des Budgets je Coin)
    "ignore_assets": "",
    "refresh_minutes": 5,
    "news_on": True,
    "coin_info": True,
    "token_unlocks": "",
    "savings_on": False,
    "savings_eur": 50.0,
    "savings_interval": "monatlich",
    "target_weights": "",
    "selfcheck_done": False,
    "probe_done": False,
    "onboarding_hidden": False,
    "notify_popup": True,
    "autostart": False,
    "font_size": "normal",
    "update_check": True,
    "protections_on": True,
    "prot_stop_count": 3,
    "prot_drawdown_pct": 15.0,
    "prot_cooldown_days": 7,
    "tax_info": True,
    "tax_days": 365,
    "freigrenze_eur": 1000.0,
    "use_extras": True,
    "use_model": True,
    "use_atr_stops": True,
}

# Risikoprofile: (Risiko je Trade %, max. Anteil je Position %, max. investiert %, max. Positionen, Mindest-Score)
RISK_PROFILES = {
    "sehr vorsichtig": (0.5, 20, 40, 2, 4),
    "vorsichtig": (1.0, 30, 60, 2, 3),
    "ausgewogen": (1.5, 35, 70, 3, 3),
}


SAVINGS_INTERVALS = {"wöchentlich": 7, "alle 2 wochen": 14, "monatlich": 30}
STRATEGY_MODES = {"beides (automatisch)": "beides", "langfristig": "langfrist", "kurzfristig": "kurzfrist"}
LONGTERM_MODES = {"automatisch": "auto", "immer": "always", "nie": "never"}
BUY_ROUTES = {"apple pay / karte": 2.0, "karten-einzahlung (3,6–4,1 %)": 3.9, "spot (guthaben im konto)": 0.1, "eigene angabe": None}


def app_dir() -> str:
    if os.environ.get("KRYPTO_HOME"):
        d = os.environ["KRYPTO_HOME"]
    elif sys.platform == "win32":
        d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "KryptoAssistent")
    else:
        d = os.path.join(os.path.expanduser("~"), ".config", "KryptoAssistent")
    os.makedirs(os.path.join(d, "data"), exist_ok=True)
    return d


def settings_path() -> str:
    return os.path.join(app_dir(), "settings.json")


def load() -> dict:
    s = dict(DEFAULTS)
    try:
        with open(settings_path(), encoding="utf-8") as f:
            raw = json.load(f)
    except OSError:
        return s
    except ValueError:                                  # Datei beschädigt: Kopie behalten, mit Standardwerten weitermachen
        try:
            os.replace(settings_path(), settings_path() + ".defekt")
        except OSError:
            pass
        return s
    if int(raw.get("settings_version", 1) or 1) < 2:                         # v1.1.x -> v1.2: Langfrist wird Standard
        for k, v in (("strategy_mode", "beides (automatisch)"), ("longterm_mode", "immer"), ("longterm_stop_pct", 50.0),
                     ("longterm_risk_pct", 10.0), ("greed_limit", 75), ("instalments", 3), ("settings_version", 3)):
            raw[k] = v
    if int(raw.get("settings_version", 1) or 1) < 3:                         # v1.2.0 -> v1.2.1: „beides“ wird Standard
        if str(raw.get("strategy_mode", "")).lower() in ("", "langfristig"):
            raw["strategy_mode"] = "beides (automatisch)"
        raw["settings_version"] = 3
    if "purchase_min_eur" not in raw and "min_position_eur" in raw:           # v1.1.x: Betrag galt pro Coin -> jetzt pro Kauf
        s["purchase_min_eur"], s["purchase_max_eur"] = float(raw["min_position_eur"]), float(raw.get("max_position_eur", 50))
        raw = {k: v for k, v in raw.items() if k not in ("min_position_eur", "max_position_eur")}
    for k, v in raw.items():
        if k in SECRET_FIELDS:
            try:
                v = unprotect(v)
            except Exception:
                v = ""                      # anderer Windows-Benutzer/PC: Secret muss neu eingegeben werden
        if k in DEFAULTS:
            s[k] = v
    return s


def save(s: dict) -> None:
    out = {k: (protect(v) if k in SECRET_FIELDS else v) for k, v in s.items() if k in DEFAULTS}
    tmp = settings_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, settings_path())


def _list(text: str) -> list:
    return [x.strip().upper() for x in (text or "").replace(";", ",").split(",") if x.strip()]


NUM_LABELS = {"budget_eur": "Budget", "purchase_min_eur": "Mindestbetrag pro Kauf", "purchase_max_eur": "Höchstbetrag pro Kauf", "buy_fee_pct": "Kaufgebühr",
              "top_coins": "Anzahl Coins", "refresh_minutes": "Aktualisierung (Minuten)", "instalments": "Raten", "instalment_days": "Abstand zwischen Raten",
              "greed_limit": "Gier-Grenze", "tax_days": "Haltefrist", "freigrenze_eur": "Freigrenze", "savings_eur": "Sparplan-Betrag", "prot_stop_count": "Stopp-Serie",
              "prot_drawdown_pct": "Drawdown-Bremse", "prot_cooldown_days": "Abkühlzeit", "coins_per_purchase": "Coins pro Kauf", "min_position_eur": "Mindestgröße",
              "max_position_eur": "Maximalgröße", "longterm_stop_pct": "Langfrist-Stop", "longterm_risk_pct": "Langfrist-Risiko", "min_volume_musd": "Mindest-Handelsvolumen",
              "max_coin_price_eur": "Maximaler Stückpreis", "prefer_coin_price_eur": "Bevorzugter Stückpreis"}


def numeric_keys() -> list:
    return [k for k, v in DEFAULTS.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and k != "settings_version"]


def normalize(s: dict) -> dict:
    """Dezimalkomma → Punkt in allen Zahlenfeldern (z. B. „1,5“ → „1.5“), Leerzeichen entfernen."""
    out = dict(s)
    for k in numeric_keys():
        v = out.get(k)
        if isinstance(v, str):
            v = v.strip()
            v = v.replace(",", ".") if ("," in v and "." not in v) else v
            try:
                x = float(v)
                out[k] = (int(x) if (isinstance(DEFAULTS[k], int) and x == int(x)) else x) if x == x and abs(x) != float("inf") else v
            except (ValueError, OverflowError):
                out[k] = v                                   # bleibt Text -> validate meldet den Fehler
    return out


def validate(s: dict) -> list:
    import math
    bad = []
    for k in numeric_keys():                                    # zuerst: jedes Zahlenfeld muss eine endliche Zahl sein (sonst brächen die weiteren Prüfungen ab)
        try:
            if not math.isfinite(float(str(s.get(k, DEFAULTS[k])).replace(",", "."))):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            bad.append(f"{NUM_LABELS.get(k, k)}: bitte eine Zahl eingeben.")
    if bad:
        return bad
    errs = []
    try:
        if float(s["budget_eur"]) < 10:
            errs.append("Budget: mindestens 10 EUR (Binance verlangt ca. 5 USDT pro Order).")
    except (TypeError, ValueError, OverflowError):
        errs.append("Budget muss eine Zahl sein.")
    if bool(s["api_key"]) != bool(s["api_secret"]):
        errs.append("API-Key und API-Secret müssen beide ausgefüllt sein (oder beide leer).")
    if s["api_key"] and len(s["api_key"]) < 40:
        errs.append("Der API-Key wirkt zu kurz (Binance-Keys haben 64 Zeichen).")
    try:
        lo, hi, fee = float(s["purchase_min_eur"]), float(s["purchase_max_eur"]), float(s["buy_fee_pct"])
        if lo < 5 or hi < lo:
            errs.append("Gesamtbetrag pro Kauf: Minimum mindestens 5 EUR (Binance-Mindestorder) und Maximum nicht kleiner als das Minimum.")
        if not 0 <= fee <= 10:
            errs.append("Kaufgebühr: bitte einen Wert zwischen 0 und 10 % angeben.")
    except (TypeError, ValueError, OverflowError):
        errs.append("Kaufbetrag und Kaufgebühr müssen Zahlen sein.")
    try:
        if not 5 <= float(s["longterm_stop_pct"]) <= 50:
            errs.append("Langfrist-Stop: bitte einen Wert zwischen 5 und 50 % angeben.")
        if not 0.5 <= float(s["longterm_risk_pct"]) <= 10:
            errs.append("Langfrist-Risiko: bitte einen Wert zwischen 0,5 und 10 % des Budgets angeben.")
    except (TypeError, ValueError, OverflowError):
        errs.append("Langfrist-Stop muss eine Zahl sein.")
    try:
        if not 0 <= int(float(s["greed_limit"])) <= 100:
            errs.append("Gier-Grenze: bitte 0 bis 100 angeben (0 = aus).")
    except (TypeError, ValueError, OverflowError):
        errs.append("Gier-Grenze muss eine Zahl sein.")
    try:
        mp, pp = float(s["max_coin_price_eur"]), float(s["prefer_coin_price_eur"])
        if mp < 0 or pp < 0 or (mp and pp > mp):
            errs.append("Preisgrenze: Maximalpreis ≥ 0 und der „bevorzugte“ Preis darf nicht über dem Maximalpreis liegen (0 = keine Grenze).")
    except (TypeError, ValueError, OverflowError):
        errs.append("Preisgrenze muss eine Zahl sein.")
    try:
        if not 0 <= float(s["min_volume_musd"]) <= 5000:
            errs.append("Mindest-Handelsvolumen: bitte 0 bis 5000 Mio USDT angeben.")
    except (TypeError, ValueError, OverflowError):
        errs.append("Mindest-Handelsvolumen muss eine Zahl sein.")
    if str(s.get("font_size", "normal")).lower() not in ("klein", "normal", "groß", "sehr groß"):
        errs.append("Schriftgröße: klein, normal, groß oder sehr groß wählen.")
    try:
        if not (0 <= int(float(s.get("prot_stop_count", 3))) <= 20 and 0 <= float(s.get("prot_drawdown_pct", 15)) <= 90 and 0 <= int(float(s.get("prot_cooldown_days", 7))) <= 365):
            errs.append("Schutzregeln: Stopp-Serie 0–20, Drawdown 0–90 %, Abkühlzeit 0–365 Tage (0 = aus).")
    except (TypeError, ValueError, OverflowError):
        errs.append("Schutzregeln: bitte Zahlen eingeben.")
    try:
        if not 1 <= int(float(s.get("tax_days", 365))) <= 3650 or float(s.get("freigrenze_eur", 1000)) < 0:
            errs.append("Steuer: Haltefrist 1–3650 Tage und Freigrenze ≥ 0 angeben.")
    except (TypeError, ValueError, OverflowError):
        errs.append("Steuer: Haltefrist und Freigrenze müssen Zahlen sein.")
    try:
        if s.get("savings_on") and not 5 <= float(s.get("savings_eur", 50)) <= 100000:
            errs.append("Sparplan: Betrag mindestens 5 €.")
        if str(s.get("savings_interval", "monatlich")).lower() not in SAVINGS_INTERVALS:
            errs.append("Sparplan: Rhythmus wöchentlich, alle 2 Wochen oder monatlich wählen.")
    except (TypeError, ValueError, OverflowError):
        errs.append("Sparplan: Betrag muss eine Zahl sein.")
    from .rebalance import parse as _parse_targets
    tbad = _parse_targets(str(s.get("target_weights", "")))[1]
    if tbad:
        errs.append("Zielverteilung: „" + tbad[0] + "“ nicht lesbar – Format: COIN Prozent, z. B. BTC 40; ETH 30; Summe höchstens 100.")
    from .unlocks import parse as _parse_unlocks
    bad = _parse_unlocks(str(s.get("token_unlocks", "")))[1]
    if bad:
        errs.append("Token-Freischaltungen: „" + bad[0] + "“ nicht lesbar – Format: COIN TT.MM.JJJJ [Prozent], getrennt durch Semikolon.")
    if s["coin_mode"] == "list" and not _list(s["symbols"]):
        errs.append("Coin-Liste ist leer.")
    return errs


def to_config(s: dict) -> Config:
    base = app_dir()
    d = lambda name: os.path.join(base, "data", name)
    risk, pos, expo, n_open, score = RISK_PROFILES.get(s["risk_profile"], RISK_PROFILES["vorsichtig"])
    budget, max_eur = float(s["budget_eur"]), float(s["purchase_max_eur"])
    pos = min(100.0, max(pos, max_eur / budget * 100 * 1.05))      # dein Kaufbetrag-Rahmen darf nicht von der Prozent-Grenze gekappt werden
    expo = min(100.0, max(expo, pos))
    lt = STRATEGY_MODES.get(str(s["strategy_mode"]).lower(), "beides") in ("langfrist", "beides")
    if lt:                                                           # Langfrist: Budget darf breit auf mehrere Coins verteilt werden (Streuung)
        pos, expo, n_open = max(pos, 50.0), 100.0, max(n_open, 5)
    return Config(
        api_key=str(s["api_key"] or "").strip(), api_secret=str(s["api_secret"] or "").strip(),
        dry_run=bool(s["dry_run"]), use_testnet=False,
        symbols=_list(s["symbols"]), auto_symbols=s["coin_mode"] == "auto", top_coins=int(s["top_coins"]), max_coin_price_eur=float(s["max_coin_price_eur"]), prefer_coin_price_eur=float(s["prefer_coin_price_eur"]), min_24h_quote_volume=float(s["min_volume_musd"]) * 1e6,
        refresh_minutes=max(1, int(s["refresh_minutes"])), run_guardian=bool(s["guardian_on"]),
        budget_eur=float(s["budget_eur"]), risk_per_trade_pct=risk, max_position_pct=pos, max_exposure_pct=expo,
        max_open_positions=max(n_open, int(float(s["budget_eur"]) * expo / 100 / max(1.0, float(s["purchase_max_eur"])))),
        min_position_eur=float(s["min_position_eur"]), max_position_eur=float(s["purchase_max_eur"]),
        purchase_min_eur=float(s["purchase_min_eur"]), purchase_max_eur=float(s["purchase_max_eur"]),
        max_coins_per_purchase=max(1, min(5, int(float(s["coins_per_purchase"])))),
        strategy_mode=STRATEGY_MODES.get(str(s["strategy_mode"]).lower(), "beides"), greed_limit=int(float(s["greed_limit"])), instalments=max(1, int(float(s.get("instalments", 3)))), instalment_days=max(1, int(float(s.get("instalment_days", 7)))), buy_fee_pct=float(s["buy_fee_pct"]), buy_from_balance=str(s["buy_route"]).startswith("spot"),
        min_buy_score=score, trade_usdt=max(25.0, float(s["budget_eur"]) * 1.2 * pos / 100),
        news_on=bool(s.get("news_on", True)), coin_info=bool(s.get("coin_info", True)), token_unlocks=str(s.get("token_unlocks", "")).strip(), savings_on=bool(s.get("savings_on", False)), savings_eur=float(s.get("savings_eur", 50)), savings_days=SAVINGS_INTERVALS.get(str(s.get("savings_interval", "monatlich")).lower(), 30), target_weights=str(s.get("target_weights", "")).strip(), tax_info=bool(s.get("tax_info", True)), protections_on=bool(s.get("protections_on", True)), prot_stop_count=max(0, int(float(s.get("prot_stop_count", 3)))), prot_drawdown_pct=max(0.0, float(s.get("prot_drawdown_pct", 15))), prot_cooldown_days=max(0, int(float(s.get("prot_cooldown_days", 7)))), update_check=bool(s.get("update_check", True)), notify_popup=bool(s.get("notify_popup", True)), tax_days=max(1, int(float(s.get("tax_days", 365)))), freigrenze_eur=float(s.get("freigrenze_eur", 1000)), use_extras=bool(s["use_extras"]), use_model=bool(s["use_model"]), use_atr_stops=bool(s["use_atr_stops"]),
        blacklist=_list(s["blacklist"]), ignore_assets=_list(s["ignore_assets"]),
        auto_sell_on_signal=bool(s["auto_sell_on_signal"]),
        longterm_mode=LONGTERM_MODES.get(str(s["longterm_mode"]).lower(), "auto"), longterm_assets=_list(s["longterm_assets"]),
        longterm_stop_pct=float(s["longterm_stop_pct"]), longterm_trail_pct=float(s["longterm_stop_pct"]),
        longterm_risk_pct=float(s["longterm_risk_pct"]),
        journal_file=d("trades.csv"), holdings_file=d("holdings.json"), suggestions_file=d("suggestions.json"), state_file=d("guardian.json"), stop_file=d("STOP"),
    )
