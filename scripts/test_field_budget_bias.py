#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""번들 편중 해소 자체 점검 (2026-12-20).

왜 만들었나
  2026-12-20 오전 실제 기록: field-budget.json 의 대빵 used 116(상한 6) · by_category content 112.
  오토파일럿은 10분마다 'content 2건'만 찍고 쿠팡·전자책·달러 틈새·B2B 는 0건이었다.
  원인은 두 가지였다.
    ① field_budget 의 quota 가 나이트호크·새벽엔진에도 content 칸을 줘서, 그 슬롯이
       production_bank 에서 대빵 상품(content, field=daebbang)으로 찍혔다 → 대빵 예산 초과.
    ② production_bank 가 growth 보강 카드를 need_n<=0 이면 통째로 건너뛰어
       '달러 틈새 7곳' 카드가 영원히 0건이었다.
  이 파일은 그 두 구멍이 다시 열리지 않는지 pytest 로 확인한다.

실행
    python3 -m pytest scripts/test_field_budget_bias.py -q
    python3 scripts/test_field_budget_bias.py          # 같은 검사를 단독으로
"""
from __future__ import annotations

import collections
import importlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import field_budget as FB  # noqa: E402

KST = timezone(timedelta(hours=9))
BASE = datetime(2026, 12, 21, 0, 0, 0, tzinfo=KST)     # 임시 하루(실제 오늘 원장은 건드리지 않는다)


def _tmp_ledger(tmp_path):
    """임시 원장·대기열로 갈아끼운다 — 실제 data/field-budget.json 은 읽지도 쓰지도 않는다."""
    out = str(tmp_path / "field-budget.json")
    pend = str(tmp_path / "pending.json")
    json.dump({"items": []}, open(pend, "w", encoding="utf-8"))
    orig = (FB.OUT, FB.PENDING_PATH, FB.now_kst)
    FB.OUT, FB.PENDING_PATH = out, pend
    FB.now_kst = lambda: BASE
    FB._save(FB._blank(FB.today()), out)
    return orig


def _restore(orig):
    FB.OUT, FB.PENDING_PATH, FB.now_kst = orig


def _round(now):
    """간격 조건을 무시하고 한 회차 계획을 뽑는다(하루를 빠르게 재생)."""
    d = FB._load()
    for k in d["fields"]:
        d["fields"][k]["last_at"] = (now - timedelta(minutes=60)).isoformat(timespec="seconds")
    FB._save(d)
    return FB.plan(now)


def test_quota_has_no_content_in_non_content_fields():
    """content 칸은 대빵·믿음 두 분야만 갖는다 — 나이트호크·새벽엔진 quota 에 content 가 없어야 한다."""
    for f in ("nighthawk", "dawn"):
        q = FB.FIELDS[f]["quota"]
        assert "content" not in q, f"{f} quota 에 content 가 남아 있다: {q}"
        assert "content" not in FB.allowed_categories(f)
    for f in ("daebbang", "faith"):
        assert "content" in FB.allowed_categories(f)
    # 하루 상한·quota 합계·최소 3개 카테고리 불변식(기존 test_field_budget 과 같은 기준)
    for f, spec in FB.FIELDS.items():
        assert sum(spec["quota"].values()) == FB.DAILY_PER_FIELD, (f, spec["quota"])
        assert len([c for c in spec["quota"] if c in FB.PRODUCIBLE]) >= 3, (f, spec["quota"])


def test_plan_spreads_all_bundles_and_never_exceeds_limit(tmp_path):
    """하루를 재생하면 4분야가 6건씩(총 24건) 상한에서 멈추고, 여러 카테고리로 흩어진다."""
    orig = _tmp_ledger(tmp_path)
    try:
        used_fields = collections.Counter()
        cats = collections.Counter()
        for r in range(24):
            plan = _round(BASE)
            if not plan["slots"]:
                break
            for s in plan["slots"]:
                # 자기 레인 밖(특히 content) 카테고리를 받지 않는다
                assert s["category"] in FB.allowed_categories(s["field"]), s
                used_fields[s["field"]] += 1
                cats[s["category"]] += 1
            items = [{"id": f"sim-{r}-{i}", "category": s["category"], "field": s["field"]}
                     for i, s in enumerate(plan["slots"])]
            FB.commit(items, BASE)
            doc = FB._load()
            for f, rec in doc["fields"].items():
                assert rec["used"] <= FB.DAILY_PER_FIELD, (f, rec["used"])
        assert sum(used_fields.values()) == FB.FIELDS_TOTAL == 24
        assert all(used_fields[f] == FB.DAILY_PER_FIELD for f in FB.FIELDS), used_fields
        # 편중 해소: 하루 산출이 6개 카테고리 이상으로 흩어진다
        assert len(cats) >= 6, cats
        for must in ("coupang", "affiliate", "storefront", "growth", "contest"):
            assert cats.get(must, 0) >= 1, f"{must} 0건: {cats}"
        assert FB.plan(BASE)["total"] == 0, "상한을 채운 뒤에는 계획이 0건이어야 한다"
    finally:
        _restore(orig)


def test_leftover_slot_picks_own_lane_not_content(tmp_path):
    """대빵이 상한을 채운 날 — 남은 나이트호크/새벽엔진 슬롯은 content 가 아니라 자기 레인을 받는다."""
    orig = _tmp_ledger(tmp_path)
    try:
        d = FB._load()
        d["fields"]["daebbang"]["used"] = FB.DAILY_PER_FIELD
        d["fields"]["daebbang"]["by_category"] = {"content": FB.DAILY_PER_FIELD}
        d["fields"]["faith"]["used"] = FB.DAILY_PER_FIELD - 1
        d["fields"]["nighthawk"]["used"] = FB.DAILY_PER_FIELD - 1
        d["fields"]["dawn"]["used"] = FB.DAILY_PER_FIELD - 1
        FB._save(d)
        plan = _round(BASE)
        got = {(s["field"], s["category"]) for s in plan["slots"]}
        assert all(s["field"] != "daebbang" for s in plan["slots"])
        nh = [c for f, c in got if f == "nighthawk"]
        dw = [c for f, c in got if f == "dawn"]
        assert nh and nh[0] in ("coupang", "youtube", "affiliate", "contest"), got
        assert dw and dw[0] in ("growth", "contest", "storefront"), got
        assert ("nighthawk", "content") not in got and ("dawn", "content") not in got
    finally:
        _restore(orig)


def test_production_growth_rotation_includes_dollar_venues():
    """production_bank: 새벽엔진 growth 슬롯은 달러 틈새·글로벌 발굴·TOP50 영업을 돌려 만든다.

    production_bank 는 import 시점에 field_budget 을 읽으므로, 실제 원장을 건드리지 않도록
    별도 프로세스에서 임시 원장으로 돌려 결과만 확인한다(2026-12-20 오전 실측 회귀 방지).
    """
    code = r'''
import sys, os, tempfile, json, collections
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.environ["NH_SCRIPTS"])
import field_budget as FB
tmp = tempfile.mkdtemp(prefix="fb-bias-")
FB.OUT = os.path.join(tmp, "field-budget.json")
FB.PENDING_PATH = os.path.join(tmp, "pending.json")
json.dump({"items": []}, open(FB.PENDING_PATH, "w", encoding="utf-8"))
KST = timezone(timedelta(hours=9)); base = datetime(2026, 12, 21, 0, 0, 0, tzinfo=KST)
FB.now_kst = lambda: base
FB._save(FB._blank(FB.today()), FB.OUT)
d = FB._load()
for f in ("daebbang", "faith", "nighthawk"):
    d["fields"][f]["used"] = 6
d["fields"]["dawn"]["used"] = 2
d["fields"]["dawn"]["by_category"] = {"contest": 2}
d["fields"]["dawn"]["last_at"] = (base - timedelta(minutes=60)).isoformat(timespec="seconds")
FB._save(d)
import production_bank as PB
kinds = []
for slot in (100, 110, 120, 125, 130, 135):
    items = [it for it in PB.build_production(slot, base) if it.get("category") == "growth"]
    for it in items:
        assert it.get("field") == "dawn", (it.get("field"), it.get("kind"))
    kinds.extend([str(it.get("kind")) for it in items])
print(json.dumps(kinds, ensure_ascii=False))
'''
    env = dict(os.environ, NH_SCRIPTS=HERE)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=280)
    assert r.returncode == 0, (r.stderr or r.stdout)[-400:]
    kinds_line = [ln for ln in (r.stdout or "").splitlines() if ln.strip().startswith("[")][-1]
    kinds = json.loads(kinds_line)
    assert kinds, "growth 카드가 0건"
    assert "달러 틈새" in kinds, f"달러 틈새 카드가 안 나온다: {kinds}"
    assert "글로벌 발굴" in kinds, f"글로벌 발굴 카드가 안 나온다: {kinds}"


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([os.path.abspath(__file__), "-q"]))
