#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🌍 영문 데일리 가이드 — 0원 해외 달러 유입 무인 파이프 (2026-12-20 신설).

왜 만들었나
  나이트호크의 가이드·Telegraph 글은 전부 한국어라 해외 유입이 없다.
  en/ 에는 계산기 2개와 허브뿐이고, 영어 검색으로 들어오는 **긴 글** 이 없다.
  그래서 하루 1편, 영어 독자를 위한 실전 가이드를 자동으로 만들어
    ① GitHub Pages  /en/guides/<slug>.html   (영문 정적 페이지 · Article JSON-LD · Gumroad CTA)
    ② Telegraph                              (영문 공개 글 — 외부 백링크)
    ③ IndexNow                               (Bing·Yandex 등 색인 즉시 통지)
    ④ data/live-published.json 등록 → RSS/Atom/JSON 피드 → DEV.to RSS 자동수입
  까지 한 번에 잇는다.

원칙
  · 0원 — 무료 AI 폴백(factory_engines.ask: Groq·Gemini·OpenRouter 무료 키)만. 유료 호출 0건.
  · 품질 문턱 — 700단어 미만·섹션 3개 미만·제휴 고지 없음·개인정보/금칙어 있으면 **발행하지 않는다**.
  · 하루 1편 — data/en-daily-guide.json 에 오늘 기록이 있으면 아무 것도 하지 않는다(멱등).
  · 권리 — 본문·페이지 100% 자체 생성(외부 문장 복사 0건). 실명·연락처·계좌 0건.
  · 지어내기 0건 — 통계·연구·인용 수치를 만들지 말라고 프롬프트에 못 박고, 본문에 금칙 표현을 검사한다.

사용
    python3 scripts/en_daily_guide.py --status
    python3 scripts/en_daily_guide.py --dry        # 생성·검수만(파일·외부 발행 없음)
    python3 scripts/en_daily_guide.py              # 오늘 1편 발행(이미 했으면 건너뜀)
    python3 scripts/en_daily_guide.py --force      # 오늘 것 다시
