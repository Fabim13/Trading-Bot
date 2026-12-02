import collections
import logging
import logging.handlers
import os
import queue
import socket
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from trading_bot import settings as st
from trading_bot.version import VERSION

from . import theme
from .engine import Engine, QueueLogHandler, Snapshot
from .helptext import HELP
from .settings_view import SettingsView
from .theme import C, font
from .views import DetailDialog, SelfCheckDialog, TaxYearDialog, LogView, MarketView, OverviewView, PositionsView
from .widgets import badge, smooth_text

APP_NAME = "Krypto-Assistent"


def resource(path: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, path)


class MainWindow(tk.Tk):
    def __init__(self, start_engine: bool = True):
        super().__init__()
        self.settings = st.load()
        theme.set_scale(self.settings.get("font_size", "normal"))
        theme.setup(self)
        self.title(APP_NAME)
        self.geometry("1200x820")
        self.minsize(980, 640)
        try:
            self.iconbitmap(resource("assets/icon.ico"))
        except Exception:
            pass
        self.q: queue.Queue = queue.Queue()
        self.cfg = st.to_config(self.settings)
        self.engine = Engine(self.cfg, self.q)
        self.snap: Snapshot | None = None
        self.log_ring: collections.deque = collections.deque(maxlen=400)
        self._alert_keys = None            # erster Lauf: nur merken, nichts melden
        self._last_crash_dialog = 0.0
        self.known_buys, self._first = set(), True
        self.details: dict = {}
        self._build()
        self.settingsv.load(self.settings)
        self.after(300, self._poll)
        self.after(1000, self._tick)
        self.protocol("WM_DELETE_WINDOW", self._close)
        if start_engine and self.cfg.update_check:
            threading.Thread(target=self._check_update, daemon=True).start()
        if start_engine:
            if not self.settings["first_run_done"]:
                self.after(400, self._wizard)
            else:
                self.engine.start()

    def make_backup(self):
        from tkinter import filedialog
        from trading_bot import backup
        path = filedialog.asksaveasfilename(title="Sicherung speichern", defaultextension=".zip", initialfile="krypto-sicherung.zip", filetypes=[("ZIP-Datei", "*.zip")])
        if not path:
            return
        try:
            names = backup.create(path, st.app_dir())
            messagebox.showinfo("Sicherung", f"{len(names)} Datei(en) gesichert:\n{path}\n\nOhne API-Schlüssel – die musst du nach einer Neuinstallation neu eintragen.")
        except OSError as e:
            messagebox.showwarning("Sicherung", f"Konnte nicht gespeichert werden: {e}")

    def restore_backup(self):
        from tkinter import filedialog
        from trading_bot import backup
        path = filedialog.askopenfilename(title="Sicherung wiederherstellen", filetypes=[("ZIP-Datei", "*.zip")])
        if not path:
            return
        if not messagebox.askyesno("Wiederherstellen", "Einstellungen und Daten aus der Sicherung übernehmen?\nVorhandene Dateien werden als „.vorher“ behalten, API-Schlüssel bleiben unverändert."):
            return
        try:
            done = backup.restore(path, st.app_dir())
        except (OSError, ValueError) as e:
            messagebox.showwarning("Wiederherstellen", f"Die Sicherung konnte nicht gelesen werden: {e}")
            return
        self.settings = st.load()
        self.settingsv.load(self.settings)
        self.apply_settings(self.settings)
        messagebox.showinfo("Wiederherstellen", f"{len(done)} Datei(en) wiederhergestellt. Schriftgröße wirkt nach einem Neustart.")

    def savings_path(self) -> str:
        return os.path.join(os.path.dirname(self.cfg.holdings_file) or ".", "savings.json")

    def savings_status(self):
        from trading_bot import savings
        c = self.cfg
        return savings.status(c.savings_on, c.savings_eur, c.savings_days, self.savings_path(), int(time.time() * 1000))

    def savings_done(self, snooze: bool = False):
        from trading_bot import savings
        (savings.snooze if snooze else savings.mark_done)(self.savings_path(), int(time.time() * 1000))
        if self.snap is not None:
            self.overview.render(self.snap, self.cfg)

    def brake_on(self) -> bool:
        return os.path.exists(self.cfg.stop_file)

    def _toggle_brake(self):
        """Notbremse: legt die STOP-Datei an bzw. entfernt sie. Solange sie existiert, sendet der Wächter keine Aufträge (bestehende Schutzaufträge bei Binance bleiben liegen)."""
        try:
            if self.brake_on():
                os.remove(self.cfg.stop_file)
            else:
                if not messagebox.askyesno("Wächter pausieren", "Der Wächter sendet dann keine neuen Aufträge mehr und verkauft nichts.\nBereits bei Binance liegende Schutzaufträge bleiben bestehen.\n\nJetzt pausieren?"):
                    return
                os.makedirs(os.path.dirname(self.cfg.stop_file) or ".", exist_ok=True)
                with open(self.cfg.stop_file, "w", encoding="utf-8") as f:
                    f.write("Pause durch Notbremse\n")
        except OSError as e:
            messagebox.showwarning("Wächter", f"Konnte nicht geschaltet werden: {e}")
        self._brake_label()

    def _brake_label(self):
        on = self.brake_on()
        self.brake_btn.configure(text="▶ Wächter fortsetzen" if on else "⏸ Wächter pausieren")
        if on:
            self.set_status("Wächter: PAUSIERT (Notbremse) – sendet keine Aufträge")

    def mark_done(self, key: str, value: bool = True):
        """Merkt sich einen erledigten Schritt der Erste-Schritte-Liste und aktualisiert die Übersicht."""
        if self.settings.get(key) == value:
            return
        self.settings[key] = value
        try:
            st.save(self.settings)
        except OSError:
            pass
        if self.snap is not None:
            self.overview.render(self.snap, self.cfg)

    def report_callback_exception(self, exc, val, tb):
        """Unerwarteter Fehler in einer Oberflächen-Aktion: ins Protokoll schreiben, verständlich melden, Fehlerbericht anbieten
        (die .exe hat keine Konsole – ohne das würde der Fehler unsichtbar bleiben)."""
        import traceback
        logging.getLogger("app").error("Unerwarteter Fehler: %s", "".join(traceback.format_exception(exc, val, tb))[-1800:])
        if time.time() - self._last_crash_dialog < 20:
            return                                           # nicht bei jeder Folgemeldung ein Fenster
        self._last_crash_dialog = time.time()
        try:
            if messagebox.askyesno("Unerwarteter Fehler", "Es ist ein unerwarteter Fehler aufgetreten. Das Programm läuft weiter, einzelne Funktionen können aber gestört sein.\n\n"
                                   f"Kurz: {str(val)[:150]}\n\nSoll ein Fehlerbericht (ohne API-Schlüssel) gespeichert werden, den du weitergeben kannst?"):
                self.save_report()
        except Exception:
            pass

    def save_report(self):
        from tkinter import filedialog
        from trading_bot import report
        path = filedialog.asksaveasfilename(title="Fehlerbericht speichern", defaultextension=".txt", initialfile="krypto-fehlerbericht.txt", filetypes=[("Textdatei", "*.txt")])
        if not path:
            return
        try:
            txt = report.build(self.settings, list(self.log_ring), self.snap)
            with open(path, "w", encoding="utf-8") as f:
                f.write(txt)
            messagebox.showinfo("Fehlerbericht", f"Gespeichert:\n{path}\n\nDie Datei enthält keine API-Schlüssel. Du entscheidest, wem du sie gibst.")
        except OSError as e:
            messagebox.showwarning("Fehlerbericht", f"Konnte nicht gespeichert werden: {e}")

    def _check_update(self):
        from trading_bot import updater
        res = updater.check()
        if res:
            self.q.put(("update", res[0], res[1]))

    def _show_update(self, ver, url):
        import webbrowser
        bar = tk.Frame(self, bg=C["accbg"])
        bar.pack(fill="x", before=self.winfo_children()[0])
        tk.Label(bar, text=f"🆕 Neue Version {ver} verfügbar (du hast {VERSION}).", font=font(10, "bold"), fg=C["acc"], bg=C["accbg"], padx=14, pady=6).pack(side="left")
        ttk.Button(bar, text="Zur Download-Seite", command=lambda: webbrowser.open(url)).pack(side="left", padx=6, pady=4)
        ttk.Button(bar, text="Später", command=bar.destroy).pack(side="right", padx=10, pady=4)

    # ---------- Aufbau ----------
    def _build(self):
        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=20, pady=(14, 4))
        left = tk.Frame(head, bg=C["bg"])
        left.pack(side="left")
        tk.Label(left, text=APP_NAME, font=font(18, "bold"), fg=C["text"], bg=C["bg"]).pack(anchor="w")
        self.sub = tk.Label(left, text="Starte …", font=font(9), fg=C["mute"], bg=C["bg"])
        self.sub.pack(anchor="w")
        self.badges = tk.Frame(left, bg=C["bg"])
        self.badges.pack(anchor="w", pady=(6, 0))
        ttk.Button(head, text="Jetzt aktualisieren", style="Accent.TButton", command=self._refresh).pack(side="right", anchor="n", pady=4)
        self.brake_btn = ttk.Button(head, text="⏸ Wächter pausieren", command=self._toggle_brake)
        self.brake_btn.pack(side="right", anchor="n", pady=4, padx=8)
        self.prog = ttk.Progressbar(self, mode="determinate", maximum=100)
        self.prog.pack(fill="x", padx=20, pady=(2, 6))
        foot = tk.Frame(self, bg=C["card"])
        foot.pack(fill="x", side="bottom")
        self.foot_l = tk.Label(foot, text="", font=font(9), fg=C["mute"], bg=C["card"], padx=16, pady=6)
        self.foot_l.pack(side="left")
        self.foot_r = tk.Label(foot, text="", font=font(9), fg=C["mute"], bg=C["card"], padx=16)
        self.foot_r.pack(side="right")
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=14, pady=(0, 6))
        self.overview, self.market = OverviewView(self.nb, self), MarketView(self.nb, self)
        self.positions, self.logv, self.settingsv = PositionsView(self.nb, self), LogView(self.nb, self), SettingsView(self.nb, self)
        self.helpv = self._help_view(self.nb)
        for w, t in ((self.overview, "Übersicht"), (self.market, "Märkte"), (self.positions, "Positionen"), (self.logv, "Protokoll"),
                     (self.settingsv, "Einstellungen"), (self.helpv, "Hilfe")):
            self.nb.add(w, text="  " + t + "  ")
        self._badges()
        root = logging.getLogger()
        root.setLevel(logging.INFO)
        root.addHandler(QueueLogHandler(self.q))
        try:
            fh = logging.handlers.RotatingFileHandler(os.path.join(st.app_dir(), "data", "app.log"), maxBytes=500_000, backupCount=2, encoding="utf-8")
            fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            root.addHandler(fh)
        except OSError:
            pass

    def _help_view(self, parent):
        f = tk.Frame(parent, bg=C["bg"])
        box = tk.Frame(f, bg=C["card"], highlightthickness=1, highlightbackground=C["line"])
        box.pack(fill="both", expand=True, padx=14, pady=14)
        t = tk.Text(box, bg=C["card"], fg=C["text"], bd=0, padx=26, pady=18, wrap="word", font=font(10), cursor="arrow", spacing3=4)
        sb = ttk.Scrollbar(box, command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        t.tag_configure("h1", font=font(18, "bold"), spacing1=4, spacing3=10)
        t.tag_configure("h2", font=font(12, "bold"), foreground=C["acc"], spacing1=18, spacing3=6)
        t.tag_configure("p", spacing3=6)
        t.tag_configure("li", lmargin1=18, lmargin2=34, spacing3=3)
        t.tag_configure("warn", lmargin1=18, lmargin2=34, foreground=C["warn"], spacing3=4)
        for tag, text in HELP:
            t.insert("end", text + "\n", tag)
        t.configure(state="disabled")
        smooth_text(t)
        return f

    # ---------- Zustand ----------
    def _badges(self):
        for w in self.badges.winfo_children():
            w.destroy()
        c = self.cfg
        badge(self.badges, "Du kaufst selbst", "acc").pack(side="left", padx=(0, 6))
        if c.api_key and c.run_guardian:
            badge(self.badges, "Wächter: Testlauf" if c.dry_run else "Wächter: LIVE", "warn" if c.dry_run else "pos").pack(side="left", padx=3)
        elif not c.api_key:
            badge(self.badges, "ohne Binance-Konto", "mute").pack(side="left", padx=3)
        if self.snap and self.snap.market.get("fear_greed") is not None:
            fg = self.snap.market["fear_greed"]
            badge(self.badges, f"Stimmung {fg}/100", "pos" if fg <= 40 else "neg" if fg > 60 else "mute").pack(side="left", padx=3)
        if self.snap and self.snap.market.get("breadth") is not None:
            b = self.snap.market["breadth"]
            badge(self.badges, f"Marktbreite {b * 100:.0f} %", "pos" if b > 0.6 else "neg" if b < 0.3 else "mute").pack(side="left", padx=3)
        if self.snap and self.snap.market.get("btc_up") is not None:
            up = self.snap.market["btc_up"]
            badge(self.badges, "Bitcoin ↑" if up else "Bitcoin ↓", "pos" if up else "neg").pack(side="left", padx=3)

    def set_status(self, text):
        self.foot_l.configure(text=text)

    def apply_settings(self, s):
        st.save(s)
        self.settings, self.cfg = s, st.to_config(s)
        if sys.platform == "win32" and getattr(sys, "frozen", False):                # Autostart-Eintrag an die Einstellung anpassen
            from trading_bot import autostart
            if autostart.apply(bool(s.get("autostart"))) is False and s.get("autostart"):
                messagebox.showwarning("Autostart", "Der Autostart konnte nicht eingerichtet werden.")
        self.settingsv.load(s)
        self._badges()
        if self.engine.thread is None:
            self.engine.cfg = self.cfg
            self.engine.start()
        else:
            self.engine.reload(self.cfg)

    def _refresh(self):
        if self.engine.thread is None:
            return
        self.set_status("Aktualisiere …")
        self.engine.refresh()

    def show_detail(self, symbol):
        d = self.details.get(symbol)
        if d:
            DetailDialog(self, d)

    def _wizard(self):
        from .wizard import Wizard
        Wizard(self, lambda s: self.apply_settings(s))

    # ---------- Datenfluss ----------
    def _poll(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "snapshot":
                    self.apply_snapshot(m[1])
                elif m[0] == "progress":
                    _, d, t, txt = m
                    self.prog["value"] = (d / t * 100) if t else 0
                    self.set_status(f"{txt} {d}/{t}")
                elif m[0] == "log":
                    self.logv.add(m[1], m[2], m[3])
                    self.log_ring.append(f"{m[2]} {m[1]:7} {m[3]}")
                elif m[0] == "probe":
                    from trading_bot import probe
                    self.set_status("")
                    self.mark_done("probe_done")
                    SelfCheckDialog(self, m[1], title="Probelauf der Schutzaufträge", head="Würde Binance die Schutzaufträge annehmen?", summary=probe.summary(m[1]),
                                    foot="Es wurde nichts aufgegeben – Binance hat die Aufträge nur geprüft.")
                elif m[0] == "taxyear":
                    self.set_status("")
                    TaxYearDialog(self, m[1])
                elif m[0] == "selfcheck":
                    self.set_status("")
                    self.mark_done("selfcheck_done")
                    SelfCheckDialog(self, m[1])
                elif m[0] == "update":
                    self._show_update(m[1], m[2])
                elif m[0] == "msg":
                    messagebox.showinfo(m[1], m[2])
                    self.set_status("")
        except queue.Empty:
            pass
        self.after(250, self._poll)

    def apply_snapshot(self, snap: Snapshot):
        self.snap = snap
        self.prog["value"] = 0
        self._build_details(snap)
        self.overview.render(snap, self.cfg)
        self.market.render(snap)
        self.positions.render(snap, self.cfg)
        self.logv.render_trades(self.cfg)
        self.logv.render_track(snap.track)
        self._badges()
        self.sub.configure(text=f"Stand {time.strftime('%d.%m.%Y %H:%M', time.localtime(snap.ts))}  ·  {snap.scanned} Coins geprüft{(' (' + ('Top ' + str(snap.universe.get('wanted')) if snap.universe.get('mode') == 'auto' else 'eigene Liste') + ')') if snap.universe else ''}  ·  Bestände: {snap.source or 'manuell'}")
        self.set_status(snap.guardian)
        self._brake_label()
        if self.cfg.notify_popup:
            from trading_bot import alerts
            from . import popup
            try:
                ev, self._alert_keys = alerts.events(self._alert_keys, snap.advices, snap.suggestions, self.savings_status())
                if ev:
                    popup.show(self, ev)
            except Exception as e:
                from trading_bot.logutil import warn_once
                warn_once(logging.getLogger("app"), "popup", "Hinweisfenster nicht anzeigbar: %s", str(e)[:80])
        new = {s.symbol for s in snap.suggestions} - self.known_buys
        if new and not self._first:
            self.bell()
            self.title(f"(!) {APP_NAME} – neuer Kaufvorschlag")
        elif not new:
            self.title(APP_NAME)
        self.known_buys, self._first = {s.symbol for s in snap.suggestions}, False

    def _build_details(self, snap):
        d = {}
        for o in snap.overview:
            d[o.symbol] = dict(symbol=o.symbol, price=o.price, signal=o.action, score=o.score, spark=o.spark, factors=o.factors,
                               prob=o.prob, ev=o.ev_pct, change=o.change_pct if o.price else None, volume=o.volume)
        for s in snap.suggestions:
            d[s.symbol] = dict(symbol=s.symbol, price=s.price, signal="KAUFEN", score=s.score, spark=s.spark, factors=s.factors, prob=s.prob,
                               ev=s.ev_pct, model=s.model_metrics, range=(s.range_low, s.range_high) if s.range_low else None, hold=s.lt, edge=s.edge)
        for a in snap.advices:
            d[a.symbol] = dict(symbol=a.symbol, price=a.price, signal=a.action, score=a.hold.score if a.hold else 0, spark=a.spark, factors=[], hold=a.hold)
        for sym, dd in d.items():
            dd["info"] = (snap.coininfo or {}).get(sym[:-4])
        self.details = d

    def _tick(self):
        t = self.engine.next_run
        if t and self.engine.thread:
            left = max(0, int(t - time.time()))
            self.foot_r.configure(text=f"nächste Aktualisierung in {left // 60}:{left % 60:02d}")
        self.after(1000, self._tick)

    def _close(self):
        c = self.cfg
        live = c.api_key and c.run_guardian and not c.dry_run
        msg = ("Beenden? Der Wächter stoppt dann. Bereits bei Binance hinterlegte Stop-Loss/Take-Profit-Aufträge bleiben aktiv."
               if live else "Krypto-Assistent beenden?")
        if messagebox.askyesno(APP_NAME, msg):
            self.engine.stop()
            self.destroy()


def _single_instance():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 48765))
        s.listen(1)
        return s
    except OSError:
        return None


