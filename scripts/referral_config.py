#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""피클 친구추천 코드·링크 — 단일 진실 원천(Single Source of Truth) + 0원 홍보 자동 생성/리셋.

왜 이 파일이 따로 있나
  대표 지시(2026-12-12 #31839): "피클 홍보 영상·커뮤니티 팩을 본인 친구추천 링크로 가입 가능하게 하고,
  나중에 추천 코드가 바뀌면 전체가 자동으로 리셋·갱신되게".
  → 코드와 URL 을 코드 안에 하드코딩하지 않는다. data/referral-config.json 한 곳만 고치면
    나이트호크의 모든 홍보물(생산 카드 · 발행 대기열 · 대시보드 · deals.html 배너)이 같은 값을 쓴다.

구성
  data/referral-config.json   ← 진실 원천 {code, url, version, updated_at, source}
  data/pickle-promo-state.json ← 마지막으로 홍보물을 만든 code/version (리셋 판단 기준)
  data/pickle-promo-archive.json ← 구코드로 만든 홍보물 폐기 기록(추적용, 최대 200건)

명령
  python3 scripts/referral_config.py                    # 현재 설정·리셋 상태 요약
  python3 scripts/referral_config.py --set 3VKG6LFQJ482  # 코드 저장(version+1 → 전체 리셋)
  python3 scripts/referral_config.py --set https://pickle.com/i/XXXX  # URL 로 저장(코드 자동 추출)
  python3 scripts/referral_config.py --reset            # 코드는 그대로 두고 홍보물만 새로 리셋
  python3 scripts/referral_config.py --sync             # 회차마다 호출 — 바뀐 게 있으면 자동 리셋
  python3 scripts/referral_config.py --promo 7          # 이번 회차 홍보 카드(JSON) 미리보기
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
CONFIG = os.path.join(DATA, "referral-config.json")
STATE = os.path.join(DATA, "pickle-promo-state.json")
ARCHIVE = os.path.join(DATA, "pickle-promo-archive.json")
PENDING = os.path.join(DATA, "pending-publish.json")

KST = timezone(timedelta(hours=9))
DEFAULT_CODE = "3VKG6LFQJ482"
DEFAULT_URL = f"https://pickle.com/i/{DEFAULT_CODE}"
BASE = "https://pickle.com/i/"
APP = "https://pickle.com"
PROMO_TAG = "pickle-promo"
PROMO_TRACK = "🥒 피클 홍보"


def now_kst() -> datetime:
    return datetime.now(KST)


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def _save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def normalize(value: str) -> tuple[str, str]:
    """사용자가 코드만 넣어도, 전체 URL 을 넣어도 (code, url) 로 정규화한다."""
    raw = str(value or "").strip()
    if not raw:
        raise SystemExit("빈 값입니다. 추천 코드 또는 초대 URL 을 넣어 주세요.")
    m = re.search(r"pickle\.com/i/([A-Za-z0-9_-]+)", raw)
    code = m.group(1) if m else re.sub(r"\s+", "", raw)
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,40}", code):
        raise SystemExit(f"형식이 맞지 않습니다: {raw!r} — 코드(영문·숫자) 또는 https://pickle.com/i/... URL")
    return code, BASE + code


def load_config() -> dict:
    """진실 원천을 읽는다. 파일이 없거나 깨졌으면 기본값으로 복구한다(자동화가 멈추지 않게)."""
    cfg = _load(CONFIG, {})
    if not isinstance(cfg, dict) or not cfg.get("code"):
        cfg = {
            "schema": 1,
            "code": DEFAULT_CODE,
            "url": DEFAULT_URL,
            "version": 1,
            "updated_at": now_kst().isoformat(timespec="seconds"),
            "source": "default",
            "note": "피클 앱에서 새 초대 링크를 받으면 이 파일의 code·url 만 고치면 전체 홍보물이 리셋됩니다.",
        }
        _save(CONFIG, cfg)
    code = str(cfg.get("code") or DEFAULT_CODE).strip()
    url = str(cfg.get("url") or "").strip() or (BASE + code)
    if "pickle.com/i/" not in url:
        url = BASE + code
    cfg["code"] = code
    cfg["url"] = url
    try:
        cfg["version"] = max(1, int(cfg.get("version") or 1))
    except Exception:                                     # noqa: BLE001
        cfg["version"] = 1
    cfg.setdefault("updated_at", now_kst().isoformat(timespec="seconds"))
    return cfg


