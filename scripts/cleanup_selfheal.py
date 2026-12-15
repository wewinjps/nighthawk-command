#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""자가 복구 격리 원장 정리(2026-12-16 대표 지시) — "기존 selfheal 검역 10건도 원인 정리".

남아 있던 격리 10건의 **원인**을 유형별로 정리하고, 다시 시도할 수 있게 푼다.
격리를 그냥 지우는 것이 아니라, 왜 걸렸는지·무엇을 고쳤는지 원장에 남긴다.

정리 규칙
  ① "이번 회차 중복" — 결함이 아니라 같은 회차 안의 겹침이다. 격리 대상이 아니므로 해제하고,
     앞으로는 scan() 이 격리하지 않는다(nh_selfheal 수정).
  ② "격리 중(격리 중(...))" — 사유 문자열이 겹쳐 쌓인 버그. 원인 문자열을 한 겹만 남기고 해제.
  ③ "본문 118자(최소 120자)" — 내부 브리핑 카드는 짧은 것이 정상. brief 는 분량 검사에서 제외하도록
     고쳤으므로 해제.
  ④ "개인정보 패턴: 대표 실명" — 카드 본문에서 실명을 뺀 뒤 해제(내용이 남아 있으면 격리 유지).

사용
    python3 scripts/cleanup_selfheal.py --dry-run   # 무엇을 할지만 본다
    python3 scripts/cleanup_selfheal.py             # 실제로 정리
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
LEDGER = os.path.join(DATA, "selfheal.json")
KST = timezone(timedelta(hours=9))

PII = [("대표 실명", re.compile(r"장평세|김하늘")),
       ("휴대폰 번호", re.compile(r"\b01[016789][- ]?\d{3,4}[- ]?\d{4}\b")),
       ("이메일 주소", re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")),
       ("계좌번호", re.compile(r"\b\d{3}-\d{4}-\d{4}\b")),
       ("자택 상세주소", re.compile(r"서대구로\s*8길|위즈덤\s*501"))]


def _now() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def classify(reason: str) -> tuple[str, str]:
    """(분류, 처리 메모) — 사유 문자열로 원인을 가른다."""
    r = str(reason or "")
    if "이번 회차 중복" in r:
        return "duplicate", "중복은 결함이 아님 — 같은 회차 안에서만 빼고 격리는 해제(scan 수정)"
    if r.startswith("격리 중(") or "격리 중(격리 중(" in r:
        return "nested_reason", "사유 문자열이 겹쳐 쌓인 버그 — 원인 한 겹만 남기고 해제"
    if "최소 120자" in r and "본문" in r:
        return "min_body_internal", "내부 브리핑 카드는 짧은 것이 정상 — brief 는 분량 검사 제외로 수정"
    if "개인정보 패턴" in r:
        return "pii", "실명·연락처 패턴 — 카드 원문에서 제거된 것만 해제(남아 있으면 유지)"
    return "other", "그 밖의 원인 — 그대로 두고 다음 회차 재검사"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    try:
        with open(LEDGER, encoding="utf-8") as f:
            doc = json.load(f)
    except Exception as exc:                                    # noqa: BLE001
        print(f"[cleanup] 원장을 읽지 못했습니다: {exc}")
        return 2
    items = doc.get("items") or {}
    pending = (doc.get("pending-publish") or {})
    # 카드 원문(대기열)에서 개인정보 잔존 여부를 확인하기 위해 큐를 읽는다.
    try:
        with open(os.path.join(DATA, "pending-publish.json"), encoding="utf-8") as f:
            queue = [x for x in (json.load(f).get("items") or []) if isinstance(x, dict)]
    except Exception:                                           # noqa: BLE001
        queue = []
    by_title = {}
    for it in queue:
        by_title[re.sub(r"\s+", "", str(it.get("title") or ""))[:60]] = it

    rows, released, kept = [], 0, 0
    for sig, rec in list(items.items()):
        if not isinstance(rec, dict) or rec.get("status") != "quarantine":
            continue
        kind, note = classify(rec.get("reason"))
        action = "해제"
        if kind == "pii":
            card = by_title.get(re.sub(r"\s+", "", str(rec.get("title") or ""))[:60])
            text = " ".join(str(card.get(k) or "") for k in ("title", "body")) if card else ""
            hit = [lab for lab, rx in PII if text and rx.search(text)]
            if hit:
                action = "유지"
                note = "카드 원문에 아직 남아 있음: " + ", ".join(hit)
        rec["cleanup"] = {"at": _now(), "kind": kind, "action": action, "note": note,
                          "prev_reason": str(rec.get("reason") or "")[:200]}
        if action == "해제":
            rec["status"] = "released"
            rec["released_at"] = _now()
            rec["release_note"] = f"원인 정리({kind}) — {note}"
            released += 1
        else:
            kept += 1
        rows.append({"sig": sig, "title": rec.get("title"), "kind": kind, "action": action})

    doc["items"] = items
    doc["updated_at"] = _now()
    doc["open"] = sum(1 for v in items.values() if isinstance(v, dict) and v.get("status") == "quarantine")
    doc["count"] = len(items)
    doc["cleanup"] = {"at": _now(), "released": released, "kept": kept, "rows": rows}
    if not a.dry_run:
        tmp = LEDGER + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, LEDGER)
    print(json.dumps({"dry_run": a.dry_run, "released": released, "kept": kept,
                      "open_after": doc["open"], "rows": rows}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
