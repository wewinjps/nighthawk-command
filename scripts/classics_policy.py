#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""고서(무저작권 클래식) 발행 정책 — 2026-12-22 대표 지시 전면 반영.

대표 원문 지시(2026-12-22 21:00)
  ① "단권으로 있는 1권짜리만 작업하도록한다. 몇부작 이런 거 하지 말고
      사서 보더라도 적어도 100장 넘는 거"
  ② "기본은 영어번역이고 그 외 국가에서 보면 자동으로 그 나라 맞게 나오게"
  ③ "음성지원도 해달라 했는데 그 나라 음성으로 나오는지"
  ④ "각 나라 판매사이트에 맞게 책이 판매돼야지"

이 파일이 강제하는 것
  · 단권 전용(single volume) — 분책·시리즈·몇부작 제목/슬러그/메타데이터 차단
  · 최소 100페이지 — 실제 PDF 페이지 수 `pages >= 100` (조판 밀도·여백·글꼴 꼼수 금지)
  · 단일 언어 판본 — 한 파일 안에 여러 언어 혼재 금지, 기본 언어 en
  · 언어 = 음성 1:1 일치 — 판본 언어와 TTS 보이스 언어(edge-tts 접두 + Web Speech lang) 일치
  · 국가/언어별 판매처 매트릭스(data/classics-distribution.json) — 검증 안 된 채널을 live 로 적지 않는다

2026-12-23 공장 정비 추가
  · 중복 제외 — Muse AI 기존 고전 25권(확인 20종)·기제작본·선행 5종은 만들지 않는다(data/classics-exclusions.json)
  · 품질 기준 — 단권 1권 · 100쪽+ · 영어 단일 기본 · 언어별 1:1 음성 · 출판사급 표지+내지 디자인
    (data/classics-quality-standards.json → quality_standards_violations())
  · Google Play Books 전용 트랙(gpb_original_only) — 고서(퍼블릭 도메인) 0건 차단,
    100% 자체 창작 실용 단행본 100쪽+ 3트랙만(data/gpb-original-track.json → gpb_original_only_violations())
