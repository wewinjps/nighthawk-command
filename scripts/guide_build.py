#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""소비자 가이드 빌더 — guides/*.html 과 guides/index.html 을 새로 만든다.

무엇이 바뀌었나 (2026-12-14 대표 지시)
  이전 guides/*.html 은 '작업 카드'를 그대로 페이지로 옮긴 것이었다.
  제목안 ①②③ · 본문 뼈대 · 발행 순서 · 채널별 문안 · 빈칸 기록표 …
  소비자에게는 작업 지시서일 뿐이고, 상품으로 팔 수 없는 페이지였다.
  이제 guides/ 는 **완성된 글**만 담는다(scripts/consumer_content.py 의 GUIDE_BANK).

원칙
  · 글 하나에 상품 카드 하나 — 화면을 덮지 않는 조용한 CTA 한 개.
  · 표지·배지 남발 금지: 카테고리 표시 1개 + 제목 + 한 줄 부제 + 기준일·읽는 시간.
  · 내부 문구 0건: consumer_policy.verdict() 를 통과한 페이지만 쓴다.
  · 은행에 없는 옛 가이드 파일은 지운다(--keep-orphans 로 보존).

사용
    python3 scripts/guide_build.py --all        # 전체 생성 + 옛 파일 정리 + 대장 기록
    python3 scripts/guide_build.py --check      # 생성 없이 게이트만 검사
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import consumer_content as CC
import consumer_policy as CP

SITE = CC.SITE
GUIDES_DIR = os.path.join(ROOT, "guides")
MANIFEST = os.path.join(ROOT, "data", "guides.json")
UPDATED = CC.UPDATED

CSS = """
:root{--ink:#101418;--sub:#5b6470;--line:#e6e9ee;--bg:#fff;--soft:#f7f8fa;--acc:#0f6b4f;--acc2:#c2410c;--gold:#8a6a1f}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.75 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif}
a{color:var(--acc);text-decoration:none}
a:hover{text-decoration:underline}
.wrap{max-width:760px;margin:0 auto;padding:0 20px}
header.top{position:sticky;top:0;z-index:10;background:rgba(255,255,255,.94);border-bottom:1px solid var(--line);backdrop-filter:blur(8px)}
header.top .wrap{display:flex;align-items:center;justify-content:space-between;gap:12px;height:56px}
.brand{font-weight:800;font-size:15px;letter-spacing:-.02em;color:var(--ink)}
.brand i{font-style:normal;color:var(--acc)}
nav.top{display:flex;gap:16px;font-size:13.5px}
nav.top a{color:var(--sub)}
nav.top a:hover{color:var(--ink)}
main{padding:28px 0 8px}
.crumb{font-size:12.5px;color:var(--sub);letter-spacing:.01em}
.crumb a{color:var(--sub)}
.kicker{display:inline-block;font-size:12px;font-weight:700;color:var(--acc);letter-spacing:.08em;margin:18px 0 10px;text-transform:uppercase}
h1{font-size:clamp(26px,4.4vw,34px);line-height:1.32;letter-spacing:-.035em;margin:0 0 12px;font-weight:800}
.sub{font-size:17.5px;color:var(--sub);line-height:1.6;margin:0 0 18px}
.meta{font-size:12.5px;color:#8a929c;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:9px 0;margin:0 0 26px;display:flex;gap:14px;flex-wrap:wrap}
article h2{font-size:21px;line-height:1.4;letter-spacing:-.02em;margin:38px 0 10px;font-weight:800}
article h3{font-size:17px;margin:24px 0 6px;font-weight:700}
article p{margin:12px 0}
article ul,article ol{padding-left:20px;margin:12px 0}
article li{margin:7px 0}
article strong{font-weight:700}
article code{background:var(--soft);padding:1px 5px;border-radius:5px;font-size:.92em}
article table{width:100%;border-collapse:collapse;margin:16px 0;font-size:14.5px}
article th,article td{border-bottom:1px solid var(--line);padding:9px 8px;text-align:left;vertical-align:top}
article th{background:var(--soft);font-weight:700;color:#39424d;white-space:nowrap}
article tr:first-child td{font-weight:600}
article blockquote{margin:18px 0;padding:12px 16px;background:#fbfaf6;border-left:3px solid var(--gold);color:#5b5238;font-size:14.5px;line-height:1.7}
article blockquote p{margin:0}
.buy{margin:40px 0 8px;border:1px solid #dfe6e2;border-radius:16px;padding:20px;background:linear-gradient(180deg,#fbfdfc,#fff)}
.buy .tag{font-size:11.5px;font-weight:800;letter-spacing:.08em;color:var(--acc)}
.buy h3{margin:6px 0 8px;font-size:19px;letter-spacing:-.02em}
.buy ul{margin:8px 0 14px;padding-left:18px;font-size:14.5px;color:#3a444e}
.buy .row{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.buy .price{font-size:20px;font-weight:800;color:var(--acc2)}
.buy .price small{font-size:12px;font-weight:600;color:#8a929c;margin-left:5px}
.buy a.cta{display:inline-block;background:var(--acc);color:#fff;font-weight:800;font-size:15px;padding:11px 20px;border-radius:10px}
.buy a.cta:hover{text-decoration:none;filter:brightness(1.06)}
.buy .note{font-size:12px;color:#8a929c;margin:10px 0 0}
.also{margin:34px 0 10px}
.also h2{font-size:15px;letter-spacing:.02em;color:var(--sub);font-weight:700;margin:0 0 8px}
.also ul{list-style:none;padding:0;margin:0}
.also li{border-top:1px solid var(--line);padding:11px 0;font-size:15px}
.also li span{display:block;font-size:12.5px;color:#8a929c;margin-top:2px}
footer{margin-top:44px;padding:22px 0 40px;border-top:1px solid var(--line);font-size:12px;color:#8a929c;line-height:1.7}
footer a{color:#6b7280}
/* 허브 */
.hub-hero{padding:34px 0 6px}
.hub-hero h1{font-size:clamp(28px,5vw,40px)}
.hub-hero p{font-size:17px;color:var(--sub);max-width:620px}
.cats{display:flex;gap:8px;flex-wrap:wrap;margin:22px 0 4px}
.cats a{font-size:13px;padding:7px 12px;border:1px solid var(--line);border-radius:999px;color:#39424d;background:#fff}
.cats a:hover{border-color:var(--acc);color:var(--acc);text-decoration:none}
.sect{margin:34px 0 0}
.sect h2{font-size:15px;letter-spacing:.06em;color:var(--acc);text-transform:uppercase;margin:0 0 4px}
.cards{display:grid;gap:0}
.card{display:block;padding:18px 0;border-top:1px solid var(--line);color:inherit}
.card:hover{text-decoration:none}
.card b{display:block;font-size:18.5px;line-height:1.4;letter-spacing:-.02em;margin-bottom:5px}
.card:hover b{color:var(--acc)}
.card small{font-size:14px;color:var(--sub);line-height:1.55;display:block}
.card i{font-style:normal;font-size:12px;color:#9aa1aa;margin-top:6px;display:block}
@media (max-width:560px){body{font-size:16.5px}nav.top{gap:12px;font-size:13px}.wrap{padding:0 16px}}
"""

NAV = """<nav class="top">
      <a href="{up}shop.html">전체 상품</a>
      <a href="{up}live-tools/index.html">무료 계산기</a>
      <a href="{up}guides/index.html">가이드</a>
    </nav>"""


def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


def _inline(s: str) -> str:
    t = esc(s)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return t


def md_lite(body: str) -> str:
    """## 소제목 / - 목록 / 1. 목록 / | 표 | / > 안내 / **굵게** 만 지원한다."""
    out: list[str] = []
    lines = str(body or "").strip().split("\n")
    i, n = 0, len(lines)
    while i < n:
        line = lines[i].rstrip()
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith("### "):
            out.append(f"<h3>{_inline(s[4:])}</h3>")
            i += 1
            continue
        if s.startswith("## "):
            out.append(f"<h2>{_inline(s[3:])}</h2>")
            i += 1
            continue
        if s.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip("> ").strip())
                i += 1
            out.append("<blockquote><p>" + _inline(" ".join(buf)) + "</p></blockquote>")
            continue
        if s.startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
            cells = [c for c in cells if not all(re.fullmatch(r":?-{2,}:?", x or "") for x in c)]
            if cells:
                head = "".join(f"<th>{_inline(c)}</th>" for c in cells[0])
                body_rows = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>"
                                    for r in cells[1:])
                out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body_rows}</tbody></table>")
            continue
        if re.match(r"^[-•]\s+", s):
            items = []
            while i < n and re.match(r"^[-•]\s+", lines[i].strip()):
                items.append(re.sub(r"^[-•]\s+", "", lines[i].strip()))
                i += 1
            out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>")
            continue
        if re.match(r"^\d+\.\s+", s):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            out.append("<ol>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ol>")
            continue
        out.append(f"<p>{_inline(s)}</p>")
        i += 1
    return "\n".join(out)


