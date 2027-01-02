#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gumroad 게이트 프로파일 (P1) — 문학 에디션(classics)과 실용서(ebook)를 다른 기준으로 심사한다.

왜 필요한가 (2027-01-02 실측)
  · scripts/ebook_gate.py 는 "실용 전자책"(문제정의·수치 60개·사례 3건·체크리스트 20개…) 기준이다.
  · 그래서 고전 문학 PDF 는 구조상 통과할 수 없다 — 대기 중인 영어 고전 2건(gb-walden-en,
    gb-meditations-en)을 실제로 돌리면 score 40/100, 4개 항목(problem_numbers, compare_formula,
    cases, checklist_script)과 한국어 섹션 2개(listing_sections, listing_body)에서 탈락한다.
  · 이 파일은 문학 에디션 전용 게이트(check_classics_item)를 제공하고, scripts/gumroad_publish.py 의
    gate_of() 가 profile_of(item) == "classics" 일 때 이 게이트를 부르도록 한다(P1 패치).

문학 에디션(classics) 게이트 — 100점
  ① pdf       PDF 실존·%PDF·쪽수 ≥ 100
  ② epub      EPUB 실존·20KB 이상·ZIP 매직
  ③ package   표지·미리보기 이미지 ≥ 2장(각 20KB↑) + 정사각 썸네일 ≥ 600px·< 5MB
  ④ meta      제목·슬러그·가격 $2.99~$9.99(299~999 cents)·USD·태그 ≥ 3·단일 언어
  ⑤ listing   상세 설명 ≥ 1,800자 + 필수 4섹션(Who it is for/What you get/Contents/FAQ 또는 한국어)
  ⑥ hygiene   금지 브랜드·개인정보 0건, TODO/HYDRATION_REQUIRED/PENDING_LOCAL_FETCH/$0.00 0건,
              2026 AI 고지(AI 기본법·AI disclosure) 존재
  ⑦ truthful  제목이 "Audiobook/오디오북"을 약속하면 실제 오디오 ZIP 증거가 있어야 한다
  ⑧ rights    퍼블릭 도메인 출처(Project Gutenberg 등) 표기 존재

사용
  python3 scripts/gumroad_gate_profiles.py --audit [--write data/gumroad-gate-profiles.json]
  python3 scripts/gumroad_gate_profiles.py --item gb-walden-en
  python3 scripts/gumroad_gate_profiles.py --select --max 1 --stage data/gumroad-stage.json \
          --github-output --write data/gumroad-gate-profiles.json

환경
  HAEBOM_WS  상품 원본 루트(기본: 저장소 루트의 두 단계 위 — gumroad_publish.py 의 WS 와 동일 규칙)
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
WS = os.path.abspath(os.environ.get("HAEBOM_WS") or os.path.join(ROOT, "..", ".."))
QUEUE = os.path.join(DATA, "gumroad-queue.json")
LOG = os.path.join(DATA, "gumroad-publish.json")
REPORT = os.path.join(DATA, "gumroad-gate-profiles.json")

VERSION = "2027-01-02.1"

# 문학 에디션 기준
MIN_PAGES = 100
MIN_EPUB_BYTES = 20_000
MIN_COVER_BYTES = 20_000
MIN_COVERS = 2
MIN_THUMB_PX = 600
MIN_DESC_CHARS = 1_800
PRICE_MIN_CENTS = 299
PRICE_MAX_CENTS = 999

BANNED = [
    "moneyarchivelab", "머니아카이브랩", "꿀팁노트", "웹툴마켓", "해봄스튜디오", "haebom studio",
    "장평세", "9101-3262", "wewinjps@", "wewinjps", "서대구로", "위즈덤", "349-0206", "7000-1858",
]
PLACEHOLDERS = ["HYDRATION_REQUIRED", "PENDING_LOCAL_FETCH", "TODO", "$0.00"]

SECTION_RX = {
    "who": re.compile(r"who\s+it\s+is\s+for|이런\s*분께|누구에게|이런\s*분", re.I),
    "what": re.compile(r"what\s+you\s+get|이\s*책이\s*담은|무엇이\s*들었|구성", re.I),
    "contents": re.compile(r"contents|목차|차례", re.I),
    "faq": re.compile(r"\bFAQ\b|자주\s*묻는\s*질문", re.I),
}
AI_RX = re.compile(r"AI\s*기본법|AI\s+disclosure|AI-assisted|Generative\s+AI|생성형\s*AI|AI-generated", re.I)
AUDIO_CLAIM_RX = re.compile(r"audiobook|오디오북", re.I)
PD_RX = re.compile(r"Project\s+Gutenberg|퍼블릭\s*도메인|public\s+domain", re.I)


