#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""주체별 실적 원장(Performance Ledger) — '이전 한 일'과 '오늘 한 일'을 끊지 않고 쌓는다.

왜 필요한가(2026-12-14 대표 지시)
  \"실적도 따로 보고하게해. 다 오늘부터 정비하는걸 기존데이터합계에 쌓으면서 이전한일/오늘한일 보고공간\"
  → 지금까지의 누적 실적(2026-12-14 이전)을 **절대 0으로 초기화하지 않고** 그대로 기준선(baseline)으로
    얼려 두고, 2026-12-14부터 정비·실행되는 실적을 그 위에 계속 더한다.
    총 누적 = baseline(이전) + since(오늘부터). 두 값을 한 파일에서 따로 보여 준다.

무엇을 세는가 — 실제 기록만(지어내지 않는다)
  생산   data/daily-reports/*.json 의 totals.produced(그날 만든 카드 수)
  라이브 data/live-published.json 의 배포 페이지(웹툴·가이드·POP·SEO·외부)
  게시   data/platform-rate-guard.json · social-publish.json · social-crosspost.json ·
         pending-publish.json(완료분) · daily-reports 의 '게시·배포·업로드'
  접수   daily-reports 의 '제출·접수'(공모전·지원사업 — 접수는 캡틴 기획·피클 실행)
  응모   data/survey-radar-submitted.json(0원 이벤트 실제 응모 이력)
  완제품 data/deliverables.json(회차 완제품 파일)
  완료   위에 안 걸리는 실제 완료 작업(daily-reports 의 나머지)

누구 실적으로 세는가
  · 게시물은 **채널 소유 주체**(platform_rate_guard.OWNER) — 한 채널은 한 주체만 쓴다.
  · 생산·라이브·완제품은 만든 주체(새벽), 접수는 캡틴, 응모는 새벽.
  · 기록에 actor=\"나이트\" 로 적힌 것은 새벽엔진 무인 회차(화면 표기 새벽)라서 새벽으로 옮긴다.
    actor=\"캡틴\" 도 화면 표기 믿음으로 옮긴다(두 앱이 같은 파일을 쓰기 때문에 이름이 다르다).

사용
    python3 scripts/performance_ledger.py            # 계산 → data/performance.json (기준선은 처음 한 번만 얼림)
    python3 scripts/performance_ledger.py --status   # 주체별 이전/오늘 표
    python3 scripts/performance_ledger.py --json     # 파일만 갱신
    python3 scripts/performance_ledger.py --reset-baseline --yes-really   # 기준선 다시 얼리기(대표 확인용)
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "performance.json")
KST = timezone(timedelta(hours=9))

# 기준선을 끊는 날 — 이 날 이전 기록은 '이전 한 일', 이 날부터는 '오늘 한 일'로 쌓인다.
SINCE = "2026-12-14"

# 2026-12-16 대표 지시: "각자 운영체제로 돌아간다. 카운팅은 각자 한 것을 각자가 체크해라."
#   → 성과 원장도 4분야(대빵·믿음·나이트호크·새벽엔진)로 나눠 센다. 캡틴(상용화)은 분업 제외.
ACTORS = [
    ("daebbang", "대빵", "📦", "전자책 · 명저 완역 · 고단가 문서/템플릿"),
    ("faith", "믿음", "🤖", "블로그 · 웹툴 · SEO/제휴 가이드"),
    ("nighthawk", "나이트호크", "🛰", "영상 · 음원 · 숏폼 · 쿠팡/아마존 제휴"),
    ("dawn", "새벽엔진", "🌅", "글로벌 달러 상품 · 스톡 · 이모티콘 · 공모전/외주"),
]
ACTOR_NAME = {k: n for k, n, _e, _r in ACTORS}
METRICS = ["생산", "라이브", "게시", "접수", "응모", "완제품", "검수", "완료", "수익", "전환"]

# 기록에 적힌 이름 → 4대 주체 (두 앱이 같은 파일을 쓴다: nighthawk 의 나이트=새벽, 캡틴=믿음)
ACTOR_ALIAS = {
    "daebbang": "daebbang", "대빵": "daebbang",
    "faith": "faith", "믿음": "faith",
    "nighthawk": "nighthawk", "night": "nighthawk", "나이트": "nighthawk", "나이트호크": "nighthawk",
    "dawn": "dawn", "새벽": "dawn", "새벽엔진": "dawn", "captain": "dawn", "캡틴": "dawn",
    "pickle": "pickle", "피클": "pickle",
}


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def _save(path, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _owner_map() -> dict:
    """채널 → 주체. platform_rate_guard 가 원본이다(없으면 빈 표)."""
    try:
        import platform_rate_guard as G
        return dict(G.OWNER)
    except Exception:                                        # noqa: BLE001
        return {}


def _chain_map() -> dict:
    """카테고리 → 주체 (data/division.json 의 chain_sectors)."""
    try:
        d = _load(os.path.join(DATA, "division.json"), {}) or {}
        return dict(d.get("chain_sectors") or {})
    except Exception:                                        # noqa: BLE001
        return {}


def _norm_actor(v) -> str:
    return ACTOR_ALIAS.get(str(v or "").strip(), "")


def _day_of(v) -> str:
    s = str(v or "")
    return s[:10] if len(s) >= 10 and s[4] == "-" else ""


def _field_of_cat(cat: str) -> str:
    """카테고리·채널 → 분야(4분야). 매핑 원본은 field_budget 이다(2026-12-16)."""
    try:
        import field_budget as FB
        k = FB.CATEGORY_FIELD.get(str(cat or "")) or FB.OWNER.get(str(cat or ""))
        if k:
            return k
    except Exception:                                        # noqa: BLE001
        pass
    return "dawn"


def _title(text: str) -> str:
    return " ".join(str(text or "").split())[:110]


_NIGHT_WORDS = ("페이스북", "인스타", "틱톡", "핀터레스트", "스레드", "facebook", "instagram", "tiktok", "pinterest", "threads")


def _actor_of_text(text: str, fallback: str = "") -> str:
    t = str(text or "").lower()
    if any(w in t for w in _NIGHT_WORDS):
        return "nighthawk"
    if "공모전" in t or "접수" in t or "지원사업" in t:
        return "dawn"
    if "블로그" in t or "가이드" in t or "seo" in t:
        return "faith"
    return fallback


def collect(now: datetime | None = None) -> tuple[list[dict], dict]:
    """모든 기록에서 실적 이벤트를 모은다. (events, sources) — 숫자는 기록에 있는 것만."""
    now = now or datetime.now(KST)
    owner = _owner_map()
    chain = _chain_map()
    ev: list[dict] = []
    seen_url: set = set()
    seen_key: set = set()
    sources: dict[str, int] = {}

    def add(eid: str, day: str, actor: str, metric: str, title: str = "", url: str = "",
            n: int = 1, src: str = "") -> None:
        if not day or not actor or actor not in ACTOR_NAME or metric not in METRICS or n <= 0:
            return
        u = str(url or "").strip()
        k = f"{day}|{u}" if u else ""
        tk = f"{day}|{actor}|{metric}|{title[:60]}"
        if (u and k in seen_url) or (not u and tk in seen_key):
            return
        if u:
            seen_url.add(k)
        seen_key.add(tk)
        ev.append({"id": eid, "day": day, "actor": actor, "metric": metric,
                   "title": _title(title), "url": u, "n": int(n), "src": src})
        sources[src] = sources.get(src, 0) + 1

    # ① 라이브 배포 페이지
    live = _load(os.path.join(DATA, "live-published.json"), {}) or {}
    for it in (live.get("items") or []):
        if not isinstance(it, dict):
            continue
        ch = str(it.get("channel") or "")
        actor = owner.get(ch) or chain.get(str(it.get("category") or "")) or "dawn"
        add(f"live:{it.get('slug') or it.get('url')}", _day_of(it.get("at")), actor, "라이브",
            it.get("title") or it.get("slug") or "", it.get("url") or "", 1, "live-published")

    # ② 플랫폼 안전 한도 장부(실제로 나간 게시)
    guard = _load(os.path.join(DATA, "platform-rate-guard.json"), {}) or {}
    for day, rows in (guard.get("days") or {}).items():
        if not isinstance(rows, dict):
            continue
        for key, row in rows.items():
            for i in ((row or {}).get("items") or []):
                if not isinstance(i, dict) or i.get("deleted") or i.get("status") == "deleted":
                    continue
                actor = owner.get(str(key)) or "dawn"
                add(f"guard:{day}:{key}:{i.get('id') or i.get('url') or i.get('title')}", day, actor, "게시",
                    i.get("title") or "", i.get("url") or "", 1, "platform-rate-guard")

    # ③ 공식 API 게시 장부(인스타·유튜브·페이스북·스레드)
    for name in ("social-publish.json", "social-crosspost.json"):
        doc = _load(os.path.join(DATA, name), {}) or {}
        for it in (doc.get("items") or []):
            if not isinstance(it, dict) or not it.get("ok") or it.get("deleted"):
                continue
            ch = str(it.get("channel") or "sns")
            add(f"{name}:{it.get('id') or it.get('concept') or it.get('url')}", _day_of(it.get("at")),
                owner.get(ch) or _field_of_cat(ch), "게시", it.get("title") or "", it.get("url") or "", 1, name)

    # ④ 대기열에서 실제로 끝난 건
    queue = _load(os.path.join(DATA, "pending-publish.json"), {}) or {}
    for it in (queue.get("items") or []):
        if not isinstance(it, dict):
            continue
        status = str(it.get("status") or "")
        if not (it.get("url") or "완료" in status or "게시" in status):
            continue
        key = str(it.get("platform_key") or "")
        add(f"queue:{it.get('id')}", _day_of(it.get("done_at") or it.get("posted_at") or it.get("at")),
            owner.get(key) or chain.get(str(it.get("category") or "")) or _field_of_cat(str(it.get("category") or "")), "게시",
            it.get("title") or "", it.get("url") or "", 1, "pending-publish")

    # ⑤ 업무 보고(그날 한 일) — 생산·게시·접수·완료
    for p in sorted(glob.glob(os.path.join(DATA, "daily-reports", "*.json"))):
        rep = _load(p, {}) or {}
        day = str(rep.get("date") or os.path.basename(p)[:10])
        totals = rep.get("totals") or {}
        produced = int(totals.get("produced") or 0)
        if produced:
            add(f"prod:{day}", day, "dawn", "생산", "무인 회차 생산", n=produced, src="daily-reports:prod")
        for x in (rep.get("done") or []):
            if not isinstance(x, dict):
                continue
            status = str(x.get("status") or "")
            text = f"{x.get('bundle') or ''} {x.get('title') or ''}"
            actor = _actor_of_text(text, _norm_actor(x.get("actor")) or "dawn")
            if "제출" in status or "접수" in status:
                metric = "접수"
                actor = "captain" if "공모전" in text or "지원사업" in text else actor
            elif any(w in status for w in ("게시", "배포", "업로드", "등록", "발행")):
                metric = "게시"
            else:
                metric = "완료"
            add(f"rep:{day}:{x.get('key') or x.get('title')}", _day_of(x.get("at")) or day, actor, metric,
                x.get("title") or x.get("key") or "", x.get("link") or "", 1, "daily-reports:done")

    # ⑥ 0원 이벤트 응모 이력
    sub = _load(os.path.join(DATA, "survey-radar-submitted.json"), {}) or {}
    for it in (sub.get("items") or []):
        if not isinstance(it, dict):
            continue
        add(f"survey:{it.get('key') or it.get('title')}", _day_of(it.get("at")), "dawn", "응모",
            it.get("title") or "", "", 1, "survey-radar-submitted")

    # ⑦ 완제품(회차 결과물 파일)
    dl = _load(os.path.join(DATA, "deliverables.json"), {}) or {}
    dday = _day_of(dl.get("generated_at"))
    for f in (dl.get("files") or []):
        if isinstance(f, dict) and f.get("name"):
            add(f"deliv:{dday}:{f.get('name')}", dday, "dawn", "완제품", f.get("name") or "",
                f.get("url") or "", 1, "deliverables")

    # ⑧ 품질 검수(밀음) — quality-gate 는 회차마다 '그날 검수한 수'를 남긴다(하루 1건으로 센다)
    qg = _load(os.path.join(DATA, "quality-gate.json"), {}) or {}
    qday = _day_of(qg.get("updated_at"))
    scored = int((qg.get("counts") or {}).get("scored") or 0)
    if qday and scored:
        add(f"qg:{qday}", qday, "faith", "검수", "품질 게이트 검수(100점 기준)", n=scored, src="quality-gate")

    ev.sort(key=lambda e: (e["day"], e["actor"], e["metric"]))
    return ev, sources


def _blank() -> dict:
    return {k: {m: 0 for m in METRICS} for k, _n, _e, _r in ACTORS}


def _sum(events: list[dict]) -> tuple[dict, dict, dict, int]:
    by_actor = _blank()
    by_metric = {m: 0 for m in METRICS}
    by_day: dict[str, dict] = {}
    total = 0
    for e in events:
        n = int(e.get("n") or 0)
        by_actor[e["actor"]][e["metric"]] += n
        by_metric[e["metric"]] = by_metric.get(e["metric"], 0) + n
        row = by_day.setdefault(e["day"], {})
        row[e["actor"]] = row.get(e["actor"], 0) + n
        total += n
    return by_actor, by_metric, by_day, total


def build(write: bool = True, reset: bool = False, now: datetime | None = None) -> dict:
    now = now or datetime.now(KST)
    events, sources = collect(now)
    old = _load(OUT, {}) or {}
    old_base = old.get("baseline") or {}

    hist = [e for e in events if e["day"] < SINCE]
    new = [e for e in events if e["day"] >= SINCE]

    frozen_at = str(old_base.get("frozen_at") or "")
    if reset or not (old_base.get("by_actor") and frozen_at):
        b_actor, b_metric, b_day, b_total = _sum(hist)
        frozen_at = now.isoformat(timespec="seconds")
        baseline = {"label": f"이전 한 일 — {SINCE} 이전 누적(고정)", "frozen_at": frozen_at,
                    "total": b_total, "by_actor": b_actor, "by_metric": b_metric, "by_day": b_day}
    else:
        # 기준선은 한 번 얼리면 다시 계산하지 않는다 — '기존 누적 합계'가 흔들리면 안 된다.
        baseline = dict(old_base)
        baseline.setdefault("label", f"이전 한 일 — {SINCE} 이전 누적(고정)")

    s_actor, s_metric, s_day, s_total = _sum(new)
    today = now.strftime("%Y-%m-%d")
    t_actor, _tm, _td, t_total = _sum([e for e in new if e["day"] == today])

    tot_actor = _blank()
    for k in tot_actor:
        for m in METRICS:
            tot_actor[k][m] = int((baseline.get("by_actor") or {}).get(k, {}).get(m, 0)) + s_actor[k][m]
    tot_metric = {m: int((baseline.get("by_metric") or {}).get(m, 0)) + s_metric.get(m, 0) for m in METRICS}
    total_all = int(baseline.get("total") or 0) + s_total

    actors = []
    for key, name, emoji, role in ACTORS:
        b = int(sum((baseline.get("by_actor") or {}).get(key, {}).values()) or 0)
        s = int(sum(s_actor[key].values()))
        actors.append({
            "key": key, "name": name, "emoji": emoji, "role": role,
            "baseline": b,
            "baseline_metrics": (baseline.get("by_actor") or {}).get(key) or {m: 0 for m in METRICS},
            "since": s, "since_metrics": s_actor[key], "today": int(sum(t_actor[key].values())),
            "today_metrics": t_actor[key], "total": b + s,
            "total_metrics": tot_actor[key],
            "share": round((b + s) / total_all * 100, 1) if total_all else 0.0,
        })

    doc = {
        "schema": 1,
        "since": SINCE,
        "frozen_at": frozen_at,
        "updated_at": now.isoformat(timespec="seconds"),
        "note": ("총 누적 = 이전 한 일(2026-12-14 이전, 한 번 얼려 고정) + 오늘 한 일(2026-12-14부터). "
                 "기존 데이터는 0으로 초기화하지 않는다. 숫자는 실제 기록(라이브·게시 장부·업무 보고·응모 이력·완제품)에서만 센다."),
        "metrics": METRICS,
        "baseline": baseline,
        "since_block": {"label": f"{SINCE}부터 정비·신규 실적", "total": s_total,
                        "by_actor": s_actor, "by_metric": s_metric, "by_day": dict(sorted(s_day.items())),
                        "today": {"date": today, "total": t_total, "by_actor": t_actor}},
        "total": {"label": "총 누적 합계", "total": total_all, "by_actor": tot_actor, "by_metric": tot_metric},
        "actors": actors,
        "days": dict(sorted({**{d: v for d, v in (baseline.get("by_day") or {}).items()},
                             **{d: v for d, v in s_day.items()}}.items())),
        "sources": sources,
        "counts": {"events": len(events), "baseline_events": len(hist), "since_events": len(new)},
    }
    if write:
        _save(OUT, doc)
    return doc


def status_text(doc: dict) -> str:
    b, s, t = doc.get("baseline") or {}, doc.get("since_block") or {}, doc.get("total") or {}
    lines = [f"📊 주체별 실적 — 총 누적 {t.get('total', 0)}건 "
             f"(이전 {b.get('total', 0)} + 오늘부터 {s.get('total', 0)})",
             f"   기준선 고정 {str(b.get('frozen_at') or '')[:16]} · 오늘({(s.get('today') or {}).get('date')}) "
             f"{(s.get('today') or {}).get('total', 0)}건"]
    for a in doc.get("actors") or []:
        m = " · ".join(f"{k} {v}" for k, v in (a.get("total_metrics") or {}).items() if v)
        lines.append(f"  {a['emoji']} {a['name']:<4} 이전 {a['baseline']:>5} · 오늘부터 {a['since']:>4} · "
                     f"오늘 {a['today']:>3} · 누적 {a['total']:>5} ({a['share']}%)  {m}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="주체별 실적 원장 — 이전/오늘 누적")
    ap.add_argument("--json", action="store_true", help="data/performance.json 갱신")
    ap.add_argument("--status", action="store_true", help="주체별 표 출력")
    ap.add_argument("--reset-baseline", action="store_true", help="기준선을 지금 기록으로 다시 얼린다")
    ap.add_argument("--yes-really", action="store_true", help="--reset-baseline 확인")
    a = ap.parse_args()
    if a.reset_baseline and not a.yes_really:
        print("기준선을 다시 얼리려면 --yes-really 를 함께 쓰세요(기존 누적이 바뀝니다).")
        return 2
    doc = build(write=True, reset=bool(a.reset_baseline and a.yes_really))
    print(status_text(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
