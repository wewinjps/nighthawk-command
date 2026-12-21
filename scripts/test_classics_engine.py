#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""고전(무저작권) 다국어·음성 전자책 엔진 회귀 테스트 (2026-12-21).

    python3 scripts/test_classics_engine.py
    python3 -m pytest scripts/test_classics_engine.py -q

확인하는 것
  ① data/classics.json — 인기순 정렬·produced 표시·중복 제작 금지(선행 5종 제외)
  ② 고전 2종(월든·명상록) — 원고 로드 · PDF 게이트 100점 · EPUB · 표지/썸네일 · 오디오 -14 LUFS
  ③ shop/<slug>.html — 7개 언어 전환 훅(hreflang 7·i18n 스크립트·data-nh-product) + 오디오 플레이어
  ④ data/classics-i18n.json — 6개 언어 × 상품 2종 · i18n 카탈로그 병합
  ⑤ data/gumroad-queue.json — 두 상품 모두 ebook_gate 통과
  ⑥ 비밀값·실명·연락처·계좌 0건
"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

SLUGS = ("meditations-korean", "walden-korean")
LANGS = ("en", "ja", "es", "zh", "de", "fr")


def _load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


def test_catalog():
    cat = _load("data/classics.json")
    items = cat.get("items") or []
    assert items, "classics.json items 비어 있음"
    produced = {it.get("gid") for it in items if it.get("status") == "produced"}
    assert 205 in produced and 2680 in produced, "월든(205)·명상록(2680)이 produced 로 표시되어야 한다"
    # 순위 있는 항목이 순위 없는 항목보다 앞(인기순)
    ranked = [it for it in items if it.get("rank")]
    ranks = [it["rank"] for it in ranked]
    assert ranks == sorted(ranks), "인기순(rank 오름차순) 정렬이 아니다"
    # 선행 5종 시리즈와 겹치지 않는다
    already = set(cat.get("already_made_series") or [])
    assert {"thinketh", "getting-rich", "twenty-four-hours", "acres-of-diamonds", "why-life-is-so-short"} <= already
    # 다음 차례에 이미 만든 책이 오지 않는다
    st = _load("data/classics-state.json")
    for nxt in st.get("next") or []:
        assert nxt.get("gid") not in produced, "다음 차례에 이미 만든 책이 있다"


def test_books_built():
    import ebook_gate as EG
    for slug in SLUGS:
        base = os.path.join(ROOT, "assets", "classics", slug)
        for fn in ("book.pdf", "book.epub", "cover.jpg", "cover-1400x1980.jpg", "thumbnail-900.jpg",
                   "tracks_meta.json"):
            p = os.path.join(base, fn)
            assert os.path.isfile(p) and os.path.getsize(p) > 1000, "없음: %s" % p
        g = EG.check_pdf(os.path.join(base, "book.pdf"), os.path.join(base, "cover-1400x1980.jpg"))
        assert g["ok"] and g["score"] == 100, "%s PDF 게이트 미달: %s %s" % (slug, g.get("score"), g.get("missing"))
        assert g["pages"] >= 24 and g.get("text_chars", 0) >= 15000
        # EPUB 은 zip + mimetype 첫 항목
        import zipfile
        with zipfile.ZipFile(os.path.join(base, "book.epub")) as z:
            names = z.namelist()
            assert "mimetype" in names and "OEBPS/content.opf" in names
            assert any(n.endswith(".xhtml") for n in names)
        # 오디오 검수 기록
        tm = json.load(open(os.path.join(base, "tracks_meta.json"), encoding="utf-8"))
        assert tm["n_tracks"] >= 12 and tm["all_ok"], "%s 오디오 검수 실패" % slug
        for t in tm["tracks"]:
            assert t["ok"] and t["lufs"] is not None and -16.0 <= t["lufs"] <= -12.0
            assert t["true_peak"] is not None and t["true_peak"] < 0.5
            wp = os.path.join(ROOT, "assets", "audio", slug, t["web"])
            assert os.path.isfile(wp) and os.path.getsize(wp) > 50000, "웹 오디오 없음: %s" % wp
    # 두 권 모두 본문 15,000자 이상 · 챕터 12/18
    for slug, n in (("meditations-korean", 12), ("walden-korean", 18)):
        rec = json.load(open(os.path.join(ROOT, "assets", "classics", slug, "build.json"), encoding="utf-8"))
        assert rec["gate_ok"] and rec["gate_score"] == 100
        assert rec["features"]["chapters"] == n, slug
        assert rec["chars"] >= 15000


def test_shop_pages_i18n():
    for slug in SLUGS:
        p = os.path.join(ROOT, "shop", slug + ".html")
        assert os.path.isfile(p), "상품 페이지 없음: %s" % p
        h = open(p, encoding="utf-8").read()
        assert "i18n-global.js" in h and "data/i18n-strings.js" in h and "data/i18n-catalog.js" in h
        for lang in ("ko", "en", "ja", "es", "zh-Hans", "de", "fr"):
            assert 'hreflang="%s"' % lang in h, "%s hreflang 누락: %s" % (slug, lang)
        assert 'data-nh-product="%s"' % slug in h
        assert '<audio id="au"' in h and "track-01.mp3" in h, "오디오 플레이어 없음: %s" % slug
        assert h.count('class="trk"') >= 12, "트랙 목록 부족: %s" % slug
        assert "data-vars=" in h and 'lang="ko"' in h
    # 상품 다국어 사전
    doc = _load("data/classics-i18n.json")
    for slug in SLUGS:
        row = (doc.get("products") or {}).get(slug) or {}
        for lang in LANGS:
            assert row.get(lang, {}).get("title"), "i18n 누락: %s %s" % (slug, lang)
            assert row[lang].get("outcomes") and row[lang].get("value")
    # i18n 카탈로그가 실제로 병합했는지
    import i18n_products as IP
    for slug in SLUGS:
        assert slug in IP.PRODUCT_I18N and IP.PRODUCT_I18N[slug].get("en", {}).get("title")
        assert slug in IP.PRODUCT_I18N and IP.PRODUCT_I18N[slug].get("fr", {}).get("title")
    # 문구 사전에 오디오 플레이어 키가 있는지
    import i18n_global as IG
    for k in ("audio_title", "audio_pick", "audio_note", "story_title", "story_body"):
        row = IG.UI.get(k)
        assert row and len(row) == 7 and all(row), "i18n UI 키 누락: %s" % k
    js = open(os.path.join(ROOT, "data", "i18n-catalog.js"), encoding="utf-8").read()
    for slug in SLUGS:
        assert slug in js, "i18n-catalog.js 에 %s 없음" % slug


