#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""글로벌 검색·발견(AEO/SEO) 자체 설계 — 모든 자동 발행 HTML 에 같은 머리말을 박는다.

왜 만들었나 (2026-12-13 대표 지시)
  "유튜브, 그외 전부 전세계인이 내꺼 잘 볼수있는 자체설계를 해줘"
  "웹페이지도 hreflang 및 방문자 언어 맞춤 안내가 동작하도록"

무엇을 하나
  ① `head_block()` — 생성되는 모든 페이지(guides · live-tools · deals · pop · en 허브)에
     OpenGraph(전체) · Twitter Card · schema.org JSON-LD(@graph) · 다국어 description/keywords ·
     hreflang(ko/en/x-default) · canonical 을 한 번에 만든다.
  ② `lang_notice_html()` — 방문자 브라우저 언어가 한국어가 아니면, 페이지 위에
     "이 페이지는 한국어입니다 · English hub" 한 줄 안내를 띄운다(쿠키·추적 0건, 1KB 미만).
  ③ `en_hub_html()` — 전세계 방문자를 받는 영문 진입 페이지(/en/index.html).
     무료 계산기 목록 + 해외 결제/제휴 허브(Gumroad · litt.ly) CTA.
  ④ `sitemap_urls()` — sitemap 에 hreflang 대체 링크까지 넣는 데 쓰는 목록.
  ⑤ `audit(html)` — 한 페이지가 위 항목을 실제로 갖췄는지 검사(회차 자체 점검용).

원칙
  · 0원 — 외부 서비스·키 없음. 순수 HTML 메타데이터.
  · 없는 것을 있는 척하지 않는다 — 영어판이 없는 페이지에는 영어판 hreflang 을 걸지 않는다.
    (ko=자기 자신, x-default=자기 자신. 영어 진입 페이지에서만 ko↔en 짝을 건다.)
  · 개인정보·실명 0건. 수치·문구는 페이지 본문에 있는 것만 쓴다.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

SITE = "https://wewinjps.github.io/nighthawk-command"
BRAND = "MoneyArchiveLab"
BRAND_FULL = "Nighthawk MoneyArchiveLab"
SITE_NAME = "MoneyArchiveLab (Nighthawk)"
DEFAULT_IMAGE = SITE + "/icons/icon-512.png"
LOGO = SITE + "/icons/icon-512.png"

# 해외 결제·제휴 허브 — 유튜브 설명란·영문 페이지·SNS 캡션에 항상 같은 주소를 쓴다.
HUB_LINKTREE = "https://litt.ly/moneyarchivelab"
HUB_GUMROAD = "https://moneyarchivelab.gumroad.com"
HUB_BLOG_EN = "https://moneyarchivelab.blogspot.com"
DEALS = SITE + "/deals.html"
EN_HUB = SITE + "/en/index.html"

EN_CTA = ("Worldwide buyers: instant digital downloads on Gumroad → " + HUB_GUMROAD +
          "\nAll links in one place → " + HUB_LINKTREE)
KO_CTA = ("해외 결제·제휴 허브 — Gumroad(즉시 다운로드) " + HUB_GUMROAD +
          " · 링크 모음 " + HUB_LINKTREE)

LOCALES = ("ko", "en", "ja", "es")
LOCALE_TAG = {"ko": "ko_KR", "en": "en_US", "ja": "ja_JP", "es": "es_ES"}

# 한국어 태그 → 영어 검색어(다국어 keywords 용). 새 태그가 나와도 원문을 그대로 남긴다.
TAG_EN = {
    "가격 비교": "price comparison", "마진": "profit margin", "부가세": "VAT 10%", "손익분기": "break-even point",
    "할인": "discount rate", "행사": "promotion deal", "배송": "shipping cost", "발주": "reorder quantity",
    "재고": "inventory", "유통기한": "expiry date", "인건비": "labor cost", "정산": "payout fees",
    "원가": "recipe cost", "광고": "advertising ROAS", "POP": "store signage", "공모전": "contest deadline",
    "구독": "subscription cost", "웹툴": "free online calculator", "실전 가이드": "practical guide",
    "POP 틀": "printable sign template", "POP 카탈로그": "sign templates", "무료 웹툴": "free tools",
}

