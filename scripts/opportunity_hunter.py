#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎯 Opportunity Hunter (P13 · 2026-12-20 · #51580/#51602)

새 수익 기회 탐색 결과를 **바로 생산하지 않는다** — 게이트를 통과한 것만 소규모 실험(pilot)으로 내보낸다.

  발견(found) → 검증(verified) → 스코어링(예상수익·경쟁도·입점가능성·위험도) → 소규모 실험(pilot) → 확대(scale)/폐기(kill)

지키는 선
  · 외부 부작용 0 — 판정·기록(로컬 JSON)만 한다. 유료 호출·결제·게시·제출 0건.
  · 모든 점수는 추정치다 — actual_revenue(검증된 결제)와 섮지 않는다(always 0 until PG webhook).
  · 검증되지 않은 후보(공식 출처·마감·권리·수수료 미확인)는 통과시키지 않는다(다작 금지·허구 금지).
  · 회차당 소규모 실험은 MAX_PILOTS 건까지 — 확대는 pilot 성과 기준을 통과할 때만.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import threading
from datetime import datetime, timedelta, timezone

OH_BUILD = "2026-12-20-opportunity-hunter-1"
KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OH_FILE = os.path.join(DATA, "opportunity-hunter.json")

MIN_SCORE = 55.0             # 이 아래는 폐기(생산 안 함)
MIN_LISTING_PROB = 0.25      # 입점 가능성 하한
MAX_RISK = 60.0              # 위험도 상한(0~100, 높을수록 위험)
MAX_PILOTS = 3               # 회차당 소규모 실험 수
PILOT_SCALE_MIN_SALES = 1    # pilot 확대 기준 — 판매 1건 이상
PILOT_SCALE_MIN_CTR = 0.02   # 또는 CTR 2% 이상

_LOCK = threading.RLock()
STAGES = ("found", "verified", "scored", "pilot", "scale", "kill")

_REQUIRED_VERIFY = ("title", "category", "source_url")


def _now(now=None) -> datetime:
    if isinstance(now, datetime):
        return now if now.tzinfo else now.replace(tzinfo=KST)
    return datetime.now(KST)


def _iso(now=None) -> str:
    return _now(now).isoformat(timespec="seconds")


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                            # noqa: BLE001
        return default


def _save(path, obj) -> bool:
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        tmp = path + ".tmp"
        with _LOCK:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=1)
            os.replace(tmp, path)
        return True
    except Exception:                                            # noqa: BLE001
        return False


def _num(v, default=0.0):
    try:
        if isinstance(v, bool):
            return default
        return float(v)
    except Exception:                                            # noqa: BLE001
        return default


def _opp_id(opp) -> str:
    key = str((opp or {}).get("source_url") or "") + "|" + str((opp or {}).get("title") or "")
    return "op-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]


# ── 검증 (verify) ─────────────────────────────────────────────────────────────
def verify_opportunity(opp) -> dict:
    """공식 출처·마감·권리·수수료 확인 — 확인되지 않은 후보는 통과 불가."""
    o = opp if isinstance(opp, dict) else {}
    missing = []
    for k in _REQUIRED_VERIFY:
        if not str(o.get(k) or "").strip():
            missing.append(k)
    src = str(o.get("source_url") or "")
    if src and not src.startswith("https://"):
        missing.append("source_url_https")
    if o.get("deadline_iso") and not (o.get("deadline_confirmed") or o.get("verified")):
        missing.append("deadline_confirmed")
    if o.get("rights_ok") is not True and o.get("rights_note") is None:
        missing.append("rights_ok")
    if o.get("fee_krw") is None and o.get("fee_note") is None:
        missing.append("fee_krw")
    if o.get("verified") is True and not missing:
        return {"ok": True, "verified": True, "missing": [], "checks": {"source": bool(src), "official": True}}
    verified = (not missing) and (o.get("verified") is True or o.get("deadline_confirmed") is True)
    return {"ok": True, "verified": bool(verified), "missing": missing[:8],
            "checks": {"source": bool(src), "verified_flag": bool(o.get("verified")),
                       "deadline_confirmed": bool(o.get("deadline_confirmed")),
                       "rights_ok": o.get("rights_ok") is True}}


# ── 스코어링 (score) ──────────────────────────────────────────────────────────
def _revenue_score(v: float) -> float:
    """예상수익 로그 스케일 — 1만원≈30 · 100만원≈60 · 1억원≈90."""
    if v <= 0:
        return 0.0
    return round(max(0.0, min(100.0, 30.0 * math.log10(max(1.0, v / 10000.0)) + 30.0)), 1)


