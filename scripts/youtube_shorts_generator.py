#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""youtube_shorts_generator — 영상 라인의 진입점(래퍼).

2026-12-13 대표 지시로 영상 생산 라인의 기본 테마를
"베스트셀러·명저 핵심 팩트 → 책 소개 + 구매 링크(설명란+고정 댓글)"로 영구 고정했다.
실제 구현은 두 파일로 나뉜다.

  scripts/book_shorts.py   책 풀(data/book-bank.json)에서 새 책을 뽑아 45초 문안을 만들고
                            채널 설정(data/youtube-channels.json)과 대기열(data/yt-shorts-queue.json)에 넣는다.
  scripts/yt_channels.py    문안 → 1080×1920 렌더(Pillow 번들 폰트) → 중저음 내레이션(edge-tts)
                            + 앰비언트 BGM → ffmpeg 조립 → 글자픽셀·오디오·길이 검증 → 업로드·자막 4개.

이 파일은 그 둘을 한 명령으로 부르는 얇은 래퍼다(기존 지시·문서가 이 경로를 가리키므로 유지).

사용
    python3 scripts/youtube_shorts_generator.py --status          # 책 풀·채널 상태
    python3 scripts/youtube_shorts_generator.py --next 3          # 다음에 만들 책 3권
    python3 scripts/youtube_shorts_generator.py --produce 1       # 문안+영상+대기열 한 번에
    python3 scripts/youtube_shorts_generator.py --render <script_id>
    python3 scripts/youtube_shorts_generator.py --package <script_id>
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import book_shorts as BS      # noqa: E402


def status() -> dict:
    import yt_channels as Y
    st = BS.state()
    bank = BS.bank().get("books") or []
    used = st.get("used") or {}
    ch = (Y.channels() or {}).get(BS.CHANNEL) or {}
    return {
        "ok": True,
        "rule": (BS.load(BS.CONFIG, {}) or {}).get("gate", {}).get("book_theme", ""),
        "pool": len(bank),
        "unused": sum(1 for b in bank if not (used.get(b["id"]) or {}).get("count")),
        "series": st.get("series"),
        "channel": {"key": BS.CHANNEL, "name": ch.get("name"), "scripts": len(ch.get("scripts") or []),
                    "narration": (ch.get("audio") or {}).get("narration"),
                    "layout": (ch.get("theme") or {}).get("layout")},
        "queue": len((BS.load(BS.QUEUE, {"items": []}) or {}).get("items") or []),
        "voice": Y.VOICE.get("ko"), "pitch": Y.TTS_PITCH, "rates": list(Y.TTS_RATES),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="책 소개 숏폼 생성기(래퍼)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--next", type=int, default=0)
    ap.add_argument("--produce", type=int, default=0)
    ap.add_argument("--render", default="")
    ap.add_argument("--package", default="")
    a = ap.parse_args()
    if a.status:
        print(json.dumps(status(), ensure_ascii=False, indent=1))
        return 0
    if a.next:
        print(json.dumps([{"id": b["id"], "title": b.get("title"), "category": b.get("category")}
                          for b in BS.pick(a.next)], ensure_ascii=False, indent=1))
        return 0
    if a.produce:
        return 0 if BS.produce(a.produce).get("ok") else 1
    if a.render:
        r = BS.render(a.render)
        print(json.dumps({k: r.get(k) for k in ("ok", "video", "seconds", "verify", "error", "stage")},
                         ensure_ascii=False, indent=1)[:2500])
        return 0 if r.get("ok") else 1
    if a.package:
        r = BS.package(a.package)
        print(json.dumps(r, ensure_ascii=False, indent=1)[:2500])
        return 0 if r.get("ok") else 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
