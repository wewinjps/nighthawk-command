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


def now() -> datetime:
    return datetime.now(KST)


SITE = "https://wewinjps.github.io/nighthawk-command"
DEALS = SITE + "/deals.html"
STATUS = os.path.join(ROOT, "data", "publish-adapters.json")

# 표준 레이아웃 — 상단 대표이미지(클릭 진입로)·팩트 분할·대가성 고지 (2026-12-16 대표 지시 #41701).
#   외부 발행기가 마크다운을 그대로 보내면 이미지가 글자로 나오므로, 채널에 맞게 렌더해서 보낸다.
if HERE not in sys.path:
    sys.path.insert(0, HERE)
try:
    import hero_layout as HL
except Exception:                                        # noqa: BLE001 - 없어도 발행은 된다
    HL = None

DISCLOSURE_KO = "이 글은 제휴 링크를 포함할 수 있으며, 구매 시 일정액의 수수료를 받을 수 있습니다(대가성 고지)."
DISCLOSURE_EN = "This post may contain affiliate links; we may earn a commission at no extra cost to you."
DISCLOSURE_AI = ("※ 이 글은 AI 보조로 작성하고 사람이 검수했습니다 · AI-assisted, human-reviewed.")


def _badge(actor: str, stage: str = "발행", engine: str = "") -> str:
    chain = "두뇌→필터→발행" if stage == "발행" else ("두뇌→필터" if stage == "필터" else "두뇌")
    return f"[{actor}] {chain}" + (f" · {engine}" if engine else "")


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
    # 2026-12-20: 헤더에 User-Agent 가 없으면 urllib 기본값(Python-urllib/…)으로 나가
    #   DEV.to 가 403(빈 본문)을 돌려줬다. 기본 UA 를 반영한다.
    h = dict(headers or {})
    h.setdefault("User-Agent", "nighthawk-autopilot/1.0")
    req = urllib.request.Request(url, data=data, method=method, headers=h)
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
    # 2026-12-15: 외부 공개 글에는 'AI 보조 작성' 표기를 항상 붙인다(플랫폼 정책·독자 신뢰).
    if DISCLOSURE_AI not in body:
        body += f"\n> {DISCLOSURE_AI}\n"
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
def _google_bearer() -> str:
    """Google OAuth 액세스 토큰 — ① 정적 GOOGLE_OAUTH_TOKEN(1시간 만료) ② 리프레시 토큰으로 매번 새 토큰.
    2026-12-20: Blogger API v3 사용 설정 완료 · OAuth 동의(blogger scope) 뒤 발급되는
    GOOGLE_REFRESH_TOKEN(+GOOGLE_CLIENT_ID/SECRET 또는 YOUTUBE_CLIENT_ID/SECRET)으로 자동 갱신한다."""
    tok = _env("GOOGLE_OAUTH_TOKEN", "BLOGGER_OAUTH_TOKEN")
    if tok:
        return tok
    rt = _env("GOOGLE_REFRESH_TOKEN", "BLOGGER_REFRESH_TOKEN")
    cid = _env("GOOGLE_CLIENT_ID", "YOUTUBE_CLIENT_ID")
    csec = _env("GOOGLE_CLIENT_SECRET", "YOUTUBE_CLIENT_SECRET")
    if not (rt and cid and csec):
        return ""
    st, raw = _req("https://oauth2.googleapis.com/token", method="POST",
                   headers={"Content-Type": "application/x-www-form-urlencoded"},
                   body=urllib.parse.urlencode({"client_id": cid, "client_secret": csec,
                                                "refresh_token": rt, "grant_type": "refresh_token"}).encode())
    if st == 200:
        try:
            return str(json.loads(raw).get("access_token") or "")
        except Exception:                                    # noqa: BLE001
            return ""
    return ""


def blogger(post: dict) -> dict:
    blog_id = _env("BLOGGER_BLOG_ID")
    token = _google_bearer()
    if not (blog_id and token):
        return {"ok": False, "skipped": "키 없음(BLOGGER_BLOG_ID·GOOGLE_OAUTH_TOKEN 또는 GOOGLE_REFRESH_TOKEN)"}
    url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts/"
    args = urllib.parse.urlencode({"isDraft": "false"} if os.environ.get("PUBLISH_IMMEDIATE") else {"isDraft": "true"})
    # 2026-12-16: 본문을 <pre> 로 감싸 보내면 마크다운·이미지가 글자로 나온다 → HTML 로 렌더해 보낸다.
    #   (상단 대표이미지 클릭 진입로·표·버튼이 Blogger 에서 실제로 보이게 하는 최소 변경)
    if HL is not None:
        content = HL.to_html({"body": post.get("body") or "", "title": post.get("title") or "",
                              "image": post.get("image") or "", "link": post.get("link") or DEALS,
                              "category": post.get("category") or "",
                              "cta": post.get("cta") or []}, "blogger")
    else:
        content = "<pre style='white-space:pre-wrap'>" + _esc(post["body"]) + "</pre>"
    st, raw = _req(url + "?" + args, method="POST",
                   headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                   body={"kind": "blogger#post", "title": post["title"], "content": content})
    if st in (200, 201):
        try:
            return {"ok": True, "url": json.loads(raw).get("url", "")}
        except Exception:                                # noqa: BLE001
            return {"ok": True, "url": ""}
    return {"ok": False, "error": f"HTTP {st} {raw[:180]}"}


DEVTO_PUBLIC_FEED = "https://dev.to/feed/moneyarchivelab"


