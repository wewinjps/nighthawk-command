#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🏆 1등 프리미엄 기준 게이트 — 2026-12-16 대표 지시 #43570·#43583.

  "목표는 1등이야. 허접한 거 만들지마 오로지 최고의 고퀄. 최상의 내용. 프리미엄급으로 진행시켜"
  "전체지시도 그리해"

한 곳에서만 기준을 정한다(생산 프롬프트·품질 게이트·승인 대기 잠금이 모두 이 파일을 읽는다).
  ① 목표는 무조건 1등 — 허접한 초안·일반론·추상적 미사여구·자리표시 금지.
  ② 주최 측 심사 배점표·평가 기준·요강(마감·자격·제출 형식·권리)을 항목별로 1:1 대응.
  ③ 주장마다 실제 근거(수치·출처 링크·원문 인용·검증 결과)를 붙인다.
  ④ 100점 만점 자체 채점에서 100점이 아니면 '승인대기'로도 올리지 않고 재생성·보완한다.
  ⑤ 확인하지 못한 마감·상금·배점은 지어내지 않고 '확인 필요'로만 표시한다.
"""
from __future__ import annotations

import re

RULE_KO = ("목표는 무조건 1등 — 허접한 초안·일반론·추상적 미사여구·자리표시 금지. "
           "주최 측 심사 배점표·요강·실제 근거에 맞춘 최상급 프리미엄 퀄리티만 통과.")
RULE_EN = ("Target: 1st place only — premium quality only, zero generic filler. "
           "No sloppy drafts, vague praise or placeholders; match the host's scoring rubric, "
           "brief and real evidence 1:1.")
MARK = "1등 프리미엄 기준"

CONTEST_PROMPT = f"""**{MARK} — 전 공모전 공통(2026-12-16 대표 지시 #43570·#43583)**
- {RULE_KO}
- ① 심사 배점표·평가 기준을 항목별로 옮겨 적고, 각 항목에 무엇을 쓸지 **1:1 대응표**를 먼저 고정한다(배점 숫자·표 필수).
- ② 요강(마감·자격·제출 형식·분량·권리 조항)을 원문 그대로 대조한다. 확인 못 한 값은 지어내지 않고 '확인 필요'로만 적는다.
- ③ 주장마다 실제 근거(수치·출처 링크·원문 인용·직접 검증 결과)를 붙인다. 근거 없는 수사·일반론은 쓰지 않는다.
- ④ '다양한 혜택·최선을 다해·차별화된 기술력' 같은 추상적 미사여구와 TODO·OO·[입력]·'작성 예정' 자리표시 0건.
- ⑤ 100점 만점 자체 채점에서 100점 미만이면 **승인대기로 올리지 않고** 다시 쓴다."""

PREMIUM_BLOCK = CONTEST_PROMPT

# ── 추상적 미사여구(일반론) — 하나라도 있으면 프리미엄 미달 ──────────────────
FILLER = (
    "다양한 혜택", "최고의 서비스", "최선을 다해", "적극적으로 노력", "지속적인 노력",
    "많은 관심 부탁", "차별화된 기술력", "앞으로도 최선", "고객 만족을 위해", "최고의 품질",
    "혁신적인 솔루션", "무한한 가능성", "새로운 가치를 창출", "기대 효과는 다양",
    "효과가 클 것으로 기대", "매우 중요합니다", "중요한 역할을 합니다", "많은 도움이 될 것입니다",
    "다양한 분야에서 활용", "누구나 쉽게 사용", "획기적인", "완벽한",
)

# ── 자리표시 — 비워 둔 틀·미완성 표식 ────────────────────────────────────────
PLACEHOLDER = (
    r"\bTODO\b", r"\bTBD\b", r"\blorem\b", r"\blipsum\b", r"\bxxx+\b", r"ㅇㅇ+", r"\bOO+\b",
    r"\[(?:입력|기재|작성|예시|공란)[^\]]{0,20}\]", r"작성\s*예정", r"추후\s*작성",
    r"여기에\s*(?:쓰|작성|입력)", r"내용\s*입력", r"샘플\s*제목", r"제목\s*없음",
    r"총\s*0+\s*(?:페이지|쪽)", r"\(?\s*예시\s*\)?\s*$",
)

RUBRIC_RE = re.compile(r"배점|평가\s*기준|심사\s*기준|채점\s*표|scoring|judging criteria", re.I)
SCORE_ITEM_RE = re.compile(r"(?:\d{1,2}\s*(?:점|%|점수)|\/\s*\d{1,2}\b)")
BRIEF_RE = re.compile(r"요강|공고|마감|자격|제출\s*형식|접수처|접수\s*주소")
EVIDENCE_RE = re.compile(
    r"https?://|출처|근거|원문|공고|검증\s*(?:일|결과|완료)|"
    r"\d[\d,.]*\s*(?:원|만원|억|%|명|건|개|일|분|초|쪽|자|회|위|달러|\$|USD|KRW|점)"
)

MIN_CONTEST_CHARS = 1200


def is_contest(it: dict) -> bool:
    cat = str((it or {}).get("category") or "")
    if cat == "contest":
        return True
    track = str((it or {}).get("track") or "")
    return "공모전" in track and cat not in ("content", "storefront")


def _text(it: dict) -> str:
    return "\n".join([str(it.get("title") or ""), str(it.get("body") or ""),
                      str(it.get("note") or ""), str(it.get("guide") or "")])


def check(it: dict) -> dict:
    """공모전 카드 1건이 '1등 프리미엄' 기준을 통과하는지 본다.

    반환: {"ok": bool, "missing": [사유...], "contest": bool}
    공모전이 아니면 항상 통과(다른 카테고리 기준은 quality100·reality_gate 가 본다).
    """
    if not is_contest(it):
        return {"ok": True, "missing": [], "contest": False}
    body = str(it.get("body") or "")
    txt = _text(it)
    missing: list[str] = []

    if not RUBRIC_RE.search(body):
        missing.append("배점표·심사 기준 대응 없음")
    elif not SCORE_ITEM_RE.search(body):
        missing.append("배점 항목별 1:1 대응(점수·표) 없음")
    if not BRIEF_RE.search(body):
        missing.append("요강(마감·자격·제출 형식) 대응 없음")
    if not EVIDENCE_RE.search(body):
        missing.append("실제 근거(수치·출처) 없음")

    fill = sorted({w for w in FILLER if w in txt})
    if fill:
        missing.append("추상적 미사여구 — " + ", ".join(fill[:3]))
    ph = []
    for pat in PLACEHOLDER:
        m = re.search(pat, txt, re.I | re.M)
        if m:
            ph.append(m.group(0).strip())
    if ph:
        missing.append("자리표시 — " + ", ".join(ph[:3]))
    n = len(re.sub(r"\s+", "", body))
    if n < MIN_CONTEST_CHARS:
        missing.append(f"최상급 분량 미달({n}자 < {MIN_CONTEST_CHARS}자)")

    return {"ok": not missing, "missing": missing, "contest": True}


def prompt_block() -> str:
    """생산 카드 본문에 붙일 1등 프리미엄 기준 블록(이미 있으면 빈 문자열)."""
    return CONTEST_PROMPT
