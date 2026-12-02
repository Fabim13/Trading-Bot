"""Hintergrund-Motor: Markt prüfen, Wächter ausführen – ohne die Oberfläche zu blockieren."""
import logging
import os
import queue
import threading
import time
from dataclasses import dataclass, field

from trading_bot import since

log = logging.getLogger("engine")


@dataclass
class Snapshot:
    ts: float = 0.0
    suggestions: list = field(default_factory=list)
    advices: list = field(default_factory=list)
    overview: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    source: str = ""
    eur_rate: float | None = None
    market: dict = field(default_factory=dict)
    scanned: int = 0
    error: str = ""
    guardian: str = ""          # Statuszeile des Wächters
    cash_usdt: float | None = None   # kaufbares Guthaben im Konto
    track: dict = field(default_factory=dict)          # Vorschlags-Bilanz
    universe: dict = field(default_factory=dict)       # wie viele Coins warum geprüft wurden
    no_buy_reasons: list = field(default_factory=list) # häufigste Gründe, warum kein Kaufvorschlag entstand
    account_rows: list = field(default_factory=list)   # Konto-Diagnose (jeder Bestand + Status)
    pause: object = None                               # Kaufpause durch Schutzregeln: (Grund, bis)
    perf: object = None                                # Depotverlauf (perf.summary)
    coininfo: dict = field(default_factory=dict)       # Kürzel -> CoinInfo (Steckbrief)
    since: object = None                               # „Seit deinem letzten Besuch“ (Titel, Zeilen)


class QueueLogHandler(logging.Handler):
    def __init__(self, q):
        super().__init__(logging.INFO)
        self.q = q

    def emit(self, record):
        self.q.put(("log", record.levelname, time.strftime("%H:%M:%S"), record.getMessage()))


