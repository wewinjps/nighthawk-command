#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""릴스 작업실 — 녹음 한 파일과 style.json 하나로 '우리 스타일 릴스'를 완성한다.

인스타 릴스(@dragon_makers, 2026-12-21)의 4단계를 그대로 옮긴 실행기.
  1단계  세 칸 작업실      — 원본 영상 / 스타일 참고 / 완성본  (scripts/reel_style.py init)
  2단계  무료 도구 4개     — FFmpeg(컷) · cinema.py(모션) · Whisper(faster-whisper, 자막) · Edge TTS(목소리)
  3단계  스타일 정하기      — scripts/reel_style.py analyze → style.json · 스타일 문서.md
  4단계  한 문장/녹음 하나 — 이 파일: render

사용
    python3 scripts/reel_studio.py init  "릴스 공장/2026-12-21-첫편"
    python3 scripts/reel_studio.py render "릴스 공장/2026-12-21-첫편" \\
        --audio "릴스 공장/2026-12-21-첫편/원본 영상/녹음.mp3" --title "구글 툴로 릴스 자동화"
    python3 scripts/reel_studio.py render <작업실> --script script.json --title "제목"
    python3 scripts/reel_studio.py selftest

녹음 모드(--audio)는 Whisper 로 말을 받아써 장면을 나누고, 원본 녹음을 그대로 내레이션으로 써서
TTS 없이도(녹음이 곧 내 목소리) cinema 렌더러로 완성본을 만든다.
"""
from __future__ import annotations

import argparse
import copy
import json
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
CONFIG = os.path.join(ROOT, "data", "youtube-channels.json")
SIZE = (1080, 1920)

# 작업실 전용 기본 채널 — 밝은 노랑 강조가 도는 다크 테마(참고 릴스 스타일을 수치로만 옮긴 기본값).
DEFAULT_CH = {
    "name": "Reel Studio",
    "handle": "",
    "theme": {
        "bg_top": "#101018", "bg_bottom": "#05060a",
        "accent": "#ffd34d", "accent_ink": "#15130d",
        "ink": "#f7f5ef", "ink_sub": "#bdb7a8",
        "font_head": "NanumGothic-Bold", "font_body": "IBMPlexSansKR-Regular",
        "layout": "center",
    },
    "audio": {"style": "life_bright", "narration": True, "bgm_gain": 0.14},
    "global": {"primary": "ko"},
}


def now() -> datetime:
    return datetime.now(KST)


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


def slugify(s: str) -> str:
    s = re.sub(r"[^\w가-힣]+", "-", str(s or "").strip()).strip("-")
    return s[:40] or "reel"


def channel_for(ch_key: str = "") -> dict:
    """채널 키가 있으면 그 채널 테마를, 없으면 작업실 기본 테마를 쓴다."""
    if ch_key:
        cfg = load(CONFIG, {})
        ch = (cfg.get("channels") or {}).get(ch_key)
        if ch:
            ch = copy.deepcopy(ch)
            ch.setdefault("audio", {})
            if ch["audio"].get("narration") is None:
                ch["audio"]["narration"] = True
            return ch
    return copy.deepcopy(DEFAULT_CH)


def workspace_style(ws: str, spec: str = "") -> dict | None:
    """--style 우선 → 작업실 style.json → 없으면 None."""
    import reel_style as RS
    if spec:
        st = RS.get_style(spec)
        if st is not None:
            return st
        if os.path.isfile(os.path.join(ws, spec)):
            return RS.get_style(os.path.join(ws, spec))
    p = os.path.join(ws, RS.STYLE_FILE)
    if os.path.isfile(p):
        return RS.get_style(p)
    return None


# ─────────────────────────────────────────────────────────────────────────────
# 녹음 → 장면(슬라이드) 나누기
# ─────────────────────────────────────────────────────────────────────────────
def _sec(seg: dict) -> float:
    return max(0.2, float(seg.get("end") or 0) - float(seg.get("start") or 0))


def build_slides(segments: list[dict], total_seconds: float, *, max_scenes: int = 8,
                 min_sec: float = 1.6) -> tuple[list[dict], list[tuple[float, float]]]:
    """Whisper 세그먼트 → 장면 슬라이드 + 오디오 자르기 구간.

    · 짧은 토막(< min_sec)과 장면이 너무 많으면(max_scenes 초과) 가장 짧은 것부터 이웃과 합친다.
    · 장면 i 의 시간 구간 = [이전 경계, 다음 말 시작) — 말 사이의 숨(무음)이 자연스럽게 들어간다.
    """
    items = [{"start": float(s.get("start") or 0), "end": float(s.get("end") or 0),
              "text": re.sub(r"\s+", " ", str(s.get("text") or "")).strip()}
             for s in segments]
    items = [x for x in items if x["text"]]
    if not items:
        return [], []
    while len(items) > 1 and (len(items) > max_scenes or any(_sec(x) < min_sec for x in items)):
        i = min(range(len(items)), key=lambda k: _sec(items[k]))
        if i == 0:
            j = 1
        elif i == len(items) - 1:
            j = i - 1
        else:
            j = i - 1 if _sec(items[i - 1]) <= _sec(items[i + 1]) else i + 1
        a, b = min(i, j), max(i, j)
        merged = {"start": items[a]["start"], "end": items[b]["end"],
                  "text": (items[a]["text"] + " " + items[b]["text"]).strip()}
        items = items[:a] + [merged] + items[b + 1:]
        if len(items) <= max_scenes and all(_sec(x) >= min_sec for x in items):
            break
    total = float(total_seconds or (items[-1]["end"] + 0.3))
    bounds: list[tuple[float, float]] = []
    for i in range(len(items)):
        a = 0.0 if i == 0 else items[i]["start"]
        b = items[i + 1]["start"] if i + 1 < len(items) else max(total, items[i]["end"] + 0.2)
        if b - a < 1.2:
            b = a + 1.2
        bounds.append((round(a, 3), round(min(b, max(total, b)), 3)))
    slides: list[dict] = []
    for i, (it, (a, b)) in enumerate(zip(items, bounds)):
        txt = it["text"]
        if len(txt) > 44:
            txt = txt[:43].rstrip() + "…"
        slides.append({"kicker": f"{i + 1:02d}", "head": txt, "say": it["text"],
                       "sec": round(max(1.6, b - a), 2)})
    return slides, bounds


def slice_audio(audio_path: str, bounds: list[tuple[float, float]], workdir: str) -> list[str]:
    """구간마다 원본 녹음을 잘라 wav 클립으로 — cinema.build_narration_wav 가 그대로 읽는다."""
    import cinema
    ff = cinema.ffmpeg()
    clips: list[str] = []
    for i, (a, b) in enumerate(bounds):
        out = os.path.join(workdir, f"rec_{i:02d}.wav")
        r = cinema.run([ff, "-y", "-v", "error", "-ss", f"{a:.3f}", "-to", f"{b:.3f}",
                        "-i", audio_path, "-vn", "-ac", "1", "-ar", "44100",
                        "-c:a", "pcm_s16le", out], timeout=180)
        clips.append(out if (r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 1200) else "")
    return clips


# ─────────────────────────────────────────────────────────────────────────────
# 녹음 하나 → 완성본
# ─────────────────────────────────────────────────────────────────────────────
def render_from_audio(ws: str, audio_path: str, *, title: str = "", style_spec: str = "",
                      ch_key: str = "", out: str = "", max_scenes: int = 8,
                      with_images: bool = True, max_images: int = 2,
                      whisper_model: str = "", keep: bool = True) -> dict:
    import cinema
    import reel_style as RS
    ws = os.path.abspath(ws)
    audio_path = os.path.abspath(audio_path)
    if not os.path.isfile(audio_path):
        return {"ok": False, "stage": "입력", "error": f"녹음 파일 없음: {audio_path}"}
    pr = RS.probe(audio_path)
    if not pr.get("ok") or not pr.get("duration"):
        return {"ok": False, "stage": "입력", "error": "오디오 길이를 읽을 수 없음"}
    tr = RS.transcribe(audio_path, model=whisper_model)
    if not tr.get("ok"):
        return {"ok": False, "stage": "받아쓰기", "error": tr.get("error")}
    slides, bounds = build_slides(tr.get("segments") or [], float(pr["duration"]), max_scenes=max_scenes)
    if not slides:
        return {"ok": False, "stage": "받아쓰기", "error": "말이 인식되지 않았습니다 — 녹음 볼륨/길이 확인"}

    style = workspace_style(ws, style_spec)
    ch = channel_for(ch_key)
    title = title or slides[0]["head"][:40]
    outdir = os.path.join(ws, "완성본") if os.path.isdir(os.path.join(ws, "완성본")) else os.path.join(ws, "output")
    os.makedirs(outdir, exist_ok=True)
    stamp = now().strftime("%Y-%m-%d")
    out_mp4 = os.path.abspath(out) if out else os.path.join(outdir, f"{stamp}-{slugify(title)}.mp4")
    workdir = out_mp4[:-4] + "_work"
    if os.path.isdir(workdir) and not keep:
        shutil.rmtree(workdir, ignore_errors=True)
    os.makedirs(workdir, exist_ok=True)

    clips = slice_audio(audio_path, bounds, workdir)
    durs = [round(max(1.6, b - a), 2) for a, b in bounds]
    narration = {"ok": True, "clips": clips, "durs": durs, "voice": "recording",
                 "lang": tr.get("language") or "ko", "voice_source": f"whisper:{tr.get('model')}",
                 "seconds": round(sum(durs), 2)}
    script = {"id": slugify(title), "title": title, "format": "reel_studio",
              "slides": slides, "slide_sec": round(sum(durs) / len(durs), 2)}
    res = cinema.render(ch, script, out_mp4, workdir, size=SIZE, narration=narration,
                        with_narration=True, keep=keep, with_images=with_images,
                        max_images=max_images, ch_key=ch_key or "reel_studio", style=style)
    meta = {"at": now().isoformat(timespec="seconds"), "title": title, "audio": audio_path,
            "transcript": tr.get("text", ""), "language": tr.get("language"),
            "slides": slides, "bounds": bounds, "style": (style or {}).get("name"),
            "result": {k: res.get(k) for k in ("ok", "stage", "error", "seconds", "verify", "style", "audio")},
            "out": out_mp4}
    save(out_mp4[:-4] + ".meta.json", meta)
    if not res.get("ok"):
        return {"ok": False, "stage": res.get("stage"), "error": res.get("error"), "meta": out_mp4[:-4] + ".meta.json"}
    return {"ok": True, "out": out_mp4, "seconds": res.get("seconds"), "slides": len(slides),
            "transcript": tr.get("text", "")[:300], "style": (style or {}).get("name"),
            "verify": {k: res.get("verify", {}).get(k) for k in ("ok", "problems", "motion", "text_ink")},
            "render_style": res.get("style")}


# ─────────────────────────────────────────────────────────────────────────────
# 대본(script.json) 또는 한 줄 head → 완성본 (Edge TTS 내레이션)
# ─────────────────────────────────────────────────────────────────────────────
def render_from_script(ws: str, *, script: dict | None = None, script_path: str = "",
                       title: str = "", style_spec: str = "", ch_key: str = "",
                       out: str = "", tts: bool = True, with_images: bool = True,
                       max_images: int = 2, keep: bool = True) -> dict:
    import cinema
    ws = os.path.abspath(ws)
    if script_path:
        script = load(os.path.abspath(script_path), None)
    if not isinstance(script, dict) or not (script.get("slides") or []):
        return {"ok": False, "stage": "대본", "error": "script.json 에 slides 가 없습니다"}
    script = copy.deepcopy(script)
    title = title or script.get("title") or str(script["slides"][0].get("head") or "")[:40]
    script.setdefault("title", title)
    script.setdefault("id", slugify(title))
    style = workspace_style(ws, style_spec)
    ch = channel_for(ch_key)
    if not tts:
        (ch.get("audio") or {}).pop("narration", None)
    else:
        ch.setdefault("audio", {})["narration"] = True
    outdir = os.path.join(ws, "완성본") if os.path.isdir(os.path.join(ws, "완성본")) else os.path.join(ws, "output")
    os.makedirs(outdir, exist_ok=True)
    stamp = now().strftime("%Y-%m-%d")
    out_mp4 = os.path.abspath(out) if out else os.path.join(outdir, f"{stamp}-{slugify(title)}.mp4")
    workdir = out_mp4[:-4] + "_work"
    os.makedirs(workdir, exist_ok=True)
    res = cinema.render(ch, script, out_mp4, workdir, size=SIZE, narration=None,
                        with_narration=bool(tts), keep=keep, with_images=with_images,
                        max_images=max_images, ch_key=ch_key or "reel_studio", style=style)
    meta = {"at": now().isoformat(timespec="seconds"), "title": title, "slides": script["slides"],
            "style": (style or {}).get("name"),
            "result": {k: res.get(k) for k in ("ok", "stage", "error", "seconds", "verify", "style", "audio")},
            "out": out_mp4}
    save(out_mp4[:-4] + ".meta.json", meta)
    if not res.get("ok"):
        return {"ok": False, "stage": res.get("stage"), "error": res.get("error")}
    return {"ok": True, "out": out_mp4, "seconds": res.get("seconds"), "slides": len(script["slides"]),
            "style": (style or {}).get("name"),
            "verify": {k: res.get("verify", {}).get(k) for k in ("ok", "problems", "motion", "text_ink")},
            "render_style": res.get("style")}


def head_script(head: str, title: str = "") -> dict:
    """한 줄 head → 1~2장면 슬라이드(문장이 길면 . ! ? 기준으로 나눈다)."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", str(head or "").strip()) if p.strip()]
    if len(parts) > 1 and len(parts) <= 4:
        slides = [{"kicker": f"{i + 1:02d}", "head": p, "say": p, "sec": 3.4} for i, p in enumerate(parts)]
    else:
        slides = [{"kicker": "01", "head": str(head or "").strip(), "say": str(head or "").strip(), "sec": 3.6}]
    return {"title": title or slides[0]["head"][:40], "slides": slides}


