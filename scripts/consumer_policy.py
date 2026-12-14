#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""소비자 상품·페이지 상업성 게이트 — 내부어·개인정보·보고서투를 발행 전에 막는다.

왜 필요한가 (2026-12-14 대표 지시)
  "나이트호크,새벽엔진에 결과물을 확인하니 무슨 리포트가 결과물이냐. 저건 나한테 보고하는
   내용일뿐인데?"
  "지금껏 만든것들이 안팔리는이유가 상품성이 떨어진다. 다 검수해서 진짜 상업화된 상품으로
   탈바꿈해라. 이상한 나와 연관관계된 내용이나 다른작업과 연계해서 내용이 기재된걸 정정해라"
  → 소비자가 보는 상품 페이지·가이드·전자책·쇼핑 허브에는
    ① 대표 개인·가족·매장 이름  ② 내부 시스템 이름(나이트호크·새벽엔진·캡틴·피클)
    ③ 작업 보고서 말투(리포트·회차·트랙·점검 결과·무인 가동)  가 **한 글자도** 남으면 안 된다.

무엇을 하나
  · check(text)   → 발견된 금칙어 목록(코드·문구·위치)
  · verdict(text) → 상업성 점수(0~100)와 통과 여부 — 실질 효용(숫자·표·체크리스트)까지 본다
  · main()        → 파일/문구 단위 CLI 검사 (returncode 1 이면 발행 금지)

쓰는 곳
  · scripts/three_gate.py   — 2차(피클) 절대기준 '상업성' 항목
  · scripts/live_publish.py — 가이드·웹툴 페이지를 쓰기 직전
  · scripts/guide_build.py  — 소비자 가이드 생성 직전
  · scripts/seo_commerce.py — 상품·쇼핑 페이지 생성 직전
  · scripts/test_consumer_policy.py — 회귀 시험
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

# ── ① 대표 개인·가족·매장 ──────────────────────────────────────────────────
PERSONAL = [
    ("대표 실명", re.compile(r"장평세|張平世")),
    ("가명", re.compile(r"김하늘")),
    ("매장명", re.compile(r"그린마트")),
    ("부모님 가게", re.compile(r"진주면사무소|국시집")),
    ("개인 사업자", re.compile(r"온달맛집|버섯재배사")),
    ("앱 이름(선행)", re.compile(r"선행\s*(앱|프로젝트|서비스|플랫폼)")),
    ("연락처·계좌", re.compile(r"010-?\d{4}-?\d{4}|349-0206|7000-1858")),
    ("자택 주소", re.compile(r"서대구로8길|위즈덤\s*501")),
]

# ── ② 내부 시스템·작업 주체 ────────────────────────────────────────────────
SYSTEM = [
    ("나이트호크", re.compile(r"나이트호크|Nighthawk", re.I)),
    ("새벽엔진", re.compile(r"새벽엔진|새벽\s*지휘실")),
    ("캡틴 AI", re.compile(r"캡틴\s*AI|캡틴AI|Captain\s*AI", re.I)),
    ("피클", re.compile(r"피클|Pickle", re.I)),
    ("믿음 AI", re.compile(r"믿음\s*(AI|이|아이)")),
    ("지휘실·관제", re.compile(r"지휘실|관제판|관제실|가동\s*현황판|현황판")),
]

# ── ③ 보고서 말투·내부 작업 용어 ───────────────────────────────────────────
REPORT = [
    # '보고서'는 회사 업무 산출물(소비자가 실제로 쓰는 것)일 수 있어 통째로 막지 않는다.
    # 막는 것은 'AI가 나에게 보고하는 문서' 문맥이다.
    ("리포트·보고서", re.compile(r"리포트|분석\s*보고서|현황\s*보고서|결과\s*보고서|운영\s*보고서|일일\s*보고서|주간\s*보고서|보고서\s*형")),
    ("회차", re.compile(r"\d+\s*회차|이번\s*회차|회차마다|회차별")),
    ("트랙", re.compile(r"\d+\s*트랙|트랙\s*[1-9]|트랙별")),
    ("파이프라인", re.compile(r"파이프라인")),
    ("무인·자동 가동", re.compile(r"무인\s*(가동|자동화|운영)|자동\s*가동|자동\s*발행|자동\s*검증")),
    ("점검·검수 결과", re.compile(r"점검\s*결과|검수\s*결과|검증\s*결과|품질\s*점수")),
    ("수익화", re.compile(r"수익화")),
    ("내부 작업", re.compile(r"내부\s*작업|내부\s*용어|작업\s*지시|업무\s*카드")),
    ("보류·게이트", re.compile(r"보류함|돌파\s*큐|게이트\s*통과|3단\s*검증")),
    ("QA 흔적", re.compile(r"HTTP\s*200|og:title|og:image\s*확인|콘솔\s*오류|가로\s*넘침")),
]

# ── ④ 초안·생산 흔적(소비자에게 보이면 안 되는 작업 문구) ──────────────────
DRAFTING = [
    ("제목안·초안", re.compile(r"제목안|부제안|초안\s*[①-⑳]|이\s*카드에서|카드\s*목적|카드\s*구성")),
    ("본문 뼈대", re.compile(r"본문\s*뼈대|글\s*뼈대|뼈대\s*잡기|개요\s*초안")),
    ("발행 순서·채널 문안", re.compile(r"발행\s*순서|채널별\s*문안|업로드\s*대상|업로드\s*순서|복붙\s*세트")),
    ("빈칸·기록표", re.compile(r"빈칸\s*채우기|기록\s*표|작성\s*표\s*채우기")),
    ("해시태그 모음", re.compile(r"해시태그\s*[:：]|#가계부\s*#")),
    ("제작 지시", re.compile(r"그대로\s*써도\s*됩니다|이\s*페이지의\s*체크리스트\s*3줄|말투\s*규칙|표현\s*원칙")),
]

