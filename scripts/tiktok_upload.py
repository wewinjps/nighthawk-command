#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TikTok 공식 Inbox Draft(video.upload) 초안 자동 전송 어댑터 — 공식 API만 · 우회 0건.

왜 필요한가 (2026-12-24 대표 승인 "ㅇㅇ")
  TikTok Content Posting API 는 공개 Direct Post 심사(audit)를 통과해야만 공개 게시가 된다.
  아직 심사 전이라 `PUBLIC_TO_EVERYONE` 자동 게시는 절대 하지 않는다.
  대신 공식 **Inbox Draft Upload**(`POST /v2/post/publish/inbox/video/init/`, scope `video.upload`)로
  사용자의 TikTok 임시저장함(수신함 알림)에 영상을 안전하게 올려 두고, 사용자가 폰에서 1초 만에
  마무리·게시하게 한다.

무엇을 하나
  ① OAuth access_token(2시간 만료)을 매 실행 시 refresh_token(180일)으로 자동 갱신한다.
     · TikTok 은 2026-11-05 부터 **refresh_token 을 매번 회전**한다(이전 토큰 즉시 무효).
     · 그래서 회전된 refresh_token/access_token 을 GitHub Secret 에 즉시 다시 저장한다
       (PAT: NIGHTHAWK_CI_PAT → scripts/set_secret.put_secret 사용 · 값은 절대 출력하지 않는다).
  ② Inbox Draft 업로드: init → FILE_UPLOAD 청크 PUT(Content-Range) → status/fetch 폴링.
     · 청크 규칙은 공식 문서 그대로: 5MB~64MB/청크, 마지막 청크는 최대 128MB, 64MB 이하 파일은
       통째 1청크, 5MB 미만은 파일 크기 그대로 1청크, total_chunk_count = floor(video_size/chunk_size).
  ③ 안전 가드
     · 하루 최대 3편(TIKTOK_DAILY_CAP 로 더 낮출 수만 있다 — 3 초과 불가)
     · 중복 업로드 방지 장부 data/tiktok-draft-ledger.json (자산 ID · SHA256 · publish_id)
     · TIKTOK_MODE 기본 `inbox_draft` — 그 외 모드(공개 Direct Post 등)는 즉시 거부
     · TIKTOK_SANDBOX 기본 1(Sandbox 자격 사용) / 0 이면 Production 자격
  ④ AI 라벨 정책(2026-09-24 시행)
     · Inbox Draft 엔드포인트 요청 본문은 `source_info` 하나뿐이다(post_info·is_aigc 없음 — 공식 문서 원문 확인).
     · 실사형 AI 생성물(is_aigc=true 로 판정)은 **캡션에 AI 표시를 붙이고**,
       앱에서 초안을 마무리할 때 'AI 생성 콘텐츠' 라벨을 켜도록 안내를 결과·장부에 남긴다.
     · 비-AI 원본에는 절대 AI 라벨을 붙이지 않는다(오라벨 금지).

환경변수 (값은 GitHub Actions Secrets / vault 에만 — 평문 출력 0건)
  TIKTOK_MODE=inbox_draft (기본) · TIKTOK_SANDBOX=1(기본)
  TIKTOK_REFRESH_TOKEN · TIKTOK_ACCESS_TOKEN · TIKTOK_OPEN_ID
  TIKTOK_SANDBOX_CLIENT_KEY(기본값 내장) · TIKTOK_SANDBOX_CLIENT_SECRET
  TIKTOK_CLIENT_KEY(기본값 내장) · TIKTOK_CLIENT_SECRET (프로덕션)
  NIGHTHAWK_CI_PAT (회전된 토큰을 GitHub Secret 에 저장 · 없으면 경고만 남김)
  TIKTOK_DAILY_CAP (기본 3 · 상한 3)

사용
  python3 scripts/tiktok_upload.py --status
  python3 scripts/tiktok_upload.py --dry-run [--asset <id> | --video <mp4> --caption ...]
  python3 scripts/tiktok_upload.py --refresh-only                # 토큰 갱신 실측(업로드 없음)
  NH_TIKTOK_ALLOW_LOCAL=1 python3 scripts/tiktok_upload.py --live --video reels/coupang/01-...mp4 \
      --asset-id coupang-01-... --title "..." --caption "..." --is-aigc 1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Callable

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
DATA = os.path.join(ROOT, "data")
LEDGER_PATH = os.path.join(DATA, "tiktok-draft-ledger.json")
QUEUE_PATH = os.path.join(DATA, "sns-omnibus-queue.json")
YT_PUBLISH_PATH = os.path.join(DATA, "yt-channels-publish.json")

TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
INBOX_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
STATUS_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"

# 공개 client key(비밀 아님). 환경변수가 비면 이 값을 쓴다 — 시크릿은 env/vault 에만.
SANDBOX_CLIENT_KEY = "sbaww5vspdskyybst5"          # MoneyArchiveLab Sandbox (dangahunter_kr)
PROD_CLIENT_KEY = "awkkgg7k2g0mpw34"               # MoneyArchiveLab Publisher

ALLOWED_MODES = ("inbox_draft",)
DEFAULT_MODE = "inbox_draft"

# 공식 문서(2026-12-16) 청크 규칙
MIN_CHUNK = 5_000_000                              # 5 MB
MAX_CHUNK = 64_000_000                             # 64 MB
MAX_FINAL_CHUNK = 128_000_000                      # 마지막 청크 상한 128 MB
MAX_CHUNKS = 1000
MAX_VIDEO_BYTES = 4 * 1024 * 1024 * 1024           # 4 GB

DAILY_CAP_DEFAULT = 3
DAILY_CAP_CEILING = 3                              # TIKTOK_DAILY_CAP 로 올릴 수 없다

MIME_BY_EXT = {".mp4": "video/mp4", ".mov": "video/quicktime", ".qt": "video/quicktime",
               ".webm": "video/webm"}
TEXT_EXT = (".txt", ".md", ".json", ".html", ".py")

# Inbox Draft API 요청에는 post_info/is_aigc 필드가 없다(공식 문서 원문 확인).
INBOX_HAS_AIGC_FIELD = False
AI_LABEL_TEXT = "AI 생성 미디어 포함"
AI_LABEL_SUFFIX = "\n\n🤖 AI 생성 미디어 포함 · AI-generated"
AI_NOTE_AI = ("Inbox Draft API 요청 본문은 source_info 만 받는다 — post_info·is_aigc 필드 없음(공식 문서 확인). "
              "그래서 AI 표시는 ① 캡션 문구에 붙이고 ② TikTok 앱에서 초안을 열어 게시하기 전 "
              "'AI 생성 콘텐츠' 라벨을 켠다(실사형 AI 생성물).")
