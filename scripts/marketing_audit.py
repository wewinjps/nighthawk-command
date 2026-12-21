#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🔎 마케팅 점검 — 카피·전환율(CRO)·SEO·가상 구매자 검증·UI 다듬기 체크리스트

2026-12-21 대표 지시(#56856 이미지) — 클로드 플러그인 20종 중 실제로 공개된 오픈소스
규칙(카피·전환율·SEO·가상 구매자 검증·UI 다듬기)을 우리 파이프라인에 흡수.

어디서 왔나 (전부 실제 GitHub 공개 저장소 · 라이선스 확인됨 — docs/third-party/에 원문 보관)
  · coreyhaines31/marketingskills (MIT)      — CRO·카피라이팅·카피편집(7 sweeps)·SEO 감사
  · AgriciDaniel/claude-seo (MIT)            — SEO 감사 우선순위·기술/온페이지/AI 검색(GEO)
  · Jakeschincariol/founder-skill (MIT)      — founder-consumer: 가상 구매자 100명 패널
  · pbakaus/impeccable (Apache-2.0)          — UI 모드·critique·audit·polish
  · Leonxlnx/taste-skill (MIT)               — 디자인 방향·플레인 카피·화면 점검
  · charlie947/social-media-skills (MIT)     — 훅(40자 2줄)·게시글 5항목 점수

무엇을 하나
  1) data/marketing-audit-checklist.json — 위 저장소의 규칙을 우리 말로 요약·재구성한 체크리스트
     (자동 점검 가능한 항목은 auto 키로 표시, 나머지는 사람이 [ ]로 확인).
  2) 텍스트/HTML/URL을 넣으면 자동 점검(카피 AI-tell·금지어·문장 길이·CTA, SEO 타이틀·메타·
     H1·alt·canonical·JSON-LD·robots/sitemap/llms.txt)을 돌려 점수와 지적을 보여 준다.
  3) 가상 구매자 검증: 제품 브리프(JSON)로 구매자 페르소나 패널(기본 100명, 빠른 20명)을
     만들고, 답을 모아 세그먼트별 구매율·이유 Top·바꿀 점을 집계한다.
     * 정직한 한계: 시뮬레이션 구매자는 동조 편향이 있어 구매율은 '상한선'이다. 실제 사람으로 확인한다.
  4) 0원·외부 호출 없음(선택한 --url 조회만 urllib로 1회씩). 지어낸 수치는 '확인 필요'로 남긴다.

사용
    python3 scripts/marketing_audit.py --verify                 # 체크리스트 데이터 검증
    python3 scripts/marketing_audit.py --checklist              # 전체 체크리스트
    python3 scripts/marketing_audit.py --checklist copy,seo     # 일부 카테고리
    python3 scripts/marketing_audit.py --text draft.md          # 카피 문안 자동 점검
    python3 scripts/marketing_audit.py --html index.html        # HTML 자동 점검
    python3 scripts/marketing_audit.py --url https://...        # URL 자동 점검(robots 포함)
    python3 scripts/marketing_audit.py --buyer brief.json       # 가상 구매자 패널 생성
    python3 scripts/marketing_audit.py ... --json               # JSON으로 출력
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_FILE = os.path.join(ROOT, "data", "marketing-audit-checklist.json")
UA = "Mozilla/5.0 (compatible; NighthawkMarketingAudit/1.0; +https://wewinjps.github.io/nighthawk-command/)"

SEVERITIES = ("high", "medium", "low")
STATUS_ICON = {"pass": "✅", "warn": "⚠️", "fail": "❌", "info": "ℹ️"}
PENALTY = {"fail": {"high": 15, "medium": 8, "low": 3}, "warn": {"high": 7, "medium": 4, "low": 2}}

# 자동 점검 규칙 id — 체크리스트의 "auto" 값과 이 목록이 일치해야 한다.
AUTO_RULE_IDS = {
    "contrast_reveal", "stock_phrase", "self_answered_q", "em_dash", "filler", "buzzword",
    "long_sentence", "passive_voice", "weak_cta",
    "title_length", "meta_description", "h1_single", "head_basics", "image_alt", "jsonld",
    "resource_paths",
}

