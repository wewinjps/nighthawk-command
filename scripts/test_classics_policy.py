#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""고서 정책 회귀 테스트 — 2026-12-22 대표 지시(단권·100쪽+·영어 기본·음성 언어 일치·판매처 매트릭스).

    python3 scripts/test_classics_policy.py
    python3 -m pytest scripts/test_classics_policy.py -q

확인하는 것
  ① 단권 전용 게이트 — Part/Vol/1부/시리즈 차단, 단권 통과
  ② 최소 100페이지 게이트 + 조판·밀도 꼼수 차단
  ③ 단일 언어 판본 — 한 파일 다국어 혼재 차단, 영어 완본은 한글 0자
  ④ 언어 = 음성 1:1 — 영어판 보이스 en-, 한국어판 ko- / 불일치 차단
  ⑤ 실제 재생성본 — meditations-en·walden-en PDF 100쪽+ · EPUB lang=en · 영어 오디오 MP3
  ⑥ 웹페이지 — 기본 en · 브라우저 언어/`?lang=` 자동 전환 · 같은 언어 음성(Web Speech 폴백)
  ⑦ 판매처 매트릭스 — Google Play Books=suspended_appeal · Kobo=pd_banned (live/ready 금지)
     + 언어×포맷(ebook_only/ebook_and_audio/audio_only) 1:1 + 제출 패키지 검증
"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import classics_policy as CP  # noqa: E402

EN_SLUGS = ("meditations-en", "walden-en")
LEGACY = ("meditations-korean", "walden-korean")
PAGE = "shop/meditations-en.html"


def _load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


# ── ① 단권 게이트 ─────────────────────────────────────────────────────────────
def test_single_volume_gate():
    bad = [
        ("meditations-part1", {"title_en": "Meditations — Part 1"}),
        ("meditations-en", {"title_en": "Meditations, Vol. 2"}),
        ("x", {"title_en": "Meditations (Vol. I)"}),
        ("x", {"title_ko": "명상록 1부"}),
        ("x", {"meta_title": "월든 2부작"}),
        ("x", {"title_en": "The Republic — Book 1 of 3"}),
        ("x", {"title_en": "Complete Series Box Set"}),
        ("x", {"series_name": "Great Books Series"}),
        ("x", {"volumes": 3}),
        ("x", {"total_volumes": 2}),
        ("x", {"part_no": 1}),
    ]
    for slug, man in bad:
        assert CP.multi_volume_markers(slug, man), "단권이 아닌데 통과: %s %s" % (slug, man)
        assert not CP.is_single_volume(slug, man), "is_single_volume 이 통과시킴: %s" % man
    good = [
        ("meditations-en", {"title_en": "Meditations", "title_ko": "명상록 (영어 완본)", "single_volume": True}),
        ("walden-en", {"title_en": "Walden", "meta_title": "Walden — The Complete Unabridged English Edition"}),
        ("x", {"title_en": "The Prince — Annotated Edition", "volumes": 1}),
        ("x", {"title_ko": "군주론 — 완역"}),
    ]
    for slug, man in good:
        assert CP.is_single_volume(slug, man), "단권인데 차단됨: %s %s" % (slug, CP.multi_volume_markers(slug, man))
    # 실제 신판 manifest 는 단권
    for slug in EN_SLUGS:
        man = _load("data/classics-books/%s/manifest.json" % slug)
        assert man.get("single_volume") is True and man.get("lang") == "en"
        assert CP.is_single_volume(slug, man)


# ── ② 100페이지 게이트 + 꼼수 금지 ─────────────────────────────────────────────
def test_min_pages_gate():
    assert CP.pages_gate(100) == []
    assert CP.pages_gate(101) == []
    assert CP.pages_gate(99) and "pages_below_100" in CP.pages_gate(99)[0]
    assert CP.pages_gate(None)

    # 조판 꼼수 — 큰 글씨·넓은 줄·넓은 여백·낮은 밀도
    assert CP.typography_violations(10.8, 17.3, [66, 62, 76, 64]) == []
    assert CP.typography_violations(18, 30, [66, 62, 76, 64]), "큰 글씨 통과됨"
    assert CP.typography_violations(10.8, 26, [66, 62, 76, 64]), "과도한 줄간격 통과됨"
    assert CP.typography_violations(10.8, 17.3, [160, 62, 76, 64]), "과도한 여백 통과됨"
    assert CP.density_gate(150 * 100, 100) == []          # 페이지당 150단어 — 정상
    assert CP.density_gate(60 * 80, 100), "저밀도(페이지 부풀리기) 통과됨"

    # 종합 게이트 — 99쪽이면 차단
    base = dict(slug="x", manifest={"title_en": "Test", "lang": "en"}, book={"TITLE": "Test"},
                plain_text="This is an English book. " * 100, words=40000, lang="en",
                typography={"body_font_pt": 10.8, "leading_pt": 17.3, "margins_pt": [66, 62, 76, 64]})
    assert CP.publication_gate(pages=100, **base)["ok"] is True
    r99 = CP.publication_gate(pages=99, **base)
    assert not r99["ok"] and any(x.startswith("pages_below_100") for x in r99["reasons"])
    rbig = CP.publication_gate(pages=100, **dict(base, typography={"body_font_pt": 16, "leading_pt": 20,
                                                                   "margins_pt": [66, 62, 76, 64]}))
    assert not rbig["ok"] and any("font_too_large" in x for x in rbig["reasons"])


