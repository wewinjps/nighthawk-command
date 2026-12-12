#!/usr/bin/env python3
"""나이트호크 커맨드 센터 — 캡틴 AI 자율 에이전트 V2 탑재 검증.

검사
  1) 로드: 상단 🤖 자율 에이전트 버튼 · 패널 · 에이전트 v2.0.0 · 테마 변수(호스트 CSS) · 콘솔 오류 0
  2) 📄 PDF: 결과 → A4 보고서 자동 열림 · 인쇄 실물 A4 생성
  3) 🖼️ PNG: 1080×1350 카드 · PNG 저장 다운로드
  4) 🐙 GitHub: 일반 화면 숨김 → 설정의 🔐 관리자 표시 → 승인 게이트 → Contents API 커밋(모의) · PAT 노출 0
  5) 390 / 1280 넘침 0

  python3 verify_nh_agent.py            # 로컬
  python3 verify_nh_agent.py --live     # 배포본까지
"""
import json
import os
import re
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

# ── 테스트 도우미(같은 저장소 안에서 자기완결) — 캡틴 AI verify_v2.py 와 같은 모의 응답을 쓴다 ──
GOOD_PDF = """## 12월 떡 소포장 POP 문구 5종

1. **한 입에 쫀득, 우리 동네 떡** — 3,000원 / 1팩
2. **아침엔 한 팩, 오후엔 한 팩** — 3,000원 / 1팩
3. **아이 간식으로 딱, 설탕 줄인 찹쌀떡** — 3,500원 / 1팩
4. **손님 pick! 이번 주 가장 많이 나간 떡** — 2,800원 / 1팩
5. **선물은 작게, 마음은 크게** — 5,000원 / 1보자기

| 문구 | 가격 | 비고 |
|---|---|---|
| 한 입에 쫀득 | 3,000원 | 입구 POP |
| 손님 pick | 2,800원 | 진열대 POP |
| 선물은 작게 | 5,000원 | 보자기 확인 |

- 가격은 매장 표기 기준이며, [확인 필요: 12월 행사 할인가] 입니다.
- 글자 크기는 60pt 이상, 입구와 냉장 진열대 두 곳에 붙입니다.
- 인쇄 전 가로 210mm 실물 크기로 한 번 더 확인합니다.
"""


def _sys(body):
    s = body.get("system") or ""
    if not s:
        for m in body.get("messages", []):
            if isinstance(m, dict) and m.get("role") == "system":
                s = m.get("content") or ""
                break
    return s


def _last_user(body):
    for m in reversed(body.get("messages", [])):
        if isinstance(m, dict) and m.get("role") == "user":
            return m.get("content") or ""
    return ""


def mock(body):
    system = _sys(body)
    last = _last_user(body)
    if "「이해」" in system:
        return json.dumps({"goal": "POP 문구 5종을 만들고 보고서로 정리한다",
                           "deliverable": "문구 5종 + A4 보고서",
                           "constraints": ["비용 0원", "법적 위험 표현 0건"], "risks": [],
                           "needsApproval": False, "approvalReasons": [], "keywords": ["POP", "보고서"]},
                          ensure_ascii=False)
    if "「계획」" in system:
        tail = [{"title": "PNG 카드 렌더", "adapter": "image", "instruction": "결과를 1080x1350 카드로 렌더한다",
                 "output": "PNG 카드", "approval": False}] if "카드" in last else \
               [{"title": "PDF 보고서 조판", "adapter": "pdf", "instruction": "지금까지 결과를 A4 보고서로 조판한다",
                 "output": "A4 보고서", "approval": False}]
        return json.dumps({"steps": [
            {"title": "POP 문구 5종 작성", "adapter": "ai",
             "instruction": "12월 떡 소포장 POP 문구 5종을 20자 이내로 만든다", "output": "문구 5종", "approval": False}
        ] + tail}, ensure_ascii=False)
    return GOOD_PDF


def route_ai(route):
    try:
        body = json.loads(route.request.post_data or "{}")
    except Exception:
        body = {}
    txt = mock(body)
    route.fulfill(status=200, headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                  body=json.dumps({"choices": [{"message": {"content": txt}}], "usage": {}}, ensure_ascii=False))


GH = {"put_status": 201, "file_exists": False, "last_put": None}