def save_config(value: str | None = None, code: str | None = None, url: str | None = None,
                bump: bool = True, source: str = "dashboard") -> tuple[dict, dict]:
    """새 코드를 저장한다. version 을 올려 '전체 리셋' 신호를 만든다."""
    old = load_config()
    if value:
        code, url = normalize(value)
    new_code = (code or old["code"]).strip()
    new_url = (url or BASE + new_code).strip()
    if not new_url.startswith("http"):
        new_url = BASE + new_code
    new = {
        "schema": 1,
        "code": new_code,
        "url": new_url,
        "version": int(old["version"]) + 1 if bump else int(old["version"]),
        "updated_at": now_kst().isoformat(timespec="seconds"),
        "source": source,
        "previous": {"code": old["code"], "url": old["url"], "version": old["version"]},
        "note": "피클 앱에서 새 초대 링크를 받으면 이 파일의 code·url 만 고치면 전체 홍보물이 리셋됩니다.",
    }
    _save(CONFIG, new)
    return old, new


def promo_state() -> dict:
    st = _load(STATE, {})
    return st if isinstance(st, dict) else {}


def _is_promo(item: dict) -> bool:
    if not isinstance(item, dict):
        return False
    tags = [str(t) for t in (item.get("tags") or [])]
    return (PROMO_TAG in tags or str(item.get("ref_track") or "") == PROMO_TRACK
            or str(item.get("id") or "").startswith("pr-picklepromo-"))


# ── 홍보 각도(채널별) — 회차마다 하나씩 돌아가며 만든다 ───────────────────────
ANGLES = [
    {
        "key": "shorts",
        "channel": "유튜브 쇼츠",
        "platform": ("유튜브 쇼츠", "youtube", "YouTube 앱 > 만들기 > 동영상 업로드 > 9:16 파일 선택 > 제목·설명 붙여넣기 > 고정 댓글에 링크 > 공개",
                     "제목 40자 안, 설명 첫 2줄에 링크. 고정 댓글은 채널당 1개만 남기고 오래된 것은 내린다"),
        "title": "피클 쇼츠 — 20초에 보여주는 '나 대신 일하는 AI 비서'",
        "hook": "밤 11시, 내일 낼 공모전 서류를 아직 안 열어봤다면",
        "beats": ["00:00 하루가 끝나도 일이 남아 있는 화면",
                  "00:04 피클이 메일·일정·공모전 마감을 한 줄로 정리",
                  "00:10 '내가 안 시켜도 굴러가는' 장면 3개",
                  "00:16 추천코드와 함께 프로필 링크 안내"],
    },
    {
        "key": "reels",
        "channel": "인스타그램 릴스",
        "platform": ("인스타 릴스", "instagram", "인스타그램 > 릴스 > 9:16 영상 선택 > 캡션 붙여넣기 > 해시태그 > 공유",
                     "캡션 3줄 + 해시태그 8개. 링크는 프로필에 두고 캡션에는 '프로필 링크'로만 안내(외부 링크 미지원)"),
        "title": "피클 릴스 캡션 — 저장각 20초 루틴",
        "hook": "퇴근하고 나서 하는 '두 번째 출근'을 없애는 방법",
        "beats": ["00:00 책상 위에 쌓인 밀린 일",
                  "00:05 피클에 맡긴 3가지(메일·일정·공모전)",
                  "00:12 남는 시간에 하는 일",
                  "00:16 프로필 링크 + 추천코드"],
    },
    {
        "key": "tiktok",
        "channel": "틱톡",
        "platform": ("틱톡", "tiktok", "틱톡 앱 > + > 9:16 영상 업로드 > 캡션·해시태그 입력 > 소리 추가 > 게시",
                     "같은 영상을 그대로 재업로드하되 자막 위치만 다르게. 하루 2~3건·2시간 간격"),
        "title": "피클 틱톡 — 15초 훅 '일이 나를 기다리는 동안'",
        "hook": "잠들기 전 10분, 내일 할 일을 대신 정리해 두는 AI",
        "beats": ["00:00 폰 화면 불빛",
                  "00:04 내일 마감 3건이 한 화면에",
                  "00:09 아침에 확인만 하면 끝",
                  "00:12 프로필 링크 + 추천코드"],
    },
    {
        "key": "blog",
        "channel": "네이버 블로그·카페",
        "platform": ("네이버 블로그", "naver_blog", "blog.naver.com > 글쓰기 > 제목·본문 붙여넣기 > 태그 > 발행 > 검색 등록",
                     "정보공유형 1,800자. 링크는 본문 맨 아래 '참고' 한 줄과 프로필에. 카페는 운영진 홍보 규정 먼저 확인"),
        "title": "피클 블로그 — 정보공유형 'AI 비서로 밀린 일 정리한 순서'",
        "hook": "공모전·메일·일정을 한 번에 정리한 실제 순서",
        "beats": ["① 무엇이 밀렸는지 한 화면에 모으기",
                  "② 반복 업무를 AI에게 넘기는 기준 3가지",
                  "③ 결과를 확인하는 5분 루틴"],
    },
    {
        "key": "thread",
        "channel": "스레드·X",
        "platform": ("스레드", "sns", "스레드 앱 > 새 스레드 > 짧은 후기 붙여넣기 > 링크는 첫 답글 > 게시",
                     "과장 금지. 실제로 쓴 장면 1개 + 링크는 첫 답글. 같은 문구를 여러 계정에 동시 게시하지 않는다"),
        "title": "피클 스레드/X — 짧은 후기형 3문장",
        "hook": "요즘 일 정리를 이렇게 합니다",
        "beats": ["1문장 무엇이 불편했는지",
                  "2문장 피클에 맡긴 것 1가지",
                  "3문장 링크는 첫 답글"],
    },
]