# 무료 계산기 18종의 영문 표기(전세계 검색 유입용). slug 가 없으면 한국어 제목을 그대로 쓴다.
EN_TOOLS = {
    "unit-price": ("Unit Price Calculator", "Compare price per 100 g / 100 ml across different pack sizes in one step."),
    "margin-calc": ("Margin & Markup Calculator", "See the real margin after VAT and the lowest price you can charge."),
    "vat-calc": ("VAT Calculator (10%)", "Split any amount into net, VAT and gross for invoices."),
    "break-even": ("Break-even Sales Calculator", "How many units a day you must sell to cover fixed costs."),
    "discount-calc": ("Discount Calculator", "The deepest discount you can give and still keep your margin."),
    "bundle-deal": ("1+1 / 2+1 Deal Calculator", "What a 'free' item is really worth per unit."),
    "shipping-unit": ("Unit Cost with Shipping", "Real cost per item for online sellers, including delivery fees."),
    "loss-order": ("Order Quantity with Shrinkage", "Order more than you expect to sell to cover spoilage and loss."),
    "stock-days": ("Days of Stock & Reorder Point", "When to reorder based on current stock and daily sales."),
    "dday-shelf": ("Shelf-life D-day Calculator", "Remaining days, markdown start date and disposal date."),
    "labor-cost": ("Part-time Labor Cost", "Weekly holiday pay and employer insurance included in the hourly cost."),
    "card-fee": ("Card & Platform Fee Payout", "What actually lands in your account after card and platform fees."),
    "recipe-cost": ("Recipe Cost per Serving", "Ingredient cost per unit from one batch, with margin."),
    "roas-calc": ("ROAS & Break-even ROAS", "Ad spend, revenue and cost ratio in one view."),
    "pop-letter-size": ("Sign Letter Size by Distance", "Minimum, recommended and price-number sizes in millimetres."),
    "inventory-turnover": ("Inventory Turnover", "Turnover rate and days of inventory from COGS and average stock."),
    "contest-dday": ("Contest Deadline Planner", "Days left and how many hours a day the remaining work needs."),
    "subs-annual": ("Subscription Annual Cost", "Monthly subscriptions as a yearly total, and what cancelling saves."),
}

# 글로벌 검색에서 실제로 쓰이는 영어 키워드(테마별) — keywords 메타에 함께 넣는다.
THEME_EN = {
    "price": "price comparison calculator, unit price, cost per 100g",
    "money": "money saving calculator, budget, cash flow, subscription cost",
    "business": "small business calculator, retail margin, store operations",
    "productivity": "time management, focus, planning tool",
    "ai": "ai tools, prompt, workflow",
    "health": "sleep, calm, breathing, wellness",
}