# ── ③ 단일 언어 판본 ───────────────────────────────────────────────────────────
def test_single_language_gate():
    ko = "이것은 한국어 문장입니다. " * 30
    en = "This is an English sentence. " * 30
    assert CP.language_mix_violations(en, "en") == []
    assert CP.language_mix_violations(ko, "ko") == []
    mixed = en + " 그리고 여기에 한국어 문장을 섞습니다. " * 20
    assert any(x.startswith("language_mixed") for x in CP.language_mix_violations(mixed, "en"))
    assert CP.primary_lang_ratio(en, "en") > 0.99

    # 실제 영어 완본 — 한글 0자, 단일 언어
    for slug in EN_SLUGS:
        p = os.path.join(ROOT, "assets", "classics", slug, "book_en.pdf")
        from pypdf import PdfReader
        rd = PdfReader(p)
        txt = "\n".join((pg.extract_text() or "") for pg in rd.pages)
        assert len(re.findall(r"[\uac00-\ud7a3]", txt)) == 0, "%s PDF 에 한글 혼재" % slug
        assert len(rd.pages) >= CP.MIN_PAGES, "%s %d쪽" % (slug, len(rd.pages))
        assert CP.detect_script_lang(txt) == "en"
        # EPUB dc:language · xhtml lang = en
        import zipfile
        with zipfile.ZipFile(os.path.join(ROOT, "assets", "classics", slug, "book_en.epub")) as z:
            opf = z.read("OEBPS/content.opf").decode()
            assert "<dc:language>en</dc:language>" in opf
            ch = z.read("OEBPS/ch01.xhtml").decode()
            assert 'lang="en"' in ch and 'xml:lang="en"' in ch
    # 기존 한국어판은 새 정책에서 '100쪽 미달 + 언어 혼재'로 정직하게 비준수 표시
    st = _load("data/classics-state.json")
    for slug in LEGACY:
        rec = st["produced"][slug]
        assert rec.get("compliant") is False and rec.get("lang") == "ko"
        assert any(r.startswith("pages_below_100") for r in rec.get("legacy_reasons", []))
        assert any(r.startswith("language_mixed") for r in rec.get("legacy_reasons", []))


