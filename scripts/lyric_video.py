#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""리릭 비디오(가사 영상) 엔진 — 음악에 맞춰 단어가 짝짝 박히는 가사 영상을 0원으로 렌더한다.

2026-12-21 대표 지시(#56615 후속, @grit_park_ 'AI 영상 제작 오픈소스 7가지' 흡수)
  · Beat Movie · pdoom-video 류의 '음악 맞춘 가사 영상(리릭 비디오)'을 우리 파이프라인(ffmpeg + libass)으로 옮겼다.
  · 배경은 motion_patterns(신스웨이브·글래스·라인보일 …), 자막은 ASS(단어별 강조 + 팝 스케일).
  · 박자(BPM)는 우리 audio_stats 로 재고, 배경·자막이 박자에 맞춰 살짝 뛴다(beat pulse).
  · 가사에 타임스탬프가 없으면 — ① Whisper(무료 로컬) 로 단어 시각을 받아 맞추거나
    ② 음절 수 비례로 고르게 배분한다. LRC(`[mm:ss.xx] 가사`) 는 그대로 읽는다.
  · 결과는 cinema.verify(해상도·h264·aac·음량 -14 LUFS·무음·모션·글자 픽셀)를 통과해야 완성이다.
  · --meta(또는 render(meta=True)): 제목·후킹·캡션·해시태그를 FreeHub(독립 무료 AI 허브 · 1순위 ·
    X-Hub-Privacy: public)로 만들고, 허브가 비거나 실패하면 가사 첫 줄 기반 템플릿으로 폴백한다.

사용
    python3 scripts/lyric_video.py --audio song.mp3 --lyrics lyrics.txt \\
        --title "Stay" --preset synthwave_grid --channel happytree_music --out lyric.mp4
    python3 scripts/lyric_video.py --audio song.mp3 --lyrics lyrics.lrc --size 1920x1080 --out lyric-wide.mp4
    python3 scripts/lyric_video.py --selftest

채널 연결 (2026-12-21 #56929·#56952)
    · 리릭 비디오는 음악 통합 채널 `happytree_music` 전용이다(elysian 은 글로벌 AI 미스터리 숏폼으로 개편).
    · `--channel happytree_music` 을 주면 그 채널의 `lyric_video.preset`(기본 glass_soft)과
      `lyric_video.pattern`(기본 glass)을 자동으로 빌린다 — 채널 설정이 렌더 스타일의 단일 출처다.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
FONTS = os.path.join(ROOT, "assets", "fonts")


def now() -> datetime:
    return datetime.now(KST)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def save(path, obj) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


# ─────────────────────────────────────────────────────────────────────────────
# 1. 가사 읽기 · 시간 맞추기
# ─────────────────────────────────────────────────────────────────────────────
_LRC = re.compile(r"\[(\d{1,2}):(\d{1,2})(?:[.:](\d{1,3}))?\]")


def parse_lyrics(text: str) -> list[dict]:
    """LRC(`[mm:ss.xx] 가사`) 또는 줄나눈 가사 → [{'t': 초|None, 'text': ...}]"""
    out: list[dict] = []
    for raw in str(text or "").splitlines():
        s = raw.strip()
        if not s:
            continue
        tags = list(_LRC.finditer(s))
        body = _LRC.sub("", s).strip()
        if not body:
            continue
        if tags:
            for m in tags:
                mm, ss, ff = int(m.group(1)), int(m.group(2)), m.group(3) or "0"
                frac = int(ff) / (10 ** len(ff)) if ff else 0.0
                out.append({"t": round(mm * 60 + ss + frac, 3), "text": body})
        else:
            out.append({"t": None, "text": body})
    out.sort(key=lambda x: (x["t"] is None, x["t"] or 0.0))
    return out


def _syll(t: str) -> int:
    return max(1, len(re.sub(r"\s+", "", str(t or ""))))


def _word_splits(text: str) -> list[str]:
    return [w for w in re.sub(r"\s+", " ", str(text or "")).strip().split(" ") if w]


def _distribute(words: list[str], t0: float, t1: float) -> list[dict]:
    """한 줄의 단어들에 [t0, t1] 을 음절 수 비례로 배분."""
    weights = [_syll(w) for w in words]
    total = float(sum(weights)) or 1.0
    cur = t0
    out = []
    for w, wt in zip(words, weights):
        d = max(0.08, (t1 - t0) * wt / total)
        out.append({"start": round(cur, 3), "end": round(min(t1, cur + d), 3), "text": w})
        cur += d
    if out:
        out[-1]["end"] = round(t1, 3)
    return out


def build_timed(parsed: list[dict], duration: float, *, whisper: str = "", audio: str = "",
                lead: float = 0.35, tail: float = 0.45) -> list[dict]:
    """가사 줄 → {start,end,text,words}. 타임스탬프가 없으면 Whisper(옵션) 또는 음절 비례 배분."""
    lines = [x for x in parsed if x.get("text")]
    if not lines:
        return []
    has_ts = all(x.get("t") is not None for x in lines)
    if has_ts:
        starts = [max(0.0, float(x["t"])) for x in lines]
        ends = starts[1:] + [max(duration, starts[-1] + 1.2)]
    elif whisper and audio:
        try:
            import reel_style as RS
            tr = RS.transcribe(audio, model="" if whisper == "auto" else whisper)
        except Exception:                                 # noqa: BLE001
            tr = {}
        wtimes = [float(w["start"]) for w in (tr.get("words") or []) if w.get("w")]
        if not wtimes:
            wtimes = [float(s["start"]) for s in (tr.get("segments") or [])]
        if wtimes:
            # 가사 단어 수에 맞춰 Whisper 단어 시작 시각을 비례 사상
            starts = []
            acc = 0
            for x in lines:
                n = len(_word_splits(x["text"]))
                idx = min(len(wtimes) - 1, int(acc / max(1, total_words(lines)) * len(wtimes)))
                starts.append(max(0.0, wtimes[idx] - 0.08))
                acc += n
            # 단조 증가 보정
            for i in range(1, len(starts)):
                starts[i] = max(starts[i], starts[i - 1] + 0.6)
            ends = starts[1:] + [duration]
        else:
            has_ts = False
    if not has_ts and "starts" not in locals():
        # 균등 배분(음절 비례) — 오디오 처음 lead, 끝 tail 을 비운다
        span = max(1.0, duration - lead - tail)
        weights = [sum(_syll(w) for w in _word_splits(x["text"])) for x in lines]
        total = float(sum(weights)) or 1.0
        starts, cur = [], lead
        for w in weights:
            starts.append(round(cur, 3))
            cur += span * w / total
        ends = starts[1:] + [duration - tail]
    out: list[dict] = []
    for i, (x, a, b) in enumerate(zip(lines, starts, ends)):
        b = max(a + 0.4, b)
        words = _word_splits(x["text"])
        out.append({"start": round(a, 3), "end": round(b, 3), "text": x["text"],
                    "words": _distribute(words, a, max(a + 0.3, b - 0.05))})
    return out


def total_words(lines: list[dict]) -> int:
    return sum(len(_word_splits(x.get("text") or "")) for x in lines)


# ─────────────────────────────────────────────────────────────────────────────
# 2. ASS 자막 — 단어별 강조 + 팝 스케일 (libass)
# ─────────────────────────────────────────────────────────────────────────────
def _hex_rgb(c, fallback=(255, 255, 255)):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(c or ""))
    if not m:
        return fallback
    v = m.group(1)
    return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))


