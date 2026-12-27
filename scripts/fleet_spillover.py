#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""⚙️ 에코 1~10호 — 24시간 무유휴(Zero-Idle) 주임무→부가임무 스필오버 스케줄러

대표 지시 2026-12-22 #58021
  "각 기계당 주요임무+부가임무를 성능대비에 맞게 구성하고 그게 24시간 풀가동되어 …
   하루 최대할수있는한 그사이트에서 제재가 없는선에서 풀가동(그횟수가 적으면 다른일)"

무엇을 하나
  ① data/fleet-mission-matrix.json — 에코 1~10호 각각의 주임무·부가임무 3단·일일 안전 상한·스필오버 규칙 (사람이 쓰는 설계표)
  ② 오늘 실측 — data/platform-rate-guard.json 장부(오늘 실제 발행 건수) + scripts/platform_rate_guard.py CAPS(안전 상한)에서
     채널별 'used / cap / remain / auth' 를 읽는다. 숫자를 지어내지 않는다.
  ③ 자동 전환 판정 — 주임무의 '자동 LIVE' 채널에 오늘 여력이 남아 있으면 active_mode="primary"(주임무 가동 중),
     상한 도달·토큰/로그인 대기·승인 대기·생산예산 소진으로 막혀 있으면 active_mode="secondary_spillover"
     (부가임무 자동 전환) + reason.
  ④ data/fleet-live-board.json — 본사 홈피(hq.html)와 관제판이 읽는 실시간 보드
     (채널별 오늘 실발행 / 일일 안전상한 / 누적 총량 / 현재 모드 / 연결 상태).

원칙
  · 0원 · 외부 API 없음 · 공개 JSON 만 읽고 쓴다.
  · 제재 0건 선 — 상한은 scripts/platform_rate_guard.py 한 곳에서만 온다(여기서 새 숫자를 만들지 않는다).
  · 실제 외부 발행이 안 되는 채널(토큰 없음·로그인·승인 대기)은 live 로 세지 않는다 — auth 로 정직하게 표시.
  · 누적 총량은 여러 장부의 성공(ok) URL 을 중복 제거해 센다(같은 URL 은 1건).

사용
    python3 scripts/fleet_spillover.py            # 보드 갱신(data/fleet-live-board.json)
    python3 scripts/fleet_spillover.py --status   # 사람이 읽는 표
    python3 scripts/fleet_spillover.py --selftest # 네트워크 0 · 임시 점검
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
MATRIX_PATH = os.path.join(DATA, "fleet-mission-matrix.json")
BOARD_PATH = os.path.join(DATA, "fleet-live-board.json")
KST = timezone(timedelta(hours=9))
BUILD = "fleet-spillover-2026-12-22"

try:                                                              # 한도표(단일 기준) — 없으면 platform-guard.json 로 대체
    import platform_rate_guard as G                                # noqa: E402
except Exception:                                                 # noqa: BLE001
    G = None

try:                                                              # 판매처 게이트(LIVE_SELLABLE_3, 2026-12-24 대표 지시)
    import storefront_gate as SG                                   # noqa: E402
except Exception:                                                 # noqa: BLE001
    SG = None

try:                                                              # Winner·Rewrite 감사(실측 기준, 2026-12-24 대표 지시)
    import winner_audit as WA                                      # noqa: E402
except Exception:                                                 # noqa: BLE001
    WA = None


# ── 공통 ────────────────────────────────────────────────────────────────────
def now_kst() -> datetime:
    return datetime.now(KST)


def iso(dt: datetime | None = None) -> str:
    return (dt or now_kst()).isoformat(timespec="seconds")


def today_kst() -> str:
    return now_kst().strftime("%Y-%m-%d")


def load_json(path_or_name: str, default):
    """data/ 아래 이름 또는 절대경로 — 어떤 JSON 이든 실패하면 default."""
    p = path_or_name if os.path.isabs(path_or_name) else os.path.join(DATA, path_or_name)
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                             # noqa: BLE001
        return default


def save_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


# ── 채널 인증 상태(자동 LIVE / 1클릭 큐 / 토큰 필요) ─────────────────────────
#   기준: data/publish-adapters.json(자동 어댑터 준비) · data/sns-omnibus-status.json(auto) ·
#         data/youtube-channels-status.json(4채널 authorized) · scripts/platform_rate_guard.py EXEC(실행 주체)
STATIC_AUTH: dict[str, tuple[str, str]] = {
    "telegraph": ("live", "자동(공개 API)"),
    "devto": ("live", "자동(API)"),
    "cloudflare_pages": ("live", "자동(Pages Direct Upload API)"),
    "indexnow": ("live", "자동(색인 핑)"),
    "youtube": ("live", "자동(YouTube API)"),
    "youtube_happytree_music": ("live", "자동(YouTube API)"),
    "youtube_maeum": ("live", "자동(YouTube API)"),
    "youtube_elysian": ("needs_token", "YOUTUBE_REFRESH_TOKEN_ELYSIAN OAuth 1회 동의 필요"),
    "instagram": ("live", "자동(Graph API)"),
    "facebook": ("live", "자동(Graph API)"),
    "naver_blog": ("queue_only", "피클 로그인 — 1클릭 게시"),
    "tistory": ("queue_only", "피클 로그인 — 1클릭 게시"),
    "medium": ("queue_only", "피클 로그인 — 1클릭 게시"),
    "store": ("queue_only", "피클 1클릭 등록(Gumroad·크티 — vault 토큰)"),
    "smartstore": ("queue_only", "피클 로그인 등록"),
    "email": ("queue_only", "대표 승인 뒤 발송"),
    "contest": ("queue_only", "대표 승인·서명 뒤 접수(자동 제출 금지)"),
    "sns": ("needs_token", "스레드·X 공용 슬롯 — THREADS_ACCESS_TOKEN·X 토큰 필요"),
    "tiktok": ("needs_token", "TikTok Content Posting API 감사 + TIKTOK_ACCESS_TOKEN 필요"),
    "threads": ("needs_token", "THREADS_ACCESS_TOKEN·THREADS_USER_ID 필요"),
    "x": ("needs_token", "X API 앱 토큰 필요(현재 읽기 전용)"),
    "pinterest": ("needs_token", "PINTEREST_ACCESS_TOKEN·보드 ID 필요"),
    "blogger": ("needs_token", "GOOGLE_REFRESH_TOKEN OAuth 1회 동의 필요"),
    "hashnode": ("needs_token", "HASHNODE_TOKEN·HASHNODE_PUBLICATION_ID 필요"),
    "admin": ("queue_only", "피클 작업"),
}

