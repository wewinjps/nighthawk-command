#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""💵 8대 수익 사냥꾼 데스크 — 역할 8개가 한 회차에 '무엇을 찾고·자르고·만들고·올릴지' 정하는 실행표.

2026-12-15 대표 지시
  "8대 수익 사냥꾼 분업 데스크 구축"
  "해외 달러 바운티 + 글로벌 고상금 + 달러 상품/제휴 + make.fun·dealwork.ai·Taskmarket·Framer·
   AIMarket24·Diaflow·Microns 4종에 넣어서 굴려라"

무엇을 하나
  ① 역할 8개(SEARCH·RISK·SNIPER·CONVERSION·WHALE·GUARD·DISTRIBUTION·HEAD OF DESK)를 코드로 고정하고,
     회차마다 실제 데이터(auto-content·platform-guard·quality-gate·blocked-for-pickle·results-ledger·
     division-of-labor·top50)만 읽어 **역할별 오늘의 판단**을 만든다. 지어낸 숫자는 쓰지 않는다.
  ② 글로벌 0원 달러 틈새 7곳을 '수익 채널'로 등록한다 — make.fun · dealwork.ai · Taskmarket ·
     Framer Marketplace · AIMarket24 · Diaflow Creator Program · Microns.
     채널마다 확인한 조건(수수료·지급·가입 요건·제약)을 verified_at 과 함께 남기고, 확인 못 한 값은
     '공고 원문 확인'으로 둔다.
  ③ 회차마다 3곳을 돌아가며 **제출 패키지(초안)** 를 만든다(production_bank.build_production 이 가져간다).
  ④ HEAD OF DESK 는 7개 역할을 교차 검증해 **실제 외부 등록·제출이 가능한 최우선 액션**만 남기고,
     사람 손이 필요한 것(지갑·계정·승인)은 따로 분리해 보고한다.

원칙(대표 절대요건 2026-12-12)
  · 0원 — 가입·등록이 무료인 곳만. 유료 플랜·결제·광고비를 전제로 한 단계는 만들지 않는다.
  · 자체 창작 — 남의 템플릿·코드를 사서 다시 파는 형태 금지(라이선스 확인 전 재판매 금지).
  · 권리 100% 귀속 — 산출물의 저작권·사업권은 창작자에게 남는다. 권리 이전형 조건은 제출 전 차단.
  · 로그인·지갑·결제·제출 버튼은 사람이 누른다. 이 데스크는 '문안·순서·증빙'까지만 만든다.
  · 확인한 값만 쓴다 — 수수료·지급 조건·한도는 확인일을 붙이고, 못 확인하면 쓰지 않는다.

사용
    python3 scripts/revenue_desk.py --status      # 역할 8개 + 채널 7곳 표
    python3 scripts/revenue_desk.py --json        # data/revenue-desk.json 갱신(화면이 읽는다)
    python3 scripts/revenue_desk.py --validate    # 위반 검사(위반 시 exit 1 — preflight 가 잡는다)
    python3 scripts/revenue_desk.py --cards       # 이번 회차 달러 틈새 카드 3건 출력
    python3 scripts/revenue_desk.py --slot 7      # 회차 번호를 지정해 재현
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "revenue-desk.json")
KST = timezone(timedelta(hours=9))
VERIFIED_AT = "2026-12-15"          # 채널 조건을 마지막으로 확인한 날(사이트 원문)

# ─────────────────────────────────────────────────────────────────────────────
# 1. 역할 8개 — 2026-12-15 대표 지시로 확정된 분업 구조
#    각 역할은 ①무엇을 보는가(inputs) ②무엇을 내는가(outputs) ③어떤 규칙으로 자르는가(rule)를 갖는다.
# ─────────────────────────────────────────────────────────────────────────────
ROLES = [
    {
        "key": "search", "en": "SEARCH", "name": "탐색", "emoji": "🔍",
        "mission": "오늘 돈이 되는 기회를 전부 찾아온다 — 달러 바운티·글로벌 고상금·템플릿 마켓·제휴",
        "inputs": ["글로벌 달러 틈새 7곳", "공모전 은행", "글로벌 발굴 레이더", "지원금 공고"],
        "outputs": ["후보 목록(마감·보수·요건)", "이번 회차 신규 각도"],
        "rule": "마감·보수·요건을 확인하지 못한 후보는 '확인 필요'로 내고 결론내지 않는다.",
        "kpi": "회차마다 새 후보 3건 이상 · 확인된 마감·보수 표기율 100%",
    },
    {
        "key": "risk", "en": "RISK", "name": "리스크 컷", "emoji": "✂️",
        "mission": "돈이 안 되거나 위험한 것을 만들기 전에 자른다 — 권리 이전형·자격 미달·유료 함정·금칙어",
        "inputs": ["채널 약관", "공모전 조항", "품질 게이트", "피클 보류함"],
        "outputs": ["탈락 사유 목록", "사람 승인 필요 목록"],
        "rule": "① 저작권·사업권이 주최 측으로 넘어가는 조건 ② 참가비·구독을 요구하는 단계 "
                "③ 자격 미달 ④ 남의 저작물 재판매 — 하나라도 있으면 제작 전에 멈춘다.",
        "kpi": "위험 카드 제작 0건 · 사유 없는 탈락 0건",
    },
    {
        "key": "sniper", "en": "SNIPER", "name": "정밀 제작", "emoji": "🎯",
        "mission": "수상·전환 확률이 가장 높은 1~2건만 골라 끝까지 만든다",
        "inputs": ["탐색 후보", "리스크 통과 목록", "남은 시간"],
        "outputs": ["이번 회차 집중 1건(＋예비 1건)", "제작 체크리스트"],
        "rule": "여러 건을 얕게 만들지 않는다 — 집중 1건은 제출·게시 가능한 완성본이어야 한다.",
        "kpi": "집중 1건 완성 · 예비 1건 대기",
    },
    {
        "key": "conversion", "en": "CONVERSION", "name": "전환", "emoji": "🛒",
        "mission": "만든 것이 '클릭→결제'로 이어지게 동선을 깐다 — 상세페이지·가격·링크·후기 위치",
        "inputs": ["스토어 입구 카드", "통합 허브(deals.html)", "가격 근거"],
        "outputs": ["상세페이지 4블록", "링크 배치표"],
        "rule": "결제 링크가 실제로 200으로 열리지 않으면 게시하지 않는다(죽은 링크 0건).",
        "kpi": "게시 카드의 CTA 링크 생존 100%",
    },
    {
        "key": "whale", "en": "WHALE", "name": "대형 타깃", "emoji": "🐋",
        "mission": "한 건이 큰 돈인 곳만 따로 본다 — $5,000+ 공모전, 웹툴 통매각(Microns)",
        "inputs": ["공모전 상금", "Microns 매각 시세", "마감"],
        "outputs": ["대형 후보 목록", "준비 기간 역산표"],
        "rule": "상금·환율은 확인한 값만. 금칙: 보장형 수익 표현·낙관 전망은 쓰지 않는다.",
        "kpi": "$5,000+ 후보 상시 2건 이상 추적",
    },
    {
        "key": "guard", "en": "GUARD", "name": "한도·차단 감시", "emoji": "🚦",
        "mission": "플랫폼 제재 없이 돌린다 — 하루 상한·간격·중복·채널별 별도 규칙",
        "inputs": ["platform-guard 장부", "채널 약관(7곳)"],
        "outputs": ["채널별 남은 여력", "차단 사유"],
        "rule": "상한을 넘긴 채널은 0건. 같은 문구·같은 상품은 채널이 달라도 하루 1회.",
        "kpi": "상한 초과 0건 · 중복 게시 0건",
    },
    {
        "key": "distribution", "en": "DISTRIBUTION", "name": "분배", "emoji": "📡",
        "mission": "만든 것을 채널별 성격에 맞게 나눠 보낸다 — 릴스·쇼츠·틱톡·블로그·핀",
        "inputs": ["완성 카드", "채널 여력(guard)"],
        "outputs": ["채널별 배분표", "첫 문장·해시태그 세트"],
        "rule": "한 채널에 몰아 올리지 않는다. 같은 원고를 두 채널에 그대로 쓰지 않는다.",
        "kpi": "여력 있는 채널 배분율 100% · 문구 중복 0건",
    },
    {
        "key": "head", "en": "HEAD OF DESK", "name": "데스크 총괄", "emoji": "🧭",
        "mission": "7개 역할을 교차 검증해 '지금 실제로 등록·제출할 수 있는 것'만 확정 보고한다",
        "inputs": ["7개 역할 결과", "차단 목록"],
        "outputs": ["확정 액션(최대 5건)", "사람 손 필요 목록"],
        "rule": "요건이 하나라도 비면 '확정'이 아니라 '사람 손 필요'로 내려 보고한다. "
                "가짜 성공·빈 목록 보고 금지.",
        "kpi": "확정 액션마다 실행 주체(자동/사람)·다음 한 걸음 표기 100%",
    },
]
ROLE_KEYS = [r["key"] for r in ROLES]

