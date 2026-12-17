#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""전자책·스토어 상품 품질 게이트 (Ebook Gate · 2026-12-16).

대표 지시
  "지금 그애들 발행하는 전자책들 형편없던데" (#42438)
  "진짜 남들이 상품화해서 올려서 잘 팔리는 수준으로 내용이 잘 구성되었음해" (#42472)

무엇을 막나
  단순 요약 나열·얕은 목차만 있는 '전자책 같은 파일'이 판매 페이지에 올라가는 것을 막는다.
  앞으로 대빵/무인 공장이 새로 만드는 전자책·가이드(ebook·store)는 아래 완결형 구성을
  모두 갖춰야 통과한다.

통과 기준 (EBOOK_STANDARD)
  ① 분량      PDF 24쪽 이상 · 공백 제외 15,000자 이상
  ② 문제·수치  문제 상황 서술 + 핵심 숫자(원·%·만원·점·년) 60개 이상
  ③ 비교·공식  전후 비교표(표/그림 번호 12개 이상 + 비교 표현) 또는 계산 공식 8개 이상
  ④ 사례 3건+  실제 사례(성공/실패) 3건 이상 — A씨~J씨 · 사례 N · 시나리오 N 등
  ⑤ 실행      체크리스트(□) 20개 이상 + 스크립트/양식/워크시트 표현
  ⑥ 패키지    PDF 실존(%PDF 매직·쪽수) + 표지 이미지(600px 이상)
  + 판매 페이지(listing)   누구에게/아끼는 돈·숫자/상세 목차/포함 부록/자주 묻는 질문 +
    표지·미리보기 이미지 2장 이상 + 정사각 썸네일(≥600×600)

사용
    python3 scripts/ebook_gate.py --audit            # gumroad-queue 전체 감사(결과를 data/ebook-gate.json 에 기록)
    python3 scripts/ebook_gate.py --pdf <pdf> [--cover <jpg>]
    python3 scripts/ebook_gate.py --text <file>
    python3 scripts/ebook_gate.py --item <queue id | json file>
    from ebook_gate import check_pdf, check_listing, check_item
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
WS = os.path.abspath(os.path.join(ROOT, "..", ".."))       # /workspace (상품 원본 위치)
QUEUE = os.path.join(DATA, "gumroad-queue.json")
REPORT = os.path.join(DATA, "ebook-gate.json")

VERSION = "2026-12-16.1"

# ── 기준값 ──────────────────────────────────────────────────────────────────
MIN_PAGES = 24
MIN_CHARS = 15000          # 공백 제외 글자 수
MIN_NUMBERS = 60           # 고유 숫자 토큰(만원·원·%·점·년 등)
MIN_CASES = 3              # 실제 사례(성공/실패)
MIN_TABLE_MARKS = 12       # 표/그림 번호(표 1-1, 그림 2-1 …)
MIN_COMPARE_WORDS = 8
MIN_FORMULA = 8
MIN_PROBLEM_WORDS = 8
MIN_CHECKBOX = 20
MIN_SCRIPT_WORDS = 5
MIN_COVER_PX = 600

# 판매 페이지(listing) 기준
MIN_LISTING_TEXT = 1800
MIN_LISTING_H2 = 4
MIN_LISTING_LI = 12
MIN_LISTING_NUMBERS = 15
MIN_COVERS = 2

NUM_RE = re.compile(r"\d[\d,.]*\s*(?:만원|원|%p|%|점|년|개월|개|쪽|명|건|배|억|천만|대)")
TABLE_RE = re.compile(r"표\s*\d+\s*[-–]\s*\d+|그림\s*\d+\s*[-–]\s*\d+")
FORMULA_RE = re.compile(r"손익분기|계산식|계산\s*공식|공식|÷|×|=\s*\(")
PROBLEM_RE = re.compile(r"문제|왜\s|이유|상황|함정|착각|실수|실패")
COMPARE_RE = re.compile(r"비교|구분|전\s*후|전·후|대비")
SCRIPT_RE = re.compile(r"스크립트|양식|워크시트|체크리스트|캘린더")

LISTING_SECTIONS = [
    ("who", "이런 분께/누구에게", re.compile(r"이런\s*분께|누구에게|이런\s*분|필요한\s*분")),
    ("savings", "아끼는 시간·돈(수치)", re.compile(r"아끼는|절약|절감|아낄|아낍")),
    ("toc", "상세 목차", re.compile(r"목차")),
    ("appendix", "포함 부록(체크리스트·계산표)", re.compile(r"부록|체크리스트")),
    ("faq", "자주 묻는 질문", re.compile(r"자주\s*묻는\s*질문|FAQ", re.I)),
]


# ── 공통 ────────────────────────────────────────────────────────────────────
def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                            # noqa: BLE001
        return default


def _save(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _abs(path: str) -> str:
    if not path:
        return ""
    return path if os.path.isabs(path) else os.path.join(WS, path)


def _dims(path: str):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:                                            # noqa: BLE001
        return None


def extract_pdf(path: str) -> dict:
    """PDF → {ok, pages, text, error}."""
    path = _abs(path)
    if not path or not os.path.isfile(path):
        return {"ok": False, "pages": 0, "text": "", "error": f"PDF 없음: {path}"}
    try:
        with open(path, "rb") as f:
            head = f.read(5)
        if head[:4] != b"%PDF":
            return {"ok": False, "pages": 0, "text": "", "error": "PDF 매직바이트 아님"}
        try:
            from pypdf import PdfReader
            rd = PdfReader(path)
            pages = len(rd.pages)
            text = "\n".join((p.extract_text() or "") for p in rd.pages)
        except Exception:                                        # noqa: BLE001 - pymupdf 폴백
            import pymupdf
            doc = pymupdf.open(path)
            pages = doc.page_count
            text = "\n".join(pg.get_text() for pg in doc)
            doc.close()
        text = text.replace("\x00", "")
        return {"ok": True, "pages": pages, "text": text, "error": ""}
    except Exception as e:                                       # noqa: BLE001
        return {"ok": False, "pages": 0, "text": "", "error": f"{type(e).__name__}: {e}"[:200]}


def _features(text: str) -> dict:
    t = (text or "").replace("\x00", "")
    nows = len(re.sub(r"\s+", "", t))
    nums = set(NUM_RE.findall(t))
    cases = set()
    for m in re.findall(r"(?m)^\s*([A-J])\s*(?:[.)·]\s|\s*씨)", t):
        cases.add("letter:" + m)
    cases |= set(re.findall(r"(?<![가-힣A-Za-z])([A-J])씨", t))
    cases |= set(re.findall(r"사례\s*\d+", t))
    cases |= set(re.findall(r"시나리오\s*\d+", t))
    cases |= set(re.findall(r"(?m)^\s*사례\s*[1-9]", t))
    return {
        "chars": nows,
        "numbers": len(nums),
        "cases": len(cases),
        "case_markers": sorted(cases)[:20],
        "table_marks": len(TABLE_RE.findall(t)),
        "compare_words": len(COMPARE_RE.findall(t)),
        "formula": len(FORMULA_RE.findall(t)),
        "problem_words": len(PROBLEM_RE.findall(t)),
        "checkboxes": t.count("□"),
        "script_words": len(SCRIPT_RE.findall(t)),
    }


def analyze_text(text: str, pages: int | None = None) -> dict:
    """본문 텍스트의 완결형 전자책 구성을 채점한다(패키지 항목 제외, 90점 만점)."""
    f = _features(text)
    checks = []

    length_ok = f["chars"] >= MIN_CHARS and (pages is None or pages >= MIN_PAGES)
    checks.append({"id": "length", "label": f"최소 분량 — {MIN_PAGES}쪽·공백 제외 {MIN_CHARS:,}자", "weight": 20,
                   "ok": bool(length_ok), "got": f"{pages if pages is not None else '?'}쪽 · {f['chars']:,}자",
                   "need": f"≥{MIN_PAGES}쪽 · ≥{MIN_CHARS:,}자"})

    pn_ok = f["problem_words"] >= MIN_PROBLEM_WORDS and f["numbers"] >= MIN_NUMBERS
    checks.append({"id": "problem_numbers", "label": "문제 정의 + 핵심 수치", "weight": 15,
                   "ok": bool(pn_ok), "got": f"문제 표현 {f['problem_words']} · 고유 숫자 {f['numbers']}",
                   "need": f"≥{MIN_PROBLEM_WORDS} · ≥{MIN_NUMBERS}"})

    cf_ok = ((f["table_marks"] >= MIN_TABLE_MARKS and f["compare_words"] >= MIN_COMPARE_WORDS)
             or f["formula"] >= MIN_FORMULA)
    checks.append({"id": "compare_formula", "label": "전후 비교표 / 계산 공식", "weight": 20,
                   "ok": bool(cf_ok),
                   "got": f"표·그림 {f['table_marks']} · 비교 표현 {f['compare_words']} · 공식 {f['formula']}",
                   "need": f"표·그림 ≥{MIN_TABLE_MARKS}+비교 ≥{MIN_COMPARE_WORDS} 또는 공식 ≥{MIN_FORMULA}"})

    case_ok = f["cases"] >= MIN_CASES
    checks.append({"id": "cases", "label": f"실제 사례 {MIN_CASES}건 이상(성공/실패)", "weight": 20,
                   "ok": bool(case_ok), "got": f"{f['cases']}건 {f['case_markers'][:8]}",
                   "need": f"≥{MIN_CASES}건 (A씨~, 사례 N, 시나리오 N)"})

    ck_ok = f["checkboxes"] >= MIN_CHECKBOX and f["script_words"] >= MIN_SCRIPT_WORDS
    checks.append({"id": "checklist_script", "label": "바로 실행 체크리스트·스크립트/양식", "weight": 15,
                   "ok": bool(ck_ok), "got": f"□ {f['checkboxes']} · 스크립트·양식 표현 {f['script_words']}",
                   "need": f"□ ≥{MIN_CHECKBOX} · 스크립트/양식 ≥{MIN_SCRIPT_WORDS}"})

    score = sum(c["weight"] for c in checks if c["ok"])
    missing = [c["label"] for c in checks if not c["ok"]]
    return {"ok": not missing, "score": score, "max_score": 90, "checks": checks,
            "missing": missing, "features": f}


def check_pdf(path: str, cover_path: str | None = None) -> dict:
    """PDF 단독 검사(텍스트 구성 90 + 표지 패키지 10 = 100점)."""
    ex = extract_pdf(path)
    if not ex["ok"]:
        return {"ok": False, "score": 0, "max_score": 100, "error": ex["error"], "checks": [], "missing": [ex["error"]]}
    res = analyze_text(ex["text"], pages=ex["pages"])
    checks = list(res["checks"])
    # ⑥ 패키지 — 표지 이미지
    cover_ok, cover_note = False, "표지 이미지 미지정"
    if cover_path:
        cp = _abs(cover_path)
        if os.path.isfile(cp):
            dims = _dims(cp)
            if dims and min(dims) >= MIN_COVER_PX:
                cover_ok, cover_note = True, f"{os.path.basename(cp)} {dims[0]}×{dims[1]}"
            else:
                cover_note = f"표지 해상도 부족: {dims}"
        else:
            cover_note = f"표지 파일 없음: {cover_path}"
    checks.append({"id": "package", "label": "표지 + PDF 패키지", "weight": 10, "ok": bool(cover_ok),
                   "got": f"PDF {ex['pages']}쪽 · 표지 {cover_note}",
                   "need": f"PDF %PDF · 표지 ≥{MIN_COVER_PX}px"})
    score = sum(c["weight"] for c in checks if c["ok"])
    missing = [c["label"] for c in checks if not c["ok"]]
    return {"ok": not missing, "score": score, "max_score": 100, "pages": ex["pages"],
            "checks": checks, "missing": missing, "features": res["features"],
            "text_chars": res["features"]["chars"]}


def _strip_html(html: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", str(html or ""))
    txt = (txt.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
              .replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " "))
    return re.sub(r"\s+", " ", txt).strip()


def check_listing(item: dict) -> dict:
    """판매 페이지(상세 설명 + 표지/미리보기/썸네일) 검사."""
    item = item or {}
    html = str(item.get("description_html") or "")
    text = _strip_html(html)
    checks = []

    # 1) 필수 섹션 5종
    missing_sections = [label for key, label, rx in LISTING_SECTIONS if not rx.search(text)]
    checks.append({"id": "listing_sections", "label": "누구에게 / 아끼는 돈 / 상세 목차 / 포함 부록 / FAQ", "weight": 25,
                   "ok": not missing_sections, "got": "5/5" if not missing_sections else "누락: " + ", ".join(missing_sections),
                   "need": "5개 섹션 모두"})

    # 2) 분량과 구조
    h2 = len(re.findall(r"<h2[ >]", html, re.I)) + len(re.findall(r"<h3[ >]", html, re.I))
    li = len(re.findall(r"<li[ >]", html, re.I))
    nums = len(set(NUM_RE.findall(text)))
    ok2 = len(text) >= MIN_LISTING_TEXT and h2 >= MIN_LISTING_H2 and li >= MIN_LISTING_LI and nums >= MIN_LISTING_NUMBERS
    checks.append({"id": "listing_body", "label": "전환형 상세 설명(분량·소제목·목록·수치)", "weight": 20,
                   "ok": bool(ok2), "got": f"본문 {len(text):,}자 · 소제목 {h2} · 항목 {li} · 숫자 {nums}",
                   "need": f"≥{MIN_LISTING_TEXT:,}자 · ≥{MIN_LISTING_H2} · ≥{MIN_LISTING_LI} · ≥{MIN_LISTING_NUMBERS}"})

    # 3) 표지 + 미리보기 이미지
    covers = [c for c in (item.get("cover_images") or []) if c]
    cover_ok = []
    for c in covers:
        cp = _abs(c)
        if os.path.isfile(cp) and (os.path.getsize(cp) > 20_000):
            cover_ok.append(c)
    c_ok = len(cover_ok) >= MIN_COVERS
    checks.append({"id": "listing_covers", "label": f"표지·미리보기 이미지 {MIN_COVERS}장 이상", "weight": 20,
                   "ok": bool(c_ok), "got": f"{len(cover_ok)}장", "need": f"≥{MIN_COVERS}장 (실제 파일 존재)"})

    # 4) 썸네일 — 정사각 ≥600×600
    thumb = _abs(item.get("thumbnail_image") or "")
    t_ok, t_note = False, "썸네일 미지정"
    if thumb and os.path.isfile(thumb):
        dims = _dims(thumb)
        if dims and dims[0] == dims[1] and dims[0] >= 600 and os.path.getsize(thumb) < 5 * 1024 * 1024:
            t_ok, t_note = True, f"{dims[0]}×{dims[1]} · {os.path.getsize(thumb)//1024}KB"
        else:
            t_note = f"규격 미달: {dims} / {os.path.getsize(thumb)//1024}KB"
    checks.append({"id": "listing_thumbnail", "label": "정사각 썸네일 ≥600×600 · <5MB", "weight": 15,
                   "ok": bool(t_ok), "got": t_note, "need": "600×600 이상 · 5MB 미만 · JPG/PNG"})

    # 5) 가격·태그
    ok5 = bool(item.get("title")) and bool(item.get("slug")) and int(item.get("price_cents") or 0) > 0 \
        and len([t for t in (item.get("tags") or []) if str(t).strip()]) >= 3
    checks.append({"id": "listing_meta", "label": "제목·슬러그·가격·태그 3개 이상", "weight": 20,
                   "ok": bool(ok5), "got": f"price={item.get('price_cents')} · tags={len(item.get('tags') or [])}",
                   "need": "제목·슬러그·가격>0·태그≥3"})

    score = sum(c["weight"] for c in checks if c["ok"])
    missing = [c["label"] for c in checks if not c["ok"]]
    return {"ok": not missing, "score": score, "max_score": 100, "checks": checks, "missing": missing}


def check_item(item: dict) -> dict:
    """queue 항목 1건 = PDF 본문 게이트 + 판매 페이지 게이트."""
    pdf = item.get("file") or ""
    covers = item.get("cover_images") or []
    cover = item.get("cover_image") or (covers[1] if len(covers) > 1 else (covers[0] if covers else ""))
    # 표지는 첫 장이 아니라 실제 책 표지(cover.jpg)를 우선 확인한다.
    for c in covers:
        if str(c).endswith("/cover.jpg") or str(c).endswith("cover.jpg"):
            cover = c
            break
    p = check_pdf(pdf, cover)
    l = check_listing(item)
    ok = bool(p.get("ok")) and bool(l.get("ok"))
    return {"id": item.get("id"), "title": item.get("title"), "slug": item.get("slug"),
            "ok": ok, "pdf": p, "listing": l,
            "score": round((p.get("score", 0) * 0.6) + (l.get("score", 0) * 0.4)),
            "missing": (p.get("missing") or []) + (l.get("missing") or [])}


def audit(write: bool = True) -> dict:
    q = _load(QUEUE, {"items": []})
    items = q.get("items") or []
    results = [check_item(it) for it in items]
    out = {"version": VERSION, "at": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
           "ok": all(r["ok"] for r in results) if results else False,
           "count": len(results), "passed": sum(1 for r in results if r["ok"]),
           "items": [{"id": r["id"], "slug": r["slug"], "ok": r["ok"], "score": r["score"],
                      "pdf_score": r["pdf"].get("score"), "pages": r["pdf"].get("pages"),
                      "chars": r["pdf"].get("text_chars"),
                      "listing_score": r["listing"].get("score"), "missing": r["missing"]} for r in results]}
    if write:
        _save(REPORT, out)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="전자책·스토어 상품 품질 게이트")
    ap.add_argument("--audit", action="store_true", help="gumroad-queue 전체 감사")
    ap.add_argument("--pdf", help="PDF 경로")
    ap.add_argument("--cover", help="표지 이미지 경로(선택)")
    ap.add_argument("--text", help="텍스트 파일 경로")
    ap.add_argument("--item", help="queue id 또는 JSON 파일 경로")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    if a.audit:
        res = audit(write=True)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if res["ok"] else 1
    if a.pdf:
        res = check_pdf(a.pdf, a.cover)
    elif a.text:
        try:
            with open(a.text, encoding="utf-8") as f:
                txt = f.read()
        except Exception as e:                                   # noqa: BLE001
            print("텍스트 읽기 실패:", e)
            return 2
        res = analyze_text(txt)
    elif a.item:
        q = _load(QUEUE, {"items": []})
        it = next((x for x in (q.get("items") or []) if x.get("id") == a.item), None)
        if it is None and os.path.isfile(a.item):
            it = _load(a.item, None)
        if it is None:
            print("항목을 찾을 수 없음:", a.item)
            return 2
        res = check_item(it)
    else:
        ap.print_help()
        return 0
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
