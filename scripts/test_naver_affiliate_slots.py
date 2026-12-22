#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""네이버 쇼핑 커넥트·애드포스트 제휴 링크 슬롯 자체 점검 (2026-12-23 · 네트워크 0회).

    python3 scripts/test_naver_affiliate_slots.py

확인하는 것
  ① 스키마 — programs(쇼핑 커넥트·애드포스트) · 대가성 고지 · 규칙(추정 링크 금지·블로그 자동 포스팅 금지)
  ② 슬롯 12개(nv-01..nv-12) — nv-01 첫 실데이터(verified · naver.me/FIcDPbAe) · 빈 슬롯 11개는 url·title·price null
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
    disc = doc["disclosure"]["shopping_connect"]
    ok("쇼핑 커넥트 활동의 일환으로" in disc and "수수료를 제공받습니다" in disc,
       "쇼핑 커넥트 필수 대가성 문구(정확)")
    rules = " ".join(doc.get("rules") or [])
    ok("추정" in rules and "금지" in rules, "추정 링크 생성 금지 규칙")
    ok("블로그" in rules and "버드" in rules, "네이버 블로그 자동 포스팅 금지 규칙")
    ok(doc["account"].get("verified") is True and doc["account"].get("login_state") == "owner_link_provided",
       "계정 상태 — 대표 전달 실링크 확인(자동화 세션은 캡차 미통과)")

    print("[2] 슬롯 12개 — 첫 실데이터 1 · 빈 슬롯 11")
    slots = doc.get("slots") or []
    ok(len(slots) == 12, f"슬롯 {len(slots)}개 (12개)")
    ok([s["id"] for s in slots] == [f"nv-{i:02d}" for i in range(1, 13)], "id nv-01..nv-12 연속")
    ok([s["code"] for s in slots] == [f"N{i:02d}" for i in range(1, 13)], "code N01..N12 연속")
    empty = [s for s in slots if s["status"] == "empty"]
    verified = [s for s in slots if s["status"] == "verified"]
    ok(len(empty) == 11 and len(verified) == 1, f"빈 슬롯 {len(empty)} · verified {len(verified)}")
    ok(all(s.get("url") is None and s.get("title") is None and s.get("price") is None for s in empty),
       "빈 슬롯 url·title·price 모두 null (추정 링크 0건)")
    v = verified[0]
    ok(v["id"] == "nv-01" and v["url"] == "https://naver.me/FIcDPbAe", "nv-01 첫 실데이터 — naver.me/FIcDPbAe")
    ok("가습기" in v["title"] and "1L" in v["title"] and "스테나" in v["title"],
       "nv-01 상품명 — 스테나 하토 레인 초음파 가습기 (1L)")
    ok(bool(v["verified_at"]) and bool(v["evidence"]) and v.get("price") is None,
       "nv-01 verified 3박자 · 가격은 미확인 null")
    ok(doc["counts"] == {"slots_total": 12, "slots_empty": 11, "slots_verified": 1}, "counts 일치")
    ok(doc["adpost"].get("email_verified") is False, "애드포스트 — 메일 인증키 수신·인증 완료는 미확인(정직)")
    # 쿠팡 링크 허브 번호와 안 겹침
    hub = os.path.join(ROOT, "data", "link-hub-products.json")
    if os.path.exists(hub):
        h = json.load(open(hub, encoding="utf-8"))
        cids = {str(it.get("id")) for it in h.get("items") or []}
        ok(not ({s["id"] for s in slots} & cids), "쿠팡 링크 허브 번호와 안 겹침(nv- 접두)")

    print("[3] 검증기 — negative 케이스")
    bad = copy.deepcopy(doc)
    bad["slots"][1].update({"status": "verified", "url": "https://naver.me/abc123",
                            "verified_at": "2026-12-23T09:00:00+09:00", "evidence": "발급 화면 캡처"})
    bad["counts"] = {"slots_total": 12, "slots_empty": 10, "slots_verified": 2}
    ok(NV.validate(bad) == [], "verified + 네이버 url + 시각 + 증거 → 통과")
    bad2 = copy.deepcopy(doc)
    bad2["slots"][1].update({"status": "verified", "url": "https://link.coupang.com/a/xxxx"})
    bad2["counts"] = {"slots_total": 12, "slots_empty": 10, "slots_verified": 2}
    errs = NV.validate(bad2)
    ok(any("네이버가 아님" in e for e in errs) and any("verified_at" in e for e in errs) and any("evidence" in e for e in errs),
       "verified 인데 쿠팡 도메인·시각·증거 없음 → 차단")
    bad3 = copy.deepcopy(doc)
    bad3["slots"][2].update({"url": "https://naver.me/guessed"})
    ok(any("empty 슬롯에 url" in e for e in NV.validate(bad3)), "empty 슬롯에 url 넣으면 차단(추정 링크 금지)")
    bad4 = copy.deepcopy(doc)
    bad4["slots"][2]["id"] = "nv-01"
    ok(any("중복" in e for e in NV.validate(bad4)), "슬롯 id 중복 차단")

    print("[4] 개인정보 · 자동 포스팅 금지")
    hay = json.dumps(doc, ensure_ascii=False)
    ok(not NV.PHONE_RX.search(NV._strip_urls(hay)), "전화번호 0건")
    ok(not NV.EMAIL_RX.search(hay), "이메일 0건")
    ok("PostWrite" not in hay and "blog_publish" not in hay, "네이버 블로그 자동 발행 코드·글쓰기 URL 없음")
    ok("m.blog.naver.com" in hay and "naver.me/FIcDPbAe" in hay, "원글·제휴 링크는 증거로만 기록")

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
