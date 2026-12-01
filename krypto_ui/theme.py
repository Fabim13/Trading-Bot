import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

C = dict(bg="#0f1318", card="#171c24", card2="#1e2531", line="#2a313c", text="#e8ecf2", mute="#8a94a6",
         acc="#5b8cff", acc2="#476fe0", pos="#34d399", neg="#f87171", warn="#fbbf24",
         posbg="#12302a", negbg="#35191b", warnbg="#33280f", accbg="#1a2540")
FAMILY = "TkDefaultFont"
SCALE = 1.0                      # Schriftgröße: 0.9 klein · 1.0 normal · 1.2 groß · 1.4 sehr groß (wirkt nach Neustart)
SCALES = {"klein": 0.9, "normal": 1.0, "groß": 1.2, "sehr groß": 1.4}


def set_scale(name_or_factor) -> float:
    global SCALE
    SCALE = SCALES.get(str(name_or_factor).lower()) or (float(name_or_factor) if str(name_or_factor).replace(".", "", 1).isdigit() else 1.0)
    return SCALE


def blend(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def font(size=10, weight="normal"):
    return (FAMILY, max(7, round(size * SCALE)), weight)


def setup(root: tk.Tk) -> None:
    global FAMILY
    fams = set(tkfont.families(root))
    FAMILY = next((f for f in ("Segoe UI", "Inter", "Helvetica Neue", "DejaVu Sans", "Arial") if f in fams), "TkDefaultFont")
    root.configure(bg=C["bg"])
    root.option_add("*Font", font(10))
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=C["bg"], foreground=C["text"], fieldbackground=C["card2"], bordercolor=C["line"],
                 lightcolor=C["line"], darkcolor=C["line"], troughcolor=C["card2"], focuscolor=C["bg"], font=font(10))
    st.configure("TFrame", background=C["bg"])
    st.configure("Card.TFrame", background=C["card"])
    st.configure("TLabel", background=C["bg"], foreground=C["text"])
    st.configure("TNotebook", background=C["bg"], borderwidth=0, tabmargins=(0, 0, 0, 0), bordercolor=C["bg"], lightcolor=C["bg"], darkcolor=C["bg"])
    st.layout("TNotebook.Tab", [("Notebook.tab", {"sticky": "nswe", "children": [("Notebook.padding", {"side": "top", "sticky": "nswe",
              "children": [("Notebook.label", {"side": "top", "sticky": ""})]})]})])
    st.configure("TNotebook.Tab", background=C["bg"], foreground=C["mute"], padding=(18, 10), borderwidth=0, bordercolor=C["bg"], lightcolor=C["bg"], darkcolor=C["bg"], font=font(10, "bold"))
    st.map("TNotebook.Tab", background=[("selected", C["card"]), ("active", C["card2"])], foreground=[("selected", C["text"])],
           bordercolor=[("selected", C["card"])], lightcolor=[("selected", C["card"])], darkcolor=[("selected", C["card"])])
    st.configure("Treeview", background=C["card"], fieldbackground=C["card"], foreground=C["text"], rowheight=round(30 * max(1.0, SCALE)),
                 borderwidth=0, font=font(10))
    st.configure("Treeview.Heading", background=C["card2"], foreground=C["mute"], relief="flat", padding=(8, 7), font=font(9, "bold"))
    st.map("Treeview", background=[("selected", C["accbg"])], foreground=[("selected", C["text"])])
    st.map("Treeview.Heading", background=[("active", C["line"])])
    st.configure("TButton", background=C["card2"], foreground=C["text"], padding=(14, 8), borderwidth=0, font=font(10, "bold"))
    st.map("TButton", background=[("active", C["line"]), ("disabled", C["card"])], foreground=[("disabled", C["mute"])])
    st.configure("Accent.TButton", background=C["acc"], foreground="#ffffff")
    st.map("Accent.TButton", background=[("active", C["acc2"]), ("disabled", C["card2"])])
    st.configure("Danger.TButton", background=C["negbg"], foreground=C["neg"])
    st.configure("TEntry", fieldbackground=C["card2"], foreground=C["text"], insertcolor=C["text"], padding=6, bordercolor=C["line"])
    st.configure("TCombobox", fieldbackground=C["card2"], foreground=C["text"], arrowcolor=C["mute"], padding=6, background=C["card2"])
    st.map("TCombobox", fieldbackground=[("readonly", C["card2"])], foreground=[("readonly", C["text"])])
    st.configure("TCheckbutton", background=C["card"], foreground=C["text"], focuscolor=C["card"])
    st.map("TCheckbutton", background=[("active", C["card"])], indicatorcolor=[("selected", C["acc"]), ("!selected", C["line"])])
    st.configure("TCheckbutton", indicatorcolor=C["line"], indicatorbackground=C["line"], upperbordercolor=C["line"], lowerbordercolor=C["line"])
    st.configure("TRadiobutton", background=C["card"], foreground=C["text"], focuscolor=C["card"])
    st.map("TRadiobutton", background=[("active", C["card"])], indicatorcolor=[("selected", C["acc"]), ("!selected", C["line"])])
    st.configure("TRadiobutton", indicatorcolor=C["line"], indicatorbackground=C["line"], upperbordercolor=C["line"], lowerbordercolor=C["line"])
    st.configure("TSpinbox", fieldbackground=C["card2"], foreground=C["text"], arrowcolor=C["mute"], padding=5)
    st.configure("Vertical.TScrollbar", background=C["line"], troughcolor=C["bg"], arrowcolor=C["mute"], borderwidth=0, bordercolor=C["bg"], lightcolor=C["line"], darkcolor=C["line"], gripcount=0)
    st.map("Vertical.TScrollbar", background=[("active", C["mute"])])
    st.configure("Horizontal.TProgressbar", background=C["acc"], troughcolor=C["bg"], borderwidth=0, thickness=3, bordercolor=C["bg"], lightcolor=C["acc"], darkcolor=C["acc"])
