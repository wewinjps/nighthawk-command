#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Playwright 자동 로그인·폼 입력·업로드·제출 워커 (골격 + 안전장치).

무엇을 하는가 (2026-12-13 대표 지시: "다른 체계를 써서라도 안 되는 기능까지 업글")
  피클(사람)이 하던 '로그인 → 글쓰기 → 파일 업로드 → 제출'의 마지막 단계를 **공식 브라우저 자동화**로
  끝낼 수 있게 한다. 작업은 JSON 명세(data/playwright-tasks/*.json)로 받고, 자격증명은
  **환경변수(GitHub Actions Encrypted Secrets)** 에서만 읽는다 — 저장소·로그에 값이 남지 않는다.

안전장치(자동화가 조용히 넘어가지 않는다)
  ① CAPTCHA·OTP·2단계 인증 문구가 화면에 보이면 **즉시 중단**하고 스크린샷 + 인계 사유를 남긴다.
  ② 로그인 실패는 1회만 시도한다(반복 시도 = 계정 잠금·자동화 탐지).
  ③ 결제·구독·삭제 버튼은 누르지 않는다(명세에 approval_required 로 표시된 단계는 실행 전 확인).
  ④ --dry-run 이 기본값: 로그인 화면까지 열고 **필드 목록만** 보고한다(자격증명 입력은 --live 에서만).

명세 형식(data/playwright-tasks/example.json)
  {
    "id": "example",
    "start_url": "https://example.com/login",
    "credentials": {"user": "SITE_USER", "pass": "SITE_PASS"},   // 환경변수 '이름'
    "captcha_markers": ["captcha", "보안문자", "자동입력 방지"],
    "otp_markers": ["인증번호", "OTP", "2단계"],
    "steps": [
      {"action": "fill", "target": "#id", "value": "${user}"},
      {"action": "fill", "target": "#pw", "value": "${pass}"},
      {"action": "click", "target": "button[type=submit]"},
      {"action": "fill", "target": "textarea[name=title]", "value": "테스트 제목"},
      {"action": "upload", "target": "input[type=file]", "path": "assets/social/sample.jpg"},
      {"action": "click", "target": "#submit"}
    ]
  }

사용
    python3 scripts/playwright_worker.py --spec data/playwright-tasks/example.json --dry-run
    python3 scripts/playwright_worker.py --list
    python3 scripts/playwright_worker.py --spec ... --live      # GitHub Actions + 자격증명 있을 때만

결과: data/playwright-runs.json (최근 20건) · 스크린샷 data/_outbox/playwright/{id}-{시각}.png
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
TASKS = os.path.join(DATA, "playwright-tasks")
OUT = os.path.join(DATA, "_outbox", "playwright")
RUNS = os.path.join(DATA, "playwright-runs.json")
KST = timezone(timedelta(hours=9))

DEFAULT_CAPTCHA = ["captcha", "recaptcha", "hcaptcha", "보안문자", "자동입력 방지", "로봇이 아닙니다", "i'm not a robot"]
DEFAULT_OTP = ["인증번호", "인증 코드", "otp", "2단계", "two-factor", "verification code", "휴대폰 인증"]


def now_kst() -> datetime:
    return datetime.now(KST)


def _save_run(rec: dict) -> None:
    hist = []
    try:
        hist = (json.load(open(RUNS, encoding="utf-8")) or {}).get("items") or []
    except Exception:                             # noqa: BLE001
        hist = []
    hist = ([rec] + hist)[:20]
    os.makedirs(DATA, exist_ok=True)
    json.dump({"schema": 1, "updated_at": now_kst().isoformat(timespec="seconds"),
               "note": "Playwright 워커 실행 기록. 비밀번호·토큰 값은 저장하지 않는다.",
               "items": hist}, open(RUNS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _interp(value: str, creds: dict) -> str:
    """${user} 같은 자리표시자를 환경변수 값으로 바꾼다(값은 반환만, 로그 금지)."""
    def sub(m):
        k = m.group(1)
        return str(creds.get(k) or "")
    return re.sub(r"\$\{([A-Za-z0-9_]+)\}", sub, str(value or ""))


def load_spec(path: str) -> dict:
    spec = json.load(open(path, encoding="utf-8"))
    spec.setdefault("steps", [])
    spec.setdefault("captcha_markers", DEFAULT_CAPTCHA)
    spec.setdefault("otp_markers", DEFAULT_OTP)
    return spec


def _stop_reason(page, spec: dict) -> str:
    try:
        body = (page.inner_text("body") or "").lower()
    except Exception:                             # noqa: BLE001
        return ""
    for m in spec.get("captcha_markers") or []:
        if m.lower() in body:
            return "captcha: " + m
    for m in spec.get("otp_markers") or []:
        if m.lower() in body:
            return "otp: " + m
    return ""


def run(spec: dict, *, live: bool = False, headless: bool = True, timeout: int = 25000) -> dict:
    """명세 1건 실행. playwright 가 없으면 skipped(설치 없이도 CI·로컬이 멈추지 않는다)."""
    rec = {"at": now_kst().isoformat(timespec="seconds"), "id": spec.get("id") or "task",
           "start_url": spec.get("start_url", ""), "live": bool(live),
           "ok": False, "stopped": "", "steps": [], "fields": [], "screenshot": ""}
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:                      # noqa: BLE001
        rec["skipped"] = f"playwright 미설치 — {type(exc).__name__}"
        return rec
    creds = {k: os.environ.get(str(v), "") for k, v in (spec.get("credentials") or {}).items()}
    missing = [k for k, v in (spec.get("credentials") or {}).items() if not os.environ.get(str(v))]
    if live and missing:
        rec["skipped"] = "자격증명 없음(환경변수): " + ", ".join(sorted(spec["credentials"][k] for k in missing))
        return rec
    os.makedirs(OUT, exist_ok=True)
    shot = os.path.join(OUT, f"{rec['id']}-{now_kst().strftime('%Y%m%d-%H%M%S')}.png")
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=headless, args=["--no-sandbox"])
        except Exception as exc:                  # noqa: BLE001 - 브라우저 실행 실패(라이브러리·환경)
            rec["skipped"] = f"브라우저 실행 실패 — {type(exc).__name__}: {str(exc)[:120]}"
            return rec
        ctx = browser.new_context(locale="ko-KR", viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        page.set_default_timeout(timeout)
        try:
            page.goto(spec["start_url"], wait_until="domcontentloaded")
            # 필드 목록 — 드라이런 보고용(값은 절대 읽지 않는다)
            rec["fields"] = page.evaluate("""() => Array.from(document.querySelectorAll('input,textarea,select,button[type=submit]')).slice(0,40).map(el => ({
                tag: el.tagName.toLowerCase(), type: el.type || '', name: el.name || '', id: el.id || '',
                ph: el.placeholder || '', label: (el.labels && el.labels[0] && el.labels[0].innerText || '').trim().slice(0,40)
            }))""")
            rec["title"] = page.title()
            stop = _stop_reason(page, spec)
            if stop:
                rec["stopped"] = stop
            else:
                for i, st in enumerate(spec.get("steps") or []):
                    action = str(st.get("action") or "").lower()
                    target = _interp(st.get("target") or "", creds)
                    step_rec = {"i": i, "action": action, "target": target, "ok": False}
                    if action in ("fill", "type"):
                        if not live:
                            step_rec["ok"] = True
                            step_rec["dry"] = True
                        else:
                            page.fill(target, _interp(st.get("value") or "", creds))
                            step_rec["ok"] = True
                    elif action == "click":
                        if not live:
                            step_rec["ok"] = True
                            step_rec["dry"] = True
                        else:
                            if st.get("approval_required") and os.environ.get("PW_ALLOW_APPROVAL") != "1":
                                step_rec["blocked"] = "승인 필요 단계(PW_ALLOW_APPROVAL=1 없이는 누르지 않음)"
                            else:
                                page.click(target)
                                page.wait_for_timeout(int(st.get("wait_ms") or 800))
                                step_rec["ok"] = True
                    elif action == "upload":
                        path = os.path.join(ROOT, _interp(st.get("path") or "", creds))
                        if not live:
                            step_rec["ok"] = True
                            step_rec["dry"] = True
                        elif not os.path.exists(path):
                            step_rec["error"] = "파일 없음: " + path
                        else:
                            page.set_input_files(target, path)
                            step_rec["ok"] = True
                    elif action == "goto":
                        if live:
                            page.goto(target, wait_until="domcontentloaded")
                        step_rec["ok"] = True
                    elif action == "wait":
                        page.wait_for_timeout(int(st.get("ms") or 1000))
                        step_rec["ok"] = True
                    else:
                        step_rec["error"] = "알 수 없는 action: " + action
                    rec["steps"].append(step_rec)
                    stop = _stop_reason(page, spec)
                    if stop:
                        rec["stopped"] = stop
                        break
                    if step_rec.get("blocked"):
                        rec["stopped"] = step_rec["blocked"]
                        break
            page.screenshot(path=shot, full_page=False)
            rec["screenshot"] = os.path.relpath(shot, ROOT)
            rec["final_url"] = page.url
            rec["ok"] = not rec["stopped"] and all(s.get("ok") for s in rec["steps"]) if rec["steps"] else not rec["stopped"]
        except Exception as exc:                  # noqa: BLE001 - 실패는 기록하고 안전하게 끝낸다
            rec["error"] = f"{type(exc).__name__}: {exc}"[:400]
            try:
                page.screenshot(path=shot, full_page=False)
                rec["screenshot"] = os.path.relpath(shot, ROOT)
            except Exception:                     # noqa: BLE001
                pass
        finally:
            try:
                ctx.close(); browser.close()
            except Exception:                     # noqa: BLE001
                pass
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description="Playwright 로그인·폼·업로드·제출 워커")
    ap.add_argument("--spec", default="")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--live", action="store_true", help="실제 입력·클릭(기본은 드라이런)")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--all", action="store_true", help="data/playwright-tasks/*.json 전부(Dry-run)")
    args = ap.parse_args()

    if args.list or not (args.spec or args.all):
        files = sorted(glob.glob(os.path.join(TASKS, "*.json")))
        print("작업 명세 " + str(len(files)) + "건:")
        for f in files:
            try:
                s = json.load(open(f, encoding="utf-8"))
                print(f"  · {os.path.basename(f)} — {s.get('id')} · {s.get('start_url')}")
            except Exception:                     # noqa: BLE001
                print(f"  · {os.path.basename(f)} — (읽기 실패)")
        return 0

    specs = ([args.spec] if args.spec else
             sorted(glob.glob(os.path.join(TASKS, "*.json"))))
    rc = 0
    for sp in specs:
        spec = load_spec(sp)
        rec = run(spec, live=bool(args.live), headless=not args.headed)
        if not args.live:
            _save_run(dict(rec, mode="dry-run"))
        else:
            _save_run(dict(rec, mode="live"))
        print(json.dumps({k: rec.get(k) for k in ("id", "ok", "stopped", "skipped", "error", "title",
                                                  "final_url", "screenshot", "fields") if rec.get(k)},
                         ensure_ascii=False, indent=1)[:2500])
        if not rec.get("ok") and not rec.get("skipped"):
            rc = 1
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
