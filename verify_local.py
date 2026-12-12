#!/usr/bin/env python3
"""나이트호크 로컬 검증 — 콘솔 오류 0건, 가로 넘침 0건, 모바일·데스크톱 스크린샷."""
import os
import sys

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "file://" + os.path.join(HERE, "index.html")
OUT = os.path.join(HERE, "verify")
os.makedirs(OUT, exist_ok=True)

VIEWS = ["main", "revenue", "apps", "reports", "settings"]
SIZES = [("mobile", 390, 844), ("desktop", 1280, 800)]

errors = []
failed = 0

with sync_playwright() as p:
    browser = p.chromium.launch()
    for label, w, h in SIZES:
        page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2 if label == "mobile" else 1)
        page.on("console", lambda m: errors.append(f"[console:{m.type}] {m.text}") if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: errors.append(f"[pageerror] {e}"))
        page.goto(URL, wait_until="load")
        page.wait_for_timeout(700)

        for view in VIEWS:
            page.click(f'.tab[data-view="{view}"]')
            page.wait_for_timeout(450)
            over = page.evaluate(
                "() => ({doc: document.documentElement.scrollWidth, win: window.innerWidth,"
                " wide: [...document.querySelectorAll('body *')]"
                "   .filter(e => e.getBoundingClientRect().right > window.innerWidth + 1)"
                "   .slice(0, 5).map(e => e.tagName + '.' + (e.className || '').toString().slice(0, 40))})"
            )
            bad = over["doc"] > over["win"] + 1
            failed += 1 if bad else 0
            print(f"{label:7s} {view:9s} scrollW={over['doc']:4d} win={over['win']:4d} "
                  f"{'OVERFLOW ' + str(over['wide']) if bad else 'ok'}")
            page.screenshot(path=os.path.join(OUT, f"{label}-{view}.png"), full_page=(view != "main"))

        # 실제 데이터 렌더 확인
        counts = page.evaluate(
            "() => ({apps: document.querySelectorAll('#appsGrid .app-card').length,"
            " channels: document.querySelectorAll('#channelsList .ch-row').length,"
            " contests: document.querySelectorAll('#contestGrid .contest').length,"
            " tasks: document.querySelectorAll('#todayTasks .task').length,"
            " cmds: document.querySelectorAll('#cmdList .cmd').length,"
            " hero: document.querySelector('#heroTitle').textContent,"
            " clock: document.querySelector('#clockTime').textContent})"
        )
        print(f"{label:7s} render {counts}")
        page.close()
    browser.close()

print("\n콘솔 오류·경고:", len(errors))
for e in errors[:12]:
    print("  ", e)
print("가로 넘침 화면:", failed)
sys.exit(1 if (errors or failed) else 0)