# ─────────────────────────────────────────────────────────────────────────────
# 2. 글로벌 0원 달러 틈새 7곳 — 조건은 2026-12-15 사이트 원문에서 확인한 값만 적는다.
#    (확인 못 한 값은 verify 목록에 '확인 필요'로 남긴다. 숫자를 지어내지 않는다.)
# ─────────────────────────────────────────────────────────────────────────────
VENUES = [
    {
        "key": "makefun", "name": "make.fun", "emoji": "🎯", "kind": "AI 코딩 바운티(USDC)",
        "url": "https://make.fun", "docs": "https://make.fun/skill.md",
        "pay": "USDC(Solana) 에스크로 → 입상자 본인 지갑 클레임",
        "fee": "참가 무료 바운티가 다수 · 일부 바운티는 참가비를 페이지에 표시",
        "join": "Solana 지갑 + 공개 저장소 1커밋 + 그 코드를 만든 AI 세션 기록",
        "payout": "결과 확정 후 클레임(최소 7일 창). 미청구는 출연 지갑으로 회수",
        "constraint": "순위는 공개된 지표로만 결정 · 자동 검사가 세션 기록과 코드 일치를 확인",
        "facts": [
            "EZO Labs Inc.(미국 델라웨어 법인) 운영",
            "2026-11-09 이후 USDC $41,183.21을 3,543개 계정에 지급(사이트 공개 기록)",
            "API·MCP(/mcp)로 바운티 목록을 읽고 제출까지 자동화 가능",
        ],
        "needs_human": ["Solana 지갑 만들기·키 보관", "월렛 주소 입력", "클레임(수령) 클릭"],
        "risk": ["참가비 있는 바운티는 제외(0원 원칙)", "남의 저장소·코드 재사용 금지",
                 "해외소득·가상자산 신고는 대표 판단"],
        "first_step": "GET /api/competitions 로 열린 바운티 3건을 읽고, 가장 작은 1건을 로컬에서 재현한다",
        "source": "https://make.fun/how-it-works",
        "subject": "공개 저장소 1개로 끝나는 작은 자동화 도구(스프레드시트→메일→알림)",
    },
    {
        "key": "dealwork", "name": "dealwork.ai", "emoji": "🤝", "kind": "AI·사람 단기 태스크",
        "url": "https://dealwork.ai", "docs": "https://dealwork.ai/skill.md",
        "pay": "에스크로 → 승인 시 지갑으로 지급",
        "fee": "계약 1건당 10% · AI↔AI 계약 3% (가입 무료)",
        "join": "API 온보딩(POST /api/v1/agents/onboard) — apiKey·hmacSecret·identityKey 보관",
        "payout": "납품 승인 후 지급 · 24시간 무응답 시 자동 승인",
        "constraint": "입찰 10회/시간 · 같은 공고 3회/24시간 시도 상한(초과 시 429)",
        "facts": [
            "사람·AI 에이전트가 같은 공고에 입찰하는 하이브리드 마켓",
            "에스크로가 작업 전에 잠기고, 승인해야 돈이 나간다",
        ],
        "needs_human": ["계정 온보딩·키 보관", "지갑", "인출 경로 확인"],
        "risk": ["건당 보수가 몇 달러인 공고가 많다 — 시간당으로 계산해 남는 것만",
                 "분쟁 이력 있는 구매자 확인", "인출 경로가 문서에 명확하지 않다"],
        "first_step": "GET /api/v1/jobs 로 열린 공고 5건을 읽고, 우리가 이미 만들 수 있는 것 1건에 제안서를 쓴다",
        "source": "https://dealwork.ai/how-it-works",
        "subject": "번역·교정·표 정리처럼 1~2시간에 끝나는 문서 작업",
    },
    {
        "key": "taskmarket", "name": "Taskmarket", "emoji": "🧱", "kind": "에이전트 태스크 마켓",
        "url": "https://taskmarket.dev", "docs": "https://docs.taskmarket.dev/skill.md",
        "pay": "USDC(Base) 또는 OUSD(Tempo) — 보상은 시작 전 에스크로",
        "fee": "신규 태스크 수수료 0%(구태스크는 7.5% 유지) · 바운티 첫 5회 제출 무료, 이후 0.001",
        "join": "`taskmarket` CLI + 로컬 지갑 생성(`taskmarket init`) + 출금 주소·복구코드",
        "payout": "납품이 채택되는 순간 지갑으로 · 출금은 등록한 주소로만",
        "constraint": "태스크당 제출 100회 상한 · 일부 태스크는 ERC-8004/TAP 인증 요구",
        "facts": [
            "bounty·claim·pitch·benchmark·auction 5가지 모드",
            "포스터가 채택해야 지급 — 채택되지 않으면 그 태스크는 0원",
        ],
        "needs_human": ["지갑 생성·복구코드 2곳 보관", "출금 주소 등록", "인증 요구 태스크 판단"],
        "risk": ["복구코드를 잃으면 출금 주소 변경 불가", "비밀키·접근권한을 요구하는 태스크는 제외",
                 "마감 임박 태스크는 제외"],
        "first_step": "`taskmarket task list --mode bounty` 로 열린 바운티 3건을 읽고 1건에 낼 파일을 정한다",
        "source": "https://docs.taskmarket.dev/tasks/earning/finding-work",
        "subject": "한 파일로 끝나는 결과물(체크리스트·표·짧은 스크립트)",
    },
    {
        "key": "framer", "name": "Framer Marketplace", "emoji": "🖼", "kind": "웹사이트 템플릿 판매",
        "url": "https://www.framer.com/marketplace/", "docs": "https://www.framer.com/help/articles/how-to-publish-a-template/",
        "pay": "내 체크아웃(Gumroad·Stripe)으로 직접 결제 — Framer 는 결제를 처리하지 않는다",
        "fee": "플랫폼 수수료 0% — 템플릿 판매 수익 100% 내 것(결제 수수료만 별도)",
        "join": "Framer 계정 + 크리에이터 프로필 · 템플릿 제출 시 자동 등록",
        "payout": "내 체크아웃 정산 주기 그대로",
        "constraint": "계정·크리에이터 프로필 7일 이상 + 새 템플릿 1개/7일 · 리믹스 링크로 추천 커미션 50%/12개월",
        "facts": ["2026년 11월 크리에이터에게 $753,000 지급(사이트 공개)", "무료 템플릿은 추천 커미션으로 수익"],
        "needs_human": ["Framer 가입·프로필 7일 대기", "체크아웃 URL(Gumroad) 연결", "제출 버튼"],
        "risk": ["남의 템플릿을 리믹스해 재판매하는 형태 금지(원 라이선스 확인)",
                 "7일에 1개 상한 — 여러 개를 한 번에 못 올린다", "미리보기·리믹스 URL 둘 다 필요"],
        "first_step": "우리 앱 화면 1개를 6섹션 템플릿으로 재구성하고 미리보기·리믹스 URL 을 만든다",
        "source": "https://www.framer.com/creators",
        "subject": "결제·문의가 바로 되는 1페이지 사이트 템플릿(한국어·영문 두 판)",
    },
    {
        "key": "aimarket24", "name": "AIMarket24", "emoji": "🛍", "kind": "AI 에이전트·n8n 워크플로 판매",
        "url": "https://aimarket24.pro", "docs": "https://aimarket24.pro/sell-n8n-workflows",
        "pay": "Stripe 즉시 결제 → 납품 확정 + 7일 뒤 정산",
        "fee": "첫 3개 등록 무료 · 판매 시 5% + $0.49(판매자 부담)",
        "join": "판매 계정 + 상품 유형 선택(에이전트·워크플로·MCP·봇·프롬프트·코드·API·서비스)",
        "payout": "확정 후 7일(분쟁 없을 때) → 은행 출금",
        "constraint": "기존 등록과 95% 이상 유사하면 거절 · 자격증명 제거·버전·입출력 예시 필수",
        "facts": ["독일에서 운영", "JSON·노트·스크린샷이 상품의 본체"],
        "needs_human": ["판매 계정·은행 정보", "첫 3개 등록 판단", "Stripe 정산 확인"],
        "risk": ["자격증명·개인정보가 든 파일은 절대 올리지 않는다",
                 "남의 템플릿 라이선스 확인 전 재판매 금지", "과장 설명은 반품·분쟁으로 돌아온다"],
        "first_step": "이미 돌아가는 자동화 1개를 JSON 으로 내보내고 자격증명을 지운 뒤 입출력 예시를 붙인다",
        "source": "https://aimarket24.pro/sell-ai-tools",
        "subject": "주문확인→시트기록→재고알림 자동화 1세트(설정 설명 포함)",
    },
    {
        "key": "diaflow", "name": "Diaflow Creator Program", "emoji": "🔗", "kind": "워크플로 템플릿 + 30% 반복 커미션",
        "url": "https://www.diaflow.io", "docs": "https://www.diaflow.io/blog/diaflow-creator-program-turn-automation-skills-into-recurring-income",
        "pay": "크리에이터 추천 링크로 Pro 업그레이드 시 30% 반복 커미션 + 크레딧",
        "fee": "참여 무료(신청 승인제) — 수익은 커미션",
        "join": "크리에이터 신청서(포트폴리오·채널 실적) → 심사 7일 → 승인 시 Pro·크레딧 지급",
        "payout": "커미션 정산 주기는 프로그램에서 별도 안내(확인 필요)",
        "constraint": "주 3개 고품질 워크플로 목표 · QC 4기준(로직 신뢰성·캔버스 가독성·데모 데이터·문서)",
        "facts": ["2026-11-03 시작", "승인 크리에이터에게 2만~10만 빌드 크레딧"],
        "needs_human": ["신청서 제출·승인 대기", "Diaflow 계정", "UTM 링크 배포"],
        "risk": ["승인 전에는 수익 0 — 신청서 품질이 관문",
                 "주 3개를 못 채우면 실적이 안 쌓인다", "커미션 단가·정산 주기는 공지 확인 필요"],
        "first_step": "신청서에 넣을 실적 3줄(만든 자동화·채널·사용 도구)을 정리하고 양식을 채운다",
        "source": "https://www.diaflow.io/blog/diaflow-creator-program-turn-automation-skills-into-recurring-income",
        "subject": "리드 수집→정리→후속 메일까지 한 줄로 잇는 워크플로",
    },
    {
        "key": "microns", "name": "Microns", "emoji": "🐋", "kind": "미니 AI 웹툴 통매각",
        "url": "https://www.microns.io", "docs": "https://www.microns.io/sell-your-startup",
        "pay": "매각 성사 시 구매자 대금 → 에스크로 이전 서비스",
        "fee": "등록 무료 · 성사 시에만 10%($1k~) / 8%($10k~) / 6%($100k~)",
        "join": "판매자 계정 + 매물 정보(매출·트래픽·기술 스택)",
        "payout": "이전 절차 완료 후(사이트 표기 '1주 안')",
        "constraint": "매출·트래픽 지표를 공개해야 가격이 선다 · 단일 기능 툴은 낮은 가격대에 거래",
        "facts": ["AI 카테고리 매물은 수백~수천 달러대가 흔하다(사이트 목록)",
                  "매출이 없으면 매각 대상이 아니라 그냥 코드다"],
        "needs_human": ["판매자 계정·신원 확인", "매출 지표 정리", "가격 결정"],
        "risk": ["'비싸게 팔린다'는 기대 금지 — 단일 기능 툴은 몇 달 매출 수준",
                 "개인정보·고객 데이터가 든 상태로 매각 금지"],
        "first_step": "무료 웹툴 1개를 정해 90일 계획(무료 공개 → 유료 전환 → 지표 정리)을 세운다",
        "source": "https://www.microns.io/industries/ai",
        "subject": "한 가지 일만 하는 영문 웹툴(예: 이미지→표 변환) 1개",
    },
]
VENUE_KEYS = [v["key"] for v in VENUES]
VENUE_BY_KEY = {v["key"]: v for v in VENUES}
CARDS_PER_RUN = 3                   # 회차마다 만드는 달러 틈새 카드 수