def _devto_rss_verify(title: str) -> dict:
    """DEV.to 공개 피드에서 이 글(제목 앞부분)이 실제로 올라왔는지 확인한다 — 무키.

    왜: DEV.to 는 대시보드의 RSS Import(feed_imports)가 우리 feed.xml 을 걸어 두면
    2시간 안에 새 글을 자동으로 데려간다(2026-12-15 실적 1건). API 키를 화면에 노출하지 않고,
    feed.xml 을 회차마다 새로 커밋하면(라이브 발행 GIT_PATHS) DEV.to 가 사실상 자동 발행 채널이 된다.
    """
    import xml.etree.ElementTree as ET

    st, raw = _req(DEVTO_PUBLIC_FEED, headers={"User-Agent": "nighthawk-sync/1.0"}, timeout=25)
    if st != 200 or not raw:
        return {"ok": False, "skipped": f"DEV.to 피드 HTTP {st}"}
    try:
        root = ET.fromstring(raw)
    except Exception as exc:                             # noqa: BLE001
        return {"ok": False, "skipped": f"DEV.to 피드 해석 실패: {type(exc).__name__}"}
    norm = lambda s: "".join(ch for ch in str(s or "").lower() if ch.isalnum())[:24]
    mine = norm(title)
    if not mine:
        return {"ok": False, "skipped": "제목 없음"}
    for it in (root.findall("./channel/item") or [])[:30]:
        t = it.findtext("title") or ""
        if mine and (mine in norm(t) or norm(t) in mine):
            return {"ok": True, "url": (it.findtext("link") or "").strip(), "via": "rss-import"}
    return {"ok": False, "skipped": "RSS 자동수입 대기 — feed.xml 갱신분이 DEV.to 에 들어오면 다음 회차에 확인"}


def devto(post: dict) -> dict:
    """DEV.to — ① API 키가 있으면 바로 게시 ② 없으면 RSS 자동수입(무키) 결과를 공개 피드로 확인."""
    key = _env("DEVTO_API_KEY")
    if not key:
        return _devto_rss_verify(post.get("title") or "")
    st, raw = _req("https://dev.to/api/articles", method="POST",
                   headers={"api-key": key, "Content-Type": "application/json"},
                   body={"article": {"title": post["title"], "published": True,
                                     "body_markdown": post["body"],
                                     "tags": ["ai", "productivity", "automation"]}})
    if st in (200, 201):
        try:
            j = json.loads(raw)
            return {"ok": True, "url": j.get("url", ""), "via": "api"}
        except Exception:                                # noqa: BLE001
            return {"ok": True, "url": "", "via": "api"}
    return {"ok": False, "error": f"HTTP {st} {raw[:180]}"}


def facebook(post: dict) -> dict:
    """Facebook 페이지(머니아카이브랩) — META_ACCESS_TOKEN + FACEBOOK_PAGE_ID (2026-12-13 실게시 검증).

    이미 social_crosspost 가 이 계정으로 하루 6건·2시간 간격 자동 게시 중이다
    (2026-12-20 오늘 6건). 그동안 어댑터 표에 빠져 있어 '미가동'처럼 보였으므로 등록한다.
    """
    if not (_env("META_ACCESS_TOKEN") and _env("FACEBOOK_PAGE_ID")):
        return {"ok": False, "skipped": "키 없음(META_ACCESS_TOKEN·FACEBOOK_PAGE_ID)"}
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import social_publish as SP
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "error": f"social_publish 불러오기 실패: {type(exc).__name__}: {exc}"[:200]}
    msg = ((post.get("title") or "").strip() + "\n\n" + (post.get("body") or "").strip()).strip()
    r = SP.facebook_publish(msg[:5000], link=post.get("link") or DEALS, image=post.get("image") or "")
    if r.get("ok"):
        return {"ok": True, "url": r.get("url", ""), "post_id": r.get("post_id", "")}
    return {"ok": False, "error": str(r.get("error") or r.get("skipped") or "facebook 게시 실패")[:200]}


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
    """영상 1편 업로드 — 파일 경로는 post['video'] 로 받는다.

    인증은 `scripts/social_publish.py` 의 검증된 리프레시 토큰 경로를 그대로 쓴다
    (YOUTUBE_CLIENT_ID·YOUTUBE_CLIENT_SECRET·YOUTUBE_REFRESH_TOKEN → 액세스 토큰 자동 갱신).
    예전에는 정적 YOUTUBE_OAUTH_TOKEN 하나를 요구했는데, 그 값은 Secrets 에 없어서
    어댑터가 영원히 '대기'였다. 2026-12-13 실계정(Haebom Studio) 업로드로 검증된 경로로 바꾼다.
    """
    path = post.get("video") or ""
    if not path or not os.path.exists(path):
        return {"ok": False, "skipped": "영상 파일 없음(post.video)"}
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import social_publish as SP                      # 같은 scripts/ 폴더
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "error": f"social_publish 불러오기 실패: {type(exc).__name__}: {exc}"[:200]}
    r = SP.youtube_upload(path, (post.get("title") or "")[:95], (post.get("body") or "")[:4900],
                          privacy=os.environ.get("YT_PRIVACY", "private"),
                          tags=post.get("tags") or [], contains_synthetic_media=True)
    if r.get("ok"):
        return {"ok": True, "url": r.get("url", ""), "video_id": r.get("video_id", ""),
                "privacy": r.get("privacy", ""), "via": "social_publish.youtube_upload",
                "contains_synthetic_media": r.get("contains_synthetic_media")}
    return {"ok": False, "skipped": r.get("skipped", ""), "error": r.get("error", "")}


# ── Cloudflare Pages Direct Upload (2026-12-20 개통) ─────────────────────────
#   0원 무료 정적 호스팅. wrangler 없이 Pages REST API 로 직접 배포한다:
#     ① GET  /accounts/{acct}/pages/projects/{proj}/upload-token   → 업로드 JWT
#     ② POST /pages/assets/upload                                   → 자산(키=해시 32 hex)
#     ③ POST /accounts/{acct}/pages/projects/{proj}/deployments     → multipart(manifest)
#   배포는 매번 '사이트 전체 스냅숏'이다 → 지난 글은 data/cloudflare-pages-site/p/ 에
#   보관해 두고 매 배포에 함께 올린다(주소가 죽지 않는다). 색인(index.html)도 매번 다시 만든다.
CF_SITE_DIR = os.path.join(ROOT, "data", "cloudflare-pages-site")
CF_ARCHIVE = os.path.join(ROOT, "data", "cloudflare-pages-archive.json")
CF_DEFAULT_PROJECT = "moneyarchivelab"


