#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""인스타 부계정(@hamster.711739) 고급 카드형 릴스 제작기.

2026-12-14 대표 지시(영구 반영)
  · 개인 계정(@ps._.1982)은 건드리지 않는다. 부계정만 쓴다.
  · 쿠팡 파트너스·동종 제휴 상품을 '시네마틱/카드형' 릴스로 올린다 — 싼티 나는 자막·이모지 나열 금지.
    검정·금색 팔레트, 얇은 선, 큰 제목 한 줄, 작은 정보 한 줄.
  · 오디오는 자체 생성 음악만 쓴다(인스타 라이브러리 음원은 게시물 권리를 제한한다).
  · 대가성 고지(쿠팡파트너스 활동의 일환으로 수수료를 받을 수 있음)를 화면·캡션에 반드시 넣는다.

사용
    python3 scripts/ig_reels.py --product dk07 --hook "아침이 달라지는 커피 한 잔" \
        --bg1 a.png --bg2 b.png --bgm bgm.mp3 --out deliverables/ig/xxx
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, "assets", "fonts")
DEALS = os.path.join(ROOT, "deals.html")
KST = timezone(timedelta(hours=9))

W, H = 1080, 1920
GOLD = (214, 178, 118)
INK = (246, 241, 233)
SUB = (168, 158, 142)

DISCLOSURE = "쿠팡파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."


def now() -> datetime:
    return datetime.now(KST)


def ffmpeg() -> str:
    return shutil.which("ffmpeg") or "ffmpeg"


def ffprobe() -> str:
    return shutil.which("ffprobe") or "ffprobe"


def run(args: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"실패: {' '.join(args)[:160]}\n{p.stderr[-1200:]}")
    return p


def product(pid: str) -> dict:
    h = open(DEALS, encoding="utf-8").read()
    m = re.search(rf'<article class="card" id="{re.escape(pid)}">(.*?)</article>', h, re.S)
    if not m:
        raise SystemExit(f"상품 없음: {pid}")
    c = m.group(1)
    title = re.sub(r"<[^>]+>", "", re.search(r"<h4>(.*?)</h4>", c, re.S).group(1)).strip()
    price = re.search(r'data-nh-price="([^"]+)"', c).group(1)
    link = re.search(r'href="(https://link\.coupang\.com[^"]+)"', c).group(1)
    cat = re.search(r'data-nh-cat="([^"]+)"', c)
    origin = re.search(r'data-nh-origin="([^"]+)"', c)
    was = re.search(r'data-vars=\'\{"pct":"(\d+)","price":"([^"]+)"\}\'', c)
    return {"id": pid, "title": title, "price": price, "link": link,
            "category": cat.group(1) if cat else "", "origin": origin.group(1) if origin else "",
            "pct": was.group(1) if was else "", "was": was.group(2) if was else ""}


