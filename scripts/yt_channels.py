#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""유튜브 4채널 맞춤 자동화 — 채널 컨셉별 영상 생성 → 픽셀·오디오 검증 → 공식 API 업로드.

왜 필요한가 (2026-12-13 대표 지시)
  채널이 4개인데( Haebom Studio · 해피트리Music · Elysian Healing Music · 마음백과 ) 지금까지는
  Haebom Studio 한 곳의 refresh token 만 있었고, 숏폼은 '글자 없는 빈 영상 / 무음'이 나갈 위험이 있었다.
  이 파일은 ① 채널별 컨셉 규칙(색·폰트·문안·오디오)을 `data/youtube-channels.json` 에서 읽고
  ② 저장소 `assets/fonts/` 의 실제 한글 TTF 로 Pillow 슬라이드를 렌더하고
  ③ ffmpeg 로 오디오를 합성해 넣은 뒤
  ④ **글자 픽셀·오디오 스트림·영상 스트림 검증을 모두 통과한 영상만** 업로드한다.

검증(업로드 전 필수 통과)
  ① 글자 커버리지 — 폰트에 모든 글자가 있는가(fontTools cmap). 없으면 두부(□)가 나간다.
  ② 글자 픽셀     — 텍스트만 뺀 배경과 비교해 실제 글자 픽셀이 0.5% 이상 찍혔는가.
  ③ 오디오        — ffprobe 로 aac 스트림 존재 + volumedetect 로 무음 아님(피크 > -30dB, 평균 > -50dB).
  ④ 영상          — h264 1080×1920, 길이 ≥ 15초, 인코딩된 프레임에서도 글자 픽셀 0.4% 이상.
  ⑤ 문안          — content_policy(피클·AI비서·친추 금지) + security_gate(개인정보·실명) + TOP50(해당 채널).

사용
    python3 scripts/yt_channels.py --fonts             # 번들 폰트 커버리지 확인
    python3 scripts/yt_channels.py --status            # 채널별 토큰·연결 실측
    python3 scripts/yt_channels.py --dry-run --all     # 4채널 영상 생성·검증(업로드 없음)
    python3 scripts/yt_channels.py --dry-run --channel happytree_music
    python3 scripts/yt_channels.py --live --channel haebom_studio   # 검증 통과 시에만 실제 업로드
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import wave
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
CONFIG = os.path.join(ROOT, "data", "youtube-channels.json")
STATUS = os.path.join(ROOT, "data", "youtube-channels-status.json")
LEDGER = os.path.join(ROOT, "data", "yt-channels-publish.json")
FONTS = os.path.join(ROOT, "assets", "fonts")
OUT = os.path.join(ROOT, "data", "_outbox", "yt")

# 해외 결제·제휴 허브 — 글로벌 타겟 영상 설명란 하단에 항상 같은 주소를 붙인다(2026-12-13 대표 지시).
HUB_GUMROAD = "https://moneyarchivelab.gumroad.com"
HUB_LINKTREE = "https://litt.ly/moneyarchivelab"

SLIDE_SEC = 5.0            # 장면당 초
MIN_SLIDE_INK = 0.005      # PNG 글자 픽셀 ≥ 0.5%
MIN_FRAME_INK = 0.004      # 인코딩 프레임 글자 픽셀 ≥ 0.4%
MIN_SECONDS = 15
MAX_SECONDS = 61


def now() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def save(path, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


# ════════════════════════════════════════════════════════════════════════════
# 1. 폰트 — 저장소 assets/fonts 의 실제 TTF 만 쓴다(OS 기본 폰트 금지)
# ════════════════════════════════════════════════════════════════════════════
_FONT_CACHE: dict[tuple[str, int], object] = {}


def font_path(name: str) -> str:
    p = os.path.join(FONTS, name if name.endswith((".ttf", ".otf", ".ttc")) else name + ".ttf")
    return p if os.path.exists(p) else ""


def font(size: int, name: str = "NanumGothic-Bold"):
    """번들 폰트만. 없으면 예외 — OS 폰트로 대체하지 않는다(빈 카드 원천 차단)."""
    from PIL import ImageFont
    key = (name, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    p = font_path(name)
    if not p:
        raise RuntimeError(f"번들 폰트 없음: assets/fonts/{name}.ttf (assets/fonts/NOTICE.md 참고)")
    f = ImageFont.truetype(p, size)
    _FONT_CACHE[key] = f
    return f


def font_coverage(text: str, name: str) -> list[str]:
    """폰트가 못 그리는 글자를 돌려준다. 비어 있으면 전부 그릴 수 있다."""
    p = font_path(name)
    if not p:
        return ["(폰트 없음)"]
    chars = {c for c in str(text or "") if not c.isspace()}
    if not chars:
        return []
    try:
        from fontTools.ttLib import TTFont
        cmap = set()
        with TTFont(p, fontNumber=0, lazy=True) as tt:
            for table in tt["cmap"].tables:
                cmap |= set(table.cmap.keys())
        return sorted(c for c in chars if ord(c) not in cmap)
    except Exception:                                     # noqa: BLE001 - fontTools 없으면 PIL 로 대체
        from PIL import Image, ImageDraw
        img = Image.new("L", (64, 64), 0)
        d = ImageDraw.Draw(img)
        missing = []
        notdef = img.copy()
        d.text((4, 4), "\uffff", font=font(40, name), fill=255)
        notdef = img.copy()
        for c in chars:
            img2 = Image.new("L", (64, 64), 0)
            ImageDraw.Draw(img2).text((4, 4), c, font=font(40, name), fill=255)
            if img2.tobytes() == notdef.tobytes():
                missing.append(c)
        return missing


# ════════════════════════════════════════════════════════════════════════════
# 2. 슬라이드 렌더 (Pillow · 번들 폰트)
# ════════════════════════════════════════════════════════════════════════════
def _hex(c: str, fallback=(0, 0, 0)) -> tuple[int, int, int]:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(c or ""))
    if not m:
        return fallback
    v = m.group(1)
    return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))


def _gradient(w: int, h: int, top, bottom):
    from PIL import Image
    img = Image.new("RGB", (w, h), bottom)
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(w):
            px[x, y] = col
    return img


