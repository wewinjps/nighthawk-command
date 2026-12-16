#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bgm_library 회귀 테스트 — 분위기 자동 선택 · 자체 합성 라이브러리 · 덕킹 · 무음 차단 게이트.

    python3 scripts/test_bgm.py [--sample path/to/short.mp4]
"""
from __future__ import annotations

import argparse
import ast
import os
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import bgm_library as BG  # noqa: E402


def _write_sine_wav(path: str, seconds: float, bursts: list[tuple[float, float]],
                    freq: float = 660.0, sr: int = 44100, amp: float = 0.6) -> str:
    import numpy as np
    n = int(seconds * sr)
    x = np.zeros(n, dtype=np.float64)
    t = np.arange(n) / sr
    gate = np.zeros(n, dtype=np.float64)
    for a, b in bursts:
        gate[int(a * sr): int(b * sr)] = 1.0
    edge = int(0.02 * sr)
    if edge > 2:
        k = np.ones(edge) / edge
        gate = np.convolve(gate, k, mode="same")
    x = amp * gate * np.sin(2 * np.pi * freq * t)
    pcm = np.clip(x * 32767, -32768, 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


def _read_mono(path: str, sr: int = 8000):
    import numpy as np
    r = subprocess.run([BG._ffmpeg(), "-v", "quiet", "-i", path, "-f", "f32le", "-ac", "1",
                        "-ar", str(sr), "-"], capture_output=True, timeout=180)
    return np.frombuffer(r.stdout, dtype="<f4").astype("float64")


def _band_rms(x, sr: int, f0: float, f1: float) -> float:
    import numpy as np
    if not len(x):
        return 0.0
    X = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1.0 / sr)
    sel = (f >= f0) & (f <= f1)
    return float(np.sqrt(X[sel].sum() / max(1, len(x) ** 2)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", default="")
    a = ap.parse_args()
    fails: list[str] = []

    # ① ast.parse — 수정 파일 전부
    for f in ("bgm_library.py", "cinema.py", "yt_channels.py", "social_dispatch.py", "ig_reels.py"):
        src = open(os.path.join(HERE, f), encoding="utf-8").read()
        try:
            ast.parse(src, filename=f)
        except SyntaxError as exc:
            fails.append(f"ast.parse 실패 {f}: {exc}")
    print("① ast.parse 5파일 OK" if not fails else f"① ast.parse 실패 {fails}")

    # ② 분위기 자동 선택
    cases = [
        ("구독료, 1년이면 얼마일까? — 새는 돈 3분 점검", "finance_calm"),
        ("월급·가계부·고정비 절약법", "finance_calm"),
        ("아침이 달라지는 커피 한 잔 — 직구 생활템 리뷰", "life_bright"),
        ("무기력할 때 뇌를 깨우는 1가지 습관 — 역행자", "motivation_emotional"),
        ("3 a.m. Wide awake — 수면 힐링", "calm_pad"),
    ]
    for text, want in cases:
        got = BG.pick_mood(text)
        if got != want:
            fails.append(f"pick_mood({text[:20]}…) = {got}, 기대 {want}")
    fallback = BG.pick_mood("zzz 무관한 문장", default="motivation_emotional")
    if fallback != "motivation_emotional":
        fails.append(f"pick_mood 기본값 미준수: {fallback}")
    print("② 분위기 자동 선택 5/5" if not [x for x in fails if "pick_mood" in x] else "② 실패")

    # ③ 라이브러리 4종 — 존재·음량(-14 LUFS)·무음 0
    lib = {}
    for mood in BG.MOODS:
        p = BG.library_path(mood)
        g = BG.audio_gate(p, target=-14.0, tol=1.5, max_silence=0.5, max_silence_ratio=0.02)
        lib[mood] = {"ok": g["ok"], "lufs": g["lufs"], "tp": g["true_peak"], "sil": g["max_silence_s"]}
        if not g["ok"]:
            fails.append(f"라이브러리 {mood} 게이트 실패: {g['problems']}")
    print("③ 라이브러리 4종:", lib)

    with tempfile.TemporaryDirectory() as td:
        # ④ 덕킹 — 말하는 구간에서 BGM 대역(50~250Hz)이 실제로 내려가는지
        bgm_wav = os.path.join(td, "bgm.wav")
        bt = BG.build_track("finance_calm", 8.0, bgm_wav)
        if not bt.get("ok"):
            fails.append("build_track 실패: " + str(bt.get("error")))
        narr = _write_sine_wav(os.path.join(td, "narr.wav"), 8.0, [(1.0, 3.0), (4.2, 6.2)])
        out_d = os.path.join(td, "duck.wav")
        out_n = os.path.join(td, "noduck.wav")
        md = BG.mix_with_narration(bgm_wav, narr, out_d, duck=True)
        mn = BG.mix_with_narration(bgm_wav, narr, out_n, duck=False)
        if not (md.get("ok") and mn.get("ok")):
            fails.append(f"mix 실패 duck={md.get('error')} noduck={mn.get('error')}")
        else:
            sr = 8000
            xd, xn = _read_mono(out_d, sr), _read_mono(out_n, sr)
            sp, gp = slice(int(1.2 * sr), int(2.8 * sr)), slice(int(3.3 * sr), int(4.0 * sr))
            rd = _band_rms(xd[sp], sr, 50, 250) / max(1e-9, _band_rms(xd[gp], sr, 50, 250))
            rn = _band_rms(xn[sp], sr, 50, 250) / max(1e-9, _band_rms(xn[gp], sr, 50, 250))
            g = BG.audio_gate(out_d, target=-14.0, tol=2.0)
            lib["duck"] = {"ratio_duck": round(rd, 3), "ratio_noduck": round(rn, 3),
                           "lufs": g["lufs"], "silence": g["max_silence_s"], "gate": g["ok"]}
            print("④ 덕킹: 말 구간/쉼 구간 BGM 대역 비율  duck=", round(rd, 3),
                  " noduck=", round(rn, 3), " →", "덕킹 확인" if rd < rn * 0.8 else "덕킹 미흡")
            if not (rd < rn * 0.8):
                fails.append(f"덕킹 미흡: duck {rd:.3f} vs noduck {rn:.3f}")
            if not g["ok"]:
                fails.append(f"믹스 게이트 실패: {g['problems']}")

        # ⑤ 무음·저음량 차단 — 오디오 스트림만 있고 소리가 없는 영상은 게이트에서 막혀야 한다
        silent_mp4 = os.path.join(td, "silent.mp4")
        subprocess.run([BG._ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=black:s=320x240:d=3:r=30", "-f", "lavfi", "-i",
                        "anullsrc=r=44100:cl=stereo:d=3", "-shortest", "-c:v", "libx264",
                        "-c:a", "aac", silent_mp4], capture_output=True, timeout=120)
        gs = BG.audio_gate(silent_mp4)
        if gs["ok"]:
            fails.append("무음 영상이 게이트를 통과함")
        noaud_mp4 = os.path.join(td, "noaud.mp4")
        subprocess.run([BG._ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=black:s=320x240:d=3:r=30", "-c:v", "libx264", noaud_mp4],
                       capture_output=True, timeout=120)
        gn = BG.audio_gate(noaud_mp4)
        if gn["ok"] or not any("오디오 스트림 없음" in x for x in gn["problems"]):
            fails.append(f"오디오 없는 영상 차단 실패: {gn['problems']}")
        print("⑤ 무음 영상 차단:", gs["problems"][:2], "| 오디오 없음 차단:", gn["problems"][:1])

        # ⑥ 실제 샘플(있으면) — 오디오 스트림·-14 LUFS·무음 0
        if a.sample and os.path.exists(a.sample):
            g = BG.audio_gate(a.sample, target=-14.0, tol=1.5, max_silence=0.8, max_silence_ratio=0.02)
            print("⑥ 샘플:", a.sample, "→", {"ok": g["ok"], "lufs": g["lufs"], "tp": g["true_peak"],
                                               "silence": g["max_silence_s"], "ratio": g["silence_ratio"]})
            if not g["ok"]:
                fails.append("샘플 게이트 실패: " + str(g["problems"]))

    if fails:
        print("FAIL:", *fails, sep="\n - ")
        return 1
    print("OK — bgm_library 회귀 테스트 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
