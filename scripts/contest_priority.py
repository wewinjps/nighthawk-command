#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공모전 우선순위 엔진 — 저상금 양치기 대신 '고상금 1등작 프로듀싱'을 앞세운다.

2026-12-15 대표 지시
  "고상금 공모전을 앞으로 집중적 정말 완벽 프로듀싱으로 1등작을 준비해라. 이제 상금몰이하자.
   4종 역할 분배로 각 업무 풀가동, 더 고퀄리티로 작업되게 개선"

무엇을 바꾸나
  · 생산 은행(CONTESTS)에서 뽑는 순서를 '트랙 라운드로빈'에서 '상금·마감·자격·권리·4역할 완비도 점수'로 바꾼다.
  · 점수 S/A 티어만 앞자리에 세우고, 자격 미달·권리 이전형·막힘(blocked) 건은 감점해 뒤로 보낸다.
  · 모든 공모전 카드에 4종 역할 분배(기획·리서치 / 창작·프로듀싱 / 100점 검수 / 배포·제출) 블록을 붙인다.

사용
  python3 scripts/contest_priority.py            # 콘솔 요약
  python3 scripts/contest_priority.py --json     # data/contest-priority.json 로 저장
  python3 scripts/contest_priority.py --top 3    # 상위 3건만
"""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))

USD_KRW = 1350.0

# 티어 기준 (대표 상금몰이 기준: $5,000 또는 500만 원 이상 = A, $20,000 또는 2,000만 원 이상 = S)
TIER_WEIGHT = {"S": 45.0, "A": 32.0, "B": 12.0, "C": 0.0}

BAD_ELIGIBILITY = ("학생 전용", "학생만", "대학생 전용", "고등학생", "임직원만", "파트너사")
BLOCK_WORDS = ("불가", "막힘", "대기", "미정", "차단")
RIGHTS_TRANSFER = ("권리 양도", "저작권 귀속", "전부 양도", "독점 귀속", "사업권 귀속")


def _num(s: str) -> float:
    return float(s.replace(",", "").strip())


def parse_prize(text: str) -> float:
    """상금 문자열을 원화 환산액(1인 수령 기준이 아닌 총상금 표기 기준)으로 바꾼다."""
    if not text:
        return 0.0
    t = str(text)
    best = 0.0
    for m in re.finditer(r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*([kKmM])?", t):
        v = _num(m.group(1))
        unit = (m.group(2) or "").lower()
        if unit == "k":
            v *= 1_000
        elif unit == "m":
            v *= 1_000_000
        best = max(best, v * USD_KRW)
    for m in re.finditer(r"([0-9][0-9,]*(?:\.[0-9]+)?)\s*(억|만)\s*원?", t):
        v = _num(m.group(1))
        v *= 100_000_000 if m.group(2) == "억" else 10_000
        best = max(best, v)
    for m in re.finditer(r"([0-9][0-9,]{3,})\s*원", t):
        best = max(best, _num(m.group(1)))
    return best


def tier_of(prize_krw: float) -> str:
    if prize_krw >= 20_000_000:
        return "S"
    if prize_krw >= 5_000_000:
        return "A"
    if prize_krw > 0:
        return "B"
    return "C"


def _deadline(o: dict) -> datetime | None:
    for key in ("when", "deadline_iso", "deadline"):
        v = o.get(key)
        if not v:
            continue
        s = str(v).strip()
        m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
        if not m:
            continue
        try:
            return datetime.fromisoformat(m.group(1)).replace(tzinfo=KST)
        except ValueError:
            continue
    return None


def urgency_points(deadline: datetime | None, now: datetime) -> float:
    if deadline is None:
        return 2.0
    days = (deadline - now).total_seconds() / 86400
    if days < 0:
        return -12.0
    if days <= 7:
        return 25.0
    if days <= 14:
        return 20.0
    if days <= 30:
        return 14.0
    if days <= 60:
        return 8.0
    return 3.0


def evaluate(o: dict, now: datetime) -> dict:
    """카드 1건의 우선순위를 계산한다. 반환값은 카드에 그대로 실어 보낼 수 있는 dict."""
    prize_krw = parse_prize(o.get("prize", ""))
    tier = tier_of(prize_krw)
    score = TIER_WEIGHT[tier]
    score += urgency_points(_deadline(o), now)

    reasons: list[str] = [f"상금 {int(prize_krw):,}원 환산({tier})"]

    body = str(o.get("body") or "")
    state = str(o.get("state") or "")
    elig = str(o.get("eligibility") or "")
    blocked = str(o.get("blocked_note") or "")

    if any(w in elig for w in BAD_ELIGIBILITY):
        score -= 45.0
        reasons.append("자격 미달(학생·임직원 전용 등)")
    if blocked:
        score -= 18.0
        reasons.append(f"막힘: {blocked[:40]}")
    elif any(w in state for w in BLOCK_WORDS):
        score -= 6.0
        reasons.append("진행 막힘 표기")

    if any(w in body for w in RIGHTS_TRANSFER):
        score -= 30.0
        reasons.append("권리 이전형 의심 → 대표 승인 없이 금지")

    if len(body) >= 450:
        score += 6.0
        reasons.append("본문 충실(450자↑)")
    if ROLES_MARK in body:
        score += 10.0
        reasons.append("4종 역할 분배 포함")
    if any(k in body for k in ("심사", "배점")):
        score += 4.0
        reasons.append("심사 배점 대응 포함")

    return {"score": round(score, 1), "tier": tier, "prize_krw": int(prize_krw),
            "reasons": reasons}


ROLES_MARK = "4종 역할 분배"


def roles_block(title: str = "") -> str:
    """모든 공모전 카드에 붙는 4종 역할 분배 블록(대표 지시 2026-12-15)."""
    t = f"「{title}」" if title else "이 공모전"
    return f"""**{ROLES_MARK} — 4역할 풀가동(1등작 기준)**
