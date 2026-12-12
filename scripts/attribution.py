#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""실행 주체 배지(Attribution) — 모든 결과물에 '누가 했는지'를 빠짐없이 남긴다.

2026-12-13 대표 지시: "누가 했는지 무조건 표시해"
  · 주체: 피클(대화·판단·외부 인증) · 캡틴(앱 생성·검수) · 나이트(무인 회차·발행)
  · 단계: 두뇌(생성) → 필터(품질100·보안) → 발행(라이브 배포)
  · 엔진: 실제로 쓴 무료 엔진 키(있으면)

사용
    from attribution import badge, stamp, audit
    badge("나이트", "발행", "gemini-3.6-flash")  -> "[나이트] 두뇌→필터→발행 · gemini-3.6-flash"
    stamp(obj, "나이트")                          # dict 에 actor/made_by/stage/badge 채움
    audit()                                       # data/*.json 에서 배지 빠진 항목 수
"""
from __future__ import annotations

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")

ACTORS = ("피클", "캡틴", "나이트")
STAGE_TEXT = {"두뇌": "두뇌", "필터": "필터", "발행": "발행"}


def badge(actor: str, stage: str = "발행", engine: str = "") -> str:
    a = actor if actor in ACTORS else "나이트"
    chain = "두뇌→필터→발행" if stage == "발행" else ("두뇌→필터" if stage == "필터" else "두뇌")
    return f"[{a}] {chain}" + (f" · {engine}" if engine else "")


def stamp(obj: dict, actor: str = "나이트", *, stage: str = "발행", engine: str = "",
          made_by: str = "") -> dict:
    """dict 하나에 배지 필드를 반드시 채운다(이미 있으면 유지)."""
    if not isinstance(obj, dict):
        return obj
    a = actor if actor in ACTORS else "나이트"
    obj["actor"] = obj.get("actor") or a
    obj["made_by"] = obj.get("made_by") or (made_by or a)
    obj["stage"] = obj.get("stage") or stage
    if engine and not obj.get("engine"):
        obj["engine"] = engine
    obj["badge"] = obj.get("badge") or badge(obj["actor"], obj.get("stage") or stage, str(obj.get("engine") or ""))
    return obj


def audit() -> dict:
    """배지가 빠진 항목을 센다 — 0건이어야 한다(미표기 0건 원칙)."""
    targets = []
    for name, key in (("pending-publish.json", "items"), ("live-published.json", "items"),
                      ("external-publish.json", "sent"), ("engine-log.json", "items"),
                      ("blocked-for-pickle.json", "items"), ("engines-status.json", "ai_engines")):
        path = os.path.join(DATA, name)
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:                                 # noqa: BLE001
            continue
        rows = d.get(key) if isinstance(d, dict) else None
        if rows is None and key == "ai_engines":
            rows = ((d.get("ai") or {}).get("engines") if isinstance(d, dict) else None)
        for i, row in enumerate(rows or []):
            if not isinstance(row, dict):
                continue
            has = bool(row.get("actor") or row.get("made_by")) and bool(row.get("badge") or row.get("actor"))
            if not has:
                targets.append({"file": name, "index": i,
                                "title": str(row.get("title") or row.get("label") or row.get("name") or "")[:60]})
    return {"schema": 1, "missing": len(targets), "items": targets[:20],
            "rule": "모든 결과물·로그·카드에 [피클]/[캡틴]/[나이트] 배지 필수(미표기 0건)"}


def fix_all() -> dict:
    """기존 파일에 빠진 배지를 채운다(과거 결과물도 소급 적용)."""
    fixed = 0
    plans = (("pending-publish.json", "items", None), ("live-published.json", "items", "나이트"),
             ("external-publish.json", "sent", "나이트"), ("engine-log.json", "items", "나이트"),
             ("blocked-for-pickle.json", "items", "피클"))
    for name, key, actor in plans:
        path = os.path.join(DATA, name)
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:                                 # noqa: BLE001
            continue
        rows = d.get(key) if isinstance(d, dict) else None
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            a = actor or row.get("actor") or row.get("made_by") or "나이트"
            before = row.get("badge")
            stamp(row, a, stage=row.get("stage") or "발행", engine=str(row.get("engine") or ""))
            if not before:
                fixed += 1
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=2)
                f.write("\n")
        except Exception:                                 # noqa: BLE001
            pass
    return {"fixed": fixed, "audit": audit()}


def main() -> int:
    import sys
    if "--fix" in sys.argv:
        r = fix_all()
        print(json.dumps({"fixed": r["fixed"], "missing_after": r["audit"]["missing"]}, ensure_ascii=False))
        return 0
    a = audit()
    print(json.dumps(a, ensure_ascii=False, indent=2))
    return 0 if a["missing"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
