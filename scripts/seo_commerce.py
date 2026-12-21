#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""구매 전환 엔진 — 광고 카피 · 1클릭 구매 CTA · Schema.org Offer · sitemap · IndexNow.

왜 만들었나 (2026-12-14 대표 지시)
  "내가 커맨드센터를 활용해 제작된 구매가능한 요소들이 전부 대형 검색엔진들 … 에서 볼수있게 연동"
  "바로 들어가서 구매가되게끔"
  "그에 맞게 광고제작이 되서 구매충동까지 이어지게 다 설계해"
  "커맨드센터나 자체ai가 하게끔 체계정비"
  "지금껏 만든 모든게 다 그리되게해줘.차후 생성되는 모든것까지"

무엇을 하나 (회차마다 자동 · 피클 손 없이)
  ① 구매충동형 광고 카피 — 상품별 pain 헤드라인 · 결과 3가지 · 가격/가치 · 신뢰 3줄을
     `data/purchase-catalog.json` 에서 읽어 페이지 상단 블록과 meta/OG 로 만든다.
  ② 1클릭 즉시 구매 — 첫 화면 상단 큰 CTA + 모바일 하단 고정 바. 링크는 판매처 실주소만 쓴다.
  ③ Schema.org — Product/Book/SoftwareApplication + Offer(url·price·priceCurrency·availability InStock),
     BreadcrumbList, FAQPage, ItemList(허브) 를 실제 값으로 생성.
  ④ 사이트 전체 소급 — 저장소의 모든 HTML(루트·guides·live-tools·deals·pop-templates·en·shop)에
     같은 블록을 넣는다(마커 교체 방식 · 두 번 넣지 않음).
  ⑤ sitemap.xml — 실제 파일 기준으로 다시 만들고, 내용 해시가 바뀐 페이지만 lastmod 를 올린다.
  ⑥ IndexNow — 새로 바뀐 URL 만 `api.indexnow.org` 로 실시간 핑(키 파일은 사이트 루트).
  ⑦ 상태 — `data/seo-status.json` (관제판이 읽는다).

사용
    python3 scripts/seo_commerce.py --all              # 상품페이지 생성 + 소급 주입 + sitemap + IndexNow
    python3 scripts/seo_commerce.py --build            # 생성·주입·sitemap (핑 없음)
    python3 scripts/seo_commerce.py --ping             # 바뀐 URL 만 IndexNow 핑
    python3 scripts/seo_commerce.py --check-links      # 판매처 URL 전수 확인(죽은 링크 0 확인)
    python3 scripts/seo_commerce.py --status           # 상태 요약 출력

원칙
  · 0원 — 외부 유료 서비스 없음. IndexNow 는 키 파일 하나로 끝난다.
  · 없는 것을 있는 척하지 않는다 — 확인되지 않은 링크는 상품 목록에 넣지 않는다(check-links).
  · 수익·성과 보장 문구 0건. 페이지에 실제로 담긴 내용만 쓴다.
  · 실명·연락처·주소·계좌 0건.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import i18n_global as I18N          # 다국어 사전·hreflang·에셋 (2026-12-14 #36808)
import i18n_products as I18NP

SITE = "https://wewinjps.github.io/nighthawk-command"
CATALOG = os.path.join(ROOT, "data", "purchase-catalog.json")
STATUS = os.path.join(ROOT, "data", "seo-status.json")
ENGINES = os.path.join(ROOT, "data", "seo-engines.json")
SITEMAP = os.path.join(ROOT, "sitemap.xml")
INDEXNOW_KEY = "e6be7b9fe86bc6ad5ef4c73dd44f424f"
INDEXNOW_KEYFILE = os.path.join(ROOT, INDEXNOW_KEY + ".txt")
INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
KST = timezone(timedelta(hours=9))

ICON = SITE + "/icons/icon-512.png"
MARK_B = "<!-- NH-AD:BEGIN -->"
MARK_E = "<!-- NH-AD:END -->"
PRESENTATION = os.path.join(ROOT, "data", "shop-presentation.json")


def load_presentation() -> dict:
    """진열 순서·칩·이름 정정 — 없는 파일이면 빈 값으로 두고 원래 순서를 쓴다."""
    return _load(PRESENTATION, {}) or {}


def apply_presentation(cat: dict, pres: dict) -> dict:
    """상품 이름·소개를 소비자용으로 정정하고, 진열 정보를 붙인다(원본 파일은 건드리지 않는다)."""
    rename = pres.get("rename") or {}
    for p in cat.get("products", []):
        fix = rename.get(p.get("id")) or {}
        for k in ("title", "pain", "meta_title", "meta_desc", "outcomes", "tags", "value"):
            if fix.get(k):
                p[k] = fix[k]
        p["chip"] = (pres.get("chips") or {}).get(p.get("id"), "")
        p["verified"] = clean_verified(p.get("verified"))
    return cat


def clean_verified(v) -> str:
    """'2026-12-14 HTTP 200 · og:title 확인' 같은 내부 점검 문구를 소비자용 날짜로 줄인다."""
    m = re.search(r"\d{4}-\d{2}-\d{2}", str(v or ""))
    return m.group(0) if m else ""

# 가이드/웹툴 페이지 → 가장 가까운 상품(키워드 매칭). 매칭이 없으면 상품 허브로 보낸다.
GUIDE_MAP = (
    (("jeonse", "전세", "월세", "보증금"), "support-yearend-2027"),
    (("yearend", "연말정산", "지원금", "공제"), "support-yearend-2027"),
    (("stock", "주식", "배당", "차트"), "stock-technical-2027"),
    (("loan", "대출", "대환", "금리"), "loan-half-2027"),
    (("insurance", "실손", "보험"), "insurance-switch-2027"),
    (("pension", "퇴직", "연금", "IRP"), "pension-irp-2027"),
    (("cheongyak", "청약", "줍줍", "내집"), "cheongyak-2027"),
    (("ebook", "전자책", "bookk", "부크크", "ctee", "크티", "gumroad", "검로드"), "support-yearend-2027"),
    (("ai", "prompt", "프롬프트"), "prompt-pack-100"),
    (("budget", "가계부", "고정비", "절약"), "budget-tracker-2027"),
    (("freelance", "프리랜서", "인보이스", "외주"), "freelancer-os-2027"),
)


def _now() -> datetime:
    return datetime.now(KST)


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    if os.path.basename(path) == "seo-status.json":
        # 관제판(engines.js)이 fetch 대신 <script> 로 바로 읽는 사본.
        with open(os.path.join(os.path.dirname(path), "seo-status.js"), "w", encoding="utf-8") as f:
            f.write("/* 자동 생성 — scripts/seo_commerce.py · fetch 없이 읽는 색인 상태 */\n")
            f.write("window.NH_SEO_STATUS = ")
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
            f.write(";\n")


def esc(t) -> str:
    return html.escape(str(t), quote=True)


def price_txt(p: dict) -> str:
    return p.get("price_label") or (f"${p['price']}" if p.get("currency") == "USD" else f"{p['price']:,}원")


def cover_rel(p: dict, prefix: str = "") -> str:
    """상품 표지 상대경로(있으면). 없으면 빈 문자열 — 깨진 이미지를 내보내지 않는다."""
    path = os.path.join(ROOT, "assets", "covers", str(p.get("slug")) + ".jpg")
    return f"{prefix}assets/covers/{p['slug']}.jpg" if os.path.isfile(path) else ""


def cover_url(p: dict) -> str:
    """og:image 용 절대주소(없으면 사이트 아이콘)."""
    rel = cover_rel(p)
    return f"{SITE}/assets/covers/{p['slug']}.jpg" if rel else ICON


def page_url(p: dict) -> str:
    return f"{SITE}/shop/{p['slug']}.html"


def alt_urls(url: str) -> dict:
    """같은 페이지의 언어별 주소(사이트맵 xhtml:link·og 대체 링크용)."""
    return {l["hreflang"]: I18N.lang_url(url, l["code"]) for l in I18N.LANGS}


