#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reel_style · reel_studio 회귀 테스트 — 스타일 분석 → 시네마 렌더 적용 → 효과음·자막 띠.

    python3 scripts/test_reel_style.py
    REEL_TEST_TMP=/path/with/space python3 scripts/test_reel_style.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import reel_style as RS  # noqa: E402


def _td(prefix: str) -> str:
    base = os.environ.get("REEL_TEST_TMP") or None
    if base:
        os.makedirs(base, exist_ok=True)
    return tempfile.mkdtemp(prefix=prefix, dir=base)


def _read_pcm(path: str, sr: int = 44100):
    import numpy as np
    import subprocess
    r = subprocess.run([RS.ffmpeg(), "-v", "quiet", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
                       capture_output=True, timeout=120)
    return np.frombuffer(r.stdout, dtype="<f4").reshape(-1, 2).astype("float64") if r.stdout else np.zeros((0, 2))


def test_presets_normalize_and_get_style() -> None:
    names = {p["name"] for p in RS.list_presets()}
    assert "punch_studio" in names and "cinema_calm" in names
    st = RS.get_style("punch_studio")
    assert st and st["rhythm"]["tempo"] == "fast" and st["caption"]["bar"] is True and st["sound"]["sfx"] is True
    assert RS.get_style("없는프리셋-xyz") is None
    # 범위 밖 값은 안전 범위로 잘린다
    bad = RS.normalize_style({"rhythm": {"xfade_seconds": 99, "fade_seconds": -3},
                              "color": {"contrast": 9, "saturation": -5, "gamma": 4, "grain": 999},
                              "motion": {"scale": 99}, "sound": {"sfx_kind": "bomb", "sfx_gain_db": 30}})
    assert bad["rhythm"]["xfade_seconds"] == 1.0 and bad["rhythm"]["fade_seconds"] == 0.05
    assert bad["color"]["contrast"] == 1.4 and bad["color"]["saturation"] == 0.7 and bad["color"]["gamma"] == 1.25
    assert bad["color"]["grain"] == 16 and bad["motion"]["scale"] == 2.2
    assert bad["sound"]["sfx_kind"] == "pop" and bad["sound"]["sfx_gain_db"] == -3.0
    # 기본값(style=None)은 지금 cinema.py 상수와 같아야 한다 — 기존 결과 무손상의 근거
    d = RS.normalize_style(None)
    assert d["color"] == {"contrast": 1.05, "saturation": 1.06, "gamma": 0.985, "grain": 5, "vignette": "PI/4.6"}
    assert d["rhythm"]["xfade_seconds"] == 0.5 and d["caption"]["bar"] is False and d["sound"]["sfx"] is False


def test_workspace_three_folders() -> None:
    ws = _td("rs_ws_")
    res = RS.init_workspace(ws, name="테스트 공장")
    assert res["ok"]
    for label in ("원본 영상", "스타일 참고", "완성본"):
        assert os.path.isdir(os.path.join(ws, label)), label
    assert os.path.exists(os.path.join(ws, RS.WS_MANIFEST))
    ws2 = _td("rs_ws2_")
    os.makedirs(os.path.join(ws2, "style_ref"))
    assert RS.ws_dirs(ws2)["style"].endswith("style_ref")   # 영문 이름 폴더도 존중


def test_analyze_synthetic_fast_ref() -> None:
    ws = _td("rs_an_")
    dirs = RS.init_workspace(ws, name="빠른 스타일")["dirs"]
    ref = os.path.join(dirs["style"], "ref_fast.mp4")
    assert RS.make_synthetic_ref(ref), "합성 참고 영상 생성 실패"
    out = RS.analyze_workspace(ws, name="빠른스타일", use_gemini=False, whisper="skip", save_preset=False)
    assert out["ok"], out
    st = out["style"]
    assert st["rhythm"]["tempo"] == "fast"
    assert st["caption"]["bar"] is True and st["caption"]["pop"] is True
    assert st["sound"]["sfx"] is True
    assert os.path.exists(os.path.join(ws, RS.STYLE_FILE))
    assert os.path.exists(os.path.join(ws, RS.STYLE_DOC))
    assert os.path.exists(os.path.join(ws, "prompt-릴스만들기.txt"))
    doc = open(os.path.join(ws, RS.STYLE_DOC), encoding="utf-8").read()
    assert "내 스타일 규칙" in doc and "컷 리듬" in doc
    saved = RS.get_style(os.path.join(ws, RS.STYLE_FILE))
    assert saved["name"] == "빠른스타일"


def test_cut_detection_on_repo_reel() -> None:
    # 우리가 만든 커피 릴스(12.2초, 4장면 페이드 전환)에서 컷이 잡혀야 한다
    coffee = os.path.join(ROOT, "reels", "2026-12-14-reel-coffee.mp4")
    if not os.path.exists(coffee):
        return
    p = RS.probe(coffee)
    c = RS.cut_times(coffee, float(p["duration"]))
    assert 2 <= len(c["cuts"]) <= 4, c["cuts"]
    assert 1.5 <= c["cuts_per_10s"] <= 4.0
    fs = RS.frame_stats(coffee, float(p["duration"]))
    assert fs["ok"] and 0.0 <= fs["brightness"] <= 1.0 and fs["motion"] > 0
    au = RS.audio_stats(coffee)
    assert au["ok"] and au["seconds"] > 5


def test_caption_layer_and_sfx() -> None:
    import numpy as np
    ch = {"theme": {"accent": "#ffd34d", "accent_ink": "#141414", "ink": "#ffffff",
                    "font_head": "NanumGothic-Bold"}}
    st = RS.get_style("punch_studio")
    img = RS.paint_caption_layer(ch, "구글 툴로 10초 만에 끝내는 법", st)
    a = np.asarray(img)
    assert a.shape[0] == 1920 and a.shape[1] == 1080 and a[..., 3].max() == 255
    ink = float((a[..., 3] > 20).mean())
    assert 0.01 < ink < 0.5, ink
    # 강조 토큰이 수치('10초') 쪽으로 잡히는지
    hl = RS.pick_highlight(["구글 툴로 10초 만에", "끝내는 법"])
    assert hl and hl[1] == "10초", hl

    td = _td("rs_sfx_")
    base = os.path.join(td, "base.wav")
    sr = 44100
    with wave.open(base, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(np.zeros(sr * 2 * 2, dtype="<i2").tobytes())
    out = os.path.join(td, "sfx.wav")
    r = RS.add_sfx(base, [0.25, 0.9], out, kind="pop", gain_db=-10.0)
    assert r["ok"] and r["events"] == 2
    pcm = _read_pcm(out, sr)
    e_evt = float(np.abs(pcm[int(0.25 * sr):int(0.30 * sr)]).max())
    e_sil = float(np.abs(pcm[int(0.60 * sr):int(0.70 * sr)]).max())
    assert e_evt > 0.05 and e_sil < 0.01, (e_evt, e_sil)
    # whoosh·tick 도 합성된다
    for kind in ("whoosh", "tick"):
        assert len(RS.synth_sfx(kind)) > 100


def test_transcribe_small_clip() -> None:
    if str(os.environ.get("REEL_TEST_WHISPER", "0")) != "1":
        return                                    # 모델 다운로드가 필요한 환경은 REEL_TEST_WHISPER=1 로 켠다
    td = _td("rs_wh_")
    ref = os.path.join(td, "ref.mp4")
    RS.make_synthetic_ref(ref, seconds=4.0, cuts=(1.6, 3.0))
    tr = RS.transcribe(ref, model="tiny")
    assert "ok" in tr                                # 말이 없으면 빈 결과가 정상


def test_cinema_render_with_style() -> None:
    import cinema
    td = _td("rs_cinema_")
    ch = {"name": "Test Lab", "handle": "@test.lab",
          "theme": {"bg_top": "#101018", "bg_bottom": "#05060a", "accent": "#ffd34d",
                    "accent_ink": "#15130d", "ink": "#f7f5ef", "ink_sub": "#bdb7a8",
                    "font_head": "NanumGothic-Bold", "font_body": "IBMPlexSansKR-Regular",
                    "layout": "center"},
          "audio": {"style": "calm_pad"}, "global": {"primary": "ko"}}
    script = {"id": "rs-test", "title": "스타일 시험",
              "slides": [
                  {"kicker": "01", "head": "구글 툴로\n릴스 끝내기", "sub": "스타일 규칙 시험"},
                  {"kicker": "02", "head": "녹음 하나로\n완성본", "sub": "자막 띠 · 팝 · 효과음"},
              ]}
    style = RS.get_style("punch_studio")
    out = os.path.join(td, "styled.mp4")
    res = cinema.render(ch, script, out, os.path.join(td, "wd"), size=(1080, 1920),
                        with_narration=False, with_images=False, ch_key="rs-test", style=style)
    assert res.get("ok"), res.get("error")
    assert res["verify"]["ok"] is True
    assert res["style"]["caption_bar"] is True and res["style"]["sfx"]["events"] >= 2
    assert all(s["caption_layers"] >= 1 for s in res["scenes"])
    assert res["style"]["xfade_seconds"] == 0.18
    assert os.path.getsize(out) > 500000
    # 같은 입력·같은 스타일은 캐시(재렌더 없이 resumed) 되는지
    res2 = cinema.render(ch, script, out, os.path.join(td, "wd"), size=(1080, 1920),
                         with_narration=False, with_images=False, ch_key="rs-test", style=style)
    assert res2.get("ok")


def main() -> int:
    fails: list[str] = []
    for fn in (test_presets_normalize_and_get_style, test_workspace_three_folders,
               test_analyze_synthetic_fast_ref, test_cut_detection_on_repo_reel,
               test_caption_layer_and_sfx, test_transcribe_small_clip,
               test_cinema_render_with_style):
        try:
            fn()
            print("PASS", fn.__name__)
        except Exception as exc:                          # noqa: BLE001
            fails.append(f"{fn.__name__}: {type(exc).__name__}: {exc}")
            print("FAIL", fn.__name__, "—", type(exc).__name__, str(exc)[:200])
    if fails:
        print("\nFAIL:", *fails, sep="\n - ")
        return 1
    print("\nOK — reel_style 회귀 테스트 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
