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
from datetime import datetime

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
    r'<meta (?P<attr>name|property)="(?P<key>(?:og|twitter|article):[a-z:_]+)"[^>]*>\n?'
    r'|<meta name="(?P<key2>keywords|author|rating)"[^>]*>\n?'
    r'|<link rel="alternate" hreflang="(?P<key3>[a-zA-Z\-]+)"[^>]*>\n?', re.S)


def _dedupe_head(page: str) -> str:
    """같은 og/twitter/article/keywords/hreflang 이 여러 번 들어간 페이지에서 **앞의 것만** 남긴다."""
    seen: set[str] = set()

    def _sub(m: re.Match) -> str:
        key = m.group("key") or m.group("key2") or ("hreflang:" + (m.group("key3") or ""))
        if key in seen:
            return ""
        seen.add(key)
        return m.group(0)

    return HEAD_TOKEN.sub(_sub, page)


SEO_GRAPH = re.compile(r'<script type="application/ld\+json">\s*\{"@context":"https://schema.org","@graph":.*?</script>\n?', re.S)


def _strip_seo_graph(page: str) -> str:
    """이 파일이 넣은 구조화 데이터(@graph)만 걷어낸다 — 다시 넣을 때 두 벌이 되지 않게.

    페이지 고유의 JSON-LD(WebApplication · Article)는 건드리지 않는다.
    """
    return SEO_GRAPH.sub("", page)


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
    """페이지 하나를 글로벌 머리말로 맞춘다. (머리말을 **통째로 다시 만든다** — 중복 0건·반복 실행 안전)

    순서: ① 우리가 넣은 구조화 데이터(@graph) 제거 → ② 옛 og/twitter/keywords/hreflang 줄 제거
          → ③ 같은 자리에 새 머리말 삽입 → ④ robots·언어 안내 보강.
    발행일은 페이지에 적힌 값을 쓰므로 몇 번을 돌려도 같은 결과가 나온다.
    """
    title, desc = _title(page), _meta(page, "description")
    canonical = _canonical(page) or f"{SEO.SITE}/{os.path.relpath(path, ROOT).replace(os.sep, '/')}"
    kind = _kind_for(path, "guide")
    slug = _slug_for(path)
    tool = _tool_info(slug) if kind == "tool" else {}
    m = (re.search(r'property="article:published_time" content="([^"]+)"', page)
         or re.search(r'"datePublished":"([^"]+)"', page))
    if m:
        published = m.group(1)
    else:                                       # 처음 다는 페이지는 파일 날짜로 고정(반복 실행해도 안 바뀜)
        published = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%dT%H:%M:%S+09:00")
    seo = SEO.head_block(title=title or "MoneyArchiveLab", desc=desc or "", canonical=canonical,
                         kind=kind, slug=slug, kw=tool.get("kw") or title,
                         tags=([tool.get("tag", "")] if tool else []),
                         faq=tool.get("faq"), published=published,
                         en_url=SEO.EN_HUB if kind == "hub" else "")
    new = _strip_seo_graph(page)
    new = re.sub(r"&amp;(#x?[0-9a-fA-F]+;)", r"&\1", new)     # 이중 이스케이프 교정
    lines = new.splitlines(keepends=True)
    keep, insert_at = [], None
    for line in lines:
        if HEAD_TOKEN.search(line):
            if insert_at is None:
                insert_at = len(keep)
            continue
        keep.append(line)
    if insert_at is None:
        insert_at = next((i for i, ln in enumerate(keep) if "</head>" in ln), len(keep))
    new = "".join(keep[:insert_at]) + seo + "\n" + "".join(keep[insert_at:])
    # robots 에 큰 이미지 미리보기 허용
    new = new.replace('<meta name="robots" content="index,follow">',
                      '<meta name="robots" content="index,follow,max-image-preview:large">', 1)
    # 방문자 언어 안내(한국어 페이지에만 · 이미 있으면 건너뜀)
    if 'id="langNotice"' not in new and '<html lang="ko"' in new and "<body>" in new:
        new = new.replace("<body>", "<body>\n" + SEO.lang_notice_html(), 1)
    return new, new != page


def main() -> int:
    ap = argparse.ArgumentParser(description="기존 HTML 글로벌 머리말 백필")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    files: list[tuple[str, str]] = []
    for pattern, kind in TARGETS:
        for f in sorted(glob.glob(os.path.join(ROOT, pattern))):
            files.append((f, kind))
    # pop-catalog.html · deals.html · en/index.html 은 생성기(live_publish · build_deals · seo_global)가
    # 이미 같은 머리말을 넣는다 — 여기서 건드리면 생성기와 어긋나 '최신 아님' 검사가 깨진다.
    for extra in ("pop-catalog.html",):
        p = os.path.join(ROOT, extra)
        files.append((p, "catalog"))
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