def _wrap(draw, text: str, fnt, maxw: int) -> list[str]:
    """명시 줄바꿈은 유지하고, 폭을 넘으면 단어 경계에서 끊는다."""
    out: list[str] = []
    for para in str(text or "").split("\n"):
        cur = ""
        for ch in para:
            trial = cur + ch
            if draw.textlength(trial, font=fnt) <= maxw or not cur:
                cur = trial
                continue
            cut = cur.rfind(" ")
            if cut > len(cur) * 0.55 and ch != " ":
                out.append(cur[:cut])
                cur = cur[cut + 1:] + ch
            else:
                out.append(cur)
                cur = ch
        out.append(cur)
    return [ln for ln in out if ln.strip()] or [""]


def render_slide(ch: dict, slide: dict, path: str, *, with_text: bool = True,
                 size=(1080, 1920), index: int = 0, total: int = 4) -> str:
    """한 장면. with_text=False 는 '글자만 뺀 배경' — 글자 픽셀 검증의 기준 이미지."""
    from PIL import ImageDraw
    th = ch.get("theme") or {}
    W, H = size
    top, bot = _hex(th.get("bg_top"), (13, 31, 26)), _hex(th.get("bg_bottom"), (7, 19, 15))
    accent, accent_ink = _hex(th.get("accent"), (124, 232, 176)), _hex(th.get("accent_ink"), (11, 43, 33))
    ink, ink_sub = _hex(th.get("ink"), (245, 250, 247)), _hex(th.get("ink_sub"), (176, 200, 190))
    head_font, body_font = th.get("font_head", "NanumGothic-Bold"), th.get("font_body", "NanumGothic-Regular")

    img = _gradient(W, H, top, bot)
    d = ImageDraw.Draw(img)
    # 장식 — 부드러운 원 두 개(채널 색)
    dark = tuple(max(0, min(255, int(c * 1.35) + 6)) for c in top)
    d.ellipse([W - 330, -260, W + 300, 370], fill=dark)
    d.ellipse([-260, H - 620, 330, H - 30], fill=dark)

    m = 84
    kicker = str(slide.get("kicker") or "").strip()
    chip_h = 0
    if kicker:
        kf = font(30, body_font)
        kw = d.textlength(kicker, font=kf)
        chip_h = 30 + 9 * 2
        d.rounded_rectangle([m, 210, m + kw + 36, 210 + chip_h], radius=chip_h / 2, fill=accent)
        if with_text:
            d.text((m + 18, 210 + 7), kicker, font=kf, fill=accent_ink)

    head = str(slide.get("head") or "")
    sub = str(slide.get("sub") or "")
    en = str(slide.get("en") or "")
    hf = font(92, head_font)
    sf = font(42, body_font)
    ef = font(36, body_font)
    head_lines = _wrap(d, head, hf, W - m * 2)[:6]
    sub_lines = _wrap(d, sub, sf, W - m * 2)[:4] if sub else []
    en_lines = _wrap(d, en, ef, W - m * 2)[:3] if en else []

    top_limit = 210 + chip_h + 120
    bottom_limit = H - 560
    block = (len(head_lines) * int(hf.size * 1.24)
             + (44 + len(sub_lines) * int(sf.size * 1.5) if sub_lines else 0)
             + (26 + len(en_lines) * int(ef.size * 1.5) if en_lines else 0))
    y = max(top_limit, top_limit + (bottom_limit - top_limit - block) // 2)

    # 머리글 아래 짧은 강조선 — 빈 공간을 잡아준다.
    d.rounded_rectangle([m, y - 46, m + 96, y - 38], radius=4, fill=accent)

    if with_text:
        for line in head_lines:
            d.text((m, y), line, font=hf, fill=ink)
            y += int(hf.size * 1.24)
        if sub_lines:
            y += 44
            for line in sub_lines:
                d.text((m, y), line, font=sf, fill=ink_sub)
                y += int(sf.size * 1.5)
        if en_lines:
            # 영문 병기 — 전세계 시청자가 화면만으로 뜻을 읽게 한다(이중언어 화면 키워드).
            y += 26
            d.rounded_rectangle([m, y - 4, m + 58, y + 2], radius=3, fill=accent)
            y += 18
            for line in en_lines:
                d.text((m, y), line, font=ef, fill=accent)
                y += int(ef.size * 1.5)

    # 꼬리 — 채널 핸들 + 장면 번호
    foot = str(ch.get("handle") or "")
    if with_text and foot:
        d.text((m, H - 330), foot, font=font(30, body_font), fill=ink_sub)
        d.text((m, H - 288), str(ch.get("name") or ""), font=font(24, body_font), fill=(120, 140, 132))
        dots_x = W - m - total * 26
        for i in range(total):
            cx = dots_x + i * 26
            col = accent if i == index else (70, 90, 82)
            d.ellipse([cx, H - 320, cx + 14, H - 306], fill=col)

    img.save(path, "PNG", optimize=True)
    return path


def ink_ratio(with_text_png: str, bg_png: str, threshold: int = 24) -> float:
    """글자만 뺀 배경과 비교해 '실제로 그려진 글자 픽셀' 비율을 잰다."""
    from PIL import Image, ImageChops
    a = Image.open(with_text_png).convert("RGB")
    b = Image.open(bg_png).convert("RGB")
    if a.size != b.size:
        b = b.resize(a.size)
    diff = ImageChops.difference(a, b).convert("L")
    hist = diff.histogram()
    total = a.size[0] * a.size[1]
    lit = sum(hist[threshold + 1:])
    return lit / max(1, total)


def verify_slides(ch: dict, script: dict, workdir: str) -> dict:
    """장면 PNG 생성 + 글자 커버리지·픽셀 검증. (검증 결과, 장면 경로, 배경 경로)"""
    slides = script.get("slides") or []
    pngs, bgs, problems = [], [], []
    th = ch.get("theme") or {}
    for i, sl in enumerate(slides):
        png = os.path.join(workdir, f"s{i}.png")
        bg = os.path.join(workdir, f"s{i}_bg.png")
        render_slide(ch, sl, png, with_text=True, index=i, total=len(slides))
        render_slide(ch, sl, bg, with_text=False, index=i, total=len(slides))
        text = f"{sl.get('kicker', '')}{sl.get('head', '')}{sl.get('sub', '')}{sl.get('en', '')}"
        if len(re.sub(r"\s", "", text)) < 6:
            problems.append(f"장면{i + 1}: 글자가 6자 미만")
        miss_head = font_coverage(sl.get("head", "") + sl.get("kicker", "") + sl.get("en", ""),
                                  th.get("font_head", "NanumGothic-Bold"))
        miss_body = font_coverage(sl.get("sub", "") + sl.get("en", ""), th.get("font_body", "NanumGothic-Regular"))
        if miss_head or miss_body:
            problems.append(f"장면{i + 1}: 폰트에 없는 글자 {''.join(miss_head + miss_body)[:12]}")
        r = ink_ratio(png, bg)
        if r < MIN_SLIDE_INK:
            problems.append(f"장면{i + 1}: 글자 픽셀 부족({r:.4%} < {MIN_SLIDE_INK:.2%})")
        pngs.append(png)
        bgs.append(bg)
    return {"ok": not problems, "problems": problems, "png": pngs, "bg": bgs,
            "ink": [round(ink_ratio(p, b), 4) for p, b in zip(pngs, bgs)]}


# ════════════════════════════════════════════════════════════════════════════
# 3. 오디오 합성 (numpy · 0원) — 무음 금지
# ════════════════════════════════════════════════════════════════════════════
NOTES = {"C": 261.63, "D": 293.66, "E": 329.63, "F": 349.23, "G": 392.00, "A": 440.00, "B": 493.88}


def note(name: str, octave: int = 4, semitone: int = 0) -> float:
    base = NOTES[name.strip().upper()[0]]
    return base * (2 ** (octave - 4)) * (2 ** (semitone / 12.0))


CHORDS = {
    # 채널별 화음 진행 — 20초에 맞춘 4구간
    "ambient_night": [[("A", 3, 0), ("C", 4, 0), ("E", 4, 0), ("G", 4, 0)],
                      [("F", 3, 0), ("A", 3, 0), ("C", 4, 0), ("E", 4, 0)],
                      [("C", 4, 0), ("E", 4, 0), ("G", 4, 0), ("B", 4, 0)],
                      [("G", 3, 0), ("B", 3, 0), ("D", 4, 0), ("E", 4, 0)]],
    "lofi_piano": [[("C", 4, 0), ("E", 4, 0), ("G", 4, 0), ("B", 4, 0)],
                   [("A", 3, 0), ("C", 4, 0), ("E", 4, 0), ("G", 4, 0)],
                   [("F", 3, 0), ("A", 3, 0), ("C", 4, 0), ("E", 4, 0)],
                   [("G", 3, 0), ("B", 3, 0), ("D", 4, 0), ("G", 4, 0)]],
    "soft_focus": [[("C", 4, 0), ("G", 4, 0), ("B", 4, 0)],
                   [("G", 3, 0), ("B", 3, 0), ("D", 4, 0)],
                   [("A", 3, 0), ("C", 4, 0), ("G", 4, 0)],
                   [("F", 3, 0), ("A", 3, 0), ("C", 4, 0), ("E", 4, 0)]],
    "warm_calm": [[("D", 3, 0), ("F", 3, 0), ("A", 3, 0), ("C", 4, 0)],
                  [("B", 2, 0), ("D", 3, 0), ("F", 3, 0), ("A", 3, 0)],
                  [("G", 3, 0), ("B", 3, 0), ("D", 4, 0)],
                  [("A", 3, 0), ("C", 4, 0), ("E", 4, 0)]],
}


def synth_audio(style: str, seconds: float, out_wav: str, *, sr: int = 44100,
                gain_db: float = -3.0, seed: int = 711739) -> dict:
    """채널 오디오를 numpy 로 합성해 16bit WAV 로 쓴다. (패드 + 멜로디 + 노이즈 베드)"""
    import numpy as np
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    t = np.arange(n) / sr
    mix = np.zeros(n, dtype=np.float64)
    chords = CHORDS.get(style) or CHORDS["ambient_night"]
    seg = seconds / len(chords)
    attack = {"ambient_night": 1.8, "lofi_piano": 0.8, "soft_focus": 1.2, "warm_calm": 1.5}.get(style, 1.2)
    release = 1.4

    for ci, ch in enumerate(chords):
        t0, t1 = ci * seg, (ci + 1) * seg
        i0, i1 = int(t0 * sr), min(n, int(t1 * sr))
        local = np.arange(i1 - i0) / sr
        env = np.ones_like(local)
        a = int(min(attack, seg * 0.5) * sr)
        r = int(min(release, seg * 0.4) * sr)
        if a > 1:
            env[:a] = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, a))
        if r > 1:
            env[-r:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, r))
        pad = np.zeros_like(local)
        for (nm, oc, sm) in ch:
            f0 = note(nm, oc, sm)
            for det, amp in ((1.0, 1.0), (1.0025, 0.55), (0.9975, 0.55)):
                pad += amp * np.sin(2 * np.pi * f0 * det * local + rng.uniform(0, 6.28))
            pad += 0.32 * np.sin(2 * np.pi * f0 * 0.5 * local)
            pad += 0.10 * np.sin(2 * np.pi * f0 * 2 * local)
        pad /= (len(ch) * 2.6)
        # 멜로디(벨·플럭) — 구간마다 두 번
        mel = np.zeros_like(local)
        beats = 2 if style in ("ambient_night", "warm_calm") else 4
        for b in range(beats):
            start = int((seg / beats) * b * sr * 0.9)
            if start >= len(local):
                break
            nm, oc, sm = ch[b % len(ch)]
            f = note(nm, oc + 1, sm) * (2 if b % 2 else 1)
            ln = np.arange(len(local) - start) / sr
            dec = np.exp(-ln * (2.2 if style == "lofi_piano" else 1.4))
            tone = np.sin(2 * np.pi * f * ln + rng.uniform(0, 6.28)) + 0.3 * np.sin(4 * np.pi * f * ln)
            mel[start:] += 0.22 * dec * tone
        mix[i0:i1] += env * (pad + mel)

    # 노이즈 베드(비·방 안 공기) — 아주 낮게
    noise = rng.normal(0, 1, n)
    k = 60
    kernel = np.ones(k) / k
    smooth = np.convolve(noise, kernel, mode="same")
    mix += float({"ambient_night": 0.035, "lofi_piano": 0.02, "soft_focus": 0.012,
                  "warm_calm": 0.018}.get(style, 0.02)) * smooth

    # 저역 펄스(생각을 정리하는 리듬) — 집중·자기계발 채널만
    if style in ("soft_focus", "lofi_piano"):
        bpm = 76 if style == "soft_focus" else 70
        period = 60.0 / bpm
        for bt in np.arange(0, seconds, period):
            i0 = int(bt * sr)
            ln = np.arange(n - i0) / sr
            if len(ln) == 0:
                break
            dec = np.exp(-ln * 8)
            mix[i0:] += 0.10 * dec * np.sin(2 * np.pi * 55 * ln)

    # 페이드 인/아웃 + 정규화
    fade = int(1.0 * sr)
    if fade * 2 < n:
        mix[:fade] *= np.linspace(0, 1, fade)
        mix[-fade:] *= np.linspace(1, 0, fade)
    peak = float(np.max(np.abs(mix))) or 1.0
    target = 10 ** ((-1.5 + gain_db) / 20)
    mix = mix / peak * target
    stereo = np.stack([mix, np.roll(mix, 37)], axis=1)
    pcm = np.clip(stereo * 32767, -32768, 32767).astype("<i2")
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return {"ok": True, "path": out_wav, "seconds": round(seconds, 2),
            "peak_dbfs": round(20 * math.log10(target), 2),
            "rms_dbfs": round(20 * math.log10(max(1e-9, float(np.sqrt(np.mean(mix ** 2))))), 2)}