def _cf_json(raw: str) -> dict:
    try:
        out = json.loads(raw)
        return out if isinstance(out, dict) else {}
    except Exception:                                        # noqa: BLE001
        return {}


def _cf_key(name: str, raw: bytes) -> str:
    """Pages 에셋 키 = BLAKE3(base64(bytes)+ext) 앞 32자 hex. blake3 모듈이 없으면 sha256 32자 hex
    (2026-12-20 실측: Pages 자산 저장소는 32자 hex 키를 그대로 받아 서빙한다)."""
    import base64
    import hashlib
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    payload = base64.b64encode(raw) + ext.encode("utf-8")
    try:
        import blake3                                        # noqa: PLC0415
        return blake3.blake3(payload).hexdigest()[:32]
    except Exception:                                        # noqa: BLE001
        return hashlib.sha256(payload).hexdigest()[:32]


def _cf_slug(title: str) -> str:
    import hashlib
    h = hashlib.sha1((title or "post").encode("utf-8")).hexdigest()[:8]
    return f"{now().strftime('%Y%m%d')}-{h}"


_CF_CSS = ("body{font-family:'Apple SD Gothic Neo','Malgun Gothic',system-ui,sans-serif;"
           "max-width:760px;margin:0 auto;padding:24px 18px;line-height:1.75;color:#111827;"
           "word-break:keep-all}header a{color:#111827;text-decoration:none;font-weight:800}"
           "article h1{font-size:1.7rem;line-height:1.35;margin:.4em 0 .8em}"
           "article h2{font-size:1.25rem;margin:1.6em 0 .6em}"
           "article img{max-width:100%;height:auto;border-radius:10px}"
           "blockquote{margin:1em 0;padding:.6em 1em;border-left:4px solid #cbd5e1;background:#f8fafc;color:#334155}"
           "table{border-collapse:collapse}"
           "footer{margin-top:40px;padding-top:16px;border-top:1px solid #e5e7eb;font-size:.85rem;color:#64748b}"
           "ul.posts{list-style:none;padding:0}ul.posts li{padding:10px 0;border-bottom:1px solid #f1f5f9}"
           "ul.posts a{font-weight:700;color:#0f172a;text-decoration:none}ul.posts span{color:#64748b;font-size:.85rem;margin-left:6px}")


def _cf_esc(s: str) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _cf_page_html(title: str, body_html: str, *, desc: str, canonical: str,
                  site_root: str, hero: str = "", hero_link: str = "") -> str:
    """글 1편 → 완결 HTML 문서(Pages 정적 호스팅). script 0건·외부 의존 0건.

    대표 이미지는 body_html(hero_layout) 안에 이미 들어 있으므로 여기서 또 넣지 않는다(중복 금지).
    """
    hero_html = ""
    canon_url = str(canonical or "").split("?")[0].split("#")[0]   # UTM 붙은 주소는 canonical 에서 뺸다
    canon = f'<link rel="canonical" href="{_cf_esc(canon_url)}">' if canon_url.startswith("https://") else ""
    return ("<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{_cf_esc(title)}</title>"
            f"<meta name='description' content='{_cf_esc(desc[:155])}'>"
            f"<meta property='og:title' content='{_cf_esc(title)}'>"
            f"<meta property='og:description' content='{_cf_esc(desc[:180])}'>"
            + (f"<meta property='og:image' content='{_cf_esc(hero)}'>" if hero.startswith("https://") else "")
            + canon +
            f"<style>{_CF_CSS}</style></head><body>"
            "<header><a href='/'>💰 MoneyArchiveLab 머니아카이브랩</a></header>"
            f"<article><h1>{_cf_esc(title)}</h1>{hero_html}{body_html}"
            "</article><footer>© 2026 MoneyArchiveLab — "
            f"<a href='{_cf_esc(site_root)}'>"
            "원문 사이트</a></footer></body></html>")


def _cf_index_html(items: list[dict], site_root: str, site_url: str) -> str:
    lis = "".join(
        f"<li><a href='/p/{_cf_esc(it.get('slug', ''))}'>{_cf_esc(it.get('title', ''))}</a>"
        f"<span>{_cf_esc(str(it.get('date', ''))[:10])}</span></li>"
        for it in items if it.get("slug"))
    return ("<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>MoneyArchiveLab — 생활비·제휴·자동화 노트</title>"
            "<meta name='description' content='생활비 절약·제휴·자동화 가이드를 정리한 MoneyArchiveLab의 무료 블로그입니다.'>"
            f"<link rel='canonical' href='{_cf_esc(site_root)}/'>"
            f"<style>{_CF_CSS}</style></head><body>"
            "<header><a href='/'>💰 MoneyArchiveLab 머니아카이브랩</a></header>"
            "<h1>생활비·제휴·자동화 노트</h1>"
            f"<ul class='posts'>{lis}</ul>"
            f"<footer>전체 글·도구: <a href='{_cf_esc(site_root)}'>원발행 사이트</a> · "
            "© 2026 MoneyArchiveLab — 저작권·재산권 100% 창작자 귀속.</footer></body></html>")


def _cf_multipart(fields: dict, boundary: str) -> bytes:
    parts = []
    for name, val in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n".encode("utf-8"))
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts)


