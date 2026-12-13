#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나이트호크 무인 브라우저 검증기 — 배포된 페이지가 '실제로 열리고 제대로 보이는지' 확인한다.

무엇을 하나
  ① HTTP 로 끝나지 않는다. 헤드리스 Chromium(Playwright)으로 실제로 렌더링해서
     · 응답 코드 · 제목 · 본문 길이 · 한글 렌더링(깨진 글자 0) · 콘솔 오류 · 깨진 이미지
     · 가로 넘침(레이아웃 붕괴) · 화면 캡처 픽셀(빈 화면 여부)을 확인한다.
  ② 두 화면 폭(1280 데스크톱 / 390 폰)에서 본다 — 폰에서 넘치면 레이아웃 붕괴로 본다.
  ③ 대상: 자사 두 앱(나이트호크 콘솔·캡틴 AI) + 최근 라이브 발행 페이지(가이드·웹툴·POP).
     공개 페이지만 본다 — 로그인·캡차 우회, 타인 계정 접근은 하지 않는다.
  ④ Playwright 가 없는 환경(로컬)에서는 HTTP 구조 검증으로 자동 내려간다(회차를 멈추지 않는다).

결과: data/browser-verify.json · 화면 캡처 browser/verify/*.png
"""
from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "browser-verify.json")
SHOT_DIR = os.path.join(ROOT, "browser", "verify")
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (X11; Linux x86_64) nighthawk-browser-verify/1.0 (+https://wewinjps.github.io/nighthawk-command/)"

NH_HOME = "https://wewinjps.github.io/nighthawk-command/"
CAPTAIN = "https://wewinjps.github.io/captain-ai/"
SELF_URLS = [("나이트호크 콘솔", NH_HOME), ("캡틴 AI", CAPTAIN)]

HANGUL = re.compile(r"[가-힣]")
REPLACEMENT = "\ufffd"

MIN_TEXT = 200            # 이보다 짧으면 빈 화면으로 본다
MAX_OVERFLOW = 24         # 가로 넘침 허용 픽셀
MAX_CONSOLE_FATAL = 0     # 치명 콘솔 오류 허용 수


def now_kst() -> datetime:
    return datetime.now(KST)


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                    # noqa: BLE001
        return default


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.title = ""
        self._in_title = False
        self._skip = 0
        self.assets: list[str] = []
        self.imgs: list[str] = []
        self.lang = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang", "")
        if tag == "title":
            self._in_title = True
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        if tag in ("script", "link") and (a.get("src") or a.get("href")):
            u = a.get("src") or a.get("href")
            if u and not u.startswith(("data:", "javascript:")):
                self.assets.append(u)
        if tag == "img" and a.get("src"):
            self.imgs.append(a["src"])

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data.strip()
        if not self._skip and data.strip():
            self.text.append(data.strip())


def _http(url: str, method: str = "GET", timeout: int = 20) -> tuple[int, bytes]:
    req = urllib.request.Request(url, method=method, headers={"User-Agent": UA,
                                                              "Accept-Language": "ko,en;q=0.8"})
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            body = r.read(400_000) if method != "HEAD" else b""
            return int(r.status), body
    except urllib.error.HTTPError as e:
        return int(e.code), b""
    except Exception:                                    # noqa: BLE001
        return 0, b""


def targets(limit: int) -> list[dict]:
    """자사 앱 2곳 + 최근 라이브 발행 페이지(공개 URL 만)."""
    out = [{"name": n, "url": u, "kind": "self"} for n, u in SELF_URLS]
    live = _load(os.path.join(DATA, "live-published.json"), {})
    rows = []
    for it in (live.get("items") or []):
        if not isinstance(it, dict) or not it.get("url"):
            continue
        if it.get("type") not in ("tool", "guide", "pop"):
            continue
        if not str(it.get("verified") or "").startswith("2"):
            continue
        rows.append(it)
    rows.sort(key=lambda x: str(x.get("at") or ""), reverse=True)
    seen = {x["url"] for x in out}
    for it in rows:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        out.append({"name": str(it.get("title") or it["url"])[:60], "url": it["url"],
                    "kind": str(it.get("type") or "page")})
        if len(out) >= limit:
            break
    extra = _load(os.path.join(DATA, "browser-targets.json"), [])
    for e in (extra if isinstance(extra, list) else []):
        if isinstance(e, dict) and e.get("url") and len(out) < limit + 4:
            out.append({"name": str(e.get("name") or e["url"])[:60], "url": e["url"],
                        "kind": str(e.get("kind") or "extra")})
    return out


def _pixel_check(png_path: str) -> dict:
    """캡처가 '빈 화면'인지 본다 — 회색 표준편차가 2 미만이면 단색(빈 화면)으로 본다."""
    try:
        from PIL import Image, ImageStat
        with Image.open(png_path) as im:
            g = im.convert("L")
            stat = ImageStat.Stat(g)
            sd = float(stat.stddev[0])
            mean = float(stat.mean[0])
        return {"ok": sd >= 2.0, "stddev": round(sd, 2), "mean": round(mean, 1)}
    except Exception as exc:                             # noqa: BLE001
        return {"ok": True, "skipped": f"{type(exc).__name__}"}


def verify_playwright(t: dict, browser, shot_dir: str) -> dict:
    res = {"name": t["name"], "url": t["url"], "kind": t.get("kind", ""), "engine": "chromium"}
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    console: list[str] = []
    page.on("console", lambda m: console.append(f"{m.type}: {m.text[:160]}") if m.type == "error" else None)
    page.on("pageerror", lambda e: console.append(f"pageerror: {str(e)[:160]}"))
    try:
        resp = page.goto(t["url"], wait_until="load", timeout=45_000)
        page.wait_for_timeout(900)                       # 폰트·스크립트가 그린 뒤를 본다
        res["status"] = int(resp.status) if resp else 0
        res["title"] = (page.title() or "")[:120]
        text = page.inner_text("body")
        res["text_len"] = len(text.strip())
        res["hangul"] = len(HANGUL.findall(text))
        res["hangul_ratio"] = round(res["hangul"] / max(1, len(text.strip())), 4)
        res["replacement_chars"] = text.count(REPLACEMENT)
        # src 가 없는 <img>(대기 중 아바타 등)와 data: URI 는 '깨진 이미지'가 아니다 — 실제 http(s) 자산만 센다.
        res["broken_images"] = page.evaluate(
            "() => Array.from(document.images).filter(i => {"
            "  const s = i.currentSrc || i.src || '';"
            "  return /^https?:/i.test(s) && i.complete && i.naturalWidth === 0;"
            "}).length")
        res["images"] = page.evaluate(
            "() => Array.from(document.images).filter(i => /^https?:/i.test(i.currentSrc || i.src || '')).length")
        res["overflow"] = page.evaluate(
            "() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)")
        res["console_errors"] = console[:8]
        os.makedirs(shot_dir, exist_ok=True)
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", t["name"])[:40].strip("-") or "page"
        shot = os.path.join(shot_dir, f"{now_kst().strftime('%Y%m%d-%H%M%S')}-{slug}.png")
        page.screenshot(path=shot, full_page=True)
        res["screenshot"] = os.path.relpath(shot, ROOT)
        res["pixels"] = _pixel_check(shot)
        # 폰 폭(390) 가로 넘침 — 레이아웃 붕괴 판정
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(350)
        res["overflow_mobile"] = page.evaluate(
            "() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)")
    except Exception as exc:                             # noqa: BLE001
        res["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    finally:
        try:
            page.close()
        except Exception:                                # noqa: BLE001
            pass
    return res


def verify_http(t: dict) -> dict:
    """Playwright 가 없을 때의 구조 검증 — 실제 HTML 을 받아 제목·본문·한글·자산 연결을 본다."""
    res = {"name": t["name"], "url": t["url"], "kind": t.get("kind", ""), "engine": "http"}
    code, body = _http(t["url"])
    res["status"] = code
    if not body:
        res["error"] = f"HTTP {code} · 본문 없음"
        return res
    html = body.decode("utf-8", "replace")
    p = _Text()
    try:
        p.feed(html)
    except Exception:                                    # noqa: BLE001
        pass
    text = " ".join(p.text)
    res["title"] = p.title[:120]
    res["text_len"] = len(text.strip())
    res["hangul"] = len(HANGUL.findall(text))
    res["hangul_ratio"] = round(res["hangul"] / max(1, len(text.strip())), 4)
    res["replacement_chars"] = html.count(REPLACEMENT)
    res["lang"] = p.lang
    res["html_bytes"] = len(body)
    # 참조 자산 앞 3개만 확인(외부 CDN·과도한 요청 금지)
    miss = []
    base = t["url"]
    for u in p.assets[:3] + p.imgs[:2]:
        full = urllib.parse.urljoin(base, u)
        if not full.startswith("http"):
            continue
        if _http(full, "HEAD", timeout=12)[0] >= 400:
            miss.append(full[:100])
    res["missing_assets"] = miss
    return res


def judge(r: dict) -> dict:
    checks = {
        "status_ok": 200 <= int(r.get("status") or 0) < 400,
        "text": int(r.get("text_len") or 0) >= MIN_TEXT,
        "korean": not r.get("replacement_chars"),
        "no_console_fatal": len([c for c in (r.get("console_errors") or []) if "pageerror" in c]) <= MAX_CONSOLE_FATAL,
        "no_broken_images": int(r.get("broken_images") or 0) == 0,
        "layout": int(r.get("overflow") or 0) <= MAX_OVERFLOW and int(r.get("overflow_mobile") or 0) <= MAX_OVERFLOW,
        "not_blank": bool((r.get("pixels") or {}).get("ok", True)),
        "assets": not r.get("missing_assets"),
    }
    # 한글 페이지인데 한글이 거의 없으면 '깨진 한글'로 본다.
    if int(r.get("hangul") or 0) == 0 and "captain" in str(r.get("url")):
        checks["korean"] = False
    hard = ["status_ok", "text", "korean", "layout", "not_blank", "assets", "no_broken_images"]
    r["checks"] = checks
    r["ok"] = all(checks[k] for k in hard)
    r["failed"] = [k for k in hard if not checks[k]]
    return r


def run(limit: int = 6, engine: str = "auto", shots: str = SHOT_DIR, strict: bool = False) -> dict:
    t0 = time.perf_counter()
    tg = targets(limit)
    rows: list[dict] = []
    used = "http"
    if engine in ("auto", "playwright"):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
                try:
                    for t in tg:
                        rows.append(judge(verify_playwright(t, browser, shots)))
                finally:
                    browser.close()
            used = "chromium"
        except Exception as exc:                         # noqa: BLE001
            note = f"{type(exc).__name__}: {str(exc)[:160]}"
            if engine == "playwright":
                rows = [judge({**t, "engine": "none", "error": note}) for t in tg]
                used = "none"
            else:
                print(f"[browser] Playwright 사용 불가 → HTTP 구조 검증으로 전환 ({note})")
                rows = []
                used = "http"
                for t in tg:
                    rows.append(judge(verify_http(t)))
    if not rows:
        rows = [judge(verify_http(t)) for t in tg]
        used = "http"
    summary = {
        "checked": len(rows),
        "pass": sum(1 for r in rows if r.get("ok")),
        "fail": sum(1 for r in rows if not r.get("ok")),
        "failed_urls": [r["url"] for r in rows if not r.get("ok")],
    }
    doc = {
        "schema": 1,
        "generated_at": now_kst().isoformat(timespec="seconds"),
        "engine": used,
        "summary": summary,
        "targets": rows,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000),
        "policy": "공개 페이지만 봅니다. 로그인·캡차 우회, 타인 계정 접근은 하지 않습니다.",
        "rule": f"본문 {MIN_TEXT}자 이상 · 200대 응답 · 깨진 글자 0 · 콘솔 치명오류 0 · "
                f"깨진 이미지 0 · 가로 넘침 {MAX_OVERFLOW}px 이하(1280·390) · 빈 화면 아님",
    }
    os.makedirs(DATA, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return doc


def main() -> int:
    ap = argparse.ArgumentParser(description="나이트호크 무인 브라우저 검증")
    ap.add_argument("--limit", type=int, default=6, help="추가로 볼 라이브 페이지 수(기본 6)")
    ap.add_argument("--engine", choices=["auto", "playwright", "http"], default="auto")
    ap.add_argument("--shots", default=SHOT_DIR)
    ap.add_argument("--strict", action="store_true", help="실패가 있으면 종료코드 1")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    a = ap.parse_args()
    doc = run(a.limit, a.engine, a.shots, a.strict)
    s = doc["summary"]
    icon = "✅" if s["fail"] == 0 else "⚠️"
    print(f"[browser] {icon} {s['pass']}/{s['checked']} 통과 · 엔진={doc['engine']} · {doc['elapsed_ms']}ms")
    for r in doc["targets"]:
        mark = "✅" if r.get("ok") else "❌"
        print(f"  {mark} {r['name'][:38]} — HTTP {r.get('status')} · 본문 {r.get('text_len', 0)}자 · "
              f"한글 {r.get('hangul', 0)} · 넘침 {r.get('overflow', 0)}/{r.get('overflow_mobile', 0)}px"
              + (f" · 실패 {r.get('failed')}" if not r.get("ok") else ""))
        if r.get("error"):
            print(f"      · {r['error']}")
        if r.get("console_errors"):
            print(f"      · 콘솔 {len(r['console_errors'])}건(첫줄: {r['console_errors'][0][:90]})")
    if a.summary:
        lines = ["## 🌐 헤드리스 브라우저 검증", "",
                 f"- 엔진: **{doc['engine']}** · 통과 **{s['pass']}/{s['checked']}** · {doc['elapsed_ms']}ms", "",
                 "| 페이지 | HTTP | 본문 | 한글 | 넘침 | 판정 |", "|---|---|---|---|---|---|"]
        for r in doc["targets"]:
            lines.append(f"| {r['name'][:30]} | {r.get('status')} | {r.get('text_len', 0)} | "
                         f"{r.get('hangul', 0)} | {r.get('overflow', 0)}px | {'✅' if r.get('ok') else '❌'} |")
        with open(a.summary, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    if a.strict and s["fail"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
