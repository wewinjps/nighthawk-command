#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공개 페이지 재생성 — 손으로 만든 옛 문구가 남은 페이지를 최신 템플릿으로 다시 쓴다.

왜 필요했나 (2026-12-14)
  템플릿(브랜드·안내문·바닥글)을 고쳐도 **이미 만들어진 페이지**에는 옛 문구가 남는다.
  ("나이트호크", "가동 현황판", "회차마다 자동 발행" …)
  그래서 웹툴·POP 틀·POP 카탈로그·딜·영문 페이지를 코드로 다시 만든다.
  다시 만든 뒤 consumer_policy 게이트로 한 번 더 검사하고, 실패하면 알려 준다.

사용
    python3 scripts/rebuild_public.py            # 재생성 + 검사
    python3 scripts/rebuild_public.py --check    # 검사만
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import live_publish as L
import seo_global as SEO
import consumer_policy as CP

TARGETS = (
    ("live-tools", "tool"),
    ("deal+en", "deal"),
)


def rebuild_tools() -> int:
    n = 0
    for tool in L.TOOL_BANK:
        path = os.path.join(ROOT, "live-tools", f"{tool['slug']}.html")
        if not os.path.isfile(path):
            continue
        page = L._inject_tool_js(L._tool_page(tool, L._related_tools(tool, 3)), tool)
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)
        n += 1
    return n


def rebuild_pops() -> int:
    q = L._load(L.POP_QUEUE, {}) or {}
    items = q.get("items") or []
    by_slug = {L._pop_slug(p): p for p in items}
    n = 0
    d = os.path.join(ROOT, "pop-templates")
    if not os.path.isdir(d):
        return 0
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".html"):
            continue
        p = by_slug.get(fn[:-5])
        if not p:
            continue
        page = L._pop_page(p)
        with open(os.path.join(d, fn), "w", encoding="utf-8") as f:
            f.write(page)
        n += 1
    if items:
        cat = L._catalog_page(items, L._iso())
        with open(os.path.join(ROOT, "pop-catalog.html"), "w", encoding="utf-8") as f:
            f.write(cat)
    return n


def rebuild_hubs() -> dict:
    q = L._load(L.POP_QUEUE, {}) or {}
    items = q.get("items") or []
    reg = L.load_registry()
    published = {x.get("path") for x in (reg.get("items") or [])}
    tools_done = [t for t in L.TOOL_BANK if f"live-tools/{t['slug']}.html" in published]
    if not tools_done:
        tools_done = [t for t in L.TOOL_BANK
                      if os.path.isfile(os.path.join(ROOT, "live-tools", f"{t['slug']}.html"))]
    guides_done = [{"slug": x.get("path", "").split("/")[-1].replace(".html", ""),
                    "title": x.get("title"), "at": x.get("at")}
                   for x in (reg.get("items") or []) if x.get("type") == "guide"]
    guides_done = sorted(guides_done, key=lambda g: str(g.get("at") or ""), reverse=True)
    hub = L._hub_page(reg, tools_done, guides_done, len(items))
    with open(os.path.join(ROOT, "live-tools", "index.html"), "w", encoding="utf-8") as f:
        f.write(hub)
    en = SEO.en_hub_html(L.TOOL_BANK, guides_count=len(guides_done), pops_count=len(items),
                         updated=L._iso()[:10])
    os.makedirs(os.path.join(ROOT, "en"), exist_ok=True)
    with open(os.path.join(ROOT, "en", "index.html"), "w", encoding="utf-8") as f:
        f.write(en)
    return {"tools": len(tools_done), "guides": len(guides_done), "pops": len(items)}


def scan() -> dict:
    out = {}
    for d in ("guides", "live-tools", "deals", "pop-templates", "shop", "en"):
        base = os.path.join(ROOT, d)
        if not os.path.isdir(base):
            continue
        bad = []
        for fn in sorted(os.listdir(base)):
            if not fn.endswith(".html"):
                continue
            r = CP.scan_file(os.path.join(base, fn))
            if not r["ok"]:
                bad.append({"file": f"{d}/{fn}", "why": r["why"]})
        out[d] = {"files": len([f for f in os.listdir(base) if f.endswith(".html")]), "bad": bad}
    roots = [f for f in ("shop.html", "deals.html", "pop-catalog.html", "privacy.html", "faith.html")
             if os.path.isfile(os.path.join(ROOT, f))]
    root_bad = []
    for f in roots:
        r = CP.scan_file(os.path.join(ROOT, f))
        if not r["ok"]:
            root_bad.append({"file": f, "why": r["why"]})
    out["root"] = {"files": len(roots), "bad": root_bad}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    res = {}
    if not a.check:
        res["tools"] = rebuild_tools()
        res["pops"] = rebuild_pops()
        res["hubs"] = rebuild_hubs()
        try:
            import build_deals as BD
            BD.main()
            res["deals"] = "rebuilt"
        except SystemExit:
            res["deals"] = "rebuilt"
        except Exception as exc:                        # noqa: BLE001
            res["deals"] = f"실패 {type(exc).__name__}: {exc}"
    res["scan"] = scan()
    print(json.dumps(res, ensure_ascii=False, indent=1))
    bad = sum(len(v["bad"]) for v in res["scan"].values())
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
