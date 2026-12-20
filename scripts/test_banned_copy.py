#!/usr/bin/env python3
"""금칙어 회귀 검사 — 2026-12-14 20:04 KST '7개 트랙 동시 실패' 재발 방지.

무슨 일이 있었나
  · 카드 본문에 '목표가'(문장 속 "여러 목표가 공유")·'수익 보장'(주의 문구 "수익 보장·확정 표현 0건")이
    조각으로 들어 있었다. 금칙어 검사는 회차 전체를 한 덩어리로 봤기 때문에 카드 한 장 때문에
    content·brief·affiliate·youtube·contests·discovery·pop 7개 트랙이 같은 오류로 멈췄다.

이 검사가 지키는 것
  1. 카드 원본(production_bank) 문구에 금칙어가 없다 — 애초에 만들지 않는다.
  2. 회차 생산(build_content)이 카드 제외 0건으로 끝난다(기본·예비 슬롯 모두).
  3. 금칙어 검사기는 살아 있다 — 금칙어를 일부러 넣으면 실제로 멈춘다(검사 끄기 금지).

사용: python scripts/test_banned_copy.py (preflight_check.py 가 매 회차 자동 실행)
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import autopilot_sync as A  # noqa: E402
import production_bank as P  # noqa: E402

BANNED = [w for w in (getattr(A, "BANNED", []) or []) if w]
fails: list[str] = []


def hits_of(text: str) -> list[str]:
    return [w for w in BANNED if w in text]


def cards(obj, out: list[dict]) -> list[dict]:
    """production_bank 안의 카드(dict)를 재귀적으로 모은다."""
    if isinstance(obj, dict):
        if "id" in obj and "body" in obj:
            out.append(obj)
        for v in obj.values():
            cards(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            cards(v, out)
    return out


def _cards_check() -> int:
    n = 0
    for card in cards(vars(P), []):
        n += 1
        h = hits_of(json.dumps(card, ensure_ascii=False))
        if h:
            fails.append(f"카드 문구에 금칙어: {card.get('id')} {h}")
    # 모듈 수준 문자열(공지·규칙 문구)도 같이 본다.
    for k, v in vars(P).items():
        if isinstance(v, str) and hits_of(v):
            fails.append(f"모듈 문구에 금칙어: production_bank.{k} {hits_of(v)}")
    return n


def build(slot: int) -> dict:
    return A.build_content({"ok": False}, {"ok": False}, {"ok": False},
                           A.load_pop_signatures(), slot_shift=slot)


def _payload_check() -> dict:
    # 2026-12-18 #49916·#49930 — 하루 예산을 다 쓰면(백프레셔 포함) 회차 생산이 0건이어도
    #   금칙어 회귀 검사는 돌아야 한다. 이 검사에서만 회차 생산 칸을 고정으로 채운다.
    #   (생산 호출이 건드리는 실데이터 파일은 끝나면 되돌려 — 검사가 원장을 오염시키지 않는다)
    saved_counts = dict(P.CATEGORY_COUNT)
    side_files = [os.path.join(os.path.dirname(HERE), "data", name)
                  for name in ("classics.json", "dawn-contests-produced.json")]
    side_saved = {}
    for p in side_files:
        try:
            with open(p, "rb") as f:
                side_saved[p] = f.read()
        except Exception:                               # noqa: BLE001
            pass
    first: dict = {}
    try:
        P.CATEGORY_COUNT.update({"brief": 0, "content": 1, "storefront": 1, "contest": 0, "growth": 1,
                                 "youtube": 1, "coupang": 1, "affiliate": 1})
        for slot in (0, 1, 2):
            payload = build(slot)
            if slot == 0:
                first = payload
            blocked = (payload.get("legal") or {}).get("blocked") or []
            if blocked:
                fails.append(f"slot+{slot} 카드 제외 발생: {[b.get('id') for b in blocked]}")
            if not payload.get("items"):
                fails.append(f"slot+{slot} 카드 0건")
            for it in payload.get("items") or []:
                h = hits_of(json.dumps(it, ensure_ascii=False))
                if h:
                    fails.append(f"slot+{slot} 금칙어 남음: {it.get('id')} {h}")
    finally:
        P.CATEGORY_COUNT.clear()
        P.CATEGORY_COUNT.update(saved_counts)
        for p, blob in side_saved.items():
            try:
                with open(p, "wb") as f:
                    f.write(blob)
            except Exception:                           # noqa: BLE001
                pass
    return first


def _guard_alive_check(payload: dict) -> None:
    """검사기를 끄지 않았는지 — 금칙어를 하나 더 넣으면 실제로 멈춰야 한다."""
    probe = (payload.get("notice") or payload.get("how") or "")[:4]
    if not probe:
        fails.append("공지 문구가 비어 있어 검사기 작동 확인 불가")
        return
    saved = list(A.BANNED)
    A.BANNED = saved + [probe]                     # 고정 문구에 반드시 있는 조각
    try:
        build(0)
    except SystemExit as exc:
        if "금칙어" not in str(exc):
            fails.append(f"검사기가 다른 이유로 멈춤: {exc}")
    except BaseException as exc:                    # noqa: BLE001
        fails.append(f"검사기가 SystemExit 가 아닌 오류: {type(exc).__name__}: {exc}")
    else:
        fails.append("금칙어를 넣었는데도 멈추지 않음 — 검사기가 꺼졌습니다")
    finally:
        A.BANNED = saved


def _side_snapshot() -> dict:
    """생산 호출이 건드리는 실데이터 파일 — 검사가 원장을 오염시키지 않게 되돌린다."""
    out = {}
    for name in ("classics.json", "dawn-contests-produced.json"):
        p = os.path.join(os.path.dirname(HERE), "data", name)
        try:
            with open(p, "rb") as f:
                out[p] = f.read()
        except Exception:                                   # noqa: BLE001
            pass
    return out


def _side_restore(saved: dict) -> None:
    for p, blob in (saved or {}).items():
        try:
            with open(p, "wb") as f:
                f.write(blob)
        except Exception:                                   # noqa: BLE001
            pass


def main() -> int:
    n = _cards_check()
    side = _side_snapshot()
    try:
        payload = _payload_check()
        _guard_alive_check(payload)
    finally:
        _side_restore(side)
    print(f"[banned-copy] 카드 {n}장 · 금칙어 {len(BANNED)}개 · 실패 {len(fails)}건")
    for f in fails:
        print("  ✗", f)
    if fails:
        return 1
    print("  ✓ 금칙어 0건 · 카드 제외 0건 · 검사기 작동 확인")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
