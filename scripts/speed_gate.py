#!/usr/bin/env python3
"""나이트호크 속도 게이트 — 정기 실행에서 '지금 돌릴 회차인가'를 판단한다.

왜 필요한가
  cron 은 5분마다 후보를 띄우지만, 실제 회차 간격은 설정값(표준 30분 / 고속 15분 / 최대 10분)을 따른다.
  GitHub 의 정기 실행은 몇 분 늦게 뜨기도 하므로 '시계 분'이 아니라 '지난 성공 회차로부터 지난 시간'으로 판단한다.

출력(GITHUB_OUTPUT)
  run=true|false · speed_mode · max_parallel · tracks_json(켜진 트랙 배열)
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

INTERVAL_MIN = {"standard": 30, "fast": 15, "turbo": 10}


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

    mode = (os.environ.get("IN_SPEED_MODE") or settings.get("speed_mode") or "standard").strip()
    if mode not in INTERVAL_MIN:
        mode = "standard"
    raw_parallel = (os.environ.get("IN_MAX_PARALLEL") or settings.get("max_parallel") or len(TRACK_ORDER))
    try:
        max_parallel = max(1, min(20, int(raw_parallel)))
    except Exception:                                    # noqa: BLE001
        max_parallel = len(TRACK_ORDER)

    run = True
    reason = "수동 실행 — 바로 돌립니다"
    if event != "workflow_dispatch":
        last = str(status.get("generated_at") or "")
        interval = INTERVAL_MIN[mode]
        if last:
            try:
                last_dt = datetime.fromisoformat(last)
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=timezone.utc)
                gap = (datetime.now(timezone.utc) - last_dt).total_seconds() / 60
                # 지난 회차가 아직 간격의 80%도 안 지났으면 건너뛴다(중복 회차 방지).
                if gap < interval * 0.8:
                    run = False
                    reason = f"간격 미도달 — 지난 회차 {gap:.1f}분 전(기준 {interval}분)"
                else:
                    reason = f"간격 도달 — 지난 회차 {gap:.1f}분 전(기준 {interval}분)"
            except Exception:                            # noqa: BLE001
                reason = f"지난 회차 시각을 못 읽어 그대로 실행(기준 {interval}분)"
        else:
            reason = "첫 회차 — 바로 실행"

    tracks = [t for t in TRACK_ORDER if TRACK_ORDER.index(t) < max_parallel]
    out("run", "true" if run else "false")
    out("speed_mode", mode)
    out("max_parallel", str(max_parallel))
    out("tracks_json", json.dumps(tracks, ensure_ascii=False))
    out("reason", reason)
    print(f"[gate] {'실행' if run else '건너뜀'} · {mode} · 동시 {len(tracks)}트랙 · {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
