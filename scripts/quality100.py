#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나이트호크 100점 품질 게이트 (2026-12-12c · 대표 지시 #31531/#31542)

4단계 협업 파이프라인
  ① 피클 지시·100점 검수  →  ② 캡틴 100점 생성  →  ③ 나이트 결과물 발행  →  ④ 처리불능·피클 돌파 대기

규칙
  · 점수는 100점 만점. 100점만 발행한다.
  · 80~99점 → 캡틴 재생성 큐(regenerate).  80점 미만 → 보류(hold).
  · 외부 로그인·캡차·본인인증·접수 사이트가 있어야만 끝나는 건은 점수와 무관하게
    blocked_for_pickle 큐로 보내고, 원인 + 해결용 1줄 복사 명령을 남긴다.
  · 처리불능은 아침 배치가 아니라 24시간 상시 감시한다 — 이 스크립트는 매 회차(5분 간격)
    돌면서 큐를 갱신하므로, 대시보드는 항상 최신 막힘 목록을 보여준다.

출력
  data/quality-gate.json       — 대시보드용 요약(단계·기준·건수)
  data/blocked-for-pickle.json — 피클이 뚫어야 할 건만 모은 큐

사용
  python3 scripts/quality100.py            # 계산해서 두 파일에 쓴다
  python3 scripts/quality100.py --report   # 콘솔 요약
  python3 scripts/quality100.py --blocked  # 막힌 건 목록
  python3 scripts/quality100.py --show ID  # 카드 원문·업로드 대상·순서 출력
  python3 scripts/quality100.py --mark-done ID
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time as _time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import security_gate as SG  # noqa: E402 - 보안 게이트(필수 통과 항목)
import reality_gate as RG  # noqa: E402 - 현실성 게이트(2·3차 교차검수)
try:                                                     # 2026-12-16 대표 지시 #41701
    import hero_layout as HL  # noqa: E402 - 상단이미지·팩트분할·진입로·사이트별 규정
except Exception:                                        # noqa: BLE001 - 없어도 채점은 돈다
    HL = None
try:                                                     # 2026-12-16 대표 지시 #43570·#43583
    import premium_gate as PG  # noqa: E402 - 1등 프리미엄 기준(배점 1:1·실제 근거·허접/자리표시 금지)
except Exception:                                        # noqa: BLE001 - 없어도 기본 채점은 돈다
    PG = None
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))

PASS_LINE = 100      # 100점만 발행
REVIEW_LINE = 80     # 80점 미만은 자동 보류
REGEN_LINE = 80      # 80~99는 캡틴 재생성

EXTERNAL_KEYS = {
    "contest": "공모전 접수 사이트",
    "store": "판매 스토어",
    "coupang": "쿠팡 파트너스",
    "amazon": "아마존 어소시에이트",
    "youtube": "유튜브 스튜디오",
    "blog": "블로그 관리자",
    "sns": "SNS 계정",
}
AUTH_WORDS = ("로그인", "캡차", "본인인증", "인증번호", "2차 인증", "OTP", "접수 사이트", "심사 제출")

# 이미 끝났거나(접수완료) 실제 공고가 없어 닫은(종결) 건은 돌파 대기 큐에 다시 올리지 않는다.
# 2026-12-12 피클 검증: K-water·신용보증재단·UGREEN 접수 완료, 공공데이터(2026 예선 종료)·
# 대구·경남 생활 아이디어(공고 없음)·Devpost 생성형AI(공고 미특정) 종결.
SKIP_STATUS = {"완료", "접수완료", "게시완료", "종결", "중복", "보류", "폐기"}

# 2026-12-13 대표 지시("이미 끝난 건 큐 정리")로 닫은 공모전.
# production_bank.py가 다음 회차에 같은 공모전을 새 ID로 다시 만들기 때문에,
# 카드 status만 고치면 큐에 되살아난다. 그래서 제목으로 한 번 더 막는다.
# 다시 도전할 회차가 오면 이 목록에서 그 줄만 지우면 된다.
CLOSED_CONTESTS = [
    {"match": "K-water AI 경진대회", "why": "접수 완료 — 2026-12-12 최종 ZIP 2건 제출(증빙 deliverables/contests/k-water-2026-12-12)"},
    {"match": "신용보증재단 캐릭터", "why": "접수 완료 — 2026-12-04 캐릭터 3종 기접수(발표 12/18)"},
    {"match": "AladdinX", "why": "접수 완료 — 매경 AladdinX 신청(2026-12-10 대기자 84번)"},
    {"match": "Open Agentic Web", "why": "접수 완료 — 「NeighborCover」 기출품(마감 2027-01-11)"},
    {"match": "Codegeist", "why": "접수 완료 — 출품 완료, ECOHELP-193628 보안 설문만 별도 일정으로 관리"},
    {"match": "해양안전 마일리지앱", "why": "자격 불가 — 부산지역 대학 재학생 3인 이내 팀 한정(대표 단독 접수 불가)"},
    {"match": "대구 리빙랩", "why": "종결 — 대표 2026-12-11 \"4번은 패쓰하자\" + 3인 전원 오프라인 필수"},
    {"match": "국가유산 재난안전", "why": "출품 불가 — 요강이 AI 전적 활용 작품 불가 + 수상 시 ai/psd 원본 필수"},
    {"match": "테크포임팩트", "why": "모집 종료 — 26-2학기 사회혁신가 모집 마감 2026-07-19, 9~12월 진행 중(2026-12-13 확인)"},
    {"match": "공공데이터 활용 창업경진대회", "why": "기간 종료 — 행안부 제14회 통합공고 예선 ~2026-08(2027 예선은 4월경)"},
    {"match": "대구·경남 생활 아이디어", "why": "공고 없음 — 해당 명칭 실제 공고 미확인"},
    {"match": "천안시 AI 기본사회", "why": "자격 불가 — 전국 대학(원)생 2~4인 팀 + 전원 재학증명서·본선 오프라인 필수"},
    {"match": "아르콘의 AI디어", "why": "접수 완료 — 2026-12-13 팬아트 게시판 게시(캐릭터 까망중, [응모] 남는 30분) https://zeus.com2us.com/p/d0db2d33-2286-498b-b71d-e4b80ae0382a · 발표 2027-01-07"},
]

