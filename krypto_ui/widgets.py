import sys
from trading_bot.fmt import price as _price, qty as _qty
from trading_bot.plain import TIPS
import tkinter as tk
from tkinter import ttk

from .theme import C, blend, font


class Card(tk.Frame):
    """Karte mit dünnem Rand."""
    def __init__(self, parent, bg=None, accent=None, **kw):
        super().__init__(parent, bg=bg or C["card"], highlightthickness=1, highlightbackground=accent or C["line"],
                         highlightcolor=accent or C["line"], **kw)


def label(parent, text="", size=10, weight="normal", fg=None, bg=None, **kw):
    return tk.Label(parent, text=text, font=font(size, weight), fg=fg or C["text"], bg=bg or parent["bg"], **kw)


def badge(parent, text, kind="acc"):
    fg = {"acc": C["acc"], "pos": C["pos"], "neg": C["neg"], "warn": C["warn"], "mute": C["mute"]}[kind]
    bg = {"acc": C["accbg"], "pos": C["posbg"], "neg": C["negbg"], "warn": C["warnbg"], "mute": C["card2"]}[kind]
    return tk.Label(parent, text=text, font=font(9, "bold"), fg=fg, bg=bg, padx=9, pady=2)


def signed_color(v: float) -> str:
    return C["pos"] if v > 0 else C["neg"] if v < 0 else C["mute"]


def draw_spark(cv: tk.Canvas, vals, w, h, bg=None):
    cv.delete("all")
    if len(vals) < 2:
        return
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1.0
    pts = [(1 + i * (w - 2) / (len(vals) - 1), h - 3 - (v - lo) / rng * (h - 6)) for i, v in enumerate(vals)]
    col = C["pos"] if vals[-1] >= vals[0] else C["neg"]
    fill = blend(col, bg or cv["bg"], 0.84)
    cv.create_polygon([(1, h)] + pts + [(w - 1, h)], fill=fill, outline="")
    cv.create_line([c for p in pts for c in p], fill=col, width=2, smooth=True)


def spark(parent, vals, w=130, h=40):
    cv = tk.Canvas(parent, width=w, height=h, bg=parent["bg"], highlightthickness=0)
    draw_spark(cv, vals, w, h)
    return cv


def levels(parent, stop, entry, price, tp, w=320):
    """Balken Stop ── Einstieg ── Ziel mit Markierung für den aktuellen Kurs."""
    bg = parent["bg"]
    h = 38
    cv = tk.Canvas(parent, width=w, height=h, bg=bg, highlightthickness=0)
    lo, hi = min(stop, price) * 0.998, max(tp, price) * 1.002
    x = lambda v: 4 + max(0.0, min(1.0, (v - lo) / (hi - lo))) * (w - 8)
    cv.create_rectangle(4, 8, w - 4, 16, fill=C["card2"], outline="")
    cv.create_rectangle(4, 8, x(entry), 16, fill=blend(C["neg"], bg, 0.62), outline="")
    cv.create_rectangle(x(entry), 8, w - 4, 16, fill=blend(C["pos"], bg, 0.62), outline="")
    cv.create_line(x(entry), 5, x(entry), 19, fill=C["mute"], width=2)
    cv.create_rectangle(x(price) - 2, 4, x(price) + 2, 20, fill=C["acc"], outline="")
    cv.create_text(4, 30, text=f"Stop {fmt_price(stop)}", anchor="w", fill=C["neg"], font=font(8))
    cv.create_text(w / 2, 30, text=f"Jetzt {fmt_price(price)}", fill=C["mute"], font=font(8))
    cv.create_text(w - 4, 30, text=f"Ziel {fmt_price(tp)}", anchor="e", fill=C["pos"], font=font(8))
    return cv


_SCROLLERS: dict = {}          # Widget -> Scroller (ScrollFrame bzw. Text)
_WHEEL_INSTALLED = False


def _wheel_pixels(e) -> float:
    """Mausrad-Ereignis -> Pixel (auch kleine Touchpad-/Präzisions-Deltas werden nicht mehr verworfen)."""
    if getattr(e, "num", 0) == 4:                      # Linux: Button-4/5
        return -60.0
    if getattr(e, "num", 0) == 5:
        return 60.0
    if sys.platform == "darwin":
        return -e.delta * 4.0
    return -e.delta * 0.5                              # Windows: 120 pro Raste = 60 Pixel


def _find_scroller(widget):
    w = widget
    while w is not None:
        sc = _SCROLLERS.get(w)
        if sc:
            return sc
        w = getattr(w, "master", None)
    return None


def _on_wheel(e):
    try:
        w = e.widget.winfo_containing(e.x_root, e.y_root) or e.widget
    except (tk.TclError, KeyError, AttributeError):
        return None
    if w.winfo_class() in ("Treeview", "Listbox", "TCombobox", "TSpinbox"):
        return None                                    # diese scrollen selbst
    sc = _find_scroller(w)
    if sc:
        sc.scroll_by(_wheel_pixels(e))
        return "break"
    return None


def _install_wheel(root):
    global _WHEEL_INSTALLED
    if _WHEEL_INSTALLED:
        return
    _WHEEL_INSTALLED = True
    for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_all(ev, _on_wheel, add="+")
        root.bind_class("Text", ev, _on_wheel)         # Text-Felder (Hilfe, Protokoll) ebenfalls weich scrollen


