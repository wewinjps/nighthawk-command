#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""상단 대표이미지 · 팩트 분할 · 구매 진입로 · 사이트별 규정 — 한 곳에서 정하는 실행 규칙.

대표 지시 (2026-12-16 #41701, 원문)
  "쿠팡파트너스 연관이 있다면 아래 관련 문구.링크가능하다면 판매링크추가
   그리고 무작정 글만 쫙 적어서 볼사람없다. 적절히 팩트만 나눠서 보기쉽게 줄맞춰 나열하고 칸을 나누든
   팔려는제품 대표이미지가 상단에 이미지로 나오고(이미지가 가능하다면)
   클릭하면 바로구매가능 진입로도 나오고(가능한범위내)
   모든게 그사이트규정에 맞게 적용되야함"

이 파일이 하는 일 (문서가 아니라 코드로 강제한다)
  ① 상단 대표이미지 — 카드 본문 맨 위에 대표 이미지를 넣는다. 링크를 걸 수 있는 채널은
     이미지 자체를 클릭하면 판매·안내 페이지로 열리는 진입로(`<a><img></a>`)로 만든다.
  ② 텍스트 벽 금지 — 한 문단이 420자를 넘으면 문장 단위로 나눠 호흡을 준다(표·불릿은 그대로 둔다).
  ③ 제휴 고지 + 판매 링크 — 쿠팡·동종 제휴 카드는 대가성 고지·실제 링크·바로 구매 진입로를
     한 세트로 넣는다(공정위 추천·보증 심사지침: 경제적 대가를 밝혀야 한다).
  ④ 사이트별 규정 분기 — 채널마다 이미지/외부 링크/HTML/고지 위치가 다르다. 규칙표(CHANNEL_RULES)를
     근거로 채널에 맞는 표현만 만든다(링크가 안 눌리는 인스타는 프로필 유도, 핀은 링크 필드 등).
  ⑤ 검증 — `compliance()` 가 카드가 그 채널 규정을 지켰는지 항목별로 돌려준다.
     platform_rate_guard(발행 전)·quality100(채점)·preflight_check(회차 전)가 같은 함수를 쓴다.

지키는 선
  · 이미지는 **우리가 만든 것만** 쓴다 — 남의 상품 사진·상세페이지 캡처 0건(저작권 0건).
    판매처 사진을 그대로 쓰면 저작권 침해이므로, 제품명·핵심 수치를 담은 자체 카드(assets/hero)를 쓴다.
  · 확인되지 않은 가격·효능·수익을 이미지나 문장에 넣지 않는다.
  · 실명·연락처·주소 0건(이미지 프롬프트·본문 모두).

사용
    python3 scripts/hero_layout.py --demo                 # 샘플 카드 3종(제휴·블로그·HTML) 출력
    python3 scripts/hero_layout.py --check naver_blog --file x.md
    from hero_layout import apply, compliance, to_html
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KST = timezone(timedelta(hours=9))

SITE = "https://wewinjps.github.io/nighthawk-command"
DEALS = SITE + "/deals.html"
SHOP = SITE + "/shop.html"
GUIDES = SITE + "/guides/index.html"
TOOLS = SITE + "/live-tools/"
LITTLY = "https://litt.ly/moneyarchivelab"
HERO_DIR = "assets/hero"                     # 자체 제작 대표 이미지(테마별)
COVER_DIR = "assets/covers"                  # 자체 제작 상품 표지(900×900)

# ── 대가성 고지 (플랫폼·공정위 문구) ─────────────────────────────────────────
DISCLOSURE_COUPANG = ("이 포스팅은 쿠팡 파트너스 활동의 일환으로, "
                      "이에 따른 일정액의 수수료를 제공받습니다.")
DISCLOSURE_AFF = ("이 글에는 제휴 링크가 포함되어 있으며, 링크를 통해 구매하시면 "
                  "같은 가격에 일정액의 수수료가 지급됩니다(대가성 고지).")
DISCLOSURE_EN = ("Disclosure: this post contains affiliate links. If you buy through them, "
                 "I may earn a commission at no extra cost to you.")
DISCLOSURE_MARK = ("쿠팡 파트너스", "제휴 링크", "수수료", "affiliate", "commission", "대가성")

WALL_MAX = 420          # 한 문단 허용 길이(자). 넘으면 문장 단위로 나눈다.
MIN_PARAS = 3           # 본문이 최소 몇 문단으로 나뉘어야 '읽히는 글'인가
CTA_MARK = "▸ 구매 진입로"
CTA_MARK_INFO = "▸ 이어서 볼 곳"           # 제휴가 아닌 글 — 구매 버튼 대신 안내 진입로
CTA_MARK_EN = "▸ Buy / read more"
CTA_MARKS = (CTA_MARK, CTA_MARK_INFO, CTA_MARK_EN)
HERO_MARK = "▸ 대표 이미지"

# ── 대표 이미지 테마 — 키워드로 고르고, 없으면 guide ────────────────────────────
HERO_THEMES: dict[str, dict] = {
    "money": {"ko": "생활비·재테크", "accent": "#0f766e", "line": "#99f6e4",
              "kw": ("연말정산", "환급", "절약", "고정비", "구독", "보험", "월세", "대출",
                     "카드", "연금", "IRP", "재테크", "주식", "배당", "적금", "세금", "소득", "가계부")},
    "ai": {"ko": "AI·자동화", "accent": "#4338ca", "line": "#c7d2fe",
           "kw": ("AI", "인공지능", "프롬프트", "자동화", "챗봇", "GPT", "에이전트", "무인")},
    "work": {"ko": "업무·생산성", "accent": "#334155", "line": "#e2e8f0",
             "kw": ("업무", "생산성", "엑셀", "회의", "보고서", "템플릿", "노션", "일정", "문서")},
    "biz": {"ko": "사업·판매", "accent": "#b45309", "line": "#fde68a",
            "kw": ("사업", "판매", "마진", "원가", "입점", "스토어", "부업", "외주",
                   "공모전", "창업", "제안", "납품", "거래처")},
    "learn": {"ko": "학습·자격", "accent": "#6d28d9", "line": "#ddd6fe",
              "kw": ("공부", "자격", "시험", "영어", "번역", "독서", "학습", "책")},
    "living": {"ko": "생활·소비", "accent": "#0e7490", "line": "#a5f3fc",
               "kw": ("생활", "중고", "전기", "요금", "배송", "소비", "리뷰", "청소", "주거", "장보기")},
    "compare": {"ko": "상품 비교", "accent": "#c2410c", "line": "#fed7aa",
                "kw": ("쿠팡", "직구", "가격", "단가", "리필", "용량", "비교", "할인", "무료배송")},
    "guide": {"ko": "실전 가이드", "accent": "#1d4ed8", "line": "#bfdbfe", "kw": ()},
}

# ── 채널별 규정표 ────────────────────────────────────────────────────────────
#   image      required | optional | none   — 대표 이미지가 가능/필요한가
#   image_link anchor | native | none       — 이미지에 링크를 거는 방식(anchor=클릭 진입로)
#   html       본문이 HTML 을 받는가
#   body_link  direct | profile | description | none  — 링크를 둘 수 있는 자리
#   disclosure body_top | body_bottom | caption | description | none
#   cta        button | text | profile | none
#   cap        캡션/본문 글자 상한(0=없음)
#   why        그 채널 규정 요약(화면·보고에 그대로 쓴다)
def _r(**kw) -> dict:
    base = {"image": "optional", "image_link": "anchor", "html": False, "body_link": "direct",
            "disclosure": "body_top", "cta": "text", "cap": 0, "why": ""}
    base.update(kw)
    return base


CHANNEL_RULES: dict[str, dict] = {
    # ── 블로그·글 (HTML/마크다운 · 링크·이미지 자유) ──
    "naver_blog": _r(image="required", image_link="anchor", html=False, body_link="direct",
                     disclosure="body_top", cta="text", cap=0,
                     why="스마트에디터: 사진 첨부 후 '링크' 걸기 가능 · 본문 외부 링크 허용 · "
                         "제휴 고지는 본문 상단 또는 링크 근처"),
    "tistory": _r(image="required", image_link="anchor", html=True, body_link="direct",
                  disclosure="body_top", cta="button",
                  why="HTML 모드 지원 · 이미지에 링크 걸기 가능 · 본문 링크 자유"),
    "blogger": _r(image="required", image_link="anchor", html=True, body_link="direct",
                  disclosure="body_top", cta="button",
                  why="HTML 편집 지원 · 이미지 링크·외부 링크 자유 · 애드센스 정책상 대가성 고지 필수"),
    "cloudflare_pages": _r(image="required", image_link="anchor", html=True, body_link="direct",
                           disclosure="body_top", cta="button",
                           why="Cloudflare Pages 정적 호스팅(HTML) · 이미지·링크 자유 · 대가성 고지 본문 상단"),
    "telegraph": _r(image="required", image_link="anchor", html=False, body_link="direct",
                    disclosure="body_bottom", cta="text",
                    why="Telegraph Node: figure/img 노드 지원 · 링크 허용 · 페이지 64KB 제한"),
    "devto": _r(image="required", image_link="anchor", html=False, body_link="direct",
                disclosure="body_top", cta="text",
                why="마크다운 · 이미지 링크 허용 · 제휴 고지 본문 표기(캐노니컬 링크 유지)"),
    "hashnode": _r(image="required", image_link="anchor", html=False, body_link="direct",
                   disclosure="body_top", cta="text",
                   why="마크다운 · 이미지·링크 허용 · 커뮤니티 스팸 정책상 고지 필수"),
    "medium": _r(image="required", image_link="anchor", html=False, body_link="direct",
                 disclosure="body_top", cta="text",
                 why="이미지·링크 허용(외부 링크 nofollow) · 제휴 고지 본문 표기"),
    # ── 링크가 눌리지 않는 채널 — 프로필·첫 댓글로 유도 ──
    "instagram": _r(image="required", image_link="none", html=False, body_link="profile",
                    disclosure="caption", cta="profile", cap=2200,
                    why="캡션 안 링크는 클릭되지 않음 → 프로필 링크·첫 댓글 유도 · "
                        "대가성 고지는 캡션에 표기(#광고 또는 문장)"),
    "tiktok": _r(image="optional", image_link="none", html=False, body_link="profile",
                 disclosure="caption", cta="profile", cap=2200,
                 why="캡션 링크 비활성 → 프로필 링크 유도 · 제휴 고지 캡션 표기"),
    "pinterest": _r(image="required", image_link="native", html=False, body_link="direct",
                    disclosure="description", cta="text", cap=800,
                    why="핀은 이미지 + 링크 필드가 본체 · 설명에 대가성 고지 · 같은 이미지 반복 핀 금지"),
    "facebook": _r(image="optional", image_link="anchor", html=False, body_link="direct",
                   disclosure="body_top", cta="text", cap=0,
                   why="이미지·링크 게시 허용 · 제휴 고지 본문 표기(페이지 정책)"),
    "threads": _r(image="optional", image_link="none", html=False, body_link="direct",
                  disclosure="body_top", cta="text", cap=500,
                  why="본문 링크 1개 허용(답글에 추가 링크) · 500자 권장"),
    "sns": _r(image="optional", image_link="anchor", html=False, body_link="direct",
              disclosure="body_top", cta="text", cap=0,
              why="스레드·X·페이스북 공통: 링크 1~2개 · 같은 본문 반복 금지"),
    # 색인 핑 — 게시가 아니라 알림. 이미지·고지 대상 아님.
    "indexnow": _r(image="none", image_link="none", html=False, body_link="direct",
                   disclosure="none", cta="none", why="검색엔진 색인 알림 — 게시물이 아니다"),
    "x": _r(image="optional", image_link="none", html=False, body_link="direct",
            disclosure="body_top", cta="text", cap=280,
            why="본문 280자 · 링크 1개 · 이미지 첨부 허용"),
    # ── 영상 ──
    "youtube": _r(image="optional", image_link="none", html=False, body_link="description",
                  disclosure="description", cta="description", cap=5000,
                  why="썸네일 + 설명란 링크 · 제휴 고지는 설명란 상단"),
    # 유튜브 4채널(음악·힐링·쇼츠) — 썸네일·설명란 규정은 같다.
    "youtube_happytree_music": _r(image="optional", image_link="none", html=False,
                                 body_link="description", disclosure="description",
                                 cta="description", cap=5000,
                                 why="음원·앰비언트 채널: 썸네일 + 설명란 링크 · 제휴 링크는 원문에서만"),
    "youtube_elysian": _r(image="optional", image_link="none", html=False, body_link="description",
                          disclosure="description", cta="description", cap=5000,
                          why="감성 BGM 채널: 썸네일 + 설명란 링크 · 무관한 제휴 링크는 넣지 않는다"),
    "youtube_maeum": _r(image="optional", image_link="none", html=False, body_link="description",
                        disclosure="description", cta="description", cap=5000,
                        why="심리·관계 쇼츠 채널: 썸네일 + 설명란 링크 · 출처·본인 창작 표기"),
    # ── 판매 ──
    "smartstore": _r(image="required", image_link="native", html=True, body_link="direct",
                     disclosure="body_top", cta="button",
                     why="대표 이미지 필수 · 상품 페이지 내 구매 버튼 · 전자상거래법 표기(사업자 정보)"),
    "store": _r(image="required", image_link="native", html=True, body_link="direct",
                disclosure="body_bottom", cta="button",
                why="스토어 등록: 대표 이미지 필수 · 판매 페이지 링크 · 환불·정산 정보 표기"),
    # ── 제출·메일 (외부 링크를 넣으면 안 되는 곳) ──
    "contest": _r(image="none", image_link="none", html=False, body_link="none",
                  disclosure="none", cta="none",
                  why="공모전 제출물: 요강이 정한 형식만 · 홍보 링크·제휴 고지 삽입 금지"),
    "email": _r(image="optional", image_link="anchor", html=True, body_link="direct",
                disclosure="none", cta="text",
                why="제안·회신 메일: 본문 링크 1~2개 · 광고성 문구는 수신 동의 범위 안에서만"),
    "admin": _r(image="none", image_link="none", html=False, body_link="direct",
                disclosure="none", cta="none", why="게시가 아닌 준비 작업"),
}

DEFAULT_RULES = _r(why="규정 미확인 채널 — 이미지·링크는 최소로, 고지는 본문 상단")

# 채널 이름(라벨)에서 키를 찾는 표 — 카드가 platform 이름만 들고 있어도 분기한다.
LABEL_HINTS = (
    ("인스타", "instagram"), ("릴스", "instagram"), ("틱톡", "tiktok"),
    ("핀터레스트", "pinterest"), ("네이버", "naver_blog"), ("티스토리", "tistory"),
    ("blogger", "blogger"), ("blogspot", "blogger"), ("telegraph", "telegraph"),
    ("cloudflare", "cloudflare_pages"),
    ("dev.to", "devto"), ("hashnode", "hashnode"), ("medium", "medium"),
    ("페이스북", "facebook"), ("스레드", "threads"), ("유튜브", "youtube"), ("쇼츠", "youtube"),
    ("스마트스토어", "smartstore"), ("검로드", "store"), ("크티", "store"), ("gumroad", "store"),
    ("공모전", "contest"), ("메일", "email"),
)

# 카테고리 → 기본 채널(카드가 채널을 안 밝혔을 때)
CATEGORY_CHANNEL = {
    "coupang": "naver_blog", "affiliate": "blogger", "content": "naver_blog",
    "storefront": "store", "contest": "contest", "youtube": "youtube",
    "growth": "email", "pop": "naver_blog", "brief": "admin",
}

# 제휴 카드 — 대가성 고지·판매 링크·진입로가 법적으로 필수인 분류(우리 스토어 판매는 제외)
AFFILIATE_CATEGORIES = ("coupang", "affiliate")

# 레이아웃을 넣지 않는 카테고리 — 제출물·내부 요약은 이미지·CTA 를 붙이면 규정 위반이 된다.
NO_LAYOUT = ("contest", "brief")


def now() -> datetime:
    return datetime.now(KST)


# ════════════════════════════════════════════════════════════════════════════
# 1. 채널 판정 · 규칙 조회
# ════════════════════════════════════════════════════════════════════════════
def channel_of(post: dict | None = None, platform: str = "") -> str:
    """카드(또는 채널 이름) → 규칙표 키. 모르면 카테고리 기본값."""
    post = post or {}
    key = str(platform or post.get("platform_key") or "").strip().lower()
    if key in CHANNEL_RULES:
        return key
    label = f"{platform or ''} {post.get('platform') or ''}".lower()
    for hint, k in LABEL_HINTS:
        if hint.lower() in label:
            return k
    if key in ("blog", "content", "none", ""):
        return CATEGORY_CHANNEL.get(str(post.get("category") or ""), "naver_blog")
    return key if key in CHANNEL_RULES else "naver_blog"


def rules(platform: str) -> dict:
    out = dict(DEFAULT_RULES)
    out.update(CHANNEL_RULES.get(str(platform or "").strip().lower(), {}))
    out["key"] = str(platform or "").strip().lower()
    return out


def is_affiliate(post: dict | None) -> bool:
    """제휴(쿠팡·동종) 카드인가 — 고지·링크·진입로가 필수인 대상.

    카테고리가 분명한 카드(content·storefront 등)는 본문 문구만으로 제휴로 보지 않는다.
    (예: 믿음 가이드의 '제휴 링크가 포함될 수 있습니다' 한 줄 때문에 쿠팡 고지가 붙던 오판)
    """
    post = post or {}
    cat = str(post.get("category") or "")
    if cat in AFFILIATE_CATEGORIES:
        return True
    if cat:
        return False
    txt = f"{post.get('title') or ''} {post.get('body') or ''}"
    links = " ".join(str(c.get("url") or "") for c in (post.get("cta") or []) if isinstance(c, dict))
    return bool(re.search(r"쿠팡\s*파트너스|partners\.coupang\.com|link\.coupang\.com|어소시에이트|어필리에이트",
                          txt + " " + links, re.I))


def disclosure_for(post: dict | None) -> str:
    """카드에 맞는 대가성 고지 문장(제휴가 아니면 빈 문자열)."""
    post = post or {}
    if not is_affiliate(post):
        return ""
    txt = f"{post.get('title') or ''} {post.get('body') or ''}"
    if str(post.get("category") or "") == "coupang" or re.search(r"쿠팡|coupang", txt, re.I):
        return DISCLOSURE_COUPANG
    return DISCLOSURE_AFF


# ════════════════════════════════════════════════════════════════════════════
# 2. 대표 이미지 — 우리가 만든 것만(테마 카드 > 상품 표지 > 카드가 가진 URL)
# ════════════════════════════════════════════════════════════════════════════
def theme_of(post: dict | None) -> str:
    """제목·본문 키워드로 테마를 고른다(대표 이미지·색)."""
    post = post or {}
    txt = f"{post.get('title') or ''} {str(post.get('body') or '')[:1200]} {post.get('track') or ''}"
    cat = str(post.get("category") or "")
    best, score = ("compare" if cat in ("coupang", "affiliate") else "guide"), 0
    for key, t in HERO_THEMES.items():
        hit = sum(1 for w in t["kw"] if w and w.lower() in txt.lower())
        if hit > score:
            best, score = key, hit
    return best


def _asset_exists(rel: str) -> bool:
    return bool(rel) and os.path.isfile(os.path.join(ROOT, rel))


def cover_for(post: dict | None) -> str:
    """상품 표지(assets/covers) 중 제목과 가장 잘 맞는 1장 — 없으면 빈 값."""
    post = post or {}
    try:
        names = [n for n in os.listdir(os.path.join(ROOT, COVER_DIR)) if n.endswith((".jpg", ".png"))]
    except Exception:                                     # noqa: BLE001 - 표지 폴더가 없어도 돈다
        return ""
    hay = f"{post.get('title') or ''} {post.get('id') or ''} {post.get('track') or ''}".lower()
    best, score = "", 0
    for n in names:
        stem = os.path.splitext(n)[0]
        toks = [t for t in re.split(r"[-_]+", stem) if len(t) > 2 and not t.isdigit()]
        hit = sum(1 for t in toks if t in hay)
        if hit > score:
            best, score = f"{COVER_DIR}/{n}", hit
    return best if score >= 2 else ""


def image_for(post: dict | None) -> str:
    """대표 이미지의 공개 https 주소. (1) 카드가 이미 가진 URL (2) 우리 표지 (3) 테마 카드."""
    post = post or {}
    url = str(post.get("image") or post.get("hero_image") or "").strip()
    if url.startswith("https://"):
        return url
    rel = cover_for(post) or f"{HERO_DIR}/{theme_of(post)}.jpg"
    if not _asset_exists(rel):
        rel = f"{HERO_DIR}/guide.jpg"
    return f"{SITE}/{rel}" if _asset_exists(rel) else ""


def hero_alt(post: dict | None) -> str:
    """이미지 대체텍스트 — 제목을 그대로 쓰되 120자로 자른다(검색·접근성)."""
    post = post or {}
    t = re.sub(r"\s+", " ", str(post.get("title") or "대표 이미지")).strip()
    return t[:120] or "대표 이미지"


def _link_for(post: dict | None, platform: str = "") -> str:
    """이미지 클릭이 열릴 주소 — 카드 CTA 1순위, 없으면 상품 허브."""
    post = post or {}
    for c in (post.get("cta") or []):
        if isinstance(c, dict) and str(c.get("url") or "").startswith("http"):
            return str(c["url"])
    for k in ("link", "platform_url", "product_url"):
        v = str(post.get(k) or "")
        if v.startswith("http"):
            return v
    return DEALS


# ════════════════════════════════════════════════════════════════════════════
# 3. 블록 만들기 — hero · CTA · 고지
# ════════════════════════════════════════════════════════════════════════════
def hero_block(post: dict | None, platform: str = "") -> str:
    """마크다운 본문 맨 위에 넣는 대표 이미지 블록(채널 규정에 맞는 형태)."""
    post = post or {}
    r = rules(platform)
    img = image_for(post)
    if not img or r["image"] == "none":
        return ""
    alt = hero_alt(post)
    link = _link_for(post, platform)
    if r["image_link"] == "anchor" and r["body_link"] != "none":
        # 이미지 자체가 진입로 — 클릭하면 바로 판매·안내 페이지
        return f"[![{alt}]({img})]({link})"
    if r["image_link"] == "native":
        return f"![{alt}]({img})"
    # 링크가 눌리지 않는 채널(인스타·틱톡) — 이미지 주소와 '프로필' 안내만 남긴다
    return f"{HERO_MARK}: {img}\n\n▸ 링크는 프로필·첫 댓글에서 (캡션 링크는 눌리지 않습니다)"


def _is_english(post: dict | None) -> bool:
    """영문 카드인가 — 한글 글자 수보다 영문 단어가 많으면 영문으로 쓴다."""
    post = post or {}
    txt = f"{post.get('title') or ''} {str(post.get('body') or '')[:400]}"
    ko = len(re.findall(r"[가-힣]", txt))
    en = len(re.findall(r"\b[a-zA-Z]{3,}\b", txt))
    return en >= 8 and en * 4 > ko


def cta_block(post: dict | None, platform: str = "") -> str:
    """구매·안내 진입로 블록(채널별로 버튼/문장/프로필 유도)."""
    post = post or {}
    r = rules(platform)
    if r["cta"] == "none":
        return ""
    link = _link_for(post, platform)
    aff = is_affiliate(post)
    if _is_english(post):
        head = CTA_MARK_EN
        label = "Check the price and stock" if aff else "Read the full guide"
        tail = (f"\n- 🧾 [Today's deals hub]({DEALS})" if aff else f"\n- 🧾 [Free guides and tools]({GUIDES})")
        if r["cta"] == "profile":
            return (f"{head}\n- 👉 Product link is in the profile ({LITTLY}): captions are not clickable\n"
                    "- The same link goes in the first comment")
        return f"{head}\n- 👉 [{label}]({link})" + tail
    store = str(post.get("category") or "") == "storefront"
    head = CTA_MARK if (aff or store) else CTA_MARK_INFO
    label = ("바로 구매 — 가격·재고 확인" if aff else
             ("상품 보러 가기" if store else "자세히 보기 — 전체 내용"))
    if r["cta"] == "profile":
        return (f"{head}\n- 👉 구매·자세히 보기: 프로필 링크({LITTLY.rsplit('/', 1)[-1]}) — "
                f"{LITTLY}\n- 첫 댓글에도 같은 주소를 남깁니다(캡션 링크는 눌리지 않습니다)")
    if r["cta"] == "description":
        return f"{head}\n- 👉 {label}: {link}"
    tail = (f"\n- 🧾 [오늘의 비교·할인 모음]({DEALS})" if aff
            else f"\n- 🧾 [무료 계산기·가이드 모음]({GUIDES})")
    return f"{head}\n- 👉 [{label}]({link})" + tail


def disclosure_block(post: dict | None, platform: str = "") -> str:
    """대가성 고지 블록 — 위치는 채널 규정을 따른다(없으면 빈 문자열)."""
    post = post or {}
    text = disclosure_for(post)
    if not text:
        return ""
    r = rules(platform)
    if r["disclosure"] == "none":
        return ""
    return f"> {text}"


def cta_html(post: dict | None, platform: str = "") -> str:
    """HTML 채널용 버튼(인라인 스타일만 — script·이벤트핸들러 0건)."""
    post = post or {}
    if rules(platform)["cta"] != "button":
        return ""
    link = _link_for(post, platform)
    label = "👉 바로 구매 — 가격·재고 확인" if is_affiliate(post) else "👉 자세히 보기"
    return (f'<p style="margin:18px 0"><a href="{link}" '
            f'style="display:inline-block;padding:14px 22px;background:#0f766e;color:#fff;'
            f'border-radius:10px;text-decoration:none;font-weight:700">{label}</a></p>')


# ════════════════════════════════════════════════════════════════════════════
# 4. 팩트 분할 — 텍스트 벽을 문단·불릿·표로 나눈다
# ════════════════════════════════════════════════════════════════════════════
_STRUCT_LINE = re.compile(r"^\s*(?:\||#{1,4}\s|[-*•·]\s|▸|>|\d{1,2}[.)]\s|[①-⑳])")


def _is_structured(block: str) -> bool:
    return any(_STRUCT_LINE.match(ln) for ln in block.splitlines() if ln.strip())


def split_wall(text: str, max_chars: int = WALL_MAX) -> tuple[str, int]:
    """한 문단이 max_chars 를 넘으면 문장 단위로 나눈다(표·목록·인용은 건드리지 않는다)."""
    blocks = re.split(r"\n\s*\n", str(text or ""))
    out: list[str] = []
    changed = 0
    for b in blocks:
        b = b.strip("\n")
        if not b.strip():
            continue
        if _is_structured(b):
            out.append(b)
            continue
        flat = re.sub(r"\s+", " ", b).strip()
        if len(flat) <= max_chars:
            out.append(b)
            continue
        # 줄맞춰 나열된 팩트(한 줄 = 한 항목)는 불릿으로 바꾼다 — 가장 읽기 쉬운 형태
        lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
        if len(lines) >= 4 and max(len(ln) for ln in lines) <= 200:
            out.append("\n".join(f"- {ln}" for ln in lines))
            changed += 1
            continue
        sents = [s for s in re.split(r"(?<=[.!?。])\s+", flat) if s.strip()]
        if len(sents) < 2:
            out.append(b)
            continue
        groups, cur = [], ""
        for s in sents:
            cand = (cur + " " + s).strip()
            if cur and len(cand) > max_chars * 0.6:
                groups.append(cur)
                cur = s
            else:
                cur = cand
        if cur:
            groups.append(cur)
        if len(groups) < 2:
            out.append(b)
            continue
        for g in groups:
            out.append(g if g.endswith((".", "!", "?", "”", ")")) else g + ".")
        changed += 1
    return "\n\n".join(out), changed


def audit(post_or_text) -> dict:
    """레이아웃 진단 — 이미지·링크·고지·문단 호흡·표/불릿."""
    post = post_or_text if isinstance(post_or_text, dict) else {"body": str(post_or_text or "")}
    body = str(post.get("body") or "")
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    prose = [p for p in paras if not _is_structured(p)]
    longest = max((len(re.sub(r"\s+", " ", p)) for p in prose), default=0)
    plain_hero = HERO_MARK in body and "▸ 이미지 클릭 주소:" in body
    return {
        # 영상 게시물(릴스·쇼츠)은 영상 자체가 ①대표 이미지 역할을 한다 — media="video" 로 표시한다.
        "image": bool(re.search(r"!\[|<img\s", body)) or HERO_MARK in body or str(post.get("media") or "") == "video",
        "image_link": (bool(re.search(r"\[!\[[^\]]*\]\([^)]+\)\]\(https?://", body))
                       or bool(re.search(r"<a[^>]+>\s*<img", body)) or plain_hero),
        "link": bool(re.search(r"https?://", body)),
        "disclosure": any(m.lower() in body.lower() for m in DISCLOSURE_MARK),
        "table": any(ln.strip().startswith("|") for ln in body.splitlines()),
        "bullets": sum(1 for ln in body.splitlines() if re.match(r"^\s*[-*•·]\s|^\s*\d{1,2}[.)]\s", ln)),
        "headings": len(re.findall(r"(?m)^#{1,4}\s|^▸", body)),
        "paras": len(paras),
        "longest_para": longest,
        "wall": longest > WALL_MAX,
    }


# ════════════════════════════════════════════════════════════════════════════
# 5. 카드에 적용(idempotent) — 생성 엔진이 부르는 단일 진입점
# ════════════════════════════════════════════════════════════════════════════
def apply(post: dict, platform: str = "", *, split: bool = True) -> dict:
    """카드 1건에 상단 이미지·진입로·고지·팩트 분할을 넣는다. 두 번 불러도 중복되지 않는다."""
    rep = {"id": str(post.get("id") or ""), "channel": "", "image": "", "hero": False,
           "cta": False, "disclosure": False, "split": 0, "skipped": ""}
    if not isinstance(post, dict):
        rep["skipped"] = "카드 아님"
        return rep
    cat = str(post.get("category") or "")
    key = channel_of(post, platform)
    rep["channel"] = key
    body = str(post.get("body") or "")
    # 팩트 분할은 규정과 무관하게 모든 글에 적용한다(문단이 길면 아무도 안 읽는다).
    if split:
        body, n = split_wall(body)
        rep["split"] = n
    if cat in NO_LAYOUT or key in ("contest", "admin"):
        rep["skipped"] = f"{cat or key} — 이미지·진입로 대상 아님(제출물·내부)"
        if rep["split"]:
            post["body"] = body
        return rep
    r = rules(key)

    head: list[str] = []
    img = image_for(post)
    if img:
        post["image"] = img
        rep["image"] = img
    # ① 상단 대표 이미지
    if r["image"] != "none" and img and (img not in body) and ("![" not in body.split("\n")[0]):
        h = hero_block(post, key)
        if h:
            head.append(h)
            rep["hero"] = True
    # ② 제휴 고지 — 본문 상단(규정이 body_top/disclosure 일 때)
    _has_en_disc = bool(re.search(r"Disclosure:|may earn a commission", body))
    if r["disclosure"] in ("body_top", "caption", "description") and not _has_en_disc:
        d = disclosure_block(post, key)
        if d and d not in body:
            head.append(d)
            rep["disclosure"] = True
    # ③ 바로 구매 진입로(제휴) / 이어서 볼 곳(일반 글)
    if not any(m in body for m in CTA_MARKS):
        c = cta_block(post, key)
        if c:
            head.append(c)
            rep["cta"] = True
    # ④ 고지가 본문 하단인 채널은 끝에 붙인다
    tail = ""
    if r["disclosure"] == "body_bottom" and not _has_en_disc:
        d = disclosure_block(post, key)
        if d and d not in body:
            tail = d
            rep["disclosure"] = True

    parts = [p for p in ["\n\n".join(head), body.strip(), tail] if p]
    post["body"] = "\n\n".join(parts).strip() + "\n"
    # 이미 본문 맨 위에 대표 이미지가 있으면(생성 엔진이 먼저 넣은 경우) 그 뒤로 밀어 넣는다 —
    #   진입로가 이미지보다 위로 올라가면 '대표 이미지가 상단'이라는 규칙이 깨진다.
    if head and not rep["hero"]:
        blocks = re.split(r"\n\s*\n", post["body"], maxsplit=1)
        first = blocks[0].strip()
        if first.startswith(("![", "[![", HERO_MARK)) and len(blocks) > 1:
            post["body"] = first + "\n\n" + blocks[1].lstrip("\n")
    post["layout"] = {"channel": key, "image": bool(img), "hero": rep["hero"],
                      "cta": rep["cta"], "disclosure": rep["disclosure"],
                      "split": rep["split"],
                      "format": "상단이미지·팩트분할·진입로·고지"}
    return rep


def apply_all(items: list, platform: str = "") -> dict:
    """카드 묶음에 한 번에 적용하고 요약을 돌려준다(생산 라인 마지막 관문용)."""
    out = {"applied": 0, "images": 0, "hero": 0, "cta": 0, "disclosure": 0, "split": 0, "skipped": 0}
    for it in items or []:
        if not isinstance(it, dict):
            continue
        rep = apply(it, platform or str(it.get("platform_key") or ""))
        if rep.get("skipped"):
            out["skipped"] += 1
            continue
        out["applied"] += 1
        out["images"] += 1 if rep["image"] else 0
        out["hero"] += 1 if rep["hero"] else 0
        out["cta"] += 1 if rep["cta"] else 0
        out["disclosure"] += 1 if rep["disclosure"] else 0
        out["split"] += int(rep["split"] or 0)
    return out


# ════════════════════════════════════════════════════════════════════════════
# 6. 렌더링 — HTML(블로그·우리 사이트) · 플레인(붙여넣기용)
# ════════════════════════════════════════════════════════════════════════════
def _esc(s: str) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _inline_html(s: str) -> str:
    """인라인 변환 — 이미지 링크 → <a><img></a>, 링크 → <a>, 굵게 → <strong>."""
    t = str(s or "")
    t = re.sub(r"\[!\[([^\]]*)\]\((https?://[^\s)]+)\)\]\((https?://[^\s)]+)\)",
               lambda m: (f'<a href="{m.group(3)}"><img src="{m.group(2)}" alt="{_esc(m.group(1))}" '
                          f'style="max-width:100%;height:auto;border-radius:10px;display:block"></a>'), t)
    t = re.sub(r"!\[([^\]]*)\]\((https?://[^\s)]+)\)",
               lambda m: (f'<img src="{m.group(2)}" alt="{_esc(m.group(1))}" '
                          f'style="max-width:100%;height:auto;border-radius:10px;display:block">'), t)
    t = re.sub(r"\[([^\]]{1,120})\]\((https?://[^\s)]+)\)",
               lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', t)
    # 남은 텍스트만 이스케이프(태그는 위에서 이미 만든 것)
    parts = re.split(r"(<a [^>]*>.*?</a>|<img [^>]*>)", t)
    for i, p in enumerate(parts):
        if p.startswith(("<a ", "<img ")):
            continue
        p = _esc(p)
        p = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", p)
        p = re.sub(r"`(.+?)`", r"<code>\1</code>", p)
        parts[i] = p
    return "".join(parts)


def to_html(post: dict, platform: str = "blogger") -> str:
    """카드 본문 → HTML(블로그 HTML 모드·우리 사이트). 태그 균형·script 0건."""
    post = post if isinstance(post, dict) else {"body": str(post or "")}
    body = from_plain_hero(str(post.get("body") or ""), _link_for(post, platform))
    # 버튼을 다는 채널은 '구매 진입로' 목록을 빼고 버튼 하나로 모은다(같은 링크 중복 방지)
    if rules(platform)["cta"] == "button":
        body = _strip_cta_block(body)
    out: list[str] = []
    table: list[str] = []
    para: list[str] = []
    lst: list[str] = []
    ols: list[str] = []

    def flush_table() -> None:
        nonlocal table
        if table:
            rows = [r for r in table if not re.fullmatch(r"[|\s:\-]+", r.strip())]
            if rows:
                cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
                head, rest = cells[0], cells[1:]
                th = "".join(f"<th style='border:1px solid #e5e7eb;padding:8px;background:#f8fafc;text-align:left'>"
                             f"{_inline_html(c)}</th>" for c in head)
                tb = "".join("<tr>" + "".join(
                    f"<td style='border:1px solid #e5e7eb;padding:8px'>{_inline_html(c)}</td>"
                    for c in row) + "</tr>" for row in rest)
                out.append(f"<table style='border-collapse:collapse;width:100%'>"
                           f"<thead><tr>{th}</tr></thead><tbody>{tb}</tbody></table>")
            table = []

    def flush_para() -> None:
        nonlocal para
        if para:
            out.append("<p>" + _inline_html(" ".join(para)) + "</p>")
            para = []

    def flush_list() -> None:
        nonlocal lst, ols
        if lst:
            out.append("<ul>" + "".join(f"<li>{_inline_html(x)}</li>" for x in lst) + "</ul>")
            lst = []
        if ols:
            out.append("<ol>" + "".join(f"<li>{_inline_html(x)}</li>" for x in ols) + "</ol>")
            ols = []

    for raw in body.replace("\r", "").splitlines():
        line = raw.rstrip()
        if line.strip().startswith("|"):
            flush_para()
            flush_list()
            table.append(line)
            continue
        flush_table()
        if not line.strip():
            flush_para()
            flush_list()
            continue
        if line.startswith(">"):
            flush_para()
            flush_list()
            q = re.sub(r"^>\s?", "", line)
            if q.strip():
                out.append(f"<blockquote>{_inline_html(q)}</blockquote>")
            continue
        if re.match(r"^#{2,4}\s", line):
            flush_para()
            flush_list()
            out.append(f"<h2>{_inline_html(re.sub(r'^#{2,4}\s*', '', line))}</h2>")
            continue
        if line.startswith("▸"):
            flush_para()
            flush_list()
            out.append(f"<h3>{_inline_html(line.lstrip('▸ ').strip())}</h3>")
            continue
        if re.match(r"^[-*•·]\s+", line):
            flush_para()
            lst.append(re.sub(r"^[-*•·]\s+", "", line))
            continue
        if re.match(r"^\d{1,2}[.)]\s+", line):
            flush_para()
            if lst:
                flush_list()
            ols.append(re.sub(r"^\d{1,2}[.)]\s+", "", line))
            continue
        flush_list()
        para.append(line.strip())
    flush_table()
    flush_para()
    flush_list()
    html = "\n".join(x for x in out if x.strip())
    btn = cta_html(post, platform)
    if btn and btn not in html:
        # 첫 문단 뒤에 버튼을 넣어 '바로 구매'가 눈에 띄게 한다
        idx = html.find("</p>")
        html = (html[:idx + 4] + "\n" + btn + html[idx + 4:]) if idx > 0 else btn + "\n" + html
    return html


def from_plain_hero(body: str, link: str = "") -> str:
    """붙여넣기용 본문(`▸ 대표 이미지: URL`)을 마크다운 대표이미지 블록으로 되살린다.

    대기열 본문은 마크다운 기호를 걷어낸 텍스트다. 그대로 Blogger·DEV.to 로 보내면
    이미지가 안 나오므로, 외부 발행 직전에 이 함수로 이미지·링크를 복원한다.
    """
    text = str(body or "")
    if re.search(r"!\[", text):
        return text
    m = re.search(r"^▸ 대표 이미지:\s*(https?://\S+)", text, re.M)
    if not m:
        return text
    img = m.group(1)
    lm = re.search(r"^▸ 이미지 클릭 주소:\s*(https?://\S+)", text, re.M)
    href = (lm.group(1) if lm else "") or str(link or "") or DEALS
    alt = "대표 이미지"
    block = f"[![{alt}]({img})]({href})"
    out = []
    for line in text.splitlines():
        if re.match(r"^▸ (?:대표 이미지|이미지 클릭 주소):", line.strip()):
            continue
        out.append(line)
    return block + "\n\n" + "\n".join(out).lstrip("\n")


def _strip_cta_block(body: str) -> str:
    """'▸ 구매 진입로/이어서 볼 곳' 블록만 걷어낸다(버튼·설명으로 대체될 때)."""
    out, skip = [], False
    for line in str(body or "").splitlines():
        s = line.strip()
        if s.startswith(CTA_MARKS):
            skip = True
            continue
        if skip:
            if not s:
                skip = False
            continue
        out.append(line)
    return "\n".join(out)


def to_plain(post: dict, platform: str = "") -> str:
    """붙여넣기용 텍스트 — 마크다운 기호를 걷어내되 이미지·링크 주소는 남긴다."""
    post = post if isinstance(post, dict) else {"body": str(post or "")}
    out, table = [], []
    for line in str(post.get("body") or "").splitlines():
        r = line.rstrip()
        if r.strip().startswith("|"):
            cells = [c.strip() for c in r.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                table.append(" · ".join(c for c in cells if c))
            continue
        if table:
            out.extend(table)
            table = []
        m = re.match(r"^\[!\[([^\]]*)\]\((https?://[^\s)]+)\)\]\((https?://[^\s)]+)\)", r.strip())
        if m:
            out.append(f"{HERO_MARK}: {m.group(2)}")
            out.append(f"▸ 이미지 클릭 주소: {m.group(3)}")
            continue
        m = re.match(r"^!\[([^\]]*)\]\((https?://[^\s)]+)\)", r.strip())
        if m:
            out.append(f"{HERO_MARK}: {m.group(2)}")
            continue
        t = re.sub(r"^#{1,4}\s*", "", r).replace("▸", "▶").replace("**", "").replace("`", "")
        t = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r"\1 (\2)", t)
        t = re.sub(r"^[-*•·]\s+", "· ", t)
        out.append(t)
    if table:
        out.extend(table)
    txt = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", txt).strip()


# ════════════════════════════════════════════════════════════════════════════
# 7. 규정 준수 검증 — 발행 전(guard)·채점(quality100)·회차 전(preflight) 공용
# ════════════════════════════════════════════════════════════════════════════
def compliance(platform: str, post: dict | None = None, *, text: str = "",
               category: str = "") -> list[dict]:
    """채널 규정 대비 항목별 판정. level='block' 은 발행 금지, 'warn' 은 보완 권고."""
    post = dict(post or {})
    if text and not post.get("body"):
        post["body"] = text
    if category and not post.get("category"):
        post["category"] = category
    key = channel_of(post, platform)
    r = rules(key)
    body = str(post.get("body") or "")
    a = audit(post)
    aff = is_affiliate(post)
    out: list[dict] = []

    def add(rule: str, ok: bool, why: str, level: str = "warn") -> None:
        out.append({"rule": rule, "ok": bool(ok), "why": "" if ok else why, "level": level})

    # 제휴(쿠팡·동종) 카드는 규정 위반으로 **막고**, 일반 글은 보완 권고로만 남긴다.
    #   일반 글은 100점 채점에서 상한(94점)으로 걸리므로, 발행 자체를 막지는 않는다.
    lvl = "block" if aff else "warn"

    # ① 대표 이미지 — 이미지가 되는 채널에서 '필수'면 없으면 막는다
    if r["image"] == "required":
        add("top_image", a["image"], "본문 최상단 대표 이미지가 없음 — 이미지 가능 채널은 필수", lvl)
    elif r["image"] == "optional":
        add("top_image", a["image"], "대표 이미지 없음 — 넣으면 클릭률이 올라간다", "warn")
    # ② 이미지 클릭 진입로
    if r["image_link"] == "anchor" and r["body_link"] != "none":
        add("image_link", a["image_link"],
            "대표 이미지에 링크가 걸리지 않음 — 이미지를 누르면 바로 구매로 가야 한다", lvl)
    # ③ 바로 구매 진입로(링크)
    if r["body_link"] == "none":
        if re.search(r"https?://", body) and (key == "contest"):
            add("no_outbound", False, "제출물에 외부 링크가 들어감 — 요강 위반 우려", "block")
    elif r["body_link"] == "profile":
        add("profile_link", ("프로필" in body or "첫 댓글" in body or LITTLY in body),
            "캡션에만 링크를 넣음 — 이 채널은 프로필·첫 댓글 유도가 규정에 맞다", lvl)
    else:
        add("cta_link", a["link"], "본문에 눌리는 https 링크가 없음", lvl)
    # ④ 대가성 고지 — 제휴 카드만 필수
    if aff:
        add("disclosure", a["disclosure"],
            "제휴(쿠팡·동종) 카드에 대가성 고지 문구가 없음 — 공정위 심사지침 위반", "block")
    # ⑤ 텍스트 벽 — 읽히지 않으면 광고로도 성과가 없다
    add("fact_split", not a["wall"],
        f"한 문단이 {a['longest_para']}자 — {WALL_MAX}자 이하로 나누고 칸/불릿으로 정리", "warn")
    add("structure", (a["table"] or a["bullets"] >= 3 or a["headings"] >= 3),
        "표·불릿·소제목이 없음 — 팩트를 칸으로 나눠 보기 쉽게", "warn")
    return out


def blocking(platform: str, post: dict | None = None, **kw) -> list[dict]:
    """막아야 하는 위반만(발행 전 게이트가 쓰는 형태)."""
    return [x for x in compliance(platform, post, **kw) if not x["ok"] and x["level"] == "block"]


# ════════════════════════════════════════════════════════════════════════════
# 8. CLI — 샘플 출력·검증
# ════════════════════════════════════════════════════════════════════════════
def sample_coupang() -> dict:
    """샘플 ① 쿠팡 제휴 글 — 훅·비교 3점·표·맞는 사람/비추·진입로·고지."""
    return {
        "id": "sample-coupang-01", "category": "coupang", "platform_key": "naver_blog",
        "platform": "네이버 블로그",
        "title": "샴푸 리필 1L — 단가부터 확인하는 구매 기준 3가지",
        "body": ("## 1L 리필, 같은 가격인데 절반만 남는 이유\n"
                 "대부분 리필을 살 때 화면에 보이는 가격만 봅니다. 같은 1L라도 구성(×개수)과 배송 조건이 다르면 "
                 "실제 단가는 두 배까지 벌어집니다. 이 글은 가격을 단정하지 않고, 결제 직전에 확인해야 하는 순서만 남깁니다.\n\n"
                 "## 3가지 비교 포인트\n"
                 "1. **용량×개수** — 1L 1개와 500ml 2개는 같은 양이지만 단가가 다릅니다.\n"
                 "2. **호환 펌프** — 리필형은 기존 용기·펌프가 맞아야 첫 구매 비용이 늘지 않습니다.\n"
                 "3. **배송 조건** — 무료배송 기준금액과 도착 예정일을 함께 봐야 총액이 보입니다.\n\n"
                 "## 한눈에 비교표\n"
                 "| 항목 | 이 상품 | 비교할 때 볼 것 |\n|---|---|---|\n"
                 "| 표기 가격 | 9,900원(예시) | 같은 구성으로 다시 계산 |\n"
                 "| 용량 | 1L | 500ml×2와 단가 비교 |\n"
                 "| 배송 | 무료배송 기준 별도 | 결제 화면에서 확인 |\n\n"
                 "## 누구에게 맞고, 누구에게는 비추\n"
                 "- 👍 **맞는 분** — 리필만 사서 쓰는 습관이 이미 있는 분\n"
                 "- 🙅 **비추** — 전용 용기 호환을 확인하지 않은 분\n\n"
                 "## 사기 전에 확인할 실패 사례\n"
                 "① 구성만 보고 샀다가 용량이 작은 경우 ② 호환 부품이 따로인 경우 ③ 배송 기간을 오해한 경우.\n\n"
                 "▸ 실행\n"
                 "1. 위 진입로에서 결제 직전 금액을 확인한다.\n"
                 "2. 같은 상품이 국내 배송으로 더 싼지 검색어로 한 번 더 본다.\n\n"
                 "▸ 점검\n"
                 "- 24시간 뒤 파트너스 리포트에서 클릭 수를 확인한다."),
        "cta": [{"label": "상품 링크", "url": "https://partners.coupang.com"},
                {"label": "구매 링크 모음", "url": LITTLY}],
        "tags": ["쿠팡파트너스", "리필", "단가비교"],
    }


def sample_blog() -> dict:
    """샘플 ② 일반 블로그 글 — 표·체크리스트·확인처 링크."""
    return {
        "id": "sample-blog-01", "category": "content", "platform_key": "naver_blog",
        "platform": "네이버 블로그",
        "title": "연말정산 12월 준비 — 1월에 두 번 일하지 않는 순서",
        "body": ("## 12월에 끝내는 세 가지\n"
                 "카드·의료비·교육비 사용 내역을 홈택스에서 내려받아 한 폴더에 모읍니다. 간소화자료에 잡히지 않는 "
                 "항목(안경, 보청기, 일부 월세)은 영수증을 미리 챙겨 둡니다. 부양가족 변동은 회사 인사팀에 12월 안에 알려야 "
                 "1월에 서류를 다시 만들지 않습니다. 월세 세액공제는 계약서와 이체 내역이 함께 있어야 인정되므로, 현금으로 냈다면 "
                 "지금부터라도 계좌이체로 바꾸는 편이 안전합니다. 연금저축·IRP 납입 마감은 12월 31일이라 남은 한도부터 확인합니다.\n\n"
                 "## 1월에 바로 쓰는 체크리스트\n"
                 "| 순서 | 할 일 | 확인처 |\n|---|---|---|\n"
                 "| 1 | 간소화자료 미리보기 | 홈택스 |\n"
                 "| 2 | 누락 영수증 스캔 | 내 폴더 |\n"
                 "| 3 | 부양가족 변동 통보 | 인사팀 |\n\n"
                 "## 실행 순서\n"
                 "① 홈택스에 로그인한다 ② 미리보기 화면을 캡처한다 ③ 체크리스트 1번을 처리한다.\n\n"
                 "## 점검·증빙\n"
                 "처리 뒤에는 날짜와 화면 캡처를 남깁니다. 다음 달 같은 날 다시 열어 숫자가 달라졌는지 확인하세요.\n\n"
                 "## 확인처와 링크\n"
                 "- 국세청 홈택스: https://www.hometax.go.kr\n"
                 "- 국세청 안내: https://www.nts.go.kr"),
        "cta": [{"label": "가이드 전체 보기", "url": GUIDES}],
        "tags": ["연말정산", "절약", "체크리스트"],
    }


def _print_sample(name: str, post: dict, platform: str = "") -> None:
    p = dict(post)
    rep = apply(p, platform)
    key = rep["channel"]
    print("=" * 78)
    print(f"[{name}] {p.get('title')} · 채널 {key} · 적용 {rep}")
    print("─" * 78)
    print(f"image : {rep['image']}")
    print(f"audit : {json.dumps(audit(p), ensure_ascii=False)}")
    print(f"규정  : {json.dumps(compliance(key, p), ensure_ascii=False)[:400]}")
    print("─" * 78)
    print(p["body"][:1400])
    if name.startswith("html"):
        print("─" * 78)
        print(to_html(p, key)[:1600])


def main() -> int:
    ap = argparse.ArgumentParser(description="상단이미지·팩트분할·진입로·규정 (hero_layout)")
    ap.add_argument("--demo", action="store_true", help="샘플 3종(제휴·블로그·HTML) 출력")
    ap.add_argument("--check", default="", help="채널 키(예: naver_blog)")
    ap.add_argument("--file", default="", help="검사할 본문 파일")
    ap.add_argument("--rules", action="store_true", help="채널별 규정표 출력")
    a = ap.parse_args()

    if a.rules:
        for k, v in CHANNEL_RULES.items():
            print(f"- {k:12} image={v['image']:8} link={v['body_link']:11} "
                  f"disclosure={v['disclosure']:12} cta={v['cta']}\n    {v['why']}")
        return 0
    if a.check:
        body = ""
        if a.file:
            with open(a.file, encoding="utf-8") as f:
                body = f.read()
        res = compliance(a.check, {"body": body})
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if not [x for x in res if not x["ok"] and x["level"] == "block"] else 1
    cu, bl = sample_coupang(), sample_blog()
    _print_sample("쿠팡 제휴", cu, "naver_blog")
    _print_sample("일반 블로그", bl, "naver_blog")
    _print_sample("HTML 렌더", cu, "blogger")
    return 0


if __name__ == "__main__":
    sys.exit(main())
