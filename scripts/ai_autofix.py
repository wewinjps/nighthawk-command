#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""에러 로그 AI 자가 수선 — 실패한 회차의 traceback을 읽고 '수정 패치안'을 만든다.

왜 필요한가 (2026-12-13 대표 지시: "성능을 더 끌어올려라 · 안 되는 기능까지 업글")
  무인 회차가 실패하면 지금은 사람이 로그를 열어 고쳐야 한다. 이 모듈은
  ① traceback에서 파일·줄·예외를 뽑고 ② 그 파일의 실제 코드 문맥을 붙여 ③ 무료 AI 앙상블에
  원인·수정안·정확한 교체 패치(find/replace)를 요청하고 ④ 패치를 **적용 전에** 문법·존재 여부로
  검증해 `data/autofix-proposals/` 에 남긴다. 자동 적용은 하지 않는다(사람이 보고 승인).

안전 원칙
  · 패치는 정확히 1개 파일·1개 교체만 제안한다(광범위 수정 금지).
  · find 문자열이 원본에 없으면 '적용 불가'로 버린다(추측 패치 금지).
  · 적용 검증은 메모리 컴파일(문법) + 현재 저장소 preflight(기준선) 로만 한다 — 저장소는 건드리지 않는다.
  · 개인정보·비밀키가 로그에 있으면 마스킹한다.

사용
    python3 scripts/ai_autofix.py --log /tmp/fail.log --dry-run
    python3 scripts/ai_autofix.py --text "Traceback (most recent call last): ..."
    python3 scripts/ai_autofix.py --log /tmp/fail.log --apply-check   # 문법 검증까지
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import traceback as _tb
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUTDIR = os.path.join(DATA, "autofix-proposals")
KST = timezone(timedelta(hours=9))

MASK = [
    (re.compile(r"(?:sk|pk|ghp|gho|xox[baprs])[-_A-Za-z0-9]{12,}"), "[KEY]"),
    (re.compile(r"\b\d{6}\s?-\s?\d{7}\b"), "[RRN]"),
    (re.compile(r"010[-.\s]?\d{3,4}[-.\s]?\d{4}"), "[PHONE]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[MAIL]"),
    (re.compile(r"349-0206-1524|7000-1858-7209"), "[ACCOUNT]"),
]


def now_kst() -> datetime:
    return datetime.now(KST)


def mask(text: str) -> str:
    s = str(text or "")
    for rx, rep in MASK:
        s = rx.sub(rep, s)
    return s


def parse_traceback(log: str) -> dict:
    """마지막 traceback 블록에서 파일·줄·예외를 뽑는다."""
    text = str(log or "")
    blocks = re.split(r"(?m)^Traceback \(most recent call last\):", text)
    block = ("Traceback (most recent call last):" + blocks[-1]) if len(blocks) > 1 else text
    frames = re.findall(r'File "([^"]+)", line (\d+), in ([^\n]+)', block)
    err = ""
    m = re.search(r"(?m)^([A-Za-z_][\w.]*(?:Error|Exception|Exit|Failure|Timeout)[^\n]*)$", block)
    if m:
        err = m.group(1).strip()
    if not err:
        lines = [l.strip() for l in block.strip().splitlines() if l.strip()]
        err = lines[-1][:300] if lines else ""
    last = frames[-1] if frames else ("", "0", "")
    return {"error": mask(err), "file": last[0], "line": int(last[1] or 0), "func": last[2],
            "frames": [{"file": f, "line": int(l), "func": fn} for f, l, fn in frames[-6:]],
            "block": mask(block)[-4000:]}