def _ass_color(rgb) -> str:
    return f"&H00{rgb[2]:02X}{rgb[1]:02X}{rgb[0]:02X}&"


def _ass_time(t: float) -> str:
    t = max(0.0, float(t))
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(timed: list[dict], ch: dict, *, size=(1080, 1920), style: dict | None = None,
              title: str = "", handle: str = "", duration: float = 0.0) -> str:
    """ASS 문서 — 한 줄당 단어 상태(현재 단어 강조+팝) 이벤트."""
    W, H = size
    th = (ch or {}).get("theme") or {}
    ink = _hex_rgb(th.get("ink"), (247, 245, 240))
    sub = _hex_rgb(th.get("ink_sub"), (180, 180, 190))
    accent = _hex_rgb(th.get("accent"), (240, 200, 120))
    bg = _hex_rgb(th.get("bg_bottom"), (6, 8, 14))
    font = str(th.get("font_head") or "NanumGothic-Bold")
    # libass 가 아는 이름: 번들 NanumGothic-Bold → 패밀리 "NanumGothic"
    fam = "NanumGothic" if "NanumGothic" in font else ("IBM Plex Sans KR" if "IBMPlexSansKR" in font else font)
    fs = int(W * (0.072 if H >= W else 0.052))
    outline = max(3, int(W * 0.004))
    shadow = max(2, int(W * 0.002))
    cy = int(H * (0.66 if H >= W else 0.66))
    margin = int(W * 0.085)
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: None",
        "",
        "[V4+ Styles]",
        ("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
         "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
         "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding"),
        (f"Style: Lyric,{fam},{fs},{_ass_color(ink)},{_ass_color(accent)},{_ass_color(bg)},"
         f"&H80000000&,-1,0,0,0,100,100,0,0,1,{outline},{shadow},5,{margin},{margin},0,1"),
        (f"Style: Title,{fam},{int(fs * 0.78)},{_ass_color(accent)},{_ass_color(accent)},{_ass_color(bg)},"
         f"&H80000000&,-1,0,0,0,100,100,0,0,1,{max(2, outline - 1)},{shadow},5,{margin},{margin},0,1"),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    # 제목 — 처음 두세 초
    if title:
        t_end = min(max(1.6, duration * 0.18), 3.2) if duration else 2.6
        lines.append(f"Dialogue: 1,{_ass_time(0)},{_ass_time(t_end)},Title,,0,0,0,,"
                     f"{{\\an5\\pos({W // 2},{int(H * 0.22)})\\fad(180,220)}}{_esc(title)}")
    # 가사 뒤 반투명 띠(가독성) — 밝은 배경 패턴 위에서도 글자가 읽히게
    band_h = int(fs * 2.5)
    band_top = cy - band_h // 2
    for ln in timed:
        if not (ln.get("words") or []):
            continue
        lines.append(f"Dialogue: 1,{_ass_time(ln['start'])},{_ass_time(ln['end'])},Lyric,,0,0,0,,"
                     f"{{\\an7\\pos({int(W * 0.055)},{band_top})\\p1\\c{_ass_color(bg)}\\alpha&H78&}}"
                     f"m 0 0 l {int(W * 0.89)} 0 {int(W * 0.89)} {band_h} 0 {band_h}{{\\p0}}")
    for i, ln in enumerate(timed):
        words = ln.get("words") or []
        if not words:
            continue
        spans: list[tuple[float, float, int, str]] = []
        starts = [words[0]["start"]] + [w["start"] for w in words[1:]]
        ends = [w["end"] for w in words[:-1]] + [ln["end"]]
        for k, w in enumerate(words):
            spans.append((max(float(ln["start"]), starts[k]), max(starts[k] + 0.12, ends[k]), k, w["text"]))
        for (a, b, k, _wt) in spans:
            parts = []
            for j, w in enumerate(words):
                wtxt = _esc(w["text"])
                if j < k:
                    parts.append(f"{{\\c{_ass_color(sub)}}}{wtxt}")
                elif j == k:
                    parts.append(f"{{\\c{_ass_color(accent)}\\fscx116\\fscy116"
                                 f"\\t(0,110,\\fscx100\\fscy100)}}{wtxt}")
                else:
                    parts.append(f"{{\\c{_ass_color(sub)}}}{wtxt}")
            txt = " ".join(parts)
            fade = "\\fad(110,90)" if k == 0 else "\\fad(0,0)"
            lines.append(f"Dialogue: 2,{_ass_time(a)},{_ass_time(b)},Lyric,,0,0,0,,"
                         f"{{\\an5\\pos({W // 2},{cy}){fade}}}{txt}")
    if handle:
        lines.append(f"Dialogue: 0,{_ass_time(0)},{_ass_time(max(2.0, duration))},Lyric,,0,0,0,,"
                     f"{{\\an2\\pos({W // 2},{int(H * 0.94)})\\fs{int(fs * 0.5)}\\c{_ass_color(sub)}}}"
                     f"{_esc(handle)}")
    return "\n".join(lines) + "\n"


