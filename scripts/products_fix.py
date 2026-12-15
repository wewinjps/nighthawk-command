#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""📦 내 상품 보완 요청 → 재발행 큐 (무인 회차 · 크레딧 0원)

대표 지시(2026-12-16 #41363 · #41376 · #41387)
  "클릭해서 들어가서 수정할 거 적는 공간 … 한 개 확인하고 보완 사항 적어 조치할 수 있게."
  "크레딧 소모 때문에 자체 애들이 최대한 기능을 하게." "그래도 연동해서 24시간 감시해."

무엇을 하나 (회차마다 한 번 · 사람 손 0)
  ① 앱(대빵·믿음·나이트·새벽)에서 보낸 보완 요청을 donjul-api 에서 읽는다.
     GET  https://donjul-api.onrender.com/api/products/fix-status      (공개 · 메모는 안 준다)
  ② 아직 'open' 인 건은 그 서버에 다시 1차 보완을 부탁한다(자체 AI/규칙, 서버가 처리).
     POST https://donjul-api.onrender.com/api/products/fix-retry  {id}
  ③ 'auto_fixed'(자체 보완 완료) 건은 **이미 만든 보완안**을 data/pending-publish.json 의
     재발행 큐에 카드로 넣는다. 같은 요청은 fix_request_id 로 한 번만 넣는다(중복 금지).
     → 앱 화면은 그 카드가 큐에 보이면 '🔄 자동 재발행 대기'로 표시한다.
  ④ 무인 공장이 손댈 수 없는 것(escalate)은 건드리지 않는다 — 1시간 감시(check.sh)가 피클에게 올린다.

원칙
  · 없는 사실을 만들지 않는다 — 서버가 만든 보완안(revised_title/body)만 옮긴다.
  · 메모(대표가 쓴 사적인 글)는 이 스크립트도 저장하지 않는다. 서버도 공개 응답에 넣지 않는다.
  · 같은 요청을 두 번 큐에 넣지 않는다. 큐가 커지지 않게 회차당 최대 MAX_CARDS 건.
  · 네트워크가 죽어도 회차는 멈추지 않는다(종료코드 0, 요약만 남긴다).

사용
    python3 scripts/products_fix.py                # 회차에 한 번
    python3 scripts/products_fix.py --dry-run      # 큐에 쓰지 않고 무엇이 들어갈지만 본다
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))
API = os.environ.get("PRODUCTS_API") or "https://donjul-api.onrender.com"
UA = "PickleProductsFix/1.0 (+nighthawk-command)"

QUEUE_FILE = os.path.join(DATA, "pending-publish.json")
OUT_FILE = os.path.join(DATA, "products-fix.json")
BANK_FILE = os.path.join(DATA, "production-bank.json")   # 생산 창고 — 4개 앱 '📦 내 상품' 이 함께 읽는다

MAX_CARDS = 5                 # 회차당 큐에 넣는 최대 건수
MAX_RETRY = 3                 # 회차당 서버 재시도(1차 보완) 최대 건수
RETRY_AFTER_MIN = 8           # 접수 후 이만큼 지난 'open' 만 재시도(방금 접수한 건 서버가 이미 시도함)
KEEP_DONE_DAYS = 14           # products-fix.json 에 남기는 지난 기록(일)

# 앱 → 재발행 카드의 카테고리(생산·발행 예산 분류와 같은 칸을 쓴다)
CAT_OF_APP = {"daebbang": "storefront", "faith": "content", "nighthawk": "affiliate", "dawn": "growth"}
NAME_OF_APP = {"daebbang": "대빵 AI", "faith": "믿음 AI", "nighthawk": "나이트호크", "dawn": "새벽엔진"}
EMOJI_OF_APP = {"daebbang": "📦", "faith": "🤖", "nighthawk": "🛰", "dawn": "🌅"}
PLATFORM_OF_APP = {"daebbang": "스마트스토어", "faith": "사이트 작업", "nighthawk": "사이트 작업", "dawn": "사이트 작업"}

