"""Krypto-Assistent als Programm: lokaler Mini-Server + Dashboard-Fenster, aktualisiert sich selbst.
Start per Doppelklick (KryptoAssistent.exe) oder `python app.py`. Kauft NIE selbst."""
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger("app")


def base_dir() -> str:
    return os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))


class AppState:
    def __init__(self):
        self.html = "<meta charset=utf-8><meta http-equiv=refresh content=2><body style='font:16px system-ui;padding:40px'>Krypto-Assistent lädt …"
        self.version = 0
        self.lock = threading.Lock()
        self.refresh_now = threading.Event()
        self.stop = threading.Event()

    def set(self, html: str):
        with self.lock:
            self.html, self.version = html, self.version + 1


def error_page(msg: str, retry_s: int = 30) -> str:
    from html import escape
    return (f"<!doctype html><meta charset=utf-8><meta http-equiv=refresh content={retry_s}><title>Krypto-Assistent</title>"
            "<body style='font:16px system-ui;max-width:640px;margin:60px auto;padding:0 16px'><h2>Daten gerade nicht abrufbar</h2>"
            f"<p>{escape(msg)}</p><p>Der Assistent versucht es automatisch erneut. Prüfe Internet/VPN und die .env-Einstellungen.</p>"
            "<p><a href=/refresh>Jetzt erneut versuchen</a></p>")


def make_handler(state: AppState):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # kein Konsolen-Spam
            pass

        def _send(self, body: str, code=200):
            b = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path.startswith("/refresh"):
                v = state.version
                state.refresh_now.set()
                for _ in range(100):                 # bis zu 20 s auf die neue Version warten
                    if state.version != v or state.stop.is_set():
                        break
                    time.sleep(0.2)
                self.send_response(303); self.send_header("Location", "/"); self.end_headers()
            elif self.path.startswith("/quit"):
                state.stop.set(); state.refresh_now.set()      # erst Signal setzen, dann antworten
                self._send("<meta charset=utf-8><body style='font:16px system-ui;padding:40px'>Krypto-Assistent beendet. Du kannst dieses Fenster schließen.")
            elif self.path in ("/", "/index.html"):
                with state.lock:
                    html = state.html
                self._send(html)
            else:
                self._send("Nicht gefunden", 404)
    return H


def worker(state: AppState, scan_fn, guard_fn, interval_s: int):
    while not state.stop.is_set():
        try:
            state.set(scan_fn())
        except Exception as e:  # Netzwerkfehler etc. -> freundliche Seite, später erneut versuchen
            log.warning("Aktualisierung fehlgeschlagen: %s", e)
            state.set(error_page(str(e)[:300]))
        if guard_fn:
            try:
                guard_fn()
            except Exception as e:
                log.error("Wächter-Fehler: %s", e)
        state.refresh_now.wait(interval_s)
        state.refresh_now.clear()


def serve(cfg, state: AppState, port: int):
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def open_window(url: str):
    """Öffnet das Dashboard möglichst als eigenes App-Fenster (Edge/Chrome --app), sonst im Browser."""
    cands = [shutil.which("msedge"), shutil.which("chrome"),
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    for exe in cands:
        if exe and os.path.exists(exe):
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=1200,900"])
                return
            except OSError:
                pass
    webbrowser.open(url)


def build_scan_fn(cfg):
    from trading_bot.advisor import Advisor
    from trading_bot.client import BinanceClient
    from trading_bot.dashboard import build_dashboard
    client = BinanceClient(cfg.api_key, cfg.api_secret, testnet=False)

    def scan():
        adv = Advisor(cfg, client)
        result = adv.scan()
        return build_dashboard(cfg, *result, source=adv.source, notes=adv.notes, eur_rate=adv.eur_rate,
                               live=True, refresh_seconds=60, market=adv.market)
    return scan


def build_guard_fn(cfg):
    if not (cfg.run_guardian and cfg.api_key):
        return None
    from trading_bot.guardian import Guardian
    g = Guardian(cfg)
    if cfg.require_no_withdrawal_key and not cfg.use_testnet:
        w = g.client.withdrawals_enabled()
        if w is None or w:
            print("WÄCHTER DEAKTIVIERT: API-Key erlaubt Auszahlungen oder ist nicht prüfbar. "
                  "Erstelle einen Key nur mit 'Lesen' + 'Spot-Handel'.")
            return None
    print("Wächter aktiv – " + ("TESTLAUF (DRY_RUN=true): es werden keine Orders gesendet." if cfg.dry_run
                               else "LIVE: sichert/verkauft auf deinem Konto (kauft nie)."))
    return g.run_once


def main():
    os.chdir(base_dir())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not os.path.exists(".env"):                       # Erststart: Vorlage anlegen
        tpl = os.path.join(getattr(sys, "_MEIPASS", base_dir()), ".env.example")
        if os.path.exists(tpl):
            shutil.copy(tpl, ".env")
            print("Erststart: Die Datei .env wurde neben dem Programm angelegt. Dort Budget/API-Key eintragen.")
    from trading_bot.config import Config
    cfg = Config.from_env()
    url = f"http://127.0.0.1:{cfg.port}/"
    state = AppState()
    try:
        serve(cfg, state, cfg.port)
    except OSError:
        print("Läuft bereits – öffne vorhandenes Fenster.")
        open_window(url)
        return
    print(f"Krypto-Assistent läuft: {url}\nDieses Fenster geöffnet lassen. Beenden: Fenster schließen oder im Dashboard 'Beenden'.")
    threading.Thread(target=worker, args=(state, build_scan_fn(cfg), build_guard_fn(cfg), cfg.refresh_minutes * 60),
                     daemon=True).start()
    open_window(url)
    try:
        while not state.stop.is_set():
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    print("Beendet. Bereits gesetzte Stop-Aufträge bleiben bei Binance aktiv.")


if __name__ == "__main__":
    main()
