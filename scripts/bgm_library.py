#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""분위기 맞춤 BGM 라이브러리 — 100% 자체 합성(저작권 0건 · 비용 0원) + 자동 믹싱·덕킹 + 무음 차단 게이트.

왜 만들었나 (2026-12-16 대표 지시 #42595)
  "분위기 맞는 노래라도 나오면 좋겠다"
  기존 숏폼(social_dispatch.build_short)은 196Hz·293Hz 사인 두 개를 이어 붙인 '앰비언트 톤'만
  깔았다. 정보가 아니라 신호음에 가까워 영상의 분위기를 만들지 못했다.

무엇을 하나
  ① 분위기별 BGM 4종을 numpy 로 100% 자체 합성한다(외부 음원·샘플 0 → 저작권 문제 0건).
       finance_calm         차분한 재테크·경제 정보 — 로파이 피아노
       life_bright          밝은 생활 꿀팁        — 경쾌한 어쿠스틱
       motivation_emotional 동기부여·명언         — 감성 스트링·피아노
       calm_pad             집중·힐링·밤           — 부드러운 신스 패드
     합성 결과는 assets/bgm/{mood}.mp3 (60초, -14 LUFS) 로 저장해 라이브러리로 쓴다.
  ② 주제/카테고리 문장에서 키워드로 분위기를 자동 선택한다(pick_mood).
  ③ 내레이션이 있으면 sidechaincompress 로 BGM 을 덕킹(말할 때 음악이 내려간다)하고,
     loudnorm 2패스로 -14 LUFS(유튜브 기준)에 맞춘다.
  ④ audio_gate() — 오디오 스트림·통합 음량(-14 LUFS)·silencedetect 무음 구간을 수치로 검사해
     무음 영상·너무 작은 영상을 발행 품질 게이트에서 막는다.

사용
    python3 scripts/bgm_library.py --build        # 4종 합성 → assets/bgm/ 저장
    python3 scripts/bgm_library.py --status       # 라이브러리 목록·음량
    python3 scripts/bgm_library.py --check x.mp4  # 음량·무음 게이트 검사
"""
from __future__ import annotations

import argparse
import hashlib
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
LIB_DIR = os.path.join(ROOT, "assets", "bgm")
INDEX = os.path.join(LIB_DIR, "index.json")
SR = 44100
LIB_SECONDS = 60.0
SILENCE_DB = -45.0          # silencedetect 기준 (이 아래로 떨어지면 무음)
KST = timezone(timedelta(hours=9))


# ─────────────────────────────────────────────────────────────────────────────
# 0. 분위기 정의 — 라벨·설명·자동 선택 키워드·기존 채널 스타일 별칭
# ─────────────────────────────────────────────────────────────────────────────
MOODS: dict[str, dict] = {
    "finance_calm": {
        "label": "차분한 재테크·경제 정보 — 로파이 피아노",
        "bpm": 74.0,
        "description": "따뜻한 로파이 피아노·플럭 아르페지오·서브베이스·옅은 바이닐 노이즈. "
                       "돈·구독료·가계부·절약 같은 정보성 숏폼.",
        "keywords": ["재테크", "경제", "구독료", "구독", "고정비", "가계부", "저축", "절약", "돈",
                     "금융", "투자", "세금", "연금", "대출", "월급", "수익", "계산기", "할부",
                     "카드값", "명세서", "지출", "budget", "money", "finance", "subscription",
                     "saving", "savings", "salary", "tax", "invest", "expense"],
        "style_aliases": ["lofi_piano"],
    },
    "life_bright": {
        "label": "밝은 생활 꿀팁 — 경쾌한 어쿠스틱",
        "bpm": 104.0,
        "description": "어쿠스틱 스트럼·핑거픽 아르페지오·가벼운 셰이커와 킥. "
                       "생활 꿀팁·리뷰·장보기·요리·정리·직구 숏폼.",
        "keywords": ["생활", "꿀팁", "요리", "청소", "정리", "빨래", "장보기", "마트", "할인",
                     "알뜰", "리뷰", "직구", "쇼핑", "제품", "커피", "건강", "루틴", "주방",
                     "살림", "레시피", "tip", "tips", "life", "home", "kitchen", "shopping",
                     "deal", "daily", "recipe"],
        "style_aliases": [],
    },
    "motivation_emotional": {
        "label": "동기부여·명언 — 감성 스트링·피아노",
        "bpm": 66.0,
        "description": "스웰하는 스트링 패드·피아노 멜로디·깊은 베이스. "
                       "동기부여·명언·마음·책·철학·자기계발 숏폼.",
        "keywords": ["동기부여", "명언", "마음", "철학", "자기계발", "성공", "인생", "위로",
                     "명저", "책", "인간관계", "부자", "성장", "공부", "무기력", "습관",
                     "motivation", "quote", "mindset", "mind", "book", "success", "habit"],
        "style_aliases": ["warm_calm"],
    },
    "calm_pad": {
        "label": "집중·힐링·밤 — 부드러운 신스 패드",
        "bpm": 58.0,
        "description": "느리게 숨 쉬는 신스 패드·벨·옅은 공기 소리. 수면·명상·집중·힐링 영상.",
        "keywords": ["수면", "명상", "힐링", "새벽", "집중", "앰비언트", "음악", "잠",
                     "sleep", "relax", "focus", "ambient", "night", "rain", "meditation"],
        "style_aliases": ["ambient_night", "soft_focus"],
    },
}

STYLE_TO_MOOD = {alias: mood for mood, meta in MOODS.items() for alias in meta["style_aliases"]}
STYLE_TO_MOOD.update({mood: mood for mood in MOODS})


def now() -> datetime:
    return datetime.now(KST)


def mood_for_style(style: str, default: str = "finance_calm") -> str:
    """채널 설정의 기존 오디오 스타일(lofi_piano·ambient_night…) → 라이브러리 분위기."""
    return STYLE_TO_MOOD.get(str(style or "").strip(), default)


def pick_mood(text: str = "", category: str = "", default: str = "finance_calm") -> str:
    """주제·카테고리 문장에서 분위기를 자동 선택한다 — 주제가 채널 스타일보다 우선.

    키워드 점수(긴 키워드일수록 높게)를 합산하고, 하나도 안 걸리면 default(채널 스타일)로 내려간다.
    """
    if default not in MOODS:
        default = "finance_calm"
    hay = f"{text or ''} {category or ''}".lower()
    cat = str(category or "").strip().lower()
    scores: dict[str, int] = {}
    for m, meta in MOODS.items():
        s = 0
        for kw in meta["keywords"]:
            k = kw.lower()
            n = hay.count(k)
            if n:
                s += len(k) * min(n, 3)
        if cat and (cat == m or cat == str(meta.get("label") or "").lower()):
            s += 100
        scores[m] = s
    best = max(MOODS.keys(), key=lambda m: (scores[m], 1 if m == default else 0))
    return best if scores[best] > 0 else default


# ─────────────────────────────────────────────────────────────────────────────
# 1. 도구
# ─────────────────────────────────────────────────────────────────────────────
def _ffmpeg() -> str:
    for c in (shutil.which("ffmpeg"), "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if c and os.path.exists(c):
            return c
    return "ffmpeg"


def _ffprobe() -> str:
    for c in (shutil.which("ffprobe"), "/usr/local/bin/ffprobe", "/usr/bin/ffprobe"):
        if c and os.path.exists(c):
            return c
    return "ffprobe"


def _run(cmd: list[str], *, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _save_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _load_json(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def write_wav(path: str, stereo, sr: int = SR) -> str:
    import numpy as np
    pcm = np.clip(np.asarray(stereo) * 32767.0, -32768, 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(pcm.shape[1] if pcm.ndim > 1 else 1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


# ─────────────────────────────────────────────────────────────────────────────
# 2. 악기 합성 — 전부 가산합성(외부 샘플 0)
# ─────────────────────────────────────────────────────────────────────────────
def _hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def _add(buf, start_s: float, note, sr: int = SR) -> None:
    if note is None or not len(note):
        return
    i0 = int(round(start_s * sr))
    if i0 < 0:
        note = note[-i0:]
        i0 = 0
    i1 = min(len(buf), i0 + len(note))
    if i1 > i0:
        buf[i0:i1] += note[: i1 - i0]


def _piano(midi: float, dur: float, amp: float = 1.0, sr: int = SR, seed: int = 0):
    import numpy as np
    n = max(1, int(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    f = _hz(midi)
    out = np.zeros(n)
    for k, (mul, a, dec) in enumerate(((1.0, 1.00, 2.6), (2.0, 0.42, 3.9), (3.0, 0.18, 5.6),
                                        (4.0, 0.08, 7.5), (5.01, 0.04, 9.5))):
        out += a * np.exp(-t * dec) * np.sin(2 * np.pi * f * mul * t + 0.37 * k * (1 + seed % 3))
    att = max(1, int(0.006 * sr))
    out[:att] *= np.linspace(0.0, 1.0, att) ** 0.7
    rel = max(1, int(min(0.2, dur * 0.35) * sr))
    out[-rel:] *= np.linspace(1.0, 0.0, rel)
    return amp * out


def _pluck(midi: float, dur: float, amp: float = 1.0, sr: int = SR,
           decay: float = 5.0, bright: float = 1.0):
    import numpy as np
    n = max(1, int(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    f = _hz(midi)
    out = np.zeros(n)
    for h in range(1, 8):
        out += (bright ** (h - 1)) * (1.0 / h ** 1.25) * np.exp(-t * decay * (1 + 0.16 * h)) \
            * np.sin(2 * np.pi * f * h * t)
    att = max(1, int(0.003 * sr))
    out[:att] *= np.linspace(0.0, 1.0, att)
    rel = max(1, int(min(0.06, dur * 0.25) * sr))
    out[-rel:] *= np.linspace(1.0, 0.0, rel)
    return amp * out


def _strings(midi: float, dur: float, amp: float = 1.0, sr: int = SR,
             attack: float = 0.55, release: float = 0.7, phase: float = 0.0):
    import numpy as np
    n = max(1, int(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    f = _hz(midi)
    out = np.zeros(n)
    for i, det in enumerate((0.996, 1.0, 1.004)):
        out += 0.5 * np.sin(2 * np.pi * f * det * t + phase + i * 1.3)
    out += 0.28 * np.sin(2 * np.pi * f * 2 * t + phase * 0.5)
    out += 0.12 * np.sin(2 * np.pi * f * 3 * t)
    env = np.ones(n)
    a = max(1, int(min(attack, dur * 0.55) * sr))
    env[:a] = np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    r = max(1, int(min(release, dur * 0.45) * sr))
    env[-r:] *= np.cos(np.linspace(0, np.pi / 2, r)) ** 2
    return amp * out * env


def _bass(midi: float, dur: float, amp: float = 1.0, sr: int = SR):
    import numpy as np
    n = max(1, int(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    f = _hz(midi)
    out = np.sin(2 * np.pi * f * t) + 0.22 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t * 2.2)
    env = np.ones(n)
    a = max(1, int(0.02 * sr))
    r = max(1, int(min(0.12, dur * 0.4) * sr))
    env[:a] = np.linspace(0, 1, a)
    env[-r:] *= np.linspace(1, 0, r)
    return amp * out * env


def _bell(midi: float, dur: float = 2.4, amp: float = 0.1, sr: int = SR):
    import numpy as np
    n = max(1, int(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    f = _hz(midi)
    out = (np.sin(2 * np.pi * f * t) + 0.32 * np.sin(2 * np.pi * f * 2.76 * t)
           + 0.12 * np.sin(2 * np.pi * f * 5.4 * t))
    att = max(1, int(0.004 * sr))
    out[:att] *= np.linspace(0, 1, att)
    return amp * np.exp(-t * 1.7) * out


def _kick(amp: float = 1.0, sr: int = SR, f0: float = 95.0, f1: float = 46.0, dur: float = 0.22):
    import numpy as np
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float64) / sr
    f = f1 + (f0 - f1) * np.exp(-t * 26.0)
    ph = 2 * np.pi * np.cumsum(f) / sr
    return amp * np.exp(-t * 15.0) * np.sin(ph)


def _shaker(amp: float = 1.0, sr: int = SR, seed: int = 1, dur: float = 0.09):
    import numpy as np
    rng = np.random.default_rng(seed)
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float64) / sr
    x = np.diff(rng.normal(0, 1, n), prepend=0.0)
    env = np.exp(-t * 42.0)
    a = max(1, int(0.004 * sr))
    env[:a] *= np.linspace(0, 1, a)
    return amp * x * env


def _snap(amp: float = 1.0, sr: int = SR, seed: int = 2, dur: float = 0.12):
    import numpy as np
    rng = np.random.default_rng(seed)
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float64) / sr
    x = np.diff(rng.normal(0, 1, n), prepend=0.0)
    return amp * x * np.exp(-t * 55.0)


def _lowpass(x, sr: int, cut: float):
    import numpy as np
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / sr)
    H = 1.0 / np.sqrt(1.0 + (f / max(20.0, cut)) ** 2)
    return np.fft.irfft(X * H, n)


def _reverb(x, sr: int, tau: float = 1.8, wet: float = 0.22, seed: int = 1):
    """합성 임펄스 응답(지수 감쇠 노이즈)으로 공간감을 만든다."""
    import numpy as np
    rng = np.random.default_rng(seed)
    ir_len = int(sr * min(3.2, tau * 1.7))
    t = np.arange(ir_len) / sr
    ir = rng.normal(0, 1, ir_len) * np.exp(-t / max(0.05, tau))
    ir[: int(0.01 * sr)] *= np.linspace(0, 1, int(0.01 * sr))
    ir /= max(1e-9, np.sqrt(np.sum(ir ** 2)))
    n = len(x) + ir_len - 1
    nfft = 1 << (n - 1).bit_length()
    wet_sig = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[: len(x)]
    return (1.0 - wet) * x + wet * wet_sig


def _stereo(mix, sr: int, *, wet: float = 0.22, seed: int = 7):
    """좌우에 다른 리버브·9ms 지연(Haas)으로 폭을 준다."""
    import numpy as np
    left = _reverb(mix, sr, tau=1.7, wet=wet, seed=seed)
    right = np.roll(_reverb(mix, sr, tau=2.0, wet=wet, seed=seed + 17), int(0.009 * sr))
    return np.stack([left, right], axis=1)


def _finish(mix, sr: int, *, wet: float = 0.24, seed: int = 7,
            fade_in: float = 0.35, fade_out: float = 0.7, peak: float = 0.82):
    """DC 제거 → 스테레오 → 페이드 → 소프트 리미터. (최종 -14 LUFS 는 master() 가 잡는다)"""
    import numpy as np
    mix = mix - float(np.mean(mix))
    st = _stereo(mix, sr, wet=wet, seed=seed)
    n = len(st)
    fi, fo = int(fade_in * sr), int(fade_out * sr)
    if fi + fo < n:
        st[:fi] *= np.linspace(0, 1, fi)[:, None] ** 1.2
        st[-fo:] *= np.linspace(1, 0, fo)[:, None] ** 1.2
    peak_now = float(np.max(np.abs(st))) or 1.0
    st = np.tanh(st / peak_now * 1.25) / math.tanh(1.25)
    st *= peak
    return st.astype(np.float32)


# ─────────────────────────────────────────────────────────────────────────────
# 3. 분위기별 곡 — 4종
# ─────────────────────────────────────────────────────────────────────────────
def _gen_finance_calm(seconds: float, sr: int = SR, seed: int = 711739):
    """① 차분한 재테크·경제 — 로파이 피아노 (Fmaj7–Em7–Dm7–Cmaj7, 74 BPM)."""
    import numpy as np
    beat = 60.0 / 74.0
    bar = beat * 4.0
    prog = [
        {"bass": 41, "chord": [53, 57, 60, 64]},     # Fmaj7
        {"bass": 40, "chord": [52, 55, 59, 62]},     # Em7
        {"bass": 38, "chord": [50, 53, 57, 60]},     # Dm7
        {"bass": 36, "chord": [48, 52, 55, 59]},     # Cmaj7
    ]
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    piano = np.zeros(n)
    pluck = np.zeros(n)
    bass = np.zeros(n)
    drums = np.zeros(n)
    bells = np.zeros(n)
    bars = int(math.ceil(seconds / bar)) + 1
    for b in range(bars):
        t0 = b * bar
        if t0 >= seconds:
            break
        ch = prog[b % len(prog)]
        for j, m in enumerate(ch["chord"]):          # 피아노 코드 — 살짝 굴려 친다
            _add(piano, t0 + j * 0.045, _piano(m, bar * 1.15, amp=0.18, sr=sr, seed=b + j))
        pat = [0, 1, 2, 3, 2, 1, 2, 3]               # 플럭 아르페지오(8분음표)
        for k in range(8):
            if k % 2 == 1 and b % 2 == 1:            # 한 마디 걸러 숨을 준다
                continue
            m = ch["chord"][pat[k]] + 12
            _add(pluck, t0 + k * beat * 0.5,
                 _pluck(m, beat * 1.6, amp=0.135, sr=sr, decay=4.6, bright=0.86))
        _add(bass, t0, _bass(ch["bass"], bar * 0.96, amp=0.10, sr=sr))
        _add(bass, t0 + beat * 2.0, _bass(ch["bass"], beat * 1.8, amp=0.05, sr=sr))
        _add(drums, t0, _kick(amp=0.07, sr=sr))
        _add(drums, t0 + beat * 2.0, _kick(amp=0.05, sr=sr))
        for k in range(1, 8, 2):
            _add(drums, t0 + k * beat * 0.5, _shaker(amp=0.022, sr=sr, seed=b * 8 + k))
        if b % 2 == 0:                               # 두 마디에 한 번 높은 벨
            m = ch["chord"][(b // 2) % len(ch["chord"])] + 24
            _add(bells, t0 + beat * 1.5, _bell(m, 3.2, amp=0.07, sr=sr))
    # 바이닐 노이즈 — 아주 옅은 판 잡음 + 간헐적 틱
    noise = rng.normal(0, 1, n)
    crackle = _lowpass(noise, sr, 780) * 2.2
    ticks = np.zeros(n)
    for _ in range(max(4, int(seconds * 1.4))):
        i = int(rng.uniform(0, max(1, n - 400)))
        ln = int(rng.uniform(0.002, 0.006) * sr)
        ticks[i:i + ln] += rng.normal(0, 1, min(ln, n - i)) * rng.uniform(0.05, 0.16)
    mix = (_lowpass(piano, sr, 3600) + _lowpass(pluck, sr, 4800) + _lowpass(bass, sr, 170)
           + _lowpass(drums, sr, 5200) + bells + crackle * 0.012 + ticks * 0.25)
    return _finish(mix, sr, wet=0.26, seed=seed + 1)


def _gen_life_bright(seconds: float, sr: int = SR, seed: int = 711739):
    """② 밝은 생활 꿀팁 — 경쾌한 어쿠스틱 (C–G–Am–F, 104 BPM)."""
    import numpy as np
    beat = 60.0 / 104.0
    bar = beat * 4.0
    prog = [
        {"bass": 48, "chord": [60, 64, 67, 72]},     # C
        {"bass": 43, "chord": [59, 62, 67, 71]},     # G
        {"bass": 45, "chord": [57, 60, 64, 69]},     # Am
        {"bass": 41, "chord": [57, 60, 65, 69]},     # F
    ]
    n = int(seconds * sr)
    strum = np.zeros(n)
    pluck = np.zeros(n)
    bass = np.zeros(n)
    drums = np.zeros(n)
    bells = np.zeros(n)
    bars = int(math.ceil(seconds / bar)) + 1
    for b in range(bars):
        t0 = b * bar
        if t0 >= seconds:
            break
        ch = prog[b % len(prog)]
        for beat_idx in (0, 2):                      # 1·3박 스트럼
            tt = t0 + beat_idx * beat
            for j, m in enumerate(ch["chord"]):
                _add(strum, tt + j * 0.012,
                     _pluck(m, beat * 1.4, amp=0.10, sr=sr, decay=6.0, bright=0.8))
        pat = [0, 2, 1, 3, 2, 1, 3, 2]               # 핑거픽 아르페지오
        for k in range(8):
            m = ch["chord"][pat[k]] + 12
            _add(pluck, t0 + k * beat * 0.5,
                 _pluck(m, beat * 0.9, amp=0.065, sr=sr, decay=8.0, bright=0.75))
        _add(bass, t0, _pluck(ch["bass"] - 12, beat * 1.5, amp=0.14, sr=sr, decay=4.0, bright=0.45))
        _add(bass, t0 + beat * 2.0,
             _pluck(ch["bass"] - 12, beat * 1.4, amp=0.11, sr=sr, decay=4.0, bright=0.45))
        _add(bass, t0 + beat * 3.5,
             _pluck(ch["bass"] - 5, beat * 0.5, amp=0.05, sr=sr, decay=5.0, bright=0.4))
        _add(drums, t0, _kick(amp=0.09, sr=sr, f0=110, f1=55, dur=0.16))
        _add(drums, t0 + beat * 2.0, _kick(amp=0.08, sr=sr, f0=110, f1=55, dur=0.16))
        for k in range(8):
            _add(drums, t0 + k * beat * 0.5,
                 _shaker(amp=0.035 if k % 2 else 0.018, sr=sr, seed=b * 9 + k))
        _add(drums, t0 + beat * 1.0, _snap(amp=0.035, sr=sr, seed=b * 4 + 1))
        _add(drums, t0 + beat * 3.0, _snap(amp=0.045, sr=sr, seed=b * 4 + 3))
        if b % 2 == 0:
            _add(bells, t0, _bell(ch["chord"][2] + 24, 1.8, amp=0.065, sr=sr))
    mix = (_lowpass(strum, sr, 5600) + _lowpass(pluck, sr, 6200) + _lowpass(bass, sr, 240)
           + drums + bells)
    return _finish(mix, sr, wet=0.17, seed=seed + 2)


def _gen_motivation_emotional(seconds: float, sr: int = SR, seed: int = 711739):
    """③ 동기부여·명언 — 감성 스트링·피아노 (Am–F–C–G, 66 BPM)."""
    import numpy as np
    beat = 60.0 / 66.0
    bar = beat * 4.0
    prog = [
        {"bass": 33, "chord": [57, 60, 64, 69], "mel": [(0.0, 69, 1.5), (1.5, 72, 1.0), (2.5, 76, 1.5)]},
        {"bass": 29, "chord": [53, 57, 60, 65], "mel": [(0.0, 69, 1.5), (1.5, 72, 1.0), (2.5, 77, 1.5)]},
        {"bass": 36, "chord": [52, 55, 60, 64], "mel": [(0.0, 67, 1.5), (1.5, 72, 1.0), (2.5, 76, 1.5)]},
        {"bass": 31, "chord": [50, 55, 59, 62], "mel": [(0.0, 67, 1.5), (1.5, 71, 1.0), (2.5, 74, 1.5)]},
    ]
    n = int(seconds * sr)
    strings = np.zeros(n)
    piano = np.zeros(n)
    bass = np.zeros(n)
    bells = np.zeros(n)
    bars = int(math.ceil(seconds / bar)) + 1
    for b in range(bars):
        t0 = b * bar
        if t0 >= seconds:
            break
        ch = prog[b % len(prog)]
        for j, m in enumerate(ch["chord"]):          # 스트링 스웰
            _add(strings, t0, _strings(m, bar * 1.06, amp=0.13, sr=sr, attack=0.95,
                                       release=1.05, phase=0.5 * j + b * 0.31))
        _add(bass, t0, _bass(ch["bass"], bar * 0.97, amp=0.10, sr=sr))
        _add(bass, t0 + beat * 2.0, _bass(ch["bass"] + 7, beat * 1.8, amp=0.04, sr=sr))
        for (sb, m, db) in ch["mel"]:                # 피아노 멜로디
            _add(piano, t0 + sb * beat, _piano(m, max(0.9, db * beat * 1.7), amp=0.24,
                                               sr=sr, seed=b + int(sb * 4)))
            _add(piano, t0 + sb * beat, _piano(m - 12, max(0.9, db * beat * 1.5), amp=0.09,
                                               sr=sr, seed=b + 5))
        if b % 2 == 0:                               # 두 마디에 한 번 높은 벨
            _add(bells, t0 + beat * 3.0, _bell(ch["chord"][-1] + 12, 3.4, amp=0.07, sr=sr))
    mix = (_lowpass(strings, sr, 2600) + _lowpass(piano, sr, 4200) + _lowpass(bass, sr, 160)
           + bells)
    return _finish(mix, sr, wet=0.30, seed=seed + 3)


def _gen_calm_pad(seconds: float, sr: int = SR, seed: int = 711739):
    """④ 집중·힐링·밤 — 부드러운 신스 패드 (Cmaj9–Am9–Fmaj9–G6, 58 BPM)."""
    import numpy as np
    rng = np.random.default_rng(seed)
    beat = 60.0 / 58.0
    bar = beat * 4.0
    prog = [
        {"bass": 36, "chord": [48, 55, 59, 62, 64]},   # Cmaj9
        {"bass": 33, "chord": [45, 52, 55, 59, 60]},   # Am9
        {"bass": 41, "chord": [41, 48, 52, 55, 57]},   # Fmaj9
        {"bass": 43, "chord": [43, 50, 55, 59, 62]},   # G6
    ]
    n = int(seconds * sr)
    pad = np.zeros(n)
    bass = np.zeros(n)
    bells = np.zeros(n)
    bars = int(math.ceil(seconds / bar)) + 1
    for b in range(bars):
        t0 = b * bar
        if t0 >= seconds:
            break
        ch = prog[b % len(prog)]
        for j, m in enumerate(ch["chord"]):
            _add(pad, t0, _strings(m, bar * 1.25, amp=0.11, sr=sr, attack=1.3,
                                  release=1.5, phase=0.7 * j + b * 0.43))
        _add(bass, t0, _bass(ch["bass"], bar * 1.02, amp=0.08, sr=sr))
        if b % 2 == 0:
            m = ch["chord"][-1] + 12
            _add(bells, t0 + beat * 2.0, _bell(m, 4.0, amp=0.07, sr=sr))
        if b % 4 == 2:
            m = ch["chord"][1] + 24
            _add(bells, t0 + beat * 3.0, _bell(m, 3.2, amp=0.05, sr=sr))
    air = _lowpass(rng.normal(0, 1, n), sr, 900) * 2.4
    mix = _lowpass(pad, sr, 2400) + _lowpass(bass, sr, 150) + bells + air * 0.02
    return _finish(mix, sr, wet=0.34, seed=seed + 4)


_GEN = {
    "finance_calm": _gen_finance_calm,
    "life_bright": _gen_life_bright,
    "motivation_emotional": _gen_motivation_emotional,
    "calm_pad": _gen_calm_pad,
}


def generate(mood: str, seconds: float, sr: int = SR, *, seed: int = 711739):
    """분위기 → 스테레오 float32 배열(합성). 외부 음원·샘플 0."""
    mood = mood if mood in _GEN else "finance_calm"
    return _GEN[mood](max(1.0, float(seconds)), sr=sr, seed=seed)


# ─────────────────────────────────────────────────────────────────────────────
# 4. 라우드니스 마스터 (loudnorm 2패스 · -14 LUFS)
# ─────────────────────────────────────────────────────────────────────────────
def loudnorm_measure(path: str, target_i: float = -14.0, tp: float = -1.2, lra: float = 11.0) -> dict:
    ff = _ffmpeg()
    r = _run([ff, "-hide_banner", "-nostats", "-i", path, "-af",
              f"loudnorm=I={target_i}:TP={tp}:LRA={lra}:print_format=json", "-f", "null", "-"])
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


def master(path_in: str, path_out: str, *, target_i: float = -14.0, tp: float = -1.2,
           lra: float = 11.0) -> dict:
    """loudnorm 2패스 — 유튜브 기준(-14 LUFS)으로 음량을 고정한다."""
    ff = _ffmpeg()
    m = loudnorm_measure(path_in, target_i, tp, lra)
    if m.get("ok"):
        af = (f"loudnorm=I={target_i}:TP={tp}:LRA={lra}:measured_I={m['input_i']}:"
              f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
              f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    else:
        af = f"loudnorm=I={target_i}:TP={tp}:LRA={lra}"
    r = _run([ff, "-y", "-v", "error", "-i", path_in, "-af", af, "-ar", "44100", "-ac", "2",
              "-c:a", "pcm_s16le", path_out], timeout=600)
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "")[-300:]}
    return {"ok": True, "path": path_out, "measured": m if m.get("ok") else None}


# ─────────────────────────────────────────────────────────────────────────────
# 5. 라이브러리 — assets/bgm/{mood}.mp3 (60초 · -14 LUFS · 자체 합성)
# ─────────────────────────────────────────────────────────────────────────────
def library_path(mood: str) -> str:
    mood = mood if mood in MOODS else "finance_calm"
    return os.path.join(LIB_DIR, f"{mood}.mp3")


def build_library(force: bool = False) -> dict:
    """4종을 합성 → -14 LUFS 마스터 → mp3 저장 → index.json. 이미 있으면 건너뛴다."""
    os.makedirs(LIB_DIR, exist_ok=True)
    old = _load_json(INDEX, {}) or {}
    tracks = dict(old.get("tracks") or {})
    out: dict[str, dict] = {}
    for mood in MOODS:
        dst = library_path(mood)
        wav = os.path.join(LIB_DIR, f".{mood}.wav")
        mst = os.path.join(LIB_DIR, f".{mood}.master.wav")
        info: dict = {"mood": mood, "label": MOODS[mood]["label"],
                      "description": MOODS[mood]["description"], "bpm": MOODS[mood]["bpm"],
                      "file": f"assets/bgm/{mood}.mp3",
                      "license": "100% 자체 합성(외부 음원·샘플 0) — 저작권 0건"}
        if force or not os.path.exists(dst) or os.path.getsize(dst) < 50_000:
            try:
                st = generate(mood, LIB_SECONDS)
                write_wav(wav, st)
                mm = master(wav, mst, target_i=-14.0, tp=-1.2, lra=9.0)
                src = mst if mm.get("ok") else wav
                r = _run([_ffmpeg(), "-y", "-v", "error", "-i", src, "-c:a", "libmp3lame",
                          "-b:a", "160k", "-ar", "44100", "-ac", "2", dst], timeout=300)
            except Exception as exc:                      # noqa: BLE001
                out[mood] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
                continue
            finally:
                for p in (wav, mst):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
            if r.returncode != 0 or not os.path.exists(dst):
                out[mood] = {"ok": False, "error": (r.stderr or "")[-200:]}
                continue
        a = analyze_audio(dst, min_silence=0.5)
        info.update({"ok": bool(a.get("has_audio")), "seconds": a.get("duration"),
                     "lufs": a.get("lufs"), "true_peak": a.get("true_peak"), "lra": a.get("lra"),
                     "bytes": os.path.getsize(dst), "sha256": _sha256(dst)})
        tracks[mood] = info
        out[mood] = info
    _save_json(INDEX, {"schema": 1, "built_at": now().isoformat(timespec="seconds"),
                       "sample_rate": SR, "track_seconds": LIB_SECONDS,
                       "rule": "BGM 4종은 100% 자체 합성·-14 LUFS 마스터·저작권 0건. 렌더 시 주제로 자동 선택.",
                       "tracks": tracks})
    return out


def track_path(mood: str) -> str:
    """라이브러리 트랙 경로. 없으면 그 자리에서 한 곡 합성해 저장한다."""
    p = library_path(mood)
    if os.path.exists(p) and os.path.getsize(p) > 50_000:
        return p
    try:
        build_library(force=False)
    except Exception:                                     # noqa: BLE001
        return ""
    return p if (os.path.exists(p) and os.path.getsize(p) > 50_000) else ""


def build_track(mood: str, seconds: float, out_wav: str, *, fade_in: float = 0.5,
                fade_out: float = 1.0) -> dict:
    """분위기 트랙을 영상 길이(seconds)에 맞춰 준비한다 — 라이브러리를 자르거나 직접 합성."""
    import numpy as np
    mood = mood if mood in MOODS else "finance_calm"
    sec = max(1.0, float(seconds))
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    src = track_path(mood)
    if src and sec <= LIB_SECONDS + 0.01:
        fo = max(0.05, sec - fade_out)
        af = (f"atrim=0:{sec:.3f},asetpts=PTS-STARTPTS,"
              f"afade=t=in:st=0:d={fade_in:.3f},afade=t=out:st={fo:.3f}:d={fade_out:.3f},"
              "aresample=44100,aformat=sample_fmts=s16:channel_layouts=stereo")
        r = _run([_ffmpeg(), "-y", "-v", "error", "-i", src, "-af", af,
                  "-c:a", "pcm_s16le", out_wav], timeout=300)
        if r.returncode == 0 and os.path.exists(out_wav):
            return {"ok": True, "path": out_wav, "mood": mood, "seconds": round(sec, 2),
                    "source": "library", "track": src, "label": MOODS[mood]["label"]}
    # 라이브러리보다 긴 영상이거나 라이브러리가 없으면 — 그 길이만큼 직접 합성한다.
    try:
        st = generate(mood, sec)
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "error": f"BGM 합성 실패: {type(exc).__name__}: {exc}"}
    n = len(st)
    fi, fo = int(fade_in * SR), int(fade_out * SR)
    if fi + fo < n:
        st[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)[:, None] ** 1.2
        st[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)[:, None] ** 1.2
    write_wav(out_wav, st)
    return {"ok": True, "path": out_wav, "mood": mood, "seconds": round(sec, 2),
            "source": "synth", "track": "", "label": MOODS[mood]["label"]}


# ─────────────────────────────────────────────────────────────────────────────
# 6. 믹싱 — 내레이션 덕킹(sidechaincompress) + loudnorm 2패스(-14 LUFS)
# ─────────────────────────────────────────────────────────────────────────────
def mix_with_narration(bgm_wav: str, narration_wav: str, out_wav: str, *, duck: bool = True,
                       target_i: float = -14.0, tp: float = -1.2, lra: float = 11.0,
                       bgm_volume: float = 0.85) -> dict:
    """BGM 위에 내레이션 — 말할 때 BGM 이 실제로 내려가고(덕킹), 최종 -14 LUFS 로 마스터."""
    ff = _ffmpeg()
    if not (bgm_wav and os.path.exists(bgm_wav)):
        return {"ok": False, "error": "BGM 파일 없음"}
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    premix = out_wav + ".premix.wav"
    has_narr = bool(narration_wav and os.path.exists(narration_wav))
    if has_narr and duck:
        fc = (f"[0:a]volume={bgm_volume},aformat=sample_fmts=fltp:channel_layouts=stereo[m];"
              "[1:a]aformat=sample_fmts=fltp:channel_layouts=stereo,volume=1.0,asplit=2[n1][n2];"
              "[m][n2]sidechaincompress=threshold=0.045:ratio=9:attack=12:release=420:makeup=1[duck];"
              "[duck][n1]amix=inputs=2:duration=longest:normalize=0[aout]")
    elif has_narr:
        fc = (f"[0:a]volume={min(1.0, bgm_volume * 0.25)},aformat=sample_fmts=fltp:channel_layouts=stereo[m];"
              "[1:a]aformat=sample_fmts=fltp:channel_layouts=stereo,volume=1.0[n];"
              "[m][n]amix=inputs=2:duration=longest:normalize=0[aout]")
    else:
        fc = "[0:a]volume=1.0,aformat=sample_fmts=fltp:channel_layouts=stereo[aout]"
    cmd = [ff, "-y", "-v", "error", "-i", bgm_wav]
    if has_narr:
        cmd += ["-i", narration_wav]
    cmd += ["-filter_complex", fc, "-map", "[aout]", "-ar", "44100", "-ac", "2",
            "-c:a", "pcm_s16le", premix]
    r = _run(cmd, timeout=600)
    if r.returncode != 0:
        return {"ok": False, "error": f"믹스 실패: {(r.stderr or '')[-300:]}"}
    mt = master(premix, out_wav, target_i=target_i, tp=tp, lra=lra)
    try:
        os.remove(premix)
    except OSError:
        pass
    if not mt.get("ok"):
        return {"ok": False, "error": mt.get("error") or "마스터 실패"}
    return {"ok": True, "path": out_wav, "ducked": bool(has_narr and duck),
            "has_narration": has_narr, "target_lufs": target_i,
            "measured_in": mt.get("measured")}


# ─────────────────────────────────────────────────────────────────────────────
# 7. 실측 분석 + 무음 차단 게이트 (발행 품질 게이트에 연결)
# ─────────────────────────────────────────────────────────────────────────────
def _probe_audio(path: str) -> dict:
    fp = _ffprobe()
    r = _run([fp, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", path],
             timeout=120)
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "")[-200:] or "ffprobe 실패"}
    try:
        j = json.loads(r.stdout or "{}")
    except Exception:                                     # noqa: BLE001
        return {"ok": False, "error": "ffprobe JSON 해석 실패"}
    a = next((s for s in (j.get("streams") or []) if s.get("codec_type") == "audio"), None)
    dur = float((j.get("format") or {}).get("duration") or 0)
    return {"ok": True, "has_audio": bool(a), "acodec": (a or {}).get("codec_name", ""),
            "achannels": int((a or {}).get("channels") or 0), "duration": round(dur, 2)}


def analyze_audio(path: str, *, silence_db: float = SILENCE_DB, min_silence: float = 0.5) -> dict:
    """오디오 스트림 · 통합 음량(ebur128) · 무음 구간(silencedetect)을 수치로 잰다."""
    ff = _ffmpeg()
    p = _probe_audio(path)
    if not p.get("ok"):
        return {"ok": False, "error": p.get("error") or "ffprobe 실패"}
    out = dict(p)
    base = {"lufs": None, "true_peak": None, "lra": None, "silence_count": 0,
            "max_silence_s": 0.0, "silence_ratio": 0.0, "silence_spans": []}
    if not p["has_audio"]:
        return {"ok": True, **out, **base}
    r = _run([ff, "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0",
              "-af", "ebur128=peak=true", "-f", "null", "-"])
    txt = (r.stderr or "") + (r.stdout or "")
    i_m = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", txt)
    tp_m = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", txt)
    lra_m = re.findall(r"LRA:\s*(-?\d+(?:\.\d+)?)\s*LU", txt)
    r2 = _run([ff, "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0",
               "-af", f"silencedetect=noise={silence_db}dB:d={min_silence}", "-f", "null", "-"])
    t2 = (r2.stderr or "") + (r2.stdout or "")
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?\d+(?:\.\d+)?)", t2)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*(-?\d+(?:\.\d+)?)", t2)]
    spans = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else p["duration"]
        s = max(0.0, s)
        e = max(s, min(e, p["duration"]))
        if e - s > 0:
            spans.append((round(s, 2), round(e, 2)))
    total_sil = sum(e - s for s, e in spans)
    max_sil = max((e - s for s, e in spans), default=0.0)
    return {"ok": True, **out,
            "lufs": float(i_m[-1]) if i_m else None,
            "true_peak": float(tp_m[-1]) if tp_m else None,
            "lra": float(lra_m[-1]) if lra_m else None,
            "silence_count": len(spans),
            "max_silence_s": round(max_sil, 2),
            "silence_ratio": round(total_sil / p["duration"], 3) if p["duration"] else 0.0,
            "silence_spans": spans[:12]}


def audio_gate(path: str, *, target: float = -14.0, tol: float = 2.0,
               max_silence: float = 1.2, max_silence_ratio: float = 0.25) -> dict:
    """발행 전 오디오 품질 게이트 — 무음·저음량·무음 구간이면 발행 차단(ok=False)."""
    a = analyze_audio(path)
    problems: list[str] = []
    if not a.get("ok"):
        return {"ok": False, "problems": [a.get("error") or "오디오 분석 실패"], "metrics": a}
    if not a.get("has_audio"):
        problems.append("오디오 스트림 없음 — 무음 영상 발행 차단")
    else:
        lufs = a.get("lufs")
        if lufs is None or lufs <= -30.0:
            problems.append(f"무음에 가까움(통합 음량 {lufs} LUFS)")
        elif abs(lufs - target) > tol:
            problems.append(f"음량 기준 밖({lufs} LUFS, 목표 {target}±{tol})")
        tp = a.get("true_peak")
        if tp is not None and tp > -0.2:
            problems.append(f"트루피크 초과({tp} dBFS)")
        if (a.get("max_silence_s") or 0.0) > max_silence:
            problems.append(f"무음 구간 {a['max_silence_s']:.2f}초(−45dB 이하, 허용 {max_silence:.1f}초)")
        if (a.get("silence_ratio") or 0.0) > max_silence_ratio:
            problems.append(f"무음 비율 {a['silence_ratio'] * 100:.1f}% (허용 {max_silence_ratio * 100:.0f}%)")
    return {"ok": not problems, "problems": problems,
            "has_audio": a.get("has_audio"), "duration": a.get("duration"),
            "acodec": a.get("acodec"), "lufs": a.get("lufs"), "true_peak": a.get("true_peak"),
            "lra": a.get("lra"), "silence_count": a.get("silence_count"),
            "max_silence_s": a.get("max_silence_s"), "silence_ratio": a.get("silence_ratio"),
            "silence_spans": a.get("silence_spans")}


# ─────────────────────────────────────────────────────────────────────────────
# 8. CLI
# ─────────────────────────────────────────────────────────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser(description="분위기 맞춤 BGM 라이브러리(자체 합성)")
    ap.add_argument("--build", action="store_true", help="4종 합성 → assets/bgm/ 저장")
    ap.add_argument("--force", action="store_true", help="--build 시 기존 파일도 다시 만든다")
    ap.add_argument("--status", action="store_true", help="라이브러리 목록·음량")
    ap.add_argument("--check", default="", help="MP4/WAV 음량·무음 게이트 검사")
    ap.add_argument("--pick", default="", help="문장으로 분위기 자동 선택 시험")
    ap.add_argument("--json", default="", help="결과 JSON 저장")
    a = ap.parse_args()
    if a.build:
        res = build_library(force=a.force)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if all(v.get("ok") for v in res.values()) else 1
    if a.check:
        res = audio_gate(a.check)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        if a.json:
            _save_json(a.json, res)
        return 0 if res.get("ok") else 1
    if a.pick:
        print(json.dumps({"text": a.pick, "mood": pick_mood(a.pick), "label": MOODS[pick_mood(a.pick)]["label"]},
                         ensure_ascii=False))
        return 0
    idx = _load_json(INDEX, {}) or {}
    tr = idx.get("tracks") or {}
    print(json.dumps({
        "library": "assets/bgm",
        "moods": {m: {"label": v["label"], "file": v.get("file") if m in tr else f"assets/bgm/{m}.mp3",
                      "exists": os.path.exists(library_path(m)), "lufs": (tr.get(m) or {}).get("lufs"),
                      "seconds": (tr.get(m) or {}).get("seconds")} for m, v in MOODS.items()},
        "built_at": idx.get("built_at"),
    }, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
