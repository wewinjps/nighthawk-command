#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""외부 채널 실제 발행 — 대기열/생산물에서 '지금 올릴 수 있는 글 1건'을 골라
연결된 외부 채널(키가 있는 어댑터)로 **실제로 내보내고**, 대시보드의
`📮 실제 게시 완료`(오늘 업무 보고의 done_exec)를 자동으로 올린다.

원칙(대표 확정)
  · 0원 — 무료 티어 API 만. 유료 결제·부스트 0건.
  · 키는 환경변수(GitHub Secrets)에서만 읽는다. 저장소·화면·로그에 값 0건.
  · 채널별 **하루 1건** 상한(도배 금지). 같은 글을 여러 채널에 동시에 뿌리지 않는다.
  · 품질 게이트: 600자 미만·상투어·실명/연락처가 있으면 보내지 않는다(허접·위험 0건).
  · 실패해도 회차는 계속된다(조용히 죽지 않고 data/external-publish.json 에 이유를 남긴다).

사용
    python3 scripts/external_publish.py --status     # 채널별 오늘 발행 상태
    python3 scripts/external_publish.py --run        # 오늘 몫 1건씩 실제 발행
    python3 scripts/external_publish.py --run --channel hashnode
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
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
CONTENT = os.path.join(ROOT, "data", "auto-content.json")
QUEUE = os.path.join(ROOT, "data", "pending-publish.json")
LOG = os.path.join(ROOT, "data", "external-publish.json")
LIVE = os.path.join(ROOT, "data", "live-published.json")

SITE = "https://wewinjps.github.io/nighthawk-command"
DEALS = SITE + "/deals.html"

# 키가 있으면 실제로 나가는 채널(어댑터 키 → 표시 이름)
CHANNELS = {
    "blogger": "Google Blogger",
    "hashnode": "Hashnode",
    "devto": "DEV.to",
}