def now() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def esc(s) -> str:
    t = str(s if s is not None else "")
    return (t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


def _js(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def clean(text: str, limit: int = 300) -> str:
    t = re.sub(r"\s+", " ", re.sub(r"[*#|▸\-]{2,}", " ", str(text or ""))).strip()
    return t[:limit].strip()


# ── 키워드 ───────────────────────────────────────────────────────────────────
# 페이지 종류별 영어 검색어(짧은 구) — keywords 메타에 함께 넣는다.
EN_KW = {
    "tool": "free calculator, online calculator, small business tool",
    "guide": "practical guide, store operations, online selling",
    "deals": "deals, affiliate, worldwide shipping, k-beauty",
    "pop": "printable sign, store signage template, price tag design",
    "catalog": "sign templates, store signage, printable",
    "hub": "free tools, calculators, small business guides",
}


def keywords(*, title: str = "", kw: str = "", tags=None, extra: str = "") -> str:
    """한국어 키워드 + 영어 검색어를 한 줄로. 중복은 버린다(15개 이내)."""
    words: list[str] = []
    for chunk in (kw, title, extra):
        for w in re.split(r"[,·|/]", str(chunk or "")):
            w = w.strip()
            if 1 < len(w) <= 40:
                words.append(w)
    for t in (tags or []):
        t = str(t).strip()
        if t and t not in words:
            words.append(t)
        en = TAG_EN.get(t)
        if en:
            words.append(en)
    en_title = ""
    seen, out = set(), []
    for w in words:
        k = w.lower()
        if k in seen:
            continue
        seen.add(k)
        out.append(w)
    return ", ".join(out[:15])


def en_summary(*, kind: str = "web", title: str = "", desc: str = "", slug: str = "") -> str:
    """영문 요약 한 줄 — 영어판이 없는 페이지에도 검색엔진이 영어로 읽을 문장을 남긴다."""
    if slug and slug in EN_TOOLS:
        name, line = EN_TOOLS[slug]
        return f"{name} — {line} Free, no sign-up, runs in the browser."
    base = {"tool": "Free online calculator, no sign-up, runs in your browser.",
            "guide": "Practical guide for small-store and online sellers.",
            "deals": "Hand-picked global deals and affiliate links, with disclosure.",
            "pop": "Printable store sign template with size, colours and copy slots.",
            "catalog": "Printable store sign templates by industry, updated every run.",
            "hub": "Free calculators and practical guides for store and online sellers."}.get(kind, "Free tools and guides.")
    return base


# ── JSON-LD ──────────────────────────────────────────────────────────────────
def org_ld() -> dict:
    return {"@type": "Organization", "@id": SITE + "/#org", "name": BRAND_FULL,
            "url": SITE + "/", "logo": {"@type": "ImageObject", "url": LOGO, "width": 512, "height": 512},
            "sameAs": [HUB_GUMROAD, HUB_LINKTREE, HUB_BLOG_EN]}


def website_ld() -> dict:
    return {"@type": "WebSite", "@id": SITE + "/#website", "url": SITE + "/", "name": SITE_NAME,
            "publisher": {"@id": SITE + "/#org"},
            "inLanguage": ["ko", "en"], "potentialAction": {
                "@type": "SearchAction", "target": {"@type": "EntryPoint",
                                                    "urlTemplate": SITE + "/en/index.html?q={search_term_string}"},
                "query-input": "required name=search_term_string"}}


def breadcrumb_ld(items: list[tuple[str, str]]) -> dict:
    return {"@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": name, "item": url}
                                for i, (name, url) in enumerate(items or [])]}


def faq_ld(faq: list[tuple[str, str]]) -> dict:
    return {"@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q,
                            "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in (faq or [])]}


def jsonld(*nodes) -> str:
    graph = [n for n in nodes if n]
    obj = {"@context": "https://schema.org", "@graph": graph}
    return ('<script type="application/ld+json">' + _js(obj) + "</script>")


# ── 머리말 ───────────────────────────────────────────────────────────────────
def hreflang_block(canonical: str, *, en_url: str = "") -> str:
    """ko=자기 자신 · x-default=자기 자신 · (영어판이 실제로 있을 때만) en=그 주소."""
    rows = [f'<link rel="alternate" hreflang="ko" href="{esc(canonical)}">',
            f'<link rel="alternate" hreflang="x-default" href="{esc(canonical)}">']
    if en_url:
        rows.insert(0, f'<link rel="alternate" hreflang="en" href="{esc(en_url)}">')
        rows.append(f'<link rel="alternate" hreflang="ko-KR" href="{esc(canonical)}">')
        rows.append(f'<link rel="alternate" hreflang="en-US" href="{esc(en_url)}">')
    return "\n".join(rows)


def head_block(*, title: str, desc: str, canonical: str, kind: str = "web", lang: str = "ko",
               kw: str = "", tags=None, slug: str = "", image: str = "", faq=None,
               breadcrumbs=None, published: str = "", en_url: str = "", extra_ld=None,
               og_type: str = "") -> str:
    """페이지 하나의 글로벌 머리말(메타 + 구조화 데이터). `_shell` 이 이 결과를 <head> 에 넣는다."""
    en = en_summary(kind=kind, title=title, desc=desc, slug=slug)
    kwline = keywords(title=title, kw=kw, tags=tags, extra=EN_KW.get(kind, ""))
    img = image or DEFAULT_IMAGE
    typ = og_type or {"guide": "article", "tool": "website", "deals": "website"}.get(kind, "website")
    rows = [
        f'<meta name="keywords" content="{esc(kwline)}">',
        f'<meta name="author" content="{esc(BRAND_FULL)}">',
        f'<meta name="rating" content="general">',
        f'<meta property="og:site_name" content="{esc(SITE_NAME)}">',
        f'<meta property="og:locale" content="{LOCALE_TAG.get(lang, "ko_KR")}">',
        f'<meta property="og:locale:alternate" content="en_US">',
        f'<meta property="og:type" content="{esc(typ)}">',
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(desc)}">',
        f'<meta property="og:url" content="{esc(canonical)}">',
        f'<meta property="og:image" content="{esc(img)}">',
        f'<meta property="og:image:width" content="512"><meta property="og:image:height" content="512">',
        f'<meta property="og:image:alt" content="{esc(BRAND)} — free tools and deals">',
        f'<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{esc(title)}">',
        f'<meta name="twitter:description" content="{esc(desc)}">',
        f'<meta name="twitter:image" content="{esc(img)}">',
        f'<meta name="twitter:image:alt" content="{esc(BRAND)}">',
    ]
    if typ == "article":
        rows += [f'<meta property="article:published_time" content="{esc(published)}">',
                 f'<meta property="article:section" content="money">']
    rows.append(hreflang_block(canonical, en_url=en_url))

    page = {"@type": "WebPage", "@id": canonical + "#page", "url": canonical, "name": title,
            "description": desc, "inLanguage": lang if lang != "ko" else "ko-KR",
            "isPartOf": {"@id": SITE + "/#website"}, "publisher": {"@id": SITE + "/#org"},
            "primaryImageOfPage": {"@type": "ImageObject", "url": img},
            "alternateName": en[:120]}
    if published:                      # 날짜는 넘겨받았을 때만 쓴다(같은 페이지가 회차마다 바뀌지 않게)
        page["datePublished"] = published
        page["dateModified"] = published
    nodes = [org_ld(), website_ld(), page]
    if breadcrumbs:
        nodes.append(breadcrumb_ld(breadcrumbs))
    if faq:
        nodes.append(faq_ld(faq))
    for n in (extra_ld or []):
        if n:
            nodes.append(n)
    rows.append(jsonld(*nodes))
    return "\n".join(rows)


