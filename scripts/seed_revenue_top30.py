#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-12-17 대표 추가 지시 #46761 — '무인 자동화 수익사업 TOP 30' 중 0원 자동화 가능 항목을
일거리로 편입한다(카탈로그 +20건 · 리드 DB 골격).

지시 4갈래
  ① 디지털 템플릿·문서 자동화(11·17·18위) — 사업계획서·견적서·엑셀 장부·프롬프트/자동화 템플릿을
     Gumroad·itch.io·스토어에 올려 판다.
  ② B2B 리드 발굴·기업 자동화 제안서(2·7·12위) — 마트·소상공인·로컬 업체·입찰/공모전 타깃 리드를
     공개 자료에서 모아 DB 에 쌓고, 맞춤 제안서 **초안**까지만 만든다.
     ※ 실제 외부 메일·전화·문자 발송은 절대 금지(자동 스팸). 초안·DB 축적까지.
  ③ AI 제휴·가격비교·쇼핑 소싱(4·15·16위) — 쿠팡파트너스·동종업계 실수요 인기 상품 비교·제휴 콘텐츠.
  ④ AI 콘텐츠·유튜브·번역(5·6·20위) — 명저 완역·실수요 전자책·쇼츠/유튜브 대본·제작 파이프라인.

지키는 선 (기존 규칙 그대로)
  · 그린마트·자택 주소·실명·개인 생활의 상업화 0건.
  · 빈 깡통 카드 금지 — 모든 항목은 '오늘 30분 안에 실제로 만들 수 있는 산출물'이 붙어 있다.
  · 100점 게이트(premium_gate·quality100·ebook_gate) 통과 가능한 실전형만 넣는다.
  · 남의 사업자·상호를 지어내지 않는다 — 리드 DB 는 확인된 공개 정보만 채운다(빈 골격으로 시작).

사용
    python3 scripts/seed_revenue_top30.py           # 20건 추가(멱등) + 리드 DB 골격 생성
    python3 scripts/seed_revenue_top30.py --check   # 변경 없이 무결성만 검사
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
CATALOG = os.path.join(DATA, "revenue-100-catalog.json")
LEADS = os.path.join(DATA, "b2b-leads.json")
KST = timezone(timedelta(hours=9))

SRC_GUMROAD = "gumroad.com/pricing · gumroad.com/help/article/66-gumroads-fees (2026-12-17 확인)"
SRC_ITCH = "itch.io/docs/creators/payments (2026-12-17 확인)"
SRC_COUPANG = "partners.coupang.com 자주 묻는 질문·운영정책 (2026-12-02·2026-12-17 확인)"
SRC_GUTENBERG = "gutenberg.org/ebooks/{gid} · data/classics.json(최근 30일 다운로드 순위)"
SRC_BID = "나라장터(g2b.go.kr) 입찰공고 · 기업마당(bizinfo.go.kr) 지원사업 공고 — 공개 목록만 조회"
SRC_SEMAS = "소상공인마당(semas.or.kr) 지원사업 공고 — 공개 목록만 조회"

