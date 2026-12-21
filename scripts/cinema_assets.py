#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""시네마 에셋 — 무료 이미지 생성 경로를 시네마틱 배경으로 끌어온다.

우선순위(비용 0원 · 키가 있으면 자동으로 앞단이 켜진다)
  ① Cloudflare Workers AI — FLUX.1-schnell   (CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID)
  ② Hugging Face Inference — FLUX.1-schnell  (HF_TOKEN)
  ③ Pollinations (FLUX 계열, 키 불필요)        — 오늘 실측 5.0초/장·1080×1920
  ④ 프로시저럴 페인터(cinema.paint_background)  — 네트워크·키가 모두 없을 때

2026-12-15 실측
  · Gemini 이미지(gemini-2.5-flash-image)는 이 키에서 free_tier 한도 0 → 429(불가).
  · CLOUDFLARE_API_TOKEN · HF_TOKEN 은 저장소 Secrets 에 **없다**(있으면 위 ①②가 자동 가동).
  · Pollinations 는 키 없이 200/59KB/5.0초로 성공(세로 9:16).

하는 일
  · 문안(장면)을 영문 시네마 프롬프트로 바꾼다(채널 모티프 + 선택적 LLM 보강).
  · 이미지를 받아 채널 팔레트로 그레이딩하고, 글자 가독성을 위해 하단을 어둡게 눌러
    켄번즈 배경(2배 해상도)으로 가공한다.
  · 같은 프롬프트는 디스크 캐시로 재사용한다(회차 반복 비용 0).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CACHE = os.path.join(ROOT, "data", "cinema-cache")

UA = {"User-Agent": "nighthawk-cinema/1.0 (+https://wewinjps.github.io/nighthawk-command/)"}

# 채널별 그림 모티프 — 문안이 무엇이든 같은 세계관이 이어지게.
MOTIFS = {
    "maeum": ["quiet reading nook at night, single warm lamp, open book, ceramic cup, soft shadows",
              "rain on a window with blurred city lights, warm interior, calm and intimate",
              "old wooden desk with handwritten notes, dried flowers, warm low light, film grain",
              "cozy library aisle at dusk, dust in the light, deep shadows, muted amber tones"],
    "haebom_studio": ["minimal desk at dawn, notebook and pen, soft morning window light, muted green tones",
                      "clean architecture with soft daylight, empty space, calm productivity mood",
                      "single plant by a window, long shadows, quiet morning atmosphere",
                      "espresso cup and open planner on a dark wooden table, warm rim light"],
    "happytree_music": ["night sky over a still lake, mist, deep blue tones, faint stars",
                        "blurred city lights through rain, bokeh, deep indigo night",
                        "moonlit clouds drifting, soft gradient sky, dreamlike calm",
                        "cozy bedroom window at 3am, warm lamp, gentle rain outside"],
    # 2026-12-21 — elysian 개편: 글로벌 AI 반전·미스터리 & 임팩트 숏폼(첫 3초 시각 후킹).
    "elysian": ["empty foggy street at midnight, single streetlight, long shadows, deep teal and black grade",
                "old letter and a film camera on a dark wooden table, dust in a single beam of light",
                "old lighthouse in a storm, lightning far on the horizon, dark navy sky",
                "rain-streaked window, empty chair by the glass, cold blue light, suspense film still"],
    "default": ["cinematic still, soft volumetric light, shallow depth of field, muted color grade",
                "quiet atmospheric scene, gentle haze, film grain, dark negative space for text",
                "abstract light and shadow on a textured wall, warm accents, minimal",
                "distant landscape in soft fog, gradient sky, cinematic mood"],
}

STYLE_TAIL = ("cinematic still, shallow depth of field, volumetric light, 35mm film grain, "
              "muted color grade, vertical 9:16 composition, large empty negative space at center, "
              "no text, no letters, no watermark, no people")


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def providers() -> list[str]:
    """지금 쓸 수 있는 이미지 생성 경로(우선순위 순)."""
    out = []
    if _env("CLOUDFLARE_API_TOKEN") and _env("CLOUDFLARE_ACCOUNT_ID"):
        out.append("cloudflare")
    if _env("HF_TOKEN"):
        out.append("huggingface")
    out.append("pollinations")
    return out


