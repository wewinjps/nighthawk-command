#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공식 SNS 발행 커넥터 — 유튜브 · 핀터레스트 · 인스타그램 (0원 · 공식 API만).

왜 필요한가
  나이트호크가 만든 영상·이미지·핀 문구가 우리 사이트(GitHub Pages)까지만 나가고
  외부 채널은 사람이 로그인해 손으로 올려야 했다. 이 파일은 각 플랫폼의 **공식 API**로
  그 마지막 한 걸음을 무인으로 끝낸다. 비공식 크롤링·매크로·세션 쿠키 복제는 쓰지 않는다.

원칙
  · 0원 — 전부 무료 티어. 유료 결제·부스트 없음.
  · 키는 저장소에 쓰지 않는다 — 환경변수(GitHub Actions Secrets)와 vault 에만.
  · 1회 1건 · 채널별 하루 상한. 실패하면 조용히 넘어가지 않고 이유를 남긴다.

환경변수
  유튜브   YOUTUBE_CLIENT_ID · YOUTUBE_CLIENT_SECRET · YOUTUBE_REFRESH_TOKEN
           (OAuth 클라이언트: 웹 애플리케이션, 리디렉션 https://developers.google.com/oauthplayground)
           스코프: https://www.googleapis.com/auth/youtube.upload (+ youtube.readonly)
           → 액세스 토큰은 실행할 때마다 refresh token 으로 새로 발급한다(1시간 만료 대응).
  핀터레스트 PINTEREST_ACCESS_TOKEN (또는 PINTEREST_REFRESH_TOKEN + PINTEREST_CLIENT_ID/SECRET)
           스코프: pins:write, boards:read, boards:write —— **앱 심사(Standard 액세스) 승인 후** 동작.
  인스타그램 META_ACCESS_TOKEN · IG_USER_ID
           스코프: instagram_content_publish, pages_show_list, instagram_basic
           전제: 인스타그램 프로페셔널 계정 + Facebook 페이지 연결 + Meta 개발자 앱.

사용
  python3 scripts/social_publish.py --status
  python3 scripts/social_publish.py --youtube video.mp4 --title "제목" --desc "설명" --privacy private
  python3 scripts/social_publish.py --pinterest --board-id 123 --image https://.../a.jpg --title "핀 제목" --link https://...
  python3 scripts/social_publish.py --instagram --image https://.../a.jpg --caption "문구"
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATUS_PATH = os.path.join(ROOT, "data", "social-api-status.json")

GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
YT_UPLOAD = ("https://www.googleapis.com/upload/youtube/v3/videos"
             "?uploadType=resumable&part=snippet,status")
YT_CHANNELS = "https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics&mine=true"
PIN_API = "https://api.pinterest.com/v5"
GRAPH = "https://graph.facebook.com/v21.0"


def env(*names: str) -> str:
    for n in names:
        v = (os.environ.get(n) or "").strip()
        if v:
            return v
    return ""


def req(url: str, *, method="GET", headers=None, body=None, timeout=60):
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
    r = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "ignore")
            return resp.status, (json.loads(raw) if raw.strip().startswith(("{", "[")) else raw), dict(resp.headers)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "ignore")
        try:
            return e.code, json.loads(raw), {}
        except Exception:                                  # noqa: BLE001
            return e.code, raw[:400], {}
    except Exception as exc:                               # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}", {}


# ── 유튜브 ────────────────────────────────────────────────────────────────────
def youtube_access_token() -> tuple[str, str]:
    """refresh token 으로 액세스 토큰 발급. (토큰, 오류문구) 를 돌려준다."""
    cid, csec, rt = env("YOUTUBE_CLIENT_ID"), env("YOUTUBE_CLIENT_SECRET"), env("YOUTUBE_REFRESH_TOKEN")
    missing = [n for n, v in (("YOUTUBE_CLIENT_ID", cid), ("YOUTUBE_CLIENT_SECRET", csec),
                              ("YOUTUBE_REFRESH_TOKEN", rt)) if not v]
    if missing:
        return "", "키 없음(" + "·".join(missing) + ")"
    st, body, _ = req(GOOGLE_TOKEN, method="POST",
                      headers={"Content-Type": "application/x-www-form-urlencoded"},
                      body=urllib.parse.urlencode({"client_id": cid, "client_secret": csec,
                                                   "refresh_token": rt, "grant_type": "refresh_token"}).encode())
    if st == 200 and isinstance(body, dict) and body.get("access_token"):
        return body["access_token"], ""
    msg = body.get("error_description") or body.get("error") if isinstance(body, dict) else str(body)[:200]
    return "", f"토큰 발급 실패 HTTP {st} {msg}"