NEW = [
    # ── ① 디지털 템플릿·문서 자동화 (6) ────────────────────────────────────
    {"id": "DB-31", "app": "daebbang", "category": "template",
     "title": "사업계획서 자동 작성 패키지 — 공모전·지원사업 공통 5단 구조",
     "revenue_model": "템플릿 판매(문서+시트)",
     "unit_price_or_commission": "₩29,000 · Gumroad $24(직판 10%+$0.50) · 크티 14.68%",
     "daily_action": "5단(문제정의·차별성·실행계획·예산·기대효과) 문서 템플릿 + 예산 시트 + 작성 예시 1건 → 판매 페이지 초안",
     "needs_signup": "무료가입", "verify": "실제 공고 요강 1건과 항목 1:1 대조 · 예시가 자체 작성인지",
     "source": SRC_GUMROAD + " · 공공 공모 요강 공통 항목 구조(K-Startup·지자체 2026 확인)",
     "risk": "특정 공고 전용 아님을 명시 · 남의 사업계획서 인용 금지"},
    {"id": "DB-32", "app": "daebbang", "category": "template",
     "title": "견적서·거래명세서 자동화 엑셀 장부(부가세 계산 포함)",
     "revenue_model": "템플릿 판매(엑셀)",
     "unit_price_or_commission": "₩12,900 · Gumroad $9 · Payhip 5%",
     "daily_action": "견적서·명세서·합계 시트 3종 + 부가세 자동 계산 수식 → 사용법 1장 → 등록",
     "needs_signup": "무료가입", "verify": "수식 오류 0건 · 예시 3건 손계산 일치",
     "source": "자체 제작(부가세율 10% 고정) · " + SRC_GUMROAD,
     "risk": "세무 자문 아님 고지 · 사업자별 세율 차이 안내"},
    {"id": "DB-33", "app": "daebbang", "category": "template",
     "title": "소상공인 매입·매출·재고 3시트 엑셀 장부(월 마감 자동화)",
     "revenue_model": "템플릿 판매(엑셀)",
     "unit_price_or_commission": "₩19,000 · Gumroad $15 · 크티 14.68%",
     "daily_action": "매입·매출·재고 시트 + 월 마감 요약(회전율·마진) → 더미 데이터 1개월분 → 등록",
     "needs_signup": "무료가입", "verify": "더미 데이터로 마감 결과 재현 · 수식 보호",
     "source": "자체 제작 · " + SRC_GUMROAD,
     "risk": "특정 점포·거래처 정보 0건(전부 더미)"},
    {"id": "DB-34", "app": "daebbang", "category": "prompt_pack",
     "title": "업무 자동화 프롬프트·워크플로 템플릿 40종(문서·표·요약)",
     "revenue_model": "프롬프트/워크플로 팩 판매",
     "unit_price_or_commission": "₩14,900 · Gumroad $12 · PromptBase",
     "daily_action": "프롬프트 40종(입력·출력·실패 회피 1줄) + 워크플로 5개 도식 → 샘플 3개 캡처",
     "needs_signup": "무료가입", "verify": "샘플 결과물 직접 생성 · 타인 프롬프트 복제 0건",
     "source": SRC_GUMROAD + " · promptbase.com",
     "risk": "결과 보장 표현 금지"},
    {"id": "DB-35", "app": "daebbang", "category": "template",
     "title": "노션 사업 관리 OS — 리드·견적·정산 3DB 연동",
     "revenue_model": "노션 템플릿 판매",
     "unit_price_or_commission": "₩24,000 · Gumroad $19 · Payhip 5%",
     "daily_action": "리드·견적·정산 DB 3개 + 관계형 연결 + 대시보드 1장 → 복제 링크 → 등록",
     "needs_signup": "무료가입", "verify": "복제 링크 실제 열림 · 관계형 롤업 값 확인",
     "source": "notion.so 무료 플랜 · " + SRC_GUMROAD,
     "risk": "타사 템플릿 모방 0건(전부 자체 구성)"},
    {"id": "DW-20", "app": "dawn", "category": "asset",
     "title": "itch.io 개발자 문서 템플릿 세트(GDD·릴리스 노트·테스트 표)",
     "revenue_model": "에셋 판매(달러)",
     "unit_price_or_commission": "무료 배포 1종 + 유료 $5 세트 · itch 수수료 슬라이더 기본 10% + 결제 $0.30+2.9%",
     "daily_action": "문서 5종(Markdown·PDF) → itch 프로젝트 페이지 작성 → 무료/유료 2단 게시",
     "needs_signup": "무료가입", "verify": "라이선스 파일·파일 무결성 · 최소가 $2 이상",
     "source": SRC_ITCH,
     "risk": "타인 템플릿 포함 금지 · CC 표기 확인"},

    # ── ② B2B 리드 발굴·제안서 초안 (5) ─────────────────────────────────────
    {"id": "DW-21", "app": "dawn", "category": "growth",
     "title": "입찰·지원사업 공고 스캔 → B2B 리드 후보 10건(data/b2b-leads.json)",
     "revenue_model": "B2B 제안 → 수주",
     "unit_price_or_commission": "제안 1건 성사 시 ₩300,000~ (외주 단가 기준)",
     "daily_action": "나라장터·기업마당 공개 목록에서 우리 역량과 맞는 공고 10건 확인 → 기관명·공고번호·마감·요구사항만 DB에 기록",
     "needs_signup": "없음", "verify": "공고 원문 URL·공고번호가 실제로 열리는지 확인",
     "source": SRC_BID,
     "risk": "확인 안 된 업체·담당자 정보 기재 금지 · 메일·전화 발송 금지(초안까지만)"},
    {"id": "DW-22", "app": "dawn", "category": "growth",
     "title": "소상공인 지원사업 타깃 리스트(지자체·공공기관) 후보 10건",
     "revenue_model": "지원사업 매칭 → 제안·대행",
     "unit_price_or_commission": "대행 1건 ₩200,000~ (범위는 협의)",
     "daily_action": "소상공인마당·지자체 공고에서 접수 중인 사업 10건 확인 → 대상·지원내용·마감 기록",
     "needs_signup": "없음", "verify": "공고 원문 링크·접수 기간",
     "source": SRC_SEMAS,
     "risk": "자격 미확인 상태로 '선정 가능' 단정 금지"},
    {"id": "DW-23", "app": "dawn", "category": "b2b_outreach",
     "title": "기업 자동화 제안서 초안 1건 — 업종별 3템플릿(문서·재고·정산)",
     "revenue_model": "자동화 구축 외주",
     "unit_price_or_commission": "₩500,000~₩2,000,000(범위·산출물 기준)",
     "daily_action": "업종 3종(소매·외식·물류) 제안서 초안(문제→자동화 3단계→비용→일정) → 리드 DB의 후보 1곳에 맞춰 각색",
     "needs_signup": "없음", "verify": "제안 범위·산출물·일정이 실제로 가능한지 자체 점검",
     "source": "자체 작성 · 리드 DB(data/b2b-leads.json) 연동",
     "risk": "발송은 대표 승인 뒤 사람이 1건씩 · 자동 대량 발송 금지 · 허위 실적 금지"},
    {"id": "FA-29", "app": "faith", "category": "lead_magnet",
     "title": "업종별 자동화 진단 체크리스트(무료 PDF) — 리드 유입 장치",
     "revenue_model": "무료 자료 → 제안·템플릿 판매",
     "unit_price_or_commission": "0원 배포 · 템플릿 ₩19,000~",
     "daily_action": "업종 3종 × 점검 12항목 체크리스트 PDF(A4 2쪽) → 블로그·뉴스레터 배포 링크",
     "needs_signup": "없음", "verify": "PDF 열림 · 항목이 실제 업무와 맞는지",
     "source": "자체 작성(업무 흐름 기준)",
     "risk": "특정 업체 실명·거래 정보 0건"},
    {"id": "NH-29", "app": "nighthawk", "category": "social_card",
     "title": "B2B 사례 카드뉴스 3장 — '수작업 3시간 → 자동 20분' (익명 처리)",
     "revenue_model": "문의 유입 → 제안",
     "unit_price_or_commission": "0원 · 문의 1건당 제안으로 연결",
     "daily_action": "사례 1건을 익명 처리(업종만 표기) → 카드 3장 → 스레드·링크드인 게시",
     "needs_signup": "없음", "verify": "업체명·개인정보 0건 · 숫자 근거 표기",
     "source": "자체 작업 기록(익명화)",
     "risk": "과장·보장 표현 금지 · 실제 사례만"},

    # ── ③ AI 제휴·가격비교·쇼핑 소싱 (4) ────────────────────────────────────
    {"id": "NH-30", "app": "nighthawk", "category": "coupang",
     "title": "쿠팡 인기상품 주간 비교표 — 카테고리 3종(생활·주방·계절)",
     "revenue_model": "쿠팡파트너스 3%(상품별 예외)",
     "unit_price_or_commission": "결제금액 3% · 24시간 실적 · 최소지급 ₩10,000 · 월 3,000만원 한도",
     "daily_action": "카테고리 3종에서 상위 상품 5개씩 → 스펙·가격대 비교표 → 제휴 링크·대가성 문구 → 블로그 1편",
     "needs_signup": "승인심사", "verify": "링크 추적·가격은 페이지 표시값만(캐시 금지)",
     "source": SRC_COUPANG,
     "risk": "체험 후기 조작 금지 · 최저가 단정 금지"},
    {"id": "NH-31", "app": "nighthawk", "category": "affiliate_global",
     "title": "영문 K-상품 비교 글 1편 — 아마존 어소시에이트 링크 배치",
     "revenue_model": "아마존 소개료(카테고리별)",
     "unit_price_or_commission": "카테고리별 3~10%대 · 요율은 어소시에이트 센터 확인",
     "daily_action": "영문 비교 글(1,200단어·표 1개) → 링크 1개 → 고지 문장 → 게시 후 클릭 확인",
     "needs_signup": "승인심사", "verify": "게시 URL·클릭 리포트",
     "source": "affiliate-program.amazon.com 운영 정책",
     "risk": "가격·재고 직접 기재 금지 · 이메일 배포 금지"},
    {"id": "FA-30", "app": "faith", "category": "niche_site",
     "title": "생활용품 가격비교 니치 페이지 — 기준표·선택 가이드(제휴)",
     "revenue_model": "검색 유입 → 제휴",
     "unit_price_or_commission": "쿠팡 3% · 애드센스 별도",
     "daily_action": "품목 3종 선택 기준(용량·소재·교체주기) 표 → 제휴 링크 → 페이지 발행·색인 핑",
     "needs_signup": "승인심사", "verify": "링크 200 · 기준표 근거(스펙) 표기",
     "source": SRC_COUPANG,
     "risk": "순위 조작·허위 후기 금지"},
    {"id": "NH-32", "app": "nighthawk", "category": "affiliate_kr",
     "title": "소싱 후보 검증표 — 국내 도매·해외 후보 10종 마진 계산(구매 없음)",
     "revenue_model": "소싱 검증 → 제휴·위탁 판매 판단",
     "unit_price_or_commission": "0원(분석만) · 실제 사입은 대표 승인 뒤",
     "daily_action": "후보 10종(공개 도매 목록) → 단가·배송·수수료·마진율 표 → 3종만 후보 유지",
     "needs_signup": "없음", "verify": "단가 출처 링크·계산식 재현",
     "source": "공개 도매 몰 목록 · " + SRC_COUPANG,
     "risk": "재고·결제 없음(분석 단계) · 사입 결정은 대표 승인"},

    # ── ④ AI 콘텐츠·유튜브·번역 (5) ─────────────────────────────────────────
    {"id": "DB-36", "app": "daebbang", "category": "ebook",
     "title": "명저 완역 4차 — 『도덕경』(노자) 완역+81장 해설 카드",
     "revenue_model": "완역 전자책 판매",
     "unit_price_or_commission": "₩12,900 · Gumroad $9 · 크티 14.68%",
     "daily_action": "Gutenberg #216 원문 대조 → 1~20장 완역·해설 → 해설 카드 20장 → 표지 시안",
     "needs_signup": "무료가입", "verify": "원문 대조표·판본 차이 주석",
     "source": SRC_GUTENBERG.format(gid=216),
     "risk": "기존 유명 번역 문장 인용 금지 · PD 원문만"},
    {"id": "DB-37", "app": "daebbang", "category": "ebook",
     "title": "실수요 전자책 — '2027 지원사업·공모전 캘린더 90일'",
     "revenue_model": "전자책 판매",
     "unit_price_or_commission": "₩9,900 · Gumroad $8",
     "daily_action": "공개 공고 캘린더(월별 표) 뼈대 + 확인된 마감 20건 → 준비물 체크리스트 → 판매 페이지",
     "needs_signup": "무료가입", "verify": "각 공고 원문 링크로 마감·자격 재확인",
     "source": SRC_BID,
     "risk": "확인 안 된 마감·상금 기재 금지 · 변동 가능 고지"},
    {"id": "NH-33", "app": "nighthawk", "category": "longform",
     "title": "유튜브 롱폼 대본 1편 — '0원으로 시작하는 무인 디지털 상품'",
     "revenue_model": "광고·상품 링크",
     "unit_price_or_commission": "채널 광고 수익 · 상품 ₩9,900 연결",
     "daily_action": "8분 대본(도입 30초·3단 본문·CTA) → 컷 리스트·자료 화면 5장 → 제작 대기열 등록",
     "needs_signup": "없음", "verify": "사실 근거(플랫폼 요율) 표기 · 과장 0건",
     "source": SRC_GUMROAD + " · " + SRC_ITCH,
     "risk": "수익 보장 표현 금지 · 타인 영상 소스 금지"},
    {"id": "NH-34", "app": "nighthawk", "category": "shorts",
     "title": "쇼츠 대본 10편 묶음 — 번역 고전 '한 문장' 시리즈",
     "revenue_model": "숏폼 조회 → 전자책",
     "unit_price_or_commission": "YPP 기준(구독 500+숏츠 300만뷰)",
     "daily_action": "완역 문장 10개 → 각 16줄 대본(첫 3초 훅 포함) → 제작 대기열(yt-shorts-queue) 등록",
     "needs_signup": "없음", "verify": "문장이 자체 번역인지 · 길이 30~60초",
     "source": "data/classics.json · scripts/book_shorts.py",
     "risk": "기계식 TTS 금지 · 자체 음원만"},
    {"id": "FA-31", "app": "faith", "category": "service",
     "title": "번역·윤문 서비스 소개 페이지(전자책·문서) + 견적 계산기",
     "revenue_model": "용역 판매(번역·교정)",
     "unit_price_or_commission": "1,000자당 ₩15,000~ (난이도별) · 크몽 수수료 별도",
     "daily_action": "서비스 범위·납기·수정 규칙 확정 → 견적 계산기(글자수 입력) → 소개 페이지 발행",
     "needs_signup": "무료가입", "verify": "샘플 번역 1건(자체 원문) · 계산 예시 3건",
     "source": "kmong.com 판매 가이드 · 자체 샘플",
     "risk": "저작권 귀속·2차 사용 조항 명시 · 남의 번역문 사용 금지"},
]

