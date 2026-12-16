#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""현실성 게이트(Reality Gate) — '팔 수 있는 것인가'를 2·3차로 교차 검수한다.

2026-12-13 대표 지시
  "고품질의 제품으로 2번.3번 검수하게 해서 완벽한 상품을 찍게 만들어.
   특히 엉뚱한 주제로 현실성없는 내용의 무언가를 만들어 팔고있는거 다 골라내서 지워라."
  "온달맛집 아까 책 같은 아무도 해당없는 그런상품 찍어대고있어서 화가난다."
  "실제 결제(전자책·템플릿) 또는 제휴 클릭 전환이 잘 일어나는 고전환 주제를 최우선으로."

왜 필요한가
  기존 게이트(quality100·security_gate)는 '형식'과 '보안'만 본다. 글자 수·링크·태그가 채워지면
  통과하므로, 우리가 실제로 파는 상품군(재테크 전자책·엑셀/노션 트래커·AI 프롬프트·번역 고전·
  쿠팡/K-뷰티 제휴)과 무관한 주제(소설·요리·육아 상품 기획)나, 제목은 제휴인데 본문은
  동네 매장 방문 영업 문안인 복붙 카드가 그대로 공개 페이지가 된다.

3단 검수
  ① 형식(기존 quality100 100점) — 글자 수·CTA·태그·업로드처·실행/점검·증빙
  ② 현실성(this) — ⑴ 우리 상품군에 실제로 파는 물건인가(주제 적합)
                    ⑵ 불특정 다수 구매자가 있는가 · 수요 근거가 있는가
                    ⑶ 결제·제휴 클릭 전환 경로가 있는가
                    ⑷ 그대로 실행 가능한가(허구의 단계·확인 불가 수치 없음)
                    ⑸ 과장·보증 표현이 없는가
  ③ 교차(this + 다른 두뇌) — ②의 판정을 규칙으로 먼저 내리고, LLM 두뇌가 '실제로 돈 내고 살
     사람이 있는가'를 다시 본다(factory_engines.reality_review / captain-ai 교차검증).
     규칙에서 막힌 것은 LLM 판정과 무관하게 폐기한다.

판정 등급
  block  — 만들지도 팔지도 않는다(폐기). 공개 페이지면 내린다.
  warn   — 발행은 가능하지만 100점 미달(재생성 대상).
  ok     — 통과.

사용
    python3 scripts/reality_gate.py --text "검사할 제목·본문"
    python3 scripts/reality_gate.py --file guides/xxx.html
    python3 scripts/reality_gate.py --audit            # 저장소 전체 감사(요약)
    python3 scripts/reality_gate.py --audit --json     # 기계용 목록
    from reality_gate import check          # 카드(dict) 검수
    from reality_gate import check_text     # 제목·본문 문자열 검수
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from html import unescape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# ── ① 우리가 실제로 파는 상품군 (products/ebook-catalog.md · money-pipelines/docs/products.md) ──
CATALOG = {
    "money": "재테크·가계부·지원금·보험·대출·연금·청약·주식",
    "selfhelp": "자기계발·고전 완역·습관",
    "productivity": "노션·템플릿·시간관리·생산성",
    "business": "사업계획서·제안서·마트 POP·B2B",
    "ai": "AI 프롬프트·자동화·업무 도구",
    "language": "번역·언어 학습",
    "commerce": "쿠팡·직구·K-뷰티 제휴(남의 상품 소개)",
    "goods": "굿즈·이모티콘·스톡 이미지·음원",
    "youtube": "유튜브 음악·심리 콘텐츠",
}
# 우리가 만들지 않는 상품 테마 — '상품 기획'이면 엉뚱한 주제다.
OFF_CATALOG = {
    "fiction": "소설·스토리",
    "cooking": "요리·레시피",
    "kids": "육아·아이",
    "beauty": "뷰티·화장품(자체 제작)",
    "home": "홈·인테리어(자체 제작)",
    "health": "건강·다이어트(자체 제작)",
}
THEME_KW = {
    "money": ["재테크", "가계부", "지원금", "연말정산", "보험", "대출", "연금", "청약", "주식", "배당", "예적금",
              "budget", "finance", "tax", "debt", "dividend", "stock", "save"],
    "selfhelp": ["자기계발", "습관", "고전", "완역", "마인드", "동기", "자존감", "habit", "mindset"],
    "productivity": ["노션", "템플릿", "시간관리", "생산성", "루틴", "체크리스트", "planner", "notion", "template"],
    "business": ["사업계획", "제안서", "마트", "pop", "b2b", "거래처", "입점", "외주", "첨삭", "마케팅"],
    "ai": ["프롬프트", "자동화", "ai", "gpt", "챗gpt", "prompt", "automation"],
    "language": ["번역", "영어", "일본어", "문법", "단어", "번역가", "subtitle", "자막"],
    "commerce": ["쿠팡", "직구", "제휴", "어필리에이트", "affiliate", "k-뷰티", "올리브영", "jolse", "stylekorean",
                 "아마존", "알리", "로켓", "파트너스", "수수료"],
    "goods": ["굿즈", "이모티콘", "스티커", "배경화면", "스톡", "음원", "앨범", "티셔츠", "머그"],
    "youtube": ["유튜브", "쇼츠", "릴스", "구독", "영상", "음악", "힐링", "수면"],
    "fiction": ["소설", "스토리", "추리", "로맨스", "판타지", "미스터리", "novel", "fiction", "thriller"],
    "cooking": ["레시피", "요리", "반찬", "베이킹", "recipe", "cook"],
    "kids": ["육아", "아이", "자녀", "아기", "kids", "toddler"],
    "beauty": ["화장품", "스킨케어", "메이크업", "코스메틱", "cosmetic"],
    "home": ["인테리어", "살림", "정리수납", "interior"],
    "health": ["다이어트", "운동", "헬스", "fitness", "diet"],
}

