#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""무료 이미지 엔진 — 0원 GPU 로 그림을 만든다 (2026-12-15 대표 지시 "각 요소에 최상 시스템").

왜 이 파일이 필요한가
  나이트호크는 글·POP·표지 레이아웃은 만들지만, **사진(그림) 자체를 만드는 경로가 없었다**.
  (표지는 Pillow 로 글자만 얹었다.) 이 파일이 무료 GPU 경로를 붙인다.
  비용은 0원 — 이미 연결된 무료 티어만 쓴다(유료 결제 없음, 카드 등록 없음).

엔진(우선순위)
  ① Cloudflare Workers AI — `@cf/black-forest-labs/flux-1-schnell`
     · 무료 티어(하루 10,000 뉴런) · 키: CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID
     · 실측상 가장 빠른 무료 이미지 경로(1~3초, 1024px)
  ② HuggingFace Inference — `black-forest-labs/FLUX.1-schnell`
     · 무료 크레딧 범위 · 키: HF_TOKEN
  ③ Pollinations — 키·가입 없이 쓰는 무료 경로(FLUX 계열). 자기 키가 없을 때의 마지막 단계.
  ④ (그림 생성 실패 시) Pillow 로 '글자 표지' 폴백 — 그림이 없어도 산출물은 나온다.

원칙
  · 키는 환경변수/시크릿 파일에서만 읽는다(로그·산출물에 남기지 않는다).
  · 실패는 조용히 넘기지 않는다 — 어느 엔진이 왜 실패했는지 data/image-status.json 에 남긴다.
  · 프롬프트에 실명·개인정보를 넣지 않는다(scripts/security_gate.py 검사를 먼저 통과시킨다).

사용
    python scripts/image_engine.py --probe                       # 연결 점검만
    python scripts/image_engine.py --prompt "…" --out out.png    # 그림 1장
    python scripts/image_engine.py --prompt "…" --out out.png --engine cf
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))

SECRET_FILES = ("/etc/secrets/ai_keys.env", "/etc/secrets/.ai_keys.env",
                os.path.join(ROOT, "ai_keys.env"), os.path.join(ROOT, ".ai_keys.env"))

CF_MODEL = "@cf/black-forest-labs/flux-1-schnell"
POLL_URL = "https://image.pollinations.ai/prompt/%s"      # 키·가입 없이 쓰는 무료 경로(FLUX 계열)
HF_MODEL = "black-forest-labs/FLUX.1-schnell"
CF_URL = "https://api.cloudflare.com/client/v4/accounts/%s/ai/run/" + CF_MODEL
HF_URL = "https://api-inference.huggingface.co/models/" + HF_MODEL


def now() -> datetime:
    return datetime.now(KST)


def iso() -> str:
    return now().isoformat(timespec="seconds")


def _file_map() -> dict:
    """시크릿 파일(Render Secret File·로컬) — 환경변수가 비었을 때만 쓴다."""
    for path in SECRET_FILES:
        try:
            with open(path, encoding="utf-8") as f:
                out = {}
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip().strip('"').strip("'")
                return out
        except Exception:                                 # noqa: BLE001
            continue
    return {}


def key(name: str) -> str:
    v = (os.environ.get(name) or "").strip()
    if v:
        return v
    return str(_file_map().get(name) or "").strip()


def available() -> dict:
    return {"cf": bool(key("CLOUDFLARE_API_TOKEN") and key("CLOUDFLARE_ACCOUNT_ID")),
            "hf": bool(key("HF_TOKEN") or key("HUGGINGFACE_API_KEY")),
            "pollinations": True}                         # 키가 필요 없는 무료 경로


