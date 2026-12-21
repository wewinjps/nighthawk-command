#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""릴스 스타일 스튜디오 — 참고 릴스를 '내 스타일 규칙(style.json)'으로 바꿔 cinema 렌더에 먹인다.

2026-12-21 대표 지시(#56615, 인스타 릴스 @dragon_makers 분석) 반영
  릴스가 소개한 4단계 방법을 우리 0원 파이프라인에 그대로 옮긴다.
    1단계  세 칸 작업실   — 원본 영상 / 스타일 참고 / 완성본
    2단계  무료 도구 4개  — 모션(우리 cinema 렌더) · 컷(FFmpeg) · 자막(Whisper=faster-whisper) · 목소리(Edge TTS, cinema)
    3단계  스타일 정하기  — 참고 릴스 2~3개에서 컷 리듬·모션·색감·소리·자막을 재서 스타일 문서 + style.json
    4단계  한 문장/녹음  — 녹음 파일 하나 + 스타일 → 완성본 (scripts/reel_studio.py)

0원 원칙
  · 분석은 ffmpeg + numpy + Pillow 로컬 계산. Whisper 는 로컬(faster-whisper) 무료 모델.
  · 스타일 문서 문장화는 FreeHub(독립 무료 AI 허브 · 1순위 · X-Hub-Privacy: public)로 부르고,
    허브가 비었거나 실패하면 Gemini 무료 등급(기존 GEMINI_API_KEY) → 계산값 기반 규칙 문장 순으로 폴백한다.
  · 효과음('팩')은 numpy 로 직접 합성한다(저작권 0건, 외부 음원 0원).

사용
    python3 scripts/reel_style.py presets
    python3 scripts/reel_style.py init   "릴스 공장/2026-12-21-첫편"
    python3 scripts/reel_style.py analyze "릴스 공장/2026-12-21-첫편"
    python3 scripts/reel_style.py selftest
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, "assets", "fonts")
PRESET_DIR = os.path.join(ROOT, "data", "style-presets")

KST = timezone(timedelta(hours=9))
VIDEO_EXT = (".mp4", ".mov", ".webm", ".mkv", ".m4v")

# 1단계 — 세 칸 작업실 (릴스와 같은 이름). 코드에서 찾을 때는 키(source/style/output)를 쓴다.
WORKSPACE_LABELS = {"source": "원본 영상", "style": "스타일 참고", "output": "완성본"}
WS_MANIFEST = "workspace.json"
STYLE_FILE = "style.json"
STYLE_DOC = "스타일 문서.md"

# ─────────────────────────────────────────────────────────────────────────────
# 기본값 — 지금 cinema.py 가 쓰는 값과 정확히 같아서, style 이 없으면 기존 결과가 그대로다.
# ─────────────────────────────────────────────────────────────────────────────
DEFAULT_STYLE: dict = {
    "schema": 1,
    "name": "default",
    "rhythm": {
        "tempo": "medium",
        "xfade_seconds": 0.5,
        "transitions": ["fade", "smoothleft", "fadeblack", "smoothup"],
        "fade_seconds": 0.42,
        "sfx_on_phrase": False,
    },
    "motion": {"scale": 1.0},
    "color": {"contrast": 1.05, "saturation": 1.06, "gamma": 0.985, "grain": 5, "vignette": "PI/4.6"},
    "caption": {"bar": False, "pop": False, "highlight": True, "chunk_chars": 14, "scale": 1.0},
    "sound": {"sfx": False, "sfx_kind": "pop", "sfx_gain_db": -13.0},
    "pattern": "",
    "rules": [],
    "summary": "",
}

