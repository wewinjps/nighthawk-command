#!/usr/bin/env python3
"""로컬 검증 — 화면을 열어 JS 오류 0건과 새 공간(수익 업무·업무 보고·내 앱) 렌더를 확인한다.

사용: python3 verify/verify_spaces.py [port]
  · 저장소 폴더를 http.server 로 잠깐 띄우고(검증이 끝나면 종료), Playwright 로 연다.
  · 콘솔 오류·페이지 오류를 모아 출력하고, 각 탭을 눌러 카드 수를 센다.
"""
import http.server
import json
import os
import socket
import socketserver
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def serve(port):
    os.chdir(ROOT)
    handler = http.server.SimpleHTTPRequestHandler

    class Quiet(handler):
        def log_message(self, *a):
            pass

    httpd = socketserver.TCPServer(("127.0.0.1", port), Quiet)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else free_port()
    httpd = serve(port)
    time.sleep(0.4)
    from playwright.sync_api import sync_playwright

    out = {"errors": [], "pageerrors": [], "views": {}, "api": {}}
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 420, "height": 900})
        pg.on("console", lambda m: out["errors"].append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: out["pageerrors"].append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
        pg.wait_for_timeout(1200)
        for view in ("dash", "apps", "revenue", "reports", "contests", "ops"):
            pg.click(f'[data-view="{view}"]')
            pg.wait_for_timeout(500)
            out["views"][view] = pg.evaluate(
                """(v)=>{const el=document.querySelector('#view-'+v);
                if(!el) return {missing:true};
                return {visible:!el.hidden && el.offsetHeight>0,
                        cards: el.querySelectorAll('.card,.app-card,.rev-card,.rep-done-row,.rep-q-row').length,
                        text:(el.innerText||'').slice(0,160)}}""", view)
        out["api"] = pg.evaluate("""()=>({
            revenue: (window.NH&&window.NH.revenue||[]).length,
            apps: (window.NH&&window.NH.apps||[]).length,
            spaces: !!window.NH_SPACES, instruct: typeof window.NH_SPACES_INSTRUCT,
            sheet: !!document.querySelector('#nhSheet'),
            refInput: !!document.querySelector('#refLink'),
            appPick: (document.querySelectorAll('#appPick option')||[]).length
        })""")
        pg.screenshot(path=os.path.join(ROOT, "browser", "nh-local-revenue.png"), full_page=False)
        pg.click('[data-view="reports"]')
        pg.wait_for_timeout(600)
        pg.screenshot(path=os.path.join(ROOT, "browser", "nh-local-reports.png"), full_page=False)
        b.close()
    httpd.shutdown()
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
