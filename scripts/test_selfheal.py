#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""자가 복구·격리 엔진 자체 점검 — 배포 전에 규칙이 실제로 작동하는지 확인한다(네트워크 0회).

    python scripts/test_selfheal.py
"""
from __future__ import annotations

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import nh_selfheal as SH  # noqa: E402

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


def item(title: str, body: str = "본문 " * 80, cat: str = "content", **kw) -> dict:
    return {"id": kw.pop("id", title[:12]), "title": title, "body": body, "category": cat, **kw}


def main() -> int:
    doc = {"schema": 1, "items": {}, "stats": {}}
    print("[1] 항목별 검사 — 걸린 1건만 격리")
    good = item("월급 관리 3단계")
    banned = item("확정 수익 보장 상품", "확정 수익 보장 " * 30)
    phone = item("연락처 카드", "문의 010-9101-3262 " * 10)
    short = item("짧은 카드", "짧다", cat="storefront")
    dup = item("월급  관리 3단계")
    clean, rejected = SH.scan([good, banned, phone, short, dup], banned=["확정 수익"], doc=doc)
    ok(len(clean) == 1 and clean[0]["title"] == "월급 관리 3단계", f"통과 1건만 남는다(실제 {len(clean)}건)")
    whys = [str(r.get("why") or "") for r in rejected]
    # 2026-12-16: 중복은 '결함'이 아니라 이번 회차에서만 빼는 것 — 격리 목록(3건)과 따로 센다.
    ok(len(rejected) == 3, f"결함 3건을 격리 목록에 남긴다(실제 {len(rejected)}건)")
    ok(any("금칙" in w for w in whys), "금칙 표현을 잡는다")
    ok(any("개인정보" in w for w in whys), "휴대폰 번호를 잡는다")
    ok(any("본문" in w for w in whys), "분량 부족을 잡는다")
    dupes = [d for d in (getattr(SH.scan, "last_duplicates", []) or []) if d]
    ok(len(dupes) == 1, f"같은 회차 중복은 격리하지 않고 이번 회차에서만 뺀다(실제 {len(dupes)}건)")
    ok(not any("중복" in str(r.get("reason") or "") for r in doc.get("items", {}).values()),
       "중복은 격리 원장에 남기지 않는다")

    print("[2] 격리 → 재시도 유예 → 해제")
    SH.quarantine(doc, banned, "금칙 표현: 확정 수익", "content")
    q, rec = SH.is_quarantined(doc, banned)
    ok(q and rec.get("count") == 1, "격리 즉시 다시 들어오지 못한다")
    ok(SH.release(doc, banned), "통과하면 격리를 푼다")
    ok(not SH.is_quarantined(doc, banned)[0], "해제 뒤에는 들어온다")
    old = {"schema": 1, "items": {"x": {"sig": "x", "status": "quarantine", "reason": "r",
                                        "last_at": "2000-01-01T00:00:00+09:00"}}}
    ok(not SH.is_quarantined(old, good)[0], "서명이 다른 항목은 영향 없다")

    print("[3] 24시간 지나면 다시 시도")
    SH.quarantine(doc, banned, "일시 오류")
    doc["items"][SH.sig_of(banned)]["last_at"] = "2000-01-01T00:00:00+09:00"
    ok(not SH.is_quarantined(doc, banned)[0], "24시간 지난 격리는 자동 해제된다")

    print("[4] 대체 채우기 — 이전 회차 → 예비 슬롯")
    got = [item("새 카드 A")]
    prev = [item("지난 카드 B"), item("지난 카드 C"), item("지난 카드 D", cat="storefront")]
    res = SH.topup(got, 3, category="content", prev_items=prev, banned=[], doc={"items": {}})
    ok(len(res["items"]) == 3, f"목표 3건을 채운다(실제 {len(res['items'])}건)")
    ok(res["from_prev"] == 2, f"이전 회차에서 {res['from_prev']}건 채움")
    ok(all(x["category"] == "content" for x in res["items"]), "다른 카테고리를 섞지 않는다")

    print("[5] 카테고리 전체 맞추기")
    healed = SH.heal_categories([item("카드1")], ["content", "storefront"],
                                counts={"content": 2, "storefront": 1},
                                prev_items=[item("카드2"), item("카드3", cat="storefront")],
                                banned=[], doc={"items": {}})
    cnt = {}
    for x in healed["items"]:
        cnt[x["category"]] = cnt.get(x["category"], 0) + 1
    ok(cnt.get("content") == 2 and cnt.get("storefront") == 1, f"카테고리별 목표 달성 {cnt}")
    ok(not healed["short"], "모자란 카테고리 없음")

    print("[6] 원장 저장·요약")
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "selfheal.json")
        SH.quarantine(doc, banned, "테스트")
        SH.save(doc, p)
        again = SH.load(p)
        s = SH.summary(again)
        ok(os.path.exists(p) and s["tracked"] >= 1, f"원장을 쓰고 다시 읽는다(tracked {s['tracked']})")
        # 트랙 전체 실패 기록은 다음 회차 정상 완료에서 풀린다(화면에 계속 고장으로 남지 않게).
        SH.record_track_error(again, "content", "테스트 오류")
        ok(SH.release_track_error(again, "content"), "정상 완료한 트랙의 실패 기록을 푼다")
        rec = (again.get("items") or {}).get("track|content") or {}
        ok(rec.get("status") == "released", f"트랙 기록이 released 로 바뀐다({rec.get('status')})")

    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건: " + " | ".join(FAILS))
        return 1
    print("✅ 자가 복구 엔진 자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
