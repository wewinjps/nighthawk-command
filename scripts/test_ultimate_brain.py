#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧪 Captain AI ULTIMATE Brain (nighthawk) — 12 Brain · 12 Control Layer · 10 Engine · 0원 Tool Registry

  python3 scripts/test_ultimate_brain.py       (실패 시 exit 1 · network 0)

  [1] 12 Brain 상수·brief 상태(경제·월드모델·기억·그래프·스킬·실험·감사)
  [2] World Model — 카드 예측(입점·판매 확률 → 예상 매출), 실제 매출과 분리(오늘 실제 매출: 0원)
  [3] Red Team — 약점만 골라 TARGETED_REWORK · 승인 잠금 표식
  [4] Skill Factory — 구글 무료 앱·검은망고 도구 포함 선언형 스킬 · AI 자가승인 금지 · 사람 승인 → REGISTRY
  [5] Experiment / Causal / Decision Auditor
  [6] 10대 Engine ROI(기존 10대 엔진 유지) · Research~Learning 매핑
  [7] 12 Control Layer — Policy(ALLOW/REVIEW/BLOCK) · Idempotency · Backpressure · Stale · Contradiction · Rollback
  [8] Tool Registry — Google Forms/Sheets/Drive/Docs/Slides/Gmail/Calendar/Apps Script · 검은망고 · 자체 앱
  [9] 배선 — factory_intelligence.summary engines · work_contract.ultimate_view · contest_judge.red_team ·
      opportunity_hunter.ultimate · pending_publish q['ultimate'] (비영속 · data/ 무변경)
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
os.environ.setdefault("NH_CONTEST_JUDGE_LLM", "0")

KST = timezone(timedelta(hours=9))
fails: list[str] = []


def check(cond: bool, label: str) -> None:
    if cond:
        print("  ✓ " + label)
    else:
        print("  ✗ " + label)
        fails.append(label)


