"""Erzeugt assets/icon.ico und assets/icon.png (Kerzenchart auf dunklem Grund)."""
import os
from PIL import Image, ImageDraw

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
for y in range(S):                                   # Verlauf
    t = y / S
    c = tuple(round(a + (b - a) * t) for a, b in zip((38, 56, 104), (15, 19, 24)))
    d.line([(0, y), (S, y)], fill=c + (255,))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), radius=230, fill=255)
img.putalpha(mask)
d = ImageDraw.Draw(img)
green, red = (52, 211, 153, 255), (248, 113, 113, 255)
candles = [(250, 640, 780, 560, 700, red), (430, 520, 700, 430, 640, green), (610, 420, 640, 330, 560, green), (790, 300, 560, 210, 470, green)]
for x, top, bot, wt, wb, col in candles:           # x, Körper oben/unten, Docht oben/unten
    d.line([(x, wt), (x, wb + 120)], fill=col, width=26)
    d.rounded_rectangle((x - 58, top, x + 58, bot - 40), radius=18, fill=col)
os.makedirs("assets", exist_ok=True)
img.save("assets/icon.png")
img.save("assets/icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon ok")
