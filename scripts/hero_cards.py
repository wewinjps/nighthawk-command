#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""대표 이미지 카드 생성기 — 0원·자체 제작(남의 사진 0건) 1200×630 상단 이미지.

왜 필요한가
  대표 지시(2026-12-16 #41701): "팔려는제품 대표이미지가 상단에 이미지로 나오고(이미지가 가능하다면)".
  그런데 쿠팡·판매처의 상품 사진을 그대로 쓰면 저작권 침해이고, 우리 6대 절대요건(저작권 0건·
  재산권 100% 귀속)에 정면으로 어긋난다. 그래서 **주제별 대표 카드**를 직접 그려 쓴다.
  제목·핵심 팩트 3줄·브랜드 표기만으로 만든 100% 자체 창작 이미지다.

만드는 것
  assets/hero/{theme}.jpg   — 테마 8종(생활비·AI·업무·사업·학습·생활·상품비교·가이드) 1200×630
  카드 1건용 이미지도 같은 함수로 만든다(`--title ... --facts ...`).

원칙
  · 실명·연락처·계좌·상세주소를 이미지에 넣지 않는다(브랜드 이름만).
  · 확인되지 않은 가격·수익·효능을 넣지 않는다.
  · 폰트는 저장소에 있는 OFL 폰트(나눔고딕)를 먼저 쓰고, 없으면 시스템 프리텐다드로 떨어진다.
  · 워터마크·타사 로고 0건.

사용
    python3 scripts/hero_cards.py --all                 # 테마 8종 생성(기본)
    python3 scripts/hero_cards.py --title "연말정산 12월 준비" \
        --facts "12월에 서류 끝내기|1월엔 제출만|체크리스트 5줄" --theme money --out /tmp/h.jpg
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
W, H = 1200, 630
OUT_DIR = os.path.join(ROOT, "assets", "hero")
FONT_CANDIDATES = (
    os.path.join(ROOT, "assets", "fonts", "NanumGothic-Bold.ttf"),
    os.path.join(ROOT, "assets", "fonts", "NanumGothic-ExtraBold.ttf"),
    "/workspace/.fonts/Pretendard-Bold.otf",
    "/workspace/.fonts/Pretendard-ExtraBold.otf",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
)
FONT_REG_CANDIDATES = (
    os.path.join(ROOT, "assets", "fonts", "NanumGothic-Regular.ttf"),
    "/workspace/.fonts/Pretendard-Regular.otf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
)
BRAND = "MONEYARCHIVELAB"
SITE_TEXT = "wewinjps.github.io/nighthawk-command"

# 테마별 문구(제목·한 줄 소구) — 이미지 안의 글자는 이 표에서만 나온다(지어내지 않는다)
HERO_COPY = {
    "money": ("생활비·재테크", "환급·고정비·구독, 확인 순서부터"),
    "ai": ("AI·자동화", "무료 도구로 반복 업무 줄이기"),
    "work": ("업무·생산성", "템플릿·체크리스트로 시간 아끼기"),
    "biz": ("사업·판매", "원가·마진·입점 조건 확인"),
    "learn": ("학습·자격", "시험·번역·독서, 순서대로"),
    "living": ("생활·소비", "요금·배송·중고거래 체크"),
    "compare": ("상품 비교", "가격보다 단가, 단가보다 조건"),
    "guide": ("실전 가이드", "오늘 바로 쓰는 확인 순서"),
}


def _font(size: int, bold: bool = True):
    from PIL import ImageFont
    cands = FONT_CANDIDATES if bold else FONT_REG_CANDIDATES
    for p in cands:
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:                             # noqa: BLE001 - 폰트 깨지면 다음 후보
                continue
    return ImageFont.load_default()


def _hex(c: str) -> tuple:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _gradient(accent: str):
    from PIL import Image
    top = _hex(accent)
    bottom = tuple(max(0, int(v * 0.35)) for v in top)
    img = Image.new("RGB", (W, H), bottom)
    d = img.load()
    for y in range(H):
        r = y / max(1, H - 1)
        row = tuple(int(top[i] * (1 - r) + bottom[i] * r) for i in range(3))
        for x in range(W):
            d[x, y] = row
    return img


def _wrap(draw, text: str, font, max_w: int) -> list:
    words = str(text or "").split()
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if draw.textlength(cand, font=font) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render(theme: str = "guide", *, title: str = "", facts: list | None = None,
           out: str = "", sub: str = "") -> str:
    """대표 카드 1장을 그린다. out 경로를 돌려준다(실패하면 빈 문자열)."""
    from PIL import Image, ImageDraw
    import hero_layout as HL

    t = HL.HERO_THEMES.get(theme) or HL.HERO_THEMES["guide"]
    label, default_sub = HERO_COPY.get(theme, HERO_COPY["guide"])
    head = (title or label).strip()
    subline = (sub or default_sub).strip()
    lines_facts = [str(x).strip() for x in (facts or []) if str(x).strip()][:3]

    img = _gradient(t["accent"])
    d = ImageDraw.Draw(img)
    # 장식 — 큰 원 두 개(사진 없이도 시선이 제목으로 가게)
    d.ellipse([W - 330, -260, W + 300, 350], fill=tuple(max(0, int(v * 0.6)) for v in _hex(t["accent"])))
    d.ellipse([-260, H - 240, 340, H + 300], fill=tuple(max(0, int(v * 0.5)) for v in _hex(t["accent"])))
    # 왼쪽 강조 띠
    d.rectangle([0, 0, 12, H], fill=_hex(t["line"]))

    m = 76
    kicker = _font(26, True)
    d.text((m, 62), f"{BRAND} · {label}", font=kicker, fill=_hex(t["line"]))
    d.line([m, 104, m + 96, 104], fill=_hex(t["line"]), width=4)

    head_font = _font(66 if len(head) <= 26 else 56, True)
    y = 148
    for line in _wrap(d, head, head_font, W - m * 2 - 40)[:3]:
        d.text((m, y), line, font=head_font, fill=(255, 255, 255))
        y += int(head_font.size * 1.24)

    sub_font = _font(32, False)
    y += 6
    for line in _wrap(d, subline, sub_font, W - m * 2 - 40)[:2]:
        d.text((m, y), line, font=sub_font, fill=(226, 232, 240))
        y += int(sub_font.size * 1.35)

    if lines_facts:
        y += 18
        f_font = _font(30, True)
        for f in lines_facts:
            d.text((m, y), "·", font=f_font, fill=_hex(t["line"]))
            d.text((m + 26, y), f[:34], font=f_font, fill=(255, 255, 255))
            y += int(f_font.size * 1.34)

    foot = _font(24, False)
    d.text((m, H - 58), SITE_TEXT, font=foot, fill=(203, 213, 225))
    chip = "무료 가이드"
    cw = d.textlength(chip, font=foot) + 28
    d.rounded_rectangle([W - m - cw, H - 66, W - m, H - 22], radius=16,
                        outline=_hex(t["line"]), width=2)
    d.text((W - m - cw + 14, H - 58), chip, font=foot, fill=_hex(t["line"]))

    out = out or os.path.join(OUT_DIR, f"{theme}.jpg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out, "JPEG", quality=90, optimize=True)
    return out


def build_all(force: bool = False) -> dict:
    """테마 8종을 만든다(이미 있으면 건너뛴다 — 커밋 노이즈 방지)."""
    made, skipped = [], []
    for key in HERO_COPY:
        path = os.path.join(OUT_DIR, f"{key}.jpg")
        if os.path.isfile(path) and not force:
            skipped.append(key)
            continue
        try:
            render(key, out=path)
            made.append(key)
        except Exception as exc:                          # noqa: BLE001 - 한 장 실패가 전체를 막지 않는다
            print(f"[hero] {key} 생성 실패: {type(exc).__name__}: {exc}")
    return {"ok": bool(made or skipped), "made": made, "skipped": skipped,
            "count": len([k for k in HERO_COPY if os.path.isfile(os.path.join(OUT_DIR, f'{k}.jpg'))])}


def main() -> int:
    ap = argparse.ArgumentParser(description="대표 이미지 카드 생성(0원·자체 제작)")
    ap.add_argument("--all", action="store_true", help="테마 8종 생성")
    ap.add_argument("--force", action="store_true", help="이미 있어도 다시 그린다")
    ap.add_argument("--theme", default="guide")
    ap.add_argument("--title", default="")
    ap.add_argument("--sub", default="")
    ap.add_argument("--facts", default="", help="'|' 로 구분한 팩트 3줄")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if a.all or not a.title:
        res = build_all(force=a.force)
        print(f"[hero] 테마 카드 {res['count']}종 · 새로 {len(res['made'])}장 {res['made']}")
        return 0
    facts = [x for x in a.facts.split("|") if x.strip()][:3]
    path = render(a.theme, title=a.title, facts=facts, out=a.out, sub=a.sub)
    print(path or "생성 실패")
    return 0 if path else 1


if __name__ == "__main__":
    sys.exit(main())
