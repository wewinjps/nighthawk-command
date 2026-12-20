#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""4종 독립 카운팅(App Count) — 각자 자기 것만 센다. (2026-12-16 대표 지시)

대표 지시
  "이제 각자 운영체제로 돌아간다. 카운팅은 지금부터는 각자 한것을 각자가 체크해라."

왜 필요한가
  지금까지는 네 주체의 산출물을 한 숫자로 합쳐 보고했다(합계 39건 · 전체 100%).
  그러면 "대빵이 오늘 몇 건 했나 / 믿음이 몇 건 했나"가 사라지고, 한 곳이 0건이어도
  합계가 채워져 정상처럼 보였다. 이제 분야마다 **자기 채널·자기 카드만** 세어
  by_app 에 따로 남긴다. 합계(total)는 참고용으로만 덧붙인다.

무엇을 세나 (분야별로 따로)
  produced  오늘 만든 카드 수(분야 예산 원장 data/field-budget.json)
  limit     오늘 목표(분야당 상한 — scripts/field_budget.py 의 DAILY_PER_FIELD)
  published 오늘 내 채널에 실제로 올라간 수(data/platform-rate-guard.json 의 내 채널 합)
  listed    내 상품·글이 실제 사이트에 등록된 수(data/results-ledger.json, 채널→분야 매핑)
  pending   내 대기열 카드 수(data/pending-publish.json)
  percent   produced/limit 진행률(분야 자기 기준)

원칙
  · 숫자를 지어내지 않는다 — 위 네 파일에 실제로 적힌 것만 센다.
  · 남의 분야 카드·채널은 절대 내 숫자에 넣지 않는다.
  · 채널 → 분야 매핑의 단일 진실 원천은 scripts/field_budget.py 의 OWNER 다.

사용
    python3 scripts/app_count.py            # 콘솔 표 + data/app-count.json
    python3 scripts/app_count.py --json     # JSON 만
    from app_count import counts           # {by_app: {...}} — 다른 상태 파일에 붙일 때
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))
OUT = os.path.join(DATA, "app-count.json")

sys.path.insert(0, HERE)
try:
    import field_budget as FB
except Exception:                                            # noqa: BLE001
    FB = None

DAILY = int(getattr(FB, "DAILY_PER_FIELD", 10)) if FB is not None else 10   # 분야당 하루 상한(원본: field_budget)

# 실적 원장(results-ledger)의 표시 이름 → 분야. results_ledger.PLATFORMS 이름과 맞춘다.
PLATFORM_FIELD = {
    "대빵": ["Gumroad", "크티", "그로블", "부크크", "유페이퍼", "마플샵", "네이버 스마트스토어",
             "itch.io", "Payhip", "Etsy", "Redbubble", "Spreadshirt", "Printful", "Amazon KDP", "리틀리"],
    "믿음": ["네이버 블로그", "티스토리", "Blogger", "Medium", "DEV.to", "Hashnode", "Substack", "Telegraph", "Cloudflare Pages"],
    "나이트호크": ["유튜브", "인스타그램", "틱톡", "페이스북", "스레드", "핀터레스트", "X"],
    "새벽엔진": ["Devpost", "Chroma Awards", "미디어스탯 공모", "Flick", "크몽"],
}
KEY_OF = {"대빵": "daebbang", "믿음": "faith", "나이트호크": "nighthawk", "새벽엔진": "dawn"}
PLATFORM_TO_FIELD = {p: KEY_OF[k] for k, names in PLATFORM_FIELD.items() for p in names}