def route_gh(route):
    req = route.request
    hdr = {"Access-Control-Allow-Origin": "*",
           "Access-Control-Allow-Headers": "authorization,content-type,accept,x-github-api-version",
           "Access-Control-Allow-Methods": "GET,PUT,POST,OPTIONS", "Content-Type": "application/json"}
    m, url = req.method, req.url
    if m == "OPTIONS":
        return route.fulfill(status=204, headers=hdr)
    if m == "GET" and re.search(r"/repos/[\w.-]+/[\w.-]+$", url.split("?")[0]):
        return route.fulfill(status=200, headers=hdr, body=json.dumps({"default_branch": "main"}))
    if m == "GET" and "/contents/" in url:
        return route.fulfill(status=404, headers=hdr, body=json.dumps({"message": "Not Found"}))
    if m == "PUT" and "/contents/" in url:
        try:
            GH["last_put"] = json.loads(req.post_data or "{}")
        except Exception:
            GH["last_put"] = {}
        if GH["put_status"] >= 400:
            return route.fulfill(status=GH["put_status"], headers=hdr, body=json.dumps({"message": "Forbidden"}))
        return route.fulfill(status=201, headers=hdr, body=json.dumps({
            "commit": {"sha": "feedface1234", "html_url": "https://github.com/wewinjps/nighthawk-command/commit/feedfac"}}))
    return route.fulfill(status=200, headers=hdr, body="{}")


def wait_done(page, timeout=90000):
    for _ in range(int(timeout / 250)):
        if page.locator("#agGate.on").count():
            page.wait_for_timeout(200)
            page.click("#agGateOk")
            continue
        if page.locator("#agOutCard").count() and page.locator("#agOutCard").is_visible() \
                and not page.locator("#agRun").is_disabled():
            return True
        page.wait_for_timeout(250)
    return False

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "verify", "agent-v2")
PORT = 8795
LIVE = "https://wewinjps.github.io/nighthawk-command/"
PAT = "ghp_NHV2SECRETTOKEN0123456789abcdef"


def serve():
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                         cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    return p


def prep(page):
    page.route(re.compile(r".*text\.pollinations\.ai.*"), route_ai)
    page.route(re.compile(r".*api\.groq\.com.*"), route_ai)
    page.route(re.compile(r".*generativelanguage\.googleapis\.com.*"), route_ai)
    page.route(re.compile(r".*openrouter\.ai.*"), route_ai)
    page.route(re.compile(r".*models\.github\.ai.*"), route_ai)
    page.route(re.compile(r".*api\.github\.com.*"), route_gh)


def errors_of(page, allow=()):
    errs = []

    def on_console(m):
        if m.type != "error":
            return
        try:
            url = (m.location or {}).get("url", "")
        except Exception:
            url = ""
        if "api.github.com" in url:
            return
        if any(a in url for a in allow):
            return
        errs.append(m.text + (" @ " + url if url else ""))

    page.on("console", on_console)
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    return errs


def overflow(page, tag, fails):
    m = page.evaluate("""() => {
      const d = document.documentElement, p = document.getElementById('agentPanel');
      const r = document.getElementById('agReport');
      return { docW: d.scrollWidth, winW: window.innerWidth,
               panelSW: p ? p.scrollWidth : 0, panelCW: p ? p.clientWidth : 0,
               repSW: r ? r.scrollWidth : 0, repCW: r ? r.clientWidth : 0 };
    }""")
    if m["docW"] > m["winW"] + 1:
        fails.append(f"[{tag}] 가로 넘침: 문서 {m['docW']} > 화면 {m['winW']}")
    if m["panelSW"] > m["panelCW"] + 1:
        fails.append(f"[{tag}] 패널 넘침: {m['panelSW']} > {m['panelCW']}")
    if m["repSW"] > m["repCW"] + 1:
        fails.append(f"[{tag}] 보고서 넘침: {m['repSW']} > {m['repCW']}")
    return m


def wait_out(page, needle, timeout=90):
    for _ in range(int(timeout * 4)):
        try:
            if needle in page.inner_text("#agOutMd"):
                return True
        except Exception:
            pass
        page.wait_for_timeout(250)
    return False


def begin(page, text):
    page.evaluate("document.getElementById('agInput').value=''")
    page.fill("#agInput", text)
    page.click("#agRun")
    for _ in range(50):
        if page.evaluate("() => !!document.getElementById('agRun').disabled"):
            return True
        page.wait_for_timeout(100)
    return False