def i18n_scripts(prefix: str = "") -> str:
    """문구·상품 사전 → 런타임 순서로 넣는다(defer 는 문서 순서대로 실행된다)."""
    p = prefix
    return (f'<script src="{p}data/i18n-strings.js" defer></script>\r\n'
            f'<script src="{p}data/i18n-catalog.js" defer></script>\r\n'
            f'<script src="{p}i18n-global.js" defer></script>')


# ── 광고 블록 HTML ───────────────────────────────────────────────────────────
AD_CSS = """
<style>
.nhad{--ink:#12161c;--line:#e3e7ee;--acc:#0f6b4f;--acc2:#ff5a1f;margin:0 0 18px;border:1px solid var(--line);border-radius:16px;background:linear-gradient(180deg,#fffdf7,#ffffff);box-shadow:0 8px 24px rgba(16,24,40,.06);overflow:hidden;font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",sans-serif}
.nhad *{box-sizing:border-box}
.nhad-top{background:var(--acc);color:#fff;font-size:12px;font-weight:800;letter-spacing:.04em;padding:7px 14px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.nhad-top b{background:#ffd76a;color:#1c1405;border-radius:999px;padding:1px 8px;font-size:11px}
.nhad-body{padding:16px 16px 14px}
.nhad h2.nhad-h{font-size:clamp(19px,4.4vw,25px);line-height:1.32;margin:0 0 10px;color:var(--ink);letter-spacing:-.02em}
.nhad-h em{font-style:normal;background:linear-gradient(transparent 62%,#ffe58a 62%);padding:0 2px}
.nhad ul.nhad-c{margin:0 0 12px;padding:0;list-style:none}
.nhad ul.nhad-c li{position:relative;padding-left:26px;margin:6px 0;font-size:15px;line-height:1.5;color:#26303d}
.nhad ul.nhad-c li:before{content:"✓";position:absolute;left:0;top:0;width:19px;height:19px;border-radius:999px;background:#e7f6ee;color:var(--acc);font-size:12px;font-weight:900;display:flex;align-items:center;justify-content:center}
.nhad-price{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin:2px 0 10px}
.nhad-price b{font-size:26px;color:var(--acc2);letter-spacing:-.02em}
.nhad-price s{color:#98a2b3;font-size:14px}
.nhad-price span{font-size:13px;color:#475467}
.nhad-cta{display:block;text-align:center;background:var(--acc2);color:#fff;text-decoration:none;font-weight:900;font-size:17px;padding:15px 18px;border-radius:12px;box-shadow:0 6px 16px rgba(255,90,31,.32)}
.nhad-cta:active{transform:translateY(1px)}
.nhad-cta small{display:block;font-weight:600;font-size:12px;opacity:.92;margin-top:3px}
.nhad-alt{margin:10px 0 0;font-size:13px;color:#475467;text-align:center}
.nhad-alt a{color:var(--acc);font-weight:700}
.nhad-trust{margin:10px 0 0;padding:0;list-style:none;display:flex;gap:6px 14px;flex-wrap:wrap;font-size:12.5px;color:#475467}
.nhad-trust li:before{content:"🛡 ";font-size:11px}
.nhad-sticky{--acc2:#ff5a1f;--line:#e3e7ee;position:fixed;left:0;right:0;bottom:0;z-index:9990;display:none;padding:9px 12px calc(9px + env(safe-area-inset-bottom));background:rgba(255,255,255,.97);border-top:1px solid var(--line);box-shadow:0 -6px 18px rgba(16,24,40,.10);backdrop-filter:blur(6px)}
.nhad-sticky a{display:flex;align-items:center;justify-content:center;gap:8px;background:#ff5a1f;color:#fff;text-decoration:none;font-weight:900;font-size:16px;padding:13px 16px;border-radius:12px}
.nhad-sticky a small{font-weight:700;font-size:12px;opacity:.95}
@media (max-width:820px){.nhad-sticky{display:block}body{padding-bottom:78px}}
</style>
"""


def ad_block(p: dict, *, rank: str = "") -> str:
    """상단 광고형 전환 블록 + 모바일 하단 고정 바.

    다국어 슬롯(data-slot)을 달아 두면 i18n-global.js 가 접속 언어로 다시 그린다.
    자바스크립트가 없어도 한국어 원문 그대로 보인다(점진적 향상).
    """
    url = p["url"]
    slug, store = esc(p["slug"]), esc(p.get("store", ""))
    price = esc(price_txt(p))
    outs = "".join(f'<li>{esc(o)}</li>' for o in p["outcomes"][:3])
    trust = "".join("<li>" + esc(x) + "</li>" for x in (
        I18N.ui("trust_instant"),
        I18N.ui("trust_secure").replace("{store}", p.get("store", "")),
        I18N.ui("trust_refund").replace("{store}", p.get("store", "")),
    ))
    alts = ""
    if p.get("alt"):
        links = " · ".join(f'<a href="{esc(a["url"])}" target="_blank" rel="noopener sponsored">{esc(a["store"])} {esc(a.get("price_label",""))}</a>'
                           for a in p["alt"][:3])
        alts = (f'<p class="nhad-alt"><span data-slot="ad-alt-prefix">{esc(I18N.ui("ad_alt_prefix"))}</span> {links}</p>')
    top_rank = f'<b data-slot="ad-badge">{esc(rank)}</b>' if rank else f'<b data-slot="ad-badge">{esc(I18N.ui("ad_instant"))}</b>'
    return f"""{MARK_B}
{AD_CSS}
<section class="nhad" id="nhAd" aria-label="구매 안내" data-nhad="{slug}" data-store="{store}" data-price="{price}" data-rank="{esc(rank)}">
  <div class="nhad-top"><span data-slot="ad-store">{store} 판매 중</span>{top_rank}<span data-slot="ad-after">결제 후 바로 받습니다</span></div>
  <div class="nhad-body">
    <h2 class="nhad-h" data-slot="ad-head">{ad_headline(p)}</h2>
    <ul class="nhad-c" data-slot="ad-outs">{outs}</ul>
    <div class="nhad-price"><b data-slot="ad-price">{price}</b><span data-slot="ad-value">{esc(p.get('value',''))}</span></div>
    <a class="nhad-cta" href="{esc(url)}" target="_blank" rel="noopener sponsored" data-slot="ad-cta">
      지금 바로 구매하기 · {price} →
      <small>{esc(p.get('store',''))}에서 결제 · 즉시 다운로드</small>
    </a>
    {alts}
    <ul class="nhad-trust" data-slot="ad-trust">{trust}</ul>
  </div>
</section>
<div class="nhad-sticky" data-nhad="{slug}" data-store="{store}" data-price="{price}"><a href="{esc(url)}" target="_blank" rel="noopener sponsored" data-slot="ad-cta">지금 바로 구매하기 · {price} <small>→</small></a></div>
{MARK_E}"""


def ad_headline(p: dict) -> str:
    """제목 + 혜택 한 줄 — 큰 글씨는 두 줄을 넘기지 않는다(표지 덕지덕지 금지)."""
    gain = p["outcomes"][0].rstrip(".")
    return f'<em>{esc(p["title"])}</em> — {esc(gain)}.'


# ── 구조화 데이터 ────────────────────────────────────────────────────────────
def offer_ld(p: dict) -> dict:
    offer = {
        "@type": "Offer",
        "url": p["url"],
        "price": (f"{p['price']:.2f}" if p.get("currency") == "USD" else int(p["price"])),
        "priceCurrency": p.get("currency", "KRW"),
        "availability": "https://schema.org/InStock",
        "itemCondition": "https://schema.org/NewCondition",
        "seller": {"@type": "Organization", "name": "MoneyArchiveLab", "url": SITE + "/"},
    }
    if p.get("price_valid_until"):
        offer["priceValidUntil"] = p["price_valid_until"]
    return offer


