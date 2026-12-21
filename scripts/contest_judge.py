#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""⚖️ 공모전 독립 심사위원 게이트 + 수상 가능성 점수화 (#51409 · 2026-12-19)

대표 지시 #51409 — "ChatGPT + Captain 공모전 공동제작 시스템"
  ① 다작 금지: 발견 → 공식 공고 검증 → 상금·경쟁도·마감·제작비 기반 **수상 가능성 점수화** → 상위 소수 집중 선정
  ② **독립 AI 심사위원 게이트** — 제작 AI 와 분리, "심사위원이라면 왜 떨어뜨릴까?" 관점
       100점 기준 · 90점 미만 자동 개선 · 80점 미만 폐기 · 95점 이상 최종 후보
  ③ dawn-contests · aurora_product_gate 와 연결 (추가형 — 기존 상태·승인 잠금 불변)

지키는 선
  · 판정만 한다 — 외부 제출·발송·게시·결제 0건. 제출 잠금(대표 승인 전 금지)은 그대로.
  · 네트워크 호출 없이도 동작한다(오프라인 루브릭). LLM 심사위원은 선택(llm 콜러블)으로만.
  · 점수는 확인된 값만 — 상금·마감·제작비가 없으면 0점 처리하고 추측으로 채우지 않는다.
