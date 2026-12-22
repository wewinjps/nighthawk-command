#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""네이버 쇼핑 커넥트·애드포스트 제휴 링크 슬롯 자체 점검 (2026-12-23 · 네트워크 0회).

    python3 scripts/test_naver_affiliate_slots.py

확인하는 것
  ① 스키마 — programs(쇼핑 커넥트·애드포스트) · 대가성 고지 · 규칙(추정 링크 금지·블로그 자동 포스팅 금지)
  ② 빈 슬롯 12개(nv-01..nv-12) — status=empty 이고 url·title·price 가 모두 null (추정 링크 0건)
  ③ 검증기 — verified 는 url+verified_at+evidence 3박자, url 은 네이버 도메인만 / empty 에 url 있으면 차단
  ④ 개인정보(전화·이메일) 0건 · 쿠팡 링크 허브 번호(1~18)와 안 겹침
"""
from __future__ import annotations

import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import naver_affiliate_slots as NV  # noqa: E402

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


def main() -> int:
    doc = NV.load()
    print("[1] 스키마 · 고지 · 규칙")
    ok(doc.get("channel") == "naver" and doc.get("schema") == 1, "채널 naver · schema 1")
    ok(set(doc.get("programs") or []) == {"naver_shopping_connect", "naver_adpost"}, "프로그램 2종(쇼핑 커넥트·애드포스트)")
    ok(NV.validate(doc) == [], "검증기 통과 (오류 0)")
    ok("제휴" in doc["disclosure"]["shopping_connect"] and "수수료" in doc["disclosure"]["shopping_connect"],
       "쇼핑 커넥트 대가성 고지 문구")
    rules = " ".join(doc.get("rules") or [])
    ok("추정" in rules and "금지" in rules, "추정 링크 생성 금지 규칙")
    ok("블로그" in rules and "버드" in rules, "네이버 블로그 자동 포스팅 금지 규칙")
    ok(doc["account"].get("login_state") == "captcha_pending" and doc["account"].get("verified") is False,
       "계정 상태 정직 표기 — 캡차 대기·미검증")

    print("[2] 빈 슬롯 12개")
    slots = doc.get("slots") or []
    ok(len(slots) == 12, f"슬롯 {len(slots)}개 (12개)")
    ok([s["id"] for s in slots] == [f"nv-{i:02d}" for i in range(1, 13)], "id nv-01..nv-12 연속")
    ok([s["code"] for s in slots] == [f"N{i:02d}" for i in range(1, 13)], "code N01..N12 연속")
    ok(all(s["status"] == "empty" for s in slots), "전부 status=empty")
    ok(all(s.get("url") is None and s.get("title") is None and s.get("price") is None for s in slots),
       "빈 슬롯 url·title·price 모두 null (추정 링크 0건)")
    ok(doc["counts"] == {"slots_total": 12, "slots_empty": 12, "slots_verified": 0}, "counts 일치")
    ok(doc["adpost"].get("email_verified") is False, "애드포스트 — 메일 인증키 수신·인증 완료는 미확인(정직)")
    # 쿠팡 링크 허브 번호와 안 겹침
    hub = os.path.join(ROOT, "data", "link-hub-products.json")
    if os.path.exists(hub):
        h = json.load(open(hub, encoding="utf-8"))
        cids = {str(it.get("id")) for it in h.get("items") or []}
        ok(not ({s["id"] for s in slots} & cids), "쿠팡 링크 허브 번호와 안 겹침(nv- 접두)")

    print("[3] 검증기 — negative 케이스")
    bad = copy.deepcopy(doc)
    bad["slots"][0].update({"status": "verified", "url": "https://naver.me/abc123",
                            "verified_at": "2026-12-23T09:00:00+09:00", "evidence": "발급 화면 캡처"})
    bad["counts"] = {"slots_total": 12, "slots_empty": 11, "slots_verified": 1}
    ok(NV.validate(bad) == [], "verified + 네이버 url + 시각 + 증거 → 통과")
    bad2 = copy.deepcopy(doc)
    bad2["slots"][0].update({"status": "verified", "url": "https://link.coupang.com/a/xxxx"})
    errs = NV.validate(bad2)
    ok(any("네이버가 아님" in e for e in errs) and any("verified_at" in e for e in errs) and any("evidence" in e for e in errs),
       "verified 인데 쿠팡 도메인·시각·증거 없음 → 차단")
    bad3 = copy.deepcopy(doc)
    bad3["slots"][1].update({"url": "https://naver.me/guessed"})
    ok(any("empty 슬롯에 url" in e for e in NV.validate(bad3)), "empty 슬롯에 url 넣으면 차단(추정 링크 금지)")
    bad4 = copy.deepcopy(doc)
    bad4["slots"][2]["id"] = "nv-01"
    ok(any("중복" in e for e in NV.validate(bad4)), "슬롯 id 중복 차단")

    print("[4] 개인정보 · 자동 포스팅 금지")
    hay = json.dumps(doc, ensure_ascii=False)
    ok(not NV.PHONE_RX.search(hay), "전화번호 0건")
    ok(not NV.EMAIL_RX.search(hay), "이메일 0건")
    ok("blog.naver.com" not in hay and "blog_publish" not in hay, "네이버 블로그 자동 발행 코드·URL 없음")

    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건")
        for f in FAILS:
            print("  -", f)
        return 1
    print("✅ 네이버 제휴 슬롯 자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
