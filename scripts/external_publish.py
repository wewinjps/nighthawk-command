#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""외부 채널 실제 발행 — 대기열/생산물에서 '지금 올릴 수 있는 글 1건'을 골라
연결된 외부 채널(키가 있는 어댑터)로 **실제로 내보내고**, 대시보드의
`📮 실제 게시 완료`(오늘 업무 보고의 done_exec)를 자동으로 올린다.

원칙(대표 확정)
  · 0원 — 무료 티어 API 만. 유료 결제·부스트 0건.
  · 키는 환경변수(GitHub Secrets)에서만 읽는다. 저장소·화면·로그에 값 0건.
  · 채널별 **하루 상한**은 scripts/platform_rate_guard.py 한 곳에서 온다(Blogger 2 · Hashnode 1 · DEV.to 1).
    같은 글을 여러 채널에 동시에 뿌리지 않고, 오늘 이미 같은 문구를 올렸으면 보내지 않는다.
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

import platform_rate_guard as G  # noqa: E402 - 채널별 하루 상한·간격·문구 지문(제재 방지)
# 🧾 Work Contract + 서비스 CTA/UTM (Step 1·2 · 2026-12-19) — 관련 콘텐츠에만 UTM CTA 를 붙인다.
try:
    import work_contract as WC  # noqa: E402
except Exception:                                                  # noqa: BLE001 - 없으면 기존과 동일
    WC = None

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
    "telegraph": "Telegraph(무료·무캡차)",          # 2026-12-13 신규: 0원 즉시 공개
    "cloudflare_pages": "Cloudflare Pages",        # 2026-12-20 신규: 무료 정적 호스팅 이중 노출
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
DEVTO_FEED = "https://dev.to/feed/moneyarchivelab"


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
        # 메일 게시로 실제 올라간 글도 한도 장부에 잡아 둔다 — 오늘 몇 건 나갔는지가 상한 계산에 쓰인다.
        try:
            G.record("blogger", item["id"], f["title"], f["title"], f["url"], source=f["url"])
        except Exception:                                  # noqa: BLE001
            pass
        seen.add(f["url"])
    st["seen"] = list(seen)[-200:]
    st["updated_at"] = now().isoformat(timespec="seconds")
    save(SYNC_FILE, st)
    out["ok"] = True
    out["new"] = fresh
    out["seen_total"] = len(seen)
    return out


