#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧪 Work Contract · Q1/Q2 · 재고 없는 공장 · UTM CTA 자체 점검 (2026-12-19 · Step 1·2)

  python3 scripts/test_work_contract_utm.py     (네트워크 0회 · 실제 data/ 파일은 건드리지 않는다)
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


BODY = ("연말정산은 1월에 몰아서 하는 일이 아니라 12월에 미리 재료를 모아 두는 일입니다. "
        "카드 사용 내역과 의료비 영수증을 한 폴더에 정리하면 1월에 서류를 다시 찾지 않아도 됩니다. ") * 12


def main() -> int:
    import work_contract as WC

    print("[1] 서비스 관련성 — 관련 콘텐츠에만 CTA")
    cap = {"title": "캡틴 AI로 블로그 글 30분 만에 끝내는 법", "body": "무료 AI 비서 캡틴 AI 사용법 " + BODY,
           "tags": ["캡틴 AI", "자동화"]}
    mart = {"title": "마트 점장이 쓰는 POP 문구 20가지", "body": "동네 가게 매장 진열과 행사 라벨 " + BODY,
            "tags": ["마트", "POP"]}
    jinju = {"title": "진주 국시집 방문 후기 — 잔치국수 한 그릇", "body": "진주면사무소국시집 국수 이야기 " + BODY,
             "tags": ["진주", "국수"]}
    plain = {"title": "2027 연말정산 준비 — 12월에 끝내는 7가지 체크리스트",
             "body": "공제 항목과 영수증 정리 순서를 정리했습니다. " + BODY, "tags": ["연말정산", "절약"]}
    ok(WC.service_for_item(cap) == "captain-ai", "캡틴 AI 글 → captain-ai")
    ok(WC.service_for_item(mart) == "martpop", "마트 글 → martpop")
    ok(WC.service_for_item(jinju) == "jinju", "진주국시집 글 → jinju")
    ok(WC.service_for_item(plain) == "", "무관한 일반 글 → CTA 없음")

    print("[2] UTM URL — 7개 파라미터만 · 개인정보 0건")
    u = WC.build_utm_url("captain-ai", source="telegraph", medium="article", campaign="funnel",
                         content="pp-123", job_id="nh-20261219-abcd1234", factory_id="3")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
    ok(set(q) == {"utm_source", "utm_medium", "utm_campaign", "utm_content", "service", "job_id", "factory_id"},
       f"파라미터 정확히 7개: {sorted(q)}")
    ok(q["service"] == ["captain-ai"] and q["job_id"] == ["nh-20261219-abcd1234"] and q["factory_id"] == ["3"],
       "service·job_id·factory_id 실림")
    ok(u.startswith(WC.SERVICE_TARGETS["captain-ai"] + "?"), "대상 URL = 캡틴 AI 랜딩")
    ok(not any(x in u for x in ("@", "010-", "장평세")), "개인정보 0건")
    blk = WC.cta_block_for("captain-ai", u)
    ok(u in blk and "캡틴 AI" in blk, "CTA 블록에 추적 링크·서비스 이름")
    ok(WC.cta_block_for("", u) == "", "서비스 없으면 CTA 빈 문자열")

    print("[3] external_publish.run(dry) — 관련 글에만 CTA 삽입 · 무관 글은 본문 그대로")
    import external_publish as EP
    import publish_adapters as PA
    tmp = tempfile.mkdtemp(prefix="wc-")
    orig = (EP.candidates, PA.status, EP.LOG, EP.G.check, EP.G.cap, EP.G.record,
            EP.sync_blogger, EP.sync_devto)
    try:
        EP.LOG = os.path.join(tmp, "ext.json")
        EP.G.check = lambda *a, **k: {"ok": True}
        EP.G.cap = lambda ch: {"daily": 5}
        EP.G.record = lambda *a, **k: None
        EP.sync_blogger = lambda: {"ok": True, "skipped": "test"}     # 네트워크·data 파일 무변경
        EP.sync_devto = lambda: {"ok": True, "skipped": "test"}
        PA.status = lambda: {"adapters": [{"key": "telegraph", "ready": True, "label": "Telegraph", "state": "ok"}]}

        def item_of(x, iid):
            return {"id": iid, "title": x["title"], "body": x["body"], "tags": x.get("tags") or [],
                    "source": "queue", "priority": 0, "image": "", "category": "content", "cta": [],
                    "link": "", "job_id": "nh-20261219-0000000a", "factory_id": 3, "expected_value": 1000}

        EP.candidates = lambda: [item_of(cap, "pp-cap-001")]
        r1 = EP.run("telegraph", per_channel=1, dry=True)
        s1 = (r1.get("sent") or [{}])[0]
        ok(s1.get("cta_added") is True and s1.get("service") == "captain-ai", "관련 글 → CTA 삽입")
        ok("utm_source=telegraph" in (s1.get("funnel_url") or "") and "job_id=nh-20261219-0000000a" in (s1.get("funnel_url") or ""),
           "UTM 에 채널·job_id 반영")

        EP.candidates = lambda: [item_of(plain, "pp-plain-001")]
        r2 = EP.run("telegraph", per_channel=1, dry=True)
        s2 = (r2.get("sent") or [{}])[0]
        ok(s2.get("cta_added") is False and not s2.get("funnel_url"), "무관한 일반 글 → CTA 미삽입")
    finally:
        (EP.candidates, PA.status, EP.LOG, EP.G.check, EP.G.cap, EP.G.record,
         EP.sync_blogger, EP.sync_devto) = orig

    print("[4] Work Contract — job_id·factory_id·stage(PRODUCED ≠ SELLABLE)")
    f = WC.contract_fields({"id": "c1", "category": "content", "track": "콘텐츠", "title": cap["title"],
                            "body": cap["body"], "expected_value": 3200},
                           day="2026-12-19", source_key="content:c1", category="content", status="대기")
    ok(f["job_id"].startswith("nh-20261219-") and len(f["job_id"]) == 20, f"job_id 형식: {f['job_id']}")
    ok(f["factory_id"] == 3 and f["factory"] == "믿음", "content → 3공장 믿음")
    ok(WC.factory_id_for("contest") == 2 and WC.factory_id_for("coupang") == 4 and WC.factory_id_for("youtube") == 5,
       "카테고리 → 공장 매핑")
    ok(f["expected_value"] == 3200 and f["stage"] == "READY_TO_SUBMIT" and f["next_stage"] == "SUBMITTED",
       f"stage 흐름: {f['stage']} → {f['next_stage']}")
    ok(WC.stage_from_status("대기") == "READY_TO_SUBMIT" and WC.stage_from_status("재생성") == "TARGETED_REWORK"
       and WC.stage_from_status("완료") == "LISTED", "기존 status → stage 호환")
    old_card = {"id": "x1", "status": "대기", "category": "coupang", "source": "coupang:x1"}
    WC.ensure_contract(old_card, day="2026-12-19")
    ok(old_card.get("job_id", "").startswith("nh-") and old_card.get("stage") == "READY_TO_SUBMIT"
       and old_card.get("status") == "대기", "기존 카드 호환 — 필드만 추가, status 불변")

    print("[5] Q2 판매 가능성 검사 · 거절 사유 분류 → TARGETED_REWORK")
    good = {"title": "마트 POP 문구 20가지", "body": BODY, "platform_key": "store",
            "link": "https://wewinjps.github.io/nighthawk-command/shop.html", "tags": ["마트"], "status": "대기"}
    ok(WC.sellability_check(good)["ok"] is True, "Q2 통과")
    bad = dict(good, body="짧음")
    r = WC.sellability_check(bad)
    ok(r["ok"] is False and any("본문" in x for x in r["reasons"]), f"Q2 반려: {r['reasons']}")
    pii = dict(good, body=BODY + " 연락처 010-1234-5678")
    ok(WC.sellability_check(pii)["ok"] is False, "Q2 개인정보 반려")
    rj = WC.classify_rejection("품질 기준 미달(85점 < 90) 또는 자리표시")
    ok(rj["root_cause"] in WC.ROOT_CAUSES and rj["stage"] == "TARGETED_REWORK" and rj["rework_action"],
       f"거절 분류 → {rj['root_cause']} · {rj['rework_action'][:30]}")
    ok(WC.classify_rejection("개인정보 감지: phone")["root_cause"] == "POLICY_PII", "개인정보 → POLICY_PII")
    ok(WC.classify_rejection("처음 보는 사유")["root_cause"] == "UNKNOWN", "미분류 → UNKNOWN")

    print("[6] 재고 없는 공장 — 재고 증가 시 신규 저가치 생산 억제 · 유휴 우선순위")
    low = [{"status": "대기", "category": "content"} for _ in range(5)]
    st_low = WC.inventory_state(low)
    ok(st_low["suppress_new_production"] is False and st_low["pressure"] == "LOW", "대기 5건 → 정상 생산")
    mid = [{"status": "대기", "category": "content"} for _ in range(14)] + [{"status": "재생성"}] * 2
    st_mid = WC.inventory_state(mid)
    ok(st_mid["suppress_new_production"] is True and st_mid["pressure"] == "MEDIUM", "대기 14건 → 억제(MEDIUM)")
    hi = [{"status": "대기"}] * 24
    ok(WC.inventory_state(hi)["pressure"] == "HIGH", "대기 24건 → HIGH")
    plan = WC.apply_idle_flags(WC.idle_priority_plan(mid))
    ok([p["rank"] for p in plan] == list(range(1, 9)), "유휴 우선순위 1~8")
    ok(plan[0]["name"] == "기존 입점·판매" and plan[0]["first_actionable"] is True, "① 기존 입점·판매 우선")
    ok(plan[1]["name"] == "실패 재작업" and plan[1]["active"] is True, "② 실패 재작업 활성(재생성 2건)")
    ok(plan[7]["name"] == "신규 생산" and plan[7]["active"] is False, "⑧ 신규 생산은 억제")

    print("[7] pending_publish.build 통합 — 계약 필드·inventory·idle_priority 기록")
    import pending_publish as PP
    import platform_rate_guard as G
    tmp2 = tempfile.mkdtemp(prefix="wc-q-")
    origs = (PP.QUEUE, PP.DAILY_DIR, PP.INDEX, PP.LIVE_REG, G.GUARD, G.write_state)
    try:
        PP.QUEUE = os.path.join(tmp2, "q.json")
        PP.DAILY_DIR = os.path.join(tmp2, "daily")
        PP.INDEX = os.path.join(tmp2, "idx.json")
        PP.LIVE_REG = os.path.join(tmp2, "live.json")
        json.dump({"items": []}, open(PP.LIVE_REG, "w", encoding="utf-8"))
        G.GUARD = os.path.join(tmp2, "guard.json")
        G.write_state = lambda *a, **k: {}
        elite = {"id": "wc-test-1", "category": "content", "kind": "가이드",
                 "title": "2027 연말정산 준비 — 12월에 끝내는 7가지 체크리스트", "body": BODY,
                 "tags": ["연말정산", "절약", "가이드"], "quality": {"score": 95, "pass": True, "missing": []},
                 "cta": [{"label": "전체 상품", "url": "https://wewinjps.github.io/nighthawk-command/shop.html"}],
                 "up": {"site": "네이버 블로그", "how": "글쓰기 → 발행"}, "artifact": "product",
                 "made_at": "2026-12-19T09:00:00+09:00"}
        q = PP.build({"slot": 2346, "edition": "2026-12-19", "items": [elite]})
        card = next((x for x in q["items"] if "wc-test-1" in str(x.get("source") or "")), None)
        ok(bool(card) and str(card.get("job_id") or "").startswith("nh-20261219-"), "카드에 job_id")
        ok(bool(card) and card.get("factory_id") == 3 and card.get("stage") in WC.STAGES
           and card.get("stage") == WC.stage_from_status(card.get("status")),
           "카드에 factory_id·stage (status 와 같은 단계)")
        ok("expected_value" in (card or {}) and "next_stage" in (card or {}) and "retry_count" in (card or {}),
           "expected_value·next_stage·retry_count 필드")
        ok(isinstance(q.get("inventory"), dict) and "suppress_new_production" in q["inventory"],
           "pending-publish.json 에 inventory 기록")
        ok(isinstance(q.get("idle_priority"), list) and len(q["idle_priority"]) == 8,
           "pending-publish.json 에 idle_priority 8단계")
    finally:
        PP.QUEUE, PP.DAILY_DIR, PP.INDEX, PP.LIVE_REG, G.GUARD, G.write_state = origs

    print("[8] 독립 심사위원 게이트 · 수상 가능성 점수화 (#51409)")
    import contest_judge as CJ
    strong = {"id": "c-a", "title": "2027 AI 영상 공모전 — 1등 출품 패키지", "category": "contest",
              "status": "ready_for_creation", "scope": "domestic", "prize_krw": 50_000_000,
              "fee_krw": 0, "deadline_iso": "2027-01-25T23:59:00+09:00", "deadline_confirmed": True,
              "rights_ok": True, "ai_policy": "AI 제작 허용", "deliverables": "4분 영상", "competition": "low"}
    weak = {"id": "c-b", "title": "작은 공모전", "category": "contest", "status": "ready_for_creation",
            "scope": "global", "prize_krw": 100_000, "fee_krw": 30000, "deadline_iso": "2026-12-21T23:59:00+09:00"}
    ab = CJ.award_probability(strong, now=__import__("datetime").datetime(2026, 12, 19, tzinfo=CJ.KST))
    aw = CJ.award_probability(weak, now=__import__("datetime").datetime(2026, 12, 19, tzinfo=CJ.KST))
    ok(ab["score"] > aw["score"] and ab["grade"] in ("S", "A", "B"), f"수상 가능성 점수: 강 {ab['score']} > 약 {aw['score']}")
    sel = CJ.select_focus([strong, weak], now=__import__("datetime").datetime(2026, 12, 19, tzinfo=CJ.KST), top_n=1)
    ok(len(sel["selected"]) == 1 and sel["selected"][0]["id"] == "c-a" and sel["deprioritized"][0]["id"] == "c-b",
       "다작 금지 — 상위 소수만 집중 선정")

    good_card = {"title": "2027 연말정산 준비 — 12월에 끝내는 7가지 체크리스트", "category": "contest",
                 "body": BODY, "tags": ["연말정산", "절약", "가이드"],
                 "cta": [{"label": "x", "url": "https://wewinjps.github.io/nighthawk-command/shop.html"}],
                 "platform": "대표 승인 대기", "bundle": "공모전 패키지"}
    bad_card = {"title": "허접한 초안", "category": "contest", "body": "짧은 초안입니다.", "tags": []}
    jr_bad = CJ.judge_review(bad_card)
    ok(jr_bad["verdict"] in ("DISCARD", "AUTO_IMPROVE") and jr_bad["judge_score"] < 90
       and any("심사위원 관점" in w for w in jr_bad["why_reject"]),
       f"약한 초안 → {jr_bad['verdict']} ({jr_bad['judge_score']}점) · 심사위원 관점 사유")
    ok(jr_bad["improve_actions"] and jr_bad["independent"] is True, "자동 개선 액션·독립 심사 표시")
    pii_card = dict(good_card, body=BODY + " 연락처 010-1234-5678")
    jr_pii = CJ.judge_review(pii_card)
    ok(jr_pii["verdict"] == "DISCARD", f"개인정보 카드 → 폐기 ({jr_pii['judge_score']}점)")
    ok(CJ.TH_DISCARD == 80 and CJ.TH_IMPROVE == 90 and CJ.TH_FINAL == 95, "임계값 80/90/95")

    import aurora_product_gate as AGATE
    gr = AGATE.evaluate_card(good_card, use_remote=False)
    ok("judge" in gr and gr.get("judge_verdict") in CJ.VERDICTS, "aurora_product_gate ↔ 심사위원 연결")
    ok(gr.get("decision") == "WAITING_APPROVAL", "공모전 승인 잠금 유지")

    print()
    if FAILS:
        print("❌ 실패 %d건:" % len(FAILS))
        for f in FAILS:
            print("   -", f)
        return 1
    print("✅ 전체 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
