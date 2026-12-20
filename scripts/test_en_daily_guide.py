#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""영문 데일리 가이드 자체 점검 (2026-12-20 신설).

검사 항목
  [1] 문턱(verify) — 짧은 글·링크 없음·금칙어·이메일/전화번호는 발행 거부
  [2] markdown → HTML — 제목·목록·표·링크 변환
  [3] 하루 1편 멱등 — 같은 날 두 번째 run 은 생성도 하지 않고 건너뛴다
  [4] run 발행 기록 — 임시 폴더에 페이지·상태를 쓰고 telegraph/indexnow 를 호출한다
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import en_daily_guide as EG  # noqa: E402

TOPIC = EG.TOPICS[0]
GOOD_MD = (
    "## Why a three-bucket budget works\n\n"
    "A budget fails when every dollar lands in one pile and has to be argued about. "
    "Split income into three buckets instead: bills, savings and everyday spending. "
    f"Use the free calculators at {EG.EN_HUB} to check the split before you commit.\n\n"
    "- Bills: rent, utilities, loan payments, insurance.\n"
    "- Savings: emergency fund, sinking funds, investing.\n"
    "- Spending: groceries, transport, fun.\n\n"
    "| Bucket | Share of income | Example on $4,200 |\n| --- | --- | --- |\n"
    "| Bills | 50% | $2,100 |\n| Savings | 20% | $840 |\n| Spending | 30% | $1,260 |\n\n"
    "## How to automate the split\n\n"
    "Set two automatic transfers on payday, one to savings and one to a separate spending account. "
    "For example, if you are paid twice a month, move the savings share the same day the money lands.\n\n"
    "## Keep it running for 30 days\n\n"
    "1. Check the three balances once a week.\n"
    "2. Move what is left in Spending to Savings.\n"
    "3. Adjust the shares next month.\n\n"
    "## FAQ\n\n### Is 50/30/20 the only rule?\nNo. It is a starting point; adjust the shares to your rent and income.\n\n"
    "### What if income changes every month?\nUse percentages of each payment instead of fixed amounts.\n\n"
    "If you want a ready-made sheet, see "
    f"[{TOPIC['product_name']}]({TOPIC['product_url']}).\n\n"
    + EG.DISCLOSURE + "\n"
) * 4      # 자·단어 문턱을 넘기려고 같은 본문을 반복(검사용)


def test_verify_rejects_weak_or_unsafe_articles():
    ok, _ = EG.verify(GOOD_MD, TOPIC)
    assert ok is True
    assert EG.verify("Too short.", TOPIC)[0] is False
    no_link = GOOD_MD.replace(TOPIC["product_url"], "https://example.com/")
    assert EG.verify(no_link, TOPIC)[0] is False
    bad = GOOD_MD + "\nContact me at someone@example.com or 555-123-4567."
    assert EG.verify(bad, TOPIC)[0] is False
    hype = GOOD_MD + "\nThis is guaranteed income with get rich quick returns."
    assert EG.verify(hype, TOPIC)[0] is False


def test_md_to_html_core_blocks():
    h = EG.md_to_html("## Head\n\n- one\n- two\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n\n[link](https://example.com/x)")
    assert "<h2>Head</h2>" in h
    assert "<ul><li>one</li><li>two</li></ul>" in h
    assert "<table>" in h and "<td>1</td>" in h
    assert 'href="https://example.com/x"' in h


def test_run_once_per_day_and_publishes(monkeypatch, tmp_path):
    out_dir = tmp_path / "en" / "guides"
    monkeypatch.setattr(EG, "STATE", str(tmp_path / "state.json"))
    monkeypatch.setattr(EG, "OUT_DIR", str(out_dir))
    monkeypatch.setattr(EG, "generate", lambda topic: {"ok": True, "markdown": GOOD_MD, "engine": "test"})
    monkeypatch.setattr(EG, "telegraph_publish",
                        lambda title, md, url: {"ok": True, "url": "https://telegra.ph/test-page"})
    monkeypatch.setattr(EG, "_register_live", lambda *a, **k: True)
    import publish_adapters as PA
    monkeypatch.setattr(PA, "indexnow_ping", lambda urls, **k: {"ok": True, "count": len(urls)})

    first = EG.run()
    assert first.get("ok") and first.get("published") is True
    assert first["telegraph_url"] == "https://telegra.ph/test-page"
    page = out_dir / f"{TOPIC['slug']}.html"
    assert page.exists() and "MoneyArchiveLab" in page.read_text(encoding="utf-8")

    called = {"n": 0}
    monkeypatch.setattr(EG, "generate", lambda topic: called.__setitem__("n", called["n"] + 1) or
                        {"ok": True, "markdown": GOOD_MD, "engine": "test"})
    second = EG.run()
    assert second.get("published") is False and "이미 발행" in second.get("skipped", "")
    assert called["n"] == 0, "같은 날 두 번째 run 은 AI 를 다시 부르지 않는다"
    st = json.loads(open(tmp_path / "state.json", encoding="utf-8").read())
    assert len(st["items"]) == 1 and st["items"][0]["date"]


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([os.path.abspath(__file__), "-q"]))
