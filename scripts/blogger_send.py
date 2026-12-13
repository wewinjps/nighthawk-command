#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Blogger 실제 발행기 — 오늘 생산물 중 아직 외부로 안 나간 글 1건을 골라
mail-to-blogger 주소로 보낸다. 보내고 나면 나이트호크 회차(10분마다)가
공개 피드를 읽어 `📮 실제 게시 완료` 카운트를 자동으로 올린다.

왜 메일인가
  Blogger API 는 OAuth 토큰이 필요한데, 무료 OAuth 놀이터 토큰은 7일 만료다.
  mail-to-blogger 는 **비밀 주소 하나**로 즉시 게시되므로 만료·갱신이 없다(0원).

키·비밀
  주소는 이 파일에 없다. 환경변수 `BLOGGER_POST_EMAIL`(=주소 앞부분, vault 보관)만 읽는다.
  Gmail 발송은 이 작업환경의 `gog`(사용자 본인 계정 연결)를 그대로 쓴다 — 새 비밀번호 0건.

사용
    python3 scripts/blogger_send.py --dry     # 무엇을 보낼지만 확인
    python3 scripts/blogger_send.py           # 실제 발행(하루 2건 상한)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
CONTENT = os.path.join(ROOT, "data", "auto-content.json")
EN_QUEUE = os.path.join(ROOT, "data", "en-blog-queue.json")     # 영문 전용 원고(대표 승인 2026-12-13)
LOG = os.path.join(ROOT, "data", "blogger-send.json")


def daily_cap() -> int:
    """하루 상한은 platform_rate_guard 한 곳에서만 온다(Blogger 4 · 대표 승인 2026-12-13)."""
    try:
        import platform_rate_guard as G
        return int(G.cap("blogger").get("daily") or 2)
    except Exception:                                      # noqa: BLE001
        return 2


def now() -> datetime:
    return datetime.now(KST)


def load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                      # noqa: BLE001
        return d