def _promo_body(a: dict, cfg: dict, now: datetime) -> str:
    code, url = cfg["code"], cfg["url"]
    stamp = now.strftime("%Y-%m-%d %H:%M")
    beats = "\n".join(f"- {b}" for b in a["beats"])
    return f"""**한 줄 소구**
"{a['hook']} — 하루 24시간 나 대신 일하는 AI 비서, 피클."

**이번 회차 채널** {a['channel']} · 추천코드 `{code}` · 링크 {url}
(코드 버전 v{cfg['version']} · {cfg['updated_at']} 갱신 — 이 카드는 항상 최신 코드로 다시 만들어진다)

**▸ 초안 — 그대로 올릴 문안**
제목: {a['title']}
본문(캡션/설명):
"요즘 피클이라는 AI 비서에 일을 넘기고 있습니다. 메일 정리, 일정 확인, 공모전 마감 체크처럼
'해야 하는데 손이 안 가는 일'을 먼저 줄 세워 주는 게 제일 편했습니다.
하루 한도가 있어서, 아래 링크로 시작하면 나와 친구 모두에게 전체 초기화 티켓이 들어옵니다.
추천코드: {code}
→ {url}  (프로필 링크에도 같은 주소를 걸어 두었습니다)"

영상 구성(15~22초 · 9:16):
{beats}

해시태그: #피클 #AI비서 #일정관리 #메일정리 #공모전 #자동화 #생산성 #직장인루틴

**▸ 실행 — 올리는 순서**
1. 나이트호크 산출물 `deliverables/pickle-promo/`의 9:16 MP4를 내려받는다(파일명에 코드 버전이 붙어 있다).
2. {a['platform'][2]}
3. 게시 전 확인: ① 코드가 `{code}` 인지 ② 링크가 {url} 인지 ③ 실명·전화번호·주소가 화면에 없는지.
4. 게시 화면을 캡처(증빙)해 두고 URL을 `python3 scripts/pending_publish.py --done <id> --url ...` 로 기록한다.

**▸ 점검 — 48시간 뒤**
- 조회 대비 링크 클릭이 0이면 첫 3초 훅을 바꾼다(문제 → 결과 순서로).
- 같은 문구를 두 채널에 동시에 올리지 않는다(플랫폼 중복·도배 신고 방지).
- 보상은 '친구가 초대 링크로 가입을 마치면 양쪽에 전체 초기화 티켓'으로만 설명한다.
  현금 보상이나 이익을 약속하는 표현은 쓰지 않는다(표시광고법·플랫폼 정책).
- 7일마다 링크가 열리는지 확인한다. 코드가 바뀌면 이 카드는 자동 폐기되고 새 코드로 다시 생성된다.
- 갱신 시각 {stamp} · 이 카드의 코드 버전 v{cfg['version']}"""


def promo_items(slot: int = 0, now: datetime | None = None, count: int = 1) -> list[dict]:
    """[중단] 피클 홍보 카드 생성 — 2026-12-13 대표 지시로 영구 중단.

    "피클홍보영상 내가 쓰지말랬자나" — 이 캠페인 카드는 다시 만들지 않는다.
    기존 카드도 대기열·발행 단계에서 security_gate.promo_blocked 가 막는다.
    함수는 남겨 두는 이유: finalize 가 이 함수를 부르므로 빈 목록을 돌려줘 회차는 계속 돈다.
    """
    return []