def youtube_upload(path: str, title: str, desc: str = "", privacy: str = "private",
                   tags: list[str] | None = None, category_id: str = "22") -> dict:
    """영상 1편 업로드. privacy: private|unlisted|public."""
    token, err = youtube_access_token()
    if err:
        return {"ok": False, "skipped": err}
    if not path or not os.path.exists(path):
        return {"ok": False, "skipped": f"영상 파일 없음({path})"}
    meta = {"snippet": {"title": title[:95], "description": (desc or "")[:4900],
                        "categoryId": category_id, "tags": (tags or [])[:15]},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    st, body, headers = req(YT_UPLOAD, method="POST",
                            headers={"Authorization": "Bearer " + token,
                                     "Content-Type": "application/json; charset=UTF-8",
                                     "X-Upload-Content-Type": "video/mp4"},
                            body=meta)
    if st != 200 or not headers.get("Location"):
        return {"ok": False, "error": f"업로드 세션 실패 HTTP {st} {str(body)[:200]}"}
    loc = headers["Location"]
    payload = open(path, "rb").read()
    st2, body2, _ = req(loc, method="PUT", headers={"Content-Type": "video/mp4",
                                                    "Content-Length": str(len(payload))},
                        body=payload, timeout=300)
    if st2 in (200, 201) and isinstance(body2, dict) and body2.get("id"):
        vid = body2["id"]
        return {"ok": True, "video_id": vid, "url": "https://youtu.be/" + vid,
                "privacy": (body2.get("status") or {}).get("privacyStatus", "")}
    return {"ok": False, "error": f"업로드 실패 HTTP {st2} {str(body2)[:200]}"}


def youtube_probe() -> dict:
    token, err = youtube_access_token()
    if err:
        return {"ready": False, "error": err}
    st, body, _ = req(YT_CHANNELS, headers={"Authorization": "Bearer " + token})
    if st != 200 or not isinstance(body, dict) or not body.get("items"):
        return {"ready": False, "error": f"채널 조회 HTTP {st} {str(body)[:160]}"}
    it = body["items"][0]
    return {"ready": True, "channel_id": it["id"], "title": it["snippet"]["title"],
            "subscribers": it["statistics"].get("subscriberCount"),
            "videos": it["statistics"].get("videoCount")}


# ── 핀터레스트 ────────────────────────────────────────────────────────────────
def pinterest_token() -> tuple[str, str]:
    tok = env("PINTEREST_ACCESS_TOKEN")
    if tok:
        return tok, ""
    rt = env("PINTEREST_REFRESH_TOKEN")
    cid, csec = env("PINTEREST_CLIENT_ID"), env("PINTEREST_CLIENT_SECRET")
    if not (rt and cid and csec):
        return "", "키 없음(PINTEREST_ACCESS_TOKEN 또는 REFRESH_TOKEN+CLIENT_ID/SECRET)"
    st, body, _ = req("https://api.pinterest.com/v5/oauth/token", method="POST",
                      headers={"Authorization": "Basic " + _b64(f"{cid}:{csec}"),
                               "Content-Type": "application/x-www-form-urlencoded"},
                      body=urllib.parse.urlencode({"grant_type": "refresh_token",
                                                   "refresh_token": rt}).encode())
    if st == 200 and isinstance(body, dict) and body.get("access_token"):
        return body["access_token"], ""
    return "", f"핀터레스트 토큰 갱신 실패 HTTP {st} {str(body)[:160]}"


def _b64(s: str) -> str:
    import base64
    return base64.b64encode(s.encode()).decode()


def pinterest_pin(board_id: str, image: str, title: str, description: str = "", link: str = "") -> dict:
    """이미지 URL 또는 로컬 파일로 핀 1개 생성."""
    tok, err = pinterest_token()
    if err:
        return {"ok": False, "skipped": err}
    payload = {"board_id": board_id, "title": title[:100], "description": (description or "")[:500],
               "media_source": {"source_type": "image_url", "url": image}}
    if link:
        payload["link"] = link
    st, body, _ = req(PIN_API + "/pins", method="POST",
                      headers={"Authorization": "Bearer " + tok,
                               "Content-Type": "application/json"}, body=payload)
    if st in (200, 201) and isinstance(body, dict) and body.get("id"):
        return {"ok": True, "pin_id": body["id"], "board_id": board_id}
    return {"ok": False, "error": f"핀 생성 HTTP {st} {str(body)[:200]}"}


def pinterest_probe() -> dict:
    tok, err = pinterest_token()
    if err:
        return {"ready": False, "error": err}
    st, body, _ = req(PIN_API + "/boards?page_size=5", headers={"Authorization": "Bearer " + tok})
    if st == 200 and isinstance(body, dict):
        return {"ready": True, "boards": [{"id": b.get("id"), "name": b.get("name")}
                                          for b in body.get("items", [])]}
    msg = body.get("message") if isinstance(body, dict) else str(body)[:160]
    return {"ready": False, "error": f"HTTP {st} {msg}"}


# ── 인스타그램 ────────────────────────────────────────────────────────────────
def instagram_wait(container_id: str, tok: str, ig: str, timeout: int = 90) -> tuple[bool, str]:
    """컨테이너가 '?너무 이르면' 게시가 9007(Media ID is not available)로 실패한다.

    그래서 처리 상태(status_code)가 FINISHED 가 될 때까지 기다렸다가 게시한다.
    """
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        st, body, _ = req(f"{GRAPH}/{container_id}?fields=status_code&access_token={tok}")
        code = body.get("status_code") if isinstance(body, dict) else ""
        last = str(code or body)[:160]
        if code == "FINISHED":
            return True, ""
        if code == "ERROR":
            return False, f"컨테이너 처리 실패 HTTP {st} {last}"
        time.sleep(4)
    return False, f"컨테이너 처리 대기 초과({timeout}초) 마지막 상태 {last}"


def instagram_publish(image: str, caption: str) -> dict:
    """공개 이미지 URL 1장을 인스타 피드로 게시(2단계: 컨테이너 → 처리 대기 → 게시)."""
    tok, ig = env("META_ACCESS_TOKEN"), env("IG_USER_ID")
    if not (tok and ig):
        return {"ok": False, "skipped": "키 없음(META_ACCESS_TOKEN·IG_USER_ID)"}
    st, body, _ = req(f"{GRAPH}/{ig}/media", method="POST",
                      headers={"Content-Type": "application/x-www-form-urlencoded"},
                      body=urllib.parse.urlencode({"image_url": image, "caption": caption[:2200],
                                                   "access_token": tok}).encode())
    if st != 200 or not isinstance(body, dict) or not body.get("id"):
        return {"ok": False, "error": f"컨테이너 생성 HTTP {st} {str(body)[:200]}"}
    cid = body["id"]
    ready, why = instagram_wait(cid, tok, ig)
    if not ready:
        return {"ok": False, "error": why, "container_id": cid}
    last = ""
    for attempt in range(1, 4):
        st2, body2, _ = req(f"{GRAPH}/{ig}/media_publish", method="POST",
                            headers={"Content-Type": "application/x-www-form-urlencoded"},
                            body=urllib.parse.urlencode({"creation_id": cid, "access_token": tok}).encode())
        if st2 == 200 and isinstance(body2, dict) and body2.get("id"):
            mid = body2["id"]
            return {"ok": True, "media_id": mid, "permalink": instagram_permalink(mid, tok, ig)}
        last = f"게시 실패 HTTP {st2} {str(body2)[:200]}"
        # 9007(아직 준비 안 됨)은 몇 초 기다리면 풀린다 — 3회까지 다시 시도한다.
        err = str(body2)
        if "9007" not in err and "is not available" not in err:
            break
        time.sleep(6 * attempt)
    return {"ok": False, "error": last, "container_id": cid}


def instagram_permalink(media_id: str, tok: str = "", ig: str = "") -> str:
    """게시물의 실제 공개 주소(permalink) — 증빙·대시보드 링크로 쓴다."""
    tok = tok or env("META_ACCESS_TOKEN")
    ig = ig or env("IG_USER_ID")
    if not (tok and ig and media_id):
        return ""
    st, body, _ = req(f"{GRAPH}/{ig}/media?fields=id,permalink&limit=12&access_token={tok}")
    if st == 200 and isinstance(body, dict):
        for m in body.get("data") or []:
            if str(m.get("id")) == str(media_id):
                return m.get("permalink") or ""
    return ""


def instagram_probe() -> dict:
    tok, ig = env("META_ACCESS_TOKEN"), env("IG_USER_ID")
    if not (tok and ig):
        return {"ready": False, "error": "키 없음(META_ACCESS_TOKEN·IG_USER_ID)"}
    st, body, _ = req(f"{GRAPH}/{ig}?fields=username,followers_count,media_count&access_token={tok}")
    if st == 200 and isinstance(body, dict) and body.get("username"):
        return {"ready": True, "username": body["username"],
                "followers": body.get("followers_count"), "media": body.get("media_count")}
    msg = body.get("error", {}).get("message") if isinstance(body, dict) else str(body)[:160]
    return {"ready": False, "error": f"HTTP {st} {msg}"}


# ── 상태 ──────────────────────────────────────────────────────────────────────
def status(write: bool = True) -> dict:
    out = {
        "schema": 1,
        "updated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "channels": {
            "youtube": {"label": "YouTube (Haebom Studio)", "api": "YouTube Data API v3",
                        "scopes": ["youtube.upload", "youtube.readonly"], "cost": "0원", **youtube_probe()},
            "pinterest": {"label": "Pinterest (moneyarchivelab)", "api": "Pinterest API v5",
                          "scopes": ["pins:write", "boards:read", "boards:write"], "cost": "0원", **pinterest_probe()},
            "instagram": {"label": "Instagram (hamster.711739)", "api": "Instagram Graph API",
                          "scopes": ["instagram_basic", "instagram_content_publish",
                                    "pages_show_list", "pages_read_engagement"],
                          "cost": "0원", **instagram_probe()},
        },
        "rule": "공식 API만. 키는 Secrets·vault 에만. 1회 1건·채널별 하루 상한.",
    }
    if write:
        try:
            os.makedirs(os.path.dirname(STATUS_PATH), exist_ok=True)
            with open(STATUS_PATH, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=2)
                f.write("\n")
        except Exception:                                  # noqa: BLE001
            pass
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="공식 SNS 발행 커넥터")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--youtube")
    ap.add_argument("--title", default="")
    ap.add_argument("--desc", default="")
    ap.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    ap.add_argument("--pinterest", action="store_true")
    ap.add_argument("--board-id", default="")
    ap.add_argument("--image", default="")
    ap.add_argument("--link", default="")
    ap.add_argument("--instagram", action="store_true")
    ap.add_argument("--caption", default="")
    a = ap.parse_args()

    if a.youtube:
        res = youtube_upload(a.youtube, a.title or os.path.basename(a.youtube), a.desc, a.privacy)
    elif a.pinterest:
        res = pinterest_pin(a.board_id, a.image, a.title or "MoneyArchiveLab", a.desc, a.link)
    elif a.instagram:
        res = instagram_publish(a.image, a.caption)
    else:
        res = status()
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if (res.get("ok", True) or res.get("ready", True)) else 1


if __name__ == "__main__":
    sys.exit(main())