# 내장 프리셋 — 분석 결과가 없어도 바로 쓸 수 있는 '이름 있는 스타일 규칙'.
PRESETS: dict[str, dict] = {
    # 릴스가 보여 준 스타일(빠른 화면 전환 · 통통 튀는 굵은 자막 · 팩 하는 효과음 · 고대비 다크)을
    # 수치로 고정한 것. 남의 영상·캐릭터·문구를 베끼는 게 아니라 '편집 문법'만 수치로 옮긴다.
    "punch_studio": {
        "name": "punch_studio",
        "label": "빠른 전환 · 통통 튀는 자막 · 팩 효과음",
        "rhythm": {
            "tempo": "fast", "xfade_seconds": 0.18,
            "transitions": ["fade", "slideleft", "wipeleft", "circleopen"],
            "fade_seconds": 0.20, "sfx_on_phrase": True,
        },
        "motion": {"scale": 1.35},
        "color": {"contrast": 1.10, "saturation": 1.16, "gamma": 0.975, "grain": 6, "vignette": "PI/4.3"},
        "caption": {"bar": True, "pop": True, "highlight": True, "chunk_chars": 12, "scale": 1.0},
        "sound": {"sfx": True, "sfx_kind": "pop", "sfx_gain_db": -14.0},
        "rules": [
            "화면은 1.5~2초 안에 다음 장면으로 넘어간다 — 전환은 0.18초의 짧은 슬라이드·와이프.",
            "헤드라인은 굵게, 핵심 단어 하나만 강조색으로 박는다.",
            "자막은 화면 아래 강조색 띠 위에 1~2줄, 장면이 바뀔 때 살짝 튀어 오른다(pop).",
            "장면 전환과 자막이 박힐 때 '팩' 하는 짧은 효과음이 붙는다.",
            "첫 3초 안에 결론/숫자를 던지는 후킹 문장을 둔다.",
        ],
        "summary": "숏폼 피드에서 손가락을 멈추게 하는 고밀도 편집 문법 — 빠른 컷, 굵고 튀는 자막, 짧은 효과음.",
    },
    "cinema_calm": {
        "name": "cinema_calm",
        "label": "차분한 시네마틱(기존 기본값)",
        "rhythm": copy.deepcopy(DEFAULT_STYLE["rhythm"]),
        "motion": {"scale": 1.0},
        "color": copy.deepcopy(DEFAULT_STYLE["color"]),
        "caption": copy.deepcopy(DEFAULT_STYLE["caption"]),
        "sound": copy.deepcopy(DEFAULT_STYLE["sound"]),
        "rules": ["0.5초 페이드 전환, 차분한 켄번즈, 자막 띠 없이 큰 헤드라인만."],
        "summary": "영상이 천천히 숨을 쉬는 기본 시네마 엔진 문법.",
    },
    "finance_fast": {
        "name": "finance_fast",
        "label": "숫자·팩트 빠른 전달(재테크)",
        "rhythm": {
            "tempo": "fast", "xfade_seconds": 0.24,
            "transitions": ["fade", "slideleft", "fadeblack", "wipeleft"],
            "fade_seconds": 0.22, "sfx_on_phrase": False,
        },
        "motion": {"scale": 1.18},
        "color": {"contrast": 1.08, "saturation": 1.10, "gamma": 0.985, "grain": 5, "vignette": "PI/4.5"},
        "caption": {"bar": True, "pop": True, "highlight": True, "chunk_chars": 12, "scale": 0.96},
        "sound": {"sfx": False, "sfx_kind": "tick", "sfx_gain_db": -16.0},
        "rules": ["0.24초 전환의 빠른 팩트 전개", "숫자를 강조한 하단 자막 띠", "효과음 없이 깔끔하게"],
        "summary": "재테크·생산성 숏폼 — 빠르지만 소란스럽지 않게, 숫자 강조 자막 중심.",
    },
    "book_warm": {
        "name": "book_warm",
        "label": "책·이야기 따뜻한 템포",
        "rhythm": {
            "tempo": "medium", "xfade_seconds": 0.42,
            "transitions": ["fade", "smoothup", "fadeblack", "smoothleft"],
            "fade_seconds": 0.36, "sfx_on_phrase": False,
        },
        "motion": {"scale": 1.08},
        "color": {"contrast": 1.06, "saturation": 1.12, "gamma": 0.995, "grain": 5, "vignette": "PI/4.6"},
        "caption": {"bar": True, "pop": False, "highlight": True, "chunk_chars": 14, "scale": 0.94},
        "sound": {"sfx": False, "sfx_kind": "pop", "sfx_gain_db": -16.0},
        "rules": ["0.42초 페이드로 감정의 호흡을 살린다", "하단 자막 띠는 차분하게(팝 없음)", "핵심 어절만 강조색"],
        "summary": "책 소개·여운형 숏폼 — 중간 템포와 따뜻한 색감.",
    },
    # ── 오픈소스 모션 패턴 릴스(2026-12-21 @grit_park_ '오픈소스 7가지' 흡수) ──
    #   배경은 motion_patterns.py 의 패턴으로 그린다. 색은 채널 테마(accent·bg·ink)를 그대로 쓴다.
    "synthwave_grid": {
        "name": "synthwave_grid", "label": "신스웨이브 — 지평선 격자·줄무늬 태양",
        "pattern": "synthwave",
        "rhythm": {"tempo": "medium", "xfade_seconds": 0.32,
                   "transitions": ["fade", "smoothup", "fadeblack", "slideleft"],
                   "fade_seconds": 0.28, "sfx_on_phrase": False},
        "motion": {"scale": 1.2},
        "color": {"contrast": 1.08, "saturation": 1.18, "gamma": 0.98, "grain": 6, "vignette": "PI/4.4"},
        "caption": {"bar": True, "pop": True, "highlight": True, "chunk_chars": 14, "scale": 0.98},
        "sound": {"sfx": False, "sfx_kind": "whoosh", "sfx_gain_db": -16.0},
        "rules": ["신스웨이브 격자 배경", "번짐 없는 0.32초 전환", "하단 자막 띠·팝", "채도 높은 색보정"],
        "summary": "레트로 신스웨이브 — 지평선 격자와 태양 위로 가사·자막이 뜨는 음악·라이프스타일 스타일.",
    },
    "hud_cyber": {
        "name": "hud_cyber", "label": "사이버펑크 HUD — 브래킷·스캔라인",
        "pattern": "hud",
        "rhythm": {"tempo": "fast", "xfade_seconds": 0.2,
                   "transitions": ["fade", "wipeleft", "slideleft", "circleopen"],
                   "fade_seconds": 0.2, "sfx_on_phrase": True},
        "motion": {"scale": 1.3},
        "color": {"contrast": 1.1, "saturation": 1.12, "gamma": 0.97, "grain": 6, "vignette": "PI/4.3"},
        "caption": {"bar": True, "pop": True, "highlight": True, "chunk_chars": 12, "scale": 0.96},
        "sound": {"sfx": True, "sfx_kind": "tick", "sfx_gain_db": -15.0},
        "rules": ["HUD 모서리 브래킷·스캔라인 배경", "0.2초 빠른 전환", "'톡'하는 틱 효과음"],
        "summary": "테크·AI 뉴스 — HUD 화면 안에서 정보가 찍히는 듯한 빠른 스타일.",
    },
    # ── elysian 실버버튼 도전 — 글로벌 AI 반전·미스터리 & 임팩트 숏폼 (2026-12-21 #56929) ──
    #   첫 3초 시각 후킹(빠른 컷·번쩍 강조) → 7비트 반전/클리프행어 루프. HUD 스캔라인 위에
    #   훅·반전 문장이 하단 띠에 팝으로 박히고, 장면이 바뀔 때 '톡' 틱이 붙는다.
    "mystery_impact": {
        "name": "mystery_impact", "label": "미스터리 임팩트 — HUD 스캔라인·0.18초 반전 컷·강한 자막",
        "pattern": "hud",
        "rhythm": {"tempo": "fast", "xfade_seconds": 0.18,
                   "transitions": ["fade", "slideleft", "wipeleft", "circleopen"],
                   "fade_seconds": 0.18, "sfx_on_phrase": True},
        "motion": {"scale": 1.42},
        "color": {"contrast": 1.14, "saturation": 1.12, "gamma": 0.97, "grain": 7, "vignette": "PI/4.1"},
        "caption": {"bar": True, "pop": True, "highlight": True, "chunk_chars": 12, "scale": 1.0},
        "sound": {"sfx": True, "sfx_kind": "tick", "sfx_gain_db": -15.0},
        "rules": [
            "첫 3초는 결론의 절반을 화면에 먼저 던진다 — 빠른 컷·강한 대비.",
            "7비트(훅 · 비트4 · 반전 · 루프 CTA)마다 0.18초 슬라이드·와이프로 장면이 바뀐다.",
            "하단 자막 띠에 핵심 단어 하나를 강조색으로 박고, 장면이 바뀔 때 팝으로 튀어 오른다.",
            "장면 전환과 자막 등장에 '톡'하는 짧은 틱 효과음이 붙는다.",
            "마지막 비트는 첫 장면으로 되돌아가는 클리프행어 + 구독 CTA 로 닫는다.",
        ],
        "summary": "글로벌 AI 반전·미스터리 숏폼 — HUD 스캔라인 배경, 0.18초 반전 컷, 강한 자막 띠와 틱 효과음.",
    },
    "bauhaus_flat": {
        "name": "bauhaus_flat", "label": "바우하우스 평면 — 기하 도형",
        "pattern": "bauhaus",
        "rhythm": {"tempo": "medium", "xfade_seconds": 0.35,
                   "transitions": ["fade", "smoothleft", "fadeblack", "smoothup"],
                   "fade_seconds": 0.3, "sfx_on_phrase": False},
        "motion": {"scale": 1.05},
        "color": {"contrast": 1.06, "saturation": 1.1, "gamma": 1.0, "grain": 4, "vignette": "PI/5.0"},
        "caption": {"bar": True, "pop": False, "highlight": True, "chunk_chars": 14, "scale": 0.95},
        "sound": {"sfx": False, "sfx_kind": "pop", "sfx_gain_db": -16.0},
        "rules": ["바우하우스 도형 배경", "차분한 0.35초 전환", "강조색은 핵심어에만"],
        "summary": "설명형·브랜드 — 기하 도형으로 조용하지만 세련된 인상.",
    },
    "pixel_arcade": {
        "name": "pixel_arcade", "label": "픽셀 아트 — 8비트 모자이크",
        "pattern": "pixel",
        "rhythm": {"tempo": "fast", "xfade_seconds": 0.16,
                   "transitions": ["fade", "slideleft", "wipeleft", "circleopen"],
                   "fade_seconds": 0.18, "sfx_on_phrase": True},
        "motion": {"scale": 1.25},
        "color": {"contrast": 1.1, "saturation": 1.2, "gamma": 0.97, "grain": 5, "vignette": "PI/4.3"},
        "caption": {"bar": True, "pop": True, "highlight": True, "chunk_chars": 12, "scale": 1.0},
        "sound": {"sfx": True, "sfx_kind": "pop", "sfx_gain_db": -14.0},
        "rules": ["픽셀 블록 배경", "0.16초 빠른 전환", "'팩' 효과음"],
        "summary": "게임·리뷰 — 8비트 픽셀 분위기의 빠른 편집.",
    },
    "glass_soft": {
        "name": "glass_soft", "label": "글래스모피즘 — 번진 빛·유리 패널",
        "pattern": "glass",
        "rhythm": {"tempo": "slow", "xfade_seconds": 0.5,
                   "transitions": ["fade", "smoothleft", "fadeblack", "smoothup"],
                   "fade_seconds": 0.42, "sfx_on_phrase": False},
        "motion": {"scale": 0.95},
        "color": {"contrast": 1.04, "saturation": 1.1, "gamma": 1.0, "grain": 5, "vignette": "PI/4.8"},
        "caption": {"bar": False, "pop": False, "highlight": True, "chunk_chars": 16, "scale": 0.95},
        "sound": {"sfx": False, "sfx_kind": "pop", "sfx_gain_db": -18.0},
        "rules": ["글래스 패널 배경", "쉼표 같은 0.5초 전환", "자막 띠 없이 큰 헤드라인만"],
        "summary": "수면·힐링·앰비언트 음악 — 번진 빛과 유리 패널의 조용한 화면.",
    },
    "lineboil_doodle": {
        "name": "lineboil_doodle", "label": "라인보일 — 손그림처럼 떨리는 선",
        "pattern": "lineboil",
        "rhythm": {"tempo": "medium", "xfade_seconds": 0.3,
                   "transitions": ["fade", "smoothup", "fadeblack", "smoothleft"],
                   "fade_seconds": 0.26, "sfx_on_phrase": False},
        "motion": {"scale": 1.05},
        "color": {"contrast": 1.05, "saturation": 1.08, "gamma": 1.0, "grain": 7, "vignette": "PI/4.9"},
        "caption": {"bar": True, "pop": False, "highlight": True, "chunk_chars": 14, "scale": 0.96},
        "sound": {"sfx": False, "sfx_kind": "tick", "sfx_gain_db": -17.0},
        "rules": ["손그림처럼 떨리는 선 배경", "0.3초 전환", "잔잔한 자막 띠"],
        "summary": "이야기·육아·에세이 — 손그림 낙서 분위기의 따뜻한 스타일.",
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# 0. 잡도구
# ─────────────────────────────────────────────────────────────────────────────
def now() -> datetime:
    return datetime.now(KST)


def now_iso() -> str:
    return now().isoformat(timespec="seconds")


def ffmpeg() -> str:
    for c in (shutil.which("ffmpeg"), "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if c and os.path.exists(c):
            return c
    return "ffmpeg"


def ffprobe() -> str:
    for c in (shutil.which("ffprobe"), "/usr/local/bin/ffprobe", "/usr/bin/ffprobe"):
        if c and os.path.exists(c):
            return c
    return "ffprobe"


def run(cmd: list[str], *, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)


def load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _clamp(v, lo: float, hi: float) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = lo
    return max(lo, min(hi, v))


def _num(v, default: float) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float(default)


def font(name: str, size: int):
    from PIL import ImageFont
    p = os.path.join(FONTS, name if name.endswith((".ttf", ".otf", ".ttc")) else name + ".ttf")
    if not os.path.exists(p):
        p = os.path.join(FONTS, "NanumGothic-Bold.ttf")
    return ImageFont.truetype(p, max(8, int(size)))


def hex_rgb(c: str, fallback=(255, 255, 255)) -> tuple[int, int, int]:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(c or ""))
    if not m:
        return fallback
    v = m.group(1)
    return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))


# ─────────────────────────────────────────────────────────────────────────────
# 1. 세 칸 작업실
# ─────────────────────────────────────────────────────────────────────────────
def ws_dirs(ws: str) -> dict[str, str]:
    """작업실의 세 칸 경로. 한글 폴더 이름이 기본이고, 영문 이름 폴더가 이미 있으면 그걸 존중한다."""
    ws = os.path.abspath(ws)
    alias = {"source": "source", "style": "style_ref", "output": "output"}
    out: dict[str, str] = {}
    for k, label in WORKSPACE_LABELS.items():
        p = os.path.join(ws, label)
        if not os.path.isdir(p) and os.path.isdir(os.path.join(ws, alias[k])):
            p = os.path.join(ws, alias[k])
        out[k] = p
    return out