def main() -> int:
    import ultimate_brain as UB

    tmp = tempfile.mkdtemp(prefix="ub-")
    old_file, old_mem = UB.ULTIMATE_FILE, UB.MEM["doc"]
    UB.ULTIMATE_FILE = os.path.join(tmp, "ultimate-brain.json")
    UB.MEM["doc"] = None
    UB.reset()
    UB.MEM["doc"] = UB._fresh()          # 테스트 세션 동안은 메모리 상태를 공유(파일 비영속 호출도 누적)

    card = {"id": "card-1", "job_id": "job-1", "title": "2026 공모전 1등 출품 패키지", "category": "contest",
            "factory_id": 2, "platform_key": "ceo_approval", "service": "captain-ai", "expected_value": 100000,
            "stage": "READY_TO_SUBMIT", "quality_score": 92, "approval_required": True, "status": "승인대기",
            "body": ("**배점표 1:1 대응** 마감 2026-12-23 요강 자격 확인. 심사 배점 30점 근거 출처 "
                     "https://example.org/contest 차별 포인트 비교. 실행 점검 계획. 증빙 캡처. " + "내용이 충분히 길다. " * 80)}
    sloppy = {"id": "card-2", "title": "허접한 초안", "category": "contest", "body": "본문 " * 20,
              "expected_value": 5000, "approval_required": True}

    # [1] constants & brief
    print("\n[1] 12 Brain · 12 Layer · 10 Engine")
    check(len(UB.BRAINS) == 12 and len(UB.LAYERS) == 12 and len(UB.ENGINES) == 10, "개수 12·12·10")
    br = UB.brief([card, sloppy], ledger={"actual_revenue_krw": 0}, persist=False)
    check(br["build"] == UB.UB_BUILD and br["brain_count"] == 12 and br["layer_count"] == 12 and br["engine_count"] == 10,
          "brief 메타")
    check([b["key"] for b in br["brains"]] == list(UB.BRAIN_KEYS), "12 Brain 키 순서")
    check(len(br["layers"]) == 12 and len(br["engines"]) == 10, "layers 12 · engines 10")

    # [2] world model & separation
    print("\n[2] World Model — 예측 vs 실제 매출")
    pred = UB.world_model_card(card, persist=False)
    check(0 <= pred["listing_prob"] <= 1 and 0 <= pred["sell_prob"] <= 1, "입점·판매 확률 범위")
    check(pred["projected"]["revenue_krw"] >= 0 and pred["basis"] == "estimate_not_actual", "예상 매출(추정)")
    wva = br["world_model_vs_actual"]
    check(wva["actual_revenue_krw"] == 0.0 and wva["actual_revenue_label"] == "오늘 실제 매출: 0원",
          "오늘 실제 매출: 0원 표기")
    check(wva["predicted_expected_revenue_krw"] == 105000.0, "예상수익 105,000원(합산 아님·별도)")
    check("합산" in br["economic"]["rule"], "예상/실제 합산 금지 규칙")

    # [3] red team
    print("\n[3] Red Team")
    rt_bad = UB.red_team_card(sloppy, context={"contest": True}, persist=False)
    check(rt_bad["verdict"] == "TARGETED_REWORK" and "body" in rt_bad["rework_targets"], "허접 초안 → 약점 부위 재작업")
    check(any(i["type"] == "too_short" for i in rt_bad["issues"]) and any(i["type"] == "judge_reject" for i in rt_bad["issues"]),
          "본문 짧음·배점 대응 누락 감지")
    rt_good = UB.red_team_card(card, context={"contest": True, "approval": True}, persist=False)
    check(rt_good["verdict"] == "PASS", f"좋은 카드 → PASS (실제 {rt_good['verdict']} {rt_good['issues']})")

    # [4] skill factory
    print("\n[4] Skill Factory")
    sp = UB.skill_propose("공모전 접수 스킬", "구글 폼으로 접수받아 시트에 기록·드라이브 보관",
                          [{"engine": "contest", "do": "정리"}, {"tool": "google_forms", "do": "접수"}],
                          tools=["google_forms", "google_sheets", "google_drive", "mangomarket"], persist=False)
    check(sp["ok"] is True and sp["skill"]["status"] == "AWAITING_APPROVAL", "선언형 스킬 → 승인 대기")
    check([s["stage"] for s in sp["skill"]["stages"]] == list(UB.SKILL_STAGES[:6]), "단계 DISCOVERY→APPROVAL")
    sid = sp["skill"]["id"]
    check(UB.skill_approve(sid, "auto", persist=False)["ok"] is False, "AI 자가 승인 금지")
    ap = UB.skill_approve(sid, "대표", persist=False)
    check(ap["ok"] is True and ap["skill"]["status"] == "REGISTERED" and ap["registry_count"] == 1, "사람 승인 → SKILL REGISTRY")
    bad = UB.skill_propose("위험", "코드", [{"engine": "contest", "code": "import os; os.system('rm -rf /')"}], persist=False)
    check(bad["ok"] is False and bad["error"] == "sandbox_failed", "임의 코드·셸 → 샌드박스 거부")
    bad_tool = UB.skill_propose("도구위반", "x", [{"engine": "contest"}], tools=["evil_tool"], persist=False)
    check(bad_tool["ok"] is False, "Tool Registry 밖 도구 거부")
    check(UB.skill_status()["registered"] == 1, "스킬 상태 등록 1")

    # [5] experiment / causal / decision auditor
    print("\n[5] Experiment · Causal · Decision Auditor")
    UB.experiment_record("title-ab", "숫자형", 0.05, persist=False)
    UB.experiment_record("title-ab", "숫자형", 0.07, persist=False)
    UB.experiment_record("title-ab", "질문형", 0.02, persist=False)
    UB.experiment_record("title-ab", "질문형", 0.01, persist=False)
    ch = UB.experiment_choose("title-ab", min_n=2, persist=False)
    check(ch["ok"] is True and ch["winner"]["variant"] == "숫자형", "A/B 실험 승자 = 숫자형")
    cs = UB.causal_summary()
    check(cs["samples"] == 4 and cs["factors"][0]["value"] == "숫자형", "Causal — 숫자형 제목이 위")
    d = UB.audit_decision("strategy", inputs={"goal": "x"}, model="m", score=80, expected={"value": 100000},
                          decision="go", persist=False)
    o = UB.audit_outcome(d["id"], 0, why_wrong="예상만 있고 실제 0", persist=False)
    check(o["ok"] is True and o["decision"]["wrong"] is True, "Decision Auditor — 예측 틀림 기록")
    check(UB.decision_status()["scored"] == 1, "감사 기록 수")

    # [6] 10 engines
    print("\n[6] 10대 Engine ROI")
    em = UB.engine_metrics([card, sloppy, {"id": "c3", "category": "coupang", "expected_value": 30000, "stage": "LISTED"}])
    check(len(em) == 10 and [e["key"] for e in em] == list(UB.ENGINE_KEYS), "Research~Learning 10개")
    by = {e["key"]: e for e in em}
    check(by["contest"]["jobs"] == 2 and by["contest"]["expected_revenue_krw"] == 105000.0, "contest 엔진 2건·예상 105,000")
    check(by["commerce"]["jobs"] == 1, "coupang → commerce")
    check(by["contest"]["actual_revenue_krw"] == 0.0 and by["contest"]["roi"] is None, "actual 0 → ROI 없음(actual 기준)")
    check(UB.engine_of_card({"category": "youtube"}) == "distribution", "youtube → distribution")

    # [7] control layers
    print("\n[7] 12 Control Layer")
    check(UB.policy_engine("draft")["decision"] == "ALLOW", "Policy — 저위험 ALLOW")
    check(UB.policy_engine("external_submit")["decision"] == "REVIEW", "Policy — 외부 제출 REVIEW")
    blk = UB.policy_engine("paid_call")
    check(blk["decision"] == "BLOCK" and blk["ai_override"] is False, "Policy — 유료 호출 BLOCK · override 금지")
    check(UB.policy_engine("bypass_rls")["decision"] == "BLOCK", "Policy — RLS 우회 BLOCK")
    k = UB.idem_key("t1", "job-1", "publish", "abc")
    check(UB.idem_check("t1", "job-1", "publish", "abc")["known"] is False, "Idempotency 미기록")
    UB.idem_record("t1", "job-1", "publish", "abc", result={"url": "u"}, persist=False)
    check(UB.idem_check("t1", "job-1", "publish", "abc")["known"] is True, "Idempotency 기록")
    check(UB.idem_record("t1", "job-1", "publish", "abc", persist=False)["duplicate"] is True, "Idempotency 중복 차단")
    check(k != UB.idem_key("t2", "job-1", "publish", "abc"), "tenant 격리 키")
    bp = UB.backpressure_decision([{"priority": "P0"}, {"priority": "P5"}, {"priority": "P4"}], queue_depth=70)
    check(bp["level"] == "RED" and bp["kept"] == 1 and bp["deferred"] == 2, "Backpressure RED — P0만 유지")
    old = (datetime.now(KST) - timedelta(hours=3)).isoformat(timespec="seconds")
    sc = UB.stale_scan([{"job_id": "j9", "status": "RUNNING", "updated_at": old}], threshold_min=60)
    check(sc["count"] == 1 and sc["stale"][0]["status"] == "STALE_DETECTED", "Stale Job 감지")
    cd = UB.contradiction_check([{"model": "A", "verdict": "YES"}, {"model": "B", "verdict": "NO"},
                                 {"model": "C", "verdict": "YES"}])
    check(cd["disagreement"] is True and cd["agreement_ratio"] == 0.667, "Contradiction — 2:1 불일치 감지")
    rb = UB.rollback_check({"error_rate": 0.3, "quality": 80, "revenue": 50},
                           {"error_rate": 0.1, "quality": 90, "revenue": 100})
    check(rb["action"] == "ROLLBACK" and len(rb["reasons"]) >= 3, "Auto Rollback — 성과 하락 감지")
    check(UB.confidence_evaluate("x", uncertainty=0.9)["low_confidence"] is True, "Confidence 낮음 → 추가 검증")
    ci = UB.change_impact({"summary": "pending_publish approval 변경", "files": ["pending_publish.py", "contest_judge.py"]})
    check("Security" in ci["areas"], "Change Impact — Security 영향")
    ev = UB.evidence_note("부산시 인구 330만", [{"title": "부산시", "url": "https://www.busan.go.kr/a"}], support=0.8)
    check(ev["source_count"] == 1 and ev["sources"][0]["reliability"] == "high", "Evidence — 출처·신뢰도 기록")
    mp = UB.meta_plan("공모전 신청 접수서를 구글 폼으로 받고 드라이브에 제출")
    check("google_forms" in mp["tools"] and "google_drive" in mp["tools"] and "contest_pipeline" in mp["capabilities"],
          "Meta Planner — 구글 폼·드라이브·공모전")
    check(UB.risk_card(card, action="external_submit")["level"] in ("MEDIUM", "HIGH"), "Risk — 승인 대상 카드")
    check(UB.memory_record("business", "매출 스냅샷", persist=False)["ok"] is True
          and UB.memory_record("nope", "x")["ok"] is False, "Memory 7종 기록")

    # [8] tool registry
    print("\n[8] 0원 Tool Registry (구글 무료·검은망고·자체 앱)")
    tr = UB.tool_registry()
    ids = [t["id"] for t in tr["tools"]]
    for need in ("google_forms", "google_sheets", "google_drive", "google_docs", "google_slides", "gmail",
                 "google_calendar", "google_apps_script", "mangomarket", "creative_tools_45", "martpop_pro",
                 "captain_ai", "nighthawk", "jinju_ai"):
        check(need in ids, "tool " + need)
    check(tr["counts_by_group"]["google_free"] == 8 and tr["zero_cost"] is True, "google_free 8종 · 0원")
    check(UB.tool_registry(group="mangomarket")["count"] == 2, "검은망고 2종")
    check(br["tool_registry"]["total"] == UB.tool_registry()["total"], "brief 에 tool_registry 요약")

    # [9] wiring
    print("\n[9] 기존 모듈 배선")
    import factory_intelligence as FI
    sk = FI.summary([card, sloppy])
    check(sk.get("ultimate_build") == UB.UB_BUILD and len(sk.get("engines") or []) == 10, "FI.summary → 10 Engine ROI")
    import work_contract as WC
    uv = WC.ultimate_view(card)
    check(uv["ok"] is True and uv["world_model"]["card_id"] == "card-1" and uv["engine"] == "contest", "work_contract.ultimate_view")
    import contest_judge as CJ
    jr = CJ.judge_review(card)
    check("red_team" in jr and jr.get("ultimate_build") == UB.UB_BUILD and jr["verdict"] in CJ.VERDICTS,
          "contest_judge → red_team · ultimate_build")
    import opportunity_hunter as OH
    ostatus = OH.status()
    check(ostatus.get("ultimate", {}).get("build") == UB.UB_BUILD, "opportunity_hunter.status → ultimate")
    # pending_publish 임시 큐에 q['ultimate'] 가 붙는다 · data/ultimate-brain.json 은 건드리지 않는다(비영속)
    import pending_publish as PP
    old_q, old_d = PP.QUEUE, PP.DAILY_DIR
    old_ws = PP.G.write_state
    PP.G.write_state = lambda q: None
    PP.QUEUE = os.path.join(tmp, "pending.json")
    PP.DAILY_DIR = os.path.join(tmp, "daily")
    before_ub_file = os.path.exists(os.path.join(ROOT, "data", "ultimate-brain.json"))
    try:
        q = PP.build({"items": [card]})
        ult = q.get("ultimate") or {}
        check(ult.get("build") == UB.UB_BUILD and ult.get("brain_count") == 12 and len(ult.get("engines") or []) == 10,
              "pending_publish q['ultimate']")
        check(ult.get("world_model_vs_actual", {}).get("actual_revenue_label") == "오늘 실제 매출: 0원",
              "q['ultimate'] 오늘 실제 매출: 0원")
        check("google_forms" in (ult.get("tool_registry") or {}).get("google_free", []), "q['ultimate'] 구글 무료 도구")
    finally:
        PP.QUEUE, PP.DAILY_DIR = old_q, old_d
        PP.G.write_state = old_ws
    if not before_ub_file:
        check(not os.path.exists(os.path.join(ROOT, "data", "ultimate-brain.json")),
              "테스트(임시 큐)는 data/ultimate-brain.json 을 만들지 않는다")

    # restore
    UB.ULTIMATE_FILE, UB.MEM["doc"] = old_file, old_mem
    print()
    if fails:
        print(f"실패 {len(fails)}건:")
        for f in fails:
            print("  - " + f)
        return 1
    print("✅ 전부 통과 — 12 Brain · 12 Control Layer · 10 Engine · 0원 Tool Registry(구글 무료·검은망고·자체 앱)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