# 대기 카드의 '올릴 곳' → 분야 (채널 소유권 우선 · js/products-space.js 와 같은 규칙)
PLATFORM_FIELD = {
    "네이버 블로그": "faith", "티스토리": "faith", "Blogger": "faith", "Blogspot 영문": "faith",
    "Medium": "faith", "Telegraph": "faith", "DEV.to": "faith", "Hashnode": "faith",
    "유튜브": "nighthawk", "유튜브 업로드": "nighthawk", "유튜브 쇼츠": "nighthawk", "인스타그램": "nighthawk",
    "인스타 릴스": "nighthawk", "틱톡": "nighthawk", "페이스북": "nighthawk", "스레드": "nighthawk",
    "핀터레스트": "nighthawk", "X": "nighthawk",
    "공모전 접수": "dawn", "제안 메일": "dawn", "메일": "dawn",
    "스마트스토어": "daebbang", "네이버 스마트스토어": "daebbang", "Gumroad": "daebbang",
    "크티": "daebbang", "그로블": "daebbang", "부크크": "daebbang", "유페이퍼": "daebbang",
    "리틀리": "daebbang", "마플샵": "daebbang",
    "Devpost": "dawn", "Chroma Awards": "dawn", "미디어스탯 공모": "dawn", "Flick": "dawn", "크몽": "dawn",
}
CAT_FIELD = {"storefront": "daebbang", "brief": "faith", "contest": "dawn", "growth": "dawn",
             "youtube": "nighthawk", "coupang": "nighthawk", "affiliate": "nighthawk"}
BLOG_HINT = re.compile(r"블로그|SEO|가이드|웹툴|칼럼")


def _field_of_card(it: dict) -> str:
    """카드 → 분야. ① 표식 ② 올릴 채널의 주인 ③ 카테고리 ④ content 는 글 성격으로 가른다."""
    f = str(it.get("field") or "").strip().lower()
    if f:
        return {"night": "nighthawk"}.get(f, f)
    pf = PLATFORM_FIELD.get(str(it.get("platform") or "").strip())
    if pf:
        return pf
    cat = str(it.get("category") or "")
    if cat == "content":
        blob = " ".join(str(it.get(k) or "") for k in ("track", "kind", "title"))
        return "faith" if BLOG_HINT.search(blob) else "daebbang"
    return CAT_FIELD.get(cat, "")


def write_bank(queue: dict, when: datetime) -> dict:
    """생산 창고(production-bank.json) — 앱 화면이 '대기' 목록을 이 파일에서도 읽을 수 있게 내보낸다.

    사적인 글(메모)은 넣지 않는다. 분야 귀속은 카드에 적힌 값/채널 소유권으로만 정한다.
    """
    out = []
    for it in (queue.get("items") or []):
        if not isinstance(it, dict):
            continue
        if str(it.get("status") or "") in ("완료", "종결", "폐기"):
            continue
        f = _field_of_card(it)
        if not f:
            continue
        out.append({
            "id": it.get("id") or "",
            "field": f,
            "app": NAME_OF_APP.get(f, f),
            "title": it.get("title") or "",
            "status": "자체 보완 재발행" if it.get("fix_request_id") else str(it.get("status") or "대기"),
            "platform": it.get("platform") or "",
            "category": it.get("category") or "",
            "created_at": it.get("created_at") or "",
            "url": it.get("publish_url") or "",
            "fix_request_id": it.get("fix_request_id") or "",
        })
    doc = {"schema": 1, "updated_at": iso(when),
           "rule": ("무인 공장이 만든 카드(대기)를 분야별로 내보낸다. 분야는 카드 표식 → 올릴 채널의 주인 → "
                    "카테고리 순으로 정한다(한 채널은 한 분야). 메모·개인정보는 넣지 않는다."),
           "count": len(out),
           "by_app": {k: sum(1 for x in out if x["field"] == k) for k in ("daebbang", "faith", "nighthawk", "dawn")},
           "items": out[-400:]}
    return doc


def now_kst() -> datetime:
    return datetime.now(KST)


def iso(d: datetime) -> str:
    return d.isoformat(timespec="seconds")


def _read(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def _write(path: str, doc) -> bool:
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, path)
        return True
    except Exception:                                        # noqa: BLE001
        return False