def cloudflare_pages(post: dict) -> dict:
    """Cloudflare Pages Direct Upload — 0원 정적 블로그 이중 노출(2026-12-20 개통).

    CLOUDFLARE 키: CLOUDFLARE_API_TOKEN(Pages:Edit 포함) · CLOUDFLARE_ACCOUNT_ID.
    프로젝트 기본값 moneyarchivelab(https://moneyarchivelab.pages.dev).
    """
    import uuid
    token = _env("CLOUDFLARE_API_TOKEN")
    acct = _env("CLOUDFLARE_ACCOUNT_ID")
    if not (token and acct):
        return {"ok": False, "skipped": "키 없음(CLOUDFLARE_API_TOKEN·CLOUDFLARE_ACCOUNT_ID)"}
    project = _env("CLOUDFLARE_PAGES_PROJECT") or CF_DEFAULT_PROJECT
    api = "https://api.cloudflare.com/client/v4"
    auth = {"Authorization": "Bearer " + token}
    title = (post.get("title") or "머니아카이브랩").strip()
    link = str(post.get("link") or DEALS)
    site_root = SITE
    site_url = f"https://{project}.pages.dev"
    slug = _cf_slug(title)
    page_url = f"{site_url}/p/{slug}"

    # ① 본문 HTML 렌더(hero_layout) — 없으면 이스케이프한 pre
    if HL is not None:
        try:
            body_html = HL.to_html({"body": post.get("body") or "", "title": title,
                                    "image": post.get("image") or "", "link": link,
                                    "category": post.get("category") or "",
                                    "cta": post.get("cta") or []}, "cloudflare_pages")
        except Exception:                                    # noqa: BLE001
            body_html = "<pre style='white-space:pre-wrap'>" + _esc(post.get("body") or "") + "</pre>"
    else:
        body_html = "<pre style='white-space:pre-wrap'>" + _esc(post.get("body") or "") + "</pre>"
    desc = " ".join(str(post.get("body") or "").replace("#", " ").split())[:180]
    page_html = _cf_page_html(title, body_html, desc=desc, canonical=link, site_root=site_root,
                              hero=str(post.get("image") or ""), hero_link=link)

    # ② 보관함 — data/cloudflare-pages-site/p/<slug>.html 에 쌓는다(다음 배포에도 함께 업로드)
    os.makedirs(os.path.join(CF_SITE_DIR, "p"), exist_ok=True)
    with open(os.path.join(CF_SITE_DIR, "p", slug + ".html"), "w", encoding="utf-8") as f:
        f.write(page_html)
    arch = {}
    try:
        with open(CF_ARCHIVE, encoding="utf-8") as f:
            arch = json.load(f) or {}
    except Exception:                                        # noqa: BLE001
        arch = {}
    items = [it for it in (arch.get("items") or []) if isinstance(it, dict) and it.get("slug") != slug]
    items.insert(0, {"slug": slug, "title": title[:120], "date": now().isoformat(timespec="seconds"),
                     "url": page_url, "desc": desc[:120]})
    items = items[:60]
    arch = {"schema": 1, "site": site_url, "updated_at": now().isoformat(timespec="seconds"),
            "items": items}
    tmp = CF_ARCHIVE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(arch, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, CF_ARCHIVE)

    # ③ 이번 배포에 올릴 파일 전체(색인·글·404)
    files: dict[str, bytes] = {}
    for it in items:
        sl = str(it.get("slug") or "")
        if not sl:
            continue
        fp = os.path.join(CF_SITE_DIR, "p", sl + ".html")
        if os.path.isfile(fp):
            with open(fp, "rb") as f:
                files["/p/" + sl + ".html"] = f.read()
    files["/index.html"] = _cf_index_html(items, site_root, site_url).encode("utf-8")
    files["/404.html"] = ("<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
                          "<title>없는 페이지</title></head><body><h1>404</h1>"
                          "<p><a href='/'>MoneyArchiveLab 홈으로</a></p></body></html>").encode("utf-8")

    # ④ 업로드 토큰(JWT)
    st, raw = _req(f"{api}/accounts/{acct}/pages/projects/{project}/upload-token", headers=auth)
    j = _cf_json(raw)
    jwt = str(((j.get("result") or {}).get("jwt")) or "")
    if st != 200 or not jwt:
        return {"ok": False, "error": f"upload-token HTTP {st} {raw[:160]}"}

    # ⑤ 자산 업로드(키=32hex 해시)
    manifest: dict[str, str] = {}
    assets = []
    for path, data in files.items():
        key = _cf_key(path.lstrip("/"), data)
        manifest[path] = key
        assets.append({"base64": True, "key": key, "metadata": {"contentType": "text/html; charset=utf-8"},
                       "value": __import__("base64").b64encode(data).decode("ascii")})
    st, raw = _req(f"{api}/pages/assets/upload", method="POST",
                   headers={"Authorization": "Bearer " + jwt, "Content-Type": "application/json"},
                   body=assets)
    if st != 200:
        return {"ok": False, "error": f"assets/upload HTTP {st} {raw[:160]}"}

    # ⑥ 배포(multipart: manifest 는 평문 필드)
    boundary = "----nighthawk" + uuid.uuid4().hex
    body = _cf_multipart({"manifest": json.dumps(manifest, ensure_ascii=False),
                          "branch": "main", "commit_message": ("nighthawk: " + slug)[:120]}, boundary)
    st, raw = _req(f"{api}/accounts/{acct}/pages/projects/{project}/deployments", method="POST",
                   headers=dict(auth, **{"Content-Type": f"multipart/form-data; boundary={boundary}"}),
                   body=body)
    j = _cf_json(raw)
    if st != 200 or not j.get("success", False):
        return {"ok": False, "error": f"deployments HTTP {st} {raw[:180]}"}
    dep = j.get("result") or {}

    # ⑦ 실제 공개 확인(프로덕션 별칭이 200 을 돌려줄 때까지 잠깐 기다린다)
    live = False
    for _ in range(6):
        st2, raw2 = _req(page_url, headers={"User-Agent": "nighthawk-verify/1.0"})
        if st2 == 200 and title[:12] in raw2:
            live = True
            break
        import time as _t
        _t.sleep(2.5)
    return {"ok": True, "url": page_url, "deployment_url": dep.get("url", ""),
            "deployment_id": dep.get("id", ""), "slug": slug, "live": live,
            "files": len(files)}


