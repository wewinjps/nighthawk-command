#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧪 🌊 에코(FreeHub) — 공모전 1등 엔진 직결 자체 점검 (#57133 · 네트워크 0 · 모의 응답)

  python3 scripts/test_contest_echo_wiring.py

  [1] free_hub_client — 공모전 1순위 역할 상수(contest-1st-engine) · status/roles
  [2] 검수 5종 — 규격 · 금칙어 · 창의성 · 보안 · 현실성 (audit_card)
  [3] 90/95 1등 ready 게이트 — gate_ready · promote_status (80/90/95)
  [4] 에코 독립 심사위원 다중 검수 — echo_judge_callers(서로 다른 모델 계열) · judge_contest(합의)
      · 꺼짐/실패 시 기존 폴백(루브릭 · factory_engines 패널)
  [5] 기획(plan) · 초안(draft) · 고도화(improve) — 에코 1순위 + 실패 시 fallback:"existing"
  [6] produce — 기획→초안→심사(92)→고도화→재심사(96)→ready / 폐기 경로
  [7] dawn_contests · production_bank · contest_judge · pending_publish 직결 + 워크플로 env
"""
from __future__ import annotations

import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

FAILS: list[str] = []
ENV_KEYS = ("FREE_HUB_TOKEN", "CAPTAIN_FREE_HUB_TOKEN", "FREE_HUB_URL", "CAPTAIN_FREE_HUB_URL",
            "FREE_HUB_DISABLED", "NH_CONTEST_ECHO", "NH_CONTEST_ECHO_DRAFT", "NH_CONTEST_ECHO_SCOUT",
            "NH_CONTEST_JUDGE_LLM", "AURORA_ADMIN_PIN")


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


GOOD_BODY = """## 1. 심사 배점 대응표 (평가 기준)
| 평가 기준 | 배점 | 대응 내용 |
| 독창성 | 40점 | 공공데이터 4종 결합으로 기존 안내와 차별화 |
| 완성도 | 30점 | 기획서 12쪽 목차와 일정표 |
| 실행력 | 30점 | 21일 제작 일정과 검증 계획 |

이 아이디어는 공모전 출품용 기획서로, 요강의 마감 2027년 1월 25일과 자격·제출 형식·접수처를 원문 그대로 대조했습니다. 공공데이터 4종을 내려받아 결합했고 검증한 날짜를 표에 적었습니다. 근거 자료는 https://example.org/notice 에서 원문을 확인했고, 보조 자료는 https://example.org/data 에서 내려받았습니다.

## 2. 문제 정의와 배경
현재 보행 약자 안내는 지도 앱 3종에 흩어져 있어 엘리베이터 위치와 경사로 정보가 서로 다릅니다. 저상버스 정류장 1,284곳 가운데 실시간 도착 정보를 제공하는 곳은 312곳에 그칩니다. 이 차이 때문에 이용자는 환승마다 평균 7분을 더 기다리고, 하루 4,100건의 길 찾기 문의가 반복됩니다. 특히 휠체어 이용자 62명을 인터뷰한 결과 8할이 경사로 정보 부족을 가장 큰 불편으로 꼽았습니다.

## 3. 실행 단계
1단계로 요강 원문을 확인하고 배점표를 표로 옮깁니다. 2단계로 주장마다 출처와 수치를 붙입니다. 3단계로 점검 결과를 캡처로 남깁니다. 4단계로 제출 전 오탈자와 규격을 다시 확인합니다. 5단계로 현장 조사 5곳의 좌표와 사진을 공공데이터와 대조합니다.

## 4. 차별화 근거
기존 안내와 달리 보행 약자 이동 시간을 12분 단축했습니다. 현장 조사 5곳에서 확인한 내용을 부록에 정리했고, 설문 응답 34건을 표로 정리했습니다. 기존 지도 서비스 3종과 비교해 환승 안내 정확도가 18% 높았습니다. 경사로 기울기 기준 1/12 를 적용해 통과 지점 87곳을 따로 표시했습니다.

## 5. 기대 효과
첫 달 조회수 2,000회를 목표로 주간 보고에서 점검합니다. 시범 구간 6곳에서 이용자 120명의 의견을 모아 화면 문구를 다듬습니다. 두 달 뒤 재방문율 25%를 확인하고, 민원 응대 시간은 건당 6분에서 3분으로 줄입니다. 분기마다 데이터 갱신 주기 7일을 지키는지 점검하고, 개선 항목 3가지를 회의록에 남깁니다.