GROUPS = [("개인정보", PERSONAL), ("내부 시스템", SYSTEM), ("보고서 말투", REPORT), ("생산 흔적", DRAFTING)]

BANNED_CODES = {label: group for group, rules in GROUPS for label, _ in rules}


# 사이트가 올라가 있는 저장소·경로 이름은 바꿀 수 없다(주소가 바뀌면 기존 링크가 죽는다).
#   → URL·경로에 들어간 "nighthawk-command" 는 검사 대상에서 뺀다(브랜드 노출이 아니다).
HOST_PATH = re.compile(r"(?:https?://[^\s\"'<>]*?|(?<![\w-]))/nighthawk-command", re.I)


def check(text: str, allow: tuple[str, ...] = ()) -> list[dict]:
    """금칙어 검사 — 발견된 것만 돌려준다(없으면 빈 목록 = 통과)."""
    t = HOST_PATH.sub("", str(text or ""))
    hits: list[dict] = []
    for group, rules in GROUPS:
        for label, rx in rules:
            if label in allow:
                continue
            m = rx.search(t)
            if not m:
                continue
            # '피클'은 요리 재료(오이 피클) 문맥이면 통과시킨다 — 오탐 방지
            if label == "피클" and re.search(r"오이\s*피클|피클\s*(만들|담그|레시피|재료)|장아찌", t):
                continue
            hits.append({"group": group, "label": label, "match": m.group(0)[:24],
                         "at": m.start()})
    return hits


# ── 실질 효용(뜬구름 차단) ─────────────────────────────────────────────────
NUM = re.compile(r"\d")


def value_score(text: str) -> dict:
    """소비자가 바로 쓸 수 있는 내용인가 — 숫자·표·목록·행동 지침의 밀도로 본다."""
    t = str(text or "")
    plain = re.sub(r"<[^>]+>", " ", t)
    digits = len(re.findall(r"\d+(?:[.,]\d+)?", plain))
    units = len(re.findall(r"원|%|명|개|일|개월|시간|분|만원|천원|달러|USD", plain))
    bullets = len(re.findall(r"(?m)^\s*(?:[-•▸]|\d+\.)\s+", plain))
    tables = plain.count("|") // 3
    headings = len(re.findall(r"(?m)^#{1,4}\s+|\n{2}[^\n]{2,40}\n", plain))
    chars = len(plain.strip())
    score = min(40, digits * 1.2) + min(20, units * 1.0) + min(20, bullets * 1.5) + min(10, tables * 3) + min(10, headings * 1.5)
    return {"digits": digits, "units": units, "bullets": bullets, "tables": tables,
            "headings": headings, "chars": chars, "value": round(min(100, score), 1)}


def verdict(text: str, min_value: int = 45, min_chars: int = 400) -> dict:
    """(통과 여부, 이유, 점수). 금칙어 0건 + 실질 효용 최소선."""
    hits = check(text)
    vs = value_score(text)
    ok = True
    why = ""
    if hits:
        ok = False
        why = "금칙어 " + ", ".join(f"{h['label']}({h['match']})" for h in hits[:3])
    elif vs["chars"] < min_chars:
        ok = False
        why = f"분량 부족({vs['chars']}자 < {min_chars}자)"
    elif vs["value"] < min_value:
        ok = False
        why = f"실질 효용 부족(점수 {vs['value']} < {min_value}) — 숫자·표·체크리스트가 필요합니다"
    return {"ok": ok, "why": why, "hits": hits, "value": vs}


def scan_file(path: str, min_value: int = 0, min_chars: int = 0) -> dict:
    with open(path, encoding="utf-8") as f:
        s = f.read()
    # 태그·스크립트를 걷어낸 '눈에 보이는 글'만 본다(코드의 클래스명은 오탐이 크다)
    body = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", body)
    v = verdict(text, min_value=min_value, min_chars=min_chars)
    v["path"] = path
    return v


def main() -> int:
    ap = argparse.ArgumentParser(description="소비자 페이지 상업성 게이트")
    ap.add_argument("--text", default="")
    ap.add_argument("--file", default="")
    ap.add_argument("--dir", default="", help="폴더 안 *.html 전수 검사")
    ap.add_argument("--min-value", type=int, default=0)
    ap.add_argument("--min-chars", type=int, default=0)
    a = ap.parse_args()

    if a.dir:
        bad = []
        n = 0
        for fn in sorted(os.listdir(a.dir)):
            if not fn.endswith(".html"):
                continue
            n += 1
            r = scan_file(os.path.join(a.dir, fn), a.min_value, a.min_chars)
            if not r["ok"]:
                bad.append(r)
        print(json.dumps({"ok": not bad, "scanned": n, "failed": len(bad),
                          "items": [{"path": os.path.basename(b["path"]), "why": b["why"]} for b in bad]},
                         ensure_ascii=False, indent=1))
        return 0 if not bad else 1

    text = a.text
    if a.file:
        r = scan_file(a.file, a.min_value, a.min_chars)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if r["ok"] else 1
    if not text:
        text = sys.stdin.read()
    r = verdict(text, min_value=a.min_value, min_chars=a.min_chars)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