YT_KEY = {"haebom_studio": "youtube", "happytree_music": "youtube_happytree_music",
          "maeum": "youtube_maeum", "elysian": "youtube_elysian"}
OMNI_KEY = {"instagram": "instagram", "facebook": "facebook", "threads": "threads",
            "tiktok": "tiktok", "x": "x", "pinterest": "pinterest"}
ADAPTER_KEY = ("blogger", "devto", "facebook", "hashnode", "pinterest", "youtube",
               "cloudflare_pages", "telegraph", "indexnow", "instagram")


def build_auth_map() -> dict:
    """채널별 auth: live(무인 자동) | queue_only(사람 1클릭·승인) | needs_token(키 필요)."""
    amap = {k: {"auth": a, "why": w, "basis": "기준표"} for k, (a, w) in STATIC_AUTH.items()}

    pa = load_json("publish-adapters.json", {}) or {}
    for a in pa.get("adapters") or []:
        k = str(a.get("key") or "")
        if k not in ADAPTER_KEY:
            continue
        req = ", ".join(str(x) for x in (a.get("requires") or []))
        if a.get("ready") and a.get("auto", True):
            amap[k] = {"auth": "live", "why": "자동 발행 가동(" + str(a.get("state") or "가동") + ")",
                       "basis": "publish-adapters.json"}
        elif not a.get("ready"):
            amap[k] = {"auth": "needs_token",
                       "why": (str(a.get("state") or "대기(키 필요)") + (" — " + req if req else ""))[:160],
                       "basis": "publish-adapters.json"}

    omni = load_json("sns-omnibus-status.json", {}) or {}
    for okey, key in OMNI_KEY.items():
        ch = (omni.get("channels") or {}).get(okey)
        if not isinstance(ch, dict):
            continue
        if ch.get("auto"):
            amap[key] = {"auth": "live", "why": "자동 발행 가동(" + str(ch.get("label") or key) + ")",
                         "basis": "sns-omnibus-status.json"}
        else:
            amap[key] = {"auth": "needs_token", "why": str(ch.get("need") or "토큰 필요")[:160],
                         "basis": "sns-omnibus-status.json"}

    ta = load_json("threads-affiliate-queue.json", {}) or {}
    auto = ta.get("auto") if isinstance(ta.get("auto"), dict) else {}
    if auto.get("ready") and amap.get("threads", {}).get("auth") != "live":
        amap["threads"] = {"auth": "live", "why": "Threads 제휴 자동 게시 가동", "basis": "threads-affiliate-queue.json"}

    yt = load_json("youtube-channels-status.json", {}) or {}
    for yk, key in YT_KEY.items():
        ch = (yt.get("channels") or {}).get(yk)
        if not isinstance(ch, dict):
            continue
        if ch.get("authorized"):
            amap[key] = {"auth": "live",
                         "why": "%s 연결됨(@%s · 구독 %s)" % (ch.get("name") or key, ch.get("handle") or "",
                                                       ch.get("subscribers") or "-"),
                         "basis": "youtube-channels-status.json"}
        else:
            amap[key] = {"auth": "needs_token",
                         "why": str(ch.get("need") or ch.get("state") or "토큰 필요")[:160],
                         "basis": "youtube-channels-status.json"}
    return amap


# ── 채널별 오늘 실측(장부 + 한도표) ─────────────────────────────────────────
def channel_snapshot(keys: list[str], auth: dict, guard_rows: dict) -> list[dict]:
    out = []
    for k in keys:
        paused_flag, paused_reason_, c = False, "", {}
        if G is not None:
            c = G.cap(k)
            v = G.check(k)
            used = int(v.get("used") or 0)
            capv = v.get("cap")
            ok, reason, nxt = bool(v.get("ok", True)), str(v.get("reason") or ""), str(v.get("next_at") or "")
            label, exec_, owner = str(c.get("label") or k), str(c.get("exec") or ""), str(c.get("owner_name") or "")
            paused_flag = bool(c.get("paused") or v.get("paused"))
            paused_reason_ = str(c.get("paused_reason") or "")
        else:
            row = guard_rows.get(k) or {}
            used = int(row.get("used") or 0)
            capv = row.get("daily")
            ok = not row.get("blocked")
            reason = str(row.get("blocked") or "")
            nxt = str(row.get("next_at") or "")
            label = str(row.get("label") or k)
            exec_ = str(row.get("exec") or "")
            owner = str(row.get("owner_name") or "")
            paused_flag = bool(row.get("paused"))
            paused_reason_ = str(row.get("paused_reason") or "")
        a = auth.get(k) or {"auth": "needs_token", "why": "연결 정보 없음", "basis": ""}
        remain = (max(0, int(capv) - used) if capv is not None else None)
        paused = bool(paused_flag) or (capv is not None and int(capv) <= 0)
        paused_reason = paused_reason_ or (reason if paused else "")
        live = (a.get("auth") == "live") and not paused
        remain_live = int(remain) if (live and remain is not None) else 0
        if paused:
            state = "중단(0건/일)"
        elif not live:
            state = "대기 — " + ("토큰 필요" if a.get("auth") == "needs_token" else "1클릭 큐")
        elif remain == 0:
            state = "상한 도달"
        elif not ok:
            state = "간격 대기" if "간격" in reason else "차단"
        else:
            state = "가동 중"
        out.append({
            "key": k, "label": label, "used": used, "cap": capv, "remain": remain,
            "auth": a.get("auth") or "needs_token", "auth_why": a.get("why") or "",
            "auth_basis": a.get("basis") or "", "live": live, "remain_live": remain_live,
            "paused": paused, "paused_reason": paused_reason if paused else "",
            "quality_floor": (str(c.get("quality_floor") or "") if G is not None else ""),
            "state": state, "blocked_reason": (reason if ((live or paused) and not ok) else ""),
            "next_at": nxt, "exec": exec_, "owner_name": owner,
        })
    return out


