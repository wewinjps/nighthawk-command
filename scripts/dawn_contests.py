#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🏆 공모전 최우선 1순위 엔진 — data/dawn-contests.json 을 4종(대빵·믿음·나이트호크·새벽엔진)의
   실제 배정·생산 파이프라인에 **맨 앞자리**로 연결한다.

2026-12-16 대표 지시
  #42863 "가장 우선적으로 전체 앱에 공모전 다 추려서 가동시켜"
  #42879 "공모전 작품은 만들면 내가 보게 해줘 그리고 승인받고 올려"
  #43060 "전 앱 공모전 최우선 1순위 자동 실행 연결"

왜 이 파일이 필요한가
  · data/dawn-contests.json 에 19건(승인 대기 2건·제작 후보 4건·차단/기출품 13건)이
    assigned_to·status·approval_required 와 함께 저장돼 있는데, 그 파일을 읽는 실행 스크립트가 0개였다.
  · 그래서 회차 생산은 여전히 production_bank.py 안의 옛 CONTESTS 만 돌았고, 4종의 오늘 작업 목록에도
    공모전이 일반 콘텐츠 뒤에 묻혀 있었다.

무엇을 하나 (한 곳에서만 규칙을 정한다)
  ① 우선순위: status 가 completed_awaiting_approval(대표 확인만 남음) → ready_for_creation(제작 착수)
     순으로 1순위. 그 안에서는 마감 임박 → 상금 큰 순. 차단(blocked_*)·기출품(submitted)은 1순위가 아니다.
  ② 배정: assigned_to 의 앱 이름을 4종 키(daebbang·faith·nighthawk·dawn)로 바꿔 각 앱의 몫을 만든다.
  ③ 생산: production_bank 의 공모전 은행 맨 앞에 dawn 카드를 꽂아 회차마다 실제 패키지가 나오게 한다.
  ④ 배정표: daily_100_dispatcher 의 by_app 최상단, field_budget 의 생산 계획에 contest 를 먼저 잡게 한다.
  ⑤ 공개판: data/dawn-contests-board.json — 대시보드가 읽어 '앱별 1순위 · 승인 대기'를 보여준다.
  ⑥ 안전장치(절대): approval_required=true 인 카드는 **어떤 자동화도 제출·메일 발송·SNS 게시를 하지 못한다.**
     자동화가 할 수 있는 마지막 단계는 '완성본 + 승인 대기' 상태로 멈추는 것뿐이다.
     예외는 data/dawn-contests.json 의 그 항목에 대표 승인 기록(approved_at + approved_by)이
     실제로 들어온 경우 하나뿐이며, 그 기록은 사람이 남긴다(자동 코드는 쓰지 않는다).

사용
    python3 scripts/dawn_contests.py --status          # 4종별 1순위·승인 대기 요약
    python3 scripts/dawn_contests.py --json            # data/dawn-contests-board.json 갱신 + 요약
    python3 scripts/dawn_contests.py --app nighthawk   # 한 앱의 배정 공모전 자세히
    python3 scripts/dawn_contests.py --verify          # 무결성 검사(승인 잠금 위반 시 exit 1)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
SOURCE = os.path.join(DATA, "dawn-contests.json")
BOARD = os.path.join(DATA, "dawn-contests-board.json")
# 🏆 1등 프리미엄 기준 (2026-12-16 대표 지시 #43570·#43583) — 생산 은행·품질 게이트와 같은 문장을 쓴다.
try:
    import premium_gate as PG
except Exception:                                             # noqa: BLE001 - 없어도 카드는 만든다
    PG = None
# 같은 공모전을 하루에 몇 번씩 다시 '만드는' 낭비를 막는 장부(2026-12-16 대표 지시 "쓸데없이 양만 찍어내고").
PRODUCED = os.path.join(DATA, "dawn-contests-produced.json")
FRESH_HOURS = 24          # 한 번 패키지를 만든 공모전은 24시간 동안 다시 만들지 않는다
KST = timezone(timedelta(hours=9))

# ⚖️ 독립 심사위원 게이트 + 수상 가능성 점수화 (#51409 · 2026-12-19) — 추가형(판정만).
try:
    import contest_judge as CJ
except Exception:                                            # noqa: BLE001 - 없으면 기존 그대로
    CJ = None

# 🌊 에코(FreeHub) — 공모전 기획·초안·고도화·심사 1순위 엔진 (#57133 · 2026-12-21).
#   실패하면 예외 없이 ok:false + fallback:"existing" → 기존 템플릿·무료 엔진 그대로.
try:
    import contest_echo as CE
except Exception:                                            # noqa: BLE001
    CE = None


# ── 4종 ─────────────────────────────────────────────────────────────────────
#   앱 키는 나머지 파이프라인이 쓰는 키 그대로다(dispatcher·field_budget·production_bank 와 동일).
APPS: list[tuple[str, str, str]] = [
    ("daebbang", "📦", "대빵 AI"),
    ("faith", "🤖", "믿음 AI"),
    ("nighthawk", "🛰", "나이트호크"),
    ("dawn", "🌅", "새벽엔진"),
]
APP_LABEL = {k: label for k, _e, label in APPS}
APP_EMOJI = {k: e for k, e, _l in APPS}
APP_KEYS = [k for k, _e, _l in APPS]

# assigned_to 표기 → 앱 키.  JSON 에는 '새벽엔진'·'나이트호크' 같은 한글 이름으로 들어 있다.
NAME_TO_KEY = {
    "daebbang": "daebbang", "대빵": "daebbang", "대빵ai": "daebbang", "대빵 ai": "daebbang",
    "faith": "faith", "믿음": "faith", "믿음ai": "faith", "믿음 ai": "faith",
    "nighthawk": "nighthawk", "나이트호크": "nighthawk", "나이트": "nighthawk",
    "dawn": "dawn", "새벽엔진": "dawn", "새벽": "dawn",
}
# 캡틴(상용화)은 무인 분업에서 빠져 있다 — 배정이 와도 4종 목록에는 넣지 않는다.
# 🏆 #51634(2026-12-20): 다만 '간단한 고상금 공모전(텍스트·기획·아이디어 등록·양식 답변·가사 등)'의 1차 초안은
#   캡틴 fast-lane 이 직접 수행할 수 있게 허용 트랙(contest_simple_track)을 연다.
#   → apps_of(item) 이 그런 공모전에 한해 captain 배정을 살린다. 최종 제출 승인 잠금(WAITING_APPROVAL)은 그대로.
RETIRED = {"captain", "캡틴", "캡틴 ai", "captain ai"}
CAPTAIN_CONTEST_WORDS = ("텍스트", "기획서", "기획안", "아이디어", "양식", "답변", "가사", "에세이", "수기",
                         "슬로건", "네이밍", "문안", "카피", "표어")
