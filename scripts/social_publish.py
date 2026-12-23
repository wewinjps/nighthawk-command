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
           (채널별: YOUTUBE_REFRESH_TOKEN_HAEBOM · _HAPPYTREE · _ELYSIAN · _MAEUM — scripts/yt_channels.py 참고)
  페이스북 META_ACCESS_TOKEN (페이지 권한 pages_manage_posts 필요) · FACEBOOK_PAGE_ID
  스레드   THREADS_ACCESS_TOKEN (threads_basic · threads_content_publish)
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
  python3 scripts/social_publish.py --facebook --message "문구" --link https://...
  python3 scripts/social_publish.py --threads --caption "문구"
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
# localizations(언어별 제목·설명)를 싣을 때는 part 에 localizations 를 반드시 포함해야 한다.
YT_UPLOAD_LOC = ("https://www.googleapis.com/upload/youtube/v3/videos"
                 "?uploadType=resumable&part=snippet,status,localizations")
YT_CAPTIONS = "https://www.googleapis.com/upload/youtube/v3/captions?part=snippet&uploadType=multipart"
YT_CHANNELS = "https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics&mine=true"
PIN_API = "https://api.pinterest.com/v5"
GRAPH = "https://graph.facebook.com/v21.0"
THREADS_GRAPH = "https://graph.threads.net/v1.0"
DEFAULT_PAGE_ID = "1507113559152434"        # 머니아카이브랩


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



# ── 실패 분류·자동 재시도 (2026-12-13 대표 지시 "업로드가 막히는 것을 실시간 개선") ──
import random as _random

RETRYABLE = {408, 425, 429, 500, 502, 503, 504}


def classify(st: int, body) -> str:
    """실패 원인을 구조화한다 — 재시도할 것과 아닌 것을 가른다."""
    txt = str(body or "")
    if st == 0:
        return "network"                      # 연결·타임아웃 → 재시도
    if st == 429:
        return "rate"                         # 호출 한도 → 대기 후 재시도
    if st in RETRYABLE:
        return "transient"                    # 서버 일시 오류 → 재시도
    if st in (200, 201):
        return "ok"
    if "9007" in txt or "is not available" in txt:
        return "not_ready"                    # 컨테이너 처리 지연 → 재시도
    if st == 401:
        return "auth"                         # 토큰 만료·무효 → 재발급/사람 필요
    if st == 403:
        return "perm"                         # 권한·심사 필요
    return "unknown"


def call_retry(fn, *, tries: int = 3, base: float = 3.0, cap: float = 45.0):
    """fn() -> (status, body, headers) 를 원인별로 재시도한다(지수 백오프 + 지터).

    돌려주는 값: (status, body, headers, attempts[list])
    """
    attempts: list[dict] = []
    st, body, headers = 0, "", {}
    for i in range(max(1, tries)):
        st, body, headers = fn()
        kind = classify(st, body)
        attempts.append({"try": i + 1, "http": st, "kind": kind,
                         "at": datetime.now(KST).isoformat(timespec="seconds")})
        if kind in ("ok", "auth", "perm", "unknown"):
            break
        if i + 1 >= tries:
            break
        wait = min(cap, base * (2 ** i)) * (0.7 + _random.random() * 0.6)
        time.sleep(wait)
    return st, body, headers, attempts


# ── 유튜브 ────────────────────────────────────────────────────────────────────
def youtube_access_token(token_env: str = "YOUTUBE_REFRESH_TOKEN") -> tuple[str, str]:
    """refresh token 으로 액세스 토큰 발급. (토큰, 오류문구) 를 돌려준다.

    token_env — 채널별 refresh token 환경변수 이름(기본: Haebom Studio).
    구글 계정이 다른 채널은 각 계정으로 OAuth 동의를 한 번 받아 그 토큰을 따로 넣어야 한다.
    """
    cid, csec, rt = env("YOUTUBE_CLIENT_ID"), env("YOUTUBE_CLIENT_SECRET"), env(token_env)
    missing = [n for n, v in (("YOUTUBE_CLIENT_ID", cid), ("YOUTUBE_CLIENT_SECRET", csec),
                              (token_env, rt)) if not v]
    if missing:
        return "", "키 없음(" + "·".join(missing) + ")"
    st, body, _hd, tries = call_retry(
        lambda: req(GOOGLE_TOKEN, method="POST",
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    body=urllib.parse.urlencode({"client_id": cid, "client_secret": csec,
                                                 "refresh_token": rt, "grant_type": "refresh_token"}).encode()),
        tries=3, base=2.0, cap=12.0)
    if st == 200 and isinstance(body, dict) and body.get("access_token"):
        return body["access_token"], ""
    msg = body.get("error_description") or body.get("error") if isinstance(body, dict) else str(body)[:200]
    return "", f"토큰 발급 실패 HTTP {st} {msg} (시도 {len(tries)}회, {tries[-1]['kind'] if tries else '-'})"


