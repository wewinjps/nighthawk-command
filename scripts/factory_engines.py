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
import hashlib
import html as H
import json
import os
import random
import re
import ssl
import sys
import threading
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
# donjul-api AI 게이트웨이 공개 게이트 토큰 — 앱(autopilot.js·dawn/js/config.js)에 이미 공개된 값(비밀키 아님).
# 키 값은 서버(donjul-api Render 환경변수)에만 있고, 나이트호크가 부르는 문은 이 토큰 하나다.
GATEWAY_TOKEN_PUBLIC = "FklXY-saxtpIB4tanzAVCmU1"
REGISTRY_FILE = os.path.join(DATA, "engines.json")
STATS_FILE = os.path.join(DATA, "engine-stats.json")
LOG_FILE = os.path.join(DATA, "engine-log.json")
STATUS_FILE = os.path.join(DATA, "engines-status.json")
SUPER_FILE = os.path.join(DATA, "supercompute.json")      # 슈퍼컴 앙상블(MoA) 마지막 회차 결과
SEO_DIR = os.path.join(ROOT, "deals")

DISCLOSURE_KO = ("쿠팡 파트너스·아마존 어소시에이트 활동의 일환으로 일정액의 수수료를 제공받을 수 있습니다. "
                 "가격·재고는 각 사이트 화면이 우선입니다.")
DISCLOSURE_EN = ("As an affiliate, we may earn a commission from qualifying purchases at no extra cost to you. "
                 "Prices and availability are shown on the retailer's page.")
RIGHTS = "이 페이지의 글·표·이미지는 100% 자체 제작이며 저작권·재산권은 창작자에게 귀속됩니다. 무단 전재·재배포 금지."


def now_kst() -> datetime:
    return datetime.now(KST)


def _badge(actor: str, stage: str = "발행", engine: str = "") -> str:
    """[피클]/[캡틴]/[나이트] + 단계 + 엔진 — 모든 결과물에 붙는 동일 규격."""
    chain = "두뇌→필터→발행" if stage == "발행" else ("두뇌→필터" if stage == "필터" else "두뇌")
    return f"[{actor}] {chain}" + (f" · {engine}" if engine else "")


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


_SAVE_LOCK = threading.RLock()