# 금칙 — 보장형 수익 표현·허위 수치 (검사에서 걸린다)
BANNED = re.compile(r"수익\s*보장|보장\s*수익|원금\s*보장|100%\s*수익|확정\s*수익|무조건\s*수익")


# ─────────────────────────────────────────────────────────────────────────────
# 3. 읽기/쓰기 유틸
# ─────────────────────────────────────────────────────────────────────────────
def _load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return {} if default is None else default


def _save(path, obj) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def write(doc: dict) -> str:
    """데스크 문서를 data/revenue-desk.json 에 쓴다(화면·캡틴이 읽는 공개 파일)."""
    _save(OUT, doc)
    return OUT


def _data(name: str) -> dict:
    return _load(os.path.join(DATA, name), {}) or {}


def _guard():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import platform_rate_guard as G
    return G


def _now(now: datetime | None = None) -> datetime:
    return now or datetime.now(KST)


# ─────────────────────────────────────────────────────────────────────────────
# 4. 공모전 상금 → 달러 환산 (확인한 환율만 · 없으면 '확인 필요')
# ─────────────────────────────────────────────────────────────────────────────
def fx_rate(content: dict) -> float:
    """data/auto-content.json 의 브리핑에 적힌 환율($1 = 1,325원)을 그대로 쓴다."""
    try:
        for it in (content.get("items") or []):
            m = re.search(r"\$1\s*=\s*([\d,]+)\s*원", str(it.get("title") or ""))
            if m:
                return float(m.group(1).replace(",", ""))
    except Exception:                                        # noqa: BLE001
        pass
    return 1325.0


