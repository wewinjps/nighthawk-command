#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧪 🏆 캡틴 간단 고상금 공모전 트랙 (contest_simple_track · #51634 · 2026-12-20) 자체 점검

  python3 scripts/test_captain_contest_track.py        (network 0)

  · 텍스트·기획·아이디어 등록·양식 답변·가사 등 '간단한 고상금 공모전'은 캡틴 fast-lane 이 1차 초안 제작
  · 영상·음악·디자인·게임·해커톤 같은 무거운 공모전은 기존 프리미엄 트랙(캡틴 아님)
  · 최종 제출(SUBMITTED) 전 사용자 승인 잠금(WAITING_APPROVAL)은 그대로 유지된다
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("NH_CONTEST_JUDGE_LLM", "0")

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


BODY = ("## 1. 기획 의도\n텍스트 공모전 1차 초안입니다. 요강의 마감과 제출 형식을 확인했습니다.\n\n"
        "## 2. 본문\n아이디어를 세 문단으로 풀어 썼습니다. https://example.org/notice 출처를 붙였습니다.\n\n"
        "## 3. 마무리\n점검 결과를 캡처로 남깁니다.\n") * 12

SIMPLE = {"id": "ct-simple", "title": "2027 고상금 텍스트 공모전 — 아이디어·기획서 부문", "category": "contest",
          "track": "🏆 공모전 · 고상금", "kind": "공모전 패키지", "prize_krw": 50_000_000,
          "deliverable_kind": "text", "contest_kind": "plan",
          "assigned_to": ["캡틴", "새벽엔진"], "approval_required": True, "status": "ready_for_creation",
          "deadline_iso": "2027-01-25T23:59:00+09:00"}
HEAVY = {"id": "ct-heavy", "title": "2027 고상금 영상 공모전 — 4분 영상 부문", "category": "contest",
         "prize_krw": 50_000_000, "deliverable_kind": "video", "deliverables": "4분 영상",
         "assigned_to": ["캡틴", "새벽엔진"], "approval_required": True, "status": "ready_for_creation",
         "deadline_iso": "2027-01-25T23:59:00+09:00"}