## 6. 추진 일정
1월 첫째 주 기획 확정, 둘째 주 프로토타입 제작을 진행합니다. 셋째 주 현장 점검 5곳을 마치고 넷째 주 마감 전에 제출합니다. 매주 금요일 진행률과 위험 요소를 점검표로 남깁니다. 2월 첫째 주에는 시범 구간 6곳의 이용자 의견을 반영합니다.

## 7. 예산과 자원
총 제작비 0원으로 무료 공공데이터와 자체 제작 도구만 사용합니다. 서버 비용은 정적 호스팅 무료 한도 안에서 운영하고, 개발 인력은 1명이 21일 동안 하루 3시간씩 투입합니다. 외부 디자인 의뢰와 유료 API 사용은 계획에 없습니다.

## 8. 증빙 및 확인
공공데이터 활용 신청서 캡처 1건, 현장 조사 사진 8장, 설문 응답 원본 34건을 증빙 폴더에 보관합니다. 제출 전 점검표로 링크 2개와 수치 12건을 다시 확인합니다. 담당자 확인 날짜를 표에 기록했습니다. 제출 규격인 12쪽과 파일 형식도 목록에서 다시 확인합니다. 심사위원이 확인할 수 있도록 부록 색인을 1쪽에 따로 넣었습니다."""

GOOD_CARD = {"id": "echo-strong", "title": "2027 공공데이터 아이디어 공모전 — 1등 출품 기획서", "category": "contest",
             "status": "ready_for_creation", "scope": "domestic", "prize_krw": 50_000_000, "fee_krw": 0,
             "deadline_iso": "2027-01-25T23:59:00+09:00", "deadline_confirmed": True, "rights_ok": True,
             "ai_policy": "AI 제작 허용", "deliverables": "기획서 12쪽", "competition": "low",
             "body": GOOD_BODY, "tags": ["공모전", "공공데이터", "기획"],
             "platform": "공모전 접수", "platform_url": "https://example.org/notice", "bundle": "공모전 패키지",
             "quality": {"score": 100, "pass": True, "missing": []},
             "cta": [{"label": "안내", "url": "https://example.org/notice"}]}

PLAN_DOC = {"strategy": "공공데이터 4종을 결합해 보행 약자 이동 시간을 줄이는 1등 기획서",
            "scoring_map": [{"criterion": "독창성", "points": "40점", "response": "공공데이터 4종 결합"},
                            {"criterion": "완성도", "points": "30점", "response": "12쪽 목차"},
                            {"criterion": "실행력", "points": "30점", "response": "21일 일정"}],
            "differentiators": ["실측 12분 단축", "현장 5곳", "설문 34건"],
            "outline": ["배점 대응표", "실행 단계", "차별화 근거", "기대 효과", "추진 일정"],
            "risks": ["지어낸 통계 금지", "자리표시 금지"]}


class FakeFH:
    """free_hub_client.chat / chat_json / models 를 가짜로 바꿔 끼운다(네트워크 0)."""

    def __init__(self, chat_text: str = "", chat_json: dict | None = None, models: list | None = None,
                 ok_flag: bool = True, routed: str = "gemini/gemini-3.5-flash-lite"):
        self.chat_text = chat_text
        self.chat_json_obj = chat_json or {}
        self.model_rows = models or [
            {"id": "openai/gpt-oss-120b", "provider": "groq", "owned_by": "groq", "tier": 84},
            {"id": "gemini-3.5-flash-lite", "provider": "gemini", "owned_by": "gemini", "tier": 80},
            {"id": "nvidia/nemotron-3-ultra-550b-a55b:free", "provider": "openrouter", "owned_by": "openrouter", "tier": 80},
        ]
        self.ok_flag = ok_flag
        self.routed = routed
        self.calls: list[dict] = []

    def __enter__(self):
        import free_hub_client as FH
        self.FH = FH
        self.saved = (FH.chat, FH.chat_json, FH.models)
        fake = self

        def _chat(prompt="", *, system="", model="auto", max_tokens=700, temperature=0.6, **kw):
            fake.calls.append({"kind": "chat", "model": model, "system": system, "prompt": prompt})
            if not fake.ok_flag:
                return {"ok": False, "text": "", "error": "no_engine", "status": 503, "routed_via": "", "model": ""}
            return {"ok": True, "text": fake.chat_text, "routed_via": fake.routed, "provider": fake.routed.split("/")[0],
                    "model": fake.routed.split("/", 1)[-1], "status": 200, "error": "", "latency_ms": 15, "via": "freehub"}

        def _chat_json(prompt="", *, system="", model="auto", max_tokens=800, temperature=0.5, **kw):
            fake.calls.append({"kind": "chat_json", "model": model, "system": system, "prompt": prompt})
            if not fake.ok_flag:
                return {"ok": False, "data": {}, "text": "", "error": "no_engine", "status": 503, "routed_via": ""}
            return {"ok": True, "data": copy.deepcopy(fake.chat_json_obj), "text": json.dumps(fake.chat_json_obj),
                    "routed_via": fake.routed, "provider": fake.routed.split("/")[0],
                    "model": fake.routed.split("/", 1)[-1], "status": 200, "error": "", "latency_ms": 15, "via": "freehub"}

        def _models(timeout=15):
            return {"ok": True, "models": copy.deepcopy(fake.model_rows), "build": "freehub-test", "error": ""}

        FH.chat, FH.chat_json, FH.models = _chat, _chat_json, _models
        return self

    def __exit__(self, *exc):
        self.FH.chat, self.FH.chat_json, self.FH.models = self.saved
        return False


def test_client() -> None:
    print("[1] free_hub_client — 공모전 1순위 역할 상수")
    import free_hub_client as FH
    ok(FH.selftest() == 0, "free_hub_client selftest 통과(네트워크 0)")
    ok(FH.CONTEST_ROLE == "contest-1st-engine" and FH.CONTEST_ROLE in FH.FACTORY_ROLES,
       "CONTEST_ROLE=contest-1st-engine · FACTORY_ROLES 포함")
    st = FH.status()
    ok(st.get("contest_role") == "contest-1st-engine" and "contest-1st-engine" in (st.get("roles") or []),
       "status() 에 contest_role·roles 노출")
    ok(callable(FH.models) and callable(FH.health), "models()·health() 헬퍼 존재")


def test_audit() -> None:
    print("[2] 검수 5종 — 규격 · 금칙어 · 창의성 · 보안 · 현실성")
    import contest_echo as CE
    au = CE.audit_card(GOOD_CARD)
    ch = au["checks"]
    ok(au["ok"] is True and not au["missing"], f"우수 카드 5종 통과 (missing={au['missing']})")
    ok(ch["spec"]["ok"] and ch["banned"]["ok"] and ch["creativity"]["ok"] and ch["security"]["ok"] and ch["reality"]["ok"],
       "체크별 ok · 창의성 %.0f점(고유비율 %s)" % (ch["creativity"]["score"], ch["creativity"]["unique_ratio"]))
    ok(not CE.banned_scan("연락처 010-1234-5678")["ok"], "휴대폰번호 금칙어 차단")
    ok(not CE.banned_scan("문의 caps@example.com")["ok"], "이메일 금칙어 차단")
    ok(not CE.banned_scan("수상 보장 출품작")["ok"], "과장·보장 표현 차단")
    ok(not CE.banned_scan("계좌 349-0206-1524")["ok"], "계좌번호 금칙어 차단")
    ok(not CE.spec_check({"title": "제목", "category": "contest", "body": "짧음"})["ok"], "짧은 초안 규격 미달")
    bad = dict(GOOD_CARD, body="\n".join(["같은 문장을 계속 붙여넣습니다."] * 40))
    ok(not CE.creativity_check(bad)["ok"], "복붙 반복 초안 창의성 미달")
    ph = dict(GOOD_CARD, body=GOOD_BODY + "\nTODO: 여기에 작성 예정")
    ok(not CE.spec_check(ph)["ok"], "자리표시(TODO) 규격 미달")
    pb = dict(GOOD_CARD, body=GOOD_BODY + "\n연락 010-1234-5678 로 보내 주세요.")
    ok(not CE.audit_card(pb)["ok"], "금칙어 섞인 카드 audit 불통과")
    ok(CE.audit_card(GOOD_CARD)["ok"] is True, "우수 카드 audit ok(재확인)")


def test_gate() -> None:
    print("[3] 90/95 1등 ready 게이트")
    import contest_echo as CE
    au_ok = CE.audit_card(GOOD_CARD)
    au_bad = {"ok": False, "missing": ["금칙어 — 휴대폰번호(010-1234-5678)"]}
    # final = 96 FINAL
    r, f, why = CE.gate_ready({"judge_score": 96.0, "verdict": "FINAL_CANDIDATE"}, au_ok)
    ok(r is True and f is True and not why, "96점 FINAL_CANDIDATE + 검수 통과 → ready·final")
    # 90~94 = ready 이지만 final 아님
    r2, f2, why2 = CE.gate_ready({"judge_score": 92.0, "verdict": "IMPROVE_TO_95"}, au_ok)
    ok(r2 is True and f2 is False, "92점 IMPROVE_TO_95 + 검수 통과 → ready(고도화 대상), final 아님")
    ok(CE.gate_ready({"judge_score": 89.0, "verdict": "AUTO_IMPROVE"}, au_ok)[0] is False, "89점 → ready 아님")
    ok(CE.gate_ready({"judge_score": 70.0, "verdict": "DISCARD"}, au_ok)[0] is False, "70점 DISCARD → ready 아님")
    ok(CE.gate_ready({"judge_score": 97.0, "verdict": "FINAL_CANDIDATE"}, au_bad)[0] is False,
       "점수 97 이어도 검수 미달이면 ready 아님")
    ok(CE.promote_status({"judge_score": 96.0, "verdict": "FINAL_CANDIDATE"}, au_ok)[0] == "ready", "promote_status 96 → ready")
    ok(CE.promote_status({"judge_score": 92.0, "verdict": "IMPROVE_TO_95"}, au_ok)[0] == "재생성", "promote_status 92 → 재생성")
    ok(CE.promote_status({"judge_score": 75.0, "verdict": "DISCARD"}, au_ok)[0] == "폐기", "promote_status 75 → 폐기")
    ok(CE.promote_status({"judge_score": 96.0, "verdict": "FINAL_CANDIDATE"}, au_bad)[0] == "재생성",
       "promote_status 검수 미달 → 재생성(승인대기 금지)")


def test_echo_judges() -> None:
    print("[4] 에코 독립 심사위원 다중 검수 — panel 3명 · 합의 · 폴백")
    import contest_echo as CE
    import contest_judge as CJ
    CE._MODELS_CACHE["at"] = 0.0
    CE._MODELS_CACHE["hints"] = []
    os.environ["NH_CONTEST_ECHO"] = "0"
    ok(CE.echo_judge_callers(3) == [], "NH_CONTEST_ECHO=0 → 심사위원 0명(네트워크 0)")
    r0 = CE.judge_contest(GOOD_CARD, use_llm=False)
    ok(r0.get("echo", {}).get("judge_via") == "rubric" and "audit" in r0 and "ready" in r0,
       "에코 꺼짐 → 루브릭 폴백(판정 지속)")
    os.environ.pop("NH_CONTEST_ECHO", None)
    os.environ["FREE_HUB_TOKEN"] = "test-token"
    os.environ["FREE_HUB_URL"] = "https://hub.test"
    CE._MODELS_CACHE["at"] = 0.0
    CE._MODELS_CACHE["hints"] = []
    with FakeFH(chat_text="REJECT: 배점표 대응이 부족하다.\nREJECT: 근거 수치가 약하다.\n점수: 96") as fh:
        callers = CE.echo_judge_callers(3, producer_provider="groq")
        ok(len(callers) == 3 and all(callable(c) for c in callers), "에코 심사위원 3명 생성")
        keys = [c.engine["key"] for c in callers]
        ok(keys == ["echo-judge-1", "echo-judge-2", "echo-judge-3"], f"심사위원 키 {keys}")
        mods = [c.engine["model"] for c in callers]
        ok(len(set(mods)) == 3 and any("groq::" in m for m in mods) and any("gemini::" in m for m in mods),
           f"서로 다른 모델 계열 힌트(제공사 3종): {mods}")
        txt = callers[0]("심사해줘")
        ok("점수: 96" in txt and fh.calls and fh.calls[0]["model"].startswith("groq::"),
           "심사위원 호출 → 힌트 모델 사용 + 심사문 응답")
        ok(len(fh.calls) == 1, "심사위원 1명당 호출 1회")
        fh.calls.clear()
        jr = CE.judge_contest(GOOD_CARD, use_llm=True, panel=3)
        ok(jr.get("llm_judge_used") is True and jr.get("rubric", {}).get("llm_consensus", {}).get("n") == 3,
           f"3명 병렬 심사 합의 n=3 ({len(fh.calls)}회 호출)")
        ok(jr.get("verdict") == "FINAL_CANDIDATE" and jr.get("judge_score") == 96.0,
           f"합의 96 → FINAL_CANDIDATE ({jr.get('judge_score')})")
        ok(jr.get("ready") is True and jr.get("final_candidate") is True and jr.get("echo", {}).get("judge_via") == "echo",
           "검수 통과 + 96 → ready·final_candidate · judge_via=echo")
        ok(len(fh.calls) == 3 and all(c["kind"] == "chat" for c in fh.calls), "심사위원 3명 = 호출 3회(병렬)")
        # 첫 힌트 호출이 실패하면 같은 심사위원이 'auto' 로 1회 재시도
        calls2 = []

        def flaky(prompt="", *, system="", model="auto", max_tokens=700, temperature=0.6, **kw):
            calls2.append(model)
            if model != "auto":
                return {"ok": False, "text": "", "error": "no_engine", "status": 503, "routed_via": "", "model": ""}
            return {"ok": True, "text": "점수: 91", "routed_via": "groq/openai/gpt-oss-120b", "model": "openai/gpt-oss-120b",
                    "provider": "groq", "status": 200, "error": ""}
        saved_chat = fh.FH.chat
        fh.FH.chat = flaky
        try:
            t = callers[0]("심사해줘")
        finally:
            fh.FH.chat = saved_chat
        ok("점수: 91" in t and len(calls2) == 2 and calls2[-1] == "auto", "힌트 실패 → auto 재시도 성공")
        # 기본 패널이 에코를 1순위로 쓴다
        dp = CJ.default_judge_panel(panel=3)
        ok(len(dp) == 3 and all((c.engine or {}).get("provider") == "echo" for c in dp), "default_judge_panel → 에코 1순위")
    # 에코가 전부 실패해도 심사는 계속(루브릭 점수 유지)
    with FakeFH(ok_flag=False) as fh2:
        jr_fail = CE.judge_contest(GOOD_CARD, use_llm=True, panel=3)
        ok(jr_fail.get("llm_judge_used") is False and "judge_score" in jr_fail,
           "에코 심사 전부 실패 → 루브릭 점수로 계속(중단 0)")
    # 에코 꺼진 상태에서 default_judge_panel → 기존 factory_engines 폴백 경로
    os.environ["NH_CONTEST_ECHO"] = "0"
    import factory_engines as FE
    orig = FE.judge_panel_engines
    try:
        FE.judge_panel_engines = lambda n=3, exclude_providers=(): [{"key": "fe1", "provider": "Groq", "model": "m"}][:n]
        dp2 = CJ.default_judge_panel(panel=1)
        ok(len(dp2) == 1 and (dp2[0].engine or {}).get("key") == "fe1", "에코 꺼짐 → 기존 factory_engines 패널 폴백")
    finally:
        FE.judge_panel_engines = orig
        os.environ.pop("NH_CONTEST_ECHO", None)


def test_plan_draft_improve() -> None:
    print("[5] 기획(plan) · 초안(draft) · 고도화(improve) — 1순위 에코 + 폴백")
    import contest_echo as CE
    os.environ["FREE_HUB_TOKEN"] = "test-token"
    os.environ["FREE_HUB_URL"] = "https://hub.test"
    os.environ.pop("NH_CONTEST_ECHO", None)
    with FakeFH(chat_json=PLAN_DOC) as fh:
        pl = CE.plan(GOOD_CARD)
        ok(pl.get("ok") is True and pl.get("used") is True and pl.get("via") == "echo"
           and len(pl["plan"]["scoring_map"]) == 3 and "배점" in fh.calls[0]["system"] + fh.calls[0]["prompt"],
           "기획 → JSON 전략·배점표·차별화·목차")
        ok(fh.calls[0]["kind"] == "chat_json" and "1등" in fh.calls[0]["system"], "기획은 chat_json · 1등 프리미엄 시스템")
    with FakeFH(chat_json={"strategy": ""}) as fh:
        pl_bad = CE.plan(GOOD_CARD)
        ok(pl_bad["ok"] is False and pl_bad["fallback"] == "existing", "기획 스키마 미달 → fallback existing")
    with FakeFH(ok_flag=False):
        ok(CE.plan(GOOD_CARD)["fallback"] == "existing", "기획 호출 실패 → fallback existing")
    with FakeFH(chat_text=GOOD_BODY) as fh:
        dr = CE.draft(GOOD_CARD, PLAN_DOC)
        ok(dr.get("ok") is True and dr.get("via") == "echo" and dr.get("card", {}).get("body") == GOOD_BODY,
           "초안 → 게이트 5종 통과")
        ok("1,200자" in fh.calls[0]["system"] or "1,200" in fh.calls[0]["system"], "초안 시스템에 분량·1등 기준")
    with FakeFH(chat_text="짧은 초안입니다."):
        dr_bad = CE.draft(GOOD_CARD, PLAN_DOC)
        ok(dr_bad["ok"] is False and str(dr_bad.get("error", "")).startswith("gate_rejected"),
           "초안 게이트 미달(짧음) → ok False · 새 카드 채택 안 함")
        ok(dr_bad.get("card", {}).get("body") == "짧은 초안입니다." and dr_bad.get("fallback") == "existing",
           "미달 초안은 fallback existing 표시")
        # 폴백 호출기가 있으면 에코 실패 시 기존 엔진 결과를 쓴다(게이트 통과분만)
        fb_res = {"ok": True, "text": GOOD_BODY, "engine": {"key": "gemini-x", "provider": "Google", "model": "m"}}
        dr_fb = CE.draft(GOOD_CARD, PLAN_DOC, fallback=lambda p, s: fb_res)
        ok(dr_fb["ok"] is True and dr_fb["via"] == "fallback" and dr_fb["fallback"] == "existing",
           "에코 게이트 미달 → 기존 엔진 폴백(gate 통과분만 채택)")
    with FakeFH(ok_flag=False):
        dr_fail = CE.draft(GOOD_CARD, PLAN_DOC)
        ok(dr_fail["ok"] is False and dr_fail["fallback"] == "existing", "에코 초안 실패 → fallback existing")
    with FakeFH(chat_text=GOOD_BODY) as fh:
        jr = {"judge_score": 92.0, "verdict": "IMPROVE_TO_95", "why_reject": ["심사위원 관점: 근거 수치가 약하다"],
              "improve_actions": ["실제 수치·출처를 2개 이상 붙인다"]}
        ip = CE.improve(GOOD_CARD, jr, PLAN_DOC)
        ok(ip.get("ok") is True and ip.get("via") == "echo" and ip.get("card", {}).get("body") == GOOD_BODY,
           "고도화 → 감점 사유·개선 지시 반영")
        ok("근거 수치가 약하다" in fh.calls[0]["prompt"] and "실제 수치·출처" in fh.calls[0]["prompt"],
           "고도화 프롬프트에 why_reject·improve_actions 포함")
    ok(CE.improve(GOOD_CARD, {"judge_score": 90})["error"] == "no_judge_reasons",
       "심사 사유 없으면 고도화 호출 0")


def test_produce() -> None:
    print("[6] produce — 기획→초안→심사(92)→고도화→재심사(96)→ready / 폐기")
    import contest_echo as CE
    saved = (CE.plan, CE.draft, CE.judge_contest, CE.improve)
    try:
        calls = {"plan": 0, "draft": 0, "judge": 0, "improve": 0}

        def f_plan(card, **kw):
            calls["plan"] += 1
            return {"ok": True, "used": True, "via": "echo", "plan": PLAN_DOC}

        def f_draft(card, plan_doc=None, **kw):
            calls["draft"] += 1
            return {"ok": True, "used": True, "via": "echo", "card": dict(card, body=GOOD_BODY)}

        scores = [{"judge_score": 92.0, "verdict": "IMPROVE_TO_95", "why_reject": ["근거 부족"],
                   "improve_actions": ["출처 추가"], "ready": False, "final_candidate": False,
                   "audit": CE.audit_card(GOOD_CARD), "echo": {"judge_via": "echo", "panel": 3}},
                  {"judge_score": 96.0, "verdict": "FINAL_CANDIDATE", "why_reject": [], "improve_actions": [],
                   "ready": True, "final_candidate": True, "audit": CE.audit_card(GOOD_CARD),
                   "echo": {"judge_via": "echo", "panel": 3}}]

        def f_judge(card, **kw):
            i = min(calls["judge"], len(scores) - 1)
            calls["judge"] += 1
            return dict(scores[i])

        def f_improve(card, jr=None, plan_doc=None, **kw):
            calls["improve"] += 1
            return {"ok": True, "used": True, "via": "echo", "card": dict(card, body=GOOD_BODY + "\n보완 완료.")}

        CE.plan, CE.draft, CE.judge_contest, CE.improve = f_plan, f_draft, f_judge, f_improve
        res = CE.produce(GOOD_CARD, rounds=2)
        ok(res.get("status") == "ready" and res.get("ready") is True and res.get("final_candidate") is True,
           f"produce 92→고도화→96 → ready·final ({res.get('status')}, {res.get('judge_score')})")
        ok(calls == {"plan": 1, "draft": 1, "judge": 2, "improve": 1}, f"단계 호출 수 {calls}")
        ok([s["stage"] for s in res["steps"]] == ["plan", "draft", "judge", "improve", "judge"],
           f"단계 기록 {[s['stage'] for s in res['steps']]}")
        ok(res["card"].get("echo_ready") is True and res["card"].get("echo_final_candidate") is True,
           "card 에 echo_ready·echo_final_candidate 표식")
        # 80점 미만 → 폐기(고도화 0)
        calls.update({"plan": 0, "draft": 0, "judge": 0, "improve": 0})
        CE.judge_contest = lambda card, **kw: {"judge_score": 70.0, "verdict": "DISCARD", "why_reject": ["약함"],
                                               "improve_actions": [], "ready": False, "final_candidate": False,
                                               "audit": {"ok": True, "missing": []}, "echo": {"judge_via": "echo"}}
        res2 = CE.produce(GOOD_CARD, rounds=2)
        ok(res2["status"] == "폐기" and res2["ready"] is False and calls["improve"] == 0, "70점 → 폐기 · 고도화 0")
        # 90~94 에서 고도화 실패 → 재생성(ready 금지)
        calls.update({"plan": 0, "draft": 0, "judge": 0, "improve": 0})
        CE.judge_contest = f_judge
        calls["judge"] = 0
        CE.improve = lambda *a, **k: {"ok": False, "via": "echo", "error": "gate_rejected", "card": None}
        res3 = CE.produce(GOOD_CARD, rounds=2)
        ok(res3["status"] == "재생성" and res3["ready"] is False, "92점·고도화 실패 → 재생성(ready 아님)")
    finally:
        CE.plan, CE.draft, CE.judge_contest, CE.improve = saved


def test_wiring() -> None:
    print("[7] dawn_contests · production_bank · contest_judge · pending_publish · 워크플로 env")
    import contest_echo as CE
    import dawn_contests as DC
    import pending_publish as PP
    ok(hasattr(DC, "echo_plan") and hasattr(DC, "echo_draft") and hasattr(DC, "echo_improve")
       and hasattr(DC, "echo_judge") and hasattr(DC, "echo_produce"), "dawn_contests 에코 직결 함수 존재")
    doc = DC.load()
    it = (DC.priority_items(doc=doc) or [doc["items"][0]])[0]
    card = DC._echo_card(it)
    ok(card.get("category") == "contest" and "요건" in card.get("body", ""), f"dawn_contests 카드 변환 ({it.get('id')})")
    os.environ["NH_CONTEST_ECHO"] = "0"
    r = DC.echo_plan(it)
    ok(r.get("ok") is False and r.get("fallback") == "existing", "에코 꺼짐 → dawn_contests echo_plan fallback existing")
    os.environ.pop("NH_CONTEST_ECHO", None)
    ok(CE.ECHO_ROLE == "contest-1st-engine" and PP.CE is CE, "pending_publish 에 contest_echo(th 57133) 연결")
    src = open(os.path.join(HERE, "pending_publish.py"), encoding="utf-8").read()
    ok("CE.promote_status(jr, aud)" in src and "echo_ready" in src and "echo_review" not in src[:0],
       "pending_publish — promote_status(90/95 + 검수) → ready(승인대기)만")
    mk = open(os.path.join(HERE, "production_bank.py"), encoding="utf-8").read()
    ok("CE.enrich_card(row, now=now)" in mk and "CE.draft_enabled()" in mk,
       "production_bank — 제작 카드에 에코 기획·초안 반영(NH_CONTEST_ECHO_DRAFT=1 일 때만)")
    cs = open(os.path.join(HERE, "contest_scout.py"), encoding="utf-8").read()
    ok("echo_review(c) if echo_scout_enabled()" in cs and "NH_CONTEST_ECHO_SCOUT" in cs,
       "contest_scout — 발굴 후보 에코 1순위 검증(실패 시 규칙 기반)")
    cj = open(os.path.join(HERE, "contest_judge.py"), encoding="utf-8").read()
    ok("CE.echo_judge_callers(" in cj and "CE.gate_ready(ret, audit)" in cj,
       "contest_judge — default_judge_panel 에코 1순위 + judge_review ready 게이트")
    wf = os.path.join(ROOT, ".github", "workflows")
    for name in ("autopilot.yml", "yt-channels.yml"):
        t = open(os.path.join(wf, name), encoding="utf-8").read()
        ok("FREE_HUB_URL" in t and "FREE_HUB_TOKEN" in t, f"{name} — FREE_HUB_URL·FREE_HUB_TOKEN env(이미 있음)")
    # 에코 초안 훅 스위치 — 로컬/테스트 OFF, GitHub Actions(autopilot)에서 자동 ON · NH_CONTEST_ECHO_DRAFT 로 강제 가능
    os.environ.pop("NH_CONTEST_ECHO_DRAFT", None)
    os.environ.pop("GITHUB_ACTIONS", None)
    os.environ["FREE_HUB_TOKEN"] = "test-token"
    os.environ.pop("NH_CONTEST_ECHO", None)
    ok(CE.draft_enabled() is False, "로컬(GITHUB_ACTIONS 없음) → 에코 초안 훅 OFF(네트워크 0)")
    os.environ["GITHUB_ACTIONS"] = "true"
    ok(CE.draft_enabled() is True, "GitHub Actions → 에코 초안 훅 자동 ON(autopilot.yml FREE_HUB env 만으로)")
    os.environ["NH_CONTEST_ECHO_DRAFT"] = "0"
    ok(CE.draft_enabled() is False, "NH_CONTEST_ECHO_DRAFT=0 → 명시 OFF")
    os.environ.pop("NH_CONTEST_ECHO_DRAFT", None)
    os.environ.pop("GITHUB_ACTIONS", None)


def test_enrich() -> None:
    print("[8] production_bank enrich_card — 게이트 통과분만 카드에 반영, 실패·꺼짐은 원본 유지")
    import contest_echo as CE
    card = {"id": "fc-x", "category": "contest", "title": "공모전 제작 카드", "body": "기존 템플릿 본문 " * 20,
            "kind": "제작", "deadline_iso": "2027-01-25T23:59:00+09:00"}
    saved_env = {k: os.environ.get(k) for k in ("NH_CONTEST_ECHO_DRAFT", "GITHUB_ACTIONS", "NH_CONTEST_ECHO")}
    saved = CE.produce
    try:
        os.environ.pop("GITHUB_ACTIONS", None)
        os.environ.pop("NH_CONTEST_ECHO_DRAFT", None)
        os.environ["FREE_HUB_TOKEN"] = "test-token"
        os.environ.pop("NH_CONTEST_ECHO", None)
        same = CE.enrich_card(dict(card))
        ok(same.get("body") == card["body"] and "echo_ready" not in same, "초안 훅 OFF(로컬) → 원본 카드 그대로")
        os.environ["NH_CONTEST_ECHO_DRAFT"] = "1"
        CE.produce = lambda c, **kw: {"ok": True, "status": "ready", "ready": True, "final_candidate": True,
                                      "judge_score": 96.0, "verdict": "FINAL_CANDIDATE", "reasons": [],
                                      "steps": [{"stage": "plan", "via": "echo"}],
                                      "card": dict(c, body=GOOD_BODY)}
        r = CE.enrich_card(dict(card))
        ok(r.get("echo_ready") is True and r.get("echo_final_candidate") is True and r.get("echo_judge_score") == 96.0,
           "에코 produce ok → echo_ready·echo_final_candidate·점수 표식")
        ok(GOOD_BODY[:60] in r.get("body", "") and "🌊 에코 1순위 기획·초안" in r.get("body", ""),
           "카드 본문에 에코 초안 부착(기존 템플릿 유지 + 초안 블록)")
        ok(r.get("echo_draft") == GOOD_BODY and (r.get("echo") or {}).get("plan_via") == "echo", "echo_draft·plan_via 기록")
        CE.produce = lambda c, **kw: {"ok": False, "status": "재생성", "ready": False, "final_candidate": False,
                                      "judge_score": 88.0, "verdict": "AUTO_IMPROVE", "reasons": ["검수 미달"],
                                      "steps": [], "card": c}
        r2 = CE.enrich_card(dict(card))
        ok(r2.get("echo_ready") is False and r2.get("body") == card["body"] and "echo_draft" not in r2,
           "게이트 미달(88) → 본문 유지 · echo_ready False")
        def boom(c, **kw):
            raise RuntimeError("hub down")
        CE.produce = boom
        r3 = CE.enrich_card(dict(card))
        ok(r3.get("body") == card["body"] and r3.get("echo", {}).get("ok") is False, "예외 발생 → 원본 유지 · echo.ok False")
    finally:
        CE.produce = saved
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def main() -> int:
    saved = {k: os.environ.get(k) for k in ENV_KEYS}
    try:
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        os.environ["NH_CONTEST_JUDGE_LLM"] = "0"
        test_client()
        test_audit()
        test_gate()
        test_echo_judges()
        test_plan_draft_improve()
        test_produce()
        test_enrich()
        test_wiring()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    print()
    if FAILS:
        print("❌ 실패 %d건:" % len(FAILS))
        for f in FAILS:
            print("   -", f)
        return 1
    print("✅ 🌊 에코 공모전 1등 엔진 직결(기획·초안·고도화·독립 심사위원·90/95 ready 게이트) 전체 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