def product_ld(p: dict) -> dict:
    kind = p.get("type", "Product")
    node = {
        "@type": kind,
        "@id": page_url(p) + "#product",
        "name": p["title"],
        "description": p.get("meta_desc") or p.get("value", ""),
        "url": page_url(p),
        "image": [ICON],
        "brand": {"@type": "Brand", "name": "MoneyArchiveLab"},
        "offers": offer_ld(p),
        "inLanguage": "ko",
    }
    if kind == "Book":
        node["bookFormat"] = "https://schema.org/EBook"
        node["author"] = {"@type": "Organization", "name": "MoneyArchiveLab"}
        node["publisher"] = {"@type": "Organization", "name": "MoneyArchiveLab"}
    if kind == "SoftwareApplication":
        node["applicationCategory"] = "BusinessApplication"
        node["operatingSystem"] = "Web, Windows, macOS, Android, iOS"
    return node


def ld_json(obj) -> str:
    return ('<script type="application/ld+json">'
            + json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
            + "</script>")


def breadcrumb_ld(p: dict) -> dict:
    return {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "구매 가능한 자료", "item": SITE + "/shop.html"},
            {"@type": "ListItem", "position": 3, "name": p["title"], "item": page_url(p)},
        ],
    }


def faq_ld(p: dict) -> dict:
    alts = p.get("alt") or []
    alt_txt = ("또한 " + ", ".join(f"{a['store']}({a.get('price_label','')})" for a in alts) + "에서도 같은 자료를 살 수 있습니다.") if alts else ""
    qa = [
        ("어디서 결제하나요?", f"{p['store']}에서 결제합니다. 버튼을 누르면 바로 그 상품 결제 화면으로 이동합니다. {alt_txt}".strip()),
        ("결제하면 언제 받을 수 있나요?", "디지털 상품이라 결제가 끝나면 곧바로 내려받을 수 있습니다. 배송을 기다리지 않습니다."),
        ("무엇이 들어 있나요?", f"{p.get('value','')}."),
    ]
    return {
        "@context": "https://schema.org", "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qa],
    }


