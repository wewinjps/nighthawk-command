#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""해피트리Music 롱폼(수면·명상·힐링) 제작기 — 30분 트랙 × 6 = 3시간 재생목록.

2026-12-14 대표 지시(영구 반영)
  · 해피트리Music 은 수면·명상·힐링 롱폼을 꾸준히 올리고, 롱폼으로 유입을 끄는 쇼츠도 계속 낸다.
  · 롱폼은 30분 단위 트랙으로 만들고 같은 제목 규칙('3 Hours Rain' 등)으로 재생목록에 묶는다.
  · 오디오는 저장소가 직접 합성한다(외부 음원 0 → 저작권·Content ID 문제 0).
    무음 금지: 합성 후 loudnorm 으로 레벨을 확인한다.

사용
    python3 scripts/longform_ambient.py --minutes 30 --title "3 AM Rain — Sleep in 30 Minutes" \
        --style ambient_night --out deliverables/.../happytree-30min
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
FONTS = os.path.join(ROOT, "assets", "fonts")
KST = timezone(timedelta(hours=9))


def now() -> datetime:
    return datetime.now(KST)


def ffmpeg() -> str:
    return shutil.which("ffmpeg") or "ffmpeg"


def ffprobe() -> str:
    return shutil.which("ffprobe") or "ffprobe"


def run(args: list[str], timeout: int = 3600) -> subprocess.CompletedProcess:
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"실패: {' '.join(args)[:160]}\n{p.stderr[-1200:]}")
    return p


def probe(path: str) -> dict:
    return json.loads(run([ffprobe(), "-v", "error", "-show_entries", "format=duration",
                           "-show_entries", "stream=codec_type,codec_name,width,height",
                           "-of", "json", path]).stdout or "{}")


def font(name: str, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def backdrop(path: str, title: str, minutes: int) -> str:
    """밤하늘 그라데이션 + 아주 느린 구름 — 30분을 버티는 조용한 화면."""
    W, H = 2400, 1350
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    top, bot = (11, 16, 38), (4, 6, 15)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W * 0.52, -H * 0.5, W * 1.2, H * 0.6], fill=(58, 44, 96))
    gd.ellipse([-W * 0.25, H * 0.55, W * 0.45, H * 1.35], fill=(28, 34, 62))
    glow = glow.filter(ImageFilter.GaussianBlur(220))
    img = Image.blend(img, glow, 0.55)
    d = ImageDraw.Draw(img)
    # 글자는 '처음 잘리는 창(1920×1080)'의 중앙에 둔다 — 30분 동안 아주 조금씩 밀린다.
    cx, cy = 1920 // 2, 1080 // 2
    d.text((cx, cy - 40), title.split("—")[0].strip(), font=font("NanumGothic-Bold.ttf", 86),
           fill=(242, 244, 255), anchor="mm")
    d.text((cx, cy + 52), f"{minutes} minutes · no ads in the middle", font=font("NanumGothic-Regular.ttf", 36),
           fill=(168, 176, 208), anchor="mm")
    d.text((cx, 1080 - 96), "HAPPYTREE MUSIC · @해피트리music", font=font("NanumGothic-Regular.ttf", 28),
           fill=(120, 128, 160), anchor="mm")
    img.save(path)
    return path


def beds(style: str, minutes: int, workdir: str, chunk_min: int = 5) -> list[str]:
    import yt_channels as Y
    out = []
    total = int(minutes * 60)
    done = 0
    i = 0
    while done < total:
        sec = min(chunk_min * 60, total - done)
        p = os.path.join(workdir, f"bed{i}.wav")
        Y.synth_audio(style, sec, p, gain_db=-6.0, seed=711739 + i * 17)
        out.append(p)
        done += sec
        i += 1
    return out


