#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🏆 공모전 집중 모드 (Contest Focus Mode) — 전 앱의 일반 수익 작업을 멈추고
   오직 국내+전세계 공모전 발굴·제작·검수에만 100% 돌리는 **단일 스위치**.

2026-12-16 대표 지시
  #43238 "공모전 전체 내앱들 가동 우선적으로 다돌려서 제작하고 확인절차 밟고 올리자.
          한동안 전세계공모전을 집중적으로 다른작업 일단 다 잠시 중지하고 오로지 공모전 전국부터 전세계까지."
  #43256 "가동가능한 내앱들은 모두 그쪽으로 가동시켜라"
  #43281 "공모전을 계속 발굴해서 모든 앱들 가동시켜라. 그리고 결과치를 너가 손봐서 나에게 다 올려라"
  #43292 "24시간 돌려라. 만들고 넌 나에게 올리고 다른거 또 시켜놓고 반복"

무엇을 하나
  ① `data/focus-mode.json` 하나로 켜고 끈다. `contest_only: true` 면 일반 카드(블로그·전자책·
     쿠팡·제휴·유튜브·스토어·성장)의 하루 예산을 0으로 만들고, 4종(대빵·믿음·나이트호크·
     새벽엔진) 전부 **공모전 카드만** 만들게 한다.
  ② 되돌리기는 한 줄이다 — `contest_only: false` (또는 `python3 scripts/focus_mode.py --off`).
     앱 설정·원장·카드를 지우지 않는다. 값만 바꾸면 다음 회차부터 원래대로 돈다.
  ③ 다른 저장소(global-cleaner·captain-command·captain-ai)에도 **같은 이름·같은 스키마**로
     사본을 밀어 넣는다(`--sync`). 각 앱은 자기 폴더의 파일만 읽으므로 인터넷이 끊겨도 같다.
  ④ 안전장치는 끄는 스위치와 무관하게 항상 켜져 있다 — 공모전 산출물은 `approval_required: true`
     로만 만들어지고, 자동 제출·메일 발송·SNS 게시는 코드가 막는다(dawn_contests 외부행동 게이트).

사용
    python3 scripts/focus_mode.py --status          # 지금 상태(사람이 읽는 표)
    python3 scripts/focus_mode.py --on              # 공모전 100% 집중 모드 켜기
    python3 scripts/focus_mode.py --off             # 일반 작업으로 즉시 복귀
    python3 scripts/focus_mode.py --json            # 설정 JSON 그대로
    python3 scripts/focus_mode.py --sync            # 다른 앱 저장소로 플래그 복제
    python3 scripts/focus_mode.py --verify          # 무결성 검사(위반 시 exit 1)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
PATH = os.path.join(DATA, "focus-mode.json")
KST = timezone(timedelta(hours=9))

# ── 켜면 이 카테고리들은 하루 예산 0 (일반 수익 작업 일시 중지) ──────────────
PAUSED_CATEGORIES = ("content", "storefront", "growth", "youtube", "coupang", "affiliate")
# ── 켜져 있어도 계속 도는 카테고리 ────────────────────────────────────────
ACTIVE_CATEGORIES = ("contest", "brief")
# ── 끄면(일반 작업 모드) 전부 도는 카테고리 — 2026-12-17 대표 지시 #46716 ──────
#   "애들 제한을 걸어둬서 일을 안하네. 풀어서 무인자동화로 수익 낼 일거리를 더더 추가해서 시켜라"
#   → 끄면 paused_categories 를 **비우고** 7개 생산 카테고리를 전부 활성으로 되돌린다.
#     (예전에는 contest_only=false 만 바꾸고 paused 목록을 그대로 두어 화면·보고에
#      "멈춘 작업: content, storefront …" 가 계속 남았다 — 제한이 풀린 것처럼 보이지 않았다.)
ALL_CATEGORIES = ("contest", "brief", "content", "storefront", "growth", "youtube", "coupang", "affiliate")