def init_workspace(ws: str, *, name: str = "") -> dict:
    """릴스 공장 1단계 — 세 칸(원본 영상 / 스타일 참고 / 완성본)을 만든다."""
    ws = os.path.abspath(ws)
    os.makedirs(ws, exist_ok=True)
    dirs = {}
    for k, label in WORKSPACE_LABELS.items():
        p = os.path.join(ws, label)
        os.makedirs(p, exist_ok=True)
        dirs[k] = p
    manifest = {"schema": 1, "name": name or os.path.basename(ws), "created_at": now_iso(),
                "dirs": {k: os.path.basename(v) for k, v in dirs.items()},
                "style_file": STYLE_FILE}
    mp = os.path.join(ws, WS_MANIFEST)
    if not os.path.exists(mp):
        save(mp, manifest)
    readme = os.path.join(ws, "README.md")
    if not os.path.exists(readme):
        with open(readme, "w", encoding="utf-8") as f:
            f.write(_workspace_readme(manifest["name"]))
    return {"ok": True, "workspace": ws, "dirs": dirs, "manifest": manifest}


def _workspace_readme(name: str) -> str:
    return f"""# 릴스 작업실 — {name}

릴스의 4단계 방법을 그대로 옮긴 0원 작업실입니다.

| 칸 | 무엇을 넣나 |
|---|---|
| `원본 영상/` | 내 목소리 녹음(mp3·m4a·wav), 원본 영상, 대본(script.json) |
| `스타일 참고/` | 따라 하고 싶은 릴스 2~3개 (mp4) |
| `완성본/` | 결과 mp4 + meta.json 이 여기로 나옵니다 |

## 순서
1. `스타일 참고/` 에 참고 릴스 2~3개를 넣는다.
2. `python3 scripts/reel_style.py analyze "{name}"` — 참고 릴스를 재서 `style.json` · `스타일 문서.md` 생성.
3. `원본 영상/` 에 녹음(또는 대본)을 넣고:
   `python3 scripts/reel_studio.py render "{name}" --audio "원본 영상/녹음.mp3" --title "제목"`
4. `완성본/` 에 영상이 나오면 확인 후 올린다.

프리셋만 바로 쓰려면 `--style punch_studio` 처럼 이름을 준다. (`python3 scripts/reel_style.py presets`)
"""


def list_refs(ws: str) -> list[str]:
    d = ws_dirs(ws)["style"]
    if not os.path.isdir(d):
        return []
    return [os.path.join(d, f) for f in sorted(os.listdir(d))
            if f.lower().endswith(VIDEO_EXT) and os.path.isfile(os.path.join(d, f))]


def list_sources(ws: str) -> list[str]:
    d = ws_dirs(ws)["source"]
    if not os.path.isdir(d):
        return []
    return [os.path.join(d, f) for f in sorted(os.listdir(d))
            if os.path.isfile(os.path.join(d, f)) and not f.startswith(".")]


# ─────────────────────────────────────────────────────────────────────────────
# 2. 측정 — 참고 릴스에서 컷·모션·색감·소리를 숫자로 뽑는다
# ─────────────────────────────────────────────────────────────────────────────
def probe(path: str) -> dict:
    r = run([ffprobe(), "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", path], timeout=120)
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "")[-200:]}
    j = json.loads(r.stdout or "{}")
    st = j.get("streams") or []
    v = next((s for s in st if s.get("codec_type") == "video"), None)
    a = next((s for s in st if s.get("codec_type") == "audio"), None)
    fmt = j.get("format") or {}
    fps = 0.0
    if v and v.get("avg_frame_rate") and "/" in str(v["avg_frame_rate"]):
        n, d = str(v["avg_frame_rate"]).split("/")
        fps = round(float(n) / max(1.0, float(d)), 2)
    return {"ok": True, "duration": round(float(fmt.get("duration") or 0), 2),
            "width": (v or {}).get("width", 0), "height": (v or {}).get("height", 0),
            "fps": fps, "has_audio": bool(a), "vcodec": (v or {}).get("codec_name", ""),
            "acodec": (a or {}).get("codec_name", ""), "size": int(fmt.get("size") or 0)}