# ── 누적 총량 — 여러 장부의 성공(ok) URL 을 중복 제거해 채널별로 센다 ─────────
HOST2CH = {
    "telegra.ph": "telegraph", "moneyarchivelab.pages.dev": "cloudflare_pages", "dev.to": "devto",
    "moneyarchivelab.blogspot.com": "blogger", "blogspot.com": "blogger",
    "youtube.com": "youtube", "youtu.be": "youtube", "instagram.com": "instagram",
    "facebook.com": "facebook", "threads.net": "threads", "x.com": "x", "twitter.com": "x",
    "pinterest.com": "pinterest", "tiktok.com": "tiktok", "hashnode.dev": "hashnode",
    "hashnode.com": "hashnode", "medium.com": "medium", "blog.naver.com": "naver_blog",
    "tistory.com": "tistory", "gumroad.com": "store", "smartstore.naver.com": "smartstore",
    "devpost.com": "contest", "chromaawards.com": "contest", "mediastat.or.kr": "contest",
    "flick.art": "contest", "itch.io": "store", "payhip.com": "store",
}
CUM_SOURCES = ("external-publish.json", "yt-channels-publish.json", "social-crosspost.json",
               "sns-omnibus-ledger.json", "blogger-send.json", "gumroad-publish.json", "social-publish.json")


def channel_of_url(url: str) -> str:
    try:
        h = (urlparse(url).hostname or "").lower()
    except Exception:                                             # noqa: BLE001
        return ""
    if not h:
        return ""
    if h in HOST2CH:
        return HOST2CH[h]
    for host, ch in HOST2CH.items():
        if h.endswith("." + host) or h.endswith(host):
            return ch
    return ""


def cumulative_published() -> tuple[dict, dict]:
    """장부별 ok 항목의 URL 을 고유 집합으로 모아 채널별 개수 반환. (by_channel, meta)"""
    seen: dict[str, set] = {}
    per_file: dict[str, int] = {}
    for fname in CUM_SOURCES:
        doc = load_json(fname, {}) or {}
        n = 0
        for it in (doc.get("items") or []):
            if not isinstance(it, dict) or not it.get("ok"):
                continue
            if it.get("deleted") or it.get("retracted"):
                continue
            url = str(it.get("url") or "").strip()
            ch = channel_of_url(url) if url else ""
            if not ch:
                ch = str(it.get("channel") or "").strip()
                if fname == "blogger-send.json":
                    ch = "blogger"
            if not ch:
                continue
            key = url or ("%s|%s|%s" % (fname, it.get("channel") or "", it.get("id") or it.get("title") or ""))
            seen.setdefault(ch, set()).add(key)
            n += 1
        per_file[fname] = n
    by_channel = {ch: len(s) for ch, s in seen.items()}
    meta = {"files": per_file, "total_unique": sum(by_channel.values())}
    return by_channel, meta