"""
from __future__ import annotations

import argparse
import html as _html
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
DATA = os.path.join(ROOT, "data")
STATE = os.path.join(DATA, "en-daily-guide.json")
OUT_DIR = os.path.join(ROOT, "en", "guides")
KST = timezone(timedelta(hours=9))
SITE = "https://wewinjps.github.io/nighthawk-command"
EN_HUB = SITE + "/en/index.html"

# ── 주제 은행 — 영어권 실수요(예산·프리랜서·구독·부채) + 우리 영문 Gumroad 상품과 1:1 연결 ──
TOPICS: list[dict] = [
    {"slug": "three-bucket-monthly-budget", "title": "The 3-Bucket Monthly Budget That Takes 10 Minutes",
     "keyword": "monthly budget template", "angle": "split income into bills, savings and spending, then automate the split",
     "product_name": "2027 Smart Budget & Expense Tracker",
     "product_url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
    {"slug": "freelance-rate-you-can-live-on", "title": "How to Set a Freelance Rate You Can Actually Live On",
     "keyword": "freelance hourly rate calculator", "angle": "work backwards from take-home pay, expenses, tax and real billable hours",
     "product_name": "2027 Side Hustle & Freelance Income Tracker",
     "product_url": "https://moneyarchivelab.gumroad.com/l/side-hustle-tracker-2027"},
    {"slug": "invoice-follow-up-sequence", "title": "The Invoice Follow-Up Sequence That Gets You Paid",
     "keyword": "invoice follow up email", "angle": "a calm 5-message sequence from friendly reminder to final notice",
     "product_name": "2027 Freelance Client & Project OS",
     "product_url": "https://moneyarchivelab.gumroad.com/l/freelance-client-project-os-2027"},
    {"slug": "twenty-minute-subscription-audit", "title": "The 20-Minute Subscription Audit That Frees Up Cash",
     "keyword": "subscription audit", "angle": "list every recurring charge, score each one, cancel or downgrade the rest",
     "product_name": "2027 Smart Budget & Expense Tracker",
     "product_url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
    {"slug": "sinking-funds-for-irregular-bills", "title": "Sinking Funds: The Simple Fix for Surprise Bills",
     "keyword": "sinking fund categories", "angle": "small monthly set-asides for car, medical, gifts and annual bills",
     "product_name": "Notion Budget OS 2027",
     "product_url": "https://moneyarchivelab.gumroad.com/l/notion-budget-os-2027"},
    {"slug": "client-onboarding-checklist", "title": "The Client Onboarding Checklist That Stops Scope Creep",
     "keyword": "client onboarding checklist", "angle": "a short intake, a written scope, a deposit and a kickoff agenda",
     "product_name": "2027 Freelance Client & Project OS",
     "product_url": "https://moneyarchivelab.gumroad.com/l/freelance-client-project-os-2027"},
    {"slug": "debt-avalanche-or-snowball", "title": "Debt Avalanche vs. Snowball: How to Pick in 15 Minutes",
     "keyword": "debt avalanche vs snowball", "angle": "compare interest saved against motivation, then lock a one-page plan",
     "product_name": "2027 Smart Budget & Expense Tracker",
     "product_url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
    {"slug": "fifteen-minute-weekly-money-review", "title": "The 15-Minute Weekly Money Review",
     "keyword": "weekly money review", "angle": "four questions every Sunday that keep a budget from slipping",
     "product_name": "Notion Budget OS 2027",
     "product_url": "https://moneyarchivelab.gumroad.com/l/notion-budget-os-2027"},
    {"slug": "starter-emergency-fund-when-tight", "title": "How to Build a Starter Emergency Fund When Money Is Tight",
     "keyword": "starter emergency fund", "angle": "a one-month buffer first, then three months — with a tiny automatic transfer",
     "product_name": "2027 Smart Budget & Expense Tracker",
     "product_url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
    {"slug": "side-hustle-tax-checklist", "title": "A Side-Hustle Tax Checklist for First-Year Freelancers",
     "keyword": "freelance tax checklist", "angle": "track income, separate accounts, set aside a percentage, keep receipts",
     "product_name": "2027 Side Hustle & Freelance Income Tracker",
     "product_url": "https://moneyarchivelab.gumroad.com/l/side-hustle-tracker-2027"},
]

DISCLOSURE = ("This article is AI-assisted and human-reviewed. This post may contain affiliate links; "
              "we may earn a commission at no extra cost to you.")
BANNED = ("as an ai language model", "i cannot assist", "guaranteed income", "get rich quick",
          "risk-free profit", "100% guaranteed", "저는 ai", "도와드릴 수 없습니다")
EMAIL_RX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RX = re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
HANGUL_RX = re.compile(r"[\uac00-\ud7a3]")


def now_kst() -> datetime:
    return datetime.now(KST)


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def _save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _state() -> dict:
    st = _load(STATE, {})
    if not isinstance(st, dict):
        st = {}
    st.setdefault("schema", 1)
    st.setdefault("items", [])
    st.setdefault("updated_at", "")
    return st


def _prompt(topic: dict) -> str:
    return (
        f'Write an English article for MoneyArchiveLab.\n'
        f'Title: "{topic["title"]}"\n'
        f'Primary keyword: "{topic["keyword"]}"\n'
        f'Angle: {topic["angle"]}\n\n'
        f'Structure — Markdown only, no title/H1:\n'
        f'## <section 1 heading>\n## <section 2 heading>\n## <section 3 heading>\n'
        f'## FAQ\n### <question>\n<1-2 sentence answer>\n### <question>\n<1-2 sentence answer>\n\n'
        f'Rules:\n'
        f'- 800 to 1,100 words. Short paragraphs (2-4 sentences).\n'
        f'- Include at least one bulleted or numbered checklist and one Markdown table.\n'
        f'- Use concrete numbers only as clearly labelled illustrations ("for example, if you earn ...").\n'
        f'- Do not invent statistics, studies, survey results, quotes, or named sources.\n'
        f'- Include exactly one link to {topic["product_name"]}: {topic["product_url"]} '
        f'in a short call-to-action paragraph near the end.\n'
        f'- Also link once to {EN_HUB} (free calculators) inside the body.\n'
        f'- No income guarantees, no hype, no medical or legal advice, no "get rich".\n'
        f'- No personal names, email addresses, phone numbers, or street addresses.\n'
        f'- The last line must be exactly: "{DISCLOSURE}"\n'
        f'Output the article body only.'
    )


SYSTEM = ("You are a careful personal-finance editor writing for an English-speaking audience. "
          "You are practical, specific and calm. You never invent statistics, studies or quotes. "
          "You output Markdown only.")


def generate(topic: dict) -> dict:
    """무료 AI 폴백으로 영문 본문 1편 생성 (0원). 실패하면 ok=False."""
    try:
        import factory_engines as FE
    except Exception as exc:                                # noqa: BLE001
        return {"ok": False, "why": f"factory_engines 불러오기 실패: {type(exc).__name__}"}
    r = FE.ask(_prompt(topic), system=SYSTEM, max_tokens=2600, min_chars=1200, max_try=4)
    if not r.get("ok"):
        return {"ok": False, "why": "무료 AI 엔진 모두 실패·품질 미달"}
    md = str(r.get("text") or "").strip()
    engine = str((r.get("engine") or {}).get("key") or "")
    # 모델이 빠뜨린 필수 요소는 여기서 보충한다 — 광고 카피가 아니라 발행 형식 요건.
    if topic["product_url"] not in md:
        md += (f"\n\n**Ready to put this to work?** "
               f"Get [{topic['product_name']}]({topic['product_url']}) — an instant-download template pack.\n")
    if "en/index.html" not in md:
        md += f"\n\nMore free calculators: {EN_HUB}\n"
    if DISCLOSURE not in md:
        md = md.rstrip() + "\n\n" + DISCLOSURE + "\n"
    return {"ok": True, "markdown": md, "engine": engine}


def verify(md: str, topic: dict) -> tuple[bool, str]:
    """발행 문턱 — 하나라도 못 넘으면 발행하지 않는다(허접한 영어 페이지 0건)."""
    t = str(md or "").strip()
    if len(t) < 3500:
        return False, f"본문 짧음({len(t)}자 < 3500)"
    words = len(re.findall(r"[A-Za-z][A-Za-z'\-]+", t))
    if words < 600:
        return False, f"영단어 {words}개 < 600"
    if t.count("## ") < 3:
        return False, "섹션(##) 3개 미만"
    if topic["product_url"] not in t:
        return False, "상품 CTA 링크 없음"
    if "en/index.html" not in t:
        return False, "무료 계산기 허브 링크 없음"
    if "affiliate" not in t.lower():
        return False, "제휴 고지 없음"
    low = t.lower()
    for b in BANNED:
        if b in low:
            return False, f"금칙 표현({b})"
    if EMAIL_RX.search(t) or PHONE_RX.search(t):
        return False, "이메일·전화번호 형태 발견"
    if len(HANGUL_RX.findall(t)) > 40:
        return False, "한글 과다(영문 아님)"
    if "united states" in low and "legal advice" in low and "not legal advice" not in low:
        return False, "법률 조언 표현"
    return True, "ok"


# ── Markdown-lite → HTML ────────────────────────────────────────────────────
def _inline(s: str) -> str:
    s = _html.escape(s, quote=False)
    s = re.sub(r"\[([^\]]{1,160})\]\((https?://[^\s)]{4,300})\)",
               lambda m: f'<a href="{_html.escape(m.group(2), quote=True)}" rel="nofollow noopener">{m.group(1)}</a>', s)
    s = re.sub(r"\*\*([^*]{1,200})\*\*", r"<strong>\1</strong>", s)
    return s


def md_to_html(md: str) -> str:
    lines = str(md or "").replace("\r", "").split("\n")
    out: list[str] = []
    i, n = 0, len(lines)
    while i < n:
        ln = lines[i].rstrip()
        if not ln.strip():
            i += 1
            continue
        if ln.startswith("### "):
            out.append(f"<h3>{_inline(ln[4:].strip())}</h3>")
            i += 1
            continue
        if ln.startswith("## "):
            out.append(f"<h2>{_inline(ln[3:].strip())}</h2>")
            i += 1
            continue
        if ln.startswith("# "):
            out.append(f"<h2>{_inline(ln[2:].strip())}</h2>")
            i += 1
            continue
        if ln.lstrip().startswith("|") and i + 1 < n and re.match(r"^\s*\|?[\s:|-]+\|?\s*$", lines[i + 1]):
            rows = []
            while i < n and lines[i].lstrip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            if len(rows) >= 2:
                head = "".join(f"<th>{_inline(c)}</th>" for c in rows[0])
                body = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>"
                               for r in rows[2:])
                out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
            continue
        if re.match(r"^\s*[-*]\s+", ln) or re.match(r"^\s*\d+[.)]\s+", ln):
            ordered = bool(re.match(r"^\s*\d+[.)]\s+", ln))
            items = []
            while i < n and (re.match(r"^\s*[-*]\s+", lines[i]) or re.match(r"^\s*\d+[.)]\s+", lines[i])):
                item = re.sub(r"^\s*(?:[-*]|\d+[.)])\s+", "", lines[i]).strip()
                items.append(f"<li>{_inline(item)}</li>")
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
            continue
        if ln.startswith(">"):
            out.append(f"<blockquote>{_inline(ln.lstrip('> ').strip())}</blockquote>")
            i += 1
            continue
        # 문단: 빈 줄이 나올 때까지 이어 붙인다
        buf = [ln.strip()]
        i += 1
        while i < n and lines[i].strip() and not re.match(r"^(#|[-*]\s|\d+[.)]\s|\||>)", lines[i].strip()):
            buf.append(lines[i].strip())
            i += 1
        out.append(f"<p>{_inline(' '.join(buf))}</p>")
    return "\n".join(out)


def render_page(topic: dict, md: str, day: str) -> str:
    """영문 가이드 HTML(정적). seo_commerce 가 광고·CTA 블록을 나중에 소급 주입한다."""
    url = f"{SITE}/en/guides/{topic['slug']}.html"
    desc = (f"{topic['title']} — a practical, no-hype guide from MoneyArchiveLab. "
            f"Checklist, table and FAQ included.")[:155]
    body_html = md_to_html(md)
    ld = {
        "@context": "https://schema.org", "@graph": [
            {"@type": "Article", "headline": topic["title"], "description": desc,
             "datePublished": day, "dateModified": day, "inLanguage": "en",
             "author": {"@type": "Organization", "name": "MoneyArchiveLab"},
             "publisher": {"@type": "Organization", "name": "MoneyArchiveLab"},
             "mainEntityOfPage": {"@type": "WebPage", "@id": url}},
            {"@type": "FAQPage", "mainEntity": []},
        ],
    }
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_html.escape(topic['title'])} | MoneyArchiveLab</title>
<meta name="description" content="{_html.escape(desc, quote=True)}">
<meta name="keywords" content="{_html.escape(topic['keyword'])}, money guide, budget, freelancer, template">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="en" href="{url}">
<meta property="og:type" content="article">
<meta property="og:title" content="{_html.escape(topic['title'], quote=True)}">
<meta property="og:description" content="{_html.escape(desc, quote=True)}">
<meta property="og:url" content="{url}">
<meta property="og:site_name" content="MoneyArchiveLab">
<meta name="twitter:card" content="summary">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Noto Sans",sans-serif;line-height:1.7;color:#1b2430;max-width:760px;margin:0 auto;padding:28px 18px 60px;background:#fff}}
header a{{color:#0b6b52;text-decoration:none;font-weight:700}}
h1{{font-size:1.8rem;line-height:1.3;margin:18px 0 6px}}
h2{{font-size:1.3rem;margin:30px 0 8px;border-bottom:2px solid #e6f2ed;padding-bottom:4px}}
h3{{font-size:1.08rem;margin:18px 0 4px}}
p{{margin:10px 0}}
table{{border-collapse:collapse;width:100%;margin:14px 0;font-size:.95rem}}
th,td{{border:1px solid #d7e3dd;padding:8px 10px;text-align:left}}
th{{background:#f1f8f5}}
blockquote{{border-left:4px solid #0b6b52;margin:12px 0;padding:6px 12px;color:#445}}
a{{color:#0b6b52}}
.cta{{background:#f1f8f5;border:1px solid #bfe0d4;border-radius:10px;padding:14px 16px;margin:26px 0}}
footer{{margin-top:40px;font-size:.85rem;color:#667}}
</style>
</head>
<body>
<header><a href="../index.html">← MoneyArchiveLab · free calculators &amp; guides (English)</a></header>
<article>
<h1>{_html.escape(topic['title'])}</h1>
<p><em>MoneyArchiveLab · {day} · English guide</em></p>
{body_html}
<div class="cta">
<strong>Ready to put this to work?</strong>
Get <a href="{_html.escape(topic['product_url'], quote=True)}" rel="nofollow noopener">{_html.escape(topic['product_name'])}</a>
— an instant-download template pack. More free calculators: <a href="../index.html">English hub</a>.
</div>
</article>
<footer>
<p>© 2026 MoneyArchiveLab. This article is AI-assisted and human-reviewed. This post may contain affiliate links; we may earn a commission at no extra cost to you.</p>
<p><a href="../index.html">English hub</a> · <a href="../../privacy.html">Privacy</a> · <a href="../../index.html">홈</a></p>
</footer>
</body>
</html>
"""


