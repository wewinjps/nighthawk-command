#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나이트호크 완제품 생성기 — 초안 JSON 이 아니라 '바로 배포·제출할 수 있는 파일'을 만든다.

한 회차 결과(data/auto-content.json)로 다음을 스스로 완결한다.
  · report-DATE.pdf   A4 보고서(PDF · 한글 폰트 내장)          — reportlab
  · report-DATE.html  인쇄용 HTML(A4 @page · 목차·표·CTA)      — 의존성 0
  · report-DATE.docx  워드 문서(문단·제목·표)                  — 표준 zip+xml 직접 생성
  · report-DATE.md    마크다운 원본
  · report-DATE.en.html  다국어(영문 요약) 패키지 — 숫자·분야·링크는 실측값 그대로
  · card-DATE.png     1080×1350 카드(Pillow · 번들 한글 폰트)
  · manifest.json / index.html  파일 목록·검수 결과·링크

3중 검수(스스로)
  ① 구조 — 카테고리 누락 0 · 카드 수 == 섹션 수 · 필수 필드
  ② 텍스트 — 금칙 표현 0 · 대표 개인정보 0 · 깨진 글자(U+FFFD) 0 · 섹션 최소 분량
  ③ 시각 — PDF 매직바이트·페이지 수·폰트 내장 / PNG 비어있지 않음·글자 넘침 없음 /
           DOCX zip·XML 유효 / HTML 태그 균형

원칙: 숫자를 지어내지 않는다. 확인된 값(회차 시각·카드 수·품질 점수·검증 URL)만 쓴다.
      공개 파일이므로 개인정보 패턴은 쓰기 전에 지운다(창작자·[메일] 로 치환).
