#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""6종 신규 수익 100선 — 매일 일거리 자동 배정기 (Daily 100 Dispatcher).

대표 지시 (#42050)
  "다른 업무·다른 창출 더 알아보고 100가지 정도 선별해서 각자 6종한테 일거리 매일시켜"

무엇을 하나
  ① data/revenue-100-catalog.json (100선 원본: 앱·카테고리·수익모델·단가/수수료·오늘 할 일)을 읽는다.
  ② 앱 6종(대빵·믿음·나이트호크·새벽엔진·캡틴·돈줄스캐너)마다 자기 분량(daily)만큼 **오늘치 일거리**를
     돌아가며(rotation) 배정해 data/revenue-100-daily.json 에 쓴다. 같은 날 다시 돌리면 같은 배정을 돌려준다(멱등).
  ③ 배정 이력을 data/revenue-100-state.json 에 남겨 100선을 한 바퀴 도는 동안 같은 항목이 겹치지 않게 한다.
  ④ 사람이 바로 읽는 오늘의 배정표를 data/revenue-100/daily-YYYY-MM-DD.md 로 만든다.
  ⑤ --verify 로 카탈로그·배정의 무결성(건수·중복·금지어·예산 상한)을 검사한다(위반 시 exit 1).

다른 장부와의 관계 (충돌 0건)
  · 이 스크립트는 data/field-budget.json · data/app-count.json · data/results-ledger.json 을 **읽기만** 한다.
    생산·발행 상한의 단일 기준은 scripts/field_budget.py 이고, 이 파일은 그 숫자를 바꾸지 않는다.
  · 배정 결과는 '할 일(assigned)'이며 '실적(produced/published)'이 아니다. 실적 집계는 app_count.py 가
    자기 장부로만 센다. 그래서 이 파일이 실적 숫자를 부풀리지 않는다.
  · 각 항목에는 기존 생산 파이프라인이 쓰는 카테고리(content·storefront·contest·growth·youtube·coupang·
    affiliate)를 field_category 로 붙여, 오늘 만든 카드가 어느 칸으로 들어갈지 미리 맞춰 둔다.

사용
    python3 scripts/daily_100_dispatcher.py                # 오늘 배정(이미 있으면 그대로)
    python3 scripts/daily_100_dispatcher.py --force        # 오늘 배정을 다시 계산
    python3 scripts/daily_100_dispatcher.py --status       # 콘솔 표
    python3 scripts/daily_100_dispatcher.py --app faith    # 한 앱만 자세히
    python3 scripts/daily_100_dispatcher.py --day 2026-12-17 --dry-run
    python3 scripts/daily_100_dispatcher.py --verify       # 무결성 검사(위반 시 exit 1)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
CATALOG = os.path.join(DATA, "revenue-100-catalog.json")
DAILY = os.path.join(DATA, "revenue-100-daily.json")
STATE = os.path.join(DATA, "revenue-100-state.json")
MD_DIR = os.path.join(DATA, "revenue-100")
BUDGET = os.path.join(DATA, "field-budget.json")
KST = timezone(timedelta(hours=9))

# 🏆 공모전 최우선 1순위 — data/dawn-contests.json 을 읽는 유일한 창구(2026-12-16 대표 지시 #42863·#42879).
#   이 모듈이 없거나 파일이 비어 있으면 배정은 예전 그대로 돌아간다(공모전 없이도 회차는 멈추지 않는다).
try:
    import dawn_contests as DC
except Exception:                                            # noqa: BLE001
    DC = None

# 🏆 공모전 집중 모드 (2026-12-16 #43238·#43256·#43281·#43292) — 켜져 있으면
#   100선 일반 일거리(블로그·전자책·쿠팡·제휴)는 배정하지 않고 공모전 카드만 맨 앞에 놓는다.
try:
    import focus_mode as FM
except Exception:                                            # noqa: BLE001
    FM = None


def focus_on() -> bool:
    try:
        return bool(FM and FM.active())
    except Exception:                                        # noqa: BLE001
        return False

APP_ORDER = ["daebbang", "faith", "nighthawk", "dawn", "world", "captain", "donjul"]
# 캡틴·돈줄스캐너·세계는 분업 40건(4분야) 밖이다 — field_budget 의 상한을 건드리지 않는다.
#   2026-12-17 #46716: 세계(글로벌클리너, 65)를 일거리 배정에 편입 — 자기 저장소(global-cleaner)에서
#   달러 채널·제휴·랜딩을 돌리는 앱이라 생산 4분야 예산과는 분리한다.
FIELD_OF_APP = {"daebbang": "daebbang", "faith": "faith", "nighthawk": "nighthawk", "dawn": "dawn",
                "world": "", "captain": "", "donjul": ""}
# 앱 안에서 카테고리 → 기존 생산 파이프라인 카테고리(예산·카운팅이 읽는 칸)
FIELD_CATEGORY = {
    "daebbang": {"template": "storefront", "calculator": "storefront", "prompt_pack": "storefront",
                 "asset": "storefront", "pod": "storefront", "membership": "storefront",
                 "ebook": "content", "service": "content"},
    "faith": {"seo_review": "content", "niche_site": "content", "newsletter": "content",
              "web_tool": "content", "lead_magnet": "content", "diagnosis": "content"},
    "nighthawk": {"shorts": "youtube", "longform": "youtube", "music": "youtube",
                  "social_card": "affiliate", "newsletter_push": "affiliate",
                  "affiliate_kr": "coupang", "affiliate_global": "affiliate", "pod_promo": "affiliate"},
    "dawn": {"hackathon": "contest", "bounty": "contest", "design_contest": "contest",
             "video_contest": "contest", "photo_contest": "contest", "grant": "growth",
             "government": "growth", "open_source": "growth", "crowdfunding": "growth",
             "b2b_outreach": "growth"},
    "world": {"affiliate_global": "affiliate", "landing": "storefront", "community": "content",
              "asset": "storefront", "integration": "growth"},
    "captain": {}, "donjul": {},
}
FORBIDDEN_DONJUL = ["매수", "매도", "목표가", "추천주", "수익률 전망", "급등", "급락"]
PERSONAL_WORDS = ["그린마트", "진주면사무소", "온달맛집", "구랑리", "삼호로", "선창길", "서대구로"]
DAILY_TOTAL_EXPECT = 100          # 기본값 — 실제 기대치는 카탈로그의 total/counts 가 이긴다(2026-12-17 #46716로 140선)


# ── 공통 ────────────────────────────────────────────────────────────────────
def now_kst() -> datetime:
    return datetime.now(KST)


def today_str(now: datetime | None = None) -> str:
    return (now or now_kst()).strftime("%Y-%m-%d")


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                            # noqa: BLE001
        return default


def _save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _budget_remaining() -> dict:
    """field_budget 장부를 '읽기만' 해서 분야별 남은 생산 예산을 가져온다(없으면 빈 dict)."""
    doc = _load(BUDGET, {})
    out = {}
    try:
        for key, f in (doc.get("fields") or {}).items():
            out[key] = max(0, int(f.get("limit", 0)) - int(f.get("used", 0)))
    except Exception:                                            # noqa: BLE001
        return {}
    return out


# ── 배정 ────────────────────────────────────────────────────────────────────
def load_catalog() -> dict:
    doc = _load(CATALOG, None)
    if not isinstance(doc, dict) or not doc.get("items"):
        raise SystemExit("[100선] 카탈로그가 없습니다: %s" % CATALOG)
    return doc


def radar_top_ids() -> set:
    """🎯 수익기회 레이더(data/opportunity-radar.json) 상위 항목 — 일반 업무 중 맨 앞에 놓는다.

    2026-12-17 대표 지시 #46781 "상위 건을 우선 큐에 넣는 발굴 루프". 레이더 파일이 없으면 빈 집합.
    """
    try:
        doc = _load(os.path.join(DATA, "opportunity-radar.json"), {}) or {}
        return {str(x) for x in (doc.get("top_ids") or []) if isinstance(x, str)}
    except Exception:                                            # noqa: BLE001
        return set()


def items_of(catalog: dict, app: str) -> list:
    return [x for x in catalog["items"] if x.get("app") == app]


def assignments_for(app: str, items: list, quota: int, start: int) -> tuple[list, int]:
    """start 위치부터 quota 개를 고르고(끝나면 처음으로 감아 돈다) 다음 위치를 돌려준다."""
    n = len(items)
    if n == 0 or quota <= 0:
        return [], start % max(n, 1)
    picked, idx = [], start % n
    for _ in range(min(quota, n)):
        picked.append(items[idx])
        idx = (idx + 1) % n
    return picked, idx


def build_day(day: str, force: bool = False) -> dict:
    catalog = load_catalog()
    state = _load(STATE, {})
    if not isinstance(state, dict) or "apps" not in state:
        state = {"schema": 1, "apps": {}, "history": []}

    existing = _load(DAILY, {})
    if (not force) and isinstance(existing, dict) and existing.get("day") == day and existing.get("by_app"):
        return existing

    remaining = _budget_remaining()
    radar_ids = radar_top_ids()
    by_app, notes, warnings = {}, [], []

    for app in APP_ORDER:
        meta = (catalog.get("apps") or {}).get(app, {})
        items = items_of(catalog, app)
        quota = int(meta.get("daily", 2))
        st = state["apps"].get(app) or {}
        start = int(st.get("next", 0)) if st.get("day") != day else int(st.get("next_day_start", st.get("next", 0)))
        picked, nxt = assignments_for(app, items, quota, start)
        # 🎯 레이더 상위 항목을 먼저 채운다(오늘 몫의 절반까지) — 나머지는 회전(rotation)으로.
        #   "상위 건을 우선 큐에 넣는 발굴 루프"(대표 지시 #46781). 회전 커서는 그대로 전진한다.
        if quota > 0:
            head = [x for x in items if str(x.get("id")) in radar_ids][: max(1, quota // 2)]
            if head:
                have = {str(x.get("id")) for x in head}
                picked = (head + [x for x in picked if str(x.get("id")) not in have])[:quota]

        field = FIELD_OF_APP.get(app, "")
        cap = remaining.get(field) if field else None
        if field and cap is not None and quota > cap + 10:
            warnings.append("%s: 오늘 배정 %d건 > 분야 남은 예산 %d건 — 생산은 예산 안에서만(초과분은 다음 날로)" % (app, quota, cap))

        cards: list = []
        # 🏆 1) 공모전 최우선 — 그 앱이 맡은 1순위 공모전(승인 대기·제작 착수)을 **맨 앞**에 놓는다.
        #    100선 카탈로그의 일반 콘텐츠·블로그·상품보다 항상 먼저다(대표 지시 #42863).
        contest_cards: list = []
        if DC is not None:
            try:
                contest_cards = DC.cards_for_app(app)
            except Exception:                                # noqa: BLE001 - 공모전 파일이 깨져도 배정은 계속
                contest_cards = []
            for c in contest_cards:
                c["priority_tier"] = "contest"
        cards.extend(contest_cards)
        if focus_on():
            # 집중 모드 — 일반 100선 일거리는 '보류'로만 남기고 오늘 배정에는 넣지 않는다.
            picked = []
        # 🎯 레이더 상위 항목을 일반 업무 중 맨 앞으로(공모전 1순위보다는 뒤 — 그 규칙은 그대로).
        if picked:
            picked = sorted(picked, key=lambda x: 0 if str(x.get("id")) in radar_ids else 1)
        # 공모전을 다 만들었으면 '다음 발굴·검증' 카드를 붙여 24시간 파이프가 멈추지 않게 한다.
        if (focus_on() and not contest_cards and FIELD_OF_APP.get(app)):   # 4종(분야 있음)만 발굴 카드를 받는다 — 캡틴·돈줄스캐너는 이 분업 밖
            cards.append({
                "id": "contest-scout-" + app, "title": "🏆 다음 공모전 발굴·요강 검증",
                "category": "scout", "field_category": "contest",
                "revenue_model": "공모전 상금", "unit_price_or_commission": "공고별 상이",
                "daily_action": ("위비티·씽굿·콘테스트코리아·올콘·K-Startup·기업마당·소통24 + Devpost·Kaggle·"
                                 "Lablab.ai·DoraHacks·DrivenData·Zindi·HeroX·Challenge.gov 에서 0원·권리비양도 "
                                 "후보 3건을 찾아 요강 원문 확인 → data/dawn-contests.json(candidate)에 저장"),
                "needs_signup": "없음", "verify": "공고 원문 URL·마감·상금·권리 조항",
                "risk": "확인 안 된 값 기재 금지 · 권리 양도형 제외",
                "source": "https://wewinjps.github.io/nighthawk-command/#view-contests",
                "priority_tier": "contest", "priority_rank": 2,
                "app": app, "app_label": meta.get("name", app),
                "status": "scout", "status_label": "다음 발굴·요강 검증",
                "approval_required": True, "approved": False,
                "deadline_iso": "", "d_day": "상시", "assigned_to": [app],
                "packet": "", "artifact": "",
                "next_action": "후보 3건 원문 확인 → candidate 로 저장 → 확인 끝난 건만 승격",
                "note": "승인 전 제출·발송·게시 금지(자동화 차단)",
            })
        for x in picked:
            cat = x.get("category", "")
            cards.append({
                "id": x["id"], "title": x["title"], "category": cat,
                "field_category": (FIELD_CATEGORY.get(app) or {}).get(cat, ""),
                "revenue_model": x.get("revenue_model", ""),
                "unit_price_or_commission": x.get("unit_price_or_commission", ""),
                "daily_action": x.get("daily_action", ""),
                "needs_signup": x.get("needs_signup", ""),
                "verify": x.get("verify", ""),
                "risk": x.get("risk", ""),
                "source": x.get("source", ""),
            })
        by_app[app] = {
            "key": app, "name": meta.get("name", app), "emoji": meta.get("emoji", ""),
            "role": meta.get("role", ""), "daily": quota, "catalog_count": len(items),
            "assigned_ids": [c["id"] for c in cards], "assigned": len(cards), "items": cards,
            # 🏆 공모전 1순위 블록 — 화면이 이 값만 보고 '맨 앞 공모전'을 표시한다.
            "contest_first": len(contest_cards) + sum(
                1 for c in cards if c.get("priority_tier") == "contest" and c not in contest_cards),
            "contest_ids": [c["id"] for c in contest_cards],
            "contest_awaiting_approval": sum(1 for c in contest_cards if c.get("status") == "completed_awaiting_approval"),
            "contest_top": (contest_cards[0] if contest_cards else None),
            "radar_first": sum(1 for c in cards
                               if str(c.get("id")) in radar_ids and c.get("priority_tier") != "contest"),
            "field_budget_remaining": cap,
            "needs_external": [c["id"] for c in cards if c["needs_signup"] in ("승인심사", "본인인증")],
        }
        state["apps"][app] = {"day": day, "next": nxt, "assigned": [c["id"] for c in cards],
                             "cursor_before": start}

    total = sum(v["assigned"] for v in by_app.values())
    contest_n = sum(v.get("contest_first", 0) for v in by_app.values())
    doc = {
        "schema": 2,
        "day": day,
        "generated_at": now_kst().isoformat(timespec="seconds"),
        "source": "data/revenue-100-catalog.json",
        "rule": ("이 파일은 '오늘 할 일(assigned)'이다. 실적(produced/published)은 app_count.py·results-ledger 가 각자 센다. "
                 "맨 앞 priority_rank=1 카드는 data/dawn-contests.json 의 공모전이며 승인 전 제출·발송·게시 금지."),
        "priority_source": "data/dawn-contests.json",
        "priority_rule": "completed_awaiting_approval → ready_for_creation 순 1순위(일반 콘텐츠·블로그·상품보다 먼저)",
        "totals": {"assigned": total, "catalog": len(catalog["items"]),
                   "apps": len(by_app), "needs_external": sum(len(v["needs_external"]) for v in by_app.values()),
                   "contests": contest_n,
                   "radar_first": sum(int(v.get("radar_first") or 0) for v in by_app.values())},
        "radar_source": "data/opportunity-radar.json",
        "radar_rule": "🎯 레이더 상위 항목은 일반 업무 중 맨 앞(공모전 1순위보다는 뒤) — 대표 지시 #46781",
        "by_app": by_app,
        "focus": ({"contest_only": True, "banner": FM.banner() if FM else "", "general_items_paused": True}
                  if focus_on() else {"contest_only": False}),
        "warnings": warnings,
        "notes": notes,
        "day_index": next_day_index(state, day),
    }

    hist = [h for h in state.get("history", []) if h.get("day") != day]
    hist.append({"day": day, "assigned": {k: v["assigned_ids"] for k, v in by_app.items()},
                 "at": doc["generated_at"]})
    state["history"] = hist[-60:]
    state["last_day"] = day

    _save(DAILY, doc)
    _save(STATE, state)
    write_markdown(doc)
    return doc


def next_day_index(state: dict, day: str) -> int:
    days = [h.get("day") for h in state.get("history", []) if h.get("day")]
    try:
        return sorted(set(days + [day])).index(day) + 1
    except ValueError:
        return len(days)


# ── 사람이 읽는 오늘의 배정표 ───────────────────────────────────────────────
def write_markdown(doc: dict) -> str:
    os.makedirs(MD_DIR, exist_ok=True)
    path = os.path.join(MD_DIR, "daily-%s.md" % doc["day"])
    lines = ["# 6종 신규 수익 100선 — %s 오늘의 일거리" % doc["day"], "",
             "> 배정 %d건 · 6종 · 외부 가입/승인 필요 %d건 · 🏆 공모전 1순위 %d건 · 🎯 레이더 우선 %d건 · 생성 %s"
             % (doc["totals"]["assigned"], doc["totals"]["needs_external"],
                doc["totals"].get("contests", 0), doc["totals"].get("radar_first", 0), doc["generated_at"]),
             "> 이 표는 **할 일**이다. 실적은 각 앱이 자기 장부(app-count·results-ledger)로 센다.", ""]
    # 🏆 최우선 1순위 — 공모전은 일반 콘텐츠보다 먼저 읽히도록 맨 위에 따로 세운다.
    if doc["totals"].get("contests"):
        lines += ["## 🏆 최우선 1순위 — 담당 공모전 (일반 콘텐츠보다 먼저)", "",
                  "> 완성본·초안까지만 만든다. **대표 승인 전 제출·메일 발송·SNS 게시 금지.**", ""]
        for app in APP_ORDER:
            b = doc["by_app"].get(app) or {}
            if not b.get("contest_first"):
                continue
            lines.append("### %s %s — 공모전 %d건" % (b.get("emoji", ""), b.get("name", app), b["contest_first"]))
            lines.append("")
            for c in (b.get("items") or []):
                if c.get("priority_tier") != "contest":
                    continue
                lines.append("- **1순위** %s — %s" % (c["d_day"], c["title"]))
                lines.append("  - 상태: %s · 상금 %s" % (c["status_label"], c["unit_price_or_commission"]))
                lines.append("  - 오늘: %s" % c["daily_action"])
                lines.append("  - 다음: %s (승인 전 제출 금지)" % c["next_action"])
            lines.append("")
    for app in APP_ORDER:
        b = doc["by_app"].get(app)
        if not b:
            continue
        lines.append("## %s %s — %d건 (카탈로그 %d건 · 오늘 몫 %d%s)" %
                     (b["emoji"], b["name"], b["assigned"], b["catalog_count"], b["daily"],
                      " · 🏆 공모전 %d" % b["contest_first"] if b.get("contest_first") else ""))
        lines.append("")
        for c in b["items"]:
            if c.get("priority_tier") == "contest":
                continue                    # 공모전은 맨 위 전용 절에서 이미 보여줬다
            ext = "" if c["needs_signup"] in ("없음", "무료가입") else " · ⚠ 외부 %s" % c["needs_signup"]
            lines.append("- **%s** %s" % (c["id"], c["title"]))
            lines.append("  - 수익: %s / %s" % (c["revenue_model"], c["unit_price_or_commission"]))
            lines.append("  - 오늘: %s%s" % (c["daily_action"], ext))
        lines.append("")
    if doc.get("warnings"):
        lines.append("## 주의")
        for w in doc["warnings"]:
            lines.append("- %s" % w)
        lines.append("")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


# ── 검사 ────────────────────────────────────────────────────────────────────
def verify(day: str | None = None) -> int:
    cat = load_catalog()
    problems = []
    items = cat.get("items", [])
    expect_total = int(cat.get("total") or DAILY_TOTAL_EXPECT)
    if len(items) != expect_total:
        problems.append("카탈로그 %d건(기대 %d건)" % (len(items), expect_total))
    ids = [x.get("id") for x in items]
    if len(set(ids)) != len(ids):
        problems.append("id 중복 %d건" % (len(ids) - len(set(ids))))
    got = {a: sum(1 for x in items if x.get("app") == a) for a in APP_ORDER}
    # 기대 건수는 카탈로그 자신의 apps[].count 와 counts 를 기준으로 본다(코드에 숫자를 적지 않는다).
    want = {a: int(((cat.get("apps") or {}).get(a) or {}).get("count") or got.get(a, 0)) for a in APP_ORDER}
    if got != want:
        problems.append("앱별 건수 불일치: %s (기대 %s)" % (got, want))
    for x in items:
        for k in ("id", "app", "title", "category", "revenue_model",
                  "unit_price_or_commission", "daily_action", "zero_cost_verified"):
            if x.get(k) in (None, ""):
                problems.append("%s: 필드 %s 비어 있음" % (x.get("id"), k))
        text = " ".join(str(x.get(k, "")) for k in ("title", "category", "revenue_model",
                                                    "unit_price_or_commission", "daily_action"))
        if x.get("app") == "donjul":
            hit = [w for w in FORBIDDEN_DONJUL if w in text]
            if hit:
                problems.append("%s: 돈줄스캐너 금지어 %s" % (x.get("id"), hit))
        if x.get("zero_cost_verified") is not True:
            problems.append("%s: 0원 진입 미확인" % x.get("id"))
        pers = [w for w in PERSONAL_WORDS if w in text]
        if pers:
            problems.append("%s: 개인 생활 단어 %s" % (x.get("id"), pers))

    daily = _load(DAILY, {})
    if daily and (day is None or daily.get("day") == day):
        seen = []
        for app, b in (daily.get("by_app") or {}).items():
            if b.get("assigned", 0) != len(b.get("items", [])):
                problems.append("%s: assigned 수와 items 수 불일치" % app)
            # 🏆 공모전 1순위 카드는 분야 예산(오늘 몫) 밖의 추가 배정이다 — 상한 검사에서 빼고 따로 본다.
            items_of_app = b.get("items") or []
            contest_n = sum(1 for c in items_of_app if c.get("priority_tier") == "contest")
            if contest_n and (items_of_app[0] if items_of_app else {}).get("priority_tier") != "contest":
                problems.append("%s: 공모전이 by_app 맨 앞이 아닙니다" % app)
            if b.get("contest_first", 0) != contest_n:
                problems.append("%s: contest_first(%s) 와 공모전 카드 수(%d) 불일치"
                                % (app, b.get("contest_first"), contest_n))
            if b.get("assigned", 0) - contest_n > int((cat.get("apps", {}).get(app, {}) or {}).get("daily", 0)) + 0:
                problems.append("%s: 오늘 몫 초과 배정" % app)
            seen += [c.get("id") for c in items_of_app if c.get("priority_tier") != "contest"]
        if len(set(seen)) != len(seen):
            problems.append("같은 항목이 두 앱에 중복 배정")

    # 🏆 공모전 배정이 실제로 살아 있는가 — 파일이 있는데 한 건도 안 잡히면 연결이 끊긴 것이다.
    if DC is not None:
        try:
            want = DC.counts()
            got_n = sum((b or {}).get("contest_first", 0) for b in (daily.get("by_app") or {}).values()) if daily else 0
            if want.get("priority", 0) > 0 and got_n == 0:
                problems.append("공모전 1순위 %d건이 있는데 배정표에 0건 — 연결 끊김" % want["priority"])
            for p in DC.load().get("items", []):
                if (p.get("approval_required") is True and DC.submit_locked(p)
                        and DC.external_action_allowed({**p, "category": "contest"})[0]):
                    problems.append("%s: 승인 전인데 외부 행동 허용(잠금 실패)" % p.get("id"))
        except Exception as exc:                             # noqa: BLE001
            problems.append("공모전 검사 실패: %s" % exc)

    print("[100선 검증] 카탈로그 %d건 · 배정 %s" % (len(items), (daily or {}).get("day", "-")))
    if problems:
        for p in problems:
            print("  ✗ %s" % p)
        return 1
    print("  ✓ 건수(%s) · id 중복 0 · 0원 진입 100%% · 돈줄 금지어 0 · 개인정보 단어 0 · 배정 상한 준수"
          " · 🏆 공모전 1순위 맨 앞 · 승인 잠금 유지" % "/".join(str(got.get(a, 0)) for a in APP_ORDER))
    return 0


def status_text(doc: dict | None = None) -> str:
    doc = doc or _load(DAILY, {})
    if not doc:
        return "[100선] 아직 배정된 날이 없습니다. --dispatch 로 오늘 배정을 만드세요."
    out = ["📅 %s — 6종 신규 수익 100선 배정 %d건" % (doc.get("day"), doc.get("totals", {}).get("assigned", 0))]
    if doc.get("totals", {}).get("contests"):
        out.append("  🏆 공모전 1순위 %d건 — 앱별 맨 앞(승인 전 제출 금지)" % doc["totals"]["contests"])
    for app in APP_ORDER:
        b = (doc.get("by_app") or {}).get(app)
        if not b:
            continue
        ext = b.get("needs_external") or []
        out.append("  %s %-6s %2d/%d건%s%s" % (b.get("emoji", ""), b.get("name", app), b.get("assigned", 0),
                                            b.get("daily", 0), " · 🏆 %d" % b["contest_first"] if b.get("contest_first") else "",
                                            " · 외부 %d건" % len(ext) if ext else ""))
        top = b.get("contest_top") or {}
        if top:
            out.append("       → 맨 앞: %s %s [%s]" % (top.get("d_day", ""),
                                                    str(top.get("title") or "")[:34],
                                                    top.get("status_label", "")))
    for w in doc.get("warnings") or []:
        out.append("  ⚠ %s" % w)
    return "\n".join(out)


def app_detail(doc: dict, app: str) -> str:
    b = (doc.get("by_app") or {}).get(app)
    if not b:
        return "그런 앱이 없습니다: %s (가능: %s)" % (app, ", ".join(APP_ORDER))
    out = ["%s %s — 오늘 %d건 / 카탈로그 %d건" % (b.get("emoji", ""), b.get("name", app),
                                              b.get("assigned", 0), b.get("catalog_count", 0))]
    if b.get("contest_first"):
        out.append("  🏆 공모전 1순위 %d건 (일반 콘텐츠보다 먼저 · 대표 승인 전 제출 금지)" % b["contest_first"])
    for c in b.get("items", []):
        mark = "🏆 " if c.get("priority_tier") == "contest" else ""
        out.append("  · %s%s %s" % (mark, c["id"], c["title"]))
        out.append("    할 일: %s" % c["daily_action"])
        out.append("    수익: %s (%s)" % (c["revenue_model"], c["unit_price_or_commission"]))
        if c.get("priority_tier") == "contest":
            out.append("    상태: %s · %s · 다음: %s" % (c.get("status_label", ""), c.get("d_day", ""),
                                                    c.get("next_action", "")))
        if c.get("needs_signup") not in ("없음", "무료가입"):
            out.append("    외부: %s / 확인: %s" % (c["needs_signup"], c["verify"]))
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="6종 신규 수익 100선 데일리 배정기")
    ap.add_argument("--day", default="", help="YYYY-MM-DD (기본: 오늘 KST)")
    ap.add_argument("--force", action="store_true", help="오늘 배정을 다시 계산")
    ap.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 배정만 확인")
    ap.add_argument("--status", action="store_true", help="저장된 오늘 배정 요약")
    ap.add_argument("--app", default="", help="한 앱만 자세히(daebbang·faith·nighthawk·dawn·captain·donjul)")
    ap.add_argument("--verify", action="store_true", help="무결성 검사(위반 시 exit 1)")
    ap.add_argument("--json", action="store_true", help="배정 결과를 JSON 으로 출력")
    args = ap.parse_args()

    day = args.day or today_str()

    if args.verify:
        return verify(day)

    if args.status and not args.force:
        print(status_text())
        return 0

    if args.dry_run:
        cat = load_catalog()
        state = _load(STATE, {})
        for app in APP_ORDER:
            meta = (cat.get("apps") or {}).get(app, {})
            items = items_of(cat, app)
            st = (state.get("apps") or {}).get(app) or {}
            start = int(st.get("next", 0)) if st.get("day") != day else int(st.get("next_day_start", st.get("next", 0)))
            picked, _ = assignments_for(app, items, int(meta.get("daily", 2)), start)
            print("%s %s %d건: %s" % (meta.get("emoji", ""), meta.get("name", app), len(picked),
                                      ", ".join(x["id"] for x in picked)))
        print("[dry-run] 파일을 쓰지 않았습니다.")
        return 0

    doc = build_day(day, force=args.force)
    if args.json:
        print(json.dumps(doc, ensure_ascii=False, indent=1))
    elif args.app:
        print(app_detail(doc, args.app))
    else:
        print(status_text(doc))
        print("\n배정표: data/revenue-100/daily-%s.md" % day)
    return 0


if __name__ == "__main__":
    sys.exit(main())