def cache_dir() -> str:
    os.makedirs(CACHE, exist_ok=True)
    return CACHE


def _key(prompt: str, w: int, h: int, seed: int) -> str:
    return hashlib.sha1(f"{prompt}|{w}x{h}|{seed}".encode("utf-8")).hexdigest()[:20]


# ── ① Cloudflare Workers AI (FLUX.1-schnell) ──────────────────────────────────
def _cloudflare(prompt: str, out_path: str, w: int, h: int, seed: int) -> dict:
    acct = _env("CLOUDFLARE_ACCOUNT_ID")
    tok = _env("CLOUDFLARE_API_TOKEN")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    body = json.dumps({"prompt": prompt, "steps": 4}).encode()
    req = urllib.request.Request(url, data=body, headers={**UA, "Authorization": "Bearer " + tok,
                                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.load(r)
    except Exception as exc:                                     # noqa: BLE001
        return {"ok": False, "error": f"cloudflare: {type(exc).__name__}: {str(exc)[:120]}"}
    img = (((d.get("result") or {}).get("image")) or "")
    if not img:
        return {"ok": False, "error": "cloudflare: 이미지 없음"}
    try:
        raw = base64.b64decode(img)
    except Exception:                                            # noqa: BLE001
        return {"ok": False, "error": "cloudflare: base64 오류"}
    with open(out_path, "wb") as f:
        f.write(raw)
    return {"ok": True, "provider": "cloudflare", "bytes": len(raw)}


# ── ② Hugging Face Inference Providers (FLUX.1-schnell) ───────────────────────
def _huggingface(prompt: str, out_path: str, w: int, h: int, seed: int) -> dict:
    tok = _env("HF_TOKEN")
    urls = ["https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell",
            "https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-schnell"]
    body = json.dumps({"inputs": prompt,
                       "parameters": {"width": min(1024, w), "height": min(1792, h)}}).encode()
    last = ""
    for url in urls:
        req = urllib.request.Request(url, data=body, headers={**UA, "Authorization": "Bearer " + tok,
                                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                raw = r.read()
            if raw[:4] in (b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"\x89PNG") or len(raw) > 20000:
                with open(out_path, "wb") as f:
                    f.write(raw)
                return {"ok": True, "provider": "huggingface", "bytes": len(raw)}
            last = raw[:160].decode("utf-8", "ignore")
        except Exception as exc:                                 # noqa: BLE001
            last = f"{type(exc).__name__}: {str(exc)[:120]}"
    return {"ok": False, "error": "huggingface: " + last}


# ── ③ Pollinations (키 불필요 · FLUX 계열) ─────────────────────────────────────
#   실측(2026-12-15): 익명 한도 = 45초에 1장. 402 FREE_LIMIT 가 오면 적힌 대기시간만큼 쉬고
#   한 번 다시 시도한다. POLLINATIONS_API_KEY 가 있으면 헤더에 실어 한도를 올린다.
_LAST_CALL = {"t": 0.0}


def _pace(min_gap: float = 46.0) -> None:
    import time
    gap = min_gap - (time.time() - _LAST_CALL["t"])
    if gap > 0:
        time.sleep(min(gap, 60.0))


def _pollinations(prompt: str, out_path: str, w: int, h: int, seed: int) -> dict:
    import time
    q = urllib.parse.quote(prompt[:900])
    url = (f"https://image.pollinations.ai/prompt/{q}"
           f"?width={w}&height={h}&model=flux&nologo=true&seed={seed}")
    hdrs = dict(UA)
    tok = _env("POLLINATIONS_API_KEY")
    if tok:
        hdrs["Authorization"] = "Bearer " + tok
    for attempt in range(2):
        _pace(0.0 if tok else 46.0)
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=180) as r:
                raw = r.read()
            _LAST_CALL["t"] = time.time()
            if len(raw) < 20000:
                return {"ok": False, "error": f"pollinations: 응답 {len(raw)}바이트(이미지 아님)"}
            with open(out_path, "wb") as f:
                f.write(raw)
            return {"ok": True, "provider": "pollinations", "bytes": len(raw)}
        except urllib.error.HTTPError as exc:
            _LAST_CALL["t"] = time.time()
            body = ""
            try:
                body = exc.read()[:200].decode("utf-8", "ignore")
            except Exception:                                    # noqa: BLE001
                pass
            if exc.code == 402 and attempt == 0:
                m = re.search(r"after (\d+)s", body)
                wait = min(60, int(m.group(1)) + 2) if m else 46
                time.sleep(wait)
                continue
            return {"ok": False, "error": f"pollinations: HTTP {exc.code} {body[:120]}"}
        except Exception as exc:                                 # noqa: BLE001
            _LAST_CALL["t"] = time.time()
            return {"ok": False, "error": f"pollinations: {type(exc).__name__}: {str(exc)[:120]}"}
    return {"ok": False, "error": "pollinations: 재시도 실패"}


_PROVIDER_FN = {"cloudflare": _cloudflare, "huggingface": _huggingface, "pollinations": _pollinations}


def text_to_image(prompt: str, out_path: str, *, size=(1080, 1920), seed: int = 0) -> dict:
    """프롬프트 → 이미지 파일. 캐시가 있으면 즉시, 없으면 쓸 수 있는 경로로 순서대로 시도."""
    w, h = size
    key = _key(prompt, w, h, seed)
    cached = os.path.join(cache_dir(), f"{key}.jpg")
    if os.path.exists(cached) and os.path.getsize(cached) > 20000:
        shutil.copyfile(cached, out_path)
        return {"ok": True, "provider": "cache", "path": out_path, "bytes": os.path.getsize(out_path)}
    errors = []
    for attempt_seed in (seed, seed + 4177):
        for name in providers():
            r = _PROVIDER_FN[name](prompt, out_path, w, h, attempt_seed)
            if r.get("ok"):
                try:
                    shutil.copyfile(out_path, cached)
                except OSError:
                    pass
                r["path"] = out_path
                r["cached_to"] = cached
                return r
            errors.append(r.get("error") or name)
    return {"ok": False, "error": " · ".join(errors)[:400]}


# ─────────────────────────────────────────────────────────────────────────────
# 프롬프트 기획 — 문안 → 영문 시네마 프롬프트
# ─────────────────────────────────────────────────────────────────────────────
def motifs_for(ch: dict, ch_key: str = "") -> list[str]:
    for k in (ch_key, str(ch.get("key") or ""), str(ch.get("name") or "").lower().replace(" ", "_")):
        if k and k in MOTIFS:
            return MOTIFS[k]
    concept = str(ch.get("concept") or "").lower()
    if "미스터리" in concept or "mystery" in concept or "실버버튼" in concept:
        return MOTIFS["elysian"]
    if "수면" in concept or "힐링" in concept or "sleep" in concept or "창작곡" in concept:
        return MOTIFS["happytree_music"]
    if "책" in concept or "book" in concept:
        return MOTIFS["maeum"]
    if "생산성" in concept or "productivity" in concept:
        return MOTIFS["haebom_studio"]
    return MOTIFS["default"]


def _scene_hint(sl: dict) -> str:
    """장면에서 그림 힌트를 뽑는다 — 영문 en 줄이 있으면 가장 좋은 재료."""
    for k in ("visual", "en", "sub", "head"):
        v = re.sub(r"\s+", " ", str(sl.get(k) or "")).strip()
        if v and re.search(r"[A-Za-z]", v):
            return v[:120]
    return ""


def llm_prompts(ch: dict, script: dict, slides: list[dict], *, timeout: int = 60) -> list[str]:
    """무료 LLM(GROQ·OpenRouter·Cohere)로 장면별 영문 프롬프트를 한 번에 만든다. 실패하면 []."""
    key = _env("GROQ_API_KEY") or _env("OPENROUTER_API_KEY")
    if not key:
        return []
    items = [{"n": i + 1, "kicker": sl.get("kicker", ""), "head": sl.get("head", ""),
              "sub": sl.get("sub", ""), "en": sl.get("en", "")} for i, sl in enumerate(slides)]
    sys_prompt = ("You write cinematic still-image prompts for vertical YouTube Shorts. "
                  "Given scenes, return STRICT JSON {\"prompts\": [\"...\"]} with exactly one English prompt per scene, "
                  "each 25-45 words: subject + setting + light + mood + lens (35mm, shallow DOF) + color grade, "
                  "always ending with 'no text, no letters, no watermark, no people, vertical 9:16'. "
                  "Keep one consistent art direction across all scenes.")
    payload = {"model": "llama-3.3-70b-versatile" if _env("GROQ_API_KEY") else "meta-llama/llama-3.3-70b-instruct:free",
               "temperature": 0.7, "max_tokens": 1200,
               "messages": [{"role": "system", "content": sys_prompt},
                            {"role": "user", "content": json.dumps({"concept": ch.get("concept") or "",
                                                                    "scenes": items}, ensure_ascii=False)}]}
    base = "https://api.groq.com/openai/v1/chat/completions" if _env("GROQ_API_KEY") else \
        "https://openrouter.ai/api/v1/chat/completions"
    req = urllib.request.Request(base, data=json.dumps(payload).encode(),
                                 headers={**UA, "Authorization": "Bearer " + key,
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.load(r)
        txt = d["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", txt, flags=re.S)
        obj = json.loads(m.group(0)) if m else {}
        prompts = [str(p).strip() for p in (obj.get("prompts") or []) if str(p).strip()]
        return prompts if len(prompts) == len(slides) else []
    except Exception:                                            # noqa: BLE001
        return []


def plan_prompts(ch: dict, script: dict, slides: list[dict], *, ch_key: str = "",
                 use_llm: bool = True, max_images: int = 8) -> dict:
    """장면 수만큼 프롬프트를 만든다(이미지 수는 max_images 로 제한, 초과분은 순환 재사용)."""
    pool = llm_prompts(ch, script, slides) if use_llm else []
    source = "llm" if pool else "motif"
    if not pool:
        motifs = motifs_for(ch, ch_key)
        pool = []
        for i, sl in enumerate(slides):
            hint = _scene_hint(sl)
            base = motifs[i % len(motifs)]
            pool.append((base + (", " + hint if hint else "") + ", " + STYLE_TAIL).strip())
    prompts = []
    for i in range(len(slides)):
        p = pool[i % max(1, min(max_images, len(pool)))]
        if "no text" not in p.lower():
            p = p + ", " + STYLE_TAIL
        prompts.append(p)
    return {"prompts": prompts, "source": source}


# ─────────────────────────────────────────────────────────────────────────────
# 후처리 — 채널 팔레트로 그레이딩, 글자 자리 어둡게, 비네트·그레인
# ─────────────────────────────────────────────────────────────────────────────
def _hex(c: str, fallback=(255, 255, 255)) -> tuple[int, int, int]:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(c or ""))
    if not m:
        return fallback
    v = m.group(1)
    return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))


def prepare_background(src: str, ch: dict, *, size: tuple[int, int], darken: float = 1.0,
                       seed: int = 0, blend_with_paint: float = 0.55):
    """생성 이미지 → 켄번즈용 배경(2배 해상도). 표지 워터마크 크롭 + 그레이딩 + 가독성 확보.

    생성 모델의 구도는 매번 달라진다(가끔 세로 검은 띠 같은 판이 나온다). 그래서 사진을
    채널 그라데이션과 섞고(기본 45%) 살짝 흐리게 해서, **어떤 사진이 와도 프레임이 무너지지 않게** 한다.
    너무 밋밋한(분산 낮은) 이미지는 사진 대신 그라데이션만 쓴다.
    """
    import numpy as np
    from PIL import Image, ImageFilter

    W, H = size
    im = Image.open(src).convert("RGB")
    # 하단 4%는 생성 서비스 워터마크 자리 — 잘라내고 다시 채운다.
    cut = int(im.height * 0.045)
    if cut > 8:
        im = im.crop((0, 0, im.width, im.height - cut))
    # cover-crop → 2배 캔버스
    tw, th = W, H
    scale = max(tw / im.width, th / im.height)
    nw, nh = max(tw, int(im.width * scale + 0.5)), max(th, int(im.height * scale + 0.5))
    im = im.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - tw) // 2, (nh - th) // 2
    im = im.crop((left, top, left + tw, top + th))

    a = np.asarray(im, dtype=np.float32) / 255.0
    if float(a.std()) < 0.045:            # 거의 단색 — 사진으로 쓸 게 없다
        raise ValueError(f"밋밋한 이미지(std={float(a.std()):.3f})")
    lum0 = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    dark_ratio = float((lum0 < 0.07).mean())
    if dark_ratio > 0.55:                 # 검은 띠가 화면을 덮는 판(생성 실패 그림자)
        raise ValueError(f"어두운 판 무의미(dark={dark_ratio:.2f})")
    th_ = ch.get("theme") or {}
    accent = np.array(_hex(th_.get("accent"), (230, 200, 160)), dtype=np.float32) / 255.0
    bg_top = np.array(_hex(th_.get("bg_top"), (16, 22, 34)), dtype=np.float32) / 255.0

    # 채널 팔레트로 그레이딩 — 색조를 배경색 쪽으로 살짝 당기고 채도를 낮춘다(시네마 톤).
    lum = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    tint = np.where((lum < 0.5)[:, :, None], bg_top * 0.9 + 0.1, accent * 0.25 + 0.75)
    a = a * 0.80 + tint * 0.20
    sat = 0.90
    a = lum[:, :, None] + (a - lum[:, :, None]) * sat
    a = np.clip(a, 0, 1)

    # 프로시저럴 그라데이션과 섞기 — 사진 구도가 이상해도 프레임은 항상 같은 결로 완성된다.
    if blend_with_paint > 0:
        yb = np.linspace(0.0, 1.0, th, dtype=np.float32)[:, None, None]
        midc = (bg_top * 0.45 + np.array(_hex(th_.get("bg_bottom"), (4, 6, 12)), dtype=np.float32) / 255.0 * 0.55) * 1.05
        topc = bg_top
        botc = np.array(_hex(th_.get("bg_bottom"), (4, 6, 12)), dtype=np.float32) / 255.0
        grad = np.where(yb < 0.5, topc + (midc - topc) * (yb / 0.5), midc + (botc - midc) * ((yb - 0.5) / 0.5))
        grad = np.repeat(grad, tw, axis=1)
        k = float(min(0.85, max(0.0, blend_with_paint)))
        a = a * (1 - k) + grad * k

    # 가독성 — 아래로 갈수록 어둡게(글자 자리), 위는 살짝 눌러 하이라이트 보호.
    y = np.linspace(0, 1, th, dtype=np.float32)[:, None]
    fade = (1.0 - 0.58 * np.clip((y - 0.34) / 0.66, 0, 1) ** 1.25) * darken
    a = a * fade[:, :, None]
    # 자막 블록 자리(화면 47% 높이)에 부드러운 스크림 — 사진이 밝아도 글자가 살아남는다.
    scrim = np.exp(-((y - 0.47) ** 2) / (2 * 0.155 ** 2))
    a = a * (1.0 - 0.42 * scrim)[:, :, None]

    # 비네트 + 그레인 — 그라데이션 판과 같은 필름 질감으로 이어 붙인다.
    yy, xx = np.mgrid[0:th, 0:tw].astype(np.float32)
    nx, ny = (xx / tw - 0.5) * 2, (yy / th - 0.5) * 2
    rr = np.sqrt(nx ** 2 + ny ** 2) / np.sqrt(2)
    a = a * (1.0 - 0.38 * np.clip(rr, 0, 1) ** 2.0)[:, :, None]

    out = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "RGB")
    try:
        g = Image.effect_noise((tw, th), 11).convert("RGB")
        out = Image.blend(out, g, 0.035)
    except Exception:                                            # noqa: BLE001
        pass
    # 아주 살짝 흐리게 — 글자 뒤 배경은 초점이 나가 있어야 글자가 앞으로 나온다.
    out = out.filter(ImageFilter.GaussianBlur(radius=max(0.8, W / 1080 * 1.3)))
    return out