# ── 방문자 언어 안내(쿠키·추적 0건) ────────────────────────────────────────────
LANG_NOTICE_JS = """
<div id="langNotice" class="langNotice" hidden>
  <span class="ln-t">This page is in Korean.</span>
  <a class="ln-a" href="EN_HUB">English hub →</a>
  <a class="ln-a ln-2" href="HUB_GUMROAD">Gumroad</a>
  <button class="ln-x" type="button" onclick="var n=document.getElementById('langNotice');n.hidden=true;try{sessionStorage.setItem('ln','1')}catch(e){}">×</button>
</div>
<style>
.langNotice{display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:14px;background:#0f6b4f;color:#fff;padding:9px 14px}
.langNotice[hidden]{display:none}
.langNotice .ln-t{font-weight:700}
.langNotice .ln-a{color:#fff;text-decoration:underline}
.langNotice .ln-x{margin-left:auto;background:transparent;border:1px solid rgba(255,255,255,.6);color:#fff;border-radius:999px;width:26px;height:26px;line-height:1;cursor:pointer}
</style>
<script>
(function(){
  try{ if(sessionStorage.getItem('ln')==='1'){return;} }catch(e){}
  var l=(navigator.language||navigator.userLanguage||'ko').toLowerCase();
  if(l.indexOf('ko')===0){return;}
  var n=document.getElementById('langNotice'); if(n){n.hidden=false;}
})();
</script>
"""


def lang_notice_html(*, en_url: str = EN_HUB) -> str:
    tpl = LANG_NOTICE_JS.replace("EN_HUB", esc(en_url)).replace("HUB_GUMROAD", esc(HUB_GUMROAD))
    return tpl


# ── sitemap ──────────────────────────────────────────────────────────────────
def sitemap_row(url: str, lastmod: str, changefreq: str, priority: str,
                *, alternates: list[tuple[str, str]] | None = None) -> str:
    """sitemap 한 줄. alternates=[(hreflang, url), …] 는 실제로 존재하는 대체 페이지만 넣는다."""
    links = "".join(f'\n    <xhtml:link rel="alternate" hreflang="{esc(h)}" href="{esc(u)}"/>'
                    for h, u in (alternates or [("ko", url), ("x-default", url)]))
    return (f'  <url><loc>{esc(url)}</loc><lastmod>{lastmod}</lastmod>'
            f'<changefreq>{changefreq}</changefreq><priority>{priority}</priority>'
            f'{links}\n  </url>')