# 4종 + 가동 가능한 앱(범용). 목적이 고정된 전용 앱은 뺀다.
APPS = [
    {"key": "daebbang", "name": "대빵 AI", "emoji": "📦", "repo": "captain-ai",
     "lane": "사업계획서·기획서·전자책·출판형 공모전"},
    {"key": "faith", "name": "믿음 AI", "emoji": "🤖", "repo": "nighthawk-command",
     "lane": "아이디어·정책제안·글쓰기·웹서비스 공모전"},
    {"key": "nighthawk", "name": "나이트호크", "emoji": "🛰", "repo": "nighthawk-command",
     "lane": "AI 영상·숏폼·CM송·음원 공모전"},
    {"key": "dawn", "name": "새벽엔진", "emoji": "🌅", "repo": "nighthawk-command",
     "lane": "글로벌 AI 필름·해커톤·디자인·스톡형 공모전"},
    {"key": "world", "name": "세계(글로벌클리너)", "emoji": "🌍", "repo": "global-cleaner",
     "lane": "글로벌 고상금 공모전·바운티 제출 패키지"},
    {"key": "captain", "name": "캡틴 AI", "emoji": "🧭", "repo": "captain-command",
     "lane": "24시간 루프 기본 프리셋·추천 지시·지휘실"},
]
EXCLUDED = [
    "돈줄스캐너 (금융 데이터 전용)",
    "마트팝 프로 (매장 POP 전용)",
    "진주면사무소국시집 AI (가게 전용)",
]

# 이 저장소에서 사본을 밀어 넣을 곳(워크스페이스 기준 상대 경로).
SYNC_TARGETS = [
    "repos/global-cleaner/data/focus-mode.json",
    "repos/captain-command/data/focus-mode.json",
    "repos/captain-ai/data/focus-mode.json",
    "nighthawk-command/data/focus-mode.json",
]

# 🏆 1등 프리미엄 기준 (2026-12-16 대표 지시 #43570·#43583) — 집중 모드의 전 공모전 공통 품질 기준.
#   "목표는 1등이야. 허접한 거 만들지마 오로지 최고의 고퀄. 최상의 내용. 프리미엄급으로 진행시켜"
try:
    import premium_gate as PG
except Exception:                                             # noqa: BLE001
    PG = None
QUALITY_STANDARD = {
    "rule": (PG.RULE_KO if PG is not None else
             "목표는 무조건 1등 — 허접한 초안·일반론·추상적 미사여구·자리표시 금지. "
             "주최 측 심사 배점표·요강·실제 근거에 맞춘 최상급 프리미엄 퀄리티만 통과."),
    "en": (PG.RULE_EN if PG is not None else
           "Target: 1st place only — premium quality only, zero generic filler."),
    "gate": ("공모전은 100점 미만·프리미엄 미달이면 '승인대기'로도 올리지 않고 재생성·보완한다 "
             "(quality100 · premium_gate · pending_publish)."),
    "applies_to": ["daebbang", "faith", "nighthawk", "dawn", "world", "captain"],
    "since": "2026-12-16",
    "source": "대표 지시 #43570·#43583 · scripts/premium_gate.py",
}

DEFAULT = {
    "schema": 1,
    "contest_only": True,
    "since": "2026-12-16T22:10:00+09:00",
    "by": "대표 지시 #43238·#43256·#43281·#43292",
    "quote": ("한동안 전세계공모전을 집중적으로 다른작업 일단 다 잠시 중지하고 오로지 공모전 전국부터 "
              "전세계까지. 다할때마다 너가 보고 올려서 나의 컨펌을 받아라"),
    "paused_categories": list(PAUSED_CATEGORIES),
    "active_categories": list(ACTIVE_CATEGORIES),
    "approval": {
        "required": True,
        "auto_submit": False,
        "auto_email": False,
        "auto_social": False,
        "note": "공모전 산출물은 완성본+승인대기로만 쌓는다. 제출·발송·게시는 대표 승인 뒤 사람이 한다.",
    },
    "quality_standard": QUALITY_STANDARD,
    "discovery": {
        "enabled": True,
        "daily_max_new": 8,
        "rule": ("매 회차 신규 국내+전세계 공모전을 발굴해 data/dawn-contests.json 에 후보(status=candidate)로 넣고, "
                 "요강 원문 확인 뒤 ready_for_creation 으로 올린다."),
    },
    "revert": {
        "how": "data/focus-mode.json 의 contest_only 를 false 로 바꾸거나 python3 scripts/focus_mode.py --off",
        "restore": ("일반 카테고리 7개가 전부 되살아나고 paused_categories 는 빈다. 하루 생산 상한은 "
                    "scripts/field_budget.py(2026-12-18 #49916·#49930 분야당 6건·총 24건 + 대기열 백프레셔)을 본다. "
                    "앱 설정·원장은 건드리지 않는다."),
    },
    "apps": APPS,
    "excluded": EXCLUDED,
}


