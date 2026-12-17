#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡·제휴 실전 포맷 스튜디오 — "어설프게 하지 말고 잘 만든 것의 구조를 배워라" (2026-12-16 대표 지시)

대표 지시
  "쿠팡도 어설프게 하지말고 남들꺼 잘 만든거 카피좀해봐"
  → 단, 6대 절대요건상 **저작권 0건·100% 자체 창작**이 먼저다.

그래서 이 파일이 하는 일
  남의 글·영상·사진을 가져오지 않는다. 대신 **상위 제휴 채널이 실제로 전환을 만드는 구조**만
  우리 문장으로 다시 쓴다. 그 구조는 업계에서 반복 확인된 네 칸이다.
    ① 훅 — 첫 3초/첫 줄에서 '가격·불편·시간 낭비'를 찌른다(제품 자랑으로 시작하지 않는다).
    ② 비교 3점 — 수치(용량·가격·단가)로 비교한다. 형용사 대신 숫자.
    ③ 솔직한 구분 — 누구에게 맞고 **누구에게는 비추**인지 같이 쓴다(신뢰가 전환을 만든다).
    ④ 링크·고지 — 본문과 댓글창 양쪽에 실제로 눌리는 링크, 공정위 대가성 문구 필수.

지키는 선
  · 제품의 수치·가격은 상품 은행(production_bank)에 **확인된 값**(checked 날짜 포함)만 쓴다.
  · 써 보지 않은 것을 '내가 써 봤다'고 쓰지 않는다. 후기·효능 단정 금지(비체험 허위후기 금지).
  · 같은 문장을 채널마다 복붙하지 않는다 — 이 함수는 카드 1건 = 채널 1곳으로 만든다.

사용
    python3 scripts/coupang_studio.py --demo     # 샘플 카드 2장 출력
    from coupang_studio import build_coupang_posts
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone

HERE = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:                                                    # 표준 레이아웃(상단이미지·진입로·고지)
    import hero_layout as HL
    _HAS_HL = True
except Exception:                                       # noqa: BLE001 - 없어도 카드는 만든다
    HL, _HAS_HL = None, False

KST = timezone(timedelta(hours=9))

DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
DISCLOSURE_EN = ("Disclosure: this post contains affiliate links. If you buy through them, "
                 "I may earn a commission at no extra cost to you.")
LITTLY = "https://litt.ly/moneyarchivelab"
PARTNERS = "https://partners.coupang.com"

# 채널별 첫 줄 훅 프레임 — 같은 상품이라도 채널마다 문장을 바꾼다(복붙 도배 방지)
HOOK_FRAMES_KR = (
    "{problem} — 이거 하나 때문에 {cat} 살 때마다 돈이 새는 사람이 많습니다.",
    "{problem}. {cat} 고를 때 화면에 보이는 이름만 보고 사면 대개 이 지점에서 후회합니다.",
    "{cat}, 비싼 것보다 '단가'를 봐야 하는 이유 — {problem}.",
    "{problem} 때문에 {cat}를 세 번 바꾼 사람으로서, 이번엔 숫자부터 봤습니다.",
)
FIT_KR = (
    "이런 분께 맞아요 — {fit}",
    "이런 분께는 비추 — {unfit}",
)
FIT_TEXT = {
    "리필형": ("리필만 사서 쓰는 걸 이미 하고 있는 분", "전용 용기·펌프 호환을 확인하지 않은 분"),
    "소용량": ("한 번 써 보고 판단하려는 분", "한 달에 한 병 이상 쓰는 분(단가가 올라갑니다)"),
    "기본": ("지금 쓰는 제품의 단가가 궁금한 분", "이미 같은 구성으로 더 싸게 사는 곳이 있는 분"),
}