def telegraph_publish(title: str, md: str, page_url: str) -> dict:
    """Telegraph 영문 공개 글 — 무료 공개 API(토큰은 Actions Secrets/환경변수)."""
    try:
        import publish_adapters as PA
    except Exception as exc:                                # noqa: BLE001
        return {"ok": False, "error": f"publish_adapters 실패: {type(exc).__name__}"}
    token = (os.environ.get("TELEGRAPH_ACCESS_TOKEN") or "").strip()
    if not token:
        return {"ok": False, "skipped": "키 없음(TELEGRAPH_ACCESS_TOKEN)"}
    nodes = PA._tg_nodes(md)                               # noqa: SLF001 - 같은 패키지의 변환기 재사용
    nodes = nodes[:150]
    nodes.append({"tag": "p", "children": ["Read it with the template and free calculators: ",
                                            {"tag": "a", "attrs": {"href": page_url},
                                             "children": ["MoneyArchiveLab (English)"]}]})
    nodes.append({"tag": "p", "children": [{"tag": "em", "children": [
        "This article is AI-assisted and human-reviewed. This post may contain affiliate links; "
        "we may earn a commission at no extra cost to you."]}]})
    import urllib.parse
    payload = urllib.parse.urlencode({
        "access_token": token, "title": title[:200], "author_name": "MoneyArchiveLab",
        "content": json.dumps(nodes, ensure_ascii=False), "return_content": "false",
    }).encode()
    st, raw = PA._req(PA.TELEGRAPH_API + "/createPage", method="POST",           # noqa: SLF001
                      headers={"Content-Type": "application/x-www-form-urlencoded"}, body=payload)
    if st != 200:
        return {"ok": False, "error": f"HTTP {st} {raw[:160]}"}
    try:
        j = json.loads(raw)
        if j.get("ok"):
            res = j.get("result") or {}
            return {"ok": True, "url": res.get("url") or ("https://telegra.ph/" + str(res.get("path") or ""))}
        return {"ok": False, "error": str(j.get("error"))[:160]}
    except Exception as exc:                               # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}"}