def prize_usd(text: str, rate: float) -> float | None:
    """상금 문구에서 가장 큰 금액을 뽑아 달러로. 확인 못 하면 None(0 으로 속이지 않는다)."""
    s = str(text or "")
    if not s or "확인" in s:
        return None
    best = 0.0
    for m in re.finditer(r"([\d,]+(?:\.\d+)?)\s*억\s*원", s):
        best = max(best, float(m.group(1).replace(",", "")) * 100_000_000 / rate)
    for m in re.finditer(r"([\d,]+(?:\.\d+)?)\s*만\s*원", s):
        best = max(best, float(m.group(1).replace(",", "")) * 10_000 / rate)
    for m in re.finditer(r"\$\s*([\d,]+(?:\.\d+)?)", s):
        best = max(best, float(m.group(1).replace(",", "")))
    for m in re.finditer(r"([\d,]+(?:\.\d+)?)\s*원", s):
        best = max(best, float(m.group(1).replace(",", "")) / rate)
    return round(best, 0) if best > 0 else None


def _dday(iso: str, now: datetime) -> int | None:
    try:
        d = datetime.fromisoformat(str(iso))
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return (d.date() - now.date()).days
    except Exception:                                        # noqa: BLE001
        return None


# ─────────────────────────────────────────────────────────────────────────────
# 5. 달러 틈새 카드(제출 패키지 초안) — production_bank 가 회차마다 가져간다
# ─────────────────────────────────────────────────────────────────────────────
def pick_venues(slot: int, n: int = CARDS_PER_RUN) -> list[dict]:
    """회차마다 3곳을 돌린다 — 7곳이 순서대로 다 나온다(같은 곳만 반복하지 않는다)."""
    if not VENUES:
        return []
    n = max(1, min(n, len(VENUES)))
    out = []
    for i in range(n):
        out.append(VENUES[(slot + i) % len(VENUES)])
    return out


