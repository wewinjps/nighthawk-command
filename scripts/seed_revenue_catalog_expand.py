#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-12-17 대표 지시 #46716 — 수익 일거리 40건 추가(카탈로그 100 → 140선) + 세계(글로벌클리너) 앱 편입.

"애들 제한을 걸어둬서 일을 안하네. 풀어서 무인자동화로 수익 낼 일거리를 더더 추가해서 시켜라"

왜 이 스크립트로 넣나
  · data/revenue-100-catalog.json 은 6종 앱의 **오늘 할 일** 원본이다(daily_100_dispatcher 가 읽는다).
  · 손으로 JSON 을 고치면 id 중복·counts 불일치가 생기므로, 중복 검사·합계 재계산을 코드로 한다(멱등).
  · 확인하지 않은 요율은 쓰지 않는다 — Gumroad·itch.io·쿠팡파트너스 요율은 공식 안내를 확인한 값만 적었다.

사용
    python3 scripts/seed_revenue_catalog_expand.py            # 40건 추가(이미 있으면 건너뜀) + 합계 재계산
    python3 scripts/seed_revenue_catalog_expand.py --check    # 추가 없이 무결성만 검사
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CATALOG = os.path.join(ROOT, "data", "revenue-100-catalog.json")

SRC_GUMROAD = "gumroad.com/pricing · gumroad.com/help/article/66-gumroads-fees (2026-12-17 확인)"
SRC_ITCH = "itch.io/docs/creators/payments (2026-12-17 확인)"
SRC_COUPANG = "partners.coupang.com 자주 묻는 질문·운영정책 (2026-12-02·2026-12-17 확인)"
SRC_CLASSICS = "data/classics.json(Project Gutenberg 최근 30일 다운로드 순위) · gutenberg.org/ebooks/{gid}"