# ── ② 과장·보증 표현 (법적 위험 + 신뢰 훼손) ──────────────────────────────────
OVER_PROMISE = [
    ("가입만으로 수익", re.compile(r"가입만\s*(하면|으로)[^.\n]{0,20}(수수료|수익|돈|번다)")),
    ("수익·원금 보장", re.compile(r"(수익|원금|매출)\s*(을|를)?\s*(보장|확정)|보장\s*(된)?\s*(수익|원금)")),
    ("1등 보장", re.compile(r"1등\s*(보장|확정)|무조건\s*1등|수상\s*보장")),
    ("누구나 쉽게 큰돈", re.compile(r"누구나[^.\n]{0,12}(월|하루|매일)[^.\n]{0,6}\d+\s*만\s*원")),
    ("자동으로 돈", re.compile(r"자동으로\s*(돈|수익)|돈이\s*저절로|잠자면서\s*(돈|수익)")),
    ("하루 만에 억대", re.compile(r"(하루|일주일)\s*만에[^.\n]{0,10}(억|대박)")),
    ("무조건·100%", re.compile(r"무조건\s*(성공|합격|당첨|수익)|100\s*%\s*(보장|성공|수익)")),
]

# ── ③ 복붙 템플릿 불일치 — 온라인/제휴 주제에 오프라인 매장 영업 문안 ──────────
ONLINE_TOPIC = re.compile(r"제휴|어필리에이트|affiliate|appsumo|partnerstack|impact|saas|블로그|영문|온라인|"
                          r"스토어|검로드|gumroad|크티|마플샵|계산기|웹툴", re.I)
OFFLINE_WORDS = re.compile(r"매장|사장님|방문|가게|점포")
PLACEHOLDER = re.compile(r"\((상호|지역|업종|제안 한 줄|이름|제품명|브랜드)\)|ㅇㅇㅇ|OOO|Lorem ipsum")

# ── ④ 내부 운영 문구 — 공개 판매물에 나오면 안 된다 ───────────────────────────
INTERNAL = re.compile(r"이번\s*회차|다음\s*회차|대표\s*지시|발굴\s*각도|돌파\s*대기|큐에|대기열|"
                      r"blocked_for_pickle|파이프라인\s*회차")

BROKEN = re.compile(r"\ufffd|Ã[\x80-\xbf]|â€|ï¼|\\\\u[0-9a-f]{4}|\?{4,}")

# ── ⑤ 실제 구매자·수요 근거·전환 경로 (2026-12-13 추가 지시) ────────────────────
#   "불특정 다수 실제 구매자가 없으면 0점" · "결제나 제휴 클릭 전환이 일어나는 주제만"
BUYER = re.compile(r"구매자|고객|수요자|독자|구독자|수강생|직장인|사회초년생|1인가구|자영업자|소상공인|"
                   r"프리랜서|사장님|점장|주부|학생|초보|투자자|사는 사람")
