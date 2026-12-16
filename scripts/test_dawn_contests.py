#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🏆 공모전 최우선 1순위 연결 — 실행 테스트.

검사하는 것 (brief 그대로)
  ① data/dawn-contests.json 이 실제 배정 파이프라인에 읽히는가
  ② 4종(대빵·믿음·나이트호크·새벽엔진) 각자의 오늘 작업 목록 **맨 앞**이 자기 담당 공모전인가
  ③ 생산(production_bank)이 회차마다 dawn 공모전 패키지를 만들고 '대표 승인 대기'로 멈추는가
  ④ field_budget 이 새벽엔진의 공모전 칸을 growth 보다 먼저 잡는가
  ⑤ 승인 전 제출·발송·게시가 코드로 막히는가(대기열 '승인대기' · 자동 발행 후보 제외)

사용: python3 scripts/test_dawn_contests.py      (실패 시 exit 1)
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import dawn_contests as DC          # noqa: E402
import daily_100_dispatcher as D    # noqa: E402
import field_budget as FB           # noqa: E402
import production_bank as PB        # noqa: E402
import pending_publish as PP        # noqa: E402
import external_publish as EP       # noqa: E402

KST = PB.KST
NOW = datetime(2026, 12, 16, 20, 30, tzinfo=KST)
fails: list[str] = []


def check(cond: bool, label: str) -> None:
    if cond:
        print(f"  ✓ {label}")
    else:
        print(f"  ✗ {label}")
        fails.append(label)


def t_dawn() -> None:
    print("\n① 공모전 1순위 엔진 — data/dawn-contests.json")
    doc = DC.load()
    every = DC.items(doc)
    c = DC.counts(NOW, doc)
    check(len(every) >= 19, f"원본 19건 이상을 읽음 (실제 {len(every)})")
    check(c["priority"] >= 6, f"1순위 6건 이상(승인 대기 + 제작) (실제 {c['priority']})")
    check(c["awaiting_approval"] >= 2, f"완성·승인 대기 2건 이상 (실제 {c['awaiting_approval']})")
    # 🏆 집중 모드 필수 조건 — 4종 모두 1순위 공모전을 하나 이상 갖는다(대빵·믿음 0건 문제 재발 방지)
    by_app = {r["key"]: r["assigned"] for r in DC.summary(NOW, doc)["by_app"]}
    check(all(by_app.get(k, 0) > 0 for k in DC.APP_KEYS),
          f"4종 모두 1순위 배정 있음 (실제 {by_app})")
    first = DC.priority_items(NOW, doc)[0]
    check(first.get("status") == "completed_awaiting_approval",
          f"맨 앞은 '완성·승인 대기' (실제 {first.get('id')} · {first.get('status')})")
    check(DC.apps_of(first) == ["dawn", "nighthawk"],
          f"assigned_to → 4종 키 해석 (실제 {DC.apps_of(first)})")
    blocked = [x for x in every if str(x.get("status") or "").startswith("blocked_")]
    check(all(not DC.is_priority(x, NOW) for x in blocked),
          f"차단 {len(blocked)}건은 1순위가 아님")


def t_gate() -> None:
    print("\n⑤ 승인 잠금(절대 안전장치)")
    item = DC.priority_items(NOW)[0]
    check(DC.submit_locked(item) is True, "승인 기록 없는 공모전은 제출 잠김")
    ok, why = DC.external_action_allowed({**item, "category": "contest"})
    check(ok is False and "대표 승인" in why, f"외부 행동 차단 사유 표시 ({why})")
    forged = json.loads(json.dumps(item))
    forged["approved_at"] = ""          # 자동화가 흉내 내도 승인으로 인정되지 않는다
    forged["approved_by"] = "auto"
    check(DC.submit_locked(forged) is True, "승인 기록 위조(auto)는 인정하지 않음")
    human = {**item, "category": "contest", "approved_at": "2026-12-16T21:00:00+09:00",
             "approved_by": "대표"}
    check(DC.external_action_allowed(human)[0] is True,
          "사람이 남긴 대표 승인 기록이 있을 때만 외부 행동 허용")