# ── 에코별 추가 실측(내부 생산·큐·누적) ──────────────────────────────────────
def measure_echo(key: str, day: str, cum: dict) -> dict:
    out = {"total": None, "total_label": "", "today": None, "today_label": "",
           "backlog": None, "backlog_label": "", "note": "", "evidence": []}

    if key == "content":
        chans = ["youtube", "youtube_happytree_music", "youtube_maeum", "youtube_elysian",
                 "instagram", "facebook", "tiktok"]
        total = sum(int(cum.get(c, 0)) for c in chans)
        ytq = len((load_json("yt-shorts-queue.json", {}) or {}).get("items") or [])
        igq = len((load_json("ig-reels-queue.json", {}) or {}).get("items") or [])
        out.update({"total": total, "total_label": "누적 공개 발행(고유 URL) — 유튜브·인스타·페북",
                    "backlog": ytq + igq, "backlog_label": "발행 대기 큐(쇼츠·릴스)",
                    "note": "유튜브 4채널 중 3채널 자동 연결(Elysian 토큰 필요) · TikTok 토큰 필요",
                    "evidence": ["yt-channels-publish.json", "social-crosspost.json", "yt-shorts-queue.json"]})

    elif key == "contest":
        dc = load_json("dawn-contests.json", {}) or {}
        cnt = Counter(str(i.get("status") or "") for i in (dc.get("items") or []) if isinstance(i, dict))
        submitted = cnt.get("submitted", 0) + cnt.get("submitted_partial", 0)
        awaiting = cnt.get("completed_awaiting_approval", 0)
        ready_sub = cnt.get("ready_for_submission", 0)
        ready_create = cnt.get("ready_for_creation", 0)
        out.update({"total": submitted, "total_label": "누적 출품 완료(제출 기준)",
                    "backlog": awaiting + ready_sub + ready_create, "backlog_label": "승인 대기·제출 준비",
                    "note": "승인 대기 %d · 제출 준비 %d · 제작 대기 %d · 후보 %d · 차단 %d" % (
                        awaiting, ready_sub, ready_create, cnt.get("candidate", 0),
                        cnt.get("blocked_identity", 0) + cnt.get("blocked_waiting_consent", 0) + cnt.get("blocked_account", 0)),
                    "evidence": ["dawn-contests.json", "dawn-contests-board.json"]})

    elif key == "digital":
        st = load_json("classics-state.json", {}) or {}
        produced = len(st.get("produced") or {})
        nxt = len(st.get("next") or [])
        gq = load_json("gumroad-queue.json", {}) or {}
        store = int(cum.get("store", 0))
        out.update({"total": store, "total_label": "누적 상품 등록 URL %d건 · 완성 고서 %d권" % (store, produced),
                    "backlog": nxt, "backlog_label": "다음 고서 차례",
                    "note": "완성 고서 %d권(오디오북 포함) · 다음 차례 %d권 · Gumroad 큐 %d건" % (
                        produced, nxt, len(gq.get("items") or [])),
                    "evidence": ["classics-state.json", "classics.json", "gumroad-queue.json", "gumroad-publish.json"]})

    elif key == "tower":
        rc = load_json("revenue-centers.json", {}) or {}
        opps = rc.get("opportunities") or {}
        elite = len(rc.get("elite_ids") or [])
        awaiting = sum(1 for o in opps.values() if isinstance(o, dict) and o.get("status") == "awaiting_approval")
        scans = [s for s in (rc.get("scans") or []) if str(s.get("at") or "").startswith(day)]
        today_scanned = sum(int(s.get("added") or 0) for s in scans) if scans else 0
        ul = load_json("upgrade-log.json", {}) or {}
        latest = ul.get("latest") if isinstance(ul.get("latest"), dict) else {}
        out.update({"total": len(opps), "total_label": "누적 점수화 기회(정예·승인 대기 포함)",
                    "today": today_scanned, "today_label": "오늘 스캔·점수화",
                    "backlog": elite, "backlog_label": "정예 Queue",
                    "note": "정예 %d · 승인 대기 %d · 오늘 스캔 %d건 · 자가 업그레이드 점수 %s" % (
                        elite, awaiting, today_scanned, latest.get("score", "—")),
                    "evidence": ["revenue-centers.json", "upgrade-log.json", "three-gate.json"]})

    elif key == "b2b":
        b = load_json("b2b-leads.json", {}) or {}
        ac = (load_json("app-count.json", {}) or {}).get("by_app", {}).get("daebbang", {}) or {}
        out.update({"total": int((b.get("counts") or {}).get("total") or 0), "total_label": "누적 B2B 리드",
                    "today": int(ac.get("produced") or 0), "today_label": "오늘 생산 카드(대빵)",
                    "backlog": int(ac.get("pending") or 0), "backlog_label": "대빵 대기 카드",
                    "note": "오늘 생산 %s/%s · 발행 %s · 목록 %s · B2B 리드 %s" % (
                        ac.get("produced", 0), ac.get("limit", 0), ac.get("published", 0),
                        ac.get("listed", 0), (b.get("counts") or {}).get("total", 0)),
                    "evidence": ["b2b-leads.json", "app-count.json", "revenue-centers.json"]})

    elif key == "procurement":
        rc = load_json("revenue-centers.json", {}) or {}
        rows = [o for o in (rc.get("opportunities") or {}).values()
                if isinstance(o, dict) and int(o.get("center") or 0) == 2]
        awaiting = sum(1 for o in rows if o.get("status") == "awaiting_approval")
        ac = (load_json("app-count.json", {}) or {}).get("by_app", {}).get("faith", {}) or {}
        out.update({"total": len(rows), "total_label": "누적 조달 기회(이 저장소 반영분)",
                    "today": int(ac.get("produced") or 0), "today_label": "오늘 생산 카드(믿음)",
                    "backlog": sum(1 for o in rows if o.get("status") == "discovered"), "backlog_label": "미검수 조달 기회",
                    "note": "조달 기회 %d건(승인 대기 %d) · 오늘 생산 %s/%s · 발행 %s" % (
                        len(rows), awaiting, ac.get("produced", 0), ac.get("limit", 0), ac.get("published", 0)),
                    "evidence": ["revenue-centers.json", "app-count.json", "opportunity-radar.json"]})

    elif key == "partnership":
        chans = ["telegraph", "cloudflare_pages", "devto", "blogger", "hashnode", "medium",
                 "naver_blog", "tistory", "threads", "sns", "x", "pinterest", "indexnow"]
        total = sum(int(cum.get(c, 0)) for c in chans)
        ta = len((load_json("threads-affiliate-queue.json", {}) or {}).get("items") or [])
        pp = load_json("pending-publish.json", {}) or {}
        pend = int(pp.get("pending") or 0)
        ac = (load_json("app-count.json", {}) or {}).get("by_app", {}).get("nighthawk", {}) or {}
        out.update({"total": total, "total_label": "누적 블로그·제휴 글(고유 URL)",
                    "today": int(ac.get("produced") or 0), "today_label": "오늘 생산 카드(나이트호크)",
                    "backlog": ta + pend, "backlog_label": "제휴 큐(Threads 1클릭·대기 카드)",
                    "note": "Threads 제휴 큐 %d건(토큰 대기) · 대기 카드 %d건 · 오늘 생산 %s/%s" % (
                        ta, pend, ac.get("produced", 0), ac.get("limit", 0)),
                    "evidence": ["external-publish.json", "blogger-send.json", "threads-affiliate-queue.json"]})

    elif key == "global":
        rc = load_json("revenue-centers.json", {}) or {}
        rows = [o for o in (rc.get("opportunities") or {}).values()
                if isinstance(o, dict) and int(o.get("center") or 0) == 9]
        awaiting = sum(1 for o in rows if o.get("status") == "awaiting_approval")
        out.update({"total": len(rows), "total_label": "누적 글로벌 기회(이 저장소 반영분)",
                    "backlog": awaiting, "backlog_label": "승인 대기 글로벌 기회",
                    "note": "글로벌클리너(global-cleaner) 저장소 실발행은 별도 운영 — 이 보드 미연결 · 기회 %d건" % len(rows),
                    "evidence": ["revenue-centers.json", "global-radar.json"]})

    elif key == "data":
        rc = load_json("revenue-centers.json", {}) or {}
        rows = [o for o in (rc.get("opportunities") or {}).values()
                if isinstance(o, dict) and int(o.get("center") or 0) == 6]
        sr = (load_json("survey-radar-today.json", {}) or {}).get("stats") or {}
        out.update({"total": len(rows), "total_label": "누적 데이터 기회(이 저장소 반영분)",
                    "backlog": int(sr.get("due_today") or 0), "backlog_label": "오늘 마감 경품·이벤트(쌀먹 레이더)",
                    "note": "쌀먹 레이더 오늘 마감 %s건(전체 %s건·고당첨 %s건) · 돈줄스캐너 앱 실측은 별도" % (
                        sr.get("due_today", 0), sr.get("total_open", 0), sr.get("high_win", 0)),
                    "evidence": ["survey-radar-today.json", "revenue-centers.json"]})

    elif key == "commerce":
        rc = load_json("revenue-centers.json", {}) or {}
        rows = [o for o in (rc.get("opportunities") or {}).values()
                if isinstance(o, dict) and int(o.get("center") or 0) == 5]
        pop = int((load_json("pop-templates-queue.json", {}) or {}).get("count") or 0)
        out.update({"total": len(rows), "total_label": "누적 상품 기회(이 저장소 반영분)",
                    "backlog": pop, "backlog_label": "보유 POP 틀",
                    "note": "POP 틀 %d종 보관(주 1회 3종 보충) · 마트팝 프로 저장소 실측은 별도" % pop,
                    "evidence": ["pop-templates-queue.json", "revenue-centers.json", "live-status.json"]})

    return out


