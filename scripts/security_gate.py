#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""보안 게이트(Security Gate) — 발행 전 '필수' 검사. 하나라도 걸리면 점수 0 · 즉시 폐기.

왜 필요한가(2026-12-13 대표 지시)
  품질 100점만 보고 발행하면, 모델이 API 키를 흉내 내 만든 문자열·개인정보·XSS 패턴이
  그대로 공개 페이지에 나간다. 보안은 '감점 항목'이 아니라 **통과/폐기**로 갈라야 한다.

검사 항목
  ① 비밀키 패턴: sk-, sk-or-v1-, AIza, ghp_, github_pat_, gsk_, xoxb-, AKIA, Bearer 토큰
  ② 개인정보: 주민등록번호·카드번호·계좌번호·휴대폰·이메일·실명(장평세/김하늘)·상세주소
  ③ 실행 코드/XSS: <script>, on*=(이벤트 핸들러), javascript:, <iframe>, <object>, data:text/html, eval(
  ④ 의심 URL: http://(비암호화), 단축 URL(bit.ly 등), IP 주소 URL, punycode(xn--), 자격증명 포함 URL

사용
    python3 scripts/security_gate.py --text "검사할 글"
    from security_gate import scan
    r = scan(text)   # {"ok": bool, "score_cap": 0|100, "findings": [{"kind","where","sample"}]}
"""
from __future__ import annotations

import argparse
import json
import re
import sys

SECRET_PATTERNS = [
    ("API 키(sk-)", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}")),
    ("OpenRouter 키", re.compile(r"\bsk-or-v1-[0-9a-f]{16,}")),
    ("구글 API 키", re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}")),
    ("GitHub 토큰(ghp_)", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("GitHub PAT(github_pat_)", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}")),
    ("Groq 키(gsk_)", re.compile(r"\bgsk_[A-Za-z0-9]{20,}")),
    ("Slack 토큰", re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}")),
    ("AWS 키", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Bearer 토큰", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{20,}")),
]

PII_PATTERNS = [
    ("주민등록번호", re.compile(r"\b\d{6}\s?-\s?\d{7}\b")),
    ("카드번호", re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")),
    # 사업자등록번호(3-2-5)는 계좌가 아니므로 차단 대신 '경고'(마스킹 권고)
    ("계좌번호", re.compile(r"\b(?!\d{3}-\d{2}-\d{5}\b)\d{2,6}-\d{2,6}-\d{4,8}\b")),
    ("휴대폰 번호", re.compile(r"\b01[016789][-\s]?\d{3,4}[-\s]?\d{4}\b")),
    ("이메일 주소", re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")),
    ("실명", re.compile(r"장평세|김하늘")),
    ("상세주소", re.compile(r"대구광역시\s*\S*구\s*\S*로\s*\d")),
]

XSS_PATTERNS = [
    ("script 태그", re.compile(r"<\s*script\b", re.I)),
    ("인라인 이벤트 핸들러", re.compile(r"<[^>]{0,200}\bon(?:load|error|click|mouseover|focus|submit)\s*=", re.I)),
    ("javascript: URL", re.compile(r"javascript\s*:", re.I)),
    ("iframe/object 삽입", re.compile(r"<\s*(?:iframe|object|embed)\b", re.I)),
    ("data:text/html", re.compile(r"data:text/html", re.I)),
    ("eval( 실행", re.compile(r"\beval\s*\(", re.I)),
]

SHORTENERS = ("bit.ly", "t.co", "tinyurl.com", "goo.gl", "is.gd", "ow.ly", "buff.ly", "cutt.ly")
URL_RE = re.compile(r"""https?://[^\s<>"')\]]{4,500}""", re.I)


def scan(text: str) -> dict:
    """글 전체를 검사한다. findings 가 하나라도 있으면 발행 불가(점수 0)."""
    t = str(text or "")
    findings: list[dict] = []

    def add(kind: str, m: re.Match | None, sample: str = "") -> None:
        raw = sample or (m.group(0) if m else "")
        masked = (raw[:4] + "…" + raw[-2:]) if len(raw) > 8 else "…"
        findings.append({"kind": kind, "sample": masked})

    for label, rx in SECRET_PATTERNS:
        m = rx.search(t)
        if m:
            add("비밀키 노출 · " + label, m)
    for label, rx in PII_PATTERNS:
        m = rx.search(t)
        if m:
            # 이메일은 '수신 동의 안내' 같은 문맥에서도 위험하므로 그대로 막는다(공개 페이지에 개인 연락처 금지).
            add("개인정보 · " + label, m)
    for label, rx in XSS_PATTERNS:
        m = rx.search(t)
        if m:
            add("실행 코드/XSS · " + label, m)

    urls = URL_RE.findall(t)
    bad_urls = 0
    for u in urls:
        low = u.lower()
        if low.startswith("http://"):
            add("의심 URL · 비암호화(http)", None, u)
            bad_urls += 1
        if any(s in low for s in SHORTENERS):
            add("의심 URL · 단축 URL", None, u)
            bad_urls += 1
        if re.search(r"https?://(?:\d{1,3}\.){3}\d{1,3}", low):
            add("의심 URL · IP 주소", None, u)
            bad_urls += 1
        if "xn--" in low:
            add("의심 URL · punycode", None, u)
            bad_urls += 1
        if "@" in u.split("//", 1)[-1].split("/")[0]:
            add("의심 URL · 자격증명 포함", None, u)
            bad_urls += 1
        if bad_urls >= 6:
            break

    # 경고(차단 아님) — 사업자등록번호처럼 공개 가능하나 마스킹이 권장되는 값
    warnings = []
    for m in re.finditer(r"\b\d{3}-\d{2}-\d{5}\b", t):
        warnings.append({"kind": "식별번호(사업자등록번호) — 마스킹 권장", "sample": m.group(0)[:3] + "-••-•••••"})
    ok = not findings
    return {
        "ok": ok,
        "score_cap": 100 if ok else 0,
        "findings": findings[:12],
        "warnings": warnings[:6],
        "count": len(findings),
        "rule": "보안 항목은 감점이 아니라 통과/폐기 — 하나라도 걸리면 발행 0건(점수 0)",
        "items": {
            "비밀키": sum(1 for f in findings if f["kind"].startswith("비밀키")),
            "개인정보": sum(1 for f in findings if f["kind"].startswith("개인정보")),
            "실행코드": sum(1 for f in findings if f["kind"].startswith("실행 코드")),
            "의심URL": sum(1 for f in findings if f["kind"].startswith("의심 URL")),
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="보안 게이트 — 발행 전 필수 검사")
    ap.add_argument("--text", default="")
    ap.add_argument("--file", default="")
    a = ap.parse_args()
    t = a.text
    if a.file:
        with open(a.file, encoding="utf-8") as f:
            t = f.read()
    r = scan(t)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