CAPTAIN_CONTEST_HEAVY = ("영상", "음원", "음악", "작곡", "웹툰", "게임", "해커톤", "사업계획", "디자인", "포스터", "캐릭터")


# ── 공모전 3대 무중복 잠금 (2026-12-24 08:17·08:19 대표 지시) ──────────────────────
#   "공모전은 중복없게 진행시키라고"
#   K1 새벽엔진 = 발굴·원문검수 · K4 대빵 AI = 국내 제작 · K6 캡틴 AI = 해외·글로벌 제작
#   한 공모전 ID 는 단 하나의 owner 만 갖는다(단일 owner 원칙). 기출품(submitted)은 읽기 전용 SUBMITTED_LOCKED.
SUBMITTED_LOCKED = "SUBMITTED_LOCKED"
CONTEST3_OWNER_LABELS = ("새벽엔진", "대빵 AI", "캡틴 AI", SUBMITTED_LOCKED)
# 생산 owner 로 점유할 수 있는 두 머리(국내=대빵 AI · 해외=캡틴 AI). 새벽엔진은 발굴·원문검수(K1) 역할.
CONTEST3_PRODUCERS = {"daebbang": "대빵 AI", "captain": "캡틴 AI"}
OWNER_ALIASES = {
    "daebbang": "daebbang", "대빵": "daebbang", "대빵 ai": "daebbang", "대빵ai": "daebbang",
    "captain": "captain", "캡틴": "captain", "캡틴 ai": "captain", "캡틴ai": "captain",
    "dawn": "dawn", "새벽엔진": "dawn", "새벽": "dawn",
}


def _norm_title(s) -> str:
    """중복키 — 유니코드 정규화 + 소문자 + 글자·숫자만(제목 도배·중복 등록 판정용)."""
    import unicodedata
    t = unicodedata.normalize("NFKC", str(s or "")).lower()
    return re.sub(r"[^0-9a-z가-힣]+", "", t)