def t_dispatcher() -> None:
    print("\n② 오늘 작업 목록(by_app) — 공모전이 맨 앞")
    tmp = tempfile.mkdtemp(prefix="dc-dispatch-")
    D.DAILY = os.path.join(tmp, "daily.json")
    D.STATE = os.path.join(tmp, "state.json")
    D.MD_DIR = os.path.join(tmp, "md")
    doc = D.build_day("2026-12-16", force=True)
    for app, key in (("nighthawk", "nighthawk"), ("dawn", "dawn")):
        b = doc["by_app"][app]
        first = b["items"][0]
        check(first.get("priority_tier") == "contest",
              f"{app}: items[0] 이 공모전 (실제 {first['id']})")
        check(first.get("approval_required") is True, f"{app}: 첫 카드에 승인 잠금 표식")
        check(b.get("contest_first", 0) == len(DC.for_app(key, NOW)),
              f"{app}: contest_first {b.get('contest_first')} == 담당 공모전 수")
        check(all(not c.get("app") or c.get("app") == app for c in b["items"]),
              f"{app}: 다른 앱 공모전이 섞이지 않음")
    if D.focus_on():
        # 🏆 집중 모드 — 대빵·믿음도 공모전을 받고, 일반 100선 일거리는 배정되지 않는다.
        for app in ("daebbang", "faith"):
            b = doc["by_app"][app]
            check(b.get("contest_first", 0) > 0,
                  f"{app}: 집중 모드에서 공모전 {b.get('contest_first')}건 배정")
            check(b["items"][0].get("priority_tier") == "contest", f"{app}: 맨 앞이 공모전")
        check(doc.get("focus", {}).get("contest_only") is True, "배정표에 집중 모드 표식")
        check(doc["totals"].get("contests", 0) == sum(DC.for_app(k, NOW).__len__() for k in DC.APP_KEYS)
              or doc["totals"].get("contests", 0) > 0,
              f"공모전 배정 합계 {doc['totals'].get('contests')}건")
    else:
        for app in ("daebbang", "faith"):
            b = doc["by_app"][app]
            check(b.get("contest_first", 0) == 0,
                  f"{app}: 배정된 1순위 공모전 없음(assigned_to 기준) — {b.get('assigned')}건 일반 업무")
        check(doc["totals"].get("contests") == 12,
              f"공모전 배정 합계 12건(6×2앱) (실제 {doc['totals'].get('contests')})")
    md = open(os.path.join(tmp, "md", "daily-2026-12-16.md"), encoding="utf-8").read()
    check(md.find("최우선 1순위") < md.find("## 📦"), "배정표에서 공모전 절이 일반 업무보다 위")
    check("대표 승인 전 제출" in md, "배정표에 승인 전 제출 금지 문구")


def t_field_budget() -> None:
    print("\n④ 분야 예산 — 새벽엔진은 공모전 칸부터")
    blank = FB._blank("2026-12-16")
    if FB.focus_on():
        # 🏆 집중 모드 — 4종 전원이 contest 만 잡고, 일반 카테고리는 0건이다.
        p = FB.plan(NOW, blank)
        cats = [s["category"] for s in p["slots"]]
        check(cats and all(c == "contest" for c in cats), f"집중 모드: 계획이 전부 contest (실제 {cats})")
        check({s["field"] for s in p["slots"]} == set(FB.FIELDS), f"4종 전원 (실제 {sorted({s['field'] for s in p['slots']})})")
        pc = FB.plan_categories(NOW)
        paused = [k for k in ("content", "storefront", "growth", "youtube", "coupang", "affiliate") if pc.get(k)]
        check(not paused, f"일반 카테고리 예산 0 (실제 {paused})")
        return
    p = FB.plan(NOW, blank)
    cats = [s["category"] for s in p["slots"] if s["field"] == "dawn"]
    check(cats and cats[0] == "contest", f"새벽엔진 첫 칸이 contest (실제 {cats})")
    check(p.get("contests", {}).get("available") is True, "생산 계획에 공모전 현황이 붙음")
    # 공모전을 다 만든 뒤에는 growth 로 넘어간다(예산은 그대로 10건)
    spent = json.loads(json.dumps(blank))
    spent["fields"]["dawn"]["by_category"] = {"contest": 5}
    p2 = FB.plan(NOW, spent)
    cats2 = [s["category"] for s in p2["slots"] if s["field"] == "dawn"]
    check(cats2 and cats2[0] == "growth", f"contest 5칸 소진 뒤에는 growth (실제 {cats2})")
    # 착수 대상 4건을 모두 한 번씩 만들면(24시간 장부) 공모전 칸을 잡지 않고 growth 로 간다 — 재생산 금지
    old_p = DC.PRODUCED
    DC.PRODUCED = os.path.join(tempfile.mkdtemp(prefix="dc-prod2-"), "produced.json")
    try:
        IDs = [x["id"] for x in DC.pending_production(NOW)]
        DC.mark_produced(IDs, NOW)
        p3 = FB.plan(NOW, blank)
        cats3 = [s["category"] for s in p3["slots"] if s["field"] == "dawn"]
        check(cats3 and cats3[0] == "growth", f"오늘 다 만든 뒤에는 재생산 없이 growth (실제 {cats3})")
    finally:
        DC.PRODUCED = old_p


