#!/usr/bin/env python3
"""나이트호크 AI 커맨드 센터 아이콘 — 야간 순찰(초승달) + 상승하는 날갯짓(셰브런).

192 / 512 / maskable 512 / apple-touch 180 / 1024 을 만든다.
4배 슈퍼샘플링 후 LANCZOS 로 줄여 작은 크기에서도 선이 살아 있게 한다.
"""
import math
import os

from PIL import Image, ImageDraw

S = 4
G = 1024
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
os.makedirs(OUT, exist_ok=True)

NAVY_TOP = (10, 16, 32)
NAVY_BOT = (18, 30, 54)
AMBER = (255, 176, 32)
CYAN = (86, 196, 255)
INK = (6, 10, 20)


def gradient(size=G * S, top=NAVY_TOP, bottom=NAVY_BOT):
    img = Image.new("RGB", (size, size), top)
    d = ImageDraw.Draw(img)
    for y in range(size):
        t = y / (size - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (size, y)], fill=c)
    return img


def chevron(d, cx, cy, half_w, thick, rise, fill):
    """위로 솟은 V 자(날갯짓 한 번) — 두꺼운 선 + 둥근 이음매."""
    pts = [(cx - half_w, cy), (cx, cy - rise), (cx + half_w, cy)]
    d.line(pts, fill=fill, width=max(2, int(thick)), joint="curve")
    r = thick / 2
    for p in (pts[0], pts[2]):
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=fill)


def draw_mark(size_px, rounded=True, scale=1.0, opaque=True):
    W = G * S
    base = gradient(W).convert("RGBA")

    if rounded:
        mask = Image.new("L", (W, W), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, W - 1], radius=int(W * 0.225), fill=255)
        base.putalpha(mask)

    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    def T(x, y):
        return ((x - G / 2) * scale + G / 2) * S, ((y - G / 2) * scale + G / 2) * S

    # 초승달 — 오른쪽 위
    mx, my, mr = 742, 286, 132
    d.ellipse([*T(mx - mr, my - mr), *T(mx + mr, my + mr)], fill=CYAN)
    d.ellipse([*T(mx - mr + 92, my - mr - 30), *T(mx + mr + 92, my + mr - 30)], fill=(0, 0, 0, 0))

    # 상승 셰브런 3단 — 날갯짓. 아래로 갈수록 넓고 진하다
    chevron(d, *T(512, 792), half_w=272 * scale * S, thick=120 * scale * S, rise=104 * scale * S, fill=(255, 166, 20, 255))
    chevron(d, *T(512, 648), half_w=212 * scale * S, thick=100 * scale * S, rise=94 * scale * S, fill=(255, 198, 72, 255))
    chevron(d, *T(512, 512), half_w=152 * scale * S, thick=80 * scale * S, rise=86 * scale * S, fill=(255, 228, 158, 255))

    base.alpha_composite(layer)

    if opaque:
        bg = Image.new("RGBA", base.size, NAVY_TOP + (255,))
        bg.alpha_composite(base)
        base = bg
    return base.resize((size_px, size_px), Image.LANCZOS)


def save(img, name):
    path = os.path.join(OUT, name)
    img.save(path, "PNG", optimize=True)
    print("saved", path, img.size)


save(draw_mark(192), "icon-192.png")
save(draw_mark(512), "icon-512.png")
save(draw_mark(512, rounded=False, scale=0.72), "icon-maskable-512.png")
save(draw_mark(180, rounded=True), "apple-touch-icon-180.png")
save(draw_mark(1024), "icon-1024.png")
save(draw_mark(32, rounded=True), "favicon-32.png")