def read_context(path: str, line: int, span: int = 14) -> dict:
    """추적된 파일의 실제 코드 문맥(줄 번호 포함)."""
    full = path if os.path.isabs(path) else os.path.join(ROOT, path)
    if not os.path.exists(full):
        return {"ok": False, "path": path, "why": "파일을 찾을 수 없음"}
    if os.path.getsize(full) > 400_000:
        return {"ok": False, "path": path, "why": "파일이 너무 큼(400KB 초과)"}
    try:
        src = open(full, encoding="utf-8", errors="ignore").read()
    except Exception as exc:                      # noqa: BLE001
        return {"ok": False, "path": path, "why": str(exc)[:120]}
    lines = src.splitlines()
    a = max(1, line - span)
    b = min(len(lines), line + span)
    excerpt = "\n".join(f"{i:>5}| {lines[i - 1]}" for i in range(a, b + 1))
    return {"ok": True, "path": os.path.relpath(full, ROOT), "abs": full, "line": line,
            "lines": len(lines), "excerpt": mask(excerpt), "src": src}


SYS = ("너는 파이썬·자바스크립트 자동화 시스템의 장애 분석가다. traceback과 코드 문맥만 보고 원인을 확정한다. "
       "확실하지 않으면 '가설'이라고 표시한다. 결과는 JSON 하나만 출력한다.")


def _prompt(tb: dict, ctx: dict) -> str:
    return "\n".join([
        "[실패 traceback]", tb["block"][-1800:],
        "",
        f"[추적된 파일] {ctx.get('path')} (line {tb.get('line')}) — 아래 줄 번호는 실제 파일 기준",
        ctx.get("excerpt", "")[:2600],
        "",
        "[요청] 아래 JSON 형식 하나만 출력한다.",
        '{"cause":"한 줄 원인","confidence":"높음|보통|가설","plan":"고치는 방법 2~4줄",',
        ' "patch":{"file":"위 파일 경로","find":"원본에 있는 정확한 문자열(3~15줄)","replace":"교체 문자열"},',
        ' "risk":"이 패치의 부작용·확인할 것","test":"검증 방법 한 줄"}',
        "[규칙] patch.find 는 위 발췌에 실제로 존재하는 문자열이어야 한다. 여러 파일 수정·대규모 리팩터링 금지. "
        "비밀키·개인정보를 출력하지 않는다.",
    ])


def ask_ai(tb: dict, ctx: dict) -> dict:
    import factory_engines as FE
    prompt = _prompt(tb, ctx)
    r = {}
    try:
        r = FE.supercompute(prompt, system=SYS, max_tokens=1600) or {}
    except Exception:                             # noqa: BLE001
        r = {}
    txt = str((r or {}).get("text") or (r or {}).get("answer") or "")
    if not txt:
        try:
            r2 = FE.ask(prompt, system=SYS)
            txt = str((r2 or {}).get("text") or "")
            r = r2 or r
        except Exception as exc:                  # noqa: BLE001
            return {"ok": False, "why": f"AI 호출 실패 — {type(exc).__name__}: {exc}"[:200]}
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return {"ok": False, "why": "AI가 JSON을 주지 않음", "raw": txt[:600]}
    try:
        j = json.loads(m.group(0))
    except Exception:                             # noqa: BLE001
        return {"ok": False, "why": "JSON 파싱 실패", "raw": txt[:600]}
    j["engine"] = str((r or {}).get("badge") or (r or {}).get("engine") or "")
    return {"ok": True, "proposal": j}


def validate(proposal: dict, ctx: dict) -> dict:
    """저장소를 건드리지 않고 패치가 '적용 가능한지'만 검증한다(문법 + find 존재)."""
    p = (proposal or {}).get("patch") or {}
    find, rep, path = str(p.get("find") or ""), str(p.get("replace") or ""), str(p.get("file") or ctx.get("path") or "")
    out = {"find_exists": False, "compiles": None, "path_matches": path == ctx.get("path"), "why": []}
    src = ctx.get("src")
    if not src or not find:
        out["why"].append("원본 또는 find 없음")
        return out
    if find not in src:
        out["why"].append("find 문자열이 원본에 없음(발췌와 불일치)")
        return out
    out["find_exists"] = True
    patched = src.replace(find, rep, 1)
    if path.endswith(".py"):
        try:
            compile(patched, path, "exec")
            out["compiles"] = True
        except SyntaxError as exc:
            out["compiles"] = False
            out["why"].append(f"문법 오류: {exc.msg} (line {exc.lineno})")
    else:
        out["compiles"] = None                  # JS·HTML 은 preflight 대신 수동 확인
    out["changed_lines"] = len(rep.splitlines()) - len(find.splitlines())
    return out