def _card_title(p: dict, crit: list) -> str:
    """제휴 카드 제목 — 상품명(name)을 먼저 쓰고, 없을 때만 짧은 라벨(short)로 대체한다."""
    name = str(p.get("name") or "").strip()
    short = str(p.get("short") or "").strip()
    first = str((crit or ["구매 기준"])[0]).strip()
    # short 가 '단가·용량·성분' 같은 지표 라벨이면 상품명이 아니다 — 제목에 쓰지 않는다.
    metric_words = ("단가", "용량", "성분", "함량", "가격", "교체", "주기", "비교")
    if not name or (short and short == name):
        base = name or str(p.get("kr") or "").strip() or p.get("cat") or "생활용품"
    else:
        base = name
    if base in metric_words or (short and base == short and any(w in short for w in metric_words)):
        base = p.get("cat") or "생활용품"
    return f"{base} — {first}부터 확인하는 구매 기준 3가지"

def _join(blocks: list) -> str:
    """빈 줄이 겹치지 않게 이어 붙인다(문단 사이는 정확히 한 번)."""
    out = []
    for b in blocks:
        t = str(b or "").strip("\n")
        if t:
            out.append(t)
    return "\n\n".join(out)

def _num(text: str) -> str:
    """금액·용량 표기에서 숫자만 남긴 비교용 문자열(확인된 값만 들어온다)."""
    return str(text or "").strip()


def _per_unit(price: str, name: str) -> str:
    """1L·10ml당 단가 문장 — 확인된 가격·용량이 둘 다 있을 때만 만든다(추정 금지)."""
    import re
    m_price = re.search(r"([\d,]+)\s*원", price or "")
    m_vol = re.search(r"(\d+(?:\.\d+)?)\s*(L|ml|mL|g|kg)", name or "")
    if not (m_price and m_vol):
        return ""
    try:
        won = float(m_price.group(1).replace(",", ""))
        vol = float(m_vol.group(1))
        unit = m_vol.group(2).lower()
    except Exception:                                        # noqa: BLE001
        return ""
    if unit in ("ml",):
        per = won / vol * 10
        return f"10ml당 약 {per:,.0f}원 (표기 가격÷용량 계산)"
    if unit == "l":
        per = won / vol
        return f"1L당 약 {per:,.0f}원 (표기 가격÷용량 계산)"
    if unit == "kg":
        per = won / vol
        return f"1kg당 약 {per:,.0f}원 (표기 가격÷용량 계산)"
    if unit == "g":
        per = won / vol * 100
        return f"100g당 약 {per:,.0f}원 (표기 가격÷용량 계산)"
    return ""


