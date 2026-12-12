#!/usr/bin/env python3
"""나이트호크 속도 게이트 — 이제 '건너뛰기'가 기본이 아니다.

2026-12-12 대표 지시(#30873): "평소 너랑 하던 업무속도보다 더 느리면 곤란해 … 왜 작동이 제대로 되지 않는가."
  병목은 두 가지였다. ① speed_gate 가 지난 회차로부터 간격(N분)이 안 지났다고 회차를 통째로 건너뛰었다
  (GitHub 스케줄 지연 + 80% 규칙이 겹쳐 실제 실행이 크게 줄었다). ② 그래서 회차가 적게 돌았다.

이제 기본값은 always_run — 매 트리거마다 무조건 실행한다.
  · 간격 건너뛰기는 'enforce_interval' 을 켰을 때만 한다(기본 꺼짐, data/autopilot-settings.json).
  · 동시 중복만 워크플로의 concurrency(nighthawk-autopilot, cancel-in-progress: false)로 안전하게 큐잉한다.
  · 항상 트랙 8개 전부를 켠다(track_count=8).

출력(GITHUB_OUTPUT)
  run=true · speed_mode · max_parallel · tracks_json · reason
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from track_runner import TRACK_ORDER  # noqa: E402

INTERVAL_MIN = {"always": 5, "standard": 30, "fast": 15, "turbo": 10}
ALWAYS_RUN = True          # 기본값 — 간격 미달로 건너뛰지 않는다


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                    # noqa: BLE001
        return default


def out(key: str, value: str) -> None:
    print(f"{key}={value}")
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{key}={value}\n")


def main() -> int:
    event = os.environ.get("GITHUB_EVENT_NAME", "schedule")
    settings = load(os.path.join(ROOT, "data", "autopilot-settings.json"), {})
    status = load(os.path.join(ROOT, "data", "runs-status.json"), {})

    mode = (os.environ.get("IN_SPEED_MODE") or settings.get("speed_mode") or "always").strip()
    if mode not in INTERVAL_MIN:
        mode = "always"
    raw_parallel = (os.environ.get("IN_MAX_PARALLEL") or settings.get("max_parallel") or len(TRACK_ORDER))
    try:
        max_parallel = max(1, min(20, int(raw_parallel)))
    except Exception:                                    # noqa: BLE001
        max_parallel = len(TRACK_ORDER)

    last = str(status.get("generated_at") or "")
    gap_txt = ""
    if last:
        try:
            last_dt = datetime.fromisoformat(last)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            gap = (datetime.now(timezone.utc) - last_dt).total_seconds() / 60
            gap_txt = f"지난 회차 {gap:.1f}분 전"
        except Exception:                                # noqa: BLE001
            gap_txt = "지난 회차 시각 미확인"

    enforce = bool(settings.get("enforce_interval")) or os.environ.get("IN_ENFORCE_INTERVAL") == "1"
    run = True
    if event == "workflow_dispatch":
        reason = "수동 실행 — 바로 풀가동"
    elif not (ALWAYS_RUN and not enforce):
        interval = INTERVAL_MIN.get(mode, 30)
        gap_min = None
        if last:
            try:
                last_dt = datetime.fromisoformat(last)
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=timezone.utc)
                gap_min = (datetime.now(timezone.utc) - last_dt).total_seconds() / 60
            except Exception:                            # noqa: BLE001
                gap_min = None
        if gap_min is not None and gap_min < interval * 0.8:
            run = False
            reason = f"간격 지키기 켜짐 — {gap_min:.1f}분 전(기준 {interval}분)"
        else:
            reason = f"간격 지키기 켜짐 — 간격 도달({interval}분)"
    else:
        reason = f"무조건 실행 — 간격 건너뛰기 없음 ({gap_txt or '첫 회차'})"

    tracks = list(TRACK_ORDER[:max_parallel])
    out("run", "true" if run else "false")
    out("speed_mode", mode)
    out("max_parallel", str(max_parallel))
    out("tracks_json", json.dumps(tracks, ensure_ascii=False))
    out("reason", reason)
    print(f"[gate] {'실행' if run else '건너뜀'} · {mode} · 동시 {len(tracks)}트랙 · {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
