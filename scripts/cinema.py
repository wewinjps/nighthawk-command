#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""시네마틱 영상 엔진 — '정지 슬라이드'가 아니라 '카메라가 움직이는' 장면을 만든다.

왜 만들었나 (2026-12-15 대표 지시)
  "4종 업글은 영상.음반.소설 등등 창작의 최상모델로 만들어라"
  기존 yt_channels.py 는 Pillow 로 그린 정지 PNG 를 그대로 이어 붙였다(컷 전환·무빙 0,
  한 번의 loudnorm, 단순 사인 합성). 이 파일은 그 위에 **상업 영화·뮤직비디오·북트레일러 문법**을
  얹는 렌더러다. yt_channels.py 는 문안·검증·업로드를 그대로 맡고, 이 엔진은 화면과 소리를 맡는다.

무엇이 달라지나
  ① 화면을 두 겹으로 나눈다 — 배경(2배 해상도, 켄번즈 무빙 + 그레인 + 비네트)과
     글자(1080×1920 RGBA, 키네틱 타이포: 구절마다 페이드·상승 이동). 글자는 스케일되지 않아 선명하다.
  ② 켄번즈 모션 — 장면마다 줌인/줌아웃/좌우 패닝을 번갈아 쓰고, 첫 장면은 '펀치 인'(1.14→1.02)으로
     2초 안에 시선을 잡는다.
  ③ 전환 — 장면을 붙일 때 xfade(fade·smoothleft·smoothup) 0.5초로 이어 붙인다(하드컷 아님).
  ④ 색보정 — 채널 팔레트로 lift/gamma/saturation + radial glow + bokeh 입자 + 필름 그레인 + 비네트.
  ⑤ 소리 — numpy 로 코드 진행·패드·플럭 아르페지오·서브베이스·심벌을 합성하고, 합성 IR 로 리버브를
     건 뒤(음반 공간감), 내레이션이 있으면 sidechaincompress 로 BGM 을 실제로 덕킹한다.
     마지막에 loudnorm 2패스(-14 LUFS)로 마스터한다.
  ⑥ 검증 — 해상도·fps·비트레이트·길이·LUFS·트루피크·무음·'정지 화면 아님'(프레임 차분)·글자 픽셀.

사용
    python3 scripts/cinema.py --channel maeum --script maeum-01-shortlife --out out.mp4
    python3 scripts/cinema.py --channel elysian --size 1920x1080 --out long.mp4
    python3 scripts/cinema.py --selftest --out /tmp/selftest.mp4        # 12초 자체 시험

다른 스크립트에서
    import cinema
    res = cinema.render(ch, script, "out.mp4", workdir, size=(1080, 1920), narration=nar)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import wave
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, "assets", "fonts")
CONFIG = os.path.join(ROOT, "data", "youtube-channels.json")

KST = timezone(timedelta(hours=9))
FPS = 30
FADE = 0.42           # 글자 페이드
XFADE = 0.5           # 장면 전환
BG_SUPERSAMPLE = 2.0  # 배경을 2배로 그려 켄번즈 크롭에 여유를 준다

VOICE = {"ko": "ko-KR-HyunsuMultilingualNeural", "en": "en-US-AndrewNeural",
         "ja": "ja-JP-KeitaNeural", "es": "es-ES-AlvaroNeural"}
# 2026-12-15 대표 지시("넘 말이 ai답다") 후속 — 음성·속도·호흡을 사람 쪽으로.
#   ko-KR-InJoonNeural 은 문장부호마다 0.9~1.2초를 비우고 17% 느리게 끌어 '한 문장씩 끊어 읽는'
#   낭독이 됐다(같은 문장 측정: InJoon 무음 43%·평균 쉼 1.1초 / Hyunsu 무음 28%·평균 0.6초).
#   Hyunsu 는 같은 세대의 다국어 신경망 음성으로, 낮은 톤(142Hz)에 쉼이 짧아 대화에 가깝다.
TTS_PITCH = "-2Hz"          # 과하게 내리면 포만트가 어긋나 기계음이 된다 — 0~-4Hz 만 쓴다.
HUMAN_VOICE = str(os.environ.get("HUMAN_VOICE", "1")) != "0"


# ─────────────────────────────────────────────────────────────────────────────
# 0. 잡도구
# ─────────────────────────────────────────────────────────────────────────────
def now() -> datetime:
    return datetime.now(KST)


def log(msg: str) -> None:
    print(f"[cinema] {msg}", flush=True)


def ffmpeg() -> str:
    for c in (shutil.which("ffmpeg"), "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if c and os.path.exists(c):
            return c
    return ""


def ffprobe() -> str:
    for c in (shutil.which("ffprobe"), "/usr/local/bin/ffprobe", "/usr/bin/ffprobe"):
        if c and os.path.exists(c):
            return c
    return ""


def run(cmd: list[str], *, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)


def hex_rgb(c: str, fallback=(255, 255, 255)) -> tuple[int, int, int]:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(c or ""))
    if not m:
        return fallback
    v = m.group(1)
    return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))


def load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


_FONTS: dict[tuple[str, int], object] = {}


def font(name: str, size: int):
    from PIL import ImageFont
    key = (name, size)
    if key in _FONTS:
        return _FONTS[key]
    p = os.path.join(FONTS, name if name.endswith((".ttf", ".otf", ".ttc")) else name + ".ttf")
    if not os.path.exists(p):
        raise RuntimeError(f"번들 폰트 없음: {p}")
    f = ImageFont.truetype(p, size)
    _FONTS[key] = f
    return f


# ─────────────────────────────────────────────────────────────────────────────
# 1. 타이포그래피 — 한글 단어 중간에서 끊지 않는다(word-break: keep-all)
# ─────────────────────────────────────────────────────────────────────────────
def wrap_keepall(draw, text: str, fnt, maxw: float) -> list[str]:
    """명시 줄바꿈은 유지하고, 넘칠 때는 단어(어절) 경계에서 끊는다.

    한글은 글자마다 폭이 비슷해 글자 단위로 끊으면 '되찾/는'처럼 말이 잘린다.
    띄어쓰기 단위로 먼저 채우고, 한 단어가 폭을 넘을 때만 글자로 쪼갠다.
    """
    out: list[str] = []
    for para in str(text or "").split("\n"):
        words = para.split(" ")
        line = ""
        for w in words:
            trial = (line + " " + w).strip()
            if not line or draw.textlength(trial, font=fnt) <= maxw:
                line = trial
                continue
            out.append(line)
            # 한 단어가 통째로 폭을 넘으면 글자 단위로 쪼갠다(영문 긴 단어·붙여쓴 한글).
            if draw.textlength(w, font=fnt) > maxw:
                cur = ""
                for ch in w:
                    if draw.textlength(cur + ch, font=fnt) <= maxw or not cur:
                        cur += ch
                    else:
                        out.append(cur)
                        cur = ch
                line = cur
            else:
                line = w
        out.append(line)
    return [ln for ln in out if ln.strip()] or [""]


def fit_head(draw, text: str, font_name: str, maxw: float,
             sizes=(132, 120, 110, 100, 92, 84, 76), max_lines: int = 3,
             prefer_lines: int = 0):
    """줄 수에 맞는 가장 큰 글━ — 짧은 문장은 크게, 긴 문장은 읽히는 크기로.

    prefer_lines(원문 줄 수)를 주면 '원문보다 줄이 늘지 않는' 크기를 먼저 찾는다.
    그렇지 않으면 '밤이 깊어질수록'이 '밤이 / 깊어질수록'처럼 한 단어만 남은 줄로 갈라진다.
    """
    best = None
    for s in sizes:
        f = font(font_name, s)
        lines = wrap_keepall(draw, text, f, maxw)
        if len(lines) <= max_lines:
            if best is None:
                best = (f, lines, s)
            if not prefer_lines or len(lines) <= prefer_lines:
                return f, lines, s
    if best:
        return best
    f = font(font_name, sizes[-1])
    return f, wrap_keepall(draw, text, f, maxw)[:max_lines], sizes[-1]


# ─────────────────────────────────────────────────────────────────────────────
# 2. 배경 — 그라데이션 + 광원 + 보케 입자 + 그레인 + 비네트 + 색보정 (numpy)
# ─────────────────────────────────────────────────────────────────────────────
def paint_background(ch: dict, *, size: tuple[int, int], index: int = 0,
                     seed: int = 0) -> "object":
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter

    th = ch.get("theme") or {}
    W, H = size
    c_top = np.array(hex_rgb(th.get("bg_top"), (16, 22, 34)), dtype=np.float32)
    c_bot = np.array(hex_rgb(th.get("bg_bottom"), (4, 6, 12)), dtype=np.float32)
    accent = np.array(hex_rgb(th.get("accent"), (160, 200, 255)), dtype=np.float32)

    y = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    # 3정거장 그라데이션 — 중간을 살짝 밝게 해 '판'이 아니라 '공기'로 보이게.
    mid = (c_top * 0.45 + c_bot * 0.55) * 1.10
    base = np.where(y < 0.5, c_top + (mid - c_top) * (y / 0.5),
                    mid + (c_bot - mid) * ((y - 0.5) / 0.5))
    img = np.repeat(base[:, None, :], W, axis=1)

    rng = np.random.default_rng(20261215 + seed + index)

    # 광원 — 장면마다 위치를 조금씩 옮겨 카메라가 도는 느낌.
    ang = (index * 1.7) % (2 * math.pi)
    lx = int(W * (0.5 + 0.28 * math.cos(ang)))
    ly = int(H * (0.22 + 0.10 * math.sin(ang)))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d2 = ((xx - lx) ** 2 + (yy - ly) ** 2) / (2.0 * (0.42 * min(W, H)) ** 2)
    glow = np.exp(-d2)[:, :, None]
    img = img + glow * (accent * 0.26 + 14.0)

    # 보케 — 흐린 원반 몇 개(빛망울). 배경이라 블러가 자연스럽다.
    bok = Image.new("L", (W, H), 0)
    bd = ImageDraw.Draw(bok)
    for _ in range(14 if W >= 1600 else 10):
        r = int(rng.uniform(0.03, 0.12) * min(W, H))
        cx, cy = int(rng.uniform(0, W)), int(rng.uniform(0, H))
        a = int(rng.uniform(16, 54))
        bd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=a)
    bok = bok.filter(ImageFilter.GaussianBlur(radius=min(W, H) * 0.012))
    bok_a = (np.asarray(bok, dtype=np.float32) / 255.0)[:, :, None]
    img = img + bok_a * (accent * 0.75 + c_top * 0.55)

    # 비네트 — 네 귀퉁이를 눌러 시선을 가운데로 모은다.
    nx = (xx / W - 0.5) * 2.0
    ny = (yy / H - 0.5) * 2.0
    rr = np.sqrt(nx ** 2 + ny ** 2) / math.sqrt(2.0)
    vig = 1.0 - 0.42 * np.clip(rr, 0, 1) ** 2.1
    img = img * vig[:, :, None]

    # 색보정(lift/gamma/gain) — 그림자에 채널색을 살짝 섞고 하이라이트를 따뜻하게.
    x = np.clip(img / 255.0, 0, 1)
    lift = np.array([0.012, 0.026, 0.040], dtype=np.float32)
    x = np.clip(x + lift * (1 - x) ** 2, 0, 1)
    x = np.power(x, 0.96)
    hi = np.clip((x - 0.72) / 0.28, 0, 1) ** 2
    x = np.clip(x + hi * np.array([0.05, 0.035, 0.0], dtype=np.float32), 0, 1)
    img = x * 255.0

    out8 = np.clip(img, 0, 255).astype(np.uint8)
    im = Image.fromarray(out8, "RGB")
    # 디더 — 어두운 그라데이션의 계단(밴딩)을 인코딩 전에 흩는다.
    try:
        noise = Image.effect_noise((W, H), 9).convert("RGB")
        im = Image.blend(im, noise, 0.02)
    except Exception:                                     # noqa: BLE001
        pass
    return im


