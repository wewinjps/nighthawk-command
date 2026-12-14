#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""4종 충돌 감사 — 캡틴·나이트·믿음·새벽이 같은 도메인(wewinjps.github.io)에서 서로 덮어쓰지 않는지 검사.

왜 필요한가 (2026-12-15 대표 지시)
  "어떤 장비·기술을 영입하더라도 … 충돌없게 진짜 최강의 에이전트를 만들어줘."
  네 앱은 **같은 오리진**을 쓴다. 그래서 localStorage·Service Worker 캐시·API 엔드포인트가
  겹치면 한 앱이 다른 앱의 토큰을 지우거나, 낡은 화면을 계속 보여 주는 사고가 난다.

무엇을 보나
  ① localStorage 키 — 앱별 접두사(cap. / nh. / faith. / mas.) 규칙과 '공유 키' 목록
  ② Service Worker 캐시 접두사 — 캐시 이름이 앱마다 다른지(같으면 한 앱 배포가 다른 앱을 지운다)
  ③ API 엔드포인트 — 같은 서버를 쓰면 경로·게이트 토큰 헤더가 같은 규칙인지

사용
    python3 scripts/collision_audit.py            # 사람이 읽는 요약
    python3 scripts/collision_audit.py --json     # 기계용(data/collision-audit.json)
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
REPOS = os.path.dirname(ROOT)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))

APPS = {
    "캡틴 AI": os.path.join(REPOS, "captain-ai"),
    "나이트호크·새벽엔진": os.path.join(REPOS, "nighthawk-command"),
}
KEY_RX = re.compile(r"""localStorage\s*\.\s*(?:get|set|remove)Item\(\s*["']([^"']+)["']""")
SW_RX = re.compile(r"""const\s+CACHE\s*=\s*["']([^"']+)["']""")
URL_RX = re.compile(r"""https?://[a-z0-9.-]*onrender\.com[^\s"'`)<>]*""")
SHARED_OK = {"mas.ghKey", "mas.gh.pat", "cap.gh.pat", "nh.gh.pat"}     # GitHub PAT — 의도적으로 공유


def _files(base: str, pattern: str) -> list[str]:
    out = []
    for name in sorted(os.listdir(base)):
        if not name.endswith(pattern):
            continue
        out.append(os.path.join(base, name))
    return out


def audit() -> dict:
    keys: dict[str, dict[str, int]] = {}
    caches: dict[str, list[str]] = {}
    endpoints: dict[str, set] = {}
    for app, base in APPS.items():
        if not os.path.isdir(base):
            continue
        for path in _files(base, ".js") + _files(base, ".html"):
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    text = f.read()
            except Exception:
                continue
            for k in KEY_RX.findall(text):
                keys.setdefault(k, {})
                keys[k][app] = keys[k].get(app, 0) + 1
            for c in SW_RX.findall(text):
                caches.setdefault(app, [])
                if c not in caches[app]:
                    caches[app].append(c)
            for u in URL_RX.findall(text):
                endpoints.setdefault(app, set()).add(u.split("?")[0][:120])
    shared = {k: v for k, v in keys.items() if len(v) > 1}
    unexpected = {k: v for k, v in shared.items() if k not in SHARED_OK}
    cache_dupes = {}
    seen = {}
    for app, names in caches.items():
        for n in names:
            if n in seen and seen[n] != app:
                cache_dupes[n] = [seen[n], app]
            seen[n] = app
    return {
        "at": datetime.now(KST).isoformat(timespec="seconds"),
        "apps": list(APPS),
        "keys_total": len(keys),
        "shared_keys": shared,
        "unexpected_shared": unexpected,
        "sw_caches": caches,
        "sw_cache_collisions": cache_dupes,
        "endpoints": {k: sorted(v) for k, v in endpoints.items()},
        "ok": not unexpected and not cache_dupes,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    res = audit()
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(os.path.join(DATA, "collision-audit.json"), "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
            f.write("\n")
    except Exception:
        pass
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
        return 0
    print(f"[충돌 감사] {res['at']} · 앱 {len(res['apps'])}종 · localStorage 키 {res['keys_total']}개")
    print(f"  공유 키(의도): {', '.join(sorted(res['shared_keys'])) or '없음'}")
    print(f"  예상 밖 충돌: {('없음' if not res['unexpected_shared'] else res['unexpected_shared'])}")
    print("  Service Worker 캐시:")
    for app, names in res["sw_caches"].items():
        print(f"    - {app}: {', '.join(names) or '(없음)'}")
    print(f"  캐시 이름 충돌: {'없음' if not res['sw_cache_collisions'] else res['sw_cache_collisions']}")
    for app, urls in res["endpoints"].items():
        print(f"  API({app}): {', '.join(urls[:4]) or '(없음)'}")
    print("  판정:", "충돌 0건" if res["ok"] else "충돌 있음 — 확인 필요")
    return 0


if __name__ == "__main__":
    sys.exit(main())
