#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ebook_gate 회귀 테스트 — 얕은 요약본·허술한 판매 페이지가 막히는지 확인한다.

    python3 scripts/test_ebook_gate.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ebook_gate as EG  # noqa: E402


def main() -> int:
    fails = []
    # ① 얕은 요약본 — 전부 미달이어야 한다
    shallow = ("2027 전자책 요약입니다. 청약을 쉽게 알려드립니다. 1. 통장을 만드세요. 2. 가점을 올리세요. "
               "3. 특별공급에 신청하세요. 4. 대출을 받으세요. 5. 계약하세요. 1% 10만원 정도 아낄 수 있습니다.")
    r = EG.analyze_text(shallow, pages=2)
    if r["ok"]:
        fails.append("얕은 요약본이 통과됨")
    for cid in ("length", "problem_numbers", "compare_formula", "cases", "checklist_script"):
        c = next(x for x in r["checks"] if x["id"] == cid)
        if c["ok"]:
            fails.append("얕은 요약본 항목 통과: " + cid)

    # ② 허술한 판매 페이지(예전 3줄 설명 + 이미지 없음) — 미달이어야 한다
    old = {"id": "old", "title": "예전 상품", "slug": "old", "price_cents": 700, "tags": ["a", "b", "c"],
           "description_html": "<h3>2027 실손보험 갈아타기 계산서</h3><ul><li>세대별 차이 비교표</li>"
                               "<li>갈아타기 전 확인 항목</li><li>A4 PDF 전자책</li></ul><p><em>참고용</em></p>",
           "cover_images": [], "thumbnail_image": ""}
    rl = EG.check_listing(old)
    if rl["ok"]:
        fails.append("허술한 판매 페이지가 통과됨")

    # ③ 실제 queue 4종 — 통과해야 한다
    res = EG.audit(write=False)
    if not res["ok"] or res["passed"] != res["count"]:
        fails.append("실제 queue 감사 미달: " + str([i for i in res["items"] if not i["ok"]]))

    print("PDF 얕은 요약본:", "차단" if not r["ok"] else "통과(오류)", "| 미달:", r["missing"][:5])
    print("허술한 판매 페이지:", "차단" if not rl["ok"] else "통과(오류)", "| 미달:", rl["missing"][:5])
    print("실제 queue 4종:", f"{res['passed']}/{res['count']} 통과")
    if fails:
        print("FAIL:", *fails, sep="\n - ")
        return 1
    print("OK — ebook_gate 회귀 테스트 통과")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