class _SmoothScroll:
    """Gleitendes Scrollen: Mausrad-Pixel werden gesammelt und in kleinen Schritten abgearbeitet."""

    def __init__(self, widget, apply):
        self.widget, self.apply, self.pending, self.running = widget, apply, 0.0, False

    def scroll_by(self, px: float):
        self.pending = max(-2500.0, min(2500.0, self.pending + px))
        if not self.running:
            self.running = True
            self.widget.after(0, self._tick)

    def _tick(self):
        try:
            if abs(self.pending) < 1:
                self.pending, self.running = 0.0, False
                return
            step = int(self.pending * 0.35) or (1 if self.pending > 0 else -1)
            self.pending -= step
            self.apply(step)
            self.widget.after(12, self._tick)
        except tk.TclError:                            # Fenster wurde inzwischen geschlossen
            self.running = False


class ScrollFrame(tk.Frame):
    """Scrollbarer Bereich; `inner` nimmt die Inhalte auf. Mausrad: weich, pixelgenau, auch über Kind-Elementen."""
    def __init__(self, parent, bg=None):
        super().__init__(parent, bg=bg or C["bg"])
        self.cv = tk.Canvas(self, bg=bg or C["bg"], highlightthickness=0, yscrollincrement=1)   # 1 "Einheit" = 1 Pixel
        sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.inner = tk.Frame(self.cv, bg=bg or C["bg"])
        self._win = self.cv.create_window((0, 0), window=self.inner, anchor="nw")
        self.cv.configure(yscrollcommand=sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self._win, width=e.width))
        self._smooth = _SmoothScroll(self, lambda n: self.cv.yview_scroll(n, "units"))
        _SCROLLERS[self] = self
        _install_wheel(self)

    def scroll_by(self, px: float):
        if self.inner.winfo_reqheight() > self.cv.winfo_height():       # nur scrollen, wenn Inhalt größer als der Bereich ist
            self._smooth.scroll_by(px)

    def clear(self):
        for c in self.inner.winfo_children():
            c.destroy()


def smooth_text(text: tk.Text):
    """Registriert ein Text-Feld für weiches Mausrad-Scrollen."""
    sm = _SmoothScroll(text, lambda n: text.yview_scroll(n, "pixels"))
    sm.scroll = sm.scroll_by
    _SCROLLERS[text] = type("T", (), {"scroll_by": staticmethod(sm.scroll_by)})()
    _install_wheel(text)


class CardGrid(tk.Frame):
    """Ordnet Karten in so vielen Spalten an, wie in die Breite passen."""
    def __init__(self, parent, min_w=390):
        super().__init__(parent, bg=parent["bg"])
        self.min_w, self.cards, self._cols = min_w, [], 0
        self.bind("<Configure>", lambda e: self.relayout(e.width))

    def add(self, card):
        self.cards.append(card)

    def relayout(self, width=None, force=False):
        width = width or self.winfo_width()
        cols = max(1, width // self.min_w)
        if cols == self._cols and not force:
            return
        self._cols = cols
        for i in range(8):
            self.columnconfigure(i, weight=1 if i < cols else 0, uniform="g" if i < cols else "")
        for i, c in enumerate(self.cards):
            c.grid(row=i // cols, column=i % cols, sticky="nsew", padx=6, pady=6)


def fmt_price(p: float) -> str:
    return _price(p)


def fmt_qty(q: float) -> str:
    return _qty(q)


class Tooltip:
    """Kurze Erklärung beim Darüberfahren mit der Maus (erscheint nach 0,4 s, verschwindet beim Verlassen)."""
    def __init__(self, widget, text: str, wrap: int = 340):
        self.w, self.text, self.wrap, self.win, self._job = widget, text, wrap, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<Destroy>", self._leave, add="+")

    def _enter(self, _e=None):
        self._leave()
        self._job = self.w.after(400, self._show)

    def _show(self):
        self._job = None
        try:
            x, y = self.w.winfo_rootx() + 12, self.w.winfo_rooty() + self.w.winfo_height() + 6
            self.win = tk.Toplevel(self.w)
            self.win.overrideredirect(True)
            self.win.attributes("-topmost", True)
            tk.Label(self.win, text=self.text, font=font(9), fg=C["text"], bg=C["card2"], justify="left", wraplength=self.wrap, padx=10, pady=6,
                     highlightthickness=1, highlightbackground=C["acc"]).pack()
            self.win.geometry(f"+{x}+{y}")
        except tk.TclError:
            self.win = None

    def _leave(self, _e=None):
        if self._job:
            try:
                self.w.after_cancel(self._job)
            except (tk.TclError, ValueError):
                pass
            self._job = None
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None


def tip(widget, text: str | None):
    if text:
        Tooltip(widget, text)
    return widget


def kv_row(parent, key, value, color=None, bold=False, bg=None):
    bg = bg or parent["bg"]
    tk.Frame(parent, height=1, bg=C["line"]).pack(fill="x")
    r = tk.Frame(parent, bg=bg)
    r.pack(fill="x", pady=5)
    lab = tk.Label(r, text=key, font=font(9), fg=C["mute"], bg=bg)
    lab.pack(side="left")
    tip(lab, TIPS.get(key))
    tk.Label(r, text=value, font=font(10, "bold" if bold else "normal"), fg=color or C["text"], bg=bg).pack(side="right")
    return r
