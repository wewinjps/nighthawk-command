#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧪 ② contest_judge 무료 LLM 심사위원 배선 자체 점검 (2026-12-20 · network 0 · 모의 응답)

  python3 scripts/test_contest_judge_llm.py

  · parse_judge_response — 자유서술 응답의 스키마 검증(점수 0~100 · 감점 사유)
  · judge_review(judges=[...]) — 병렬 Multi-Judge 합의(이상치 완화) + 80/90/95 임계
  · judge_pipeline — 후보 선별(상위 top_n 만 호출) → 병렬 심사 → 합의 → 폐기/개선/최종 후보
  · factory_engines.judge_panel_engines/ask_panel — 제작 AI 와 다른 계열 우선 선택 · 병렬 실행
"""
from __future__ import annotations

import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("NH_CONTEST_JUDGE_LLM", "0")            # 테스트 중 실네트워크 호출 0

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


BODY = (
    "## 1. 심사 배점 대응표 (평가 기준)\n"
    "| 평가 기준 | 배점 | 대응 내용 |\n| 기획 | 40점 | 아이디어 차별성 3가지 |\n"
    "| 완성도 | 30점 | 기획서 12쪽 구성안 |\n| 실행 | 30점 | 제작 일정 21일 |\n\n"
    "요강의 마감 2027년 1월 25일·자격·제출 형식·접수처를 원문 그대로 대조했습니다. "
    "실제 수치 100만원 기준과 출처 https://example.org/notice 를 확인했습니다.\n\n"
    "## 2. 실행 단계\n1. 1단계: 요강 원문을 확인하고 배점표를 표로 옮깁니다. https://example.org/guide\n"
    "2. 2단계: 주장마다 출처와 수치를 붙입니다.\n3. 3단계: 점검 결과를 캡처로 남깁니다(증빙).\n\n"
    "## 3. 점검·증빙\n검증 결과 캡처와 접수번호 12건을 기록합니다. 자체 채점 100점 확인 완료.\n\n"
    "## 4. 차별화 근거\n반려동물 보호자가 겪는 산책로 정보 부족을 3가지로 쪼갰습니다. "
    "공공데이터 4종을 내려받아 결합했고, 검증한 날짜를 표에 적었습니다.\n\n"
    "## 5. 추진 일정\n1월 첫째 주 기획 확정, 둘째 주 프로토타입 제작, 셋째 주 점검 확인, 넷째 주 접수 마감 전 제출합니다.\n\n"
    "## 6. 기대 효과\n산책로 안내 조회수를 첫 달 2,000회로 잡고 주간 보고에서 점검합니다. 근거는 공공데이터 개방 통계입니다.\n\n"
) * 2 + ("## 7. 참고 자료\nhttps://example.org/data 에서 원문을 내려받아 확인했습니다. 추가 점검 항목은 표로 정리했습니다.\n"
         "현장 조사 5곳에서 확인한 내용을 부록에 넣었습니다. 제출 전 목차와 쪽수를 다시 확인합니다.\n\n"
         "## 8. 정리\n새로 복사한 일정표를 부록으로 넣었습니다. 마지막 확인 날짜와 담당자 메모를 기록해 두었습니다.\n"
         "누구나 열람할 수 있는 공식 링크 https://example.org/notice 를 함께 붙였습니다.\n\n"
         "## 9. 부록\n설문 응답 34건과 현장 메모 8건을 표로 정리했고, 제출 전 점검표로 다시 확인합니다.\n")

STRONG = {"id": "c-strong", "title": "2027 공공데이터 아이디어 공모전 — 1등 출품 기획서", "category": "contest",
          "status": "ready_for_creation", "scope": "domestic", "prize_krw": 50_000_000, "fee_krw": 0,
          "deadline_iso": "2027-01-25T23:59:00+09:00", "deadline_confirmed": True, "rights_ok": True,
          "ai_policy": "AI 제작 허용", "deliverables": "기획서 12쪽", "competition": "low",
          "body": BODY, "tags": ["공모전", "공공데이터", "기획"],
          "platform": "공모전 접수", "platform_url": "https://example.org/notice", "bundle": "공모전 패키지",
          "quality": {"score": 97, "pass": True, "missing": []},
          "cta": [{"label": "안내", "url": "https://example.org/notice"}]}
WEAK = {"id": "c-weak", "title": "허접한 초안", "category": "contest", "status": "ready_for_creation",
        "body": "짧은 초안입니다.", "tags": [], "prize_krw": 100_000}


def main() -> int:
    import contest_judge as CJ

    print("[1] parse_judge_response — 모의 응답 스키마 검증")
    raw = ("REJECT: 배점표 대응이 없다\nREJECT: 근거 수치가 없다\n추상적인 표현이 많다\n점수: 87\n")
    p = CJ.parse_judge_response(raw)
    ok(p["valid"] and p["ok"] and p["score"] == 87.0, f"점수 87 파싱: {p['score']}")
    ok(any("배점표" in r for r in p["reasons"]) and len(p["reasons"]) >= 2, f"감점 사유 추출: {p['reasons'][:2]}")
    bad = CJ.parse_judge_response("좋은 글이지만 점수를 적지 않았습니다.")
    ok(bad["valid"] is False and bad["score"] is None, "점수 없는 응답 → 무효(합의에서 제외)")
    ok(CJ.JUDGE_SCHEMA["score"].startswith("0~100"), "스키마 문서 존재")

    print("[2] judge_review(judges=[3명]) — 병렬 심사 + 합의(이상치 완화) + 임계 80/90/95")
    calls = {"n": 0}

    def mk(score, reasons=None, engine=None):
        def _j(prompt, _system=None):
            calls["n"] += 1
            return "REJECT: %s\n점수: %s" % ((reasons or ["근거 부족"])[0], score)
        _j.engine = engine or {"key": "mock-judge", "provider": "Mock", "model": "m"}
        return _j

    jr = CJ.judge_review(STRONG, judges=[mk(96), mk(95), mk(40, ["이상치"])])
    ok(jr["llm_judge_used"] is True and jr["rubric"]["llm_consensus"]["n"] == 3,
       f"3명 병렬 심사 · 합의 n=3 ({calls['n']}회 호출)")
    cons = jr["rubric"]["llm_consensus"]
    ok(cons["outlier_dropped"] == 1 and cons["consensus"] == 95.5, f"이상치 40 제거 → 합의 {cons['consensus']} (제거 {cons['outlier_dropped']})")
    ok(jr["verdict"] == "FINAL_CANDIDATE" and jr["judge_score"] >= 95, f"강한 카드 → {jr['verdict']} ({jr['judge_score']})")
    weak_jr = CJ.judge_review(WEAK, judges=[mk(70), mk(75), mk(72)])
    ok(weak_jr["verdict"] == "DISCARD" and weak_jr["judge_score"] < 80, f"약한 카드 → {weak_jr['verdict']} ({weak_jr['judge_score']})")
    mid_jr = CJ.judge_review(STRONG, judges=[mk(88), mk(89), mk(87)])
    ok(mid_jr["verdict"] in ("AUTO_IMPROVE", "IMPROVE_TO_95") and mid_jr["judge_score"] <= 88.0,
       f"88점 합의 → 상한 적용 {mid_jr['verdict']} ({mid_jr['judge_score']})")
    ok(all("engine" in (j.get("engine") or {}) or j.get("engine") for j in mid_jr["rubric"]["llm_judges"]),
       "심사위원별 엔진 정보 기록")
    # 실패한 심사위원은 무시하고 나머지로 합의(예외가 카드 판정을 막지 않는다)
    def boom(prompt, _system=None):
        raise RuntimeError("engine down")
    jr_err = CJ.judge_review(STRONG, judges=[boom, mk(93), mk(94)])
    ok(jr_err["rubric"]["llm_consensus"]["n"] == 2 and jr_err["judge_score"] <= 93.5,
       f"죽은 심사위원 1명 → 남은 2명 합의 {jr_err['rubric']['llm_consensus']['consensus']}")

    print("[3] judge_pipeline — 후보 선별(상위 top_n 만 호출) → 병렬 심사 → 합의 → 폐기/개선/최종")
    cands = [dict(STRONG, id="c1"), dict(STRONG, id="c2", prize_krw=5_000_000),
             dict(WEAK, id="c3"), dict(WEAK, id="c4"), dict(WEAK, id="c5")]
    counted = {"n": 0}

    def count_judge(score):
        def _j(prompt, _system=None):
            counted["n"] += 1
            return "점수: %s" % score
        return _j

    pl = CJ.judge_pipeline(cands, now=datetime(2026, 12, 19, tzinfo=CJ.KST), judges=[count_judge(96), count_judge(95)],
                           top_n=2, use_llm=False)
    ok(pl["selected_count"] == 2 and pl["skipped_count"] == 3, f"top_n=2 선별: {pl['selected_count']} 선택 / {pl['skipped_count']} 보류")
    ok(counted["n"] == 4, f"심사 호출 = 선택 2건 × 심사위원 2명 = {counted['n']}회 (전체 5건 아님)")
    ok(all(r["verdict"] == "FINAL_CANDIDATE" for r in pl["selected"]), "합의 95.5 → 최종 후보")
    ok(pl["rule"].startswith("후보 선별") and pl["thresholds"]["discard_lt"] == 80, "흐름·임계 문구 고정")

    print("[4] factory_engines — 제작 AI 와 다른 계열 우선 · 병렬 패널(모의 _call)")
    import factory_engines as FE
    fake_pool = [
        {"key": "g1", "provider": "Groq", "model": "m1", "tier": 1, "speed_ms": 300},
        {"key": "g2", "provider": "Groq", "model": "m2", "tier": 1, "speed_ms": 350},
        {"key": "gm1", "provider": "Google", "model": "m3", "tier": 1, "speed_ms": 700},
        {"key": "or1", "provider": "OpenRouter", "model": "m4", "tier": 1, "speed_ms": 1200},
    ]
    orig_cand, orig_call, orig_rec = FE._judge_candidates, FE._call, FE._record
    try:
        FE._judge_candidates = lambda exclude=(): [e for e in fake_pool if e["key"] not in exclude]
        engs = FE.judge_panel_engines(2, exclude_providers=("Groq",))
        ok([e["key"] for e in engs] == ["gm1", "or1"], f"제작 계열(Groq) 제외 → 다른 계열 우선 {[e['key'] for e in engs]}")
        engs3 = FE.judge_panel_engines(3)
        ok(len({e["provider"] for e in engs3}) == 3, f"3명 → 제공사 3종 서로 다름 {[e['provider'] for e in engs3]}")
        FE._record = lambda *a, **k: None
        FE._call = lambda e, prompt, system, max_tokens, retry=0: ("REJECT: 근거 부족\n점수: 91", "")
        pr = FE.ask_panel("심사해줘", panel=3, exclude_providers=("Groq",))
        ok(pr["ok"] and pr["mode"] == "panel" and pr["ok_n"] == 2 and len(pr["judges"]) == 2,
           f"ask_panel 병렬 2명 응답: {[j['engine'] for j in pr['judges']]}")
        FE._call = lambda e, prompt, system, max_tokens, retry=0: ("", "HTTP 429")
        pr2 = FE.ask_panel("심사해줘", panel=2, exclude_providers=("Groq",))
        ok(pr2["ok"] is False and pr2["ok_n"] == 0, "모두 실패 → ok False(예외 없음)")
    finally:
        FE._judge_candidates, FE._call, FE._record = orig_cand, orig_call, orig_rec

    print("[5] 기본 배선 확인 — llm_judge_enabled · default_judge_panel")
    os.environ["NH_CONTEST_JUDGE_LLM"] = "0"
    ok(CJ.llm_judge_enabled() is False, "NH_CONTEST_JUDGE_LLM=0 → OFF")
    os.environ.pop("NH_CONTEST_JUDGE_LLM", None)
    ok(CJ.llm_judge_enabled() is True, "기본 → ON")
    ok(isinstance(CJ.default_judge_panel(producer_provider="Groq", panel=2), list),
       "default_judge_panel → 무료 엔진 호출기 목록(네트워크 호출 0)")
    os.environ["NH_CONTEST_JUDGE_LLM"] = "0"

    print()
    if FAILS:
        print("❌ 실패 %d건:" % len(FAILS))
        for f in FAILS:
            print("   -", f)
        return 1
    print("✅ contest_judge LLM 심사위원 배선 전체 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
