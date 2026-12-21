#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FreeHub 클라이언트 — 유튜브·릴스·쇼츠·SNS 바이럴 전문 공장의 1순위 AI 호출 통로.

2026-12-21 대표 지시(#56917)
  "라이브 오픈한 독립 무료 AI 허브 FreeHub(https://captain-free-hub.pages.dev)를
   유튜브·릴스·쇼츠·SNS 바이럴 전문 공장으로 편성해 가동하라."

무엇을 하나
  · FreeHub 의 OpenAI 호환 엔드포인트 `POST {FREE_HUB_URL}/v1/chat/completions` 를 부른다.
  · 유튜브·릴스·쇼츠·SNS 는 전부 공개 콘텐츠라 `X-Hub-Privacy: public` 을 보낸다
    (허브가 공개 전용 무키 백업축까지 후보로 올린다).
  · Cloudflare 봇 보호가 python-urllib 기본 UA 를 403(1010) 으로 막으므로
    반드시 `User-Agent: CaptainFreeHubClient/1.0` 을 붙인다.
  · 토큰은 환경변수에서만 읽는다(GitHub Secrets `FREE_HUB_TOKEN` · 로컬 vault 주입 `CAPTAIN_FREE_HUB_TOKEN`).
    토큰은 어떤 출력·오류문에도 쓰지 않는다. 값이 없으면 조용히 `ok:false, error:not_configured`.
  · 호출이 실패하면 호출한 모듈이 기존 무료 키 폴백(예: Gemini 직접 호출·템플릿)으로 내려갈 수 있게
    예외를 던지지 않고 결과 dict 로 돌려준다 → 무중단.

사용
    import free_hub_client as FH
    r = FH.chat("릴스 후킹 문장 3개", system="한국어 숏폼 카피라이터")
    r["text"], r["routed_via"]       # "gemini/gemini-3.5-flash-lite" 등
    j = FH.chat_json("JSON 으로 …", system="…")   # j["ok"], j["data"]

    python3 scripts/free_hub_client.py --status
    python3 scripts/free_hub_client.py --ask "한 줄로 인사"
    python3 scripts/free_hub_client.py --selftest      # 네트워크 0
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

FACTORY_ROLE = "youtube-sns-viral-factory"
# 2026-12-21 #57133 — 에코는 공모전 기획·제작·심사(1등 게이트)의 1순위 엔진이다.
CONTEST_ROLE = "contest-1st-engine"
FACTORY_ROLES = (FACTORY_ROLE, CONTEST_ROLE)
DEFAULT_URL = "https://captain-free-hub.pages.dev"
CLIENT_UA = "CaptainFreeHubClient/1.0"
TOKEN_ENV_NAMES = ("FREE_HUB_TOKEN", "CAPTAIN_FREE_HUB_TOKEN")
URL_ENV_NAMES = ("FREE_HUB_URL", "CAPTAIN_FREE_HUB_URL")
DISABLE_ENV = "FREE_HUB_DISABLED"
DEFAULT_PRIVACY = "public"          # 무인 유튜브·SNS 공개 콘텐츠 → 공개 전용 백업축까지 후보
DEFAULT_TITLE = "nighthawk-youtube-sns-factory"
SITE = "https://wewinjps.github.io/nighthawk-command"


def _env(*names: str) -> str:
    for n in names:
        v = (os.environ.get(n) or "").strip()
        if v:
            return v
    return ""


def config() -> dict:
    """지금 환경의 FreeHub 설정(토큰 값은 넣지 않는다 · 토큰이 있는지만)."""
    token = _env(*TOKEN_ENV_NAMES)
    url = (_env(*URL_ENV_NAMES) or DEFAULT_URL).rstrip("/")
    token_src = next((n for n in TOKEN_ENV_NAMES if (os.environ.get(n) or "").strip()), "")
    return {
        "url": url,
        "host": url.split("://", 1)[-1].split("/", 1)[0],
        "token": token,
        "token_env": token_src,
        "configured": bool(token),
        "disabled": str(os.environ.get(DISABLE_ENV, "0")).strip() == "1",
        "privacy": DEFAULT_PRIVACY,
        "client": CLIENT_UA,
        "role": FACTORY_ROLE,
    }


def enabled() -> bool:
    """FreeHub 를 1순위로 불러도 되는 상태인가(토큰 있음 · 비활성 스위치 아님)."""
    c = config()
    return bool(c["configured"] and not c["disabled"])


def status() -> dict:
    c = config()
    return {
        "ok": True,
        "role": FACTORY_ROLE,
        "roles": list(FACTORY_ROLES),
        "contest_role": CONTEST_ROLE,
        "configured": c["configured"],
        "enabled": enabled(),
        "url": c["url"],
        "host": c["host"],
        "token_env": c["token_env"],
        "disabled": c["disabled"],
        "privacy": c["privacy"],
        "client": c["client"],
        "endpoint": c["url"] + "/v1/chat/completions",
    }


def _scrub(text: str, token: str = "") -> str:
    """오류문에 토큰이 섞여 나오지 않게 지운다."""
    s = str(text or "")
    if token:
        s = s.replace(token, "[redacted]")
    return re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [redacted]", s, flags=re.I)


def build_request(cfg: dict, payload: dict) -> urllib.request.Request:
    """요청 객체 생성 — 헤더 규격을 한 곳에서 고정(UA·프라이버시·인증)."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": CLIENT_UA,
        "X-Hub-Privacy": str(payload.get("_privacy") or DEFAULT_PRIVACY),
        "Authorization": "Bearer " + str(cfg.get("token") or ""),
        "HTTP-Referer": SITE,
        "X-Title": DEFAULT_TITLE,
    }
    body = {k: v for k, v in payload.items() if not str(k).startswith("_")}
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    return urllib.request.Request(cfg["url"] + "/v1/chat/completions", data=data, headers=headers, method="POST")


def _headers_dict(headers) -> dict:
    try:
        return {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    except Exception:                                     # noqa: BLE001
        return {}


def parse_response(status_code: int, headers, raw: str, token: str = "") -> dict:
    """HTTP 응답 → 공통 결과 dict. (네트워크 없이 단위 검사할 수 있게 분리)"""
    hdrs = _headers_dict(headers)
    routed = hdrs.get("x-routed-via", "").strip()
    build = hdrs.get("x-hub-build", "").strip()
    try:
        doc = json.loads(raw or "{}")
    except Exception:                                     # noqa: BLE001
        doc = {}
    out = {"ok": False, "text": "", "routed_via": routed, "provider": "", "model": "",
           "status": int(status_code or 0), "error": "", "build": build, "privacy": "",
           "via": "freehub"}
    if status_code == 200 and isinstance(doc, dict):
        try:
            text = str(((doc.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        except Exception:                                 # noqa: BLE001
            text = ""
        routed = routed or str(doc.get("routed_via") or "").strip()
        out.update({
            "ok": bool(text), "text": text, "routed_via": routed,
            "provider": str(doc.get("provider") or (routed.split("/", 1)[0] if routed else "")),
            "model": str(doc.get("model") or (routed.split("/", 1)[1] if "/" in routed else "")),
            "build": build or str(doc.get("build") or ""),
            "privacy": str(doc.get("privacy") or ""),
            "error": "" if text else "empty_response",
        })
        return out
    err = doc.get("error") if isinstance(doc, dict) else None
    if isinstance(err, dict):
        code = str(err.get("code") or "")
        msg = str(err.get("message") or "")
        out["error"] = _scrub((code + (": " + msg if msg else "")).strip() or f"http_{status_code}", token)[:240]
        if err.get("retry_after") is not None:
            out["retry_after"] = err.get("retry_after")
    else:
        out["error"] = _scrub(f"http_{status_code} {str(raw or '')[:160]}".strip(), token)[:240]
    if hdrs.get("retry-after"):
        out["retry_after"] = hdrs.get("retry-after")
    return out


def chat(prompt: str = "", *, system: str = "", messages: list | None = None,
         model: str = "auto", max_tokens: int = 700, temperature: float = 0.6,
         privacy: str = DEFAULT_PRIVACY, timeout: int = 40) -> dict:
    """FreeHub 채팅 1회 호출 → {ok, text, routed_via, provider, model, status, error, latency_ms}.

    절대 예외를 던지지 않는다 — 실패는 ok:false 로 돌려 호출자의 폴백이 이어지게 한다.
    """
    t0 = time.time()
    cfg = config()
    base = {"ok": False, "text": "", "routed_via": "", "provider": "", "model": "",
            "status": 0, "error": "", "latency_ms": 0, "via": "freehub", "privacy": privacy}
    if cfg["disabled"]:
        return dict(base, error="disabled")
    if not cfg["configured"]:
        return dict(base, error="not_configured")
    msgs = list(messages or [])
    if not msgs:
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.append({"role": "user", "content": str(prompt or "")})
    payload = {"model": model or "auto", "messages": msgs,
               "max_tokens": max(16, min(4096, int(max_tokens or 700))),
               "temperature": float(temperature if temperature is not None else 0.6),
               "stream": False, "_privacy": privacy}
    try:
        req = build_request(cfg, payload)
    except Exception as exc:                              # noqa: BLE001
        return dict(base, error=f"build_error:{type(exc).__name__}", latency_ms=int((time.time() - t0) * 1000))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "ignore")
            res = parse_response(resp.status, resp.headers, raw, cfg["token"])
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read().decode("utf-8", "ignore")
        except Exception:                                 # noqa: BLE001
            raw = ""
        res = parse_response(exc.code, exc.headers, raw, cfg["token"])
    except Exception as exc:                              # noqa: BLE001
        res = dict(base, error=_scrub(f"{type(exc).__name__}: {exc}", cfg["token"])[:240])
    res["latency_ms"] = int((time.time() - t0) * 1000)
    res.setdefault("via", "freehub")
    return res


_JSON_FENCE = re.compile(r"```(?:json|JSON)?\s*([\s\S]*?)```")


def _first_json_object(s: str) -> str | None:
    """문자열에서 중괄호 짝이 맞는 첫 JSON 객체만 잘라 낸다(앞뒤 잡문·객체 2개 섞임 대응)."""
    start = s.find("{")
    if start < 0:
        return None
    depth, in_str, esc = 0, False, False
    for i in range(start, len(s)):
        c = s[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return s[start:i + 1]
    return None


def extract_json(text: str):
    """LLM 응답에서 JSON 객체 하나를 꺼낸다(코드펜스·앞뒤 설명·붙은 쉼표 허용). 실패면 None."""
    s = str(text or "").strip()
    if not s:
        return None
    cands = [s]
    m = _JSON_FENCE.search(s)
    if m:
        cands.append(m.group(1).strip())
    first = _first_json_object(s)
    if first:
        cands.append(first)
    i, j = s.find("{"), s.rfind("}")
    if i >= 0 and j > i:
        cands.append(s[i:j + 1])
    fixed = [re.sub(r",\s*([}\]])", r"\1", c) for c in cands]
    for c in cands + fixed:
        try:
            obj = json.loads(c)
            if isinstance(obj, dict):
                return obj
        except Exception:                                 # noqa: BLE001
            continue
    return None


def chat_json(prompt: str = "", *, system: str = "", messages: list | None = None,
              model: str = "auto", max_tokens: int = 800, temperature: float = 0.5,
              privacy: str = DEFAULT_PRIVACY, timeout: int = 45) -> dict:
    """FreeHub 호출 + JSON 파싱 → {ok, data, text, routed_via, model, error, latency_ms}."""
    r = chat(prompt, system=system, messages=messages, model=model, max_tokens=max_tokens,
             temperature=temperature, privacy=privacy, timeout=timeout)
    out = {"ok": False, "data": {}, "text": r.get("text") or "", "routed_via": r.get("routed_via") or "",
           "provider": r.get("provider") or "", "model": r.get("model") or "",
           "status": r.get("status") or 0, "error": r.get("error") or "",
           "latency_ms": r.get("latency_ms") or 0, "via": "freehub"}
    if not r.get("ok"):
        return out
    obj = extract_json(r.get("text") or "")
    if not isinstance(obj, dict):
        # 가끔 추론형 모델이 JSON 아닌 글을 돌려준다 → 같은 질문을 "JSON만" 강조로 한 번만 다시.
        r2 = chat(str(prompt or "") + "\n\n설명·코드펜스 없이 JSON 객체 하나만 출력해라.",
                  system=system + "\n반드시 유효한 JSON 객체 하나만 출력한다.",
                  messages=(messages if messages else None), model=model, max_tokens=max_tokens,
                  temperature=min(float(temperature or 0.5), 0.3), privacy=privacy, timeout=timeout)
        if r2.get("ok"):
            obj = extract_json(r2.get("text") or "")
            r = r2
            out.update({"text": r.get("text") or "", "routed_via": r.get("routed_via") or "",
                        "provider": r.get("provider") or "", "model": r.get("model") or "",
                        "status": r.get("status") or 0, "latency_ms": r.get("latency_ms") or 0})
    if not isinstance(obj, dict):
        out["error"] = "json_parse_failed"
        return out
    out["ok"] = True
    out["data"] = obj
    return out


def ask(prompt: str, system: str = "", **kw) -> str:
    """텍스트만 필요할 때 — 실패하면 빈 문자열(호출자 폴백)."""
    return str(chat(prompt, system=system, **kw).get("text") or "")


def _get_json(path: str, *, timeout: int = 15) -> dict:
    """GET {url}{path} — 인증·UA 규격 동일(bot 보호 우회) · 실패해도 예외 없음."""
    cfg = config()
    if not cfg["configured"]:
        return {"ok": False, "error": "not_configured"}
    try:
        req = urllib.request.Request(cfg["url"] + path, method="GET", headers={
            "Accept": "application/json", "User-Agent": CLIENT_UA,
            "Authorization": "Bearer " + cfg["token"], "X-Hub-Privacy": DEFAULT_PRIVACY,
            "HTTP-Referer": SITE, "X-Title": DEFAULT_TITLE,
        })
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "ignore")
        doc = json.loads(raw or "{}")
        return doc if isinstance(doc, dict) else {"ok": False, "error": "bad_json"}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": f"http_{exc.code}"}
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "error": _scrub(f"{type(exc).__name__}: {exc}", cfg["token"])[:160]}


def models(timeout: int = 15) -> dict:
    """GET /v1/models — 허용 모델 목록(id·provider·tier·privacy)."""
    doc = _get_json("/v1/models", timeout=timeout)
    data = doc.get("data") if isinstance(doc, dict) else None
    if isinstance(data, list):
        return {"ok": True, "models": data, "build": str(doc.get("build") or ""), "error": ""}
    return {"ok": False, "models": [], "build": "", "error": str((doc or {}).get("error") or "models_failed")[:160]}


def health(timeout: int = 10) -> dict:
    """GET /healthz (인증 불필요) — 생존·build·요청 통계."""
    cfg = config()
    try:
        req = urllib.request.Request(cfg["url"] + "/healthz", method="GET", headers={
            "Accept": "application/json", "User-Agent": CLIENT_UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            doc = json.loads(resp.read().decode("utf-8", "ignore") or "{}")
        return doc if isinstance(doc, dict) else {"ok": False, "error": "bad_json"}
    except Exception as exc:                              # noqa: BLE001
        return {"ok": False, "error": _scrub(f"{type(exc).__name__}: {exc}", cfg["token"])[:160]}


def routed_label(res: dict) -> str:
    """결과 dict 에서 기록용 모델 라벨 — 'freehub:제공사/모델' 또는 ''."""
    rv = str((res or {}).get("routed_via") or "").strip()
    return ("freehub:" + rv) if rv else ("freehub:" + str((res or {}).get("model") or "")) if (res or {}).get("ok") else ""


# ─────────────────────────────────────────────────────────────────────────────
# 자체 점검(네트워크 0) · CLI
# ─────────────────────────────────────────────────────────────────────────────
def selftest() -> int:
    checks: dict[str, bool] = {}
    # 1) JSON 추출
    checks["json_plain"] = extract_json('{"a": 1}') == {"a": 1}
    checks["json_fenced"] = extract_json('설명\n```json\n{"hook": "테스트"}\n```\n끝') == {"hook": "테스트"}
    checks["json_inline"] = extract_json('앞말 {"rules": ["r1"]} 뒤말') == {"rules": ["r1"]}
    checks["json_bad"] = extract_json("JSON 아님") is None
    # 2) 응답 파싱 — 200 · X-Routed-Via
    r200 = parse_response(200, {"X-Routed-Via": "gemini/gemini-3.5-flash-lite",
                                "X-Hub-Build": "freehub-test"},
                          json.dumps({"choices": [{"message": {"content": "안녕하세요"}}],
                                      "provider": "gemini", "model": "gemini-3.5-flash-lite"}))
    checks["parse_200"] = r200["ok"] and r200["text"] == "안녕하세요" \
        and r200["routed_via"] == "gemini/gemini-3.5-flash-lite" and r200["via"] == "freehub"
    r429 = parse_response(429, {"Retry-After": "30"},
                          json.dumps({"error": {"code": "daily_cap", "message": "상한", "retry_after": 30}}),
                          token="tok-secret")
    checks["parse_429"] = (not r429["ok"]) and "daily_cap" in r429["error"] and "tok-secret" not in json.dumps(r429)
    r401 = parse_response(401, {}, json.dumps({"error": {"code": "unauthorized", "message": "Bearer tok-secret"}}),
                          token="tok-secret")
    checks["scrub_token"] = "tok-secret" not in json.dumps(r401) and "unauthorized" in r401["error"]
    # 3) 요청 헤더 규격 — UA · X-Hub-Privacy: public · Bearer
    cfg = {"url": "https://hub.test", "token": "tok-secret"}
    req = build_request(cfg, {"model": "auto", "messages": [], "_privacy": "public"})
    hd = {k.lower(): v for k, v in req.header_items()}
    checks["ua"] = hd.get("user-agent") == CLIENT_UA and "python-urllib" not in hd.get("user-agent", "").lower()
    checks["privacy_public"] = hd.get("x-hub-privacy") == "public"
    checks["auth_bearer"] = hd.get("authorization") == "Bearer tok-secret"
    checks["url_endpoint"] = req.full_url == "https://hub.test/v1/chat/completions"
    body = json.loads(req.data.decode("utf-8"))
    checks["body_openai"] = body.get("model") == "auto" and "messages" in body and "_privacy" not in body
    # 4) 토큰 없음 → 네트워크 0 · not_configured (환경을 잠시 비운다)
    saved = {n: os.environ.get(n) for n in TOKEN_ENV_NAMES + (DISABLE_ENV,)}
    try:
        for n in TOKEN_ENV_NAMES:
            os.environ.pop(n, None)
        c0 = chat("안녕")
        checks["missing_token_offline"] = (not c0["ok"]) and c0["error"] == "not_configured" and c0["status"] == 0
        os.environ[DISABLE_ENV] = "1"
        os.environ[TOKEN_ENV_NAMES[0]] = "tok-secret"
        c1 = chat("안녕")
        checks["disabled_offline"] = (not c1["ok"]) and c1["error"] == "disabled"
        c2 = config()
        checks["config_no_token_value"] = "tok-secret" not in json.dumps(status())
    finally:
        for n, v in saved.items():
            if v is None:
                os.environ.pop(n, None)
            else:
                os.environ[n] = v
    # 5) 라벨 · 공모전 1순위 역할 상수
    checks["label"] = routed_label(r200) == "freehub:gemini/gemini-3.5-flash-lite" and routed_label({"ok": False}) == ""
    checks["contest_role"] = CONTEST_ROLE == "contest-1st-engine" and CONTEST_ROLE in status()["roles"]
    ok = all(checks.values())
    print(json.dumps({"ok": ok, "role": FACTORY_ROLE, "checks": checks}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="FreeHub 클라이언트 — 유튜브·SNS 바이럴 공장 1순위 AI 통로")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--ask", default="")
    ap.add_argument("--system", default="한국어로 짧고 구체적으로 답한다.")
    ap.add_argument("--model", default="auto")
    ap.add_argument("--max-tokens", type=int, default=400)
    ap.add_argument("--json", action="store_true", help="JSON 응답으로 요청(chat_json)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.status:
        print(json.dumps(status(), ensure_ascii=False, indent=1))
        return 0
    if a.ask:
        if a.json:
            r = chat_json(a.ask, system=a.system, model=a.model, max_tokens=a.max_tokens)
        else:
            r = chat(a.ask, system=a.system, model=a.model, max_tokens=a.max_tokens)
        r = dict(r)
        r.pop("token", None)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if r.get("ok") else 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
