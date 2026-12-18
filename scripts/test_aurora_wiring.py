#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧪 무승인 0원 상품화 게이트 · 오로라 브리지 자체 점검 (2026-12-18 #49434 · #49603)

실행: python3 scripts/test_aurora_wiring.py
네트워크 호출 없음 — 게이트 규칙(로컬)과 배선 동작만 확인한다.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.pop("AURORA_ADMIN_PIN", None)          # 테스트는 로컬 판정만(원격 호출 0)

import aurora_product_gate as APG  # noqa: E402
import aurora_bridge as AB  # noqa: E402
import pending_publish as PP  # noqa: E402
import production_bank as PB  # noqa: E402

BODY = ("연말정산은 1월에 몰아서 하는 일이 아니라 12월에 미리 재료를 모아 두는 일입니다. "
        "카드 사용 내역과 의료비 영수증을 한 폴더에 정리하면 1월에 서류를 다시 찾지 않아도 됩니다. ") * 12

GOOD_CARD = {
    "id": "pr-test-0001", "category": "content", "kind": "블로그 글",
    "title": "2027 연말정산 준비 — 12월에 끝내는 7가지 체크리스트",
    "body": BODY, "tags": ["연말정산", "절약", "가이드"],
    "quality": {"score": 96, "pass": True, "missing": []},
    "approval_required": True,
}

CONTEST_CARD = {
    "id": "fc-test-0001", "category": "contest", "kind": "공모전 패키지",
    "track": "🏆 공모전 · 대빵", "title": "제1회 테스트 공모전 — 대빵 AI 제작 패키지",
    "body": BODY, "tags": ["공모전", "출품"],
    "quality": {"score": 100, "pass": True, "missing": []},
    "approval_required": True, "approval_state": "awaiting_ceo",
}

PII_CARD = {
    "id": "pr-test-0002", "category": "content", "kind": "블로그 글",
    "title": "무료 상담 안내 가이드", "body": BODY + " 연락처 010-1234-5678 로 문의하세요.",
    "quality": {"score": 95},
}

PAID_CARD = {
    "id": "pr-test-0003", "category": "content", "kind": "블로그 글",
    "title": "유료 도구 결제 가이드", "body": BODY, "quality": {"score": 95},
    "paid_payment": True,
}

LOWQ_CARD = {
    "id": "pr-test-0004", "category": "content", "kind": "블로그 글",
    "title": "짧은 메모", "body": "내용이 조금 있습니다. " * 5, "quality": {"score": 50},
}


def main() -> int:
    fails = []

    def check(name, cond, detail=""):
        print(("PASS " if cond else "FAIL ") + name + ((" — " + str(detail)) if detail else ""))
        if not cond:
            fails.append(name)

    g = APG.evaluate_card(GOOD_CARD)
    check("저위험 0원 디지털 상품 → APPROVED_AUTO", g.get("decision") == "APPROVED_AUTO"
          and g.get("status") == "READY_TO_PUBLISH", g.get("reasons"))

    c = APG.evaluate_card(CONTEST_CARD)
    check("공모전 카드 → WAITING_APPROVAL (자동 승인 금지)", c.get("decision") == "WAITING_APPROVAL"
          and c.get("auto_publish") is False, c.get("approval_flags"))

    p = APG.evaluate_card(PII_CARD)
    check("개인정보 포함 → REJECTED", p.get("decision") == "REJECTED"
          and "개인정보" in (p.get("reasons") or [""])[0], p.get("reasons"))

    pay = APG.evaluate_card(PAID_CARD)
    check("유료 결제 포함 → WAITING_APPROVAL", pay.get("decision") == "WAITING_APPROVAL"
          and "paid_payment" in (pay.get("approval_flags") or []), pay.get("approval_flags"))

    low = APG.evaluate_card(LOWQ_CARD)
    check("품질 미달 → REJECTED", low.get("decision") == "REJECTED", low.get("reasons"))

    phone = dict(GOOD_CARD, phone_call=True)
    check("전화 업무 포함 → WAITING_APPROVAL", APG.evaluate_card(phone).get("decision") == "WAITING_APPROVAL")

    pg = PP._product_gate(GOOD_CARD)
    check("pending_publish 게이트 연결", isinstance(pg, dict) and pg.get("decision") == "APPROVED_AUTO")
    pgc = PP._product_gate(CONTEST_CARD)
    check("pending_publish 공모전은 승인 잠금 유지", pgc.get("decision") == "WAITING_APPROVAL")

    released = PB.apply_productization_gate([dict(GOOD_CARD), dict(CONTEST_CARD)])
    check("production_bank: APPROVED_AUTO 잠금 해제", released[0].get("approval_required") is False
          and released[0].get("approval_state") == "auto_productized",
          (released[0].get("productization") or {}).get("decision"))
    check("production_bank: 공모전 잠금 유지", released[1].get("approval_required") is True
          and (released[1].get("productization") or {}).get("decision") == "WAITING_APPROVAL")

    lines = AB._summary_lines({"updated_at": "2026-12-18T00:00:00+09:00", "admin_auth": "missing",
                               "mode": "public_only",
                               "last": {"health": {"ok": True, "build": "b"},
                                        "warm": {"ok": True, "warm": True, "err": 0},
                                        "tick": {"skipped": "admin_pin_missing"},
                                        "selftest": {"skipped": "admin_pin_missing"}}})
    check("aurora_bridge 요약 출력", any("공개 헬스" in x for x in lines) and any("건너뜀" in x for x in lines))

    print("RESULT", {"ok": not fails, "failed": fails})
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