# ── 카피 자동 감지 패턴 (marketingskills/copy-editing 'AI-Tell Check' + copywriting 'No AI Tells') ──
HANGUL_RE = re.compile(r"[가-힣]")
PATTERNS: list[dict] = [
    {
        "key": "contrast_reveal",
        "label": "'~이 아니라 ~' 대조 공개문",
        "severity": "medium",
        "regex": [
            re.compile(r"(?i)\b(?:it'?s|it is|this is|we are|we're)\s+not\s+(?:just\s+|only\s+)?[^.!?\n]{1,40}?(?:,|\s)\s*(?:it'?s|it is|but)\b"),
            re.compile(r"(?:단순한|그냥|그저)\s*[^.!?\n]{1,20}?(?:이|가)\s*아니라"),
            re.compile(r"[가-힣A-Za-z0-9]{1,20}(?:이|가)\s*아닌\s*,?\s*[^.!?\n]{1,20}?(?:이다|입니다|이다\.)"),
        ],
    },
    {
        "key": "stock_phrase",
        "label": "진부한 오프너·상투어",
        "severity": "medium",
        "regex": [re.compile(r"(?i)(in today'?s fast-paced world|here'?s the thing|say goodbye to|unlock the power of|take it to the next level|reimagined|game[- ]?changer|세상이 빠르게 변하는|오늘날과 같은|놀라운|혁신적인|압도적인|차원이 다른|게임 체인저)")],
    },
    {
        "key": "self_answered_q",
        "label": "자문자답·콜론 공개",
        "severity": "medium",
        "regex": [re.compile(r"(?i)(\bthe result\?|\bthe best part:|\bwhy\?|\b결과는\?|\b핵심은\s*:|\b왜냐면\?)")],
    },
    {
        "key": "em_dash",
        "label": "엠대시(—) 사용",
        "severity": "low",
        "regex": [re.compile(r"—")],
    },
    {
        "key": "filler",
        "label": "약한 강조어·군더더기",
        "severity": "low",
        "regex": [re.compile(r"(?i)\b(very|really|extremely|incredibly|just|actually|basically|literally)\b"), re.compile(r"(정말|매우|진짜|그냥|사실|기본적으로)\s")],
    },
    {
        "key": "buzzword",
        "label": "뜬구름 어휘",
        "severity": "medium",
        "regex": [re.compile(r"(?i)\b(seamless(?:ly)?|robust|powerful|leverage|utilize|streamline|innovative|cutting[- ]edge|facilitate|empower)\b"), re.compile(r"(무결점|완벽한|최고의|최상의|프리미엄급|차세대)")],
    },
    {
        "key": "passive_voice",
        "label": "수동태/피동 표현",
        "severity": "low",
        "regex": [re.compile(r"(?i)\b(?:is|are|was|were|be|been|being)\s+[a-z]+(?:ed|en)\b"), re.compile(r"(되어\s*있|되어진|에\s*의해)")],
    },
]
WEAK_CTAS = {
    "submit", "sign up", "signup", "learn more", "click here", "get started", "read more",
    "제출", "신청", "신청하기", "더보기", "자세히", "자세히 보기", "확인", "보내기", "등록", "로그인",
}


# ── 체크리스트 로드·검증 ─────────────────────────────────────────────────────
def load_checklist(path: str = DATA_FILE) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def verify_checklist(data: dict) -> list[str]:
    problems: list[str] = []
    allowed = set(data.get("allowed_licenses") or [])
    sources = data.get("sources") or []
    cats = data.get("categories") or []
    if not isinstance(sources, list) or not sources:
        problems.append("sources가 비어 있음")
    if not isinstance(cats, list) or not cats:
        problems.append("categories가 비어 있음")

    src_ids: set[str] = set()
    for s in sources:
        sid = s.get("id") or "(no id)"
        if sid in src_ids:
            problems.append(f"source id 중복: {sid}")
        src_ids.add(sid)
        for k in ("name", "repo", "url", "license", "copyright"):
            if not str(s.get(k) or "").strip():
                problems.append(f"source {sid}: {k} 누락")
        if allowed and s.get("license") not in allowed:
            problems.append(f"source {sid}: 허용 외 라이선스 {s.get('license')}")
        if s.get("repo") and "/" not in s["repo"]:
            problems.append(f"source {sid}: repo 형식 오류 {s['repo']}")
        if s.get("url") and not str(s["url"]).startswith("https://github.com/"):
            problems.append(f"source {sid}: GitHub URL 아님 {s['url']}")

    cat_ids: set[str] = set()
    check_ids: set[str] = set()
    for c in cats:
        cid = c.get("id") or "(no id)"
        if cid in cat_ids:
            problems.append(f"category id 중복: {cid}")
        cat_ids.add(cid)
        checks = c.get("checks") or []
        if len(checks) < 3:
            problems.append(f"category {cid}: 체크 항목 3개 미만({len(checks)})")
        for ref in c.get("sources") or []:
            if ref not in src_ids:
                problems.append(f"category {cid}: 알 수 없는 source {ref}")
        for ch in checks:
            chid = ch.get("id") or "(no id)"
            if chid in check_ids:
                problems.append(f"check id 중복: {chid}")
            check_ids.add(chid)
            if not chid.startswith(cid + "."):
                problems.append(f"check id가 category 접두사와 다름: {chid}")
            if ch.get("severity") not in SEVERITIES:
                problems.append(f"check {chid}: severity 오류 {ch.get('severity')}")
            if not str(ch.get("title") or "").strip() or not str(ch.get("prompt") or "").strip():
                problems.append(f"check {chid}: title/prompt 누락")
            auto = ch.get("auto")
            if auto is not None and auto not in AUTO_RULE_IDS:
                problems.append(f"check {chid}: 알 수 없는 auto 규칙 {auto}")
    for key in ("copy", "cro", "seo", "buyer", "ui"):
        if key not in cat_ids:
            problems.append(f"필수 카테고리 누락: {key}")
    return problems


