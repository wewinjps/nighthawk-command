#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""분야 연쇄(sector chain) — 24시간 풀가동이 '분야 순서대로, 끊김 없이' 돌았는지 한 파일에 남긴다.

2026-12-13 대표 지시
  "매일 정기적으로 돌릴 분야(콘텐츠·스토어·공모전·제휴/쿠팡·유튜브·SNS·지원금 탐색)를
   나이트호크 안에서 순서별로, 한 섹터가 끝나면 다음 큐로 바로 이어지는 연쇄 구조가
   막힘없이 돌게 해라."

2026-12-13 대표 지시(추가)
  "부동산·국시집은 일주일 1번 정도로 횟수 줄이고 24시 풀가동에는 넣지마."
  → 24시간 연쇄(chain)는 **온라인 수익·지원금 7분야**로만 돈다. 부동산·국시집은
    이 파일·연쇄에서 빠지고(0건), 주 1회 별도 예약 액션(🏡 부동산·🍜 국시집)이 맡는다.

무엇을 하나
  ① 분야를 **정해진 순서**로 나열하고, 분야마다 담당 단계(트랙·발행 단계)를 못 박는다.
  ② 이번 회차에 그 분야가 실제로 만든 건수·상태·마지막 시각을 샤드/기록에서 읽어 채운다.
  ③ 산출물이 다음 단계로 넘어갔는지(생산 → 라이브 발행 → 외부 업로드 대기 → SNS 게시)를
     단계별 숫자로 남긴다 — '한 섹터가 끝나면 다음 큐로 이어지는' 흐름의 증거다.
  ④ 끊긴 곳(gaps)과 다음에 이어서 처리할 큐(next)를 남긴다. 외부 로그인·본인인증 때문에
     나이트호크가 못 끝내는 건만 blocked-for-pickle.json(피클 1시간 감시)으로 넘긴다.
  ⑤ 24시간 가동 상태(최근 24시간 회차 수·최대 공백·지금 멈춤 여부)를 함께 남긴다.

원칙
  · 숫자를 지어내지 않는다 — 확인한 파일·기록만 쓴다.
  · 이 스크립트는 회차를 실패시키지 않는다(자료가 없으면 '확인 실패'로 남긴다).
  · 개인 생활(그린마트·국시집·온달맛집·부동산·가족 채무)은 **모니터링만** 하고,
    24시간 연쇄 분야에는 넣지 않는다(주 1회 별도 예약 액션 몫).
    상업 산출물로는 security_gate 가 commercial scope 로 막는다(이 파일에 개인 상세를 쓰지 않는다).

사용
    python3 scripts/sector_chain.py                    # 현재 파일들로 계산 → data/sector-chain.json
    python3 scripts/sector_chain.py --summary $GITHUB_STEP_SUMMARY
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KST = timezone(timedelta(hours=9))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "sector-chain.json")

# ── 분야 순서 — 이 순서가 곧 연쇄 순서다. ──────────────────────────────────────
#   owner: "나이트" = GitHub Actions 무인 트랙 / "피클" = 예약 액션·외부 로그인 필요
#   cats : 이 분야가 만드는 카테고리(생산 모듈 기준)
#   track: 담당 트랙 키(track_runner.TRACKS)
SECTORS: list[dict] = [
    {"key": "content", "order": 1, "name": "콘텐츠", "owner": "나이트",
     "track": "content", "cats": ["content"], "stage": "track:content"},
    {"key": "store", "order": 2, "name": "스토어", "owner": "나이트",
     "track": "content", "cats": ["storefront"], "stage": "track:content → live_publish(가이드·상세)"},
    {"key": "contest", "order": 3, "name": "공모전", "owner": "나이트",
     "track": "contests", "cats": ["contest"], "stage": "track:contests → 발행 대기열(접수는 피클)"},
    {"key": "affiliate", "order": 4, "name": "제휴·쿠팡", "owner": "나이트",
     "track": "affiliate", "cats": ["coupang", "affiliate"], "stage": "track:affiliate"},
    {"key": "youtube", "order": 5, "name": "유튜브", "owner": "나이트",
     "track": "youtube", "cats": ["youtube"], "stage": "track:youtube → social_dispatch"},
    {"key": "sns", "order": 6, "name": "SNS", "owner": "나이트",
     "track": "", "cats": [], "stage": "finalize(social_dispatch) → crosspost(페이스북·스레드·인스타)"},
    {"key": "funding", "order": 7, "name": "지원금 탐색", "owner": "나이트",
     "track": "discovery", "cats": ["growth"], "stage": "track:discovery(지원금·정책 카드) + 피클 예약 액션(공고 확인)"},
]
# 부동산·국시집은 24시간 연쇄에서 제외한다(2026-12-13 대표 지시 — 주 1회 별도 예약 액션 몫).
#   이 목록에 다시 넣지 않는다: 연쇄는 '온라인 수익·지원금 7분야'만 돈다.
FUNDING_WORDS = ("지원금", "지원사업", "공고", "정책", "보조금", "바우처", "정부지원")


