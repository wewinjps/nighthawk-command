#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""개인 생활 상업화 청소 — 이미 만들어져 쌓인 큐·발행물·페이지에서 개인 관련 상업 콘텐츠를 지운다.

2026-12-13 대표 지시
  "내 개인적 생활과 관련된 내용은 상업화에 쓰이면 안 된다. 막고 만들어져 유통된 것도 다 없애라.
   내 앱들 말고 전자책이나 그 외 뿌려 놓은 것들."

무엇을 지우나
  · data/*.json 안의 항목 중 제목·본문·태그에 개인 생활 키워드가 있는 것(큐·대장·리포트 포함)
  · guides/ · deals/ · live-tools/ 에 발행된 HTML 중 같은 키워드가 있는 페이지(앱 화면은 건드리지 않는다)
  · 지운 페이지의 대장 기록 · sitemap · 피드

남기는 것
  · 대표의 앱 자체(마트 POP 스튜디오 · 선행 · 지금 우리 등)와 그 운영 화면
  · 공모전·제출 서류의 실명(플랫폼이 요구하는 제출물) — 단, 상업 배포물에서는 지운다.

사용
    python3 scripts/purge_personal.py            # 실행(지운 것 목록 출력)
    python3 scripts/purge_personal.py --dry-run  # 무엇이 지워질지 미리 보기
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import security_gate as SG  # noqa: E402

KST = timezone(timedelta(hours=9))
DATA = os.path.join(ROOT, "data")
APP_PAGES_EXEMPT = ("index.html", "pop-catalog.html", "deals.html", "404.html")
# 기록·텔레메트리 파일은 지우지 않는다(대표의 앱 화면·로그 — 상업 배포물이 아니다).
SKIP_FILES = {"runs-status.json", "blogger-send.json", "engine-log.json", "engine-stats.json",
              "engine-health.json", "engine-tuning.json", "platform-guard.json"}


def _txt(obj) -> str:
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        return " ".join(_txt(v) for v in obj.values())
    if isinstance(obj, list):
        return " ".join(_txt(v) for v in obj)
    return ""


def _scope_of(obj) -> str:
    """공모전·제출 서류는 실명이 필요한 제출물(submission) — 그 밖은 상업 배포물(commercial)."""
    if not isinstance(obj, dict):
        return "commercial"
    tag = " ".join(str(obj.get(k) or "") for k in ("category", "kind", "track", "type"))
    text = _txt(obj)[:4000]
    if ("contest" in tag.lower() or "공모전" in tag or "출품" in tag or "제출" in text[:1200]):
        return "submission"
    return "commercial"


def _personal(obj, scope=None) -> bool:
    return bool(SG.personal(_txt(obj), scope or _scope_of(obj)))


def _clean_json(path: str, dry: bool) -> tuple[int, list[str]]:
    """JSON 하나에서 개인 생활 항목을 재귀적으로 제거한다. (지운 수, 지운 제목)"""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:                                      # noqa: BLE001
        return 0, []
    removed: list[str] = []

    def prune(node, key=None):
        if isinstance(node, list):
            keep = []
            for it in node:
                if isinstance(it, (dict, list)) and _personal(it):
                    lab = ""
                    if isinstance(it, dict):
                        lab = it.get("title") or it.get("id") or it.get("domain") or it.get("angle") or ""
                    removed.append(str(lab or "항목")[:80])
                    continue
                keep.append(prune(it))
            return keep
        if isinstance(node, dict):
            if key not in ("ip_policy", "legal", "notice") and _personal(node) and (
                    node.get("title") or node.get("body") or node.get("kind")):
                removed.append(str(node.get("title") or node.get("id") or "항목")[:80])
                return None
            out = {}
            for k, v in node.items():
                nv = prune(v, k)
                if nv is not None:
                    out[k] = nv
            return out
        return node

    new = prune(data)
    if removed and not dry:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(new, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    return len(removed), removed


def _clean_pages(dry: bool) -> tuple[int, list[str]]:
    gone: list[str] = []
    for sub in ("guides", "deals", "live-tools"):
        d = os.path.join(ROOT, sub)
        if not os.path.isdir(d):
            continue
        for name in os.listdir(d):
            if not name.endswith(".html") or name in APP_PAGES_EXEMPT:
                continue
            p = os.path.join(d, name)
            try:
                with open(p, encoding="utf-8") as f:
                    t = f.read()
            except Exception:                              # noqa: BLE001
                continue
            if SG.personal(t):
                if not dry:
                    os.remove(p)
                gone.append(f"{sub}/{name}")
    return len(gone), gone


def _prune_registry(gone_paths: list[str], dry: bool) -> int:
    p = os.path.join(DATA, "live-published.json")
    try:
        with open(p, encoding="utf-8") as f:
            reg = json.load(f)
    except Exception:                                      # noqa: BLE001
        return 0
    before = len(reg.get("items") or [])
    keep = [x for x in (reg.get("items") or []) if x.get("path") not in set(gone_paths)]
    n = before - len(keep)
    if n and not dry:
        reg["items"] = keep
        reg["count"] = len(keep)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(reg, f, ensure_ascii=False, indent=1)
            f.write("\n")
    return n


def _rebuild_indexes(dry: bool) -> dict:
    """지운 페이지가 sitemap·피드에 남지 않게 다시 만든다."""
    if dry:
        return {"skipped": "dry-run"}
    out = {}
    try:
        import factory_engines as FE
        reg_path = os.path.join(DATA, "live-published.json")
        with open(reg_path, encoding="utf-8") as f:
            reg = json.load(f)
        keep = [x for x in (reg.get("items") or []) if x.get("url")]
        pages = "\n".join(f"  <url><loc>{x['url']}</loc><lastmod>{(x.get('at') or '')[:10]}</lastmod></url>"
                          for x in keep)
        with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                    f"{pages}\n</urlset>\n")
        out["sitemap"] = len(keep)
        out["feeds"] = FE.build_feeds(reg, ROOT)
    except Exception as exc:                               # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"[:160]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="개인 생활 상업화 청소")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    dry = a.dry_run
    total_items = 0
    report: list[str] = []
    for name in sorted(os.listdir(DATA)):
        if not name.endswith(".json") or name in SKIP_FILES:
            continue
        path = os.path.join(DATA, name)
        n, removed = _clean_json(path, dry)
        if n:
            total_items += n
            report.append(f"  data/{name}: {n}건")
            for t in removed[:3]:
                report.append(f"     - {t}")
    for sub in ("shards", "daily-reports"):
        d = os.path.join(DATA, sub)
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if not name.endswith(".json") or name in SKIP_FILES:
                continue
            n, removed = _clean_json(os.path.join(d, name), dry)
            if n:
                total_items += n
                report.append(f"  data/{sub}/{name}: {n}건")
                for t in removed[:3]:
                    report.append(f"     - {t}")
    n_pages, pages = _clean_pages(dry)
    n_reg = _prune_registry(pages, dry)
    idx = _rebuild_indexes(dry)
    print(f"{'[미리보기] ' if dry else ''}개인 생활 상업화 청소 — {datetime.now(KST).strftime('%Y-%m-%d %H:%M')}")
    print(f"  데이터 항목 {total_items}건 · 발행 페이지 {n_pages}건 · 대장 {n_reg}건 정리")
    for line in report:
        print(line)
    for p in pages:
        print(f"  삭제: {p}")
    print(f"  색인 재생성: {idx}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