def cut_times(path: str, duration: float, *, fps: int = 10, w: int = 48, h: int = 84,
              min_gap: float = 0.6) -> dict:
    """화면이 바뀌는 순간을 '프레임 차분'으로 찾는다.

    xfade·페이드로 이어 붙인 영상은 ffmpeg scene 점수(0.3)에 안 걸린다(우리 릴스 실측 0.02~0.03).
    그래서 10fps 로 줄여 받아 이웃 프레임 평균 차분의 '솟은 곳(peak)'을 적응 문턱으로 잡고,
    한 전환이 두 프레임에 걸쳐 솟는 경우(페이드 in/out)를 min_gap 으로 묶는다.
    """
    import numpy as np
    r = subprocess.run([ffmpeg(), "-v", "quiet", "-i", path, "-an",
                        "-vf", f"fps={fps},scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=300)
    raw = r.stdout or b""
    n = len(raw) // (w * h)
    if n < 4:
        return {"cuts": [], "diff_series": [], "fps": fps}
    arr = np.frombuffer(raw[:n * w * h], dtype=np.uint8).reshape(n, h, w).astype(np.int16)
    d = np.abs(np.diff(arr, axis=0)).mean(axis=(1, 2)) / 255.0
    med = float(np.median(d))
    mad = float(np.median(np.abs(d - med))) * 1.4826
    thr = max(0.015, med + 3.0 * max(mad, 1e-4))
    cand: list[tuple[int, float]] = []
    for i in range(2, len(d) - 2):
        if d[i] == d[i - 2:i + 3].max() and d[i] > thr:
            cand.append((i, float(d[i])))
    # 강한 것부터 greedy 로 고르되 min_gap 이내의 약한 peak 는 버린다.
    gap_frames = max(1, int(round(min_gap * fps)))
    accepted: list[int] = []
    for i, _strength in sorted(cand, key=lambda x: -x[1]):
        if all(abs(i - a) >= gap_frames for a in accepted):
            accepted.append(i)
    cuts = sorted(round((i + 1) / fps, 2) for i in accepted)
    cuts = [c for c in cuts if 0.2 < c < max(0.3, duration - 0.2)]
    # 밝기 플래시(전환 순간 화면이 확 밝아지는가) 비율
    lum = arr.mean(axis=(1, 2)) / 255.0
    flashes = 0
    for i in accepted:
        j = min(len(lum) - 1, i + 1)
        if abs(float(lum[j]) - float(lum[i])) > 0.10:
            flashes += 1
    return {"cuts": cuts, "fps": fps, "threshold": round(thr, 4),
            "diff_series": [round(float(x), 4) for x in d.tolist()],
            "flash_ratio": round(flashes / max(1, len(cuts)), 3),
            "cuts_per_10s": round(len(cuts) / max(0.1, duration / 10.0), 2),
            "shots": len(cuts) + 1,
            "avg_shot_seconds": round(duration / max(1, len(cuts) + 1), 2)}


def frame_stats(path: str, duration: float, *, n: int = 12, w: int = 64, h: int = 114) -> dict:
    """대표 프레임 n 장으로 색감(밝기·채도·대비·색온도·주색)·모션 강도를 잰다."""
    import numpy as np
    n = max(2, min(n, max(2, int(duration * 2))))
    fps = max(0.2, n / max(0.5, duration))
    r = subprocess.run([ffmpeg(), "-v", "quiet", "-i", path, "-an",
                        "-vf", f"fps={fps:.3f},scale={w}:{h}", "-frames:v", str(n),
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, timeout=300)
    raw = r.stdout or b""
    got = len(raw) // (w * h * 3)
    if got < 2:
        return {"ok": False, "error": "프레임 부족"}
    a = np.frombuffer(raw[:got * w * h * 3], dtype=np.uint8).reshape(got, h, w, 3).astype(np.float32) / 255.0
    lum = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2])
    mx = a.max(axis=-1)
    mn = a.min(axis=-1)
    sat = np.where(mx > 1e-4, (mx - mn) / np.maximum(mx, 1e-4), 0.0)
    motion = float(np.abs(np.diff(lum, axis=0)).mean())
    warm = float((a[..., 0].mean() - a[..., 2].mean()))
    # 주색 — RGB 를 4단계로 양자화해 가장 많은 칸의 평균색
    q = np.clip((a * 3.999).astype(np.int32), 0, 3)
    code = q[..., 0] * 16 + q[..., 1] * 4 + q[..., 2]
    vals, cnt = np.unique(code, return_counts=True)
    top = int(vals[int(np.argmax(cnt))])
    sel = code == top
    dom = [round(float(a[..., c][sel].mean()) * 255) for c in range(3)]
    return {"ok": True, "frames": got,
            "brightness": round(float(lum.mean()), 3),
            "contrast": round(float(lum.std()), 3),
            "saturation": round(float(sat.mean()), 3),
            "warmth": round(warm, 3),
            "motion": round(motion, 4),
            "dominant_rgb": dom}


def audio_stats(path: str) -> dict:
    """소리 — 무음 비율·에너지·박자(BPM)·'팩' 같은 타격음 밀도·음량."""
    import numpy as np
    r = subprocess.run([ffmpeg(), "-v", "quiet", "-i", path, "-vn", "-f", "f32le",
                        "-ac", "1", "-ar", "16000", "-"], capture_output=True, timeout=300)
    raw = r.stdout or b""
    if len(raw) < 1600 * 4:
        return {"ok": False, "has_audio": False}
    x = np.frombuffer(raw, dtype="<f4").astype(np.float32)
    sr = 16000
    hop = 320                                   # 20ms
    nfr = len(x) // hop
    if nfr < 4:
        return {"ok": False, "has_audio": False}
    fr = x[:nfr * hop].reshape(nfr, hop)
    rms = np.sqrt(np.mean(fr ** 2, axis=1) + 1e-12)
    peak = float(rms.max()) or 1.0
    rel = rms / peak
    active = rel > 0.06                         # -24dB below peak
    silence_ratio = round(float(1.0 - active.mean()), 3)
    # 온셋 — RMS 상승분이 큰 프레임
    d = np.maximum(0.0, np.diff(rms, prepend=rms[0]))
    thr = float(d.mean() + 2.5 * d.std()) or 1e-6
    onsets = np.where(d > max(thr, 0.02 * peak))[0]
    # 0.12초 이내 온셋은 하나로
    merged: list[int] = []
    for i in onsets.tolist():
        if not merged or i - merged[-1] > int(0.12 * sr / hop):
            merged.append(i)
    dur = len(x) / sr
    onsets_per_10s = round(len(merged) / max(0.1, dur / 10.0), 2)
    # 타격음(hit) — 온셋 중 상승폭이 최상위 25% 이상인 것
    hits = [i for i in merged if d[i] >= np.percentile(d[merged], 75)] if merged else []
    hits_per_10s = round(len(hits) / max(0.1, dur / 10.0), 2)
    # BPM — 온셋 강도 포락선의 자기상관(60~180)
    bpm = 0.0
    try:
        env = d / (d.max() or 1.0)
        env = env - env.mean()
        ac = np.correlate(env, env, mode="full")[len(env) - 1:]
        lo = int(round(60.0 / 180.0 * (sr / hop)))
        hi = int(round(60.0 / 60.0 * (sr / hop)))
        hi = min(hi, len(ac) - 1)
        if hi > lo + 1 and ac[0] > 0:
            k = int(np.argmax(ac[lo:hi])) + lo
            bpm = round(60.0 / (k * hop / sr), 1)
            # 자기상관은 2박자(반속)에서 더 큰 봉우리가 잡히기도 한다 — 85 미만이면 한 옥타브 올려 본다.
            if 0 < bpm < 85:
                up = bpm * 2.0
                if up <= 180 and (2 * k) < len(ac):
                    bpm = round(up, 1)
    except Exception:                                     # noqa: BLE001
        bpm = 0.0
    # 음량 — ebur128 통합 라우드니스(짧은 영상이면 실패할 수 있다)
    lufs = None
    try:
        rr = run([ffmpeg(), "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0",
                  "-af", "ebur128", "-f", "null", "-"], timeout=120)
        mm = re.findall(r"I:\s*(-?\d+\.\d+)\s*LUFS", (rr.stderr or "") + (rr.stdout or ""))
        if mm:
            lufs = float(mm[-1])
    except Exception:                                     # noqa: BLE001
        lufs = None
    energy = round(float(np.sqrt(np.mean(x ** 2))), 4)
    return {"ok": True, "has_audio": True, "seconds": round(dur, 2),
            "energy_rms": energy, "silence_ratio": silence_ratio,
            "onsets_per_10s": onsets_per_10s, "hits_per_10s": hits_per_10s,
            "bpm": bpm, "integrated_lufs": lufs}


# ─────────────────────────────────────────────────────────────────────────────
# 3. Whisper 자막 — 녹음·참고 영상의 말을 무료 로컬 모델로 받아쓴다
# ─────────────────────────────────────────────────────────────────────────────
def _ensure_whisper():
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        pass
    if str(os.environ.get("REEL_STUDIO_INSTALL", "1")) == "0":
        return False
    try:
        r = run([sys.executable, "-m", "pip", "install", "--quiet",
                 "--disable-pip-version-check", "faster-whisper"], timeout=300)
        if r.returncode != 0:
            return False
        import faster_whisper  # noqa: F401
        return True
    except Exception:                                     # noqa: BLE001
        return False


def decode_pcm16k(path: str):
    """ffmpeg 로 16k 모노 float32 PCM — faster-whisper 의 PyAV 디코더 이슈를 피한다."""
    import numpy as np
    r = subprocess.run([ffmpeg(), "-v", "quiet", "-i", path, "-vn", "-f", "f32le",
                        "-ac", "1", "-ar", "16000", "-"], capture_output=True, timeout=300)
    if not r.stdout:
        return np.zeros(0, dtype="<f4")
    return np.frombuffer(r.stdout, dtype="<f4").copy()


def transcribe(path: str, *, model: str = "", language: str = "", word_timestamps: bool = True) -> dict:
    """Whisper(무료·로컬 faster-whisper)로 받아쓰기. 모델은 REEL_WHISPER_MODEL 또는 기본 small.

    기본 small 인 이유(2026-12-21 실측, 같은 한국어 TTS 3문장):
      tiny 2.4초·오타 3곳('리스'·'폴더색'·'완성분') / base 5.8초·오타 2곳 / small 17초·오타 0곳.
    자막·헤드라인이 곧 화면 문구가 되므로 정확도 우선. 빠른 반복은 --whisper tiny.
    """
    if not os.path.exists(path):
        return {"ok": False, "error": f"파일 없음: {path}"}
    if not _ensure_whisper():
        return {"ok": False, "error": "faster-whisper 없음(설치 실패 또는 REEL_STUDIO_INSTALL=0)"}
    model = model or os.environ.get("REEL_WHISPER_MODEL", "small")
    audio = decode_pcm16k(path)
    if len(audio) < 1600:
        return {"ok": False, "error": "오디오가 너무 짧음"}
    try:
        from faster_whisper import WhisperModel
        m = WhisperModel(model, device="cpu", compute_type="int8")
        segs, info = m.transcribe(audio, language=language or None, word_timestamps=word_timestamps,
                                  vad_filter=True, condition_on_previous_text=False)
        out, words = [], []
        for s in segs:
            item = {"start": round(float(s.start), 2), "end": round(float(s.end), 2),
                    "text": str(s.text or "").strip()}
            if word_timestamps and getattr(s, "words", None):
                item["words"] = [{"start": round(float(w.start), 2), "end": round(float(w.end), 2),
                                  "w": str(w.word or "").strip()} for w in s.words]
                words.extend(item["words"])
            out.append(item)
        total = sum(max(0.1, x["end"] - x["start"]) for x in out)
        dur = len(audio) / 16000.0
        return {"ok": True, "model": model, "language": getattr(info, "language", ""),
                "language_probability": round(float(getattr(info, "language_probability", 0) or 0), 3),
                "seconds": round(dur, 2), "segments": out, "words": words,
                "text": " ".join(x["text"] for x in out).strip(),
                "speech_seconds": round(total, 2),
                "words_per_second": round(len(words) / max(0.1, dur), 2) if words else 0.0}
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}


# ─────────────────────────────────────────────────────────────────────────────
# 4. 스타일 문서 — 계산값을 '내 스타일 규칙'으로 (FreeHub 1순위 → Gemini → 규칙 폴백)
# ─────────────────────────────────────────────────────────────────────────────
GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite")


def _free_hub():
    """FreeHub 클라이언트(같은 scripts 폴더) — 없거나 깨져도 None 으로 조용히 폴백."""
    try:
        import free_hub_client as FH
        return FH
    except Exception:                                     # noqa: BLE001
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        try:
            import free_hub_client as FH
            return FH
        except Exception:                                 # noqa: BLE001
            return None

STYLE_SYSTEM = """너는 숏폼 영상 편집 디렉터다. 참고 릴스에서 잰 수치(컷 리듬·모션·색감·소리·받아쓴 말)를 보고,
'다음 영상도 같은 느낌으로 나오게 하는' 편집 스타일 규칙을 정리한다.
지어내지 않는다 — 수치로 확인되는 것만 쓴다. 출력은 JSON 하나:
{"summary": "두세 문장 요약", "rules": ["짧은 규칙 5~8개 (한국어, 각 40자 이내)"],
 "hooks": ["이 스타일로 만들 다음 영상의 후킹 문장 예시 3개"]}"""


def _style_prompt(metrics_summary: dict, transcript_text: str = "") -> str:
    return (f"측정값(JSON): {json.dumps(metrics_summary, ensure_ascii=False)[:3500]}\n\n"
            f"참고 릴스 받아쓴 말(일부): {transcript_text[:800] or '(없음)'}\n\n"
            "이 참고 릴스의 스타일 규칙 JSON 을 출력해라.")


def free_hub_style_notes(metrics_summary: dict, transcript_text: str = "", *, timeout: int = 45) -> dict:
    """FreeHub 1순위로 스타일 문서 문장을 다듬는다. 비설정·실패면 {} (다음 폴백)."""
    FH = _free_hub()
    if FH is None or not FH.enabled():
        return {}
    r = FH.chat_json(_style_prompt(metrics_summary, transcript_text), system=STYLE_SYSTEM,
                     max_tokens=700, temperature=0.5, timeout=timeout)
    if not r.get("ok"):
        return {}
    obj = r.get("data") or {}
    out = {"summary": str(obj.get("summary") or "").strip(),
           "rules": [str(x).strip() for x in (obj.get("rules") or []) if str(x).strip()][:10],
           "hooks": [str(x).strip() for x in (obj.get("hooks") or []) if str(x).strip()][:5],
           "model": FH.routed_label(r) or "freehub:auto",
           "routed_via": str(r.get("routed_via") or "")}
    return out if (out["rules"] or out["summary"]) else {}


