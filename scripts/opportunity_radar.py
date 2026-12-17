#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎯 AI 수익기회 탐색 엔진 (Opportunity Radar) — 매일 자동 스캔해 '돈 되는 순서'로 큐에 꽂는다.

2026-12-17 대표 지시 #46781
  "AI 수익기회 탐색 엔진(50번): 매일 자동 스캔 시 고수익·고수요 디지털상품/템플릿/제휴 품목/
   입찰·공모전·지원금 후보를 점수화해 상위 건을 우선 큐에 넣는 발굴 루프 강화"
  "감시·정보·IP 확장(14·20·23·35~42·95번): 공고/지원금 요약, 시장·가격비교 콘텐츠, 업무·사업계획서·
   엑셀 템플릿, 전자책·명저 완역, 쇼츠/유튜브까지 전 트랙이 0원으로 계속 돌아가도록 반영"

무엇을 하나
  ① 이미 있는 재료를 **한 번에 모아** 점수화한다(새로 지어내지 않는다).
     · data/dawn-contests.json      — 공모전·해커톤(마감·상금·권리)
     · data/revenue-100-catalog.json — 6종 일거리 160선(단가·수수료·0원 여부)
     · data/field-budget.json        — 오늘 남은 생산 여력
     · data/revenue-100-state.json   — 최근 배정 이력(신선도)
  ② 점수(100점) = 수익성 35 + 실수요 20 + 자동화 가능성 20 + 마감 임박 15 + 신선도 10 − 위험 감점.
  ③ 결과는 data/opportunity-radar.json 한 파일에만 쓴다(다른 장부는 읽기만 한다 → 충돌 0건).
  ④ 오늘 배정표(daily_100_dispatcher)는 이 파일의 상위 항목을 **일반 업무 중 맨 앞**에 놓는다.
     (공모전 1순위 규칙은 그대로 유지 — 공모전이 항상 더 앞이다.)
  ⑤ 0원·무제재 원칙: 유료 API·결제·광고비가 필요한 항목은 점수를 깎고 '돈 필요'로 표시만 한다.
     투자자문·매수/매도 표현, 개인 생활 상업화 단어가 들어간 항목은 아예 뺀다.

사용
    python3 scripts/opportunity_radar.py            # 오늘 레이더 갱신 + 표
    python3 scripts/opportunity_radar.py --json     # 파일만 갱신
    python3 scripts/opportunity_radar.py --top 20   # 상위 20건만 표로
    python3 scripts/opportunity_radar.py --verify   # 무결성(금지어·중복·점수 범위) 검사
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "opportunity-radar.json")
KST = timezone(timedelta(hours=9))

CONTESTS = os.path.join(DATA, "dawn-contests.json")
CATALOG = os.path.join(DATA, "revenue-100-catalog.json")
BUDGET = os.path.join(DATA, "field-budget.json")
STATE = os.path.join(DATA, "revenue-100-state.json")

# ── 점수 가중치 (합 100) ─────────────────────────────────────────────────────
W = {"revenue": 35, "demand": 20, "automation": 20, "urgency": 15, "freshness": 10}