def _promo_items_disabled(slot: int = 0, now: datetime | None = None, count: int = 1) -> list[dict]:
    """(보관) 중단 전 구현 — 참고용으로 남긴다."""
    now = now or now_kst()
    cfg = load_config()
    stamp = now.strftime("%m%d%H")
    out = []
    for i in range(max(1, count)):
        a = ANGLES[(slot + i) % len(ANGLES)]
        body = _promo_body(a, cfg, now)
        out.append({
            "id": f"pr-picklepromo-{cfg['version']}-{a['key']}-{stamp}",
            "kind": "피클 홍보",
            "category": "growth",
            "track": PROMO_TRACK,
            "ref_track": PROMO_TRACK,
            "title": f"🥒 피클 홍보 — {a['channel']}: {a['title']}",
            "body": body,
            "cta": [{"label": f"내 초대 링크({cfg['code']})", "url": cfg["url"]},
                    {"label": "피클 앱", "url": APP}],
            "tags": ["피클", "홍보", "친구추천", PROMO_TAG, a["key"]],
            "est_min": 15,
            "referral": {"code": cfg["code"], "url": cfg["url"], "version": cfg["version"],
                         "channel": a["channel"], "angle": a["key"]},
            "referral_version": cfg["version"],
            "referral_code": cfg["code"],
            "platform_override": [a["platform"]],
            "blocked_note": f"SNS 게시 — 계정 로그인 필요(게시 버튼은 사람이). 문안·영상·링크는 완성(코드 {cfg['code']} v{cfg['version']})",
            "made_at": now.isoformat(timespec="seconds"),
            "up": {
                "site": a["channel"],
                "how": a["platform"][2],
                "proof": "게시 URL + 조회·클릭 수",
                "safety": a["platform"][3],
            },
        })
    return out


def reset_promo_queue(now: datetime | None = None, reason: str = "코드 변경") -> dict:
    """발행 대기열에서 '옛 코드로 만든 피클 홍보물'을 폐기하고 새 코드 카드로 교체한다.

    · 폐기 기준: referral_version != 현재 version 또는 referral_code != 현재 code
    · 폐기한 카드는 data/pickle-promo-archive.json 에 이유와 함께 남긴다(추적용).
    · 새 카드는 pending-publish.json 에 바로 넣어, 다음 회차를 기다리지 않고 대시보드에 뜨게 한다.
    """
    now = now or now_kst()
    cfg = load_config()
    q = _load(PENDING, {}) or {}
    items = q.get("items") if isinstance(q, dict) else []
    items = [x for x in (items or []) if isinstance(x, dict)]

    kept, dropped = [], []
    for it in items:
        if _is_promo(it):
            ver = it.get("referral_version")
            code = it.get("referral_code") or ((it.get("referral") or {}).get("code") if isinstance(it.get("referral"), dict) else None)
            stale = (ver is not None and int(ver) != int(cfg["version"])) or (code and code != cfg["code"])
            if stale:
                dropped.append(it)
                continue
            # 현재 코드 카드가 이미 있으면 중복 생성하지 않는다
            kept.append(it)
        else:
            kept.append(it)

    if dropped:
        arc = _load(ARCHIVE, {"schema": 1, "items": []})
        arr = arc.get("items") if isinstance(arc, dict) else []
        arr = [x for x in (arr or []) if isinstance(x, dict)]
        for d in dropped:
            arr.insert(0, {
                "id": d.get("id"), "title": d.get("title"), "platform": d.get("platform"),
                "referral_code": d.get("referral_code") or ((d.get("referral") or {}).get("code")),
                "referral_version": d.get("referral_version"),
                "dropped_at": now.isoformat(timespec="seconds"),
                "reason": f"{reason} — 새 코드 {cfg['code']} v{cfg['version']}",
            })
        _save(ARCHIVE, {"schema": 1, "updated_at": now.isoformat(timespec="seconds"),
                        "note": "구코드로 만든 피클 홍보물 폐기 기록(최신 200건). 새 코드 카드로 대체됩니다.",
                        "items": arr[:200]})

    if isinstance(q, dict) and q:
        q["items"] = kept
        q["count"] = len(kept)
        q["pending"] = sum(1 for x in kept if str(x.get("status") or "대기") == "대기")
        q["done"] = sum(1 for x in kept if str(x.get("status") or "") == "완료")
        q["updated_at"] = now.isoformat(timespec="seconds")
        q["referral"] = {"code": cfg["code"], "url": cfg["url"], "version": cfg["version"]}
        _save(PENDING, q)

    state = {"schema": 1, "code": cfg["code"], "url": cfg["url"], "version": cfg["version"],
             "updated_at": cfg["updated_at"], "synced_at": now.isoformat(timespec="seconds"),
             "dropped": len(dropped), "reason": reason}
    _save(STATE, state)
    return {"code": cfg["code"], "url": cfg["url"], "version": cfg["version"],
            "dropped": len(dropped), "kept": len(kept), "reason": reason}