def gemini_style_notes(metrics_summary: dict, transcript_text: str = "", *, timeout: int = 45) -> dict:
    """스타일 문서 문장 다듬기 — FreeHub 1순위 → Gemini 무료 등급 폴백. 둘 다 없으면 {} (규칙 폴백)."""
    if str(os.environ.get("REEL_NO_GEMINI", "0")) == "1":
        return {}
    fh = free_hub_style_notes(metrics_summary, transcript_text, timeout=timeout)
    if fh:
        return fh
    key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
           or os.environ.get("GEMINI_API_KEYS") or "").split(",")[0].strip()
    if not key:
        return {}
    prompt = _style_prompt(metrics_summary, transcript_text)
    body = {"systemInstruction": {"parts": [{"text": STYLE_SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.5, "maxOutputTokens": 700,
                                 "responseMimeType": "application/json"}}
    for model in GEMINI_MODELS:
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
               f"?key={key}")
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.load(r)
            parts = ((d.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
            txt = "".join(str(p.get("text") or "") for p in parts).strip()
            m = re.search(r"\{.*\}", txt, flags=re.S)
            if m:
                obj = json.loads(m.group(0))
                out = {"summary": str(obj.get("summary") or "").strip(),
                       "rules": [str(x).strip() for x in (obj.get("rules") or []) if str(x).strip()][:10],
                       "hooks": [str(x).strip() for x in (obj.get("hooks") or []) if str(x).strip()][:5],
                       "model": model}
                if out["rules"] or out["summary"]:
                    return out
        except Exception:                                 # noqa: BLE001
            continue
    return {}


def heuristic_rules(style: dict) -> list[str]:
    """계산값만으로 규칙 문장을 만든다 — Gemini 가 없을 때의 폴백."""
    r, m, c = (style.get("rhythm") or {}), (style.get("motion") or {}), (style.get("color") or {})
    cap, s = (style.get("caption") or {}), (style.get("sound") or {})
    rules: list[str] = []
    cps = _num(r.get("cuts_per_10s"), 0)
    avg = _num(r.get("avg_shot_seconds"), 3)
    if cps:
        rules.append(f"10초에 컷 {cps:.1f}번 — 평균 {avg:.1f}초마다 화면이 바뀐다.")
    rules.append(f"장면 전환은 {r.get('xfade_seconds')}초({' · '.join(r.get('transitions') or [])}).")
    rules.append(f"카메라 무빙 강도 ×{m.get('scale')} (켄번즈·펀치 인).")
    rules.append(f"색보정 대비 {c.get('contrast')} · 채도 {c.get('saturation')} · 감마 {c.get('gamma')} · 그레인 {c.get('grain')}.")
    if cap.get("bar"):
        rules.append("하단 강조색 띠 자막" + (" · 핵심 단어 강조" if cap.get("highlight") else "")
                     + (" · 등장 시 팝(pop)" if cap.get("pop") else ""))
    if s.get("sfx"):
        rules.append(f"장면 전환·자막 등장마다 '{s.get('sfx_kind')}' 효과음 {abs(_num(s.get('sfx_gain_db'), -13)):.0f}dB.")
    if s.get("bpm"):
        rules.append(f"배경음 템포 약 {s.get('bpm')} BPM.")
    return rules


def analyze_video(path: str, *, whisper: str = "skip") -> dict:
    """참고 영상 1개의 측정값."""
    p = probe(path)
    if not p.get("ok"):
        return {"file": os.path.basename(path), "ok": False, "error": p.get("error")}
    dur = float(p["duration"] or 0)
    cuts = cut_times(path, dur)
    fs = frame_stats(path, dur)
    au = audio_stats(path) if p.get("has_audio") else {"ok": False, "has_audio": False}
    out = {"file": os.path.basename(path), "ok": True, "duration": round(dur, 2),
           "size": [p.get("width"), p.get("height")], "fps": p.get("fps"),
           "has_audio": bool(p.get("has_audio")),
           "cuts": cuts.get("cuts", []), "shots": cuts.get("shots", 1),
           "cuts_per_10s": cuts.get("cuts_per_10s", 0.0),
           "avg_shot_seconds": cuts.get("avg_shot_seconds", round(dur, 2)),
           "flash_ratio": cuts.get("flash_ratio", 0.0),
           "frame": {k: v for k, v in (fs or {}).items() if k != "ok"},
           "audio": {k: v for k, v in (au or {}).items() if k != "ok"}}
    if whisper != "skip":
        tr = transcribe(path, model="" if whisper == "auto" else whisper)
        if tr.get("ok"):
            out["transcript"] = {
                "language": tr.get("language"), "text": tr.get("text", "")[:1500],
                "words_per_second": tr.get("words_per_second", 0),
                "segments": len(tr.get("segments") or []),
            }
    return out


def derive_style(metrics_list: list[dict], *, name: str = "custom", notes: dict | None = None,
                 base: dict | None = None) -> dict:
    """측정값 여러 개 → 스타일 규칙(style dict). 스타일이 없으면 템포로 프리셋 뼈대를 고른다."""
    ok = [m for m in metrics_list if m.get("ok")]
    if not ok:
        st = normalize_style(copy.deepcopy(base or PRESETS["cinema_calm"]))
        st["name"] = name
        return st
    n = float(len(ok))
    cps = sum(_num(m.get("cuts_per_10s"), 0) for m in ok) / n
    avg_shot = sum(_num(m.get("avg_shot_seconds"), 3) for m in ok) / n
    motion = sum(_num((m.get("frame") or {}).get("motion"), 0.02) for m in ok) / n
    bright = sum(_num((m.get("frame") or {}).get("brightness"), 0.35) for m in ok) / n
    contrast = sum(_num((m.get("frame") or {}).get("contrast"), 0.22) for m in ok) / n
    sat = sum(_num((m.get("frame") or {}).get("saturation"), 0.35) for m in ok) / n
    warm = sum(_num((m.get("frame") or {}).get("warmth"), 0.0) for m in ok) / n
    hits = sum(_num((m.get("audio") or {}).get("hits_per_10s"), 0) for m in ok) / n
    bpm = sum(_num((m.get("audio") or {}).get("bpm"), 0) for m in ok) / n
    wps = sum(_num((m.get("transcript") or {}).get("words_per_second"), 0) for m in ok) / n
    flash = sum(_num(m.get("flash_ratio"), 0) for m in ok) / n

    # 템포 — 평균 컷 길이와 10초당 컷 수
    if avg_shot <= 2.0 or cps >= 4.5:
        tempo = "fast"
    elif avg_shot <= 3.4 or cps >= 2.2:
        tempo = "medium"
    else:
        tempo = "slow"
    if tempo == "fast":
        rhythm = {"tempo": "fast", "xfade_seconds": 0.18,
                  "transitions": ["fade", "slideleft", "wipeleft", "circleopen"],
                  "fade_seconds": 0.20, "sfx_on_phrase": True}
    elif tempo == "medium":
        rhythm = {"tempo": "medium", "xfade_seconds": 0.35,
                  "transitions": ["fade", "smoothleft", "fadeblack", "smoothup"],
                  "fade_seconds": 0.30, "sfx_on_phrase": False}
    else:
        rhythm = {"tempo": "slow", "xfade_seconds": 0.5,
                  "transitions": ["fade", "smoothleft", "fadeblack", "smoothup"],
                  "fade_seconds": 0.42, "sfx_on_phrase": False}
    rhythm.update({"cuts_per_10s": round(cps, 2), "avg_shot_seconds": round(avg_shot, 2),
                   "flash_ratio": round(flash, 3)})

    motion_scale = round(_clamp(0.85 + (motion / 0.03) * 0.35, 0.8, 1.8), 2)
    color = {
        "contrast": round(_clamp(1.0 + (contrast - 0.20) * 0.5, 0.98, 1.20), 3),
        "saturation": round(_clamp(0.95 + (sat - 0.30) * 0.45, 0.95, 1.28), 3),
        "gamma": round(_clamp(0.96 + (bright - 0.30) * 0.08, 0.95, 1.03), 3),
        "grain": int(_clamp(5 + (1.0 - bright) * 2, 4, 8)),
        "vignette": "PI/4.3" if bright < 0.30 else ("PI/4.6" if bright < 0.5 else "PI/5.0"),
        "warmth": round(warm, 3),
    }
    fast_caption = tempo in ("fast",) or motion_scale >= 1.2
    caption = {
        "bar": bool(fast_caption or wps >= 2.2),
        "pop": bool(fast_caption),
        "highlight": True,
        "chunk_chars": 12 if fast_caption else 14,
        "scale": 1.0,
    }
    sfx_on = hits >= 1.2 and tempo != "slow"
    sound = {"sfx": bool(sfx_on), "sfx_kind": "pop" if fast_caption else "tick",
             "sfx_gain_db": -14.0 if fast_caption else -16.0,
             "hits_per_10s": round(hits, 2), "bpm": round(bpm, 1),
             "energy": "high" if tempo == "fast" else "low"}

    style = {
        "schema": 1, "name": name, "created_at": now_iso(),
        "preset": "custom",
        "from_refs": [{"file": m.get("file"), "duration": m.get("duration"),
                       "cuts": len(m.get("cuts") or []), "cuts_per_10s": m.get("cuts_per_10s"),
                       "avg_shot_seconds": m.get("avg_shot_seconds"),
                       "bpm": (m.get("audio") or {}).get("bpm"),
                       "hits_per_10s": (m.get("audio") or {}).get("hits_per_10s")} for m in ok],
        "rhythm": rhythm,
        "motion": {"scale": motion_scale},
        "color": color,
        "caption": caption,
        "sound": sound,
    }
    style = normalize_style(style)
    style["rules"] = heuristic_rules(style)
    style["summary"] = (f"{len(ok)}개 참고 릴스 분석 — 템포 {tempo}(10초당 컷 {cps:.1f}, 평균 컷 {avg_shot:.1f}초), "
                        f"무빙 ×{motion_scale}, 대비 {color['contrast']}·채도 {color['saturation']}, "
                        f"효과음 {'켬' if sfx_on else '끔'}"
                        + (f", 배경음 {bpm:.0f} BPM" if bpm else "") + ".")
    if notes:
        if notes.get("summary"):
            style["summary"] = notes["summary"]
        if notes.get("rules"):
            style["rules"] = notes["rules"]
        if notes.get("hooks"):
            style["hooks"] = notes["hooks"]
        style["notes_model"] = notes.get("model", "")
    return style


def normalize_style(style: dict | None) -> dict:
    """빠진 항목을 기본값으로 채우고 숫자를 안전 범위로 자른다 — cinema 가 항상 같은 모양을 읽게."""
    base = copy.deepcopy(DEFAULT_STYLE)
    if not isinstance(style, dict):
        return base
    out = copy.deepcopy(style)
    for sec in ("rhythm", "motion", "color", "caption", "sound"):
        if isinstance(out.get(sec), dict):
            merged = dict(base.get(sec) or {})
            merged.update(out[sec])
            out[sec] = merged
        else:
            out[sec] = copy.deepcopy(base.get(sec) or {})
    out.setdefault("schema", 1)
    out.setdefault("name", "custom")
    out["pattern"] = str(out.get("pattern") or "").strip().lower()
    out.setdefault("rules", [])
    out.setdefault("summary", "")
    r = out["rhythm"]
    r["xfade_seconds"] = round(_clamp(r.get("xfade_seconds"), 0.05, 1.0), 3)
    r["fade_seconds"] = round(_clamp(r.get("fade_seconds"), 0.05, 1.0), 3)
    tr = r.get("transitions")
    if not isinstance(tr, list) or not tr:
        tr = list(DEFAULT_STYLE["rhythm"]["transitions"])
    r["transitions"] = [str(x) for x in tr if str(x).strip()] or list(DEFAULT_STYLE["rhythm"]["transitions"])
    out["motion"]["scale"] = round(_clamp(out["motion"].get("scale"), 0.5, 2.2), 3)
    c = out["color"]
    c["contrast"] = round(_clamp(c.get("contrast"), 0.85, 1.4), 3)
    c["saturation"] = round(_clamp(c.get("saturation"), 0.7, 1.6), 3)
    c["gamma"] = round(_clamp(c.get("gamma"), 0.8, 1.25), 3)
    c["grain"] = int(_clamp(c.get("grain"), 0, 16))
    if not re.fullmatch(r"PI/\d+(\.\d+)?", str(c.get("vignette") or "")):
        c["vignette"] = DEFAULT_STYLE["color"]["vignette"]
    cap = out["caption"]
    cap["bar"] = bool(cap.get("bar"))
    cap["pop"] = bool(cap.get("pop"))
    cap["highlight"] = bool(cap.get("highlight"))
    cap["chunk_chars"] = int(_clamp(cap.get("chunk_chars"), 6, 22))
    cap["scale"] = round(_clamp(cap.get("scale"), 0.7, 1.3), 3)
    s = out["sound"]
    s["sfx"] = bool(s.get("sfx"))
    if s.get("sfx_kind") not in ("pop", "whoosh", "tick"):
        s["sfx_kind"] = "pop"
    s["sfx_gain_db"] = round(_clamp(s.get("sfx_gain_db"), -30.0, -3.0), 2)
    return out


def get_style(spec) -> dict | None:
    """style spec — dict · 프리셋 이름 · style.json 경로 · data/style-presets/<이름>.json."""
    if spec is None or spec == "":
        return None
    if isinstance(spec, dict):
        return normalize_style(spec)
    s = str(spec).strip()
    if os.path.isfile(s):
        return normalize_style(load(s, None))
    if s in PRESETS:
        st = normalize_style(copy.deepcopy(PRESETS[s]))
        st["preset"] = s
        return st
    p = os.path.join(PRESET_DIR, s if s.endswith(".json") else s + ".json")
    if os.path.isfile(p):
        return normalize_style(load(p, None))
    return None


def list_presets() -> list[dict]:
    out = []
    for k, v in PRESETS.items():
        out.append({"name": k, "label": v.get("label", ""), "tempo": v["rhythm"]["tempo"],
                    "xfade": v["rhythm"]["xfade_seconds"], "caption_bar": v["caption"]["bar"],
                    "pop": v["caption"]["pop"], "sfx": v["sound"]["sfx"],
                    "pattern": v.get("pattern", "")})
    if os.path.isdir(PRESET_DIR):
        for f in sorted(os.listdir(PRESET_DIR)):
            if f.endswith(".json"):
                d = load(os.path.join(PRESET_DIR, f), {})
                out.append({"name": f[:-5], "label": d.get("name", f), "file": os.path.join(PRESET_DIR, f)})
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 5. 작업실 분석 — 참고 릴스 → style.json + 스타일 문서 + 복붙용 프롬프트
# ─────────────────────────────────────────────────────────────────────────────
def style_doc_md(style: dict) -> str:
    r, m, c, cap, s = (style.get("rhythm") or {}), (style.get("motion") or {}), \
        (style.get("color") or {}), (style.get("caption") or {}), (style.get("sound") or {})
    lines = [
        f"# 내 스타일 규칙 — {style.get('name', 'custom')}",
        "",
        f"> {style.get('summary', '')}",
        "",
        "## 편집 규칙",
        *[f"- {x}" for x in (style.get("rules") or [])],
        "",
        "## 수치 (cinema 렌더가 그대로 읽는다)",
        f"- **컷 리듬**: {r.get('tempo')} · 10초당 컷 {r.get('cuts_per_10s', '-')} · 평균 컷 {r.get('avg_shot_seconds', '-')}초"
        f" · 전환 {r.get('xfade_seconds')}초 ({', '.join(r.get('transitions') or [])}) · 글자 페이드 {r.get('fade_seconds')}초",
        f"- **모션**: 카메라 무빙 ×{m.get('scale')}",
        f"- **색감**: 대비 {c.get('contrast')} · 채도 {c.get('saturation')} · 감마 {c.get('gamma')} · "
        f"그레인 {c.get('grain')} · 비네트 {c.get('vignette')}",
        f"- **자막**: 하단 띠 {'켬' if cap.get('bar') else '끔'} · 팝 {'켬' if cap.get('pop') else '끔'} · "
        f"핵심어 강조 {'켬' if cap.get('highlight') else '끔'} · 한 덩이 {cap.get('chunk_chars')}자",
        f"- **소리**: 효과음 {'켬' if s.get('sfx') else '끔'} ({s.get('sfx_kind')}, {s.get('sfx_gain_db')}dB) · "
        f"배경음 {s.get('bpm', '-')} BPM",
        f"- **배경 패턴**: {style.get('pattern') or 'minimal(그라데이션)'}",
    ]
    if style.get("hooks"):
        lines += ["", "## 이 스타일로 만들 후킹 예시", *[f"- {h}" for h in style["hooks"]]]
    refs = style.get("from_refs") or []
    if refs:
        lines += ["", "## 분석한 참고 릴스"]
        for x in refs:
            lines.append(f"- `{x.get('file')}` — {x.get('duration')}초 · 컷 {x.get('cuts')}개 "
                         f"(10초당 {x.get('cuts_per_10s')}) · 평균 컷 {x.get('avg_shot_seconds')}초"
                         + (f" · {x.get('bpm')} BPM" if x.get("bpm") else ""))
    lines.append("")
    return "\n".join(lines)


def build_prompts(ws_name: str = "릴스 공장") -> dict[str, str]:
    """릴스에서 말한 '무료 영상 작업실 자료집'의 세 프롬프트 — 우리 파이프라인 버전."""
    return {
        "prompt-설치.txt": (
            "우리 영상 작업실(0원)을 세팅해줘.\n"
            "- 분석·컷: ffmpeg / ffprobe\n"
            "- 화면·모션: scripts/cinema.py (Pillow 키네틱 타이포 + 켄번즈 + xfade)\n"
            "- 자막: faster-whisper (무료 로컬 Whisper, REEL_WHISPER_MODEL=tiny)\n"
            "- 목소리: edge-tts (scripts/cinema.py 내장)\n"
            "- 효과음·배경음: numpy 자체 합성(scripts/bgm_library.py, scripts/reel_style.py)\n"
            "설치 확인: python3 scripts/reel_style.py selftest\n"
        ),
        "prompt-스타일분석.txt": (
            f"'{ws_name}/스타일 참고' 폴더의 릴스 2~3개를 분석해서 내 스타일 규칙을 만들어줘.\n"
            "python3 scripts/reel_style.py analyze \"" + ws_name + "\"\n"
            "→ 컷 리듬(10초당 컷·평균 컷 길이), 모션 강도, 색감(대비·채도·감마), "
            "자막(하단 띠·팝·핵심어 강조), 소리(효과음 밀도·BPM)를 재서 style.json 과 스타일 문서.md 로 저장.\n"
        ),
        "prompt-릴스만들기.txt": (
            "이 녹음으로 우리 스타일 릴스를 만들어줘.\n"
            "python3 scripts/reel_studio.py render \"" + ws_name + "\" "
            "--audio \"" + ws_name + "/원본 영상/녹음.mp3\" --title \"제목\"\n"
            "→ Whisper 로 말을 받아써 장면을 나누고, style.json 의 컷·모션·색감·자막·효과음으로 "
            "완성본/ 에 mp4 를 만든다. 발행 전에 완성본을 사람이 확인한다.\n"
        ),
    }


def analyze_workspace(ws: str, *, refs: list[str] | None = None, name: str = "",
                      use_gemini: bool = True, whisper: str = "small",
                      save_preset: bool = True) -> dict:
    """작업실의 '스타일 참고' 폴더(또는 지정 refs)를 분석해 style.json·스타일 문서.md 를 만든다."""
    ws = os.path.abspath(ws)
    dirs = ws_dirs(ws)
    if not os.path.isdir(ws):
        init_workspace(ws)
        dirs = ws_dirs(ws)
    ref_paths = list(refs or []) or list_refs(ws)
    ref_paths = [os.path.abspath(p) for p in ref_paths if os.path.isfile(p)]
    if not ref_paths:
        return {"ok": False, "error": f"참고 릴스 없음 — '{WORKSPACE_LABELS['style']}' 폴더에 mp4 2~3개를 넣으세요"}
    metrics = []
    for p in ref_paths:
        metrics.append(analyze_video(p, whisper=whisper))
    okm = [m for m in metrics if m.get("ok")]
    if not okm:
        return {"ok": False, "error": "분석 성공 0건", "metrics": metrics}
    tr_text = " ".join(((m.get("transcript") or {}).get("text") or "") for m in okm).strip()
    summary_in = [{
        "file": m["file"], "duration": m["duration"], "cuts": len(m["cuts"]),
        "cuts_per_10s": m["cuts_per_10s"], "avg_shot_seconds": m["avg_shot_seconds"],
        "frame": m.get("frame"), "audio": m.get("audio"),
        "wps": (m.get("transcript") or {}).get("words_per_second"),
    } for m in okm]
    notes = gemini_style_notes(summary_in, tr_text) if use_gemini else {}
    styl = derive_style(okm, name=name or os.path.basename(ws), notes=notes)
    styl["style_file"] = STYLE_FILE
    save(os.path.join(ws, STYLE_FILE), styl)
    # 같은 규칙을 이름 있는 프리셋으로도 남긴다(다음 작업실에서 --style 로 바로 재사용).
    if name and save_preset:
        save(os.path.join(PRESET_DIR, re.sub(r"[^\w가-힣.-]+", "-", name) + ".json"), styl)
    with open(os.path.join(ws, STYLE_DOC), "w", encoding="utf-8") as f:
        f.write(style_doc_md(styl))
    for fn, txt in build_prompts(os.path.basename(ws)).items():
        with open(os.path.join(ws, fn), "w", encoding="utf-8") as f:
            f.write(txt)
    # 원본 측정값도 남긴다 — 나중에 왜 그렇게 나왔는지 되짚을 수 있게.
    save(os.path.join(ws, "참고 분석.json"), {"at": now_iso(), "metrics": metrics})
    return {"ok": True, "workspace": ws, "style": styl, "style_file": os.path.join(ws, STYLE_FILE),
            "doc": os.path.join(ws, STYLE_DOC), "refs": [os.path.basename(p) for p in ref_paths],
            "gemini": bool(notes), "metrics": metrics}


# ─────────────────────────────────────────────────────────────────────────────
# 6. 효과음 — '팩'·'휙'·'톡' 을 numpy 로 합성 (0원·저작권 0건)
# ─────────────────────────────────────────────────────────────────────────────
def synth_sfx(kind: str = "pop", *, sr: int = 44100) -> "object":
    """효과음 1개(모노 float32). pop: 짧게 터지는 '팩', whoosh: '휙', tick: '톡'."""
    import numpy as np
    rng = np.random.default_rng(711739)
    if kind == "whoosh":
        n = int(0.16 * sr)
        t = np.arange(n) / sr
        noise = rng.standard_normal(n).astype(np.float32)
        k = 24
        noise = np.convolve(noise, np.ones(k) / k, mode="same")
        noise = noise - np.convolve(noise, np.ones(240) / 240, mode="same")
        env = np.sin(np.pi * np.clip(t / 0.16, 0, 1)) ** 2
        return (noise * env * 0.9).astype(np.float32)
    if kind == "tick":
        n = int(0.035 * sr)
        t = np.arange(n) / sr
        return (np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 110) * 0.75).astype(np.float32)
    # pop — 880→170Hz 로 빠르게 떨어지는 사인 + 짧은 클릭
    n = int(0.09 * sr)
    t = np.arange(n) / sr
    freq = 170.0 + (880.0 - 170.0) * np.exp(-t * 30.0)
    phase = np.cumsum(2 * np.pi * freq / sr)
    body = np.sin(phase) * np.exp(-t * 36.0)
    click = rng.standard_normal(n) * np.exp(-t * 170.0) * 0.35
    x = body * 0.85 + click
    fade = int(0.004 * sr)
    x[-fade:] *= np.linspace(1, 0, fade)
    return x.astype(np.float32)


def add_sfx(in_wav: str, events: list[float], out_wav: str, *, kind: str = "pop",
            gain_db: float = -14.0, sr: int = 44100, min_gap: float = 0.18) -> dict:
    """기존 오디오(내레이션+음악 premix)에 효과음을 events 시각에 얹는다 — numpy 믹스."""
    import numpy as np
    import wave
    r = subprocess.run([ffmpeg(), "-v", "quiet", "-i", in_wav, "-f", "f32le", "-ac", "2",
                        "-ar", str(sr), "-"], capture_output=True, timeout=300)
    if not r.stdout:
        return {"ok": False, "error": "입력 오디오 디코드 실패"}
    pcm = np.frombuffer(r.stdout, dtype="<f4").reshape(-1, 2).copy()
    sfx = synth_sfx(kind, sr=sr) * float(10 ** (gain_db / 20.0))
    used: list[float] = []
    for t in sorted(float(x) for x in (events or [])):
        if t < 0 or (used and t - used[-1] < min_gap):
            continue
        i0 = int(round(t * sr))
        if i0 >= len(pcm):
            continue
        i1 = min(len(pcm), i0 + len(sfx))
        pcm[i0:i1, 0] += sfx[:i1 - i0]
        pcm[i0:i1, 1] += sfx[:i1 - i0]
        used.append(t)
    pcm = np.clip(pcm, -0.98, 0.98)
    p16 = (pcm * 32767.0).astype("<i2")
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(p16.tobytes())
    return {"ok": True, "path": out_wav, "events": len(used), "kind": kind, "gain_db": gain_db}


# ─────────────────────────────────────────────────────────────────────────────
# 7. 하단 자막 띠 — '통통 튀는 굵은 자막' (cinema.render_scene 이 겹쳐 그린다)
# ─────────────────────────────────────────────────────────────────────────────
def _split_caption_lines(draw, text: str, fnt, maxw: float, max_lines: int = 2) -> list[str]:
    """띠 자막은 1~2줄 — 어절 경계에서 자른다."""
    words = [w for w in re.sub(r"\s+", " ", str(text or "")).strip().split(" ") if w]
    if not words:
        return []
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = (cur + " " + w).strip()
        if not cur or draw.textlength(trial, font=fnt) <= maxw:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = [" ".join(lines[:max_lines - 1]), " ".join(lines[max_lines - 1:])]
    return lines


def pick_highlight(lines: list[str], *, max_chars: int = 14) -> tuple[int, str] | None:
    """강조할 핵심 토큰 하나 — 숫자·영문·가장 긴 토큰 순으로 고른다. (줄 번호, 토큰) 을 돌려준다."""
    raw = " ".join(lines).strip()
    if not raw:
        return None
    toks = raw.split(" ")
    if len(toks) == 1 and len(raw) <= 3:
        return None
    scored = []
    for i, tk in enumerate(toks):
        core = re.sub(r"[^\w가-힣]", "", tk)
        if not core:
            continue
        score = 0.0
        if re.search(r"\d", core):
            score += 4.0
        if re.search(r"[A-Za-z]{2,}", core):
            score += 2.5
        if 2 <= len(core) <= 8:
            score += 1.0 + len(core) * 0.1
        if i == 0:
            score += 0.4
        scored.append((score, i, tk))
    if not scored:
        return None
    _s, idx, tk = max(scored)
    for li, ln in enumerate(lines):
        if tk in ln.split(" "):
            return li, tk
    return None


def paint_caption_layer(ch: dict, text: str, style: dict | None = None, *,
                        size: tuple[int, int] = (1080, 1920), scale: float = 1.0,
                        opacity: float = 1.0):
    """하단 강조색 띠 위에 굵은 자막 — 핵심 단어는 반전 칩으로 강조. RGBA 전체 캔버스."""
    from PIL import Image, ImageDraw
    W, H = size
    th = ch.get("theme") or {}
    accent = hex_rgb(th.get("accent"), (230, 200, 160))
    accent_ink = hex_rgb(th.get("accent_ink"), (24, 18, 10))
    ink = hex_rgb(th.get("ink"), (250, 248, 244))
    head_font = str(th.get("font_head") or "NanumGothic-Bold")
    styl = normalize_style(style)
    cap = styl["caption"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    txt = re.sub(r"\s+", " ", str(text or "")).strip()
    if not txt:
        return img
    base_size = int(W * 0.060 * _num(cap.get("scale"), 1.0) * scale)
    fnt = font(head_font, base_size)
    draw = ImageDraw.Draw(img)
    m = int(W * 0.075)
    lines = _split_caption_lines(draw, txt, fnt, W - m * 2 - 64)
    if not lines:
        return img
    line_h = int(fnt.size * 1.22)
    pad_x, pad_y = int(W * 0.045), int(W * 0.028)
    tw = max(int(draw.textlength(ln, font=fnt)) for ln in lines)
    bw = tw + pad_x * 2
    bh = line_h * len(lines) + pad_y * 2
    cx = W / 2
    cy = int(H * 0.775)
    x0, y0 = int(cx - bw / 2), int(cy - bh / 2)
    x1, y1 = x0 + bw, y0 + bh
    # 띠(라운드) — 반투명도 opacity 로 팝 레이어 페이드를 살짝 줄 수 있다.
    a = int(255 * max(0.0, min(1.0, opacity)))
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    # 그림자
    bd.rounded_rectangle([x0 + 6, y0 + 8, x1 + 6, y1 + 8], radius=int(bh * 0.22),
                         fill=(0, 0, 0, int(a * 0.45)))
    bd.rounded_rectangle([x0, y0, x1, y1], radius=int(bh * 0.22), fill=accent + (a,))
    img.alpha_composite(band)
    draw = ImageDraw.Draw(img)
    # 강조 토큰 — 한 줄에서만 고르고, 그 토큰에만 반전 칩.
    hl = pick_highlight(lines) if cap.get("highlight") else None
    hl_line, hl_tok = (hl[0], hl[1]) if hl else (None, None)
    y = y0 + pad_y
    for li, ln in enumerate(lines):
        lw = draw.textlength(ln, font=fnt)
        x = cx - lw / 2
        ty = y + line_h / 2
        if hl_line == li and hl_tok:
            toks = ln.split(" ")
            # 강조 전/강조/후 3토막으로 나눠 그린다.
            before = " ".join(toks[:toks.index(hl_tok)])
            after = " ".join(toks[toks.index(hl_tok) + 1:])
            draw.text((x, ty), before, font=fnt, fill=accent_ink + (a,), anchor="lm")
            wb = draw.textlength(before + (" " if before else ""), font=fnt)
            tw_hl = draw.textlength(hl_tok, font=fnt)
            chip_x0 = x + wb - 6
            chip_pad = int(fnt.size * 0.18)
            draw.rounded_rectangle([chip_x0, ty - fnt.size * 0.62, chip_x0 + tw_hl + chip_pad * 2,
                                    ty + fnt.size * 0.62], radius=int(fnt.size * 0.28),
                                   fill=accent_ink + (a,))
            draw.text((chip_x0 + chip_pad, ty - 2), hl_tok, font=fnt, fill=accent + (a,), anchor="lm")
            draw.text((chip_x0 + tw_hl + chip_pad * 2 + 6, ty), after, font=fnt,
                      fill=accent_ink + (a,), anchor="lm")
        else:
            draw.text((x, ty), ln, font=fnt, fill=accent_ink + (a,), anchor="lm")
        y += line_h
    return img


# ─────────────────────────────────────────────────────────────────────────────
# 8. 자체 시험 — 합성 참고 영상(빠른 컷 + 타격음)으로 분석→스타일→적용까지 확인
# ─────────────────────────────────────────────────────────────────────────────
def make_synthetic_ref(out: str, *, seconds: float = 8.0, cuts: tuple[float, ...] = (1.6, 3.2, 4.8, 6.4),
                       size: str = "540x960", fps: int = 30) -> str:
    """빠른 컷 + '팩' 효과음이 들어간 참고 영상 1개를 ffmpeg 로 합성(테스트용)."""
    import wave
    tmp = tempfile.mkdtemp(prefix="rs_ref_")
    colors = ["0x0b0b12", "0xffd34d", "0x15151f", "0x7ce8b0", "0x1b1b26"]
    bounds = [0.0, *cuts, seconds]
    segs = []
    for i in range(len(bounds) - 1):
        d = max(0.2, bounds[i + 1] - bounds[i])
        p = os.path.join(tmp, f"s{i}.mp4")
        r = run([ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i",
                 f"color=c={colors[i % len(colors)]}:s={size}:r={fps}:d={d:.2f}",
                 "-vf", "drawbox=x=40:y=500:w=460:h=180:color=white@0.9:t=fill,"
                        "drawtext=text='FAST CUT':fontcolor=black:fontsize=48:x=90:y=560",
                 "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", p])
        if r.returncode != 0:
            # drawtext 가 없는 ffmpeg 빌드면 글자 없이
            run([ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i",
                 f"color=c={colors[i % len(colors)]}:s={size}:r={fps}:d={d:.2f}",
                 "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", p])
        segs.append(p)
    lst = os.path.join(tmp, "l.txt")
    with open(lst, "w") as f:
        for s in segs:
            f.write(f"file '{s}'\n")
    silent = os.path.join(tmp, "v.mp4")
    run([ffmpeg(), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent])
    # 소리 — 128 BPM 박자 위에 컷마다 '팩'(합성) 을 얹는다
    import numpy as np
    sr = 44100
    n = int(seconds * sr)
    x = np.zeros(n, dtype=np.float32)
    t = np.arange(n) / sr
    beat = 60.0 / 128.0
    for k in range(int(seconds / beat)):
        i0 = int(k * beat * sr)
        i1 = min(n, i0 + int(0.12 * sr))
        tt = np.arange(i1 - i0) / sr
        x[i0:i1] += 0.25 * np.sin(2 * np.pi * 110 * tt) * np.exp(-tt * 30)
    pop = synth_sfx("pop")
    for c in cuts:
        i0 = int(c * sr)
        i1 = min(n, i0 + len(pop))
        x[i0:i1] += 0.7 * pop[:i1 - i0]
    wav = os.path.join(tmp, "a.wav")
    p16 = np.clip(np.stack([x, x], axis=1), -0.98, 0.98) * 32767
    with wave.open(wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes(p16.astype("<i2").tobytes())
    r = run([ffmpeg(), "-y", "-v", "error", "-i", silent, "-i", wav, "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", f"{seconds:.2f}", out])
    if r.returncode != 0:
        return ""
    return out


def selftest() -> int:
    """합성 참고 영상 → 분석 → 스타일 도출 → 렌더 적용(자막 띠·효과음) 까지 한 번에 확인."""
    ws = tempfile.mkdtemp(prefix="reelstyle_selftest_")
    res = init_workspace(ws, name="selftest")
    dirs = res["dirs"]
    ref = os.path.join(dirs["style"], "ref_fast.mp4")
    if not make_synthetic_ref(ref):
        print(json.dumps({"ok": False, "stage": "synthetic_ref"}, ensure_ascii=False))
        return 1
    out = analyze_workspace(ws, name="selftest", use_gemini=False, whisper="skip", save_preset=False)
    if not out.get("ok"):
        print(json.dumps({"ok": False, "stage": "analyze", "detail": out}, ensure_ascii=False))
        return 1
    st = out["style"]
    checks = {
        "folders": all(os.path.isdir(dirs[k]) for k in ("source", "style", "output")),
        "folders_ko": all(os.path.isdir(os.path.join(ws, v)) for v in WORKSPACE_LABELS.values()),
        "style_file": os.path.exists(os.path.join(ws, STYLE_FILE)),
        "doc": os.path.exists(os.path.join(ws, STYLE_DOC)),
        "fast_tempo": st["rhythm"]["tempo"] == "fast",
        "sfx_on": st["sound"]["sfx"] is True,
        "caption_bar": st["caption"]["bar"] is True,
        "pop": st["caption"]["pop"] is True,
    }
    # 자막 레이어에 픽셀이 실제로 그려지는지
    ch = {"theme": {"accent": "#ffd34d", "accent_ink": "#141414", "ink": "#ffffff",
                    "font_head": "NanumGothic-Bold"}}
    cap = paint_caption_layer(ch, "구글 툴로 10초 만에 끝내는 법", st)
    import numpy as np
    cap_ink = float((np.asarray(cap)[..., 3] > 20).mean())
    checks["caption_ink"] = cap_ink > 0.01
    # 효과음 믹스 — 실제로 진폭이 커지는지
    tmp = tempfile.mkdtemp(prefix="rs_sfx_")
    base = os.path.join(tmp, "base.wav")
    import wave
    sr = 44100
    with wave.open(base, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(np.zeros(sr * 2 * 2, dtype="<i2").tobytes())
    sfx_out = os.path.join(tmp, "sfx.wav")
    sf = add_sfx(base, [0.2, 0.6], sfx_out, kind=st["sound"]["sfx_kind"],
                 gain_db=st["sound"]["sfx_gain_db"])
    checks["sfx_mix"] = bool(sf.get("ok")) and sf.get("events") == 2 and os.path.getsize(sfx_out) > 1000
    print(json.dumps({"ok": all(checks.values()), "checks": checks, "workspace": ws,
                      "style": {k: st[k] for k in ("name", "rhythm", "motion", "color", "caption", "sound")}},
                     ensure_ascii=False, indent=1))
    return 0 if all(checks.values()) else 1


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="릴스 스타일 스튜디오 — 참고 릴스 → 내 스타일 규칙")
    sub = ap.add_subparsers(dest="cmd")
    p_init = sub.add_parser("init", help="세 칸 작업실(원본 영상/스타일 참고/완성본) 만들기")
    p_init.add_argument("workspace")
    p_init.add_argument("--name", default="")
    p_an = sub.add_parser("analyze", help="스타일 참고 폴더 분석 → style.json · 스타일 문서.md")
    p_an.add_argument("workspace")
    p_an.add_argument("--ref", action="append", default=[], help="참고 영상 경로(여러 번)")
    p_an.add_argument("--name", default="", help="프리셋 이름으로도 저장")
    p_an.add_argument("--no-gemini", action="store_true")
    p_an.add_argument("--whisper", default="small", help="small(기본·정확)·base·tiny(빠름)·medium·skip")
    sub.add_parser("presets", help="내장 프리셋 목록")
    sub.add_parser("selftest", help="합성 참고 영상으로 전체 자체 시험")
    a = ap.parse_args(argv)

    if a.cmd == "init":
        out = init_workspace(a.workspace, name=a.name)
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "analyze":
        out = analyze_workspace(a.workspace, refs=a.ref, name=a.name,
                                use_gemini=(not a.no_gemini), whisper=a.whisper)
        brief = {k: out.get(k) for k in ("ok", "error", "style_file", "doc", "refs", "gemini")}
        if out.get("style"):
            brief["style"] = {k: out["style"][k] for k in ("name", "rhythm", "motion", "color", "caption", "sound", "rules")}
        print(json.dumps(brief, ensure_ascii=False, indent=1))
        return 0 if out.get("ok") else 1
    if a.cmd == "presets":
        print(json.dumps(list_presets(), ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "selftest":
        return selftest()
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