def _get(url: str, timeout: float = 20.0):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": UA,
                                               "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(2_000_000).decode("utf-8"))


def _post(url: str, body: dict, timeout: float = 45.0):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json",
                                          "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(2_000_000).decode("utf-8"))


def _age_min(stamp: str) -> float:
    try:
        at = datetime.fromisoformat(str(stamp))
        if at.tzinfo is None:
            at = at.replace(tzinfo=KST)
        return (now_kst() - at).total_seconds() / 60.0
    except Exception:                                        # noqa: BLE001
        return 1e9


def load_queue() -> dict:
    d = _read(QUEUE_FILE, None)
    if not isinstance(d, dict) or not isinstance(d.get("items"), list):
        d = {"schema": 1, "items": [], "count": 0}
    return d


def already_queued(queue: dict) -> set:
    out = set()
    for it in (queue.get("items") or []):
        if isinstance(it, dict) and it.get("fix_request_id"):
            out.add(str(it["fix_request_id"]))
    return out


def card_from(req: dict, when: datetime) -> dict:
    app = str(req.get("app") or "").strip().lower()
    rid = str(req.get("id") or "")
    title = str(req.get("revised_title") or req.get("item_title") or "").strip()
    body = str(req.get("revised_body") or "").strip()
    url = str(req.get("url") or "").strip()
    head = "[보완 재발행] " + (EMOJI_OF_APP.get(app, "📦") + " " + NAME_OF_APP.get(app, app))
    note = ("자체 보완 요청(%s)으로 만든 재발행 카드입니다.\n"
            "- 원래 항목: %s\n- 원래 링크: %s\n\n[보완안]\n" % (rid, req.get("item_title") or "", url or "(없음)"))
    return {
        "id": "pp-fix-" + rid,
        "created_at": iso(when),
        "status": "대기",
        "platform": PLATFORM_OF_APP.get(app, "사이트 작업"),
        "platform_key": "site",
        "bundle": "📦 내 상품 보완 재발행",
        "category": CAT_OF_APP.get(app, "content"),
        "field": app,                      # 분야 귀속을 카드에 못 박는다(app_count·field_budget 이 이 값을 먼저 읽는다)
        "actor": "피클",
        "made_by": "캡틴",
        "priority": 0,
        "urgent": False,
        "title": title or (head + " 재발행"),
        "body": (note + (body or "(보완안 본문 없음)"))[:12000],
        "tags": ["보완재발행", app],
        "link": url,
        "publish_url": "",
        "how": "무인 회차가 재발행 큐에서 집어 다시 올린다. 올린 뒤에는 원래 링크를 확인한다.",
        "note": "자동 생성 · 같은 요청은 다시 들어오지 않습니다(fix_request_id 중복 방지).",
        "source": "products-fix",
        "source_track": "products-fix",
        "fix_request_id": rid,
        "deadline": "",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="📦 내 상품 보완 요청 → 재발행 큐")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    when = now_kst()

    summary = {"at": iso(when), "ok": False, "fetched": 0, "retried": 0, "queued": 0,
               "auto_fixed": 0, "escalated": 0, "open": 0, "skipped": 0, "error": ""}

    # ① 서버에서 접수 현황(메모 제외)을 읽는다
    try:
        d = _get(API + "/api/products/fix-status")
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as err:
        summary["error"] = "fix-status: %s" % type(err).__name__
        _write(OUT_FILE, {"schema": 1, "updated_at": iso(when), "rule": "보완 요청 재발행", "summary": summary})
        print(json.dumps(summary, ensure_ascii=False))
        return 0

    items = [x for x in (d.get("items") or []) if isinstance(x, dict)]
    summary["fetched"] = len(items)
    summary["auto_fixed"] = sum(1 for x in items if x.get("status") == "auto_fixed")
    summary["escalated"] = sum(1 for x in items if x.get("status") == "escalate")
    summary["open"] = sum(1 for x in items if x.get("status") == "open")

    queue = load_queue()
    queued = already_queued(queue)

    # ② 'open' 은 서버에 1차 보완을 다시 부탁한다(서버가 AI/규칙으로 처리 · 크레딧 0)
    retried = 0
    for x in items:
        if retried >= MAX_RETRY:
            break
        if x.get("status") != "open" or _age_min(x.get("at")) < RETRY_AFTER_MIN:
            continue
        try:
            r = _post(API + "/api/products/fix-retry", {"id": x.get("id")})
            retried += 1
            if isinstance(r, dict) and r.get("status") == "auto_fixed":
                x["status"] = "auto_fixed"
                x["revised_title"] = r.get("revised_title") or ""
                x["revised_body"] = r.get("revised_body") or ""
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError):
            break
    summary["retried"] = retried

    # ③ 'auto_fixed' 을 재발행 큐에 넣는다(회차당 MAX_CARDS, 같은 요청 두 번 금지)
    added = []
    for x in items:
        if summary["queued"] >= MAX_CARDS:
            break
        if x.get("status") != "auto_fixed":
            continue
        rid = str(x.get("id") or "")
        if not rid or rid in queued:
            summary["skipped"] += 1
            continue
        card = card_from(x, when)
        if not a.dry_run:
            queue.setdefault("items", []).append(card)
        queued.add(rid)
        added.append({"id": rid, "app": x.get("app"), "title": card["title"]})
        summary["queued"] += 1

    if added and not a.dry_run:
        items_q = queue.get("items") or []
        queue["items"] = items_q
        queue["count"] = len(items_q)
        queue["pending"] = sum(1 for i in items_q if isinstance(i, dict) and i.get("status") in ("대기", "ready"))
        queue["updated_at"] = iso(when)
        queue["fix_queued_at"] = iso(when)
        if not _write(QUEUE_FILE, queue):
            summary["error"] = "queue write failed"
            summary["queued"] = 0

    # ④ 이번 회차 기록 — 화면·다른 스크립트가 읽는 공개 요약(메모 0건)
    keep = []
    cutoff = when - timedelta(days=KEEP_DONE_DAYS)
    prev = _read(OUT_FILE, {}) or {}
    for row in (prev.get("items") or []):
        if not isinstance(row, dict):
            continue
        try:
            at = datetime.fromisoformat(str(row.get("at")))
            if at.tzinfo is None:
                at = at.replace(tzinfo=KST)
            if at >= cutoff:
                keep.append(row)
        except Exception:                                    # noqa: BLE001
            continue
    by_app = {}
    for x in items:
        k = str(x.get("app") or "?")
        by_app[k] = by_app.get(k, 0) + 1
    doc = {
        "schema": 1,
        "updated_at": iso(when),
        "rule": ("앱에서 온 보완 요청을 서버가 1차 자체 보완(auto_fixed)하고, 무인 회차가 재발행 큐에 넣는다. "
                 "메모(대표가 쓴 글)는 이 파일에도 남기지 않는다."),
        "by_app": by_app,
        "counts": {"open": summary["open"], "auto_fixed": summary["auto_fixed"],
                   "escalated": summary["escalated"], "queued_this_round": summary["queued"]},
        "added": added,
        "items": (keep + [{"id": x.get("id"), "app": x.get("app"), "status": x.get("status"),
                           "at": x.get("at"), "item_title": x.get("item_title"),
                           "revised_title": x.get("revised_title") or "",
                           "queued": str(x.get("id")) in already_queued(queue)}
                          for x in items])[-200:],
        "summary": summary,
    }
    if not a.dry_run:
        _write(OUT_FILE, doc)
        # 생산 창고 — 앱의 📦 내 상품이 pending-publish 와 함께 읽는 공개 파일(메모 0건)
        try:
            _write(BANK_FILE, write_bank(queue, when))
        except Exception:                                    # noqa: BLE001
            pass

    summary["ok"] = not summary["error"]
    print(json.dumps({"ok": summary["ok"], "fetched": summary["fetched"], "retried": summary["retried"],
                      "queued": summary["queued"], "auto_fixed": summary["auto_fixed"],
                      "escalated": summary["escalated"], "open": summary["open"],
                      "added": added, "error": summary["error"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