def now_kst() -> datetime:
    return datetime.now(KST)


def load(path: str | None = None) -> dict:
    try:
        with open(path or PATH, encoding="utf-8") as f:
            doc = json.load(f)
        if isinstance(doc, dict):
            return doc
    except Exception:                                            # noqa: BLE001
        pass
    return {}


def active(path: str | None = None) -> bool:
    """지금 공모전 집중 모드인가. 파일이 없으면 **꺼진 것**으로 본다(안전한 기본값)."""
    return load(path).get("contest_only") is True


def config(path: str | None = None) -> dict:
    doc = load(path)
    if not doc:
        return dict(DEFAULT, contest_only=False)
    return doc


def save(doc: dict, path: str | None = None) -> dict:
    path = path or PATH
    doc["schema"] = 1
    doc["updated_at"] = now_kst().isoformat(timespec="seconds")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return doc


def set_mode(on: bool, by: str = "피클", path: str | None = None) -> dict:
    doc = load(path) or dict(DEFAULT)
    doc["contest_only"] = bool(on)
    if on:
        doc["since"] = now_kst().isoformat(timespec="seconds")
        doc["paused_categories"] = list(PAUSED_CATEGORIES)
        doc["active_categories"] = list(ACTIVE_CATEGORIES)
    else:
        doc["until_paused_at"] = now_kst().isoformat(timespec="seconds")
        # 제한 해제 — 멈춘 카테고리를 남기지 않는다(2026-12-17 대표 지시 #46716).
        doc["paused_categories"] = []
        doc["active_categories"] = list(ALL_CATEGORIES)
    doc["by"] = f"{by} — {'집중 모드 켜기' if on else '전 분야 제한 해제·일반 작업 복귀'}"
    return save(doc, path)


def banner(doc: dict | None = None) -> str:
    """화면·보고에 쓰는 한 줄 배너 문구(켜짐/꺼짐)."""
    doc = doc if isinstance(doc, dict) else load()
    if doc.get("contest_only") is True:
        return "🏆 전 앱 공모전 100% 집중 가동 중 (일반 작업 일시 중지)"
    return "일반 작업 모드 (공모전은 1순위로 계속 돌아감)"


def synced_copy(doc: dict | None = None) -> dict:
    """다른 앱에 넣을 사본 — 그 앱이 자기 상태를 판단할 때 쓰는 최소 필드."""
    doc = doc if isinstance(doc, dict) else load()
    return {
        "schema": 1,
        "contest_only": doc.get("contest_only") is True,
        "since": doc.get("since", ""),
        "by": doc.get("by", ""),
        "banner": banner(doc),
        "approval": doc.get("approval") or DEFAULT["approval"],
        "quality_standard": doc.get("quality_standard") or DEFAULT["quality_standard"],
        "paused_categories": doc.get("paused_categories") if isinstance(doc.get("paused_categories"), list)
        else list(PAUSED_CATEGORIES),
        "active_categories": doc.get("active_categories") or list(ACTIVE_CATEGORIES),
        "source": "nighthawk-command/data/focus-mode.json",
        "updated_at": now_kst().isoformat(timespec="seconds"),
    }


def sync(root: str | None = None, targets=None) -> list[str]:
    """워크스페이스의 다른 앱 저장소로 플래그 사본을 복제한다(없는 저장소는 건너뛴다)."""
    root = root or os.path.dirname(ROOT)
    doc = load() or dict(DEFAULT)
    payload = synced_copy(doc)
    done = []
    for rel in (targets if targets is not None else SYNC_TARGETS):
        path = os.path.join(root, rel)
        base = os.path.dirname(path)
        if not os.path.isdir(base):
            continue
        if os.path.abspath(path) == os.path.abspath(PATH):
            continue                                  # 자기 자신은 위에서 이미 저장됨
        try:
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=1)
                f.write("\n")
            os.replace(tmp, path)
            done.append(rel)
        except OSError:
            continue
    return done


