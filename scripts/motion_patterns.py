#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""모션그래픽 패턴 라이브러리 — 참고 오픈소스의 '스타일 카테고리'를 우리 0원 렌더러용 배경 패턴으로 옮긴 것.

2026-12-21 대표 지시(#56615 후속, @grit_park_ 릴스 2건)
  · 릴스 'AI 영상 제작 오픈소스 7가지' 가 소개한 카테고리(모션그래픽 패턴 · 손그림 · 리릭 ·
    스타일 숏폼) 중 '패턴'을 cinema 렌더러가 바로 읽는 배경 패턴으로 흡수한다.
      - mg-styles-15 (MIT): 15가지 10초 모션디자인 스타일(바우하우스·등각·신스웨이브·픽셀·HUD·글래스·콜라주·리퀴드·라인보일 …)
      - lemo-opuscar (MIT, 99 STYLE.md): '스타일 = 이름 붙은 규칙'(style.json) — reel_style 프리셋으로 이어 붙인다.
  · 문구·캐릭터·음원·영상은 가져오지 않는다. '도형을 놓고 움직이는 문법'만 수치·절차로 자체 구현(저작권 0건).
  · 모두 Pillow+numpy 로 결정적(같은 입력 → 같은 그림) 생성. 외부 의존 0 · 비용 0.

사용
    import motion_patterns as MP
    img = MP.paint("synthwave", ch, size=(1080, 1920), index=0)
    python3 scripts/motion_patterns.py --list
    python3 scripts/motion_patterns.py --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PATTERNS = ("bauhaus", "synthwave", "hud", "iso", "pixel", "glass", "collage",
            "liquid", "lineboil", "rays", "waves", "minimal")

LABELS = {
    "bauhaus": "바우하우스 — 원·삼각형·굵은 선의 기하 구성",
    "synthwave": "신스웨이브 — 지평선 격자와 줄무늬 태양",
    "hud": "사이버펑크 HUD — 모서리 브래킷·스캔라인·눈금",
    "iso": "등각 2.5D — 마름모 격자와 큐브 블록",
    "pixel": "픽셀 아트 — 8비트 블록 모자이크",
    "glass": "글래스모피즘 — 반투명 패널과 번진 빛",
    "collage": "콜라주 — 찢은 종이·테이프·점",
    "liquid": "리퀴드 — 메타볼 방울",
    "lineboil": "라인보일 — 손그림처럼 떨리는 선",
    "rays": "광선 — 중심에서 퍼지는 부채꼴",
    "waves": "웨이브 — 겹친 사인 물결",
    "minimal": "미니멀 — 배경 그라데이션만(기존과 동일)",
}


def _hex_rgb(c: str, fallback=(255, 255, 255)) -> tuple[int, int, int]:
    import re
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(c or ""))
    if not m:
        return fallback
    v = m.group(1)
    return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))


def _mix(a, b, t: float) -> tuple[int, int, int]:
    return tuple(int(round(a[i] * (1 - t) + b[i] * t)) for i in range(3))


