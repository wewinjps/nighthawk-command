#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""사람 말 엔진 — 대본을 '읽는 문어'에서 '말하는 입말'로, TTS를 '낭독'에서 '호흡'으로.

왜 만들었나 (2026-12-15 대표 지시)
  "넘 말이 ai답다. 부자연스러워" — 시네마 샘플 `maeum_mb-shortlife-1214-23.mp4` 를 보고 하신 말씀.
  원인은 두 가지였다.
    ① 대본 — `book_shorts.build_script` 가 `say` 를 비워 두면 `head`(화면 자막)를 그대로 읽었다.
       화면 문구는 '~합니다/~입니다' 로 끝나는 표어라, 읽으면 조간신문 낭독이 된다.
    ② 소리 — `ko-KR-InJoonNeural` 은 문장부호마다 0.9~1.2초를 비우고, 클립 앞뒤에 남은
       무음 위에 다시 고정 0.42초를 더해 '한 문장씩 끊어 읽는' 리듬이 됐다.

무엇을 하는가
  · `humanize()`  — 장면 문구를 사람이 말하듯 다시 쓴다. 무료 LLM(Gemini flash-lite)이 1순위,
    실패하면 규칙 엔진(`rule_spoken`)으로 내려간다. 검증(문어체 0건·길이·개수)을 통과해야 쓴다.
  · `caption()`    — 화면 자막도 문어체를 걷어내고 4~8어절 구절로 떨어뜨린다.
  · `pace()`       — 장면마다 rate/pitch/무음 간격을 다르게 준다(사람은 같은 속도로 말하지 않는다).
  · `flags()`      — 'AI 티' 지표. 회차 로그·검증에 남겨 개악을 잡는다.

0원 원칙: LLM 은 무료 등급 키만, 음성은 edge-tts(무료). 유료 결제 경로는 쓰지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

UA = {"User-Agent": "nighthawk-human-voice/1.0"}

# ── 문어체·AI 요약투 표지 ────────────────────────────────────────────────────
BANNED_END = ("습니다", "입니다", "하십시오", "것입니다", "합니다", "됩니다", "입니다만")
#   위 문자열 목록은 '합니다/입니다' 만 잡는다 — '펼칩니다·아닙니다·씁니다' 처럼 ㅂ 받침이 붙은
#   형태는 아래 정규식이 잡는다(2026-12-15: 처음엔 이걸 놓쳐서 문어체를 통과시켰다).
BANNED_END_RE = re.compile(r"(니다|십시오|하십니까)$")
#   '~에 대하여'는 책 제목에도 그대로 쓰이므로 넣지 않는다(제목을 문어체로 오판하면 개악된다).
BANNED_MID = ("라고 할 수 있", "결론적으로", "다음과 같", "본질적", "매우 중요", "핵심 포인트",
              "살펴보겠", "알아보겠", "말씀드리겠")
# 사람이 말할 때 실제로 쓰는 연결 마디(장면 역할별) — 같은 것을 연달아 쓰지 않는다.
MARKERS = {
    "hook": ["요즘 어떠세요?", "이런 말 들어보셨어요?", "솔직히 말하면요,", "잠깐만요,"],
    "hook2": ["근데요,", "그게 말이죠,", "여기서 하나 더,"],
    "fact": ["근데요,", "여기서 잠깐,", "솔직히", "그래서요,", "그런데 말이죠,"],
    "twist": ["근데 반전이 있어요.", "여기서 하나 짚고 갈게요.", "그런데 말이죠,"],
    "after": ["한번 생각해 보세요.", "그래서 오늘은요,", "이건 좀 달라요."],
    "cover": ["이 책, 한번 펴보세요.", "이 책이에요."],
    "why": ["왜 이 책이냐면요,", "이 책 좋은 이유가요,"],
    "cta": ["더 읽고 싶으시면요,", "링크 남겨둘게요."],
    "close": ["오늘 하루, 한 번만요.", "그 한 가지만요."],
}

