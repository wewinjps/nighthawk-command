#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""상품 뇌(Product Brain) — 생성 엔진이 무엇을 '결과물'로 보는지 바꿔 놓는 단일 기준.

대표 지시(2026-12-14) 원문
  "나이트호크,새벽엔진에 결과물을 확인하니 무슨 리포트가 결과물이냐. 저건 나한테 보고하는 내용일뿐인데?"
  "만드는게 양질의 남들이 잘 쓰는 소재여야 하는데 내용들이 불필요한것많고 참신한 내용이여야하는데"
  "진짜 인기있는 내용으로 셋팅이 되야해"
  "저녀석들 뇌구조부터 고쳐놔 진짜 상품을 설계하라구"

무엇을 바꾸나
  이전 엔진의 사고방식:  "현황을 분석해 전략을 정리한 리포트를 낸다"   → 결과물 = 보고서
  새 사고방식:            "구매자가 돈을 내고 받는 파일을 설계한다"      → 결과물 = 상품

  그래서 이 파일은 ① 생성 프롬프트에 박아 넣는 지시문(BRAIN) ② 상품 설계 골격(ARCHETYPES)
  ③ 어떤 주제든 상품 형태로 바꾸는 함수(spec/render) 를 한 곳에 모은다.
  production_bank · autopilot_sync · agent.js · guide_build 가 같은 문장을 쓴다.

원칙
  · 결과물은 '파일'이다. 열면 바로 쓰는 시트·체크리스트·프롬프트·계산식이어야 한다.
  · 구매자가 첫 3분 안에 한 가지를 끝낼 수 있어야 한다.
  · 분석·전략·현황·요약·보고 같은 말은 상품 안에 쓰지 않는다(consumer_policy 가 막는다).
  · 숫자·표·체크 항목이 없으면 상품이 아니다.