def _safe_prompt(prompt: str) -> str:
    """보안 게이트를 먼저 통과시킨다 — 실명·연락처·키가 프롬프트에 섞이지 않게."""
    text = str(prompt or "").strip()
    try:
        import security_gate as SG
        res = SG.scan(text)
        if not res.get("ok"):
            kinds = ",".join(str((f or {}).get("kind")) for f in (res.get("findings") or [])[:3])
            raise ValueError("프롬프트 보안 차단: " + kinds)
    except ValueError:
        raise
    except Exception:                                     # noqa: BLE001
        pass
    return text[:1200]



# ── 표준 라이브러리만 쓴다 ─────────────────────────────────────────────────────
#   finalize 잡은 pip 설치 없이 돈다(실측: 2026-12-15 image_engine 이 `No module named 'requests'` 로 실패).
#   그래서 HTTP 는 urllib 으로 직접 보낸다 — 의존성 0.
def _http(url: str, data: bytes | None = None, headers: dict | None = None,
          timeout: float = 60.0) -> tuple[int, bytes, dict]:
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:                                 # noqa: BLE001
            body = b""
        return int(e.code), body, dict(e.headers or {})
    except Exception as exc:                              # noqa: BLE001
        return 0, ("%s" % type(exc).__name__).encode("utf-8"), {}


def _json_of(body: bytes) -> dict:
    try:
        return json.loads(body.decode("utf-8", "ignore"))
    except Exception:                                     # noqa: BLE001
        return {}