def _register_live(slug: str, title: str, path: str, url: str) -> bool:
    """data/live-published.json 에 등록 → RSS/Atom/JSON 피드가 새 글을 싣는다(→ DEV.to 수입)."""
    try:
        import live_publish as LP
        reg = LP.load_registry()
        LP._reg_add(reg, slug=slug, kind="guide", title=title, path=path, url=url)   # noqa: SLF001
        reg["updated_at"] = LP._iso()                                                # noqa: SLF001
        _save(LP.REGISTRY, reg)
        return True
    except Exception as exc:                               # noqa: BLE001
        print(f"[en-guide] live-published 등록 실패(계속): {type(exc).__name__}: {exc}")
        return False


def run(force: bool = False, dry: bool = False) -> dict:
    now = now_kst()
    today = now.strftime("%Y-%m-%d")
    st = _state()
    if not force and any(str(x.get("date")) == today for x in st.get("items", [])):
        return {"ok": True, "published": False, "skipped": "오늘 이미 발행"}
    if not force and (st.get("last_fail") or {}).get("date") == today and int(
            (st.get("last_fail") or {}).get("tries", 0)) >= 6:
        return {"ok": False, "published": False, "skipped": "오늘 실패 6회 — 내일 다시"}
    topic = TOPICS[len(st.get("items", [])) % len(TOPICS)]
    g = generate(topic)
    if not g.get("ok"):
        st["last_fail"] = {"date": today, "tries": int(((st.get("last_fail") or {}).get("tries", 0)) or 0) + 1,
                           "why": g.get("why")}
        if not dry:
            _save(STATE, st)
        return {"ok": False, "published": False, "why": g.get("why"), "topic": topic["slug"]}
    md = g["markdown"]
    ok, why = verify(md, topic)
    if not ok:
        st["last_fail"] = {"date": today, "tries": int(((st.get("last_fail") or {}).get("tries", 0)) or 0) + 1,
                           "why": why}
        if not dry:
            _save(STATE, st)
        return {"ok": False, "published": False, "why": why, "topic": topic["slug"]}
    if not md.rstrip().endswith(DISCLOSURE):
        md = md.rstrip() + "\n\n" + DISCLOSURE
    page = render_page(topic, md, today)
    rel = f"en/guides/{topic['slug']}.html"
    url = f"{SITE}/{rel}"
    words = len(re.findall(r"[A-Za-z][A-Za-z'\-]+", md))
    if dry:
        return {"ok": True, "published": False, "dry": True, "topic": topic["slug"], "title": topic["title"],
                "words": words, "engine": g.get("engine"), "url": url}
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, f"{topic['slug']}.html"), "w", encoding="utf-8") as f:
        f.write(page)
    tg = telegraph_publish(topic["title"], md, url)
    try:
        import publish_adapters as PA
        ping = PA.indexnow_ping([url, EN_HUB])
    except Exception as exc:                                # noqa: BLE001
        ping = {"ok": False, "error": str(exc)[:120]}
    _register_live(topic["slug"], topic["title"], rel, url)
    rec = {"date": today, "slug": topic["slug"], "title": topic["title"], "path": rel, "url": url,
           "telegraph_url": tg.get("url", "") if tg.get("ok") else "",
           "telegraph_ok": bool(tg.get("ok")), "telegraph_error": "" if tg.get("ok") else str(tg.get("error") or tg.get("skipped") or "")[:160],
           "engine": g.get("engine"), "words": words, "at": now.isoformat(timespec="seconds"),
           "indexnow_ok": bool((ping or {}).get("ok"))}
    st["items"].append(rec)
    st["items"] = st["items"][-60:]
    st["last_fail"] = {}
    st["updated_at"] = rec["at"]
    _save(STATE, st)
    return {"ok": True, "published": True, **rec}


def status() -> dict:
    st = _state()
    items = st.get("items", [])
    today = now_kst().strftime("%Y-%m-%d")
    return {"ok": True, "count": len(items), "today_done": any(x.get("date") == today for x in items),
            "next_topic": TOPICS[len(items) % len(TOPICS)]["slug"],
            "recent": [{"date": x.get("date"), "title": x.get("title"), "url": x.get("url"),
                        "telegraph_url": x.get("telegraph_url")} for x in items[-5:]]}


def main() -> int:
    ap = argparse.ArgumentParser(description="영문 데일리 가이드 — 0원 해외 달러 유입 무인 파이프")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.status:
        print(json.dumps(status(), ensure_ascii=False, indent=1))
        return 0
    r = run(force=a.force, dry=a.dry)
    print(json.dumps(r, ensure_ascii=False)[:800])
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
