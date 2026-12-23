#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🏆 Winner·Rewrite 감사 — 실측(조회·클릭·주문·커미션)만으로 승자/숙성/개선을 가른다.

2026-12-24 대표 지시(08:08·08:11)
  · 최상위 성공지표는 퍼널 단계로만 집계한다:
      TRAFFIC → CLICK → CHECKOUT → PAID → PAYOUT → REVENUE_CONFIRMED → NET_PROFIT
    상품수·등록수·작업수·단순조회수는 승자 판정에 쓰지 않는다 — REVENUE_CONFIRMED 만 WINNER(현재 0건 정직 표기).
  · "지금 당장 유입 없다고 포기하지 마라 — 꾸준히 해야 빛을 본다"
    → 업로드 7일 미만의 0뷰를 성급히 실패로 올리지 않는다.
      · 숙성 중            : WARMING_UP (유튜브 14일 · 블로그/전자책 30일)
      · 옛 0뷰 제목 패턴   : OPTIMIZE_AND_CONTINUE (제목·훅 개선 테스트 + 계속 누적)
      · 숙성 끝에도 0      : REWRITE_NEEDED
      · 조회는 있으나 매출 0 : TRAFFIC_PROVEN (승자 아님 — 클릭·주문·커미션으로만 판정)

원칙
  · 0원 · 외부 API 없음 · 저장소 공개 JSON 만 읽는다.
  · 숫자를 지어내지 않는다 — 없는 값은 None/0 그대로.

사용
    python3 scripts/winner_audit.py            # 요약
    python3 scripts/winner_audit.py --json     # data/winner-audit.json 저장
