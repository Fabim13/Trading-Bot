"""Berater-Modus (keine Orders, keine API-Keys nötig).

  python advise.py                          Markt prüfen, Vorschläge anzeigen
  (mit API-Key in .env liest er Bestände selbst – --bought/--sold dann unnötig)
  python advise.py --bought BTCUSDT 65000 0.0003   gekauften Coin eintragen (Preis, Menge)
  python advise.py --sold BTCUSDT           Position austragen
  python advise.py --holdings               eigene Positionen anzeigen
  python advise.py --open                   Dashboard (data/dashboard.html) im Browser öffnen
  python advise.py --notify                 Bericht zusätzlich per Telegram senden
"""
import argparse
import os
import webbrowser

from trading_bot import holdings as hold
from trading_bot.advisor import Advisor, format_report
from trading_bot.client import BinanceClient
from trading_bot.config import Config
from trading_bot.dashboard import build_dashboard
from trading_bot.notify import Notifier

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bought", nargs=3, metavar=("SYMBOL", "PREIS", "MENGE"))
    ap.add_argument("--sold", metavar="SYMBOL")
    ap.add_argument("--holdings", action="store_true")
    ap.add_argument("--notify", action="store_true")
    ap.add_argument("--open", action="store_true", help="Dashboard im Browser öffnen")
    a = ap.parse_args()
    cfg = Config.from_env()

    if a.bought:
        hold.add(cfg.holdings_file, a.bought[0], float(a.bought[1]), float(a.bought[2]))
        print(f"Eingetragen: {a.bought[0].upper()} {a.bought[2]} @ {a.bought[1]}")
    elif a.sold:
        print("Ausgetragen." if hold.remove(cfg.holdings_file, a.sold) else "Nicht gefunden.")
    elif a.holdings:
        for s, h in hold.load(cfg.holdings_file).items():
            print(f"{s}: {h['qty']} @ {h['entry']}")
    else:
        # API-Key (nur Leserechte!) -> Bestände werden automatisch gelesen; ohne Key: manuelle Liste
        client = BinanceClient(cfg.api_key, cfg.api_secret, testnet=False)
        adv = Advisor(cfg, client)
        if cfg.api_key and client.withdrawals_enabled():
            print("WARNUNG: Dein API-Key erlaubt Auszahlungen! Erstelle einen Key NUR mit 'Lesen'.\n")
        result = adv.scan()
        report = format_report(*result, cfg, adv.source, adv.notes, adv.eur_rate)
        print(report)
        os.makedirs("data", exist_ok=True)
        with open("data/last_advice.txt", "w", encoding="utf-8") as f:
            f.write(report)
        page = os.path.abspath("data/dashboard.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write(build_dashboard(cfg, *result, source=adv.source, notes=adv.notes, eur_rate=adv.eur_rate, market=adv.market))
        print(f"\nDashboard: {page}")
        if a.open:
            webbrowser.open("file://" + page)
        if a.notify:
            Notifier(cfg.telegram_token, cfg.telegram_chat_id).send(report)