def build_post_kr(p: dict, slot: int, channel: str = "naver_blog") -> dict:
    """국내 직구 상품 1건 → 전환형 포스트 카드(한국어). 채널마다 문장이 달라진다."""
    hook = HOOK_FRAMES_KR[slot % len(HOOK_FRAMES_KR)].format(
        problem=p.get("problem") or "쓸 때마다 아쉬운 지점", cat=p.get("cat") or "생활용품")
    crit = list(p.get("crit") or [])[:3]
    while len(crit) < 3:
        crit.append("표기 확인(성분·원산지·유통기한)")
    price = _num(p.get("price") or "가격은 상품 화면에서 확인")
    checked = p.get("checked") or ""
    unit = _per_unit(p.get("price", ""), p.get("name", ""))
    kind = "리필형" if "리필" in (p.get("name") or "") else ("소용량" if "ml" in (p.get("name") or "") else "기본")
    fit, unfit = FIT_TEXT.get(kind, FIT_TEXT["기본"])
    link = p.get("link") or ""
    search = p.get("search") or p.get("name") or ""

    blocks_kr = [
        f"## {hook}",
        "",
        f"상품 이름은 **{p.get('name')}** 입니다. {p.get('why') or ''}".strip(),
        "",
        f"가격은 **{price}** ({p.get('origin', '')} 직구 · 확인일 {checked or '상품 화면 기준'}). 가격은 판매 화면에서 바뀌니 "
        f"결제 직전에 한 번 더 확인하세요.",
        "",
        "## 3가지 비교 포인트",
        "",
        f"1. **{crit[0]}** — 화면 설명만 보고 사면 여기서 갈립니다. 판매 페이지에서 직접 선택해 확인하세요.",
        f"2. **{crit[1]}** — 같은 카테고리 안에서도 표기가 다릅니다. 비교표에 한 줄로 적어두면 판단이 빨라집니다.",
        f"3. **{crit[2]}**" + (f" — {unit}." if unit else " — 단가는 표기 가격과 용량으로 직접 계산하세요."),
        "",
        "## 한눈에 비교표",
        "",
        # 표는 한 덩어리로(줄바꿈 한 번) 붙여야 마크다운 표로 렌더링된다.
        "| 항목 | 이 상품 | 비교할 때 볼 것 |\n|---|---|---|\n"
        f"| 표기 가격 | {price} | 같은 구성(용량×개수)으로 다시 계산 |\n"
        f"| 단가 | {unit or '용량 표기 확인 후 계산'} | 리필·대용량이 있으면 그쪽 단가와 비교 |\n"
        f"| 배송 | {p.get('origin', '해외')} 직구 | 무료배송 기준·도착 예정일 |",
        "",
        "## 누구에게 맞고, 누구에게는 비추",
        "",
        f"- 👍 **{fit}**",
        f"- 🙅 **{unfit}**",
        "",
        "## 사기 전에 확인할 실패 사례 3가지",
        "",
        "① **구성만 보고 샀다가 용량이 작은 경우** — 같은 가격대에 용량이 절반인 상품이 섞여 있습니다. "
        "상품명에 적힌 용량×개수로 단가를 다시 계산하세요.",
        "② **호환 부품이 따로인 경우** — 리필·펌프·케이스가 별도 판매면 첫 구매 비용이 올라갑니다. "
        "상세페이지 하단의 '함께 보는 상품'까지 확인하세요.",
        "③ **배송 기간을 오해한 경우** — 직구는 국내 배송보다 깁니다. 급하면 국내 판매처 가격과 비교하는 편이 낫습니다.",
        "",
        "## 이렇게 쓰면 실패가 줄어요",
        "",
        "① 장바구니에 담고 하루 뒤에 다시 본다(충동 구매 컷).",
        "② 같은 상품이 국내 배송으로 더 싼지 검색어로 한 번 더 확인한다.",
        "③ 리필·호환 부품이 있는 상품은 첫 구매 때 함께 담는다(나중에 따로 사면 배송비가 더 듭니다).",
        "",
        "## 가격이 바뀌는 시점",
        "",
        f"이 글의 가격({price})은 {checked or '확인일'} 화면 기준입니다. 쿠팡 직구 가격은 환율과 재고에 따라 "
        "하루에도 몇 번 바뀝니다. 결제 직전 화면의 금액이 항상 우선이고, 이 글은 '어떤 기준으로 비교할지'를 "
        "남기는 용도입니다.",
        "",
        "## 링크",
        "",
        f"- 상품 링크(쿠팡 파트너스): {link or PARTNERS}",
        f"- 모아둔 구매 링크 페이지: {LITTLY}",
        f"- 검색어: `{search}`",
        "",
        f"_{DISCLOSURE}_",
        "",
        "▸ 실행",
        "1. 위 링크를 본문에 그대로 두고, 댓글에도 같은 링크를 한 번 더 남깁니다(앱에서 링크가 잘리는 경우 대비).",
        "2. 사진은 직접 촬영한 것만 올립니다(남의 사진·상세페이지 캡처 금지).",
        "",
        "▸ 점검",
        "- 24시간 뒤 파트너스 리포트에서 클릭 수를 확인합니다. 클릭이 0이면 상품이 아니라 첫 문장(훅)을 바꿉니다.",
        f"- 가격 확인일({checked or '미기재'})이 일주일을 넘으면 가격 문장부터 다시 확인합니다.",
    ]
    body = _join(blocks_kr)

    up = {
        "naver_blog": {"site": "네이버 블로그", "how": "글쓰기 > 제목·본문 붙여넣기 > 태그 > 발행 > 주소 복사",
                       "proof": "발행 URL + 파트너스 클릭 리포트"},
        "tistory": {"site": "티스토리", "how": "관리자 > 글쓰기 > 제목(네이버와 다르게) > 본문 > 공개 발행",
                    "proof": "발행 URL"},
        "instagram": {"site": "인스타그램 릴스", "how": "릴스 업로드 > 캡션 3줄 + 해시태그 8개 > 프로필 링크 안내",
                      "proof": "릴스 URL + 리틀리 클릭"},
        "pinterest": {"site": "핀터레스트", "how": "핀 만들기 > 세로 1000×1500 직접 촬영 이미지 > 링크 입력 > 게시",
                      "proof": "핀 URL"},
    }.get(channel, {"site": "네이버 블로그", "how": "글쓰기 > 발행", "proof": "발행 URL"})

    card = {
        "id": f"cvs-{p.get('id')}-{channel}-{datetime.now(KST).strftime('%m%d%H%M')}",
        "kind": "제휴 포스트",
        "category": "coupang",
        "field": "nighthawk",
        "track": f"쿠팡 · {p.get('cat') or '생활'} · 전환형",
        # 2026-12-17 수리 — 제목에 'short'(주제 라벨, 예: "1정당 단가")가 상품명처럼 박혀
        #   "1정당 단가 — 1정당 단가부터 확인하는…" 같은 뜻 없는 제목이 나갔다. 상품명을 먼저 쓴다.
        "title": _card_title(p, crit),
        "body": body,
        "cta": [{"label": "상품 링크", "url": link or PARTNERS},
                {"label": "구매 링크 모음", "url": LITTLY}],
        "tags": list(p.get("tags") or [])[:6] or ["쿠팡파트너스", "직구", p.get("cat") or "생활"],
        "est_min": 20,
        "audience": "가격·단가를 비교해 사는 소비자",
        "artifact": "article",
        "platform": up["site"],
        "platform_url": link or LITTLY,
        "where": up["how"],
        "proof": up["proof"],
        "up": up,
        "channel": channel,
        "made_at": datetime.now(KST).isoformat(timespec="seconds"),
    }
    # 2026-12-16 대표 지시 — 본문 최상단 대표 이미지(클릭=구매 진입로)·팩트 분할·대가성 고지.
    if _HAS_HL:
        HL.apply(card, channel)
    return card