def _ld(g: dict, url: str) -> str:
    doc = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": g["title"],
        "description": g["desc"],
        "datePublished": UPDATED,
        "dateModified": UPDATED,
        "inLanguage": "ko-KR",
        "author": {"@type": "Organization", "name": "MoneyArchiveLab"},
        "publisher": {"@type": "Organization", "name": "MoneyArchiveLab"},
        "mainEntityOfPage": url,
        "articleSection": g["cat"],
    }
    crumb = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "가이드", "item": SITE + "/guides/index.html"},
            {"@type": "ListItem", "position": 3, "name": g["title"], "item": url},
        ],
    }
    return "\n".join(f'<script type="application/ld+json">{json.dumps(d, ensure_ascii=False)}</script>'
                     for d in (doc, crumb))


def _head(title: str, desc: str, url: str, g: dict | None = None, up: str = "../") -> str:
    ld = _ld(g, url) if g else ""
    return f"""<!doctype html>
<html lang="ko"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta name="author" content="MoneyArchiveLab">
<meta property="og:site_name" content="MoneyArchiveLab">
<meta property="og:type" content="article">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/icons/icon-512.png">
<meta property="og:locale" content="ko_KR">
<meta name="twitter:card" content="summary_large_image">
<link rel="alternate" type="application/rss+xml" title="MoneyArchiveLab" href="{SITE}/feed.xml">
{ld}
<style>{CSS}</style>
</head>
<body>
<header class="top"><div class="wrap">
  <a class="brand" href="{up}shop.html">MoneyArchive<i>Lab</i></a>
  {NAV.format(up=up)}
</div></header>
<main class="wrap">"""