NEW = [
    # ── 대빵 AI: 명저 완역·고수익 전자책(+10) ────────────────────────────────
    {"id": "DB-21", "app": "daebbang", "category": "ebook",
     "title": "명저 완역 1차 — 『명상록』(마르쿠스 아우렐리우스) 완역+역주 전자책",
     "revenue_model": "완역 전자책 판매(PDF·EPUB)",
     "unit_price_or_commission": "₩12,900 · Gumroad $9(직판 수수료 10%+$0.50) · 크티 14.68% · Payhip 5%",
     "daily_action": "Gutenberg #2680 원문 대조 → 1장(1~2권) 완역·역주 20개 → 표지 1장 → 판매 페이지(목차·미리보기 3쪽) 초안",
     "needs_signup": "무료가입", "verify": "원문 대조표(문단 번호)·번역 저작권 표기",
     "source": SRC_CLASSICS.format(gid=2680) + " · " + SRC_GUMROAD,
     "risk": "퍼블릭 도메인 원문만 사용 · 기존 번역본 문장 인용 금지 · AI 번역 사실 표기"},
    {"id": "DB-22", "app": "daebbang", "category": "ebook",
     "title": "명저 완역 2차 — 『월든』(헨리 데이비드 소로) 완역+생활비 계산 주석",
     "revenue_model": "완역 전자책 판매(PDF·EPUB)",
     "unit_price_or_commission": "₩12,900 · Gumroad $9(직판 10%+$0.50) · 크티 14.68%",
     "daily_action": "Gutenberg #205 원문 대조 → 1장(경제) 완역 + 1845년 물가→2026년 원화 환산 표 → 표지 시안",
     "needs_signup": "무료가입", "verify": "원문 대조표·환산 근거(소비자물가지수 출처)",
     "source": SRC_CLASSICS.format(gid=205) + " · " + SRC_GUMROAD,
     "risk": "환산치는 추정임을 본문에 명시 · 퍼블릭 도메인 원문만"},
    {"id": "DB-23", "app": "daebbang", "category": "ebook",
     "title": "명저 완역 3차 — 『생각하는 대로』(제임스 앨런) 완역+30일 실천 워크시트",
     "revenue_model": "완역 전자책+워크시트 묶음 판매",
     "unit_price_or_commission": "₩7,900(단권) / ₩12,900(워크시트 묶음) · Gumroad $6~$9",
     "daily_action": "Gutenberg #4507 원문 완역(짧은 책 — 하루 완역 가능) → 워크시트 3장 → 판매 문구 작성",
     "needs_signup": "무료가입", "verify": "쪽수·글자수(전자책 게이트 24쪽·15,000자)",
     "source": SRC_CLASSICS.format(gid=4507) + " · scripts/ebook_gate.py 기준(2026-12-16)",
     "risk": "자기계발 표현 중 수익 보장·효과 단정 금지"},
    {"id": "DB-24", "app": "daebbang", "category": "ebook",
     "title": "명저 완역 3권 번들 — 『명상록·월든·생각하는 대로』 묶음 상품",
     "revenue_model": "번들 판매(객단가 상승)",
     "unit_price_or_commission": "₩29,000(3권) · Gumroad $21(직판 10%+$0.50)",
     "daily_action": "3권 표지 통일 → 번들 전용 판매 페이지(구성·미리보기·FAQ) → 크티·Gumroad 등록",
     "needs_signup": "무료가입", "verify": "묶음 구성·가격이 단권 합계보다 낮은지 확인",
     "source": SRC_GUMROAD,
     "risk": "단권과 중복 등록 시 구성·가격 차이를 페이지에 명시"},
    {"id": "DB-25", "app": "daebbang", "category": "template",
     "title": "가계부 노션 템플릿 — 고정비·변동비·저축 3칸 구조",
     "revenue_model": "템플릿 판매(복제 링크)",
     "unit_price_or_commission": "₩9,900 · Payhip 5% · 크티 14.68%",
     "daily_action": "노션 DB 3개(고정비·변동비·저축) + 월 요약 뷰 → 복제 링크 + 사용법 1장",
     "needs_signup": "무료가입", "verify": "복제 링크 실제 열림·수식 오류 0건",
     "source": "notion.so 무료 플랜 · payhip.com/pricing (2026-12 확인)",
     "risk": "금융 자문 아님 고지 1줄"},
    {"id": "DB-26", "app": "daebbang", "category": "template",
     "title": "공모전·지원사업 사업계획서 템플릿(배점표 대응형)",
     "revenue_model": "템플릿 판매 + 크몽 외주 유입",
     "unit_price_or_commission": "₩19,000 · 크몽 외주 1건 ₩150,000~",
     "daily_action": "평가항목(문제정의·차별성·실행계획·예산·기대효과) 5단 구조 문서 + 작성 예시 1개",
     "needs_signup": "무료가입", "verify": "실제 공고 요강 1건과 항목 1:1 대조",
     "source": "공공기관 공모 요강 공통 항목 구조(K-Startup·지자체 공고 2026 확인)",
     "risk": "특정 공고 전용이 아닌 범용임을 명시"},
    {"id": "DB-27", "app": "daebbang", "category": "calculator",
     "title": "대출 갈아타기 손익분기 계산 워크시트(엑셀·구글시트)",
     "revenue_model": "워크시트 판매 + 계산기 웹툴 유입",
     "unit_price_or_commission": "₩4,900 · Gumroad $4",
     "daily_action": "금리차·중도상환수수료·잔여기간 입력 → 손익분기 개월 자동 계산 시트 제작",
     "needs_signup": "무료가입", "verify": "예시 3건 손계산과 시트 결과 일치",
     "source": "금융감독원 대출 상품 공시 항목 구조(금리·수수료)",
     "risk": "특정 상품 권유 0건 · 계산 결과는 참고용 고지"},
    {"id": "DB-28", "app": "daebbang", "category": "pod",
     "title": "명저 문장 엽서·포스터(POD) — 자체 번역 문장 12종",
     "revenue_model": "POD 판매(주문생산)",
     "unit_price_or_commission": "엽서 세트 ₩12,000 · 포스터 ₩18,000 · 마플샵 수수료 별도",
     "daily_action": "완역 문장 12개 선별 → 카드 12장 시안(자체 폰트·자체 배경) → 마플샵 등록",
     "needs_signup": "무료가입", "verify": "상표·타인 이미지 0건 · 인쇄 해상도 300dpi",
     "source": "marpple.com 파트너 안내 · 자체 번역문(퍼블릭 도메인 원문)",
     "risk": "원저자 이름 표기 방식 확인 · 유명 문구 상표 침해 0건"},
    {"id": "DB-29", "app": "daebbang", "category": "prompt_pack",
     "title": "전자책 제작 프롬프트 30종 팩(목차·사례·표·FAQ 생성)",
     "revenue_model": "프롬프트 팩 판매",
     "unit_price_or_commission": "₩9,900 · PromptBase·Gumroad $9",
     "daily_action": "프롬프트 30종 정리(입력·출력 예시 1개씩) → 샘플 3개로 결과물 캡처 → 등록",
     "needs_signup": "무료가입", "verify": "샘플 결과물 직접 생성분만 사용",
     "source": SRC_GUMROAD + " · promptbase.com",
     "risk": "타인 프롬프트 복제 0건"},
    {"id": "DB-30", "app": "daebbang", "category": "service",
     "title": "전자책 표지+내지 편집 대행 상품(크몽)",
     "revenue_model": "외주 판매",
     "unit_price_or_commission": "₩80,000~₩250,000 · 크몽 수수료 별도",
     "daily_action": "작업 범위·납기·수정 횟수 확정 → 포트폴리오 3장(자체 제작물) → 크몽 등록",
     "needs_signup": "무료가입", "verify": "샘플 3건이 자체 제작인지 확인(타인 저작물 금지)",
     "source": "kmong.com 판매 가이드 · 자체 제작 샘플",
     "risk": "저작권 귀속·2차 사용 조항 명시"},

    # ── 믿음 AI: 블로그·SEO·제휴(+8) ────────────────────────────────────────
    {"id": "FA-21", "app": "faith", "category": "seo_review",
     "title": "『명상록』 완역 전자책 소개 + 구매 동선 글(티스토리)",
     "revenue_model": "검색 유입 → 전자책 판매",
     "unit_price_or_commission": "전자책 ₩12,900 · 애드센스 별도",
     "daily_action": "본문 2,000자(누구에게·구성·미리보기·역주 예시) + 구매 링크 3개 + 목차 표",
     "needs_signup": "무료가입", "verify": "링크 3개 실제 200 응답",
     "source": "자체 상품 · tistory.com 무료 개설",
     "risk": "구매 링크는 자체 상품만 · 대가성 고지"},
    {"id": "FA-22", "app": "faith", "category": "web_tool",
     "title": "무료 웹툴 — 대출 이자·중도상환수수료 계산기",
     "revenue_model": "웹툴 트래픽 → 전자책·제휴",
     "unit_price_or_commission": "0원 도구 · 하단 상품 링크",
     "daily_action": "단일 HTML 계산기(원리금균등·만기일시) → GitHub Pages 배포 → 블로그 3곳에 링크",
     "needs_signup": "없음", "verify": "라이브 URL 200 · 예시 3건 계산 일치",
     "source": "github.com/wewinjps/moneytools (자체)",
     "risk": "투자·대출 권유 문구 0건"},
    {"id": "FA-23", "app": "faith", "category": "seo_review",
     "title": "쿠팡파트너스 비교 글 — 겨울 가전 3종 실사용 기준표",
     "revenue_model": "쿠팡파트너스 3%(상품별 예외)",
     "unit_price_or_commission": "결제금액 3% · 24시간 실적 · 최소지급 ₩10,000 · 월 3,000만원 한도",
     "daily_action": "비교표(용량·소비전력·가격대) + 제휴 링크 3개 + 대가성 문구 상단 고정",
     "needs_signup": "승인심사", "verify": "파트너스 승인 상태·링크 추적 확인",
     "source": SRC_COUPANG,
     "risk": "체험하지 않은 후기 금지 · 최저가 단정 금지 · 대가성 문구 필수"},
    {"id": "FA-24", "app": "faith", "category": "newsletter",
     "title": "영문 Substack 뉴스레터 — '고전 한 문단, 오늘의 적용' 주 2회",
     "revenue_model": "구독 유입 → 전자책·제휴",
     "unit_price_or_commission": "무료 발행 · 유료 구독은 Stripe 정산 국가 확인 뒤",
     "daily_action": "1편(영문 900단어) 작성 → 캐노니컬 규칙 준수 → 발행",
     "needs_signup": "무료가입", "verify": "발행 URL · 한글 비율 0%",
     "source": "substack.com 무료 발행 정책",
     "risk": "유료 구독은 정산 수단 확인 전 개설 금지"},
    {"id": "FA-25", "app": "faith", "category": "niche_site",
     "title": "니치 사이트 — 퍼블릭 도메인 명저 목록·완역 진행 현황 페이지",
     "revenue_model": "검색 유입 → 전자책 판매·애드센스",
     "unit_price_or_commission": "0원 제작 · 애드센스 승인 별도",
     "daily_action": "명저 10권 표(Gutenberg 링크·완역 상태·판매 링크) → 단일 HTML 배포",
     "needs_signup": "없음", "verify": "모든 링크 200 · 저작권 상태(PD) 표기",
     "source": "gutenberg.org/ebooks (퍼블릭 도메인 확인)",
     "risk": "번역본 무단 게시 금지 — 자체 번역분만"},
    {"id": "FA-26", "app": "faith", "category": "lead_magnet",
     "title": "무료 체크리스트 PDF — '연말정산 12월 준비 20항목'",
     "revenue_model": "이메일·구독 유입 → 상품 판매",
     "unit_price_or_commission": "0원 배포 · 전자책 ₩9,900 연결",
     "daily_action": "체크리스트 20항목(□) → A4 2쪽 PDF → 블로그·뉴스레터에 배포 링크",
     "needs_signup": "없음", "verify": "PDF 열림·항목 20개",
     "source": "국세청 연말정산 안내 항목 구조",
     "risk": "세액 계산 단정 금지 · 안내 링크 병기"},
    {"id": "FA-27", "app": "faith", "category": "diagnosis",
     "title": "블로그 제휴 수익 진단 툴(광고 위치·링크·고지 점검)",
     "revenue_model": "무료 진단 → 컨설팅·템플릿 판매",
     "unit_price_or_commission": "진단 0원 · 템플릿 ₩9,900",
     "daily_action": "점검 12항목 체크리스트 → 입력 폼 1개 → 결과 리포트 문구 작성",
     "needs_signup": "없음", "verify": "점검 항목이 실제 정책(공정위 고지)과 일치",
     "source": "공정위 추천·보증 심사지침 요지",
     "risk": "수익 보장 표현 0건"},
    {"id": "FA-28", "app": "faith", "category": "web_tool",
     "title": "무료 웹툴 — 전자책 판매 마진 계산기(수수료 비교)",
     "revenue_model": "웹툴 유입 → 전자책·템플릿 판매",
     "unit_price_or_commission": "0원 · 하단 상품 링크",
     "daily_action": "플랫폼 4곳(크티·Payhip·Gumroad·itch) 수수료 입력 → 실수령 계산 → 배포",
     "needs_signup": "없음", "verify": "요율 출처 표기(확인일 포함)",
     "source": "각 플랫폼 요율 안내(2026-12-17 확인) · " + SRC_GUMROAD + " · " + SRC_ITCH,
     "risk": "요율 변동 가능 고지"},

    # ── 나이트호크: 숏폼·쿠팡·유튜브(+8) ─────────────────────────────────────
    {"id": "NH-21", "app": "nighthawk", "category": "shorts",
     "title": "숏폼 시리즈 1화 — 『명상록』 45초(마음백과 채널 규격)",
     "revenue_model": "숏폼 조회 → 전자책 링크",
     "unit_price_or_commission": "YPP: 구독 500+숏츠 300만뷰(광고는 1,000구독+1,000만뷰)",
     "daily_action": "대본 16줄 → 자체 폰트 자막·실사 배경 → 1080×1920 mp4 → 검수(글자 픽셀·오디오)",
     "needs_signup": "없음", "verify": "글자 렌더 픽셀 검사·오디오 무음 아님",
     "source": "youtube.com 파트너 프로그램 요건 · scripts/yt_channels.py 검증",
     "risk": "기계식 TTS 금지 · 자체 작곡/라이선스 음원만"},
    {"id": "NH-22", "app": "nighthawk", "category": "shorts",
     "title": "숏폼 시리즈 2화 — 『월든』 '하루 4시간이면 충분하다' 30초",
     "revenue_model": "숏폼 조회 → 전자책 링크",
     "unit_price_or_commission": "동일(채널 성장 단계)",
     "daily_action": "핵심 문장 1개 → 3장면 구성 → 자막·내레이션 → 업로드 예약",
     "needs_signup": "없음", "verify": "길이 30~60초·해상도·자막 정합",
     "source": "scripts/yt_channels.py · 자체 제작",
     "risk": "원문 인용 범위 준수(PD 원문)"},
    {"id": "NH-23", "app": "nighthawk", "category": "coupang",
     "title": "인스타 릴스 — 겨울 실내 가전 1위 구성(쿠팡 제휴)",
     "revenue_model": "쿠팡파트너스 3%(상품별 예외)",
     "unit_price_or_commission": "결제금액 3% · 최소지급 ₩10,000 · 익익월 15일 지급",
     "daily_action": "15초 릴스 1편 + 캡션(대가성 문구 첫 줄) + 리틀리 링크 연결",
     "needs_signup": "승인심사", "verify": "제휴 링크 추적·대가성 문구 노출",
     "source": SRC_COUPANG + " · litt.ly/moneyarchivelab(자체 링크허브)",
     "risk": "같은 캡션·해시태그 반복 금지 · 하루 1~2건 상한"},
    {"id": "NH-24", "app": "nighthawk", "category": "affiliate_global",
     "title": "아마존 어소시에이트 — 영문 리뷰 글 링크 배치(1편)",
     "revenue_model": "아마존 어소시에이트 소개료(카테고리별)",
     "unit_price_or_commission": "카테고리별 3~10%대 · 요율은 어소시에이트 센터 확인",
     "daily_action": "영문 리뷰 1편(1,200단어) → 링크 1개 표 아래 배치 → 고지 1줄 → 24시간 뒤 클릭 확인",
     "needs_signup": "승인심사", "verify": "링크 클릭 리포트·게시 URL",
     "source": "affiliate-program.amazon.com 운영 정책",
     "risk": "가격·재고 직접 기재 금지 · 이메일·PDF 배포 금지"},
    {"id": "NH-25", "app": "nighthawk", "category": "affiliate_kr",
     "title": "링크프라이스 캠페인 1곳 지원 + 블로그 동선 연결",
     "revenue_model": "CPA/CPC 제휴",
     "unit_price_or_commission": "캠페인별 상이 · 정산 2개월",
     "daily_action": "가입 가능 캠페인 3곳 확인 → 1곳 지원 → 승인 시 글 1편에 링크 배치",
     "needs_signup": "승인심사", "verify": "캠페인 승인 상태·금지 매체 여부",
     "source": "linkprice.com 약관·고객센터",
     "risk": "대가성 고지 · 금지 매체 확인"},
    {"id": "NH-26", "app": "nighthawk", "category": "social_card",
     "title": "핀터레스트 카드 4장 — '고전 한 문장' 시리즈",
     "revenue_model": "핀 유입 → 전자책 판매",
     "unit_price_or_commission": "0원 · 유입당 상품 링크",
     "daily_action": "정사각 카드 4장(1000×1500) → 연결 URL 200 확인 → 핀 등록",
     "needs_signup": "없음", "verify": "연결 URL 200·이미지 자체 제작",
     "source": "pinterest.com 비즈니스 무료 · 자체 디자인",
     "risk": "하루 4장 이내 · 같은 이미지 반복 금지"},
    {"id": "NH-27", "app": "nighthawk", "category": "newsletter_push",
     "title": "스레드·X 카드뉴스 3장 — 전자책 출시 알림",
     "revenue_model": "SNS 유입 → 전자책 판매",
     "unit_price_or_commission": "0원 · 채널당 1일 2~4건 상한",
     "daily_action": "문구 3종(각 220자 이내) → 이미지 1장씩 → 스레드·X 게시",
     "needs_signup": "없음", "verify": "게시 URL·중복 문구 0건",
     "source": "자체 계정 운영 규칙(data/platform-rate-guard.json)",
     "risk": "동일 문구 반복 금지 · 대가성 고지"},
    {"id": "NH-28", "app": "nighthawk", "category": "longform",
     "title": "해피트리Music 1시간 앰비언트 롱폼 1편(자체 작곡)",
     "revenue_model": "유튜브 광고 수익",
     "unit_price_or_commission": "채널당 1일 1편 · 광고 수익은 시청 시간에 연동",
     "daily_action": "자체 작곡 트랙 6개 → 1시간 믹스 → 파형·썸네일 → 업로드",
     "needs_signup": "없음", "verify": "음원 자체 창작·무음 구간 0",
     "source": "scripts/bgm_library.py(자체 작곡) · YouTube 오디오 정책",
     "risk": "타인 음원·샘플 라이선스 0건"},

    # ── 새벽엔진: 바운티·그랜트·외주(+4) ─────────────────────────────────────
    {"id": "DW-16", "app": "dawn", "category": "bounty",
     "title": "오픈소스 바운티 1건 — 문서·테스트 개선(Algora)",
     "revenue_model": "바운티 현상금",
     "unit_price_or_commission": "건별 $50~$500대 · 저장소별 상이",
     "daily_action": "열린 바운티 3건 확인 → 라이선스·CLA 확인 → 1건 지원(수정 PR 초안)",
     "needs_signup": "무료가입", "verify": "저장소 라이선스·바운티 조건 원문",
     "source": "algora.io · 대상 저장소 라이선스",
     "risk": "동시 다중 수주 금지 · 라이선스 위반 코드 금지"},
    {"id": "DW-17", "app": "dawn", "category": "grant",
     "title": "글로벌 마이크로 그랜트 1건 — 지원서 초안(영문)",
     "revenue_model": "그랜트 수주",
     "unit_price_or_commission": "건별 $500~$5,000대 · 재단별 상이",
     "daily_action": "마감 임박 그랜트 3건 요강 확인 → 자격 1:1 대조 → 1건 지원서 초안(대표 승인 대기)",
     "needs_signup": "없음", "verify": "요강 원문·마감·권리 조항",
     "source": "공개 그랜트 목록(재단 홈페이지 원문)",
     "risk": "확인 안 된 금액·마감 기재 금지 · 승인 전 제출 금지"},
    {"id": "DW-18", "app": "dawn", "category": "b2b_outreach",
     "title": "크몽 외주 상품 1건 등록 — 'AI 전자책 제작 패키지'",
     "revenue_model": "외주 판매",
     "unit_price_or_commission": "₩150,000~₩400,000 · 크몽 수수료 별도",
     "daily_action": "작업 범위·납기·수정 3회 확정 → 포트폴리오 3장 → 등록 폼 제출",
     "needs_signup": "무료가입", "verify": "샘플이 자체 제작인지·금지 표현 0건",
     "source": "kmong.com 판매 가이드",
     "risk": "1위·최저가·무제한 표현 금지"},
    {"id": "DW-19", "app": "dawn", "category": "open_source",
     "title": "자체 도구 1개 오픈소스 공개 — 계산기·검증기(MIT)",
     "revenue_model": "평판·유입 → 외주·후원",
     "unit_price_or_commission": "0원 · GitHub Sponsors는 심사 뒤",
     "daily_action": "저장소 정리(README·라이선스·예시) → 공개 → 릴리스 노트",
     "needs_signup": "없음", "verify": "라이선스 파일·비밀키 0건(스캔)",
     "source": "github.com 무료 공개 저장소",
     "risk": "회사·고객 코드 포함 금지 · 비밀키 스캔 후 공개"},

    # ── 캡틴 AI: 상용화 유입(+3) ────────────────────────────────────────────
    {"id": "CP-16", "app": "captain", "category": "directory",
     "title": "AI 툴 디렉터리 3곳 무료 등록(영문 설명·스크린샷)",
     "revenue_model": "상용화 유입(체험 → 유료 전환)",
     "unit_price_or_commission": "등록 0원 · 유료 팩 $9.99~(Gumroad)",
     "daily_action": "등록 폼 3곳 작성(한 줄 소개·카테고리·스크린샷 3장) → 제출 → 승인 상태 기록",
     "needs_signup": "무료가입", "verify": "등록 URL·승인 상태",
     "source": "각 디렉터리 무료 제출 정책(확인된 곳만)",
     "risk": "허위 기능 소개 금지 · 실제 동작 화면만"},
    {"id": "CP-17", "app": "captain", "category": "demo_video",
     "title": "90초 데모 영상 — 실제 작업 1건을 처음부터 끝까지",
     "revenue_model": "상용화 유입",
     "unit_price_or_commission": "제작 0원 · 판매 페이지 전환율 개선",
     "daily_action": "화면 녹화(가짜 데이터 0건) → 자막 → 세로·가로 2본 → 사이트·유튜브 게시",
     "needs_signup": "없음", "verify": "실제 동작 화면·무음 0",
     "source": "자체 앱 화면",
     "risk": "개인정보·실명 화면 노출 0건"},
    {"id": "CP-18", "app": "captain", "category": "trial_pack",
     "title": "5일 체험팩 온보딩 메일 3통 문안(가입자 대상)",
     "revenue_model": "체험 → 유료 전환",
     "unit_price_or_commission": "Starter $19.99/월(300크레딧) · Pro $49.99/월",
     "daily_action": "1일차·3일차·5일차 문안 작성 → 실제 기능 1개씩 안내 → 발송은 대표 승인 뒤",
     "needs_signup": "없음", "verify": "문안에 실제 기능만 기재",
     "source": "captain-command 요금제 페이지(자체)",
     "risk": "가입자 외 발송 금지 · 수신 동의 확인"},

    # ── 돈줄스캐너: 비권유 데이터 카드(+2) ──────────────────────────────────
    {"id": "DJ-11", "app": "donjul", "category": "rate_trend",
     "title": "금리 추이 카드 — 기준금리·예금·대출 금리 주간 표",
     "revenue_model": "웹 유입 → 제휴(금융 비교)",
     "unit_price_or_commission": "0원 · 제휴 CPA는 승인 뒤",
     "daily_action": "공개 통계(한국은행·금융위 공시) 표 1개 + 주간 변화량 → 카드 발행",
     "needs_signup": "없음", "verify": "출처·기준일 표기",
     "source": "한국은행 경제통계시스템 · 금융위원회 공시",
     "risk": "매수·매도·목표가·전망 표현 0건"},
    {"id": "DJ-12", "app": "donjul", "category": "deposit_compare",
     "title": "예·적금 금리 비교 표 — 공시 기준 상위 10개",
     "revenue_model": "비교 페이지 유입 → 제휴",
     "unit_price_or_commission": "0원 · 제휴 승인 뒤 CPA",
     "daily_action": "금융감독원 공시에서 상품 10개 추출 → 기간·금리·우대조건 표 → 페이지 갱신",
     "needs_signup": "없음", "verify": "공시 원문 링크·기준일",
     "source": "금융감독원 금융상품통합비교공시",
     "risk": "권유·추천 표현 0건 · 우대조건 누락 금지"},

    # ── 세계(글로벌클리너): 글로벌 0원 수익(+5) ─────────────────────────────
    {"id": "WD-01", "app": "world", "category": "affiliate_global",
     "title": "글로벌 제휴 프로그램 2곳 지원(Payhip·Gumroad 추천 프로그램)",
     "revenue_model": "추천 수수료",
     "unit_price_or_commission": "프로그램별 상이 · 정산 조건 확인",
     "daily_action": "자격 요건 확인 → 2곳 지원 → 승인 시 링크 배치 위치 확정",
     "needs_signup": "승인심사", "verify": "프로그램 약관·지급 조건 원문",
     "source": "payhip.com · gumroad.com 추천 프로그램 안내",
     "risk": "셀프레퍼럴 금지 · 대가성 고지"},
    {"id": "WD-02", "app": "world", "category": "landing",
     "title": "영문 1페이지 랜딩 — 퍼블릭 도메인 명저 완역 구독",
     "revenue_model": "구독·단건 판매 유입",
     "unit_price_or_commission": "$9 단건 · $29 번들",
     "daily_action": "영문 카피(헤드라인·구성·FAQ) → 결제 링크(Gumroad) 연결 → 라이브 확인",
     "needs_signup": "없음", "verify": "라이브 URL·결제 링크 실제 연결",
     "source": SRC_GUMROAD,
     "risk": "환불·세금 정책 문구(Gumroad MoR) 표기"},
    {"id": "WD-03", "app": "world", "category": "community",
     "title": "Reddit·Quora 답변 유입 — 고전 읽기 질문 3건",
     "revenue_model": "유입 → 전자책·구독",
     "unit_price_or_commission": "0원",
     "daily_action": "질문 3건 선정(자기홍보 규정 확인) → 답변 1건 작성 → 링크는 규정 허용 시만",
     "needs_signup": "무료가입", "verify": "서브레딧 규정 해당 항목 캡처",
     "source": "reddit.com 각 서브레딧 규칙 · quora.com 정책",
     "risk": "스팸성 도배 금지 · 규정 위반 시 링크 없이 답변만"},
    {"id": "WD-04", "app": "world", "category": "asset",
     "title": "itch.io 무료 에셋 1세트 배포(자체 제작 폰트·패턴) + 후원 링크",
     "revenue_model": "후원·유료 에셋 유입",
     "unit_price_or_commission": "무료 배포 · 후원 자율(itch 수수료 슬라이더 0~100%, 기본 10%)",
     "daily_action": "에셋 1세트(사용 허가 명시) → 페이지 작성 → 배포",
     "needs_signup": "무료가입", "verify": "라이선스 표기·파일 무결성",
     "source": SRC_ITCH,
     "risk": "타인 폰트·이미지 포함 금지"},
    {"id": "WD-05", "app": "world", "category": "integration",
     "title": "Payhip·Gumroad·itch 3채널 상품 동기화 점검(가격·재고·링크)",
     "revenue_model": "채널 확장(매출 누수 방지)",
     "unit_price_or_commission": "채널별 수수료 상이(위 요율 참조)",
     "daily_action": "3채널 상품 목록 대조 → 가격·구성 불일치 0건으로 정리 → 링크 점검표 기록",
     "needs_signup": "없음", "verify": "3채널 상품 URL·가격 일치",
     "source": SRC_GUMROAD + " · " + SRC_ITCH + " · payhip.com/pricing",
     "risk": "중복 등록 시 구성 차이 명시"},
]