# ── 공통 ──────────────────────────────────────────────────────────────────────
def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def _save(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _abs(path):
    if not path:
        return ""
    return path if os.path.isabs(path) else os.path.join(WS, path)


def _strip_html(html):
    txt = re.sub(r"<[^>]+>", " ", str(html or ""))
    for a, b in (("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&"), ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " ")):
        txt = txt.replace(a, b)
    return re.sub(r"\s+", " ", txt).strip()


def profile_of(item: dict) -> str:
    """queue 항목의 게이트 프로파일. 명시값 우선, 없으면 id 접두사로 추론한다."""
    p = str((item or {}).get("gate_profile") or "").strip().lower()
    if p:
        return p
    i = str((item or {}).get("id") or "")
    if i.startswith("gb-") or i.startswith("hg-"):
        return "classics"
    return "ebook"


def _dims(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:                                        # noqa: BLE001
        return None


def _pdf_info(path):
    if not path or not os.path.isfile(path):
        return {"ok": False, "pages": 0, "chars": 0, "error": f"PDF 없음: {path}"}
    try:
        with open(path, "rb") as f:
            if f.read(4) != b"%PDF":
                return {"ok": False, "pages": 0, "chars": 0, "error": "PDF 매직바이트 아님"}
        try:
            from pypdf import PdfReader
            rd = PdfReader(path)
            pages = len(rd.pages)
            text = "\n".join((p.extract_text() or "") for p in rd.pages)
        except Exception:                                    # noqa: BLE001
            import pymupdf
            doc = pymupdf.open(path)
            pages = doc.page_count
            text = "\n".join(pg.get_text() for pg in doc)
            doc.close()
        return {"ok": True, "pages": pages, "chars": len(re.sub(r"\s+", "", text or "")), "error": ""}
    except Exception as e:                                   # noqa: BLE001
        return {"ok": False, "pages": 0, "chars": 0, "error": f"{type(e).__name__}: {e}"[:200]}


def _audio_evidence(item):
    """제목의 Audiobook/오디오북 약속을 뒷받침하는 실제 오디오 파일(ZIP)이 있는지."""
    for key in ("bundle_zip",):
        p = _abs(item.get(key) or "")
        if p and os.path.isfile(p) and os.path.getsize(p) > 1_000_000:
            return True, os.path.basename(p)
    for ep in (item.get("extra_files") or []):
        p = _abs(ep)
        if p and p.lower().endswith(".zip") and os.path.isfile(p) and os.path.getsize(p) > 1_000_000:
            return True, os.path.basename(p)
    if item.get("audio_included") is True:
        return True, "audio_included=true"
    return False, ""


# ── 문학 에디션 게이트 ────────────────────────────────────────────────────────
def check_classics_item(item: dict) -> dict:
    """고전 문학 에디션(퍼블릭 도메인 완역·해설 PDF+EPUB) 100점 게이트."""
    item = item or {}
    checks = []

    # ① PDF
    pdf = _abs(item.get("file") or "")
    pi = _pdf_info(pdf)
    ok_pdf = bool(pi["ok"]) and pi["pages"] >= MIN_PAGES and pi["chars"] >= 15_000
    checks.append({"id": "pdf", "weight": 20, "ok": ok_pdf,
                   "got": f"{pi.get('pages') or 0}쪽 · {pi.get('chars') or 0:,}자" if pi["ok"] else pi["error"],
                   "need": f"%PDF · {MIN_PAGES}쪽 이상 · 공백 제외 15,000자 이상"})

    # ② EPUB
    ep = item.get("epub") or next((e for e in (item.get("extra_files") or []) if str(e).lower().endswith(".epub")), "")
    ep_abs = _abs(ep)
    ok_ep = False
    note_ep = "EPUB 미지정"
    if ep_abs and os.path.isfile(ep_abs):
        with open(ep_abs, "rb") as f:
            magic = f.read(2)
        size = os.path.getsize(ep_abs)
        ok_ep = magic == b"PK" and size >= MIN_EPUB_BYTES
        note_ep = f"{os.path.basename(ep_abs)} {size // 1024}KB"
    checks.append({"id": "epub", "weight": 15, "ok": ok_ep, "got": note_ep,
                   "need": f"EPUB/ZIP · {MIN_EPUB_BYTES // 1000}KB 이상"})

    # ③ 표지·썸네일
    covers = [c for c in (item.get("cover_images") or []) if c]
    cover_ok = [c for c in covers if os.path.isfile(_abs(c)) and os.path.getsize(_abs(c)) > MIN_COVER_BYTES]
    ok_cov = len(cover_ok) >= MIN_COVERS
    thumb_abs = _abs(item.get("thumbnail_image") or "")
    ok_thumb, note_thumb = False, "썸네일 미지정"
    if thumb_abs and os.path.isfile(thumb_abs):
        dims = _dims(thumb_abs)
        if dims and dims[0] == dims[1] and dims[0] >= MIN_THUMB_PX and os.path.getsize(thumb_abs) < 5 * 1024 * 1024:
            ok_thumb, note_thumb = True, f"{dims[0]}×{dims[1]} · {os.path.getsize(thumb_abs) // 1024}KB"
        else:
            note_thumb = f"규격 미달 {dims} · {os.path.getsize(thumb_abs) // 1024}KB"
    checks.append({"id": "package", "weight": 10, "ok": bool(ok_cov and ok_thumb),
                   "got": f"표지·미리보기 {len(cover_ok)}장 · 썸네일 {note_thumb}",
                   "need": f"이미지 ≥{MIN_COVERS}장(각 20KB↑) · 정사각 썸네일 ≥{MIN_THUMB_PX}px <5MB"})

    # ④ 메타·가격
    price = int(item.get("price_cents") or 0)
    tags = [t for t in (item.get("tags") or []) if str(t).strip()]
    lang = str(item.get("lang") or "").strip().lower()
    ok_meta = (bool(item.get("title")) and bool(item.get("slug")) and PRICE_MIN_CENTS <= price <= PRICE_MAX_CENTS
               and str(item.get("currency") or "usd").lower() == "usd" and len(tags) >= 3
               and lang in ("en", "ko", "ja", "es", "fr", "de", "pt", "zh", "hi"))
    checks.append({"id": "meta", "weight": 10, "ok": bool(ok_meta),
                   "got": f"price={price}·{item.get('currency')} tags={len(tags)} lang={lang or '?'}",
                   "need": f"제목·슬러그·가격 {PRICE_MIN_CENTS}~{PRICE_MAX_CENTS}cents USD·태그≥3·단일 언어"})

    # ⑤ 판매 페이지
    html = str(item.get("description_html") or "")
    text = _strip_html(html)
    missing_sec = [k for k, rx in SECTION_RX.items() if not rx.search(text)]
    ok_list = len(text) >= MIN_DESC_CHARS and not missing_sec
    checks.append({"id": "listing", "weight": 15, "ok": bool(ok_list),
                   "got": f"{len(text):,}자 · 섹션 {'4/4' if not missing_sec else '누락:' + ','.join(missing_sec)}",
                   "need": f"≥{MIN_DESC_CHARS:,}자 · Who/What/Contents/FAQ(또는 한국어) 4섹션"})

    # ⑥ 위생(브랜드·개인정보·자리표시자·AI 고지)
    blob = json.dumps(item, ensure_ascii=False)
    low = blob.lower()
    hit_banned = sorted({b for b in BANNED if b.lower() in low})
    hit_ph = sorted({p for p in PLACEHOLDERS if p in blob})
    has_ai = bool(AI_RX.search(text)) or bool(AI_RX.search(blob))
    ok_hyg = not hit_banned and not hit_ph and has_ai
    checks.append({"id": "hygiene", "weight": 15, "ok": bool(ok_hyg),
                   "got": f"금지어 {hit_banned or 0} · 자리표시자 {hit_ph or 0} · AI고지 {'있음' if has_ai else '없음'}",
                   "need": "금지 브랜드·개인정보 0 · TODO/PENDING/$0.00 0 · 2026 AI 고지 존재"})

    # ⑦ 제목 정직성(오디오 약속)
    title = str(item.get("title") or "")
    claims_audio = bool(AUDIO_CLAIM_RX.search(title)) or bool(AUDIO_CLAIM_RX.search(text))
    aud_ok, aud_note = _audio_evidence(item)
    ok_truth = (not claims_audio) or aud_ok
    checks.append({"id": "truthful", "weight": 10, "ok": bool(ok_truth),
                   "got": ("오디오 약속 없음" if not claims_audio else f"오디오 약속 · 증거 {aud_note or '없음'}"),
                   "need": "제목이 Audiobook/오디오북을 약속하면 실제 오디오 ZIP 필요"})

    # ⑧ 권리 표기
    details = json.dumps(item.get("additional_details") or [], ensure_ascii=False)
    has_pd = bool(PD_RX.search(text)) or bool(PD_RX.search(details)) or bool(item.get("pd_source"))
    checks.append({"id": "rights", "weight": 5, "ok": has_pd,
                   "got": f"PD 출처 표기 {'있음' if has_pd else '없음'}",
                   "need": "Project Gutenberg 등 퍼블릭 도메인 출처 표기"})

    score = sum(c["weight"] for c in checks if c["ok"])
    missing = [c["id"] for c in checks if not c["ok"]]
    return {"ok": not missing, "profile": "classics", "score": score, "max_score": 100,
            "checks": checks, "missing": missing}


# ── ebook 프로파일(기존 ebook_gate 위임) ─────────────────────────────────────
def check_ebook_item(item: dict) -> dict:
    try:
        import ebook_gate as EG
    except Exception as e:                                   # noqa: BLE001
        return {"ok": False, "profile": "ebook", "score": 0, "missing": [f"ebook_gate import 실패: {e}"], "checks": []}
    r = EG.check_item(item)
    return {"ok": r.get("ok"), "profile": "ebook", "score": r.get("score", 0), "max_score": 100,
            "missing": r.get("missing") or [], "checks": (r.get("pdf", {}).get("checks") or []) +
            (r.get("listing", {}).get("checks") or [])}


def check_item(item: dict) -> dict:
    return check_classics_item(item) if profile_of(item) == "classics" else check_ebook_item(item)


# ── CLI ──────────────────────────────────────────────────────────────────────
def done_ids(log):
    out = {}
    for i in (log.get("items") or []):
        if i.get("ok") and not i.get("dry") and i.get("op") != "enhance" and i.get("id"):
            out.setdefault(str(i["id"]), i.get("product_id") or "")
    return out


def _summary_line(item, r):
    miss = ",".join(r.get("missing") or [])
    return f"  [{'PASS' if r.get('ok') else 'FAIL'}] {item.get('id')} ({r.get('profile')}) {r.get('score')}/100" + (f" — missing: {miss}" if miss else "")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Gumroad 게이트 프로파일(classics/ebook)")
    ap.add_argument("--queue", default=QUEUE)
    ap.add_argument("--log", default=LOG)
    ap.add_argument("--stage", default=os.path.join(DATA, "gumroad-stage.json"), help="gumroad_stage_assets.py 결과 JSON")
    ap.add_argument("--write", default="", help="결과 JSON 저장 경로")
    ap.add_argument("--audit", action="store_true", help="큐 전체를 프로파일별로 감사")
    ap.add_argument("--item", default="", help="큐 id 1건 검사")
    ap.add_argument("--select", action="store_true", help="스테이징된 미발행 후보 중 통과분 선별")
    ap.add_argument("--max", type=int, default=1)
    ap.add_argument("--github-output", action="store_true", help="$GITHUB_OUTPUT 에 eligible/eligible_ids 기록")
    a = ap.parse_args(argv)

    q = _load(a.queue, {"items": []})
    items = q.get("items") or []
    log = _load(a.log, {"items": []})

    if a.item:
        it = next((x for x in items if str(x.get("id")) == a.item), None)
        if it is None:
            print(json.dumps({"ok": False, "error": f"queue item not found: {a.item}"}, ensure_ascii=False))
            return 2
        r = check_item(it)
        r["id"] = it.get("id")
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if r["ok"] else 1

    if a.select:
        stage = _load(a.stage, {})
        staged = [str(x) for x in (stage.get("staged") or [])]
        done = done_ids(log)
        cands = [x for x in items if str(x.get("id")) in staged and str(x.get("id")) not in done]
        results, eligible = [], []
        for it in cands:
            r = check_item(it)
            rec = {"id": it.get("id"), "slug": it.get("slug"), "profile": r.get("profile"),
                   "ok": bool(r.get("ok")), "score": r.get("score"), "missing": r.get("missing") or []}
            results.append(rec)
            if r.get("ok") and len(eligible) < max(1, a.max):
                eligible.append(str(it.get("id")))
        out = {"version": VERSION, "at": _now(), "stage_count": len(staged), "candidates": len(cands),
               "eligible": eligible, "results": results}
        if a.write:
            _save(a.write, out)
        for it in cands:
            r = next(x for x in results if x["id"] == it.get("id"))
            print(_summary_line(it, r))
        print(f"[gate-profiles] candidates={len(cands)} eligible={len(eligible)} {eligible}")
        if a.github_output:
            gh = os.environ.get("GITHUB_OUTPUT")
            if gh:
                with open(gh, "a", encoding="utf-8") as f:
                    f.write(f"eligible={len(eligible)}\n")
                    f.write("eligible_ids=" + ",".join(eligible) + "\n")
        return 0

    # audit
    done = done_ids(log)
    rows = []
    for it in items:
        r = check_item(it)
        rows.append({"id": it.get("id"), "slug": it.get("slug"), "profile": r.get("profile"),
                     "done": str(it.get("id")) in done, "ok": bool(r.get("ok")),
                     "score": r.get("score"), "missing": r.get("missing") or []})
    out = {"version": VERSION, "at": _now(), "count": len(rows),
           "passed": sum(1 for x in rows if x["ok"]), "items": rows}
    if a.write:
        _save(a.write, out)
    for it, row in zip(items, rows):
        print(_summary_line(it, row) + ("  [발행완료]" if row["done"] else ""))
    print(f"[gate-profiles] total={len(rows)} passed={out['passed']}")
    return 0


def _now():
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


if __name__ == "__main__":
    raise SystemExit(main())