# ─────────────────────────────────────────────────────────────────────────────
# 3. 글자 레이어 — 투명 PNG(1080×1920). 구절 단위로 따로 그려 키네틱 타이포를 만든다.
# ─────────────────────────────────────────────────────────────────────────────
def split_phrases(head: str, max_words: int = 3, max_chars: int = 14) -> list[str]:
    """한 장면의 헤드라인을 '구절'로 나눈다 — 한 번에 다 띄우지 않고 순서대로 박힌다."""
    raw = [ln.strip() for ln in str(head or "").split("\n") if ln.strip()]
    if not raw:
        return [""]
    parts: list[str] = []
    for ln in raw:
        if len(ln) <= max_chars:
            parts.append(ln)
            continue
        chunk: list[str] = []
        for w in ln.split(" "):
            trial = chunk + [w]
            if len(" ".join(trial)) > max_chars and chunk:
                parts.append(" ".join(chunk))
                chunk = [w]
            else:
                chunk = trial
        if chunk:
            parts.append(" ".join(chunk))
    # 너무 잘게 쪼개지면 문장이 토막 난다 — 최대 4덩이.
    while len(parts) > 4:
        parts = parts[:-2] + [" ".join(parts[-2:])]
    return parts or [""]


def _draw_block(d, ch: dict, *, head_lines=None, fnt=None, sub="", en="", kicker="",
                size=(1080, 1920), index=0, total=4, show_kicker=True, show_foot=True,
                align: str = "center", scale_h: float = 1.0, block_top: int | None = None,
                bright_from: int = 0):
    th = ch.get("theme") or {}
    W, H = size
    ink = hex_rgb(th.get("ink"), (250, 248, 244))
    ink_sub = hex_rgb(th.get("ink_sub"), (196, 190, 180))
    accent = hex_rgb(th.get("accent"), (230, 200, 160))
    accent_ink = hex_rgb(th.get("accent_ink"), (24, 18, 10))
    body_font = th.get("font_body", "IBMPlexSansKR-Regular")
    m = int(W * 0.088)

    if show_kicker and kicker:
        kf = font(body_font, max(24, int(W * 0.028)))
        kw = d.textlength(kicker, font=kf)
        kh = int(W * 0.028) + 24
        top = int(H * 0.155) if H >= W else int(H * 0.085)
        if align == "center":
            d.rounded_rectangle([W / 2 - kw / 2 - 22, top, W / 2 + kw / 2 + 22, top + kh],
                                radius=kh / 2, fill=accent)
            d.text((W / 2, top + kh / 2), kicker, font=kf, fill=accent_ink, anchor="mm")
        else:
            d.rounded_rectangle([m, top, m + kw + 44, top + kh], radius=kh / 2, fill=accent)
            d.text((m + 22, top + kh / 2), kicker, font=kf, fill=accent_ink, anchor="lm")

    if head_lines:
        line_h = int(fnt.size * 1.20 * scale_h)
        block_h = line_h * len(head_lines)
        sub_lines = []
        if sub:
            sf = font(body_font, max(26, int(W * 0.040)))
            sub_lines = wrap_keepall(d, sub, sf, W - m * 2)[:2]
            block_h += int(sf.size * 1.55) + int(W * 0.03)
        en_lines = []
        if en:
            ef = font(body_font, max(22, int(W * 0.031)))
            en_lines = wrap_keepall(d, en, ef, W - m * 2)[:2]
            block_h += int(ef.size * 1.6) + int(W * 0.022)

        base = 0.485 if H >= W else 0.45
        cy = int(block_top) if block_top is not None else int(H * base - block_h / 2)
        y = cy
        dim = tuple(int(c * 0.58 + ink[i] * 0.0) for i, c in enumerate(ink))
        dim = tuple(min(255, int(c * 0.62 + 40)) for c in ink)
        # 머리 위 짧은 강조선 — 자막 덩이의 중심을 잡아 준다.
        bar_y = y - int(W * 0.045)
        if align == "center":
            if bar_y > (int(H * (0.155 if H >= W else 0.085)) + int(W * 0.028) + 24 + 12):
                d.rounded_rectangle([W / 2 - 36, bar_y, W / 2 + 36, bar_y + 5],
                                    radius=3, fill=accent)
            for li, ln in enumerate(head_lines):
                col = ink if li >= bright_from else dim
                d.text((W / 2, y + line_h / 2), ln, font=fnt, fill=col, anchor="mm")
                y += line_h
            if sub_lines:
                y += int(W * 0.03)
                for ln in sub_lines:
                    d.text((W / 2, y + sf.size * 0.72), ln, font=sf, fill=ink_sub, anchor="mm")
                    y += int(sf.size * 1.55)
            if en_lines:
                y += int(W * 0.022)
                for ln in en_lines:
                    d.text((W / 2, y + ef.size * 0.7), ln, font=ef, fill=accent, anchor="mm")
                    y += int(ef.size * 1.6)
        else:
            if bar_y > (int(H * (0.155 if H >= W else 0.085)) + int(W * 0.028) + 24 + 12):
                d.rounded_rectangle([m, bar_y, m + 90, bar_y + 5], radius=3, fill=accent)
            for li, ln in enumerate(head_lines):
                col = ink if li >= bright_from else dim
                d.text((m, y), ln, font=fnt, fill=col)
                y += line_h
            if sub_lines:
                y += int(W * 0.03)
                for ln in sub_lines:
                    d.text((m, y), ln, font=sf, fill=ink_sub)
                    y += int(sf.size * 1.55)
            if en_lines:
                y += int(W * 0.022)
                for ln in en_lines:
                    d.text((m, y), ln, font=ef, fill=accent)
                    y += int(ef.size * 1.6)

    if show_foot:
        handle = str(ch.get("handle") or "")
        name = str(ch.get("name") or "")
        body_font_s = th.get("font_body", "IBMPlexSansKR-Regular")
        if handle:
            fsize = max(18, int(min(W, H) * 0.030))
            fh = font(body_font_s, fsize)
            nsize = max(15, int(fsize * 0.78))
            dots_h = 16 if total > 1 else 0
            block = fsize * 1.30 + nsize * 1.25 + dots_h + fsize * 0.6
            y0 = H - int(block) - int(min(W, H) * 0.030)
            if align == "center":
                d.text((W / 2, y0 + fsize * 0.6), handle, font=fh, fill=ink_sub, anchor="mm")
                d.text((W / 2, y0 + fsize * 1.28 + nsize * 0.6), name,
                       font=font(body_font_s, nsize), fill=(150, 142, 132), anchor="mm")
                if total > 1:
                    dy = y0 + fsize * 1.28 + nsize * 1.3 + 8
                    x0 = W / 2 - (total - 1) * 11
                    for i in range(total):
                        col = accent if i == index else (92, 86, 78)
                        d.ellipse([x0 + i * 22, dy, x0 + i * 22 + 10, dy + 10], fill=col)
            else:
                d.text((m, y0), handle, font=fh, fill=ink_sub)
                d.text((m, y0 + fsize * 1.30), name, font=font(body_font_s, nsize),
                       fill=(150, 142, 132))


def paint_text_layer(ch: dict, *, size=(1080, 1920), head: str | None = None,
                     lines: list[str] | None = None, fnt=None, block_top: int | None = None,
                     bright_from: int = 0,
                     sub: str = "", en: str = "", kicker: str = "", index: int = 0,
                     total: int = 4, show_kicker: bool = True, show_foot: bool = True,
                     align: str = "center") -> "object":
    """투명 배경 위에 글자만. head=None 이면 kicker/꼬리만 있는 판(장면 내내 유지)."""
    from PIL import Image, ImageDraw, ImageFilter

    W, H = size
    th = ch.get("theme") or {}
    head_font = th.get("font_head", "IBMPlexSansKR-Bold")
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = int(W * 0.088)

    head_lines = lines
    if head_lines is None and head:
        prefer = max(1, len([x for x in str(head).split("\n") if x.strip()]))
        fnt, head_lines, _sz = fit_head(d, head, head_font, W - m * 2,
                                        sizes=(int(W * 0.122), int(W * 0.112), int(W * 0.102),
                                               int(W * 0.092), int(W * 0.084), int(W * 0.076),
                                               int(W * 0.070)),
                                        prefer_lines=prefer)
    _draw_block(d, ch, head_lines=head_lines, fnt=fnt, sub=sub, en=en, kicker=kicker,
                size=size, index=index, total=total, show_kicker=show_kicker,
                show_foot=show_foot, align=align, block_top=block_top,
                bright_from=bright_from)

    # 글자 뒤 부드러운 그림자 — 밝은 배경에서도 읽히게(외곽선 대신 발광).
    if head or head_lines:
        glow = img.filter(ImageFilter.GaussianBlur(radius=max(6, int(W * 0.012))))
        out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        out.alpha_composite(glow, (0, 0))
        out.alpha_composite(img, (0, 0))
        return out
    return img


def layout_head(ch: dict, head: str, size=(1080, 1920)) -> dict:
    """한 장면의 헤드라인 타이포 배치를 한 번만 정한다 — 구절 레이어들이 서로 흘트러지지 않게."""
    from PIL import Image, ImageDraw

    W, H = size
    th = ch.get("theme") or {}
    head_font = th.get("font_head", "IBMPlexSansKR-Bold")
    body_font = th.get("font_body", "IBMPlexSansKR-Regular")
    m = int(W * 0.088)
    probe = Image.new("RGBA", (8, 8))
    d = ImageDraw.Draw(probe)
    prefer = max(1, len([x for x in str(head).split("\n") if x.strip()]))
    fnt, lines, _sz = fit_head(d, head, head_font, W - m * 2,
                               sizes=(int(W * 0.122), int(W * 0.112), int(W * 0.102),
                                      int(W * 0.092), int(W * 0.084), int(W * 0.076),
                                      int(W * 0.070)),
                               prefer_lines=prefer)
    line_h = int(fnt.size * 1.20)
    block_h = line_h * max(1, len(lines))
    base = 0.485 if H >= W else 0.46
    block_top = int(H * base - block_h / 2)
    return {"font": fnt, "lines": lines, "line_h": line_h, "block_top": block_top,
            "size": fnt.size, "body_font": body_font, "margin": m}


