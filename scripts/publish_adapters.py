#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""외부 발행 어댑터 (0원 · 키 1회 연결 시 무인 발행).

왜 필요한가
  나이트호크가 만든 글·영상은 지금 GitHub Pages(우리 사이트)까지만 나간다. 대기열 60건은
  사람이 로그인해서 붙여넣어야 외부에 노출된다. 이 파일은 '키만 있으면 사람 손 없이' 그 글을
  외부 채널로 내보내는 어댑터를 한 규격으로 모은다.

원칙(대표 확정)
  · 0원 — 전부 무료 티어/무료 API. 유료 결제·부스트 없음.
  · 키는 저장소에 쓰지 않는다 — 환경변수(또는 GitHub Actions Secrets)에서만 읽는다.
  · 실명·전화·주소 0건, 대가성 고지 포함, 대량 도배 금지(1회 1건·채널별 하루 상한).
  · 중국계 서비스·모델은 쓰지 않는다.
  · 키가 없으면 '대기'로 표시하고 아무 것도 보내지 않는다(조용히 실패하지 않는다).

사용
    python3 scripts/publish_adapters.py --status                # 어댑터별 준비 상태
    python3 scripts/publish_adapters.py --post devto --file x.md --title "..." --tags a,b
    from publish_adapters import ADAPTERS, status
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KST = timezone(timedelta(hours=9))
SITE = "https://wewinjps.github.io/nighthawk-command"
DEALS = SITE + "/deals.html"
STATUS = os.path.join(ROOT, "data", "publish-adapters.json")

DISCLOSURE_KO = "이 글은 제휴 링크를 포함할 수 있으며, 구매 시 일정액의 수수료를 받을 수 있습니다(대가성 고지)."
DISCLOSURE_EN = "This post may contain affiliate links; we may earn a commission at no extra cost to you."


def _env(*names: str) -> str:
    for n in names:
        v = (os.environ.get(n) or "").strip()
        if v:
            return v
    return ""


def _req(url: str, *, method="GET", headers=None, body=None, timeout=25):
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "ignore")
            return r.status, raw
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore")[:400]
    except Exception as exc:                             # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}"


# ── 게시물 마무리(모든 어댑터 공통) ──────────────────────────────────────────
def finalize(md: str, title: str = "", link: str = DEALS) -> dict:
    body = str(md or "").strip()
    if DISCLOSURE_KO not in body:
        body += f"\n\n---\n\n> {DISCLOSURE_KO}\n>\n> {DISCLOSURE_EN}\n"
    if link and link not in body:
        body += f"\n\n참고 링크: {link}\n"
    if not title:
        for line in body.splitlines():
            if line.strip():
                title = line.strip().lstrip("#").strip()[:90]
                break
    body += "\n\n© 2026 MoneyArchiveLab — 저작권·재산권 100% 창작자 귀속.\n"
    return {"title": title or "머니아카이브랩", "body": body}


# ── 어댑터 ───────────────────────────────────────────────────────────────────
def blogger(post: dict) -> dict:
    blog_id = _env("BLOGGER_BLOG_ID")
    token = _env("GOOGLE_OAUTH_TOKEN", "BLOGGER_OAUTH_TOKEN")
    if not (blog_id and token):
        return {"ok": False, "skipped": "키 없음(BLOGGER_BLOG_ID·GOOGLE_OAUTH_TOKEN)"}
    url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts/"
    args = urllib.parse.urlencode({"isDraft": "false"} if os.environ.get("PUBLISH_IMMEDIATE") else {"isDraft": "true"})
    st, raw = _req(url + "?" + args, method="POST",
                   headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                   body={"kind": "blogger#post", "title": post["title"],
                         "content": "<pre style='white-space:pre-wrap'>" + _esc(post["body"]) + "</pre>"})
    if st in (200, 201):
        try:
            return {"ok": True, "url": json.loads(raw).get("url", "")}
        except Exception:                                # noqa: BLE001
            return {"ok": True, "url": ""}
    return {"ok": False, "error": f"HTTP {st} {raw[:180]}"}


def devto(post: dict) -> dict:
    key = _env("DEVTO_API_KEY")
    if not key:
        return {"ok": False, "skipped": "키 없음(DEVTO_API_KEY)"}
    st, raw = _req("https://dev.to/api/articles", method="POST",
                   headers={"api-key": key, "Content-Type": "application/json"},
                   body={"article": {"title": post["title"], "published": False,
                                     "body_markdown": post["body"],
                                     "tags": ["ai", "productivity", "automation"]}})
    if st in (200, 201):
        try:
            j = json.loads(raw)
            return {"ok": True, "url": j.get("url", ""), "draft": True}
        except Exception:                                # noqa: BLE001
            return {"ok": True, "url": ""}
    return {"ok": False, "error": f"HTTP {st} {raw[:180]}"}