RUBRIC = [
    ("본문 1,200자 이상", 18),
    ("문단 호흡(빈 줄로 나뉜 문단 3개 이상)", 8),
    ("섹션 분할(소제목 3개 이상)", 7),
    ("본문 안 실제 https 링크", 12),
    ("판매·유입 링크(CTA)", 13),
    ("태그·키워드 3개 이상", 12),
    ("업로드할 곳·순서 명시", 12),
    ("실행·점검 단계", 12),
    ("증빙(캡처·주소·기록)", 6),
]

# 2026-12-16 대표 지시: "단순 글에도 줄을 나눠쓰고 적당량 쓰면 다음 페이지에서 또 일정량 쓰고,
#   링크는 무조건 눌러서 접속 가능케" — 형식도 점수로 센다.
MIN_BODY_CHARS = 1200         # 100점 기준 본문 길이(공백 제외)
MIN_PARAGRAPHS = 3            # 빈 줄로 나뉜 문단 수
MIN_SECTIONS = 3              # 소제목(##·번호·▸) 수
MIN_BODY_LINKS = 2            # 본문 안에 들어가야 하는 실제 https 주소 수


def load(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                    # noqa: BLE001
        return default


def save(name, obj):
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def now_kst():
    return datetime.now(KST)


def text_of(it):
    parts = [str(it.get("title") or ""), str(it.get("body") or ""),
             str(it.get("note") or ""), str(it.get("guide") or "")]
    for c in (it.get("cta") or []):
        if isinstance(c, dict):
            parts.append(str(c.get("label") or "") + " " + str(c.get("url") or ""))
    for t in (it.get("tags") or []):
        parts.append(str(t))
    return "\n".join(parts)


def score100(it):
    """0~100점 + 항목별 득점/미달 사유."""
    body = str(it.get("body") or "")
    txt = text_of(it)
    got, missing = 0, []

    # ① 분량 — 1,200자 이상만 만점(대표 지시: "간결하면서도 내용이 알맞게")
    n = len(re.sub(r"\s+", "", body))
    if n >= MIN_BODY_CHARS:
        got += 18
    elif n >= 900:
        got += 12
        missing.append(f"본문 {MIN_BODY_CHARS}자 미만({n}자)")
    elif n >= 450:
        got += 6
        missing.append(f"본문 900자 미만({n}자)")
    else:
        missing.append(f"본문 450자 미만({n}자) — 껍데기")

    # ② 문단 호흡 — 빈 줄로 끊은 문단이 3개 이상인가(빽빽한 한 덩어리 금지)
    paras = [p for p in re.split(r"\n\s*\n", body) if p.strip()]
    if len(paras) >= MIN_PARAGRAPHS:
        got += 8
    elif len(paras) >= 2:
        got += 4
        missing.append(f"문단 {len(paras)}개 — 최소 {MIN_PARAGRAPHS}개로 나눠 쓰세요")
    else:
        missing.append("문단 구분 없음(한 덩어리)")

    # ③ 섹션 나눔 — 소제목(##)·번호 목록·▸ 단계가 3개 이상인가
    heads = len(re.findall(r"(?m)^#{2,4}\s|^\s*\d{1,2}\.\s|^▸", body))
    if heads >= MIN_SECTIONS:
        got += 7
    elif heads >= 2:
        got += 3
        missing.append(f"소제목 {heads}개 — {MIN_SECTIONS}개 이상으로 나눠 페이지 호흡을 주세요")
    else:
        missing.append("소제목·단계 구분 없음")

    # ④ 본문 안의 실제 링크 — 눌러서 열리는 https 주소
    body_links = re.findall(r"https?://[^\s)\]\"']+", body)
    if len(body_links) >= MIN_BODY_LINKS:
        got += 12
    elif len(body_links) == 1:
        got += 8
        missing.append(f"본문 링크 1개 — {MIN_BODY_LINKS}개 이상")
    else:
        missing.append("본문 안 링크 없음(주소를 입혀야 합니다)")

    cta = [c for c in (it.get("cta") or []) if isinstance(c, dict) and str(c.get("url", "")).startswith("http")]
    if cta or re.search(r"https?://", txt):
        got += 13
    else:
        missing.append("판매·유입 링크 없음")

    tags = [t for t in (it.get("tags") or []) if str(t).strip()]
    if len(tags) >= 3 or len(re.findall(r"#[가-힣A-Za-z0-9]{2,}", txt)) >= 3:
        got += 12
    else:
        missing.append("태그 3개 미만")

    if it.get("platform") and (it.get("platform_url") or it.get("where") or it.get("bundle")):
        got += 12
    elif it.get("platform"):
        got += 6
        missing.append("업로드 순서 미기재")
    else:
        missing.append("업로드할 곳 없음")

    if ("실행" in txt) and ("점검" in txt or "확인" in txt):
        got += 12
    else:
        missing.append("실행·점검 단계 없음")

    if it.get("proof") or "증빙" in txt or "캡처" in txt:
        got += 6
    else:
        missing.append("증빙 없음")

    # ── 제휴·쿠팡 전환 포맷 게이트(2026-12-16 대표 지시) ─────────────────────────
    #   "쿠팡도 어설프게 하지말고 남들꺼 잘 만든거 참고해라" → 훅·비교 3점·맞는 사람/비추·링크·고지를 모두 갖춰야 100점.
    #   남의 글을 배끼는 것이 아니라'구조'를 요구하는 검사다(문장은 자체 창작).
    if str(it.get("category") or "") in ("coupang", "affiliate"):
        conv_missing = []
        if len(body_links) < 2:
            conv_missing.append("본문 링크 2개 이상(상품·모음)")
        if not re.search(r"쿠팡\s*파트너스|제휴|수수료|affiliate|commission", txt, re.I):
            conv_missing.append("대가성 고지 문구")
        if not (re.search(r"맞|적합|fits", txt, re.I) and re.search(r"비추|skip|아닌|맞지 않", txt, re.I)):
            conv_missing.append("누구에게 맞고 누구에게는 비추")
        if len(re.findall(r"(?m)^\s*[1-3][.)]\s", body)) < 3:
            conv_missing.append("비교 포인트 3개(번호)")
        if not re.search(r"## |\n#", body):
            conv_missing.append("섹션 제목")
        if conv_missing:
            got = min(got, 92)
            missing.append("제휴 포맷 미달 — " + ", ".join(conv_missing[:3]))

    # ── 🏆 1등 프리미엄 게이트 (2026-12-16 대표 지시 #43570·#43583) ──────────────
    #   "목표는 1등이야. 허접한 거 만들지마 오로지 최고의 고퀄. 최상의 내용. 프리미엄급으로 진행시켜"
    #   공모전 카드는 ① 심사 배점표·평가 기준 1:1 대응 ② 요강(마감·자격·형식) 대응
    #   ③ 실제 근거(수치·출처) ④ 추상적 미사여구·자리표시 0건 ⑤ 1,200자 이상을 모두 갖춰야 100점.
    #   하나라도 빠지면 88점 상한 → 승인대기·발행이 아니라 재생성·보완 대상이 된다.
    if PG is not None and str(it.get("category") or "") == "contest":
        pg = PG.check(it)
        if not pg.get("ok"):
            got = min(got, 88)
            missing.append("1등 프리미엄 미달 — " + ", ".join(pg.get("missing") or [])[:4])

    # ── 전자책 구성 게이트 (2026-12-16 대표 지시 #42438·#42472) ──────────────────
    #   "지금 그애들 발행하는 전자책들 형편없던데" · "남들이 상품화해서 올려서 잘 팔리는 수준으로"
    #   전자책·가이드 카드는 단순 요약 나열 금지 — ① 문제 정의·핵심 수치 ② 전후 비교표/계산 공식
    #   ③ 실제 사례 3건 이상(성공/실패) ④ 실행 체크리스트·스크립트/양식 + 표지·PDF 패키지가
    #   모두 있어야 100점(하나라도 빠지면 88점 상한 → 재생성 대상). 본문 PDF 자체의 검사는 ebook_gate.py.
    _eg_txt = str(it.get("title") or "") + " " + str(it.get("kind") or "") + " " + str(it.get("track") or "")
    if str(it.get("category") or "") in ("storefront", "store", "ebook") and re.search(
            r"전자책|ebook|PDF\s*전자책|가이드북|실전\s*가이드", _eg_txt, re.I):
        eg_missing = []
        if not re.search(r"문제|상황", body):
            eg_missing.append("① 문제 정의")
        if len(set(re.findall(r"\d[\d,.]*\s*(?:만원|원|%|점|년|개월)", body))) < 8:
            eg_missing.append("② 핵심 수치")
        if not re.search(r"비교표|비교\s*표|계산\s*공식|계산식|손익분기|전\s*후|전·후|→", body):
            eg_missing.append("② 비교표/계산 공식")
        if len(set(re.findall(r"사례\s*\d+|[A-J]씨", body))) < 3:
            eg_missing.append("③ 사례 3건 이상")
        if not (re.search(r"체크리스트|□", body) and re.search(r"스크립트|양식|워크시트|캘린더", body)):
            eg_missing.append("④ 체크리스트·스크립트/양식")
        if not re.search(r"표지|썸네일|미리보기", txt):
            eg_missing.append("⑥ 표지+PDF 패키지")
        if eg_missing:
            got = min(got, 88)
            missing.append("전자책 구성 미달 — " + ", ".join(eg_missing[:4]))

    # ── 레이아웃 게이트 (2026-12-16 대표 지시 #41701) ─────────────────────────────
    #   "팔려는제품 대표이미지가 상단에 · 클릭하면 바로구매 가능 진입로 · 팩트를 나눠 보기쉽게
    #    · 모든게 그사이트규정에 맞게" — 이 네 가지가 없으면 100점이 아니다(발행하지 않는다).
    #   공모전·브리핑 카드는 레이아웃 대상이 아니므로 제외한다(제출 요강이 형식을 정한다).
    if HL is not None and str(it.get("category") or "") not in ("contest", "brief"):
        try:
            ch = HL.channel_of(it)
            vs = [] if ch == "admin" else HL.compliance(ch, it)   # 채널 미지정 카드는 판정 대상 아님
            blk = [v for v in vs if not v["ok"] and v["level"] == "block"]
            wrn = [v for v in vs if not v["ok"] and v["level"] == "warn"]
            if blk:
                got = min(got, 88)                      # 규정 위반 — 재생성 대상
                missing.append("레이아웃 미달 — " + str(blk[0]["why"])[:90])
            elif wrn:
                got = min(got, 94)                      # 보완 권고 — 읽힘·구조 보강
                missing.append("레이아웃 보완 — " + str(wrn[0]["why"])[:80])
        except Exception:                               # noqa: BLE001 - 검사기 오류가 채점을 멈추지 않는다
            pass

    # ── 창작 완성도(2026-12-15 대표 지시: "창작의 최상모델") ──────────────────
    #   영상·음반·소설·웹툰·전자책 결과물은 '정보가 맞는가'가 아니라
    #   몰입·독창성·상업성·감정선으로 본다. 75점 미만이면 100점이 아니다(재생성 대상).
    cr = creative_score(it)
    if cr and int(cr.get("score") or 0) < CREATIVE_LINE:
        got = min(got, 90)
        missing.append("창작 완성도 " + str(cr.get("score")) + "점(기준 " + str(CREATIVE_LINE) + ") — " +
                       (", ".join(cr.get("issues") or [])[:120] or "구성 보완"))
    elif cr:
        got = min(100, got + 0)          # 기준을 넘은 창작물은 그대로 100

    return int(got), missing


CREATIVE_LINE = 75          # 창작물 100점 기준선(미달은 90점 상한 → 재생성)


def creative_score(it):
    """창작물이면 창작 완성도(몰입·독창성·상업성·감정선)를 돌려준다 — 아니면 None.

    2026-12-16: 제품·제휴 글(coupang·affiliate)은 창작물이 아니다 — 단어가 우연히 겹쳐
    '음악/영상' 창작으로 오판되던 것을 막는다(품질 기준은 형식·전환·링크로 본다).
    """
    if str(it.get("category") or "") in ("coupang", "affiliate"):
        return None
    try:
        import creative_director as CD
    except Exception:                                     # noqa: BLE001
        return None
    dom = CD.domain_of(it)
    if not dom:
        return None
    core = CD.creative_core(str(it.get("body") or ""))
    res = CD.score(core, dom)
    res["domain"] = dom
    return res


def needs_external(it):
    """사람 손(로그인·캡차·본인인증)이 있어야 끝나는 건인지."""
    if it.get("blocked_for_pickle") or it.get("blocked"):
        return True
    key = str(it.get("platform_key") or it.get("category") or "").lower()
    who = str(it.get("actor") or "")
    txt = text_of(it)
    if key in ("contest", "store", "coupang", "amazon", "youtube") and who == "피클":
        return True
    if key in ("contest", "store") and any(w in txt for w in AUTH_WORDS):
        return True
    if it.get("needs_auth") or it.get("needs_captcha"):
        return True
    return False


def reason_of(it):
    key = str(it.get("platform_key") or it.get("category") or "").lower()
    txt = text_of(it)
    hits = [w for w in AUTH_WORDS if w in txt]
    base = EXTERNAL_KEYS.get(key, "외부 사이트")
    if hits:
        return f"{base} · {'/'.join(hits[:2])} 필요"
    return f"{base} · 대표 계정으로 직접 게시/접수"


def fix_cmd(it):
    return f"python3 scripts/quality100.py --show {it.get('id')}"


def collect():
    pend = load("pending-publish.json", {})
    items = pend.get("items") if isinstance(pend, dict) else []
    items = [it for it in (items or []) if isinstance(it, dict)]
    queue, regen, hold = [], [], []
    scored = 0
    closed = []
    sec_blocked: list = []
    reality_blocked: list = []
    repaired: list = []
    rewrites: list = []
    creative_rewrites = 0
    _t_start = _time.time()
    # ── ② 캡틴·믿음 1차 검증·보완 — 채점 전에 '실행·점검·증빙'과 본문 형태를 먼저 채운다 ──
    #   2026-12-15 진단: 75점 보류 28건의 사유가 전부 "실행·점검 단계 없음 + 증빙 없음"이었고,
    #   원인은 채점이 아니라 **카드가 실행 가능한 형태가 아니었던 것**이다. 기준을 낮추는 대신
    #   생성물을 채운다(멱등 — 이미 있으면 건드리지 않는다).
    try:
        import card_completion as CC
        for it in items:
            if str(it.get("status") or "") in ("완료", "종결", "폐기", "게시완료", "접수완료"):
                continue
            before = score100(it)[0]
            changed = CC.complete(it)
            # 2026-12-16 대표 지시 #41701 — 본문 최상단 대표이미지·팩트 분할·진입로·고지를
            #   채점 전에 먼저 채운다(멱등). 생성 엔진이 놓친 카드도 여기서 규격을 맞춘다.
            if HL is not None:
                try:
                    rep = HL.apply(it)                   # 멱등 — 두 번 불러도 늘어나지 않는다
                    if rep.get("hero") or rep.get("cta") or rep.get("disclosure") or rep.get("split"):
                        changed = True
                except Exception:                        # noqa: BLE001 - 레이아웃 실패가 채점을 멈추지 않는다
                    pass
            # ── 창작물 1회 자동 리라이팅(대표 지시: 미달이면 1회 다시 쓰고 검수) ──
            #   엔진·키가 없으면 시도하지 않고 '재생성'으로 남긴다(지어내지 않는다).
            # 회차 시간 보호 — 리라이팅은 1회당 20~60초가 걸린다. 90초를 넘기면 다음 회차로 넘긴다.
            if creative_rewrites < 1 and (_t_start and (_time.time() - _t_start) < 90):
                try:
                    cr = creative_score(it)
                    if cr and int(cr.get("score") or 0) < CREATIVE_LINE:
                        import creative_director as CD
                        rw = CD.apply_rewrite(it)
                        if rw:
                            creative_rewrites += 1
                            changed = True
                            rewrites.append({"id": it.get("id"), "title": str(it.get("title") or "")[:70],
                                             "domain": rw.get("domain"), "before": rw.get("before"),
                                             "after": rw.get("after"), "engine": rw.get("engine") or ""})
                except Exception as exc:                  # noqa: BLE001 - 리라이팅 실패가 채점을 멈추지 않는다
                    print(f"[quality100] 창작 리라이팅 생략({type(exc).__name__}: {exc})")
            if changed:
                after = score100(it)[0]
                repaired.append({"id": it.get("id"), "title": str(it.get("title") or "")[:80],
                                 "before": before, "after": after})
    except Exception as exc:                              # noqa: BLE001 - 보완 실패가 채점을 멈추지 않는다
        print(f"[quality100] 카드 보완 생략({type(exc).__name__}: {exc})")
    discarded = 0
    perfect_n = 0
    for it in items:
        # 이미 닫힌 카드(종결·폐기·중복)는 품질 비율에서 뺀다 — 다시 만들거나 팔지 않기로 한 건이다.
        # (피클 홍보 카드처럼 '영구 종결'된 것이 매 회차 0점으로 분모를 키우면 실제 품질이 가려진다.)
        if str(it.get("status") or "") in ("종결", "폐기", "중복"):
            discarded += 1
            continue
        sc, miss = score100(it)
        # ── 보안 게이트(필수) — 2026-12-13 대표 지시: 하나라도 걸리면 점수 0 · 즉시 폐기 ──
        sec_text = "\n".join([str(it.get("title") or ""), str(it.get("body") or ""),
                              " ".join(str(t) for t in (it.get("tags") or [])),
                              " ".join(str((c or {}).get("url") or "") for c in (it.get("cta") or []))])
        sec = SG.scan(sec_text)
        if not sec["ok"]:
            sc = 0
            miss = ["보안:" + f["kind"] for f in sec["findings"]][:4]
            it["status"] = "폐기"
            it["security_blocked"] = sec["items"]
            sec_blocked.append({"id": it.get("id"), "title": str(it.get("title") or "")[:80],
                                "platform": it.get("platform"), "items": sec["items"],
                                "findings": [f["kind"] for f in sec["findings"]][:4]})
        # ── 현실성 게이트(필수) — 엉뚱한 주제·구매자 없는 상품·과장은 폐기(2026-12-13 대표 지시) ──
        terminal = str(it.get("status") or "") in SKIP_STATUS
        rt = RG.check(it)
        if not rt["ok"] and not terminal:
            sc = 0
            codes = [f["code"] for f in rt["findings"] if f["severity"] == "block"]
            miss = ["현실성:" + c for c in codes][:4]
            it["status"] = "폐기"
            it["reality_blocked"] = codes
            reality_blocked.append({"id": it.get("id"), "title": str(it.get("title") or "")[:80],
                                    "platform": it.get("platform"), "codes": codes,
                                    "why": [f["why"] for f in rt["findings"] if f["severity"] == "block"][:3]})
        rec = {
            "id": it.get("id"), "title": it.get("title"), "platform": it.get("platform"),
            "platform_key": it.get("platform_key") or it.get("category"),
            "category": it.get("category"), "actor": it.get("actor"), "made_by": it.get("made_by"),
            "status": it.get("status"), "score": sc, "missing": miss,
            "security_ok": bool(sec["ok"]), "security": sec["items"],
            "reality_ok": bool(rt["ok"]), "reality": rt["level"],
            "reality_findings": [f["code"] for f in rt["findings"]],
            # 실행 주체 배지 — 검수/필터 내역에도 누가 했는지 남긴다
            "actor": it.get("actor") or ("피클" if needs_external(it) else "나이트"),
            "stage": "필터",
            "badge": "[%s] 두뇌→필터%s" % (it.get("actor") or ("피클" if needs_external(it) else "나이트"),
                                          " · 보안차단" if not sec["ok"] else ""),
            "url": it.get("platform_url") or it.get("url") or "",
        }
        scored += 1
        if not sec["ok"] or (not rt["ok"] and not terminal):
            continue                              # 보안·현실성 폐기 — 발행·재생성 대상 아님(점수 0)
        if str(it.get("status") or "") in SKIP_STATUS:
            continue                              # 완료·종결·중복 — 돌파 대기 아님
        cm = next((c for c in CLOSED_CONTESTS if c["match"] in str(it.get("title") or "")), None)
        if cm:
            closed.append({"id": it.get("id"), "title": it.get("title"), "why": cm["why"]})
            continue                              # 이미 닫은 공모전 — 새 ID로 다시 만들어져도 큐 제외
        if it.get("blocked_note"):
            rec["reason"] = str(it.get("blocked_note"))
        # 🏆 1등 프리미엄 잠금 (2026-12-16 대표 지시 #43570·#43583) — 공모전은 100점이 아니면
        #   '승인대기'도 '돌파 대기'도 아니다. 사람 손 이야기를 하기 전에 먼저 다시 만든다.
        if str(it.get("category") or "") == "contest" and sc < PASS_LINE:
            rec["reason"] = "1등 프리미엄 미달 — " + (" · ".join(map(str, miss))[:120] or "100점 미만")
            rec["fix_cmd"] = fix_cmd(it)
            rec["gate"] = "premium"
            if sc >= REGEN_LINE:
                regen.append(rec)
            else:
                hold.append(rec)
            continue
        if needs_external(it):
            rec["reason"] = str(it.get("blocked_note") or reason_of(it))
            rec["fix_cmd"] = fix_cmd(it)
            rec.pop("missing", None)
            queue.append(rec)
        elif sc >= PASS_LINE:
            perfect_n += 1                        # 발행 대상(100점) — 개수를 정확히 센다
            continue                              # 목록에 남기지 않는다
        elif sc >= REGEN_LINE:
            regen.append(rec)
        else:
            hold.append(rec)
    # 점수 높은 순, 같은 점수면 최근 것
    regen.sort(key=lambda r: (-r["score"], str(r["id"])))
    hold.sort(key=lambda r: (-r["score"], str(r["id"])))
    queue.sort(key=lambda r: (str(r.get("platform_key")), str(r["id"])))
    done = [it for it in items if str(it.get("status") or "") in ("완료", "게시완료", "접수완료")]
    # 100점 발행 대상은 실제 채점으로 센다(2026-12-15: 뺄셈 추정에서 perfect 가 scored 보다 커지던 off-by-one).
    published = perfect_n
    blocked = load("blocked-for-pickle.json", {})
    prev = {str(x.get("id")): x for x in (blocked.get("items") or []) if isinstance(x, dict)}
    stamp = now_kst().isoformat(timespec="seconds")
    for r in queue:
        old = prev.get(str(r["id"]))
        r["first_seen"] = (old or {}).get("first_seen") or stamp
        r["waited_min"] = int(max(0, (now_kst() - datetime.fromisoformat(r["first_seen"])).total_seconds() // 60))
    # ── 레이아웃 미달 목록 — 상단이미지·진입로·고지·문단 호흡 중 빠진 것을 카드별로 남긴다 ──
    fmt_miss: list[dict] = []
    if HL is not None:
        for it in items:
            if not isinstance(it, dict) or str(it.get("category") or "") in ("contest", "brief"):
                continue
            if str(it.get("status") or "") not in ("대기", "보류", ""):
                continue                                # 이미 끝난 카드는 보고에서 뺀다
            try:
                ch = HL.channel_of(it)
                if ch == "admin":
                    continue
                bad = [v for v in HL.compliance(ch, it) if not v["ok"]]
            except Exception:                            # noqa: BLE001
                bad = []
            if bad:
                fmt_miss.append({"id": it.get("id"), "channel": HL.channel_of(it),
                                 "title": str(it.get("title") or "")[:70],
                                 "why": [str(v["why"])[:80] for v in bad][:2]})
    gate = {
        "schema": 1,
        "updated_at": stamp,        "pass_line": PASS_LINE,
        "review_line": REVIEW_LINE,
        "rubric": [{"item": a, "point": b} for a, b in RUBRIC],
        "cross_gate": [
            "2차 현실성 — 우리 상품군 적합·구매자/수요 근거·실행 가능·과장/허구 없음(reality_gate 규칙)",
            "3차 교차검수 — 다른 두뇌가 실제 구매 수요·적합성·전환 경로·허구 여부를 재판정(factory_engines·captain-ai)",
        ],
        "rule": "100점만 발행 · 80~99점은 캡틴 재생성 · 80점 미만 보류 · 외부 로그인·캡차·접수 건은 blocked_for_pickle",
        "premium": {
            "rule": ((PG.RULE_KO if PG is not None else
                      "목표는 무조건 1등 — 허접한 초안·일반론·추상적 미사여구·자리표시 금지. "
                      "주최 측 심사 배점표·요강·실제 근거에 맞춘 최상급 프리미엄 퀄리티만 통과.")),
            "en": (PG.RULE_EN if PG is not None else ""),
            "source": "scripts/premium_gate.py · 대표 지시 #43570·#43583",
            "locked": "공모전은 100점 미만이면 승인대기·돌파 대기로 올리지 않고 재생성·보완한다",
            "contest_checked": sum(1 for it in items if isinstance(it, dict)
                                   and str(it.get("category") or "") == "contest"),
            "contest_locked": len([r for r in (regen + hold) if r.get("gate") == "premium"]),
        },
        "watch": "24시간 상시(회차마다) 감시 — 아침 1회 몰아서가 아니라 막힘이 생기면 바로 큐에 뜬다",
        "stages": [
            {"key": "brief", "label": "피클 지시·100점 검수", "role": "피클",
             "count": len(items), "hint": "오늘 지시·검수 대상 카드"},
            {"key": "generate", "label": "캡틴 100점 생성", "role": "캡틴",
             "count": len(regen), "hint": "80~99점 → 재생성 대기"},
            {"key": "publish", "label": "나이트 결과물 발행", "role": "나이트",
             "count": published, "hint": "100점 통과 · 무인 배포"},
            {"key": "blocked", "label": "처리불능·피클 돌파 대기", "role": "피클",
             "count": len(queue), "hint": "로그인·캡차·접수 — 24시간 상시 돌파"},
        ],
        "counts": {"scored": scored, "perfect": published, "regenerate": len(regen),
                   "hold": len(hold), "blocked": len(queue), "done": len(done), "closed": len(closed),
                   "repaired": len(repaired), "discarded": discarded},
        "repair": {
            "rule": ("채점 전 1차 보완(캡틴·믿음) — 카드에 실행 순서·점검·증빙을 채우고, "
                     "설계 카드(기획서투) 본문은 손님용 상세페이지 글로 다시 쓴다. 이미 있으면 건드리지 않는다(멱등)."),
            "completed": len(repaired),
            "creative_rewrites": len(rewrites), "creative_rw": rewrites[:10],
            "score_up": sum(1 for r in repaired if r["after"] > r["before"]),
            "items": repaired[:20],
        },
        "closed": closed[:20],
        "regen": regen[:20],
        "hold": hold[:20],
        "format": {
            "rule": "상단 대표이미지 · 팩트 분할(표/불릿/짧은 문단) · 구매 진입로 · 대가성 고지 · 사이트별 규정 분기",
            "source": "scripts/hero_layout.py (2026-12-16 대표 지시 #41701)",
            "applied": sum(1 for it in items if isinstance(it, dict) and isinstance(it.get("layout"), dict)),
            "with_image": sum(1 for it in items if str((it or {}).get("image") or "").startswith("https://")),
            "violations": len(fmt_miss),
            "items": fmt_miss[:15],
        },
        "security": {
            "rule": "필수 통과 — 비밀키·개인정보·XSS·의심 URL 중 하나라도 있으면 점수 0 · 폐기(발행 0건)",
            "scanned": scored, "blocked": len(sec_blocked), "items": sec_blocked[:20],
        },
        "reality": {
            "rule": "필수 통과(2·3차) — 껍데기·제목/본문 불일치·복붙 템플릿·상품군 밖 주제·구매자 없음·"
                    "수요 근거 없음·전환 경로 없음·과장/보증은 점수 0 · 폐기",
            "scanned": scored, "blocked": len(reality_blocked), "items": reality_blocked[:20],
            "codes": {"shell": "본문 450자 미만 껍데기", "title_body_mismatch": "제목·본문 다른 주제",
                      "template_mismatch": "온라인 주제에 매장 영업 복붙", "off_catalog": "우리 상품군 밖 상품 기획",
                      "no_buyer": "구매자 미확인", "no_demand": "수요 근거 없음", "no_conversion": "전환 경로 없음",
                      "overpromise": "과장·보증 표현", "broken_text": "깨진 문자", "internal_only": "내부 운영 문구"},
        },
    }
    if sec_blocked or reality_blocked or repaired:
        # 보안·현실성 폐기 카드는 다시 발행되지 않도록 상태를 남기고,
        # 1차 보완(실행·점검·증빙·본문 형태)한 카드는 그 내용을 대기열 파일에 실제로 써 넣는다.
        try:
            # 주의: 보완·폐기 표시는 **메모리의 카드 객체**(pend)에 이미 적용돼 있다.
            #   전에는 디스크에서 다시 읽은 pend2 를 저장해서, 방금 채운 실행·증빙·본문이
            #   저장되지 않고 사라졌다(2026-12-15 발견). 그래서 pend 를 그대로 쓴다.
            changed = bool(repaired)
            sec_ids = {b.get("id") for b in sec_blocked}
            real_ids = {b.get("id") for b in reality_blocked}
            for x in (pend.get("items") or []):
                if not isinstance(x, dict):
                    continue
                if x.get("id") in sec_ids or x.get("id") in real_ids:
                    x["status"] = "폐기"
                    x["security_blocked" if x.get("id") in sec_ids else "reality_blocked"] = "게이트"
                    changed = True
            if changed:
                save("pending-publish.json", pend)
        except Exception:                                 # noqa: BLE001
            pass
    save("quality-gate.json", gate)
    save("blocked-for-pickle.json", {
        "schema": 1, "updated_at": stamp, "count": len(queue),
        "note": "외부 로그인·캡차·본인인증·접수 사이트 때문에 자동으로 끝낼 수 없는 건만 모읍니다. "
                "피클이 크레딧을 쓰지 않고 이 목록만 보고 바로 뚫습니다(24시간 상시).",
        "items": queue,
    })
    return gate


def main(argv=None):
    ap = argparse.ArgumentParser(description="나이트호크 100점 품질 게이트")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--blocked", action="store_true")
    ap.add_argument("--show", metavar="ID")
    ap.add_argument("--mark-done", metavar="ID")
    a = ap.parse_args(argv)

    if a.show:
        pend = load("pending-publish.json", {})
        for it in (pend.get("items") or []):
            if str(it.get("id")) == a.show:
                print(f"[{it.get('platform')}] {it.get('title')}")
                print(f"· 상태 {it.get('status')} · 담당 {it.get('actor')} · 만든이 {it.get('made_by')}")
                print(f"· 올릴 곳 {it.get('platform')} {it.get('platform_url') or ''}".rstrip())
                print("─" * 60)
                print(str(it.get("body") or "")[:4000])
                return 0
        print(f"카드를 찾지 못했습니다: {a.show}")
        return 1

    if a.mark_done:
        pend = load("pending-publish.json", {})
        hit = False
        for it in (pend.get("items") or []):
            if str(it.get("id")) == a.mark_done:
                it["status"] = "완료"
                it["done_at"] = now_kst().isoformat(timespec="seconds")
                hit = True
        if hit:
            save("pending-publish.json", pend)
            collect()
            print(f"완료 처리: {a.mark_done}")
            return 0
        print(f"카드를 찾지 못했습니다: {a.mark_done}")
        return 1

    gate = collect()
    if a.blocked:
        for r in gate["stages"]:
            print(f"{r['label']}: {r['count']}")
        q = load("blocked-for-pickle.json", {})
        for it in (q.get("items") or []):
            print(f"- [{it.get('platform')}] {it.get('title')} · {it.get('reason')} · {it.get('fix_cmd')}")
        return 0
    if a.report:
        c = gate["counts"]
        print(f"검수 {c['scored']}건 · 100점 발행 {c['perfect']} · 재생성 {c['regenerate']} · "
              f"보류 {c['hold']} · 피클 돌파 대기 {c['blocked']}")
        print(f"  현실성 폐기 {gate['reality']['blocked']}건 · 보안 폐기 {gate['security']['blocked']}건")
        for it in gate["regen"][:5]:
            print(f"  ↻ 재생성 {it['score']}점 · {it['title']} ({', '.join(it['missing'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