def open_agent(page, base, fails, tag):
    page.goto(base + "index.html", wait_until="load")
    page.wait_for_timeout(2600)
    if not page.locator("#agentBtn").count():
        fails.append(f"[{tag}] 상단 🤖 자율 에이전트 버튼이 없습니다")
        return False
    page.click("#agentBtn")
    try:
        page.wait_for_selector("#agentPanel.on", timeout=8000)
    except Exception:
        fails.append(f"[{tag}] 에이전트 패널이 열리지 않았습니다")
        return False
    ver = page.evaluate("() => window.__CAPTAIN_AGENT__")
    if ver != "2.0.0":
        fails.append(f"[{tag}] 에이전트 버전이 2.0.0 이 아닙니다: {ver}")
    v = page.evaluate("""() => { const s = getComputedStyle(document.getElementById('agentPanel'));
        return { surface: s.getPropertyValue('--surface').trim(), ink2: s.getPropertyValue('--ink-2').trim(),
                 bg: s.backgroundColor }; }""")
    if not v["surface"] or not v["ink2"]:
        fails.append(f"[{tag}] 호스트 테마 변수가 비었습니다: {v}")
    if "rgba(0, 0, 0, 0)" == v["bg"]:
        fails.append(f"[{tag}] 패널 배경이 투명합니다(--bg 미적용)")
    return True


def do_pdf(page, fails, tag, prefix):
    begin(page, "그린마트 12월 떡 소포장 POP 문구 5종 만들고 PDF 보고서로 저장해줘")
    if not wait_done(page, 90000):
        fails.append(f"[{tag}] PDF 실행이 끝나지 않았습니다")
        return
    try:
        page.wait_for_selector("#agReport.on", timeout=8000)
    except Exception:
        pass
    page.wait_for_timeout(500)
    if not page.locator("#agReport").is_visible():
        fails.append(f"[{tag}] PDF 보고서가 자동으로 열리지 않았습니다")
        page.screenshot(path=os.path.join(SHOTS, prefix + "-pdf-fail.png"))
        return
    sheet = page.inner_text("#agrSheet")
    for need in ["CAPTAIN AI · REPORT", "MoneyArchiveLab", "ⓒ 2026"]:
        if need not in sheet:
            fails.append(f"[{tag}] 보고서에 '{need}' 이 없습니다")
    page.screenshot(path=os.path.join(SHOTS, prefix + "-pdf.png"))
    overflow(page, tag + "-pdf", fails)
    rel = os.path.join("verify", "agent-v2", prefix + "-report.pdf")
    page.evaluate("document.body.classList.add('ag-printing')")
    page.emulate_media(media="print")
    page.pdf(path=os.path.join(HERE, rel), format="A4", print_background=True)
    page.emulate_media(media="screen")
    page.evaluate("document.body.classList.remove('ag-printing')")
    try:
        import pypdf
        rd = pypdf.PdfReader(os.path.join(HERE, rel))
        txt = re.sub(r"\s+", "", rd.pages[0].extract_text() or "")
        if "MoneyArchiveLab" not in txt:
            fails.append(f"[{tag}] 인쇄 PDF 에 권리 푸터가 없습니다")
    except Exception as e:
        fails.append(f"[{tag}] 인쇄 PDF 검사 실패: {e}")
    if page.locator("#agrClose").is_visible():
        page.click("#agrClose")
    page.wait_for_timeout(200)


def do_png(page, fails, tag, prefix):
    begin(page, "12월 떡 소포장 POP 문구를 카드 이미지로 만들어줘")
    if not wait_done(page, 90000):
        fails.append(f"[{tag}] PNG 실행이 끝나지 않았습니다")
        return
    try:
        page.wait_for_selector("#agPng.on", timeout=8000)
    except Exception:
        pass
    page.wait_for_timeout(400)
    if not page.locator("#agPng").is_visible():
        fails.append(f"[{tag}] PNG 카드가 열리지 않았습니다")
        page.screenshot(path=os.path.join(SHOTS, prefix + "-card-fail.png"))
        return
    dims = page.evaluate("() => { const c = document.getElementById('agPngCanvas'); return [c.width, c.height]; }")
    if dims != [1080, 1350]:
        fails.append(f"[{tag}] 캔버스 크기: {dims}")
    page.screenshot(path=os.path.join(SHOTS, prefix + "-card-preview.png"))
    rel = os.path.join("verify", "agent-v2", prefix + "-card.png")
    try:
        with page.expect_download(timeout=15000) as dl:
            page.click("#agPngSave")
        dl.value.save_as(os.path.join(HERE, rel))
        from PIL import Image
        if Image.open(os.path.join(HERE, rel)).size != (1080, 1350):
            fails.append(f"[{tag}] 저장된 PNG 크기가 다릅니다")
    except Exception as e:
        fails.append(f"[{tag}] PNG 저장 실패: {e}")
    if page.locator("#agPngClose").is_visible():
        page.click("#agPngClose")
    page.wait_for_timeout(200)


