#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🔎 marketing_audit(오픈소스 마케팅·카피·SEO·가상구매자·UI 체크리스트) 회귀 검사.

사용: python3 scripts/test_marketing_audit.py   (또는 python3 -m pytest scripts/test_marketing_audit.py)
"""
from __future__ import annotations

import copy
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import marketing_audit as MA  # noqa: E402

DATA = MA.load_checklist()


def test_checklist_verify_passes() -> None:
    problems = MA.verify_checklist(DATA)
    assert problems == [], problems


def test_required_categories_and_sources() -> None:
    cat_ids = [c["id"] for c in DATA["categories"]]
    for need in ("copy", "cro", "seo", "buyer", "ui"):
        assert need in cat_ids, need
    repos = {s["repo"] for s in DATA["sources"]}
    for need in (
        "coreyhaines31/marketingskills",
        "AgriciDaniel/claude-seo",
        "Jakeschincariol/founder-skill",
        "pbakaus/impeccable",
        "Leonxlnx/taste-skill",
        "charlie947/social-media-skills",
    ):
        assert need in repos, need
    for s in DATA["sources"]:
        assert s["license"] in DATA["allowed_licenses"], s
        assert s["copyright"].startswith("Copyright")


def test_verify_catches_bad_license_and_thin_category() -> None:
    bad = copy.deepcopy(DATA)
    bad["sources"][0]["license"] = "GPL-3.0"
    bad["categories"][0]["checks"] = bad["categories"][0]["checks"][:1]
    problems = MA.verify_checklist(bad)
    blob = "\n".join(problems)
    assert "허용 외 라이선스" in blob
    assert "3개 미만" in blob


def test_analyze_text_detects_ai_tells() -> None:
    text = "It's not just a notebook, it's a movement. Unlock the power of our seamless platform — today. Really amazing."
    a = MA.analyze_text(text)
    keys = {h["key"] for h in a["hits"]}
    assert "contrast_reveal" in keys, keys
    assert "stock_phrase" in keys, keys
    assert "buzzword" in keys, keys
    assert "em_dash" in keys, keys
    assert "filler" in keys, keys


def test_clean_korean_copy_has_no_hits() -> None:
    text = "신선식품을 문 앞까지 30분 안에 보냅니다. 주문은 세 번 누르면 끝납니다. 첫 주문은 배송비가 없습니다."
    a = MA.analyze_text(text)
    assert a["hits"] == [], a["hits"]
    assert a["long_sentences"] == []


def test_long_sentence_detected() -> None:
    long_ko = " ".join(["이문장은"] * 18) + "."
    a = MA.analyze_text(long_ko)
    assert len(a["long_sentences"]) >= 1


def test_weak_cta_labels() -> None:
    weak = MA.weak_cta_labels(["Submit", "Sign Up", "무료로 내 보고서 받기", "더보기", "Start free trial"])
    assert "Submit" in weak and "더보기" in weak
    assert "무료로 내 보고서 받기" not in weak


GOOD_HTML = """<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>대구 마트 직거래 신선식품 30분 배송 | 그린박스</title>
  <meta name="description" content="대구 서구에서 당일 들어온 신선식품을 30분 안에 문 앞까지 보내 드립니다. 첫 주문 배송비 무료, 실제 고객 후기 1,200건.">
  <link rel="canonical" href="https://example.com/">
  <meta property="og:title" content="그린박스 신선식품 30분 배송">
  <meta property="og:description" content="대구 서구 30분 배송, 첫 주문 배송비 무료.">
  <script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization","name":"그린박스"}</script>
</head>
<body>
  <h1>대구 서구 30분 신선식품 배송</h1>
  <p>당일 들어온 채소와 과일을 30분 안에 문 앞까지 보냅니다. 고객 후기 1,200건이 쌓였습니다. 환불은 받은 날부터 7일 안에 신청할 수 있습니다.</p>
  <img src="/veg.jpg" alt="오늘 들어온 채소 상자">
  <button class="btn-primary">첫 주문 시작하기</button>