"""
from __future__ import annotations

import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DISTRIBUTION_PATH = os.path.join(ROOT, "data", "classics-distribution.json")

MIN_PAGES = 100
DEFAULT_LANG = "en"
SUPPORTED_LANGS = ("en", "ko", "ja", "es", "zh", "de", "fr")

# 웹 리더·음성 재생이 같은 언어로 맞춰지는지 대조하는 표 (본문 텍스트 언어 = 음성 언어)
SPEECH_LANG = {
    "en": "en-US", "ko": "ko-KR", "ja": "ja-JP", "es": "es-ES",
    "zh": "zh-CN", "de": "de-DE", "fr": "fr-FR",
}
# 언어별 기본 자연 성우(edge-tts 신경망 음성, 0원)
DEFAULT_VOICE = {
    "en": "en-US-GuyNeural", "ko": "ko-KR-SunHiNeural", "ja": "ja-JP-KeitaNeural",
    "es": "es-ES-AlvaroNeural", "zh": "zh-CN-YunxiNeural", "de": "de-DE-ConradNeural",
    "fr": "fr-FR-HenriNeural",
}
VOICE_LOCALE_PREFIX = {code: code + "-" for code in SUPPORTED_LANGS}

# 지원 언어별 통화·판매 지역 — 판매처 제출 패키지의 메타데이터·가격 통화를 그 나라 언어로 맞춘다
LANG_CURRENCY = {"en": "USD", "ko": "KRW", "ja": "JPY", "es": "EUR", "zh": "TWD", "de": "EUR", "fr": "EUR"}
LANG_COUNTRY = {
    "en": "worldwide (US/GB/CA/AU/IN)",
    "ko": "KR (South Korea)",
    "ja": "JP (Japan)",
    "es": "ES/MX/AR/CO/CL (Spain & Latin America)",
    "zh": "TW/HK (Traditional Chinese storefronts)",
    "de": "DE/AT/CH (DACH)",
    "fr": "FR/BE/CA/CH (Francophone)",
}

# ── 1. 단권 전용 게이트 ───────────────────────────────────────────────────────
# 제목·슬러그·메타에 분책/시리즈 표시가 있으면 차단한다. (본문 장 제목은 검사 대상이 아니다)
_MULTI_VOLUME_PATTERNS = [
    re.compile(r"\bpart[\s._-]*(?:[1-9]|1[0-9])\b", re.I),
    re.compile(r"\bpart[\s._-]*(?:i{1,3}|iv|vi{0,3}|ix|xi{0,3}|xii)\b", re.I),
    re.compile(r"\bvol(?:ume)?\.?[\s._-]*(?:[1-9]|1[0-9])\b", re.I),
    re.compile(r"\bvol(?:ume)?\.?[\s._-]*(?:i{1,3}|iv|v|vi{0,3}|ix|x)\b", re.I),
    re.compile(r"\bbook[\s._-]*(?:[1-9]|1[0-9])\s*(?:of|/)\s*(?:[2-9]|1[0-9])\b", re.I),
    re.compile(r"\b(?:1|2|3|4)\s*(?:of|/)\s*(?:2|3|4|5)\b"),
    re.compile(r"(?:^|[\s(\[])제?\s*[1-9]\s*부(?:작)?(?=[\s)\]·:,.—-]|$)", re.I),
    re.compile(r"\b[1-9]\s*부작\b"),
    re.compile(r"\b(?:box\s*set|boxed\s*set|complete\s+series|book\s+series)\b", re.I),
    re.compile(r"\bseries\b", re.I),
    re.compile(r"(?:^|\s)시리즈(?:\s|$|[)\]·:,.—-])"),
    re.compile(r"\b전집\b|\b박스\s*세트\b|\b[2-9]\s*권\s*세트\b"),
    re.compile(r"\b[2-9]\s*[-–]?\s*volume\s+(?:set|edition)\b", re.I),
]
_MULTI_VOLUME_FIELDS = ("part", "part_no", "volume", "volume_no", "vol", "series", "series_name",
                        "series_id", "total_volumes", "volumes", "parts")


def _meta_texts(slug: str, manifest: dict | None, book: dict | None) -> list[tuple[str, str]]:
    """제목·슬러그처럼 '상품 이름'에 해당하는 글자만 모은다(본문 장 제목은 제외)."""
    man = manifest or {}
    bk = book or {}
    rows = [("slug", slug or "")]
    for k in ("title_ko", "title_en", "title", "subtitle", "meta_title", "short", "series", "name"):
        if man.get(k):
            rows.append(("manifest.%s" % k, str(man.get(k))))
    for k in ("title_ko", "title_en"):
        if man.get(k) and man.get(k) not in [v for _n, v in rows]:
            rows.append(("manifest.%s" % k, str(man.get(k))))
    for k in ("TITLE", "SUB"):
        if bk.get(k):
            rows.append(("book.%s" % k, str(bk.get(k))))
    return rows


def multi_volume_markers(slug: str, manifest: dict | None = None, book: dict | None = None) -> list[str]:
    """단권이 아니라는 표시(예: 'Part 1', 'Vol.2', '1부/2부', '2부작')를 찾는다."""
    hits: list[str] = []
    for field, text in _meta_texts(slug, manifest, book):
        for rx in _MULTI_VOLUME_PATTERNS:
            m = rx.search(text)
            if m:
                hits.append("%s:%s" % (field, m.group(0).strip()))
    man = manifest or {}
    for k in _MULTI_VOLUME_FIELDS:
        if k not in man:
            continue
        v = man.get(k)
        if v in (None, "", False, 0):
            continue
        if k in ("total_volumes", "volumes") and isinstance(v, (int, float)) and v <= 1:
            continue
        if k == "volumes" and isinstance(v, list) and len(v) <= 1:
            continue
        if k in ("series", "series_name") and not str(v).strip():
            continue
        hits.append("manifest.%s=%r" % (k, v))
    return hits


def is_single_volume(slug: str, manifest: dict | None = None, book: dict | None = None) -> bool:
    return not multi_volume_markers(slug, manifest, book)


# ── 2. 100페이지 게이트 + 꼼수 금지 ────────────────────────────────────────────
# 조판 상한 — 글꼴 13pt 초과, 줄간격 2.0배 초과, 여백 100pt(35mm) 초과, 밀도 페이지당 120단어 미만은 꼼수로 본다.
TYPOGRAPHY_LIMITS = {
    "body_font_pt_max": 13.0,
    "body_font_pt_min": 8.0,
    "leading_ratio_max": 2.0,
    "leading_ratio_min": 1.15,
    "margin_pt_max": 100.0,       # 35mm — 보통 책 여백(18~28mm)보다 넓으면 페이지 부풀리기
    "min_words_per_page": 120,    # 실제 본문 밀도(A4 기준 정상 활자 300~500단어)
}


def typography_violations(body_font_pt: float, leading_pt: float, margins_pt: list[float] | None = None) -> list[str]:
    """조판 수치가 '진짜 읽을 책'의 범위를 벗어났는지."""
    out = []
    lim = TYPOGRAPHY_LIMITS
    if body_font_pt > lim["body_font_pt_max"]:
        out.append("font_too_large:%.1fpt" % body_font_pt)
    if body_font_pt < lim["body_font_pt_min"]:
        out.append("font_too_small:%.1fpt" % body_font_pt)
    ratio = (leading_pt / body_font_pt) if body_font_pt else 0
    if ratio > lim["leading_ratio_max"]:
        out.append("leading_too_loose:%.2fx" % ratio)
    if ratio < lim["leading_ratio_min"]:
        out.append("leading_too_tight:%.2fx" % ratio)
    for m in margins_pt or []:
        if m > lim["margin_pt_max"]:
            out.append("margin_too_wide:%.0fpt" % m)
    return out


def pages_gate(pages: int | None) -> list[str]:
    if not pages or pages < MIN_PAGES:
        return ["pages_below_%d:%s" % (MIN_PAGES, pages if pages is not None else "unknown")]
    return []


def density_gate(words: int | None, pages: int | None, *, min_words_per_page: int | None = None) -> list[str]:
    """페이지 수를 여백·큰 글씨로 부풀리지 않았는지 — 실제 PDF에서 뽑은 단어 수로 확인."""
    if not pages or words is None:
        return []
    need = min_words_per_page or TYPOGRAPHY_LIMITS["min_words_per_page"]
    if (words / max(1, pages)) < need:
        return ["density_too_low:%.0f_words_per_page<%.0f" % (words / max(1, pages), need)]
    return []


# ── 3. 단일 언어 게이트 (한 파일에 다국어 혼재 금지) ───────────────────────────
_HANGUL = re.compile(r"[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]")
_KANA = re.compile(r"[\u3040-\u30ff]")
_HANZI = re.compile(r"[\u4e00-\u9fff]")
_LATIN = re.compile(r"[A-Za-z]")
# 모국어 글자 비중이 이보다 낮으면 혼재로 본다(고유명사·약간의 차용어는 허용).
MIN_PRIMARY_RATIO = 0.95


def script_counts(text: str) -> dict:
    t = text or ""
    han, kana, hanzi, latin = len(_HANGUL.findall(t)), len(_KANA.findall(t)), len(_HANZI.findall(t)), len(_LATIN.findall(t))
    return {"hangul": han, "kana": kana, "hanzi": hanzi, "latin": latin,
            "total": han + kana + hanzi + latin}


def detect_script_lang(text: str) -> str:
    c = script_counts(text)
    tot = c["total"] or 1
    if c["kana"] / tot >= 0.02:
        return "ja"
    if c["hangul"] / tot >= 0.5:
        return "ko"
    if c["hanzi"] / tot >= 0.5:
        return "zh"
    if c["latin"] / tot >= 0.5:
        return "en"
    return ""


def primary_lang_ratio(text: str, lang: str) -> float:
    c = script_counts(text)
    tot = c["total"]
    if not tot:
        return 1.0
    if lang == "ko":
        native = c["hangul"]
    elif lang == "ja":
        native = c["kana"] + c["hanzi"]        # 일본어는 가나+한자 혼용이 정상
    elif lang == "zh":
        native = c["hanzi"]
    elif lang in ("en", "es", "fr", "de"):
        native = c["latin"]
    else:
        native = c["latin"]
    return native / tot


def language_mix_violations(text: str, lang: str) -> list[str]:
    """판본 하나가 한 언어만 쓰는지 확인 — 다른 문자권 글자가 섞이면 차단."""
    if not text or not text.strip():
        return ["empty_text"]
    out = []
    c = script_counts(text)
    tot = c["total"] or 1
    # 비라틴 문자권끼리 섞임(예: 한국어 판본에 한자·가나·한글이 뒤섞임)
    if lang in ("en", "es", "fr", "de"):
        foreign = c["hangul"] + c["kana"] + c["hanzi"]
    elif lang == "ko":
        foreign = c["kana"] + (c["hanzi"] if c["hanzi"] / tot > 0.05 else 0) + c["latin"]
    elif lang == "ja":
        foreign = c["hangul"] + c["latin"]
    elif lang == "zh":
        foreign = c["hangul"] + c["kana"] + c["latin"]
    else:
        foreign = 0
    ratio = foreign / tot
    if ratio > (1.0 - MIN_PRIMARY_RATIO) + 1e-9:
        out.append("language_mixed:%s_foreign=%.1f%%(max_%.1f%%)" % (
            lang, ratio * 100, (1 - MIN_PRIMARY_RATIO) * 100))
    return out


# ── 4. 언어 = 음성 1:1 일치 ───────────────────────────────────────────────────
def voice_matches_lang(voice: str, lang: str) -> bool:
    """edge-tts 보이스 이름이 판본 언어와 같은 로케일인지(ko 판본에 en 음성 금지)."""
    v = str(voice or "")
    pref = VOICE_LOCALE_PREFIX.get(lang, lang + "-")
    return v.lower().startswith(pref.lower())


def audio_lang_violations(voice: str, lang: str, speech_lang: str | None = None) -> list[str]:
    out = []
    if not voice_matches_lang(voice, lang):
        out.append("voice_lang_mismatch:voice=%s lang=%s" % (voice, lang))
    if speech_lang and speech_lang.lower().split("-")[0] != lang:
        out.append("speech_lang_mismatch:speech=%s lang=%s" % (speech_lang, lang))
    return out


# ── 5. 종합 발행 게이트 ───────────────────────────────────────────────────────
def publication_gate(slug: str, manifest: dict | None, book: dict | None, *, pages: int | None,
                     plain_text: str, words: int | None = None, lang: str | None = None,
                     voice: str | None = None, speech_lang: str | None = None,
                     typography: dict | None = None) -> dict:
    """발행 전 모든 규칙을 한 번에 확인한다. reasons 가 비어야 발행 가능."""
    man = manifest or {}
    bk = book or {}
    lang = (lang or man.get("lang") or DEFAULT_LANG).lower()
    reasons: list[str] = []
    reasons += ["multi_volume:" + x for x in multi_volume_markers(slug, man, bk)]
    reasons += pages_gate(pages)
    reasons += density_gate(words, pages)
    if typography:
        reasons += typography_violations(float(typography.get("body_font_pt") or 0),
                                         float(typography.get("leading_pt") or 0),
                                         typography.get("margins_pt") or [])
    reasons += language_mix_violations(plain_text, lang)
    detected = detect_script_lang(plain_text)
    if lang in ("en", "ko", "ja", "zh") and detected and detected != lang:
        reasons.append("language_detected_mismatch:detected=%s declared=%s" % (detected, lang))
    if voice is not None:
        reasons += audio_lang_violations(voice, lang, speech_lang if speech_lang is not None else SPEECH_LANG.get(lang))
    if lang not in SUPPORTED_LANGS:
        reasons.append("unsupported_lang:%s" % lang)
    return {"ok": not reasons, "lang": lang, "pages": pages, "reasons": reasons,
            "primary_ratio": round(primary_lang_ratio(plain_text, lang), 4),
            "scripts": script_counts(plain_text)}


# ── 6. 국가·언어별 판매처 매트릭스 ────────────────────────────────────────────
STATUS_VALUES = ("live", "ready", "needs_account", "pending_2fa", "suspended_appeal", "pd_banned", "paid_skip")
# 실제 판매처 매트릭스(matrix)에 들어갈 수 있는 상태 — 계정이 살아 있고 고서 발매가 가능한 것만
USABLE_STATUSES = ("live", "ready", "needs_account", "pending_2fa")
# 고서 발매 불가·유료 상태 — blocked_platforms 에만 쓰고 matrix 에는 절대 넣지 않는다
BLOCKED_STATUSES = ("suspended_appeal", "pd_banned", "paid_skip")
STATUS_MEANING = {
    "live": "판매 페이지 HTTP 200 등 실측으로 확인됨 — 바로 판매 중",
    "ready": "계정 보유·인증 완료 — 1회 로그인 확인 후 업로드 가능",
    "needs_account": "계정 미개설 — 계정 생성·심사 필요",
    "pending_2fa": "계정 보유 — 2단계 인증만 남음",
    "suspended_appeal": "계정 비승인·정지 — 이의신청 전까지 판매 불가(고서 제외)",
    "pd_banned": "플랫폼 정책상 퍼블릭 도메인 고서 발매 금지",
    "paid_skip": "유료 등록비·조건으로 0원 원칙상 제외",
}

# 판매처가 지원하는 판본 형식(2026-12-22 21:14 대표 지시)
#   ebook_only       전자책만 (음성 미지원 → 오디오 누락은 오류·경고 아님)
#   ebook_and_audio  전자책 + 같은 언어 오디오 함께
#   audio_only       오디오북 전용 유통사 (MP3/M4B + 메타데이터만)
FORMAT_SUPPORTS = ("ebook_only", "ebook_and_audio", "audio_only")
FORMAT_MEANING = {
    "ebook_only": "전자책(EPUB3/PDF)만 패키징 — 음성 미지원 판매처, 오디오 누락은 오류·경고 아님",
    "ebook_and_audio": "같은 언어 전자책 + 오디오북을 함께 패키징·업로드",
    "audio_only": "오디오북(MP3/M4B + 메타데이터)만 별도 패키징 — 전자책 불필요",
}
FORMAT_REQUIRES = {
    "ebook_only": {"must": ["pdf", "epub"], "forbidden": ["audio", "m4b", "mp3", "audio_zip"]},
    "ebook_and_audio": {"must": ["pdf", "epub", "audio"], "forbidden": []},
    "audio_only": {"must": ["audio"], "forbidden": ["pdf", "epub"]},
}
_AUDIO_KINDS = {"audio", "audio_zip", "m4b", "mp3"}
_EBOOK_KINDS = {"pdf", "epub"}


def _kind_set(files: list) -> set[str]:
    kinds = set()
    for f in files or []:
        k = str((f.get("kind") if isinstance(f, dict) else None) or "").lower()
        if not k and isinstance(f, dict):
            name = str(f.get("path") or "").lower()
            if name.endswith(".pdf"):
                k = "pdf"
            elif name.endswith(".epub"):
                k = "epub"
            elif name.endswith(".m4b"):
                k = "m4b"
            elif name.endswith(".mp3") or "audio" in name:
                k = "audio"
        kinds.add(k)
    return kinds


def format_ok(kinds: set[str], fmt: str) -> tuple[bool, list[str]]:
    """형식별 필수/금지 파일 종류를 확인한다. ebook_only 는 오디오 누락을 문제 삼지 않는다."""
    req = FORMAT_REQUIRES.get(fmt)
    if not req:
        return False, ["unknown_format_support:%s" % fmt]
    errs = []
    for m in req["must"]:
        if m == "audio":
            if not (kinds & _AUDIO_KINDS):
                errs.append("missing_audio")
        elif m not in kinds:
            errs.append("missing_%s" % m)
    for forb in req["forbidden"]:
        if forb in _AUDIO_KINDS:
            if kinds & _AUDIO_KINDS:
                errs.append("audio_not_allowed_for_%s" % fmt)
                break
        elif forb in kinds:
            errs.append("%s_not_allowed_for_%s" % (forb, fmt))
    return (not errs), errs


def load_distribution(path: str | None = None) -> dict:
    p = path or DISTRIBUTION_PATH
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def channels_for_lang(dist: dict, lang: str) -> list[dict]:
    return list((dist.get("matrix") or {}).get(lang) or [])


def channel_info(dist: dict, channel_id: str) -> dict:
    return (dist.get("channels") or {}).get(channel_id) or {}


def allowed_channels_for_lang(dist: dict, lang: str) -> list[str]:
    return [r.get("channel") for r in channels_for_lang(dist, lang) if r.get("channel")]


def validate_distribution(dist: dict) -> list[str]:
    """매트릭스 자체 점검 — 모든 언어 커버, 상태값 유효, format_support 3종 전부 커버, live 는 증거 필수.

    2026-12-22 긴급 정정: Google Play Books(suspended_appeal)·Kobo Writing Life(pd_banned) 등 고서 발매 불가
    플랫폼은 matrix 에 들어오면 오류 — blocked_platforms 에만 있어야 한다.
    """
    errs = []
    chans = dist.get("channels") or {}
    blocked = dist.get("blocked_platforms") or {}
    mx = dist.get("matrix") or {}
    # 금지 플랫폼 — matrix 어느 언어에도 있으면 안 된다
    banned_ids = set(blocked) | {cid for cid, c in chans.items()
                                 if (c.get("status") in BLOCKED_STATUSES)}
    for cid, c in blocked.items():
        st = c.get("status")
        if st not in BLOCKED_STATUSES:
            errs.append("blocked_platform_not_blocked:%s=%s" % (cid, st))
        if st == "live":
            errs.append("blocked_platform_live:%s" % cid)
    for cid, c in chans.items():
        st = c.get("status")
        if st not in USABLE_STATUSES:
            errs.append("channel_not_usable:%s=%s" % (cid, st))
    for lang in SUPPORTED_LANGS:
        rows = mx.get(lang)
        if not rows:
            errs.append("missing_lang:%s" % lang)
            continue
        seen_formats = set()
        for r in rows:
            cid = r.get("channel")
            if cid in blocked or cid in banned_ids:
                errs.append("blocked_platform_in_matrix:%s/%s" % (lang, cid))
                continue
            if cid not in chans:
                errs.append("unknown_channel:%s/%s" % (lang, cid))
                continue
            st = r.get("status")
            if st not in USABLE_STATUSES:
                errs.append("bad_status:%s/%s=%s" % (lang, cid, st))
            if st == "live" and not (r.get("evidence") or chans.get(cid, {}).get("evidence")):
                errs.append("live_without_evidence:%s/%s" % (lang, cid))
            if r.get("currency") and r.get("currency") != LANG_CURRENCY[lang]:
                errs.append("currency_mismatch:%s/%s=%s!=%s" % (lang, cid, r.get("currency"), LANG_CURRENCY[lang]))
            fs = r.get("format_support") or chans.get(cid, {}).get("format_support")
            if fs not in FORMAT_SUPPORTS:
                errs.append("bad_format_support:%s/%s=%s" % (lang, cid, fs))
            else:
                seen_formats.add(fs)
        missing = [f for f in FORMAT_SUPPORTS if f not in seen_formats]
        if missing:
            errs.append("missing_format_for_lang:%s:%s" % (lang, ",".join(missing)))
    for req_id in ("google_play_books", "kobo"):
        if req_id not in blocked:
            errs.append("missing_blocked_platform:%s" % req_id)
    if (blocked.get("google_play_books") or {}).get("status") != "suspended_appeal":
        errs.append("google_play_must_be_suspended_appeal")
    if (blocked.get("kobo") or {}).get("status") != "pd_banned":
        errs.append("kobo_must_be_pd_banned")
    return errs


def channels_for_format(dist: dict, lang: str, fmt: str) -> list[dict]:
    out = []
    for r in channels_for_lang(dist, lang):
        fs = r.get("format_support") or channel_info(dist, r.get("channel")).get("format_support")
        if fs == fmt:
            out.append(r)
    return out


def validate_submission_package(pkg: dict, dist: dict) -> list[str]:
    """판매처 제출 패키지는 그 나라 언어 단일 판본 + 판매처 format_support 와 1:1 일치."""
    errs = []
    lang = str(pkg.get("lang") or "").lower()
    if lang not in SUPPORTED_LANGS:
        return ["unsupported_lang:%s" % lang]
    if str(pkg.get("metadata_lang") or "").lower() != lang:
        errs.append("metadata_lang_mismatch:%s!=%s" % (pkg.get("metadata_lang"), lang))
    if pkg.get("currency") != LANG_CURRENCY[lang]:
        errs.append("currency_mismatch:%s!=%s" % (pkg.get("currency"), LANG_CURRENCY[lang]))
    fmt = pkg.get("format_support")
    if fmt not in FORMAT_SUPPORTS:
        errs.append("bad_format_support:%s" % fmt)
    # 파일 이름·내용이 모두 해당 언어 단일 판본인지
    files = pkg.get("files") or []
    if not files:
        errs.append("no_files")
    for f in files:
        name = str(f.get("path") if isinstance(f, dict) else f)
        flang = (f.get("lang") if isinstance(f, dict) else None) or ""
        if flang and flang.lower() != lang:
            errs.append("file_lang_mismatch:%s:%s!=%s" % (name, flang, lang))
        base = os.path.basename(name).lower()
        # 다른 언어 표식(_ko.pdf, _ja.pdf …)이 붙은 파일이 섞이면 차단
        for other in SUPPORTED_LANGS:
            if other != lang and (("_%s." % other) in base or ("-%s." % other) in base or base.startswith(other + "_")):
                errs.append("foreign_lang_file:%s" % name)
    if pkg.get("mixed_language") is True:
        errs.append("mixed_language_true")
    if pkg.get("pages") is not None and int(pkg.get("pages") or 0) < MIN_PAGES:
        errs.append("pages_below_%d:%s" % (MIN_PAGES, pkg.get("pages")))
    # 형식 지원 1:1 — ebook_only 는 오디오 누락이 오류가 아니다
    if fmt in FORMAT_SUPPORTS and files:
        ok, ferrs = format_ok(_kind_set(files), fmt)
        if not ok:
            errs += ["format:%s" % x for x in ferrs]
    # 경고 목록에 ebook_only 의 '오디오 없음' 같은 경고가 있으면 안 된다
    if fmt == "ebook_only":
        for w in pkg.get("warnings") or []:
            if "audio" in str(w).lower() or "오디오" in str(w) or "음성" in str(w):
                errs.append("ebook_only_audio_warning:%s" % w)
    allowed = set(allowed_channels_for_lang(dist, lang))
    for ch in pkg.get("channels") or []:
        cid = ch.get("channel") if isinstance(ch, dict) else ch
        if cid not in allowed:
            errs.append("channel_not_for_lang:%s:%s" % (cid, lang))
            continue
        row = next((r for r in channels_for_lang(dist, lang) if r.get("channel") == cid), {})
        row_fmt = row.get("format_support") or channel_info(dist, cid).get("format_support")
        if fmt in FORMAT_SUPPORTS and row_fmt and row_fmt != fmt:
            errs.append("channel_format_mismatch:%s:%s!=%s" % (cid, row_fmt, fmt))
        cst = (ch.get("status") if isinstance(ch, dict) else None) or row.get("status") or channel_info(dist, cid).get("status")
        ev = (ch.get("evidence") if isinstance(ch, dict) else None) or row.get("evidence") or channel_info(dist, cid).get("evidence")
        if cst == "live" and not ev:
            errs.append("live_without_evidence:%s" % cid)
    return errs


# ── 7. 중복 제외 목록 · 품질 기준 · Google Play Books 원작 전용 트랙 (2026-12-23) ─ ───
EXCLUSIONS_PATH = os.path.join(ROOT, "data", "classics-exclusions.json")
QUALITY_STANDARDS_PATH = os.path.join(ROOT, "data", "classics-quality-standards.json")
GPB_TRACK_PATH = os.path.join(ROOT, "data", "gpb-original-track.json")
GPB_TRACK_ID = "gpb_original_only"


def load_exclusions(path: str | None = None) -> dict:
    with open(path or EXCLUSIONS_PATH, encoding="utf-8") as f:
        return json.load(f)


def load_quality_standards(path: str | None = None) -> dict:
    with open(path or QUALITY_STANDARDS_PATH, encoding="utf-8") as f:
        return json.load(f)


def load_gpb_track(path: str | None = None) -> dict:
    with open(path or GPB_TRACK_PATH, encoding="utf-8") as f:
        return json.load(f)


def _norm_title(s: str) -> str:
    return " ".join(re.sub(r"[^0-9a-z\uac00-\ud7a3]+", " ", str(s or "").lower()).split())


def exclusion_hit(en: str = "", ko: str = "", gt_title: str = "", aliases: tuple = ()) -> str:
    """중복 제외 목록(Muse AI 25권·기제작본·선행 5종)에 걸리면 그 id 를, 아니면 공백을 돌려준다.

    대조: 소문자·구두점 제거 후 ① 제목 완전 일치 ② 제목 앞부분 일치 ③ 12자 이상 키의 포함 일치.
    (「The Prince」 같은 짧은 제목이 다른 책 제목 중간에 우연히 걸리지 않게 ③은 긴 키만)
    """
    doc = load_exclusions()
    titles = [_norm_title(x) for x in (en, ko, gt_title, *aliases) if x]
    if not titles:
        return ""
    for row in doc.get("excluded") or []:
        keys = [_norm_title(row.get("en")), _norm_title(row.get("ko"))]
        keys += [_norm_title(a) for a in (row.get("aliases") or [])]
        for k in [k for k in keys if k]:
            for t in titles:
                if t == k or t.startswith(k + " ") or (len(k) >= 12 and k in t):
                    return str(row.get("id") or row.get("en") or k)
    return ""


def quality_standards_violations(work: dict) -> list[str]:
    """고서·전자책 0원 공장 품질 기준(data/classics-quality-standards.json) 게이트.

    work 예: {"pages": 117, "single_volume": True, "lang": "en", "voice": "en-US-GuyNeural",
              "cover_grade": True, "interior_grade": True, "design_review": True}
    표지·내지·육안 검수 플래그는 빠뜨리면 '미확인'으로 통과시키지 않는다.
    """
    doc = load_quality_standards()
    std = doc.get("standards") or {}
    out: list[str] = []
    if (std.get("single_volume") or {}).get("required") and work.get("single_volume") is not True:
        out.append("quality:single_volume_required")
    min_pages = int((std.get("min_pages") or {}).get("pages") or MIN_PAGES)
    pages = work.get("pages")
    if not isinstance(pages, int) or pages < min_pages:
        out.append("quality:pages_below_%d:%s" % (min_pages, pages))
    lang = str(work.get("lang") or (std.get("default_lang") or {}).get("value") or DEFAULT_LANG).lower()
    if lang not in SUPPORTED_LANGS:
        out.append("quality:unsupported_lang:%s" % lang)
    if (std.get("audio_lang_1to1") or {}).get("required") and work.get("voice") is not None \
            and not voice_matches_lang(str(work.get("voice")), lang):
        out.append("quality:voice_lang_mismatch:%s!=%s" % (work.get("voice"), lang))
    for flag in ("cover_grade", "interior_grade", "design_review"):
        if work.get(flag) is not True:
            out.append("quality:%s_%s" % (flag, "failed" if flag in work else "unverified"))
    return out


def gpb_original_only_violations(work: dict) -> list[str]:
    """Google Play Books 전용 트랙(gpb_original_only) — 고서(퍼블릭 도메인) 0건 차단.

    GPB 파트너 계정은 비승인(suspended_appeal)·고서 정책 위반 상태라 고서 트랙에서는 완전히 뺀다.
    GPB 에 올릴 수 있는 것은 100% 자체 창작 실용 단행본(단권 · 100쪽+) 3트랙뿐이다.
    work 예: {"origin": "original", "public_domain": False, "self_authored": True,
              "track_id": "gpb-track-1", "pages": 120}
    """
    doc = load_gpb_track()
    tracks = {t.get("id") for t in doc.get("tracks") or []}
    min_pages = int(doc.get("min_pages") or MIN_PAGES)
    out: list[str] = []
    origin = str(work.get("origin") or "").lower()
    if doc.get("public_domain_allowed") is False and (
            work.get("public_domain") is True or origin in ("public_domain", "classics", "gutenberg", "translation")):
        out.append("gpb_public_domain_blocked")
    if doc.get("requires_original") and work.get("self_authored") is not True:
        out.append("gpb_not_self_authored")
    if work.get("track_id") not in tracks:
        out.append("gpb_track_not_allowed:%s" % work.get("track_id"))
    pages = work.get("pages")
    if not isinstance(pages, int) or pages < min_pages:
        out.append("gpb_pages_below_%d:%s" % (min_pages, pages))
    return out


def distribution_report(dist: dict) -> dict:
    """보고용 요약 — 언어별 판매처/상태/형식지원 표 + blocked_platforms."""
    out = {}
    for lang in SUPPORTED_LANGS:
        out[lang] = [{"channel": r.get("channel"), "name": channel_info(dist, r.get("channel")).get("name", r.get("channel")),
                      "status": r.get("status"), "currency": r.get("currency") or LANG_CURRENCY[lang],
                      "format_support": r.get("format_support") or channel_info(dist, r.get("channel")).get("format_support"),
                      "markets": r.get("markets") or [], "optional": bool(r.get("optional")),
                      "note": r.get("note") or channel_info(dist, r.get("channel")).get("note", "")}
                     for r in channels_for_lang(dist, lang)]
    out["blocked"] = [{"channel": cid, "name": c.get("name", cid), "status": c.get("status"),
                       "format_support": c.get("format_support"), "note": c.get("note", "")}
                      for cid, c in (dist.get("blocked_platforms") or {}).items()]
    return out
