import os
from dataclasses import dataclass, field


def _load_dotenv(path: str = ".env") -> None:
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "y")


def _list(name: str, default: str = "") -> list:
    return [x.strip().upper() for x in os.getenv(name, default).split(",") if x.strip()]


@dataclass
class Config:
    api_key: str = ""
    api_secret: str = ""
    dry_run: bool = True                 # Wächter: True = nur anzeigen, keine Verkaufs-/Schutz-Orders
    use_testnet: bool = False
    symbols: list = field(default_factory=lambda: ["BTCUSDT", "ETHUSDT"])
    auto_symbols: bool = False           # True: automatisch die liquidesten USDT-Paare prüfen
    top_coins: int = 30                  # wie viele (nach 24h-Volumen)
    deep_candidates: int = 8             # so viele aussichtsreiche Coins werden tief analysiert (Modell, Zusatzdaten)
    interval: str = "1h"
    loop_seconds: int = 300
    refresh_minutes: int = 5              # App: so oft werden Markt + Wächter aktualisiert
    run_guardian: bool = True             # App: Wächter mitlaufen lassen (nur mit API-Key; DRY_RUN beachten)
    port: int = 8765
    # --- Budget & Positionsgröße für Kaufvorschläge (du kaufst selbst, z. B. per Apple Pay) ---
    budget_eur: float = 0.0              # >0: Budget in EUR (wird in USDT umgerechnet), sonst MAX_CAPITAL_USDT
    max_capital_usdt: float = 100.0
    risk_per_trade_pct: float = 1.0
    max_position_pct: float = 30.0
    max_exposure_pct: float = 60.0
    trade_usdt: float = 25.0
    max_open_positions: int = 2
    min_position_eur: float = 0.0        # gewünschter Kaufbetrag pro Coin (EUR); 0 = nur Prozent-Regeln
    max_position_eur: float = 0.0        # Obergrenze je Coin (EUR)
    purchase_min_eur: float = 0.0        # Gesamtbetrag PRO KAUF (Einkaufsrunde, alle Vorschläge zusammen), 0 = aus
    purchase_max_eur: float = 0.0
    max_coin_price_eur: float = 0.0      # nur Coins mit Stückpreis bis zu diesem Betrag (EUR) vorschlagen, 0 = aus
    prefer_coin_price_eur: float = 0.0   # bei sonst gleicher Bewertung bevorzugt Coins unter diesem Stückpreis (EUR)
    max_coins_per_purchase: int = 1      # Standard: EIN Coin pro Kauf (2-3 = Betrag wird auf mehrere Coins verteilt)
    buy_from_balance: bool = False       # True = du kaufst vom Guthaben im Binance-Konto (Spot) -> Guthaben wird geprüft
    buy_fee_pct: float = 0.0             # Gebühr beim Kauf (Karte/Apple Pay oft 1,5–3,5 %; Spot 0,1 %); 0 = nur Spot-Gebühr
    # --- Strategie / Schutz ---
    stop_loss_pct: float = 1.5
    take_profit_pct: float = 3.0
    trailing_stop_pct: float = 1.0
    min_buy_score: int = 3
    # --- Erweiterte Analyse ---
    use_extras: bool = False             # Volumen, ADX, höherer Zeitrahmen, BTC-Trend, Fear&Greed, Funding, Orderbuch
    use_model: bool = False              # statistisches Wahrscheinlichkeitsmodell als Filter
    min_ev_pct: float = 0.0              # Modell: Mindest-Erwartungswert pro Trade (%)
    use_atr_stops: bool = False          # Stops/Ziele nach Schwankung (ATR) statt fester Prozent
    atr_stop_mult: float = 2.5
    atr_sl_min: float = 1.0
    atr_sl_max: float = 5.0
    reward_risk: float = 2.0
    forecast_horizon: int = 24           # Kerzen für die Prognose-Spanne und das Modell
    disabled_factors: list = field(default_factory=list)   # Faktoren abschalten (siehe backtest.py --ablation)
    min_24h_quote_volume: float = 10_000_000
    fee_pct: float = 0.1
    blacklist: list = field(default_factory=list)
    # --- Strategie: Langfrist (Halten, Verkauf nur im Notfall) oder Kurzfrist ---
    strategy_mode: str = "kurzfrist"     # "langfrist" = Standard der App; "kurzfrist" = kurze Trades (Vorteil NICHT belegt)
    longterm_max_rank: int = 60          # Robustheit: Platz beim Handelsvolumen höchstens
    longterm_min_days: int = 730         # Robustheit: mindestens so viele Tage Kurshistorie
    notify_popup: bool = False           # Hinweisfenster bei wichtigen Ereignissen
    update_check: bool = False           # beim Start auf neue Programmversion prüfen (nur Hinweis)
    protections_on: bool = False         # Schutzregeln für Kaufvorschläge (Stopp-Serie, Drawdown, Abkühlzeit)
    prot_stop_count: int = 3
    prot_drawdown_pct: float = 15.0
    prot_cooldown_days: int = 7
    target_weights: str = ""             # Zielverteilung: "BTC 40; ETH 30; XRP 30"
    savings_on: bool = False             # Sparplan-Erinnerung
    savings_eur: float = 50.0
    savings_days: int = 30
    tax_info: bool = True                # Steuer-Hinweise (Haltefrist, Deutschland)
    tax_days: int = 365                  # Haltefrist in Tagen (§ 23 EStG: 1 Jahr)
    freigrenze_eur: float = 1000.0       # Freigrenze für private Veräußerungsgewinne pro Jahr
    token_unlocks: str = ""              # eigene Liste bekannter Token-Freischaltungen: "SUI 15.12.2026 4; ARB 16.03.2027"
    coin_info: bool = False              # Coin-Steckbrief aus CoinGecko
    news_on: bool = False                # Nachrichten-Warnschicht (Binance-Ankündigungen, Krypto-News)
    greed_limit: int = 75                # bei Fear&Greed darüber keine Käufe vorschlagen (0 = aus)
    instalment_days: int = 7             # Abstand zwischen zwei Raten (Tage)
    instalments: int = 3                 # Kauf in so vielen Raten empfehlen
    # --- Langfrist-Modus: weite Stops, kein enges Ziel, kein Verkauf bei Kurzfrist-Signal ---
    longterm_mode: str = "auto"          # auto = wenn die Kaufgebühr das kurzfristige Ziel auffrisst; always; never
    longterm_assets: list = field(default_factory=list)   # diese Coins immer im Langfrist-Modus (z. B. SOL, ETH)
    longterm_stop_pct: float = 15.0      # Stop-Abstand
    longterm_trail_pct: float = 15.0     # nachgezogen ab +15 % (Abstand zum Höchstkurs)
    longterm_tp_pct: float = 100.0       # "Ziel" nur technisch (OCO braucht eins): +100 %
    longterm_risk_pct: float = 3.0       # max. Verlust beim Stop in % des Budgets (eigenes Risikobudget; 3 % ⇒ bei 100 € Budget ca. 20 € je Coin)
    # --- Wächter (verkauft/schützt, kauft NIE) ---
    auto_sell_on_signal: bool = True
    require_no_withdrawal_key: bool = True
    # --- Bestände ---
    use_exchange_holdings: bool = True
    ignore_assets: list = field(default_factory=list)
    min_holding_usdt: float = 5.0
    # --- Dateien / Benachrichtigung ---
    journal_file: str = "data/trades.csv"
    holdings_file: str = "data/holdings.json"
    suggestions_file: str = "data/suggestions.json"
    state_file: str = "data/guardian.json"
    stop_file: str = "data/STOP"

    @classmethod
    def from_env(cls) -> "Config":
        _load_dotenv()
        g = os.getenv
        return cls(
            api_key=g("BINANCE_API_KEY", ""), api_secret=g("BINANCE_API_SECRET", ""),
            dry_run=_bool("DRY_RUN", True), use_testnet=_bool("USE_TESTNET", False),
            symbols=[] if g("SYMBOLS", "AUTO").strip().upper() == "AUTO" else _list("SYMBOLS"),
            auto_symbols=g("SYMBOLS", "AUTO").strip().upper() == "AUTO", top_coins=int(g("TOP_COINS", "30")),
            deep_candidates=int(g("DEEP_CANDIDATES", "8")), interval=g("INTERVAL", "1h"),
            loop_seconds=int(g("LOOP_SECONDS", "300")), refresh_minutes=int(g("REFRESH_MINUTES", "5")),
            run_guardian=_bool("RUN_GUARDIAN", True), port=int(g("PORT", "8765")),
            budget_eur=float(g("BUDGET_EUR", "0")), max_capital_usdt=float(g("MAX_CAPITAL_USDT", "100")),
            risk_per_trade_pct=float(g("RISK_PER_TRADE_PCT", "1.0")), max_position_pct=float(g("MAX_POSITION_PCT", "30")),
            max_exposure_pct=float(g("MAX_EXPOSURE_PCT", "60")), trade_usdt=float(g("TRADE_USDT", "25")),
            max_open_positions=int(g("MAX_OPEN_POSITIONS", "2")),
            min_position_eur=float(g("MIN_POSITION_EUR", "0")), max_position_eur=float(g("MAX_POSITION_EUR", "0")),
            max_coins_per_purchase=int(g("MAX_COINS_PER_PURCHASE", "1")),
            max_coin_price_eur=float(g("MAX_COIN_PRICE_EUR", "0")), prefer_coin_price_eur=float(g("PREFER_COIN_PRICE_EUR", "0")), purchase_min_eur=float(g("PURCHASE_MIN_EUR", "0")), purchase_max_eur=float(g("PURCHASE_MAX_EUR", "0")),
            buy_fee_pct=float(g("BUY_FEE_PCT", "0")), buy_from_balance=_bool("BUY_FROM_BALANCE", False),
            stop_loss_pct=float(g("STOP_LOSS_PCT", "1.5")), take_profit_pct=float(g("TAKE_PROFIT_PCT", "3.0")),
            trailing_stop_pct=float(g("TRAILING_STOP_PCT", "1.0")), min_buy_score=int(g("MIN_BUY_SCORE", "3")),
            news_on=_bool("NEWS", True), coin_info=_bool("COIN_INFO", True), token_unlocks=g("TOKEN_UNLOCKS", ""), tax_info=_bool("TAX_INFO", True), savings_on=_bool("SAVINGS_ON", False), savings_eur=float(g("SAVINGS_EUR", "50")), savings_days=int(g("SAVINGS_DAYS", "30")), target_weights=g("TARGET_WEIGHTS", ""), protections_on=_bool("PROTECTIONS", True), prot_stop_count=int(g("PROT_STOP_COUNT", "3")), prot_drawdown_pct=float(g("PROT_DRAWDOWN_PCT", "15")), prot_cooldown_days=int(g("PROT_COOLDOWN_DAYS", "7")), tax_days=int(g("TAX_DAYS", "365")), freigrenze_eur=float(g("FREIGRENZE_EUR", "1000")), use_extras=_bool("USE_EXTRAS", True), use_model=_bool("USE_MODEL", True),
            min_ev_pct=float(g("MIN_EV_PCT", "0")), use_atr_stops=_bool("USE_ATR_STOPS", True),
            atr_stop_mult=float(g("ATR_STOP_MULT", "2.5")), atr_sl_min=float(g("ATR_SL_MIN", "1.0")),
            atr_sl_max=float(g("ATR_SL_MAX", "5.0")), reward_risk=float(g("REWARD_RISK", "2.0")),
            forecast_horizon=int(g("FORECAST_HORIZON", "24")),
            disabled_factors=[x.strip() for x in g("DISABLED_FACTORS", "").split(",") if x.strip()],
            min_24h_quote_volume=float(g("MIN_24H_QUOTE_VOLUME", "10000000")), blacklist=_list("BLACKLIST"),
            strategy_mode=g("STRATEGY_MODE", "beides").strip().lower(), longterm_max_rank=int(g("LONGTERM_MAX_RANK", "60")),
            longterm_min_days=int(g("LONGTERM_MIN_DAYS", "730")), greed_limit=int(g("GREED_LIMIT", "75")), instalments=int(g("INSTALMENTS", "3")), instalment_days=int(g("INSTALMENT_DAYS", "7")),
            longterm_mode=g("LONGTERM_MODE", "auto").strip().lower(), longterm_assets=_list("LONGTERM_ASSETS"),
            longterm_stop_pct=float(g("LONGTERM_STOP_PCT", "50")), longterm_trail_pct=float(g("LONGTERM_TRAIL_PCT", "50")),
            longterm_tp_pct=float(g("LONGTERM_TP_PCT", "100")), longterm_risk_pct=float(g("LONGTERM_RISK_PCT", "10")),
            auto_sell_on_signal=_bool("AUTO_SELL_ON_SIGNAL", True),
            require_no_withdrawal_key=_bool("REQUIRE_NO_WITHDRAWAL_KEY", True),
            use_exchange_holdings=_bool("USE_EXCHANGE_HOLDINGS", True), ignore_assets=_list("IGNORE_ASSETS"),
            min_holding_usdt=float(g("MIN_HOLDING_USDT", "5")),
            
        )
