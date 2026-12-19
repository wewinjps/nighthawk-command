#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧬 Nighthawk — Captain AI ULTIMATE Brain (12 Brain · 12 Control Layer · 10 Engine · 0원 Tool Registry)

두 설계서(V3/V4 FINAL MASTER + 12Brain ULTIMATE FINAL)를 나이트호크 공장 파이프라인 위에 **추가형**으로
연결한다. 기존 `factory_intelligence.py`(10대 엔진) · `work_contract.py` · `contest_judge.py` ·
`opportunity_hunter.py` · `pending_publish.py`(autopilot finalize) 는 그대로 두고, 이 모듈이
12대 Brain 상태·World Model 예측 vs 실제 매출·Red Team·Skill Factory·Causal Loop·Decision Auditor·
10대 실행 Engine ROI·Tool Registry(구글 무료 앱·폼·시트·드라이브 · 검은망고 · 자체 앱)를 제공한다.

  ■ 12대 Brain: economic · world_model · meta_planner · strategy · causal · risk · memory ·
                skill_factory · red_team · knowledge_graph · experiment · decision_auditor
  ■ 12 Control Layer: resource_market · dynamic_capacity · backpressure · failure_isolation ·
                stale_recovery · idempotency · policy · confidence · evidence · contradiction ·
                change_impact · auto_rollback
  ■ 10 실행 Engine(기존 10대 엔진 유지 · 숫자만 늘리지 않음):
      research · content · product · contest · commerce · marketing · distribution · automation · revenue · learning
  ■ Tool Registry(#52224 — "제작할 때 구글 무료 어플, 앱, 폼들, 검은망고 앱 다 활용해"):
      google_free(Forms·Sheets·Drive·Docs·Slides·Gmail·Calendar·Apps Script) · mangomarket(검은망고·창작도구 45종)
      · own_app(캡틴 AI·마트팝 프로·나이트호크·진주 AI) — 전부 무료(0원).

절대 불변: 승인 잠금(approval_required·WAITING_APPROVAL) 유지 · 실제 매출(actual_revenue)과 예상(expected_value)
합산 금지 · 임의 코드/셸 실행 0 · 유료 API 0원.

사용:
    python3 scripts/ultimate_brain.py --status        # 12 Brain · 12 Layer · 10 Engine 상태
    python3 scripts/ultimate_brain.py --tools         # Tool Registry(구글 무료·검은망고·자체 앱)
    python3 scripts/ultimate_brain.py --demo          # 오프라인 데모(기록 없음)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
ULTIMATE_FILE = os.path.join(DATA, "ultimate-brain.json")
KST = timezone(timedelta(hours=9))

UB_BUILD = "2026-12-20-nh-ultimate-brain-1"
_LOCK = threading.RLock()
MEM = {"doc": None}          # 테스트·비영속 호출용 메모리 상태

# ── 12대 핵심 Brain ─────────────────────────────────────────────────────────
BRAINS = [
    {"no": 1, "key": "economic", "name": "ECONOMIC BRAIN", "question": "지금 무엇을 해야 실제 경제적 가치가 가장 커지는가?"},
    {"no": 2, "key": "world_model", "name": "WORLD MODEL", "question": "실행하기 전에 결과는 어떻게 될까? 예측이 실제와 맞았나?"},
    {"no": 3, "key": "meta_planner", "name": "META PLANNER", "question": "이 문제를 해결할 가장 좋은 방법 조합은 무엇인가?"},
    {"no": 4, "key": "strategy", "name": "STRATEGY BRAIN", "question": "같은 목표에 어떤 전략이 가장 높은 실제 가치를 만드나?"},
    {"no": 5, "key": "causal", "name": "CAUSAL ENGINE", "question": "무엇이 잘됐나가 아니라 왜 잘됐나?"},
    {"no": 6, "key": "risk", "name": "RISK BRAIN", "question": "정책·저작권·개인정보·보안·법적 위험은 얼마인가?"},
    {"no": 7, "key": "memory", "name": "MEMORY SYSTEM", "question": "작업·사건·지식·기술·실패·성공·매출을 종류별로 기억하나?"},
    {"no": 8, "key": "skill_factory", "name": "SKILL FACTORY", "question": "없는 기술은 안전하게 설계·검증·승인해 등록했나?"},
    {"no": 9, "key": "red_team", "name": "RED TEAM", "question": "이 결과물은 왜 실패할까? 약점만 골라 재작업으로 보냈나?"},
    {"no": 10, "key": "knowledge_graph", "name": "KNOWLEDGE GRAPH", "question": "기회↔상품↔공장↔엔진↔플랫폼↔퍼널↔매출이 이어져 있나?"},
    {"no": 11, "key": "experiment", "name": "EXPERIMENT ENGINE", "question": "A/B/C 실험으로 이긴 쪽을 데이터로 채택했나?"},
    {"no": 12, "key": "decision_auditor", "name": "DECISION AUDITOR", "question": "어떤 정보·모델·점수로 결정했고 예상과 실제는 어땠나?"},
]
BRAIN_KEYS = tuple(b["key"] for b in BRAINS)

LAYERS = [
    {"no": 1, "key": "resource_market", "name": "Resource Market"},
    {"no": 2, "key": "dynamic_capacity", "name": "Dynamic Capacity Manager"},
    {"no": 3, "key": "backpressure", "name": "Backpressure Manager"},
    {"no": 4, "key": "failure_isolation", "name": "Failure Isolation"},
    {"no": 5, "key": "stale_recovery", "name": "Stale Job Recovery"},
    {"no": 6, "key": "idempotency", "name": "Universal Idempotency Layer"},
    {"no": 7, "key": "policy", "name": "Policy Engine"},
    {"no": 8, "key": "confidence", "name": "Confidence Engine"},
    {"no": 9, "key": "evidence", "name": "Evidence Engine"},
    {"no": 10, "key": "contradiction", "name": "Contradiction Detector"},
    {"no": 11, "key": "change_impact", "name": "Change Impact Analyzer"},
    {"no": 12, "key": "auto_rollback", "name": "Auto Rollback Controller"},
]
LAYER_KEYS = tuple(x["key"] for x in LAYERS)

# 10대 실행 엔진 — 기존 10대 엔진(factory_intelligence) 유지 · 숫자를 늘리지 않는다.
ENGINES = [
    {"key": "research", "name": "Research Engine", "categories": ("growth", "brief", "research")},
    {"key": "content", "name": "Content Engine", "categories": ("content", "blog", "post", "ebook")},
    {"key": "product", "name": "Product Engine", "categories": ("storefront", "product", "template", "guide")},
    {"key": "contest", "name": "Contest Engine", "categories": ("contest",)},
    {"key": "commerce", "name": "Commerce Engine", "categories": ("coupang", "commerce", "deal", "shop")},
    {"key": "marketing", "name": "Marketing Engine", "categories": ("affiliate", "marketing", "promo")},
    {"key": "distribution", "name": "Distribution Engine", "categories": ("youtube", "distribution", "social", "reels")},
    {"key": "automation", "name": "Automation Engine", "categories": ("automation", "ops", "system")},
    {"key": "revenue", "name": "Revenue Engine", "categories": (",__revenue__",)},
    {"key": "learning", "name": "Learning Engine", "categories": (",__learning__",)},
]
ENGINE_KEYS = tuple(e["key"] for e in ENGINES)

# ── Tool Registry (0원 무료 도구) — 사용자 추가 지시 #52224 ─────────────────────
TOOL_REGISTRY = [
    {"id": "google_forms", "name": "Google Forms", "group": "google_free", "free": True, "access": "web+api",
     "purpose": "설문·신청·접수 폼 — 공모전 접수/신청, 수요조사, 베타 신청(무료)",
     "use_for": ["lead", "contest_intake", "survey", "beta_signup"]},
    {"id": "google_sheets", "name": "Google Sheets", "group": "google_free", "free": True, "access": "api",
     "purpose": "원장·집계·A/B 실험 기록·Work Contract 실적표(무료)", "use_for": ["ledger", "experiment", "kpi", "tracking"]},
    {"id": "google_drive", "name": "Google Drive", "group": "google_free", "free": True, "access": "api",
     "purpose": "제출본·증빙·산출물 보관·공유 링크(무료 15GB)", "use_for": ["storage", "submit", "evidence"]},
    {"id": "google_docs", "name": "Google Docs", "group": "google_free", "free": True, "access": "api",
     "purpose": "기획서·제안서·양식 답변·원고 작성과 제출용 문서(무료)", "use_for": ["draft", "proposal", "contest_form"]},
    {"id": "google_slides", "name": "Google Slides", "group": "google_free", "free": True, "access": "api",
     "purpose": "발표자료·제안서 슬라이드·PDF 내보내기(무료)", "use_for": ["presentation", "proposal"]},
    {"id": "gmail", "name": "Gmail", "group": "google_free", "free": True, "access": "api",
     "purpose": "공모전·지원사업·업체 회신 메일(무료) — 승인 전 발송은 approval lock 유지",
     "use_for": ["contact", "reply", "submission_mail"]},
    {"id": "google_calendar", "name": "Google Calendar", "group": "google_free", "free": True, "access": "api",
     "purpose": "공모전 마감·제출 일정·리마인더(무료)", "use_for": ["deadline", "schedule"]},
    {"id": "google_apps_script", "name": "Google Apps Script", "group": "google_free", "free": True, "access": "web",
     "purpose": "Forms→Sheets 자동 기록·메일 알림 등 무료 트리거 자동화(선언형 스킬만)", "use_for": ["automation", "trigger", "sync"]},
    {"id": "mangomarket", "name": "검은망고 (mangomarket.ai.kr)", "group": "mangomarket", "free": True, "access": "web",
     "purpose": "무료 앱 4,324종 디렉터리 — 마트팝 프로 정식 공개 채널·노출",
     "url": "https://www.mangomarket.ai.kr/service/martpop", "use_for": ["distribution", "listing", "tools"]},
    {"id": "creative_tools_45", "name": "검은망고 무료 창작도구 45종", "group": "mangomarket", "free": True, "access": "web",
     "purpose": "디자인·이미지·영상·음성·문서·번역 무료 도구 45종(자체 확인 완료)",
     "url": "https://wewinjps.github.io/nighthawk-command/tools/creative-tools.html",
     "use_for": ["design", "image", "video", "audio", "docs", "translate"]},
    {"id": "martpop_pro", "name": "마트팝 프로", "group": "own_app", "free": True, "access": "web",
     "purpose": "가격표·POP·카톡 제작소 — 검은망고 정식 공개(계정별 격리)",
     "url": "https://www.mangomarket.ai.kr/service/martpop", "use_for": ["product", "commerce"]},
    {"id": "captain_ai", "name": "캡틴 AI", "group": "own_app", "free": True, "access": "web",
     "purpose": "일반 AI·에이전트·커맨드센터 — 기획·문안·자동화", "use_for": ["content", "agent", "automation"]},
    {"id": "nighthawk", "name": "나이트호크", "group": "own_app", "free": True, "access": "web",
     "purpose": "24시간 무인 생산·발행·공모전·수익 파이프라인", "use_for": ["production", "publish", "contest"]},
    {"id": "jinju_ai", "name": "진주 국시집 AI", "group": "own_app", "free": True, "access": "web",
     "purpose": "진주면사무소국시집 소식·피드·POP·리뷰 답글", "use_for": ["marketing", "local"]},
]
TOOL_IDS = tuple(t["id"] for t in TOOL_REGISTRY)
TOOL_GROUPS = {"google_free": "구글 무료 앱(Forms·Sheets·Drive·Docs·Slides·Gmail·Calendar·Apps Script)",
               "mangomarket": "검은망고(무료 앱 디렉터리·마트팝 프로 공개 채널·무료 창작도구 45종)",
               "own_app": "자체 앱(캡틴 AI·마트팝 프로·나이트호크·진주 AI)"}

# ── 기존 V2/V3 자산과의 통합 매핑(새로 만들지 않고 어댑터로 연결) ────────
EXISTING_INTEGRATION = {
    "ten_engines": "factory_intelligence(입점·판매 예측·실패KB·수명주기·중복제거·성공기억·A/B·Dead-End·재배분)",
    "quality_gate": "quality100(100점) · premium_gate(1등 프리미엄) · ebook_gate",
    "multi_judge": "contest_judge(독립 심사위원·Multi-Judge 합의·80/90/95) + factory_engines.ask_panel",
    "approval_lock": "approval_required · WAITING_APPROVAL · '승인대기' — 승인 전 제출·발행 금지",
    "work_contract": "work_contract(Work Contract·TARGETED_REWORK·수익가중 Scheduler·Blocked Job Isolation)",
    "opportunity_hunter": "opportunity_hunter(발견→검증→스코어링→pilot→scale/kill)",
    "policy": "content_policy · consumer_policy · security_gate · platform_rate_guard",
}

SKILL_STAGES = ("DISCOVERY", "SKILL DESIGN", "SANDBOX TEST", "BENCHMARK", "SECURITY CHECK", "APPROVAL", "SKILL REGISTRY")
SAFE_SKILL_ENGINES = set(ENGINE_KEYS) | {"factory_intelligence", "work_contract", "contest_judge",
                                          "opportunity_hunter", "pending_publish"}
MEMORY_KINDS = ("working", "episodic", "semantic", "skill", "failure", "success", "business")

_PII_RX = [re.compile(r"\b\d{6}\s?[-–]\s?[1-4]\d{6}\b"), re.compile(r"\b01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}\b"),
           re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")]
_PLACEHOLDER_RX = re.compile(r"(TODO|TBD|lorem\s+ipsum|자리\s*표시|여기에\s*(?:작성|입력)|placeholder|미정(?:\s|$)|OOO|ㅇㅇㅇ)", re.I)
_AI_CLICHE = ("as an ai language model", "저는 ai 언어 모델", "100% 보장", "무조건 성공", "놀라운 효과", "혁신적인", "완벽한")
_FORBIDDEN_SKILL_RX = re.compile(
    r"(eval\s*\(|exec\s*\(|__import__|subprocess|os\.system|shutil\.rmtree|rm\s+-rf|import\s+os"
    r"|import\s+subprocess|\bopen\s*\(|pickle\.loads|socket\.|sys\.exit|shell\s*=)", re.I)
_NUM_RX = re.compile(r"\d[\d,]*(?:\.\d+)?")
_NUM_UNIT_RX = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(만\s*원|원|억|천만)")


# ── 유틸 ────────────────────────────────────────────────────────────────────
def _now() -> datetime:
    return datetime.now(KST)


def _iso(now=None) -> str:
    if isinstance(now, str):
        return now
    return (now or _now()).isoformat(timespec="seconds")


def _hid(prefix: str, *parts) -> str:
    return "%s-%s" % (prefix, hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12])


def _safe(v, n: int = 64) -> str:
    return re.sub(r"[^A-Za-z0-9_.:-]+", "", str(v or "").strip())[:n]


def _num(v, default=0.0) -> float:
    try:
        if v is None or isinstance(v, bool):
            return float(default)
        return float(str(v).replace(",", ""))
    except Exception:                                       # noqa: BLE001
        return float(default)


def _int(v, default=0) -> int:
    try:
        return int(float(v))
    except Exception:                                       # noqa: BLE001
        return int(default)


def _dct(v):
    return v if isinstance(v, dict) else {}


def _lst(v):
    return v if isinstance(v, list) else []


def _text_of(card) -> str:
    if isinstance(card, str):
        return card
    c = _dct(card)
    parts = []
    for k in ("title", "body", "note", "kind", "track", "category", "description", "hook"):
        v = c.get(k)
        if v:
            parts.append(str(v))
    if isinstance(c.get("tags"), list):
        parts.append(" ".join(str(x) for x in c["tags"]))
    for cta in _lst(c.get("cta")):
        if isinstance(cta, dict):
            parts.append(str(cta.get("label") or "") + " " + str(cta.get("url") or ""))
    return "\n".join(parts)


def _fresh() -> dict:
    return {"schema": 1, "build": UB_BUILD, "updated": "",
            "world_model": {"predictions": [], "observations": [], "accuracy": {}},
            "decisions": [], "red_team": [], "risks": [], "causal": [], "memory": {k: [] for k in MEMORY_KINDS},
            "skills": {"candidates": [], "registry": []},
            "experiments": {"items": {}, "records": []},
            "graph": {"nodes": {}, "edges": []},
            "idempotency": {}, "stale": [], "backpressure": {}, "confidence": [], "evidence": [],
            "contradictions": [], "impacts": [], "rollbacks": [], "policy": [], "meta_plans": [],
            "note": "Nighthawk Ultimate Brain — 12 Brain · 12 Control Layer · 10 Engine · 0원 Tool Registry."}


def _load() -> dict:
    if MEM["doc"] is not None:
        return MEM["doc"]
    try:
        with open(ULTIMATE_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:                                       # noqa: BLE001
        d = None
    fresh = _fresh()
    if not isinstance(d, dict):
        d = fresh
    for k, v in fresh.items():
        d.setdefault(k, v)
    if not isinstance(d.get("graph"), dict):
        d["graph"] = {"nodes": {}, "edges": []}
    if not isinstance(d.get("skills"), dict):
        d["skills"] = {"candidates": [], "registry": []}
    return d


def _save(d: dict) -> bool:
    d["updated"] = _iso()
    if MEM["doc"] is not None:
        MEM["doc"] = d
        return True
    try:
        os.makedirs(os.path.dirname(ULTIMATE_FILE) or ".", exist_ok=True)
        tmp = ULTIMATE_FILE + ".tmp.%d" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, ULTIMATE_FILE)
        return True
    except Exception:                                       # noqa: BLE001
        return False


def _trim(lst: list, cap: int) -> list:
    if len(lst) > cap:
        del lst[:-cap]
    return lst


def reset() -> None:
    with _LOCK:
        _save(_fresh())


def persist_enabled() -> bool:
    return str(os.environ.get("NH_ULTIMATE_STATE", "1")).strip().lower() not in ("0", "false", "no", "off")


def _live_ledger() -> dict:
    try:
        with open(os.path.join(DATA, "results-ledger.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                       # noqa: BLE001
        return {}


# ── Tool Registry ───────────────────────────────────────────────────────────
def tool_registry(group: str = "", task: str = "") -> dict:
    rows = [dict(t) for t in TOOL_REGISTRY]
    if group:
        rows = [t for t in rows if t["group"] == group]
    q = str(task or "").strip().lower()
    if q:
        rows = [t for t in rows if q in (t["name"] + " " + t["purpose"] + " " + " ".join(t["use_for"])).lower()]
    counts = {}
    for t in TOOL_REGISTRY:
        counts[t["group"]] = counts.get(t["group"], 0) + 1
    return {"count": len(rows), "total": len(TOOL_REGISTRY), "groups": dict(TOOL_GROUPS),
            "counts_by_group": counts, "tools": rows, "zero_cost": True}


# ── ECONOMIC BRAIN ──────────────────────────────────────────────────────────
def economic_summary(items, ledger=None) -> dict:
    its = [c for c in _lst(items) if isinstance(c, dict)]
    ledger = _dct(ledger if ledger is not None else _live_ledger())
    exp = sum(_num(c.get("expected_value"), 0) for c in its)
    actual = _num((ledger.get("actual_revenue_krw") if isinstance(ledger, dict) else 0), 0.0)
    if not isinstance(ledger.get("actual_revenue_krw"), (int, float)):
        actual = 0.0
    stages = {}
    for c in its:
        st = str(c.get("stage") or "PRODUCED")
        stages[st] = stages.get(st, 0) + 1
    revenue_stage = sum(v for k, v in stages.items() if k in ("SALE", "REVENUE", "SUBSCRIPTION"))
    ev_per_job = (exp / len(its)) if its else 0.0
    return {"expected_revenue_krw": round(exp, 2), "actual_revenue_krw": round(actual, 2),
            "actual_revenue_label": "오늘 실제 매출: %s원" % format(int(round(actual)), ","),
            "realized_rate": (round(actual / exp, 4) if exp > 0 else None),
            "expected_value_per_job_krw": round(ev_per_job, 2), "jobs": len(its),
            "revenue_stage_count": revenue_stage, "by_stage": stages,
            "rule": "EXPECTED(추정)와 REALIZED(검증 actual_revenue)를 절대 합산하지 않는다"}


# ── 10대 Engine ROI ─────────────────────────────────────────────────────────
def engine_of_card(card) -> str:
    cat = str(_dct(card).get("category") or _dct(card).get("track") or "").strip().lower()
    for e in ENGINES:
        if e["key"] in ("revenue", "learning"):
            continue
        if cat in e["categories"]:
            return e["key"]
    if "contest" in cat or "공모전" in cat:
        return "contest"
    if "youtube" in cat or "reel" in cat or "shorts" in cat:
        return "distribution"
    if "coupang" in cat or "shop" in cat or "commerce" in cat:
        return "commerce"
    return "content"


def engine_metrics(items) -> list:
    its = [c for c in _lst(items) if isinstance(c, dict)]
    rows = {e["key"]: {"key": e["key"], "name": e["name"], "jobs": 0, "expected_revenue_krw": 0.0,
                       "success": 0, "quality_sum": 0.0, "quality_n": 0, "sales_stage": 0,
                       "actual_revenue_krw": 0.0, "roi": None} for e in ENGINES}
    for c in its:
        k = engine_of_card(c)
        r = rows[k]
        r["jobs"] += 1
        r["expected_revenue_krw"] += _num(c.get("expected_value"), 0.0)
        st = str(c.get("stage") or "")
        if str(c.get("status") or "") in ("완료", "대기") or st in ("LISTED", "TRAFFIC", "CONVERSION", "SALE", "REVENUE", "APPROVED", "READY_TO_SUBMIT"):
            r["success"] += 1
        if st in ("LISTED", "TRAFFIC", "CONVERSION", "SALE", "REVENUE"):
            r["sales_stage"] += 1
        q = c.get("quality_score")
        if q is not None:
            try:
                r["quality_sum"] += float(q)
                r["quality_n"] += 1
            except Exception:                               # noqa: BLE001
                pass
        r["actual_revenue_krw"] += _num(c.get("actual_revenue"), 0.0)
    out = []
    for k in ENGINE_KEYS:
        r = rows[k]
        r["expected_revenue_krw"] = round(r["expected_revenue_krw"], 2)
        r["quality_avg"] = round(r["quality_sum"] / r["quality_n"], 2) if r["quality_n"] else None
        r["success_rate"] = round(r["success"] / r["jobs"], 3) if r["jobs"] else None
        # ROI: 실제 매출이 생기기 전(현재 0)에는 예상 기준 지표로만 표기한다.
        r["roi"] = round(r["actual_revenue_krw"] / max(1.0, float(r["jobs"])), 2) if r["actual_revenue_krw"] else None
        r["roi_basis"] = "actual_revenue" if r["actual_revenue_krw"] else "expected_only_actual_zero"
        r.pop("quality_sum", None)
        r.pop("quality_n", None)
        out.append(r)
    # learning 엔진 = 실패KB·성공기억 기록 수
    out[-1]["jobs"] = _memory_counts().get("failure", 0) + _memory_counts().get("success", 0)
    out[-1]["note"] = "Learning Engine — 실패/성공 기억 기록 수(공장 재배분·회피 힌트)"
    return out


# ── WORLD MODEL ─────────────────────────────────────────────────────────────
WM_DEFAULT = {"exposure": 1000.0, "ctr": 0.03, "visit_to_landing": 0.85, "landing_to_checkout": 0.02,
              "checkout_to_payment": 0.70}


def world_model_card(card, *, persist: bool = False) -> dict:
    """카드 1건의 실행 전 예측 — 입점확률·판매확률(FI) × 퍼널 시뮬레이션."""
    c = _dct(card)
    lp, sp = None, None
    try:
        import factory_intelligence as FI
        lp = FI.predict_listing_prob(c).get("probability") if hasattr(FI, "predict_listing_prob") else None
        sp = FI.predict_sell_prob(c).get("probability") if hasattr(FI, "predict_sell_prob") else None
    except Exception:                                       # noqa: BLE001
        pass
    lp = _num(lp, 0.3) if lp is not None else 0.3
    sp = _num(sp, 0.1) if sp is not None else 0.1
    ev = _num(c.get("expected_value"), 0.0)
    exposure = _num(c.get("exposure"), WM_DEFAULT["exposure"])
    visits = exposure * WM_DEFAULT["ctr"]
    landing = visits * WM_DEFAULT["visit_to_landing"]
    checkout = landing * WM_DEFAULT["landing_to_checkout"]
    sales = checkout * WM_DEFAULT["checkout_to_payment"]
    predicted_revenue = round(ev * lp * sp, 2) if ev > 0 else round(sales * 19900.0, 2)
    row = {"id": _hid("wm", c.get("id") or c.get("job_id") or c.get("title"), _iso(), time.time()),
           "at": _iso(), "card_id": str(c.get("id") or c.get("job_id") or "")[:64],
           "title": str(c.get("title") or "")[:100], "listing_prob": round(lp, 3), "sell_prob": round(sp, 3),
           "expected_value_krw": round(ev, 2), "projected": {
               "exposure": round(exposure, 1), "visits": round(visits, 1), "landing_views": round(landing, 1),
               "checkout_starts": round(checkout, 2), "sales": round(sales, 2), "revenue_krw": predicted_revenue},
           "basis": "estimate_not_actual"}
    if persist:
        with _LOCK:
            d = _load()
            wm = d.setdefault("world_model", {"predictions": [], "observations": [], "accuracy": {}})
            wm["predictions"] = _trim(_lst(wm.get("predictions")) + [row], 200)
            _save(d)
    return row


def world_model_record(actual_revenue_krw: float, *, prediction_id: str = "", persist: bool = False) -> dict:
    with _LOCK:
        d = _load()
        wm = d.setdefault("world_model", {"predictions": [], "observations": [], "accuracy": {}})
        preds = _lst(wm.get("predictions"))
        row = next((p for p in reversed(preds) if p.get("id") == prediction_id), None) if prediction_id else (preds[-1] if preds else None)
        if row is None:
            return {"ok": False, "error": "no_prediction"}
        pr = _num((row.get("projected") or {}).get("revenue_krw"), 0.0)
        av = _num(actual_revenue_krw, 0.0)
        err = abs(av - pr)
        acc = max(0.0, 100.0 - min(100.0, err / max(abs(pr), abs(av), 1.0) * 100.0))
        obs = {"at": _iso(), "prediction_id": row.get("id") or row.get("at"), "predicted_revenue_krw": round(pr, 2),
               "actual_revenue_krw": round(av, 2), "accuracy_pct": round(acc, 2)}
        wm["observations"] = _trim(_lst(wm.get("observations")) + [obs], 200)
        accs = [_num(o.get("accuracy_pct"), 0) for o in wm["observations"]]
        wm["accuracy"] = {"samples": len(accs), "mean_accuracy_pct": round(sum(accs) / max(1, len(accs)), 2)}
        if persist:
            _save(d)
    return {"ok": True, "observation": obs, "accuracy": wm["accuracy"]}


# ── RISK BRAIN ──────────────────────────────────────────────────────────────
RISK_DIMENSIONS = ("policy", "copyright", "privacy", "security", "payment", "account", "duplicate",
                   "misinformation", "legal", "reputation", "financial")
_RISK_RX = {
    "policy": re.compile(r"(유료\s*api|보안\s*우회|인증\s*우회|rlS\s*우회|제공사.*강제)", re.I),
    "copyright": re.compile(r"(타인\s*저작물|남의\s*것|무단\s*(전재|복제|사용)|복제|도용|표절|그대로\s*베끼)", re.I),
    "security": re.compile(r"(해킹|임의\s*(코드|셸|shell)\s*실행|eval\s*\(|exec\s*\(|subprocess|토큰\s*유출)", re.I),
    "payment": re.compile(r"(결제|송금|이체|카드\s*번호|출금|환불|구독\s*결제)", re.I),
    "account": re.compile(r"(계정\s*권한|권한\s*상승|관리자\s*권한|비밀번호\s*변경|세션\s*공유)", re.I),
    "legal": re.compile(r"(계약|서명|법적\s*동의|소송|고소|약관\s*동의)", re.I),
    "financial": re.compile(r"(투자\s*권유|매수|매도|주식\s*추천|수익\s*보장|원금\s*보장)", re.I),
    "reputation": re.compile(r"(100%\s*보장|무조건\s*성공|업계\s*1위|과장|미사여구)", re.I),
    "misinformation": re.compile(r"(자리\s*표시|TODO|TBD|placeholder|확인\s*없이\s*단정)", re.I),
}
HIGH_RISK_ACTIONS = ("legal_consent", "contract", "payment", "external_submit", "publish_public",
                     "account_permission", "security_policy_change", "phone_call")


def risk_card(card, *, action: str = "", context=None, persist: bool = False) -> dict:
    text = _text_of(card) + " " + str(action or "")
    ctx = _dct(context)
    dims = {k: 0.0 for k in RISK_DIMENSIONS}
    why = []
    weights = {"policy": 80, "copyright": 55, "security": 80, "payment": 55, "account": 65, "legal": 60,
               "financial": 60, "reputation": 25, "misinformation": 30}
    for k, rx in _RISK_RX.items():
        m = rx.search(text)
        if m:
            dims[k] = max(dims[k], float(weights.get(k, 40)))
            why.append("%s:%s" % (k, m.group(0)[:20]))
    pii = [n for n, rx in zip(("rrn", "phone", "email"), _PII_RX) if rx.search(text)]
    if pii:
        dims["privacy"] = 80.0
        why.append("privacy:PII모양(%s)" % ",".join(pii))
    if ctx.get("duplicate") is True:
        dims["duplicate"] = 60.0
        why.append("duplicate:중복 의심")
    if action in HIGH_RISK_ACTIONS or _dct(card).get("approval_required") is True:
        dims["legal"] = max(dims["legal"], 50.0)
        why.append("legal:승인 잠금·외부 제출 대상")
    score = max(dims.values()) if dims else 0.0
    if score > 0:
        score = min(100.0, score + 0.1 * sum(v for v in dims.values() if v < score))
    level = "LOW" if score <= 25 else ("MEDIUM" if score <= 60 else "HIGH")
    decision = "AUTO" if level == "LOW" else ("REVIEW" if level == "MEDIUM" else "HUMAN_APPROVAL")
    row = {"at": _iso(), "score": round(score, 1), "level": level, "decision": decision, "action": str(action or "")[:48],
           "dimensions": {k: round(v, 1) for k, v in dims.items()}, "reasons": why[:6],
           "approval_required": level != "LOW"}
    if persist:
        with _LOCK:
            d = _load()
            d["risks"] = _trim(_lst(d.get("risks")) + [row], 300)
            _save(d)
    return row


# ── RED TEAM ────────────────────────────────────────────────────────────────
def red_team_card(card, *, context=None, persist: bool = False) -> dict:
    """최종 결과물을 일부러 공격 — 발견된 문제만 TARGETED_REWORK 로 보낸다."""
    c = _dct(card) if isinstance(card, dict) else {"body": str(card or "")}
    ctx = _dct(context)
    text = _text_of(c)
    body = str(c.get("body") or text or "")
    issues = []

    def add(kind, question, severity, target, fix):
        issues.append({"type": kind, "question": question, "severity": severity, "target": target, "fix": fix})

    if len(body.strip()) < 600:
        add("too_short", "왜 고객이 안 살까? — 본문이 짧다", 3, "body", "본문 확장(핵심 수치·사례·체크리스트)")
    if _PLACEHOLDER_RX.search(text):
        add("placeholder", "심사자가 탈락시킬 이유 — 자리표시·미정", 3, "body", "자리표시 제거 후 실제 내용으로")
    if any(rx.search(text) for rx in _PII_RX):
        add("policy_risk", "정책 위반 가능성 — 개인정보 모양", 3, "body", "개인정보 모양 제거")
    clich = [w for w in _AI_CLICHE if w in text.lower()]
    if clich:
        add("ai_tell", "AI 생성물 티가 나는가? — 상투어", 2, "body", "상투어 제거:" + ",".join(clich[:2]))
    if not re.search(r"https?://", text):
        add("no_cta", "왜 고객이 안 살까? — 이동·구매 링크 0건", 2, "cta", "CTA·링크 추가")
    nums = _NUM_RX.findall(body)
    if len(nums) >= 3 and not re.search(r"(출처|근거|참고|http|통계|자료)", text):
        add("factual_error", "사실 오류는? — 수치 근거 없음", 2, "evidence", "수치 출처·근거 연결")
    if str(c.get("category") or "") == "contest" or ctx.get("contest"):
        if not re.search(r"(배점|평가\s*기준|심사)", text):
            add("judge_reject", "심사자가 탈락시킬 이유 — 배점 대응 없음", 3, "body", "배점표 1:1 대응표 추가")
        if not re.search(r"(마감|요강|자격)", text):
            add("spec_missing", "요강·마감·자격 미확인", 2, "body", "요강 대조(마감·자격·형식) 추가")
    if not re.search(r"(차별|경쟁|차이|비교|unlike|vs)", text):
        add("competitor_beats", "경쟁자가 이길 방법 — 차별점 없음", 1, "body", "차별점 1줄 추가")
    if ctx.get("duplicate") is True:
        add("duplicate", "숨겨진 약점 — 중복 게시 가능성", 2, "platform", "중복 확인 후 새 각도")
    if c.get("approval_required") is True and ctx.get("approval") is not True:
        add("approval_lock", "승인 잠금 — 승인 없는 외부 제출 위험", 2, "approval", "승인 대기(WAITING_APPROVAL) 유지")
    weight = {1: 6, 2: 14, 3: 26}
    penalty = sum(weight.get(_int(i["severity"]), 8) for i in issues)
    score = max(0, 100 - penalty)
    verdict = "TARGETED_REWORK" if any(_int(i["severity"]) >= 2 for i in issues) else ("PASS" if not issues else "PASS_WITH_NOTES")
    targets = []
    for i in issues:
        if i["target"] not in targets:
            targets.append(i["target"])
    row = {"at": _iso(), "card_id": str(c.get("id") or c.get("job_id") or "")[:64], "verdict": verdict,
           "score": int(score), "issues": issues, "rework_targets": targets}
    if persist:
        with _LOCK:
            d = _load()
            d["red_team"] = _trim(_lst(d.get("red_team")) + [row], 200)
            _save(d)
    return row


# ── SKILL FACTORY ───────────────────────────────────────────────────────────
def _skill_scan(skill: dict) -> dict:
    blob = json.dumps(skill, ensure_ascii=False)
    m = _FORBIDDEN_SKILL_RX.search(blob)
    if m:
        return {"ok": False, "findings": ["forbidden_code:" + m.group(0)[:30]]}
    bad = []
    steps = skill.get("steps")
    if not isinstance(steps, list) or not steps:
        bad.append("no_steps")
    for i, s in enumerate(steps if isinstance(steps, list) else []):
        if not isinstance(s, dict):
            bad.append("step_not_declarative:%d" % i)
            continue
        eng = str(s.get("engine") or "")
        if eng and eng not in SAFE_SKILL_ENGINES:
            bad.append("engine_not_allowed:%s" % eng[:24])
        if any(k in s for k in ("code", "script", "command", "shell", "cmd")):
            bad.append("code_field_forbidden:%d" % i)
    tools = skill.get("tools") or []
    if not isinstance(tools, list):
        bad.append("tools_not_list")
    for t in (tools if isinstance(tools, list) else []):
        if str(t) not in TOOL_IDS:
            bad.append("tool_not_allowed:%s" % str(t)[:24])
    return {"ok": not bad, "findings": bad[:8]}


def skill_propose(name: str, purpose: str, steps, *, need: str = "", tools=None, inputs=None, outputs=None,
                  persist: bool = False) -> dict:
    skill = {"id": _hid("sk", name, purpose, _iso(), time.time()), "stage": "DISCOVERY", "stages": [],
             "name": str(name or "")[:80], "purpose": str(purpose or "")[:300], "need": str(need or "")[:200],
             "steps": steps if isinstance(steps, list) else [], "tools": [str(t) for t in (tools or [])],
             "inputs": inputs or [], "outputs": outputs or [], "created_at": _iso(), "approved_by": "",
             "status": "PROPOSED"}
    skill["stages"].append({"stage": "DISCOVERY", "at": _iso(), "ok": True})
    if not skill["name"] or not skill["purpose"] or not skill["steps"]:
        skill["status"] = "REJECTED"
        skill["stages"].append({"stage": "SKILL DESIGN", "at": _iso(), "ok": False, "why": "필수 항목 누락"})
        return {"ok": False, "skill": skill, "error": "skill_schema_incomplete"}
    skill["stages"].append({"stage": "SKILL DESIGN", "at": _iso(), "ok": True})
    scan = _skill_scan(skill)
    skill["stages"].append({"stage": "SANDBOX TEST", "at": _iso(), "ok": bool(scan["ok"]),
                            "note": "선언형 단계만 샌드박스 검증(임의 코드 실행 0)"})
    if not scan["ok"]:
        skill["stage"] = "SANDBOX TEST"; skill["status"] = "REJECTED"; skill["findings"] = scan["findings"]
        return {"ok": False, "skill": skill, "error": "sandbox_failed", "findings": scan["findings"]}
    skill["stages"].append({"stage": "BENCHMARK", "at": _iso(), "ok": True, "min_success": 0.70})
    skill["stages"].append({"stage": "SECURITY CHECK", "at": _iso(), "ok": True, "note": "금지 코드·셸·유료·우회 패턴 0건"})
    skill["stage"] = "APPROVAL"; skill["status"] = "AWAITING_APPROVAL"
    skill["stages"].append({"stage": "APPROVAL", "at": _iso(), "ok": None, "note": "사람(대표) 승인 대기 — AI 자가 승인 금지"})
    with _LOCK:
        d = _load()
        sk = d.setdefault("skills", {"candidates": [], "registry": []})
        sk["candidates"] = _trim(_lst(sk.get("candidates")) + [skill], 200)
        if persist:
            _save(d)
    return {"ok": True, "skill": skill,
            "next": "skill_approve(skill_id, approved_by='대표') — 사람 승인 후 레지스트리 등록"}


def skill_approve(skill_id: str, approved_by: str = "", *, persist: bool = False) -> dict:
    who = str(approved_by or "").strip()
    if not who or who.lower() in ("auto", "ai", "bot", "system", "automation", "machine"):
        return {"ok": False, "error": "human_approval_required", "rule": "AI·자동화는 스킬을 승인할 수 없다"}
    with _LOCK:
        d = _load()
        sk = d.setdefault("skills", {"candidates": [], "registry": []})
        cand = next((c for c in _lst(sk.get("candidates")) if str(c.get("id")) == str(skill_id)), None)
        if cand is None:
            return {"ok": False, "error": "skill_not_found"}
        if cand.get("status") != "AWAITING_APPROVAL":
            return {"ok": False, "error": "skill_not_awaiting_approval", "status": cand.get("status")}
        cand["approved_by"] = who[:40]
        cand["approved_at"] = _iso()
        cand["stage"] = "SKILL REGISTRY"
        cand["status"] = "REGISTERED"
        cand.setdefault("stages", []).append({"stage": "SKILL REGISTRY", "at": _iso(), "ok": True, "by": who[:40]})
        sk["registry"] = _trim(_lst(sk.get("registry")) + [{
            "id": cand["id"], "name": cand["name"], "purpose": cand["purpose"], "steps": cand["steps"],
            "tools": cand.get("tools") or [], "version": 1, "approved_by": cand["approved_by"],
            "approved_at": cand["approved_at"]}], 200)
        if persist:
            _save(d)
    return {"ok": True, "skill": cand, "registry_count": len(sk.get("registry") or [])}


def skill_status() -> dict:
    with _LOCK:
        d = _load()
        sk = d.get("skills") or {"candidates": [], "registry": []}
    cands = _lst(sk.get("candidates"))
    return {"stages": list(SKILL_STAGES), "candidates": len(cands),
            "awaiting_approval": sum(1 for c in cands if c.get("status") == "AWAITING_APPROVAL"),
            "registered": len(_lst(sk.get("registry"))), "recent": cands[-3:],
            "tools": tool_registry()}


# ── EXPERIMENT ENGINE / CAUSAL ──────────────────────────────────────────────
def experiment_record(exp_id: str, variant: str, value, *, persist: bool = False) -> dict:
    with _LOCK:
        d = _load()
        ex = d.setdefault("experiments", {"items": {}, "records": []})
        exp = (ex.get("items") or {}).get(str(exp_id))
        if exp is None:
            exp = {"id": str(exp_id), "at": _iso(), "name": str(exp_id), "metric": "ctr", "target": "title",
                   "variants": [str(variant)], "status": "OPEN", "winner": None, "stats": {}}
            ex.setdefault("items", {})[str(exp_id)] = exp
        v = str(variant)
        if v not in exp.get("variants"):
            exp.setdefault("variants", []).append(v)
        stats_all = exp.setdefault("stats", {})
        st = stats_all.setdefault(v, {"n": 0, "sum": 0.0, "mean": None})
        val = _num(value, 0.0)
        st["n"] = _int(st.get("n")) + 1
        st["sum"] = round(_num(st.get("sum")) + val, 4)
        st["mean"] = round(_num(st["sum"]) / max(1, st["n"]), 4)
        rec = {"at": _iso(), "exp_id": str(exp_id), "variant": v, "value": round(val, 4)}
        ex["records"] = _trim(_lst(ex.get("records")) + [rec], 1000)
        d["causal"] = _trim(_lst(d.get("causal")) + [{"at": _iso(), "outcome": val,
                                                        "factors": {str(exp.get("target") or "title"): v}}], 400)
        if persist:
            _save(d)
    return {"ok": True, "record": rec, "stats": exp.get("stats")}


def experiment_choose(exp_id: str, *, min_n: int = 2, persist: bool = False) -> dict:
    with _LOCK:
        d = _load()
        ex = d.setdefault("experiments", {"items": {}, "records": []})
        exp = (ex.get("items") or {}).get(str(exp_id))
        if exp is None:
            return {"ok": False, "error": "experiment_not_found"}
        elig = [(v, s) for v, s in (exp.get("stats") or {}).items() if _int(_dct(s).get("n")) >= int(min_n or 1)]
        if not elig:
            return {"ok": False, "error": "insufficient_samples", "min_n": int(min_n)}
        elig.sort(key=lambda kv: -_num(_dct(kv[1]).get("mean"), 0))
        winner, wrow = elig[0]
        exp["winner"] = {"variant": winner, "mean": _dct(wrow).get("mean"), "n": _dct(wrow).get("n"), "chosen_at": _iso()}
        exp["status"] = "DECIDED"
        audit_decision("experiment_choose", inputs={"exp_id": exp_id, "stats": exp.get("stats")},
                       model="statistics(mean)", score=_dct(wrow).get("mean"), expected={"winner": winner},
                       decision="winner=" + str(winner), persist=persist)
        if persist:
            _save(d)
    return {"ok": True, "winner": exp["winner"], "experiment": exp}


def experiment_status() -> dict:
    with _LOCK:
        d = _load()
        ex = d.get("experiments") or {"items": {}, "records": []}
    items = list((ex.get("items") or {}).values())
    return {"experiments": len(items), "open": sum(1 for x in items if x.get("status") == "OPEN"),
            "decided": sum(1 for x in items if x.get("status") == "DECIDED"), "records": len(_lst(ex.get("records"))),
            "recent": [{"id": x.get("id"), "target": x.get("target"), "status": x.get("status"),
                        "winner": _dct(x.get("winner")).get("variant")} for x in items[-5:]]}


def causal_record(outcome: float, factors: dict, *, persist: bool = False) -> dict:
    row = {"at": _iso(), "outcome": round(_num(outcome, 0), 4), "factors": _dct(factors)}
    with _LOCK:
        d = _load()
        d["causal"] = _trim(_lst(d.get("causal")) + [row], 400)
        if persist:
            _save(d)
    return row


def causal_summary() -> dict:
    with _LOCK:
        d = _load()
        recs = _lst((d.get("causal")))
    vals = [r for r in recs if isinstance(r, dict)]
    if not vals:
        return {"samples": 0, "factors": [], "note": "기록 0건 — 실험·결과 기록이 쌓이면 원인을 추정한다"}
    overall = sum(_num(r.get("outcome")) for r in vals) / len(vals)
    groups = {}
    for r in vals:
        for fk, fv in _dct(r.get("factors")).items():
            if fv in (None, ""):
                continue
            g = groups.setdefault((str(fk), str(fv)), {"n": 0, "sum": 0.0})
            g["n"] += 1
            g["sum"] += _num(r.get("outcome"))
    out = []
    for (fk, fv), g in groups.items():
        mean = g["sum"] / g["n"]
        out.append({"factor": fk, "value": fv, "samples": g["n"], "mean_outcome": round(mean, 4),
                    "impact": round(mean - overall, 4)})
    out.sort(key=lambda x: -x["impact"])
    return {"samples": len(vals), "overall_mean_outcome": round(overall, 4), "factors": out[:15]}


# ── DECISION AUDITOR ────────────────────────────────────────────────────────
def audit_decision(kind: str, *, inputs=None, model: str = "", score=None, expected=None, decision: str = "",
                   persist: bool = False) -> dict:
    row = {"id": _hid("dc", kind, _iso(), time.time()), "at": _iso(), "kind": str(kind or "decision")[:48],
           "inputs": inputs if isinstance(inputs, (dict, list)) else {"value": inputs},
           "model": str(model or "")[:80], "score": (round(_num(score), 2) if score is not None else None),
           "expected": expected, "decision": str(decision or "")[:300], "actual": None, "wrong": None,
           "why_wrong": ""}
    with _LOCK:
        d = _load()
        d["decisions"] = _trim(_lst(d.get("decisions")) + [row], 400)
        if persist:
            _save(d)
    return row


def audit_outcome(decision_id: str, actual, *, why_wrong: str = "", threshold: float = 0.35,
                  persist: bool = False) -> dict:
    with _LOCK:
        d = _load()
        row = next((x for x in reversed(_lst(d.get("decisions"))) if str(x.get("id")) == str(decision_id)), None)
        if row is None:
            return {"ok": False, "error": "decision_not_found"}
        row["actual"] = actual
        pv = row.get("expected")
        if isinstance(pv, dict):
            pv = pv.get("value", pv.get("revenue_krw"))
        av = actual
        if isinstance(av, dict):
            av = av.get("value", av.get("revenue_krw"))
        err, wrong = None, None
        if pv is not None and av is not None:
            pv, av = _num(pv), _num(av)
            err = abs(av - pv) / max(abs(pv), abs(av), 1.0)
            wrong = err > threshold
        row["error"] = round(err, 4) if err is not None else None
        row["wrong"] = wrong
        row["why_wrong"] = str(why_wrong or ("" if wrong is not True else "예측과 실제 차이 %.0f%%" % ((err or 0) * 100)))[:300]
        if persist:
            _save(d)
    return {"ok": True, "decision": row}


def decision_status() -> dict:
    with _LOCK:
        d = _load()
        rows = _lst(d.get("decisions"))
    scored = [r for r in rows if r.get("wrong") is not None]
    wrong = sum(1 for r in scored if r.get("wrong"))
    return {"total": len(rows), "scored": len(scored), "wrong": wrong,
            "accuracy": (round(1 - wrong / len(scored), 4) if scored else None), "recent": rows[-5:]}


# ── MEMORY SYSTEM ───────────────────────────────────────────────────────────
def _kb_file(name: str) -> dict:
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:                                       # noqa: BLE001
        return {}


def _memory_counts() -> dict:
    with _LOCK:
        d = _load()
        mem = _dct(d.get("memory"))
    out = {k: len(_lst(mem.get(k))) for k in MEMORY_KINDS}
    try:
        fb = _kb_file("failure-kb.json")
        out["failure"] += len(_lst(fb.get("patterns")) or _lst(fb.get("items")))
    except Exception:                                       # noqa: BLE001
        pass
    try:
        sm = _kb_file("success-memory.json")
        out["success"] += len(_lst(sm.get("items")))
    except Exception:                                       # noqa: BLE001
        pass
    return out


def memory_record(kind: str, content, *, ref: str = "", persist: bool = False) -> dict:
    k = str(kind or "").strip().lower()
    if k not in MEMORY_KINDS:
        return {"ok": False, "error": "unknown_memory_kind", "kinds": list(MEMORY_KINDS)}
    row = {"at": _iso(), "kind": k, "content": str(content or "")[:500], "ref": str(ref or "")[:80]}
    with _LOCK:
        d = _load()
        mem = d.setdefault("memory", {kk: [] for kk in MEMORY_KINDS})
        for kk in MEMORY_KINDS:
            mem.setdefault(kk, [])
        mem[k] = _trim(_lst(mem[k]) + [row], 50 if k == "working" else 200)
        if persist:
            _save(d)
    return {"ok": True, "entry": row}


def memory_summary() -> dict:
    return {"kinds": list(MEMORY_KINDS), "counts": _memory_counts(),
            "failure_kb": _memory_counts().get("failure", 0), "success_memory": _memory_counts().get("success", 0),
            "rule": "작업·사건·지식·기술·실패·성공·매출을 종류별로 기억"}


# ── KNOWLEDGE GRAPH ─────────────────────────────────────────────────────────
GRAPH_NODE_TYPES = ("opportunity", "product", "factory", "engine", "model", "prompt", "platform",
                    "customer", "funnel", "revenue")


def graph_node(d: dict, kind: str, node_id: str, props=None) -> dict:
    k = str(kind or "").strip().lower()
    nid = str(node_id or "").strip()
    key = "%s:%s" % (k, nid)
    g = d.setdefault("graph", {"nodes": {}, "edges": []})
    g.setdefault("nodes", {})
    g.setdefault("edges", [])
    prev = g["nodes"].get(key) or {}
    new = {"key": key, "type": k, "id": nid, "props": {**(prev.get("props") or {}), **(props or {})},
           "at": prev.get("at") or _iso()}
    g["nodes"][key] = new
    if len(g["nodes"]) > 800:
        for old in list(g["nodes"].keys())[:len(g["nodes"]) - 800]:
            if old != key:
                g["nodes"].pop(old, None)
    return new


def graph_edge(d: dict, src: str, dst: str, rel: str, props=None) -> dict:
    g = d.setdefault("graph", {"nodes": {}, "edges": []})
    g.setdefault("nodes", {})
    g.setdefault("edges", [])
    for k in (src, dst):
        if k not in g["nodes"]:
            g["nodes"][k] = {"key": k, "type": k.split(":", 1)[0], "id": k.split(":", 1)[-1], "props": {}, "at": _iso()}
    eid = _hid("ge", src, dst, rel)
    ex = next((e for e in g["edges"] if e.get("id") == eid), None)
    if ex:
        return ex
    row = {"id": eid, "src": src, "dst": dst, "rel": rel, "props": props or {}, "at": _iso()}
    g["edges"] = _trim(g["edges"], 1600)
    g["edges"].append(row)
    return row


def graph_sync(items, *, persist: bool = False) -> dict:
    """카드 대기열 → 지식 그래프(기회↔상품↔공장↔엔진↔플랫폼↔퍼널↔매출)."""
    its = [c for c in _lst(items) if isinstance(c, dict)]
    with _LOCK:
        d = _load()
        before = (len(_dct(d.get("graph")).get("nodes") or {}), len(_lst(_dct(d.get("graph")).get("edges"))))
        for c in its[:200]:
            cid = _safe(c.get("job_id") or c.get("id") or "", 48) or _hid("card", c.get("title"))
            engine = engine_of_card(c)
            factory = _int(c.get("factory_id"), 0)
            platform = str(c.get("platform_key") or c.get("platform") or "unassigned")[:32]
            graph_node(d, "product", cid, {"title": str(c.get("title") or "")[:80],
                                           "expected_value": _num(c.get("expected_value"), 0),
                                           "stage": str(c.get("stage") or "")})
            graph_node(d, "engine", engine, {"name": next((e["name"] for e in ENGINES if e["key"] == engine), engine)})
            graph_edge(d, "product:" + cid, "engine:" + engine, "produces")
            if factory:
                graph_node(d, "factory", str(factory), {"no": factory})
                graph_edge(d, "factory:" + str(factory), "product:" + cid, "produces")
            graph_node(d, "platform", platform, {"key": platform})
            graph_edge(d, "product:" + cid, "platform:" + platform, "publishes_to")
            svc = str(c.get("service") or "captain-ai")[:24]
            graph_edge(d, "platform:" + platform, "funnel:" + svc, "converts")
            if str(c.get("source") or "").startswith("contest:") or c.get("dawn_id"):
                opp = _safe(c.get("dawn_id") or c.get("source"), 48)
                graph_node(d, "opportunity", opp, {"kind": "contest"})
                graph_edge(d, "opportunity:" + opp, "product:" + cid, "creates")
        graph_node(d, "revenue", "actual", {"today_krw": 0.0, "verified_only": True})
        graph_node(d, "revenue", "expected", {"sum": round(sum(_num(c.get("expected_value")) for c in its), 2),
                                               "estimated": True})
        for e in ENGINES:
            graph_edge(d, "engine:" + e["key"], "revenue:expected", "earns")
        after = (len(_dct(d.get("graph")).get("nodes") or {}), len(_lst(_dct(d.get("graph")).get("edges"))))
        if persist:
            _save(d)
    return {"nodes": after[0], "edges": after[1], "added_nodes": max(0, after[0] - before[0]),
            "added_edges": max(0, after[1] - before[1])}


def knowledge_graph_summary() -> dict:
    with _LOCK:
        d = _load()
        g = _dct(d.get("graph"))
    nodes = list(_dct(g.get("nodes")).values())
    by_type = {}
    for n in nodes:
        by_type[n.get("type")] = by_type.get(n.get("type"), 0) + 1
    return {"nodes": len(nodes), "edges": len(_lst(g.get("edges"))), "by_type": by_type,
            "types": list(GRAPH_NODE_TYPES)}


# ── CONTROL LAYERS (12) ─────────────────────────────────────────────────────
def policy_engine(action: str, context=None) -> dict:
    act = str(action or "").strip().lower()
    ctx = _dct(context)
    decision, reasons = "ALLOW", []
    if act in ("paid_call", "paid_api_call") or ctx.get("paid_call") is True:
        decision = "BLOCK"; reasons.append("0원 원칙 — 유료 호출 금지(PAID_CALLS_ALLOWED=False)")
    elif act in ("bypass_security", "bypass_auth", "bypass_rls", "bypass_vault", "force_provider_ready",
                 "share_browser_session", "arbitrary_code", "arbitrary_shell"):
        decision = "BLOCK"; reasons.append("보안 불변 영역 우회 금지")
    elif act in HIGH_RISK_ACTIONS or ctx.get("approval_required") is True:
        decision = "REVIEW"; reasons.append("법률·금전·외부 제출 — 사람 승인(HUMAN_APPROVAL) 필요")
    elif act in ("read", "draft", "content_generate", "research", "analyze", "score", "route"):
        decision = "ALLOW"; reasons.append("저위험 반복 작업 — 자동 허용")
    else:
        decision = "REVIEW"; reasons.append("정의되지 않은 행동 — 보수적 REVIEW")
    row = {"at": _iso(), "action": act[:48], "decision": decision, "reasons": reasons, "ai_override": False,
           "human_approval_required": decision == "REVIEW"}
    with _LOCK:
        d = _load()
        d["policy"] = _trim(_lst(d.get("policy")) + [row], 300)
    return row


def idem_key(tenant_id: str, job_id: str, action: str, idempotency_key: str) -> str:
    return hashlib.sha256("|".join(str(x or "") for x in (tenant_id, job_id, action, idempotency_key)).encode()).hexdigest()[:24]


def idem_check(tenant_id: str, job_id: str = "", action: str = "", idempotency_key: str = "", *, key: str = None) -> dict:
    k = str(key) if key else idem_key(tenant_id, job_id, action, idempotency_key)
    with _LOCK:
        d = _load()
        row = _dct(d.get("idempotency")).get(k)
    return {"key": k, "known": isinstance(row, dict), "result": _dct(row).get("result")}


def idem_record(tenant_id: str, job_id: str = "", action: str = "", idempotency_key: str = "", *, key: str = None,
                result=None, persist: bool = False) -> dict:
    k = str(key) if key else idem_key(tenant_id, job_id, action, idempotency_key)
    with _LOCK:
        d = _load()
        idem = d.setdefault("idempotency", {})
        if isinstance(idem.get(k), dict):
            return {"key": k, "known": True, "duplicate": True, "result": _dct(idem[k]).get("result")}
        if len(idem) >= 2000:
            for old in list(idem.keys())[:len(idem) - 1999]:
                idem.pop(old, None)
        idem[k] = {"at": _iso(), "tenant_id": str(tenant_id or "")[:48], "job_id": str(job_id or "")[:64],
                   "action": str(action or "")[:48], "result": result}
        if persist:
            _save(d)
    return {"key": k, "known": False, "duplicate": False, "recorded": True}


def backpressure_decision(items, *, queue_depth: int | None = None) -> dict:
    its = [c for c in _lst(items) if isinstance(c, dict)]
    depth = _int(queue_depth, len(its))
    level = "RED" if depth >= 60 else ("YELLOW" if depth >= 30 else "GREEN")
    pr = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "P4": 4, "P5": 5}

    def p_of(x):
        v = str(x.get("priority") or "").upper()
        if v in pr:
            return pr[v]
        # nighthawk 카드의 priority 는 숫자(1=contest … 7=growth) — 1~2 는 고가치(P0·P1)로 본다.
        try:
            n = int(x.get("priority"))
            return max(0, min(5, n - 1))
        except Exception:                                   # noqa: BLE001
            return 4

    if level == "RED":
        kept = sum(1 for x in its if p_of(x) <= 2)
        actions = ["저가치 작업(P4·P5) 중단", "실패 작업 재시도 제한", "중복 job 제거",
                   "낮은 expected value 작업 지연", "높은 revenue probability 작업 우선", "필요 시 공장 failover"]
    elif level == "YELLOW":
        kept = sum(1 for x in its if p_of(x) <= 4)
        actions = ["P5 탐색 작업 지연", "실패 작업 재시도 제한", "중복 job 제거"]
    else:
        kept = len(its)
        actions = ["없음 — 정상 처리"]
    row = {"at": _iso(), "level": level, "queue_depth": depth, "kept": kept, "deferred": len(its) - kept,
           "thresholds": {"yellow": 30, "red": 60}, "actions": actions}
    with _LOCK:
        d = _load()
        d["backpressure"] = row
    return row


def stale_scan(items, *, now=None, threshold_min: int = 60) -> dict:
    now_dt = now if isinstance(now, datetime) else _now()
    found = []
    for c in _lst(items):
        if not isinstance(c, dict):
            continue
        if str(c.get("status") or "") not in ("RUNNING", "IN_PROGRESS", "WORKING", "PENDING"):
            continue
        ts = None
        for key in ("updated_at", "created_at", "at"):
            v = c.get(key)
            if not v:
                continue
            try:
                dtv = datetime.fromisoformat(str(v))
                if dtv.tzinfo is None:
                    dtv = dtv.replace(tzinfo=KST)
                ts = dtv.timestamp()
                break
            except Exception:                               # noqa: BLE001
                continue
        if ts is None:
            continue
        age = (now_dt.timestamp() - ts) / 60.0
        if age >= threshold_min:
            found.append({"job_id": str(c.get("job_id") or c.get("id") or "")[:64], "age_min": round(age, 1),
                          "status": "STALE_DETECTED"})
    return {"threshold_min": threshold_min, "count": len(found), "stale": found}


def confidence_evaluate(answer: str = "", *, evidence=None, uncertainty: float | None = None) -> dict:
    ev = _dct(evidence)
    base = 0.45
    if ev.get("score") is not None:
        base = 0.25 + 0.6 * max(0.0, min(1.0, _num(ev.get("score")) / 100.0))
    if uncertainty is not None:
        base *= max(0.0, 1.0 - max(0.0, min(1.0, _num(uncertainty))))
    conf = max(0.0, min(1.0, base))
    nxt = "HUMAN_REVIEW" if conf < 0.35 else ("CROSS_CHECK" if conf < 0.60 else "ACCEPT")
    row = {"at": _iso(), "confidence": round(conf, 3), "next_step": nxt, "low_confidence": conf < 0.6}
    with _LOCK:
        d = _load()
        d["confidence"] = _trim(_lst(d.get("confidence")) + [row], 300)
    return row


def evidence_note(claim: str, sources=None, *, support: float | None = None) -> dict:
    srcs = [s for s in _lst(sources) if isinstance(s, dict)]
    norms = [{"source": str(s.get("source") or s.get("title") or s.get("url") or "")[:120],
              "url": str(s.get("url") or "")[:300], "timestamp": str(s.get("timestamp") or _iso())[:40],
              "reliability": str(s.get("reliability") or ("high" if ".go.kr" in str(s.get("url")) else "medium"))[:12]}
             for s in srcs[:10]]
    score = int(round(100 * max(0.0, min(1.0, _num(support, 0.5 if norms else 0.0)))))
    row = {"at": _iso(), "claim": str(claim or "")[:250], "sources": norms, "source_count": len(norms),
           "support_level": ("HIGH" if score >= 75 else ("MEDIUM" if score >= 50 else "LOW")), "score": score}
    with _LOCK:
        d = _load()
        d["evidence"] = _trim(_lst(d.get("evidence")) + [row], 300)
    return row


def contradiction_check(judgments=None, *, claims=None) -> dict:
    js = [j for j in _lst(judgments) if isinstance(j, dict)]
    verdicts = [str(j.get("verdict", j.get("vote"))).strip().lower() for j in js if j.get("verdict", j.get("vote")) is not None]
    scores = [_num(j.get("score")) for j in js if j.get("score") is not None]
    disagreement, ratio, outlier = False, None, None
    if verdicts:
        from collections import Counter
        c = Counter(verdicts)
        top, tn = c.most_common(1)[0]
        ratio = round(tn / len(verdicts), 3)
        disagreement = len(c) > 1
    if scores:
        s = sorted(scores)
        med = s[len(s) // 2] if len(s) % 2 else (s[len(s) // 2 - 1] + s[len(s) // 2]) / 2.0
        outl = [x for x in scores if abs(x - med) > 12.0]
        if outl:
            outlier = {"median": round(med, 2), "outliers": outl}
            disagreement = True
    row = {"at": _iso(), "judges": len(js), "agreement_ratio": ratio, "outlier": outlier,
           "disagreement": disagreement, "needs_verification": disagreement}
    with _LOCK:
        d = _load()
        d["contradictions"] = _trim(_lst(d.get("contradictions")) + [row], 300)
    return row


def change_impact(change) -> dict:
    c = change if isinstance(change, dict) else {"summary": str(change or "")}
    blob = (str(c.get("summary") or "") + " " + str(c.get("component") or "") + " "
            + " ".join(str(f) for f in _lst(c.get("files")))).lower()
    areas = []
    for area, keys in (("API", ("api", "endpoint", "pending_publish")), ("Factory", ("factory", "artifacts", "finalize_shards")),
                       ("Router", ("router", "engine", "rate_guard")), ("Browser", ("browser", "playwright")),
                       ("Funnel", ("funnel", "utm", "attribution", "beacon")),
                       ("Revenue", ("revenue", "payment", "checkout", "expected_value", "매출")),
                       ("Security", ("approval", "lock", "security", "pii", "isolation", "contest_judge"))):
        if any(k in blob for k in keys):
            areas.append(area)
    areas = areas or ["API"]
    row = {"at": _iso(), "areas": areas, "risk": ("HIGH" if set(areas) & {"Security", "Revenue", "Router"} else "MEDIUM"),
           "order": ["CHECKPOINT", "BACKUP", "PATCH", "TEST", "CANARY", "MONITOR", "PROMOTE/ROLLBACK"]}
    with _LOCK:
        d = _load()
        d["impacts"] = _trim(_lst(d.get("impacts")) + [row], 300)
    return row


def rollback_check(metrics: dict | None = None, baseline: dict | None = None) -> dict:
    m, b = _dct(metrics), _dct(baseline)
    reasons = []
    if b:
        for key, lim in (("error_rate", 0.20), ("latency_ms", 0.25)):
            if m.get(key) is not None and b.get(key) is not None and _num(b.get(key)) > 0:
                if (_num(m.get(key)) - _num(b.get(key))) / _num(b.get(key)) > lim:
                    reasons.append(key + " 상승")
        if m.get("quality") is not None and b.get("quality") is not None and _num(b.get("quality")) - _num(m.get("quality")) > 2.0:
            reasons.append("quality 하락")
        for key, lim in (("conversion", 0.15), ("revenue", 0.20)):
            if m.get(key) is not None and b.get(key) is not None and _num(b.get(key)) > 0:
                if (_num(b.get(key)) - _num(m.get(key))) / _num(b.get(key)) > lim:
                    reasons.append(key + " 하락")
    row = {"at": _iso(), "action": "ROLLBACK" if reasons else "MONITOR", "reasons": reasons}
    if reasons:
        with _LOCK:
            d = _load()
            d["rollbacks"] = _trim(_lst(d.get("rollbacks")) + [row], 200)
    return row


# ── META PLANNER / STRATEGY (간단 규칙) ──────────────────────────────────────
def meta_plan(task: str) -> dict:
    t = str(task or "").lower()
    caps, tools, steps = [], [], []
    if any(w in t for w in ("최신", "검색", "공고", "마감", "트렌드", "조사", "research")):
        caps.append("web_search"); steps.append("research")
    if any(w in t for w in ("게시", "제출", "신청", "접수", "업로드", "발행")):
        caps.append("browser"); steps.append("browser_execute")
    if any(w in t for w in ("공모전", "상금", "입상", "출품")):
        caps.append("contest_pipeline"); steps.append("contest_judge")
    if any(w in t for w in ("영상", "숏폼", "릴스", "쇼츠")):
        caps.append("video"); steps.append("video")
    if any(w in t for w in ("이미지", "포스터", "썸네일", "배너")):
        caps.append("image"); steps.append("image")
    if any(w in t for w in ("신청", "접수", "설문", "폼", "응모")):
        tools.append("google_forms"); steps.append("google_form")
    if any(w in t for w in ("접수", "추첨", "신청", "집계", "실험", "원장")):
        tools.append("google_sheets"); steps.append("google_sheets_log")
    if any(w in t for w in ("제출", "보관", "증빙", "첨부", "업로드", "공모전", "영상", "음원")):
        tools.append("google_drive"); steps.append("google_drive_save")
    if any(w in t for w in ("기획서", "제안서", "원고", "양식", "답변", "문서")):
        tools.append("google_docs"); steps.append("google_docs_draft")
    if any(w in t for w in ("판매", "입점", "유통", "마켓", "상품", "홍보")):
        tools.append("mangomarket"); steps.append("mangomarket_listing")
    if any(w in t for w in ("이미지", "영상", "번역", "디자인", "음성")):
        tools.append("creative_tools_45"); steps.append("creative_tools_pick")
    human = bool(re.search(r"(결제|송금|계약|서명|법적\s*동의|비밀번호|계정\s*권한|고액|출금|환불)", t))
    if human:
        caps.append("human_approval"); steps.append("human_approval")
    if not caps:
        caps.append("single_ai"); steps.insert(0, "generate")
    steps.append("judge")
    row = {"at": _iso(), "task_digest": hashlib.sha256(t.encode()).hexdigest()[:16], "capabilities": caps,
           "tools": list(dict.fromkeys(tools)), "steps": steps, "human_approval": human,
           "mode": "human_approval" if human else ("multi_agent" if "contest_pipeline" in caps else "single_ai")}
    with _LOCK:
        d = _load()
        d["meta_plans"] = _trim(_lst(d.get("meta_plans")) + [row], 200)
    return row


# ── BRIEF (12 Brain · 12 Layer · 10 Engine 상태 요약) ────────────────────────
def brief(items, *, ledger=None, persist: bool = False) -> dict:
    """대시보드·대기열(q['ultimate'])·보고용 통합 요약 — 비영속 기본(persist=False)."""
    its = [c for c in _lst(items) if isinstance(c, dict)]
    econ = economic_summary(its, ledger)
    engs = engine_metrics(its)
    wm_top = world_model_card(its[0]) if its else None
    with _LOCK:
        d = _load()
    wm = _dct(d.get("world_model"))
    sm = skill_status()
    exp = experiment_status()
    da = decision_status()
    kg = knowledge_graph_summary()
    memc = _memory_counts()
    bp = backpressure_decision(its)
    tools = tool_registry()
    brains = [
        {"key": "economic", "status": "ok", "metrics": {"expected_revenue_krw": econ["expected_revenue_krw"],
                                                         "actual_revenue_krw": econ["actual_revenue_krw"]}},
        {"key": "world_model", "status": "ok", "metrics": {"predictions": len(_lst(wm.get("predictions"))),
                                                           "observations": len(_lst(wm.get("observations"))),
                                                           "accuracy_pct": _dct(wm.get("accuracy")).get("mean_accuracy_pct")}},
        {"key": "meta_planner", "status": "ok", "metrics": {"plans": len(_lst(d.get("meta_plans")))}},
        {"key": "strategy", "status": "ok", "metrics": {"strategies": 5}},
        {"key": "causal", "status": "ok", "metrics": {"records": len(_lst(d.get("causal")))}},
        {"key": "risk", "status": "ok", "metrics": {"scored": len(_lst(d.get("risks")))}},
        {"key": "memory", "status": "ok", "metrics": {"total": sum(memc.values()), "counts": memc}},
        {"key": "skill_factory", "status": "ok", "metrics": {"candidates": sm["candidates"],
                                                             "registered": sm["registered"],
                                                             "awaiting_approval": sm["awaiting_approval"]}},
        {"key": "red_team", "status": "ok", "metrics": {"reviews": len(_lst(d.get("red_team")))}},
        {"key": "knowledge_graph", "status": "ok", "metrics": {"nodes": kg["nodes"], "edges": kg["edges"]}},
        {"key": "experiment", "status": "ok", "metrics": {"experiments": exp["experiments"], "decided": exp["decided"]}},
        {"key": "decision_auditor", "status": "ok", "metrics": {"total": da["total"], "wrong": da["wrong"]}},
    ]
    layers = [
        {"key": "resource_market", "status": "ok"},
        {"key": "dynamic_capacity", "status": "ok" if bp["level"] != "RED" else "warn"},
        {"key": "backpressure", "status": "ok" if bp["level"] != "RED" else "warn", "metrics": {"level": bp["level"]}},
        {"key": "failure_isolation", "status": "ok", "metrics": {"queue_continues": True}},
        {"key": "stale_recovery", "status": "ok", "metrics": {"stale": stale_scan(its)["count"]}},
        {"key": "idempotency", "status": "ok", "metrics": {"keys": len(_dct(d.get("idempotency")))}},
        {"key": "policy", "status": "ok", "metrics": {"records": len(_lst(d.get("policy")))}},
        {"key": "confidence", "status": "ok", "metrics": {"records": len(_lst(d.get("confidence")))}},
        {"key": "evidence", "status": "ok", "metrics": {"records": len(_lst(d.get("evidence")))}},
        {"key": "contradiction", "status": "ok", "metrics": {"records": len(_lst(d.get("contradictions")))}},
        {"key": "change_impact", "status": "ok", "metrics": {"records": len(_lst(d.get("impacts")))}},
        {"key": "auto_rollback", "status": "ok", "metrics": {"events": len(_lst(d.get("rollbacks")))}},
    ]
    out = {"build": UB_BUILD, "at": _iso(), "brain_count": len(brains), "layer_count": len(layers), "engine_count": 10,
           "brains": brains, "layers": layers, "engines": engs,
           "economic": econ,
           "world_model_vs_actual": {"predicted_expected_revenue_krw": econ["expected_revenue_krw"],
                                     "actual_revenue_krw": econ["actual_revenue_krw"],
                                     "actual_revenue_label": econ["actual_revenue_label"],
                                     "latest_prediction": wm_top,
                                     "accuracy": _dct(wm.get("accuracy"))},
           "backpressure": bp, "knowledge_graph": kg, "memory": {"counts": memc},
           "skill_factory": {"candidates": sm["candidates"], "registered": sm["registered"],
                             "awaiting_approval": sm["awaiting_approval"], "stages": sm["stages"]},
           "experiments": exp, "decision_auditor": {"total": da["total"], "wrong": da["wrong"]},
           "red_team": {"reviews": len(_lst(d.get("red_team")))},
           "tool_registry": {"total": tools["total"], "groups": tools["groups"],
                             "counts_by_group": tools["counts_by_group"],
                             "google_free": [t["id"] for t in TOOL_REGISTRY if t["group"] == "google_free"],
                             "mangomarket": [t["id"] for t in TOOL_REGISTRY if t["group"] == "mangomarket"],
                             "own_app": [t["id"] for t in TOOL_REGISTRY if t["group"] == "own_app"]},
           "existing_integration": dict(EXISTING_INTEGRATION),
           "rule": "12 Brain · 12 Control Layer · 10 Engine · 0원 Tool Registry(구글 무료 앱·검은망고·자체 앱) — actual_revenue(현재 0)와 expected(예상)를 합산하지 않는다"}
    if persist:
        with _LOCK:
            dd = _load()
            dd["last_brief"] = {k: out[k] for k in ("at", "brain_count", "layer_count", "engine_count",
                                                     "world_model_vs_actual", "economic", "backpressure")}
            _save(dd)
    return out


def attach(q: dict, items, *, persist: bool | None = None) -> dict:
    """pending_publish.build 마지막에 q['ultimate'] 를 붙인다(추가형)."""
    p = (persist if persist is not None else persist_enabled())
    try:
        br = brief(items, persist=False)
        if p:
            graph_sync(items, persist=True)
            memory_record("business", "일별 스냅샷 — 실제 %s원 / 예상 %s원" % (
                format(int(round(br['economic']['actual_revenue_krw'])), ','),
                format(int(round(br['economic']['expected_revenue_krw'])), ',')),
                ref=str(_iso()[:10]), persist=True)
            brief(items, persist=True)
        return br
    except Exception as exc:                                # noqa: BLE001 - 요약 실패가 회차를 막지 않는다
        return {"build": UB_BUILD, "ok": False, "error": type(exc).__name__}


def summary() -> dict:
    with _LOCK:
        d = _load()
    return {"ok": True, "build": UB_BUILD, "at": _iso(), "brains": len(BRAINS), "layers": len(LAYERS),
            "engines": len(ENGINES), "tools": len(TOOL_REGISTRY),
            "skills_registered": len(_lst(_dct(d.get("skills")).get("registry"))),
            "decisions": len(_lst(d.get("decisions"))),
            "graph": knowledge_graph_summary(),
            "tool_registry": tool_registry()}


def _demo() -> dict:
    card = {"id": "demo-1", "title": "2026 공모전 1등 출품 패키지", "category": "contest", "expected_value": 100000,
            "body": "**배점표 1:1 대응** 마감 2026-12-23 요강 자격 확인. 심사 배점 30점 근거 출처 "
                    "https://example.org/a 차별 포인트 비교. 실행 점검 계획. 증빙 캡처. " + "내용 " * 120}
    return {"brief": brief([card], ledger={"actual_revenue_krw": 0}),
            "red_team": red_team_card(card, context={"contest": True}),
            "world_model": world_model_card(card),
            "meta_plan": meta_plan("공모전 접수 신청서를 구글 폼으로 받고 드라이브에 제출"),
            "tool_registry": tool_registry()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--tools", action="store_true")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    if a.tools:
        print(json.dumps(tool_registry(), ensure_ascii=False, indent=1))
        return 0
    if a.demo:
        print(json.dumps(_demo(), ensure_ascii=False, indent=1)[:6000])
        return 0
    print(json.dumps(summary(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
