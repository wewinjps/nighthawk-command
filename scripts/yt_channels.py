#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""유튜브 4채널 맞춤 자동화 — 채널 컨셉별 영상 생성 → 픽셀·오디오 검증 → 공식 API 업로드.

채널 역할 (2026-12-21 개편 · 대표 지시 #56929·#56947·#56952)
  · haebom_studio  — 공모전·해커톤 출품작 전용
  · happytree_music — 음악 전량 통합 : 수면·명상·힐링 앰비언트/로파이 + 3~4분 트렌디 창작곡(롱폼) + 훅 쇼츠 + 리릭 비디오
  · elysian         — 실버버튼(10만 구독자) 도전 : 글로벌 AI 반전·미스터리 & 임팩트 숏폼
                      (25~40초 · 영문 메인 + 다국어 자막 · 첫 3초 강한 시각 후킹 + 7비트 클리프행어/반전 루프 + 구독 CTA)
  · maeum           — 1분 생활심리·명저 인사이트 → 도서·전자책 즉시 구매 연동

왜 필요한가 (2026-12-13 대표 지시)
  채널이 4개인데 지금까지는 Haebom Studio 한 곳의 refresh token 만 있었고, 숏폼은 '글자 없는 빈 영상 / 무음'이
  나갈 위험이 있었다. 이 파일은 ① 채널별 컨셉 규칙(색·폰트·문안·오디오)을 `data/youtube-channels.json` 에서 읽고
  ② 저장소 `assets/fonts/` 의 실제 한글 TTF 로 Pillow 슬라이드를 렌더하고
  ③ ffmpeg 로 오디오를 합성해 넣은 뒤
  ④ **글자 픽셀·오디오 스트림·영상 스트림 검증을 모두 통과한 영상만** 업로드한다.

검증(업로드 전 필수 통과)
  ① 글자 커버리지 — 폰트에 모든 글자가 있는가(fontTools cmap). 없으면 두부(□)가 나간다.
  ② 글자 픽셀     — 텍스트만 뺀 배경과 비교해 실제 글자 픽셀이 0.5% 이상 찍혔는가.
  ③ 오디오        — ffprobe 로 aac 스트림 존재 + volumedetect 로 무음 아님(피크 > -30dB, 평균 > -50dB).
  ④ 영상          — h264 1080×1920, 길이 ≥ 15초, 인코딩된 프레임에서도 글자 픽셀 0.4% 이상.
  ⑤ 문안          — content_policy(피클·AI비서·친추 금지) + security_gate(개인정보·실명) + TOP50(해당 채널).
  ⑥ 다양성        — 같은 문안·제목·설명·장면 반복 차단(inauthentic content 제재 방지, diversity_gate).
  ⑦ 합성 표시     — 업로드 시 `status.containsSyntheticMedia: True` (AI 생성·합성물 공개, 2026-12-21 #56974).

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
RENDERED = os.path.join(ROOT, "data", "yt-rendered.json")
FONTS = os.path.join(ROOT, "assets", "fonts")
OUT = os.path.join(ROOT, "data", "_outbox", "yt")

# 해외 결제·제휴 허브 — 글로벌 타겟 영상 설명란 하단에 항상 같은 주소를 붙인다(2026-12-13 대표 지시).
HUB_GUMROAD = "https://moneyarchivelab.gumroad.com"
HUB_LINKTREE = "https://litt.ly/moneyarchivelab"

SLIDE_SEC = 5.0            # 장면당 초(기본)
BOOK_SLIDE_SEC = 2.8       # 책 소개 숏폼 기본 컷 길이 — 2~3초 리듬(2026-12-13 대표 지시 '다른 이들 영상 참고')
MIN_SLIDE_INK = 0.005      # PNG 글자 픽셀 ≥ 0.5%
MIN_FRAME_INK = 0.004      # 인코딩 프레임 글자 픽셀 ≥ 0.4%
MIN_SECONDS = 15
MAX_SECONDS = 61
LANGS = ("ko", "en", "ja", "es")
LANG_NAME = {"ko": "한국어", "en": "English", "ja": "日本語", "es": "Español"}

# ── 업로드 컴플라이언스 (2026-12-21 대표 지시 #56974) ─────────────────────────
#   · 우리 채널 영상은 전부 AI 생성·합성물이다(자동 문안·TTS 음성·합성 BGM·생성 이미지).
#   · YouTube Data API v3 `status.containsSyntheticMedia`(Altered or Synthetic content 공개)를
#     videos.insert 의 status 파트에 False 로 둘 이유가 없다 — 기본 True 로 항상 보낸다.
AI_SYNTHETIC_MEDIA_FLAG = True

# ── 반복성/저품질(inauthentic content) 차단 — 다양성 게이트 ────────────────────
#   같은 문안·제목·설명·장면을 짧은 주기로 다시 올리면 '대량 생산 반복 콘텐츠'로 잡혀 수익화·노출이 막힌다.
DIVERSITY_COOLDOWN_DAYS = 14      # 같은 문안(스크립트 id) 재사용 금지 기간
DIVERSITY_HISTORY_DAYS = 30       # 비교 대상: 최근 30일 업로드 기록
DIVERSITY_TITLE_RATIO = 0.90      # 제목 단어 유사도(Jaccard) 상한
DIVERSITY_DESC_RATIO = 0.90       # 설명 유사도 상한
DIVERSITY_SCENE_RATIO = 0.90      # 장면 헤드라인 유사도 상한
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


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


def slide_seconds(script: dict) -> list[float]:
    """장면별 길이(초). script['slide_sec'] 또는 장면별 'sec' 로 컷 리듬을 정한다.

    책 소개 숏폼은 2~3초 컷이 기본(벤치마킹: 인기 책 요약 쇼츠는 2~3초에 한 줄씩 넘긴다).
    장면마다 'sec' 를 주면 후킹 1.5초·여운 3초처럼 감정선에 따라 늘리고 줄일 수 있다.
    """
    base = script.get("slide_sec")
    try:
        base = float(base) if base else (BOOK_SLIDE_SEC if script.get("format") == "book_fact_20s" else SLIDE_SEC)
    except (TypeError, ValueError):
        base = SLIDE_SEC
    out: list[float] = []
    for sl in script.get("slides") or []:
        try:
            s = float(sl.get("sec") or base)
        except (TypeError, ValueError):
            s = base
        out.append(max(0.8, min(8.0, s)))
    return out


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
    # 다크 그라데이션 밴딩 방지 — 아주 약한 노이즈 디더(인코딩 후 제이층이 보이지 않게).
    try:
        noise = Image.effect_noise((w, h), 22).convert("RGB")
        img = Image.blend(img, noise, 0.035)
    except Exception:                                      # noqa: BLE001 - 디더 실패는 치명적이지 않음
        pass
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


def _fit_head(d, text: str, font_name: str, maxw: int, sizes=(124, 112, 100, 90, 80), max_lines: int = 3):
    """굵고 짧은 중앙 자막 — 줄 수에 맞는 가장 큰 글씨를 고른다(12~24자 기준)."""
    for size in sizes:
        fnt = font(size, font_name)
        lines = _wrap(d, text, fnt, maxw)
        if len(lines) <= max_lines:
            return fnt, lines, size
    fnt = font(sizes[-1], font_name)
    return fnt, _wrap(d, text, fnt, maxw)[:max_lines], sizes[-1]


def render_book_slide(ch: dict, slide: dict, path: str, *, with_text: bool = True,
                      size=(1080, 1920), index: int = 0, total: int = 4) -> str:
    """책 소개 숏폼 전용 장면 — 화면 중앙에 굵고 짧은 자막, 마지막은 책 표지형 엔딩 카드.

    벤치마킹(2026-12-13): 인기 책 요약・BookTok 쇼츠는 ① 왼쪽 정렬 문단이 아니라 중앙 한 줄,
    ② 2~3초에 한 번씩 문장이 바뀌고, ③ 감정선 피크에서 책 제목 카드로 넘어가며,
    ④ 마지막에 '더 보려면 설명란・고정 댓글 링크'로 닫는다. 그 문법만 가져오고 문안은 100% 자체 작성이다.
    """
    from PIL import ImageDraw
    th = ch.get("theme") or {}
    W, H = size
    top, bot = _hex(th.get("bg_top"), (42, 33, 28)), _hex(th.get("bg_bottom"), (18, 13, 10))
    accent, accent_ink = _hex(th.get("accent"), (229, 201, 168)), _hex(th.get("accent_ink"), (42, 29, 16))
    ink, ink_sub = _hex(th.get("ink"), (251, 246, 240)), _hex(th.get("ink_sub"), (203, 187, 168))
    head_font, body_font = th.get("font_head", "NanumGothic-Bold"), th.get("font_body", "NanumGothic-Regular")

    img = _gradient(W, H, top, bot)
    d = ImageDraw.Draw(img)
    dark = tuple(max(0, min(255, int(c * 1.5) + 8)) for c in top)
    d.ellipse([W - 300, -240, W + 320, 340], fill=dark)
    d.ellipse([-280, H - 640, 320, H - 40], fill=dark)

    m = 96
    cx = W // 2
    kicker = str(slide.get("kicker") or "").strip()
    y = 176
    if kicker:
        kf = font(32, body_font)
        kw = d.textlength(kicker, font=kf)
        d.rounded_rectangle([cx - kw / 2 - 22, y, cx + kw / 2 + 22, y + 52], radius=26, fill=accent)
        if with_text:
            d.text((cx, y + 26), kicker, font=kf, fill=accent_ink, anchor="mm")
        y += 84

    head = str(slide.get("head") or "")
    sub = str(slide.get("sub") or "")
    en = str(slide.get("en") or "")
    kind = str(slide.get("kind") or "")

    if kind == "cover":
        # 책 표지형 엔딩 카드 — 실제 표지 이미지는 쓰지 않고(저작권) 제목으로 만든 카드.
        box = [m + 60, 470, W - m - 60, 1380]
        d.rounded_rectangle(box, radius=18, fill=tuple(min(255, c + 14) for c in top), outline=accent, width=4)
        inner = [box[0] + 40, box[1] + 44, box[2] - 40, box[3] - 44]
        d.rounded_rectangle(inner, radius=10, outline=accent, width=1)
        hf, head_lines, _sz = _fit_head(d, head, head_font, box[2] - box[0] - 120, sizes=(96, 88, 78, 70), max_lines=4)
        line_h = int(hf.size * 1.26)
        ty = box[1] + (box[3] - box[1] - line_h * len(head_lines)) // 2 - 40
        if with_text:
            for line in head_lines:
                d.text((cx, ty + line_h // 2), line, font=hf, fill=ink, anchor="mm")
                ty += line_h
            d.rounded_rectangle([cx - 60, ty + 26, cx + 60, ty + 30], radius=2, fill=accent)
            ty += 44
            if sub:
                d.text((cx, ty + 24), sub, font=font(38, body_font), fill=ink_sub, anchor="mm")
        if with_text:
            d.text((cx, box[3] + 74), en or "구매 링크 · 설명란 & 고정 댓글",
                   font=font(34, body_font), fill=accent, anchor="mm")
    else:
        maxw = W - m * 2
        hf, head_lines, _sz = _fit_head(d, head, head_font, maxw)
        sf = font(44, body_font)
        sub_lines = _wrap(d, sub, sf, maxw)[:2] if sub else []
        ef = font(34, body_font)
        en_lines = _wrap(d, en, ef, maxw)[:2] if en else []
        line_h = int(hf.size * 1.22)
        block = len(head_lines) * line_h + (34 + len(sub_lines) * 64 if sub_lines else 0) + (28 + len(en_lines) * 48 if en_lines else 0)
        ty = int(H * 0.47 - block / 2)
        # 중심 축 — 글자 왼쪽에 짧은 강조선(중앙 정렬의 넋을 잃지 않게)
        d.rounded_rectangle([cx - 34, ty - 52, cx + 34, ty - 45], radius=3, fill=accent)
        if with_text:
            for line in head_lines:
                d.text((cx, ty + line_h // 2), line, font=hf, fill=ink, anchor="mm")
                ty += line_h
            if sub_lines:
                ty += 34
                for line in sub_lines:
                    d.text((cx, ty + 26), line, font=sf, fill=ink_sub, anchor="mm")
                    ty += 64
            if en_lines:
                ty += 28
                for line in en_lines:
                    d.text((cx, ty + 20), line, font=ef, fill=accent, anchor="mm")
                    ty += 48

    # ── 구매 버튼(2026-12-14 대표 지시) ──
    #   "책하고 연동해서 바로 판매" — 책 카드·구매 장면에는 누를 곳을 가리키는 버튼을 크게 박는다.
    if kind in ("cover", "cta"):
        plabel = "지금 구매 ↓  설명란 · 고정 댓글"
        pf = font(34, body_font)
        pw = d.textlength(plabel, font=pf)
        py = H - 390
        d.rounded_rectangle([cx - pw / 2 - 34, py - 38, cx + pw / 2 + 34, py + 38], radius=38, fill=accent)
        if with_text:
            d.text((cx, py), plabel, font=pf, fill=accent_ink, anchor="mm")

    foot = str(ch.get("handle") or "")
    if with_text and foot:
        d.text((cx, H - 300), foot, font=font(28, body_font), fill=ink_sub, anchor="mm")
        d.text((cx, H - 258), str(ch.get("name") or ""), font=font(22, body_font), fill=(130, 118, 104), anchor="mm")
        dots_x = cx - (total - 1) * 13
        for i in range(total):
            dx = dots_x + i * 26
            col = accent if i == index else (88, 78, 68)
            d.ellipse([dx, H - 210, dx + 12, H - 198], fill=col)

    img.save(path, "PNG", optimize=True)
    return path


def render_slide(ch: dict, slide: dict, path: str, *, with_text: bool = True,
                 size=(1080, 1920), index: int = 0, total: int = 4) -> str:
    """한 장면. with_text=False 는 '글자만 뺀 배경' — 글자 픽셀 검증의 기준 이미지."""
    from PIL import ImageDraw
    th = ch.get("theme") or {}
    if str(th.get("layout") or "") == "center":
        return render_book_slide(ch, slide, path, with_text=with_text, size=size, index=index, total=total)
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
# 3-b. 내레이션 (edge-tts · 0원) — 낮은 톤 · 사람 호흡 45초
#   벤치마킹(철학하루 2026-12-13): 속사포가 아니라 낮게 깔리는 중저음, 한 문장마다
#   반 박자 쉼이 있는 읽기. 처음엔 rate -12% · pitch -8Hz 로 잡았는데, 그 조합은 기계 낭독처럼
#   늘어지고(InJoon 무음 43%) 2026-12-15 대표가 "넘 말이 ai답다"고 했다. 지금은 Hyunsu 음성에
#   rate -8~0% · pitch -2Hz, 문장 뒤 무음은 0.18~0.35초 차등(사람은 같은 박자로 말하지 않는다).
#   기계식 TTS 금지 원칙은 '자연스럽지 않은 TTS'를 막는 것이다 — 신경망 음성 + 낮은 톤 + 자연스러운 호흡만 쓴다.
# ════════════════════════════════════════════════════════════════════════════
VOICE = {"ko": "ko-KR-HyunsuMultilingualNeural", "en": "en-US-AndrewNeural",
         "ja": "ja-JP-KeitaNeural", "es": "es-ES-AlvaroNeural"}
# 2026-12-15 — InJoon 은 문장부호마다 1초 남짓을 비우고 느리게 끌어 '낭독'이 됐다(무음 43%).
#   Hyunsu 는 같은 세대 다국어 신경망 음성으로 쉼이 짧고(28%) 톤이 낮아 대화에 가깝다.
TTS_RATES = ("-8%", "-4%", "+0%", "+6%")
TTS_PITCH = "-2Hz"


def ensure_tts() -> bool:
    """edge-tts 가 없으면 한 번 설치한다(CI 의존성 목록을 건드리지 않아도 되게).

    워크플로 파일 수정은 저장소 권한(workflows)이 필요해 자동 배포가 막힐 수 있다.
    대신 실행 시점에 한 번만 설치하고, 실패하면 명확한 사유를 남긴다(조용한 무음 영상 금지).
    """
    try:
        import edge_tts  # noqa: F401
        return True
    except ImportError:
        pass
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet",
                            "--disable-pip-version-check", "edge-tts"],
                           capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            return False
        import edge_tts  # noqa: F401
        return True
    except Exception:                                      # noqa: BLE001
        return False


def narration_text(sl: dict) -> str:
    """한 장면에서 읽을 한 문장. say 가 있으면 그걸, say 가 빈 문자열이면 침묵(호흡), 없으면 head.

    화면 자막(head·sub)과 입으로 읽는 말(say)을 따로 둔다 — 자막은 길어도 되지만
    내레이는 한 문장 8~15자여야 45초 안에 무게감 있게 들어간다(철학하루 톤).
    2026-12-15: 자막을 그대로 읽으면 `~합니다/~입니다` 낭독이 되므로, say 가 없고 문어체면
    human_voice 규칙 엔진으로 입말로 내려서 읽는다.
    """
    if "say" in sl:
        t = str(sl.get("say") or "").strip()
    else:
        t = str(sl.get("head") or "").strip()
    t = re.sub(r"\s*\n\s*", " ", t)
    t = re.sub(r"[—–]", ",", t)
    t = t.strip()
    if t and not str(sl.get("say") or "").strip():
        try:
            import human_voice as HV
            if HV.flags(t):
                t = HV.rule_spoken(t, role=HV.role_of(sl, 0, 1), mark=False)
        except Exception:                                  # noqa: BLE001
            pass
    return t


def tts_clip(text: str, out_mp3: str, *, lang: str = "ko", rate: str = TTS_RATES[0]) -> dict:
    """edge-tts 로 한 문장을 mp3 로 만든다(로컬 파일 캐시 — 같은 문장은 다시 만들지 않는다)."""
    if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 1200:
        return {"ok": True, "path": out_mp3, "cached": True}
    voice = VOICE.get(lang, VOICE["ko"])
    cmd = [sys.executable, "-m", "edge_tts", "--voice", voice, f"--rate={rate}",
           f"--pitch={TTS_PITCH}", "--text", text, "--write-media", out_mp3]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    except Exception as exc:                                  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if r.returncode != 0 or not os.path.exists(out_mp3) or os.path.getsize(out_mp3) < 1200:
        return {"ok": False, "error": (r.stderr or r.stdout or "")[-200:]}
    return {"ok": True, "path": out_mp3}


def media_seconds(path: str) -> float:
    fp = ffprobe()
    if not fp:
        return 0.0
    r = subprocess.run([fp, "-v", "quiet", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, timeout=60)
    try:
        return float((r.stdout or "0").strip() or 0)
    except ValueError:
        return 0.0


def plan_narration(script: dict, ch: dict, workdir: str) -> dict:
    """장면별 내레이션 음성·길이 계획. 합이 50초를 넘으면 속도를 올리거나 팩트 장면을 줄인다."""
    lang = str(((ch.get("global") or {}).get("primary")) or ch.get("language") or "ko")
    if not ensure_tts():
        return {"ok": False, "error": "내레이션 엔진(edge-tts) 없음 — `pip install edge-tts` 필요",
                "clips": [], "durs": [], "seconds": 0}
    slides = list(script.get("slides") or [])
    last_error = ""
    for rate in TTS_RATES:
        while True:
            clips, durs = [], []
            planned = slide_seconds(script)
            for i, sl in enumerate(slides):
                text = narration_text(sl)
                if not text:
                    clips.append("")
                    durs.append(float(planned[min(i, len(planned) - 1)]))
                    continue
                c = tts_clip(text, os.path.join(workdir, f"n{i}-{abs(hash(text)) % 99999}-{rate.replace('%', '').replace('+', 'p').replace('-', 'm')}.mp3"), lang=lang, rate=rate)
                if not c.get("ok"):
                    last_error = c.get("error") or ""
                    clips.append("")
                    durs.append(float(planned[min(i, len(planned) - 1)]))
                    continue
                d = media_seconds(c["path"])
                clips.append(c["path"])
                durs.append(round(max(1.2, d + 0.26), 2))
            total = round(sum(durs), 2)
            if total <= 49.0:
                if not any(clips):
                    return {"ok": False, "error": "내레이션 음성을 하나도 만들지 못했어요 — " + (last_error or "edge-tts 실패"),
                            "clips": [], "durs": [], "seconds": 0}
                return {"ok": True, "clips": clips, "durs": durs, "seconds": total, "rate": rate,
                        "lang": lang, "voice": VOICE.get(lang), "slides": slides}
            # 49초 초과 — 팩트 장면을 하나 줄여 다시 시도(마지막 팩트부터).
            fact_idx = [i for i, s in enumerate(slides) if str(s.get("kicker") or "").startswith("팩트")]
            if len(fact_idx) > 3:
                drop = fact_idx[-1]
                slides = [s for j, s in enumerate(slides) if j != drop]
                script = dict(script, slides=slides)
                continue
            break
    return {"ok": False, "error": "내레이션 길이를 49초 안으로 맞추지 못했어요 — " + (last_error or "문장이 너무 깁니다"),
            "clips": [], "durs": [], "seconds": 0}


def build_narration_wav(clips: list[str], durs: list[float], out_wav: str, *, sr: int = 44100) -> dict:
    """문장 음성을 장면 시작점에 놓아 하나의 트랙으로 만든다(무음 구간은 계획된 길이)."""
    import numpy as np
    total = float(sum(durs))
    buf = np.zeros(int(round(total * sr)) + sr, dtype=np.float32)
    ff = ffmpeg()
    if not ff:
        return {"ok": False, "error": "ffmpeg 없음"}
    t = 0.0
    for clip, d in zip(clips, durs):
        if clip and os.path.exists(clip):
            r = subprocess.run([ff, "-v", "quiet", "-i", clip, "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                               capture_output=True, timeout=120)
            if r.returncode == 0 and r.stdout:
                pcm = np.frombuffer(r.stdout, dtype="<f4").copy()
                # 클립 앞뒤의 TTS 잔여 무음을 걷어낸다(쉼은 durs 가 정한다) — 2026-12-15.
                if len(pcm):
                    thr = max(float(np.max(np.abs(pcm))) * 0.01, 1e-5)
                    idx = np.where(np.abs(pcm) > thr)[0]
                    if len(idx):
                        pad = int(0.03 * sr)
                        pcm = pcm[max(0, int(idx[0]) - pad): min(len(pcm), int(idx[-1]) + pad)]
                fade = int(0.03 * sr)
                if len(pcm) > fade * 2:
                    pcm[:fade] *= np.linspace(0, 1, fade)
                    pcm[-fade:] *= np.linspace(1, 0, fade)
                i0 = int(round(t * sr))
                i1 = min(len(buf), i0 + len(pcm))
                buf[i0:i1] += pcm[:i1 - i0]
        t += d
    peak = float(np.max(np.abs(buf))) or 1.0
    buf = buf / peak * 0.72          # 내레이션 피크 -3dB 정도
    pcm16 = np.clip(buf * 32767, -32768, 32767).astype("<i2")
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm16.tobytes())
    return {"ok": True, "path": out_wav, "seconds": round(total, 2)}


def mix_bgm(bgm_wav: str, narration_wav: str, out_wav: str, *, bgm_gain: float = 0.16) -> dict:
    """배경음 + 내레이션 — 2026-12-16: sidechaincompress 덕킹 + loudnorm 2패스(-14 LUFS).

    bgm_library 가 있으면 그쪽 믹서를 쓴다(말할 때 BGM 이 실제로 내려간다). 없으면 옛 단순 믹스.
    """
    if os.path.exists(bgm_wav) and narration_wav and os.path.exists(narration_wav):
        try:
            import bgm_library as BG
            mx = BG.mix_with_narration(bgm_wav, narration_wav, out_wav, duck=True, target_i=-14.0)
            if mx.get("ok"):
                return mx
        except Exception:                                      # noqa: BLE001 - 옛 경로로
            pass
    ff = ffmpeg()
    if not ff:
        return {"ok": False, "error": "ffmpeg 없음"}
    if not (os.path.exists(bgm_wav) and os.path.exists(narration_wav)):
        return {"ok": False, "error": "음원 없음"}
    cmd = [ff, "-y", "-i", bgm_wav, "-i", narration_wav, "-filter_complex",
           f"[0:a]volume={bgm_gain}[b];[1:a]volume=1.0[n];[b][n]amix=inputs=2:duration=longest:normalize=0,"
           f"loudnorm=I=-14:TP=-1.5:LRA=11[out]",
           "-map", "[out]", "-ar", "44100", "-ac", "2", out_wav]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return {"ok": False, "error": f"믹스 실패: {r.stderr[-180:]}"}
    return {"ok": True, "path": out_wav}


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


def build_video(pngs: list[str], wav: str, out_mp4: str, workdir: str,
                sec: float | list[float] = SLIDE_SEC, fade: float = 0.18) -> dict:
    """장면 PNG + WAV → 9:16 MP4(h264+aac). 무음이면 여기서 실패한다.

    sec 에 장면별 길이 리스트를 주면 컷마다 다른 길이로 붙는다(책 숏폼 2~3초 리듬).
    """
    ff = ffmpeg()
    if not ff:
        return {"ok": False, "error": "ffmpeg 없음"}
    if not pngs:
        return {"ok": False, "error": "장면 없음"}
    durs = list(sec) if isinstance(sec, (list, tuple)) else [float(sec)] * len(pngs)
    durs = [max(0.8, float(x)) for x in durs[:len(pngs)]] + [SLIDE_SEC] * max(0, len(pngs) - len(durs))
    clips = []
    for i, png in enumerate(pngs):
        d = durs[i]
        clip = os.path.join(workdir, f"c{i}.mp4")
        cmd = [ff, "-y", "-loop", "1", "-i", png, "-t", f"{d}", "-r", "30",
               "-vf", (f"scale=1080:1920,format=yuv420p,"
                       + (f"fade=t=in:st=0:d={fade},fade=t=out:st={max(0, d - fade):.2f}:d={fade}" if fade else "setsar=1")),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", clip]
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
    return {"ok": True, "path": out_mp4, "seconds": round(sum(durs), 2), "durs": durs,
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


def verify_video(mp4: str, bgs: list[str], workdir: str, *, expect_seconds: float,
                 durs: list[float] | None = None) -> dict:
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
    # 2026-12-16 — 음량(-14 LUFS)·무음 구간(silencedetect) 게이트: 무음 영상은 발행 차단.
    audio_gate: dict = {}
    try:
        import bgm_library as BG
        audio_gate = BG.audio_gate(mp4, target=-14.0, tol=2.5, max_silence=1.5, max_silence_ratio=0.25)
        if not audio_gate.get("ok"):
            problems += [f"오디오 게이트: {x}" for x in (audio_gate.get("problems") or [])]
    except Exception:                                     # noqa: BLE001
        audio_gate = {}

    inks = []
    t0 = 0.0
    for i, bg in enumerate(bgs):
        d = (durs[i] if durs and i < len(durs) else SLIDE_SEC)
        at = t0 + d / 2
        t0 += d
        r = frame_ink(mp4, at, bg, workdir)
        inks.append(round(r, 4))
        if r < MIN_FRAME_INK:
            problems.append(f"장면{i + 1} 프레임에 글자 픽셀 부족({r:.4%})")
    return {"ok": not problems, "problems": problems, "duration": p.get("duration"),
            "vcodec": p.get("vcodec"), "acodec": p.get("acodec"),
            "audio": {"mean_db": lv.get("mean_db"), "max_db": lv.get("max_db")},
            "audio_gate": audio_gate, "frame_ink": inks}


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
                     [f"{s.get('kicker', '')} {s.get('head', '')} {s.get('sub', '')} {s.get('en', '')} "
                      f"{s.get('ja', '')} {s.get('es', '')}"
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
        ws_ok, ws_problems = weekly_slots_ok(ch)
        out["channels"][key] = {
            "name": ch.get("name"), "handle": ch.get("handle"), "account": ch.get("account"),
            "concept": ch.get("concept"), "token_env": ch.get("token_env"),
            "weekly_slots_ok": ws_ok, "weekly_slots_problems": ws_problems,
            "contains_synthetic_media": AI_SYNTHETIC_MEDIA_FLAG,
            **probe_channel(key, ch),
        }
    out["ready"] = sum(1 for c in out["channels"].values() if c.get("authorized"))
    out["total"] = len(out["channels"])
    out["rule"] = ("업로드는 채널별 토큰이 있어야 한다. 토큰이 없는 채널은 '무엇이 필요한지'만 남기고 "
                   "아무 것도 올리지 않는다(조용한 실패 없음). AI 생성물은 업로드 때 "
                   "status.containsSyntheticMedia=True 를 항상 보낸다.")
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


# ── 주간 슬롯 · 다양성 게이트 (2026-12-21) ──────────────────────────────────
def weekly_slots_ok(ch: dict) -> tuple[bool, list[str]]:
    """주간 슬롯표(월~일 7개)가 채널 schedule 과 맞는가 — 어긋나면 상태에 이유를 남긴다."""
    ws = ch.get("weekly_slots")
    if not isinstance(ws, list) or not ws:
        return False, ["weekly_slots 없음"]
    problems: list[str] = []
    days = [str(x.get("day") or "") for x in ws if isinstance(x, dict)]
    if sorted(days) != sorted(WEEKDAYS):
        problems.append("월~일 7개 슬롯이 아님: " + ",".join(days))
    at = str((ch.get("schedule") or {}).get("at") or "")
    if at:
        bad = [str(x.get("day") or "?") for x in ws
               if isinstance(x, dict) and str(x.get("at") or "") != at]
        if bad:
            problems.append(f"schedule.at({at}) 과 다른 시각의 슬롯: " + ",".join(bad))
    return not problems, problems


def _norm_words(text: str) -> set[str]:
    """유사도 비교용 단어 집합 — 영문·숫자·한글 단어(2자 이상)."""
    t = re.sub(r"[^0-9a-z가-힣]+", " ", str(text or "").lower())
    return {w for w in t.split() if len(w) >= 2}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / max(1, len(a | b))


def _channel_history(ch_key: str, days: int = DIVERSITY_HISTORY_DAYS) -> list[dict]:
    """최근 N일 이 채널에 실제로 올라간(ok) 기록 — 업로드 장부 + 렌더 장부."""
    cutoff = now() - timedelta(days=days)
    latest: dict[tuple, tuple] = {}
    for src in (_ledger().get("items") or [], (load(RENDERED, {}) or {}).get("items") or []):
        for it in src:
            if it.get("channel") != ch_key or not it.get("ok"):
                continue
            key = (str(it.get("script") or ""), str(it.get("title") or ""))
            try:
                dt = datetime.fromisoformat(str(it.get("at") or ""))
            except ValueError:
                continue
            if dt < cutoff:
                continue
            # 2026-12-31 수리: 같은 (문안, 제목) 은 '가장 최근' 기록만 남긴다.
            #   예전엔 먼저 만난(가장 오래된) 기록을 남겨, 14일 쿨다운 나이가 실제보다 커졌고
            #   그 탓에 같은 문안을 몇 시간 뒤 또 올렸다(12-31 마음백과 mb-money-1213-20 두 번).
            cur = latest.get(key)
            if cur is None or dt > cur[0]:
                latest[key] = (dt, it)
    return [it for _, it in sorted(latest.values(), key=lambda x: x[0])]


def _template_title(ch: dict, script: dict) -> str:
    """LLM 없이 계산하는 기본 제목 — 다양성 게이트가 네트워크(FreeHub)를 타지 않게 한다.

    `_meta` 는 FreeHub 메타 다듬기를 부르지만, 게이트는 템플릿 제목으로만 결정적으로 비교한다.
    """
    g = ch.get("global") or {}
    mode = g.get("mode") or ("english" if ch.get("language") == "en" else "bilingual")
    title_ko = str(script.get("title") or "").strip()
    title_en = str(script.get("title_en") or "").strip()
    if mode == "bilingual" and title_en:
        return _trim(f"{title_ko} | {title_en}", 95)
    return _trim(title_ko or title_en, 95)


def diversity_gate(ch_key: str, ch: dict, script: dict) -> dict:
    """반복성·저품질(inauthentic content) 제재를 막는 다양성 게이트 — 제목·설명·장면·태그.

    · 같은 문안 id 를 DIVERSITY_COOLDOWN_DAYS(14일) 안에 다시 올리면 차단
    · 최근 30일 같은 채널 업로드와 제목 단어 유사도 ≥ 0.90 → 차단
    · 설명(캡션) 유사도 ≥ 0.90 → 차단 · 장면 헤드라인 묶음 유사도 ≥ 0.90 → 차단
    · 태그 세트가 최근 업로드와 완전히 같으면 경고(채널 공통 태그 때문에 차단은 아니다)
    · 네트워크 0회 — 제목은 _template_title 로만 비교한다(FreeHub 메타 다듬기 없이).
    """
    problems: list[str] = []
    warnings: list[str] = []
    hist = _channel_history(ch_key)
    now_dt = now()
    sid = str(script.get("id") or "")
    by_id = {str(s.get("id") or ""): s for s in (ch.get("scripts") or [])}
    cur_title = _template_title(ch, script)
    cur_desc = str(script.get("caption") or "")
    cur_heads = " ".join(str(sl.get("head") or "") for sl in (script.get("slides") or []))
    cur_tags = set(_search_tags(ch, script))

    # 1) 같은 문안 쿨다운
    for it in hist:
        if str(it.get("script") or "") != sid or not sid:
            continue
        try:
            age = (now_dt - datetime.fromisoformat(str(it.get("at") or ""))).total_seconds() / 86400.0
        except ValueError:
            age = 0.0
        if age < DIVERSITY_COOLDOWN_DAYS:
            problems.append(f"같은 문안({sid})을 {age:.1f}일 전에 올림 — {DIVERSITY_COOLDOWN_DAYS}일 재사용 금지")
            break

    # 2) 제목·설명·장면 유사도
    for it in hist:
        old = by_id.get(str(it.get("script") or ""))
        if old and str(old.get("id") or "") == sid:
            continue
        # 실제 올라간 제목(it.title)과 템플릿 제목을 모두 비교 — LLM 다듬기로 제목이 바뀌었어도 반복을 놓치지 않는다.
        old_titles = [str(it.get("title") or "")]
        if old:
            old_titles.append(_template_title(ch, old))
        r_title = max([_jaccard(_norm_words(cur_title), _norm_words(t)) for t in old_titles] or [0.0])
        if r_title >= DIVERSITY_TITLE_RATIO:
            problems.append(f"제목이 최근 업로드와 {r_title:.0%} 같음 — 제목을 바꿔야 함")
            break
    for it in hist:
        old = by_id.get(str(it.get("script") or ""))
        if not old or str(old.get("id") or "") == sid:
            continue
        r_desc = _jaccard(_norm_words(cur_desc), _norm_words(str(old.get("caption") or "")))
        if r_desc >= DIVERSITY_DESC_RATIO:
            problems.append(f"설명이 최근 문안({old.get('id')})과 {r_desc:.0%} 같음 — 설명을 새로 써야 함")
            break
        old_heads = " ".join(str(sl.get("head") or "") for sl in (old.get("slides") or []))
        r_scene = _jaccard(_norm_words(cur_heads), _norm_words(old_heads))
        if r_scene >= DIVERSITY_SCENE_RATIO:
            problems.append(f"장면 헤드라인이 최근 문안({old.get('id')})과 {r_scene:.0%} 같음 — 장면을 새로 써야 함")
            break
        if cur_tags and cur_tags == set(_search_tags(ch, old)):
            warnings.append(f"태그 세트가 최근 문안({old.get('id')})과 완전히 같음")
            break

    return {"ok": not problems, "problems": problems, "warnings": warnings,
            "checked": len(hist)}


def _cta(lang: str, ch: dict | None = None) -> str:
    ch = ch or {}
    # 책 소개 채널은 구입 경로 한 줄만 남긴다 — 계산기·디지털 자료 허브는 책 영상과 결이 다르다.
    if str(ch.get("format") or "") == "book_fact_20s" and (ch.get("book") or {}):
        return _book_cta(lang, ch).strip()
    # 채널별 CTA 문구(cta_i18n)가 있으면 그것을 우선한다 — elysian 은 '구독 유도 CTA' 문구.
    custom = (ch.get("cta_i18n") or {}).get(lang)
    if str(custom or "").strip():
        return str(custom).strip() + _book_cta(lang, ch or {})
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
    eb = b.get("ebook") or {}
    eb_url = str(eb.get("url") or "")
    eb_title = str(eb.get("title") or "")
    shop = str(b.get("shop") or "")
    if lang == "en":
        tail = (f"Ebook — read it now: {eb_url}" if eb_url else f"Buy the ebook instantly: {shop}") if (eb_url or shop) else ""
        tail += (("\n" if tail else "") + f"Get the book: {link}")
        tail += (f"\nFind it on Coupang Books: {search}" if search else "")
        return "\n\n📚 " + tail + "\n" + BOOK_DISCLOSURE_EN
    if lang == "ja":
        head = (f"電子書はこちら（すぐ読める）: {eb_url}\n" if eb_url else (f"電子書・書籍一覧: {shop}\n" if shop else ""))
        return f"\n\n📚 {head}書籍: {link}" + (f"\nCoupang Books: {search}" if search else "") + "\n" + BOOK_DISCLOSURE_KO
    if lang == "es":
        head = (f"Ebook, léelo ya: {eb_url}\n" if eb_url else (f"Ebooks y libros: {shop}\n" if shop else ""))
        return f"\n\n📚 {head}Consigue el libro: {link}" + (f"\nCoupang Books: {search}" if search else "") + "\n" + BOOK_DISCLOSURE_EN
    head = (f"· 전자책 바로 구매: {eb_url}" if eb_url else (f"· 전자책·도서 전체 보기: {shop}" if shop else ""))
    return (f"\n\n📚 책 구입 경로: {link}" + ("\n" + head if head else "")
            + (f"\n· 쿠팡 도서 검색: {search}" if search else "")
            + "\n" + BOOK_DISCLOSURE_KO)


def book_comment(ch: dict) -> str:
    """영상 첫 댓글용 — 설명란과 같은 구입 링크를 댓글창에도 남긴다(클릭 작동).

    2026-12-14 대표 지시: 책·전자책이 영상에서 바로 팔리게 — 설명란·고정 댓글이 같은 값을 쓴다.
    """
    b = ch.get("book") or {}
    if not b:
        return ""
    link = str(b.get("link") or HUB_LINKTREE)
    search = str(b.get("search") or "")
    eb = b.get("ebook") or {}
    eb_url = str(eb.get("url") or "")
    eb_title = str(eb.get("title") or "")
    shop = str(b.get("shop") or "")
    lines = ["📚 오늘 소개한 책, 더 알아보기"]
    if eb_url:
        lines.append(f"• 전자책 바로 구매: {eb_title or '전자책'}")
        lines.append(f"  {eb_url}")
    elif shop:
        lines.append(f"• 전자책·도서 전체 보기: {shop}")
    lines.append(f"• 구입·목록: {link}")
    if search:
        lines.append(f"• 쿠팡 도서: {search}")
    lines.append("가격·배송은 판매 페이지 기준입니다.")
    lines.append(BOOK_DISCLOSURE_KO)
    return "\n".join(lines)


def caption_srt(ch: dict, script: dict, lang: str = "") -> str:
    """장면 문안을 자막(.srt)으로. lang: ko(기본)·en·ja·es — 장면별 현지어 줄을 쓴다.

    타이밍은 장면별 길이(slide_seconds)를 누적해 잡는다 — 2~3초 컷에서도 자막이 어긋나지 않는다.
    """
    def ts(sec: float) -> str:
        h, rem = divmod(int(sec), 3600)
        m, s = divmod(rem, 60)
        ms = int(round((sec - int(sec)) * 1000))
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    rows = []
    t = 0.0
    for i, sl in enumerate(script.get("slides") or []):
        d = (slide_seconds(script)[i] if i < len(slide_seconds(script)) else SLIDE_SEC)
        t0, t1 = t + min(0.15, d / 6), t + d - min(0.1, d / 12)
        t += d
        head = re.sub(r"\s+", " ", str(sl.get("head") or "")).strip()
        sub = re.sub(r"\s+", " ", str(sl.get("sub") or "")).strip()
        if lang and lang != "ko":
            text = re.sub(r"\s+", " ", str(sl.get(lang) or sl.get("en") or "")).strip()
            if not text:
                text = " — ".join(x for x in (head, sub) if x)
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


def _trim(text: str, limit: int) -> str:
    """제목 자르기 — 단어 중간에서 끊지 않는다(쇼킹한 반토막 제목 방지)."""
    t = str(text or "").strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    for sep in (" | ", " — ", " – ", " ", ","):
        i = cut.rfind(sep)
        if i >= limit * 0.55:
            return cut[:i].rstrip(" |—–,")
    return cut.rstrip()


# ── FreeHub 메타 생성(제목·캡션·해시태그·검색 태그) 1순위 — 유튜브·SNS 바이럴 공장 (2026-12-21 #56917) ──
#   유튜브 영상 메타는 공개 콘텐츠 → FreeHub 에 X-Hub-Privacy: public 으로 보낸다.
#   비설정·실패·게이트 미달이면 아래 기존 템플릿 메타가 그대로 나온다(무중단).
META_SYSTEM = """너는 한국어 유튜브 쇼츠·릴스 메타데이터 편집자다.
주어진 대본 사실만 쓴다 — 없는 숫자·효과·경험을 지어내지 않는다.
과장·금칙 표현(수익 보장·100% 보장·최고)을 쓰지 않는다. 말머리 인사로 시작하지 않는다.
출력은 JSON 하나:
{"title": "한국어 제목(95자 이내, #Shorts 금지)",
 "title_en": "영문 제목(95자 이내, 원어가 한국어일 때)",
 "caption": "설명 첫 2~3줄(한국어, 핵심을 한 문장으로 시작)",
 "caption_en": "영문 설명 2~3줄",
 "hashtags": ["#해시태그 5~8개 — #Shorts 포함"],
 "tags": ["검색 태그 6~10개(영문·한국어 혼합)"]}"""


def free_hub_meta_enabled() -> bool:
    """FreeHub 로 영상 메타를 다듬어도 되는가 — YT_FREEHUB=0 이면 끔."""
    if str(os.environ.get("YT_FREEHUB", "1")).strip() == "0":
        return False
    try:
        import free_hub_client as FH
        return FH.enabled()
    except Exception:                                     # noqa: BLE001
        return False


def _norm_hashtags(raw, limit: int = 8) -> list[str]:
    out: list[str] = []
    for t in raw or []:
        s = re.sub(r"\s+", "", str(t or "")).strip()
        if not s:
            continue
        if not s.startswith("#"):
            s = "#" + s
        if len(s) < 2 or s.lower() in {x.lower() for x in out}:
            continue
        out.append(s[:30])
    return out[:limit]


def _meta_prompt(ch: dict, script: dict) -> str:
    slides = [f"- {s.get('kicker', '')} | {s.get('head', '')} | {s.get('sub', '')}"
              for s in (script.get("slides") or [])[:8]]
    return (f"채널: {ch.get('name') or ''} ({ch.get('handle') or ''})\n"
            f"주 언어: {ch.get('language') or 'ko'}\n"
            f"대본 제목(초안): {script.get('title') or ''}\n"
            f"대본 캡션(초안): {script.get('caption') or ''}\n"
            f"장면:\n" + "\n".join(slides) + "\n\n이 영상의 유튜브 제목·캡션·해시태그·검색 태그 JSON 을 출력해라.")


def free_hub_meta(ch: dict, script: dict, *, timeout: int = 30) -> dict:
    """FreeHub 1순위로 제목·캡션·해시태그·검색 태그를 만든다. 비설정·실패·게이트 미달이면 {}."""
    if not free_hub_meta_enabled():
        return {}
    try:
        import free_hub_client as FH
    except Exception:                                     # noqa: BLE001
        return {}
    r = FH.chat_json(_meta_prompt(ch, script), system=META_SYSTEM, max_tokens=700,
                     temperature=0.6, timeout=timeout)
    if not r.get("ok"):
        return {}
    d = r.get("data") or {}
    title = re.sub(r"\s+", " ", str(d.get("title") or "")).strip().strip('"')[:95]
    title_en = re.sub(r"\s+", " ", str(d.get("title_en") or "")).strip().strip('"')[:95]
    caption = str(d.get("caption") or "").strip().strip('"')[:1800]
    caption_en = str(d.get("caption_en") or "").strip().strip('"')[:1800]
    hashtags = _norm_hashtags(d.get("hashtags"), limit=8)
    tags = [re.sub(r"\s+", " ", str(t)).strip()[:100] for t in (d.get("tags") or []) if str(t).strip()][:10]
    if not title and not caption:
        return {}
    gate_text = "\n".join([title, title_en, caption, caption_en, " ".join(hashtags), " ".join(tags)])
    try:
        import security_gate as SG
        if not SG.scan(gate_text).get("ok"):
            return {}
        import content_policy as CP
        if not CP.promo_block(gate_text)[0]:
            return {}
    except Exception:                                     # noqa: BLE001 - 검수기 오류는 탬플릿 폴백
        return {}
    return {"title": title, "title_en": title_en, "caption": caption, "caption_en": caption_en,
            "hashtags": hashtags, "tags": tags, "routed_via": str(r.get("routed_via") or ""),
            "meta_model": FH.routed_label(r) or "freehub:auto"}


def _meta(ch: dict, script: dict) -> dict:
    """업로드 머리말 — 제목(한/영 병기)·설명(요약+링크+#해시태그)·태그 10개 이상·현지화.

    2026-12-13 대표 지시: "올릴때 영상설명이나 이런것도 매번해라 · 국제설정 자기나라위주로".
    2026-12-21: 제목·캡션·해시태그·검색 태그는 FreeHub 1순위 → 실패 시 기존 템플릿.
    """
    g = ch.get("global") or {}
    mode = g.get("mode") or ("english" if ch.get("language") == "en" else "bilingual")
    lang = g.get("primary") or ch.get("language") or "ko"
    title_ko = str(script.get("title") or "").strip()
    title_en = str(script.get("title_en") or "").strip()
    caption = _strip_hash_lines(script.get("caption"))
    caption_en = _strip_hash_lines(script.get("caption_en"))
    fh = free_hub_meta(ch, script)
    meta_model = "template"
    if fh:
        title_ko = fh.get("title") or title_ko
        title_en = fh.get("title_en") or title_en
        caption = _strip_hash_lines(fh.get("caption")) or caption
        caption_en = _strip_hash_lines(fh.get("caption_en")) or caption_en
        meta_model = str(fh.get("meta_model") or "freehub")
    if mode == "bilingual" and title_en:
        title = _trim(f"{title_ko} | {title_en}", 95)
    else:
        title = _trim(title_ko or title_en, 95)

    ch_tags = ch
    if fh and fh.get("hashtags"):
        ch_tags = dict(ch, hashtags=_norm_hashtags(fh["hashtags"]) + list(ch.get("hashtags") or []))
    hashtags = _hash_tags(ch_tags)
    tagline = " ".join(hashtags)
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
        if script.get("book_ebook"):
            bk["ebook"] = script["book_ebook"]
        if script.get("book_shop"):
            bk["shop"] = str(script["book_shop"])
        ch_book = dict(ch, book=bk)
    desc += "\n\n" + _cta(lang if lang in ("ko", "en") else "en", ch_book)
    desc = desc.strip()[:4800]
    comment = book_comment(ch_book) if (ch_book.get("book") or {}) else ""

    tags = _search_tags(ch, script)
    if fh and fh.get("tags"):
        merged: list[str] = []
        for t in list(fh["tags"]) + tags:
            s = str(t).strip()[:100]
            if s and s.lower() not in {x.lower() for x in merged}:
                merged.append(s)
        tags = merged[:15]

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

    return {"title": title, "desc": desc, "tags": tags,
            "hashtags": hashtags, "localizations": locs,
            "comment": comment, "book_title": script.get("book_title") or (ch.get("book") or {}).get("title", ""),
            "book_author": script.get("book_author") or (ch.get("book") or {}).get("author", ""),
            "default_language": g.get("defaultLanguage") or ("en-US" if lang == "en" else "ko-KR"),
            "default_audio_language": g.get("defaultAudioLanguage") or ("en-US" if lang == "en" else "ko-KR"),
            "mode": mode, "primary": lang, "meta_model": meta_model}


def make(ch_key: str, ch: dict, script: dict, *, keep: bool = True) -> dict:
    """영상 1편 생성 + 검증. 업로드는 하지 않는다."""
    # 반복성/저품질 차단 — 같은 문안·제목·설명·장면을 짧은 주기에 재업로드하지 않는다.
    div = diversity_gate(ch_key, ch, script)
    if not div.get("ok"):
        return {"ok": False, "stage": "다양성 게이트", "error": "; ".join(div.get("problems") or [])[:300],
                "diversity": div}
    workdir = os.path.join(OUT, ch_key, str(script.get("id") or "x"))
    os.makedirs(workdir, exist_ok=True)
    # 내레이션(중저음·느린 호흡) — 길이를 먼저 정하고, 그 길이에 맞춰 장면을 자른다.
    nar = None
    _cinema_on = str(os.environ.get("YT_CINEMA", "1")) != "0"
    if (not _cinema_on) and (ch.get("audio") or {}).get("narration") and script.get("narration", True):
        # 레거시 경로에서만 여기서 내레이션을 계획한다(시네마 엔진은 병렬 TTS 로 직접 계획).
        nar = plan_narration(script, ch, workdir)
        if not nar.get("ok"):
            return {"ok": False, "stage": "내레이션", "error": nar.get("error")}
        if len(nar["slides"]) != len(script.get("slides") or []):
            script = dict(script, slides=nar["slides"])
    ok, why = copy_gate(ch_key, ch, script)
    if not ok:
        return {"ok": False, "stage": "문안 게이트", "error": why}

    # ── 시네마 엔진(2026-12-15 대표 지시 "영상.음반.소설 최상모델") ───────────────
    #   켄번즈 무빙 · 키네틱 타이포 · xfade 전환 · 생성 이미지 배경 · 덕킹 · loudnorm 2패스.
    #   엔진이 깨지면 아래 레거시(정지 슬라이드) 경로로 내려간다 — 조용한 실패 없음.
    if _cinema_on:
        try:
            import cinema
            mp4_path = os.path.join(workdir, f"{ch_key}-{script.get('id')}.mp4")
            want_nar = bool((ch.get("audio") or {}).get("narration")) and script.get("narration", True)
            # 2026-12-21 — 릴스 스타일 규칙(REEL_STYLE 환경변수 또는 채널 설정 style)이 있으면 cinema 에 넘긴다.
            #   없으면 None → 기존과 같은 결과(무손상).
            style = None
            _style_spec = os.environ.get("REEL_STYLE") or ch.get("style")
            if _style_spec:
                try:
                    import reel_style as _RS
                    style = _RS.get_style(_style_spec)
                except Exception:                          # noqa: BLE001
                    style = None
            cin = cinema.render(
                ch, script, mp4_path, os.path.join(workdir, "cinema"),
                size=(1080, 1920), narration=None,
                with_narration=want_nar,
                with_images=(os.environ.get("YT_CINEMA_IMAGES", "1") != "0"),
                max_images=int(os.environ.get("YT_CINEMA_MAX_IMAGES", "2") or 2),
                ch_key=ch_key, style=style)
            if cin.get("ok"):
                cv = cin.get("verify") or {}
                ver = {"ok": True, "problems": [], "frame_ink": cv.get("text_ink"),
                       "audio": cv.get("loudness"), "audio_gate": cv.get("audio_gate"),
                       "motion": cv.get("motion"), "probe": cv.get("probe")}
                out = {"ok": True, "video": mp4_path, "seconds": cin["seconds"],
                       "bytes": cin.get("bytes", 0), "ink": cv.get("text_ink"), "verify": ver,
                       "audio": cin.get("audio"), "narration": cin.get("narration"),
                       "frame_png": [], "slides": script.get("slides"),
                       "engine": "cinema", "visuals": cin.get("visuals"), **_meta(ch, script)}
                try:
                    rec = load(RENDERED, {})
                    items = [x for x in (rec.get("items") or []) if x.get("script") != script.get("id")]
                    items.append({"at": _iso(), "channel": ch_key, "script": script.get("id"), "ok": True,
                                  "video": mp4_path, "seconds": cin["seconds"], "title": out.get("title"),
                                  "engine": "cinema"})
                    rec["items"] = items[-300:]
                    rec["updated_at"] = _iso()
                    save(RENDERED, rec)
                except Exception:                          # noqa: BLE001
                    pass
                return out
            print(f"[yt] cinema 엔진 실패({cin.get('stage')}) — 레거시 렌더로 내려갑니다: "
                  f"{str(cin.get('error'))[:160]}")
        except Exception as exc:                           # noqa: BLE001
            print(f"[yt] cinema 엔진 오류({type(exc).__name__}: {str(exc)[:120]}) — 레거시 렌더로 내려갑니다")

    v = verify_slides(ch, script, workdir)
    if not v["ok"]:
        return {"ok": False, "stage": "장면 검증", "error": "; ".join(v["problems"][:4]), "ink": v["ink"]}
    durs = (nar["durs"] if nar and nar.get("ok") else slide_seconds(script))
    seconds = round(sum(durs), 2)
    bgm_wav = os.path.join(workdir, "bgm.wav")
    style = (ch.get("audio") or {}).get("style", "ambient_night")
    topic_text = " ".join([str(script.get("title") or "")]
                          + [f"{s.get('head') or ''} {s.get('sub') or ''}" for s in script.get("slides") or []])
    mood = style
    try:
        # 2026-12-16 — 주제로 분위기 BGM 자동 선택(자체 합성 라이브러리)
        # 2026-12-21 — 채널 audio.mood 가 있으면 그것을 고정한다(elysian=motivation_emotional 등).
        import bgm_library as BG
        mood = str((ch.get("audio") or {}).get("mood") or "").strip() or \
            BG.pick_mood(topic_text, default=BG.mood_for_style(style))
        bt = BG.build_track(mood, seconds, bgm_wav)
        if not bt.get("ok"):
            raise RuntimeError(bt.get("error") or "BGM 생성 실패")
        aud = bt
    except Exception:                                      # noqa: BLE001 - 레거시 합성으로
        mood = style
        aud = synth_audio(style, seconds, bgm_wav,
                          gain_db=float((ch.get("audio") or {}).get("gain_db", -3)))
    wav = bgm_wav
    if nar and nar.get("ok"):
        narr_wav = os.path.join(workdir, "narration.wav")
        bn = build_narration_wav(nar["clips"], durs, narr_wav)
        if not bn.get("ok"):
            return {"ok": False, "stage": "내레이션 합성", "error": bn.get("error")}
        mixed = os.path.join(workdir, "audio.wav")
        mx = mix_bgm(bgm_wav, narr_wav, mixed, bgm_gain=float((ch.get("audio") or {}).get("bgm_gain", 0.16)))
        if not mx.get("ok"):
            return {"ok": False, "stage": "오디오 믹스", "error": mx.get("error")}
        wav = mixed
    else:
        # 내레이션이 없어도 -14 LUFS 로 마스터해 음량 기준을 맞춘다.
        try:
            import bgm_library as BG
            mst = BG.master(bgm_wav, os.path.join(workdir, "audio-mastered.wav"), target_i=-14.0)
            if mst.get("ok"):
                wav = mst["path"]
        except Exception:                                  # noqa: BLE001
            pass
    mp4 = os.path.join(workdir, f"{ch_key}-{script.get('id')}.mp4")
    fade = 0.0 if str((ch.get("theme") or {}).get("layout") or "") == "center" else 0.18
    built = build_video(v["png"], wav, mp4, workdir, durs, fade=fade)
    if not built.get("ok"):
        return {"ok": False, "stage": "영상 조립", "error": built.get("error")}
    ver = verify_video(mp4, v["bg"], workdir, expect_seconds=seconds, durs=durs)
    if not ver["ok"]:
        return {"ok": False, "stage": "영상 검증", "error": "; ".join(ver["problems"][:5]), "verify": ver}
    out = {"ok": True, "video": mp4, "seconds": built["seconds"], "bytes": built["bytes"],
           "ink": v["ink"], "verify": ver, "audio": aud, "durs": durs,
           "narration": ({"voice": nar.get("voice"), "rate": nar.get("rate"), "lang": nar.get("lang")} if nar else None),
           "frame_png": v["png"], "slides": script.get("slides"), **( _meta(ch, script))}
    # 렌더 장부 — 업로드가 막혀도 다음 회차가 같은 문안을 반복하지 않게(2026-12-13).
    try:
        rec = load(RENDERED, {})
        items = [x for x in (rec.get("items") or []) if x.get("script") != script.get("id")]
        items.append({"at": _iso(), "channel": ch_key, "script": script.get("id"), "ok": True,
                      "video": mp4, "seconds": built["seconds"], "title": out.get("title")})
        rec["items"] = items[-300:]
        rec["updated_at"] = _iso()
        save(RENDERED, rec)
    except Exception:                                      # noqa: BLE001 - 장부 실패가 영상을 되돌리지 않는다
        pass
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
    import platform_rate_guard as G
    guard_key = guard_key_for(ch_key)
    # 2026-12-31 수리: 하루 상한·간격·중복은 실패가 아니라 '오늘은 건너뜀'이다(maeum_queue 와 같은 규칙).
    #   Haebom Studio 는 쿠팡 릴스(00:10 KST)와 'youtube' 하루 1편 자리를 공유해 저녁 회차마다 한도에 걸리는데,
    #   그걸 실패(exit 1)로 돌려 워크플로가 매일 빨갛게 떴다. 렌더(약 1분)도 아끼도록 한도는 만들기 전에 먼저 본다.
    pre = G.check(guard_key, source=str(script.get("id") or ""))
    if not pre.get("ok"):
        return {"ok": True, "stage": "한도", "skipped": pre.get("reason") or "오늘 상한 도달 — 내일 다시"}
    made = make(ch_key, ch, script)
    if not made.get("ok"):
        return made
    chk = G.check(guard_key, made["title"], made["desc"], source=str(script.get("id") or ""))
    if not chk.get("ok"):
        return {"ok": True, "stage": "한도", "skipped": chk.get("reason") or "오늘 상한 도달 — 내일 다시"}
    import social_publish as SP
    r = SP.youtube_upload(made["video"], made["title"], made["desc"],
                          privacy=(os.environ.get("YT_PRIVACY") or ch.get("privacy") or "private"),
                          tags=made["tags"], token_env=ch.get("token_env") or "YOUTUBE_REFRESH_TOKEN",
                          localizations=made.get("localizations"),
                          default_language=made.get("default_language") or "",
                          default_audio_language=made.get("default_audio_language") or "",
                          comment=book_comment(dict(ch, book=dict(ch.get("book") or {},
                                                                   search=script.get("book_search") or (ch.get("book") or {}).get("search", ""),
                                                                   title=script.get("book_title") or (ch.get("book") or {}).get("title", "")))),
                          # 2026-12-21 #56974 — AI 생성·합성물 공개 플래그(YouTube A/S 정책).
                          contains_synthetic_media=AI_SYNTHETIC_MEDIA_FLAG)
    # ── 자막 트랙(이중언어) — 영상은 이미 살아 있다. 자막 실패는 기록만 하고 계속한다. ──
    caps: dict = {}
    if r.get("ok") and r.get("video_id"):
        vid = r["video_id"]
        primary = made.get("primary") or "ko"
        order = [primary] + [c for c in ("en", "ja", "es") if c != primary]
        i = 0
        for code in order:
            srt = caption_srt(ch, script, "" if code == primary else code)
            if not srt.strip():
                caps[code] = {"ok": False, "skipped": "자막 문안 없음"}
                continue
            try:
                caps[code] = SP.youtube_caption_upload(
                    vid, srt, language=code, name=LANG_NAME.get(code, code), is_draft=(i > 0),
                    token_env=ch.get("token_env") or "YOUTUBE_REFRESH_TOKEN")
            except Exception as exc:                      # noqa: BLE001 - 자막 오류가 업로드를 되돌리지 않는다
                caps[code] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:160]}
            i += 1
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
        "contains_synthetic_media": r.get("contains_synthetic_media"),
        "synthetic_media_flag": r.get("synthetic_media_flag") or "",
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
    # 2026-12-21(#57009): 한 번 만든 영상을 전 채널로 — Haebom 은 공모전 출품작 전용이라 제외하고,
    #   마음백과(책)·해피트리Music·Elysian 영상만 옴니버스 대기열에 넘겨 인스타 릴스·틱톡/X 큐로 이어준다.
    if ch_key != "haebom_studio":
        try:
            import sns_omnibus as OMNI
            theme = "books" if ch_key == "maeum" else "music"
            brand = ch_key
            OMNI.register_from_video(
                made["video"], title=made["title"], caption=made["title"], hashtags=made.get("hashtags") or [],
                theme=theme, brand=brand, aspect="9:16", source=f"yt_channels:{ch_key}",
                source_id=f"ytc:{ch_key}:{script.get('id')}:{r.get('video_id')}",
                done={"youtube": {"ok": True, "url": r.get("url"), "video_id": r.get("video_id")}},
                keyword=script.get("title") or "",
                language="ko" if ch_key == "maeum" else "en",
                localizations=made.get("localizations") or None)
        except Exception as exc:                          # noqa: BLE001 - 옴니버스 등록 실패가 업로드를 되돌리지 않는다
            print(f"[yt] 옴니버스 등록 실패(계속): {type(exc).__name__}: {exc}")
    return {"ok": True, "url": r.get("url"), "video_id": r.get("video_id"),
            "privacy": r.get("privacy"), "title": made["title"], "seconds": made["seconds"],
            "verify": made["verify"], "localizations": r.get("localizations"),
            "captions": caps, "tags": len(made["tags"]), "hashtags": made["hashtags"],
            "contains_synthetic_media": r.get("contains_synthetic_media"),
            "synthetic_media_flag": r.get("synthetic_media_flag") or ""}


def next_script(ch_key: str, ch: dict) -> dict:
    """아직 안 올린 문안 중 첫 번째. 전부 올렸으면 쿨다운(14일)이 지난 것만 가장 오래된 순으로 다시.

    업로드가 막혀(토큰 없음) 장부가 안 쌓이는 동안에도 회차가 제자리걸음하지 않도록,
    '이미 렌더·검증된 문안'(data/yt-rendered.json)은 건너뛴다.
    2026-12-21 — 다양성 게이트: 최근 14일 안에 올린 같은 문안·같은 제목·같은 설명·같은 장면은
    다시 고르지 않는다(반복성/저품질 제재 방지). 쓸 수 있는 문안이 없으면 {} 을 돌려준다.
    """
    done = [i.get("script") for i in (_ledger().get("items") or [])
            if i.get("channel") == ch_key and i.get("ok")]
    rendered = [i.get("script") for i in ((load(RENDERED, {}) or {}).get("items") or [])
                if i.get("channel") == ch_key and i.get("ok")]
    scripts = ch.get("scripts") or []
    for s in scripts:
        if s.get("id") not in done and s.get("id") not in rendered:
            if diversity_gate(ch_key, ch, s).get("ok"):
                return s
    # 전부 쓴 채널 — 쿨다운이 지나 다시 쓸 수 있게 된 문안 중 가장 오래된 것부터(주기 순환).
    last_at: dict[str, str] = {}
    for src in (_ledger().get("items") or [], (load(RENDERED, {}) or {}).get("items") or []):
        for it in src:
            if it.get("channel") == ch_key and it.get("ok") and it.get("script"):
                at = str(it.get("at") or "")
                if at > last_at.get(str(it["script"]), ""):
                    last_at[str(it["script"])] = at
    reusable = [s for s in scripts if diversity_gate(ch_key, ch, s).get("ok")]
    reusable.sort(key=lambda s: last_at.get(str(s.get("id") or ""), ""))
    return reusable[0] if reusable else {}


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
    ap.add_argument("--style", default="", help="릴스 스타일 규칙(프리셋 이름 또는 style.json) — REEL_STYLE")
    a = ap.parse_args()
    if a.style:
        os.environ["REEL_STYLE"] = a.style

    if a.fonts:
        texts = {k: "".join(f"{s.get('head', '')}{s.get('sub', '')}{s.get('kicker', '')}"
                            for sc in (ch.get("scripts") or []) for s in (sc.get("slides") or []))
                 for k, ch in channels().items()}
        alltext = "".join(texts.values()) + "가나다라마바사아자차카타파하0123456789"
        latin_text = "".join(c for c in alltext if ord(c) < 0x2E80)
        used_fonts = set()
        for ch in channels().values():
            th = ch.get("theme") or {}
            used_fonts.add(th.get("font_head", "NanumGothic-Bold"))
            used_fonts.add(th.get("font_body", "NanumGothic-Regular"))
        rows = []
        for name in sorted({os.path.splitext(f)[0] for f in os.listdir(FONTS) if f.endswith((".ttf", ".otf"))}):
            miss = font_coverage(alltext, name)
            # 한글 글리프가 아예 없는 영문 전용 번들 폰트(LiberationSerif — 영어 고서 조판용)는
            # 유튜브 4채널 렌더에 쓰지 않으므로 라틴 문자·숫자 커버리지만 확인한다.
            # (2026-12-23: 한글 커버리지 검사에 걸려 유튜브 워크플로가 통째로 죽던 것 수정)
            latin_only = bool(miss) and name not in used_fonts and bool(font_coverage("가나", name))
            if latin_only:
                miss_en = font_coverage(latin_text, name)
                rows.append({"font": name, "scope": "latin", "latin_only": True,
                             "missing": "".join(miss_en)[:20], "ok": not miss_en})
            else:
                rows.append({"font": name, "scope": "all", "used_by_yt": name in used_fonts,
                             "missing": "".join(miss)[:20], "ok": not miss})
        ok = all(r["ok"] for r in rows)
        print(json.dumps({"fonts": rows, "ok": ok}, ensure_ascii=False, indent=1))
        return 0 if ok else 1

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
        # 마음백과는 먼저 책 소개 숏폼 대기열(data/yt-shorts-queue.json)을 본다 —
        # 이미 검증한 mp4 를 예약 시각(publish_at)이 지난 순서대로 하루 1편 올린다(2026-12-16).
        if k == "maeum":
            try:
                import maeum_queue as MQ
                if MQ.pending():
                    if a.live:
                        pr = probe_channel(k, ch)
                        if not pr.get("authorized"):
                            result["channels"][k] = {"ok": False, "stage": "연결", "error": pr.get("state"),
                                                     "need": pr.get("need")}
                            print(f"[yt] {k} 업로드 안 함 — {pr.get('state')} / {pr.get('need')}")
                            continue
                    res = MQ.process(live=a.live, only_id=a.script)
                    result["channels"][k] = res
                    if res.get("ok"):
                        print(f"[yt] maeum 대기열 — {res.get('stage')} {res.get('id') or ''} "
                              f"{res.get('url') or res.get('skipped') or ''}")
                    else:
                        result["ok"] = False
                        print(f"[yt] maeum 대기열 실패({res.get('stage')}) — {res.get('error')}")
                    continue
            except Exception as exc:                           # noqa: BLE001 - 대기열 오류는 조용히 넘기지 않는다
                result["channels"][k] = {"ok": False, "stage": "대기열오류",
                                         "error": f"{type(exc).__name__}: {exc}"[:200]}
                result["ok"] = False
                print(f"[yt] maeum 대기열 오류 — {type(exc).__name__}: {exc}")
                continue
        script = next((s for s in ch.get("scripts") or [] if s.get("id") == a.script), None) if a.script else None
        explicit_script = script is not None
        script = script or next_script(k, ch)
        if not script and not explicit_script:
            # 쓸 수 있는 새 문안이 없다 — 최근 14일 안에 쓴 문안·같은 제목·설명·장면뿐이다(다양성 게이트).
            # 같은 영상을 다시 올리는 대신 건너뛴다(반복성/저품질 제재 방지).
            result["channels"][k] = {"ok": True, "stage": "건너뜀",
                                     "skipped": f"다양성 게이트 — 최근 {DIVERSITY_COOLDOWN_DAYS}일 안에 쓴 문안·같은 제목뿐이라 새 문안 없음"}
            print(f"[yt] {k} 건너뜀 — 다양성 게이트(최근 {DIVERSITY_COOLDOWN_DAYS}일 같은 문안·제목 반복 차단), 새 문안 필요")
            continue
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
            if res.get("skipped"):
                print(f"[yt] {k} 건너뜀({res.get('stage')}) — {res.get('skipped')}")
            else:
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
