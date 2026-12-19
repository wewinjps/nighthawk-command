#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧪 ④⑤⑥ + 자율 수익 공장 10대 엔진 + Opportunity Hunter 자체 점검 (2026-12-20 · network 0)

  python3 scripts/test_factory_intelligence.py

  [1]  Multi-Judge 합의(평균/중앙값 + 이상치 완화)
  [2]  TARGETED_REWORK 실행 경로(해당 부위만 수정 · 전체 재생성 0 · fixer 허용 부위 제한)
  [3]  P7 수익가중 Scheduler — (입점확률 × 판매확률 × 예상수익) / 자원비
  [4]  #51621 적정품질(GOOD_ENOUGH_TO_SELL vs PREMIUM_QUALITY) · 품질/시간/자원 예산
  [5]  Blocked Job Isolation — 실패한 Job 1건만 격리 · 공장 Queue 계속
  [6]  TIME_TO_SELL · SALES_STAGE_COUNT / PRODUCED_COUNT 효율
  [7]  10대 엔진 — 입점확률·판매확률·실패KB·수명주기·자동폐기·중복제거·성공기억·A/B·Dead-End·공장재배분
  [8]  Opportunity Hunter — 발견→검증→스코어링→pilot→scale/kill
  [9]  pending_publish.build 통합 — 새 필드·게이트가 실제 대기열에 기록된다
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("NH_CONTEST_JUDGE_LLM", "0")

FAILS: list[str] = []
KST = timezone(timedelta(hours=9))


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


BODY = ("## 왜 지금 이 표가 필요한가\n"
        "연말정산 준비는 1월에 몰아서 하는 일이 아니라 12월에 재료를 모아 두는 일입니다. "
        "카드 사용 내역과 의료비 영수증을 한 폴더에 정리하면 1월에 서류를 다시 찾지 않아도 됩니다.\n\n"
        "## 3단계 체크리스트\n"
        "1. 카드 사용 내역을 월별로 내려받아 표에 붙입니다. https://wewinjps.github.io/nighthawk-command/deals.html\n"
        "2. 의료비·지출내역은 항목별로 정리해 100만원 기준 같은 숫자를 함께 적습니다.\n"
        "3. 12월 31일 전에 마지막 점검을 실행하고 확인 내용을 캡처로 남깁니다.\n\n"
        "## 표로 비교하기\n| 항목 | 기준 | 준비 |\n| --- | --- | --- |\n| 카드 | 100만원 | 내역 |\n| 의료 | 100만원 | 영수증 |\n\n"
        "독자·직장인·사회초년생이 실제로 구매하고 다시 찾는 기준입니다. 확인과 점검을 마치면 캡처를 남깁니다. "
        "추가 자료는 https://wewinjps.github.io/moneytools/ 에서 확인합니다.\n") * 3


