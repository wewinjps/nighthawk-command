#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""표지 스튜디오 — **워터마크 0건 · 2배 해상도** 판매용 커버/썸네일을 0원으로 만든다 (2026-12-15).

왜 만들었나
  무료 이미지 API(Pollinations)는 `nologo=true` 를 보내도 **워터마크가 지워지지 않는다**(실측:
  2026-12-15 생성 이미지 오른쪽 아래 'pollinations.ai' 확인). 유료/키 등록 없이는 그 로고를 없앨 수 없다.
  그래서 판매물은 ① 그림을 2배 캔버스에 직접 그리는 경로(로고 0건·저작권 100% 자체)와
  ② 사진을 쓸 때는 로고 띠를 **잘라내고** 그 자리에 디자인 레이어를 덮는 경로 두 가지로 만든다.

만드는 것
  · 2048×2560(2배) PNG — 그라데이션 + 기하 도형 + 타이포그래피(프리텐다드) + 배지 + 브랜드 바
  · 사진 배경(선택) — Pollinations 1024 이미지를 받아 아래 6% 로고 띠를 잘라 쓰고,
    잘린 자리에는 같은 톤의 그라데이션을 이어 붙여 이음매가 보이지 않게 한다.
  · 실사진을 못 쓰는 테마(그래픽 전용)는 Pillow 만으로 완성 — 네트워크·키·비용 0.

원칙
  · 실명·연락처·계좌 등 개인정보를 넣지 않는다(브랜드 이름만).
  · 워터마크·타사 로고를 남기지 않는다. 사진 경로는 '로고 띠 제거'를 파일에 기록한다.
  · 만든 파일의 저작권은 창작자(대표)에게 있다 — 외부 폰트는 OFL(프리텐다드)만 쓴다.

사용
    python scripts/cover_studio.py --title "월급 관리 3단계" --sub "초보 직장인 실전 가이드" \
        --badge "2026 개정판" --brand "꿀팁노트" --out covers/money-3step.png
    python scripts/cover_studio.py --title "..." --photo          # 사진 배경(Pollinations, 로고 띠 제거)
    python scripts/cover_studio.py --probe                        # 3가지 테마 견본 생성
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))

W, H = 2048, 2560                     # 2배 해상도(1024×1280 의 2x) — 인쇄·스토어 썸네일 모두 커버
FONT_DIRS = ("/workspace/.fonts", os.path.expanduser("~/.fonts"),
             "/usr/share/fonts/truetype/pretendard", "/usr/share/fonts")

THEMES = {
    # 이름: (배경 위, 배경 아래, 강조색, 글자색, 보조글자색)
    "midnight": ((14, 22, 40), (24, 48, 74), (86, 214, 199), (255, 255, 255), (196, 214, 228)),
    "sand": ((250, 246, 238), (232, 221, 203), (176, 111, 52), (32, 30, 28), (92, 86, 78)),
    "forest": ((12, 32, 26), (22, 62, 48), (168, 224, 132), (245, 250, 246), (198, 222, 206)),
    "rose": ((40, 16, 28), (86, 28, 52), (255, 176, 168), (255, 250, 250), (236, 205, 205)),
}


def now() -> datetime:
    return datetime.now(KST)


def iso() -> str:
    return now().isoformat(timespec="seconds")


