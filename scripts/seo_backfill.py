#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""기존 발행 HTML 에 글로벌 머리말을 한 번에 채워 넣는다(백필 · 회차마다 쓸 수 있음).

왜 필요한가 (2026-12-13 대표 지시)
  "유튜브, 그외 전부 전세계인이 내꺼 잘 볼수있는 자체설계"
  새로 생성되는 페이지는 live_publish 가 seo_global 을 불러 넣지만, **이미 배포된 페이지**는
  옛 머리말(OG 4줄)을 달고 있다. 이 파일이 그 페이지들을 같은 기준으로 맞춘다.

무엇을 하나(페이지마다 · 같은 디렉터리는 건너뜀)
  · 옛 OG 블록을 seo_global.head_block 결과로 교체(또는 없으면 삽입)
  · keywords · Twitter Card · schema.org JSON-LD · hreflang(ko/x-default) · robots(max-image-preview)
  · 방문자 언어 안내 한 줄(한국어가 아닌 브라우저 → English hub)
  · og:image 는 사이트 아이콘(512) 고정 — 새 이미지를 만들지 않는다.

사용
    python3 scripts/seo_backfill.py --check     # 몇 개가 빠졌는지
    python3 scripts/seo_backfill.py             # 실제 반영
"""
from __future__ import annotations

import argparse
import glob
import html as H
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import seo_global as SEO  # noqa: E402

TARGETS = (("guides/*.html", "guide"), ("deals/*.html", "deals"), ("live-tools/*.html", "tool"),
           ("pop-templates/*.html", "pop"))


def _meta(page: str, name: str, attr: str = "name") -> str:
    m = re.search(rf'<meta {attr}="{re.escape(name)}" content="([^"]*)"', page)
    return H.unescape(m.group(1)) if m else ""        # 페이지 값은 이미 이스케이프돼 있다 — 두 번 이스케이프 금지


def _title(page: str) -> str:
    m = re.search(r"<title>(.*?)</title>", page, re.S)
    return H.unescape(m.group(1).strip()) if m else ""


def _canonical(page: str) -> str:
    m = re.search(r'<link rel="canonical" href="([^"]*)"', page)
    return m.group(1) if m else ""


def _kind_for(path: str, default: str) -> str:
    rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
    if rel.startswith("deals/"):
        return "deals"
    if rel.startswith("live-tools/"):
        return "hub" if rel.endswith("index.html") else "tool"
    if rel.startswith("guides/"):
        return "guide"
    if rel.startswith("pop-templates/"):
        return "pop"
    return default


def _slug_for(path: str) -> str:
    return os.path.basename(path).replace(".html", "")


HEAD_TOKEN = re.compile(
    r'<meta property="og:(?P<og>[a-z:_]+)"[^>]*>'
    r'|<meta name="twitter:(?P<tw>[a-z:_]+)"[^>]*>'
    r'|<meta name="keywords"[^>]*>'
    r'|<link rel="alternate" hreflang="(?P<hl>[a-zA-Z\-]+)"[^>]*>', re.S)


def _dedupe_head(page: str) -> str:
    """같은 og/twitter/hreflang/keywords 가 두 번 들어간 페이지에서 **앞의 것만** 남긴다.

    (이전 백필이 옛 OG 줄을 남겨 중복이 생긴 경우의 대증 — 머리말은 페이지당 한 번).
    """
    seen: set[str] = set()

    def _sub(m: re.Match) -> str:
        key = "og:" + (m.group("og") or "") if m.group("og") else \
              ("tw:" + m.group("tw") if m.group("tw") else
               ("kw" if "keywords" in m.group(0) else "hl:" + (m.group("hl") or "")))
        if key in seen:
            return ""
        seen.add(key)
        return m.group(0)

    return HEAD_TOKEN.sub(_sub, page)


def _tool_info(slug: str) -> dict:
    """live-tools 페이지면 TOOL_BANK 의 kw·태그·FAQ 를 그대로 쓴다(FAQ 리치 결과)."""
    try:
        import live_publish as LP
        for t in LP.TOOL_BANK:
            if t.get("slug") == slug:
                return t
    except Exception:                                     # noqa: BLE001
        pass
    return {}


def backfill(page: str, path: str) -> tuple[str, bool]:
    """페이지 하나를 글로벌 머리말로 맞춘다. (새 페이지, 바뀌었는지)"""
    title, desc = _title(page), _meta(page, "description")
    canonical = _canonical(page) or f"{SEO.SITE}/{os.path.relpath(path, ROOT).replace(os.sep, '/')}"
    kind = _kind_for(path, "guide")
    slug = _slug_for(path)
    tool = _tool_info(slug) if kind == "tool" else {}
    seo = SEO.head_block(title=title or "MoneyArchiveLab", desc=desc or "", canonical=canonical,
                         kind=kind, slug=slug, kw=tool.get("kw") or title,
                         tags=([tool.get("tag", "")] if tool else []),
                         faq=tool.get("faq"),
                         en_url=SEO.EN_HUB if kind == "hub" else "")
    new = page
    # 0) 이전 백필이 남긴 이중 이스케이프(&amp;#x27;)를 바로잡는다.
    if "&amp;#" in new:
        new = re.sub(r"&amp;(#x?[0-9a-fA-F]+;)", r"&\1", new)
        changed = True
    else:
        changed = False
    # 1) 이미 새 머리말이면 중복만 정리한다. (계산기 페이지는 FAQ 구조화 데이터까지 있어야 완료)
    complete = ('property="og:site_name"' in new and 'name="keywords"' in new and "hreflang" in new
                and not (tool.get("faq") and "FAQPage" not in new))
    if complete:
        deduped = _dedupe_head(new)
        if deduped != new:
            new = deduped
            changed = True
    else:
        # 옛 머리말(og/twitter/keywords/hreflang)을 **線 단위**로 걷어내고 → 같은 자리에 새 머리말을 넣는다.
        #  (lazy 정규식으로 og:type 한 줄만 자우면 옛 og:title 이 남아 중복된다.)
        lines = new.splitlines(keepends=True)
        keep, insert_at, blocked = [], None, False
        for line in lines:
            if HEAD_TOKEN.search(line):
                if insert_at is None:
                    insert_at = len(keep)
                    blocked = True
                continue
            keep.append(line)
        if insert_at is None:
            insert_at = next((i for i, ln in enumerate(keep) if "</head>" in ln), len(keep))
        new = "".join(keep[:insert_at]) + seo + "\n" + "".join(keep[insert_at:])
        changed = True
        _ = blocked
    # 2) robots 에 큰 이미지 미리보기 허용
    new = new.replace('<meta name="robots" content="index,follow">',
                      '<meta name="robots" content="index,follow,max-image-preview:large">', 1)
    # 3) 방문자 언어 안내(한국어 페이지에만 · 이미 있으면 건너뜀)
    if 'id="langNotice"' not in new and '<html lang="ko"' in new and "<body>" in new:
        new = new.replace("<body>", "<body>\n" + SEO.lang_notice_html(), 1)
        changed = True
    return new, changed


def main() -> int:
    ap = argparse.ArgumentParser(description="기존 HTML 글로벌 머리말 백필")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    files: list[tuple[str, str]] = []
    for pattern, kind in TARGETS:
        for f in sorted(glob.glob(os.path.join(ROOT, pattern))):
            files.append((f, kind))
    files.append((os.path.join(ROOT, "pop-catalog.html"), "catalog"))
    files.append((os.path.join(ROOT, "deals.html"), "deals"))
    files.append((os.path.join(ROOT, "en", "index.html"), "hub"))
    missing, fixed = [], 0
    for path, _kind in files:
        if not os.path.exists(path):
            continue
        page = open(path, encoding="utf-8").read()
        before = SEO.audit(page)
        new, changed = backfill(page, path)
        after = SEO.audit(new)
        if not after["ok"]:
            missing.append((os.path.relpath(path, ROOT), after["missing"]))
        if changed and not a.check:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            fixed += 1
        elif changed and a.check:
            fixed += 1
    print(f"[seo] 대상 {len(files)}개 · {'미반영' if a.check else '수정'} {fixed}개 · 여전히 빠진 항목 {len(missing)}개")
    for path, miss in missing[:10]:
        print("  -", path, miss)
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