def _chain_owners() -> dict:
    """분야별 담당 주체 — data/division.json 이 원본(2026-12-14 대표 지시).

    예전에는 7분야가 모두 '나이트'로 찍혀 누가 무엇을 맡는지 화면에서 구분되지 않았다.
    이제 분야마다 한 주체가 붙고(새벽·믿음·나이트·캡틴), 그 이름을 그대로 화면에 쓴다.
    """
    try:
        div = _load(os.path.join(DATA, "division.json"), {}) or {}
    except Exception:                                        # noqa: BLE001
        div = {}
    raw = div.get("chain_sectors") or {}
    names = {"daebbang": "대빵", "faith": "믿음", "nighthawk": "나이트호크", "dawn": "새벽엔진"}
    return {k: names.get(str(v), str(v)) for k, v in raw.items()}


def _subsectors() -> list[dict]:
    """추가 섹터 업무 — 분담표의 subsectors 를 화면·보고에 그대로 넘긴다."""
    try:
        div = _load(os.path.join(DATA, "division.json"), {}) or {}
    except Exception:                                        # noqa: BLE001
        return []
    names = {"daebbang": "대빵", "faith": "믿음", "nighthawk": "나이트호크", "dawn": "새벽엔진"}
    emoji = {"daebbang": "📦", "faith": "🤖", "nighthawk": "🛰", "dawn": "🌅"}
    out = []
    for s in (div.get("subsectors") or []):
        if not isinstance(s, dict):
            continue
        o = str(s.get("owner") or "")
        out.append({"key": s.get("key"), "name": s.get("name"), "owner": names.get(o, o),
                    "emoji": emoji.get(o, ""), "cadence": s.get("cadence"), "kpi": s.get("kpi"),
                    "do": s.get("do")})
    return out


def _cat_target(cats: list[str]) -> int:
    """분야 목표 건수 — 생산 모듈의 CATEGORY_COUNT 를 그대로 쓴다(숫자를 두 곳에 두지 않는다)."""
    try:
        import autopilot_sync as A  # 같은 폴더
        counts = getattr(A, "CATEGORY_COUNT", {}) or {}
        return sum(int(counts.get(c, 0)) for c in cats)
    except Exception:                                        # noqa: BLE001
        return 0


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def _dt(v) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(v or ""))
    except Exception:                                        # noqa: BLE001
        return None
    return d.replace(tzinfo=KST) if d.tzinfo is None else d


def _shards() -> dict:
    out = {}
    d = os.path.join(DATA, "shards")
    try:
        names = os.listdir(d)
    except Exception:                                        # noqa: BLE001
        return out
    for n in names:
        if not n.endswith(".json"):
            continue
        doc = _load(os.path.join(d, n), None)
        if isinstance(doc, dict) and doc.get("track"):
            out[str(doc["track"])] = doc
    return out


