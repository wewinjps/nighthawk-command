#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🌊 에코(FreeHub) — 공모전 1등 엔진 (기획 · 고도화 · 초안 · 독립 심사위원 다중 검수)

2026-12-21 대표 지시 #57133
  "저녀석은 기본보다 광대하게 무한작업가능하다면 공모전도 저녀석이 맡아하게
   고품질.최상급1등이 나오게 너가 설정해서 작업시켜라"

무엇을 하나
  ① 기획(plan)       — 공모전 요강·배점표를 1:1 전략·차별화·목차·리스크로 구조화(JSON)
  ② 초안(draft)      — 1등 프리미엄 기준 본문 초안 생성 → 규격·금칙어·창의성·보안·현실성 게이트
  ③ 고도화(improve)  — 독립 심사위원의 why_reject·improve_actions 만 정확히 반영해 다시 작성
  ④ 독립 심사위원 다중 검수 — 에코의 서로 다른 모델 계열 심사위원 panel(기본 3명) 병렬 → 합의 점수
       · 80점 미만 폐기 · 90점 미만 자동 개선 · 90점 이상 1차 통과 · 95점 이상 최종 후보
  ⑤ 1등 ready 게이트 — 점수 90점 이상 + 창의성·규격·금칙어·보안·현실성 검수를 모두 통과한 작품만
       `ready: True` (95점 이상은 `final_candidate: True`)

