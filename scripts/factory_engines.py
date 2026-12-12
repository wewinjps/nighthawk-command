#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공장 엔진 — AI 생성 엔진(무료·무키 백업) + 무인 라이브 발행 엔진(SEO·피드) + 엔진 상태판.

2026-12-12 대표 지시(#31888 · #31899 · #31910)
  "추가 서버/엔진 더 많이 넣어서 공장 잘 돌아가게 설비해 봐"
  "하는 김에 엔진을 좀 많이 늘려라"
  "기존 피클·캡틴·나이트 호환해서 무료 엔진 더더더 계속 넣어서 업댓하고 속전속결"

무엇을 담았나
  ① AI 생성 엔진 — 무료 티어만, 미국·유럽·글로벌 모델만(중국계 0건).
     속도 순서로 시도하고, 429·지연·5xx·빈약한 출력이면 **기다리지 않고 즉시 다음 엔진**으로 넘어간다.
     출력 품질 게이트(길이·반복·상투어)를 통과하지 못하면 그 결과는 버린다(허접한 결과물 발행 0건).
  ② 발행 엔진 — SEO 상품 비교·가이드 HTML, 웹툴(라이브 발행기가 생성), RSS·Atom·JSON Feed, sitemap.
     로그인 없이 즉시 외부 노출. 외부 API(Blogger·YouTube·Dev.to·Hashnode·Cloudflare)는
     `scripts/publish_adapters.py` 가 키 1회 연결로 무인 발행.
  ③ 엔진 상태판 — data/engines-status.json → 대시보드 「🏭 공장 엔진 현황」.
     캡틴 AI와 같은 규격(data/engines.json)을 공유해 두 저장소가 같은 목록·우선순위를 쓴다.

원칙
  · 0원: 유료 API·유료 호스팅·결제 0건. 키는 환경변수(Secrets)에만, 저장소에 평문 0건.
  · 법적 무결점: 자체 작성 문안, 대가성 고지(한/영), 실명·연락처 0건, 외부 링크 rel="sponsored noopener noreferrer".
  · 보안: 모든 외부 문자열은 HTML 이스케이프. 사용자 입력은 화이트리스트 정규식.

사용
    python3 scripts/factory_engines.py --status          # 엔진 상태 출력 + JSON 갱신
    python3 scripts/factory_engines.py --ask "질문"       # 무료 AI 엔진 폴백 호출 시험
    python3 scripts/factory_engines.py --build           # SEO 페이지·피드 즉시 생성(로컬 시험)
"""
from __future__ import annotations

import argparse
import html as H
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
SITE = "https://wewinjps.github.io/nighthawk-command"
DATA = os.path.join(ROOT, "data")
REGISTRY_FILE = os.path.join(DATA, "engines.json")
STATS_FILE = os.path.join(DATA, "engine-stats.json")
LOG_FILE = os.path.join(DATA, "engine-log.json")
STATUS_FILE = os.path.join(DATA, "engines-status.json")
SEO_DIR = os.path.join(ROOT, "deals")

DISCLOSURE_KO = ("쿠팡 파트너스·아마존 어소시에이트 활동의 일환으로 일정액의 수수료를 제공받을 수 있습니다. "
                 "가격·재고는 각 사이트 화면이 우선입니다.")
DISCLOSURE_EN = ("As an affiliate, we may earn a commission from qualifying purchases at no extra cost to you. "
                 "Prices and availability are shown on the retailer's page.")
RIGHTS = "이 페이지의 글·표·이미지는 100% 자체 제작이며 저작권·재산권은 창작자에게 귀속됩니다. 무단 전재·재배포 금지."


def now_kst() -> datetime:
    return datetime.now(KST)


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def _save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def _env(*names: str) -> str:
    for n in names:
        v = (os.environ.get(n) or "").strip()
        if v:
            return v
    return ""


def _esc(s) -> str:
    return H.escape(str(s if s is not None else ""), quote=True)


# ════════════════════════════════════════════════════════════════════════════
# ① AI 생성 엔진 — 무료 티어 · 미국/유럽/글로벌 모델만 (중국계 0건)
#    tier: 1=초고속(작은 모델) 2=고성능(품질 게이트 미달 시 승격) 3=백업
# ════════════════════════════════════════════════════════════════════════════
# 2026-12-12 실측 갱신 — 키 3종을 실제로 쏴 보고 **지금 응답하는 모델만** 남겼다.
#   (사라진 모델: groq llama-3.3/3.1, gemini-2.5-flash·2.0-flash → 404·미제공)
#   실측: gpt-oss-20b 417ms · gpt-oss-120b 574ms · gemini-3.1-flash-lite 562ms · gemma-4-31b 1.2s
AI_ENGINES: list[dict] = [
    # Groq — 미국 · LPU 로 가장 빠름(2026-12 현재 gpt-oss 계열만 제공)
    {"key": "groq-gptoss-20b", "label": "Groq · GPT-OSS 20B (초고속)", "provider": "Groq", "region": "미국",
     "model": "openai/gpt-oss-20b", "tier": 1, "env": ["GROQ_API_KEY"],
     "endpoint": "https://api.groq.com/openai/v1/chat/completions", "style": "openai"},
    {"key": "groq-gptoss-120b", "label": "Groq · GPT-OSS 120B", "provider": "Groq", "region": "미국",
     "model": "openai/gpt-oss-120b", "tier": 2, "env": ["GROQ_API_KEY"],
     "endpoint": "https://api.groq.com/openai/v1/chat/completions", "style": "openai"},
    # Google Gemini — 미국 · 무료 티어
    {"key": "gemini-31-flash-lite", "label": "Gemini 3.1 Flash Lite", "provider": "Google", "region": "미국",
     "model": "gemini-3.1-flash-lite", "tier": 1, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini"},
    {"key": "gemini-35-flash-lite", "label": "Gemini 3.5 Flash Lite", "provider": "Google", "region": "미국",
     "model": "gemini-3.5-flash-lite", "tier": 2, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini"},
    {"key": "gemini-36-flash", "label": "Gemini 3.6 Flash (백업)", "provider": "Google", "region": "미국",
     "model": "gemini-3.6-flash", "tier": 3, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini"},
    # OpenRouter — 무료 모델(미국·유럽 계열만 · 2026-12 실측 생존분)
    {"key": "openrouter-gemma4-31b", "label": "OpenRouter · Gemma 4 31B (free)", "provider": "OpenRouter", "region": "미국",
     "model": "google/gemma-4-31b-it:free", "tier": 1, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai"},
    {"key": "openrouter-nemotron35-vl", "label": "OpenRouter · Nemotron 3.5 Super VL (free)", "provider": "OpenRouter", "region": "미국",
     "model": "nvidia/nemotron-3.5-super-vl:free", "tier": 2, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai"},
    {"key": "openrouter-auto-free", "label": "OpenRouter · Auto Free 라우터", "provider": "OpenRouter", "region": "글로벌",
     "model": "openrouter/free", "tier": 2, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai"},
    {"key": "openrouter-lfm3", "label": "OpenRouter · Liquid LFM 3 1.7B (free)", "provider": "OpenRouter", "region": "미국",
     "model": "liquid/lfm-3-1.7b:free", "tier": 3, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai"},
    # Mistral — 프랑스 · 무료 티어
    {"key": "mistral-small", "label": "Mistral Small (La Plateforme)", "provider": "Mistral", "region": "유럽",
     "model": "mistral-small-latest", "tier": 1, "env": ["MISTRAL_API_KEY"],
     "endpoint": "https://api.mistral.ai/v1/chat/completions", "style": "openai"},
    # Cohere — 캐나다/미국 · 무료 체험 키
    {"key": "cohere-command-r", "label": "Cohere Command R", "provider": "Cohere", "region": "북미",
     "model": "command-r-08-2024", "tier": 2, "env": ["COHERE_API_KEY"],
     "endpoint": "https://api.cohere.com/v2/chat", "style": "cohere"},
    # HuggingFace Inference — 미국·유럽 오픈 모델
    {"key": "hf-mistral-7b", "label": "HuggingFace · Mistral 7B Instruct", "provider": "HuggingFace", "region": "미국/유럽",
     "model": "mistralai/Mistral-7B-Instruct-v0.3", "tier": 3, "env": ["HF_TOKEN", "HUGGINGFACE_API_KEY"],
     "endpoint": "https://api-inference.huggingface.co/models/{model}", "style": "hf"},
    # Cloudflare Workers AI — 무료 할당량
    {"key": "cf-llama31-8b", "label": "Cloudflare Workers AI · Llama 3.1 8B", "provider": "Cloudflare", "region": "미국",
     "model": "@cf/meta/llama-3.1-8b-instruct", "tier": 1,
     "env": ["CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"],
     "endpoint": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}", "style": "cf"},
    # Pollinations — 독일 · 키 없이 쓰는 무료 텍스트 엔드포인트(백업 전용)
    {"key": "pollinations-openai", "label": "Pollinations · OpenAI 호환(무키)", "provider": "Pollinations", "region": "유럽",
     "model": "openai-fast", "tier": 3, "env": [],
     "endpoint": "https://text.pollinations.ai/openai", "style": "openai_nokey"},
]

# 중국계(DeepSeek·Qwen·GLM·MiniMax·Moonshot·Yi·Baichuan 등)는 어떤 경우에도 쓰지 않는다.
BLOCKED_HINTS = ("deepseek", "qwen", "glm", "zhipu", "minimax", "moonshot", "kimi", "baichuan", "yi-", "ernie", "hunyuan")

BANNED_OUTPUT = ("as an ai language model", "저는 ai 언어 모델", "저는 인공지능 비서입니다",
                 "i cannot assist", "도와드릴 수 없습니다", "이미 알려진 대로")


def _stats() -> dict:
    st = _load(STATS_FILE, {})
    return st if isinstance(st, dict) else {}


def _record(key: str, ok: bool, ms: int, err: str = "", quality: str = "") -> None:
    st = _stats()
    row = st.get(key) if isinstance(st.get(key), dict) else {"ok": 0, "fail": 0, "avg_ms": 0}
    n_ok, n_fail = int(row.get("ok", 0)), int(row.get("fail", 0))
    if ok:
        row["ok"] = n_ok + 1
        row["avg_ms"] = int((float(row.get("avg_ms", ms)) * n_ok + ms) / (n_ok + 1))
    else:
        row["fail"] = n_fail + 1
        row["last_error"] = str(err)[:160]
    row["last_at"] = now_kst().isoformat(timespec="seconds")
    if quality:
        row["quality"] = quality
    st[key] = row
    _save(STATS_FILE, st)
    log = _load(LOG_FILE, {"items": []})
    items = log.get("items") if isinstance(log, dict) else []
    items = (items or [])[:199]
    items.insert(0, {"at": row["last_at"], "engine": key, "ok": ok, "ms": ms,
                     "err": str(err)[:120], "quality": quality})
    _save(LOG_FILE, {"schema": 1, "updated_at": row["last_at"], "items": items})


def _readiness(e: dict) -> bool:
    if not e["env"]:
        return True                                       # 무키 엔진
    if e["style"] == "cf":
        return bool(_env("CLOUDFLARE_API_TOKEN") and _env("CLOUDFLARE_ACCOUNT_ID"))
    # env 목록은 '같은 키의 다른 이름'(예: GEMINI_API_KEY·GOOGLE_API_KEY)이다 — **하나만 있으면 준비**.
    # (2026-12-12 수정: 전에 all() 이라 별칭을 다 넣어야 '연결됨'이 되던 버그)
    return any(_env(n) for n in e["env"])


def order_engines() -> list[dict]:
    """키가 있는 엔진을 '지금까지의 실측 속도·실패율' 순으로 정렬한다(속전속결)."""
    st = _stats()
    rows = []
    for e in AI_ENGINES:
        if any(h in (e["model"] + e["key"]).lower() for h in BLOCKED_HINTS):
            continue                                      # 중국계 차단(이중 안전장치)
        if not _readiness(e):
            continue
        s = st.get(e["key"], {}) if isinstance(st.get(e["key"]), dict) else {}
        avg = int(s.get("avg_ms", 0) or 0) or (1200 if e["tier"] == 1 else 2000 if e["tier"] == 2 else 3000)
        fails = int(s.get("fail", 0) or 0)
        rows.append((fails, avg, e["tier"], e))
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    return [r[3] for r in rows]


# 일부 제공사(Groq·Cloudflare 앞단)는 브라우저/스크립트 User-Agent 가 없으면 403 을 준다(2026-12-12 실측).
UA = "Mozilla/5.0 (X11; Linux x86_64) nighthawk-autopilot/1.1 (+https://wewinjps.github.io/nighthawk-command)"


def _post_json(url: str, payload: dict, headers: dict, timeout: int = 20) -> tuple[int, dict | str]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": UA, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "ignore") or "{}")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore")[:300]
    except Exception as exc:                              # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}"


def _call(e: dict, prompt: str, system: str, max_tokens: int) -> tuple[str, str]:
    """한 엔진 호출 → (text, error). 429·5xx·타임아웃은 즉시 오류로 돌려 다음 엔진으로 넘긴다."""
    style = e["style"]
    if style in ("openai", "openai_nokey", "cf", "cohere", "hf"):
        pass
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    if style == "gemini":
        key = _env(*e["env"]).split(",")[0].strip()
        url = e["endpoint"].format(model=e["model"]) + f"?key={key}"
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.6}}
        st, j = _post_json(url, body, {})
        if st != 200 or not isinstance(j, dict):
            return "", f"HTTP {st} {str(j)[:140]}"
        try:
            parts = j["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip(), ""
        except Exception:                                 # noqa: BLE001
            return "", "응답 형식 오류"
    if style == "cohere":
        st, j = _post_json(e["endpoint"], {"model": e["model"], "messages": msgs, "max_tokens": max_tokens},
                           {"Authorization": "Bearer " + _env(*e["env"])})
        if st != 200 or not isinstance(j, dict):
            return "", f"HTTP {st} {str(j)[:140]}"
        try:
            return j["message"]["content"][0]["text"].strip(), ""
        except Exception:                                 # noqa: BLE001
            return "", "응답 형식 오류"
    if style == "hf":
        url = e["endpoint"].format(model=e["model"])
        st, j = _post_json(url, {"inputs": f"{system}\n\n[질문]\n{prompt}",
                                 "parameters": {"max_new_tokens": max_tokens, "temperature": 0.6}},
                           {"Authorization": "Bearer " + _env(*e["env"])}, timeout=30)
        if st != 200:
            return "", f"HTTP {st} {str(j)[:140]}"
        if isinstance(j, list) and j and isinstance(j[0], dict):
            return str(j[0].get("generated_text", "")).split("[질문]")[-1].strip(), ""
        return "", "응답 형식 오류"
    if style == "cf":
        url = e["endpoint"].format(account_id=_env("CLOUDFLARE_ACCOUNT_ID"), model=e["model"])
        st, j = _post_json(url, {"messages": msgs, "max_tokens": max_tokens},
                           {"Authorization": "Bearer " + _env("CLOUDFLARE_API_TOKEN")})
        if st != 200 or not isinstance(j, dict):
            return "", f"HTTP {st} {str(j)[:140]}"
        try:
            return str(j["result"]["response"]).strip(), ""
        except Exception:                                 # noqa: BLE001
            return "", "응답 형식 오류"
    # OpenAI 호환(Groq·OpenRouter·Mistral·Pollinations)
    headers = {}
    if style == "openai":
        headers["Authorization"] = "Bearer " + _env(*e["env"])
    # reasoning 모델(gpt-oss 등)은 추론 토큰이 먼저 소모돼 내용이 비어 나올 수 있다 → 토큰 넉넉히.
    body = {"model": e["model"], "messages": msgs,
            "max_tokens": max(max_tokens, 900), "temperature": 0.6}
    if "openrouter.ai" in e["endpoint"]:
        headers.setdefault("HTTP-Referer", SITE)
        headers.setdefault("X-Title", "nighthawk-autopilot")
    st, j = _post_json(e["endpoint"], body, headers, timeout=45)
    if st != 200 or not isinstance(j, dict):
        return "", f"HTTP {st} {str(j)[:140]}"
    try:
        msg = j["choices"][0]["message"] or {}
        text = (msg.get("content") or "").strip()
        if not text:
            return "", "빈 응답(reasoning만 소모)"
        return text, ""
    except Exception:                                     # noqa: BLE001
        return "", "응답 형식 오류"


def quality_check(text: str, min_chars: int = 240) -> tuple[bool, str]:
    """허접한 출력 차단 — 길이·상투어·문장 반복·기호 도배를 본다."""
    t = (text or "").strip()
    if len(t) < min_chars:
        return False, f"너무 짧음({len(t)}자)"
    low = t.lower()
    for b in BANNED_OUTPUT:
        if b in low:
            return False, "상투어/거절 문구"
    sents = [s.strip() for s in re.split(r"[.!?。\n]+", t) if len(s.strip()) >= 8]
    if len(sents) >= 4:
        uniq = len(set(sents))
        if uniq / len(sents) < 0.55:
            return False, "같은 문장 반복"
    if t.count("##") > 12 or t.count("|") > 60:
        return False, "틀에 박힌 표·기호 도배"
    return True, "ok"


def ask(prompt: str, *, system: str = "한국어로 간결하고 구체적으로 답한다. 확인하지 않은 숫자는 단정하지 않는다.",
        max_tokens: int = 1200, min_chars: int = 240, max_try: int = 4) -> dict:
    """무료 엔진 폴백 호출. 품질 미달이면 다음(더 강한) 엔진으로 넘어간다 — 기다리지 않는다."""
    tried = []
    for e in order_engines()[:max_try]:
        t0 = time.time()
        text, err = _call(e, prompt, system, max_tokens)
        ms = int((time.time() - t0) * 1000)
        if err:
            _record(e["key"], False, ms, err)
            tried.append({"engine": e["key"], "ok": False, "ms": ms, "err": err})
            continue                                     # 429·지연 → 즉시 다음 엔진
        ok, why = quality_check(text, min_chars)
        _record(e["key"], ok, ms, "" if ok else why, why)
        tried.append({"engine": e["key"], "ok": ok, "ms": ms, "quality": why})
        if ok:
            return {"ok": True, "engine": e, "text": text, "ms": ms, "tried": tried}
    return {"ok": False, "text": "", "tried": tried,
            "note": "모든 무료 엔진이 실패·품질 미달 → 발행하지 않고 보류(허접한 결과물 0건 원칙)"}


# ════════════════════════════════════════════════════════════════════════════
# ② 발행 엔진 — SEO 비교·가이드 페이지 + 피드 + 사이트맵
# ════════════════════════════════════════════════════════════════════════════
SLUG_MAP = {
    "주방·생활": "kitchen-living", "커피·스낵": "coffee-snack", "건강·영양제": "health-supplement",
    "뷰티·바디": "beauty-body", "문구·사무": "stationery-office",
    "K-뷰티·스킨케어": "kbeauty-skincare", "K-뷰티·마스크팩": "kbeauty-mask",
    "K-뷰티·선케어": "kbeauty-suncare", "K-뷰티·클렌징": "kbeauty-cleansing",
    "K-푸드": "kfood", "K-리빙": "kliving",
}


def _slug(text: str) -> str:
    """검색·공유에 안전한 ASCII 슬러그. 한글 카테고리는 고정 표로, 모르면 짧은 해시."""
    raw = str(text or "").strip()
    if raw in SLUG_MAP:
        return SLUG_MAP[raw]
    s = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    if s and not re.search(r"[가-힣]", raw):
        return s
    import hashlib
    return "cat-" + hashlib.md5(raw.encode("utf-8")).hexdigest()[:8]


def _shelf() -> dict:
    """상품 비교용 재료 — production_bank 의 실제 등록 상품(가격·링크 확인분)."""
    try:
        import production_bank as P
    except Exception:                                     # noqa: BLE001
        return {}
    groups: dict[str, list] = {}
    for p in getattr(P, "DK_PRODUCTS", []):
        if not p.get("link"):
            continue
        groups.setdefault(p.get("cat") or "직구", []).append({
            "name": p.get("name"), "price": p.get("price"), "band": p.get("band"),
            "link": p.get("link"), "why": p.get("why"), "crit": p.get("crit") or [],
            "origin": p.get("origin"), "tags": p.get("tags") or []})
    for p in getattr(P, "OK_PRODUCTS", []):
        if not p.get("link"):
            continue
        groups.setdefault(p.get("cat") or "해외직구", []).append({
            "name": p.get("name"), "price": p.get("price"), "band": p.get("band"),
            "link": p.get("link"), "why": p.get("why"), "crit": p.get("crit") or [],
            "origin": p.get("origin"), "tags": p.get("tags") or []})
    return groups


def _seo_html(cat: str, items: list, now: datetime, related: list) -> tuple[str, str, str]:
    title = f"{cat} 로켓직구 비교 — 가격·용량·고를 때 확인할 것 (2026)"
    desc = f"{cat} 직구 {len(items)}종을 같은 기준(가격·용량·주의점)으로 비교했습니다. 과장 없이 고르는 기준과 구매 전 체크리스트만 정리했습니다."
    rows = []
    for i, p in enumerate(items, 1):
        crit = " · ".join(str(c) for c in (p.get("crit") or [])[:2]) or "가격·용량·표기 확인"
        rows.append(
            "<tr>"
            f"<td class=\"no\">{i}</td>"
            f"<td class=\"nm\"><b>{_esc(p.get('name'))}</b><br><span class=\"why\">{_esc(p.get('why') or '')}</span></td>"
            f"<td class=\"pr\">{_esc(p.get('price') or p.get('band') or '가격은 링크에서 확인')}</td>"
            f"<td class=\"ck\">{_esc(crit)}</td>"
            f"<td><a class=\"go\" href=\"{_esc(p.get('link'))}\" target=\"_blank\" rel=\"sponsored noopener noreferrer\">상품 보기 ↗</a></td>"
            "</tr>")
    rel = "".join(f'<li><a href="{_esc(u)}">{_esc(t)}</a></li>' for t, u in related)
    ld = json.dumps({
        "@context": "https://schema.org", "@type": "ItemList",
        "name": title, "numberOfItems": len(items),
        "itemListElement": [{"@type": "ListItem", "position": i, "name": p.get("name")}
                            for i, p in enumerate(items, 1)],
    }, ensure_ascii=False)
    body = f"""
<article>
  <p class="eyebrow">{_esc(cat)} · 로켓직구 비교</p>
  <h1>{_esc(title)}</h1>
  <p class="lead">{_esc(desc)}</p>
  <div class="notice"><b>먼저 확인</b> 가격·할인율은 2026-12-12 각 사이트 화면 기준이며 지금은 달라질 수 있습니다.
    결제 전 상품 페이지에서 가격·배송·원산지를 다시 확인하세요. 이 페이지는 구매를 권유하지 않고 비교 기준만 제공합니다.</div>
  <table class="cmp">
    <thead><tr><th>#</th><th>상품</th><th>가격(확인 시점)</th><th>고를 때 확인</th><th>링크</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <h2>고르는 기준 3가지</h2>
  <ol>
    <li><b>단위당 가격으로 바꿔 보기</b> — 2개 묶음·리필은 100g·100ml당으로 환산해야 진짜 싼 쪽이 보입니다(무료 웹툴 '배송비 포함 단가 계산기').</li>
    <li><b>호환·규격 확인</b> — 리필은 전용 펌프 규격, 주방용품은 전압·플러그, 화장품은 성분 표기를 먼저 봅니다.</li>
    <li><b>배송·반품 조건</b> — 해외 직구는 반품 비용이 상품가보다 클 수 있습니다. 로켓직구 여부를 확인합니다.</li>
  </ol>
  <h2>구매 전 체크리스트</h2>
  <ul class="check">
    <li>가격이 '확인 시점'과 같은지 (할인 종료·가격 변동)</li>
    <li>원산지·성분·용량 표기 확인</li>
    <li>배송비 포함 총액 계산</li>
    <li>반품·교환 조건 확인</li>
  </ul>
  <p class="related"><b>함께 보면 좋은 페이지</b></p>
  <ul class="related-list">{rel}</ul>
  <div class="disc">
    <p><b>대가성 고지</b> {_esc(DISCLOSURE_KO)}</p>
    <p lang="en">{_esc(DISCLOSURE_EN)}</p>
    <p>{_esc(RIGHTS)}</p>
  </div>
</article>"""
    css = """
    :root{--ink:#12151c;--ink2:#4a5160;--line:#e4e7ec;--bg:#f7f8fa;--acc:#e8442e}
    *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","Segoe UI",Roboto,sans-serif;line-height:1.65}
    .wrap{max-width:920px;margin:0 auto;padding:24px 16px 56px}
    .top{border-bottom:1px solid var(--line);background:#fff}.top .wrap{padding:14px 16px;display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}
    .brand{font-weight:900;text-decoration:none;color:var(--ink)}.brand span{font-weight:600;color:var(--ink2);font-size:12px}
    .hub a{margin-left:12px;font-size:13px;color:var(--ink2);text-decoration:none;font-weight:700}
    .eyebrow{margin:18px 0 6px;font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--ink2);font-weight:800}
    h1{font-size:clamp(22px,4.6vw,32px);line-height:1.28;margin:0 0 10px;letter-spacing:-.02em}
    .lead{color:var(--ink2);margin:0 0 16px}
    .notice{background:#fff;border:1px solid var(--line);border-left:4px solid var(--acc);border-radius:10px;padding:12px 14px;font-size:13.5px;color:var(--ink2)}
    table.cmp{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:18px 0;font-size:13.5px}
    table.cmp th{background:#f1f3f6;text-align:left;padding:10px;font-size:12px;color:var(--ink2)}
    table.cmp td{padding:12px 10px;border-top:1px solid var(--line);vertical-align:top}
    .no{color:var(--ink2);font-weight:800}.pr{white-space:nowrap;font-weight:800}
    .why{color:var(--ink2);font-size:12.5px}.ck{font-size:12.5px;color:var(--ink2)}
    .go{display:inline-block;background:var(--ink);color:#fff;text-decoration:none;font-weight:800;font-size:12.5px;padding:8px 12px;border-radius:999px;white-space:nowrap}
    h2{font-size:18px;margin:26px 0 8px}ol,ul{padding-left:20px}li{margin:6px 0}
    .related-list{list-style:none;padding:0}.related-list a{color:#1b4fd8;font-weight:700;text-decoration:none}
    .disc{margin-top:28px;border-top:1px solid var(--line);padding-top:14px;font-size:12px;color:var(--ink2)}
    footer{border-top:1px solid var(--line);background:#fff;font-size:12px;color:var(--ink2)}
    @media (max-width:640px){table.cmp th:nth-child(4),table.cmp td:nth-child(4){display:none}}
    """
    doc = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(title)}</title>
<meta name="description" content="{_esc(desc)}">
<link rel="canonical" href="{SITE}/deals/{_slug(cat)}.html">
<link rel="alternate" type="application/rss+xml" title="MoneyArchiveLab" href="{SITE}/feed.xml">
<meta property="og:type" content="article">
<meta property="og:title" content="{_esc(title)}">
<meta property="og:description" content="{_esc(desc)}">
<meta name="robots" content="index,follow">
<style>{css}</style>
<script type="application/ld+json">{ld}</script>
</head>
<body>
<header class="top"><div class="wrap">
  <a class="brand" href="../index.html">MoneyArchiveLab <span>무인 작업소</span></a>
  <nav class="hub"><a href="../deals.html">상품 허브</a><a href="../live-tools/index.html">무료 웹툴</a><a href="index.html">비교 가이드</a><a href="../index.html">현황판</a></nav>
</div></header>
<main class="wrap">{body}</main>
<footer><div class="wrap"><p>자동 생성·자동 검증 페이지 · 발행 {now.strftime('%Y-%m-%d')} · 개인정보 0건 ·
  © 2026 MoneyArchiveLab — 저작권·재산권 100% 창작자 귀속</p></div></footer>
</body>
</html>
"""
    return doc, title, _slug(cat)


def _seo_index(pages: list, now: datetime) -> str:
    rows = "".join(f'<li><a href="{_esc(p["slug"])}.html">{_esc(p["title"])}</a>'
                   f'<small>{_esc(p["at"][:10])}</small></li>' for p in pages)
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>상품 비교·구매 가이드 — MoneyArchiveLab</title>
<meta name="description" content="로켓직구·해외직구 상품을 같은 기준으로 비교한 가이드 모음. 가격·용량·주의점만 정리했습니다.">
<link rel="canonical" href="{SITE}/deals/index.html">
<link rel="alternate" type="application/rss+xml" href="{SITE}/feed.xml">
<style>body{{margin:0;background:#f7f8fa;color:#12151c;font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;line-height:1.65}}
.wrap{{max-width:860px;margin:0 auto;padding:28px 16px 60px}}h1{{font-size:26px;letter-spacing:-.02em}}
li{{margin:10px 0}}a{{color:#1b4fd8;font-weight:700;text-decoration:none}}small{{color:#6d7482;margin-left:8px;font-size:11.5px}}
.note{{background:#fff;border:1px solid #e4e7ec;border-radius:10px;padding:12px 14px;font-size:13px;color:#4a5160}}</style>
</head><body><div class="wrap">
<h1>상품 비교·구매 가이드</h1>
<p class="note">가격·재고는 각 사이트 화면이 우선입니다. 이 페이지는 비교 기준만 제공하며 구매를 권유하지 않습니다.
쿠팡 파트너스·아마존 어소시에이트 활동의 일환으로 수수료를 받을 수 있습니다(대가성 고지).</p>
<ul>{rows}</ul>
<p style="font-size:12px;color:#6d7482">© 2026 MoneyArchiveLab — 100% 자체 제작 · 무단 전재 금지 · 발행 {now.strftime('%Y-%m-%d')}</p>
</div></body></html>"""


def build_seo(reg: dict, root: str = ROOT, *, dry_run: bool = False, limit: int = 2) -> list[dict]:
    """SEO 상품 비교·가이드 HTML 을 만든다. 발행 대장(reg)에 등록 → sitemap 에 자동 포함."""
    groups = _shelf()
    if not groups:
        return []
    now = now_kst()
    done = {x.get("path") for x in (reg.get("items") or [])}
    pages: list[dict] = []
    made = 0
    for cat, items in groups.items():
        if len(items) < 2:
            continue
        rel = f"deals/{_slug(cat)}.html"
        if rel in done and made >= limit:
            continue
        # 최대 4개씩 나눠 비교표가 너무 길어지지 않게 한다
        chunk = items[:4]
        related = [(f"{c} 비교", f"{_slug(c)}.html") for c in groups if c != cat][:3]
        related.append(("상품 허브", "../deals.html"))
        html_doc, title, slug = _seo_html(cat, chunk, now, related)
        if not dry_run:
            os.makedirs(SEO_DIR, exist_ok=True)
            with open(os.path.join(root, rel), "w", encoding="utf-8") as f:
                f.write(html_doc)
        rec = {"slug": slug, "type": "seo", "title": title, "path": rel,
               "url": f"{SITE}/{rel}", "at": now.isoformat(timespec="seconds"),
               "verified": "", "verified_at": ""}
        reg["items"] = [x for x in reg["items"] if x.get("path") != rel] + [rec]
        pages.append(rec)
        made += 1
        if made >= limit:
            break
    # 비교 가이드 목록 페이지
    seo_all = [{"slug": x["path"].split("/")[-1].replace(".html", ""), "title": x.get("title"),
                "at": x.get("at") or ""} for x in reg["items"] if x.get("type") == "seo"]
    if seo_all:
        rel = "deals/index.html"
        if not dry_run:
            os.makedirs(SEO_DIR, exist_ok=True)
            with open(os.path.join(root, rel), "w", encoding="utf-8") as f:
                f.write(_seo_index(seo_all, now))
        rec = {"slug": "deals-index", "type": "seo", "title": f"상품 비교·구매 가이드 {len(seo_all)}편",
               "path": rel, "url": f"{SITE}/{rel}", "at": now.isoformat(timespec="seconds"),
               "verified": "", "verified_at": ""}
        reg["items"] = [x for x in reg["items"] if x.get("path") != rel] + [rec]
        pages.append(rec)
    reg["by_type"]["seo"] = sum(1 for x in reg["items"] if x.get("type") == "seo")
    reg["count"] = len(reg["items"])
    return pages


def build_feeds(reg: dict, root: str = ROOT, *, dry_run: bool = False) -> dict:
    """RSS 2.0 · Atom · JSON Feed — 검색엔진·외부 리더가 24시간 자동 수집(0원·무키)."""
    now = now_kst()
    items = sorted([x for x in (reg.get("items") or []) if x.get("url") and x.get("type") in
                    ("tool", "guide", "seo", "pop", "catalog")],
                   key=lambda x: x.get("at") or "", reverse=True)[:30]
    site_title = "MoneyArchiveLab — 무료 웹툴·상품 비교·가이드"
    site_desc = "마트·소상공인·생활 계산 도구와 직구 상품 비교 가이드를 매일 자동 발행합니다(0원·자체 제작)."
    if not items:
        return {"ok": False, "count": 0}
    rss_items = "\n".join(
        f"<item><title>{_esc(i.get('title'))}</title><link>{_esc(i.get('url'))}</link>"
        f"<guid isPermaLink=\"true\">{_esc(i.get('url'))}</guid>"
        f"<pubDate>{_rfc822(i.get('at'))}</pubDate></item>" for i in items)
    rss = (f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">'
           f"<channel><title>{_esc(site_title)}</title><link>{SITE}/</link><description>{_esc(site_desc)}</description>"
           f"<language>ko</language><lastBuildDate>{_rfc822(now.isoformat())}</lastBuildDate>"
           f'<atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>\n{rss_items}\n</channel></rss>\n')
    atom_items = "\n".join(
        f"<entry><title>{_esc(i.get('title'))}</title><link href=\"{_esc(i.get('url'))}\"/>"
        f"<id>{_esc(i.get('url'))}</id><updated>{_iso(i.get('at'))}</updated></entry>" for i in items)
    atom = (f'<?xml version="1.0" encoding="UTF-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">'
            f"<title>{_esc(site_title)}</title><link href=\"{SITE}/atom.xml\" rel=\"self\"/>"
            f"<link href=\"{SITE}/\"/><id>{SITE}/</id><updated>{_iso(now.isoformat())}</updated>\n{atom_items}\n</feed>\n")
    jf = {"version": "https://jsonfeed.org/version/1.1", "title": site_title,
          "home_page_url": SITE + "/", "feed_url": f"{SITE}/feed.json",
          "description": site_desc, "language": "ko",
          "items": [{"id": i.get("url"), "url": i.get("url"), "title": i.get("title"),
                     "date_published": _iso(i.get("at"))} for i in items]}
    if not dry_run:
        for name, content in (("feed.xml", rss), ("atom.xml", atom)):
            with open(os.path.join(root, name), "w", encoding="utf-8") as f:
                f.write(content)
        with open(os.path.join(root, "feed.json"), "w", encoding="utf-8") as f:
            json.dump(jf, f, ensure_ascii=False, indent=2)
            f.write("\n")
    return {"ok": True, "count": len(items), "rss": f"{SITE}/feed.xml",
            "atom": f"{SITE}/atom.xml", "json": f"{SITE}/feed.json"}


def _iso(v) -> str:
    try:
        d = datetime.fromisoformat(str(v))
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:                                     # noqa: BLE001
        return now_kst().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _rfc822(v) -> str:
    try:
        d = datetime.fromisoformat(str(v))
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return d.astimezone(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    except Exception:                                     # noqa: BLE001
        return now_kst().astimezone(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")


# ════════════════════════════════════════════════════════════════════════════
# ③ 엔진 상태판 (캡틴 AI · 나이트호크 공용 규격)
# ════════════════════════════════════════════════════════════════════════════
def registry() -> dict:
    st = _stats()
    ai = []
    for e in AI_ENGINES:
        s = st.get(e["key"], {}) if isinstance(st.get(e["key"]), dict) else {}
        ready = _readiness(e)
        ai.append({
            "key": e["key"], "label": e["label"], "provider": e["provider"], "region": e["region"],
            "model": e["model"], "tier": e["tier"],
            "state": ("가동" if ready and not e["env"] else "연결됨" if ready else "대기(키 필요)"),
            "key_source": ("키 불필요" if not e["env"] else ("Secrets/환경변수" if ready else "미설정")),
            "env": e["env"], "avg_ms": int(s.get("avg_ms", 0) or 0),
            "ok": int(s.get("ok", 0) or 0), "fail": int(s.get("fail", 0) or 0),
            "last_error": s.get("last_error", ""),
        })
    pub = ["github_pages", "feeds", "seo_pages", "blogger", "devto", "hashnode", "youtube", "cloudflare_pages"]
    return {
        "schema": 2,
        "updated_at": now_kst().isoformat(timespec="seconds"),
        "note": "캡틴 AI·나이트호크 공용 무료 엔진 레지스트리. 중국계 모델 0건 · 유료 0원 · 키는 환경변수에만.",
        "policy": {
            "free_only": True, "blocked_vendors_hint": list(BLOCKED_HINTS),
            "fallback": "429·타임아웃·5xx·품질 미달이면 기다리지 않고 즉시 다음 엔진(속전속결)",
            "quality_gate": "길이 240자 미만·상투어·문장 반복·기호 도배 → 그 결과는 버리고 다음 엔진",
            "publish_rule": "100점 미달·빈약한 결과물은 발행하지 않고 보류(허접 결과물 0건)",
        },
        "ai_engines": ai,
        "publish_engines": pub,
        "ai_count": len(ai),
        "publish_count": len(pub),
    }


def status(content: dict | None = None, reg: dict | None = None, root: str = ROOT) -> dict:
    """대시보드용 상태 파일 — AI 엔진·발행 엔진·회차 트랙을 한 장에."""
    regdata = registry()
    adapters = {}
    try:
        import publish_adapters as PA
        adapters = PA.status()
    except Exception as exc:                              # noqa: BLE001
        adapters = {"adapters": [], "error": f"{type(exc).__name__}: {exc}"}
    gh = {
        "label": "GitHub Actions 병렬 트랙", "kind": "무키 즉시 가동", "cost": "0원",
        "state": "가동", "tracks": 8,
        "note": "monitor·content·brief·affiliate·youtube·contests·discovery·pop → finalize",
    }
    live = {
        "label": "GitHub Pages 라이브 발행", "kind": "무키 즉시 가동", "cost": "0원",
        "state": "가동",
        "pages": len((reg or {}).get("items") or []),
        "note": "웹툴·가이드·SEO 비교·POP 상세 · sitemap·feed 자동 갱신",
    }
    pub = regdata.get("publish_engines") or []
    engines_total = regdata["ai_count"] + len(pub) + 3   # GH Actions·Pages·피드 포함
    ready_total = sum(1 for e in regdata["ai_engines"] if e["state"] in ("가동", "연결됨")) + \
        sum(1 for a in (adapters.get("adapters") or []) if a.get("ready"))
    out = {
        "schema": 1,
        "updated_at": now_kst().isoformat(timespec="seconds"),
        "engines_total": engines_total,
        "engines_ready": ready_total,
        "ai": {"count": regdata["ai_count"],
               "ready": sum(1 for e in regdata["ai_engines"] if e["state"] in ("가동", "연결됨")),
               "engines": regdata["ai_engines"],
               "order": [e["key"] for e in order_engines()]},
        "publish": {"count": len(pub) + 3, "engines": pub,
                    "adapters": adapters.get("adapters") or [],
                    "github_actions": gh, "github_pages": live},
        "feeds": {"rss": f"{SITE}/feed.xml", "atom": f"{SITE}/atom.xml", "json": f"{SITE}/feed.json",
                  "sitemap": f"{SITE}/sitemap.xml", "deals": f"{SITE}/deals/index.html"},
        "content": {"total": len((content or {}).get("items") or []),
                    "by_category": (content or {}).get("production", {}).get("counts", {})},
        "rules": ["0원(무료 티어만)", "중국계 모델 0건", "키 평문 저장 0건", "품질 미달 발행 0건",
                  "대가성 고지(한/영)", "실명·연락처 0건"],
    }
    _save(STATUS_FILE, out)
    _save(REGISTRY_FILE, regdata)
    # 캡틴 AI 저장소와 같은 규격 공유(파일만 복사 — 비밀 없음)
    try:
        cap = os.path.join(os.path.dirname(ROOT), "captain-ai")
        if os.path.isdir(cap):
            _save(os.path.join(cap, "engines.json"), regdata)
    except Exception:                                     # noqa: BLE001
        pass
    return out


def build_all(content: dict, reg: dict, root: str = ROOT, *, dry_run: bool = False) -> dict:
    """live_publish.publish() 가 부른다 — SEO·피드·상태판을 한 번에(실패해도 회차는 계속)."""
    out = {"seo": [], "feeds": {}, "status": {}, "error": ""}
    try:
        out["seo"] = build_seo(reg, root, dry_run=dry_run)
        out["feeds"] = build_feeds(reg, root, dry_run=dry_run)
        out["status"] = status(content, reg, root)
    except Exception as exc:                              # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"[:200]
        print(f"[factory] 엔진 확장 실패(회차는 계속): {out['error']}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="공장 엔진 — AI 폴백·SEO·피드·상태판")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--ask", metavar="PROMPT")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if args.ask:
        r = ask(args.ask)
        print(json.dumps({"ok": r["ok"], "engine": (r.get("engine") or {}).get("key"),
                          "ms": r.get("ms"), "tried": r.get("tried"),
                          "text": (r.get("text") or "")[:600]}, ensure_ascii=False, indent=2))
        return 0 if r["ok"] else 1
    if args.build:
        reg = _load(os.path.join(DATA, "live-published.json"), {"items": [], "by_type": {}, "days": {}})
        res = build_all({}, reg)
        print(json.dumps({"seo": [p["url"] for p in res["seo"]], "feeds": res["feeds"],
                          "engines_total": res["status"].get("engines_total"),
                          "engines_ready": res["status"].get("engines_ready"),
                          "error": res["error"]}, ensure_ascii=False, indent=2))
        return 0
    s = status()
    if args.json:
        print(json.dumps(s, ensure_ascii=False, indent=2))
        return 0
    print(f"🏭 공장 엔진 {s['engines_total']}개 · 준비 {s['engines_ready']}개")
    print(f"  AI 엔진 {s['ai']['count']}개 (가동/연결 {s['ai']['ready']}) — 중국계 0건")
    for e in s["ai"]["engines"]:
        print(f"    [{'O' if e['state'] in ('가동', '연결됨') else ' '}] {e['label']:<38} {e['state']:<12} {e['avg_ms'] or '-'}ms")
    print(f"  발행 엔진 {s['publish']['count']}개")
    for a in s["publish"]["adapters"]:
        print(f"    [{'O' if a['ready'] else ' '}] {a['label']:<30} {a['state']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
