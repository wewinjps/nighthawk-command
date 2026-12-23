#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡 꿀템 01~18번 9:16 릴스 — 번호 순서 자동 업로드 (0원 공식 API · 채널별 안전 상한).

왜 필요한가 (2026-12-22 대표 지시 #58702)
  "해.무슨승인이야.이건 자동으로 해야지..아마존과 그외도 해야하고"
  → 완성·검수 통과한 쿠팡 릴스 01~18번을, 채널별 **하루 안전 상한** 안에서
    **번호 순서(01→18)** 로 공식 API 가 자동으로 올린다. 사람 승인 버튼은 없다.

무엇을 하나
  · 자동(공식 API): YouTube(Haebom Studio · 마음백과 · 해피트리Music) · Instagram(@hamster.711739) · Facebook(머니아카이브랩)
  · 자동이 아닌 채널(TikTok — Content Posting API 미감사)은 1클릭 게시 큐(outbox)에
    완성 캡션·영상 URL·게시 화면을 남긴다(자동 게시 아님을 정직하게 표시).
  · 안전장치: scripts/platform_rate_guard.py 의 채널별 하루 상한·최소 간격·중복 지문을
    check() 로 통과한 것만 올린다. 업로드가 **성공한 건만** record() 로 장부에 남긴다
    (실패를 성공으로 세지 않는다). data/social-upload-pause.json 이 있으면 아무 것도 올리지 않는다.
  · 모든 게시물에 ① 공정위 대가성 고지 ② AI 생성 미디어 표시 ③ "꿀팁노트 N번 검색" CTA 포함.

상태: data/sns-omnibus-coupang-reels.json — (채널 × 번호) 성공 기록. 같은 번호는 한 채널에 한 번만.
  (sns-omnibus.yml 기록 커밋 글롭 data/sns-omnibus-*.json 에 걸리도록 이름을 맞춘다 — 워크플로 파일은
   GitHub App 권한(workflows) 없이 못 바꾸므로 sns_omnibus.py 의 --live 회차 끝에서 이 모듈을 부른다.)

사용
    python3 scripts/coupang_reel_upload.py --status          # 채널별 진행 현황
    python3 scripts/coupang_reel_upload.py --dry-run         # 무엇을 어디로 올릴지만 확인(게시 없음)
    python3 scripts/coupang_reel_upload.py --live            # 실제 업로드(GitHub Actions 안에서만)
    python3 scripts/coupang_reel_upload.py --live --only instagram --max-channels 1
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
DATA = os.path.join(ROOT, "data")
PACK_PATH = os.path.join(DATA, "coupang-reel-pack.json")
STATE_PATH = os.path.join(DATA, "sns-omnibus-coupang-reels.json")
PAUSE_PATH = os.path.join(DATA, "social-upload-pause.json")
OUTBOX_PATH = os.path.join(DATA, "sns-omnibus-outbox.json")
REELS_DIR = os.path.join(ROOT, "reels", "coupang")
SITE = "https://wewinjps.github.io/nighthawk-command"
RAW = "https://raw.githubusercontent.com/wewinjps/nighthawk-command/main"
UA = "Mozilla/5.0 (X11; Linux x86_64) nighthawk-coupang-reels/1.0 (+https://wewinjps.github.io/nighthawk-command)"

# 채널별 설정 — enabled 는 data/sns-omnibus-coupang-reels.json 에서도 바꿀 수 있다(코드 수정 없이).
#   · youtube_maeum(마음백과=책) · youtube_happytree_music(해피트리Music=수면음악)은
#     채널 컨셉이 달라 기본값은 꺼 둔다(켜려면 enabled=true 한 줄).
CHANNELS: dict[str, dict] = {
    "youtube": {
        "enabled": True, "kind": "youtube", "guard_key": "youtube",
        "label": "YouTube (Haebom Studio)", "token_env": "YOUTUBE_REFRESH_TOKEN",
        "account": "wewinjps@gmail.com · @haebom.studio",
        "note": "기본 YouTube 목적지(생산성·재테크 TOP50 계열) — 하루 1편·240분 간격",
    },
    "instagram": {
        "enabled": True, "kind": "instagram", "guard_key": "instagram",
        "label": "Instagram 릴스 (@hamster.711739)",
        "account": "쿠팡 파트너스·제휴 상품 전용 부계정",
        "note": "계정 규칙: @hamster.711739 에만 쿠팡·제휴 릴스(개인 계정 손대지 않음) — 하루 3편·120분 간격",
    },
    "facebook": {
        "enabled": True, "kind": "facebook", "guard_key": "facebook",
        "label": "Facebook 페이지 (머니아카이브랩)",
        "account": "페이지 1507113559152434",
        "note": "하루 6편·120분 간격 — 마음백과 인용 카드가 매일 6/6 을 먼저 채워 상한에 걸리기 쉽다",
    },
    "youtube_maeum": {
        "enabled": False, "kind": "youtube", "guard_key": "youtube_maeum",
        "label": "YouTube (마음백과)", "token_env": "YOUTUBE_REFRESH_TOKEN_MAEUM",
        "account": "wewinjps1@gmail.com · @maeumbaekgwa",
        "note": "보류: 채널 컨셉 = 책·생활심리 숏폼 — 쿠팡 쇼핑 릴스와 성격이 달라 기본 꺼 둠",
    },
    "youtube_happytree_music": {
        "enabled": False, "kind": "youtube", "guard_key": "youtube_happytree_music",
        "label": "YouTube (해피트리Music)", "token_env": "YOUTUBE_REFRESH_TOKEN_HAPPYTREE",
        "account": "wewinjps100458@gmail.com · @해피트리music",
        "note": "보류: 채널 컨셉 = 수면·힐링 음악(구독 80) — 쿠팡 쇼핑 릴스와 성격이 달라 기본 꺼 둠",
    },
}
AUTO_KEYS = ("youtube", "instagram", "facebook", "youtube_maeum", "youtube_happytree_music")
RETRY_COOLDOWN_MIN = 120          # 실패한 채널은 2시간 뒤 다시 시도(헛호출 방지)


def now() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def load(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default if default is not None else {}


def save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _seed_state() -> dict:
    return {
        "schema": 1, "updated_at": "", "day": "",
        "rule": ("쿠팡 꿀템 01~18번 9:16 릴스 번호순 자동 업로드 — 채널별 하루 안전 상한"
                 "(platform_rate_guard.py) · 공정위 고지 · AI 생성 미디어 표시 · 꿀팁노트 N번 검색 CTA"),
        "channels": {}, "log": [],
    }


def load_state() -> dict:
    d = load(STATE_PATH, None)
    if not isinstance(d, dict) or not d.get("channels"):
        d = _seed_state()
    d.setdefault("channels", {})
    d.setdefault("log", [])
    for k in AUTO_KEYS:
        row = d["channels"].setdefault(k, {})
        row.setdefault("done", {})
        row.setdefault("enabled", CHANNELS[k]["enabled"])
    return d


# ─────────────────────────────────────────────────────────────────────────────
# 게시물 문안 — 팩의 실제 값만 사용(가격·할인율 임의 계산 금지)
# ─────────────────────────────────────────────────────────────────────────────
def _price_line(v: dict) -> str:
    return (f"{v.get('unit', '')} · {v.get('discount_pct', 0)}% 할인 확인가 "
            f"{int(v.get('price') or 0):,}원 (정가 {int(v.get('original_price') or 0):,}원) · "
            f"가격 확인 {v.get('checked_at') or '2026-12-22'} · 쿠팡 화면 기준")


def _points(v: dict) -> list[str]:
    return [str(p) for p in (v.get("points") or [])]


def _tags(v: dict) -> list[str]:
    return [str(t).lstrip("#") for t in (v.get("hashtags") or []) if str(t).strip()]


def _clean_hook(v: dict) -> str:
    """사람이 누르는 후킹 1줄 — 팩의 hook_1s 를 쓰고, 옛 0뷰 도배 토큰이 섞여 있으면 걷어낸다."""
    h = str(v.get("hook_1s") or "").strip()
    h = re.sub(r"\(AI활용\)|👆\s*<?\d+번>?\s*검색\s*👆|#Shorts|\[광고\]|AI 생성 미디어 포함", " ", h)
    h = re.sub(r"\s+", " ", h).strip(" -·—")
    if not h:
        h = f"{v.get('title', '')} {v.get('unit', '')} 이 가격?".strip()
    return h


TITLE_BODY_MIN = 25            # 훅 본문 목표 길이(자) — 너무 짧으면 상품명을 붙인다
TITLE_BODY_MAX = 45            # 훅 본문 상한(자) — 넘으면 단어 경계에서 자른다
TITLE_SUFFIX = "[광고] #Shorts"


def build_youtube_title(v: dict) -> str:
    """사람이 누르는 제목 — 호기심/혜택/비교/단가 충격 1줄 훅(25~45자) + 끝 [광고] #Shorts.

    2026-12-24 대표 승인으로 폐기한 0뷰 패턴:
      `(AI활용) 👆5번 검색👆 상품명 100g당 X원 [광고] #Shorts`
    제목 앞을 망가뜨리던 `(AI활용) 👆N번 검색👆` 도배만 걷어내고, 법적 표시(공정위 대가성 고지·
    AI 생성 미디어 포함·번호 허브 검색 안내)는 설명란·고정 댓글·API 플래그(containsSyntheticMedia)로 100% 유지한다.
    """
    hook = _clean_hook(v)
    name_full = str(v.get("title") or "").strip()
    unit = str(v.get("unit") or "").strip()

    def _nk(x: str) -> str:
        return re.sub(r"[\s,]", "", str(x or "")).lower()

    hook_n = _nk(hook)

    def compose(name: str = "") -> str:
        # 훅에 이미 단가가 들어 있으면 같은 숫자를 두 번 쓰지 않는다(예: "1정당 37원? … 1정당 37원" X)
        parts = [hook]
        if name:
            parts.append(name)
        if unit and _nk(unit) not in hook_n and _nk(unit) not in _nk(name):
            parts.append(unit)
        return " ".join(x for x in parts if x).strip()

    body = compose("")
    if len(body) < TITLE_BODY_MIN and name_full:
        # 훅만으로 짧으면 상품명을 앞에서부터 붙인다 — 45자를 넘지 않게 단어 경계에서 멈춘다.
        name = ""
        for w in name_full.split():
            cand = (name + " " + w).strip()
            if len(compose(cand)) > TITLE_BODY_MAX and name:
                break
            name = cand
        body = compose(name)
    body = body[:TITLE_BODY_MAX].rstrip(" ,-·—")
    return f"{body} {TITLE_SUFFIX}".strip()[:95]


def build_youtube(v: dict) -> dict:
    no = int(v["no"])
    # YouTube 는 제목·설명 모두 "<" ">" 를 금지한다(HTTP 400 invalid video title/description) — 꺾쇠 없이 쓴다.
    hook = _clean_hook(v)
    title = build_youtube_title(v)
    desc = "\n".join([
        f"{hook} {v['title']} {v.get('unit', '')} [광고] AI 생성 미디어 포함".strip(), "",
        f"👆{no}번 검색👆 설명란 링크에서 번호를 검색하면 이 상품이 바로 열려요.",
        f"🔗 꿀팁노트 번호 허브: {v['hub_deeplink']}", "",
        "\n".join(f"· {p}" for p in _points(v)),
        f"· 가격 확인 {v.get('checked_at') or '2026-12-22'} · 쿠팡 화면 기준 (가격·구성은 달라질 수 있어요)", "",
        v["disclosure"], "",
        "AI 생성 미디어 포함 — 이 영상은 AI로 만든 미디어를 포함합니다.",
        " ".join(v.get("hashtags") or []) + " #Shorts",
    ])
    comment = "\n".join([
        f"👆<{no}번>검색👆 프로필 링크에서 바로 확인!",
        f"🔗 {v['hub_deeplink']}",
        v["disclosure"],
    ])
    return {"title": title, "text": desc, "comment": comment,
            "tags": _tags(v) + ["Shorts"]}


def build_instagram(v: dict) -> dict:
    no = int(v["no"])
    hook = _clean_hook(v)
    head = f"{hook} {v['title']} {v.get('unit', '')} [광고] AI 생성 미디어 포함".strip()
    tags = list(v.get("hashtags") or [])[:7] + ["#꿀팁노트", "#릴스", "#쇼핑꿀템", "#AI생성", "#광고"]
    cap = "\n".join([
        head, "",
        f"👆<{no}번>검색👆 프로필 링크에서 바로 확인!",
        f"🔗 꿀팁노트 번호 허브 → {v['hub_deeplink']}",
        f"· {_price_line(v)}", "",
        v["disclosure"], "",
        " ".join(dict.fromkeys(tags)),
    ])
    comment = ("👆<{n}번>검색👆 프로필 링크에서 {n}번 검색 → {u}\n{d}".format(
        n=no, u=v["hub_deeplink"], d=v["disclosure"]))
    return {"title": "", "text": cap, "comment": comment}


def build_facebook(v: dict) -> dict:
    no = int(v["no"])
    hook = _clean_hook(v)
    head = f"{hook} {v['title']} {v.get('unit', '')} [광고] AI 생성 미디어 포함".strip()
    msg = "\n".join([
        head, "",
        f"👆<{no}번>검색👆 꿀팁노트 번호 허브에서 {no}번을 검색하세요 → {v['hub_deeplink']}",
        f"· {_price_line(v)}", "",
        v["disclosure"],
    ])
    return {"title": "", "text": msg, "comment": f"🔗 {v['hub_deeplink']}\n{v['disclosure']}"}


def build_tiktok(v: dict) -> str:
    no = int(v["no"])
    return "\n".join([
        v["caption"],
        v.get("cta") or f"👆<{no}번>검색👆 프로필 링크에서 바로 확인!",
        f"🔗 {v['hub_deeplink']}",
        v["disclosure"],
    ])


BUILDERS = {"youtube": build_youtube, "instagram": build_instagram, "facebook": build_facebook}


# ─────────────────────────────────────────────────────────────────────────────
# 공개 URL 확인 (인스타 릴스는 Meta 가 가져갈 수 있는 공개 URL 이 필요)
# ─────────────────────────────────────────────────────────────────────────────
def _url_ok(url: str, timeout: int = 15) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=0-1023"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return int(r.status) in (200, 206)
    except Exception:                                     # noqa: BLE001
        return False


def video_rel(v: dict) -> str:
    """팩의 no → reels/coupang/<파일>. 파일은 번호 접두사로 찾는다."""
    if not os.path.isdir(REELS_DIR):
        return ""
    pre = f"{int(v['no']):02d}-"
    for n in sorted(os.listdir(REELS_DIR)):
        if n.startswith(pre) and n.endswith(".mp4"):
            return f"reels/coupang/{n}"
    return ""


def pick_public_url(rel: str) -> tuple[str, str]:
    """(공개 URL, 근거) — Pages 가 먼저, 아직 반영 전이면 raw(즉시 열림)."""
    if not rel:
        return "", ""
    pages = f"{SITE}/{rel}"
    if _url_ok(pages):
        return pages, "pages"
    raw = f"{RAW}/{rel}"
    if _url_ok(raw):
        return raw, "raw"
    return "", "unreachable"


# ─────────────────────────────────────────────────────────────────────────────
# 1클릭 게시 큐(outbox) — 자동 게시가 안 되는 TikTok
# ─────────────────────────────────────────────────────────────────────────────
def ensure_tiktok_outbox(v: dict, verbose: bool = False) -> dict:
    ob = load(OUTBOX_PATH, {})
    if not isinstance(ob, dict) or not isinstance(ob.get("items"), list):
        ob = {"schema": 1, "items": [], "updated_at": ""}
    oid = f"coupang-reel:{int(v['no']):02d}:tiktok"
    for it in ob["items"]:
        if it.get("id") == oid:
            return {"ok": True, "duplicate": True, "id": oid}
    rel = video_rel(v)
    vid_url = f"{SITE}/{rel}" if rel else ""
    entry = {
        "id": oid, "created_at": _iso(), "status": "승인대기",
        "channel": "tiktok", "label": "TikTok(9:16) · @dangahunter_kr",
        "asset_id": f"coupang-reel:{int(v['no']):02d}",
        "title": f"[쿠팡 꿀템 {int(v['no']):02d}번] {v['title']}",
        "copy_text": build_tiktok(v),
        "hashtags": list(v.get("hashtags") or []),
        "video_url": vid_url, "origin_url": v.get("hub_deeplink") or "",
        "post_url": "https://www.tiktok.com/tiktokstudio/upload",
        "how": ("틱톡 앱 또는 tiktok.com 업로드 → 영상 선택 → 캡션 붙여넣기 → "
                "「AI 생성 콘텐츠」 라벨 ON → 프로필 링크(꿀팁노트 허브) 확인 → 게시. "
                "(TikTok Content Posting API 는 앱 감사(audit) 통과 전까지 자동 게시 불가)"),
        "reason_not_auto": "TikTok Content Posting API 미감사·토큰 없음 — 대표님 1클릭 게시",
    }
    ob["items"].append(entry)
    ob["items"] = ob["items"][-300:]
    ob["updated_at"] = _iso()
    save(OUTBOX_PATH, ob)
    return {"ok": True, "duplicate": False, "id": oid}


# ─────────────────────────────────────────────────────────────────────────────
# 안전 게이트 · 업로드
# ─────────────────────────────────────────────────────────────────────────────
def _guard(key: str, payload: dict, v: dict) -> dict:
    import platform_rate_guard as G
    return G.check(key, title=payload.get("title") or "", text=payload.get("text") or "",
                   source=f"coupang-reel:{int(v['no']):02d}", url=v.get("hub_deeplink") or "",
                   category="coupang", media="video", lane="coupang_reel")


def _dispatch(channel: str, cfg: dict, v: dict, payload: dict) -> dict:
    import social_publish as SP
    if cfg["kind"] == "youtube":
        rel = video_rel(v)
        path = os.path.join(ROOT, rel) if rel else ""
        if not rel or not os.path.exists(path):
            return {"ok": False, "error": f"영상 파일 없음 — {rel or 'reels/coupang/' + str(int(v['no'])).zfill(2) + '-*.mp4'}"}
        r = SP.youtube_upload(
            path, payload["title"], payload["text"], privacy="public",
            tags=payload.get("tags") or [], token_env=cfg.get("token_env") or "YOUTUBE_REFRESH_TOKEN",
            default_language="ko-KR", default_audio_language="ko-KR",
            comment=payload.get("comment") or "", contains_synthetic_media=True)
        if not r.get("ok"):
            return {"ok": False, "error": r.get("error") or r.get("skipped") or "유튜브 업로드 실패"}
        return {"ok": True, "url": r.get("url"), "video_id": r.get("video_id"), "via": "youtube",
                "synthetic_media_flag": r.get("synthetic_media_flag") or "",
                "contains_synthetic_media": r.get("contains_synthetic_media"),
                "comment": r.get("comment") or {}}
    if cfg["kind"] == "instagram":
        rel = video_rel(v)
        url, basis = pick_public_url(rel)
        if not url:
            return {"ok": False, "skipped": f"공개 영상 URL 미확인(pages·raw 모두 안 열림) — {rel}",
                    "error": f"공개 영상 URL 미확인 — {rel}"}
        r = SP.instagram_publish_reel(url, payload["text"], comment=payload.get("comment") or "")
        if not r.get("ok"):
            return {"ok": False, "error": r.get("error") or r.get("skipped") or "릴스 게시 실패"}
        return {"ok": True, "url": r.get("permalink") or f"https://www.instagram.com/{r.get('media_id', '')}",
                "media_id": r.get("media_id"), "via": "reels", "video_url": url, "video_url_basis": basis,
                "comment": r.get("comment") or {}}
    if cfg["kind"] == "facebook":
        r = SP.facebook_publish(payload["text"], link=v.get("hub_deeplink") or "",
                                comment=payload.get("comment") or "")
        if not r.get("ok"):
            return {"ok": False, "error": r.get("error") or r.get("skipped") or "페이스북 게시 실패"}
        return {"ok": True, "url": r.get("url"), "post_id": r.get("post_id"), "via": "facebook",
                "comment": r.get("comment") or {}}
    return {"ok": False, "error": f"{channel} 자동 어댑터 없음"}


def _live_allowed(live: bool) -> tuple[bool, str]:
    if not live:
        return False, "시험(dry-run)"
    if os.environ.get("GITHUB_ACTIONS") == "true":
        return True, "GitHub Actions"
    if os.environ.get("NH_SOCIAL_ALLOW_LOCAL") == "1":
        return True, "로컬 예외(NH_SOCIAL_ALLOW_LOCAL=1)"
    return False, "러너 밖 — 실제 게시 안 함(확인은 --dry-run)"


def next_number(state: dict, channel: str, pack: list[dict]) -> int | None:
    done = (state["channels"].get(channel) or {}).get("done") or {}
    for v in pack:
        rec = done.get(str(int(v["no"])))
        if rec and rec.get("ok"):
            continue
        return int(v["no"])
    return None


def _recent_failure(state: dict, channel: str) -> dict | None:
    done = (state["channels"].get(channel) or {}).get("done") or {}
    best = None
    for rec in done.values():
        if rec.get("ok"):
            continue
        try:
            at = datetime.fromisoformat(str(rec.get("failed_at") or rec.get("at") or ""))
        except Exception:                                 # noqa: BLE001
            continue
        if best is None or at > best[0]:
            best = (at, rec)
    if best and (now() - best[0]) < timedelta(minutes=RETRY_COOLDOWN_MIN):
        return best[1]
    return None


def tick(live: bool = False, only: tuple[str, ...] | None = None, max_channels: int = 5,
         max_per_channel: int = 1) -> dict:
    pack_doc = load(PACK_PATH, {}) or {}
    pack = sorted(pack_doc.get("videos") or [], key=lambda x: int(x["no"]))
    state = load_state()
    state["day"] = now().strftime("%Y-%m-%d")
    out = {"ok": True, "at": _iso(), "live": False, "sent": [], "skipped": [], "preview": [],
           "queued": [], "assets": len(pack)}
    allowed, why_live = _live_allowed(live)
    out["live"] = allowed
    out["live_reason"] = why_live
    if live and os.path.exists(PAUSE_PATH):
        why = (load(PAUSE_PATH, {}) or {}).get("note") or "업로드 일시중지(data/social-upload-pause.json)"
        out["ok"] = False
        out["skipped"].append({"channel": "all", "why": why})
        return out

    channels = [k for k in AUTO_KEYS if (not only or k in only)]
    tried = 0
    for ch in channels:
        if tried >= max(1, int(max_channels)):
            break
        cfg = dict(CHANNELS[ch])
        st_row = state["channels"].setdefault(ch, {})
        st_row.setdefault("done", {})
        enabled = st_row.get("enabled", cfg["enabled"])
        if not enabled:
            out["skipped"].append({"channel": ch, "why": "비활성(enabled=false) — " + cfg.get("note", "")})
            continue
        no = next_number(state, ch, pack)
        if no is None:
            out["skipped"].append({"channel": ch, "why": "18편 모두 완료"})
            continue
        recent_fail = _recent_failure(state, ch)
        if recent_fail:
            out["skipped"].append({"channel": ch, "no": no,
                                   "why": f"최근 실패 재시도 대기({RETRY_COOLDOWN_MIN}분) — "
                                          f"{str(recent_fail.get('error') or '')[:120]}"})
            continue
        v = next(x for x in pack if int(x["no"]) == no)
        payload = BUILDERS[cfg["kind"]](v)
        g = _guard(cfg["guard_key"], payload, v)
        if not g.get("ok"):
            out["skipped"].append({"channel": ch, "no": no, "why": g.get("reason") or "가드 차단",
                                   "used": g.get("used"), "cap": g.get("cap"), "remain": g.get("remain")})
            continue
        if not allowed:
            out["preview"].append({"channel": ch, "no": no, "mode": "auto", "title": payload.get("title"),
                                   "text": payload["text"][:300], "guard_remain": g.get("remain")})
            continue
        tried += 1
        for _ in range(max(1, int(max_per_channel))):
            try:
                res = _dispatch(ch, cfg, v, payload)
            except Exception as exc:                      # noqa: BLE001 - 한 채널 실패가 다음 채널을 막지 않는다
                res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:240]}
            rec = {"at": _iso(), "no": no, "ok": bool(res.get("ok")),
                   "url": res.get("url") or "", "video_id": res.get("video_id") or "",
                   "media_id": res.get("media_id") or "", "post_id": res.get("post_id") or "",
                   "via": res.get("via") or "", "error": res.get("error") or res.get("skipped") or "",
                   "title": payload.get("title") or f"[쿠팡 꿀템 {no:02d}번] {v['title']}",
                   "synthetic_media_flag": res.get("synthetic_media_flag") or "",
                   "contains_synthetic_media": res.get("contains_synthetic_media"),
                   "video_url": res.get("video_url") or "", "comment": res.get("comment") or {}}
            if rec["ok"]:
                st_row["done"][str(no)] = rec
                state["log"] = (state.get("log") or []) + [{"at": rec["at"], "channel": ch, "no": no,
                                                             "ok": True, "url": rec["url"]}]
                try:
                    import platform_rate_guard as G
                    G.record(cfg["guard_key"], f"coupang-reel:{no:02d}", rec["title"], payload["text"],
                             url=rec["url"], source="coupang-reels", lane="coupang_reel")
                except Exception:                          # noqa: BLE001
                    pass
                out["sent"].append({"channel": ch, "no": no, **rec})
            else:
                rec["failed_at"] = rec["at"]
                st_row["done"][str(no)] = rec       # 성공 아님(ok=False) — 다음 회차에 같은 번호 재시도
                state["log"] = (state.get("log") or []) + [{"at": rec["at"], "channel": ch, "no": no,
                                                             "ok": False, "error": rec["error"][:160]}]
                out["skipped"].append({"channel": ch, "no": no, "why": rec["error"][:200]})
                break
            no2 = next_number(state, ch, pack)
            if no2 is None:
                break
            v = next(x for x in pack if int(x["no"]) == no2)
            payload = BUILDERS[cfg["kind"]](v)
            g = _guard(cfg["guard_key"], payload, v)
            if not g.get("ok"):
                out["skipped"].append({"channel": ch, "no": no2, "why": g.get("reason") or "가드 차단"})
                break

    # 업로드 직후에는 영상 공개 반영 전이라 첫 댓글이 404 일 수 있다 → 다음 회차에 같은 영상의 첫 댓글을 다시 단다.
    if allowed:
        for ch in AUTO_KEYS:
            cfg = CHANNELS[ch]
            if cfg["kind"] != "youtube":
                continue
            done = state["channels"].get(ch, {}).get("done") or {}
            for k, rec in list(done.items()):
                if not rec.get("ok"):
                    continue
                cm = rec.get("comment") or {}
                if cm.get("ok") or int(rec.get("comment_tries") or 0) >= 3:
                    continue
                v = next((x for x in pack if int(x["no"]) == int(k)), None)
                if not v or not rec.get("video_id"):
                    continue
                try:
                    import social_publish as SP
                    r = SP.youtube_comment(rec["video_id"], BUILDERS["youtube"](v)["comment"],
                                           cfg.get("token_env") or "YOUTUBE_REFRESH_TOKEN")
                except Exception as exc:                   # noqa: BLE001
                    r = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
                rec["comment_tries"] = int(rec.get("comment_tries") or 0) + 1
                rec["comment"] = r
                if r.get("ok"):
                    out.setdefault("comments", []).append({"channel": ch, "no": int(k), "ok": True,
                                                            "video_id": rec["video_id"]})
                else:
                    out.setdefault("comments", []).append({"channel": ch, "no": int(k), "ok": False,
                                                            "error": str(r.get("error") or "")[:160]})

    # TikTok — 자동 API 없음 → 1클릭 게시 큐(outbox)로 완성 문안·영상 URL 을 남긴다.
    if allowed and (only is None or "tiktok" in only):
        for v in pack:
            r = ensure_tiktok_outbox(v)
            if r.get("ok") and not r.get("duplicate"):
                out["queued"].append({"channel": "tiktok", "no": int(v["no"]), "outbox_id": r["id"]})

    if allowed:
        state["updated_at"] = _iso()
        state["log"] = (state.get("log") or [])[-200:]
        save(STATE_PATH, state)
        try:
            import sns_omnibus as SO
            SO.render_board()
        except Exception:                                  # noqa: BLE001
            pass
    return out