def _product_block(g: dict) -> str:
    pid = g.get("product")
    p = CC.PRODUCT.get(pid or "")
    if not p:
        return ""
    slug, title, store, price, line = p
    url = f"{SITE}/shop/{slug}.html"
    return f"""
<section class="buy">
  <div class="tag">이 글의 내용을 파일로</div>
  <h3>{esc(title)}</h3>
  <ul><li>{esc(line)}</li><li>결제 후 바로 내려받기 · 설치 없음</li></ul>
  <div class="row">
    <span class="price">{esc(price)}<small>{esc(store)}</small></span>
    <a class="cta" href="{url}">자세히 보고 구매하기</a>
  </div>
  <p class="note">가격은 {UPDATED} 기준이며 판매처 화면이 최종 기준입니다. 구매 링크로 수수료를 받을 수 있습니다.</p>
</section>"""


def render(g: dict, others: list[dict]) -> str:
    url = f"{SITE}/guides/{g['slug']}.html"
    body = md_lite(g["body"])
    tool = CC.TOOL.get(g.get("tool") or "")
    tool_html = ""
    if tool:
        tool_html = (f'<li><a href="../live-tools/{tool[0]}.html">{esc(tool[1])}</a>'
                     f'<span>설치 없이 브라우저에서 바로 계산</span></li>')
    also = "".join(
        f'<li><a href="{o["slug"]}.html">{esc(o["title"])}</a><span>{esc(o["sub"])}</span></li>'
        for o in others[:3])
    return _head(f'{g["title"]} | MoneyArchiveLab', g["desc"], url, g) + f"""
<p class="crumb"><a href="../shop.html">홈</a> · <a href="index.html">가이드</a></p>
<span class="kicker">{esc(g["cat"])}</span>
<h1>{esc(g["title"])}</h1>
<p class="sub">{esc(g["sub"])}</p>
<div class="meta"><span>{UPDATED} 기준</span><span>읽는 시간 {int(g["minutes"])}분</span><span>{esc(g["cat"])}</span></div>
<article>
{body}
</article>{_product_block(g)}
<section class="also">
  <h2>같이 보면 좋은 글</h2>
  <ul>{tool_html}{also}</ul>
</section>
<footer>
  <p>이 글은 일반적인 정보를 정리한 것이며 세무·법률 자문이 아닙니다. 금액·요율·기한은 제도 개정과 개인 상황에 따라 달라질 수 있으니 신고·계약 전에 홈택스, 금융사, 전문가 안내를 확인하세요.</p>
  <p>© 2026 MoneyArchiveLab · <a href="../shop.html">전체 상품</a> · <a href="index.html">가이드 전체</a> · <a href="../live-tools/index.html">무료 계산기</a></p>
</footer>
</main>
</body></html>
"""