def do_github(page, fails, tag):
    # ① 일반 화면 — 카드 숨김
    h = page.evaluate("() => { const n = document.getElementById('agPatCard'); return n ? Math.round(n.getBoundingClientRect().height) : -1; }")
    if h > 0:
        fails.append(f"[{tag}] 일반 화면에 GitHub 카드가 보입니다(h={h})")
    if page.evaluate("() => window.CaptainAgent.githubReady()"):
        fails.append(f"[{tag}] 일반 화면인데 githubReady() 가 true 입니다")
    if "github.write" in page.evaluate("() => window.CaptainAgent.route('깃허브 저장소에 커밋해줘')"):
        fails.append(f"[{tag}] 일반 화면인데 라우터가 github.write 를 골랐습니다")

    # ② 설정 › 🔐 관리자 표시 (패널을 닫고 설정 탭으로)
    page.click("#agClose")
    page.wait_for_timeout(300)
    page.evaluate("() => { const b = document.querySelector('[data-view=\"settings\"]'); if (b) b.click(); }")
    page.wait_for_timeout(600)
    if not page.locator("#agentAdmBtn").is_visible():
        fails.append(f"[{tag}] 설정에 🔐 관리자 표시 버튼이 보이지 않습니다")
    else:
        page.click("#agentAdmBtn")
        page.wait_for_timeout(300)
    if not page.evaluate("() => document.body.classList.contains('adm-ok')"):
        fails.append(f"[{tag}] 관리자 표시가 켜지지 않았습니다")
    page.click("#agentBtn")
    page.wait_for_selector("#agentPanel.on", timeout=8000)
    page.wait_for_timeout(400)
    h2 = page.evaluate("() => { const n = document.getElementById('agPatCard'); return n ? Math.round(n.getBoundingClientRect().height) : -1; }")
    if h2 <= 0:
        fails.append(f"[{tag}] GitHub 카드가 열리지 않았습니다(h={h2})")
    if not page.evaluate("() => window.CaptainAgent.githubReady()"):
        fails.append(f"[{tag}] 관리자+PAT 인데 githubReady() 가 false 입니다")
    if "github.write" not in page.evaluate("() => window.CaptainAgent.route('깃허브 저장소에 커밋해줘')"):
        fails.append(f"[{tag}] 관리자인데 라우터가 github.write 를 고르지 않았습니다")
    GH["put_status"] = 201
    GH["last_put"] = None
    page.fill("#agGhRepo", "wewinjps/nighthawk-command")
    page.fill("#agGhPath", "ops/v2-note.md")
    page.fill("#agGhMsg", "docs: 나이트호크 캡틴 V2 확인")
    page.fill("#agGhBody", "# 나이트호크 V2\n\n- PDF·PNG·GitHub 어댑터 확인\n")
    page.click("#agGhRun")
    gate = False
    for _ in range(60):
        if page.locator("#agGate.on").count():
            gate = True
            gt = page.inner_text("#agGate")
            page.screenshot(path=os.path.join(SHOTS, tag + "-gh-gate.png"))
            for need in ["wewinjps/nighthawk-command", "ops/v2-note.md", "docs: 나이트호크 캡틴 V2 확인"]:
                if need not in gt:
                    fails.append(f"[{tag}] 게이트에 '{need}' 가 없습니다")
            if GH["last_put"] is not None:
                fails.append(f"[{tag}] 승인 전에 커밋이 나갔습니다")
            page.click("#agGateOk")
            break
        page.wait_for_timeout(250)
    if not gate:
        fails.append(f"[{tag}] GitHub 승인 게이트가 뜨지 않았습니다")
    if not wait_out(page, "GitHub 파일 커밋 — 완료"):
        fails.append(f"[{tag}] GitHub 커밋이 완료되지 않았습니다")
    put = GH["last_put"] or {}
    if put.get("message") != "docs: 나이트호크 캡틴 V2 확인":
        fails.append(f"[{tag}] 커밋 메시지가 다릅니다: {put.get('message')!r}")
    txt = page.inner_text("body")
    if PAT in txt or PAT[-12:] in txt:
        fails.append(f"[{tag}] PAT 가 화면에 노출됐습니다")
    ls = page.evaluate("() => { const o = {}; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); o[k] = localStorage.getItem(k) || ''; } return o; }")
    leaked = [k for k, v in ls.items() if PAT in v and k not in ("nh.gh.pat", "mas.ghKey")]
    if leaked:
        fails.append(f"[{tag}] 에이전트가 PAT 를 다른 localStorage 키에 남겼습니다: {leaked}")
    if "mas.agent.pat" in ls:
        fails.append(f"[{tag}] PAT 가 localStorage(mas.agent.pat)에 저장됐습니다 — 이 탭(sessionStorage)에만 있어야 합니다")
    page.screenshot(path=os.path.join(SHOTS, tag + "-gh-done.png"))