def sync_devto() -> dict:
    """DEV.to 수입 동기화(무키) — 우리 피드를 RSS 로 가져가 게시한 글을 실제 실적으로 센다.

    왜 무키인가
      DEV.to 는 프로필에서 RSS 자동수입(https://dev.to/dashboard/feed_imports)으로 우리
      feed.xml 을 구독한다. API 키는 화면 노출 우려가 있어 쓰지 않는다(대표 방침 2026-12-12).
      대신 DEV.to 가 공개한 작성자 피드(https://dev.to/feed/moneyarchivelab)를 읽어,
      오늘 올라온 글을 `📮 실제 게시 완료`·한도 장부·원장에 그대로 남긴다.
    """
    import urllib.request
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime

    st_file = os.path.join(ROOT, "data", "devto-sync.json")
    st = load(st_file, {"schema": 1, "seen": [], "updated_at": ""})
    seen = set(st.get("seen") or [])
    out = {"ok": False, "new": [], "seen_total": len(seen), "error": ""}
    try:
        req = urllib.request.Request(DEVTO_FEED, headers={"User-Agent": "nighthawk-sync/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            root = ET.fromstring(r.read())
    except Exception as exc:                              # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"[:160]
        return out
    fresh = []
    for it in (root.findall("./channel/item") or [])[:10]:
        url = (it.findtext("link") or "").strip()
        title = (it.findtext("title") or "").strip()
        pub = (it.findtext("pubDate") or "").strip()
        if not url or url.rstrip("/") == "https://dev.to/moneyarchivelab":
            continue
        if url in seen:
            continue
        try:
            at_dt = parsedate_to_datetime(pub)
            if at_dt.tzinfo is None:
                at_dt = at_dt.replace(tzinfo=timezone.utc)
            if at_dt.astimezone(KST).strftime("%Y-%m-%d") != now().strftime("%Y-%m-%d"):
                seen.add(url)
                continue
        except Exception:                                  # noqa: BLE001
            seen.add(url)
            continue
        fresh.append({"url": url, "title": title, "at": pub})
    for f in fresh:
        item = {"id": f["url"].rstrip("/").split("/")[-1], "title": f["title"], "body": "x" * 700}
        add_live(item, "devto", f["url"])
        record_done(item, "devto", f["url"])
        try:
            G.record("devto", item["id"], f["title"], f["title"], f["url"], source=f["url"])
        except Exception:                                  # noqa: BLE001
            pass
        seen.add(f["url"])
    st["seen"] = list(seen)[-200:]
    st["updated_at"] = now().isoformat(timespec="seconds")
    save(st_file, st)
    out["ok"] = True
    out["new"] = fresh
    out["seen_total"] = len(seen)
    return out


def _publish_gate_ok(x: dict) -> bool:
    """2트랙 검수 관문 (2026-12-18 #49916·#49930) — 공장 초안을 피클 검수 없이 곧바로 외부 발행하지 않는다.

    · 피클이 직접 검수·수정한 항목(pickle_reviewed: true) → 대표 추가 승인 없이 바로 발행.
    · 일반 0원 디지털(가이드·제휴·블로그) 트랙 중 품질 3단 검수(90점+·교차검수) 정예 → 바로 발행.
    · 그 외(공모전·유료/브랜드 중요 트랙·정예 미달 초안) → false(대기(피클검수)로만 적재).
    """
    try:
        import pending_publish as PP
        return bool(PP.publish_allowed(x))
    except Exception:                                     # noqa: BLE001 - 관문 확인 불가 = 발행 안 함(보수적)
        return False


def candidates() -> list[dict]:
    """발행감 — ① 대기열의 '블로그형' 항목 ② 오늘 생산물의 콘텐츠 글(긴 본문)."""
    out = []
    q = load(QUEUE, {}).get("items") or []
    try:
        import aurora_product_gate as _APG
    except Exception:                                     # noqa: BLE001 - 게이트가 없어도 기존 잠금은 그대로 돈다
        _APG = None
    for x in q:
        # 2026-12-20: queue_reverify 가 2단계 재검증 뒤 'ready'(발행 대기열 최우선 후보)로 올린
        #   카드를 후보에서 빼먹고 있었다(필터가 '대기'만 봐서 외부 발행 후보가 0건으로 굳음).
        if x.get("status") not in ("대기", "ready"):
            continue
        # 🏆 공모전 승인 잠금 — 대표 승인이 기록되기 전에는 외부 발행 후보에 올리지 않는다.
        #   (#49434) 다만 0원·저위험 디지털 상품은 aurora_productization 게이트가 APPROVED_AUTO 로
        #   판정하면 승인 대기 없이 바로 발행 후보에 올린다(공모전·유료·계약은 그대로 잠금).
        if x.get("approval_required") is True or str(x.get("category") or "") == "contest":
            if str(x.get("category") or "") == "contest" or _APG is None:
                continue
            try:
                if _APG.evaluate_card(x).get("decision") != "APPROVED_AUTO":
                    continue
            except Exception:                             # noqa: BLE001 - 판정 실패는 보수적(잠금 유지)
                continue
        # 2026-12-18 #49916·#49930 — 피클 검수(pickle_reviewed) 또는 정예 품질 통과분만 후보로 올린다.
        if not _publish_gate_ok(x):
            continue
        body = x.get("body") or ""
        # '제안 메일' 카드는 사람이 메일로 보내는 문안이다 — 공개 블로그에 그대로 올리면
        # 받는 곳·제안 내용이 공개된다. 그래서 외부 발행 후보에서 뺀다(2026-12-15).
        if x.get("platform_key") == "email" or x.get("category") == "growth":
            continue
        if len(body) >= 800 and (x.get("platform_key") in ("blog", "content", "none") or
                                 x.get("category") in ("content", "affiliate", "storefront")):
            out.append({"id": x["id"], "title": x.get("title", ""), "body": body,
                        "tags": x.get("tags") or [], "source": "queue", "priority": x.get("priority", 0),
                        "image": x.get("image") or "", "category": x.get("category") or "",
                        "cta": x.get("cta") or [], "link": x.get("link") or "",
                        "job_id": x.get("job_id") or "", "factory_id": x.get("factory_id") or "",
                        "expected_value": x.get("expected_value") or 0, "stage": x.get("stage") or ""})
    c = load(CONTENT, {}).get("items") or []
    for x in c:
        if x.get("category") != "content":
            continue
        # 2026-12-18 #49916·#49930 — 공장이 방금 찍은 초안(auto-content)은 피클 검수(pickle_reviewed) 또는
        #   정예 품질(90점+·교차검수) 통과분만 바로 발행한다. 아니면 대기열의 '대기(피클검수)'로 가야 한다.
        if not _publish_gate_ok(x):
            continue
        body = x.get("body") or ""
        if len(body) >= 800:
            out.append({"id": x.get("id", ""), "title": x.get("title", ""), "body": body,
                        "tags": x.get("tags") or [], "source": "content", "priority": 0,
                        "image": x.get("image") or "", "category": x.get("category") or "",
                        "cta": x.get("cta") or [], "link": x.get("link") or "",
                        "job_id": x.get("job_id") or "", "factory_id": x.get("factory_id") or "",
                        "expected_value": x.get("expected_value") or 0, "stage": x.get("stage") or ""})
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
        "job_id": item.get("job_id") or "",
        "funnel_url": item.get("_funnel_url") or "",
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
        if not dry:
            d["updated_at"] = now().isoformat(timespec="seconds")
            save(LOG, d)
        return res

    idx = 0
    for ch in CHANNELS:
        if only and ch != only:
            continue
        if not ready.get(ch):
            res["skipped"].append({"channel": ch, "why": "키 미연결(Secrets)"})
            continue
        # 하루 상한은 플랫폼 안전 한도표에서 가져온다(2026-12-15 수정).
        #   예전에는 '회차당 1건'과 '하루 상한'을 같은 변수(limit)로 써서, 한 번 보내면 그 채널은
        #   그날 내내 '오늘 몫 이미 발행'으로 건너뛰었다 → 하루 실제 발행량이 채널당 1건에 묶여
        #   "실제 올린 양"이 늘지 않았다(대표 지적). 이제 둘을 따로 센다:
        #     회차당(per_channel, 기본 1건) · 하루 상한(daily_cap, 예: Telegraph 5 · Blogger 4)
        #   간격(gap_min)과 같은 문구 중복은 G.check 가 그대로 막는다(제재 방지 유지).
        c_cap = G.cap(ch)
        # 2026-12-24: 중단(paused / daily 0) 채널은 per_channel 폴백으로 새지 않게 먼저 막는다.
        if c_cap.get("paused") or (c_cap.get("daily") is not None and int(c_cap.get("daily") or 0) <= 0):
            res["skipped"].append({"channel": ch, "why": c_cap.get("paused_reason") or "발행 중단(일일 상한 0건)"})
            continue
        daily_cap = int(c_cap.get("daily") or per_channel)
        per_run = max(1, int(per_channel))
        sent_now = 0
        while idx < len(posts) and sent_now < per_run:
            if _sent_today(d, ch) >= daily_cap:
                res["skipped"].append({"channel": ch, "why": f"오늘 상한 도달({_sent_today(d, ch)}/{daily_cap}건) — 내일 다시"})
                break
            item = posts[idx]
            idx += 1
            ok, why = quality(item["body"])
            if not ok:
                res["skipped"].append({"channel": ch, "id": item["id"], "why": why})
                continue
            verdict = G.check(ch, item["title"], item["body"], source=item["id"],
                              category=str(item.get("category") or ""))
            if not verdict.get("ok"):
                res["skipped"].append({"channel": ch, "id": item["id"], "why": verdict.get("reason", "")})
                continue
            # ── Step 1 (2026-12-19): 관련성 높은 콘텐츠에만 서비스 CTA + 추적 UTM 링크 ──
            #   · 관련 없는 일반 콘텐츠: 아무것도 넣지 않는다(억지 광고 CTA 0건).
            #   · UTM: utm_source/medium/campaign/content + service/job_id/factory_id (개인정보 0건).
            #   · 품질 게이트·중복 지문(G.check/G.record)은 원본 body 그대로 — 삽입 뒤 문구가 달라도
            #     중복 판정에는 영향이 없게 한다.
            svc = WC.service_for_item(item) if WC is not None else ""
            job_id = str(item.get("job_id") or "")
            factory_id = str(item.get("factory_id") or "")
            tracked = ""
            body_send = item["body"]
            if WC is not None and svc:
                tracked = WC.build_utm_url(svc, source=ch, medium="article", campaign="funnel",
                                           content=str(item["id"])[-24:],
                                           job_id=job_id or str(item["id"]), factory_id=factory_id)
                body_send = item["body"] + WC.cta_block_for(svc, tracked)
            link_send = tracked or (item.get("link") or DEALS)
            if dry:
                res["sent"].append({"channel": ch, "id": item["id"], "dry": True,
                                    "service": svc, "funnel_url": tracked, "cta_added": bool(tracked)})
                sent_now += 1
                break
            out = PA.publish(ch, {"title": item["title"], "body": body_send,
                                  "tags": item.get("tags") or [],
                                  "link": link_send,
                                  "image": item.get("image") or "",
                                  "category": item.get("category") or "",
                                  "cta": item.get("cta") or []})
            # RSS 자동수입 대기(DEV.to)는 실패가 아니라 '차례를 기다리는 중'이다 — 알림(파이프 경보)을
            #   울리지 않도록 error 가 아니라 note 로 남긴다(2026-12-20).
            _skipnote = str(out.get("skipped") or "")
            _pending = (not out.get("ok")) and ("RSS 자동수입 대기" in _skipnote)
            entry = {"at": now().isoformat(timespec="seconds"), "channel": ch, "id": item["id"],
                     "title": (item["title"] or "")[:120], "ok": bool(out.get("ok")),
                     "url": out.get("url", ""),
                     "error": "" if _pending else (out.get("error") or out.get("skipped") or "")[:200]}
            if _pending:
                entry["note"] = _skipnote[:200]
            if svc:
                entry.update({"service": svc, "job_id": job_id, "factory_id": factory_id,
                              "funnel_url": tracked})
            d["items"].insert(0, entry)
            d["items"] = d["items"][:300]
            if out.get("ok"):
                day = now().strftime("%Y-%m-%d")
                days = d.setdefault("days", {})
                days.setdefault(day, {})
                days[day][ch] = int(days[day].get(ch, 0) or 0) + 1
                # 플랫폼 한도 장부에도 기록 — 다음 실행부터 상한·간격이 걸린다.
                try:
                    G.record(ch, item["id"], item["title"], item["body"], out.get("url", ""), source=item["id"])
                except Exception as exc:                   # noqa: BLE001
                    print(f"[ext] 한도 장부 기록 실패(계속): {type(exc).__name__}: {exc}")
                item["_funnel_url"] = tracked
                add_live(item, ch, out.get("url", ""))
                record_done(item, ch, out.get("url", ""))
                res["sent"].append({"channel": ch, "id": item["id"], "url": out.get("url", "")})
                sent_now += 1
            else:
                # 실패는 그 채널의 키·권한 문제일 가능성이 크다 — 이번 회차는 더 시도하지 않는다.
                res["skipped"].append({"channel": ch, "id": item["id"], "why": entry["error"]})
                break
    d["updated_at"] = now().isoformat(timespec="seconds")
    save(LOG, d)
    # Blogger 쪽은 '보낸 뒤 피드로 확인'한다 — 새 글이 있으면 완료 카운트가 올라간다.
    try:
        res["blogger_sync"] = sync_blogger()
    except Exception as exc:                               # noqa: BLE001
        res["blogger_sync"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:120]}
    # DEV.to 는 RSS 자동수입으로 나가므로, 올라온 글을 공개 피드에서 되읽어 실적으로 남긴다.
    try:
        res["devto_sync"] = sync_devto()
    except Exception as exc:                               # noqa: BLE001
        res["devto_sync"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:120]}
    res["ok"] = True
    return res


def status() -> dict:
    import publish_adapters as PA
    d = _log()
    rows = []
    for a in PA.status().get("adapters", []):
        ch = a["key"]
        rows.append({"channel": ch, "label": a["label"], "ready": a["ready"], "state": a["state"],
                     "cap": G.cap(ch).get("daily"),
                     "today": _sent_today(d, ch) if ch in CHANNELS else None})
    recent = [i for i in d.get("items", []) if i.get("ok")][:10]
    return {"ok": True, "updated_at": d.get("updated_at", ""), "channels": rows, "recent": recent,
            "total_sent": sum(1 for i in d.get("items", []) if i.get("ok"))}


def main() -> int:
    ap = argparse.ArgumentParser(description="외부 채널 실제 발행(0원·채널별 하루 상한)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--channel", default="")
    ap.add_argument("--per-channel", type=int, default=1, help="한 회차에 채널당 몇 건(상한표보다 높이지 못함)")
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
    res = run(args.channel, per_channel=args.per_channel, dry=args.dry)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:2000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