def score_opportunity(opp, *, history=None) -> dict:
    """예상수익·경쟁도·입점가능성·위험도 → 0~100 점수 + 등급 + 추천(pilot/reject). 추정치(actual_revenue 아님)."""
    o = opp if isinstance(opp, dict) else {}
    exp = (o.get("expected_revenue_krw") if o.get("expected_revenue_krw") is not None else
           (o.get("prize_krw") if o.get("prize_krw") is not None else o.get("expected_value")))
    expected = _num(exp, 0.0)
    comp = str(o.get("competition") or o.get("competition_level") or "").strip().lower()
    comp_score = {"low": 100.0, "낮음": 100.0, "medium": 60.0, "보통": 60.0, "high": 25.0, "높음": 25.0}.get(comp, 55.0)
    lp = o.get("listing_prob")
    if lp is None:
        try:
            import factory_intelligence as FI
            lp = (FI.predict_listing_prob(o, history=history) or {}).get("prob")
        except Exception:                                        # noqa: BLE001
            lp = None
    listing_prob = max(0.0, min(1.0, _num(lp, 0.4)))
    risk = _num(o.get("risk"), None)
    if risk is None:
        risk = 0.0
        for f in ("legal_risk", "platform_risk", "copyright_risk", "payment_risk"):
            if o.get(f) is True:
                risk += 25.0
        risk += min(25.0, _num(o.get("effort_hours"), 0.0) * 2.0)
        if _num(o.get("fee_krw"), 0.0) > 0:
            risk += 15.0
    risk = max(0.0, min(100.0, risk))
    rev_s = _revenue_score(expected)
    safety_s = 100.0 - risk
    score = round(0.35 * rev_s + 0.20 * comp_score + 0.25 * (listing_prob * 100.0) + 0.20 * safety_s, 1)
    grade = "S" if score >= 80 else ("A" if score >= 65 else ("B" if score >= MIN_SCORE else "C"))
    reasons = []
    if expected <= 0:
        reasons.append("예상수익 미확인")
    if listing_prob < MIN_LISTING_PROB:
        reasons.append("입점가능성 %.2f < %.2f" % (listing_prob, MIN_LISTING_PROB))
    if risk > MAX_RISK:
        reasons.append("위험도 %.0f > %.0f" % (risk, MAX_RISK))
    if score < MIN_SCORE:
        reasons.append("점수 %.1f < %.1f" % (score, MIN_SCORE))
    rec = "pilot" if not reasons else "reject"
    return {"ok": True, "score": score, "grade": grade, "recommendation": rec, "reasons": reasons,
            "components": {"expected_revenue": expected, "revenue_score": rev_s, "competition_score": comp_score,
                           "listing_prob": round(listing_prob, 4), "risk": risk, "safety_score": safety_s},
            "estimated": True, "revenue_basis": "estimate_not_actual", "build": OH_BUILD,
            "rule": "0.35·예상수익 + 0.20·경쟁도 + 0.25·입점가능성 + 0.20·안전성(100-위험도) — 추정치"}


# ── 소규모 실험(pilot) 평가 ────────────────────────────────────────────────────
def evaluate_pilot(result, *, criteria=None) -> dict:
    """pilot 성과 → 확대(scale) / 추가 관찰(extend) / 폐기(kill)."""
    r = result if isinstance(result, dict) else {}
    c = {"min_sales": PILOT_SCALE_MIN_SALES, "min_ctr": PILOT_SCALE_MIN_CTR,
         "min_signups": 5, "cost_limit_krw": 0.0}
    c.update(criteria or {})
    sales = int(_num(r.get("sales"), 0))
    ctr = _num(r.get("ctr"), 0.0)
    if ctr > 1:                                                  # 2% 를 2 로 보낸 경우 보정
        ctr = ctr / 100.0
    signups = int(_num(r.get("signups"), 0))
    cost = _num(r.get("cost_krw"), 0.0)
    reasons = []
    if sales >= int(c["min_sales"]):
        reasons.append("판매 %d건" % sales)
    if ctr >= float(c["min_ctr"]):
        reasons.append("CTR %.1f%%" % (ctr * 100.0))
    if signups >= int(c["min_signups"]):
        reasons.append("가입 %d" % signups)
    if cost > 0 and cost > float(c["cost_limit_krw"]):
        return {"ok": True, "decision": "kill", "reason": "비용 상한 초과(0원 원칙)", "reasons": ["cost %s" % int(cost)]}
    if reasons:
        return {"ok": True, "decision": "scale", "reason": "; ".join(reasons), "reasons": reasons}
    if r.get("days") is not None and int(_num(r.get("days"), 0)) < 3:
        return {"ok": True, "decision": "extend", "reason": "관찰 기간 부족(3일 미만)", "reasons": []}
    return {"ok": True, "decision": "kill", "reason": "성과 없음 — 확대 기준 미달", "reasons": []}