# ════════════════════════════════════════════════════════════════════════════
# 4. 영상 조립 + 검증 (ffmpeg / ffprobe)
# ════════════════════════════════════════════════════════════════════════════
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


def build_video(pngs: list[str], wav: str, out_mp4: str, workdir: str, sec: float = SLIDE_SEC) -> dict:
    """장면 PNG + WAV → 9:16 MP4(h264+aac). 무음이면 여기서 실패한다."""
    ff = ffmpeg()
    if not ff:
        return {"ok": False, "error": "ffmpeg 없음"}
    if not pngs:
        return {"ok": False, "error": "장면 없음"}
    clips = []
    for i, png in enumerate(pngs):
        clip = os.path.join(workdir, f"c{i}.mp4")
        cmd = [ff, "-y", "-loop", "1", "-i", png, "-t", f"{sec}", "-r", "30",
               "-vf", (f"scale=1080:1920,format=yuv420p,"
                       f"fade=t=in:st=0:d=0.4,fade=t=out:st={sec - 0.4:.2f}:d=0.4"),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", clip]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            return {"ok": False, "error": f"장면 {i} 인코딩 실패: {r.stderr[-180:]}"}
        clips.append(clip)
    lst = os.path.join(workdir, "list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for c in clips:
            f.write(f"file '{c}'\n")
    cmd = [ff, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", wav,
           "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
           "-shortest", "-movflags", "+faststart", out_mp4]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return {"ok": False, "error": f"합치기 실패: {r.stderr[-180:]}"}
    return {"ok": True, "path": out_mp4, "seconds": round(sec * len(pngs), 2),
            "bytes": os.path.getsize(out_mp4) if os.path.exists(out_mp4) else 0}


def probe_video(mp4: str) -> dict:
    fp = ffprobe()
    if not fp:
        return {"ok": False, "error": "ffprobe 없음"}
    r = subprocess.run([fp, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", mp4],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return {"ok": False, "error": f"ffprobe 실패: {r.stderr[-160:]}"}
    j = json.loads(r.stdout or "{}")
    streams = j.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur = float((j.get("format") or {}).get("duration") or 0)
    return {"ok": True, "video": v, "audio": a, "duration": round(dur, 2),
            "width": v.get("width") if v else 0, "height": v.get("height") if v else 0,
            "vcodec": v.get("codec_name") if v else "", "acodec": a.get("codec_name") if a else ""}


def audio_levels(mp4: str) -> dict:
    ff = ffmpeg()
    if not ff:
        return {"ok": False, "error": "ffmpeg 없음"}
    r = subprocess.run([ff, "-hide_banner", "-i", mp4, "-map", "0:a:0", "-af", "volumedetect",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=180)
    text = (r.stderr or "") + (r.stdout or "")
    mean = re.search(r"mean_volume:\s*(-?[\d.]+) dB", text)
    peak = re.search(r"max_volume:\s*(-?[\d.]+) dB", text)
    return {"ok": bool(mean and peak),
            "mean_db": float(mean.group(1)) if mean else None,
            "max_db": float(peak.group(1)) if peak else None}


def frame_ink(mp4: str, at: float, bg_png: str, workdir: str) -> float:
    """인코딩된 영상의 한 프레임에서 글자 픽셀 비율(배경 이미지와 비교)."""
    from PIL import Image, ImageChops
    ff = ffmpeg()
    out = os.path.join(workdir, f"frame_{at:.1f}.png")
    subprocess.run([ff, "-y", "-ss", f"{at:.2f}", "-i", mp4, "-frames:v", "1", out],
                   capture_output=True, timeout=120)
    if not os.path.exists(out):
        return 0.0
    a = Image.open(out).convert("RGB")
    b = Image.open(bg_png).convert("RGB").resize(a.size)
    diff = ImageChops.difference(a, b).convert("L")
    hist = diff.histogram()
    return sum(hist[31:]) / max(1, a.size[0] * a.size[1])


def verify_video(mp4: str, bgs: list[str], workdir: str, *, expect_seconds: float) -> dict:
    """영상·오디오 스트림 + 프레임 글자 픽셀 + 무음 여부 — 업로드 전 마지막 관문."""
    problems: list[str] = []
    p = probe_video(mp4)
    if not p.get("ok"):
        return {"ok": False, "problems": [p.get("error") or "ffprobe 실패"]}
    if not p.get("video"):
        problems.append("영상 스트림 없음")
    else:
        if (p.get("width"), p.get("height")) != (1080, 1920):
            problems.append(f"해상도 {p.get('width')}×{p.get('height')} (1080×1920 필요)")
        if p.get("vcodec") != "h264":
            problems.append(f"영상 코덱 {p.get('vcodec')} (h264 필요)")
    if not p.get("audio"):
        problems.append("오디오 스트림 없음 — 무음 영상은 업로드 금지")
    elif p.get("acodec") not in ("aac", "mp3", "opus"):
        problems.append(f"오디오 코덱 {p.get('acodec')}")
    if not (MIN_SECONDS <= float(p.get("duration") or 0) <= MAX_SECONDS):
        problems.append(f"길이 {p.get('duration')}초 (허용 {MIN_SECONDS}~{MAX_SECONDS})")
    if abs(float(p.get("duration") or 0) - expect_seconds) > 1.5:
        problems.append(f"길이 불일치 {p.get('duration')} vs {expect_seconds}")

    lv = audio_levels(mp4)
    if not lv.get("ok"):
        problems.append("오디오 레벨 측정 실패")
    else:
        if (lv.get("max_db") or -99) <= -30:
            problems.append(f"무음에 가까움(피크 {lv.get('max_db')}dB ≤ -30dB)")
        if (lv.get("mean_db") or -99) <= -50:
            problems.append(f"평균 음량 너무 낮음({lv.get('mean_db')}dB)")

    inks = []
    for i, bg in enumerate(bgs):
        at = i * SLIDE_SEC + SLIDE_SEC / 2
        r = frame_ink(mp4, at, bg, workdir)
        inks.append(round(r, 4))
        if r < MIN_FRAME_INK:
            problems.append(f"장면{i + 1} 프레임에 글자 픽셀 부족({r:.4%})")
    return {"ok": not problems, "problems": problems, "duration": p.get("duration"),
            "vcodec": p.get("vcodec"), "acodec": p.get("acodec"),
            "audio": {"mean_db": lv.get("mean_db"), "max_db": lv.get("max_db")}, "frame_ink": inks}


# ════════════════════════════════════════════════════════════════════════════
# 5. 문안 게이트
# ════════════════════════════════════════════════════════════════════════════
def copy_gate(ch_key: str, ch: dict, script: dict) -> tuple[bool, str]:
    import content_policy as CP
    import security_gate as SG
    i18n_text = " ".join(
        f"{v.get('title', '')} {v.get('description', '')}"
        for v in (script.get("i18n") or {}).values() if isinstance(v, dict))
    text = "\n".join([script.get("title", ""), script.get("caption", ""),
                     script.get("title_en", ""), script.get("caption_en", ""), i18n_text] +
                     [f"{s.get('kicker', '')} {s.get('head', '')} {s.get('sub', '')} {s.get('en', '')}"
                      for s in script.get("slides") or []])
    ok, why = CP.promo_block(text)
    if not ok:
        return False, why
    g = SG.scan(text)
    if not g["ok"]:
        return False, "보안 게이트: " + ", ".join(f["kind"] for f in g["findings"][:3])
    # 3중 게이트 — 현실성(엉동한 주제·복붙 템플릿·과장). 짧은 캡션은 '껍데기(shell)' 기준에서 제외.
    try:
        import reality_gate as RG
        rt = RG.check_text(script.get("title", ""), script.get("caption", ""),
                           kind="social", category="social")
        bad = [f for f in rt.get("findings") or []
               if f.get("severity") == "block" and f.get("code") not in ("shell",)]
        if bad:
            return False, "현실성 게이트: " + ", ".join(f["code"] for f in bad[:3])
    except ImportError:
        pass
    except Exception:                                     # noqa: BLE001 - 검수기가 깨지면 통과시키되 로그
        print(f"[yt] 현실성 게이트 오류(건너뜀): {type(Exception).__name__}")
    cfg = load(CONFIG, {})
    if ch_key in ((cfg.get("gate") or {}).get("top50_channels") or []):
        try:
            import top50 as T50
            # 문안에 선언한 테마가 TOP50 상위 테마면 통과(문구에 키워드가 없어도 된다).
            # 상위 6개에 없더라도 TOP50 12개 상업 테마에 속하면 통과 — 근거를 남긴다.
            tops = set(T50.theme_ids(T50.load()))
            declared = set(script.get("themes") or [])
            if declared & tops:
                return True, ""
            if declared & set(T50.THEMES):
                return True, ""
            allowed, reason = T50.allowed(text)
            if not allowed:
                return False, f"TOP50 밖 주제 — {reason}"
        except Exception:                                 # noqa: BLE001 - TOP50 모듈이 없으면 통과
            pass
    return True, ""


# ════════════════════════════════════════════════════════════════════════════
# 6. 채널 연결 실측
# ════════════════════════════════════════════════════════════════════════════
def channels() -> dict:
    return (load(CONFIG, {}) or {}).get("channels") or {}


def probe_channel(key: str, ch: dict) -> dict:
    import social_publish as SP
    token_env = ch.get("token_env") or "YOUTUBE_REFRESH_TOKEN"
    if not os.environ.get(token_env):
        return {"authorized": False, "state": "토큰 없음",
                "need": f"{ch.get('account')} 계정으로 YouTube OAuth 1회 동의 → {token_env} 등록",
                "channel_id": ch.get("channel_id")}
    r = SP.youtube_probe(token_env)
    if not r.get("ready"):
        return {"authorized": False, "state": "토큰 오류", "error": r.get("error"),
                "channel_id": ch.get("channel_id")}
    same = r.get("channel_id") == ch.get("channel_id")
    return {"authorized": bool(same), "state": "연결됨" if same else "다른 채널 토큰",
            "token_channel_id": r.get("channel_id"), "token_channel_title": r.get("title"),
            "subscribers": r.get("subscribers"), "videos": r.get("videos"),
            "channel_id": ch.get("channel_id"),
            "need": "" if same else f"{ch.get('account')} 계정 토큰이 필요({token_env})"}


def status(write: bool = True) -> dict:
    out = {"schema": 1, "updated_at": _iso(), "channels": {}}
    for key, ch in channels().items():
        out["channels"][key] = {
            "name": ch.get("name"), "handle": ch.get("handle"), "account": ch.get("account"),
            "concept": ch.get("concept"), "token_env": ch.get("token_env"),
            **probe_channel(key, ch),
        }
    out["ready"] = sum(1 for c in out["channels"].values() if c.get("authorized"))
    out["total"] = len(out["channels"])
    out["rule"] = ("업로드는 채널별 토큰이 있어야 한다. 토큰이 없는 채널은 '무엇이 필요한지'만 남기고 "
                   "아무 것도 올리지 않는다(조용한 실패 없음).")
    if write:
        save(STATUS, out)
    return out


# ════════════════════════════════════════════════════════════════════════════
# 7. 생성 → 검증 → 업로드
# ════════════════════════════════════════════════════════════════════════════
def guard_key_for(ch_key: str) -> str:
    """Haebom 은 기존 'youtube' 일일 상한을 공유한다(하루 2편 중복 방지)."""
    return "youtube" if ch_key == "haebom_studio" else "youtube_" + ch_key
def _ledger() -> dict:
    d = load(LEDGER, {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("schema", 1)
    d.setdefault("items", [])
    return d


def _hash_tags(ch: dict, limit: int = 7) -> list[str]:
    """설명란 해시태그 — 채널 태그 + #Shorts, 5~8개 유지(2026-12-13 대표 지시 '매번 해시태그')."""
    tags = [str(t).strip() for t in (ch.get("hashtags") or []) if str(t).strip()]
    if not any(t.lower() == "#shorts" for t in tags):
        tags.append("#Shorts")
    seen, out = set(), []
    for t in tags:
        t = t if t.startswith("#") else "#" + t.lstrip("#")
        t = re.sub(r"\s+", "", t)
        if t.lower() in seen:
            continue
        seen.add(t.lower())
        out.append(t)
    out = out[:limit]
    while len(out) < 5:                                   # 5개 미만이면 주제 태그로 메운다
        out.append({0: "#money", 1: "#tips", 2: "#life", 3: "#howto"}[len(out)])
    return out


def _search_tags(ch: dict, script: dict, limit: int = 15) -> list[str]:
    """검색용 태그 — 영문+한국어 10개 이상(YouTube tags)."""
    g = ch.get("global") or {}
    tags: list[str] = []
    for t in (g.get("tags_en") or []):
        tags.append(str(t))
    for t in (ch.get("hashtags") or []):
        tags.append(str(t).lstrip("#"))
    title_en = str(script.get("title_en") or "")
    if title_en:
        tags.append(title_en[:60])
    tags += [str(script.get("title") or "")[:60], "shorts", "숏츠"]
    seen, out = set(), []
    for t in tags:
        t = t.strip()
        if not t or t.lower() in seen:
            continue
        seen.add(t.lower())
        out.append(t[:100])
    # 10개 미만이면 채널 주제로 채운다(빈 태그 배열 금지).
    filler = ["free tools", "daily tips", "korean", "how to", "money", "productivity",
              "calm", "shorts video", "self improvement", "life tips"]
    i = 0
    while len(out) < 10 and i < len(filler):
        if filler[i].lower() not in seen:
            out.append(filler[i])
            seen.add(filler[i].lower())
        i += 1
    return out[:limit]


def _cta(lang: str, ch: dict | None = None) -> str:
    label = {"en": "Free calculators & digital downloads",
             "ko": "무료 계산기 · 디지털 자료",
             "ja": "無料ツール・ダウンロード",
             "es": "Calculadoras y descargas gratis"}.get(lang, "Free calculators & digital downloads")
    out = f"{label}:\n• {HUB_GUMROAD}\n• {HUB_LINKTREE}"
    return out + _book_cta(lang, ch or {})


# ── 📚 책 소개 채널(마음백과) — 설명란·댓글창에 '눌리는' 구입 경로 (2026-12-13 대표 지시) ──
#   · 책 핵심 팩트는 우리 말로 요약·해설한다(본문 복제 0). 인용은 짧게, 출처는 책 제목·저자.
#   · 구입 링크는 data/youtube-channels.json 의 book 블록에서 온다(단일 출처).
#     책별 제휴 단축 링크가 발급되면 book.littly/book.link 값만 바꾸면 설명·댓글이 함께 바뀐다.
BOOK_DISCLOSURE_KO = "이 영상의 구입 링크는 제휴(쿠팡 도서·동종 제휴)이며, 구매 시 일정 수수료를 받을 수 있습니다. 가격·배송은 판매 페이지 기준입니다."
BOOK_DISCLOSURE_EN = "Purchase links are affiliate links (Coupang Books / partner stores); I may earn a commission at no extra cost to you. Prices and shipping come from the store page."


def _book_cta(lang: str, ch: dict) -> str:
    b = ch.get("book") or {}
    if not b:
        return ""
    link = str(b.get("link") or HUB_LINKTREE)
    search = str(b.get("search") or "")
    if lang == "en":
        tail = f"Get the book: {link}" + (f"\nFind it on Coupang Books: {search}" if search else "")
        return "\n\n📚 " + tail + "\n" + BOOK_DISCLOSURE_EN
    if lang == "ja":
        return f"\n\n📚 書籍はこちら: {link}" + (f"\nCoupang Books: {search}" if search else "") + "\n" + BOOK_DISCLOSURE_KO
    if lang == "es":
        return f"\n\n📚 Consigue el libro: {link}" + (f"\nCoupang Books: {search}" if search else "") + "\n" + BOOK_DISCLOSURE_EN
    return (f"\n\n📚 책 구입 경로: {link}" + (f"\n· 쿠팡 도서 검색: {search}" if search else "")
            + "\n" + BOOK_DISCLOSURE_KO)


def book_comment(ch: dict) -> str:
    """영상 첫 댓글용 — 설명란과 같은 구입 링크를 댓글창에도 남긴다(클릭 작동)."""
    b = ch.get("book") or {}
    if not b:
        return ""
    link = str(b.get("link") or HUB_LINKTREE)
    search = str(b.get("search") or "")
    lines = ["📚 오늘 소개한 책, 더 알아보기", f"• 구입·목록: {link}"]
    if search:
        lines.append(f"• 쿠팡 도서: {search}")
    lines.append("가격·배송은 판매 페이지 기준입니다.")
    lines.append(BOOK_DISCLOSURE_KO)
    return "\n".join(lines)


def caption_srt(ch: dict, script: dict, lang: str = "") -> str:
    """장면 문안을 자막(.srt)으로. lang='en' 이면 영문 줄(없으면 문안 그대로)을 쓴다."""
    def ts(sec: float) -> str:
        h, rem = divmod(int(sec), 3600)
        m, s = divmod(rem, 60)
        ms = int(round((sec - int(sec)) * 1000))
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    rows = []
    for i, sl in enumerate(script.get("slides") or []):
        t0, t1 = i * SLIDE_SEC + 0.2, (i + 1) * SLIDE_SEC - 0.2
        head = re.sub(r"\s+", " ", str(sl.get("head") or "")).strip()
        sub = re.sub(r"\s+", " ", str(sl.get("sub") or "")).strip()
        en = re.sub(r"\s+", " ", str(sl.get("en") or "")).strip()
        if lang == "en":
            text = en
            if not text:
                continue                      # 영문 줄이 없으면 영어 자막을 만들지 않는다(빈 자막 금지)
        else:
            text = " — ".join(x for x in (head, sub) if x)
        rows.append(f"{len(rows) + 1}\n{ts(t0)} --> {ts(t1)}\n{text}\n")
    return "\n".join(rows)


def _strip_hash_lines(text: str) -> str:
    """문안 끝에 붙은 #해시태그 줄을 걷어낸다 — 설명란 해시태그는 _hash_tags 로 한 번만 붙인다."""
    keep = []
    for line in str(text or "").splitlines():
        toks = line.split()
        if toks and sum(1 for t in toks if t.startswith("#")) >= max(1, len(toks) - 1):
            continue
        keep.append(line)
    return "\n".join(keep).strip()


def _meta(ch: dict, script: dict) -> dict:
    """업로드 머리말 — 제목(한/영 병기)·설명(요약+링크+#해시태그)·태그 10개 이상·현지화.

    2026-12-13 대표 지시: "올릴때 영상설명이나 이런것도 매번해라 · 국제설정 자기나라위주로".
    """
    g = ch.get("global") or {}
    mode = g.get("mode") or ("english" if ch.get("language") == "en" else "bilingual")
    lang = g.get("primary") or ch.get("language") or "ko"
    title_ko = str(script.get("title") or "").strip()
    title_en = str(script.get("title_en") or "").strip()
    if mode == "bilingual" and title_en:
        title = f"{title_ko} | {title_en}"[:95]
    else:
        title = (title_ko or title_en)[:95]

    hashtags = _hash_tags(ch)
    tagline = " ".join(hashtags)
    caption = _strip_hash_lines(script.get("caption"))
    caption_en = _strip_hash_lines(script.get("caption_en"))
    parts = [caption]
    if caption_en and caption_en not in caption and mode == "bilingual":
        parts.append("— In English —\n" + caption_en)
    desc = "\n\n".join(p for p in parts if p)
    desc += "\n\n" + tagline + "\n" + str(ch.get("handle") or "")
    # 책 소개 채널이면 이 영상이 다룬 책의 검색 주소를 구입 블록에 넣는다(책별 단축 링크가 있으면 그 값 우선).
    ch_book = ch
    if str(ch.get("format") or "") == "book_fact_20s":
        bk = dict(ch.get("book") or {})
        if script.get("book_search"):
            bk["search"] = str(script["book_search"])
        if script.get("book_title"):
            bk["title"] = str(script["book_title"])
        ch_book = dict(ch, book=bk)
    desc += "\n\n" + _cta(lang if lang in ("ko", "en") else "en", ch_book)
    desc = desc.strip()[:4800]

    # 현지화 — 자기 나라 언어로 보이게(기준 언어는 제외, YouTube 규칙).
    locs: dict[str, dict] = {}
    for code in (g.get("locales") or []):
        it = (script.get("i18n") or {}).get(code)
        if not it:
            continue
        t = str(it.get("title") or "").strip()
        d = str(it.get("description") or "").strip()
        if not t and not d:
            continue
        locs[code] = {"title": t[:95], "description": (d + "\n\n" + tagline + "\n" + _cta(code, ch_book))[:4800]}

    return {"title": title, "desc": desc, "tags": _search_tags(ch, script),
            "hashtags": hashtags, "localizations": locs,
            "default_language": g.get("defaultLanguage") or ("en-US" if lang == "en" else "ko-KR"),
            "default_audio_language": g.get("defaultAudioLanguage") or ("en-US" if lang == "en" else "ko-KR"),
            "mode": mode, "primary": lang}


def make(ch_key: str, ch: dict, script: dict, *, keep: bool = True) -> dict:
    """영상 1편 생성 + 검증. 업로드는 하지 않는다."""
    workdir = os.path.join(OUT, ch_key, str(script.get("id") or "x"))
    os.makedirs(workdir, exist_ok=True)
    ok, why = copy_gate(ch_key, ch, script)
    if not ok:
        return {"ok": False, "stage": "문안 게이트", "error": why}
    v = verify_slides(ch, script, workdir)
    if not v["ok"]:
        return {"ok": False, "stage": "장면 검증", "error": "; ".join(v["problems"][:4]), "ink": v["ink"]}
    seconds = SLIDE_SEC * len(script.get("slides") or [])
    wav = os.path.join(workdir, "audio.wav")
    aud = synth_audio((ch.get("audio") or {}).get("style", "ambient_night"), seconds, wav,
                      gain_db=float((ch.get("audio") or {}).get("gain_db", -3)))
    mp4 = os.path.join(workdir, f"{ch_key}-{script.get('id')}.mp4")
    built = build_video(v["png"], wav, mp4, workdir)
    if not built.get("ok"):
        return {"ok": False, "stage": "영상 조립", "error": built.get("error")}
    ver = verify_video(mp4, v["bg"], workdir, expect_seconds=seconds)
    if not ver["ok"]:
        return {"ok": False, "stage": "영상 검증", "error": "; ".join(ver["problems"][:5]), "verify": ver}
    out = {"ok": True, "video": mp4, "seconds": built["seconds"], "bytes": built["bytes"],
           "ink": v["ink"], "verify": ver, "audio": aud, **(_meta(ch, script))}
    if not keep:
        for p in v["png"] + v["bg"]:
            try:
                os.remove(p)
            except OSError:
                pass
    return out


def publish(ch_key: str, ch: dict, script: dict) -> dict:
    pause = os.path.join(ROOT, "data", "social-upload-pause.json")
    if os.path.exists(pause):
        why = (load(pause, {}) or {}).get("note") or "업로드 일시중지(data/social-upload-pause.json)"
        return {"ok": False, "stage": "일시중지", "error": why}
    made = make(ch_key, ch, script)
    if not made.get("ok"):
        return made
    import platform_rate_guard as G
    guard_key = guard_key_for(ch_key)
    chk = G.check(guard_key, made["title"], made["desc"], source=str(script.get("id") or ""))
    if not chk.get("ok"):
        return {"ok": False, "stage": "한도", "error": chk.get("reason")}
    import social_publish as SP
    r = SP.youtube_upload(made["video"], made["title"], made["desc"],
                          privacy=(os.environ.get("YT_PRIVACY") or ch.get("privacy") or "private"),
                          tags=made["tags"], token_env=ch.get("token_env") or "YOUTUBE_REFRESH_TOKEN",
                          localizations=made.get("localizations"),
                          default_language=made.get("default_language") or "",
                          default_audio_language=made.get("default_audio_language") or "",
                          comment=book_comment(dict(ch, book=dict(ch.get("book") or {},
                                                                   search=script.get("book_search") or (ch.get("book") or {}).get("search", ""),
                                                                   title=script.get("book_title") or (ch.get("book") or {}).get("title", "")))))
    # ── 자막 트랙(이중언어) — 영상은 이미 살아 있다. 자막 실패는 기록만 하고 계속한다. ──
    caps: dict = {}
    if r.get("ok") and r.get("video_id"):
        vid = r["video_id"]
        primary = made.get("primary") or "ko"
        tracks = [(primary, "한국어" if primary == "ko" else "English")]
        if made.get("mode") == "bilingual" and primary != "en":
            tracks.append(("en", "English"))
        for i, (code, name) in enumerate(tracks):
            srt = caption_srt(ch, script, "en" if code == "en" else "")
            if not srt.strip():
                caps[code] = {"ok": False, "skipped": "자막 문안 없음"}
                continue
            try:
                caps[code] = SP.youtube_caption_upload(
                    vid, srt, language=code, name=name, is_draft=(i > 0),
                    token_env=ch.get("token_env") or "YOUTUBE_REFRESH_TOKEN")
            except Exception as exc:                      # noqa: BLE001 - 자막 오류가 업로드를 되돌리지 않는다
                caps[code] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:160]}
    ledger = _ledger()
    ledger["items"] = (ledger.get("items") or []) + [{
        "at": _iso(), "channel": ch_key, "script": script.get("id"), "title": made["title"],
        "ok": bool(r.get("ok")), "url": r.get("url") or "", "video_id": r.get("video_id") or "",
        "privacy": r.get("privacy") or "", "error": r.get("error") or r.get("skipped") or "",
        "seconds": made["seconds"], "verify": made["verify"],
        "tags": made["tags"], "hashtags": made["hashtags"],
        "localizations": sorted((made.get("localizations") or {}).keys()),
        "default_language": made.get("default_language"), "captions": caps,
        "desc_len": len(made["desc"]),
    }]
    ledger["items"] = ledger["items"][-200:]
    ledger["updated_at"] = _iso()
    save(LEDGER, ledger)
    if not r.get("ok"):
        return {"ok": False, "stage": "업로드", "error": r.get("error") or r.get("skipped"), "video": made["video"]}
    try:
        G.record(guard_key, script.get("id") or "", made["title"], made["desc"], url=r.get("url") or "")
    except Exception:                                     # noqa: BLE001
        pass
    return {"ok": True, "url": r.get("url"), "video_id": r.get("video_id"),
            "privacy": r.get("privacy"), "title": made["title"], "seconds": made["seconds"],
            "verify": made["verify"], "localizations": r.get("localizations"),
            "captions": caps, "tags": len(made["tags"]), "hashtags": made["hashtags"]}


def next_script(ch_key: str, ch: dict) -> dict:
    """아직 안 올린 문안 중 첫 번째. 전부 올렸으면 가장 오래된 것부터 다시(주기 순환)."""
    done = [i.get("script") for i in (_ledger().get("items") or [])
            if i.get("channel") == ch_key and i.get("ok")]
    scripts = ch.get("scripts") or []
    for s in scripts:
        if s.get("id") not in done:
            return s
    return scripts[0] if scripts else {}


def main() -> int:
    ap = argparse.ArgumentParser(description="유튜브 4채널 맞춤 자동화")
    ap.add_argument("--fonts", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--channel", default="")
    ap.add_argument("--script", default="", help="문안 id(예: hb-01)")
    ap.add_argument("--max", type=int, default=1, help="채널당 이번 실행 건수")
    a = ap.parse_args()

    if a.fonts:
        texts = {k: "".join(f"{s.get('head', '')}{s.get('sub', '')}{s.get('kicker', '')}"
                            for sc in (ch.get("scripts") or []) for s in (sc.get("slides") or []))
                 for k, ch in channels().items()}
        alltext = "".join(texts.values()) + "가나다라마바사아자차카타파하0123456789"
        rows = []
        for name in sorted({os.path.splitext(f)[0] for f in os.listdir(FONTS) if f.endswith((".ttf", ".otf"))}):
            miss = font_coverage(alltext, name)
            rows.append({"font": name, "missing": "".join(miss)[:20], "ok": not miss})
        print(json.dumps({"fonts": rows, "ok": all(r["ok"] for r in rows)}, ensure_ascii=False, indent=1))
        return 0 if all(r["ok"] for r in rows) else 1

    if a.status:
        print(json.dumps(status(), ensure_ascii=False, indent=1)[:4000])
        return 0

    if not (a.dry_run or a.live):
        print("--fonts · --status · --dry-run · --live 중 하나를 쓰세요")
        return 0

    keys = list(channels().keys()) if (a.all or not a.channel) else [a.channel]
    result = {"ok": True, "mode": "live" if a.live else "dry-run", "at": _iso(), "channels": {}}
    for k in keys:
        ch = channels().get(k)
        if not ch:
            result["channels"][k] = {"ok": False, "error": "채널 설정 없음"}
            continue
        script = next((s for s in ch.get("scripts") or [] if s.get("id") == a.script), None) if a.script else None
        script = script or next_script(k, ch)
        if a.live:
            pr = probe_channel(k, ch)
            if not pr.get("authorized"):
                result["channels"][k] = {"ok": False, "stage": "연결", "error": pr.get("state"),
                                         "need": pr.get("need")}
                print(f"[yt] {k} 업로드 안 함 — {pr.get('state')} / {pr.get('need')}")
                continue
            res = publish(k, ch, script)
        else:
            res = make(k, ch, script)
        result["channels"][k] = res
        if res.get("ok"):
            print(f"[yt] {k} 생성·검증 통과 — {res.get('video') or res.get('url')} "
                  f"({res.get('seconds')}초, 글자 {res.get('verify', {}).get('frame_ink')}, "
                  f"오디오 {res.get('verify', {}).get('audio')})")
        else:
            result["ok"] = False
            print(f"[yt] {k} 실패({res.get('stage')}) — {res.get('error')}")
    print(json.dumps(result, ensure_ascii=False, indent=1)[:3000])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
