#!/usr/bin/env python3
"""현황판 검증 — 로컬 서버로 띄워 콘솔 오류 0건 · 가로 넘침 0건 · 진행률/트랙/기록 렌더 확인."""
import json
import os
import sys
import threading
import http.server
import socketserver

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PORT = int(os.environ.get("NH_PORT", "8791"))
os.chdir(ROOT)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Server(socketserver.TCPServer):
    allow_reuse_address = True


def serve():
    with Server(("127.0.0.1", PORT), Quiet) as httpd:
        httpd.serve_forever()


threading.Thread(target=serve, daemon=True).start()

errors = []
shots = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for label, w, h in (("mobile", 390, 844), ("desktop", 1280, 900)):
        page = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=2 if label == "mobile" else 1)
        page.on("console", lambda m: errors.append(f"[console:{m.type}] {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"[pageerror] {e}"))
        page.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="load")
        page.wait_for_timeout(3500)
        info = page.evaluate("""() => ({
            pct: (document.querySelector('#pbPercent')||{}).textContent,
            state: (document.querySelector('#pbState')||{}).textContent,
            now: (document.querySelector('#pbNow')||{}).textContent,
            counts: (document.querySelector('#pbCounts')||{}).textContent,
            tracks: document.querySelectorAll('#pbTracks .pb-tr').length,
            logRows: document.querySelectorAll('#pbLogTable tbody tr').length,
            opts: (document.querySelector('#pbParallel')||{options:[]}).options.length,
            speedOn: (document.querySelector('#pbSpeed button.is-on')||{}).textContent,
            docW: document.documentElement.scrollWidth,
            winW: window.innerWidth,
            nhErrors: (window.__NH_ERRORS || []).length,
            barW: (document.querySelector('#pbBar')||{}).style ? document.querySelector('#pbBar').style.width : ''
        })""")
        print(label, json.dumps(info, ensure_ascii=False))
        page.screenshot(path=f"verify/{label}-board.png", full_page=(label == "desktop"))
        shots.append(f"verify/{label}-board.png")
        # 다른 탭도 훑어 기존 기능이 깨지지 않았는지 확인
        for view in ("apps", "revenue", "contests", "reports", "ops", "autopilot", "monitor", "desk"):
            page.click(f'.tab[data-view="{view}"]')
            page.wait_for_timeout(250)
            ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            if ov > 1:
                errors.append(f"[overflow] {label}/{view} +{ov}px")
        page.close()
    # 실행 중 화면 강제 렌더(데이터가 있을 때의 모양) — 실제 API 상태가 아니면 건너뜀
    b.close()

print("errors:", len(errors))
for e in errors[:10]:
    print(" ", e)
print("shots:", shots)
sys.exit(1 if errors else 0)