def _esc(s: str) -> str:
    return str(s or "").replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N")


# ─────────────────────────────────────────────────────────────────────────────
# 3. 렌더 — 배경 패턴 + 박자 펄스 + ASS 가사 + 음원 마스터
# ─────────────────────────────────────────────────────────────────────────────
def _channel(ch_key: str) -> dict:
    try:
        import reel_studio as RS
        return RS.channel_for(ch_key)
    except Exception:                                     # noqa: BLE001
        return {"name": "Lyric", "handle": "", "theme": {
            "bg_top": "#0b1026", "bg_bottom": "#04060f", "accent": "#ffcf8a", "accent_ink": "#2b1e08",
            "ink": "#f2f4ff", "ink_sub": "#a8b0d0", "font_head": "NanumGothic-Bold",
            "font_body": "NanumGothic-Regular"}, "audio": {"style": "ambient_night"},
            "global": {"primary": "en"}}


def _fontconfig(wd: str) -> str:
    """libass(fontconfig)용 최소 설정 — 이 환경엔 /etc/fonts 가 없어 기본 설정 파일이 없다."""
    conf = os.path.join(wd, "fonts.conf")
    dirs = [d for d in (FONTS, "/usr/share/fonts", "/usr/local/share/fonts",
                        os.path.expanduser("~/.fonts")) if os.path.isdir(d)]
    xml = ['<?xml version="1.0"?>', '<!DOCTYPE fontconfig SYSTEM "fonts.dtd">', "<fontconfig>"]
    xml += [f"  <dir>{d}</dir>" for d in dirs]
    xml += [f"  <cachedir>{os.path.join(wd, 'fc-cache')}</cachedir>", "</fontconfig>"]
    with open(conf, "w", encoding="utf-8") as f:
        f.write("\n".join(xml) + "\n")
    return conf


