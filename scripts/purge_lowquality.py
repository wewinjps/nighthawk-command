#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""저품질·비현실 상품 청소 — 공개 페이지·대기 카드에서 '팔릴 수 없는 것'을 지운다.

2026-12-13 대표 지시
  "특히 엉뚱한 주제로 현실성없는 내용의 무언가를 만들어 팔고있는거 다 골라내서 지워라."
  "온달맛집 아까 책 같은 아무도 해당없는 그런상품 찍어대고있어서 화가난다."
  → 불특정 다수 실제 구매자가 없거나, 우리 상품군 밖 주제이거나, 복붙 템플릿·껍데기인 것.

동작 순서
  ① 문구 정리(repair) — 공개 페이지에 남은 내부 운영 말투만 공개 문장으로 바꾼다.
     ("이번 회차" → "이번 실행", "그다음 회차" → "다음 단계", "발굴 각도" → "접근 방식")
     ※ 내용을 새로 쓰지 않는다. 말투만 바꾼다.
  ② 폐기(purge) — reality_gate 가 block 판정한 페이지를 지우고 대장·사이트맵·피드에서 뺀다.
     · 껍데기(본문 450자 미만) · 제목/본문 불일치 · 온라인 주제에 매장 영업 복붙 ·
       우리 상품군 밖 상품 기획 · 구매자/수요/전환 경로 없음 · 과장/보증 · 깨진 문자
  ③ 카드 정리 — 대기열(pending-publish.json)의 같은 결함 카드를 '폐기'로 바꾼다(본문 보존).
  ④ 기록 — data/purge-lowquality.json 에 제목·사유·조치·시각을 남긴다(보고용 증빙).

사용
    python3 scripts/purge_lowquality.py --dry-run    # 무엇이 지워질지 먼저 본다
    python3 scripts/purge_lowquality.py --apply      # 실제 삭제·대장 정리·색인 재생성
    python3 scripts/purge_lowquality.py --report     # 지금 상태 요약
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
sys.path.insert(0, HERE)

import reality_gate as RG  # noqa: E402
import security_gate as SG  # noqa: E402

KST = timezone(timedelta(hours=9))
REG = os.path.join(DATA, "live-published.json")
PEND = os.path.join(DATA, "pending-publish.json")
OUT = os.path.join(DATA, "purge-lowquality.json")
PAGE_DIRS = ("guides", "deals", "live-tools")
KEEP_PAGES = {"index.html", "deals.html", "pop-catalog.html", "404.html"}
TERMINAL = {"종결", "폐기", "완료", "접수완료", "게시완료"}

# ① 말투 정리 — 의미는 그대로, 내부 운영 표현만 공개 문장으로
REPAIRS = [
    (r"이번\s*항목의\s*첫\s*수", "첫 실행"),
    (r"그다음\s*회차로", "다음 단계로"),
    (r"다음\s*회차로\s*넘길\s*것", "다음 단계로 넘길 것"),
    (r"다음\s*회차", "다음 단계"),
    (r"이번\s*회차\s*발굴", "이번에 확인할 곳"),
    (r"이번\s*회차", "이번 실행"),
    (r"발굴\s*각도", "접근 방식"),
    (r"대표\s*지시", "운영 기준"),
]


def _now() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def _page_text(path: str) -> tuple[str, str]:
    with open(path, encoding="utf-8") as f:
        return RG.html_text(f.read())


def scan_pages(simulate_repair: bool = False) -> list[dict]:
    """공개 페이지 검사. simulate_repair=True 면 문구 정리 후 상태를 미리 계산한다."""
    rows = []
    for sub in PAGE_DIRS:
        d = os.path.join(ROOT, sub)
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if not name.endswith(".html") or name in KEEP_PAGES:
                continue
            p = os.path.join(d, name)
            try:
                title, body = _page_text(p)
            except Exception as exc:                       # noqa: BLE001
                rows.append({"where": f"{sub}/{name}", "title": "", "level": "block",
                             "findings": [{"severity": "block", "code": "unreadable", "why": str(exc)[:80]}]})
                continue
            if simulate_repair:
                for rx, rep in REPAIRS:
                    title = re.sub(rx, rep, title)
                    body = re.sub(rx, rep, body)
            r = RG.check_text(title, body, page=(sub != "pop-templates"))
            rows.append({"where": f"{sub}/{name}", "title": title[:100], **r})
    return rows


def repair_pages(dry: bool) -> list[str]:
    """내부 말투만 공개 문장으로 바꾼다(내용 변경 없음)."""
    changed = []
    for sub in PAGE_DIRS:
        d = os.path.join(ROOT, sub)
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if not name.endswith(".html") or name in KEEP_PAGES:
                continue
            p = os.path.join(d, name)
            try:
                with open(p, encoding="utf-8") as f:
                    raw = f.read()
            except Exception:                              # noqa: BLE001
                continue
            new = raw
            for rx, rep in REPAIRS:
                new = re.sub(rx, rep, new)
            if new != raw:
                changed.append(f"{sub}/{name}")
                if not dry:
                    with open(p, "w", encoding="utf-8") as f:
                        f.write(new)
    return changed