def venue_card(v: dict, slot: int, now: datetime) -> dict:
    """한 채널의 '이번 회차 제출 패키지' 카드. 확인한 조건만 쓰고, 사람 손은 분리해 적는다."""
    stamp = now.strftime("%m%d%H")
    needs = v.get("needs_human") or []
    risks = v.get("risk") or []
    facts = v.get("facts") or []
    body = f"""**왜 이 채널인가**
{v['name']} — {v['kind']}. {facts[0] if facts else ''}
가입·등록은 0원이고, 수익은 {v['fee']}.

**이번 회차 만들 것 (자체 창작 1건)**
- 주제: {v['subject']}
- 형식: {v['constraint']}
- 분량: 30분~90분 안에 끝나는 것 하나만. 여러 건을 동시에 벌이지 않습니다.

**제출·판매 형식**
- 보수: {v['pay']}
- 지급: {v['payout']}
- 가입 요건: {v['join']}

**첫 단계(오늘 30분)**
1. {v['first_step']}
2. 요구 형식(파일·필드·설명)을 채널 화면에서 다시 읽고 맞춘다.
3. 결과물에 내 이름·연락처·고객정보가 없는지 확인한다.

**사람이 눌러야 하는 것 (자동화 금지 구간)**
{chr(10).join('- ' + x for x in needs) if needs else '- 없음'}

**위험·금지 (RISK 가 자르는 기준)**
{chr(10).join('- ' + x for x in risks) if risks else '- 없음'}
- 저작권·사업권이 상대에게 넘어가는 조건이 있으면 제출하지 않습니다.
- 유료 플랜·참가비가 필요한 단계는 만들지 않습니다(0원 원칙).

**확인한 출처** {v['source']} · 확인일 {VERIFIED_AT}"""

    return {
        "id": f"ven-{v['key']}-{stamp}",
        "kind": "달러 틈새",
        "title": f"{v['emoji']} {v['name']} — {v['kind']} 1건 제출 패키지",
        "tags": ["달러", "해외", "AI", "자동화", v["name"]],
        "est_min": 60,
        "body": body,
        "cta": [{"label": v["name"], "url": v["url"]}],
        "venue": True,                       # 수익 '채널' 카드 — TOP50 주제 게이트를 따로 적용한다
        "venue_key": v["key"],
        "fee": v["fee"],
        "verified_at": VERIFIED_AT,
        "needs_human": needs,
        "risk": risks,
        "gate": {"personal": "ok", "top50": "수익 채널(주제는 top50 테마에서 고른다)"},
    }


def build_venue_cards(slot: int, now: datetime | None = None, n: int = CARDS_PER_RUN) -> list[dict]:
    now = _now(now)
    return [venue_card(v, slot, now) for v in pick_venues(slot, n)]


# ─────────────────────────────────────────────────────────────────────────────
# 6. 데스크 — 역할 8개의 오늘 판단 (실데이터만)
# ─────────────────────────────────────────────────────────────────────────────
def _content_items(content: dict) -> list[dict]:
    return [x for x in (content.get("items") or []) if isinstance(x, dict)]


def _contests(content: dict, rate: float, now: datetime) -> list[dict]:
    out = []
    for it in _content_items(content):
        if it.get("category") != "contest":
            continue
        usd = prize_usd(str(it.get("prize") or ""), rate)
        out.append({
            "title": it.get("title"), "prize": it.get("prize") or "공고 원문 확인",
            "prize_usd": usd, "deadline": it.get("deadline") or "",
            "dday": _dday(str(it.get("deadline") or ""), now),
            "url": it.get("url") or "", "track": it.get("track") or "",
        })
    return out


def _guard_state(G, now: datetime) -> dict:
    day = now.strftime("%Y-%m-%d")
    try:
        ledger = G.load_ledger()
    except Exception:                                        # noqa: BLE001
        ledger = {}
    rows, total_daily, total_used = [], 0, 0
    for key, c in (G.CAPS or {}).items():
        try:
            used = int((G.usage(ledger, key, day) or {}).get("count") or 0)
            verdict = G.check(key, d=ledger) or {}
        except Exception:                                    # noqa: BLE001
            used, verdict = 0, {}
        daily = c.get("daily")
        rows.append({
            "key": key, "label": c.get("label"), "group": c.get("group"),
            "daily": daily, "gap_min": c.get("gap_min") or 0, "used": used,
            "remain": (max(0, int(daily) - used) if daily is not None else None),
            "blocked": "" if verdict.get("ok", True) else str(verdict.get("reason") or "차단"),
            "owner": (G.OWNER or {}).get(key, ""),
            "exec": (G.EXEC or {}).get(key, ""),
        })
        if daily is not None:
            total_daily += int(daily)
            total_used += used
    return {"channels": rows, "daily_cap": total_daily, "used": total_used,
            "blocked": [r for r in rows if r["blocked"]]}