NEW_IDS = {x["id"] for x in NEW}

LEAD_SCHEMA = {
    "schema": 1,
    "updated_at": "",
    "rule": ("B2B 리드 후보 DB — 공개된 공고·기관 정보만 적는다(지어낸 업체·담당자 금지). "
             "여기 쌓인 리드로 메일·전화·문자를 자동 발송하지 않는다. 제안서 초안까지가 자동화 범위이고, "
             "발송은 대표 승인 뒤 사람이 1건씩 한다(2026-12-17 지시 #46761)."),
    "fields": {
        "id": "lead-YYYYMMDD-NN",
        "kind": "bid | grant | local_business | contest",
        "org": "기관·기업명(공고에 적힌 이름 그대로)",
        "notice_no": "공고번호·게시번호(없으면 빈 값)",
        "title": "공고 제목",
        "deadline_iso": "마감(확인한 값만, 모르면 빈 값)",
        "requirements": "자격·제출물 요약(원문 표현 유지)",
        "url": "공고 원문 URL(실제 열리는 주소만)",
        "fit": "우리 역량과 맞는 이유 1줄",
        "draft": "제안서 초안 경로(deliverables/b2b/... — 아직 없으면 빈 값)",
        "approved": False,
        "status": "candidate | drafted | approved_to_send | sent | won | dropped",
        "checked_at": "확인 시각(ISO)",
        "note": "",
    },
    "sources": [SRC_BID, SRC_SEMAS],
    "counts": {"total": 0, "by_status": {}},
    "items": [],
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--assign-now", action="store_true",
                    help="새 항목이 오늘 배정표 맨 앞에 오도록 회전 커서를 옮긴다(그 뒤 dispatcher --force).")
    a = ap.parse_args()
    now = datetime.now(KST).isoformat(timespec="seconds")

    with open(CATALOG, encoding="utf-8") as f:
        doc = json.load(f)
    items = doc.get("items") or []
    ids = {str(x.get("id")) for x in items}
    added, skipped = [], []

    if not a.check:
        for it in NEW:
            if it["id"] in ids:
                skipped.append(it["id"])
                continue
            row = dict(it)
            row["zero_cost_verified"] = True
            row["app_name"] = (doc.get("apps", {}).get(it["app"]) or {}).get("name", it["app"])
            items.append(row)
            ids.add(it["id"])
            added.append(it["id"])
        counts = {}
        for x in items:
            counts[x["app"]] = counts.get(x["app"], 0) + 1
        for key, meta in (doc.get("apps") or {}).items():
            meta["count"] = counts.get(key, 0)
        doc["counts"] = counts
        doc["total"] = len(items)
        doc["version"] = "2026-12-17b"
        doc["basis"] = (doc.get("basis", "") + " · 2026-12-17 #46761 \"무인 자동화 수익사업 TOP 30 중 "
                        "0원 자동화 가능 항목 편입\" → 20건 추가(템플릿·B2B 리드·제휴 비교·번역/유튜브)")
        rules = doc.setdefault("rules", [])
        add = ("2026-12-17 #46761 — B2B 리드는 공개 공고 정보만 data/b2b-leads.json 에 쌓고, "
               "제안서 초안까지만 만든다. 외부 메일·전화·문자 자동 발송 0건(승인 뒤 사람이 1건씩).")
        if add not in rules:
            rules.append(add)
        tmp = CATALOG + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, CATALOG)

    # 오늘 배정에 바로 꽂기 — 회전 커서를 새 항목의 첫 위치로 옮긴다(2026-12-17 #46761 "오늘 시켜라").
    if a.assign_now and not a.check:
        state_path = os.path.join(DATA, "revenue-100-state.json")
        try:
            with open(state_path, encoding="utf-8") as f:
                st = json.load(f)
            for app, meta in (st.get("apps") or {}).items():
                idx = [i for i, x in enumerate(items) if x.get("app") == app]
                first_new = next((i for i in idx if items[i].get("id") in set(added) | set(NEW_IDS)), None)
                if first_new is None:
                    continue
                pos = idx.index(first_new)
                meta["next"] = pos
                meta["next_day_start"] = pos
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(st, f, ensure_ascii=False, indent=1)
                f.write("\n")
            print("  ↪ 회전 커서를 새 항목으로 이동(오늘 배정에 반영)")
        except Exception as exc:                                    # noqa: BLE001
            print(f"  ! 커서 이동 실패({type(exc).__name__}) — 내일 회차부터 반영된다")

    # 리드 DB 골격 — 없을 때만 만든다(쌓인 리드를 덮어쓰지 않는다).
    lead_status = "있음"
    if not os.path.exists(LEADS) and not a.check:
        skel = dict(LEAD_SCHEMA)
        skel["updated_at"] = now
        with open(LEADS, "w", encoding="utf-8") as f:
            json.dump(skel, f, ensure_ascii=False, indent=1)
            f.write("\n")
        lead_status = "새로 만듦"

    problems = []
    seen = set()
    for x in items:
        i = str(x.get("id") or "")
        if not i or i in seen:
            problems.append("중복/빈 id: " + (i or "(none)"))
        seen.add(i)
        if x.get("app") not in (doc.get("apps") or {}):
            problems.append(f"{i}: 알 수 없는 app {x.get('app')}")
        for k in ("title", "category", "revenue_model", "unit_price_or_commission", "daily_action"):
            if not x.get(k):
                problems.append(f"{i}: 빈 필드 {k}")
    banned = ("그린마트", "진주면사무소", "온달맛집", "구랑리", "서대구로", "장평세", "서대구로8길")
    blob = json.dumps(items, ensure_ascii=False)
    hits = [w for w in banned if w in blob]
    print(f"[TOP30 편입] 카탈로그 {len(items)}건 · 추가 {len(added)} · 이미 있음 {len(skipped)} · 리드 DB {lead_status}")
    print(f"  앱별: {doc.get('counts')}")
    print(f"  개인·실명 단어: {hits or '0건'}")
    if problems:
        for p in problems[:10]:
            print("  ✗ " + p)
        return 1
    print("  ✓ id 중복 0 · 필수 필드 충족 · 앱 매핑 정상")
    return 0


if __name__ == "__main__":
    sys.exit(main())