def checklist_text(data: dict, only: list[str] | None = None) -> str:
    cats = data.get("categories") or []
    lines = [f"# ✅ {data.get('title', '마케팅 점검 체크리스트')}", ""]
    for c in cats:
        if only and c["id"] not in only:
            continue
        lines.append(f"## [{c['id']}] {c['label']} — {c.get('goal', '')}")
        lines.append(f"출처: {', '.join(c.get('sources') or [])}")
        for ch in c.get("checks") or []:
            auto = f" (자동: {ch['auto']})" if ch.get("auto") else ""
            lines.append(f"- [ ] [{ch['severity']}] **{ch['title']}**{auto}")
            lines.append(f"      {ch['prompt']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# ── 카피 자동 감지 ───────────────────────────────────────────────────────────
def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"[.!?。！？\n]+", text or "") if s.strip()]


def analyze_text(text: str) -> dict:
    text = text or ""
    sentences = split_sentences(text)
    long_sentences = []
    for s in sentences:
        hangul = bool(HANGUL_RE.search(s))
        words = len(s.split())
        chars = len(s)
        if (hangul and chars > 70) or ((not hangul) and words > 25):
            long_sentences.append(s[:80])
    hits = []
    for p in PATTERNS:
        matches: list[str] = []
        for rx in p["regex"]:
            for m in rx.finditer(text):
                val = (m.group(0) or "").strip()
                if val and val not in matches:
                    matches.append(val)
        if matches:
            hits.append({
                "key": p["key"], "label": p["label"], "severity": p["severity"],
                "count": len(matches), "matches": matches[:5],
            })
    total_chars = len(text.replace(" ", "").replace("\n", ""))
    return {
        "chars": len(text),
        "chars_no_space": total_chars,
        "sentences": len(sentences),
        "avg_chars_per_sentence": round(len(text) / len(sentences), 1) if sentences else 0,
        "long_sentences": long_sentences[:5],
        "hits": hits,
    }


def weak_cta_labels(labels: list[str]) -> list[str]:
    out = []
    for raw in labels:
        lab = re.sub(r"\s+", " ", (raw or "").strip()).lower()
        if lab and lab in WEAK_CTAS and raw.strip() not in out:
            out.append(raw.strip())
    return out


def _text_check(status: str, detail: str, severity: str = "medium") -> dict:
    return {"status": status, "detail": detail, "severity": severity}


def text_checks(analysis: dict) -> list[dict]:
    """analyze_text 결과를 체크 결과(id 포함) 목록으로 바꾼다."""
    out: list[dict] = []
    by_key = {h["key"]: h for h in analysis["hits"]}
    key_to_id = {
        "contrast_reveal": "copy.ai_tell_contrast",
        "stock_phrase": "copy.ai_tell_stock",
        "self_answered_q": "copy.ai_tell_selfq",
        "em_dash": "copy.ai_tell_emdash",
        "filler": "copy.filler",
        "buzzword": "copy.buzzword",
        "passive_voice": "copy.active_voice",
    }
    for key, chk_id in key_to_id.items():
        h = by_key.get(key)
        if h:
            out.append({"id": chk_id, "status": "warn", "severity": h["severity"],
                        "detail": f"{h['count']}건 — 예: " + " / ".join(h["matches"][:3])})
        else:
            out.append({"id": chk_id, "status": "pass", "severity": "low", "detail": "감지 없음"})
    ls = analysis["long_sentences"]
    if ls:
        out.append({"id": "copy.sentence_length", "status": "warn", "severity": "medium",
                    "detail": f"긴 문장 {len(ls)}개 — 예: {ls[0][:60]}…"})
    else:
        out.append({"id": "copy.sentence_length", "status": "pass", "severity": "low",
                    "detail": f"문장 {analysis['sentences']}개 · 평균 {analysis['avg_chars_per_sentence']}자"})
    return out


def penalty_score(checks: list[dict]) -> tuple[int, str]:
    score = 100
    for c in checks:
        st = c.get("status")
        if st in ("fail", "warn"):
            sev = c.get("severity", "medium")
            score -= PENALTY[st].get(sev, 4)
    score = max(0, min(100, int(round(score))))
    grade = "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 55 else "D"
    return score, grade


# ── HTML 수집·점검 ───────────────────────────────────────────────────────────
@dataclass
class PageFacts:
    title: str = ""
    lang: str = ""
    metas: list[dict] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    h1: list[str] = field(default_factory=list)
    h2: list[str] = field(default_factory=list)
    images: list[dict] = field(default_factory=list)
    buttons: list[str] = field(default_factory=list)
    anchors: list[dict] = field(default_factory=list)
    inputs: int = 0
    labels: int = 0
    jsonld: int = 0
    text_parts: list[str] = field(default_factory=list)