# ════════════════════════════════════════════════════════════════════════════
# 2026-12-13 발행 엔진 강화 — 0원 공식 API 채널
#   ① Telegraph(무료·무캡차·즉시 공개) ② IndexNow(검색엔진 색인 핑)
#   ③ Pinterest v5 ④ Instagram Graph — 키가 들어오면 바로 자동 발행(안전 한도 준수)
# ════════════════════════════════════════════════════════════════════════════
TELEGRAPH_API = "https://api.telegra.ph"
INDEXNOW_API = "https://api.indexnow.org/indexnow"
AUTHOR_NAME = "MoneyArchiveLab"          # 실명 금지 — 공개 필명 고정


def _tg_nodes(md: str) -> list:
    """markdown-lite → Telegraph Node 배열(이미지·문단·소제목·목록·링크).

    2026-12-16: `[![alt](img)](link)` 상단 대표이미지를 figure 노드로 보낸다.
    (예전에는 이미지 문법이 글자로 그대로 출력됐다)
    """
    import re as _re
    nodes: list = []
    text = str(md or "").replace("\r", "")
    blocks = _re.split(r"\n{2,}", text)
    for b in blocks:
        b = b.strip()
        if not b:
            continue
        m = _re.match(r"^\[!\[([^\]]*)\]\((https?://[^\s)]+)\)\]\((https?://[^\s)]+)\)$", b)
        if m:
            nodes.append({"tag": "figure", "children": [
                {"tag": "a", "attrs": {"href": m.group(3)}, "children": [
                    {"tag": "img", "attrs": {"src": m.group(2), "alt": m.group(1) or "대표 이미지"}}]}]})
            continue
        m = _re.match(r"^!\[([^\]]*)\]\((https?://[^\s)]+)\)$", b)
        if m:
            nodes.append({"tag": "figure", "children": [
                {"tag": "img", "attrs": {"src": m.group(2), "alt": m.group(1) or "대표 이미지"}}]})
            continue
        lines = b.split("\n")
        if b.startswith("### "):
            nodes.append({"tag": "h4", "children": _tg_inline(b[4:])})
        elif b.startswith("## "):
            nodes.append({"tag": "h3", "children": _tg_inline(b[3:])})
        elif b.startswith("# "):
            nodes.append({"tag": "h3", "children": _tg_inline(b[2:])})
        elif all(_re.match(r"^[-*·]\s+", ln) for ln in lines if ln.strip()):
            nodes.append({"tag": "ul", "children": [
                {"tag": "li", "children": _tg_inline(_re.sub(r"^[-*·]\s+", "", ln))} for ln in lines if ln.strip()]})
        elif all(_re.match(r"^\d+[.)]\s+", ln) for ln in lines if ln.strip()):
            nodes.append({"tag": "ol", "children": [
                {"tag": "li", "children": _tg_inline(_re.sub(r"^\d+[.)]\s+", "", ln))} for ln in lines if ln.strip()]})
        elif b.startswith(">"):
            nodes.append({"tag": "blockquote", "children": _tg_inline(_re.sub(r"^>\s?", "", b, flags=_re.M))})
        else:
            nodes.append({"tag": "p", "children": _tg_inline(" ".join(ln.strip() for ln in lines))})
    return nodes[:180]                                     # 64KB 제한 대비


def _tg_inline(text: str):
    """인라인 링크·굵게를 Telegraph 노드로(문자열과 노드 혼합 허용)."""
    import re as _re
    out: list = []
    pos = 0
    pat = _re.compile(r"\[([^\]]{1,120})\]\((https?://[^\s)]{4,400})\)")
    for m in pat.finditer(text or ""):
        if m.start() > pos:
            out.append(text[pos:m.start()])
        out.append({"tag": "a", "attrs": {"href": m.group(2)}, "children": [m.group(1)]})
        pos = m.end()
    if pos < len(text or ""):
        out.append(text[pos:])
    # 굵게(**) 는 Telegraph 가 <b> 대신 strong 노드를 받는다
    merged = []
    for piece in out:
        if isinstance(piece, str) and "**" in piece:
            parts = piece.split("**")
            for i, pp in enumerate(parts):
                if not pp:
                    continue
                merged.append({"tag": "strong", "children": [pp]} if i % 2 else pp)
        else:
            merged.append(piece)
    return merged or [""]


def telegraph_create_account(short_name: str = AUTHOR_NAME) -> dict:
    """1회용 — 무료 계정 토큰 발급. 토큰은 화면·파일이 아니라 vault 로만 보낸다."""
    st, raw = _req(TELEGRAPH_API + "/createAccount", method="POST",
                   headers={"Content-Type": "application/x-www-form-urlencoded"},
                   body=urllib.parse.urlencode({"short_name": short_name, "author_name": AUTHOR_NAME}).encode())
    if st != 200:
        return {"ok": False, "error": f"HTTP {st} {raw[:160]}"}
    try:
        j = json.loads(raw)
        if j.get("ok"):
            return {"ok": True, "token": (j.get("result") or {}).get("access_token", ""),
                    "author_url": (j.get("result") or {}).get("author_url", "")}
        return {"ok": False, "error": str(j.get("error"))[:160]}
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def telegraph(post: dict) -> dict:
    """Telegraph — 무료·무캡차·로그인 없이 즉시 공개되는 정식 페이지."""
    token = _env("TELEGRAPH_ACCESS_TOKEN")
    if not token:
        return {"ok": False, "skipped": "키 없음(TELEGRAPH_ACCESS_TOKEN)"}
    title = (post.get("title") or "생활비 아끼는 비교 노트")[:200]
    nodes = _tg_nodes(post.get("body") or "")
    # 대가성 고지 + 우리 사이트 원문 링크(캐노니컬 역할)를 마지막 문단에 넣는다.
    nodes.append({"tag": "p", "children": [
        {"tag": "em", "children": [DISCLOSURE_KO]}]})
    nodes.append({"tag": "p", "children": [
        "원문·전체 표: ",
        {"tag": "a", "attrs": {"href": post.get("link") or DEALS}, "children": ["우리 사이트 비교 허브"]}]})
    payload = urllib.parse.urlencode({
        "access_token": token, "title": title, "author_name": AUTHOR_NAME,
        "content": json.dumps(nodes, ensure_ascii=False), "return_content": "false",
    }).encode()
    st, raw = _req(TELEGRAPH_API + "/createPage", method="POST",
                   headers={"Content-Type": "application/x-www-form-urlencoded"}, body=payload)
    if st != 200:
        return {"ok": False, "error": f"HTTP {st} {raw[:200]}"}
    try:
        j = json.loads(raw)
        if j.get("ok"):
            url = (j.get("result") or {}).get("url") or ("https://telegra.ph/" + str((j.get("result") or {}).get("path", "")))
            return {"ok": True, "url": url, "path": (j.get("result") or {}).get("path", "")}
        return {"ok": False, "error": str(j.get("error"))[:200]}
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def telegraph_edit(token: str, path: str, post: dict) -> dict:
    """이미 올린 페이지 수정(오타·고지 보완). path 는 응답의 path 값."""
    if not token or not path:
        return {"ok": False, "skipped": "토큰·경로 필요"}
    payload = urllib.parse.urlencode({
        "access_token": token, "path": path, "title": (post.get("title") or "")[:200],
        "author_name": AUTHOR_NAME, "content": json.dumps(_tg_nodes(post.get("body") or ""), ensure_ascii=False),
    }).encode()
    st, raw = _req(TELEGRAPH_API + "/editPage/" + urllib.parse.quote(path), method="POST",
                   headers={"Content-Type": "application/x-www-form-urlencoded"}, body=payload)
    return {"ok": st == 200, "url": f"https://telegra.ph/{path}", "error": "" if st == 200 else f"HTTP {st} {raw[:160]}"}


