"""Wächter starten (verkauft/sichert nur, kauft nie).
  python main.py          Dauerlauf (alle LOOP_SECONDS)
  python main.py --once   einmal prüfen und beenden (z. B. per Aufgabenplanung)
  python main.py --once --yes   dasselbe ohne 'JA'-Rückfrage (nötig für automatischen Start)
"""
import argparse
import logging
import time

from trading_bot.config import Config
from trading_bot.guardian import Guardian

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--yes", action="store_true", help="Live-Bestätigung überspringen (für Aufgabenplanung)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = Config.from_env()
    if not cfg.api_key:
        raise SystemExit("BINANCE_API_KEY fehlt (Key mit Lesen + Spot-Handel, OHNE Auszahlung).")
    g = Guardian(cfg)
    if cfg.require_no_withdrawal_key and not cfg.use_testnet:
        w = g.client.withdrawals_enabled()
        if w is None or w:
            raise SystemExit("API-Key unsicher: Auszahlungsrecht aktiv oder nicht prüfbar. "
                             "Erstelle einen Key NUR mit 'Lesen' + 'Spot-Handel' und IP-Whitelist.")
    if cfg.dry_run:
        print("DRY_RUN=true: Es werden KEINE Orders gesendet (nur Anzeige). Zum Scharfschalten DRY_RUN=false setzen.")
    elif not cfg.use_testnet and not args.yes and input("Wächter darf auf deinem ECHTEN Konto verkaufen/absichern. 'JA' zum Fortfahren: ") != "JA":
        raise SystemExit("Abgebrochen.")
    drift = g.client.clock_drift_ms()
    if drift > 1000:
        logging.warning("Systemuhr weicht %d ms ab – bitte Zeit synchronisieren!", drift)
    try:
        while True:
            g.run_once()
            if args.once:
                break
            time.sleep(cfg.loop_seconds)
    except KeyboardInterrupt:
        print("Beendet. Bereits gesetzte OCO-Aufträge bleiben bei Binance aktiv.")