# ─────────────────────────────────────────────────────────────────────────────
# 4. 장면 렌더 — 배경 무빙 + 글자 오버레이 + 그레인/비네트
# ─────────────────────────────────────────────────────────────────────────────
def paint_dust(size=(1080, 1920), seed: int = 0):
    """앞경 플레이팅 — 화면 앞을 느리게 떠다니는 먼지/불티. 깊이감을 만든다."""
    from PIL import Image, ImageDraw, ImageFilter
    import random as _rnd
    W, H = size
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rng = _rnd.Random(4242 + seed)
    for _ in range(110):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        small = rng.random() < 0.82
        r = rng.uniform(1.2, 3.8) if small else rng.uniform(9, 18)
        a = int(rng.uniform(22, 78)) if small else int(rng.uniform(8, 20))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 246, 232, a))
    return img.filter(ImageFilter.GaussianBlur(0.7))


def _motion(index: int, dur: float, scale: float = 1.0) -> dict:
    """장면별 카메라 움직임. 첫 장면은 '펀치 인'으로 2초 안에 시선을 잡는다.

    scale 은 스타일 규칙(reel_style motion.scale)의 무빙 강도 — 1.0 이면 기존과 똑같다.
    """
    s = max(0.5, min(2.2, float(scale or 1.0)))
    pick = index % 4
    if index == 0:
        return {"kind": "punch", "dx": 0, "dy": 0}
    if pick == 1:
        return {"kind": "zoom_in", "dx": round(26 * s), "dy": round(-18 * s)}
    if pick == 2:
        return {"kind": "zoom_out", "dx": round(-22 * s), "dy": round(16 * s)}
    if pick == 3:
        return {"kind": "pan_left", "dx": round(-46 * s), "dy": 0}
    return {"kind": "pan_right", "dx": round(46 * s), "dy": 0}


def _zoom_expr(kind: str, frames: int, scale: float = 1.0) -> str:
    s = max(0.5, min(2.2, float(scale or 1.0)))
    if kind == "punch":
        n1 = max(1, int(frames * 0.18))
        p0, p1 = 1 + 0.15 * s, 1 + 0.02 * s
        return (f"if(lte(on,{n1}),{p0:.4f}-{(0.13 * s):.4f}*on/{n1},"
                f"{p1:.4f}+{(0.06 * s):.4f}*(on-{n1})/{max(1, frames)})")
    if kind == "zoom_out":
        return f"{1 + 0.12 * s:.4f}-{(0.10 * s):.4f}*on/{max(1, frames)}"
    if kind in ("pan_left", "pan_right"):
        return f"{1.08 + 0.05 * max(0.0, s - 1.0):.4f}" if s != 1.0 else "1.08"
    return f"1.01+{(0.09 * s):.4f}*on/{max(1, frames)}"


def _pan_expr(motion: dict, frames: int) -> tuple[str, str]:
    dx, dy = motion.get("dx", 0), motion.get("dy", 0)
    if not dx and not dy:
        return "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    x = f"iw/2-(iw/zoom/2)+({dx})*on/{max(1, frames)}"
    y = f"ih/2-(ih/zoom/2)+({dy})*on/{max(1, frames)}"
    return x, y


