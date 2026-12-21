#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎁 고액 경품·공식 이벤트·실사용 체험단 발굴·검증·초안 생성 (event_sweep)

왜 필요한가
  2026-12-21 대표 지시(#56851) "너 경품당첨.이벤트참가.댓글달기.후기 이런거로 나 돈벌게 해줘"
  고액 경품·공식 이벤트·실사용 체험단은 하루이틀 안에 마감이 지나간다. 사람이 매일
  여러 페이지를 돌아보지 않으면 '신세계상품권 100만원' 같은 알짜 공고를 그냥 흘려보낸다.
  이 스크립트는 사람이 확인해 넣은 **검증 완료 원장(data/event-opportunities.json)** 만 읽어
  오늘 열려 있는 적격 항목만 추리고, 항목별 맞춤형 참여 초안·마감 D-day·승인 필요 여부를
  한 장으로 보여 준다. 지어내지 않는다 — 확인 못 한 값은 '확인 필요'로 남긴다.

원칙 (0원 · 무제재 · 정직)
  · 참가비 0원 — 참가비·배송비를 요구하는 공고는 자격 미달로 버린다(식사·방문 같은 자발적
    소비는 별도 risk flag 'purchase_required'로 표시만 한다).
  · 공식만 — 공식 브랜드·기관 페이지/공식 계정/공식 폼만 등록한다(제3자 정리글은 교차 확인용).
  · 사람 손으로만 — 무차별 SNS 댓글 봇·매크로·다계정·AI 자동응모는 금지. SNS 댓글·팔로우·
    앱 로그인·방문·결제·실사용 약정이 있는 항목은 초안과 공식 링크만 준비하고 대표님 승인 후
    실행한다(requires_approval=true).
  · 실사용 후기만 — 체험단은 제품을 먼저 받아 실제로 쓴 뒤 협찬 표기·유지 기간을 지킨다.
    미사용·과장·허위 후기는 절대 금지.
  · 창작은 직접 쓴 것만 — 사연·문구·네이밍 공모 초안은 직접 창작하고 글자수 제한을 지킨다.

사용
    python3 scripts/event_sweep.py                    # 오늘(KST) 열린 적격 항목 표
    python3 scripts/event_sweep.py --report           # Markdown 상세 보고서
    python3 scripts/event_sweep.py --today 2026-12-21
    python3 scripts/event_sweep.py --top 5
    python3 scripts/event_sweep.py --json             # 오늘 열린 항목 JSON
    python3 scripts/event_sweep.py --draft <id>       # 항목 하나의 맞춤 초안
    python3 scripts/event_sweep.py --skeleton <id>    # 초안 골격 자동 생성(창작 공모용)
    python3 scripts/event_sweep.py --verify           # 원장·정책·초안 글자수 검증
    python3 scripts/event_sweep.py --qualify cand.json  # 후보 목록 적격성 판정
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_FILE = os.path.join(ROOT, "data", "event-opportunities.json")

DEFAULT_MIN_VALUE_KRW = 50000
FORBIDDEN_FLAGS = {"macro_or_bot", "multi_account", "fake_review", "unverified_operator"}
APPROVAL_FLAGS = {
    "sns_comment", "follow", "youtube_comment", "app_login", "offline_visit",
    "purchase_required", "identity_verification", "trial_review", "public_credit",
    "review_disclosure_required",
}
REQUIRED_ITEM_KEYS = (
    "id", "title", "organizer", "category", "value_krw", "value_basis", "deadline",
    "official_url", "eligibility", "how_to_enter", "cost_krw", "effort_minutes",
    "risk_flags", "requires_approval", "approval_reason", "status", "verified_at",
    "verification_note", "draft",
)
DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ── 날짜·로딩 ────────────────────────────────────────────────────────────────
def today_kst() -> date:
    return datetime.now(KST).date()


def parse_date(value: str | date | None) -> date | None:
    """'2026-12-31' 또는 ISO datetime 문자열을 KST 기준 date로 바꾼다."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(KST).date() if value.tzinfo else value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    if not s:
        return None
    if DATE_ONLY_RE.match(s):
        try:
            return date.fromisoformat(s)
        except ValueError:
            return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(KST)
    return dt.date()


def parse_today(value: str | None) -> date:
    if not value:
        return today_kst()
    d = parse_date(value)
    if d is None:
        raise SystemExit(f"--today 날짜 형식이 올바르지 않습니다: {value} (예: 2026-12-21)")
    return d


def load_registry(path: str = DATA_FILE) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def days_left(item: dict, today: date) -> int:
    dl = parse_date(item.get("deadline"))
    if dl is None:
        return -9999
    return (dl - today).days


def item_state(item: dict, today: date) -> str:
    start = parse_date(item.get("start_at")) or date.min
    deadline = parse_date(item.get("deadline"))
    if deadline is None:
        return "unverified"
    if today < start:
        return "upcoming"
    if today > deadline:
        return "closed"
    return "open"


# ── 적격성 ───────────────────────────────────────────────────────────────────
def qualifies(item: dict, min_value_krw: int = DEFAULT_MIN_VALUE_KRW) -> tuple[bool, list[str]]:
    """원장 항목 1건이 적격 기준을 만족하는지 본다. 반환: (통과, 사유 목록)."""
    reasons: list[str] = []
    value = item.get("value_krw") or 0
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = 0
        reasons.append("체감 가치(value_krw)가 숫자가 아님")
    if value < min_value_krw:
        reasons.append(f"체감 가치 {value:,}원 — 기준 {min_value_krw:,}원 미만")
    url = str(item.get("official_url") or "")
    if not re.match(r"^https?://", url):
        reasons.append("공식 URL(http/https) 없음")
    if int(item.get("cost_krw") or 0) > 0:
        reasons.append("참가비·이용료 요구")
    for flag in item.get("risk_flags") or []:
        if flag in FORBIDDEN_FLAGS:
            reasons.append(f"금지 위험 플래그: {flag}")
    return (len(reasons) == 0), reasons


def qualify_candidate(c: dict, today: date, min_value_krw: int = DEFAULT_MIN_VALUE_KRW) -> tuple[bool, list[str]]:
    """웹 검색으로 긁어온 후보 1건을 원장에 넣어도 되는지 판정한다(JSON 후보용)."""
    reasons: list[str] = []
    if not str(c.get("title") or "").strip():
        reasons.append("제목 없음")
    if not str(c.get("organizer") or "").strip():
        reasons.append("주최(브랜드·기관) 불명")
    url = str(c.get("official_url") or c.get("url") or "")
    if not re.match(r"^https?://", url):
        reasons.append("공식 URL 없음")
    try:
        value = int(c.get("value_krw") or 0)
    except (TypeError, ValueError):
        value = 0
    if value < min_value_krw:
        reasons.append(f"체감 가치 {value:,}원 — 기준 {min_value_krw:,}원 미만")
    if int(c.get("entry_fee_krw") or c.get("cost_krw") or 0) > 0:
        reasons.append("참가비·이용료 요구")
    dl = parse_date(c.get("deadline"))
    if dl is None:
        reasons.append("마감일 미확인")
    elif dl < today:
        reasons.append(f"이미 마감({dl.isoformat()})")
    if not (c.get("source_urls") or c.get("source")):
        reasons.append("교차 확인 출처 없음")
    if c.get("spam") or c.get("low_quality") or c.get("unverified_operator"):
        reasons.append("저수익 스팸·미확인 운영자")
    flags = set(c.get("risk_flags") or [])
    if flags & FORBIDDEN_FLAGS:
        reasons.append("금지 위험 플래그: " + ", ".join(sorted(flags & FORBIDDEN_FLAGS)))
    if c.get("macro") or c.get("auto_comment_bot"):
        reasons.append("매크로·봇 응모 방식 금지")
    if c.get("fake_review") or c.get("review_without_use"):
        reasons.append("미사용 허위 후기 금지")
    return (len(reasons) == 0), reasons


def priority_score(item: dict, today: date) -> float:
    """마감 임박·고액·손이 덜 가는 순으로 참고 점수(결정용 아님, 정렬용)."""
    import math
    value = max(int(item.get("value_krw") or 0), 1)
    d = days_left(item, today)
    urgency = 20 if d <= 3 else 12 if d <= 7 else 6 if d <= 14 else 2
    effort = int(item.get("effort_minutes") or 10)
    ease = 10 if effort <= 3 else 5 if effort <= 10 else 0
    return round(math.log10(value) * 10 + urgency + ease, 2)


# ── 필터·정렬 ────────────────────────────────────────────────────────────────
def open_items(reg: dict, today: date, include_closed: bool = False) -> list[dict]:
    min_value = int((reg.get("policy") or {}).get("min_value_krw") or DEFAULT_MIN_VALUE_KRW)
    out = []
    for it in reg.get("items") or []:
        state = item_state(it, today)
        if not include_closed and state != "open":
            continue
        ok, _ = qualifies(it, min_value)
        if ok:
            out.append(it)
    out.sort(key=lambda it: (days_left(it, today), -priority_score(it, today)))
    return out


# ── 초안·글자수 ──────────────────────────────────────────────────────────────
def text_len(text: str) -> int:
    return len(text or "")


def draft_fields(item: dict) -> list[dict]:
    draft = item.get("draft") or {}
    return [f for f in (draft.get("fields") or []) if isinstance(f, dict)]


def draft_char_report(item: dict) -> list[dict]:
    """초안 필드별 글자수와 제한 초과 여부."""
    out = []
    for f in draft_fields(item):
        text = str(f.get("text") or "")
        limit = f.get("max_chars")
        length = text_len(text)
        out.append({
            "label": f.get("label", ""),
            "chars": length,
            "max_chars": limit,
            "ok": (limit is None) or (length <= int(limit)),
        })
    return out


def build_skeleton(item: dict) -> str:
    """창작 공모(creative_form) 항목의 초안 골격을 자동 생성한다.

    사람이 쓴 초안이 없거나 새 후보를 빨리 잡을 때, 폼 항목·글자수 제한·작성 각도를
    그대로 붙여 준다. 문장 자체는 반드시 직접 창작한다(표절 금지).
    """
    spec = item.get("form_spec") or []
    angles = item.get("angles") or []
    if not spec:
        return f"[{item.get('id')}] 폼 항목(form_spec) 정보가 없어 골격을 만들 수 없습니다."
    lines = [f"🧩 초안 골격 — {item.get('title')} ({item.get('id')})"]
    if angles:
        lines.append("작성 각도:")
        for i, a in enumerate(angles, 1):
            lines.append(f"  {i}. {a}")
    for s in spec:
        label = s.get("label") or s.get("key")
        lo = s.get("min_chars")
        hi = s.get("max_chars")
        rng = f"{lo}~{hi}자" if (lo is not None and hi is not None) else (f"최대 {hi}자" if hi else "분량 제한 없음")
        angle = angles[(len(lines)) % len(angles)] if angles else ""
        hint = f" — 각도: {angle}" if angle else ""
        lines.append(f"□ {label} ({rng}){hint}")
        lines.append("   → (여기에 직접 창작한 문장을 씁니다. 예시·타인 문구 복사 금지)")
    lines.append("확인: 글자수는 공백 포함 기준, 제출 전 --verify로 1차 확인 → 공식 폼에서 최종 확인.")
    return "\n".join(lines)


def format_draft(item: dict) -> str:
    draft = item.get("draft") or {}
    lines = [f"🎁 {item.get('title')} ({item.get('id')})"]
    lines.append(f"공식 링크: {item.get('official_url')}")
    if item.get("apply_url"):
        lines.append(f"응모 폼: {item.get('apply_url')}")
    lines.append(f"마감: {item.get('deadline')} · 발표: {item.get('announced_at') or '확인 필요'}")
    lines.append(f"경품: {item.get('value_basis')}")
    lines.append("")
    lines.append("── 맞춤 초안 ──")
    for f in draft_fields(item):
        lines.append(f"▸ {f.get('label', '')}")
        lines.append(str(f.get("text") or ""))
        if f.get("max_chars") is not None:
            n = text_len(str(f.get("text") or ""))
            mark = "OK" if n <= int(f["max_chars"]) else "초과!"
            lines.append(f"   ({n}자 / 최대 {f['max_chars']}자 · {mark})")
        lines.append("")
    if draft.get("alternatives"):
        lines.append("대안:")
        for alt in draft["alternatives"]:
            lines.append(f"  · {alt}")
        lines.append("")
    if draft.get("notes"):
        lines.append("주의·메모: " + str(draft["notes"]))
    return "\n".join(lines).rstrip()


# ── 검증 ─────────────────────────────────────────────────────────────────────
def verify_registry(reg: dict) -> list[str]:
    problems: list[str] = []
    policy = reg.get("policy") or {}
    min_value = int(policy.get("min_value_krw") or DEFAULT_MIN_VALUE_KRW)
    categories = reg.get("categories") or {}
    forbidden = set(policy.get("forbidden_risk_flags") or FORBIDDEN_FLAGS) | FORBIDDEN_FLAGS
    approval_flags = set(policy.get("approval_required") or []) | APPROVAL_FLAGS

    items = reg.get("items")
    if not isinstance(items, list) or not items:
        return ["items 배열이 비어 있습니다"]

    seen: set[str] = set()
    for i, it in enumerate(items):
        tag = it.get("id") or f"items[{i}]"
        for k in REQUIRED_ITEM_KEYS:
            if k not in it or it.get(k) in (None, "", []):
                problems.append(f"[{tag}] 필수 필드 누락: {k}")
        iid = it.get("id")
        if iid in seen:
            problems.append(f"[{tag}] id 중복")
        seen.add(iid)

        if it.get("category") not in categories:
            problems.append(f"[{tag}] 알 수 없는 category: {it.get('category')}")
        ok, reasons = qualifies(it, min_value)
        for r in reasons:
            problems.append(f"[{tag}] {r}")

        url = str(it.get("official_url") or "")
        if url and not re.match(r"^https?://", url):
            problems.append(f"[{tag}] official_url 형식 오류")
        st = parse_date(it.get("start_at"))
        dl = parse_date(it.get("deadline"))
        if dl is None:
            problems.append(f"[{tag}] deadline 날짜 파싱 실패: {it.get('deadline')!r}")
        if st and dl and st > dl:
            problems.append(f"[{tag}] start_at이 deadline보다 늦음")

        flags = set(it.get("risk_flags") or [])
        if flags & forbidden:
            problems.append(f"[{tag}] 금지 플래그 포함: {sorted(flags & forbidden)}")
        if flags & approval_flags and not it.get("requires_approval"):
            problems.append(f"[{tag}] 승인 필요 플래그가 있는데 requires_approval=false")
        if it.get("requires_approval") and not it.get("approval_reason"):
            problems.append(f"[{tag}] requires_approval=true인데 approval_reason 없음")

        draft = it.get("draft") or {}
        fields = draft.get("fields") or []
        if not fields:
            problems.append(f"[{tag}] draft.fields 없음")
        for f in fields:
            text = str(f.get("text") or "")
            if not text.strip():
                problems.append(f"[{tag}] 빈 초안 필드: {f.get('label')}")
                continue
            limit = f.get("max_chars")
            if limit is not None and text_len(text) > int(limit):
                problems.append(f"[{tag}] 초안 글자수 초과: {f.get('label')} {text_len(text)}자 > {limit}자")
            if "TODO" in text or "여기에" in text:
                problems.append(f"[{tag}] 초안에 자리표시자(TODO)가 남음: {f.get('label')}")
        if it.get("category") == "trial_review":
            notes = str(draft.get("notes") or "")
            if "협찬" not in notes:
                problems.append(f"[{tag}] 체험단 초안 메모에 협찬 표기 안내가 없음")
        if not str(it.get("verification_note") or "").strip():
            problems.append(f"[{tag}] verification_note 없음(검증 근거 필요)")
        if it.get("status") not in ("open_verified", "closed", "hold"):
            problems.append(f"[{tag}] status 값 확인: {it.get('status')}")

    return problems


# ── 출력 ─────────────────────────────────────────────────────────────────────
def _won(n) -> str:
    try:
        return f"{int(n):,}원"
    except (TypeError, ValueError):
        return "확인 필요"


def markdown_row(it: dict, today: date) -> str:
    d = days_left(it, today)
    d_txt = f"D-{d}" if d > 0 else "D-DAY"
    short = str(it.get("value_short") or str(it.get("value_basis") or "").split(" — ")[0])
    how = {
        "sns_comment": "SNS 댓글",
        "app_event": "앱 응모",
        "visit_event": "매장 방문·적립",
        "creative_form": "공식 폼 창작",
        "trial_review": "실사용 체험단",
        "shopping_cart_event": "장바구니 인증",
    }.get(it.get("category"), it.get("category") or "")
    appr = "승인 후" if it.get("requires_approval") else "자동 가능"
    return f"| {d_txt} | {it.get('title')} | {short} | {how} | {appr} |"


def render_table(items: list[dict], today: date) -> str:
    if not items:
        return "오늘 열려 있는 적격 항목이 없습니다."
    lines = [
        f"### 오늘({today.isoformat()}) 열려 있는 고액 이벤트 {len(items)}건",
        "",
        "| 마감 | 이벤트 | 최고 경품 | 참여 방식 | 실행 |",
        "|---|---|---|---|---|",
    ]
    lines += [markdown_row(it, today) for it in items]
    return "\n".join(lines)


def render_report(reg: dict, today: date, include_closed: bool = False) -> str:
    items = open_items(reg, today, include_closed=include_closed)
    out = [f"# 🎁 이벤트 스윕 — {today.isoformat()} (KST)", ""]
    out.append(render_table(items, today))
    out.append("")
    for n, it in enumerate(items, 1):
        d = days_left(it, today)
        out.append(f"## {n}. {it.get('title')}  ({'D-' + str(d) if d > 0 else 'D-DAY'})")
        out.append(f"- 주최: {it.get('organizer')} · 채널: {it.get('channel') or '-'} · 분류: {it.get('category')}")
        out.append(f"- 기간: {str(it.get('start_at') or '')[:10]} ~ {str(it.get('deadline') or '')[:10]} (마감 {it.get('deadline')})")
        out.append(f"- 발표: {it.get('announced_at') or '확인 필요'}")
        out.append(f"- 경품: {it.get('value_basis')} (최고 {_won(it.get('value_krw'))}, 총 {it.get('total_winners', '?')}명)")
        out.append(f"- 대상: {it.get('eligibility')}")
        out.append("- 참여 방법:")
        for s in it.get("how_to_enter") or []:
            out.append(f"  {s}" if str(s).startswith(("1", "2", "3", "4")) else f"  · {s}")
        out.append(f"- 공식 링크: {it.get('official_url')}")
        if it.get("apply_url"):
            out.append(f"- 응모 폼: {it.get('apply_url')}")
        out.append(f"- 비용: {_won(it.get('cost_krw'))} · 예상 소요 {it.get('effort_minutes', '?')}분 · 위험 플래그: {', '.join(it.get('risk_flags') or []) or '없음'}")
        out.append(f"- 실행: {'대표님 승인 후 (' + str(it.get('approval_reason') or '') + ')' if it.get('requires_approval') else '자동 접수 가능'}")
        out.append(f"- 검증: {it.get('verified_at')} — {it.get('verification_note')}")
        out.append("")
        out.append("**맞춤 초안**")
        for f in draft_fields(it):
            out.append(f"- {f.get('label')}: {f.get('text')}")
            if f.get("max_chars") is not None:
                nchar = text_len(str(f.get("text") or ""))
                out.append(f"  - 글자수: {nchar}자 / 최대 {f['max_chars']}자 {'✅' if nchar <= int(f['max_chars']) else '❌'}")
        if (it.get("draft") or {}).get("alternatives"):
            for alt in it["draft"]["alternatives"]:
                out.append(f"- 대안: {alt}")
        if (it.get("draft") or {}).get("notes"):
            out.append(f"- 주의·메모: {it['draft']['notes']}")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def _print_verify(problems: list[str], reg: dict) -> int:
    n = len(reg.get("items") or [])
    if problems:
        print(f"❌ event_sweep 검증 실패 — 문제 {len(problems)}건 (항목 {n}개)")
        for p in problems:
            print("  - " + p)
        return 1
    print(f"✅ event_sweep 검증 통과 — 항목 {n}개 · 정책(최소 5만원·공식 URL·금지 플래그 0)·초안 글자수 OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="🎁 고액 경품·공식 이벤트·체험단 스윕")
    ap.add_argument("--file", default=DATA_FILE, help="원장 JSON 경로")
    ap.add_argument("--today", default=None, help="기준일 YYYY-MM-DD (기본: 오늘 KST)")
    ap.add_argument("--json", action="store_true", help="열린 항목 JSON으로 출력")
    ap.add_argument("--report", action="store_true", help="Markdown 상세 보고서")
    ap.add_argument("--top", type=int, default=None, help="상위 N건만")
    ap.add_argument("--all", action="store_true", help="마감된 항목도 포함")
    ap.add_argument("--draft", metavar="ID", help="항목의 맞춤 초안 출력")
    ap.add_argument("--skeleton", metavar="ID", help="창작 공모 초안 골격 자동 생성")
    ap.add_argument("--verify", action="store_true", help="원장·정책·초안 검증")
    ap.add_argument("--qualify", metavar="FILE", help="후보 JSON 목록 적격성 판정")
    args = ap.parse_args(argv)

    today = parse_today(args.today)
    reg = load_registry(args.file)

    if args.verify:
        return _print_verify(verify_registry(reg), reg)

    if args.qualify:
        with open(args.qualify, "r", encoding="utf-8") as f:
            cands = json.load(f)
        if isinstance(cands, dict):
            cands = cands.get("candidates") or cands.get("items") or []
        passed, failed = [], []
        for c in cands:
            ok, reasons = qualify_candidate(c, today, int((reg.get("policy") or {}).get("min_value_krw") or DEFAULT_MIN_VALUE_KRW))
            (passed if ok else failed).append((c, reasons))
        print(f"후보 {len(cands)}건 → 적격 {len(passed)} · 부적격 {len(failed)}")
        for c, _ in passed:
            print(f"  ✅ {c.get('title')} ({_won(c.get('value_krw'))})")
        for c, reasons in failed:
            print(f"  ❌ {c.get('title') or '(제목 없음)'} — {'; '.join(reasons)}")
        return 0

    by_id = {it.get("id"): it for it in reg.get("items") or []}

    if args.draft:
        it = by_id.get(args.draft)
        if not it:
            print(f"항목을 찾을 수 없습니다: {args.draft}", file=sys.stderr)
            return 2
        print(format_draft(it))
        return 0

    if args.skeleton:
        it = by_id.get(args.skeleton)
        if not it:
            print(f"항목을 찾을 수 없습니다: {args.skeleton}", file=sys.stderr)
            return 2
        print(build_skeleton(it))
        return 0

    items = open_items(reg, today, include_closed=args.all)
    if args.top:
        items = items[: args.top]

    if args.json:
        print(json.dumps({"today": today.isoformat(), "count": len(items), "items": items}, ensure_ascii=False, indent=2))
        return 0
    if args.report:
        print(render_report(reg, today, include_closed=args.all))
        return 0

    print(f"🎁 {today.isoformat()} 열린 적격 이벤트 {len(items)}건 (최소 5만원 · 공식 URL · 승인 필요 표시)\n")
    if not items:
        print("오늘 열려 있는 적격 항목이 없습니다.")
        return 0
    for it in items:
        d = days_left(it, today)
        d_txt = f"D-{d}" if d > 0 else "D-DAY"
        appr = "승인 후" if it.get("requires_approval") else "자동 가능"
        print(f"  [{d_txt}] {it.get('title')}")
        print(f"        경품: {str(it.get('value_basis') or '')[:110]}")
        print(f"        방식: {it.get('category')} · {appr} · {it.get('official_url')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