_END_MAP = [
    # (앞말, 바뀔 말) — 어간별로 정확한 것부터
    ("아닙니다", "아니에요"),
    ("아닙니까", "아니에요?"),
    ("것입니다", "거예요"),
    ("것이에요", "거예요"),
    ("것이다", "거예요"),
    ("아닌가요", "아닌가요"),
    ("입니다", "예요"),
    ("하십시오", "해 주세요"),
    ("하세요", "해 보세요"),
    ("됩니다", "돼요"),
    ("되었습니다", "됐어요"),
    ("했습니다", "했어요"),
    ("합니다", "해요"),
    ("있습니다", "있어요"),
    ("없습니다", "없어요"),
    ("씁니다", "써요"),
    ("줍니다", "줘요"),
    ("갑니다", "가요"),
    ("옵니다", "와요"),
    ("봅니다", "봐요"),
    ("삽니다", "사요"),
    ("압니다", "알아요"),
    ("모릅니다", "몰라요"),
    ("듣습니다", "들어요"),
    ("깁니다", "겨요"),
]


def syll(text: str) -> int:
    """한국어 음절 수 — 숫자·영문은 대략 1음절씩으로 센다."""
    t = re.sub(r"\s+", "", str(text or ""))
    n = len(re.findall(r"[가-힣]", t))
    n += len(re.findall(r"[0-9A-Za-z]+", str(text or "")))
    return n


def flags(text: str) -> list[str]:
    """'AI 티' 지표 — 비어 있으면 사람 말에 가깝다."""
    t = str(text or "").strip()
    if not t:
        return []
    out = []
    for part in re.split(r"(?<=[.!?…])\s+|,\s*|\.\.\.\s*", t):
        p = part.strip().rstrip(".!?…\"'”’")
        if not p:
            continue
        if any(p.endswith(e) for e in BANNED_END) or BANNED_END_RE.search(p):
            out.append("문어체 종결:" + p[-8:])
    for m in BANNED_MID:
        if m in t:
            out.append("요약투:" + m)
    # 명사로 끝나는 표어("…짧은 편지", "…남의 일로 채운 하루")는 읽으면 어색하다.
    last = re.split(r"[.!?…]\s*", t.strip())[-1].strip()
    if last and not re.search(r"(요|죠|다|까|네요|는데|거든요|잖아요|더라고요|구나)[.!?…]?$", last):
        if len(last) <= 14:
            out.append("명사형 종결:" + last[-10:])
    return out


# ── 한글 음절 분해·합성 (ㅂ니다 → 해요체 활용) ────────────────────────────────
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"


def _split(ch: str) -> tuple[int, int, int] | None:
    o = ord(ch) - 0xAC00
    if not (0 <= o < 11172):
        return None
    return o // 588, (o % 588) // 28, o % 28


def _join(cho: int, jung: int, jong: int = 0) -> str:
    return chr(0xAC00 + cho * 588 + jung * 28 + jong)


def _has_jong(ch: str) -> bool:
    s = _split(ch)
    return bool(s and s[2])


# ㅣ·ㅜ·ㅡ·ㅗ + 어/아 축약 (치+어=쳐, 주+어=줘, 쓰+어=써, 보+아=봐)
_CONTRACT = {"ㅣ": "ㅕ", "ㅜ": "ㅝ", "ㅡ": "ㅓ", "ㅗ": "ㅘ"}


def _attach_ayo(stem: str) -> str:
    """어간 + 아/어요 (모음조화·축약). 실패하면 빈 문자열."""
    if not stem:
        return ""
    # 르 불규칙(다르다→달라요, 모르다→몰라요) — 어간이 '르' 로 끝나는 경우만.
    if stem.endswith("르") and len(stem) >= 2:
        prev = _split(stem[-2])
        if prev:
            cho, jung, jong = prev
            v = _JUNG[jung]
            prev_with_l = _join(cho, jung, _JONG.index("ㄹ"))
            return stem[:-2] + prev_with_l + ("라요" if v in "ㅏㅗ" else "러요")
    last = stem[-1]
    s = _split(last)
    if not s:
        return ""
    cho, jung, jong = s
    if jong:                                      # 받침 있으면 그대로 붙인다
        v = _JUNG[jung]
        return stem + ("아요" if v in "ㅏㅗ" else "어요")
    v = _JUNG[jung]
    if stem.endswith("하"):
        return stem[:-1] + "해요"
    if v in "ㅏㅗ":
        if v == "ㅏ":
            return stem + "요"                    # 가+아=가
        nv = _CONTRACT["ㅗ"]
        return stem[:-1] + _join(cho, _JUNG.index(nv)) + "요"
    if v in _CONTRACT:
        nv = _CONTRACT[v]
        return stem[:-1] + _join(cho, _JUNG.index(nv)) + "요"
    return stem + "어요"