# ── 상품 페이지 ─────────────────────────────────────────────────────────────
PRODUCT_TPL = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{meta_title}</title>
<meta name="description" content="{meta_desc}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta name="keywords" content="{keywords}">
<meta name="author" content="MoneyArchiveLab">
<meta property="og:site_name" content="MoneyArchiveLab">
{og_locales}
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{meta_title}">
<meta property="og:description" content="{meta_desc}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{ogimg}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{meta_title}">
<meta name="twitter:description" content="{meta_desc}">
<meta name="twitter:image" content="{icon}">
{hreflang}
{ld}
{i18n_head}
<style>
body{{margin:0;background:#f6f7f9;color:#12161c;font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",sans-serif}}
.wrap{{max-width:760px;margin:0 auto;padding:18px 16px 40px}}
a.brand{{display:inline-block;font-weight:900;color:#0f6b4f;text-decoration:none;font-size:14px;margin-bottom:10px}}
nav.hub{{display:flex;gap:12px;flex-wrap:wrap;font-size:13px;margin-bottom:14px;padding-right:76px}}
nav.hub a{{color:#475467;text-decoration:none}}
nav.hub a:hover{{color:#0f6b4f}}
h1{{font-size:clamp(21px,4.6vw,27px);line-height:1.3;margin:6px 0 8px;letter-spacing:-.02em}}
.lede{{color:#475467;font-size:15px;line-height:1.6;margin:0 0 16px}}
.card{{background:#fff;border:1px solid #e3e7ee;border-radius:14px;padding:16px;margin:14px 0}}
.card h2{{font-size:17px;margin:0 0 10px}}
.card ul{{margin:0;padding-left:18px;line-height:1.7;font-size:14.5px;color:#344054}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th,td{{border-bottom:1px solid #eef1f5;padding:8px 4px;text-align:left}}
th{{color:#667085;font-weight:700;width:34%}}
.notice{{font-size:12.5px;color:#667085;line-height:1.65}}
img.cover{{display:block;width:100%;max-width:420px;height:auto;border-radius:14px;margin:4px 0 18px;border:1px solid #e6e9ee}}
footer{{margin-top:24px;font-size:12px;color:#667085;line-height:1.7}}
footer a{{color:#0f6b4f}}
</style>
</head>
<body data-nh-page="product" data-ko-title="{meta_title}">
<div class="wrap" data-nh-product="{slug}" data-price="{price}" data-store="{store}">
  <a class="brand" href="../shop.html" data-i18n="brand">MoneyArchiveLab</a>
  <nav class="hub">
    <a href="../shop.html" data-i18n="nav_shop">전체 상품</a>
    <a href="../guides/index.html" data-i18n="nav_guides">가이드</a>
    <a href="../live-tools/index.html" data-i18n="nav_tools">무료 계산기</a>
    <a href="../tools/creative-tools.html">무료 창작도구 45</a>
    <a href="../deals.html" data-i18n="nav_deals">오늘의 특가</a>
  </nav>
  {cover}
  <h1 data-slot="title">{title}</h1>
  <p class="lede" data-slot="pain">{pain}</p>
{audio}
{ad}
  <section class="card">
    <h2 data-i18n="p_what">이 자료에 들어 있는 것</h2>
    <table>
      <tr><th data-i18n="p_form">형태</th><td data-slot="value">{value}</td></tr>
      <tr><th data-i18n="p_store">판매처</th><td data-slot="store">{store}</td></tr>
      <tr><th data-i18n="p_price">가격</th><td><b data-slot="price">{price}</b></td></tr>
      <tr><th data-i18n="p_how">받는 방법</th><td data-i18n="p_how_val">결제 직후 내려받기(배송 없음)</td></tr>
      <tr><th data-i18n="p_verified">가격 확인</th><td>{verified}</td></tr>
    </table>
  </section>
  <section class="card">
    <h2 data-i18n="p_who">누구에게 맞나요</h2>
    <ul data-slot="who">
      <li>{out1}</li>
      <li>{out2}</li>
      <li>{value}</li>
    </ul>
  </section>
  <section class="card">
    <h2 data-i18n="p_faq">자주 묻는 질문</h2>
    <ul data-slot="faq">
      <li><b>어디서 결제하나요?</b> {store}에서 결제합니다. 위 버튼을 누르면 그 상품 결제 화면으로 바로 이동합니다.</li>
      <li><b>언제 받나요?</b> 디지털 상품이라 결제 직후 받습니다.</li>
      <li><b>무엇이 들어 있나요?</b> {value}.</li>
      <li><b>환불은?</b> 각 판매처의 환불 정책을 따릅니다.</li>
    </ul>
  </section>
  <p class="notice" data-i18n="shop_notice">{disclosure}</p>
  <footer>
    <p data-i18n="p_footer1">가격·재고는 판매처 화면이 기준입니다. 개인정보(이름·연락처·주소)는 받지 않습니다.</p>
    <p><span data-i18n="p_footer2">© 2026 MoneyArchiveLab</span> · <a href="../shop.html" data-i18n="nav_shop">전체 상품</a> · <a href="../guides/index.html" data-i18n="nav_guides">가이드</a> · <a href="../live-tools/index.html" data-i18n="nav_tools">무료 계산기</a></p>
  </footer>
</div>
</body>
</html>
"""

def cover_html(p: dict) -> str:
    c = cover_rel(p, "../")
    if not c:
        return ""
    return (f'<img class="cover" src="{esc(c)}" width="900" height="900" '
            f'alt="{esc(p["title"])} 표지" loading="eager" decoding="async">')


DISCLOSURE = ("대가성 고지 — 이 페이지의 구매 링크는 각 판매처의 판매 페이지로 연결되며, "
              "구매가 이루어지면 판매 수수료를 받을 수 있습니다. 가격은 확인일 기준입니다.")


def _hms(sec) -> str:
    sec = int(round(float(sec or 0)))
    h, r = divmod(sec, 3600)
    m, s2 = divmod(r, 60)
    return ("%d시간 %d분" % (h, m)) if h else ("%d분 %d초" % (m, s2))


def audio_block(p: dict) -> str:
    """고전 오디오북 — 챕터별 MP3 플레이어 + 7개 언어 문구 + PDF 미리보기.
    assets/audio/<slug>/tracks_meta.json 이 있을 때만 붙는다(일반 전자책은 빈 문자열).
    """
    slug = str(p.get("slug") or "")
    base = os.path.join(ROOT, "assets", "audio", slug)
    mp = os.path.join(base, "tracks_meta.json")
    if not os.path.isfile(mp):
        return ""
    try:
        with open(mp, encoding="utf-8") as f:
            tm = json.load(f)
    except Exception:                                        # noqa: BLE001
        return ""
    rows = []
    for t in tm.get("tracks") or []:
        i = int(t.get("idx", 0)) + 1
        rows.append('<button type="button" class="trk" data-src="../assets/audio/%s/%s" data-title="%s">'
                    '<span class="tn">%02d</span><span class="tt">%s</span><span class="td">%s</span></button>'
                    % (esc(slug), esc(t.get("web", "")), esc(t.get("title", "")), i,
                       esc(t.get("title", "")), esc(_hms(t.get("duration_s")))))
    if not rows:
        return ""
    tracks_html = "\n".join(rows)
    ch_n, ch_unit, title_ko = "", "장", ""
    manp = os.path.join(ROOT, "data", "classics-books", slug, "manifest.json")
    try:
        with open(manp, encoding="utf-8") as f:
            man = json.load(f)
        title_ko = str(man.get("title_ko") or "")
        ch_unit = str(man.get("unit") or "장")
        ch_n = str(man.get("chapters") or "")
        if not ch_n:
            bp = os.path.join(ROOT, "assets", "classics", slug, "build.json")
            if os.path.isfile(bp):
                ch_n = str((json.load(open(bp, encoding="utf-8")).get("features") or {}).get("chapters") or "")
    except Exception:                                        # noqa: BLE001
        pass
    has_pdf = os.path.isfile(os.path.join(ROOT, "assets", "classics", slug, "book.pdf"))
    vars_json = esc(json.dumps({"title": title_ko, "ch": ch_n, "unit": ch_unit}, ensure_ascii=False))
    dur_vars = esc(json.dumps({"dur": _hms(tm.get("duration_s") or 0)}, ensure_ascii=False))
    pdf_link = ("<a class=\"pv\" href=\"../assets/classics/%s/book.pdf\" target=\"_blank\" rel=\"noopener\" "
                "data-i18n=\"preview_link\">PDF 미리보기 열기 (원문 대조·요약표 포함)</a>" % esc(slug)) if has_pdf else ""
    return (
        '<style>'
        '.player{background:#0f1a17;color:#e9f2ed;border-radius:16px;padding:14px 14px 10px;margin:14px 0 4px}'
        '.player h2{font-size:15px;margin:0 0 8px;color:#9fd4b8}'
        '.player audio{width:100%%;margin:6px 0 8px}'
        '.trk{display:flex;width:100%%;gap:10px;align-items:center;background:#152521;color:#e9f2ed;'
        'border:1px solid #1f3a33;border-radius:10px;padding:9px 11px;margin:6px 0;font-size:13.5px;'
        'text-align:left;cursor:pointer}'
        '.trk:hover,.trk.on{background:#1d3a32;border-color:#3e7d68}'
        '.trk .tn{color:#8fc9aa;font-weight:800;min-width:22px}'
        '.trk .tt{flex:1;font-weight:700}'
        '.trk .td{color:#9fb8ad;font-size:12px;white-space:nowrap}'
        '.playnote{font-size:12px;color:#9fb8ad;margin:4px 0 2px}'
        'a.pv{display:block;font-size:13px;color:#0f6b4f;margin-top:8px}'
        '</style>'
        '<div class="player" id="player">'
        '<h2 data-i18n="audio_title">오디오북 미리듣기 · 전체 재생</h2>'
        '<audio id="au" controls preload="none" src="../assets/audio/%s/track-01.mp3"></audio>'
        '<p class="playnote" id="nowplaying" data-i18n="audio_pick">트랙을 누르면 바로 재생됩니다.</p>'
        '<div id="tracks">%s</div>'
        '<p class="playnote" data-i18n="audio_note" data-vars=\'%s\'>자연 성우 음성 · MP3 24kHz 모노 48kbps · '
        'EBU R128 -14 LUFS 정규화 · 총 %s</p>'
        '</div>'
        '<section class="card"><h2 data-i18n="story_title">이 책을 읽는 순서</h2>'
        '<p class="notice" data-i18n="story_body" data-vars=\'%s\'>%s %s%s을 순서대로 읽고, 각 %s 끝의 2026년 실전 해설과 '
        '오늘 해볼 것 3개를 따라간다. 부록에는 4주 실천 노트, 한눈에 보기, 원문 대조 24문장, 실전 워크시트가 들어 있다.</p>%s</section>'
        '<script>(function(){var au=document.getElementById("au"),np=document.getElementById("nowplaying");'
        'var btns=document.querySelectorAll("#tracks .trk");'
        'function play(b){var src=b.getAttribute("data-src");btns.forEach(function(x){x.classList.remove("on");});'
        'b.classList.add("on");au.src=src;au.play();if(np){np.textContent=b.getAttribute("data-title");}}'
        'btns.forEach(function(b){b.addEventListener("click",function(){play(b);});});'
        'au.addEventListener("ended",function(){var c=document.querySelector("#tracks .trk.on");if(!c)return;'
        'var n=c.nextElementSibling;if(n&&n.classList.contains("trk")){play(n);}});})();</script>'
        % (esc(slug), tracks_html, dur_vars, esc(_hms(tm.get("duration_s") or 0)),
           vars_json, esc(title_ko), esc(ch_n), esc(ch_unit), esc(ch_unit), pdf_link))


def build_product_page(p: dict) -> str:
    ld = "\n".join([ld_json({"@context": "https://schema.org", **product_ld(p)}),
                    ld_json(breadcrumb_ld(p)), ld_json(faq_ld(p))])
    return PRODUCT_TPL.format(
        meta_title=esc(p["meta_title"]), meta_desc=esc(p["meta_desc"]), url=page_url(p),
        keywords=esc(", ".join(p.get("tags", []) + [p["title"], "즉시 다운로드", p.get("store", "")])),
        og_type="book" if p.get("type") == "Book" else "product",
        og_locales=I18N.og_locales("ko"),
        hreflang=I18N.hreflang_links(page_url(p)),
        i18n_head=i18n_scripts("../"),
        icon=ICON, ogimg=cover_url(p), cover=cover_html(p), ld=ld, slug=esc(p["slug"]),
        title=esc(p["title"]), pain=esc(p["pain"]), ad=ad_block(p),
        value=esc(p.get("value", "")), store=esc(p.get("store", "")), price=esc(price_txt(p)),
        verified=esc(p.get("verified", "")),
        out1=esc(p["outcomes"][0]), out2=esc(p["outcomes"][1] if len(p["outcomes"]) > 1 else ""),
        disclosure=esc(DISCLOSURE), audio=audio_block(p))


def _card(p: dict, hero: bool = False) -> str:
    alt = ""
    if p.get("alt"):
        alt = " · " + " / ".join(f'{esc(a["store"])} {esc(a.get("price_label",""))}' for a in p["alt"][:2])
    chip = f'<span class="chip">{esc(p["chip"])}</span>' if p.get("chip") else ""
    pain = esc(p.get("hook") or p["pain"])
    outs = "".join(f"<li>{esc(o)}</li>" for o in p["outcomes"][:2])
    cls = "hero-card" if hero else "p"
    thumb = ""
    if hero:
        c = cover_rel(p)
        if c:
            thumb = f'<img class="thumb" src="{esc(c)}" alt="{esc(p["title"])}" loading="lazy">'
    return (f'<article class="{cls}" data-nh-product="{esc(p["slug"])}" data-price="{esc(price_txt(p))}" data-store="{esc(p.get("store",""))}">'
            f'{thumb}{chip}<h3><a href="shop/{esc(p["slug"])}.html" data-slot="title">{esc(p["title"])}</a></h3>'
            f'<p class="p-pain" data-slot="pain">{pain}</p>'
            f'<ul data-slot="outs">{outs}</ul>'
            f'<div class="p-row"><b data-slot="price">{esc(price_txt(p))}</b><span data-slot="store">{esc(p.get("store",""))}{alt}</span></div>'
            f'<a class="p-btn" href="{esc(p["url"])}" target="_blank" rel="noopener sponsored" data-slot="cta">구매하기 · {esc(price_txt(p))} →</a>'
            f'<a class="p-detail" href="shop/{esc(p["slug"])}.html" data-slot="detail">구성·미리보기</a>'
            '</article>')


def build_shop(cat: dict) -> str:
    ps = cat["products"]
    by_id = {p["id"]: p for p in ps}
    pres = cat.get("_presentation") or {}
    n = len(ps)

    for h in (pres.get("hero") or []):
        if h.get("id") in by_id and h.get("hook"):
            by_id[h["id"]]["hook"] = h["hook"]
    hero = "".join(_card(by_id[h["id"]], hero=True)
                   for h in (pres.get("hero") or []) if h.get("id") in by_id)

    groups_html = ""
    used = set()
    for g in (pres.get("groups") or []):
        items = [by_id[i] for i in g.get("items", []) if i in by_id]
        if not items:
            continue
        used.update(p["id"] for p in items)
        cards = "".join(_card(p) for p in items)
        groups_html += (f'<section class="grp" id="g-{esc(g["key"])}">'
                        f'<h2>{esc(g["title"])}</h2><p class="gdesc">{esc(g.get("desc",""))}</p>'
                        f'<div class="grid">{cards}</div></section>')
    rest = [p for p in ps if p["id"] not in used]
    if rest:
        groups_html += ('<section class="grp"><h2>그 밖의 자료</h2><p class="gdesc">구성과 가격을 그대로 적었습니다.</p>'
                        f'<div class="grid">{"".join(_card(p) for p in rest)}</div></section>')

    item_list = {
        "@context": "https://schema.org", "@type": "ItemList",
        "name": "구매 가능한 자료 전체",
        "itemListElement": [{"@type": "ListItem", "position": i, "url": page_url(p), "name": p["title"]}
                            for i, p in enumerate(ps, 1)],
    }
    title = f"지금 필요한 자료 {n}종 — 연말정산·가계부·사업 파일·프롬프트"
    desc = f"결제하면 바로 받는 자료 {n}종. 연말정산 체크리스트, 가계부 엑셀, 1인사업 재무 시트, AI 프롬프트 팩까지. 가격과 판매처를 그대로 적었습니다."
    return f"""<!doctype html>
<html lang="ko"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} | MoneyArchiveLab</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE}/shop.html">
<meta name="robots" content="index,follow,max-image-preview:large">
{I18N.og_locales('ko')}
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{SITE}/shop.html">
<meta property="og:image" content="{ICON}">
<meta name="twitter:card" content="summary_large_image">
{I18N.hreflang_links(SITE + '/shop.html')}
{ld_json(item_list)}
{i18n_scripts('')}
<style>
body{{margin:0;background:#fbfbfc;font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;color:#12161c}}
.wrap{{max-width:980px;margin:0 auto;padding:18px 18px 56px}}
a.brand{{font-weight:900;color:#0f6b4f;text-decoration:none;font-size:15px;letter-spacing:-.02em}}
nav.hub{{display:flex;gap:16px;flex-wrap:wrap;font-size:13.5px;margin:14px 0 26px}}
nav.hub a{{color:#5b6470;text-decoration:none}}
nav.hub a:hover{{color:#0f6b4f}}
h1{{font-size:clamp(24px,4.2vw,36px);margin:6px 0 8px;letter-spacing:-.035em;line-height:1.28}}
.lede{{color:#5b6470;margin:0 0 26px;line-height:1.65;max-width:680px;font-size:16px}}
.hero-label{{font-size:12px;font-weight:800;letter-spacing:.1em;color:#c2410c;margin:0 0 10px}}
.hero{{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:14px;margin:0 0 34px}}
.hero-card{{background:#fff;border:1px solid #e2e6ec;border-radius:16px;padding:18px;display:flex;flex-direction:column;box-shadow:0 6px 20px rgba(16,24,40,.05)}}
.hero-card img.thumb{{width:100%;height:auto;border-radius:10px;margin:0 0 12px;border:1px solid #e6e9ee}}
.hero-card h3{{font-size:17px;margin:6px 0 8px;line-height:1.35;letter-spacing:-.02em}}
.hero-card h3 a{{color:#12161c;text-decoration:none}}
.chip{{align-self:flex-start;font-size:11px;font-weight:800;color:#0f6b4f;background:#eaf5f0;border-radius:999px;padding:3px 9px;letter-spacing:.02em}}
.grp{{margin:34px 0 0}}
.grp h2{{font-size:20px;margin:0 0 4px;letter-spacing:-.02em}}
.gdesc{{color:#7a838e;font-size:14px;margin:0 0 14px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:14px}}
.p{{background:#fff;border:1px solid #e6e9ee;border-radius:14px;padding:16px;display:flex;flex-direction:column}}
.p h3{{font-size:16px;margin:6px 0 6px;line-height:1.35;letter-spacing:-.015em}}
.p h3 a{{color:#12161c;text-decoration:none}}
.p-pain{{font-size:13.5px;color:#6b7480;margin:0 0 8px;line-height:1.55}}
.p ul{{margin:0 0 10px;padding-left:16px;font-size:13px;color:#31404d;line-height:1.55}}
.p-row,.hero-card .p-row{{display:flex;justify-content:space-between;gap:8px;font-size:13px;color:#5b6470;margin:auto 0 10px}}
.p-row b{{color:#c2410c;font-size:18px}}
.p-btn{{display:block;text-align:center;background:#0f6b4f;color:#fff;text-decoration:none;font-weight:800;padding:11px;border-radius:10px;font-size:14.5px}}
.p-btn:hover{{filter:brightness(1.08)}}
.p-detail{{display:block;text-align:center;color:#5b6470;font-size:12.5px;margin-top:7px;text-decoration:none}}
.notice{{font-size:12.5px;color:#7a838e;line-height:1.7;margin-top:34px;border-top:1px solid #e6e9ee;padding-top:16px}}
footer{{margin-top:22px;font-size:12px;color:#8a929c}}
footer a{{color:#6b7480}}
</style></head>
<body data-nh-page="shop" data-vars='{{"n":{n}}}' data-ko-title="{esc(title)}">
<div class="wrap">
  <a class="brand" href="shop.html" data-i18n="brand">MoneyArchiveLab</a>
  <nav class="hub">
    <a href="guides/index.html" data-i18n="nav_guides">가이드</a>
    <a href="live-tools/index.html" data-i18n="nav_tools">무료 계산기</a>
    <a href="tools/creative-tools.html">무료 창작도구 45</a>
    <a href="deals.html" data-i18n="nav_deals">오늘의 특가</a>
  </nav>
  <h1 data-slot="shop-h1">{esc(str(n))}가지, 지금 필요한 것부터</h1>
  <p class="lede" data-slot="shop-lede">가계부·연말정산·사업 파일·프롬프트처럼 바로 쓰는 자료만 모았습니다. 결제하면 그 자리에서 내려받고, 가격과 판매처를 숨기지 않고 적었습니다.</p>
  <p class="hero-label">먼저 볼 것</p>
  <div class="hero">{hero}</div>
{groups_html}
  <p class="notice" data-i18n="shop_notice">{esc(DISCLOSURE)}</p>
  <footer>
    <p><span data-i18n="p_footer2">© 2026 MoneyArchiveLab</span> · <a href="guides/index.html">가이드</a> · <a href="live-tools/index.html">무료 계산기</a> · <a href="privacy.html">개인정보 처리방침</a></p>
  </footer>
</div>
</body></html>
"""


# ── 기존 페이지 소급 주입 ────────────────────────────────────────────────────
def pick_product(cat: dict, rel: str) -> dict | None:
    ps = cat["products"]
    low = rel.lower()
    for keys, pid in GUIDE_MAP:
        if any(k.lower() in low for k in keys):
            return next((p for p in ps if p["id"] == pid), None)
    return None


def compact_block(p: dict) -> str:
    """가이드·웹툴·딜 페이지용 압축 블록(같은 CTA · 짧은 문구 · 다국어 슬롯)."""
    url = p["url"]
    slug, store = esc(p["slug"]), esc(p.get("store", ""))
    price = esc(price_txt(p))
    outs = "".join(f"<li>{esc(o)}</li>" for o in p["outcomes"][:2])
    return f"""{MARK_B}
{AD_CSS}
<section class="nhad" id="nhAd" aria-label="바로 구매" data-nhad="{slug}" data-store="{store}" data-price="{price}">
  <div class="nhad-top"><span data-slot="ad-store">{store} 판매 중</span><b data-slot="ad-badge">즉시 다운로드</b></div>
  <div class="nhad-body">
    <h2 class="nhad-h" data-slot="ad-head">{esc(p['pain'].rstrip('.'))} <em>{esc(p['title'])}</em>로 정리하세요.</h2>
    <ul class="nhad-c" data-slot="ad-outs">{outs}</ul>
    <a class="nhad-cta" href="{esc(url)}" target="_blank" rel="noopener sponsored" data-slot="ad-cta">지금 바로 구매하기 · {price} →<small>{store} 결제 · 즉시 다운로드</small></a>
  </div>
</section>
<div class="nhad-sticky" data-nhad="{slug}" data-store="{store}" data-price="{price}"><a href="{esc(url)}" target="_blank" rel="noopener sponsored" data-slot="ad-cta">지금 바로 구매하기 · {price} <small>→</small></a></div>
{MARK_E}"""


def ensure_i18n(rel_path: str, s: str) -> str:
    """페이지에 다국어 스크립트가 없으면 <head> 끝에 넣는다(두 번 넣지 않음)."""
    if "i18n-global.js" in s:
        return s
    prefix = "../" if "/" in rel_path else ""
    m = re.search(r"</head>", s, re.I)
    if not m:
        return s
    return s[:m.start()] + "\n" + i18n_scripts(prefix) + "\n" + s[m.start():]


def inject(rel_path: str, block: str) -> bool:
    """공개 판매·허브 지면에만 커머스 블록을 넣는다.

    2026-12-15 대표 지시: "내부 앱·지휘실·AI 대화 화면에는 지금 바로 구매하기 배너가
    절대 뜨지 않게" — faith.html(믿음 AI 화면)에 $9 고정 바가 떠서 지적을 받았다.
    그래서 이제는 '허용 목록' 방식이다. 목록에 없는 페이지는 블록을 넣지 않고,
    이미 박혀 있던 블록은 걷어낸다(자동 회차가 되돌리지 못하게 여기서 막는다).
    """
    if not wants_ad(rel_path):
        return strip_ad(rel_path)
    path = os.path.join(ROOT, rel_path)
    try:
        s = open(path, encoding="utf-8").read()
    except Exception:
        return False
    if MARK_B in s and MARK_E in s:
        new = re.sub(re.escape(MARK_B) + r".*?" + re.escape(MARK_E), lambda m: block, s, flags=re.S)
    else:
        m = re.search(r"<body[^>]*>", s)
        if not m:
            return False
        new = s[:m.end()] + "\n" + block + s[m.end():]
    new = ensure_i18n(rel_path, new)
    if new == s:
        return False
    open(path, "w", encoding="utf-8").write(new)
    return True


# ── 커머스 블록을 붙일 지면 (허용 목록) ──────────────────────────────────
#   공개 판매·허브: 딜 허브·상품 비교·가이드·무료 웹툴·영문 허브
AD_ALLOW_FILES = {"deals.html", "shop.html"}
AD_ALLOW_PREFIX = ("deals/", "shop/", "guides/", "live-tools/", "en/")
#   앱·지휘실·AI 대화·인쇄물 화면: 절대 붙이지 않는다 (이름을 명시해 두면 나중에 실수로도 안 붙는다)
AD_DENY_FILES = {
    "index.html", "home.html", "faith.html", "home-faith.html", "faith-widget.html",
    "night.html", "pop-catalog.html", "privacy.html", "404.html", "form-demo.html",
    "chat.html", "deals-preview.html",
}
AD_DENY_PREFIX = ("pop-templates/", "ops/", "docs/")


def wants_ad(rel_path: str) -> bool:
    """이 지면에 '지금 바로 구매하기' 바를 붙여도 되는가 — 공개 판매·허브만 True."""
    rel = str(rel_path or "").replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    if rel in AD_DENY_FILES or rel.startswith(AD_DENY_PREFIX):
        return False
    if rel in AD_ALLOW_FILES:
        return True
    return rel.startswith(AD_ALLOW_PREFIX)


def strip_ad(rel_path: str) -> bool:
    """앱 화면에 남아 있던 커머스 블록(상단 카드 + 하단 고정 바)을 걷어낸다."""
    path = os.path.join(ROOT, rel_path)
    try:
        s = open(path, encoding="utf-8").read()
    except Exception:
        return False
    if MARK_B not in s and "nhad-sticky" not in s:
        return False
    new = re.sub(r"\n?" + re.escape(MARK_B) + r".*?" + re.escape(MARK_E) + r"\n?", "\n", s, flags=re.S)
    # 마커 없이 남은 조각(고정 바·스타일)도 함께 제거 — 흔적 0건
    new = re.sub(r"<div class=\"nhad-sticky\".*?</div>\s*", "", new, flags=re.S)
    new = re.sub(r"<style>\s*\.nhad\{.*?</style>\s*", "", new, flags=re.S)
    if new == s:
        return False
    open(path, "w", encoding="utf-8").write(new)
    return True


SCAN_DIRS = ("", "guides", "live-tools", "deals", "pop-templates", "en")
SKIP = {"index.html", "shop.html", "privacy.html", "404.html", "form-demo.html"}


def all_pages() -> list[str]:
    out = []
    for d in SCAN_DIRS:
        base = os.path.join(ROOT, d) if d else ROOT
        if not os.path.isdir(base):
            continue
        for fn in sorted(os.listdir(base)):
            if not fn.endswith(".html"):
                continue
            rel = (d + "/" + fn) if d else fn
            if rel in SKIP or rel.startswith("."):
                continue
            out.append(rel)
    return out


DEALS_META = {
    "title": "오늘 바로 살 수 있는 직구·K-뷰티 최저가 — 가격 비교 후 1클릭 구매 | MoneyArchiveLab",
    "desc": "국내 로켓직구 18종과 해외 아마존·K-뷰티를 한 페이지에. 가격 확인하고 버튼 한 번으로 판매처 결제 화면까지. 대가성 고지 표시.",
}


def apply_deals_meta(rel: str = "deals.html") -> bool:
    """딜 허브는 검색 결과에 뜨는 제목·설명 자체를 구매 전환 카피로 쓴다."""
    path = os.path.join(ROOT, rel)
    if not os.path.isfile(path):
        return False
    s = open(path, encoding="utf-8").read()
    new = re.sub(r"<title>.*?</title>", f'<title>{esc(DEALS_META["title"])}</title>', s, count=1, flags=re.S)
    new = re.sub(r'<meta name="description" content="[^"]*"', f'<meta name="description" content="{esc(DEALS_META["desc"])}"', new, count=1)
    new = re.sub(r'<meta property="og:title" content="[^"]*"', f'<meta property="og:title" content="{esc(DEALS_META["title"])}"', new, count=1)
    new = re.sub(r'<meta property="og:description" content="[^"]*"', f'<meta property="og:description" content="{esc(DEALS_META["desc"])}"', new, count=1)
    new = re.sub(r'<meta name="twitter:title" content="[^"]*"', f'<meta name="twitter:title" content="{esc(DEALS_META["title"])}"', new, count=1)
    new = re.sub(r'<meta name="twitter:description" content="[^"]*"', f'<meta name="twitter:description" content="{esc(DEALS_META["desc"])}"', new, count=1)
    if new != s:
        open(path, "w", encoding="utf-8").write(new)
        return True
    return False


def deals_block(cat: dict) -> str:
    """deals.html·deals/*.html 상단 — 국내 특가 + 해외 디지털 상품을 한 번에(다국어 슬롯)."""
    top = next((p for p in cat["products"] if p["id"] == "gb-budget-tracker"), cat["products"][0])
    return f"""{MARK_B}
{AD_CSS}
<section class="nhad" id="nhAd" aria-label="바로 구매">
  <div class="nhad-top"><span data-i18n="deals_ad_top">오늘 볼 만한 특가 · 즉시 결제</span><b data-i18n="deals_ad_brands">쿠팡 · 아마존 · Gumroad</b></div>
  <div class="nhad-body">
    <h2 class="nhad-h" data-i18n="deals_ad_head" data-i18n-html="1">찾아보는 시간이 아까우면 — <em>오늘 고른 상품</em>에서 바로 결제하세요.</h2>
    <ul class="nhad-c">
      <li data-i18n="deals_ad_b1">국내 직구 18종은 리틀리 한 페이지에서 가격 비교 후 바로 구매</li>
      <li data-i18n="deals_ad_b2">해외는 Amazon·Jolse 제휴 링크, 디지털 자료는 Gumroad에서 즉시 다운로드</li>
    </ul>
    <a class="nhad-cta" href="https://litt.ly/moneyarchivelab" target="_blank" rel="noopener sponsored"><span data-i18n="deals_ad_cta">국내 최저가로 바로 구매하기</span> →<small data-i18n="deals_ad_cta_sub">리틀리에서 18종 가격 비교 · 쿠팡 파트너스</small></a>
    <p class="nhad-alt"><span data-i18n="deals_ad_alt">디지털 자료 즉시 다운로드</span> <span data-nh-product="{esc(top['slug'])}" data-price="{esc(price_txt(top))}" data-store="{esc(top.get('store',''))}"><a href="{esc(top['url'])}" target="_blank" rel="noopener sponsored"><b data-slot="title">{esc(top['title'])}</b> <span data-slot="price">{esc(price_txt(top))}</span></a></span> · <a href="shop.html" data-i18n="nav_shop">전체 구매 목록</a></p>
    <ul class="nhad-trust">
      <li data-i18n="deals_ad_t1">가격은 판매처 화면 기준</li>
      <li data-i18n="deals_ad_t2">대가성 고지 표시</li>
      <li data-i18n="deals_ad_t3">죽은 링크 0건 자동 점검</li>
    </ul>
  </div>
</section>
<div class="nhad-sticky"><a href="https://litt.ly/moneyarchivelab" target="_blank" rel="noopener sponsored"><span data-i18n="deals_ad_cta">국내 최저가로 바로 구매하기</span> <small>→</small></a></div>
{MARK_E}"""


# ── sitemap ─────────────────────────────────────────────────────────────────
def load_sitemap_lastmod() -> dict:
    out = {}
    try:
        s = open(SITEMAP, encoding="utf-8").read()
    except Exception:
        return out
    for loc, lm in re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", s):
        out[loc] = lm[:10]
    return out


def page_hash(path: str) -> str:
    return hashlib.sha1(open(path, "rb").read()).hexdigest()[:16]


def sitemap_entries() -> list[dict]:
    """실제 존재하는 HTML 만. lastmod 는 '내용이 바뀐 날'만 올린다."""
    prev = load_sitemap_lastmod()
    state = _load(STATUS, {})
    hashes = state.get("page_hashes", {})
    today = _now().strftime("%Y-%m-%d")
    rows = []

    def add(rel: str, prio: str, freq: str, alts: dict | None = None, *, localized: bool = False):
        """localized=True 면 7개 언어 ?lang= 주소를 xhtml:link 대체 링크로 함께 넣는다."""
        path = os.path.join(ROOT, rel if rel else "index.html")
        if not os.path.isfile(path):
            return
        url = f"{SITE}/{rel}" if rel else SITE + "/"
        h = page_hash(path)
        changed = hashes.get(url) not in (None, h)
        lm = today if (url not in prev or changed) else prev[url]
        hashes[url] = h
        if localized:
            links = alt_urls(url)
            links["x-default"] = I18N.lang_url(url, I18N.DEFAULT)
            alts = links
        rows.append({"loc": url, "lastmod": lm, "changefreq": freq, "priority": prio, "alts": alts or {}})

    add("", "1.0", "daily", {"ko": SITE + "/", "x-default": SITE + "/"})
    add("shop.html", "1.0", "daily", localized=True)
    add("deals.html", "0.9", "daily", localized=True)
    add("pop-catalog.html", "0.8", "daily")
    add("live-tools/index.html", "0.9", "daily", {"ko": SITE + "/live-tools/index.html", "en": SITE + "/en/index.html", "x-default": SITE + "/en/index.html"})
    add("guides/index.html", "0.8", "daily")
    add("deals/index.html", "0.8", "weekly")
    add("en/index.html", "0.8", "weekly", {"ko": SITE + "/", "en": SITE + "/en/index.html", "x-default": SITE + "/en/index.html"})
    add("privacy.html", "0.3", "yearly")
    for d, prio, freq in (("shop", "0.9", "weekly"), ("live-tools", "0.7", "weekly"),
                          ("guides", "0.7", "weekly"), ("deals", "0.6", "weekly"), ("pop-templates", "0.5", "monthly"),
                          # 2026-12-20: 영문 데일리 가이드(en/guides/*.html)도 사이트맵에 싣는다
                          ("en/guides", "0.7", "weekly")):
        base = os.path.join(ROOT, d)
        if not os.path.isdir(base):
            continue
        for fn in sorted(os.listdir(base)):
            if fn.endswith(".html") and fn != "index.html":
                add(f"{d}/{fn}", prio, freq, localized=(d in ("shop", "deals")))
    _save(STATUS, {**state, "page_hashes": hashes})
    return rows


def write_sitemap(rows: list[dict]) -> int:
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for r in rows:
        links = "".join(f'\n    <xhtml:link rel="alternate" hreflang="{h}" href="{u}"/>'
                        for h, u in (r.get("alts") or {}).items())
        parts.append(f'  <url><loc>{r["loc"]}</loc><lastmod>{r["lastmod"]}</lastmod>'
                     f'<changefreq>{r["changefreq"]}</changefreq><priority>{r["priority"]}</priority>{links}'
                     f'\n  </url>')
    parts.append("</urlset>")
    xml = "\n".join(parts) + "\n"
    # 깨진 사이트맵을 라이브에 내보내지 않는다 — 쓰기 전에 스스로 파싱해 본다.
    import xml.etree.ElementTree as ET
    ET.fromstring(xml)
    open(SITEMAP, "w", encoding="utf-8").write(xml)
    return len(rows)


# ── IndexNow ────────────────────────────────────────────────────────────────
def indexnow_ping(urls: list[str]) -> dict:
    if not urls:
        return {"ok": True, "skipped": "변경된 URL 없음"}
    host = "wewinjps.github.io"
    body = json.dumps({
        "host": host,
        "key": INDEXNOW_KEY,
        "keyLocation": f"{SITE}/{INDEXNOW_KEY}.txt",
        "urlList": urls[:10000],
    }).encode()
    req = urllib.request.Request(INDEXNOW_ENDPOINT, data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8",
                                          "User-Agent": "NighthawkIndexNow/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return {"ok": 200 <= r.status < 300, "status": r.status, "urls": len(urls), "at": _now().isoformat(timespec="seconds")}
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "error": e.read()[:300].decode("utf-8", "ignore"), "urls": len(urls), "at": _now().isoformat(timespec="seconds")}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "status": 0, "error": str(e)[:200], "urls": len(urls), "at": _now().isoformat(timespec="seconds")}


# ── 링크 점검 ───────────────────────────────────────────────────────────────
def check_links(cat: dict) -> list[dict]:
    rows = []
    seen = set()
    for p in cat["products"]:
        for url in [p["url"]] + [a["url"] for a in p.get("alt", [])]:
            if url in seen:
                continue
            seen.add(url)
            row = {"url": url, "product": p["id"], "checked_at": _now().isoformat(timespec="seconds")}
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) NighthawkLinkCheck/1.0"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    body = r.read(60000).decode("utf-8", "ignore")
                    row["status"] = r.status
                    m = re.search(r'og:title"\s+content="([^"]{4,160})', body) or re.search(r"<title>([^<]{4,160})", body)
                    row["title"] = html.unescape(m.group(1)).strip() if m else ""
                    row["ok"] = (r.status == 200) and not re.search(r"Page not found|404|존재하지 않는", row["title"], re.I)
            except Exception as e:  # noqa: BLE001
                row["status"] = 0
                row["ok"] = False
                row["error"] = str(e)[:160]
            rows.append(row)
            time.sleep(0.7)
    return rows


# ── 실행 ────────────────────────────────────────────────────────────────────
def run_build() -> dict:
    cat = _load(CATALOG, None)
    if not cat:
        raise SystemExit("data/purchase-catalog.json 을 읽지 못했습니다")
    pres = load_presentation()
    cat = apply_presentation(cat, pres)
    cat["_presentation"] = pres
    os.makedirs(os.path.join(ROOT, "shop"), exist_ok=True)
    written = []
    for p in cat["products"]:
        path = os.path.join(ROOT, "shop", p["slug"] + ".html")
        html_txt = build_product_page(p)
        old = open(path, encoding="utf-8").read() if os.path.isfile(path) else None
        if old != html_txt:
            open(path, "w", encoding="utf-8").write(html_txt)
            written.append(f"shop/{p['slug']}.html")
    shop = build_shop(cat)
    if not os.path.isfile(os.path.join(ROOT, "shop.html")) or open(os.path.join(ROOT, "shop.html"), encoding="utf-8").read() != shop:
        open(os.path.join(ROOT, "shop.html"), "w", encoding="utf-8").write(shop)
        written.append("shop.html")

    touched = []
    for rel in all_pages():
        if rel.startswith("guides/"):
            continue                      # 가이드는 guide_build.py 가 완성형으로 만든다(중복 CTA 금지)
        if rel in ("deals.html",) or rel.startswith("deals/"):
            block = deals_block(cat)
        else:
            p = pick_product(cat, rel) or next((x for x in cat["products"] if x["id"] == "gb-budget-tracker"), cat["products"][0])
            block = compact_block(p)
        if inject(rel, block):
            touched.append(rel)
    if apply_deals_meta():
        touched.append("deals.html:meta")

    # 다국어 자산(data/i18n-strings.js · data/i18n-catalog.js)을 먼저 새로 만든다.
    i18n_assets = I18N.write_assets(ROOT)
    cov = I18NP.coverage([p["slug"] for p in cat["products"]])

    rows = sitemap_entries()
    n = write_sitemap(rows)
    state = _load(STATUS, {})
    today = _now().strftime("%Y-%m-%d")
    changed = [r["loc"] for r in rows if r["lastmod"] == today]

    # 다국어 주소까지 색인 요청 — 상품·허브 페이지의 ?lang= 변형(언어판이 실제로 그려지는 주소만)
    lang_urls = []
    for r in rows:
        if r.get("alts"):
            for code in I18N.CODES:
                u = I18N.lang_url(r["loc"], code)
                if u != r["loc"]:
                    lang_urls.append(u)

    a11y = {}
    for rel in ("shop.html", "deals.html"):
        try:
            a11y[rel] = I18N.audit(open(os.path.join(ROOT, rel), encoding="utf-8").read())
        except Exception:
            a11y[rel] = {"ok": False, "missing": ["읽기 실패"]}
    for p in cat["products"][:3]:
        rel = f"shop/{p['slug']}.html"
        try:
            a11y[rel] = I18N.audit(open(os.path.join(ROOT, rel), encoding="utf-8").read())
        except Exception:
            a11y[rel] = {"ok": False, "missing": ["읽기 실패"]}

    state["engines"] = _load(ENGINES, state.get("engines", {}))
    state.update({
        "updated_at": _now().isoformat(timespec="seconds"),
        "pages_scanned": len(all_pages()),
        "pages_with_cta": sum(1 for r in all_pages() if MARK_B in open(os.path.join(ROOT, r), encoding="utf-8").read()),
        "pages_injected": len(touched),
        "product_pages": len(cat["products"]),
        "offers_total": len(cat["products"]) + sum(len(p.get("alt", [])) for p in cat["products"]),
        "sitemap_urls": n,
        "changed_urls": changed[:200],
        "changed_lang_urls": lang_urls[:400],
        "written": written[:80],
        "i18n": {
            "langs": I18N.CODES,
            "lang_count": len(I18N.CODES),
            "assets": i18n_assets,
            "coverage": cov,
            "audit": a11y,
            "hreflang_pages": sum(1 for r in rows if r.get("alts")),
            "urls_total": sum(len(r.get("alts") or {}) for r in rows),
        },
    })
    _save(STATUS, state)
    return {"written": len(written), "injected": len(touched), "sitemap": n, "changed": len(changed),
            "i18n_langs": len(I18N.CODES), "i18n_missing": len(cov["missing"]),
            "lang_urls": len(lang_urls)}


def run_ping() -> dict:
    state = _load(STATUS, {})
    urls = state.get("changed_urls") or []
    if not urls:
        urls = [SITE + "/shop.html", SITE + "/deals.html"]
    # 언어판 주소도 함께 알린다(구글·빙·얀덱스가 언어별 색인을 잡게)
    urls = list(dict.fromkeys(urls + (state.get("changed_lang_urls") or [])))
    res = indexnow_ping(urls)
    state["indexnow"] = res
    engines = _load(ENGINES, {})
    state["engines"] = engines
    _save(STATUS, state)
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--ping", action="store_true")
    ap.add_argument("--check-links", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--summary", default="")
    a = ap.parse_args()
    cat = _load(CATALOG, {})

    if a.status:
        print(json.dumps(_load(STATUS, {}), ensure_ascii=False, indent=1))
        return 0
    if a.check_links:
        rows = check_links(cat)
        state = _load(STATUS, {})
        dead = [r for r in rows if not r.get("ok")]
        state["links"] = {"checked_at": _now().isoformat(timespec="seconds"), "total": len(rows), "dead": len(dead), "rows": rows}
        _save(STATUS, state)
        for r in rows:
            print(("OK  " if r.get("ok") else "DEAD") + f" {r['status']} {r['url']} | {r.get('title','')[:70]}")
        return 0 if not dead else 1
    if a.all or a.build:
        res = run_build()
        print(json.dumps(res, ensure_ascii=False))
        if a.summary:
            try:
                with open(a.summary, "a", encoding="utf-8") as f:
                    f.write(f"\n### 🌐 색인·구매 전환 엔진\n- 구매 페이지 생성/갱신: **{res['written']}**\n- 광고·CTA 적용 페이지: **{res['injected']}**\n- sitemap URL: **{res['sitemap']}**\n- 오늘 바뀐 URL: **{res['changed']}**\n")
            except Exception:
                pass
    if a.all or a.ping:
        pr = run_ping()
        print(json.dumps(pr, ensure_ascii=False))
        if a.summary:
            try:
                with open(a.summary, "a", encoding="utf-8") as f:
                    f.write(f"- IndexNow: **{'OK' if pr.get('ok') else '실패'}** {pr.get('status','')} · {pr.get('urls','')}개\n")
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
