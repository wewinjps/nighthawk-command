#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""네이버 쇼핑 커넥트·애드포스트 제휴 링크 슬롯 — 스키마 검증기 (2026-12-23).

배경
  · 대표가 네이버 쇼핑 커넥트(브랜드 커넥트)·애드포스트에 가입 (2026-12-22 22:55 KST)
  · 2026-12-23 08:06 KST 현재 네이버 로그인은 보안 캡차(가상 영수증) 대기 — 아직 내부 상태 미확인
  · 그래서 **추정 링크를 만들지 않는다**: 빈 슬롯/스키마만 준비하고, 실제 발급된 링크가 확인될 때만
    status=verified 로 바꾼다.

사용
    python3 scripts/naver_affiliate_slots.py --check     # 검증만 (파일 안 씀)

규칙(validate 가 강제)
  ① status=empty 슬롯은 url·title·price 모두 null — 빈 슬롯을 화면에 노출하지 않는다.
  ② status=verified 는 url + verified_at + evidence 가 3박자, url 은 네이버 도메인만.
  ③ id 재사용 금지 — 쿠팡 링크 허브(1~18)와 안 겹치게 nv- 접두.
  ④ 네이버 블로그 자동 포스팅 금지(대표가 '버드'로 직접 작성) · 애드포스트는 상태만 기록.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PATH = os.path.join(ROOT, "data", "naver-affiliate-slots.json")

STATUSES = ("empty", "pending", "verified")
# 실제 네이버 제휴 링크가 될 수 있는 도메인만 허용 (추정·타사 링크 차단)
NAVER_HOSTS = (
    "naver.me",
    "brandconnect.naver.com",
    "shopping.naver.com",
    "m.shopping.naver.com",
    "search.shopping.naver.com",
    "adcr.naver.com",
    "cr.naver.com",
)
REQUIRED_KEYS = ("schema", "brand", "channel", "programs", "status", "updated_at",
                 "hub_url", "disclosure", "rules", "slots", "adpost", "counts")
PHONE_RX = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?0?1[016789][-.\s]?\d{3,4}[-.\s]?\d{4}")
EMAIL_RX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def load(path: str | None = None) -> dict:
    with open(path or PATH, encoding="utf-8") as f:
        return json.load(f)


def _host(url: str) -> str:
    m = re.match(r"^https?://([^/?#]+)", str(url or ""), re.I)
    return m.group(1).lower() if m else ""


def _strip_urls(text: str) -> str:
    """URL 안의 긴 숫자(상품 번호 등)가 전화번호 패턴에 오탐하지 않게 URL 을 빼고 검사한다."""
    return re.sub(r"https?://\S+", " ", str(text or ""))


def validate(doc: dict) -> list[str]:
    errs: list[str] = []
    for k in REQUIRED_KEYS:
        if k not in doc:
            errs.append("필수 키 없음: %s" % k)
    if doc.get("schema") != 1:
        errs.append("schema != 1")
    if doc.get("channel") != "naver":
        errs.append("channel != naver")
    progs = doc.get("programs") or []
    for want in ("naver_shopping_connect", "naver_adpost"):
        if want not in progs:
            errs.append("programs 에 %s 없음" % want)
    disc = doc.get("disclosure") or {}
    sc_disc = str(disc.get("shopping_connect") or "")
    if "수수료" not in sc_disc or ("제휴" not in sc_disc and "쇼핑 커넥트" not in sc_disc):
        errs.append("disclosure.shopping_connect 에 쇼핑 커넥트·수수료 고지 없음")
    if "애드포스트" not in str(disc.get("adpost") or ""):
        errs.append("disclosure.adpost 에 애드포스트 고지 없음")
    rules = " ".join(str(r) for r in doc.get("rules") or [])
    if "블로그 자동 포스팅" not in rules and "블로그" not in rules:
        errs.append("rules 에 네이버 블로그 자동 포스팅 금지 규칙 없음")
    if "추정" not in rules:
        errs.append("rules 에 추정 링크 금지 규칙 없음")

    slots = doc.get("slots") or []
    if not slots:
        errs.append("slots 가 비어 있음")
    ids: list[str] = []
    for i, sl in enumerate(slots):
        sid = str(sl.get("id") or "")
        ids.append(sid)
        if not sid.startswith("nv-"):
            errs.append("%d번 슬롯 id 가 nv- 접두가 아님: %s" % (i + 1, sid))
        if sl.get("code") != "N%02d" % (i + 1):
            errs.append("%s code 불일치: %s" % (sid, sl.get("code")))
        if sl.get("program") != "naver_shopping_connect":
            errs.append("%s program 이 naver_shopping_connect 가 아님: %s" % (sid, sl.get("program")))
        st = sl.get("status")
        if st not in STATUSES:
            errs.append("%s status 값이 이상함: %s" % (sid, st))
            continue
        url = sl.get("url")
        if st == "empty":
            for k in ("url", "title", "price"):
                if sl.get(k) is not None:
                    errs.append("%s empty 슬롯에 %s 값이 있음(추정 링크 금지): %r" % (sid, k, sl.get(k)))
        elif st == "verified":
            if not url:
                errs.append("%s verified 인데 url 없음" % sid)
            elif _host(url) not in NAVER_HOSTS:
                errs.append("%s url 도메인이 네이버가 아님: %s" % (sid, url))
            if not sl.get("verified_at"):
                errs.append("%s verified 인데 verified_at 없음" % sid)
            if not sl.get("evidence"):
                errs.append("%s verified 인데 evidence 없음" % sid)
        elif st == "pending":
            # 발급 진행 중 — url 은 아직 없어야 한다(확인 전 링크 금지)
            if url and _host(url) not in NAVER_HOSTS:
                errs.append("%s pending url 도메인이 네이버가 아님: %s" % (sid, url))
    if len(set(ids)) != len(ids):
        errs.append("슬롯 id 중복: %s" % ids)

    counts = doc.get("counts") or {}
    if counts.get("slots_total") != len(slots):
        errs.append("counts.slots_total != 슬롯 수 (%s != %s)" % (counts.get("slots_total"), len(slots)))
    if counts.get("slots_empty") != sum(1 for s in slots if s.get("status") == "empty"):
        errs.append("counts.slots_empty 불일치")
    if counts.get("slots_verified") != sum(1 for s in slots if s.get("status") == "verified"):
        errs.append("counts.slots_verified 불일치")

    ad = doc.get("adpost") or {}
    if not ad.get("status"):
        errs.append("adpost.status 없음")
    if ad.get("email_verified") is True and not ad.get("verified_at"):
        errs.append("adpost email_verified=true 인데 verified_at 없음")

    hay = json.dumps(doc, ensure_ascii=False)
    if PHONE_RX.search(_strip_urls(hay)):
        errs.append("전화번호 의심 문자열 발견")
    if EMAIL_RX.search(hay):
        errs.append("이메일 의심 문자열 발견")
    return errs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="네이버 쇼핑 커넥트·애드포스트 제휴 링크 슬롯 검증")
    ap.add_argument("--check", action="store_true", help="검증만")
    ap.add_argument("--path", default=PATH)
    a = ap.parse_args(argv)
    doc = load(a.path)
    errs = validate(doc)
    if a.check:
        print(json.dumps({"ok": not errs, "errors": errs, "slots": len(doc.get("slots") or [])}, ensure_ascii=False))
        return 0 if not errs else 1
    print(json.dumps({"ok": not errs, "errors": errs}, ensure_ascii=False))
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
