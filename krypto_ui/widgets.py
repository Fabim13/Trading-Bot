import tkinter as tk
from tkinter import ttk

from . import theme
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
    cv.create_text(4, 30, text=f"Stop {stop:,.4f}", anchor="w", fill=C["neg"], font=font(8))
    cv.create_text(w / 2, 30, text=f"Jetzt {price:,.4f}", fill=C["mute"], font=font(8))
    cv.create_text(w - 4, 30, text=f"Ziel {tp:,.4f}", anchor="e", fill=C["pos"], font=font(8))
    return cv


class ScrollFrame(tk.Frame):
    """Scrollbarer Bereich; `inner` nimmt die Inhalte auf."""
    def __init__(self, parent, bg=None):
        super().__init__(parent, bg=bg or C["bg"])
        self.cv = tk.Canvas(self, bg=bg or C["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.inner = tk.Frame(self.cv, bg=bg or C["bg"])
        self._win = self.cv.create_window((0, 0), window=self.inner, anchor="nw")
        self.cv.configure(yscrollcommand=sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self._win, width=e.width))
        for w in (self.cv, self.inner):
            w.bind("<Enter>", self._bind_wheel)
            w.bind("<Leave>", self._unbind_wheel)

    def _bind_wheel(self, _):
        self.cv.bind_all("<MouseWheel>", lambda e: self.cv.yview_scroll(int(-e.delta / 120), "units"))
        self.cv.bind_all("<Button-4>", lambda e: self.cv.yview_scroll(-3, "units"))
        self.cv.bind_all("<Button-5>", lambda e: self.cv.yview_scroll(3, "units"))

    def _unbind_wheel(self, _):
        for s in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.cv.unbind_all(s)

    def clear(self):
        for c in self.inner.winfo_children():
            c.destroy()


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
    if p >= 1000:
        return f"{p:,.2f}"
    if p >= 1:
        return f"{p:,.4f}"
    return f"{p:.6f}".rstrip("0").rstrip(".") if p else "0"


def kv_row(parent, key, value, color=None, bold=False, bg=None):
    bg = bg or parent["bg"]
    tk.Frame(parent, height=1, bg=C["line"]).pack(fill="x")
    r = tk.Frame(parent, bg=bg)
    r.pack(fill="x", pady=5)
    tk.Label(r, text=key, font=font(9), fg=C["mute"], bg=bg).pack(side="left")
    tk.Label(r, text=value, font=font(10, "bold" if bold else "normal"), fg=color or C["text"], bg=bg).pack(side="right")
    return r