# ── 영문 진입 페이지 ──────────────────────────────────────────────────────────
EN_HUB_CSS = """
:root{--ink:#101418;--sub:#4a5560;--line:#e2e7ec;--bg:#fff;--soft:#f5f8fa;--accent:#0f6b4f;--accent2:#eaf6f1}
*{box-sizing:border-box}
body{margin:0;font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg)}
a{color:#0b5cad;text-decoration:none}a:hover{text-decoration:underline}
.wrap{max-width:900px;margin:0 auto;padding:0 18px}
header.top{border-bottom:1px solid var(--line)}
header.top .wrap{display:flex;gap:12px;flex-wrap:wrap;align-items:center;justify-content:space-between;padding:14px 18px}
.brand{font-weight:800}
.brand span{color:var(--accent)}
h1{font-size:28px;line-height:1.3;margin:26px 0 8px}
h2{font-size:20px;margin:32px 0 10px}
p{margin:10px 0}
.lead{color:var(--sub);font-size:17px}
.card{border:1px solid var(--line);border-radius:14px;padding:18px;margin:16px 0;background:#fff}
.cta{display:block;border:1px solid #cfe8de;background:var(--accent2);border-radius:12px;padding:14px 16px;margin:14px 0}
.cta b{display:block;color:var(--accent);font-size:17px}
.cta small{color:var(--sub)}
.list{display:grid;gap:10px;margin:12px 0}
.item{border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.item b{display:block}
.item small{color:var(--sub)}
.pill{display:inline-block;font-size:12px;border:1px solid var(--line);border-radius:999px;padding:2px 9px;margin:0 6px 6px 0;color:var(--sub)}
footer{margin-top:40px;border-top:1px solid var(--line);background:var(--soft);color:var(--sub);font-size:13px}
footer .wrap{padding:20px 18px 32px}
"""


def en_hub_html(tools: list[dict], *, guides_count: int = 0, pops_count: int = 0,
                updated: str = "") -> str:
    """영문 진입 페이지. 계산기 이름·설명은 EN_TOOLS(검수한 영문 표기)만 쓴다."""
    items = []
    for t in tools:
        slug = t.get("slug") or ""
        name, line = EN_TOOLS.get(slug, (t.get("title") or slug, t.get("lead") or ""))
        items.append(f'<div class="item"><a href="../live-tools/{esc(slug)}.html"><b>{esc(name)}</b></a>'
                     f'<small>{esc(line)}</small><br><span class="pill">no sign-up</span>'
                     f'<span class="pill">free</span><span class="pill">runs in your browser</span></div>')
    tools_html = "\n".join(items)
    n = len(tools)
    title = f"Free store & money calculators ({n}) — MoneyArchiveLab"
    desc = ("Free browser calculators for price per unit, margin, VAT, break-even, inventory, labor cost and "
            "subscriptions. No sign-up. Digital downloads and deals on Gumroad.")
    body = f"""
<p class="pill">English hub</p>
<h1>Free calculators &amp; deals for small shops and online sellers</h1>
<p class="lead">{n} free calculators that run in your browser — no account, nothing sent to a server.
The calculator screens are in Korean, but every input is a number and every result is a number, so they work
the same in any language. Product guides below are in Korean.</p>

<div class="card">
  <b>Free tools</b>
  <p><a href="../live-tools/index.html">All free calculators (Korean UI)</a> ·
     <a href="../deals.html">Global deals hub</a> ·
     <a href="../pop-catalog.html">Printable store sign templates ({pops_count})</a></p>
  <p class="lead" style="font-size:14px">Last updated {esc(updated or _iso()[:10])} · guides in Korean: {guides_count}</p>
</div>

<a class="cta" href="{esc(HUB_GUMROAD)}"><b>Digital downloads on Gumroad →</b>
  <small>Instant delivery, worldwide. Templates and workbooks made for small-shop owners.</small></a>
<a class="cta" href="{esc(HUB_LINKTREE)}"><b>All links in one place →</b>
  <small>litt.ly — shop, downloads, guides and social accounts.</small></a>

<h2>Calculators</h2>
<div class="list">{tools_html}</div>

<h2>How to use a Korean calculator screen</h2>
<div class="card">
  <p>The fields are numbers only; the red (highlighted) row at the top of the result table is the main answer.
  Currency is Korean won (₩); divide by the current rate for your own currency.
  Nothing is stored — reload the page and your numbers are gone.</p>
</div>

<a class="cta" href="../deals.html"><b>See current deals →</b>
  <small>Affiliate links are disclosed on the page. Prices change; the shop screen is always final.</small></a>
"""
    head = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="free calculator, unit price, margin calculator, VAT calculator, break-even, inventory, subscription cost, small business tools">