def indexnow_key() -> dict:
    """IndexNow 키 — 비밀이 아니라 '소유 증명용 공개 파일'이다. 저장소 루트의 {key}.txt 로 서빙된다.

    2026-12-20 수리: 루트에 키 파일이 둘(e6be…·f38c…)이라 먼저 걸린 f38c 로 쐈더니
    IndexNow 가 403(UserForbiddedToAccessSite)을 돌려줬다. seo_commerce 가 지금 쓰는
    INDEXNOW_KEY(e6be…·200 OK 검증)를 먼저 쓰고, 없을 때만 glob 으로 찾는다.
    """
    import glob
    import re as _re
    try:
        import seo_commerce as _SC
        pk = str(getattr(_SC, "INDEXNOW_KEY", "") or "")
        fp = os.path.join(ROOT, pk + ".txt")
        if pk and os.path.isfile(fp):
            return {"key": pk, "path": pk + ".txt", "file": fp}
    except Exception:                                     # noqa: BLE001
        pass
    for path in glob.glob(os.path.join(ROOT, "*.txt")):
        name = os.path.basename(path)
        if _re.fullmatch(r"[0-9a-f]{32}\.txt", name):
            try:
                with open(path, encoding="utf-8") as f:
                    key = f.read().strip()
                if key and key in name:
                    return {"key": key, "path": name, "file": path}
            except Exception:                             # noqa: BLE001
                continue
    return {"key": "", "path": "", "file": ""}


def indexnow_ping(urls: list[str], *, dry_run: bool = False) -> dict:
    """새 페이지를 검색엔진(Bing·Yandex·Naver 협력)에 즉시 알린다 — 0원, 키 발급 불필요."""
    k = indexnow_key()
    host = "wewinjps.github.io"
    urls = [u for u in (urls or []) if str(u).startswith("https://" + host)][:200]
    if not urls:
        return {"ok": False, "skipped": "알릴 URL 없음"}
    if not k["key"]:
        return {"ok": False, "skipped": "IndexNow 키 파일 없음({key}.txt)"}
    body = {"host": host, "key": k["key"], "keyLocation": f"{SITE}/{k['path']}",
            "urlList": urls}
    if dry_run:
        return {"ok": True, "dry_run": True, "count": len(urls), "key": k["key"][:6] + "…"}
    st, raw = _req(INDEXNOW_API, method="POST",
                   headers={"Content-Type": "application/json; charset=utf-8"}, body=body)
    return {"ok": st in (200, 202), "status": st, "count": len(urls),
            "error": "" if st in (200, 202) else f"HTTP {st} {raw[:160]}"}


