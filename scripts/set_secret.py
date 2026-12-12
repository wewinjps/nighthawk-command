#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub Actions Secrets 등록 도우미 (값은 절대 출력하지 않는다).

왜 필요한가
  이 저장소를 관리하는 GitHub 연결(App)에는 Secrets 권한이 없어 `gh secret set` 이 403 이다.
  최소 권한 fine-grained PAT(Secrets:write·Actions:write·Workflows:write)를 한 번 만들어
  두고, 이 스크립트로 Secrets 를 넣는다. 값은 환경변수에서만 읽고 화면·파일에 쓰지 않는다.

사용
  NIGHTHAWK_CI_PAT=<PAT> python3 scripts/set_secret.py GROQ_API_KEY
  NIGHTHAWK_CI_PAT=<PAT> python3 scripts/set_secret.py --repo wewinjps/nighthawk-command DEVTO_API_KEY

  값은 같은 이름의 환경변수에서 읽는다(`GROQ_API_KEY`). 비어 있으면 아무 것도 하지 않고 1 로 끝난다.
  결과는 이름·상태만 출력한다(값 0건).
"""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.request

REPO_DEFAULT = "wewinjps/nighthawk-command"
API = "https://api.github.com"


def _pat() -> str:
    for n in ("NIGHTHAWK_CI_PAT", "GITHUB_CI_PAT", "GH_CI_PAT"):
        v = (os.environ.get(n) or "").strip()
        if v:
            return v
    return ""


def _req(url: str, token: str, *, method="GET", body=None):
    data = None
    headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore")[:300]
    except Exception as exc:                                 # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}"


def put_secret(repo: str, name: str, value: str) -> tuple[bool, str]:
    token = _pat()
    if not token:
        return False, "PAT 없음(NIGHTHAWK_CI_PAT)"
    st, raw = _req(f"{API}/repos/{repo}/actions/secrets/public-key", token)
    if st != 200:
        return False, f"public-key HTTP {st} {raw[:120]}"
    pk = json.loads(raw)
    try:
        from nacl import encoding, public
    except Exception:                                        # noqa: BLE001
        return False, "PyNaCl 없음(pip install pynacl)"
    pub = public.PublicKey(pk["key"].encode("utf-8"), encoding.Base64Encoder())
    sealed = public.SealedBox(pub).encrypt(value.encode("utf-8"))
    enc = base64.b64encode(sealed).decode("utf-8")
    st, raw = _req(f"{API}/repos/{repo}/actions/secrets/{name}", token, method="PUT",
                   body={"encrypted_value": enc, "key_id": pk["key_id"]})
    if st in (201, 204):
        return True, "등록 완료"
    return False, f"PUT HTTP {st} {raw[:160]}"


def main() -> int:
    args = [a for a in sys.argv[1:]]
    repo = REPO_DEFAULT
    if "--repo" in args:
        i = args.index("--repo")
        repo = args[i + 1]
        del args[i:i + 2]
    if not args:
        print("사용: python3 scripts/set_secret.py [--repo owner/name] NAME [NAME2 ...]")
        return 2
    rc = 0
    for name in args:
        val = (os.environ.get(name) or "").strip()
        if not val:
            print(f"  [skip] {name}: 환경변수 비어 있음")
            rc = 1
            continue
        ok, msg = put_secret(repo, name, val)
        print(f"  [{'O' if ok else 'X'}] {name}: {msg}  (값 {len(val)}자, 출력 안 함)")
        if not ok:
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