def _norm_url(u) -> str:
    """공식 URL 정규화 — 쿼리·조각·www·끝 슬래시 제거."""
    from urllib.parse import urlparse
    s = str(u or "").strip()
    if not s:
        return ""
    if "://" not in s:
        s = "https://" + s
    try:
        p = urlparse(s)
    except Exception:                                             # noqa: BLE001
        return s.lower().rstrip("/")
    host = (p.netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = (p.path or "").rstrip("/")
    return f"{host}{path}".lower()


def _tokens(s) -> set:
    import unicodedata
    t = unicodedata.normalize("NFKC", str(s or "")).lower()
    return set(re.findall(r"[0-9a-z]+|[가-힣]+", t))


def title_similar(a: str, b: str) -> bool:
    """같은 공모전으로 볼 만큼 제목이 같은가 — 정규화 일치·(포함 + 길이 0.9↑)·토큰 자카드 0.8↑."""
    ta, tb = _norm_title(a), _norm_title(b)
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if short in long_ and len(short) / max(1, len(long_)) >= 0.9:
        return True
    A, B = _tokens(a), _tokens(b)
    return bool(A and B) and len(A & B) / max(1, len(A | B)) >= 0.8


def expected_owner(item: dict) -> str:
    """단일 owner 원칙 — 기출품은 SUBMITTED_LOCKED · 후보는 새벽엔진(K1) · 국내=대빵 AI · 글로벌=캡틴 AI."""
    st = str(item.get("status") or "")
    if st in DONE_STATUSES:
        return SUBMITTED_LOCKED
    if st == "candidate":
        return "새벽엔진"
    return "대빵 AI" if str(item.get("scope") or "domestic") == "domestic" else "캡틴 AI"


def owner_key(name) -> str:
    s = str(name or "").strip().lower()
    return OWNER_ALIASES.get(s) or OWNER_ALIASES.get(s.replace(" ", "")) or ""


def contest3_claims(item: dict) -> set:
    """이 공모전 ID 를 동시에 점유(assign)한다고 주장하는 생산 owner 집합(단일 owner 검증용)."""
    claims: set = set()
    own = item.get("owner")
    if isinstance(own, (list, tuple)):
        for x in own:
            k = owner_key(x)
            if k in CONTEST3_PRODUCERS:
                claims.add(k)
    else:
        k = owner_key(own)
        if k in CONTEST3_PRODUCERS:
            claims.add(k)
    for a in (item.get("assigned_to") or []):
        k = owner_key(a)
        if k in CONTEST3_PRODUCERS:
            claims.add(k)
    return claims


def dedup_audit(doc: dict | None = None) -> dict:
    """공모전 3대 무중복 잠금 실측 — duplicate_ids · duplicate_urls · multi_owner · owner 누락.

    · duplicate_ids   : 같은 id 가 두 번 등록
    · duplicate_urls  : 같은 정규화 공식 URL + 같은 공모전으로 볼 제목(유사도) → 중복 등록
                        (같은 축제 URL 에 서로 다른 출품작을 따로 관리하는 건 중복이 아니다)
    · multi_owner     : 한 ID 를 생산 owner 가 둘 이상 점유(assigned_to·owner 합산)
    """
    doc = doc if isinstance(doc, dict) else load()
    every = items(doc)
    out = {"duplicate_ids": 0, "duplicate_urls": 0, "duplicate_titles": 0, "multi_owner": 0,
           "owner_missing": 0, "owner_wrong": 0, "items": len(every),
           "examples": [], "problems": []}
    from collections import defaultdict
    idc = defaultdict(list)
    for x in every:
        idc[str(x.get("id"))].append(x)
    for k, v in idc.items():
        if len(v) > 1:
            out["duplicate_ids"] += len(v) - 1
            out["problems"].append(f"id 중복: {k} × {len(v)}")
    by_url = defaultdict(list)
    by_title = defaultdict(list)
    for x in every:
        u = _norm_url(x.get("submission_url") or x.get("source") or "")
        if u:
            by_url[u].append(x)
        by_title[_norm_title(x.get("title"))].append(x)
    for t, v in by_title.items():
        if t and len(v) > 1:
            out["duplicate_titles"] += len(v) - 1
            out["problems"].append(f"제목 중복: {v[0].get('title', '')[:40]} ({', '.join(str(a.get('id')) for a in v)})")
    for u, v in by_url.items():
        if len(v) < 2:
            continue
        for i in range(len(v)):
            for j in range(i + 1, len(v)):
                if title_similar(v[i].get("title") or "", v[j].get("title") or ""):
                    out["duplicate_urls"] += 1
                    out["problems"].append(f"공식 URL 중복: {u} — {v[i].get('id')} / {v[j].get('id')}")
    for x in every:
        claims = contest3_claims(x)
        if len(claims) > 1:
            out["multi_owner"] += 1
            out["problems"].append(f"multi_owner: {x.get('id')} — {sorted(claims)}")
        if isinstance(x.get("owner"), (list, tuple)) and len(x.get("owner")) > 1:
            out["multi_owner"] += 1
            out["problems"].append(f"multi_owner(owner 목록): {x.get('id')} — {x.get('owner')}")
        own = x.get("owner")
        exp = expected_owner(x)
        if not own:
            out["owner_missing"] += 1
            out["problems"].append(f"owner 없음: {x.get('id')} (기대 {exp})")
        elif isinstance(own, str) and own != exp:
            out["owner_wrong"] += 1
            out["problems"].append(f"owner 불일치: {x.get('id')} — {own} ≠ 기대 {exp}")
    return out


def is_simple_contest(item: dict) -> bool:
    """간단한 고상금 공모전인가 — work_contract.contest_simple_track 이 기준(없으면 같은 규칙 로컬)."""
    try:
        import work_contract as WC
        return bool(WC.contest_simple_track(item).get("eligible"))
    except Exception:                                            # noqa: BLE001
        blob = " ".join(str((item or {}).get(k) or "") for k in ("title", "track", "kind", "deliverables", "note"))
        if any(w in blob for w in CAPTAIN_CONTEST_HEAVY):
            return False
        return bool((item or {}).get("captain_contest") is True or any(w in blob for w in CAPTAIN_CONTEST_WORDS))

# 1순위로 올리는 상태 — 완성본(승인만 남음) → 즉시 제출 가능 → 제작 착수.
#   2026-12-16 #43303: 이미 완성본이 있는 'ready_for_submission'(예: 레드버튼 보드게임)도
#   대표 확인 목록에는 1순위로 보여야 한다(다만 다시 만들지는 않는다 — bank_cards 참조).
PRIORITY_STATUSES = ("completed_awaiting_approval", "ready_for_submission", "ready_for_creation")
# 1순위는 아니지만 화면·판단에 필요한 상태(차단 사유·기출품).
HOLD_STATUSES = ("blocked_waiting_consent", "blocked_identity", "blocked_account",
                 "ready_for_submission")
DONE_STATUSES = ("submitted", "submitted_partial")

STATUS_KO = {
    "completed_awaiting_approval": "완성·승인 대기",
    "ready_for_creation": "제작 착수",
    "ready_for_submission": "즉시 제출 가능·승인 대기",
    "blocked_waiting_consent": "차단·외부 동의 대기",
    "blocked_identity": "차단·본인확인 필요",
    "blocked_account": "차단·계정 필요",
    "submitted": "기출품·결과 대기",
    "submitted_partial": "기출품 일부",
    "candidate": "발굴 후보·요강 확인 전(제작 금지)",
}


def now_kst() -> datetime:
    return datetime.now(KST)


# ── 읽기 ────────────────────────────────────────────────────────────────────
def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                             # noqa: BLE001
        return default


def load(path: str | None = None) -> dict:
    doc = _load(path or SOURCE, {})
    return doc if isinstance(doc, dict) else {}


def items(doc: dict | None = None) -> list[dict]:
    doc = doc if isinstance(doc, dict) else load()
    return [x for x in (doc.get("items") or []) if isinstance(x, dict) and x.get("id")]


def legend(doc: dict | None = None) -> dict:
    doc = doc if isinstance(doc, dict) else load()
    return doc.get("status_legend") or STATUS_KO


def status_label(status: str, doc: dict | None = None) -> str:
    return (legend(doc) or {}).get(status) or STATUS_KO.get(status) or status


# ── 분류·정렬 ───────────────────────────────────────────────────────────────
def apps_of(item: dict) -> list[str]:
    """그 공모전을 맡은 4종 키 목록. 간단한 공모전(contest_simple_track)은 'captain' 도 살린다(#51634)."""
    out: list[str] = []
    simple = is_simple_contest(item)
    for raw in (item.get("assigned_to") or []):
        s = str(raw or "").strip().lower()
        is_cap = s in RETIRED
        if is_cap:
            if not simple:
                continue
            if "captain" not in out:
                out.append("captain")
            continue
        k = NAME_TO_KEY.get(s) or NAME_TO_KEY.get(s.replace(" ", ""))
        if k and k not in out:
            out.append(k)
    return out


def deadline_of(item: dict) -> datetime | None:
    for key in ("deadline_iso", "when", "deadline"):
        v = str(item.get(key) or "").strip()
        m = re.match(r"(\d{4}-\d{2}-\d{2})", v)
        if not m:
            continue
        try:
            return datetime.fromisoformat(m.group(1)).replace(tzinfo=KST)
        except ValueError:
            continue
    return None


def dday(item: dict, now: datetime | None = None) -> int | None:
    dl = deadline_of(item)
    if dl is None:
        return None
    return (dl.date() - (now or now_kst()).date()).days


def dday_text(item: dict, now: datetime | None = None) -> str:
    d = dday(item, now)
    if d is None:
        return "마감 미확인"
    if d > 0:
        return f"D-{d}"
    if d == 0:
        return "D-DAY"
    return f"마감 {abs(d)}일 지남"


def is_priority(item: dict, now: datetime | None = None) -> bool:
    """1순위 대상인가 — 상태가 PRIORITY_STATUSES 중 하나이고, 마감이 지나지 않았고, 승인 잠금이 살아 있어야 한다."""
    if str(item.get("status") or "") not in PRIORITY_STATUSES:
        return False
    d = dday(item, now)
    if d is not None and d < 0:
        return False
    if item.get("approval_required") is not True:
        # 승인 잠금 표시가 없는 공모전 카드는 자동화 1순위로 올리지 않는다(안전 우선).
        return False
    return True


def hold_reason(item: dict, now: datetime | None = None) -> str:
    st = str(item.get("status") or "")
    if st in PRIORITY_STATUSES:
        d = dday(item, now)
        if d is not None and d < 0:
            return f"마감 지남({dday_text(item, now)}) — 결과·재사용 확인"
        if item.get("approval_required") is not True:
            return "승인 잠금 표시 없음 — 자동 배정 보류"
        return ""
    return status_label(st)


def sort_key(item: dict, now: datetime | None = None):
    """승인 대기(대표 확인만 남음) → 즉시 제출 가능 → 제작 착수 → 마감 임박 → 상금 큰 순."""
    st = str(item.get("status") or "")
    rank = {"completed_awaiting_approval": 0, "ready_for_submission": 0, "ready_for_creation": 1}.get(st, 2)
    d = dday(item, now)
    return (rank, d if d is not None else 9999, -int(item.get("prize_krw") or 0), str(item.get("id")))


def priority_items(now: datetime | None = None, doc: dict | None = None) -> list[dict]:
    return sorted([x for x in items(doc) if is_priority(x, now)], key=lambda x: sort_key(x, now))


def for_app(app: str, now: datetime | None = None, limit: int = 0, doc: dict | None = None) -> list[dict]:
    """그 앱이 맡은 1순위 공모전(정렬됨). limit=0 이면 전부."""
    key = NAME_TO_KEY.get(str(app or "").strip().lower(), str(app or "").strip().lower())
    picked = [x for x in priority_items(now, doc) if key in apps_of(x)]
    return picked[:limit] if limit else picked


def counts(now: datetime | None = None, doc: dict | None = None) -> dict:
    doc = doc if isinstance(doc, dict) else load()
    every = items(doc)
    pri = [x for x in every if is_priority(x, now)]
    by_status: dict[str, int] = {}
    for x in every:
        st = str(x.get("status") or "")
        by_status[st] = by_status.get(st, 0) + 1
    return {
        "total": len(every),
        "priority": len(pri),
        "awaiting_approval": sum(1 for x in pri if x.get("status") == "completed_awaiting_approval"),
        "ready_for_creation": sum(1 for x in pri if x.get("status") == "ready_for_creation"),
        "blocked": sum(1 for x in every if str(x.get("status") or "").startswith("blocked_")),
        "done": sum(1 for x in every if str(x.get("status") or "") in DONE_STATUSES),
        "by_status": by_status,
        "unassigned_priority": sum(1 for x in pri if not apps_of(x)),
    }


# ── 안전장치 (절대) ─────────────────────────────────────────────────────────
def approval_state(item: dict) -> dict:
    """대표 승인 기록 — 사람이 남긴 값만 인정한다(자동 코드는 절대 쓰지 않는다)."""
    at = str(item.get("approved_at") or "").strip()
    by = str(item.get("approved_by") or "").strip()
    ok = bool(at) and by in ("대표", "장평세", "captain", "캡틴")
    return {"approved": ok, "approved_at": at, "approved_by": by}


def submit_locked(item: dict) -> bool:
    """제출 잠금 여부. approval_required 이고 대표 승인 기록이 없으면 잠김(True)."""
    if item.get("approval_required") is True:
        return not approval_state(item)["approved"]
    return False


def external_action_allowed(item: dict) -> tuple[bool, str]:
    """외부로 나가는 행동(폼 제출·메일 발송·SNS 게시)이 허용되는가.

    ★ 이 함수가 True 를 돌려주는 경우는 **사람이 남긴 대표 승인 기록이 있는 공모전 항목** 하나뿐이다.
      자동화는 이 함수가 True 를 만들어낼 수 없다(승인 필드를 쓰는 코드는 사람 손에만 있다).
    """
    if str(item.get("category") or "") == "contest" and item.get("approval_required") is True:
        st = approval_state(item)
        if not st["approved"]:
            return False, "공모전 카드 — 대표 승인 전 제출·발송·게시 금지(approval_required)"
        return True, f"대표 승인 확인({st['approved_at']} · {st['approved_by']})"
    if item.get("approval_required") is True:
        st = approval_state(item)
        if not st["approved"]:
            return False, "승인 대기 카드 — 대표 승인 전 외부 행동 금지"
    return True, ""


def locked_items(now: datetime | None = None, doc: dict | None = None) -> list[dict]:
    return [x for x in items(doc) if submit_locked(x)]


# ── 배정표용 카드 (daily_100_dispatcher) ────────────────────────────────────
def card_for(item: dict, app: str, now: datetime | None = None) -> dict:
    """dispatcher 의 오늘 일거리 카드 모양 — 맨 앞에 놓이는 '공모전 1순위' 카드."""
    st = str(item.get("status") or "")
    dd = dday_text(item, now)
    approval = approval_state(item)
    if st == "completed_awaiting_approval":
        action = "완성본 확인 요청 — 대표 승인만 받으면 제출 단계(자동 제출 금지)"
    elif st == "ready_for_submission":
        action = "기존 완성본으로 제출 준비 완료 — 대표 승인 뒤 접수(자동 제출 금지)"
    else:
        action = "1등 출품 패키지 제작 착수(배점표 1:1·최상급 프리미엄·100점 검수·마감 역산 일정) — 완성 후 대표 확인·승인 대기"
    return {
        "id": "dawn-" + str(item["id"]),
        "title": "🏆 " + str(item.get("title") or item["id"]),
        "category": "contest",
        "field_category": "contest",
        "field": "dawn",
        "revenue_model": "공모전 상금",
        "unit_price_or_commission": str(item.get("prize_text") or (f"{int(item.get('prize_krw') or 0):,}원")),
        "daily_action": action,
        "needs_signup": "없음" if "로그인" not in str(item.get("submission") or "") else "무료가입",
        "verify": str(item.get("submission") or ""),
        "risk": str(item.get("rights") or ""),
        "source": str(item.get("source") or item.get("submission_url") or ""),
        # ── 우선순위·승인 잠금 표식(화면·검증이 이 값을 본다) ──
        "priority_tier": "contest",
        "priority_rank": 1,
        "app": app,
        "app_label": APP_LABEL.get(app) or ("캡틴 AI" if app == "captain" else app),
        "status": st,
        "status_label": status_label(st),
        "approval_required": item.get("approval_required") is True,
        "approved": approval["approved"],
        "deadline_iso": item.get("deadline_iso") or "",
        "d_day": dd,
        "assigned_to": apps_of(item),
        "packet": str(item.get("packet") or ""),
        "artifact": str(item.get("artifact") or ""),
        "next_action": (str(item.get("next_action") or "")
                        or ("대표 승인 → 제출" if st == "completed_awaiting_approval" else "제작 → 검수 → 대표 승인")),
        "note": "승인 전 제출·발송·게시 금지(자동화 차단)",
        # 🏆 #51634 간단 고상금 공모전 트랙 — 캡틴 fast-lane 이 1차 초안만 직접 제작(제출 승인 잠금은 그대로)
        **({"contest_simple_track": True, "executor": "captain-fast-lane", "first_draft_only": True,
            "approval_lock": "WAITING_APPROVAL"} if (is_simple_contest(item) or app == "captain") else {}),
    }


def cards_for_app(app: str, now: datetime | None = None, limit: int = 0, doc: dict | None = None) -> list[dict]:
    return [card_for(x, app, now) for x in for_app(app, now, limit, doc)]


# ── 생산 은행용 카드 (production_bank) ──────────────────────────────────────
def _body(item: dict, now: datetime | None = None) -> str:
    st = str(item.get("status") or "")
    approval = approval_state(item)
    lines = []
    if st == "completed_awaiting_approval" and item.get("artifact"):
        lines.append(f"**현재 상태** 완성본 있음 — `{item.get('artifact')}` (미리보기: `{item.get('preview') or '없음'}`)")
    lines.append(f"**요건** {item.get('deliverables') or '공고 원문 확인'}")
    lines.append(f"**자격** {item.get('eligibility') or '공고 원문 확인'}")
    lines.append(f"**접수처** {item.get('submission') or '공고 원문 확인'}")
    if item.get("submission_url"):
        lines.append(f"**접수 주소** {item['submission_url']}")
    lines.append(f"**주제** {item.get('topic') or '공고 원문 확인'}")
    lines.append(f"**권리 조항** {item.get('rights') or '공고 원문 확인'}")
    if item.get("deadline_note"):
        lines.append(f"**마감 주의** {item['deadline_note']}")
    if item.get("packet"):
        lines.append(f"**패키지 폴더** `{item['packet']}`")
    lines.append("**이번 회차 작업 순서** ① 공고 요건·마감·권리 조항을 원문에서 다시 확인 "
                 "② 심사 배점표 항목과 1:1로 대응하는 최상급 프리미엄 출품물 제작(0원 도구만) "
                 "③ 100점 검수(규격·오탈자·권리 고지·배점 대응) — **100점 미만이면 승인대기 금지·재생성** "
                 "④ **완성본을 대표 확인 목록에 올리고 멈춘다**")
    # 🏆 1등 프리미엄 기준 (2026-12-16 대표 지시 #43570·#43583) — 전 공모전 카드 공통 지시문.
    lines.append(PG.prompt_block() if PG is not None else
                 "**1등 프리미엄 기준** 목표는 무조건 1등 — 허접한 초안·일반론·추상적 미사여구·"
                 "자리표시 금지. 주최 측 심사 배점표·요강·실제 근거에 맞춘 최상급 프리미엄 퀄리티만 통과. "
                 "100점 미만이면 승인대기로 올리지 않고 다시 쓴다.")
    if approval["approved"]:
        lines.append(f"**대표 승인** {approval['approved_at']} · {approval['approved_by']} — 승인 기록이 있는 항목입니다. "
                     "제출은 사람이 접수 화면에서 확인하며 진행합니다.")
    else:
        lines.append("**제출 잠금** 대표 승인 전에는 폼 제출·이메일 발송·SNS 게시를 하지 않습니다. "
                     "자동화가 만드는 마지막 산출물은 '완성본 + 승인 대기' 상태입니다.")
    return "\n\n".join(lines)


def bank_card(item: dict, now: datetime | None = None) -> dict:
    """production_bank CONTESTS 항목과 같은 모양(추가로 승인 잠금 필드를 싣는다)."""
    st = str(item.get("status") or "")
    dl = deadline_of(item)
    return {
        "id": "dawn-" + str(item["id"]),
        "title": f"{item.get('title') or item['id']} — 1등 출품 패키지",
        "when": dl.isoformat() if dl else "",
        "prize": str(item.get("prize_text") or (f"{int(item.get('prize_krw') or 0):,}원")),
        "url": str(item.get("submission_url") or item.get("source") or ""),
        "state": f"{status_label(st)} · 대표 승인 전 제출 금지",
        "tags": [t for t in ("공모전", "1순위", str(item.get("scope") or "")) if t],
        "body": _body(item, now),
        "eligibility": str(item.get("eligibility") or ""),
        "deadline_iso": str(item.get("deadline_iso") or ""),
        "cta": [{"label": "공모전 현황 보기",
                 "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"}],
        # 승인 잠금 — 생산·대기열·검수·화면이 이 값을 그대로 본다.
        "approval_required": item.get("approval_required") is True,
        "dawn_id": str(item["id"]),
        "dawn_status": st,
        "assigned_to": apps_of(item),
    }


def bank_cards(now: datetime | None = None, doc: dict | None = None) -> list[dict]:
    """생산 대상 dawn 공모전 → 생산 은행 카드. **제작 착수(ready_for_creation)만** 만든다.

    이미 완성본이 있는 건(completed_awaiting_approval)은 다시 만들지 않는다 — 그건 대표 승인 문제다.
    """
    out = []
    for x in priority_items(now, doc):
        if str(x.get("status") or "") != "ready_for_creation":
            continue
        out.append(bank_card(x, now))
    return out


# ── 중복 생성 방지 장부 ────────────────────────────────────────────────────
def load_produced(path: str | None = None) -> dict:
    doc = _load(path or PRODUCED, {})
    if not isinstance(doc, dict) or not isinstance(doc.get("items"), dict):
        return {"schema": 1, "items": {}}
    return doc


def mark_produced(dawn_ids, now: datetime | None = None, card_ids=None, path: str | None = None) -> dict:
    """이번 회차에 실제로 패키지를 만든 공모전 id 를 기록한다(사람이 아니라 생산 코드가 남기는 실행 기록)."""
    now = now or now_kst()
    path = path or PRODUCED
    doc = load_produced(path)
    for i, did in enumerate([d for d in (dawn_ids or []) if d]):
        rec = doc["items"].setdefault(str(did), {"count": 0})
        rec["count"] = int(rec.get("count") or 0) + 1
        rec["last_at"] = now.isoformat(timespec="seconds")
        if card_ids and i < len(card_ids):
            rec["last_card"] = str(card_ids[i])
    doc["updated_at"] = now.isoformat(timespec="seconds")
    doc["rule"] = f"한 공모전 패키지는 {FRESH_HOURS}시간 안에 다시 만들지 않는다(중복 생성 방지)"
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return doc


def _minutes_ago(stamp: str, now: datetime) -> float:
    try:
        at = datetime.fromisoformat(str(stamp))
    except Exception:                                             # noqa: BLE001
        return 1e9
    if at.tzinfo is None:
        at = at.replace(tzinfo=KST)
    return max(0.0, (now - at).total_seconds() / 60.0)


def fresh(dawn_id: str, now: datetime | None = None, doc: dict | None = None) -> bool:
    """최근 FRESH_HOURS 안에 이미 패키지를 만든 공모전인가."""
    rec = ((doc or load_produced()).get("items") or {}).get(str(dawn_id)) or {}
    if not rec.get("last_at"):
        return False
    return _minutes_ago(rec["last_at"], now or now_kst()) < FRESH_HOURS * 60


def merge_into_bank(bank: list, now: datetime | None = None, doc: dict | None = None) -> list:
    """기존 CONTESTS 앞에 dawn 카드를 꽂는다(같은 id 는 dawn 쪽을 남긴다)."""
    cards = bank_cards(now, doc)
    if not cards:
        return bank
    ids = {c["id"] for c in cards}
    return cards + [o for o in bank if isinstance(o, dict) and o.get("id") not in ids]


def lead(covered: list, bank_by_id: dict, chosen: set, need_n: int, slot: int = 0,
         now: datetime | None = None) -> tuple[list, set]:
    """이번 회차 공모전 목록의 **맨 앞**에 dawn 1순위를 세운다(회차마다 다른 건이 돌아가게).

    covered 는 [(트랙, 카드)] — 남는 칸은 기존 커버리지로 채운다.
    24시간 안에 이미 만든 공모전은 건너뛴다 — 같은 작품을 하루에 여러 번 찍어내지 않는다.
    """
    if need_n <= 0:
        return covered, chosen
    now = now or now_kst()
    ledger = load_produced()
    picks = [o for o in (bank_by_id.get(c["id"]) for c in bank_cards(now)) if isinstance(o, dict)]
    picks = [o for o in picks if not fresh(o.get("dawn_id") or "", now, ledger)]
    if not picks:
        return covered, chosen
    start = int(slot or 0) % len(picks)
    take = min(need_n, len(picks))
    ordered = [picks[(start + i) % len(picks)] for i in range(take)]
    out = [("🏆 1순위 공모전", o) for o in ordered]
    picked = {o["id"] for o in ordered}
    for track, o in covered:
        if len(out) >= need_n:
            break
        if o.get("id") in picked:
            continue
        out.append((track, o))
    return out[:need_n], picked | {o["id"] for _t, o in out}


# ── field_budget 연동 ───────────────────────────────────────────────────────
def ready_for_creation(now: datetime | None = None, doc: dict | None = None) -> int:
    """이번 회차에 '만들 것'이 실제로 있는가 — 새벽엔진 contest 칸 우선 배정 근거."""
    return sum(1 for x in priority_items(now, doc) if str(x.get("status") or "") == "ready_for_creation")


def pending_production(now: datetime | None = None, doc: dict | None = None) -> list[dict]:
    """제작 착수 대상 중 **24시간 안에 아직 안 만든 것** — 이게 0이면 공모전 칸을 잡지 않는다."""
    now = now or now_kst()
    ledger = load_produced()
    return [x for x in priority_items(now, doc)
            if str(x.get("status") or "") == "ready_for_creation"
            and not fresh(x.get("id") or "", now, ledger)]


def awaiting_approval(now: datetime | None = None, doc: dict | None = None) -> int:
    return sum(1 for x in priority_items(now, doc) if str(x.get("status") or "") == "completed_awaiting_approval")


def summary(now: datetime | None = None, doc: dict | None = None) -> dict:
    """대시보드·상태판에 싣는 4종 공모전 현황."""
    now = now or now_kst()
    doc = doc if isinstance(doc, dict) else load()
    c = counts(now, doc)
    rows = []
    for key in APP_KEYS:
        mine = for_app(key, now, doc=doc)
        top = mine[0] if mine else None
        rows.append({
            "key": key, "name": APP_LABEL[key], "emoji": APP_EMOJI[key],
            "assigned": len(mine), "ready_for_creation": sum(1 for x in mine if x.get("status") == "ready_for_creation"),
            "awaiting_approval": sum(1 for x in mine if x.get("status") == "completed_awaiting_approval"),
            "ready_for_submission": sum(1 for x in mine if x.get("status") == "ready_for_submission"),
            "top": ({**{k: top.get(k) for k in ("id", "title", "status", "deadline_iso", "prize_krw", "next_action")},
                     "status_label": status_label(str(top.get("status") or "")),
                     "d_day": dday_text(top, now)} if top else None),
            "note": "" if top else "배정된 1순위 공모전 없음",
        })
    return {
        "schema": 1, "updated_at": now.isoformat(timespec="seconds"),
        "source": "data/dawn-contests.json",
        "rule": ("completed_awaiting_approval·ready_for_submission → ready_for_creation 순 1순위 · "
                 "승인 전 제출·발송·게시 금지"),
        "counts": c, "by_app": rows,
    }


def focus_info(now: datetime | None = None) -> dict:
    """집중 모드(data/focus-mode.json) 상태 — 보드·대시보드 배너가 이 값을 그대로 읽는다.

    파일이 없으면 꺼짐으로 본다(안전한 기본값). focus_mode 모듈을 못 읽어도 보드는 뜬다.
    """
    try:
        import focus_mode as FM
    except Exception:                                          # noqa: BLE001
        return {"available": False, "contest_only": False,
                "banner": "일반 작업 모드 (공모전은 1순위로 계속 돌아감)"}
    try:
        doc = FM.load()
        return {
            "available": True,
            "contest_only": doc.get("contest_only") is True,
            "since": doc.get("since", ""),
            "banner": FM.banner(doc),
            "paused": doc.get("paused_categories") or [],
            "apps": [{"key": a.get("key"), "name": a.get("name"), "emoji": a.get("emoji"),
                      "lane": a.get("lane")} for a in (doc.get("apps") or [])],
            "excluded": doc.get("excluded") or [],
            "approval": doc.get("approval") or {},
            "revert": (doc.get("revert") or {}).get("how", "contest_only=false"),
        }
    except Exception as exc:                                   # noqa: BLE001
        return {"available": False, "contest_only": False, "error": str(exc)[:120],
                "banner": "일반 작업 모드 (공모전은 1순위로 계속 돌아간다)"}


def approval_queue(now: datetime | None = None, doc: dict | None = None) -> list[dict]:
    """대표 확인 목록 — 완성본이 있거나(승인 대기) 제출 준비만 끝난 건. 피클이 손봐서 올린다."""
    now = now or now_kst()
    out = []
    for x in priority_items(now, doc):
        if str(x.get("status") or "") not in ("completed_awaiting_approval", "ready_for_submission"):
            continue
        out.append({
            "id": x.get("id"), "title": x.get("title"), "status": x.get("status"),
            "status_label": status_label(str(x.get("status") or "")),
            "assigned_to": apps_of(x), "d_day": dday_text(x, now),
            "deadline_iso": x.get("deadline_iso"),
            "prize_text": x.get("prize_text") or "",
            "artifact": x.get("artifact") or "", "preview": x.get("preview") or "",
            "packet": x.get("packet") or "", "next_action": x.get("next_action") or "",
            "approved": approval_state(x)["approved"],
        })
    return out


def write_board(now: datetime | None = None, path: str | None = None) -> dict:
    """공개판(data/dawn-contests-board.json) — 대시보드가 이 파일 하나만 읽으면 된다."""
    now = now or now_kst()
    doc = load()
    board = summary(now, doc)
    board["generated_at"] = board["updated_at"]
    board["lock"] = {
        "approval_required": True,
        "auto_submit": False, "auto_email": False, "auto_social": False,
        "note": "공모전 완성본은 대표 승인 전 제출·발송·게시하지 않는다(코드로 차단).",
    }
    # 🏆 집중 모드 배너 + 대표 확인 목록 — 화면(dawn-board.js)이 이 두 값을 그대로 보여준다.
    board["focus"] = focus_info(now)
    board["approval_queue"] = approval_queue(now, doc)
    board["discovery"] = {
        "window": (doc.get("window") or {}),
        "candidates": sum(1 for x in items(doc) if str(x.get("status") or "") == "candidate"),
        "scout": (doc.get("scout") or {}),
        "rule": "매 회차 신규 국내+전세계 공모전을 발굴해 candidate 로 넣고, 원문 확인 뒤 승격한다.",
    }
    # ⚖️ 수상 가능성 점수화 + 상위 소수 집중 선정 (다작 금지 · #51409)
    focus_sel = {}
    if CJ is not None:
        try:
            focus_sel = CJ.select_focus(priority_items(now, doc), now=now, top_n=3)
        except Exception:                                    # noqa: BLE001
            focus_sel = {}
    _sel_ids = {r.get("id") for r in (focus_sel.get("selected") or [])}

    def _award(x):
        if CJ is None:
            return {}
        try:
            a = CJ.award_probability(x, now)
            return {"award_score": a["score"], "award_grade": a["grade"],
                    "focus_selected": (x.get("id") in _sel_ids) if _sel_ids else None}
        except Exception:                                    # noqa: BLE001
            return {}

    board["items"] = [dict({
        "id": x.get("id"), "title": x.get("title"), "status": x.get("status"),
        "status_label": status_label(str(x.get("status") or "")),
        "deadline_iso": x.get("deadline_iso"), "d_day": dday_text(x, now),
        "prize_krw": x.get("prize_krw"), "prize_text": x.get("prize_text"),
        "assigned_to": apps_of(x), "approval_required": x.get("approval_required") is True,
        "approved": approval_state(x)["approved"],
        "next_action": x.get("next_action") or "", "packet": x.get("packet") or "",
    }, **_award(x)) for x in priority_items(now, doc)]
    if CJ is not None:
        board["focus_selection"] = focus_sel
        board["judge_gate"] = {"build": getattr(CJ, "CONTEST_JUDGE_BUILD", ""),
                               "thresholds": {"discard_lt": CJ.TH_DISCARD,
                                              "improve_lt": CJ.TH_IMPROVE,
                                              "final_gte": CJ.TH_FINAL},
                               "rule": "독립 심사위원: 80점 미만 폐기 · 90점 미만 자동 개선 · 95점 이상 최종 후보"}
    board["holds"] = [{
        "id": x.get("id"), "title": x.get("title"), "status": x.get("status"),
        "status_label": status_label(str(x.get("status") or "")),
        "why": hold_reason(x, now), "assigned_to": apps_of(x),
        "deadline_iso": x.get("deadline_iso"), "d_day": dday_text(x, now),
    } for x in sorted([i for i in items(doc) if str(i.get("status") or "") not in PRIORITY_STATUSES],
                      key=lambda i: str(i.get("deadline_iso") or "9"))]
    path = path or BOARD
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(board, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return board


# ── 🌊 에코 1순위 엔진 직결 (#57133) — 기획·초안·고도화·심사 ─────────────────────
def _echo_card(item: dict, app: str = "dawn", now: datetime | None = None) -> dict:
    """공모전 1순위 항목 → 카드 모양(contest_judge·contest_echo 가 그대로 읽는다)."""
    it = item if isinstance(item, dict) else {}
    keys = apps_of(it) or [app]
    a = app if app in APP_KEYS else (keys[0] if keys[0] in APP_KEYS else "dawn")
    c = card_for(it, a, now)
    c.update({"category": "contest", "body": _body(it, now),
              "topic": it.get("topic") or "", "deliverables": it.get("deliverables") or "",
              "eligibility": it.get("eligibility") or "", "submission": it.get("submission") or "",
              "rights": it.get("rights") or "", "ai_policy": it.get("ai_policy") or "",
              "fee_krw": int(it.get("fee_krw") or 0), "prize_krw": int(it.get("prize_krw") or 0),
              "scope": it.get("scope") or "", "deadline_iso": it.get("deadline_iso") or ""})
    return c


def echo_plan(item: dict, now: datetime | None = None) -> dict:
    """🌊 에코 기획 — 공모전 1등 전략·배점 대응표·차별화·목차(JSON). 실패 시 fallback:"existing"."""
    if CE is None:
        return {"ok": False, "used": False, "via": "none", "fallback": "existing", "error": "contest_echo_missing", "plan": {}}
    return CE.plan(_echo_card(item, now=now))


def echo_draft(item: dict, plan_doc: dict | None = None, now: datetime | None = None) -> dict:
    """🌊 에코 초안 — 1등 프리미엄 본문 + 게이트(규격·금칙어·창의성·보안·현실성)."""
    if CE is None:
        return {"ok": False, "used": False, "via": "none", "fallback": "existing", "error": "contest_echo_missing", "text": ""}
    return CE.draft(_echo_card(item, now=now), plan_doc)


def echo_improve(item: dict, judge_result: dict | None = None, plan_doc: dict | None = None,
                 now: datetime | None = None) -> dict:
    """🌊 에코 고도화 — 독립 심사위원의 감점 사유·개선 지시를 본문에 반영."""
    if CE is None:
        return {"ok": False, "used": False, "via": "none", "fallback": "existing", "error": "contest_echo_missing", "text": ""}
    return CE.improve(_echo_card(item, now=now), judge_result, plan_doc)


def echo_judge(item: dict, now: datetime | None = None, **kw) -> dict:
    """🌊 에코 독립 심사위원 다중 검수 + 1등 ready 게이트(90점 이상 + 검수 5종 통과)."""
    if CE is None:
        return {"ok": False, "error": "contest_echo_missing", "ready": False, "final_candidate": False,
                "judge_score": 0.0, "verdict": "DISCARD", "fallback": "existing"}
    return CE.judge_contest(_echo_card(item, now=now), now=now, **kw)


def echo_produce(item: dict, rounds: int = 2, now: datetime | None = None, **kw) -> dict:
    """🌊 에코 공모전 1등 파이프라인 — 기획 → 초안 → 심사 → 고도화 → ready/재생성/폐기."""
    if CE is None:
        return {"ok": False, "error": "contest_echo_missing", "status": "재생성", "ready": False, "fallback": "existing"}
    return CE.produce(_echo_card(item, now=now), rounds=rounds, now=now, **kw)


def find_item(cid: str, doc: dict | None = None) -> dict | None:
    """id 로 공모전 항목 1건 찾기(에코 CLI 용)."""
    for x in items(doc):
        if str(x.get("id") or "") == str(cid):
            return x
    return None


# ── 출력 ────────────────────────────────────────────────────────────────────
def status_text(now: datetime | None = None) -> str:
    now = now or now_kst()
    s = summary(now)
    c = s["counts"]
    out = [f"🏆 공모전 최우선 1순위 — 1순위 {c['priority']}건 "
           f"(승인 대기 {c['awaiting_approval']} · 제작 {c['ready_for_creation']}) / 전체 {c['total']}건 "
           f"· 차단 {c['blocked']} · 기출품 {c['done']}"]
    for r in s["by_app"]:
        top = r["top"]
        if top:
            out.append(f"  {r['emoji']} {r['name']:<6} 1순위 {r['assigned']}건 · 맨 앞: "
                       f"{top['d_day']} {top['title'][:34]} [{top['status_label']}]")
        else:
            out.append(f"  {r['emoji']} {r['name']:<6} 1순위 0건 — {r['note']}")
    return "\n".join(out)


def detail_text(app: str, now: datetime | None = None) -> str:
    now = now or now_kst()
    key = NAME_TO_KEY.get(str(app).strip().lower(), str(app).strip().lower())
    mine = for_app(key, now)
    if not mine:
        return f"{APP_LABEL.get(key, key)} — 배정된 1순위 공모전 없음"
    out = [f"{APP_EMOJI.get(key, '')} {APP_LABEL.get(key, key)} — 1순위 {len(mine)}건"]
    for x in mine:
        out.append(f"  · [{status_label(str(x.get('status') or ''))}] {dday_text(x, now)} "
                   f"{x.get('title')}")
        out.append(f"    다음: {x.get('next_action') or '제작 → 검수 → 대표 승인'}")
        if x.get("packet"):
            out.append(f"    패키지: {x['packet']}")
    return "\n".join(out)


def verify(now: datetime | None = None) -> int:
    """무결성 — ① 1순위는 승인 잠금이 걸려 있어야 한다 ② 배정 앱이 4종 키로 해석돼야 한다."""
    now = now or now_kst()
    doc = load()
    problems: list[str] = []
    every = items(doc)
    if not every:
        problems.append("data/dawn-contests.json 이 비었거나 읽지 못했습니다")
    seen: set = set()
    for x in every:
        if x.get("id") in seen:
            problems.append(f"{x.get('id')}: id 중복")
        seen.add(x.get("id"))
        st = str(x.get("status") or "")
        if st not in STATUS_KO:
            problems.append(f"{x.get('id')}: 알 수 없는 status '{st}'")
        if st in PRIORITY_STATUSES and x.get("approval_required") is not True:
            problems.append(f"{x.get('id')}: 1순위 상태인데 approval_required 가 없습니다")
        if submit_locked(x) and external_action_allowed({**x, "category": "contest"})[0]:
            problems.append(f"{x.get('id')}: 승인 전인데 외부 행동이 허용됩니다(잠금 실패)")
        if st in PRIORITY_STATUSES and not apps_of(x):
            problems.append(f"{x.get('id')}: assigned_to 를 4종 키로 해석하지 못했습니다")
    # ── 공모전 3대 무중복 잠금(2026-12-24 08:19 대표 지시) ─────────────────────────
    da = dedup_audit(doc)
    for p in da["problems"]:
        problems.append(p)
    print(f"[공모전 무중복 잠금] duplicate_ids={da['duplicate_ids']} · duplicate_urls={da['duplicate_urls']} · "
          f"duplicate_titles={da['duplicate_titles']} · multi_owner={da['multi_owner']} · "
          f"owner_missing={da['owner_missing']} · owner_wrong={da['owner_wrong']} (대상 {da['items']}건)")
    c = counts(now, doc)
    # 중복 생성 방지 장부 — 원본에 없는 id·깨진 시간이 있으면 생산이 엉뚝한 곳으로 간다.
    led = load_produced()
    for did, rec in (led.get("items") or {}).items():
        if did not in {x.get("id") for x in every}:
            problems.append(f"생산 장부에 원본에 없는 id: {did}")
        if rec.get("last_at") and _minutes_ago(rec["last_at"], now) > 60 * 24 * 30:
            problems.append(f"생산 장부 시간이 30일 넘음: {did} ({rec.get('last_at')})")
    print(f"[공모전 검증] 전체 {c['total']}건 · 1순위 {c['priority']}건 "
          f"(승인 대기 {c['awaiting_approval']} · 제작 {c['ready_for_creation']})")
    for r in summary(now, doc)["by_app"]:
        print(f"  {r['emoji']} {r['name']:<6} 1순위 {r['assigned']}건"
              + (f" · 맨 앞 {r['top']['d_day']} {r['top']['title'][:30]}" if r["top"] else f" — {r['note']}"))
    if problems:
        for p in problems:
            print(f"  ✗ {p}")
        return 1
    print("  ✓ 승인 잠금 유지 · 4종 배정 해석 · 상태값 정상 · 공모전 중복 0 · 단일 owner")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="공모전 최우선 1순위 엔진")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--json", action="store_true", help="data/dawn-contests-board.json 갱신")
    ap.add_argument("--app", default="", help="daebbang·faith·nighthawk·dawn")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--echo-plan", default="", help="🌊 에코 기획(1순위) — 공모전 id")
    ap.add_argument("--echo-produce", default="", help="🌊 에코 1등 파이프라인(기획→초안→심사→고도화) — 공모전 id")
    a = ap.parse_args()
    if a.echo_plan or a.echo_produce:
        cid = a.echo_plan or a.echo_produce
        it = find_item(cid)
        if not it:
            print(f"없는 id: {cid}")
            return 1
        out = echo_plan(it) if a.echo_plan else echo_produce(it)
        print(json.dumps(out, ensure_ascii=False, indent=1)[:4000])
        return 0 if out.get("ok") else 1
    if a.verify:
        return verify()
    if a.app:
        print(detail_text(a.app))
        return 0
    if a.json:
        board = write_board()
        print(json.dumps(board.get("counts"), ensure_ascii=False))
        print(f"saved {os.path.relpath(BOARD, ROOT)}")
        return 0
    print(status_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
