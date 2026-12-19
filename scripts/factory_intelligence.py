#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧠 자율 수익 공장 10대 엔진 (P9~P15 · 2026-12-20 · #51580/#51602)

  1. predict_listing_prob      (P9)  입점 성공률 예측 — 플랫폼·카테고리·품질·과거 승인률. 낮으면 생산 억제·고확률 플랫폼 추천.
  2. predict_sell_prob         (P10) 판매 가능성 예측 — 경쟁도·가격·수요·차별성 → SELL_PROBABILITY (P7 스케줄러 직결).
  3. failure_kb                (P11) 실패 원인 지식DB — 거절/Judge/부진 원인 누적 + 새 제작 전 유사 패턴 사전 회피 힌트.
  4. lifecycle_stage           (P12) 제품 수명주기 — NEW → TEST → LISTED → SELLING → GROWING → STAGNANT → IMPROVE → RETIRED.
  5. auto_retire_gate          (P12) 자동 폐기/중단 Gate — 기간·노출 대비 무성과 제품·카테고리 자동 중단.
  6. dedupe_idea               (P11) 작업 중복 제거 — 제목·키워드·의도 유사도로 중복 제작 차단 + 기존 결과 재사용.
  7. success_memory            (P11) Knowledge Memory — 성과 확인 상품의 제목·구성·가격·플랫폼·CTA 패턴 저장·참조.
  8. ab_experiment             (P14) A/B 실험 — 제목·설명·가격·CTA 변형 기록·성과 우수안 선택.
  9. dead_end_check            (P12) Dead-End Detector — 3회 실패 원인 재분석 강제, 5회 실패 자동 보류/폐기.
 10. recommend_factory_reallocation (P15) 수익률 기반 공장 재편성 — 6공장 성과 비교 → 고수익 트랙 재배분.

원칙
  · 추정·예측은 모두 '예상치'다 — actual_revenue(검증된 결제)와 절대 섞지 않는다(actual_revenue 는 PG 웹훅 전까지 0).
  · 외부 부작용 0 — 계산·로컬 JSON 기록만 한다(네트워크 0).
  · 개인정보 0건 — 제목·패턴만 저장하고 연락처·실명은 넣지 않는다.
  · 파일 경로는 모듈 변수(FAILURE_KB·SUCCESS_MEM·AB_FILE) — 테스트가 임시 경로로 바꿔 끼울 수 있다.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
from datetime import datetime, timedelta, timezone

FI_BUILD = "2026-12-20-factory-intelligence-1"
KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
FAILURE_KB = os.path.join(DATA, "failure-kb.json")
SUCCESS_MEM = os.path.join(DATA, "success-memory.json")
AB_FILE = os.path.join(DATA, "ab-experiments.json")

_LOCK = threading.RLock()

# ── 1. 입점 확률 (P9) ─────────────────────────────────────────────────────────
PLATFORM_LISTING_PRIOR = {
    "live_direct": 0.90, "naver_blog": 0.62, "tistory": 0.58, "instagram": 0.45, "pinterest": 0.55,
    "tiktok": 0.40, "youtube": 0.50, "smartstore": 0.38, "contest": 0.25, "email": 0.30,
    "ceo_approval": 0.35, "blogger": 0.50, "gumroad": 0.45, "store": 0.40,
}
CATEGORY_LISTING_PRIOR = {"content": 0.55, "coupang": 0.55, "affiliate": 0.50, "storefront": 0.45,
                          "youtube": 0.48, "growth": 0.35, "contest": 0.25}
PLATFORM_FOR_CATEGORY = {"content": "naver_blog", "coupang": "instagram", "affiliate": "naver_blog",
                         "storefront": "smartstore", "youtube": "youtube", "growth": "email", "contest": "contest"}
LOW_LISTING_THRESHOLD = 0.35
_SWITCH_THRESHOLD = 0.55

# ── 2. 판매 확률 (P10) ────────────────────────────────────────────────────────
SELL_PROBABILITY = "SELL_PROBABILITY"          # 스펙 이름 — 결과 dict 키로도 쓴다
CATEGORY_SELL_BASE = {"contest": 0.20, "coupang": 0.12, "content": 0.06, "storefront": 0.10,
                      "youtube": 0.08, "affiliate": 0.07, "growth": 0.10}
_COMPETITION_FACTOR = {"low": 1.0, "낮음": 1.0, "medium": 0.75, "보통": 0.75, "중간": 0.75,
                       "high": 0.45, "높음": 0.45}
_DEMAND_FACTOR = {"high": 1.0, "높음": 1.0, "medium": 0.6, "보통": 0.6, "중간": 0.6, "low": 0.3, "낮음": 0.3}
_PRICE_BAND = {"content": (3000, 30000), "storefront": (5000, 60000), "coupang": (5000, 80000),
               "storefront_high": (10000, 100000), "growth": (10000, 500000), "contest": (0, 0)}

# ── 4. 수명주기 (P12) ────────────────────────────────────────────────────────
LIFECYCLE_STAGES = ("NEW", "TEST", "LISTED", "SELLING", "GROWING", "STAGNANT", "IMPROVE", "RETIRED")

# ── 8. A/B (P14) ─────────────────────────────────────────────────────────────
AB_VARIANTS = ("A", "B")

# ── 9. Dead-End (P12) ────────────────────────────────────────────────────────
DEAD_END_REANALYZE = 3
DEAD_END_RETIRE = 5


def _now(now=None) -> datetime:
    if isinstance(now, datetime):
        return now if now.tzinfo else now.replace(tzinfo=KST)
    return datetime.now(KST)


def _iso(now=None) -> str:
    return _now(now).isoformat(timespec="seconds")