def run_view(browser, base, fails, tag, viewport, mobile=False):
    os.makedirs(SHOTS, exist_ok=True)
    ctx = browser.new_context(viewport=viewport, locale="ko-KR", device_scale_factor=2 if mobile else 1,
                              is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errs = errors_of(page, allow=("/data/",))
    page.add_init_script("try{localStorage.setItem('nh.gh.pat','%s');}catch(e){}" % PAT)
    prep(page)
    if not open_agent(page, base, fails, tag):
        ctx.close()
        return
    overflow(page, tag + "-open", fails)
    do_pdf(page, fails, tag, tag)
    do_png(page, fails, tag, tag)
    do_github(page, fails, tag)
    if errs:
        fails.append("%s 콘솔 오류 %d건: %s" % (tag, len(errs), " | ".join(errs[:4])))
    ctx.close()


def live(browser, fails):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              locale="ko-KR", is_mobile=True, has_touch=True)
    page = ctx.new_page()
    errs = errors_of(page, allow=("/data/",))
    prep(page)
    r = page.goto(LIVE, wait_until="load")
    print("  nighthawk 배포본 HTTP", r.status if r else "?")
    if not r or r.status != 200:
        fails.append("나이트호크 배포본이 200 이 아닙니다")
    page.wait_for_timeout(2600)
    js = page.request.get(LIVE + "agent.js?v=" + str(int(time.time())))
    if "id: \"github.write\"" not in js.text():
        fails.append("배포본 nighthawk agent.js 에 V2 어댑터가 없습니다")
    br = page.request.get(LIVE + "captain-bridge.js?v=" + str(int(time.time())))
    if "CaptainBridge" not in br.text():
        fails.append("배포본에 captain-bridge.js 가 없습니다")
    sw = page.request.get(LIVE + "sw.js")
    if "3.4.0" not in sw.text():
        fails.append("배포본 sw.js 캐시 버전이 3.4.0 이 아닙니다")
    if not open_agent(page, LIVE, fails, "live-nh"):
        ctx.close()
        return
    do_pdf(page, fails, "live-nh", "live-nh")
    overflow(page, "live-nh", fails)
    page.screenshot(path=os.path.join(SHOTS, "live-nh.png"))
    if errs:
        fails.append("배포본 콘솔 오류 %d건: %s" % (len(errs), " | ".join(errs[:4])))
    ctx.close()


def main():
    libs = "/workspace/.local-chromium-libs/root/usr/lib/x86_64-linux-gnu:/workspace/.local-chromium-libs/root/lib/x86_64-linux-gnu"
    if os.path.isdir("/workspace/.local-chromium-libs/root/usr/lib/x86_64-linux-gnu"):
        os.environ["LD_LIBRARY_PATH"] = libs + ":" + os.environ.get("LD_LIBRARY_PATH", "")
    os.makedirs(SHOTS, exist_ok=True)
    fails = []
    srv = serve()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            run_view(b, "http://127.0.0.1:%d/" % PORT, fails, "390", {"width": 390, "height": 844}, True)
            run_view(b, "http://127.0.0.1:%d/" % PORT, fails, "1280", {"width": 1280, "height": 900}, False)
            if "--live" in sys.argv:
                live(b, fails)
            b.close()
    finally:
        srv.terminate()
    if fails:
        print("\n❌ 실패 %d건" % len(fails))
        for f in fails:
            print(" -", f)
        sys.exit(1)
    print("\n✅ 나이트호크 자율 에이전트 V2 통과 — 엔진 동기화 · PDF(A4) · PNG(1080×1350) · GitHub 승인 게이트 · 콘솔 오류 0 · 넘침 0")
    print("   스크린샷·산출물:", SHOTS)


if __name__ == "__main__":
    main()
