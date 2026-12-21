#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🏆 공모전 발굴(contest_scout) 저작권 기준 개편 — 2026-12-21 대표 지시 #56267 테스트.

"저작권은 내창업관련 아니면 포기해도 좋다.앞으로"
  · 내 창업·자사 사업(㈜선행·GACHI ON·캡틴·마트팝·돈줄스캐너 등)과 직접 관련된 공모전만
    저작권 비양도(100% 본인 귀속) 필수 → 권리 양도 조항이 있으면 blocked.
  · 일반 영상·디자인·문예·아이디어 공모전은 저작권 양도·주최측 귀속 조항이 있어도 차단하지 않는다.
  · 참가비 0원·AI 금지·자격 제한 차단은 그대로 유지한다.

사용: python3 scripts/test_contest_scout.py   (또는 python3 -m pytest scripts/test_contest_scout.py)
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import contest_scout as CS          # noqa: E402

REG = CS._load(CS.REGISTRY, {})


def _cand(title: str, text: str = "") -> dict:
    return {"title": title, "text": f"{title} {text}"}


def test_registry_has_strict_keywords() -> None:
    words = REG.get("rights_strict_keywords") or []
    assert isinstance(words, list) and words, "rights_strict_keywords 가 비어 있다"
    low = " ".join(str(w).lower() for w in words)
    for core in ("가치온", "캡틴 ai", "마트팝", "돈줄스캐너", "선행"):
        assert core in low, f"창업·자사 사업 키워드 누락: {core}"
    assert "저작권 양도" in (REG.get("block_rights") or [])


def test_general_contest_with_copyright_transfer_allowed() -> None:
    c = _cand("2026 전국 영상 공모전", "수상작 저작재산권 양도 및 저작권 양도에 동의한 것으로 본다")
    assert CS.blocked(c, REG) == ""


def test_general_contest_with_exclusive_ownership_allowed() -> None:
    c = _cand("International Design Award 2027", "winner grants exclusive ownership and assign all rights")
    assert CS.blocked(c, REG) == ""


def test_startup_related_contest_with_copyright_transfer_blocked() -> None:
    c = _cand("GACHI ON 봉사 앱 아이디어 공모전", "수상작 저작권 양도 조건")
    reason = CS.blocked(c, REG)
    assert "권리 양도" in reason, reason
    assert CS.startup_related(c, REG) is True


def test_startup_related_contest_without_transfer_allowed() -> None:
    c = _cand("마트팝 프로 활용 사례 공모", "출품자에게 저작권 100% 귀속 · 무료 참여")
    assert CS.blocked(c, REG) == ""


def test_other_blocks_still_apply_to_general_contest() -> None:
    fee = _cand("AI 영상 공모전", "참가비 3만원")
    assert "참가비" in CS.blocked(fee, REG)
    ai = _cand("AI 영상 공모전", "생성형 AI 활용 불가")
    assert "AI 사용 제한" in CS.blocked(ai, REG)
    stu = _cand("2026 영상 공모전", "대학생만 참여 가능")
    assert "자격 제한" in CS.blocked(stu, REG)
    eng = _cand("Film Challenge", "entry fee $10")
    assert "참가비" in CS.blocked(eng, REG) or "자격 제한" in CS.blocked(eng, REG)


def _main() -> int:
    fails = []
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"  ✓ {name}")
            except AssertionError as e:               # noqa: PERF203
                print(f"  ✗ {name}: {e}")
                fails.append(name)
    print(f"[contest_scout 저작권 기준] {len(fails)} 실패")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(_main())
