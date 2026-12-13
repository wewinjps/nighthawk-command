#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""실시간 웹 그라운딩 — AI가 추측하지 않고 '오늘의 근거'로 답하게 만든다.

왜 필요한가 (2026-12-13 대표 지시: "성능을 더 끌어올려라 · 다른 체계를 써서라도")
  무료 AI 모델은 학습 시점 이후의 가격·일정·공고·트렌드를 모른다. 그래서 답을 쓰기 전에
  **공개·무료·CORS-safe 소스**를 실제로 조회해 근거를 붙이고, 그 근거를 여러 모델(MoA)에
  같이 넣어 합의 답을 만든다. 근거에 없는 숫자는 답에 쓰지 않는다.

소스(전부 무료·키 불필요)
  ① DuckDuckGo Instant Answer  — 요약·관련 주제(짧은 사실)
  ② 위키백과(ko→en)            — 정의·배경
  ③ Google News RSS            — 오늘 뉴스·발표·트렌드(게시일 포함)
  ④ 페이지 본문                 — 검색 결과 상위 1~2건 실제 읽기(태그 제거)

사용
    python3 scripts/web_grounding.py --query "쿠팡파트너스 정산 조건" --dry-run
    python3 scripts/web_grounding.py --query "2027 근로장려금" --answer     # MoA 근거 답변
    python3 scripts/web_grounding.py --url https://example.com --dry-run     # 본문만 읽기

설계 원칙
  · 근거마다 출처 URL과 조회 시각을 남긴다(출처 없는 문장은 만들지 않는다).
  · 소스가 하나도 안 열리면 '근거 없음'을 정직하게 돌려준다(지어내지 않는다).
  · 자동 리디렉션·로그인·결제는 하지 않는다 — 읽기만 한다.
