#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🛒 나이트호크 무승인 0원 상품화 게이트 — aurora_productization 기준 (2026-12-18 대표 지시 #49434)

대표님 지시 [#49434] — "그리고 지금 애들 일한거 승인없이 다 그냥 상품화시켜"

  · 0원 · 무계약 · 저위험 디지털 상품(가이드·전자책·문서·블로그·게시글·템플릿·웹툴)이
    품질(≥80, 자리표시 0) · 개인정보(0건) · 저작권(원작) · 법적 리스크(none) · 0원 검사를 통과하면
    `APPROVED_AUTO` → `READY_TO_PUBLISH` 로 판정해 **승인 대기(WAITING_APPROVAL)에 묶지 않고**
    바로 상품화·발행 대기열로 넘긴다.
  · 유료 결제 · 광고비 · 계약 · 금융거래 · 계정 보안 변경 · 전화 · 법적 책임 행위와
    공모전 제출은 검사 통과 여부와 무관하게 `WAITING_APPROVAL` (대표 승인 필수).
  · 개인정보가 조금이라도 섞였거나 품질·저작권 검사에서 떨어지면 `REJECTED` (재작성 대상).

donjul-api `aurora_productization.py` 와 같은 판정 규칙을 nighthawk-command 안에서도 쓸 수 있게
옮긴 로컬 게이트다. 환경변수 `AURORA_ADMIN_PIN` 이 있으면 서버 `POST /api/aurora/productize` 를
먼저 묻고, 없거나 실패하면(서버 점검·타임아웃 등) 같은 기준으로 로컬 판정한다(이중 안전망).
PIN/키는 어디에도 기록하지 않는다.

외부 부작용 0 — 판정만 한다.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

GATE_BUILD = "2026-12-18-nh-aurora-product-gate-1"
KST = timezone(timedelta(hours=9))

# 승인 필수 — 이 행위가 하나라도 걸리면 자동 상품화하지 않는다(서버 aurora_productization 과 동일).
APPROVAL_REQUIRED_FLAGS = (
    "paid_payment", "ad_spend", "contract", "financial_transaction",
    "account_security_change", "phone_call", "legal_liability",
)
APPROVAL_LABELS = {
    "paid_payment": "유료 결제·구매",
    "ad_spend": "광고비 지출",
    "contract": "계약 체결",
    "financial_transaction": "금융거래·이체",
    "account_security_change": "계정 보안 변경",
    "phone_call": "전화",
    "legal_liability": "법적 책임 발생 행위",
    "contest_submission": "공모전 제출·외부 접수",
    "review_kind": "자동 상품화 대상이 아닌 종류",
}

# 0원 · 무계약 · 저위험 디지털 상품 종류(즉시 상품화 대상)
AUTO_KINDS = ("ebook", "document", "webtool", "blog", "post", "template", "guide",
              "이미지", "전자책", "문서", "웹툴", "블로그", "게시글", "템플릿")

# 개인정보 패턴 — '종류'만 보고 값을 기록하지 않는다.
_PII_RX = (
    ("rrn", re.compile(r"\b\d{6}\s?[-–]\s?[1-4]\d{6}\b")),
    ("phone", re.compile(r"\b01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}\b")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("card", re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")),
    ("account", re.compile(r"\b\d{2,6}-\d{2,6}-\d{4,8}\b")),
)
_PLACEHOLDER_RX = re.compile(
    r"(TODO|TBD|lorem\s+ipsum|자리\s*표시|여기에\s*(작성|입력)|placeholder|미정(?:\s|$))", re.I)

_MIN_QUALITY = 80
_MIN_CONTENT = 40

# 카테고리 → 상품화 게이트 종류(kind). 공모전은 AUTO_KINDS 밖이라 승인 필수로 남는다.
_CATEGORY_KIND = {
    "content": "guide", "storefront": "document", "growth": "guide",
    "youtube": "post", "coupang": "post", "affiliate": "post", "blog": "post",
}


def _iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def _as_bool(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y", "on")
    return bool(v)


def find_pii(text: str) -> list:
    """개인정보 '종류' 목록만 돌려준다(값은 절대 남기지 않는다)."""
    found = []
    t = str(text or "")
    for kind, rx in _PII_RX:
        if rx.search(t):
            found.append(kind)
    return found


def evaluate(item: dict) -> dict:
    """상품 1건 Productization Gate 판정 — 서버 aurora_productization.evaluate 와 같은 규칙(부작용 0)."""
    it = dict(item or {})
    title = str(it.get("title") or "").strip()
    kind = str(it.get("kind") or "").strip().lower()
    content = str(it.get("content") or it.get("body") or it.get("summary") or "").strip()
    channel = str(it.get("channel") or "").strip().lower()
    try:
        quality_score = float(it.get("quality_score") if it.get("quality_score") is not None else 0)
    except Exception:                                    # noqa: BLE001
        quality_score = 0.0
    try:
        cost_krw = float(it.get("cost_krw") or it.get("paid_api_cost_krw") or 0)
    except Exception:                                    # noqa: BLE001
        cost_krw = 0.0
    try:
        ad_spend_krw = float(it.get("ad_spend_krw") or 0)
    except Exception:                                    # noqa: BLE001
        ad_spend_krw = 0.0

    blob = title + "\n" + content
    pii = find_pii(blob)
    contains_user_data = _as_bool(it.get("contains_user_data") or it.get("personal_data"))
    placeholder = bool(_PLACEHOLDER_RX.search(blob)) or not title or len(content) < _MIN_CONTENT
    original = it.get("original")
    third_party = _as_bool(it.get("third_party") or it.get("plagiarism") or it.get("copied"))
    license_ok = it.get("license_ok")
    copyright_ok = (original is not False) and (not third_party) and (license_ok is not False)
    legal_risk = str(it.get("legal_risk") or "none").strip().lower()
    legal_liability = it.get("legal_liability")
    legal_ok = (legal_risk not in ("high", "medium", "높음", "중간")) and (not _as_bool(it.get("illegal")))

    checks = {
        "quality": {"pass": (quality_score >= _MIN_QUALITY) and (not placeholder),
                    "quality_score": quality_score, "threshold": _MIN_QUALITY,
                    "placeholder": placeholder, "content_chars": len(content)},
        "privacy": {"pass": (not pii) and (not contains_user_data),
                    "pii_kinds": pii, "contains_user_data": contains_user_data},
        "copyright": {"pass": bool(copyright_ok), "original": (original is not False),
                      "third_party": third_party, "license_ok": (license_ok is not False)},
        "legal": {"pass": bool(legal_ok), "legal_risk": legal_risk[:20],
                  "legal_liability": str(legal_liability or "")[:40]},
        "zero_cost": {"pass": (cost_krw <= 0) and (ad_spend_krw <= 0) and (not _as_bool(legal_liability)),
                      "cost_krw": cost_krw, "ad_spend_krw": ad_spend_krw},
    }

    approval = []
    for flag in APPROVAL_REQUIRED_FLAGS:
        if _as_bool(it.get(flag)):
            approval.append(flag)
    if ad_spend_krw > 0 and "ad_spend" not in approval:
        approval.append("ad_spend")
    if cost_krw > 0 and "paid_payment" not in approval:
        approval.append("paid_payment")
    kind_ok = (not kind) or any(k in kind for k in AUTO_KINDS) or kind in ("digital", "content")
    if not kind_ok:
        approval.append("review_kind")

    failed = [name for name, c in checks.items() if not c["pass"] and name != "zero_cost"]
    reasons = []
    for name in failed:
        if name == "quality":
            reasons.append("품질 기준 미달(%.0f점 < %d) 또는 자리표시·분량 부족" % (quality_score, _MIN_QUALITY))
        elif name == "privacy":
            reasons.append("개인정보 감지: " + (", ".join(pii) if pii else "본인·사용자 데이터 포함"))
        elif name == "copyright":
            reasons.append("저작권 확인 불가(제3자 원문·라이선스 미확인)")
        elif name == "legal":
            reasons.append("법적 리스크 표시")

    if failed:
        decision, status = "REJECTED", "NEEDS_FIX"
        requires = False
    elif approval:
        decision, status = "WAITING_APPROVAL", "WAITING_APPROVAL"
        requires = True
        reasons = ["사용자 승인 필수: " + ", ".join(APPROVAL_LABELS.get(a, a) for a in approval)]
    else:
        decision, status = "APPROVED_AUTO", "READY_TO_PUBLISH"
        requires = False

    return {
        "ok": True, "build": GATE_BUILD, "at": _iso(), "title": title[:120], "kind": kind[:30],
        "channel": channel[:40], "decision": decision, "status": status,
        "requires_user_approval": requires, "auto_publish": decision == "APPROVED_AUTO",
        "next_stage": ("publish_pipeline" if decision == "APPROVED_AUTO"
                       else ("user_approval" if decision == "WAITING_APPROVAL" else "rewrite")),
        "checks": checks, "approval_flags": approval, "reasons": reasons,
        "source": "local",
    }


def is_contest_card(card: dict) -> bool:
    c = card or {}
    cat = str(c.get("category") or "").strip().lower()
    if cat == "contest":
        return True
    track = str(c.get("track") or "")
    return ("공모전" in track) and cat not in ("content", "storefront")


def _card_kind(card: dict) -> str:
    c = card or {}
    if is_contest_card(c):
        return "contest"          # AUTO_KINDS 밖 → review_kind → WAITING_APPROVAL
    cat = str(c.get("category") or "").strip().lower()
    if cat in _CATEGORY_KIND:
        return _CATEGORY_KIND[cat]
    k = str(c.get("kind") or "").strip().lower()
    return k or (cat or "guide")


def _card_quality(card: dict) -> float:
    c = card or {}
    q = c.get("quality_score")
    if q is None:
        qv = c.get("quality")
        if isinstance(qv, dict):
            q = qv.get("score")
        elif isinstance(qv, (int, float)) and not isinstance(qv, bool):
            q = qv
    if q is None:
        q = c.get("score")
    if q is None:
        # 점수 기록이 없는 카드(그룹 산출물)는 본문 분량으로 보수적으로 추정한다.
        body = str(c.get("body") or "")
        q = 100.0 if len(re.sub(r"\s+", "", body)) >= 400 else 60.0
    try:
        return float(q)
    except Exception:                                    # noqa: BLE001
        return 0.0


def to_gate_item(card: dict) -> dict:
    """나이트호크 카드(production_bank·pending-publish·auto-content 항목) → 게이트 판정 입력."""
    c = card or {}
    body = str(c.get("body") or "")
    guide = str(c.get("guide") or "")
    content = body + (("\n" + guide) if guide else "")
    item = {
        "title": str(c.get("title") or "").strip(),
        "kind": _card_kind(c),
        "content": content,
        "channel": str(c.get("platform_key") or c.get("platform") or ""),
        "quality_score": _card_quality(c),
        "cost_krw": c.get("cost_krw") or 0,
        "ad_spend_krw": c.get("ad_spend_krw") or 0,
        "contains_user_data": _as_bool(c.get("contains_user_data") or c.get("personal_data")),
        "original": c.get("original", True),
        "third_party": _as_bool(c.get("third_party") or c.get("plagiarism") or c.get("copied")),
        "license_ok": c.get("license_ok", True),
        "legal_risk": str(c.get("legal_risk") or "none"),
        "illegal": _as_bool(c.get("illegal")),
        "legal_liability": _as_bool(c.get("legal_liability")),
    }
    for flag in APPROVAL_REQUIRED_FLAGS:
        if c.get(flag) is True:
            item[flag] = True
    return item


def _base_url() -> str:
    return str(os.environ.get("AURORA_BASE_URL") or "https://donjul-api.onrender.com").rstrip("/")


def _admin_pin() -> str:
    # GitHub Actions Secret(AURORA_ADMIN_PIN) → 환경변수로만 들어온다. 기록·출력 0건.
    return str(os.environ.get("AURORA_ADMIN_PIN") or "").strip()


def evaluate_remote(items: list, timeout: float = 12.0):
    """서버 POST /api/aurora/productize 에 배치 판정을 묻는다. PIN 없음·실패 시 None."""
    pin = _admin_pin()
    if not pin or not items:
        return None
    try:
        body = json.dumps({"items": items}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            _base_url() + "/api/aurora/productize", data=body, method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json",
                     "X-Admin-Pin": pin, "User-Agent": "NighthawkProductGate/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            js = json.loads(resp.read(524288) or b"{}")
        res = js.get("results") if isinstance(js, dict) else None
        if isinstance(res, list) and len(res) == len(items):
            out = []
            for r in res:
                if isinstance(r, dict) and r.get("decision"):
                    r = dict(r)
                    r["source"] = "aurora-api"
                    out.append(r)
                else:
                    out.append(None)
            return out if all(out) else None
    except urllib.error.HTTPError as exc:                # 401(비밀값 불일치) 등 — 로컬 판정으로 폴백
        _ = exc.code
        return None
    except Exception:                                    # noqa: BLE001 - 타임아웃·네트워크 — 로컬 판정으로 폴백
        return None
    return None


def decide(item: dict, use_remote: bool = True) -> dict:
    """게이트 판정 1건 — PIN 이 있으면 서버 기준을 먼저 묻고, 실패하면 같은 규칙으로 로컬 판정."""
    if use_remote:
        remote = evaluate_remote([item])
        if remote:
            return remote[0]
        if _admin_pin():
            res = evaluate(item)
            res["source"] = "local-fallback"
            return res
    return evaluate(item)


def evaluate_card(card: dict, use_remote: bool = True) -> dict:
    """나이트호크 카드 1건을 무승인 0원 상품화 게이트로 판정한다.

    공모전 카드는 게이트 결과와 무관하게 **절대 자동 승인하지 않는다**
    (2026-12-16 대표 지시 #42879 — 대표 승인 전 제출·발송·게시 금지).
    """
    res = decide(to_gate_item(card), use_remote=use_remote)
    if is_contest_card(card) and res.get("decision") == "APPROVED_AUTO":
        res = dict(res)
        res.update({
            "decision": "WAITING_APPROVAL", "status": "WAITING_APPROVAL",
            "auto_publish": False, "requires_user_approval": True, "next_stage": "user_approval",
            "approval_flags": list(res.get("approval_flags") or []) + ["contest_submission"],
            "reasons": ["공모전 제출·외부 접수 — 대표 승인 필수"],
        })
    # ⚖️ 독립 심사위원 게이트 연결 (#51409 · 2026-12-19) — 공모전 카드에만, 추가형(판정만).
    #    80점 미만 폐기 · 90점 미만 자동 개선 · 95점 이상 최종 후보.
    if is_contest_card(card):
        try:
            import contest_judge as CJ
            jr = CJ.judge_review(card)
            res = dict(res)
            res["judge"] = CJ.judge_compact(jr)
            res["judge_score"] = jr["judge_score"]
            res["judge_verdict"] = jr["verdict"]
        except Exception:                                    # noqa: BLE001 - 심사 실패는 기존 판정 유지
            pass
    return res


def compact(res: dict) -> dict:
    """카드·대기열 레코드에 남길 요약(비밀값 0건 · 근거만)."""
    r = res or {}
    return {
        "gate": r.get("build") or GATE_BUILD,
        "source": r.get("source") or "",
        "decision": r.get("decision") or "",
        "status": r.get("status") or "",
        "auto_publish": bool(r.get("auto_publish")),
        "requires_user_approval": bool(r.get("requires_user_approval")),
        "approval_flags": list(r.get("approval_flags") or [])[:8],
        "reasons": [str(x)[:160] for x in (r.get("reasons") or [])[:3]],
        "at": r.get("at") or _iso(),
    }


def auto_approved(card: dict, use_remote: bool = True) -> bool:
    """바로 상품화(승인 대기 해제) 가능한 카드인가 — True 면 승인대기로 묶지 않는다."""
    try:
        return evaluate_card(card, use_remote=use_remote).get("decision") == "APPROVED_AUTO"
    except Exception:                                    # noqa: BLE001 - 게이트 실패는 보수적으로(잠금 유지)
        return False