"""
from __future__ import annotations

import math
import os
import re
from datetime import datetime, timedelta, timezone

CONTEST_JUDGE_BUILD = "2026-12-20-contest-judge-2"
KST = timezone(timedelta(hours=9))
# ② LLM 심사위원 활성 스위치 — "0"/"off" 면 오프라인 루브릭만(테스트·비상용).
JUDGE_LLM_ENV = "NH_CONTEST_JUDGE_LLM"

# 임계값 (지시 #51409)
TH_DISCARD = 80        # 80점 미만 → 폐기
TH_IMPROVE = 90        # 90점 미만 → 자동 개선
TH_FINAL = 95          # 95점 이상 → 최종 후보

VERDICTS = ("DISCARD", "AUTO_IMPROVE", "IMPROVE_TO_95", "FINAL_CANDIDATE")
VERDICT_LABELS = {
    "DISCARD": "폐기(80점 미만)",
    "AUTO_IMPROVE": "자동 개선(90점 미만)",
    "IMPROVE_TO_95": "보완 후 최종 후보(90~94점)",
    "FINAL_CANDIDATE": "최종 후보(95점 이상)",
}


def _now(now=None):
    return now or datetime.now(KST)


def _dt(v):
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return d
    except Exception:                                    # noqa: BLE001
        return None


def _num(v) -> float:
    try:
        return float(v or 0)
    except Exception:                                    # noqa: BLE001
        return 0.0


# ── ① 수상 가능성 점수화 (다작 금지 · 상위 소수 집중) ────────────────────────
def award_probability(item: dict, now=None) -> dict:
    """상금·경쟁도·마감·제작비·적합성으로 '수상 가능성' 0~100 점수(확인된 값만)."""
    it = item or {}
    now = _now(now)
    parts, why = {}, []

    # 상금(30) — 로그 스케일: 1만원 6 · 100만원 18 · 1억원 30
    prize = _num(it.get("prize_krw"))
    if prize > 0:
        p = max(0.0, min(30.0, 30.0 * math.log10(max(1.0, prize / 10000.0)) / 4.0))
        parts["prize"] = round(p, 1)
    else:
        parts["prize"] = 0.0
        why.append("상금 미확인")

    # 경쟁도(20) — 낮을수록 유리. 명시 필드가 있으면 그것을, 없으면 규모·상금으로 보수 추정.
    comp = str(it.get("competition") or it.get("competition_level") or "").strip().lower()
    if comp in ("low", "낮음"):
        parts["competition"] = 20.0
    elif comp in ("medium", "보통", "중간"):
        parts["competition"] = 12.0
    elif comp in ("high", "높음"):
        parts["competition"] = 4.0
    else:
        scope = str(it.get("scope") or "").lower()
        base = 14.0 if scope in ("domestic", "kr", "korea") else 8.0
        if prize >= 50_000_000:
            base -= 4.0                                  # 큰 상금 = 경쟁 치열(보수)
        parts["competition"] = round(max(0.0, base), 1)
        why.append("경쟁도 미확인(규모·상금으로 보수 추정)")

    # 마감 여유(20) — 남은 날. 지났으면 0.
    dl = _dt(it.get("deadline_iso") or it.get("deadline"))
    if dl is not None:
        days = (dl - now).total_seconds() / 86400.0
        if days < 0:
            parts["deadline"] = 0.0
            why.append("마감 지남")
        elif days >= 21:
            parts["deadline"] = 20.0
        elif days >= 14:
            parts["deadline"] = 15.0
        elif days >= 7:
            parts["deadline"] = 9.0
        else:
            parts["deadline"] = 3.0
    else:
        parts["deadline"] = 0.0
        why.append("마감일 미확인")

    # 제작비(15) — 참가비 0 + 제작비 저렴이 유리.
    fee = _num(it.get("fee_krw"))
    cost = _num(it.get("production_cost_krw") or it.get("cost_krw"))
    if fee <= 0 and cost <= 0:
        parts["cost"] = 15.0
    elif fee <= 0:
        parts["cost"] = 10.0 if cost <= 50000 else 5.0
    else:
        parts["cost"] = max(0.0, 6.0 - min(6.0, fee / 10000.0))
        why.append("참가비 있음(%s원)" % int(fee))

    # 적합성(15) — 공식 확인·권리·AI 허용·출품물 명시.
    fit = 0.0
    if it.get("deadline_confirmed") or it.get("verified"):
        fit += 5.0
    if it.get("rights_ok") is True:
        fit += 4.0
    ap = str(it.get("ai_policy") or "").lower()
    if any(k in ap for k in ("ai", "인공지능", "허용", "가능")) or not ap:
        fit += 3.0
    if it.get("deliverables"):
        fit += 3.0
    parts["fit"] = round(fit, 1)
    if len(parts) and fit < 8:
        why.append("적합성 확인 부족(요강·권리 확인 필요)")

    total = round(sum(parts.values()), 1)
    grade = "S" if total >= 80 else ("A" if total >= 65 else ("B" if total >= 50 else "C"))
    return {"ok": True, "score": total, "grade": grade, "parts": parts,
            "why": why[:5], "build": CONTEST_JUDGE_BUILD}


def select_focus(items: list, now=None, top_n: int = 3) -> dict:
    """다작 금지 — 수상 가능성 상위 소수만 집중 선정한다(나머지는 이번 회차 보류)."""
    now = _now(now)
    rows = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        if str(it.get("status") or "") not in ("ready_for_creation", "ready_for_submission",
                                                "completed_awaiting_approval"):
            continue
        dl = _dt(it.get("deadline_iso") or it.get("deadline"))
        if dl is not None and dl < now:
            continue
        sc = award_probability(it, now)
        rows.append({"id": it.get("id"), "title": str(it.get("title") or "")[:80],
                     "award_score": sc["score"], "grade": sc["grade"],
                     "deadline_iso": it.get("deadline_iso") or "",
                     "prize_krw": int(_num(it.get("prize_krw")))})
    rows.sort(key=lambda r: (-r["award_score"], str(r.get("deadline_iso") or "9")))
    selected = rows[:max(1, int(top_n))]
    chosen = {r["id"] for r in selected}
    for i, r in enumerate(selected, start=1):
        r["focus_rank"] = i
        r["selected"] = True
    for r in rows[len(selected):]:
        r["focus_rank"] = None
        r["selected"] = False
        r["deprioritized"] = True
    return {"ok": True, "top_n": int(top_n), "selected": selected,
            "deprioritized": rows[len(selected):], "total": len(rows),
            "rule": "다작 금지 — 수상 가능성 점수 상위 %d건만 이번 회차 집중 제작" % int(top_n),
            "build": CONTEST_JUDGE_BUILD}


# ── ② 독립 AI 심사위원 게이트 ────────────────────────────────────────────────
JUDGE_SYSTEM_PROMPT = (
    "You are an independent contest judge who did NOT write this entry. "
    "In one blunt list, explain why you would reject it: missing requirements, weak evidence, "
    "generic claims, rule violations. Then give a score 0-100. Be strict, not kind."
)


def judge_prompt(card: dict) -> str:
    c = card or {}
    return ("[심사위원 독립 검토 — 제작 AI 와 분리]\n제목: %s\n본문(앞부분):\n%s\n\n"
            "심사위원이라면 왜 떨어뜨릴까? 감점 사유를 먼저, 점수(0~100)를 마지막에."
            % (str(c.get("title") or "")[:200], str(c.get("body") or "")[:5000]))


def llm_judge_enabled() -> bool:
    """LLM 심사위원 호출 허용 여부 — 기본 켜짐, NH_CONTEST_JUDGE_LLM=0/off 면 끔(오프라인 루브릭만)."""
    return str(os.environ.get(JUDGE_LLM_ENV, "1")).strip().lower() not in ("0", "off", "false", "no")


_REJECT_LINE = re.compile(r"^\s*(?:[-*•]|\d+[.)])?\s*(?:REJECT|감점|사유|이유)\s*[:：-]\s*(.+)$", re.I | re.M)
JUDGE_SCHEMA = {"score": "0~100 숫자(마지막 숫자)", "reasons": ["떨어뜨릴 사유 한 줄"], "valid": "점수가 0~100이면 True"}


def parse_judge_response(text) -> dict:
    """LLM 심사위원 자유서술 응답 → 스키마 검증·구조화. 마지막 숫자(0~100)를 점수로 본다."""
    raw = str(text or "")
    nums = re.findall(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)(?![\d.])", raw)
    score = None
    for n in reversed(nums):
        try:
            v = float(n)
        except Exception:                                    # noqa: BLE001
            continue
        if 0.0 <= v <= 100.0:
            score = v
            break
    reasons = [str(x).strip()[:140] for x in _REJECT_LINE.findall(raw)][:6]
    if not reasons:
        reasons = [re.sub(r"^\s*[-*•\d.)]+\s*", "", ln).strip()[:140]
                   for ln in raw.splitlines() if len(ln.strip()) >= 8][:6]
    valid = score is not None
    return {"ok": valid, "valid": valid, "score": score, "reasons": reasons[:6], "raw_chars": len(raw)}


def default_judge_panel(*, producer_provider: str = "", panel: int = 3, max_tokens: int = 700) -> list:
    """무료 LLM 심사위원 n명 — 🌊 에코(FreeHub) 1순위 → 기존 무료 게이트웨이(factory_engines) 폴백.

    반환: callable 리스트 — 각 callable(prompt) -> str. 엔진 정보는 callable.engine 에 붙는다.
    에코 호출기 생성은 네트워크 0(실제 호출은 심사 때) · 에코가 꺼져 있거나 부족하면 기존 엔진으로 채운다.
    엔진이 없으면 빈 목록(오프라인 루브릭으로 계속).
    """
    out: list = []
    # 🌊 에코 1순위 — 공모전 기획·제작·심사 직결(#57133). 실패하면 아래 기존 패널로 폴백.
    try:
        import contest_echo as CE
        out = list(CE.echo_judge_callers(panel=panel, producer_provider=producer_provider, max_tokens=max_tokens) or [])
    except Exception:                                        # noqa: BLE001 - 에코 모듈 문제로 심사가 막히면 안 된다
        out = []
    if len(out) >= panel:
        return out[:panel]
    try:
        import factory_engines as FE
    except Exception:                                        # noqa: BLE001
        return out
    engines = FE.judge_panel_engines(max(0, panel - len(out)), exclude_providers=(producer_provider,) if producer_provider else ())
    for eng in engines:
        def _make(e=eng):
            def _call(prompt: str, _system: str = JUDGE_SYSTEM_PROMPT) -> str:
                text, err = FE._call(e, prompt, _system, max_tokens, retry=0)
                if err and not text:
                    raise RuntimeError(str(err)[:120])
                return str(text or "")
            _call.engine = {"key": e.get("key"), "provider": e.get("provider"), "model": e.get("model")}
            return _call
        out.append(_make())
    return out


def _consensus(scores: list) -> dict:
    try:
        import work_contract as WC
        return WC.multi_judge_consensus(scores)
    except Exception:                                        # noqa: BLE001 - 독립 실행용 폴백
        vals = [max(0.0, min(100.0, float(s))) for s in scores if isinstance(s, (int, float))]
        if not vals:
            return {"ok": False, "n": 0, "consensus": None, "scores": []}
        vals_s = sorted(vals)
        med = vals_s[len(vals_s) // 2] if len(vals_s) % 2 else (vals_s[len(vals_s) // 2 - 1] + vals_s[len(vals_s) // 2]) / 2
        kept = [v for v in vals if abs(v - med) <= 12.0] if len(vals) >= 3 else vals
        if len(kept) < 2:
            kept = vals
        return {"ok": True, "n": len(vals), "scores": vals, "consensus": round(sum(kept) / len(kept), 1),
                "median": round(med, 1)}


def _run_panel(card: dict, *, judges=None, llm=None, use_llm: bool = False, producer_provider: str = "",
               panel: int = 3) -> dict:
    """LLM 심사위원 실행 — callable 목록이 있으면 **병렬**로 돌리고, use_llm 이면 무료 게이트웨이 패널을 만든다.

    반환: {used, judges: [{engine, provider, score, reasons, valid}], scores, consensus} — 실패해도 예외 없음.
    """
    callers = []
    if isinstance(judges, (list, tuple)) and judges:
        callers = [j for j in judges if callable(j)]
    elif callable(llm):
        callers = [llm]
    elif use_llm:
        callers = default_judge_panel(producer_provider=producer_provider, panel=panel)
    if not callers:
        return {"used": False, "judges": [], "scores": [], "consensus": {"ok": False, "n": 0, "consensus": None}}
    prompt = judge_prompt(card)
    results = [None] * len(callers)

    def one(i: int, fn) -> None:
        try:
            raw = fn(prompt)
        except Exception as exc:                            # noqa: BLE001
            results[i] = {"engine": getattr(fn, "engine", None), "score": None, "reasons": [],
                          "valid": False, "error": type(exc).__name__}
            return
        if isinstance(raw, dict):                           # 이미 구조화된 응답(모의·내부 호출)
            sc = raw.get("score")
            try:
                sc = max(0.0, min(100.0, float(sc))) if sc is not None else None
            except Exception:                                # noqa: BLE001
                sc = None
            results[i] = {"engine": raw.get("engine") or getattr(fn, "engine", None), "score": sc,
                          "reasons": [str(r)[:140] for r in (raw.get("reasons") or [])][:6],
                          "valid": sc is not None, "text": str(raw.get("text") or "")[:400]}
            return
        pj = parse_judge_response(raw)
        results[i] = {"engine": getattr(fn, "engine", None), "score": pj["score"], "reasons": pj["reasons"],
                      "valid": pj["valid"], "text": str(raw or "")[:400]}

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=len(callers)) as ex:
        futs = [ex.submit(one, i, fn) for i, fn in enumerate(callers)]
        for f in futs:
            try:
                f.result(timeout=60)
            except Exception:                                # noqa: BLE001
                pass
    got = [r for r in results if isinstance(r, dict)]
    scores = [r["score"] for r in got if r.get("score") is not None]
    cons = _consensus(scores)
    return {"used": bool(got), "judges": got, "scores": scores, "consensus": cons,
            "valid_scores": len(scores), "panel": len(callers)}


def _reasons_to_actions(reasons: list) -> list:
    out = []
    for r in reasons or []:
        t = str(r)
        if "배점" in t or "심사 기준" in t or "배점표" in t:
            out.append("심사 배점표 항목을 본문 소제목·표로 1:1 대응시킨다")
        elif "요강" in t:
            out.append("요강(마감·자격·제출 형식) 대응 문단을 넣는다")
        elif "근거" in t or "수치" in t or "출처" in t:
            out.append("실제 수치·출처를 2개 이상 붙인다")
        elif "미사여구" in t or "상투" in t:
            out.append("추상 표현을 빼고 구체 사실로 바꾼다")
        elif "자리표시" in t or "placeholder" in t.lower():
            out.append("자리표시를 실제 내용으로 채운다")
        elif "분량" in t or "짧" in t or "글자" in t:
            out.append("분량을 1,200자 이상으로 보강한다")
        elif "개인정보" in t or "실명" in t or "금칙" in t:
            out.append("개인정보·금칙 표현을 지운다")
        else:
            out.append("지적된 부분만 고쳐 다시 심사한다: " + t[:60])
    # 중복 제거
    seen, uniq = set(), []
    for a in out:
        if a not in seen:
            seen.add(a)
            uniq.append(a)
    return uniq[:6]


def judge_review(card: dict, now=None, llm=None, *, judges=None, use_llm: bool = False,
                 producer_provider: str = "", panel: int = 3) -> dict:
    """독립 심사위원 게이트 — 루브릭(오프라인) + 독립 LLM 심사위원(병렬 Multi-Judge 합의).

    · llm=단일 callable(하위호환) · judges=[callable, ...](병렬) · use_llm=True → 무료 게이트웨이 panel(제작 AI 와 다른 계열 우선).
    · LLM 점수가 있으면 '합의 점수(평균·중앙값 + 이상치 완화)'로 상한을 건다 — 실패해도 루브릭 점수 유지.
    반환: judge_score(0~100) · verdict(DISCARD/AUTO_IMPROVE/IMPROVE_TO_95/FINAL_CANDIDATE)
          · why_reject(심사위원이라면 떨어뜨릴 이유) · improve_actions
    """
    c = dict(card or {})
    why, rubric = [], {}

    # 1) 기존 품질 채점(quality100) — 있으면 그대로 쓴다(새 기준을 지어내지 않는다)
    base = None
    try:
        import quality100 as Q100
        sc, miss = Q100.score100(c)
        base = float(sc)
        rubric["quality100"] = {"score": base, "missing": [str(m)[:120] for m in (miss or [])[:6]]}
        why += [str(m)[:140] for m in (miss or [])[:6]]
    except Exception:                                    # noqa: BLE001
        rubric["quality100"] = None

    # 2) 공모전 1등 프리미엄 게이트(premium_gate) — 미달이면 88점 상한
    try:
        import premium_gate as PG
        if PG.is_contest(c):
            pg = PG.check(c)
            rubric["premium_gate"] = {"ok": bool(pg.get("ok")), "missing": list(pg.get("missing") or [])[:6]}
            if not pg.get("ok"):
                why += [str(m)[:140] for m in (pg.get("missing") or [])[:6]]
                base = min(base if base is not None else 88.0, 88.0)
    except Exception:                                    # noqa: BLE001
        pass

    # 3) 상품화 게이트(aurora_product_gate) — REJECTED(개인정보·저작권·품질)면 79점 상한(폐기)
    try:
        import aurora_product_gate as AGATE
        it = AGATE.to_gate_item(c)
        g = AGATE.evaluate(it)
        rubric["product_gate"] = {"decision": g.get("decision"), "reasons": list(g.get("reasons") or [])[:4]}
        if g.get("decision") == "REJECTED":
            why += [str(r)[:140] for r in (g.get("reasons") or [])[:4]]
            base = min(base if base is not None else 79.0, 79.0)
    except Exception:                                    # noqa: BLE001
        pass

    if base is None:
        # 채점기가 없으면 보수적으로 본문 길이·근거만 본다(80 근처)
        body = str(c.get("body") or "")
        base = 60.0 + (10.0 if len(re.sub(r"\s+", "", body)) >= 1200 else 0.0) + \
            (10.0 if re.search(r"\d", body) else 0.0) + (10.0 if "http" in body else 0.0)
        rubric["fallback_rubric"] = round(base, 1)
        if base < 90:
            why.append("품질 채점기 없음 — 기본 루브릭으로만 평가")

    # 4) 독립 LLM 심사위원 (병렬 Multi-Judge 합의) — 실패하면 루브릭 점수 유지.
    llm_score = None
    panel_out = {"used": False, "judges": [], "scores": [], "consensus": {"ok": False, "n": 0, "consensus": None}}
    try:
        panel_out = _run_panel(c, judges=judges, llm=llm, use_llm=use_llm,
                               producer_provider=producer_provider, panel=panel)
    except Exception as e:                               # noqa: BLE001
        rubric["llm_judge"] = {"error": type(e).__name__}
    if panel_out.get("used"):
        cons = panel_out.get("consensus") or {}
        llm_score = cons.get("consensus")
        if llm_score is not None:
            base = min(base, float(llm_score))
        rubric["llm_judges"] = [{"engine": (j.get("engine") or {}).get("key") if isinstance(j.get("engine"), dict) else j.get("engine"),
                                 "score": j.get("score"), "valid": j.get("valid"), "reasons": j.get("reasons")[:3]}
                                for j in panel_out.get("judges") or []]
        rubric["llm_consensus"] = {k: cons.get(k) for k in ("n", "consensus", "mean", "median", "outliers", "outlier_dropped", "strict")}
        if llm_score is None:
            saw = [str(x)[:140] for j in panel_out.get("judges") or [] for x in (j.get("reasons") or [])]
            why += saw[:4]
        else:
            for j in panel_out.get("judges") or []:
                for x in (j.get("reasons") or [])[:2]:
                    why.append(str(x)[:140])

    score = round(max(0.0, min(100.0, base)), 1)
    if score < TH_DISCARD:
        verdict = "DISCARD"
    elif score < TH_IMPROVE:
        verdict = "AUTO_IMPROVE"
    elif score < TH_FINAL:
        verdict = "IMPROVE_TO_95"
    else:
        verdict = "FINAL_CANDIDATE"

    # 심사위원 관점 문장으로 정리
    seen, why2 = set(), []
    for w in why:
        s = "심사위원 관점: " + w if not str(w).startswith("심사위원") else str(w)
        if s not in seen:
            seen.add(s)
            why2.append(s)
    ret = {"ok": True, "build": CONTEST_JUDGE_BUILD, "independent": True,
            "judge_role": "독립 심사위원 — 제작 AI 와 분리('심사위원이라면 왜 떨어뜨릴까?')",
            "judge_score": score, "verdict": verdict, "verdict_label": VERDICT_LABELS[verdict],
            "thresholds": {"discard_lt": TH_DISCARD, "improve_lt": TH_IMPROVE, "final_gte": TH_FINAL},
            "why_reject": why2[:6], "improve_actions": _reasons_to_actions(why2),
            "rubric": rubric, "llm_judge_used": llm_score is not None,
            "llm_judge_panel": {"used": bool(panel_out.get("used")), "judges": int(panel_out.get("panel") or 0),
                                "valid_scores": int(panel_out.get("valid_scores") or 0),
                                "scores": list(panel_out.get("scores") or []),
                                "engines": [str((j.get("engine") or {}).get("key") if isinstance(j.get("engine"), dict) else (j.get("engine") or "")) for j in (panel_out.get("judges") or [])]},
            "llm_judge_prompt": JUDGE_SYSTEM_PROMPT[:80], "at": _now(now).isoformat(timespec="seconds")}
    # 🌊 에코 1등 게이트(#57133) — 창의성·규격·금칙어·보안·현실성 검수 + 90/95점 ready 게이트(추가형).
    #   판정(verdict)은 그대로 두고, 'ready'(90점 이상 + 검수 통과) · 'final_candidate'(95점 이상)를 따로 붙인다.
    try:
        import contest_echo as CE
        audit = CE.audit_card(c)
        ready, final, ready_why = CE.gate_ready(ret, audit)
        ret["audit"] = audit
        ret["ready"] = ready
        ret["final_candidate"] = final
        ret["ready_reasons"] = ready_why
    except Exception:                                    # noqa: BLE001 - 게이트 실패가 심사를 막지 않는다
        pass
    # 🧬 Captain AI ULTIMATE — Red Team(약점 공격) + Decision Auditor 기록 (추가형 · 비영속 기본)
    try:
        import ultimate_brain as UB
        rt = UB.red_team_card(c, context={"contest": True, "approval": c.get("approval_required") is True})
        ret["red_team"] = {"verdict": rt.get("verdict"), "score": rt.get("score"),
                           "rework_targets": rt.get("rework_targets"), "issues": rt.get("issues")[:6]}
        ret["ultimate_build"] = UB.UB_BUILD
        UB.audit_decision("contest_judge", inputs={"card_id": str(c.get("id") or "")[:64], "rubric": rubric.get("score")},
                          model=str((rubric.get("llm_consensus") or {}).get("strict") or "rubric+llm"),
                          score=score, expected={"verdict": verdict}, decision="verdict=" + verdict, persist=False)
    except Exception:                                    # noqa: BLE001 - Red Team 실패가 심사를 막지 않는다
        pass
    return ret


def _pre_score(card: dict, now=None) -> float:
    """후보 선별용 사전 점수 — 수상 가능성(award_probability) + 루브릭 미리보기(호출 0)."""
    c = card if isinstance(card, dict) else {}
    aw = award_probability(c, now)
    try:
        jr = judge_review(c, now=now, use_llm=False)       # 오프라인 루브릭만
        rb = float(jr.get("judge_score") or 0)
    except Exception:                                        # noqa: BLE001
        rb = 0.0
    return round(0.5 * float(aw.get("score") or 0) + 0.5 * rb, 1)


def judge_pipeline(candidates: list, *, now=None, judges=None, use_llm=None, producer_provider: str = "",
                   top_n: int = 3, panel: int = 3) -> dict:
    """② 무료 LLM 심사위원 파이프라인 — 후보 선별 → 무료 모델 병렬 심사 → 점수 합의
    → 80 미만 폐기 → 90 이상 개선 → 95 이상 최종 후보.

    · 전체 후보가 아니라 **상위 후보 선별분(top_n)** 만 LLM 을 부른다(무료키 낭비 방지).
    · use_llm=None → llm_judge_enabled()(기본 켜짐) 이고 judges/llm 이 없을 때만 무료 게이트웨이 패널을 만든다.
    """
    cards = [c for c in (candidates or []) if isinstance(c, dict)]
    scored = []
    for i, c in enumerate(cards):
        scored.append((_pre_score(c, now), i, c))
    scored.sort(key=lambda t: (-t[0], t[1]))
    selected = scored[:max(1, int(top_n))]
    skipped = scored[max(1, int(top_n)):]
    do_llm = (llm_judge_enabled() if use_llm is None else bool(use_llm))
    if not (judges or use_llm or do_llm):
        do_llm = False
    results = []
    counts = {"DISCARD": 0, "AUTO_IMPROVE": 0, "IMPROVE_TO_95": 0, "FINAL_CANDIDATE": 0}
    for pre, _i, c in selected:
        jr = judge_review(c, now=now, judges=judges, use_llm=do_llm, producer_provider=producer_provider, panel=panel)
        counts[jr["verdict"]] = counts.get(jr["verdict"], 0) + 1
        results.append({"id": c.get("id") or c.get("job_id") or "", "title": str(c.get("title") or "")[:80],
                        "pre_score": pre, "judge_score": jr["judge_score"], "verdict": jr["verdict"],
                        "verdict_label": jr["verdict_label"],
                        "ready": bool(jr.get("ready")), "final_candidate": bool(jr.get("final_candidate")),
                        "ready_reasons": list(jr.get("ready_reasons") or [])[:4],
                        "action": {"DISCARD": "폐기", "AUTO_IMPROVE": "자동 개선",
                                   "IMPROVE_TO_95": "개선(90~94)", "FINAL_CANDIDATE": "최종 후보"}[jr["verdict"]],
                        "why_reject": list(jr["why_reject"])[:4], "improve_actions": list(jr["improve_actions"])[:4],
                        "llm_judge_used": jr["llm_judge_used"], "llm_judge_panel": jr.get("llm_judge_panel")})
    return {"ok": True, "build": CONTEST_JUDGE_BUILD, "independent": True,
            "selected_count": len(selected), "skipped_count": len(skipped),
            "llm_used": bool(do_llm and (judges or use_llm)), "top_n": int(top_n),
            "thresholds": {"discard_lt": TH_DISCARD, "improve_lt": TH_IMPROVE, "final_gte": TH_FINAL},
            "counts": counts, "selected": results,
            "skipped": [{"id": c.get("id") or c.get("job_id") or "", "pre_score": pre} for pre, _i, c in skipped],
            "rule": ("후보 선별(상위 %d건만) → 무료 모델 병렬 심사 → 점수 합의 → 80 미만 폐기 → 90 미만 자동 개선 "
                     "→ 95 이상 최종 후보" % int(top_n)),
            "at": _now(now).isoformat(timespec="seconds")}


def judge_compact(jr: dict) -> dict:
    j = jr or {}
    return {"build": j.get("build"), "independent": True, "judge_score": j.get("judge_score"),
            "verdict": j.get("verdict"), "verdict_label": j.get("verdict_label"),
            "ready": bool(j.get("ready")), "final_candidate": bool(j.get("final_candidate")),
            "ready_reasons": list(j.get("ready_reasons") or [])[:4],
            "why_reject": list(j.get("why_reject") or [])[:4],
            "improve_actions": list(j.get("improve_actions") or [])[:4],
            "llm_judge_used": bool(j.get("llm_judge_used")),
            "llm_judge_panel": j.get("llm_judge_panel"),
            "thresholds": j.get("thresholds"), "at": j.get("at")}