def t_production() -> None:
    print("\n③ 회차 생산 — dawn 패키지가 나오고 승인 대기로 멈춤")
    old_count, old_enabled = dict(PB.CATEGORY_COUNT), PB.FIELD_ENABLED
    old_focus = PB.focus_on
    PB.focus_on = lambda: False            # 이 테스트는 일반 모드 경로를 검사한다(집중 모드는 t_focus)
    old_classic = PB.build_classic_demand
    old_prod = DC.PRODUCED
    PB.build_classic_demand = lambda slot, now: []      # 테스트는 외부 조회·캐시 쓰기를 하지 않는다
    DC.PRODUCED = os.path.join(tempfile.mkdtemp(prefix="dc-produced-"), "produced.json")
    try:
        PB.CATEGORY_COUNT = {"content": 0, "storefront": 0, "contest": 1, "growth": 0,
                             "youtube": 0, "coupang": 0, "affiliate": 0, "brief": 0}
        PB.FIELD_ENABLED = False
        ids = []
        for slot in (1, 2, 3):
            items = PB.build_production(slot, NOW)
            contest = [x for x in items if x["category"] == "contest"]
            check(len(contest) == 1, f"slot {slot}: 공모전 카드 1건 (실제 {len(contest)})")
            if not contest:
                continue
            card = contest[0]
            ids.append(card["id"])
            check(card["id"].startswith("pr-dawn-"), f"slot {slot}: dawn 공모전에서 나옴({card['id']})")
            check(card.get("approval_required") is True, f"slot {slot}: approval_required 표식")
            check("대표 승인" in str((card.get("up") or {}).get("site")),
                  f"slot {slot}: 업로드 계획이 '대표 승인 대기'")
            check("제출 잠금" in card["body"], f"slot {slot}: 본문에 제출 잠금 안내")
        check(len(set(ids)) == len(ids), f"회차마다 다른 공모전({len(set(ids))}종)")
        # 착수 대상은 4건 — 회차를 더 돌려도 이미 만든 공모전은 다시 만들지 않는다(중복 생성 금지)
        more = []
        for slot in range(4, 10):
            more += [x["id"] for x in PB.build_production(slot, NOW) if x.get("dawn_id")]
        ready_n = len([x for x in DC.priority_items(NOW) if x.get("status") == "ready_for_creation"])
        check(len(more) <= ready_n, f"남은 착수 건({ready_n})을 넘겨 만들지 않는다 (추가 {len(more)}건)")
        check(not (set(more) & set(ids)), f"이미 만든 공모전 재생산 0건 (겹침 {sorted(set(more) & set(ids))})")
    finally:
        DC.PRODUCED = old_prod
        PB.build_classic_demand = old_classic
        PB.CATEGORY_COUNT = old_count
        PB.FIELD_ENABLED = old_enabled
        PB.focus_on = old_focus