def main() -> int:
    import work_contract as WC
    import factory_intelligence as FI
    import opportunity_hunter as OH

    # 테스트 동안 데이터 파일은 전부 임시 경로(실제 data/ 무변경)
    tmp = tempfile.mkdtemp(prefix="fi-")
    orig_paths = (FI.FAILURE_KB, FI.SUCCESS_MEM, FI.AB_FILE, OH.OH_FILE)
    FI.FAILURE_KB = os.path.join(tmp, "failure-kb.json")
    FI.SUCCESS_MEM = os.path.join(tmp, "success-memory.json")
    FI.AB_FILE = os.path.join(tmp, "ab.json")
    OH.OH_FILE = os.path.join(tmp, "hunter.json")

    try:
        now = datetime(2026, 12, 20, 12, 0, tzinfo=KST)

        print("[1] Multi-Judge 합의 — 평균/중앙값 + 이상치 완화")
        c1 = WC.multi_judge_consensus([90, 92, 88])
        ok(c1["consensus"] == 90.0 and c1["outlier_dropped"] == 0 and c1["median"] == 90.0, f"3명 정상 → 합의 {c1['consensus']}")
        c2 = WC.multi_judge_consensus([95, 94, 20])
        ok(c2["outlier_dropped"] == 1 and c2["consensus"] == 94.5 and c2["outliers"] == [20.0],
           f"이상치 20 제거 → 합의 {c2['consensus']}")
        c3 = WC.multi_judge_consensus([80, 90])
        ok(c3["n"] == 2 and c3["consensus"] == 85.0 and c3["outlier_dropped"] == 0, "2명 → 그대로 평균 85")
        c4 = WC.multi_judge_consensus(["x", None, {"score": 70}, {"score": 72}, float("nan")])
        ok(c4["n"] == 2 and c4["consensus"] == 71.0, f"숫자 아닌 값·NaN 무시 → {c4['consensus']}")
        ok(WC.multi_judge_consensus([])["ok"] is False, "빈 입력 → ok False")
        ok(WC.multi_judge_consensus([120, -5])["consensus"] == 50.0, "범위 밖은 0~100 으로 자름")

        print("[2] TARGETED_REWORK — 해당 부위만 수정(전체 재생성 0)")
        pii = {"id": "c1", "title": "연말정산 가이드", "body": BODY + " 연락처 010-1234-5678 입니다.",
               "tags": ["연말정산"], "link": "https://x.example/a", "status": "재생성"}
        before_title = pii["title"]
        r = WC.apply_targeted_rework(pii, reason="개인정보 감지: phone", now=now)
        ok(r["root_cause"] == "POLICY_PII" and r["target"] == "pii" and "body" in r["applied"], f"PII → {r['target']} 적용 {r['applied']}")
        ok("010-1234-5678" not in pii["body"] and pii["title"] == before_title, "감지된 번호만 지움 · 제목·나머지 본문 불변")
        ok(pii["retry_count"] == 1 and pii["rework_attempts"] == 1 and pii["targeted_rework"] is True, "재시도 횟수·이력 기록")
        ok(len(pii.get("rework_history") or []) == 1 and pii["rework_plan"]["instruction"].startswith("전체를 다시 쓰지 말고"),
           "부분 재작업 계획·지시 저장")
        cta = {"id": "c2", "title": "가이드 제목", "body": BODY, "tags": ["연말정산"], "cta": [],
               "funnel_url": "https://wewinjps.github.io/captain-command/?utm_source=nh", "status": "재생성"}
        r2 = WC.apply_targeted_rework(cta, root_cause="MISSING_REQUIREMENT", now=now)
        ok(cta.get("cta") and cta["cta"][0]["url"].startswith("https://") and "cta" in r2["applied"], "CTA 누락 → CTA/링크만 채움")
        body3 = {"id": "c3", "title": "원래 제목", "body": "짧음", "tags": ["x"], "status": "재생성"}
        r3 = WC.apply_targeted_rework(body3, root_cause="CONTENT_SHORT", now=now)
        ok(r3["applied"] == [] and r3["needs_generation"] is True and body3["next_stage"] == WC.ST_QUALITY,
           "본문 확장 → 생성 필요 표시(needs_generation) · 화면 재생성 없음")
        def fixer(card, plan):
            return {"body": BODY, "title": "허용되지 않은 제목 변경"}
        r4 = WC.apply_targeted_rework(body3, root_cause="CONTENT_SHORT", fixer=fixer, now=now)
        ok(body3["body"] == BODY and body3["title"] == "원래 제목" and r4["changed_fields"] == ["body"],
           "fixer 는 허용된 부위(body)만 반영 — 제목 변경 차단")
        cap = {"id": "c4", "title": "t", "body": "b", "status": "재생성"}
        r5 = WC.apply_targeted_rework(cap, root_cause="CAP_REACHED", now=now)
        ok(r5["needs_generation"] is False and WC.targeted_rework(cap, root_cause="CAP_REACHED")["no_rework"] is True,
           "플랫폼 한도 → 재작업 없음(다른 채널로)")
        ok(WC.targeted_rework({"premium_missing": ["품질 미달"]})["root_cause"] == "QUALITY_LOW", "이유 문자열 → root_cause 자동 분류")

        print("[3] P7 수익가중 Scheduler — (입점확률 × 판매확률 × 예상수익) / 자원비")
        ps = WC.priority_score({"category": "content", "title": "t", "listing_prob": 0.5, "sell_prob": 0.2,
                                "expected_value": 10000, "resource_cost": 2.0, "platform_key": "live_direct"})
        # FI 예측이 listing/sell 을 덮어쓰지 않는 것은 명시값이 없다고 가정할 때이므로 — 명시값 대신 category 기본값으로 재계산
        ps0 = WC.priority_score({"category": "content", "title": "t", "expected_value": 10000})
        comp = ps0["components"]
        manual = round(comp["listing_prob"] * comp["sell_prob"] * comp["expected_value"] / comp["resource_cost"], 2)
        ok(abs(ps0["score"] - manual) < 0.02 and ps0["estimated"] is True and ps0["revenue_basis"] == "estimate_not_actual",
           f"점수 = 공식값 {ps0['score']} == {manual} · 추정치 표시")
        ok("actual_revenue" not in json.dumps(ps0), "actual_revenue 와 섞지 않는다")
        hi = WC.priority_score({"category": "contest", "title": "공모전", "expected_value": 5_000_000, "focus": True})
        lo = WC.priority_score({"category": "content", "title": "글", "expected_value": 50})
        ok(hi["score"] > lo["score"], f"고수익 공모전 {hi['score']} > 저수익 콘텐츠 {lo['score']}")
        ok(WC.should_suppress_low_roi({"category": "content", "expected_value": 50}) is True,
           "낮은 ROI(우선도 < %.0f) → 과생산 억제" % WC.LOW_ROI_FLOOR)
        ok(WC.should_suppress_low_roi({"category": "content", "expected_value": 6000}) is False, "보통 ROI → 생산 허용")
        rk = WC.scheduler_rank([
            {"id": "a", "category": "content", "title": "A", "expected_value": 50},
            {"id": "b", "category": "contest", "title": "B", "expected_value": 300000, "focus": True},
            {"id": "c", "category": "coupang", "title": "C", "expected_value": 12000},
        ])
        ok(rk["rows"][0]["id"] == "b" and "a" in rk["suppressed"], f"고효율 우선 배정 · 저ROI 억제 목록 {rk['suppressed']}")

        print("[4] #51621 적정품질 · 예산")
        good = {"category": "content", "title": "2027 연말정산 준비 — 12월에 끝내는 7가지 체크리스트", "body": BODY,
                "tags": ["연말정산", "절약", "가이드"], "platform_key": "live_direct",
                "cta": [{"label": "전체 상품", "url": "https://wewinjps.github.io/nighthawk-command/shop.html"}],
                "quality": {"score": 88, "pass": True, "missing": []}, "status": "대기"}
        qt = WC.quality_tier(good)
        ok(qt["tier"] == "GOOD_ENOUGH_TO_SELL" and qt["ready_to_ship"] is True, f"88점·결함 0·판매가능 → {qt['tier']}")
        ok(WC.good_enough_pass(good) is True, "GOOD_ENOUGH_TO_SELL → 즉시 발행 자격")
        lowq = dict(good, quality={"score": 88, "pass": True, "missing": ["판매·게시 링크(CTA)"]})
        ok(WC.good_enough_pass(lowq) is False and WC.quality_tier(lowq)["tier"] == "BLOCKED", "누락 결함 → BLOCKED")
        lownum = dict(good, quality={"score": 70, "pass": True, "missing": []})
        ok(WC.good_enough_pass(lownum) is False and WC.quality_tier(lownum)["tier"] == "NEEDS_WORK", "70점 → NEEDS_WORK")
        contest90 = dict(good, category="contest", expected_value=5_000_000, quality={"score": 90, "pass": True, "missing": []})
        ok(WC.quality_tier(contest90)["tier"] == "NEEDS_WORK" and WC.is_premium(contest90) is True,
           "고상금 공모전 90점 → PREMIUM(95+) 대기 NEEDS_WORK")
        contest96 = dict(contest90, quality={"score": 96, "pass": True, "missing": []})
        ok(WC.quality_tier(contest96)["tier"] == "PREMIUM_QUALITY" and WC.good_enough_pass(contest96) is False,
           "고상금 공모전 96점 → PREMIUM_QUALITY · 일반 즉시발행 경로 제외")
        ok(WC.quality_budget(contest90)["judges"] == 3 and WC.quality_budget(good)["tier"] == "FAST"
           and WC.quality_budget(dict(good, category="storefront"))["tier"] == "STANDARD",
           "예산 — 공모전 정밀(3명) · 저가치 FAST(1명) · 일반 STANDARD(2명)")
        ok(WC.budget_ok(WC.quality_budget(good), elapsed_s=120)["ok"] is False
           and WC.budget_ok(WC.quality_budget(good), elapsed_s=30, reworks=1)["ok"] is True, "시간·재작업 예산 초과 판정")

        print("[5] Blocked Job Isolation — 실패 1건만 격리 · Queue 계속")
        iso1 = WC.isolate_blocked_job({"id": "j1", "title": "t"}, error="브라우저 timeout 발생", now=now)
        ok(iso1["isolated"] is True and iso1["action"] == "RETRY" and iso1["queue_continues"] is True, f"브라우저 실패 → {iso1['action']}")
        iso2 = WC.isolate_blocked_job({"id": "j2", "retry_count": 3}, error="브라우저 timeout", now=now)
        ok(iso2["action"] == "HOLD", "3회 초과 → HOLD")
        iso3 = WC.isolate_blocked_job({"id": "j3"}, root_cause="CAP_REACHED", now=now)
        ok(iso3["action"] == "REDIRECT", "플랫폼 한도 → REDIRECT(다른 채널)")
        iso4 = WC.isolate_blocked_job({"id": "j4"}, error="개인정보 감지: phone", now=now)
        ok(iso4["action"] == "REWORK", "개인정보 → REWORK")
        iso5 = WC.isolate_blocked_job({"id": "j5", "rework_attempts": 5}, root_cause="QUALITY_LOW", now=now)
        ok(iso5["action"] == "ARCHIVE", "5회 재작업 실패 → ARCHIVE")
        jobs = [{"id": "ok1"}, {"id": "bad"}, {"id": "ok2"}]
        def worker(j):
            if j["id"] == "bad":
                raise RuntimeError("provider 429")
            return j["id"] + "-done"
        rr = WC.run_isolated(jobs, worker, now=now)
        ok(rr["done"] == 2 and len(rr["isolated"]) == 1 and rr["queue_continues"] is True,
           f"1건 실패해도 나머지 계속 — done {rr['done']}/{rr['total']} · 격리 {rr['isolated'][0]['action']}")

        print("[6] TIME_TO_SELL · SALES_STAGE / PRODUCED 효율")
        c_ts = {"job_id": "nh-1", "stage": "LISTED", "status": "완료",
                "created_at": "2026-12-20T09:00:00+09:00", "ready_at": "2026-12-20T10:00:00+09:00",
                "listed_at": "2026-12-20T12:00:00+09:00"}
        tt = WC.time_to_sell(c_ts, now=now)
        ok(tt["time_to_sell_h"] == 3.0, f"생산→입점 3.0시간 (실측 {tt['time_to_sell_h']})")
        ok(tt["steps_h"].get("PRODUCED→READY_TO_SUBMIT") == 1.0 and tt["steps_h"].get("READY_TO_SUBMIT→LISTED") == 2.0,
           f"단계별 소요 {tt['steps_h']}")
        cards = [c_ts, {"job_id": "nh-2", "stage": "READY_TO_SUBMIT", "status": "대기"}, {"job_id": "nh-3", "stage": "PRODUCED", "status": "재생성"}]
        ef = WC.funnel_efficiency(cards, now=now)
        ok(ef["produced_count"] == 3 and ef["sales_stage_count"] == 2 and ef["listed_count"] == 1,
           f"PRODUCED 3 · SALES_STAGE 2 · LISTED 1")
        ok(abs(ef["sales_stage_ratio"] - 0.667) < 0.01 and ef["time_to_sell_avg_h"] == 3.0, f"판매단계 비율 {ef['sales_stage_ratio']} · TIME_TO_SELL {ef['time_to_sell_avg_h']}h")

        print("[7] 10대 엔진")
        # 1 입점확률
        lp_hi = FI.predict_listing_prob({"category": "content", "platform_key": "live_direct", "quality_score": 95})
        lp_lo = FI.predict_listing_prob({"category": "contest", "platform_key": "contest", "quality_score": 70})
        ok(lp_hi["prob"] > lp_lo["prob"] and lp_lo["low"] is True and lp_lo["recommendation"] in ("suppress", "switch_platform"),
           f"입점확률 high {lp_hi['prob']} > low {lp_lo['prob']} · 추천 {lp_lo['recommendation']}")
        hist = [{"platform_key": "instagram", "status": "폐기"}, {"platform_key": "instagram", "status": "폐기"},
                {"platform_key": "instagram", "status": "폐기"}, {"platform_key": "instagram", "status": "완료"}]
        probe = {"category": "coupang", "platform_key": "instagram", "quality_score": 90}
        lp_hist = FI.predict_listing_prob(probe, history=hist)
        lp_nohist = FI.predict_listing_prob(probe)
        ok(lp_hist["basis"].get("empirical_rate") is not None and lp_hist["prob"] < lp_nohist["prob"],
           f"과거 승인률 반영(1/4) → {lp_hist['prob']} < 과거없음 {lp_nohist['prob']}")
        sw = FI.predict_listing_prob({"category": "content", "platform_key": "instagram", "quality_score": 92})
        ok(sw["recommendation"] == "switch_platform" and sw["suggested_platform"] == "naver_blog",
           f"낮은 플랫폼 → 고확률 플랫폼 추천 {sw['suggested_platform']}")
        # 2 판매확률
        sp_hi = FI.predict_sell_prob({"category": "content", "demand": "high", "competition": "low", "differentiation": 0.9, "price_krw": 12000})
        sp_lo = FI.predict_sell_prob({"category": "content", "demand": "low", "competition": "high", "differentiation": 0.1, "price_krw": 900000})
        ok(sp_hi["SELL_PROBABILITY"] > sp_lo["SELL_PROBABILITY"] and sp_hi["estimated"] is True,
           f"SELL_PROBABILITY {sp_hi['SELL_PROBABILITY']} > {sp_lo['SELL_PROBABILITY']} · 등급 {sp_hi['grade']}/{sp_lo['grade']}")
        # 3 실패 원인 지식DB
        FI.failure_kb_add("QUALITY_LOW", "배점표 대응 없음 · 분량 부족", category="contest", platform="contest", title="카드 A", now=now)
        FI.failure_kb_add("QUALITY_LOW", "배점표 대응 없음 · 분량 부족", category="contest", platform="contest", title="카드 B", now=now)
        st_kb = FI.failure_kb_stats()
        ok(st_kb["total"] == 2 and st_kb["by_cause"].get("QUALITY_LOW") == 2, f"같은 원인 누적 count=2 ({st_kb['by_cause']})")
        hits = FI.failure_kb_hints({"title": "공모전 기획서", "note": "배점표 대응 없음"})
        ok(hits["hints"] and "QUALITY_LOW" in hits["hints"][0], f"새 제작 전 유사 패턴 회피 힌트: {hits['hints'][:1]}")
        # 4 수명주기
        ok(FI.lifecycle_stage({"created_at": now.isoformat()}, now=now)["stage"] == "NEW", "생성 직후 → NEW")
        ok(FI.lifecycle_stage({"created_at": (now - timedelta(days=3)).isoformat()}, now=now)["stage"] == "TEST", "미입점 3일 → TEST")
        listed_recent = {"status": "완료", "listed_at": (now - timedelta(days=1)).isoformat(), "created_at": (now - timedelta(days=2)).isoformat()}
        ok(FI.lifecycle_stage(listed_recent, now=now)["stage"] == "LISTED", "입점 직후 → LISTED")
        listed_old = {"status": "완료", "listed_at": (now - timedelta(days=20)).isoformat(), "created_at": (now - timedelta(days=21)).isoformat()}
        ok(FI.lifecycle_stage(listed_old, now=now)["stage"] == "STAGNANT", "입점 20일 판매 0 → STAGNANT")
        selling = dict(listed_recent, sales=2, last_sale_at=(now - timedelta(days=1)).isoformat())
        ok(FI.lifecycle_stage(selling, now=now)["stage"] == "SELLING", "판매 중 → SELLING")
        growing = dict(selling, sales=5, sales_7d=4, sales_prev_7d=1)
        ok(FI.lifecycle_stage(growing, now=now)["stage"] == "GROWING", "판매 증가 → GROWING")
        ok(FI.lifecycle_stage(dict(listed_recent, retired=True), now=now)["stage"] == "RETIRED", "폐기 → RETIRED")
        card_lc = dict(listed_old)
        tr = FI.lifecycle_transition(card_lc, now=now)
        ok(tr["changed"] is True and card_lc["lifecycle_stage"] == "STAGNANT" and card_lc["lifecycle_history"], "전이 이력 기록")
        # 5 자동 폐기/중단
        g_ret = FI.auto_retire_gate({"status": "완료", "listed_at": (now - timedelta(days=50)).isoformat(), "sales": 0}, now=now)
        ok(g_ret["retire"] is True and g_ret["stop"] is True, f"50일 판매 0 → 자동 폐기 ({g_ret['reasons'][:1]})")
        ok(FI.auto_retire_gate({"status": "완료", "listed_at": (now - timedelta(days=50)).isoformat(), "sales": 3}, now=now)["retire"] is False,
           "판매 중 상품은 유지")
        ok(FI.auto_retire_gate({"status": "완료", "listed_at": (now - timedelta(days=10)).isoformat(), "views": 1500, "sales": 0}, now=now)["retire"] is True,
           "노출 1500 대비 판매 0 → 중단")
        rc = FI.retire_categories([{"category": "content", "status": "완료", "listed_at": (now - timedelta(days=40)).isoformat(), "sales": 0}] * 3, now=now)
        ok(rc["stop_categories"] == ["content"], f"카테고리 단위 중단 후보 {rc['stop_categories']}")
        # 6 중복 제거
        ex = [{"id": "old-1", "title": "2027 연말정산 준비 — 12월에 끝내는 7가지 체크리스트", "tags": ["연말정산"], "status": "대기"}]
        d1 = FI.dedupe_idea({"title": "2027 연말정산 준비 — 12월에 끝내는 7가지 체크리스트"}, ex)
        ok(d1["duplicate"] is True and d1["reuse"] is True and d1["match_id"] == "old-1", f"같은 제목 → 중복 차단 {d1['score']}")
        d2 = FI.dedupe_idea({"title": "2027 연말정산 메모 — 짧은 초안"}, ex)
        ok(d2["duplicate"] is False, f"다른 제목 → 새 제작 가능 ({d2['score']})")
        d3 = FI.dedupe_idea({"title": "2027 연말정산 준비 12월에 끝내는 7가지 체크리스트 완벽 정리"}, ex)
        ok(d3["duplicate"] is True, f"유사 제목(공백·중복어) → 중복 {d3['score']}")
        # 7 성공기억
        rec_res = FI.success_memory_record({"title": "2027 연말정산 준비 — 7가지 체크리스트", "platform_key": "naver_blog",
                                            "category": "content", "price_krw": 9900, "body": "## 1. 개요\n## 2. 체크리스트",
                                            "cta": [{"label": "구매", "url": "https://x.example/buy"}], "job_id": "nh-1"},
                                           outcome={"sales": 3, "revenue": 29700}, now=now)
        ok(rec_res["ok"] is True and rec_res["entry"]["title_pattern"].startswith("{연도}"), f"성공 패턴 저장 {rec_res['entry']['title_pattern']}")
        mem = FI.success_memory_hints({"title": "2028 연말정산 가이드", "category": "content", "platform_key": "naver_blog"})
        ok(mem["hints"] and "성공 패턴" in mem["hints"][0], f"다음 제작 시 성공 패턴 참조: {mem['hints'][:1]}")
        # 8 A/B 실험
        ok(FI.ab_variant_for("job-1") == FI.ab_variant_for("job-1") and FI.ab_variant_for("job-1") in ("A", "B"),
           f"결정적 A/B 배정 {FI.ab_variant_for('job-1')}")
        ab = FI.ab_create("exp-1", [{"key": "A", "title": "제목 A"}, {"key": "B", "title": "제목 B"}], item_id="i1", now=now)
        ok(ab["ok"] is True, "실험 등록")
        for v in (1, 0, 0):
            FI.ab_record("exp-1", "A", v)
        for _ in range(3):
            FI.ab_record("exp-1", "B", 1)
        doc = json.load(open(FI.AB_FILE, encoding="utf-8"))
        ch = FI.ab_choose(doc["experiments"]["exp-1"])
        ok(ch["winner"] == "B" and ch["uplift_pct"] is not None, f"성과 우수안 선택 {ch['winner']} (+{ch['uplift_pct']}%)")
        tie = FI.ab_choose({"results": {"A": {"n": 3, "sum": 3}, "B": {"n": 3, "sum": 3}}})
        ok(tie["winner"] is None and tie["reason"] == "동률", "동률 → 보류(None)")
        ok(FI.ab_choose({"results": {"A": {"n": 1, "sum": 1}}}).get("winner") is None, "표본 부족 → 보류")
        # 9 Dead-End
        ok(FI.dead_end_check({"retry_count": 2})["action"] == "CONTINUE", "2회 실패 → 계속")
        de3 = FI.dead_end_check({"rework_attempts": 3})
        ok(de3["force_reanalyze"] is True and de3["retire"] is False, "3회 실패 → 원인 재분석 강제")
        de5 = FI.dead_end_check({"rework_attempts": 5})
        ok(de5["retire"] is True and de5["action"] == "HOLD_OR_RETIRE", "5회 실패 → 자동 보류/폐기(무한 재시도 차단)")
        # 10 공장 재배분
        fstats = [{"no": 1, "name": "캡틴", "jobs": 10, "expected": 1000, "published": 1},
                  {"no": 3, "name": "믿음", "jobs": 10, "expected": 900000, "published": 8},
                  {"no": 4, "name": "나이트호크", "jobs": 10, "expected": 5000, "published": 2},
                  {"no": 5, "name": "새벽", "available": False, "jobs": 0, "expected": 0}]
        real = FI.recommend_factory_reallocation(fstats)
        ok(real["to"] == "믿음" and real["from"] != "믿음" and len(real["reallocation"]) >= 1,
           f"공장 재배분 {real['reallocation'][0]['from']} → {real['reallocation'][0]['to']}")
        ok(FI.recommend_factory_reallocation([{"no": 1, "name": "a", "jobs": 0}, {"no": 2, "name": "b", "jobs": 0}])["reallocation"] == [],
           "실적 없는 공장만 있으면 재배분 보류")

        print("[8] Opportunity Hunter — 발견→검증→스코어링→pilot→scale/kill")
        good_op = {"id": "op-1", "title": "공공데이터 아이디어 공모전", "category": "contest",
                   "source_url": "https://example.org/notice", "verified": True, "deadline_confirmed": True,
                   "rights_ok": True, "fee_krw": 0, "expected_revenue_krw": 5_000_000, "competition": "medium",
                   "listing_prob": 0.5, "risk": 20}
        bad_op = {"id": "op-2", "title": "확인 안 된 후보", "category": "growth", "source_url": "http://x.example/nope"}
        weak_op = {"id": "op-3", "title": "작은 후보", "category": "growth", "source_url": "https://example.org/w",
                   "verified": True, "deadline_confirmed": True, "rights_ok": True, "fee_krw": 50000,
                   "expected_revenue_krw": 1000, "competition": "high", "listing_prob": 0.1, "risk": 90}
        ok(OH.verify_opportunity(good_op)["verified"] is True and OH.verify_opportunity(bad_op)["verified"] is False,
           "검증 — 공식 출처·마감·권리·수수료 확인분만 통과")
        sc = OH.score_opportunity(good_op)
        ok(sc["recommendation"] == "pilot" and sc["score"] >= OH.MIN_SCORE, f"강한 후보 → {sc['recommendation']} ({sc['score']}점 {sc['grade']})")
        ok(OH.score_opportunity(weak_op)["recommendation"] == "reject", "약한 후보 → reject")
        pipe = OH.run_pipeline([good_op, bad_op, weak_op], now=now)
        ok(pipe["passed"] == 1 and pipe["rejected"] == 2 and pipe["results"][0]["stage"] == "pilot",
           f"파이프라인 — pilot {pipe['passed']} · 폐기 {pipe['rejected']}")
        ok(OH.gate_item(good_op)["passed"] is True and OH.gate_item(bad_op)["passed"] is False, "생산 게이트 — 검증·스코어 통과분만")
        dec_kill = OH.pilot_record("op-1", {"sales": 0, "ctr": 0.0, "days": 5}, now=now)
        ok(dec_kill["decision"] == "kill" and dec_kill["stage"] == "kill", f"pilot 성과 0 → {dec_kill['decision']}")
        # 새 후보로 확대 케이스
        good_op2 = dict(good_op, id="op-4", title="두번째 공모전")
        OH.run_pipeline([good_op2], now=now)
        dec_scale = OH.pilot_record("op-4", {"sales": 1, "ctr": 0.03, "days": 4}, now=now)
        ok(dec_scale["decision"] == "scale" and dec_scale["stage"] == "scale", f"pilot 판매 1건 → {dec_scale['decision']}")
        st_oh = OH.status()
        ok(st_oh["total"] >= 3 and "stages" in st_oh, f"hunter 상태 요약 {st_oh['stages']}")

        print("[9] pending_publish.build 통합 — 게이트·필드·효율 지표")
        import pending_publish as PP
        import platform_rate_guard as G
        tmp2 = tempfile.mkdtemp(prefix="fi-q-")
        origs = (PP.QUEUE, PP.DAILY_DIR, PP.INDEX, PP.LIVE_REG, G.GUARD, G.write_state)
        try:
            PP.QUEUE = os.path.join(tmp2, "q.json")
            PP.DAILY_DIR = os.path.join(tmp2, "daily")
            PP.INDEX = os.path.join(tmp2, "idx.json")
            PP.LIVE_REG = os.path.join(tmp2, "live.json")
            json.dump({"items": []}, open(PP.LIVE_REG, "w", encoding="utf-8"))
            G.GUARD = os.path.join(tmp2, "guard.json")
            G.write_state = lambda *a, **k: {}
            item_ge = {"id": "ge-1", "category": "content", "kind": "가이드",
                       "title": "2028 연말정산 준비 — 12월에 끝내는 9가지 체크리스트", "body": BODY,
                       "tags": ["연말정산", "절약", "가이드"],
                       "quality": {"score": 88, "pass": True, "missing": []},
                       "cta": [{"label": "전체 상품", "url": "https://wewinjps.github.io/nighthawk-command/shop.html"}],
                       "up": {"site": "네이버 블로그", "how": "글쓰기 → 발행"}, "artifact": "product",
                       "made_at": "2026-12-20T09:00:00+09:00"}
            item_roi = dict(item_ge, id="roi-1", title="수익 없는 실험 카드", expected_value=50,
                            quality={"score": 95, "pass": True, "missing": []})
            item_hunter = dict(item_ge, id="hu-1", title="헌터 미검증 후보", hunter_candidate=True,
                               source="opportunity", source_url="http://bad.example/x")
            q = PP.build({"slot": 1200, "edition": "2026-12-20", "items": [item_ge, item_roi, item_hunter]})
            card = next((x for x in q["items"] if "ge-1" in str(x.get("source") or "")), None)
            ok(bool(card) and card.get("status") == "대기" and card.get("quality_tier") == "GOOD_ENOUGH_TO_SELL",
               f"88점 적정품질 카드 → status '{card and card.get('status')}' · tier {card and card.get('quality_tier')}")
            ok(bool(card) and card.get("good_enough") is True and card.get("priority_score") is not None,
               f"good_enough·priority_score 기록 ({card and card.get('priority_score')})")
            ok(bool(card) and card.get("ab_variant") in ("A", "B") and "lifecycle_stage" in (card or {}),
               f"A/B 변형 {card and card.get('ab_variant')} · 수명주기 {card and card.get('lifecycle_stage')}")
            sk = " ".join(str(s.get("why") or "") for s in q.get("skipped_by_guard") or [])
            ok("ROI 낮음" in sk or any("roi-1" in str(x.get("source") or "") for x in q["items"]) is False,
               "저ROI 카드 생산 억제")
            ok("Opportunity Hunter" in sk, "미검증 hunter 후보 → 생산 게이트 차단")
            ok(isinstance(q.get("scheduler"), dict) and q["scheduler"].get("estimated") is True, "scheduler 요약 기록")
            ok(isinstance(q.get("sales_stage"), dict) and q["sales_stage"]["produced_count"] >= 1
               and isinstance(q.get("time_to_sell"), dict), f"sales_stage·time_to_sell 기록 {q.get('sales_stage')}")
            ok(isinstance(q.get("factory_intelligence"), dict) and q["factory_intelligence"].get("build"),
               "factory_intelligence 요약 기록")
            ok(isinstance(q.get("blocked_isolation"), dict) and q["blocked_isolation"]["queue_continues"] is True,
               "blocked_isolation 기록")
            ok(isinstance(q.get("targeted_rework"), dict) and q.get("contract_build") == WC.WC_BUILD,
               f"targeted_rework 집계 · contract_build {q.get('contract_build')}")
        finally:
            PP.QUEUE, PP.DAILY_DIR, PP.INDEX, PP.LIVE_REG, G.GUARD, G.write_state = origs
    finally:
        FI.FAILURE_KB, FI.SUCCESS_MEM, FI.AB_FILE, OH.OH_FILE = orig_paths

    print()
    if FAILS:
        print("❌ 실패 %d건:" % len(FAILS))
        for f in FAILS:
            print("   -", f)
        return 1
    print("✅ ④⑤⑥ + 10대 엔진 + Opportunity Hunter 전체 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