def _bnida_to_spoken(word: str) -> str:
    """'…ㅂ니다/…습니다' 한 낱말을 해요체로. 확신이 없으면 빈 문자열(건드리지 않는다)."""
    if not word.endswith("니다") or len(word) < 3:
        return ""
    body = word[:-2]                              # '니' 앞까지
    if len(body) < 1:
        return ""
    if body.endswith("습"):                        # 받침 있는 어간 + 습니다 (읽습니다 → 읽어요)
        stem = body[:-1]
        return _attach_ayo(stem) if stem else ""
    s = _split(body[-1])
    if not s or s[2] == 0:
        return ""
    cho, jung, _ = s
    # ㅂ 은 어미의 일부 — 같은 모음의 받침 없는 음절을 되살려 어간을 만든다(펼칩 → 펼치).
    stem = body[:-1] + _join(cho, jung, 0)
    return _attach_ayo(stem) if stem else ""


def _to_spoken_endings(text: str) -> str:
    t = str(text or "")
    for a, b in _END_MAP:
        t = t.replace(a, b)
    # 남은 '…ㅂ니다' 는 어간을 살려 활용한다(펼칩니다 → 펼쳐요).
    def _fix(m):
        w = m.group(0)
        r = _bnida_to_spoken(w)
        return r or w
    t = re.sub(r"[가-힣]{2,}니다", _fix, t)
    # '시간예요' 같은 받침 무시 오류를 바로잡는다.
    def _copula(m):
        w = m.group(1)
        if not w:
            return m.group(0)
        return w + ("이에요" if _has_jong(w[-1]) else "예요")
    t = re.sub(r"([가-힣])예요", _copula, t)
    return t


def _clean(text: str) -> str:
    t = str(text or "")
    t = re.sub(r"\s*[\n\r]+\s*", " ", t)
    t = re.sub(r"\s*[—–]\s*", ", ", t)
    t = re.sub(r"\s*·\s*", ", ", t)
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip()


def rule_spoken(text: str, *, role: str = "fact", seed: int = 0, mark: bool = True,
                sub: str = "") -> str:
    """LLM 없이도 문어체를 입말로 내리는 최소 엔진(결정적 — 같은 입력은 같은 결과)."""
    t = _clean(text)
    if not t:
        return ""
    t = _to_spoken_endings(t)
    if role == "cover" and sub and not re.search(r"(요|죠|다|까)[.!?…]?$", t):
        # 책 제목 장면 — 제목은 그대로 두고 지은이를 붙여 문장으로 만든다.
        s = _clean(sub)
        t = f"{t.rstrip('.!?… ')}, {s}" + ("이에요." if _has_jong(s[-1]) else "예요.")
    elif t and not re.search(r"(요|죠|다|까|네요|는데|거든요|잖아요|더라고요|세요)[.!?…]?$", t):
        # 처소·방향 조사로 끝나면 '있어요'로 받아 주고, 명사로 끝나면 서술격으로 받는다.
        if re.search(r"(에|에서|으로|로|까지|부터|한테|께|에는|에도)$", t):
            t = t.rstrip(".!?… ") + " 있어요."
        else:
            t = t.rstrip(".!?… ") + ("이에요." if _has_jong(t[-1]) else "예요.")
    if mark and role in MARKERS:
        pool = MARKERS[role]
        m = pool[seed % len(pool)]
        # 이미 '그래서/근데' 로 시작하면 같은 마디를 또 붙이지 않는다.
        core = re.sub(r"[^가-힣]", "", m)[:3]
        lead = ("그래서", "근데", "그런데", "솔직히", "여기서", "한번", "잠깐", "이건", "그게")
        if not (core and t.startswith(core)) and not t.startswith(lead):
            t = m + " " + t
    return t.strip()


def caption(text: str) -> str:
    """화면 자막 — 문어체를 걷어내고 4~8어절 구절로. 줄바꿈(2줄)은 살린다."""
    lines = [ln.strip() for ln in str(text or "").split("\n") if ln.strip()]
    out = []
    for ln in lines:
        ln = _to_spoken_endings(ln)
        ln = re.sub(r"[.。]$", "", ln).strip()
        words = ln.split()
        if len(words) > 8:
            ln = " ".join(words[:8])
        out.append(ln)
    return "\n".join(out)