def test_gumroad_queue():
    import ebook_gate as EG
    q = _load("data/gumroad-queue.json")
    ids = {x.get("id"): x for x in (q.get("items") or [])}
    for iid, slug in (("gb-meditations", "meditations-korean"), ("gb-walden", "walden-korean")):
        assert iid in ids, "큐에 없음: %s" % iid
        it = ids[iid]
        r = EG.check_item(it)
        if not r["ok"]:
            # CI 러너에서는 상품 원본(WS/products/...)이 없다 → 저장소 사본(assets/classics)으로 같은 검수를 한다.
            repo_dir = os.path.join(ROOT, "assets", "classics", slug)
            alt = dict(it)
            alt["file"] = os.path.join(repo_dir, "book.pdf")
            alt["cover_image"] = os.path.join(repo_dir, "cover-1400x1980.jpg")
            alt["cover_images"] = [os.path.join(repo_dir, "cover-1400x1980.jpg"),
                                   os.path.join(repo_dir, "preview-1600x1200.jpg"),
                                   os.path.join(repo_dir, "preview-page3.jpg")]
            alt["thumbnail_image"] = os.path.join(repo_dir, "thumbnail-900.jpg")
            r = EG.check_item(alt)
        assert r["ok"] and r["score"] == 100, "%s 게이트 미달: %s" % (iid, r.get("missing"))
        assert it.get("extra_files"), "EPUB·오디오 ZIP extra_files 없음"
        assert it.get("price_cents", 0) > 0 and len(it.get("tags") or []) >= 3
        # 큐 경로 규칙: products/classics/<slug>/... (로컬 상품 원본)
        assert str(it.get("file", "")).startswith("products/classics/%s/" % slug)


def test_security():
    """새 파일에 비밀값·실명·연락처·계좌·중국계 모델명 0건."""
    bad = re.compile(r"장평세|김하늘|010[-. ]?9101[-. ]?3262|wewinjps@(?:nate|gmail)\.com|349-0206-1524|"
                     r"7000-1858-7209|서대구로\s*8길|위즈덤\s*501|GUMROAD_ACCESS_TOKEN\s*=\s*[\"'][A-Za-z0-9]|"
                     r"\bdeepseek\b|\bqwen\b", re.I)
    scan = [os.path.join(ROOT, "shop", s + ".html") for s in SLUGS]
    scan += [os.path.join(ROOT, "data", "classics-i18n.json")]
    scan += [os.path.join(ROOT, "data", "classics-books", s, fn)
             for s in SLUGS for fn in ("meta.py", "back.py", "ch_1_6.py", "ch_7_12.py", "ch_1_9.py", "ch_10_18.py")]
    scan = [p for p in scan if os.path.isfile(p)]
    for p in scan:
        t = open(p, encoding="utf-8").read()
        m = bad.search(t)
        assert not m, "민감 정보 의심: %s → %s" % (p, m.group(0))
    # classics.json · queue JSON 에도 계좌·전화 0건
    for rel in ("data/classics.json", "data/gumroad-queue.json"):
        t = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        assert not re.search(r"010[-. ]?9101|349-0206-1524|7000-1858-7209", t)


def test_engine_helpers():
    """엔진 순수 함수 — 트랙 구성·글자 정리·hms."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("classics_engine", os.path.join(HERE, "classics_engine.py"))
    ce = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ce)
    R, book, man = ce.load_book_bundle("meditations-korean")
    tr = ce.book_tracks(book, man)
    assert tr[0]["title"] == "오프닝" and tr[-1]["title"] == "에필로그"
    assert any("제1권" in t["title"] for t in tr)
    assert len(tr) == len(book["CHAPTERS"]) + 6
    assert ce._clean_tts("가…나·다") == "가, 나 다"
    assert ce.hms(4197.9) == "1시간 9분"
    assert ce.hms(70) == "1분 10초"
    chunks = ce._chunk_text("문장. " * 400, target=500)
    assert len(chunks) > 1 and all(len(c) < 1400 for c in chunks)


def main() -> int:
    fails = []
    fns = [test_catalog, test_books_built, test_shop_pages_i18n, test_gumroad_queue, test_security, test_engine_helpers]
    for fn in fns:
        try:
            fn()
            print("OK   ", fn.__name__)
        except AssertionError as e:
            fails.append("%s: %s" % (fn.__name__, e))
            print("FAIL ", fn.__name__, "-", str(e)[:200])
        except Exception as e:                               # noqa: BLE001
            fails.append("%s: %s: %s" % (fn.__name__, type(e).__name__, str(e)[:160]))
            print("ERR  ", fn.__name__, "-", type(e).__name__, str(e)[:160])
    if fails:
        print("FAILED", len(fails), "건")
        return 1
    print("OK — 고전 다국어·음성 전자책 엔진 회귀 테스트 통과")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