DEMAND_EVIDENCE = re.compile(r"TOP\s*\d+|베스트셀러|판매\s*순위|랭킹|급상승|검색량|검색어|트렌드|실제\s*판매|판매\s*중|"
                             r"조회|구매\s*수|리뷰|판매\s*화면|시장\s*가격|경쟁\s*상품|수요가\s*확인", re.I)
CONVERSION = re.compile(r"구매|결제|다운로드|장바구니|제휴\s*링크|상품\s*링크|구매\s*링크|판매\s*페이지|"
                        r"스토어|검로드|gumroad|크티|마플샵|부크크|itch\.io|쿠팡|아마존|리틀리|litt\.ly", re.I)

SHELL_MIN = 450          # 공백 제외 글자 수 — 이보다 짧으면 '껍데기'
BODY_MIN = 900           # 100점 기준 본문


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _plain_len(s: str) -> int:
    return len(re.sub(r"\s+", "", str(s or "")))


def _tokens(s: str) -> set[str]:
    s = str(s or "").lower()
    ko = re.findall(r"[가-힣]{2,}", s)
    en = re.findall(r"[a-z]{3,}", s)
    return set(ko) | set(en)


def themes_of(text: str) -> list[str]:
    hay = str(text or "").lower()
    out = []
    for tid, kws in THEME_KW.items():
        if any(k.lower() in hay for k in kws):
            out.append(tid)
    return out


def is_product_card(item: dict) -> bool:
    """'상품을 만들어 판다'는 카드인지 — 상품 기획·디지털 상품·전자책·템플릿 제작."""
    tag = " ".join(str(item.get(k) or "") for k in ("kind", "category", "track", "title"))
    body = str(item.get("body") or "")
    if re.search(r"상품\s*(기획|1종|출시)|디지털\s*상품|전자책|템플릿|워크북|체크리스트\s*(제작|만들)", tag + body[:600]):
        return True
    return bool(re.search(r"만들\s*것|만들어\s*(판|팔)|판매용", body[:800]))


def is_new_product_idea(item: dict) -> bool:
    """'지금 없던 새 상품을 기획해 팔자'는 카드 — 구매자·수요·전환 경로를 반드시 요구한다."""
    tag = " ".join(str(item.get(k) or "") for k in ("kind", "track", "title"))
    return bool(re.search(r"상품\s*기획|디지털\s*상품|새\s*상품|상품\s*1종|수요\s*→", tag))