def status_text() -> str:
    doc = load() or dict(DEFAULT, contest_only=False)
    on = doc.get("contest_only") is True
    lines = [banner(doc), f"  파일: {os.path.relpath(PATH, ROOT)} · contest_only={on}"]
    if doc.get("since"):
        lines.append(f"  시작: {doc['since']}")
    if doc.get("by"):
        lines.append(f"  근거: {doc['by']}")
    lines.append(f"  멈춘 작업: {', '.join(doc.get('paused_categories') or []) or '없음(전 분야 가동)'}")
    lines.append(f"  계속 도는 작업: {', '.join(doc.get('active_categories') or ACTIVE_CATEGORIES)}")
    lines.append("  앱별 몫:")
    for a in doc.get("apps") or APPS:
        lines.append(f"    {a['emoji']} {a['name']:<12} {a['lane']}")
    ap = doc.get("approval") or DEFAULT["approval"]
    lines.append(f"  승인 잠금: required={ap.get('required')} · 자동제출={ap.get('auto_submit')} "
                 f"· 자동메일={ap.get('auto_email')} · 자동게시={ap.get('auto_social')}")
    if doc.get("excluded"):
        lines.append("  제외(목적 고정): " + ", ".join(doc["excluded"]))
    return "\n".join(lines)


def verify() -> int:
    problems: list[str] = []
    doc = load()
    if not doc:
        problems.append("data/focus-mode.json 이 없습니다 — 기본값(꺼짐)으로 돕니다")
    else:
        if doc.get("schema") != 1:
            problems.append("schema 는 1 이어야 합니다")
        if "contest_only" not in doc or not isinstance(doc["contest_only"], bool):
            problems.append("contest_only 는 true/false 여야 합니다")
        ap = doc.get("approval") or {}
        for k in ("auto_submit", "auto_email", "auto_social"):
            if ap.get(k) is not False:
                problems.append(f"approval.{k} 는 false 여야 합니다(자동 외부행동 금지)")
        if ap.get("required") is not True:
            problems.append("approval.required 는 true 여야 합니다(승인 잠금)")
        qs = doc.get("quality_standard") or {}
        if "1등" not in str(qs.get("rule") or ""):
            problems.append("quality_standard.rule 이 없습니다(1등 프리미엄 기준 — 대표 지시 #43570·#43583)")
        paused = set(doc.get("paused_categories") or [])
        if "contest" in paused:
            problems.append("paused_categories 에 contest 가 들어 있습니다(집중 모드 목적과 모순)")
        keys = [a.get("key") for a in (doc.get("apps") or [])]
        for need in ("daebbang", "faith", "nighthawk", "dawn"):
            if need not in keys:
                problems.append(f"apps 에 4종 키 {need} 가 없습니다")
    print("[집중모드 검증] " + banner(doc))
    if problems:
        for p in problems:
            print(f"  ✗ {p}")
        return 1
    print("  ✓ 스키마·승인 잠금·4종 배정 정상")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="공모전 집중 모드 스위치")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--on", action="store_true")
    ap.add_argument("--off", action="store_true")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    if a.on:
        doc = set_mode(True)
        print("🏆 집중 모드 ON — " + banner(doc))
        print("  동기화 대상: " + (", ".join(sync()) or "없음"))
        return 0
    if a.off:
        doc = set_mode(False)
        print("↩ 일반 작업 모드 복귀 — " + banner(doc))
        print("  동기화 대상: " + (", ".join(sync()) or "없음"))
        return 0
    if a.sync:
        print("동기화: " + (", ".join(sync()) or "대상 없음"))
        return 0
    if a.verify:
        return verify()
    if a.json:
        print(json.dumps(config(), ensure_ascii=False, indent=1))
        return 0
    print(status_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