def render_scene(ch: dict, scene: dict, workdir: str, *, index: int, total: int,
                 dur: float, size=(1080, 1920), tag: str = "s",
                 bg_image: str = "", style: dict | None = None) -> dict:
    """장면 1개 → 무음 mp4(글자·무빙 포함). bg_image 가 있으면 생성 이미지를 배경으로 쓴다.

    style(릴스 스타일 규칙)이 있으면 컷 페이드·무빙 강도·색보정·하단 자막 띠(팝)를 따른다.
    style=None 이면 지금까지의 기본값 그대로(기존 결과 무손상).
    """
    ff = ffmpeg()
    if not ff:
        return {"ok": False, "error": "ffmpeg 없음"}
    W, H = size
    durs = max(1.0, float(dur))
    frames = max(2, int(round(durs * FPS)))
    # ── 스타일 규칙(없으면 기본값 = 기존 상수) ──
    try:
        import reel_style as RS
        st = RS.normalize_style(style)
    except Exception:                                     # noqa: BLE001
        RS = None
        st = {"name": "default", "rhythm": {"fade_seconds": FADE},
              "motion": {"scale": 1.0},
              "color": {"contrast": 1.05, "saturation": 1.06, "gamma": 0.985,
                        "grain": 5, "vignette": "PI/4.6"},
              "caption": {"bar": False, "pop": False}}
    fade_sec = float(st["rhythm"].get("fade_seconds") or FADE)
    m_scale = float(st["motion"].get("scale") or 1.0)

    bw, bh = int(round(W * BG_SUPERSAMPLE)), int(round(H * BG_SUPERSAMPLE))
    bg_path = os.path.join(workdir, f"{tag}{index}_bg.png")
    bg_source = "paint"
    if not os.path.exists(bg_path):
        if bg_image and os.path.exists(bg_image):
            try:
                import cinema_assets as CA
                CA.prepare_background(bg_image, ch, size=(bw, bh), seed=index).save(bg_path, "PNG")
                bg_source = "image"
            except Exception as exc:                                # noqa: BLE001
                log(f"배경 이미지 사용 실패({type(exc).__name__}) — 그라데이션으로 대체")
        if bg_source == "paint":
            # 스타일·테마에 배경 패턴(motion_patterns: synthwave · hud · bauhaus …)이 있으면 그걸로 그린다.
            pat = str(st.get("pattern") or (ch.get("theme") or {}).get("pattern") or "").strip().lower()
            painted = False
            if pat and pat != "minimal":
                try:
                    import motion_patterns as MP
                    MP.paint(pat, ch, size=(bw, bh), index=index,
                             seed=index * 7 + 3).save(bg_path, "PNG", optimize=False)
                    bg_source = f"pattern:{pat}"
                    painted = True
                except Exception as exc:                        # noqa: BLE001
                    log(f"패턴 배경 건너뜀({type(exc).__name__}) — 그라데이션으로 대체")
            if not painted:
                paint_background(ch, size=(bw, bh), index=index, seed=index * 7 + 3).save(bg_path, "PNG", optimize=False)

    align = str((ch.get("theme") or {}).get("layout") or "center")
    align = "center" if align == "center" else "left"

    head = str(scene.get("head") or "")
    kicker = str(scene.get("kicker") or "")
    sub = str(scene.get("sub") or "")
    en = str(scene.get("en") or "")

    # 고정 레이어(킥커 + 꼬리)와 구절 레이어를 따로 — 구절만 갈아 끼운다.
    layers: list[dict] = []
    dust_path = os.path.join(workdir, f"{tag}{index}_dust.png")
    paint_dust((W, H), seed=index * 13 + 5).save(dust_path, "PNG")
    layers.append({"path": dust_path, "a": 0.0, "b": durs, "drift": 0,
                   "yexpr": f"(t/{durs:.3f})*{int(H * 0.035)}"})
    static_top = paint_text_layer(ch, size=(W, H), head=None, kicker=kicker, index=index,
                                  total=total, show_kicker=True, show_foot=True, align=align)
    top_path = os.path.join(workdir, f"{tag}{index}_top.png")
    static_top.save(top_path, "PNG")
    layers.append({"path": top_path, "a": 0.0, "b": durs, "drift": 0})

    phrases: list[str] = []
    if head.strip():
        lay = layout_head(ch, head, size=(W, H))
        lines = lay["lines"]
        nl = max(1, len(lines))
        if nl == 1:
            groups = [1]
        elif nl <= 4:
            groups = list(range(1, nl + 1))
        else:
            step = nl / 4.0
            groups = sorted({max(1, int(round(step * k))) for k in range(1, 5)})
        prev = 0
        each = durs / max(1, len(groups))
        for i, upto in enumerate(groups):
            img = paint_text_layer(
                ch, size=(W, H), lines=lines[:upto], fnt=lay["font"], block_top=lay["block_top"],
                sub=(sub if i == len(groups) - 1 else ""),
                en=(en if i == len(groups) - 1 else ""),
                index=index, total=total, show_kicker=False, show_foot=False, align=align)
            p = os.path.join(workdir, f"{tag}{index}_p{i}.png")
            img.save(p, "PNG")
            phrases.append(" ".join(lines[prev:upto]))
            prev = upto
            a = i * each
            b = durs if i == len(groups) - 1 else (i + 1) * each + fade_sec * 0.5
            layers.append({"path": p, "a": round(a, 3), "b": round(min(durs, b), 3), "drift": 22})

    # ── 하단 자막 띠 — 참고 릴스에서 잰 '통통 튀는 굵은 자막' 규칙이 있을 때만 ──
    cap_layers = 0
    cap_cfg = st.get("caption") or {}
    if RS is not None and cap_cfg.get("bar") and phrases:
        try:
            n_g = max(1, len(phrases))
            each_g = durs / n_g
            for i, ph in enumerate(phrases):
                a = i * each_g
                b = durs if i == n_g - 1 else (i + 1) * each_g + fade_sec * 0.5
                b = round(min(durs, b), 3)
                pc = os.path.join(workdir, f"{tag}{index}_cap{i}.png")
                RS.paint_caption_layer(ch, ph, style=st, size=(W, H), scale=1.0).save(pc, "PNG")
                layers.append({"path": pc, "a": round(a, 3), "b": b, "drift": 0})
                cap_layers += 1
                if cap_cfg.get("pop"):
                    pp = os.path.join(workdir, f"{tag}{index}_cap{i}_pop.png")
                    RS.paint_caption_layer(ch, ph, style=st, size=(W, H), scale=1.09).save(pp, "PNG")
                    layers.append({"path": pp, "a": round(a, 3), "b": round(min(durs, a + 0.11), 3), "drift": 0})
        except Exception as exc:                          # noqa: BLE001 - 자막 띠 실패가 장면을 막지 않는다
            log(f"자막 띠 건너뜀({type(exc).__name__}: {str(exc)[:80]})")

    motion = _motion(index, durs, scale=m_scale)
    zexpr = _zoom_expr(motion["kind"], frames, scale=m_scale)
    xexpr, yexpr = _pan_expr(motion, frames)

    # -threads 1: 1080×1920 PNG 레이어를 여러 장 겹칠 때 ffmpeg 스레드별 프레임 버퍼가
    #   메모리를 크게 잡아 "Cannot allocate memory"(thread_get_buffer)로 죽는 환경이 있다(2026-12-21 실측).
    cmd = [ff, "-y", "-v", "error", "-threads", "1", "-loop", "1", "-framerate", str(FPS),
           "-t", f"{durs:.3f}", "-i", bg_path]
    for lay in layers:
        cmd += ["-threads", "1", "-loop", "1", "-framerate", str(FPS), "-t", f"{durs:.3f}", "-i", lay["path"]]

    fc = [f"[0:v]scale={bw}:{bh},zoompan=z='{zexpr}':x='{xexpr}':y='{yexpr}':d={frames}:"
          f"s={W}x{H}:fps={FPS},setsar=1[bgv]"]
    last = "bgv"
    for i, lay in enumerate(layers):
        a, b, drift = lay["a"], lay["b"], lay["drift"]
        fin = min(FADE, max(0.12, (b - a) * 0.35))
        fout = min(FADE, max(0.12, (b - a) * 0.30))
        chain = (f"[{i + 1}:v]format=rgba,"
                 f"fade=t=in:st={a:.3f}:d={fin:.3f}:alpha=1,"
                 f"fade=t=out:st={max(a, b - fout):.3f}:d={fout:.3f}:alpha=1[l{i}]")
        fc.append(chain)
        if lay.get("yexpr"):
            yexpr_l = f"'{lay['yexpr']}'"
        else:
            yexpr_l = f"'(1-min(1,max(0,(t-{a:.3f})/0.55)))*{drift}'" if drift else "0"
        fc.append(f"[{last}][l{i}]overlay=x=0:y={yexpr_l}:enable='between(t,{a:.3f},{b:.3f})'[o{i}]")
        last = f"o{i}"

    # 필름 텍스처 — 약한 그레인 + 비네트 + 색보정(스타일 규칙의 color 값을 따른다). 마지막에 yuv420p.
    col = st.get("color") or {}
    fc.append(f"[{last}]eq=contrast={float(col.get('contrast', 1.05)):.3f}:"
              f"saturation={float(col.get('saturation', 1.06)):.3f}:"
              f"gamma={float(col.get('gamma', 0.985)):.3f},"
              f"vignette=angle={col.get('vignette', 'PI/4.6')},"
              f"noise=alls={int(col.get('grain', 5))}:allf=t+u,format=yuv420p[vout]")

    seg = os.path.join(workdir, f"{tag}{index}.mp4")
    mark = os.path.join(workdir, f"{tag}{index}.style")
    want = str(st.get("name") or "default")
    if os.path.exists(seg) and os.path.getsize(seg) > 20000:
        same_style = (style is None) or (os.path.exists(mark) and open(mark, encoding="utf-8").read().strip() == want)
        if same_style:
            return {"ok": True, "path": seg, "seconds": durs, "layers": len(layers),
                    "phrases": phrases, "motion": motion["kind"], "bg": bg_path,
                    "bg_source": bg_source, "resumed": True, "caption_layers": cap_layers}
    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-t", f"{durs:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-movflags", "+faststart", seg]
    r = run(cmd)
    if r.returncode != 0:
        return {"ok": False, "error": f"장면 {index + 1} 인코딩 실패: {(r.stderr or '')[-400:]}"}
    try:
        with open(mark, "w", encoding="utf-8") as f:
            f.write(want)
    except OSError:
        pass
    return {"ok": True, "path": seg, "seconds": durs, "layers": len(layers),
            "phrases": phrases, "motion": motion["kind"], "bg": bg_path, "bg_source": bg_source,
            "caption_layers": cap_layers}


# ─────────────────────────────────────────────────────────────────────────────
# 5. 이어 붙이기 — 하드컷이 아니라 xfade 전환
# ─────────────────────────────────────────────────────────────────────────────
def _join_pass(segments: list[str], durs: list[float], out_mp4: str, *, xfade: float,
               transitions: list[str] | None = None) -> dict:
    ff = ffmpeg()
    trans = list(transitions) if transitions else ["fade", "smoothleft", "fadeblack", "smoothup"]
    cmd = [ff, "-y", "-v", "error"]
    for s in segments:
        cmd += ["-i", s]
    fc = []
    last = "[0:v]"
    offset = 0.0
    for i in range(1, len(segments)):
        offset += durs[i - 1] - xfade
        t = trans[(i - 1) % len(trans)]
        outl = f"[vx{i}]"
        fc.append(f"{last}[{i}:v]xfade=transition={t}:duration={xfade:.3f}:offset={max(0.0, offset):.3f}{outl}")
        last = outl
    cmd += ["-filter_complex", ";".join(fc), "-map", last,
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-r", str(FPS), "-threads", "3", "-movflags", "+faststart", out_mp4]
    r = run(cmd)
    if r.returncode != 0:
        return {"ok": False, "error": f"전환 결합 실패: {(r.stderr or '')[-300:]}"}
    return {"ok": True, "path": out_mp4,
            "seconds": round(sum(durs) - xfade * max(0, len(durs) - 1), 2)}


def join_scenes(segments: list[str], durs: list[float], out_mp4: str,
                *, xfade: float = XFADE, batch: int = 6, level: int = 0,
                transitions: list[str] | None = None) -> dict:
    """장면들을 xfade 로 잇는다.

    xfade 를 한 줄에 10개 이상 이으면 필터가 프레임을 쌓아 메모리가 터진다(실측: 8개에서
    Cannot allocate memory). 그래서 3장씩 끊어 이어 붙이고, 그 결과를 또 이어 붙이는
    나무 구조로 합친다 — 장면이 몇 개라도 같은 품질로 끝난다.
    """
    ff = ffmpeg()
    if not ff:
        return {"ok": False, "error": "ffmpeg 없음"}
    if len(segments) == 1:
        r = run([ff, "-y", "-v", "error", "-i", segments[0], "-c", "copy", out_mp4])
        return {"ok": True, "path": out_mp4} if r.returncode == 0 else {"ok": False, "error": r.stderr[-300:]}
    if len(segments) <= batch:
        return _join_pass(segments, durs, out_mp4, xfade=xfade, transitions=transitions)

    workdir = os.path.dirname(out_mp4) or "."
    tmp_segs: list[str] = []
    tmp_durs: list[float] = []
    for ci in range(0, len(segments), batch):
        part = segments[ci:ci + batch]
        pd = list(durs[ci:ci + batch])
        dst = os.path.join(workdir, f"_join{level}_{ci // batch}.mp4")
        if len(part) == 1:
            shutil.copyfile(part[0], dst)
            tmp_segs.append(dst)
            tmp_durs.append(pd[0])
            continue
        r = _join_pass(part, pd, dst, xfade=xfade, transitions=transitions)
        if not r.get("ok"):
            return r
        tmp_segs.append(dst)
        tmp_durs.append(float(r["seconds"]))
    return join_scenes(tmp_segs, tmp_durs, out_mp4, xfade=xfade, batch=batch, level=level + 1,
                       transitions=transitions)


# ─────────────────────────────────────────────────────────────────────────────
# 6. 음악 — 코드 진행 · 리버브(합성 IR) · 스테레오 · 리미터 (numpy)
# ─────────────────────────────────────────────────────────────────────────────
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8,
        "A": 9, "A#": 10, "B": 11}
PROG: dict[str, list[list[tuple[int, int]]]] = {
    # (반음, 옥타브)
    "ambient_night": [[(-3, 3), (0, 4), (4, 4), (7, 4)],
                      [(-4, 3), (0, 3), (3, 4), (7, 4)],
                      [(-8, 3), (-1, 3), (2, 4), (7, 4)],
                      [(-5, 3), (-1, 4), (2, 4), (6, 4)]],
    "lofi_piano": [[(0, 4), (4, 4), (7, 4), (11, 4)],
                   [(-3, 3), (0, 4), (4, 4), (7, 4)],
                   [(-4, 3), (0, 4), (3, 4), (7, 4)],
                   [(-5, 3), (-1, 4), (2, 4), (7, 4)]],
    "soft_focus": [[(0, 4), (7, 4), (11, 4)],
                   [(-5, 3), (-1, 4), (2, 4)],
                   [(-3, 3), (0, 4), (7, 4)],
                   [(-4, 3), (0, 4), (3, 4)]],
    "warm_calm": [[(-7, 3), (-3, 3), (0, 4), (4, 4)],
                  [(-9, 3), (-5, 3), (-2, 4), (2, 4)],
                  [(-4, 3), (0, 4), (3, 4), (7, 4)],
                  [(-5, 3), (-1, 4), (2, 4), (6, 4)]],
}
STYLE_MIX = {"ambient_night": (0.34, 0.30, 0.20, 0.030),
             "lofi_piano": (0.30, 0.44, 0.22, 0.022),
             "soft_focus": (0.30, 0.34, 0.26, 0.016),
             "warm_calm": (0.32, 0.28, 0.26, 0.020)}


def _hz(semi: int, octave: int) -> float:
    return 440.0 * (2 ** ((semi - 9) / 12.0 + (octave - 4)))


def _lowpass(x, sr: int, cut: float):
    """주파수 영역 1차 로우패스 — 패드를 부드럽게(톱니 느낌 제거)."""
    import numpy as np
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / sr)
    H = 1.0 / np.sqrt(1.0 + (f / max(20.0, cut)) ** 2)
    return np.fft.irfft(X * H, n)


def _reverb(x, sr: int, tau: float = 2.6, wet: float = 0.30, seed: int = 1):
    """합성 임펄스 응답(지수 감쇠 노이즈)으로 공간감을 만든다 — 음반의 '방'. """
    import numpy as np
    rng = np.random.default_rng(seed)
    ir_len = int(sr * min(4.0, tau * 1.6))
    t = np.arange(ir_len) / sr
    ir = rng.normal(0, 1, ir_len) * np.exp(-t / tau)
    ir[: int(0.012 * sr)] *= np.linspace(0, 1, int(0.012 * sr))
    ir /= max(1e-9, np.sqrt(np.sum(ir ** 2)))
    n = len(x) + ir_len - 1
    nfft = 1 << (n - 1).bit_length()
    wet_sig = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[: len(x)]
    return (1 - wet) * x + wet * wet_sig


