#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""콘텐츠 정책 게이트 — 발행 전 '절대 금지' 문구를 한 곳에서 막는다.

왜 필요한가 (2026-12-12~13 대표 반복 지시)
  "피클홍보영상 내가 쓰지말랬자나"
  "피클(Pickle) 앱 홍보·AI 비서 홍보·친추 추천코드 영상/카드 절대 생성 및 발행 금지"
  대기열·생성기가 계속 피클 홍보 카드를 만들어 인스타·유튜브에 올리려 했다. 규칙이 여러 파일에
  흩어져 있으면 한 곳이 빠질 때 그대로 나간다. 그래서 **발행 직전 한 번** 이 파일을 통과시킨다.

무엇을 막나
  ① 피클 앱·AI 비서 홍보   — '피클', 'PICKLE', pickle.com, 'AI 비서' 홍보 문맥
  ② 친구추천·추천코드      — '친추', '추천코드', 'referral', 추천 링크
  ③ 앱 설치·가입 유도 문구 — '앱 설치', '앱 다운로드', '지금 가입', '초대코드'
  단, 아래는 막지 않는다(오탐 방지)
   · 단어 자체가 없는 일반 생산성·AI 도구 글
   · '피클'이 재료(음식)로만 쓰인 요리 글 — 요리 문맥이면 통과

쓰는 법
    python3 scripts/content_policy.py --text "검사할 문구"
    from content_policy import promo_block
    ok, why = promo_block(title + "\n" + body)      # ok=False 면 생성·발행 금지
"""
from __future__ import annotations

import argparse
import json
import re
import sys

# ── ① 앱·AI 비서 홍보 ────────────────────────────────────────────────────────
APP_PROMO = [
    ("피클 앱 홍보", re.compile(r"피클\s*(앱|어플|서비스|AI|에이아이|다운|설치|가입|초대|친구|추천)|"
                              r"(앱|서비스|AI)[^.\n]{0,12}피클")),
    ("PICKLE 홍보", re.compile(r"\bPICKLE\b|\bpickle\.com\b|\bPickle\s+(app|AI|assistant)", re.I)),
    ("AI 비서 홍보", re.compile(r"AI\s*비서|인공지능\s*비서|나\s*대신\s*일하는\s*(AI|에이아이)|"
                              r"(내|나의)\s*(AI|에이아이)\s*(비서|앱)")),
    ("앱 설치·가입 유도", re.compile(r"앱\s*(설치|다운로드|다운)|스토어에서\s*(설치|다운)|"
                                r"지금\s*(가입|설치)|무료로\s*(가입|시작)|프로필\s*링크에서\s*시작")),
]

# ── ② 친구추천·추천코드 ──────────────────────────────────────────────────────
REFERRAL = [
    ("친구추천", re.compile(r"친\s*추|친구\s*추천|초대\s*코드|초대\s*링크|referral|invite\s*code", re.I)),
    ("추천코드", re.compile(r"추천\s*코드|추천\s*인\s*코드|프로모\s*코드|referral\s*code", re.I)),
    ("추천 링크", re.compile(r"추천\s*링크|내\s*링크로\s*가입|링크로\s*가입하면")),
]

# ── 요리 문맥(오탐 예외) ─────────────────────────────────────────────────────
COOKING = re.compile(r"오이\s*피클|피클\s*(만들|담그|레시피|재료)|절임|장아찌")

BLOCKS = APP_PROMO + REFERRAL


def promo_block(text: str) -> tuple[bool, str]:
    """(통과 여부, 막은 이유). 통과면 (True, "").

    두 겹으로 본다 — 여기 규칙(더 넓다: AI 비서·추천코드 일반) + security_gate.promo_blocked(공용 규칙).
    """
    t = str(text or "")
    if not t.strip():
        return False, "빈 문구"
    try:
        import security_gate as SG
        hits = SG.promo_blocked(t)
        if hits:
            return False, "금지 문구(" + str(hits[0]['kind']) + ")"
    except Exception:                                    # noqa: BLE001
        pass
    # 요리 글은 '피클' 단어만으로 막지 않는다 — 단, 추천코드·앱 홍보는 그대로 막는다.
    cooking = bool(COOKING.search(t))
    for label, rx in BLOCKS:
        m = rx.search(t)
        if not m:
            continue
        if cooking and label.startswith("피클 앱"):
            continue
        return False, f"금지 문구({label}) — '{m.group(0)[:24]}'"
    return True, ""


def scan(text: str) -> dict:
    ok, why = promo_block(text)
    return {"ok": ok, "why": why, "rule": "피클·AI비서·친추/추천코드 홍보는 생성·발행 금지(2026-12-12 대표 지시)"}


def main() -> int:
    ap = argparse.ArgumentParser(description="피클 홍보·친추 금지 게이트")
    ap.add_argument("--text", default="")
    ap.add_argument("--file", default="")
    a = ap.parse_args()
    text = a.text
    if a.file:
        with open(a.file, encoding="utf-8") as f:
            text = f.read()
    if not text:
        text = sys.stdin.read()
    r = scan(text)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