AI_NOTE_HUMAN = "비-AI 원본 — AI 라벨을 붙이지 않는다(오라벨 금지)."

# 재시도해도 되는(자산을 완료로 굳히지 않는) 오류 코드
RETRYABLE_ERROR_CODES = {
    "rate_limit_exceeded",
    "spam_risk_too_many_pending_share",
    "internal",
}


def now() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def load_json(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                          # noqa: BLE001
        return default if default is not None else {}


def save_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _as_bool(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v or "").strip().lower() in ("1", "true", "yes", "y", "on")


# ─────────────────────────────────────────────────────────────────────────────
# 설정 · 모드 가드
# ─────────────────────────────────────────────────────────────────────────────
def resolve_config(env: dict | None = None) -> dict:
    """환경변수에서 TikTok 자격을 읽는다(값은 절대 로그·출력하지 않는다 — 존재 여부만 노출)."""
    env = os.environ if env is None else env
    mode = str(env.get("TIKTOK_MODE") or DEFAULT_MODE).strip().lower() or DEFAULT_MODE
    sb_raw = env.get("TIKTOK_SANDBOX")
    sandbox = True if sb_raw is None or str(sb_raw).strip() == "" else _as_bool(sb_raw)
    if sandbox:
        client_key = str(env.get("TIKTOK_SANDBOX_CLIENT_KEY") or "").strip() or SANDBOX_CLIENT_KEY
        client_secret = str(env.get("TIKTOK_SANDBOX_CLIENT_SECRET") or "").strip()
    else:
        client_key = str(env.get("TIKTOK_CLIENT_KEY") or "").strip() or PROD_CLIENT_KEY
        client_secret = str(env.get("TIKTOK_CLIENT_SECRET") or "").strip()
    return {
        "mode": mode,
        "sandbox": sandbox,
        "client_key": client_key,
        "client_secret": client_secret,
        "refresh_token": str(env.get("TIKTOK_REFRESH_TOKEN") or "").strip(),
        "access_token": str(env.get("TIKTOK_ACCESS_TOKEN") or "").strip(),
        "open_id": str(env.get("TIKTOK_OPEN_ID") or "").strip(),
    }


def mode_error(mode: str) -> str:
    """허용 모드는 공식 Inbox Draft 뿐이다 — 공개 Direct Post 는 심사 전 금지."""
    m = str(mode or DEFAULT_MODE).strip().lower() or DEFAULT_MODE
    if m in ALLOWED_MODES:
        return ""
    return (f"TIKTOK_MODE={m} 거부 — 공식 Inbox Draft(video.upload)만 허용한다. "
            "공개 Direct Post(PUBLIC_TO_EVERYONE)는 TikTok 감사(audit) 통과 전 금지.")


def config_summary(env: dict | None = None) -> dict:
    """토큰 값 0건 — 준비 여부만."""
    cfg = resolve_config(env)
    return {
        "mode": cfg["mode"], "mode_ok": not mode_error(cfg["mode"]), "sandbox": cfg["sandbox"],
        "has_client_key": bool(cfg["client_key"]), "has_client_secret": bool(cfg["client_secret"]),
        "has_refresh_token": bool(cfg["refresh_token"]), "has_access_token": bool(cfg["access_token"]),
        "has_open_id": bool(cfg["open_id"]),
        "inbox_draft_api_supports_is_aigc": INBOX_HAS_AIGC_FIELD,
    }


# ─────────────────────────────────────────────────────────────────────────────
# HTTP (주입 가능 — 단위 테스트는 이 함수를 바꿔 끼운다)
# ─────────────────────────────────────────────────────────────────────────────
def _http(url: str, *, method: str = "GET", headers: dict | None = None,
          data: bytes | None = None, timeout: int = 60) -> tuple[int, object, dict]:
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "ignore")
            try:
                body = json.loads(raw) if raw.strip().startswith(("{", "[")) else raw
            except Exception:                                  # noqa: BLE001
                body = raw[:400]
            return int(resp.status), body, {str(k).lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "ignore")
        try:
            body = json.loads(raw)
        except Exception:                                      # noqa: BLE001
            body = raw[:400]
        return int(e.code), body, {}
    except Exception as exc:                                   # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}", {}


def _err_fields(body) -> tuple[str, str, str]:
    """TikTok 오류 구조 → (code, message, log_id). 토큰은 담기지 않는다."""
    if isinstance(body, dict):
        e = body.get("error")
        if isinstance(e, dict):
            return str(e.get("code") or ""), str(e.get("message") or ""), str(e.get("log_id") or "")
        if isinstance(e, str):
            return e, str(body.get("error_description") or body.get("message") or ""), str(body.get("log_id") or "")
    return "", "", ""


# ─────────────────────────────────────────────────────────────────────────────
# ① OAuth 토큰 갱신 (회전 포함)
# ─────────────────────────────────────────────────────────────────────────────
def refresh_access_token(cfg: dict, *, timeout: int = 30) -> dict:
    """POST /v2/oauth/token/ (grant_type=refresh_token).

    응답에는 새 access_token 과 **새 refresh_token(회전)** 이 들어 있다.
    반환 dict 의 토큰 필드는 호출자가 화면·장부에 쓰지 말고, 저장·메모리 사용에만 쓴다.
    """
    if not cfg.get("client_secret") or not cfg.get("refresh_token") or not cfg.get("client_key"):
        return {"ok": False, "http_status": 0, "error": "missing_credentials",
                "error_description": "client_key/client_secret/refresh_token 중 빈 값", "log_id": "",
                "access_token": "", "refresh_token": "", "expires_in": 0, "refresh_expires_in": 0,
                "scope": "", "open_id": "", "token_type": ""}
    form = urllib.parse.urlencode({
        "client_key": cfg["client_key"],
        "client_secret": cfg["client_secret"],
        "grant_type": "refresh_token",
        "refresh_token": cfg["refresh_token"],
    }).encode("utf-8")
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Cache-Control": "no-cache"}
    st, body, _ = _http(TOKEN_URL, method="POST", headers=headers, data=form, timeout=timeout)
    out = {"ok": False, "http_status": st, "access_token": "", "refresh_token": "",
           "expires_in": 0, "refresh_expires_in": 0, "scope": "", "open_id": "", "token_type": "",
           "error": "", "error_description": "", "log_id": ""}
    if not isinstance(body, dict):
        out["error"] = f"http_{st}"
        out["error_description"] = str(body)[:160]
        return out
    if st == 200 and body.get("access_token"):
        out.update({
            "ok": True,
            "access_token": str(body.get("access_token") or ""),
            "refresh_token": str(body.get("refresh_token") or ""),
            "expires_in": int(body.get("expires_in") or 0),
            "refresh_expires_in": int(body.get("refresh_expires_in") or 0),
            "scope": str(body.get("scope") or ""),
            "open_id": str(body.get("open_id") or ""),
            "token_type": str(body.get("token_type") or ""),
        })
        return out
    code, msg, log_id = _err_fields(body)
    out["error"] = code or f"http_{st}"
    out["error_description"] = msg[:200]
    out["log_id"] = log_id
    return out


