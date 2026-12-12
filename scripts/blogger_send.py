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
LOG = os.path.join(ROOT, "data", "blogger-send.json")
DAILY_CAP = 2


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    addr = (os.environ.get("BLOGGER_POST_EMAIL") or "").strip()
    if not addr:
        print("BLOGGER_POST_EMAIL 없음(vault 값) — 중단", file=sys.stderr)
        return 2

    log = load(LOG, {"schema": 1, "days": {}, "items": []})
    today = now().strftime("%Y-%m-%d")
    if int((log.get("days") or {}).get(today, 0)) >= DAILY_CAP:
        print(f"오늘 이미 {DAILY_CAP}건 발행 — 상한(도배 금지)으로 중단")
        return 0

    sent = {i.get("id") for i in log.get("items", []) if i.get("ok")}
    c = load(CONTENT, {})
    cands = [x for x in (c.get("items") or [])
             if x.get("category") == "content" and len(x.get("body") or "") >= 1200 and x.get("id") not in sent]
    cands.sort(key=lambda x: -len(x.get("body") or ""))
    if not cands:
        print("발행감 없음(이미 다 나갔거나 본문이 짧음)")
        return 0
    item = cands[0]

    import publish_adapters as PA
    post = PA.finalize(item["body"], item.get("title", ""), PA.DEALS)
    html = html_of(post["body"])
    title = post["title"][:150]

    print(f"제목: {title}")
    print(f"본문: {len(post['body'])}자 · 받는 곳: {addr[:6]}…@blogger.com")
    if args.dry:
        return 0

    tmpdir = os.path.join(ROOT, "data", "_outbox")
    os.makedirs(tmpdir, exist_ok=True)
    body_path = os.path.join(tmpdir, "blogger_body.html")
    with open(body_path, "w", encoding="utf-8") as f:
        f.write(html)
    to = f"wewinjps.{addr}@blogger.com"
    r = subprocess.run(["gog", "gmail", "send", "--to", to, "--subject", title, "--body-file", body_path],
                       capture_output=True, text=True, timeout=120)
    ok = r.returncode == 0 and '"ok": true' in (r.stdout or "")
    log.setdefault("items", []).insert(0, {"at": now().isoformat(timespec="seconds"), "id": item.get("id"),
                                          "title": title, "ok": ok, "error": (r.stderr or r.stdout or "")[:200]})
    log["items"] = log["items"][:200]
    if ok:
        log.setdefault("days", {})[today] = int((log.get("days") or {}).get(today, 0)) + 1
    log["updated_at"] = now().isoformat(timespec="seconds")
    save(LOG, log)
    print("발행 완료 — 10분 안에 나이트호크가 피드로 확인해 '실제 게시 완료'에 반영됩니다" if ok else f"실패: {(r.stderr or '')[:200]}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
