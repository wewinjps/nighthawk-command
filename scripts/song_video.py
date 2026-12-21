#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""해피트리Music 창작곡 → 롱폼(3~4분) + 훅 쇼츠 영상 제작기.

2026-12-14 대표 지시(영구 반영) · 2026-12-21 #56929 통합
  · 3~4분 트렌디 창작곡(롱폼)과 같은 곡의 훅 쇼츠 역할은 해피트리Music 으로 합쳤다
    (기존 elysian 의 음악 역할을 해피트리Music 으로 통합 — elysian 은 글로벌 AI 미스터리 숏폼으로 개편).
  · 곡은 `music` 명령으로 100% 새로 생성한 것만 쓴다(외부 음원·샘플·커버 0).
    생성물의 저작권은 대표(사용자)에게 귀속되고, 상업화(광고·유료 판매·OST)가 가능하다.
  · 영상은 생성 이미지 + 천천히 움직이는 카메라(Ken Burns) + 타이틀/엔드 카드로 만든다.
    무음·정지 영상 금지: 오디오는 loudnorm(-14 LUFS, TP -1dB)을 통과해야 한다.

사용
    python3 scripts/song_video.py \
        --song deliverables/.../happytree-stay.mp3 --title "Stay" \
        --images a.png b.png c.png --lyric "Stay, stay — let the world go loud" \
        --out deliverables/youtube/2026-12-21/happytree-stay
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
FONTS = os.path.join(ROOT, "assets", "fonts")
KST = timezone(timedelta(hours=9))

PROFILE = {
    "happytree_music": {
        "name": "해피트리Music", "handle": "@해피트리music",
        "bg_top": (11, 16, 38), "bg_bottom": (4, 6, 15),
        "accent": (255, 207, 138), "ink": (242, 244, 255), "ink_sub": (168, 176, 208),
        "font_head": "IBMPlexSansKR-Bold.ttf", "font_body": "IBMPlexSansKR-Regular.ttf",
    }
}
# 옛 이름 — elysian 음악 역할을 합치기 전 호출과 호환한다(새 기본값은 happytree_music).
PROFILE["elysian"] = PROFILE["happytree_music"]


def now() -> datetime:
    return datetime.now(KST)


def ffmpeg() -> str:
    return shutil.which("ffmpeg") or "ffmpeg"


def ffprobe() -> str:
    return shutil.which("ffprobe") or "ffprobe"


def run(args: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"실패: {' '.join(args)[:200]}\n{p.stderr[-1500:]}")
    return p


def probe(path: str) -> dict:
    out = run([ffprobe(), "-v", "error", "-show_entries",
               "format=duration", "-show_entries", "stream=codec_type,codec_name,width,height",
               "-of", "json", path]).stdout
    return json.loads(out or "{}")