def refresh_public_meta(res: dict) -> dict:
    """refresh_access_token() 결과에서 토큰 값을 뺀 안전한 요약만."""
    return {
        "ok": bool(res.get("ok")), "http_status": int(res.get("http_status") or 0),
        "expires_in": int(res.get("expires_in") or 0),
        "refresh_expires_in": int(res.get("refresh_expires_in") or 0),
        "scope": res.get("scope") or "", "token_type": res.get("token_type") or "",
        "open_id": res.get("open_id") or "", "error": res.get("error") or "",
        "error_description": res.get("error_description") or "", "log_id": res.get("log_id") or "",
        "rotated_refresh_token": bool(res.get("refresh_token")),
    }


def _github_put_secret(repo: str, name: str, value: str) -> tuple[bool, str]:
    """scripts/set_secret.put_secret 위임(시험에서는 이 함수를 갈아 끼운다)."""
    import set_secret as SS
    return SS.put_secret(repo, name, value)


def persist_rotated_tokens(refresh_token: str, access_token: str = "", *,
                           env: dict | None = None) -> dict:
    """회전된 토큰을 GitHub Actions Secret 에 다시 저장한다(값 출력 0건).

    TikTok 은 2026-11-05 부터 refresh_token 을 매번 회전하고 이전 토큰을 즉시 무효화한다.
    저장 실패는 경고로 남기되 토큰 값은 절대 로그·장부에 쓰지 않는다.
    """
    env = os.environ if env is None else env
    out = {"ok": False, "updated": [], "warnings": [], "error": ""}
    if not refresh_token:
        out["warnings"].append("새 refresh_token 없음 — GitHub Secret 저장 생략")
        return out
    pat = str(env.get("NIGHTHAWK_CI_PAT") or env.get("GITHUB_CI_PAT") or env.get("GH_CI_PAT") or "").strip()
    repo = str(env.get("GITHUB_REPOSITORY") or "wewinjps/nighthawk-command").strip() or "wewinjps/nighthawk-command"
    if not pat:
        out["warnings"].append("PAT 없음(NIGHTHAWK_CI_PAT 미설정) — 회전된 refresh_token을 GitHub Secret 에 저장하지 못함")
        return out
    targets = [("TIKTOK_REFRESH_TOKEN", refresh_token)]
    if access_token:
        targets.append(("TIKTOK_ACCESS_TOKEN", access_token))
    all_ok = True
    for name, val in targets:
        try:
            ok, msg = _github_put_secret(repo, name, val)
        except Exception as exc:                               # noqa: BLE001
            ok, msg = False, f"{type(exc).__name__}: {exc}"[:160]
        if ok:
            out["updated"].append(name)
        else:
            all_ok = False
            out["warnings"].append(f"{name} 저장 실패: {str(msg)[:160]}")
    out["ok"] = all_ok and len(out["updated"]) == len(targets)
    if not out["ok"] and not out["error"]:
        out["error"] = "; ".join(out["warnings"])[:240]
    return out


def _write_token_out_file(path: str, refresh_token: str, access_token: str = "") -> None:
    """로컬 1회 조치(예: vault 반영)용 임시 파일 — 0600 · 저장소 밖 경로만 쓴다."""
    ap = os.path.abspath(path)
    if ap == ROOT or ap.startswith(ROOT + os.sep):
        raise ValueError("토큰 임시 파일은 저장소 밖 경로에만 쓸 수 있다")
    os.makedirs(os.path.dirname(ap), exist_ok=True)
    tmp = ap + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"refresh_token": refresh_token, "access_token": access_token,
                   "at": _iso()}, f)
    os.replace(tmp, ap)


def refresh_and_persist(cfg: dict, *, env: dict | None = None) -> dict:
    """토큰 갱신 + 회전 토큰 저장. 돌려주는 화면용 dict 에는 토큰 값이 없다.

    메모리에서만 쓰려면 내부 `_access_token`·`_refresh_token` 키를 꺼내 쓴다(출력 금지).
    """
    res = refresh_access_token(cfg)
    pub = refresh_public_meta(res)
    out = {"ok": bool(res.get("ok")), "refresh": pub, "persist": {"ok": False, "updated": [], "warnings": []},
           "_access_token": res.get("access_token") or "", "_refresh_token": res.get("refresh_token") or ""}
    if res.get("ok"):
        out["persist"] = persist_rotated_tokens(res.get("refresh_token") or "", res.get("access_token") or "", env=env)
        if not out["persist"].get("ok"):
            out["rotate_persist_warning"] = "회전된 토큰이 GitHub Secret 에 저장되지 않았다 — 다음 실행 전 저장 필요"
        tf = str((env or {}).get("TIKTOK_TOKEN_OUT_FILE") or "").strip()
        if tf:
            try:
                _write_token_out_file(tf, res.get("refresh_token") or "", res.get("access_token") or "")
                out["token_out_file"] = os.path.abspath(tf)
            except Exception as exc:                           # noqa: BLE001
                out["token_out_warning"] = f"토큰 임시 파일 기록 실패: {type(exc).__name__}"
    return out