def status_doc() -> dict:
    pack_doc = load(PACK_PATH, {}) or {}
    pack = sorted(pack_doc.get("videos") or [], key=lambda x: int(x["no"]))
    state = load_state()
    rows = {}
    for ch in AUTO_KEYS:
        cfg = CHANNELS[ch]
        st_row = state["channels"].get(ch) or {}
        done = st_row.get("done") or {}
        ok_nos = sorted(int(k) for k, r in done.items() if r.get("ok"))
        rows[ch] = {"label": cfg["label"], "enabled": bool(st_row.get("enabled", cfg["enabled"])),
                    "guard_key": cfg["guard_key"], "done": ok_nos, "count": len(ok_nos),
                    "next": next_number(state, ch, pack), "note": cfg.get("note", "")}
    return {"updated_at": state.get("updated_at") or "", "day": state.get("day") or "",
            "total_videos": len(pack), "channels": rows}


def main() -> int:
    ap = argparse.ArgumentParser(description="쿠팡 꿀템 01~18번 릴스 번호순 자동 업로드")
    ap.add_argument("--status", action="store_true", help="채널별 진행 현황")
    ap.add_argument("--dry-run", action="store_true", help="게시 없이 계획만")
    ap.add_argument("--live", action="store_true", help="실제 업로드 (GitHub Actions 안에서만)")
    ap.add_argument("--only", default="", help="채널 제한(쉼표): youtube,instagram,facebook,tiktok")
    ap.add_argument("--max-channels", type=int, default=5, help="이번 실행에서 시도할 채널 수")
    ap.add_argument("--max-per-channel", type=int, default=1, help="채널당 이번 실행 최대 업로드 수")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    a = ap.parse_args()

    if a.status:
        doc = status_doc()
        print(f"[쿠팡릴스] {doc['updated_at']} · 영상 {doc['total_videos']}편")
        for k, r in doc["channels"].items():
            mark = "✅" if r["enabled"] else "⏸"
            print(f"  {mark} {k:26} {r['count']:2}/{doc['total_videos']} 완료 · 다음 {r['next']} · {r['label']}")
        if a.summary:
            with open(a.summary, "a", encoding="utf-8") as f:
                f.write("\n## 🎬 쿠팡 꿀템 01~18번 자동 업로드 현황\n\n| 채널 | 사용 | 완료 | 다음 번호 |\n|---|---|---|---|\n")
                for k, r in doc["channels"].items():
                    f.write(f"| {r['label']} | {'ON' if r['enabled'] else 'OFF'} | {r['count']}/{doc['total_videos']} | {r['next']} |\n")
        return 0

    only = tuple(x.strip() for x in a.only.split(",") if x.strip()) or None
    res = tick(live=bool(a.live) and not a.dry_run, only=only, max_channels=a.max_channels,
               max_per_channel=a.max_per_channel)
    print(f"[쿠팡릴스] {'실제 업로드' if res['live'] else '시험'} ({res.get('live_reason','')}) · "
          f"성공 {len(res['sent'])} · 건너뜀 {len(res['skipped'])} · 미리보기 {len(res['preview'])} · "
          f"틱톡 큐 {len(res['queued'])}")
    for s in res["sent"]:
        print(f"  ✅ {s['channel']} #{s['no']:02d} {s['url']}")
    for s in res["skipped"][:12]:
        print(f"  ⏭ {s.get('channel')} #{s.get('no','-')} — {str(s.get('why'))[:160]}")
    for p in res["preview"][:8]:
        print(f"  · {p['channel']} #{p['no']:02d} → {str(p.get('title') or p.get('text',''))[:110]}")
    if a.summary:
        with open(a.summary, "a", encoding="utf-8") as f:
            f.write(f"\n### 쿠팡 꿀템 릴스 업로드 ({_iso()})\n\n- 성공 {len(res['sent'])}건 · 건너뜀 {len(res['skipped'])}건\n")
            for s in res["sent"]:
                f.write(f"- ✅ {s['channel']} #{s['no']:02d} {s['url']}\n")
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