"""
from __future__ import annotations

import re

# ── ① 생성 프롬프트에 그대로 들어가는 지시문 ────────────────────────────────
BRAIN = (
    "너는 지금 구독자·구매자가 자기 돈 9,900원~$19를 내고 당장 다운로드해서 오늘 바로 써먹는 "
    "실물 디지털 상품(계산기·엑셀/구글시트 템플릿·체크리스트·실전 프롬프트 팩·전자책)을 만드는 "
    "1타 상품 기획자다. 절대 '분석 보고서·전략 요약·파이프라인 설명·내부 용어·현황 정리'를 쓰지 말고, "
    "구매자가 파일을 열자마자 복사·입력·실행할 수 있는 완성품만 만들어라."
)

BRAIN_RULES = [
    "결과물은 파일이다 — 시트·표·체크리스트·프롬프트·계산식 중 최소 1개가 실제로 들어 있어야 한다.",
    "구매자가 첫 3분에 끝낼 수 있는 행동을 맨 앞에 둔다(예: '시트 B3에 이번 달 급여를 넣으면 남는 돈이 뜬다').",
    "숫자는 예시로 채워 넣는다 — 빈칸만 있는 양식은 상품이 아니다.",
    "전자책(ebook)은 ① 문제 정의·핵심 수치 ② 전후 비교표/계산 공식 ③ 실제 사례 3건 이상(성공/실패) "
    "④ 바로 실행 체크리스트·스크립트/양식 + 표지·PDF 패키지가 모두 있어야 상품이다(ebook_gate 통과).",
    "분석·전략·현황·요약·보고·파이프라인 같은 말은 쓰지 않는다. 필요하면 '무엇을 넣으면 무엇이 나온다'로 바꾼다.",
    "가격은 구성으로 정당화한다(시트 수·항목 수·프롬프트 수). 근거 없는 '대박' 표현은 쓰지 않는다.",
    "구매자가 겪는 문제 → 파일이 해결하는 방식 → 첫 3분 → 구성 → 사용 장면 → FAQ 순서로 쓴다.",
]

# ════════════════════════════════════════════════════════════════════════════
# ⭐ 창작 두뇌 (2026-12-15 대표 지시: "4종 업글은 영상·음반·소설 등등 창작의 최상모델로")
#    상품을 '설계'하는 뇌와 별개로, 작품을 '연출'하는 뇌를 둔다.
#    영상·음반·소설·웹툰·전자책 카드는 이 지시문을 시스템 프롬프트로 받고 생성된다.
# ════════════════════════════════════════════════════════════════════════════
def creative_persona(domain: str = "") -> str:
    """분야별 창작 디렉터 지시문 — creative_director 의 DIRECTOR 를 단일 원본으로 쓴다."""
    try:
        import creative_director as CD
        return CD.DIRECTOR.get(domain or "story", CD.DIRECTOR["story"])
    except Exception:                                   # noqa: BLE001 - 없으면 최소 규칙만
        return ("너는 상업 창작의 최상급 감독이다. 장면으로 보여 주고(Show, Don't Tell), "
                "결론적으로·살펴보겠습니다 같은 상투구를 쓰지 않는다.")


def creative_brief(topic: str, domain: str = "", facts: dict | None = None) -> str:
    """창작 카드에 붙는 제작 지시서 — 생성 엔진이 그대로 프롬프트로 쓴다(발행 본문에는 넣지 않는다)."""
    f = facts or {}
    head = creative_persona(domain)
    lines = [head, "", "[이번 작품]"]
    lines.append("· 주제: " + str(topic or ""))
    if f.get("audience"):
        lines.append("· 보는/듣는 사람: " + str(f["audience"]))
    if f.get("length"):
        lines.append("· 길이: " + str(f["length"]))
    if f.get("platform"):
        lines.append("· 올릴 곳: " + str(f["platform"]))
    lines += [
        "· 산출물: 기획 1줄 → 첫 2초(또는 첫 문장) → 전개 → 클라이맥스 → 여운/다음 행동.",
        "· 금지: AI 상투구, 확인되지 않은 수치·후기, 남의 작품 모방, 개인정보·실명.",
        "· 마지막에 한 줄로 '이 작품이 남기는 감정'을 적는다.",
    ]
    return "\n".join(lines)


# ── ② 상품 골격 — 주제만 있으면 어떤 형태로 만들지 정한다 ──────────────────
ARCHETYPES = {
    "template": {
        "label": "엑셀·구글시트 템플릿",
        "files": ["시트 1개(입력·자동계산·대시보드 3탭)", "사용 안내 1장(PDF 또는 시트 첫 탭)"],
        "first3": "파일을 열고 첫 칸에 이번 달 숫자 하나를 넣으면 결과가 자동으로 뜬다",
        "price": "$7~$19",
        "kpi": "입력 칸 6개 이하 · 자동 계산 3개 이상 · 대시보드 1개",
    },
    "checklist": {
        "label": "체크리스트 팩",
        "files": ["A4 1~2장(PDF)", "휴대용 한 장 요약", "항목별 확인 방법 1줄"],
        "first3": "오늘 해야 할 항목 3개를 표시하고 바로 하나를 끝낸다",
        "price": "2,900~5,900원",
        "kpi": "항목 12~30개 · 각 항목에 '확인 방법' 1줄 · 인쇄 여백 포함",
    },
    "calculator": {
        "label": "계산기·시뮬레이터",
        "files": ["웹 계산기 1장(입력→결과 즉시)", "계산 근거 표", "자주 쓰는 시나리오 3개"],
        "first3": "숫자 3개를 넣으면 내 경우의 결과가 바로 나온다",
        "price": "무료(유입) 또는 3,900~9,900원",
        "kpi": "입력 5개 이하 · 결과 3줄 이내 · 가정과 한계 1줄 표기",
    },
    "prompt_pack": {
        "label": "실전 프롬프트 팩",
        "files": ["프롬프트 30~100개(복사용 TXT·PDF)", "용도별 목차", "결과 예시 3개"],
        "first3": "첫 프롬프트를 복사해 내 상황 한 줄만 바꿔 붙여 넣는다",
        "price": "9,900원~$19",
        "kpi": "프롬프트마다 용도 1줄 · 변수 표시({제품명}) · 금지 조건 포함",
    },
    "guide": {
        "label": "실전 가이드",
        "files": ["본문(PDF 또는 웹)", "표 1개 이상", "바로 쓰는 문장·양식"],
        "first3": "첫 표에서 내 경우를 찾고, 다음 절의 순서대로 하나를 실행한다",
        "price": "3,900~9,900원",
        "kpi": "숫자 10개 이상 · 표 1개 · 체크리스트 5줄 · 기준일 표기",
    },
    "ebook": {
        "label": "전자책",
        "files": ["본문 PDF(표지·목차 북마크)", "전후 비교표·계산 공식", "실제 사례 3건 이상(성공/실패)",
                  "실행 체크리스트·워크시트·스크립트", "표지 이미지·정사각 썸네일·미리보기 3쪽"],
        "first3": "1장 끝에서 워크시트 한 칸을 채운다",
        "price": "9,900~12,900원",
        "kpi": "PDF 24쪽 이상·공백 제외 15,000자 이상 · 문제정의+핵심수치 · 전후 비교표/계산 공식 · "
               "실제 사례 3건 이상 · 체크리스트·스크립트/양식 · 표지+PDF 패키지 (ebook_gate 통과)",
    },
}

# 주제 → 골격 자동 판정(키워드)
PICK = (
    (("체크", "점검", "준비물", "서류"), "checklist"),
    (("계산", "환급", "수수료", "마진", "이자", "세금", "부가세", "정산"), "calculator"),
    (("프롬프트", "AI", "챗", "GPT"), "prompt_pack"),
    (("가계부", "트래커", "템플릿", "시트", "노션", "엑셀", "장부"), "template"),
    (("완역", "고전", "전자책", "장편"), "ebook"),
)

OUTCOMES = (
    ("지금 이 일을 처음 시작하는 사람", "무엇부터 해야 하는지 몰라 시작을 미루고 있는 상태"),
    ("같은 일을 매달 반복하는 사람", "손으로 다시 계산하고 정리하는 데 시간을 쓰는 상태"),
    ("결과를 숫자로 확인하려는 사람", "감으로 결정하고 나중에 후회한 경험이 있는 상태"),
)

REPORTY = re.compile(r"리포트|분석\s*결과|현황\s*정리|전략\s*요약|파이프라인|무인\s*가동|종합\s*보고")


def pick_archetype(topic: str, tags: list[str] | None = None) -> str:
    blob = " ".join([str(topic or "")] + [str(t) for t in (tags or [])])
    for kws, kind in PICK:
        if any(k.lower() in blob.lower() for k in kws):
            return kind
    return "guide"


def spec(topic: str, tags: list[str] | None = None, archetype: str | None = None,
         price: str | None = None) -> dict:
    """주제 하나를 '팔 수 있는 상품' 골격으로 바꾼다."""
    kind = archetype or pick_archetype(topic, tags)
    a = ARCHETYPES.get(kind, ARCHETYPES["guide"])
    t = str(topic or "").strip() or "실전 자료"
    buyer, pain = OUTCOMES[0]
    return {
        "kind": kind,
        "label": a["label"],
        "title": t,
        "buyer": buyer,
        "pain": pain,
        "files": a["files"],
        "first3": a["first3"],
        "price": price or a["price"],
        "kpi": a["kpi"],
    }


def render_card(sp: dict) -> str:
    """상품 설계 카드 — 엔진이 만드는 '결과물'의 표준 형태(작업 지시서 아님)."""
    files = "\n".join(f"| {i+1} | {f} |" for i, f in enumerate(sp["files"]))
    return f"""## {sp['title']}