# ── 전환 판정 ────────────────────────────────────────────────────────────────
def decide(m: dict, rows: list[dict], field: dict | None, meas: dict) -> dict:
    """주임무 여력이 남아 있으면 primary, 막혀 있으면 secondary_spillover."""
    today_pub = sum(int(r["used"]) for r in rows)
    caps = [int(r["cap"]) for r in rows if r["cap"] is not None]
    cap_total = sum(caps) if caps else None
    pct = (round(100.0 * today_pub / cap_total) if cap_total else None)
    live_rows = [r for r in rows if r["live"]]
    paused_rows = [r for r in rows if r.get("paused")]
    queue_rows = [r for r in rows if r["auth"] == "queue_only" and not r.get("paused")]
    token_rows = [r for r in rows if r["auth"] == "needs_token" and not r.get("paused")]
    live_remain = sum(int(r["remain_live"]) for r in live_rows)

    if not rows:
        auth_status = "live"
    elif len(live_rows) == len(rows):
        auth_status = "live"
    elif live_rows:
        auth_status = "mixed"
    elif queue_rows:
        auth_status = "queue_only"
    else:
        auth_status = "needs_token"
    auth_label = {"live": "자동 LIVE", "mixed": "일부 자동 LIVE", "queue_only": "1클릭 큐 대기",
                  "needs_token": "토큰 필요"}[auth_status]

    field_used = field_remain = None
    if isinstance(field, dict) and field.get("limit") is not None:
        field_used = int(field.get("used") or 0)
        field_remain = max(0, int(field["limit"]) - field_used)

    target = m.get("internal_target") if isinstance(m.get("internal_target"), dict) else {}
    target_hit = bool(target.get("target") is not None and meas.get("today") is not None
                      and int(meas["today"]) >= int(target["target"]))

    if rows:
        if live_remain > 0:
            mode = "primary"
            reason = "주임무 자동 LIVE 채널 %d곳에 오늘 여력 %d건 남음 → 주임무 가동 중" % (len(live_rows), live_remain)
        else:
            bits = []
            if paused_rows:
                bits.append("일회성 덤프 중단 %d곳(%s)" % (len(paused_rows),
                                                        ", ".join(str(r["key"]) for r in paused_rows)))
            if not live_rows:
                bits.append("자동 LIVE 채널 0곳")
            elif all(r["cap"] is not None and int(r["used"]) >= int(r["cap"]) for r in live_rows):
                bits.append("자동 LIVE 채널 전부 상한 도달")
            if queue_rows:
                bits.append("1클릭 큐 대기 %d곳(사람 손 대기)" % len(queue_rows))
            if token_rows:
                bits.append("토큰 필요 %d곳" % len(token_rows))
            if field_remain == 0:
                bits.append("생산 예산 %s/%s 도달" % (field_used, field.get("limit")))
            mode = "secondary_spillover"
            reason = "주임무 여력 0건 — " + " · ".join(bits) + " → 부가임무 자동 전환"
    else:
        if field_remain is not None and field_remain <= 0:
            mode = "secondary_spillover"
            reason = "오늘 생산 예산 %s/%s 도달 → 부가임무 자동 전환" % (field_used, field.get("limit"))
        elif target_hit:
            mode = "secondary_spillover"
            reason = "오늘 목표 %s건 달성(%s건) → 부가임무 자동 전환" % (target.get("target"), meas.get("today"))
        else:
            mode = "primary"
            reason = "내부 전용(외부 발행 0 · 제재 위험 0) — 주임무 가동 중"

    secs = []
    for i, s in enumerate(m.get("secondary_missions") or []):
        st = ("가동 중(자동 전환됨)" if i == 0 else "대기") if mode == "secondary_spillover" else "대기(주임무 상한 시 자동 전환)"
        secs.append({"rank": int(s.get("rank") or i + 1), "key": s.get("key") or "", "mission": s.get("mission") or "",
                     "kind": s.get("kind") or "internal", "evidence": s.get("evidence") or "", "state": st})

    active_mission = (m.get("primary_short") or m.get("primary_mission") or "") if mode == "primary" else (
        (secs[0]["mission"] if secs else (m.get("primary_short") or "")))

    return {"today_published": today_pub, "daily_safe_cap": cap_total, "cap_used_pct": pct,
            "today_remaining_live": live_remain, "auth_status": auth_status, "auth_label": auth_label,
            "active_mode": mode, "mode_label": "주임무 가동 중" if mode == "primary" else "부가임무 자동 전환",
            "active_mission": active_mission, "reason": reason,
            "secondary_missions": secs,
            "live_channels": len(live_rows), "paused_channels": len(paused_rows),
            "paused_channel_keys": [str(r["key"]) for r in paused_rows],
            "queue_channels": len(queue_rows), "token_channels": len(token_rows)}


# ── 담당 매핑 검증 — 채널 24곳은 에코 1~10호 중 정확히 한 기계만 담당(중복 0) ─────────
def assignment_summary(matrix: dict) -> dict:
    declared = {str(k): int(v) for k, v in (matrix.get("channel_assignment") or {}).items()}
    actual: dict[str, list[int]] = {}
    for m in matrix.get("echoes") or []:
        for k in m.get("channels") or []:
            actual.setdefault(str(k), []).append(int(m.get("echo_no") or 0))
    dup = sorted(k for k, v in actual.items() if len(v) > 1)
    mismatch = sorted(k for k in set(declared) | set(actual)
                      if declared.get(k) != ((actual.get(k) or [None])[0]))
    caps_keys = (set(G.CAPS) - {"admin"}) if G is not None else set(actual)
    unassigned = sorted(caps_keys - set(actual))
    unknown = sorted(set(actual) - (set(G.CAPS) if G is not None else set(actual)))
    return {"channels": len(actual), "assigned_exactly_once": sum(1 for v in actual.values() if len(v) == 1),
            "duplicates": dup, "declared_mismatch": mismatch, "unassigned": unassigned, "unknown": unknown,
            "ok": not dup and not mismatch and not unassigned and not unknown}