def check_text(title: str, body: str, *, kind: str = "", category: str = "",
               page: bool = False) -> dict:
    """제목·본문 문자열을 2·3차 기준으로 검수한다."""
    title = _norm(title)
    body = str(body or "")
    txt = title + "\n" + body
    n = _plain_len(body)
    findings: list[dict] = []

    def add(sev: str, code: str, why: str) -> None:
        findings.append({"severity": sev, "code": code, "why": why})

    brief = str(kind or "") in ("brief", "summary", "run-summary") or \
        str(category or "") in ("brief", "summary", "run-summary") or \
        bool(re.search(r"요약|브리핑", f"{kind} {category}"))

    # ②-1 형식 최소선 — 껍데기 (요약·브리핑 카드는 짧은 것이 정상이라 제외)
    if n < SHELL_MIN and not brief:
        add("block", "shell", f"본문 {n}자 — 껍데기(최소 {SHELL_MIN}자)")
    elif n < BODY_MIN and not brief:
        add("warn", "thin", f"본문 {n}자 — 100점 기준 {BODY_MIN}자 미달")

    # ②-2 제목·본문 불일치
    tt, bt = _tokens(title), _tokens(body)
    if tt and bt and not brief:
        overlap = len(tt & bt) / max(1, len(tt))
        if overlap < 0.34:
            add("block", "title_body_mismatch",
                f"제목 키워드가 본문에 {overlap:.0%}만 등장 — 다른 주제의 복붙 본문")

    # ②-3 온라인 제휴 주제 + 오프라인 매장 영업 문안(복붙 템플릿)
    if ONLINE_TOPIC.search(title) and len(OFFLINE_WORDS.findall(body)) >= 2 \
            and re.search(r"\((상호|지역|업종|제안 한 줄)\)", body):
        add("block", "template_mismatch",
            "제목은 온라인·제휴인데 본문은 매장 방문 영업 문안 — 복붙 템플릿 불일치")

    # ②-4 과장·보증 (단, '수익 보장 표현은 쓰지 않는다' 같은 금지 문장은 통과)
    for label, rx in OVER_PROMISE:
        for m in rx.finditer(txt):
            before = txt[max(0, m.start() - 16):m.start()]
            after = txt[m.end():m.end() + 14]
            if re.search(r"없이|없음|않|금지|쓰지|단정하지|아니", before + " " + after):
                continue
            # 2026-12-16 대표 지시 #43570·#43583 — "목표는 무조건 1등"은 보증이 아니라 제작 목표 선언이다.
            #   (소비자에게 파는 글의 '무조건 1등' 보증은 그대로 막는다.)
            if m.group(0).replace(" ", "") == "무조건1등" and "목표" in before[-12:]:
                continue
            add("block", "overpromise", f"과장·보증 표현({label}): '{m.group(0)[:30]}'")
            break

    # ②-5 상품 기획 카드 — 상품군 적합 · 구매자 · 수요 근거 · 전환 경로
    item = {"title": title, "body": body, "kind": kind, "category": category}
    product = is_product_card(item)
    idea = is_new_product_idea(item)
    if product:
        mine = themes_of(txt)
        off = [t for t in mine if t in OFF_CATALOG]
        fit = [t for t in mine if t in CATALOG]
        if off and not fit:
            add("block", "off_catalog", "우리 상품군 밖 주제로 새 상품 기획 — "
                + ", ".join(OFF_CATALOG[t] for t in off))
        if idea and not BUYER.search(txt):
            add("block", "no_buyer", "누가 사는지(구매자)가 본문에 없다 — 불특정 다수 구매자 미확인 상품")
        elif idea and not DEMAND_EVIDENCE.search(txt):
            add("block", "no_demand", "수요 근거(순위·판매 화면·검색·조회)가 없다 — 팔릴 이유 미확인")
        elif idea and not CONVERSION.search(txt) and not re.search(r"https?://", txt):
            add("block", "no_conversion", "구매·제휴 클릭 경로가 없다 — 전환과 무관한 뜬구름 주제")
        elif not BUYER.search(txt):
            add("warn", "buyer_unstated", "구매자(누가 사는지)가 명시되지 않았다")

    # ②-5d 공개 페이지가 우리 상품군 밖 테마(TOP50 소설·요리·육아 등)를 제목에 내건 경우
    if page and re.search(r"TOP\s*\d+", title) and any(
            re.search(k, title, re.I) for t in OFF_CATALOG for k in THEME_KW[t][:6]):
        add("block", "off_catalog_page", "우리 상품군 밖 테마(TOP50) 페이지 — 팔 상품이 없는 주제")

    # ②-6 공개 페이지에 내부 운영 문구
    if page and INTERNAL.search(txt):
        m = INTERNAL.search(txt)
        add("block", "internal_only", f"내부 운영 문구가 공개물에 노출: '{m.group(0)}'")

    # ②-7 깨진 글자·미완성
    if BROKEN.search(txt):
        add("block", "broken_text", "깨진 문자/미완성 표식")
    if PLACEHOLDER.search(body) and not page:
        add("warn", "placeholder", "빈칸 템플릿 표식 — 실제 값으로 채워야 발행")

    # ②-8 확인되지 않은 수치 (수익·매출을 숫자로 단정)
    money_claim = re.search(r"(매출|수익|월\s*\d|건당)\s*[^.\n]{0,12}\d+\s*(만\s*)?원", txt)
    if money_claim and not re.search(r"확인|출처|기준|화면|실제", txt):
        add("warn", "unsourced_number", f"근거 없는 금액 단정: '{money_claim.group(0)[:30]}'")

    # ③ 교차검수 판정(규칙 2차 + LLM 3차는 호출자 몫)
    block = [f for f in findings if f["severity"] == "block"]
    warn = [f for f in findings if f["severity"] == "warn"]
    return {
        "ok": not block,
        "level": "block" if block else ("warn" if warn else "ok"),
        "chars": n,
        "themes": themes_of(txt),
        "findings": findings,
        "note": "block=폐기(만들지도 팔지도 않음) · warn=재생성 · ok=통과",
    }