def render_index(guides: list[dict]) -> str:
    url = f"{SITE}/guides/index.html"
    order: list[str] = []
    for g in guides:
        if g["cat"] not in order:
            order.append(g["cat"])
    cats = "".join(f'<a href="#c-{esc(c)}">{esc(c)}</a>' for c in order)
    blocks = []
    for c in order:
        cards = "".join(
            f'<a class="card" href="{g["slug"]}.html"><b>{esc(g["title"])}</b>'
            f'<small>{esc(g["sub"])}</small><i>{int(g["minutes"])}분</i></a>'
            for g in guides if g["cat"] == c)
        blocks.append(f'<section class="sect" id="c-{esc(c)}"><h2>{esc(c)}</h2><div class="cards">{cards}</div></section>')
    return _head("가이드 — 돈·세금·사업 실무 정리 | MoneyArchiveLab",
                 "연말정산, 프리랜서 3.3%, 견적서, 자영업 마진, 청약·전세, 연금까지. 오늘 바로 쓸 수 있는 순서와 표로 정리했습니다.",
                 url, up="../") + f"""
<section class="hub-hero">
  <p class="crumb"><a href="../shop.html">홈</a> · 가이드</p>
  <h1>읽고 바로 쓰는 글</h1>
  <p>숫자와 표, 체크리스트로 끝냅니다. 글마다 필요한 파일과 계산기를 한 번에 연결해 두었습니다.</p>
  <div class="cats">{cats}</div>
</section>
{''.join(blocks)}
<footer>
  <p>© 2026 MoneyArchiveLab · <a href="../shop.html">전체 상품</a> · <a href="../live-tools/index.html">무료 계산기</a></p>
</footer>
</main>
</body></html>
"""


def build_all(write: bool = True, keep_orphans: bool = False) -> dict:
    os.makedirs(GUIDES_DIR, exist_ok=True)
    guides = CC.GUIDES
    manifest = []
    failed = []
    for idx, g in enumerate(guides):
        page = render(g, guides[idx + 1:] + guides[:idx])
        v = CP.verdict(g["body"], min_value=45, min_chars=400)
        if not v["ok"]:
            failed.append({"slug": g["slug"], "why": v["why"]})
            continue
        if write:
            with open(os.path.join(GUIDES_DIR, f"{g['slug']}.html"), "w", encoding="utf-8") as f:
                f.write(page)
        manifest.append({"slug": g["slug"], "title": g["title"], "cat": g["cat"],
                         "url": f"{SITE}/guides/{g['slug']}.html", "minutes": g["minutes"],
                         "value": v["value"]["value"], "chars": v["value"]["chars"]})
    if write:
        with open(os.path.join(GUIDES_DIR, "index.html"), "w", encoding="utf-8") as f:
            f.write(render_index([g for g in guides if g["slug"] in {m["slug"] for m in manifest}]))
        keep = {g["slug"] + ".html" for g in guides} | {"index.html"}
        removed = []
        if not keep_orphans:
            for fn in sorted(os.listdir(GUIDES_DIR)):
                if fn.endswith(".html") and fn not in keep:
                    os.remove(os.path.join(GUIDES_DIR, fn))
                    removed.append(fn)
        with open(MANIFEST, "w", encoding="utf-8") as f:
            json.dump({"schema": 1, "updated_at": UPDATED, "count": len(manifest),
                       "removed": removed, "items": manifest}, f, ensure_ascii=False, indent=1)
            f.write("\n")
        return {"ok": not failed, "written": len(manifest), "removed": len(removed),
                "failed": failed, "dir": GUIDES_DIR}
    return {"ok": not failed, "checked": len(guides), "failed": failed}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--keep-orphans", action="store_true")
    a = ap.parse_args()
    r = build_all(write=not a.check, keep_orphans=a.keep_orphans)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