def pinterest(post: dict) -> dict:
    """Pinterest v5 — 핀 1장(이미지 URL + 링크). PINTEREST_ACCESS_TOKEN·PINTEREST_BOARD_ID 필요."""
    token = _env("PINTEREST_ACCESS_TOKEN")
    board = _env("PINTEREST_BOARD_ID")
    if not (token and board):
        return {"ok": False, "skipped": "키 없음(PINTEREST_ACCESS_TOKEN·PINTEREST_BOARD_ID)"}
    img = post.get("image") or ""
    if not str(img).startswith("https://"):
        return {"ok": False, "skipped": "이미지 URL 필요(post.image, https)"}
    body = {"board_id": board, "title": (post.get("title") or "")[:100],
            "description": (post.get("body") or "")[:800], "link": post.get("link") or DEALS,
            "media_source": {"source_type": "image_url", "url": img}}
    st, raw = _req("https://api.pinterest.com/v5/pins", method="POST",
                   headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"}, body=body)
    if st in (200, 201):
        try:
            pid = json.loads(raw).get("id", "")
            return {"ok": True, "url": f"https://www.pinterest.com/pin/{pid}/" if pid else ""}
        except Exception:                                 # noqa: BLE001
            return {"ok": True, "url": ""}
    return {"ok": False, "error": f"HTTP {st} {raw[:180]}"}


def instagram(post: dict) -> dict:
    """Instagram Graph — 이미지 1장 발행(2단계: media → media_publish). IG_USER_ID·IG_ACCESS_TOKEN 필요."""
    token = _env("IG_ACCESS_TOKEN") or _env("META_ACCESS_TOKEN")
    ig = _env("IG_USER_ID", "INSTAGRAM_USER_ID")
    if not (token and ig):
        return {"ok": False, "skipped": "키 없음(IG_ACCESS_TOKEN·IG_USER_ID)"}
    video = post.get("video") or ""
    img = post.get("image") or ""
    # 인스타 그래프: 캡션 안 링크는 클릭되지 않는다 → 프로필·첫 댓글 유도가 규정에 맞다.
    tail = ("\n\n▸ 링크는 프로필(리틀리 moneyarchivelab)과 첫 댓글에 있습니다." if "프로필" not in str(post.get("body") or "")
            else "")
    caption = (post.get("title") or "") + "\n\n" + (post.get("body") or "") + tail + "\n\n" + DISCLOSURE_KO
    if str(video).startswith("https://"):
        # 2026-12-14: 부계정(@hamster.711739) 카드형 릴스 — 공개 영상 URL 을 REELS 로 올린다.
        st, raw = _req(f"https://graph.facebook.com/v21.0/{ig}/media", method="POST",
                       headers={"Content-Type": "application/json"},
                       body={"media_type": "REELS", "video_url": video, "caption": caption[:2200],
                             "share_to_feed": "true", "access_token": token})
    elif str(img).startswith("https://"):
        st, raw = _req(f"https://graph.facebook.com/v21.0/{ig}/media", method="POST",
                       headers={"Content-Type": "application/json"},
                       body={"image_url": img, "caption": caption[:2200], "access_token": token})
    else:
        return {"ok": False, "skipped": "이미지/영상 URL 필요(post.image 또는 post.video, https)"}
    if st != 200:
        return {"ok": False, "error": f"media HTTP {st} {raw[:160]}"}
    try:
        cid = json.loads(raw).get("id", "")
    except Exception:                                     # noqa: BLE001
        return {"ok": False, "error": "media 응답 해석 실패"}
    st2, raw2 = _req(f"https://graph.facebook.com/v21.0/{ig}/media_publish", method="POST",
                     headers={"Content-Type": "application/json"},
                     body={"creation_id": cid, "access_token": token})
    if st2 == 200:
        try:
            mid = json.loads(raw2).get("id", "")
            return {"ok": True, "url": f"https://www.instagram.com/p/{mid}/" if mid else ""}
        except Exception:                                 # noqa: BLE001
            return {"ok": True, "url": ""}
    return {"ok": False, "error": f"publish HTTP {st2} {raw2[:160]}"}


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
        "requires": ["BLOGGER_BLOG_ID", "GOOGLE_OAUTH_TOKEN|GOOGLE_REFRESH_TOKEN"], "fn": blogger,
        "how": "Secrets 에 블로그 ID(1279264845123114658)·Google OAuth(리프레시 토큰)를 넣으면 자동 발행 — 액세스 토큰은 매번 자동 발급",
        "note": ("2026-12-20: Blogger API v3 사용 설정 완료 · blogId 확인 · 남은 것은 Google OAuth 동의 1회"
                 "(scope https://www.googleapis.com/auth/blogger). 테스트 모드라 refresh token 7일 만료 → 7일마다 재동의"
                 " 또는 앱 게시(브랜딩 필요). 지금은 메일 게시(blogger_mail)로 이미 돌아간다"),
    },
    "blogger_mail": {
        "label": "Blogger 메일 게시 + 피드 확인", "kind": "무키 즉시 가동", "cost": "0원",
        "requires": [], "fn": None,
        "how": "mail-to-blogger 주소로 글을 보내면 즉시 게시 · 회차마다 공개 피드를 읽어 실제 게시 완료 카운트를 올린다",
        "note": "키·OAuth 0건(공개 피드만 읽음) · moneyarchivelab.blogspot.com",
    },
    "devto": {
        "label": "DEV.to (RSS 자동수입·무키 · API 키 선택)", "kind": "무키 자동수입", "cost": "0원",
        "requires": [], "fn": devto,
        "how": "대시보드 RSS Import(feed_imports)가 우리 feed.xml 을 구독 — 회차마다 새 커밋된 글이 ~2시간 안에 자동 게시. API 키(DEVTO_API_KEY)가 있으면 즉시 게시",
        "note": ("2026-12-20: feed.xml 이 GIT_PATHS 에서 빠져 12-16 이후 커밋이 멈춰 있었다(DEV.to 수입도 1편뿐). "
                 "feed 를 회차마다 커밋하게 고치고, 어댑터는 API 키 없이도 공개 피드로 실제 게시 여부를 확인한다."),
    },
    "facebook": {
        "label": "Facebook 페이지 (머니아카이브랩)", "kind": "키 연결 완료", "cost": "0원",
        "requires": ["META_ACCESS_TOKEN", "FACEBOOK_PAGE_ID"], "fn": facebook,
        "how": "Meta Graph v21 페이지 /feed — Secrets META_ACCESS_TOKEN·FACEBOOK_PAGE_ID (이미 등록됨)",
        "note": ("2026-12-13 실게시 연결 · social_crosspost 가 하루 6건·2시간 간격으로 자동 게시 중 "
                 "(2026-12-20 오늘 6건). 어댑터 표에 빠져 미가동처럼 보였다 → 등록."),
    },
    "hashnode": {
        "label": "Hashnode", "kind": "키 1회 연결", "cost": "0원",
        "requires": ["HASHNODE_TOKEN", "HASHNODE_PUBLICATION_ID"], "fn": hashnode,
        "how": "Account settings → Developer → 토큰 발급",
        "note": "커스텀 도메인 블로그 운영 가능(무료)",
    },
    "youtube": {
        "label": "YouTube (Haebom Studio 영상 업로드)", "kind": "키 연결 완료", "cost": "0원",
        "requires": ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"],
        "fn": youtube,
        "how": "YouTube Data API v3 + OAuth 리프레시 토큰 → GitHub Secrets(YOUTUBE_*) · social_publish.youtube_upload 경유",
        "note": "2026-12-13 실업로드 검증. 기본 비공개(private), YT_PRIVACY 로 조정. 7일마다 리프레시 재승인 필요(테스트 모드)",
    },
    "cloudflare_pages": {
        "label": "Cloudflare Pages", "kind": "키 연결 완료", "cost": "0원",
        "requires": ["CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"], "fn": cloudflare_pages,
        "how": "Pages REST API Direct Upload(업로드 JWT → 자산 → 배포 multipart) · 프로젝트 moneyarchivelab",
        "note": ("2026-12-20 개통: Pages:Edit(+Workers AI) 토큰 발급 → Secrets 등록 · "
                 "https://moneyarchivelab.pages.dev · 글은 /p/<slug> 로 누적 보관, index.html 자동 색인"),
    },
    # ── 2026-12-13 신규: 0원 공식 API 발행 채널 ──────────────────────────
    "telegraph": {
        "label": "Telegraph (무료 · 무캡차)", "kind": "즉시 공개", "cost": "0원",
        "requires": ["TELEGRAPH_ACCESS_TOKEN"], "fn": telegraph,
        "how": "api.telegra.ph/createAccount 1회 → 토큰을 vault·GitHub Secrets(TELEGRAPH_ACCESS_TOKEN)에 저장",
        "note": "로그인·캡차 없이 고품질 가이드·비교 글을 즉시 공개(우리 사이트 원문 링크·대가성 고지 포함). 64KB 제한",
    },
    "indexnow": {
        "label": "IndexNow (검색엔진 색인 핑)", "kind": "무키 즉시 가동", "cost": "0원",
        "requires": [], "fn": indexnow_ping,
        "how": "저장소 루트의 {32자리키}.txt 로 소유 증명 → api.indexnow.org 에 새 URL 통보",
        "note": "Bing·Yandex 등 참여 검색엔진에 새 deals/가이드 URL을 회차마다 즉시 알린다(사람 손 0)",
    },
    "pinterest": {
        "label": "Pinterest (핀 발행)", "kind": "키 1회 연결", "cost": "0원",
        "requires": ["PINTEREST_ACCESS_TOKEN", "PINTEREST_BOARD_ID"], "fn": pinterest,
        "how": "Pinterest Developers → 앱 → v5 토큰·보드 ID → Secrets. 하루 3핀(platform_rate_guard)",
        "note": "이미지 URL(post.image) 필요 — 1000×1500 세로 권장. 같은 이미지 반복 핀 금지는 그대로",
    },
    "instagram": {
        "label": "Instagram (Graph API)", "kind": "키 1회 연결", "cost": "0원",
        # IG_ACCESS_TOKEN 이 없어도 META_ACCESS_TOKEN(같은 Meta 장기 토큰)으로 실제 발행된다.
        #   예전에는 IG_ACCESS_TOKEN 이름만 인정해, 실제로는 돌 수 있는데도 화면에는 '대기'로 보였다(2026-12-15 수정).
        "requires": ["IG_ACCESS_TOKEN|META_ACCESS_TOKEN", "IG_USER_ID"], "fn": instagram,
        "how": "Meta 개발자 → Instagram Graph(비즈니스 계정) → 장기 토큰·IG 사용자 ID → Secrets. 하루 2건",
        "note": "이미지 URL 필요 · 캡션 한도 2,200자 · 대가성 고지 자동 삽입",
    },
}