def youtube_upload(path: str, title: str, desc: str = "", privacy: str = "private",
                   tags: list[str] | None = None, category_id: str = "22",
                   token_env: str = "YOUTUBE_REFRESH_TOKEN",
                   *, localizations: dict | None = None, default_language: str = "",
                   default_audio_language: str = "", comment: str = "",
                   contains_synthetic_media: bool = True) -> dict:
    """영상 1편 업로드. privacy: private|unlisted|public. token_env 로 채널을 고른다.

    2026-12-13 대표 지시 — "올릴때 영상설명이나 이런것도 매번해라 · 국제설정 자기나라위주로":
      · `localizations` (en·ko·ja·es …) 를 함께 보내면 시청자 언어 설정에 맞춰 제목·설명이 그 언어로 보인다.
      · `default_language`/`default_audio_language` 는 영상의 기준 언어(검색·자막 정렬에 쓰인다).
      · 설명이 비어 있으면 업로드하지 않는다(빈 설명 금지).

    2026-12-21 대표 지시(#56974) — AI 생성물 의무 표시(YouTube A/S 정책):
      · 우리 채널의 영상은 전부 AI 생성·합성물이다(자동 문안 · TTS 음성 · 합성 BGM · 생성 이미지).
      · YouTube Data API v3 `status.containsSyntheticMedia`(Altered or Synthetic content 공개 플래그)를
        videos.insert 의 status 파트에 함께 보낸다(기본 True). 업로드 URL 의 part=snippet,status 에 status 가 포함된다.
      · API 스키마가 이 필드를 400 으로 거부하면(구 스키마 등) 이 필드만 빼고 한 번 더 시도하고
        `synthetic_media_flag: "rejected_by_api"` 로 기록한다 — 조용히 사라지지 않는다.
    """
    token, err = youtube_access_token(token_env)
    if err:
        return {"ok": False, "skipped": err}
    if not path or not os.path.exists(path):
        return {"ok": False, "skipped": f"영상 파일 없음({path})"}
    if not str(desc or "").strip():
        return {"ok": False, "skipped": "설명(description) 비어 있음 — 매 영상 설명 필수"}
    snippet = {"title": title[:95], "description": (desc or "")[:4900],
               "categoryId": category_id, "tags": (tags or [])[:15]}
    if default_language:
        snippet["defaultLanguage"] = default_language
    if default_audio_language:
        snippet["defaultAudioLanguage"] = default_audio_language
    # 2026-12-21(대표 지시): AI 로 만든 영상은 업로드 때부터 '변경된/합성 콘텐츠' 플래그를 기본으로 넣는다.
    #   → YouTube Studio 에서 시청자에게 AI 생성 사실을 투명하게 알리고, 정책 위반 플래그를 예방한다.
    # 2026-12-21 #56974: API 가 이 필드를 400 으로 거부하면(구 스키마) 필드만 빼고 재시도한다 — synthetic_flag 로 기록.
    status: dict = {"privacyStatus": privacy, "selfDeclaredMadeForKids": False,
                    "containsSyntheticMedia": bool(contains_synthetic_media)}
    meta: dict = {"snippet": snippet, "status": status}
    synthetic_flag = "sent" if contains_synthetic_media else "off"
    loc = {k: v for k, v in (localizations or {}).items()
           if isinstance(v, dict) and (v.get("title") or v.get("description"))}
    if loc:
        meta["localizations"] = {k: {"title": str(v.get("title") or "")[:95],
                                      "description": str(v.get("description") or "")[:4900]}
                                  for k, v in list(loc.items())[:20]}
    url = YT_UPLOAD_LOC if loc else YT_UPLOAD
    st, body, headers, s_tries = call_retry(
        lambda: req(url, method="POST",
                    headers={"Authorization": "Bearer " + token,
                             "Content-Type": "application/json; charset=UTF-8",
                             "X-Upload-Content-Type": "video/mp4"},
                    body=meta),
        tries=3, base=4.0, cap=30.0)
    # 현지화·합성 표시가 거절되면(4xx) 그 필드만 빼고 한 번 다시 — 영상은 반드시 나가야 한다.
    if st not in (200,) and 400 <= int(st or 0) < 500 and (loc or meta["status"].get("containsSyntheticMedia")):
        dropped: list[str] = []
        if loc:
            meta.pop("localizations", None)
            dropped.append("localizations")
        if "containsSyntheticMedia" in meta["status"] and \
                "containssyntheticmedia" in str(body).lower():
            meta["status"].pop("containsSyntheticMedia", None)
            synthetic_flag = "rejected_by_api"
            dropped.append("containsSyntheticMedia")
        st, body, headers, s_tries = call_retry(
            lambda: req(YT_UPLOAD, method="POST",
                        headers={"Authorization": "Bearer " + token,
                                 "Content-Type": "application/json; charset=UTF-8",
                                 "X-Upload-Content-Type": "video/mp4"},
                        body=meta),
            tries=2, base=3.0, cap=15.0)
        if st == 200 and headers.get("Location"):
            print(f"[yt] 업로드 세션 거절 → {', '.join(dropped)} 없이 업로드")
    if st != 200 or not headers.get("Location"):
        return {"ok": False, "error": f"업로드 세션 실패 HTTP {st} {str(body)[:200]}",
                "error_kind": classify(st, body), "attempts": s_tries}
    loc_url = headers["Location"]
    payload = open(path, "rb").read()
    st2, body2, _h2, p_tries = call_retry(
        lambda: req(loc_url, method="PUT", headers={"Content-Type": "video/mp4",
                                                     "Content-Length": str(len(payload))},
                    body=payload, timeout=300),
        tries=3, base=6.0, cap=60.0)
    if st2 in (200, 201) and isinstance(body2, dict) and body2.get("id"):
        vid = body2["id"]
        # 🔗 제휴 링크는 설명란 + 댓글창 두 곳 — 설명에 넣었어도 첫 댓글을 자동으로 남긴다.
        cmt = youtube_comment(vid, comment, token_env) if str(comment or "").strip() else {}
        # 쓰기 응답은 containsSyntheticMedia 를 되돌려 준다(문서: echoed in write responses) — 기록으로 남긴다.
        echoed = (body2.get("status") or {}).get("containsSyntheticMedia") if isinstance(body2.get("status"), dict) else None
        sent_flag = synthetic_flag == "sent"
        return {"ok": True, "video_id": vid, "url": "https://youtu.be/" + vid, "comment": cmt,
                "privacy": (body2.get("status") or {}).get("privacyStatus", ""),
                "localizations": sorted(meta.get("localizations", {}).keys()),
                "default_language": default_language or "",
                "contains_synthetic_media": bool(echoed) if echoed is not None else sent_flag,
                "synthetic_media_flag": synthetic_flag,
                "attempts": s_tries + p_tries}
    return {"ok": False, "error": f"업로드 실패 HTTP {st2} {str(body2)[:200]}",
            "error_kind": classify(st2, body2), "attempts": s_tries + p_tries}