def _base(ch: dict, W: int, H: int):
    """채널 테마의 위→아래 그라데이션(3정거장) — paint_background 와 같은 결."""
    import numpy as np
    from PIL import Image
    th = (ch or {}).get("theme") or {}
    c_top = np.array(_hex_rgb(th.get("bg_top"), (16, 22, 34)), dtype=np.float32)
    c_bot = np.array(_hex_rgb(th.get("bg_bottom"), (4, 6, 12)), dtype=np.float32)
    y = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    mid = (c_top * 0.45 + c_bot * 0.55) * 1.10
    base = np.where(y < 0.5, c_top + (mid - c_top) * (y / 0.5),
                    mid + (c_bot - mid) * ((y - 0.5) / 0.5))
    arr = np.clip(np.repeat(base[:, None, :], W, axis=1), 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB").convert("RGBA")


def _pal(ch: dict) -> dict:
    th = (ch or {}).get("theme") or {}
    accent = _hex_rgb(th.get("accent"), (230, 200, 160))
    ink = _hex_rgb(th.get("ink"), (247, 245, 240))
    bg = _hex_rgb(th.get("bg_bottom"), (8, 10, 18))
    return {"accent": accent, "ink": ink, "bg": bg,
            "accent_soft": _mix(accent, bg, 0.55), "ink_soft": _mix(ink, bg, 0.55)}


def _rgba(c, a: int) -> tuple[int, int, int, int]:
    return (int(c[0]), int(c[1]), int(c[2]), int(max(0, min(255, a))))


# ─────────────────────────────────────────────────────────────────────────────
# 패턴 12종 — 모두 (ch, W, H, index, rng) → RGBA PIL
# ─────────────────────────────────────────────────────────────────────────────
def _p_bauhaus(img, W, H, idx, rng):
    from PIL import ImageDraw
    pal = _pal_cache
    d = ImageDraw.Draw(img, "RGBA")
    acc, ink = pal["accent"], pal["ink"]
    off = (idx % 4) * 0.25
    # 큰 원 — 화면 밖으로 걸치게
    r = int(min(W, H) * 0.36)
    cx, cy = int(W * (0.72 - 0.2 * (idx % 2))), int(H * (0.30 + 0.08 * (idx % 3)))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(acc, 56))
    d.pieslice([cx - r, cy - r, cx + r, cy + r], 180, 300, fill=_rgba(ink, 34))
    # 삼각형
    px, py = int(W * 0.14), int(H * (0.66 + off * 0.1))
    s = int(W * 0.30)
    d.polygon([(px, py), (px + s, py), (px + s // 2, py - int(s * 0.86))], fill=_rgba(acc, 44))
    # 굵은 막대기와 얇은 선
    d.rectangle([0, int(H * 0.52), W, int(H * 0.52) + int(H * 0.014)], fill=_rgba(ink, 40))
    d.rectangle([int(W * 0.10), int(H * 0.78), int(W * 0.10) + int(W * 0.55), int(H * 0.78) + int(H * 0.008)],
                fill=_rgba(acc, 90))
    for k in range(5):
        x = int(W * (0.08 + 0.19 * k))
        d.rectangle([x, int(H * 0.86), x + int(W * 0.05), int(H * 0.86) + int(W * 0.05)], fill=_rgba(ink, 30))
    return img


def _p_synthwave(img, W, H, idx, rng):
    from PIL import ImageDraw
    pal = _pal_cache
    acc, ink = pal["accent"], pal["ink"]
    d = ImageDraw.Draw(img, "RGBA")
    horizon = int(H * (0.56 + 0.02 * (idx % 3)))
    # 줄무늬 태양
    R = int(min(W, H) * 0.24)
    cx, cy = int(W * 0.5), int(horizon - R * 0.62)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=_rgba(acc, 150))
    for k in range(5):
        y = cy + int(R * (0.05 + 0.17 * k))
        d.rectangle([cx - R, y, cx + R, y + int(R * 0.06) + k * 2], fill=_rgba(pal["bg"], 255))
    # 지평선 아래 원근 격자
    for k in range(1, 11):
        t = (k / 10.0) ** 2.2
        y = horizon + int((H - horizon) * t)
        d.line([(0, y), (W, y)], fill=_rgba(acc, 70 if k < 6 else 100), width=max(1, W // 540))
    vx = W // 2 + int((idx % 3 - 1) * W * 0.04)
    for k in range(-7, 8):
        x_bottom = W // 2 + int(k * W * 0.16)
        d.line([(vx, horizon), (x_bottom, H)], fill=_rgba(acc, 70), width=max(1, W // 540))
    d.line([(0, horizon), (W, horizon)], fill=_rgba(ink, 110), width=max(2, W // 300))
    # 별
    for _ in range(40):
        x, y = rng.integers(0, W), rng.integers(0, max(2, int(horizon * 0.78)))
        r = int(rng.integers(1, max(2, W // 420)))
        d.ellipse([x - r, y - r, x + r, y + r], fill=_rgba(ink, int(rng.integers(40, 130))))
    return img


def _p_hud(img, W, H, idx, rng):
    from PIL import ImageDraw
    pal = _pal_cache
    acc, ink = pal["accent"], pal["ink"]
    d = ImageDraw.Draw(img, "RGBA")
    m = int(min(W, H) * 0.05)
    L = int(min(W, H) * 0.12)
    t = max(2, W // 360)
    # 모서리 브래킷
    for (x, y, sx, sy) in ((m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
        d.line([(x, y), (x + sx * L, y)], fill=_rgba(acc, 180), width=t)
        d.line([(x, y), (x, y + sy * L)], fill=_rgba(acc, 180), width=t)
    # 중앙 십자선 + 링
    cx, cy = W // 2, int(H * 0.46)
    R = int(min(W, H) * 0.16)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=_rgba(ink, 50), width=t)
    d.line([(cx - R * 1.4, cy), (cx + R * 1.4, cy)], fill=_rgba(ink, 40), width=t)
    d.line([(cx, cy - R * 1.4), (cx, cy + R * 1.4)], fill=_rgba(ink, 40), width=t)
    # 눈금
    for k in range(40):
        y = int(H * 0.10 + k * (H * 0.80) / 40)
        ln = int(W * 0.02) if k % 5 else int(W * 0.045)
        d.line([(m + 10, y), (m + 10 + ln, y)], fill=_rgba(acc, 70), width=max(1, t - 1))
        d.line([(W - m - 10, y), (W - m - 10 - ln, y)], fill=_rgba(acc, 70), width=max(1, t - 1))
    # 스캔라인 (2px 간격)
    for y in range(0, H, max(4, H // 240)):
        d.line([(0, y), (W, y)], fill=_rgba((0, 0, 0), 42), width=1)
    # 상태 블록
    for k in range(5):
        x = int(W * 0.10 + (idx * 37 + k * 53) % max(1, int(W * 0.6)))
        y = int(H * (0.14 + 0.02 * k))
        d.rectangle([x, y, x + int(W * 0.08), y + int(H * 0.008)], fill=_rgba(acc, 120))
    return img


def _p_iso(img, W, H, idx, rng):
    from PIL import ImageDraw
    pal = _pal_cache
    acc, ink = pal["accent"], pal["ink"]
    d = ImageDraw.Draw(img, "RGBA")
    step = max(24, int(min(W, H) * 0.075))
    diag = W + H
    # ±30° 격자
    for k in range(-((H // step) + (W // step)), diag // step):
        x0 = k * step
        d.line([(x0, 0), (x0 + H // 2, H)], fill=_rgba(ink, 26), width=max(1, W // 720))
        d.line([(x0, 0), (x0 - H // 2, H)], fill=_rgba(ink, 26), width=max(1, W // 720))
    # 등각 큐브 3개
    def cube(cx, cy, s, col):
        top = [(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)]
        d.polygon(top, fill=_rgba(col, 90))
        d.polygon([(cx - s, cy), (cx, cy + s), (cx, cy + s + int(s * 1.1)), (cx - s, cy + int(s * 1.1))],
                  fill=_rgba(col, 55))
        d.polygon([(cx + s, cy), (cx, cy + s), (cx, cy + s + int(s * 1.1)), (cx + s, cy + int(s * 1.1))],
                  fill=_rgba(_mix(col, (0, 0, 0), 0.4), 80))
    s = int(min(W, H) * 0.11)
    cube(int(W * (0.30 + 0.1 * (idx % 3))), int(H * 0.42), s, acc)
    cube(int(W * 0.62), int(H * 0.58), int(s * 0.7), ink)
    cube(int(W * 0.42), int(H * 0.70), int(s * 0.55), acc)
    return img


def _p_pixel(img, W, H, idx, rng):
    from PIL import ImageDraw
    pal = _pal_cache
    acc, ink = pal["accent"], pal["ink"]
    d = ImageDraw.Draw(img, "RGBA")
    cell = max(12, int(min(W, H) * 0.045))
    cols, rows = W // cell + 1, H // cell + 1
    for r in range(rows):
        for c in range(cols):
            v = rng.random()
            if v < 0.07:
                col = acc
            elif v < 0.11:
                col = ink
            elif v < 0.20:
                col = pal["accent_soft"]
            else:
                continue
            a = int(40 + 80 * rng.random())
            x, y = c * cell, r * cell
            d.rectangle([x, y, x + cell - 2, y + cell - 2], fill=_rgba(col, a))
    # 하단 8비트 디딤판
    d.rectangle([0, int(H * 0.84), W, H], fill=_rgba(pal["bg"], 150))
    for c in range(cols):
        if rng.random() < 0.5:
            d.rectangle([c * cell, int(H * 0.84) - cell, c * cell + cell - 2, int(H * 0.84) - 2],
                        fill=_rgba(acc, 120))
    return img


def _p_glass(img, W, H, idx, rng):
    from PIL import Image, ImageDraw, ImageFilter
    pal = _pal_cache
    acc, ink = pal["accent"], pal["ink"]
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay, "RGBA")
    for k in range(4):
        r = int(min(W, H) * rng.uniform(0.18, 0.34))
        cx = int(W * rng.uniform(0.12, 0.88))
        cy = int(H * rng.uniform(0.12, 0.88))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(acc if k % 2 == 0 else ink, 46))
    lay = lay.filter(ImageFilter.GaussianBlur(radius=min(W, H) * 0.045))
    img.alpha_composite(lay)
    d = ImageDraw.Draw(img, "RGBA")
    # 반투명 유리 패널 2장
    for k in range(2):
        pw, ph = int(W * rng.uniform(0.42, 0.62)), int(H * rng.uniform(0.10, 0.16))
        x0, y0 = int(W * rng.uniform(0.08, 0.3)), int(H * (0.26 + 0.30 * k + 0.03 * (idx % 3)))
        d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=int(ph * 0.28),
                            fill=_rgba(ink, 24), outline=_rgba(ink, 90), width=max(1, W // 540))
    return img


def _p_collage(img, W, H, idx, rng):
    from PIL import ImageDraw
    pal = _pal_cache
    acc, ink = pal["accent"], pal["ink"]
    d = ImageDraw.Draw(img, "RGBA")
    for k in range(6):
        pw, ph = int(W * rng.uniform(0.16, 0.34)), int(H * rng.uniform(0.05, 0.13))
        x0, y0 = int(rng.uniform(0, W - pw)), int(rng.uniform(0, H - ph))
        col = [acc, ink, pal["accent_soft"]][k % 3]
        # 찢은 종이 느낌 — 사각형 + 살짝 어긋난 테두리 조각
        d.polygon([(x0, y0), (x0 + pw, y0 + rng.integers(-10, 10)),
                   (x0 + pw + rng.integers(-12, 12), y0 + ph), (x0 + rng.integers(-12, 12), y0 + ph)],
                  fill=_rgba(col, 52))
    for k in range(8):
        cx, cy = int(rng.uniform(0, W)), int(rng.uniform(0, H))
        r = int(rng.uniform(W * 0.006, W * 0.03))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(acc if k % 2 else ink, 90))
    # 테이프 두 줄
    for k in range(2):
        y = int(H * (0.18 + 0.55 * k))
        d.rectangle([int(W * 0.05), y, int(W * 0.42 + W * 0.1 * k), y + int(H * 0.012)],
                    fill=_rgba(ink, 60))
    return img


def _p_liquid(img, W, H, idx, rng):
    import numpy as np
    pal = _pal_cache
    acc = pal["accent"]
    # 메타볼 장(field) — 가우스 합 → 부드러운 등고선
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    field = np.zeros((H, W), dtype=np.float32)
    n = 5
    for k in range(n):
        cx = W * (0.18 + 0.16 * k + 0.05 * math.sin(k * 1.7 + idx))
        cy = H * (0.28 + 0.11 * k + 0.04 * math.cos(k * 2.1 + idx * 0.7))
        r = min(W, H) * (0.10 + 0.03 * ((k + idx) % 3))
        field += np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)))
    a = np.clip((field - 0.55) * 2.2, 0, 1)
    edge = np.clip(1.0 - np.abs(field - 0.75) * 6.0, 0, 1)
    from PIL import Image
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    for ch_i in range(3):
        arr[..., ch_i] = arr[..., ch_i] * (1 - a * 0.55) + acc[ch_i] * (a * 0.55) + 255 * 0.0
        arr[..., ch_i] = np.clip(arr[..., ch_i] + edge * pal["ink"][ch_i] * 0.5, 0, 255)
    out = Image.fromarray(arr.astype("uint8"), "RGB").convert("RGBA")
    img.paste(out)
    return img


def _p_lineboil(img, W, H, idx, rng):
    import numpy as np
    from PIL import ImageDraw
    pal = _pal_cache
    acc, ink = pal["accent"], pal["ink"]
    d = ImageDraw.Draw(img, "RGBA")
    rng = np.random.default_rng(20261221 + idx)
    # 손그림처럼 떨리는 가로 물결선 6줄 + 낙서 원
    for k in range(6):
        base_y = int(H * (0.14 + 0.14 * k))
        pts = []
        for x in range(0, W + 20, 24):
            wob = 14 * math.sin(x * 0.012 + k * 1.3 + idx) + int(rng.integers(-5, 6))
            pts.append((x, base_y + wob))
        d.line(pts, fill=_rgba(ink if k % 2 else acc, 70), width=max(2, W // 380), joint="curve")
    for k in range(4):
        cx, cy = int(rng.uniform(W * 0.15, W * 0.85)), int(rng.uniform(H * 0.15, H * 0.85))
        r = int(min(W, H) * rng.uniform(0.05, 0.13))
        pts = []
        for a in range(0, 370, 9):
            rr = r * (1 + 0.10 * math.sin(a * 0.21 + k) + 0.05 * float(rng.uniform(-1, 1)))
            pts.append((cx + rr * math.cos(math.radians(a)), cy + rr * math.sin(math.radians(a))))
        d.line(pts, fill=_rgba(acc if k % 2 else ink, 90), width=max(2, W // 420))
    return img


def _p_rays(img, W, H, idx, rng):
    from PIL import Image, ImageDraw
    pal = _pal_cache
    acc, ink = pal["accent"], pal["ink"]
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay, "RGBA")
    cx, cy = int(W * 0.5), int(H * 0.30)
    n = 16
    rot = (idx % 5) * 4
    L = int(math.hypot(W, H)) * 1.2
    for k in range(n):
        a0 = math.radians(rot + k * 360.0 / n)
        a1 = a0 + math.radians(360.0 / n * 0.42)
        d.polygon([(cx, cy), (cx + L * math.cos(a0), cy + L * math.sin(a0)),
                   (cx + L * math.cos(a1), cy + L * math.sin(a1))],
                  fill=_rgba(acc if k % 2 == 0 else ink, 44))
    img.alpha_composite(lay)
    d = ImageDraw.Draw(img, "RGBA")
    r = int(min(W, H) * 0.075)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(acc, 150))
    return img


def _p_waves(img, W, H, idx, rng):
    from PIL import ImageDraw
    pal = _pal_cache
    acc, ink = pal["accent"], pal["ink"]
    d = ImageDraw.Draw(img, "RGBA")
    for k in range(6):
        base_y = int(H * (0.30 + 0.085 * k))
        amp = int(H * (0.018 + 0.010 * k))
        pts = [(x, base_y + int(amp * math.sin(x / W * math.pi * (3 + k) + idx + k)))
               for x in range(0, W + 12, 12)]
        d.line(pts, fill=_rgba(acc if k % 2 == 0 else ink, 70), width=max(2, W // 400), joint="curve")
    return img


_PAINTERS = {
    "bauhaus": _p_bauhaus, "synthwave": _p_synthwave, "hud": _p_hud, "iso": _p_iso,
    "pixel": _p_pixel, "glass": _p_glass, "collage": _p_collage, "liquid": _p_liquid,
    "lineboil": _p_lineboil, "rays": _p_rays, "waves": _p_waves,
    "minimal": lambda img, W, H, idx, rng: img,
}

_pal_cache: dict = {}


def paint(name: str, ch: dict, *, size: tuple[int, int] = (1080, 1920), index: int = 0,
          seed: int = 0):
    """패턴 배경 1장(RGB PIL). name 이 비었거나 모르는 이름이면 그라데이션만(minimal)."""
    global _pal_cache
    import numpy as np
    nm = str(name or "minimal").strip().lower()
    if nm not in _PAINTERS:
        nm = "minimal"
    W, H = int(size[0]), int(size[1])
    img = _base(ch, W, H)
    _pal_cache = _pal(ch)
    rng = np.random.default_rng(20261221 + int(seed) * 13 + int(index) * 7)
    try:
        _PAINTERS[nm](img, W, H, index, rng)
    except Exception:                                     # noqa: BLE001 - 패턴 실패가 배경을 막지 않는다
        pass
    return img.convert("RGB")


def list_patterns() -> list[dict]:
    return [{"name": k, "label": LABELS.get(k, k)} for k in PATTERNS]


def selftest() -> int:
    import numpy as np
    ch = {"theme": {"bg_top": "#101a2b", "bg_bottom": "#04060c", "accent": "#ffd29a",
                    "ink": "#f7f5ef"}}
    out: dict = {}
    for nm in PATTERNS:
        im = paint(nm, ch, size=(270, 480), index=1)
        a = np.asarray(im, dtype=np.float32)
        out[nm] = {"ok": bool(a.shape == (480, 270, 3)), "std": round(float(a.std()), 2),
                   "mean": round(float(a.mean()), 1)}
    # 같은 입력 → 같은 그림(결정적)
    a1 = np.asarray(paint("synthwave", ch, size=(270, 480), index=2))
    a2 = np.asarray(paint("synthwave", ch, size=(270, 480), index=2))
    same = bool((a1 == a2).all())
    # 다른 index → 다른 그림
    b1 = np.asarray(paint("bauhaus", ch, size=(270, 480), index=0))
    b2 = np.asarray(paint("bauhaus", ch, size=(270, 480), index=2))
    diff = bool((b1 != b2).any())
    ok = all(v["ok"] and v["std"] > 1.0 for v in out.values()) and same and diff
    print(json.dumps({"ok": ok, "deterministic": same, "index_varies": diff, "patterns": out},
                     ensure_ascii=False, indent=1))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="모션그래픽 패턴 라이브러리")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--paint", nargs=2, metavar=("PATTERN", "OUT_PNG"))
    ap.add_argument("--size", default="1080x1920")
    a = ap.parse_args(argv)
    if a.list:
        print(json.dumps(list_patterns(), ensure_ascii=False, indent=1))
        return 0
    if a.selftest:
        return selftest()
    if a.paint:
        W, H = (int(x) for x in a.size.lower().split("x"))
        ch = {"theme": {"bg_top": "#101a2b", "bg_bottom": "#04060c", "accent": "#ffd29a",
                        "ink": "#f7f5ef"}}
        paint(a.paint[0], ch, size=(W, H)).save(a.paint[1], "PNG")
        print(a.paint[1])
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
