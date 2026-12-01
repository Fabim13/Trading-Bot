"""Kleines Hinweisfenster unten rechts (immer im Vordergrund, schließt sich nach einigen Sekunden). Kein externer Dienst nötig."""
import tkinter as tk

from .theme import C, font


def show(app, items, seconds: int = 14):
    """items: [(Stufe 'pos'|'neg'|'warn', Titel, Text)] – höchstens 4 Zeilen."""
    if not items:
        return None
    win = tk.Toplevel(app)
    win.overrideredirect(True)
    try:
        win.attributes("-topmost", True)
    except tk.TclError:
        pass
    col = {"pos": C["pos"], "neg": C["neg"], "warn": C["warn"]}
    box = tk.Frame(win, bg=C["card"], highlightthickness=1, highlightbackground=C["acc"])
    box.pack(fill="both", expand=True)
    tk.Label(box, text="Krypto-Assistent", font=font(8, "bold"), fg=C["mute"], bg=C["card"], anchor="w").pack(fill="x", padx=12, pady=(8, 0))
    for lvl, title, text in items[:4]:
        tk.Label(box, text=title, font=font(10, "bold"), fg=col.get(lvl, C["text"]), bg=C["card"], anchor="w", wraplength=330, justify="left").pack(fill="x", padx=12, pady=(6, 0))
        if text:
            tk.Label(box, text=text, font=font(9), fg=C["text"], bg=C["card"], anchor="w", wraplength=330, justify="left").pack(fill="x", padx=12)
    tk.Label(box, text="Zum Schließen anklicken", font=font(8), fg=C["mute"], bg=C["card"], anchor="w").pack(fill="x", padx=12, pady=(6, 8))
    for w in (win, box) + tuple(box.winfo_children()):
        w.bind("<Button-1>", lambda e: win.destroy())
    win.update_idletasks()
    w_, h_ = max(win.winfo_reqwidth(), 300), win.winfo_reqheight()
    x = win.winfo_screenwidth() - w_ - 24
    y = win.winfo_screenheight() - h_ - 70
    win.geometry(f"{w_}x{h_}+{x}+{y}")
    win.after(seconds * 1000, lambda: win.winfo_exists() and win.destroy())
    return win