def _sns_today(now: datetime) -> dict:
    """오늘 실제로 게시된 SNS 건수 — 게시 기록(공식 API 성공분)만 센다."""
    today = now.strftime("%Y-%m-%d")
    by_ch: dict[str, int] = {}
    last_at = ""
    errors = []
    for name in ("social-publish.json", "social-crosspost.json"):
        doc = _load(os.path.join(DATA, name), {})
        for it in (doc.get("items") or []):
            at = str(it.get("at") or "")
            if not at.startswith(today):
                continue
            if it.get("ok") and not it.get("deleted"):
                ch = str(it.get("channel") or "sns")
                by_ch[ch] = by_ch.get(ch, 0) + 1
                last_at = max(last_at, at)
            elif not it.get("ok") and it.get("error"):
                errors.append({"channel": it.get("channel"), "error": str(it.get("error"))[:120]})
    guard = _load(os.path.join(DATA, "platform-rate-guard.json"), {})
    caps = {k: int((v or {}).get("count") or 0) for k, v in ((guard.get("days") or {}).get(today) or {}).items()}
    blocked = (guard.get("blocked") or [])[-5:]
    return {"date": today, "count": sum(by_ch.values()), "by_channel": by_ch,
            "last_at": last_at, "errors": errors[-3:], "guard_counts": caps, "guard_blocked": blocked}


def _funding_items(items: list) -> list:
    out = []
    for it in items:
        if it.get("category") not in ("growth", "contest"):
            continue
        hay = " ".join([str(it.get("title") or ""), str(it.get("kind") or ""), str(it.get("track") or ""),
                        " ".join(str(t) for t in (it.get("tags") or []))])
        if any(w in hay for w in FUNDING_WORDS):
            out.append({"id": it.get("id"), "title": str(it.get("title") or "")[:80]})
    return out


def _puny_guard(items: list) -> dict:
    """개인 생활·피클 홍보가 이번 회차 산출물에 섞였는지 — 0건이어야 한다(security_gate 재검)."""
    try:
        import security_gate as SG
    except Exception:                                        # noqa: BLE001
        return {"checked": 0, "personal_leaks": 0, "promo_leaks": 0, "note": "security_gate 미탑재"}
    personal = promo = 0
    samples = []
    for it in items:
        cat = str(it.get("category") or "")
        text = " ".join([str(it.get("title") or ""), str(it.get("body") or ""),
                         " ".join(str(t) for t in (it.get("tags") or []))])
        hits = SG.personal(text, "submission" if cat == "contest" else "commercial")
        if hits:
            personal += 1
            if len(samples) < 3:
                samples.append({"id": it.get("id"), "kind": hits[0].get("kind")})
        if SG.promo_blocked(text):
            promo += 1
    return {"checked": len(items), "personal_leaks": personal, "promo_leaks": promo,
            "samples": samples,
            "rule": "개인 생활 상업화·피클 홍보는 문구가 있으면 발행 0건(security_gate · commercial scope)"}


