#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""상품 표지 생성 — 글자만으로 만드는 깔끔한 표지(배지·설명 남발 금지).

대표 지적(2026-12-14): "책내용 표지판에 불필요한 내용들이 엄청많은듯"
  → 표지에는 ① 상품명 ② 한 줄 약속 ③ 구성 한 줄 ④ 가격 만 둔다.
     썸네일에서 읽히는 순서는 제목 → 약속 → 가격이다.

만드는 곳: assets/covers/{slug}.jpg (900×900, 장당 60~120KB)
쓰는 곳:   shop.html 카드, shop/{slug}.html 상단·og:image

    python3 scripts/make_covers.py            # 없는 표지만 만든다
    python3 scripts/make_covers.py --force    # 전부 다시
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "assets", "covers")

THEMES = {
    "money": ("#0f3d31", "#f7f3e8", "#d8b25a"),
    "work": ("#1b2b4b", "#f2f5fb", "#8fb6ff"),
    "daily": ("#3a2a3f", "#faf3f7", "#e8a6c4"),
    "ai": ("#12232e", "#eef7fb", "#6fd3e8"),
    "classic": ("#2c2416", "#f6efe0", "#c9a45c"),
}

GROUP_OF = {
    "ct-support": "money", "ct-checklist": "money", "ct-loan-half": "money", "ct-pension": "money",
    "ct-silson": "money", "ct-cheongyak": "money", "gb-debt-payoff": "money", "gb-stock-tracker": "money",
    "ct-stock-tech": "money", "gb-dividend-etf": "money",
    "gb-solopreneur": "work", "ct-freelancer-os": "work", "gb-freelancer-bundle": "work",
    "gb-side-hustle": "work", "ct-ai-hustle": "work", "gb-ai-workflow": "work",
    "gb-budget-tracker": "daily", "gb-notion-os": "daily", "ct-lockscreens10": "daily", "gb-lockscreens": "daily",
    "ct-prompt-100": "ai", "ct-byok-kit": "ai",
    "gb-thinketh": "classic", "gb-getting-rich": "classic", "gb-24hours": "classic", "gb-acres": "classic",
    "ct-seneca": "classic",
}


def html_for(p: dict, pres: dict) -> str:
    g = GROUP_OF.get(p["id"], "money")
    bg, ink, acc = THEMES[g]
    chip = (pres.get("chips") or {}).get(p["id"], "")
    price = p.get("price_label") or (f"${p['price']}" if p.get("currency") == "USD" else f"{int(p['price']):,}원")
    title = p["title"]
    line = (p.get("outcomes") or [""])[0]
    value = p.get("value", "")
    small = 40 if len(title) <= 22 else 34 if len(title) <= 34 else 28
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:900px;height:900px;background:{bg};color:{ink};font-family:"Noto Sans KR","Apple SD Gothic Neo",sans-serif;overflow:hidden}}
.wrap{{position:absolute;inset:0;padding:76px 72px;display:flex;flex-direction:column}}
.top{{display:flex;justify-content:space-between;align-items:center;font-size:20px;letter-spacing:.14em;color:{acc};text-transform:uppercase;font-weight:700}}
.rule{{height:2px;background:{acc};opacity:.5;margin:26px 0 0}}
h1{{font-size:{small*2}px;line-height:1.28;letter-spacing:-.03em;font-weight:800;margin:56px 0 0}}
.line{{font-size:26px;line-height:1.55;color:{ink};opacity:.86;margin:26px 0 0;max-width:660px}}
.spacer{{flex:1}}
.bottom{{display:flex;justify-content:space-between;align-items:flex-end;border-top:2px solid {acc};padding-top:22px}}
.value{{font-size:21px;opacity:.78;max-width:560px;line-height:1.45}}
.price{{font-size:44px;font-weight:900;color:{acc};letter-spacing:-.02em}}
</style></head><body><div class="wrap">
<div class="top"><span>MoneyArchiveLab</span><span>{chip}</span></div>
<div class="rule"></div>
<h1>{title}</h1>
<p class="line">{line}</p>
<div class="spacer"></div>
<div class="bottom"><div class="value">{value}</div><div class="price">{price}</div></div>
</div></body></html>"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    cat = json.load(open(os.path.join(DATA, "purchase-catalog.json"), encoding="utf-8"))
    pres = json.load(open(os.path.join(DATA, "shop-presentation.json"), encoding="utf-8"))
    rename = pres.get("rename") or {}
    os.makedirs(OUT, exist_ok=True)
    todo = []
    for p in cat["products"]:
        fix = rename.get(p["id"]) or {}
        p = {**p, **{k: v for k, v in fix.items() if k in ("title", "pain", "meta_title")}}
        path = os.path.join(OUT, p["slug"] + ".jpg")
        if os.path.isfile(path) and not a.force:
            continue
        todo.append((p, path))
    if not todo:
        print(json.dumps({"ok": True, "made": 0, "note": "표지 최신"}, ensure_ascii=False))
        return 0
    from playwright.sync_api import sync_playwright
    made = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page(viewport={"width": 900, "height": 900})
        for p, path in todo:
            pg.set_content(html_for(p, pres), wait_until="load")
            pg.wait_for_timeout(120)
            pg.screenshot(path=path, type="jpeg", quality=84)
            made.append({"slug": p["slug"], "bytes": os.path.getsize(path)})
        b.close()
    print(json.dumps({"ok": True, "made": len(made), "dir": os.path.relpath(OUT, ROOT),
                      "avg_kb": round(sum(m["bytes"] for m in made) / len(made) / 1024, 1)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