def compose_music(style: str, seconds: float, sr: int = 44100, *, seed: int = 711739):
    """채널 스타일에 맞춘 곡 한 판. 패드 + 플럭 아르페지오 + 서브베이스 + 심벌 + 에어."""
    import numpy as np
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    t = np.arange(n) / sr
    pad_amt, pluck_amt, bass_amt, air_amt = STYLE_MIX.get(style, STYLE_MIX["ambient_night"])
    prog = PROG.get(style, PROG["ambient_night"])
    seg = seconds / len(prog)

    pad = np.zeros(n)
    pluck = np.zeros(n)
    bass = np.zeros(n)
    bell = np.zeros(n)

    for ci, chord in enumerate(prog):
        i0, i1 = int(ci * seg * sr), min(n, int((ci + 1) * seg * sr))
        if i1 <= i0:
            continue
        ln = i1 - i0
        local = np.arange(ln) / sr
        env = np.ones(ln)
        a = int(min(1.6, seg * 0.45) * sr)
        r = int(min(1.5, seg * 0.40) * sr)
        if a > 1:
            env[:a] = np.sin(np.linspace(0, math.pi / 2, a)) ** 2
        if r > 1:
            env[-r:] *= np.cos(np.linspace(0, math.pi / 2, r)) ** 2
        for (semi, octv) in chord:
            f0 = _hz(semi, octv)
            for det in (0.9975, 1.0, 1.0025):
                pad[i0:i1] += 0.55 * np.sin(2 * np.pi * f0 * det * local + rng.uniform(0, 6.28))
            pad[i0:i1] += 0.18 * np.sin(2 * np.pi * f0 * 2 * local)
        pad[i0:i1] *= env / max(1, len(chord))

        # 플럭 아르페지오 — 8분음표로 화음을 굴린다.
        bpm = {"lofi_piano": 72, "soft_focus": 78, "ambient_night": 60, "warm_calm": 64}.get(style, 70)
        step = 60.0 / bpm / 2
        k = 0
        for tt in np.arange(0, seg - 0.05, step):
            semi, octv = chord[k % len(chord)]
            k += 1
            f = _hz(semi, octv + 1)
            start = int(tt * sr)
            if start >= ln:
                break
            pl = np.arange(ln - start) / sr
            dec = np.exp(-pl * (3.4 if style == "lofi_piano" else 2.4))
            tone = (np.sin(2 * np.pi * f * pl) + 0.34 * np.sin(2 * np.pi * f * 2 * pl)
                    + 0.12 * np.sin(2 * np.pi * f * 3 * pl))
            pluck[i0 + start:i1] += 0.30 * dec[: i1 - (i0 + start)] * tone[: i1 - (i0 + start)]

        # 서브 베이스 — 근음 한 옥타브 아래, 아주 낮게.
        root = _hz(chord[0][0], chord[0][1] - 1)
        bass[i0:i1] += 0.32 * env * np.sin(2 * np.pi * root * local)

        # 심벌/벨 — 구간 첫머리에 한 번, 긴 잔향.
        if ci % 2 == 0:
            f = _hz(chord[-1][0], chord[-1][1] + 1)
            pl = np.arange(ln) / sr
            bell[i0:i1] += 0.10 * np.exp(-pl * 1.2) * np.sin(2 * np.pi * f * pl)

    pad = _lowpass(pad, sr, 2600 if style != "soft_focus" else 3200)
    pluck = _lowpass(pluck, sr, 5200)
    bass = _lowpass(bass, sr, 180)

    # 에어 — 아주 옅은 노이즈 베드(비·방 공기). 1/f 근사로 부드럽게.
    white = rng.normal(0, 1, n)
    air = _lowpass(white, sr, 900) * 3.0

    mix = pad_amt * pad + pluck_amt * pluck + bass_amt * bass + bell + air_amt * air
    mix = _reverb(mix, sr, tau=2.8 if style == "ambient_night" else 2.0, wet=0.32, seed=seed)

    # 페이드 인/아웃(곡의 시작과 끝을 '열고 닫는다')
    fin, fout = int(1.2 * sr), int(2.0 * sr)
    if fin + fout < n:
        mix[:fin] *= np.linspace(0, 1, fin) ** 1.4
        mix[-fout:] *= np.cos(np.linspace(0, math.pi / 2, fout)) ** 1.2

    # 스테레오 — 좌우에 다른 리버브와 8ms 지연(Haas)으로 폭을 준다.
    left = _reverb(mix, sr, tau=2.2, wet=0.18, seed=seed + 11)
    right = np.roll(_reverb(mix, sr, tau=2.5, wet=0.18, seed=seed + 23), int(0.008 * sr))
    st = np.stack([left, right], axis=1)

    # 소프트 리미터 → -16 dBFS 근처로 프리마스터(최종 음량은 loudnorm 2패스가 잡는다).
    peak = float(np.max(np.abs(st))) or 1.0
    st = np.tanh(st / peak * 1.4) / math.tanh(1.4)
    st *= 0.72
    return st.astype(np.float32)