class Engine:
    def __init__(self, cfg, q: queue.Queue):
        self.cfg, self.q = cfg, q
        self.stop_ev, self.refresh_ev = threading.Event(), threading.Event()
        self.reload_flag = True
        self.next_run = 0.0
        self.guardian = None
        self.guard_msg = ""
        self.adv = None
        self.thread = None
        self.lock = threading.RLock()           # Wächter-Lauf und manueller Verkauf ändern dieselbe Schutz-Datei -> nie gleichzeitig

    # ---- Steuerung (aus der Oberfläche) ----
    def start(self):
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def refresh(self):
        self.refresh_ev.set()

    def reload(self, cfg):
        self.cfg, self.reload_flag = cfg, True
        self.refresh_ev.set()

    def sell_now(self, symbol: str):
        """Verkauft den Bestand von `symbol` auf Klick (läuft im Hintergrund, Ergebnis als Meldung)."""
        def work():
            from trading_bot import manual
            try:
                if self.adv is None:
                    self._build()
                with self.lock:
                    state = self.guardian.state if self.guardian else manual.load_state(self.cfg.state_file)
                    res = manual.sell_all(self.adv.client, self.cfg, symbol, state)
                    if res.ok:
                        (self.guardian._save() if self.guardian else manual.save_state(self.cfg.state_file, state))
                if res.ok:
                    log.info("Manueller Verkauf %s: %s", symbol, res.message)
                else:
                    log.warning("Manueller Verkauf %s fehlgeschlagen: %s", symbol, res.message)
                self.q.put(("msg", "Verkauf erledigt" if res.ok else "Verkauf nicht ausgeführt", res.message))
            except Exception as e:
                self.q.put(("msg", "Verkauf nicht ausgeführt", f"Unerwarteter Fehler: {str(e)[:200]}"))
            self.refresh()
        threading.Thread(target=work, daemon=True).start()

    def export_trades(self, path: str, bases):
        """Schreibt Käufe/Verkäufe als CSV (Hintergrund, Ergebnis als Meldung). Nur Lesen."""
        def work():
            from trading_bot import export
            try:
                if self.adv is None:
                    self._build()
                with self.lock:
                    rows = export.collect(self.adv.client, bases)
                n = export.write_csv(path, rows)
                self.q.put(("msg", "Export fertig", f"{n} Einträge gespeichert:\n{path}" if n else f"Keine Käufe/Verkäufe gefunden. Datei gespeichert:\n{path}"))
            except Exception as e:
                self.q.put(("msg", "Export nicht möglich", f"{str(e)[:200]}"))
        threading.Thread(target=work, daemon=True).start()

    def probe(self):
        """Probelauf der Schutzaufträge (Hintergrund): prüft bei Binance, ohne etwas aufzugeben. Ergebnis als ("probe", Liste)."""
        def work():
            from trading_bot import holdings as hold_, probe
            try:
                if self.adv is None:
                    self._build()
                with self.lock:
                    held, _c, _n = hold_.from_exchange(self.adv.client, set(self.cfg.ignore_assets), self.cfg.min_holding_usdt, None, hold_.overrides(self.cfg.holdings_file), hold_.manual_buys(self.cfg.holdings_file))
                    advices = [self.adv.advise_holding(sym, h) for sym, h in held.items()]
                    res = probe.run(self.cfg, self.adv.client, advices, held)
                self.q.put(("probe", res))
            except Exception as ex:
                self.q.put(("msg", "Probelauf nicht möglich", str(ex)[:200]))
        threading.Thread(target=work, daemon=True).start()

    def tax_year(self, year: int, bases):
        """Steuerjahr-Übersicht (Hintergrund, nur Lesen). Ergebnis als Meldung ("taxyear")."""
        def work():
            from trading_bot import holdings
            try:
                if self.adv is None:
                    self._build()
                rate = self.adv.eur_rate or float(self.adv.client.price("EURUSDT"))
                with self.lock:
                    d = holdings.tax_year(self.adv.client, bases, rate, year, self.cfg.tax_days, self.cfg.freigrenze_eur, None, holdings.manual_buys(self.cfg.holdings_file))
                self.q.put(("taxyear", d))
            except Exception as ex:
                self.q.put(("msg", "Steuerjahr-Übersicht nicht möglich", str(ex)[:200]))
        threading.Thread(target=work, daemon=True).start()

    def stop(self):
        self.stop_ev.set()
        self.refresh_ev.set()

    # ---- intern ----
    def _build(self):
        from trading_bot.advisor import Advisor
        from trading_bot.client import BinanceClient
        from trading_bot.guardian import Guardian
        c = self.cfg
        client = BinanceClient(c.api_key, c.api_secret, testnet=False)
        self.adv = Advisor(c, client)
        self.adv.progress = lambda d, t, x: self.q.put(("progress", d, t, x))
        self.guardian, self.guard_msg = None, "Wächter aus (kein API-Key)" if not c.api_key else "Wächter ausgeschaltet"
        if c.run_guardian and c.api_key:
            w = client.withdrawals_enabled()
            if w is None or w:
                self.guard_msg = "WÄCHTER DEAKTIVIERT: API-Key erlaubt Auszahlungen oder ist nicht prüfbar"
                log.error(self.guard_msg)
            else:
                self.guardian = Guardian(c, client)
                self.guard_msg = "Wächter: Testlauf (keine Orders)" if c.dry_run else "Wächter: LIVE (sichert & verkauft, kauft nie)"
        self.reload_flag = False
        self.prev_seen = since.load(self._since_path())     # Zustand des LETZTEN Programmlaufs (bleibt für die ganze Sitzung gleich)

    def _since_path(self):
        return os.path.join(os.path.dirname(self.cfg.holdings_file) or ".", "last_seen.json")

    def _loop(self):
        while not self.stop_ev.is_set():
            snap = Snapshot(ts=time.time())
            try:
                if self.reload_flag:
                    self._build()
                snap_res = self.adv.scan()
                snap.suggestions, snap.advices, snap.overview = snap_res
                snap.notes, snap.source, snap.eur_rate = list(self.adv.notes), self.adv.source, self.adv.eur_rate
                snap.market, snap.scanned = dict(self.adv.market), self.adv.scanned
                snap.cash_usdt = getattr(self.adv, "cash_usdt", None)
                snap.universe = dict(getattr(self.adv, "universe_info", {}) or {})
                snap.track = dict(getattr(self.adv, "track", {}) or {})
                snap.no_buy_reasons = list(getattr(self.adv, "no_buy_reasons", []) or [])
                snap.account_rows = list(getattr(self.adv, "account_rows", []))
                snap.coininfo = dict(getattr(self.adv, "coininfo_map", {}) or {})
                snap.pause = getattr(self.adv, "pause_info", None)
                try:
                    from trading_bot import perf as perf_mod
                    snap.perf = perf_mod.summary(self.adv.history_path(), int(time.time() * 1000))
                except Exception as e3:
                    log.info("Depotverlauf nicht lesbar: %s", str(e3)[:80])
                try:
                    snap.since = since.summarize(self.prev_seen, snap.advices, snap.suggestions)
                    since.save(self._since_path(), snap.advices, snap.suggestions)
                except Exception as e2:
                    log.info("Seit-letztem-Besuch nicht verfügbar: %s", str(e2)[:80])
            except Exception as e:
                log.warning("Aktualisierung fehlgeschlagen: %s", str(e)[:200])
                snap.error = str(e)[:300]
            if self.guardian:
                try:
                    with self.lock:
                        self.guardian.run_once()
                except Exception as e:
                    log.error("Wächter-Fehler: %s", str(e)[:200])
            snap.guardian = self.guard_msg
            if self.guardian is not None and getattr(self.guardian, "unprotected", None):
                snap.guardian += "  ·  ⚠ UNGESCHÜTZT: " + ", ".join(sorted(x[:-4] for x in self.guardian.unprotected))
            self.q.put(("snapshot", snap))
            self.next_run = time.time() + self.cfg.refresh_minutes * 60
            self.refresh_ev.wait(self.cfg.refresh_minutes * 60)
            self.refresh_ev.clear()
