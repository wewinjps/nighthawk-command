#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""실적 원장 — '내가 가입한 사이트에 실제로 올린 것'만 센다.

대표 지시(2026-12-14)
  "오늘 실적에 말 그대로 내가 가입된사이트에 물건올린것만 추려서 보고가 되야한다.
   나에게 리포트 이런건 그냥 서버내에서 보고만해야하지 그걸 왜 유출하고 상품화하는데? 다 걸러내라"

규칙
  · 우리 사이트(wewinjps.github.io/nighthawk-command) 페이지 갱신은 실적이 아니다 → 제외.
  · 리포트·보고서·점검·검수·진단 결과는 실적이 아니다 → 제외.
  · 아래 PLATFORMS 에 있는 '대표가 가입한 실제 사이트'에 상품·글·영상·출품작으로
    올라간 것만 센다. 주소가 확인된 것만 넣는다(없으면 근거 없음으로 표시).
  · 순번은 최신순.

쓰는 곳
  · data/results-ledger.json  → 관제판 결과공간(hub.js·results.js)이 읽는다
  · python3 scripts/results_ledger.py            # 오늘 + 최근 7일 원장 생성
"""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))
OUT = os.path.join(DATA, "results-ledger.json")

SELF_HOSTS = ("wewinjps.github.io", "github.com")

# 대표가 가입해 실제로 올리는 곳 — host → (이름, 종류)
PLATFORMS = {
    "gumroad.com": ("Gumroad", "상품"),
    "ctee.kr": ("크티", "상품"),
    "groble.im": ("그로블", "상품"),
    "bookk.co.kr": ("부크크", "상품"),
    "upaper.co.kr": ("유페이퍼", "상품"),
    "kmong.com": ("크몽", "서비스"),
    "marpple.shop": ("마플샵", "상품"),
    "smartstore.naver.com": ("네이버 스마트스토어", "상품"),
    "blog.naver.com": ("네이버 블로그", "글"),
    "tistory.com": ("티스토리", "글"),
    "blogspot.com": ("Blogger", "글"),
    "medium.com": ("Medium", "글"),
    "dev.to": ("DEV.to", "글"),
    "hashnode.dev": ("Hashnode", "글"),
    "hashnode.com": ("Hashnode", "글"),
    "substack.com": ("Substack", "글"),
    "youtube.com": ("유튜브", "영상"),
    "youtu.be": ("유튜브", "영상"),
    "instagram.com": ("인스타그램", "영상"),
    "tiktok.com": ("틱톡", "영상"),
    "facebook.com": ("페이스북", "글"),
    "threads.net": ("스레드", "글"),
    "pinterest.com": ("핀터레스트", "이미지"),
    "x.com": ("X", "글"),
    "twitter.com": ("X", "글"),
    "devpost.com": ("Devpost", "출품"),
    "chromaawards.com": ("Chroma Awards", "출품"),
    "mediastat.or.kr": ("미디어스탯 공모", "출품"),
    "flick.art": ("Flick", "출품"),
    "telegra.ph": ("Telegraph", "글"),
    "pages.dev": ("Cloudflare Pages", "글"),
    "itch.io": ("itch.io", "상품"),
    "payhip.com": ("Payhip", "상품"),
    "etsy.com": ("Etsy", "상품"),
    "redbubble.com": ("Redbubble", "상품"),
    "spreadshirt.com": ("Spreadshirt", "상품"),
    "printful.com": ("Printful", "상품"),
    "amazon.com": ("Amazon KDP", "상품"),
    "litt.ly": ("리틀리", "페이지"),
}

# 실적이 아닌 것 — 내부 보고·점검·리포트
NOT_RESULT = re.compile(r"리포트|보고서|점검|검수|진단|현황|모니터링|분석\s*결과|갱신 완료|생성 완료|커밋 대기|보관|백업")


def now() -> datetime:
    return datetime.now(KST)


def load(name: str, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def host_of(url: str) -> str:
    m = re.match(r"https?://([^/]+)/?", str(url or ""))
    return (m.group(1) if m else "").lower().lstrip("www.")


def platform_of(url: str) -> tuple[str, str] | None:
    h = host_of(url)
    if not h or any(h.endswith(s) for s in SELF_HOSTS):
        return None
    for dom, meta in PLATFORMS.items():
        if h == dom or h.endswith("." + dom):
            return meta
    return None


def kst_date(iso: str) -> str:
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return d.astimezone(KST).strftime("%Y-%m-%d")
    except Exception:
        return str(iso or "")[:10]


def collect() -> list[dict]:
    items: list[dict] = []
    seen: set[str] = set()

    def push(at: str, title: str, url: str, status: str = "", source: str = "", trusted: bool = False) -> None:
        if not url:
            return
        plat = platform_of(url)
        if not plat:
            return
        # trusted: 실제로 외부에 발행된 것이 발행 장부에 기록된 경우 — 제목에 '점검·현황' 같은
        #   단어가 들어갔다는 이유로 실적에서 빠지면 안 된다(2026-12-15).
        if not trusted and NOT_RESULT.search(str(title or "")):
            return
        key = url
        if key in seen:
            return
        seen.add(key)
        name, kind = plat
        items.append({"at": at, "date": kst_date(at), "platform": name, "kind": kind,
                      "title": " ".join(str(title or "").split())[:120], "url": url,
                      "status": status, "source": source})

    # ① 오늘 한 일 기록 — 외부 플랫폼 주소만
    for fn in sorted(os.listdir(os.path.join(DATA, "daily-reports"))) if os.path.isdir(os.path.join(DATA, "daily-reports")) else []:
        if not fn.endswith(".json"):
            continue
        d = load(os.path.join("daily-reports", fn), {}) or {}
        for x in (d.get("done") or []):
            push(x.get("at") or d.get("date") or "", x.get("title"), x.get("link") or "", x.get("status") or "", "기록")
        for x in (d.get("auto") or []):
            push(x.get("at") or d.get("date") or "", x.get("title"), x.get("link") or x.get("url") or "", x.get("status") or "", "자동")

    # ② 라이브 발행 대장 — 외부 채널(external)만
    lp = load("live-published.json", {}) or {}
    for it in (lp.get("items") or []):
        if it.get("type") not in ("external", "backlog"):
            continue
        push(it.get("at") or "", it.get("title"), it.get("url") or "", it.get("verified") and "게시 확인" or "게시", "라이브 대장")

    # ③ 게시 완료 대기열 — publish_url 있는 것만
    pp = load("pending-publish.json", {}) or {}
    for it in (pp.get("items") or []):
        if it.get("status") != "완료":
            continue
        push(it.get("done_at") or it.get("created_at") or "", it.get("title"), it.get("publish_url") or "", "게시 완료", "게시 대기열")

    # ④ 발행 한도 장부 — 모든 실제 발행(유튜브·인스타·페이스북·스레드·블로그·Telegraph·DEV.to)이
    #    성공할 때마다 platform_rate_guard 에 URL 과 함께 남긴다. 이게 가장 빠짐없는 실적 원천이다.
    #    (2026-12-15: 이 경로가 없어서 오늘 올린 인스타·유튜브 글이 원장에서 빠져 있었다.)
    guard = load("platform-rate-guard.json", {}) or {}
    for day, chans in (guard.get("days") or {}).items():
        if not isinstance(chans, dict):
            continue
        for key, row in chans.items():
            if not isinstance(row, dict):
                continue
            for it in (row.get("items") or []):
                if not isinstance(it, dict):
                    continue
                push(it.get("at") or day, it.get("title"), it.get("url") or "", "게시 확인",
                     f"발행 장부({key})", trusted=True)

    items.sort(key=lambda x: str(x["at"]), reverse=True)
    for i, it in enumerate(items, 1):
        it["n"] = i
    return items


def products_registered() -> list[dict]:
    """판매처에 등록되어 실제로 결제 가능한 상품 — 가격 확인일을 등록 근거일로 쓴다."""
    cat = load("purchase-catalog.json", {}) or {}
    out = []
    for p in (cat.get("products") or []):
        m = re.search(r"\d{4}-\d{2}-\d{2}", str(p.get("verified") or ""))
        day = m.group(0) if m else str(cat.get("updated_at") or "")[:10]
        out.append({"date": day, "platform": p.get("store", ""), "kind": "상품",
                    "title": p.get("title", ""), "url": p.get("url", ""), "status": "판매 중",
                    "source": "판매처 등록"})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    a = ap.parse_args()
    items = collect()
    today = now().strftime("%Y-%m-%d")
    since = (now() - timedelta(days=a.days)).strftime("%Y-%m-%d")
    today_items = [x for x in items if x["date"] == today]
    recent = [x for x in items if x["date"] >= since]
    by_platform: dict[str, int] = {}
    for x in recent:
        by_platform[x["platform"]] = by_platform.get(x["platform"], 0) + 1
    # 2026-12-16 대표 지시: "카운팅은 각자 한 것을 각자가 체크" — 플랫폼을 4분야로 나눠 따로 센다.
    try:
        import app_count as AC
        field_of = AC.PLATFORM_TO_FIELD
    except Exception:                                          # noqa: BLE001
        field_of = {}
    by_app: dict[str, dict] = {}
    for x in recent:
        f = field_of.get(str(x.get("platform") or ""))
        if not f:
            continue
        slot = by_app.setdefault(f, {"key": f, "today": 0, "recent": 0, "platforms": {}})
        slot["recent"] += 1
        slot["platforms"][x["platform"]] = slot["platforms"].get(x["platform"], 0) + 1
        if str(x.get("date") or today) == today:
            slot["today"] += 1
    doc = {
        "schema": 2,
        "updated_at": now().isoformat(timespec="seconds"),
        "rule": ("대표가 가입한 실제 사이트(Gumroad·크티·그로블·유튜브·블로그·인스타 등)에 "
                 "상품·글·영상·출품작으로 올라간 것만 실적으로 센다. 우리 사이트 갱신·리포트·점검은 제외."),
        "today": today,
        "today_count": len(today_items),
        "recent_days": a.days,
        "recent_count": len(recent),
        "by_platform": dict(sorted(by_platform.items(), key=lambda kv: -kv[1])),
        "by_app": by_app,
        "by_app_rule": "분야별 실적은 자기 사이트에 올린 것만 센다(합산하지 않는다).",
        "items_today": today_items,
        "items_recent": recent[:200],
        "products": products_registered(),
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(json.dumps({"ok": True, "today": len(today_items), "recent": len(recent),
                      "platforms": doc["by_platform"], "path": os.path.relpath(OUT, ROOT)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