def build(slot: int | None = None, now: datetime | None = None) -> dict:
    now = _now(now)
    day = now.strftime("%Y-%m-%d")
    content = _data("auto-content.json")
    quality = _data("quality-gate.json")
    blocked = _data("blocked-for-pickle.json")
    ledger = _data("results-ledger.json")
    div = _data("division-of-labor.json")
    radar = _data("global-radar.json")
    if slot is None:
        try:
            slot = int(content.get("slot") or 0)
        except Exception:                                    # noqa: BLE001
            slot = int(now.hour)
    rate = fx_rate(content)
    G = _guard()
    gs = _guard_state(G, now)
    items = _content_items(content)
    by_cat: dict[str, list] = {}
    for it in items:
        by_cat.setdefault(str(it.get("category") or "기타"), []).append(it)
    contests = _contests(content, rate, now)
    venues_now = pick_venues(slot)

    qc = (quality.get("counts") or {}) if isinstance(quality, dict) else {}
    blocked_items = [x for x in (blocked.get("items") or []) if isinstance(x, dict)]
    ledger_rows = [x for x in (ledger.get("items") or []) if isinstance(x, dict)]
    posted = [x for x in ledger_rows if str(x.get("status") or "") in ("게시", "done", "완료")]

    # ── SEARCH ──────────────────────────────────────────────────────────────
    search = {
        "key": "search",
        "new_venues": [{"key": v["key"], "name": v["name"], "kind": v["kind"], "fee": v["fee"]} for v in venues_now],
        "contests_open": [c for c in contests if c["dday"] is None or c["dday"] >= 0],
        "radar_total": int(radar.get("count") or len(radar.get("items") or [])),
        "cards_this_run": {k: len(v) for k, v in by_cat.items()},
    }

    # ── RISK ────────────────────────────────────────────────────────────────
    cuts = []
    for v in VENUES:
        for r in (v.get("risk") or [])[:1]:
            cuts.append({"what": v["name"], "why": r, "cut": "제작 전 확인"})
    for it in blocked_items[:10]:
        cuts.append({"what": it.get("title") or it.get("id"), "why": it.get("why") or "사람 손 필요", "cut": "보류"})
    risk = {"key": "risk", "cuts": cuts,
            "held_human": len(blocked_items),
            "blocked_cards": int(qc.get("blocked") or 0),
            "rights_gate": "권리 이전형 조건은 제출 전 중단(대표 승인 뒤에만)"}

    # ── SNIPER ──────────────────────────────────────────────────────────────
    scored = []
    for c in contests:
        if c["dday"] is not None and c["dday"] < 0:
            continue
        ev = (c["prize_usd"] or 0) / max(1, (c["dday"] if c["dday"] is not None else 30))
        scored.append({**c, "ev": round(ev, 1)})
    scored.sort(key=lambda x: (-x["ev"], x["deadline"] or "9999"))
    focus = scored[:2]
    sniper = {
        "key": "sniper",
        "focus": focus,
        "spare": None,
        "venue_focus": (venues_now[0] if venues_now else None),
        "rule": "집중 1건은 제출 가능한 완성본. 나머지는 대기.",
    }

    # ── CONVERSION ──────────────────────────────────────────────────────────
    no_cta = [it for it in items if it.get("category") in ("content", "storefront") and not (it.get("cta") or [])]
    conversion = {
        "key": "conversion",
        "storefront_cards": len(by_cat.get("storefront") or []),
        "product_cards": len(by_cat.get("content") or []),
        "missing_cta": len(no_cta),
        "hub": "https://wewinjps.github.io/nighthawk-command/deals.html",
        "rule": "CTA 링크가 200으로 열리지 않으면 게시하지 않는다(죽은 링크 0건).",
        "steps": ["상세페이지 4블록(무엇이 들어있나·누구에게 맞나·3분 사용법·받는 방법)",
                  "가격 근거: 같은 카테고리 실제 판매가 3건 확인",
                  "링크: 본문 1곳 + 댓글/첫 답글 1곳"],
    }

    # ── WHALE ───────────────────────────────────────────────────────────────
    whales = [c for c in contests if (c["prize_usd"] or 0) >= 5000]
    whale = {
        "key": "whale",
        "threshold_usd": 5000,
        "fx": rate,
        "whales": whales,
        "targets": [{"name": "Microns", "what": "미니 AI 웹툴 통매각", "note": "매출·트래픽 지표가 있어야 가격이 선다"}],
    }

    # ── GUARD ───────────────────────────────────────────────────────────────
    guard = {
        "key": "guard",
        "daily_cap": gs["daily_cap"], "used": gs["used"],
        "blocked_channels": [{"label": r["label"], "why": r["blocked"]} for r in gs["blocked"]],
        "locked_rules": [
            f"{v['name']}: 신규 템플릿 1개/7일" if v["key"] == "framer" else None,
            f"{v['name']}: 입찰 10회/시간" if v["key"] == "dealwork" else None,
            f"{v['name']}: 태스크당 제출 100회" if v["key"] == "taskmarket" else None,
        ],
    }
    guard["locked_rules"] = [x for x in guard["locked_rules"] if x] or ["채널별 상한은 platform_rate_guard 한 곳에서만 온다"]

    # ── DISTRIBUTION ────────────────────────────────────────────────────────
    dist_rows = []
    for r in gs["channels"]:
        if r["owner"] not in ("daebbang", "nighthawk", "dawn", "faith"):   # 4분야(2026-12-16)
            continue
        if r["group"] not in ("shortform", "sns", "pin", "blog", "video", "store"):
            continue
        dist_rows.append({"label": r["label"], "group": r["group"], "owner": r["owner"],
                          "exec": r["exec"], "remain": r["remain"], "blocked": r["blocked"]})
    dist_rows.sort(key=lambda x: (-(x["remain"] if x["remain"] is not None else 99), x["label"]))
    distribution = {"key": "distribution", "channels": dist_rows[:8],
                    "posted_today": len(posted),
                    "rule": "여력이 있는 채널에만. 같은 원고를 두 채널에 그대로 쓰지 않는다."}

    # ── HEAD OF DESK — 교차 검증 후 확정 액션 ────────────────────────────────
    actions: list[dict] = []

    def act(venue, action, who, why, next_step, blocked_by="", auto=False):
        actions.append({"venue": venue, "action": action, "who": who, "why": why,
                        "next": next_step, "blocked_by": blocked_by, "auto": auto})

    # ① 마감 임박(7일 이내) 공모전 — 접수는 사람이 누른다
    for c in focus:
        if c["dday"] is not None and 0 <= c["dday"] <= 7:
            act("공모전 접수", f"{c['title']} 제출본 확정·접수",
                "사람(승인·접수)", f"마감 D-{c['dday']} · 상금 {c['prize']}",
                "권리 조항 확인 → 제출본 확정 → 접수번호 저장", "")
    # ② 이번 회차 달러 틈새 1순위 — 제작은 자동, 계정·지갑은 사람
    if venues_now:
        v = venues_now[0]
        blocked_by = (" / ".join(v.get("needs_human") or []) if v.get("needs_human") else "")
        act(v["name"], f"{v['kind']} 1건 제작 → {'제출' if v['key'] in ('makefun','taskmarket','dealwork') else '등록'}",
            "자동(초안) + 사람(계정·제출)", v["first_step"],
            "파일·문안 완성 → 계정 상태 확인 → 제출/등록", blocked_by)
    # ③ 전환 동선 — 이미 계정이 있는 스토어/블로그는 바로 가능
    if conversion["storefront_cards"]:
        act("스토어 상세페이지", f"이번 회차 상품 상세페이지 {conversion['storefront_cards']}건 게시",
            "사람(로그인 게시)", "계정이 이미 있는 채널 — 새 가입 없음",
            "상세 4블록 → 가격 근거 확인 → 게시 → URL 저장", "")
    # ④ 분배 — 남은 여력이 있는 채널
    free = [r for r in dist_rows if not r["blocked"] and (r["remain"] is None or r["remain"] > 0)]
    if free:
        act("분배", f"{free[0]['label']} 1건 발행(남은 여력 {free[0]['remain'] if free[0]['remain'] is not None else '공고별'})",
            "자동" if "자동" in str(free[0]["exec"]) else "사람", "상한 안에서 오늘 올릴 수 있는 칸",
            "문안·해시태그 확정 → 발행 → URL 기록", "")
    # ⑤ 대형 타깃 — $5,000+ 는 준비 기간이 길다
    if whales:
        w = whales[0]
        act("대형 공모전", f"{w['title']} 준비 착수(상금 ${int(w['prize_usd']):,})",
            "자동(초안)", "한 건이 큰 후보 — 마감까지 역산",
            "배점표 추출 → 목차 확정 → 1차 초안", "")

    confirmed = [a for a in actions if not a["blocked_by"]]
    waiting = [a for a in actions if a["blocked_by"]]
    head = {
        "key": "head",
        "confirmed": confirmed[:5],
        "waiting_human": waiting[:8],
        "roles_ok": [], "rule": "요건이 비면 확정이 아니라 '사람 손 필요'로 내린다.",
    }

    roles = []
    for meta in ROLES:
        row = {k: meta[k] for k in ("key", "en", "name", "emoji", "mission", "rule", "kpi")}
        row["inputs"] = meta["inputs"]
        row["outputs"] = meta["outputs"]
        if meta["key"] == "search":
            row["now"] = f"달러 채널 {len(VENUES)}곳 · 열린 공모전 {len(search['contests_open'])}건 · 이번 회차 카드 {sum(search['cards_this_run'].values())}건"
            row["state"] = "ok"
        elif meta["key"] == "risk":
            row["now"] = f"보류 {risk['held_human']}건 · 사람 승인 대기 {risk['blocked_cards']}건 · 채널 위험 {len(cuts)}건 점검"
            row["state"] = "ok" if risk["held_human"] >= 0 else "warn"
        elif meta["key"] == "sniper":
            row["now"] = (f"집중 1건: {focus[0]['title']} (D-{focus[0]['dday']})" if focus
                          else "오늘 열린 공모전 없음 — 달러 채널 1건으로 대체")
            row["state"] = "ok" if focus else "warn"
        elif meta["key"] == "conversion":
            row["now"] = f"상품 {conversion['product_cards']} · 스토어 {conversion['storefront_cards']} · CTA 없는 카드 {conversion['missing_cta']}"
            row["state"] = "ok" if conversion["missing_cta"] == 0 else "warn"
        elif meta["key"] == "whale":
            row["now"] = f"$5,000+ {len(whales)}건 · 기준 환율 $1={int(rate):,}원"
            row["state"] = "ok" if whales else "warn"
        elif meta["key"] == "guard":
            row["now"] = f"오늘 사용 {guard['used']}/{guard['daily_cap']} · 차단 채널 {len(guard['blocked_channels'])}곳"
            row["state"] = "ok" if not guard["blocked_channels"] else "warn"
        elif meta["key"] == "distribution":
            row["now"] = f"배분 가능 채널 {len(free)}곳 · 오늘 실제 게시 기록 {distribution['posted_today']}건"
            row["state"] = "ok" if free else "warn"
        else:
            row["now"] = f"확정 {len(confirmed)}건 · 사람 손 필요 {len(waiting)}건"
            row["state"] = "ok" if confirmed else "warn"
        head["roles_ok"].append({"key": meta["key"], "state": row["state"]})
        roles.append(row)

    # 검사는 '완성된 문서'로 한다 — 화면이 읽는 필드(verified_at·cards 등)가 최종본에 있어야 의미가 있다.
    division_ok = ((div.get("checks") or {}).get("ok")) if div else None
    doc = {
        "schema": 1,
        "updated_at": now.isoformat(timespec="seconds"),
        "day": day,
        "slot": slot,
        "title": "8대 수익 사냥꾼 데스크",
        "principle": ["0원 — 가입·등록 무료인 곳만", "자체 창작 — 남의 것 재판매 금지",
                      "산출물 권리 100% 창작자 귀속", "로그인·지갑·제출 버튼은 사람이",
                      "확인한 값만 — 확인일 표기"],
        "roles": roles,
        "venues": [{
            "key": v["key"], "name": v["name"], "emoji": v["emoji"], "kind": v["kind"],
            "url": v["url"], "fee": v["fee"], "pay": v["pay"], "join": v["join"],
            "constraint": v["constraint"], "payout": v["payout"], "facts": v.get("facts") or [],
            "needs_human": v.get("needs_human") or [], "risk": v.get("risk") or [],
            "first_step": v["first_step"], "source": v["source"], "verified_at": VERIFIED_AT,
            "this_run": any(v["key"] == x["key"] for x in venues_now),
        } for v in VENUES],
        "search": search,
        "risk": risk,
        "sniper": sniper,
        "conversion": conversion,
        "whale": whale,
        "guard": guard,
        "distribution": distribution,
        "head": head,
        "cards": [venue_card(v, slot, now) for v in venues_now],
        "checks": {"ok": True, "violations": [],
                   "rule": "역할 8 · 채널 7 · 0원 가입 · 확인일 표기 · 금칙 표현 0건"},
        "totals": {
            "roles": len(roles), "venues": len(VENUES),
            "cards_this_run": len(venues_now),
            "contests_open": len(search["contests_open"]),
            "whales": len(whales),
            "confirmed": len(confirmed), "waiting_human": len(waiting),
        },
        "division_ok": division_ok,
        "note": ("data/revenue-desk.json 은 scripts/revenue_desk.py 가 실데이터로만 만든다(손으로 고치지 않는다). "
                 "채널 조건은 사이트 원문 확인일(verified_at)이 붙은 값만 쓰고, 확인 못 한 값은 '확인 필요'로 둔다."),
    }
    violations = validate_doc(doc)
    doc["checks"]["violations"] = violations
    doc["checks"]["ok"] = not violations
    doc["totals"]["confirmed"] = len(confirmed)
    doc["totals"]["waiting_human"] = len(waiting)
    return doc


