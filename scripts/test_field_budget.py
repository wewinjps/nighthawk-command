#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""4분야 예산 자체 점검 — 하루 생산 상한이 실제로 걸리는지 코드로 확인한다.

2026-12-16 대표 지시("분야별 10건씩 총 40건") → 2026-12-17 대표 지시 #46716("제한을 풀어라")로
  분야당 30건으로 넓어졌다가, 2026-12-18 대표 지시 #49916·#49930("제작과 발매를 동일하게 · 하루 찍어내는
  양이 한계")으로 **분야당 6건(총 24건)·대기열 15건 이상이면 백프레셔**로 조정됐다.
  이 파일은 **지금 코드의 상한이 실제로 걸리는지**를 검사한다(숫자는 field_budget.py 한 곳에서만 온다 — 여기서 다시 적지 않는다).
임시 원장 파일로 돌리므로 실제 오늘 예산(data/field-budget.json)은 건드리지 않는다.

검사 항목
  [1] 분야는 4개(대빵·믿음·나이트호크·새벽엔진)이고 캡틴은 없다
  [2] 회차 계획이 분야당 1건·합계 4건을 넘지 않는다
  [3] 회차를 계속 돌려도 분야당 상한·합계 상한에서 멈춘다
  [4] 채널 소유권이 겹치지 않고 25개 채널이 모두 한 분야에 속한다
  [5] 발행 게이트가 분야당 상한을 넘기면 막는다(field_cap)
  [6] data/division.json 검사(division_labor --validate)가 통과한다
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import field_budget as FB                                       # noqa: E402

FAILS: list[str] = []
KST = timezone(timedelta(hours=9))
PER = FB.DAILY_PER_FIELD                 # 분야당 하루 상한(현재 6 — 원본은 field_budget.py)
TOTAL = FB.FIELDS_TOTAL                  # 하루 합계 상한(현재 24)


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="fieldbudget-")
    orig = FB.OUT
    orig_pending = FB.PENDING_PATH
    try:
        doc = FB._save(FB._blank(FB.today()), os.path.join(tmp, "field-budget.json"))
        FB.OUT = os.path.join(tmp, "field-budget.json")
        # 백프레셔도 임시 파일로 격리한다 — 실제 대기열이 15건 이상이어도 예산 상한 자체 점검은 그대로 돈다.
        FB.PENDING_PATH = os.path.join(tmp, "pending-publish.json")

        print("[1] 분야 정의")
        ok(set(FB.FIELDS) == {"daebbang", "faith", "nighthawk", "dawn"}, "분야는 4개(대빵·믿음·나이트호크·새벽엔진)")
        ok("captain" not in FB.FIELDS, "캡틴(상용화)은 분업에서 제외된다")
        ok(TOTAL == PER * 4, f"하루 {PER}건 × 4분야 = {TOTAL}건")
        ok(all(sum((f.get("quota") or {}).values()) == PER for f in FB.FIELDS.values()),
           f"분야별 카테고리 quota 합계가 {PER}건이다")
        ok(all(len([c for c in (f.get("quota") or {}) if c in FB.PRODUCIBLE]) >= 3
               for f in FB.FIELDS.values()),
           "분야마다 최소 3개 생산 카테고리를 나눠 갖는다(한 칸이 굶지 않는다)")
        ok(all(int(f.get("gap_min") or 0) <= 30 for f in FB.FIELDS.values()),
           "분야 간 최소 간격이 30분 이하다(오후에 멈추지 않는다)")

        print("[2] 회차 계획 — 분야당 1건 · 합계 4건")
        p = FB.plan()
        ok(all(int(v) <= 1 for v in p["fields"].values()), f"분야당 회차 최대 1건 {p['fields']}")
        ok(p["total"] <= 4, f"회차 합계 {p['total']}건 ≤ 4건")

        print(f"[3] 회차를 계속 돌려도 분야당 {PER}건 · 합계 {TOTAL}건에서 멈춘다")
        for r in range(PER):
            d = FB._load()
            for k in d["fields"]:
                d["fields"][k]["last_at"] = "2026-01-01T00:00:00+09:00"      # 간격 통과로 만든다
            FB._save(d)
            plan = FB.plan()
            items = [{"id": f"t{r}-{i}", "category": s["category"], "field": s["field"]}
                     for i, s in enumerate(plan["slots"])]
            FB.commit(items)
        s = FB.summary()
        ok(all(f["used"] == PER for f in s["fields"]), f"분야별 {PER}건에서 정지 {[f['used'] for f in s['fields']]}")
        ok(s["used_total"] == TOTAL, f"합계 {TOTAL}건에서 정지(실제 {s['used_total']})")
        after = FB.plan()
        ok(after["total"] == 0, f"예산이 없으면 회차 계획이 0건(실제 {after['total']})")

        print("[4] 채널 소유권 — 겹침 0 · 25채널")
        import platform_rate_guard as G
        owners = list(G.OWNER.values())
        # 2026-12-20: cloudflare_pages 추가(무료 정적 블로그) — 24 → 25
        ok(len(G.OWNER) == 25, f"채널 {len(G.OWNER)}곳")
        ok(set(owners) == {"daebbang", "faith", "nighthawk", "dawn"}, f"모든 채널이 4분야 중 하나 {sorted(set(owners))}")
        ok(all(G.cap(ch)["owner"] == ow for ch, ow in G.OWNER.items()), "채널별 담당이 표와 일치")

        print(f"[5] 발행 게이트 — 분야별 {PER}건 상한")
        led = {"days": {FB.today(): {}}}
        for i in range(PER):
            led["days"][FB.today()].setdefault("naver_blog", {"count": 0, "items": []})
            led["days"][FB.today()]["naver_blog"]["count"] = PER
        v = G.check("naver_blog", actor="faith", d=led)
        ok(not v["ok"] and any(r["rule"] == "field_cap" for r in v["rules"]),
           f"믿음 {PER}건이면 발행을 막는다({v.get('reason') or '통과'})")
        led2 = {"days": {FB.today(): {"naver_blog": {"count": 1, "items": []}}}}
        ok(G.check("naver_blog", actor="faith", d=led2)["ok"], "1건일 때는 통과(채널 상한·분야 상한 모두 여유)")
        ok(not G.check("naver_blog", actor="nighthawk", d=led2)["ok"], "남의 분야 채널은 막는다(소유권)")

        print("[6] 분담표 검사")
        import division_labor as DL
        div = DL._load(DL.DIV, {}) or {}
        bad = DL.validate(div, G)
        ok(not bad, f"data/division.json 위반 0건{' — ' + str(bad[:2]) if bad else ''}")
    finally:
        FB.OUT = orig
        FB.PENDING_PATH = orig_pending
    print()
    if FAILS:
        print(f"❌ 4분야 예산 자체 점검 실패 {len(FAILS)}건: " + " | ".join(FAILS[:4]))
        return 1
    print(f"✅ 4분야 예산 자체 점검 통과 — 분야당 {PER}건·총 {TOTAL}건 상한이 실제로 걸린다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