def check(item: dict, *, page: bool = False) -> dict:
    return check_text(str(item.get("title") or ""),
                      str(item.get("body") or item.get("summary") or ""),
                      kind=str(item.get("kind") or ""), category=str(item.get("category") or ""),
                      page=page)


def html_text(html: str) -> tuple[str, str]:
    """(제목, 본문 텍스트) — 저장소의 공개 HTML 페이지에서 읽는다."""
    t = re.search(r"<title>(.*?)</title>", html, re.S)
    title = unescape(t.group(1)).strip() if t else ""
    s = re.sub(r"<style.*?</style>", "", html, flags=re.S)
    s = re.sub(r"<script.*?</script>", "", s, flags=re.S)
    s = re.sub(r"<(header|nav|footer)[^>]*>.*?</\1>", " ", s, flags=re.S)
    body = unescape(re.sub(r"<[^>]+>", " ", s))
    return title, _norm(body)


def audit(root: str = ROOT) -> dict:
    """저장소 전체 감사 — 공개 페이지 + 대기 카드 + 발행 콘텐츠."""
    rows = []
    pages = 0
    for sub in ("guides", "deals", "live-tools", "pop-templates"):
        d = os.path.join(root, sub)
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if not name.endswith(".html") or name in ("index.html", "deals.html", "pop-catalog.html"):
                continue
            p = os.path.join(d, name)
            try:
                with open(p, encoding="utf-8") as f:
                    title, body = html_text(f.read())
            except Exception:                               # noqa: BLE001
                continue
            pages += 1
            r = check_text(title, body, page=(sub != "pop-templates"))
            rows.append({"where": f"{sub}/{name}", "title": title[:80], **r})
    cards = 0
    for fname, key in (("pending-publish.json", "items"), ("auto-content.json", "items")):
        p = os.path.join(root, "data", fname)
        try:
            with open(p, encoding="utf-8") as f:
                items = (json.load(f) or {}).get(key) or []
        except Exception:                                   # noqa: BLE001
            continue
        for it in items:
            if not isinstance(it, dict) or not (it.get("title") or it.get("body")):
                continue
            if str(it.get("status") or "") in ("종결", "폐기", "완료", "접수완료", "게시완료"):
                continue                              # 이미 닫힌 카드는 감사 대상 아님
            cards += 1
            r = check(it)
            rows.append({"where": f"{fname}:{it.get('id') or it.get('title')}", "title": str(it.get("title"))[:80],
                         "status": it.get("status"), "kind": it.get("kind"), "category": it.get("category"), **r})
    blocked = [r for r in rows if r["level"] == "block"]
    warn = [r for r in rows if r["level"] == "warn"]
    by_code: dict[str, int] = {}
    for r in blocked:
        for f in r["findings"]:
            if f["severity"] == "block":
                by_code[f["code"]] = by_code.get(f["code"], 0) + 1
    return {"pages": pages, "cards": cards, "checked": len(rows), "block": len(blocked), "warn": len(warn),
            "by_code": by_code, "blocked": blocked, "warnings": warn[:60]}


def main() -> int:
    ap = argparse.ArgumentParser(description="현실성 게이트(2·3차 교차 검수)")
    ap.add_argument("--text", default="")
    ap.add_argument("--file", default="")
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.audit:
        res = audit()
        if a.json:
            print(json.dumps(res, ensure_ascii=False, indent=1))
            return 0
        print(f"현실성 감사 — 페이지 {res['pages']} · 카드 {res['cards']} · 검사 {res['checked']}")
        print(f"  폐기(block) {res['block']} · 재생성(warn) {res['warn']} · 사유 {res['by_code']}")
        for r in res["blocked"][:40]:
            codes = ", ".join(f["code"] for f in r["findings"] if f["severity"] == "block")
            print(f"  ✕ [{codes}] {r['where']} — {r['title']}")
        return 0
    text = a.text
    if a.file:
        with open(a.file, encoding="utf-8") as f:
            raw = f.read()
        title, body = html_text(raw) if raw.lstrip().startswith("<") else ("", raw)
        res = check_text(title, body, page=raw.lstrip().startswith("<"))
    else:
        res = check_text("", text)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