APP_META = {
    "world": {
        "name": "세계(글로벌클리너)", "emoji": "🌍", "daily": 3,
        "role": "글로벌 달러 채널·제휴·랜딩·무료 배포",
        "sites": ["Gumroad", "Payhip", "itch.io", "Reddit", "Quora", "Substack"],
        "count": 5,
    },
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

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
            row["app_name"] = (APP_META.get(it["app"]) or {}).get("name") or \
                (doc.get("apps", {}).get(it["app"]) or {}).get("name", it["app"])
            items.append(row)
            ids.add(it["id"])
            added.append(it["id"])

        apps = doc.setdefault("apps", {})
        for key, meta in APP_META.items():
            apps.setdefault(key, dict(meta))
        counts = {}
        for x in items:
            counts[x["app"]] = counts.get(x["app"], 0) + 1
        for key, meta in apps.items():
            meta["count"] = counts.get(key, 0)
        doc["counts"] = counts
        doc["total"] = len(items)
        doc["version"] = "2026-12-17"
        doc["basis"] = (doc.get("basis", "") + " · 2026-12-17 #46716 \"애들 제한을 걸어둬서 일을 안하네. "
                        "풀어서 무인자동화로 수익 낼 일거리를 더더 추가해서 시켜라\" → 40건 추가·세계 앱 편입")
        rules = doc.setdefault("rules", [])
        add_rule = ("2026-12-17 #46716 — 제한 해제: 분야당 하루 30건·총 120건(field_budget), "
                    "일반 7개 카테고리 전부 가동. 새 일거리는 100점 게이트를 통과할 수 있는 실전형만 넣는다(빈 카드 금지).")
        if add_rule not in rules:
            rules.append(add_rule)
        tmp = CATALOG + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, CATALOG)

    # 무결성
    problems = []
    seen = set()
    for x in items:
        i = str(x.get("id") or "")
        if not i or i in seen:
            problems.append("중복/빈 id: " + (i or "(none)"))
        seen.add(i)
        if x.get("app") not in (doc.get("apps") or {}):
            problems.append(f"{i}: 알 수 없는 app {x.get('app')}")
    personal = [w for w in ("그린마트", "진주면사무소", "온달맛집", "구랑리", "서대구로", "장평세") if
                any(w in json.dumps(x, ensure_ascii=False) for x in items)]
    print(f"[카탈로그] 총 {len(items)}건 · 추가 {len(added)} · 이미 있음 {len(skipped)}")
    print(f"  앱별: {doc.get('counts')}")
    print(f"  금지어(개인·실명): {personal or '0건'}")
    if problems:
        for p in problems[:10]:
            print("  ✗ " + p)
        return 1
    print("  ✓ id 중복 0 · 앱 매핑 정상")
    return 0


if __name__ == "__main__":
    sys.exit(main())