def _parse_ts(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v) if v > 0 else None
    try:
        d = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return d.timestamp()
    except Exception:                                            # noqa: BLE001
        return None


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


def _num(v, default=None):
    try:
        if isinstance(v, bool):
            return default
        return float(v)
    except Exception:                                            # noqa: BLE001
        return default


def _score_of(item) -> float | None:
    it = item if isinstance(item, dict) else {}
    q = it.get("quality")
    if isinstance(q, dict) and isinstance(q.get("score"), (int, float)) and not isinstance(q.get("score"), bool):
        return float(q["score"])
    for k in ("quality_score", "score"):
        v = it.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
    if isinstance(q, (int, float)) and not isinstance(q, bool):
        return float(q)
    return None


def _empirical_rate(history, key_fn, key) -> tuple[float | None, int]:
    """과거 승인률(완료·대기 / 전체) — Laplace smoothing(가상 표본 2개, 0.5) 로 과신하지 않는다."""
    if not history:
        return None, 0
    ok = tot = 0
    for x in history:
        if not isinstance(x, dict):
            continue
        if key_fn(x) != key:
            continue
        st = str(x.get("status") or "")
        if st in ("폐기", "종결"):
            tot += 1
            continue
        if st in ("완료", "대기", "대기(피클검수)", "승인대기", "보류", "재생성"):
            tot += 1
            if st in ("완료", "대기"):
                ok += 1
    if tot < 3:
        return None, tot
    return round((ok + 1.0) / (tot + 2.0), 4), tot


def predict_listing_prob(item, *, history=None) -> dict:
    """P9 — 입점 성공률(0~1) 예측. 플랫폼·카테고리·품질·과거 승인률 기반. 낮으면 생산 억제·고확률 플랫폼 추천."""
    it = item if isinstance(item, dict) else {}
    pk = str(it.get("platform_key") or it.get("platform") or "").strip().lower()
    cat = str(it.get("category") or it.get("field_category") or "").strip().lower()
    plat_prior = PLATFORM_LISTING_PRIOR.get(pk)
    cat_prior = CATEGORY_LISTING_PRIOR.get(cat, 0.40)
    basis = {"platform": pk, "category": cat, "platform_prior": plat_prior, "category_prior": cat_prior}
    emp_p, emp_n = _empirical_rate(history, lambda x: str(x.get("platform_key") or "").lower(), pk) if pk else (None, 0)
    emp_c, emp_nc = _empirical_rate(history, lambda x: str(x.get("category") or "").lower(), cat) if cat else (None, 0)
    emp = emp_p if emp_p is not None else emp_c
    emp_n = emp_n or emp_nc
    if emp is not None:
        basis["empirical_rate"] = emp
        basis["empirical_n"] = emp_n
    p_plat = plat_prior if plat_prior is not None else cat_prior
    base = 0.55 * p_plat + 0.30 * cat_prior + 0.15 * (emp if emp is not None else 0.5)
    sc = _score_of(it)
    qf = 1.0
    if sc is not None:
        if sc >= 95:
            qf = 1.05
        elif sc >= 90:
            qf = 1.0
        elif sc >= 85:
            qf = 0.92
        elif sc >= 75:
            qf = 0.82
        else:
            qf = 0.62
    basis["quality_score"] = sc
    basis["quality_factor"] = qf
    prob = max(0.02, min(0.98, round(base * qf, 4)))
    suggested = PLATFORM_FOR_CATEGORY.get(cat, "")
    low = prob < LOW_LISTING_THRESHOLD
    if low:
        rec = "suppress"
    elif prob < _SWITCH_THRESHOLD and suggested and suggested != pk and PLATFORM_LISTING_PRIOR.get(suggested, 0) > p_plat:
        rec = "switch_platform"
    else:
        rec = "proceed"
    return {"ok": True, "prob": prob, "low": low, "recommendation": rec,
            "suggested_platform": suggested if rec == "switch_platform" or not pk else pk,
            "basis": basis, "build": FI_BUILD,
            "rule": "입점확률 = 플랫폼·카테고리 사전확률 + 과거 승인률(Laplace) × 품질 계수. 낮으면 생산 억제·고확률 플랫폼 추천."}


def _demand_value(v) -> float:
    if v is None:
        return 0.6
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return max(0.0, min(1.0, float(v)))
    s = str(v).strip().lower()
    if s in _DEMAND_FACTOR:
        return _DEMAND_FACTOR[s]
    try:
        return max(0.0, min(1.0, float(s)))
    except Exception:                                            # noqa: BLE001
        return 0.6


def _competition_factor(v) -> float:
    s = str(v or "").strip().lower()
    return float(_COMPETITION_FACTOR.get(s, 0.72))


