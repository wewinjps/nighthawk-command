#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SNS 무인 발행 배관 — 대기열 카드를 **실제 인스타·유튜브 계정**으로 내보낸다.

왜 만들었나(2026-12-13 대표 지시 #31910 · #31921)
  나이트호크가 만든 카드 37건이 '올릴 준비'로만 쌓여 있었다. 이유는 하나였다 —
  `scripts/social_publish.py`(공식 API 커넥터)와 `scripts/pending_publish.py`(대기열·하루 보고)가
  이미 있는데, 그 둘을 부르는 **배관이 없었다**. 이 파일이 그 배관이다.

무엇을 하나(채널 1건씩 · 회차마다)
  ① 대기열(`data/pending-publish.json`)의 '대기' 카드 중 오늘 차례인 것 1건을 고른다
     — 플랫폼 안전 한도(`platform_rate_guard`)·보안 게이트·TOP50·중복 발행 장부를 먼저 본다.
  ② 인스타: Pillow 로 1080×1350 JPEG 카드를 만들어 `assets/social/` 에 커밋·푸시하고
     공개 URL(Pages → 안 되면 raw)이 살아 있는지 확인한 뒤 Instagram Graph API 로 게시한다.
  ③ 유튜브: Pillow 장면 + ffmpeg 로 9:16 · 20초 쇼츠 MP4 를 만들어 YouTube Data API 로 `public` 업로드.
  ④ 성공하면 `pending_publish.mark_done` 으로 `완료` + 실제 URL 을 기록한다 →
     오늘 업무 보고(`data/daily-reports/{오늘}.json`)의 `kind:"실행"` 건수(대시보드 `게시·제출 완료`)가 오른다.
  ⑤ 실패·차단은 조용히 넘기지 않고 `data/social-publish.json` 에 이유를 남긴다.

원칙
  · 공식 API 만. 로그인·매크로·세션 복제 없음. 키는 환경변수(Secrets)·vault 에만.
  · 0원 — Pillow·ffmpeg·GitHub Pages·각 사 무료 API.
  · 개인정보 0건 · 개인 생활 상업화 0건(`security_gate`) · 상업 주제는 TOP50 안(`top50`).
  · 하루 상한은 `platform_rate_guard.CAPS` 를 그대로 따른다(인스타 2 · 유튜브 1 · 블로그 2).

사용
    python3 scripts/social_dispatch.py --make-assets     # 로컬: 카드·쇼츠만 만들어 미리보기(발행 없음)
    python3 scripts/social_dispatch.py --dry-run         # 고를 카드·문안만 확인
    python3 scripts/social_dispatch.py --live            # 실제 발행(Actions 안에서만)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
SITE = "https://wewinjps.github.io/nighthawk-command"
RAW = "https://raw.githubusercontent.com/wewinjps/nighthawk-command/main"
REPO = "wewinjps/nighthawk-command"

QUEUE = os.path.join(ROOT, "data", "pending-publish.json")
LEDGER = os.path.join(ROOT, "data", "social-publish.json")
# 업로드 일시중지 스위치 — 이 파일이 있으면 어떤 채널도 실제 게시하지 않는다(대표 승인 뒤 파일 삭제).
PAUSE = os.path.join(ROOT, "data", "social-upload-pause.json")
ASSET_DIR = os.path.join(ROOT, "assets", "social")
WORK = os.path.join(ROOT, "data", "_outbox", "social")
KEEP_ASSETS = 60            # assets/social 에 남기는 최근 파일 수(리포 비대 방지)

CHANNELS = ("instagram", "youtube")


# ── 공통 ─────────────────────────────────────────────────────────────────────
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


def load_ledger() -> dict:
    d = load(LEDGER, {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("schema", 1)
    d.setdefault("items", [])
    d.setdefault("days", {})
    d.setdefault("blocked", [])
    return d


# ── 폰트 — 저장소 번들만 쓴다(OS 폰트 의존 금지) ────────────────────────────────
#   2026-12-13 대표 지적: 러너에 한글 폰트가 없어 글자가 두부(□)로 나갔다.
#   → assets/fonts/ 의 실제 한글 TTF 만 쓰고, 없거나 한글 글리프가 없으면 **발행을 중단**한다.
BUNDLED_FONTS = os.path.join(ROOT, "assets", "fonts")
FONT_BOLD_FILES = ["NanumGothic-Bold.ttf", "IBMPlexSansKR-Bold.ttf"]
FONT_REG_FILES = ["NanumGothic-Regular.ttf", "IBMPlexSansKR-Regular.ttf"]
_FONT_CACHE: dict[tuple, str] = {}


def _font_path(bold: bool = True) -> str:
    key = (bold,)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    for name in (FONT_BOLD_FILES if bold else FONT_REG_FILES):
        p = os.path.join(BUNDLED_FONTS, name)
        if os.path.exists(p) and _glyphs_ok(p):
            _FONT_CACHE[key] = p
            return p
    # 개발용 예외 — 저장소 폰트가 없을 때만 시스템 한글 폰트(러너에는 없으므로 번들이 정답)
    for p in ("/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
              "/workspace/fonts/NanumGothic-Bold.ttf"):
        if bold and os.path.exists(p) and _glyphs_ok(p):
            _FONT_CACHE[key] = p
            return p
    _FONT_CACHE[key] = ""
    return ""


def _glyphs_ok(path: str, size: int = 64) -> bool:
    """이 폰트가 한글을 **서로 다른 글자로** 그리는가(두부·빈 글리프 차단).

    같은 글자판(□)으로만 그리면 서로 다른 글자의 비트맵이 같아진다 — 그때는 못 쓰는 폰트다.
    """
    try:
        import hashlib
        from PIL import Image, ImageDraw, ImageFont
        f = ImageFont.truetype(path, size)
        sigs = set()
        for ch in "가각힣한국":
            im = Image.new("L", (size * 2, size * 2), 0)
            ImageDraw.Draw(im).text((4, 4), ch, font=f, fill=255)
            ink = sum(im.getdata())
            if ink <= 0:
                return False
            sigs.add(hashlib.sha1(im.tobytes()).hexdigest())
        return len(sigs) >= 4          # 한글 6자 중 최소 4가지 모양이 나와야 진짜 글리프가 있다
    except Exception:                                     # noqa: BLE001
        return False


def font(size: int, bold: bool = True):
    from PIL import ImageFont
    p = _font_path(bold)
    if not p:
        raise RuntimeError("한글 폰트 없음 — assets/fonts/ 번들 폰트 필요")
    return ImageFont.truetype(p, size)


def ensure_pillow() -> str:
    """Pillow 없으면 이 실행 환경에 설치한다(0원·러너 안에서만). 오류문구를 돌려준다."""
    try:
        import PIL  # noqa: F401
        return ""
    except Exception:                                     # noqa: BLE001
        pass
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                        "Pillow"], capture_output=True, text=True, timeout=180, check=False)
        import PIL  # noqa: F401
        return ""
    except Exception as exc:                              # noqa: BLE001
        return f"Pillow 설치 실패: {type(exc).__name__}: {exc}"[:160]


def ensure_font() -> str:
    """저장소 번들 폰트로 한글 렌더링이 가능한지 확인한다(설치·다운로드 없음)."""
    if _font_path(True):
        return ""
    return ("저장소 번들 한글 폰트 없음/무효 — assets/fonts/NanumGothic-Bold.ttf 필요")


def ensure_ffmpeg() -> str:
    """ffmpeg 가 없으면 설치한다. 그래도 없으면 유튜브는 건너뛴다."""
    if _ffmpeg():
        return ""
    try:
        subprocess.run(["sudo", "-n", "apt-get", "update", "-qq"], capture_output=True, timeout=120, check=False)
        subprocess.run(["sudo", "-n", "apt-get", "install", "-y", "-qq", "ffmpeg"],
                       capture_output=True, timeout=300, check=False)
    except Exception as exc:                              # noqa: BLE001
        return f"ffmpeg 설치 실패: {type(exc).__name__}: {exc}"[:160]
    return "" if _ffmpeg() else "ffmpeg 없음 — 유튜브 건너뜀"


# ── 카드 문안(상품별 설계) ────────────────────────────────────────────────────
#  대기열 카드 본문에서 뽑아 쓴다. 확인하지 않은 수치·효과는 쓰지 않는다.
#  ※ 피클 홍보 캠페인 문구는 2026-12-13 대표 지시로 영구 제외 — PLANS 에 등록하지 않는다.
PLANS = {}
DEFAULT_PLAN = {
    "kicker": "MONEYARCHIVELAB",
    "headline": "",
    "sub": "",
    "bullets": [],
    "quote": "",
    "scene3_head": "고를 때 확인할 것",
    "scene3_sub": "가격 · 용량 · 배송 조건",
    "cta": "자세한 내용은 프로필 링크",
    "handle": "moneyarchivelab.blogspot.com",
}


def _plan_for(item: dict) -> dict:
    blob = f"{item.get('body', '')} {item.get('link', '')}"
    for key, plan in PLANS.items():
        if any(m in blob for m in plan["match"]):
            return dict(plan, key=key)
    p = dict(DEFAULT_PLAN, key="generic")
    p["headline"] = _hook(item)[0] or _clean_title(item.get("title") or "")
    # 본문의 '·' 목록을 3줄까지(시각 코드는 걷어낸다)
    bullets = []
    for line in str(item.get("body") or "").splitlines():
        s = line.strip()
        if not s.startswith("·"):
            continue
        s = re.sub(r"^·\s*", "", s)
        s = re.sub(r"^\d{1,2}:\d{2}\s*", "", s)
        s = re.sub(r"\s*\([^)]*\)\s*$", "", s)
        if 4 <= len(s) <= 34:
            bullets.append(s)
        if len(bullets) >= 3:
            break
    p["bullets"] = bullets or ["가격·용량 비교", "배송·결제 조건", "실제 후기 확인"]
    return p


def _hook(item: dict) -> tuple[str, str]:
    """본문 '한 줄 소구' 인용문 → (앞 절, 뒷 절). 없으면 제목."""
    body = str(item.get("body") or "")
    m = re.search(r"한 줄 소구\s*\n\"([^\"]{6,200})\"", body)
    if not m:
        return "", ""
    line = m.group(1).strip()
    for sep in (" — ", " – ", " - "):
        if sep in line:
            a, b = line.split(sep, 1)
            return a.strip(" ."), b.strip(" .")
    return line.rstrip(" ."), ""


def _caption(item: dict, channel: str = "instagram") -> str:
    """본문 '본문(캡션/설명)' 인용문 + 해시태그 → 글로벌 캡션(2줄 훅 + 영문 요약 + 글로벌 태그).

    2026-12-13 대표 지시 — "전세계인이 내꺼 잘 볼수있는 자체설계": 캡션 맨 위 두 줄은 훅,
    아래에 영문 검색 요약과 글로벌 해시태그를 붙인다(스크롤을 멈추게 하는 순서).
    """
    import global_social as GS
    body = str(item.get("body") or "")
    m = re.search(r"본문\(캡션/설명\):\s*\n\"(.+?)\"\s*\n", body, re.S)
    caption = m.group(1).strip() if m else ""
    if not caption:
        hook = _hook(item)
        caption = " ".join(x for x in hook if x) or _clean_title(item.get("title") or "")
    tags = re.search(r"해시태그:\s*(.+)", body)
    extra = [t.strip() for t in re.split(r"[\s,]+", tags.group(1)) if t.strip().startswith("#")] if tags else []
    if not extra and item.get("tags"):
        extra = [f"#{t}" for t in item["tags"][:6]]
    return GS.caption(channel, title=_clean_title(item.get("title") or ""), body=caption,
                      link=f"{SITE}/live-tools/index.html", extra_tags=extra)


def _clean_title(title: str) -> str:
    t = re.sub(r"^[^\w가-힣]+", "", str(title or "")).strip()
    t = re.sub(r"^피클\s*홍보\s*[—\-:]\s*", "", t)
    t = re.sub(r"^(인스타그램\s*릴스|유튜브\s*쇼츠|유튜브\s*업로드|틱톡|스레드·X)\s*:\s*", "", t)
    t = re.sub(r"^피클\s*(릴스\s*캡션|쇼츠|틱톡)\s*[—\-]\s*", "", t)
    return t.strip()[:95]


# ── 이미지 그리기 ─────────────────────────────────────────────────────────────
BG_TOP = (16, 44, 36)
BG_BOT = (7, 19, 15)
INK = (245, 250, 247)
INK_SUB = (176, 200, 190)
ACCENT = (124, 232, 176)
ACCENT_DARK = (11, 43, 33)


def _gradient(w: int, h: int):
    from PIL import Image
    img = Image.new("RGB", (w, h), BG_BOT)
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        col = tuple(int(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t) for i in range(3))
        for x in range(w):
            px[x, y] = col
    return img


def _wrap(draw, text: str, fnt, maxw: int) -> list[str]:
    lines, cur = [], ""
    for ch in str(text):
        trial = cur + ch
        if draw.textlength(trial, font=fnt) <= maxw or not cur:
            cur = trial
        else:
            # 단어 경계에서 끊는다(한국어는 공백 기준).
            if " " in cur[-(len(ch) + 12):] and ch != " ":
                cut = cur.rfind(" ")
                if cut > len(cur) * 0.5:
                    lines.append(cur[:cut])
                    cur = cur[cut + 1:] + ch
                    continue
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def _chip(draw, xy, text, fnt, fg=ACCENT_DARK, bg=ACCENT, pad=(18, 9)):
    x, y = xy
    w = draw.textlength(text, font=fnt)
    h = fnt.size + pad[1] * 2
    draw.rounded_rectangle([x, y, x + w + pad[0] * 2, y + h], radius=h / 2, fill=bg)
    draw.text((x + pad[0], y + pad[1] - 2), text, font=fnt, fill=fg)
    return x + w + pad[0] * 2, y + h


def draw_card(plan: dict, item: dict, path: str, size=(1080, 1350)) -> str:
    """인스타 피드용 1080×1350 카드 — 제목·요점 3줄·추천코드."""
    from PIL import ImageDraw
    W, H = size
    img = _gradient(W, H)
    d = ImageDraw.Draw(img)
    # 장식(부드러운 원)
    d.ellipse([W - 300, -220, W + 260, 340], fill=(23, 66, 51))
    d.ellipse([-240, H - 260, 300, H + 280], fill=(20, 58, 45))

    m = 84
    kicker = font(30, True)
    chip_bottom = 96 + kicker.size + 18
    _chip(d, (m, 96), plan["kicker"], kicker)

    # 내용 블록을 먼저 재고(chip 아래 ~ CTA 위) 세로 가운데로 배치한다.
    head, sub, bl = font(70, True), font(38, False), font(42, True)
    qf = font(33, False)
    head_lines = _wrap(d, plan["headline"], head, W - m * 2)[:4]
    sub_lines = _wrap(d, plan["sub"], sub, W - m * 2)[:3] if plan.get("sub") else []
    bullets = list(plan.get("bullets") or [])[:3]
    quote_lines = _wrap(d, plan.get("quote") or "", qf, W - m * 2 - 76)[:3]

    box_h = 196
    by = H - box_h - 84
    top_limit, bottom_limit = chip_bottom + 40, by - 56
    total = (len(head_lines) * int(head.size * 1.28)
             + (24 + len(sub_lines) * int(sub.size * 1.42) if sub_lines else 0)
             + (38 + len(bullets) * 68 if bullets else 0)
             + (44 + len(quote_lines) * int(qf.size * 1.55) + 56 if quote_lines else 0))
    y = top_limit + max(0, (bottom_limit - top_limit - total) // 2)

    for line in head_lines:
        d.text((m, y), line, font=head, fill=INK)
        y += int(head.size * 1.28)
    if sub_lines:
        y += 24
        for line in sub_lines:
            d.text((m, y), line, font=sub, fill=INK_SUB)
            y += int(sub.size * 1.42)
    if bullets:
        y += 38
        for b in bullets:
            d.rounded_rectangle([m, y + 14, m + 18, y + 32], radius=5, fill=ACCENT)
            d.text((m + 38, y), b, font=bl, fill=INK)
            y += 68
    if quote_lines:
        y += 44
        qh = len(quote_lines) * int(qf.size * 1.55) + 52
        d.rounded_rectangle([m, y, W - m, y + qh], radius=22, fill=(21, 59, 46))
        d.rounded_rectangle([m, y, m + 7, y + qh], radius=4, fill=ACCENT)
        ty = y + 26
        for line in quote_lines:
            d.text((m + 38, ty), line, font=qf, fill=(214, 232, 224))
            ty += int(qf.size * 1.55)
        y += qh

    # 아래 CTA 띠
    d.rounded_rectangle([m, by, W - m, by + box_h], radius=30, fill=ACCENT)
    code = str(item.get("referral_code") or "").strip()
    l1 = font(31, True)
    d.text((m + 36, by + 34), plan.get("cta") or "프로필 링크", font=l1, fill=ACCENT_DARK)
    if code:
        l2 = font(56, True)
        d.text((m + 36, by + 84), f"추천코드 {code}", font=l2, fill=ACCENT_DARK)
    else:
        l2 = font(40, True)
        d.text((m + 36, by + 92), plan.get("handle", ""), font=l2, fill=ACCENT_DARK)
    # 같은 문구를 두 번 쓰면 카드가 고장 나 보인다 — 코드가 있을 때만 아래 작은 줄에 핸들을 둔다.
    if code and plan.get("handle"):
        l3 = font(27, False)
        d.text((m + 36, by + box_h - 46), plan.get("handle", ""), font=l3, fill=(15, 62, 46))

    d.text((m, H - 62), "24시간 무인 작업소 · NIGHTHAWK", font=font(24, False), fill=(120, 150, 138))
    img.save(path, "JPEG", quality=92, optimize=True, progressive=True)
    return path


def draw_scene(path: str, *, kicker: str, head: str, sub: str = "", bullets=None,
               foot: str = "", code: str = "", size=(1080, 1920)) -> str:
    """쇼츠 한 장면 — 안전 영역(위 200·아래 420)을 비우고 크게."""
    from PIL import ImageDraw
    W, H = size
    img = _gradient(W, H)
    d = ImageDraw.Draw(img)
    d.ellipse([W - 340, -260, W + 300, 360], fill=(23, 66, 51))
    d.ellipse([-280, H - 420, 340, H + 260], fill=(20, 58, 45))

    m = 96
    kf = font(34, True)
    # 제목은 한 단어만 다음 줄로 떨어지지 않게 크기를 자동으로 줄인다.
    hf, head_lines = font(96, True), []
    for size in (96, 88, 80, 74, 68):
        hf = font(size, True)
        lines = _wrap(d, head, hf, W - m * 2)
        if len(lines) <= 2 and min(len(x) for x in lines) >= max(4, len(head) * 0.22):
            head_lines = lines
            break
        head_lines = lines
    head_lines = head_lines[:6]
    sf, bf, cf = font(46, False), font(48, True), font(52, True)
    sub_lines = _wrap(d, sub, sf, W - m * 2)[:4] if sub else []
    bullets = list(bullets or [])[:4]

    # 안전 영역(위 200 · 아래 1450) 안에서 세로 가운데 — 칩은 내용 바로 위에 붙인다.
    top_limit, bottom_limit = 240, 1450
    total = (len(head_lines) * int(hf.size * 1.22)
             + (30 + len(sub_lines) * int(sf.size * 1.42) if sub_lines else 0)
             + (34 + len(bullets) * int(bf.size * 1.72) if bullets else 0)
             + (150 if code else 0))
    y = top_limit + max(0, (bottom_limit - top_limit - total) // 2)
    _chip(d, (m, max(206, y - kf.size - 52)), kicker, kf)

    for line in head_lines:
        d.text((m, y), line, font=hf, fill=INK)
        y += int(hf.size * 1.22)
    if sub_lines:
        y += 30
        for line in sub_lines:
            d.text((m, y), line, font=sf, fill=INK_SUB)
            y += int(sf.size * 1.42)
    if bullets:
        y += 34
        for b in bullets:
            d.rounded_rectangle([m, y + 14, m + 19, y + 33], radius=6, fill=ACCENT)
            d.text((m + 40, y), b, font=bf, fill=INK)
            y += int(bf.size * 1.72)
    if code:
        y += 24
        cw = d.textlength(f"추천코드 {code}", font=cf) + 72
        d.rounded_rectangle([m, y + 24, m + cw, y + 128], radius=26, fill=ACCENT)
        d.text((m + 36, y + 52), f"추천코드 {code}", font=cf, fill=ACCENT_DARK)
        y += 150

    if foot:
        ff = font(32, False)
        fy = H - 300
        for line in _wrap(d, foot, ff, W - m * 2)[:2]:
            d.text((m, fy), line, font=ff, fill=(150, 180, 168))
            fy += int(ff.size * 1.35)
    d.text((m, H - 232), "NIGHTHAWK · 24시간 무인 작업소", font=font(26, False), fill=(110, 140, 128))
    img.save(path, "PNG")
    return path


# ── 렌더 검증(픽셀·오디오) — 통과 못 하면 발행하지 않는다 ─────────────────
def _ffprobe() -> str:
    for c in (shutil.which("ffprobe"), "/usr/local/bin/ffprobe", "/usr/bin/ffprobe"):
        if c and os.path.exists(c):
            return c
    return ""


def verify_image(path: str, want=(1080, 1920)) -> dict:
    """그림이 실제로 '그림답게' 그려졌는지 본다 — 빈 화면·단색·무텍스트 차단.

    배경이 그라데이션이라 '단색 배경'을 기준으로 잡으면 안 된다. 그래서
    ① 크기 ② 밝기 중간값에서 크게 벗어난 픽셀(글자·도형) 비율 0.4~45%
    ③ 양자화 색 가짓수 8개 이상 ④ 상단 60%에도 그런 픽셀이 있는지를 본다.
    (두부 문자는 폰트 글리프 검사(_glyphs_ok)가 먼저 막는다)
    """
    from collections import Counter
    from PIL import Image
    try:
        im = Image.open(path).convert("RGB")
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "why": f"이미지 열기 실패: {type(exc).__name__}"}
    w, h = im.size
    if want and (w, h) != tuple(want):
        return {"ok": False, "why": f"크기 불일치 {w}×{h}(기준 {want[0]}×{want[1]})"}

    def _stats(box):
        g = im.crop(box).convert("L")
        g = g.resize((max(1, g.size[0] // 4), max(1, g.size[1] // 4)))
        vals = list(g.getdata())
        vals.sort()
        med = vals[len(vals) // 2]
        n = max(1, len(vals))
        far = sum(1 for v in vals if abs(v - med) > 35) / n
        return far, med

    far_all, med = _stats((0, 0, w, h))
    far_top, _ = _stats((0, 0, w, int(h * 0.6)))
    q = im.resize((max(1, w // 4), max(1, h // 4))).convert("P", palette=Image.Palette.ADAPTIVE, colors=32)
    colors = len(set(q.getdata()))
    ok = (0.004 <= far_all <= 0.55) and colors >= 8 and far_top >= 0.003
    why = "" if ok else (f"픽셀 검증 실패(글자·도형 픽셀 {far_all:.3f} · 색 {colors} · 상단 {far_top:.3f})")
    return {"ok": ok, "why": why, "detail_px": round(far_all, 4), "colors": colors,
            "top_px": round(far_top, 4), "median_lum": med}


def _audio_stats(ff: str, path: str) -> dict:
    """오디오가 실제로 들리는지(무음 금지) — volumedetect 로 평균·최대 음량을 본다."""
    r = subprocess.run([ff, "-hide_banner", "-nostdin", "-i", path, "-af", "volumedetect",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=180)
    out = (r.stderr or "") + (r.stdout or "")
    mean = max_ = None
    for line in out.splitlines():
        if "mean_volume:" in line:
            try:
                mean = float(line.split("mean_volume:")[1].split("dB")[0])
            except Exception:                             # noqa: BLE001
                pass
        if "max_volume:" in line:
            try:
                max_ = float(line.split("max_volume:")[1].split("dB")[0])
            except Exception:                             # noqa: BLE001
                pass
    ok = (mean is not None and max_ is not None and mean > -42 and max_ > -20)
    return {"ok": ok, "mean_db": mean, "max_db": max_, "raw": "" if ok else out[-200:]}


def verify_video(path: str) -> dict:
    """최종 MP4 검증 — 해상도·길이·오디오 스트림·소리 크기 + 추출 프레임 픽셀 검증."""
    ff, fp = _ffmpeg(), _ffprobe()
    if not (ff and fp):
        return {"ok": False, "why": "ffmpeg/ffprobe 없음"}
    r = subprocess.run([fp, "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,codec_name:format=duration",
                        "-of", "json", path], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return {"ok": False, "why": f"ffprobe 실패: {r.stderr[-160:]}"}
    try:
        meta = json.loads(r.stdout or "{}")
    except Exception:                                     # noqa: BLE001
        return {"ok": False, "why": "ffprobe JSON 해석 실패"}
    streams = meta.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur = float((meta.get("format") or {}).get("duration") or 0)
    if not v:
        return {"ok": False, "why": "비디오 스트림 없음"}
    if (v.get("width"), v.get("height")) != (1080, 1920):
        return {"ok": False, "why": f"해상도 {v.get('width')}×{v.get('height')} — 1080×1920 필요"}
    if dur < 8:
        return {"ok": False, "why": f"길이 {dur:.1f}초 — 8초 미만"}
    if not a:
        return {"ok": False, "why": "오디오 스트림 없음(무음 영상 금지)"}
    aud = _audio_stats(ff, path)
    if not aud["ok"]:
        return {"ok": False, "why": f"오디오 무음/약함(mean {aud['mean_db']} / max {aud['max_db']} dB)"}
    # 2026-12-16 — 음량(-14 LUFS)·무음 구간(silencedetect) 게이트. 무음 영상은 여기서 발행 차단된다.
    gate: dict = {}
    try:
        import bgm_library as BG
        gate = BG.audio_gate(path, target=-14.0, tol=2.5, max_silence=1.5, max_silence_ratio=0.25)
        if not gate.get("ok"):
            return {"ok": False,
                    "why": "음량·무음 게이트 실패 — " + "; ".join(gate.get("problems") or [])[:200],
                    "audio_gate": gate}
    except ImportError:
        pass
    frame = os.path.join(WORK, "verify_frame.png")
    subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{dur * 0.55:.2f}",
                    "-i", path, "-frames:v", "1", frame], capture_output=True, timeout=120, check=False)
    img = verify_image(frame, want=(1080, 1920))
    if not img["ok"]:
        return {"ok": False, "why": f"프레임 {img['why']}"}
    return {"ok": True, "duration": round(dur, 2), "audio": {"mean_db": aud["mean_db"], "max_db": aud["max_db"]},
            "audio_gate": gate, "frame": img, "bytes": os.path.getsize(path)}


# ── 쇼츠 영상 ────────────────────────────────────────────────────────────────
def _ffmpeg() -> str:
    for c in (shutil.which("ffmpeg"), "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if c and os.path.exists(c):
            return c
    return ""


def _ambient_track(ff: str, seconds: float, out_path: str) -> dict:
    """저작권 0원 앰비언트 톤 — 무음 금지(2026-12-13 대표 지시).

    sine 두 개(196Hz·293.66Hz)·트레몰로·저역 통과·페이드인/아웃으로 부드러운 지속음를 만든다.
    """
    dur = float(seconds)
    fc = ("[0:a]volume=0.42,tremolo=f=0.12:d=0.75,lowpass=f=1400[a1];"
          "[1:a]volume=0.26,tremolo=f=0.15:d=0.6,lowpass=f=1800[a2];"
          "[a1][a2]amix=inputs=2:duration=longest:normalize=0,volume=9dB,"
          f"afade=t=in:st=0:d=1.6,afade=t=out:st={max(0.1, dur - 1.8):.2f}:d=1.8,"
          "alimiter=limit=0.85[aout]")
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error",
           "-f", "lavfi", "-i", f"sine=frequency=196:duration={dur:.2f}:sample_rate=44100",
           "-f", "lavfi", "-i", f"sine=frequency=293.66:duration={dur:.2f}:sample_rate=44100",
           "-filter_complex", fc, "-map", "[aout]", "-c:a", "aac", "-b:a", "96k", "-ar", "44100", out_path]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        return {"ok": False, "error": f"오디오 생성 실패: {r.stderr[-200:]}"}
    stats = _audio_stats(ff, out_path)
    if not stats["ok"]:
        return {"ok": False, "error": f"오디오 무음/약함(mean {stats['mean_db']} / max {stats['max_db']} dB)"}
    return {"ok": True, "path": out_path, "mean_db": stats["mean_db"], "max_db": stats["max_db"]}


def build_short(plan: dict, item: dict, out_path: str, sec_per_scene: float = 5.0) -> dict:
    """9:16 쇼츠 MP4 — 검증된 PNG 4장 + 실제 앰비언트 오디오 → 최종 프레임·오디오 재검증."""
    ff = _ffmpeg()
    if not ff:
        return {"ok": False, "error": "ffmpeg 없음"}
    if not _font_path(True):
        return {"ok": False, "error": "한글 폰트 없음(assets/fonts 번들 필요)"}
    os.makedirs(WORK, exist_ok=True)
    code = str(item.get("referral_code") or "").strip()
    hook_a, hook_b = _hook(item)
    scenes = [
        dict(kicker=plan["kicker"], head=hook_a or plan["headline"], sub=hook_b or plan.get("sub", "")),
        dict(kicker="지금 확인할 것", head=plan.get("bullets_head") or "세 가지만 보면 됩니다",
             bullets=plan.get("bullets") or []),
        dict(kicker="기준", head=plan.get("scene3_head", ""), sub=plan.get("scene3_sub", "")),
        dict(kicker=plan["kicker"], head=plan.get("cta_head") or "오늘 값으로 직접 계산해 보세요",
             sub=plan.get("cta") or "", foot=plan.get("handle", ""), code=code),
    ]
    clips, shots = [], []
    for i, sc in enumerate(scenes):
        png = os.path.join(WORK, f"scene{i}.png")
        draw_scene(png, **sc)
        chk = verify_image(png, want=(1080, 1920))         # 슬라이드 픽셀 검증(빈 화면·두부 차단)
        if not chk["ok"]:
            return {"ok": False, "error": f"슬라이드 {i} {chk['why']}", "scene": i, "check": chk}
        import hashlib as _h
        chk = dict(chk, png_sha=_h.sha1(open(png, "rb").read()).hexdigest()[:16])
        shots.append(chk)
        clip = os.path.join(WORK, f"clip{i}.mp4")
        cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-i", png,
               "-t", f"{sec_per_scene}", "-r", "30",
               "-vf", (f"scale=1080:1920,format=yuv420p,"
                       f"fade=t=in:st=0:d=0.35,fade=t=out:st={sec_per_scene - 0.35:.2f}:d=0.35"),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", clip]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
        if r.returncode != 0:
            return {"ok": False, "error": f"장면 {i} 인코딩 실패: {r.stderr[-200:]}"}
        clips.append(clip)

    dur = sec_per_scene * len(scenes)
    # 2026-12-16 대표 지시("분위기 맞는 노래라도 나오면 좋겠다") — 사인 앰비언트 톤을
    #   자체 합성 분위기 BGM(로파이 피아노·어쿠스틱·스트링·패드)으로 바꾸고 -14 LUFS 로 마스터한다.
    text = " ".join([str(item.get("title") or ""), str(item.get("body") or ""),
                     str(plan.get("headline") or ""), str(plan.get("sub") or ""),
                     " ".join(str(x) for x in (plan.get("bullets") or []))])
    mood, label, track_src = "finance_calm", "", ""
    try:
        import bgm_library as BG
        mood = BG.pick_mood(text, category=str(item.get("category") or ""), default="finance_calm")
        label = BG.MOODS[mood]["label"]
        bgm_wav = os.path.join(WORK, f"bgm-{mood}.wav")
        built_bgm = BG.build_track(mood, dur, bgm_wav)
        if not built_bgm.get("ok"):
            return {"ok": False, "error": built_bgm.get("error") or "BGM 생성 실패"}
        track_src = str(built_bgm.get("source") or "")
        mixed = BG.mix_with_narration(bgm_wav, "", os.path.join(WORK, "bgm-mastered.wav"))
        if not mixed.get("ok"):
            return {"ok": False, "error": mixed.get("error") or "오디오 마스터 실패"}
        audio_path = mixed["path"]
    except Exception as exc:                              # noqa: BLE001 - BGM 실패 시 옛 앰비언트로
        print(f"[social] BGM 라이브러리 실패({type(exc).__name__}: {exc}) — 앰비언트 톤으로 내려갑니다")
        audio = _ambient_track(ff, dur, os.path.join(WORK, "ambient.m4a"))
        if not audio.get("ok"):
            return {"ok": False, "error": audio.get("error") or "오디오 생성 실패"}
        audio_path = audio["path"]
        track_src = "ambient_fallback"

    lst = os.path.join(WORK, "list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for c in clips:
            f.write(f"file '{c}'\n")
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error",
           "-f", "concat", "-safe", "0", "-i", lst, "-i", audio_path,
           "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_path]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return {"ok": False, "error": f"합치기 실패: {r.stderr[-200:]}"}

    verify = verify_video(out_path)                        # 최종 MP4 재검증(해상도·길이·오디오·음량·무음·프레임)
    if not verify.get("ok"):
        return {"ok": False, "error": f"최종 영상 검증 실패: {verify.get('why')}", "check": verify}
    stats = _audio_stats(ff, out_path)
    gate = verify.get("audio_gate") or {}
    return {"ok": True, "path": out_path, "seconds": round(dur, 2), "bytes": os.path.getsize(out_path),
            "scenes": shots, "verify": verify,
            "bgm": {"mood": mood, "label": label, "source": track_src or "ambient_fallback"},
            "audio": {"mean_db": stats.get("mean_db"), "max_db": stats.get("max_db"),
                      "lufs": gate.get("lufs"), "true_peak": gate.get("true_peak"),
                      "silence_ratio": gate.get("silence_ratio"),
                      "max_silence_s": gate.get("max_silence_s")}}


# ── 공개 URL 만들기(커밋·푸시 → 확인) ────────────────────────────────────────
def _http(url: str, timeout: int = 12) -> tuple[int, str]:
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "nighthawk-social/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read(2048)
            return int(r.status), (r.headers.get("Content-Type") or "")
    except urllib.error.HTTPError as e:
        return int(e.code), ""
    except Exception:                                     # noqa: BLE001
        return 0, ""


def publish_asset(path_rel: str, timeout: int = 120) -> dict:
    """assets/... 를 커밋·푸시하고 공개 URL 이 실제로 열릴 때까지 기다린다."""
    import live_publish as LP
    git = LP._git(["assets/social"], f"chore(social): 발행 카드 이미지 {os.path.basename(path_rel)}")
    if not git.get("pushed") and "새 파일 없음" not in str(git.get("why") or ""):
        # 푸시가 안 됐으면 공개 URL 은 없다 — 210초를 버리지 않고 바로 이유를 남긴다.
        return {"ok": False, "error": f"이미지 푸시 실패({git.get('why') or '알 수 없음'})", "git": git}
    pages = f"{SITE}/{path_rel}"
    raw = f"{RAW}/{path_rel}"
    deadline = time.time() + timeout
    pages_code = 0
    while time.time() < deadline:
        pages_code, ct = _http(pages)
        if pages_code == 200 and "image" in ct:
            return {"ok": True, "url": pages, "via": "pages", "git": git, "raw": raw}
        time.sleep(10)
    # Pages 반영이 늦으면 raw 로(푸시 직후 바로 열린다)
    for _ in range(6):
        code, ct = _http(raw)
        if code == 200 and "image" in ct:
            return {"ok": True, "url": raw, "via": "raw", "git": git, "pages_code": pages_code}
        time.sleep(5)
    return {"ok": False, "error": f"공개 URL 미확인(pages {pages_code})", "git": git}


def _trim_assets() -> None:
    try:
        files = sorted((os.path.join(ASSET_DIR, f) for f in os.listdir(ASSET_DIR)),
                       key=lambda p: os.path.getmtime(p))
        for p in files[:-KEEP_ASSETS]:
            os.remove(p)
    except Exception:                                     # noqa: BLE001
        pass


# ── 글로벌 피크타임 슬롯 ───────────────────────────────────────────────────
def _slot() -> dict:
    """지금이 US·EU·KR 피크인지(기록용). 피크가 아니어도 발행은 막지 않는다."""
    try:
        import global_social as GS
        return GS.peak_slot()
    except Exception:                                     # noqa: BLE001
        return {"slot": ""}


# ── 후보 고르기 ──────────────────────────────────────────────────────────────
def _published_ids(ledger: dict) -> set[str]:
    keys = set()
    for it in ledger.get("items") or []:
        if it.get("ok"):
            keys.add(it.get("id") or "")
            keys.add(it.get("source") or "")
    return {k for k in keys if k}


def _public_ready(item: dict) -> tuple[bool, str]:
    """공개로 나가도 되는 카드인가 — 캡션·설명 문안이 다 써진 카드만.

    2026-12-13 시행착오: 내부 작업 메모(요율표·점검표·구성안)를 그대로 카드에 올리면
    제목이 내부 문구로 보이고 카드가 깨져 보인다. 문안이 완성된 카드만 무인 발행한다.
    """
    body = str(item.get("body") or "")
    body = str(item.get("title") or "") + "\n" + str(item.get("body") or "")
    try:
        import security_gate as SG
        if SG.promo_blocked(body):
            return False, "피클 홍보·친구추천 문구 — 영구 발행 금지"
    except Exception:                                     # noqa: BLE001
        pass
    title = str(item.get("title") or "")
    has_caption = bool(re.search(r"본문\(캡션/설명\):", body))
    if not has_caption:
        return False, "공개 문안 미완성(캡션 초안 없음) — 사람 검토 대상"
    hook, _ = _hook(item)
    head = hook or title
    if len(head) > 60:
        return False, f"제목이 너무 김({len(head)}자) — 카드 문구로 쓰기 어려움"
    if re.search(r"[①②③④⑤]|요율표|점검표|구성안|트랙", head):
        return False, "내부 작업 제목(요율표·점검표 등) — 공개 카드에 안 맞춤"
    return True, ""


def candidates(channel: str, ledger: dict) -> list[dict]:
    import security_gate as SG
    done = _published_ids(ledger)
    out = []
    for it in (load(QUEUE, {}) or {}).get("items") or []:
        if not isinstance(it, dict) or it.get("status") != "대기":
            continue
        if it.get("platform_key") != channel:
            continue
        if (it.get("id") in done) or (it.get("source") in done):
            continue
        text = f"{it.get('title', '')}\n{it.get('body', '')}"
        if len(text) < 200:
            continue
        if not SG.scan(text)["ok"]:
            continue
        ready, _why = _public_ready(it)
        if not ready:
            continue
        out.append(it)
    out.sort(key=lambda x: (0 if x.get("urgent") else 1, int(x.get("priority") or 9),
                            str(x.get("created_at") or "")))
    return out


def _guarded(channel: str, item: dict) -> dict:
    import platform_rate_guard as G
    chk = G.check(channel, item.get("title") or "", item.get("body") or "", source=item.get("source") or "",
                  lane="dispatch")
    if not chk.get("ok"):
        return {"ok": False, "why": chk.get("reason") or "한도"}
    try:
        import top50 as T50
        ok_topic, why = T50.allowed(f"{item.get('title', '')} {item.get('body', '')}")
        if not ok_topic:
            return {"ok": False, "why": f"TOP50 밖 주제 — {why}"}
    except Exception:                                     # noqa: BLE001
        why = ""
    return {"ok": True, "why": why, "cap": chk}


# ── 채널 발행 ────────────────────────────────────────────────────────────────
def _is_affiliate(item: dict) -> bool:
    """쿠팡파트너스 + 동종 제휴(아마존·알리·링크프라이스·리틀리) 카드인가."""
    hay = " ".join(str(item.get(k) or "") for k in ("category", "platform", "track", "kind", "title"))
    return bool(re.search(r"쿠팡|제휴|직구|K-상품|affiliate|coupang", hay, re.I))


def _item_link(item: dict) -> str:
    for t in [item.get("link"), item.get("url"), item.get("publish_url"),
              " ".join(str(c.get("url") or "") for c in (item.get("cta") or []) if isinstance(c, dict)),
              item.get("body")]:
        for m in re.finditer(r"https?://[^\s)\]\"'<>]+", str(t or "")):
            u = m.group(0).rstrip(".,;")
            if "partners.coupang.com" in u:
                continue
            return u
    return "https://litt.ly/moneyarchivelab"


def publish_instagram(item: dict, dry: bool = False) -> dict:
    import social_publish as SP
    # 인스타 @hamster.711739 는 쿠팡·동종 제휴 전용 — 다른 주제는 올리지 않는다(2026-12-13 대표 지시).
    if not _is_affiliate(item):
        return {"ok": False, "skipped": "인스타는 쿠팡·동종 제휴 전용 채널입니다"}
    plan = _plan_for(item)
    caption = _caption(item, "instagram")
    # 2026-12-14: 완성된 릴스 영상이 카드에 붙어 있으면 카드 대신 영상으로 올린다
    #   (부계정 @hamster.711739 카드형 릴스 — scripts/ig_reels.py 산출물).
    reel = str(item.get("reel") or item.get("video") or "")
    if reel.startswith("https://"):
        link = _item_link(item)
        cap = caption + "\n\n🔗 구입·자세히 보기: " + link
        if dry:
            return {"ok": True, "dry": True, "reel": reel, "caption": cap[:300]}
        res = SP.instagram_publish_reel(
            reel, cap,
            comment="🔗 구입·자세히 보기: " + link + "\n쿠팡파트너스 활동의 일환으로, "
                    "이에 따른 일정액의 수수료를 제공받습니다.")
        if not res.get("ok"):
            return {"ok": False, "error": res.get("error") or res.get("skipped"), "reel": reel}
        url = res.get("permalink") or f"https://www.instagram.com/{res.get('media_id', '')}"
        return {"ok": True, "url": url, "media_id": res.get("media_id"), "reel": reel,
                "via": "reels", "caption": cap}
    slug = re.sub(r"[^a-z0-9\-]+", "-", (item.get("id") or "card").lower())[:50] or "card"
    path = os.path.join(ASSET_DIR, f"ig-{slug}.jpg")
    os.makedirs(ASSET_DIR, exist_ok=True)
    _trim_assets()
    draw_card(plan, item, path)
    chk = verify_image(path, want=(1080, 1350))            # 카드 픽셀 검증(빈 화면·두부 차단)
    if not chk["ok"]:
        return {"ok": False, "error": f"카드 {chk['why']}", "check": chk}
    rel = f"assets/social/{os.path.basename(path)}"
    if dry:
        return {"ok": True, "dry": True, "asset": rel, "check": chk, "caption": caption[:300]}
    pub = publish_asset(rel)
    if not pub.get("ok"):
        return {"ok": False, "error": pub.get("error"), "asset": rel}
    link = _item_link(item)
    caption = caption + "\n\n🔗 구입·자세히 보기: " + link
    res = SP.instagram_publish(pub["url"], caption,
                               comment="🔗 구입·자세히 보기: " + link + "\n가격·배송은 상품 페이지 기준입니다."
                                       "\n이 글은 제휴 링크를 포함하며 구매 시 일정 수수료를 받을 수 있습니다.")
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or res.get("skipped"), "asset": pub["url"]}
    url = res.get("permalink") or f"https://www.instagram.com/{res.get('media_id', '')}"
    return {"ok": True, "url": url, "media_id": res.get("media_id"), "asset": pub["url"],
            "via": pub.get("via"), "caption": caption}


def publish_youtube(item: dict, dry: bool = False) -> dict:
    import social_publish as SP
    import global_social as GS
    plan = _plan_for(item)
    os.makedirs(WORK, exist_ok=True)
    slug = re.sub(r"[^a-z0-9\-]+", "-", (item.get("id") or "short").lower())[:50] or "short"
    mp4 = os.path.join(WORK, f"yt-{slug}.mp4")
    built = build_short(plan, item, mp4)
    if not built.get("ok"):
        return {"ok": False, "error": built.get("error")}
    title = _clean_title(_draft_title(item) or plan["headline"])[:95] or "3분 점검"
    desc = _caption(item, "youtube")
    # 현지화(en) — 한국어 카드라도 영어 설정 시청자에게 영어 제목·설명이 보이게 한다.
    text = f"{item.get('title', '')} {item.get('body', '')}"
    locs = {"en": {"title": GS.en_topic(text),
                    "description": (GS.en_line(text) + "\n\nFree calculators & downloads → "
                                    + GS.GUMROAD + "\nAll links → " + GS.LINKTREE)}}
    tags_yt = [t.lstrip("#") for t in GS.tags(text, "youtube")] + ["shorts", "숏츠"]
    if dry:
        return {"ok": True, "dry": True, "video": mp4, "title": title, "bytes": built["bytes"],
                "seconds": built["seconds"], "localizations": list(locs), "tags": tags_yt,
                "desc_len": len(desc)}
    res = SP.youtube_upload(mp4, title, desc, privacy="public", tags=tags_yt[:15],
                            localizations=locs, default_language="ko-KR",
                            default_audio_language="ko-KR", contains_synthetic_media=True)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or res.get("skipped"), "video": mp4}
    # 2026-12-21(#57009): 한 번 만든 영상을 전 채널로 — mp4 를 reels/ 로 넘겨 옴니버스가
    #   인스타 릴스 자동 게시 · 틱톡/X 1클릭 큐까지 이어 받는다(유튜브는 이미 올라감).
    try:
        import sns_omnibus as OMNI
        hay = f"{title} {desc}"
        theme = "money" if re.search(r"재테크|돈|구독료|가계부|세금|적금|카드|월세|연말정산", hay) else "productivity"
        OMNI.register_from_video(
            mp4, title=title, caption=desc, hashtags=tags_yt, theme=theme, brand="moneyarchivelab",
            aspect="9:16", source="social_dispatch:youtube",
            source_id=f"sd:{item.get('id')}:{res.get('video_id')}",
            done={"youtube": {"ok": True, "url": res.get("url"), "video_id": res.get("video_id")}},
            keyword=str(item.get("title") or ""), language="ko")
    except Exception as exc:                              # noqa: BLE001 - 옴니버스 등록 실패가 업로드를 되돌리지 않는다
        print(f"[social] 옴니버스 등록 실패(계속): {type(exc).__name__}: {exc}")
    return {"ok": True, "url": res.get("url"), "video_id": res.get("video_id"),
            "privacy": res.get("privacy"), "title": title, "seconds": built["seconds"],
            "localizations": res.get("localizations"), "tags": len(tags_yt),
            "contains_synthetic_media": res.get("contains_synthetic_media")}


def _draft_title(item: dict) -> str:
    m = re.search(r"^제목:\s*(.+)$", str(item.get("body") or ""), re.M)
    return m.group(1).strip() if m else ""


# ── 실행 ─────────────────────────────────────────────────────────────────────
def _commit_data(channel: str) -> None:
    """발행 직후 대기열·오늘 보고·장부를 바로 커밋·푸시한다.

    finalize 의 마지막 커밋 단계까지 기다리면, 동시에 도는 다른 회차가 먼저 푸시해
    이번 회차의 기록이 리베이스 충돌로 사라질 수 있다(2026-12-13 실제 발생).
    """
    try:
        import live_publish as LP
        LP._git(["data/pending-publish.json", "data/daily-reports", "data/reports-index.json",
                 "data/social-publish.json", "data/platform-rate-guard.json", "data/platform-guard.json"],
               f"chore(social): {channel} 실제 게시 기록(대기열·오늘 보고·장부)")
    except Exception as exc:                              # noqa: BLE001 - 기록 실패가 게시를 되돌리지 않는다
        print(f"[social] 발행 기록 커밋 실패(계속): {type(exc).__name__}: {exc}")


def run(only: tuple[str, ...] = CHANNELS, dry: bool = False, live: bool = False,
        max_items: int = 2) -> dict:
    out = {"ok": True, "at": _iso(), "sent": [], "skipped": [], "dry": dry}
    # 업로드 일시중지 — 가장 먼저 본다(대표 승인 전 무인 게시 금지).
    if not dry and os.path.exists(PAUSE):
        why = (load(PAUSE, {}) or {}).get("note") or "업로드 일시중지(data/social-upload-pause.json)"
        out["skipped"].append({"channel": "all", "why": why})
        print(f"[social] ⏸ 업로드 일시중지 — {why}")
        return out
    # 실제 게시는 Actions 안에서만 — 로컬 실행이 계정에 글을 올리지 않게 막는다.
    if not dry and not live and os.environ.get("GITHUB_ACTIONS") != "true":
        out["skipped"].append({"channel": "all", "why": "로컬 실행 — 실제 게시는 GitHub Actions 에서만"})
        return out
    if not dry and os.environ.get("GITHUB_ACTIONS") != "true" and os.environ.get("NH_SOCIAL_ALLOW_LOCAL") != "1":
        out["skipped"].append({"channel": "all", "why": "러너 밖 — 실제 게시 안 함(NH_SOCIAL_ALLOW_LOCAL=1 이면 예외)"})
        return out
    # 생성 도구는 필요할 때만 설치한다(0원).
    deps = {"pillow": ensure_pillow(), "font": ensure_font(), "ffmpeg": ensure_ffmpeg()}
    out["deps"] = deps
    if deps["pillow"] or deps["font"]:
        out["ok"] = True
        out["skipped"].append({"channel": "all", "why": f"생성 도구 없음 — {deps['pillow'] or deps['font']}"})
        print(f"[social] 생성 도구 없음 — 건너뜀: {deps['pillow'] or deps['font']}")
        return out
    ledger = load_ledger()
    # ── TOP50 쇼츠 자동 업로드 (2026-12-13 대표 지시 — 검수 통과하면 묻지 말고 바로 올린다) ──
    if "youtube" in only and not dry:
        try:
            import platform_rate_guard as G
            chk = G.check("youtube")
            if chk.get("ok") and not any(s.get("channel") == "youtube" for s in out["sent"]):
                top = publish_top50_short()
                if top.get("ok"):
                    out["sent"].append({"at": _iso(), "channel": "youtube", "id": "top50-subs-check",
                                        "title": top.get("title"), "url": top.get("url"), "ok": True,
                                        "asset": top.get("video"), "checks": top.get("checks")})
                else:
                    out["skipped"].append({"channel": "youtube(top50)", "why": str(top.get("error"))[:200]})
                    print(f"[social] TOP50 쇼츠 미발행 — {top.get('error')}")
            elif not chk.get("ok"):
                out["skipped"].append({"channel": "youtube(top50)", "why": chk.get("reason")})
        except Exception as exc:                          # noqa: BLE001
            out["skipped"].append({"channel": "youtube(top50)", "why": f"{type(exc).__name__}: {exc}"[:160]})
            print(f"[social] TOP50 쇼츠 실패(회차는 계속): {type(exc).__name__}: {exc}")
        ledger = load_ledger()          # TOP50 업로드가 저장한 장부를 다시 읽는다(덮어쓰기 방지)

    for ch in only:
        made = 0
        # 남은 한도만큼 이번 회차에 채운다(검증 통과 카드가 대기에 머무르지 않게).
        per_ch = max_items
        try:
            import platform_rate_guard as G
            _c = G.check(ch)
            if _c.get("remain") is not None:
                per_ch = max(0, min(int(_c["remain"]), max_items))
        except Exception:                                 # noqa: BLE001
            pass
        for item in candidates(ch, ledger)[:6]:
            if made >= per_ch:
                break
            gate = _guarded(ch, item)
            if not gate.get("ok"):
                out["skipped"].append({"channel": ch, "id": item.get("id"), "why": gate["why"]})
                print(f"[social] 건너뜀({ch}) {gate['why']} · {item.get('title', '')[:40]}")
                continue
            try:
                if ch == "youtube" and not _ffmpeg():
                    out["skipped"].append({"channel": ch, "id": item.get("id"), "why": "ffmpeg 없음"})
                    print("[social] 건너뜀(유튜브) ffmpeg 없음")
                    continue
                res = (publish_instagram if ch == "instagram" else publish_youtube)(item, dry=dry)
            except Exception as exc:                      # noqa: BLE001 - 한 채널 실패가 회차를 멈추지 않는다
                res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:240]}
            rec = {"at": _iso(), "channel": ch, "id": item.get("id"), "source": item.get("source"),
                   "title": item.get("title"), "ok": bool(res.get("ok")),
                   "url": res.get("url") or "", "error": res.get("error") or "",
                   "error_kind": res.get("error_kind") or ("" if res.get("ok") else "unknown"),
                   "attempts": res.get("attempts") or [],
                   "slot": _slot().get("slot"), "localizations": res.get("localizations") or [],
                   "asset": res.get("asset") or res.get("video") or ""}
            ledger["items"] = (ledger.get("items") or []) + [rec]
            if res.get("ok") and not dry:
                day_key = now().strftime("%Y-%m-%d")
                ledger["days"][day_key] = int((ledger.get("days") or {}).get(day_key, 0)) + 1
                # 2026-12-24: 실제 게시 성공을 한도 장부에 남긴다(인스타 하루 상한을 다른 레인이 넘지 않게).
                try:
                    import platform_rate_guard as G
                    G.record(ch, str(item.get("id") or ""), item.get("title") or "", item.get("body") or "",
                             url=res.get("url") or "", source=str(item.get("source") or ""), lane="dispatch")
                except Exception:                     # noqa: BLE001
                    pass
                try:
                    import pending_publish as PP
                    PP.mark_done(item["id"], res["url"],
                                 note=f"{ch} 공식 API 무인 발행 · 카드 자동 생성 · {_iso()}")
                except Exception as exc:                  # noqa: BLE001
                    print(f"[social] 완료 기록 실패(계속): {type(exc).__name__}: {exc}")
                out["sent"].append(rec)
                made += 1
                print(f"[social] ✅ {ch} 실제 게시 · {res['url']} · {item.get('title', '')[:40]}")
                # 게시 사실은 즉시 원격에 남긴다(다른 회차가 같은 카드를 또 올리지 않게).
                _commit_data(ch)
            elif res.get("ok") and dry:
                out["sent"].append(dict(rec, dry=True))
                made += 1
                print(f"[social] 시험 생성 {ch} · {res.get('asset') or res.get('video')} · {item.get('id')}")
            else:
                out["skipped"].append({"channel": ch, "id": item.get("id"),
                                       "why": (res.get("error") or "실패")[:200]})
                print(f"[social] 실패 {ch} · {res.get('error')}")
        # 오늘 남은 몫 안내
        try:
            import platform_rate_guard as G
            c = G.check(ch)
            print(f"[social] {c['label']} 오늘 {c['used']}/{c['cap']} · 남은 {c['remain']}")
        except Exception:                                 # noqa: BLE001
            pass

    ledger["items"] = (ledger.get("items") or [])[-300:]
    ledger["blocked"] = (ledger.get("blocked") or [])[-200:]
    ledger["updated_at"] = _iso()
    ledger["note"] = ("대기열 카드를 공식 API 로 실제 발행한 기록 — 카드 생성 → 공개 URL 확인 → 게시 → "
                      "pending_publish 완료 처리(하루 보고 kind:실행 반영).")
    if not dry:
        save(LEDGER, ledger)
    if not out["sent"] and out["skipped"]:
        out["ok"] = True   # 후보가 없거나 한도면 정상 종료(회차를 멈추지 않는다)
    return out


def make_assets() -> dict:
    """로컬 미리보기 — 대기열 후보의 카드·쇼츠를 만들어 경로만 돌려준다(발행·커밋 없음)."""
    ledger = load_ledger()
    made = []
    for ch in CHANNELS:
        items = candidates(ch, ledger)
        if not items:
            continue
        it = items[0]
        res = (publish_instagram if ch == "instagram" else publish_youtube)(it, dry=True)
        made.append({"channel": ch, "id": it.get("id"), "title": it.get("title"), **res})
    return {"ok": True, "made": made}


def make_top50_short(out_path: str = "", theme: str = "money") -> dict:
    """TOP50 테마 쇼츠 1건 생성(업로드 없음) — 피클 홍보 금지·실제 수치만.

    주제: 새는 돈 막기(구독료 점검). 숫자는 산수로 확인되는 값만 쓴다(29,000×12=348,000 · 7,250×12=87,000).
    """
    try:
        import top50 as T50
        ok, why = T50.allowed("새는 돈 막기 구독료 점검 재테크 저축")
    except Exception:                                     # noqa: BLE001
        ok, why = True, "TOP50 레이더 없음"
    item = {
        "id": "top50-subs-check",
        "title": "새는 돈 막는 3분 점검 — 구독료",
        "body": ("한 줄 소구\n"
                 '"월 2만 9천원 구독료, 1년이면 34만 8천원입니다 — 안 쓰는 1개만 정리해도 1년에 8만 7천원이 남습니다."\n'),
    }
    plan = {
        "kicker": "MONEYARCHIVELAB",
        "headline": "새는 돈 막는 3분 점검",
        "sub": "구독료부터 보세요",
        "bullets": ["카드 명세서의 정기결제 확인", "한 달 안에 안 연 서비스 표시", "해지 전 일시정지 가능한지 확인"],
        "scene3_head": "명세서 → 표시 → 정리",
        "scene3_sub": "3분이면 끝납니다 · 계산은 계산기로",
        "cta_head": "무료 계산기로 1분에 확인",
        "cta": "구독·멤버십 연간 비용 계산기 · 무료",
        "handle": "wewinjps.github.io/nighthawk-command",
    }
    os.makedirs(WORK, exist_ok=True)
    out_path = out_path or os.path.join(WORK, "top50-subs-check.mp4")
    res = build_short(plan, item, out_path)
    res.update({"plan": plan, "item": item, "top50": {"ok": ok, "why": why}, "theme": theme})
    return res


def realism_check(short: dict) -> dict:
    """2~3중 현실성 검수 — 전부 통과해야만 업로드한다(하나라도 실패하면 자동 폐기).

    ① 렌더: 저장소 번들 폰트로 그린 슬라이드의 픽셀(빈 화면·단색·무텍스트 차단) + 장면 중복 없음
    ② 영상: 1080×1920 · 8초 이상 · 오디오 스트림 존재 · 무음 아님 · 추출 프레임 픽셀
    ③ 문안·주제: 피클 홍보·개인정보·비밀키 0건 · TOP50 주제 안 · 장면 문구가 실제로 채워짐
    """
    checks: list[dict] = []
    item, plan = short.get("item") or {}, short.get("plan") or {}
    # ① 렌더
    scenes = short.get("scenes") or []
    hashes = [x.get("png_sha") for x in scenes if x.get("png_sha")]
    render_ok = bool(scenes) and all(x.get("ok") for x in scenes)
    dup = len(set(hashes)) != len(hashes) if hashes else False
    checks.append({"layer": "① 렌더·픽셀", "ok": render_ok and not dup,
                   "why": "슬라이드 " + ("픽셀 통과" if render_ok else "픽셀 실패") + (" · 장면 중복!" if dup else " · 장면 고유")})
    # ② 영상
    v = short.get("verify") or {}
    ag = v.get("audio_gate") or {}
    checks.append({"layer": "② 영상·오디오", "ok": bool(v.get("ok")),
                   "why": (f"1080×1920 · {v.get('duration')}초 · 오디오 mean {((v.get('audio') or {}).get('mean_db'))}dB"
                           f" · {ag.get('lufs')} LUFS · 무음 {ag.get('max_silence_s')}초"
                           if v.get("ok") else str(v.get("why") or "영상 검증 실패"))})
    # ③ 문안·주제
    text = " ".join([str(item.get("title") or ""), str(item.get("body") or ""),
                     str(plan.get("headline") or ""), str(plan.get("sub") or ""),
                     " ".join(plan.get("bullets") or []), str(plan.get("scene3_head") or ""),
                     str(plan.get("scene3_sub") or ""), str(plan.get("cta_head") or ""),
                     str(plan.get("cta") or "")])
    bad: list[str] = []
    try:
        import security_gate as SG
        sec = SG.scan(text)
        bad += [f["kind"] for f in sec.get("findings") or []]
    except Exception as exc:                              # noqa: BLE001
        bad.append(f"보안 게이트 오류 {type(exc).__name__}")
    t50 = short.get("top50") or {}
    if not t50.get("ok"):
        bad.append(f"TOP50 밖 주제({t50.get('why')})")
    if len(str(plan.get("headline") or "")) < 6:
        bad.append("제목 문구 없음")
    checks.append({"layer": "③ 문안·주제", "ok": not bad, "why": "금칙 0건 · TOP50 안" if not bad else " / ".join(bad[:3])})
    ok = all(c["ok"] for c in checks)
    return {"ok": ok, "checks": checks}


def _remote_published_today(source: str) -> str:
    """다른 회차가 이미 같은 원천으로 오늘 올렸는지 원격 장부(raw)로 확인한다.

    같은 오늘이면 재업로드하지 않는다(동시 실행 회차가 같은 영상을 두 번 올리는 사고 방지).
    """
    today = now().strftime("%Y-%m-%d")
    try:
        req = urllib.request.Request(f"{RAW}/data/social-publish.json?t={int(time.time())}",
                                     headers={"User-Agent": "nighthawk-social/1.0", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode("utf-8", "ignore"))
        for it in reversed(d.get("items") or []):
            if (it.get("ok") and not it.get("retracted") and it.get("source") == source
                    and str(it.get("at") or "").startswith(today)):
                return it.get("url") or "이미 게시됨"
    except Exception:                                     # noqa: BLE001
        return ""
    return ""


def publish_top50_short(privacy: str = "public", dry: bool = False) -> dict:
    """TOP50 쇼츠 1건을 생성 → 3중 검수 → 통과하면 **바로 실제 업로드**한다.

    실패하면 업로드하지 않고 이유만 남긴다(자동 폐기).
    """
    done = _remote_published_today("top50:money:subs")
    if done:
        print(f"[social] TOP50 쇼츠 오늘 이미 게시됨 — 건너뜀({done})")
        return {"ok": True, "skipped": True, "url": done, "why": "오늘 이미 게시(중복 방지)"}
    short = make_top50_short()
    if not short.get("ok"):
        return {"ok": False, "stage": "생성", "error": short.get("error")}
    rc = realism_check(short)
    if not rc.get("ok"):
        return {"ok": False, "stage": "검수", "error": "3중 검수 실패", "checks": rc["checks"]}
    plan, item = short["plan"], short["item"]
    import global_social as GS
    title = "구독료, 1년이면 얼마일까? — 새는 돈 3분 점검"[:95]
    desc = ("구독료는 달마다 작아 보여도 1년으로 보면 큽니다.\n"
            "월 2만 9천원이면 1년 34만 8천원, 안 쓰는 1개만 정리해도 1년에 8만 7천원이 남습니다.\n\n"
            "확인 순서: 카드 명세서 정기결제 → 한 달 안에 안 연 서비스 표시 → 해지 전 일시정지 확인\n"
            "계산은 무료 계산기로 1분: " + SITE + "/live-tools/subs-annual.html\n\n"
            + GS.en_line("구독료 구독 정리 가계부") + "\n"
            + "무료 계산기 · 디지털 자료: " + GS.GUMROAD + " · " + GS.LINKTREE + "\n\n"
            + " ".join(["#새는돈", "#구독료", "#구독정리", *GS.tags("구독료 가계부", "youtube")[:4]]))
    tags_t50 = ["구독료", "구독정리", "가계부", "재테크", "subscription cost", "budget",
                "moneytips", "savemoney", "shorts", "숏츠", "fixed costs", "구독 취소"]
    locs = {"en": {"title": "Subscription cost, what it adds up to in a year — 3-minute check",
                    "description": (GS.en_line("구독료 구독 정리 가계부") + "\n\nFree subscription calculator: "
                                    + SITE + "/live-tools/subs-annual.html\n" + GS.GUMROAD + "\n" + GS.LINKTREE)}}
    if dry:
        return {"ok": True, "dry": True, "checks": rc["checks"], "title": title, "video": short["path"],
                "desc_len": len(desc), "tags": len(tags_t50), "localizations": list(locs)}
    import social_publish as SP
    up = SP.youtube_upload(short["path"], title, desc, privacy=privacy,
                           tags=tags_t50, localizations=locs,
                           default_language="ko-KR", default_audio_language="ko-KR",
                           contains_synthetic_media=True)
    rec = {"at": _iso(), "channel": "youtube", "id": "top50-subs-check", "source": "top50:money:subs",
           "title": title, "ok": bool(up.get("ok")), "url": up.get("url") or "",
           "contains_synthetic_media": up.get("contains_synthetic_media"),
           "error": up.get("error") or up.get("skipped") or "", "asset": short["path"],
           "checks": rc["checks"], "privacy": up.get("privacy")}
    ledger = load_ledger()
    ledger["items"] = (ledger.get("items") or []) + [rec]
    if up.get("ok"):
        day_key = now().strftime("%Y-%m-%d")
        ledger["days"][day_key] = int((ledger.get("days") or {}).get(day_key, 0)) + 1
    ledger["updated_at"] = _iso()
    save(LEDGER, ledger)
    if not up.get("ok"):
        return {"ok": False, "stage": "업로드", "error": rec["error"], "checks": rc["checks"]}
    # 2026-12-21(#57009): TOP50 쇼츠도 한 번 만든 영상 → 전 채널 분배 대상(옴니버스).
    try:
        import sns_omnibus as OMNI
        OMNI.register_from_video(
            short["path"], title=title, caption=desc, hashtags=["#구독료", "#구독정리", "#가계부", "#재테크"],
            theme="money", brand="moneyarchivelab", aspect="9:16", source="social_dispatch:top50",
            source_id=f"sd:top50:{up.get('video_id')}",
            done={"youtube": {"ok": True, "url": up.get("url"), "video_id": up.get("video_id")}},
            keyword="구독료 점검", language="ko")
    except Exception as exc:                              # noqa: BLE001 - 옴니버스 등록 실패가 업로드를 되돌리지 않는다
        print(f"[social] 옴니버스 등록 실패(top50·계속): {type(exc).__name__}: {exc}")
    # 하루 보고(kind:실행) + 한도 장부 기록 — 대시보드 게시·제출 완료가 오른다.
    try:
        import pending_publish as PP
        PP._record_daily({"id": "top50-subs-check", "platform": "유튜브 쇼츠(TOP50)", 
                          "title": title, "publish_url": up.get("url"),
                          "actor": "피클", "made_by": "나이트", "done_at": _iso()})
    except Exception as exc:                              # noqa: BLE001
        print(f"[social] 오늘 보고 기록 실패(계속): {type(exc).__name__}: {exc}")
    try:
        import platform_rate_guard as G
        G.record("youtube", "top50-subs-check", title, desc, up.get("url"), source="top50:money:subs")
        G.write_state(load(QUEUE, {}) or {})
    except Exception as exc:                              # noqa: BLE001
        print(f"[social] 한도 장부 기록 실패(계속): {type(exc).__name__}: {exc}")
    _commit_data("youtube")
    print(f"[social] ✅ TOP50 쇼츠 실제 업로드 · {up.get('url')} · 검수 3중 통과")
    return {"ok": True, "url": up.get("url"), "video_id": up.get("video_id"), "privacy": up.get("privacy"),
            "title": title, "checks": rc["checks"], "video": short["path"], "frames": short.get("scenes")}


def main() -> int:
    ap = argparse.ArgumentParser(description="SNS 무인 발행 배관(인스타·유튜브)")
    ap.add_argument("--live", action="store_true", help="실제 발행(Actions 안에서만)")
    ap.add_argument("--dry-run", action="store_true", help="고를 카드·문안만 확인")
    ap.add_argument("--make-assets", action="store_true", help="로컬 미리보기 카드·쇼츠 생성")
    ap.add_argument("--top50-short", action="store_true", help="TOP50 쇼츠 1건 생성(업로드 없음)")
    ap.add_argument("--top50-publish", action="store_true", help="TOP50 쇼츠 생성→3중 검수→실제 업로드")
    ap.add_argument("--only", default="instagram,youtube")
    ap.add_argument("--max", type=int, default=2, help="채널당 이번 실행 최대 건수(한도 내)")
    a = ap.parse_args()

    only = tuple(x.strip() for x in a.only.split(",") if x.strip())
    if a.top50_publish:
        r = publish_top50_short(dry=a.dry_run)
        print(json.dumps(r, ensure_ascii=False, indent=1)[:3000])
        return 0 if r.get("ok") else 1
    if a.top50_short:
        r = make_top50_short()
        print(json.dumps(r, ensure_ascii=False, indent=1)[:3000])
        return 0 if r.get("ok") else 1
    if a.make_assets:
        print(json.dumps(make_assets(), ensure_ascii=False, indent=1)[:4000])
        return 0
    if not a.live and not a.dry_run:
        print("발행은 --live, 확인은 --dry-run, 미리보기는 --make-assets")
        return 0
    res = run(only=only, dry=a.dry_run, live=a.live, max_items=max(1, a.max))
    print(json.dumps({k: res[k] for k in ("ok", "sent", "skipped")}, ensure_ascii=False, indent=1)[:4000])
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