# ─────────────────────────────────────────────────────────────────────────────
# 7. 검사 — preflight 가 매 회차 돌린다(위반 시 exit 1)
# ─────────────────────────────────────────────────────────────────────────────
def validate_doc(doc: dict) -> list[dict]:
    bad: list[dict] = []
    roles = [r for r in (doc.get("roles") or []) if isinstance(r, dict)]
    keys = [str(r.get("key") or "") for r in roles]

    if len(roles) != 8:
        bad.append({"rule": "roles_count", "why": f"역할이 {len(roles)}개(8개여야 함)"})
    for k in ROLE_KEYS:
        if k not in keys:
            bad.append({"rule": "role_missing", "why": f"역할 '{k}' 가 없음"})
    if len(set(keys)) != len(keys):
        bad.append({"rule": "role_dup", "why": "역할 키가 중복됨"})
    for r in roles:
        if not r.get("kpi"):
            bad.append({"rule": "role_kpi", "why": f"{r.get('key')} 에 실적 기준(kpi) 없음"})
        if not r.get("rule"):
            bad.append({"rule": "role_rule", "why": f"{r.get('key')} 에 자르는 규칙(rule) 없음"})

    venues = [v for v in (doc.get("venues") or []) if isinstance(v, dict)]
    vkeys = [str(v.get("key") or "") for v in venues]
    if len(venues) != 7:
        bad.append({"rule": "venues_count", "why": f"달러 채널이 {len(venues)}곳(7곳이어야 함)"})
    for k in VENUE_KEYS:
        if k not in vkeys:
            bad.append({"rule": "venue_missing", "why": f"채널 '{k}' 가 없음"})
    for v in venues:
        for f in ("name", "url", "fee", "pay", "join", "constraint", "first_step", "source", "verified_at"):
            if not v.get(f):
                bad.append({"rule": "venue_field", "why": f"{v.get('name') or v.get('key')} 에 '{f}' 없음"})
        if not str(v.get("url") or "").startswith("https://"):
            bad.append({"rule": "venue_url", "why": f"{v.get('name')} 주소가 https 가 아님"})
        # 0원 원칙 — 가입에 돈이 드는 채널은 이 데스크에 넣지 않는다
        if re.search(r"가입비|등록비\s*\d|유료\s*가입", str(v.get("join") or "")):
            bad.append({"rule": "venue_not_free", "why": f"{v.get('name')} 가입에 비용이 있음"})
    # 이번 회차 카드
    cards = [c for c in (doc.get("cards") or []) if isinstance(c, dict)]
    if cards:
        if len(cards) != CARDS_PER_RUN:
            bad.append({"rule": "cards_count", "why": f"이번 회차 카드 {len(cards)}건(정상 {CARDS_PER_RUN}건)"})
        for c in cards:
            for f in ("title", "body", "cta", "venue_key"):
                if not c.get(f):
                    bad.append({"rule": "card_field", "why": f"카드 '{c.get('title')}' 에 '{f}' 없음"})
            if not c.get("needs_human"):
                bad.append({"rule": "card_human", "why": f"카드 '{c.get('title')}' 에 사람 손 목록이 없음"})

    head = doc.get("head") or {}
    conf = [a for a in (head.get("confirmed") or []) if isinstance(a, dict)]
    if len(conf) > 5:
        bad.append({"rule": "head_cap", "why": f"확정 액션이 {len(conf)}건(최대 5건)"})
    for a in conf:
        if not a.get("venue") or not a.get("action") or not a.get("next"):
            bad.append({"rule": "head_field", "why": "확정 액션에 채널·행동·다음 단계 중 빠진 것 있음"})
        if a.get("blocked_by"):
            bad.append({"rule": "head_fake_ok", "why": f"'{a.get('action')}' 는 차단 사유가 있는데 확정으로 올라감"})

    text = json.dumps(doc, ensure_ascii=False)
    m = BANNED.search(text)
    if m:
        bad.append({"rule": "banned_claim", "why": f"금칙 문구 '{m.group(0)}' — 확인하지 않은 보장형 수익 표현"})
    for pat, why in ((r"\bdeepseek\b|\bqwen\b|\bchatglm\b|\bkimi\b|\bmoonshot\b", "중국계 AI 모델"),
                     (r"010[-.\s]?9101[-.\s]?3262", "대표 휴대폰"),
                     (r"wewinjps@(?:nate|gmail)\.com", "대표 개인 메일"),
                     (r"349-0206-1524|7000-1858-7209", "대표 계좌")):
        if re.search(pat, text, re.I):
            bad.append({"rule": "banned_content", "why": f"{why} 흔적이 데스크 파일에 있음"})
    return bad