def predict_sell_prob(item, *, history=None) -> dict:
    """P10 — 판매 가능성 SELL_PROBABILITY(0~1). 경쟁도·가격·수요·차별성 기반(추정치 — actual_revenue 아님)."""
    it = item if isinstance(item, dict) else {}
    cat = str(it.get("category") or it.get("field_category") or "").strip().lower()
    base = _num(it.get("sell_prob"), None)
    if base is None:
        base = float(CATEGORY_SELL_BASE.get(cat, 0.07))
    demand = _demand_value(it.get("demand") if it.get("demand") is not None else it.get("demand_level"))
    comp = _competition_factor(it.get("competition") or it.get("competition_level"))
    diff = _num(it.get("differentiation"), 0.5)
    diff = max(0.0, min(1.0, float(diff)))
    price = _num(it.get("price_krw") if it.get("price_krw") is not None else it.get("price"), None)
    band = _PRICE_BAND.get(cat)
    price_fit = 0.6
    if price is not None and band and band[1] > 0:
        if band[0] <= price <= band[1]:
            price_fit = 1.0
        elif price > band[1]:
            price_fit = 0.6
        else:
            price_fit = 0.8
    # 과거 실제 판매율(완료 카드의 sales>0 비율) — 있으면 절반 비중으로 보정
    emp, emp_n = (None, 0)
    if history and cat:
        listed = sold = 0
        for x in history:
            if not isinstance(x, dict) or str(x.get("category") or "").lower() != cat:
                continue
            if str(x.get("status") or "") == "완료":
                listed += 1
                if int(_num(x.get("sales"), 0) or 0) > 0:
                    sold += 1
        if listed >= 3:
            emp = round((sold + 0.5) / (listed + 2.0), 4)
            emp_n = listed
    factor = (0.50 + 0.80 * demand) * (0.50 + 0.70 * comp) * (0.70 + 0.60 * diff) * (0.60 + 0.60 * price_fit)
    prob = base * factor
    if emp is not None:
        prob = prob * 0.6 + emp * 0.4
    if int(_num(it.get("sales"), 0) or 0) > 0:
        prob *= 1.25                                             # 이미 팔린 적 있는 패턴 가중(검증된 수요)
    prob = max(0.01, min(0.95, round(prob, 4)))
    grade = "A" if prob >= 0.20 else ("B" if prob >= 0.10 else ("C" if prob >= 0.05 else "D"))
    return {"ok": True, SELL_PROBABILITY: prob, "sell_prob": prob, "grade": grade,
            "components": {"base": base, "demand": demand, "competition": comp,
                           "differentiation": diff, "price_fit": price_fit,
                           "empirical_sell_rate": emp, "empirical_n": emp_n},
            "estimated": True, "revenue_basis": "estimate_not_actual", "build": FI_BUILD,
            "rule": "판매확률 = 카테고리 기본값 × 수요 × 경쟁도 × 차별성 × 가격적합 (× 과거 판매율 보정). 추정치."}


# ── 3. 실패 원인 지식DB (P11) ────────────────────────────────────────────────
def _norm_text(s) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-zA-Z가-힣\s]+", " ", str(s or "").lower())).strip()


def _kb_key(cause: str, detail: str = "") -> str:
    d = " ".join(_norm_text(detail).split()[:4])
    return hashlib.sha1(("%s|%s" % (str(cause or "").upper(), d)).encode("utf-8")).hexdigest()[:12]


def failure_kb_add(cause: str, detail: str = "", *, category: str = "", platform: str = "",
                   title: str = "", source: str = "reject", now=None) -> dict:
    """실패 원인 1건 누적 저장(원인+유사 detail 키로 합산). 개인정보 0건."""
    cause = str(cause or "UNKNOWN").strip().upper()[:32]
    with _LOCK:
        doc = _load(FAILURE_KB, {"schema": 1, "items": []})
        rows = [r for r in (doc.get("items") or []) if isinstance(r, dict)]
        key = _kb_key(cause, detail)
        row = next((r for r in rows if r.get("key") == key), None)
        if row is None:
            row = {"key": key, "cause": cause, "detail": str(detail or "")[:160], "count": 0,
                   "categories": [], "platforms": [], "examples": []}
            rows.append(row)
        row["count"] = int(row.get("count") or 0) + 1
        row["last_at"] = _iso(now)
        row["source"] = str(source or "reject")[:24]
        if category and category not in row["categories"]:
            row["categories"] = (row["categories"] + [str(category)[:24]])[-6:]
        if platform and platform not in row["platforms"]:
            row["platforms"] = (row["platforms"] + [str(platform)[:24]])[-6:]
        if title:
            t = str(title)[:60]
            ex = row.get("examples") or []
            if t not in ex:
                row["examples"] = (ex + [t])[-3:]
        doc["items"] = sorted(rows, key=lambda r: -int(r.get("count") or 0))[:400]
        doc["updated"] = _iso(now)
        _save(FAILURE_KB, doc)
    return {"ok": True, "key": key, "cause": cause, "count": row["count"]}


def failure_kb_lookup(query, *, limit: int = 5) -> list:
    """유사 실패 패턴 조회 — query 는 문자열 또는 카드 dict."""
    if isinstance(query, dict):
        q = " ".join(str(query.get(k) or "") for k in ("title", "note", "rework_action", "category", "root_cause"))
        q = q + " " + " ".join(str(m) for m in (query.get("premium_missing") or []))
    else:
        q = str(query or "")
    q_tokens = set(_norm_text(q).split())
    doc = _load(FAILURE_KB, {"schema": 1, "items": []})
    out = []
    for r in (doc.get("items") or []):
        if not isinstance(r, dict):
            continue
        blob = " ".join([str(r.get("cause") or ""), str(r.get("detail") or ""),
                         " ".join(r.get("categories") or []), " ".join(r.get("platforms") or [])])
        toks = set(_norm_text(blob).split()) | {str(r.get("cause") or "").lower()}
        inter = len(q_tokens & toks)
        sim = round(inter / max(1, len(toks | q_tokens)), 3) if q_tokens else 0.0
        if inter <= 0 and not q_tokens:
            continue
        score = round(sim + 0.15 * min(3, int(r.get("count") or 0)), 3)
        out.append({"key": r.get("key"), "cause": r.get("cause"), "detail": r.get("detail"),
                    "count": int(r.get("count") or 0), "match": round(sim, 3), "score": score,
                    "hint": "이전 실패 패턴(%s ×%d): %s" % (r.get("cause"), int(r.get("count") or 0), str(r.get("detail") or "")[:80])})
    out.sort(key=lambda r: -r["score"])
    return out[:limit]