# ── 보드 생성 ────────────────────────────────────────────────────────────────
def build_board(matrix: dict | None = None, day: str | None = None) -> dict:
    matrix = matrix if isinstance(matrix, dict) else load_json(MATRIX_PATH, {}) or {}
    day = day or today_kst()
    guard = load_json("platform-guard.json", {}) or {}
    guard_rows = {str(p.get("key")): p for p in (guard.get("platforms") or []) if isinstance(p, dict)}
    auth = build_auth_map()
    cum, cum_meta = cumulative_published()
    fb = load_json("field-budget.json", {}) or {}
    fields = fb.get("fields") or {}
    gate_doc = SG.build() if SG is not None else {}
    audit_doc = WA.build(now_dt=now_kst()) if WA is not None else {}

    echoes, channel_rows, spillover_queue = [], [], []
    for m in matrix.get("echoes") or []:
        no = int(m.get("echo_no") or 0)
        keys = [str(k) for k in (m.get("channels") or [])]
        rows = channel_snapshot(keys, auth, guard_rows)
        field = fields.get(str(m.get("field_key"))) if m.get("field_key") else None
        meas = measure_echo(str(m.get("key") or ""), day, cum)
        d = decide(m, rows, field, meas)
        for r in rows:
            channel_rows.append(dict(r, echo_no=no, echo_name=m.get("echo_name") or ("에코 %d호" % no)))
        fb_out = None
        if isinstance(field, dict):
            fb_out = {"key": m.get("field_key"), "used": int(field.get("used") or 0),
                      "limit": int(field.get("limit") or 0),
                      "remain": max(0, int(field.get("limit") or 0) - int(field.get("used") or 0))}
        e = {
            "echo_no": no, "echo_name": m.get("echo_name") or ("에코 %d호" % no), "key": m.get("key") or "",
            "hub_url": m.get("hub_url") or "", "center_no": m.get("center_no"), "center_name": m.get("center_name") or "",
            "assigned_app": m.get("assigned_app") or "",
            "primary_mission": m.get("primary_mission") or "", "primary_short": m.get("primary_short") or "",
            "channels_measured": rows, "field_budget": fb_out,
            "total_published": meas.get("total"), "total_label": meas.get("total_label") or "",
            "today_outputs": meas.get("today"), "today_outputs_label": meas.get("today_label") or "",
            "backlog": meas.get("backlog"), "backlog_label": meas.get("backlog_label") or "",
            "note": meas.get("note") or "", "evidence": meas.get("evidence") or [],
            "spillover_rule": m.get("spillover_rule") or "", "unconnected": m.get("unconnected") or [],
            "store_categories": m.get("store_categories") or [],
            "gate_exempt_reason": m.get("gate_exempt_reason") or "",
            "pair_rule": m.get("pair_rule") or {},
            "zero_view_policy": m.get("zero_view_policy") or "",
            "role": m.get("role") or "",
            # 2026-12-24 08:17·08:31 — 16대(6머리 K1~K6 + 10손) · 가변업무 · 9조건 PRODUCTION_GATE
            "focus_group": m.get("focus_group") or "",
            "market_code": m.get("market_code") or "",
            "mission_16": m.get("mission_16") or "",
            "head_role": m.get("head_role") or {},
            "hand_pair": m.get("hand_pair") or {},
            "flexible_slot": bool(m.get("flexible_slot")),
            "production_gate_9": m.get("production_gate_9") or {},
        }
        e.update(d)
        # ── 판매처 게이트(LIVE_SELLABLE_3) · blocker/next_action 정직 표기 (2026-12-24 대표 지시) ──
        g = SG.echo_gate(m, gate_doc) if SG is not None else {}
        auth_blockers = []
        for r in rows:
            if r.get("paused"):
                continue
            if r["auth"] in ("needs_token", "queue_only") and r.get("auth_why"):
                auth_blockers.append("%s — %s" % (r["label"], r["auth_why"]))
        if g:
            e["gate_status"] = g.get("status") or ""
            e["gate_code"] = g.get("gate_code") or ""
            e["readiness"] = g.get("readiness") or ""
            e["storefront_gate"] = g
            if g.get("production_gate_9"):
                e["production_gate_9"] = g["production_gate_9"]
            e["blocker"] = (g.get("blocker") or (" · ".join(auth_blockers[:4]) if auth_blockers else ""))[:600]
            e["next_action"] = (g.get("next_action") or
                                (d.get("active_mission") if d["active_mode"] == "secondary_spillover"
                                 else "주임무 자동 채널 여력 소진까지 계속 발행 — 상한은 platform_rate_guard"))[:400]
        if no == 4 and audit_doc:
            e["winner_summary"] = {
                "winner_count": audit_doc.get("winner_count", 0),
                "revenue_confirmed": audit_doc.get("revenue_confirmed", False),
                "actual": audit_doc.get("actual") or {},
                "counts": audit_doc.get("counts") or {},
                "traffic_proven_top": (audit_doc.get("traffic_proven_top") or [])[:3],
                "coupang_reels": audit_doc.get("coupang_reels") or [],
                "funnel_rule": audit_doc.get("funnel_rule") or "",
            }
        e["live_remaining_channels"] = [
            {"key": r["key"], "label": r["label"], "used": r["used"], "cap": r["cap"], "remain": r["remain"]}
            for r in rows if r["live"] and r["cap"] is not None and int(r["remain"] or 0) > 0]
        echoes.append(e)
        if d["active_mode"] == "secondary_spillover":
            spillover_queue.append({"echo_no": no, "echo_name": e["echo_name"], "reason": d["reason"],
                                    "next_mission": d["active_mission"]})

    total_today = sum(e["today_published"] for e in echoes)
    total_cap = sum(e["daily_safe_cap"] for e in echoes if e["daily_safe_cap"])
    assign = assignment_summary(matrix)
    paused_keys = sorted({r["key"] for r in channel_rows if r.get("paused")})
    gate_cats = gate_doc.get("categories") or {}
    gate_passed = list(gate_doc.get("passed_categories") or [])
    gate_paused = list(gate_doc.get("paused_categories") or [])
    audit_counts = audit_doc.get("counts") or {}
    audit_actual = audit_doc.get("actual") or {}
    unconnected = []
    for r in channel_rows:
        if r["auth"] in ("needs_token", "queue_only"):
            unconnected.append({"channel": r["key"], "label": r["label"], "auth": r["auth"],
                                "why": r["auth_why"], "echo_no": r["echo_no"], "echo_name": r["echo_name"]})
    auth_cnt = Counter(e["auth_status"] for e in echoes)
    summary = {
        "echoes": len(echoes),
        "primary_mode": sum(1 for e in echoes if e["active_mode"] == "primary"),
        "spillover_mode": sum(1 for e in echoes if e["active_mode"] == "secondary_spillover"),
        "auth_live": auth_cnt.get("live", 0), "auth_mixed": auth_cnt.get("mixed", 0),
        "auth_queue_only": auth_cnt.get("queue_only", 0), "auth_needs_token": auth_cnt.get("needs_token", 0),
        "today_published": total_today, "today_safe_cap": total_cap,
        "today_remaining": max(0, total_cap - total_today),
        "today_cap_pct": (round(100.0 * total_today / total_cap) if total_cap else None),
        "today_live_remaining": sum(int(e.get("today_remaining_live") or 0) for e in echoes),
        "channels_duplicated": len(assign["duplicates"]), "channels_unassigned": len(assign["unassigned"]),
        "assignment_ok": bool(assign["ok"]),
        "total_published_unique": cum_meta.get("total_unique", 0),
        "external_channels_total": len(channel_rows),
        "external_channels_live": sum(1 for r in channel_rows if r["auth"] == "live"),
        "external_channels_queue_only": sum(1 for r in channel_rows if r["auth"] == "queue_only"),
        "external_channels_needs_token": sum(1 for r in channel_rows if r["auth"] == "needs_token"),
        "unconnected_count": len(unconnected),
        # ── 2026-12-24 개편: 무유입 중단 · 판매처 게이트 · 실매출 퍼널(정직 KPI) ──
        "paused_channels": len(paused_keys),
        "paused_channel_keys": paused_keys,
        # 2026-12-27 #72281: cloudflare_pages·devto 0건/일 중단 — 0건 중단은 paused_keys, 1/일 유지는 CAPS 에서 계산한다
        "paused_0_per_day": paused_keys,
        "steady_1_per_day": [k for k in ("cloudflare_pages", "devto")
                             if G is not None and not G.cap(k).get("paused")
                             and int(G.cap(k).get("daily") or 0) == 1],
        "storefront_gate_code": gate_doc.get("hard_gate") or "LIVE_SELLABLE_3",
        "storefront_source_present": bool(gate_doc.get("source_present")),
        "storefront_categories_passed": len(gate_passed),
        "storefront_categories_paused": len(gate_paused),
        "a_grade_storefronts_total": sum(int((c or {}).get("a_grade_count") or 0) for c in gate_cats.values()),
        "revenue_confirmed": int(audit_doc.get("revenue_confirmed_count") or 0),
        "winner_count": int(audit_doc.get("winner_count") or 0),
        "traffic_views": int(audit_actual.get("views") or 0),
        "actual_clicks": int(audit_actual.get("link_clicks") or 0),
        "actual_orders": int(audit_actual.get("orders") or 0),
        "net_revenue_krw": int(audit_actual.get("net_revenue_krw") or 0),
        "optimize_and_continue": int(audit_counts.get("OPTIMIZE_AND_CONTINUE") or 0),
        "warming_up": int(audit_counts.get("WARMING_UP") or 0),
        "rewrite_needed": int(audit_counts.get("REWRITE_NEEDED") or 0),
        "heads": 6,
        "hands": len(echoes),
        "flexible_slots": sum(1 for e in echoes if e.get("flexible_slot")),
        "production_gate_hold": sum(1 for e in echoes
                                    if (e.get("production_gate_9") or {}).get("status") == "HOLD_GATE"),
    }
    compact_gate = {k: v for k, v in gate_doc.items() if k != "entries"} if gate_doc else {}
    if compact_gate:
        compact_gate["entries_count"] = len(gate_doc.get("entries") or [])
    heads_doc = json.loads(json.dumps(matrix.get("heads_2026_12_24") or {}))
    for h in (heads_doc.get("heads") or []):
        if h.get("code") == "K6":
            h["kpi"] = {"winner_count": int(audit_doc.get("winner_count") or 0),
                        "revenue_confirmed": int(audit_doc.get("revenue_confirmed_count") or 0),
                        "actual": audit_actual, "counts": audit_counts,
                        "funnel_rule": audit_doc.get("funnel_rule") or ""}
    return {
        "schema": 1, "build": BUILD, "generated_at": iso(), "day": day,
        "rule": matrix.get("rule") or "",
        "caps_source": matrix.get("caps_source") or "scripts/platform_rate_guard.py CAPS",
        "policy_2026_12_24": matrix.get("policy_2026_12_24") or {},
        "summary": summary, "assignment": assign, "echoes": echoes, "external_channels": channel_rows,
        "spillover_queue": spillover_queue, "unconnected": unconnected,
        "structure_2026_12_24": {"model": "6대 핵심 머리(K1~K6) + 10대 동일성능 생산공장(손, 가변업무)",
                                  "flexible_slot": True,
                                  "production_gate_9_rule": matrix.get("production_gate_9") or {}},
        "heads": heads_doc,
        "storefront_gate": compact_gate,
        "winner_audit": audit_doc,
        "honest_kpi": {
            "funnel": audit_doc.get("funnel") or [],
            "funnel_rule": audit_doc.get("funnel_rule") or "",
            "winner_count": int(audit_doc.get("winner_count") or 0),
            "revenue_confirmed_count": int(audit_doc.get("revenue_confirmed_count") or 0),
            "actual": audit_actual,
            "counts": audit_counts,
            "not_used_for_winner": ["상품수", "등록수", "작업수", "단순조회수"],
        },
        "shared_spillover_pool": matrix.get("shared_spillover_pool") or [],
    }