def crossfade_audio(parts: list[str], out: str) -> str:
    """5분 베드를 2초 크로스페이드로 이어 붙인다 — 30분 내내 끊김 없이."""
    if len(parts) == 1:
        run([ffmpeg(), "-v", "error", "-y", "-i", parts[0], "-af",
             "loudnorm=I=-18:TP=-2:LRA=8", out])
        return out
    args = [ffmpeg(), "-v", "error", "-y"]
    for p in parts:
        args += ["-i", p]
    fc = []
    prev = "[0:a]"
    for i in range(1, len(parts)):
        tag = f"[x{i}]"
        fc.append(f"{prev}[{i}:a]acrossfade=d=2:c1=tri:c2=tri{tag}")
        prev = tag
    fc.append(f"{prev}loudnorm=I=-18:TP=-2:LRA=8[aout]")
    args += ["-filter_complex", ";".join(fc), "-map", "[aout]", "-c:a", "aac", "-b:a", "160k", out]
    run(args)
    return out


def build_video(image: str, audio: str, out: str, seconds: float, chunk: int = 300) -> str:
    """5분 조각으로 인코딩한 뒤 이어 붙인다.

    30분을 한 번에 인코딩하면 프레임 버퍼가 쌓여 프로세스가 죽는다(실측 Killed).
    조각마다 인코더를 새로 띄우면 메모리가 초기화되고, concat -c copy 로 붙이면 화질 손실도 없다.
    """
    fps = 24
    segs = []
    n = int((seconds + chunk - 1) // chunk)
    for i in range(n):
        start = i * chunk
        dur = min(chunk, seconds - start)
        seg = os.path.join(os.path.dirname(out), f"_work/v{i}.mp4")
        vf = (f"crop=1920:1080:x='(iw-1920)*(t+{start:.0f})/{seconds:.0f}':"
              f"y='(ih-1080)*(t+{start:.0f})/{seconds:.0f}',fps={fps},format=yuv420p")
        run([ffmpeg(), "-v", "error", "-y", "-loop", "1", "-i", image,
             "-ss", f"{start:.2f}", "-t", f"{dur:.2f}", "-i", audio,
             "-vf", vf, "-map", "0:v", "-map", "1:a", "-t", f"{dur:.2f}",
             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "27",
             "-c:a", "aac", "-b:a", "128k", seg], timeout=1800)
        segs.append(seg)
    lst = os.path.join(os.path.dirname(out), "_work/video-list.txt")
    with open(lst, "w") as f:
        for sg in segs:
            f.write(f"file '{os.path.abspath(sg)}'\n")
    run([ffmpeg(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="해피트리Music 롱폼 제작")
    ap.add_argument("--minutes", type=int, default=30)
    ap.add_argument("--title", required=True)
    ap.add_argument("--style", default="ambient_night")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    outdir = os.path.abspath(a.out)
    wd = os.path.join(outdir, "_work")
    os.makedirs(wd, exist_ok=True)
    seconds = a.minutes * 60

    bg = backdrop(os.path.join(wd, "bg.png"), a.title, a.minutes)
    parts = [p for p in (os.path.join(wd, f"bed{i}.wav") for i in range(64))
             if os.path.exists(p) and os.path.getsize(p) > 1000]
    if len(parts) * 300 < a.minutes * 60:                 # 없거나 모자라면 새로 합성
        parts = beds(a.style, a.minutes, wd)
    amb = os.path.join(wd, "ambient.m4a")
    crossfade_audio(parts, amb)

    mp4 = os.path.join(outdir, f"happytree-{a.minutes}min-1080p.mp4")
    build_video(bg, amb, mp4, seconds)
    pr = probe(mp4)
    dur = float(pr.get("format", {}).get("duration") or 0)
    v = [s for s in pr.get("streams", []) if s.get("codec_type") == "video"]
    au = [s for s in pr.get("streams", []) if s.get("codec_type") == "audio"]
    ok = bool(v and au and dur >= seconds * 0.98)
    meta = {"made_at": now().isoformat(timespec="seconds"), "title": a.title, "minutes": a.minutes,
            "style": a.style, "video": mp4, "duration": dur,
            "streams": [(s.get("codec_type"), s.get("codec_name"), s.get("width"), s.get("height")) for s in pr.get("streams", [])]}
    with open(os.path.join(outdir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": ok, "video": mp4, "duration": round(dur, 1), "meta": meta["streams"]},
                     ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