# ─────────────────────────────────────────────────────────────────────────────
# ② 청크 계산 · 파일 지문
# ─────────────────────────────────────────────────────────────────────────────
def compute_chunks(video_size: int, chunk_size: int | None = None) -> dict:
    """공식 Transfer Media Files 규칙대로 (video_size, chunk_size, total_chunk_count) 를 정한다.

    · 5MB 이하(5MB 미만 포함)는 통째 1청크, chunk_size = video_size
    · 64MB 이하 파일은 통째 1청크 가능(chunk_size = video_size)
    · 64MB 초과 파일은 chunk_size ≤ 64MB 이며 total_chunk_count = floor(video_size / chunk_size)
    · 마지막 청크는 chunk_size + 나머지(최대 128MB)
    """
    size = int(video_size)
    if size <= 0:
        raise ValueError("video_size must be positive")
    if size > MAX_VIDEO_BYTES:
        raise ValueError(f"파일이 4GB 상한을 넘는다({size} bytes)")

    if chunk_size is None:
        if size <= MAX_CHUNK:
            return {"video_size": size, "chunk_size": size, "total_chunk_count": 1}
        # 64MB 초과 → 최소 2청크가 되도록 size//2 이하로 잡는다(그래도 ≤ 64MB)
        cs = min(MAX_CHUNK, size // 2)
    else:
        cs = int(chunk_size)
        if size < MIN_CHUNK:
            # 5MB 미만은 통째로 보내야 한다(문서 규칙) — 다른 chunk_size 는 허용하지 않는다.
            if cs != size:
                raise ValueError("5MB 미만 영상은 chunk_size = video_size 로 1청크여야 한다")
        else:
            if cs < MIN_CHUNK or cs > MAX_CHUNK:
                raise ValueError(f"chunk_size 는 5MB~64MB 여야 한다({cs})")

    count = size // cs
    if count < 1:
        count = 1
    if count > MAX_CHUNKS:
        raise ValueError(f"청크 수가 상한(1000)을 넘는다({count})")
    last_len = size - (count - 1) * cs
    if last_len > MAX_FINAL_CHUNK:
        raise ValueError(f"마지막 청크가 128MB 상한을 넘는다({last_len})")
    if count > 1 and cs < MIN_CHUNK:
        raise ValueError(f"각 청크는 5MB 이상이어야 한다({cs})")
    return {"video_size": size, "chunk_size": cs, "total_chunk_count": count,
            "last_chunk_size": last_len}


def plan_chunks(meta: dict) -> list[dict]:
    """(first_byte, last_byte, length) 목록 — chunks must be sent in order."""
    size = int(meta["video_size"])
    cs = int(meta["chunk_size"])
    count = int(meta["total_chunk_count"])
    out: list[dict] = []
    for i in range(count):
        first = i * cs
        last = size - 1 if i == count - 1 else first + cs - 1
        out.append({"index": i, "first_byte": first, "last_byte": last, "length": last - first + 1,
                    "content_range": f"bytes {first}-{last}/{size}"})
    return out


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def mime_type(path: str) -> str:
    return MIME_BY_EXT.get(os.path.splitext(str(path or "").lower())[1], "")


# ─────────────────────────────────────────────────────────────────────────────
# ③ AI 라벨 — 실사형 AI 생성물만 표시, 비-AI 원본은 절대 붙이지 않는다
# ─────────────────────────────────────────────────────────────────────────────
_AI_TEXT_RE = re.compile(r"AI\s*생성\s*미디어\s*포함|\(AI활용\)|AI-generated|AI generated|AI\s*생성\s*콘텐츠", re.I)


def _video_id_from_asset(asset: dict) -> str:
    sid = str(asset.get("source_id") or "")
    if sid.startswith("ytc:") or sid.startswith("yt:"):
        return sid.rsplit(":", 1)[-1]
    for k in ("video_id", "youtube_id"):
        if asset.get(k):
            return str(asset[k])
    url = str(asset.get("url") or asset.get("origin_url") or "")
    m = re.search(r"(?:youtu\.be/|v=)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else ""


def is_ai_generated(asset: dict, *, yt_ledger: dict | None = None) -> bool:
    """이 영상이 AI 생성/합성 미디어를 포함하는지 판정한다(보수적: 명시 신호가 없으면 False).

    우선순위 ① 자산의 명시 플래그 ② 라벨·캡션의 AI 표시 문구
              ③ 옴니버스 대기열이 유래한 유튜브 원장의 contains_synthetic_media.
    """
    a = asset or {}
    for k in ("is_aigc", "is_ai_generated", "contains_synthetic_media", "synthetic_media"):
        if k in a and a.get(k) is not None:
            return _as_bool(a.get(k))
    labels = " ".join(str(x) for x in (a.get("labels") or []))
    text = f"{labels} {a.get('caption') or ''} {a.get('title') or ''}"
    if _AI_TEXT_RE.search(text):
        return True
    vid = _video_id_from_asset(a)
    if vid:
        led = yt_ledger if yt_ledger is not None else load_json(YT_PUBLISH_PATH, {})
        for it in (led.get("items") or []):
            if str(it.get("video_id") or "") == vid and it.get("contains_synthetic_media") is not None:
                return _as_bool(it.get("contains_synthetic_media"))
    return False


def prepare_caption(caption: str, is_aigc: bool, *, limit: int = 2200) -> str:
    """최종 캡션. is_aigc=True 면 AI 표시 문구를 (중복 없이) 붙인다. False 면 원문 그대로."""
    cap = str(caption or "").strip()
    if not is_aigc:
        return cap[:limit]
    if re.search(r"AI\s*생성\s*미디어\s*포함|AI-generated", cap, re.I):
        return cap[:limit]
    room = max(0, limit - len(AI_LABEL_SUFFIX))
    return (cap[:room].rstrip() + AI_LABEL_SUFFIX).strip()


def ai_label_guidance(is_aigc: bool, caption: str = "") -> dict:
    """Inbox Draft API 는 is_aigc 필드가 없다 — 그래서 캡션 표시 + 앱 라벨 ON 안내를 정확히 남긴다."""
    return {
        "is_aigc": bool(is_aigc),
        "api_field_supported": INBOX_HAS_AIGC_FIELD,
        "api_field": "none (inbox_draft: source_info only)",
        "caption_has_label": bool(is_aigc) and bool(re.search(r"AI\s*생성\s*미디어\s*포함|AI-generated", caption or "", re.I)),
        "note": AI_NOTE_AI if is_aigc else AI_NOTE_HUMAN,
    }


# ─────────────────────────────────────────────────────────────────────────────
# ④ 장부(중복 방지 · 하루 상한)
# ─────────────────────────────────────────────────────────────────────────────
def load_ledger() -> dict:
    d = load_json(LEDGER_PATH, {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("schema", 1)
    d.setdefault("items", [])
    d.setdefault("updated_at", "")
    return d


def save_ledger(ledger: dict) -> None:
    ledger["items"] = (ledger.get("items") or [])[-500:]
    ledger["updated_at"] = _iso()
    ledger["note"] = ("TikTok 공식 Inbox Draft(video.upload) 초안 전송 장부 — 자산 ID · SHA256 · publish_id. "
                      "한 번 초안이 전송된 자산(ok=true)은 다시 보내지 않는다. 공개 게시는 하지 않는다.")
    save_json(LEDGER_PATH, ledger)


def daily_cap(env: dict | None = None) -> int:
    env = os.environ if env is None else env
    try:
        v = int(str(env.get("TIKTOK_DAILY_CAP") or DAILY_CAP_DEFAULT).strip())
    except Exception:                                          # noqa: BLE001
        v = DAILY_CAP_DEFAULT
    return max(0, min(DAILY_CAP_CEILING, v))


def ledger_day_count(ledger: dict, day: str) -> int:
    return sum(1 for it in (ledger.get("items") or [])
               if it.get("ok") and not it.get("dry_run") and str(it.get("at") or "")[:10] == day)


def ledger_check(ledger: dict, *, asset_id: str = "", sha: str = "", env: dict | None = None,
                 now_dt: datetime | None = None) -> dict:
    """중복(자산 ID · SHA256) · 하루 상한(기본 3편) 검사."""
    day = (now_dt or now()).strftime("%Y-%m-%d")
    cap = daily_cap(env)
    used = ledger_day_count(ledger, day)
    if cap <= 0:
        return {"ok": False, "why": "틱톡 초안 하루 상한 0편(TIKTOK_DAILY_CAP=0)", "used": used, "cap": cap,
                "retryable": True}
    if used >= cap:
        return {"ok": False, "why": f"틱톡 초안 하루 상한 도달({used}/{cap}) — 내일 다시", "used": used, "cap": cap,
                "retryable": True}
    for it in (ledger.get("items") or []):
        if not it.get("ok") or it.get("dry_run"):
            continue
        if asset_id and str(it.get("asset_id") or "") == asset_id:
            return {"ok": False, "why": f"이미 초안 전송된 자산(중복 차단) — publish_id={it.get('publish_id') or '-'}",
                    "used": used, "cap": cap, "retryable": False, "duplicate": True}
        if sha and str(it.get("sha256") or "") == sha:
            return {"ok": False, "why": "같은 SHA256 영상이 이미 초안 전송됨(중복 차단)", "used": used, "cap": cap,
                    "retryable": False, "duplicate": True}
    return {"ok": True, "why": "", "used": used, "cap": cap, "retryable": False}


def record_entry(ledger: dict, entry: dict) -> dict:
    ledger.setdefault("items", []).append(entry)
    save_ledger(ledger)
    return entry


# ─────────────────────────────────────────────────────────────────────────────
# ⑤ Inbox Draft 업로드 (공식 API 단계별)
# ─────────────────────────────────────────────────────────────────────────────
def build_init_payload(video_size: int, chunk_size: int, total_chunk_count: int) -> dict:
    """공식 Upload a Video as a Draft 요청 본문 — source_info 하나뿐(post_info 없음)."""
    return {"source_info": {"source": "FILE_UPLOAD", "video_size": int(video_size),
                            "chunk_size": int(chunk_size), "total_chunk_count": int(total_chunk_count)}}


def init_inbox_upload(access_token: str, *, video_size: int, chunk_size: int,
                      total_chunk_count: int, timeout: int = 60) -> dict:
    payload = build_init_payload(video_size, chunk_size, total_chunk_count)
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json; charset=UTF-8"}
    st, body, _ = _http(INBOX_INIT_URL, method="POST", headers=headers,
                        data=json.dumps(payload).encode("utf-8"), timeout=timeout)
    code, msg, log_id = _err_fields(body)
    data = body.get("data") if isinstance(body, dict) else None
    data = data if isinstance(data, dict) else {}
    publish_id = str(data.get("publish_id") or "")
    upload_url = str(data.get("upload_url") or "")
    ok = st == 200 and (code in ("", "ok")) and bool(publish_id) and bool(upload_url)
    return {"ok": ok, "http_status": st, "publish_id": publish_id, "upload_url": upload_url,
            "error_code": code if not ok else "", "error_message": msg[:200] if not ok else "",
            "log_id": log_id, "request_keys": sorted(payload.keys())}


def put_chunk(upload_url: str, chunk: bytes, *, first_byte: int, last_byte: int, total_size: int,
              content_type: str = "video/mp4", timeout: int = 180) -> dict:
    headers = {
        "Content-Type": content_type,
        "Content-Length": str(len(chunk)),
        "Content-Range": f"bytes {first_byte}-{last_byte}/{total_size}",
    }
    st, body, rh = _http(upload_url, method="PUT", headers=headers, data=chunk, timeout=timeout)
    ok = st in (200, 201, 206)
    return {"ok": ok, "http_status": st, "content_range": str(rh.get("content-range") or ""),
            "error": "" if ok else str(body)[:200]}


def fetch_status(access_token: str, publish_id: str, *, timeout: int = 30) -> dict:
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json; charset=UTF-8"}
    st, body, _ = _http(STATUS_URL, method="POST", headers=headers,
                        data=json.dumps({"publish_id": publish_id}).encode("utf-8"), timeout=timeout)
    code, msg, log_id = _err_fields(body)
    data = body.get("data") if isinstance(body, dict) else None
    data = data if isinstance(data, dict) else {}
    ok = st == 200 and code in ("", "ok")
    return {"ok": ok, "http_status": st, "status": str(data.get("status") or ""),
            "fail_reason": str(data.get("fail_reason") or ""),
            "uploaded_bytes": int(data.get("uploaded_bytes") or 0),
            "publicaly_available_post_id": data.get("publicaly_available_post_id") or [],
            "error_code": code if not ok else "", "error_message": msg[:200] if not ok else "", "log_id": log_id}


def _poll_tries(env: dict | None = None) -> int:
    env = os.environ if env is None else env
    try:
        return max(1, min(20, int(str(env.get("TIKTOK_POLL_TRIES") or "6").strip())))
    except Exception:                                          # noqa: BLE001
        return 6


def _poll_interval(env: dict | None = None) -> float:
    env = os.environ if env is None else env
    try:
        return max(0.0, min(30.0, float(str(env.get("TIKTOK_POLL_INTERVAL") or "3").strip())))
    except Exception:                                          # noqa: BLE001
        return 3.0


def upload_inbox_draft(video_path: str, *, caption: str = "", is_aigc: bool = False,
                       cfg: dict | None = None, env: dict | None = None,
                       poll_tries: int | None = None, poll_interval: float | None = None,
                       sleep_fn: Callable[[float], None] = time.sleep,
                       now_dt: datetime | None = None) -> dict:
    """영상 1개를 TikTok 임시저장함(Inbox Draft)에 공식 API 로 보낸다(공개 게시 아님)."""
    env = os.environ if env is None else env
    cfg = cfg or resolve_config(env)
    out = {"ok": False, "step": "", "error": "", "skipped": "", "retryable": False,
           "publish_id": "", "status": "", "fail_reason": "", "is_aigc": bool(is_aigc),
           "caption": prepare_caption(caption, is_aigc), "synthetic_media_flag": "",
           "ai_label": ai_label_guidance(is_aigc, prepare_caption(caption, is_aigc)),
           "polls": [], "chunks": {}, "refresh": {}, "persist": {}, "warnings": [],
           "via": "tiktok_inbox_draft", "dry_run": False}

    why = mode_error(cfg.get("mode"))
    if why:
        out["skipped"] = why
        return out
    path = str(video_path or "")
    if not path or not os.path.isfile(path):
        out["skipped"] = f"영상 파일 없음 — {path or '(경로 없음)'}"
        return out
    ctype = mime_type(path)
    if not ctype:
        out["skipped"] = f"지원하지 않는 형식(MP4·MOV·WebM만) — {os.path.basename(path)}"
        return out
    size = os.path.getsize(path)
    try:
        meta = compute_chunks(size)
    except ValueError as exc:
        out["skipped"] = f"청크 계산 불가: {exc}"
        return out
    plans = plan_chunks(meta)
    out["chunks"] = {"video_size": size, "chunk_size": meta["chunk_size"],
                     "total_chunk_count": meta["total_chunk_count"], "mime": ctype,
                     "ranges": [p["content_range"] for p in plans]}

    # ① 토큰 갱신(+회전 토큰 저장)
    out["step"] = "refresh"
    rr = refresh_and_persist(cfg, env=env)
    out["refresh"] = rr.get("refresh") or {}
    out["persist"] = rr.get("persist") or {}
    if rr.get("rotate_persist_warning"):
        out["warnings"].append(rr["rotate_persist_warning"])
    if not rr.get("ok"):
        out["error"] = f"토큰 갱신 실패: {out['refresh'].get('error') or 'unknown'} (HTTP {out['refresh'].get('http_status')})"
        out["retryable"] = out["refresh"].get("http_status") in (0, 429, 500, 502, 503, 504)
        return out
    access = str(rr.get("_access_token") or "")
    if not access:
        out["error"] = "토큰 갱신 응답에 access_token 없음"
        return out

    # ② 초기화
    out["step"] = "init"
    init = init_inbox_upload(access, video_size=size, chunk_size=meta["chunk_size"],
                             total_chunk_count=meta["total_chunk_count"])
    if not init.get("ok"):
        out["error"] = (f"{init.get('error_code') or 'init_failed'}: {init.get('error_message') or ''}".strip()
                        or f"init HTTP {init.get('http_status')}")
        out["error_code"] = init.get("error_code") or ""
        out["http_status"] = init.get("http_status")
        out["log_id"] = init.get("log_id") or ""
        out["retryable"] = bool(init.get("error_code") in RETRYABLE_ERROR_CODES
                                or init.get("http_status") in (0, 429, 500, 502, 503, 504))
        return out
    publish_id = init["publish_id"]
    upload_url = init["upload_url"]
    out["publish_id"] = publish_id

    # ③ 청크 PUT (순서대로)
    out["step"] = "upload"
    uploaded = 0
    try:
        with open(path, "rb") as fh:
            for p in plans:
                fh.seek(p["first_byte"])
                buf = fh.read(p["length"])
                if len(buf) != p["length"]:
                    out["error"] = f"파일 읽기 실패(청크 {p['index']}: {len(buf)}/{p['length']} bytes)"
                    return out
                r = put_chunk(upload_url, buf, first_byte=p["first_byte"], last_byte=p["last_byte"],
                              total_size=size, content_type=ctype)
                uploaded += 1
                if not r.get("ok"):
                    out["error"] = f"청크 {p['index']} 업로드 실패 HTTP {r.get('http_status')} {r.get('error') or ''}".strip()
                    out["http_status"] = r.get("http_status")
                    out["retryable"] = r.get("http_status") in (0, 403, 404, 416, 500, 502, 503, 504)
                    return out
    except OSError as exc:
        out["error"] = f"파일 읽기 오류: {type(exc).__name__}: {exc}"[:160]
        return out
    out["uploaded_chunks"] = uploaded
    out["http_status"] = 201

    # ④ 상태 폴링 — SEND_TO_USER_INBOX 가 Inbox Draft 의 도착 확인 상태다.
    out["step"] = "status"
    tries = int(poll_tries if poll_tries is not None else _poll_tries(env))
    interval = float(poll_interval if poll_interval is not None else _poll_interval(env))
    last: dict = {}
    for attempt in range(1, tries + 1):
        s = fetch_status(access, publish_id)
        last = s
        out["polls"].append({"attempt": attempt, "http_status": s.get("http_status"),
                             "status": s.get("status"), "fail_reason": s.get("fail_reason"),
                             "uploaded_bytes": s.get("uploaded_bytes")})
        if s.get("ok"):
            st_now = s.get("status") or ""
            if st_now in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
                out.update({"ok": True, "status": st_now,
                            "fail_reason": s.get("fail_reason") or "",
                            "uploaded_bytes": s.get("uploaded_bytes") or 0})
                out["synthetic_media_flag"] = "caption+app_toggle_required" if is_aigc else "not_ai"
                return out
            if st_now == "FAILED":
                out.update({"ok": False, "status": "FAILED", "fail_reason": s.get("fail_reason") or "",
                            "error": f"TikTok 처리 실패: {s.get('fail_reason') or 'FAILED'}"})
                return out
        elif s.get("http_status") not in (0, 429, 500, 502, 503, 504):
            out.update({"ok": False, "status": s.get("status") or "",
                        "error": f"상태 조회 실패 HTTP {s.get('http_status')} {s.get('error_code') or ''}".strip()})
            return out
        if attempt < tries and interval > 0:
            sleep_fn(interval)
    # 청크 전송(201)은 끝났다 — 상태가 아직 처리중이면 재전송하지 않도록 성공(처리중)으로 남긴다.
    out.update({"ok": True, "status": (last.get("status") or "PROCESSING_UPLOAD"),
                "uploaded_bytes": last.get("uploaded_bytes") or 0,
                "note": "업로드 완료(청크 201) — TikTok 처리중(PROCESSING_UPLOAD). 중복 전송을 막기 위해 다시 보내지 않는다.",
                "synthetic_media_flag": "caption+app_toggle_required" if is_aigc else "not_ai"})
    return out


# ─────────────────────────────────────────────────────────────────────────────
# ⑥ 옴니버스 자산 1개 → 초안 전송 (+ dry-run 계획)
# ─────────────────────────────────────────────────────────────────────────────
def plan_asset(asset: dict, payload: dict | None = None, *, env: dict | None = None,
               now_dt: datetime | None = None, ledger: dict | None = None) -> dict:
    """네트워크 0회 — 무엇을 어떻게 보낼지 계획만 돌려준다."""
    env = os.environ if env is None else env
    payload = payload or {}
    asset = asset or {}
    ledger = ledger if ledger is not None else load_ledger()
    cfg = resolve_config(env)
    asset_id = str(asset.get("id") or payload.get("asset_id") or "")
    video_file = str(payload.get("video_file") or asset.get("video_file") or "")
    path = video_file if os.path.isabs(video_file) else os.path.join(ROOT, video_file)
    caption = str(payload.get("caption") or asset.get("caption") or "")
    is_aigc = is_ai_generated(asset)
    prepared = prepare_caption(caption, is_aigc)
    plan = {"ok": True, "dry_run": True, "asset_id": asset_id, "video_file": video_file,
            "path": path, "exists": bool(path) and os.path.isfile(path), "size": 0, "sha256": "",
            "chunks": {}, "is_aigc": is_aigc, "caption": prepared, "caption_preview": prepared[:200],
            "ai_label": ai_label_guidance(is_aigc, prepared), "mode": cfg["mode"], "sandbox": cfg["sandbox"],
            "config": config_summary(env), "guard": {}, "publish_id": "", "status": "planned"}
    why = mode_error(cfg["mode"])
    if why:
        plan["ok"] = False
        plan["skipped"] = why
        return plan
    sha = ""
    size = 0
    if plan["exists"]:
        size = os.path.getsize(path)
        sha = sha256_file(path)
        plan["size"], plan["sha256"] = size, sha
        try:
            meta = compute_chunks(size)
            plan["chunks"] = {"video_size": size, "chunk_size": meta["chunk_size"],
                              "total_chunk_count": meta["total_chunk_count"],
                              "ranges": [p["content_range"] for p in plan_chunks(meta)]}
        except ValueError as exc:
            plan["chunks"] = {"error": str(exc)}
    else:
        plan["skipped"] = f"영상 파일 없음 — {video_file or '(경로 없음)'}"
    guard = ledger_check(ledger, asset_id=asset_id, sha=sha, env=env, now_dt=now_dt)
    plan["guard"] = guard
    if plan["exists"] and not guard.get("ok"):
        plan["ok"] = False
        plan["skipped"] = guard.get("why") or "가드 차단"
    return plan


def upload_asset_draft(asset: dict, payload: dict | None = None, *, env: dict | None = None,
                       now_dt: datetime | None = None, sleep_fn: Callable[[float], None] = time.sleep,
                       record: bool = True) -> dict:
    """옴니버스 자산 1개를 TikTok Inbox Draft 로 보낸다(가드 → 갱신 → 업로드 → 장부)."""
    env = os.environ if env is None else env
    payload = payload or {}
    asset = asset or {}
    asset_id = str(asset.get("id") or payload.get("asset_id") or "")
    video_file = str(payload.get("video_file") or asset.get("video_file") or "")
    path = video_file if os.path.isabs(video_file) else os.path.join(ROOT, video_file)
    caption = str(payload.get("caption") or asset.get("caption") or "")
    title = str(payload.get("title") or asset.get("title") or "")
    is_aigc = is_ai_generated(asset)

    cfg = resolve_config(env)
    why = mode_error(cfg["mode"])
    if why:
        return {"ok": False, "skipped": why, "retryable": False, "via": "tiktok_inbox_draft",
                "error": "", "is_aigc": is_aigc}

    ledger = load_ledger()
    sha = sha256_file(path) if os.path.isfile(path) else ""
    guard = ledger_check(ledger, asset_id=asset_id, sha=sha, env=env, now_dt=now_dt)
    if not guard.get("ok"):
        return {"ok": False, "skipped": guard.get("why") or "가드 차단",
                "retryable": bool(guard.get("retryable")), "duplicate": bool(guard.get("duplicate")),
                "via": "tiktok_inbox_draft", "error": "", "is_aigc": is_aigc}

    res = upload_inbox_draft(path, caption=caption, is_aigc=is_aigc, cfg=cfg, env=env,
                             sleep_fn=sleep_fn, now_dt=now_dt)
    entry = {
        "at": _iso(now_dt), "asset_id": asset_id, "title": title[:120], "sha256": sha,
        "video_file": video_file, "mode": "inbox_draft", "sandbox": bool(cfg["sandbox"]),
        "ok": bool(res.get("ok")), "status": res.get("status") or "", "publish_id": res.get("publish_id") or "",
        "fail_reason": res.get("fail_reason") or "", "error": res.get("error") or "",
        "skipped": res.get("skipped") or "", "is_aigc": bool(is_aigc),
        "synthetic_media_flag": res.get("synthetic_media_flag") or "",
        "ai_label_note": (res.get("ai_label") or {}).get("note") or "",
        "caption": res.get("caption") or "",
        "chunks": (res.get("chunks") or {}).get("total_chunk_count"),
        "refresh_http": (res.get("refresh") or {}).get("http_status"),
        "refresh_persisted": bool((res.get("persist") or {}).get("ok")),
        "warnings": res.get("warnings") or [],
    }
    if record:
        record_entry(ledger, entry)

    if res.get("ok"):
        out = dict(res)
        out.update({"entry": entry, "url": "", "note": res.get("note") or
                    (res.get("ai_label") or {}).get("note") or "TikTok 앱 수신함에서 초안을 열어 1초 게시하세요."})
        return out
    return {"ok": False, "skipped": res.get("skipped") or "", "error": res.get("error") or "",
            "retryable": bool(res.get("retryable")), "via": "tiktok_inbox_draft", "step": res.get("step"),
            "publish_id": res.get("publish_id") or "", "status": res.get("status") or "",
            "is_aigc": bool(is_aigc), "caption": res.get("caption") or "",
            "entry": entry, "warnings": res.get("warnings") or []}


def enqueue_plan(env: dict | None = None, *, only_id: str = "", limit: int = 5,
                 now_dt: datetime | None = None) -> list[dict]:
    """data/sns-omnibus-queue.json 의 '대기' 자산 중 TikTok 이 아직 안 간 것의 계획."""
    q = load_json(QUEUE_PATH, {}) or {}
    ledger = load_ledger()
    out: list[dict] = []
    for it in (q.get("items") or []):
        if it.get("status") != "대기":
            continue
        if only_id and str(it.get("id") or "") != only_id:
            continue
        if "tiktok" in (it.get("done") or {}):
            continue
        if str(it.get("aspect") or "9:16") != "9:16":
            continue
        out.append(plan_asset(it, None, env=env, now_dt=now_dt, ledger=ledger))
        if len(out) >= limit:
            break
    return out


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────
def _live_allowed_local(env: dict | None = None) -> tuple[bool, str]:
    env = os.environ if env is None else env
    if str(env.get("GITHUB_ACTIONS") or "") == "true":
        return True, "GitHub Actions"
    if str(env.get("NH_TIKTOK_ALLOW_LOCAL") or "") == "1":
        return True, "로컬 예외(NH_TIKTOK_ALLOW_LOCAL=1)"
    return False, "러너 밖 — 실제 업로드 안 함(--dry-run 으로 확인)"


def _status_text(env: dict | None = None, now_dt: datetime | None = None) -> str:
    env = os.environ if env is None else env
    led = load_ledger()
    day = (now_dt or now()).strftime("%Y-%m-%d")
    used = ledger_day_count(led, day)
    cap = daily_cap(env)
    cfg = config_summary(env)
    lines = [
        f"[틱톡 초안] {_iso(now_dt)} · 모드 {cfg['mode']} (허용 {cfg['mode_ok']}) · "
        f"sandbox {cfg['sandbox']} · 오늘 {used}/{cap}편",
        f"  자격: client_key {cfg['has_client_key']} · client_secret {cfg['has_client_secret']} · "
        f"refresh_token {cfg['has_refresh_token']} · access_token {cfg['has_access_token']}",
        f"  Inbox Draft API 의 is_aigc 필드 지원: {cfg['inbox_draft_api_supports_is_aigc']} "
        "(요청 본문 source_info 뿐 — AI 표시는 캡션+앱 라벨 ON 안내)",
        f"  장부: {len(led.get('items') or [])}건 · 마지막 {led.get('updated_at') or '-'}",
    ]
    for it in (led.get("items") or [])[-5:]:
        lines.append(f"  · {it.get('at')} {'✅' if it.get('ok') else '⏭'} {it.get('asset_id')} "
                     f"[{it.get('status') or it.get('skipped') or it.get('error')}] "
                     f"is_aigc={it.get('is_aigc')} publish_id={it.get('publish_id') or '-'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="TikTok 공식 Inbox Draft(video.upload) 초안 전송 어댑터")
    ap.add_argument("--status", action="store_true", help="자격·모드·오늘 사용량(토큰 값 0건)")
    ap.add_argument("--dry-run", action="store_true", help="계획만(네트워크 0회)")
    ap.add_argument("--live", action="store_true", help="실제 초안 전송(Actions 또는 NH_TIKTOK_ALLOW_LOCAL=1)")
    ap.add_argument("--refresh-only", action="store_true", help="토큰 갱신(+회전 저장)만 확인")
    ap.add_argument("--asset", default="", help="data/sns-omnibus-queue.json 자산 ID")
    ap.add_argument("--video", default="", help="영상 경로(단독 시험)")
    ap.add_argument("--title", default="", help="제목(단독 시험)")
    ap.add_argument("--caption", default="", help="캡션(단독 시험)")
    ap.add_argument("--asset-id", default="", help="장부 자산 ID(단독 시험)")
    ap.add_argument("--is-aigc", default="", help="1/0 — AI 생성물 여부(단독 시험)")
    ap.add_argument("--json", action="store_true", help="결과 JSON 출력(토큰 값 없음)")
    a = ap.parse_args(argv)

    if a.status:
        print(_status_text())
        return 0

    if a.refresh_only:
        cfg = resolve_config()
        rr = refresh_and_persist(cfg, env=os.environ)
        pub = {"ok": rr.get("ok"), "refresh": rr.get("refresh"), "persist": rr.get("persist")}
        if rr.get("rotate_persist_warning"):
            pub["rotate_persist_warning"] = rr["rotate_persist_warning"]
        if rr.get("token_out_file"):
            pub["token_out_file"] = rr["token_out_file"]
        print(json.dumps(pub, ensure_ascii=False))
        return 0 if rr.get("ok") else 1

    # 단독 시험: --video 가 있으면 그 파일로
    if a.video:
        asset = {"id": a.asset_id or "manual:" + os.path.basename(a.video), "title": a.title or "",
                 "caption": a.caption or a.title or "", "video_file": a.video,
                 "is_aigc": _as_bool(a.is_aigc) if a.is_aigc != "" else None}
        if asset["is_aigc"] is None:
            asset.pop("is_aigc")
        payload = {"asset_id": asset["id"], "title": a.title, "caption": a.caption or a.title or "",
                   "video_file": a.video}
        asset["video_file"] = a.video
    elif a.asset:
        q = load_json(QUEUE_PATH, {}) or {}
        asset = next((x for x in (q.get("items") or []) if str(x.get("id")) == a.asset), None)
        if not asset:
            print(f"[틱톡 초안] 자산 없음: {a.asset}")
            return 2
        payload = None
    else:
        plans = enqueue_plan(limit=5)
        print(json.dumps(plans, ensure_ascii=False, indent=1))
        return 0

    if a.live:
        allowed, why = _live_allowed_local()
        if not allowed:
            print(f"[틱톡 초안] {why}")
            res = plan_asset(asset, payload)
            print(json.dumps(res, ensure_ascii=False, indent=1))
            return 0
        res = upload_asset_draft(asset, payload)
        safe = {k: v for k, v in res.items() if k not in ("_access_token", "_refresh_token")}
        print(json.dumps(safe, ensure_ascii=False, indent=1))
        return 0 if res.get("ok") else 1

    # 기본은 dry-run
    res = plan_asset(asset, payload)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