def failure_kb_hints(item) -> dict:
    """새 제작 전 사전 회피 힌트 — 유사 실패 원인 + 회피 문구."""
    try:
        rows = failure_kb_lookup(item, limit=3)
    except Exception:                                            # noqa: BLE001
        rows = []
    hints = [r["hint"] for r in rows if float(r.get("match") or 0) > 0 or int(r.get("count") or 0) >= 2]
    return {"hints": hints[:3], "lookup": rows[:3]}


def failure_kb_stats() -> dict:
    doc = _load(FAILURE_KB, {"schema": 1, "items": []})
    rows = [r for r in (doc.get("items") or []) if isinstance(r, dict)]
    by_cause = {}
    for r in rows:
        c = str(r.get("cause") or "UNKNOWN")
        by_cause[c] = by_cause.get(c, 0) + int(r.get("count") or 0)
    return {"patterns": len(rows), "total": sum(int(r.get("count") or 0) for r in rows),
            "by_cause": by_cause, "top": [{"cause": r.get("cause"), "detail": r.get("detail"),
                                            "count": int(r.get("count") or 0)} for r in rows[:5]]}


# ── 6. 작업 중복 제거 (P11) ───────────────────────────────────────────────────
def _bigrams(text) -> set:
    s = re.sub(r"\s+", "", str(text or "").lower())
    return {s[i:i + 2] for i in range(max(0, len(s) - 1))}