# ── LLM (무료 등급만) ────────────────────────────────────────────────────────
GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite")

SYSTEM = """너는 한국어 북튜버이자 라디오 DJ다. 화면에 뜬 문구를 '사람이 옆에서 말 걸듯' 입말로 다시 쓴다.

반드시 지킬 것
1. 합니다체·입니다체·명사형 표어 금지. 해요체로 말한다.
2. 문장 끝을 한 가지로 통일하지 않는다 — 해요 / 죠 / 잖아요 / 더라고요 / 거든요 / 는데요 / 다 를 섞는다.
3. '근데요', '솔직히', '여기서 잠깐', '한번 생각해 보면요' 같은 말 마디를 자연스럽게 쓴다. 단, 같은 마디를 연달아 쓰지 않는다.
4. 한 장면당 1~2문장, 10~28음절. 짧게 끊고, 쉼표와 줄임표(…)로 숨을 둔다.
5. 화면 문구의 뜻을 벗어나지 않는다. 없는 사실·숫자·책 내용을 만들지 않는다.
6. 첫 장면(훅)은 질문이나 공감으로 시작하고, 마지막은 조용히 닫는다.
7. 설명조('~에 대해', '~을 통해', '결론적으로') 금지.
8. 화면 자막(head)도 같이 쓴다 — 그 장면의 핵심 구절, 1~2줄(줄바꿈 \n), 줄당 2~6어절·24자 이내. 자막은 문어체 금지, 해요체나 명사구로 짧게.
9. 출력은 JSON 하나: {"say": ["장면1", ...], "head": ["자막1", ...]} — 장면 수와 정확히 같게. 말하지 않을 장면의 say 는 "".

예시
  입력 head: "인생이 짧은 게 아닙니다"  →  say "인생이 짧다고 느껴지시나요?" · head "인생이 짧은 게\n아니에요"
  입력 head: "세네카는 반대로 말합니다" →  say "근데 세네카는요, 정반대로 말하더라고요." · head "세네카는\n반대로 말해요"
  입력 head: "시간은 가장 비싼 자산입니다" →  say "시간이 제일 비싼 자산이잖아요." · head "제일 비싼 건\n시간이에요"
"""


