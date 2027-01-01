#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""글로벌 TOP 50 수요 레이더 — 상업용 콘텐츠·상품 주제는 이 목록 안에서만 고른다.

2026-12-13 대표 지시
  "지금 만들어내는 모든 것들은 앞으로 핵심 전세계에서 잘 팔리는 순 50위 이내로
   실시간 파악해서 주제를 정하고 창출한다."
  "내 개인적 생활과 관련된 내용은 상업화에 쓰이면 안 된다."

무엇을 하나
  ① 실시간 피드(0원·무키)에서 지금 잘 팔리는 것 50개를 뽑는다.
     · Apple Books 유료 베스트셀러(미국·영국·일본·한국) — rss.applemarketingtools.com (공개 API)
     · Google Trends 일일 급상승 검색(미국·영국·일본·한국) — trends.google.com/trending/rss
     · Amazon Best Sellers(책) — 접근이 막히면 조용히 건너뛴다.
  ② 50개를 12개 상업 테마(돈·자기계발·생산성·사업·AI·건강·요리·육아·뷰티·홈·소설·언어)로 분류한다.
  ③ `allowed(text)` — 주제가 TOP50 테마·키워드에 닿는지 판정(상업 산출물 게이트).
  ④ `ideas(n)` — TOP50 항목에서 바로 만들 수 있는 디지털 상품·콘텐츠 아이디어를 만든다.
  ⑤ 결과는 `data/top50.json` 에 저장하고 GitHub Pages 로 공개한다(캡틴 AI도 같은 기준을 읽는다).