def hashnode(post: dict) -> dict:
    token = _env("HASHNODE_TOKEN")
    pub = _env("HASHNODE_PUBLICATION_ID")
    if not (token and pub):
        return {"ok": False, "skipped": "키 없음(HASHNODE_TOKEN·HASHNODE_PUBLICATION_ID)"}
    q = ("mutation P($in: PublishPostInput!) { publishPost(input: $in) { post { url } } }")
    payload = {"query": q, "variables": {"in": {
        "title": post["title"], "contentMarkdown": post["body"], "publicationId": pub, "tags": []}}}
    st, raw = _req("https://gql.hashnode.com", method="POST",
                   headers={"Authorization": token, "Content-Type": "application/json"}, body=payload)
    if st == 200:
        try:
            return {"ok": True, "url": (json.loads(raw).get("data") or {}).get("publishPost", {}).get("post", {}).get("url", "")}
        except Exception:                                # noqa: BLE001
            return {"ok": True, "url": ""}
    return {"ok": False, "error": f"HTTP {st} {raw[:180]}"}


def youtube(post: dict) -> dict:
    """영상 1편 업로드 — 파일 경로는 post['video'] 로 받는다. OAuth 토큰 필요."""
    token = _env("YOUTUBE_OAUTH_TOKEN")
    path = post.get("video") or ""
    if not token:
        return {"ok": False, "skipped": "키 없음(YOUTUBE_OAUTH_TOKEN)"}
    if not path or not os.path.exists(path):
        return {"ok": False, "skipped": "영상 파일 없음(post.video)"}
    meta = {"snippet": {"title": post["title"][:95], "description": post["body"][:4900],
                        "categoryId": "22"},
            "status": {"privacyStatus": os.environ.get("YT_PRIVACY", "private")}}
    init = json.dumps(meta).encode("utf-8")
    url = ("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status")
    req = urllib.request.Request(url, data=init, method="POST",
                                 headers={"Authorization": "Bearer " + token,
                                          "Content-Type": "application/json; charset=UTF-8",
                                          "X-Upload-Content-Type": "video/mp4"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            loc = r.headers.get("Location", "")
    except Exception as exc:                             # noqa: BLE001
        return {"ok": False, "error": f"init 실패: {type(exc).__name__}: {exc}"[:200]}
    if not loc:
        return {"ok": False, "error": "업로드 세션을 받지 못했습니다"}
    try:
        with open(path, "rb") as f:
            data = f.read()
        st, raw = _req(loc, method="PUT", headers={"Content-Type": "video/mp4"}, body=data, timeout=180)
        if st in (200, 201):
            vid = json.loads(raw).get("id", "")
            return {"ok": True, "url": f"https://youtu.be/{vid}" if vid else ""}
        return {"ok": False, "error": f"HTTP {st} {raw[:180]}"}
    except Exception as exc:                             # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:200]}


def cloudflare_pages(post: dict) -> dict:
    """Cloudflare Pages 직접 업로드 — 토큰·계정·프로젝트가 필요. wrangler 없이는 대기."""
    token = _env("CLOUDFLARE_API_TOKEN")
    acct = _env("CLOUDFLARE_ACCOUNT_ID")
    if not (token and acct):
        return {"ok": False, "skipped": "키 없음(CLOUDFLARE_API_TOKEN·CLOUDFLARE_ACCOUNT_ID)"}
    return {"ok": False, "skipped": "wrangler CLI 업로드 단계 필요(토큰 확인됨) — 대시보드에서 실행"}


def _esc(s: str) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


ADAPTERS: dict[str, dict] = {
    "github_pages": {
        "label": "GitHub Pages (우리 사이트)", "kind": "무키 즉시 가동", "cost": "0원",
        "requires": [], "fn": None,
        "how": "회차마다 live_publish 가 페이지를 만들고 git push — 이미 24시간 자동",
        "note": "웹툴·가이드·SEO 비교 페이지·피드가 여기로 나간다(로그인 불필요)",
    },
    "feeds": {
        "label": "RSS 2.0 · Atom · JSON Feed", "kind": "무키 즉시 가동", "cost": "0원",
        "requires": [], "fn": None,
        "how": "feed.xml · atom.xml · feed.json — 검색엔진·외부 리더가 자동 수집",
        "note": "발행할 때마다 자동 갱신(사람 손 0)",
    },
    "blogger": {
        "label": "Google Blogger", "kind": "키 1회 연결", "cost": "0원",
        "requires": ["BLOGGER_BLOG_ID", "GOOGLE_OAUTH_TOKEN"], "fn": blogger,
        "how": "Secrets 에 블로그 ID·OAuth 토큰을 넣으면 초안으로 자동 발행",
        "note": "Google 계정 1개로 100개 블로그까지 무료 · 지금은 메일 게시(blogger_mail)로 이미 돌아간다",
    },
    "blogger_mail": {
        "label": "Blogger 메일 게시 + 피드 확인", "kind": "무키 즉시 가동", "cost": "0원",
        "requires": [], "fn": None,
        "how": "mail-to-blogger 주소로 글을 보내면 즉시 게시 · 회차마다 공개 피드를 읽어 실제 게시 완료 카운트를 올린다",
        "note": "키·OAuth 0건(공개 피드만 읽음) · moneyarchivelab.blogspot.com",
    },
    "devto": {
        "label": "DEV.to", "kind": "키 1회 연결", "cost": "0원",
        "requires": ["DEVTO_API_KEY"], "fn": devto,
        "how": "Settings → Extensions → DEV Community API Keys → Secrets 등록",
        "note": "영문 개발·생산성 글 노출. 초안으로 올리고 사람이 공개",
    },
    "hashnode": {
        "label": "Hashnode", "kind": "키 1회 연결", "cost": "0원",
        "requires": ["HASHNODE_TOKEN", "HASHNODE_PUBLICATION_ID"], "fn": hashnode,
        "how": "Account settings → Developer → 토큰 발급",
        "note": "커스텀 도메인 블로그 운영 가능(무료)",
    },
    "youtube": {
        "label": "YouTube (영상 업로드)", "kind": "키 1회 연결", "cost": "0원",
        "requires": ["YOUTUBE_OAUTH_TOKEN"], "fn": youtube,
        "how": "Google Cloud → YouTube Data API v3 사용 설정 → OAuth 토큰 → Secrets",
        "note": "기본 업로드는 비공개(private). 공개 전환은 사람이 확인",
    },
    "cloudflare_pages": {
        "label": "Cloudflare Pages", "kind": "키 1회 연결", "cost": "0원",
        "requires": ["CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"], "fn": cloudflare_pages,
        "how": "Cloudflare 대시보드 → API 토큰 → Secrets",
        "note": "우리 사이트와 별도 도메인으로 같은 콘텐츠 이중 노출(무료 플랜)",
    },
}


def status() -> dict:
    rows = []
    for key, a in ADAPTERS.items():
        ready = all(_env(*[r]) for r in a["requires"]) if a["requires"] else True
        rows.append({
            "key": key, "label": a["label"], "kind": a["kind"], "cost": a["cost"],
            "requires": a["requires"], "ready": ready,
            "state": "가동" if (a["requires"] and ready) else ("즉시 가동(키 불필요)" if not a["requires"] else "대기(키 필요)"),
            "how": a["how"], "note": a["note"],
        })
    out = {"schema": 1, "updated_at": datetime.now(KST).isoformat(timespec="seconds"),
           "count": len(rows), "ready": sum(1 for r in rows if r["ready"]),
           "adapters": rows,
           "rule": "키는 환경변수(Secrets)에만. 저장소 파일·화면에는 절대 쓰지 않는다. 1회 1건·채널별 하루 상한.",
           "disclosure": {"ko": DISCLOSURE_KO, "en": DISCLOSURE_EN}}
    try:
        os.makedirs(os.path.dirname(STATUS), exist_ok=True)
        with open(STATUS, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
            f.write("\n")
    except Exception:                                    # noqa: BLE001
        pass
    return out


def publish(key: str, post: dict) -> dict:
    a = ADAPTERS.get(key)
    if not a or not a.get("fn"):
        return {"ok": False, "skipped": f"{key} 는 자동 업로드 어댑터가 아닙니다(우리 사이트·피드)"}
    post = dict(post)
    post.update(finalize(post.get("body", ""), post.get("title", ""), post.get("link", DEALS)))
    return a["fn"](post)


def main() -> int:
    ap = argparse.ArgumentParser(description="외부 발행 어댑터 (0원)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--post", metavar="KEY", help="어댑터 키(blogger·devto·hashnode·youtube)")
    ap.add_argument("--file", help="본문 markdown 파일")
    ap.add_argument("--title", default="")
    ap.add_argument("--video", default="", help="유튜브 업로드용 mp4 경로")
    ap.add_argument("--link", default=DEALS)
    args = ap.parse_args()
    if args.status or not args.post:
        s = status()
        print(f"발행 어댑터 {s['count']}개 · 준비 {s['ready']}개")
        for r in s["adapters"]:
            print(f"  [{'O' if r['ready'] else ' '}] {r['label']:<28} {r['state']}  ({r['cost']})")
        return 0
    body = ""
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            body = f.read()
    res = publish(args.post, {"title": args.title, "body": body, "video": args.video, "link": args.link})
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