def write_board(board: dict | None = None) -> dict:
    b = board if isinstance(board, dict) else build_board()
    save_json(BOARD_PATH, b)
    return b


# ── 사람이 읽는 표 ───────────────────────────────────────────────────────────
def status_text(b: dict) -> str:
    s = b["summary"]
    lines = ["⚙️ 에코 1~10호 · 24시간 무유휴 스필오버 보드 — %s" % b["day"],
             "   오늘 실발행 %d / 안전상한 %d (남은 상한 %d · LIVE 여력 %d)%s · 누적 고유 URL %d · 주임무 %d · 자동전환 %d" % (
                 s["today_published"], s["today_safe_cap"], s.get("today_remaining", 0),
                 s.get("today_live_remaining", 0),
                 (" · %d%%" % s["today_cap_pct"]) if s["today_cap_pct"] is not None else "",
                 s["total_published_unique"], s["primary_mode"], s["spillover_mode"]),
             "   채널 %d곳 — 자동 LIVE %d · 1클릭 큐 %d · 토큰 필요 %d · 중복배정 %d · 미배정 %d" % (
                 s["external_channels_total"], s["external_channels_live"],
                 s["external_channels_queue_only"], s["external_channels_needs_token"],
                 s.get("channels_duplicated", 0), s.get("channels_unassigned", 0))]
    for e in b["echoes"]:
        capv = "무제한" if e["daily_safe_cap"] is None else "%s" % e["daily_safe_cap"]
        lines.append("  %s %-16s %s %-10s %s  오늘 %s/%s · 누적 %s · %s" % (
            "🟢" if e["active_mode"] == "primary" else "🟠",
            e["center_name"], e["echo_name"], e["mode_label"], e["auth_label"],
            e["today_published"], capv, e["total_published"], e["reason"]))
    if b["spillover_queue"]:
        lines.append("  ↪ 자동 전환 중: " + ", ".join("%s→%s" % (x["echo_name"], str(x["next_mission"])[:24])
                                                   for x in b["spillover_queue"]))
    return "\n".join(lines)