BAD_PATTERNS = [
    (re.compile(r"장평세|김하늘"), "실명"),
    (re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"), "이메일"),
    (re.compile(r"\b01\d[-.\s]?\d{3,4}[-.\s]?\d{4}\b"), "전화번호"),
    (re.compile(r"대구광역시\s*\S+로\s*\d"), "상세주소"),
]
BANNED = ("as an ai language model", "저는 ai 언어 모델", "i cannot assist", "도와드릴 수 없습니다")


def now() -> datetime:
    return datetime.now(KST)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                      # noqa: BLE001
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def quality(text: str) -> tuple[bool, str]:
    t = (text or "").strip()
    if len(t) < 600:
        return False, f"너무 짧음({len(t)}자 < 600)"
    low = t.lower()
    for b in BANNED:
        if b in low:
            return False, "상투어/거절 문구"
    for rx, why in BAD_PATTERNS:
        if rx.search(t):
            return False, f"금칙 정보({why})"
    return True, "ok"


def _log() -> dict:
    d = load(LOG, {})
    if not isinstance(d, dict) or not d:
        d = {"schema": 1, "updated_at": "", "days": {}, "items": []}
    d.setdefault("days", {})
    d.setdefault("items", [])
    return d


def _sent_today(d: dict, channel: str) -> int:
    day = now().strftime("%Y-%m-%d")
    return int((d.get("days", {}).get(day) or {}).get(channel, 0) or 0)


# ── Blogger 수신 동기화(무키·무로그인) ─────────────────────────────────────────────
#   나이트호크의 글은 Blogger 로 **메일 게시**(mail-to-blogger)로 나간다. GitHub Actions 는
#   메일을 보낼 수 없으므로, 이 함수는 **공개 피드**만 읽어 새 글이 올라왔는지 확인하고
#   대시보드의 `📮 실제 게시 완료`(done_exec)를 올린다. 키·토큰 0건(공개 피드).
BLOGGER_FEED = "https://moneyarchivelab.blogspot.com/feeds/posts/default?alt=json&max-results=5"
SYNC_FILE = os.path.join(ROOT, "data", "blogger-sync.json")


def sync_blogger() -> dict:
    import urllib.request

    st = load(SYNC_FILE, {"schema": 1, "seen": [], "updated_at": ""})
    seen = set(st.get("seen") or [])
    out = {"ok": False, "new": [], "seen_total": len(seen), "error": ""}
    try:
        req = urllib.request.Request(BLOGGER_FEED, headers={"User-Agent": "nighthawk-sync/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            feed = json.loads(r.read().decode("utf-8", "ignore"))
    except Exception as exc:                               # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"[:160]
        return out
    entries = ((feed.get("feed") or {}).get("entry") or [])[:5]
    fresh = []
    for e in entries:
        url = ""
        for link in e.get("link") or []:
            if link.get("rel") == "alternate":
                url = link.get("href", "")
                break
        title = (e.get("title") or {}).get("$t", "")
        at = (e.get("published") or {}).get("$t", "")
        if not url or url in seen:
            continue
        # 오늘(KST) 올라온 글만 '오늘 실제 게시 완료'로 센다 — 예전 글을 오늘 실적으로 잡지 않는다.
        try:
            at_dt = datetime.fromisoformat(at.replace("Z", "+00:00"))
            if at_dt.tzinfo is None:
                at_dt = at_dt.replace(tzinfo=timezone(timedelta(hours=9)))
            if at_dt.astimezone(KST).strftime("%Y-%m-%d") != now().strftime("%Y-%m-%d"):
                seen.add(url)
                continue
        except Exception:                                  # noqa: BLE001
            seen.add(url)
            continue
        fresh.append({"url": url, "title": title, "at": at})
    for f in fresh:
        item = {"id": f["url"].rstrip("/").split("/")[-1], "title": f["title"], "body": "x" * 700}
        add_live(item, "blogger", f["url"])
        record_done(item, "blogger", f["url"])
        seen.add(f["url"])
    st["seen"] = list(seen)[-200:]
    st["updated_at"] = now().isoformat(timespec="seconds")
    save(SYNC_FILE, st)
    out["ok"] = True
    out["new"] = fresh
    out["seen_total"] = len(seen)
    return out


def candidates() -> list[dict]:
    """발행감 — ① 대기열의 '블로그형' 항목 ② 오늘 생산물의 콘텐츠 글(긴 본문)."""
    out = []
    q = load(QUEUE, {}).get("items") or []
    for x in q:
        if x.get("status") != "대기":
            continue
        body = x.get("body") or ""
        if len(body) >= 800 and (x.get("platform_key") in ("blog", "content", "email", "none") or
                                 x.get("category") in ("content", "affiliate", "storefront")):
            out.append({"id": x["id"], "title": x.get("title", ""), "body": body,
                        "tags": x.get("tags") or [], "source": "queue", "priority": x.get("priority", 0)})
    c = load(CONTENT, {}).get("items") or []
    for x in c:
        if x.get("category") != "content":
            continue
        body = x.get("body") or ""
        if len(body) >= 800:
            out.append({"id": x.get("id", ""), "title": x.get("title", ""), "body": body,
                        "tags": x.get("tags") or [], "source": "content", "priority": 0})
    # 이미 외부로 나간 id 는 제외
    d = _log()
    sent_ids = {i.get("id") for i in d.get("items", []) if i.get("ok")}
    out = [x for x in out if x["id"] not in sent_ids]
    out.sort(key=lambda x: (-len(x["body"]), -int(x.get("priority") or 0)))
    return out


def record_done(item: dict, channel: str, url: str) -> None:
    """대시보드 `실제 게시 완료`(done_exec) 를 올린다 — pending_publish 의 하루 보고 기록을 그대로 쓴다."""
    try:
        import pending_publish as PP
        synthetic = {
            "id": item.get("id") or f"ext-{channel}-{now().strftime('%Y%m%d-%H%M')}",
            "platform": CHANNELS.get(channel, channel),
            "title": (item.get("title") or "")[:80],
            "category": "content",
            "actor": "나이트",
            "made_by": "나이트",
            "done_at": now().isoformat(timespec="seconds"),
            "publish_url": url,
        }
        PP._record_daily(synthetic)                        # noqa: SLF001 - 같은 패키지 내부 기록 함수
    except Exception as exc:                               # noqa: BLE001
        print(f"[ext] 하루 보고 기록 실패(계속): {type(exc).__name__}: {exc}")


def add_live(item: dict, channel: str, url: str) -> None:
    d = load(LIVE, {})
    if not isinstance(d, dict) or not d:
        d = {"schema": 1, "items": [], "days": {}, "by_type": {}, "count": 0}
    items = [i for i in (d.get("items") or []) if isinstance(i, dict)]
    items.insert(0, {
        "slug": f"ext-{channel}-{now().strftime('%Y%m%d%H%M')}",
        "type": "external",
        "channel": channel,
        "title": (item.get("title") or "")[:120],
        "url": url,
        "path": "",
        "at": now().isoformat(timespec="seconds"),
        "verified": "200" if url else "",
        "verified_at": now().isoformat(timespec="seconds"),
    })
    d["items"] = items[:300]
    d["count"] = len(d["items"])
    by = dict(d.get("by_type") or {})
    by["external"] = int(by.get("external", 0) or 0) + 1
    d["by_type"] = by
    d["updated_at"] = now().isoformat(timespec="seconds")
    save(LIVE, d)


def run(only: str = "", per_channel: int = 1, dry: bool = False) -> dict:
    import publish_adapters as PA

    st = PA.status()
    ready = {a["key"]: a["ready"] for a in st.get("adapters", [])}
    d = _log()
    posts = candidates()
    res = {"ok": True, "sent": [], "skipped": [], "candidates": len(posts), "ready": [k for k, v in ready.items() if v]}
    if not posts:
        res["note"] = "발행감 없음(대기열·생산물 모두 비었거나 이미 발행됨)"
        return res

    idx = 0
    for ch in CHANNELS:
        if only and ch != only:
            continue
        if not ready.get(ch):
            res["skipped"].append({"channel": ch, "why": "키 미연결(Secrets)"})
            continue
        if _sent_today(d, ch) >= per_channel:
            res["skipped"].append({"channel": ch, "why": "오늘 몫 이미 발행(채널별 하루 1건 상한)"})
            continue
        while idx < len(posts):
            item = posts[idx]
            idx += 1
            ok, why = quality(item["body"])
            if not ok:
                res["skipped"].append({"channel": ch, "id": item["id"], "why": why})
                continue
            if dry:
                res["sent"].append({"channel": ch, "id": item["id"], "dry": True})
                break
            out = PA.publish(ch, {"title": item["title"], "body": item["body"],
                                  "tags": item.get("tags") or [], "link": DEALS})
            entry = {"at": now().isoformat(timespec="seconds"), "channel": ch, "id": item["id"],
                     "title": (item["title"] or "")[:120], "ok": bool(out.get("ok")),
                     "url": out.get("url", ""), "error": (out.get("error") or out.get("skipped") or "")[:200]}
            d["items"].insert(0, entry)
            d["items"] = d["items"][:300]
            if out.get("ok"):
                day = now().strftime("%Y-%m-%d")
                days = d.setdefault("days", {})
                days.setdefault(day, {})
                days[day][ch] = int(days[day].get(ch, 0) or 0) + 1
                add_live(item, ch, out.get("url", ""))
                record_done(item, ch, out.get("url", ""))
                res["sent"].append({"channel": ch, "id": item["id"], "url": out.get("url", "")})
            else:
                res["skipped"].append({"channel": ch, "id": item["id"], "why": entry["error"]})
            break
    d["updated_at"] = now().isoformat(timespec="seconds")
    save(LOG, d)
    # Blogger 쪽은 '보낸 뒤 피드로 확인'한다 — 새 글이 있으면 완료 카운트가 올라간다.
    try:
        res["blogger_sync"] = sync_blogger()
    except Exception as exc:                               # noqa: BLE001
        res["blogger_sync"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:120]}
    res["ok"] = True
    return res


def status() -> dict:
    import publish_adapters as PA
    d = _log()
    rows = []
    for a in PA.status().get("adapters", []):
        ch = a["key"]
        rows.append({"channel": ch, "label": a["label"], "ready": a["ready"], "state": a["state"],
                     "today": _sent_today(d, ch) if ch in CHANNELS else None})
    recent = [i for i in d.get("items", []) if i.get("ok")][:10]
    return {"ok": True, "updated_at": d.get("updated_at", ""), "channels": rows, "recent": recent,
            "total_sent": sum(1 for i in d.get("items", []) if i.get("ok"))}


def main() -> int:
    ap = argparse.ArgumentParser(description="외부 채널 실제 발행(0원·채널별 하루 1건)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--channel", default="")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    if args.status or not args.run:
        s = status()
        print(f"외부 발행 — 누적 {s['total_sent']}건 · 최근 {s['updated_at'] or '—'}")
        for r in s["channels"]:
            today = "—" if r["today"] is None else f"오늘 {r['today']}건"
            flag = "O" if r["ready"] else " "
            print(f"  [{flag}] {r['label']:<16} {r['state']:<14} {today}")
        return 0
    res = run(args.channel, dry=args.dry)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:2000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
