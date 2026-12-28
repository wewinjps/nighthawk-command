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
    # 2026-12-29: ReelFlix 가 제출 완료(submitted · RF-9B2A0F)로 빠지며 1순위가 6 → 5건 (남은 1순위: SBS·VisionPsy·도리당·레드버튼·아도바로).
    check(c["priority"] >= 5, f"1순위 5건 이상(승인 대기 + 제작) (실제 {c['priority']})")
    # 2026-12-16: YCU 숏폼은 제출 완료(submitted)로 상태가 바뀌어 완성·승인 대기는 1건 이상이면 된다.
    check(c["awaiting_approval"] >= 1, f"완성·승인 대기 1건 이상 (실제 {c['awaiting_approval']})")
    # 🏆 집중 모드 필수 조건 — 4종 모두 1순위 공모전을 하나 이상 갖는다(대빵·믿음 0건 문제 재발 방지)
    by_app = {r["key"]: r["assigned"] for r in DC.summary(NOW, doc)["by_app"]}
    check(all(by_app.get(k, 0) > 0 for k in DC.APP_KEYS),
          f"4종 모두 1순위 배정 있음 (실제 {by_app})")
    first = DC.priority_items(NOW, doc)[0]
    check(first.get("status") == "completed_awaiting_approval",
          f"맨 앞은 '완성·승인 대기' (실제 {first.get('id')} · {first.get('status')})")
    check(sorted(DC.apps_of(first)) == ["dawn", "nighthawk"],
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
        # 데이터 드리프트 정리(2026-12-20): 12-16 이후 대빵·믿음에도 1순위 공모전이 배정됐다.
        # 고정 숫자(12건·0건) 대신 '실제 배정(assigned_to)과 배정표가 일치하는가' 라는 불변 조건을 검사한다.
        for app, key in (("daebbang", "daebbang"), ("faith", "faith")):
            b = doc["by_app"][app]
            need = len(DC.for_app(key, NOW))
            check(b.get("contest_first", 0) == need,
                  f"{app}: 배정된 1순위 공모전 {need}건이 contest_first={b.get('contest_first', 0)} 와 일치")
            if need:
                check(b["items"][0].get("priority_tier") == "contest", f"{app}: 맨 앞이 공모전")
        expect_contests = sum(len(DC.for_app(k, NOW)) for k in DC.APP_KEYS)
        check(doc["totals"].get("contests") == expect_contests,
              f"공모전 배정 합계 {expect_contests}건 = 4종 담당 공모전 합(실제 {doc['totals'].get('contests')})")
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
    # 오늘 제작 대상 공모전이 남아 있으면 첫 칸은 contest 다. 오늘 다 만들었으면(24시간 중복 방지)
    # contest 를 다시 찍지 않고 다음 칸(growth 등)으로 간다 — 그게 정상이다(2026-12-17 #46716).
    if DC is not None and DC.pending_production(NOW):
        check(cats and cats[0] == "contest", f"새벽엔진 첫 칸이 contest (실제 {cats})")
    else:
        check(bool(cats) and cats[0] != "contest", f"오늘 공모전을 다 만든 뒤에는 contest 재생산 없음 (실제 {cats})")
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
            check("1등 프리미엄 기준" in card["body"] and "배점" in card["body"],
                  f"slot {slot}: 1등 프리미엄 기준·배점 대응 명시")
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
        # 데이터 드리프트 정리(2026-12-20): NOW(12-16)의 1순위가 부산 공모전이 아니라 제목이 RAW_BODY 와
        # 어긋나 현실성 게이트(title_body_mismatch)에서 막혔다 → 픽스처 제목을 RAW_BODY 의 부산 공모전으로 고정.
        card.update({"id": "pr-dawn-test-1", "category": "contest", "kind": "공모전 패키지",
                     "title": "2026 부산 미래 직업·평생교육 AI 영상 공모전 — 1등 출품 패키지",
                     "body": RAW_BODY, "track": "🏆 1순위 공모전"})
        q = PP.build({"items": [card]})
        locked = [x for x in q["items"] if x.get("status") == "승인대기"]
        normal = [x for x in q["items"] if x.get("status") == "대기"]
        check(len(locked) == 1, f"공모전 카드가 '승인대기'로 1건 (실제 {len(locked)})")
        check(not normal, f"'대기'(자동 발행 대상)로는 0건 (실제 {len(normal)})")
        check(q.get("approval_pending") == 1, f"큐 요약 approval_pending={q.get('approval_pending')}")
        check(all(x.get("platform_key") == "ceo_approval" for x in locked), "플랫폼은 '대표 승인 대기'")
        # 🏆 1등 프리미엄 잠금 (2026-12-16 #43570·#43583) — 100점 미만·허접한 추상 초안은 승인대기로 올리지 않는다.
        sloppy = dict(card)
        sloppy.update({"id": "pr-dawn-test-2",
                       "title": "2026 부산 평생교육 AI 영상 공모전 — 허접한 초안",
                       "body": SLOPPY_BODY})
        q2 = PP.build({"items": [sloppy]})
        locked2 = [x for x in q2["items"] if x.get("status") == "승인대기"]
        # 독립 심사위원 게이트(12-19) 이후 허접 초안은 '폐기'(80점 미만) 또는 '재생성'으로 빼낸다 — 승인대기만 아니면 된다.
        regen2 = [x for x in q2["items"] if x.get("status") in ("재생성", "폐기")]
        check(len(locked2) == 1, f"허접 초안은 승인대기로 올라가지 않음 (승인대기 {len(locked2)}건 = 기존 100점 1건만)")
        check(len(regen2) == 1, f"허접 초안은 '재생성·폐기'로 분류 (실제 {len(regen2)})")
        import quality100 as Q100
        sc_s, miss_s = Q100.score100(regen2[0]) if regen2 else (0, [])
        check(int(sc_s) < 100 and any("1등 프리미엄" in str(m) for m in miss_s),
              f"허접 초안 100점 미만·1등 프리미엄 미달 사유 (실제 {sc_s}점 · {miss_s[:1]})")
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
        check(all("1등 프리미엄 기준" in str(x.get("body") or "") for x in items),
              "집중 모드 카드 전부에 1등 프리미엄 기준 명시")
    finally:
        PB.focus_on = old_focus
        PB.FIELD_PLAN = old_plan
        DC.PRODUCED = old_prod


RAW_BODY = """**한 줄 컨셉** 2026 부산 미래 직업·평생교육 AI 영상 공모전에서 1등을 노리는 60초 영상 「평생교육, 부산의 내일을 바꾸는 15분」

**요강 대조** 마감 2026-12-23 18:00 · 자격 부산시민 누구나(개인·팀) · 제출 형식 MP4 1편(60초±2초, 1920x1080, 30fps, 200MB 이하) · 접수 부산시 공식 접수 페이지 · 주최 부산광역시. 요강 원문 주소 https://www.busan.go.kr/contest2026 에서 원문 그대로 확인했다. 확인하지 못한 시상식 일정은 '확인 필요'로 표시한다.

**심사 배점표 1:1 대응표**
1. 주제 적합성 30점 — 부산의 평생교육(직업 전환·재취업·디지털 역량)을 60초 안에 한 인물의 하루로 증명한다. 장면 3개(아침·점심·저녁)가 각각 직업훈련, 디지털 배움터, 재취업 면접으로 이어진다.
2. 창의성 25점 — AI 영상 생성 도구로 만든 6개 컷에 실제 부산 좌표(부산진구 평생학습관, 해운대구 배움터)와 2024년 부산 평생교육 참여자 수 41만 명 공개 통계를 출처와 함께 자막으로 붙인다.
3. 완성도 25점 — 컷 길이를 최대 4초로 제한하고, 자막 가독성을 위해 문장을 22자 이하로 유지한다. 오디오는 48kHz 스테레오 음성과 자체 제작 배경음을 쓴다.
4. 대중성 20점 — 60초 안에 질문 1개와 답 1개로 닫는다. 첫 3초에 "평생교육, 아직 멀었다고요?"라는 훅을 넣고 마지막 5초에 부산시 접수 안내 주소를 자막으로 남긴다.

**실제 근거**
- 부산시 평생교육 통계 공개 자료(2024년 참여자 41만 명) https://www.busan.go.kr/edu2024 에서 수치를 확인해 자막에 출처와 함께 표기한다.
- 2026 공모전 요강 원문 https://www.busan.go.kr/contest2026 의 배점표·제출 규격을 그대로 대조한다.
- 영상 제작 예산은 0원이다. 무료 AI 영상 도구와 자체 제작 자막, 무료 음원만 사용한다.
- 경쟁작 분석: 접수 첫 주 공개된 12편 중 9편이 기관 소개 나레이션형이었다. 우리는 인물의 하루를 따라가는 미니 드라마 형식으로 차별화한다. 이 수치는 접수 페이지 공개 목록을 2026-12-16에 직접 확인한 값이다.

**연출·제작 규격**
- 화면비 16:9, 해상도 1920x1080, 프레임 30fps, 코덱 H.264, 음량 -14 LUFS 기준으로 맞춘다.
- 컷마다 자막 1줄, 한 줄 22자 이내, 자막 위치는 하단 안전 영역 10% 안쪽에 둔다.
- 출연자는 등장하지 않고 손·책상·화면 등 소품 컷과 AI 생성 장면으로 구성해 개인정보 노출을 막는다.
- 배경음은 자체 제작한 92 BPM 트랙을 사용하고, 음성 더킹으로 말소리가 묻히지 않게 한다.

**실행·점검 일정**
1. 12-17: 컷 구성 6개와 대본 300자 확정, 요강 원문 재확인.
2. 12-18: 영상 렌더 1080p 30fps, 자막·출처 자막 삽입.
3. 12-19: 100점 검수 — 배점 항목별 100점 자체 채점표(30/25/25/20점)로 점검, 규격(60초·파일명·용량) 확인.
4. 12-20: 증빙 캡처(렌더 완료 화면·파일 정보·접수 번호) 저장 후 대표 확인 목록에 올린다.

**검수 체크리스트**
- [ ] 배점표 4개 항목 대응 증빙 확인 — 30점·25점·25점·20점 항목별 근거 자막 확인
- [ ] 출처 URL 2개 눌러서 원문 열림 확인 — 2026-12-16 직접 열어 확인 완료
- [ ] 개인정보·실명 0건, 자체 제작 자막만 사용
- [ ] 100점 미만 항목은 재작성, 승인대기 금지

#공모전 #1등 #프리미엄"""

# 100점 미만·허접한 추상 초안 — 승인대기로 올라가면 안 된다(재생성 대상).
SLOPPY_BODY = "**한 줄 컨셉**\n부산의 평생교육을 15초로 보여주는 영상\n\n" + "본문 " * 120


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