def main() -> int:
    import work_contract as WC
    import dawn_contests as DC

    print("[1] contest_simple_track — 간단(텍스트·기획·양식·가사)만 허용 · 무거운 것 제외")
    a = WC.contest_simple_track(SIMPLE)
    ok(a["eligible"] is True and a["track"] == WC.CONTEST_SIMPLE_TRACK and a["creator"] == WC.CAPTAIN_FAST_LANE,
       f"텍스트·기획 공모전 → {a['track']} · 제작 {a['creator']}")
    ok(a["approval_lock"] == "WAITING_APPROVAL" and a["submit_locked"] is True and a["first_draft_only"] is True,
       "최종 제출 승인 잠금(WAITING_APPROVAL) 유지 · 1차 초안만")
    b = WC.contest_simple_track(HEAVY)
    ok(b["eligible"] is False and b["heavy"] is True and b["track"] == "contest_premium",
       f"영상 공모전 → {b['track']} (캡틴 트랙 아님)")
    c = WC.contest_simple_track({"title": "가사 공모전", "category": "contest", "deliverables": "가사"})
    ok(c["eligible"] is True, "가사 공모전 → 허용")
    d = WC.contest_simple_track({"title": "양식 답변형 공모전", "category": "contest", "contest_kind": "form"})
    ok(d["eligible"] is True, "양식 답변(form) → 허용")
    e = WC.contest_simple_track({"title": "일반 상품", "category": "content"})
    ok(e["eligible"] is False and e["contest"] is False, "공모전 아님 → 미적용")
    f = WC.contest_simple_track({"title": "해커톤", "category": "contest", "track": "공모전", "note": "해커톤 개발"})
    ok(f["eligible"] is False, "해커톤 → 제외(무거운 제작)")

    print("[2] dawn_contests.apps_of — 간단 공모전은 captain 배정을 살린다 · 무거우면 기존대로 제외")
    ok("captain" in DC.apps_of(SIMPLE) and "dawn" in DC.apps_of(SIMPLE), f"간단 공모전 apps_of: {DC.apps_of(SIMPLE)}")
    ok("captain" not in DC.apps_of(HEAVY) and "dawn" in DC.apps_of(HEAVY), f"영상 공모전 apps_of: {DC.apps_of(HEAVY)}")
    ok(DC.is_simple_contest(SIMPLE) is True and DC.is_simple_contest(HEAVY) is False, "is_simple_contest 일치")

    print("[3] dawn_contests.card_for — 캡틴 카드에 트랙 표시 · 승인 잠금 문구 유지")
    card = DC.card_for(SIMPLE, "captain")
    ok(card.get("contest_simple_track") is True and card.get("executor") == "captain-fast-lane"
       and card.get("first_draft_only") is True and card.get("approval_lock") == "WAITING_APPROVAL",
       f"captain 카드 트랙 표시: {card.get('executor')} · {card.get('approval_lock')}")
    ok("승인 전 제출" in str(card.get("note") or ""), "카드 note 에 승인 전 제출 금지 유지")
    ok("contest_simple_track" not in DC.card_for(HEAVY, "dawn"), "영상 공모전 카드에는 트랙 표시 없음")

    print("[4] pending_publish.build — 승인대기 잠금 유지 + contest_simple_track 기록")
    import pending_publish as PP
    import platform_rate_guard as G
    import factory_intelligence as FI
    import opportunity_hunter as OH
    tmp = tempfile.mkdtemp(prefix="cct-")
    origs = (PP.QUEUE, PP.DAILY_DIR, PP.INDEX, PP.LIVE_REG, G.GUARD, G.write_state,
             FI.FAILURE_KB, FI.SUCCESS_MEM, FI.AB_FILE, OH.OH_FILE)
    try:
        PP.QUEUE = os.path.join(tmp, "q.json")
        PP.DAILY_DIR = os.path.join(tmp, "daily")
        PP.INDEX = os.path.join(tmp, "idx.json")
        PP.LIVE_REG = os.path.join(tmp, "live.json")
        json.dump({"items": []}, open(PP.LIVE_REG, "w", encoding="utf-8"))
        G.GUARD = os.path.join(tmp, "guard.json")
        G.write_state = lambda *a, **k: {}
        FI.FAILURE_KB = os.path.join(tmp, "kb.json")
        FI.SUCCESS_MEM = os.path.join(tmp, "mem.json")
        FI.AB_FILE = os.path.join(tmp, "ab.json")
        OH.OH_FILE = os.path.join(tmp, "oh.json")
        item = dict(SIMPLE, title="2027 고상금 텍스트·기획서 공모전 — 1등 기획안", body=BODY,
                    tags=["공모전", "기획서", "텍스트"], deliverables="기획서 10쪽",
                    deadline_confirmed=True, rights_ok=True, fee_krw=0, competition="low")
        q = PP.build({"slot": 1330, "edition": "2026-12-20", "items": [item]})
        rec = next((x for x in q["items"] if "ct-simple" in str(x.get("source") or "")), None)
        ok(bool(rec), "공모전 카드 생성")
        ok(bool(rec) and rec.get("status") in ("승인대기", "재생성") and rec.get("approval_required") is True,
           f"승인 잠금 유지 — status '{rec and rec.get('status')}' (대기 아님)")
        ok(bool(rec) and rec.get("contest_simple_track") is True and rec.get("executor") == "captain-fast-lane"
           and rec.get("first_draft_only") is True and rec.get("approval_lock") == "WAITING_APPROVAL",
           f"카드에 contest_simple_track 기록: {rec and rec.get('executor')}")
        ok(isinstance(q.get("contest_simple_track"), dict) and q["contest_simple_track"]["count"] >= 1
           and q["contest_simple_track"]["approval_lock"] == "WAITING_APPROVAL",
           f"대기열 요약 contest_simple_track: {q.get('contest_simple_track')}")
    finally:
        (PP.QUEUE, PP.DAILY_DIR, PP.INDEX, PP.LIVE_REG, G.GUARD, G.write_state,
         FI.FAILURE_KB, FI.SUCCESS_MEM, FI.AB_FILE, OH.OH_FILE) = origs

    print()
    if FAILS:
        print("❌ 실패 %d건:" % len(FAILS))
        for f in FAILS:
            print("   -", f)
        return 1
    print("✅ 캡틴 간단 고상금 공모전 트랙 전체 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