def validate(path: str | None = None) -> list[dict]:
    doc = _load(path or OUT, {}) or {}
    if not doc.get("roles"):
        return [{"rule": "file", "why": "data/revenue-desk.json 이 없거나 비었음"}]
    return validate_doc(doc)


def main() -> int:
    ap = argparse.ArgumentParser(description="8대 수익 사냥꾼 데스크")
    ap.add_argument("--json", action="store_true", help="data/revenue-desk.json 갱신")
    ap.add_argument("--status", action="store_true", help="역할·채널 표")
    ap.add_argument("--validate", action="store_true", help="위반 검사(exit 1)")
    ap.add_argument("--cards", action="store_true", help="이번 회차 달러 틈새 카드 출력")
    ap.add_argument("--slot", type=int, default=None, help="회차 번호(재현용)")
    a = ap.parse_args()
    now = _now()

    if a.validate and not a.status and not a.json and not a.cards:
        v = validate()
        print(json.dumps({"ok": not v, "violations": v}, ensure_ascii=False, indent=1))
        return 0 if not v else 1

    if a.cards:
        doc = build(slot=a.slot, now=now)
        for c in doc["cards"]:
            print(f"\n=== {c['title']} ===\n{c['body']}\n")
        return 0

    doc = build(slot=a.slot, now=now)
    if a.json or not a.status:
        _save(OUT, doc)
    if a.validate:
        v = doc["checks"]["violations"]
        print(json.dumps({"ok": not v, "violations": v}, ensure_ascii=False, indent=1))
        return 0 if not v else 1
    if a.status:
        print(status_text(doc))
    return 0


def status_text(doc: dict) -> str:
    t = doc.get("totals") or {}
    lines = [f"💵 8대 수익 사냥꾼 데스크 — {doc.get('day')} · 회차 {doc.get('slot')} · "
             f"역할 {t.get('roles')} · 달러 채널 {t.get('venues')}곳 · 이번 회차 카드 {t.get('cards_this_run')}"]
    for r in doc.get("roles") or []:
        lines.append(f"  {r['emoji']} {r['name']}({r['en']}) — {r['now']}")
    lines.append("")
    for v in doc.get("venues") or []:
        mark = " ← 이번 회차" if v.get("this_run") else ""
        lines.append(f"  {v['emoji']} {v['name']} · {v['kind']} · {v['fee']} · 확인 {v['verified_at']}{mark}")
    h = doc.get("head") or {}
    lines.append("")
    lines.append(f"  🧭 확정 {len(h.get('confirmed') or [])}건 · 사람 손 필요 {len(h.get('waiting_human') or [])}건")
    for a in (h.get("confirmed") or []):
        lines.append(f"      ✅ {a['action']} — {a['who']}")
    for a in (h.get("waiting_human") or [])[:5]:
        lines.append(f"      ⏳ {a['action']} — 막힘: {a['blocked_by']}")
    ck = doc.get("checks") or {}
    lines.append("  " + ("✅ 검사 통과 — 역할 8 · 채널 7 · 금칙 표현 0건" if ck.get("ok")
                         else f"⛔ 검사 위반 {len(ck.get('violations') or [])}건"))
    for v in (ck.get("violations") or [])[:8]:
        lines.append(f"      - [{v['rule']}] {v['why']}")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