def _load(name: str, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            doc = json.load(f)
        return doc if isinstance(doc, type(default)) else default
    except Exception:                                        # noqa: BLE001
        return default


def _field_of_item(it: dict) -> str:
    if not isinstance(it, dict):
        return ""
    f = str(it.get("field") or "")
    if f:
        return (FB.field_of(f) if FB else f) or f
    # 채널 소유권이 카테고리보다 먼저다(2026-12-16 대표 지시: "다른 앱 몫이 섞이면 안 된다").
    #   content 카드라도 네이버 블로그·티스토리에 올라갈 카드는 믿음 몫이고,
    #   youtube/coupang 카드라도 Blogspot 영문에 올라갈 카드는 믿음 몫이다.
    plat = str(it.get("platform") or "").strip()
    pf = PLATFORM_TO_FIELD.get(plat)
    if pf:
        return pf
    cat = str(it.get("category") or "")
    if cat == "content":
        # content 는 대빵(상품)·믿음(블로그)이 나눠 쓴다 — 글 카드는 믿음으로 센다.
        tag = " ".join(str(it.get(k) or "") for k in ("track", "kind", "title"))
        if any(w in tag for w in ("블로그", "SEO", "가이드", "웹툴", "칼럼")):
            return "faith"
        return "daebbang"
    if FB:
        return FB.CATEGORY_FIELD.get(cat, "")
    return ""


def counts(day: str | None = None) -> dict:
    """분야별 독립 카운트. day 를 주면 그 날짜 기준(기본: 오늘, KST)."""
    now = datetime.now(KST)
    day = day or now.strftime("%Y-%m-%d")
    apps = ["daebbang", "faith", "nighthawk", "dawn"]
    out = {k: {"key": k, "name": (FB.name_of(k) if FB else k), "emoji": (FB.emoji_of(k) if FB else ""),
               "limit": DAILY, "produced": 0, "published": 0, "listed": 0, "pending": 0,
               "by_category": {}, "channels": [], "own_only": True} for k in apps}

    # ① 생산 — 분야 예산 원장
    if FB is not None:
        led = FB.load_day(day)
        for k in apps:
            rec = (led.get("fields") or {}).get(k) or {}
            out[k]["produced"] = int(rec.get("used") or 0)
            out[k]["by_category"] = dict(rec.get("by_category") or {})
            out[k]["last_at"] = rec.get("last_at") or ""

    # ② 발행 — 채널 장부(내 채널만). 채널 소유권은 field_budget.OWNER
    guard = _load("platform-rate-guard.json", {})
    rows = ((guard.get("days") or {}).get(day) or {}) if isinstance(guard, dict) else {}
    owner = getattr(FB, "OWNER", {}) if FB else {}
    for ch, row in rows.items():
        if not isinstance(row, dict):
            continue
        f = owner.get(str(ch)) or (FB.field_of(str(ch)) if FB else "")
        if not f or f not in out:
            continue
        # 2026-12-16 수리: 회차 경합으로 count 만 부풀고 items(실제 URL 기록)가 1건인 경우가 있었다
        #   → items 가 있으면 그 수(실제 기록)로 센다. results-ledger(URL 기준)와 같은 숫자가 된다.
        _its = [i for i in (row.get("items") or []) if isinstance(i, dict)]
        n = len(_its) if _its else int(row.get("count") or 0)
        out[f]["published"] += n
        out[f]["channels"].append({"channel": ch, "count": n})

    # ③ 실적(실제 등록·게시) — results-ledger 의 오늘 항목을 분야로 나눈다
    rl = _load("results-ledger.json", {})
    items = []
    if isinstance(rl, dict):
        items = [x for x in (rl.get("items_today") or []) if isinstance(x, dict)]
        if str(rl.get("today") or day) != day:
            items = []
    for it in items:
        f = PLATFORM_TO_FIELD.get(str(it.get("platform") or ""))
        if f in out:
            out[f]["listed"] += 1

    # ④ 대기열 — pending-publish 의 카드(분야 표식 또는 카테고리)
    pend = _load("pending-publish.json", {})
    for it in ([x for x in ((pend.get("items") if isinstance(pend, dict) else []) or []) if isinstance(x, dict)]):
        f = _field_of_item(it)
        if f in out and str(it.get("status") or "") not in ("완료", "게시완료", "접수완료", "종결", "폐기"):
            out[f]["pending"] += 1

    for k in apps:
        row = out[k]
        row["remain"] = max(0, DAILY - int(row["produced"]))
        row["percent"] = round(100 * min(int(row["produced"]), DAILY) / DAILY)
        row["target_reached"] = int(row["produced"]) >= DAILY
        row["progress"] = f"{row['produced']}/{DAILY}"
    return {
        "schema": 1, "day": day, "updated_at": now.isoformat(timespec="seconds"),
        "rule": ("각 분야는 자기 카드·자기 채널만 센다(합산 금지). produced=오늘 만든 카드, "
                 "published=내 채널에 올라간 수, listed=실제 사이트 등록 수, pending=내 대기열."),
        "by_app": out,
        # 참고용 합계 — 판단은 by_app 으로 한다
        "total": {k: sum(out[a][k] for a in apps) for k in ("produced", "published", "listed", "pending", "limit")},
    }


def write(day: str | None = None) -> dict:
    doc = counts(day)
    os.makedirs(DATA, exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, OUT)
    return doc


def status_text(doc: dict) -> str:
    lines = [f"🧾 4종 독립 카운팅 — {doc['day']} (분야별 자기 것만)"]
    for k, r in (doc.get("by_app") or {}).items():
        ch = " · ".join(f"{c['channel']} {c['count']}" for c in r.get("channels") or []) or "발행 0"
        lines.append(f"  {r['emoji']} {r['name']:<6} 생산 {r['progress']} ({r['percent']}%) · "
                     f"발행 {r['published']} · 등록 {r['listed']} · 대기 {r['pending']}")
        lines.append(f"       채널: {ch}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="4종 독립 카운팅")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--day", default="")
    a = ap.parse_args()
    doc = write(a.day or None)
    if a.json:
        print(json.dumps(doc, ensure_ascii=False, indent=1))
    else:
        print(status_text(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
