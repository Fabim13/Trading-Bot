import logging

from trading_bot.bot import TradingBot
from trading_bot.config import Config

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = Config.from_env()
    if not cfg.dry_run and not cfg.use_testnet:
        if input("ACHTUNG: LIVE-Handel mit echtem Geld. 'JA' eingeben zum Fortfahren: ") != "JA":
            raise SystemExit("Abgebrochen.")
    try:
        TradingBot(cfg).run()
    except KeyboardInterrupt:
        print("Bot beendet.")