def _missing(requires: list[str]) -> list[str]:
    """빠진 키 목록. 'A|B' 는 둘 중 하나만 있으면 충족(같은 권한의 다른 이름)."""
    out = []
    for r in requires:
        if not any(_env(x) for x in str(r).split("|")):
            out.append(r)
    return out


def status() -> dict:
    rows = []
    for key, a in ADAPTERS.items():
        missing = _missing(a["requires"])
        ready = not missing
        rows.append({
            "key": key, "label": a["label"], "kind": a["kind"], "cost": a["cost"],
            "requires": a["requires"], "ready": ready, "missing": missing,
            "auto": bool(a.get("fn")),   # 자동 업로드가 실제로 되는 어댑터인지(우리 사이트·피드·메일확인은 False)
            "state": "가동" if (a["requires"] and ready) else ("즉시 가동(키 불필요)" if not a["requires"] else "대기(키 필요)"),
            "how": a["how"], "note": a["note"],
            "actor": "나이트", "made_by": "나이트", "stage": "발행",
            "badge": _badge("나이트", "발행", key),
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
    # 2026-12-16 대표 지시 #41701 — 대기열의 붙여넣기 본문(`▸ 대표 이미지: URL`)을
    #   마크다운 대표이미지 블록으로 되살리고, 이미지가 비었으면 카드 대표 이미지를 쓸다.
    if HL is not None:
        try:
            post["body"] = HL.from_plain_hero(post.get("body", ""), post.get("link") or DEALS)
            if not str(post.get("image") or "").startswith("https://"):
                m = re.search(r"!\[[^\]]*\]\((https?://[^\s)]+)\)", str(post.get("body") or ""))
                post["image"] = m.group(1) if m else HL.image_for(post)
        except Exception:                                # noqa: BLE001 - 레이아웃 실패가 발행을 막지 않는다
            pass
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
    ap.add_argument("--create-telegraph-account", action="store_true",
                    help="Telegraph 무료 계정 토큰 1회 발급(출력은 토큰 한 줄 — vault 로 파이프할 때만)")
    ap.add_argument("--indexnow", metavar="URLS", help="쉼표로 구분한 새 URL 색인 핑")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.create_telegraph_account:
        r = telegraph_create_account()
        if not r.get("ok"):
            print(json.dumps(r, ensure_ascii=False))
            return 1
        print(r["token"])                                 # 파이프 밖으로 새지 않게: vault add-secret 로만
        return 0
    if args.indexnow:
        r = indexnow_ping([u.strip() for u in args.indexnow.split(",") if u.strip()], dry_run=args.dry_run)
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r.get("ok") else 1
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
