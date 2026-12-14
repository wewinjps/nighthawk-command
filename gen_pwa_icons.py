#!/usr/bin/env python3
"""🤖 믿음 AI 아이콘 — 새벽(나이트호크) 아이콘과 확실히 구분되는 '대화' 상징.

홈 화면에서 '새벽 지휘실'과 '믿음 AI'가 한눈에 갈리도록, 색(청록)과 그림(말풍선)을 바꾼다.
출력: icons/faith-512.png · faith-192.png · faith-180.png(사과) · faith-maskable-512.png
"""
import os

from PIL import Image, ImageDraw, ImageFont

S = 4
G = 512 * S
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
FONT_BLACK = "/workspace/.fonts/Pretendard-Black.otf"

GOLD_L = (255, 243, 214)
GOLD = (233, 201, 118)
TEAL_T = (12, 44, 48)
TEAL_B = (5, 20, 26)
MINT = (124, 232, 176)
INK = (9, 24, 28)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(4))


def vgrad(size, top, bottom):
    img = Image.new("RGBA", (size, size), top + (255,))
    d = ImageDraw.Draw(img)
    for y in range(size):
        d.line([(0, y), (size, y)], fill=lerp(top + (255,), bottom + (255,), y / max(1, size - 1)))
    return img


def rounded_mask(size, radius):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return m


def glow(size, cx, cy, r, color, alpha=80):
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    steps = 60
    for i in range(steps, 0, -1):
        t = i / steps
        rr = r * t
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=color + (int(alpha * (1 - t) ** 1.8),))
    return layer


def star(d, cx, cy, r, color):
    d.polygon([
        (cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
        (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
        (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
        (cx - r * 0.22, cy - r * 0.22),
    ], fill=color)


def spaced_text(d, xy, text, font, fill, tracking=0):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + tracking


def build(safe=0.0):
    pad = int(G * safe / 2)
    canvas = Image.new("RGBA", (G, G), (0, 0, 0, 0))
    inner = G - pad * 2
    bg = vgrad(inner, TEAL_T, TEAL_B)
    bg = Image.composite(bg, Image.new("RGBA", (inner, inner), (0, 0, 0, 0)), rounded_mask(inner, int(inner * 0.215)))
    canvas.paste(bg, (pad, pad))

    layer = Image.new("RGBA", (G, G), (0, 0, 0, 0))
    layer.alpha_composite(glow(G, G / 2, G * 0.34, G * 0.46, (80, 220, 170), 60))
    d = ImageDraw.Draw(layer)

    cx, cy = G / 2, G * 0.385
    w, h = inner * 0.60, inner * 0.42
    box = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]
    r = h * 0.30

    # 말풍선 그림자 → 금색 몸통 → 꼬리
    d.rounded_rectangle([box[0], box[1] + G * 0.012, box[2], box[3] + G * 0.012], radius=r, fill=(4, 14, 16, 150))
    d.rounded_rectangle(box, radius=r, fill=GOLD + (255,), outline=GOLD_L + (255,), width=int(G * 0.006))
    tail = [(box[0] + w * 0.20, box[3] - h * 0.06),
            (box[0] + w * 0.20, box[3] + h * 0.30),
            (box[0] + w * 0.44, box[3] - h * 0.06)]
    d.polygon(tail, fill=GOLD + (255,))
    d.line(tail, fill=GOLD_L + (255,), width=int(G * 0.006))

    # 대화 점 3개
    dr = h * 0.085
    gap = w * 0.155
    for k in (-1, 0, 1):
        x = cx + k * gap
        d.ellipse([x - dr, cy - dr, x + dr, cy + dr], fill=INK + (255,))
        d.ellipse([x - dr * 0.45, cy - dr * 0.55, x + dr * 0.05, cy - dr * 0.05], fill=MINT + (170,))

    # 반짝임
    star(d, box[2] + inner * 0.055, box[1] - inner * 0.035, G * 0.030, GOLD_L + (240,))
    star(d, box[0] - inner * 0.055, box[1] + inner * 0.055, G * 0.017, MINT + (200,))

    # 이름
    try:
        font = ImageFont.truetype(FONT_BLACK, int(G * 0.085))
    except OSError:
        font = ImageFont.load_default()
    txt = "FAITH AI"
    track = G * 0.008
    tw = sum(d.textlength(c, font=font) for c in txt) + track * (len(txt) - 1)
    spaced_text(d, (cx - tw / 2, G * 0.735), txt, font, GOLD_L + (255,), track)

    canvas.alpha_composite(layer)
    return canvas


def main():
    os.makedirs(OUT, exist_ok=True)
    full = build(0.0)
    for name, size in [("faith-512.png", 512), ("faith-192.png", 192), ("faith-180.png", 180)]:
        full.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, name))
    build(0.10).resize((512, 512), Image.LANCZOS).save(os.path.join(OUT, "faith-maskable-512.png"))
    print("saved: faith-512.png, faith-192.png, faith-180.png, faith-maskable-512.png")


if __name__ == "__main__":
    main()