def _dice(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return 2.0 * len(a & b) / (len(a) + len(b))


def _kw_set(item) -> set:
    it = item if isinstance(item, dict) else {}
    out = set(w for w in _norm_text(it.get("title")).split() if len(w) >= 2)
    for t in (it.get("tags") or []):
        out.add(str(t).lower())
    for k in (it.get("keywords") or []):
        out.add(str(k).lower())
    return out


def idea_similarity(a, b) -> dict:
    """제목(bigram)·키워드·의도 유사도 — 제목이 같으면 1.0."""
    ta = re.sub(r"\s+", " ", str((a or {}).get("title") or "").strip().lower())
    tb = re.sub(r"\s+", " ", str((b or {}).get("title") or "").strip().lower())
    if ta and ta == tb:
        return {"score": 1.0, "title": 1.0, "keywords": 1.0, "intent": 1.0}
    title = _dice(_bigrams(ta), _bigrams(tb))
    keywords = _dice(_kw_set(a), _kw_set(b))
    ia = set(str(x).lower() for x in ((a or {}).get("intent_keywords") or [])) | \
        set(_norm_text((a or {}).get("intent")).split())
    ib = set(str(x).lower() for x in ((b or {}).get("intent_keywords") or [])) | \
        set(_norm_text((b or {}).get("intent")).split())
    intent = _dice(ia, ib) if (ia and ib) else None
    if intent is None:
        score = round(0.60 * title + 0.40 * keywords, 3)
    else:
        score = round(0.55 * title + 0.30 * keywords + 0.15 * intent, 3)
    return {"score": score, "title": round(title, 3), "keywords": round(keywords, 3),
            "intent": round(intent, 3) if intent is not None else None}


def dedupe_idea(item, existing, *, threshold: float = 0.78) -> dict:
    """작업 중복 제거 — 기존 산출물·대기열과 유사도 비교 → 중복이면 제작 차단 + 기존 결과 재사용."""
    best, match = 0.0, None
    for ex in (existing or []):
        if not isinstance(ex, dict) or not (ex.get("title") or ex.get("id")):
            continue
        sim = idea_similarity(item, ex)["score"]
        if sim > best:
            best, match = sim, ex
    dup = best >= float(threshold)
    mst = str((match or {}).get("status") or "")
    return {"ok": True, "duplicate": dup, "score": round(best, 3), "match_id": (match or {}).get("id") or "",
            "match_title": str((match or {}).get("title") or "")[:60], "match_status": mst,
            "reuse": bool(dup and mst in ("완료", "대기", "대기(피클검수)", "승인대기")),
            "threshold": threshold,
            "hint": ("중복 — 기존 결과(%s)를 재사용한다" % ((match or {}).get("id") or "")) if dup else "새 제작 가능"}


# ── 4·5. 수명주기 + 자동 폐기/중단 Gate (P12) ────────────────────────────────
def _listed_ts(item) -> float | None:
    it = item or {}
    return _parse_ts(it.get("listed_at") or it.get("done_at") or it.get("published_at") or it.get("publish_url_time"))


def _listed_of(item) -> bool:
    it = item or {}
    return bool(_listed_ts(it) or str(it.get("status") or "") == "완료" or it.get("publish_url"))


def lifecycle_stage(item, *, now=None) -> dict:
    """제품 수명주기 단계 계산 — NEW → TEST → LISTED → SELLING → GROWING → STAGNANT → IMPROVE → RETIRED."""
    it = item if isinstance(item, dict) else {}
    n_ts = _now(now).timestamp()
    cur = str(it.get("lifecycle_stage") or "").upper()
    status = str(it.get("status") or "")
    created = _parse_ts(it.get("created_at"))
    listed = _listed_ts(it)
    age_d = (n_ts - created) / 86400.0 if created else 0.0
    listed_d = (n_ts - listed) / 86400.0 if listed else None
    sales = int(_num(it.get("sales") if it.get("sales") is not None else it.get("sales_count"), 0) or 0)
    sales_7d = int(_num(it.get("sales_7d"), 0) or 0)
    sales_prev = int(_num(it.get("sales_prev_7d"), 0) or 0)
    views = int(_num(it.get("views") if it.get("views") is not None else it.get("impressions"), 0) or 0)
    last_sale = _parse_ts(it.get("last_sale_at"))
    since_sale_d = (n_ts - last_sale) / 86400.0 if last_sale else None

    if it.get("retired") is True or cur == "RETIRED" or status in ("폐기", "종결"):
        return {"ok": True, "stage": "RETIRED", "reason": "폐기·종결"}
    if not _listed_of(it):
        if cur in ("NEW", "TEST"):
            return {"ok": True, "stage": cur, "reason": "제작·검수 단계 유지"}
        return {"ok": True, "stage": "NEW" if age_d < 1 else "TEST",
                "reason": "미입점 — %s" % ("신규 생성" if age_d < 1 else "제작·검수 중")}
    if sales <= 0:
        if (listed_d is not None and listed_d >= 14) or (views >= 300 and listed_d is not None and listed_d >= 7):
            if cur == "IMPROVE" and int(_num(it.get("improve_attempts"), 0) or 0) > 0:
                return {"ok": True, "stage": "IMPROVE", "reason": "개선 시도 중"}
            return {"ok": True, "stage": "STAGNANT", "reason": "입점 %d일·노출 %d·판매 0" % (int(listed_d or 0), views)}
        return {"ok": True, "stage": "LISTED", "reason": "입점 직후 — 성과 관찰"}
    # sales > 0
    if (sales_7d > sales_prev and sales_7d > 0) or sales >= 10:
        return {"ok": True, "stage": "GROWING", "reason": "판매 증가(최근 7일 %d > 이전 %d)" % (sales_7d, sales_prev)}
    if since_sale_d is not None and since_sale_d >= 14:
        return {"ok": True, "stage": "STAGNANT", "reason": "마지막 판매 후 %d일" % int(since_sale_d)}
    if cur == "STAGNANT" and int(_num(it.get("improve_attempts"), 0) or 0) > 0:
        return {"ok": True, "stage": "IMPROVE", "reason": "개선 시도 중"}
    return {"ok": True, "stage": "SELLING", "reason": "판매 중"}


def lifecycle_transition(item, *, now=None) -> dict:
    """수명주기 전이 적용 — 카드에 lifecycle_stage 를 기록하고 바뀐 경우 이력에 남긴다(추가형)."""
    it = item if isinstance(item, dict) else {}
    prev = str(it.get("lifecycle_stage") or "").upper()
    got = lifecycle_stage(it, now=now)
    new = got["stage"]
    it["lifecycle_stage"] = new
    it["lifecycle_reason"] = got["reason"]
    if new != prev:
        hist = list(it.get("lifecycle_history") or [])
        hist.append({"at": _iso(now), "from": prev or "", "to": new, "reason": got["reason"]})
        it["lifecycle_history"] = hist[-12:]
    return {"ok": True, "stage": new, "previous": prev, "changed": bool(new != prev), "reason": got["reason"]}


def auto_retire_gate(item, *, now=None) -> dict:
    """자동 폐기/중단 Gate — 기간·노출 대비 무성과 제품을 중단/폐기한다(살아있는 판매 상품은 건드리지 않는다)."""
    it = item if isinstance(item, dict) else {}
    n_ts = _now(now).timestamp()
    st = lifecycle_stage(it, now=now)["stage"]
    listed = _listed_ts(it)
    listed_d = (n_ts - listed) / 86400.0 if listed else None
    sales = int(_num(it.get("sales") if it.get("sales") is not None else it.get("sales_count"), 0) or 0)
    views = int(_num(it.get("views") if it.get("views") is not None else it.get("impressions"), 0) or 0)
    max_days = int(_num(os.environ.get("NH_RETIRE_DAYS"), 45) or 45)
    reasons = []
    if st == "RETIRED":
        reasons.append("이미 폐기")
    elif listed_d is not None and sales <= 0:
        if listed_d >= max_days:
            reasons.append("입점 %d일·판매 0 (기준 %d일)" % (int(listed_d), max_days))
        if views >= 1000 and listed_d >= 7:
            reasons.append("노출 %d회 대비 판매 0" % views)
    retire = bool(reasons) and st != "RETIRED"
    return {"ok": True, "retire": bool(retire), "stop": bool(retire), "stage": st,
            "reasons": reasons, "reason": "; ".join(reasons)[:160],
            "rule": "입점 후 %d일 판매 0 또는 노출 1000+ 대비 판매 0 → 자동 중단/폐기. 판매 중 상품은 유지." % max_days}


def retire_categories(items, *, now=None) -> dict:
    """카테고리 단위 자동 중단 후보 — 입점 3건+ · 판매 0 · 입점 후 평균 30일+ 인 카테고리."""
    n_ts = _now(now).timestamp()
    stat = {}
    for x in (items or []):
        if not isinstance(x, dict):
            continue
        cat = str(x.get("category") or "")
        if not cat:
            continue
        row = stat.setdefault(cat, {"listed": 0, "sales": 0, "old_days": 0})
        if _listed_of(x):
            row["listed"] += 1
            row["sales"] += int(_num(x.get("sales"), 0) or 0)
            lt = _listed_ts(x)
            if lt and (n_ts - lt) / 86400.0 >= 30:
                row["old_days"] += 1
    stop = [c for c, r in stat.items() if r["listed"] >= 3 and r["sales"] == 0 and r["old_days"] >= 3]
    return {"ok": True, "stop_categories": stop, "by_category": stat,
            "rule": "입점 3건 이상·판매 0·입점 30일 이상인 카테고리는 신규 생산 중단 후보"}


# ── 7. 성공기억 (P11) ─────────────────────────────────────────────────────────
def _title_pattern(title: str) -> str:
    t = str(title or "").strip()
    # 숫자·브랜드 고유어를 자리표시로 바꿔 패턴화 — "2027 연말정산 준비 — 7가지 체크리스트" → "{연도} 연말정산 준비 — {수}가지 체크리스트"
    t = re.sub(r"\d{4}", "{연도}", t)
    t = re.sub(r"\d+", "{수}", t)
    return t[:120]


def _cta_pattern(item) -> str:
    it = item or {}
    cta = it.get("cta")
    if isinstance(cta, list) and cta and isinstance(cta[0], dict):
        return str(cta[0].get("label") or "cta")[:40] + " → " + str(cta[0].get("url") or "")[:80]
    return str(it.get("link") or it.get("funnel_url") or "")[:100]


def _structure_of(body: str) -> list:
    heads = re.findall(r"^\s{0,3}#{1,3}\s*(.+)$", str(body or ""), flags=re.M)
    return [h.strip()[:40] for h in heads[:8]]


def success_memory_record(item, outcome=None, *, now=None) -> dict:
    """성과가 확인된 상품의 패턴(제목·구성·가격·플랫폼·CTA)을 저장 — 다음 제작 시 자동 참조."""
    it = item if isinstance(item, dict) else {}
    if not it.get("title") and not it.get("id"):
        return {"ok": False, "error": "item_required"}
    oc = outcome if isinstance(outcome, dict) else {}
    title = str(it.get("title") or "")[:120]
    key = hashlib.sha1((title + "|" + str(it.get("platform_key") or it.get("platform") or "")).encode("utf-8")).hexdigest()[:12]
    with _LOCK:
        doc = _load(SUCCESS_MEM, {"schema": 1, "items": []})
        rows = [r for r in (doc.get("items") or []) if isinstance(r, dict)]
        row = next((r for r in rows if r.get("key") == key), None)
        entry = {
            "key": key, "title": title, "title_pattern": _title_pattern(title),
            "platform": str(it.get("platform_key") or it.get("platform") or ""),
            "category": str(it.get("category") or ""),
            "price_krw": float(_num(it.get("price_krw") if it.get("price_krw") is not None else it.get("price"), 0) or 0),
            "cta_pattern": _cta_pattern(it), "structure": _structure_of(str(it.get("body") or "")),
            "sales": int(_num(oc.get("sales") if oc.get("sales") is not None else it.get("sales"), 0) or 0),
            "revenue_krw": float(_num(oc.get("revenue") or it.get("revenue"), 0) or 0),
            "job_id": str(it.get("job_id") or ""), "at": _iso(now), "wins": 1,
        }
        if row is None:
            rows.append(entry)
        else:
            row.update({k: v for k, v in entry.items() if k not in ("wins",)})
            row["wins"] = int(row.get("wins") or 1) + 1
        doc["items"] = sorted(rows, key=lambda r: (-int(r.get("wins") or 0), -int(r.get("sales") or 0)))[:400]
        doc["updated"] = _iso(now)
        _save(SUCCESS_MEM, doc)
    return {"ok": True, "key": key, "entry": entry}


def success_memory_lookup(item, *, limit: int = 5) -> list:
    """성공 패턴 조회 — 같은 카테고리/플랫폼 우선 + 제목 유사도."""
    it = item if isinstance(item, dict) else {}
    cat = str(it.get("category") or "")
    plat = str(it.get("platform_key") or it.get("platform") or "")
    doc = _load(SUCCESS_MEM, {"schema": 1, "items": []})
    out = []
    for r in (doc.get("items") or []):
        if not isinstance(r, dict):
            continue
        score = 0.0
        if cat and str(r.get("category") or "") == cat:
            score += 0.5
        if plat and str(r.get("platform") or "") == plat:
            score += 0.3
        sim = idea_similarity(it, {"title": r.get("title_pattern") or r.get("title") or ""})["score"] if (it.get("title")) else 0.0
        score = round(score + 0.2 * sim + 0.05 * min(4, int(r.get("wins") or 0)), 3)
        if score <= 0:
            continue
        out.append({"key": r.get("key"), "title": r.get("title"), "title_pattern": r.get("title_pattern"),
                    "platform": r.get("platform"), "category": r.get("category"),
                    "price_krw": r.get("price_krw"), "cta_pattern": r.get("cta_pattern"),
                    "structure": r.get("structure"), "sales": r.get("sales"), "wins": r.get("wins"),
                    "match": score})
    out.sort(key=lambda r: -r["match"])
    return out[:limit]


def success_memory_hints(item) -> dict:
    rows = success_memory_lookup(item, limit=3)
    hints = []
    for r in rows:
        hints.append("성공 패턴: 제목 '%s' · %s · %s · 판매 %s" % (
            r.get("title"), r.get("platform") or "", r.get("category") or "", r.get("sales") or 0))
    return {"hints": hints, "patterns": rows}


# ── 8. A/B 실험 (P14) ─────────────────────────────────────────────────────────
def ab_variant_for(key) -> str:
    """결정적 A/B 배정 — 같은 job_id 는 항상 같은 변형(재현 가능)."""
    h = int(hashlib.sha1(str(key or "").encode("utf-8")).hexdigest()[:8], 16)
    return AB_VARIANTS[h % len(AB_VARIANTS)]


def ab_create(exp_id: str, variants: list, *, item_id: str = "", metric: str = "ctr", now=None) -> dict:
    """A/B 실험 등록 — 변형(제목·설명·가격·CTA)을 기록한다."""
    vs = []
    for i, v in enumerate(variants or []):
        if isinstance(v, dict):
            vs.append({"key": str(v.get("key") or AB_VARIANTS[i % len(AB_VARIANTS)])[:8],
                       "title": str(v.get("title") or "")[:160], "desc": str(v.get("desc") or "")[:400],
                       "price_krw": v.get("price_krw"), "cta": str(v.get("cta") or "")[:120]})
        elif v is not None:
            vs.append({"key": AB_VARIANTS[i % len(AB_VARIANTS)], "title": str(v)[:160]})
    if len(vs) < 2:
        return {"ok": False, "error": "need_two_variants"}
    with _LOCK:
        doc = _load(AB_FILE, {"schema": 1, "experiments": {}})
        exps = doc.setdefault("experiments", {})
        if exp_id in exps:
            return {"ok": True, "exists": True, "experiment": exps[exp_id]}
        exp = {"id": exp_id, "item_id": str(item_id or ""), "metric": str(metric or "ctr"),
               "variants": vs, "results": {v["key"]: {"n": 0, "sum": 0.0} for v in vs},
               "created_at": _iso(now), "winner": None}
        exps[exp_id] = exp
        doc["updated"] = _iso(now)
        _save(AB_FILE, doc)
    return {"ok": True, "experiment": exp}


def ab_record(exp_id: str, variant_key: str, value: float, *, now=None) -> dict:
    """A/B 변형 1건 성과 기록(예: 클릭 1=성공, 또는 CTR 값)."""
    with _LOCK:
        doc = _load(AB_FILE, {"schema": 1, "experiments": {}})
        exp = (doc.get("experiments") or {}).get(exp_id)
        if not isinstance(exp, dict):
            return {"ok": False, "error": "experiment_not_found"}
        k = str(variant_key)
        if k not in (exp.get("results") or {}):
            return {"ok": False, "error": "variant_not_found", "variants": list((exp.get("results") or {}).keys())}
        r = exp["results"][k]
        r["n"] = int(r.get("n") or 0) + 1
        try:
            r["sum"] = float(r.get("sum") or 0.0) + float(value or 0)
        except Exception:                                        # noqa: BLE001
            pass
        r["mean"] = round(r["sum"] / r["n"], 4) if r["n"] else 0.0
        exp["updated_at"] = _iso(now)
        _save(AB_FILE, doc)
    return {"ok": True, "experiment": exp_id, "variant": k, "result": r}


def ab_choose(exp, *, min_n: int = 2) -> dict:
    """성과 우수안 선택 — 표본 min_n 이상 변형 중 평균 최고. 동률·표본 부족이면 보류(None)."""
    e = exp if isinstance(exp, dict) else {}
    rows = []
    for k, r in (e.get("results") or {}).items():
        n = int((r or {}).get("n") or 0)
        mean = float((r or {}).get("sum") or 0.0) / n if n else 0.0
        rows.append({"variant": k, "n": n, "mean": round(mean, 4)})
    rows.sort(key=lambda r: (-r["mean"], -r["n"]))
    ready = [r for r in rows if r["n"] >= min_n]
    if len(ready) < 2:
        return {"ok": True, "winner": None, "reason": "표본 부족(min_n=%d)" % min_n, "rows": rows}
    top, second = ready[0], ready[1]
    if abs(top["mean"] - second["mean"]) < 1e-9:
        return {"ok": True, "winner": None, "reason": "동률", "rows": rows}
    uplift = round((top["mean"] - second["mean"]) / second["mean"] * 100.0, 1) if second["mean"] else None
    return {"ok": True, "winner": top["variant"], "Leader": top, "runner_up": second,
            "uplift_pct": uplift, "rows": rows}


def ab_experiment_for(item, *, card_id: str = "") -> dict:
    """카드용 A/B 배정 — 변형이 아이템에 있으면 실험을 등록한다."""
    it = item if isinstance(item, dict) else {}
    base_key = str(it.get("job_id") or card_id or it.get("id") or "")
    variant = ab_variant_for(base_key)
    exp_id = "ab-" + hashlib.sha1(base_key.encode("utf-8")).hexdigest()[:8]
    out = {"experiment_id": exp_id, "variant": variant, "metric": str(it.get("ab_metric") or "ctr")}
    variants = it.get("variants") if isinstance(it.get("variants"), list) else None
    if variants and len(variants) >= 2:
        r = ab_create(exp_id, variants, item_id=str(it.get("id") or card_id or ""), metric=out["metric"])
        out["registered"] = bool(r.get("ok"))
        if r.get("experiment"):
            out["variants"] = [v.get("key") for v in r["experiment"].get("variants") or []]
    return out


# ── 9. Dead-End Detector (P12) ────────────────────────────────────────────────
def dead_end_check(item, *, attempts: int | None = None, now=None) -> dict:
    """무한 재시도 차단 — 3회 실패 → 원인 재분석 강제, 5회 실패 → 자동 보류/폐기."""
    it = item if isinstance(item, dict) else {}
    if attempts is None:
        attempts = int(_num(it.get("rework_attempts") if it.get("rework_attempts") is not None else it.get("retry_count"), 0) or 0)
    attempts = int(attempts or 0)
    th = {"reanalyze_at": DEAD_END_REANALYZE, "retire_at": DEAD_END_RETIRE}
    if attempts >= DEAD_END_RETIRE:
        return {"ok": True, "attempts": attempts, "action": "HOLD_OR_RETIRE", "retire": True,
                "force_reanalyze": True, "reanalyze": True, "thresholds": th,
                "reason": "%d회 실패 — 무한 재시도 차단: 자동 보류/폐기" % attempts}
    if attempts >= DEAD_END_REANALYZE:
        return {"ok": True, "attempts": attempts, "action": "FORCE_REANALYZE", "retire": False,
                "force_reanalyze": True, "reanalyze": True, "thresholds": th,
                "reason": "%d회 실패 — 원인 재분석 강제(같은 방법 재시도 금지)" % attempts}
    return {"ok": True, "attempts": attempts, "action": "CONTINUE", "retire": False,
            "force_reanalyze": False, "reanalyze": False, "thresholds": th, "reason": ""}


# ── 10. 수익률 기반 공장 재편성 (P15) ─────────────────────────────────────────
def recommend_factory_reallocation(factory_stats, *, top_n: int = 2) -> dict:
    """6공장 성과 비교 → 고수익 트랙으로 자원 재배분 추천(작업당 예상수익 기준 · 추정치)."""
    raw = factory_stats.get("factories") if isinstance(factory_stats, dict) else factory_stats
    rows = []
    for r in (raw or []):
        if not isinstance(r, dict):
            continue
        jobs = float(_num(r.get("jobs") if r.get("jobs") is not None else
                          (r.get("produced") if r.get("produced") is not None else r.get("today_produced")), 0) or 0)
        expected = float(_num(r.get("expected") if r.get("expected") is not None else r.get("expected_value"), 0) or 0)
        published = float(_num(r.get("published") if r.get("published") is not None else r.get("today_published"), 0) or 0)
        y = round(expected / jobs, 2) if jobs > 0 else 0.0
        rows.append({"no": r.get("no"), "name": r.get("name") or "", "jobs": jobs, "expected": expected,
                     "published": published, "yield_per_job": y, "available": bool(r.get("available", True))})
    out = {"ok": True, "rows": rows, "reallocation": [], "from": "", "to": "", "why": "", "build": FI_BUILD}
    avail = [x for x in rows if x["available"]]
    work = [x for x in avail if x["jobs"] > 0 or x["published"] > 0]
    if len(avail) < 2 or len(work) < 2:
        out["note"] = "실적이 쌓인 공장이 2개 미만 — 재배분 보류"
        return out
    hi = max(work, key=lambda x: (x["yield_per_job"], x["published"]))
    lo = min(work, key=lambda x: (x["yield_per_job"], x["published"]))
    out["to"], out["from"] = hi["name"], lo["name"]
    if hi["no"] != lo["no"] and hi["yield_per_job"] > 0 and (lo["yield_per_job"] == 0 or hi["yield_per_job"] >= lo["yield_per_job"] * 1.5):
        why = "작업당 예상수익 %s원(%s) vs %s원(%s)" % (int(hi["yield_per_job"]), hi["name"], int(lo["yield_per_job"]), lo["name"])
        out["reallocation"] = [{"from": lo["name"], "to": hi["name"], "why": why}]
        out["why"] = why
        if top_n > 1 and len(work) >= 3:
            rest = [x for x in work if x["no"] not in (hi["no"], lo["no"])]
            hi2 = max(rest, key=lambda x: (x["yield_per_job"], x["published"]))
            lo2 = min(rest, key=lambda x: (x["yield_per_job"], x["published"]))
            if hi2["no"] != lo2["no"] and hi2["yield_per_job"] > 0 and (
                    lo2["yield_per_job"] == 0 or hi2["yield_per_job"] >= lo2["yield_per_job"] * 1.5):
                out["reallocation"].append({"from": lo2["name"], "to": hi2["name"],
                                            "why": "작업당 예상수익 %s원(%s) vs %s원(%s)" % (
                                                int(hi2["yield_per_job"]), hi2["name"], int(lo2["yield_per_job"]), lo2["name"])})
    out["rule"] = "작업당 예상수익(expected_value/jobs — 추정치, actual_revenue 아님) 비교 → 고수익 트랙으로 자원 재배분"
    return out


# ── 요약 (대시보드·대기열 상태에 기록) ────────────────────────────────────────
def summary(items) -> dict:
    """대기열 카드들의 지능 지표 요약 — 수명주기 분포·A/B 변형·노출 위험·KB 규모."""
    its = [x for x in (items or []) if isinstance(x, dict)]
    lc, ab, tiers = {}, {}, {}
    for x in its:
        st = str(x.get("lifecycle_stage") or "")
        if st:
            lc[st] = lc.get(st, 0) + 1
        v = str(x.get("ab_variant") or "")
        if v:
            ab[v] = ab.get(v, 0) + 1
        t = str(x.get("quality_tier") or "")
        if t:
            tiers[t] = tiers.get(t, 0) + 1
    # 🧬 Captain AI ULTIMATE — 10대 실행 Engine ROI (추가형 · 실패해도 요약은 계속)
    engines, ub_build = [], ""
    try:
        import ultimate_brain as UB
        engines = UB.engine_metrics(its)
        ub_build = UB.UB_BUILD
    except Exception:                                    # noqa: BLE001
        engines = []
    return {"build": FI_BUILD, "count": len(its), "lifecycle": lc, "ab_variants": ab,
            "quality_tiers": tiers, "retired": sum(1 for x in its if x.get("retired") or x.get("lifecycle_stage") == "RETIRED"),
            "needs_reanalysis": sum(1 for x in its if x.get("needs_reanalysis")),
            "failure_kb": failure_kb_stats(),
            "success_memory_count": len((_load(SUCCESS_MEM, {"items": []}).get("items") or [])),
            "engines": engines, "ultimate_build": ub_build,
            "rule": "입점확률·판매확률·수명주기·실패KB·성공기억·A/B·Dead-End — 추정치이며 actual_revenue 와 분리"}


if __name__ == "__main__":                                  # 수동 점검용
    import sys
    print(json.dumps({"build": FI_BUILD, "failure_kb": failure_kb_stats()}, ensure_ascii=False, indent=1))
    sys.exit(0)
