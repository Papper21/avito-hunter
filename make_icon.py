#!/usr/bin/env python3
"""Рисует логотип Avito Hunter (assets/icon.png) программно через PIL."""

import os
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageFilter

S = 1024
SS = 2
W = S * SS
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "assets", "icon.png")
os.makedirs(os.path.dirname(OUT), exist_ok=True)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def R(x0, y0, x1, y1):
    return [int(x0 * SS), int(y0 * SS), int(x1 * SS), int(y1 * SS)]


def rr(draw, x0, y0, x1, y1, r, **kw):
    draw.rounded_rectangle(R(x0, y0, x1, y1), radius=int(r * SS), **kw)


# ---------- фон: диагональный градиент ----------
small = Image.new("RGB", (64, 64))
px = small.load()
c1, c2 = (37, 99, 235), (139, 92, 246)   # синий -> фиолетовый
for y in range(64):
    for x in range(64):
        px[x, y] = lerp(c1, c2, (x + y) / 126.0)
bg = small.resize((W, W), Image.BICUBIC).convert("RGBA")

mask = Image.new("L", (W, W), 0)
ImageDraw.Draw(mask).rounded_rectangle(
    [0, 0, W - 1, W - 1], radius=int(225 * SS), fill=255)
img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
img.paste(bg, (0, 0), mask)

d = ImageDraw.Draw(img)


def overlay(callback):
    """Нарисовать полупрозрачный слой поверх картинки (со смешиванием)."""
    global img, d
    ov = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    callback(ImageDraw.Draw(ov))
    img = Image.alpha_composite(img, ov)
    d = ImageDraw.Draw(img)


# декоративные полупрозрачные круги
overlay(lambda od: od.ellipse(
    [int(660 * SS), int(-180 * SS), int(1260 * SS), int(420 * SS)],
    fill=(255, 255, 255, 22)))
overlay(lambda od: od.ellipse(
    [int(-220 * SS), int(660 * SS), int(300 * SS), int(1180 * SS)],
    fill=(255, 255, 255, 14)))

# ---------- тень ноутбука ----------
shadow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
rr(ImageDraw.Draw(shadow), 168, 640, 856, 730, 34, fill=(0, 0, 0, 95))
shadow = shadow.filter(ImageFilter.GaussianBlur(18 * SS))
img = Image.alpha_composite(img, shadow)
d = ImageDraw.Draw(img)

# ---------- экран ----------
rr(d, 248, 228, 776, 588, 40, fill=(15, 23, 42, 255))
rr(d, 274, 254, 750, 562, 22, fill=(24, 34, 54, 255))
# блик на экране (полупрозрачный, со смешиванием)
overlay(lambda od: od.polygon(
    [(int(300 * SS), int(254 * SS)), (int(470 * SS), int(254 * SS)),
     (int(330 * SS), int(562 * SS)), (int(274 * SS), int(562 * SS))],
    fill=(255, 255, 255, 26)))

# столбики «графика цен» (растут — выгода)
bars = [
    ((330, 464, 382, 524), (96, 165, 250)),
    ((412, 420, 464, 524), (56, 189, 248)),
    ((494, 372, 546, 524), (52, 211, 153)),
]
for (x0, y0, x1, y1), col in bars:
    rr(d, x0, y0, x1, y1, 12, fill=col + (255,))

# ---------- основание ----------
rr(d, 166, 588, 858, 656, 32, fill=(203, 213, 225, 255))
rr(d, 166, 588, 858, 616, 32, fill=(241, 245, 249, 255))
rr(d, 446, 600, 578, 611, 6, fill=(148, 163, 184, 255))

# ---------- лупа ----------
cx, cy, r = 706, 500, 150
overlay(lambda od: od.ellipse(
    R(cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 46)))
d.ellipse(R(cx - r, cy - r, cx + r, cy + r),
          outline=(255, 255, 255, 255), width=int(42 * SS))
hx0, hy0 = cx + r * 0.70, cy + r * 0.70
hx1, hy1 = hx0 + 116, hy0 + 116
d.line([(int(hx0 * SS), int(hy0 * SS)), (int(hx1 * SS), int(hy1 * SS))],
       fill=(255, 255, 255, 255), width=int(66 * SS))
for pxx, pyy in ((hx0, hy0), (hx1, hy1)):
    d.ellipse(R(pxx - 33, pyy - 33, pxx + 33, pyy + 33),
              fill=(255, 255, 255, 255))

# ---------- зелёный бейдж со скидкой ----------
bx, by, br = 258, 650, 98
d.ellipse(R(bx - br - 11, by - br - 11, bx + br + 11, by + br + 11),
          fill=(255, 255, 255, 255))
d.ellipse(R(bx - br, by - br, bx + br, by + br), fill=(34, 197, 94, 255))

font = None
for fp in ("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
           "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
           "/usr/share/fonts/liberation/LiberationSans-Bold.ttf"):
    try:
        font = ImageFont.truetype(fp, int(136 * SS))
        break
    except Exception:
        continue

if font is not None:
    d.text((bx * SS, (by - 4) * SS), "%", font=font,
           fill=(255, 255, 255, 255), anchor="mm")
else:
    d.line([(int((bx - 40) * SS), int((by + 40) * SS)),
            (int((bx + 40) * SS), int((by - 40) * SS))],
           fill=(255, 255, 255, 255), width=int(15 * SS))
    for sx in (-32, 32):
        for sy in (-32, 32):
            d.ellipse(R(bx + sx - 20, by + sy - 20, bx + sx + 20, by + sy + 20),
                      outline=(255, 255, 255, 255), width=int(12 * SS))

# обрезаем всё по скруглённой форме
img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))

final = img.resize((S, S), Image.LANCZOS)
final.save(OUT)
print("OK:", OUT, final.size)