def _multipart(parts: list[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    """multipart/related 본문을 직접 만든다(외부 라이브러리 0)."""
    b = "===nighthawk" + str(int(time.time() * 1000))
    out = b""
    for ctype, disp, data in parts:
        out += f"--{b}\r\nContent-Type: {ctype}\r\n".encode()
        if disp:
            out += f"Content-Disposition: {disp}\r\n".encode()
        out += b"\r\n" + data + b"\r\n"
    out += f"--{b}--\r\n".encode()
    return out, f"multipart/related; boundary={b}"


def youtube_caption_upload(video_id: str, srt_text: str, *, language: str = "en",
                           name: str = "English", token_env: str = "YOUTUBE_REFRESH_TOKEN",
                           is_draft: bool = False) -> dict:
    """자막 트랙 1개 업로드 (captions.insert, multipart).

    실패해도 영상은 그대로 살아 있어야 하므로 호출부는 결과를 기록만 하고 계속 간다.
    범위(scope)가 없으면 403 이 온다 — 그때는 '자막은 화면·설명의 이중언어로 대신한다'로 남긴다.
    """
    token, err = youtube_access_token(token_env)
    if err:
        return {"ok": False, "skipped": err}
    if not video_id or not (srt_text or "").strip():
        return {"ok": False, "skipped": "자막 본문 없음"}
    snippet = {"videoId": video_id, "language": language, "name": name[:150], "isDraft": bool(is_draft)}
    # captions.insert 요청 본문은 Caption 리소스 — 반드시 {"snippet": {...}} 로 감싸야 한다.
    #   2026-12-22: 재동의(force-ssl) 후 403 이 400 으로 바뀌었는데 원인이 이 누락이었다
    #   ("Confirm that the request specifies valid values for the snippet.language, snippet.name, snippet.videoId").
    meta = {"snippet": snippet}
    body, ctype = _multipart([("application/json; charset=UTF-8", "", json.dumps(meta).encode("utf-8")),
                              ("application/octet-stream", 'form-data; name="file"; filename="caption.srt"',
                               srt_text.encode("utf-8"))])
    st, res, _hd, tries = call_retry(
        lambda: req(YT_CAPTIONS, method="POST",
                    headers={"Authorization": "Bearer " + token, "Content-Type": ctype}, body=body),
        tries=2, base=3.0, cap=15.0)
    if st in (200, 201) and isinstance(res, dict) and res.get("id"):
        return {"ok": True, "caption_id": res["id"], "language": language, "name": name}
    msg = res.get("error", {}).get("message") if isinstance(res, dict) and isinstance(res.get("error"), dict) else str(res)[:200]
    return {"ok": False, "error": f"자막 업로드 HTTP {st} {msg}", "attempts": tries}


def youtube_probe(token_env: str = "YOUTUBE_REFRESH_TOKEN") -> dict:
    token, err = youtube_access_token(token_env)
    if err:
        return {"ready": False, "error": err}
    st, body, _ = req(YT_CHANNELS, headers={"Authorization": "Bearer " + token})
    if st != 200 or not isinstance(body, dict) or not body.get("items"):
        return {"ready": False, "error": f"채널 조회 HTTP {st} {str(body)[:160]}"}
    it = body["items"][0]
    return {"ready": True, "channel_id": it["id"], "title": it["snippet"]["title"],
            "subscribers": it["statistics"].get("subscriberCount"),
            "videos": it["statistics"].get("videoCount"), "token_env": token_env}


# ── 핀터레스트 ────────────────────────────────────────────────────────────────
def youtube_comment(video_id: str, text: str, token_env: str = "YOUTUBE_REFRESH_TOKEN") -> dict:
    """내 영상에 첫 댓글 1개 — 제휴 링크는 설명란과 **댓글창** 두 곳에 둔다(2026-12-13 대표 지시).

    commentThreads.insert 는 youtube.force-ssl 범위가 필요하다. 범위가 없으면 403 이 오는데,
    그때는 실패로 회차를 멈추지 않고 '설명란에 링크 있음 · 댓글 권한 필요'로 기록만 남긴다.
    """
    token, err = youtube_access_token(token_env)
    if err:
        return {"ok": False, "skipped": err}
    if not video_id or not str(text or "").strip():
        return {"ok": False, "skipped": "댓글 문안 없음"}
    body = {"snippet": {"videoId": video_id,
                        "topLevelComment": {"snippet": {"textOriginal": str(text)[:9000]}}}}
    st, res, _h = req("https://www.googleapis.com/youtube/v3/commentThreads?part=snippet",
                      method="POST", headers={"Authorization": "Bearer " + token,
                                              "Content-Type": "application/json"}, body=body)
    if st == 200 and isinstance(res, dict) and res.get("id"):
        return {"ok": True, "comment_id": res["id"]}
    msg = res.get("error", {}).get("message") if isinstance(res, dict) and isinstance(res.get("error"), dict) else str(res)[:200]
    return {"ok": False, "error": f"댓글 HTTP {st} {msg}",
            "hint": "youtube.force-ssl 범위가 필요합니다" if st in (401, 403) else ""}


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


# ⚠️ AI 정책 감시 2026-12-24 08:33 — Meta(IG/FB) 2026-12-02 공식 정책:
#    실사형 AI 라벨 누락 시 추천 전면 차단(반복 시 계정 전체 차단).
#    Meta Graph API 에는 YouTube containsSyntheticMedia 같은 네이티브 AI 라벨 필드가 없다.
#    → 캡션 첫 줄 'AI 생성 미디어 포함' 텍스트 라벨을 100% 유지하고, 실사형 AI 영상은
#      인스타/페이스북 앱에서 'AI 라벨'을 직접 표시한다(자동 게시로 대체 불가).
META_AI_LABEL_NOTE = ("Meta 2026-12-02: 실사형 AI 라벨 누락 시 추천 전면 차단 — 캡션 'AI 생성 미디어 포함' "
                      "텍스트 라벨 필수 · 실사형 AI 영상은 앱에서 Meta 네이티브 AI 라벨 직접 표시(API 필드 없음)")


def instagram_publish(image: str, caption: str, comment: str = "") -> dict:
    """공개 이미지 URL 1장을 인스타 피드로 게시(2단계: 컨테이너 → 처리 대기 → 게시)."""
    tok, ig = env("META_ACCESS_TOKEN"), env("IG_USER_ID")
    if not (tok and ig):
        return {"ok": False, "skipped": "키 없음(META_ACCESS_TOKEN·IG_USER_ID)"}
    st, body, _h, c_tries = call_retry(
        lambda: req(f"{GRAPH}/{ig}/media", method="POST",
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    body=urllib.parse.urlencode({"image_url": image, "caption": caption[:2200],
                                                 "access_token": tok}).encode()),
        tries=3, base=4.0, cap=30.0)
    if st != 200 or not isinstance(body, dict) or not body.get("id"):
        return {"ok": False, "error": f"컨테이너 생성 HTTP {st} {str(body)[:200]}",
                "error_kind": classify(st, body), "attempts": c_tries}
    cid = body["id"]
    ready, why = instagram_wait(cid, tok, ig)
    if not ready:
        return {"ok": False, "error": why, "error_kind": "not_ready", "container_id": cid,
                "attempts": c_tries}
    last = ""
    for attempt in range(1, 4):
        st2, body2, _ = req(f"{GRAPH}/{ig}/media_publish", method="POST",
                            headers={"Content-Type": "application/x-www-form-urlencoded"},
                            body=urllib.parse.urlencode({"creation_id": cid, "access_token": tok}).encode())
        if st2 == 200 and isinstance(body2, dict) and body2.get("id"):
            mid = body2["id"]
            # 🔗 인스타는 본문 링크가 안 눌린다 — 첫 댓글에 링크를 남긴다(대표 지시 2026-12-13).
            cmt = instagram_comment(mid, comment) if str(comment or "").strip() else {}
            return {"ok": True, "media_id": mid, "permalink": instagram_permalink(mid, tok, ig),
                    "comment": cmt}
        last = f"게시 실패 HTTP {st2} {str(body2)[:200]}"
        # 9007(아직 준비 안 됨)은 몇 초 기다리면 풀린다 — 3회까지 다시 시도한다.
        kind = classify(st2, body2)
        if kind not in ("not_ready", "transient", "rate", "network"):
            break
        time.sleep(min(30, 6 * attempt))
    return {"ok": False, "error": last, "error_kind": classify(st2, body2), "container_id": cid,
            "attempts": c_tries}


def instagram_publish_reel(video_url: str, caption: str, comment: str = "",
                           share_to_feed: bool = True) -> dict:
    """공개 영상 URL 1개를 인스타 릴스로 게시(컨테이너 → 처리 대기 → 게시).

    2026-12-14 대표 지시: 부계정(@hamster.711739)은 쿠팡 파트너스·제휴 상품 릴스를
    '카드형/시네마틱'으로 올린다. 영상은 저장소 Pages 의 공개 URL 이어야 한다(로컬 파일 불가).
    """
    tok, ig = env("META_ACCESS_TOKEN"), env("IG_USER_ID")
    if not (tok and ig):
        return {"ok": False, "skipped": "키 없음(META_ACCESS_TOKEN·IG_USER_ID)"}
    st, body, _h, c_tries = call_retry(
        lambda: req(f"{GRAPH}/{ig}/media", method="POST",
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    body=urllib.parse.urlencode({"media_type": "REELS", "video_url": video_url,
                                                 "caption": caption[:2200],
                                                 "share_to_feed": "true" if share_to_feed else "false",
                                                 "access_token": tok}).encode()),
        tries=3, base=4.0, cap=30.0)
    if st != 200 or not isinstance(body, dict) or not body.get("id"):
        return {"ok": False, "error": f"릴스 컨테이너 생성 HTTP {st} {str(body)[:200]}",
                "error_kind": classify(st, body), "attempts": c_tries}
    cid = body["id"]
    ready, why = instagram_wait(cid, tok, ig, timeout=300)      # 영상은 처리 시간이 더 걸린다
    if not ready:
        return {"ok": False, "error": why, "error_kind": "not_ready", "container_id": cid,
                "attempts": c_tries}
    last = ""
    for attempt in range(1, 4):
        st2, body2, _ = req(f"{GRAPH}/{ig}/media_publish", method="POST",
                            headers={"Content-Type": "application/x-www-form-urlencoded"},
                            body=urllib.parse.urlencode({"creation_id": cid,
                                                         "access_token": tok}).encode())
        if st2 == 200 and isinstance(body2, dict) and body2.get("id"):
            mid = body2["id"]
            cmt = instagram_comment(mid, comment) if str(comment or "").strip() else {}
            return {"ok": True, "media_id": mid, "permalink": instagram_permalink(mid, tok, ig),
                    "comment": cmt}
        last = f"게시 실패 HTTP {st2} {str(body2)[:200]}"
        kind = classify(st2, body2)
        if kind not in ("not_ready", "transient", "rate", "network"):
            break
        time.sleep(min(30, 6 * attempt))
    return {"ok": False, "error": last, "container_id": cid, "attempts": c_tries}


def instagram_comment(media_id: str, message: str) -> dict:
    """내 인스타 게시물 첫 댓글 — 본문에 없는 클릭 경로를 댓글에 둔다."""
    tok, ig = env("META_ACCESS_TOKEN"), env("IG_USER_ID")
    if not (tok and ig):
        return {"ok": False, "skipped": "키 없음(META_ACCESS_TOKEN·IG_USER_ID)"}
    st, body, _ = req(f"{GRAPH}/{media_id}/comments", method="POST",
                      headers={"Content-Type": "application/x-www-form-urlencoded"},
                      body=urllib.parse.urlencode({"message": str(message)[:2200],
                                                   "access_token": tok}).encode())
    if st == 200 and isinstance(body, dict) and body.get("id"):
        return {"ok": True, "comment_id": body["id"]}
    msg = body.get("error", {}).get("message") if isinstance(body, dict) else str(body)[:160]
    return {"ok": False, "error": f"댓글 HTTP {st} {msg}"}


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


# ── 페이스북 페이지 ──────────────────────────────────────────────────────────
def facebook_page_token() -> tuple[str, str, str]:
    """(페이지 토큰, 페이지 ID, 오류). 사용자 토큰은 pages_show_list 로 페이지 토큰을 받아 쓴다."""
    page_id = env("FACEBOOK_PAGE_ID", "META_PAGE_ID") or DEFAULT_PAGE_ID
    direct = env("FACEBOOK_PAGE_TOKEN")
    if direct:
        return direct, page_id, ""
    tok = env("META_ACCESS_TOKEN")
    if not tok:
        return "", page_id, "키 없음(META_ACCESS_TOKEN)"
    st, body, _ = req(f"{GRAPH}/{page_id}?fields=access_token&access_token={tok}")
    if st == 200 and isinstance(body, dict) and body.get("access_token"):
        return body["access_token"], page_id, ""
    msg = body.get("error", {}).get("message") if isinstance(body, dict) else str(body)[:160]
    return "", page_id, f"페이지 토큰 발급 실패 HTTP {st} {msg}"


def facebook_publish(message: str, link: str = "", image: str = "", comment: str = "") -> dict:
    """페이지에 글 1건 — 이미지가 있으면 사진 게시, 없으면 링크/텍스트 게시."""
    ptok, page_id, err = facebook_page_token()
    if err:
        return {"ok": False, "skipped": err}
    if image and str(image).startswith("https://"):
        st, body, _ = req(f"{GRAPH}/{page_id}/photos", method="POST",
                          headers={"Content-Type": "application/x-www-form-urlencoded"},
                          body=urllib.parse.urlencode({"url": image, "caption": (message or "")[:5000],
                                                       "access_token": ptok}).encode())
    else:
        payload = {"message": (message or "")[:5000], "access_token": ptok}
        if link:
            payload["link"] = link
        st, body, _ = req(f"{GRAPH}/{page_id}/feed", method="POST",
                          headers={"Content-Type": "application/x-www-form-urlencoded"},
                          body=urllib.parse.urlencode(payload).encode())
    if st == 200 and isinstance(body, dict) and (body.get("id") or body.get("post_id")):
        pid = body.get("post_id") or body.get("id")
        # 🔗 본문 + 댓글창 링크 — 포스트 직후 같은 주소를 첫 댓글로 남긴다(대표 지시 2026-12-13).
        cmt_text = (comment or (link and ("구매·자세히 보기: " + link)) or "").strip()
        cmt = facebook_comment(pid, cmt_text, ptok if not link else ptok) if cmt_text else {}
        return {"ok": True, "post_id": pid, "url": f"https://www.facebook.com/{pid}",
                "page_id": page_id, "comment": cmt}
    msg = body.get("error", {}).get("message") if isinstance(body, dict) else str(body)[:200]
    code = body.get("error", {}).get("code") if isinstance(body, dict) else ""
    return {"ok": False, "error": f"게시 실패 HTTP {st} ({code}) {(msg or '')[:220]}",
            "hint": "페이지 게시는 pages_manage_posts + pages_read_engagement 가 모두 필요"}


def facebook_comment(post_id: str, message: str, ptok: str = "") -> dict:
    """내 페이지 글에 첫 댓글 — 링크가 댓글창에서 바로 눌린다."""
    if not str(message or "").strip():
        return {"ok": False, "skipped": "댓글 문안 없음"}
    if not ptok:
        ptok, _pid, err = facebook_page_token()
        if err:
            return {"ok": False, "skipped": err}
    st, body, _ = req(f"{GRAPH}/{post_id}/comments", method="POST",
                      headers={"Content-Type": "application/x-www-form-urlencoded"},
                      body=urllib.parse.urlencode({"message": str(message)[:8000],
                                                   "access_token": ptok}).encode())
    if st == 200 and isinstance(body, dict) and body.get("id"):
        return {"ok": True, "comment_id": body["id"]}
    msg = body.get("error", {}).get("message") if isinstance(body, dict) else str(body)[:160]
    return {"ok": False, "error": f"댓글 HTTP {st} {msg}"}


def facebook_probe() -> dict:
    """페이지 연결 상태 — 실제 게시 없이 '지금 올릴 수 있는 권한인지'까지 본다."""
    ptok, page_id, err = facebook_page_token()
    if err:
        return {"ready": False, "error": err}
    st, page, _ = req(f"{GRAPH}/{page_id}?fields=id,name,fan_count,followers_count&access_token={ptok}")
    if st != 200 or not isinstance(page, dict) or not page.get("id"):
        msg = page.get("error", {}).get("message") if isinstance(page, dict) else str(page)[:160]
        return {"ready": False, "error": f"페이지 조회 HTTP {st} {msg}"}
    scopes: list[str] = []
    tok = env("META_ACCESS_TOKEN")
    if tok:
        st2, perms, _ = req(f"{GRAPH}/me/permissions?access_token={tok}")
        if st2 == 200 and isinstance(perms, dict):
            scopes = [p.get("permission") for p in perms.get("data") or [] if p.get("status") == "granted"]
    need = ["pages_manage_posts", "pages_read_engagement"]
    missing = [s for s in need if scopes and s not in scopes]
    return {"ready": bool(scopes) and not missing, "page_id": page_id, "page_name": page.get("name"),
            "followers": page.get("followers_count"), "scopes": scopes, "missing": missing,
            "hint": "" if not missing else ("토큰에 " + "·".join(missing) + " 없음 — "
                                            "Meta 앱 권한 추가 후 시스템 사용자 토큰을 다시 발급해야 게시 가능")}


# ── 스레드(Threads) ──────────────────────────────────────────────────────────
def threads_publish(text: str, image: str = "", reply: str = "") -> dict:
    """스레드 글 1건 — 이미지가 있으면 IMAGE, 없으면 TEXT. (컨테이너 → 게시 2단계)"""
    tok = env("THREADS_ACCESS_TOKEN")
    user = env("THREADS_USER_ID") or "me"
    if not tok:
        return {"ok": False, "skipped": "키 없음(THREADS_ACCESS_TOKEN)"}
    payload = {"access_token": tok, "text": (text or "")[:500]}
    if image and str(image).startswith("https://"):
        payload.update({"media_type": "IMAGE", "image_url": image})
    else:
        payload["media_type"] = "TEXT"
    st, body, _ = req(f"{THREADS_GRAPH}/{user}/threads", method="POST",
                      headers={"Content-Type": "application/x-www-form-urlencoded"},
                      body=urllib.parse.urlencode(payload).encode())
    if st != 200 or not isinstance(body, dict) or not body.get("id"):
        msg = body.get("error", {}).get("message") if isinstance(body, dict) else str(body)[:200]
        return {"ok": False, "error": f"컨테이너 생성 HTTP {st} {msg}"}
    cid = body["id"]
    time.sleep(12)                                        # 처리 대기(짧으면 4279009)
    for attempt in range(1, 4):
        st2, body2, _ = req(f"{THREADS_GRAPH}/{user}/threads_publish", method="POST",
                            headers={"Content-Type": "application/x-www-form-urlencoded"},
                            body=urllib.parse.urlencode({"creation_id": cid, "access_token": tok}).encode())
        if st2 == 200 and isinstance(body2, dict) and body2.get("id"):
            mid = body2["id"]
            rep = threads_reply(mid, reply) if str(reply or "").strip() else {}
            return {"ok": True, "media_id": mid, "reply": rep,
                    "url": threads_permalink(mid, tok, user) or f"https://www.threads.net/@me/post/{mid}"}
        if attempt == 3:
            msg = body2.get("error", {}).get("message") if isinstance(body2, dict) else str(body2)[:200]
            return {"ok": False, "error": f"게시 실패 HTTP {st2} {msg}", "container_id": cid}
        time.sleep(8 * attempt)
    return {"ok": False, "error": "게시 실패"}


def threads_reply(post_id: str, text: str) -> dict:
    """내 스레드 글에 답글 1개 — 링크는 첫 답글에 둔다."""
    tok = env("THREADS_ACCESS_TOKEN")
    user = env("THREADS_USER_ID") or "me"
    if not tok:
        return {"ok": False, "skipped": "키 없음(THREADS_ACCESS_TOKEN)"}
    payload = {"access_token": tok, "media_type": "TEXT", "text": str(text)[:500],
               "reply_to_id": str(post_id)}
    st, body, _ = req(f"{THREADS_GRAPH}/{user}/threads", method="POST",
                      headers={"Content-Type": "application/x-www-form-urlencoded"},
                      body=urllib.parse.urlencode(payload).encode())
    if st != 200 or not isinstance(body, dict) or not body.get("id"):
        msg = body.get("error", {}).get("message") if isinstance(body, dict) else str(body)[:160]
        return {"ok": False, "error": f"답글 컨테이너 HTTP {st} {msg}"}
    cid = body["id"]
    time.sleep(10)
    st2, body2, _ = req(f"{THREADS_GRAPH}/{user}/threads_publish", method="POST",
                        headers={"Content-Type": "application/x-www-form-urlencoded"},
                        body=urllib.parse.urlencode({"creation_id": cid, "access_token": tok}).encode())
    if st2 == 200 and isinstance(body2, dict) and body2.get("id"):
        return {"ok": True, "reply_id": body2["id"]}
    return {"ok": False, "error": f"답글 게시 HTTP {st2}"}


def threads_permalink(media_id: str, tok: str = "", user: str = "me") -> str:
    tok = tok or env("THREADS_ACCESS_TOKEN")
    if not (tok and media_id):
        return ""
    st, body, _ = req(f"{THREADS_GRAPH}/{media_id}?fields=permalink&access_token={tok}")
    if st == 200 and isinstance(body, dict):
        return body.get("permalink") or ""
    return ""


def threads_probe() -> dict:
    tok = env("THREADS_ACCESS_TOKEN")
    if not tok:
        return {"ready": False, "error": "키 없음(THREADS_ACCESS_TOKEN)"}
    st, body, _ = req(f"{THREADS_GRAPH}/me?fields=id,username,threads_profile_picture_url&access_token={tok}")
    if st == 200 and isinstance(body, dict) and body.get("id"):
        return {"ready": True, "user_id": body["id"], "username": body.get("username")}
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
            "facebook": {"label": "Facebook (머니아카이브랩 페이지)", "api": "Graph API v21.0",
                         "scopes": ["pages_manage_posts", "pages_read_engagement", "pages_show_list"],
                         "cost": "0원", **facebook_probe()},
            "threads": {"label": "Threads (@hamster.711739)", "api": "Threads API v1.0",
                        "scopes": ["threads_basic", "threads_content_publish"],
                        "cost": "0원", **threads_probe()},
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
    ap.add_argument("--facebook", action="store_true")
    ap.add_argument("--message", default="")
    ap.add_argument("--threads", action="store_true")
    ap.add_argument("--yt-token-env", default="YOUTUBE_REFRESH_TOKEN",
                    help="채널별 refresh token 환경변수 이름")
    a = ap.parse_args()

    if a.youtube:
        res = youtube_upload(a.youtube, a.title or os.path.basename(a.youtube), a.desc, a.privacy,
                             token_env=a.yt_token_env)
    elif a.pinterest:
        res = pinterest_pin(a.board_id, a.image, a.title or "MoneyArchiveLab", a.desc, a.link)
    elif a.instagram:
        res = instagram_publish(a.image, a.caption)
    elif a.facebook:
        res = facebook_publish(a.message or a.caption, a.link, a.image)
    elif a.threads:
        res = threads_publish(a.caption or a.message, a.image)
    else:
        res = status()
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if (res.get("ok", True) or res.get("ready", True)) else 1


if __name__ == "__main__":
    sys.exit(main())