def _gemini(prompt: str, *, timeout: int = 60) -> str:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not key:
        return ""
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.9, "topP": 0.95, "maxOutputTokens": 1200,
                             "responseMimeType": "application/json"},
    }
    for model in GEMINI_MODELS:
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
               f"?key={key}")
        req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", **UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.load(r)
            parts = ((d.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
            txt = "".join(str(p.get("text") or "") for p in parts).strip()
            if txt:
                return txt
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError):
            continue
        except Exception:                                     # noqa: BLE001
            continue
    return ""


def _parse_says(txt: str, n: int) -> list[str] | None:
    return (_parse_obj(txt, n) or {}).get("say")


def _parse_obj(txt: str, n: int) -> dict | None:
    """{"say": [...], "head": [...]} — 개수가 맞는 것만 인정한다."""
    if not txt:
        return None
    m = re.search(r"\{.*\}", txt, flags=re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except Exception:                                         # noqa: BLE001
        return None
    if not isinstance(obj, dict):
        return None
    out = {}
    for k in ("say", "head"):
        arr = obj.get(k)
        if isinstance(arr, list) and len(arr) == n:
            out[k] = [str(x or "").strip() for x in arr]
    return out or None


def _budget_ok(says: list[str], budget_s: float) -> bool:
    return estimate_seconds(says) <= budget_s


def estimate_seconds(says: list[str], *, gap: float = 0.24, syl_per_s: float = 5.2) -> float:
    """장면별 발화 길이 어림 — 실제 값은 TTS 뒤에 확정된다(여기선 예산 판정용)."""
    total = 0.0
    for s in says:
        n = syll(s)
        total += (n / syl_per_s + gap) if n else gap
    return round(total, 2)


def _slide_brief(i: int, sl: dict, n: int) -> dict:
    return {"i": i + 1, "role": role_of(sl, i, n),
            "kicker": str(sl.get("kicker") or ""), "head": _clean(sl.get("head") or ""),
            "sub": _clean(sl.get("sub") or "")}


def llm_script(slides: list[dict], ch: dict, *, budget_s: float = 52.0,
               max_syll: int = 30, timeout: int = 60) -> dict | None:
    """무료 LLM 으로 장면별 입말(say)과 짧은 자막(head). 검증 실패하면 None."""
    n = len(slides)
    if not n:
        return None
    brief = [_slide_brief(i, sl, n) for i, sl in enumerate(slides)]
    ctx = {"channel": str(ch.get("name") or ""), "concept": str(ch.get("concept") or "")[:200],
           "scenes": brief,
           "constraints": {"max_syllables_per_scene": max_syll,
                           "total_seconds_budget": budget_s,
                           "korean_syllables_per_second": 5.2,
                           "silent_scenes_allowed": True}}
    txt = _gemini(json.dumps(ctx, ensure_ascii=False), timeout=timeout)
    obj = _parse_obj(txt, n)
    roles = [b["role"] for b in brief]
    says = _fit((obj or {}).get("say"), max_syll=max_syll, budget_s=budget_s, roles=roles)
    if says is None:
        # 한 번만 더, 더 짧게 — 그래도 안 되면 규칙 엔진으로 내려간다.
        ctx["constraints"]["max_syllables_per_scene"] = max(12, int(max_syll * 0.8))
        ctx["constraints"]["must_fit"] = "총 발화가 예산을 넘었다. 더 짧게, 문장을 줄여라."
        obj = _parse_obj(_gemini(json.dumps(ctx, ensure_ascii=False), timeout=timeout), n)
        says = _fit((obj or {}).get("say"), max_syll=max_syll, budget_s=budget_s, roles=roles)
        if says is None:
            return None
    heads = (obj or {}).get("head") or []
    if len(heads) != n:
        heads = []
    return {"say": says, "head": heads}


def _fit(says: list[str] | None, *, max_syll: int, budget_s: float,
         roles: list[str] | None = None) -> list[str] | None:
    """LLM 문장들을 예산에 맞춘다 — 어긋난 줄은 버리지 않고 '침묵'으로 바꾼다.

    한 줄이 길다고 전체를 버리면 규칙 엔진으로 내려가 말투가 나빠진다. 그래서
    ① 문어체·과길이 줄만 비우고 ② 총량이 넘으면 '팩트가 아닌 장면'부터 긴 줄을 비운다
    (첫·끝은 남긴다 — 훅과 여운이 문안의 생명이다).
    """
    if not says:
        return None
    out = [str(s or "").strip() for s in says]
    out = [s if (s and not flags(s) and syll(s) <= max_syll + 6) else "" for s in out]
    guard = 0
    while estimate_seconds(out) > budget_s and guard < len(out):
        guard += 1
        cand = [i for i in range(1, len(out) - 1) if out[i]] or [i for i in range(len(out)) if out[i]]
        if not cand:
            break

        def _key(i):
            r = (roles[i] if roles and i < len(roles) else "fact")
            keep = 1 if r in ("fact", "twist") else 0        # 팩트는 마지막까지 남긴다
            return (syll(out[i]), -keep)
        idx = max(cand, key=_key)
        out[idx] = ""
    if sum(1 for s in out if s) < max(3, len(out) // 2):
        return None
    return out


def llm_says(slides: list[dict], ch: dict, *, budget_s: float = 52.0,
             max_syll: int = 30, timeout: int = 60) -> list[str] | None:
    got = llm_script(slides, ch, budget_s=budget_s, max_syll=max_syll, timeout=timeout)
    return got.get("say") if got else None


def _valid_head(h: str, old: str) -> bool:
    """자막 검증 — 너무 길거나 비어 있거나 문어체면 버린다(그 장면만 규칙 자막으로)."""
    h = str(h or "").strip()
    if not h:
        return False
    lines = [ln.strip() for ln in h.split("\n") if ln.strip()]
    if not 1 <= len(lines) <= 2:
        return False
    for ln in lines:
        if len(ln) > 26 or len(ln.split()) > 8:
            return False
        if any(ln.rstrip(".!?…").endswith(e) for e in BANNED_END) or \
                BANNED_END_RE.search(ln.rstrip(".!?…")):
            return False
    return True


def _valid(says: list[str], *, max_syll: int, budget_s: float) -> bool:
    spoken = [s for s in says if s]
    if len(spoken) < max(3, int(len(says) * 0.5)):
        return False
    for s in spoken:
        if flags(s):
            return False
        if syll(s) > max_syll:
            return False
        if len(s) > 90:
            return False
    return _budget_ok(says, budget_s)


def role_of(sl: dict, i: int, n: int) -> str:
    k = str(sl.get("kicker") or "")
    kind = str(sl.get("kind") or "")
    if i == 0 or kind == "hook" or k in ("오늘의 책",):
        return "hook"
    if kind == "cta" or k in ("바로 구매", "구입 경로"):
        return "cta"
    if k.startswith("팩트") or k.startswith("책 한 권"):
        return "fact"
    if k == "반전":
        return "twist"
    if k in ("여운", "그래서"):
        return "after"
    if k == "책 소개" or kind == "cover":
        return "cover"
    if k == "읽는 이유":
        return "why"
    if i >= n - 1:
        return "close"
    if i == 1:
        return "hook2"
    return "after"


def humanize(script: dict, ch: dict, *, use_llm: bool = True, budget_s: float = 54.0,
             max_syll: int = 30, force: bool = False) -> dict:
    """문안의 `say` 를 사람 말로 채운다. 이미 사람 말이면 그대로 둔다(force 로 덮어쓰기).

    반환: {"ok", "source", "says", "before", "after", "flags_before", "flags_after"}
    """
    slides = list(script.get("slides") or [])
    n = len(slides)
    if not n:
        return {"ok": False, "error": "장면 없음", "says": []}
    lang = str(((ch.get("global") or {}).get("primary")) or ch.get("language") or "ko")
    old = []
    for i, sl in enumerate(slides):
        if "say" in sl:
            old.append(_clean(sl.get("say") or ""))
        else:
            old.append(_clean(sl.get("head") or ""))
    bad = sum(1 for s in old if s and flags(s))
    # 2026-12-21 — 영문 등 비한국어 채널은 한국어 말투 규칙(어미·명사형 종결)을 적용하지 않고 원문을 그대로 둔다.
    #   (영문 문장에 '이에요' 가 붙거나 단어가 바뀌는 사고 방지 — elysian 영문 내레이션)
    if not lang.startswith("ko"):
        return {"ok": True, "source": "kept", "says": old,
                "heads": [_clean(s.get("head") or "") for s in slides],
                "before": old, "after": old, "flags_before": 0, "flags_after": 0, "lang": lang}
    if not force and bad == 0 and sum(1 for s in old if s) >= max(3, n // 2):
        return {"ok": True, "source": "kept", "says": old, "heads": [_clean(s.get("head") or "")
                                                                  for s in slides],
                "before": old, "after": old, "flags_before": 0, "flags_after": 0, "lang": lang}

    says = None
    heads: list[str] = []
    source = "rule"
    if use_llm and lang.startswith("ko"):
        got = llm_script(slides, ch, budget_s=budget_s, max_syll=max_syll)
        if got:
            says = got["say"]
            heads = got.get("head") or []
            source = "llm"
    if not says:
        says = []
        for i, sl in enumerate(slides):
            role = role_of(sl, i, n)
            src = old[i] or _clean(sl.get("sub") or "")
            if not src:
                says.append("")
                continue
            # 이미 말이 되는 줄(say)은 마디를 붙이지 않고 어미만 다듬는다.
            mark = old[i] == "" or flags(src) != []
            says.append(rule_spoken(src, role=role, seed=i, mark=mark,
                                    sub=_clean(sl.get("sub") or "")))
    # 화면 자막 — LLM 자막이 검증을 통과하면 그것, 아니면 규칙으로 문어체만 달아낸다.
    heads_out = []
    for i, sl in enumerate(slides):
        old_head = _clean(sl.get("head") or "")
        h = heads[i] if i < len(heads) else ""
        heads_out.append(h if _valid_head(h, old_head) else caption(old_head))
    return {"ok": True, "source": source, "says": says, "heads": heads_out, "before": old,
            "after": says, "flags_before": bad, "flags_after": sum(1 for s in says if s and flags(s)),
            "estimate_s": estimate_seconds(says), "lang": lang}


def apply_to_script(script: dict, ch: dict, **kw) -> dict:
    """`humanize` 결과를 문안에 반영한 새 script 를 돌려준다(원본은 건드리지 않는다)."""
    res = humanize(script, ch, **kw)
    if not res.get("ok"):
        return script
    slides = []
    for i, (sl, say) in enumerate(zip(script.get("slides") or [], res["says"])):
        sl2 = dict(sl)
        sl2["say"] = say
        if res.get("source") != "kept" and i < len(res.get("heads") or []):
            sl2["head"] = res["heads"][i]
        slides.append(sl2)
    out = dict(script, slides=slides)
    out["voice_meta"] = {"source": res.get("source"), "flags_before": res.get("flags_before"),
                         "flags_after": res.get("flags_after"),
                         "estimate_s": res.get("estimate_s")}
    return out


# ── 말의 속도·호흡 ───────────────────────────────────────────────────────────
BASE_RATE = {"hook": -2, "hook2": -4, "fact": -6, "twist": -3, "after": -7,
             "cover": -5, "why": -6, "cta": -4, "close": -9}
BASE_GAP = {"hook": 0.30, "hook2": 0.26, "fact": 0.22, "twist": 0.26, "after": 0.30,
            "cover": 0.34, "why": 0.26, "cta": 0.30, "close": 0.35}


def pace(i: int, role: str, text: str, *, base_pitch: int = -2) -> dict:
    """장면 하나의 말 속도·음높이·뒤 무음. 사람은 문장마다 속도가 조금씩 다르다."""
    h = abs(hash(str(text)[:24])) % 7                    # 0..6 결정적 흔들림
    rate = BASE_RATE.get(role, -5) + (h - 3)              # ±3%p
    rate = max(-14, min(2, rate))
    gap = BASE_GAP.get(role, 0.24)
    gap += ((h * 3) % 5 - 2) * 0.015                     # ±0.03초
    if syll(text) >= 26:                                 # 긴 문장은 숨을 조금 더
        gap += 0.02
    pitch = base_pitch + ((h % 3) - 1)                   # ±1Hz
    return {"rate": f"{rate:+d}%", "pitch": f"{pitch:+d}Hz", "gap": round(max(0.18, min(0.35, gap)), 2)}


def report(script: dict) -> dict:
    """문안의 말투 점검표 — 렌더 로그·검증에 남긴다."""
    slides = script.get("slides") or []
    says = [_clean(sl.get("say") or "") for sl in slides]
    spoken = [s for s in says if s]
    bad = [(i, s, flags(s)) for i, s in enumerate(says) if s and flags(s)]
    return {
        "slides": len(slides), "spoken": len(spoken),
        "syllables": sum(syll(s) for s in spoken),
        "syll_mean": round(sum(syll(s) for s in spoken) / max(1, len(spoken)), 1),
        "ai_flags": len(bad), "examples": [{"i": i, "text": s[:60], "why": f} for i, s, f in bad[:6]],
        "ends": {
            "해요체": sum(1 for s in spoken if re.search(r"(해요|예요|이에요|거예요|게요)[.!?…]?$", s)),
            "죠/잖아요/더라고요": sum(1 for s in spoken if re.search(r"(죠|잖아요|더라고요)[.!?…]?$", s)),
            "거든요/는데요": sum(1 for s in spoken if re.search(r"(거든요|는데요)[.!?…]?$", s)),
        },
        "estimate_s": estimate_seconds(says),
    }


# ── CLI (미리보기) ──────────────────────────────────────────────────────────
def _main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="사람 말 엔진 — 대본 말투 미리보기")
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "data", "youtube-channels.json"))
    ap.add_argument("--channel", default="maeum")
    ap.add_argument("--script", default="")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    with open(a.config, encoding="utf-8") as f:
        cfg = json.load(f)
    ch = (cfg.get("channels") or {}).get(a.channel) or {}
    scripts = ch.get("scripts") or []
    sc = next((s for s in scripts if s.get("id") == a.script), scripts[-1] if scripts else None)
    if not sc:
        print("문안 없음")
        return 1
    res = humanize(sc, ch, use_llm=not a.no_llm, force=True)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    print(f"# {sc.get('id')} · source={res.get('source')} · flags {res.get('flags_before')}→"
          f"{res.get('flags_after')} · 예상 {res.get('estimate_s')}s")
    for i, (b, s) in enumerate(zip(res["before"], res["after"])):
        if not b and not s:
            continue
        print(f"[{i:02d}] {b}\n  →  {s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