"""
from __future__ import annotations

import argparse
import json
import os
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT_PATH = os.path.join(DATA, "winner-audit.json")
KST = timezone(timedelta(hours=9))

MATURITY_DAYS = {"youtube": 14, "shorts": 14, "reels": 14, "blog": 30, "ebook": 30, "product": 30}
DEFAULT_MATURITY_DAYS = 14

FUNNEL_STAGES = ("TRAFFIC", "CLICK", "CHECKOUT", "PAID", "PAYOUT", "REVENUE_CONFIRMED", "NET_PROFIT")
FUNNEL_RULE = ("REVENUE_CONFIRMED 만 WINNER — 상품수·등록수·작업수·단순조회수는 승자 판정에 쓰지 않는다 "
               "(현재 REVENUE_CONFIRMED 0건 정직 표기)")

# 2026-12-24 폐기한 0뷰 제목 패턴 — 이 패턴이 붙은 영상은 숙성 중이라도 제목 개선 테스트 대상
LEGACY_ZERO_VIEW_RE = re.compile(r"\(AI활용\)|👆\s*<?\d+번>?\s*검색\s*👆")


def now() -> datetime:
    return datetime.now(KST)


def _load(name: str, default=None):
    p = name if os.path.isabs(name) else os.path.join(DATA, name)
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def _save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _parse_dt(s) -> datetime | None:
    t = str(s or "").strip()
    if not t:
        return None
    try:
        dt = datetime.fromisoformat(t.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt.astimezone(KST)
    except Exception:                                        # noqa: BLE001
        return None


def age_days(published_at, now_dt: datetime | None = None) -> int | None:
    dt = _parse_dt(published_at)
    if dt is None:
        return None
    return max(0, int(((now_dt or now()) - dt).total_seconds() // 86400))


def classify(views, likes, age: int | None, *, revenue_confirmed: bool = False,
             title: str = "", maturity: int = DEFAULT_MATURITY_DAYS) -> dict:
    """한 자산의 판정 — 승자 판정은 REVENUE_CONFIRMED 만."""
    legacy = bool(LEGACY_ZERO_VIEW_RE.search(str(title or "")))
    if revenue_confirmed:
        return {"verdict": "WINNER", "stage": "REVENUE_CONFIRMED", "maturity_days": maturity, "legacy_title": legacy,
                "why": "실매출(REVENUE_CONFIRMED) 확인 — 승자"}
    if views is None:
        return {"verdict": "UNMEASURED", "stage": "", "maturity_days": maturity, "legacy_title": legacy,
                "why": "조회 실측 없음"}
    if int(views) > 0:
        return {"verdict": "TRAFFIC_PROVEN", "stage": "TRAFFIC", "maturity_days": maturity, "legacy_title": legacy,
                "why": f"조회 {int(views):,}회 — 반응은 있으나 매출 0(승자 아님 · 클릭·주문으로만 판정)"}
    # views == 0
    if age is not None and age < 7:
        if legacy:
            return {"verdict": "OPTIMIZE_AND_CONTINUE", "stage": "TRAFFIC", "maturity_days": maturity,
                    "legacy_title": True,
                    "why": f"업로드 {age}일 차 0뷰 — 옛 0뷰 제목 패턴. 실패 아님: 제목·훅 개선 테스트 + 꾸준 누적"}
        return {"verdict": "WARMING_UP", "stage": "TRAFFIC", "maturity_days": maturity, "legacy_title": False,
                "why": f"업로드 {age}일 차 0뷰 — 숙성 중(최소 {maturity}일) · 꾸준 누적"}
    if age is not None and age < maturity:
        if legacy:
            return {"verdict": "OPTIMIZE_AND_CONTINUE", "stage": "TRAFFIC", "maturity_days": maturity,
                    "legacy_title": True,
                    "why": f"업로드 {age}일 차 0뷰(숙성 {maturity}일 미만) — 제목·훅 개선 테스트 + 꾸준 누적"}
        return {"verdict": "WARMING_UP", "stage": "TRAFFIC", "maturity_days": maturity, "legacy_title": False,
                "why": f"업로드 {age}일 차 0뷰 — 숙성 중(최소 {maturity}일) · 꾸준 누적"}
    return {"verdict": "REWRITE_NEEDED", "stage": "TRAFFIC", "maturity_days": maturity, "legacy_title": legacy,
            "why": f"업로드 {age if age is not None else '?'}일 경과(숙성 {maturity}일 초과)에도 0뷰 — 리라이트 필요"}


def build(now_dt: datetime | None = None, repo_root: str | None = None) -> dict:
    now_dt = now_dt or now()
    stats = _load(os.path.join(repo_root, "data", "viral-reels-channel-stats.json") if repo_root else "viral-reels-channel-stats.json", {}) or {}
    cdb = _load(os.path.join(repo_root, "data", "coupang-revenue-db.json") if repo_root else "coupang-revenue-db.json", {}) or {}
    rows = [r for r in (stats.get("rows") or []) if isinstance(r, dict)]
    totals = cdb.get("totals") or {}

    # ── 퍼널: 저장소 실측값만 ───────────────────────────────────────────────
    yt_rows = [r for r in rows if str(r.get("platform") or "") == "youtube" and r.get("views") is not None]
    total_views = sum(int(r.get("views") or 0) for r in yt_rows)
    link_clicks = int(totals.get("link_clicks") or 0)
    actual_clicks = int(totals.get("actual_clicks") or 0)
    orders = int(totals.get("orders") or 0) + int(totals.get("actual_orders") or 0)
    commission = int(totals.get("actual_commission_krw") or 0)
    net_rev = int(totals.get("net_revenue_krw") or 0)
    funnel_values = {
        "TRAFFIC": total_views,
        "CLICK": link_clicks + actual_clicks,
        "CHECKOUT": int(totals.get("coupang_clicks") or 0),
        "PAID": orders,
        "PAYOUT": commission,
        "REVENUE_CONFIRMED": net_rev,
        "NET_PROFIT": net_rev,        # api·광고·제작비 실측 0원(0원 원칙) — 비용이 생기면 차감
    }
    funnel = [{"stage": s, "value": int(funnel_values[s]),
               "passed": bool(funnel_values[s] > 0) if s != "TRAFFIC" else bool(total_views > 0),
               "note": FUNNEL_RULE if s == "REVENUE_CONFIRMED" else ""}
              for s in FUNNEL_STAGES]
    revenue_confirmed = net_rev > 0

    # ── 자산별 판정 ─────────────────────────────────────────────────────────
    assets = []
    channel_agg: dict[str, dict] = defaultdict(lambda: {"assets": 0, "views": 0, "likes": 0, "max_views": 0,
                                                         "top_title": "", "top_url": "", "video_id": ""})
    for r in rows:
        if str(r.get("platform") or "") != "youtube" or r.get("views") is None:
            continue
        ch = str(r.get("channel") or "youtube")
        views = int(r.get("views") or 0)
        likes = int(r.get("likes") or 0) if r.get("likes") is not None else None
        age = age_days(r.get("published_at"), now_dt)
        title = str(r.get("title") or "")
        c = classify(views, likes, age, revenue_confirmed=False, title=title, maturity=MATURITY_DAYS["youtube"])
        a = {"channel": ch, "channel_name": r.get("channel_name") or ch, "video_id": r.get("video_id") or "",
             "title": title, "views": views, "likes": likes, "age_days": age,
             "published_at": r.get("published_at") or "", "url": r.get("url") or "", **c}
        assets.append(a)
        g = channel_agg[ch]
        g["assets"] += 1
        g["views"] += views
        g["likes"] += int(likes or 0)
        if views > g["max_views"]:
            g.update({"max_views": views, "top_title": title, "top_url": r.get("url") or "",
                      "video_id": r.get("video_id") or ""})

    channel_rollups = []
    for ch, g in sorted(channel_agg.items(), key=lambda kv: -kv[1]["views"]):
        channel_rollups.append({"channel": ch, **g})

    by_verdict: dict[str, list[dict]] = defaultdict(list)
    for a in assets:
        by_verdict[a["verdict"]].append(a)

    def _brief(a: dict) -> dict:
        return {k: a[k] for k in ("channel", "video_id", "title", "views", "likes", "age_days",
                                  "published_at", "url", "verdict", "why", "legacy_title")}

    traffic_top = sorted(by_verdict.get("TRAFFIC_PROVEN", []), key=lambda x: -int(x.get("views") or 0))[:8]

    # ── 쿠팡 릴스(#01~) 감사 — 업로드본 상태는 sns-omnibus-coupang-reels.json 이 기록 ──
    reels_state = _load(os.path.join(repo_root, "data", "sns-omnibus-coupang-reels.json") if repo_root else "sns-omnibus-coupang-reels.json", {}) or {}
    by_vid = {a["video_id"]: a for a in assets if a.get("video_id")}
    coupang_reels = []
    for ch_key in ("youtube", "instagram"):
        done = ((reels_state.get("channels") or {}).get(ch_key) or {}).get("done") or {}
        for no, rec in sorted(done.items(), key=lambda kv: int(kv[0])):
            if not rec.get("ok"):
                continue
            vid = str(rec.get("video_id") or "")
            a = by_vid.get(vid) if ch_key == "youtube" else None
            if a is not None:
                coupang_reels.append({"channel": ch_key, "no": int(no), "url": rec.get("url") or "",
                                      "title": a["title"], "views": a["views"], "age_days": a["age_days"],
                                      "verdict": a["verdict"], "why": a["why"]})
            else:
                coupang_reels.append({"channel": ch_key, "no": int(no), "url": rec.get("url") or "",
                                      "title": rec.get("title") or "", "views": None, "age_days": None,
                                      "verdict": "UNMEASURED" if ch_key == "instagram" else "UNMEASURED",
                                      "why": ("인스타 조회 실측 없음" if ch_key == "instagram" else "통계 매칭 없음")})

    counts = {v: len(by_verdict.get(v, [])) for v in
              ("WINNER", "TRAFFIC_PROVEN", "OPTIMIZE_AND_CONTINUE", "WARMING_UP", "REWRITE_NEEDED", "UNMEASURED")}
    return {
        "schema": 1, "rule_version": "2026-12-24", "generated_at": now_dt.isoformat(timespec="seconds"),
        "day": now_dt.strftime("%Y-%m-%d"),
        "funnel_rule": FUNNEL_RULE,
        "maturity_days": MATURITY_DAYS,
        "funnel": funnel,
        "actual": {"views": total_views, "link_clicks": link_clicks + actual_clicks,
                   "orders": orders, "actual_commission_krw": commission, "net_revenue_krw": net_rev},
        "revenue_confirmed": bool(revenue_confirmed),
        "revenue_confirmed_count": 1 if revenue_confirmed else 0,
        "winner_count": 1 if revenue_confirmed else 0,
        "winners": [],
        "counts": counts,
        "channel_rollups": channel_rollups,
        "traffic_proven_top": [_brief(a) for a in traffic_top],
        "optimize_and_continue": [_brief(a) for a in by_verdict.get("OPTIMIZE_AND_CONTINUE", [])],
        "warming_up_count": counts["WARMING_UP"],
        "rewrite_needed": [_brief(a) for a in by_verdict.get("REWRITE_NEEDED", [])],
        "coupang_reels": coupang_reels,
        "source": "data/viral-reels-channel-stats.json · data/coupang-revenue-db.json · data/sns-omnibus-coupang-reels.json",
    }


def status_text(a: dict | None = None) -> str:
    a = a if isinstance(a, dict) else build()
    lines = [f"🏆 Winner 감사 — {a['day']} · WINNER(REVENUE_CONFIRMED) {a['winner_count']}건 · 실매출 {a['actual']['net_revenue_krw']:,}원",
             "   퍼널: " + " → ".join(f"{f['stage']} {f['value']:,}" for f in a["funnel"]),
             "   판정: " + " · ".join(f"{k} {v}" for k, v in a["counts"].items())]
    for c in a["channel_rollups"][:6]:
        lines.append(f"   · {c['channel']:<18} {c['assets']:>2}편 · 조회 {c['views']:>5,} · 좋아요 {c['likes']:>3} · 최고 {c['max_views']:,}회")
    for r in a["coupang_reels"]:
        lines.append(f"   · 쿠팡릴스 {r['channel']} #{r['no']:02d} 조회 {r['views']} → {r['verdict']}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Winner·Rewrite 감사(실측 기준)")
    ap.add_argument("--json", action="store_true", help="data/winner-audit.json 저장")
    a = ap.parse_args()
    r = build()
    if a.json:
        _save(OUT_PATH, r)
        print(f"[winner-audit] {OUT_PATH} 갱신 — winner {r['winner_count']} · optimize {r['counts']['OPTIMIZE_AND_CONTINUE']} · rewrite {r['counts']['REWRITE_NEEDED']}")
    print(status_text(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
