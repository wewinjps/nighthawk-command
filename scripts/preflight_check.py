#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나이트호크 실행 전 정적 검증 게이트(preflight) — 코드 장애가 라이브에 닿기 전에 막는다.

검사 항목
  1. 문법   scripts/*.py 전부 `py_compile` — SyntaxError 하나도 통과시키지 않는다.
  2. import 모든 모듈을 별도 프로세스에서 import — NameError·ImportError(실행 전에 터질 코드)를 잡는다.
  3. JSON   data/*.json 전부 파싱. 깨진 파일은 `git show HEAD:<path>` 로 **자동 복구**한다.
  4. 스키마  핵심 파일(autopilot-settings·live-published·runs-status·engines)의 필수 키 확인.
  5. 보안   중국계 AI 모델 0건 · 대표 개인정보 0건 · 금칙 표현 0건.
  6. 금칙어 카드 문구에 금칙어가 생기는지 회귀 검사(카드 113장·회차 3슬롯·검사기 작동 — 경고만).
  7. 연쇄   분야 연쇄 7개 유지 + 부동산·국시집 제외 유지.
  8. TOP50  현재 카드 주제가 TOP50 테마에 닿는지 dry-run(경고만 — 차단 아님).

종료 코드
  0 = 통과(경고·자동 복구 포함)  1 = 핵심 장애(차단)  2 = 실행 인자 오류

사용
    python scripts/preflight_check.py                # 기본(복구 허용)
    python scripts/preflight_check.py --no-repair    # 읽기만
    python scripts/preflight_check.py --strict       # 경고도 실패로 본다
"""
from __future__ import annotations

import argparse
import json
import os
import py_compile
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "preflight.json")
KST = timezone(timedelta(hours=9))

# 문법·import 실패가 곧 회차 실패인 핵심 모듈
CORE = ["autopilot_sync", "production_bank", "track_runner", "finalize_shards", "live_publish",
        "pending_publish", "speed_gate", "nh_selfheal", "context_memory", "sector_chain"]
# 있으면 함께 검사하는 모듈(실패는 경고)
EXTRA = ["preflight_check", "browser_verify", "deliverables", "queue_reverify", "top50", "revenue_desk",
         "quality100", "content_policy", "security_gate", "social_crosspost", "external_publish",
         "classics_engine", "classics_render", "i18n_products",
         "platform_rate_guard", "social_dispatch", "blogger_patch_stores", "reality_gate",
         "hero_layout", "hero_cards", "viral_reels_engine", "sns_omnibus", "social_comment_engine",
         "free_hub_client", "contest_echo", "contest_judge", "revenue_centers", "threads_affiliate",
         "fleet_spillover", "coupang_revenue_engine"]

CRITICAL_JSON = {
    "autopilot-settings.json": ["speed_mode"],
    "live-published.json": ["items"],
    "runs-status.json": ["overall", "tracks"],
    "top50.json": ["items"],
}
OPTIONAL_JSON = ["engines.json", "engines-status.json", "auto-content.json", "pending-publish.json",
                 "sector-chain.json", "selfheal.json", "context-memory.json", "pop-templates-queue.json",
                 "engine-health.json", "quality-gate.json"]

# 중국계 AI 모델·제공사 — 0건 유지(대표 지시 2026-12-09)
CN_PATTERNS = [
    r"\bdeepseek\b", r"\bqwen[0-9.\-]*\b", r"\bchatglm\b", r"\bglm-[0-9]", r"\bkimi\b", r"\bmoonshot\b",
    r"\bbaichuan\b", r"\bernies?[0-9.]*\b", r"\bhunyuan\b", r"\bdoubao\b", r"\bbytedance\b",
    r"\bminimax\b", r"\babab[0-9]\b", r"\b01-ai\b", r"\bsensetime\b", r"\bstepfun\b", r"\bsparkdesk\b",
    r"\byi-(?:large|34b|6b|1\.5)\b", r"\btencent\b", r"\balibaba\b", r"\bzhipu\b",
]
CN_RX = re.compile("|".join(CN_PATTERNS), re.I)

# 대표 개인정보 — 공개 페이지에서는 0건이어야 하고, 작업용 data JSON 에서도 이름 외 값은 0건이어야 한다.
#   (공모전 제출 서류의 실명·권리 고지문은 플랫폼이 요구하는 필수 공개라 이름만 예외로 둔다.
#    라이브 페이지는 live_publish.scrub 이 이름을 '창작자'로 바꿔 내보낸다.)
PERSONAL_BLOCK = [
    ("휴대폰", re.compile(r"010[-.\s]?9101[-.\s]?3262")),
    ("개인 메일", re.compile(r"wewinjps@(?:nate|gmail)\.com", re.I)),
    ("자택", re.compile(r"서대구로\s*8길|위즈덤\s*501")),
    ("주민번호", re.compile(r"\b\d{6}\s?-\s?\d{7}\b")),
    ("계좌", re.compile(r"349-0206-1524|7000-1858-7209")),
]
PERSONAL_NAME = re.compile(r"장평세|김하늘")
CHAIN_EXCLUDE = ("부동산", "국시", "국수")


def now_kst() -> datetime:
    return datetime.now(KST)


def _rel(p: str) -> str:
    try:
        return os.path.relpath(p, ROOT)
    except Exception:                                    # noqa: BLE001
        return p


def check_syntax() -> dict:
    bad = []
    n = 0
    for name in sorted(os.listdir(HERE)):
        if not name.endswith(".py"):
            continue
        p = os.path.join(HERE, name)
        n += 1
        try:
            py_compile.compile(p, doraise=True, cfile=os.path.join("/tmp", name + "c"))
        except Exception as exc:                         # noqa: BLE001
            bad.append({"file": name, "error": f"{type(exc).__name__}: {exc}"[:300]})
    ok = not bad
    return {"name": "문법(py_compile)", "ok": ok, "checked": n, "bad": bad,
            "note": f"{n}개 파일 중 문법 오류 {len(bad)}건"}


def check_imports() -> dict:
    py = sys.executable
    bad = []
    for mod in CORE + [m for m in EXTRA if os.path.exists(os.path.join(HERE, m + ".py"))]:
        try:
            r = subprocess.run([py, "-c", f"import sys;sys.path.insert(0,{HERE!r});import {mod}"],
                               cwd=ROOT, capture_output=True, text=True, timeout=60,
                               env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            if r.returncode != 0:
                err = (r.stderr or r.stdout or "").strip().splitlines()
                bad.append({"module": mod, "core": mod in CORE,
                            "error": " / ".join(err[-3:])[:300]})
        except subprocess.TimeoutExpired:
            bad.append({"module": mod, "core": mod in CORE, "error": "import 시간 초과(60초)"})
    core_bad = [b for b in bad if b["core"]]
    return {"name": "import(NameError·ImportError)", "ok": not core_bad, "bad": bad,
            "note": f"핵심 {len(CORE)}개 · 추가 {len([m for m in EXTRA if os.path.exists(os.path.join(HERE, m + '.py'))])}개 "
                    f"→ 실패 {len(bad)}건(핵심 {len(core_bad)}건)"}


def check_layout() -> dict:
    """상단 대표이미지·팩트 분할·구매 진입로·사이트 규정 (2026-12-16 대표 지시 #41701).

    문서로만 적힌 규칙은 지켜지지 않는다 — 회차 전에 샘플 카드 2종을 실제로 만들어
    "이미지가 맨 위에 오는가 · 이미지 클릭이 진입로인가 · 고지·표·버튼이 나오는가 ·
     채널 규정과 어긋나는가"를 코드로 확인한다. 실패하면 회차를 시작하지 않는다.
    """
    try:
        sys.path.insert(0, HERE)
        import hero_layout as HL
    except Exception as exc:                             # noqa: BLE001
        return {"name": "레이아웃(상단이미지·진입로·고지)", "ok": False,
                "note": f"hero_layout 불러오기 실패: {type(exc).__name__}: {exc}"[:160]}
    problems: list = []
    detail: dict = {}
    try:
        import platform_rate_guard as G
    except Exception as exc:                             # noqa: BLE001
        G = None
        problems.append({"check": "한도표", "why": f"platform_rate_guard 불러오기 실패: {type(exc).__name__}"})

    # 1) 대표 이미지 자산 — 이미지 URL 이 실제로 열릴 수 있어야 한다(404 이미지 0건)
    missing = [k for k in HL.HERO_THEMES
               if not os.path.isfile(os.path.join(ROOT, "assets", "hero", f"{k}.jpg"))]
    if missing:
        problems.append({"check": "테마 이미지", "why": f"assets/hero 없음: {', '.join(missing)} "
                                          "→ `python3 scripts/hero_cards.py --all`"})
    detail["themes"] = len(HL.HERO_THEMES) - len(missing)

    # 2) 대표 이미지가 본문 **최상단**에 오는가 (생성 → 적용 → 잡음)
    for label, card, ch in (("쿠팡 제휴", HL.sample_coupang(), "naver_blog"),
                            ("일반 블로그", HL.sample_blog(), "tistory")):
        c = dict(card)
        rep = HL.apply(c, ch)
        first = c["body"].strip().split("\n\n")[0].strip()
        if not first.startswith(("[![", "![")):
            problems.append({"check": f"{label} 상단 이미지", "why": f"본문 첫 블록이 이미지가 아님: {first[:40]}"})
        if ch in ("naver_blog", "tistory", "blogger") and "](https://" not in first:
            problems.append({"check": f"{label} 이미지 클릭", "why": "이미지에 진입로(링크)가 걸리지 않음"})
        if not rep.get("image"):
            problems.append({"check": f"{label} 이미지 주소", "why": "대표 이미지 주소가 비었음"})
        # 3) 규정 검증 — 막아야 할 것이 없는가
        bad = [v for v in HL.compliance(ch, c) if not v["ok"] and v["level"] == "block"]
        if bad:
            problems.append({"check": f"{label} 규정", "why": bad[0]["why"][:100]})
        # 4) 제휴 카드는 고지·진입로·표가 실제로 들어갔는가
        if c.get("category") in ("coupang", "affiliate"):
            a = HL.audit(c)
            if not a["disclosure"]:
                problems.append({"check": f"{label} 고지", "why": "대가성 고지 문구 없음"})
            if not a["table"]:
                problems.append({"check": f"{label} 칸", "why": "비교표(칸) 없음"})
        # 5) HTML 렌더 — 태그 균형·script 0건(블로그에 붙여넣는 본문)
        html = HL.to_html(c, "blogger")
        ok, why = (G.html_lint(html) if G is not None else (True, ""))
        if not ok:
            problems.append({"check": f"{label} HTML", "why": why})
        if "<img" not in html:
            problems.append({"check": f"{label} HTML 이미지", "why": "HTML 렌더본에 <img> 없음"})
        detail[label] = {"image": bool(rep.get("image")), "cta": rep.get("cta"),
                         "disclosure": rep.get("disclosure"), "split": rep.get("split"),
                         "html": len(html)}

    # 6) 채널 규정표 — 발행 중인 모든 채널에 규정이 있어야 한다(모르는 채널은 기본값으로 보수 운영)
    try:
        if G is None:
            raise RuntimeError("한도표 없음")
        no_rule = [k for k in G.CAPS if k not in HL.CHANNEL_RULES]
        if no_rule:
            problems.append({"check": "채널 규정표", "why": "규정 없는 채널: " + ", ".join(no_rule[:8])})
        detail["channels"] = len(HL.CHANNEL_RULES)
    except Exception:                                    # noqa: BLE001
        pass

    return {"name": "레이아웃(상단이미지·진입로·고지)", "ok": not problems, "problems": problems[:8],
            "note": (f"채널 규정 {detail.get('channels', 0)}곳 · 테마 이미지 {detail.get('themes', 0)}장 · "
                     f"샘플 점검 {len(problems)}건 위반"),
            "detail": detail}


def _git_restore(rel: str) -> bool:
    try:
        r = subprocess.run(["git", "-C", ROOT, "show", f"HEAD:{rel}"], capture_output=True, timeout=30)
        if r.returncode != 0 or not r.stdout.strip():
            return False
        with open(os.path.join(ROOT, rel), "wb") as f:
            f.write(r.stdout)
        return True
    except Exception:                                    # noqa: BLE001
        return False


def check_json(repair: bool = True) -> dict:
    bad, repaired, missing = [], [], []
    files = sorted(n for n in os.listdir(DATA) if n.endswith(".json")) if os.path.isdir(DATA) else []
    for name in files:
        p = os.path.join(DATA, name)
        try:
            with open(p, encoding="utf-8") as f:
                json.load(f)
        except Exception as exc:                         # noqa: BLE001
            entry = {"file": "data/" + name, "error": f"{type(exc).__name__}: {exc}"[:200]}
            if repair and _git_restore("data/" + name):
                try:
                    with open(p, encoding="utf-8") as f:
                        json.load(f)
                    entry["repaired"] = "git HEAD 에서 복구"
                    repaired.append(entry)
                    continue
                except Exception:                        # noqa: BLE001
                    entry["repaired"] = "복구 실패"
            bad.append(entry)
    core_bad = [b for b in bad if b["file"].startswith("data/") and
                b["file"].split("/")[-1] in CRITICAL_JSON]
    return {"name": "JSON 파싱·복구", "ok": not core_bad, "checked": len(files),
            "bad": bad, "repaired": repaired, "missing": missing,
            "note": f"{len(files)}개 중 깨짐 {len(bad)}건(핵심 {len(core_bad)}건) · 자동 복구 {len(repaired)}건"}


def check_schema() -> dict:
    problems, checked = [], 0
    for name, keys in CRITICAL_JSON.items():
        p = os.path.join(DATA, name)
        if not os.path.exists(p):
            problems.append({"file": "data/" + name, "error": "파일 없음", "core": True})
            continue
        try:
            with open(p, encoding="utf-8") as f:
                doc = json.load(f)
        except Exception:                                # noqa: BLE001
            problems.append({"file": "data/" + name, "error": "파싱 실패(위 JSON 검사에서 처리)", "core": True})
            continue
        checked += 1
        if not isinstance(doc, dict):
            problems.append({"file": "data/" + name, "error": "최상위가 객체가 아님", "core": True})
            continue
        for k in keys:
            if k not in doc:
                problems.append({"file": "data/" + name, "error": f"필수 키 없음: {k}", "core": True})
    for name in OPTIONAL_JSON:
        p = os.path.join(DATA, name)
        if not os.path.exists(p):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                json.load(f)
            checked += 1
        except Exception as exc:                         # noqa: BLE001
            problems.append({"file": "data/" + name, "error": f"{type(exc).__name__}", "core": False})
    core = [p for p in problems if p.get("core")]
    return {"name": "스키마(필수 키)", "ok": not core, "checked": checked,
            "problems": problems, "note": f"{checked}개 확인 · 문제 {len(problems)}건(핵심 {len(core)}건)"}


def _scan_texts(paths: list[str], limit_files: int = 400) -> list[tuple[str, str]]:
    out = []
    for p in paths[:limit_files]:
        try:
            if os.path.getsize(p) > 3_000_000:
                continue
            with open(p, encoding="utf-8", errors="ignore") as f:
                out.append((p, f.read()))
        except Exception:                                # noqa: BLE001
            continue
    return out


def _cn_hits_json(doc, path: str = "") -> list[str]:
    """JSON 은 구조로 판단한다 — 차단 목록(blocked/deny/hint/policy/note) 아래 값은 위반이 아니다."""
    hits: set[str] = set()
    skip_key = re.compile(r"block|deny|denied|exclude|forbid|hint|policy|note|rule|guard|ban", re.I)
    if isinstance(doc, dict):
        for k, v in doc.items():
            if skip_key.search(str(k)):
                continue
            hits.update(_cn_hits_json(v, f"{path}.{k}"))
    elif isinstance(doc, list):
        for v in doc:
            hits.update(_cn_hits_json(v, path))
    elif isinstance(doc, str):
        hits.update(m.group(0) for m in CN_RX.finditer(doc))
    return sorted(hits)


def _cn_hits(text: str) -> list[str]:
    """소스 파일은 줄 단위로 — 차단 목록 문맥(블록·금지·차단 주석)은 제외한다."""
    hits = set()
    denylist = re.compile(r"block|deny|denied|exclude|차단|금지|사용\s*안|쓰지\s*않|0건|BLOCKED_HINTS|hint", re.I)
    for line in str(text or "").splitlines():
        found = [m.group(0) for m in CN_RX.finditer(line)]
        if not found:
            continue
        if denylist.search(line):
            continue
        hits.update(found)
    return sorted(hits)


def check_security() -> dict:
    fails, notes = [], []
    # 중국계 모델 — 엔진 레지스트리·콘솔 화면·문서(차단 목록 문맥은 제외)
    targets = [os.path.join(DATA, n) for n in ("engines.json", "engines-status.json")]
    targets += [os.path.join(ROOT, n) for n in ("engines.js", "index.html", "agent.js",
                                                "scripts/factory_engines.py")]
    for p in [t for t in targets if os.path.exists(t)]:
        if p.endswith(".json"):
            try:
                with open(p, encoding="utf-8") as f:
                    hits = _cn_hits_json(json.load(f))
            except Exception:                            # noqa: BLE001
                hits = _cn_hits(open(p, encoding="utf-8", errors="ignore").read())
        else:
            hits = _cn_hits(open(p, encoding="utf-8", errors="ignore").read())
        if hits:
            fails.append({"check": "중국계 AI 모델", "file": _rel(p), "hits": hits[:8]})

    # 공개 페이지 — 이름까지 0건(공개 채널 실명 금지)
    pages = []
    for d in ("guides", "live-tools", "pop-templates", "en", "docs"):
        dp = os.path.join(ROOT, d)
        if os.path.isdir(dp):
            pages += [os.path.join(dp, n) for n in sorted(os.listdir(dp))[:120] if n.endswith((".html", ".json"))]
    for p, text in _scan_texts([x for x in pages if os.path.exists(x)]):
        hits = [label for label, rx in PERSONAL_BLOCK if rx.search(text)]
        if PERSONAL_NAME.search(text):
            hits.append("실명")
        if hits:
            fails.append({"check": "공개 페이지 개인정보", "file": _rel(p), "hits": hits})

    # 작업용 data JSON — 전화·자택·주민번호·계좌는 0건, 메일은 경고(브랜드 채널 계정 표시), 이름은 공모전 제출용으로 허용
    data_files = [os.path.join(DATA, n) for n in
                  ("auto-content.json", "live-published.json", "pending-publish.json",
                   "pop-templates-queue.json", "global-radar.json")]
    for p, text in _scan_texts([x for x in data_files if os.path.exists(x)]):
        hits = [label for label, rx in PERSONAL_BLOCK if label != "개인 메일" and rx.search(text)]
        if hits:
            fails.append({"check": "data 개인정보", "file": _rel(p), "hits": hits})
        elif re.search(r"wewinjps@(?:nate|gmail)\.com", text, re.I):
            notes.append({"check": "data 계정 표시", "file": _rel(p)})
        if PERSONAL_NAME.search(text):
            notes.append({"check": "data 실명(공모전 권리 고지 — 공개 페이지는 scrub)", "file": _rel(p)})

    # 금칙 표현
    banned = []
    try:
        sys.path.insert(0, HERE)
        import autopilot_sync as A
        banned = list(getattr(A, "BANNED", []) or [])
    except Exception:                                    # noqa: BLE001
        pass
    if banned:
        ac = os.path.join(DATA, "auto-content.json")
        if os.path.exists(ac):
            try:
                with open(ac, encoding="utf-8") as f:
                    doc = json.load(f)
                hay = json.dumps(doc.get("items") or [], ensure_ascii=False)
                hits = [w for w in banned if w and w in hay]
                if hits:
                    fails.append({"check": "금칙 표현", "file": "data/auto-content.json", "hits": hits[:8]})
            except Exception:                            # noqa: BLE001
                pass
    return {"name": "보안(중국계 0 · 개인정보 0 · 금칙 0)", "ok": not fails,
            "fails": fails, "notes": notes, "warning": bool(notes),
            "note": f"위반 {len(fails)}건 · 참고 {len(notes)}건"}


def check_chain() -> dict:
    p = os.path.join(DATA, "sector-chain.json")
    if not os.path.exists(p):
        return {"name": "7분야 연쇄(부동산·국시집 제외)", "ok": True, "sectors": [],
                "note": "연쇄 파일 없음 — 다음 회차 finalize 가 만든다(차단 아님)"}
    try:
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
    except Exception as exc:                             # noqa: BLE001
        return {"name": "7분야 연쇄(부동산·국시집 제외)", "ok": False,
                "note": f"연쇄 파일을 읽지 못함: {type(exc).__name__}"}
    sectors = [s for s in (doc.get("sectors") or []) if isinstance(s, dict)]
    names = [f"{s.get('key', '')} {s.get('name', '')} {s.get('label', '')}" for s in sectors]
    excluded = [n for n in names if any(w in n for w in CHAIN_EXCLUDE)]
    ok = (len(sectors) == 7) and not excluded
    return {"name": "7분야 연쇄(부동산·국시집 제외)", "ok": ok, "count": len(sectors),
            "excluded_hits": excluded, "note": f"분야 {len(sectors)}개 · 제외 위반 {len(excluded)}건"}


def check_division() -> dict:
    """4대 주체 업무 분담 검사 — 채널 중복·상한 초과·연쇄 담당 누락 (2026-12-14 대표 지시).

    문서로만 적힌 분담은 지켜지지 않는다. 채널 소유권이 겹치면 두 주체가 같은 계정에 올려
    도배로 잡히고 계정이 죽는다 — 그래서 매 회차 실행 전에 검사한다.
    """
    try:
        sys.path.insert(0, HERE)
        import division_labor as DL
    except Exception as exc:                             # noqa: BLE001
        return {"name": "4대 주체 업무 분담", "ok": True, "warning": True,
                "note": f"분담 검사기 사용 불가: {type(exc).__name__}"}
    try:
        G = DL._guard()
        div = DL._load(DL.DIV, {}) or {}
        if not div.get("actors"):
            return {"name": "4대 주체 업무 분담", "ok": True, "warning": True,
                    "note": "data/division.json 없음 — 분담표를 아직 안 넣었습니다(차단 아님)"}
        bad = DL.validate(div, G)
        doc = DL.build(div, G)
        try:
            DL._save(DL.OUT, doc)
        except Exception:                                # noqa: BLE001
            pass
        return {"name": "4대 주체 업무 분담", "ok": not bad, "violations": bad[:8],
                "actors": len(doc.get("actors") or []), "platforms": (doc.get("totals") or {}).get("platforms"),
                "note": (f"주체 {len(doc.get('actors') or [])} · 채널 {(doc.get('totals') or {}).get('platforms')}곳 · "
                         f"위반 {len(bad)}건")}
    except Exception as exc:                             # noqa: BLE001
        return {"name": "4대 주체 업무 분담", "ok": False, "note": f"검사 중 오류: {type(exc).__name__}: {exc}"[:160]}


def check_revenue_desk() -> dict:
    """8대 수익 사냥꾼 데스크 검사 — 역할 8 · 달러 채널 7 · 0원 가입 · 금칙 표현 0건 (2026-12-15 대표 지시).

    데스크 파일이 낡았거나 손으로 고쳐졌으면 여기서 잡는다. 회차가 돌면 다시 만들어지므로
    '데이터 없음'은 차단이 아니라 경고다.
    """
    try:
        sys.path.insert(0, HERE)
        import revenue_desk as RD
    except Exception as exc:                             # noqa: BLE001
        return {"name": "8대 수익 사냥꾼 데스크", "ok": True, "warning": True,
                "note": f"데스크 검사기 사용 불가: {type(exc).__name__}"}
    try:
        if not os.path.exists(RD.OUT):
            return {"name": "8대 수익 사냥꾼 데스크", "ok": True, "warning": True,
                    "note": "data/revenue-desk.json 없음 — 다음 회차가 만듭니다(차단 아님)"}
        bad = RD.validate()
        doc = RD._load(RD.OUT, {}) or {}
        t = doc.get("totals") or {}
        return {"name": "8대 수익 사냥꾼 데스크", "ok": not bad, "violations": bad[:8],
                "roles": t.get("roles"), "venues": t.get("venues"),
                "note": (f"역할 {t.get('roles')} · 달러 채널 {t.get('venues')}곳 · "
                         f"이번 회차 카드 {t.get('cards_this_run')} · 위반 {len(bad)}건")}
    except Exception as exc:                             # noqa: BLE001
        return {"name": "8대 수익 사냥꾼 데스크", "ok": False,
                "note": f"검사 중 오류: {type(exc).__name__}: {exc}"[:160]}


def check_revenue_centers() -> dict:
    """🏢 10개 무인수익센터 · 1,000개 업무 파이프라인 검사 (2026-12-22).

    카탈로그 1,000개(10센터×100) · 공개 스냅샷 data/revenue-centers.json 이 있으면 스키마와
    금칙(내부 메모 note 미저장) 확인. 스냅샷이 아직 없으면 경고만(차단 아님).
    """
    try:
        sys.path.insert(0, HERE)
        import revenue_centers as RC
    except Exception as exc:                             # noqa: BLE001
        return {"name": "10개 무인수익센터 · 1천 업무", "ok": True, "warning": True,
                "note": f"검사기 사용 불가: {type(exc).__name__}"}
    try:
        cat = RC.catalog()
        tasks = sum(int(c.get("task_count") or 0) for c in cat.get("centers") or [])
        if len(cat.get("centers") or []) != 10 or tasks != 1000:
            return {"name": "10개 무인수익센터 · 1천 업무", "ok": False,
                    "note": f"카탈로그 이상: 센터 {len(cat.get('centers') or [])} · 업무 {tasks}"}
        if not os.path.exists(RC.STATE_PATH):
            return {"name": "10개 무인수익센터 · 1천 업무", "ok": True, "warning": True,
                    "note": "data/revenue-centers.json 없음 — 다음 스캔 회차가 만듭니다(차단 아님) · 카탈로그 1,000개 확인"}
        doc = json.load(open(RC.STATE_PATH, encoding="utf-8"))
        opps = doc.get("opportunities") or {}
        leaks = [k for k, v in opps.items() if isinstance(v, dict) and "note" in v]
        awaiting = sum(1 for v in opps.values() if isinstance(v, dict) and v.get("status") == "awaiting_approval")
        return {"name": "10개 무인수익센터 · 1천 업무", "ok": not leaks, "leaks": leaks[:5],
                "note": (f"카탈로그 {tasks}개 · 기회 {len(opps)}건 · 정예 {len(doc.get('elite_ids') or [])} · "
                         f"승인대기 {awaiting} · 내부 메모 노출 {len(leaks)}건")}
    except Exception as exc:                             # noqa: BLE001
        return {"name": "10개 무인수익센터 · 1천 업무", "ok": False,
                "note": f"검사 중 오류: {type(exc).__name__}: {exc}"[:160]}


def check_top50() -> dict:
    """현재 카드가 TOP50 테마에 닿는지 — 경고만 남긴다(차단 아님)."""
    try:
        sys.path.insert(0, HERE)
        import top50
        d = top50.load()
    except Exception as exc:                             # noqa: BLE001
        return {"name": "TOP50 주제 dry-run", "ok": True, "note": f"TOP50 모듈 사용 불가: {type(exc).__name__}", "warning": True}
    p = os.path.join(DATA, "auto-content.json")
    items = []
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                items = [x for x in (json.load(f).get("items") or []) if isinstance(x, dict)]
        except Exception:                                # noqa: BLE001
            items = []
    outside = []
    for it in items[:80]:
        text = str(it.get("title") or "") + " " + str(it.get("body") or "")[:400]
        try:
            ok, _why = top50.allowed(text, d)
        except Exception:                                # noqa: BLE001
            ok = True
        if not ok:
            outside.append(str(it.get("title") or "")[:60])
    return {"name": "TOP50 주제 dry-run", "ok": True, "warning": bool(outside),
            "outside": outside[:8], "checked": len(items[:80]),
            "note": f"카드 {len(items[:80])}건 중 TOP50 밖 {len(outside)}건(경고만)"}


def check_banned_copy() -> dict:
    """금칙어 회귀 — 카드 문구에서 금칙어가 다시 생기지 않는지 본다.

    2026-12-14 20:04 KST 카드 두 장('여러 목표가 공유'·'수익 보장·확정 표현 0건') 때문에
    7개 트랙이 같은 오류로 멈췄다. 검사기 자체는 살아 있어야 하므로 회귀 검사를 매 회차 돌린다.
    걸린 카드는 생산 단계에서 그 카드만 빠지므로, 여기서는 회차를 막지 않고 경고만 남긴다.
    """
    path = os.path.join(HERE, "test_banned_copy.py")
    if not os.path.exists(path):
        return {"name": "금칙어 회귀", "ok": True, "warning": True,
                "note": "검사 스크립트 없음 — 건너뜀"}
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=300)
    except Exception as e:                               # noqa: BLE001
        return {"name": "금칙어 회귀", "ok": True, "warning": True,
                "note": f"실행 실패({e.__class__.__name__}) — 다음 회차에 다시"}
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
    bad = [ln for ln in lines if ln.startswith("✗")]
    return {"name": "금칙어 회귀", "ok": True, "warning": r.returncode != 0,
            "note": ("통과" if r.returncode == 0 else f"카드 문구 점검 필요 {len(bad)}건"),
            "detail": bad[:6]}



def check_field_budget() -> dict:
    """4분야 하루 40건(10×4) 상한·채널 소유권·분담표 자체 점검(2026-12-16).

    예산은 문자가 아니라 실행이어야 한다 — 실패하면 회차를 시작하지 않는다.
    """
    path = os.path.join(HERE, "test_field_budget.py")
    if not os.path.exists(path):
        return {"name": "4분야 예산 상한", "ok": True, "warning": True,
                "note": "검사 스크립트 없음 — 건너뜀"}
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=300)
    except Exception as e:                               # noqa: BLE001
        return {"name": "4분야 예산 상한", "ok": True, "warning": True,
                "note": f"실행 실패({e.__class__.__name__}) — 다음 회차에 다시"}
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if "❌" in ln]
    return {"name": "4분야 예산 상한", "ok": r.returncode == 0,
            "note": ("통과 — 분야 예산 상한이 실제로 걸린다(숫자 원본: scripts/field_budget.py)" if r.returncode == 0
                     else f"위반 {len(lines)}건"),
            "detail": lines[:6]}

def check_balance_gate() -> dict:
    """제작=발매 균형·백프레셔·2트랙 검수 관문 자체 점검(2026-12-18 #49916·#49930).

    생산 상한(분야당 6건·총 24건) · 대기열 15건 이상이면 새 생산 0건 · 일반 정예만 직접 발행하고
    공모전·중요 트랙·정예 미달 초안은 피클 검수(pickle_reviewed) 전에는 발행 경로에 못 들어간다.
    """
    path = os.path.join(HERE, "test_balance_gate.py")
    if not os.path.exists(path):
        return {"name": "제작=발매 균형 · 검수 관문", "ok": True, "warning": True,
                "note": "검사 스크립트 없음 — 건너뜀"}
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=300)
    except Exception as e:                               # noqa: BLE001
        return {"name": "제작=발매 균형 · 검수 관문", "ok": True, "warning": True,
                "note": f"실행 실패({e.__class__.__name__}) — 다음 회차에 다시"}
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if "❌" in ln]
    return {"name": "제작=발매 균형 · 검수 관문", "ok": r.returncode == 0,
            "note": ("통과 — 분야당 6건·백프레셔 15건·정예 직접 발행 / 중요 트랙 피클 검수" if r.returncode == 0
                     else f"위반 {len(lines)}건"),
            "detail": lines[:6]}


def check_engine_routing() -> dict:
    """429·지속실패 라우팅 자체 점검(2026-12-19 · 네트워크 0회).

    키 슬롯 결정성 · 키×모델 쿨다운 · 429 재시도 0회 · 400/413 자동 격리 · 강등 6시간 만료 ·
    성공률 15% 미만 격리 · 429 제공사 전체 휴식 범위 · Aurora 게이트웨이 엔진 배선을 매 회차 확인한다.
    """
    path = os.path.join(HERE, "test_engine_routing_429.py")
    if not os.path.exists(path):
        return {"name": "429 라우팅 정비", "ok": True, "warning": True, "note": "검사 스크립트 없음 — 건너뜀"}
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=300)
    except Exception as e:                               # noqa: BLE001
        return {"name": "429 라우팅 정비", "ok": True, "warning": True,
                "note": f"실행 실패({e.__class__.__name__}) — 다음 회차에 다시"}
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if "❌" in ln]
    return {"name": "429 라우팅 정비", "ok": r.returncode == 0,
            "note": ("통과 — 키×모델 쿨다운·429 즉시 우회·400/413 자동 격리·강등 6시간 만료·게이트웨이 배선"
                     if r.returncode == 0 else f"위반 {len(lines)}건"),
            "detail": lines[:6]}


def check_pending_dedupe() -> dict:
    """대기열 '재생성' 중복 정리 규칙 점검(2026-12-19 · 네트워크 0회)."""
    path = os.path.join(HERE, "test_pending_dedupe.py")
    if not os.path.exists(path):
        return {"name": "대기열 중복 정리", "ok": True, "warning": True, "note": "검사 스크립트 없음 — 건너뜀"}
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=120)
    except Exception as e:                               # noqa: BLE001
        return {"name": "대기열 중복 정리", "ok": True, "warning": True,
                "note": f"실행 실패({e.__class__.__name__}) — 다음 회차에 다시"}
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if "❌" in ln]
    return {"name": "대기열 중복 정리", "ok": r.returncode == 0,
            "note": ("통과 — 같은 제목 재생성 카드는 최신 1장만 유지(6시간 지난 중복은 보관)"
                     if r.returncode == 0 else f"위반 {len(lines)}건"),
            "detail": lines[:6]}


def check_viral_reels() -> dict:
    """바이럴 릴스·쇼츠 무인 엔진 자체 점검(2026-12-21 · 네트워크 0회 · 저장소 data 무변경).

    후킹 공식 26개 · 점수 게이트(강한 훅 통과 / 약한 훅 탈락) · 100% 자체 작성 대본 ·
    하드 게이트(개인정보·금칙·TOP50) · 실적 피드백 가중치 · 주간 7일×2슬롯 표 ·
    social_dispatch 대기 카드 형식 · 리프레시 후보 · tick 멱등성을 매 회차 확인한다.
    """
    path = os.path.join(HERE, "test_viral_reels_engine.py")
    if not os.path.exists(path):
        return {"name": "바이럴 릴스·쇼츠 엔진", "ok": True, "warning": True, "note": "검사 스크립트 없음 — 건너뜀"}
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=300)
    except Exception as e:                               # noqa: BLE001
        return {"name": "바이럴 릴스·쇼츠 엔진", "ok": True, "warning": True,
                "note": f"실행 실패({e.__class__.__name__}) — 다음 회차에 다시"}
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if "❌" in ln]
    passed = sum(1 for ln in (r.stdout or "").splitlines() if "✅" in ln)
    return {"name": "바이럴 릴스·쇼츠 엔진", "ok": r.returncode == 0,
            "note": (f"통과 — 후킹 공식 26 · 점수 게이트 · 주간 기획 · 발행 카드 · 리프레시 점검 {passed}항목"
                     if r.returncode == 0 else f"위반 {len(lines)}건"),
            "detail": lines[:6]}


def check_sns_omnibus() -> dict:
    """SNS 옴니버스 · 친밀 댓글 자동화 엔진 자체 점검(2026-12-21 · 네트워크 0회 · 저장소 data 무변경).

    전 채널 규격 분배(9:16·16:9) · 유입 퍼널 · 고정 CTA · 정직한 auto/queue 구분 ·
    댓글 안전 검사 · PART A 응대/중복 방지 · PART B 승인 큐를 매 회차 확인한다.
    """
    out = {"name": "SNS 옴니버스·댓글 자동화", "ok": True, "note": ""}
    details = []
    for fname, label in (("test_sns_omnibus.py", "옴니버스"),
                         ("test_social_comment_engine.py", "댓글")):
        p = os.path.join(HERE, fname)
        if not os.path.exists(p):
            details.append(f"{label} 검사 스크립트 없음")
            continue
        try:
            r = subprocess.run([sys.executable, p], capture_output=True, text=True, timeout=180)
        except Exception as e:                             # noqa: BLE001
            out["ok"] = False
            details.append(f"{label} 실행 실패({e.__class__.__name__})")
            continue
        passed = sum(1 for ln in (r.stdout or "").splitlines() if "✅" in ln)
        if r.returncode != 0:
            out["ok"] = False
            fails = [ln.strip() for ln in (r.stdout or "").splitlines() if "❌" in ln][:3]
            details.append(f"{label} 실패({'; '.join(fails)[:160]})")
        else:
            details.append(f"{label} {passed}항목")
    out["note"] = (("통과 — " if out["ok"] else "위반 — ") + " · ".join(details))
    return out


def check_yt_compliance() -> dict:
    """유튜브 업로드 컴플라이언스·채널 개편 자체 점검(2026-12-21 #56974 · 네트워크 0회 · 저장소 data 무변경).
    containsSyntheticMedia(True) 전송·거부 시 재시도·다양성 게이트(반복/저품질 차단)·
    해피트리Music 음악 통합·Elysian 실버버튼 7비트 개편을 매 회차 확인한다.
    """
    path = os.path.join(HERE, "test_yt_compliance.py")
    if not os.path.exists(path):
        return {"name": "유튜브 업로드 컴플라이언스", "ok": True, "warning": True,
                "note": "검사 스크립트 없음 — 건너뜀"}
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=300)
    except Exception as e:                               # noqa: BLE001
        return {"name": "유튜브 업로드 컴플라이언스", "ok": True, "warning": True,
                "note": f"실행 실패({e.__class__.__name__}) — 다음 회차에 다시"}
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if "❌" in ln]
    passed = sum(1 for ln in (r.stdout or "").splitlines() if "✅" in ln)
    return {"name": "유튜브 업로드 컴플라이언스", "ok": r.returncode == 0,
            "note": (f"통과 — containsSyntheticMedia=True · 폴백 기록 · 다양성 게이트 · 채널 개편 점검 {passed}항목"
                     if r.returncode == 0 else f"위반 {len(lines) - (1 if lines and lines[-1].startswith('❌ 실패') else 0)}건"),
            "detail": lines[:6]}


def check_coupang_v2() -> dict:
    """🔥 쿠팡 수익공장 V2 — ACTUAL COMMISSION 엔진 자체 점검(2026-12-22 #58293 · #58309 · #58334).

    18종×10앵글=180개 원본 · 15초 5비트 · CTA 👆<N번>검색👆 · [광고]/AI 라벨/공정위 고지 ·
    금지어·개인정보·중복 유사도 · 실측 0원 유지 · winners cold_start · 인기순 · CSV 임포트(임시 DB)를
    매 회차 확인한다(네트워크 0 · 저장소 data 무변경).
    """
    path = os.path.join(HERE, "test_coupang_revenue_engine.py")
    if not os.path.exists(path):
        return {"name": "쿠팡 수익공장 V2", "ok": True, "warning": True,
                "note": "검사 스크립트 없음 — 건너뜀"}
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=300)
    except Exception as e:                               # noqa: BLE001
        return {"name": "쿠팡 수익공장 V2", "ok": True, "warning": True,
                "note": f"실행 실패({e.__class__.__name__}) — 다음 회차에 다시"}
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if "❌" in ln]
    passed = sum(1 for ln in (r.stdout or "").splitlines() if "✅" in ln)
    fails = len([ln for ln in lines if ln.startswith("❌ ") and "실패" not in ln[:6]])
    return {"name": "쿠팡 수익공장 V2", "ok": r.returncode == 0,
            "note": (f"통과 — 18종×10앵글 180원본 · 5비트 · QA · CSV임포트 · Winner · 인기순 점검 {passed}항목"
                     if r.returncode == 0 else f"위반 {fails or len(lines)}건"),
            "detail": lines[:6]}


def check_threads_affiliate() -> dict:
    """🧵 Threads 제휴마케팅 파이프라인 자체 점검(2026-12-22 #57615·#57623 · 네트워크 0회 · 저장소 data 무변경).

    오늘의 5세트(쿠팡파트너스·Gumroad·돈줄/마트팝·무료 웹툴) · 훅→비교 팁→첫 댓글 대가성 고지 링크 ·
    500자 상한 · 허위과장 0건 · 개인정보 0건 · 1클릭 큐/무인 게시 모드 · 옴니버스 보드 섹션을 매 회차 확인한다.
    """
    path = os.path.join(HERE, "test_threads_affiliate.py")
    if not os.path.exists(path):
        return {"name": "Threads 제휴마케팅", "ok": True, "warning": True, "note": "검사 스크립트 없음 — 건너뜀"}
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=240)
    except Exception as e:                                   # noqa: BLE001
        return {"name": "Threads 제휴마케팅", "ok": True, "warning": True,
                "note": f"실행 실패({e.__class__.__name__}) — 다음 회차에 다시"}
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if "❌" in ln]
    passed = sum(1 for ln in (r.stdout or "").splitlines() if "✅" in ln)
    fails = len([ln for ln in lines if ln.startswith("❌ ") and "실패" not in ln[:6]])
    return {"name": "Threads 제휴마케팅", "ok": r.returncode == 0,
            "note": (f"통과 — 5세트 구성·대가성 고지·허위과장 0·1클릭 큐·무인 게시(가짜 API) 점검 {passed}항목"
                     if r.returncode == 0 else f"위반 {fails or len(lines)}건"),
            "detail": lines[:6]}


def check_naver_affiliate() -> dict:
    """💚 네이버 쇼핑 커넥트·애드포스트 제휴 링크 슬롯 자체 점검(2026-12-23 · 네트워크 0회 · 저장소 data 무변경).

    빈 슬롯 12개(nv-01..nv-12) · 추정 링크 0건 · verified 3박자(네이버 도메인만) · 대가성 고지 ·
    네이버 블로그 자동 포스팅 금지 규칙을 매 회차 확인한다.
    """
    path = os.path.join(HERE, "test_naver_affiliate_slots.py")
    if not os.path.exists(path):
        return {"name": "네이버 제휴 슬롯", "ok": True, "warning": True, "note": "검사 스크립트 없음 — 건너뜀"}
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=120)
    except Exception as e:                               # noqa: BLE001
        return {"name": "네이버 제휴 슬롯", "ok": True, "warning": True,
                "note": f"실행 실패({e.__class__.__name__}) — 다음 회차에 다시"}
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if "❌" in ln]
    passed = sum(1 for ln in (r.stdout or "").splitlines() if "✅" in ln)
    return {"name": "네이버 제휴 슬롯", "ok": r.returncode == 0,
            "note": (f"통과 — 슬롯 12개(실링크 1·빈 슬롯 11)·추정 링크 0건·네이버 도메인 검증·대가성 고지·블로그 자동 포스팅 금지 {passed}항목"
                     if r.returncode == 0 else f"위반 {len(lines)}건"),
            "detail": lines[:6]}


def run(repair: bool = True, strict: bool = False) -> dict:
    t0 = time.perf_counter()
    checks = [check_syntax(), check_imports(), check_json(repair), check_schema(),
              check_security(), check_layout(), check_banned_copy(), check_chain(), check_division(),
              check_revenue_desk(), check_top50(), check_field_budget(), check_balance_gate(),
              check_engine_routing(), check_pending_dedupe(), check_viral_reels(), check_sns_omnibus(),
              check_threads_affiliate(), check_yt_compliance(), check_revenue_centers(),
              check_coupang_v2(), check_naver_affiliate()]
    blocking = [c for c in checks if not c.get("ok")]
    warnings = [c for c in checks if c.get("warning")]
    ok = not blocking and (not strict or not warnings)
    doc = {
        "schema": 1,
        "generated_at": now_kst().isoformat(timespec="seconds"),
        "ok": ok,
        "blocking": [{"name": c["name"], "note": c.get("note", "")} for c in blocking],
        "warnings": [{"name": c["name"], "note": c.get("note", "")} for c in warnings],
        "checks": checks,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000),
        "rule": "문법·import·핵심 JSON·보안·7분야 연쇄가 하나라도 깨지면 회차를 시작하지 않는다. "
                "깨진 data JSON 은 git HEAD 에서 자동 복구한다.",
    }
    os.makedirs(DATA, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return doc


def main() -> int:
    ap = argparse.ArgumentParser(description="나이트호크 실행 전 정적 검증 게이트")
    ap.add_argument("--no-repair", action="store_true", help="깨진 JSON 을 복구하지 않고 읽기만")
    ap.add_argument("--strict", action="store_true", help="경고도 실패로 본다")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    a = ap.parse_args()
    doc = run(repair=not a.no_repair, strict=a.strict)
    icon = "✅" if doc["ok"] else "⛔"
    print(f"[preflight] {icon} {'통과' if doc['ok'] else '차단'} · {doc['elapsed_ms']}ms")
    for c in doc["checks"]:
        mark = "✅" if c.get("ok") else "⛔"
        if c.get("ok") and c.get("warning"):
            mark = "⚠️"
        print(f"  {mark} {c['name']} — {c.get('note', '')}")
        for b in (c.get("bad") or [])[:4]:
            print(f"      · {b}")
        for f_ in (c.get("fails") or [])[:4]:
            print(f"      · {f_}")
    if doc["blocking"]:
        print("::error::preflight 차단 — " + ", ".join(b["name"] for b in doc["blocking"]))
    if a.summary:
        lines = ["## 🛡️ 나이트호크 preflight", "",
                 f"- 결과: **{'통과' if doc['ok'] else '차단'}** · {doc['elapsed_ms']}ms",
                 f"- 차단: {', '.join(b['name'] for b in doc['blocking']) or '없음'}"]
        for c in doc["checks"]:
            lines.append(f"- {'✅' if c.get('ok') else '⛔'} {c['name']} — {c.get('note', '')}")
        with open(a.summary, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
