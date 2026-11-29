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
    trade_usdt: float = 50.0
    max_open_positions: int = 3
    stop_loss_pct: float = 2.0
    take_profit_pct: float = 4.0
    trailing_stop_pct: float = 1.5
    min_24h_quote_volume: float = 10_000_000
    paper_start_usdt: float = 1000.0
    fee_pct: float = 0.1
    cooldown_minutes: int = 60
    max_daily_loss_pct: float = 5.0
    blacklist: list = field(default_factory=list)
    telegram_token: str = ""
    telegram_chat_id: str = ""
    journal_file: str = "data/trades.csv"
    protect_with_oco: bool = True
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
            trade_usdt=float(g("TRADE_USDT", "50")),
            max_open_positions=int(g("MAX_OPEN_POSITIONS", "3")),
            stop_loss_pct=float(g("STOP_LOSS_PCT", "2.0")),
            take_profit_pct=float(g("TAKE_PROFIT_PCT", "4.0")),
            trailing_stop_pct=float(g("TRAILING_STOP_PCT", "1.5")),
            min_24h_quote_volume=float(g("MIN_24H_QUOTE_VOLUME", "10000000")),
            paper_start_usdt=float(g("PAPER_START_USDT", "1000")),
            protect_with_oco=_bool("PROTECT_WITH_OCO", True),
            cooldown_minutes=int(g("COOLDOWN_MINUTES", "60")),
            max_daily_loss_pct=float(g("MAX_DAILY_LOSS_PCT", "5.0")),
            blacklist=[x.strip().upper() for x in g("BLACKLIST", "").split(",") if x.strip()],
            telegram_token=g("TELEGRAM_TOKEN", ""),
            telegram_chat_id=g("TELEGRAM_CHAT_ID", ""),
        )