# ── ④ 언어 = 음성 1:1 ──────────────────────────────────────────────────────────
def test_audio_lang_match():
    assert CP.voice_matches_lang("en-US-GuyNeural", "en")
    assert CP.voice_matches_lang("ko-KR-SunHiNeural", "ko")
    assert not CP.voice_matches_lang("ko-KR-SunHiNeural", "en")
    assert not CP.voice_matches_lang("en-US-GuyNeural", "ko")
    assert CP.audio_lang_violations("en-US-GuyNeural", "en", "en-US") == []
    assert CP.audio_lang_violations("ko-KR-SunHiNeural", "en", "en-US")
    assert CP.audio_lang_violations("en-US-GuyNeural", "ko", "ko-KR")

    # 실제 영어 오디오(meditations-en) — en-US 음성, 18트랙 전부 정상, 파일 존재
    tm = _load("assets/audio/meditations-en/en/tracks_meta.json")
    assert tm["lang"] == "en" and tm["speech_lang"] == "en-US"
    assert tm["voice"].startswith("en-") and tm["voice"] == "en-US-GuyNeural"
    assert tm["n_tracks"] >= 12 and tm["all_ok"]
    for t in tm["tracks"]:
        assert t["ok"] and t["lufs"] is not None and -16.0 <= t["lufs"] <= -12.0
        p = os.path.join(ROOT, "assets", "audio", "meditations-en", "en", t["web"])
        assert os.path.isfile(p) and os.path.getsize(p) > 20000, "영어 MP3 없음: %s" % p
    idx = _load("assets/audio/meditations-en/index.json")
    assert idx["default"] == "en" and "en" in idx["langs"]

    # 기존 한국어 오디오는 ko- 보이스(한국어 단일)임을 실측 확인
    for slug in LEGACY:
        old = _load("assets/classics/%s/tracks_meta.json" % slug)
        assert old["voice"].startswith("ko-"), slug
        assert CP.voice_matches_lang(old["voice"], "ko")
        # 한국어판 오디오 폴더에는 en 음성이 섞이지 않는다
        assert not CP.voice_matches_lang(old["voice"], "en")

    # 영어판 트랙 구성이 영어인지(오프닝/제1권 같은 한국어 라벨 0건)
    import classics_engine as CE
    R, book, man = CE.load_book_bundle("meditations-en")
    tr = CE.book_tracks(book, man, "en")
    assert tr[0]["title"] == "Opening" and tr[-1]["title"] == "Epilogue"
    assert len(tr) == len(book["CHAPTERS"]) + 6
    assert all(not re.search(r"[\uac00-\ud7a3]", x["text"]) for x in tr), "영어 오디오 트랙에 한글"
    # 영어판 보이스에 한국어 설정을 넣으면 엔진이 즉시 거부
    try:
        CE.synth_audio("x", book, {"voice": "ko-KR-SunHiNeural"}, "/tmp/x", "/tmp/x", lang="en")
        raise AssertionError("voice/언어 불일치가 통과됨")
    except ValueError as e:
        assert "voice_lang_mismatch" in str(e)


# ── ⑤ 실제 재생성본 기록 ────────────────────────────────────────────────────────
def test_rebuilt_editions():
    st = _load("data/classics-state.json")
    out = {x["slug"]: x for x in _load("data/classics-output.json")["items"]}
    for slug in EN_SLUGS:
        assert os.path.isfile(os.path.join(ROOT, "assets", "classics", slug, "book_en.pdf"))
        assert os.path.isfile(os.path.join(ROOT, "assets", "classics", slug, "book_en.epub"))
        b = _load("assets/classics/%s/build.json" % slug)
        assert b["lang"] == "en" and b["policy_ok"] is True and b["published"] is True
        assert b["pages"] >= 100, "%s %s쪽" % (slug, b["pages"])
        rec = st["produced"][slug]
        assert rec["compliant"] is True and rec["lang"] == "en" and rec["pages"] >= 100
        assert rec["edition_pdf"] == "book_en.pdf"
        assert out[slug]["lang"] == "en" and out[slug]["edition_pdf"] == "book_en.pdf"
    assert st["produced"]["meditations-en"]["pages"] == 117
    assert st["produced"]["walden-en"]["pages"] == 179
    assert not st.get("rejected")
    # 원문 완본 확인 — 12권/18장, 50,000단어 이상
    for slug, n in zip(EN_SLUGS, (12, 18)):
        b = _load("assets/classics/%s/build.json" % slug)
        assert b["features"]["chapters"] == n
        assert b["pdf_words"] >= 50000


# ── ⑥ 웹페이지 기본 en · 자동 언어 전환 · 음성 1:1 ─────────────────────────────
def test_web_page_static():
    p = os.path.join(ROOT, PAGE)
    h = open(p, encoding="utf-8").read()
    assert 'lang="en"' in h and 'data-nh-lang-default="en"' in h
    assert "i18n-global.js" in h and "classics-reader.js" in h
    assert 'hreflang="en"' in h and 'hreflang="ko"' in h and 'hreflang="x-default"' in h
    assert 'href="https://wewinjps.github.io/nighthawk-command/shop/meditations-en.html"' in h
    for lang in ("ko", "ja", "es", "zh", "de", "fr"):
        assert 'hreflang="%s"' % {"zh": "zh-Hans"}.get(lang, lang) in h
    # 오디오 = 같은 언어(en) 트랙만, audioBase 도 en
    assert '"defaultLang": "en"' in h and "../assets/audio/meditations-en/en/" in h
    m = re.search(r"window\.NH_CLASSICS = (\{.*?\});\n</script>", h, re.S)
    assert m, "NH_CLASSICS 데이터 없음"
    data = json.loads(m.group(1))
    assert list(data["editions"].keys()) == ["en"]
    assert len(data["editions"]["en"]["tracks"]) == 18
    assert data["editions"]["en"]["speechLang"] == {}
    assert data["editions"]["en"]["lang"] == "en"
    # 판매처는 이 판본 언어(en) 채널만 — Google Play Books·Kobo 없음
    chans = [c["channel"] for c in data["markets"]["channels"]]
    assert "google_play_books" not in chans and "kobo" not in chans
    assert "gumroad" in chans
    # 리더 JS — 같은 언어 음성만 고르는 폴백
    js = open(os.path.join(ROOT, "classics-reader.js"), encoding="utf-8").read()
    assert "speechSynthesis" in js and "pickVoice" in js and "voice.lang" in js
    assert "cx_speech_unavailable" in js and "NH_CLASSICS_UI" in js
    # i18n-global 이 페이지 기본 언어 속성을 읽는지
    ig = open(os.path.join(ROOT, "i18n-global.js"), encoding="utf-8").read()
    assert "data-nh-lang-default" in ig and "PAGE_DEFAULT" in ig


