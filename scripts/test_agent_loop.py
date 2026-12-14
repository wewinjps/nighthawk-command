#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""에이전트 자가 복구 루프 자체 시험 — 엔진·키 없이 로직만 검증한다.

실행: python3 scripts/test_agent_loop.py

검증 항목
  1) 90점 카드가 보완 뒤 100점이 되면 **승격**(status=ready)된다
  2) 100점이어도 보안·현실성 게이트에 걸리면 승격하지 않는다
  3) 계속 미달이면 재시도 횟수가 쌓이고, 상한(3회)에서 보류로 내린다
  4) 실패 사유가 avoid 기억에 남는다(다음 생성이 같은 이유로 떨어지지 않게)
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import agent_loop as AL  # noqa: E402


def _write(data_dir, name, doc):
    with open(os.path.join(data_dir, name), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)


def _fixture(data_dir, card, score_list=None):
    _write(data_dir, "quality-gate.json", {"regen": [{"id": card["id"], "score": 90, "missing": ["증빙 없음"]}]})
    _write(data_dir, "pending-publish.json", {"items": [card]})
    _write(data_dir, "agent-loop.json", {})
    _write(data_dir, "runs-status.json", {})


def main() -> int:
    ok = True
    data_dir = tempfile.mkdtemp(prefix="agentloop-")
    AL.DATA = data_dir

    # ── 1) 승격 — 보완 뒤 100점, 게이트 통과
    card = {"id": "pp-test-1", "title": "테스트 상품 카드", "body": "본문", "status": "대기"}
    _fixture(data_dir, card)
    AL._repair = lambda it, budget, missing=None: (True, ["스텁 보완"])
    AL._score = lambda it: (100, []) if it.get("_fixed") else (90, ["증빙 없음"])
    AL._gates = lambda it: (True, [])
    orig_repair_promote = AL._repair
    def _repair_promote(it, budget, missing=None):
        it["_fixed"] = True
        return (True, ["스텁 보완"])
    AL._repair = _repair_promote
    doc = AL.run(limit=1, budget=30)
    pend = json.load(open(os.path.join(data_dir, "pending-publish.json"), encoding="utf-8"))
    promoted = doc["counts"]["promoted"] == 1 and pend["items"][0]["status"] == "ready"
    print(("PASS" if promoted else "FAIL"), "승격 — counts:", doc["counts"])
    ok = ok and promoted

    # ── 2) 100점이어도 게이트 미통과면 승격 없음
    data_dir2 = tempfile.mkdtemp(prefix="agentloop-")
    AL.DATA = data_dir2
    _fixture(data_dir2, {"id": "pp-test-2", "title": "게이트 걸리는 카드", "body": "본문", "status": "대기"})
    AL._gates = lambda it: (False, ["보안:개인정보"])
    doc2 = AL.run(limit=1, budget=30)
    pend2 = json.load(open(os.path.join(data_dir2, "pending-publish.json"), encoding="utf-8"))
    blocked = doc2["counts"]["promoted"] == 0 and pend2["items"][0]["status"] != "ready"
    print(("PASS" if blocked else "FAIL"), "게이트 차단 — 승격", doc2["counts"]["promoted"],
          "· 사유", (doc2["attempts"][0].get("outcome") or "")[:40])
    ok = ok and blocked

    # ── 3) 계속 미달 → 재시도 누적 → 상한에서 보류
    data_dir3 = tempfile.mkdtemp(prefix="agentloop-")
    AL.DATA = data_dir3
    card3 = {"id": "pp-test-3", "title": "계속 미달 카드", "body": "본문", "status": "대기"}
    _fixture(data_dir3, card3)
    AL._repair = lambda it, budget, missing=None: (False, ["AI 재작성 시도 — 엔진 응답 없음/키 없음"])
    AL._score = lambda it: (90, ["창작 완성도 69점 — 감각 묘사 부족"])
    AL._gates = lambda it: (True, [])
    outs = []
    for _ in range(3):
        # 회차마다 품질게이트가 다시 regen 에 올린다고 본다(실제도 매 회차 재계산).
        g = json.load(open(os.path.join(data_dir3, "quality-gate.json"), encoding="utf-8"))
        g["regen"] = [{"id": "pp-test-3", "score": 90, "missing": ["창작 완성도 69점"]}]
        _write(data_dir3, "quality-gate.json", g)
        d = AL.run(limit=1, budget=20)
        outs.append((d["counts"]["still_open"], len(d.get("closed") or []), d["attempts"][0]["retries"] if d["attempts"] else 0))
    final = json.load(open(os.path.join(data_dir3, "agent-loop.json"), encoding="utf-8"))
    held = len(final.get("closed") or []) == 1 and final["attempts"][0]["retries"] == 3
    print(("PASS" if held else "FAIL"), "재시도 상한 — 회차별", outs, "· closed", len(final.get("closed") or []))
    ok = ok and held

    # ── 4) 실패 사유 기억(avoid)
    avoid = final.get("avoid") or {}
    remembered = any("창작" in k for k in avoid)
    print(("PASS" if remembered else "FAIL"), "실패 사유 기억 — avoid", list(avoid)[:2])
    ok = ok and remembered

    print("전체 통과" if ok else "실패 있음")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