def write_wav(path: str, stereo, sr: int = 44100) -> dict:
    import numpy as np
    pcm = np.clip(stereo * 32767, -32768, 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(pcm.shape[1] if pcm.ndim > 1 else 1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return {"ok": True, "path": path, "seconds": round(len(pcm) / sr, 2)}


# ─────────────────────────────────────────────────────────────────────────────
# 7. 내레이션 (edge-tts · 신경망 음성) + 덕킹 + 라우드니스 마스터
# ─────────────────────────────────────────────────────────────────────────────
def ensure_tts() -> bool:
    """edge-tts 가 없으면 한 번 설치한다 — 워크플로 파일 수정 없이도 내레이션이 살아 있게."""
    try:
        import edge_tts  # noqa: F401
        return True
    except ImportError:
        pass
    try:
        r = run([sys.executable, "-m", "pip", "install", "--quiet",
                 "--disable-pip-version-check", "edge-tts"], timeout=240)
        if r.returncode != 0:
            return False
        import edge_tts  # noqa: F401
        return True
    except Exception:                                        # noqa: BLE001
        return False


def _tts_cache_dir(workdir: str) -> str:
    d = os.path.join(workdir, "_tts")
    os.makedirs(d, exist_ok=True)
    return d


def speak(text: str, out_mp3: str, *, lang: str = "ko", rate: str = "-6%",
          pitch: str = TTS_PITCH) -> dict:
    """한 문장을 신경망 음성으로. 같은 문장·같은 설정은 캐시한다(회차 반복 시 비용 0)."""
    if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 1500:
        return {"ok": True, "path": out_mp3, "cached": True}
    voice = VOICE.get(lang, VOICE["ko"])
    cmd = [sys.executable, "-m", "edge_tts", "--voice", voice, f"--rate={rate}",
           f"--pitch={pitch}", "--text", text, "--write-media", out_mp3]
    try:
        r = run(cmd, timeout=120)
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if r.returncode != 0 or not os.path.exists(out_mp3) or os.path.getsize(out_mp3) < 1500:
        return {"ok": False, "error": (r.stderr or r.stdout or "")[-200:]}
    return {"ok": True, "path": out_mp3}


def audio_seconds(path: str) -> float:
    fp = ffprobe()
    r = run([fp, "-v", "quiet", "-show_entries", "format=duration", "-of", "csv=p=0", path], timeout=60)
    try:
        return float((r.stdout or "0").strip() or 0)
    except ValueError:
        return 0.0


def _tts_text(sl: dict) -> str:
    """장면에서 입으로 읽을 문장 — say 가 있으면 그걸, 빈 문자열이면 침묵(호흡), 없으면 head."""
    t = str(sl.get("say") if "say" in sl else sl.get("head") or "")
    t = re.sub(r"\s*[\n\r—–]\s*", " ", t)
    return re.sub(r"\s{2,}", " ", t).strip()


def humanize_slides(script: dict, ch: dict, workdir: str) -> dict:
    """장면의 `say` 를 사람 말로 다시 쓴다(human_voice) — 같은 문안·같은 결과는 캐시."""
    if not HUMAN_VOICE:
        return {"ok": False, "why": "HUMAN_VOICE=0"}
    try:
        import human_voice as HV
    except Exception as exc:                              # noqa: BLE001 - 모듈 없으면 옛 경로
        log(f"사람 말 엔진 없음: {type(exc).__name__}")
        return {"ok": False, "why": "no module"}
    slides_in = list(script.get("slides") or [])
    if not slides_in:
        return {"ok": False, "why": "no slides"}
    cache = os.path.join(workdir, "_voice", "say.json")
    key = abs(hash(json.dumps([[str(s.get("head") or ""), str(s.get("sub") or ""),
                               str(s.get("say") if "say" in s else "\u0000")]
                              for s in slides_in], ensure_ascii=False))) % 10 ** 9
    old = load(cache, {})
    if old.get("key") == key and len(old.get("says") or []) == len(slides_in):
        says, source = old["says"], old.get("source", "cache")
        heads = old.get("heads") or []
    else:
        # force=False — 이미 사람 말로 쓰인 문안(autopilot 이 만든 회차)은 건드리지 않는다.
        #   CI 렌더 잡에는 LLM 키가 없을 수 있는데, force 로 덮으면 규칙 엔진이 좋은 문장을 망친다.
        res = HV.humanize(script, ch, force=False, budget_s=54.0)
        says = res.get("says") or []
        heads = res.get("heads") or []
        source = res.get("source") or "none"
        if len(says) == len(slides_in):
            save(cache, {"key": key, "says": says, "heads": heads, "source": source})
        log(f"사람 말 — {source} · 문어체 {res.get('flags_before')}건 → "
            f"{res.get('flags_after')}건 · 예상 {res.get('estimate_s')}초")
    slides = []
    for i, (sl, say) in enumerate(zip(slides_in, says)):
        sl2 = dict(sl)
        sl2["say"] = say
        if i < len(heads) and str(heads[i] or "").strip():
            sl2["head"] = heads[i]
        slides.append(sl2)
    return {"ok": len(slides) == len(slides_in), "slides": slides, "source": source}


def _rate_bump(rate: str, bump: int) -> str:
    try:
        v = int(str(rate).strip().replace("%", "").replace("+", ""))
    except ValueError:
        v = -6
    v = max(-14, min(6, v + bump))
    return f"{v:+d}%"


def plan_narration(script: dict, ch: dict, workdir: str, *, base_durs: list[float],
                   max_total: float = 58.0) -> dict:
    """장면별 문장 → 음성 클립 + 장면 길이.

    2026-12-15 개편(대표 "넘 말이 ai답다"):
      ① `say` 가 문어체면 사람 말로 다시 쓴다(human_voice — LLM 1순위, 규칙 폴백).
      ② 장면마다 속도·음높이를 조금씩 다르게 준다(`HV.pace`) — 같은 속도로 읽으면 낭독이 된다.
      ③ 문장 뒤 무음을 고정 0.42초에서 0.18~0.35초 차등으로 바꿨다(호흡).
      ④ 그래도 길면 장면을 지우기 전에 전장을 +3%p씩 빠르게 해 본다(내용이 먼저다).
    """
    lang = str((ch.get("global") or {}).get("primary") or ch.get("language") or "ko")
    slides = list(script.get("slides") or [])
    cache = _tts_cache_dir(workdir)
    if not ensure_tts():
        return {"ok": False, "error": "내레이션 엔진(edge-tts) 없음 — pip install edge-tts 필요"}
    hv = humanize_slides(script, ch, workdir)
    if hv.get("ok"):
        slides = hv["slides"]
    try:
        import human_voice as HV
    except Exception:                                     # noqa: BLE001
        HV = None
    from concurrent.futures import ThreadPoolExecutor
    voice = VOICE.get(lang, VOICE["ko"])
    last_err = ""

    def pace_of(i: int, txt: str) -> dict:
        if HV:
            return HV.pace(i, HV.role_of(slides[i], i, len(slides)), txt, base_pitch=int(TTS_PITCH.split("Hz")[0]))
        return {"rate": "-6%", "pitch": TTS_PITCH, "gap": 0.24}

    def _out(txt: str, rate: str, pitch: str) -> str:
        # 2026-12-21 — 캐시 파일명을 결정적으로(md5) — 프로세스마다 달라지는 hash() 로는 재실행 시 캐시가 안 맞았다.
        key = re.sub(r"[^0-9A-Za-z가-힣]+", "", txt)[:32]
        tag = re.sub(r"[^0-9A-Za-z]+", "", voice)[-10:]
        digest = hashlib.md5(txt.encode("utf-8")).hexdigest()[:8]
        return os.path.join(cache, f"{lang}-{tag}-{digest}-{key}-"
                                   f"{rate.strip('%+-')}-{pitch.strip('Hz+-').replace('-', 'm')}.mp3")

    def _one(job):
        i, txt, rate, pitch = job
        if not txt:
            return (i, "", 0.0, "")
        out = _out(txt, rate, pitch)
        c = speak(txt, out, lang=lang, rate=rate, pitch=pitch)
        if not c.get("ok"):
            return (i, "", 0.0, c.get("error") or "")
        return (i, c["path"], audio_seconds(c["path"]), "")

    for bump in (0, 3, 6):
        jobs = []
        for i, sl in enumerate(slides):
            txt = _tts_text(sl)
            pc = pace_of(i, txt) if txt else {"rate": "-6%", "pitch": TTS_PITCH, "gap": 0.24}
            jobs.append((i, txt, _rate_bump(pc["rate"], bump), pc["pitch"]))
        with ThreadPoolExecutor(max_workers=6) as pool:
            rows = list(pool.map(_one, jobs))
        rows.sort(key=lambda r: r[0])
        # 2026-12-21 — 병렬 6개 호출에서 레이트리밋·타임아웃으로 0바이트가 나오면 한 줄씩 다시 시도한다
        #   (영문 elysian 내레이션처럼 장면 7개를 짧게 부를 때 한 장면이 비지 않게).
        for k, row in enumerate(rows):
            if row[1] or not row[3]:
                continue
            i, txt, rate, pitch = jobs[row[0]]
            if not txt:
                continue
            for _try in range(2):
                c = speak(txt, _out(txt, rate, pitch), lang=lang, rate=rate, pitch=pitch)
                if c.get("ok"):
                    rows[k] = (i, c["path"], audio_seconds(c["path"]), "")
                    break
                last_err = c.get("error") or last_err
        clips, durs = [], []
        for i, sl in enumerate(slides):
            row = rows[i]
            gap = float(pace_of(i, jobs[i][1])["gap"]) if jobs[i][1] else 0.24
            if not row[1]:
                if row[3]:
                    last_err = row[3]
                clips.append("")
                durs.append(base_durs[i] if i < len(base_durs) else 4.0)
                continue
            clips.append(row[1])
            durs.append(round(max(1.6, float(row[2]) + gap), 2))
        total = sum(durs)
        if not any(clips):
            return {"ok": False, "error": "내레이션 음성 0건 — " + (last_err or "edge-tts 실패")}
        if total <= max_total:
            return {"ok": True, "clips": clips, "durs": durs, "seconds": round(total, 2),
                    "slides": slides, "lang": lang, "rate": f"{bump:+d}%p", "voice": voice,
                    "voice_source": hv.get("source"),
                    "paces": [{"i": j[0], "rate": j[2], "pitch": j[3]} for j in jobs]}

        # ── 너무 길면 속도를 더 올리는 대신 '장면을 줄인다'. 첫 장면(훅)과 마지막(여운)은 남기고
        #    가운데 팩트 장면부터 덜어낸다(17장짜리 책 문안이 60초를 넘지 않게).
        idx = list(range(len(slides)))
        while len(idx) > 4 and sum(durs[i] for i in idx) > max_total:
            mid = len(idx) // 2
            idx.pop(mid)
        if sum(durs[i] for i in idx) <= max_total:
            keep = idx
            return {"ok": True, "clips": [clips[i] for i in keep],
                    "durs": [durs[i] for i in keep], "slides": [slides[i] for i in keep],
                    "seconds": round(sum(durs[i] for i in keep), 2), "trimmed": len(slides) - len(keep),
                    "lang": lang, "rate": f"{bump:+d}%p", "voice": voice,
                    "voice_source": hv.get("source")}
    return {"ok": False, "error": f"내레이션이 {max_total}초를 넘습니다 — " + (last_err or "문장이 깁니다")}


def _trim_silence(pcm, sr: int, thr_db: float = -40.0, pad: float = 0.03):
    """클립 앞뒤의 무음을 걷어낸다 — TTS 가 남긴 0.2~0.5초 공백 위에 또 끼워 넣으면
    문장마다 숨이 끊긴 것처럼 들린다(2026-12-15). 쉼은 우리가 간격으로 정한다."""
    import numpy as np
    if not len(pcm):
        return pcm
    thr = max(float(np.max(np.abs(pcm))) * (10 ** (thr_db / 20.0)), 1e-5)
    idx = np.where(np.abs(pcm) > thr)[0]
    if not len(idx):
        return pcm
    a = max(0, int(idx[0]) - int(pad * sr))
    b = min(len(pcm), int(idx[-1]) + int(pad * sr))
    return pcm[a:b]


def build_narration_wav(clips: list[str], durs: list[float], out_wav: str, sr: int = 44100,
                        starts: list[float] | None = None) -> dict:
    """문장 음성을 장면 시작점에 놓고, 문장 사이에 사람 정도의 숨을 둔다.

    starts 를 주면 그 시각에 문장을 앉힌다(장면 전환 xfade 로 영상이 짧아진 만큼 보정).
    간격은 `durs - 클립길이` 로 이미 정해져 있다(plan_narration 이 장면마다 0.18~0.35초).
    """
    import numpy as np
    ff = ffmpeg()
    total = float(sum(durs))
    buf = np.zeros(int(round(total * sr)) + sr, dtype=np.float32)
    t = 0.0
    for k, (clip, d) in enumerate(zip(clips, durs)):
        if clip and os.path.exists(clip):
            r = subprocess.run([ff, "-v", "quiet", "-i", clip, "-f", "f32le", "-ac", "1",
                                "-ar", str(sr), "-"], capture_output=True, timeout=180)
            if r.returncode == 0 and r.stdout:
                pcm = np.frombuffer(r.stdout, dtype="<f4").copy()
                pcm = _trim_silence(pcm, sr)
                fade = int(0.015 * sr)
                if len(pcm) > fade * 2:
                    pcm[:fade] *= np.linspace(0, 1, fade)
                    pcm[-fade:] *= np.linspace(1, 0, fade)
                # 첫 머리를 0.06~0.13초로 흐들어 기계적으로 같은 박자에 앉는 느낌을 지운다.
                lead = 0.06 + ((abs(hash(str(k) + str(len(pcm)))) % 8) * 0.01)
                at = (starts[k] if starts and k < len(starts) else t) + lead
                i0 = int(round(at * sr))
                i1 = min(len(buf), i0 + len(pcm))
                buf[i0:i1] += pcm[:i1 - i0]
        t += d
    peak = float(np.max(np.abs(buf))) or 1.0
    buf = buf / peak * 0.80
    return write_wav(out_wav, np.stack([buf, buf], axis=1), sr)


def _loudnorm_measure(path: str, *, target_i=-14.0, tp=-1.2, lra=11.0) -> dict:
    ff = ffmpeg()
    r = run([ff, "-hide_banner", "-nostats", "-i", path, "-af",
             f"loudnorm=I={target_i}:TP={tp}:LRA={lra}:print_format=json", "-f", "null", "-"], timeout=600)
    txt = (r.stderr or "") + (r.stdout or "")
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", txt, flags=re.S)
    if not m:
        return {"ok": False}
    try:
        j = json.loads(m[-1])
        return {"ok": True, **{k: j.get(k) for k in
                               ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}}
    except Exception:                                     # noqa: BLE001
        return {"ok": False}


def master(path_in: str, path_out: str, *, target_i=-14.0, tp=-1.2) -> dict:
    """loudnorm 2패스 — 유튜브 기준(-14 LUFS)으로 음량을 고정한다(음반 마스터링)."""
    ff = ffmpeg()
    m = _loudnorm_measure(path_in, target_i=target_i, tp=tp)
    if m.get("ok"):
        af = (f"loudnorm=I={target_i}:TP={tp}:LRA=11:measured_I={m['input_i']}:"
              f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
              f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    else:
        af = f"loudnorm=I={target_i}:TP={tp}:LRA=11"
    r = run([ff, "-y", "-v", "error", "-i", path_in, "-af", af, "-ar", "44100", "-ac", "2",
             "-c:a", "pcm_s16le", path_out], timeout=600)
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "")[-300:]}
    return {"ok": True, "path": path_out, "measured": m if m.get("ok") else None}


def mix_audio(music_wav: str, narration_wav: str, out_wav: str, *, duck: bool = True) -> dict:
    """음악 위에 내레이션 — 말할 때 음악이 실제로 내려간다(sidechaincompress)."""
    ff = ffmpeg()
    if not os.path.exists(music_wav):
        return {"ok": False, "error": "음악 없음"}
    if not (narration_wav and os.path.exists(narration_wav)):
        r = run([ff, "-y", "-v", "error", "-i", music_wav, "-c:a", "pcm_s16le", out_wav], timeout=300)
        return {"ok": True, "path": out_wav} if r.returncode == 0 else {"ok": False, "error": r.stderr[-200:]}
    if duck:
        fc = ("[0:a]volume=0.85[m];[1:a]volume=1.0,asplit=2[n1][n2];"
              "[m][n2]sidechaincompress=threshold=0.045:ratio=9:attack=12:release=420:makeup=1[duck];"
              "[duck][n1]amix=inputs=2:duration=longest:normalize=0[aout]")
    else:
        fc = ("[0:a]volume=0.22[m];[1:a]volume=1.0[n];"
              "[m][n]amix=inputs=2:duration=longest:normalize=0[aout]")
    r = run([ff, "-y", "-v", "error", "-i", music_wav, "-i", narration_wav,
             "-filter_complex", fc, "-map", "[aout]", "-ar", "44100", "-ac", "2",
             "-c:a", "pcm_s16le", out_wav], timeout=600)
    if r.returncode != 0:
        return {"ok": False, "error": f"믹스 실패: {(r.stderr or '')[-300:]}"}
    return {"ok": True, "path": out_wav}


def mux(video_mp4: str, audio: str, out_mp4: str, *, bitrate: str = "192k") -> dict:
    ff = ffmpeg()
    r = run([ff, "-y", "-v", "error", "-i", video_mp4, "-i", audio,
             "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", bitrate,
             "-ar", "44100", "-ac", "2", "-shortest", "-movflags", "+faststart", out_mp4], timeout=600)
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "")[-300:]}
    return {"ok": True, "path": out_mp4}