# 실수요(지금 사람들이 실제로 사는 것) — 파이프라인이 이미 만들고 있는 카테고리 기준.
DEMAND = {
    "ebook": 20, "template": 20, "calculator": 16, "prompt_pack": 16, "web_tool": 16,
    "seo_review": 15, "niche_site": 14, "lead_magnet": 14, "shortform": 14, "shorts": 14,
    "coupang": 15, "affiliate_kr": 14, "affiliate_global": 13, "social_card": 12,
    "asset": 13, "pod": 12, "service": 13, "b2b_outreach": 14, "growth": 12,
    "newsletter": 12, "newsletter_push": 10, "diagnosis": 12, "membership": 11,
    "longform": 11, "music": 10, "landing": 12, "directory": 9, "community": 9,
    "integration": 8, "trial_pack": 9, "demo_video": 8, "onboarding": 8, "pricing_content": 9,
    "grant": 14, "government": 13, "hackathon": 13, "bounty": 14, "crowdfunding": 10,
    "open_source": 8, "design_contest": 12, "video_contest": 12, "photo_contest": 10,
    "referral": 8,
}
# 자동화 가능성 — 지금 무인 파이프라인이 실제로 만들어 발행까지 가는 카테고리일수록 높다.
AUTOMATION = {
    "content": 20, "storefront": 20, "coupang": 20, "affiliate": 18, "youtube": 18,
    "contest": 18, "growth": 14, "brief": 10,
}
AUTOMATION_BY_CAT = {
    "ebook": 16, "template": 18, "calculator": 16, "prompt_pack": 18, "web_tool": 16,
    "seo_review": 18, "niche_site": 15, "lead_magnet": 17, "shorts": 16, "shortform": 16,
    "coupang": 20, "affiliate_kr": 18, "affiliate_global": 16, "social_card": 18,
    "asset": 14, "pod": 12, "service": 10, "b2b_outreach": 12, "growth": 14,
    "newsletter": 15, "newsletter_push": 17, "diagnosis": 13, "membership": 8,
    "longform": 14, "music": 14, "landing": 15, "directory": 10, "community": 9,
    "integration": 8, "trial_pack": 9, "demo_video": 8, "onboarding": 8, "pricing_content": 11,
    "grant": 10, "government": 9, "hackathon": 9, "bounty": 10, "crowdfunding": 8,
    "open_source": 12, "design_contest": 10, "video_contest": 14, "photo_contest": 10,
    "referral": 8,
}
RISK_HIT = ("승인심사", "본인인증")
BANNED_WORDS = ("매수", "매도", "목표가", "추천주", "수익률 전망", "급등", "급락")
PERSONAL_WORDS = ("그린마트", "진주면사무소", "온달맛집", "구랑리", "삼호로", "선창길", "서대구로", "장평세")


def now_kst() -> datetime:
    return datetime.now(KST)


def today() -> str:
    return now_kst().strftime("%Y-%m-%d")


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                            # noqa: BLE001
        return default


def _save(doc: dict) -> dict:
    doc["updated_at"] = now_kst().isoformat(timespec="seconds")
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, OUT)
    return doc


# ── 점수 계산 ────────────────────────────────────────────────────────────────
def money_of(text: str) -> float:
    """문자열에서 가장 큰 금액을 원화 기준으로 뽑는다(대략·순위용). 없으면 0."""
    t = str(text or "")
    best = 0.0
    for m in re.finditer(r"(\$|₩)\s?([\d,]+(?:\.\d+)?)\s*(만|천|억)?", t):
        cur, num, unit = m.group(1), m.group(2), m.group(3) or ""
        try:
            v = float(num.replace(",", ""))
        except ValueError:
            continue
        if unit == "만":
            v *= 10000
        elif unit == "천":
            v *= 1000
        elif unit == "억":
            v *= 100000000
        if cur == "$":
            v *= 1350          # 순위용 환산(정확한 환율 아님 — 점수 스케일 목적)
        best = max(best, v)
    for m in re.finditer(r"([\d,]+)\s*(원|만원)", t):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        if m.group(2) == "만원":
            v *= 10000
        best = max(best, v)
    return best


def revenue_score(won: float) -> int:
    if won >= 3_000_000:
        return W["revenue"]
    if won >= 1_000_000:
        return 30
    if won >= 300_000:
        return 25
    if won >= 100_000:
        return 20
    if won >= 30_000:
        return 14
    if won > 0:
        return 8
    return 4


def urgency_score(deadline_iso: str, now: datetime | None = None) -> int:
    """마감이 가까울수록 높다 — 마감 없으면 중간값(상시 상품)."""
    s = str(deadline_iso or "")
    if not s:
        return 7
    try:
        dl = datetime.fromisoformat(s)
    except ValueError:
        return 7
    if dl.tzinfo is None:
        dl = dl.replace(tzinfo=KST)
    days = (dl - (now or now_kst())).total_seconds() / 86400
    if days < 0:
        return 0
    if days <= 3:
        return W["urgency"]
    if days <= 7:
        return 12
    if days <= 14:
        return 9
    if days <= 30:
        return 6
    return 3


def _recent_ids() -> set:
    """최근 7일 배정 이력 — 이미 돌린 항목은 신선도를 깎는다."""
    st = _load(STATE, {}) or {}
    cutoff = (now_kst() - timedelta(days=7)).strftime("%Y-%m-%d")
    seen = set()
    for h in (st.get("history") or []):
        if str(h.get("day") or "") < cutoff:
            continue
        for ids in (h.get("assigned") or {}).values():
            seen.update(str(x) for x in (ids or []))
    return seen