| 역할 | 하는 일 | 이번 카드에서 남길 산출물 |
|---|---|---|
| ① 기획·리서치 | 공고 원문에서 마감·시상·자격·**저작권 조항** 확인, 심사 배점표를 그대로 옮겨 적기, 소재·주제 후보 3개 중 1개 확정 | `00-공고검증.md`(마감·상금·권리 조항 인용) |
| ② 창작·프로듀싱 | 배점표 항목을 1:1로 겨냥한 출품물 제작(코드/웹앱/영상/기획서/PDF), 0원 도구만 사용 | `10-출품물`(원본 파일) |
| ③ 100점 검수 | 배점표 대조 채점(항목별 점수·근거), 규격(길이·해상도·용량·파일명)·오탈자·금칙표현 점검 | `20-품질검수.md`(항목별 점수표) |
| ④ 배포·제출 | 접수 페이지 입력값 전부 채우고 제출, 접수번호·화면 캡처 저장, 발표일 캘린더 등록 | `30-접수기록.md` + 증빙 캡처 |

**1등 판정 규칙** — 2026-12-16 대표 지시 #43570·#43583 "목표는 1등이야. 허접한 거 만들지마": ③에서 배점표 대조 100점 만점 기준 **100점 미만이거나 1등 프리미엄 기준(배점 1:1 대응·요강 대응·실제 근거·추상적 미사여구/자리표시 0건) 미달이면 승인대기로 올리지 않고 ②로 되돌려 다시 만든다.**
**권리 게이트** — 주최 측에 저작권·사업권이 넘어가는 조항이 확인되면 제출 전에 대표 승인을 받는다."""


def rank(bank: list, now: datetime, limit: int | None = None) -> list:
    """은행 전체를 점수 내림차순으로 정렬해 (카드, 평가) 목록을 돌려준다."""
    out = []
    for o in bank:
        ev = evaluate(o, now)
        out.append((o, ev))
    out.sort(key=lambda pair: (-pair[1]["score"], str(pair[0].get("id") or "")))
    return out[:limit] if limit else out


def rank_excluding(bank: list, now: datetime, exclude: set, need: int) -> list:
    """이미 뽑힌 id를 빼고 점수 높은 순으로 need건."""
    if need <= 0:
        return []
    picked = [o for o, _ in rank(bank, now) if o.get("id") not in exclude]
    return picked[:need]


def apply_focus(cards: dict, now: datetime, top: int = 2) -> list:
    """점수 상위 top건에 focus=True를 달아 기존 _contest_focus 가 앞자리에 세우게 한다.

    같은 공모전의 카드가 두 장(예: Codegeist 심사 대응 + 보너스 요건)이면
    한 공모전이 앞자리를 다 먹지 않도록 제목 앞머리로 중복을 걸러 낸다.
    """
    ranked = rank(list(cards.values()), now)
    seen: set = set()
    chosen: list = []
    for o, ev in ranked:
        key = re.sub(r"[^0-9A-Za-z가-힣]", "", str(o.get("title") or ""))[:16]
        if key in seen:
            continue
        seen.add(key)
        chosen.append((o, ev))
        if len(chosen) >= top:
            break
    for o, ev in chosen:
        o["focus"] = True
        o["tier"] = ev["tier"]
        o["priority"] = ev["score"]
    for o, ev in ranked:
        o.setdefault("tier", ev["tier"])
        o.setdefault("priority", ev["score"])
    return [o.get("id") for o, _ in ranked[:top]]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="data/contest-priority.json 저장")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--bank", default="", help="은행 모듈 경로(기본 production_bank.py)")
    args = ap.parse_args()

    import importlib.util
    path = args.bank or os.path.join(HERE, "production_bank.py")
    spec = importlib.util.spec_from_file_location("pb", path)
    pb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pb)

    now = datetime.now(KST)
    ranked = [{"id": o.get("id"), "title": o.get("title"), "prize": o.get("prize"),
               "when": o.get("when"), "tier": ev["tier"], "score": ev["score"],
               "reasons": ev["reasons"]}
              for o, ev in rank(pb.CONTESTS, now)]

    if args.json:
        os.makedirs(DATA, exist_ok=True)
        with open(os.path.join(DATA, "contest-priority.json"), "w") as f:
            json.dump({"updated_at": now.isoformat(timespec="seconds"), "count": len(ranked),
                       "items": ranked}, f, ensure_ascii=False, indent=1)
        print("saved data/contest-priority.json")

    for r in ranked[:args.top]:
        print(f"{r['score']:6.1f} {r['tier']} | {r['title'][:44]:44} | {r['prize']} | {r['when']}")


if __name__ == "__main__":
    main()