def test_web_page_auto_switch_playwright():
    """실제 브라우저(Chromium)로 기본 en · ko/ja 자동 전환 · 음성 1:1 실측. 브라우저 없으면 건너뜀."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:                                   # noqa: BLE001
        print("  (skip playwright:", type(e).__name__, ")")
        return
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/workspace/.pw-browsers")
    # 샌드박스에 시스템 크로미움 라이브러리가 없어 번들 라이브러리를 LD_LIBRARY_PATH 로 넘긴다
    _libs = [p for p in ("/workspace/.browserlibs/prefix/usr/lib/x86_64-linux-gnu",
                         "/workspace/.chromedeps/lib",
                         "/workspace/.local-chromium-libs/root/usr/lib/x86_64-linux-gnu") if os.path.isdir(p)]
    if _libs:
        os.environ["LD_LIBRARY_PATH"] = ":".join(_libs + [os.environ.get("LD_LIBRARY_PATH", "")])
    url = "file://" + os.path.join(ROOT, PAGE)
    speech_stub = """
      window.__spoken = [];
      window.__voices = [
        {name:'EN', lang:'en-US'}, {name:'KO', lang:'ko-KR'}, {name:'JA', lang:'ja-JP'}
      ];
      try { window.SpeechSynthesisUtterance = function(t){ this.text = t; }; } catch (e) {}
      try {
        Object.defineProperty(window, 'SpeechSynthesisUtterance', {
          configurable: true, value: function(t){ this.text = t; }
        });
        Object.defineProperty(window, 'speechSynthesis', {
          configurable: true,
          value: {
            getVoices: function(){ return window.__voices; },
            speak: function(u){ window.__spoken.push({lang:u.lang, voice:u.voice && u.voice.name, voiceLang:u.voice && u.voice.lang, text:u.text}); },
            cancel: function(){}, addEventListener: function(){}
          }
        });
      } catch (e) {}
    """
    try:
        pw = sync_playwright().start()
        exe = None
        for cand in ("/workspace/.pw-browsers/chromium-1243/chrome-linux64/chrome",
                     "/workspace/.pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell"):
            if os.path.isfile(cand):
                exe = cand
                break
        kw = {"headless": True, "args": ["--no-sandbox"]}
        if exe:
            kw["executable_path"] = exe
        browser = pw.chromium.launch(**kw)
    except Exception as e:                                   # noqa: BLE001
        print("  (skip chromium:", type(e).__name__, str(e)[:80], ")")
        return
    try:
        # 1) 기본(영어 브라우저) → en
        ctx = browser.new_context(locale="en-US")
        page = ctx.new_page()
        page.goto(url)
        page.wait_for_function("window.NH_I18N && window.NH_CLASSICS_UI")
        assert page.evaluate("document.documentElement.lang") == "en"
        assert page.evaluate("window.NH_I18N.lang") == "en"
        assert page.evaluate("window.NH_CLASSICS_UI.state.editionLang") == "en"
        assert page.evaluate("document.querySelectorAll('#tracks .trk').length") == 18
        assert page.evaluate("document.querySelector('#reader').getAttribute('lang')") == "en"
        assert "Read a passage" in page.evaluate("document.querySelector('[data-i18n=cx_reader_title]').textContent")
        ctx.close()

        # 2) 한국어 브라우저 → ko UI, 판본은 en(본문·음성 1:1 유지)
        ctx = browser.new_context(locale="ko-KR")
        page = ctx.new_page()
        page.goto(url)
        page.wait_for_function("window.NH_I18N && window.NH_CLASSICS_UI")
        assert page.evaluate("window.NH_I18N.lang") == "ko"
        assert page.evaluate("document.documentElement.lang") == "ko"
        txt = page.evaluate("document.querySelector('[data-i18n=cx_reader_title]').textContent")
        assert "본문 맛보기" in txt, txt
        assert page.evaluate("window.NH_CLASSICS_UI.state.lang") == "ko"
        # ko 판본이 없으므로 기본 판본(en)의 본문·음성만 쓴다 (1:1)
        assert page.evaluate("window.NH_CLASSICS_UI.state.editionLang") == "en"
        assert page.evaluate("document.querySelector('#reader').getAttribute('lang')") == "en"
        assert "Meditations" in page.evaluate("document.querySelector('[data-cx=title]').textContent")
        note = page.evaluate("document.getElementById('speechnote').textContent")
        assert "English" in note or "영어" in note, note
        ctx.close()

        # 3) ?lang=ja → ja UI
        ctx = browser.new_context(locale="en-US")
        page = ctx.new_page()
        page.goto(url + "?lang=ja")
        page.wait_for_function("window.NH_I18N && window.NH_CLASSICS_UI")
        assert page.evaluate("window.NH_I18N.lang") == "ja"
        assert "本文を読む" in page.evaluate("document.querySelector('[data-i18n=cx_reader_title]').textContent")
        ctx.close()

        # 4) Web Speech 폴백 — 같은 언어 음성만 사용(1:1), 다른 언어 음성으로 읽지 않음
        ctx = browser.new_context(locale="ko-KR")
        ctx.add_init_script(speech_stub)
        page = ctx.new_page()
        page.goto(url)

        page.wait_for_function("window.NH_I18N && window.NH_CLASSICS_UI")
        # ko UI + en 판본 → speak 은 en-US 음성 + 영어 본문만
        ok = page.evaluate("window.NH_CLASSICS_UI.speak()")
        assert ok is True
        sp = page.evaluate("window.__spoken[window.__spoken.length-1]")
        assert sp["lang"] == "en-US" and sp["voiceLang"] == "en-US", sp
        assert re.search(r"[A-Za-z]{4,}", sp["text"]) and not re.search(r"[\uac00-\ud7a3]", sp["text"])
        # ko 판본이 있으면 ko-KR 음성 + 한국어 본문으로 정확히 전환
        page.evaluate("""() => {
          window.NH_CLASSICS.editions.ko = {lang:'ko', speechLang:'ko-KR', audioBase:'', tracks:[], duration_s:0,
            text:{title:'테스트 절', paragraphs:['안녕하세요. 이것은 한국어 본문입니다.']}};
          window.NH_CLASSICS_UI.apply('ko');
        }""")
        assert page.evaluate("window.NH_CLASSICS_UI.state.editionLang") == "ko"
        assert page.evaluate("window.NH_CLASSICS_UI.speak()") is True
        sp2 = page.evaluate("window.__spoken[window.__spoken.length-1]")
        assert sp2["lang"] == "ko-KR" and sp2["voiceLang"] == "ko-KR", sp2
        assert "안녕하세요" in sp2["text"]
        # 일치 음성이 없으면 다른 언어로 읽지 않고 false
        page.evaluate("window.__voices.splice(0, window.__voices.length, {name:'JA', lang:'ja-JP'});")
        page.evaluate("window.NH_CLASSICS_UI.apply('en')")
        before = page.evaluate("window.__spoken.length")
        assert page.evaluate("window.NH_CLASSICS_UI.speak()") is False
        assert page.evaluate("window.__spoken.length") == before
        assert page.evaluate("window.NH_CLASSICS_UI.pickVoice('en')") is None
        ctx.close()
    finally:
        try:
            browser.close(); pw.stop()
        except Exception:                                    # noqa: BLE001
            pass


# ── ⑦ 판매처 매트릭스 + 제출 패키지 ─────────────────────────────────────────────
def test_distribution_matrix():
    dist = CP.load_distribution()
    errs = CP.validate_distribution(dist)
    assert errs == [], errs
    blocked = dist["blocked_platforms"]
    # 2026-12-22 긴급 정정 — Google Play Books 비승인, Kobo 퍼블릭 도메인 금지
    assert blocked["google_play_books"]["status"] == "suspended_appeal"
    assert blocked["google_play_books_audiobooks"]["status"] == "suspended_appeal"
    assert blocked["kobo"]["status"] == "pd_banned"
    assert blocked["draft2digital"]["status"] == "pd_banned"
    assert blocked["streetlib"]["status"] == "paid_skip"
    # 이 두 플랫폼은 어떤 언어의 matrix 에도, 어떤 제출 패키지에도 없어야 한다
    for lang in CP.SUPPORTED_LANGS:
        ids = [r["channel"] for r in dist["matrix"][lang]]
        assert "google_play_books" not in ids and "google_play_books_audiobooks" not in ids, lang
        assert "kobo" not in ids, lang
        for row in dist["matrix"][lang]:
            assert row["status"] in CP.USABLE_STATUSES, (lang, row["channel"], row["status"])
            assert row["status"] not in CP.BLOCKED_STATUSES
    for slug in ("meditations-en", "walden-en"):
        for fmt in CP.FORMAT_SUPPORTS:
            pkg = _load("data/classics-packages/%s_en_%s.json" % (slug, fmt))
            cids = [c["channel"] for c in pkg["channels"]]
            assert "google_play_books" not in cids and "kobo" not in cids
    # 모든 언어 × 포맷 1:1 매핑 존재
    for lang in CP.SUPPORTED_LANGS:
        for fmt in CP.FORMAT_SUPPORTS:
            assert CP.channels_for_format(dist, lang, fmt), "%s/%s 채널 없음" % (lang, fmt)
    # 정직한 상태 코드 — 바로 업로드 가능한 곳과 계정 1회 필요한 곳
    en = {r["channel"]: r["status"] for r in dist["matrix"]["en"]}
    assert en["gumroad"] == "live" and en["itch_io"] == "live"
    assert en["payhip"] == "ready" and en["ko_fi"] == "pending_2fa"
    assert en["amazon_kdp"] == "needs_account" and en["apple_books"] == "needs_account"
    assert en["authors_republic"] == "needs_account"
    ko = {r["channel"]: r["status"] for r in dist["matrix"]["ko"]}
    assert ko["bookk"] == "live" and ko["ctee"] == "live"
    # live 는 증거 필수
    for lang in CP.SUPPORTED_LANGS:
        for row in dist["matrix"][lang]:
            if row["status"] == "live":
                assert row.get("evidence") or CP.channel_info(dist, row["channel"]).get("evidence")
    # 3형식 meaning
    assert set(CP.FORMAT_SUPPORTS) == {"ebook_only", "ebook_and_audio", "audio_only"}


def test_submission_packages():
    dist = CP.load_distribution()
    # meditations-en(en) — 세 형식 모두 ready, 검증 오류 0
    for fmt in CP.FORMAT_SUPPORTS:
        pkg = _load("data/classics-packages/meditations-en_en_%s.json" % fmt)
        assert pkg["status"] == "ready_for_upload", (fmt, pkg.get("blocked_reasons"), pkg.get("validate_errors"))
        assert pkg["lang"] == "en" and pkg["metadata_lang"] == "en" and pkg["currency"] == "USD"
        assert CP.validate_submission_package(pkg, dist) == [], fmt
        kinds = CP._kind_set(pkg["files"])
        if fmt == "ebook_only":
            assert "pdf" in kinds and "epub" in kinds and not (kinds & CP._AUDIO_KINDS)
            assert pkg["warnings"] == []          # 오디오 누락 경고 없음
        elif fmt == "ebook_and_audio":
            assert {"pdf", "epub"} <= kinds and (kinds & CP._AUDIO_KINDS)
        else:
            assert (kinds & CP._AUDIO_KINDS) and "pdf" not in kinds and "epub" not in kinds
        # 같은 언어 파일만
        for f in pkg["files"]:
            assert f["lang"] == "en"
    # walden-en — 오디오 미생성이라 ebook_only 만 ready(정직)
    w_eb = _load("data/classics-packages/walden-en_en_ebook_only.json")
    w_ea = _load("data/classics-packages/walden-en_en_ebook_and_audio.json")
    w_ao = _load("data/classics-packages/walden-en_en_audio_only.json")
    assert w_eb["status"] == "ready_for_upload" and CP.validate_submission_package(w_eb, dist) == []
    assert w_ea["status"] == "blocked" and "missing_audio:en" in w_ea["blocked_reasons"]
    assert w_ao["status"] == "blocked" and "missing_audio:en" in w_ao["blocked_reasons"]

    # 오류 차단 검증 — 한국어 판본을 영어 채널에 올리는 식
    mixed = {"lang": "en", "metadata_lang": "en", "currency": "USD", "format_support": "ebook_only",
             "pages": 117, "files": [{"kind": "pdf", "lang": "en", "path": "a/book_ko.pdf"},
                                     {"kind": "epub", "lang": "en", "path": "a/book_en.epub"}],
             "channels": ["gumroad"]}
    errs = CP.validate_submission_package(mixed, dist)
    assert any("foreign_lang_file" in x for x in errs)
    # ebook_only 에 오디오 파일/경고 포함 → 오류
    wrong = {"lang": "en", "metadata_lang": "en", "currency": "USD", "format_support": "ebook_only",
             "pages": 117,
             "files": [{"kind": "pdf", "lang": "en", "path": "book_en.pdf"},
                       {"kind": "epub", "lang": "en", "path": "book_en.epub"},
                       {"kind": "audio", "lang": "en", "path": "track-01.mp3"}],
             "channels": ["amazon_kdp"], "warnings": ["audio missing for en"]}
    errs2 = CP.validate_submission_package(wrong, dist)
    assert any("audio_not_allowed" in x for x in errs2) and any("ebook_only_audio_warning" in x for x in errs2)
    # 채널-언어 불일치(한국 채널 bookk 를 영어 패키지에)
    wrong2 = {"lang": "en", "metadata_lang": "en", "currency": "USD", "format_support": "ebook_only",
              "pages": 117, "files": [{"kind": "pdf", "lang": "en", "path": "book_en.pdf"},
                                       {"kind": "epub", "lang": "en", "path": "book_en.epub"}],
              "channels": ["bookk"]}
    assert any("channel_not_for_lang" in x for x in CP.validate_submission_package(wrong2, dist))
    # 채널-형식 불일치(gumroad 는 ebook_and_audio 인데 ebook_only 패키지)
    wrong3 = dict(wrong2, channels=["gumroad"])
    assert any("channel_format_mismatch" in x for x in CP.validate_submission_package(wrong3, dist))
    # 금지 플랫폼을 채널로 넣으면 차단
    wrong4 = dict(wrong2, channels=["google_play_books"])
    assert any("channel_not_for_lang" in x for x in CP.validate_submission_package(wrong4, dist))


# ── ⑧ 중복 제외 목록 · 품질 기준 · GPB 원작 전용 트랙 (2026-12-23) ──────────────
def test_muse_exclusions():
    doc = CP.load_exclusions()
    ids = {r["id"] for r in doc["excluded"]}
    for want in ("pride-and-prejudice", "frankenstein", "alice-in-wonderland", "sherlock-holmes", "dracula",
                 "walden", "crime-and-punishment", "the-yellow-wallpaper", "little-women", "a-christmas-carol",
                 "the-picture-of-dorian-gray", "the-great-gatsby", "jekyll-and-hyde", "jane-eyre", "the-prince",
                 "wuthering-heights", "huckleberry-finn", "treasure-island", "the-time-machine",
                 "anne-of-green-gables", "meditations"):
        assert want in ids, want
    assert doc.get("muse_ai_count") == 20
    # 대조 — 문장형 제목·별칭·국문 제목 모두 걸린다. 동명 일부만 맞는 일반 고전은 통과
    assert CP.exclusion_hit("Pride and Prejudice", "오만과 편견") == "pride-and-prejudice"
    assert CP.exclusion_hit("The Adventures of Sherlock Holmes", "셜록 홈즈") == "sherlock-holmes"
    assert CP.exclusion_hit("Walden, and On The Duty Of Civil Disobedience", "월든") == "walden"
    assert CP.exclusion_hit("The Prince", "군주론") == "the-prince"
    assert CP.exclusion_hit("Meditations", "명상록") == "meditations"
    assert CP.exclusion_hit("The Republic", "국가") == ""
    # 현재 카탈로그 — 제외 항목은 queued 가 아니라 excluded, next 에 없다
    cat = _load("data/classics.json")
    st = _load("data/classics-state.json")
    excluded = {it["gid"] for it in cat["items"] if it.get("status") == "excluded"}
    assert 1232 in excluded, "군주론(The Prince) 이 제외되지 않았다"
    assert cat.get("exclusions") == "data/classics-exclusions.json" and cat.get("excluded_count") == len(excluded)
    assert all(n.get("gid") not in excluded for n in st.get("next") or [])
    prod = {it["gid"] for it in cat["items"] if it.get("status") == "produced"}
    assert {205, 2680} <= prod
    rq = _load("data/classics-requests.json")
    assert all(x.get("status") == "excluded" for x in rq.get("items") or [] if int(x.get("gid") or 0) in excluded)


def test_quality_standards():
    doc = CP.load_quality_standards()
    std = doc["standards"]
    assert std["single_volume"]["required"] is True
    assert std["min_pages"]["pages"] == CP.MIN_PAGES == 100
    assert std["default_lang"]["value"] == CP.DEFAULT_LANG == "en"
    assert std["audio_lang_1to1"]["required"] is True
    assert std["cover"]["required"] is True and std["interior"]["required"] is True
    assert std["design_review"]["required"] is True
    good = {"pages": 120, "single_volume": True, "lang": "en", "voice": "en-US-GuyNeural",
            "cover_grade": True, "interior_grade": True, "design_review": True}
    assert CP.quality_standards_violations(good) == []
    bad = {"pages": 99, "single_volume": False, "lang": "ko", "voice": "en-US-GuyNeural"}
    reasons = CP.quality_standards_violations(bad)
    assert any("single_volume" in r for r in reasons)
    assert any("pages_below_100" in r for r in reasons)
    assert any("voice_lang_mismatch" in r for r in reasons)
    assert any("cover_grade_unverified" in r for r in reasons)
    assert any("design_review_unverified" in r for r in reasons)


def test_gpb_original_only_track():
    doc = CP.load_gpb_track()
    assert doc["id"] == "gpb_original_only"
    assert doc["public_domain_allowed"] is False and doc["requires_original"] is True
    assert doc["min_pages"] == 100 and doc["classics_track"] == "blocked"
    assert {t["id"] for t in doc["tracks"]} == {"gpb-track-1", "gpb-track-2", "gpb-track-3"}
    # 고서(퍼블릭 도메인) 0건 차단
    for w in ({"origin": "public_domain", "public_domain": True, "self_authored": False, "track_id": None, "pages": 117},
              {"origin": "classics", "public_domain": False, "self_authored": True, "track_id": "gpb-track-1", "pages": 120},
              {"origin": "original", "public_domain": True, "self_authored": True, "track_id": "gpb-track-1", "pages": 120}):
        assert any("gpb_public_domain_blocked" in r for r in CP.gpb_original_only_violations(w))
    # 자체 창작 실용 단행본 3트랙만 통과
    for t in ("gpb-track-1", "gpb-track-2", "gpb-track-3"):
        assert CP.gpb_original_only_violations({"origin": "original", "public_domain": False, "self_authored": True,
                                                "track_id": t, "pages": 120}) == []
    bad = CP.gpb_original_only_violations({"origin": "original", "public_domain": False, "self_authored": False,
                                           "track_id": "gpb-track-9", "pages": 60})
    assert any("gpb_not_self_authored" in r for r in bad)
    assert any("gpb_track_not_allowed" in r for r in bad)
    assert any("gpb_pages_below_100" in r for r in bad)
    # 배포 매트릭스에는 GPB 가 여전히 없다
    dist = CP.load_distribution()
    for lang in CP.SUPPORTED_LANGS:
        assert "google_play_books" not in [r["channel"] for r in dist["matrix"][lang]]
    assert any("gpb_original_only" in r for r in dist["rules"])
    for slug in ("meditations-en", "walden-en"):
        for fmt in CP.FORMAT_SUPPORTS:
            pkg = _load("data/classics-packages/%s_en_%s.json" % (slug, fmt))
            assert "google_play_books" not in [c["channel"] for c in pkg["channels"]]


def main() -> int:
    fails = []
    fns = [test_single_volume_gate, test_min_pages_gate, test_single_language_gate, test_audio_lang_match,
           test_rebuilt_editions, test_web_page_static, test_web_page_auto_switch_playwright,
           test_distribution_matrix, test_submission_packages,
           test_muse_exclusions, test_quality_standards, test_gpb_original_only_track]
    for fn in fns:
        try:
            fn()
            print("OK   ", fn.__name__)
        except AssertionError as e:
            fails.append("%s: %s" % (fn.__name__, e))
            print("FAIL ", fn.__name__, "-", str(e)[:300])
        except Exception as e:                               # noqa: BLE001
            fails.append("%s: %s: %s" % (fn.__name__, type(e).__name__, str(e)[:200]))
            print("ERR  ", fn.__name__, "-", type(e).__name__, str(e)[:200])
    if fails:
        print("FAILED", len(fails), "건")
        return 1
    print("OK — 고서 정책 회귀 테스트 통과")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