def font(name: str, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def gradient(w: int, h: int, top, bot) -> Image.Image:
    img = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    return img


def ramp(w: int, h: int, color, p: float = 0.55) -> Image.Image:
    """아래쪽이 어두워지는 그라데이션 마스크 — 사진 위 글자가 읽히게."""
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    start = int(h * (1 - p))
    for y in range(start, h):
        a = int(255 * ((y - start) / max(1, h - start)) ** 1.4)
        d.line([(0, y), (w, y)], fill=a)
    return img


def title_card(prof: dict, title: str, subtitle: str, out: str, size=(1920, 1080)) -> str:
    W, H = size
    img = gradient(W, H, prof["bg_top"], prof["bg_bottom"])
    # 은은한 빛 번짐
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W * 0.55, -H * 0.35, W * 1.15, H * 0.55], fill=tuple(int(c * 0.55) for c in prof["accent"]))
    glow = glow.filter(ImageFilter.GaussianBlur(180))
    img = Image.blend(img, Image.blend(img, glow, 0.6), 0.55)
    d = ImageDraw.Draw(img)
    d.text((W // 2, H // 2 - 120), prof["name"], font=font(prof["font_body"], 40),
           fill=prof["accent"], anchor="mm")
    d.text((W // 2, H // 2 - 10), title, font=font(prof["font_head"], 132), fill=prof["ink"], anchor="mm")
    d.line([(W // 2 - 70, H // 2 + 84), (W // 2 + 70, H // 2 + 84)], fill=prof["accent"], width=4)
    d.text((W // 2, H // 2 + 132), subtitle, font=font(prof["font_body"], 40),
           fill=prof["ink_sub"], anchor="mm")
    d.text((W // 2, H - 90), "original song · 100% created for this channel", font=font(prof["font_body"], 28),
           fill=(120, 110, 150), anchor="mm")
    img.save(out)
    return out


def end_card(prof: dict, out: str, size=(1920, 1080)) -> str:
    W, H = size
    img = gradient(W, H, prof["bg_bottom"], prof["bg_top"])
    d = ImageDraw.Draw(img)
    d.text((W // 2, H // 2 - 60), prof["name"], font=font(prof["font_head"], 84), fill=prof["ink"], anchor="mm")
    d.text((W // 2, H // 2 + 30), "new original songs every week", font=font(prof["font_body"], 40),
           fill=prof["ink_sub"], anchor="mm")
    d.text((W // 2, H // 2 + 110), prof["handle"], font=font(prof["font_body"], 34),
           fill=prof["accent"], anchor="mm")
    img.save(out)
    return out


def segment(img_path: str, seconds: float, out: str, size=(1920, 1080), fps: int = 30,
            zoom_in: bool = True) -> str:
    W, H = size
    frames = max(1, int(round(seconds * fps)))
    z0, z1 = (1.0, 1.12) if zoom_in else (1.12, 1.0)
    vf = (
        f"scale={int(W * 1.6)}:-2,"
        f"zoompan=z='{z0}+({z1}-{z0})*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:s={W}x{H}:fps={fps},"
        f"fade=t=in:st=0:d=0.6,fade=t=out:st={max(0.0, seconds - 0.6):.2f}:d=0.6,format=yuv420p"
    )
    run([ffmpeg(), "-v", "error", "-y", "-loop", "1", "-i", img_path, "-t", f"{seconds:.2f}",
         "-vf", vf, "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out])
    return out


def concat(segments: list[str], out: str, workdir: str) -> str:
    lst = os.path.join(workdir, "segments.txt")
    with open(lst, "w") as f:
        for s in segments:
            f.write(f"file '{os.path.abspath(s)}'\n")
    run([ffmpeg(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
         "-c", "copy", out])
    return out


def mux(video: str, audio: str, out: str, *, lead_in: float = 6.0, total: float | None = None) -> str:
    """영상 + 곡. 타이틀 카드 뒤로 곡이 시작하도록 lead_in 만큼 앞에 무음을 둔다."""
    af = (f"adelay={int(lead_in * 1000)}|{int(lead_in * 1000)},"
          "loudnorm=I=-14:TP=-1:LRA=11,"
          "afade=t=in:st=0:d=1.0")
    args = [ffmpeg(), "-v", "error", "-y", "-i", video, "-i", audio, "-filter_complex",
            f"[1:a]{af}[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
    if total:
        args += ["-t", f"{total:.2f}"]
    args.append(out)
    run(args)
    return out


def lyric_overlay(prof: dict, title: str, lyric: str, out: str, size=(1080, 1920)) -> str:
    """쇼츠용 투명 오버레이 — 아래를 어둡게 깔고 곡 제목·훅 가사·채널명을 올린다."""
    W, H = size
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    start = int(H * 0.55)
    for y in range(start, H):
        a = int(215 * ((y - start) / max(1, H - start)) ** 1.2)
        sd.line([(0, y), (W, y)], fill=(6, 4, 14, a))
    img = Image.alpha_composite(img, shade)
    d = ImageDraw.Draw(img)
    d.text((W // 2, H - 470), prof["name"], font=font(prof["font_body"], 34), fill=prof["accent"] + (255,), anchor="mm")
    d.text((W // 2, H - 380), title, font=font(prof["font_head"], 96), fill=prof["ink"] + (255,), anchor="mm")
    if lyric:
        d.text((W // 2, H - 268), lyric, font=font(prof["font_head"], 44), fill=prof["ink"] + (255,), anchor="mm")
    d.text((W // 2, H - 170), prof["handle"], font=font(prof["font_body"], 34), fill=prof["ink_sub"] + (255,), anchor="mm")
    img.save(out)
    return out


def shorts_cut(img_path: str, audio: str, out: str, *, start: float, seconds: float,
               prof: dict, title: str, lyric: str, size=(1080, 1920)) -> str:
    W, H = size
    ov = lyric_overlay(prof, title, lyric, out.replace(".mp4", "-overlay.png"), size=size)
    fps = 30
    frames = int(seconds * fps)
    base = (f"[0:v]scale={W}:-2,zoompan=z='1.0+0.14*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={frames}:s={W}x{H}:fps={fps},format=rgba[bg];[bg][1:v]overlay=0:0:format=auto,format=yuv420p[v]")
    af = f"atrim=start={start}:duration={seconds},asetpts=PTS-STARTPTS,loudnorm=I=-14:TP=-1:LRA=11"
    run([ffmpeg(), "-v", "error", "-y", "-loop", "1", "-i", img_path, "-loop", "1", "-i", ov,
         "-i", audio, "-t", f"{seconds:.2f}", "-filter_complex", base + f";[2:a]{af}[a]",
         "-map", "[v]", "-map", "[a]", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "20", "-c:a", "aac", "-b:a", "192k", out])
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="해피트리Music 창작곡 → 롱폼 + 쇼츠")
    ap.add_argument("--song", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--subtitle", default="original song")
    ap.add_argument("--images", nargs="+", required=True)
    ap.add_argument("--lyric", default="")
    ap.add_argument("--profile", default="happytree_music")
    ap.add_argument("--shorts-start", type=float, default=38.0)
    ap.add_argument("--shorts-seconds", type=float, default=32.0)
    ap.add_argument("--out", required=True, help="출력 폴더")
    a = ap.parse_args()

    prof = PROFILE[a.profile]
    outdir = os.path.abspath(a.out)
    os.makedirs(outdir, exist_ok=True)
    song = probe(a.song)
    dur = float(song.get("format", {}).get("duration") or 0)
    if dur < 120:
        print(json.dumps({"ok": False, "error": f"곡이 너무 짧다: {dur:.1f}s"}, ensure_ascii=False))
        return 1

    wd = os.path.join(outdir, "_work")
    os.makedirs(wd, exist_ok=True)
    intro = title_card(prof, a.title, a.subtitle, os.path.join(wd, "intro.png"))
    outro = end_card(prof, os.path.join(wd, "outro.png"))

    imgs = a.images[:]
    body = max(30.0, dur - 12.0) / len(imgs)          # 곡 길이에 맞춰 사진 구간을 나눈다
    segs = [segment(intro, 6.0, os.path.join(wd, "s_intro.mp4"))]
    for i, im in enumerate(imgs):
        segs.append(segment(os.path.abspath(im), body, os.path.join(wd, f"s_{i}.mp4"), zoom_in=(i % 2 == 0)))
    segs.append(segment(outro, 6.0, os.path.join(wd, "s_outro.mp4"), zoom_in=False))
    silent = concat(segs, os.path.join(wd, "silent.mp4"), wd)

    longform = os.path.join(outdir, "longform-1080p.mp4")
    mux(silent, a.song, longform, lead_in=6.0)

    shorts = ""
    if a.lyric:
        shorts = shorts_cut(os.path.abspath(imgs[-1]), a.song,
                            os.path.join(outdir, "shorts-1080x1920.mp4"),
                            start=a.shorts_start, seconds=a.shorts_seconds,
                            prof=prof, title=a.title, lyric=a.lyric)

    meta = {"made_at": now().isoformat(timespec="seconds"), "song": os.path.abspath(a.song),
            "song_seconds": round(dur, 2), "longform": longform, "shorts": shorts,
            "probe_longform": probe(longform), "probe_shorts": probe(shorts) if shorts else {},
            "title": a.title, "lyric": a.lyric, "profile": a.profile}
    with open(os.path.join(outdir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": True, "longform": longform, "shorts": shorts,
                      "longform_seconds": meta["probe_longform"].get("format", {}).get("duration"),
                      "shorts_seconds": meta["probe_shorts"].get("format", {}).get("duration")},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