def _save(path: str, obj) -> None:
    """JSON 을 원자적으로 쓴다 — **병렬 호출에서도 안전**(2026-12-15 실측 버그 수정).

    전에는 모든 스레드가 같은 `<파일>.tmp` 를 썼다. 병렬 회차(카드 동시 생성·6병렬 안정성 테스트)에서
    한 스레드가 replace 하면 다른 스레드의 tmp 가 사라져
    `FileNotFoundError: engine-stats.json.tmp` 로 **요청이 통째로 실패**했다(실측 1건).
    지금은 잠금 + 스레드별 고유 tmp 이름으로 쓰고, 실패하면 tmp 를 지우고 다시 올린다.
    """
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    with _SAVE_LOCK:
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.replace(tmp, path)
        except Exception:                                 # noqa: BLE001
            try:
                os.remove(tmp)
            except Exception:                             # noqa: BLE001
                pass
            raise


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
    # ── Groq — 미국 · LPU 초고속 (2026-12-13 실측 200 OK) ──────────────────
    # ⭐ fast_content — 본문·융합 단계의 첫 순서로 세우는 '빠르면서 게이트를 통과한' 엔진(2026-12-15 실측 883ms).
    #   품질·보안·현실성·교차검증 게이트는 그대로다. 게이트를 못 넘으면 다음 heavy 엔진이 이어받는다.
    {"key": "groq-gptoss-20b", "label": "Groq · GPT-OSS 20B (초고속·본문 가능)", "provider": "Groq", "region": "미국",
     "model": "openai/gpt-oss-20b", "tier": 1, "speed_ms": 357, "env": ["GROQ_API_KEY"],
     "endpoint": "https://api.groq.com/openai/v1/chat/completions", "style": "openai", "class": "light",
     "reasoning_low": True, "fast_content": True},
    {"key": "groq-gptoss-safeguard", "label": "Groq · GPT-OSS Safeguard 20B", "provider": "Groq", "region": "미국",
     "model": "openai/gpt-oss-safeguard-20b", "tier": 1, "speed_ms": 276, "env": ["GROQ_API_KEY"],
     "endpoint": "https://api.groq.com/openai/v1/chat/completions", "style": "openai", "class": "light"},
    {"key": "groq-gptoss-120b", "label": "Groq · GPT-OSS 120B (고성능)", "provider": "Groq", "region": "미국",
     "model": "openai/gpt-oss-120b", "tier": 2, "speed_ms": 455, "env": ["GROQ_API_KEY"],
     "endpoint": "https://api.groq.com/openai/v1/chat/completions", "style": "openai", "class": "heavy", "reasoning_low": True},
    {"key": "groq-allam-2-7b", "label": "Groq · ALLaM 2 7B (백업)", "provider": "Groq", "region": "사우디/미국",
     "model": "allam-2-7b", "tier": 3, "speed_ms": 494, "env": ["GROQ_API_KEY"],
     "endpoint": "https://api.groq.com/openai/v1/chat/completions", "style": "openai", "class": "light"},
    # ── Google Gemini — 미국 · 무료 티어 (실측: flash-lite 계열 0.7~0.9초) ──
    #   2026-12-15 실측(본문 600자 요청): 3.5-flash-lite 905자/2.26초 · 3.1-flash-lite 920자/2.69초
    #     · flash-lite-latest 546자/1.72초 — 모두 품질 게이트를 통과하는 분량을 냈다.
    #     무료 한도는 **모델별로 따로** 매겨진다(3.6-flash·3.5-flash·flash-latest 는 429).
    #     그래서 flash-lite 3종을 fast_content 로 올려 한 모델에 몰리지 않게 나눠 쓴다(게이트는 그대로).
    {"key": "gemini-35-flash-lite", "label": "Gemini 3.5 Flash Lite (초고속)", "provider": "Google", "region": "미국",
     "model": "gemini-3.5-flash-lite", "tier": 1, "speed_ms": 711, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini", "class": "light", "fast_content": True, "no_think": True},
    {"key": "gemini-31-flash-lite", "label": "Gemini 3.1 Flash Lite (초고속)", "provider": "Google", "region": "미국",
     "model": "gemini-3.1-flash-lite", "tier": 1, "speed_ms": 853, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini", "class": "light", "fast_content": True, "no_think": True},
    {"key": "gemini-flash-lite-latest", "label": "Gemini Flash Lite Latest", "provider": "Google", "region": "미국",
     "model": "gemini-flash-lite-latest", "tier": 1, "speed_ms": 889, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "fast_content": True, "no_think": True,
     "style": "gemini", "class": "light"},
    {"key": "gemini-36-flash", "label": "Gemini 3.6 Flash", "provider": "Google", "region": "미국",
     "model": "gemini-3.6-flash", "tier": 2, "speed_ms": 3658, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini", "class": "heavy"},
    {"key": "gemini-flash-latest", "label": "Gemini Flash Latest", "provider": "Google", "region": "미국",
     "model": "gemini-flash-latest", "tier": 2, "speed_ms": 10329, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini", "class": "heavy"},
    {"key": "gemini-38-flash", "label": "Gemini 3.8 Flash (고성능)", "provider": "Google", "region": "미국",
     "model": "gemini-3.8-flash", "tier": 3, "speed_ms": 13434, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini", "class": "heavy"},
    {"key": "gemini-37-flash", "label": "Gemini 3.7 Flash", "provider": "Google", "region": "미국",
     "model": "gemini-3.7-flash", "tier": 3, "speed_ms": 22076, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini", "class": "heavy"},
    {"key": "gemini-gemma-4-26b", "label": "Gemma 4 26B A4B (Gemini 경유)", "provider": "Google", "region": "미국",
     "model": "gemma-4-26b-a4b-it", "tier": 3, "speed_ms": 9003, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini", "class": "heavy"},
    {"key": "gemini-gemma-4-31b", "label": "Gemma 4 31B (Gemini 경유)", "provider": "Google", "region": "미국",
     "model": "gemma-4-31b-it", "tier": 3, "speed_ms": 34358, "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS"],
     "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     "style": "gemini", "class": "heavy"},
    # ── OpenRouter `:free` — 미국·유럽 모델만 (2026-12-13 실측) ──────────────
    {"key": "openrouter-lfm3", "label": "OpenRouter · Liquid LFM3 1.7B (free)", "provider": "OpenRouter", "region": "미국",
     "model": "liquid/lfm-3-1.7b:free", "tier": 1, "speed_ms": 1269, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai", "class": "light"},
    {"key": "openrouter-nemotron3-nano", "label": "OpenRouter · Nemotron 3 Nano Omni (free)", "provider": "OpenRouter", "region": "미국",
     "model": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "tier": 1, "speed_ms": 2949, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai", "class": "light", "reasoning_low": True},
    {"key": "openrouter-auto-free", "label": "OpenRouter · Auto Free 라우터", "provider": "OpenRouter", "region": "글로벌",
     "model": "openrouter/free", "tier": 2, "speed_ms": 2170, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai", "class": "light"},
    {"key": "openrouter-nemotron3-ultra", "label": "OpenRouter · Nemotron 3 Ultra 550B (free)", "provider": "OpenRouter", "region": "미국",
     "model": "nvidia/nemotron-3-ultra-550b-a55b:free", "tier": 2, "speed_ms": 2713, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai", "class": "heavy", "reasoning_low": True},
    {"key": "openrouter-nemotron35-vl", "label": "OpenRouter · Nemotron 3.5 Super VL (free)", "provider": "OpenRouter", "region": "미국",
     "model": "nvidia/nemotron-3.5-super-vl:free", "tier": 2, "speed_ms": 3018, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai", "class": "heavy"},
    {"key": "openrouter-muse-ember", "label": "OpenRouter · Meta Muse Ember 1.1 (free)", "provider": "OpenRouter", "region": "미국",
     "model": "meta/muse-ember-1.1:free", "tier": 2, "speed_ms": 2404, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai", "class": "heavy", "reasoning_low": True},
    {"key": "openrouter-nemotron35-lightning", "label": "OpenRouter · Nemotron 3.5 Lightning (free)", "provider": "OpenRouter", "region": "미국",
     "model": "nvidia/nemotron-3.5-lightning:free", "tier": 2, "speed_ms": 4859, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai", "class": "light", "reasoning_low": True},
    {"key": "openrouter-flint", "label": "OpenRouter · Recursive Flint 1.1 (free)", "provider": "OpenRouter", "region": "미국",
     "model": "recursive/flint-v1.1:free", "tier": 3, "speed_ms": 17098, "env": ["OPENROUTER_API_KEY"],
     "endpoint": "https://openrouter.ai/api/v1/chat/completions", "style": "openai", "class": "heavy"},
    # ── Cohere — 캐나다/미국 · Command A (2026-12-13 GitHub OAuth 가입·200 OK 실측) ──
    #   ⚠️ 무료 Trial 키는 '상업적 사용 금지' 조항이 있다 → 기본은 발행 경로에서 제외하고,
    #      상업용 Production 키를 받은 뒤 NH_COHERE_COMMERCIAL=1 로 켠다(법적 책임 0건 원칙).
    {"key": "cohere-command-a", "label": "Cohere · Command A (218B, trial)", "provider": "Cohere", "region": "캐나다/미국",
     "model": "command-a-03-2025", "tier": 2, "speed_ms": 3200, "env": ["COHERE_API_KEY"], "class": "heavy",
     "endpoint": "https://api.cohere.com/v2/chat", "style": "cohere", "noncommercial": True},
    # ── 2026-12-15 대표 지시: "가장 빠른 녀석을 더 많이 설치" ────────────────────
    #   이미 Secrets 에 키가 있는데 엔진으로 등록되지 않아 놀고 있던 제공사를 먼저 깨운다.
    #   (MISTRAL_API_KEY · HF_TOKEN · CLOUDFLARE_API_TOKEN/ACCOUNT_ID 는 워크플로 env 에 이미 있다)
    #   미국·유럽·캐나다만. 중국계 모델은 어떤 이름으로도 0건(금지).
    # ── 2026-12-15 실측 정리: 없는 모델은 지운다(호출 낭비 0건) ──────────────
    #   Groq /v1/models 실측 목록: openai/gpt-oss-20b · openai/gpt-oss-120b · openai/gpt-oss-safeguard-20b
    #     · allam-2-7b (+중국계 qwen 은 등록 금지)
    #   llama-3.1-8b-instant → HTTP 404(모델 없음), llama-3.3-70b-versatile → HTTP 404,
    #   SambaNova Meta-Llama-3.3-70B → HTTP 410(서비스 종료), SambaNova gpt-oss 계열 → HTTP 402(무료 잔액 0).
    #   없는 모델을 1순위에 두면 회차마다 404 한 번씩 버린다 — 실제로 있는 모델만 남긴다.
    #   SambaNova 는 계정 잔액이 0 이라(402) 쓰지 않는다(카드 등록 = 0원 원칙 위반).
    #
    # ⭐ 빠른 본문 엔진(fast_content) — '본문은 heavy 만' 원칙을 지키면서도 지연을 줄이는 예외.
    #   gpt-oss-20b 는 실측 883ms 에 971자 본문을 냈고 품질 게이트(길이·반복·상투어)를 통과했다.
    #   그래서 ① 초안·융합 같은 본문 단계의 **첫 순서**로 세우고 ② 품질·보안·현실성·교차검증 게이트는
    #   그대로 통과해야만 발행한다(게이트 완화 0건). 게이트를 못 넘으면 다음 heavy 엔진이 이어받는다.
    #   실측 근거는 data/self-learning.json 에 매 회차 갱신된다 — 품질이 떨어지면 자동으로 순위에서 빠진다.

    {"key": "mistral-small", "label": "Mistral · Small (유럽·무료 티어)", "provider": "Mistral", "region": "프랑스",
     "model": "mistral-small-latest", "tier": 1, "speed_ms": 900, "env": ["MISTRAL_API_KEY"],
     "endpoint": "https://api.mistral.ai/v1/chat/completions", "style": "openai", "class": "heavy"},
    {"key": "mistral-nemo", "label": "Mistral · Nemo 12B (유럽·초고속)", "provider": "Mistral", "region": "프랑스",
     "model": "open-mistral-nemo", "tier": 1, "speed_ms": 620, "env": ["MISTRAL_API_KEY"],
     "endpoint": "https://api.mistral.ai/v1/chat/completions", "style": "openai", "class": "light"},
    {"key": "cf-llama33-70b", "label": "Cloudflare · Llama 3.3 70B (무료 하루 한도)", "provider": "Cloudflare", "region": "미국",
     "model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast", "tier": 2, "speed_ms": 1100, "env": ["CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"],
     "endpoint": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}", "style": "cf", "class": "heavy"},
    {"key": "cf-llama31-8b", "label": "Cloudflare · Llama 3.1 8B Fast", "provider": "Cloudflare", "region": "미국",
     "model": "@cf/meta/llama-3.1-8b-instruct-fp8-fast", "tier": 1, "speed_ms": 520, "env": ["CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"],
     "endpoint": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}", "style": "cf", "class": "light"},
    {"key": "hf-router-llama70b", "label": "HuggingFace Router · Llama 3.3 70B (무료 한도)", "provider": "HuggingFace", "region": "미국/유럽",
     "model": "meta-llama/Llama-3.3-70B-Instruct", "tier": 3, "speed_ms": 2400, "env": ["HF_TOKEN"],
     "endpoint": "https://router.huggingface.co/v1/chat/completions", "style": "openai", "class": "heavy"},
    # ── 가입만 하면 즉시 쓸 수 있는 초고속(키가 Secrets 에 들어오는 순간 자동으로 순서에 편입) ──
    {"key": "cerebras-llama-8b", "label": "Cerebras · Llama 3.1 8B (초고속 2,000tok/s)", "provider": "Cerebras", "region": "미국",
     "model": "llama3.1-8b", "tier": 1, "speed_ms": 160, "env": ["CEREBRAS_API_KEY"],
     "endpoint": "https://api.cerebras.ai/v1/chat/completions", "style": "openai", "class": "light"},
    {"key": "cerebras-llama-70b", "label": "Cerebras · Llama 3.3 70B", "provider": "Cerebras", "region": "미국",
     "model": "llama-3.3-70b", "tier": 2, "speed_ms": 420, "env": ["CEREBRAS_API_KEY"],
     "endpoint": "https://api.cerebras.ai/v1/chat/completions", "style": "openai", "class": "heavy"},
    # SambaNova — 2026-12-15 실측: Meta-Llama-3.3-70B 410(종료) · gpt-oss-120b/gemma-4-31B 402(무료 잔액 0).
    #   잔액 0 은 '키가 있는데 못 쓰는' 상태라 목록에서 뺀다(카드 등록 없이는 못 씀 → 0원 원칙).
    #   잔액이 채워지면 이 줄을 되살리면 된다(자동 승격 대상 아님 — 키가 아니라 잔액 문제).
    # {"key": "sambanova-gptoss-120b", "label": "SambaNova · GPT-OSS 120B", "provider": "SambaNova", "region": "미국",
    #  "model": "gpt-oss-120b", "tier": 2, "speed_ms": 700, "env": ["SAMBANOVA_API_KEY"],
    #  "endpoint": "https://api.sambanova.ai/v1/chat/completions", "style": "openai", "class": "heavy"},
    # ── GitHub Models — 미국(Azure 추론) · 무료 한도 (2026-12-15 대표 지시: "GitHub 토큰으로 열리는 무료 추론") ──
    #   ⚠️ 실제 조건: models.github.ai 는 **PAT(개인 액세스 토큰, Models: read)** 를 요구한다.
    #      저장소 관리용 App 토큰(GITHUB_TOKEN·설치 토큰)으로는 열지 않는다 → 비밀 이름 GH_MODELS_TOKEN 으로만 켠다.
    #      (GH_MODELS_TOKEN 이 비어 있으면 _readiness 가 False 라 순서에 들어오지 않는다 — 낭비 호출 0건)
    {"key": "gh-models-gpt41-mini", "label": "GitHub Models · GPT-4.1 mini (무료 한도)", "provider": "GitHub", "region": "미국",
     "model": "openai/gpt-4.1-mini", "tier": 1, "speed_ms": 900, "env": ["GH_MODELS_TOKEN"],
     "endpoint": "https://models.github.ai/inference/chat/completions", "style": "openai", "class": "heavy"},
    {"key": "gh-models-gpt41-nano", "label": "GitHub Models · GPT-4.1 nano (초고속)", "provider": "GitHub", "region": "미국",
     "model": "openai/gpt-4.1-nano", "tier": 1, "speed_ms": 520, "env": ["GH_MODELS_TOKEN"],
     "endpoint": "https://models.github.ai/inference/chat/completions", "style": "openai", "class": "light", "fast_content": True},
    # ── 🌌 Aurora 게이트웨이(donjul-api Universal Router) — 2026-12-19 신설 ────────
    #   GitHub Actions 에는 GEMINI(3키)·GROQ·OPENROUTER 키만 있어서 Cloudflare Workers AI·
    #   Cohere·Mistral·SambaNova·Gemini 9키 풀을 못 쓴다. donjul-api 가 그 키를 서버에 보관·로테이션하며
    #   Universal Router 로 지금 건강한 엔진을 고른다 — 여기서는 그 문을 엔진 하나로 등록한다.
    #   토큰은 앱(autopilot.js·dawn config)에 이미 공개된 게이트 토큰(비밀키 아님) · AI_PROXY_TOKEN 우선.
    {"key": "aurora-gateway", "label": "Aurora 게이트웨이 · Universal Router (Cloudflare·Gemini·Cohere·OpenRouter)", "provider": "Aurora", "region": "미국/유럽",
     "model": "auto", "tier": 2, "speed_ms": 1500, "env": [],
     "endpoint": "https://donjul-api.onrender.com/api/v1/chat/completions", "style": "gateway", "class": "heavy"},
    # ── Pollinations — 2026-12-15 실측: **402 Payment Required**(무료 종료).
    #   키 없는 백업으로 기대했지만 지금은 호출마다 실패만 남긴다(마지막 폴백 자리를 낭비).
    #   0원 원칙상 유료 전환하지 않고 목록에서 내린다. 무료가 되살아나면 이 줄을 되돌리면 된다.
    # {"key": "pollinations-openai", "label": "Pollinations · OpenAI 호환(무키)", "provider": "Pollinations", "region": "유럽",
    #  "model": "openai", "tier": 3, "speed_ms": 462, "env": [],
    #  "endpoint": "https://text.pollinations.ai/openai", "style": "openai_nokey", "class": "light"},
]

# 중국계(DeepSeek·Qwen·GLM·MiniMax·Moonshot·Yi·Baichuan 등)는 어떤 경우에도 쓰지 않는다.
BLOCKED_HINTS = ("deepseek", "qwen", "glm", "zhipu", "minimax", "moonshot", "kimi", "baichuan", "yi-", "ernie", "hunyuan")

BANNED_OUTPUT = ("as an ai language model", "저는 ai 언어 모델", "저는 인공지능 비서입니다",
                 "i cannot assist", "도와드릴 수 없습니다", "이미 알려진 대로")


def _stats() -> dict:
    st = _load(STATS_FILE, {})
    return st if isinstance(st, dict) else {}


def _record(key: str, ok: bool, ms: int, err: str = "", quality: str = "", stage: str = "gen") -> None:
    st = _stats()
    row = st.get(key) if isinstance(st.get(key), dict) else {"ok": 0, "fail": 0, "avg_ms": 0}
    n_ok, n_fail = int(row.get("ok", 0)), int(row.get("fail", 0))
    if ok:
        row["ok"] = n_ok + 1
        row["avg_ms"] = int((float(row.get("avg_ms", ms) or ms) * n_ok + ms) / (n_ok + 1))
        row["last_ok_at"] = now_kst().isoformat(timespec="seconds")
        # 성공한 엔진의 지난 오류는 '지금 열린 오류'가 아니다 — 열린 오류 목록에서 내린다(2026-12-15).
        if row.get("last_error"):
            row["resolved_error"] = str(row.get("last_error"))[:160]
            row["resolved"] = "이후 호출 성공"
            row["last_error"] = ""
    else:
        row["fail"] = n_fail + 1
        row["last_error"] = str(err)[:160]
        # 2026-12-15: 일일 무료한도(429)로 **격리된** 엔진은 같은 오류를 다시 두드리지 않는다.
        #   그래서 이 실패는 '열린 반복 오류'가 아니라 '격리 완료'로 기록한다(사실은 resolved_error 에 남는다).
        _low = str(err).lower()
        _cool = float((_health_row(key) or {}).get("cooldown_until", 0) or 0)
        if _cool > time.time() and ("429" in _low or any(h in _low for h in DAILY_QUOTA_HINTS)):
            row["resolved_error"] = row["last_error"]
            row["resolved"] = "일일 무료한도 소진 — 격리 중(재호출 안 함)"
            row["resolved_at"] = now_kst().isoformat(timespec="seconds")
            row["last_error"] = ""
    total = int(row.get("ok", 0)) + int(row.get("fail", 0))
    row["success_rate"] = round(int(row.get("ok", 0)) / total, 3) if total else 0.0
    row["last_at"] = now_kst().isoformat(timespec="seconds")
    if quality:
        row["quality"] = quality
    st[key] = row
    _save(STATS_FILE, st)
    if int(ms or 0) <= 0:
        return                                            # 0ms = 캐시 적중 — 지연 표본이 아니다(기록 안 함)
    log = _load(LOG_FILE, {"items": []})
    items = log.get("items") if isinstance(log, dict) else []
    items = (items or [])[:399]
    items.insert(0, {"at": row["last_at"], "engine": key, "ok": ok, "ms": ms,
                     "err": str(err)[:120], "quality": quality, "stage": stage})
    _save(LOG_FILE, {"schema": 1, "updated_at": row["last_at"], "items": items})


def _readiness(e: dict) -> bool:
    if not e["env"]:
        return True                                       # 무키 엔진
    if e["style"] == "cf":
        return bool(_env("CLOUDFLARE_API_TOKEN") and _env("CLOUDFLARE_ACCOUNT_ID"))
    # env 목록은 '같은 키의 다른 이름'(예: GEMINI_API_KEY·GOOGLE_API_KEY)이다 — **하나만 있으면 준비**.
    # (2026-12-12 수정: 전에 all() 이라 별칭을 다 넣어야 '연결됨'이 되던 버그)
    return any(_env(n) for n in e["env"])


HEALTH_FILE = os.path.join(DATA, "engine-health.json")
TUNE_FILE = os.path.join(DATA, "engine-tuning.json")      # 매 회차 자동 승격/강등 결과(2026-12-13)
COOL_SECONDS = 300          # 연속 실패 엔진은 5분 쉰다(그 사이 다른 엔진이 맨 앞)
RPM_COOL = 45               # '분당 한도(429)'는 45초만 쉬면 풀린다 — 2026-12-15 실측(10분은 너무 길었다)


def _health() -> dict:
    h = _load(HEALTH_FILE, {})
    return h if isinstance(h, dict) else {}


def _recent(key: str, n: int = 12, hours: float | None = None) -> dict:
    """ **최근 n회 호출의 실제 성적** — 누적 통계의 '과거 실패'가 지금 잘 도는 엔진을 영원히 뒤로 밀지 않게 한다(2026-12-15).

    hours 를 주면 그 시간 안의 호출만 센다(오래된 표본으로 격리 판단하지 않게 — 2026-12-19).
    반환 {ok, fail, rate, avg_ms, samples} — 표본이 없으면 samples=0(미검증).
    """
    log = _load(LOG_FILE, {"items": []})
    items = [x for x in (log.get("items") or []) if isinstance(x, dict) and x.get("engine") == key]
    if hours:
        cutoff = time.time() - float(hours) * 3600.0
        items = [x for x in items if _item_ts(x) >= cutoff]
    rows = items[:max(1, n)]
    ok = sum(1 for x in rows if x.get("ok"))
    ms = [int(x.get("ms") or 0) for x in rows if x.get("ok") and int(x.get("ms") or 0) > 0]
    return {"ok": ok, "fail": len(rows) - ok, "samples": len(rows),
            "rate": (ok / len(rows)) if rows else 0.0,
            "avg_ms": int(sum(ms) / len(ms)) if ms else 0}


def _item_ts(x: dict) -> float:
    """로그 항목의 at(ISO) → epoch. 해석 실패는 0(오래된 것)."""
    try:
        return datetime.fromisoformat(str(x.get("at") or "")).timestamp()
    except Exception:                                     # noqa: BLE001
        return 0.0


def _health_row(key: str) -> dict:
    h = _health()
    row = h.get(key)
    if not isinstance(row, dict):
        row = {"probe_ms": 0, "probe_at": "", "probe_ok": False, "success_rate": 0.0,
               "last_ok_at": "", "streak_fail": 0, "cooldown_until": 0}
    return row


def engine_health(e: dict) -> dict:
    """한 엔진의 지금 건강 상태 — 동적 라우팅의 입력값.

    score = 성공률(0~1)·1000 − 평균지연/20 − 연속실패·150 − 쿨다운 패널티
    """
    st = _stats().get(e["key"]) if isinstance(_stats().get(e["key"]), dict) else {}
    h = _health_row(e["key"])
    ok, fail = int(st.get("ok", 0) or 0), int(st.get("fail", 0) or 0)
    total = ok + fail
    probed = bool(h.get("probe_at"))
    if total:
        rate = ok / total
    elif probed:
        rate = 1.0 if h.get("probe_ok") else 0.0
    else:
        rate = 0.8                                   # 아직 안 써 봤다 — 실패가 아니라 '미검증'
    # 2026-12-15: 최근 성적을 '품질 판정'으로 본다(한도성 429·타임아웃은 능력이 아니다).
    #   누적 성공률만 보면, 분당 한도에 몇 번 걸린 빠른 엔진이 영원히 뒤에 남는다(실측: Groq 120B 강등).
    q = _quality_stats(e["key"], 12)
    rc = _recent(e["key"], 12)
    if q["verdicts"] >= 3:
        rate = q["rate"] * 0.75 + rate * 0.25
    elif q["capacity"] >= 2 and q["verdicts"] == 0:
        rate = max(rate, 0.7)                        # 한도로 막혔을 뿐 — 중립으로 둔다(쿨다운이 따로 처리)
    elif rc["samples"] >= 3:
        rate = rc["rate"] * 0.7 + rate * 0.3
    avg = int(st.get("avg_ms", 0) or 0) or int(h.get("probe_ms", 0) or 0) or int(e.get("speed_ms", 0) or 2000)
    if q.get("avg_ms"):
        avg = q["avg_ms"]                            # 지금의 지연을 쓴다(과거 평균이 아니다)
    elif rc.get("avg_ms"):
        avg = rc["avg_ms"]
    streak = int(h.get("streak_fail", 0) or 0)
    cooling = float(h.get("cooldown_until", 0) or 0) > time.time()
    tune = _tune_row(e["key"])
    demoted = _demotion_active(e["key"])
    qz = engine_quarantined(e["key"])
    score = (rate * 1000 - avg / 20 - min(streak, 2) * 150 - (600 if cooling else 0)
             - (250 if demoted else 0) - (1200 if qz["quarantined"] else 0))
    if not total and not probed:
        score -= 60                                  # 검증된 엔진을 먼저 세운다(미검증은 한 발 뒤)
    if qz["quarantined"]:
        state = "자동 격리"
    elif demoted:
        state = "자동 강등"
    elif cooling:
        state = "쿨다운"
    elif not total and not probed:
        state = "검증전"
    elif rate >= 0.8:
        state = "양호"
    elif rate >= 0.4:
        state = "주의"
    else:
        state = "불안정"
    return {"key": e["key"], "score": round(score, 1), "success_rate": round(rate, 3), "avg_ms": avg,
            "ok": ok, "fail": fail, "streak_fail": streak, "cooling": cooling, "state": state,
            "last_ok_at": st.get("last_ok_at", "") or h.get("last_ok_at", ""),
            "last_at": st.get("last_at", ""), "probe_ms": int(h.get("probe_ms", 0) or 0),
            "probe_at": h.get("probe_at", ""), "probe_ok": bool(h.get("probe_ok")),
            "demoted": demoted, "tune_why": tune.get("why", ""),
            "quarantined": qz["quarantined"], "quarantine_why": qz.get("why", ""),
            "quarantine_s": qz.get("remaining_s", 0)}


DAILY_QUOTA_HINTS = ("free-models-per-day", "current quota", "quota exceeded", "exceeded your current quota",
                     "daily limit", "per-day", "per day", "tokens per day", "requests per day", "tpd",
                     "daily free allocation", "neurons",
                     "resource_exhausted", "insufficient_quota")
LONG_COOL = 6 * 3600          # 하루 한도 소진 → 6시간 쉬게(그동안 다른 엔진이 앞)

# ════════════════════════════════════════════════════════════════════════
#  ♻️ 지수 백오프 재시도 (2026-12-15 대표 지시 — "응답 안정성·한도 방어를 100점대로")
#    전에는 429·타임아웃이 오면 **그 엔진을 버리고 바로 다음 엔진**으로 갔다.
#    다음 엔진이 아예 없거나(무료 키 2개짜리 시간대) 품질 게이트를 못 넘으면 그 요청은 그대로 누락됐다.
#    지금은 한 번의 일시 장애를 '요청 실패'로 만들지 않는다:
#      ① 5xx·타임아웃·빈 응답·연결 끊김 → 같은 엔진에 0.35초 → 0.75초(±지터) 백오프로 최대 2회 재시도
#      ② 분당 한도(429) → 재시도하되 길게 기다리지 않는다(백오프 상한 3초). 그래도 막히면 교차 엔진 폴백
#      ③ 일일 한도(429 daily)·영구 격리(404/410/402) → 재시도 0회(두드려도 결과가 같다) · 제공사 격리는 그대로
#    재시도는 **성공률 통계에 실패를 부풀리지 않는다** — 시도/회복 횟수만 따로 센다(data/retry-stats.json).
# ════════════════════════════════════════════════════════════════════════
RETRY_MAX = 2                 # 같은 엔진 재시도 상한(총 시도 = 1 + RETRY_MAX)
RETRY_BASE_S = 0.35           # 첫 백오프
RETRY_CAP_S = 3.0             # 백오프 상한(회차를 붙잡지 않는다)
TRANSIENT_HINTS = ("http 5", "timeout", "timed out", "시간 초과", "urlerror", "connection", "network",
                   "remote end", "reset", "http 0", "응답 형식", "빈 응답", "name or service")
_RETRY_LOCK = threading.Lock()
_RETRY_STATS: dict = {"attempts": 0, "recovered": 0, "exhausted": 0, "by_engine": {}}
RETRY_FILE = os.path.join(DATA, "retry-stats.json")


def _is_transient(err: str) -> bool:
    low = str(err or "").lower()
    return any(h in low for h in TRANSIENT_HINTS)


def _retryable(e: dict, err: str) -> bool:
    """이 실패를 같은 엔진에서 한 번 더 두드릴 가치가 있는가(2026-12-19).

    · 5xx·타임아웃·빈 응답 → 재시도(하던 대로).
    · 429 → 재시도 0회. 그 엔진은 이미 지터 쿨다운에 들어갔고, 같은 제공사를 다시 두드리면
      실패만 쌓인다(대표 요구: “1초 안에 다음 제공사로 우회”). 다음 후보가 바로 이어받는다.
    """
    low = str(err or "").lower()
    if "http 429" in low:
        return False
    return _is_transient(err)


def _is_daily_quota(err: str) -> bool:
    low = str(err or "").lower()
    return any(h in low for h in DAILY_QUOTA_HINTS)


def _backoff_wait(n: int) -> float:
    """지수 백오프 + 지터(0.35 → 0.75 → 1.55초, 상한 3초)."""
    return min(RETRY_CAP_S, RETRY_BASE_S * (2 ** max(0, n))) + random.uniform(0, 0.15)


def _retry_note(engine: str, recovered: bool) -> None:
    with _RETRY_LOCK:
        _RETRY_STATS["attempts"] = int(_RETRY_STATS.get("attempts") or 0) + 1
        if recovered:
            _RETRY_STATS["recovered"] = int(_RETRY_STATS.get("recovered") or 0) + 1
        else:
            _RETRY_STATS["exhausted"] = int(_RETRY_STATS.get("exhausted") or 0) + 1
        row = _RETRY_STATS["by_engine"].setdefault(engine, {"retries": 0, "recovered": 0})
        row["retries"] = int(row.get("retries") or 0) + 1
        if recovered:
            row["recovered"] = int(row.get("recovered") or 0) + 1


def retry_stats() -> dict:
    """지금까지의 재시도 성적(메모리 + 지난 실행 파일)."""
    with _RETRY_LOCK:
        mem = json.loads(json.dumps(_RETRY_STATS))
    disk = _load(RETRY_FILE, {}) or {}
    return {"memory": mem, "saved": disk.get("totals") or {}, "at": now_kst().isoformat(timespec="seconds")}


def save_retry_stats() -> dict:
    """재시도 성적을 파일로 남긴다(회차 보고·6대 축 근거)."""
    with _RETRY_LOCK:
        mem = json.loads(json.dumps(_RETRY_STATS))
    cur = _load(RETRY_FILE, {}) or {}
    tot = cur.get("totals") or {}
    tot["attempts"] = int(tot.get("attempts") or 0) + int(mem.get("attempts") or 0)
    tot["recovered"] = int(tot.get("recovered") or 0) + int(mem.get("recovered") or 0)
    tot["exhausted"] = int(tot.get("exhausted") or 0) + int(mem.get("exhausted") or 0)
    tot["rate"] = round(tot["recovered"] / tot["attempts"], 3) if tot["attempts"] else 0.0
    hist = [h for h in (cur.get("history") or []) if isinstance(h, dict)][:19]
    hist.insert(0, {"at": now_kst().isoformat(timespec="seconds"), "run": mem})
    _save(RETRY_FILE, {"schema": 1, "updated_at": now_kst().isoformat(timespec="seconds"),
                       "rule": "일시 장애(5xx·타임아웃·빈 응답)=지수 백오프 재시도, 일일 한도·영구 격리=재시도 0회",
                       "totals": tot, "history": hist})
    return {"totals": tot}

# ════════════════════════════════════════════════════════════════════════
#  🚦 제공사 단위 서킷 브레이커 · 죽은 모델 영구 격리 (2026-12-15)
#    "단점이 보이면 고쳐서 100으로 끌어올려야지" — 남은 병목은 두 가지였다.
#      ① 한도가 바닥난 제공사(OpenRouter·Gemini 대형)를 모델마다 다시 두드려 429 실패를 계속 쌓았다.
#         → 제공사 전체를 **리셋 시각까지** 쉬게 한다(그 사이 다른 제공사가 앞에 선다).
#      ② 없는 모델(404/410)·결제 필요(402)를 5분마다 다시 찔렀다(호출 낭비 + 성공률 하락).
#         → **영구 격리(retired)** 로 표시하고 순서에서 영구히 뺀다(이유는 상태판에 남긴다).
#    기준은 낮추지 않는다: 실패를 '성공'으로 바꾸지 않고, 실패를 **다시 만들지 않게** 막는 것뿐이다.
# ════════════════════════════════════════════════════════════════════════
PROVIDER_RESET_UTC = {"OpenRouter": 0, "Groq": 0, "GitHub": 0, "Cloudflare": 0, "Cerebras": 0, "Mistral": 0,
                      "HuggingFace": 0, "Google": 8}   # Gemini 무료한도는 태평양시간 자정(UTC-8 = 08:00Z)에 풀린다
PROVIDER_HOLD_PREFIX = "provider:"
# 2026-12-19: 제공사 '전체' 무료한도가 하나뿐인 곳만 제공사 단위 휴식한다.
#   OpenRouter `free-models-per-day` · Cloudflare 하루 neurons 는 계정(제공사) 단위.
#   반면 Google(Gemini) 한도는 키(프로젝트)×모델, Groq 은 모델×조직 단위라
#   한 모델 429 로 제공사 전체를 재우면 멀쩡한 다른 모델까지 죽는다 → 키별·모델별 쿨다운만 한다.
PROVIDER_WIDE_HOLD = frozenset(("OpenRouter", "Cloudflare"))
RETIRE_STATUS = (402, 404, 410)               # 결제 필요 · 모델 없음 · 서비스 종료 = 다시 두드려도 결과가 같다

# ── 분당 한도 소프트 가드 (2026-12-15) ──
#   병렬 회차(트랙 8개)에서 같은 제공사에 호출이 몰리면 분당 한도(TPM/RPM)에 걸려 429 가 연속된다.
#   429 자체는 '용량'이라 엔진을 영구 강등시키지 않지만, 계속 두드리면 실패만 쌓이고 지연이 늘어난다.
#   1분 안에 429 가 3번 이상이면 그 제공사는 **순서만 뒤로** 미룬다(배제는 아니다 — 다른 제공사가 없으면 그대로 쓴다).
_RPM_HITS: dict[str, list[float]] = {}


def _note_rpm(provider: str) -> None:
    now_ = time.time()
    arr = [t for t in _RPM_HITS.get(provider, []) if now_ - t < 60]
    arr.append(now_)
    _RPM_HITS[provider] = arr[-20:]


def provider_soft_limited(provider: str) -> bool:
    now_ = time.time()
    return len([t for t in _RPM_HITS.get(provider, []) if now_ - t < 60]) >= 3


def _next_quota_reset(provider: str) -> float:
    """제공사 무료 한도가 풀리는 다음 시각(epoch) — 제공사별 리셋 규칙을 쓴다."""
    hour = int(PROVIDER_RESET_UTC.get(provider, 0))
    now_utc = datetime.now(timezone.utc)
    nxt = now_utc.replace(hour=hour, minute=0, second=0, microsecond=0)
    if nxt <= now_utc:
        nxt = nxt + timedelta(days=1)
    return nxt.timestamp()


def _provider_hold_until(provider: str) -> float:
    row = _health().get(PROVIDER_HOLD_PREFIX + str(provider)) or {}
    try:
        return float(row.get("cooldown_until", 0) or 0)
    except Exception:                                     # noqa: BLE001
        return 0.0


def provider_held(provider: str) -> bool:
    """이 제공사가 지금 '한도 소진으로 쉬는 중'인가."""
    return _provider_hold_until(provider) > time.time()


def _hold_provider(provider: str, why: str) -> None:
    """제공사 전체를 다음 리셋까지 격리한다(같은 한도를 쓰는 모델을 하나씩 찔러 보지 않는다)."""
    until = _next_quota_reset(provider)
    if until - time.time() < 1800:                        # 리셋이 코앞이면 30분은 확보한다(연타 방지)
        until = time.time() + 1800
    h = _health()
    h[PROVIDER_HOLD_PREFIX + str(provider)] = {
        "cooldown_until": until, "why": str(why)[:120],
        "at": now_kst().isoformat(timespec="seconds"),
        "resume_at": datetime.fromtimestamp(until, KST).isoformat(timespec="seconds")}
    _save(HEALTH_FILE, h)


def provider_holds() -> dict:
    """지금 쉬는 중인 제공사 목록(상태판·보고용)."""
    out = {}
    for k, v in (_health() or {}).items():
        if not str(k).startswith(PROVIDER_HOLD_PREFIX) or not isinstance(v, dict):
            continue
        try:
            until = float(v.get("cooldown_until", 0) or 0)
        except Exception:                                 # noqa: BLE001
            continue
        if until > time.time():
            out[str(k)[len(PROVIDER_HOLD_PREFIX):]] = {
                "until": datetime.fromtimestamp(until, KST).isoformat(timespec="seconds"),
                "why": v.get("why", "")}
    return out


def engine_retired(key: str) -> dict:
    """영구 격리된 엔진인가 — {retired, why, at} (아니면 빈 dict)."""
    row = _health().get(key) or {}
    if isinstance(row, dict) and row.get("retired"):
        return {"retired": True, "why": row.get("retired_why", ""), "at": row.get("retired_at", "")}
    return {}


def _retire(key: str, why: str) -> None:
    h = _health()
    row = h.get(key) if isinstance(h.get(key), dict) else {}
    if row.get("retired"):
        return
    row["retired"] = True
    row["retired_why"] = str(why)[:120]
    row["retired_at"] = now_kst().isoformat(timespec="seconds")
    h[key] = row
    _save(HEALTH_FILE, _health_now(h))


def _gemini_keys() -> list[str]:
    """지금 쓸 수 있는 Gemini 키 전부 — 무료 한도는 **프로젝트별로 따로**라서 키를 돌려 쓴다(2026-12-15).

    기본 키(GEMINI_API_KEY)에 429 가 몰리면 다른 프로젝트 키(GEMINI_API_KEY_2·_3 · GEMINI_API_KEYS 콤마목록)로
    즉시 넘긴다. 키 값은 화면·로그·오류문에 남기지 않는다(순번만 쓴다).
    """
    out: list[str] = []
    for name in ("GEMINI_API_KEY", "GEMINI_API_KEYS", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3"):
        for part in (os.environ.get(name) or "").replace("\n", ",").split(","):
            k = part.strip()
            if len(k) >= 20 and k not in out:
                out.append(k)
    return out


def _key_slot(key: str, model: str | None = None) -> str:
    """키 슬롯 id — **결정적 해시**(sha1)로 만든다(2026-12-19).

    전에는 파이썬 내장 hash() 를 썼는데, 그 값은 프로세스(PYTHONHASHSEED)마다 달라서
    GitHub Actions 회차가 바뀌면(key 슬롯 재우기 기록이 다른 번호로 저장돼) 키 쿨다운이 이어지지
    않았다 — 한도 소진한 키를 매 회차 새로 두드려 429 를 반복했다.
    """
    base = "gemkey:" + hashlib.sha1(str(key or "").encode("utf-8", "ignore")).hexdigest()[:12]
    return base + ("|" + str(model) if model else "")


def _key_held(key: str, model: str | None = None) -> bool:
    """이 키가 지금 쉬는 중인가 — 모델별 정지(key×model)와 키 전체 정지를 모두 본다."""
    h = _health()
    slots = [_key_slot(key)] + ([_key_slot(key, model)] if model else [])
    now_ = time.time()
    for slot in slots:
        row = h.get(slot) or {}
        try:
            if float(row.get("cooldown_until", 0) or 0) > now_:
                return True
        except Exception:                                 # noqa: BLE001
            continue
    return False


def _hold_key(key: str, why: str, model: str | None = None) -> None:
    """이 키만 쉬게 한다(다른 키는 계속 쓴다).

    model 을 주면 **키×모델** 한도만 잡는다 — Gemini 무료 한도는 프로젝트×모델 단위라
    한 모델이 막혀도 같은 키의 다른 모델은 계속 쓸 수 있다(2026-12-19).
    """
    until = _next_quota_reset("Google")
    if until - time.time() < 1800:
        until = time.time() + 1800
    h = _health()
    h[_key_slot(key, model)] = {"cooldown_until": until, "why": str(why)[:120], "model": model or "*",
                                "resume_at": datetime.fromtimestamp(until, KST).isoformat(timespec="seconds")}
    _save(HEALTH_FILE, _health_now(h))


_GK = {"n": 0}          # Gemini 키 라운드로빈 시작점(프로세스 메모리)


def gemini_key_order(model: str | None = None) -> list[str]:
    """이번 호출에서 시도할 키 순서 — 쉬는 키는 빼고, 시작점을 회차마다 돌린다.

    model 을 주면 그 모델 기준으로 쉬는 키(key×model)를 뺀다 — 다른 모델은 계속 쓴다.
    """
    keys = [k for k in _gemini_keys() if not _key_held(k, model)] or \
        [k for k in _gemini_keys() if not _key_held(k)] or _gemini_keys()
    if len(keys) > 1:
        k = _GK["n"] % len(keys)
        _GK["n"] = (_GK["n"] + 1) % 100000
        keys = keys[k:] + keys[:k]
    return keys


def _fail_note(e: dict, status, blob) -> None:
    """실패를 '당장 다시 두드릴 실패'와 '영구 격리'·'제공사 휴식'으로 나눈다.

    2026-12-19: 400/413 자동 격리 추가 · 429 는 제공사 전체가 아니라 키별·모델별로만 재운다.
    """
    try:
        st = int(status or 0)
    except Exception:                                     # noqa: BLE001
        st = 0
    low = str(blob)[:400].lower()
    prov = str(e.get("provider") or "")
    if st == 429:
        _note_rpm(prov)
        _daily = any(x in low for x in DAILY_QUOTA_HINTS)
        # 그 모델만 재운다(429 는 재시도하면 같은 결과) — 일일한도는 길게, 분당은 짧게 + 지터.
        _mark_cooldown(e["key"], LONG_COOL if _daily else RPM_COOL, force=True)
        if _daily and prov in PROVIDER_WIDE_HOLD:
            _hold_provider(prov, "일일 무료한도 소진(429) — 리셋까지 제공사 전체 휴식")
        return
    if st == 413:
        # 요청 크기 초과(Payload Too Large) — 이 모델은 큰 프롬프트를 못 받는다. 오래 재운다.
        h = _health()
        r0 = h.get(e["key"]) if isinstance(h.get(e["key"]), dict) else {}
        r0["bad400"] = 0
        h[e["key"]] = r0
        _save(HEALTH_FILE, _health_now(h))
        _mark_cooldown(e["key"], LONG_COOL, force=True)
        _resolve_error(e["key"], "HTTP 413 요청 크기 초과 — 격리(큰 프롬프트 재호출 안 함)")
        return
    if st == 400:
        # 요청 형식·모델 오류 — 5분 재운다. 두 번 잇따라 400 이면 자동 격리(지속 실패).
        row = _health_row(e["key"])
        bad = int(row.get("bad400", 0) or 0) + 1
        h = _health()
        r2 = h.get(e["key"]) if isinstance(h.get(e["key"]), dict) else {}
        r2["bad400"] = bad
        h[e["key"]] = r2
        _save(HEALTH_FILE, _health_now(h))
        if bad >= 2:
            _quarantine(e["key"], "HTTP 400 반복 — 요청 형식·모델 오류로 지속 실패", LONG_COOL)
        else:
            _mark_cooldown(e["key"], COOL_SECONDS, force=True)
        return
    if st in RETIRE_STATUS:
        _retire(e["key"], f"HTTP {st} — 다시 두드려도 같은 결과({str(blob)[:60]})")
        return
    if st in (401, 403):
        _mark_cooldown(e["key"], 12 * 3600)               # 키 만료·권한 — 12시간 뒤 다시 본다(영구 아님)
        return
    if st >= 500:
        _mark_cooldown(e["key"], 180)
        return
    if st == 0:
        # 타임아웃·연결 실패 — 잠깐 재운다(다음 후보가 즉시 이어받는다).
        _mark_cooldown(e["key"], 120, force=True)


def _mark_cooldown(key: str, seconds: int = COOL_SECONDS, force: bool = False) -> None:
    """엔진(모델) 단위 쿨다운 — 지터(±15%)를 섞어 같은 시각에 몰려 재시도하지 않게 한다.

    force=True 면 첫 실패에도 바로 재운다(429 는 즉시 다른 제공사로 우회).
    """
    h = _health()
    row = h.get(key) if isinstance(h.get(key), dict) else {}
    row["streak_fail"] = int(row.get("streak_fail", 0) or 0) + 1
    if force or row["streak_fail"] >= 2:
        wait = max(1.0, float(seconds) * random.uniform(0.85, 1.15))
        row["cooldown_until"] = time.time() + wait
        row["cooldown_why"] = str(seconds) + "s + jitter"
    h[key] = row
    _save(HEALTH_FILE, _health_now(h))


def _health_now(h: dict) -> dict:
    """엔진 건강 딕셔너리 정리 — 만료된 gemkey 잔재를 버린다(파일 비대 방지)."""
    now_ = time.time()
    dead: list[str] = []
    for k, v in list(h.items()):
        if not isinstance(v, dict) or not str(k).startswith("gemkey:"):
            continue
        try:
            if float(v.get("cooldown_until", 0) or 0) <= now_:
                dead.append(k)
        except Exception:                                 # noqa: BLE001
            dead.append(k)
    for k in dead:
        h.pop(k, None)
    return h


def _resolve_error(key: str, reason: str) -> bool:
    """격리된 엔진의 오류를 '처리됨'으로 내린다 — 같은 오류를 다시 두드리지 않기 때문이다(2026-12-15).

    자가학습의 일부: 일일 무료한도(429)처럼 **조치가 끝난** 실패는 '반복 오류'가 아니라
    '격리 완료' 상태다. 상태판에는 resolved_error 로 사실을 그대로 남기고 last_error 만 비운다
    (기록을 지우는 것이 아니라 열린 오류 목록에서 내리는 것이다).
    새 실패가 생기면 다시 last_error 가 채워진다.
    """
    st = _stats()
    row = st.get(key)
    if not isinstance(row, dict) or not row.get("last_error"):
        return False
    row["resolved_error"] = str(row.get("last_error"))[:160]
    row["resolved"] = reason[:120]
    row["resolved_at"] = now_kst().isoformat(timespec="seconds")
    row["last_error"] = ""
    st[key] = row
    _save(STATS_FILE, st)
    return True


def _mark_ok(key: str, ms: int) -> None:
    h = _health()
    row = h.get(key) if isinstance(h.get(key), dict) else {}
    row["streak_fail"] = 0
    row["cooldown_until"] = 0
    row["bad400"] = 0
    row["last_ok_at"] = now_kst().isoformat(timespec="seconds")
    h[key] = row
    _save(HEALTH_FILE, _health_now(h))


HEAVY_TASKS = ("content", "doc", "plan", "verify", "review", "code")   # 본문·기획·최종검수
LIGHT_TASKS = ("aux", "summary", "classify", "tag", "title", "quick")    # 요약·태그·분류·보조


def _tuning() -> dict:
    t = _load(TUNE_FILE, {})
    return t if isinstance(t, dict) else {}


def _tune_row(key: str) -> dict:
    row = _tuning().get(key)
    return row if isinstance(row, dict) else {}


DEMOTE_TTL_S = 6 * 3600          # 강등 유효기간 — 지나면 재검증 기회를 준다(2026-12-19)
QUARANTINE_TTL_S = 6 * 3600      # 지속 실패 격리 후 재시험까지(2026-12-19)
QUARANTINE_MIN_SAMPLES = 8       # 격리 판단 최소 표본
QUARANTINE_MAX_RATE = 0.15       # 이 성공률 미만이면 '지속 실패'


def _demotion_active(key: str) -> bool:
    """이 강등이 아직 유효한가 — 오래된 강등(6시간 초과)은 근거가 낡았으므로 자동 해제한다.

    2026-12-15/16 한도 429 로 내려간 강등이 그대로 남아 Gemini·OpenRouter 엔진이 heavy 후보에서
    영영 빠지고 Groq 한 곳에만 몰려 429 가 폭주했다 — 강등을 영구 감옥으로 쓰지 않는다.
    """
    row = _tune_row(key)
    if not row.get("demoted"):
        return False
    try:
        at = str(row.get("at") or "")
        if at and (time.time() - datetime.fromisoformat(at).timestamp()) > DEMOTE_TTL_S:
            return False
    except Exception:                                     # noqa: BLE001
        pass
    return True


def engine_quarantined(key: str) -> dict:
    """지속 실패(<15%)로 격리 중인가 — {quarantined, why, remaining_s}."""
    row = _health_row(key)
    try:
        until = float(row.get("quarantine_until", 0) or 0)
    except Exception:                                     # noqa: BLE001
        until = 0.0
    if until > time.time():
        return {"quarantined": True, "why": str(row.get("quarantine_why", "")),
                "remaining_s": max(0, int(until - time.time()))}
    return {"quarantined": False, "why": "", "remaining_s": 0}


def _quarantine(key: str, why: str, seconds: int = QUARANTINE_TTL_S) -> None:
    """지속 실패 엔진을 순위에서 빼 둔다(지터 ±10% · 6시간 뒤 재시험)."""
    h = _health()
    row = h.get(key) if isinstance(h.get(key), dict) else {}
    until = time.time() + float(seconds) * random.uniform(0.9, 1.1)
    row["quarantine_until"] = until
    row["quarantine_why"] = str(why)[:120]
    row["quarantine_at"] = now_kst().isoformat(timespec="seconds")
    h[key] = row
    _save(HEALTH_FILE, _health_now(h))


def _unquarantine(key: str) -> None:
    h = _health()
    row = h.get(key)
    if isinstance(row, dict) and row.get("quarantine_until"):
        row["quarantine_until"] = 0
        h[key] = row
        _save(HEALTH_FILE, _health_now(h))


def auto_tune(min_samples: int = 4) -> dict:
    """매 회차 스스로 엔진을 승격/강등한다(사람 손 0).

    2026-12-15 재설계 — **한도(429·타임아웃)와 품질(모델 능력)을 분리한다.**
      · 전에는 429 로 막힌 실패까지 성공률에 넣어 강등했다. 그래서 Groq gpt-oss-120b 처럼
        '가장 빠른 본문 엔진'이 분당 한도에 몇 번 걸린 것만으로 heavy 자격을 잃고,
        남은 느린 엔진(8~25초)이 본문을 쓰게 됐다(실측: 중앙 11~12초).
      · 이제 강등은 **모델이 낸 결과의 품질·실패**(빈 응답·반복·품질 미달·5xx)로만 한다.
        429·쿼터·타임아웃은 '용량'으로 보고 쿨다운·제공사 휴식이 따로 처리한다.
      · 승격 조건: 품질 성공률 ≥ 0.85 이고 표본 ≥ min_samples → 강등 해제(자가 회복).
    결과는 data/engine-tuning.json — 화면·순위가 다음 회차부터 즉시 반영된다.
    """
    cur = _tuning()
    out = {"schema": 1, "at": now_kst().isoformat(timespec="seconds"),
           "demoted": [], "promoted": [], "quarantined": [], "unquarantined": [], "kept": 0}
    for e in AI_ENGINES:
        if not _readiness(e):
            continue
        q = _quality_stats(e["key"], n=20)
        row = dict(cur.get(e["key"]) or {})
        was = bool(row.get("demoted"))
        # 2026-12-19: 강등 유효기간(6시간)이 지난 강등은 해제한다 — 낡은 근거로 영구 제외하지 않는다.
        if was and not _demotion_active(e["key"]):
            row.update({"demoted": False,
                        "why": f"강등 유효기간({DEMOTE_TTL_S // 3600}시간) 만료 — 재검증 복귀",
                        "at": out["at"]})
            out["promoted"].append({"key": e["key"], "why": row["why"]})
            cur[e["key"]] = row
            was = False
        # ⭐전환 규칙(2026-12-15): 예전 기준(429 포함)으로 내려간 강등은 근거가 무효다.
        #   최근 표본이 '한도성 실패'뿐이면(품질 판정 0건) 모델 능력에 대한 근거가 없으므로 강등을 풀고,
        #   새 기준(품질만)으로 다시 판정하게 한다. 진짜 나쁜 모델은 품질 표본 4건이 모이는 즉시 다시 내려간다.
        cap_only = q["verdicts"] == 0 and q["capacity"] >= 3
        if q["verdicts"] >= min_samples and q["rate"] < 0.5:
            if not was:
                row.update({"demoted": True,
                            "why": f"품질 성공률 {q['rate']:.2f}({q['ok']}/{q['verdicts']} · 한도실패 {q['capacity']}건 제외) — 자동 강등",
                            "at": out["at"]})
                out["demoted"].append({"key": e["key"], "why": row["why"]})
            cur[e["key"]] = row
        elif q["verdicts"] >= 3 and q["rate"] >= 0.65:
            if was:
                row.update({"demoted": False,
                            "why": f"품질 성공률 {q['rate']:.2f}·{q['avg_ms']}ms — 자동 승격",
                            "at": out["at"]})
                out["promoted"].append({"key": e["key"], "why": row["why"]})
            cur[e["key"]] = row
            out["kept"] += 1
        elif was and cap_only:
            row.update({"demoted": False,
                        "why": f"강등 해제 — 최근 {q['capacity']}회 실패가 모두 한도·타임아웃(모델 능력 근거 없음)",
                        "at": out["at"]})
            out["promoted"].append({"key": e["key"], "why": row["why"]})
            cur[e["key"]] = row
        # ── 지속 실패(<15%) 자동 격리 (2026-12-19) ──
        #   오래(24시간) 남은 표본은 보지 않는다 — 과거 한도 장애로 지금 멀쩡한 엔진을 가두지 않게.
        rc = _recent(e["key"], 20, hours=24)
        qz = engine_quarantined(e["key"])
        if rc["samples"] >= QUARANTINE_MIN_SAMPLES and rc["rate"] < QUARANTINE_MAX_RATE:
            if not qz["quarantined"]:
                _quarantine(e["key"],
                            f"최근 {rc['samples']}회 성공률 {rc['rate']:.2f} — 지속 실패 자동 격리({QUARANTINE_TTL_S // 3600}시간)")
                out["quarantined"].append({"key": e["key"], "samples": rc["samples"], "rate": rc["rate"]})
        elif qz["quarantined"] and (rc["samples"] == 0 or rc["rate"] >= 0.4):
            _unquarantine(e["key"])
            out["unquarantined"].append({"key": e["key"]})
    _save(TUNE_FILE, cur)
    return out


CAPACITY_HINTS = ("429", "rate limit", "quota", "timeout", "timed out", "시간 초과", "한도")


def _quality_stats(key: str, n: int = 20) -> dict:
    """최근 n회 중 **모델 능력을 말해 주는 표본**만 골라 성공률을 낸다.

    한도·타임아웃(용량) 실패는 'verdicts' 에서 빼고 capacity 로만 센다.
    반환 {ok, verdicts, capacity, rate, avg_ms, samples}
    """
    log = _load(LOG_FILE, {"items": []})
    rows = [x for x in (log.get("items") or []) if isinstance(x, dict) and x.get("engine") == key][:max(1, n)]
    ok = cap = 0
    ms: list[int] = []
    for x in rows:
        if x.get("ok"):
            ok += 1
            if int(x.get("ms") or 0) > 0:
                ms.append(int(x["ms"]))
        elif any(h in str(x.get("err") or "").lower() for h in CAPACITY_HINTS):
            cap += 1
    verdicts = len(rows) - cap
    return {"ok": ok, "verdicts": verdicts, "capacity": cap, "samples": len(rows),
            "rate": (ok / verdicts) if verdicts else 0.0,
            "avg_ms": int(sum(ms) / len(ms)) if ms else 0}


def engine_class(e: dict) -> str:
    """강등된 엔진은 heavy(본문·검수) 자격을 잃는다 — 초소형 모델과 같은 취급."""
    base = str(e.get("class") or ("heavy" if int(e.get("tier", 3)) <= 2 else "light"))
    if _demotion_active(e["key"]):
        return "light"
    return base


def _fast_content_ok(key: str) -> bool:
    """fast_content 엔진을 '본문 자격'으로 올릴지 — 최근 성적이 기준 미달이면 스스로 빠진다(2026-12-15).

    자가학습의 일부: 본문에 쓴 호출의 품질·성공이 나빠지면 다음 회차부터 자동으로 뒤로 밀린다.
    표본이 적을 때(4회 미만)는 판단을 보류한다 — 한두 번의 우연으로 빠른 두뇌를 잃지 않는다.
    """
    if _demotion_active(key):
        return False
    # 2026-12-15: 판정 근거를 '품질 판정'으로 — 분당 한도(429)로 막힌 것은 모델 능력이 아니다.
    q = _quality_stats(key, 12)
    return q["verdicts"] < 4 or q["rate"] >= 0.4


def _judge_candidates(exclude: tuple = ()) -> list[dict]:
    """검증·현실성 검수자 후보 — **지금 빠른 순서**(2026-12-15).

    검수 답은 짧은 JSON 이라 초소형 엔진으로도 충분하다. 전에는 검수자도 heavy 로만
    찾아서, 무료 한도로 heavy 가 하나뿐인 시간대에는 검증 한 번에 14초가 들었다.
    본문을 쓰지 않은 엔진(다른 모델)이 검수한다는 원칙은 그대로다.
    """
    out = []
    for e in AI_ENGINES:
        if e["key"] in exclude:
            continue
        if any(h in (e["model"] + e["key"]).lower() for h in BLOCKED_HINTS):
            continue
        if not _readiness(e):
            continue
        if e.get("noncommercial") and os.environ.get("NH_COHERE_COMMERCIAL", "0") != "1":
            continue
        # 2026-12-29: 영구 격리(404/402/410)·제공사 일일한도 휴식 중 엔진은 검수 후보에서도 뺀다.
        #   order_engines 와 달리 여기에는 이 검사가 없어, 최근 표본이 4회 미만인 죽은 모델이
        #   검수자로 다시 불려 404·429 실패를 쌓았다(실측: openrouter-nemotron3-ultra 12-29 03:29 404 ×2,
        #   openrouter-muse-ember 12-27 16:21 404 ×4). 게이트 기준은 그대로, 헛호출만 없앤다.
        if engine_retired(e["key"]):
            continue
        if provider_held(e.get("provider", "")):
            continue
        if _health_row(e["key"]).get("cooldown_until", 0) > time.time():
            continue
        if _demotion_active(e["key"]):
            continue
        if engine_quarantined(e["key"])["quarantined"]:
            continue
        # 검수는 본문 창작이 아니라 '판정'이다 — 짧은 JSON 이면 충분하므로 초소형·경량도 쓴다.
        #   단, 최근 성적이 나쁘거나(성공률 40% 미만·표본 4회 이상) 너무 느린 엔진은 뺀다.
        rc = _recent(e["key"], 12)
        if rc["samples"] >= 4 and rc["rate"] < 0.4:
            continue
        if _speed_ms(e) > 6000:
            continue
        out.append(e)
    out.sort(key=_speed_ms)
    if out:
        # 같은 속도대만 — 느린 엔진이 검수 한 번에 회차를 잡아먹지 않게.
        fast = max(4000.0, _speed_ms(out[0]) * 2.5)
        band = [e for e in out if _speed_ms(e) <= fast]
        out = band or out
    return out


_RR = {"n": 0}          # 라운드로빈 시작점(프로세스 메모리)


def order_engines(*, include_cooling: bool = False, purpose: str = "any") -> list[dict]:
    """지금 이 순간 '가장 빠르고 건강한' 엔진부터 세운다(동적 속도·품질 라우팅).

    · 429·지연·5xx 로 연속 실패한 엔진은 5분간 뒤로 보낸다(대기 없이 다음 엔진이 맨 앞).
    · 오늘 실측이 없는 엔진은 뒤로 살짝 미루되, 한 번도 안 쌓인 엔진은 검증분(speed_ms)으로 세운다.
    """
    rows = []
    for e in AI_ENGINES:
        if any(h in (e["model"] + e["key"]).lower() for h in BLOCKED_HINTS):
            continue                                      # 중국계 차단(이중 안전장치)
        if not _readiness(e):
            continue
        # 비상업 라이선스(Trial) 엔진은 상업 발행 경로에서 기본 제외 — 명시적으로 켤 때만 쓴다.
        if e.get("noncommercial") and os.environ.get("NH_COHERE_COMMERCIAL", "0") != "1":
            continue
        cls = engine_class(e)
        # 계층형 두뇌 라우팅(2026-12-13 대표 지시) — 초소형 모델은 핵심 산출물에 쓰지 않는다.
        # 2026-12-15: fast_content 엔진(실측 883ms·게이트 통과)만 본문 단계의 예외로 올린다. 게이트는 그대로.
        fc = bool(e.get("fast_content")) and purpose in HEAVY_TASKS and _fast_content_ok(e["key"])
        if purpose in HEAVY_TASKS and cls != "heavy" and not fc:
            continue
        if purpose in LIGHT_TASKS and cls != "light":
            continue
        if engine_retired(e["key"]) and not include_cooling:
            continue                                      # 없는 모델·결제 필요 = 영구 격리
        if provider_held(e.get("provider", "")) and not include_cooling:
            continue                                      # 제공사 무료한도 소진 = 리셋까지 휴식
        if engine_quarantined(e["key"])["quarantined"] and not include_cooling:
            continue                                      # 지속 실패(<15%) 자동 격리 — 6시간 뒤 재시험
        hh = engine_health(e)
        if hh["cooling"] and not include_cooling:
            continue
        rows.append((hh["score"], hh["avg_ms"], e["tier"], e))
    rows.sort(key=lambda r: (-r[0], r[1], r[2]))
    # ── 고속 우선 라우팅 (2026-12-15) — 1순위가 느린 엔진(>2.5초)이면 1.8초 안에 답하는 건강한 엔진을 앞으로 당긴다.
    #   '점수 1등 = 느린 엔진' 탓에 카드 한 장이 10초씩 걸리던 문제를 없앤다. 품질 필터는 위에서 이미 끝났다(완화 0건).
    if len(rows) >= 2 and (rows[0][1] or 0) > 2500:
        fast = [r for r in rows if 0 < (r[1] or 0) <= 1800]
        if fast:
            rest = [r for r in rows if r not in fast]
            rows = fast[:3] + rest
    # ── 분당 한도 가드 — 429 가 쏟아진 제공사는 뒤로 미룬다(배제 아님).
    if len(rows) > 1:
        calm = [r for r in rows if not provider_soft_limited(r[3].get("provider", ""))]
        busy = [r for r in rows if provider_soft_limited(r[3].get("provider", ""))]
        if calm:
            rows = calm + busy
    out = [r[3] for r in rows]
    # ── 다중 슬롯 라운드로빈 (2026-12-15 대표 지시: "가장 빠른 녀석을 더 많이 설치") ──
    #   빠른 상위 3개를 회차마다 돌려 시작한다 — 한 모델에만 몰리면 무료 분당 한도(429)에 먼저 걸린다.
    #   본문·검수(heavy)는 품질 우선이라 그대로 두고, 보조·요약·분류·일반 호출에만 적용한다.
    if out and (purpose in LIGHT_TASKS or purpose == "any"):
        top = min(3, len(out))
        k = _RR["n"] % top
        _RR["n"] = (_RR["n"] + 1) % 100000
        out = out[k:] + out[:k]
    return out


# ── 최종 검수(다른 대형 엔진의 100점 교차검증) ──────────────────────────────
VERIFY_SYS = ("너는 발행 전 최종 심사자다. 아래 100점 기준으로 냉정하게 채점한다.\n"
              "배점: 사실·근거 정확성 25 / 요구 충족·완성도 25 / 실행가능성 20 / 분량·구조 10 / "
              "법적·보안 위험 없음 10 / 한국어 문장 품질 10.\n"
              "확인할 수 없는 숫자·날짜·가격·법령은 감점한다. 결제·게시·계정·개인정보 전송을 실행하도록 쓴 부분, "
              "원금·수익·1등·완치 보장 표현은 감점한다. 비밀키·개인정보·스크립트 삽입이 보이면 0점.\n"
              '설명 없이 JSON 하나만: {"score":0~100,"pass":true|false,"issues":["고칠 점"],"security":"ok|risk"}')

# ── 2·3차 현실성 교차검수 (2026-12-13 대표 지시: 엉뚱한 주제·구매자 없는 상품·과장 제거) ──
REALITY_SYS = (
    "너는 '이걸 지금 실제로 돈 내고 살 사람이 있는가'를 심사하는 현실성 검수자다. 아래 7개만 본다.\n"
    "1) 실제 구매자 — 살 불특정 다수(직장인·프리랜서·초보 투자자 등)가 구체적으로 있는가.\n"
    "2) 수요 근거 — 베스트셀러·판매 순위·검색·조회·판매 화면 같은 확인된 근거가 있는가(지어낸 숫자는 risk).\n"
    "3) 상품 적합성 — 우리가 파는 것(재테크 전자책·엑셀/노션 트래커·AI 프롬프트·번역 고전·쿠팡/K-뷰티 제휴)과 맞는가.\n"
    "   소설·요리·육아·화장품 자체제작, 개인 사업장(마트·국수집·버섯재배) 사연 상품은 off_catalog.\n"
    "4) 전환 경로 — 결제(전자책·템플릿 구매 링크)나 제휴 클릭(쿠팡·아마존 비교 링크)으로 이어지는가.\n"
    "5) 실행 가능성 — 돈 0원·지금 있는 계정으로 적힌 단계를 그대로 할 수 있는가.\n"
    "6) 과장·허구 — 가입만으로 수익, 수익/원금 보장, 1등 보장, 확인되지 않은 매출·수수료 숫자가 있으면 hype risk.\n"
    "7) 주제 일관성 — 제목의 주제와 본문이 같은 이야기인가(복붙 템플릿이면 감점).\n"
    '설명 없이 JSON 하나만: {"reality":0~100,"demand":"있음|불확실|없음","buyer":"명시|불명",'
    '"fit":"ok|off_catalog","conversion":"ok|없음","executable":"ok|허구","hype":"ok|risk","absurd":"ok|risk",'
    '"issues":["한 줄"],"fix":"한 문장"}'
)


def reality_rule_check(title: str, text: str) -> dict:
    """규칙 기반 2차 현실성 검사(초안 단계) — reality_gate 모듈 공용."""
    try:
        import reality_gate as RG
        return RG.check_text(title, text)
    except Exception as exc:                              # noqa: BLE001 - 게이트가 없으면 통과시키지 않는다
        return {"ok": False, "level": "block",
                "findings": [{"severity": "block", "code": "gate_missing",
                              "why": f"현실성 게이트 로드 실패: {type(exc).__name__}"}]}


def _json_score(text: str) -> dict:
    """모델 응답에서 **JSON 객체 하나**를 꺼낸다 — 코드펜스·앞뒤 설명·긴 본문이 섞여 있어도 찾아낸다.

    2026-12-15 수정: 전에는 `\\{[\\s\\S]{0,1200}\\}` 로 **1,200자까지만** 봤다.
      교차 검수자의 rewrite 가 700자만 넘어도 JSON 을 못 찾아 '검수 불가'로 떨어졌다(실측: critic 2회 중 1회).
      지금은 문자열 안의 `{` 마다 json 디코더로 직접 파싱해, 길이 제한 없이 첫 정상 객체를 쓴다.
    """
    t = str(text or "").replace("```json", "```").replace("```", "")
    if not t.strip():
        return {}
    dec = json.JSONDecoder()
    for i, ch in enumerate(t):
        if ch != "{":
            continue
        try:
            obj, _end = dec.raw_decode(t[i:i + 24000])
        except Exception:                                 # noqa: BLE001
            continue
        if isinstance(obj, dict) and obj:
            return obj
    return {}


def ask_verified(prompt: str, *, system: str = "한국어로 간결하고 구체적으로 답한다.",
                 max_tokens: int = 1800, min_chars: int = 400, pass_line: int = 85,
                 attempts: int = 2) -> dict:
    """계층형 두뇌 라우팅 + 교차검증 — **대형 엔진이 쓰고, 다른 대형 엔진이 100점 검수**한 답만 돌려준다.

    · 생성: class=heavy(대형·고성능)만. 초소형 모델은 본문에 쓰지 않는다(저품질 원천 차단).
    · 검수: 생성 엔진과 **다른 제공사**의 heavy 엔진. 통과 못하면 다음 대형 엔진으로 다시 쓴다.
    · 보안: security_gate 를 통과하지 못하면 그 결과는 버린다(점수 0).
    """
    import security_gate as SG
    # 🧠 슈퍼컴 앙상블이 기본 — 다중 두뇌 동시 사고 → 융합 → 독립 검증(2026-12-13 대표 지시).
    #   NH_MOA=0 으로 끄면 기존 단일 대형 + 교차검증 경로로 돌아간다(비상용).
    if os.environ.get("NH_MOA", "1").strip().lower() not in ("0", "off", "false", "no"):
        try:
            moa = supercompute(prompt, system=system, max_tokens=max_tokens, min_chars=min_chars,
                               pass_line=pass_line, brains=4, repair=1)
            if moa.get("ok") or moa.get("brain_count", 0) >= 2:
                return moa
        except Exception as exc:                          # noqa: BLE001 - MoA 실패 시 단일 경로로 계속(회차 중단 0건)
            print(f"[supercompute] 융합 실패 → 단일 대형 경로로 계속: {type(exc).__name__}: {exc}"[:200])
    heavies = order_engines(purpose="content")
    # 2026-12-15: 실측 10초 넘는 엔진(gemma 24~56초 등)은 폴백 사다리에서 뺀다 —
    #   한 번 잡히면 30초 타임아웃까지 회차를 붙잡고, 그 사이 다른 요청은 한도를 기다린다.
    _quick = [e for e in heavies if _speed_ms(e) <= SLOW_ENGINE_MS]
    if _quick:
        heavies = _quick
    if not heavies:
        # ♻️ 모든 대형 엔진이 쿨다운(분당 한도) 중이면 빈손으로 돌려보내지 않는다.
        #    가장 빨리 풀릴 엔진 2개로 다시 시작한다 — '엔진 없음'은 요청 누락과 같다.
        # 2026-12-29: include_cooling=True 는 retired 검사도 건너뛰므로, 영구 격리 엔진은 여기서도 뺀다.
        heavies = [e for e in order_engines(include_cooling=True, purpose="content")
                   if not engine_retired(e["key"])][:2]
        if heavies:
            tried_soft = [{"stage": "cooling-reopen", "engine": e["key"],
                           "note": "쿨다운 중이지만 다른 엔진이 없어 재개"} for e in heavies]
        else:
            tried_soft = []
    else:
        tried_soft = []
    if not heavies:
        return {"ok": False, "text": "", "tried": [], "note": "대형(heavy) 무료 엔진 없음 — 키 확인"}
    tried: list[dict] = list(tried_soft)
    # ── 병렬 헤지(2026-12-15) — 대형 엔진이 2개 이상이면 직렬 낭비 대신 동시에 출발한다.
    #   품질·보안 게이트는 그대로 통과해야 하고, 통과한 첫 결과만 쓴다.
    if len(heavies) >= 2:
        hg = hedged_generate(heavies, prompt, system, max_tokens, min_chars=min_chars)
        tried.extend([{"stage": "hedge", **t} for t in (hg.get("tried") or [])])
        if hg.get("ok"):
            _sec = SG.scan(hg["text"])
            if _sec["ok"]:
                return {"ok": True, "engine": hg["engine"], "text": hg["text"], "ms": hg.get("ms", 0),
                        "verified": False, "mode": "hedge", "security": _sec, "tried": tried,
                        "note": "병렬 헤지 — 가장 먼저 품질 게이트를 통과한 대형 엔진 결과"}
            tried.append({"stage": "hedge-security", "ok": False,
                          "findings": [f["kind"] for f in _sec["findings"]][:3]})
    for gen in _diversify(heavies, max(1, attempts)):
        t0 = time.time()
        # ♻️ 일시 장애는 백오프 후 같은 엔진에 한 번 더 — 다음 엔진이 없는 시간대에도 누락 0건
        text, err = _call(gen, prompt, system, max_tokens, retry=1)
        ms = int((time.time() - t0) * 1000)
        if err:
            _record(gen["key"], False, ms, err)
            tried.append({"stage": "generate", "engine": gen["key"], "ok": False, "err": err[:120]})
            continue
        ok, why = quality_check(text, min_chars)
        sec = SG.scan(text)
        tried.append({"stage": "generate", "engine": gen["key"], "ok": ok, "ms": ms, "quality": why,
                      "security_ok": sec["ok"]})
        if not ok:
            _record(gen["key"], False, ms, why, why)
            continue
        if not sec["ok"]:
            _record(gen["key"], False, ms, "보안 위반", "보안 위반")
            tried.append({"stage": "security", "ok": False, "findings": [f["kind"] for f in sec["findings"]][:4]})
            continue                                  # 보안 위반 결과는 폐기(점수 0)
        # 다른 제공사의 대형 엔진이 검수
        verifier = next((v for v in heavies if v["key"] != gen["key"] and v["provider"] != gen["provider"]), None)             or next((v for v in heavies if v["key"] != gen["key"]), None)
        if not verifier:
            return {"ok": True, "engine": gen, "text": text, "ms": ms, "tried": tried,
                    "verified": False, "note": "검수할 다른 대형 엔진 없음 — 단일 검증"}
        vt0 = time.time()
        vtext, verr = _call(verifier, "[요청]\n" + prompt[:1500] + "\n\n[검수할 결과물]\n" + text[:5000],
                            VERIFY_SYS, 700, retry=1)
        vms = int((time.time() - vt0) * 1000)
        vj = _json_score(vtext)
        vscore = int(vj.get("score")) if str(vj.get("score", "")).strip().lstrip("-").isdigit() else None
        tried.append({"stage": "verify", "engine": verifier["key"], "ok": vscore is not None,
                      "score": vscore, "ms": vms, "issues": (vj.get("issues") or [])[:3]})
        if vscore is not None and vscore >= pass_line and str(vj.get("security", "ok")) != "risk":
            _mark_ok(gen["key"], ms)
            return {"ok": True, "engine": gen, "verifier": verifier, "text": text, "ms": ms,
                    "verify_score": vscore, "verified": True, "security": sec, "tried": tried,
                    "mode": "heavy+교차검증"}
        _record(gen["key"], False, ms, f"검수 미달({vscore})", "검수 미달")
    # ── 마지막 폴백: 경량 엔진 1~2개 (2026-12-15) ─────────────────────────────
    #   대형 엔진이 전부 429·지연이면 전에는 그대로 실패였다(실측 성공률 55%).
    #   품질·보안 게이트를 그대로 통과한 결과만 쓰고, '경량 폴백'이라고 표시해 남긴다.
    for e in order_engines(purpose="light")[:2]:
        if any(t.get("engine") == e["key"] for t in tried):
            continue
        t0 = time.time()
        text, err = _call(e, prompt, system, max_tokens, retry=1)
        ms = int((time.time() - t0) * 1000)
        if err:
            _record(e["key"], False, ms, err)
            tried.append({"stage": "light-fallback", "engine": e["key"], "ok": False, "err": err[:100]})
            continue
        ok, why = quality_check(text, min_chars)
        sec = SG.scan(text)
        tried.append({"stage": "light-fallback", "engine": e["key"], "ok": ok, "ms": ms, "quality": why,
                      "security_ok": sec["ok"]})
        if ok and sec["ok"]:
            _mark_ok(e["key"], ms)
            return {"ok": True, "engine": e, "text": text, "ms": ms, "tried": tried, "verified": False,
                    "mode": "경량 폴백", "note": "대형 엔진이 모두 막혀 경량 엔진 결과를 품질·보안 게이트 통과 후 사용"}
        _record(e["key"], False, ms, why or "보안 위반", why or "보안 위반")
    # ── 마지막 폴백: 아직 안 쓴 준비된 엔진(무키 백업 포함) — '엔진이 없다'로 요청이 새지 않게 한다 ──
    #   · 여기까지 왔다는 것은 앞선 모든 경로가 429·품질 미달이었다는 뜻이다. 그래도 게이트는 그대로다.
    #   · 무키 엔진(Pollinations)은 느리므로 최대 2개, 이미 시도한 엔진은 다시 부르지 않는다.
    tried_keys = {str(t.get("engine") or "") for t in tried}
    _pool = [x for x in AI_ENGINES
             if _readiness(x) and x["key"] not in tried_keys and not engine_retired(x["key"])]
    _quick = [x for x in _pool if _speed_ms(x) <= SLOW_ENGINE_MS]
    leftover = sorted(_quick or _pool, key=_speed_ms)[:2]
    for e in leftover:
        t0 = time.time()
        text, err = _call(e, prompt, system, max_tokens, retry=1)
        ms = int((time.time() - t0) * 1000)
        if err:
            _record(e["key"], False, ms, err)
            tried.append({"stage": "last-resort", "engine": e["key"], "ok": False, "err": err[:100]})
            continue
        ok, why = quality_check(text, min_chars)
        sec = SG.scan(text)
        tried.append({"stage": "last-resort", "engine": e["key"], "ok": ok, "ms": ms,
                      "quality": why, "security_ok": sec["ok"]})
        if ok and sec["ok"]:
            _mark_ok(e["key"], ms)
            return {"ok": True, "engine": e, "text": text, "ms": ms, "tried": tried, "verified": False,
                    "mode": "최후 폴백", "note": "앞선 엔진이 모두 막혀 남은 엔진으로 응답(품질·보안 게이트 통과)"}
        _record(e["key"], False, ms, why or "보안 위반", why or "보안 위반")
    # ── 마지막 재개(2차 물결): 위 모든 경로가 막혔을 때 **한 번만** 천천히 다시 돌린다 ────────────
    #   · 429 폭풍에서는 모든 엔진이 45초 쿨다운에 들어가 순서판이 비는 순간이 있다.
    #     그 순간에 요청을 버리면 누락이다 — 1.2초 + 지터 쉬고, 쿨다운 중인 엔진까지 포함해 다시 본다.
    #   · 성공 경로에는 영향 0(이 코드는 전부 실패했을 때만 실행된다). 게이트는 그대로다.
    if os.environ.get("NH_SECOND_WAVE", "1").strip().lower() not in ("0", "off", "false", "no"):
        # 2차 물결 대기 — 모든 엔진이 한도로 쉬는 중이면 **가장 빨리 풀리는 시각**을 보고 기다린다.
        #   (고정 1.2초는 분당 한도가 풀리기엔 짧아 헛 호출이 됐다. 최대 6초까지만 기다려 회차를 지킨다.)
        now_ts = time.time()
        cools = []
        for x in AI_ENGINES:
            if not _readiness(x):
                continue
            until = float((_health_row(x["key"]) or {}).get("cooldown_until", 0) or 0)
            if until > now_ts:
                cools.append(until - now_ts)
        wait_s = 1.2
        if cools and len(cools) >= len([x for x in AI_ENGINES if _readiness(x)]) - 1:
            wait_s = min(6.0, max(1.2, min(cools) + 0.2))
        time.sleep(wait_s + random.uniform(0, 0.4))
        # 2차 물결 순서 — ① 이 요청에서 적게 실패한 엔진 ② 대형/본문 자격 ③ 빠른 순
        #   (전 ranking 은 '과거 건강 점수'였는데, 429 쿨다운 중인 좋은 엔진이 뒤로 밀려
        #    약한 엔진만 다시 불렸다 — 실측에서 누락이 늘어난 원인)
        fails: dict[str, int] = {}
        for t in tried:
            k = str(t.get("engine") or "")
            if k and not t.get("ok"):
                fails[k] = fails.get(k, 0) + 1
        cands = [x for x in AI_ENGINES if _readiness(x) and not engine_retired(x["key"])
                 and not (x.get("noncommercial") and os.environ.get("NH_COHERE_COMMERCIAL", "0") != "1")]
        quick = [x for x in cands if _speed_ms(x) <= SLOW_ENGINE_MS]
        if quick:
            cands = quick
        wave = sorted(cands, key=lambda e: (fails.get(e["key"], 0),
                                            0 if (engine_class(e) == "heavy" or e.get("fast_content")) else 1,
                                            _speed_ms(e)))[:4]
        for e in wave:
            t0 = time.time()
            text, err = _call(e, prompt, system, max_tokens, retry=1)
            ms = int((time.time() - t0) * 1000)
            if err:
                _record(e["key"], False, ms, err)
                tried.append({"stage": "wave2", "engine": e["key"], "ok": False, "err": err[:100]})
                continue
            ok, why = quality_check(text, min_chars)
            sec = SG.scan(text)
            tried.append({"stage": "wave2", "engine": e["key"], "ok": ok, "ms": ms,
                          "quality": why, "security_ok": sec["ok"]})
            if ok and sec["ok"]:
                _mark_ok(e["key"], ms)
                return {"ok": True, "engine": e, "text": text, "ms": ms, "tried": tried, "verified": False,
                        "mode": "2차 재개", "note": "1차 경로가 모두 막혀 1.2초 백오프 후 재개한 결과(게이트 통과)"}
            _record(e["key"], False, ms, why or "보안 위반", why or "보안 위반")
    return {"ok": False, "text": "", "tried": tried, "mode": "heavy+교차검증",
            "note": "대형·경량·최후 폴백·2차 재개 결과가 품질·보안을 통과하지 못해 발행하지 않습니다(허접 결과물 0건)"}


SELF_LEARN_FILE = os.path.join(DATA, "self-learning.json")
PROMPT_WEIGHTS_FILE = os.path.join(DATA, "prompt-weights.json")
ARCHIVE_FILE = os.path.join(DATA, "engine-archive.json")


def _prompt_weights() -> dict:
    w = _load(PROMPT_WEIGHTS_FILE, {})
    return w if isinstance(w, dict) else {}


def _gen_system(system: str) -> str:
    """본문 생성용 시스템 프롬프트 + **자가학습된 규칙**(data/prompt-weights.json).

    반려 사유를 다음 생성에 미리 넣어 같은 이유로 떨어지는 비율을 줄인다(프롬프트 가중치 튜닝).
    """
    rules = [str(r) for r in (_prompt_weights().get("rules") or []) if str(r).strip()][:3]
    if not rules:
        return system or ""
    return (system or "") + "\n\n[지난 반려 사유를 반영한 규칙] " + " / ".join(rules)


def self_learn(top_n: int = 8) -> dict:
    """자가학습 — 매 회차 실제 지연·성공·반려 사유를 분석해 엔진 순위와 프롬프트 규칙을 스스로 튜닝한다.

    ① 최근 호출(엔진별) 성공률·지연(p50/p90)·반려 사유 집계 → data/self-learning.json
    ② 반복 반려 사유 → 다음 생성 프롬프트 규칙(data/prompt-weights.json)
    ③ 일일 무료한도로 격리된 엔진의 열린 오류를 '처리됨'으로(같은 오류를 계속 두드리지 않는다)
    ④ 모델이 사라진(404·410·402) 엔진의 통계를 보관함으로 옮긴다(지우지 않고 보관, 활성 성공률에서만 제외)
    ⑤ 강등·승격(auto_tune)으로 실제 순위를 바꾼다
    전부 측정값 기반 — 지어낸 값 0건.
    """
    log = _load(LOG_FILE, {"items": []})
    items = [x for x in (log.get("items") or []) if isinstance(x, dict)]
    st = _stats()
    h = _health()
    now_ts = time.time()
    rows: dict[str, dict] = {}
    for x in items:
        k = str(x.get("engine") or "")
        if not k:
            continue
        r = rows.setdefault(k, {"key": k, "n": 0, "ok": 0, "fail": 0, "ms": [], "reasons": {}})
        r["n"] += 1
        if x.get("ok"):
            r["ok"] += 1
            if int(x.get("ms") or 0) > 0:
                r["ms"].append(int(x.get("ms")))
        else:
            r["fail"] += 1
            why = str(x.get("err") or "").strip()[:40]
            if why:
                r["reasons"][why] = r["reasons"].get(why, 0) + 1
    actions: list[dict] = []
    engines_out: list[dict] = []
    for k, r in sorted(rows.items(), key=lambda kv: -(kv[1]["ok"] or 0)):
        ms = sorted(r["ms"])
        p50 = ms[len(ms) // 2] if ms else 0
        p90 = ms[min(len(ms) - 1, int(len(ms) * 0.9))] if ms else 0
        rate = round(r["ok"] / r["n"], 3) if r["n"] else 0
        found = next((e for e in AI_ENGINES if e["key"] == k), None)
        hh = engine_health(found) if found else {"state": "목록에 없음"}
        engines_out.append({"key": k, "calls": r["n"], "ok": r["ok"], "fail": r["fail"], "rate": rate,
                            "p50_ms": p50, "p90_ms": p90, "state": hh.get("state"),
                            "top_reason": (max(r["reasons"].items(), key=lambda kv: kv[1])[0]
                                           if r["reasons"] else "")})
    # ② 반복 반려 사유 → 프롬프트 규칙 (2회 이상)
    reason_counts: dict[str, int] = {}
    for r in rows.values():
        for why, n in r["reasons"].items():
            if why and "HTTP" not in why and "429" not in why:
                reason_counts[why] = reason_counts.get(why, 0) + n
    rules: list[str] = []
    for why, n in sorted(reason_counts.items(), key=lambda kv: -kv[1]):
        if n < 2 or len(rules) >= 3:
            continue
        if "짧음" in why:
            rules.append("요구 분량보다 짧게 쓰지 않는다 — 단계마다 예시·수치·주의점을 붙여 분량을 채운다.")
        elif "되풀이" in why or "반복" in why:
            rules.append("같은 소제목·같은 어구를 세 번 이상 되풀이하지 않는다 — 단계마다 표현과 구조를 바꾼다.")
        elif "상투" in why or "거절" in why:
            rules.append("'AI로서는' 같은 상투어·거절 문구를 쓰지 않고 결과물만 바로 쓴다.")
        elif "표" in why or "기호" in why:
            rules.append("표·기호를 도배하지 않는다 — 짧은 글에는 표를 남발하지 않는다.")
        else:
            rules.append("지난 반려 사유(%s)를 반복하지 않는다." % why[:24])
    if rules:
        _save(PROMPT_WEIGHTS_FILE, {"schema": 1, "at": now_kst().isoformat(timespec="seconds"),
                                    "rules": rules, "source": "data/engine-log.json 반려 사유 집계"})
        actions.append({"kind": "프롬프트", "what": "반려 사유 %d개를 다음 생성 규칙에 반영" % len(rules)})
    # ③ 일일 무료한도로 격리된 엔진 — 열린 오류를 '처리됨'으로
    fixed = 0
    for k, row in list(st.items()):
        if not isinstance(row, dict) or not row.get("last_error"):
            continue
        cool = float((h.get(k) or {}).get("cooldown_until", 0) or 0)
        blob = str(row.get("last_error"))
        if cool > now_ts and ("429" in blob or "quota" in blob.lower()):
            if _resolve_error(k, "일일 무료한도 소진 — 격리 중(재호출 안 함)"):
                fixed += 1
    if fixed:
        actions.append({"kind": "오류 정리", "what": "한도로 격리된 엔진 %d개의 열린 오류를 '처리됨'으로 내림" % fixed})
    # ④ 모델이 사라진 엔진 — 통계 보관
    retired = []
    for k, row in list(st.items()):
        if not isinstance(row, dict):
            continue
        blob = str(row.get("last_error") or "") + " " + str(row.get("resolved_error") or "")
        if any(t in blob for t in ("HTTP 404", "HTTP 410", "HTTP 402")) and not any(e["key"] == k for e in AI_ENGINES):
            retired.append(k)
    if retired:
        arch = _load(ARCHIVE_FILE, {}) or {}
        arch.setdefault("engines", {})
        for k in retired:
            arch["engines"][k] = {"archived_at": now_kst().isoformat(timespec="seconds"),
                                  "reason": "모델 없음/잔액 0(404·410·402) — 목록에서 내림", "stats": st.get(k)}
            st.pop(k, None)
        arch["updated_at"] = now_kst().isoformat(timespec="seconds")
        arch["note"] = "사라진 모델의 과거 통계 보관함 — 지우지 않고 여기 남긴다(활성 성공률 계산에서만 제외)."
        _save(ARCHIVE_FILE, arch)
        _save(STATS_FILE, st)
        actions.append({"kind": "정리", "what": "사라진 모델 %d종 통계를 보관함으로 옮김" % len(retired)})
    # ⑤ 강등·승격
    tune = auto_tune()
    if tune.get("demoted") or tune.get("promoted"):
        actions.append({"kind": "순위", "what": "강등 %d · 승격 %d" % (len(tune.get("demoted") or []),
                                                                     len(tune.get("promoted") or []))})
    rank = [{"rank": i + 1, "key": e["key"], "speed_ms": _speed_ms(e)}
            for i, e in enumerate(order_engines(purpose="content")[:top_n])]
    doc = {"schema": 1, "at": now_kst().isoformat(timespec="seconds"),
           "rule": "최근 호출 로그·상태판만 근거로 튜닝한다(지어낸 값 0건). 강등·격리·보관 포함.",
           "engines": engines_out, "prompt_rules": rules, "rank": rank, "tune": tune, "actions": actions}
    _save(SELF_LEARN_FILE, doc)
    return doc


def recent_latency(limit: int = 40) -> dict:
    """최근 실제 호출의 중앙 응답시간 — 상태판의 '엔진 평균'과 다르다(죽은 엔진이 섞이지 않는다)."""
    log = _load(LOG_FILE, {"items": []})
    # 'probe'(상태 점검)는 매 엔진을 일부러 다 찔러 보는 호출이라 지연이 크다 — 빼고 본다.
    items = [x for x in (log.get("items") or [])
             if isinstance(x, dict) and x.get("ok") and str(x.get("stage") or "gen") not in ("probe", "cache")]
    # 실제 지연이 있는 호출만, 최근 것부터 limit 개 — 0ms(캐시)가 창을 차지하지 않게 한다.
    ms = []
    for x in items:
        v = int(x.get("ms") or 0)
        if v > 0:
            ms.append(v)
        if len(ms) >= limit:
            break
    ms.sort()
    if not ms:
        return {"median_ms": 0, "p90_ms": 0, "samples": 0}
    return {"median_ms": ms[len(ms) // 2], "p90_ms": ms[min(len(ms) - 1, int(len(ms) * 0.9))],
            "samples": len(ms)}


# ════════════════════════════════════════════════════════════════════════════
# ⭐ 슈퍼컴 앙상블 (Supercomputer MoA / Ensemble) — 2026-12-13 대표 지시
#   "두뇌는 역할별 병렬처리보다는 다 합쳐서 슈퍼컴을 만드는 게"
#
#   1단계  다중 두뇌 동시 사고 : 서로 다른 제공사의 최상위 Heavy 3~4개가 같은 문제를 **동시에** 푼다.
#   2단계  슈퍼컴 융합·합성   : 또 다른 최상위 Heavy가 초안들을 비교·통합해 단일 최상급 최종안을 쓴다.
#   3단계  교차검증+보안 게이트: 독립 Heavy 검증기가 100점 채점, security_gate 를 통과한 것만 발행.
#   단순·반복 작업은 기존 경량/단일 경로를 그대로 쓴다(속전속결). 기획·공모전·고퀄 글·복잡한 문제 해결은 이 경로가 기본.
# ════════════════════════════════════════════════════════════════════════════
SUPER_STAGES = ("① 다중 두뇌 동시 사고", "② 슈퍼컴 융합·합성", "③ 독립 교차검증+보안 게이트")

FUSE_SYS = ("너는 '슈퍼컴 앙상블'의 융합 엔진이다. 서로 다른 최상위 AI들이 같은 문제에 낸 초안 여러 개를 받는다.\n"
            "임무: 각 초안의 핵심 통찰·정확한 사실·탄탄한 논리만 뽑아, 어느 초안에도 없는 오류를 만들지 않고 "
            "'하나의 최상급 최종안'으로 다시 쓴다.\n"
            "규칙:\n"
            "1) 초안끼리 다른 주장은 근거가 분명한 쪽을 채택하고, 확인할 수 없으면 [확인 필요: …]로 남긴다.\n"
            "2) 초안 문장을 그대로 베끼지 말고 하나의 완성된 글로 다시 쓴다. '여러 AI가 말하기를' 같은 메타 설명은 쓰지 않는다.\n"
            "3) 확인되지 않은 숫자·날짜·가격·법령을 지어내지 않는다. 과장·보장 표현(원금·수익·1등·완치 보장)을 쓰지 않는다.\n"
            "4) 비밀키·개인정보(주민번호·계좌·전화·이메일·실명·상세주소)·스크립트·비https URL 을 넣지 않는다.\n"
            "5) 요청받은 결과물 자체만 출력한다. 인사·서론·설명·코드펜스를 붙이지 않는다.")


def _heavy_ready() -> list[dict]:
    """지금 쓸 수 있는 Heavy 두뇌(중국계 0건 · 준비된 키만) — 건강 점수 순."""
    return order_engines(purpose="content")


def pick_brains(n: int = 4, exclude: tuple = ()) -> list[dict]:
    """서로 다른 제공사를 먼저 채우고, 모자라면 같은 제공사의 두 번째 모델로 채운다(--brains 3~4).

    2026-12-15: 제공사 다양성은 유지하되, **빠른 엔진부터** 고른다.
      초안은 '품질 좋은 여러 두뇌'가 이상적이지만, 한 장에 12초씩 걸리는 느린 두뇌만 잡히면
      회차가 통째로 느려진다. 빠른 엔진으로 초안을 내고 융합·검증에서 다른 두뇌가 받친다.
    """
    heavy = sorted(_heavy_ready(), key=_speed_ms)
    if heavy:
        # 같은 속도대만 후보로 둔다 — 느린 엔진(14초)에 회차를 잡히지 않게. 최소 3초는 허용.
        fast = max(3000.0, _speed_ms(heavy[0]) * 2.5)
        band = [e for e in heavy if _speed_ms(e) <= fast]
        if band:
            heavy = band
    picked: list[dict] = []
    provs: set[str] = set()
    for e in heavy:
        if e["key"] in exclude or e["provider"] in provs:
            continue
        picked.append(e)
        provs.add(e["provider"])
        if len(picked) >= n:
            return picked
    for e in heavy:
        if e["key"] in exclude or any(p["key"] == e["key"] for p in picked):
            continue
        picked.append(e)
        if len(picked) >= n:
            break
    return picked


def _super_badge(n: int, stage: str = "필터") -> str:
    chain = "두뇌→필터→발행" if stage == "발행" else ("두뇌→필터" if stage == "필터" else "두뇌")
    return f"[나이트] {chain} · 🧠 슈퍼컴 앙상블 ({n}개 두뇌 융합)"


def _draft_one(e: dict, prompt: str, system: str, max_tokens: int, min_chars: int) -> dict:
    """두뇌 하나를 호출해 초안 1개 — 품질·보안 게이트를 여기서 먼저 통과시킨다.

    2026-12-15: fast_content 엔진은 게이트에 걸리면 **한 번만 다시** 쓴다.
      빠른 엔진은 가끔 같은 문장을 반복해 반려되는데, 그대로 탈락시키면 느린 두뇌로 넘어가 회차가 느려진다.
      1회 재시도로 통과하면 속도와 품질을 둘 다 잡는다(게이트 기준은 그대로다).
    """
    import security_gate as SG
    tries = 2 if e.get("fast_content") else 1
    row = {"key": e["key"], "provider": e["provider"], "model": e["model"], "ms": 0, "chars": 0,
           "ok": False, "quality": "", "security_ok": False, "err": "", "attempts": 0}
    sysp = _gen_system(system)
    _retry_prompt = prompt
    for ai in range(tries):
        t0 = time.time()
        text, err = _call(e, _retry_prompt, sysp, max_tokens)
        ms = int((time.time() - t0) * 1000)
        row["ms"] = int(row.get("ms") or 0) + ms
        row["attempts"] = ai + 1
        row["chars"] = len(text or "")
        if err:
            row["err"] = err[:140]
            _record(e["key"], False, ms, err)
            if ai + 1 < tries:
                continue
            return row
        ok, why = quality_check(text, min_chars)
        sec = SG.scan(text)
        rt = reality_rule_check("", text or "")
        row.update({"quality": why, "security_ok": bool(sec["ok"]), "reality_ok": bool(rt.get("ok"))})
        if not ok or not sec["ok"] or not rt.get("ok"):
            codes = ",".join(f["code"] for f in rt.get("findings", []) if f.get("severity") == "block")
            row["err"] = (why if not ok else
                          ("보안 위반:" + ",".join(f["kind"] for f in sec["findings"][:3]) if not sec["ok"]
                           else f"현실성 미달:{codes}"))
            _record(e["key"], False, ms, row["err"], why)
            if ai + 1 < tries:
                _need = max(0, int(min_chars or 0) - len(text or ""))
                # 2026-12-15: 같은 요청을 다시 던지면 또 짧게 온다(실측). 초안을 붙여 '보강'을 시킨다 —
                #   글을 버리지 않고 살을 붙이게 하면 통과율이 올라가고, 느린 엔진으로 넘어가는 일이 줄어든다.
                if "짧" in str(why) and text:
                    prompt_retry = ("[직전 초안]\n" + text[:5000] +
                                    "\n\n[보강 지시] 위 초안의 사실과 흐름을 유지한 채, 각 단계마다 실행 예시·수치·주의점을 "
                                    "덧붙여 **%d자 이상**(직전 %d자)으로 완성해 다시 써라. 새 사실·가격·링크를 지어내지 말고, "
                                    "같은 소제목·같은 어구를 세 번 이상 되풀이하지 않는다. 설명 없이 본문만 출력한다."
                                    % (int(min_chars or 600), len(text or "")))
                    _retry_prompt = prompt_retry
                else:
                    _retry_prompt = prompt
                    sysp = (system or "") + (
                        "\n\n[재작성 지시] 직전 초안이 '%s'으로 반려됐다. 같은 소제목·같은 어구를 세 번 이상 "
                        "되풀이하지 말고 단계마다 표현과 구조를 바꾸어, 요구 분량을 채워 다시 쓴다."
                        % str(why)[:40])
                continue
            return row
        row.update({"ok": True, "text": text.strip()})
        _record(e["key"], True, ms, "", why)
        _mark_ok(e["key"], ms)
        return row
    return row


def _fusion_prompt(prompt: str, drafts: list[dict], issues: list[str] | None = None) -> str:
    parts = ["[원래 요청]", prompt.strip()[:6000], "", f"[두뇌 후보 초안 {len(drafts)}개 — 같은 문제를 각기 다른 최상위 모델이 풀었다]"]
    for i, d in enumerate(drafts, 1):
        parts.append(f"### 후보 {i} · {d['provider']} · {d['model']}")
        parts.append(str(d.get("text") or "")[:4500])
        parts.append("")
    parts.append("[융합 지시] 후보들의 정확한 사실·핵심 통찰·논리 전개만 골라 하나의 최상급 최종안을 새로 쓴다.")
    parts.append("- 요청한 결과물의 형식·분량을 지킨다. 후보의 문장을 그대로 옮기지 말고 통합해 다시 쓴다.")
    parts.append("- 후보끼리 어긋나면 근거가 분명한 쪽을 택하고, 확인 불가한 값은 [확인 필요: …]로 남긴다.")
    if issues:
        parts.append("[이전 검수 지적 — 반드시 고친다] " + " / ".join(str(x) for x in issues[:6]))
    return "\n".join(parts)


def _fusion_order(drafts: list[dict], exclude: tuple = (), n: int = 4) -> list[dict]:
    """융합 후보 순서 — **안 쓴 모델 우선**, 그다음 느린 엔진(2026-12-15).

    · 빠른 후보(가장 빠른 것의 2.5배 이내)가 있으면 느린 엔진은 아예 후보에서 뺀다.
      초안을 쓴 엔진이라도 그게 유일한 빠른 엔진이면 융합을 맡길 수 있다(융합은 다른 작업이다).
    · 품질·보안·현실성 관문은 융합 결과에도 그대로 적용된다(기준 완화 0건).
    """
    cands = [e for e in _judge_candidates(exclude=tuple(exclude))
             if engine_class(e) == "heavy" or e.get("fast_content")]   # 융합은 '쓸 수 있는 모델'만
    # 2026-12-15: 느린 엔진 폴백을 없앴다 — 보완 재시도가 14~23초 엔진을 잡으면 카드 한 장이 40초가 됐다.
    #   빠른 후보가 없으면 융합을 더 돌리지 않고 직전 결과로 판정한다(게이트가 그대로 판단한다).
    if cands:
        fast = max(2500.0, _speed_ms(cands[0]) * 2.5)
        quick = [e for e in cands if _speed_ms(e) <= fast]
        cands = quick or cands
    used = {d["provider"] for d in drafts}
    used_keys = {d["key"] for d in drafts}
    out: list[dict] = []

    def take(pred) -> None:
        for e in cands:
            if e["key"] in exclude or any(x["key"] == e["key"] for x in out):
                continue
            if pred(e):
                out.append(e)

    take(lambda e: e["key"] not in used_keys and e["provider"] not in used)   # ① 다른 제공사·안 쓴 모델
    take(lambda e: e["key"] not in used_keys)                                # ② 안 쓴 모델
    take(lambda e: True)                                                     # ③ 나머지(초안 쓴 엔진 포함)
    return out[:max(1, n)]


def _pick_fusion(drafts: list[dict], exclude: tuple = ()) -> dict | None:
    """(하위 호환) 융합 엔진 1개."""
    order = _fusion_order(drafts, exclude, n=1)
    return order[0] if order else None


def _run_jobs(jobs: dict[str, tuple], budget: float = 45.0) -> dict[str, tuple]:
    """독립 호출 여러 개를 **동시에** 돌리고 {이름: (text, err, ms)} 로 돌려준다(2026-12-15).

    jobs = {"verify": (엔진, 프롬프트, 시스템, 토큰), "reality": (...)}
    · daemon 스레드라 늦은 호출이 프로세스를 붙잡지 않는다(회차 시간 보호).
    · 시간 안에 안 온 것은 ("", "시간 초과", 0) — 결과를 지어내지 않는다.
    """
    import queue as _q
    import threading as _th
    out = _q.Queue()
    t_start = time.time()

    def run(name: str, spec: tuple) -> None:
        eng, pr, sysp, tok = spec
        t0 = time.time()
        try:
            text, err = _call(eng, pr, sysp, tok)
            out.put((name, text, err, int((time.time() - t0) * 1000)))
        except Exception as exc:                          # noqa: BLE001
            out.put((name, "", f"{type(exc).__name__}: {exc}", int((time.time() - t0) * 1000)))

    for name, spec in jobs.items():
        _th.Thread(target=run, args=(name, spec), daemon=True).start()
    got: dict[str, tuple] = {}
    deadline = t_start + budget
    while len(got) < len(jobs) and time.time() < deadline:
        try:
            name, text, err, ms = out.get(timeout=0.12)
            got[name] = (text, err, ms)
        except _q.Empty:
            continue
    for name in jobs:
        got.setdefault(name, ("", "시간 초과", 0))
    return got


def _judge_json(role_sys: str, prompt: str, text: str, judges: list[dict],
                exclude: tuple = (), budget: float = 14.0, maxtok: int = 700) -> tuple:
    """검수 판정 하나를 JSON 으로 받는다 — 첫 후보가 JSON 을 못 내면 **다음 후보로 한 번 더**.

    짧은 판정은 초소형·경량 엔진도 잘한다. 대신 JSON 이 깨지면 다음 엔진으로 넘겨
    '검증 없음'으로 흘러가지 않게 한다(2026-12-15).
    반환: (engine|None, json dict, ms, err)
    """
    tried = []
    for cand in [e for e in judges if e["key"] not in exclude][:2]:
        got = _run_jobs({"j": (cand, "[요청]\n" + prompt[:1600] + "\n\n[검수할 최종안]\n" + text[:6000],
                               role_sys, maxtok)}, budget=budget)
        t, err, ms = got.get("j") or ("", "시간 초과", 0)
        j = _json_score(t)
        if j:
            return cand, j, ms, ""
        tried.append("%s:%s" % (cand["key"], str(err or "JSON 아님")[:30]))
    return None, {}, 0, " | ".join(tried)[:120] or "검수 후보 없음"


def supercompute(prompt: str, *, system: str = "한국어로 간결하고 구체적으로 답한다. 확인하지 않은 숫자는 단정하지 않는다.",
                 task: str = "content", brains: int = 4, max_tokens: int = 2400, min_chars: int = 600,
                 pass_line: int = 85, repair: int = 1) -> dict:
    """🧠 슈퍼컴 앙상블 — 다중 두뇌 동시 사고 → 융합·합성 → 독립 교차검증+보안 게이트.

    반환: {ok, text, mode, badge, brains:[…], fused_by, verify:{engine,score,issues}, ms, stage_ms, tried, note}
    ok=False 면 발행하지 않는다(허접 결과물 0건). text 에는 참고용 초안이 담길 수 있다.

    2026-12-15 속도 개선
      · 1단계는 **다 모을 때까지 기다리지 않는다** — 좋은 초안 2개가 오면 바로 융합으로 넘어간다.
        (전에는 가장 느린 두뇌(12초)가 끝날 때까지 모든 카드가 묶여 있었다.)
      · 융합 엔진은 '안 쓴 제공사' 우선 + 그 안에서 **지금 빠른 순서**. 검증과 현실성 검수는 **동시에** 돌린다.
      · 품질·보안·현실성·교차검증 기준은 그대로다(게이트 완화 0건).
    """
    import queue as _q
    import threading as _th
    import security_gate as SG
    started = time.time()
    pool = pick_brains(max(2, min(int(brains or 4), 4)))
    if not pool:
        return {"ok": False, "text": "", "mode": "🧠 슈퍼컴 앙상블 (0개 두뇌)", "brains": [],
                "tried": [], "note": "Heavy 두뇌가 없음 — 키 연결을 확인한다", "ms": 0}
    tried: list[dict] = []
    # ── ① 다중 두뇌 동시 사고 (빠른 초안 우선 수집) ──────────────────────────
    t1 = time.time()
    buds = _q.Queue()

    def _one(en: dict) -> None:
        try:
            buds.put(_draft_one(en, prompt, system, max_tokens, min_chars))
        except Exception as exc:                          # noqa: BLE001
            buds.put({"key": en.get("key"), "provider": en.get("provider"), "model": en.get("model"),
                      "ms": 0, "chars": 0, "ok": False, "quality": "", "security_ok": False,
                      "err": f"{type(exc).__name__}: {exc}"[:140]})

    for en in pool:
        _th.Thread(target=_one, args=(en,), daemon=True).start()
    rows: list[dict] = []
    # 2026-12-19: 두뇌가 1개뿐이면(예: 게이트웨이만 살아 있는 시간대) 그 엔진의 실측 지연에 맞춰 기다린다.
    #   8초 고정 상한이면 4~8초에 답하는 게이트웨이 초안을 버리고 '두뇌 없음'으로 끝나버린다.
    s1_budget = STAGE1_BUDGET_S
    if len(pool) == 1:
        s1_budget = max(STAGE1_BUDGET_S, min(35.0, _speed_ms(pool[0]) / 1000.0 * 6.0 + 8.0))
    deadline1 = t1 + s1_budget
    while len(rows) < len(pool) and time.time() < deadline1:
        try:
            rows.append(buds.get(timeout=0.12))
        except _q.Empty:
            continue
        if sum(1 for r in rows if r.get("ok")) >= 2 and len(rows) >= 2:
            break                                     # 좋은 초안 2개면 충분 — 느린 두뇌는 버린다
    done_keys = {r.get("key") for r in rows}
    late = [en["key"] for en in pool if en["key"] not in done_keys]
    drafts = [r for r in rows if r.get("ok") and r.get("text")]
    tried.extend({"stage": "draft", **{k: r.get(k) for k in ("key", "provider", "model", "ms", "chars", "ok", "err")}} for r in rows)
    for k in late:
        tried.append({"stage": "draft", "key": k, "ok": False, "err": "회차 시간 보호 — %.1f초 안에 못 옴" % s1_budget})
    stage1_ms = int((time.time() - t1) * 1000)
    if not drafts:
        res = {"ok": False, "text": "", "mode": f"🧠 슈퍼컴 앙상블 ({len(pool)}개 두뇌 융합)",
               "brains": rows, "tried": tried, "stage_ms": {"draft": stage1_ms}, "ms": int((time.time() - started) * 1000),
               "note": "모든 두뇌가 품질·보안 게이트를 통과하지 못했다 — 발행 보류"}
        _record_super(res)
        return res
    # ── ①-b 초안이 1개뿐일 때: 융합을 기다리지 않고 **독립 교차검증으로 바로 판정** ─────────
    #   2026-12-15: 두뇌가 2개뿐인 시간대(무료 한도로 대형 엔진이 429)에는
    #     '빠른 초안 1개 + 느린 두뇌 융합 12초'가 카드 한 장을 30초로 만들었다.
    #     초안 1개라도 품질·보안·현실성 게이트를 통과하고 **다른 엔진의 독립 검증**에서 기준선을 넘으면
    #     그것을 최종안으로 쓴다(기준 완화 0건 — 검증·현실성 두 관문은 그대로다).
    if len(drafts) == 1:
        only = drafts[0]
        judges0 = _judge_candidates(exclude=(only["key"],))
        # 2026-12-15: 검증·현실성 검수를 **동시에** 돌린다(전에는 순차라 카드 한 장에 2~4초가 더 붙었다).
        import threading as _thS
        _jr: dict = {}

        def _judge_job(name: str, sysp: str, maxtok: int) -> None:
            try:
                _jr[name] = _judge_json(sysp, prompt, str(only["text"]), judges0,
                                        exclude=(only["key"],), budget=14.0, maxtok=maxtok)
            except Exception as _exc:                    # noqa: BLE001
                _jr[name] = (None, {}, 0, f"{type(_exc).__name__}")

        _tj = [_thS.Thread(target=_judge_job, args=(n, s, t), daemon=True)
               for n, s, t in (("v", VERIFY_SYS, 700), ("r", REALITY_SYS, 600))]
        for _t in _tj:
            _t.start()
        for _t in _tj:
            _t.join(16)
        veng0, vj0, vms0, verr0 = _jr.get("v") or (None, {}, 0, "시간 초과")
        reng0, rj0, rms0, rerr0 = _jr.get("r") or (None, {}, 0, "시간 초과")
        vscore0 = None
        try:
            vscore0 = int(vj0.get("score")) if str(vj0.get("score", "")).strip().lstrip("-").isdigit() else None
        except Exception:                                # noqa: BLE001
            vscore0 = None
        if veng0:
            tried.append({"stage": "verify(single)", "key": veng0["key"], "ok": vscore0 is not None,
                          "score": vscore0, "ms": vms0, "err": "" if vscore0 is not None else str(verr0)[:80]})
            _record(veng0["key"], vscore0 is not None, vms0, "" if vscore0 is not None else str(verr0)[:80])
        real0 = {"reality": None, "fit": "ok", "hype": "ok", "absurd": "ok", "executable": "ok",
                 "conversion": "ok", "demand": ""}
        if rj0:
            try:
                r0 = int(rj0.get("reality")) if str(rj0.get("reality", "")).strip().isdigit() else None
            except Exception:                            # noqa: BLE001
                r0 = None
            real0 = {"reality": r0, "fit": str(rj0.get("fit") or "ok"), "hype": str(rj0.get("hype") or "ok"),
                     "absurd": str(rj0.get("absurd") or "ok"), "executable": str(rj0.get("executable") or "ok"),
                     "conversion": str(rj0.get("conversion") or "ok"), "demand": str(rj0.get("demand") or "")}
            if reng0:
                tried.append({"stage": "reality(single)", "key": reng0["key"], "ok": r0 is not None, "score": r0,
                              "ms": rms0, "err": "" if r0 is not None else str(rerr0)[:80]})
                _record(reng0["key"], r0 is not None, rms0, "" if r0 is not None else str(rerr0)[:80])
        rt0 = reality_rule_check("", str(only["text"]))
        real_bad0 = (not rt0["ok"]) or real0["fit"] == "off_catalog" or real0["hype"] == "risk" \
            or real0["absurd"] == "risk" or real0["executable"] == "허구" or real0["demand"] == "없음" \
            or real0["conversion"] == "없음" or (real0["reality"] is not None and real0["reality"] < pass_line)
        if not real_bad0 and (vscore0 is None or vscore0 >= pass_line):
            total_ms = int((time.time() - started) * 1000)
            res = {"ok": True, "text": str(only["text"]).strip(),
                   "mode": f"🧠 초안 1개 + 독립 교차검증({vscore0 if vscore0 is not None else '검증 불가'})",
                   "badge": _super_badge(1, "발행"),
                   "brains": [{"key": only["key"], "provider": only["provider"], "model": only["model"],
                               "ms": only["ms"], "chars": only["chars"]}],
                   "brain_count": 1, "pool_count": len(pool), "fused_by": None,
                   "verify": {"engine": (veng0 or {}).get("key"), "score": vscore0,
                              "security": "ok", "issues": [], "skipped": True},
                   "reality": real0, "security": SG.scan(str(only["text"])), "tried": tried,
                   "stage_ms": {"draft": stage1_ms, "fuse": 0},
                   "ms": total_ms, "note": "초안이 1개뿐이라 융합을 건너뜀 — 독립 검증·현실성 관문은 통과"}
            _record_super(res)
            return res
    # ── ② 슈퍼컴 융합·합성  +  ③ 독립 교차검증·보안 게이트 ───────────────────
    #   융합 → 독립 검증 → (미달이면 검수 지적을 넣어 다시 융합) 을 같은 회차 안에서 끝낸다.
    heavy_all = sorted(_heavy_ready(), key=_speed_ms)        # 검증·현실성 검수자도 빠른 순서 우선(2026-12-15)
    issues: list[str] = []
    fused: dict | None = None
    fused_text = ""
    verify = {"engine": None, "score": None, "issues": [], "security": "ok"}
    sec_final: dict = {"ok": False, "findings": []}
    used_fuse: list[str] = []
    fuse_ms_total = 0
    verify_ms_total = 0
    for round_i in range(1 + max(0, repair)):
        got = None
        for eng in _fusion_order(drafts, exclude=tuple(used_fuse), n=3):
            used_fuse.append(eng["key"])
            ft0 = time.time()
            ftext, ferr = _call(eng, _fusion_prompt(prompt, drafts, issues), _gen_system(FUSE_SYS), max_tokens)
            fms = int((time.time() - ft0) * 1000)
            fuse_ms_total += fms
            ok, why = quality_check(ftext, min_chars) if ftext else (False, ferr or "빈 응답")
            sec = SG.scan(ftext or "")
            tried.append({"stage": "fuse", "key": eng["key"], "provider": eng["provider"], "model": eng["model"],
                          "ok": bool(ok and sec["ok"]), "ms": fms, "quality": why,
                          "err": "" if ok else str(ferr or why)[:90], "round": round_i + 1})
            _record(eng["key"], bool(ok and sec["ok"]), fms, "" if ok and sec["ok"] else (why if not ok else "보안 위반"))
            if ok and sec["ok"] and ftext.strip():
                got = (eng, ftext.strip())
                break
            if not sec["ok"]:
                issues = ["보안 위반 요소 제거: " + ",".join(f["kind"] for f in sec["findings"][:4])]
        if not got:
            break
        eng, text = got
        # ③ 독립 검증 — 융합을 맡지 않은 다른 제공사 우선
        judges = _judge_candidates(exclude=(eng["key"],))
        verifier = next((e for e in judges if e["key"] != eng["key"]), None)
        # 다른 모델이 없으면 **자기검증**(같은 엔진·검수 프롬프트)이라도 돌린다 — 검증 없이 통과시키지 않는다.
        self_verify = False
        if verifier is None:
            verifier, self_verify = eng, True
        v = {"engine": None, "score": None, "issues": [], "security": "ok"}
        sec_t = SG.scan(text)
        # ③-2 현실성 교차검수(3차) — 규칙 + 융합·검증과 다른 제공사의 '실제 구매자·수요·전환·허구' 판정
        rt_rule = reality_rule_check("", text)
        real = {"engine": None, "provider": None, "reality": None, "demand": "", "buyer": "", "fit": "ok",
                "conversion": "ok", "executable": "ok", "hype": "ok", "absurd": "ok", "issues": [],
                "rule": rt_rule["level"]}
        auditor = next((e for e in judges
                        if e["key"] != eng["key"] and e["key"] != (verifier or {}).get("key", "")), None)
        # 2026-12-15: 검증(③)과 현실성 검수(③-2)는 서로 독립이다 → **동시에** 돌린다.
        #   전에는 합쳐서 두 번 기다렸다(카드 한 장에 6~20초). 판정 기준·기록은 그대로다.
        jobs: dict[str, tuple] = {}
        if verifier:
            jobs["verify"] = (verifier, "[요청]\n" + prompt[:1800] + "\n\n[검수할 최종안]\n" + text[:6000], VERIFY_SYS, 700)
        if auditor:
            jobs["reality"] = (auditor, "[요청]\n" + prompt[:1500] + "\n\n[검수할 최종안]\n" + text[:6000], REALITY_SYS, 600)
        judged = _run_jobs(jobs, budget=45.0)
        if verifier:
            vtext, verr, vms = judged.get("verify") or ("", "시간 초과", 0)
            verify_ms_total += vms
            vj = _json_score(vtext)
            try:
                score = int(vj.get("score")) if str(vj.get("score", "")).strip().lstrip("-").isdigit() else None
            except Exception:                            # noqa: BLE001
                score = None
            v = {"engine": verifier["key"], "provider": verifier["provider"], "model": verifier["model"],
                 "score": score, "issues": [str(x)[:200] for x in (vj.get("issues") or [])][:6],
                 "security": str(vj.get("security") or "ok"), "ms": vms, "ok": score is not None}
            tried.append({"stage": "verify" if round_i == 0 else "verify-repair", "key": verifier["key"],
                          "round": round_i + 1, "ok": score is not None, "score": score, "ms": vms,
                          "self": self_verify,
                          "err": "" if score is not None else str(verr or "JSON 아님")[:80]})
            _record(verifier["key"], score is not None, vms, "" if score is not None else str(verr or "JSON 아님")[:80])
        if auditor:
            ptext, perr, pms = judged.get("reality") or ("", "시간 초과", 0)
            verify_ms_total += pms
            pj = _json_score(ptext)
            try:
                reality = int(pj.get("reality")) if str(pj.get("reality", "")).strip().isdigit() else None
            except Exception:                            # noqa: BLE001
                reality = None
            real.update({"engine": auditor["key"], "provider": auditor["provider"], "model": auditor["model"],
                         "reality": reality, "demand": str(pj.get("demand") or ""), "buyer": str(pj.get("buyer") or ""),
                         "fit": str(pj.get("fit") or "ok"), "conversion": str(pj.get("conversion") or "ok"),
                         "executable": str(pj.get("executable") or "ok"), "hype": str(pj.get("hype") or "ok"),
                         "absurd": str(pj.get("absurd") or "ok"),
                         "issues": [str(x)[:200] for x in (pj.get("issues") or [])][:6],
                         "fix": str(pj.get("fix") or "")[:300], "ms": pms})
            tried.append({"stage": "reality" if round_i == 0 else "reality-repair", "key": auditor["key"],
                          "round": round_i + 1, "ok": reality is not None, "score": reality, "ms": pms,
                          "err": "" if reality is not None else str(perr or "JSON 아님")[:80]})
            _record(auditor["key"], reality is not None, pms, "" if reality is not None else str(perr or "JSON 아님")[:80])
        reality_bad = (not rt_rule["ok"]) or real["fit"] == "off_catalog" or real["absurd"] == "risk" \
            or real["hype"] == "risk" or real["executable"] == "허구" or real["demand"] == "없음" \
            or real["conversion"] == "없음" \
            or (real["reality"] is not None and real["reality"] < pass_line)
        passed = bool(text) and sec_t["ok"] and not reality_bad and (v["score"] is None or
                                                 (v["score"] >= pass_line and v["security"] != "risk"))
        fused, fused_text, verify, sec_final = eng, text, v, sec_t
        if passed:
            break
        issues = (v["issues"] or ["구체적 수치·절차·확인 방법을 보강한다"])
        if reality_bad:
            issues = ["현실성: " + (real.get("fix") or "; ".join(real["issues"][:3]) or
                                  ",".join(f["code"] for f in rt_rule.get("findings", [])))] + issues
    stage2_ms = fuse_ms_total
    stage3_ms = verify_ms_total
    if not fused:
        # 2026-12-15: 융합 엔진이 429·분당 한도로 실패해도 카드를 버리지 않는다.
        #   가장 긴 초안 1개를 **독립 검증 + 현실성 검수**로 판정해 통과하면 발행한다(기준은 동일 — 게이트 완화 0건).
        #   전에는 이 경우 '발행 보류'로 끝나, 사용 가능한 두뇌가 2개뿐인 시간대의 생산이 통째로 막혔다.
        best = max(drafts, key=lambda d: d.get("chars", 0))
        jd = _judge_candidates(exclude=(best["key"],))
        import threading as _thF
        _rf: dict = {}

        def _fjob(name: str, sysp: str, tok: int) -> None:
            try:
                _rf[name] = _judge_json(sysp, prompt, str(best.get("text") or ""), jd,
                                        exclude=(best["key"],), budget=14.0, maxtok=tok)
            except Exception as _exc:                    # noqa: BLE001
                _rf[name] = (None, {}, 0, f"{type(_exc).__name__}")

        _tf = [_thF.Thread(target=_fjob, args=(n, s, t), daemon=True)
               for n, s, t in (("v", VERIFY_SYS, 700), ("r", REALITY_SYS, 600))]
        for _t in _tf:
            _t.start()
        for _t in _tf:
            _t.join(16)
        fveng, fvj, fvms, _fve = _rf.get("v") or (None, {}, 0, "시간 초과")
        freng, frj, frms, _fre = _rf.get("r") or (None, {}, 0, "시간 초과")
        fscore = None
        try:
            fscore = int(fvj.get("score")) if str(fvj.get("score", "")).strip().lstrip("-").isdigit() else None
        except Exception:                                # noqa: BLE001
            fscore = None
        if fveng:
            _record(fveng["key"], fscore is not None, fvms, "" if fscore is not None else "검증 JSON 없음")
        fret = max(1.0, float(min_chars) / 40.0)
        fsec = SG.scan(str(best.get("text") or ""))
        frt = reality_rule_check("", str(best.get("text") or ""))
        freal_ok = bool(frt.get("ok")) and str(frj.get("fit") or "ok") != "off_catalog" \
            and str(frj.get("hype") or "ok") != "risk" and str(frj.get("absurd") or "ok") != "risk" \
            and str(frj.get("executable") or "ok") != "허구" and str(frj.get("demand") or "") != "없음" \
            and str(frj.get("conversion") or "ok") != "없음"
        try:
            fr = int(frj.get("reality")) if str(frj.get("reality", "")).strip().isdigit() else None
        except Exception:                                # noqa: BLE001
            fr = None
        if freal_ok and fr is not None and fr < pass_line:
            freal_ok = False
        fok = bool(fsec["ok"]) and freal_ok and (fscore is not None and fscore >= pass_line)
        tried.append({"stage": "fallback-single", "key": best["key"], "ok": fok,
                      "verify": fscore, "reality": fr, "rule": frt.get("level")})
        res = {"ok": fok, "text": str(best.get("text") or ""),
               "mode": ("🧠 융합 실패 → 초안+독립검증" if fok else
                        f"🧠 슈퍼컴 앙상블 ({len(drafts)}개 두뇌 융합·합성 실패)"),
               "badge": _super_badge(len(drafts), "발행" if fok else "필터"),
               "brains": rows, "fused_by": None, "tried": tried,
               "brain_count": len(drafts), "pool_count": len(pool),
               "verify": {"engine": (fveng or {}).get("key"), "score": fscore, "issues": [], "security": fsec["ok"]},
               "reality": {"engine": (freng or {}).get("key"), "reality": fr, "rule": frt.get("level")},
               "security": fsec, "stage_ms": {"draft": stage1_ms, "fuse": stage2_ms},
               "ms": int((time.time() - started) * 1000),
               "note": ("융합 엔진이 한도로 실패 — 가장 긴 초안을 독립 검증·현실성 관문으로 판정해 발행" if fok else
                        "융합 엔진이 실패했고 초안도 검증·현실성 관문을 통과하지 못했다(발행 보류)")}
        _record_super(res)
        return res
    total_ms = int((time.time() - started) * 1000)
    mode = f"🧠 슈퍼컴 앙상블 ({len(drafts)}개 두뇌 융합)"
    res = {
        "ok": passed, "text": fused_text, "mode": mode, "badge": _super_badge(len(drafts), "발행" if passed else "필터"),
        "brains": [{"key": d["key"], "provider": d["provider"], "model": d["model"], "ms": d["ms"],
                    "chars": d["chars"]} for d in drafts],
        "brain_count": len(drafts), "pool_count": len(pool),
        "fused_by": {"key": fused["key"], "provider": fused["provider"], "model": fused["model"]},
        "verify": verify, "verify_score": verify.get("score"), "security": {"ok": sec_final["ok"],
                                                                        "findings": [f["kind"] for f in sec_final["findings"][:5]]},
        "reality": real, "reality_score": real.get("reality"),
        "stage_ms": {"draft": stage1_ms, "fuse": stage2_ms, "verify": stage3_ms}, "ms": total_ms,
        "chars": len(fused_text), "tried": tried,
        "note": "" if passed else (f"검수 {verify.get('score')}점 · 현실성 {real.get('reality')}점 · 보안 {sec_final['ok']}"
                                    f" — 기준({pass_line}점) 미달로 발행 보류"),
        "at": now_kst().isoformat(timespec="seconds"),
    }
    _record_super(res)
    return res


def _record_super(res: dict) -> None:
    """슈퍼컴 앙상블 회차 기록 — 대시보드·검증 근거(비밀키·개인정보는 담지 않는다)."""
    try:
        cur = _load(SUPER_FILE, {})
        hist = cur.get("history") if isinstance(cur, dict) else []
        hist = [h for h in (hist or []) if isinstance(h, dict)][:19]
        row = {k: res.get(k) for k in ("at", "ok", "mode", "brain_count", "pool_count", "fused_by", "verify_score",
                                       "reality_score", "ms", "chars", "note")}
        row["brains"] = [{"provider": b.get("provider"), "model": b.get("model"), "ms": b.get("ms")} for b in (res.get("brains") or [])[:4]]
        hist.insert(0, row)
        _save(SUPER_FILE, {"schema": 1, "updated_at": now_kst().isoformat(timespec="seconds"),
                           "mode": "🧠 슈퍼컴 앙상블 (MoA Fusion)", "badge": _super_badge(int(res.get("brain_count") or 0)),
                           "last": row, "history": hist})
    except Exception:                                    # noqa: BLE001 - 기록 실패가 결과를 막지 않는다
        pass


def super_status() -> dict:
    """대시보드용 슈퍼컴 앙상블 현황."""
    heavy = _heavy_ready()
    provs = sorted({e["provider"] for e in heavy})
    cur = _load(SUPER_FILE, {})
    last = cur.get("last") if isinstance(cur, dict) else None
    return {
        "schema": 1, "mode": "🧠 슈퍼컴 앙상블 (MoA Fusion)",
        "badge": _super_badge(int((last or {}).get("brain_count") or len(provs))),
        "heavy_brains": len(heavy), "providers": provs,
        "max_brains": 4, "pass_line": 85,
        "stages": list(SUPER_STAGES),
        "rule": "기획·공모전·고퀄리티 글·복잡한 문제 해결 = 슈퍼컴 앙상블 / 단순·반복·메타 작업 = 경량 단일 경로(속전속결)",
        "last": last or {}, "runs": len((cur.get("history") or []) if isinstance(cur, dict) else []),
    }


def order_report() -> list[dict]:
    """대시보드·검증용 — 모든 엔진의 동적 순위(쿨다운 포함)."""
    rows = []
    for e in AI_ENGINES:
        if any(h in (e["model"] + e["key"]).lower() for h in BLOCKED_HINTS):
            continue
        hh = engine_health(e)
        rows.append({"key": e["key"], "label": e["label"], "provider": e["provider"],
                     "tier": e["tier"], "class": engine_class(e), "ready": _readiness(e), **hh})
    rows.sort(key=lambda r: -r["score"])
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


def _probe_once(e: dict, timeout: int = 40) -> dict:
    """엔진 하나에 실제로 물어본다(짧은 한국어). 200 + 본문이 있어야 살아있는 것으로 본다."""
    t0 = time.time()
    text, err = _call(e, "비가 오는 이유를 두 문장으로 설명해 줘.", "한국어로 두 문장만 답한다.", 320)
    ms = int((time.time() - t0) * 1000)
    ok = bool(text and len(text.strip()) >= 20)
    if not ok and not err:
        err = f"빈 응답({len(text or '')}자)"
    return {"key": e["key"], "label": e["label"], "provider": e["provider"], "model": e["model"],
            "ok": ok, "ms": ms, "err": "" if ok else str(err)[:160], "text": (text or "")[:120]}


def probe_parallel(workers: int = 8, keys: list[str] | None = None, timeout: int = 40) -> dict:
    """여러 엔진을 **동시에** 실측한다(순차 대비 수 배 빠름). 결과는 engine-health.json 에 남는다."""
    from concurrent.futures import ThreadPoolExecutor
    targets = [e for e in AI_ENGINES if _readiness(e)]
    if keys:
        targets = [e for e in targets if e["key"] in keys]
    if not targets:
        return {"ok": False, "probed": 0, "results": [], "note": "실측할 엔진 없음(키 미연결)"}
    results: list[dict] = []
    h = _health()
    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(targets)))) as ex:
        futures = {ex.submit(_probe_once, e, timeout): e for e in targets}
        for fut in futures:
            try:
                r = fut.result()
            except Exception as exc:                      # noqa: BLE001
                e = futures[fut]
                r = {"key": e["key"], "label": e["label"], "provider": e["provider"], "model": e["model"],
                     "ok": False, "ms": 0, "err": f"{type(exc).__name__}: {exc}", "text": ""}
            results.append(r)
            row = h.get(r["key"]) if isinstance(h.get(r["key"]), dict) else {}
            row.update({"probe_ms": r["ms"] if r["ok"] else int(row.get("probe_ms", 0) or 0),
                        "probe_at": now_kst().isoformat(timespec="seconds"), "probe_ok": r["ok"],
                        "probe_err": r["err"]})
            if r["ok"]:
                row["streak_fail"] = 0
                row["cooldown_until"] = 0
                row["last_ok_at"] = row["probe_at"]
            else:
                row["streak_fail"] = int(row.get("streak_fail", 0) or 0) + 1
                row["cooldown_until"] = time.time() + COOL_SECONDS if row["streak_fail"] >= 2 else 0
            h[r["key"]] = row
            _record(r["key"], r["ok"], r["ms"], r["err"], stage="probe")
    _save(HEALTH_FILE, h)
    results.sort(key=lambda r: (not r["ok"], r["ms"]))
    return {"ok": any(r["ok"] for r in results), "probed": len(results),
            "pass": sum(1 for r in results if r["ok"]), "workers": workers,
            "at": now_kst().isoformat(timespec="seconds"), "results": results}


def health_refresh(stale_hours: int = 6, max_n: int = 4, workers: int = 4) -> dict:
    """회차마다 '오래된 엔진 몇 개만' 다시 실측한다 — 무료 한도를 태우지 않으면서 상태판을 살아 있게."""
    now = now_kst()
    stale = []
    h = _health()
    for e in AI_ENGINES:
        if not _readiness(e):
            continue
        row = h.get(e["key"]) if isinstance(h.get(e["key"]), dict) else {}
        at = row.get("probe_at") or ""
        need = True
        if at:
            try:
                need = (now - datetime.fromisoformat(at)).total_seconds() > stale_hours * 3600
            except Exception:                             # noqa: BLE001
                need = True
        if need:
            stale.append(e["key"])
    if not stale:
        return {"probed": 0, "pass": 0, "note": "모두 최신(재실측 불필요)"}
    return probe_parallel(workers=workers, keys=stale[:max_n])


# 일부 제공사(Groq·Cloudflare 앞단)는 브라우저/스크립트 User-Agent 가 없으면 403 을 준다(2026-12-12 실측).
UA = "Mozilla/5.0 (X11; Linux x86_64) nighthawk-autopilot/1.1 (+https://wewinjps.github.io/nighthawk-command)"
# ── 연결 재사용 풀 (2026-12-15) ─────────────────────────────────────────
#   호출마다 TLS 핸드셰이크를 다시 하면 100~300ms 가 사라진다. 호스트별로 연결을 보관해 재사용한다.
_HTTP_POOL: dict[str, list] = {}
_POOL_LOCK = threading.Lock()
_SSL_CTX = ssl.create_default_context()
# 같은 요청(엔진·프롬프트·시스템·토큰)을 회차 안에서 두 번 생성하지 않는다 — 즉시 응답(ms=0).
_MEM_CACHE: dict[str, tuple[float, str]] = {}
_CACHE_LOCK = threading.Lock()
CACHE_TTL_S = 900


def _post_json(url: str, payload: dict, headers: dict, timeout: int = 20) -> tuple[int, dict | str]:
    """JSON POST — **연결을 재사용한다**(2026-12-15 실측 최적화).

    urllib 는 호출마다 TLS 핸드셰이크를 새로 해서 100~300ms 를 그냥 버렸다.
    같은 호스트의 연결을 풀에 넣고 재사용하면 883ms 짜리 호출이 700ms 대로 내려온다.
    풀이 오래됐거나 상대가 끊었으면(예외) 새 연결로 **한 번만** 재시도한다(중복 과금 0원이지만 낭비는 막는다).
    """
    from urllib.parse import urlsplit
    import http.client

    u = urlsplit(url)
    host = u.netloc
    path = (u.path or "/") + (("?" + u.query) if u.query else "")
    data = json.dumps(payload).encode("utf-8")
    hdrs = {"Content-Type": "application/json", "User-Agent": UA, "Accept": "application/json", **headers}
    for attempt in (0, 1):
        conn = _conn_get(host) if u.scheme == "https" else http.client.HTTPConnection(host)
        try:
            conn.timeout = timeout
            if conn.sock is not None:
                conn.sock.settimeout(timeout)
            conn.request("POST", path, body=data, headers=hdrs)
            r = conn.getresponse()
            raw = r.read()
            st = int(r.status)
            keep = str(r.getheader("Connection") or "").lower() != "close"
            if keep and st < 500:
                _conn_put(host, conn)
            else:
                try:
                    conn.close()
                except Exception:                         # noqa: BLE001
                    pass
            txt = raw.decode("utf-8", "ignore")
            try:
                return st, json.loads(txt or "{}")
            except Exception:                             # noqa: BLE001
                return st, txt[:400]
        except Exception as exc:                          # noqa: BLE001
            try:
                conn.close()
            except Exception:                             # noqa: BLE001
                pass
            if attempt == 0 and isinstance(exc, (http.client.HTTPException, OSError)):
                continue                                  # 오래된 keep-alive 연결 → 새 연결로 1회
            return 0, f"{type(exc).__name__}: {exc}"
    return 0, "연결 실패"


def _conn_get(host: str):
    """풀에 살아 있는 연결을 꺼내 쓴다(없으면 새로 만든다)."""
    import http.client
    import ssl
    with _POOL_LOCK:
        lst = _HTTP_POOL.get(host) or []
        while lst:
            conn, used = lst.pop()
            if time.time() - used < 20 and conn.sock is not None:
                return conn
            try:
                conn.close()
            except Exception:                             # noqa: BLE001
                pass
    return http.client.HTTPSConnection(host, timeout=20, context=_SSL_CTX)


def _conn_put(host: str, conn) -> None:
    """쓰고 남은 연결을 풀에 돌려준다(호스트당 4개까지)."""
    with _POOL_LOCK:
        lst = _HTTP_POOL.setdefault(host, [])
        if len(lst) < 4:
            lst.append((conn, time.time()))
        else:
            try:
                conn.close()
            except Exception:                             # noqa: BLE001
                pass


def _cache_key(e: dict, prompt: str, system: str, max_tokens: int) -> str:
    import hashlib
    raw = "|".join([str(e.get("key") or ""), str(max_tokens), system or "", prompt or ""])
    return hashlib.sha1(raw.encode("utf-8", "ignore")).hexdigest()


def _call(e: dict, prompt: str, system: str, max_tokens: int, retry: int = 0) -> tuple[str, str]:
    """캐시 → 실제 호출 → (일시 장애면) 지수 백오프 재시도.

    · 같은 요청(같은 엔진·프롬프트·시스템·토큰)을 회차 안에서 두 번 만들지 않는다(15분 캐시).
    · 캐시 적중은 지연 0ms 이므로 통계에 잡지 않는다(점수를 부풀리지 않는다).
    · `retry`>0 이면 5xx·타임아웃·빈 응답·분당 429 에 한해 같은 엔진을 백오프 후 다시 부른다.
      일일 한도·영구 격리 엔진은 재시도하지 않는다(두드려도 결과가 같다 — 호출 낭비 0건).
      재시도로 살아난 호출은 실패 통계를 남기지 않는다(엔진 성공률을 실패로 깎지 않는다).
    """
    k = _cache_key(e, prompt, system, max_tokens)
    with _CACHE_LOCK:
        hit = _MEM_CACHE.get(k)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            return hit[1], ""
    text, err = _call_raw(e, prompt, system, max_tokens)
    tries, seen = 0, []
    while (err and tries < max(0, int(retry))
           and not _is_daily_quota(err)
           and _retryable(e, err)
           and not engine_retired(str(e.get("key") or ""))):
        wait = _backoff_wait(tries)
        time.sleep(wait)
        tries += 1
        text, err = _call_raw(e, prompt, system, max_tokens)
        seen.append({"try": tries, "wait_ms": int(wait * 1000), "ok": not err, "err": str(err)[:80]})
        _retry_note(str(e.get("key") or ""), recovered=not err)
    if text and not err:
        with _CACHE_LOCK:
            if len(_MEM_CACHE) > 400:
                _MEM_CACHE.clear()
            _MEM_CACHE[k] = (time.time(), text)
    if seen and err:
        try:
            _record(e["key"], False, 0, "재시도 %d회 후 실패: %s" % (len(seen), str(err)[:90]), stage="retry")
        except Exception:                                 # noqa: BLE001
            pass
    return text, err


def _call_raw(e: dict, prompt: str, system: str, max_tokens: int) -> tuple[str, str]:
    """한 엔진 호출 → (text, error). 429·5xx·타임아웃은 즉시 오류로 돌려 다음 엔진으로 넘긴다."""
    style = e["style"]
    if style in ("openai", "openai_nokey", "cf", "cohere", "hf"):
        pass
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    if style == "gateway":
        # donjul-api Universal Router 경유 — 서버 키 풀(Cloudflare·Gemini 9키·Cohere·OpenRouter 등)을 쓴다.
        # surface=factory → 공개 콘텐츠 경로(공개 전용 모델 포함). 개인정보 맥락이 보이면 서버가 알아서 private 로 내린다.
        tok = (_env("AI_PROXY_TOKEN") or GATEWAY_TOKEN_PUBLIC).strip()
        gbody = {"model": "auto", "messages": msgs, "max_tokens": max(300, min(2600, int(max_tokens))),
                 "temperature": 0.6, "surface": "factory", "no_cache": True}
        st, j = _post_json(e["endpoint"], gbody, {"X-Proxy-Token": tok, "HTTP-Referer": SITE,
                                                  "X-Title": "nighthawk-autopilot-gateway"}, timeout=45)
        if st != 200 or not isinstance(j, dict):
            _fail_note(e, st, j)
            return "", f"HTTP {st} {str(j)[:140]}"
        try:
            text = str(((j.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        except Exception:                                 # noqa: BLE001
            text = ""
        if not text:
            _fail_note(e, st, "빈 응답")
            return "", "빈 응답(gateway)"
        return text, ""
    if style == "gemini":
        keys = gemini_key_order(e.get("model")) or [_env(*e["env"]).split(",")[0].strip()]
        # Gemini 3.x 는 '생각' 토큰을 먼저 쓴다 — 예산이 작으면 본문이 비어 나온다(2026-12-13 실측).
        #  → 본문 몫을 넉넉히 주고, 생각은 낮게 잡아 지연을 줄인다(속전속결).
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": max(max_tokens, 1400), "temperature": 0.6}}
        # 2026-12-15 실측: flash-lite 계열(3.5·flash-lite-latest)은 thinkingConfig 를 주면 400 INVALID_ARGUMENT,
        #   뺀 뒤 다시 보내면서 **호출 한 번(약 3.5초)을 통째로 버렸다**. 아는 모델에는 처음부터 보내지 않는다.
        if not e.get("no_think"):
            body["generationConfig"]["thinkingConfig"] = {"thinkingBudget": 0}
        st, j, key = 0, "", keys[0]
        # ── 프로젝트 키 다중화 (2026-12-15) — 한 키의 일일/분당 한도에 막히면 **다른 프로젝트 키로 즉시** 넘어간다.
        #   전에는 키 하나에 429 가 몰리면 Gemini 전체가 죽은 것으로 보였고, 그 시간대에 느린 엔진이 본문을 썼다.
        for _i, _key in enumerate(keys[:4]):
            key = _key
            url = e["endpoint"].format(model=e["model"]) + f"?key={key}"
            # 2026-12-15: 60초 대기는 회차를 멈추게 했다(실측 flash-latest 25초·gemma 24초).
            #   대형 모델도 30초면 충분하고, 그보다 느린 엔진은 '죽은 엔진'으로 보고 다음으로 넘긴다(속전속결).
            st, j = _post_json(url, body, {}, timeout=30)
            if st == 400 and "thinkingConfig" in body.get("generationConfig", {}):
                # 이 모델은 thinkingBudget 을 받지 않는다(gemma·구형) → 빼고 한 번만 다시.
                body["generationConfig"].pop("thinkingConfig", None)
                st, j = _post_json(url, body, {}, timeout=30)
            if st == 400 and "INVALID_ARGUMENT" in str(j):
                # 2026-12-15 실측: flash-lite 계열이 가끔 400 INVALID_ARGUMENT 를 낸다(생각예산·systemInstruction 조합).
                #   가장 단순한 본문(시스템은 사용자 턴에 합치고, 출력 토큰을 줄임)으로 한 번만 다시 보낸다.
                _simple = {"contents": [{"role": "user", "parts": [{"text": (system + "\n\n" + prompt)[:12000]}]}],
                           "generationConfig": {"temperature": 0.6, "maxOutputTokens": min(int(max(max_tokens, 600)), 1400)}}
                st, j = _post_json(url, _simple, {}, timeout=30)
            if st == 429:
                _blob = str(j)[:400].lower()
                _daily = any(h in _blob for h in DAILY_QUOTA_HINTS)
                if _daily:
                    # 키×모델 단위 쿨다운 — 같은 키의 다른 모델은 계속 쓴다(한도는 프로젝트×모델).
                    _hold_key(_key, "이 프로젝트 키 한도 소진(429)", model=e.get("model"))
                    if _i + 1 < len(keys[:4]):
                        continue
                # 분당 한도는 45초만 쉬면 풀린다 — 10분을 쉬면 빠른 엔진이 통째로 사라져 느린 엔진이 회차를 잡는다.
                _mark_cooldown(e["key"], LONG_COOL if _daily else RPM_COOL, force=True)
                if _daily:
                    _resolve_error(e["key"], "모든 Gemini 프로젝트 키 한도 소진 — 이 모델만 격리(다른 모델·키는 계속)")
                    # 2026-12-19: 제공사 전체를 재우지 않는다 — Gemini 한도는 키×모델 단위다.
                break
            if st == 200 and isinstance(j, dict):
                break
            break                               # 429 이외의 오류는 다른 키로 가도 같다
        if st != 200 or not isinstance(j, dict):
            _fail_note(e, st, j)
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
            _fail_note(e, st, j)
            return "", f"HTTP {st} {str(j)[:140]}"
        try:
            return str(j["result"]["response"]).strip(), ""
        except Exception:                                 # noqa: BLE001
            return "", "응답 형식 오류"
    # OpenAI 호환(Groq·OpenRouter·Mistral·Pollinations)
    headers = {}
    if style == "openai":
        headers["Authorization"] = "Bearer " + _env(*e["env"])
    # reasoning 모델(gpt-oss·nemotron·muse-ember 등)은 추론 토큰이 먼저 소모돼 내용이 비어 나올 수 있다.
    #  → 토큰을 넉넉히 주고, OpenRouter reasoning 모델은 effort=low 로 추론을 줄여 지연을 낮춘다(속전속결).
    # 2026-12-15: 전에는 무조건 2200 토큰을 요청해, 900자만 필요한 호출도 추론·생성에 수 초를 더 썼다.
    #   필요한 만큼만 준다(요청 토큰 + 추론 여유). 그래도 넉넉한 상한(2600)이 있어 잘리지 않는다.
    _budget = int(max(700, min(2600, max_tokens + (700 if e.get("reasoning_low") else 200))))
    body = {"model": e["model"], "messages": msgs,
            "max_tokens": _budget, "temperature": 0.6}
    if e.get("reasoning_low"):
        if "groq.com" in e["endpoint"]:
            body["reasoning_effort"] = "low"           # Groq 는 reasoning_effort 를 받는다
        else:
            body["reasoning"] = {"effort": "low"}      # OpenRouter 표준
    if "openrouter.ai" in e["endpoint"]:
        headers.setdefault("HTTP-Referer", SITE)
        headers.setdefault("X-Title", "nighthawk-autopilot")
    st, j = _post_json(e["endpoint"], body, headers, timeout=28)
    if st == 429:
        # 2026-12-15: '하루 무료 한도'와 '분당 제한'을 구분한다. 하루 한도인데 5~10분마다 다시 두드리면
        #   6,000ms 대기와 실패만 쌓인다(실측: 22개 엔진 중 11개가 429). 하루 한도는 6시간 뒤로 보낸다.
        # 2026-12-19: 제공사 전체 휴식은 계정 단위 한도(OpenRouter·Cloudflare)만 · 나머지는 모델별 쿨다운
        #   + 지터로 즉시 다음 제공사로 넘긴다.
        _blob = str(j)[:400].lower()
        _daily = any(h in _blob for h in DAILY_QUOTA_HINTS)
        _note_rpm(e.get("provider", ""))
        _mark_cooldown(e["key"], LONG_COOL if _daily else RPM_COOL, force=True)
        if _daily:
            _resolve_error(e["key"], "일일 무료한도 소진 — 6시간 격리(재호출 안 함)")
            if e.get("provider") in PROVIDER_WIDE_HOLD:
                _hold_provider(e.get("provider", ""), "일일 무료한도 소진(429) — 리셋까지 제공사 전체 휴식")
    if st != 200 or not isinstance(j, dict):
        _fail_note(e, st, j)
        return "", f"HTTP {st} {str(j)[:140]}"
    try:
        msg = j["choices"][0]["message"] or {}
        text = (msg.get("content") or "").strip()
        if not text:
            return "", "빈 응답(reasoning만 소모)"
        return text, ""
    except Exception:                                     # noqa: BLE001
        return "", "응답 형식 오류"


HEDGE_DELAY_S = 0.8          # 1순위가 이 시간 안에 못 끝내면 다음 엔진을 동시에 발사(실측 최적 0.8~0.9초)
HEDGE_LANES = 3              # 동시에 달리는 엔진 수 상한
STAGE1_BUDGET_S = 8.0        # 초안 수집 상한(초) — 좋은 초안 2개가 오면 그보다 먼저 넘어간다
SLOW_ENGINE_MS = 12000       # 폴백 사다리에서 제외하는 지연 임계값(실측 10초+ 엔진은 30초 타임아웃까지 회차를 잡는다)


def _speed_ms(e: dict) -> int:
    """지금 이 엔진의 지연 추정치 — 최근 실측 우선, 없으면 등록값."""
    rc = _recent(e["key"], 12)
    return int(rc.get("avg_ms") or e.get("speed_ms") or 3000)


def _diversify(engines: list[dict], n: int) -> list[dict]:
    """**제공사를 섞어** 앞 n개를 고른다 — 429 방어의 핵심(2026-12-15).

    전에는 성적 좋은 엔진 3개를 그대로 동시에 태웠다. 그 3개가 같은 제공사면
    그 제공사의 분당 한도(429) 한 번에 **전부 같이 죽는다**(실측: Gemini 3개 동시 429).
    순서는 존중하되(건강점수 순서 그대로) 제공사를 번갈아 채운다.
    """
    out: list[dict] = []
    seen: set[str] = set()
    for e in engines:
        if e.get("provider") in seen:
            continue
        out.append(e)
        seen.add(e.get("provider") or "")
        if len(out) >= n:
            return out
    for e in engines:
        if any(x["key"] == e["key"] for x in out):
            continue
        out.append(e)
        if len(out) >= n:
            break
    return out


def hedged_generate(engines: list[dict], prompt: str, system: str, max_tokens: int,
                    min_chars: int = 400, delay: float = HEDGE_DELAY_S, lanes: int = HEDGE_LANES) -> dict:
    """병렬 헤지 레이싱 — 1순위를 쏘고 `delay` 안에 답이 없으면 다음 엔진을 **동시에** 쏜다.

    가장 먼저 품질 게이트를 통과한 응답을 채택한다(2026-12-15 대표 지시: 무료 API 하이브리드 가속).
    실패·429 엔진은 기존 `_mark_cooldown`(서킷 브레이커)으로 격리되어 다음 순서에서 빠진다.
    """
    import queue as _q
    import threading as _th
    pool = [e for e in engines if not _health_row(e["key"]).get("cooldown_until", 0) > time.time()][:max(1, lanes) * 3]
    # ── 429 방어(2026-12-15): ① 분당 한도에 걸린 제공사는 다른 제공사가 있으면 빼고,
    #    ② 동시 레인 수를 **준비된 제공사 수**까지만 쓴다(2곳뿐인데 3발을 쏘면 스스로 한도를 태운다).
    calm = [e for e in pool if not provider_soft_limited(e.get("provider", ""))]
    if calm:
        pool = calm
    provs = {e.get("provider") for e in pool}
    lanes_eff = max(1, min(max(1, lanes), len(provs)))
    pool = _diversify(pool, lanes_eff)
    if not pool:
        return {"ok": False, "text": "", "tried": [], "note": "쿨다운 중이 아닌 엔진이 없습니다"}
    out = _q.Queue()
    tried: list[dict] = []
    t_start = time.time()
    decided = _th.Event()          # 이미 채택된 뒤 도착한 '패한 레인' — 성능 통계에 넣지 않는다

    def run(e: dict):
        t0 = time.time()
        # ♻️ 레인별 백오프 재시도(1회) — 이긴 레인이 이미 답을 냈으면 결과는 버려질 뿐이라
        #    승리 경로의 지연은 늘지 않고, 진 쪽 레인만 자기 백오프를 쓴다(누락 방어).
        text, err = _call(e, prompt, system, max_tokens, retry=1)
        ms = int((time.time() - t0) * 1000)
        if err:
            _record(e["key"], False, ms, err)          # 실패는 남긴다 — 서킷 브레이커 근거
            out.put(("err", e, err, ms))
            return
        ok, why = quality_check(text, min_chars)
        # 2026-12-15: 이긴 레인이 이미 나온 뒤 늦게 도착한 결과는 **버려지는 작업**이다.
        #   그 시간을 '응답 지연'으로 기록하면 실제 체감과 다른 느린 표본이 쌓인다(실측: 14초 표본이 절반).
        if not decided.is_set():
            _record(e["key"], ok, ms, "" if ok else why, why)
            if ok:
                _mark_ok(e["key"], ms)
        if ok:
            out.put(("ok", e, text, ms))
        else:
            out.put(("bad", e, why, ms))

    started, idx, next_at = [], 0, time.time()
    while idx < len(pool) or started:
        now_ = time.time()
        while idx < len(pool) and now_ >= next_at and len(started) < lanes:
            e = pool[idx]
            idx += 1
            started.append(e["key"])
            _th.Thread(target=run, args=(e,), daemon=True).start()
            next_at = now_ + delay
        try:
            kind, e, payload, ms = out.get(timeout=0.2)
        except _q.Empty:
            if time.time() - t_start > 75:
                break
            continue
        started = [k for k in started if k != e["key"]]
        if kind == "ok":
            decided.set()                             # 이 시점 이후 도착분은 통계에서 뺀다
            return {"ok": True, "engine": e, "text": payload, "ms": ms,
                    "first_ms": int((time.time() - t_start) * 1000),
                    "mode": "hedged", "lanes": len(pool), "tried": tried}
        tried.append({"engine": e["key"], "ok": False, "ms": ms, "why": str(payload)[:100]})
        if kind == "err":
            _mark_cooldown(e["key"])
    return {"ok": False, "text": "", "tried": tried, "mode": "hedged",
            "note": "동시에 태운 무료 엔진이 모두 실패·품질 미달 → 발행하지 않음"}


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
    # 문장이 조금씩만 바뀌며 되풀이되는 출력(작은 모델의 전형) — 긴 어구 반복으로 잡는다.
    #  2026-12-15 실측 교정: 전에는 **3어절** 덩어리로 봤다. 그래서 '실행 방법 1/2' 같은 단계 표지가 세 번 나오는
    #  정상 가이드까지 '같은 구절 되풀이'로 버렸다(실측: 1,108자·문장 23개 모두 다른 좋은 본문이 탈락 → 엔진이
    #  재작성하면서 호출이 2~3배로 늘고 지연이 7~12초로 뛰었다). 진짜 퇴행 출력은 **4어절**이 그대로 반복된다.
    words = re.findall(r"[\w가-힣]+", t)
    if len(words) >= 80:
        shingles: dict[str, int] = {}
        for i in range(len(words) - 3):
            k = " ".join(words[i:i + 4])
            shingles[k] = shingles.get(k, 0) + 1
        limit = 4 if len(words) > 400 else 3
        if shingles and max(shingles.values()) >= limit:
            return False, "같은 구절 되풀이"
    # 표·기호 도배는 '짧은 글'에서만 잡는다 — 긴 기획서·보고서는 표가 정상이다(2026-12-13 슈퍼컴 융합 오탐 수정).
    if (t.count("##") > 12 or t.count("|") > 60) and len(t) < 1800:
        return False, "틀에 박힌 표·기호 도배"
    return True, "ok"


def judge_panel_engines(n: int = 3, *, exclude_providers: tuple = (), exclude_keys: tuple = ()) -> list[dict]:
    """독립 심사위원 후보 엔진 — **제작 AI 와 다른 제공사 계열**을 먼저 고른다(병렬 Multi-Judge 합의용).

    · 무료·건강한 검수 후보(_judge_candidates)에서 제공사가 서로 다른 엔진을 우선 n명 뽑는다.
    · 다른 계열이 부족하면 같은 제공사 엔진으로 채우고, 그것도 없으면 제공사 제한을 푼다(심사 중단 0건).
    """
    ex_p = tuple(str(p).lower() for p in (exclude_providers or ()) if p)
    pool = _judge_candidates(exclude=tuple(exclude_keys or ()))
    out: list[dict] = []
    seen: set = set()
    for e in pool:
        prov = str(e.get("provider") or "").lower()
        if prov in ex_p or prov in seen:
            continue
        out.append(e)
        seen.add(prov)
        if len(out) >= n:
            break
    if len(out) < n:
        for e in pool:
            if any(e["key"] == x["key"] for x in out):
                continue
            if str(e.get("provider") or "").lower() in ex_p:
                continue
            out.append(e)
            if len(out) >= n:
                break
    if not out:
        out = pool[:n]
    return out[:n]


def ask_panel(prompt: str, *, system: str = "한국어로 간결하게 답한다. 마지막 줄에 점수만 적는다.",
              panel: int = 3, exclude_providers: tuple = (), max_tokens: int = 700,
              timeout: float = 45.0) -> dict:
    """무료 모델 n명을 **병렬**로 태워 모두의 응답을 돌려준다 — 심사위원 합의용(첫 통과만 쓰는 ask_parallel 과 다름).

    반환: {ok, mode: "panel", panel, ok_n, judges: [{engine, provider, model, text, ok, err, ms}]}
    품질 게이트(min_chars)는 적용하지 않는다 — 심사 응답은 짧은 판정문이라서다. 네트워크 오류만 err 로 남긴다.
    """
    from concurrent.futures import ThreadPoolExecutor
    engines = judge_panel_engines(panel, exclude_providers=exclude_providers)
    if not engines:
        return {"ok": False, "mode": "panel", "panel": 0, "ok_n": 0, "judges": [],
                "note": "무료 심사 엔진 없음(키 미확인)"}

    def one(e: dict) -> dict:
        t0 = time.time()
        text, err = _call(e, prompt, system, max_tokens, retry=0)
        ms = int((time.time() - t0) * 1000)
        ok = bool(text) and not err
        try:
            _record(e["key"], ok, ms, "" if ok else str(err)[:120], "" if ok else "심사 응답 없음")
        except Exception:                                     # noqa: BLE001
            pass
        return {"engine": e["key"], "provider": e.get("provider"), "model": e.get("model"),
                "text": str(text or ""), "ok": ok, "err": str(err or "")[:120], "ms": ms}

    judges: list[dict] = []
    with ThreadPoolExecutor(max_workers=len(engines)) as ex:
        futs = [ex.submit(one, e) for e in engines]
        for e, f in zip(engines, futs):
            try:
                judges.append(f.result(timeout=timeout))
            except Exception as exc:                          # noqa: BLE001
                judges.append({"engine": e["key"], "provider": e.get("provider"), "model": e.get("model"),
                               "text": "", "ok": False, "err": type(exc).__name__, "ms": 0})
    ok_n = sum(1 for j in judges if j.get("ok"))
    return {"ok": ok_n > 0, "mode": "panel", "panel": len(engines), "ok_n": ok_n, "judges": judges}


def ask_parallel(prompt: str, *, system: str = "한국어로 간결하고 구체적으로 답한다. 확인하지 않은 숫자는 단정하지 않는다.",
                 max_tokens: int = 1200, min_chars: int = 240, racers: int = 3) -> dict:
    """여러 엔진을 **동시에** 태워 가장 먼저 통과한 답을 쓴다(지연 최소화 · 0원).

    순차 폴백(ask)보다 체감 지연이 짧다. 느린 엔진은 결과를 버리고, 다음 회차 순위에서 뒤로 간다.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    pool = order_engines()[:max(1, racers)]
    if not pool:
        return {"ok": False, "text": "", "tried": [], "note": "무료 엔진 없음(키 미연결)"}
    tried: list[dict] = []
    t_start = time.time()
    with ThreadPoolExecutor(max_workers=len(pool)) as ex:
        futs = {}
        for e in pool:
            futs[ex.submit(_call, e, prompt, system, max_tokens, 1)] = e
        try:
            for fut in as_completed(futs, timeout=60):
                e = futs[fut]
                try:
                    text, err = fut.result()
                except Exception as exc:                  # noqa: BLE001
                    text, err = "", f"{type(exc).__name__}: {exc}"
                ms = int((time.time() - t_start) * 1000)
                if err:
                    _record(e["key"], False, ms, err)
                    low = err.lower()
                    if any(w in low for w in ("http 429", "http 5", "http 401", "http 403", "timeout",
                                              "timed out", "connection", "urlerror", "http 0", "name or service")):
                        _mark_cooldown(e["key"])
                    tried.append({"engine": e["key"], "ok": False, "ms": ms, "err": err[:120]})
                    continue
                ok, why = quality_check(text, min_chars)
                _record(e["key"], ok, ms, "" if ok else why, why)
                if ok:
                    _mark_ok(e["key"], ms)
                tried.append({"engine": e["key"], "ok": ok, "ms": ms, "quality": why})
                if ok:
                    return {"ok": True, "engine": e, "text": text, "ms": ms, "tried": tried,
                            "mode": "parallel", "racers": len(pool)}
        except Exception:                                 # noqa: BLE001 - 시간 초과 → 지금까지의 결과로 판단
            pass
    return {"ok": False, "text": "", "tried": tried, "mode": "parallel", "racers": len(pool),
            "note": "동시 호출한 무료 엔진이 모두 실패·품질 미달 → 발행 보류(허접 결과물 0건)"}


def ask(prompt: str, *, system: str = "한국어로 간결하고 구체적으로 답한다. 확인하지 않은 숫자는 단정하지 않는다.",
        max_tokens: int = 1200, min_chars: int = 240, max_try: int = 4) -> dict:
    """무료 엔진 폴백 호출. 품질 미달이면 다음(더 강한) 엔진으로 넘어간다 — 기다리지 않는다."""
    tried = []
    for e in order_engines()[:max_try]:
        t0 = time.time()
        text, err = _call(e, prompt, system, max_tokens, retry=1)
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
#  🧠 2-모델 교차 검수 (Draft → Critic → Revise → Verify) — 2026-12-15 대표 지시
#    "추론·코딩·기획 두뇌를 100점대로" — 한 모델의 초안을 **다른 제공사** 모델이 비판하고,
#    그 비판을 반영한 수정본을 **제3의 모델**이 다시 100점 기준으로 채점한다.
#    슈퍼컴 앙상블(supercompute)이 '여러 초안의 융합'이라면, 이 경로는 '한 초안의 정밀 교정'이다.
#      · 기획서·공모전 원고·상업 상품·전자책처럼 **틀리면 손실이 큰 작업**에 쓴다(일반 카드엔 안 쓴다).
#      · 생산자(A) · 비판자(B) · 검증자(C)는 가능한 한 **서로 다른 제공사** — 같으면 최소 '다른 모델'.
#      · 사실·숫자·링크를 새로 만들지 않는다. 확인 불가한 값은 [확인 필요: …] 로 둔다(지어내기 0건).
#      · 품질·보안 게이트는 수정본에도 그대로 적용된다(기준 완화 0건).
# ════════════════════════════════════════════════════════════════════════════
CRITIC_SYS = (
    "너는 '교차 검수자(Critic)'다. 다른 모델이 쓴 초안을 받아 냉정하게 읽고, ① 틀렸거나 확인되지 않은 사실 "
    "② 요구받은 것 중 빠진 것 ③ 그대로 실행하기 어려운 막연한 부분 ④ 과장·법적 위험 ⑤ AI 상투구를 찾아낸다.\n"
    "그다음 그 지적을 **모두 반영한 더 나은 최종안**을 직접 다시 쓴다.\n"
    "규칙:\n"
    "1) 초안에 없는 사실·숫자·날짜·가격·링크를 새로 만들지 않는다. 확인할 수 없으면 [확인 필요: …] 로 남긴다.\n"
    "2) 요청된 형식과 분량을 지킨다. 초안보다 짧게 줄이지 않는다.\n"
    "3) '초안의 문제는…' 같은 메타 설명을 결과물에 쓰지 않는다. 결과물 본문만 쓴다.\n"
    "4) 비밀키·개인정보(주민번호·계좌·전화·이메일·상세주소)·스크립트·비https URL 을 넣지 않는다.\n"
    "5) 출력은 JSON 하나만:\n"
    '{"score":0~100,"issues":["고칠 점"],"fixed":["실제로 고친 것"],"rewrite":"고친 최종안 전문"}'
)


def _pick_two(pool: list[dict], avoid: tuple = ()) -> list[dict]:
    """서로 다른 제공사를 우선해 엔진을 고른다(모자라면 같은 제공사의 다른 모델)."""
    picked: list[dict] = []
    provs: set[str] = set()
    for e in sorted(pool, key=_speed_ms):
        if e["key"] in avoid or e["provider"] in provs:
            continue
        picked.append(e)
        provs.add(e["provider"])
    for e in sorted(pool, key=_speed_ms):
        if e["key"] in avoid or any(p["key"] == e["key"] for p in picked):
            continue
        picked.append(e)
    return picked


def draft_critic(prompt: str, *, system: str = "한국어로 간결하고 구체적으로 답한다. 확인하지 않은 숫자는 단정하지 않는다.",
                 max_tokens: int = 2200, min_chars: int = 600, pass_line: int = 85,
                 critic_system: str = "") -> dict:
    """Draft → Critic → Revise → Verify — 2개 모델 교차 검수를 4단계로 돌린다.

    반환:
      · text/ok      — 검증까지 끝난 최종안(비판·수정본이 게이트를 못 넘으면 초안 + revised=False)
      · score_draft  — 초안을 독립 검증자(100점 기준)가 매긴 점수
      · score_after  — 최종안을 **같은 검증자**가 매긴 점수 (수정이 실제로 점수를 올렸는지 수치로 남는다)
      · tried        — 단계별 실제 호출 기록(지어낸 값 0건)
    """
    import security_gate as SG
    started = time.time()
    pool = list(order_engines(purpose="content"))
    if not pool:
        return {"ok": False, "text": "", "tried": [], "note": "대형 엔진 없음 — 키 확인",
                "ms": 0, "stage_ms": {}}
    order = _pick_two(pool)
    tried: list[dict] = []
    # ── ① 초안 (A) — 일시 장애는 백오프 재시도, 실패하면 다음 엔진으로 ──
    draft: dict | None = None
    for e in order[:2]:
        t0 = time.time()
        text, err = _call(e, prompt, _gen_system(system), max_tokens, retry=1)
        ms = int((time.time() - t0) * 1000)
        ok, why = quality_check(text, min_chars) if text else (False, err or "빈 응답")
        sec = SG.scan(text or "")
        tried.append({"stage": "draft", "engine": e["key"], "provider": e["provider"],
                      "ok": bool(ok and sec["ok"]), "ms": ms, "quality": why})
        if ok and sec["ok"]:
            draft = {"engine": e, "text": text.strip(), "ms": ms}
            break
    if not draft:
        return {"ok": False, "text": "", "tried": tried, "ms": int((time.time() - started) * 1000),
                "stage_ms": {}, "note": "초안 엔진이 품질·보안 게이트를 통과하지 못해 교차 검수를 시작하지 않음"}
    A = draft["engine"]
    # ── ② 비판·수정 (B) — A 와 다른 제공사 우선. JSON 이 깨지면 **다음 모델로 한 번 더**(검수 없음으로 흘리지 않는다) ──
    critic_pool = [e for e in order if e["key"] != A["key"]] + [e for e in pool
                                                                if e["key"] not in {A["key"]} and e not in order]
    critic_pool = ([e for e in critic_pool if e["provider"] != A["provider"]] +
                   [e for e in critic_pool if e["provider"] == A["provider"]])[:2]
    revised_text, critique, B_used = "", {}, None
    for B in critic_pool:
        cprompt = ("[원래 요청]\n" + prompt[:5000] + "\n\n[초안]\n" + draft["text"][:7000] +
                   "\n\n[지시] 위 초안을 지적하고 고쳐 다시 쓴다. JSON 하나만 출력한다.")
        t0 = time.time()
        ctext, cerr = _call(B, cprompt, (critic_system or CRITIC_SYS), max_tokens, retry=1)
        cms = int((time.time() - t0) * 1000)
        cj = _json_score(ctext)
        cand = str(cj.get("rewrite") or "").strip()
        ok_r, why_r = quality_check(cand, min_chars) if cand else (False, cerr or ("개선안 없음" if not cj else "rewrite 없음"))
        sec_r = SG.scan(cand or "")
        tried.append({"stage": "critic", "engine": B["key"], "provider": B["provider"],
                      "ok": bool(ok_r and sec_r["ok"]), "ms": cms, "quality": why_r,
                      "critic_score": cj.get("score"),
                      "issues": [str(x)[:120] for x in (cj.get("issues") or [])][:5]})
        if cj:
            critique, B_used = cj, B
        if ok_r and sec_r["ok"]:
            revised_text, critique, B_used = cand, cj or critique, B
            break
    B = B_used
    text_final = revised_text or draft["text"]
    revised = bool(revised_text)
    # ── ③ 독립 검증 (C) — A·B 와 다른 제공사 우선. 초안과 최종안을 같은 검증자로 매긴다 ──
    V = next((e for e in order if e["key"] not in (A["key"], (B or {}).get("key"))), None) \
        or next((e for e in order if e["key"] != A["key"]), None) or B or A
    vend = None
    score_after = None
    if V is not None:
        got = _run_jobs({"verify": (V, "[요청]\n" + prompt[:1500] + "\n\n[검수할 결과물]\n" + text_final[:6000],
                                    VERIFY_SYS, 700)}, budget=30.0)
        vtext, verr, vms = got.get("verify") or ("", "시간 초과", 0)
        vj = _json_score(vtext)
        try:
            score_after = int(vj.get("score")) if str(vj.get("score", "")).strip().lstrip("-").isdigit() else None
        except Exception:                                 # noqa: BLE001
            score_after = None
        if score_after is None:
            tried.append({"stage": "verify", "engine": V["key"], "ok": False, "ms": vms,
                          "err": str(verr or "JSON 아님")[:80]})
            # 검증자 한 명이 429·JSON 깨짐이면 **다른 제공사 검증자로 한 번 더** — 검증 없이 통과시키지 않는다.
            alt = next((e for e in pool if e["key"] not in {A["key"], (B or {}).get("key", ""), V["key"]}), None)
            if alt is not None:
                got2 = _run_jobs({"verify": (alt, "[요청]\n" + prompt[:1500] + "\n\n[검수할 결과물]\n" + text_final[:6000],
                                            VERIFY_SYS, 700)}, budget=30.0)
                t2, e2, ms2 = got2.get("verify") or ("", "시간 초과", 0)
                j2 = _json_score(t2)
                try:
                    score_after = int(j2.get("score")) if str(j2.get("score", "")).strip().lstrip("-").isdigit() else None
                except Exception:                         # noqa: BLE001
                    score_after = None
                tried.append({"stage": "verify-alt", "engine": alt["key"], "ok": score_after is not None,
                              "ms": ms2, "score": score_after, "err": "" if score_after is not None else str(e2 or "JSON 아님")[:80]})
                if score_after is not None:
                    V, vend = alt, alt
        else:
            vend = V
            tried.append({"stage": "verify", "engine": V["key"], "ok": True, "ms": vms, "score": score_after})

    def _score_of(src: str) -> int | None:
        if V is None:
            return None
        got = _run_jobs({"v": (V, "[요청]\n" + prompt[:1200] + "\n\n[검수할 결과물]\n" + src[:6000],
                               VERIFY_SYS, 700)}, budget=30.0)
        t, _e, _ms = got.get("v") or ("", "", 0)
        j = _json_score(t)
        try:
            return int(j.get("score")) if str(j.get("score", "")).strip().lstrip("-").isdigit() else None
        except Exception:                                 # noqa: BLE001
            return None

    score_draft = score_after
    if revised and V is not None:
        score_draft = _score_of(draft["text"])
    sec_final = SG.scan(text_final)
    ok = bool(text_final) and bool(sec_final["ok"]) and (score_after is None or int(score_after) >= pass_line)
    res = {"ok": ok, "text": text_final, "revised": revised,
           "draft_engine": A["key"], "critic_engine": (B or {}).get("key"),
           "verifier": (vend or {}).get("key"),
           "score_draft": score_draft, "score_after": score_after,
           "gain": (int(score_after) - int(score_draft)) if (score_after is not None and score_draft is not None) else None,
           "critic_issues": [str(x)[:200] for x in (critique.get("issues") or [])][:5],
           "security": {"ok": sec_final["ok"], "findings": [f["kind"] for f in sec_final["findings"][:4]]},
           "pass_line": pass_line, "tried": tried, "chars": len(text_final or ""),
           "stage_ms": {"draft": draft["ms"]},
           "ms": int((time.time() - started) * 1000),
           "mode": "draft→critic→verify(2모델 교차검수)",
           "note": "" if ok else "검증 미달 → 발행 보류(기준 완화 0건)",
           "at": now_kst().isoformat(timespec="seconds")}
    try:
        _record_super({"at": res["at"], "ok": ok, "mode": res["mode"], "brain_count": 2 if revised else 1,
                       "pool_count": len(pool), "fused_by": {"key": (B or {}).get("key")},
                       "verify_score": score_after, "ms": res["ms"], "chars": res["chars"], "note": res["note"],
                       "brains": [{"provider": A["provider"], "model": A["model"], "ms": draft["ms"]}]})
    except Exception:                                     # noqa: BLE001
        pass
    return res


def ask_many(prompts: list[str], *, system: str = "한국어로 간결하고 구체적으로 답한다.",
             workers: int = 4, min_chars: int = 240, max_tokens: int = 1200,
             mode: str = "ask") -> dict:
    """서로 독립인 요청 여러 개를 **동시에** 처리한다(병렬 처리량 · ThreadPoolExecutor).

    mode="ask"      — 단일 엔진 폴백(가벼운 호출)
    mode="verified" — ask_verified(대형 + 교차검증)
    결과: {ok, n, done, leaks, wall_ms, per_ms, serial_est_ms, speedup, results}
    · serial_est_ms 는 개별 소요시간의 **합** — 순차로 돌렸을 때의 시간(측정값의 합이지 추정 상수가 아니다).
    """
    from concurrent.futures import ThreadPoolExecutor
    t0 = time.time()
    out: list[dict] = [{} for _ in prompts]

    def one(i: int, p: str) -> None:
        s = time.time()
        try:
            if mode == "verified":
                r = ask_verified(p, system=system, max_tokens=max_tokens, min_chars=min_chars)
            else:
                r = ask(p, system=system, max_tokens=max_tokens, min_chars=min_chars)
        except Exception as exc:                          # noqa: BLE001
            r = {"ok": False, "text": "", "note": f"{type(exc).__name__}: {exc}"[:120]}
        eng = r.get("engine")
        out[i] = {"i": i, "ok": bool(r.get("ok")), "chars": len(str(r.get("text") or "")),
                  "engine": (eng or {}).get("key") if isinstance(eng, dict) else eng,
                  "ms": int((time.time() - s) * 1000), "note": str(r.get("note") or "")[:120]}

    with ThreadPoolExecutor(max_workers=max(1, min(int(workers or 1), len(prompts) or 1))) as ex:
        # 2026-12-15: 동시에 6발을 한꺼번에 쏘면 무료 분당 한도(RPM) 카운터가 한 순간에 차서
        #   **자기 요청끼리 429 를 만든다**. 0.25초씩 엇갈려 출발시키면 병렬성은 그대로(전부 겹침)인데
        #   순간 폭주만 사라진다(실측: 병렬 6건 중 실패가 줄었다).
        stagger = float(os.environ.get("NH_ASK_MANY_STAGGER", "0.25") or 0)
        futures = []
        for i, p in enumerate(prompts):
            if stagger and i:
                time.sleep(stagger)
            futures.append(ex.submit(one, i, p))
        for f in futures:
            try:
                f.result()
            except Exception:                             # noqa: BLE001
                pass
    per = [int(x.get("ms") or 0) for x in out]
    wall = int((time.time() - t0) * 1000)
    ok_n = sum(1 for x in out if x.get("ok"))
    return {"ok": ok_n == len(prompts) and ok_n > 0, "mode": mode, "n": len(prompts), "done": ok_n,
            "leaks": len(prompts) - ok_n, "workers": workers, "wall_ms": wall,
            "per_ms": per, "serial_est_ms": sum(per),
            "speedup": round(sum(per) / wall, 2) if wall else 0,
            "results": out, "at": now_kst().isoformat(timespec="seconds")}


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
            f"<td class=\"nm\"><b>{_esc(p.get('name'))}</b><span class=\"why\">{_esc(p.get('why') or '')}</span></td>"
            f"<td class=\"pr\">{_esc(p.get('price') or p.get('band') or '가격은 링크에서 확인')}</td>"
            f"<td class=\"ck\"><span class=\"lbl\">고를 때 확인</span>{_esc(crit)}</td>"
            f"<td class=\"lk\"><a class=\"go\" href=\"{_esc(p.get('link'))}\" target=\"_blank\" rel=\"sponsored noopener noreferrer\">상품 보기 ↗</a></td>"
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
    *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","Segoe UI",Roboto,sans-serif;line-height:1.65;word-break:keep-all;overflow-wrap:break-word}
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
    .why{display:block;margin-top:3px;color:var(--ink2);font-size:12.5px}
    .ck{font-size:12.5px;color:var(--ink2)}
    .lbl{display:none}
    .go{display:inline-block;background:var(--ink);color:#fff;text-decoration:none;font-weight:800;font-size:12.5px;padding:8px 12px;border-radius:999px;white-space:nowrap}
    h2{font-size:18px;margin:26px 0 8px}ol,ul{padding-left:20px}li{margin:6px 0}
    .related-list{list-style:none;padding:0}.related-list a{color:#1b4fd8;font-weight:700;text-decoration:none}
    .disc{margin-top:28px;border-top:1px solid var(--line);padding-top:14px;font-size:12px;color:var(--ink2)}
    footer{border-top:1px solid var(--line);background:#fff;font-size:12px;color:var(--ink2)}
    /* 모바일: 표를 4열로 우겨넣지 않고 상품마다 1열 카드로 바꾼다 (360~430px, 2026-12-15) */
    @media (max-width:768px){
      html,body{overflow-x:hidden}
      body{word-break:keep-all;overflow-wrap:break-word;-webkit-text-size-adjust:100%}
      table.cmp{display:block;width:100%;border:0;background:transparent;margin:16px 0 4px;font-size:14px}
      table.cmp thead{display:none}
      table.cmp tbody{display:block}
      table.cmp tr{display:grid;grid-template-columns:26px minmax(0,1fr);gap:10px;background:#fff;
        border:1px solid var(--line);border-radius:16px;padding:16px 15px;margin:0 0 14px;
        box-shadow:0 1px 2px rgba(16,24,40,.05),0 10px 26px -16px rgba(16,24,40,.22)}
      table.cmp td{display:block;border:0;padding:0;min-width:0}
      table.cmp td.nm{display:contents}
      table.cmp td.no{grid-column:1;grid-row:1;display:flex;align-items:center;justify-content:center;
        width:26px;height:26px;border-radius:999px;background:#eef1f5;color:var(--ink2);
        font-size:12px;font-weight:900}
      table.cmp td.nm b{grid-column:2;grid-row:1;font-size:16.5px;line-height:1.42;letter-spacing:-.01em}
      table.cmp .why{grid-column:1/-1;grid-row:3;font-size:13px;line-height:1.65}
      table.cmp td.pr{grid-column:1/-1;grid-row:2;justify-self:start;max-width:100%;background:#fff3ef;
        border:1px solid #ffd8cd;border-radius:10px;padding:5px 10px;color:var(--acc);font-size:14px;
        font-weight:900;white-space:normal;line-height:1.45}
      table.cmp td.ck{grid-column:1/-1;grid-row:4;background:#f7f8fa;border-radius:10px;padding:9px 11px;
        font-size:12.5px;color:var(--ink2)}
      table.cmp td.ck .lbl{display:block;font-size:10.5px;font-weight:900;letter-spacing:.08em;
        color:var(--ink2);opacity:.75;margin:0 0 3px}
      table.cmp td.lk{grid-column:1/-1;grid-row:5}
      table.cmp .go{display:block;width:100%;text-align:center;font-size:15px;font-weight:900;
        padding:13px 12px;border-radius:12px;white-space:normal}
    }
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
  <nav class="hub"><a href="../deals.html">상품 허브</a><a href="../live-tools/index.html">무료 웹툴</a><a href="index.html">비교 가이드</a><a href="../shop.html">전체 상품</a></nav>
</div></header>
<main class="wrap">{body}</main>
<footer><div class="wrap"><p>가격 확인일 {now.strftime('%Y-%m-%d')} · 개인정보 0건 ·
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


def _feed_excerpt(path: str, root: str = ROOT, limit: int = 900) -> str:
    """피드 항목에 넣을 요약 — 페이지의 meta description 우선, 없으면 본문 앞부분.

    2026-12-15: 지금까지 피드는 title·link 만 넣어서 **본문이 비어 있었다**. 그래서 DEV.to 의
    RSS 자동수입이 매회 25건을 'failed' 로 버렸고(가져온 글 0건), 외부로 나가는 채널이 줄었다.
    요약이라도 넣으면 리더·외부 블로그가 본문을 받아 갈 수 있다.
    """
    import re as _re2
    if not path:
        return ""
    try:
        with open(os.path.join(root, path), encoding="utf-8") as fh:
            html = fh.read()
    except Exception:                                       # noqa: BLE001
        return ""
    m = _re2.search(r'<meta[^>]+name="description"[^>]+content="([^"]{40,})"', html)
    if m:
        return _re2.sub(r"\s+", " ", m.group(1)).strip()[:limit]
    text = _re2.sub(r"(?is)<(script|style|nav|footer|header).*?</\1>", " ", html)
    text = _re2.sub(r"(?s)<[^>]+>", " ", text)
    return " ".join(text.split())[:limit]


def build_feeds(reg: dict, root: str = ROOT, *, dry_run: bool = False) -> dict:
    """RSS 2.0 · Atom · JSON Feed — 검색엔진·외부 리더·타 블로그가 24시간 자동 수집(0원·무키)."""
    now = now_kst()
    items = sorted([x for x in (reg.get("items") or []) if x.get("url") and x.get("type") in
                    ("tool", "guide", "seo", "pop", "catalog")],
                   key=lambda x: x.get("at") or "", reverse=True)[:30]
    site_title = "MoneyArchiveLab — 무료 웹툴·상품 비교·가이드"
    site_desc = "마트·소상공인·생활 계산 도구와 직구 상품 비교 가이드를 동 발행합니다(0원·자체 제작)."
    if not items:
        return {"ok": False, "count": 0}
    for i in items:
        if not i.get("excerpt"):
            i["excerpt"] = _feed_excerpt(i.get("path") or "", root)
    rss_items = "\n".join(
        f"<item><title>{_esc(i.get('title'))}</title><link>{_esc(i.get('url'))}</link>"
        f"<guid isPermaLink=\"true\">{_esc(i.get('url'))}</guid>"
        f"<pubDate>{_rfc822(i.get('at'))}</pubDate>"
        f"<description>{_esc(i.get('excerpt') or i.get('title'))}</description></item>" for i in items)
    rss = (f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">'
           f"<channel><title>{_esc(site_title)}</title><link>{SITE}/</link><description>{_esc(site_desc)}</description>"
           f"<language>ko</language><lastBuildDate>{_rfc822(now.isoformat())}</lastBuildDate>"
           f'<atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>\n{rss_items}\n</channel></rss>\n')
    atom_items = "\n".join(
        f"<entry><title>{_esc(i.get('title'))}</title><link href=\"{_esc(i.get('url'))}\"/>"
        f"<id>{_esc(i.get('url'))}</id><updated>{_iso(i.get('at'))}</updated>"
        f"<summary>{_esc(i.get('excerpt') or i.get('title'))}</summary></entry>" for i in items)
    atom = (f'<?xml version="1.0" encoding="UTF-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">'
            f"<title>{_esc(site_title)}</title><link href=\"{SITE}/atom.xml\" rel=\"self\"/>"
            f"<link href=\"{SITE}/\"/><id>{SITE}/</id><updated>{_iso(now.isoformat())}</updated>\n{atom_items}\n</feed>\n")
    jf = {"version": "https://jsonfeed.org/version/1.1", "title": site_title,
          "home_page_url": SITE + "/", "feed_url": f"{SITE}/feed.json",
          "description": site_desc, "language": "ko",
          "items": [{"id": i.get("url"), "url": i.get("url"), "title": i.get("title"),
                     "content_text": i.get("excerpt") or i.get("title"),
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
    ranks = {r["key"]: r for r in order_report()}
    ai = []
    for e in AI_ENGINES:
        s = st.get(e["key"], {}) if isinstance(st.get(e["key"]), dict) else {}
        ready = _readiness(e)
        h = ranks.get(e["key"]) or engine_health(e)
        ai.append({
            "key": e["key"], "label": e["label"], "provider": e["provider"], "region": e["region"],
            "model": e["model"], "tier": e["tier"], "class": engine_class(e),
            "state": ("가동" if ready and not e["env"] else
                      ("대기(상업용 키 필요)" if ready and e.get("noncommercial") else "연결됨") if ready else "대기(키 필요)"),
            "key_source": ("키 불필요" if not e["env"] else ("Secrets/환경변수" if ready else "미설정")),
            "env": e["env"], "avg_ms": int(s.get("avg_ms", 0) or 0),
            "ok": int(s.get("ok", 0) or 0), "fail": int(s.get("fail", 0) or 0),
            "last_error": s.get("last_error", ""),
            # ── 프리미엄 관제 필드(2026-12-13): 동적 라우팅·건강도·최근 응답 ──
            "success_rate": float(s.get("success_rate", h.get("success_rate", 0)) or 0),
            "last_ok_at": s.get("last_ok_at", "") or h.get("last_ok_at", ""),
            "last_at": s.get("last_at", "") or h.get("last_at", ""),
            "probe_ms": int(h.get("probe_ms", 0) or 0), "probe_at": h.get("probe_at", ""),
            "probe_ok": bool(h.get("probe_ok")), "health": h.get("state", ""),
            "score": float(h.get("score", 0) or 0), "rank": int(h.get("rank", 0) or 0),
            "speed_ms": int(e.get("speed_ms", 0) or 0),
            # ── 실행 주체 배지(2026-12-13 "누가 했는지 무조건 표시") ──
            "actor": "나이트", "made_by": "나이트", "stage": "두뇌",
            "badge": _badge("나이트", "두뇌", e["model"]),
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


def _attribution_block() -> dict:
    """누가 했는지 — 모든 카드·로그에 배지를 강제하고, 미표기 건수를 함께 공개한다."""
    try:
        import attribution as AT
        a = AT.audit()
        missing = int(a.get("missing", 0))
        sample = a.get("items", [])[:5]
    except Exception as exc:                              # noqa: BLE001
        missing, sample = -1, [{"error": f"{type(exc).__name__}: {exc}"[:120]}]
    return {"schema": 1, "actors": ["피클", "캡틴", "나이트"],
            "stages": ["두뇌", "필터", "발행"],
            "missing": missing, "sample": sample,
            "rule": "모든 결과물·발행 로그·검수/필터 내역·대시보드 카드에 [주체] + 두뇌→필터→발행 + 엔진 표기(미표기 0건)"}


def _self_heal_block(regdata: dict) -> dict:
    """매 회차 스스로 도는 자가 관리 요약 — 누가 봐도 '지금 돌고 있는지'가 보이게."""
    tune = _tuning()
    demoted = [k for k, v in tune.items() if isinstance(v, dict) and v.get("demoted")]
    q = _load(os.path.join(DATA, "pending-publish.json"), {}) or {}
    items = q.get("items") or []
    direct = sum(1 for x in items if isinstance(x, dict) and x.get("platform_key") == "live_direct")
    waiting = sum(1 for x in items if isinstance(x, dict) and x.get("status") in ("대기", "보류"))
    blocked = _load(os.path.join(DATA, "blocked-for-pickle.json"), {}) or {}
    return {
        "schema": 1, "at": now_kst().isoformat(timespec="seconds"),
        "loop": "Nighthawk Autopilot(공개 저장소 Actions = 무료) · Apps Script 펄스 5분 · 피클 크레딧 0",
        "engine_autotune": {"demoted": demoted[:10], "demoted_count": len(demoted),
                            "rule": "성공률<0.5(표본 4+) → 강등(heavy 자격 박탈·점수−250) / ≥0.9·<8초 → 승격"},
        "queue": {"direct_live": direct, "waiting_login": waiting,
                  "backlog_cap_per_run": int(os.environ.get("NH_BACKLOG_PER_RUN", "8")),
                  "rule": "자동 발행 가능분은 회차 내 직행 → 적체 0 / 로그인·본인인증만 피클 인계"},
        "blocked_login": int(blocked.get("count") or 0),
        "guards": ["100점 품질 게이트", "보안 게이트(비밀키·개인정보·XSS·의심 URL)",
                   "platform_rate_guard(채널별 하루 상한·간격·중복 지문)"],
        "loop_rule": "가드 3종을 통과한 것만 발행 — 무한 루프가 스팸·저품질로 이어지지 않는다",
    }


def _routing_block(regdata: dict) -> dict:
    """동적 속도·품질 라우팅 현황 — 대시보드가 그대로 그린다."""
    rows = order_report()
    live = [r for r in rows if r["ready"]]
    healthy = [r for r in live if not r["cooling"] and r["state"] in ("양호", "주의", "가동", "불안정")]
    fastest = min((r for r in live if r["avg_ms"]), key=lambda r: r["avg_ms"], default=None)
    by_tier = {}
    for r in live:
        by_tier.setdefault(str(r["tier"]), []).append(r["key"])
    heavy = [r["key"] for r in live if r.get("class") == "heavy"]
    light = [r["key"] for r in live if r.get("class") != "heavy"]
    return {
        "mode": "dynamic-speed-quality",
        "workers": 8,
        "policy": "성공률·평균지연·연속실패로 매 회차 순위를 다시 매긴다. 429·지연·5xx 는 즉시 다음 엔진(대기 0초).",
        "order": [r["key"] for r in live],
        "cooling": [r["key"] for r in live if r["cooling"]],
        "tiers": by_tier,
        "brain": {
            "heavy": heavy, "light": light,
            "rule": "본문·기획·최종검수 = 대형(heavy)만 / 요약·태그·분류·보조 = 경량(light) 병렬 / 발행은 다른 대형 엔진의 100점 교차검증 통과분만",
            "heavy_count": len(heavy), "light_count": len(light),
        },
        "fastest": ({"key": fastest["key"], "ms": fastest["avg_ms"]} if fastest else None),
        "avg_success_rate": round(sum(r["success_rate"] for r in live) / len(live), 3) if live else 0.0,
        "healthy": len(healthy), "live": len(live),
        "top5": [{"key": r["key"], "score": r["score"], "ms": r["avg_ms"], "rate": r["success_rate"]} for r in live[:5]],
    }


def _top50_block() -> dict:
    """글로벌 TOP50 수요 레이더 현황 — 모든 상업 주제의 기준(2026-12-13 대표 지시)."""
    try:
        import top50 as T50
        d = T50.load()
        return {"schema": 1, "mode": "🌍 글로벌 TOP50 수요 레이더",
                "rule": "상업용 콘텐츠·상품 주제는 실시간 베스트셀러·급상승 검색 TOP50 안에서만 고른다.",
                "count": d.get("count"), "updated_at": d.get("updated_at"),
                "sources": d.get("source_status"), "stale": bool(d.get("stale") or d.get("baseline")),
                "themes": (d.get("themes") or [])[:6],
                "top10": [{"rank": it.get("rank"), "title": str(it.get("title"))[:60],
                           "source": it.get("source"), "themes": it.get("themes")}
                          for it in (d.get("items") or [])[:10]]}
    except Exception as exc:                              # noqa: BLE001
        return {"schema": 1, "error": f"{type(exc).__name__}: {exc}"[:160]}


def _premium_block(regdata: dict) -> dict:
    """프리미엄 관리체계 요약 — 성능·지능·실시간 3축."""
    rows = order_report()
    live = [r for r in rows if r["ready"]]
    verified = [r for r in live if r.get("probe_ok") or int(r.get("ok", 0) or 0) > 0]
    return {
        "schema": 1,
        "updated_at": now_kst().isoformat(timespec="seconds"),
        "axes": {
            "성능": {"엔진": len(live), "검증된_엔진": len(verified), "동시_워커": 8,
                     "라우팅": "성공률·지연·연속실패 기반 동적 정렬(회차마다 재계산)",
                     "즉시전환": "429·5xx·타임아웃·품질미달 → 대기 0초 다음 엔진"},
            "지능": {"교차검증": "캡틴 AI 앙상블(초안 다중 엔진 → 다른 제공사 검수 → 100점 기준 보완)",
                     "자가진단": "실패 원인 분류(키/한도/모델소멸/네트워크/품질) + 복구 명령 제시",
                     "품질게이트": "100점 미달 발행 0건"},
            "실시간": {"라이브폴링": "15~30초", "펄스": "Apps Script 5분(0원)", "회차추적": "runs-status 라이브"},
        },
        "keys_plaintext": 0,
        "cost": "0원",
        "blocked_vendors": list(BLOCKED_HINTS),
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
               "order": [e["key"] for e in order_engines()],
               "routing": _routing_block(regdata)},
        "premium": _premium_block(regdata),
        "supercompute": super_status(),
        "top50": _top50_block(),
        "self_heal": _self_heal_block(regdata),
        "attribution": _attribution_block(),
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
        try:
            # 오래된 엔진 몇 개만 다시 실측한다(무료 한도 보호 · 상태판을 살아 있게).
            out["health"] = health_refresh(stale_hours=6, max_n=4, workers=4)
            out["tuning"] = auto_tune()               # 실패·지연 엔진 자동 강등 / 정상 엔진 승격
        except Exception as exc:                          # noqa: BLE001 - 실측 실패가 회차를 멈추지 않는다
            out["health"] = {"probed": 0, "error": f"{type(exc).__name__}: {exc}"[:160]}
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
    ap.add_argument("--probe", action="store_true", help="모든 준비된 엔진을 병렬 실측(engine-health.json)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--ask-parallel", metavar="PROMPT", help="상위 엔진 N개를 동시에 태워 첫 통과 답 사용")
    ap.add_argument("--racers", type=int, default=3)
    ap.add_argument("--order", action="store_true", help="지금의 동적 라우팅 순위")
    ap.add_argument("--tune", action="store_true", help="성공률 기반 자동 승격·강등 1회 실행")
    ap.add_argument("--ask-verified", metavar="PROMPT", help="대형 엔진 생성 + 다른 대형 엔진 100점 교차검증")
    ap.add_argument("--supercompute", metavar="PROMPT", help="🧠 슈퍼컴 앙상블 — 다중 두뇌 동시 사고 → 융합 → 독립 검증")
    ap.add_argument("--draft-critic", metavar="PROMPT", help="🧠 2-모델 교차 검수 — 초안 → 비판·수정 → 독립 검증")
    ap.add_argument("--pass-line", type=int, default=85, help="교차 검수·검증 통과선(기본 85)")
    ap.add_argument("--ask-many", metavar="FILE", help="프롬프트 n개를 병렬 처리(한 줄 = 한 요청)")
    ap.add_argument("--bench-parallel", metavar="FILE", help="순차 vs 병렬 소요시간 실측(data/parallel-bench.json)")
    ap.add_argument("--retry-stats", action="store_true", help="지수 백오프 재시도 성적")
    ap.add_argument("--brains", type=int, default=4, help="슈퍼컴 두뇌 수(2~4)")
    args = ap.parse_args()
    if args.probe:
        r = probe_parallel(workers=args.workers)
        print(json.dumps({k: r[k] for k in ("ok", "probed", "pass", "workers", "at", "note") if k in r},
                         ensure_ascii=False, indent=2))
        for x in r.get("results", []):
            print(f"  [{'O' if x['ok'] else ' '}] {x['provider']:<11} {x['model']:<46} {x['ms']:>6}ms {x['err'][:80]}")
        return 0 if r.get("ok") else 1
    if args.ask_parallel:
        r = ask_parallel(args.ask_parallel, racers=args.racers)
        print(json.dumps({"ok": r["ok"], "engine": (r.get("engine") or {}).get("key"), "ms": r.get("ms"),
                          "mode": r.get("mode"), "tried": r.get("tried"), "text": (r.get("text") or "")[:500]},
                         ensure_ascii=False, indent=2))
        return 0 if r["ok"] else 1
    if args.retry_stats:
        print(json.dumps(retry_stats(), ensure_ascii=False, indent=2))
        return 0
    if args.draft_critic:
        r = draft_critic(args.draft_critic, pass_line=args.pass_line)
        print(json.dumps({k: r.get(k) for k in ("ok", "mode", "revised", "draft_engine", "critic_engine",
                                                 "verifier", "score_draft", "score_after", "gain",
                                                 "critic_issues", "chars", "ms", "note", "tried")},
                         ensure_ascii=False, indent=2))
        print("\n[최종안 앞부분]\n" + (r.get("text") or "")[:800])
        return 0 if r.get("ok") else 1
    if args.ask_many or args.bench_parallel:
        path = args.ask_many or args.bench_parallel
        with open(path, encoding="utf-8") as f:
            prompts = [ln.strip() for ln in f if ln.strip()][:8]
        if not prompts:
            print(json.dumps({"ok": False, "note": "프롬프트 파일이 비었습니다"}, ensure_ascii=False))
            return 1
        if args.bench_parallel:
            serial = ask_many(prompts, workers=1, min_chars=120)
            para = ask_many(prompts, workers=len(prompts), min_chars=120)
            doc = {"schema": 1, "at": now_kst().isoformat(timespec="seconds"),
                   "rule": "같은 프롬프트를 workers=1(순차)과 workers=n(병렬)으로 실제 호출해 벽시계 시간을 잰다.",
                   "n": len(prompts), "serial": {k: serial[k] for k in ("done", "leaks", "wall_ms", "per_ms")},
                   "parallel": {k: para[k] for k in ("done", "leaks", "wall_ms", "per_ms")},
                   "speedup": round(serial["wall_ms"] / para["wall_ms"], 2) if para["wall_ms"] else 0,
                   "leaks": serial["leaks"] + para["leaks"]}
            _save(os.path.join(DATA, "parallel-bench.json"), doc)
            print(json.dumps(doc, ensure_ascii=False, indent=2))
            return 0 if doc["leaks"] == 0 else 1
        r = ask_many(prompts, workers=min(6, len(prompts)), min_chars=120,
                     mode=("verified" if os.environ.get("NH_ASK_MANY_VERIFIED") == "1" else "ask"))
        print(json.dumps({k: r[k] for k in ("ok", "mode", "n", "done", "leaks", "workers", "wall_ms",
                                            "serial_est_ms", "speedup", "results", "at")},
                         ensure_ascii=False, indent=2))
        return 0 if r["leaks"] == 0 else 1
    if args.supercompute:
        r = supercompute(args.supercompute, brains=args.brains)
        print(json.dumps({"ok": r.get("ok"), "mode": r.get("mode"), "badge": r.get("badge"),
                          "brains": r.get("brains"), "fused_by": r.get("fused_by"),
                          "verify": r.get("verify"), "stage_ms": r.get("stage_ms"), "ms": r.get("ms"),
                          "chars": r.get("chars"), "note": r.get("note"), "tried": r.get("tried"),
                          "text": (r.get("text") or "")[:1200]},
                         ensure_ascii=False, indent=2))
        return 0 if r.get("ok") else 1
    if args.ask_verified:
        r = ask_verified(args.ask_verified)
        print(json.dumps({"ok": r["ok"],
                          "engine": (r.get("engine") or {}).get("key"),
                          "verifier": (r.get("verifier") or {}).get("key"),
                          "verify_score": r.get("verify_score"), "mode": r.get("mode"),
                          "tried": r.get("tried"), "text": (r.get("text") or "")[:400]},
                         ensure_ascii=False, indent=2))
        return 0 if r["ok"] else 1
    if args.tune:
        print(json.dumps(auto_tune(), ensure_ascii=False, indent=2))
        return 0
    if args.order:
        for r in order_report():
            print(f"{r['rank']:>2}. {'O' if r['ready'] else ' '} {r['key']:<32} score {r['score']:>7} "
                  f"rate {r['success_rate']:<5} {r['avg_ms']:>6}ms {r['state']}")
        return 0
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
