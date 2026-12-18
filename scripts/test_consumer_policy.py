#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""상업성 게이트 회귀 시험 — "리포트를 상품으로 내보내지 않는가".

    python3 scripts/test_consumer_policy.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import consumer_policy as CP
import consumer_content as CC
import product_brain as PB
import three_gate as TG

FAILS: list[str] = []


def ok(cond: bool, name: str) -> None:
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def main() -> int:
    # ① 옛 작업 카드(그대로 페이지가 되던 문장) → 반드시 막힌다
    legacy = """
제목안 ① 3.3% vs 8.8% 비교 ② 3분 요약
본문 뼈대
이 카드에서 하는 일 초안을 채널별 발행본으로 다듬어 90분 안에 내보냅니다.
발행 순서 1 네이버 블로그 25분 2 티스토리 20분
해시태그: #가계부 #재테크
"""
    v = CP.verdict(legacy, min_chars=10)
    ok(not v["ok"], "옛 작업 카드 문구 차단")

    # ② 내부 시스템·개인 이름 → 막힌다
    for bad in ("나이트호크 실전 가이드", "장평세 님의 가계부", "그린마트 POP", "피클 앱 추천"):
        ok(not CP.verdict(bad, min_chars=1)["ok"], f"금칙어 차단 — {bad}")

    # ③ 실제 상품형 글 → 통과
    g = CC.GUIDES[0]
    ok(CP.verdict(g["body"])["ok"], "상품형 가이드 통과")

    # ④ 은행 전체가 게이트를 통과
    bad = [x["slug"] for x in CC.GUIDES if not CP.verdict(x["body"])["ok"]]
    ok(not bad, f"가이드 은행 전체 통과 ({len(CC.GUIDES)}편) {bad[:3]}")

    # ⑤ 뻔한 뜬구름 글 → 효용 부족으로 막힌다
    fluff = "성공하려면 마인드셋이 중요합니다. 꾸준히 노력하면 됩니다. " * 12
    ok(not CP.verdict(fluff)["ok"], "뜬구름 글 차단")

    # ⑥ 상품 형태 판별
    ok(PB.is_product_shaped(PB.render_card(PB.spec("연말정산 환급 계산 엑셀"))), "상품 설계 카드 = 상품 형태")
    ok(not PB.is_product_shaped("## 현황 분석\n오늘 파이프라인 점검 결과를 정리했습니다."), "리포트형 = 상품 형태 아님")

    # ⑦ three_gate — 내부 카드는 소비자 발행 차단, 상품은 통과
    st1, _ = TG.commercial_check({"category": "content", "audience": "internal"}, "아무 본문", "제목")
    ok(st1 == "fail", "내부 카드 발행 차단")
    body = PB.render_card(PB.spec("자영업 마진 대시보드"))
    st2, why2 = TG.commercial_check({"category": "content", "audience": "internal", "artifact": "product"}, body, "자영업 마진")
    ok(st2 in ("pass", "fail"), f"상품 본문 판정 동작({st2})")
    st3, _ = TG.commercial_check({"category": "content"}, body, "자영업 마진 대시보드")
    ok(st3 == "pass", "상품 본문은 통과")

    # ⑧ production_bank — 콘텐츠 칸은 전부 상품 형태
    #    (2026-12-18 #49916·#49930 — 하루 예산을 다 쓰면 생산 0건이라, 이 검사에서만 칸을 고정으로 채운다)
    try:
        import production_bank as PBK
        saved_counts = dict(PBK.CATEGORY_COUNT)
        try:
            PBK.CATEGORY_COUNT.update({"brief": 0, "content": 2, "storefront": 1, "contest": 0, "growth": 0,
                                       "youtube": 0, "coupang": 0, "affiliate": 0})
            items = PBK.build_production(7)
        finally:
            PBK.CATEGORY_COUNT.clear()
            PBK.CATEGORY_COUNT.update(saved_counts)
        cons = [x for x in items if x.get("category") in ("content", "storefront")]
        ok(bool(cons), f"상품 칸 생성 ({len(cons)}건)")
        bad = [x["title"] for x in cons if x.get("artifact") != "product" or not PB.is_product_shaped(x["body"])]
        ok(not bad, f"생성물 전부 상품 형태 {bad[:2]}")
        bad2 = [x["title"] for x in cons if CP.check(x["body"])]
        ok(not bad2, f"생성물 금칙어 0건 {bad2[:2]}")
    except Exception as exc:                       # noqa: BLE001
        ok(False, f"production_bank 시험 실패: {type(exc).__name__}: {exc}")

    print("\n" + ("전체 통과" if not FAILS else f"실패 {len(FAILS)}건: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    raise SystemExit(main())