# ─────────────────────────────────────────────────────────────────────────────
# 자체 시험 — 합성 참고 릴스 → 스타일 → Edge TTS 녹음 → Whisper → 완성본 검증
# ─────────────────────────────────────────────────────────────────────────────
def selftest() -> int:
    import cinema
    import reel_style as RS
    ws = tempfile.mkdtemp(prefix="reelstudio_selftest_")
    init = RS.init_workspace(ws, name="selftest")
    dirs = init["dirs"]
    checks: dict = {}
    # 1) 합성 참고 릴스 → 스타일 분석
    ref = os.path.join(dirs["style"], "ref_fast.mp4")
    checks["synth_ref"] = bool(RS.make_synthetic_ref(ref))
    an = RS.analyze_workspace(ws, name="selftest", use_gemini=False, whisper="skip", save_preset=False)
    checks["analyze"] = bool(an.get("ok"))
    # 2) '녹음.mp3' — Edge TTS 로 말 3문장을 이어 붙여 만든다(실제 사람 녹음 자리에).
    lines = ["구글 툴 하나로 릴스 편집이 끝납니다.",
             "폴더 세 칸에 참고 영상을 넣으면 스타일을 알아서 분석합니다.",
             "이제 녹음 한 문장으로 완성본이 나옵니다."]
    wd = os.path.join(dirs["source"], "_tts")
    os.makedirs(wd, exist_ok=True)
    clips = []
    for i, ln in enumerate(lines):
        c = cinema.speak(ln, os.path.join(wd, f"line{i}.mp3"), lang="ko", rate="-4%")
        checks[f"tts{i}"] = bool(c.get("ok"))
        clips.append(c.get("path") or "")
    rec = os.path.join(dirs["source"], "녹음.mp3")
    if all(clips):
        lst = os.path.join(wd, "l.txt")
        with open(lst, "w", encoding="utf-8") as f:
            for c in clips:
                f.write(f"file '{c}'\n")
        r = cinema.run([cinema.ffmpeg(), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
                        "-c:a", "libmp3lame", "-b:a", "160k", rec], timeout=180)
        checks["recording"] = r.returncode == 0 and os.path.exists(rec) and os.path.getsize(rec) > 5000
    else:
        checks["recording"] = False
    # 3) 녹음 하나 → 스타일 릴스 (Whisper tiny)
    out = None
    if checks.get("recording"):
        out = render_from_audio(ws, rec, title="구글 툴로 릴스 자동화", max_scenes=4,
                                with_images=False, whisper_model="tiny")
        checks["render"] = bool(out.get("ok"))
    else:
        checks["render"] = False
    if out and out.get("ok"):
        mp4 = out["out"]
        p = cinema.probe(mp4)
        checks["probe_h264_9x16"] = (p.get("vcodec") == "h264" and (p.get("width"), p.get("height")) == SIZE)
        checks["probe_audio_aac"] = p.get("acodec") == "aac" and p.get("achannels") == 2
        checks["duration"] = 4.0 <= float(p.get("duration") or 0) <= 62.0
        checks["verify_ok"] = bool(out["verify"].get("ok"))
        checks["style_applied"] = bool(out.get("render_style")) and out["render_style"].get("caption_bar") is True
        checks["multi_scene"] = int(out.get("slides") or 0) >= 2
        checks["transcript"] = bool(str(out.get("transcript") or "").strip())
    ok = all(checks.values())
    print(json.dumps({"ok": ok, "checks": checks, "workspace": ws,
                      "out": (out or {}).get("out"), "seconds": (out or {}).get("seconds"),
                      "slides": (out or {}).get("slides"),
                      "transcript": (out or {}).get("transcript", "")[:160],
                      "render_style": (out or {}).get("render_style")},
                     ensure_ascii=False, indent=1))
    return 0 if ok else 1


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    import reel_style as RS
    ap = argparse.ArgumentParser(description="릴스 작업실 — 녹음 하나로 우리 스타일 릴스 완성")
    sub = ap.add_subparsers(dest="cmd")
    p_i = sub.add_parser("init", help="세 칸 작업실 만들기(reel_style.py init 과 같음)")
    p_i.add_argument("workspace")
    p_i.add_argument("--name", default="")
    p_r = sub.add_parser("render", help="녹음/대본 → 완성본")
    p_r.add_argument("workspace")
    p_r.add_argument("--audio", default="", help="녹음 파일(mp3·m4a·wav) — Whisper 로 받아써 장면 분할")
    p_r.add_argument("--script", default="", help="대본 JSON(slides) — Edge TTS 내레이션")
    p_r.add_argument("--head", default="", help="한 줄 문장만으로 만들기")
    p_r.add_argument("--title", default="")
    p_r.add_argument("--style", default="", help="프리셋 이름/경로(비우면 작업실 style.json)")
    p_r.add_argument("--channel", default="", help="테마를 빌릴 채널 키(haebom_studio 등)")
    p_r.add_argument("--out", default="")
    p_r.add_argument("--max-scenes", type=int, default=8)
    p_r.add_argument("--whisper", default="", help="small(기본·정확)·base·tiny(빠름)·medium")
    p_r.add_argument("--no-tts", action="store_true")
    p_r.add_argument("--no-images", action="store_true")
    p_r.add_argument("--max-images", type=int, default=2)
    sub.add_parser("selftest", help="합성 참고 릴스→스타일→녹음→완성본 전체 시험")
    a = ap.parse_args(argv)

    if a.cmd == "init":
        print(json.dumps(RS.init_workspace(a.workspace, name=a.name), ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "render":
        if a.audio:
            out = render_from_audio(a.workspace, a.audio, title=a.title, style_spec=a.style,
                                    ch_key=a.channel, out=a.out, max_scenes=a.max_scenes,
                                    with_images=(not a.no_images), max_images=a.max_images,
                                    whisper_model=a.whisper)
        elif a.script or a.head:
            script = load(a.script, None) if a.script else head_script(a.head, a.title)
            out = render_from_script(a.workspace, script=script, script_path=a.script if a.script else "",
                                     title=a.title, style_spec=a.style, ch_key=a.channel, out=a.out,
                                     tts=(not a.no_tts), with_images=(not a.no_images),
                                     max_images=a.max_images)
        else:
            print("--audio · --script · --head 중 하나를 주세요")
            return 2
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0 if out.get("ok") else 1
    if a.cmd == "selftest":
        return selftest()
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