def render(audio: str, lyrics: str = "", *, out: str = "", title: str = "", handle: str = "",
           channel: str = "", preset: str = "", pattern: str = "", size=(1080, 1920),
           start: float = 0.0, seconds: float | None = None, whisper: str = "",
           workdir: str = "", fps: int = 30, keep: bool = True, meta: bool = False) -> dict:
    """음악 + 가사 → 리릭 비디오 mp4. lyrics 는 가사 본문 또는 파일 경로."""
    import cinema
    import motion_patterns as MP
    import reel_style as RS
    if not os.path.isfile(audio):
        return {"ok": False, "stage": "입력", "error": f"음원 없음: {audio}"}
    if lyrics and os.path.isfile(lyrics):
        lyrics = open(lyrics, encoding="utf-8").read()
    ch = _channel(channel)
    lv = ch.get("lyric_video") if isinstance(ch.get("lyric_video"), dict) else {}
    style = RS.get_style(preset) if preset else None
    if style is None and channel and lv.get("preset"):
        style = RS.get_style(str(lv.get("preset")))
    if style is None:
        style = RS.normalize_style(None)
    if style is None:
        return {"ok": False, "stage": "스타일", "error": f"프리셋 없음: {preset}"}
    pat = (pattern or style.get("pattern") or str(lv.get("pattern") or "")
           or (ch.get("theme") or {}).get("pattern") or "waves").lower()
    pr = RS.probe(audio)
    if not pr.get("ok") or not pr.get("duration"):
        return {"ok": False, "stage": "입력", "error": "음원 길이를 읽을 수 없음"}
    total_audio = float(pr["duration"])
    start = max(0.0, float(start or 0.0))
    dur = float(seconds) if seconds else max(0.5, total_audio - start)
    dur = min(dur, max(0.5, total_audio - start))
    # 그 구간만 잘라 분석(박자·가사 타임라인)
    wd = os.path.abspath(workdir) if workdir else os.path.join(tempfile.gettempdir(), f"lyric_{os.getpid()}")
    os.makedirs(wd, exist_ok=True)
    seg_wav = os.path.join(wd, "seg.wav")
    cinema.run([cinema.ffmpeg(), "-y", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
                "-i", audio, "-vn", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", seg_wav], timeout=300)
    astat = RS.audio_stats(seg_wav if os.path.exists(seg_wav) else audio)
    bpm = float((astat or {}).get("bpm") or 0.0) or 100.0
    # 가사 타임라인 (구간 기준 상대 시각)
    parsed = parse_lyrics(lyrics)
    if start > 0 and any(x.get("t") is not None for x in parsed):
        for x in parsed:
            if x.get("t") is not None:
                x["t"] = max(0.0, float(x["t"]) - start)
        parsed = [x for x in parsed if x.get("t") is None or x["t"] < dur]
    timed = build_timed(parsed, dur, whisper=whisper, audio=seg_wav if os.path.exists(seg_wav) else audio)
    meta_info = None
    if meta:
        meta_info = lyric_meta(lyrics, title=title, channel=channel, preset=preset)
        if not title and meta_info.get("title"):
            title = str(meta_info["title"])[:60]        # 오버레이 제목도 FreeHub 결과로
    W, H = int(size[0]), int(size[1])
    # 배경 패턴(2배 슈퍼샘플)
    bg = os.path.join(wd, "bg.png")
    MP.paint(pat, ch, size=(int(W * 1.5), int(H * 1.5)), index=0, seed=3).save(bg, "PNG")
    # ASS
    ass_path = os.path.join(wd, "lyrics.ass")
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(build_ass(timed, ch, size=(W, H), style=style, title=title,
                          handle=handle or str(ch.get("handle") or ""), duration=dur))
    out_mp4 = os.path.abspath(out) if out else os.path.join(wd, "lyric.mp4")
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    # 박자 펄스 — 30fps 기준 on 프레임: |sin(pi * on * bpm / 60 / fps)|
    pulse = f"1.015+0.03*abs(sin(PI*on*{bpm:.2f}/60/{fps}))"
    col = style.get("color") or {}
    fonts = FONTS.replace("\\", "/")
    vf = (f"[0:v]zoompan=z='{pulse}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:"
          f"s={W}x{H}:fps={fps},eq=contrast={float(col.get('contrast', 1.05)):.3f}:"
          f"saturation={float(col.get('saturation', 1.06)):.3f}:gamma={float(col.get('gamma', 0.985)):.3f},"
          f"vignette=angle={col.get('vignette', 'PI/4.6')},noise=alls={int(col.get('grain', 5))}:allf=t+u,"
          f"ass=lyrics.ass:fontsdir='{fonts}',format=yuv420p[v]")
    cmd = [cinema.ffmpeg(), "-y", "-v", "error", "-threads", "1",
           "-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", bg,
           "-i", seg_wav if os.path.exists(seg_wav) else audio,
           "-filter_complex", vf + ";[1:a]loudnorm=I=-14:TP=-1:LRA=11,aresample=44100[a]",
           "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
           "-profile:v", "high", "-r", str(fps), "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
           "-movflags", "+faststart", out_mp4]
    import subprocess
    env = dict(os.environ)
    env["FONTCONFIG_FILE"] = _fontconfig(wd)
    r = subprocess.run(cmd, cwd=wd, env=env, capture_output=True, text=True, errors="replace", timeout=1200)
    if r.returncode != 0:
        return {"ok": False, "stage": "렌더", "error": (r.stderr or "")[-500:], "ass": ass_path}
    ver = cinema.verify(out_mp4, size=(W, H), expect_seconds=round(dur, 2),
                        bg_pngs=[bg], workdir=wd)
    res = {"ok": bool(ver.get("ok")), "video": out_mp4, "seconds": round(dur, 2),
           "size": [W, H], "bpm": round(bpm, 1), "pattern": pat, "preset": style.get("name"),
           "lines": len(timed), "words": sum(len(x.get("words") or []) for x in timed),
           "verify": {"ok": ver.get("ok"), "problems": ver.get("problems"),
                      "motion": ver.get("motion"), "text_ink": ver.get("text_ink"),
                      "loudness": (ver.get("loudness") or {}).get("integrated_lufs")},
           "ass": ass_path, "at": now().isoformat(timespec="seconds"), "title": title}
    if meta_info is not None:
        res["meta"] = meta_info
    if not keep:
        shutil.rmtree(wd, ignore_errors=True)
    return res


# ─────────────────────────────────────────────────────────────────────────────
# 5. 리릭 비디오 메타(제목·후킹·캡션·해시태그) — FreeHub 1순위 → 가사 기반 템플릿 폴백
# ─────────────────────────────────────────────────────────────────────────────
LYRIC_META_SYSTEM = """너는 음악·가사 숏폼(리릭 비디오) 메타데이터 편집자다.
가사에 있는 말만 쓴다. 없는 사실을 지어내지 않는다. 출력은 JSON 하나:
{"title": "제목(95자 이내)", "hook": "한 줄 후킹(40자 이내)",
 "caption": "캡션 2~3문장 — 첫 문장은 hook 으로 시작",
 "hashtags": ["#해시태그 5~8개 — #Shorts 포함"]}"""


def _norm_lyric_tags(raw, limit: int = 8) -> list[str]:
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
    if not any(x.lower() == "#shorts" for x in out) and len(out) < limit:
        out.append("#Shorts")
    return out[:limit]


def lyric_meta(lyrics: str = "", *, title: str = "", channel: str = "", preset: str = "",
               timeout: int = 30) -> dict:
    """리릭 비디오 제목·후킹·캡션·해시태그 — FreeHub 1순위, 실패 시 가사 첫 줄 템플릿."""
    lines = [x["text"] for x in parse_lyrics(lyrics)][:20]
    txt = "\n".join(lines) or str(lyrics or "")
    ch = _channel(channel)
    ch_name = str(ch.get("name") or channel or "")
    out = {"title": title or "", "hook": "", "caption": "", "hashtags": [],
           "meta_model": "template", "routed_via": ""}
    if str(os.environ.get("LYRIC_FREEHUB", "1")).strip() != "0":
        try:
            import free_hub_client as FH
            if FH.enabled():
                prompt = (f"채널: {ch_name}\n프리셋: {preset or ''}\n기존 제목: {title or '(없음)'}\n"
                          f"가사:\n{txt[:1500]}\n\n이 리릭 비디오의 제목·후킹·캡션·해시태그 JSON 을 출력해라.")
                r = FH.chat_json(prompt, system=LYRIC_META_SYSTEM, max_tokens=500, temperature=0.6,
                                 timeout=timeout)
                if r.get("ok"):
                    d = r.get("data") or {}
                    hook = re.sub(r"\s+", " ", str(d.get("hook") or "")).strip().strip('"')[:60]
                    t = re.sub(r"\s+", " ", str(d.get("title") or "")).strip().strip('"')[:95] or title
                    cap = str(d.get("caption") or "").strip().strip('"')[:1500]
                    tags = _norm_lyric_tags(d.get("hashtags"))
                    if hook and cap and not cap.startswith(hook):
                        cap = f"{hook} {cap}".strip()
                    if tags and cap and tags[0] not in cap:
                        cap = (cap + " " + " ".join(tags)).strip()
                    if t or cap:
                        out.update({"title": t or hook or (lines[0][:40] if lines else "Lyric Video"),
                                    "hook": hook, "caption": cap, "hashtags": tags,
                                    "meta_model": FH.routed_label(r) or "freehub:auto",
                                    "routed_via": str(r.get("routed_via") or "")})
                        return out
        except Exception:                                 # noqa: BLE001 - 허브 오류는 템플릿 폴백
            pass
    first = (lines[0][:40] if lines else "") or title or "Lyric Video"
    out["title"] = title or first
    out["hook"] = first
    out["caption"] = f"{first} — 가사 전체는 영상에서 확인하세요."
    out["hashtags"] = ["#Shorts", "#LyricVideo", "#가사영상", "#음악"]
    return out


def selftest() -> int:
    """12초 합성 음악 + LRC 가사 → 리릭 비디오 렌더 → 검증."""
    import cinema
    import bgm_library as BG
    wd = tempfile.mkdtemp(prefix="lyric_selftest_")
    # 12초 음악 — 자체 합성 라이브러리(저작권 0)
    music = os.path.join(wd, "song.wav")
    bt = BG.build_track("life_bright", 12.5, music)
    if not bt.get("ok"):
        print(json.dumps({"ok": False, "stage": "music", "error": bt.get("error")}, ensure_ascii=False))
        return 1
    lyrics = ("[00:00.60] 숨을 크게 쉬어 봐\n"
              "[00:03.40] 오늘 하루도 수고했어\n"
              "[00:06.40] 별이 뜨는 밤이 오면\n"
              "[00:09.30] 조용히 잠이 들어")
    out = os.path.join(wd, "lyric.mp4")
    res = render(music, lyrics, out=out, title="Good Night", handle="", channel="happytree_music",
                 preset="synthwave_grid", seconds=12.0, workdir=os.path.join(wd, "w"))
    checks = {"render_ok": bool(res.get("ok")), "lines": res.get("lines") == 4,
              "motion": (res.get("verify") or {}).get("motion", 0) is not None
              and float((res.get("verify") or {}).get("motion") or 0) > 0.3}
    if res.get("video") and os.path.exists(res["video"]):
        p = cinema.probe(res["video"])
        checks["h264_1080x1920"] = p.get("vcodec") == "h264" and (p.get("width"), p.get("height")) == (1080, 1920)
        checks["aac"] = p.get("acodec") == "aac"
        checks["duration"] = abs(float(p.get("duration") or 0) - 12.0) < 1.5
    print(json.dumps({"ok": all(checks.values()), "checks": checks, "res": res},
                     ensure_ascii=False, indent=1))
    return 0 if all(checks.values()) else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="리릭 비디오 엔진 — 음악 맞춤 단어별 가사 영상")
    ap.add_argument("--audio", default="", help="음원(mp3·wav·m4a)")
    ap.add_argument("--lyrics", default="", help="가사 파일(.lrc·.txt) 또는 가사 문자열")
    ap.add_argument("--out", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--handle", default="")
    ap.add_argument("--channel", default="", help="테마·리릭 스타일을 빌릴 채널 키(happytree_music 등)")
    ap.add_argument("--preset", default="", help="reel_style 프리셋(synthwave_grid·glass_soft …)")
    ap.add_argument("--pattern", default="", help="배경 패턴 덮어쓰기(synthwave·hud·waves …)")
    ap.add_argument("--size", default="1080x1920")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--seconds", type=float, default=None)
    ap.add_argument("--whisper", default="", help="타임스탬프 없는 가사를 Whisper 로 맞추기(tiny·small·auto)")
    ap.add_argument("--workdir", default="")
    ap.add_argument("--meta", action="store_true", help="제목·후킹·캡션·해시태그를 FreeHub 1순위로 생성(실패 시 템플릿)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.audio:
        ap.print_help()
        return 2
    size = tuple(int(x) for x in a.size.lower().split("x"))
    res = render(a.audio, a.lyrics, out=a.out, title=a.title, handle=a.handle, channel=a.channel,
                 preset=a.preset, pattern=a.pattern, size=size, start=a.start, seconds=a.seconds,
                 whisper=a.whisper, workdir=a.workdir, meta=a.meta)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