class _Collector(HTMLParser):
    """의존성 없는 최소 HTML 수집기 (제목·메타·H1·img alt·버튼·링크·입력·JSON-LD)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.f = PageFacts()
        self._capture: str | None = None
        self._buf: list[str] = []
        self._anchor: dict | None = None
        self._in_jsonld = False
        self._jsonld_buf: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        tag = tag.lower()
        if tag in ("script", "style", "noscript"):
            if tag == "script" and "ld+json" in a.get("type", "").lower():
                self._in_jsonld = True
                self._jsonld_buf = []
            self._skip += 1
            return
        if tag == "html":
            self.f.lang = a.get("lang", "")
        elif tag == "meta":
            self.f.metas.append(a)
        elif tag == "link":
            self.f.links.append(a)
        elif tag == "img":
            self.f.images.append(a)
        elif tag in ("input", "textarea", "select"):
            self.f.inputs += 1
        elif tag == "label":
            self.f.labels += 1
        elif tag == "title":
            self._start("title")
        elif tag == "h1":
            self._start("h1")
        elif tag == "h2":
            self._start("h2")
        elif tag == "button":
            self._start("button")
        elif tag == "a":
            self._anchor = a
            self._start("a")

    def _start(self, kind: str) -> None:
        self._capture = kind
        self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_jsonld:
            self._jsonld_buf.append(data)
            return
        if self._skip:
            return
        if data.strip():
            self.f.text_parts.append(data.strip())
        if self._capture:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in ("script", "style", "noscript"):
            if self._in_jsonld:
                self._in_jsonld = False
                blob = "".join(self._jsonld_buf).strip()
                try:
                    json.loads(blob)
                    self.f.jsonld += 1
                except Exception:
                    # 깨진 JSON-LD도 존재는 기록(별도 경고 대상)
                    self.f.jsonld += 1
            self._skip = max(0, self._skip - 1)
            return
        if self._capture == "title" and tag == "title":
            self.f.title = " ".join("".join(self._buf).split())
            self._capture = None
        elif self._capture == "h1" and tag == "h1":
            t = " ".join("".join(self._buf).split())
            if t:
                self.f.h1.append(t)
            self._capture = None
        elif self._capture == "h2" and tag == "h2":
            t = " ".join("".join(self._buf).split())
            if t:
                self.f.h2.append(t)
            self._capture = None
        elif self._capture == "button" and tag == "button":
            t = " ".join("".join(self._buf).split())
            if t:
                self.f.buttons.append(t)
            self._capture = None
        elif self._capture == "a" and tag == "a":
            t = " ".join("".join(self._buf).split())
            if self._anchor is not None:
                self.f.anchors.append({"href": self._anchor.get("href", ""), "class": self._anchor.get("class", ""), "text": t, "rel": self._anchor.get("rel", "")})
            self._anchor = None
            self._capture = None


def parse_html(html: str) -> PageFacts:
    c = _Collector()
    try:
        c.feed(html)
        c.close()
    except Exception:
        pass
    return c.f


def audit_html(html: str, source: str = "<html>") -> dict:
    f = parse_html(html)
    checks: list[dict] = []

    # title
    tlen = len(f.title)
    if not f.title:
        checks.append({"id": "seo.title", "status": "fail", "severity": "high", "detail": "타이틀 태그 없음"})
    elif tlen < 15 or tlen > 60:
        checks.append({"id": "seo.title", "status": "warn", "severity": "medium", "detail": f"타이틀 {tlen}자 (권장 15~60자): {f.title[:40]}"})
    else:
        checks.append({"id": "seo.title", "status": "pass", "severity": "high", "detail": f"타이틀 {tlen}자"})

    # meta description
    md = next((m.get("content", "") for m in f.metas if m.get("name", "").lower() == "description"), "")
    if not md:
        checks.append({"id": "seo.meta", "status": "warn", "severity": "medium", "detail": "메타 설명 없음"})
    elif len(md) < 50 or len(md) > 160:
        checks.append({"id": "seo.meta", "status": "warn", "severity": "low", "detail": f"메타 설명 {len(md)}자 (권장 50~160자)"})
    else:
        checks.append({"id": "seo.meta", "status": "pass", "severity": "medium", "detail": f"메타 설명 {len(md)}자"})

    # h1
    if len(f.h1) == 0:
        checks.append({"id": "seo.h1", "status": "fail", "severity": "high", "detail": "H1 없음"})
    elif len(f.h1) > 1:
        checks.append({"id": "seo.h1", "status": "warn", "severity": "medium", "detail": f"H1 {len(f.h1)}개 (1개 권장)"})
    else:
        checks.append({"id": "seo.h1", "status": "pass", "severity": "high", "detail": f"H1 1개: {f.h1[0][:50]}"})

    # head basics: viewport, lang, canonical, og
    viewport = any(m.get("name", "").lower() == "viewport" for m in f.metas)
    og_title = any(m.get("property", "").lower() == "og:title" for m in f.metas)
    og_desc = any(m.get("property", "").lower() == "og:description" for m in f.metas)
    canonical = any("canonical" in l.get("rel", "").lower() for l in f.links)
    missing = []
    if not viewport:
        missing.append("viewport")
    if not f.lang:
        missing.append("lang")
    if not canonical:
        missing.append("canonical")
    if not og_title:
        missing.append("og:title")
    if not og_desc:
        missing.append("og:description")
    if not missing:
        checks.append({"id": "seo.canonical", "status": "pass", "severity": "medium", "detail": "viewport·lang·canonical·OG 있음"})
    else:
        sev = "medium" if "viewport" in missing else "low"
        checks.append({"id": "seo.canonical", "status": "warn", "severity": sev, "detail": "빠진 항목: " + ", ".join(missing)})

    # images alt
    if f.images:
        no_alt = [im.get("src", "")[:60] or "(src 없음)" for im in f.images if not im.get("alt", "").strip()]
        if no_alt:
            checks.append({"id": "seo.images", "status": "warn", "severity": "medium",
                           "detail": f"이미지 {len(f.images)}개 중 alt 없는 것 {len(no_alt)}개 — 예: {no_alt[0]}"})
        else:
            checks.append({"id": "seo.images", "status": "pass", "severity": "medium", "detail": f"이미지 {len(f.images)}개 모두 alt 있음"})
    else:
        checks.append({"id": "seo.images", "status": "info", "severity": "low", "detail": "이미지 없음"})

    # jsonld
    if f.jsonld:
        checks.append({"id": "seo.schema", "status": "pass", "severity": "medium", "detail": f"JSON-LD {f.jsonld}개"})
    else:
        checks.append({"id": "seo.schema", "status": "warn", "severity": "medium", "detail": "JSON-LD 구조화 데이터 없음"})

    # CTA (buttons + button-like anchors)
    cta_labels = list(f.buttons)
    for a in f.anchors:
        cls = a.get("class", "").lower()
        if any(k in cls for k in ("btn", "button", "cta")) and a.get("text"):
            cta_labels.append(a["text"])
    weak = weak_cta_labels(cta_labels)
    if not cta_labels:
        checks.append({"id": "cro.cta_primary", "status": "warn", "severity": "high", "detail": "버튼·CTA 후보를 찾지 못함 — 주 행동을 확인"})
    elif weak:
        checks.append({"id": "cro.cta_primary", "status": "warn", "severity": "medium",
                       "detail": "약한 CTA 문구: " + ", ".join(weak[:5]) + " — 누르면 생기는 일을 쓰세요"})
    else:
        checks.append({"id": "cro.cta_primary", "status": "pass", "severity": "high", "detail": f"CTA {len(cta_labels)}개 (예: {cta_labels[0][:30]})"})

    # form friction
    if f.inputs > 6:
        checks.append({"id": "cro.form", "status": "warn", "severity": "medium", "detail": f"입력 칸 {f.inputs}개 — 꼭 필요한 것만 남겼는지 확인"})
    elif f.inputs:
        checks.append({"id": "cro.form", "status": "pass", "severity": "low", "detail": f"입력 칸 {f.inputs}개"})

    # trust signals
    body = " ".join(f.text_parts)
    trust_words = ("후기", "리뷰", "평점", "testimonial", "review", "환불", "보증", "guarantee", "자주 묻는", "FAQ")
    has_trust = any(w.lower() in body.lower() for w in trust_words)
    has_phone = bool(re.search(r"(?:0\d{1,2}[-.) ]?\d{3,4}[-. ]?\d{4}|1[5-9]\d{2}[- ]?\d{4})", body))
    if has_trust or has_phone:
        checks.append({"id": "cro.trust_signals", "status": "pass", "severity": "medium",
                       "detail": "신뢰 신호 문구: " + ", ".join([w for w in ("후기", "리뷰", "환불", "보증", "FAQ") if w.lower() in body.lower()] + (["전화번호"] if has_phone else []))})
    else:
        checks.append({"id": "cro.trust_signals", "status": "warn", "severity": "medium", "detail": "후기·리뷰·환불·FAQ·전화번호 같은 신뢰 신호가 본문에 없음"})

    # visible text copy checks (limited: cap 20000 chars)
    analysis = analyze_text(body[:20000])
    checks += text_checks(analysis)
    if cta_labels:
        w2 = weak_cta_labels(cta_labels)
        checks.append({"id": "copy.cta_value", "status": "warn" if w2 else "pass",
                       "severity": "high" if w2 else "low",
                       "detail": ("약한 CTA: " + ", ".join(w2[:4])) if w2 else f"CTA 문구 {len(cta_labels)}개 확인"})

    score, grade = penalty_score(checks)
    return {
        "kind": "html", "source": source, "score": score, "grade": grade, "checks": checks,
        "text_analysis": analysis,
        "facts": {
            "title": f.title, "lang": f.lang, "h1": f.h1[:3], "images": len(f.images),
            "inputs": f.inputs, "jsonld": f.jsonld, "buttons": cta_labels[:8],
        },
    }


def audit_text(text: str, source: str = "<text>") -> dict:
    analysis = analyze_text(text)
    checks = text_checks(analysis)
    # CTA-looking lines: lines ending with or containing 제출/신청 etc. in quotes
    cta_candidates = re.findall(r"(?:버튼|CTA|button)[^\n:：]{0,10}[:：]?\s*[\"'“]?([^\n\"'”]{1,20})", text, flags=re.I)
    weak = weak_cta_labels(cta_candidates)
    if weak:
        checks.append({"id": "copy.cta_value", "status": "warn", "severity": "high", "detail": "약한 CTA: " + ", ".join(weak)})
    elif cta_candidates:
        checks.append({"id": "copy.cta_value", "status": "pass", "severity": "low", "detail": "CTA 문구: " + ", ".join(cta_candidates[:3])})
    score, grade = penalty_score(checks)
    return {"kind": "text", "source": source, "score": score, "grade": grade, "checks": checks, "text_analysis": analysis}


# ── URL 조회(선택) ───────────────────────────────────────────────────────────
def _fetch(url: str, timeout: int = 10) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(3_000_000)
            enc = r.headers.get_content_charset() or "utf-8"
            return r.status, raw.decode(enc, errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001
        return 0, f"{type(e).__name__}: {e}"


def resource_paths(base_url: str) -> list[dict]:
    """robots.txt · sitemap.xml · llms.txt 존재 여부(간단 HEAD/GET). 실패는 '확인 불가'."""
    root = re.match(r"^(https?://[^/]+)", base_url)
    origin = root.group(1) if root else base_url.rstrip("/")
    out = []
    for path in ("/robots.txt", "/sitemap.xml", "/llms.txt"):
        code, _ = _fetch(origin + path, timeout=8)
        out.append({"path": path, "status": code, "exists": 200 <= code < 300})
    return out


def audit_url(url: str) -> dict:
    code, html = _fetch(url)
    if code < 200 or code >= 300 or not html:
        return {"kind": "url", "source": url, "score": 0, "grade": "N/A", "checks": [
            {"id": "seo.fetch", "status": "fail", "severity": "high", "detail": f"페이지 조회 실패(HTTP {code}) {html[:120]}"}
        ], "text_analysis": {}, "facts": {}}
    res = audit_html(html, source=url)
    res["kind"] = "url"
    res["url"] = url
    res["resources"] = resource_paths(url)
    res["checks"].append({
        "id": "seo.robots_sitemap", "status": "pass" if any(r["exists"] for r in res["resources"] if r["path"] in ("/robots.txt", "/sitemap.xml")) else "warn",
        "severity": "medium",
        "detail": " · ".join(
            f"{r['path']}={'OK' if r['exists'] else ('없음' if r['status'] == 404 else '확인 불가(' + str(r['status']) + ')')}"
            for r in res["resources"]
        ),
    })
    return res


# ── 가상 구매자 패널 (founder-consumer 흡수) ─────────────────────────────────
PANEL_ARCHETYPES = [
    {"key": "price", "segment": "실속형", "behaviour": "쿠폰·할인부터 찾고 후기를 3개 이상 읽는다", "habit": "월말 카드값을 먼저 확인한다", "objection": "가격이 아깝다", "question": "이 값어치를 하나? 지금 꼭 필요한가?", "flip": "쓰던 것보다 분명히 싸거나 한 달 무료 체험"},
    {"key": "researcher", "segment": "비교검색형", "behaviour": "리뷰·비교표·커뮤니티 글을 다 읽고 결정한다", "habit": "검색창에 '실사용 후기'를 붙여 검색한다", "objection": "광고와 실제가 다를 수 있다", "question": "비슷한 것보다 나은 게 뭐지?", "flip": "구체적 비교 근거와 실제 사용자 후기"},
    {"key": "trust", "segment": "신뢰중시형", "behaviour": "환불·보증·운영 주체를 확인한 뒤 산다", "habit": "결제 전에 환불 규정을 찾는다", "objection": "문제가 생겼을 때 나만 손해 아니냐", "question": "안 되면 돈을 돌려받나?", "flip": "명확한 환불 정책과 문의 채널·실명 운영 주체"},
    {"key": "early", "segment": "얼리어답터", "behaviour": "새것·새 기능을 일찍 써 보고 공유한다", "habit": "신제품 출시 글을 즐겨 본다", "objection": "이미 비슷한 걸 써 봤다", "question": "이전과 뭐가 진짜 새로운가?", "flip": "이전과 확실히 다른 하나의 기능과 실제 시연"},
    {"key": "skeptic", "segment": "회의론자", "behaviour": "과장을 의심하고 반대 의견부터 찾는다", "habit": "댓글에서 비판을 먼저 찾는다", "objection": "또 흔한 마케팅이겠지", "question": "이번엔 뭐가 다른데?", "flip": "숫자·근거·한계를 숨기지 않는 설명"},
]
HONEST_LIMIT = "시뮬레이션 구매자는 LLM이라 동조 편향이 강하다. 구매율은 '상한선'으로만 읽고, 큰 결정은 실제 사람(웨이트리스트·선판매·가격이 걸린 랜딩페이지)으로 확인한다. 패널의 말은 고객 후기로 쓰지 않는다."


def build_buyer_panel(brief: dict, quick: bool = False, seed: int = 7) -> dict:
    """브리프(제품·가격·약속·증거·이의)로 가상 구매자 패널을 만든다(기본 100명, 빠른 20명)."""
    rng = random.Random(seed)
    n = 20 if quick else 100
    base = str(brief.get("target") or "일반 소비자")
    for k in ("business", "product", "promise", "price_krw"):
        if brief.get(k) in (None, ""):
            pass  # 부족한 값은 지어내지 않고 '확인 필요'로 출력
    personas = []
    for i in range(n):
        arch = PANEL_ARCHETYPES[i % len(PANEL_ARCHETYPES)]
        age = 24 + rng.randrange(0, 35)
        personas.append({
            "id": f"buyer-{i + 1:03d}",
            "archetype": arch["key"],
            "segment": arch["segment"],
            "age": age,
            "income": rng.choice(["하위", "중하", "중간", "중상", "상위"]),
            "behaviour": arch["behaviour"],
            "habit": arch["habit"],
            "objection": arch["objection"],
            "question": arch["question"],
            "what_would_flip": arch["flip"],
            "target": base,
        })
    pitch_lines = [
        f"제품: {brief.get('product') or '확인 필요'}",
        f"가격: {brief.get('price_krw') or '확인 필요'}" + ("원" if brief.get("price_krw") else ""),
        f"약속: {brief.get('promise') or '확인 필요'}",
        f"증거: {brief.get('proof') or '확인 필요'}",
        f"받는 곳: {brief.get('where') or '확인 필요'}",
    ]
    return {
        "brief": brief,
        "n": n,
        "quick": quick,
        "seed": seed,
        "pitch": "\n".join(pitch_lines),
        "personas": personas,
        "answer_fields": ["buys(예/아니오)", "첫 달 구매 수", "이유 코드", "본인 말투의 이유", "주요 이의", "바꾸면 살지", "가격 4문항(너무 싸다·적당·비싸다·너무 비싸다)"],
        "instructions": [
            "구매자마다 '동의하지 말 것, 없는 사실을 지어내지 말 것'을 지시한다.",
            "모든 구매자에게 똑같은 피치를 보여 준다(한 명에게만 맞춘 브리프 수정 금지).",
            f"10명씩 {max(1, n // 10)}개 웨이브로 나눠 돌리고, 끝나면 빠진 답을 확인한다.",
            "집계: 세그먼트별 구매율 · 안 사는 이유 Top3(인용) · no를 바꿀 답 · 가격 4문항.",
        ],
        "honest_limit": HONEST_LIMIT,
    }


def summarize_panel(answers: list[dict]) -> dict:
    """패널 답 집계: 세그먼트별 구매율·이유 Top·바꿀 점."""
    total = len(answers)
    buys = [a for a in answers if a.get("buys")]
    by_seg: dict[str, list[dict]] = {}
    for a in answers:
        by_seg.setdefault(str(a.get("segment") or "미분류"), []).append(a)
    seg_rows = []
    for seg, rows in by_seg.items():
        b = sum(1 for r in rows if r.get("buys"))
        seg_rows.append({"segment": seg, "n": len(rows), "buys": b, "rate": round(b / len(rows), 3) if rows else 0})
    seg_rows.sort(key=lambda r: (-r["rate"], r["segment"]))
    reason_counter = Counter(str(a.get("reason") or a.get("objection") or "(사유 없음)").strip() for a in answers if not a.get("buys"))
    flip_counter = Counter(str(a.get("what_would_flip") or "").strip() for a in answers if not a.get("buys") and str(a.get("what_would_flip") or "").strip())
    return {
        "total": total,
        "buys": len(buys),
        "buy_rate": round(len(buys) / total, 3) if total else 0,
        "by_segment": seg_rows,
        "top_pass_reasons": reason_counter.most_common(3),
        "top_flips": flip_counter.most_common(3),
        "note": HONEST_LIMIT,
    }


def panel_text(panel: dict) -> str:
    lines = [f"# 🧑‍🤝‍🧑 가상 구매자 패널 — {panel['brief'].get('business') or panel['brief'].get('product') or '제품'}", ""]
    lines.append(f"- 규모: {panel['n']}명 (시드 {panel['seed']}) · 빠른 모드: {'예' if panel['quick'] else '아니오'}")
    lines.append("- 같은 피치:")
    for line in panel["pitch"].splitlines():
        lines.append(f"    {line}")
    lines.append("")
    lines.append("## 구매자 카드 (요약 5명 — 전체는 --json)")
    for p in panel["personas"][:5]:
        lines.append(f"- {p['id']} · {p['segment']}({p['age']}세, 소득 {p['income']}) · {p['behaviour']} / 이의: {p['objection']} / 바꾸면: {p['what_would_flip']}")
    lines.append("")
    lines.append("## 진행 순서")
    for i, s in enumerate(panel["instructions"], 1):
        lines.append(f"{i}. {s}")
    lines.append("")
    lines.append("## 구매자에게 받을 답")
    lines.append("- " + " / ".join(panel["answer_fields"]))
    lines.append("")
    lines.append("## ⚠️ 정직한 한계")
    lines.append(panel["honest_limit"])
    return "\n".join(lines)


# ── 보고서 렌더 ──────────────────────────────────────────────────────────────
def _manual_for(data: dict, kinds: list[str]) -> list[dict]:
    mapping = data.get("manual_categories_for") or {}
    want: list[str] = []
    for k in kinds:
        for cid in mapping.get(k) or []:
            if cid not in want:
                want.append(cid)
    return [c for c in data.get("categories") or [] if c["id"] in want]


def render_report(result: dict, data: dict, json_mode: bool = False) -> str:
    lines = [f"# 🔎 마케팅 점검 — {result.get('source')}", ""]
    lines.append(f"**점수 {result.get('score')}/100 · 등급 {result.get('grade')}** (자동 점검 항목 기준, 사람 확인 항목은 아래 체크리스트)")
    lines.append("")
    checks = result.get("checks") or []
    fails = [c for c in checks if c["status"] in ("fail", "warn")]
    lines.append("## 자동 점검 결과")
    for c in sorted(checks, key=lambda x: ({"fail": 0, "warn": 1, "info": 2, "pass": 3}.get(x["status"], 4), x.get("id", ""))):
        lines.append(f"- {STATUS_ICON.get(c['status'], '·')} `{c.get('id')}` [{c.get('severity')}] {c.get('detail')}")
    lines.append("")
    if fails:
        lines.append("## 먼저 고칠 것")
        for c in fails[:10]:
            lines.append(f"- {STATUS_ICON.get(c['status'], '·')} `{c.get('id')}` — {c.get('detail')}")
        lines.append("")
    ta = result.get("text_analysis") or {}
    if ta:
        lines.append("## 문안 통계")
        lines.append(f"- 글자 {ta.get('chars')}자(공백 제외 {ta.get('chars_no_space')}) · 문장 {ta.get('sentences')}개 · 문장 평균 {ta.get('avg_chars_per_sentence')}자 · 긴 문장 {len(ta.get('long_sentences') or [])}개")
        lines.append("")
    kinds = [result.get("kind") or "text"]
    manual = _manual_for(data, kinds)
    if manual:
        lines.append("## 사람이 확인할 체크리스트")
        for c in manual:
            lines.append(f"### [{c['id']}] {c['label']}")
            for ch in c.get("checks") or []:
                lines.append(f"- [ ] [{ch['severity']}] {ch['title']} — {ch['prompt']}")
            lines.append("")
    lines.append("출처: " + ", ".join(f"{s['name']} ({s['repo']}, {s['license']})" for s in data.get("sources") or []))
    return "\n".join(lines).rstrip() + "\n"


# ── CLI ──────────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="🔎 마케팅 점검(카피·CRO·SEO·가상 구매자·UI)")
    ap.add_argument("--file", default=DATA_FILE, help="체크리스트 JSON 경로")
    ap.add_argument("--verify", action="store_true", help="체크리스트 데이터 검증")
    ap.add_argument("--checklist", nargs="?", const="all", default=None, metavar="copy,seo", help="체크리스트 출력(선택: 카테고리 목록)")
    ap.add_argument("--text", metavar="FILE", help="카피 문안 파일 자동 점검")
    ap.add_argument("--html", metavar="FILE", help="HTML 파일 자동 점검")
    ap.add_argument("--url", metavar="URL", help="URL 자동 점검 (robots.txt 등 포함)")
    ap.add_argument("--buyer", metavar="FILE", help="제품 브리프 JSON으로 가상 구매자 패널 생성")
    ap.add_argument("--quick", action="store_true", help="가상 구매자 20명만")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--json", action="store_true", help="JSON으로 출력")
    ap.add_argument("--score-only", action="store_true", help="점수·등급 한 줄만")
    args = ap.parse_args(argv)

    data = load_checklist(args.file)

    if args.verify:
        problems = verify_checklist(data)
        n_chk = sum(len(c.get("checks") or []) for c in data.get("categories") or [])
        if problems:
            print(f"❌ marketing_audit 체크리스트 검증 실패 — 문제 {len(problems)}건")
            for p in problems:
                print("  - " + p)
            return 1
        print(f"✅ marketing_audit 체크리스트 검증 통과 — source {len(data.get('sources') or [])}곳 · category {len(data.get('categories') or [])}개 · check {n_chk}개")
        return 0

    if args.checklist:
        only = None if args.checklist in ("all", "", None) else [s.strip() for s in args.checklist.split(",") if s.strip()]
        print(checklist_text(data, only))
        return 0

    if args.buyer:
        with open(args.buyer, "r", encoding="utf-8") as f:
            brief = json.load(f)
        panel = build_buyer_panel(brief, quick=args.quick, seed=args.seed)
        print(json.dumps(panel, ensure_ascii=False, indent=2) if args.json else panel_text(panel))
        return 0

    result = None
    if args.text:
        with open(args.text, "r", encoding="utf-8") as f:
            result = audit_text(f.read(), source=args.text)
    elif args.html:
        with open(args.html, "r", encoding="utf-8") as f:
            result = audit_html(f.read(), source=args.html)
    elif args.url:
        result = audit_url(args.url)

    if result is None:
        ap.print_help()
        return 2
    if args.score_only:
        print(f"{result['score']}/100 ({result['grade']})")
        return 0
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    print(render_report(result, data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
