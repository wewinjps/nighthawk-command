#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🛒 판매처 게이트(LIVE_SELLABLE_3) — 승인 완료 판매처가 없는 카테고리는 자동 생산을 멈춘다.

2026-12-24 08:06·08:08 대표 지시
  "이게 우선되야한다. 판매처확보"
  "A등급(로그인+판매자승인+등록+결제+정산 5조건 모두 충족)이 3곳 이상 확보되지 않은 카테고리는
   자동 생산 중단(PAUSED_NO_LIVE_SELLABLE_3). 단순 플랫폼 이름 발견 ≠ 확보.
   B/C/D/E 등급 채널은 절대 A등급과 섞어 세지 않는다."

무엇을 하나
  ① data/verified-storefronts.json(병렬 실측 작업이 만드는 단일 장부)을 읽어 판매처를 정규화한다.
  ② 카테고리별 A등급 판매처 수를 세어 3곳 미만이면 PAUSED_NO_LIVE_SELLABLE_3, 3곳 이상이면 PASS.
  ③ 에코 1~10호 각각의 생산 게이트 상태(readiness / blocker / next_action)를 정직하게 산출한다.
  ④ 예상 순이익 계산식(expected_net_profit)을 한 곳에 둔다 — <=0 또는 미검증이면 생산 보류.

원칙
  · 0원 · 외부 API 없음 · 공개 JSON 만 읽는다.
  · 장부가 없으면 '이름만 아는 플랫폼 목록'으로 대신 채우지 않는다 → A등급 0곳 · 중단으로 정직 표기.
  · B/C/D/E 등급은 A등급으로 세지 않는다. 5조건(로그인·판매자승인·등록·결제·정산) 증빙이 없으면 A가 아니다.

사용
    python3 scripts/storefront_gate.py            # 요약 표
    python3 scripts/storefront_gate.py --json     # data/storefront-gate.json 갱신
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
SOURCE_PATH = os.path.join(DATA, "verified-storefronts.json")
OUT_PATH = os.path.join(DATA, "storefront-gate.json")
KST = timezone(timedelta(hours=9))

RULE_VERSION = "2026-12-24"
HARD_GATE = "LIVE_SELLABLE_3"
MIN_VERIFIED_STORES = 3

# 카테고리 — 생산 트랙 6종
CATEGORIES: dict[str, str] = {
    "ebook": "전자책",
    "audiobook": "오디오북",
    "digital_template": "디지털 템플릿",
    "stock_image": "스톡·이미지",
    "goods_pod": "굿즈·POD",
    "affiliate": "제휴(쿠팡·네이버 쇼핑커넥트·아마존)",
}
CATEGORY_SYNONYMS: dict[str, str] = {
    "ebooks": "ebook", "e-book": "ebook", "e_book": "ebook", "book": "ebook", "전자책": "ebook",
    "audiobooks": "audiobook", "audio": "audiobook", "오디오북": "audiobook",
    "template": "digital_template", "templates": "digital_template", "digital": "digital_template",
    "digital_goods": "digital_template", "digital_product": "digital_template",
    "digital_products": "digital_template", "디지털템플릿": "digital_template",
    "stock": "stock_image", "stock_photo": "stock_image", "stockphoto": "stock_image",
    "image": "stock_image", "images": "stock_image", "스톡": "stock_image",
    "goods": "goods_pod", "pod": "goods_pod", "merch": "goods_pod", "merchandise": "goods_pod",
    "굿즈": "goods_pod",
    "coupang": "affiliate", "제휴": "affiliate", "cpa": "affiliate", "affiliates": "affiliate",
}

GRADE_DEFINITION = {
    "A": "로그인+판매자승인+등록+결제+정산 5조건 모두 충족",
    "B": "이름/계정 일부만 확인 — A로 세지 않음",
    "C": "가입·심사 진행 중 — A로 세지 않음",
    "D": "1단계(인증·OTP·W-8BEN) 대기 — A로 세지 않음",
    "E": "차단·유료·거절 — A로 세지 않음",
}
FIVE_KEYS = ("login", "seller_approved", "listing", "payment", "settlement")
FIVE_SYNONYMS = {
    "login": ("login", "logged_in", "session", "로그인"),
    "seller_approved": ("seller_approved", "seller_approval", "approval", "approved", "판매자승인", "승인"),
    "listing": ("listing", "listed", "registered", "registered_item", "등록", "상품등록"),
    "payment": ("payment", "payment_ok", "checkout", "buyable", "결제"),
    "settlement": ("settlement", "settlement_ok", "payout", "payout_ok", "정산"),
}