def purge_pages(paths: list[str], dry: bool) -> int:
    n = 0
    for rel in paths:
        p = os.path.join(ROOT, rel)
        if os.path.isfile(p):
            if not dry:
                os.remove(p)
            n += 1
    return n


def prune_registry(paths: list[str], dry: bool) -> int:
    want = set(paths)
    try:
        with open(REG, encoding="utf-8") as f:
            reg = json.load(f)
    except Exception:                                      # noqa: BLE001
        return 0
    items = reg.get("items") or []
    keep = [x for x in items if x.get("path") not in want]
    n = len(items) - len(keep)
    if n and not dry:
        reg["items"] = keep
        reg["count"] = len(keep)
        with open(REG, "w", encoding="utf-8") as f:
            json.dump(reg, f, ensure_ascii=False, indent=1)
            f.write("\n")
    return n


def rebuild_indexes(dry: bool) -> dict:
    if dry:
        return {"skipped": "dry-run"}
    out = {}
    try:
        import factory_engines as FE
        with open(REG, encoding="utf-8") as f:
            reg = json.load(f)
        out["feeds"] = FE.build_feeds(reg, ROOT)
        keep = [x for x in (reg.get("items") or []) if x.get("url")]
        pages = "\n".join(f"  <url><loc>{x['url']}</loc><lastmod>{(x.get('at') or '')[:10]}</lastmod></url>"
                          for x in keep)
        with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                    f"{pages}\n</urlset>\n")
        out["sitemap"] = len(keep)
    except Exception as exc:                               # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"[:160]
    return out


def purge_cards(dry: bool) -> list[dict]:
    """대기열 카드 중 같은 결함은 '폐기'로 — 본문은 지우지 않고 상태만 남긴다."""
    try:
        with open(PEND, encoding="utf-8") as f:
            pend = json.load(f)
    except Exception:                                      # noqa: BLE001
        return []
    rows = []
    for it in pend.get("items") or []:
        if not isinstance(it, dict) or str(it.get("status") or "") in TERMINAL:
            continue
        r = RG.check(it)
        if r["ok"]:
            continue
        codes = [f["code"] for f in r["findings"] if f["severity"] == "block"]
        rows.append({"id": it.get("id"), "title": str(it.get("title") or "")[:100],
                     "codes": codes, "status_before": it.get("status")})
        if not dry:
            it["status"] = "폐기"
            it["reality_blocked"] = codes
    if rows and not dry:
        tmp = PEND + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(pend, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, PEND)
    return rows


def save_report(dry: bool, repaired: list[str], purged: list[dict], cards: list[dict], idx: dict) -> None:
    if dry:
        return
    hist = []
    try:
        with open(OUT, encoding="utf-8") as f:
            hist = (json.load(f) or {}).get("history") or []
    except Exception:                                      # noqa: BLE001
        hist = []
    hist.insert(0, {"at": _now(), "repaired": repaired, "purged": purged, "cards": cards, "index": idx})
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "updated_at": _now(),
                   "rule": "reality_gate block = 공개 페이지 삭제 + 대기 카드 폐기 · 내부 말투는 공개 문장으로 정리",
                   "history": hist[:10]}, f, ensure_ascii=False, indent=1)
        f.write("\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="저품질·비현실 상품 청소")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    dry = not a.apply

    if a.report:
        rows = scan_pages()
        bad = [r for r in rows if r["level"] == "block"]
        print(f"공개 페이지 {len(rows)}개 · 폐기 대상 {len(bad)}개")
        for r in bad:
            print(f"  ✕ [{','.join(f['code'] for f in r['findings'] if f['severity'] == 'block')}] {r['where']} — {r['title'][:60]}")
        return 0

    repaired = repair_pages(dry)
    rows = scan_pages(simulate_repair=True)
    bad = [r for r in rows if r["level"] == "block"]
    purged = [{"where": r["where"], "title": r["title"],
               "codes": [f["code"] for f in r["findings"] if f["severity"] == "block"],
               "why": [f["why"] for f in r["findings"] if f["severity"] == "block"][:2]} for r in bad]
    n_files = purge_pages([p["where"] for p in purged], dry)
    n_reg = prune_registry([p["where"] for p in purged], dry)
    cards = purge_cards(dry)
    idx = rebuild_indexes(dry)
    save_report(dry, repaired, purged, cards, idx)

    tag = "[미리보기] " if dry else ""
    print(f"{tag}저품질·비현실 청소 — {_now()}")
    print(f"  문구 정리 {len(repaired)}건: {', '.join(repaired[:8])}")
    print(f"  페이지 삭제 {n_files}건 · 대장 정리 {n_reg}건 · 대기 카드 폐기 {len(cards)}건")
    for p in purged:
        print(f"   ✕ [{','.join(p['codes'])}] {p['where']} — {p['title'][:60]}")
    for c in cards:
        print(f"   ✕ [{','.join(c['codes'])}] 카드 {c['id']} — {c['title'][:60]}")
    print(f"  색인 재생성: {idx}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