# ─────────────────────────────────────────────────────────────────────────────
# 8. 검증 — '정지 화면이 아님'까지 수치로 확인한다
# ─────────────────────────────────────────────────────────────────────────────
def probe(path: str) -> dict:
    fp = ffprobe()
    r = run([fp, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", path], timeout=120)
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "")[-200:]}
    j = json.loads(r.stdout or "{}")
    st = j.get("streams") or []
    v = next((s for s in st if s.get("codec_type") == "video"), None)
    a = next((s for s in st if s.get("codec_type") == "audio"), None)
    fmt = j.get("format") or {}
    fps = 0.0
    if v and v.get("avg_frame_rate") and "/" in v["avg_frame_rate"]:
        num, den = v["avg_frame_rate"].split("/")
        fps = round(float(num) / max(1.0, float(den)), 2)
    return {"ok": True, "duration": round(float(fmt.get("duration") or 0), 2),
            "bitrate_kbps": round(float(fmt.get("bit_rate") or 0) / 1000.0, 1),
            "vcodec": (v or {}).get("codec_name", ""), "width": (v or {}).get("width", 0),
            "height": (v or {}).get("height", 0), "fps": fps,
            "acodec": (a or {}).get("codec_name", ""), "achannels": (a or {}).get("channels", 0),
            "asr": (a or {}).get("sample_rate", ""), "size": int(fmt.get("size") or 0)}


def loudness(path: str) -> dict:
    ff = ffmpeg()
    r = run([ff, "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0",
             "-af", "ebur128=peak=true", "-f", "null", "-"], timeout=600)
    txt = (r.stderr or "") + (r.stdout or "")
    i_m = re.findall(r"I:\s*(-?\d+\.\d+)\s*LUFS", txt)
    tp_m = re.findall(r"Peak:\s*(-?\d+\.\d+)\s*dBFS", txt)
    lra_m = re.findall(r"LRA:\s*(-?\d+\.\d+)\s*LU", txt)
    return {"ok": bool(i_m), "integrated_lufs": float(i_m[-1]) if i_m else None,
            "true_peak_dbfs": float(tp_m[-1]) if tp_m else None,
            "lra_lu": float(lra_m[-1]) if lra_m else None}


def frame_at(mp4: str, at: float, out_png: str) -> str:
    ff = ffmpeg()
    run([ff, "-y", "-v", "quiet", "-ss", f"{max(0.0, at):.3f}", "-i", mp4, "-frames:v", "1", out_png], timeout=120)
    return out_png if os.path.exists(out_png) else ""


def motion_score(mp4: str, workdir: str, *, at: float = 0.6) -> float:
    """0.5초 간격 두 프레임의 평균 차분 — 켄번즈 무빙이 실제로 있는지(정지 슬라이드 검출)."""
    import numpy as np
    from PIL import Image
    fa = frame_at(mp4, at, os.path.join(workdir, f"_m{at:.2f}a.png"))
    fb = frame_at(mp4, at + 0.5, os.path.join(workdir, f"_m{at:.2f}b.png"))
    if not (fa and fb):
        return 0.0
    ia = np.asarray(Image.open(fa).convert("L"), dtype=np.int16)
    ib = np.asarray(Image.open(fb).convert("L"), dtype=np.int16)
    return round(float(np.abs(ia - ib).mean()), 3)


def text_ink(mp4: str, at: float, bg_png: str, workdir: str) -> float:
    """배경(글자 없음)과 비교한 글자 픽셀 비율 — 자막이 실제로 화면에 있는지."""
    import numpy as np
    from PIL import Image
    fr = frame_at(mp4, at, os.path.join(workdir, f"_ink{at:.1f}.png"))
    if not fr or not os.path.exists(bg_png):
        return 0.0
    a = Image.open(fr).convert("RGB")
    b = Image.open(bg_png).convert("RGB").resize(a.size)
    d = np.abs(np.asarray(a, dtype=np.int16) - np.asarray(b, dtype=np.int16)).mean(axis=2)
    return round(float((d > 26).mean()), 4)


def verify(mp4: str, *, size=(1080, 1920), expect_seconds: float | None = None,
           bg_pngs: list[str] | None = None, workdir: str = ".") -> dict:
    problems: list[str] = []
    p = probe(mp4)
    if not p.get("ok"):
        return {"ok": False, "problems": [p.get("error") or "ffprobe 실패"]}
    if p["vcodec"] != "h264":
        problems.append(f"영상 코덱 {p['vcodec']}")
    if (p["width"], p["height"]) != tuple(size):
        problems.append(f"해상도 {p['width']}×{p['height']} (요구 {size[0]}×{size[1]})")
    if p["fps"] < 29.5:
        problems.append(f"fps {p['fps']}")
    if p["acodec"] != "aac":
        problems.append(f"오디오 코덱 {p['acodec']}")
    if p["achannels"] != 2:
        problems.append(f"오디오 채널 {p['achannels']}")
    if p["bitrate_kbps"] < 1200:
        problems.append(f"비트레이트 낮음 {p['bitrate_kbps']}kbps")
    if expect_seconds and abs(p["duration"] - expect_seconds) > 2.0:
        problems.append(f"길이 {p['duration']}초 (계획 {expect_seconds}초)")
    lv = loudness(mp4)
    if not lv.get("ok"):
        problems.append("라우드니스 측정 실패")
    else:
        if lv["integrated_lufs"] is None or lv["integrated_lufs"] <= -30:
            problems.append(f"거의 무음({lv['integrated_lufs']} LUFS)")
        elif abs(lv["integrated_lufs"] - (-14.0)) > 3.0:
            problems.append(f"음량 기준 밖({lv['integrated_lufs']} LUFS, 목표 -14)")
        if lv["true_peak_dbfs"] is not None and lv["true_peak_dbfs"] > -0.2:
            problems.append(f"트루피크 초과({lv['true_peak_dbfs']} dBFS)")
    ms = motion_score(mp4, workdir)
    if ms < 0.35:
        problems.append(f"정지 화면 의심(프레임 차분 {ms})")
    # 2026-12-16 — 무음 구간(silencedetect)·음량 게이트: 무음 영상은 발행 차단.
    audio_gate: dict = {}
    try:
        import bgm_library as BG
        audio_gate = BG.audio_gate(mp4, target=-14.0, tol=2.5, max_silence=1.5, max_silence_ratio=0.25)
        if not audio_gate.get("ok"):
            problems += [f"오디오 게이트: {x}" for x in (audio_gate.get("problems") or [])]
    except Exception:                                     # noqa: BLE001
        audio_gate = {}
    inks = []
    if bg_pngs:
        n = len(bg_pngs)
        span = max(1.0, p["duration"] - 0.6)
        for i, bg in enumerate(bg_pngs):
            at = span * (i + 0.5) / n
            inks.append(text_ink(mp4, at, bg, workdir))
        if inks and max(inks) < 0.004:
            problems.append(f"글자 픽셀 부족 {inks}")
    return {"ok": not problems, "problems": problems, "probe": p, "loudness": lv,
            "audio_gate": audio_gate, "motion": ms, "text_ink": inks}


# ─────────────────────────────────────────────────────────────────────────────
# 9. 전체 렌더
# ─────────────────────────────────────────────────────────────────────────────
def scene_durations(script: dict, *, narration: dict | None = None) -> list[float]:
    base = script.get("slide_sec")
    try:
        base = float(base) if base else (2.8 if script.get("format") == "book_fact_20s" else 4.6)
    except (TypeError, ValueError):
        base = 4.6
    durs = []
    for sl in script.get("slides") or []:
        try:
            durs.append(max(1.6, min(9.0, float(sl.get("sec") or base))))
        except (TypeError, ValueError):
            durs.append(base)
    if narration and narration.get("ok") and len(narration.get("durs") or []) == len(durs):
        durs = [max(1.6, float(x)) for x in narration["durs"]]
    return durs


def _speech_report(script: dict) -> dict:
    """말투 점검표(문어체 0건이어야 한다) — 결과 JSON 에 남겨 회귀를 잡는다."""
    try:
        import human_voice as HV
        return HV.report(script)
    except Exception:                                     # noqa: BLE001
        return {}