# 대표가 명시한 차단·보류 판매처(2026-12-24) — 자동 생산·제출 금지
BLOCKED_STOREFRONTS: dict[str, str] = {
    "Google Play Books": "suspended_appeal — 2026-12-22 비승인, 이의신청 1회 준비",
    "Kobo W.L.": "pd_banned",
    "D2D": "pd_banned",
    "PublishDrive": "pd_banned",
    "B&N": "pd_banned",
    "유페이퍼": "거절·무회신",
    "StreetLib": "유료",
}

PROFIT_FORMULA = "expected_net_profit = price - platform_fee - payment_fee - production_cost - api_cost - ad_cost"
PROFIT_FIELDS = ("price", "platform_fee", "payment_fee", "production_cost", "api_cost", "ad_cost")

# 9조건 PRODUCTION_GATE (2026-12-24 08:31 대표 확정) — 하나 이상 미충족·미검증이면 HOLD_GATE
PRODUCTION_GATE_CONDITIONS: list[tuple[int, str, str]] = [
    (1, "real_demand", "① 실제 수요"),
    (2, "buyer", "② 구매자"),
    (3, "live_sellable_3", "③ LIVE_SELLABLE >= 3"),
    (4, "expected_price", "④ 예상 판매가"),
    (5, "fees_costs", "⑤ 수수료/비용"),
    (6, "expected_net_profit_gt0", "⑥ 예상 순이익 > 0"),
    (7, "competition", "⑦ 경쟁 분석"),
    (8, "ai_producible", "⑧ AI 제작 가능"),
    (9, "qa_possible", "⑨ 품질검수 가능"),
]
PRODUCTION_GATE_RULE = ("하나라도 미충족·미검증이면 HOLD_GATE — 신규 생산 보류 "
                        "(단 기존 꾸준 누적 채널 유튜브·블로그·전자책·제휴는 유지)")

# AI 정책 감시(2026-12-24 08:33) — 상품 설명 템플릿·업로드 안전 규칙
PRODUCT_COPY_SAFETY_RULES = {
    "updated_at": "2026-12-24T08:33:00+09:00",
    "gumroad_kofi": {
        "effective": "Gumroad 약관 개정 2026-12-15(기존 계정 2027-01-14 적용) · Ko-fi 동일",
        "forbidden": ["외부 실행형 AI 챗봇 접속권 판매", "입증 불가한 수익 보장 문구('수익 보장'·'무조건'·'확정 수익')",
                      "AI 활용/편집 내역 미표기 저자 사칭"],
        "required": ["AI 활용·편집 내역 표기(상품 설명란)", "실제 판매 실적·후기만 근거로 표기"],
    },
    "meta": {
        "effective": "2026-12-02",
        "rule": "실사형 AI 라벨 누락 시 추천 전면 차단(반복 시 계정 전체 차단)",
        "required": ["캡션 첫 줄 'AI 생성 미디어 포함' 텍스트 라벨", "실사형 AI 영상은 앱에서 Meta 네이티브 AI 라벨 직접 표시(API 필드 없음)"],
    },
    "tiktok": {
        "rule": "비AI 원본에 억지로 AI 라벨을 달면 약관 위반 삭제 가능",
        "required": ["실제 AI 생성·합성물에만 AI 라벨 · 비AI 원본에는 라벨 없음"],
    },
}


def now() -> datetime:
    return datetime.now(KST)


def today() -> str:
    return now().strftime("%Y-%m-%d")