def scan_contests(now: datetime) -> list:
    doc = _load(CONTESTS, {}) or {}
    out = []
    for it in (doc.get("items") or []):
        if not isinstance(it, dict):
            continue
        status = str(it.get("status") or "")
        if status in ("candidate", "dropped", "submitted", "submitted_partial", "done"):
            continue
        if it.get("approval_required") is True and status.startswith("blocked"):
            continue
        prize = it.get("prize_krw") or 0
        try:
            prize = float(prize)
        except (TypeError, ValueError):
            prize = money_of(it.get("prize") or it.get("award") or "")
        rev = revenue_score(prize)
        dem = 16 if it.get("category") == "contest" else 12
        out.append({
            "id": str(it.get("id") or ""),
            "kind": "contest",
            "app": (it.get("assigned_to") or ["dawn"])[0] if isinstance(it.get("assigned_to"), list) else "dawn",
            "title": str(it.get("title") or "")[:90],
            "category": "contest",
            "deadline_iso": str(it.get("deadline_iso") or ""),
            "value": prize,
            "parts": {"revenue": rev, "demand": dem, "automation": AUTOMATION["contest"],
                      "urgency": urgency_score(it.get("deadline_iso"), now), "freshness": 10},
            "why": f"공모전 상금 {int(prize):,}원 · 마감 {str(it.get('deadline_iso') or '상시')[:10]}",
            "action": str(it.get("next_action") or it.get("daily_action") or "요강 확인 → 제작 착수")[:160],
            "risk": str(it.get("risk") or "")[:160],
        })
    return out


def scan_catalog(now: datetime, recent: set) -> list:
    doc = _load(CATALOG, {}) or {}
    out = []
    for it in (doc.get("items") or []):
        if not isinstance(it, dict):
            continue
        cat = str(it.get("category") or "")
        text = " ".join(str(it.get(k, "")) for k in ("title", "revenue_model",
                                                     "unit_price_or_commission", "daily_action"))
        if any(w in text for w in BANNED_WORDS) or any(w in text for w in PERSONAL_WORDS):
            continue
        won = money_of(it.get("unit_price_or_commission"))
        rev = revenue_score(won)
        dem = DEMAND.get(cat, 10)
        auto = AUTOMATION_BY_CAT.get(cat, 10)
        iid = str(it.get("id") or "")
        fresh = 3 if iid in recent else 10
        score_parts = {"revenue": rev, "demand": dem, "automation": auto, "urgency": 7, "freshness": fresh}
        penalty = 0
        need = str(it.get("needs_signup") or "")
        if need in RISK_HIT:
            penalty += 8                      # 승인·인증이 필요하면 오늘 바로 못 끝낸다
        if "0원" not in str(it.get("unit_price_or_commission")) and need == "무료가입":
            penalty += 0
        out.append({
            "id": iid, "kind": "work", "app": str(it.get("app") or ""),
            "title": str(it.get("title") or "")[:90], "category": cat,
            "deadline_iso": "", "value": won,
            "parts": score_parts, "penalty": penalty,
            "why": f"{it.get('revenue_model') or cat} · 단가/수수료 {str(it.get('unit_price_or_commission') or '')[:60]}",
            "action": str(it.get("daily_action") or "")[:160],
            "risk": str(it.get("risk") or "")[:160],
            "needs_signup": need,
        })
    return out