# ── 파이프라인 (발견 → 검증 → 스코어링 → pilot) ────────────────────────────────
def _doc() -> dict:
    d = _load(OH_FILE, {"schema": 1, "items": {}, "pilots": [], "decisions": []})
    if not isinstance(d, dict):
        d = {"schema": 1, "items": {}, "pilots": [], "decisions": []}
    d.setdefault("items", {})
    d.setdefault("pilots", [])
    d.setdefault("decisions", [])
    return d


def _pilot_active(d: dict) -> int:
    return sum(1 for i in (d.get("items") or {}).values() if isinstance(i, dict) and i.get("stage") == "pilot")


def run_pipeline(candidates, *, now=None, max_pilots: int | None = None, history=None) -> dict:
    """후보 목록을 게이트에 통과시킨다 — 검증 실패·점수 미달은 폐기, 통과분만 소규모 실험(pilot)으로."""
    cap = int(max_pilots if max_pilots is not None else MAX_PILOTS)
    d = _doc()
    out = []
    with _LOCK:
        for opp in (candidates or []):
            if not isinstance(opp, dict):
                continue
            oid = str(opp.get("id") or _opp_id(opp))
            v = verify_opportunity(opp)
            row = {"id": oid, "title": str(opp.get("title") or "")[:120], "category": str(opp.get("category") or ""),
                   "source_url": str(opp.get("source_url") or "")[:200], "at": _iso(now)}
            if not v["verified"]:
                row.update({"stage": "kill", "reason": "검증 미완: " + ",".join(v["missing"][:4])})
                d["items"][oid] = {**d["items"].get(oid, {}), **row, "stage": "kill"}
                out.append({**row, "passed": False})
                continue
            sc = score_opportunity(opp, history=history)
            row.update({"score": sc["score"], "grade": sc["grade"], "recommendation": sc["recommendation"],
                        "components": sc["components"]})
            if sc["recommendation"] != "pilot":
                row.update({"stage": "kill", "reason": "스코어 게이트: " + "; ".join(sc["reasons"][:3])})
                d["items"][oid] = {**d["items"].get(oid, {}), **row, "stage": "kill"}
                out.append({**row, "passed": False})
                continue
            if _pilot_active(d) >= cap:
                row.update({"stage": "queued_pilot", "reason": "이번 회차 pilot 정원(%d) 초과 — 다음 회차" % cap})
                d["items"][oid] = {**d["items"].get(oid, {}), **row}
                out.append({**row, "passed": False})
                continue
            row.update({"stage": "pilot", "passed": True, "pilot_started_at": _iso(now),
                        "budget": {"kind": "pilot", "max_cards": 1, "max_cost_krw": 0}})
            # 🧬 Ultimate Brain — World Model 예측(입점·판매 확률 → 예상 매출)을 pilot 카드에 붙인다(비영속).
            try:
                import ultimate_brain as UB
                pred = UB.world_model_card({"id": oid, "title": row.get("title"), "category": row.get("category"),
                                            "expected_value": opp.get("expected_revenue_krw")})
                row["prediction"] = {"listing_prob": pred["listing_prob"], "sell_prob": pred["sell_prob"],
                                     "projected_revenue_krw": pred["projected"]["revenue_krw"], "basis": "estimate_not_actual"}
            except Exception:                            # noqa: BLE001
                pass
            d["items"][oid] = {**d["items"].get(oid, {}), **row}
            d["pilots"].append({"id": oid, "started_at": _iso(now), "stage": "pilot"})
            out.append(row)
        d["pilots"] = d["pilots"][-200:]
        d["updated"] = _iso(now)
        _save(OH_FILE, d)
    return {"ok": True, "build": OH_BUILD, "evaluated": len(out), "passed": sum(1 for r in out if r.get("passed")),
            "rejected": sum(1 for r in out if not r.get("passed")), "results": out,
            "rule": "발견 → 검증 → 스코어링 → 소규모 실험(pilot, 회차당 최대 %d건) — 게이트 미통과는 생산하지 않는다" % cap}


