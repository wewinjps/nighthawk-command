#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SNS 옴니버스 — 한 번 만든 영상 하나를 전 채널 규격(9:16 숏폼 · 16:9 롱폼)으로 자동 분배한다.

왜 필요한가 (2026-12-21 대표 지시 #57009)
  "유튜브 및 틱톡·인스타·그외 전부 … 자동화업로드, 팔로우 유입을 위한 댓글작업"
  지금까지는 채널마다 발행 코드가 따로(유튜브=yt_channels·social_dispatch, 인스타/페이스북=social_crosspost,
  스레드=social_crosspost, 틱톡=사람 손)여서, 영상 하나가 유튜브에만 올라가고 끝났다.
  이 파일이 그 마지막 '한 영상 → 모든 채널' 분배를 한 곳에서 맡는다.

무엇을 하나
  ① 대기열(data/sns-omnibus-queue.json)의 영상 자산 1개를 채널별 규격으로 바꾼다.
     · 9:16 숏폼 → YouTube 쇼츠 · Instagram 릴스 · Facebook · TikTok · X · Threads · Pinterest
     · 16:9 롱폼 → YouTube 롱폼 · Facebook · X · Threads (세로 숏폼 채널은 제외)
     · 채널마다 제목 길이·캡션 길이·해시태그 상한·링크 방식(설명란/프로필/본문/링크 필드)이 다르다.
  ② 지금 키가 연결된 채널은 **공식 API로 실제 자동 업로드**한다(0원).
     · 유튜브(Data API v3) · 인스타 릴스(Graph API) · 페이스북 페이지(Graph API) · 스레드(토큰 있을 때)
  ③ 키·심사가 없어 자동 게시가 안 되는 채널(TikTok·X·Pinterest)은 **1클릭 게시 큐**로 보낸다.
     — 영상 공개 링크 · 붙여넣을 캡션 · 게시 페이지 주소를 data/sns-omnibus-outbox.json +
       data/sns-omnibus-board.md 에 남긴다. (없는 기능을 있는 것처럼 꾸미지 않는다)
     — 단 TikTok 은 `TIKTOK_AUTO_DRAFT=1` + refresh 토큰·클라이언트 자격이 있으면 공식
       **Inbox Draft**(`video.upload`, scripts/tiktok_upload.py)로 사용자의 TikTok 수신함에
       **초안만** 올린다(공개 Direct Post 는 감사 전 금지 — 1초 게시는 사용자가 폰에서).
  ④ 유입 퍼널: 숏폼 → 프로필/설명란(고서 오디오북·전자책·캡틴 AI·마트팝 프로·본채널) 링크를
     data/sns-funnel.json 템플릿으로 채널별로 다르게 붙인다(같은 문구 복사 도배 방지).
  ⑤ 안전장치: data/social-upload-pause.json 이 있으면 아무 것도 올리지 않는다 · 하루 상한·간격은
     scripts/platform_rate_guard.py · 실제 게시는 GitHub Actions(또는 NH_SOCIAL_ALLOW_LOCAL=1) 안에서만.

사용
    python3 scripts/sns_omnibus.py --status              # 채널별 연결 현황(자동 vs 1클릭 큐) + 오늘 기록
    python3 scripts/sns_omnibus.py --dry-run              # 무엇이 어디로 나갈지만 확인
    python3 scripts/sns_omnibus.py --live --max 2         # 실제 분배(Actions 안에서만)
    python3 scripts/sns_omnibus.py --board                # 1클릭 게시 보드(MD)만 다시 만들기
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
DATA = os.path.join(ROOT, "data")
QUEUE_PATH = os.path.join(DATA, "sns-omnibus-queue.json")
LEDGER_PATH = os.path.join(DATA, "sns-omnibus-ledger.json")
OUTBOX_PATH = os.path.join(DATA, "sns-omnibus-outbox.json")
STATUS_PATH = os.path.join(DATA, "sns-omnibus-status.json")
BOARD_PATH = os.path.join(DATA, "sns-omnibus-board.md")
FUNNEL_PATH = os.path.join(DATA, "sns-funnel.json")
PAUSE_PATH = os.path.join(DATA, "social-upload-pause.json")
YT_PUBLISH_PATH = os.path.join(DATA, "yt-channels-publish.json")
REELS_DIR = os.path.join(ROOT, "reels")
SITE = "https://wewinjps.github.io/nighthawk-command"
RAW = "https://raw.githubusercontent.com/wewinjps/nighthawk-command/main"
REPO = "wewinjps/nighthawk-command"
UA = "Mozilla/5.0 (X11; Linux x86_64) nighthawk-sns-omnibus/1.0 (+https://wewinjps.github.io/nighthawk-command)"

ALL_CHANNELS = ("youtube", "youtube_long", "instagram", "facebook", "tiktok", "x", "threads", "pinterest")
SHORT_CHANNELS = ("youtube", "instagram", "facebook", "tiktok", "x", "threads", "pinterest")
LONG_CHANNELS = ("youtube_long", "facebook", "x", "threads")
AUTO_CHANNELS = ("youtube", "youtube_long", "instagram", "facebook", "threads", "pinterest")
QUEUE_CHANNELS = ("tiktok", "x")
MAX_LOCAL_VIDEO_BYTES = 30 * 1024 * 1024          # 저장소(reels/)에 올려도 되는 영상 크기 상한

# 채널 → platform_rate_guard 키(하루 상한·간격)
GUARD_KEY = {"youtube": "youtube", "youtube_long": "youtube",
             "instagram": "instagram", "facebook": "facebook", "tiktok": "tiktok",
             "x": "x", "threads": "threads", "pinterest": "pinterest"}

# 유튜브 토큰 env → (채널 키, guard 키)
YT_TOKEN_TO_CHANNEL = {
    "YOUTUBE_REFRESH_TOKEN": ("haebom_studio", "youtube"),
    "YOUTUBE_REFRESH_TOKEN_MAEUM": ("maeum", "youtube_maeum"),
    "YOUTUBE_REFRESH_TOKEN_HAPPYTREE": ("happytree_music", "youtube_happytree_music"),
    "YOUTUBE_REFRESH_TOKEN_ELYSIAN": ("elysian", "youtube_elysian"),
}
YT_CHANNEL_TO_TOKEN = {
    "haebom_studio": "YOUTUBE_REFRESH_TOKEN",
    "maeum": "YOUTUBE_REFRESH_TOKEN_MAEUM",
    "happytree_music": "YOUTUBE_REFRESH_TOKEN_HAPPYTREE",
    "elysian": "YOUTUBE_REFRESH_TOKEN_ELYSIAN",
}
CHANNEL_BRAND_THEME = {
    "haebom_studio": ("haebom_studio", "productivity"),
    "maeum": ("maeum", "books"),
    "happytree_music": ("happytree_music", "music"),
    "elysian": ("elysian", "music"),
    "moneyarchivelab": ("moneyarchivelab", "money"),
    "dangahunter": ("dangahunter", "shopping"),
}

# 1클릭 게시 페이지(공식 웹 업로드/작성 화면)
MANUAL_POST_URL = {
    "tiktok": "https://www.tiktok.com/tiktokstudio/upload",
    "x": "https://x.com/compose/post",
    "threads": "https://www.threads.net/",
    "pinterest": "https://www.pinterest.com/pin-builder/",
    "instagram": "https://www.instagram.com/",
    "facebook": "https://www.facebook.com/",
}
MANUAL_HOW = {
    "tiktok": "틱톡 앱 또는 tiktok.com 업로드 → 영상 선택 → 캡션 붙여넣기 → 대가성 고지 확인 → 게시. "
              "(TikTok Content Posting API 는 개발자 앱 심사·감사 통과 후에만 자동 게시 가능)",
    "x": "X 작성창 → 영상 첨부 + 캡션 붙여넣기 → 게시. (X API 토큰 미연결 — 피클 X 연결은 읽기 전용)",
    "threads": "Threads 앱/웹 → 영상·글 붙여넣기 → 게시. (THREADS_ACCESS_TOKEN 없음 — 테스터 초대 수락 뒤 토큰 발급 시 자동)",
    "pinterest": "Pinterest 핀 만들기 → 영상/이미지 + 제목·설명 + 링크 → 게시. (Pinterest 앱 심사 대기)",
    "instagram": "인스타 앱 → 릴스 → 영상 선택 → 캡션 붙여넣기 → 게시.",
    "facebook": "페이스북 페이지 → 동영상/글 → 캡션 붙여넣기 → 게시.",
}


# ─────────────────────────────────────────────────────────────────────────────
# 기본 유틸
# ─────────────────────────────────────────────────────────────────────────────
def now() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def load(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default if default is not None else {}


def save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def slugify(s: str, limit: int = 40) -> str:
    s = re.sub(r"[^a-z0-9가-힣\-]+", "-", str(s or "").lower()).strip("-")
    s = re.sub(r"-{2,}", "-", s)
    return (s or "item")[:limit].strip("-") or "item"


def norm_aspect(v: str | None) -> str:
    s = str(v or "").strip().replace(" ", "")
    if s in ("16:9", "16x9", "landscape", "long", "wide"):
        return "16:9"
    return "9:16"


def funnel() -> dict:
    return load(FUNNEL_PATH, {}) or {}


def _norm_tag(t: str) -> str:
    t = str(t or "").strip().replace(" ", "")
    if not t:
        return ""
    return t if t.startswith("#") else "#" + t


def _plain_tag(t: str) -> str:
    return str(t or "").strip().lstrip("#").strip()


# ─────────────────────────────────────────────────────────────────────────────
# 채널 준비 상태(키 연결 여부) — '자동' vs '1클릭 큐'를 정직하게 가른다
# ─────────────────────────────────────────────────────────────────────────────
def channel_auto_ready(channel: str, env: dict | None = None) -> bool:
    env = os.environ if env is None else env
    if channel == "youtube":
        return bool(env.get("YOUTUBE_CLIENT_ID") and env.get("YOUTUBE_CLIENT_SECRET")
                    and env.get("YOUTUBE_REFRESH_TOKEN"))
    if channel == "youtube_long":
        return bool(env.get("YOUTUBE_CLIENT_ID") and env.get("YOUTUBE_CLIENT_SECRET")
                    and any(env.get(t) for t in ("YOUTUBE_REFRESH_TOKEN_HAPPYTREE", "YOUTUBE_REFRESH_TOKEN_ELYSIAN")))
    if channel == "instagram":
        return bool(env.get("META_ACCESS_TOKEN") and env.get("IG_USER_ID"))
    if channel == "facebook":
        return bool(env.get("META_ACCESS_TOKEN"))
    if channel == "threads":
        return bool(env.get("THREADS_ACCESS_TOKEN") and env.get("THREADS_USER_ID"))
    if channel == "pinterest":
        has_tok = bool(env.get("PINTEREST_ACCESS_TOKEN") or (
            env.get("PINTEREST_REFRESH_TOKEN") and env.get("PINTEREST_CLIENT_ID")
            and env.get("PINTEREST_CLIENT_SECRET")))
        board = str((funnel().get("pinterest_board_id") or "")).strip()
        return bool(has_tok and board)
    if channel == "tiktok":
        # ① 감사 통과한 Direct Post(공개 게시) ② 공식 Inbox Draft 초안 자동 전송(TIKTOK_AUTO_DRAFT=1)
        #    둘 다 아니면 기본은 1클릭 큐.
        return bool(env.get("TIKTOK_ACCESS_TOKEN") and env.get("TIKTOK_AUDIT_OK") == "1") or tiktok_draft_ready(env)
    if channel == "x":
        return bool(env.get("X_ACCESS_TOKEN") and env.get("X_ACCESS_TOKEN_SECRET"))
    return False


def tiktok_draft_ready(env: dict | None = None) -> bool:
    """TikTok 공식 Inbox Draft(video.upload) 초안 자동 전송이 켜져 있는가.

    기본은 꺼짐(1클릭 큐 유지). `TIKTOK_AUTO_DRAFT=1` + refresh_token + 클라이언트 시크릿이
    있을 때만 '초안 자동 전송'으로 들인다 — 공개 Direct Post 는 감사(audit) 통과 전 금지.
    """
    env = os.environ if env is None else env
    if str(env.get("TIKTOK_AUTO_DRAFT") or "") != "1":
        return False
    if str(env.get("TIKTOK_MODE") or "inbox_draft").strip().lower() not in ("inbox_draft", ""):
        return False
    has_secret = bool(env.get("TIKTOK_SANDBOX_CLIENT_SECRET") or env.get("TIKTOK_CLIENT_SECRET"))
    return bool(env.get("TIKTOK_REFRESH_TOKEN") and has_secret)


def capability_matrix(env: dict | None = None, today_used: dict | None = None) -> dict:
    """채널별 '지금 실제로 되는 것'과 '무엇이 더 필요한지'."""
    env = os.environ if env is None else env
    used = today_used or {}
    rows = {
        "youtube": {
            "label": "YouTube 쇼츠(9:16)", "api": "YouTube Data API v3",
            "exec": "자동(YouTube API)", "auto": channel_auto_ready("youtube", env),
            "need": "YOUTUBE_CLIENT_ID·YOUTUBE_CLIENT_SECRET·YOUTUBE_REFRESH_TOKEN (Haebom Studio, force-ssl 동의 완료)",
            "token_env": "YOUTUBE_REFRESH_TOKEN",
        },
        "youtube_long": {
            "label": "YouTube 롱폼(16:9)", "api": "YouTube Data API v3",
            "exec": "자동(YouTube API)", "auto": any(env.get(t) for t in ("YOUTUBE_REFRESH_TOKEN_HAPPYTREE", "YOUTUBE_REFRESH_TOKEN_ELYSIAN")),
            "need": "해피트리Music(wewinjps100458@gmail.com)·Elysian(vudtpvudtp@naver.com) 각 계정 OAuth 1회 → "
                    "YOUTUBE_REFRESH_TOKEN_HAPPYTREE · YOUTUBE_REFRESH_TOKEN_ELYSIAN 등록 (롱폼 전용)",
            "token_env": "YOUTUBE_REFRESH_TOKEN_HAPPYTREE / _ELYSIAN",
        },
        "instagram": {
            "label": "Instagram 릴스(9:16)", "api": "Instagram Graph API",
            "exec": "자동(Graph API)", "auto": channel_auto_ready("instagram", env),
            "need": "META_ACCESS_TOKEN + IG_USER_ID (등록됨 · @hamster.711739). 댓글 답글은 instagram_manage_comments 권한 추가 후",
        },
        "facebook": {
            "label": "Facebook 페이지", "api": "Graph API v21.0",
            "exec": "자동(Graph API)", "auto": channel_auto_ready("facebook", env),
            "need": "META_ACCESS_TOKEN(pages_manage_posts — 등록됨 · 페이지 머니아카이브랩). 댓글은 pages_manage_engagement 권한 추가 후",
        },
        "threads": {
            "label": "Threads", "api": "Threads API v1.0",
            "exec": "자동(Threads API)" if channel_auto_ready("threads", env) else "1클릭 큐",
            "auto": channel_auto_ready("threads", env),
            "need": "THREADS_ACCESS_TOKEN·THREADS_USER_ID — Threads 테스터 초대 수락 뒤 사용자 토큰 60일 발급(1회)",
        },
        "tiktok": {
            "label": "TikTok(9:16) 초안함",
            "api": "TikTok Content Posting API — Inbox Draft(video.upload · 공식)",
            "exec": ("자동(공식 Direct Post)" if (env.get("TIKTOK_ACCESS_TOKEN") and env.get("TIKTOK_AUDIT_OK") == "1")
                     else ("자동(공식 Inbox Draft — 수신함 초안)" if tiktok_draft_ready(env) else "1클릭 큐")),
            "auto": channel_auto_ready("tiktok", env), "draft_auto": tiktok_draft_ready(env),
            "need": "TikTok Inbox Draft 초안 자동 전송: TIKTOK_AUTO_DRAFT=1 + TIKTOK_REFRESH_TOKEN + 클라이언트 자격(등록됨). "
                    "공개 Direct Post 는 Content Posting API 감사(audit) 통과 전 금지 — 감사 전에는 초안함까지만 올린다",
        },
        "x": {
            "label": "X(트위터)", "api": "X API v2(유료/무료 한도 제한)",
            "exec": "1클릭 큐", "auto": channel_auto_ready("x", env),
            "need": "X API 앱 토큰(X_ACCESS_TOKEN·X_ACCESS_TOKEN_SECRET) — 현재 X 연결은 읽기 전용이라 게시 불가",
        },
        "pinterest": {
            "label": "Pinterest 핀(9:16)", "api": "Pinterest API v5",
            "exec": "1클릭 큐", "auto": channel_auto_ready("pinterest", env),
            "need": "Pinterest Trial/Standard 액세스 심사 통과 후 PINTEREST_ACCESS_TOKEN(+보드 ID 등록) — 현재 앱 심사 대기",
        },
    }
    for key, r in rows.items():
        r["today"] = int(used.get(key, 0) or 0)
    return rows


# ─────────────────────────────────────────────────────────────────────────────
# 채널별 페이로드(규격 변환 + 유입 퍼널)
# ─────────────────────────────────────────────────────────────────────────────
def plan_channels(aspect: str | None = "9:16") -> list[str]:
    return list(SHORT_CHANNELS if norm_aspect(aspect) == "9:16" else LONG_CHANNELS)


def build_hashtags(asset: dict, channel: str, f: dict | None = None) -> list[str]:
    f = f if f is not None else funnel()
    spec = (f.get("channels") or {}).get(channel) or {}
    cap = int(spec.get("max_hashtags") or 8)
    theme = str(asset.get("theme") or "default")
    out: list[str] = []

    def add(tag):
        t = _norm_tag(tag)
        if t and t.lower() not in {x.lower() for x in out}:
            out.append(t)

    for t in asset.get("hashtags") or []:
        add(t)
    for t in ((f.get("theme_tags") or {}).get(theme) or []):
        add(t)
    for t in ((f.get("theme_tags") or {}).get("default") or []):
        add(t)
    return out[:cap]


def funnel_lines(asset: dict, channel: str, f: dict | None = None) -> list[str]:
    """채널 규칙에 맞는 유입 문구 — 링크가 눌리는 곳(설명란·본문·링크 필드)과 프로필 유도(인스타·틱톡)를 가른다."""
    f = f if f is not None else funnel()
    links = f.get("links") or {}
    spec = (f.get("channels") or {}).get(channel) or {}
    theme = str(asset.get("theme") or "default")
    hint = (f.get("theme_funnel_hint") or {}).get(theme) or "무료 자료"
    mode = spec.get("link_mode") or "description"
    out: list[str] = []
    if mode == "profile":
        # 인스타·틱톡 본문 링크는 안 눌린다 → 프로필 링크로 보낸다(대표 지시 2026-12-13).
        lt = str(links.get("linktree") or "")
        out.append(f"🔗 {hint}는 프로필 링크에 모아뒀어요 → {lt}" if lt else f"🔗 {hint}는 프로필 링크에서")
    else:
        keys = list(spec.get("funnel") or [])
        if mode in ("link", "text") and "linktree" not in keys:
            keys.append("linktree")
        labels = {"linktree": "전체 링크", "gumroad": "전자책·고서 오디오북", "tools": "무료 계산기·자료",
                  "deals": "오늘의 최저가", "captain_ai": "캡틴 AI(무료)", "martpop": "마트팝 프로(매장 POP)",
                  "site": "홈", "youtube_main": "본채널"}
        for k in keys[:4]:
            u = str(links.get(k) or "")
            if u:
                out.append(f"{labels.get(k, k)}: {u}")
    if asset.get("affiliate"):
        disc = str((f.get("disclosures") or {}).get("affiliate_ko") or "")
        if disc:
            out.append(disc)
    return out


def build_caption(asset: dict, channel: str, f: dict | None = None) -> str:
    """채널 규격(길이·해시태그·링크 방식)에 맞춘 최종 캡션/설명."""
    f = f if f is not None else funnel()
    spec = (f.get("channels") or {}).get(channel) or {}
    cap = int(spec.get("max_caption") or 2200)
    title = str(asset.get("title") or "").strip()
    body = str(asset.get("caption") or asset.get("body") or "").strip()
    if body.startswith(title):
        body = body[len(title):].strip()
    tags = build_hashtags(asset, channel, f)
    lines = funnel_lines(asset, channel, f)
    tail = "\n".join(x for x in [" ".join(tags), "\n".join(lines)] if x).strip()
    head = "\n\n".join(x for x in [title, body] if x).strip()
    room = max(0, cap - len(tail) - 2)
    if len(head) > room:
        head = head[:max(0, room - 1)].rstrip() + "…"
    return "\n\n".join(x for x in [head, tail] if x).strip()


def pinned_cta(asset: dict, channel: str, f: dict | None = None) -> dict:
    """참여형 고정 댓글(질문형 훅 + 다음 편 예고 + 팔로우/구독 유도) 문안."""
    f = f if f is not None else funnel()
    cta_book = f.get("pinned_cta") or {}
    theme = str(asset.get("theme") or "default")
    kw = str(asset.get("keyword") or asset.get("topic") or "")
    if not kw:
        words = re.sub(r"[^\w가-힣 ]+", " ", str(asset.get("title") or "")).split()
        kw = " ".join(words[:2]) if words else "오늘 주제"
    qbank = (cta_book.get("question") or {}).get(theme) or (cta_book.get("question") or {}).get("default") or []
    if not qbank:
        qbank = ["오늘 영상 중 제일 공감됐던 부분은 어디였나요?"]
    seed = int(__import__("hashlib").sha1(
        (str(asset.get("id") or "") + str(asset.get("title") or "") + channel).encode("utf-8")).hexdigest()[:8], 16)
    q = str(qbank[seed % len(qbank)]).replace("{kw}", kw[:20])
    teaser = str(asset.get("next_teaser") or (cta_book.get("teaser") or {}).get(theme)
                 or (cta_book.get("teaser") or {}).get("default") or "").strip()
    cta_map = cta_book.get("cta") or {}
    cta = str(cta_map.get(channel) or cta_map.get("default") or "다음 편도 놓치지 마세요!").strip()
    text = "\n".join(x for x in [f"Q. {q}", teaser, f"👉 {cta}"] if x).strip()
    return {"text": text, "question": q, "teaser": teaser, "cta": cta, "channel": channel, "theme": theme}


def build_payload(asset: dict, channel: str, f: dict | None = None) -> dict:
    """영상 자산 1개 → 채널 1곳의 발행 페이로드(규격·가능 여부·모드)."""
    f = f if f is not None else funnel()
    spec = (f.get("channels") or {}).get(channel) or {}
    aspect = norm_aspect(asset.get("aspect"))
    want = str(spec.get("aspect") or "any")
    eligible, reason = True, ""
    if want != "any" and want != aspect:
        eligible, reason = False, f"{spec.get('label', channel)}는 {want} 전용 — 이 자산은 {aspect}"
    title = str(asset.get("title") or "").strip()
    if channel in ("youtube", "youtube_long", "pinterest"):
        title = title[: int(spec.get("max_title") or 95)]
    hashtags = build_hashtags(asset, channel, f)
    caption = build_caption(asset, channel, f)
    link = ""
    mode = str(spec.get("link_mode") or "description")
    if mode in ("link", "text"):
        link = str((f.get("links") or {}).get("linktree") or "")
    org_url = str(asset.get("url") or asset.get("youtube_url") or "").strip()
    video_url = str(asset.get("video_url") or "").strip()
    video_file = str(asset.get("video_file") or "").strip()
    if not video_url and video_file.startswith("reels/") and os.path.exists(os.path.join(ROOT, video_file)):
        video_url = f"{SITE}/{video_file}"
    return {
        "asset_id": asset.get("id"), "channel": channel, "label": spec.get("label") or channel,
        "eligible": eligible, "reason": reason, "aspect": aspect,
        "title": title, "caption": caption, "hashtags": hashtags,
        "tags": [_plain_tag(t) for t in hashtags][:15],
        "link": link, "link_mode": mode,
        "video_url": video_url, "video_file": video_file, "origin_url": org_url,
        "image_url": str(asset.get("image_url") or "").strip(),
        "cta": pinned_cta(asset, channel, f),
        "mode": "auto" if channel_auto_ready(channel) else "queue",
        "source": asset.get("source") or "",
    }


# ─────────────────────────────────────────────────────────────────────────────
# 대기열
# ─────────────────────────────────────────────────────────────────────────────
def _load_queue() -> dict:
    d = load(QUEUE_PATH, {})
    if not isinstance(d, dict) or "items" not in d:
        d = {"schema": 1, "items": [], "updated_at": ""}
    return d


def enqueue(asset: dict) -> dict:
    """자산 1개를 옴니버스 대기열에 넣는다(같은 id·source_id 는 한 번만)."""
    q = _load_queue()
    items = q.get("items") or []
    sid = str(asset.get("source_id") or "")
    aid = str(asset.get("id") or "")
    for it in items:
        if (aid and it.get("id") == aid) or (sid and it.get("source_id") == sid):
            return {"ok": True, "duplicate": True, "id": it.get("id")}
    asset = dict(asset)
    asset.setdefault("created_at", _iso())
    asset.setdefault("aspect", "9:16")
    asset["status"] = asset.get("status") or "대기"
    if not asset.get("id"):
        asset["id"] = "omni-" + slugify(sid or (asset.get("title") or "asset"), 44)
    asset.setdefault("done", {})
    items.append(asset)
    q["items"] = items[-100:]
    q["updated_at"] = _iso()
    q["note"] = ("옴니버스 대기열 — 영상 1개가 채널별 규격으로 분배된다. "
                 "자동(키 연결)은 API 업로드, 나머지는 1클릭 게시 큐(outbox).")
    save(QUEUE_PATH, q)
    return {"ok": True, "duplicate": False, "id": asset["id"]}


def register_from_video(video_path: str, *, title: str, caption: str = "", hashtags: list[str] | None = None,
                        theme: str = "default", brand: str = "moneyarchivelab", aspect: str = "9:16",
                        source: str = "", source_id: str = "", done: dict | None = None,
                        affiliate: bool = False, newsletter: str = "", next_teaser: str = "",
                        language: str = "ko", localizations: dict | None = None, keyword: str = "",
                        duration_sec: float | None = None) -> dict:
    """제작 직후(영상 파일이 있는 같은 러너에서) 호출 — reels/ 에 복사해 두고 옴니버스 대기열에 넣는다.

    복사해 둔 reels/omni-*.mp4 는 같은 회차의 커밋 단계에서 저장소에 올라가, 다음 옴니버스 회차가
    공개 URL(SITE/reels/…)로 인스타 릴스 등에 자동 게시할 수 있게 한다.
    """
    out = {"ok": False, "hosted": ""}
    rel = ""
    try:
        if video_path and os.path.exists(video_path) and os.path.getsize(video_path) <= MAX_LOCAL_VIDEO_BYTES:
            os.makedirs(REELS_DIR, exist_ok=True)
            name = "omni-" + slugify(source_id or title, 44) + ".mp4"
            dst = os.path.join(REELS_DIR, name)
            if not os.path.exists(dst):
                shutil.copyfile(video_path, dst)
            rel = f"reels/{name}"
            out["hosted"] = rel
    except Exception as exc:                                  # noqa: BLE001 - 복사 실패가 발행을 막지 않는다
        out["error"] = f"{type(exc).__name__}: {exc}"[:160]

    asset = {
        "id": "omni-" + slugify(source_id or title, 44),
        "source_id": source_id or source or ("video:" + slugify(title, 60)),
        "source": source, "title": title, "caption": caption or title,
        "hashtags": hashtags or [], "theme": theme or "default", "brand": brand,
        "aspect": norm_aspect(aspect), "video_file": rel, "video_url": "",
        "affiliate": bool(affiliate), "next_teaser": next_teaser, "keyword": keyword,
        "language": language, "duration_sec": duration_sec,
        "done": dict(done or {}),
    }
    if localizations:
        asset["localizations"] = localizations
    res = enqueue(asset)
    out.update(res)
    out["ok"] = bool(res.get("ok"))
    return out


def ingest_yt_ledger(hours: float = 24.0, now_dt: datetime | None = None) -> dict:
    """최근 유튜브 업로드 성공 기록을 옴니버스 대기열로 가져온다(영상 파일은 없지만 1클릭 큐는 만든다)."""
    now_dt = now_dt or now()
    d = load(YT_PUBLISH_PATH, {}) or {}
    added = []
    for it in d.get("items") or []:
        if not it.get("ok") or not it.get("video_id"):
            continue
        ch_key = str(it.get("channel") or "")
        brand, theme = CHANNEL_BRAND_THEME.get(ch_key, ("moneyarchivelab", "default"))
        if brand == "haebom_studio":
            continue                                          # 공모전 출품작 전용 — 광역 분배 제외
        try:
            at = datetime.fromisoformat(str(it.get("at")))
        except Exception:                                     # noqa: BLE001
            continue
        if (now_dt - at) > timedelta(hours=hours):
            continue
        title = re.split(r"\s\|\s", str(it.get("title") or ""))[0].strip()
        asset = {
            "id": "omni-yt-" + str(it["video_id"]),
            "source_id": f"yt:{it['video_id']}",
            "source": f"yt_channels:{ch_key}:{it.get('script', '')}",
            "title": title or str(it.get("title") or ""),
            "caption": title,
            "hashtags": list(it.get("hashtags") or []),
            "theme": theme, "brand": brand, "aspect": "9:16",
            "video_file": "", "video_url": "",
            "url": it.get("url") or f"https://youtu.be/{it['video_id']}",
            "done": {"youtube": {"ok": True, "url": it.get("url") or f"https://youtu.be/{it['video_id']}",
                                 "video_id": it["video_id"], "at": it.get("at")}},
            "language": "ko" if ch_key == "maeum" else "en",
        }
        if it.get("contains_synthetic_media") is not None:
            # AI 생성/합성 미디어 표시를 대기열 자산에도 그대로 넘긴다(TikTok AI 라벨 판정용)
            asset["is_aigc"] = bool(it.get("contains_synthetic_media"))
            asset["contains_synthetic_media"] = bool(it.get("contains_synthetic_media"))
        r = enqueue(asset)
        if r.get("ok") and not r.get("duplicate"):
            added.append(r.get("id"))
    return {"ok": True, "added": added, "count": len(added)}


# ─────────────────────────────────────────────────────────────────────────────
# 실제 전송(공식 API 만)
# ─────────────────────────────────────────────────────────────────────────────
def _yt_token_env_for(asset: dict, channel: str) -> str:
    if asset.get("yt_token_env"):
        return str(asset["yt_token_env"])
    tok = YT_CHANNEL_TO_TOKEN.get(str(asset.get("brand") or brand_of_channel(asset))) or ""
    if tok:
        return tok
    return "YOUTUBE_REFRESH_TOKEN"


def brand_of_channel(asset: dict) -> str:
    return str(asset.get("brand") or "moneyarchivelab")


def _guard_check(channel: str, payload: dict, guard_override: str = "", lane: str = "omnibus") -> dict:
    try:
        import platform_rate_guard as G
        key = guard_override or GUARD_KEY.get(channel, channel)
        return G.check(key, title=payload.get("title") or "", text=payload.get("caption") or "",
                       source=str(payload.get("source") or ""), url=payload.get("link") or "",
                       category=("coupang" if payload.get("affiliate") else ""), lane=lane)
    except Exception as exc:                                  # noqa: BLE001
        return {"ok": True, "reason": f"가드 생략({type(exc).__name__})", "remain": None}


def _guard_record(channel: str, payload: dict, url: str, guard_override: str = "", lane: str = "omnibus") -> None:
    try:
        import platform_rate_guard as G
        key = guard_override or GUARD_KEY.get(channel, channel)
        G.record(key, item_id=str(payload.get("asset_id") or ""), title=payload.get("title") or "",
                 text=payload.get("caption") or "", url=url, source=str(payload.get("source") or ""), lane=lane)
    except Exception:                                         # noqa: BLE001
        pass


def _send_youtube(asset: dict, payload: dict) -> dict:
    import social_publish as SP
    token_env = _yt_token_env_for(asset, payload["channel"])
    video_file = payload.get("video_file") or ""
    if not video_file or not os.path.exists(os.path.join(ROOT, video_file)) and not os.path.exists(video_file):
        return {"ok": False, "skipped": "영상 파일 없음 — 유튜브 업로드는 제작 러너에서만"}
    path = video_file if os.path.isabs(video_file) else os.path.join(ROOT, video_file)
    res = SP.youtube_upload(
        path, payload.get("title") or "", payload.get("caption") or "", privacy="public",
        tags=payload.get("tags") or [], token_env=token_env,
        localizations=asset.get("localizations") or None,
        default_language="ko-KR" if str(asset.get("language") or "ko") == "ko" else "en-US",
        default_audio_language="ko-KR" if str(asset.get("language") or "ko") == "ko" else "en-US",
        comment=payload.get("cta", {}).get("text") or "",
    )
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or res.get("skipped") or "유튜브 업로드 실패"}
    return {"ok": True, "url": res.get("url"), "video_id": res.get("video_id"), "via": "youtube",
            "comment": res.get("comment") or {}}


def _url_ok(url: str, timeout: int = 15) -> bool:
    """공개 URL 이 지금 열리는가(200) — 유튜브·Meta 가 가져갈 영상 URL 확인용."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=0-1023"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            # GitHub raw 는 Range 요청에 206 Partial Content 로 답한다(200 만 보면 항상 실패로 오판).
            return int(r.status) in (200, 206)
    except Exception:                                        # noqa: BLE001
        return False


def _send_instagram(asset: dict, payload: dict) -> dict:
    import social_publish as SP
    url = payload.get("video_url") or ""
    rel = str(payload.get("video_file") or "")
    if url and rel and not _url_ok(url):
        # GitHub Pages 반영이 늦으면 404 — 푸시 즉시 열리는 raw URL 로 폴백한다.
        raw_url = f"{RAW}/{rel}"
        if _url_ok(raw_url):
            url = raw_url
        else:
            return {"ok": False, "skipped": f"공개 영상 URL 미확인(pages·raw 모두 안 열림) — {rel}"}
    if url and re.search(r"\.(mp4|mov)(\?|$)", url, re.I):
        res = SP.instagram_publish_reel(url, payload.get("caption") or "", comment="")
        if not res.get("ok"):
            return {"ok": False, "error": res.get("error") or res.get("skipped") or "릴스 게시 실패"}
        return {"ok": True, "url": res.get("permalink") or f"https://www.instagram.com/{res.get('media_id', '')}",
                "media_id": res.get("media_id"), "via": "reels",
                "note": "인스타 첫 댓글은 instagram_manage_comments 권한 추가 후 자동화 가능"}
    img = payload.get("image_url") or ""
    if img:
        res = SP.instagram_publish(img, payload.get("caption") or "", comment="")
        if not res.get("ok"):
            return {"ok": False, "error": res.get("error") or res.get("skipped") or "인스타 게시 실패"}
        return {"ok": True, "url": res.get("permalink") or f"https://www.instagram.com/{res.get('media_id', '')}",
                "media_id": res.get("media_id"), "via": "image"}
    return {"ok": False, "skipped": "공개 영상 URL 없음 — reels/ 에 영상이 있어야 인스타 릴스로 게시"}


def _send_facebook(asset: dict, payload: dict) -> dict:
    import social_publish as SP
    res = SP.facebook_publish(payload.get("caption") or "", link=payload.get("link") or "",
                              image=payload.get("image_url") or "", comment="")
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or res.get("skipped") or "페이스북 게시 실패"}
    return {"ok": True, "url": res.get("url"), "post_id": res.get("post_id"), "via": "facebook"}


def _send_threads(asset: dict, payload: dict) -> dict:
    import social_publish as SP
    res = SP.threads_publish((payload.get("caption") or "")[:500], image=payload.get("image_url") or "")
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or res.get("skipped") or "스레드 게시 실패"}
    return {"ok": True, "url": res.get("url"), "media_id": res.get("media_id"), "via": "threads"}


def _send_tiktok_draft(asset: dict, payload: dict) -> dict:
    """TikTok 공식 Inbox Draft(video.upload) 초안 전송 — scripts/tiktok_upload.py.

    공개 게시가 아니라 사용자의 TikTok 수신함(임시저장함)에 초안을 올린다. 공개 Direct Post 는
    감사 통과 전이므로 이 경로만 쓴다(공식 API·정책 준수).
    """
    import tiktok_upload as TU
    res = TU.upload_asset_draft(asset, payload)
    if not res.get("ok"):
        return {"ok": False,
                "error": res.get("error") or res.get("skipped") or "틱톡 초안 전송 실패",
                "skipped": res.get("skipped") or ("틱톡 초안 전송 실패" if res.get("error") else ""),
                "retryable": bool(res.get("retryable"))}
    return {"ok": True, "url": "", "via": "tiktok_inbox_draft",
            "publish_id": res.get("publish_id") or "", "status": res.get("status") or "",
            "note": res.get("note") or "", "caption": res.get("caption") or "",
            "is_aigc": bool(res.get("is_aigc")), "retryable": False}


def _send_pinterest(asset: dict, payload: dict) -> dict:
    import social_publish as SP
    board = str(asset.get("pinterest_board_id") or funnel().get("pinterest_board_id") or "").strip()
    img = payload.get("image_url") or ""
    if not board:
        return {"ok": False, "skipped": "핀터레스트 보드 ID 미설정(data/sns-funnel.json pinterest_board_id)"}
    if not img:
        return {"ok": False, "skipped": "핀 이미지 URL 없음"}
    res = SP.pinterest_pin(board, img, payload.get("title") or "", payload.get("caption") or "",
                           link=payload.get("link") or "")
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or res.get("skipped") or "핀 생성 실패"}
    return {"ok": True, "url": f"https://www.pinterest.com/pin/{res.get('pin_id')}/", "via": "pinterest"}


def _dispatch_auto(channel: str, asset: dict, payload: dict) -> dict:
    if channel in ("youtube", "youtube_long"):
        return _send_youtube(asset, payload)
    if channel == "instagram":
        return _send_instagram(asset, payload)
    if channel == "facebook":
        return _send_facebook(asset, payload)
    if channel == "threads":
        return _send_threads(asset, payload)
    if channel == "pinterest":
        return _send_pinterest(asset, payload)
    if channel == "tiktok":
        return _send_tiktok_draft(asset, payload)
    return {"ok": False, "skipped": f"{channel} 자동 어댑터 없음"}


# ─────────────────────────────────────────────────────────────────────────────
# 1클릭 게시 큐(outbox) + 보드
# ─────────────────────────────────────────────────────────────────────────────
def _load_outbox() -> dict:
    d = load(OUTBOX_PATH, {})
    if not isinstance(d, dict) or "items" not in d:
        d = {"schema": 1, "items": [], "updated_at": ""}
    return d


def add_outbox(asset: dict, payload: dict, why: str = "") -> dict:
    ob = _load_outbox()
    oid = f"{asset.get('id')}:{payload['channel']}"
    for it in ob.get("items") or []:
        if it.get("id") == oid:
            return {"ok": True, "duplicate": True, "id": oid}
    entry = {
        "id": oid, "created_at": _iso(), "status": "승인대기",
        "channel": payload["channel"], "label": payload.get("label"),
        "asset_id": asset.get("id"), "title": payload.get("title") or asset.get("title") or "",
        "copy_text": payload.get("caption") or "",
        "hashtags": payload.get("hashtags") or [],
        "video_url": payload.get("video_url") or "",
        "origin_url": payload.get("origin_url") or asset.get("url") or "",
        "post_url": MANUAL_POST_URL.get(payload["channel"], ""),
        "how": MANUAL_HOW.get(payload["channel"], "해당 앱에서 직접 게시"),
        "reason_not_auto": why or "공식 API 키·심사 없음 — 대표님 1클릭 게시",
    }
    ob["items"] = ((ob.get("items") or []) + [entry])[-300:]
    ob["updated_at"] = _iso()
    ob["note"] = ("1클릭 게시 큐 — 자동 게시가 안 되는 채널(TikTok·X·Pinterest 등)의 완성 문안·영상 링크. "
                  "복사해서 게시하면 된다(자동 게시 아님).")
    save(OUTBOX_PATH, ob)
    return {"ok": True, "duplicate": False, "id": oid}


def render_board(outbox: dict | None = None) -> str:
    ob = outbox if outbox is not None else _load_outbox()
    items = [x for x in (ob.get("items") or []) if x.get("status") != "게시됨"]
    lines = ["# 📋 SNS 옴니버스 1클릭 게시 보드", "",
             f"- 갱신: {_iso()} · 대기 {len(items)}건 (최근 40건 표시)",
             "- 아래 문안을 복사해 해당 채널에 붙여넣으면 된다. 자동 게시가 아니다.", ""]
    for ch in ("tiktok", "x", "threads", "pinterest", "instagram", "facebook"):
        rows = [x for x in items if x.get("channel") == ch][-10:]
        if not rows:
            continue
        lines += [f"## {rows[0].get('label') or ch}", ""]
        for r in rows:
            lines += [f"### {r.get('title') or r.get('asset_id')}",
                      f"- 게시 화면: {r.get('post_url')}",
                      f"- 영상/원본: {r.get('video_url') or r.get('origin_url') or '(없음)'}",
                      f"- 방법: {r.get('how')}",
                      "```", (r.get("copy_text") or "").strip(), "```", ""]
    with open(BOARD_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    # 🧵 Threads 제휴마케팅 1클릭 큐(오늘 5세트) — 같은 보드에 합친다.
    #    옴니버스가 2시간마다 보드를 다시 써도 Threads 제휴 섹션이 사라지지 않게 여기서 붙인다.
    try:
        import threads_affiliate as TA
        sec = TA.board_section()
        if sec:
            with open(BOARD_PATH, "a", encoding="utf-8") as f:
                f.write("\n" + sec)
    except Exception:                                      # noqa: BLE001 - 제휴 큐가 없어도 옴니버스 보드는 써진다
        pass
    return BOARD_PATH


# ─────────────────────────────────────────────────────────────────────────────
# 실행
# ─────────────────────────────────────────────────────────────────────────────
def _live_allowed(live: bool) -> tuple[bool, str]:
    if not live:
        return False, "시험(dry-run)"
    if os.environ.get("GITHUB_ACTIONS") == "true":
        return True, "GitHub Actions"
    if os.environ.get("NH_SOCIAL_ALLOW_LOCAL") == "1":
        return True, "로컬 예외(NH_SOCIAL_ALLOW_LOCAL=1)"
    return False, "러너 밖 — 실제 게시 안 함(확인은 --dry-run)"


def tick(live: bool = False, max_assets: int = 2, only: tuple[str, ...] | None = None,
         now_dt: datetime | None = None) -> dict:
    """대기열의 자산을 채널별로 분배한다. live=False 면 아무 것도 올리지 않고 계획만 반환."""
    now_dt = now_dt or now()
    out = {"ok": True, "at": _iso(now_dt), "live": False, "sent": [], "queued": [], "skipped": [],
           "preview": [], "retry": [], "assets": 0}
    if live and os.path.exists(PAUSE_PATH):
        why = (load(PAUSE_PATH, {}) or {}).get("note") or "업로드 일시중지(data/social-upload-pause.json)"
        out["skipped"].append({"channel": "all", "why": why})
        return out
    allowed, why_live = _live_allowed(live)
    out["live"] = allowed
    out["live_reason"] = why_live
    q = _load_queue()
    ledger = load(LEDGER_PATH, {})
    if not isinstance(ledger, dict):
        ledger = {}
    ledger.setdefault("items", [])

    done_ids = {it.get("id") for it in q.get("items") or [] if it.get("status") == "완료"}

    def _pending_channels(a: dict) -> list[str]:
        done = a.get("done") or {}
        return [c for c in plan_channels(a.get("aspect")) if c not in done]

    pool = [it for it in (q.get("items") or []) if it.get("status") == "대기"
            and it.get("id") not in done_ids and _pending_channels(it)]
    # 남은 채널이 많은 자산부터 — 앞쪽 자산 하나가 가드(하루 상한·간격)에 막혀도 뒤 자산이 굶지 않게 한다.
    pool.sort(key=lambda a: (-len(_pending_channels(a)), str(a.get("created_at") or "")))
    picked = pool[: max(1, int(max_assets))]
    out["assets"] = len(picked)

    for asset in picked:
        planned = [c for c in plan_channels(asset.get("aspect"))
                   if (not only or c in only) and c not in (asset.get("done") or {})]
        asset_done = dict(asset.get("done") or {})
        for ch in planned:
            payload = build_payload(asset, ch)
            if not payload.get("eligible"):
                out["skipped"].append({"id": asset.get("id"), "channel": ch, "why": payload.get("reason")})
                asset_done[ch] = {"ok": False, "skipped": payload.get("reason"), "at": _iso(now_dt)}
                continue
            if payload["mode"] == "queue":
                # 자동 게시가 안 되는 채널 → 1클릭 게시 큐(승인대기). 실제 게시 아님.
                if allowed:
                    r = add_outbox(asset, payload, why="공식 API 키·심사 없음 — 대표님 1클릭 게시")
                    out["queued"].append({"id": asset.get("id"), "channel": ch, "ok": bool(r.get("ok")),
                                          "outbox_id": r.get("id")})
                    asset_done[ch] = {"ok": True, "mode": "queue", "outbox_id": r.get("id"), "at": _iso(now_dt)}
                else:
                    out["preview"].append({"id": asset.get("id"), "channel": ch, "mode": "queue",
                                           "caption": payload["caption"][:200],
                                           "cta": payload["cta"]["text"][:160]})
                continue
            # 자동(공식 API)
            g = _guard_check(ch, payload, guard_override=_guard_key_for(asset, ch))
            if not g.get("ok"):
                out["skipped"].append({"id": asset.get("id"), "channel": ch, "why": g.get("reason")})
                continue
            if not allowed:
                out["preview"].append({"id": asset.get("id"), "channel": ch, "mode": "auto",
                                       "title": payload.get("title"), "caption": payload["caption"][:200],
                                       "cta": payload["cta"]["text"][:160],
                                       "guard": {"ok": g.get("ok"), "remain": g.get("remain")}})
                continue
            try:
                res = _dispatch_auto(ch, asset, payload)
            except Exception as exc:                          # noqa: BLE001 - 한 채널 실패가 회차를 멈추지 않는다
                res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:240]}
            rec = {"at": _iso(now_dt), "asset_id": asset.get("id"), "channel": ch,
                   "title": payload.get("title") or asset.get("title") or "",
                   "ok": bool(res.get("ok")), "url": res.get("url") or "",
                   "error": res.get("error") or res.get("skipped") or "",
                   "via": res.get("via") or "", "suggestion": res.get("note") or "",
                   "publish_id": res.get("publish_id") or ""}
            ledger["items"] = (ledger.get("items") or []) + [rec]
            if res.get("ok"):
                out["sent"].append(rec)
                asset_done[ch] = {"ok": True, "url": res.get("url") or "", "at": _iso(now_dt), "via": res.get("via") or "",
                                  "publish_id": res.get("publish_id") or ""}
                _guard_record(ch, payload, res.get("url") or "", guard_override=_guard_key_for(asset, ch))
            else:
                out["skipped"].append({"id": asset.get("id"), "channel": ch, "why": rec["error"]})
                # 공개 영상 URL 미확인·일일 상한 같은 '일시적' 사유는 완료로 굳히지 않는다 — 다음 회차에 다시 시도.
                if res.get("retryable") or "공개 영상 URL" in str(res.get("skipped") or ""):
                    out.setdefault("retry", []).append({"id": asset.get("id"), "channel": ch, "why": rec["error"]})
                else:
                    asset_done[ch] = {"ok": False, "error": rec["error"], "at": _iso(now_dt)}
        asset["done"] = asset_done
        all_planned = plan_channels(asset.get("aspect"))
        if all(c in asset_done for c in all_planned):
            asset["status"] = "완료"
            asset["completed_at"] = _iso(now_dt)

    ledger["items"] = (ledger.get("items") or [])[-500:]
    ledger["updated_at"] = _iso(now_dt)
    ledger["note"] = ("옴니버스 분배 기록 — 유튜브·인스타·페이스북·스레드는 공식 API 실제 업로드, "
                      "틱톡은 초안 자동 전송(TIKTOK_AUTO_DRAFT=1) 또는 1클릭 큐, X·핀터레스트는 1클릭 게시 큐(outbox).")
    if allowed or (q.get("items") and any(a.get("done") for a in picked)):
        save(LEDGER_PATH, ledger)
        q["updated_at"] = _iso(now_dt)
        save(QUEUE_PATH, q)
    if allowed:
        render_board()
        refresh_status(save_it=True)
    return out


def _guard_key_for(asset: dict, channel: str) -> str:
    if channel in ("youtube", "youtube_long"):
        tok = _yt_token_env_for(asset, channel)
        return YT_TOKEN_TO_CHANNEL.get(tok, ("", "youtube"))[1]
    return GUARD_KEY.get(channel, channel)


# ─────────────────────────────────────────────────────────────────────────────
# 현황(정직한 리포트)
# ─────────────────────────────────────────────────────────────────────────────
def refresh_status(save_it: bool = True) -> dict:
    ledger = load(LEDGER_PATH, {}) or {}
    today = now().strftime("%Y-%m-%d")
    used: dict = {}
    sent_today = 0
    for it in ledger.get("items") or []:
        if str(it.get("at") or "").startswith(today) and it.get("ok"):
            used[it.get("channel")] = int(used.get(it.get("channel"), 0)) + 1
            sent_today += 1
    outbox = _load_outbox()
    pending = [x for x in (outbox.get("items") or []) if x.get("status") != "게시됨"]
    q = _load_queue()
    pending_assets = [x for x in (q.get("items") or []) if x.get("status") == "대기"]
    doc = {
        "schema": 1, "updated_at": _iso(), "day": today,
        "channels": capability_matrix(today_used=used),
        "today_sent": sent_today,
        "outbox_pending": len(pending),
        "queue_pending": len(pending_assets),
        "note": ("자동 = 공식 API 로 지금 바로 올라가는 채널. 1클릭 큐 = 공식 API 키·심사가 없어 "
                 "완성 문안·영상 링크만 만들어 두는 채널(자동 아님)."),
    }
    if save_it:
        save(STATUS_PATH, doc)
    return doc


def status_text(doc: dict | None = None) -> str:
    d = doc or refresh_status(save_it=False)
    lines = [f"[옴니버스] {d['updated_at']} · 오늘 자동 게시 {d['today_sent']}건 · "
             f"1클릭 큐 대기 {d['outbox_pending']}건 · 대기 자산 {d['queue_pending']}건"]
    for key, r in d["channels"].items():
        mark = "✅ 자동" if r.get("auto") else "📋 1클릭"
        lines.append(f"  {mark} {r['label']:18} · 오늘 {r.get('today', 0)}건 · {r.get('exec','')}")
        if not r.get("auto"):
            lines.append(f"       필요: {r.get('need', '')[:150]}")
    return "\n".join(lines)


def summary_md(doc: dict | None = None) -> str:
    d = doc or refresh_status(save_it=False)
    lines = ["## 🌐 SNS 옴니버스 · 댓글 자동화 현황", "",
             f"- 갱신: {d['updated_at']} · 오늘 자동 게시 **{d['today_sent']}건** · "
             f"1클릭 큐 대기 **{d['outbox_pending']}건** · 대기 자산 **{d['queue_pending']}건**", "",
             "| 채널 | 방식 | 오늘 | 더 필요한 것 |", "| --- | --- | --- | --- |"]
    for key, r in d["channels"].items():
        lines.append(f"| {r['label']} | {'자동(API)' if r.get('auto') else '1클릭 큐'} | {r.get('today', 0)} | "
                     f"{(r.get('need') or '')[:90]} |")
    return "\n".join(lines) + "\n"


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser(description="SNS 옴니버스 — 한 영상 → 전 채널 규격 분배")
    ap.add_argument("--status", action="store_true", help="채널별 연결 현황(자동 vs 1클릭 큐)")
    ap.add_argument("--dry-run", action="store_true", help="무엇이 어디로 나갈지만 확인(게시 없음)")
    ap.add_argument("--live", action="store_true", help="실제 분배(Actions 안에서만)")
    ap.add_argument("--max", type=int, default=2, help="이번 실행에 처리할 자산 수")
    ap.add_argument("--only", default="", help="채널 제한(쉼표): youtube,instagram,tiktok,x…")
    ap.add_argument("--ingest", action="store_true", help="최근 유튜브 업로드 기록을 대기열로 가져오기")
    ap.add_argument("--board", action="store_true", help="1클릭 게시 보드(MD) 다시 만들기")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    a = ap.parse_args()

    if a.status:
        doc = refresh_status(save_it=True)
        print(status_text(doc))
        if a.summary:
            with open(a.summary, "a", encoding="utf-8") as f:
                f.write(summary_md(doc) + "\n")
        return 0
    if a.board:
        p = render_board()
        print(f"[옴니버스] 1클릭 게시 보드 → {p}")
        return 0
    if a.ingest:
        r = ingest_yt_ledger()
        print(f"[옴니버스] 최근 유튜브 기록 가져오기 — {r['count']}건 추가")
        if not (a.dry_run or a.live):
            return 0
    res = tick(live=a.live, max_assets=a.max, only=tuple(x.strip() for x in a.only.split(",") if x.strip()) or None)
    print(f"[옴니버스] {'실제 분배' if res['live'] else '시험'} · 자산 {res['assets']} · "
          f"자동 게시 {len(res['sent'])} · 1클릭 큐 {len(res['queued'])} · 건너뜀 {len(res['skipped'])} · 미리보기 {len(res['preview'])}")
    for p in res["preview"][:8]:
        print(f"  · {p['id']} → {p['channel']} ({p['mode']}): {str(p.get('caption', ''))[:120]}")
    for s in res["sent"][:8]:
        print(f"  ✅ {s['channel']} {s['url']}")
    for s in res["skipped"][:8]:
        print(f"  ⏭ {s.get('channel')} — {str(s.get('why'))[:140]}")
    if a.live:
        # 2026-12-22 대표 지시 #58702 — 쿠팡 꿀템 01~18번 9:16 릴스를 번호 순서대로 자동 업로드한다.
        #   안전 상한은 같은 platform_rate_guard.check() 를 통과한 것만 · 성공한 건만 장부에 남긴다.
        #   (채널별 enabled 는 data/sns-omnibus-coupang-reels.json 에서 조절)
        try:
            import coupang_reel_upload as CRU
            cres = CRU.tick(live=True, max_channels=5, max_per_channel=1)
            print(f"[쿠팡릴스] 성공 {len(cres['sent'])} · 건너뜀 {len(cres['skipped'])} · "
                  f"미리보기 {len(cres['preview'])} · 틱톡 큐 {len(cres['queued'])}")
            for s in cres["sent"][:8]:
                print(f"  ✅ {s['channel']} #{s['no']:02d} {s['url']}")
            for s in cres["skipped"][:8]:
                print(f"  ⏭ {s.get('channel')} #{s.get('no', '-')} — {str(s.get('why'))[:140]}")
        except Exception as exc:                          # noqa: BLE001 - 쿠팡 릴스가 옴니버스 기록을 막지 않는다
            print(f"[쿠팡릴스] 생략({type(exc).__name__}: {exc})")
    if a.summary:
        with open(a.summary, "a", encoding="utf-8") as f:
            f.write(summary_md(refresh_status(save_it=True)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
