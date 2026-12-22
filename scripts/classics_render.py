#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""고서(클래식) 전자책·오디오북 렌더러 — PDF · EPUB3 · 표지/썸네일/미리보기.

왜 만들었나 (2026-12-21 대표 지시 #56125)
  "전자책은 완벽히 저작권없는 고서. 인기많을순. 베스트셀러급. 번역(전세계 자동번역/음성지원)해서 계속 만들어 올려"

무엇을 하나
  ① `load_book(book_dir)` — `data/classics-books/<slug>/` 의 파트 모듈(meta.py · ch_*.py · back.py)을
     하나의 사전으로 합친다. (`classics_engine.py` 가 호출)
  ② `build_pdf(book, out_path)` — reportlab A4 조판. 2-pass 목차 쪽번호·북마크·표·사례·워크시트.
  ③ `build_epub(book, out_path, cover_jpg)` — EPUB3 (표지·표제지·본문·부록·판권).
  ④ `make_cover(book, out_dir)` — 2481×3508 표지, 1400×1980, 정사각 900×900 썸네일, 1600×1200 미리보기.
  ⑤ `gate_features(book)` — 글자 수·표 수·사례 수·체크박스 수(검수용 요약).

원칙
  · 0원 — 외부 이미지·유료 폰트·유료 API 없음. 저장소 번들 한글 TTF(assets/fonts)만 쓴다.
  · 표기 — 저자·출판사는 머니아카이브랩(MoneyArchiveLab). 개인 실명·연락처·계좌 0건.
"""
from __future__ import annotations

import html
import importlib.util
import json
import os
import zipfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, "assets", "fonts")
KST = timezone(timedelta(hours=9))

F_SANS = os.path.join(FONTS, "NanumGothic-Regular.ttf")
F_SANS_B = os.path.join(FONTS, "NanumGothic-Bold.ttf")
F_UI = os.path.join(FONTS, "IBMPlexSansKR-Regular.ttf")
F_UI_B = os.path.join(FONTS, "IBMPlexSansKR-Bold.ttf")
# 영어 단일 언어 판본용 세리프 (Liberation Serif · SIL OFL 1.1)
F_EN = os.path.join(FONTS, "LiberationSerif-Regular.ttf")
F_EN_B = os.path.join(FONTS, "LiberationSerif-Bold.ttf")
F_EN_I = os.path.join(FONTS, "LiberationSerif-Italic.ttf")

# 조판 수치 — classics_policy.typography_violations 의 정상 범위 안(페이지 부풀리기 꼼수 금지)
KO_TYPOGRAPHY = {"body_font_pt": 10.2, "leading_pt": 17.8, "margins_pt": [62, 58, 70, 60]}
EN_TYPOGRAPHY = {"body_font_pt": 10.8, "leading_pt": 17.3, "margins_pt": [66, 62, 76, 64]}

# 판본 언어별 조판·화면 문구 — 한 파일에는 한 언어만 쓴다(기본 en).
LABELS = {
    "ko": {
        "toc": "목차", "translator_note": "옮긴이의 말", "how_to_read": "이 책을 읽는 방법",
        "chrono": "연보", "bio": "지은이 약력", "chapter_outline": "%s장 %s",
        "commentary_label": "2026년을 위한 실전 해설", "actions": "오늘 해볼 것", "caution": "주의",
        "ap_a": "부록 A — 4주 실천 노트", "ap_b": "부록 B — 한눈에", "ap_c": "부록 C — 원문 대조 24문장",
        "ap_d": "부록 D — 숫자로 보기", "ap_case": "부록 E — 2026년의 세 가지 사례",
        "ap_e": "부록 F — 실전 워크시트 30 체크리스트", "closing": "맺음말", "colophon": "판권·출처",
        "colophon_title": "판권 · 출처 안내", "day": "일", "question": "오늘의 질문", "notes": "기록",
        "num": "장", "title": "제목", "core": "핵심 주장", "practice": "오늘 할 일", "item": "항목",
        "figure": "숫자", "cover": "표지", "titlepage": "표제지", "front": "옮긴이의 말",
        "year_line": "2026년 12월 · 전자책 초판 · 퍼블릭 도메인 원전", "rights": "퍼블릭 도메인 원전의 한국어 번역·해설. 저작권·재산권은 %s.",
        "title_badge": "COMPLETE TRANSLATION · PUBLIC DOMAIN CLASSIC",
    },
    "en": {
        "toc": "Contents", "translator_note": "Introduction", "how_to_read": "How to Read This Book",
        "chrono": "Timeline", "bio": "About the Author", "chapter_outline": "%s — %s",
        "commentary_label": "A PRACTICAL NOTE FOR TODAY'S READER", "actions": "Try This Today", "caution": "Caution",
        "ap_a": "Appendix A — The Four-Week Reading and Practice Plan", "ap_b": "Appendix B — At a Glance",
        "ap_c": "Appendix C — Key Passages", "ap_d": "Appendix D — Facts and Figures",
        "ap_case": "Appendix E — Three Modern Cases", "ap_e": "Appendix F — Practical Worksheet",
        "closing": "Closing Note", "colophon": "Copyright & Sources", "colophon_title": "Copyright & Sources",
        "day": "Day", "question": "Question", "notes": "Notes", "num": "No.", "title": "Title",
        "core": "Core idea", "practice": "Practice", "item": "Item", "figure": "Figure",
        "cover": "Cover", "titlepage": "Title Page", "front": "Front Matter",
        "year_line": "December 2026 · First English edition · Public domain text",
        "rights": "Public-domain original and translation. Editorial matter © 2026 %s.",
        "title_badge": "COMPLETE UNABRIDGED TEXT · PUBLIC DOMAIN CLASSIC",
    },
}


def book_lang(book: dict) -> str:
    lang = str(book.get("LANG") or "ko").lower()
    return lang if lang in LABELS else "ko"


def labels_for(book: dict) -> dict:
    return LABELS.get(book_lang(book), LABELS["ko"])


def typography_for(book: dict) -> dict:
    return EN_TYPOGRAPHY if book_lang(book) == "en" else KO_TYPOGRAPHY

ACCENTS = {
    "meditations-korean": {"bg1": (13, 17, 30), "bg2": (30, 33, 52), "gold": (201, 168, 106),
                           "paper": (244, 240, 230), "muted": (150, 152, 160)},
    "walden-korean": {"bg1": (8, 22, 22), "bg2": (18, 42, 38), "gold": (166, 200, 150),
                      "paper": (240, 244, 234), "muted": (148, 162, 152)},
}
DEFAULT_ACCENT = {"bg1": (12, 18, 24), "bg2": (24, 34, 42), "gold": (186, 143, 86),
                  "paper": (246, 242, 232), "muted": (140, 148, 152)}


# ── 1. 콘텐츠 로더 ───────────────────────────────────────────────────────────
def load_book(book_dir: str) -> dict:
    """meta.py · ch_*.py · back.py → 하나의 사전. CHAPTERS 는 파일 순서대로 합친다."""
    import re as _re
    names = sorted(n for n in os.listdir(book_dir) if n.endswith(".py") and not n.startswith("_"))

    def _part_key(n):
        # ch_1_9.py · ch_10_18.py 처럼 밑줄 앞 숫자로 정렬한다(문자열 정렬로는 10이 1보다 앞에 온다).
        m = _re.match(r"(?:ch|content)_(\d+)", n)
        return (0, int(m.group(1)), n) if m else (1, 0, n)

    ordered = [n for n in names if n == "meta.py"] + \
              sorted([n for n in names if n.startswith("ch_") or n.startswith("content_")], key=_part_key) + \
              [n for n in names if n not in ("meta.py",) and not (n.startswith("ch_") or n.startswith("content_"))]
    book: dict = {"CHAPTERS": []}
    for name in ordered:
        path = os.path.join(book_dir, name)
        spec = importlib.util.spec_from_file_location("cb_" + name[:-3], path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for attr in dir(mod):
            if attr.isupper():
                val = getattr(mod, attr)
                if attr == "CHAPTERS":
                    book["CHAPTERS"].extend(val)
                else:
                    book[attr] = val
    # 장 번호가 숫자면 오름차순으로 고정한다
    try:
        book["CHAPTERS"].sort(key=lambda c: int(str(c.get("num", "0")).strip() or 0))
    except Exception:                                        # noqa: BLE001
        pass
    book["BOOK_DIR"] = book_dir
    return book


def book_slug(book_dir: str) -> str:
    return os.path.basename(os.path.abspath(book_dir))


def _plain(book: dict) -> str:
    """게이트 검수용 평문(대략) — PDF 추출 텍스트와 같지 않아도 수치 확인용."""
    out = []
    for k in ("TITLE", "SUB", "TRANSLATOR_NOTE", "HOW_TO_READ", "HOW_TO_READ_NOTE", "CHRONO", "BIO",
              "COPYRIGHT_NOTE"):
        if k in book:
            out.append(str(book[k]))
    for ch in book.get("CHAPTERS", []):
        out += [ch.get("title", ""), ch.get("lead", "")] + list(ch.get("body") or [])
        out += [ch.get("note_title", "")] + list(ch.get("note") or [])
        out += list(ch.get("actions") or []) + [ch.get("caution") or ""]
        t = ch.get("table")
        if t:
            out.append(t.get("caption", ""))
            out += list(t.get("head") or [])
            for row in t.get("rows") or []:
                out += [str(x) for x in row]
    for k in ("APPENDIX_A_TITLE", "APPENDIX_A_INTRO", "APPENDIX_A", "APPENDIX_B_TITLE", "APPENDIX_B_INTRO",
              "APPENDIX_B", "APPENDIX_C_TITLE", "APPENDIX_C_INTRO", "APPENDIX_C", "APPENDIX_D_TITLE",
              "APPENDIX_D_INTRO", "APPENDIX_D", "CASES_TITLE", "CASES_INTRO", "CASES", "APPENDIX_E_TITLE",
              "APPENDIX_E_INTRO", "APPENDIX_E", "APPENDIX_E2", "CLOSING", "SOURCES"):
        if k in book:
            out.append(str(book[k]))
    return "\n".join(out)


def gate_features(book: dict) -> dict:
    txt = _plain(book)
    return {"plain_chars": len("".join(txt.split())),
            "chapters": len(book.get("CHAPTERS", [])),
            "tables": sum(1 for ch in book.get("CHAPTERS", []) if ch.get("table")),
            "cases": len(book.get("CASES", [])),
            "checklists": sum(1 for x in (book.get("APPENDIX_E") or []) if "□" in str(x)) +
                          sum(1 for ch in book.get("CHAPTERS", []) for a in (ch.get("actions") or []))}


# ── 2. PDF ──────────────────────────────────────────────────────────────────
def build_pdf(book: dict, out_path: str, cover_jpg: str | None = None) -> dict:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_RIGHT
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Table,
                                    TableStyle, PageBreak, KeepTogether, Flowable, NextPageTemplate)
    from reportlab.platypus.flowables import HRFlowable

    LANG = book_lang(book)
    LB = labels_for(book)
    TYPO = typography_for(book)
    EN = (LANG == "en")

    pdfmetrics.registerFont(TTFont("N", F_SANS))
    pdfmetrics.registerFont(TTFont("NB", F_SANS_B))
    pdfmetrics.registerFont(TTFont("L", F_UI))
    pdfmetrics.registerFont(TTFont("MB", F_UI_B))
    # 영어 판본 — Liberation Serif (정상 책 활자 범위: 10.8pt / 17.3pt 줄간격, 페이지 부풀리기 없음)
    if os.path.isfile(F_EN):
        pdfmetrics.registerFont(TTFont("EN", F_EN))
        pdfmetrics.registerFont(TTFont("ENB", F_EN_B))
        pdfmetrics.registerFont(TTFont("ENI", F_EN_I))
    FB, FBD, FI, FIB, WRAP = ("EN", "ENB", "ENI", "ENB", None) if EN else ("N", "NB", "L", "MB", "CJK")

    INK = colors.HexColor("#14181B")
    NAVY = colors.HexColor("#1B2233")
    ACCENT = colors.HexColor("#8C6A3B")
    ACCENT2 = colors.HexColor("#B08D5C")
    MUTED = colors.HexColor("#6B6F70")
    LINE = colors.HexColor("#D6D2C7")
    CREAM = colors.HexColor("#F7F3E9")
    CREAM2 = colors.HexColor("#EFEADF")
    WHITE = colors.white

    PW, PH = A4
    ML, MR, MT, MB = TYPO["margins_pt"]
    CW = PW - ML - MR

    S = {}
    S["body"] = ParagraphStyle("body", fontName=FB, fontSize=TYPO["body_font_pt"], leading=TYPO["leading_pt"],
                               textColor=INK, alignment=TA_JUSTIFY, wordWrap=WRAP, firstLineIndent=14 if EN else 12,
                               spaceAfter=7)
    S["lead"] = ParagraphStyle("lead", fontName=(FI if EN else FBD), fontSize=11.2 if EN else 10.8,
                               leading=18.0 if EN else 18.2, textColor=ACCENT, wordWrap=WRAP, spaceAfter=14)
    S["chnum"] = ParagraphStyle("chnum", fontName=FBD, fontSize=44, leading=48, textColor=ACCENT2)
    S["ch"] = ParagraphStyle("ch", fontName=FBD, fontSize=20, leading=27, textColor=NAVY, wordWrap=WRAP)
    S["chen"] = ParagraphStyle("chen", fontName=FI, fontSize=8.4, leading=12, textColor=MUTED)
    S["h1"] = ParagraphStyle("h1", fontName=FBD, fontSize=16, leading=23, textColor=NAVY, wordWrap=WRAP,
                             spaceAfter=6)
    S["toc_t"] = ParagraphStyle("toc_t", fontName=FB, fontSize=10.2, leading=14.6, textColor=INK, wordWrap=WRAP)
    S["toc_n"] = ParagraphStyle("toc_n", fontName=FIB, fontSize=8.2, leading=14, textColor=ACCENT)
    S["small"] = ParagraphStyle("small", fontName=FI, fontSize=8.4, leading=13.4, textColor=colors.HexColor("#4A4A46"),
                                wordWrap=WRAP, alignment=TA_JUSTIFY)
    S["note"] = ParagraphStyle("note", fontName=FB, fontSize=(10.2 if EN else 9.8), leading=(17.0 if EN else 17.1),
                               textColor=INK, alignment=TA_JUSTIFY, wordWrap=WRAP, spaceAfter=6.5)
    S["th"] = ParagraphStyle("th", fontName=FIB, fontSize=7.4, leading=10, textColor=WHITE, alignment=TA_CENTER)
    S["td"] = ParagraphStyle("td", fontName=FB, fontSize=(8.5 if EN else 7.9), leading=(12.4 if EN else 11.6),
                             textColor=INK, wordWrap=WRAP)
    S["tdc"] = ParagraphStyle("tdc", fontName=FB, fontSize=(8.5 if EN else 7.9), leading=(12.4 if EN else 11.6),
                              textColor=INK, wordWrap=WRAP, alignment=TA_CENTER)
    S["cap"] = ParagraphStyle("cap", fontName=FIB, fontSize=8.2, leading=12, textColor=ACCENT, spaceBefore=6,
                              spaceAfter=3)

    def P(t, st="body"):
        return Paragraph(str(t), S[st] if isinstance(st, str) else st)

    def rule(w=1.0, color=ACCENT, before=6, after=10, width="100%"):
        return HRFlowable(width=width, thickness=w, color=color, spaceBefore=before, spaceAfter=after)

    PAGEMAP: dict = {}

    class Outline(Flowable):
        def __init__(self, key, title, level=0):
            Flowable.__init__(self)
            self.key, self.title, self.level = key, title, level

        def wrap(self, aw, ah):
            return (0, 0)

        def draw(self):
            c = self.canv
            c.bookmarkPage(self.key)
            c.addOutlineEntry(self.title, self.key, level=self.level, closed=False)
            PAGEMAP[self.key] = c.getPageNumber()

    TITLE = book.get("TITLE", "")
    SUB = book.get("SUB", "")
    AUTHOR = book.get("AUTHOR", "")
    TRANS = book.get("TRANS", "")
    PUB = book.get("PUB", "머니아카이브랩")
    ALL_CH = book.get("CHAPTERS", [])

    def cover_page(canv, doc):
        canv.saveState()
        if cover_jpg and os.path.isfile(cover_jpg):
            canv.drawImage(cover_jpg, 0, 0, PW, PH)
        else:
            canv.setFillColor(NAVY)
            canv.rect(0, 0, PW, PH, stroke=0, fill=1)
            canv.setFillColor(WHITE)
            canv.setFont("NB", 34)
            canv.drawCentredString(PW / 2, PH / 2 + 60, TITLE)
            canv.setFont("N", 12)
            canv.drawCentredString(PW / 2, PH / 2, SUB[:70])
        canv.restoreState()

    def body_page(canv, doc):
        canv.saveState()
        canv.setFont("L", 7.4)
        canv.setFillColor(MUTED)
        canv.drawString(ML, PH - 38, TITLE)
        canv.drawRightString(PW - MR, PH - 38, "%s · %s" % (AUTHOR.split()[0] if AUTHOR else "", PUB))
        canv.setStrokeColor(LINE)
        canv.setLineWidth(0.5)
        canv.line(ML, PH - 45, PW - MR, PH - 45)
        canv.setFont("MB", 8.0)
        canv.setFillColor(MUTED)
        canv.drawCentredString(PW / 2, 30, str(doc.page))
        canv.restoreState()

    def title_page(canv, doc):
        acc = ACCENTS.get(book_slug(book.get("BOOK_DIR", "")), DEFAULT_ACCENT)
        canv.saveState()
        canv.setFillColor(colors.Color(acc["bg1"][0] / 255, acc["bg1"][1] / 255, acc["bg1"][2] / 255))
        canv.rect(0, 0, PW, PH, stroke=0, fill=1)
        gold = colors.Color(acc["gold"][0] / 255, acc["gold"][1] / 255, acc["gold"][2] / 255)
        paper = colors.Color(acc["paper"][0] / 255, acc["paper"][1] / 255, acc["paper"][2] / 255)
        x = 82
        canv.setFillColor(gold)
        canv.setFont(FIB, 8.0)
        canv.drawString(x, PH - 300, LB["title_badge"])
        canv.setFillColor(paper)
        canv.setFont(FBD, 40)
        canv.drawString(x, PH - 410, TITLE)
        canv.setFillColor(gold)
        canv.rect(x, PH - 436, 84, 2.2, stroke=0, fill=1)
        canv.setFont(FI, 11.5)
        canv.setFillColor(gold)
        try:
            import textwrap as _tw
            sub_lines = _tw.wrap(SUB, 62)[:3] or [SUB[:70]]
        except Exception:                                    # noqa: BLE001
            sub_lines = [SUB[:70], SUB[70:140]]
        for li, sline in enumerate(sub_lines):
            canv.drawString(x, PH - 470 - li * 19, sline)
        canv.setFont(FB, 10.4)
        canv.setFillColor(paper)
        canv.drawString(x, PH - 540, AUTHOR)
        canv.drawString(x, PH - 562, TRANS)
        canv.setFillColor(gold)
        canv.setFont(FBD, 11)
        canv.drawString(x, 56, PUB)
        canv.setFont(FI, 7.6)
        canv.drawString(x, 40, LB["year_line"])
        canv.restoreState()

    # 페이지 템플릿
    fbody = Frame(ML, MB, CW, PH - MT - MB, id="body", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    full = Frame(0, 0, PW, PH, id="full", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)

    def build_doc(path, toc_numbers=None):
        doc = BaseDocTemplate(path, pagesize=A4, leftMargin=ML, rightMargin=MR, topMargin=MT, bottomMargin=MB,
                              title="%s — %s" % (TITLE, SUB), author=PUB,
                              subject=("%s — complete English edition" % TITLE) if EN else ("%s 정선 완역·해설" % TITLE),
                              creator=PUB,
                              keywords=("classic, complete text, public domain, %s" % TITLE) if EN else ("고전, 완역, 해설, 퍼블릭도메인, %s" % TITLE))
        doc.addPageTemplates([
            PageTemplate(id="cover", frames=[full], onPage=cover_page),
            PageTemplate(id="title", frames=[full], onPage=title_page),
            PageTemplate(id="body", frames=[fbody], onPage=body_page),
        ])
        st = [NextPageTemplate("title"), PageBreak(), NextPageTemplate("body"), PageBreak()]

        # 옮긴이의 말 / Introduction
        st += [Outline("tn", LB["translator_note"]), P(book.get("TRANSLATOR_NOTE_TITLE", LB["translator_note"]), "h1"),
               rule(1.2, ACCENT, 2, 12)]
        for para in book.get("TRANSLATOR_NOTE", []):
            st.append(P(para, "body"))
        st.append(Spacer(1, 10))
        st.append(P("— %s" % PUB, ParagraphStyle("sig", parent=S["body"], alignment=TA_RIGHT,
                                                  firstLineIndent=0, textColor=ACCENT)))
        st.append(PageBreak())

        # 읽는 방법
        st += [Outline("how", LB["how_to_read"]), P(book.get("HOW_TO_READ_TITLE", LB["how_to_read"]), "h1"),
               rule(1.2, ACCENT, 2, 12)]
        for t, d in book.get("HOW_TO_READ", []):
            st.append(P(t, ParagraphStyle("hr3", fontName=FBD, fontSize=10.6, leading=15, textColor=NAVY,
                                          wordWrap=WRAP, spaceAfter=2)))
            st.append(P(d, "body"))
        st.append(Spacer(1, 8))
        if book.get("HOW_TO_READ_NOTE"):
            st.append(P(book["HOW_TO_READ_NOTE"], "small"))
        st.append(PageBreak())

        # 연보
        st += [Outline("chrono", book.get("CHRONO_TITLE", LB["chrono"])), P(book.get("CHRONO_TITLE", LB["chrono"]), "h1"),
               rule(1.2, ACCENT, 2, 12)]
        crows = [[P(y, ParagraphStyle("cy", fontName=FIB, fontSize=8.2, leading=12, textColor=ACCENT, alignment=TA_CENTER)),
                  P(e, S["td"])] for y, e in book.get("CHRONO", [])]
        ct = Table(crows, colWidths=[92, CW - 92])
        ct.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                                ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                                ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE)]))
        st.append(ct)
        st.append(Spacer(1, 14))
        st.append(P(book.get("BIO_TITLE", LB["bio"]),
                    ParagraphStyle("sub2", fontName=FBD, fontSize=13, leading=18, textColor=NAVY,
                                   wordWrap=WRAP, spaceAfter=4)))
        st.append(rule(0.8, ACCENT2, 0, 8))
        for para in book.get("BIO", []):
            st.append(P(para, "body"))
        st.append(PageBreak())

        # 목차
        st += [Outline("toc", LB["toc"]), P(LB["toc"], "h1"), rule(1.2, ACCENT, 2, 12)]
        toc_rows = []
        for i, ch in enumerate(ALL_CH):
            pg = (toc_numbers or {}).get("toc%d" % i, "")
            toc_rows.append([P(ch.get("num", ""), "toc_n"), P("%s — %s" % (ch.get("title", ""), ch.get("en", "")), "toc_t"),
                             P(str(pg), ParagraphStyle("pgn", parent=S["toc_n"], alignment=TA_RIGHT, textColor=MUTED))])
        toc_appendices = [("ap_a", LB["ap_a"]), ("ap_b", LB["ap_b"]),
                          ("ap_c", LB["ap_c"]) if book.get("APPENDIX_C") else None,
                          ("ap_d", LB["ap_d"]), ("ap_case", LB["ap_case"]), ("ap_e", LB["ap_e"]),
                          ("close", LB["closing"]), ("colophon", LB["colophon"])]
        for item in toc_appendices:
            if not item:
                continue
            k, label = item
            pg = (toc_numbers or {}).get(k, "")
            toc_rows.append([P("—", "toc_n"), P(label, "toc_t"),
                             P(str(pg), ParagraphStyle("pgn2", parent=S["toc_n"], alignment=TA_RIGHT, textColor=MUTED))])
        tt = Table(toc_rows, colWidths=[26, CW - 26 - 40, 40])
        tt.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                ("TOPPADDING", (0, 0), (-1, -1), 3.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.4),
                                ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#E8E3D6"))]))
        st.append(tt)
        st.append(PageBreak())

        # 본문 장들
        for i, ch in enumerate(ALL_CH):
            st.append(Outline("c%d" % (i + 1), ("%s — %s" % (ch.get("num", ""), ch.get("title", ""))) if EN else ("%s장 %s" % (ch.get("num", ""), ch.get("title", "")))))
            numcell = P(str(ch.get("num", "")).zfill(2) if str(ch.get("num", "")).isdigit() else str(ch.get("num", "")), "chnum")
            head = Table([[numcell, [P(ch.get("title", ""), "ch"), Spacer(1, 3), P(ch.get("en", ""), "chen")]]],
                         colWidths=[64, CW - 64])
            head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                                      ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                      ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
            st += [Spacer(1, 14), head, rule(1.3, ACCENT, 8, 12), P(ch.get("lead", ""), "lead")]
            for para in ch.get("body", []):
                st.append(P(para, "body"))
            # 요약표
            tb = ch.get("table")
            if tb:
                trows = [[P(h, "th") for h in tb.get("head", [])]]
                for row in tb.get("rows", []):
                    trows.append([P(c, "td") for c in row])
                ncol = max(1, len(tb.get("head", [1])))
                if ncol == 3:
                    widths = [CW * 0.22, CW * 0.42, CW * 0.36]
                elif ncol == 4:
                    widths = [CW * 0.14, CW * 0.26, CW * 0.36, CW * 0.24]
                else:
                    widths = [CW / ncol] * ncol
                tab = Table(trows, colWidths=widths, repeatRows=1)
                tst = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                       ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                       ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                       ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE),
                       ("BOX", (0, 0), (-1, -1), 0.5, LINE)]
                for r in range(1, len(trows)):
                    if r % 2 == 0:
                        tst.append(("BACKGROUND", (0, r), (-1, r), CREAM))
                tab.setStyle(TableStyle(tst))
                st.append(Spacer(1, 6))
                st.append(KeepTogether([P(tb.get("caption", ""), "cap"), tab]))
            # 해설
            st.append(Spacer(1, 10))
            st.append(P(LB["commentary_label"],
                        ParagraphStyle("nh", fontName=FIB, fontSize=7.8, textColor=ACCENT)))
            nt = ch.get("note_title", "")
            nt = nt.split("— ")[-1] if "— " in nt else nt
            st.append(P(nt, ParagraphStyle("nt", fontName=FBD, fontSize=12.0, leading=17.5, textColor=NAVY,
                                           wordWrap=WRAP, spaceAfter=5)))
            st.append(rule(0.8, ACCENT2, 0, 8))
            for para in ch.get("note", []):
                st.append(P(para, "note"))
            # 오늘 해볼 것
            box_inner = [P(LB["actions"], ParagraphStyle("ab", fontName=FIB, fontSize=8.4, textColor=NAVY, spaceAfter=4))]
            for a in ch.get("actions", []):
                box_inner.append(P('<font color="#8C6A3B">□</font>  ' + str(a),
                                   ParagraphStyle("ac", fontName=FB, fontSize=8.8, leading=13.4, wordWrap=WRAP,
                                                  spaceAfter=3, leftIndent=2)))
            bt = Table([[box_inner]], colWidths=[CW])
            bt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CREAM),
                                    ("LINEBEFORE", (0, 0), (0, -1), 2.2, ACCENT),
                                    ("LEFTPADDING", (0, 0), (-1, -1), 11), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                                    ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
            st.append(Spacer(1, 6))
            st.append(bt)
            if ch.get("caution"):
                st.append(Spacer(1, 6))
                ctm = Table([[P(LB["caution"], ParagraphStyle("cw", fontName=FIB, fontSize=7.6,
                                                         textColor=colors.HexColor("#8E3B33"), spaceAfter=2)),
                              P(ch["caution"], ParagraphStyle("cx", fontName=FB, fontSize=8.2, leading=13,
                                                               textColor=colors.HexColor("#463A34"), wordWrap=WRAP))]],
                            colWidths=[30, CW - 30])
                ctm.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                         ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8F0EC")),
                                         ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                                         ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
                st.append(KeepTogether([ctm]))
            st.append(PageBreak())

        # 부록 A — 4주 실천 노트
        if book.get("APPENDIX_A"):
            st += [Outline("ap_a", LB["ap_a"]), P(book.get("APPENDIX_A_TITLE", "부록 A"), "h1"),
                   rule(1.2, ACCENT, 2, 12), P(book.get("APPENDIX_A_INTRO", ""), "body"), Spacer(1, 6)]
            for week, items in book.get("APPENDIX_A", []):
                wrows = [[P(LB["day"], S["th"]), P(LB["question"], S["th"]), P(LB["notes"], S["th"])]]
                for it in items:
                    d, q = (it.split(" — ", 1) + [""])[:2] if " — " in it else (it[:6], it)
                    wrows.append([P(d, ParagraphStyle("dn", fontName=FBD, fontSize=7.8, textColor=ACCENT,
                                                      alignment=TA_CENTER)),
                                  P("□ " + q, ParagraphStyle("q", fontName=FB, fontSize=8.2, leading=12.0, wordWrap=WRAP)),
                                  ""])
                wt = Table(wrows, colWidths=[46 if EN else 34, CW - (46 if EN else 34) - 132, 132],
                           rowHeights=[19] + [36] * len(items))
                wst = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                       ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                       ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                       ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE),
                       ("BOX", (2, 1), (2, -1), 0.4, colors.HexColor("#CFC7B0"))]
                for r in range(1, len(wrows)):
                    if r % 2 == 0:
                        wst.append(("BACKGROUND", (0, r), (1, r), CREAM2))
                wt.setStyle(TableStyle(wst))
                wk = Table([[P(week, ParagraphStyle("wk", fontName=FBD, fontSize=10.0, textColor=NAVY))]], colWidths=[CW])
                wk.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                                        ("LINEBELOW", (0, 0), (-1, -1), 0.9, ACCENT)]))
                st.append(Spacer(1, 4))
                st.append(KeepTogether([wk, Spacer(1, 3), wt]))
            st.append(PageBreak())

        # 부록 B — 한눈에
        if book.get("APPENDIX_B"):
            st += [Outline("ap_b", LB["ap_b"]), P(book.get("APPENDIX_B_TITLE", "부록 B"), "h1"),
                   rule(1.2, ACCENT, 2, 12), P(book.get("APPENDIX_B_INTRO", ""), "body"), Spacer(1, 6)]
            hdr = [P(LB["num"], S["th"]), P(LB["title"], S["th"]), P(LB["core"], S["th"]), P(LB["practice"], S["th"])]
            mrows = [hdr]
            for num, title, core, act in book.get("APPENDIX_B", []):
                mrows.append([P(num, ParagraphStyle("mn", fontName=FBD, fontSize=8.2, textColor=ACCENT,
                                                    alignment=TA_CENTER)), P(title, S["td"]), P(core, S["td"]),
                              P(act, S["td"])])
            w0, w1, w2 = (24, 132, 176) if EN else (20, 108, 190)
            mt = Table(mrows, colWidths=[w0, w1, w2, CW - w0 - w1 - w2], repeatRows=1)
            mst = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                   ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                   ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                   ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE)]
            for r in range(1, len(mrows)):
                if r % 2 == 0:
                    mst.append(("BACKGROUND", (0, r), (-1, r), CREAM))
            mt.setStyle(TableStyle(mst))
            st.append(mt)
            st.append(PageBreak())

        # 부록 C — 원문 대조 (데이터가 있을 때만 — 단일 언어 판본은 생략)
        if book.get("APPENDIX_C"):
            st += [Outline("ap_c", LB["ap_c"]), P(book.get("APPENDIX_C_TITLE", "부록 C"), "h1"),
                   rule(1.2, ACCENT, 2, 12), P(book.get("APPENDIX_C_INTRO", ""), "body"), Spacer(1, 4)]
            for n, pair in enumerate(book.get("APPENDIX_C", []), 1):
                en, ko = pair[0], pair[1]
                inner = [P(en, ParagraphStyle("en", fontName=FIB, fontSize=8.2, leading=12.4,
                                              textColor=colors.HexColor("#3F4757"), wordWrap=WRAP, spaceAfter=2)),
                         P(ko, ParagraphStyle("ko", fontName=FB, fontSize=9.2, leading=14.8, textColor=INK, wordWrap=WRAP))]
                cell = Table([[inner]], colWidths=[CW])
                cell.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CREAM),
                                          ("LINEBEFORE", (0, 0), (0, -1), 2.0, ACCENT2),
                                          ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                                          ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
                num = P("%d" % n, ParagraphStyle("cn", fontName=FIB, fontSize=7.2, textColor=ACCENT, spaceAfter=2))
                st.append(KeepTogether([num, cell, Spacer(1, 6)]))
            st.append(PageBreak())

        # 부록 D — 숫자로 보기
        if book.get("APPENDIX_D"):
            st += [Outline("ap_d", LB["ap_d"]), P(book.get("APPENDIX_D_TITLE", "부록 D"), "h1"),
                   rule(1.2, ACCENT, 2, 12), P(book.get("APPENDIX_D_INTRO", ""), "body"), Spacer(1, 6)]
            drows = [[P(LB["item"], S["th"]), P(LB["figure"], S["th"])]]
            for k, v in book.get("APPENDIX_D", []):
                drows.append([P(k, S["td"]), P(v, S["td"])])
            dt = Table(drows, colWidths=[CW * 0.36, CW * 0.64], repeatRows=1)
            dst = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                   ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                   ("TOPPADDING", (0, 0), (-1, -1), 3.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6),
                   ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE)]
            for r in range(1, len(drows)):
                if r % 2 == 0:
                    dst.append(("BACKGROUND", (0, r), (-1, r), CREAM))
            dt.setStyle(TableStyle(dst))
            st.append(dt)
            st.append(PageBreak())

        # 부록 E — 사례
        if book.get("CASES"):
            st += [Outline("ap_case", book.get("CASES_TITLE", LB["ap_case"])), P(book.get("CASES_TITLE", LB["ap_case"]), "h1"),
                   rule(1.2, ACCENT, 2, 12), P(book.get("CASES_INTRO", ""), "body"), Spacer(1, 8)]
            for label, body in book.get("CASES", []):
                hd = P(label, ParagraphStyle("cs", fontName=FBD, fontSize=10.6, leading=15, textColor=NAVY,
                                             wordWrap=WRAP, spaceAfter=4))
                bx = Table([[P(body, S["note"])]], colWidths=[CW])
                bx.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CREAM),
                                        ("LINEBEFORE", (0, 0), (0, -1), 2.0, ACCENT),
                                        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                                        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
                st.append(KeepTogether([hd, bx, Spacer(1, 8)]))
            st.append(PageBreak())

        # 부록 F — 체크리스트
        if book.get("APPENDIX_E"):
            st += [Outline("ap_e", book.get("APPENDIX_E_TITLE", LB["ap_e"])),
                   P(book.get("APPENDIX_E_TITLE", LB["ap_e"]), "h1"), rule(1.2, ACCENT, 2, 12),
                   P(book.get("APPENDIX_E_INTRO", ""), "body"), Spacer(1, 6)]
            erows = []
            for item in book.get("APPENDIX_E", []):
                erows.append(P(item, ParagraphStyle("ec", fontName=FB, fontSize=9.2, leading=14.2, textColor=INK,
                                                    wordWrap=WRAP, spaceAfter=2)))
            eb = Table([[erows]], colWidths=[CW])
            eb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CREAM2),
                                    ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                                    ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
            st.append(eb)
            st.append(PageBreak())

        # 맺음말
        st += [Outline("close", LB["closing"]), P(book.get("CLOSING_TITLE", LB["closing"]), "h1"), rule(1.2, ACCENT, 2, 12)]
        for para in book.get("CLOSING", []):
            st.append(P(para, "body"))
        st.append(PageBreak())

        # 판권
        st += [Outline("colophon", LB["colophon"]), P(LB["colophon_title"], "h1"), rule(1.2, ACCENT, 2, 14)]
        crow = [[P(k, ParagraphStyle("ck", fontName=FIB, fontSize=8.0, textColor=ACCENT)),
                 P(v, ParagraphStyle("cv", fontName=FB, fontSize=8.6, textColor=INK, wordWrap=WRAP))]
                for k, v in book.get("COPYRIGHT", [])]
        ct2 = Table(crow, colWidths=[70, CW - 70])
        ct2.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                 ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                 ("TOPPADDING", (0, 0), (-1, -1), 3.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6),
                                 ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE)]))
        st.append(ct2)
        st.append(Spacer(1, 14))
        for para in book.get("COPYRIGHT_NOTE", []):
            st.append(P(para, "small"))
            st.append(Spacer(1, 5))
        st.append(Spacer(1, 8))
        st.append(P(book.get("SOURCES_TITLE", "출처·참고 문헌"),
                    ParagraphStyle("st", fontName=FBD, fontSize=10.6, leading=15, textColor=NAVY, spaceAfter=4)))
        for para in book.get("SOURCES", []):
            st.append(P(para, "small"))
            st.append(Spacer(1, 3))
        doc.build(st)
        return doc

    PAGEMAP.clear()
    tmp = out_path + ".pass1.pdf"
    build_doc(tmp)
    mapping = dict(PAGEMAP)
    toc_numbers = {}
    for i in range(len(ALL_CH)):
        toc_numbers["toc%d" % i] = mapping.get("c%d" % (i + 1), "")
    for k in ("ap_a", "ap_b", "ap_c", "ap_d", "ap_case", "ap_e", "close", "colophon"):
        toc_numbers[k] = mapping.get(k, "")
    PAGEMAP.clear()
    build_doc(out_path, toc_numbers)
    try:
        os.remove(tmp)
    except OSError:
        pass
    try:
        from pypdf import PdfReader
        pages = len(PdfReader(out_path).pages)
    except Exception:                                        # noqa: BLE001
        pages = None
    return {"path": out_path, "pages": pages, "bytes": os.path.getsize(out_path)}


# ── 3. EPUB3 ────────────────────────────────────────────────────────────────
CSS = """@charset "utf-8";
html { font-size: 100%; }
body { font-family: "Noto Serif KR", "Nanum Myeongjo", "Apple SD Gothic Neo", serif;
       line-height: 1.85; color: #191c18; margin: 0; padding: 0 0.2em; word-break: keep-all; }
p { margin: 0 0 0.75em 0; text-indent: 1em; text-align: justify; }
h1, h2, h3 { font-family: "Noto Serif KR", "Nanum Myeongjo", serif; color: #1a2338; line-height: 1.4; }
.cover { margin: 0; padding: 0; text-align: center; }
.cover img { max-width: 100%; height: auto; }
.titlepage { text-align: center; padding-top: 14%; }
.titlepage .tp-label { font-size: 0.72em; letter-spacing: 0.22em; color: #b07c32; text-indent: 0; }
.titlepage h1 { font-size: 2.05em; margin: 0.9em 0 0.15em; letter-spacing: -0.01em; }
.titlepage .tp-sub { font-size: 1.0em; color: #6a685f; text-indent: 0; margin-bottom: 2.4em; }
.titlepage .tp-brand { margin-top: 3.6em; font-size: 0.85em; color: #b07c32; text-indent: 0; letter-spacing: 0.12em; }
h1.sec { font-size: 1.55em; margin: 1.2em 0 0.2em; border-bottom: 1px solid #cda464; padding-bottom: 0.35em; }
.chapter { page-break-before: always; }
.chnum { font-size: 2.4em; color: #cda464; text-indent: 0; margin: 0.8em 0 0; font-weight: bold; line-height: 1; }
.ch-title { font-size: 1.7em; margin: 0.15em 0 0.1em; }
.ch-en { font-size: 0.8em; color: #6a685f; text-indent: 0; margin-bottom: 1.2em; letter-spacing: 0.04em; }
.lead { font-size: 1.02em; color: #b07c32; text-indent: 0; margin: 1.2em 0 1.4em; }
hr.sep { border: 0; border-top: 1px solid #d5d0c3; margin: 2em 0 1.2em; }
.note-label { font-size: 0.72em; letter-spacing: 0.14em; color: #b07c32; text-indent: 0; margin-bottom: 0.2em; }
.note-title { font-size: 1.2em; margin: 0.1em 0 0.9em; }
.note-p { font-size: 0.97em; }
.action { background: #fbf8f0; border-left: 3px solid #b07c32; padding: 0.9em 1em; margin: 1.4em 0; }
.action-t { text-indent: 0; font-weight: bold; color: #1a2338; font-size: 0.9em; margin-bottom: 0.5em; }
.action ul { margin: 0; padding-left: 1.1em; }
.action li { font-size: 0.93em; margin-bottom: 0.4em; line-height: 1.7; }
.caution { background: #faf0ec; padding: 0.9em 1em; margin: 1.2em 0; font-size: 0.88em; color: #4a3835; }
.caution-t { text-indent: 0; font-weight: bold; color: #9e3b33; margin-bottom: 0.3em; font-size: 0.88em; }
table { width: 100%; border-collapse: collapse; margin: 1em 0; font-size: 0.86em; }
th { background: #1a2338; color: #fff; padding: 0.4em; font-weight: bold; }
td { border-bottom: 1px solid #d5d0c3; padding: 0.45em 0.4em; vertical-align: top; }
caption { caption-side: top; text-align: left; color: #b07c32; font-weight: bold; padding-bottom: 0.3em; }
.cmp { background: #fbf8f0; border-left: 3px solid #cda464; padding: 0.7em 0.9em; margin: 0.9em 0; }
.cmp .en { font-size: 0.86em; color: #3f4757; text-indent: 0; margin-bottom: 0.3em; }
.cmp .ko { font-size: 0.95em; text-indent: 0; margin: 0; }
.small { font-size: 0.85em; color: #4a4740; }
.case { background: #f7f3e9; padding: 0.8em 1em; margin: 1em 0; }
.checklist p { text-indent: 0; margin: 0.35em 0; }
"""


def _esc(t):
    return html.escape(str(t), quote=False)


def _paras(lst, cls=""):
    c = ' class="%s"' % cls if cls else ""
    return "\n".join("<p%s>%s</p>" % (c, _esc(p)) for p in lst)


def _xpage(title, body, cls="", lang="ko"):
    hlang = "en" if str(lang).lower() == "en" else "ko"
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
            'lang="%s" xml:lang="%s">\n<head><meta charset="utf-8"/><title>%s</title>'
            '<link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
            '<body class="%s">\n%s\n</body>\n</html>' % (hlang, hlang, _esc(title), cls, body))


def build_epub(book: dict, out_path: str, cover_jpg: str | None = None) -> dict:
    LANG = book_lang(book)
    LB = labels_for(book)
    HLANG = "en" if LANG == "en" else "ko"

    def XP(title, body, cls=""):
        return _xpage(title, body, cls, lang=LANG)

    TITLE = book.get("TITLE", "")
    SUB = book.get("SUB", "")
    AUTHOR = book.get("AUTHOR", "")
    TRANS = book.get("TRANS", "")
    PUB = book.get("PUB", "머니아카이브랩")
    slug = book_slug(book.get("BOOK_DIR", ""))
    uid = "urn:uuid:" + str(__import__("uuid").uuid5(__import__("uuid").NAMESPACE_URL,
                                                     "moneyarchivelab.classics." + slug))
    files: dict = {}
    order = []

    files["OEBPS/cover.xhtml"] = XP(LB["cover"], '<div class="cover"><img src="images/cover.jpg" alt="%s"/></div>' % _esc(TITLE), "cover")
    order.append(("cover", "OEBPS/cover.xhtml", LB["cover"]))
    files["OEBPS/title.xhtml"] = XP(LB["titlepage"], (
        '<div class="titlepage"><p class="tp-label">%s</p>'
        '<h1>%s</h1><p class="tp-sub">%s<br/>%s · %s</p>'
        '<p class="tp-brand">%s</p></div>') % (_esc(LB["title_badge"]), _esc(TITLE), _esc(SUB), _esc(AUTHOR), _esc(TRANS), _esc(PUB)), "front")
    order.append(("title", "OEBPS/title.xhtml", LB["titlepage"]))

    files["OEBPS/front.xhtml"] = XP(LB["front"], (
        '<h1 class="sec">%s</h1>%s<h1 class="sec">%s</h1>%s<h1 class="sec">%s</h1>%s'
        '<p class="small">%s</p><h1 class="sec">%s</h1>%s') % (
        _esc(book.get("TRANSLATOR_NOTE_TITLE", LB["translator_note"])), _paras(book.get("TRANSLATOR_NOTE", [])),
        _esc(book.get("HOW_TO_READ_TITLE", LB["how_to_read"])),
        "".join("<h3>%s</h3><p>%s</p>" % (_esc(t), _esc(d)) for t, d in book.get("HOW_TO_READ", [])),
        _esc(book.get("CHRONO_TITLE", LB["chrono"])),
        "".join("<p><b>%s</b> — %s</p>" % (_esc(y), _esc(e)) for y, e in book.get("CHRONO", [])),
        _esc(book.get("HOW_TO_READ_NOTE", "")),
        _esc(book.get("BIO_TITLE", LB["bio"])), _paras(book.get("BIO", [])),
        ), "front")
    order.append(("front", "OEBPS/front.xhtml", LB["front"]))

    for i, ch in enumerate(book.get("CHAPTERS", []), 1):
        body = ['<section epub:type="chapter" class="chapter">',
                '<p class="chnum">%s</p>' % _esc(str(ch.get("num", "")).zfill(2)),
                '<h1 class="ch-title">%s</h1>' % _esc(ch.get("title", "")),
                '<p class="ch-en">%s</p>' % _esc(ch.get("en", "")),
                '<p class="lead">%s</p>' % _esc(ch.get("lead", ""))]
        body += ["<p>%s</p>" % _esc(p) for p in ch.get("body", [])]
        tb = ch.get("table")
        if tb:
            rows = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % _esc(c) for c in row) for row in tb.get("rows", []))
            body.append('<table><caption>%s</caption><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
                _esc(tb.get("caption", "")), "".join("<th>%s</th>" % _esc(h) for h in tb.get("head", [])), rows))
        body.append('<hr class="sep"/><p class="note-label">%s</p>' % _esc(LB["commentary_label"]))
        nt = ch.get("note_title", "")
        nt = nt.split("— ")[-1] if "— " in nt else nt
        body.append('<h2 class="note-title">%s</h2>' % _esc(nt))
        body.append('<div class="note">%s</div>' % _paras(ch.get("note", []), "note-p"))
        body.append('<div class="action"><p class="action-t">%s</p><ul>%s</ul></div>' %
                    (_esc(LB["actions"]), "".join("<li>%s</li>" % _esc(a) for a in ch.get("actions", []))))
        if ch.get("caution"):
            body.append('<div class="caution"><p class="caution-t">%s</p><p>%s</p></div>' % (_esc(LB["caution"]), _esc(ch["caution"])))
        body.append("</section>")
        fn = "OEBPS/ch%02d.xhtml" % i
        ch_label = ("%s — %s" % (ch.get("num", ""), ch.get("title", ""))) if LANG == "en" else ("%s장 %s" % (ch.get("num", ""), ch.get("title", "")))
        files[fn] = XP(ch_label, "\n".join(body), "chapter")
        order.append(("ch%02d" % i, fn, ch_label))

    # 부록 A
    if book.get("APPENDIX_A"):
        ap = ['<h1 class="sec">%s</h1><p>%s</p>' % (_esc(book.get("APPENDIX_A_TITLE", "부록 A")), _esc(book.get("APPENDIX_A_INTRO", "")))]
        for week, items in book.get("APPENDIX_A", []):
            ap.append("<h2>%s</h2><table>" % _esc(week))
            for it in items:
                d, q = (it.split(" — ", 1) + [""])[:2] if " — " in it else (it, "")
                ap.append("<tr><td>%s</td><td>□ %s</td><td></td></tr>" % (_esc(d), _esc(q)))
            ap.append("</table>")
        files["OEBPS/ap_a.xhtml"] = XP(LB["ap_a"], "".join(ap), "chapter")
        order.append(("ap_a", "OEBPS/ap_a.xhtml", LB["ap_a"]))

    # 부록 B
    if book.get("APPENDIX_B"):
        ab = ['<h1 class="sec">%s</h1><p>%s</p><table>' % (_esc(book.get("APPENDIX_B_TITLE", "부록 B")), _esc(book.get("APPENDIX_B_INTRO", ""))),
              "<thead><tr><th>%s</th><th>%s</th><th>%s</th><th>%s</th></tr></thead><tbody>" % (
                  _esc(LB["num"]), _esc(LB["title"]), _esc(LB["core"]), _esc(LB["practice"]))]
        for num, title, core, act in book.get("APPENDIX_B", []):
            ab.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (_esc(num), _esc(title), _esc(core), _esc(act)))
        ab.append("</tbody></table>")
        files["OEBPS/ap_b.xhtml"] = XP(LB["ap_b"], "".join(ab), "chapter")
        order.append(("ap_b", "OEBPS/ap_b.xhtml", LB["ap_b"]))

    # 부록 C — 데이터가 있을 때만(단일 언어 판본은 생략)
    if book.get("APPENDIX_C"):
        ac = ['<h1 class="sec">%s</h1><p>%s</p>' % (_esc(book.get("APPENDIX_C_TITLE", "부록 C")), _esc(book.get("APPENDIX_C_INTRO", "")))]
        for n, pair in enumerate(book.get("APPENDIX_C", []), 1):
            ac.append('<div class="cmp"><p class="en">%d. %s</p><p class="ko">%s</p></div>' % (n, _esc(pair[0]), _esc(pair[1])))
        files["OEBPS/ap_c.xhtml"] = XP(LB["ap_c"], "".join(ac), "chapter")
        order.append(("ap_c", "OEBPS/ap_c.xhtml", LB["ap_c"]))

    # 부록 D
    if book.get("APPENDIX_D"):
        ad = ['<h1 class="sec">%s</h1><p>%s</p><table><thead><tr><th>%s</th><th>%s</th></tr></thead><tbody>' %
              (_esc(book.get("APPENDIX_D_TITLE", "부록 D")), _esc(book.get("APPENDIX_D_INTRO", "")),
               _esc(LB["item"]), _esc(LB["figure"]))]
        for k, v in book.get("APPENDIX_D", []):
            ad.append("<tr><td>%s</td><td>%s</td></tr>" % (_esc(k), _esc(v)))
        ad.append("</tbody></table>")
        files["OEBPS/ap_d.xhtml"] = XP(LB["ap_d"], "".join(ad), "chapter")
        order.append(("ap_d", "OEBPS/ap_d.xhtml", LB["ap_d"]))

    # 부록 E — 사례
    if book.get("CASES"):
        ae = ['<h1 class="sec">%s</h1><p>%s</p>' % (_esc(book.get("CASES_TITLE", LB["ap_case"])), _esc(book.get("CASES_INTRO", "")))]
        for label, body in book.get("CASES", []):
            ae.append('<div class="case"><h3>%s</h3><p>%s</p></div>' % (_esc(label), _esc(body)))
        files["OEBPS/ap_e.xhtml"] = XP(LB["ap_case"], "".join(ae), "chapter")
        order.append(("ap_case", "OEBPS/ap_e.xhtml", book.get("CASES_TITLE", LB["ap_case"])))

    # 부록 F — 체크리스트
    if book.get("APPENDIX_E"):
        af = ['<h1 class="sec">%s</h1><p>%s</p><div class="checklist">%s</div>' % (
            _esc(book.get("APPENDIX_E_TITLE", "부록 F — 체크리스트")), _esc(book.get("APPENDIX_E_INTRO", "")),
            "".join("<p>%s</p>" % _esc(x) for x in book.get("APPENDIX_E", [])))]
        files["OEBPS/ap_f.xhtml"] = XP(LB["ap_e"], "".join(af), "chapter")
        order.append(("ap_e", "OEBPS/ap_f.xhtml", book.get("APPENDIX_E_TITLE", LB["ap_e"])))

    files["OEBPS/closing.xhtml"] = XP(LB["closing"], '<h1 class="sec">%s</h1>%s' % (
        _esc(book.get("CLOSING_TITLE", LB["closing"])), _paras(book.get("CLOSING", []))), "front")
    order.append(("close", "OEBPS/closing.xhtml", LB["closing"]))

    col = ['<h1 class="sec">%s</h1><table>' % _esc(LB["colophon_title"])]
    for k, v in book.get("COPYRIGHT", []):
        col.append("<tr><td><b>%s</b></td><td>%s</td></tr>" % (_esc(k), _esc(v)))
    col.append("</table>")
    col += ['<p class="small">%s</p>' % _esc(p) for p in book.get("COPYRIGHT_NOTE", [])]
    col.append('<h3>%s</h3>' % _esc(book.get("SOURCES_TITLE", "출처·참고 문헌")))
    col += ['<p class="small">%s</p>' % _esc(p) for p in book.get("SOURCES", [])]
    files["OEBPS/colophon.xhtml"] = XP(LB["colophon"], "".join(col), "front")
    order.append(("colophon", "OEBPS/colophon.xhtml", LB["colophon"]))

    files["OEBPS/style.css"] = CSS
    # nav
    nav_items = "".join('<li><a href="%s">%s</a></li>' % (os.path.basename(fn), _esc(label))
                        for _i, fn, label in order if _i != "cover")
    files["OEBPS/nav.xhtml"] = XP(LB["toc"], '<nav epub:type="toc" id="toc"><h1>%s</h1><ol>%s</ol></nav>'
                                  % (_esc(LB["toc"]), nav_items), "front")
    manifest = "".join('<item id="%s" href="%s" media-type="application/xhtml+xml"/>' % (i, os.path.basename(fn))
                       for i, fn, _l in order)
    manifest += '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
    manifest += '<item id="css" href="style.css" media-type="text/css"/>'
    manifest += '<item id="coverimg" href="images/cover.jpg" media-type="image/jpeg" properties="cover-image"/>'

    def _dt():
        return datetime.now(KST).strftime("%Y-%m-%dT%H:%M:%SZ")

    opf = ('<?xml version="1.0" encoding="utf-8"?>\n'
           '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="%s">\n'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
           '<dc:identifier id="uid">%s</dc:identifier>\n'
           '<dc:title id="t1">%s — %s</dc:title>\n'
           '<dc:creator>%s</dc:creator>\n<dc:language>%s</dc:language>\n'
           '<dc:publisher>%s</dc:publisher>\n'
           '<dc:date>%s</dc:date>\n'
           '<dc:rights>%s</dc:rights>\n'
           '<meta property="dcterms:modified">%s</meta>\n'
           '<meta name="cover" content="coverimg"/>\n'
           '</metadata>\n<manifest>\n%s\n</manifest>\n<spine>\n%s\n</spine>\n</package>'
           % (HLANG, uid, _esc(TITLE), _esc(SUB), _esc(AUTHOR), HLANG, _esc(PUB),
              datetime.now(KST).strftime("%Y-%m-%d"), _esc(LB["rights"] % PUB), _dt(), manifest,
              "\n".join('<itemref idref="%s"/>' % i for i, _fn, _l in order)))
    files["OEBPS/content.opf"] = opf
    files["OEBPS/toc.ncx"] = ('<?xml version="1.0" encoding="utf-8"?>\n'
                              '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
                              '<head><meta name="dtb:uid" content="%s"/></head>\n<docTitle><text>%s</text></docTitle>\n'
                              '<navMap>%s</navMap></ncx>' % (
                                  uid, _esc(TITLE),
                                  "".join('<navPoint id="np%d" playOrder="%d"><navLabel><text>%s</text></navLabel>'
                                          '<content src="%s"/></navPoint>' % (n, n, _esc(l), os.path.basename(fn))
                                          for n, (_i, fn, l) in enumerate(order, 1))))
    files["META-INF/container.xml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                                       '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                                       '<rootfiles><rootfile full-path="OEBPS/content.opf" '
                                       'media-type="application/oebps-package+xml"/></rootfiles></container>')

    with zipfile.ZipFile(out_path, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        for fn, data in files.items():
            if fn == "mimetype":
                continue
            z.writestr(fn, data, compress_type=zipfile.ZIP_DEFLATED)
        if cover_jpg and os.path.isfile(cover_jpg):
            z.write(cover_jpg, "OEBPS/images/cover.jpg", compress_type=zipfile.ZIP_DEFLATED)
    return {"path": out_path, "bytes": os.path.getsize(out_path)}


# ── 4. 표지·썸네일·미리보기 ──────────────────────────────────────────────────
def make_cover(book: dict, out_dir: str) -> dict:
    from PIL import Image, ImageDraw, ImageFont

    os.makedirs(out_dir, exist_ok=True)
    slug = book_slug(book.get("BOOK_DIR", ""))
    acc = ACCENTS.get(slug, DEFAULT_ACCENT)
    TITLE = book.get("TITLE", "")
    SUB = book.get("SUB", "")
    AUTHOR = book.get("AUTHOR", "")
    PUB = book.get("PUB", "머니아카이브랩")
    en_line = ""
    for part in SUB.split("·"):
        part = part.strip()
        if "『" in part and "』" in part:
            en_line = part.split("『")[1].split("』")[0]
            break

    def font(path, size):
        return ImageFont.truetype(path, size)

    def vgrad(w, h, top, bottom):
        img = Image.new("RGB", (1, h))
        d = ImageDraw.Draw(img)
        for y in range(h):
            t = y / max(1, h - 1)
            d.point((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
        return img.resize((w, h))

    def ctext(d, y, text, f, fill, W, tracking=0):
        if tracking:
            ws = [d.textlength(c, font=f) for c in text]
            total = sum(ws) + tracking * (len(text) - 1)
            x = (W - total) / 2
            for c, w in zip(text, ws):
                d.text((x, y), c, font=f, fill=fill)
                x += w + tracking
        else:
            w = d.textlength(text, font=f)
            d.text(((W - w) / 2, y), text, font=f, fill=fill)

    W, H = 2481, 3508
    img = vgrad(W, H, acc["bg1"], acc["bg2"]).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    gold = acc["gold"]
    paper = acc["paper"]

    # 배경 질감 — 옅은 곡선 무늬
    for i in range(0, H, 9):
        d.line([(0, i), (W, i)], fill=(255, 255, 255, 4), width=1)
    d.rectangle([150, 190, W - 150, 196], fill=gold + (150,))
    d.rectangle([150, H - 196, W - 150, H - 190], fill=gold + (150,))

    # 모티프 — 책마다 다른 조판 선화
    cx = W // 2
    if slug == "walden-korean":
        # 연못의 물결 동심원 + 소나무 두 그루
        cy = 1130
        for r, a in [(420, 70), (330, 95), (240, 120), (150, 150)]:
            d.ellipse([cx - r, cy - r // 2, cx + r, cy + r // 2], outline=gold + (a,), width=5)
        for ox in (-300, 300):
            bx = cx + ox
            d.line([(bx, cy + 20), (bx, cy - 340)], fill=gold + (160,), width=10)
            for k in range(5):
                yy = cy - 90 - k * 60
                half = 120 - k * 18
                d.line([(bx - half, yy + 40), (bx, yy - 40), (bx + half, yy + 40)], fill=gold + (160,), width=8)
    elif slug == "meditations-korean":
        # 로마 기둥 + 월계관 원
        cy = 1120
        d.ellipse([cx - 360, cy - 360, cx + 360, cy + 360], outline=gold + (150,), width=7)
        for i in range(24):
            import math
            a = i * math.pi * 2 / 24
            x1, y1 = cx + math.cos(a) * 360, cy + math.sin(a) * 360
            x2, y2 = cx + math.cos(a) * 410, cy + math.sin(a) * 410
            d.line([(x1, y1), (x2, y2)], fill=gold + (130,), width=6)
        # 기둥
        d.rectangle([cx - 36, cy - 250, cx + 36, cy + 250], outline=gold + (170,), width=6)
        for yy in range(cy - 230, cy + 250, 42):
            d.line([(cx - 36, yy), (cx + 36, yy)], fill=gold + (120,), width=4)
        d.rectangle([cx - 110, cy - 280, cx + 110, cy - 250], outline=gold + (170,), width=6)
        d.rectangle([cx - 110, cy + 250, cx + 110, cy + 280], outline=gold + (170,), width=6)
    else:
        d.ellipse([cx - 300, 800, cx + 300, 1400], outline=gold + (140,), width=6)

    # 제목 — 길이에 따라 글자 크기 조정
    tsize = 300 if len(TITLE) <= 3 else 240
    y = 1680
    ctext(d, y, TITLE, font(F_SANS_B, tsize), paper, W, tracking=18)
    d.rectangle([cx - 130, y + tsize + 80, cx + 130, y + tsize + 88], fill=gold)
    ctext(d, y + tsize + 150, en_line or "PUBLIC DOMAIN CLASSIC", font(F_UI, 74), gold, W, tracking=12)
    sub_short = " · ".join([p.strip() for p in SUB.split("·")[1:3]])[:44]
    ctext(d, y + tsize + 270, sub_short, font(F_SANS, 66), (205, 208, 200), W)
    ctext(d, y + tsize + 380, AUTHOR, font(F_SANS, 68), (190, 192, 186), W)

    ctext(d, H - 400, PUB, font(F_SANS_B, 60), gold, W, tracking=10)
    ctext(d, H - 322, "2026년 12월 · 전자책 초판 · 정선 완역과 해설", font(F_SANS, 44), acc["muted"], W)

    paths = {}
    p = os.path.join(out_dir, "cover-2481x3508.jpg"); img.save(p, quality=92); paths["cover_full"] = p
    p = os.path.join(out_dir, "cover-1400x1980.jpg"); img.resize((1400, 1980), Image.LANCZOS).save(p, quality=90); paths["cover_1400"] = p
    p = os.path.join(out_dir, "cover-700x990.jpg"); img.resize((700, 990), Image.LANCZOS).save(p, quality=88); paths["cover_700"] = p
    p = os.path.join(out_dir, "cover.jpg"); img.resize((900, 1273), Image.LANCZOS).save(p, quality=88); paths["cover"] = p
    p = os.path.join(out_dir, "thumbnail-900.jpg"); img.resize((900, 900), Image.LANCZOS).save(p, quality=86); paths["thumbnail"] = p
    p = os.path.join(out_dir, "preview-1600x1200.jpg"); img.resize((1600, 1200), Image.LANCZOS).save(p, quality=85); paths["preview"] = p
    return paths


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("usage: classics_render.py <book_dir> [out_dir]")
        raise SystemExit(2)
    bdir = sys.argv[1]
    b = load_book(bdir)
    od = sys.argv[2] if len(sys.argv) > 2 else os.path.join(bdir, "out")
    os.makedirs(od, exist_ok=True)
    cv = make_cover(b, od)
    pdf = build_pdf(b, os.path.join(od, "book.pdf"), cv["cover_1400"])
    ep = build_epub(b, os.path.join(od, "book.epub"), cv["cover"])
    print(json.dumps({"pdf": pdf, "epub": ep, "cover": cv, "features": gate_features(b)}, ensure_ascii=False, indent=1))