def run(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    if "--selftest" in argv:                      # Oberfläche aufbauen, Demo-Daten rendern, beenden (für CI)
        from .demo import demo_snapshot
        w = MainWindow(start_engine=False)
        w.apply_snapshot(demo_snapshot())
        w.update_idletasks()
        w.update()
        ok = bool(w.market.tv.get_children()) and bool(w.details)
        from trading_bot.secure_store import protect, unprotect
        blob = protect("geheim-äöü-123")                 # auf Windows muss echte DPAPI-Verschlüsselung greifen
        ok = ok and unprotect(blob) == "geheim-äöü-123" and (sys.platform != "win32" or blob.startswith("dpapi:"))
        w.destroy()
        print("SELFTEST OK" if ok else "SELFTEST FEHLER")
        return 0 if ok else 1
    lock = _single_instance()
    if lock is None:
        r = tk.Tk(); r.withdraw()
        messagebox.showinfo(APP_NAME, "Der Krypto-Assistent läuft bereits.")
        return 0
    def _thread_hook(args):                          # Fehler in Hintergrund-Threads nicht verschlucken
        logging.getLogger("app").error("Fehler im Hintergrund-Thread %s: %s", getattr(args.thread, "name", "?"), args.exc_value)
    threading.excepthook = _thread_hook
    w = MainWindow()
    if "--minimiert" in argv:
        w.iconify()                                  # Autostart: leise im Hintergrund starten
    w.mainloop()
    return 0