def pilot_record(item_id: str, result: dict, *, criteria=None, now=None) -> dict:
    """pilot 결과 기록 → 확대(scale)/추가 관찰(extend)/폐기(kill) 결정."""
    d = _doc()
    oid = str(item_id or "")
    row = (d.get("items") or {}).get(oid)
    if not isinstance(row, dict):
        return {"ok": False, "error": "item_not_found", "id": oid}
    ev = evaluate_pilot(result, criteria=criteria)
    with _LOCK:
        row["pilot_result"] = result if isinstance(result, dict) else {}
        row["pilot_decision"] = ev
        row["stage"] = "scale" if ev["decision"] == "scale" else ("kill" if ev["decision"] == "kill" else "pilot")
        row["decided_at"] = _iso(now)
        d["items"][oid] = row
        d["decisions"].append({"id": oid, "decision": ev["decision"], "reason": ev["reason"], "at": _iso(now)})
        d["decisions"] = d["decisions"][-200:]
        d["updated"] = _iso(now)
        _save(OH_FILE, d)
    return {"ok": True, "id": oid, "decision": ev["decision"], "reason": ev["reason"], "stage": row["stage"]}


def gate_item(item, *, now=None) -> dict:
    """pending_publish 생산 게이트 — hunter 후보가 검증·스코어를 통과했는가(파일 기록 없이 판정만)."""
    it = item if isinstance(item, dict) else {}
    v = verify_opportunity(it)
    if not v["verified"]:
        return {"passed": False, "stage": "rejected", "reason": "검증 미완: " + ",".join(v["missing"][:4]),
                "missing": v["missing"]}
    sc = score_opportunity(it)
    if sc["recommendation"] != "pilot":
        return {"passed": False, "stage": "rejected", "score": sc["score"],
                "reason": "스코어 미달: " + "; ".join(sc["reasons"][:3])}
    return {"passed": True, "stage": "pilot", "score": sc["score"], "grade": sc["grade"],
            "reason": "검증·스코어 통과 — 소규모 실험(pilot)으로 생산"}


def status() -> dict:
    d = _doc()
    items = [v for v in (d.get("items") or {}).values() if isinstance(v, dict)]
    counts = {}
    for i in items:
        st = str(i.get("stage") or "found")
        counts[st] = counts.get(st, 0) + 1
    out = {"ok": True, "build": OH_BUILD, "at": _iso(), "total": len(items), "stages": counts,
           "pilots_active": sum(1 for i in items if i.get("stage") == "pilot"),
           "scaled": [i.get("id") for i in items if i.get("stage") == "scale"][:10],
           "killed": sum(1 for i in items if i.get("stage") == "kill"),
           "decisions_recent": (d.get("decisions") or [])[-5:],
           "thresholds": {"min_score": MIN_SCORE, "min_listing_prob": MIN_LISTING_PROB, "max_risk": MAX_RISK,
                          "max_pilots": MAX_PILOTS},
           "rule": "발견 → 검증 → 스코어링 → 소규모 실험(pilot) → 확대(scale)/폐기(kill) — 게이트 미통과는 생산 0"}
    # 🧬 Ultimate Brain — Opportunity Graph·Tool Registry 요약(추가형 · 비영속)
    try:
        import ultimate_brain as UB
        out["ultimate"] = {"build": UB.UB_BUILD, "tool_registry": UB.tool_registry()["counts_by_group"],
                           "brain_count": len(UB.BRAINS), "layer_count": len(UB.LAYERS)}
    except Exception:                                    # noqa: BLE001
        pass
    return out


def main() -> int:                                          # 수동 점검·데모
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    if a.demo:
        demo = [{"title": "AI 숏폼 공모전", "category": "contest", "source_url": "https://example.org/contest",
                 "verified": True, "deadline_confirmed": True, "rights_ok": True, "fee_krw": 0,
                 "expected_revenue_krw": 5000000, "competition": "medium", "listing_prob": 0.5, "risk": 20},
                {"title": "확인 안 된 후보", "category": "growth", "source_url": "http://example.org/x"}]
        print(json.dumps(run_pipeline(demo), ensure_ascii=False, indent=1))
        return 0
    print(json.dumps(status(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
