#!/usr/bin/env python3
"""로컬 검증 2 — 새 공간의 '동작' 확인(수익 우선 실행 · 친구추천 저장 · 업무 보고 탭).

사용: LD_LIBRARY_PATH=/workspace/.chromedeps/lib python3 verify/verify_actions.py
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

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    httpd = socketserver.TCPServer(("127.0.0.1", port), Quiet)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    port = free_port()
    httpd = serve(port)
    time.sleep(0.4)
    from playwright.sync_api import sync_playwright

    out = {"pageerrors": [], "console": [], "steps": {}}
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 420, "height": 900})
        pg.on("pageerror", lambda e: out["pageerrors"].append(str(e)))
        pg.on("console", lambda m: out["console"].append(m.type + ": " + m.text) if m.type in ("error", "warning") else None)
        pg.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
        pg.wait_for_timeout(900)

        # 1) 수익 업무 → 첫 카드의 '지금 우선 실행'
        pg.click('[data-view="revenue"]')
        pg.wait_for_timeout(400)
        pg.click('[data-priority="referral"]')          # AI 호출 없는 구성(친구추천)으로 안전하게
        pg.wait_for_timeout(500)
        out["steps"]["priority_sheet"] = pg.evaluate("""()=>{
            const s=document.querySelector('#nhSheet');
            return {open: !!(s && !s.hidden), title:(document.querySelector('#nhSheetTitle')||{}).textContent||'',
                    body:((document.querySelector('#nhSheetBody')||{}).innerText||'').slice(0,180),
                    queue:(JSON.parse(localStorage.getItem('nh.priority.v1')||'[]')||[]).length};
        }""")
        pg.click('#nhSheetFoot .btn-mini:last-child')   # 닫기

        # 2) 친구추천 링크 저장
        pg.fill('#refLink', 'https://wepickle.app/invite/TEST123')
        pg.click('#refSave')
        pg.wait_for_timeout(300)
        out["steps"]["referral"] = pg.evaluate("""()=>({
            saved: localStorage.getItem('nh.referral.v1'),
            shown: (document.querySelector('#refNow')||{}).innerText||''
        })""")

        # 3) 업무 보고 → 전체(일자별) 탭 → 날짜 클릭
        pg.click('[data-view="reports"]')
        pg.wait_for_timeout(400)
        pg.click('[data-rep="all"]')
        pg.wait_for_timeout(900)
        out["steps"]["all_tab"] = pg.evaluate("""()=>({
            days: document.querySelectorAll('.rep-day').length,
            first: (document.querySelector('.rep-day')||{}).innerText||''
        })""")
        if pg.query_selector('.rep-day'):
            pg.click('.rep-day')
            pg.wait_for_timeout(900)
            out["steps"]["day_detail"] = pg.evaluate("""()=>{
                const b=document.querySelector('#repDayBody');
                return {len: b?b.innerText.length:0, head: b?b.innerText.slice(0,160):''};
            }""")

        # 4) 앱 지시 패널 — 앱 선택 + 입력(실행은 하지 않음)
        pg.click('[data-view="apps"]')
        pg.wait_for_timeout(400)
        out["steps"]["app_panel"] = pg.evaluate("""()=>({
            options: document.querySelectorAll('#appPick option').length,
            note: ((document.querySelector('#appSpaceNote')||{}).innerText||'').slice(0,80)
        })""")
        pg.click('.app-card .app-ask')
        pg.wait_for_timeout(500)
        out["steps"]["app_ask_focus"] = pg.evaluate("""()=>({
            view: (document.querySelector('.view.is-active')||{}).id,
            pick: (document.querySelector('#appPick')||{}).value,
            focused: document.activeElement ? document.activeElement.id : ''
        })""")
        pg.screenshot(path=os.path.join(ROOT, "browser", "nh-local-apps.png"))
        b.close()
    httpd.shutdown()
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