def render(ch: dict, script: dict, out_mp4: str, workdir: str, *,
           size=(1080, 1920), narration: dict | None = None, with_narration: bool = True,
           keep: bool = True, with_images: bool = True, max_images: int = 2,
           prompts: list[str] | None = None,
           ch_key: str = "", style: dict | None = None) -> dict:
    """채널·문안 → 시네마틱 mp4. 내레이션은 narration(dict)을 주거나 여기서 만든다.

    style(릴스 스타일 규칙, reel_style.py)이 있으면 컷 리듬·전환·무빙·색감·하단 자막 띠·
    효과음을 그 규칙대로 바꾼다. style=None 이면 기존 결과와 똑같다.
    """
    os.makedirs(workdir, exist_ok=True)
    if not ffmpeg():
        return {"ok": False, "stage": "환경", "error": "ffmpeg 없음"}
    # ── 스타일 규칙 해석(없으면 기본 상수 그대로) ──
    styled = style is not None
    try:
        import reel_style as RS
        st = RS.normalize_style(style)
    except Exception:                                     # noqa: BLE001
        RS = None
        st = {"name": "default", "rhythm": {"xfade_seconds": XFADE, "transitions": None,
                                           "fade_seconds": FADE, "sfx_on_phrase": False},
              "sound": {"sfx": False}}
    xfade = float(st["rhythm"].get("xfade_seconds") or XFADE)
    transitions = (st["rhythm"].get("transitions") or None) if styled else None
    slides = list(script.get("slides") or [])
    if not slides:
        return {"ok": False, "stage": "문안", "error": "장면 없음"}
    base_durs = scene_durations(script)
    if narration is None and with_narration and (ch.get("audio") or {}).get("narration"):
        narration = plan_narration(script, ch, workdir, base_durs=base_durs)
        if not narration.get("ok"):
            return {"ok": False, "stage": "내레이션", "error": narration.get("error")}
    # 내레이션이 길이 때문에 장면을 덜어냈으면 그 장면들로 렌더한다.
    if narration and narration.get("slides"):
        slides = list(narration["slides"])
        script = dict(script, slides=slides)
        if prompts:
            prompts = [prompts[i % len(prompts)] for i in range(len(slides))]
    durs = scene_durations(script, narration=narration)

    scenes = []
    # ── 배경 에셋 — 무료 이미지 생성(Cloudflare/HF/Pollinations) → 실패하면 프로시저럨 ──
    visuals = []
    visual_info: dict = {"provider": "paint", "prompts": 0, "errors": []}
    if with_images:
        try:
            import cinema_assets as CA
            plan = ({"prompts": list(prompts), "source": "given"} if prompts
                    else CA.plan_prompts(ch, script, slides, ch_key=ch_key, max_images=max_images))
            idsir = os.path.join(workdir, "img")
            os.makedirs(idsir, exist_ok=True)
            got = 0
            for i, pr in enumerate(plan["prompts"]):
                dst = os.path.join(idsir, f"i{i}.jpg")
                r = CA.text_to_image(pr, dst, size=(1080, 1920), seed=1000 + i)
                if r.get("ok"):
                    visuals.append(dst)
                    got += 1
                    if visual_info["provider"] in ("paint", "cache"):
                        visual_info["provider"] = r.get("provider")
                else:
                    visuals.append("")
                    visual_info["errors"].append(str(r.get("error"))[:160])
            visual_info["prompts"] = len(plan["prompts"])
            visual_info["source"] = plan.get("source")
            visual_info["ok_count"] = got
            log(f"배경 이미지 {got}/{len(plan['prompts'])}장 · {visual_info['provider']} · 프롬프트 {plan.get('source')}")
            if not got:
                visuals = []
        except Exception as exc:                                 # noqa: BLE001 - 에셋 없으면 그림 배경으로
            log(f"이미지 에셋 건너뜀: {type(exc).__name__}: {str(exc)[:120]}")
            visuals = []
    for i, sl in enumerate(slides):
        r = render_scene(ch, sl, workdir, index=i, total=len(slides), dur=durs[i], size=size,
                         bg_image=(visuals[i] if i < len(visuals) else ""),
                         style=(st if styled else None))
        if not r.get("ok"):
            return {"ok": False, "stage": f"장면 {i + 1}", "error": r.get("error")}
        scenes.append(r)
        log(f"장면 {i + 1}/{len(slides)} · {durs[i]:.1f}s · {r.get('motion')} · 구절 {len(r.get('phrases') or [])}"
            + (f" · 자막띠 {r.get('caption_layers')}" if r.get("caption_layers") else ""))

    silent = os.path.join(workdir, "silent.mp4")
    j = join_scenes([s["path"] for s in scenes], durs, silent, xfade=xfade, transitions=transitions)
    if not j.get("ok"):
        return {"ok": False, "stage": "전환", "error": j.get("error")}
    total = float(j.get("seconds") or sum(durs))

    # ── 소리 ── 2026-12-16: 주제/카테고리로 분위기 BGM 자동 선택(bgm_library) + 덕킹 + loudnorm 2패스
    style = str((ch.get("audio") or {}).get("style") or "ambient_night")
    music_wav = os.path.join(workdir, "music.wav")
    topic_text = " ".join([str(script.get("title") or ""), str(ch.get("category") or "")]
                         + [f"{s.get('head') or ''} {s.get('sub') or ''}" for s in slides])
    mood, music_src = style, "compose_music"
    try:
        import bgm_library as BG
        # 2026-12-21 — 채널 audio.mood 가 있으면 그 분위기로 고정한다(elysian=motivation_emotional 등).
        mood = str((ch.get("audio") or {}).get("mood") or "").strip() or \
            BG.pick_mood(topic_text, default=BG.mood_for_style(style))
        bt = BG.build_track(mood, total + 0.6, music_wav)
        if bt.get("ok"):
            music_src = str(bt.get("source") or "library")
        else:
            write_wav(music_wav, compose_music(style, total + 0.6))
    except Exception as exc:                                    # noqa: BLE001 - 라이브러리 없으면 기존 합성
        log(f"BGM 라이브러리 건너뜀({type(exc).__name__}) — 기존 compose_music 사용")
        write_wav(music_wav, compose_music(style, total + 0.6))
    narr_wav = ""
    if narration and narration.get("ok"):
        narr_wav = os.path.join(workdir, "narration.wav")
        starts, acc = [], 0.0
        for i, d in enumerate(durs):
            starts.append(max(0.0, acc - i * xfade))
            acc += d
        bn = build_narration_wav(narration["clips"], durs, narr_wav, starts=starts)
        if not bn.get("ok"):
            return {"ok": False, "stage": "내레이션 합성", "error": bn.get("error")}
    premix = os.path.join(workdir, "premix.wav")
    mx = mix_audio(music_wav, narr_wav, premix)
    if not mx.get("ok"):
        return {"ok": False, "stage": "오디오 믹스", "error": mx.get("error")}
    # ── 효과음 — 스타일 규칙이 켜져 있으면 장면 전환·구절 등장에 '팩'을 얹는다 ──
    sfx_info: dict = {}
    if styled and RS is not None and (st.get("sound") or {}).get("sfx"):
        events: list[float] = []
        acc_e = 0.0
        for i, d in enumerate(durs):
            at = max(0.0, acc_e - i * xfade)
            events.append(round(at, 3))
            if st["rhythm"].get("sfx_on_phrase"):
                nph = len(scenes[i].get("phrases") or [])
                for k in range(1, nph):
                    events.append(round(at + float(d) * k / nph, 3))
            acc_e += float(d)
        sfx_wav = os.path.join(workdir, "premix_sfx.wav")
        sf = RS.add_sfx(premix, events, sfx_wav,
                        kind=str(st["sound"].get("sfx_kind") or "pop"),
                        gain_db=float(st["sound"].get("sfx_gain_db") or -14.0))
        if sf.get("ok"):
            premix = sfx_wav
            sfx_info = {"events": sf.get("events"), "kind": sf.get("kind"), "gain_db": sf.get("gain_db")}
            log(f"효과음 {sf.get('events')}개 · {sf.get('kind')} {sf.get('gain_db')}dB")
    mastered = os.path.join(workdir, "mastered.wav")
    mt = master(premix, mastered)
    if not mt.get("ok"):
        return {"ok": False, "stage": "마스터링", "error": mt.get("error")}

    muxed = mux(silent, mastered, out_mp4)
    if not muxed.get("ok"):
        return {"ok": False, "stage": "합치기", "error": muxed.get("error")}

    ver = verify(out_mp4, size=size, expect_seconds=round(total, 2),
                 bg_pngs=[s["bg"] for s in scenes], workdir=workdir)
    result = {"ok": bool(ver["ok"]), "video": out_mp4, "seconds": round(total, 2),
              "bytes": os.path.getsize(out_mp4) if os.path.exists(out_mp4) else 0,
              "verify": ver, "scenes": [{"motion": s["motion"], "phrases": s["phrases"],
                                          "seconds": s["seconds"], "bg": s.get("bg_source"),
                                          "caption_layers": s.get("caption_layers", 0)} for s in scenes],
              "visuals": visual_info,
              "narration": ({"voice": narration.get("voice"), "rate": narration.get("rate"),
                             "lang": narration.get("lang"), "voice_source": narration.get("voice_source"),
                             "seconds": narration.get("seconds"), "trimmed": narration.get("trimmed")}
                            if narration and narration.get("ok") else None),
              "speech": _speech_report(script),
              "audio": {"style": style, "mood": mood, "track": music_src,
                        "mastered": mt.get("measured")},
              "size": list(size), "at": now().isoformat(timespec="seconds")}
    if styled:
        result["style"] = {"name": st.get("name"), "tempo": st["rhythm"].get("tempo"),
                           "xfade_seconds": xfade, "transitions": st["rhythm"].get("transitions"),
                           "motion_scale": st["motion"].get("scale"),
                           "caption_bar": bool(st["caption"].get("bar")),
                           "caption_pop": bool(st["caption"].get("pop")), "sfx": sfx_info}
    if not keep:
        for s in scenes:
            for f in [s["path"], s["bg"]] + [p for p in os.listdir(workdir) if p.startswith("_")]:
                try:
                    os.remove(os.path.join(workdir, f))
                except OSError:
                    pass
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 10. CLI
# ─────────────────────────────────────────────────────────────────────────────
def _selftest_script() -> tuple[dict, dict]:
    ch = {"name": "Cinema Lab", "handle": "@cinema.lab",
          "theme": {"bg_top": "#101a2b", "bg_bottom": "#04060c", "accent": "#ffd29a",
                    "accent_ink": "#241703", "ink": "#f7f5ef", "ink_sub": "#b9b2a6",
                    "font_head": "NanumGothic-Bold", "font_body": "IBMPlexSansKR-Regular",
                    "layout": "center"},
          "audio": {"style": "ambient_night"}, "global": {"primary": "ko"}}
    script = {"id": "cinema-selftest", "title": "시네마 엔진 자체 시험",
              "slides": [
                  {"kicker": "CINEMA", "head": "밤이 깊어질수록\n소리는 가까워진다", "sub": "켄번즈 무빙 · 키네틱 타이포", "en": "Cinematic test"},
                  {"kicker": "01", "head": "카메라가\n숨을 쉰다", "sub": "줌 · 팬 · 그레인", "en": "Camera breathes"},
                  {"kicker": "02", "head": "글자는 박자에\n맞춰 올라온다", "sub": "구절 단위 페이드", "en": "Kinetic type"},
                  {"kicker": "03", "head": "끝은 여운으로\n닫는다", "sub": "-14 LUFS 마스터", "en": "Loudness mastered"},
              ]}
    return ch, script


def main() -> int:
    ap = argparse.ArgumentParser(description="시네마틱 영상 엔진")
    ap.add_argument("--channel", default="", help="data/youtube-channels.json 채널 키")
    ap.add_argument("--script", default="", help="문안 id")
    ap.add_argument("--out", default="", help="출력 mp4 경로")
    ap.add_argument("--size", default="1080x1920", help="1080x1920(쇼츠) · 1920x1080(롱폼)")
    ap.add_argument("--no-narration", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", default="", help="결과 JSON 저장 경로")
    ap.add_argument("--workdir", default="", help="중간 산출물 경로(기본 /tmp)")
    ap.add_argument("--no-images", action="store_true", help="생성 이미지 배경 없이(그라데이션만)")
    ap.add_argument("--max-images", type=int, default=2, help="이미지 생성 최대 장수")
    ap.add_argument("--style", default="", help="릴스 스타일 규칙 — 프리셋 이름(punch_studio 등) 또는 style.json 경로")
    a = ap.parse_args()

    size = tuple(int(x) for x in a.size.lower().split("x"))  # type: ignore[assignment]
    if a.selftest:
        ch, script = _selftest_script()
        out = a.out or os.path.join("/tmp", "cinema_selftest.mp4")
        wd = os.path.join("/tmp", "cinema_selftest_work")
    else:
        cfg = load(CONFIG, {})
        ch = (cfg.get("channels") or {}).get(a.channel)
        if not ch:
            print(f"채널 없음: {a.channel}")
            return 2
        script = next((s for s in (ch.get("scripts") or []) if s.get("id") == a.script), None)
        if not script:
            script = (ch.get("scripts") or [{}])[0]
        out = a.out or os.path.join("/tmp", f"{a.channel}-{script.get('id')}.mp4")
        wd = a.workdir or os.path.join("/tmp", f"cinema_{a.channel}_{script.get('id')}_work")
    if a.workdir:
        wd = a.workdir

    style = None
    if a.style:
        try:
            import reel_style as RS
            style = RS.get_style(a.style)
        except Exception:                                     # noqa: BLE001
            style = None
        if style is None:
            print(f"스타일 없음: {a.style} — python3 scripts/reel_style.py presets 로 목록 확인")
            return 2
    res = render(ch, script, out, wd, size=size, with_narration=(not a.no_narration),
                 with_images=(not a.no_images), max_images=a.max_images, ch_key=a.channel, style=style)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:4000])
    if a.json:
        save(a.json, res)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
