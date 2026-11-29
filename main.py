import argparse
import logging

from trading_bot.bot import TradingBot
from trading_bot.config import Config

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true",
                    help="Nur einen Durchlauf (Abgleich + je Coin ein Schritt) und beenden – z. B. für Aufgabenplanung")
    ap.add_argument("--reset-lock", action="store_true", help="Notstopp nach Gesamtverlust manuell aufheben")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = Config.from_env()
    if not cfg.dry_run and not cfg.use_testnet:
        if input("ACHTUNG: LIVE-Handel mit echtem Geld. 'JA' eingeben zum Fortfahren: ") != "JA":
            raise SystemExit("Abgebrochen.")
    if args.reset_lock:
        bot = TradingBot(cfg)
        bot.locked, bot.peak_equity, bot.pause_until = False, 0.0, 0.0
        bot._save()
        raise SystemExit("Notstopp aufgehoben.")
    try:
        TradingBot(cfg).run(once=args.once)
    except KeyboardInterrupt:
        print("Bot beendet.")
