#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""motion_patterns · lyric_video · brand_kit 회귀 테스트
(2026-12-21 @grit_park_ 릴스 2건 — 오픈소스 모션 패턴/가사 영상 · 구글 무료 툴 흡수)

    python3 scripts/test_motion_lyric.py
    REEL_TEST_TMP=/path/with/space python3 scripts/test_motion_lyric.py
"""
from __future__ import annotations

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import motion_patterns as MP  # noqa: E402
import lyric_video as LV  # noqa: E402
import brand_kit as BK  # noqa: E402
import reel_style as RS  # noqa: E402

CH = {"theme": {"bg_top": "#101a2b", "bg_bottom": "#04060c", "accent": "#ffd29a",
                "ink": "#f7f5ef", "ink_sub": "#b9b2a6", "font_head": "NanumGothic-Bold"}}


def _td(prefix: str) -> str:
    base = os.environ.get("REEL_TEST_TMP") or None
    if base:
        os.makedirs(base, exist_ok=True)
    return tempfile.mkdtemp(prefix=prefix, dir=base)


def test_patterns_render() -> None:
    import numpy as np
    assert len(MP.PATTERNS) >= 12 and "synthwave" in MP.PATTERNS and "hud" in MP.PATTERNS
    a = np.asarray(MP.paint("synthwave", CH, size=(270, 480), index=1), dtype=np.float32)
    b = np.asarray(MP.paint("synthwave", CH, size=(270, 480), index=1), dtype=np.float32)
    c = np.asarray(MP.paint("synthwave", CH, size=(270, 480), index=3), dtype=np.float32)
    assert a.shape == (480, 270, 3) and a.std() > 10
    assert (a == b).all() and (a != c).any()           # 결정적 · 장면 index 에 따라 달라진다
    for nm in MP.PATTERNS:
        im = np.asarray(MP.paint(nm, CH, size=(180, 320), index=0), dtype=np.float32)
        assert im.shape == (320, 180, 3), nm
    # 모르는 이름 → 최소(그라데이션)로 안전 폴백
    m = MP.paint("없는패턴", CH, size=(90, 160))
    assert m.size == (90, 160)


def test_style_presets_carry_patterns() -> None:
    names = {p["name"] for p in RS.list_presets()}
    for k in ("synthwave_grid", "hud_cyber", "bauhaus_flat", "pixel_arcade", "glass_soft", "lineboil_doodle"):
        assert k in names, k
    st = RS.get_style("synthwave_grid")
    assert st["pattern"] == "synthwave" and st["rhythm"]["tempo"] == "medium"
    assert RS.normalize_style({"pattern": " HUD "})["pattern"] == "hud"
    assert RS.normalize_style(None)["pattern"] == ""


def test_lyrics_parsing_and_timing() -> None:
    p = LV.parse_lyrics("[00:01.50] First line\n[00:04.20] Second line here\n")
    assert len(p) == 2 and p[0]["t"] == 1.5 and p[1]["text"] == "Second line here"
    plain = LV.parse_lyrics("한 줄\n두 번째 줄\n세 번째 줄")
    assert all(x["t"] is None for x in plain)
    timed = LV.build_timed(plain, 12.0)
    assert len(timed) == 3
    assert timed[0]["start"] >= 0.3 and timed[-1]["end"] <= 12.0
    starts = [x["start"] for x in timed]
    assert starts == sorted(starts)
    # 각 줄의 단어 시각이 줄 안에서 증가한다
    for ln in timed:
        ws = ln["words"]
        assert ws and ws[0]["start"] >= ln["start"] - 0.01
        for i in range(1, len(ws)):
            assert ws[i]["start"] >= ws[i - 1]["start"]
    ass = LV.build_ass(timed, CH, title="T", handle="@h", duration=12.0)
    assert "Dialogue:" in ass and "ScriptType: v4.00+" in ass and "\\fscx116" in ass
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass


def test_lyric_video_render() -> None:
    import bgm_library as BG
    import cinema
    wd = _td("rs_lyric_")
    music = os.path.join(wd, "song.wav")
    assert BG.build_track("life_bright", 9.0, music).get("ok")
    lyrics = "[00:00.50] 첫 번째 가사\n[00:03.20] 두 번째 가사가 흐릅니다\n[00:06.10] 세 번째 가사"
    out = os.path.join(wd, "lyric.mp4")
    res = LV.render(music, lyrics, out=out, title="Test", handle="@test", preset="glass_soft",
                    seconds=8.5, workdir=os.path.join(wd, "w"))
    assert res.get("ok"), res.get("error") or res.get("verify")
    p = cinema.probe(out)
    assert p["vcodec"] == "h264" and (p["width"], p["height"]) == (1080, 1920) and p["acodec"] == "aac"
    assert abs(float(p["duration"]) - 8.5) < 1.2
    assert res["lines"] == 3 and res["verify"]["ok"] is True
    assert res["pattern"] == "glass"


def test_brand_kit() -> None:
    sample = """<html><head><title>해봄 스튜디오 — 생활 도구</title>
    <meta name="description" content="생활 꿀팁과 도구를 정리합니다.">
    <meta property="og:site_name" content="해봄 스튜디오">
    <style>:root{--a:#2f9e6e} body{font-family:'NanumGothic', sans-serif}</style></head>
    <body><h1>생활 꿀팁</h1><h2>구글 도구</h2></body></html>"""
    brand = BK.extract_brand(sample, "https://example.com")
    dna = BK.build_dna(brand)
    assert dna["name"] == "해봄 스튜디오" and dna["palette"]["accent"] == "#2f9e6e"
    assert any("Nanum" in f for f in dna["fonts"])
    copy = BK.draft_copy_fallback(dna, "생활 꿀팁")
    assert copy["hook"] and copy["caption"] and len(copy["ad_copy"]) == 3 and copy["hashtags"]
    wd = _td("rs_brand_")
    card = BK.render_card(dna, os.path.join(wd, "feed.png"), size=(1080, 1080),
                          headline=copy["hook"], sub=copy["ad_copy"][0], badge="TEST")
    from PIL import Image
    assert Image.open(card).size == (1080, 1080)
    story = BK.render_card(dna, os.path.join(wd, "story.png"), size=(1080, 1920),
                           headline=copy["hook"], sub="", badge="TEST")
    assert Image.open(story).size == (1080, 1920)
    # 색이 없는 사이트 → 해시 고정 강조색(결정적)
    d2a = BK.build_dna(BK.extract_brand("<html><title>무채색</title></html>", "https://x.kr"))
    d2b = BK.build_dna(BK.extract_brand("<html><title>무채색</title></html>", "https://x.kr"))
    assert d2a["palette"]["accent"] == d2b["palette"]["accent"]


def test_cinema_render_with_pattern_preset() -> None:
    import cinema
    wd = _td("rs_pat_")
    ch = {"name": "Test", "handle": "@t", "theme": dict(CH["theme"], bg_top="#101a2b", bg_bottom="#04060c"),
          "audio": {"style": "calm_pad"}, "global": {"primary": "ko"}}
    script = {"id": "pat", "title": "패턴 시험", "slides": [
        {"kicker": "01", "head": "신스웨이브\n패턴 배경", "sub": "motion_patterns"},
        {"kicker": "02", "head": "다음 장면", "sub": "0.32초 전환"}]}
    out = os.path.join(wd, "pat.mp4")
    res = cinema.render(ch, script, out, os.path.join(wd, "w"), size=(1080, 1920),
                        with_narration=False, with_images=False, ch_key="rs-pat",
                        style=RS.get_style("synthwave_grid"))
    assert res.get("ok"), res.get("error")
    assert res["verify"]["ok"] is True
    assert all(str(s.get("bg", "")).startswith("pattern:synthwave") for s in res["scenes"])
    assert res["style"]["name"] == "synthwave_grid"


def main() -> int:
    fails: list[str] = []
    for fn in (test_patterns_render, test_style_presets_carry_patterns,
               test_lyrics_parsing_and_timing, test_brand_kit,
               test_lyric_video_render, test_cinema_render_with_pattern_preset):
        try:
            fn()
            print("PASS", fn.__name__)
        except Exception as exc:                          # noqa: BLE001
            fails.append(f"{fn.__name__}: {type(exc).__name__}: {exc}")
            print("FAIL", fn.__name__, "—", type(exc).__name__, str(exc)[:200])
    if fails:
        print("\nFAIL:", *fails, sep="\n - ")
        return 1
    print("\nOK — motion·lyric·brand 회귀 테스트 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
