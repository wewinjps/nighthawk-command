#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""이미 올라간 영문 Blogger 글에 '스토어 링크 블록'을 덧붙인다(2026-12-13 대표 지시).

왜: 대표가 "모든 발행 본문에 실제 결제·스토어 링크(Gumroad·크티·마플샵)를 빠짐없이" 요구했는데,
    세 편은 그 블록이 생기기 전에 발행됐다. 글을 지우고 다시 올리면 주소·색인이 깨지므로
    posts.byPath 로 찾아 content 뒤에 블록을 붙인다(patch).

키: BLOGGER_BLOG_ID · GOOGLE_OAUTH_TOKEN (GitHub Secrets, blogger scope 필요)
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
import urllib.error
import urllib.parse
import urllib.request

API = "https://www.googleapis.com/blogger/v3/blogs/{blog}/posts"
PATHS = [
    "/2026/12/the-january-price-reset-12-line.html",
    "/2026/12/two-ledgers-one-wallet-splitting.html",
    "/2026/12/the-friday-25-weekly-review-that-fits.html",
]
BLOCK = (
    "\n<hr>\n<h3>Where to get the tools</h3>\n"
    "<p>The trackers and checklists that go with these posts are here:</p>\n<ul>\n"
    '<li>Ebooks and templates (Gumroad): <a href="https://moneyarchivelab.gumroad.com">moneyarchivelab.gumroad.com</a></li>\n'
    '<li>Korean shop (Ctee): <a href="https://ctee.kr/place/moneyarchivelab">ctee.kr/place/moneyarchivelab</a></li>\n'
    '<li>Korean shop (Marpple): <a href="https://marpple.shop/kr/moneyarchivelab">marpple.shop/kr/moneyarchivelab</a></li>\n'
    '<li>All links in one place: <a href="https://litt.ly/moneyarchivelab">litt.ly/moneyarchivelab</a></li>\n'
    '<li>Free calculators and comparison hub: '
    '<a href="https://wewinjps.github.io/nighthawk-command/deals.html">deals.html</a></li>\n</ul>\n'
    "<p><em>Affiliate disclosure: this post may contain affiliate links; we may earn a commission "
    "at no extra cost to you.</em></p>\n"
)


def call(url: str, token: str, method: str = "GET", body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": "Bearer " + token,
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8", "ignore") or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode("utf-8", "ignore")[:300]}
    except Exception as exc:                                # noqa: BLE001
        return 0, {"error": f"{type(exc).__name__}: {exc}"}


def main() -> int:
    blog = (os.environ.get("BLOGGER_BLOG_ID") or "").strip()
    token = (os.environ.get("GOOGLE_OAUTH_TOKEN") or "").strip()
    if not (blog and token):
        print(json.dumps({"ok": False, "why": "키 없음(BLOGGER_BLOG_ID·GOOGLE_OAUTH_TOKEN)"}))
        return 0
    out = []
    for path in PATHS:
        st, post = call(f"{API.format(blog=blog)}/byPath?path={urllib.parse.quote(path)}", token)
        if st != 200:
            out.append({"path": path, "step": "byPath", "status": st, "error": str(post)[:200]})
            continue
        pid = post.get("id", "")
        content = post.get("content", "") or ""
        if "moneyarchivelab.gumroad.com" in content:
            out.append({"path": path, "step": "skip", "why": "이미 스토어 링크 있음", "ok": True})
            continue
        st2, res = call(f"{API.format(blog=blog)}/{pid}", token, "PATCH",
                        {"content": content + BLOCK})
        out.append({"path": path, "post_id": pid, "status": st2,
                    "ok": st2 == 200, "error": "" if st2 == 200 else str(res)[:200]})
    summary = {"ok": all(x.get("ok") for x in out), "results": out}
    # 결과를 data/ 에 남긴다 — 다음 회차·피클이 '무엇이 붙었는지'를 로그 없이도 확인한다.
    try:
        import os as _os
        _path = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
                              "data", "blogger-patch.json")
        with open(_path, "w", encoding="utf-8") as f:
            json.dump({**summary, "patched_at": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")},
                      f, ensure_ascii=False, indent=1)
            f.write("\n")
    except Exception:                                      # noqa: BLE001
        pass
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