def font(name: str, size: int):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def shade(img: Image.Image, strength: float = 0.86) -> Image.Image:
    """아래로 갈수록 어두워지는 막 — 사진 위 흰 글자가 읽히게."""
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    start = int(img.size[1] * 0.30)
    for y in range(start, img.size[1]):
        a = int(255 * strength * ((y - start) / max(1, img.size[1] - start)) ** 1.15)
        d.line([(0, y), (img.size[0], y)], fill=(4, 4, 6, a))
    # 위쪽도 살짝 덮는다 — 밝은 사진에서 Kickstarter·제목 글자가 묻히지 않게.
    top = int(img.size[1] * 0.30)
    for y in range(0, top):
        a = int(150 * strength * ((top - y) / max(1, top)) ** 1.1)
        if a <= 0:
            continue
        d.line([(0, y), (img.size[0], y)], fill=(4, 4, 6, a))
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def card(bg: str, out: str, *, kicker: str = "", head: str = "", lines: list[str] | None = None,
         chip: str = "", footer: str = "", head_size: int = 92) -> str:
    img = Image.open(bg).convert("RGB")
    # 9:16 크롭
    w, h = img.size
    target = W / H
    if w / h > target:
        nw = int(h * target)
        img = img.crop(((w - nw) // 2, 0, (w + nw) // 2, h))
    else:
        nh = int(w / target)
        img = img.crop((0, (h - nh) // 2, w, (h + nh) // 2))
    img = img.resize((W, H), Image.LANCZOS)
    img = shade(img)
    d = ImageDraw.Draw(img)

    y = 240
    if kicker:
        d.text((84, y), kicker, font=font("IBMPlexSansKR-Regular.ttf", 34), fill=GOLD)
        d.line([(84, y + 56), (84 + 64, y + 56)], fill=GOLD, width=3)
        y += 120
    for line in (head.split("\n") if head else []):
        d.text((84, y), line, font=font("IBMPlexSansKR-Bold.ttf", head_size), fill=INK)
        y += int(head_size * 1.24)
    if chip:
        cf = font("IBMPlexSansKR-Regular.ttf", 30)
        cw = d.textlength(chip, font=cf)
        d.rounded_rectangle([84, y + 18, 84 + cw + 44, y + 74], radius=28, outline=GOLD, width=2)
        d.text((84 + 22, y + 28), chip, font=cf, fill=GOLD)
        y += 104
    for ln in (lines or []):
        d.text((84, y + 16), ln, font=font("IBMPlexSansKR-Regular.ttf", 40), fill=SUB)
        y += 64
    if footer:
        ff = font("IBMPlexSansKR-Regular.ttf", 25)
        words, line, rows = footer.split(" "), "", []
        for w_ in words:
            trial = (line + " " + w_).strip()
            if d.textlength(trial, font=ff) > W - 168:
                rows.append(line)
                line = w_
            else:
                line = trial
        if line:
            rows.append(line)
        fy = H - 150 - (len(rows) - 1) * 34
        for r in rows:
            d.text((84, fy), r, font=ff, fill=(158, 150, 136))
            fy += 34
    d.text((W - 84, H - 232), "@hamster.711739", font=font("IBMPlexSansKR-Regular.ttf", 28),
           fill=(178, 170, 156), anchor="ra")
    img.save(out, "PNG")
    return out


def auto_bgm(hook: str, point: str, p: dict, workdir: str, seconds: float) -> tuple[str, str]:
    """--bgm 을 안 주면 주제로 분위기를 골라 자체 합성 BGM 을 만든다(2026-12-16)."""
    try:
        import bgm_library as BG
        text = " ".join([hook or "", point or "", str(p.get("category") or ""), str(p.get("title") or "")])
        mood = BG.pick_mood(text, category=str(p.get("category") or ""), default="life_bright")
        out = os.path.join(workdir, f"bgm-{mood}.wav")
        bt = BG.build_track(mood, seconds, out)
        if bt.get("ok"):
            return out, mood
    except Exception as exc:                              # noqa: BLE001
        print(f"[ig] BGM 자동 선택 실패({type(exc).__name__}: {exc})")
    return "", ""


def build(imgs: list[str], seconds: list[float], bgm: str, out: str, workdir: str) -> str:
    segs = []
    for i, (p, sec) in enumerate(zip(imgs, seconds)):
        s = os.path.join(workdir, f"seg{i}.mp4")
        fps = 30
        frames = int(sec * fps)
        vf = (f"zoompan=z='1.02+0.06*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d={frames}:s={W}x{H}:fps={fps},fade=t=in:st=0:d=0.35,"
              f"fade=t=out:st={max(0.0, sec - 0.35):.2f}:d=0.35,format=yuv420p")
        run([ffmpeg(), "-v", "error", "-y", "-loop", "1", "-i", p, "-t", f"{sec:.2f}",
             "-vf", vf, "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", s])
        segs.append(s)
    lst = os.path.join(workdir, "list.txt")
    with open(lst, "w") as f:
        for s in segs:
            f.write(f"file '{os.path.abspath(s)}'\n")
    silent = os.path.join(workdir, "silent.mp4")
    run([ffmpeg(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent])
    total = sum(seconds)
    # 2026-12-16 — 단순 loudnorm 한 번(-16)에서 loudnorm 2패스(-14 LUFS)로. 내레이션은 없는 릴스.
    aud_in = os.path.join(workdir, "audio_in.wav")
    run([ffmpeg(), "-v", "error", "-y", "-stream_loop", "-1", "-i", bgm, "-t", f"{total:.2f}",
         "-af", (f"afade=t=in:st=0:d=0.4,afade=t=out:st={max(0.0, total - 1.0):.2f}:d=1.0,"
                 "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"),
         "-ac", "2", "-c:a", "pcm_s16le", aud_in])
    aud_out = os.path.join(workdir, "audio_master.wav")
    aud = aud_in
    try:
        import bgm_library as BG
        mst = BG.master(aud_in, aud_out, target_i=-14.0, tp=-1.2, lra=11.0)
        if mst.get("ok"):
            aud = aud_out
    except Exception:                                     # noqa: BLE001
        pass
    run([ffmpeg(), "-v", "error", "-y", "-i", silent, "-i", aud,
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
         "-t", f"{total:.2f}", out])
    return out


def verify(path: str) -> dict:
    d = json.loads(run([ffprobe(), "-v", "error", "-show_entries", "format=duration",
                        "-show_entries", "stream=codec_type,codec_name,width,height",
                        "-of", "json", path]).stdout)
    st = {(s.get("codec_type"), s.get("codec_name")) for s in d.get("streams", [])}
    problems = []
    if ("video", "h264") not in st:
        problems.append("h264 영상 없음")
    if not any(k[0] == "audio" for k in st):
        problems.append("오디오 없음")
    dur = float(d.get("format", {}).get("duration") or 0)
    if not (3 <= dur <= 90):
        problems.append(f"길이 범위 밖: {dur:.1f}s")
    # 2026-12-16 — 음량(-14 LUFS)·무음 구간(silencedetect) 게이트: 무음 릴스는 발행 차단.
    gate: dict = {}
    try:
        import bgm_library as BG
        gate = BG.audio_gate(path, target=-14.0, tol=2.5, max_silence=1.5, max_silence_ratio=0.25)
        if not gate.get("ok"):
            problems += [f"음량·무음 게이트: {x}" for x in (gate.get("problems") or [])]
    except Exception:                                     # noqa: BLE001
        gate = {}
    return {"ok": not problems, "problems": problems, "duration": round(dur, 2),
            "streams": sorted(st), "audio_gate": gate}


def main() -> int:
    ap = argparse.ArgumentParser(description="인스타 부계정 카드형 릴스")
    ap.add_argument("--product", required=True, help="deals.html 의 카드 id (예: dk07)")
    ap.add_argument("--hook", required=True)
    ap.add_argument("--point", default="", help="두 번째 장면 한 줄")
    ap.add_argument("--bg1", required=True)
    ap.add_argument("--bg2", required=True)
    ap.add_argument("--bgm", default="", help="직접 준 음원(비우면 주제로 분위기 BGM 자동 선택)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--caption-file", default="")
    a = ap.parse_args()

    a.hook = a.hook.replace("\\n", "\n")
    a.point = a.point.replace("\\n", "\n")
    p = product(a.product)
    outdir = os.path.abspath(a.out)
    os.makedirs(outdir, exist_ok=True)
    wd = os.path.join(outdir, "_work")
    os.makedirs(wd, exist_ok=True)

    name = re.sub(r",.*$", "", p["title"]).strip()
    cards = [
        card(a.bg1, os.path.join(wd, "c0.png"), kicker="오늘의 직구", head=a.hook, head_size=96,
             chip=f"{p['origin']} 직구 · {p['category']}"),
        card(a.bg2, os.path.join(wd, "c1.png"), kicker="고른 이유", head=a.point or "한 번 사면 오래 쓰는 것",
             head_size=84, lines=[]),
        card(a.bg2, os.path.join(wd, "c2.png"), kicker="가격", head=p["price"],
             lines=[name, (f"정가 {p['was']} · {p['pct']}% 할인" if p["was"] else "")],
             head_size=130),
        card(a.bg1, os.path.join(wd, "c3.png"), kicker="쿠팡에서 보기",
             head="프로필 링크 →\n쿠팡 직구", head_size=88,
             footer=DISCLOSURE),
    ]
    reel = os.path.join(outdir, "reel-1080x1920.mp4")
    bgm, mood = a.bgm, "given"
    if not bgm:
        bgm, mood = auto_bgm(a.hook, a.point, p, wd, 12.2)
        if not bgm:
            raise SystemExit("BGM 없음 — --bgm 을 주거나 bgm_library 가 동작해야 합니다")
    build(cards, [2.6, 3.2, 3.2, 3.2], os.path.abspath(bgm), reel, wd)
    v = verify(reel)

    caption = "\n".join([
        a.hook, "",
        f"· {name}",
        f"· {p['price']}" + (f" (정가 {p['was']} · {p['pct']}% 할인)" if p["was"] else ""),
        f"· {p['origin']} 직구 · {p['category']}",
        "",
        "프로필 링크에서 바로 볼 수 있어요.",
        f"제품 링크: {p['link']}",
        "",
        DISCLOSURE,
        "",
        "#직구 #쿠팡추천 #쿠팡파트너스 #생활템 #커피추천 #직구꿀템",
    ])
    with open(os.path.join(outdir, "caption.txt"), "w", encoding="utf-8") as f:
        f.write(caption + "\n")
    meta = {"made_at": now().isoformat(timespec="seconds"), "product": p, "hook": a.hook,
            "point": a.point, "reel": reel, "verify": v, "caption": caption,
            "bgm": {"mood": mood, "path": bgm},
            "disclosure": DISCLOSURE, "account": "@hamster.711739"}
    with open(os.path.join(outdir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": v["ok"], "reel": reel, "seconds": v["duration"], "problems": v["problems"],
                      "caption": caption[:200]}, ensure_ascii=False))
    return 0 if v["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