# ── 자체 점검(네트워크 0) ───────────────────────────────────────────────────
def selftest() -> int:
    fails: list[str] = []

    def check(cond, label):
        print(("  ✓ " if cond else "  ✗ ") + label)
        if not cond:
            fails.append(label)

    print("⚙️ fleet_spillover.py — selftest (network 0)")
    mx = load_json(MATRIX_PATH, {})
    echoes = mx.get("echoes") or []
    check(len(echoes) == 10, "매트릭스 에코 10대")
    check(all(e.get("primary_mission") and e.get("spillover_rule") for e in echoes), "주임무·스필오버 규칙 전부 존재")
    check(all(len(e.get("secondary_missions") or []) >= 2 for e in echoes), "부가임무 2개 이상(에코마다)")
    seen = Counter()
    for e in echoes:
        for k in e.get("channels") or []:
            seen[k] += 1
    check(all(v == 1 for v in seen.values()), "채널 중복 배정 0건(에코 간 합산 부풀림 방지)")
    asg = assignment_summary(mx)
    check(asg["ok"], "channel_assignment 1:1 매핑 검증(선언=실제 · 미배정 0 · 중복 0 · 미지 0)")
    if not asg["ok"]:
        print("    ↳", asg)
    if G is not None:
        check(all(k in G.CAPS for k in seen), "매트릭스 채널 전부 platform_rate_guard CAPS 에 존재")
    b = build_board(mx)
    check(len(b.get("echoes") or []) == 10 and len(b.get("external_channels") or []) == len(seen), "보드 에코 10 · 채널 전부 실측")
    check(b["summary"].get("assignment_ok") is True and b["summary"].get("channels_duplicated") == 0, "보드 담당 매핑 OK(중복 0)")
    check(all(e.get("active_mode") in ("primary", "secondary_spillover") for e in b["echoes"]), "모드 값 유효")
    check(all(e.get("auth_status") in ("live", "mixed", "queue_only", "needs_token") for e in b["echoes"]), "auth 값 유효")
    check(sum(e["today_published"] for e in b["echoes"]) == b["summary"]["today_published"], "오늘 실발행 합계 일치")
    caps = [e["daily_safe_cap"] for e in b["echoes"] if e["daily_safe_cap"]]
    check(sum(caps) == b["summary"]["today_safe_cap"], "안전상한 합계 일치")

    # 2026-12-24 개편 — telegraph 0건/일 중단 · cloudflare_pages·devto 1/일 · 판매처 게이트 · 정직 KPI
    # 2026-12-27 #72281 — cloudflare_pages·devto 도 0건/일 중단(빈 템플릿 헛발행 차단, 완제품 승인 전 0건)
    if G is not None:
        check(G.cap("telegraph")["daily"] == 0 and bool(G.cap("telegraph").get("paused")),
              "에코 7호: telegraph 0건/일 중단(paused)")
        check(G.cap("cloudflare_pages")["daily"] == 0 and bool(G.cap("cloudflare_pages").get("paused"))
              and G.cap("devto")["daily"] == 0 and bool(G.cap("devto").get("paused")),
              "에코 7호: cloudflare_pages·devto 0건/일 중단(2026-12-27 #72281)")
    check(b["summary"].get("storefront_gate_code") == "LIVE_SELLABLE_3", "판매처 게이트 LIVE_SELLABLE_3 요약")
    check(all(e.get("gate_status") for e in b["echoes"]), "에코 10대 전부 gate_status 산출")
    check(b["summary"].get("winner_count") == 0 and b["summary"].get("revenue_confirmed") == 0,
          "WINNER·REVENUE_CONFIRMED 0건 정직 표기")
    check(any(r.get("paused") for r in b["external_channels"]), "보드 채널에 중단(paused) 표시")
    check(len((b.get("honest_kpi") or {}).get("funnel") or []) == 7, "정직 KPI 퍼널 7단계")
    e4 = [e for e in b["echoes"] if e["echo_no"] == 4][0]
    check(isinstance(e4.get("winner_summary"), dict) and (e4.get("head_role") or {}).get("code") == "K4",
          "에코 4호 = 손(프롬프트팩+매뉴얼) · winner_summary 유지")
    heads = (b.get("heads") or {}).get("heads") or []
    k6 = [h for h in heads if h.get("code") == "K6"]
    check(len(heads) == 6 and bool(k6) and (k6[0].get("kpi") or {}).get("winner_count") == 0
          and k6[0].get("app") == "캡틴 AI", "6대 머리 K1~K6 · K6 캡틴 AI = 수익관제·승자복제(WINNER 0)")
    check(all(e.get("flexible_slot") is True and bool(e.get("hand_pair")) for e in b["echoes"]),
          "10손 전부 flexible_slot=true · hand_pair(업무 A+B)")
    check(all(isinstance(e.get("production_gate_9"), dict) for e in b["echoes"]), "10손 전부 9조건 PRODUCTION_GATE 산출")

    # 전환 판정 단위 검증
    m = {"echo_no": 99, "primary_short": "주임무", "secondary_missions": [{"rank": 1, "mission": "부가1"}]}
    r_capped = [{"used": 1, "cap": 1, "remain": 0, "live": True, "remain_live": 0, "auth": "live"}]
    d1 = decide(m, r_capped, None, {})
    check(d1["active_mode"] == "secondary_spillover" and d1["secondary_missions"][0]["state"].startswith("가동"),
          "상한 도달 → 부가임무 자동 전환")
    r_room = [{"used": 0, "cap": 1, "remain": 1, "live": True, "remain_live": 1, "auth": "live"}]
    check(decide(m, r_room, None, {})["active_mode"] == "primary", "여력 있음 → 주임무 유지")
    r_tok = [{"used": 0, "cap": 4, "remain": 4, "live": False, "remain_live": 0, "auth": "needs_token"}]
    check(decide(m, r_tok, None, {})["active_mode"] == "secondary_spillover"
          and decide(m, r_tok, None, {})["auth_status"] == "needs_token", "토큰 필요 채널은 live 로 안 셈 → 부가임무 전환")
    check(decide(m, [], {"used": 6, "limit": 6}, {})["active_mode"] == "secondary_spillover", "생산 예산 소진 → 부가임무 전환")

    print("✅ 통과" if not fails else "❌ 실패 %d건: %s" % (len(fails), "; ".join(fails)))
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="⚙️ 에코 1~10호 24시간 무유휴 스필오버 스케줄러")
    ap.add_argument("--status", action="store_true", help="사람이 읽는 표")
    ap.add_argument("--selftest", action="store_true", help="네트워크 0 자체 점검")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.status:
        print(status_text(build_board()))
        return 0
    b = write_board()
    print(status_text(b))
    print("→ data/fleet-live-board.json 저장 (%s)" % iso())
    return 0


if __name__ == "__main__":
    sys.exit(main())