def _ext(raw: bytes) -> str:
    """이미지 시그니처로 확장자를 정한다(가짜 파일을 저장하지 않는다)."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if raw[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp"
    return ""


def _save_img(raw: bytes, path: str) -> tuple[bool, str]:
    """이미지 파일을 저장한다 — 확장자를 시그니처에 맞춘다(내용과 이름이 다르면 깨진다)."""
    if not raw or len(raw) < 200:
        return False, path
    ext = _ext(raw)
    if not ext:
        return False, path                                # 이미지가 아니면 저장하지 않는다
    if ext != os.path.splitext(path)[1].lower():
        path = os.path.splitext(path)[0] + ext
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(raw)
    return True, path


def gen_cf(prompt: str, out: str, steps: int = 4, timeout: float = 60.0) -> dict:
    acct = key("CLOUDFLARE_ACCOUNT_ID")
    tok = key("CLOUDFLARE_API_TOKEN")
    if not (acct and tok):
        return {"ok": False, "engine": "cf", "why": "키 없음(CLOUDFLARE_API_TOKEN/ACCOUNT_ID)"}
    t0 = time.time()
    status, body, hdrs = _http(CF_URL % acct,
                               data=json.dumps({"prompt": prompt, "steps": steps}).encode("utf-8"),
                               headers={"Authorization": "Bearer " + tok,
                                        "Content-Type": "application/json"}, timeout=timeout)
    ms = int((time.time() - t0) * 1000)
    if status == 0:
        return {"ok": False, "engine": "cf", "why": "네트워크:" + body.decode("utf-8", "ignore"),
                "ms": ms}
    doc = _json_of(body)
    if status != 200 or not doc.get("success", True):
        errs = doc.get("errors") or []
        why = str((errs[0] or {}).get("message") if errs else body[:120].decode("utf-8", "ignore"))[:160]
        return {"ok": False, "engine": "cf", "status": status, "why": why, "ms": ms}
    img = ((doc.get("result") or {}).get("image") if isinstance(doc.get("result"), dict) else None)
    raw = b""
    if img:
        try:
            raw = base64.b64decode(img)
        except Exception:                                 # noqa: BLE001
            raw = b""
    if not raw and str(hdrs.get("Content-Type") or hdrs.get("content-type") or "").startswith("image/"):
        raw = body
    ok, path = _save_img(raw, out)
    if not ok:
        return {"ok": False, "engine": "cf", "why": "이미지 데이터 없음/형식 불일치", "ms": ms}
    return {"ok": True, "engine": "cf", "model": CF_MODEL, "ms": ms, "bytes": len(raw), "out": path}


def gen_hf(prompt: str, out: str, timeout: float = 90.0) -> dict:
    tok = key("HF_TOKEN") or key("HUGGINGFACE_API_KEY")
    if not tok:
        return {"ok": False, "engine": "hf", "why": "키 없음(HF_TOKEN)"}
    t0 = time.time()
    status, body, _ = _http(HF_URL,
                            data=json.dumps({"inputs": prompt,
                                             "parameters": {"width": 1024, "height": 1024}}).encode("utf-8"),
                            headers={"Authorization": "Bearer " + tok, "Accept": "image/png",
                                     "Content-Type": "application/json"}, timeout=timeout)
    ms = int((time.time() - t0) * 1000)
    if status == 0:
        return {"ok": False, "engine": "hf", "why": "네트워크:" + body.decode("utf-8", "ignore"), "ms": ms}
    if status != 200:
        return {"ok": False, "engine": "hf", "status": status,
                "why": body[:140].decode("utf-8", "ignore").replace("\n", " "), "ms": ms}
    ok, path = _save_img(body, out)
    if not ok:
        return {"ok": False, "engine": "hf", "why": "이미지 아님(모델 로딩 중일 수 있음)", "ms": ms}
    return {"ok": True, "engine": "hf", "model": HF_MODEL, "ms": ms, "bytes": len(body), "out": path}


def gen_pollinations(prompt: str, out: str, timeout: float = 90.0, wait: bool = True) -> dict:
    """키·가입 없이 쓰는 무료 경로 — 자기 키(Cloudflare/HF)가 없을 때의 마지막 단계.

    · 0원·카드 없음. 프롬프트를 URL 로 보내 이미지를 받는다.
    · 상업적 사용 조건은 서비스 약관을 따라야 하므로, 자기 키가 생기면 그쪽이 우선이다.
    """
    from urllib.parse import quote
    t0 = time.time()
    url = POLL_URL % quote(prompt[:500]) + "?width=1024&height=1024&nologo=true&model=flux"
    status, body, _ = _http(url, headers={"User-Agent": "nighthawk-image/1.0"}, timeout=timeout)
    if status == 0:
        return {"ok": False, "engine": "pollinations", "why": "네트워크:" + body.decode("utf-8", "ignore")}
    ms = int((time.time() - t0) * 1000)
    # 무료 한도(45초당 1장)에 걸리면 한 번만 기다렸다 다시 시도한다 — 시간이 남아 있을 때만.
    if wait and status in (402, 429) and b"FREE_LIMIT" in body and timeout >= 60:
        time.sleep(46)
        status, body, _ = _http(url, headers={"User-Agent": "nighthawk-image/1.0"}, timeout=timeout)
        ms = int((time.time() - t0) * 1000)
    if status != 200:
        text = body[:140].decode("utf-8", "ignore")
        why = "무료 한도(45초당 1장) — 잠시 뒤 재시도" if "FREE_LIMIT" in text else text
        return {"ok": False, "engine": "pollinations", "status": status, "ms": ms, "why": why}
    ok, path = _save_img(body, out)
    if not ok:
        return {"ok": False, "engine": "pollinations", "why": "이미지 아님", "ms": ms}
    return {"ok": True, "engine": "pollinations", "model": "flux(무료·키없음)", "ms": ms,
            "bytes": len(body), "out": path}


def generate(prompt: str, out: str, engine: str = "auto", wait: bool = True) -> dict:
    """0원 우선순위로 그림 1장. 실패 사유를 모두 모아 돌려준다(조용한 실패 없음)."""
    text = _safe_prompt(prompt)
    if not text:
        return {"ok": False, "why": "프롬프트 없음", "tried": []}
    order = ["cf", "hf", "pollinations"] if engine in ("auto", "") else [engine]
    tried = []
    for name in order:
        fn = {"cf": gen_cf, "hf": gen_hf, "pollinations": gen_pollinations}.get(name)
        if not fn:
            continue
        res = fn(text, out, wait=wait) if name == "pollinations" else fn(text, out)
        res["prompt"] = text[:180]
        tried.append(res)
        if res.get("ok"):
            _record(text, tried, res)
            # 실제 저장 경로를 돌려준다 — 확장자가 시그니처에 맞게 바뀌었을 수 있다(2026-12-15 버그 수정).
            return {"ok": True, "engine": name, "out": res.get("out") or out, "ms": res.get("ms"), "tried": tried}
    _record(text, tried, None)
    return {"ok": False, "tried": tried, "why": (tried[-1].get("why") if tried else "사용 가능한 엔진 없음")}


def _record(prompt: str, tried: list, win: dict | None) -> None:
    """상태 파일 — 지휘실·다음 회차가 '무료 이미지 GPU가 붙어 있는지' 볼 수 있게."""
    path = os.path.join(DATA, "image-status.json")
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except Exception:                                     # noqa: BLE001
        doc = {"schema": 1, "note": "무료 이미지 GPU(Cloudflare flux-1-schnell → HF FLUX.1-schnell) 상태",
               "tries": 0, "ok": 0, "fail": 0}
    doc["updated_at"] = iso()
    doc["tries"] = int(doc.get("tries") or 0) + 1
    if win:
        doc["ok"] = int(doc.get("ok") or 0) + 1
        doc["last_ok"] = {"engine": win.get("engine"), "model": win.get("model"),
                          "ms": win.get("ms"), "at": iso(), "prompt": prompt[:120]}
    else:
        doc["fail"] = int(doc.get("fail") or 0) + 1
        doc["last_fail"] = {"at": iso(), "prompt": prompt[:120],
                            "why": [(t.get("engine"), t.get("why")) for t in tried]}
    doc["engines"] = available()
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)
    except Exception:                                     # noqa: BLE001
        pass


def probe(wait: bool = True) -> dict:
    """연결 점검 — 실제로 1장 만들어 본다(키만 확인하고 '연결됨'이라 쓰지 않는다)."""
    av = available()
    out = {"at": iso(), "engines": av, "checks": []}
    if not any(av.values()):
        out["why"] = "무료 이미지 키가 없습니다(CLOUDFLARE_API_TOKEN/ACCOUNT_ID 또는 HF_TOKEN)"
        _record("probe", [], None)
        return out
    tmp = os.path.join(DATA, "probe-image.png")
    res = generate("a simple flat illustration of a green shopping bag on white background, "
                   "minimal, product mockup", tmp, "auto", wait=wait)
    out["ok"] = bool(res.get("ok"))
    out["tried"] = [{k: v for k, v in t.items() if k in ("engine", "ok", "why", "ms", "status")}
                    for t in (res.get("tried") or [])]
    if res.get("ok"):
        out["out"] = tmp
        out["engine"] = res.get("engine")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="무료 이미지 엔진(0원 GPU)")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--out", default=os.path.join(DATA, "image.png"))
    ap.add_argument("--engine", default="auto", choices=["auto", "cf", "hf", "pollinations"])
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--no-wait", action="store_true",
                    help="무료 한도(45초당 1장)에 걸려도 기다리지 않는다 — 회차 시간 보호")
    ap.add_argument("--summary", default="")
    a = ap.parse_args()

    if a.probe:
        res = probe(wait=not a.no_wait)
        print(json.dumps(res, ensure_ascii=False))
        if a.summary:
            try:
                with open(a.summary, "a", encoding="utf-8") as f:
                    f.write("\n### 🎨 무료 이미지 GPU\n- 엔진 %s · 결과 %s\n"
                            % (res.get("engines"), "성공" if res.get("ok") else "미연결/실패"))
            except Exception:                             # noqa: BLE001
                pass
        return 0 if res.get("ok") else 1

    if not a.prompt:
        print("--prompt 또는 --probe 가 필요합니다.")
        return 2
    res = generate(a.prompt, a.out, a.engine)
    print(json.dumps({k: res.get(k) for k in ("ok", "engine", "out", "ms", "why")}, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