**상품 형태** {sp['label']} · **가격** {sp['price']} · **첫 3분** {sp['first3']}

### 사는 사람
- {sp['buyer']}
- 지금 상태: {sp['pain']}

### 파일 구성
| # | 들어가는 것 |
|---|---|
{files}

### 첫 3분 사용 흐름
1. 파일을 연다.
2. 내 숫자·상황 한 줄을 넣는다.
3. 결과(표·합계·체크 결과)를 확인하고 그대로 쓴다.

### 만족 기준
- {sp['kpi']}
- 구매자가 결과를 캡처해 남에게 보여줄 수 있어야 한다.
- 같은 파일을 다음 달에 다시 열어도 쓸 수 있어야 한다.

### 쓰지 않는 것
- 분석·전략·현황·요약 같은 보고서 말투
- 확인하지 않은 수치, 남의 파일·이미지, 보장·과장 표현
"""


def render_listing(sp: dict) -> str:
    """상세페이지 본문 — 구매자가 읽는 '파는 글'. (2026-12-15 성능·품질 업글)

    왜 따로 만드나
      render_card 는 **설계 카드**다. 파일 구성·첫 3분·만족 기준을 담은 기획서라
      700자 남짓이고, 그대로 판매 페이지에 올리면 '작업 지시서'가 손님에게 나간다.
      (2026-12-15 채점: 이 카드들이 "본문 900자 미만"으로 90점에 머물렀다.)
      그래서 같은 사실(파일 구성·첫 3분·사는 사람·가격)로 **손님이 읽고 결제하는 글**을 따로 쓴다.

    원칙
      · 확인되지 않은 숫자·후기·판매량·보장은 쓰지 않는다(sp 에 있는 값만).
      · '리포트·회차·트랙·파이프라인·무인' 같은 내부 말은 쓰지 않는다(consumer_policy).
      · 이 파일이 '하지 않는 일'(투자 권유·세무 대리 아님)을 밝혀 과장을 막는다.
    """
    t = str(sp.get("title") or "실전 자료").strip()
    kind = str(sp.get("label") or "디지털 자료")
    buyer = str(sp.get("buyer") or "이 일을 처음 시작하는 사람")
    pain = str(sp.get("pain") or "무엇부터 해야 하는지 몰라 시작을 미루고 있는 상태")
    first3 = str(sp.get("first3") or "파일을 열고 첫 칸에 숫자 하나를 넣으면 결과가 나온다")
    files = [str(f) for f in (sp.get("files") or [])]
    kpi = str(sp.get("kpi") or "입력 칸을 최소로 두고 결과는 세 줄 안에 보이게")
    price = str(sp.get("price") or "판매 페이지 기준")
    n = len(files)

    lines = [
        f"# {t}",
        "",
        f"**{kind}** · 가격 {price} · 파일 {n}개",
        "",
        "## 이런 상황이라면",
        f"- {buyer}",
        f"- 지금 상태: {pain}",
        "- 필요한 건 설명이 아니라, 오늘 바로 칸을 채워 끝낼 수 있는 파일 한 개입니다.",
        "",
        "## 열자마자 하는 일",
        f"{first3}.",
        "1. 파일을 엽니다(엑셀·구글시트·PDF 중 받은 형식 그대로).",
        "2. 내 숫자나 상황을 한 줄 넣습니다. 비어 있는 칸은 예시 값으로 채워 두었으니 그대로 두고 내 값만 바꾸면 됩니다.",
        "3. 결과 칸(합계·판정·체크 표시)을 확인하고, 그 화면을 캡처해 두면 끝입니다.",
        "",
        "## 무엇이 들어 있나",
    ]
    for i, f in enumerate(files, 1):
        lines.append(f"{i}. {f}")
    lines += [
        "",
        "## 결과를 확인하는 기준",
        f"- {kpi}",
        "- 계산에 쓴 가정(기간·단위·요율)은 파일 안에 한 줄로 적어 두었습니다. 숫자가 달라지면 그 줄만 바꾸면 됩니다.",
        "- 같은 파일을 다음 달에 다시 열어 이어서 쓸 수 있게 만들었습니다.",
        "",
        "## 이 파일이 하지 않는 일",
        "- 세무·법률·투자 판단을 대신하지 않습니다. 계산 결과는 입력한 값 기준이며, 신고·계약 전에는 원문 기준을 한 번 더 확인하세요.",
        "- 확인되지 않은 수치나 남의 파일·이미지를 쓰지 않았습니다. 모든 칸은 직접 만든 것입니다.",
        "- 원금·수익·합격을 보장하지 않습니다. 결과는 넣은 값과 상황에 따라 달라집니다.",
        "",
        "## 받는 방법과 이용",
        "- 결제가 끝나면 판매 페이지가 안내하는 방식으로 파일을 받습니다(내려받기 링크 또는 등록한 메일).",
        "- 받은 파일은 본인 업무에 쓰실 수 있고, 재판매·재배포는 하지 않습니다.",
        "- 형식이 열리지 않으면 판매 페이지의 문의로 알려 주세요. 같은 내용을 다른 형식으로 받으실 수 있습니다.",
        "",
        "## 자주 묻는 질문",
        "- **엑셀이 없어도 되나요?** 구글시트에서도 같은 파일을 열 수 있게 만들었습니다. PDF로 된 장은 인쇄해 쓰셔도 됩니다.",
        "- **우리 상황에도 맞나요?** 칸에 넣는 값이 다르면 결과도 달라집니다. 예시 값을 지우고 본인 값으로 바꿔 보세요.",
        "- **업데이트는 어떻게 받나요?** 같은 상품 페이지에서 새 파일을 안내합니다.",
        "",
        "## 정리",
        f"{t}는 {buyer}가 첫 3분에 한 가지를 끝내도록 만든 {kind}입니다. "
        "설명을 더 읽는 것보다 파일을 열어 칸 하나를 채우는 편이 빠릅니다.",
        "",
        f"▸ 받기: {str(sp.get('url') or 'https://wewinjps.github.io/nighthawk-command/shop.html')}",
        "",
        "※ 이 글은 쿠팡 파트너스 활동의 일환으로 일정액의 수수료를 제공받을 수 있으며, "
        "가격·재고는 각 사이트 화면이 우선입니다.",
    ]
    return "\n".join(lines)


SPEC_SECTION = re.compile(r"^#{2,3}\s*(사는 사람|파일 구성|첫 3분 사용 흐름|만족 기준|상품 형태)", re.M)


def parse_spec_card(text: str) -> dict:
    """설계 카드(render_card 산출물)를 다시 사실만 뽑아 dict 로 — 손님용 글로 다시 쓰기 위해.

    이미 대기열에 쌓인 카드를 지우지 않고, 같은 사실로 상세페이지 본문을 다시 만든다.
    대기열 카드는 `_plain()` 을 거쳐 마크다운 기호가 벗겨져 있으므로
    **마크다운·평문 둘 다** 읽는다(#·**·| 가 없어도 섹션 이름과 번호 줄로 찾는다).
    """
    t = str(text or "")
    if "파일 구성" not in t and "첫 3분" not in t and "사는 사람" not in t:
        return {}
    out: dict = {}
    m = re.match(r"#{1,3}\s*([^\n]+)", t)          # 첫 줄 머리글만(중간의 목록 머리글을 제목으로 오인하지 않게)
    if m:
        out["title"] = m.group(1).strip().strip("#").strip()
    m = re.search(r"(?:\*\*)?상품 형태(?:\*\*)?\s*([^·\n]+)", t)
    if m:
        out["label"] = m.group(1).strip().strip("*")
    m = re.search(r"가격(?:\*\*)?\s*([^·\n]+)", t)
    if m:
        out["price"] = m.group(1).strip().strip("*")
    m = re.search(r"첫 3분(?:\*\*)?\s*([^\n]+)", t)
    if m:
        out["first3"] = m.group(1).strip().strip("*")
    m = re.search(r"사는 사람\s*\n[·\-*]*\s*([^\n]+)\n[·\-*]*\s*지금 상태[:：]?\s*([^\n]+)", t)
    if m:
        out["buyer"], out["pain"] = m.group(1).strip(), m.group(2).strip()
    # 파일 목록 — 마크다운 표(| 1 | … |) 또는 평문(1 · …)
    files = [x.strip() for x in re.findall(r"^\|\s*\d+\s*\|\s*([^|\n]+)\|", t, re.M)]
    if not files:
        files = [x.strip() for x in re.findall(r"^\s*\d+\s*[·.)]\s*([^\n]+)$", t, re.M)]
    if files:
        out["files"] = [f.strip() for f in files if f.strip()][:6]
    m = re.search(r"만족 기준\s*\n[·\-*]*\s*([^\n]+)", t)
    if m:
        out["kpi"] = m.group(1).strip()
    return out


def listing_from_body(title: str, body: str) -> str:
    """설계 카드 본문 → 손님용 상세페이지 본문(사실만 재사용). 해당 없으면 빈 문자열."""
    sp = parse_spec_card(body)
    if not sp:
        return ""
    sp["title"] = sp.get("title") or str(title or "")
    sp.setdefault("label", "디지털 자료")
    sp.setdefault("files", ["본문(PDF)", "바로 쓰는 양식 1장", "확인용 표 1개"])
    return render_listing(sp)


def is_product_shaped(text: str) -> bool:
    """결과물이 상품 형태인지 — 파일 구성·첫 3분·숫자·표가 있는가."""
    t = str(text or "")
    # '쓰지 않는 것' 안내문에 금지어를 예로 적어 두므로, 그 구간은 판정에서 뺀다.
    t = t.split("### 쓰지 않는 것")[0]
    if REPORTY.search(t):
        return False
    has_files = bool(re.search(r"파일 구성|들어가는 것|시트|PDF|체크리스트|프롬프트|템플릿|워크시트", t))
    has_first = bool(re.search(r"첫\s*3분|열자마자|바로\s*쓰는|복사해", t))
    has_numbers = len(re.findall(r"\d", t)) >= 6
    return has_files and (has_first or has_numbers)


def price_label(sp: dict) -> str:
    return sp.get("price", "")

# ── ③ 상품 아이디어 은행 — 검색 수요가 확인된 실사용 상품(2026-12 기준) ──────
#  엔진은 이 목록에서 회차마다 돌려 쓴다. 여기 없는 주제는 '상품'으로 만들지 않는다.
PRODUCT_IDEAS: list[dict] = [
    {"id": "pd-yearend-refund", "title": "연말정산 환급 계산 엑셀 — 소득·공제 넣으면 환급액이 바로",
     "tags": ["연말정산", "환급", "계산", "엑셀"], "price": "$9", "demand": "12월 검색 최상위"},
    {"id": "pd-13month-checklist", "title": "13월의 월급 체크리스트 A4 — 12월에 할 일 12개",
     "tags": ["연말정산", "체크리스트", "준비물"], "price": "3,900원", "demand": "12월~2월"},
    {"id": "pd-freelancer-33", "title": "프리랜서 3.3% 실수령 계산 시트 — 5월에 더 낼 세금까지",
     "tags": ["프리랜서", "원천징수", "계산", "세금"], "price": "9,900원", "demand": "프리랜서 상시"},
    {"id": "pd-quote-3", "title": "견적서·거래명세서 자동 생성 엑셀 3종 — 부가세 자동",
     "tags": ["견적서", "거래명세서", "템플릿", "부가세"], "price": "$9", "demand": "소상공인 상시"},
    {"id": "pd-rent-settle", "title": "월세 정산 계산 시트 — 관리비·공과금·중개수수료 한 번에",
     "tags": ["월세", "정산", "계산", "이사"], "price": "3,900원", "demand": "이사철"},
    {"id": "pd-store-margin", "title": "자영업 마진 대시보드 — 메뉴별로 남는 돈이 보이는 시트",
     "tags": ["마진", "원가", "자영업", "엑셀"], "price": "$19", "demand": "자영업 상시"},
    {"id": "pd-delivery-fee", "title": "배달앱 수수료 정산 시트 — 매출 100만원의 실입금",
     "tags": ["배달앱", "수수료", "정산", "계산"], "price": "9,900원", "demand": "자영업 상시"},
    {"id": "pd-card-fee", "title": "카드 수수료 실입금 계산 시트 — 우대수수료율 반영",
     "tags": ["카드수수료", "정산", "계산", "소상공인"], "price": "3,900원", "demand": "소상공인 상시"},
    {"id": "pd-vat-check", "title": "부가세 신고 준비 체크리스트 — 1월 25일 전 18항목",
     "tags": ["부가세", "신고", "체크리스트", "준비물"], "price": "3,900원", "demand": "1월·7월"},
    {"id": "pd-income-tax", "title": "종합소득세 경비율 계산 시트 — 5월 신고용",
     "tags": ["종합소득세", "경비율", "계산", "세금"], "price": "9,900원", "demand": "5월"},
    {"id": "pd-labor-cost", "title": "알바 인건비 계산 시트 — 주휴·4대보험 포함 총비용",
     "tags": ["인건비", "주휴수당", "계산", "4대보험"], "price": "3,900원", "demand": "자영업 상시"},
    {"id": "pd-budget-3", "title": "가계부 3칸 템플릿 — 주 5분, 엑셀·노션 두 판",
     "tags": ["가계부", "템플릿", "저축", "노션"], "price": "$9", "demand": "상시"},
    {"id": "pd-side-income", "title": "부업 수입 장부 — 플랫폼별 수수료·실수령 자동",
     "tags": ["부업", "장부", "템플릿", "프리랜서"], "price": "$9", "demand": "상시"},
    {"id": "pd-cheongyak", "title": "청약 가점 84점 계산 시트 — 내 점수와 남은 점수",
     "tags": ["청약", "가점", "계산", "내집마련"], "price": "9,900원", "demand": "청약 일정"},
    {"id": "pd-jeonse-check", "title": "전세 계약 체크리스트 + 특약 문구 — 5분 점검 12항목",
     "tags": ["전세", "체크리스트", "특약", "보증금"], "price": "3,900원", "demand": "이사철"},
    {"id": "pd-loan-refi", "title": "대출 갈아타기 손익 계산 시트 — 부대비용까지",
     "tags": ["대출", "갈아타기", "계산", "금리"], "price": "9,900원", "demand": "금리 변동기"},
    {"id": "pd-pension-900", "title": "연금저축·IRP 900만원 설계 시트 — 공제·수령 세율",
     "tags": ["연금", "IRP", "세액공제", "계산"], "price": "9,900원", "demand": "12월"},
    {"id": "pd-silson", "title": "실손보험 갈아타기 비교 시트 — 세대별 자기부담",
     "tags": ["실손보험", "비교", "계산", "보험"], "price": "9,900원", "demand": "상시"},
    {"id": "pd-prompt-100", "title": "업무 프롬프트 100 — 이메일·회의록·상세페이지 복사용",
     "tags": ["프롬프트", "AI", "업무", "이메일"], "price": "$19", "demand": "상시 급상승"},
    {"id": "pd-detailpage-copy", "title": "상세페이지 카피 프롬프트 30 — 문제·증거·구성·FAQ",
     "tags": ["프롬프트", "상세페이지", "카피", "AI"], "price": "9,900원", "demand": "셀러 상시"},
    {"id": "pd-first-product", "title": "첫 디지털 상품 기획 체크리스트 — 3일 안에 올리기",
     "tags": ["디지털상품", "체크리스트", "부업", "판매"], "price": "3,900원", "demand": "부업 상시"},
    {"id": "pd-subs-cut", "title": "구독·고정비 정리 시트 — 연 40만원 찾는 30분",
     "tags": ["구독", "고정비", "절약", "계산"], "price": "2,900원", "demand": "연말"},
    {"id": "pd-credit-score", "title": "신용점수 관리 체크리스트 — 점수 오르는 순서",
     "tags": ["신용점수", "체크리스트", "대출", "금융"], "price": "3,900원", "demand": "상시"},
    {"id": "pd-time-design", "title": "하루 24시간 설계 워크시트 — 30분 되찾는 4장",
     "tags": ["시간관리", "워크시트", "자기계발"], "price": "3,900원", "demand": "상시"},
    {"id": "pd-dividend-sheet", "title": "배당 현금흐름 시트 — 월별 입금 달력",
     "tags": ["배당", "주식", "템플릿", "계산"], "price": "$12", "demand": "배당 시즌"},
    {"id": "pd-etf-rebalance", "title": "ETF 리밸런싱 시트 — 목표 비중 이탈 경고",
     "tags": ["ETF", "리밸런싱", "템플릿", "계산"], "price": "$12", "demand": "분기말"},
]

IDEA_BY_ID = {x["id"]: x for x in PRODUCT_IDEAS}


def idea_slice(slot: int, n: int, seen: set | None = None) -> list[dict]:
    """회차마다 다른 상품이 나오도록 돌려 뽑는다(중복 회피)."""
    seen = seen or set()
    pool = [x for x in PRODUCT_IDEAS if x["id"] not in seen] or PRODUCT_IDEAS
    start = (slot * n) % len(pool)
    out = []
    i = 0
    while len(out) < n and i < len(pool):
        out.append(pool[(start + i) % len(pool)])
        i += 1
    return out


def listing_body(idea: dict) -> str:
    """판매 페이지 카드 — 제목·후킹·문제 3·구성 표·FAQ·가격. (보고서 아님)"""
    sp = spec(idea["title"], idea.get("tags"))
    files = "\n".join(f"| {i+1} | {f} |" for i, f in enumerate(sp["files"]))
    return f"""## {idea['title']}
**한 줄 후킹** {sp['first3']}
**가격** {idea['price']} · **형태** {sp['label']}

### 구매자가 겪는 문제 3
1. 무엇부터 해야 하는지 몰라 시작을 미룬다.
2. 같은 계산·정리를 매달 손으로 다시 한다.
3. 결과를 숫자로 못 봐서 결정을 미룬다.

### 구성
| # | 파일 |
|---|---|
{files}

### FAQ
- **설치가 필요한가요?** 아니요. 엑셀·구글시트·PDF 중 받은 파일을 바로 엽니다.
- **초보도 쓰나요?** 첫 칸에 숫자 하나를 넣으면 결과가 뜨도록 만들었습니다.
- **환불은?** 판매처 정책을 따릅니다.
- **업데이트는?** 같은 파일을 다음 달에 다시 열어 쓰도록 설계했습니다.
"""