</body>
</html>"""

BAD_HTML = """<html><head><title>Hi</title></head><body>
<img src="a.png">
<button>Submit</button>
<form><input><input><input><input><input><input><input><input></form>
<p>Welcome. We are committed to excellence.</p>
</body></html>"""


def test_audit_html_good_page() -> None:
    res = MA.audit_html(GOOD_HTML, source="good.html")
    assert res["score"] >= 85, (res["score"], res["checks"])
    status = {c["id"]: c["status"] for c in res["checks"]}
    assert status["seo.title"] == "pass"
    assert status["seo.meta"] == "pass"
    assert status["seo.h1"] == "pass"
    assert status["seo.canonical"] == "pass"
    assert status["seo.images"] == "pass"
    assert status["seo.schema"] == "pass"
    assert status["cro.cta_primary"] == "pass"
    assert status["cro.trust_signals"] == "pass"


def test_audit_html_bad_page() -> None:
    res = MA.audit_html(BAD_HTML, source="bad.html")
    status = {c["id"]: c["status"] for c in res["checks"]}
    assert status["seo.h1"] == "fail"
    assert status["seo.title"] == "warn"
    assert status["seo.meta"] == "warn"
    assert status["seo.images"] == "warn"
    assert status["seo.schema"] == "warn"
    assert status["cro.cta_primary"] == "warn"
    assert status["cro.form"] == "warn"
    assert res["score"] < 70, res["score"]


def test_parse_html_facts() -> None:
    f = MA.parse_html(GOOD_HTML)
    assert f.lang == "ko"
    assert "그린박스" in f.title
    assert f.h1 and "30분" in f.h1[0]
    assert f.images and f.images[0].get("alt")
    assert f.buttons == ["첫 주문 시작하기"]
    assert f.jsonld == 1


def test_audit_text_and_report() -> None:
    res = MA.audit_text("It's not just coffee, it's a ritual. Unlock the power of our seamless app.", source="draft.txt")
    assert res["score"] < 100
    text = MA.render_report(res, DATA)
    assert "점수" in text and "사람이 확인할 체크리스트" in text


def test_build_buyer_panel_quick_and_summarize() -> None:
    brief = {
        "business": "그린박스",
        "target": "대구 30~40대 맞벌이 가정",
        "product": "주 1회 신선식품 정기배송",
        "price_krw": 29900,
        "promise": "당일 들어온 채소를 30분 안에 문 앞까지",
        "proof": "고객 후기 1,200건",
    }
    panel = MA.build_buyer_panel(brief, quick=True, seed=7)
    assert panel["n"] == 20 and len(panel["personas"]) == 20
    segs = {p["segment"] for p in panel["personas"]}
    assert segs == {"실속형", "비교검색형", "신뢰중시형", "얼리어답터", "회의론자"}
    assert "상한선" in panel["honest_limit"]
    assert "그린박스" in MA.panel_text(panel)

    answers = [
        {"segment": "실속형", "buys": True, "reason": "싸다"},
        {"segment": "실속형", "buys": False, "reason": "가격이 아깝다", "what_would_flip": "한 달 무료 체험"},
        {"segment": "회의론자", "buys": False, "reason": "광고 같다", "what_would_flip": "실제 후기"},
    ]
    s = MA.summarize_panel(answers)
    assert s["total"] == 3 and s["buys"] == 1
    assert abs(s["buy_rate"] - 0.333) < 0.01
    assert s["by_segment"][0]["segment"] == "실속형"
    assert ("가격이 아깝다", 1) in s["top_pass_reasons"]
    assert s["top_flips"][0][0] in ("한 달 무료 체험", "실제 후기")


def test_checklist_text_covers_ui_and_buyer() -> None:
    txt = MA.checklist_text(DATA, ["buyer", "ui"])
    assert "가상 구매자 검증" in txt and "UI 다듬기" in txt
    assert "정직한 한계" in txt


def test_cli_verify_exit_code() -> None:
    r = subprocess.run(
        [sys.executable, os.path.join(HERE, "marketing_audit.py"), "--verify"],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "검증 통과" in r.stdout


if __name__ == "__main__":
    names = [n for n in sorted(globals()) if n.startswith("test_") and callable(globals()[n])]
    failed = 0
    for n in names:
        try:
            globals()[n]()
            print(f"  ✅ {n}")
        except AssertionError as e:  # pragma: no cover
            failed += 1
            print(f"  ❌ {n}: {e}")
        except Exception as e:  # pragma: no cover
            failed += 1
            print(f"  💥 {n}: {type(e).__name__}: {e}")
    print(f"\n{len(names) - failed}/{len(names)} 통과")
    raise SystemExit(1 if failed else 0)
