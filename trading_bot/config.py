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


@dataclass
class Config:
    api_key: str = ""
    api_secret: str = ""
    dry_run: bool = True
    use_testnet: bool = True
    symbols: list = field(default_factory=lambda: ["BTCUSDT", "ETHUSDT"])
    interval: str = "1h"
    loop_seconds: int = 60
    trade_usdt: float = 25.0
    max_open_positions: int = 2
    stop_loss_pct: float = 1.5
    take_profit_pct: float = 3.0
    trailing_stop_pct: float = 1.0
    min_24h_quote_volume: float = 10_000_000
    paper_start_usdt: float = 100.0
    fee_pct: float = 0.1
    cooldown_minutes: int = 60
    max_daily_loss_pct: float = 2.0
    max_capital_usdt: float = 100.0      # hartes Limit: so viel darf der Bot maximal einsetzen
    risk_per_trade_pct: float = 1.0      # max. Verlust pro Trade in % des Kapitals (bei Stop-Loss)
    max_position_pct: float = 30.0       # max. Anteil des Kapitals pro Position
    max_exposure_pct: float = 60.0       # max. Anteil des Kapitals gleichzeitig investiert
    max_drawdown_pct: float = 10.0       # Gesamt-Notstopp ab Höchststand (bleibt gesperrt!)
    max_consecutive_losses: int = 3      # danach 24h Pause
    min_buy_score: int = 3               # strengeres Kaufsignal
    require_no_withdrawal_key: bool = True
    blacklist: list = field(default_factory=list)
    telegram_token: str = ""
    telegram_chat_id: str = ""
    journal_file: str = "data/trades.csv"
    protect_with_oco: bool = True
    use_exchange_holdings: bool = True          # Bestände automatisch von Binance lesen (wenn API-Key vorhanden)
    ignore_assets: list = field(default_factory=list)   # z. B. Langzeit-Coins, zu denen du keine Verkaufstipps willst
    min_holding_usdt: float = 5.0
    holdings_file: str = "data/holdings.json"
    stop_file: str = "data/STOP"
    state_file: str = "data/state.json"

    @classmethod
    def from_env(cls) -> "Config":
        _load_dotenv()
        g = os.getenv
        return cls(
            api_key=g("BINANCE_API_KEY", ""),
            api_secret=g("BINANCE_API_SECRET", ""),
            dry_run=_bool("DRY_RUN", True),
            use_testnet=_bool("USE_TESTNET", True),
            symbols=[s.strip().upper() for s in g("SYMBOLS", "BTCUSDT,ETHUSDT").split(",") if s.strip()],
            interval=g("INTERVAL", "1h"),
            loop_seconds=int(g("LOOP_SECONDS", "60")),
            trade_usdt=float(g("TRADE_USDT", "25")),
            max_open_positions=int(g("MAX_OPEN_POSITIONS", "2")),
            stop_loss_pct=float(g("STOP_LOSS_PCT", "1.5")),
            take_profit_pct=float(g("TAKE_PROFIT_PCT", "3.0")),
            trailing_stop_pct=float(g("TRAILING_STOP_PCT", "1.0")),
            min_24h_quote_volume=float(g("MIN_24H_QUOTE_VOLUME", "10000000")),
            paper_start_usdt=float(g("PAPER_START_USDT", "100")),
            protect_with_oco=_bool("PROTECT_WITH_OCO", True),
            max_capital_usdt=float(g("MAX_CAPITAL_USDT", "100")),
            risk_per_trade_pct=float(g("RISK_PER_TRADE_PCT", "1.0")),
            max_position_pct=float(g("MAX_POSITION_PCT", "30")),
            max_exposure_pct=float(g("MAX_EXPOSURE_PCT", "60")),
            max_drawdown_pct=float(g("MAX_DRAWDOWN_PCT", "10")),
            max_consecutive_losses=int(g("MAX_CONSECUTIVE_LOSSES", "3")),
            min_buy_score=int(g("MIN_BUY_SCORE", "3")),
            require_no_withdrawal_key=_bool("REQUIRE_NO_WITHDRAWAL_KEY", True),
            use_exchange_holdings=_bool("USE_EXCHANGE_HOLDINGS", True),
            ignore_assets=[x.strip().upper() for x in g("IGNORE_ASSETS", "").split(",") if x.strip()],
            min_holding_usdt=float(g("MIN_HOLDING_USDT", "5")),
            cooldown_minutes=int(g("COOLDOWN_MINUTES", "60")),
            max_daily_loss_pct=float(g("MAX_DAILY_LOSS_PCT", "2.0")),
            blacklist=[x.strip().upper() for x in g("BLACKLIST", "").split(",") if x.strip()],
            telegram_token=g("TELEGRAM_TOKEN", ""),
            telegram_chat_id=g("TELEGRAM_CHAT_ID", ""),
        )