def save(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(o, f, ensure_ascii=False, indent=2)
        f.write("\n")


def html_of(md: str) -> str:
    out = ["<div style='line-height:1.75;font-size:16px'>"]
    for block in md.split("\n\n"):
        b = block.strip()
        if not b:
            continue
        if b.startswith("**") and b.endswith("**") and b.count("**") == 2:
            out.append("<h3>" + b.strip("*") + "</h3>")
        elif b == "---":
            out.append("<hr style='border:0;border-top:1px solid #ddd;margin:28px 0'>")
        elif b.startswith(">"):
            # 제휴 고지 같은 인용 블록 — '>' 를 그대로 찍지 않고 작은 글씨로 내보낸다.
            quote = " ".join(line.lstrip("> ").strip() for line in b.splitlines() if line.strip())
            out.append("<p style='font-size:13px;color:#777'>" + quote + "</p>")
        elif b.startswith("|"):
            rows = [r for r in b.splitlines() if r.strip().startswith("|")]
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
            cells = [c for c in cells if not all(set(x) <= set("-: ") for x in c)]
            if cells:
                head, body = cells[0], cells[1:]
                t = ["<table border='1' cellspacing='0' cellpadding='6' style='border-collapse:collapse'>"]
                t.append("<tr>" + "".join(f"<th>{c}</th>" for c in head) + "</tr>")
                for r in body:
                    t.append("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>")
                t.append("</table>")
                out.append("".join(t))
        else:
            b = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", b)
            out.append("<p>" + b.replace("\n", "<br>") + "</p>")
    out.append("</div>")
    return "\n".join(out)


def hangul_ratio(text: str) -> float:
    """한글 글자 비율 — 영문 블로그에 한국어 글이 섞이는 것을 막는 기준(2026-12-13 지시)."""
    chars = [c for c in str(text or "") if not c.isspace()]
    if not chars:
        return 0.0
    ko = sum(1 for c in chars if "가" <= c <= "힣")
    return ko / len(chars)


def is_english(text: str, limit: float = 0.06) -> bool:
    """영문 전용 기준 — 한글 비율 6% 미만이면 영어 글. (제목·소제목 정도의 한글은 허용하지 않는다)"""
    return hangul_ratio(text) < limit


def send_one(item: dict, target_addr: str, target_lang: str, log: dict, today: str) -> dict:
    """1건을 메일로 보낸다(게시 자체는 Blogger 가 한다). 성공·실패를 로그에 남긴다."""
    import publish_adapters as PA
    post = PA.finalize(item["body"], item.get("title", ""), PA.DEALS)
    title = post["title"][:150]
    html = html_of(post["body"])

    print(f"제목: {title}")
    print(f"언어: {target_lang} · 본문: {len(post['body'])}자 · 받는 곳: {target_addr[:6]}…@blogger.com")

    tmpdir = os.path.join(ROOT, "data", "_outbox")
    os.makedirs(tmpdir, exist_ok=True)
    body_path = os.path.join(tmpdir, "blogger_body.html")
    with open(body_path, "w", encoding="utf-8") as f:
        f.write(html)
    # 2026-12-14 수정: HTML 본문을 평문(--body-file)으로만 보내면 Blogger 가 태그를
    # 이스케이프해 글에 <p> 같은 문자열이 그대로 찍힌다. HTML 파트를 함께 보내야
    # Blogger 가 서식대로 렌더링한다. 평문 파트는 태그를 걷어낸 대체본으로 채운다.
    text_path = os.path.join(tmpdir, "blogger_body.txt")
    plain = re.sub(r"<[^>]+>", "", html)
    plain = re.sub(r"\n{3,}", "\n\n", plain).strip()
    with open(text_path, "w", encoding="utf-8") as f:
        f.write(plain)
    to = f"wewinjps.{target_addr}@blogger.com"
    r = subprocess.run(["gog", "gmail", "send", "--to", to, "--subject", title,
                        "--body-file", text_path, "--body-html-file", body_path],
                       capture_output=True, text=True, timeout=120)
    ok = r.returncode == 0 and '"ok": true' in (r.stdout or "")
    log.setdefault("items", []).insert(0, {"at": now().isoformat(timespec="seconds"), "id": item.get("id"),
                                          "title": title, "ok": ok, "lang": target_lang,
                                          "hangul": round(hangul_ratio(f"{item.get('title','')} {item.get('body','')}"), 3),
                                          "error": ("" if ok else (r.stderr or r.stdout or ""))[:200]})
    log["items"] = log["items"][:200]
    if ok:
        log.setdefault("days", {})[today] = int((log.get("days") or {}).get(today, 0)) + 1
    log["updated_at"] = now().isoformat(timespec="seconds")
    save(LOG, log)
    return {"ok": ok, "title": title, "error": (r.stderr or r.stdout or "")[:200]}


def sync_published(timeout_s: int = 180) -> dict:
    """보낸 글이 공개 피드에 뜰 때까지 기다렸다가 실제 URL·완료 기록을 남긴다."""
    import time
    import external_publish as EP
    deadline = time.time() + timeout_s
    found: list = []
    while time.time() < deadline:
        try:
            r = EP.sync_blogger()
        except Exception as exc:                           # noqa: BLE001
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:160]}
        if r.get("new"):
            found += r["new"]
            break
        time.sleep(20)
    return {"ok": True, "new": found}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--max", type=int, default=1, help="이번 실행에서 보낼 최대 건수(한도·간격 안에서만)")
    ap.add_argument("--sync", action="store_true", help="보낸 뒤 공개 피드로 실제 URL·완료 기록 확인")
    ap.add_argument("--sync-wait", type=int, default=180, help="피드 확인 대기(초)")
    args = ap.parse_args()
    cap = daily_cap()

    addr = (os.environ.get("BLOGGER_POST_EMAIL") or "").strip()
    if not addr:
        print("BLOGGER_POST_EMAIL 없음(vault 값) — 중단", file=sys.stderr)
        return 2
    addr_ko = (os.environ.get("BLOGGER_POST_EMAIL_KO") or "").strip()   # 한국어 전용 블로그(있으면)

    log = load(LOG, {"schema": 1, "days": {}, "items": []})
    today = now().strftime("%Y-%m-%d")
    if int((log.get("days") or {}).get(today, 0)) >= cap:
        print(f"오늘 이미 {cap}건 발행 — 상한(도배 금지)으로 중단")
        return 0

    sent = {i.get("id") for i in log.get("items", []) if i.get("ok")}
    c = load(CONTENT, {})
    eq = load(EN_QUEUE, {})
    pool = list(eq.get("items") or []) + list(c.get("items") or [])   # 영문 원고를 먼저 쓴다
    cands = [x for x in pool
             if x.get("category") == "content" and len(x.get("body") or "") >= 1200
             and x.get("id") not in sent and str(x.get("id") or "") not in sent]
    if not cands:
        print("발행감 없음(이미 다 나갔거나 본문이 짧음)")
        return 0
    # ── 언어별 분리 발행(2026-12-13 대표 지시) ────────────────────────────────
    #   영문 블로그(moneyarchivelab.blogspot.com)에는 100% 영문 글만. 한국어 글은 한국어 블로그
    #   (BLOGGER_POST_EMAIL_KO)로 보내고, 그 주소가 없으면 발행하지 않고 사유를 남긴다.
    eng = [x for x in cands if is_english(f"{x.get('title', '')} {x.get('body', '')}")]
    kor = [x for x in cands if not is_english(f"{x.get('title', '')} {x.get('body', '')}")]
    if not eng:
        if addr_ko:
            eng = []
        else:
            skipped = [{"id": x.get("id"), "title": (x.get("title") or "")[:60],
                        "why": "한국어 글 — 영문 블로그 발행 금지(한국어 블로그 주소 미설정)"} for x in kor[:5]]
            log["skipped"] = (log.get("skipped") or [])[-50:] + skipped
            log["updated_at"] = now().isoformat(timespec="seconds")
            save(LOG, log)
            print(f"발행감 없음 — 영문 글 0건 · 한국어 글 {len(kor)}건은 영문 블로그에 보내지 않음(사유 기록)")
            return 0

    results = []
    for _ in range(max(1, int(args.max))):
        # 상한·간격은 platform_rate_guard 한 곳에서 판정한다(Blogger 60분 간격).
        try:
            import platform_rate_guard as G
            verdict = G.check("blogger")
            if not verdict.get("ok"):
                print(f"[blogger] 중단 — {verdict.get('reason')}")
                results.append({"ok": False, "why": verdict.get("reason")})
                break
        except Exception as exc:                           # noqa: BLE001
            print(f"[blogger] 한도 확인 실패(계속): {type(exc).__name__}: {exc}")
        item = eng.pop(0) if eng else (kor.pop(0) if kor else None)
        if item is None:
            print("발행감 소진")
            break
        target_addr = addr if is_english(f"{item.get('title','')} {item.get('body','')}") else addr_ko
        target_lang = "en" if target_addr == addr else "ko"
        if args.dry:
            print(f"[dry] {item.get('id')} · {item.get('title')[:70]} · {target_lang} · {len(item.get('body') or '')}자")
            continue
        res = send_one(item, target_addr, target_lang, log, today)
        results.append(dict(res, id=item.get("id")))
        if not res["ok"]:
            print(f"실패: {res['error'][:200]}")
            break
        # 한도 장부에 '보냄'을 즉시 남긴다(간격 계산용). 실제 URL 은 피드 확인 때 채워진다.
        try:
            import platform_rate_guard as G
            G.record("blogger", item.get("id"), res["title"], item.get("body") or "", "",
                     source=item.get("id") or "")
        except Exception as exc:                           # noqa: BLE001
            print(f"[blogger] 한도 장부 기록 실패(계속): {type(exc).__name__}: {exc}")
        print("발행 완료 — 10분 안에 나이트호크가 피드로 확인해 '실제 게시 완료'에 반영됩니다")
    if args.sync and not args.dry and any(r.get("ok") for r in results):
        s = sync_published(args.sync_wait)
        print(json.dumps(s, ensure_ascii=False, indent=1)[:1200])
    return 0 if all(r.get("ok") for r in results) and results else 1


if __name__ == "__main__":
    sys.exit(main())
