#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SNS 친밀 댓글·답글 자동화 엔진 — 내 채널 시청자 응대(PART A) + 외부 트렌드 소통 초안(PART B).

왜 필요한가 (2026-12-21 대표 지시 #57009)
  "팔로우 유입을 위한 팔로워들에게 댓글작업으로 다들 팔로우하게 친밀한 영상에 맞는 댓글작업"
  댓글창은 팔로우 전환율이 가장 높은 자리다. 그런데 봇처럼 같은 문장을 복붙하거나 남의 채널에
  링크를 뿌리면 유튜브·인스타·틱톡 모두 스팸/섀도밴으로 계정을 죽인다.
  그래서 두 가지를 **분리**한다.

  · PART A — 내 채널 시청자 응대 (자동 게시)
      ① 영상 제목·주제를 알고, 시청자 댓글마다 구체적인 단어를 집어 맞춤 대댓글을 만든다
         (무료 LLM 우선 → 없으면 문맥 규칙 폴백. 기계적 복붙 0건).
      ② 영상마다 참여형 고정 댓글(질문형 훅 + 다음 편 예고 + 팔로우/구독 유도)을 만들어 첫 댓글로 올린다.
         ※ 유튜브 Data API v3 에는 '고정(pin)' 명령이 없다 — 첫 댓글 자동 게시까지만 자동,
            고정 버튼 1클릭은 사람이 한다(pin_manual: true 로 기록·안내).
      ③ 안전 한도: 채널별 하루 답글 상한 · 영상당 상한 · 1회 상한 · 같은 댓글 두 번 답글 금지 ·
         링크/홍보 문구 0건 · 일시중지 스위치(data/social-upload-pause.json) 준수.

  · PART B — 외부 인기 영상 소통 초안 (자동 게시 금지 · 승인 큐)
      동종 인기 영상의 제목·설명을 읽고 그 영상 내용에 딱 맞는 진정성 있는 소통 댓글 '초안'을
      하루 안전 한도(기본 5건)만 만들어 data/social-comment-drafts.json 에 '승인대기'로 쌓는다.
      링크·홍보·브랜드명·팔로우 요청 0건. 대표님이 승인한 건만 `--approve <id> --live` 로 게시한다.
      (타인 채널 댓글은 API 로도 보낼 수 있지만 봇 대량 댓글은 스팸 제재 — 절대 자동 게시하지 않는다.)

사용
    python3 scripts/social_comment_engine.py --status
    python3 scripts/social_comment_engine.py --dry-run --part all
    python3 scripts/social_comment_engine.py --live --part a --max-replies 5     # Actions 안에서만
    python3 scripts/social_comment_engine.py --part b --drafts 3                  # 초안 생성(공개 게시 아님)
    python3 scripts/social_comment_engine.py --approve cd-20261221-xxxx --live   # 승인된 초안 1건만 게시
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
DATA = os.path.join(ROOT, "data")
POLICY_PATH = os.path.join(DATA, "social-comment-policy.json")
LEDGER_PATH = os.path.join(DATA, "social-comment-ledger.json")
DRAFTS_PATH = os.path.join(DATA, "social-comment-drafts.json")
DRAFTS_MD = os.path.join(DATA, "social-comment-drafts.md")
STATUS_PATH = os.path.join(DATA, "social-comment-status.json")
PAUSE_PATH = os.path.join(DATA, "social-upload-pause.json")
YT_CHANNELS_PATH = os.path.join(DATA, "youtube-channels.json")

YT_API = "https://www.googleapis.com/youtube/v3"
GRAPH = "https://graph.facebook.com/v21.0"
UA = "Mozilla/5.0 (X11; Linux x86_64) nighthawk-social-comments/1.0 (+https://wewinjps.github.io/nighthawk-command)"

DEFAULT_POLICY: dict = {
    "schema": 1,
    "reply_caps": {"youtube": 25, "instagram": 12, "facebook": 8, "threads": 6},
    "per_video_reply_cap": 8,
    "per_run": {"youtube": 5, "instagram": 3, "facebook": 2, "threads": 2},
    "recent_items": {"youtube": 3, "instagram": 3, "facebook": 2},
    "cta": {"enabled": True, "daily_cap": 8, "max_per_run": 3},
    "external_drafts": {
        "daily_cap": 5, "min_views": 10000, "max_age_days": 14, "queries_per_run": 2,
        "max_per_run": 3,
        "queries": ["자기계발 습관", "재테크 돈 관리", "책 요약 심리", "생산성 루틴",
                    "돈 절약 방법", "수면 음악", "무료 AI 도구"],
    },
    "reply_rules": {"max_chars": 200, "max_emoji": 1},
    "banned_in_reply": [
        "http://", "https://", "www.", "피클", "pickle", "친구추천", "추천코드", "추천인",
        "초대링크", "카톡", "카카오톡", "오픈채팅", "텔레그램", "구독", "팔로우", "좋아요 눌러",
        "제 채널", "저 채널", "내 채널", "광고", "협찬"],
    "banned_in_external": [
        "http://", "https://", "www.", "피클", "pickle", "친구추천", "추천코드", "추천인",
        "초대링크", "카톡", "카카오톡", "오픈채팅", "텔레그램", "구독", "팔로우", "좋아요 눌러",
        "제 채널", "저 채널", "내 채널", "머니아카이브랩", "moneyarchivelab", "캡틴 ai", "마트팝",
        "광고", "협찬"],
    "llm": {"enabled": True, "timeout": 20},
    "rule": ("내 채널 응대(PART A)만 자동 게시. 외부 채널 댓글(PART B)은 초안 생성까지만 — "
             "승인대기 큐에 쌓고 대표 승인 뒤에만 1건씩 게시한다. 봇 도배 0건."),
}


# ─────────────────────────────────────────────────────────────────────────────
# 기본 유틸
# ─────────────────────────────────────────────────────────────────────────────
def now() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def load(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default if default is not None else {}


def save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def policy() -> dict:
    """정책 파일(data/social-comment-policy.json) + 기본값 병합."""
    pol = json.loads(json.dumps(DEFAULT_POLICY, ensure_ascii=False))
    disk = load(POLICY_PATH, {}) or {}
    if isinstance(disk, dict):
        for k, v in disk.items():
            if isinstance(v, dict) and isinstance(pol.get(k), dict):
                merged = dict(pol.get(k) or {})
                merged.update(v)
                pol[k] = merged
            else:
                pol[k] = v
    return pol


def _http_json(url: str, *, method: str = "GET", headers: dict | None = None,
               data: bytes | None = None, timeout: int = 30) -> tuple[int, dict]:
    req = urllib.request.Request(url, method=method, data=data,
                                 headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "ignore")
            try:
                return int(r.status), json.loads(raw)
            except Exception:                                # noqa: BLE001
                return int(r.status), {"raw": raw[:500]}
    except urllib.error.HTTPError as e:
        try:
            return int(e.code), json.loads(e.read().decode("utf-8", "ignore"))
        except Exception:                                    # noqa: BLE001
            return int(e.code), {"error": {"message": str(e)[:200]}}
    except Exception as exc:                                 # noqa: BLE001
        return 0, {"error": {"message": f"{type(exc).__name__}: {exc}"[:200]}}


def _err_msg(body) -> str:
    if isinstance(body, dict):
        e = body.get("error")
        if isinstance(e, dict):
            return str(e.get("message") or e)[:240]
        if isinstance(e, str):
            return e[:240]
    return str(body)[:240]


# ─────────────────────────────────────────────────────────────────────────────
# 문안 안전 검사
# ─────────────────────────────────────────────────────────────────────────────
_LINK_RX = re.compile(r"https?://\S+|www\.\S+", re.I)
_EMAIL_RX = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_PHONE_RX = re.compile(r"\b01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}\b")
_EMOJI_RX = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def _klean(text: str) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return t.strip("\"'")


def safety_ok(text: str, kind: str = "reply", pol: dict | None = None) -> tuple[bool, str]:
    """발행 전 문안 검사 — 링크·개인정보·홍보·도배 표현 0건."""
    pol = pol or policy()
    t = str(text or "").strip()
    if not t:
        return False, "빈 문안"
    if kind == "reply":
        max_chars = int((pol.get("reply_rules") or {}).get("max_chars") or 200)
    elif kind == "cta":
        max_chars = 260
    else:
        max_chars = 220
    if len(t) < 4:
        return False, "너무 짧음"
    if len(t) > max_chars:
        return False, f"길이 초과({len(t)}>{max_chars})"
    if _LINK_RX.search(t):
        return False, "링크 포함"
    if _EMAIL_RX.search(t) or _PHONE_RX.search(t):
        return False, "연락처 패턴"
    if t.count("\n") > 2:
        return False, "줄바꿈 과다"
    max_emoji = int((pol.get("reply_rules") or {}).get("max_emoji") or 1)
    if len(_EMOJI_RX.findall(t)) > max(max_emoji, 2 if kind == "cta" else max_emoji):
        return False, "이모지 과다"
    key = "banned_in_reply" if kind in ("reply", "cta") else "banned_in_external"
    low = t.lower()
    banned = list(pol.get(key) or [])
    if kind == "cta":
        # 고정 CTA 는 구독/팔로우 유도가 목적이다 — 답글 금지어 중 이 셋만 허용한다.
        allow = ("구독", "팔로우", "좋아요 눌러")
        banned = [w for w in banned if str(w).lower() not in allow]
    for w in banned:
        if str(w).lower() in low:
            return False, f"금지어({w})"
    try:
        import content_policy as CP
        cp = CP.scan(t)
        if not cp.get("ok", True):
            return False, f"정책({cp.get('why', '')[:60]})"
    except Exception:                                        # noqa: BLE001
        pass
    try:
        import security_gate as SG
        sg = SG.scan(t, scope="commercial")
        if sg.get("findings"):
            return False, f"보안게이트({sg['findings'][0].get('kind', '')[:40]})"
    except Exception:                                        # noqa: BLE001
        pass
    return True, ""


def fingerprint(text: str) -> str:
    return hashlib.sha1(re.sub(r"\s+", " ", str(text or "")).strip().lower().encode("utf-8")).hexdigest()[:16]


# ─────────────────────────────────────────────────────────────────────────────
# 무료 LLM (Groq → Gemini → OpenRouter) + 규칙 폴백
# ─────────────────────────────────────────────────────────────────────────────
GEMINI_MODELS = ("gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite")


def _llm_text(system: str, user: str, *, timeout: int = 20, temperature: float = 0.85) -> str:
    """0원 무료 등급 LLM 으로 짧은 문장 1개. 키가 없거나 실패하면 ''."""
    if os.environ.get("COMMENT_NO_LLM") == "1":
        return ""
    # ① Groq (OpenAI 호환)
    gk = os.environ.get("GROQ_API_KEY", "")
    if gk:
        try:
            body = {"model": "llama-3.3-70b-versatile", "temperature": temperature, "max_tokens": 220,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
            st, d = _http_json("https://api.groq.com/openai/v1/chat/completions", method="POST",
                               headers={"Authorization": "Bearer " + gk, "Content-Type": "application/json"},
                               data=json.dumps(body).encode("utf-8"), timeout=timeout)
            if st == 200:
                txt = (((d.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                if txt:
                    return _klean(re.sub(r"^[\"“”']|[\"“”']$", "", txt))
        except Exception:                                    # noqa: BLE001
            pass
    # ② Gemini
    gem = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").split(",")[0].strip()
    if gem:
        try:
            body = {"systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": user}]}],
                    "generationConfig": {"temperature": temperature, "maxOutputTokens": 200}}
            for model in GEMINI_MODELS:
                st, d = _http_json(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gem}",
                    method="POST", headers={"Content-Type": "application/json"},
                    data=json.dumps(body).encode("utf-8"), timeout=timeout)
                if st == 200:
                    parts = ((d.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                    txt = _klean("".join(str(p.get("text") or "") for p in parts))
                    if txt:
                        return _klean(re.sub(r"^[\"“”']|[\"“”']$", "", txt))
        except Exception:                                    # noqa: BLE001
            pass
    # ③ OpenRouter 무료 라우터
    ok_ = os.environ.get("OPENROUTER_API_KEY", "")
    if ok_:
        try:
            body = {"model": "openrouter/free", "temperature": temperature, "max_tokens": 220,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
            st, d = _http_json("https://openrouter.ai/api/v1/chat/completions", method="POST",
                               headers={"Authorization": "Bearer " + ok_, "Content-Type": "application/json"},
                               data=json.dumps(body).encode("utf-8"), timeout=timeout)
            if st == 200:
                txt = (((d.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                if txt:
                    return _klean(re.sub(r"^[\"“”']|[\"“”']$", "", txt))
        except Exception:                                    # noqa: BLE001
            pass
    return ""


# ─────────────────────────────────────────────────────────────────────────────
# 맞춤 답글 생성 (PART A)
# ─────────────────────────────────────────────────────────────────────────────
REPLY_SYSTEM = (
    "너는 한국 유튜브 채널의 운영자 본인이다. 시청자 댓글 하나에 운영자가 직접 단 답글을 "
    "1~2문장, 최대 110자로 쓴다.\n"
    "규칙: ① 댓글에 쓴 구체적인 단어나 상황 하나를 반드시 집어 언급한다(복붙·일반론 금지). "
    "② 다정하고 위트 있게, 사람이 말하듯 자연스럽게. "
    "③ 질문에는 영상 제목·주제 안에서만 짧게 답한다(영상에 없는 사실 지어내기 금지). "
    "④ 링크·홍보·구독/팔로우 요청·자기채널 언급 금지. 이모지는 최대 1개. "
    "⑤ 댓글이 영어면 영어로, 한국어면 한국어로 답한다. "
    "⑥ 출력은 답글 문장만. 따옴표·설명·머리말 없이."
)

REPLY_TEMPLATES = {
    "question": [
        "{kw}… 좋은 질문이에요! 영상에서 말한 순서대로 하나만 먼저 해봐도 차이가 납니다. 해보시고 어땠는지도 알려주세요 😊",
        "오, {kw} 이거 많이 궁금해하시더라고요. 핵심은 한 번에 다가 아니라 하나만 오래예요! 같이 해봐요 🙌",
        "{kw} 질문 감사해요! 저는 영상의 첫 번째 방법부터 추천드려요. 해보시다 막히면 또 물어봐 주세요!",
    ],
    "humor": [
        "ㅋㅋㅋ {kw} 이거 저도 보면서 웃었어요 😆 다음 편도 이 텐션으로 갑니다!",
        "ㅎㅎ {kw}… 오늘은 여기까지인데 다음 편이 더 웃길 수도 있어요 😄",
        "{kw} 이 포인트 캐치하셨네요 ㅋㅋ 댓글 감사합니다!",
    ],
    "experience": [
        "{kw} 해보셨다니 반가워요! 저도 처음엔 비슷했는데 하나씩 바꾸니 달라지더라고요. 요즘은 어떻게 하고 계세요?",
        "오 {kw} 경험담 감사해요. 저는 영상에 쓴 그 방법이 제일 오래 가더라고요. 다른 팁도 있으면 알려주세요!",
        "{kw}… 딱 제가 말하고 싶었던 그 느낌이에요. 꾸준히 해보시면 분명 차이가 납니다 💪",
    ],
    "praise": [
        "와 {kw} 칭찬 감사합니다 😊 다음 편은 더 알차게 준비할게요!",
        "읽어주셔서 감사해요! {kw} 부분을 콕 집어주시니 저도 힘이 납니다 🙌",
        "{kw} 마음에 드셨다니 다행이에요! 오늘 하나만 골라 해보셔도 좋아요.",
    ],
    "agree": [
        "맞아요 {kw}, 저도 같은 생각이에요! 같이 한 번 해보시죠 🙌",
        "공감합니다! {kw} 이 부분은 저도 영상 만들면서 제일 크게 느꼈어요.",
        "그쵸 {kw}… 말씀하신 대로 하나만 바꿔도 흐름이 달라지더라고요.",
    ],
    "short": [
        "댓글 감사해요! {kw} 오늘 한 번만 해봐도 좋아요 😊",
        "오늘도 와주셔서 감사합니다! {kw} 이야기도 다음 편에 이어서 해볼게요.",
        "반가워요! {kw} 관련해서 궁금한 거 있으면 편하게 남겨주세요 🙌",
    ],
    "thanks": [
        "감사합니다 😊 {kw} 오늘도 도움 되셨으면 좋겠어요!",
        "오늘도 들러주셔서 감사해요! {kw} 하나만 골라 해보세요 🙌",
        "{kw} 칭찬 감사해요. 다음 편도 기대해 주세요!",
    ],
    "default": [
        "{kw} 남겨주셔서 감사해요! 오늘 영상이 도움 됐다면 다행이에요 😊 다음 편도 바로 올라옵니다.",
        "{kw}… 댓글 읽으면서 저도 다시 봤어요. 해보시다 궁금한 점 있으면 또 남겨주세요!",
        "오늘도 댓글 감사합니다! {kw} 하나만 골라 해보시고 결과도 알려주세요 🙌",
    ],
}

_STOP = {"그리고", "그래서", "하지만", "너무", "진짜", "정말", "오늘", "이거", "저거", "그거", "있어요", "해요",
         "했어요", "같아요", "인데요", "는데요", "이에요", "예요", "합니다", "습니다", "영상", "봤어요", "좋아요",
         "감사합니다", "감사해요", "고마워요", "고맙습니다", "그냥", "완전", "다들", "진짜로"}
_LAUGH_RX = re.compile(r"^[ㅋㅎㅠㅜㅇ\s]+$")
_VERB_END_RX = re.compile(r"(해요|했어요|어요|아요|습니다|합니다|네요|는데|거예요|을게요|나요|까요|어서|해서|지만|니까|잖아요|구요|고요|는|던)$")


def _focus_word(text: str, fallback: str = "이 이야기") -> str:
    """댓글에서 가장 구체적인 단어 하나(답글에서 집어 인용할 재료) — 동사·수식어보다 명사를 고른다."""
    t = re.sub(r"[^\w가-힣 ]+", " ", str(text or ""))
    base = [w for w in t.split() if len(w) >= 2 and w not in _STOP and not _LAUGH_RX.match(w)]
    nouns = [w for w in base if not _VERB_END_RX.search(w) and not re.search(r"\d", w)]
    words = nouns or base
    if not words:
        return fallback
    words.sort(key=lambda w: (-len(w), w))
    w = words[0][:14]
    return w or fallback


def classify_comment(text: str) -> str:
    t = str(text or "").strip()
    if not t:
        return "default"
    if re.search(r"[?？]|까요|일까|나요|는데요\?|어떻게|왜요|뭐예요|뭔가요", t):
        return "question"
    if re.search(r"ㅋㅋ|ㅎㅎ|ㅋ+$|😆|😂|🤣|웃|재밌|재미있|유머", t):
        return "humor"
    if re.search(r"감사|고마워|고맙|잘 봤|잘봤|좋은 영상|좋네요|최고", t):
        return "thanks"
    if re.search(r"해봤|해봤어|따라해|저도|나도|오늘 해|시작했|하고 있어|했어요", t):
        return "experience"
    if re.search(r"맞아요|맞네|공감|저두|그렇죠|그쵸|동감|인정", t):
        return "agree"
    if re.search(r"대박|좋아요|좋다|멋져|멋있|최고|짱|굿", t):
        return "praise"
    if len(t) <= 12:
        return "short"
    return "default"


def fallback_reply(comment_text: str, video_title: str = "", seed: int = 0) -> str:
    kind = classify_comment(comment_text)
    bank = REPLY_TEMPLATES.get(kind) or REPLY_TEMPLATES["default"]
    kw = _focus_word(comment_text, _focus_word(video_title, "오늘 주제"))
    tpl = bank[abs(int(seed)) % len(bank)]
    return tpl.format(kw=kw)[:200]


def generate_reply(comment_text: str, video_title: str = "", *, channel_key: str = "",
                   seed: int = 0, use_llm: bool | None = None, pol: dict | None = None) -> dict:
    """시청자 댓글 1개 → 친밀 맞춤 답글(LLM 우선, 실패 시 문맥 규칙 폴백)."""
    pol = pol or policy()
    if use_llm is None:
        use_llm = bool((pol.get("llm") or {}).get("enabled", True))
    c = _klean(comment_text)[:400]
    text, by = "", "template"
    if use_llm and c:
        prompt = f"영상 제목: {video_title[:120]}\n시청자 댓글: {c}\n운영자 답글:"
        raw = _llm_text(REPLY_SYSTEM, prompt, timeout=int((pol.get("llm") or {}).get("timeout") or 20))
        if raw:
            ok, _why = safety_ok(raw, "reply", pol)
            if ok:
                text, by = raw, "llm"
    if not text:
        text, by = fallback_reply(c, video_title, seed=seed), "template"
    ok, why = safety_ok(text, "reply", pol)
    if not ok:
        text, by = fallback_reply(c, video_title, seed=seed + 1), "template"
        ok, why = safety_ok(text, "reply", pol)
    return {"ok": bool(ok), "text": text if ok else "", "by": by, "why": why,
            "intent": classify_comment(c), "fingerprint": fingerprint(text)}


# ─────────────────────────────────────────────────────────────────────────────
# 외부 영상 소통 초안 생성 (PART B) — 자동 게시 절대 금지
# ─────────────────────────────────────────────────────────────────────────────
EXTERNAL_SYSTEM = (
    "너는 유튜브를 보는 평범한 시청자다. 아래 영상의 제목과 설명만 보고, 이 영상만의 구체적인 내용을 담은 "
    "진심 어린 감상이나 질문 한두 문장(최대 80자)을 쓴다.\n"
    "규칙: ① 제목·설명에 나온 단어만 근거로 삼는다(영상에 없는 사실 지어내기 금지). "
    "② 뻔한 칭찬('좋은 영상 감사합니다', '유익하네요') 금지 — 영상의 특정 포인트를 짚는다. "
    "③ 링크·홍보·채널명·구독/팔로우 요청 금지. 이모지 최대 1개. "
    "④ 영상이 한국어면 한국어, 영어면 영어로. ⑤ 출력은 댓글 문장만, 따옴표 없이."
)

EXTERNAL_TEMPLATES = [
    "‘{kw}’ — 이 부분에서 잠깐 멈춰서 다시 봤어요. 이렇게 풀어내는 건 처음이라 인상 깊네요.",
    "영상 보다가 ‘{kw}’에서 아하 했어요. 오늘 바로 한 번 해봐야겠습니다.",
    "‘{kw}’ 이야기 평소에 궁금했는데, 이 영상 보니 조금 알 것 같아요.",
]


def generate_external_comment(video: dict, *, seed: int = 0, use_llm: bool | None = None,
                              pol: dict | None = None) -> dict:
    """외부 인기 영상 1개 → 진정성 있는 소통 댓글 초안(게시 아님)."""
    pol = pol or policy()
    if use_llm is None:
        use_llm = bool((pol.get("llm") or {}).get("enabled", True))
    title = _klean(video.get("title"))[:140]
    desc = _klean(video.get("description"))[:600]
    text, by = "", "template"
    if use_llm and title:
        prompt = f"영상 제목: {title}\n영상 설명: {desc or '(설명 없음)'}\n시청자 댓글:"
        raw = _llm_text(EXTERNAL_SYSTEM, prompt, timeout=int((pol.get("llm") or {}).get("timeout") or 20))
        if raw:
            ok, _why = safety_ok(raw, "external", pol)
            if ok:
                text, by = raw, "llm"
    if not text:
        kw = _focus_word(title, "이 영상")
        text = EXTERNAL_TEMPLATES[abs(int(seed)) % len(EXTERNAL_TEMPLATES)].format(kw=kw)[:200]
        by = "template"
    ok, why = safety_ok(text, "external", pol)
    return {"ok": bool(ok), "text": text if ok else "", "by": by, "why": why,
            "fingerprint": fingerprint(text)}


# ─────────────────────────────────────────────────────────────────────────────
# YouTube Data API (commentThreads / comments) — force-ssl 필요
# ─────────────────────────────────────────────────────────────────────────────
def yt_access(token_env: str = "YOUTUBE_REFRESH_TOKEN") -> tuple[str, str]:
    try:
        import social_publish as SP
        return SP.youtube_access_token(token_env)
    except Exception as exc:                                 # noqa: BLE001
        return "", f"{type(exc).__name__}: {exc}"[:160]


def yt_my_channel(token: str) -> dict:
    st, b = _http_json(f"{YT_API}/channels?part=snippet,contentDetails&mine=true",
                       headers={"Authorization": "Bearer " + token})
    if st != 200 or not (isinstance(b, dict) and b.get("items")):
        return {"ok": False, "error": f"채널 조회 HTTP {st} {_err_msg(b)}"}
    it = b["items"][0]
    return {"ok": True, "channel_id": it.get("id"), "title": (it.get("snippet") or {}).get("title"),
            "uploads": ((it.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads", "")}


def yt_recent_videos(token: str, uploads: str, limit: int = 3) -> list[dict]:
    if not uploads:
        return []
    st, b = _http_json(f"{YT_API}/playlistItems?part=snippet,contentDetails&maxResults={max(1, limit)}"
                       f"&playlistId={uploads}", headers={"Authorization": "Bearer " + token})
    if st != 200:
        return []
    out = []
    for it in b.get("items") or []:
        sn = it.get("snippet") or {}
        vid = (it.get("contentDetails") or {}).get("videoId") or (sn.get("resourceId") or {}).get("videoId")
        if vid:
            out.append({"video_id": vid, "title": sn.get("title") or "",
                        "published_at": sn.get("publishedAt") or ""})
    return out[:limit]


def yt_comment_threads(token: str, video_id: str, max_results: int = 30) -> dict:
    st, b = _http_json(f"{YT_API}/commentThreads?part=snippet,replies&videoId={urllib.parse.quote(video_id)}"
                       f"&maxResults={max_results}&order=time&textFormat=plainText",
                       headers={"Authorization": "Bearer " + token})
    if st != 200:
        return {"ok": False, "status": st, "error": f"댓글 조회 HTTP {st} {_err_msg(b)}", "items": []}
    return {"ok": True, "status": st, "items": b.get("items") or []}


def yt_insert_comment(token: str, video_id: str, text: str) -> dict:
    body = {"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": str(text)[:9000]}}}}
    st, b = _http_json(f"{YT_API}/commentThreads?part=snippet", method="POST",
                       headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                       data=json.dumps(body, ensure_ascii=False).encode("utf-8"))
    if st == 200 and isinstance(b, dict) and b.get("id"):
        cid = ((b.get("snippet") or {}).get("topLevelComment") or {}).get("id") or b.get("id")
        return {"ok": True, "comment_id": cid, "thread_id": b.get("id")}
    return {"ok": False, "status": st, "error": f"댓글 게시 HTTP {st} {_err_msg(b)}"}


def yt_insert_reply(token: str, parent_id: str, text: str) -> dict:
    body = {"snippet": {"parentId": parent_id, "textOriginal": str(text)[:9000]}}
    st, b = _http_json(f"{YT_API}/comments?part=snippet", method="POST",
                       headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                       data=json.dumps(body, ensure_ascii=False).encode("utf-8"))
    if st == 200 and isinstance(b, dict) and b.get("id"):
        return {"ok": True, "comment_id": b.get("id")}
    return {"ok": False, "status": st, "error": f"답글 게시 HTTP {st} {_err_msg(b)}"}


def yt_search_popular(token: str, query: str, *, published_after: str, max_results: int = 4) -> list[dict]:
    q = urllib.parse.quote(query)
    st, b = _http_json(
        f"{YT_API}/search?part=snippet&type=video&q={q}&order=viewCount&maxResults={max_results}"
        f"&publishedAfter={urllib.parse.quote(published_after)}&regionCode=KR&relevanceLanguage=ko",
        headers={"Authorization": "Bearer " + token})
    if st != 200:
        return []
    out = []
    for it in b.get("items") or []:
        vid = (it.get("id") or {}).get("videoId")
        sn = it.get("snippet") or {}
        if vid:
            out.append({"video_id": vid, "title": sn.get("title") or "",
                        "channel_id": sn.get("channelId") or "", "channel_title": sn.get("channelTitle") or ""})
    return out


def yt_video_details(token: str, video_ids: list[str]) -> dict[str, dict]:
    if not video_ids:
        return {}
    ids = ",".join(video_ids[:20])
    st, b = _http_json(f"{YT_API}/videos?part=snippet,statistics&id={urllib.parse.quote(ids)}",
                       headers={"Authorization": "Bearer " + token})
    if st != 200:
        return {}
    out = {}
    for it in b.get("items") or []:
        sn = it.get("snippet") or {}
        stt = it.get("statistics") or {}
        out[it.get("id")] = {"title": sn.get("title") or "", "description": sn.get("description") or "",
                             "channel_id": sn.get("channelId") or "", "channel_title": sn.get("channelTitle") or "",
                             "published_at": sn.get("publishedAt") or "",
                             "views": int(stt.get("viewCount") or 0)}
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Instagram / Facebook / Threads (읽기·답글)
# ─────────────────────────────────────────────────────────────────────────────
def ig_user_id() -> str:
    ig = os.environ.get("IG_USER_ID", "").strip()
    if ig:
        return ig
    tok = os.environ.get("META_ACCESS_TOKEN", "")
    if not tok:
        return ""
    st, b = _http_json(f"{GRAPH}/me/accounts?fields=id,name,instagram_business_account&access_token={tok}")
    if st == 200:
        for p in b.get("data") or []:
            ib = p.get("instagram_business_account") or {}
            if ib.get("id"):
                return str(ib["id"])
    return ""


def ig_account() -> dict:
    tok, ig = os.environ.get("META_ACCESS_TOKEN", ""), ig_user_id()
    if not (tok and ig):
        return {"ready": False, "error": "키 없음(META_ACCESS_TOKEN·IG_USER_ID)"}
    st, b = _http_json(f"{GRAPH}/{ig}?fields=username,followers_count,media_count&access_token={tok}")
    if st == 200 and b.get("username"):
        return {"ready": True, "user_id": ig, "username": b.get("username"), "followers": b.get("followers_count")}
    return {"ready": False, "error": f"HTTP {st} {_err_msg(b)}"}


def ig_recent_media(limit: int = 3) -> list[dict]:
    tok, ig = os.environ.get("META_ACCESS_TOKEN", ""), ig_user_id()
    if not (tok and ig):
        return []
    st, b = _http_json(f"{GRAPH}/{ig}/media?fields=id,permalink,caption,timestamp,media_type,comments_count"
                       f"&limit={limit}&access_token={tok}")
    if st != 200:
        return []
    return list(b.get("data") or [])[:limit]


def ig_media_comments(media_id: str, limit: int = 25) -> dict:
    tok = os.environ.get("META_ACCESS_TOKEN", "")
    st, b = _http_json(f"{GRAPH}/{media_id}/comments?fields=id,text,username,timestamp,like_count"
                       f"&limit={limit}&access_token={tok}")
    if st != 200:
        return {"ok": False, "status": st, "error": f"댓글 조회 HTTP {st} {_err_msg(b)}", "items": []}
    return {"ok": True, "status": st, "items": b.get("data") or []}


def ig_reply(comment_id: str, text: str) -> dict:
    tok = os.environ.get("META_ACCESS_TOKEN", "")
    st, b = _http_json(f"{GRAPH}/{comment_id}/replies", method="POST",
                       headers={"Content-Type": "application/x-www-form-urlencoded"},
                       data=urllib.parse.urlencode({"message": str(text)[:2200], "access_token": tok}).encode())
    if st == 200 and b.get("id"):
        return {"ok": True, "comment_id": b.get("id")}
    return {"ok": False, "status": st, "error": f"답글 HTTP {st} {_err_msg(b)}"}


def ig_comment(media_id: str, text: str) -> dict:
    tok = os.environ.get("META_ACCESS_TOKEN", "")
    st, b = _http_json(f"{GRAPH}/{media_id}/comments", method="POST",
                       headers={"Content-Type": "application/x-www-form-urlencoded"},
                       data=urllib.parse.urlencode({"message": str(text)[:2200], "access_token": tok}).encode())
    if st == 200 and b.get("id"):
        return {"ok": True, "comment_id": b.get("id")}
    return {"ok": False, "status": st, "error": f"댓글 HTTP {st} {_err_msg(b)}"}


def fb_page_context() -> dict:
    tok, page_id = os.environ.get("META_ACCESS_TOKEN", ""), os.environ.get("FACEBOOK_PAGE_ID", "") or "1507113559152434"
    if not tok:
        return {"ready": False, "error": "키 없음(META_ACCESS_TOKEN)"}
    st, b = _http_json(f"{GRAPH}/{page_id}?fields=access_token,name&access_token={tok}")
    if st == 200 and b.get("access_token"):
        return {"ready": True, "page_token": b["access_token"], "page_id": page_id, "name": b.get("name")}
    return {"ready": False, "error": f"페이지 토큰 HTTP {st} {_err_msg(b)}"}


def fb_recent_posts(page_token: str, page_id: str, limit: int = 2) -> dict:
    st, b = _http_json(f"{GRAPH}/{page_id}/published_posts?fields=id,message,created_time,permalink_url"
                       f"&limit={limit}&access_token={page_token}")
    if st != 200:
        return {"ok": False, "status": st, "error": f"게시물 조회 HTTP {st} {_err_msg(b)}", "items": []}
    return {"ok": True, "items": b.get("data") or []}


def fb_post_comments(page_token: str, post_id: str) -> dict:
    st, b = _http_json(f"{GRAPH}/{post_id}/comments?fields=id,message,from,created_time&limit=25"
                       f"&access_token={page_token}")
    if st != 200:
        return {"ok": False, "status": st, "error": f"댓글 조회 HTTP {st} {_err_msg(b)}", "items": []}
    return {"ok": True, "items": b.get("data") or []}


def fb_reply(page_token: str, comment_id: str, text: str) -> dict:
    st, b = _http_json(f"{GRAPH}/{comment_id}/comments", method="POST",
                       headers={"Content-Type": "application/x-www-form-urlencoded"},
                       data=urllib.parse.urlencode({"message": str(text)[:2200],
                                                    "access_token": page_token}).encode())
    if st == 200 and b.get("id"):
        return {"ok": True, "comment_id": b.get("id")}
    return {"ok": False, "status": st, "error": f"답글 HTTP {st} {_err_msg(b)}"}


def threads_context() -> dict:
    tok, uid = os.environ.get("THREADS_ACCESS_TOKEN", ""), os.environ.get("THREADS_USER_ID", "") or "me"
    return {"ready": bool(tok), "token": tok, "user": uid}


def threads_recent_media(limit: int = 2) -> list[dict]:
    ctx = threads_context()
    if not ctx["ready"]:
        return []
    st, b = _http_json(f"https://graph.threads.net/v1.0/{ctx['user']}/threads?fields=id,text,permalink,timestamp"
                       f"&limit={limit}&access_token={ctx['token']}")
    return (b.get("data") or [])[:limit] if st == 200 else []


def threads_replies(ctx: dict, media_id: str) -> dict:
    st, b = _http_json(f"https://graph.threads.net/v1.0/{media_id}/replies?fields=id,text,username,timestamp"
                       f"&access_token={ctx['token']}")
    if st != 200:
        return {"ok": False, "status": st, "error": f"답글 조회 HTTP {st} {_err_msg(b)}", "items": []}
    return {"ok": True, "items": b.get("data") or []}


def threads_answer(ctx: dict, reply_to_id: str, text: str) -> dict:
    """스레드 답글 — social_publish.threads_reply 재사용."""
    try:
        import social_publish as SP
        return SP.threads_reply(reply_to_id, str(text)[:500])
    except Exception as exc:                                 # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:160]}


# ─────────────────────────────────────────────────────────────────────────────
# 기록(ledger) · 정책 카운트
# ─────────────────────────────────────────────────────────────────────────────
def load_ledger() -> dict:
    d = load(LEDGER_PATH, {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("replied", {})
    d.setdefault("cta", {})
    d.setdefault("days", {})
    d.setdefault("items", [])
    d.setdefault("blocked", [])
    return d


def _day(ledger: dict, day: str) -> dict:
    return ledger.setdefault("days", {}).setdefault(day, {})


def day_count(ledger: dict, day: str, channel: str, kind: str = "replies") -> int:
    return int((((ledger.get("days") or {}).get(day) or {}).get(channel) or {}).get(kind, 0) or 0)


def log_item(ledger: dict, rec: dict) -> None:
    ledger["items"] = (ledger.get("items") or []) + [rec]
    ledger["items"] = ledger["items"][-1000:]


def log_blocked(ledger: dict, channel: str, reason: str) -> None:
    ledger["blocked"] = ((ledger.get("blocked") or []) + [{"at": _iso(), "channel": channel,
                                                            "reason": str(reason)[:300]}])[-200:]


# ─────────────────────────────────────────────────────────────────────────────
# PART A — 내 채널 시청자 댓글 맞춤 답글 + 참여형 고정 CTA
# ─────────────────────────────────────────────────────────────────────────────
def _yt_channels_cfg() -> list[dict]:
    cfg = load(YT_CHANNELS_PATH, {}) or {}
    out = []
    for key, ch in (cfg.get("channels") or {}).items():
        out.append({"key": key, "name": ch.get("name") or key, "token_env": ch.get("token_env") or "",
                    "channel_id": ch.get("channel_id") or "", "enabled": bool(ch.get("enabled", True))})
    return out


THEME_FOR_CHANNEL = {"haebom_studio": "productivity", "maeum": "books",
                     "happytree_music": "music", "elysian": "music"}


def _find_my_cta(items: list[dict], my_cid: str) -> dict | None:
    """이미 내 채널이 단 참여형 CTA 댓글이 있는지(장부 유실 대비 멱등성)."""
    for th in items or []:
        top = (th.get("snippet") or {}).get("topLevelComment") or {}
        ts = top.get("snippet") or {}
        if ((ts.get("authorChannelId") or {}).get("value") or "") != my_cid:
            continue
        t = str(ts.get("textOriginal") or ts.get("textDisplay") or "").strip()
        if t.startswith("Q.") and ("👉" in t or "다음 편" in t):
            return {"id": top.get("id") or th.get("id"), "text": t}
    return None


def _next_teaser(ch_key: str, video_title: str) -> str:
    """채널 문안 목록(data/youtube-channels.json)에서 실제 '다음 편' 제목을 찾는다. 없으면 ''(테마 기본 예고)."""
    cfg = load(YT_CHANNELS_PATH, {}) or {}
    scripts = ((cfg.get("channels") or {}).get(ch_key) or {}).get("scripts") or []
    base = str(video_title or "").split(" | ")[0].strip()[:14]
    for i, s in enumerate(scripts):
        st = str(s.get("title") or "").split(" | ")[0].strip()
        if st and base and (st[:14] == base or st in str(video_title)):
            nxt = scripts[(i + 1) % len(scripts)]
            nt = str(nxt.get("title") or "").split(" | ")[0].strip()
            if nt and nt != st:
                return f"다음 편은 ‘{nt[:40]}’ 예정이에요."
    return ""


def run_part_a(live: bool = False, only: tuple[str, ...] | None = None,
               max_replies: int | None = None, now_dt: datetime | None = None,
               use_llm: bool | None = None) -> dict:
    """내 채널 시청자 댓글 답글 + 고정 CTA 댓글. live=False 면 계획만."""
    now_dt = now_dt or now()
    pol = policy()
    day = now_dt.strftime("%Y-%m-%d")
    out = {"ok": True, "live": False, "at": _iso(now_dt), "replied": [], "ctas": [],
           "skipped": [], "blocked": [], "preview": []}
    if live and os.path.exists(PAUSE_PATH):
        out["ok"] = True
        out["blocked"].append({"channel": "all", "reason": "업로드 일시정지(data/social-upload-pause.json)"})
        return out
    allowed = bool(live and (os.environ.get("GITHUB_ACTIONS") == "true"
                             or os.environ.get("NH_SOCIAL_ALLOW_LOCAL") == "1"))
    out["live"] = allowed
    ledger = load_ledger()
    per_run = pol.get("per_run") or {}
    caps = pol.get("reply_caps") or {}
    per_video_cap = int(pol.get("per_video_reply_cap") or 8)
    cta_pol = pol.get("cta") or {}
    cta_left_run = int(cta_pol.get("max_per_run") or 3)
    recent_n = int((pol.get("recent_items") or {}).get("youtube") or 3)
    only = tuple(only or ())

    def want(ch: str) -> bool:
        return (not only) or (ch in only) or ("all" in only)

    # ── YouTube ─────────────────────────────────────────────────────────────
    if want("youtube") and os.environ.get("YOUTUBE_CLIENT_ID") and os.environ.get("YOUTUBE_CLIENT_SECRET"):
        run_quota = int(per_run.get("youtube") or 5)
        if max_replies is not None:
            run_quota = min(run_quota, int(max_replies))
        for ch in _yt_channels_cfg():
            tok_env = ch["token_env"]
            if not ch["enabled"] or not hasattr(os.environ, "get"):
                continue
            if not os.environ.get(tok_env or ""):
                out["blocked"].append({"channel": f"youtube:{ch['key']}", "reason": f"{tok_env or '토큰 env'} 없음"})
                continue
            token, err = yt_access(tok_env)
            if err:
                out["blocked"].append({"channel": f"youtube:{ch['key']}", "reason": err})
                continue
            mine = yt_my_channel(token)
            if not mine.get("ok"):
                out["blocked"].append({"channel": f"youtube:{ch['key']}", "reason": mine.get("error")})
                continue
            my_cid = mine["channel_id"]
            brand_ch = ch["key"]
            theme = THEME_FOR_CHANNEL.get(brand_ch, "default")
            vids = yt_recent_videos(token, mine.get("uploads", ""), limit=recent_n)
            for v in vids:
                vid, vtitle = v["video_id"], v["title"]
                # ① 댓글 스레드를 먼저 읽는다 — 권한(force-ssl) 없으면 여기서 이번 채널 응대를 중단한다.
                threads = yt_comment_threads(token, vid, max_results=30)
                if not threads.get("ok"):
                    out["blocked"].append({"channel": f"youtube:{brand_ch}", "reason": threads.get("error")})
                    log_blocked(ledger, f"youtube:{brand_ch}", threads.get("error", ""))
                    break                                         # 권한(force-ssl) 부족 등 — 이 채널 응대는 이번 회차 중단
                items = threads.get("items") or []
                # ② 참여형 고정 CTA — 영상당 평생 1회.
                #    장부가 비어 있어도(기록 유실 대비) 내 채널이 이미 단 CTA 댓글이 있으면 다시 달지 않고 채택한다.
                cta_key = f"youtube:{vid}"
                if cta_key not in (ledger.get("cta") or {}):
                    adopt = _find_my_cta(items, my_cid)
                    if adopt:
                        ledger["cta"][cta_key] = {"at": _iso(now_dt), "comment_id": adopt["id"], "video_id": vid,
                                                  "pin_manual": True, "adopted": True}
                        out["skipped"].append({"channel": "youtube", "video_id": vid,
                                               "why": f"이미 고정 CTA 댓글 있음({adopt['id']}) — 장부에 채택(중복 게시 안 함)"})
                if (cta_pol.get("enabled", True) and cta_key not in (ledger.get("cta") or {})
                        and cta_left_run > 0
                        and day_count(ledger, day, "youtube", "ctas") < int(cta_pol.get("daily_cap") or 8)):
                    try:
                        import sns_omnibus as OMNI
                        cta = OMNI.pinned_cta({"id": vid, "title": vtitle, "theme": theme,
                                               "keyword": "", "next_teaser": _next_teaser(brand_ch, vtitle)},
                                              "youtube")
                    except Exception:                        # noqa: BLE001
                        cta = {"text": "Q. 오늘 영상 중 제일 공감됐던 부분은 어디였나요?\n"
                                       "다음 편에도 유용한 이야기로 돌아옵니다.\n"
                                       "👉 다음 편도 놓치지 않게 구독 + 알림 한 번만 눌러두세요!"}
                    text = cta["text"]
                    ok, why = safety_ok(text, "cta", pol)
                    if ok:
                        if allowed:
                            r = yt_insert_comment(token, vid, text)
                            rec = {"at": _iso(now_dt), "kind": "cta", "channel": "youtube",
                                   "channel_key": brand_ch, "video_id": vid, "video_title": vtitle,
                                   "text": text, "ok": bool(r.get("ok")),
                                   "comment_id": r.get("comment_id", ""),
                                   "error": r.get("error", ""),
                                   "pin_manual": True,
                                   "pin_url": ((f"https://www.youtube.com/watch?v={vid}&lc={r.get('comment_id')}")
                                               if r.get("ok") else "")}
                            log_item(ledger, rec)
                            if r.get("ok"):
                                ledger["cta"][cta_key] = {"at": _iso(now_dt), "comment_id": r.get("comment_id"),
                                                          "video_id": vid, "pin_manual": True}
                                _day(ledger, day).setdefault("youtube", {}).setdefault("ctas", 0)
                                ledger["days"][day]["youtube"]["ctas"] += 1
                                cta_left_run -= 1
                                out["ctas"].append(rec)
                            else:
                                out["skipped"].append({"channel": "youtube", "video_id": vid,
                                                       "why": r.get("error", "")})
                        else:
                            out["preview"].append({"channel": "youtube", "kind": "cta", "video_id": vid,
                                                   "video_title": vtitle, "text": text})
                    else:
                        out["skipped"].append({"channel": "youtube", "video_id": vid, "why": f"CTA 검사: {why}"})
                # ③ 시청자 댓글 → 맞춤 답글
                per_video_done = 0
                for th in items:
                    sn = (th.get("snippet") or {})
                    top = sn.get("topLevelComment") or {}
                    ts = top.get("snippet") or {}
                    cid = top.get("id") or th.get("id")
                    if not cid or sn.get("isPublic") is False:
                        continue
                    author_cid = ((ts.get("authorChannelId") or {}).get("value") or "")
                    if author_cid and author_cid == my_cid:
                        continue                               # 내가 쓴 댓글(CTA 포함)
                    rkey = f"youtube:{cid}"
                    if rkey in (ledger.get("replied") or {}):
                        continue
                    # 이미 내가 답글을 단 스레드는 건너뜀
                    already = False
                    for rc in ((th.get("replies") or {}).get("comments") or []):
                        ra = (((rc.get("snippet") or {}).get("authorChannelId") or {}).get("value") or "")
                        if ra == my_cid:
                            already = True
                            break
                    if already:
                        ledger["replied"][rkey] = {"at": _iso(now_dt), "note": "이미 답글 있음"}
                        continue
                    if day_count(ledger, day, "youtube", "replies") >= int(caps.get("youtube") or 25):
                        out["skipped"].append({"channel": "youtube", "why": "오늘 답글 상한 도달"})
                        break
                    if per_video_done >= per_video_cap:
                        break
                    if run_quota <= 0:
                        break
                    ctext = str(ts.get("textOriginal") or ts.get("textDisplay") or "")
                    seed = int(hashlib.sha1(cid.encode()).hexdigest()[:6], 16)
                    gen = generate_reply(ctext, vtitle, channel_key=brand_ch, seed=seed,
                                         use_llm=use_llm, pol=pol)
                    if not gen.get("ok"):
                        out["skipped"].append({"channel": "youtube", "comment_id": cid,
                                               "why": f"문안 검사: {gen.get('why')}"})
                        continue
                    text = gen["text"]
                    base = {"at": _iso(now_dt), "kind": "reply", "channel": "youtube", "channel_key": brand_ch,
                            "video_id": vid, "video_title": vtitle, "parent_id": cid,
                            "author": ts.get("authorDisplayName") or "", "comment": ctext[:200],
                            "text": text, "by": gen.get("by"), "intent": gen.get("intent")}
                    if allowed:
                        r = yt_insert_reply(token, cid, text)
                        rec = {**base, "ok": bool(r.get("ok")), "comment_id": r.get("comment_id", ""),
                               "error": r.get("error", "")}
                        log_item(ledger, rec)
                        if r.get("ok"):
                            ledger["replied"][rkey] = {"at": _iso(now_dt), "video_id": vid, "text": text,
                                                       "comment_id": r.get("comment_id")}
                            d = _day(ledger, day).setdefault("youtube", {})
                            d["replies"] = int(d.get("replies", 0)) + 1
                            per_video_done += 1
                            run_quota -= 1
                            out["replied"].append(rec)
                        else:
                            out["skipped"].append({"channel": "youtube", "comment_id": cid,
                                                   "why": r.get("error", "")})
                    else:
                        out["preview"].append({**base, "dry": True})
                        per_video_done += 1
                        run_quota -= 1
                # run_quota 소진 시 다음 채널로
                if run_quota <= 0:
                    break

    # ── Instagram ───────────────────────────────────────────────────────────
    if want("instagram") and os.environ.get("META_ACCESS_TOKEN"):
        acct = ig_account()
        if not acct.get("ready"):
            out["blocked"].append({"channel": "instagram", "reason": acct.get("error", "키·권한 없음")})
        else:
            my_username = str(acct.get("username") or "")
            run_quota_ig = int(per_run.get("instagram") or 3)
            cta_ig_left = 2                                     # 인스타 첫 댓글은 이번 회차 2건까지(유튜브 CTA 와 별도)
            write_blocked = False
            media_list = ig_recent_media(limit=int((pol.get("recent_items") or {}).get("instagram") or 3))
            for m in media_list:
                mid = m.get("id")
                permalink = m.get("permalink") or ""
                caption_first = str(m.get("caption") or "").split("\n")[0][:90]
                # ① 첫 댓글 CTA (권한 instagram_manage_comments 필요 — 없으면 오류를 기록만 하고 중단)
                cta_key = f"instagram:{mid}"
                if (cta_pol.get("enabled", True) and cta_key not in (ledger.get("cta") or {})
                        and not write_blocked and cta_ig_left > 0
                        and day_count(ledger, day, "youtube", "ctas") + day_count(ledger, day, "instagram", "ctas") < int(cta_pol.get("daily_cap") or 8)):
                    try:
                        import sns_omnibus as OMNI
                        cta = OMNI.pinned_cta({"id": str(mid), "title": caption_first, "theme": "default"}, "instagram")
                    except Exception:                        # noqa: BLE001
                        cta = {"text": "Q. 오늘 영상 중 제일 공감됐던 부분은 어디였나요?\n"
                                       "👉 저장해두고 필요할 때 다시 보고, 팔로우하면 다음 편도 바로 올라와요!"}
                    text = cta["text"]
                    ok, why = safety_ok(text, "cta", pol)
                    if ok:
                        if allowed:
                            r = ig_comment(str(mid), text)
                            rec = {"at": _iso(now_dt), "kind": "cta", "channel": "instagram", "media_id": str(mid),
                                   "permalink": permalink, "text": text, "ok": bool(r.get("ok")),
                                   "comment_id": r.get("comment_id", ""), "error": r.get("error", "")}
                            log_item(ledger, rec)
                            if r.get("ok"):
                                ledger["cta"][cta_key] = {"at": _iso(now_dt), "comment_id": r.get("comment_id")}
                                d = _day(ledger, day).setdefault("instagram", {})
                                d["ctas"] = int(d.get("ctas", 0)) + 1
                                cta_ig_left -= 1
                                out["ctas"].append(rec)
                            else:
                                out["skipped"].append({"channel": "instagram", "media_id": mid,
                                                       "why": r.get("error", "")})
                                if "HTTP 403" in str(r.get("error", "")) or "HTTP 400" in str(r.get("error", "")):
                                    write_blocked = True
                                    log_blocked(ledger, "instagram", r.get("error", ""))
                        else:
                            out["preview"].append({"channel": "instagram", "kind": "cta", "media_id": mid,
                                                   "text": text})
                # ② 시청자 댓글 읽기 → 답글
                if write_blocked:
                    continue
                cm = ig_media_comments(str(mid))
                if not cm.get("ok"):
                    out["blocked"].append({"channel": "instagram", "reason": cm.get("error")})
                    log_blocked(ledger, "instagram", cm.get("error", ""))
                    break
                for c in cm["items"]:
                    cid = c.get("id")
                    un = str(c.get("username") or "")
                    if not cid or (my_username and un == my_username):
                        continue
                    rkey = f"instagram:{cid}"
                    if rkey in (ledger.get("replied") or {}):
                        continue
                    if day_count(ledger, day, "instagram", "replies") >= int(caps.get("instagram") or 12) or run_quota_ig <= 0:
                        break
                    ctext = str(c.get("text") or "")
                    seed = int(hashlib.sha1(str(cid).encode()).hexdigest()[:6], 16)
                    gen = generate_reply(ctext, caption_first, channel_key="instagram", seed=seed,
                                         use_llm=use_llm, pol=pol)
                    if not gen.get("ok"):
                        continue
                    base = {"at": _iso(now_dt), "kind": "reply", "channel": "instagram", "media_id": str(mid),
                            "parent_id": str(cid), "author": un, "comment": ctext[:200],
                            "text": gen["text"], "by": gen.get("by")}
                    if allowed:
                        r = ig_reply(str(cid), gen["text"])
                        rec = {**base, "ok": bool(r.get("ok")), "comment_id": r.get("comment_id", ""),
                               "error": r.get("error", "")}
                        log_item(ledger, rec)
                        if r.get("ok"):
                            ledger["replied"][rkey] = {"at": _iso(now_dt), "text": gen["text"]}
                            d = _day(ledger, day).setdefault("instagram", {})
                            d["replies"] = int(d.get("replies", 0)) + 1
                            run_quota_ig -= 1
                            out["replied"].append(rec)
                        else:
                            out["skipped"].append({"channel": "instagram", "comment_id": cid,
                                                   "why": r.get("error", "")})
                            if "403" in str(r.get("error", "")) or "400" in str(r.get("error", "")):
                                write_blocked = True
                                log_blocked(ledger, "instagram", r.get("error", ""))
                                break
                    else:
                        out["preview"].append({**base, "dry": True})
                        run_quota_ig -= 1

    # ── Facebook 페이지 ────────────────────────────────────────────────────
    if want("facebook") and os.environ.get("META_ACCESS_TOKEN"):
        ctx = fb_page_context()
        if not ctx.get("ready"):
            out["blocked"].append({"channel": "facebook", "reason": ctx.get("error", "")})
        else:
            posts = fb_recent_posts(ctx["page_token"], ctx["page_id"],
                                    limit=int((pol.get("recent_items") or {}).get("facebook") or 2))
            if not posts.get("ok"):
                out["blocked"].append({"channel": "facebook", "reason": posts.get("error", "")})
                log_blocked(ledger, "facebook", posts.get("error", ""))
            else:
                run_quota_fb = int(per_run.get("facebook") or 2)
                write_blocked = False
                for post in posts["items"]:
                    pid = post.get("id")
                    if not pid or write_blocked:
                        continue
                    cm = fb_post_comments(ctx["page_token"], pid)
                    if not cm.get("ok"):
                        out["blocked"].append({"channel": "facebook", "reason": cm.get("error", "")})
                        log_blocked(ledger, "facebook", cm.get("error", ""))
                        break
                    for c in cm["items"]:
                        cid = c.get("id")
                        if not cid or ((c.get("from") or {}).get("id") == ctx["page_id"]):
                            continue
                        rkey = f"facebook:{cid}"
                        if rkey in (ledger.get("replied") or {}):
                            continue
                        if day_count(ledger, day, "facebook", "replies") >= int(caps.get("facebook") or 8) or run_quota_fb <= 0:
                            break
                        ctext = str(c.get("message") or "")
                        seed = int(hashlib.sha1(str(cid).encode()).hexdigest()[:6], 16)
                        gen = generate_reply(ctext, str(post.get("message") or "")[:90], channel_key="facebook",
                                             seed=seed, use_llm=use_llm, pol=pol)
                        if not gen.get("ok"):
                            continue
                        if allowed:
                            r = fb_reply(ctx["page_token"], str(cid), gen["text"])
                            rec = {"at": _iso(now_dt), "kind": "reply", "channel": "facebook", "post_id": pid,
                                   "parent_id": str(cid), "comment": ctext[:200], "text": gen["text"],
                                   "ok": bool(r.get("ok")), "comment_id": r.get("comment_id", ""),
                                   "error": r.get("error", "")}
                            log_item(ledger, rec)
                            if r.get("ok"):
                                ledger["replied"][rkey] = {"at": _iso(now_dt)}
                                d = _day(ledger, day).setdefault("facebook", {})
                                d["replies"] = int(d.get("replies", 0)) + 1
                                run_quota_fb -= 1
                                out["replied"].append(rec)
                            else:
                                out["skipped"].append({"channel": "facebook", "comment_id": cid,
                                                       "why": r.get("error", "")})
                                write_blocked = True
                                log_blocked(ledger, "facebook", r.get("error", ""))
                                break
                        else:
                            out["preview"].append({"channel": "facebook", "parent_id": str(cid),
                                                   "text": gen["text"], "dry": True})
                            run_quota_fb -= 1

    # ── Threads(토큰 있을 때) ────────────────────────────────────────────
    if want("threads"):
        ctx = threads_context()
        if ctx.get("ready"):
            for m in threads_recent_media(limit=2):
                mid = m.get("id")
                if not mid:
                    continue
                rs = threads_replies(ctx, mid)
                if not rs.get("ok"):
                    out["blocked"].append({"channel": "threads", "reason": rs.get("error")})
                    continue
                for c in rs["items"]:
                    cid = c.get("id")
                    rkey = f"threads:{cid}"
                    if not cid or rkey in (ledger.get("replied") or {}):
                        continue
                    gen = generate_reply(str(c.get("text") or ""), str(m.get("text") or "")[:90],
                                         channel_key="threads", seed=int(hashlib.sha1(str(cid).encode()).hexdigest()[:6], 16),
                                         use_llm=use_llm, pol=pol)
                    if not gen.get("ok"):
                        continue
                    if allowed:
                        r = threads_answer(ctx, str(cid), gen["text"])
                        rec = {"at": _iso(now_dt), "kind": "reply", "channel": "threads", "parent_id": str(cid),
                               "text": gen["text"], "ok": bool(r.get("ok")), "error": r.get("error", "")}
                        log_item(ledger, rec)
                        if r.get("ok"):
                            ledger["replied"][rkey] = {"at": _iso(now_dt)}
                            out["replied"].append(rec)
                        else:
                            out["skipped"].append({"channel": "threads", "why": r.get("error", "")})
                    else:
                        out["preview"].append({"channel": "threads", "parent_id": str(cid), "text": gen["text"], "dry": True})
        else:
            out["blocked"].append({"channel": "threads", "reason": "THREADS_ACCESS_TOKEN 없음"})

    ledger["updated_at"] = _iso(now_dt)
    ledger["note"] = ("내 채널 응대 기록 — 맞춤 답글(PART A)·참여형 고정 CTA. "
                      "유튜브 고정(pin)은 API 미지원 → pin_manual=true(첫 댓글 게시까지 자동).")
    if allowed:
        save(LEDGER_PATH, ledger)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# PART B — 외부 인기 영상 소통 초안(승인 큐)
# ─────────────────────────────────────────────────────────────────────────────
def load_drafts() -> dict:
    d = load(DRAFTS_PATH, {})
    if not isinstance(d, dict) or "items" not in d:
        d = {"schema": 1, "items": [], "updated_at": ""}
    return d


def _my_channel_ids() -> set[str]:
    cfg = load(YT_CHANNELS_PATH, {}) or {}
    return {str(c.get("channel_id")) for c in (cfg.get("channels") or {}).values() if c.get("channel_id")}


def render_drafts_md(doc: dict | None = None) -> str:
    doc = doc if doc is not None else load_drafts()
    pending = [x for x in (doc.get("items") or []) if x.get("status") == "승인대기"]
    posted = [x for x in (doc.get("items") or []) if x.get("status") == "게시됨"]
    lines = ["# 💬 외부 영상 소통 댓글 초안 (승인대기)", "",
             f"- 갱신: {_iso()} · 승인대기 **{len(pending)}건** · 게시됨 {len(posted)}건",
             "- ⚠️ 자동 게시 아님 — 대표님이 승인한 건만 `--approve <id> --live` 로 1건씩 게시한다.",
             "- 링크·홍보·브랜드·팔로우 요청 0건(안전 검사 통과분만).", ""]
    for d in pending[-30:]:
        lines += [f"## {d.get('id')} · {d.get('video_title', '')[:70]}",
                  f"- 영상: {d.get('video_url')} · 조회수 {d.get('views', 0):,} · 채널 {d.get('channel_title', '')}",
                  f"- 생성: {d.get('generated_by')} · {d.get('created_at')}",
                  "```", d.get("comment_text", ""), "```", ""]
    with open(DRAFTS_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return DRAFTS_MD


def external_drafts(max_new: int | None = None, now_dt: datetime | None = None,
                    use_llm: bool | None = None) -> dict:
    """동종 인기 영상 → 진정성 있는 소통 댓글 초안(승인대기). 절대 자동 게시하지 않는다."""
    now_dt = now_dt or now()
    pol = policy()
    day = now_dt.strftime("%Y-%m-%d")
    ext = pol.get("external_drafts") or {}
    out = {"ok": True, "at": _iso(now_dt), "added": [], "skipped": [], "blocked": []}
    doc = load_drafts()
    items = doc.get("items") or []
    today_n = sum(1 for x in items if str(x.get("created_at") or "").startswith(day))
    cap = int(ext.get("daily_cap") or 5)
    left = max(0, cap - today_n)
    if max_new is not None:
        left = min(left, int(max_new))
    if left <= 0:
        out["skipped"].append({"why": "오늘 초안 상한 도달"})
        return out
    token, err = yt_access("YOUTUBE_REFRESH_TOKEN")
    if err:
        out["blocked"].append({"channel": "youtube", "reason": err})
        return out
    queries = list(ext.get("queries") or [])
    qn = max(1, int(ext.get("queries_per_run") or 2))
    start = (today_n + len(items)) % max(1, len(queries)) if queries else 0
    picked_queries = [queries[(start + i) % len(queries)] for i in range(min(qn, len(queries)))] if queries else []
    published_after = (now_dt - timedelta(days=int(ext.get("max_age_days") or 14))).strftime("%Y-%m-%dT%H:%M:%SZ")
    mine = _my_channel_ids()
    existing_ids = {str(x.get("video_id")) for x in items}
    existing_fp = {fingerprint(x.get("comment_text") or "") for x in items}
    cands: list[dict] = []
    for q in picked_queries:
        for c in yt_search_popular(token, q, published_after=published_after, max_results=4):
            if c["video_id"] in existing_ids or (c["channel_id"] in mine):
                continue
            if any(x["video_id"] == c["video_id"] for x in cands):
                continue
            cands.append(c)
        if len(cands) >= max(left * 3, 6):
            break
    details = yt_video_details(token, [c["video_id"] for c in cands[:20]]) if cands else {}
    min_views = int(ext.get("min_views") or 10000)
    for c in cands:
        if left <= 0:
            break
        d = details.get(c["video_id"]) or {}
        views = int(d.get("views") or 0)
        if views < min_views:
            continue
        info = {"video_id": c["video_id"], "title": d.get("title") or c["title"],
                "description": d.get("description") or "", "channel_title": d.get("channel_title") or c.get("channel_title") or "",
                "views": views}
        gen = generate_external_comment(info, seed=len(items) + len(out["added"]),
                                        use_llm=use_llm, pol=pol)
        if not gen.get("ok"):
            out["skipped"].append({"video_id": c["video_id"], "why": gen.get("why")})
            continue
        fp = gen.get("fingerprint")
        if fp in existing_fp:
            out["skipped"].append({"video_id": c["video_id"], "why": "같은 문안 중복"})
            continue
        rec = {
            "id": f"cd-{now_dt.strftime('%Y%m%d')}-{hashlib.sha1((c['video_id'] + str(len(items))).encode()).hexdigest()[:4]}",
            "created_at": _iso(now_dt), "platform": "youtube", "video_id": c["video_id"],
            "video_url": f"https://www.youtube.com/watch?v={c['video_id']}",
            "video_title": info["title"][:120], "channel_title": info["channel_title"][:60],
            "views": views, "comment_text": gen["text"], "generated_by": gen.get("by"),
            "status": "승인대기", "approved_at": "", "posted_at": "", "posted_url": "",
        }
        items.append(rec)
        existing_fp.add(fp)
        existing_ids.add(c["video_id"])
        left -= 1
        out["added"].append(rec)
    doc["items"] = items[-200:]
    doc["updated_at"] = _iso(now_dt)
    doc["rule"] = ("외부 채널 댓글은 초안만 만든다 — 자동 게시 금지(스팸/섀도밴 방지). "
                   "대표 승인 뒤 `--approve <id> --live` 로 1건씩만 게시.")
    save(DRAFTS_PATH, doc)
    render_drafts_md(doc)
    return out


def get_draft(draft_id: str) -> dict | None:
    doc = load_drafts()
    for x in doc.get("items") or []:
        if x.get("id") == draft_id:
            return x
    return None


def approve_draft(draft_id: str, live: bool = False, now_dt: datetime | None = None) -> dict:
    """승인된 초안 1건을 실제로 게시한다(반드시 사람의 승인 뒤에만 호출)."""
    now_dt = now_dt or now()
    pol = policy()
    doc = load_drafts()
    target = None
    for x in doc.get("items") or []:
        if x.get("id") == draft_id:
            target = x
            break
    if not target:
        return {"ok": False, "error": f"초안 없음({draft_id})"}
    if target.get("status") == "게시됨":
        return {"ok": True, "duplicate": True, "posted_url": target.get("posted_url", "")}
    ok, why = safety_ok(target.get("comment_text") or "", "external", pol)
    if not ok:
        return {"ok": False, "error": f"안전 검사 실패: {why}"}
    if not live:
        return {"ok": True, "dry": True, "draft": target}
    if not (os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get("NH_SOCIAL_ALLOW_LOCAL") == "1"):
        return {"ok": False, "error": "실제 게시는 --live + (Actions 또는 NH_SOCIAL_ALLOW_LOCAL=1) 에서만"}
    token, err = yt_access("YOUTUBE_REFRESH_TOKEN")
    if err:
        return {"ok": False, "error": err}
    r = yt_insert_comment(token, target["video_id"], target["comment_text"])
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error", "게시 실패")}
    target["status"] = "게시됨"
    target["approved_at"] = target.get("approved_at") or _iso(now_dt)
    target["posted_at"] = _iso(now_dt)
    target["posted_url"] = f"https://www.youtube.com/watch?v={target['video_id']}&lc={r.get('comment_id', '')}"
    doc["updated_at"] = _iso(now_dt)
    save(DRAFTS_PATH, doc)
    render_drafts_md(doc)
    return {"ok": True, "posted_url": target["posted_url"], "comment_id": r.get("comment_id", "")}


# ─────────────────────────────────────────────────────────────────────────────
# 현황
# ─────────────────────────────────────────────────────────────────────────────
def status(save_it: bool = True) -> dict:
    pol = policy()
    ledger = load_ledger()
    drafts = load_drafts()
    day = now().strftime("%Y-%m-%d")
    yt_envs = {k: bool(os.environ.get(k)) for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET",
                                                     "YOUTUBE_REFRESH_TOKEN", "YOUTUBE_REFRESH_TOKEN_MAEUM",
                                                     "YOUTUBE_REFRESH_TOKEN_HAPPYTREE", "YOUTUBE_REFRESH_TOKEN_ELYSIAN")}
    doc = {
        "schema": 1, "updated_at": _iso(), "day": day,
        "today": {"youtube_replies": day_count(ledger, day, "youtube", "replies"),
                  "youtube_ctas": day_count(ledger, day, "youtube", "ctas"),
                  "instagram_replies": day_count(ledger, day, "instagram", "replies"),
                  "instagram_ctas": day_count(ledger, day, "instagram", "ctas"),
                  "facebook_replies": day_count(ledger, day, "facebook", "replies"),
                  "drafts": sum(1 for x in (drafts.get("items") or []) if str(x.get("created_at") or "").startswith(day))},
        "drafts_pending": sum(1 for x in (drafts.get("items") or []) if x.get("status") == "승인대기"),
        "channels": {
            "youtube": {"auto_reply": bool(yt_envs["YOUTUBE_CLIENT_ID"] and yt_envs["YOUTUBE_CLIENT_SECRET"] and yt_envs["YOUTUBE_REFRESH_TOKEN"]),
                        "force_ssl_note": "Haebom 토큰은 youtube.force-ssl 재동의 완료(2026-12-21) — 댓글 읽기·쓰기 가능. "
                                          "마음백과 토큰은 force-ssl 미동의(재동의 1회 필요).",
                        "note": "고정(pin)은 API 미지원 — 첫 댓글 자동 게시 후 Studio에서 1클릭 고정."},
            "instagram": {"auto_reply": bool(os.environ.get("META_ACCESS_TOKEN")),
                          "note": "댓글 읽기 가능(instagram_basic). 답글·첫 댓글 쓰기는 instagram_manage_comments 권한 추가 후."},
            "facebook": {"auto_reply": bool(os.environ.get("META_ACCESS_TOKEN")),
                         "note": "댓글 읽기 pages_read_user_content · 답글 pages_manage_engagement 권한 추가 후."},
            "threads": {"auto_reply": bool(os.environ.get("THREADS_ACCESS_TOKEN")),
                        "note": "THREADS_ACCESS_TOKEN 발급(1회) 후."},
        },
        "policy": {k: pol.get(k) for k in ("reply_caps", "per_video_reply_cap", "per_run", "cta", "external_drafts")},
        "recent_blocked": (ledger.get("blocked") or [])[-5:],
        "rule": pol.get("rule", ""),
    }
    if save_it:
        save(STATUS_PATH, doc)
    return doc


def status_text(doc: dict | None = None) -> str:
    d = doc or status(save_it=False)
    t = d["today"]
    lines = [f"[댓글 엔진] {d['updated_at']} · 오늘 답글 유튜브 {t['youtube_replies']}·인스타 {t['instagram_replies']}·"
             f"페이스북 {t['facebook_replies']} · CTA 유튜브 {t['youtube_ctas']}·인스타 {t['instagram_ctas']} · "
             f"외부 초안 {t['drafts']}(승인대기 {d['drafts_pending']})"]
    for k, r in d["channels"].items():
        lines.append(f"  · {k}: {'자동 가능' if r.get('auto_reply') else '키 없음'} — {r.get('note', '')[:110]}")
    for b in d.get("recent_blocked") or []:
        lines.append(f"  ⛔ {b.get('channel')}: {b.get('reason', '')[:120]}")
    return "\n".join(lines)


def summary_md(doc: dict | None = None) -> str:
    d = doc or status(save_it=False)
    t = d["today"]
    return "\n".join([
        "## 💬 댓글 엔진 현황", "",
        f"- 오늘: 유튜브 답글 {t['youtube_replies']} · CTA {t['youtube_ctas']} · 인스타 답글 {t['instagram_replies']} · "
        f"외부 초안 {t['drafts']} (승인대기 {d['drafts_pending']})",
        "- PART A(내 채널)만 자동 게시 · PART B(외부 채널)는 초안 → 대표 승인 뒤 1건씩 게시",
        "- 유튜브 고정(pin)은 API 미지원: 첫 댓글 자동 게시 후 Studio 1클릭", "",
    ])


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser(description="SNS 친밀 댓글·답글 자동화 엔진")
    ap.add_argument("--status", action="store_true", help="현황")
    ap.add_argument("--dry-run", action="store_true", help="계획만(게시 없음)")
    ap.add_argument("--live", action="store_true", help="실제 게시(Actions 안에서만)")
    ap.add_argument("--part", default="all", choices=["all", "a", "b"], help="a=내 채널 응대, b=외부 초안")
    ap.add_argument("--max-replies", type=int, default=None, help="이번 실행 유튜브 답글 상한")
    ap.add_argument("--drafts", type=int, default=None, help="이번 실행 외부 초안 상한")
    ap.add_argument("--approve", default="", help="승인된 외부 초안 id 1건 게시(--live 필요)")
    ap.add_argument("--no-llm", action="store_true", help="LLM 없이 규칙 폴백만 사용")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    a = ap.parse_args()
    if a.status:
        doc = status(save_it=True)
        print(status_text(doc))
        if a.summary:
            with open(a.summary, "a", encoding="utf-8") as f:
                f.write(summary_md(doc) + "\n")
        return 0
    if a.approve:
        r = approve_draft(a.approve, live=a.live)
        print(json.dumps(r, ensure_ascii=False, indent=1)[:1200])
        return 0 if r.get("ok") else 1
    use_llm = False if a.no_llm else None
    if a.part in ("all", "a"):
        res = run_part_a(live=a.live and not a.dry_run, max_replies=a.max_replies, use_llm=use_llm)
        print(f"[댓글 A] {'실제 게시' if res['live'] else '시험'} · 답글 {len(res['replied'])} · CTA {len(res['ctas'])} · "
              f"미리보기 {len(res['preview'])} · 건너뜀 {len(res['skipped'])} · 차단 {len(res['blocked'])}")
        for x in res["replied"][:8]:
            print(f"  ✅ 답글 {x.get('channel')} ← {str(x.get('comment'))[:40]} → {str(x.get('text'))[:60]}")
        for x in res["preview"][:8]:
            print(f"  · {x.get('channel')} {x.get('kind', 'reply')} → {str(x.get('text'))[:70]}")
        for x in res["blocked"][:6]:
            print(f"  ⛔ {x.get('channel')} — {str(x.get('reason'))[:120]}")
    if a.part in ("all", "b"):
        resb = external_drafts(max_new=a.drafts, use_llm=use_llm)
        print(f"[댓글 B] 외부 소통 초안 {len(resb['added'])}건 추가(승인대기) · 건너뜀 {len(resb['skipped'])}")
        for x in resb["added"][:5]:
            print(f"  📝 {x['id']} · {x['video_title'][:40]} → {x['comment_text'][:70]}")
        for x in resb.get("blocked", [])[:4]:
            print(f"  ⛔ {x.get('channel')} — {str(x.get('reason'))[:120]}")
    if a.summary:
        with open(a.summary, "a", encoding="utf-8") as f:
            f.write(summary_md(status(save_it=True)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