<link rel="canonical" href="{esc(EN_HUB)}">
<link rel="alternate" hreflang="en" href="{esc(EN_HUB)}">
<link rel="alternate" hreflang="ko" href="{esc(SITE + '/live-tools/index.html')}">
<link rel="alternate" hreflang="x-default" href="{esc(EN_HUB)}">
<meta property="og:site_name" content="{esc(SITE_NAME)}">
<meta property="og:locale" content="en_US">
<meta property="og:locale:alternate" content="ko_KR">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(EN_HUB)}">
<meta property="og:image" content="{esc(DEFAULT_IMAGE)}">
<meta property="og:image:alt" content="{esc(BRAND)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(DEFAULT_IMAGE)}">
{jsonld(org_ld(), website_ld(), {
    "@type": "CollectionPage", "@id": EN_HUB + "#page", "url": EN_HUB, "name": title,
    "description": desc, "inLanguage": "en", "isPartOf": {"@id": SITE + "/#website"},
    "mainEntity": {"@type": "ItemList", "numberOfItems": len(tools),
                   "itemListElement": [{"@type": "ListItem", "position": i + 1,
                                        "name": EN_TOOLS.get(t.get("slug"), (t.get("title"), ""))[0],
                                        "url": f"{SITE}/live-tools/{t.get('slug')}.html"}
                                       for i, t in enumerate(tools)]}})}
<style>{EN_HUB_CSS}</style>
</head>
<body>
<header class="top"><div class="wrap">
  <a class="brand" href="index.html">Money <span>Archive Lab</span></a>
  <nav><a href="../live-tools/index.html">Calculators</a> · <a href="../deals.html">Deals</a> ·
       <a href="{esc(HUB_GUMROAD)}">Gumroad</a> · <a href="{esc(HUB_LINKTREE)}">litt.ly</a></nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer><div class="wrap">
  <p><b>Affiliate disclosure</b> — Some links are affiliate links. If you buy through them we may earn a commission at no extra cost to you.</p>
  <p>Automatically generated and verified. No personal data is collected. Numbers are reference values; the shop's screen is final.</p>
  <p>© 2026 {esc(BRAND_FULL)} · English hub · {esc(updated or _iso()[:10])}</p>
</div></footer>
</body>
</html>
"""
    return head


# ── 자체 점검 ────────────────────────────────────────────────────────────────
REQUIRED = ("og:title", "og:description", "og:image", "og:url", "og:site_name", "twitter:card",
            'name="keywords"', "application/ld+json", "hreflang")


def audit(html: str) -> dict:
    """한 페이지가 글로벌 머리말을 실제로 갖췄는지. (ok, 빠진 항목)"""
    missing = [k for k in REQUIRED if k not in (html or "")]
    has_ld = "schema.org" in (html or "")
    return {"ok": not missing and has_ld, "missing": missing + ([] if has_ld else ["schema.org"]),
            "lang": (re.search(r'<html lang="([a-z\-]+)"', html or "") or [None, ""])[1] if html else ""}


if __name__ == "__main__":
    import sys
    print(json.dumps({"site": SITE, "en_hub": EN_HUB, "tools_en": len(EN_TOOLS),
                      "keywords_sample": keywords(title="단위가격 비교 계산기", kw="단위가격, 100g당 가격",
                                                  tags=["가격 비교"], extra=en_summary(kind="tool", slug="unit-price"))},
                     ensure_ascii=False, indent=1))
    sys.exit(0)