def t_publish_lock() -> None:
    print("\n⑤-2 대기열·자동 발행 — 승인 전에는 나가지 않는다")
    tmp = tempfile.mkdtemp(prefix="dc-queue-")
    old = (PP.QUEUE, PP.DAILY_DIR)
    old_ws = PP.G.write_state
    PP.G.write_state = lambda q: None                  # 테스트는 실제 한도 장부(data/platform-guard.json)를 건드리지 않는다
    try:
        PP.QUEUE = os.path.join(tmp, "pending.json")
        PP.DAILY_DIR = os.path.join(tmp, "daily")
        raw = DC.priority_items(NOW)[0]
        card = DC.bank_card(raw, NOW)
        card.update({"id": "pr-dawn-test-1", "category": "contest", "kind": "공모전 패키지",
                     "body": RAW_BODY, "track": "🏆 1순위 공모전"})
        q = PP.build({"items": [card]})
        locked = [x for x in q["items"] if x.get("status") == "승인대기"]
        normal = [x for x in q["items"] if x.get("status") == "대기"]
        check(len(locked) == 1, f"공모전 카드가 '승인대기'로 1건 (실제 {len(locked)})")
        check(not normal, f"'대기'(자동 발행 대상)로는 0건 (실제 {len(normal)})")
        check(q.get("approval_pending") == 1, f"큐 요약 approval_pending={q.get('approval_pending')}")
        check(all(x.get("platform_key") == "ceo_approval" for x in locked), "플랫폼은 '대표 승인 대기'")
        cand = EP.candidates()
        check(all(c.get("category") != "contest" for c in cand),
              f"외부 발행 후보에 공모전 0건 (후보 {len(cand)}건)")
    finally:
        PP.G.write_state = old_ws
        PP.QUEUE, PP.DAILY_DIR = old


def t_focus() -> None:
    """🏆 공모전 집중 모드 — 4종이 각자 공모전 카드를 1장씩 만들고 전부 승인 잠금으로 끝난다.

    2026-12-16 대표 지시 #43238·#43256·#43292: 일반 작업을 멈추고 4종 전부 공모전만.
    """
    print("\n⑥ 집중 모드 — 4종 전원 공모전 카드 · 승인 잠금")
    old_focus = PB.focus_on
    old_plan = PB.FIELD_PLAN
    old_prod = DC.PRODUCED
    DC.PRODUCED = os.path.join(tempfile.mkdtemp(prefix="dc-focus-"), "produced.json")
    try:
        PB.focus_on = lambda: True
        PB.FIELD_PLAN = {"slots": [{"field": k, "category": "contest"} for k in DC.APP_KEYS]}
        items = PB.build_production(1, NOW)
        fields = [x.get("field") for x in items]
        check(len(items) == 4, f"4종 카드 4건 (실제 {len(items)})")
        check(sorted(fields) == sorted(DC.APP_KEYS), f"대빵·믿음·나이트호크·새벽엔진 전원 (실제 {fields})")
        check(all(x.get("category") == "contest" for x in items), "전부 category=contest")
        check(all(x.get("approval_required") is True for x in items), "전부 approval_required")
        check(all(x.get("audience") == "internal" for x in items), "전부 내부용(자동 게시 없음)")
        check(all("대표 승인" in str((x.get("up") or {}).get("site")) for x in items),
              "업로드 계획이 '대표 승인 대기'")
        kinds = {x.get("kind") for x in items}
        check(kinds <= {"제작", "승인요청", "발굴"}, f"카드 종류가 제작/승인요청/발굴 (실제 {kinds})")
    finally:
        PB.focus_on = old_focus
        PB.FIELD_PLAN = old_plan
        DC.PRODUCED = old_prod


RAW_BODY = ("**한 줄 컨셉**\n부산의 평생교육을 15초로 보여주는 영상\n\n" + "본문 " * 120)


def main() -> int:
    print("🏆 공모전 최우선 1순위 연결 — 실행 테스트")
    t_dawn()
    t_dispatcher()
    t_field_budget()
    t_production()
    t_focus()
    t_gate()
    t_publish_lock()
    print()
    if fails:
        print(f"실패 {len(fails)}건:")
        for f in fails:
            print(f"  - {f}")
        return 1
    print("✅ 전부 통과 — 4종 오늘 작업 맨 앞 · 회차 생산 · 승인 잠금 3중 확인")
    return 0


if __name__ == "__main__":
    sys.exit(main())