def needs_reset() -> tuple[bool, str]:
    """마지막 홍보 생성 때의 코드/버전과 지금 설정이 다른지 본다."""
    cfg = load_config()
    st = promo_state()
    if not st:
        return True, "첫 생성"
    if str(st.get("code") or "") != cfg["code"]:
        return True, f"코드 변경 {st.get('code')} → {cfg['code']}"
    if int(st.get("version") or 0) != int(cfg["version"]):
        return True, f"버전 변경 v{st.get('version')} → v{cfg['version']}"
    return False, "변경 없음"


def sync(now: datetime | None = None, force: bool = False) -> dict:
    """회차마다 호출 — 코드/버전이 바뀌었으면 홍보 대기열을 자동 리셋한다(0원).

    바뀐 게 없으면 아무것도 하지 않는다(불필요한 쓰기·커밋 방지).
    """
    now = now or now_kst()
    due, why = needs_reset()
    if not (due or force):
        cfg = load_config()
        return {"reset": False, "reason": why, **{k: cfg[k] for k in ("code", "url", "version")}}
    r = reset_promo_queue(now, reason=why if due else "수동 전체 리셋")
    return {"reset": True, **r}


def summary() -> dict:
    cfg = load_config()
    st = promo_state()
    pending = _load(PENDING, {}) or {}
    items = [x for x in (pending.get("items") or []) if isinstance(x, dict)] if isinstance(pending, dict) else []
    promos = [x for x in items if _is_promo(x)]
    return {
        "config": cfg,
        "state": st,
        "needs_reset": needs_reset()[0],
        "pending_promo": len(promos),
        "pending_promo_codes": sorted({str(x.get("referral_code") or "?") for x in promos}),
        "channels": [a["channel"] for a in ANGLES],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="피클 친구추천 코드·링크 관리 + 홍보 자동 리셋")
    ap.add_argument("--set", metavar="CODE_OR_URL", help="새 추천 코드 또는 초대 URL 저장(version+1 → 전체 리셋)")
    ap.add_argument("--reset", action="store_true", help="코드는 그대로, 홍보물만 새로 리셋")
    ap.add_argument("--sync", action="store_true", help="바뀐 게 있으면 자동 리셋(회차마다 호출)")
    ap.add_argument("--promo", type=int, metavar="SLOT", help="이번 회차 홍보 카드 JSON 미리보기")
    ap.add_argument("--json", action="store_true", help="요약을 JSON 으로")
    args = ap.parse_args()

    if args.set:
        old, new = save_config(args.set, source="cli")
        print(f"✅ 추천 코드 저장 · {old['code']} v{old['version']} → {new['code']} v{new['version']}")
        r = reset_promo_queue(reason=f"CLI 코드 변경 {old['code']}→{new['code']}")
        print(f"🔄 홍보 리셋 · 폐기 {r['dropped']}건 · 남은 카드 {r['kept']}건 · 링크 {r['url']}")
        return 0
    if args.reset:
        r = reset_promo_queue(reason="CLI 전체 리셋")
        print(f"🔄 홍보 리셋 · 폐기 {r['dropped']}건 · 남은 카드 {r['kept']}건 · 코드 {r['code']} v{r['version']}")
        return 0
    if args.sync:
        r = sync()
        print(("🔄 자동 리셋 · " if r.get("reset") else "✓ 변경 없음 · ") + str(r.get("reason")))
        return 0
    if args.promo is not None:
        print(json.dumps(promo_items(args.promo), ensure_ascii=False, indent=2))
        return 0

    s = summary()
    if args.json:
        print(json.dumps(s, ensure_ascii=False, indent=2))
        return 0
    c = s["config"]
    print(f"🔗 피클 친구추천 — 코드 {c['code']} · v{c['version']} · 갱신 {c['updated_at']}")
    print(f"   링크 {c['url']}")
    print(f"   리셋 필요: {'예 — ' + needs_reset()[1] if s['needs_reset'] else '아니오'}")
    print(f"   대기열 홍보 카드 {s['pending_promo']}건 · 코드 {', '.join(s['pending_promo_codes']) or '-'}")
    print(f"   채널: {', '.join(s['channels'])}")
    print("   바꾸기: python3 scripts/referral_config.py --set <코드 또는 URL>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
