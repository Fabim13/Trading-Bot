"""Entwickler-Werkzeug: macht Bildschirmfotos aller Ansichten (Linux/Xvfb). Nutzung: xvfb-run -a python scripts/gui_shots.py OUTDIR"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("KRYPTO_HOME", "/tmp/kh")
from PIL import ImageGrab

from krypto_ui.demo import demo_snapshot
from krypto_ui.main import MainWindow

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
w = MainWindow(start_engine=False)
w.geometry("1200x860+0+0")
w.apply_snapshot(demo_snapshot())


def shot(name, win=None):
    for _ in range(6):
        w.update_idletasks(); w.update(); time.sleep(0.15)
    win = win or w
    x, y, ww, hh = win.winfo_rootx(), win.winfo_rooty(), win.winfo_width(), win.winfo_height()
    ImageGrab.grab(bbox=(x, y, x + ww, y + hh), xdisplay=os.environ["DISPLAY"]).save(f"{out}/{name}.png")


w.nb.select(0)
shot("erste_schritte")                                    # mit Erste-Schritte-Karte
w.settings["onboarding_hidden"] = True                    # für die übrigen Fotos ausblenden
w.apply_snapshot(demo_snapshot())
for i, name in enumerate(["uebersicht", "maerkte", "positionen", "protokoll", "einstellungen", "hilfe"]):
    w.nb.select(i)
    if name == "einstellungen":
        w.update(); w.settingsv.sf.cv.yview_moveto(0.36)
    if name == "protokoll":
        w.logv.add("INFO", "17:12:03", "Aktualisierung abgeschlossen: 30 Coins geprüft")
        w.logv.add("WARNING", "17:12:04", "[DRY-RUN] ETHUSDT: würde OCO setzen: Stop 3010.0 / TP 3290.0")
    shot(name)
from krypto_ui.views import AccountDialog
ad = AccountDialog(w, demo_snapshot())
ad.geometry("+80+60")
shot("diagnose", ad)
ad.destroy()
w.nb.select(0)
w.overview.sf.cv.yview_moveto(1.0)
shot("uebersicht_positionen")
w.overview.sf.cv.yview_moveto(0)
w.show_detail("ETHUSDT")
d = [c for c in w.winfo_children() if c.winfo_class() == "Toplevel"][0]
d.geometry("+60+20")
shot("detail_position", d)
d.destroy()
w.show_detail("SOLUSDT")
d = [c for c in w.winfo_children() if c.winfo_class() == "Toplevel"][0]
d.geometry("+60+40")
shot("detail", d)
d.destroy()
from krypto_ui.wizard import Wizard
wz = Wizard(w, lambda s: None)
wz.geometry("+100+60")
shot("wizard1", wz)
wz.vars["ok"].set(True); wz._next(); shot("wizard2", wz)
wz.destroy(); w.destroy()
print("shots ok")