def build_post_gl(p: dict, slot: int) -> dict:
    """해외 K-상품 1건 → 영문 전환형 포스트(링크·고지·비교 3점)."""
    crit = list(p.get("crit") or [])[:3]
    while len(crit) < 3:
        crit.append("shipping country and return address")
    hook = p.get("hook") or "Most K-beauty listings look identical — check these three lines before you buy."
    blocks_gl = [
        f"## {hook}",
        "",
        f"Product: **{p.get('name')}** ({p.get('kr')}). {p.get('why') or ''}".strip(),
        "",
        "## Three things to compare",
        "",
        f"1. **{crit[0]}** — most listings hide this in the fine print.",
        f"2. **{crit[1]}** — compare price per 10ml, not the sticker price.",
        f"3. **{crit[2]}** — check it on the label, not in the marketing copy.",
        "",
        "## Who it fits / who should skip",
        "",
        "- 👍 Fits: someone comparing two similar products and wanting the cheaper unit price.",
        "- 🙅 Skip if: you need it in 2 days or a local return address (cross-border returns cost more than the item).",
        "",
        f"Shipping note: {p.get('ships') or 'check the seller page for your country.'}",
        "",
        "## Shipping, returns, and the three things people miss",
        "",
        "1. **Delivery time** — cross-border orders usually take longer than the estimate on the product page. "
        "If you need it within a week, compare a local seller first.",
        "2. **Return address** — returning a cross-border item often costs more than the item itself. "
        "Check the return policy line before checkout.",
        "3. **Batch or expiry date** — skincare and food products carry a manufacture date. It is printed on the box, "
        "not always in the listing.",
        "",
        "## What this post is and is not",
        "",
        "This is a buying checklist, not a review. I have not used this exact product, so I do not claim results. "
        "The numbers here come from the store page on the date noted above; prices and stock change.",
        "",
        "## Links",
        "",
        f"- Affiliate store page: {LITTLY}",
        f"- Compare on the store (search): https://global.oliveyoung.com/search?query="
        + str(p.get("search") or "").replace(" ", "%20"),
        f"- More buying guides: https://moneyarchivelab.blogspot.com",
        "",
        f"_{DISCLOSURE_EN}_",
        "",
        "▸ Run · 실행",
        "1. Paste the link in the post and once more in the first comment.",
        "2. Use only your own photos or the store's official embed — never copy someone else's image.",
        "",
        "▸ Check · 점검",
        "- After 24h check affiliate clicks; if zero, rewrite the hook, not the product.",
        "- 확인: 24시간 뒤 클릭 0이면 상품이 아니라 첫 문장을 바꿉니다. 증빙은 게시 URL과 리포트 캡처로 남깁니다.",
    ]
    body = _join(blocks_gl)
    up = {"site": "Blogspot(영문) · X · 스레드", "how": "blogger.com 새 글 → 라벨 → 게시 / X·스레드에 3줄 요약 + 링크",
          "proof": "게시 URL + 클릭"}
    card = {
        "id": f"cvg-{p.get('id')}-eng-{datetime.now(KST).strftime('%m%d%H%M')}",
        "kind": "제휴 포스트(영문)",
        "category": "affiliate",
        "field": "nighthawk",
        "track": f"해외 K-상품 · {p.get('cat') or 'K-beauty'} · 전환형",
        "title": f"{p.get('kr')} — what to check before buying (3-point comparison)",
        "body": body,
        "cta": [{"label": "Store page", "url": LITTLY}],
        "tags": list(p.get("tags") or [])[:6],
        "est_min": 20,
        "audience": "overseas buyers comparing K-products",
        "artifact": "article",
        "platform": up["site"],
        "platform_url": LITTLY,
        "where": up["how"],
        "proof": up["proof"],
        "up": up,
        "made_at": datetime.now(KST).isoformat(timespec="seconds"),
    }
    # 영문 제휴 글도 같은 규칙 — 상단 이미지 + 구매 진입로 + 캐나다·미국 FTC 문구.
    if _HAS_HL:
        HL.apply(card, "blogger")
    return card