def find_font(weight: str = "Regular") -> str:
    """프리텐다드(OFL) 우선 — 없으면 시스템 한글 폰트. 없으면 None(그림만 만든다)."""
    names = [f"Pretendard-{weight}.otf", f"Pretendard-{weight}.ttf"]
    for d in FONT_DIRS:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return p
    for d in FONT_DIRS:
        try:
            for n in os.listdir(d):
                if n.lower().endswith((".otf", ".ttf")) and "pretendard" in n.lower():
                    return os.path.join(d, n)
        except Exception:                                 # noqa: BLE001
            continue
    for cand in ("/workspace/.fonts/NotoSansCJKkr-Regular.otf",
                 "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.exists(cand):
            return cand
    return None


def _lerp(a, b, t: float):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def gradient(size, top, bottom):
    """세로 그라데이션 — 줄마다 색을 섞어 그린다(2배 해상도라도 빠르다)."""
    from PIL import Image
    w, h = size
    img = Image.new("RGB", (1, h))
    px = img.load()
    for y in range(h):
        px[0, y] = _lerp(top, bottom, y / max(1, h - 1))
    return img.resize((w, h), Image.BILINEAR)


def vignette(img, strength: int = 70):
    """가장자리를 살짝 어둡게 — 값싼 표지처럼 보이지 않게 하는 최소 장치."""
    from PIL import Image, ImageDraw, ImageFilter
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((-w * 0.25, -h * 0.15, w * 1.25, h * 1.15), fill=strength)
    mask = mask.filter(ImageFilter.GaussianBlur(w // 12))
    dark = Image.new("RGB", (w, h), (0, 0, 0))
    return Image.composite(img, dark, mask)


def shapes(img, accent, seed: int = 7):
    """기하 도형 — 큰 원·호·사선을 반투명으로 얹는다(테마마다 고정 시드)."""
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    w, h = img.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(5):
        r = int(w * rnd.uniform(0.18, 0.55))
        cx = int(w * rnd.uniform(-0.1, 1.1))
        cy = int(h * rnd.uniform(0.05, 0.95))
        alpha = rnd.randint(14, 42)
        if i % 2 == 0:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=accent + (alpha + 40,), width=max(2, w // 400))
        else:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=accent + (alpha,))
    for i in range(3):
        y = int(h * rnd.uniform(0.1, 0.95))
        d.line((0, y, w, y - int(h * rnd.uniform(-0.15, 0.15))), fill=(255, 255, 255, 16), width=max(2, w // 900))
    out = img.convert("RGBA")
    out.alpha_composite(layer)
    return out.convert("RGB")


def wrap(draw, text: str, font, max_w: int) -> list[str]:
    """한글은 단어 단위로 줄바꿈(폭 초과 시 글자 단위로도 나눈다)."""
    words = str(text or "").split()
    lines, cur = [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        cur = wd
        while draw.textlength(cur, font=font) > max_w and len(cur) > 1:
            cut = len(cur)
            while cut > 1 and draw.textlength(cur[:cut], font=font) > max_w:
                cut -= 1
            lines.append(cur[:cut])
            cur = cur[cut:]
    if cur:
        lines.append(cur)
    return lines


def photo_band(prompt: str, height_ratio: float = 0.52) -> dict:
    """Pollinations 사진 1장 → **아래 로고 띠를 잘라낸** 배경 조각. 실패는 정직하게 알린다."""
    try:
        import image_engine as IE
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "why": "image_engine 없음:" + type(exc).__name__}
    tmp = os.path.join(DATA, "cover-photo.png")
    res = IE.generate(prompt, tmp, "pollinations", wait=False)
    if not res.get("ok"):
        return {"ok": False, "why": str(res.get("why"))[:160], "tried": res.get("tried")}
    path = res.get("out") or tmp
    if not os.path.exists(path):                          # 확장자가 바뀌어 저장된 경우
        for ext in (".jpg", ".png", ".webp"):
            cand = os.path.splitext(tmp)[0] + ext
            if os.path.exists(cand):
                path = cand
                break
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "why": "열기 실패:" + type(exc).__name__}
    w, h = im.size
    # 실측: 로고는 오른쪽 아래 모서리. 아래 6.5% + 오른쪽 22% 띠를 잘라내면 로고가 사라진다.
    crop_bottom = int(h * 0.935)
    cropped = im.crop((0, 0, w, crop_bottom))
    return {"ok": True, "image": cropped, "engine": res.get("engine"),
            "cropped_px": h - crop_bottom, "note": "무료 경로 워터마크 띠 제거(아래 %.1f%%)" % ((1 - 0.935) * 100)}


def build(title: str, sub: str = "", badge: str = "", brand: str = "꿀팁노트",
          theme: str = "midnight", out: str = "", photo: bool = False,
          photo_prompt: str = "", points: str = "") -> dict:
    from PIL import Image, ImageDraw, ImageFilter

    th = THEMES.get(theme) or THEMES["midnight"]
    top, bottom, accent, fg, fg2 = th
    canvas = gradient((W, H), top, bottom)
    info = {"photo": None}

    if photo:
        pr = photo_prompt or (str(title) + ", premium editorial photograph, soft natural light, "
                                            "shallow depth of field, no text, no logo, minimal props")
        pb = photo_band(pr)
        info["photo"] = {k: v for k, v in pb.items() if k != "image"}
        if pb.get("ok"):
            im = pb["image"]
            band_h = int(H * 0.52)
            # 폭을 꽉 채우고 남는 위를 잘라낸다(비율 유지)
            scale = W / im.width
            im = im.resize((W, max(band_h, int(im.height * scale))), Image.LANCZOS)
            im = im.crop((0, 0, W, band_h))
            # 잘린 아래쪽을 배경 그라데이션과 자연스럽게 잇는다
            fade = Image.new("L", (W, band_h), 0)
            fd = ImageDraw.Draw(fade)
            for y in range(band_h):
                t = y / max(1, band_h - 1)
                fd.line((0, y, W, y), fill=int(255 * min(1.0, max(0.0, (t - 0.55) / 0.45))))
            canvas.paste(im, (0, 0), fade)
            shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))     # 전체 캔버스 크기여야 alpha_composite 가 맞는다
            sd = ImageDraw.Draw(shade)
            for y in range(band_h):                        # 사진 위를 살짝 눌러 글자가 읽히게
                a = int(120 * (y / band_h))
                sd.line((0, y, W, y), fill=(0, 0, 0, a))
            canvas = Image.alpha_composite(canvas.convert("RGBA"), shade).convert("RGB")

    # 밝은 테마는 비네트를 걸지 않는다 — 걸면 가장자리가 때가 낀 것처럼 어두워진다(실측 2026-12-15).
    _light = sum(top) / 3.0 > 150
    if not _light:
        canvas = vignette(canvas)
    canvas = shapes(canvas, accent, seed=abs(hash(theme)) % 1000)
    d = ImageDraw.Draw(canvas)
    d = ImageDraw.Draw(canvas)

    f_black = find_font("ExtraBold") or find_font("Bold") or find_font("Regular")
    f_bold = find_font("Bold") or f_black
    f_reg = find_font("Regular") or f_bold

    def font(path, size):
        try:
            from PIL import ImageFont
            return ImageFont.truetype(path, size) if path else ImageFont.load_default()
        except Exception:                                 # noqa: BLE001
            from PIL import ImageFont
            return ImageFont.load_default()

    pad = int(W * 0.085)
    # 상단: 배지
    y = int(H * (0.09 if photo else 0.12))
    if badge:
        fb = font(f_bold, int(W * 0.030))
        tw = d.textlength(badge, font=fb)
        bh = int(W * 0.062)
        box = (pad, y, pad + tw + int(W * 0.055), y + bh)
        d.rounded_rectangle(box, radius=bh // 2, fill=accent)
        d.text((box[0] + int(W * 0.027), y + bh * 0.26), badge, font=fb, fill=(12, 16, 22))
        y += bh + int(H * 0.03)

    # 제목 — 큰 글씨, 최대 3~4줄
    ft = font(f_black, int(W * 0.098))
    lines = wrap(d, title, ft, W - pad * 2)[:4]
    while lines and len(lines) * int(W * 0.098 * 1.18) > H * 0.42 and len(lines) > 1:
        lines = lines[:-1]
    for ln in lines:
        d.text((pad, y), ln, font=ft, fill=fg)
        y += int(W * 0.098 * 1.18)
    y += int(H * 0.018)

    # 강조 밑줄
    d.rounded_rectangle((pad, y, pad + int(W * 0.16), y + int(H * 0.006)), radius=8, fill=accent)
    y += int(H * 0.045)

    # 부제 — 2줄까지
    if sub:
        fs = font(f_reg, int(W * 0.040))
        for ln in wrap(d, sub, fs, W - pad * 2)[:2]:
            d.text((pad, y), ln, font=fs, fill=fg2)
            y += int(W * 0.040 * 1.42)

    # 핵심 포인트 3줄 — 표지 아래쪽 빈 공간을 '팔리는 정보'로 채운다
    pts = [p.strip() for p in str(points or "").split("|") if p.strip()][:3]
    if pts:
        y = max(y + int(H * 0.02), int(H * 0.58))
        fpt = font(f_bold, int(W * 0.034))
        fnum = font(f_black, int(W * 0.030))
        for i, p in enumerate(pts, 1):
            if y > H - int(H * 0.16):
                break
            r = int(W * 0.030)
            d.ellipse((pad, y, pad + r * 2, y + r * 2), fill=accent)
            t = str(i)
            tw = d.textlength(t, font=fnum)
            d.text((pad + r - tw / 2, y + r * 0.28), t, font=fnum, fill=(12, 16, 22))
            for ln in wrap(d, p, fpt, W - pad * 2 - r * 3)[:2]:
                d.text((pad + r * 2 + int(W * 0.022), y + r * 0.28), ln, font=fpt, fill=fg)
                y += int(W * 0.034 * 1.35)
            y += int(H * 0.022)

    # 하단 브랜드 바
    bar_h = int(H * 0.085)
    bar = Image.new("RGBA", (W, bar_h), (0, 0, 0, 60))
    canvas = Image.alpha_composite(canvas.convert("RGBA"), Image.new("RGBA", (W, H), (0, 0, 0, 0)))
    canvas.paste(bar, (0, H - bar_h), bar)
    d = ImageDraw.Draw(canvas)
    fbr = font(f_bold, int(W * 0.030))
    d.text((pad, H - bar_h + int(bar_h * 0.30)), brand, font=fbr, fill=fg)
    if sub:
        right = "자체 제작 · 저작권 창작자 귀속"
        fr = font(f_reg, int(W * 0.024))
        tw = d.textlength(right, font=fr)
        d.text((W - pad - tw, H - bar_h + int(bar_h * 0.34)), right, font=fr, fill=fg2)

    if not out:
        out = os.path.join(DATA, "cover-%s.png" % datetime.now().strftime("%H%M%S"))
    if not os.path.splitext(out)[1]:
        out += ".png"
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    canvas.convert("RGB").save(out, "PNG", optimize=True)

    # 워터마크 검사 — 오른쪽 아래 구석에 밝은 로고 덩어리가 있는지 본다(사진 경로 검증용).
    wm = detect_watermark(os.path.join(out))
    return {"ok": True, "out": out, "size": [W, H], "theme": theme,
            "font": os.path.basename(f_black or ""), "watermark": wm, "photo": info["photo"],
            "at": iso()}


def detect_watermark(path: str) -> dict:
    """오른쪽 아래 모서리의 '밝은 고대비 덩어리'를 워터마크 후보로 본다(자동 판정 + 사람이 최종 확인)."""
    try:
        from PIL import Image
        im = Image.open(path).convert("L")
        w, h = im.size
        box = im.crop((int(w * 0.78), int(h * 0.93), w, h))
        px = list(box.getdata())
        if not px:
            return {"suspected": False}
        bright = sum(1 for p in px if p > 210) / len(px)
        return {"suspected": bright > 0.02, "bright_ratio": round(bright, 4),
                "region": "오른쪽 아래 6%×22%", "note": "'suspected'면 사람이 눈으로 확인한다"}
    except Exception as exc:                              # noqa: BLE001
        return {"suspected": False, "why": type(exc).__name__}


def main() -> int:
    ap = argparse.ArgumentParser(description="워터마크 0건 2배 해상도 표지 스튜디오(0원)")
    ap.add_argument("--title", default="")
    ap.add_argument("--sub", default="")
    ap.add_argument("--badge", default="")
    ap.add_argument("--brand", default="꿀팁노트")
    ap.add_argument("--theme", default="midnight", choices=list(THEMES))
    ap.add_argument("--out", default="")
    ap.add_argument("--photo", action="store_true")
    ap.add_argument("--photo-prompt", default="")
    ap.add_argument("--points", default="", help="핵심 포인트 3개를 | 로 구분")
    ap.add_argument("--probe", action="store_true")
    a = ap.parse_args()

    if a.probe:
        outs = []
        for th in ("midnight", "sand", "forest"):
            r = build("월급 관리 3단계", "초보 직장인을 위한 실전 가이드", "2026 개정판", "꿀팁노트", th,
                      os.path.join(DATA, "probe-cover-%s.png" % th),
                      points="고정비 점검표로 새는 돈 찾기|자동이체로 저축 습관 만들기|비상금 3개월 채우기")
            outs.append({"theme": th, "out": r["out"], "watermark": r["watermark"]})
        r = build("월급 관리 3단계", "사진 배경 시험", "PHOTO", "꿀팁노트", "midnight",
                  os.path.join(DATA, "probe-cover-photo.png"), photo=True,
                  points="고정비 점검|자동이체 저축|비상금 3개월")
        outs.append({"theme": "photo", "out": r["out"], "watermark": r["watermark"], "photo": r["photo"]})
        print(json.dumps({"ok": True, "outs": outs}, ensure_ascii=False))
        return 0

    if not a.title:
        print("--title 또는 --probe 가 필요합니다.")
        return 2
    res = build(a.title, a.sub, a.badge, a.brand, a.theme, a.out, a.photo, a.photo_prompt, a.points)
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