def baseline_preflight() -> dict:
    """현재 저장소 기준선 점검(저장소는 바꾸지 않는다)."""
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, "preflight_check.py"), "--no-repair"],
                           cwd=ROOT, capture_output=True, text=True, timeout=240)
        tail = (r.stdout or r.stderr or "").strip().splitlines()[-1:]
        return {"ok": r.returncode == 0, "summary": tail[0][:200] if tail else ""}
    except Exception as exc:                      # noqa: BLE001
        return {"ok": False, "summary": f"{type(exc).__name__}: {exc}"[:160]}


def save(rec: dict) -> str:
    os.makedirs(OUTDIR, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", (rec.get("error") or "error").lower())[:40].strip("-") or "error"
    path = os.path.join(OUTDIR, now_kst().strftime("%Y%m%d-%H%M%S") + "-" + slug + ".json")
    json.dump(rec, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # 인덱스
    idx = os.path.join(OUTDIR, "index.json")
    items = []
    try:
        items = (json.load(open(idx, encoding="utf-8")) or {}).get("items") or []
    except Exception:                             # noqa: BLE001
        items = []
    items = ([{"at": rec["at"], "file": path, "error": rec["error"], "confidence": rec.get("confidence"),
               "validated": rec.get("validation", {}).get("find_exists")}] + items)[:60]
    json.dump({"schema": 1, "updated_at": rec["at"], "items": items},
              open(idx, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return path


def autofix(log_text: str, *, dry_run: bool = True, check: bool = False) -> dict:
    tb = parse_traceback(log_text)
    rec = {"at": now_kst().isoformat(timespec="seconds"), "error": tb["error"],
           "file": tb["file"], "line": tb["line"], "dry_run": dry_run}
    ctx = read_context(tb["file"], tb["line"])
    rec["context_ok"] = ctx.get("ok", False)
    if not ctx.get("ok"):
        rec["why"] = ctx.get("why")
        return rec
    got = ask_ai(tb, ctx)
    rec["ai_ok"] = got.get("ok")
    if not got.get("ok"):
        rec["why"] = got.get("why")
        rec["raw"] = got.get("raw")
        if not dry_run:
            rec["saved"] = save(rec)
        return rec
    prop = got["proposal"]
    rec.update({"cause": prop.get("cause", ""), "confidence": prop.get("confidence", ""),
                "plan": prop.get("plan", ""), "risk": prop.get("risk", ""), "test": prop.get("test", ""),
                "engine": prop.get("engine", ""), "patch": prop.get("patch") or {}})
    rec["validation"] = validate(prop, ctx)
    if check:
        rec["baseline_preflight"] = baseline_preflight()
    if not dry_run:
        rec["saved"] = save(rec)
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description="에러 로그 → AI 수정 패치안(자동 적용 없음)")
    ap.add_argument("--log", default="")
    ap.add_argument("--text", default="")
    ap.add_argument("--dry-run", action="store_true", help="파일로 저장하지 않고 화면에만")
    ap.add_argument("--apply-check", action="store_true", help="문법·기준선 preflight 까지")
    args = ap.parse_args()

    text = args.text
    if args.log:
        try:
            text = open(args.log, encoding="utf-8", errors="ignore").read()
        except Exception as exc:                  # noqa: BLE001
            print("로그를 읽지 못했습니다:", exc, file=sys.stderr)
            return 2
    if not text.strip():
        ap.error("--log 또는 --text 가 필요합니다")

    try:
        rec = autofix(text, dry_run=bool(args.dry_run), check=bool(args.apply_check))
    except Exception:                             # noqa: BLE001 - 자기 자신이 죽어도 traceback을 남긴다
        rec = {"at": now_kst().isoformat(timespec="seconds"), "error": "autofix 자체 실패",
               "trace": _tb.format_exc()[-1200:]}
    print(json.dumps(rec, ensure_ascii=False, indent=1)[:5000])
    return 0 if rec.get("ai_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