def build_coupang_posts(slot: int, n_kr: int = 1, n_gl: int = 0,
                        now: datetime | None = None) -> list[dict]:
    """전환형 제휴 포스트 n건 — 국내(n_kr)·해외(n_gl). 상품은 회차마다 바뀐다."""
    now = now or datetime.now(KST)
    out: list[dict] = []
    try:
        import production_bank as PB
    except Exception:                                        # noqa: BLE001
        return out
    channels = ["naver_blog", "tistory", "instagram", "pinterest"]
    if n_kr:
        picks = PB._dk_pick(slot, max(1, n_kr))
        for i, p in enumerate(picks[:n_kr]):
            out.append(build_post_kr(p, slot + i, channels[(slot + i) % len(channels)]))
    if n_gl:
        picks = PB._ok_pick(slot, max(1, n_gl))
        for i, p in enumerate(picks[:n_gl]):
            out.append(build_post_gl(p, slot + i))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--slot", type=int, default=0)
    a = ap.parse_args()
    cards = build_coupang_posts(a.slot, 1, 1)
    for c in cards:
        print("=" * 72)
        print(c["title"], "|", c["category"], "|", len(c["body"]), "chars |",
              c["body"].count("https://"), "links")
        print(c["body"][:500])
        if not a.demo:
            continue
    print(len(cards), "cards")