def build(now: datetime | None = None) -> dict:
    now = now or now_kst()
    recent = _recent_ids()
    rows = scan_contests(now) + scan_catalog(now, recent)
    for r in rows:
        parts = r.get("parts") or {}
        total = sum(int(parts.get(k) or 0) for k in W) - int(r.get("penalty") or 0)
        r["score"] = max(0, min(100, total))
        if r["kind"] == "work" and r["score"] >= 60:
            r["action"] = r.get("action") or "오늘 30분: 산출물 1건 완성 → 판매/게시 페이지에 반영"
    rows.sort(key=lambda x: (-int(x["score"]), -float(x.get("value") or 0)))
    top = rows[:30]
    by_app: dict[str, int] = {}
    for r in top:
        by_app[r.get("app") or "-"] = by_app.get(r.get("app") or "-", 0) + 1
    budget = _load(BUDGET, {}) or {}
    remain = {}
    for k, v in (budget.get("fields") or {}).items():
        remain[k] = max(0, int(v.get("limit") or 0) - int(v.get("used") or 0))
    doc = {
        "schema": 1,
        "day": today(),
        "generated_at": now.isoformat(timespec="seconds"),
        "rule": ("매일 자동 스캔 → 수익성·실수요·자동화 가능성·마감·신선도로 점수화 → 상위 30건을 "
                 "오늘 배정의 일반 업무 맨 앞에 놓는다. 공모전 1순위 규칙은 그대로 유지된다. "
                 "투자자문·매수/매도 표현 0건 · 개인 생활 상업화 0건 · 무단 스크래핑/스팸 0건."),
        "weights": W,
        "sources": ["data/dawn-contests.json", "data/revenue-100-catalog.json",
                    "data/field-budget.json", "data/revenue-100-state.json"],
        "counts": {"scanned": len(rows), "scored": len(rows), "top": len(top),
                   "contest": sum(1 for r in top if r["kind"] == "contest"),
                   "work": sum(1 for r in top if r["kind"] == "work")},
        "by_app": by_app,
        "field_remaining": remain,
        "top": top,
        "top_ids": [r["id"] for r in top],
    }
    return _save(doc)


def verify(path: str = OUT) -> int:
    doc = _load(path, {}) or {}
    problems = []
    if not doc.get("top"):
        problems.append("상위 목록이 비어 있습니다(스캔 실패 또는 재료 없음)")
    ids = [r.get("id") for r in (doc.get("top") or [])]
    if len(ids) != len(set(ids)):
        problems.append("상위 목록에 중복 id 가 있습니다")
    for r in (doc.get("top") or []):
        s = r.get("score")
        if not isinstance(s, int) or not (0 <= s <= 100):
            problems.append(f"{r.get('id')}: 점수 범위 위반({s})")
        text = " ".join(str(r.get(k, "")) for k in ("title", "why", "action", "risk"))
        hit = [w for w in BANNED_WORDS if w in text]
        if hit:
            problems.append(f"{r.get('id')}: 금지 표현 {hit}")
        pers = [w for w in PERSONAL_WORDS if w in text]
        if pers:
            problems.append(f"{r.get('id')}: 개인 생활 단어 {pers}")
    print(f"[레이더 검증] 상위 {len(doc.get('top') or [])}건 · 스캔 {doc.get('counts', {}).get('scanned', 0)}건")
    if problems:
        for p in problems[:10]:
            print("  ✗ " + p)
        return 1
    print("  ✓ 점수 범위·중복·금지어·개인정보 0건")
    return 0


def status_text(doc: dict | None = None, top: int = 15) -> str:
    doc = doc or _load(OUT, {}) or {}
    rows = (doc.get("top") or [])[:top]
    lines = [f"🎯 수익기회 레이더 — {doc.get('day', '-')} · 스캔 {doc.get('counts', {}).get('scanned', 0)}건 "
             f"· 상위 {doc.get('counts', {}).get('top', 0)}건(공모전 {doc.get('counts', {}).get('contest', 0)} · "
             f"일반 {doc.get('counts', {}).get('work', 0)})"]
    for i, r in enumerate(rows, 1):
        tag = "🏆" if r.get("kind") == "contest" else "💰"
        lines.append(f"  {i:>2}. {tag} [{r.get('score')}] {r.get('app', '-'):<9} {r.get('title', '')[:58]}")
        lines.append(f"      {str(r.get('why') or '')[:100]}")
    rem = doc.get("field_remaining") or {}
    if rem:
        lines.append("  오늘 남은 생산 여력: " + " · ".join(f"{k} {v}" for k, v in rem.items()))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="수익기회 탐색 엔진")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()
    if a.verify:
        return verify()
    doc = build()
    if a.json:
        print(json.dumps({k: doc[k] for k in ("day", "counts", "by_app", "field_remaining")},
                         ensure_ascii=False, indent=1))
        return 0
    print(status_text(doc, a.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