원칙
  · 확인한 값만 쓴다(순위·출처·수집시각). 숫자를 지어내지 않는다.
  · 피드가 죽으면 마지막 저장본 → 내장 기준 순으로 내려간다(회차 중단 0건).
  · 개인 생활 키워드가 섞인 항목은 여기서도 버린다(security_gate.personal).
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "top50.json")
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (X11; Linux x86_64) nighthawk-top50/1.0 (+https://wewinjps.github.io/nighthawk-command)"
TTL_HOURS = 6
MARKETS = ("us", "gb", "jp", "kr")

APPLE = "https://rss.applemarketingtools.com/api/v2/{m}/books/top-paid/{n}/books.json"
TRENDS = "https://trends.google.com/trending/rss?geo={g}"
AMAZON = "https://www.amazon.com/{path}"
# 아마존 베스트셀러 — 전체 + 실용 카테고리(테마가 드러나는 축)
AMAZON_SHELVES = [
    ("Best-Sellers-Books/zgbs/books/", "Amazon 베스트셀러 책", "", 1.4),
    ("Best-Sellers-Books-Business-Money/zgbs/books/3", "Amazon 사업·재테크", "business", 1.5),
    ("Best-Sellers-Books-Self-Help/zgbs/books/4736", "Amazon 자기계발", "selfhelp", 1.5),
    ("Best-Sellers-Books-Cookbooks-Food-Wine/zgbs/books/6", "Amazon 요리", "cooking", 1.4),
    ("Best-Sellers-Books-Computers-Technology/zgbs/books/5", "Amazon 컴퓨터·기술", "ai", 1.4),
]

# ── 12개 상업 테마 (미국·유럽·일본·한국 시장에서 실제로 팔리는 축) ──────────────
THEMES: dict[str, dict] = {
    "money": {"ko": "돈·재테크", "kw": ["money", "finance", "invest", "wealth", "rich", "budget", "saving",
                                        "돈", "재테크", "투자", "부자", "가계부", "저축", "연금", "주식", "부업",
                                        # 2026-12-13: 지원금·정책자금은 한국 시장에서 실제로 가장 잘 팔리는 '돈' 주제다.
                                        "지원금", "지원사업", "정책자금", "소상공인", "보조금", "정부지원"]},
    "selfhelp": {"ko": "자기계발·습관", "kw": ["habit", "atomic", "mind", "think", "psychology", "confidence",
                                            "습관", "습관", "마인드", "자존감", "심리", "긍정", "성장"]},
    "productivity": {"ko": "생산성·시간관리", "kw": ["productivity", "focus", "time", "deep work", "routine", "plan",
                                                "생산성", "집중", "시간관리", "루틴", "계획", "노션", "템플릿"]},
    "business": {"ko": "사업·마케팅", "kw": ["business", "marketing", "startup", "leader", "negotiat", "brand", "sales",
                                         "사업", "마케팅", "창업", "리더", "협상", "브랜드", "판매", "고객"]},
    "ai": {"ko": "AI·프롬프트", "kw": ["ai", "artificial intelligence", "chatgpt", "prompt", "machine learning", "gpt",
                                   "인공지능", "프롬프트", "챗gpt", "자동화"]},
    "health": {"ko": "건강·수면", "kw": ["health", "sleep", "diet", "nutrition", "fitness", "yoga", "walk",
                                    "건강", "수면", "다이어트", "영양", "운동", "요가", "산책"]},
    "cooking": {"ko": "요리·레시피", "kw": ["cook", "recipe", "kitchen", "food", "baking", "meal",
                                       "요리", "레시피", "주방", "음식", "베이킹", "식단"]},
    "kids": {"ko": "육아·아이", "kw": ["kid", "child", "parent", "baby", "family", "toddler",
                                   "육아", "아이", "자녀", "부모", "아기", "가족"]},
    "beauty": {"ko": "뷰티·스킨케어", "kw": ["beauty", "skin", "makeup", "cosmetic", "hair",
                                        "뷰티", "피부", "화장", "코스메틱", "헤어"]},
    "home": {"ko": "홈·정리·인테리어", "kw": ["home", "decor", "organiz", "clean", "minimal", "interior",
                                         "집", "인테리어", "정리", "청소", "미니멀", "살림"]},
    "fiction": {"ko": "소설·스토리", "kw": ["novel", "fiction", "thriller", "romance", "fantasy", "mystery",
                                        "소설", "스토리", "추리", "로맨스", "판타지", "미스터리"]},
    "language": {"ko": "언어·학습", "kw": ["language", "english", "japanese", "learn", "grammar", "vocab",
                                       "영어", "일본어", "언어", "학습", "단어", "문법"]},
}
THEME_BY_GENRE = {
    "business": "business", "economics": "money", "finance": "money", "self-improvement": "selfhelp",
    "health, mind & body": "health", "cooking, food & wine": "cooking", "fiction": "fiction",
    "mystery": "fiction", "romance": "fiction", "sci-fi": "fiction", "fantasy": "fiction",
    "education": "language", "reference": "language", "computers": "ai", "technology": "ai",
    "parenting": "kids", "lifestyle": "home", "art": "home",
}

BASELINE = [  # 피드가 전부 죽었을 때만 쓰는 최소 기준(테마 위주, 순위 주장 없음)
    {"title": "개인 재테크·가계부", "theme": "money"}, {"title": "습관·루틴 만들기", "theme": "selfhelp"},
    {"title": "생산성·노션 템플릿", "theme": "productivity"}, {"title": "1인 사업·마케팅", "theme": "business"},
    {"title": "AI 프롬프트 활용", "theme": "ai"}, {"title": "수면·건강 루틴", "theme": "health"},
    {"title": "집밥·간단 레시피", "theme": "cooking"}, {"title": "육아·아이 활동", "theme": "kids"},
    {"title": "스킨케어 루틴", "theme": "beauty"}, {"title": "정리·미니멀 살림", "theme": "home"},
]


def _get(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    for i in range(2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception:                                  # noqa: BLE001
            if i:
                return ""
            time.sleep(1.5)
    return ""


def _apple(market: str, n: int = 25) -> list[dict]:
    raw = _get(APPLE.format(m=market, n=n))
    if not raw:
        return []
    try:
        d = json.loads(raw)
    except Exception:                                      # noqa: BLE001
        return []
    out = []
    for i, b in enumerate((d.get("feed") or {}).get("results") or [], 1):
        name = str(b.get("name") or "").strip()
        if not name:
            continue
        g = b.get("genres") or []
        genre = ""
        if isinstance(g, list) and g:
            genre = str(g[0].get("name", "")) if isinstance(g[0], dict) else str(g[0])
        out.append({"title": name, "artist": str(b.get("artistName") or "").strip(),
                    "genre": genre,
                    "rank": i, "source": f"Apple Books 유료 {market.upper()}", "country": market,
                    "kind": "bestseller", "score": max(1, 26 - i) * (1.6 if market in ("us", "gb") else 1.2)})
    return out


def _amazon(path: str, label: str, hint: str = "", weight: float = 1.3, n: int = 20) -> list[dict]:
    """아마존 베스트셀러 페이지를 읽어 상품명·순위를 뽑는다(막히면 빈 목록)."""
    raw = _get(AMAZON.format(path=path), timeout=25)
    if not raw or "p13n-sc-uncoverable-faceout" not in raw:
        return []
    out = []
    for block in raw.split("p13n-sc-uncoverable-faceout")[1:]:
        m = re.search(r'img alt="([^"]{4,160})"', block)
        if not m:
            continue
        r = re.search(r'zg-bdg-text">#?(\d+)<', block)
        rank = int(r.group(1)) if r else len(out) + 1
        if rank > n:
            continue
        title = re.sub(r"&amp;", "&", m.group(1))
        title = re.sub(r"&#x27;|&#39;", "'", title)
        out.append({"title": title.strip(), "artist": "", "genre": "", "rank": rank,
                    "source": label, "country": "us", "kind": "bestseller", "theme_hint": hint,
                    "score": max(1, n + 2 - rank) * weight})
    return out


def _trends(geo: str, n: int = 20) -> list[dict]:
    raw = _get(TRENDS.format(g=geo))
    if not raw:
        return []
    out = []
    try:
        root = ET.fromstring(raw)
    except Exception:                                      # noqa: BLE001
        return []
    ns = {"ht": "https://trends.google.com/trending/rss"}
    for i, item in enumerate(root.findall(".//item")[:n], 1):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        traffic = (item.findtext("ht:approx_traffic", default="", namespaces=ns) or "").strip()
        out.append({"title": title, "artist": "", "genre": "", "rank": i,
                    "source": f"Google Trends 급상승 {geo.upper()}", "country": geo.lower(),
                    "kind": "trend", "traffic": traffic, "score": max(1, 21 - i) * 1.1})
    return out


def _kw_hit(kw: str, hay: str) -> bool:
    """짧은 영문 키워드(ai, gpt 등)는 단어 경계로만 본다 — 'said' 안의 ai 를 잡지 않는다."""
    k = kw.lower()
    if not k:
        return False
    if re.fullmatch(r"[a-z0-9 .&+-]{1,4}", k):
        return re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", hay) is not None
    return k in hay


def classify(entry: dict) -> list[str]:
    """제목·작가·장르에서 상업 테마를 찾는다(없으면 빈 목록)."""
    hay = " ".join(str(entry.get(k) or "") for k in ("title", "artist", "genre")).lower()
    hits = []
    hint = entry.get("theme_hint") or ""
    if hint in THEMES:
        hits.append(hint)
    g = str(entry.get("genre") or "").lower()
    for key, theme in THEME_BY_GENRE.items():
        if key in g:
            hits.append(theme)
    for tid, t in THEMES.items():
        if any(_kw_hit(k, hay) for k in t["kw"]):
            hits.append(tid)
    seen = []
    for h in hits:
        if h not in seen:
            seen.append(h)
    return seen


def _blocked(entry: dict) -> bool:
    try:
        import security_gate as SG
        return bool(SG.personal(entry.get("title", "") + " " + entry.get("artist", "")))
    except Exception:                                      # noqa: BLE001
        return False


def collect(limit: int = 50) -> dict:
    """실시간 피드를 모아 TOP 50을 만든다. 실패한 피드는 조용히 건너뛴다."""
    rows: list[dict] = []
    src_status = {}
    for m in MARKETS:
        got = _apple(m, 12)
        src_status[f"apple_books_{m}"] = len(got)
        rows += got
    for g in ("US", "GB", "JP", "KR"):
        got = _trends(g)
        src_status[f"google_trends_{g.lower()}"] = len(got)
        rows += got
    for path, label, hint, w in AMAZON_SHELVES:
        got = _amazon(path, label, hint, w)
        src_status["amazon_" + (hint or "books")] = len(got)
        rows += got
    rows = [r for r in rows if not _blocked(r)]
    # 같은 제목은 더 높은 점수 하나만 (대소문자·공백 정규화)
    best: dict[str, dict] = {}
    for r in rows:
        k = re.sub(r"\s+", " ", str(r["title"]).strip().lower())
        if k not in best or r["score"] > best[k]["score"]:
            best[k] = r
    ranked = sorted(best.values(), key=lambda r: -r["score"])[:limit]
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
        r["themes"] = classify(r)
    themes: dict[str, int] = {}
    for r in ranked:
        for t in r["themes"]:
            themes[t] = themes.get(t, 0) + 1
    order = sorted(THEMES, key=lambda t: -themes.get(t, 0))
    return {"schema": 1, "updated_at": datetime.now(KST).isoformat(timespec="seconds"),
            "source_status": src_status, "count": len(ranked), "items": ranked,
            "themes": [{"id": t, "ko": THEMES[t]["ko"], "count": themes.get(t, 0),
                        "rank": i + 1} for i, t in enumerate(order)],
            "rule": "상업용 콘텐츠·상품 주제는 이 TOP50(실시간 베스트셀러·급상승 검색) 안에서만 고른다."}


# ════════════════════════════════════════════════════════════════════════════
# 고전 완역·상품 주제의 '현시점 실수요·인기순' (2026-12-13 대표 지시)
#   "아무 고전/아무 주제"가 아니라, 지금 실제로 읽히고 팔리는 고전부터 고른다 —
#   역주행·스테디셀러 고전 + 현재 잘 팔리는 섹터.
#   근거는 Project Gutenberg 공개 인기 목록(최근 30일 다운로드)과 이 TOP50 실시간 피드다.
#   숫자를 지어내지 않는다: 확인한 순위·다운로드 수·수집 시각만 적는다.
# ════════════════════════════════════════════════════════════════════════════
GUTENBERG_TOP = "https://www.gutenberg.org/browse/scores/top"
CLASSICS_OUT = os.path.join(DATA, "classics.json")
CLASSICS_TTL_HOURS = 6

# 우리가 파는 상품군(돈·자기계발·생산성·사업·언어)에 닿는 퍼블릭 도메인 고전.
# gid = Project Gutenberg 번호(퍼블릭 도메인 원문), ko = 우리 판 제목, theme = 판매 테마.
CLASSIC_BANK = [
    {"gid": 2680, "en": "Meditations", "ko": "명상록", "author": "마르쿠스 아우렐리우스", "year": "180년경", "theme": "selfhelp"},
    {"gid": 132, "en": "The Art of War", "ko": "손자병법", "author": "손자", "year": "기원전 5세기", "theme": "business"},
    {"gid": 1232, "en": "The Prince", "ko": "군주론", "author": "니콜로 마키아벨리", "year": "1532", "theme": "business"},
    {"gid": 3300, "en": "The Wealth of Nations", "ko": "국부론", "author": "애덤 스미스", "year": "1776", "theme": "money"},
    {"gid": 20203, "en": "Autobiography of Benjamin Franklin", "ko": "프랭클린 자서전", "author": "벤저민 프랭클린", "year": "1791", "theme": "selfhelp"},
    {"gid": 205, "en": "Walden", "ko": "월든", "author": "헨리 데이비드 소로", "year": "1854", "theme": "home"},
    {"gid": 2273, "en": "How to Live on 24 Hours a Day", "ko": "하루 24시간을 쓰는 법", "author": "아놀드 베넷", "year": "1908", "theme": "productivity"},
    {"gid": 4507, "en": "As a Man Thinketh", "ko": "생각하는 대로", "author": "제임스 앨런", "year": "1903", "theme": "selfhelp"},
    {"gid": 216, "en": "Tao Te Ching", "ko": "도덕경", "author": "노자", "year": "기원전 4세기", "theme": "selfhelp"},
    {"gid": 58585, "en": "The Prophet", "ko": "예언자", "author": "칼릴 지브란", "year": "1923", "theme": "selfhelp"},
]
FIT_CLASSIC_THEMES = ("money", "selfhelp", "productivity", "business", "language", "home")


def _gutenberg_top(limit: int = 100) -> list[dict]:
    """Project Gutenberg 'Top 100 EBooks last 30 days' — 실제 다운로드 순위(공개 페이지)."""
    raw = _get(GUTENBERG_TOP, timeout=25)
    if not raw:
        return []
    part = raw
    m = re.search(r"Top 100 EBooks last 30 days(.+?)(?:<h2|$)", raw, re.S)
    if m:
        part = m.group(1)
    out = []
    for i, mm in enumerate(re.finditer(r'<li>\s*<a href="/ebooks/(\d+)">([^<]+)</a>', part), 1):
        text = re.sub(r"\s+", " ", mm.group(2)).strip()
        cm = re.search(r"\((\d[\d,]*)\)\s*$", text)
        downloads = int(cm.group(1).replace(",", "")) if cm else 0
        core = re.sub(r"\s*\(\d[\d,]*\)\s*$", "", text).strip()
        if " by " in core:
            title, author = core.rsplit(" by ", 1)
        else:
            title, author = core, ""
        out.append({"gid": int(mm.group(1)), "en": title.strip(), "author": author.strip(),
                    "rank": i, "downloads": downloads})
        if len(out) >= limit:
            break
    return out


def _classic_title_key(s: str) -> str:
    """제목 대조용 정규화 — 부제(: ; ( ) · 대시 뒤) 제거 · 소문자 · 구두점 제거.

    'The Prince's Challenge' 같은 다른 책이 'The Prince' 로 오인되지 않도록
    부분 문자열(in) 대신 정규화한 제목이 같을 때만 같은 책으로 본다.
    """
    t = str(s or "").lower()
    t = re.sub(r"\([^)]*\)", " ", t)
    t = re.split(r"[;:]", t, maxsplit=1)[0]
    t = re.split(r"\s[-–—]\s", t, maxsplit=1)[0]
    t = re.sub(r"['’]", "", t)
    t = re.sub(r"[^\w]+", " ", t).strip()
    return re.sub(r"\s+", " ", t)


def collect_classics() -> dict:
    """고전 인기순 — Gutenberg 순위 + 이 TOP50 피드에 지금 올라온 고전(역주행) 표시."""
    top = _gutenberg_top()
    feed = load() if os.path.exists(OUT) else {}
    feed_titles = [{"title": str(it.get("title") or ""), "rank": it.get("rank"),
                    "source": it.get("source")} for it in (feed.get("items") or [])]
    rows, seen = [], set()
    by_gid = {t["gid"]: t for t in top}
    for b in CLASSIC_BANK:
        if b["gid"] in seen:
            continue
        seen.add(b["gid"])
        g = by_gid.get(b["gid"])
        now_sell = ""
        key = _classic_title_key(b["en"])
        for f in feed_titles:
            if key and _classic_title_key(f["title"]) == key:
                now_sell = f"{f['source']} {f['rank']}위 (TOP50 피드)"
                break
        rows.append({**b, "rank": g["rank"] if g else None,
                     "downloads": g["downloads"] if g else None,
                     "gt_title": (g or {}).get("en") or b["en"],
                     "in_bestseller": now_sell,
                     "theme_fit": b["theme"] in FIT_CLASSIC_THEMES})
    # 인기순 = Gutenberg 최근 30일 다운로드 순위(rank 오름차순) · 순위 없는 항목은 맨 뒤.
    # in_bestseller 는 표시용 메타데이터이며 정렬 우선순위를 바꾸지 않는다.
    ranked = sorted(rows, key=lambda r: (0 if r["rank"] else 1, r["rank"] or 999,
                                         -(r["downloads"] or 0)))
    return {
        "schema": 1,
        "updated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "Project Gutenberg Top 100(last 30 days) + 이 TOP50 피드",
        "checked": len(top),
        "items": ranked,
        "count": len(ranked),
        "rule": ("고전 완역·전자책 주제는 인기순으로 고른다 — ① Gutenberg 최근 30일 다운로드 순위(rank 오름차순) "
                 "② 순위권 밖이면 스테디셀러 후보로만 두고 맨 뒤 ③ 지금 TOP50 피드에서 팔리는(역주행) 고전은 in_bestseller 로 표시만 한다. "
                 "모든 원문은 퍼블릭 도메인(Gutenberg)만 쓴다."),
    }


def classics(force: bool = False, limit: int = 6) -> dict:
    """인기순 고전 목록(캐시 6시간). 피드가 죽으면 마지막 저장본 → 내장 순서로 내려간다."""
    cur = {}
    try:
        with open(CLASSICS_OUT, encoding="utf-8") as f:
            cur = json.load(f)
    except Exception:                                        # noqa: BLE001
        cur = {}
    fresh = False
    at = cur.get("updated_at") or ""
    if at:
        try:
            fresh = (datetime.now(KST) - datetime.fromisoformat(at)).total_seconds() < CLASSICS_TTL_HOURS * 3600
        except Exception:                                    # noqa: BLE001
            fresh = False
    if fresh and not force and cur.get("count"):
        doc = cur
    else:
        doc = collect_classics()
        if doc.get("checked"):
            try:
                os.makedirs(DATA, exist_ok=True)
                tmp = CLASSICS_OUT + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(doc, f, ensure_ascii=False, indent=2)
                    f.write("\n")
                os.replace(tmp, CLASSICS_OUT)
            except Exception:                                # noqa: BLE001
                pass
        elif cur.get("count"):
            cur["stale"] = True
            doc = cur
    doc = dict(doc)
    doc["items"] = (doc.get("items") or [])[:limit]
    return doc


def load(force: bool = False) -> dict:
    """캐시(6시간) 사용 → 오래되었으면 갱신 → 실패하면 마지막 저장본 → 내장 기준."""
    cur = {}
    try:
        with open(OUT, encoding="utf-8") as f:
            cur = json.load(f)
    except Exception:                                      # noqa: BLE001
        cur = {}
    fresh = False
    at = cur.get("updated_at") or ""
    if at:
        try:
            fresh = (datetime.now(KST) - datetime.fromisoformat(at)).total_seconds() < TTL_HOURS * 3600
        except Exception:                                  # noqa: BLE001
            fresh = False
    if fresh and not force and cur.get("count"):
        return cur
    got = collect()
    if got.get("count"):
        try:
            os.makedirs(DATA, exist_ok=True)
            tmp = OUT + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(got, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.replace(tmp, OUT)
        except Exception:                                  # noqa: BLE001
            pass
        return got
    if cur.get("count"):
        cur["stale"] = True
        return cur
    items = [{"rank": i + 1, "title": b["title"], "themes": [b["theme"]], "source": "내장 기준",
              "country": "global", "kind": "baseline", "score": 0} for i, b in enumerate(BASELINE)]
    return {"schema": 1, "updated_at": datetime.now(KST).isoformat(timespec="seconds"), "count": len(items),
            "items": items, "themes": [{"id": t, "ko": THEMES[t]["ko"], "count": 1, "rank": i + 1}
                                       for i, t in enumerate(THEMES)], "baseline": True,
            "rule": "피드 연결 실패 — 내장 기준으로만 동작"}


def theme_ids(data: dict | None = None, top_n: int = 6) -> list[str]:
    d = data or load()
    th = [t for t in (d.get("themes") or []) if not t.get("baseline")]
    return [t["id"] for t in th[:top_n] if t.get("count", 0) > 0] or [t["id"] for t in th[:top_n]]


def topic_themes(text: str) -> list[str]:
    hay = str(text or "").lower()
    return [t for t, v in THEMES.items() if any(_kw_hit(k, hay) for k in v["kw"])]


def allowed(text: str, data: dict | None = None) -> tuple[bool, str]:
    """상업 산출물 주제가 TOP50 안에 있는지. (허용여부, 근거테마/이유)"""
    d = data or load()
    tops = theme_ids(d)
    mine = topic_themes(text)
    hit = [t for t in mine if t in tops]
    if hit:
        return True, THEMES[hit[0]]["ko"] + " (TOP50 테마)"
    # 제목 키워드가 실제 TOP50 항목과 겹치는지(짧은 단어 위주, 3자 이상)
    low = str(text or "").lower()
    for it in (d.get("items") or [])[:50]:
        for w in re.findall(r"[A-Za-z가-힣]{3,}", str(it.get("title") or "")):
            if w.lower() in low:
                return True, f"TOP{it.get('rank')} 「{str(it['title'])[:40]}」 키워드"
    return False, "TOP50 밖 주제 — 만들지 않는다"


def ideas(n: int = 6, data: dict | None = None) -> list[dict]:
    """TOP50 항목 → 바로 만들 수 있는 디지털 상품·콘텐츠 아이디어(카드 형식)."""
    d = data or load()
    tops = theme_ids(d, top_n=8)
    picks = [it for it in (d.get("items") or []) if set(it.get("themes") or []) & set(tops)][:max(1, n)]
    if not picks:
        picks = (d.get("items") or [])[:max(1, n)]
    out = []
    for i, it in enumerate(picks):
        theme = (it.get("themes") or [tops[0]])[0]
        theme_ko = THEMES.get(theme, {}).get("ko", theme)
        title = str(it.get("title") or theme_ko)[:60]
        rank = it.get("rank")
        body = (
            f"**왜 지금 만드는가**\n"
            f"- 근거: {it.get('source', 'TOP50 피드')} {rank}위 · 테마 {theme_ko} ({d.get('updated_at', '')[:10]} 수집)\n"
            f"- 제목/키워드: 「{title}」 — 지금 이 시장에서 실제로 팔리거나 검색이 몰리는 주제다.\n\n"
            f"**만들 것 (디지털 상품 1개)**\n"
            f"- {theme_ko} 워크북·체크리스트·템플릿 1종(10~20쪽, 자체 작성)\n"
            f"- 구성: ① 3일 안에 따라 하는 기본 루틴 ② 기록표 ③ 자주 실수하는 3가지와 대응\n"
            f"- 가격은 시장 화면에서 같은 테마 상품 3개를 확인한 뒤 정한다(확인 전 단정 금지).\n\n"
            f"**올릴 곳과 문안**\n"
            f"- 1차: 검로드·크몽·부크크 중 계정이 있는 곳(무료 등록) / 2차: 블로그·핀 유입 글 1편\n"
            f"- 첫 문장 예: \"{theme_ko}에서 안 되는 이유는 의지가 아니라 순서입니다. 3일 루틴부터 바꿔 보세요.\"\n\n"
            f"▸ 실행\n- 상품 1개 완성 → 표지·설명·태그 3개 → 무료 채널 게시 → URL 저장\n"
            f"▸ 점검\n- 7일 뒤 조회·클릭·구매를 표로 남기고, 팔린 문장·안 팔린 문장을 한 줄씩 기록"
        )
        out.append({
            "id": f"top50-{datetime.now(KST).strftime('%m%d')}-{i + 1}",
            "kind": "TOP50 상품 기획", "category": "content", "track": f"TOP50 · {theme_ko}",
            "title": f"TOP{rank} 「{title}」 수요 → {theme_ko} 디지털 상품 1종",
            "body": body, "tags": [theme_ko, "TOP50", "디지털 상품", "0원 시작"],
            "cta": [{"label": "무료 웹툴", "url": "https://wewinjps.github.io/moneytools/"}],
            "top50": {"rank": rank, "source": it.get("source"), "theme": theme, "updated_at": d.get("updated_at")},
        })
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="글로벌 TOP50 수요 레이더")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    d = load(force=a.refresh)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
    else:
        print(f"🌍 TOP50 {d.get('count')}개 · {d.get('updated_at')}")
        for t in (d.get("themes") or [])[:6]:
            print(f"  {t['rank']}. {t['ko']} — {t['count']}건")
        for it in (d.get("items") or [])[:10]:
            print(f"  {it['rank']:>2}. [{it.get('source')}] {str(it.get('title'))[:50]} themes={it.get('themes')}")