def _load(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def _save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


# ─────────────────────────────────────────────────────────────────────────────
# 정규화 — 어떤 모양의 실측 장부든 같은 형태로 읽는다
# ─────────────────────────────────────────────────────────────────────────────
def _entries_of(doc) -> list[dict] | None:
    if doc is None:
        return None
    if isinstance(doc, list):
        return [x for x in doc if isinstance(x, dict)]
    if isinstance(doc, dict):
        for k in ("storefronts", "items", "platforms", "entries", "rows", "stores"):
            v = doc.get(k)
            if isinstance(v, list):
                return [x for x in v if isinstance(x, dict)]
    return None


def _norm_categories(raw) -> list[str]:
    vals = raw if isinstance(raw, (list, tuple)) else [raw]
    out: list[str] = []
    for x in vals:
        for part in str(x or "").replace("/", ",").split(","):
            k = part.strip().lower()
            if not k:
                continue
            k = CATEGORY_SYNONYMS.get(k, k)
            if k in CATEGORIES and k not in out:
                out.append(k)
    return out


def _five_checks(e: dict) -> dict:
    """5조건(로그인·판매자승인·등록·결제·정산) — 명시적으로 True 인 것만 True."""
    src = {}
    for k in ("checks", "five_checks", "five", "criteria", "evidence"):
        if isinstance(e.get(k), dict):
            src.update(e[k])
    flat = {str(k).strip().lower(): v for k, v in e.items() if not isinstance(v, (dict, list))}
    flat.update({str(k).strip().lower(): v for k, v in src.items()})
    out = {}
    for key in FIVE_KEYS:
        val = None
        for syn in FIVE_SYNONYMS[key]:
            if syn in flat:
                val = flat[syn]
                break
        if isinstance(val, str):
            val = val.strip().lower() in ("true", "yes", "ok", "done", "1", "y")
        out[key] = bool(val) if val is not None else False
        out[key + "_given"] = val is not None
    out["all5"] = all(out[k] for k in FIVE_KEYS)
    out["given_all"] = all(out[k + "_given"] for k in FIVE_KEYS)
    return out


def grade_of(e: dict) -> dict:
    """A등급 판정 — 5조건 증빙이 있어야만 A. B/C/D/E 는 절대 A로 섞지 않는다."""
    grade = str(e.get("grade") or e.get("tier") or "").strip().upper()
    status = str(e.get("status") or e.get("state") or e.get("status_code") or "").strip().upper()
    five = _five_checks(e)
    if grade in ("B", "C", "D", "E"):
        return {"grade": grade, "a_grade": False, "five": five,
                "reason": f"{grade}등급 — A등급으로 세지 않음({GRADE_DEFINITION.get(grade, '')})"}
    if grade == "A":
        if five["given_all"] and not five["all5"]:
            return {"grade": "A?", "a_grade": False, "five": five,
                    "reason": "A 표기이지만 5조건 증빙 불일치 — A로 세지 않음"}
        return {"grade": "A", "a_grade": True, "five": five, "reason": GRADE_DEFINITION["A"]}
    # 등급 표기가 없으면: LIVE_PAYABLE + 5조건 모두 명시 True 일 때만 A
    if status == "LIVE_PAYABLE" and five["given_all"] and five["all5"]:
        return {"grade": "A", "a_grade": True, "five": five, "reason": "LIVE_PAYABLE + 5조건 증빙 완비"}
    return {"grade": grade or "?", "a_grade": False, "five": five,
            "reason": "A등급 5조건 증빙 없음 — A로 세지 않음"}


def normalize_entries(entries: list[dict]) -> list[dict]:
    rows = []
    for e in entries:
        name = str(e.get("name") or e.get("platform") or e.get("storefront") or e.get("key") or "").strip()
        if not name:
            continue
        cats = _norm_categories(e.get("categories") if e.get("categories") is not None else e.get("category"))
        g = grade_of(e)
        rows.append({
            "name": name, "categories": cats,
            "url": str(e.get("url") or e.get("store_url") or e.get("public_url") or "")[:200],
            "status": str(e.get("status") or e.get("state") or e.get("status_code") or ""),
            "grade": g["grade"], "a_grade": g["a_grade"], "a_reason": g["reason"],
            "five": {k: bool(g["five"].get(k)) for k in FIVE_KEYS},
            "blocked": bool(e.get("blocked")),
            "note": str(e.get("note") or "")[:160],
        })
    return rows


def load_source(repo_root: str = ROOT) -> tuple[list[dict] | None, str]:
    path = os.path.join(repo_root, "data", "verified-storefronts.json")
    if not os.path.exists(path):
        return None, path
    doc = _load(path, None)
    return _entries_of(doc), path


# ─────────────────────────────────────────────────────────────────────────────
# 게이트 계산
# ─────────────────────────────────────────────────────────────────────────────
def build(repo_root: str = ROOT) -> dict:
    entries, path = load_source(repo_root)
    present = entries is not None
    rows = normalize_entries(entries or [])
    cats: dict[str, dict] = {}
    for key, label in CATEGORIES.items():
        mine = [r for r in rows if key in r["categories"]]
        a_rows = [r for r in mine if r["a_grade"]]
        other_rows = [r for r in mine if not r["a_grade"]]
        passed = len(a_rows) >= MIN_VERIFIED_STORES
        cats[key] = {
            "key": key, "label": label,
            "a_grade_names": [r["name"] for r in a_rows],
            "a_grade_count": len(a_rows),
            "non_a_names": [r["name"] for r in other_rows],
            "non_a_count": len(other_rows),
            "min_required": MIN_VERIFIED_STORES,
            "passed": passed,
            "status": "PASS" if passed else "PAUSED_NO_LIVE_SELLABLE_3",
            "blocker": "" if passed else (
                f"A등급(5조건 충족) 판매처 {len(a_rows)}/{MIN_VERIFIED_STORES}곳 — 비A등급 {len(other_rows)}곳은 세지 않음"),
        }
    passed_cats = [k for k, c in cats.items() if c["passed"]]
    paused_cats = [k for k, c in cats.items() if not c["passed"]]
    return {
        "schema": 1, "rule_version": RULE_VERSION, "generated_at": now().isoformat(timespec="seconds"),
        "day": today(),
        "hard_gate": HARD_GATE,
        "min_verified_stores": MIN_VERIFIED_STORES,
        "a_grade_definition": GRADE_DEFINITION["A"],
        "grade_definition": GRADE_DEFINITION,
        "source": "data/verified-storefronts.json",
        "source_present": present,
        "source_note": ("" if present else
                        "verified-storefronts.json 미도착(병렬 실측 장부 대기) — 단순 플랫폼 이름 발견≠확보, "
                        "A등급 0곳으로 정직 계산 → 전 카테고리 PAUSED_NO_LIVE_SELLABLE_3"),
        "categories": cats,
        "passed_categories": passed_cats,
        "paused_categories": paused_cats,
        "all_paused": not passed_cats,
        "blocked_storefronts": BLOCKED_STOREFRONTS,
        "copy_safety_rules": PRODUCT_COPY_SAFETY_RULES,
        "profit_formula": PROFIT_FORMULA,
        "profit_fields": list(PROFIT_FIELDS),
        "entries": rows,
    }


def production_gate_9(evidence: dict | None = None, *, live_sellable: bool | None = None) -> dict:
    """9조건 PRODUCTION_GATE — 증거가 True 인 조건만 PASS. 미검증(None)은 통과시키지 않는다."""
    ev = dict(evidence or {})
    if live_sellable is not None and "live_sellable_3" not in ev:
        ev["live_sellable_3"] = bool(live_sellable)
    rows = []
    for no, key, label in PRODUCTION_GATE_CONDITIONS:
        v = ev.get(key)
        state = "PASS" if v is True else ("FAIL" if v is False else "UNVERIFIED")
        rows.append({"no": no, "key": key, "label": label, "state": state})
    missing = [r["label"] for r in rows if r["state"] != "PASS"]
    return {"code": "PRODUCTION_GATE", "status": "HOLD_GATE" if missing else "PASS",
            "passed": not missing, "conditions": rows, "failed": [r["label"] for r in rows if r["state"] == "FAIL"],
            "unverified": [r["label"] for r in rows if r["state"] == "UNVERIFIED"],
            "missing": missing, "rule": PRODUCTION_GATE_RULE}


def echo_gate(echo: dict, gate: dict | None = None) -> dict:
    """에코 하나의 판매처 게이트 상태 — readiness / blocker / next_action 을 정직하게."""
    gate = gate if isinstance(gate, dict) else build()
    cats = [str(c) for c in (echo.get("store_categories") or [])]
    exempt = str(echo.get("gate_exempt_reason") or "")
    if not cats:
        return {
            "hard_gate": HARD_GATE, "status": "NOT_APPLICABLE",
            "readiness": "EXEMPT", "gate_code": "",
            "categories": {},
            "blocker": "",
            "next_action": exempt or "판매처 불요 트랙 — 자체 임무 계속",
            "production_gate_9": production_gate_9({}),
        }
    cg = gate.get("categories") or {}
    per = {c: {"passed": bool((cg.get(c) or {}).get("passed")), "a_grade_count": int((cg.get(c) or {}).get("a_grade_count") or 0),
               "min_required": MIN_VERIFIED_STORES,
               "blocker": (cg.get(c) or {}).get("blocker", "")} for c in cats}
    passed = [c for c in cats if per[c]["passed"]]
    blocked = [c for c in cats if not per[c]["passed"]]
    if not blocked:
        status, readiness = "READY_SELLABLE", "READY"
    elif passed:
        status, readiness = "PARTIAL", "PARTIAL_PAUSED"
    else:
        status, readiness = "PAUSED_NO_STORE", "PAUSED_NO_STORE"
    blockers = []
    for c in blocked:
        blockers.append(f"{CATEGORIES.get(c, c)}: {per[c]['blocker']}")
    next_action = ""
    if blocked:
        next_action = ("병렬 실측 작업(data/verified-storefronts.json)으로 A등급 판매처 "
                       f"{MIN_VERIFIED_STORES}곳 확보 전까지 {', '.join(CATEGORIES.get(c, c) for c in blocked)} 자동 생산 중단 "
                       "— 이미 열린 채널(유튜브·블로그·제휴·Gumroad/Payhip 등)의 고품질 소량 꾸준 발행은 계속")
    pg9 = production_gate_9({}, live_sellable=bool(cats) and not blocked)
    return {
        "hard_gate": HARD_GATE, "status": status,
        "gate_code": "PAUSED_NO_LIVE_SELLABLE_3" if blocked else "",
        "readiness": readiness, "categories": per,
        "passed_categories": passed, "blocked_categories": blocked,
        "blocker": " / ".join(blockers),
        "next_action": next_action,
        "production_gate_9": pg9,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 예상 순이익 — <=0 또는 미검증이면 생산 보류
# ─────────────────────────────────────────────────────────────────────────────
def expected_net_profit(price=None, platform_fee=None, payment_fee=None,
                        production_cost=None, api_cost=None, ad_cost=None) -> dict:
    """expected_net_profit = price - platform_fee - payment_fee - production_cost - api_cost - ad_cost.

    반환: {"ok": bool, "verdict": "OK"|"HOLD_NON_POSITIVE"|"HOLD_UNVERIFIED", "value_krw": int|None, ...}
    미검증(값 누락)=보류 — 지어낸 수치로 통과시키지 않는다.
    """
    vals = {"price": price, "platform_fee": platform_fee, "payment_fee": payment_fee,
            "production_cost": production_cost, "api_cost": api_cost, "ad_cost": ad_cost}
    missing = [k for k, v in vals.items() if v is None]
    out = {"formula": PROFIT_FORMULA, "fields": dict(vals), "missing": missing,
           "value_krw": None, "ok": False, "verdict": "HOLD_UNVERIFIED"}
    if missing:
        return out
    try:
        nums = {k: float(v) for k, v in vals.items()}
    except Exception:                                        # noqa: BLE001
        return out
    net = (nums["price"] - nums["platform_fee"] - nums["payment_fee"]
           - nums["production_cost"] - nums["api_cost"] - nums["ad_cost"])
    out["value_krw"] = int(round(net))
    out["missing"] = []
    if net <= 0:
        out["verdict"] = "HOLD_NON_POSITIVE"
        return out
    out["ok"] = True
    out["verdict"] = "OK"
    return out


def status_text(g: dict | None = None) -> str:
    g = g if isinstance(g, dict) else build()
    lines = [f"🛒 판매처 게이트 {g['hard_gate']} — {g['day']} · 출처 {g['source']} "
             f"({'있음' if g['source_present'] else '없음(실측 대기)'})",
             f"   기준: A등급({g['a_grade_definition']}) {g['min_verified_stores']}곳 이상"]
    for k, c in g["categories"].items():
        mark = "✅" if c["passed"] else "⛔"
        lines.append(f"  {mark} {c['label']:<18} A {c['a_grade_count']}/{c['min_required']} "
                     f"(비A {c['non_a_count']}) · {c['status']}")
    if g["source_note"]:
        lines.append("   ※ " + g["source_note"])
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="판매처 게이트(LIVE_SELLABLE_3)")
    ap.add_argument("--json", action="store_true", help="data/storefront-gate.json 갱신")
    a = ap.parse_args()
    g = build()
    if a.json:
        _save(OUT_PATH, g)
        print(f"[storefront-gate] {OUT_PATH} 갱신 — 통과 {len(g['passed_categories'])} · 중단 {len(g['paused_categories'])}")
    print(status_text(g))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