"""
from __future__ import annotations

import argparse
import gzip
import html
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "web-grounding.json")
KST = timezone(timedelta(hours=9))
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36 NighthawkGrounding/1.0")

sys.path.insert(0, HERE)


def now_kst() -> datetime:
    return datetime.now(KST)


def _get(url: str, *, timeout: int = 15, accept: str = "*/*") -> tuple[int, bytes, dict]:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": accept, "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                try:
                    raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
                except OSError:
                    pass
            return r.status, raw, dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:2000], {}
    except Exception as exc:                      # noqa: BLE001 - 네트워크 실패는 '근거 없음'
        return 0, f"{type(exc).__name__}: {exc}".encode(), {}


def _text(raw: bytes) -> str:
    for enc in ("utf-8", "euc-kr", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def strip_html(s: str) -> str:
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def page_text(url: str, max_chars: int = 6000) -> dict:
    st, raw, hd = _get(url, accept="text/html,application/xhtml+xml")
    if st != 200:
        return {"ok": False, "url": url, "status": st, "text": ""}
    ctype = (hd.get("Content-Type") or "").lower()
    if "html" not in ctype and "text" not in ctype and "xml" not in ctype:
        return {"ok": False, "url": url, "status": st, "text": "", "why": f"{ctype} 본문 아님"}
    txt = strip_html(_text(raw))
    return {"ok": bool(txt), "url": url, "status": st, "chars": len(txt), "text": txt[:max_chars]}


def ddg_instant(q: str, limit: int = 5) -> list[dict]:
    st, raw, _ = _get("https://api.duckduckgo.com/?no_html=1&skip_disambig=1&format=json&q="
                      + urllib.parse.quote(q))
    if st != 200:
        return []
    try:
        j = json.loads(_text(raw))
    except Exception:                             # noqa: BLE001
        return []
    out = []
    if j.get("AbstractText") and j.get("AbstractURL"):
        out.append({"title": j.get("Heading") or q, "url": j["AbstractURL"],
                    "snippet": strip_html(j["AbstractText"])[:400], "source": "duckduckgo"})
    for t in j.get("RelatedTopics") or []:
        if len(out) >= limit:
            break
        if isinstance(t, dict) and t.get("FirstURL") and t.get("Text"):
            out.append({"title": strip_html(t["Text"])[:80], "url": t["FirstURL"],
                        "snippet": strip_html(t["Text"])[:300], "source": "duckduckgo"})
    return out[:limit]


def wikipedia(q: str, limit: int = 4) -> list[dict]:
    for lang, base in (("ko", "https://ko.wikipedia.org/w/api.php"), ("en", "https://en.wikipedia.org/w/api.php")):
        url = (base + "?action=query&format=json&list=search&srlimit=" + str(limit)
               + "&srsearch=" + urllib.parse.quote(q))
        st, raw, _ = _get(url)
        if st != 200:
            continue
        try:
            hits = json.loads(_text(raw)).get("query", {}).get("search") or []
        except Exception:                         # noqa: BLE001
            continue
        out = []
        for h in hits:
            title = h.get("title") or ""
            out.append({"title": title,
                        "url": base.replace("/w/api.php", "/wiki/") + urllib.parse.quote(title.replace(" ", "_")),
                        "snippet": strip_html(h.get("snippet") or "")[:300],
                        "source": "wikipedia-" + lang})
        if out:
            return out
    return []


def google_news(q: str, limit: int = 6) -> list[dict]:
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q)
           + "&hl=ko&gl=KR&ceid=KR:ko")
    st, raw, _ = _get(url, accept="application/rss+xml,application/xml")
    if st != 200:
        return []
    xml = _text(raw)
    items = re.findall(r"(?s)<item>(.*?)</item>", xml)[:limit]
    out = []
    for it in items:
        def tag(name):
            m = re.search(r"(?s)<" + name + r"[^>]*>(.*?)</" + name + ">", it)
            return strip_html(m.group(1)) if m else ""
        title, link, pub = tag("title"), tag("link"), tag("pubDate")
        if not title:
            continue
        snip = strip_html(tag("description"))[:300]
        if snip.startswith("<") or "</a>" in snip:
            snip = strip_html(re.sub(r"<[^>]*>", " ", snip))
        # 구글뉴스 description 은 제목+언론사 반복인 경우가 많다 → 제목과 같으면 비운다.
        t_clean = strip_html(title)
        if snip.replace(" ", "") in t_clean.replace(" ", "") or t_clean.replace(" ", "") in snip.replace(" ", ""):
            snip = ""
        out.append({"title": strip_html(title)[:160], "url": link, "snippet": snip,
                    "published": pub, "source": "google-news"})
    return out


def search(q: str, limit: int = 8, with_pages: bool = True) -> dict:
    """여러 소스를 합쳐 근거 목록을 만든다 — 중복 URL 제거, 최신 뉴스 먼저."""
    items: list[dict] = []
    for fn in (ddg_instant, wikipedia, google_news):
        try:
            items += fn(q, limit=limit)
        except Exception:                         # noqa: BLE001
            continue
    seen, uniq = set(), []
    for it in items:
        u = (it.get("url") or "").strip()
        if not u or u in seen:
            continue
        seen.add(u)
        uniq.append(it)
    news = [x for x in uniq if x.get("source") == "google-news"]
    rest = [x for x in uniq if x.get("source") != "google-news"]
    uniq = (news[:3] + rest)[:limit]
    pages = []
    if with_pages:
        # Google News 링크는 구글 리디렉터라 본문이 'Google 뉴스'만 나온다 → 위키·DDG 페이지만 읽는다.
        for it in [x for x in uniq if x.get("source") != "google-news"][:2]:
            if not it.get("url", "").startswith("http"):
                continue
            if "news.google.com" in it["url"]:
                continue
            p = page_text(it["url"], 3000)
            if p.get("ok"):
                pages.append({"url": it["url"], "chars": p["chars"], "text": p["text"]})
    return {"ok": bool(uniq), "query": q, "at": now_kst().isoformat(timespec="seconds"),
            "items": uniq, "pages": pages,
            "sources": sorted({x.get("source", "") for x in uniq})}


def brief(q: str, res: dict | None = None) -> str:
    """모델 프롬프트에 넣는 근거 블록 — 출처·게시일을 함께 적는다."""
    res = res or search(q)
    if not res.get("items"):
        return ("[실시간 근거] 이번 조회에서 열린 출처가 없습니다. 확인되지 않은 숫자·일정은 "
                "'확인 필요'로 두고 답합니다.")
    lines = ["[실시간 근거 — " + res["at"] + " 조회 · 아래 출처에 있는 내용만 사실로 씁니다]"]
    for i, it in enumerate(res["items"], 1):
        lines.append(f"{i}. {it.get('title', '')} — {it.get('snippet', '')[:220]}")
        lines.append(f"   출처: {it.get('url', '')}" + (f" · {it['published']}" if it.get("published") else ""))
    for p in res.get("pages") or []:
        lines.append(f"[본문 발췌] {p['url']}\n{p['text'][:900]}")
    lines.append("[규칙] 출처에 없는 가격·일정·수치·순위는 쓰지 않는다. 확인 안 되면 '확인 필요'.")
    return "\n".join(lines)


def answer(q: str, *, use_ai: bool = True) -> dict:
    """근거 + MoA(다중 모델 합의) 답변. AI가 막히면 근거 목록만 돌려준다."""
    res = search(q)
    out = {"ok": True, "query": q, "at": res["at"], "items": res["items"],
           "sources": res["sources"], "page_chars": sum(p["chars"] for p in res.get("pages") or []),
           "answer": "", "engine": "", "grounded": bool(res["items"])}
    if not use_ai:
        return out
    ctx = brief(q, res)
    sys_p = ("너는 근거 기반 리서처다. 주어진 [실시간 근거]에 있는 내용만 사실로 쓰고, "
             "근거에 없으면 '확인 필요'라고 쓴다. 출처 URL을 문장 끝에 붙인다.")
    prompt = ctx + "\n\n[질문] " + q + "\n[요청] ① 한 줄 결론 ② 근거 3개(출처 포함) ③ 지금 할 행동 2개."
    try:
        import factory_engines as FE
        r = FE.supercompute(prompt, system=sys_p, max_tokens=900)
        txt = (r or {}).get("text") or (r or {}).get("answer") or ""
        if txt:
            out["answer"] = txt.strip()
            out["engine"] = str((r or {}).get("badge") or (r or {}).get("engine") or "ensemble")
    except Exception as exc:                      # noqa: BLE001 - AI가 막혀도 근거는 남긴다
        out["ai_error"] = f"{type(exc).__name__}: {exc}"[:160]
    if not out["answer"]:
        try:
            import factory_engines as FE
            r = FE.ask(prompt, system=sys_p)
            out["answer"] = str((r or {}).get("text") or "").strip()
            out["engine"] = str((r or {}).get("engine") or "single")
        except Exception:                         # noqa: BLE001
            pass
    return out


def save(entry: dict) -> None:
    hist = []
    try:
        with open(OUT, encoding="utf-8") as f:
            hist = (json.load(f) or {}).get("items") or []
    except Exception:                             # noqa: BLE001
        hist = []
    hist = ([entry] + hist)[:30]
    os.makedirs(DATA, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "updated_at": now_kst().isoformat(timespec="seconds"),
                   "note": "실시간 웹 그라운딩 기록 — 공개·무료 소스만. 출처 없는 문장은 만들지 않는다.",
                   "items": hist}, f, ensure_ascii=False, indent=2)


def main() -> int:
    ap = argparse.ArgumentParser(description="실시간 웹 그라운딩(공개·무료 소스)")
    ap.add_argument("--query", default="")
    ap.add_argument("--url", default="")
    ap.add_argument("--answer", action="store_true", help="MoA 근거 답변까지 생성")
    ap.add_argument("--dry-run", action="store_true", help="조회만 하고 AI 호출·저장 안 함")
    args = ap.parse_args()

    if args.url:
        p = page_text(args.url, 6000)
        print(json.dumps(p, ensure_ascii=False, indent=1)[:4000])
        return 0 if p.get("ok") else 1
    if not args.query.strip():
        ap.error("--query 또는 --url 이 필요합니다")

    if args.answer and not args.dry_run:
        out = answer(args.query, use_ai=True)
        save({"query": args.query, "at": out["at"], "grounded": out["grounded"],
              "sources": out["sources"], "items": len(out["items"]),
              "answer_chars": len(out["answer"]), "engine": out["engine"]})
        print(json.dumps(out, ensure_ascii=False, indent=1)[:6000])
        return 0 if out.get("ok") else 1

    res = search(args.query)
    print(brief(args.query, res))
    print("\n[sources] " + ", ".join(res["sources"]) + f" · items {len(res['items'])}")
    if not args.dry_run:
        save({"query": args.query, "at": res["at"], "grounded": res["ok"],
              "sources": res["sources"], "items": len(res["items"]), "mode": "search"})
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

# ── 캐시 — 회차마다 같은 주제를 다시 조회해 시간을 쓰지 않는다(기본 60분) ──────────────
CACHE = os.path.join(DATA, "web-grounding-cache.json")


def cached_brief(topic: str, ttl_min: int = 60, limit: int = 4) -> str:
    """같은 주제는 TTL 동안 캐시된 근거를 쓴다. 실패하면 빈 문자열(카드는 그대로 만든다)."""
    topic = (topic or "").strip()
    if not topic:
        return ""
    try:
        cache = json.load(open(CACHE, encoding="utf-8"))
        if not isinstance(cache, dict):
            cache = {}
    except Exception:                             # noqa: BLE001
        cache = {}
    key = re.sub(r"\s+", " ", topic)[:80]
    hit = cache.get(key) or {}
    try:
        age = (now_kst() - datetime.fromisoformat(hit.get("at", ""))).total_seconds() / 60
    except Exception:                             # noqa: BLE001
        age = 1e9
    if hit.get("brief") and age < ttl_min:
        return hit["brief"]
    try:
        res = search(topic, limit=limit, with_pages=False)
        if not res.get("items"):
            return ""
        b = ("\n\n**🌐 실시간 근거(" + res["at"][:16] + " 조회 · 공개 소스)**\n"
             + "\n".join(f"- [{it['title'][:70]}]({it['url']}) " + (it.get("published") or "")
                          for it in res["items"][:limit])
             + "\n> 위 출처에 없는 가격·일정·수치는 '확인 필요'로 둡니다.")
    except Exception:                             # noqa: BLE001
        return ""
    cache[key] = {"at": res["at"], "brief": b}
    try:
        os.makedirs(DATA, exist_ok=True)
        json.dump(dict(list(cache.items())[-40:]), open(CACHE, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    except Exception:                             # noqa: BLE001
        pass
    return b