def _pop_cadence(pop: dict) -> str:
    """POP 틀 생성 주기 표기 — 창고 파일의 interval_hours 를 우선 쓰고, 없으면 생산 모듈 상수."""
    hours = 0
    try:
        import autopilot_sync as A
        hours = int(getattr(A, "POP_GEN_INTERVAL_HOURS", 0) or 0)
    except Exception:                                        # noqa: BLE001
        hours = 0
    if not hours:
        try:
            hours = int((_load(os.path.join(DATA, "pop-templates-queue.json"), {}) or {}).get("interval_hours") or 0)
        except Exception:                                    # noqa: BLE001
            hours = 0
    if hours >= 168 and hours % 168 == 0:
        return "주 %d회" % (hours // 168)
    if hours and hours % 24 == 0:
        return "%d일에 1회" % (hours // 24)
    if hours:
        return "%d시간에 1회" % hours
    return str(pop.get("cadence") or "")


def _health(status: dict, now: datetime) -> dict:
    hist = [h for h in (status.get("history") or []) if isinstance(h, dict)]
    times = sorted(t for t in (_dt(h.get("at")) for h in hist) if t)
    since = now - timedelta(hours=24)
    day = [t for t in times if t >= since]
    gaps = []
    for a, b in zip(day, day[1:]):
        gaps.append(round((b - a).total_seconds() / 60, 1))
    last = times[-1] if times else None
    mins = round((now - last).total_seconds() / 60, 1) if last else None
    return {
        "runs_24h": len(day),
        "rounds_recorded": len(times),
        "last_round_at": last.isoformat(timespec="seconds") if last else "",
        "minutes_since_last": mins,
        "max_gap_min": max(gaps) if gaps else None,
        "avg_gap_min": round(sum(gaps) / len(gaps), 1) if gaps else None,
        "stall": bool(mins is not None and mins > 90),
        "note": "24시간 무인 회차 수·공백. stall=true(90분 초과)면 워크플로가 멈춘 것 — 피클이 깨운다.",
    }


def build(root: str | None = None, *, status: dict | None = None, content: dict | None = None,
          shards: dict | None = None, queue: dict | None = None, live: dict | None = None,
          now: datetime | None = None, write: bool = True) -> dict:
    """분야 연쇄 상태를 계산한다. finalize 안에서 부르면 이번 회차 값을 그대로 쓴다."""
    global DATA, OUT
    if root:
        DATA = os.path.join(root, "data")
        OUT = os.path.join(DATA, "sector-chain.json")
    now = now or datetime.now(KST)
    status = status if isinstance(status, dict) else _load(os.path.join(DATA, "runs-status.json"), {})
    content = content if isinstance(content, dict) else _load(os.path.join(DATA, "auto-content.json"), {})
    shards = shards if isinstance(shards, dict) else _shards()
    queue = queue if isinstance(queue, dict) else _load(os.path.join(DATA, "pending-publish.json"), {})
    live = live if isinstance(live, dict) else {}

    items = [it for it in (content.get("items") or []) if isinstance(it, dict)]
    # standalone 실행(회차 중간)에서는 아직 합치기 전이라 auto-content.json 이 한 회차 뒤처져 있다.
    #   그때는 이번 회차 샤드의 카드를 더해 '지금 만들어지고 있는' 분야를 그대로 센다.
    if shards:
        from_shards = [it for d in shards.values() for it in (d.get("items") or []) if isinstance(it, dict)]
        ct = _dt(content.get("generated_at"))
        st = max((_dt(d.get("finished_at")) for d in shards.values() if _dt(d.get("finished_at"))),
                 default=None)
        if from_shards and (not ct or (st and st > ct)):
            # content 가 이번 회차 샤드보다 오래됐다 = 아직 합치기 전 → 이번 회차 샤드 카드로 센다.
            items = from_shards
    tracks = {str(t.get("key")): t for t in (status.get("tracks") or []) if isinstance(t, dict)}
    sns = _sns_today(now)
    funding = _funding_items(items)
    pop = (content.get("production") or {}).get("pop") or content.get("pop") or {}

    sectors: list[dict] = []
    gaps: list[dict] = []
    owners = _chain_owners()
    for sec in SECTORS:
        key, track = sec["key"], sec["track"]
        owner = owners.get(key) or sec["owner"]
        doc = shards.get(track) or {}
        tr = tracks.get(track) or {}
        ok = bool(doc.get("ok")) if doc else bool(tr.get("ok"))
        count = sum(1 for it in items if it.get("category") in sec["cats"]) if sec["cats"] else 0
        last_at = str(doc.get("finished_at") or tr.get("at") or "") if track else ""
        state, note, target = "완료", "", 0
        if key == "sns":
            count = sns["count"]
            target = 1
            ok = count > 0
            last_at = sns["last_at"]
            if count:
                state = "완료"
                note = "오늘 게시 %d건 (%s)" % (count, ", ".join(f"{k} {v}" for k, v in sns["by_channel"].items()))
            else:
                why = (sns["errors"] or [{}])[0].get("error") or "후보·한도 확인"
                state = "대기"
                note = "오늘 게시 0건 — %s" % why
                gaps.append({"key": key, "type": "no_post", "owner": owner,
                             "why": note, "how": "공식 API 토큰·하루 상한·후보를 social_crosspost --status 로 확인"})
        elif key == "funding":
            count = len(funding)
            target = 1
            ok = bool(ok and funding) if track else bool(funding)
            state = "완료" if funding else "대기"
            note = ("지원금·정책 카드 %d건: %s" % (count, ", ".join(f["title"][:26] for f in funding[:3]))
                    if funding else "이번 회차 지원금·정책 카드 없음 — 공고 확인은 피클 예약 액션(💎) 몫")
            if not funding:
                gaps.append({"key": key, "type": "no_output", "owner": owner,
                             "why": "지원금·정책 카드 0건", "how": "💎 돈 되는 지원금·이벤트 자동 탐색 결과를 이번 회차 카드로 편입"})
        else:
            target = _cat_target(sec["cats"]) or int(tr.get("target") or 0)
            if not track:
                state, ok = "확인 실패", False
            elif not ok:
                state = "막힘"
                gaps.append({"key": key, "type": "track_failed", "owner": owner,
                             "why": str(doc.get("error") or tr.get("error") or "트랙 실패")[:160],
                             "how": "해당 트랙 로그 확인 → scripts/track_runner.py --track %s 로 재현" % track})
            elif target and count < target:
                state = "이월" if count else "산출 0건"
                note = "%d/%d건" % (count, target)
                gaps.append({"key": key, "type": "no_output", "owner": owner,
                             "why": "이번 회차 %d/%d건" % (count, target),
                             "how": "생산 모듈 게이트(TOP50·개인 차단)에서 걸렸는지 finalize 로그 확인"})
            if count and not note:
                note = "%d건" % count
        sectors.append({
            "key": key, "order": sec["order"], "name": sec["name"], "owner": owner,
            "stage": sec["stage"], "track": track, "state": state, "ok": ok,
            "count": count, "target": target, "last_at": last_at, "note": note,
            "next": "", "handoff": "",
        })
    # 연쇄 포인터 — 각 분야가 끝나면 다음 분야로 넘어간다(병렬 회차에서는 순서가 곧 큐 순서).
    for i, s in enumerate(sectors):
        s["next"] = sectors[i + 1]["key"] if i + 1 < len(sectors) else ""
        s["handoff"] = ("병렬 동시 실행 — %s와 같은 회차에서 함께 돌고, 산출물은 합치기(finalize)에서 순서대로 합쳐진다"
                        % s["next"]) if s["next"] else "마지막 분야 — 결과는 당일 보고·대시보드로"

    pending = int(queue.get("pending") or 0)
    blocked_login = int(queue.get("blocked_login") or 0) if queue.get("blocked_login") is not None else pending
    totals = ((content.get("daily_report") or {}).get("totals") or {})
    posted_today = int(totals.get("done_exec") or 0)          # 실제 게시·제출 완료(내부 완료 수와 구분)
    pipeline = {
        "produced_this_round": len(items),
        "live_pages_this_round": int((live.get("pages") or []) and len(live.get("pages")) or 0),
        "live_pages_by_type": (live.get("counts") or {}).get("by_type") or {},
        "queued_external": pending,
        "queued_needs_login": blocked_login,
        "blocked_for_pickle": int((_load(os.path.join(DATA, "blocked-for-pickle.json"), {}) or {}).get("count") or 0),
        "posted_today": posted_today,
        "done_queue_today": int(totals.get("done") or 0),
        "direct_live_today": int(totals.get("direct_live") or 0),
        "sns_posted_today": sns["count"],
        "pop_cadence": _pop_cadence(pop),
        "pop_next_gen_at": pop.get("next_pop_gen_at") or "",
        "flow": "생산 → 합치기(finalize) → 라이브 발행(웹툴·가이드·POP) → 외부 업로드 대기 → 공식 API 게시(SNS)",
        "note": "앞 단계 산출물이 비면 다음 단계는 자동으로 비운다 — 그래서 막힌 곳을 gaps에 남긴다.",
    }
    health = _health(status, now)
    if health.get("stall"):
        gaps.append({"key": "workflow", "type": "stall", "owner": "피클",
                     "why": "마지막 회차가 %s분 전 — 90분 초과" % health.get("minutes_since_last"),
                     "how": "gh workflow run autopilot.yml -R wewinjps/nighthawk-command"})
    next_key = next((s["key"] for s in sectors if s["state"] not in ("완료", "외부 실행")), "")
    chain = {
        "schema": 1,
        "updated_at": now.isoformat(timespec="seconds"),
        "run": (status.get("run") or {}),
        "order": [s["key"] for s in sectors],
        "mode": "8트랙 병렬 생산 → 합치기(finalize) → 라이브 발행 → 외부 대기열 → SNS 게시 (24시간 반복) · 연쇄 분야 7(부동산·국시집 제외)",
        "sectors": sectors,
        "division": {"owners": owners, "subsectors": _subsectors()},
        "pipeline": pipeline,
        "gaps": gaps,
        "next": {"key": next_key, "owner": (next((s["owner"] for s in sectors if s["key"] == next_key), "")),
                 "why": (next((s["note"] for s in sectors if s["key"] == next_key), ""))} if next_key
                else {"key": "", "owner": "", "why": "이번 회차 전 분야 정상"},
        "health": health,
        "guards": _puny_guard(items),
        "note": ("분야 순서·연쇄 상태는 이 파일 하나로 본다. 외부 로그인·본인인증이 필요한 건만 "
                 "blocked-for-pickle.json(피클 1시간 감시)으로 넘어간다. 개인 생활(부동산·국시집)은 "
                 "이 연쇄에서 빼고 주 1회 별도 예약 액션이 본다."),
    }
    if write:
        try:
            os.makedirs(DATA, exist_ok=True)
            tmp = OUT + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(chain, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.replace(tmp, OUT)
        except Exception as exc:                             # noqa: BLE001
            print(f"[chain] 파일 쓰기 실패(회차는 계속): {type(exc).__name__}: {exc}")
    return chain


def report(chain: dict) -> None:
    p, h = chain.get("pipeline") or {}, chain.get("health") or {}
    print("[chain] %s" % chain.get("mode"))
    for s in chain.get("sectors") or []:
        print("  %d. %-26s %-8s %-5s %3s건  %s" % (s["order"], s["name"], s["state"], s["owner"],
                                                    s["count"], (s["note"] or "")[:70]))
    for s in (chain.get("division") or {}).get("subsectors") or []:
        print("  ＋ %-26s %-4s %s" % (str(s.get("name"))[:26], s.get("owner"), s.get("cadence") or ""))
    print("[chain] 생산 %s건 → 라이브 %s건 → 외부 대기 %s건(로그인 필요 %s) → 오늘 게시 %s건"
          % (p.get("produced_this_round"), p.get("live_pages_this_round"),
             p.get("queued_external"), p.get("queued_needs_login"), p.get("posted_today")))
    print("[chain] 24시간 회차 %s · 마지막 %s분 전 · 최대 공백 %s분 · 멈춤=%s"
          % (h.get("runs_24h"), h.get("minutes_since_last"), h.get("max_gap_min"), h.get("stall")))
    if chain.get("gaps"):
        print("[chain] 끊긴 곳 %d — %s" % (len(chain["gaps"]),
                                          ", ".join("%s(%s)" % (g["key"], g["type"]) for g in chain["gaps"])))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    a = ap.parse_args()
    chain = build(a.root or None)
    report(chain)
    if a.summary:
        p, h = chain.get("pipeline") or {}, chain.get("health") or {}
        lines = ["", "### 🔗 분야 연쇄 (24시간)", "",
                 "| 순서 | 분야 | 담당 | 상태 | 건수 | 비고 |", "|---|---|---|---|---|---|"]
        for s in chain.get("sectors") or []:
            lines.append("| %d | %s | %s | %s | %s | %s |"
                         % (s["order"], s["name"], s["owner"], s["state"], s["count"], (s["note"] or "")[:60]))
        lines += ["", "- 흐름: 생산 **%s** → 라이브 **%s** → 외부 대기 **%s**(로그인 필요 %s) → 오늘 게시 **%s**"
                  % (p.get("produced_this_round"), p.get("live_pages_this_round"),
                     p.get("queued_external"), p.get("queued_needs_login"), p.get("posted_today")),
                  "- 가동: 24시간 회차 **%s** · 최대 공백 **%s분** · 멈춤 **%s**"
                  % (h.get("runs_24h"), h.get("max_gap_min"), h.get("stall")),
                  "- 끊긴 곳: %s" % (", ".join("%s(%s)" % (g["key"], g["type"]) for g in chain.get("gaps") or []) or "없음")]
        try:
            with open(a.summary, "a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        except Exception:                                    # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