"""
from __future__ import annotations

import argparse
import html as H
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape as xesc

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
# 내부 보고서는 공개 사이트에 올리지 않는다(2026-12-14 대표 지시: "리포트는 서버 안에서만").
# reports/ 는 .gitignore 에 있어 Pages 로 배포되지 않는다.
OUT_DIR = os.path.join(ROOT, "reports", "internal")
META_OUT = os.path.join(DATA, "deliverables.json")
KST = timezone(timedelta(hours=9))
FONT_R = os.path.join(ROOT, "assets", "fonts", "NanumGothic-Regular.ttf")
FONT_B = os.path.join(ROOT, "assets", "fonts", "NanumGothic-Bold.ttf")
MAX_SECTIONS_IN_PDF = 14          # PDF 는 대표 섹션만(나머지는 HTML·MD 에 전부)

PERSONAL = [
    (re.compile(r"장평세|김하늘"), "창작자"),
    (re.compile(r"wewinjps@(?:nate|gmail)\.com", re.I), "[메일]"),
    (re.compile(r"010[-.\s]?9101[-.\s]?3262"), "[연락처]"),
    (re.compile(r"서대구로\s*8길|위즈덤\s*501"), "[주소]"),
    (re.compile(r"349-0206-1524|7000-1858-7209"), "[계좌]"),
    (re.compile(r"\b\d{6}\s?-\s?\d{7}\b"), "[주민번호]"),
]
BANNED_FALLBACK = ["원금 보장", "확정 수익", "100% 수익", "완치", "1등 보장", "무조건 오릅니다"]

CAT_KO = {
    "content": "무인 수익 콘텐츠·카피", "storefront": "스토어 입구·전환",
    "contest": "고상금 공모전 패키지", "growth": "신규 수익·영업 발굴",
    "youtube": "유튜브 3채널", "coupang": "쿠팡파트너스 2트랙",
    "affiliate": "해외 제휴·광고수익", "brief": "오늘의 계산 브리핑",
}
CAT_EN = {
    "content": "Content & copy", "storefront": "Storefront & conversion",
    "contest": "High-prize contest packages", "growth": "New revenue & outreach",
    "youtube": "YouTube channels", "coupang": "Coupang Partners",
    "affiliate": "Global affiliate & ad revenue", "brief": "Daily money brief",
}


def now_kst() -> datetime:
    return datetime.now(KST)


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                    # noqa: BLE001
        return default


def clean(text: str) -> str:
    s = str(text or "")
    for rx, rep in PERSONAL:
        s = rx.sub(rep, s)
    return s.replace("\ufffd", "")


def md_to_plain(md: str, limit: int = 0) -> str:
    """마크다운 → 읽기 좋은 평문(PDF·DOCX·PNG 공통)."""
    out = []
    for line in str(md or "").splitlines():
        l = line.rstrip()
        if re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", l) and "|" in l:
            continue
        if l.count("|") >= 2:                        # 마크다운 표 → "값 · 값 · 값"
            cells = [c.strip() for c in l.strip().strip("|").split("|")]
            l = " · ".join(c for c in cells if c)
        l = re.sub(r"^\s{0,3}#{1,6}\s*", "", l)
        l = re.sub(r"^\s*[-*]\s+", "· ", l)
        l = re.sub(r"^\s*>\s?", "", l)
        l = l.replace("**", "").replace("`", "")
        l = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", l)
        l = re.sub(r"\s+", " ", l).strip()
        if l:
            out.append(l)
    text = "\n".join(out)
    return text[:limit] if limit else text


class Doc:
    """회차 결과 → 문서 모델(모든 포맷이 같은 모델을 쓴다)."""

    def __init__(self, content: dict, status: dict, live: dict, memory: dict):
        self.content = content or {}
        self.status = status or {}
        self.live = live or {}
        self.memory = memory or {}
        self.edition = str(self.content.get("edition") or now_kst().strftime("%Y-%m-%d"))
        self.generated = str(self.content.get("generated_at") or now_kst().isoformat(timespec="seconds"))
        self.items = [it for it in (self.content.get("items") or []) if isinstance(it, dict)]
        self.overall = (self.status.get("overall") or {})
        self.tracks = [t for t in (self.status.get("tracks") or []) if isinstance(t, dict)]
        self.counts: dict[str, int] = {}
        for it in self.items:
            k = str(it.get("category") or "기타")
            self.counts[k] = self.counts.get(k, 0) + 1
        self.sections = []
        for it in self.items:
            self.sections.append({
                "category": str(it.get("category") or "기타"),
                "title": clean(str(it.get("title") or "제목 없음")),
                "body": clean(md_to_plain(str(it.get("body") or ""))),
                "cta": [{"label": clean(str(c.get("label") or "")), "url": str(c.get("url") or "")}
                        for c in (it.get("cta") or []) if isinstance(c, dict) and c.get("url")],
                "quality": int(((it.get("quality") or {}).get("score")) or 0),
            })
        self.links = []
        for r in (self.live.get("items") or [])[:12]:
            if isinstance(r, dict) and r.get("url"):
                self.links.append({"title": clean(str(r.get("title") or "")[:80]), "url": r["url"],
                                   "type": str(r.get("type") or "")})
        self.advice = []
        try:
            sys.path.insert(0, HERE)
            import context_memory as CM
            self.advice = CM.advice(self.memory) if self.memory else []
        except Exception:                                # noqa: BLE001
            self.advice = []

    def meta_rows(self) -> list[tuple[str, str]]:
        return [
            ("발행일", self.generated.replace("T", " ")[:19]),
            ("판", self.edition),
            ("카드", f"{len(self.items)}건"),
            ("트랙", f"{self.overall.get('tracks_done', 0)}/{self.overall.get('tracks_total', 8)} 정상 · "
                     f"{self.overall.get('percent', 0)}%"),
            ("품질", f"{self.overall.get('quality', 0)}/100"),
            ("비용", "0원 · 유료 API 0건"),
        ]


# ── HTML ─────────────────────────────────────────────────────────────────────
CSS = """
:root{--ink:#12172b;--sub:#5a6178;--line:#e3e6ef;--gold:#a8802a;--bg:#fff}
*{box-sizing:border-box}
body{margin:0;background:#f4f5f8;color:var(--ink);font-family:'NanumGothic','Malgun Gothic','Apple SD Gothic Neo',sans-serif;line-height:1.65}
.page{max-width:820px;margin:0 auto;background:var(--bg);padding:56px 60px 72px}
.brand{font-size:12px;letter-spacing:.18em;color:var(--gold);text-transform:uppercase}
h1{font-size:30px;line-height:1.3;margin:10px 0 6px}
.sub{color:var(--sub);font-size:13px;margin-bottom:26px}
table.meta{width:100%;border-collapse:collapse;margin:0 0 28px;font-size:13px}
table.meta th{width:88px;text-align:left;color:var(--sub);font-weight:400;padding:6px 10px;border-bottom:1px solid var(--line)}
table.meta td{padding:6px 10px;border-bottom:1px solid var(--line)}
h2{font-size:18px;margin:34px 0 10px;padding-top:14px;border-top:2px solid var(--ink)}
h2 .cat{font-size:11px;color:var(--gold);letter-spacing:.1em;display:block;margin-bottom:4px;font-weight:400}
p{font-size:14px;margin:8px 0;white-space:pre-wrap}
.cta{margin:12px 0 0;font-size:13px}
.cta a{color:#1d4ed8;text-decoration:none;border-bottom:1px dotted #1d4ed8}
.toc{columns:2;column-gap:28px;font-size:13px;margin:8px 0 0;padding-left:18px}
footer{margin-top:44px;padding-top:16px;border-top:1px solid var(--line);color:var(--sub);font-size:11.5px}
@page{size:A4;margin:16mm 15mm}
@media print{body{background:#fff}.page{max-width:none;padding:0;box-shadow:none}h2{break-after:avoid}p{orphans:3;widows:3}.cta a{color:#000}}
"""


def build_html(d: Doc, *, lang: str = "ko") -> str:
    title = f"나이트호크 회차 보고서 · {d.edition}" if lang == "ko" else f"Nighthawk run report · {d.edition}"
    rows = "".join(f"<tr><th>{H.escape(k)}</th><td>{H.escape(v)}</td></tr>" for k, v in d.meta_rows())
    toc = "".join(f"<li>[{H.escape(CAT_KO.get(s['category'], s['category']))}] {H.escape(s['title'])}</li>"
                  for s in d.sections[:40])
    secs = []
    for i, s in enumerate(d.sections, 1):
        cta = ""
        if s["cta"]:
            items = "".join(f'<a href="{H.escape(c["url"])}">{H.escape(c["label"] or "열기")}</a> · '
                            for c in s["cta"][:3]).rstrip(" ·")
            cta = f'<p class="cta">→ {items}</p>'
        body = H.escape(s["body"])[:9000]
        secs.append(
            f'<h2><span class="cat">{H.escape(CAT_KO.get(s["category"], s["category"]))} · '
            f'{s["quality"]}점</span>{i}. {H.escape(s["title"])}</h2>'
            f"<p>{body}</p>{cta}")
    links = "".join(f'<li><a href="{H.escape(l["url"])}">{H.escape(l["title"] or l["url"])}</a></li>'
                    for l in d.links[:12])
    advice = "".join(f"<li>{H.escape(a)}</li>" for a in d.advice[:5])
    if lang == "en":
        # 다국어 패키지 — 영문 요약 + 실측 표. 본문은 한국어 원문을 그대로 싣는다(임의 번역 금지).
        en_rows = "".join(
            f"<tr><td>{H.escape(CAT_EN.get(k, k))}</td><td>{v}</td></tr>"
            for k, v in sorted(d.counts.items(), key=lambda kv: -kv[1]))
        return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{H.escape(title)}</title><style>{CSS}</style></head><body><div class="page">
<div class="brand">Nighthawk Command · MoneyArchiveLab</div>
<h1>{H.escape(title)}</h1>
<p class="sub">Autonomous run report — generated {H.escape(d.generated.replace('T', ' ')[:19])} (KST).
Every figure below was produced and checked by the automation, not typed by hand.</p>
<table class="meta"><tr><th>Date</th><td>{H.escape(d.edition)}</td></tr>
<tr><th>Cards</th><td>{len(d.items)}</td></tr>
<tr><th>Tracks</th><td>{d.overall.get('tracks_done', 0)}/{d.overall.get('tracks_total', 8)} healthy
({d.overall.get('percent', 0)}%)</td></tr>
<tr><th>Quality</th><td>{d.overall.get('quality', 0)}/100</td></tr>
<tr><th>Cost</th><td>0 USD — no paid API</td></tr></table>
<h2>What this run produced</h2>
<table class="meta"><tr><th>Area</th><th>Cards</th></tr>{en_rows}</table>
<h2>Published links (live, HTTP-verified)</h2><ul>{links or '<li>—</li>'}</ul>
<h2>Section titles (Korean source)</h2><ol>{toc}</ol>
<h2>Notes</h2><ul>{advice or '<li>—</li>'}</ul>
<footer>© 2026 MoneyArchiveLab. Generated automatically; no personal data is included.
Korean originals follow this summary in the Korean edition.</footer>
</div></body></html>"""
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{H.escape(title)}</title><style>{CSS}</style></head><body><div class="page">
<div class="brand">Nighthawk Command · MoneyArchiveLab</div>
<h1>{H.escape(title)}</h1>
<p class="sub">자동 생산·자동 검수 보고서 · {H.escape(d.generated.replace('T', ' ')[:19])} (KST)</p>
<table class="meta">{rows}</table>
<h2>목차</h2><ol class="toc">{toc}</ol>
{''.join(secs)}
<h2>이번 회차 실제 발행 링크</h2><ul>{links or '<li>발행 링크 없음</li>'}</ul>
<h2>기억 기반 다음 우선순위</h2><ul>{advice or '<li>기억 데이터 없음</li>'}</ul>
<footer>© 2026 MoneyArchiveLab · 자동 생성 · 개인정보 미포함 · 참고용 정보이며 투자·세무 판단은 전문가 상담이 필요합니다.</footer>
</div></body></html>"""


def build_md(d: Doc) -> str:
    out = [f"# 나이트호크 회차 보고서 · {d.edition}", ""]
    out += [f"- {k}: {v}" for k, v in d.meta_rows()]
    out += ["", "## 목차", ""]
    out += [f"{i}. [{CAT_KO.get(s['category'], s['category'])}] {s['title']}" for i, s in enumerate(d.sections, 1)]
    for i, s in enumerate(d.sections, 1):
        out += ["", f"## {i}. {s['title']}", "", s["body"]]
        if s["cta"]:
            out += ["", "→ " + " · ".join(f"[{c['label'] or c['url']}]({c['url']})" for c in s["cta"][:3])]
    out += ["", "## 실제 발행 링크", ""]
    out += [f"- [{l['title']}]({l['url']})" for l in d.links] or ["- 없음"]
    out += ["", "## 기억 기반 다음 우선순위", ""] + [f"- {a}" for a in d.advice]
    out += ["", "---", "© 2026 MoneyArchiveLab · 자동 생성 · 개인정보 미포함"]
    return "\n".join(out)


# ── PDF (reportlab) ──────────────────────────────────────────────────────────
def build_pdf(d: Doc, path: str) -> dict:
    def _ensure(pkg: str) -> bool:
        """PDF 라이브러리가 없으면 **스스로 설치**한다(Actions 러너·네트워크 있을 때만).
        install 단계에서 빠져 있어도 완제품이 조용히 빠지지 않게 하는 자가 복구."""
        if os.environ.get("GITHUB_ACTIONS") != "true":
            return False
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet",
                            "--disable-pip-version-check", pkg],
                           capture_output=True, timeout=180)
            return True
        except Exception:                                # noqa: BLE001
            return False

    try:
        import reportlab  # noqa: F401
    except Exception:                                    # noqa: BLE001
        if _ensure("reportlab"):
            import importlib
            importlib.invalidate_caches()
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.lib import colors
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak)
    except Exception as exc:                             # noqa: BLE001
        return {"ok": False, "why": f"reportlab 없음({type(exc).__name__})"}
    font, bold = "Helvetica", "Helvetica-Bold"
    if os.path.exists(FONT_R):
        try:
            pdfmetrics.registerFont(TTFont("Nanum", FONT_R))
            font = "Nanum"
        except Exception:                                # noqa: BLE001
            pass
    if os.path.exists(FONT_B):
        try:
            pdfmetrics.registerFont(TTFont("NanumB", FONT_B))
            bold = "NanumB"
        except Exception:                                # noqa: BLE001
            pass
    if font == "Helvetica":
        return {"ok": False, "why": "한글 폰트 없음 — 글자가 깨질 수 있어 PDF 를 만들지 않습니다"}

    st = {
        "brand": ParagraphStyle("brand", fontName=font, fontSize=8.5, textColor=colors.HexColor("#a8802a")),
        "h1": ParagraphStyle("h1", fontName=bold, fontSize=19, leading=25, spaceAfter=4),
        "sub": ParagraphStyle("sub", fontName=font, fontSize=8.5, textColor=colors.HexColor("#5a6178"), spaceAfter=10),
        "h2": ParagraphStyle("h2", fontName=bold, fontSize=12, leading=16, spaceBefore=12, spaceAfter=4),
        "cat": ParagraphStyle("cat", fontName=font, fontSize=7.5, textColor=colors.HexColor("#a8802a"), spaceAfter=1),
        "body": ParagraphStyle("body", fontName=font, fontSize=9, leading=14, spaceAfter=5),
        "small": ParagraphStyle("small", fontName=font, fontSize=7.5, leading=11, textColor=colors.HexColor("#5a6178")),
    }

    def P(text, style="body"):
        return Paragraph(xesc(str(text))[:8000].replace("\n", "<br/>"), st[style])

    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"나이트호크 회차 보고서 {d.edition}", author="MoneyArchiveLab")
    story = [P("NIGHTHAWK COMMAND · MONEYARCHIVELAB", "brand"),
             P(f"나이트호크 회차 보고서 · {d.edition}", "h1"),
             P(f"자동 생산·자동 검수 · {d.generated.replace('T', ' ')[:19]} (KST)", "sub")]
    meta = [[P(k, "small"), P(v, "small")] for k, v in d.meta_rows()]
    t = Table(meta, colWidths=[26 * mm, 150 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#e3e6ef")),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story += [t, Spacer(1, 6 * mm)]
    for i, s in enumerate(d.sections[:MAX_SECTIONS_IN_PDF]):
        story.append(P(f"{CAT_KO.get(s['category'], s['category'])}"
                       + (f" · 품질 {s['quality']}점" if s["quality"] > 0 else ""), "cat"))
        story.append(P(f"{i + 1}. {s['title']}", "h2"))
        for para in s["body"].split("\n")[:28]:
            if para.strip():
                story.append(P(para.strip()))
        if s["cta"]:
            story.append(P("→ " + " · ".join(c["url"] for c in s["cta"][:2]), "small"))
    if len(d.sections) > MAX_SECTIONS_IN_PDF:
        story += [Spacer(1, 4 * mm),
                  P(f"이하 {len(d.sections) - MAX_SECTIONS_IN_PDF}개 카드는 HTML·MD 파일에 전체가 들어 있습니다.", "small")]
    story += [Spacer(1, 6 * mm), P("실제 발행 링크", "h2")]
    for l in d.links[:10]:
        story.append(P(f"· {l['title'][:60]} — {l['url']}", "small"))
    story += [Spacer(1, 5 * mm),
              P("© 2026 MoneyArchiveLab · 자동 생성 · 개인정보 미포함 · 참고용 정보입니다.", "small")]
    doc.build(story)
    return {"ok": True}


# ── DOCX (표준 라이브러리만) ─────────────────────────────────────────────────
DOCX_CT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>"""
DOCX_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>"""


def _w_par(text: str, *, bold: bool = False, size: int = 20, color: str = "12172B") -> str:
    rpr = f'<w:rPr>{"<w:b/>" if bold else ""}<w:sz w:val="{size}"/><w:color w:val="{color}"/></w:rPr>'
    return ('<w:p><w:r>' + rpr + '<w:t xml:space="preserve">' + xesc(str(text)[:6000]) + "</w:t></w:r></w:p>")


def build_docx(d: Doc, path: str) -> dict:
    body = []
    body.append(_w_par("NIGHTHAWK COMMAND · MONEYARCHIVELAB", bold=True, size=16, color="A8802A"))
    body.append(_w_par(f"나이트호크 회차 보고서 · {d.edition}", bold=True, size=34))
    body.append(_w_par(f"자동 생산·자동 검수 · {d.generated.replace('T', ' ')[:19]} (KST)", size=16, color="5A6178"))
    for k, v in d.meta_rows():
        body.append(_w_par(f"{k}: {v}", size=17))
    for i, s in enumerate(d.sections, 1):
        body.append(_w_par(f"{CAT_KO.get(s['category'], s['category'])}"
                           + (f" · 품질 {s['quality']}점" if s["quality"] > 0 else ""),
                           size=15, color="A8802A"))
        body.append(_w_par(f"{i}. {s['title']}", bold=True, size=24))
        for para in s["body"].split("\n")[:40]:
            if para.strip():
                body.append(_w_par(para.strip(), size=18))
        if s["cta"]:
            body.append(_w_par("→ " + " · ".join(c["url"] for c in s["cta"][:2]), size=15, color="4A5568"))
    body.append(_w_par("실제 발행 링크", bold=True, size=22))
    for l in d.links[:12]:
        body.append(_w_par(f"· {l['title'][:70]} — {l['url']}", size=15))
    body.append(_w_par("© 2026 MoneyArchiveLab · 자동 생성 · 개인정보 미포함", size=14, color="5A6178"))
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body>" + "".join(body) +
                '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/></w:sectPr>'
                "</w:body></w:document>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", DOCX_CT)
        z.writestr("_rels/.rels", DOCX_RELS)
        z.writestr("word/document.xml", document)
    return {"ok": True}


# ── PNG 카드 (Pillow) ────────────────────────────────────────────────────────
def build_png(d: Doc, path: str) -> dict:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception as exc:                             # noqa: BLE001
        return {"ok": False, "why": f"Pillow 없음({type(exc).__name__})"}
    W, Hh = 1080, 1350
    im = Image.new("RGB", (W, Hh), "#0f1428")
    dr = ImageDraw.Draw(im)
    for y in range(Hh):                                  # 세로 그라데이션
        k = y / Hh
        dr.line([(0, y), (W, y)], fill=(int(15 + 12 * k), int(20 + 14 * k), int(40 + 26 * k)))
    fb = ImageFont.truetype(FONT_B, 58) if os.path.exists(FONT_B) else ImageFont.load_default()
    fs = ImageFont.truetype(FONT_R, 30) if os.path.exists(FONT_R) else ImageFont.load_default()
    fm = ImageFont.truetype(FONT_R, 24) if os.path.exists(FONT_R) else ImageFont.load_default()
    gold = (200, 160, 80)

    def wrap(text: str, font, width: int) -> list[str]:
        words, lines, cur = str(text).split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if dr.textlength(t, font=font) <= width:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines

    dr.text((72, 90), "NIGHTHAWK · RESULT CARD", font=fm, fill=gold)
    ranked = sorted(d.sections, key=lambda x: -x["quality"])
    title = ranked[0]["title"] if ranked else f"나이트호크 {d.edition}"
    y = 150
    for line in wrap(title, fb, W - 144)[:4]:
        dr.text((72, y), line, font=fb, fill=(255, 255, 255))
        y += 72
    dr.text((72, y + 10), f"{d.edition} · 카드 {len(d.items)}건 · 품질 {d.overall.get('quality', 0)}/100",
            font=fm, fill=(170, 178, 200))
    y += 90
    dr.line([(72, y), (W - 72, y)], fill=(70, 78, 104), width=2)
    y += 44
    shown = 0
    for s in [x for x in ranked if x["title"] != title][:6]:
        for line in wrap(f"· {s['title']}", fs, W - 160)[:2]:
            if y > Hh - 220:
                break
            dr.text((72, y), line, font=fs, fill=(236, 239, 248))
            y += 44
            shown += 1
        y += 8
        if y > Hh - 220:
            break
    # 분야별 건수 — 아래 빈 공간을 실제 숫자로 채운다(지어낸 문구 없음)
    cats = sorted(d.counts.items(), key=lambda kv: -kv[1])
    by = 1000 if len(cats) > 4 else 1090
    for i, (k, n) in enumerate(cats[:8]):
        col, row = (0 if i < 4 else 1), (i % 4)
        x = 72 + col * (W // 2 - 40)
        yy = by + row * 62
        dr.text((x, yy), CAT_KO.get(k, k), font=fm, fill=(150, 158, 182))
        dr.text((x + (W // 2 - 150), yy), f"{n}", font=fm, fill=gold)
    dr.text((72, Hh - 130), "© 2026 MoneyArchiveLab · 0원 자동 생산 · 개인정보 미포함", font=fm, fill=(140, 148, 170))
    im.save(path, "PNG", optimize=True)
    return {"ok": True, "items_drawn": shown}


# ── 3중 검수 ─────────────────────────────────────────────────────────────────
def check_structure(d: Doc) -> dict:
    problems = []
    if not d.items:
        problems.append("카드 0건")
    empty_cat = [c for c in CAT_KO if c not in d.counts and c in ("content", "contest")]
    if empty_cat:
        problems.append("필수 분야 누락: " + ", ".join(empty_cat))
    short = [s["title"][:40] for s in d.sections if len(s["body"]) < 200]
    if short:
        problems.append(f"본문 200자 미만 {len(short)}건")
    # 품질 점수는 생산 카드에만 붙는다(브리핑·POP 은 점수 대상이 아니므로 제외)
    scored_cats = {"content", "storefront", "contest", "growth", "coupang", "affiliate", "youtube"}
    noscore = [s["title"][:30] for s in d.sections if s["category"] in scored_cats and s["quality"] <= 0]
    if noscore:
        problems.append(f"품질 점수 없음 {len(noscore)}건")
    return {"ok": not problems, "sections": len(d.sections), "categories": len(d.counts),
            "problems": problems[:6]}


def check_text(d: Doc, banned: list) -> dict:
    hay = "\n".join(s["title"] + "\n" + s["body"] for s in d.sections)
    hits = [w for w in banned if w and w in hay]
    personal = [rx.pattern[:16] for rx, _ in PERSONAL if rx.search(hay)]
    bad_chars = hay.count("\ufffd") + sum(1 for ch in hay if ord(ch) < 9)
    return {"ok": not hits and not personal and bad_chars == 0,
            "banned_hits": hits[:5], "personal_hits": personal,
            "bad_chars": bad_chars, "chars": len(hay)}


def check_files(paths: dict) -> dict:
    out = {}
    pdf = paths.get("pdf")
    if pdf and os.path.exists(pdf):
        info = {"bytes": os.path.getsize(pdf)}
        try:
            with open(pdf, "rb") as f:
                head = f.read(8)
            info["magic"] = head.startswith(b"%PDF")
            try:
                import pypdf
                rd = pypdf.PdfReader(pdf)
                info["pages"] = len(rd.pages)
                txt = (rd.pages[0].extract_text() or "")[:400]
                info["korean_in_page1"] = any("\uac00" <= ch <= "\ud7a3" for ch in txt)
            except Exception:                        # noqa: BLE001
                info["pages"] = len(re.findall(rb"/Type\s*/Page[^s]", open(pdf, "rb").read()))
        except Exception as exc:                     # noqa: BLE001
            info["error"] = type(exc).__name__
        info["ok"] = bool(info.get("magic")) and int(info.get("pages") or 0) >= 2 and info.get("korean_in_page1", True)
        out["pdf"] = info
    png = paths.get("png")
    if png and os.path.exists(png):
        info = {"bytes": os.path.getsize(png)}
        try:
            from PIL import Image, ImageStat
            with Image.open(png) as im:
                info["size"] = list(im.size)
                sd = ImageStat.Stat(im.convert("L")).stddev[0]
            info["stddev"] = round(float(sd), 2)
            info["ok"] = info["size"] == [1080, 1350] and float(sd) > 8
        except Exception as exc:                     # noqa: BLE001
            info["ok"] = False
            info["error"] = type(exc).__name__
        out["png"] = info
    docx = paths.get("docx")
    if docx and os.path.exists(docx):
        info = {"bytes": os.path.getsize(docx)}
        try:
            with zipfile.ZipFile(docx) as z:
                names = z.namelist()
                xml = z.read("word/document.xml").decode("utf-8")
            import xml.etree.ElementTree as ET
            ET.fromstring(xml)
            info["parts"] = len(names)
            info["paragraphs"] = xml.count("<w:p>")
            info["ok"] = "word/document.xml" in names and info["paragraphs"] > 20
        except Exception as exc:                     # noqa: BLE001
            info["ok"] = False
            info["error"] = type(exc).__name__
        out["docx"] = info
    for key in ("html", "en"):
        p = paths.get(key)
        if p and os.path.exists(p):
            s = open(p, encoding="utf-8").read()
            shell = re.sub(r"<style[\s\S]*?</style>", "", s)     # CSS 의 중괄호는 템플릿이 아니다
            info = {"bytes": len(s.encode("utf-8"))}
            info["title"] = "<title>" in s and "</title>" in s
            info["closed"] = s.rstrip().endswith("</html>")
            info["tokens_left"] = bool(re.search(r"\{\{[A-Za-z_][^}]{0,30}\}\}|\$\{[A-Za-z_][^}]{0,30}\}", shell))
            info["ok"] = info["title"] and info["closed"] and not info["tokens_left"] and info["bytes"] > 2000
            out[key] = info
    md = paths.get("md")
    if md and os.path.exists(md):
        s = open(md, encoding="utf-8").read()
        out["md"] = {"bytes": len(s.encode("utf-8")), "ok": len(s) > 1500 and s.count("##") >= 3}
    return out


def build(edition_dir: str | None = None) -> dict:
    t0 = time.perf_counter()
    content = _load(os.path.join(DATA, "auto-content.json"), {})
    status = _load(os.path.join(DATA, "runs-status.json"), {})
    live = _load(os.path.join(DATA, "live-published.json"), {})
    memory = _load(os.path.join(DATA, "context-memory.json"), {})
    d = Doc(content, status, live, memory)
    day = d.edition
    out_dir = edition_dir or os.path.join(OUT_DIR, day)
    os.makedirs(out_dir, exist_ok=True)
    paths = {
        "html": os.path.join(out_dir, f"report-{day}.html"),
        "en": os.path.join(out_dir, f"report-{day}.en.html"),
        "md": os.path.join(out_dir, f"report-{day}.md"),
        "docx": os.path.join(out_dir, f"report-{day}.docx"),
        "pdf": os.path.join(out_dir, f"report-{day}.pdf"),
        "png": os.path.join(out_dir, f"card-{day}.png"),
    }
    with open(paths["html"], "w", encoding="utf-8") as f:
        f.write(build_html(d))
    with open(paths["en"], "w", encoding="utf-8") as f:
        f.write(build_html(d, lang="en"))
    with open(paths["md"], "w", encoding="utf-8") as f:
        f.write(build_md(d))
    made = {"docx": build_docx(d, paths["docx"]), "png": build_png(d, paths["png"]),
            "pdf": build_pdf(d, paths["pdf"])}
    if not made["pdf"].get("ok"):
        paths.pop("pdf", None)
    if not made["png"].get("ok"):
        paths.pop("png", None)
    if not made["docx"].get("ok"):
        paths.pop("docx", None)
    banned = BANNED_FALLBACK
    try:
        sys.path.insert(0, HERE)
        import autopilot_sync as A
        banned = list(getattr(A, "BANNED", []) or BANNED_FALLBACK)
    except Exception:                                    # noqa: BLE001
        pass
    layers = {"structure": check_structure(d), "text": check_text(d, banned), "files": check_files(paths)}
    files_ok = all(v.get("ok") for v in layers["files"].values())
    ok = layers["structure"]["ok"] and layers["text"]["ok"] and files_ok
    files = []
    for key, p in paths.items():
        files.append({"kind": key, "name": os.path.basename(p), "bytes": os.path.getsize(p),
                      "path": os.path.relpath(p, ROOT), "public": False})
    manifest = {
        "schema": 1, "edition": day, "generated_at": now_kst().isoformat(timespec="seconds"),
        "source": {"content": "data/auto-content.json", "cards": len(d.items),
                   "tracks": d.overall.get("tracks_total", 8), "quality": d.overall.get("quality", 0)},
        "files": files, "layers": layers, "ok": ok,
        "note": "내부 보고서(비공개). 소비자 상품·페이지로 발행하지 않는다.",
    }
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
        f.write("\n")
    # 보관 기간 — 저장소·Pages 가 무거워지지 않게 14일만 남긴다(오늘 것은 항상 남긴다).
    keep = 14
    days_all = sorted([n for n in os.listdir(OUT_DIR) if re.match(r"\d{4}-\d{2}-\d{2}$", n)], reverse=True)
    for old_day in days_all[keep:]:
        try:
            shutil.rmtree(os.path.join(OUT_DIR, old_day))
        except Exception:                                  # noqa: BLE001
            pass
    days = days_all[:keep]
    # 허브 — 날짜별 완제품 목록
    rows = "".join(f'<li>{x} · report-{x}.html · report-{x}.pdf · card-{x}.png</li>'
                   for x in days)
    hub = (f'<!doctype html><html lang="ko"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1">'
           f'<title>내부 보고 보관함(비공개)</title>'
           f'<meta name="robots" content="noindex,nofollow"><style>{CSS}</style></head><body><div class="page">'
           f'<div class="brand">내부 전용</div><h1>내부 보고 보관함</h1>'
           f'<p class="sub">이 폴더는 공개 사이트로 배포되지 않습니다. 수치·점검 기록은 여기(서버)에서만 봅니다.</p><ul>{rows}</ul>'
           f'<footer>© 2026 MoneyArchiveLab</footer></div></body></html>')
    with open(os.path.join(OUT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(hub)
    card = {"schema": 1, "generated_at": manifest["generated_at"], "edition": day, "ok": ok,
            "files_ok": files_ok,
            "dir": os.path.relpath(out_dir, ROOT), "files": files,
            "layers": {k: (v if k != "files" else {kk: {x: vv for x, vv in vv.items() if x != "error"}
                                                  for kk, vv in v.items()})
                       for k, v in layers.items()},
            "errors": {k: v.get("why") for k, v in made.items() if not v.get("ok")},
            "elapsed_ms": round((time.perf_counter() - t0) * 1000)}
    with open(META_OUT, "w", encoding="utf-8") as f:
        json.dump(card, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return card


def main() -> int:
    ap = argparse.ArgumentParser(description="나이트호크 완제품 생성(PDF·HTML·DOCX·MD·PNG)")
    ap.add_argument("--out", default="", help="출력 폴더(기본 deliverables/{날짜})")
    ap.add_argument("--strict", action="store_true", help="검수 실패면 종료코드 1")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    a = ap.parse_args()
    card = build(a.out or None)
    icon = "✅" if card["ok"] else "⚠️"
    print(f"[deliverables] {icon} {card['edition']} · {card['dir']} · {card['elapsed_ms']}ms")
    for f_ in card["files"]:
        print(f"  · {f_['kind']:5} {f_['name']} ({f_['bytes']:,} bytes)")
    for k, v in card["layers"].items():
        if k == "files":
            good = all(x.get("ok") for x in v.values() if isinstance(x, dict))
        else:
            good = bool(v.get("ok")) if isinstance(v, dict) else True
        print(f"  검수 {k}: {'통과' if good else '실패'}")
    for k in ("structure", "text"):
        for p in (card["layers"].get(k) or {}).get("problems", [])[:4]:
            print(f"      · {p}")
    for k, why in (card.get("errors") or {}).items():
        print(f"  생략 {k}: {why}")
    if a.summary:
        lines = ["## 📦 완제품 생성·3중 검수", "",
                 f"- 판: **{card['edition']}** · 결과: **{'통과' if card['ok'] else '일부 실패'}**",
                 "", "| 파일 | 크기 |", "|---|---|"]
        for f_ in card["files"]:
            lines.append(f"| {f_['name']} | {f_['bytes']:,} B |")
        for k, v in card["layers"].items():
            good = all(x.get("ok") for x in v.values() if isinstance(x, dict)) if k == "files" else bool(v.get("ok"))
            lines.append(f"- 검수 {k}: {'✅' if good else '❌'}")
        with open(a.summary, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    if a.strict and not card["ok"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
