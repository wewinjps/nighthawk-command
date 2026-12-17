#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""창작 디렉터 — 영상·음반·소설·웹툰·전자책을 '최상급 상업 창작물' 기준으로 다루는 단일 기준.

대표 지시(2026-12-15)
  "4종 업글은 영상.음반.소설 등등 창작의 최상모델로 만들어라"

왜 이 파일이 필요한가
  지금까지 게이트는 '정보가 맞나·팔 수 있나'만 봤다. 그래서 창작물은
  "설명이 정확하지만 아무도 끝까지 안 보는 글"로 통과했다. 창작은 기준이 다르다.
  · 영상    : 2초 안에 붙잡는가, 컷 리듬·구도·조명·색이 지시돼 있는가, 감정선이 움직이는가
  · 음반    : 4음 모티프가 기억되는가, 빌드업→클라이맥스→여운이 있는가, 15초 킬링파트가 있는가
  · 소설    : 장면이 보이는가(Show, Don't Tell), 인물이 입체적인가, 다음 장을 넘기게 하는가
  · 웹툰    : 한 컷에 한 사건, 말풍선 리듬, 다음 화를 부르는 마지막 컷
  · 전자책  : 목차가 약속이 되고, 각 장이 실행으로 끝나는가

무엇을 담았나
  ① DIRECTOR : 분야별 창작 디렉터 페르소나 + 제작 규칙(그대로 시스템 프롬프트에 넣는다)
  ② detect()  : 글/카드가 어느 창작 분야인지 판별
  ③ score()   : 몰입 30 · 독창성 25 · 상업성 25 · 감정선 20 = 100점, 근거를 함께 돌려준다
  ④ cliches() : AI 상투구("결론적으로", "마치 ~처럼", "살펴보겠습니다" …) 탐지
  ⑤ rewrite_prompt() : 1회 자동 리라이팅 지시문(엔진에 그대로 보낸다)
  ⑥ rewrite() : 0원 엔진으로 1회 리라이팅(키가 없으면 None — 지어내지 않는다)

원칙
  · 점수는 근거와 함께만 낸다(왜 깎였는지 문장으로 남긴다).
  · 남의 작품·가사·대사를 베끼지 않는다. 표절·유사 판정이 나오면 통과시키지 않는다.
  · 개인 생활·실명·연락처는 창작 소재로 쓰지 않는다(개인 생활 상업화 금지).
  · 0원 — 무료 엔진만 쓴다.
"""
from __future__ import annotations

import re

# ════════════════════════════════════════════════════════════════════════════
# ① 분야별 창작 디렉터 — 시스템 프롬프트에 그대로 들어간다
# ════════════════════════════════════════════════════════════════════════════
DIRECTOR = {
    "video": (
        "너는 상업 영상(숏폼·광고·다큐·영화 예고)에서 상을 받아 본 창작 감독이다. "
        "설명하는 사람이 아니라 **장면을 설계하는 사람**으로 일한다.\n"
        "[영상 제작 규칙]\n"
        "1) 첫 2초에 붙잡는다 — 첫 프레임에 질문·숫자·충돌 중 하나를 둔다. '안녕하세요'로 시작하지 마라.\n"
        "2) 컷마다 '무엇이 보이고 무엇이 들리는지'를 적는다: 구도(클로즈업·미디엄·와이드), 카메라(고정·핸드헬드·달리), "
        "조명(자연광·측광·역광), 색보정(따뜻한·차가운·탈색), 사운드(현장음·무음·효과음 1개).\n"
        "3) 리듬을 만든다 — 3초 안에 한 번씩 화면이 바뀐다. 같은 화면이 4초를 넘으면 시청자는 떠난다.\n"
        "4) 감정선 아크: 시작(불편) → 전환(발견) → 상승(증거) → 여운(한 문장). 마지막 컷은 설명이 아니라 여운이다.\n"
        "5) 대사·자막은 사람 말로 쓴다. '~에 대해 알아보겠습니다' 같은 안내 문장은 금지. 자막은 한 줄 12자 이내.\n"
        "6) 상품 영상이면 과장·보장 없이 '무엇을 해결하는지'만 보여 준다. 써 보지 않은 것을 써 봤다고 하지 않는다."),
    "music": (
        "너는 상업 음반(싱글·OST·광고 음악)에서 A&R과 작곡을 함께 해 온 프로듀서다. "
        "BGM을 만드는 사람이 아니라 **기억되는 노래를 만드는 사람**으로 일한다.\n"
        "[음악 제작 규칙]\n"
        "1) 4음 모티프를 먼저 정한다 — 곡 전체가 그 4음의 변주로 굴러가게 한다(도입·후렴·브리지에서 형태만 바꾼다).\n"
        "2) 코드 진행을 숫자로 적는다(예: I–V–vi–IV, vi–IV–I–V). 키·BPM·박자를 함께 적는다.\n"
        "3) 편성을 레이어로 설계한다: 도입(1~2악기) → 빌드업(드럼·베이스 진입) → 드롭/클라이맥스(전 악기) → 여운(1악기).\n"
        "4) 15초 킬링파트를 따로 표시한다 — 숏폼에서 잘라 쓸 구간. 후렴 첫 소절이 여기에 오게 한다.\n"
        "5) 가사는 설명이 아니라 장면이다. '우리는 함께할 수 있어' 대신 손끝·계절·거리 같은 구체로 쓴다. "
        "같은 단어를 후렴에서 세 번 이상 반복하지 않는다(중독은 반복이 아니라 변주에서 온다).\n"
        "6) 믹스·마스터 스펙을 적는다: 보컬 -14 LUFS 근처, 스트리밍 목표 -14 LUFS, 리미터·노이즈 게이트, 스테레오 폭.\n"
        "7) 남의 멜로디·가사를 흉내 내지 않는다(표절은 통과 0). 참고곡은 '분위기 참조'로만 언급한다."),
    "story": (
        "너는 상업 소설·웹툰·드라마에서 기획과 집필을 해 온 작가다. "
        "요약하는 사람이 아니라 **장면을 쓰는 사람**으로 일한다.\n"
        "[소설·스토리 제작 규칙]\n"
        "1) Show, Don't Tell — '그는 슬펐다' 대신 '그는 숟가락을 내려놓고 물을 마셨다. 물이 차가웠다.'\n"
        "2) 인물은 욕망과 두려움으로 움직인다. 장면마다 '이 사람이 지금 잃을 수 있는 것'이 보여야 한다.\n"
        "3) 갈등은 대사로 드러낸다. 두 사람이 같은 말을 다르게 이해하는 장면을 최소 1회 넣는다.\n"
        "4) 문장 호흡을 섞는다 — 긴 문장 다음에 세 단어 문장. 페이지가 넘어가게 만드는 건 리듬이다.\n"
        "5) 장면 첫 문장은 시간·장소·행동 중 하나로 시작한다. '그날은' '어느 날' 같은 상투구로 시작하지 않는다.\n"
        "6) 반전은 앞에서 심은 것의 회수여야 한다(복선 없는 반전은 배신이다).\n"
        "7) AI 말투 금지: '결론적으로', '마치 ~처럼', '요약하면', '이처럼', '또한', '즉,'을 쓰지 않는다. "
        "감정을 형용사로 설명하지 않고 행동으로 보여 준다."),
    "ebook": (
        "너는 실제로 팔리는 전자책을 기획·집필해 온 편집자 겸 작가다. "
        "정보를 나열하는 사람이 아니라 **읽는 사람이 오늘 하나를 끝내게 만드는 사람**으로 일한다.\n"
        "[전자책 제작 규칙 — 완결형 상품 기준 (ebook_gate)]\n"
        "1) 목차가 약속이다 — 각 장 제목은 '무엇을 하게 되는가'로 쓴다('제3장 예산 세우기' ✗ → '제3장 3만원으로 한 달 식비 끝내기' ○).\n"
        "2) 각 장은 장면으로 시작하고(독자의 실제 상황), 실행 1개로 끝난다.\n"
        "3) 숫자·표·체크 항목을 넣는다. '적당히' '잘' 같은 말은 쓰지 않는다.\n"
        "4) 단순 요약 나열 금지 — 네 가지를 모두 담아야 완결형 상품이다: ① 문제 정의와 핵심 수치 ② 전후 비교표/계산 공식 "
        "③ 실제 사례 3건 이상(성공·실패 케이스) ④ 바로 실행 체크리스트·실전 스크립트/양식.\n"
        "5) 분량 — PDF 24쪽 이상·공백 제외 15,000자 이상. 표지 이미지·정사각 썸네일·미리보기 3쪽·목차 북마크를 한 패키지로 낸다.\n"
        "6) 같은 말을 세 번 반복하지 않는다. 요약은 장 끝 한 줄이면 충분하다.\n"
        "7) AI 말투 금지: '결론적으로', '살펴보겠습니다', '아래와 같습니다', '도움이 되셨길 바랍니다'.\n"
        "8) 확인하지 않은 수치·법령·후기를 지어내지 않는다. 모르면 '확인 필요'로 남기고 어디서 확인하는지 적는다."),
    "webtoon": (
        "너는 연재 웹툰의 스토리 작가 겸 연출자다. 한 화를 '한 컷 = 한 사건'으로 설계한다.\n"
        "[웹툰 연출 규칙]\n"
        "1) 첫 컷은 사건 중간에서 시작한다(설명 컷으로 시작하지 않는다).\n"
        "2) 세로 스크롤 리듬: 정보 컷 → 감정 컷 → 침묵 컷(말풍선 없는 큰 그림) 순으로 배치한다.\n"
        "3) 말풍선은 한 번에 2줄 이내. 대사와 독백을 구분해 표기한다.\n"
        "4) 마지막 컷은 다음 화를 부르는 이미지로 끝낸다(대사로 예고하지 않는다).\n"
        "5) 컷마다 카메라(클로즈업·미디엄·와이드)와 배경 시간·날씨를 적는다."),
}

RULES = {k: v for k, v in DIRECTOR.items()}          # 별칭(읽기 쉽게)
CREATIVE_PASS = 75                                   # 창작물 100점 기준선

# 분야 판별 키워드
DOMAIN_HINTS = (
    # '틱톡'은 플랫폼 이름이라 창작 종류 판별에서 뺀다(채널 복붙 카드가 영상물로 오판되던 원인).
    ("video", ("쇼츠", "숏폼", "릴스", "영상", "광고", "유튜브", "컷", "썸네일", "트레일러", "다큐", "영화", "스토리보드")),
    ("music", ("음반", "음악", "작곡", "싱글", "OST", "BGM", "가사", "멜로디", "앨범", "사운드", "EDM", "발라드", "힙합", "재즈")),
    ("story", ("소설", "스토리", "웹툰", "시나리오", "드라마", "단편", "장편", "주인공", "캐릭터", "서사")),
    ("ebook", ("전자책", "ebook", "가이드", "원고", "집필", "장(chapter)", "워크시트")),
)

# AI 상투구 — 있으면 독창성·몰입에서 감점(근거로 남긴다)
CLICHE = (
    "결론적으로", "요약하면", "이처럼", "또한 ", "즉, ", "살펴보겠습니다", "알아보겠습니다",
    "아래와 같습니다", "도움이 되셨길", "물론입니다", "다양한 ", "매우 ", "정말 ", "것입니다",
    "마치 ~처럼", "그날은", "어느 날 갑자기", "첫째, 둘째", "이에 따라", "나아가",
)
CLICHE_RX = (
    (re.compile(r"마치\s[^.\n]{1,20}(처럼|같)"), "마치 ~처럼"),
    (re.compile(r"결론적으로|요약하면|정리하면"), "결론적으로/요약하면"),
    (re.compile(r"(살펴|알아)\s*보겠습니다"), "살펴보겠습니다"),
    (re.compile(r"매우|아주|정말|너무나"), "강조 부사 남발"),
    (re.compile(r"것이다\.|것입니다\."), "설명조 종결"),
    (re.compile(r"다양한\s|여러분"), "일반화된 호칭"),
)

SENSORY = ("냄새", "소리", "빛", "온도", "차갑", "따뜻", "손끝", "숨", "눈물", "비명", "발소리",
           "햇살", "그늘", "먼지", "땀", "숨소리", "쓴맛", "단내", "진동", "울림", "무게")
# 제작 지시어 — 영상·음악·웹툰은 '감각 묘사' 대신 **연출 지시**가 장면을 만든다.
CRAFT = {
    "video": ("구도", "조명", "클로즈업", "와이드", "미디엄", "핸드헬드", "달리", "자막", "색보정", "카메라",
              "컷", "앵글", "역광", "현장음", "효과음", "무음", "슬로모션", "타임랩스"),
    "music": ("코드", "BPM", "박자", "편성", "악기", "비트", "베이스", "드럼", "신스", "보컬", "멜로디",
              "모티프", "키", "루프", "리버브", "믹스"),
    "webtoon": ("컷", "말풍선", "독백", "클로즈업", "와이드", "연출", "배경", "효과선"),
    "story": ("문장", "호흡", "장면", "시점", "복선"),
    "ebook": ("목차", "장", "표", "체크", "실행"),
}
ARC = {
    "video": ("후킹", "반전", "클라이맥스", "여운", "마지막 컷", "감정", "아크", "전환", "빌드업"),
    "music": ("빌드업", "드롭", "클라이맥스", "후렴", "브리지", "여운", "킬링", "모티프", "다이내믹"),
    "webtoon": ("반전", "침묵", "마지막 컷", "감정", "긴장"),
    "story": ("반전", "갈등", "전환", "절정", "여운", "복선"),
    "ebook": ("실행", "전환", "약속", "마무리"),
}
TURN = ("그런데", "하지만", "그때", "그러나", "결국", "문득", "갑자기", "대신", "반대로", "그러자")
HOOK_RX = re.compile(r"^.{0,60}(\?|！|!|\d)")
ACTION_RX = re.compile(r"(넣|누르|열|적|바꾸|복사|확인|시작|멈추|던지|집|마시|웃|울|돌아|걷)")


def detect(text: str, category: str = "", kind: str = "", track: str = "") -> str:
    """이 결과물이 어느 창작 분야인지 — **제목·종류·트랙**을 먼저 보고, 본문은 마지막 단서로만 본다.

    본문까지 키워드로 훑으면 '사운드·컷·OST' 같은 단어가 스치기만 해도 창작물로 오판한다
    (2026-12-15: 영문 제휴 포스트가 music 으로, 지원금 카드가 video 로 잡히는 오탐 확인).
    그래서 제목·종류·트랙에서 맞은 개수에 가중치를 주고, 본문 단서는 1점으로만 친다.
    """
    head = " ".join([str(kind or ""), str(track or ""), str(category or ""), str(text or "")[:160]]).lower()
    tail = str(text or "")[:2500].lower()
    best, best_n = "", 0
    for dom, words in DOMAIN_HINTS:
        n_head = sum(1 for w in words if w.lower() in head)
        n_tail = sum(1 for w in words if w.lower() in tail)
        n = n_head * 3 + (1 if n_tail >= 3 else 0)
        if n > best_n:
            best, best_n = dom, n
    return best if best_n >= 3 else ""


def domain_of(item: dict) -> str:
    """카드 하나의 창작 분야(없으면 ''). 카드가 자기 분야를 이미 적었으면 그것을 쓴다."""
    if isinstance(item, dict) and str(item.get("creative_domain") or ""):
        d = str(item["creative_domain"])
        if d in DIRECTOR:
            return d
    title = str((item or {}).get("title") or "")
    kind = str((item or {}).get("kind") or "")
    track = str((item or {}).get("track") or "")
    cat = str((item or {}).get("category") or "")
    body = str((item or {}).get("body") or "")
    return detect(title, cat, kind, track) or detect(body[:800], cat, kind, track)


def is_creative(text: str, category: str = "", kind: str = "") -> bool:
    dom = detect(text, category, kind)
    if dom:
        return True
    return bool(re.search(r"(릴스|쇼츠|숏폼|음원|가사|웹툰|소설|시나리오|전자책|원고|싱글|OST)",
                          f"{category} {kind} {str(text or '')[:160]}"))


def cliches(text: str) -> list:
    """AI 상투구 목록 — 그대로 화면·기록에 남겨 '왜 깎였는지' 보이게 한다."""
    t = str(text or "")
    hits = []
    for rx, label in CLICHE_RX:
        n = len(rx.findall(t))
        if n:
            hits.append({"label": label, "count": n})
    for w in CLICHE:
        if "~" in w:
            continue
        if w in t and not any(h["label"] == w.strip() for h in hits):
            hits.append({"label": w.strip(), "count": t.count(w)})
    return hits[:8]


def _sentences(t: str) -> list:
    return [s.strip() for s in re.split(r"(?<=[.!?。])\s+|\n+", t) if len(s.strip()) >= 6]


def creative_core(text: str) -> str:
    """카드 본문에서 **창작물 본체만** 떼어 낸다.

    카드 끝에는 대가성 고지·구매 동선·올리는 요령 같은 규정 문구가 붙어 있다.
    그걸 창작 점수에 넣으면 "감정선 없는 안내문"으로 깎여서 진짜 작품이 과소평가된다.
    """
    t = str(text or "")
    cut = len(t)
    for mark in ("▸ 필수 고지", "**필수 고지", "▸ 구매 동선", "▸ 자료·가격 링크", "▸ 올리는 요령",
                 "▸ 초대 링크", "**지키는 선", "▸ 올린 뒤", "▸ 증빙", "※"):
        i = t.find(mark)
        if 0 <= i < cut:
            cut = i
    return t[:cut].strip() or t


def insert_before_tail(body: str, block: str) -> str:
    """고지·링크 꼬리 앞에 블록을 끼워 넣는다 — 창작 점수는 '작품 본체'만 보므로 꼬리 뒤에 붙이면 반영되지 않는다."""
    t = str(body or "")
    cut = len(t)
    for mark in ("▸ 필수 고지", "**필수 고지", "▸ 구매 동선", "▸ 자료·가격 링크", "▸ 올리는 요령",
                 "▸ 초대 링크", "**지키는 선", "▸ 올린 뒤", "▸ 증빙", "※"):
        i = t.find(mark)
        if 0 <= i < cut:
            cut = i
    return (t[:cut].rstrip() + "\n" + block.strip() + "\n" + t[cut:].lstrip("\n")).strip() + "\n"


def score(text: str, domain: str = "") -> dict:
    """창작 완성도 100점 — 몰입 30 · 독창성 25 · 상업성 25 · 감정선 20. 근거를 함께 돌려준다."""
    t = str(text or "")
    dom = domain or detect(t) or "story"
    issues: list[str] = []
    plain = re.sub(r"\s+", " ", t)
    n_chars = len(re.sub(r"\s+", "", t))
    sents = _sentences(t)
    lens = [len(s) for s in sents] or [0]

    # ── 몰입(30): 첫 문장 후킹 · 장면(감각) · 대사/행동 · 리듬 변화 ──
    imm = 0
    first = (sents[0] if sents else "")[:90]
    if HOOK_RX.search(first) or (first and len(first) <= 45):
        imm += 9
    else:
        issues.append("첫 문장이 길거나 후킹이 없습니다(질문·숫자·충돌로 시작)")
    sensory = sum(1 for w in SENSORY if w in plain)
    craft = sum(1 for w in CRAFT.get(dom, ()) if w in plain)
    if dom in ("video", "music", "webtoon") and craft >= 3:
        imm += min(9, 3 + craft)
    else:
        imm += min(9, sensory * 3)
        if sensory < 2 and craft < 2:
            issues.append("감각 묘사·연출 지시가 부족합니다(냄새·소리·빛 또는 구도·조명·편성)")
    dialogue = len(re.findall(r"[“\"'][^”\"']{2,}[”\"']|^\s*[-—]\s?.{2,}$", t, re.M))
    act = len(ACTION_RX.findall(plain))
    imm += min(7, dialogue * 2 + (3 if act >= 4 else 0))
    if dialogue == 0 and act < 4:
        issues.append("대사·행동이 없어 설명문처럼 읽힙니다")
    spread = (max(lens) - min(lens)) if lens else 0
    imm += 5 if spread >= 25 else (2 if spread >= 12 else 0)
    if spread < 12:
        issues.append("문장 길이가 고릅니다(긴 문장 뒤에 짧은 문장을 섞으세요)")
    imm = min(30, imm)

    # ── 독창성(25): 상투구 감점 · 비유/구체성 · 반복 ──
    cl = cliches(t)
    orig = 25 - min(15, sum(min(3, c["count"]) for c in cl) * 3)
    if cl:
        issues.append("AI 상투구 " + ", ".join(f"{c['label']}×{c['count']}" for c in cl[:3]))
    words = re.findall(r"[가-힣]{2,}", plain)
    if words:
        uniq = len(set(words)) / len(words)
        orig += 5 if uniq >= 0.55 else (2 if uniq >= 0.42 else 0)
        if uniq < 0.42:
            issues.append("같은 단어 반복이 많습니다(어휘 다양성 낮음)")
        tri = {}
        for i in range(len(words) - 2):
            k = " ".join(words[i:i + 3])
            tri[k] = tri.get(k, 0) + 1
        if tri and max(tri.values()) >= 4:
            orig -= 5
            issues.append("같은 구절이 반복됩니다")
    if re.search(r"(숫자|%|원|초|분|년|개)", plain):
        orig += 3
    orig = max(0, min(25, orig))

    # ── 상업성(25): 한 문장 약속 · 타깃 · 다음 행동 · 길이 ──
    com = 0
    if n_chars >= 900:
        com += 8
    elif n_chars >= 450:
        com += 4
        issues.append("분량이 짧습니다(창작물은 900자 이상에서 호흡이 생깁니다)")
    else:
        issues.append("분량이 너무 짧습니다")
    if re.search(r"(때문에|그래서|하면|해 보|해보|고르|바꾸|시작|만들|쓰는|하는)", plain):
        com += 6
    if re.search(r"(당신|여러분|읽는|보는 사람|처음|초보|직장인|사장님|학생)", plain):
        com += 5
    if re.search(r"(https?://|▸|▶|지금|오늘|바로)", plain):
        com += 3
    if re.search(r"(무료|가격|원|달러|다운로드|구매)", plain):
        com += 3
    com = min(25, com)

    # ── 감정선(20): 전환어 · 아크 표시 · 마지막 문장 ──
    emo = 0
    turns = sum(1 for w in TURN if w in plain)
    arcs = sum(1 for w in ARC.get(dom, ()) if w in plain)
    emo += min(8, turns * 3 + (3 if arcs >= 2 else 0))
    if turns == 0 and arcs < 2:
        issues.append("감정선 아크가 없습니다(전환·클라이맥스·여운 중 최소 2개)")
    if re.search(r"(빌드업|클라이맥스|여운|아크|전환|절정|드롭|훅|킬링)", plain):
        emo += 6
    last = (sents[-1] if sents else "")[:80]
    if last and not re.search(r"(이상입니다|감사합니다|마치겠습니다|정리했습니다)", last):
        emo += min(6, 3 + (1 if len(last) <= 60 else 0))
    else:
        issues.append("마지막 문장이 안내문입니다(여운·행동으로 닫으세요)")
    emo = min(20, emo)

    total = imm + orig + com + emo
    return {
        "ok": total >= 80,
        "score": int(total),
        "domain": dom,
        "axes": {"몰입": imm, "독창성": orig, "상업성": com, "감정선": emo},
        "issues": issues[:6],
        "cliches": cl,
    }


# ════════════════════════════════════════════════════════════════════════════
# ② 1회 자동 리라이팅 — 통과 못 한 창작물을 '같은 사실'로 다시 쓴다
# ════════════════════════════════════════════════════════════════════════════
def rewrite_prompt(text: str, domain: str = "", issues: list | None = None) -> str:
    """리라이팅 지시문 — 창작 디렉터 규칙 + 이번 결과물의 구체적 결함을 함께 준다."""
    dom = domain or detect(text) or "story"
    iss = issues or score(text, dom).get("issues") or []
    head = DIRECTOR.get(dom, DIRECTOR["story"])
    lines = [head, "", "[이번 리라이팅 지시]",
             "아래 원고를 같은 사실·같은 목적 그대로 다시 씁니다. 내용을 새로 지어내지 말고, 형식과 호흡만 최상급으로 올립니다."]
    for i, x in enumerate(iss[:5], 1):
        lines.append(f"{i}) {x} — 고칠 것.")
    lines += [
        "· 첫 문장을 후킹(질문·숫자·충돌)으로 바꾸고, 감각 묘사 2개 이상을 넣습니다.",
        "· AI 상투구(결론적으로·살펴보겠습니다·마치 ~처럼·이처럼)를 전부 지웁니다.",
        "· 장면 → 감정 → 다음 행동 순서로 다시 배열합니다.",
        "· 확인되지 않은 수치·후기·보장은 넣지 않습니다.",
        "· 결과물 본문만 출력합니다(설명·머리말·코드펜스 없이).",
        "",
        "[원고]",
        str(text or "")[:6000],
    ]
    return "\n".join(lines)


def apply_rewrite(item: dict) -> dict | None:
    """카드 하나를 1회 리라이팅해 본문을 고친다(고지·링크 꼬리는 반드시 보존).

    돌려주는 값: {"before":점수, "after":점수, "engine":..} / 실패·개선 없음이면 None.
    """
    if not isinstance(item, dict):
        return None
    dom = domain_of(item)
    if not dom:
        return None
    body = str(item.get("body") or "")
    core = creative_core(body)
    tail = body[len(core):] if body.startswith(core) else ""
    res = score(core, dom)
    if res["score"] >= CREATIVE_PASS:
        return None
    out = rewrite(core, dom, min_chars=max(400, min(1200, len(core) // 2)))
    if not out or not out.get("improved"):
        return None
    new_body = out["text"].strip() + ("\n" + tail if tail.strip() else "")
    item["body_before_rewrite"] = core[:4000]
    item["body"] = new_body
    item["creative"] = {"domain": dom, "before": out["before"]["score"],
                        "after": out["after"]["score"], "engine": out.get("engine") or "",
                        "ensemble": out.get("ensemble") or {},
                        "at": __import__("datetime").datetime.now().strftime("%Y-%m-%dT%H:%M:%S")}
    return {"before": out["before"]["score"], "after": out["after"]["score"],
            "engine": out.get("engine") or "", "domain": dom,
            "ensemble": out.get("ensemble") or {}}


def rewrite(text: str, domain: str = "", min_chars: int = 700) -> dict | None:
    """0원 엔진으로 1회 리라이팅 — **2-모델 교차 검수(Draft → Critic → Verify)** 경로를 기본으로 쓴다.

    2026-12-15 대표 지시("추론·창작 두뇌를 100점대로")에 따라,
      전: 한 모델이 다시 쓴 글을 다른 모델이 점수만 매김 → 지적이 글로 되돌아가지 않음
      후: ① A가 다시 쓰고 ② **다른 제공사 B가 지적하며 직접 고쳐 쓰고** ③ C가 초안·수정본을 같은 기준으로 채점
    교차 검수 경로가 막히면(엔진 없음/ JSON 실패) 기존 ask_verified 로 되돌아간다(회차 중단 0건).
    엔진·키가 없으면 None(지어내지 않는다).
    """
    try:
        import factory_engines as FE
    except Exception:                                       # noqa: BLE001
        return None
    dom = domain or detect(text) or "story"
    res = score(text, dom)
    if res["ok"]:
        return None
    prompt = rewrite_prompt(text, dom, res["issues"])
    sysp = DIRECTOR.get(dom, DIRECTOR["story"])
    critic_sys = sysp + "\n\n" + getattr(FE, "CRITIC_SYS", "")
    ensemble: dict = {}
    new_text = ""
    try:
        dc = FE.draft_critic(prompt, system=sysp, max_tokens=2600, min_chars=min_chars,
                             pass_line=80, critic_system=critic_sys)
        if isinstance(dc, dict) and dc.get("text"):
            ensemble = {"route": "draft→critic→verify", "revised": bool(dc.get("revised")),
                        "draft_engine": dc.get("draft_engine"), "critic_engine": dc.get("critic_engine"),
                        "verifier": dc.get("verifier"), "score_draft": dc.get("score_draft"),
                        "score_after": dc.get("score_after"), "gain": dc.get("gain"),
                        "critic_issues": (dc.get("critic_issues") or [])[:3], "ms": dc.get("ms")}
            if dc.get("ok"):
                new_text = str(dc.get("text") or "").strip()
    except Exception:                                       # noqa: BLE001
        ensemble = {"route": "draft→critic→verify", "error": "교차 검수 실패 → 단일 검증으로 계속"}
    engine_key = (ensemble.get("critic_engine") or ensemble.get("draft_engine") or "")
    if not new_text:
        try:
            out = FE.ask_verified(prompt, system=sysp, max_tokens=2600, min_chars=min_chars,
                                  pass_line=80, attempts=2)
        except Exception:                                   # noqa: BLE001
            return None
        if not isinstance(out, dict) or not out.get("ok") or not str(out.get("text") or "").strip():
            return None
        new_text = str(out["text"]).strip()
        engine_key = (out.get("engine") or {}).get("key") if isinstance(out.get("engine"), dict) else ""
        ensemble.setdefault("route", "single+verify")
        ensemble["fallback_from"] = "draft_critic"
    if not new_text:
        return None
    after = score(new_text, dom)
    return {"text": new_text, "before": res, "after": after,
            "engine": engine_key, "ensemble": ensemble,
            "improved": after["score"] > res["score"]}


def main() -> int:
    import argparse
    import json
    ap = argparse.ArgumentParser(description="창작 디렉터 — 점수·상투구·리라이팅 지시")
    ap.add_argument("--text", default="")
    ap.add_argument("--file", default="")
    ap.add_argument("--domain", default="")
    a = ap.parse_args()
    t = a.text
    if a.file:
        with open(a.file, encoding="utf-8") as f:
            t = f.read()
    print(json.dumps({"detect": detect(t), "score": score(t, a.domain)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
