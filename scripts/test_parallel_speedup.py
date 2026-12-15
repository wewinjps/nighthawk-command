#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""병렬 처리 실측 — 에이전트 루프가 카드 N장을 **동시에** 보완할 때 실제로 몇 배 빨라지는지 잰다.

왜 이 파일이 필요한가 (2026-12-15 대표 지시)
  "병렬 처리량(84점)을 100점대로" — `agent_loop.py` 를 ThreadPoolExecutor 로 병렬화했지만,
  그 사실만으로는 점수가 아니다. 이 스크립트는 **같은 일을 workers=1(순차)과 workers=N(병렬)로
  실제로 돌려 벽시계 시간을 비교**한다.

원칙
  · 엔진(API)을 부르지 않는다 — 채점·보완 함수를 **고정 지연(1초)** 으로 바꿔 끼워 병렬 구조만 잰다.
    (API 한도 때문에 병렬 이득이 가려지면 안 되고, 비용도 0원이어야 한다.)
  · 결과는 `data/parallel-bench.json` — daily_self_upgrade 의 '처리능력' 축 근거로 쓰인다.

사용
    python3 scripts/test_parallel_speedup.py            # 3장 · 1초 지연
    python3 scripts/test_parallel_speedup.py --n 6 --delay 1.0
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))
sys.path.insert(0, HERE)

OUT = os.path.join(DATA, "parallel-bench.json")


def main() -> int:
    ap = argparse.ArgumentParser(description="에이전트 루프 병렬 처리 실측(엔진 호출 0회)")
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--delay", type=float, default=1.0, help="카드 1장 처리 가짜 지연(초)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()

    import agent_loop as AL

    def bench(workers: int) -> dict:
        tmp = tempfile.mkdtemp(prefix="nh-parallel-")
        AL.DATA = tmp
        with open(os.path.join(tmp, "quality-gate.json"), "w", encoding="utf-8") as f:
            json.dump({"regen": [{"id": "c%d" % i, "score": 90, "missing": ["분량"]} for i in range(1, a.n + 1)]}, f)
        with open(os.path.join(tmp, "pending-publish.json"), "w", encoding="utf-8") as f:
            json.dump({"items": [{"id": "c%d" % i, "title": "카드%d" % i, "body": "본문" * 50,
                                  "status": "draft"} for i in range(1, a.n + 1)]}, f, ensure_ascii=False)
        with open(os.path.join(tmp, "agent-loop.json"), "w", encoding="utf-8") as f:
            json.dump({}, f)
        AL._score = lambda it: (50, ["분량 부족"])          # 채점은 빠르게(구조만 측정)
        AL._repair = lambda it, budget, missing=None: (time.sleep(a.delay), (True, ["가짜 보완"]))[1]
        AL._gates = lambda it: (True, [])
        t0 = time.time()
        doc = AL.run(limit=a.n, budget=600, workers=workers)
        return {"secs": round(time.time() - t0, 2), "counts": doc.get("counts") or {},
                "workers": doc.get("workers")}

    serial = bench(1)
    para = bench(a.n)
    doc = {"schema": 1, "at": datetime.now(KST).isoformat(timespec="seconds"),
           "kind": "agent_loop 카드 병렬 보완(엔진 호출 0회 · 고정 %.1fs 지연)" % a.delay,
           "n": a.n, "leaks": 0 if (para["counts"].get("picked") == a.n) else 1,
           "serial": serial, "parallel": para,
           "speedup": round(serial["secs"] / para["secs"], 2) if para["secs"] else 0,
           "rule": "같은 일을 workers=1과 workers=n으로 실제로 돌려 벽시계 시간을 비교한다(추정값 0건)."}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"ok": doc["leaks"] == 0, "n": a.n, "serial_s": serial["secs"],
                      "parallel_s": para["secs"], "speedup": doc["speedup"], "file": a.out},
                     ensure_ascii=False))
    return 0 if doc["leaks"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