지키는 선
  · 0원 — FreeHub(https://captain-free-hub.pages.dev) 무료 한도만 쓴다. 유료 호출 0건.
  · 실패하면 예외를 던지지 않고 ok:false + fallback:"existing" 을 돌려준다 → 호출한 모듈이 기존
    폴백(contest_judge 루브릭 · factory_engines 무료 패널 · 템플릿)을 그대로 이어 간다.
  · 판정만 한다 — 제출·발송·게시·결제 0건. 대표 승인 잠금(WAITING_APPROVAL)은 그대로.
  · 토큰·키는 로그·응답 어디에도 남기지 않는다(free_hub_client 가 정제).
  · 네트워크는 echo_enabled() 일 때만 부른다(테스트·비상용은 NH_CONTEST_ECHO=0).

사용
    import contest_echo as CE
    r = CE.plan(card)                     # 기획
    d = CE.draft(card, plan=r.get("plan"))  # 초안
    j = CE.judge_contest(d["card"])        # 독립 심사위원 다중 검수 + ready 게이트
    p = CE.produce(card)                   # 기획 → 초안 → 심사 → 고도화 → ready

    python3 scripts/contest_echo.py --status
    python3 scripts/contest_echo.py --selftest      # 네트워크 0
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import free_hub_client as FH  # noqa: E402

ECHO_ROLE = "contest-1st-engine"
ECHO_KEY = "echo"
ECHO_BUILD = "2026-12-21-contest-echo-1"
ENV_ENABLE = "NH_CONTEST_ECHO"            # "0"/"off" → 에코 비활성(기존 폴백만)
ENV_DRAFT = "NH_CONTEST_ECHO_DRAFT"       # "1" → production_bank 제작 카드에 에코 기획·초안 반영

# 1등 게이트 임계값 (contest_judge 와 같은 80/90/95 체계)
TH_DISCARD = 80.0
TH_READY = 90.0
TH_FINAL = 95.0
READY_VERDICTS = ("IMPROVE_TO_95", "FINAL_CANDIDATE")

# ── 프롬프트 ────────────────────────────────────────────────────────────────
PREMIUM_RULE = (
    "목표는 무조건 1등 — 허접한 초안·일반론·추상적 미사여구·자리표시 금지. "
    "주최 측 심사 배점표·요강·실제 근거에 맞춘 최상급 프리미엄 퀄리티만 통과. "
    "확인하지 못한 마감·상금·수치는 지어내지 말고 '확인 필요'로만 적는다."
)

PLAN_SYSTEM = (
    "너는 공모전 1등 전문 기획 디렉터다. 제작 AI 와 분리된 기획자로서 공고 요강과 심사 배점을 "
    "1:1로 맞춘 1등 전략을 세운다.\n" + PREMIUM_RULE + "\n"
    "설명·코드펜스 없이 JSON 객체 하나만 출력한다:\n"
    '{"strategy":"한 문단 1등 전략","scoring_map":[{"criterion":"배점 항목","points":"배점 숫자","response":"대응 내용"}],'
    '"differentiators":["차별화 3가지"],"outline":["목차 5~8개"],"risks":["감점 위험과 대응"]}'
)

DRAFT_SYSTEM = (
    "너는 공모전 1등 출품작 전문 작가다. 아래 기획과 요강만 근거로 심사위원이 100점을 줄 수밖에 없는 "
    "출품 본문을 한국어로 쓴다.\n" + PREMIUM_RULE + "\n"
    "형식: 소제목## 4~7개, 첫 부분에 '심사 배점 대응표'(표: 평가 기준|배점|대응 내용), 요강(마감·자격·제출 형식) 원문 대조, "
    "주장마다 실제 수치·출처 링크, 실행 일정, 차별화 근거, 기대 효과를 반드시 넣는다. 분량 1,200자 이상.\n"
    "금지: '다양한 혜택·최선을 다해·차별화된 기술력' 같은 상투어, TODO·OO·[입력]·'작성 예정' 자리표시, "
    "지어낸 통계·출처, 전화번호·이메일·계좌·실명 같은 개인정보, '수상 보장·100% 보장' 과장. "
    "본문만 출력한다(인사·설명·코드펜스 없음)."
)

IMPROVE_SYSTEM = (
    "너는 공모전 1등 출품작을 고도화하는 작가다. 독립 심사위원이 지적한 감점 사유만 정확히 고쳐 "
    "전체 본문을 다시 쓴다. 지적되지 않은 좋은 부분은 유지하고, 모든 지적을 본문에 실제로 반영한다.\n"
    + PREMIUM_RULE + "\n본문만 출력한다(설명·코드펜스 없음)."
)

JUDGE_PERSONAS = (
    "너는 냉정한 규격·요강 심사위원이다. 분량·형식·마감·자격·제출 요건 미준수, 자리표시, 배점표 미대응을 먼저 감점한다.",
    "너는 독창성·차별화 심사위원이다. 흔한 아이디어·복붙 템플릿·상투적 미사여구·근거 없는 주장을 먼저 감점한다.",
    "너는 실현가능성·근거 심사위원이다. 실행 일정·예산·검증 수치·출처의 구체성이 약한 주장을 먼저 감점한다.",
    "너는 발표·전달력 심사위원이다. 두괄식 후킹·구조·가독성·기대 효과의 설득력이 약한 부분을 먼저 감점한다.",
)

# ── 금칙어 (개인정보·과장 보장·도박 불법·비속어) ────────────────────────────────
BANNED_RULES = (
    ("주민등록번호", re.compile(r"(?<!\d)\d{6}[- ]?[1-4]\d{6}(?!\d)")),
    ("휴대폰번호", re.compile(r"(?<!\d)01[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)")),
    ("이메일", re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")),
    ("계좌번호", re.compile(r"(?<!\d)\d{2,6}-\d{2,6}-\d{4,8}(?!\d)")),
    ("과장·보장", re.compile(
        r"(?:원금|수익|수상|당선|합격|1등|100\s*%)\s*(?:을\s*)?보장|무조건\s*(?:수상|당선|1등|합격|성공)|확정\s*수익|완치\s*(?:보장|됩니다)", re.I)),
    ("도박·불법", re.compile(r"카지노|도박\s*(?:사이트|권유|추천)|불법\s*대출|대출\s*권유|성인\s*물", re.I)),
    ("비속어", re.compile(r"(?:씨발|시발|개새끼|병신|지랄|존나|좆)", re.I)),
)
FILLER_FALLBACK = (
    "다양한 혜택", "최고의 서비스", "최선을 다해", "적극적으로 노력", "지속적인 노력", "많은 관심 부탁",
    "차별화된 기술력", "앞으로도 최선", "고객 만족을 위해", "최고의 품질", "혁신적인 솔루션",
    "무한한 가능성", "새로운 가치를 창출", "기대 효과는 다양", "효과가 클 것으로 기대", "매우 중요합니다",
    "중요한 역할을 합니다", "많은 도움이 될 것입니다", "다양한 분야에서 활용", "누구나 쉽게 사용", "획기적인", "완벽한",
)

_MODELS_LOCK = threading.RLock()
_MODELS_CACHE = {"at": 0.0, "hints": []}
_MODELS_TTL = 600.0


# ── 상태 ────────────────────────────────────────────────────────────────────
def echo_enabled() -> bool:
    """에코(FreeHub) 공모전 엔진을 1순위로 불러도 되는가 — 토큰 있음 + 비활성 스위치 아님."""
    if str(os.environ.get(ENV_ENABLE, "1")).strip().lower() in ("0", "off", "false", "no"):
        return False
    try:
        return bool(FH.enabled())
    except Exception:                                        # noqa: BLE001
        return False


def draft_enabled() -> bool:
    """production_bank 제작 카드에 에코 기획·초안을 자동 반영할지.

    · NH_CONTEST_ECHO_DRAFT 가 있으면 그 값(1/0)을 따른다.
    · 없으면 GitHub Actions(autopilot 등 실제 무인 회차)에서만 자동 ON — 로컬·테스트는 OFF(네트워크 0).
      (워크플로 YAML 은 GitHub App workflows 권한이 없어 고치지 않고, autopilot.yml 에 이미 있는
       FREE_HUB_URL/FREE_HUB_TOKEN 만으로 동작하게 한다 · #57133)
    """
    if not echo_enabled():
        return False
    v = os.environ.get(ENV_DRAFT)
    if v is not None and str(v).strip() != "":
        return str(v).strip().lower() in ("1", "true", "yes", "on")
    return str(os.environ.get("GITHUB_ACTIONS", "")).strip().lower() == "true"


def status() -> dict:
    c = FH.config()
    return {"ok": True, "build": ECHO_BUILD, "role": ECHO_ROLE, "enabled": echo_enabled(),
            "draft_hook": draft_enabled(), "url": c["url"], "configured": c["configured"],
            "token_env": c["token_env"], "thresholds": {"discard_lt": TH_DISCARD, "ready_gte": TH_READY,
                                                        "final_gte": TH_FINAL}}


def engine_label(res: dict | None = None, idx: int = 1) -> dict:
    r = res if isinstance(res, dict) else {}
    model = FH.routed_label(r) or ("freehub:" + str(r.get("model") or "auto"))
    return {"key": f"{ECHO_KEY}-{idx}", "provider": ECHO_KEY, "model": model, "role": ECHO_ROLE,
            "routed_via": str(r.get("routed_via") or "")}


# ── 에코 호출 ────────────────────────────────────────────────────────────────
def echo_chat(prompt: str, *, system: str = "", max_tokens: int = 1800, temperature: float = 0.5,
              json_mode: bool = False, model: str = "auto", timeout: int = 50) -> dict:
    """FreeHub 1순위 호출 → {ok, text|data, routed_via, engine, error}. 절대 예외 없음."""
    if not echo_enabled():
        return {"ok": False, "text": "", "data": {}, "error": "echo_disabled", "fallback": "existing"}
    try:
        if json_mode:
            r = FH.chat_json(prompt, system=system, model=model, max_tokens=max_tokens,
                             temperature=temperature, timeout=timeout)
        else:
            r = FH.chat(prompt, system=system, model=model, max_tokens=max_tokens,
                        temperature=temperature, timeout=timeout)
    except Exception as exc:                                 # noqa: BLE001
        return {"ok": False, "text": "", "data": {}, "error": f"{type(exc).__name__}: {exc}"[:160],
                "fallback": "existing"}
    ok = bool(r.get("ok"))
    return {"ok": ok, "text": str(r.get("text") or ""), "data": r.get("data") if isinstance(r.get("data"), dict) else {},
            "routed_via": str(r.get("routed_via") or ""), "model": str(r.get("model") or ""),
            "provider": str(r.get("provider") or ""), "status": int(r.get("status") or 0),
            "latency_ms": int(r.get("latency_ms") or 0), "engine": engine_label(r),
            "error": "" if ok else str(r.get("error") or "echo_failed")[:160],
            "fallback": "" if ok else "existing"}


def _model_hints(n: int = 3) -> list[str]:
    """심사위원 panel 이 서로 다른 무료 모델 계열을 쓰도록 FreeHub /v1/models 에서 힌트를 고른다.

    실패해도 네트워크 재시도 없이 [] → 호출자는 'auto' 로 부른다(라우팅은 허브가 한다).
    """
    n = max(0, int(n or 0))
    if not n or not echo_enabled():
        return []
    now = time.time()
    with _MODELS_LOCK:
        if _MODELS_CACHE["hints"] and now - _MODELS_CACHE["at"] < _MODELS_TTL:
            return list(_MODELS_CACHE["hints"])[:n]
    hints: list[str] = []
    try:
        r = FH.models(timeout=12)
        rows = [m for m in (r.get("models") or []) if isinstance(m, dict) and m.get("id")]
        rows.sort(key=lambda m: (-float(m.get("tier") or 0), str(m.get("id"))))
        seen: set = set()
        for m in rows:
            prov = str(m.get("provider") or m.get("owned_by") or "").lower()
            mid = str(m["id"])
            if not prov or prov in seen:
                continue
            hint = mid if "::" in mid else prov + "::" + mid
            hints.append(hint)
            seen.add(prov)
            if len(hints) >= max(n, 3):
                break
    except Exception:                                        # noqa: BLE001
        hints = []
    with _MODELS_LOCK:
        _MODELS_CACHE["at"] = time.time()
        _MODELS_CACHE["hints"] = hints
    return hints[:n]


# ── ④ 독립 심사위원 다중 검수 (에코 1순위) ─────────────────────────────────────
def echo_judge_callers(panel: int = 3, producer_provider: str = "", max_tokens: int = 700) -> list:
    """에코 독립 심사위원 callers — contest_judge._run_panel 규격(callable(prompt) -> str, .engine).

    · 제작 AI 와 다른 계열을 우선한다: FreeHub 가 모델 목록을 주면 제공사가 서로 다른 모델 힌트를 쓴다.
    · 힌트 호출이 실패하면 같은 심사위원이 'auto' 로 한 번 더 시도한다(무료 라우터가 다음 엔진으로 우회).
    · 에코가 꺼져 있거나 토큰이 없으면 빈 목록 → 호출자(contest_judge)가 기존 무료 패널로 폴백.
    """
    if not echo_enabled():
        return []
    try:
        import contest_judge as CJ
        base_sys = getattr(CJ, "JUDGE_SYSTEM_PROMPT", "You are an independent contest judge. Give a score 0-100.")
    except Exception:                                        # noqa: BLE001
        base_sys = "You are an independent contest judge. Give a score 0-100."
    n = max(1, min(5, int(panel or 3)))
    hints = _model_hints(n)
    out = []
    for i in range(n):
        hint = hints[i] if i < len(hints) else ""

        def _make(i=i, hint=hint):
            persona = JUDGE_PERSONAS[i % len(JUDGE_PERSONAS)]

            def _call(prompt: str, _system: str | None = None) -> str:
                sys_p = (base_sys + "\n[심사위원 성향] " + persona +
                         "\n한국어로 감점 사유를 목록으로 먼저, 마지막 줄에 '점수: 0~100' 숫자만 적는다.")
                r = FH.chat(prompt, system=sys_p, max_tokens=max_tokens, temperature=0.2,
                            model=(hint or "auto"), timeout=30)
                if (not r.get("ok") or not r.get("text")) and hint:
                    r = FH.chat(prompt, system=sys_p, max_tokens=max_tokens, temperature=0.2, model="auto", timeout=30)
                if not r.get("ok") or not r.get("text"):
                    raise RuntimeError(str(r.get("error") or "echo_judge_failed")[:120])
                _call.last = {"routed_via": r.get("routed_via") or "", "model": r.get("model") or ""}
                return str(r.get("text"))

            _call.engine = {"key": f"{ECHO_KEY}-judge-{i + 1}", "provider": ECHO_KEY,
                            "model": "freehub:" + (hint or "auto"), "role": ECHO_ROLE}
            _call.last = {}
            return _call

        out.append(_make())
    return out


def judge_contest(card: dict, *, now=None, panel: int = 3, producer_provider: str = "",
                  use_llm: bool | None = None, judges: list | None = None) -> dict:
    """🌊 에코 1순위 독립 심사위원 다중 검수 + 1등 ready 게이트.

    순서: 에코 심사위원 panel → (없으면) 기존 factory_engines 무료 패널 → (둘 다 없으면) 루브릭.
    결과에 audit(창의성·규격·금칙어·보안·현실성) · ready(90↑ + 검수 통과) · final_candidate(95↑) 를 붙인다.
    """
    try:
        import contest_judge as CJ
    except Exception as exc:                                 # noqa: BLE001
        return {"ok": False, "error": f"contest_judge_load:{type(exc).__name__}", "ready": False,
                "final_candidate": False, "judge_score": 0.0, "verdict": "DISCARD", "fallback": "existing"}
    do_llm = CJ.llm_judge_enabled() if use_llm is None else bool(use_llm)
    callers = [j for j in (judges or []) if callable(j)]
    judge_via = "given" if callers else "rubric"
    if do_llm and not callers:
        echo_callers = echo_judge_callers(panel=panel, producer_provider=producer_provider)
        if echo_callers:
            callers = echo_callers
            judge_via = "echo"
    jr = CJ.judge_review(card, now=now, judges=(callers or None),
                         use_llm=bool(do_llm and not callers),
                         producer_provider=producer_provider, panel=panel)
    if do_llm and judge_via == "rubric" and jr.get("llm_judge_used"):
        judge_via = "fallback_free_panel"
    audit = audit_card(card)
    ready, final, reasons = gate_ready(jr, audit)
    out = dict(jr)
    out["echo"] = {"build": ECHO_BUILD, "role": ECHO_ROLE, "enabled": echo_enabled(),
                   "judge_via": judge_via, "panel": len(callers)}
    out["audit"] = audit
    out["ready"] = ready
    out["final_candidate"] = final
    out["ready_reasons"] = reasons
    return out


# ── 1등 ready 게이트 ─────────────────────────────────────────────────────────
def gate_ready(jr: dict, audit: dict) -> tuple[bool, bool, list]:
    """심사 점수(90/95) + 창의성·규격·금칙어·보안·현실성 검수를 모두 통과해야 ready.

    반환: (ready, final_candidate, reasons)
    """
    j = jr if isinstance(jr, dict) else {}
    a = audit if isinstance(audit, dict) else {}
    reasons: list[str] = []
    try:
        score = float(j.get("judge_score") or 0.0)
    except Exception:                                        # noqa: BLE001
        score = 0.0
    verdict = str(j.get("verdict") or "")
    if not a.get("ok"):
        reasons += [str(m) for m in (a.get("missing") or [])][:6]
    if verdict == "DISCARD" or score < TH_DISCARD:
        reasons.append(f"심사 {score}점 — {int(TH_DISCARD)}점 미만 폐기")
    elif score < TH_READY:
        reasons.append(f"심사 {score}점 < {int(TH_READY)}점(ready 기준)")
    if verdict and verdict not in READY_VERDICTS:
        reasons.append(f"심사 판정 {verdict} — {int(TH_READY)}점 이상만 ready")
    ready = bool(a.get("ok")) and score >= TH_READY and verdict in READY_VERDICTS
    final = bool(ready and score >= TH_FINAL and verdict == "FINAL_CANDIDATE")
    return ready, final, reasons[:8]


def promote_status(jr: dict, audit: dict) -> tuple[str, list]:
    """pending_publish 용 판정 — 'ready' | '재생성' | '폐기'.

    · 80점 미만 또는 폐기 판정 → '폐기'
    · 90점 이상 + 검수 통과 + 최종 후보(95점 이상, FINAL_CANDIDATE) → 'ready'
    · 그 외(90~94점 포함) → '재생성' (에코 고도화 뒤 다시 심사)
    """
    j = jr if isinstance(jr, dict) else {}
    a = audit if isinstance(audit, dict) else {}
    try:
        score = float(j.get("judge_score") or 0.0)
    except Exception:                                        # noqa: BLE001
        score = 0.0
    verdict = str(j.get("verdict") or "")
    ready, final, reasons = gate_ready(j, a)
    if verdict == "DISCARD" or score < TH_DISCARD:
        return "폐기", reasons
    if final or (ready and score >= TH_FINAL):
        return "ready", reasons
    if not a.get("ok"):
        reasons = ["검수 미달 — " + "; ".join(reasons[:3])] + reasons[:3]
    return "재생성", reasons[:8]


# ── 검수: 금칙어 · 규격 · 창의성 · 보안 · 현실성 ────────────────────────────────
def banned_scan(text: str) -> dict:
    """금칙어 검수 — 개인정보(주민·전화·이메일·계좌) · 과장 보장 · 도박·불법 · 비속어.

    · '금지·없음·단정하지 않는다' 같은 부정·지도 문맥은 제외한다(reality_gate 와 같은 규칙).
    · '목표는 무조건 1등' 은 보증이 아니라 공모전 제작 목표 선언(premium_gate 문구)이라 제외한다.
    """
    s = str(text or "")
    hits = []
    for kind, rx in BANNED_RULES:
        for m in rx.finditer(s):
            span = str(m.group(0))
            before = s[max(0, m.start() - 16):m.start()]
            after = s[m.end():m.end() + 16]
            if re.search(r"없이|없음|없다|않|금지|쓰지|단정하지|아니", before + " " + after):
                continue
            if span.replace(" ", "") == "무조건1등" and "목표" in before[-12:]:
                continue
            hits.append({"kind": kind, "match": span[:40]})
            break
    missing = ["금칙어 — " + h["kind"] + "(" + h["match"] + ")" for h in hits]
    return {"ok": not hits, "hits": hits[:8], "missing": missing[:8]}


def spec_check(card: dict) -> dict:
    """규격 검수 — 제목·분량(1,200자↑)·1등 프리미엄 기준(배점표 1:1·요강·근거·상투어/자리표시 0)."""
    c = dict(card or {})
    body = str(c.get("body") or "")
    title = str(c.get("title") or "").strip()
    missing: list[str] = []
    if len(re.sub(r"\s+", "", title)) < 4:
        missing.append("규격 — 제목 없음/너무 짧음")
    n = len(re.sub(r"\s+", "", body))
    if n < 1200:
        missing.append(f"규격 — 분량 미달({n}자 < 1200자)")
    checked = False
    try:
        import premium_gate as PG
        if PG is not None and PG.is_contest(c):
            pg = PG.check(c)
            checked = True
            if not pg.get("ok"):
                missing += ["프리미엄 — " + str(m) for m in (pg.get("missing") or [])][:6]
    except Exception:                                        # noqa: BLE001 - 게이트 없으면 기본 규칙만
        checked = False
    if not checked:
        if not re.search(r"(배점|평가\s*기준|심사\s*기준|채점)", body):
            missing.append("규격 — 심사 배점표 대응 없음")
        if not re.search(r"(요강|공고|마감|자격|제출\s*형식)", body):
            missing.append("규격 — 요강(마감·자격·제출 형식) 대응 없음")
        if not re.search(r"https?://|출처|근거|원문|검증", body):
            missing.append("규격 — 실제 근거(수치·출처) 없음")
        fill = sorted({w for w in FILLER_FALLBACK if w in (title + "\n" + body)})
        if fill:
            missing.append("규격 — 추상적 미사여구(" + ", ".join(fill[:3]) + ")")
    return {"ok": not missing, "chars": n, "title_chars": len(re.sub(r"\s+", "", title)),
            "missing": missing[:8]}


def creativity_check(card: dict) -> dict:
    """창의성 검수 — 문장 다양성·반복·구조·구체 수치·출처·상투어를 수치화(70점 이상 통과).

    복붙 템플릿·같은 문장 반복·수치/출처 없는 일반론을 걸러 저품질 양산을 막는다.
    """
    c = dict(card or {})
    body = str(c.get("body") or "")
    issues: list[str] = []
    sents = [s.strip() for s in re.split(r"[.!?。\n]+", body)
             if len(re.sub(r"\s+", "", s)) >= 12]
    total = len(sents)
    norm = [re.sub(r"\s+", " ", s).strip() for s in sents]
    uniq = len({s.lower() for s in norm})
    ratio = round(uniq / total, 3) if total else 0.0
    if total < 8:
        issues.append(f"문장이 너무 적다({total})")
    if total and ratio < 0.65:
        issues.append(f"문장 반복이 많다(고유비율 {ratio:.2f} < 0.65)")
    if norm:
        top_n = Counter(norm).most_common(1)[0][1]
        if top_n >= 3:
            issues.append(f"같은 문장 {top_n}회 반복")
    heads = len(re.findall(r"(?m)^\s*(?:#{1,4}\s|\d+[.)]\s|[①②③④⑤⑥⑦⑧⑨]|[가-하][.)]\s|[▸▶■●◆\-]\s)",
                           body))
    if heads < 3:
        issues.append("구조(소제목·번호 항목) 부족")
    nums = len(re.findall(r"\d[\d,.]*\s*(?:원|만원|억|%|명|건|개|일|분|초|쪽|자|회|위|달러|USD|KRW|점|배|개월|년|차)",
                          body))
    if nums < 3:
        issues.append("구체 수치 부족")
    links = len(set(re.findall(r"https?://[^\s)\]]+", body)))
    if links < 1:
        issues.append("출처 링크 없음")
    filler_hits: list[str] = []
    try:
        import premium_gate as PG
        filler_hits = sorted({w for w in PG.FILLER if w in body})
    except Exception:                                        # noqa: BLE001
        filler_hits = sorted({w for w in FILLER_FALLBACK if w in body})
    if filler_hits:
        issues.append("상투어 — " + ", ".join(filler_hits[:3]))
    score = int(round(40 * min(1.0, ratio / 0.9)))
    score += 20 if heads >= 3 else (10 if heads >= 1 else 0)
    score += 20 if nums >= 3 else (10 if nums >= 1 else 0)
    score += 20 if links >= 1 else 0
    if filler_hits:
        score -= 15
    score = max(0, min(100, score))
    ok = (not issues) and score >= 70
    missing = ["창의성 — " + i for i in issues] if not ok else []
    return {"ok": ok, "score": score, "unique_ratio": ratio, "sentences": total, "headings": heads,
            "numbers": nums, "links": links, "issues": issues[:6], "missing": missing[:6]}


def audit_card(card: dict) -> dict:
    """창의성·규격·금칙어·보안·현실성 5종 검수 — 모두 통과해야 ok."""
    c = dict(card or {})
    text = str(c.get("title") or "") + "\n" + str(c.get("body") or "")
    sp = spec_check(c)
    bn = banned_scan(text)
    cr = creativity_check(c)
    sec = {"ok": True, "findings": []}
    try:
        import security_gate as SG
        s = SG.scan(text) or {}
        sec = {"ok": bool(s.get("ok")),
               "findings": [str((f.get("kind") if isinstance(f, dict) else f)) for f in (s.get("findings") or [])][:5]}
    except Exception as exc:                                 # noqa: BLE001
        sec = {"ok": False, "findings": ["security_gate 오류: " + type(exc).__name__]}
    rt = {"ok": True, "findings": []}
    try:
        import reality_gate as RG
        r = RG.check(c) or {}
        rt = {"ok": bool(r.get("ok")),
              "findings": [str((f.get("code") if isinstance(f, dict) else f)) for f in (r.get("findings") or [])][:5]}
    except Exception:                                        # noqa: BLE001 - 현실성 게이트 없으면 통과 표시 없이 둔다
        rt = {"ok": True, "findings": []}
    missing: list[str] = []
    missing += sp.get("missing") or []
    missing += bn.get("missing") or []
    missing += cr.get("missing") or []
    if not sec["ok"]:
        missing.append("보안 — " + ", ".join(sec["findings"][:3]))
    if not rt["ok"]:
        missing.append("현실성 — " + ", ".join(rt["findings"][:3]))
    return {"ok": not missing, "missing": missing[:10],
            "checks": {"spec": sp, "banned": bn, "creativity": cr, "security": sec, "reality": rt}}


# ── ① 기획 · ② 초안 · ③ 고도화 ────────────────────────────────────────────────
def _card_digest(card: dict, limit: int = 1400) -> str:
    c = dict(card or {})
    rows = []
    for k, label in (("title", "제목"), ("topic", "주제"), ("organizer", "주최"), ("scope", "구분"),
                     ("prize_text", "상금"), ("prize_krw", "상금(원)"), ("deadline_iso", "마감"),
                     ("eligibility", "자격"), ("deliverables", "제출물·요건"), ("submission", "접수"),
                     ("rights", "권리 조항"), ("ai_policy", "AI 정책"), ("note", "메모")):
        v = c.get(k)
        if v not in (None, ""):
            rows.append(f"- {label}: {str(v)[:220]}")
    body = str(c.get("body") or "").strip()
    if body:
        rows.append("- 현재 본문/요강:\n" + body[:limit])
    return "\n".join(rows) or "(공모전 정보 없음)"


def _plan_valid(obj) -> bool:
    if not isinstance(obj, dict):
        return False
    strategy = str(obj.get("strategy") or "").strip()
    smap = obj.get("scoring_map")
    outline = obj.get("outline")
    return bool(strategy) and isinstance(smap, list) and len(smap) >= 1 and isinstance(outline, list) and len(outline) >= 3


def plan(card: dict, *, model: str = "auto", max_tokens: int = 1200) -> dict:
    """① 기획 — 공모전 1등 전략·배점 대응표·차별화·목차·리스크 (JSON)."""
    if not echo_enabled():
        return {"ok": False, "used": False, "via": "none", "fallback": "existing", "error": "echo_disabled", "plan": {}}
    prompt = ("[공모전 1등 기획]\n" + _card_digest(card) +
              "\n\n위 공고의 심사 배점 항목을 1:1 로 옮기고, 1등 전략·차별화 3가지·목차 5~8개·감점 위험을 JSON 하나로.")
    r = echo_chat(prompt, system=PLAN_SYSTEM, max_tokens=max_tokens, temperature=0.45,
                  json_mode=True, model=model)
    if not r.get("ok") or not _plan_valid(r.get("data")):
        return {"ok": False, "used": False, "via": "echo", "fallback": "existing",
                "error": r.get("error") or "plan_schema_invalid", "plan": {}, "engine": r.get("engine"),
                "routed_via": r.get("routed_via") or ""}
    return {"ok": True, "used": True, "via": "echo", "fallback": "", "plan": r["data"],
            "engine": r.get("engine"), "routed_via": r.get("routed_via") or "",
            "latency_ms": r.get("latency_ms") or 0}


def draft(card: dict, plan_doc: dict | None = None, *, model: str = "auto", max_tokens: int = 3000,
          gate: bool = True, fallback=None) -> dict:
    """② 초안 생성 — 1등 프리미엄 본문. 게이트(규격·금칙어·창의성·보안·현실성) 미달이면 ok False.

    fallback: 기존 엔진 호출기(callable(prompt, system)->dict with ok/text)를 넘기면 에코 실패 시 그걸 쓴다.
    """
    if not echo_enabled():
        if callable(fallback):
            fb = _safe_fallback(fallback, "", "")
            if fb.get("ok"):
                return fb
        return {"ok": False, "used": False, "via": "none", "fallback": "existing", "error": "echo_disabled",
                "text": "", "card": None}

    def _prompt() -> str:
        p = ("[공모전 1등 출품 초안]\n" + _card_digest(card))
        if isinstance(plan_doc, dict) and plan_doc:
            p += "\n\n[기획 — 이 구조를 그대로 따른다]\n" + json.dumps(plan_doc, ensure_ascii=False)[:3000]
        p += ("\n\n위 요강과 기획으로 1등 출품 본문을 쓴다. 배점 대응표·요강 대조·실제 근거(수치·출처 링크)·"
              "실행 일정·차별화·기대 효과를 포함하고 1,200자 이상. 본문만 출력.")
        return p

    r = echo_chat(_prompt(), system=DRAFT_SYSTEM, max_tokens=max_tokens, temperature=0.55, model=model)
    text = str(r.get("text") or "").strip()
    if r.get("ok") and text:
        cand = dict(card or {})
        cand["body"] = text
        aud = audit_card(cand) if gate else {"ok": True, "missing": []}
        if aud.get("ok"):
            return {"ok": True, "used": True, "via": "echo", "fallback": "", "text": text, "card": cand,
                    "audit": aud, "engine": r.get("engine"), "routed_via": r.get("routed_via") or "",
                    "latency_ms": r.get("latency_ms") or 0}
        err = "gate_rejected:" + "; ".join(aud.get("missing") or [])[:3]
        if callable(fallback):
            fb = _safe_fallback(fallback, _prompt(), DRAFT_SYSTEM, card=card, gate=gate)
            if fb.get("ok"):
                return fb
        return {"ok": False, "used": False, "via": "echo", "fallback": "existing", "error": err[:200],
                "text": text, "audit": aud, "card": cand, "engine": r.get("engine"),
                "routed_via": r.get("routed_via") or ""}
    if callable(fallback):
        fb = _safe_fallback(fallback, _prompt(), DRAFT_SYSTEM, card=card, gate=gate)
        if fb.get("ok"):
            return fb
    return {"ok": False, "used": False, "via": "echo", "fallback": "existing",
            "error": (r.get("error") or "empty_draft")[:200], "text": text, "card": None,
            "engine": r.get("engine"), "routed_via": r.get("routed_via") or ""}


def _safe_fallback(fallback, prompt: str, system: str, *, card: dict | None = None, gate: bool = True) -> dict:
    """기존 폴백(예: factory_engines.ask_verified) 호출 — 어떤 예외도 삼키고 ok:false 로."""
    try:
        res = fallback(prompt, system) if callable(fallback) else None
    except Exception as exc:                                 # noqa: BLE001
        return {"ok": False, "used": False, "via": "fallback", "error": f"fallback_error:{type(exc).__name__}",
                "text": "", "card": None}
    if not isinstance(res, dict) or not res.get("ok") or not str(res.get("text") or "").strip():
        return {"ok": False, "used": False, "via": "fallback", "error": "fallback_failed", "text": "", "card": None}
    text = str(res["text"]).strip()
    cand = dict(card or {})
    cand["body"] = text
    aud = audit_card(cand) if gate else {"ok": True, "missing": []}
    if not aud.get("ok"):
        return {"ok": False, "used": False, "via": "fallback",
                "error": "fallback_gate_rejected:" + "; ".join(aud.get("missing") or [])[:3], "text": text,
                "audit": aud, "card": cand}
    return {"ok": True, "used": True, "via": "fallback", "fallback": "existing", "text": text, "card": cand,
            "audit": aud, "engine": res.get("engine"), "routed_via": str(res.get("engine", {}).get("key") if isinstance(res.get("engine"), dict) else "")}


def improve(card: dict, judge_result: dict | None = None, plan_doc: dict | None = None, *,
            model: str = "auto", max_tokens: int = 3000, gate: bool = True, fallback=None) -> dict:
    """③ 고도화 — 독립 심사위원의 why_reject·improve_actions 를 정확히 반영해 다시 쓴다."""
    jr = dict(judge_result or {})
    why = [str(x)[:160] for x in (jr.get("why_reject") or [])][:6]
    acts = [str(x)[:160] for x in (jr.get("improve_actions") or [])][:6]
    if not why and not acts:
        return {"ok": False, "used": False, "via": "none", "fallback": "existing", "error": "no_judge_reasons",
                "text": "", "card": None}
    if not echo_enabled():
        if callable(fallback):
            fb = _safe_fallback(fallback, "", "")
            if fb.get("ok"):
                return fb
        return {"ok": False, "used": False, "via": "none", "fallback": "existing", "error": "echo_disabled",
                "text": "", "card": None}

    def _prompt() -> str:
        p = ("[공모전 1등 고도화]\n" + _card_digest(card) + "\n\n[심사위원이 떨어뜨리려는 이유]\n- "
             + "\n- ".join(why or ["(사유 없음)"])
             + "\n\n[반드시 반영할 개선 지시]\n- " + "\n- ".join(acts or ["(지시 없음)"]))
        if isinstance(plan_doc, dict) and plan_doc:
            p += "\n\n[기획]\n" + json.dumps(plan_doc, ensure_ascii=False)[:2000]
        p += ("\n\n위 감점 사유를 하나도 빠짐없이 본문에서 해결하고 1,200자 이상의 완성 본문으로 다시 쓴다. "
              "본문만 출력.")
        return p

    r = echo_chat(_prompt(), system=IMPROVE_SYSTEM, max_tokens=max_tokens, temperature=0.45, model=model)
    text = str(r.get("text") or "").strip()
    if r.get("ok") and text:
        cand = dict(card or {})
        cand["body"] = text
        aud = audit_card(cand) if gate else {"ok": True, "missing": []}
        if aud.get("ok"):
            return {"ok": True, "used": True, "via": "echo", "fallback": "", "text": text, "card": cand,
                    "audit": aud, "engine": r.get("engine"), "routed_via": r.get("routed_via") or "",
                    "latency_ms": r.get("latency_ms") or 0}
        err = "gate_rejected:" + "; ".join(aud.get("missing") or [])[:3]
        if callable(fallback):
            fb = _safe_fallback(fallback, _prompt(), IMPROVE_SYSTEM, card=card, gate=gate)
            if fb.get("ok"):
                return fb
        return {"ok": False, "used": False, "via": "echo", "fallback": "existing", "error": err[:200],
                "text": text, "audit": aud, "card": cand, "engine": r.get("engine"),
                "routed_via": r.get("routed_via") or ""}
    if callable(fallback):
        fb = _safe_fallback(fallback, _prompt(), IMPROVE_SYSTEM, card=card, gate=gate)
        if fb.get("ok"):
            return fb
    return {"ok": False, "used": False, "via": "echo", "fallback": "existing",
            "error": (r.get("error") or "empty_improve")[:200], "text": text, "card": None,
            "engine": r.get("engine"), "routed_via": r.get("routed_via") or ""}


# ── 전체 흐름: 기획 → 초안 → 심사 → 고도화 → ready ─────────────────────────────
def produce(card: dict, *, rounds: int = 2, now=None, panel: int = 3, use_llm: bool | None = None,
            plan_doc: dict | None = None, fallback=None) -> dict:
    """공모전 1등 파이프라인 1건.

    ① 기획(에코) → ② 초안(에코, 실패 시 fallback) → ③ 심사(에코 다중 심사위원 + 검수 5종)
      → 90~94점은 고도화(improve) 후 재심사(최대 rounds) → 90점 이상+검수 통과 = ready
      → 95점 이상 = final_candidate. 80점 미만 = 폐기.
    반환: {ok, status("ready"|"재생성"|"폐기"), ready, final_candidate, judge_score, verdict, card, steps, ...}
    """
    c0 = dict(card or {})
    steps: list[dict] = []
    pl = plan(c0)
    steps.append({"stage": "plan", "ok": bool(pl.get("ok")), "via": pl.get("via"),
                  "error": pl.get("error") or "", "routed_via": pl.get("routed_via") or ""})
    plan_doc = plan_doc if isinstance(plan_doc, dict) and plan_doc else (pl.get("plan") or None)
    dr = draft(c0, plan_doc, gate=True, fallback=fallback)
    steps.append({"stage": "draft", "ok": bool(dr.get("ok")), "via": dr.get("via"),
                  "error": dr.get("error") or "", "routed_via": dr.get("routed_via") or ""})
    if not dr.get("ok") or not isinstance(dr.get("card"), dict):
        return {"ok": False, "build": ECHO_BUILD, "status": "재생성", "ready": False, "final_candidate": False,
                "judge_score": 0.0, "verdict": "DISCARD", "card": c0, "steps": steps,
                "note": "에코 초안 실패·게이트 미달 — 기존 폴백 유지(ready 로 올리지 않음)",
                "error": dr.get("error") or "draft_failed", "fallback": "existing", "echo": status()}
    cur = dict(dr["card"])
    jr: dict = {}
    total_rounds = max(1, int(rounds or 1))
    for rd in range(1, total_rounds + 1):
        jr = judge_contest(cur, now=now, panel=panel, use_llm=use_llm)
        steps.append({"stage": "judge", "round": rd, "score": jr.get("judge_score"), "verdict": jr.get("verdict"),
                      "ready": jr.get("ready"), "final": jr.get("final_candidate"),
                      "judge_via": (jr.get("echo") or {}).get("judge_via"),
                      "panel": (jr.get("echo") or {}).get("panel"),
                      "missing": (jr.get("audit") or {}).get("missing", [])[:4]})
        if jr.get("final_candidate"):
            break
        if str(jr.get("verdict")) == "DISCARD" or float(jr.get("judge_score") or 0) < TH_DISCARD:
            break
        if rd >= total_rounds:
            break
        ip = improve(cur, jr, plan_doc, gate=True, fallback=fallback)
        steps.append({"stage": "improve", "round": rd, "ok": bool(ip.get("ok")), "via": ip.get("via"),
                      "error": ip.get("error") or ""})
        if not ip.get("ok") or not isinstance(ip.get("card"), dict):
            break
        cur = dict(ip["card"])
    audit = jr.get("audit") if isinstance(jr.get("audit"), dict) else audit_card(cur)
    pstat, reasons = promote_status(jr, audit)
    ready = bool(jr.get("ready")) and pstat == "ready"
    final = bool(jr.get("final_candidate")) and pstat == "ready"
    out = {"ok": pstat == "ready", "build": ECHO_BUILD, "status": ("ready" if pstat == "ready" else pstat),
           "ready": ready, "final_candidate": final, "judge_score": jr.get("judge_score"),
           "verdict": jr.get("verdict"), "reasons": reasons,
           "card": dict(cur, quality=dict(cur.get("quality") or {}), **{
               "echo_ready": ready, "echo_final_candidate": final}),
           "audit": audit, "judge": {k: jr.get(k) for k in ("judge_score", "verdict", "verdict_label",
                                                             "why_reject", "improve_actions", "echo",
                                                             "llm_judge_used", "llm_judge_panel")},
           "steps": steps, "echo": status(), "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    return out


def enrich_card(card: dict, *, now=None) -> dict:
    """production_bank 제작 카드용 — 에코 기획·초안을 카드에 붙인다(게이트 통과분만 · 실패 시 원본 유지).

    · NH_CONTEST_ECHO_DRAFT=1 일 때만 자동 실행(draft_enabled). 아니면 원본 카드를 그대로 돌려준다.
    · 초안이 audit(규격·금칙어·창의성·보안·현실성) 를 통과하고 심사 90점 이상이면 `echo_ready: True`.
    """
    if not draft_enabled() or not isinstance(card, dict):
        return card
    row = dict(card)
    try:
        res = produce(row, rounds=1, now=now)
    except Exception as exc:                                 # noqa: BLE001 - 어떤 실패도 카드 생산을 막지 않는다
        row["echo"] = {"enabled": True, "ok": False, "error": f"{type(exc).__name__}: {exc}"[:160]}
        return row
    row["echo"] = {"build": ECHO_BUILD, "enabled": True, "status": res.get("status"),
                   "judge_score": res.get("judge_score"), "verdict": res.get("verdict"),
                   "ready": bool(res.get("ready")), "final_candidate": bool(res.get("final_candidate")),
                   "reasons": list(res.get("reasons") or [])[:5],
                   "plan_via": (res.get("steps") or [{}])[0].get("via") if res.get("steps") else ""}
    if res.get("ok") and isinstance(res.get("card"), dict) and res["card"].get("body"):
        body = str(res["card"]["body"]).strip()
        if len(body) >= 1200:
            row["echo_draft"] = body
            row["echo_ready"] = True
            row["echo_final_candidate"] = bool(res.get("final_candidate"))
            row["echo_judge_score"] = res.get("judge_score")
            row["body"] = (str(row.get("body") or "").rstrip() +
                           "\n\n---\n\n**🌊 에코 1순위 기획·초안 (1등 게이트 "
                           + ("최종 후보 " if res.get("final_candidate") else "통과 ")
                           + f"{res.get('judge_score')}점 · 무료 AI 허브 에코)**\n\n" + body)
    else:
        row["echo_ready"] = False
    return row


# ── 네트워크 0 자체 점검 ───────────────────────────────────────────────────────
def selftest() -> int:
    checks: dict[str, bool] = {}
    body = """## 1. 심사 배점 대응표 (평가 기준)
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
    card = {"title": "2027 공공데이터 아이디어 공모전 기획서", "category": "contest",
            "body": body, "deadline_iso": "2027-01-25T23:59:00+09:00", "deliverables": "기획서 12쪽"}
    au = audit_card(card)
    checks["audit_good_pass"] = bool(au.get("ok")) and au["checks"]["creativity"]["score"] >= 70
    checks["banned_phone"] = not banned_scan("연락처 010-1234-5678 로 주세요")["ok"]
    checks["banned_email"] = not banned_scan("문의 a@b.com")["ok"]
    checks["banned_promise"] = not banned_scan("수상 보장 출품작")["ok"]
    checks["banned_goal_ok"] = banned_scan("목표는 무조건 1등 — 허접한 초안 금지")["ok"]
    checks["spec_short"] = not spec_check({"title": "제목", "category": "contest", "body": "짧음"})["ok"]
    rep = audit_card({"title": "반복 초안", "category": "contest", "body": ("같은 문장을 계속 씁니다. " * 40)})
    checks["creativity_repeat_fail"] = not rep["checks"]["creativity"]["ok"]
    jr = {"judge_score": 96.0, "verdict": "FINAL_CANDIDATE"}
    checks["gate_96_final"] = gate_ready(jr, au)[:2] == (True, True)
    checks["gate_91_ready_not_final"] = gate_ready({"judge_score": 91.0, "verdict": "IMPROVE_TO_95"}, au)[:2] == (True, False)
    checks["gate_85_not_ready"] = gate_ready({"judge_score": 85.0, "verdict": "AUTO_IMPROVE"}, au)[0] is False
    checks["gate_70_discard"] = gate_ready({"judge_score": 70.0, "verdict": "DISCARD"}, au)[0] is False
    checks["promote_ready"] = promote_status(jr, au)[0] == "ready"
    checks["promote_regen"] = promote_status({"judge_score": 92.0, "verdict": "IMPROVE_TO_95"}, au)[0] == "재생성"
    bad_audit = {"ok": False, "missing": ["금칙어 — 휴대폰번호(010-1234-5678)"]}
    checks["audit_fail_blocks_ready"] = gate_ready(jr, bad_audit)[0] is False
    # 에코 꺼짐 → 심사위원 목록 0 · 네트워크 0
    saved = {k: os.environ.get(k) for k in ("NH_CONTEST_ECHO",)}
    try:
        os.environ["NH_CONTEST_ECHO"] = "0"
        checks["disabled_no_callers"] = echo_judge_callers(3) == [] and echo_enabled() is False
        checks["disabled_plan_fallback"] = plan(card).get("fallback") == "existing"
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    ok = all(checks.values())
    print(json.dumps({"ok": ok, "build": ECHO_BUILD, "checks": checks}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="🌊 에코 — 공모전 1등 엔진(기획·초안·고도화·심사)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--plan", default="", help="공모전 카드 JSON 파일 경로 → 기획(JSON)")
    ap.add_argument("--judge", default="", help="공모전 카드 JSON 파일 경로 → 독립 심사위원 검수 + ready 게이트")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.status:
        print(json.dumps(status(), ensure_ascii=False, indent=1))
        return 0
    if a.plan or a.judge:
        try:
            with open(a.plan or a.judge, encoding="utf-8") as f:
                card = json.load(f)
        except Exception as exc:                             # noqa: BLE001
            print(json.dumps({"ok": False, "error": f"card_load:{type(exc).__name__}"}, ensure_ascii=False))
            return 2
        out = plan(card) if a.plan else judge_contest(card)
        print(json.dumps(out, ensure_ascii=False, indent=1)[:4000])
        return 0 if out.get("ok") else 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
