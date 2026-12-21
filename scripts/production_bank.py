#!/usr/bin/env python3
"""나이트호크 무인 생산 라인 — 2시간마다 실제로 쓸 수 있는 결과물 171건(+마트 POP 틀 3종)을 만든다.

일곱 갈래로 나눈다. 한 회차 안에서 산출물 단계를 3겹(초안 → 실행 → 점검)으로 만들어
같은 재료로도 서로 다른 작업 카드를 만든다(카드 복사로 숫자만 늘리지 않는다).
  · content    : 무인 수익 콘텐츠·카피·전자책 장·블로그·핀·상품 아이디어   (회차당 45건 = 초안 15 · 발행 팩 15 · 확장 팩 15)
  · storefront : 스토어 입구·상세페이지 전환 업그레이드                     (회차당 18건 = 진단 6 · 상세/FAQ 6 · 가격/번들 6)
  · contest    : 고상금 공모전 1등 출품 초안 + 배점 공략 패키지        (회차당 36건 = 패키지 12 · 심사 대응 12 · 제출 실행 12)
  · growth     : 신규 수익화·외주·제휴·마트/소상공인 영업 발굴 각도          (회차당 18건 = 각도 6 · 첫 접촉 6 · 후속 점검 6)
  + 유튜브   : 회차마다 3채널 자동 제작 24건(8건 × 3겹) — 해피트리Music(롱폼·싱글·숏츠),
               Elysian Healing Music(듣기 좋은 음악), 마음백과(1분 생활심리 롱폼·숏츠).
               Haebom Studio 는 공모전 전용이라 만들지 않는다.
  + 쿠팡     : 쿠팡파트너스 2트랙 팩 18건(6건 × 3겹) — ①국내 직구 · ②해외 K-상품.
  + 브리핑   : 오늘의 계산 브리핑 12건(autopilot_sync 가 계산해 붙인다).
  + 마트 POP  : 매 회차 새 POP 틀 3종(텍스트 전용·사진형·계절/특정데이·이미지 테마).
                171건 커버리지와 별도로 만들고 data/pop-templates-queue.json 에 누적한다.

원칙
  · 0원으로 시작할 수 있는 것만 담는다(유료 API·결제·광고비 없음 · 생성 루프만 3배로 넓혔다).
  · 남의 글·이미지를 쓰지 않는다. 문구는 전부 여기서 새로 쓴 초안이다.
  · 확인하지 않은 숫자(상금·배점·마감)는 단정하지 않고 '공고 원문 확인'으로 표시한다.
  · 공모전 36건 전부에 권리 고지(RIGHTS_NOTICE)·권리 이전형 점검(RIGHTS_GATE)을 붙인다.
  · 쿠팡 2트랙은 2026-12-12부터 '중점 트랙'이다 — 회차당 8건(국내 4 + 해외 4)으로 비중을 올리고,
    카드마다 채널별 '하루 게시 상한'(인스타 1~2 · 틱톡 2~3 · 페북/스레드/X 2~4)을 붙인다.
  · 쿠팡 18건 전부에 공정위 대가성 문구를 붙이고 비체험 허위후기를 쓰지 않는다.
  · 해외 제휴·광고수익(affiliate)은 아마존 어소시에이트·K-뷰티 제휴·Rakuten/Impact·추가 판매 사이트를
    '무인 파이프라인'으로 설계한 카드 2건을 매 회차 낸다(0원 · 로그인은 사람 · 확인한 값만).
  · 같은 내용이 매회 반복되지 않도록 회차(slot)에 따라 시작 위치를 옮겨 뽑는다.
"""
from __future__ import annotations

import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import product_brain as PB          # 상품 뇌 — 결과물은 '리포트'가 아니라 '팔 수 있는 파일'
except Exception:                       # noqa: BLE001 - 뇌 모듈이 없어도 회차는 돈다
    PB = None

KST = timezone(timedelta(hours=9))

# 피클 친구추천 — 코드·링크의 단일 진실 원천(data/referral-config.json)을 그대로 읽는다.
# 2026-12-12 대표 지시 #31839: "추천 코드가 바뀌면 전체가 자동으로 리셋·갱신되게".
#  → 코드는 이 파일에 하드코딩하지 않는다. referral_config 가 없으면(다른 환경에서 단독 실행)
#    아래 폴백 상수로 계속 돌아가고, 있으면 그 파일의 값이 이긴다.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import referral_config as RC
except Exception:                                     # noqa: BLE001
    RC = None

# 표준 레이아웃 — 상단 대표이미지·팩트 분할·구매 진입로·대가성 고지 (2026-12-16 대표 지시 #41701).
#   생성 엔진마다 따로 넣으면 빠지는 카드가 생기므로, 생산 라인 **마지막 관문**에서 한 번에 적용한다.
try:
    import hero_layout as HL
except Exception:                                     # noqa: BLE001 - 없어도 카드는 만든다
    HL = None

# 공모전 우선순위 엔진 — 저상금 양치기 대신 '고상금 1등작 4역할 프로듀싱' 순서로 뽑는다(2026-12-15 대표 지시).
try:
    import contest_priority as CP
except Exception:                                     # noqa: BLE001 - 엔진이 없어도 회차는 돈다
    CP = None

# 🏆 공모전 최우선 1순위 — 4종 담당 공모전(data/dawn-contests.json)을 생산 은행 **맨 앞**에 연결한다.
#   2026-12-16 대표 지시 #42863·#42879·#43060: "가장 우선적으로 전체 앱에 공모전 다 추려서 가동시켜",
#   "공모전 작품은 만들면 내가 보게 해줘 그리고 승인받고 올려".
try:
    import dawn_contests as DC
except Exception:                                     # noqa: BLE001 - 파일이 없어도 회차는 돈다
    DC = None

# 🏆 1등 프리미엄 기준 (2026-12-16 대표 지시 #43570·#43583) — "목표는 1등이야. 허접한 거 만들지마
#   오로지 최고의 고퀄. 최상의 내용. 프리미엄급으로 진행시켜". 생산 프롬프트·품질 게이트·
#   승인대기 잠금이 같은 문장을 쓰도록 premium_gate 한 곳에서 읽는다.
try:
    import premium_gate as PG
except Exception:                                     # noqa: BLE001 - 없어도 회차는 돈다
    PG = None

# 🛒 무승인 0원 상품화 게이트 (2026-12-18 대표 지시 #49434) — "지금 애들 일한거 승인없이 다 그냥 상품화시켜"
#   저위험 0원 디지털 상품(개인정보 0건·저작권/법적 리스크 0건·유료결제/계약/전화 아님)은
#   aurora_productization 기준 통과 시 WAITING_APPROVAL 에 묶지 않고 바로 상품화·발행 대기열로 보낸다.
try:
    import aurora_product_gate as APG
except Exception:                                     # noqa: BLE001 - 없어도 회차는 돈다
    APG = None

# ─────────────────────────────────────────────────────────────────────────────
# 1. 무인 수익 콘텐츠·카피 (16종 중 회차마다 10건)
# ─────────────────────────────────────────────────────────────────────────────
CONTENT = [
    {
        "id": "c01-yearend",
        "kind": "블로그 글",
        "title": "2027 연말정산, 12월에 해두면 1월이 편해지는 7가지",
        "tags": ["연말정산", "2027", "블로그"],
        "est_min": 40,
        "body": """**제목안** ① 12월에 안 하면 1월에 두 배로 번거로워집니다 ② 연말정산, 지금 30분이면 끝나는 준비 ③ 회사가 알려주지 않는 연말정산 준비 순서

**도입(그대로 써도 됩니다)**
연말정산은 1월에 몰아서 하는 일이 아니라 12월에 미리 재료를 모아두는 일입니다. 지금 30분만 쓰면 1월에 서류를 다시 찾아 헤매는 시간을 아낄 수 있습니다.

**본문 뼈대**
1. 카드·의료·교육 사용 내역을 연말 전에 내려받아 한 폴더에 모읍니다.
2. 간소화자료에 잡히지 않는 항목(안경, 보청기 등)은 영수증을 미리 챙깁니다.
3. 부양가족 변동(취업·결혼·출생)을 회사에 미리 알립니다.
4. 월세 세액공제는 계약서·이체 내역이 필요하니 계좌 이체로 통일합니다.
5. 연금저축·IRP 납입은 12월 말까지 넣어야 그 해 공제에 들어갑니다.
6. 중도입사·퇴사가 있으면 전 직장 원천징수영수증을 받아 둡니다.
7. 내년에 바뀌는 요금(보험·통신·구독)을 12월에 정리해 둡니다.

**마무리**
공제 한도와 대상은 해마다 바뀌므로 국세청 안내와 회사 안내를 함께 확인하세요. 이 글은 준비 순서를 정리한 것이지 세액을 계산해 주는 것은 아닙니다.""",
        "cta": [
            {"label": "지원금·연말정산 가이드 (9,900원)", "url": "https://www.groble.im/products/kWwmFx"},
            {"label": "무료 계산기 10종", "url": "https://wewinjps.github.io/moneytools/"},
        ],
    },
    {
        "id": "c02-pin-budget3",
        "kind": "핀",
        "title": "핀 1장 — 「가계부는 3칸이면 충분합니다」",
        "tags": ["가계부", "핀", "저축"],
        "est_min": 15,
        "body": """**핀 제목안**
① 가계부는 3칸이면 충분합니다 ② 매달 새는 돈, 딱 3칸으로 찾는 법 ③ 가계부 앱을 지워도 되는 이유

**설명문(핀 설명란에 그대로)**
가계부를 오래 쓰는 비결은 많이 적는 게 아니라 적게 적는 것입니다. ① 들어온 돈 ② 나간 돈 ③ 남은 돈 — 이 세 칸만 매주 같은 요일에 적어 보세요. 항목을 20개로 나누면 3주를 못 넘기지만, 3칸은 3년을 갑니다. 카드값·고정비·변동비만 나눠도 새는 돈의 80%가 보입니다.

**이미지에 넣을 문구(3줄)**
- 가계부는 3칸이면 충분합니다
- 들어온 돈 · 나간 돈 · 남은 돈
- 매주 일요일, 5분

**해시태그**
#가계부 #가계부쓰는법 #저축 #짠테크 #재테크 #돈관리 #사회초년생 #2027가계부

**보드 이름** 돈 관리 첫걸음 / 월급 관리""",
        "cta": [
            {"label": "2027 가계부 트래커 ($9)", "url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
            {"label": "무료 가계부·복리 계산기", "url": "https://wewinjps.github.io/moneytools/"},
        ],
    },
    {
        "id": "c03-ebook-automation",
        "kind": "전자책 장",
        "title": "5호 AI 부업 3장 — 자동화로 남는 시간을 돈으로 바꾸는 4단계",
        "tags": ["전자책", "AI부업", "자동화"],
        "est_min": 50,
        "body": """**장 도입**
AI 부업이 오래 가지 않는 이유는 도구를 많이 알기 때문이 아니라, 한 번 하고 끝내기 때문입니다. 이 장은 반복되는 일을 '한 번 만들고 계속 돌아가게' 바꾸는 순서만 다룹니다.

**4단계**
1. **반복 찾기** — 지난 일주일 중 같은 동작을 세 번 이상 한 일을 적습니다(표 만들기, 문구 다듬기, 링크 정리).
2. **한 장으로 만들기** — 그 일을 입력 3개·출력 1개로 줄여 종이에 적습니다. 입력이 3개를 넘으면 아직 자동화할 때가 아닙니다.
3. **틀에 넣기** — 스프레드시트 수식, 메모 앱 템플릿, 정적 웹페이지 중 하나만 고릅니다. 셋을 동시에 하면 다 실패합니다.
4. **주 1회 점검** — 매주 같은 요일에 5분, 결과가 나왔는지만 봅니다. 안 나오면 도구를 늘리지 말고 입력을 줄입니다.

| 단계 | 걸리는 시간 | 남는 것 |
|---|---|---|
| 반복 찾기 | 20분 | 자동화 후보 3개 |
| 한 장으로 만들기 | 30분 | 입력·출력 정의 |
| 틀에 넣기 | 60분 | 계속 돌아가는 양식 1개 |
| 주 1회 점검 | 5분 | 고장 난 곳 조기 발견 |

**주의**
계정·결제가 걸린 자동화는 약관을 먼저 확인합니다. 자동 로그인·대량 발송은 계정 정지 사유가 될 수 있습니다.""",
        "cta": [
            {"label": "5호 AI 부업 가이드 (9,900원)", "url": "https://ctee.kr/place/moneyarchivelab"},
            {"label": "무료 웹툴 허브", "url": "https://wewinjps.github.io/moneytools/"},
        ],
    },
    {
        "id": "c04-copy-tracker",
        "kind": "상품 카피",
        "title": "영문 판매 페이지 카피 — 2027 Smart Budget Tracker",
        "tags": ["상품카피", "Gumroad", "영문"],
        "est_min": 25,
        "body": """**Headline (pick one)**
① Your 2027 budget, already built. ② Stop rebuilding your budget every January. ③ One spreadsheet. Twelve months. Zero guesswork.

**Subhead**
A ready-to-use budget and expense tracker for 2027 — set your income once, log spending weekly, and see what is actually left.

**Bullets**
- 12 monthly tabs + a yearly summary that updates itself
- Separate fixed / variable / irregular spending so leaks are visible
- Debt and savings trackers on the same sheet
- Works in Excel, Google Sheets, and Numbers
- No subscription, no account, no app to install
- Plain-English setup guide (10 minutes)

**First paragraph**
Most budgets fail in February, not January. This tracker is built for the month you stop caring: three columns to fill each week, one number to check. If the number is wrong, the sheet tells you where to look.

**Price anchor**
$9 — about the price of two coffees. One purchase, use it for every year.

**Note**
Refund and tax wording must follow the marketplace's own policy before publishing.""",
        "cta": [
            {"label": "Gumroad 트래커 ($9)", "url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
        ],
    },
    {
        "id": "c05-blog-jeonse",
        "kind": "블로그 글",
        "title": "전세 계약 전 5분 점검 — 등기·국세·보증보험 순서",
        "tags": ["전세", "계약", "체크리스트"],
        "est_min": 35,
        "body": """**도입**
전세 계약에서 사고는 '계약서를 잘못 써서'보다 '확인을 안 해서' 생깁니다. 계약금을 보내기 전 5분, 이 순서대로 확인하세요.

**5단계**
1. **등기부등본** — 인터넷등기소에서 열람합니다. 갑구에 가압류·경매개시결정이 있는지, 을구 채권최고액이 집값의 몇 %인지 봅니다.
2. **집주인 확인** — 등기부상 소유자와 계약 상대의 신분이 같은지 확인합니다. 대리인이라면 위임장과 인감증명서를 받습니다.
3. **국세 체납** — 국세청 홈택스에서 임대인의 국세·지방세 체납 열람 동의를 받아 확인합니다.
4. **보증보험 가능 여부** — HUG·HF 전세보증금반환보증 가입 조건(주택 가격, 선순위 채권)을 미리 조회합니다.
5. **특약 넣기** — '잔금일까지 근저당 설정 말소', '보증보험 불가 시 계약 해제'를 특약에 적습니다.

**마무리**
확인 결과는 캡처해 두고, 계약서 사본과 함께 보관하세요. 제도와 보증 조건은 바뀌므로 기관 안내를 최종 기준으로 삼습니다.""",
        "cta": [
            {"label": "전세·월세 사기예방 체크북 (9,900원)", "url": "https://www.groble.im/products/ztfAad"},
        ],
    },
    {
        "id": "c06-pin-jeonse",
        "kind": "핀",
        "title": "핀 1장 — 「계약금 보내기 전 5분 체크」",
        "tags": ["전세", "핀", "체크리스트"],
        "est_min": 15,
        "body": """**핀 제목안**
① 계약금 보내기 전, 5분만 확인하세요 ② 전세 계약 전 등기부등본 보는 순서 ③ 이것만은 꼭: 등기·국세·보증보험

**설명문**
전세 사고의 대부분은 계약서 문장이 아니라 확인 순서에서 갈립니다. ① 등기부등본 갑구·을구 ② 집주인 신분 ③ 국세 체납 ④ 보증보험 가입 가능 여부 ⑤ 특약 3줄. 이 다섯 가지만 순서대로 보면 됩니다. 확인한 화면은 캡처해서 계약서와 함께 보관하세요.

**이미지 문구**
- 계약금 보내기 전 5분
- 등기 → 국세 → 보증보험
- 캡처해서 보관

**해시태그**
#전세 #전세사기예방 #등기부등본 #전세보증금 #부동산 #계약서 #사회초년생 #이사""",
        "cta": [
            {"label": "전세 체크북 (9,900원)", "url": "https://www.groble.im/products/ztfAad"},
        ],
    },
    {
        "id": "c07-ebook-cheongyak",
        "kind": "전자책 장",
        "title": "6호 청약 4장 — 3년 로드맵 표 한 장",
        "tags": ["청약", "전자책", "내집마련"],
        "est_min": 45,
        "body": """**장 도입**
청약은 정보가 아니라 '순서'가 어려운 일입니다. 3년을 12분기로 나누면 지금 무엇을 해야 하는지가 한 줄로 보입니다.

| 시기 | 할 일 | 확인할 것 |
|---|---|---|
| 1분기 | 청약통장 유지·자동이체 확인 | 인정 납입 횟수·금액 |
| 2~4분기 | 지역·평형 후보 3개로 압축 | 해당 지역 공고 일정 |
| 5~8분기 | 특별공급 자격 점검(신혼·생애최초·다자녀) | 본인 해당 여부 |
| 9~12분기 | 자금 계획(중도금·잔금) 표 만들기 | 대출 한도·금리 |

**본문**
1. 통장은 '많이 넣기'보다 '빠짐없이'가 먼저입니다. 자동이체일을 월급일 다음 날로 맞춥니다.
2. 후보 지역은 3개를 넘기지 않습니다. 넘기면 공고를 하나도 안 읽게 됩니다.
3. 특별공급은 자격이 맞아도 서류가 걸립니다. 해당 시즌 전에 서류 목록을 뽑아 둡니다.
4. 중도금·잔금은 입주 2년 전에 표로 만듭니다. 그때 처음 계산하면 선택지가 없습니다.

**주의**
청약 제도와 특별공급 조건은 자주 바뀝니다. 이 표는 준비 순서이고, 최종 판단은 청약홈 공고로 확인하세요.""",
        "cta": [
            {"label": "6호 청약·줍줍 공략집 (9,900원)", "url": "https://ctee.kr/place/moneyarchivelab"},
        ],
    },
    {
        "id": "c08-copy-bundle",
        "kind": "상품 카피",
        "title": "번들 상품 소개문 — 가계부 + 부업 트래커 ($14)",
        "tags": ["상품카피", "번들", "Gumroad"],
        "est_min": 20,
        "body": """**누구에게**
월급은 들어오는데 왜 남지 않는지 모르는 사람, 부업을 시작했는데 얼마를 벌었는지 정리가 안 되는 사람.

**무엇이 들어 있나**
- 2027 Smart Budget & Expense Tracker ($9 상당)
- 2027 Side Hustle & Freelance Income Tracker ($9 상당)
- 두 파일을 함께 쓰는 1장짜리 사용 순서

**왜 묶었나**
돈이 새는 곳과 돈이 들어오는 곳은 같은 표에서 봐야 판단이 됩니다. 따로 사면 18달러, 함께 사면 14달러입니다.

**구매 후 3일 사용법**
1일차: 고정비만 입력합니다(20분). 2일차: 이번 달 부업 수입을 입력합니다(10분). 3일차: 남은 돈 한 줄을 확인합니다(1분).

**마무리 한 문장**
예산은 참는 기술이 아니라 보이는 기술입니다. 보이면 줄일 곳은 저절로 정해집니다.""",
        "cta": [
            {"label": "1·2호 번들 ($14)", "url": "https://moneyarchivelab.gumroad.com/l/freelancer-bundle-2027"},
        ],
    },
    {
        "id": "c09-blog-en-budget",
        "kind": "블로그 글",
        "title": "EN blog — How to Build a 2027 Budget That Survives February",
        "tags": ["영문블로그", "SEO", "budget"],
        "est_min": 40,
        "body": """**Title options**
1. How to Build a 2027 Budget That Survives February
2. The Three-Column Budget (and Why It Lasts)
3. A 2027 Budget You Can Keep With Five Minutes a Week

**Intro (ready to publish)**
Most budgets do not fail because people lack discipline. They fail because the budget needs too much attention in the one month attention is scarce. February is when the novelty is gone and the bills are not. A budget that survives it is small enough to update on a Sunday and specific enough to show one true number.

**Outline**
- Why annual budgets collapse in week six
- The three columns: money in, money out, money left
- Fixed, variable, irregular: the only three expense groups you need
- A five-minute weekly review (what to look at, what to ignore)
- What to do when the number is wrong
- When to move from a spreadsheet to an app (and when not to)

**Closing**
You do not need a better budget. You need a smaller one that still tells the truth in February.

**SEO**
keyword: 2027 budget template, three column budget, weekly budget review. Internal links: free budget calculator, tracker product page.""",
        "cta": [
            {"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"},
            {"label": "Smart Budget Tracker ($9)", "url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
        ],
    },
    {
        "id": "c10-pin-en-freelance",
        "kind": "핀",
        "title": "EN pin — 「The 3.3% freelance tax, in one picture」",
        "tags": ["핀", "영문", "프리랜서"],
        "est_min": 15,
        "body": """**Pin title options**
① What 3.3% actually takes from a freelance invoice ② Freelance invoice math, without the spreadsheet ③ The number freelancers forget to subtract

**Description**
In Korea, a 3.3% withholding is taken from most freelance payments: 3% income tax plus 0.3% local tax. On a 1,000,000 KRW invoice you receive 967,000 KRW. Knowing that number before you quote is the difference between a profitable project and a busy month.

**Image text**
- Invoice: 1,000,000 KRW
- Withholding: 33,000
- You receive: 967,000

**Hashtags**
#freelance #korea #freelancer #tax #invoicing #sidehustle #budget #moneytips

**Board** Freelance money / Korea business basics""",
        "cta": [
            {"label": "Side Hustle Tracker ($9)", "url": "https://moneyarchivelab.gumroad.com/l/side-hustle-tracker-2027"},
            {"label": "3.3% 계산기", "url": "https://wewinjps.github.io/moneytools/"},
        ],
    },
    {
        "id": "c11-newsletter",
        "kind": "뉴스레터",
        "title": "주간 5줄 메일 초안 — 제목·본문·CTA",
        "tags": ["뉴스레터", "이메일", "전환"],
        "est_min": 20,
        "body": """**제목 3안**
① 이번 주, 5분만 쓰면 1월이 편해집니다 ② 새는 돈 3곳만 찾았습니다 ③ 12월에 해두면 좋은 것 하나

**본문(5줄, 그대로 발송 가능)**
1. 이번 주는 연말정산 준비 순서를 정리했습니다.
2. 카드·의료·교육 내역을 한 폴더에 모으는 것만으로 1월이 달라집니다.
3. 월세 공제는 계약서와 이체 내역이 함께 있어야 인정됩니다.
4. 무료 계산기로 내 부담을 먼저 확인해 보세요. (링크)
5. 다음 주에는 청약 3년 표를 보내드립니다.

**P.S.**
답장으로 '연말정산'이라고 보내주시면 체크리스트 한 장을 보내드립니다.

**발송 팁**
화요일 오전 8시, 제목에 숫자를 하나 넣기, 링크는 본문에 2개까지만. 수신 거부 링크는 반드시 넣습니다.""",
        "cta": [
            {"label": "지원금·연말정산 가이드", "url": "https://www.groble.im/products/kWwmFx"},
        ],
    },
    {
        "id": "c12-idea-mart-waste",
        "kind": "상품 아이디어",
        "title": "마트 폐기·발주 손실 계산기 (정적 웹툴 1장)",
        "tags": ["마트", "웹툴", "소상공인"],
        "est_min": 60,
        "body": """**문제**
매장에서 폐기는 '아까운 것'으로만 기억되고 숫자로 남지 않습니다. 폐기 1건의 손실은 원가 그대로라, 하루 3건이면 한 달에 적지 않은 돈이 사라집니다.

**화면 3개**
1. **입력** — 품목, 매입 원가, 발주 수량, 판매 수량, 폐기 수량.
2. **결과** — 폐기율(%), 폐기 손실액, 남은 재고의 원가, 다음 발주 권장 수량.
3. **기록** — 오늘 입력을 브라우저에 저장해 주간 합계를 보여 줍니다(서버 없음).

**계산식 예시**
폐기율 = 폐기 수량 ÷ (판매 + 폐기) × 100. 폐기 손실액 = 폐기 수량 × 매입 원가.

**배포와 연결**
계산기는 무료로 공개하고, 하단에 '주간 발주표 템플릿'을 붙여 전자책·템플릿으로 연결합니다. 매장 1곳에서 먼저 써 보고 숫자가 나오면 그 사례를 소개 문구로 씁니다.

**첫 30분**
지금 매장에서 실제로 버리는 품목 3개를 적고, 그중 원가가 가장 센 것 하나로 입력 화면을 만듭니다.""",
        "cta": [
            {"label": "무료 웹툴 허브", "url": "https://wewinjps.github.io/moneytools/"},
            {"label": "돌파구 외주", "url": "https://dolpagu.com"},
        ],
    },
    {
        "id": "c13-shortform",
        "kind": "숏폼 스크립트",
        "title": "30초 숏폼 — 「가계부 3칸」 (촬영 없이 화면 녹화)",
        "tags": ["숏폼", "릴스", "가계부"],
        "est_min": 30,
        "body": """**0~3초 훅(대사)**
"가계부 앱, 3주 만에 지우셨죠?"

**3~15초**
"이유는 간단합니다. 칸이 너무 많아서요. 들어온 돈, 나간 돈, 남은 돈. 이 세 칸만 있으면 됩니다."

**15~25초**
"매주 일요일 5분. 카드값, 고정비, 변동비만 나눠서 적어 보세요. 새는 돈은 세 번째 칸에서 바로 보입니다."

**25~30초 CTA**
"3칸 가계부 양식, 프로필 링크에 있습니다."

**자막 5줄**
가계부 3주 만에 지웠다면 / 칸이 많아서입니다 / 들어온 돈·나간 돈·남은 돈 / 일요일 5분 / 양식은 프로필 링크

**만드는 법**
화면 녹화 + 자막만으로 만들 수 있습니다. 목소리는 직접 녹음하고, 배경음악은 저작권 없는 것만 씁니다.""",
        "cta": [
            {"label": "2027 가계부 트래커", "url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
        ],
    },
    {
        "id": "c14-title-test",
        "kind": "카피 테스트",
        "title": "유튜브 제목·썸네일 A/B 5안 (같은 영상)",
        "tags": ["유튜브", "제목", "실험"],
        "est_min": 20,
        "body": """**제목 5안**
1. 월급 250만원, 3년 뒤 통장에 얼마가 남을까
2. 가계부를 3주 만에 지운 이유
3. 새는 돈 3곳, 5분이면 찾습니다
4. 2027년, 이 3가지만 바꾸면 됩니다
5. 저축 못 하는 사람이 딱 하나 고쳐야 할 것

**썸네일 문구 5안**
① 3년 뒤 통장 ② 3칸이면 끝 ③ 새는 돈 3곳 ④ 딱 3가지 ⑤ 이거 하나

**왜 클릭되는가(각 1줄)**
숫자·기간·손실 회피가 들어간 제목이 먼저 뽑힙니다. '방법'보다 '결과'를 제목에 둡니다.

**테스트 순서**
1. 같은 영상에 제목 2개를 48시간씩 노출합니다(가능한 플랫폼에서).
2. 노출 대비 클릭률만 비교합니다. 조회수는 노출에 끌려 다닙니다.
3. 이긴 제목의 숫자·문장 구조를 다음 영상에 재사용합니다.""",
        "cta": [
            {"label": "무료 계산기 10종", "url": "https://wewinjps.github.io/moneytools/"},
        ],
    },
    {
        "id": "c15-cover-copy",
        "kind": "표지 카피",
        "title": "전자책 표지·뒤표지 카피 (제목 3안 포함)",
        "tags": ["전자책", "표지", "카피"],
        "est_min": 25,
        "body": """**표지 제목 3안**
① 12월에 끝내는 연말정산 ② 30분으로 끝내는 2027 연말정산 ③ 연말정산, 1월에 하면 늦습니다

**부제**
카드·의료·교육·월세, 순서대로 모으는 실전 체크리스트

**표지 하단 문구**
머니아카이브랩 | 2027년판

**뒤표지(4문단)**
1. 연말정산은 계산이 아니라 준비입니다. 12월에 모아둔 사람이 1월에 덜 고생합니다.
2. 이 책은 공제 항목을 나열하지 않습니다. 무엇을 어떤 순서로 모으면 되는지만 다룹니다.
3. 카드·의료·교육·월세·연금, 다섯 갈래로 정리했습니다.
4. 30분이면 끝납니다. 내려받아 한 번만 읽어 보세요.

**판형·가격 메모**
A5, 40쪽 내외, 9,900원. 표지는 시리즈 통일(같은 색 계열·같은 제목 위치)로 갑니다.""",
        "cta": [
            {"label": "크티 전자책 13종", "url": "https://ctee.kr/place/moneyarchivelab"},
        ],
    },
    {
        "id": "c16-affiliate-flow",
        "kind": "제휴 콘텐츠",
        "title": "무료 계산기 → 전자책 전환 글 (제휴 고지 포함)",
        "tags": ["제휴", "전환", "SEO"],
        "est_min": 30,
        "body": """**글 구조**
1. 문제 한 문장: "대출 이자가 얼마인지 매번 헷갈립니다."
2. 무료 계산기 3개를 순서대로 배치 — 대출 상환, 대환, 3.3% 원천징수.
3. 각 계산기 아래에 '이 숫자가 뜻하는 것' 2문장.
4. 마지막에 전자책 CTA 1개.

**전환 문장 3안**
① 계산은 여기서 끝내고, 줄이는 순서는 이 책에서 정리했습니다.
② 숫자를 봤다면 다음은 순서입니다. 40쪽이면 충분합니다.
③ 같은 계산을 12개월 표로 만들고 싶다면 이 파일을 쓰세요.

**배치 규칙**
계산기는 첫 화면에서 1개, 중간에 1개, CTA 바로 위에 1개. 한 글에 4개 이상 넣으면 아무도 안 누릅니다.

**측정**
링크에 UTM을 붙여 계산기 클릭과 상품 클릭을 따로 셉니다.

**주의**
제휴·광고 링크가 있으면 글 상단이나 하단에 고지를 넣습니다. 없는 척하는 글은 신뢰를 잃습니다.""",
        "cta": [
            {"label": "무료 계산기 10종", "url": "https://wewinjps.github.io/moneytools/"},
            {"label": "지원금·연말정산 가이드", "url": "https://www.groble.im/products/kWwmFx"},
        ],
    },
    # ── 퍼블릭 도메인 명저 완역·해설 (매 회차 1건 이상) ──
    {
        "id": "c17-tr-pd-24hours",
        "kind": "번역·해설 장",
        "title": "『하루 24시간을 쓰는 법』(1908, 퍼블릭 도메인) 해설판 3장 — 오늘 30분을 되찾는 법",
        "tags": ["번역", "퍼블릭도메인", "전자책"],
        "est_min": 70,
        "body": """**원저 범위** 아놀드 베넷 『How to Live on 24 Hours a Day』(1908). 저작권 보호 기간이 끝난 퍼블릭 도메인 원문만 사용하고, 번역·해설·예시는 전부 새로 씁니다.

**이번 장 구성(3장)**
1. **하루의 저축** — 일과 잠을 뺀 8시간이 왜 '남는 시간'이 아니라 '쓸 수 있는 전부'인지.
2. **저녁 90분** — 돌아온 뒤 첫 15분을 어떻게 쓰느냐가 나머지 75분을 정한다.
3. **주말 반나절** — 토요일 오전 3시간을 '미리 정해 둔 한 가지'에 쓰는 법.

**번역 원칙**
- 직역을 기본으로 하되 오늘 날짜에 맞는 생활 어휘로 바꿉니다(예: 'evening' → '퇴근 후'가 아니라 '저녁 8시 이후').
- 원문의 비유는 살리고, 시대가 지난 예시는 같은 뜻의 현대 사례로 바꿉니다.
- 원문 인용은 3문장 이내로 줄이고, 해설을 더 길게 둡니다.

**오늘 적용 3문장(책 마지막 페이지용)**
① 오늘 저녁 8시부터 30분은 화면 없는 시간으로 정한다.
② 그 30분에 할 일은 하나만 적는다.
③ 못 지켰으면 다음 날 같은 시간에 다시 시작한다.

**해설 포인트**
이 책이 오래 읽히는 이유는 의지가 아니라 '시간표'를 다루기 때문입니다. 그래서 우리 판에는 시간표 양식 한 장을 부록으로 붙입니다.

**저작권 검증**
- 원문 출처(Project Gutenberg 등)와 판본 연도를 표지 다음 장에 적습니다.
- 2차 번역·해설·표지·삽화는 전부 자체 제작(외부 이미지 0건).
- 원저자 이름은 '지은이'로, 해설자는 '옮기고 풀어 쓴 사람'으로 구분 표기합니다.""",
        "cta": [
            {"label": "크티 전자책 전체", "url": "https://ctee.kr/place/moneyarchivelab"},
            {"label": "검로드 번역 명저", "url": "https://moneyarchivelab.gumroad.com"},
        ],
    },
    {
        "id": "c18-tr-pd-wealth-workbook",
        "kind": "번역·해설 워크북",
        "title": "『부자가 되는 과학』(1910, PD) 동반 워크북 2장 — 30일 체크리스트",
        "tags": ["번역", "워크북", "퍼블릭도메인"],
        "est_min": 60,
        "body": """**왜 워크북인가** 완역본은 이미 팔고 있습니다. 같은 원문을 '읽고 끝내지 않게' 만드는 동반 워크북을 붙이면 단품보다 묶음 상품이 됩니다.

**2장 구성**
- 1장 **오늘 한 가지만 정하기**: 원문의 '명확한 목표' 개념을 30일 표로 바꿉니다. 하루 한 칸, 1분.
- 2장 **쓰는 대로 남기**: 지출·시간·사람 셋 중 하나만 매일 한 줄 기록.

**30일 표 설계**
| 주 | 주제 | 매일 1분 | 주말 10분 |
|---|---|---|---|
| 1주 | 목표 한 문장 | 한 문장 다시 쓰기 | 지난 7일 중 지킨 날 세기 |
| 2주 | 쓰는 곳 알아채기 | 한 줄 기록 | 가장 큰 지출 1개 표시 |
| 3주 | 줄일 것 하나 | 그 하나만 안 쓰기 | 아낀 금액 계산 |
| 4주 | 남긴 것을 옮기기 | 아낀 금액의 절반을 다른 곳으로 | 다음 달 표 채우기 |

**판매 문구**
"완역본을 읽었는데 바뀐 게 없다면, 필요한 건 다음 장이 아니라 표 한 장입니다."

**저작권 검증**
원문 인용은 2문장 이내, 표·해설·문구는 자체 창작. 표지에 '공식 해설판 아님'을 명시해 오인을 막습니다.""",
        "cta": [
            {"label": "검로드 번역 명저", "url": "https://moneyarchivelab.gumroad.com"},
            {"label": "크티 전자책 전체", "url": "https://ctee.kr/place/moneyarchivelab"},
        ],
    },
    # ── 해외 무재고 굿즈 (Spreadshirt·Printful·마플샵) ──
    {
        "id": "c19-good-spreadshirt",
        "kind": "굿즈 문구",
        "title": "Spreadshirt 영문 문구 12종 — 재고 0원, 도안은 글자만",
        "tags": ["굿즈", "Spreadshirt", "영문"],
        "est_min": 45,
        "body": """**원칙** 남의 브랜드·캐릭터·명언을 쓰지 않습니다. 아래 12개는 전부 이 자리에서 새로 쓴 짧은 문구입니다. 글자만 쓰면 도안 저작권 문제도, 재고도 없습니다.

**12종(티셔츠·머그 공용)**
1. Small budget. Clear head.
2. Paid once. Used daily.
3. My spreadsheets have spreadsheets.
4. Rent first. Coffee second.
5. Quiet money, loud peace.
6. Bought less. Kept more.
7. Sunday is for the numbers.
8. Debt is a draft, not a verdict.
9. Save small. Sleep well.
10. The list wins.
11. One page. One plan.
12. Nothing new this month.

**배치 가이드**
- 가슴 중앙 1줄, 글자 높이 25~30mm. 두 줄이 되면 폰트 크기를 줄이지 말고 문구를 줄입니다.
- 잉크는 검정 1도 또는 흰색 1도만. 색을 늘리면 인쇄 단가와 불량이 함께 늘어납니다.
- 머그는 손잡이 반대면 중앙, 위에서 40% 지점.

**태그(영문)**
minimal, budget, planner, finance, gift, graduation, coworker, simple life, typography, mug, tshirt, sticker

**판매 메모**
가격은 플랫폼 기본가 + 소액 마진으로 시작합니다. 첫 10건은 '선물' 키워드가 붙은 디자인이 먼저 팔립니다.""",
        "cta": [
            {"label": "마플샵 굿즈", "url": "https://marpple.shop/kr/moneyarchivelab"},
            {"label": "Spreadshirt(직접 등록)", "url": "https://www.spreadshirt.com"},
        ],
    },
    {
        "id": "c20-good-printful",
        "kind": "굿즈 도안 기획",
        "title": "Printful 무재고 5종 — 자체 도안 SVG·인쇄 크기·색 수 제한표",
        "tags": ["굿즈", "Printful", "무재고"],
        "est_min": 60,
        "body": """**상품 5종과 도안**
| 상품 | 도안 | 인쇄 영역 | 색 수 |
|---|---|---|---|
| 머그 | 동그라미 3개 + 손글씨 한 줄 | 200×80mm | 2도 |
| 토트백 | 격자 위 동전 1개 | 280×280mm | 1도 |
| 후드 | 등면 작은 표식 1개 | 250×250mm | 1도 |
| 스티커 | 8컷 세트(표정 8종) | 50×50mm | 3도 |
| 포스터 | 숫자 표 한 장 | A3 | 2도 |

**도안 규칙**
- 모든 선은 직접 그린 도형만 사용(폰트는 상업 이용 가능한 무료 라이선스 확인).
- 인쇄 영역 밖 3mm는 안전 여백으로 비웁니다.
- 후드·토트는 원단 색이 비치므로 흰 잉크 1도 + 검정 1도 조합만 씁니다.

**0원 검증**
샘플 주문 없이 목업 이미지로 먼저 올립니다. 첫 판매가 들어온 뒤에만 실물 1개를 주문합니다.

**금지**
연예인 사진, 스포츠 구단 로고, 유행하는 캐릭터 밈, 타사 슬로건 인용 — 하나라도 섞이면 계정 정지 사유입니다.""",
        "cta": [
            {"label": "Printful 시작", "url": "https://www.printful.com"},
            {"label": "마플샵 굿즈", "url": "https://marpple.shop/kr/moneyarchivelab"},
        ],
    },
    # ── 비AI 이모티콘 시리즈 ──
    {
        "id": "c21-emoji-concepts",
        "kind": "이모티콘 컨셉",
        "title": "콩몽이 시즌2 24컷 — 표정 12 + 동작 12 컨셉표(카카오 규격 체크)",
        "tags": ["이모티콘", "콩몽이", "캐릭터"],
        "est_min": 80,
        "body": """**시리즈 원칙** 손으로 그린 캐릭터 한 마리를 유지합니다. AI 생성 얼굴을 섞지 않습니다(시즌1에서 얼굴이 달라진 컷이 나와 반려된 이력).

**표정 12**
좋아(웃음) · 조금 좋아 · 최고 · 졸림 · 배고픔 · 억울 · 당황 · 삐침 · 감동 · 응원 · 인사 · 잘 자

**동작 12**
박수 · 엄지 · 뛰기 · 뒹굴기 · 숨기 · 엿보기 · 커피 · 책 · 청소 · 계산 · 기다림 · 안녕

**카카오 규격 체크(제출 전)**
- [ ] 24컷(정지) 또는 16컷(움직임) 중 하나로 통일
- [ ] PNG 투명 배경, 컷당 360×360px
- [ ] 캐릭터가 컷마다 같은 비율(머리 크기·몸 길이 고정)
- [ ] 대사는 8자 이내, 표준어
- [ ] 다른 상표·캐릭터와 닮지 않았는지 3컷씩 대조

**톤 가이드**
말줄임표를 쓰지 않습니다. 짧고 다정하게. 예: "고마워!" "좀 있다!" "잘 자~"

**다음 단계**
2차 시리즈는 계절(봄·여름) 12컷으로 쪼개 출시합니다. 24컷 한 번보다 12컷 두 번이 노출이 깁니다.""",
        "cta": [
            {"label": "마플샵 스티커", "url": "https://marpple.shop/kr/moneyarchivelab"},
            {"label": "콩몽이 스티커(검로드)", "url": "https://moneyarchivelab.gumroad.com"},
        ],
    },
    {
        "id": "c22-emoji-motion",
        "kind": "이모티콘 모션 카피",
        "title": "이모티콘 움직임 3종 대사 — 눈 깜빡·고개 갸웃·통통",
        "tags": ["이모티콘", "모션", "카피"],
        "est_min": 35,
        "body": """**움직임 3종**
1. **눈 깜빡(0.6초)** — 대기·동의. 대사: "응", "알겠어", "여기 있어"
2. **고개 갸웃(0.8초)** — 의문·배려. 대사: "왜?", "괜찮아?", "뭐라고?"
3. **통통(0.5초 2회)** — 기쁨·재촉. 대사: "가자!", "좋아!", "빨리~"

**제작 메모**
- 움직임은 2~3프레임이면 충분합니다. 프레임을 늘리면 용량만 커집니다.
- 시작과 끝 프레임을 같게 해 반복 재생이 어색하지 않게 합니다.
- 대사는 움직임의 세기와 맞춥니다(작은 움직임에 느낌표 금지).

**카톡 제출 체크**
움직임 16컷 세트는 컷마다 360×360, 파일당 100KB 안팎. 미리보기 GIF로 전체 리듬을 확인합니다.

**확장**
같은 캐릭터로 '출근'·'퇴근' 짧은 시리즈를 만들면 브랜드 인지가 이어집니다.""",
        "cta": [
            {"label": "마플샵 스티커", "url": "https://marpple.shop/kr/moneyarchivelab"},
        ],
    },
    # ── 어도비 스톡 고수요 이미지 ──
    {
        "id": "c23-stock-plan",
        "kind": "스톡 이미지 기획",
        "title": "어도비 스톡 고수요 10컷 — 모델 없이 찍는 생활 소재",
        "tags": ["어도비스톡", "이미지", "무료제작"],
        "est_min": 50,
        "body": """**왜 모델 없이인가** 초상권 동의서가 필요 없는 컷은 촬영·등록이 빠르고 반려가 적습니다.

**10컷 목록**
1. 아침 책상 — 노트·펜·컵, 창빛
2. 영수증 더미와 계산기(손만)
3. 냉장고 문을 연 손(얼굴 없음)
4. 시장 바구니와 채소
5. 가계부 앱 화면 대신 종이 표(손글씨)
6. 이어폰·출근 가방 정물
7. 비 오는 창가와 커피
8. 주방 저울과 소분 용기
9. 박스 테이프·택배 상자(온라인 판매)
10. 형광펜으로 표시한 달력

**촬영 규칙**
- 자연광 + 흰 벽 1장이면 충분. 플래시 금지.
- 손·소품만 나오게 하고 사람 얼굴·명찰·로고는 넣지 않습니다.
- 같은 구도를 세로·가로 두 번 찍어 2컷으로 씁니다.

**키워드 25개(영문)**
budget, planning, receipt, calculator, desk, morning, coffee, notebook, grocery, market, kitchen, scale, container, package, delivery, calendar, saving, finance, home office, minimal, still life, natural light, cozy, routine, lifestyle

**등록 메모**
제목은 8단어 이내, 키워드 25~30개. 같은 시리즈는 색감을 통일해 묶음으로 보이게 합니다.""",
        "cta": [
            {"label": "어도비 스톡(직접 등록)", "url": "https://stock.adobe.com"},
            {"label": "무료 계산기 10종", "url": "https://wewinjps.github.io/moneytools/"},
        ],
    },
    {
        "id": "c24-stock-series",
        "kind": "스톡 이미지 시리즈",
        "title": "어도비 스톡 시리즈 「동네 가게의 하루」 6컷 — 초상권 0건 구성",
        "tags": ["어도비스톡", "시리즈", "소상공인"],
        "est_min": 55,
        "body": """**시리즈 콘셉트** 얼굴 없이 '가게의 손'만 담습니다. 소상공인·자영업 관련 검색에 붙는 실사 컷입니다.

**6컷**
1. 계산대 위 카드 단말기와 영수증
2. 진열대에 상품을 채우는 손
3. 장부에 숫자를 적는 손
4. 포장 봉투에 테이프 붙이는 손
5. 가게 셔터와 아침 햇빛
6. 메뉴판을 닦는 손

**공통 규칙**
- 간판·상표·전화번호가 보이면 촬영 후 잘라냅니다.
- 손톱·소매 등 개인 식별 요소를 최소화합니다.
- 같은 매장에서 6컷을 다 찍어 색감을 맞춥니다.

**키워드**
small business, shop owner, retail, counter, receipt, shelf, restock, ledger, packaging, shutter, menu board, morning, local store, korea, hands only

**수익 메모**
스톡은 건당 단가가 낮지만 계속 팔립니다. 6컷을 3번(가게·주방·사무) 반복하면 18컷이 됩니다.""",
        "cta": [
            {"label": "어도비 스톡(직접 등록)", "url": "https://stock.adobe.com"},
        ],
    },
    # ── 숏폼 대본 ──
    {
        "id": "c25-short-reels",
        "kind": "숏폼 스크립트",
        "title": "릴스·틱톡 15초 대본 3편 — 첫 3초 훅 5종 포함",
        "tags": ["숏폼", "릴스", "틱톡"],
        "est_min": 40,
        "body": """**훅 5종(첫 3초에 말할 문장)**
① "월급 들어오면 제일 먼저 이걸 봅니다."
② "가계부 앱, 지우세요."
③ "3만원이 매달 사라지는 이유, 30초에 보여드립니다."
④ "이 표 한 장이면 다음 달은 다릅니다."
⑤ "적게 벌어도 남는 사람의 공통점."

**대본 1 — 「3칸 가계부」 (15초)**
- 0~3초: 훅 ② + 손으로 앱 삭제 화면
- 3~9초: 종이에 세 칸 그리기(들어온 돈·나간 돈·남은 돈)
- 9~13초: "매주 일요일 5분이면 끝."
- 13~15초: "표는 고정 댓글에."

**대본 2 — 「영수증 한 장」 (15초)**
- 0~3초: 영수증을 펼치며 훅 ③
- 3~10초: 같은 항목 3개에 동그라미
- 10~15초: "한 달이면 3만원. 계산은 프로필 링크."

**대본 3 — 「연말정산 12월」 (15초)**
- 0~3초: 달력 12월을 가리키며 "지금 안 하면 1월에 두 배."
- 3~11초: 서류 3개를 순서대로 내려놓기
- 11~15초: "순서는 고정 댓글에 정리했습니다."

**촬영 없이 만드는 법**
화면 녹화 + 손 촬영 + 자막. 얼굴·목소리 없이도 됩니다. 배경음은 상업 이용 가능한 무료 음원만.""",
        "cta": [
            {"label": "무료 계산기 10종", "url": "https://wewinjps.github.io/moneytools/"},
            {"label": "2027 가계부 트래커", "url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
        ],
    },
    # ── 무료 웹툴·계산기 기획 ──
    {
        "id": "c26-webcalc-delivery",
        "kind": "웹툴 기획",
        "title": "소포장 납품 마진 계산기 — 원가·배송·수수료 넣으면 남는 돈",
        "tags": ["웹툴", "계산기", "소상공인"],
        "est_min": 70,
        "body": """**누구에게** 소포장 떡·반찬·농산물을 납품하려는 소상공인과 마트 담당자.

**입력 5개**
① 재료 원가(개당) ② 포장재 ③ 개당 인건비(분 단위 × 시급) ④ 배송비(회차) ⑤ 판매처 수수료율

**출력 4개**
- 개당 총원가
- 손익분기 판매가(수수료 포함)
- 30개·50개·100개 주문 시 남는 돈
- "이 가격 아래로는 팔지 마세요" 한 줄

**계산식(공개)**
총원가 = 재료 + 포장 + 인건비 + (배송비 ÷ 수량)
최소가 = 총원가 ÷ (1 − 수수료율)
남는 돈 = (판매가 × (1 − 수수료율) − 총원가) × 수량

**화면 설계**
한 화면, 숫자 입력 5칸, 결과 표 3행. 로그인·저장 없이 브라우저에서만 계산(개인정보 0).

**배포**
기존 무료 계산기 허브에 한 장으로 붙입니다. 정적 페이지라 서버 비용 0원.

**주의**
수수료율·배송비는 계약마다 다르므로 직접 입력하게 하고, 결과에는 '추정' 표기를 넣습니다.""",
        "cta": [
            {"label": "무료 계산기 허브", "url": "https://wewinjps.github.io/moneytools/"},
            {"label": "마트 납품 안내", "url": "https://wewinjps.github.io/nighthawk-command/"},
        ],
    },
    {
        "id": "c27-webcalc-tax",
        "kind": "웹툴 기획",
        "title": "3.3% vs 8.8% 원천징수 비교 계산기 — 프리랜서·개인사업자",
        "tags": ["웹툴", "계산기", "세금"],
        "est_min": 60,
        "body": """**왜 필요한가** 같은 100만원 외주라도 3.3%로 떼는 경우와 사업자로 8.8%(부가세 포함)로 처리하는 경우 실수령이 다릅니다. 사람들이 매번 검색합니다.

**입력** 외주 금액, 유형(프리랜서 3.3% / 일반과세 사업자 / 간이과세), 경비율(선택)

**출력**
- 원천징수액
- 실수령액
- 다음 해 5월에 다시 낼 수 있는 금액(추정)
- 두 유형 차액 한 줄

**표현 원칙**
- '세금이 얼마입니다'가 아니라 '떼고 남는 금액은 얼마입니다'로 씁니다.
- 모든 결과에 '추정 · 세무 신고는 전문가 확인' 문구를 붙입니다.
- 단정하는 절세 표현을 쓰지 않습니다.

**확장**
같은 화면에 '월 3건 기준 연간 표'를 붙이면 전자책 CTA가 자연스럽게 붙습니다.

**배포**
정적 페이지 1장, 서버 0원. 모바일에서 숫자 키패드가 바로 뜨게 inputmode="decimal".""",
        "cta": [
            {"label": "무료 계산기 허브", "url": "https://wewinjps.github.io/moneytools/"},
            {"label": "5호 AI 부업 가이드", "url": "https://ctee.kr/place/moneyarchivelab"},
        ],
    },
    # ── 노션·엑셀 템플릿 ──
    {
        "id": "c28-notion-shop-stock",
        "kind": "노션 템플릿",
        "title": "노션 「동네 가게 재고·발주」 — DB 3개·뷰 4개 설계",
        "tags": ["노션", "템플릿", "재고"],
        "est_min": 75,
        "body": """**DB 3개**
1. **상품**: 이름 · 분류 · 단가 · 안전재고 · 현재고 · 유통기한
2. **발주**: 날짜 · 거래처 · 상품(관계) · 수량 · 단가 · 입고 여부
3. **판매**: 날짜 · 상품(관계) · 수량 · 판매가 · 채널

**뷰 4개**
- 오늘 발주할 것: 현재고 ≤ 안전재고 필터
- 유통기한 임박: 7일 이내 정렬
- 이번 달 판매 합계: 표 + 합계
- 거래처별 발주: 그룹화

**수식 예시**
현재고 자동 = 입고 합계 − 판매 합계 (rollup 2개)
남은 일수 = 유통기한 − 오늘

**판매 문구**
"엑셀은 켜야 하지만, 노션은 열면 오늘 할 일이 보입니다."

**0원·저작권**
노션 무료 플랜에서 동작하는 범위로만 만듭니다. 템플릿 문구·구조는 자체 설계이고 스크린샷도 직접 찍습니다.

**가격**
$9. 팀 10인 라이선스는 별도 $29로 묶어 B2B 문의를 받습니다.""",
        "cta": [
            {"label": "검로드 템플릿", "url": "https://moneyarchivelab.gumroad.com"},
        ],
    },
    {
        "id": "c29-excel-ebook-sales",
        "kind": "엑셀 템플릿",
        "title": "엑셀 「전자책 판매 추적」 — 채널 6곳·수식 8개·월 요약",
        "tags": ["엑셀", "템플릿", "판매관리"],
        "est_min": 65,
        "body": """**시트 3장**
1. **판매입력**: 날짜 · 채널 · 상품 · 수량 · 단가 · 통화 · 환율 · 수수료율
2. **월요약**: 채널별 수량·매출·수수료·실수령(SUMIFS)
3. **상품요약**: 권별 판매량·평균가·환불 수

**수식 8개(설명 포함)**
- 실수령 = 단가×수량×(1−수수료율)×환율 → 원화
- 채널별 매출 = SUMIFS(…)
- 환불 반영 = SUMIFS(상태="환불")
- 이번 달 = EOMONTH 기준
- 누적 = SUM($E$2:E2)
- 최다 채널 = INDEX/MATCH(MAX)
- 평균 판매가 = AVERAGEIF
- 남은 재고 없음 → '재고 개념 없음' 표기

**설계 원칙**
- 입력은 한 행에 한 판매. 채널명은 드롭다운으로 고정.
- 통화가 섞여도 환율 칸 하나로 원화 통일.
- 수식이 깨지지 않게 병합 셀 금지.

**가격**
$9, 가계부 트래커와 $14 번들. 구매자는 '엑셀 초보'가 많으니 첫 시트에 3줄 사용법을 넣습니다.""",
        "cta": [
            {"label": "검로드 $9 트래커", "url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
            {"label": "1·2호 번들 $14", "url": "https://moneyarchivelab.gumroad.com/l/freelancer-bundle-2027"},
        ],
    },
    # ── AI 프롬프트 팩 ──
    {
        "id": "c30-prompt-pack-blog",
        "kind": "AI 프롬프트 팩",
        "title": "AI 프롬프트 팩 20 — 블로그·상세페이지·숏폼(무료 모델용)",
        "tags": ["프롬프트", "AI", "템플릿"],
        "est_min": 50,
        "body": """**구성 20개**
- 블로그 7: 제목 10안, 도입 3안, 소제목 구조, 표 만들기, 마무리 CTA, 요약 3줄, 태그 15개
- 상세페이지 7: 혜택 3줄, 대상 3명, 반론 3개와 답, FAQ 5개, 가격 정당화, 구매 망설임 처리, 비교표
- 숏폼 6: 훅 5안, 15초 대본, 자막 8줄, 썸네일 문구, 댓글 유도, 시리즈 기획

**프롬프트 형식(모든 항목 공통)**
```
역할: 10년 차 한국어 카피라이터
입력: 상품/주제 = { }
조건: ① 20자 이내 ② 과장·보장 표현 금지 ③ 숫자는 내가 준 것만
출력: 번호 목록 5개, 각 항목 아래 '왜 이 문장인지' 한 줄
```

**왜 파는가**
사람들은 프롬프트 '문장'이 아니라 '내 상품에 맞춘 틀'을 삽니다. 그래서 입력 칸을 비워 두고, 예시 3개를 채워 넣습니다.

**저작권**
전부 이 자리에서 새로 쓴 문장입니다. 유료 모델 전용 기능에 기대지 않아 무료 모델에서도 돌아갑니다.

**가격** $7. 블로그 무료 글 1편에 5개를 공개하고 나머지는 상품으로.""",
        "cta": [
            {"label": "검로드 템플릿", "url": "https://moneyarchivelab.gumroad.com"},
            {"label": "캡틴 AI", "url": "https://wewinjps.github.io/captain-ai/"},
        ],
    },
    {
        "id": "c31-prompt-pack-shop",
        "kind": "AI 프롬프트 팩",
        "title": "AI 프롬프트 팩 — 영문 리스팅·상품 사진 설명·CS 답변 15개",
        "tags": ["프롬프트", "영문", "해외판매"],
        "est_min": 45,
        "body": """**영문 리스팅 6**
- 제목 공식(Title: keyword + benefit + format)
- 불릿 5개(문제 → 기능 → 결과)
- 검색 태그 13개
- 상품 설명 3문단
- 환불·라이선스 안내문
- 짧은 이메일 제목 5안

**상품 사진 설명 4**
- 목업 장면 묘사
- 대체 텍스트(접근성)
- 이미지 안 문구 3줄
- 컬러·질감 설명

**CS 답변 5**
- 파일을 못 받았다는 문의
- 환불 요청(정책 범위)
- 사용법 질문
- 라이선스 문의
- 리뷰 요청(구매 후 3일)

**공통 규칙**
영문은 짧은 문장, 숫자는 입력값만, 'best/guaranteed' 같은 과장 표현 금지(플랫폼 정책 위반 소지).

**판매 방식**
영문 PDF 1개 + 복사용 TXT. $9. 검로드 영문 상품과 묶어 상호 연결합니다.""",
        "cta": [
            {"label": "검로드", "url": "https://moneyarchivelab.gumroad.com"},
            {"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"},
        ],
    },
    # ── 블로그·핀 유입 카피 ──
    {
        "id": "c32-blog-naver-daegu",
        "kind": "블로그 글",
        "title": "네이버 블로그 — 「대구 소상공인 2027 지원금, 12월에 확인할 3곳」",
        "tags": ["네이버블로그", "대구", "지역검색"],
        "est_min": 45,
        "body": """**제목안**
① 대구 소상공인 2027 지원금, 12월에 확인할 3곳 ② 대구 사장님이 12월에 꼭 보는 지원사업 ③ 점포 임대료·인건비, 지원으로 줄이는 순서

**본문 구조(지역 키워드 우선)**
1. 도입: "대구에서 가게를 하면 매달 나가는 돈은 같은데, 공고는 매주 바뀝니다."
2. 확인처 3곳: 대구시청 고시·공고 / 서구청 공지 / 소상공인시장진흥공단 지원사업
3. 12월에 해두면 좋은 것: 사업자등록증·매출증빙·임대차계약서 스캔
4. 신청 순서 4단계: 요건 확인 → 서류 → 온라인 접수 → 결과 확인
5. 마무리: "이번 주에는 1곳만 열어 보세요."

**지역 SEO 메모**
- 제목·첫 문단·소제목에 '대구'를 3회 이내로 자연스럽게.
- 사진은 직접 찍은 매장·서류 사진(남의 사진 금지).
- 지도·주소는 공개 기관 정보만.

**주의**
지원 금액·자격은 공고마다 다르므로 단정하지 않고 '공고 원문 확인'으로 적습니다. 세액·보조금 확정 표현 금지.""",
        "cta": [{"label": "대구시 고시·공고", "url": "https://www.daegu.go.kr"}],
    },
    {
        "id": "c33-pin-etsy-en",
        "kind": "핀",
        "title": "핀터레스트 영문 핀 3장 — budget template·teacher planner 보드",
        "tags": ["핀터레스트", "영문", "템플릿"],
        "est_min": 30,
        "body": """**핀 1 — Budget template**
- 제목: The 3-column budget that actually lasts
- 설명: Three columns. One weekly check-in. That is the whole system. Free calculators in the link.
- 이미지 문구: IN · OUT · LEFT / 5 minutes on Sunday

**핀 2 — Expense tracker**
- 제목: Stop rebuilding your spreadsheet every January
- 설명: A 2027 tracker with 12 monthly tabs and a yearly summary that updates itself.
- 이미지 문구: 2027, already built.

**핀 3 — Teacher/planner**
- 제목: A planner page that survives week three
- 설명: One page per week, three priorities, one review line.
- 이미지 문구: Three things. Not thirty.

**보드 설계**
- Board 1: Budget & Saving (핀 1·2)
- Board 2: Printables & Planners (핀 3)
- Board 3: Small Business (마트·가게 소재)

**규칙**
이미지는 1000×1500 세로, 글자는 5단어 이내, 링크는 상품 페이지 하나로만. 같은 이미지에 문구만 바꾼 핀을 3장 이상 올리지 않습니다(스팸 판정).

**해시태그** #budgetplanner #expensetracker #printableplanner #smallbusinesstips""",
        "cta": [
            {"label": "2027 트래커 $9", "url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
            {"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"},
        ],
    },
    # ── 전자책 장(국내 주제·자체 경험) ──
    {
        "id": "c34-ebook-mart-display",
        "kind": "전자책 장",
        "title": "전자책 장 — 마트 점장의 진열·발주 노하우를 소상공인용 10쪽으로",
        "tags": ["전자책", "소상공인", "진열"],
        "est_min": 70,
        "body": """**누구에게** 동네 가게·소규모 매장을 시작했지만 진열과 발주를 감으로 하는 사람.

**10쪽 구성**
1. 진열은 예쁘게가 아니라 '손이 닿는 순서'입니다.
2. 잘 팔리는 자리 3곳(눈높이·계산대 앞·출입문 안쪽)
3. 발주는 판매량이 아니라 '남은 일수'로 합니다.
4. 유통기한 임박 상품을 버리지 않고 처리하는 4단계
5. 폐기 손실을 줄이는 소분·묶음 판매
6. 주말과 평일의 발주량 차이
7. 직원이 바뀌어도 유지되는 진열 기준서 한 장
8. 손님이 먼저 묻는 것 5가지와 답 위치
9. 월 1회 30분 매장 점검표
10. 다음 달 발주 달력

**개인정보·기밀 0건 원칙**
- 근무처 이름·거래처·매출 수치는 쓰지 않습니다. 일반화한 원칙과 예시만.
- 사진은 직접 그린 도식과 무료 소재만.

**판매 문구**
"10년 매장에서 배운 것을 10쪽으로 줄였습니다."

**가격** 9,900원. 마트·소상공인 지원사업 자료로도 재사용합니다.""",
        "cta": [
            {"label": "크티 전자책 전체", "url": "https://ctee.kr/place/moneyarchivelab"},
            {"label": "마트 업무 자료", "url": "https://wewinjps.github.io/nighthawk-command/"},
        ],
    },
    # ── 판매 연결(2026-12-12) — '만들었다'에서 끝나지 않고 '올렸다·판다'까지 가는 카드 ──
    #    대표 지시: "전자책·굿즈·번역본 판매·번역 업무까지 팔 수 있는 것들을 모두 제대로 돌리게".
    #    구분: 만든 원고(c17·c18·c34) → 이 카드들로 '등록·가격·정산'을 한 번에 마감한다.
    {
        "id": "c40-ebook-sell",
        "kind": "전자책 판매 연결",
        "title": "전자책 4채널 동시 등록 — 크티·검로드·Gumroad·Google Play 북스 체크리스트",
        "tags": ["전자책", "판매", "검로드", "크티", "Gumroad"],
        "est_min": 60,
        "body": """**목표** 원고·표지가 끝난 책을 4개 스토어에 같은 날 올리고, 가격과 소개를 통일합니다. 4곳을 한 번에 올리면 '어디서 팔릴지'를 기다리지 않아도 됩니다.

**0단계 — 올리기 전 공통 준비(20분)**
- 파일 3종: 표지 PNG(1600×2400) · 본문 PDF(A4, 폰트 포함) · 미리보기 3장(표지·목차·첫 장).
- 저작권 표기: 표지 다음 장에 '지은이·옮긴이·발행일·판본'을 넣습니다. 퍼블릭 도메인 원문이면 원전 출처와 판본 연도를 함께 적습니다.
- 소개글 3종 길이: 한 줄(20자) · 세 문단(300자) · 상세(800자). 같은 문장을 4곳에 그대로 쓰지 말고 순서만 바꿉니다.

**1단계 — 크티(ctee.kr)**
- 판매자 센터 > 상품 등록 > 카테고리(자기계발>재테크) > 제목·소개 > 가격 9,900원 > 미리보기 3장 > 심사 요청.
- 심사 기준: 표지에 타인 이미지 금지, 미리보기 필수, 환불 정책 문구. 보통 1~2일.

**2단계 — 검로드(gumroad.com)**
- New product > Digital product > 파일 업로드 > 가격 $9(원화 병기) > 'Discover' 노출 켜기 > 커버 3장.
- 검로드는 즉시 공개입니다. 배포 파일에 워터마크(이메일·구매일 각인)를 넣어 재배포를 막습니다.

**3단계 — Gumroad 영문판 / Google Play 북스**
- 영문판은 같은 원고를 새로 번역한 경우에만 올립니다(기계 번역 그대로는 반려·환불 사유).
- Play 북스: Play 북스 파트너 센터 > 도서 추가 > EPUB 업로드 > 가격 책정(자동 가격 또는 직접) > 세금 프로필·정산 계좌 일치 확인.

**4단계 — 가격·링크 통일과 기록**
- 가격표: 국내 9,900원 / 해외 $9. 같은 책을 채널마다 다르게 팔면 환불 분쟁이 생깁니다.
- 등록이 끝나면 4개 상품 URL을 한 곳에 적습니다(표 한 장). 이 표가 다음 책의 등록 순서를 30분으로 줄입니다.

**점검(다음 날 10분)**
- 4곳 모두 '판매 중'인지 · 미리보기가 실제로 열리는지 · 환불 문의가 왔는지.
- 조회수는 첫 주에만 봅니다. 안 팔리면 가격이 아니라 제목·첫 문단을 바꿉니다.

**0원·권리 원칙** 표지·도안·삽화는 자체 제작, 폰트는 상업 이용 허용 폰트만. 원고·표지·판매권은 전부 창작자 본인 귀속.""",
        "cta": [
            {"label": "크티 판매자 센터", "url": "https://ctee.kr"},
            {"label": "검로드(내 상점)", "url": "https://moneyarchivelab.gumroad.com"},
            {"label": "Google Play 북스 파트너", "url": "https://play.google.com/books/publish/"},
        ],
    },
    {
        "id": "c41-tr-outsource",
        "kind": "번역 외주 상품",
        "title": "번역 외주 상품 등록 — 크몽·돌파구·Fiverr 3곳에 같은 서비스, 다른 문장으로",
        "tags": ["번역", "외주", "크몽", "돌파구", "Fiverr"],
        "est_min": 55,
        "body": """**파는 것** '퍼블릭 도메인 명저 완역·해설'과 '영문 비즈니스 문서 한영/영한 번역' 두 가지입니다. 둘 다 자체 작업물만 쓰므로 저작권 문제가 0건입니다.

**가격 3단(2026-12-12 기준 자체 설정)**
- 기본: 영문 1,000단어 한영 번역 + 교정 1회 = 3만원(납기 3일)
- 표준: 2,000단어 + 용어집 + 2차 교정 = 6만원(납기 5일)
- 고급: 명저 완역 1장(해설 포함) = 12만원(납기 7일) — 해설은 별도 창작물이라 가격을 따로 받습니다.

**샘플 3편(먼저 만들어 둔다)**
1. 영문 기사 300단어 → 한국어(전문 용어 표기 유지)
2. 퍼블릭 도메인 원문 1문단 → 번역 + 해설 2문장
3. 한국어 안내문 300자 → 영문(비즈니스 톤)
샘플은 '내가 쓴 것'만. 남의 번역을 예시로 올리면 표절 신고 대상입니다.

**크몽 등록 순서**
- 서비스 > 번역·통역 > 한영/영한 > 제목: '퍼블릭 도메인 명저 완역·해설 | 비즈니스 문서 번역'
- 설명 첫 3줄에 '납기·수정 횟수·파일 형식'을 숫자로 씁니다(문의를 줄이는 가장 빠른 방법).
- 금지 표현: '최고', '1위', '무제한 수정', '외부 링크' — 크몽 비승인 사유입니다.

**돌파구·Fiverr**
- 돌파구: 같은 서비스를 '제안' 형태로 올리고, 첫 제안은 2만원대(리뷰 확보용)로 낮춰 시작.
- Fiverr: 영문 기가 'I will translate Korean to English with native-level editing' — 샘플 3편 첨부, 납기 표기 필수. 외부 연락처·링크는 금지.

**계약·권리 조항(모든 판매글에 3줄로 명시)**
- 번역 결과물의 저작권은 의뢰인에게 이전, 내가 만든 해설·주석의 저작권은 창작자에게 유보.
- 원문 저작권 보증은 의뢰인이 합니다(불법 자료 번역 의뢰는 거절).
- 납품 후 2회 무료 수정, 그 뒤에는 유료.

**점검(주 1회)**
- 문의→견적→수주 전환을 세어 봅니다. 문의만 많고 수주가 없으면 가격이 아니라 '설명 첫 3줄'을 고칩니다.""",
        "cta": [
            {"label": "크몽 판매자 센터", "url": "https://kmong.com"},
            {"label": "돌파구", "url": "https://dolpagu.com"},
            {"label": "Fiverr 판매자", "url": "https://www.fiverr.com"},
        ],
    },
    {
        "id": "c42-goods-sell",
        "kind": "굿즈 판매 연결",
        "title": "무재고 굿즈 3채널 등록 — Spreadshirt·Printful·마플샵 판매가·수수료·정산",
        "tags": ["굿즈", "Spreadshirt", "Printful", "마플샵", "무재고"],
        "est_min": 50,
        "body": """**왜 무재고인가** 재고를 사면 팔리지 않을 때 손실이 내 몫입니다. 인쇄·배송을 플랫폼이 하면 수익은 적지만 손실이 0원입니다. 시작은 무재고로 하고, 실제로 팔리는 도안만 나중에 직접 발주합니다.

**도안 원칙(저작권 0건)**
- 글자만 쓴 문구 12종·자체 드로잉 캐릭터만. 유명 브랜드·캐릭터·연예인·명언 인용은 금지.
- 폰트는 상업 이용 허용(SIL OFL 등)만. 사용 폰트 이름을 상품 메모에 남깁니다.
- SVG 원본을 보관합니다. 목업은 플랫폼이 만들어 주는 것을 쓰고, 남의 사진 목업은 쓰지 않습니다.

**1단계 — Spreadshirt**
- 디자인 업로드 > 상품 선택(티셔츠·후디·머그) > 인쇄 크기·색 수 제한 확인 > 판매가 설정.
- 수수료: 상품별 '내 몫'이 정해져 있습니다. 판매가를 올리면 내 몫이 늘지만 전환은 떨어집니다 → 같은 도안을 3개 상품에만 먼저 올려 반응을 봅니다.

**2단계 — Printful**
- Account > Stores > 수동 주문용으로 시작하거나 Etsy·Shopify 연동. 목업 생성 → 판매가 = 원가 + 배송 + 30~40% 마진.
- 원가·배송비는 국가별로 다릅니다. 한국 배송 원가를 기준으로 잡고, 해외 주문은 플랫폼 계산값을 그대로 씁니다.

**3단계 — 마플샵**
- 디자인 등록 > 상품 선택 > 태그(한국어·영문 각 10개) > 공개. 국내 배송이 빨라 국내 전환이 가장 잘 나오는 채널입니다.

**정산·세무 체크**
- 세 채널 모두 정산 계좌·사업자(또는 개인) 정보가 판매자 정보와 같아야 지급이 보류되지 않습니다.
- 해외 채널 정산은 달러 → 원화 환전 수수료가 붙습니다. 월 1회 묶어 정산받습니다.
- 매출이 잡히면 종합소득세 신고 대상입니다. 월별 판매 내역 CSV를 같은 폴더에 모아 둡니다.

**다음 날 10분 점검**
- 등록 3곳이 '판매 중'인지 · 목업이 실제 상품과 같은지 · 첫 주문이 오면 배송 추적을 직접 확인.""",
        "cta": [
            {"label": "Spreadshirt 판매자", "url": "https://www.spreadshirt.com"},
            {"label": "Printful", "url": "https://www.printful.com"},
            {"label": "마플샵", "url": "https://marpple.shop"},
        ],
    },
]

# ─────────────────────────────────────────────────────────────────────────────
# 2. 고상금 공모전 1등 맞춤 패키지 (11종 중 회차마다 5건)
#    배점 가중치는 공고 원문 확인 전 '가정치'임을 본문에 밝힌다.
# ─────────────────────────────────────────────────────────────────────────────
CONTESTS = [
    {
        "id": "k01-kwater",
        "title": "K-water AI 경진대회 — 1등 출품 패키지",
        "when": "2026-12-13T10:00:00+09:00",
        "prize": "공고 원문 확인",
        "url": "https://www.kwater.or.kr",
        "state": "최종 ZIP 제출 대기 · 형식검사 10/10 통과",
        "tags": ["국내", "AI", "물·환경"],
        "body": """**한 줄 컨셉**
"수도관이 새기 전에 알려주는 AI — 계량 데이터 3개만으로 누수 의심 구간을 좁힙니다."

**심사 공략(가정 배점, 공고 원문으로 확정)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 문제 정의 | 20 | 누수로 사라지는 물량과 탐지 지연 시간을 한 문장으로 |
| 독창성 | 25 | 기존 야간최소유량 방식과 다른 '구간 확률' 접근 |
| 완성도 | 25 | 실제 동작 화면 3장 + 재현 절차 |
| 실효성 | 20 | 적용 1곳 기준 절감 추정식(가정 명시) |
| 발표 | 10 | 3분 안에 문제→해법→검증 순서 |

**제출 서술 초안(문항 순서에 맞춰 옮겨 쓰기)**
1. **문제** — 누수는 신고가 아니라 발견이 늦어서 커집니다. 야간 최소유량은 익일 확인이라 하루가 늦습니다.
2. **해법** — 계량기 3개(유입·구역·세대)의 시간대별 사용량 차이를 확률로 바꿔, 의심 구간을 상위 3곳으로 좁힙니다.
3. **검증** — 과거 30일 데이터로 재현하고, 정답 구간이 상위 3곳에 든 비율을 표로 제시합니다.
4. **차별점** — 센서 추가 설치 없이 기존 계량 데이터만 씁니다. 도입 비용이 0에 가깝습니다.
5. **확장** — 상수도 → 공동주택 급수 → 지자체 요금 이상 탐지로 같은 엔진을 재사용합니다.

**0원 예산**
데이터: 공개 통계·자체 생성 시나리오 / 도구: 무료 노트북·무료 API / 영상: 화면 녹화 + 자막.

**제출 체크리스트**
- [ ] 형식 검사 재통과(파일명·용량·페이지 수)
- [ ] 개인정보·실명 0건
- [ ] 수치마다 '가정' 표기
- [ ] 재현 절차 5단계""",
        "cta": [{"label": "공모전 현황 보기", "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"}],
    },
    {
        "id": "k02-ugreen",
        "title": "UGREEN Hackathon ($46K) — 데모·심사 패키지",
        "when": "2026-12-16T23:59:00+09:00",
        "prize": "$46,000",
        "url": "https://devpost.com/software/supplier-invoice-audit",
        "state": "제출 완료 · 심사 대기(보완 제출 가능 여부 확인)",
        "tags": ["국제", "해커톤", "AI NAS"],
        "body": """**한 줄 컨셉**
"NAS에 stacked 인보이스가 쌓여도, 틀린 단가만 골라내는 감사 에이전트."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 혁신성 | 25 | 'AI NAS'라는 장치 제약을 기능으로 바꾼 점 |
| 기술 완성도 | 30 | 실제 파일 3개 처리 로그·오류 처리 |
| 사업성 | 25 | 중소 유통 1곳의 월 감사 시간 절감 |
| 데모·스토리 | 20 | 3분: 문제→시연→숫자 |

**3분 데모 스토리보드**
- 0:00~0:20 "인보이스 200장, 단가 하나가 틀렸습니다. 어디일까요?"
- 0:20~1:10 NAS 폴더에 파일을 넣고 자동 추출·대조 시연.
- 1:10~2:10 틀린 단가 3건을 근거(계약 단가·이전 인보이스)와 함께 표시.
- 2:10~2:40 처리 시간·절감 시간 수치.
- 2:40~3:00 "장치는 이미 있습니다. 필요한 건 감사 레이어입니다."

**보완 포인트**
- README 첫 화면에 스크린샷 3장과 실행 명령 3줄.
- 라이선스·사용 데이터 출처 명시.
- 실패 시 동작(파일 형식 오류·중복)을 1문단으로.

**0원 원칙**
데모는 합성 인보이스로. 실제 거래처 문서는 절대 쓰지 않습니다.""",
        "cta": [{"label": "Devpost 제출물", "url": "https://devpost.com/software/supplier-invoice-audit"}],
    },
    {
        "id": "k03-codegeist",
        "title": "Codegeist 2026 ($120K) — Marketplace 보너스 요건 점검",
        "when": "2026-12-23T23:59:00+09:00",
        "prize": "$120,000",
        "url": "https://devpost.com/software/precedent-decision-memory-for-jira-v9wf0i",
        "state": "제출 완료 · Marketplace 보너스 pending",
        "tags": ["국제", "Atlassian", "Forge"],
        "body": """**한 줄 컨셉**
"결정을 기억하는 Jira — 왜 이렇게 정했는지를 다음 사람이 3초에 찾습니다."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 문제 적합성 | 20 | '결정 맥락'이 사라져 생기는 재작업 |
| Forge 구현 | 30 | 권한·스토리지·이벤트 처리 실제 구조 |
| 사용성 | 20 | 이슈 화면에서 2클릭 이내 |
| 확장성 | 20 | 팀→조직, 앱 간 연동 |
| 보너스 | 10 | Marketplace 등록·설치 링크 |

**Marketplace 보너스 체크**
- [ ] 앱 설명·스크린샷·카테고리 영문 작성
- [ ] 개인정보 처리방침 링크
- [ ] 지원 연락처
- [ ] 설치 후 첫 화면이 빈 화면이 아닌지
- [ ] 심사 제출 후 상태 확인

**보완 초안**
"Precedent는 이슈가 닫힐 때 결정 이유를 한 줄로 남기게 하고, 다음에 같은 유형의 이슈가 열리면 그 이유를 먼저 보여줍니다. 저장하는 것은 문서가 아니라 결정의 맥락입니다."

**0원 원칙**
Forge 무료 개발 환경만 사용. 유료 플러그인·호스팅 없이.""",
        "cta": [{"label": "Devpost 제출물", "url": "https://devpost.com/software/precedent-decision-memory-for-jira-v9wf0i"}],
    },
    {
        "id": "k04-chroma",
        "title": "Chroma Awards S2 ($450K) — 카테고리별 1등 전략",
        "when": "2027-01-08T23:59:00+09:00",
        "prize": "$450,000+",
        "url": "https://submit.chromaawards.com",
        "state": "8편 Pending · MV·Micro-Drama·Ad·BTS",
        "tags": ["국제", "영상", "AI"],
        "body": """**전략 한 줄**
"기술 자랑이 아니라 90초 안에 감정이 한 번 움직이는 작품으로 간다."

**카테고리별 우선순위**
| 카테고리 | 강점 | 보완 |
|---|---|---|
| MV | 곡 길이 안에서 서사 완결 | 3막 구조·반복 후렴의 시각 변화 |
| Micro-Drama | 짧은 갈등·반전 | 첫 3초에 인물의 욕망 |
| Ad | 제품 효익 1개 | 마지막 5초 브랜드 각인 |
| BTS | 제작 과정의 진정성 | 실패·수정 장면 포함 |

**MV 3막 구조(초안)**
1막(0~30초): 같은 장면의 반복 — 주인공이 매일 같은 문을 연다.
2막(30~60초): 문 너머가 조금씩 달라진다 — 색·소리·군중.
3막(60~90초): 마지막에 문을 닫는다 — 반복이 멈추고 한 컷이 남는다.

**제출 체크**
- [ ] 규격(해상도·길이·자막) 공고 확인
- [ ] 음원·이미지 자체 제작 또는 라이선스 증빙
- [ ] 크레딧에 AI 사용 범위 표기
- [ ] 8편 중 상위 3편에 제작 노트 첨부

**주의**
수상 시 저작권·2차 이용 조항을 공고에서 확인합니다.""",
        "cta": [{"label": "Chroma 제출", "url": "https://submit.chromaawards.com"}],
    },
    {
        "id": "k05-agentic",
        "title": "Open Agentic Web Challenge ($10K) — 에이전트 데모 패키지",
        "when": "2027-01-12T01:00:00+09:00",
        "prize": "$10,000+",
        "url": "https://devpost.com/software/neighborcover-neighbourly-shift-cover-no-marketplace",
        "state": "제출 완료 · 1/11 16:00 UTC 마감 확인",
        "tags": ["국제", "에이전트", "해커톤"],
        "body": """**한 줄 컨셉**
"이웃이 대신 근무를 서는 구조 — 신뢰를 만드는 건 결제가 아니라 기록입니다."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 에이전트 설계 | 30 | 역할·도구·중단 조건이 명확한 흐름도 |
| 자율성 | 25 | 사람 개입 없이 완료되는 범위 |
| 신뢰·안전 | 25 | 권한 최소화·감사 로그 |
| 데모 | 20 | 2분 안에 한 사이클 완주 |

**흐름도(텍스트)**
요청 접수 → 가능한 이웃 후보 조회 → 양쪽 동의 확인 → 교대 확정 → 완료 확인 → 기록 저장. 각 단계에 '사람이 승인' 지점 2곳.

**데모 대본 2분**
0:00 문제(갑자기 못 나가는 근무) → 0:20 후보 조회 → 0:50 동의 → 1:20 확정 → 1:40 기록·평판 → 2:00 한계(사람 승인 없이는 확정 안 됨).

**보완**
에이전트가 하지 않는 일을 README 첫 문단에 씁니다. 그게 신뢰 점수입니다.""",
        "cta": [{"label": "Devpost 제출물", "url": "https://devpost.com/software/neighborcover-neighbourly-shift-cover-no-marketplace"}],
    },
    {
        "id": "k06-nexmuse",
        "title": "NEXMUSE 2027 — 작품 설명·아티스트 스테이트먼트",
        "when": "2026-12-28T23:59:00+09:00",
        "prize": "공고 원문 확인",
        "url": "",
        "state": "접수 완료(서명본 재접수)",
        "tags": ["국제", "예술", "미디어"],
        "body": """**작품 설명 200단어 초안**
"ANALOG HEART는 디지털로 만들었지만 디지털을 자랑하지 않는 작품입니다. 화면에는 오래된 필름의 먼지와 손때가 남아 있고, 소리는 테이프가 늘어난 것처럼 조금 어긋납니다. 우리가 기억하는 것은 정확한 영상이 아니라 그때의 온도이기 때문입니다. 작업은 생성 모델로 시작했지만, 마지막 30%는 손으로 다시 찍고 손으로 다시 붙였습니다. 그래서 같은 장면이 두 번 다시 나오지 않습니다. 관객이 '이건 AI인가요'라고 묻기 전에 '이건 언제 적었나요'라고 묻게 되는 것이 목표입니다."

**아티스트 스테이트먼트(3문장)**
1. 나는 기술이 아니라 기억의 질감에 관심이 있다.
2. 도구는 매번 바뀌지만, 남는 것은 장면의 온도다.
3. 그래서 나는 완성보다 흔적을 남긴다.

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 주제 적합성 | 30 | '기억'을 설명 없이 화면으로 |
| 독창성 | 25 | 아날로그 질감의 재현 방식 |
| 완성도 | 25 | 사운드·색보정 통일 |
| 설명 | 20 | 200단어 안에 기술 설명 최소화 |

**주의**
AI 사용 범위는 공고 요구대로 정확히 적습니다(숨기면 실격 사유).""",
        "cta": [{"label": "공모전 현황", "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"}],
    },
    {
        "id": "k07-maekyung",
        "title": "매경 AladdinX 「닫는 날」 — 보류 해소·4쪽 구성",
        "when": "2026-12-20T23:59:00+09:00",
        "prize": "공고 원문 확인",
        "url": "",
        "state": "보류 · 인증 메일 미수신",
        "tags": ["국내", "스토리", "공모전"],
        "body": """**먼저 풀 것**
인증 메일 미수신은 스팸함·주소 오타·재발송 요청 세 가지로 좁혀집니다. 마감 전이라면 주최 측 문의처로 '가입 주소·시각'을 적어 재발송을 요청합니다.

**4쪽 구성**
1쪽 — 첫 문장: "가게는 문을 닫는 날에도 손님이 옵니다."
2쪽 — 마지막 영업일의 풍경(계산대, 냉장고 소리, 남은 재고).
3쪽 — 단골이 남긴 말 한 줄과 주인이 버린 것/남긴 것.
4쪽 — 닫은 뒤의 하루. 비어 있는 간판과 다음 사람.

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 주제 적합성 | 30 | '닫는 날'을 사건이 아닌 감정으로 |
| 문장력 | 30 | 설명 대신 장면 |
| 구성 | 20 | 4쪽 안에서 시간이 흐르게 |
| 독창성 | 20 | 뻔한 작별 인사 대신 사물의 시점 |

**문장 3개(그대로 써도 됨)**
- "냉장고가 조용해진 게 제일 낯설었다."
- "마지막 손님이 남긴 500원은 계산대에 그대로 두었다."
- "간판은 내일도 같은 자리에 있다. 불만 꺼졌을 뿐이다."

**주의**
실제 가게 이야기를 쓸 때는 당사자 동의를 받습니다.""",
        "cta": [{"label": "공모전 현황", "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"}],
    },
    {
        "id": "k08-creditguarantee",
        "title": "신용보증재단 캐릭터 3종 — 활용 확장성 패키지",
        "when": "2026-12-18T12:00:00+09:00",
        "prize": "공고 원문 확인",
        "url": "",
        "state": "캐릭터 3종 출품 · 발표 대기",
        "tags": ["국내", "캐릭터", "디자인"],
        "body": """**컨셉 한 줄**
"어려운 제도를 설명하는 캐릭터가 아니라, 옆에서 같이 서류를 펴는 캐릭터."

**3종 역할**
| 캐릭터 | 역할 | 쓰이는 곳 |
|---|---|---|
| 도담 | 처음 시작하는 사람 | 앱 첫 화면·안내문 |
| 보늬 | 계산·서류를 챙기는 사람 | 신청서·체크리스트 |
| 한결 | 오래 함께하는 사람 | 후기·만기 안내 |

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 친근성 | 25 | 표정 3종·손동작 |
| 활용성 | 30 | 앱·서류·SNS 적용 목업 |
| 독창성 | 25 | 기관 상징을 캐릭터에 녹인 부분 |
| 완성도 | 20 | 색·선 통일 |

**활용 목업 3장**
1. 앱 첫 화면(도담 + 한 줄 안내)
2. 신청서 체크리스트(보늬 + 체크 아이콘)
3. 만기 안내 문자(한결 + 짧은 문장)

**확장 아이디어**
이모티콘 24종, 카드뉴스 6장, 지점 안내판. 캐릭터는 '설명'이 아니라 '동행'으로 씁니다.""",
        "cta": [{"label": "공모전 현황", "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"}],
    },
    {
        "id": "k09-heritage",
        "title": "국가유산 재난안전 포스터 — 메시지 3안·목업",
        "when": "2026-12-28T23:59:00+09:00",
        "prize": "공고 원문 확인",
        "url": "",
        "state": "기획안·목업 2종 제작 완료 · 제출 준비",
        "tags": ["국내", "포스터", "안전"],
        "body": """**메시지 3안**
1. "불이 나면 3분, 유산은 300년." — 시간 대비 손실
2. "지금 지켜야 다음에 볼 수 있습니다." — 세대 연결
3. "가까이 있는 사람이 먼저 봅니다." — 지역 주민 역할

**포스터 구성(1안 기준)**
- 상단 70%: 유산의 일부가 연기로 가려진 사진풍 일러스트.
- 하단 30%: 큰 숫자 '3분' + 작은 문장 + 행동 3개 아이콘(신고·대피·보존).

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 메시지 전달 | 30 | 3초 안에 읽히는 한 문장 |
| 시각 완성도 | 30 | 여백·대비·타이포 |
| 실용성 | 25 | 행동 3개가 즉시 이해됨 |
| 독창성 | 15 | 유산을 '피해자'가 아닌 '주인공'으로 |

**목업 2종**
지하철 포스터(가로), 소셜 카드(정사각). 같은 문장·다른 비율로 통일성을 보여 줍니다.

**주의**
국가유산 이미지는 사용 허가 범위를 확인하고, 직접 그린 일러스트를 기본으로 합니다.""",
        "cta": [{"label": "공모전 현황", "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"}],
    },
    {
        "id": "k10-cloud9",
        "title": "Cloud9 × JetBrains ($25K) — 활성화 이슈 해소·데모",
        "when": "2027-01-12T23:59:00+09:00",
        "prize": "$25,000",
        "url": "",
        "state": "제작 완료 · JetBrains Junie 활성화 필요",
        "tags": ["국제", "개발도구", "해커톤"],
        "body": """**먼저 풀 것**
Junie 활성화가 막히면 ① 플러그인 최신 버전 ② 라이선스 계정 일치 ③ 재로그인 순서로 확인합니다. 그래도 안 되면 데모는 '기능 시연'이 아니라 '워크플로 시연'으로 구성해 심사 요건을 충족시킵니다.

**한 줄 컨셉**
"회의가 끝나면 코드가 남는 도구 — DraftRoom."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 아이디어 | 25 | 회의→코드 전환의 구체성 |
| 구현 | 30 | 실제 생성·수정 장면 |
| 활용성 | 25 | 팀 단위 사용 시나리오 |
| 데모 | 20 | 2분 완주 |

**데모 2분**
0:00 팀 회의 메모 3줄 → 0:20 DraftRoom이 이슈·브랜치 초안 생성 → 0:50 코드 초안과 리뷰 포인트 → 1:30 사람이 수정 → 1:50 기록.

**README 첫 문단**
"DraftRoom은 회의 메모를 이슈·브랜치·코드 초안으로 바꾸고, 사람이 고친 부분을 다음 회의 안건으로 되돌립니다."

**주의**
무료 라이선스 범위 안에서만 시연하고, 유료 결제는 하지 않습니다.""",
        "cta": [{"label": "공모전 현황", "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"}],
    },
    {
        "id": "k11-chojangup",
        "title": "2027 초기창업패키지 — 10쪽 사업계획서 뼈대",
        "when": "2027-02-28T23:59:00+09:00",
        "prize": "지원금 (공고 확인)",
        "url": "https://www.startbiz.go.kr",
        "state": "법인 설립 후 신청 순서",
        "tags": ["창업", "지원사업", "사업계획서"],
        "body": """**전제**
법인 설립(㈜선행) 후 신청하는 순서입니다. 예비창업 단계에서 받을 수 있는 지원은 따로 먼저 처리합니다.

**10쪽 뼈대**
| 쪽 | 내용 | 핵심 문장 |
|---|---|---|
| 1 | 문제 | "좋은 일을 하려는 사람과 도움이 필요한 사람이 서로를 못 찾습니다." |
| 2 | 해결 | 앱·기록·연계 3단 구조 |
| 3 | 시장 | 국내 봉사·기부 참여 규모(출처 표기) |
| 4 | 경쟁 | 기존 플랫폼과의 차이 3가지 |
| 5 | 비즈니스 모델 | 0원 구조 + 수수료 없는 수익 3안 |
| 6 | 실행 계획 | 12개월 마일스톤 |
| 7 | 팀 | 대표 1인 + 자문 |
| 8 | 자금 | 사용처·자부담 |
| 9 | 성과 | 측정 지표(KPI) |
| 10 | 요약 | 3문장 |

**심사 공략(가정 배점, 공고 원문 확인)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 문제 인식 | 20 | 인터뷰 5건의 실제 문장 |
| 실현 가능성 | 30 | 12개월 일정과 검증 방법 |
| 성장 전략 | 25 | 확장 경로 3단계 |
| 팀 역량 | 15 | 대표의 실행 이력 |
| 자금 계획 | 10 | 항목별 근거 |

**주의**
지원금은 '받는 돈'이 아니라 '쓰는 계획'으로 심사됩니다. 항목마다 근거 단가를 적습니다.""",
        "cta": [{"label": "창업지원 일정", "url": "https://www.startup.go.kr"}],
    },
    # ── 아래는 상시·차기 회차 대비 패키지. 마감일을 단정하지 않고 when 을 비워 둔다. ──
    {
        "id": "k12-data-contest",
        "title": "공공데이터 활용 창업경진대회 — 1등 패키지 (아이디어 + 시제품)",
        "when": "",
        "prize": "공고 원문 확인(시상 규모·지원금)",
        "url": "https://www.data.go.kr",
        "state": "제출 전 — 기획서 1쪽 + 화면 3장 준비",
        "tags": ["국내", "공공데이터", "창업"],
        "body": """**한 줄 컨셉**
"동네 가게가 내일 몇 개를 발주할지, 공공데이터로 미리 알려주는 계산기."

**왜 이 아이디어인가**
심사위원은 '거창한 AI'보다 '공공데이터를 실제로 쓴 흔적'을 봅니다. 이 답안은 마트 발주 경험 + 상권·인구·가격 공공데이터 3종으로 바로 시연됩니다.

**심사 공략(가정 배점, 공고 원문 확인)**
| 항목 | 가정 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 데이터 활용 | 25 | 실제 파일명·갱신 주기·라이선스 표 |
| 창의성 | 20 | '예측'이 아니라 '발주량 계산'이라는 좁힘 |
| 구현도 | 25 | 화면 3장 + 입력 5개 → 출력 3개 |
| 사업성 | 20 | 동네 가게 1곳의 폐기·품절 손실 감소 |
| 발표 | 10 | 3분: 문제 → 데이터 → 시연 → 효과 |

**제출 서술 초안**
1. 문제: 소규모 매장의 발주는 감으로 하고, 폐기와 품절이 같이 생깁니다.
2. 해법: 상권·유동인구·농산물 가격 데이터에 지난 4주 판매량을 더해 '내일 발주량'을 범위로 제시합니다.
3. 검증: 과거 4주를 잘라 예측→실제 비교표(오차 범위 명시).
4. 차별점: POS 교체 없이 엑셀 한 장으로 시작. 도입 비용 0원.
5. 확장: 마트 → 소분 납품 → 지역 공동 발주.

**0원 예산**
공공데이터포털 무료 API + 정적 웹 계산기 + 직접 찍은 매장 사진. 영상은 화면 녹화.

**권리 100% 검증**
- 공공데이터 이용약관·출처 표기 화면 캡처를 첨부.
- 아이디어·화면·문구는 자체 작성(외부 템플릿 0건).
- 근무처·거래처 정보는 일반화, 실제 수치는 가정값임을 명시.""",
        "cta": [{"label": "공공데이터포털", "url": "https://www.data.go.kr"}],
    },
    {
        "id": "k13-techforimpact",
        "title": "테크포임팩트(카카오임팩트) — 「GACHI ON」 1등 패키지",
        "when": "",
        "prize": "공고 원문 확인(프로젝트 지원금·기간)",
        "url": "https://techforimpact.io",
        "state": "제출 전 — 문제 정의·팀 소개·6주 실행계획",
        "tags": ["국내", "사회적임팩트", "봉사"],
        "body": """**한 줄 컨셉**
"봉사는 했는데 기록이 안 남아서 다음 사람이 또 같은 곳에서 시작합니다. GACHI ON은 그 기록을 3분에 남깁니다."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 문제 정의 | 30 | 실제 봉사자 5명의 문장(익명) |
| 해결 방식 | 25 | 기록 3단계·기관 연결 1화면 |
| 실행력 | 25 | 6주 일정·주별 결과물 |
| 지속성 | 20 | 기관 1곳 협약 후 확장 경로 |

**제출 초안**
1. 문제: 봉사 시간은 학교·기업 제출용으로만 쓰이고, 경험은 사라집니다.
2. 해법: 활동 1건 = 사진 1장 + 한 줄 + 시간. 기관은 확인 버튼 하나.
3. 검증: 2주 파일럿에서 입력 완료율·재참여율 측정.
4. 지속: 지자체 자원봉사센터와 데이터 형식 맞추기.
5. 확장: 기업 사회공헌 프로그램의 증빙 자동화.

**0원 예산**
이미 만든 웹앱 사용, 파일럿은 지인 5명, 홍보는 지역 커뮤니티 2곳.

**권리 100% 검증**
- 앱 소스·디자인·문구 전부 자체 제작.
- 봉사자 인터뷰는 동의 후 익명 처리(이름·연락처 미기재).
- 기관 로고는 협약 전 사용하지 않음.""",
        "cta": [{"label": "GACHI ON", "url": "https://wewinjps.github.io/gachion/"}],
    },
    {
        "id": "k14-daegu-livinglab",
        "title": "대구 리빙랩·지역문제 해결 — 1등 패키지 (서구 골목 배송)",
        "when": "",
        "prize": "공고 원문 확인(과제 지원금)",
        "url": "https://www.daegu.go.kr",
        "state": "제출 전 — 지역 인터뷰 3건·실험 설계",
        "tags": ["국내", "지자체", "대구"],
        "body": """**한 줄 컨셉**
"서구 골목 가게 5곳이 배송을 한 번에 묶으면, 각자 따로 부르는 것보다 비용과 시간이 같이 줄어듭니다."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 지역 문제 이해 | 30 | 서구 상권 3곳의 실제 불편(익명 인터뷰) |
| 실험 설계 | 25 | 4주 파일럿: 묶음 1회/주 |
| 협력 구조 | 20 | 구청·상인회·배송기사 역할표 |
| 확장성 | 15 | 다른 동으로 옮길 때 바뀌는 것 1장 |
| 예산 | 10 | 항목별 단가 근거 |

**제출 초안**
1. 문제: 소량 배송은 건당 비용이 커서 가게가 부담을 손님에게 넘깁니다.
2. 해법: 오후 4시 마감 주문을 모아 5시에 한 번 배송.
3. 실험: 4주간 묶음 배송 1회/주, 건당 비용·대기시간 기록.
4. 결과 지표: 건당 배송비, 주문 취소율, 재주문율.
5. 확장: 동 단위 → 시장 단위.

**0원 예산**
기존 배송기사 1명 협조, 주문 접수는 무료 폼, 기록은 스프레드시트.

**권리 100% 검증**
인터뷰 동의서 양식 포함, 상호·주소는 익명 처리, 지도는 공개 지도 캡처만.""",
        "cta": [{"label": "대구시 고시·공고", "url": "https://www.daegu.go.kr"}],
    },
    {
        "id": "k15-devpost-agent",
        "title": "Devpost 생성형 AI 해커톤 — 기존 앱 재사용 3일 제출 패키지",
        "when": "",
        "prize": "공고 원문 확인(트랙별 상금)",
        "url": "https://devpost.com/hackathons",
        "state": "제출 전 — 요건 3줄 확인 후 기존 앱 1개 매칭",
        "tags": ["국제", "해커톤", "AI"],
        "body": """**한 줄 컨셉**
"새로 만들지 않습니다. 이미 돌아가는 캡틴 AI에서 해커톤 요건에 맞는 기능 하나만 떼어 데모로 만듭니다."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 요건 충족 | 20 | 필수 API·기능 체크표 |
| 완성도 | 30 | 실제 동작 영상 2분 |
| 창의성 | 20 | '무료 모델만으로' 동작하는 구조 |
| 스토리 | 15 | 사용자 1명의 전후 장면 |
| 문서 | 15 | README 3줄 실행법 |

**3일 일정**
- 1일: 공고 요건 표 만들기 → 맞는 기존 앱 1개 선택
- 2일: 데모 시나리오 1개만 구현(욕심내지 않음)
- 3일: 2분 영상 + README + 제출

**데모 시나리오(예)**
"가계부 사진 1장을 넣으면 항목이 나뉘고, 이번 달 남은 돈이 한 줄로 나옵니다."

**0원 예산**
무료 모델·무료 호스팅·화면 녹화. 유료 API 호출 0회.

**권리 100% 검증**
사용 라이브러리 라이선스 표, 샘플 데이터는 자체 생성, 타인 코드는 출처·라이선스 명시. 제출물에 회사·거래처 정보 0건.""",
        "cta": [{"label": "Devpost 공모 목록", "url": "https://devpost.com/hackathons"}],
    },
    {
        "id": "k16-ai-film",
        "title": "AI 영화제(Runway AIFF 등) — 3분 단편 「국수 한 그릇」 패키지",
        "when": "",
        "prize": "공고 원문 확인(부문별 상금)",
        "url": "https://runwayml.com",
        "state": "제출 전 — 콘티 12컷·내레이션 6문장",
        "tags": ["국제", "AI영상", "단편"],
        "body": """**한 줄 컨셉**
"새벽 4시, 국수를 삶는 손. 손님은 없지만 불은 켜집니다. 3분 동안 한 가게의 하루가 시작됩니다."

**왜 이 이야기인가**
해석이 필요한 난해한 설정 대신, 누구나 한 번은 본 장면으로 갑니다. 대사 없이 화면과 소리만으로 이해됩니다.

**콘티 12컷**
1 새벽 셔터 2 물 끓는 냄비 3 면을 넣는 손 4 육수 국자 5 빈 테이블 6 첫 손님의 문 7 김 서린 안경 8 한 그릇 놓기 9 젓가락 10 빈 그릇 11 계산대 12 다시 셔터

**내레이션 6문장(자막용)**
① 하루는 불을 켜는 일로 시작합니다. ② 기다리는 시간도 재료입니다. ③ 첫 손님은 늘 조금 일찍 옵니다. ④ 한 그릇에 하루가 담깁니다. ⑤ 비우는 일이 우리의 일입니다. ⑥ 내일도 불을 켭니다.

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 이야기 | 30 | 3분 안에 시작·전환·끝 |
| 영상미 | 25 | 같은 색온도(따뜻한 주황) 유지 |
| 소리 | 20 | 국물 소리·셔터 소리 실제 녹음 |
| AI 활용 | 15 | 어떤 장면에 어떤 도구를 썼는지 표 |
| 완성도 | 10 | 자막·크레딧 |

**0원 예산**
장면은 AI 영상 생성 무료 크레딧 + 직접 촬영한 소품 컷. 음악은 상업 이용 가능한 무료 음원 또는 직접 녹음.

**권리 100% 검증**
- 실존 인물·브랜드·간판 0건(가상 가게 이름 사용).
- AI 생성 장면 목록과 도구·버전을 크레딧에 명시(영화제 규정 확인).
- 내레이션·콘티·자막 자체 창작.""",
        "cta": [{"label": "Runway", "url": "https://runwayml.com"}],
    },
    {
        "id": "k17-dyson",
        "title": "James Dyson Award — 1등 패키지 (밀봉 다시 쓰는 소분 포장)",
        "when": "",
        "prize": "국제 £30,000(공고 확인)",
        "url": "https://www.jamesdysonaward.org",
        "state": "제출 전 — 문제·도면·프로토타입 사진",
        "tags": ["국제", "디자인", "제품"],
        "body": """**한 줄 컨셉**
"소분 포장은 한 번 뜯으면 테이프로 다시 붙입니다. 뚜껑에 접착면을 넣어 세 번까지 다시 밀봉되는 용기."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 문제 정의 | 25 | 가게 3곳의 포장·폐기 장면 |
| 설계 | 30 | 단면 도면·재질·세척 방법 |
| 검증 | 25 | 3회 재밀봉 후 누수·산화 테스트 |
| 지속성 | 10 | 재사용 횟수·재질 재활용 |
| 설명 | 10 | 1분 영상 |

**설계 개요**
- 뚜껑 안쪽에 식품용 실리콘 접착면 1겹.
- 테두리를 네 번 접어 만든 홈이 내용물의 수분을 막습니다.
- 몸통은 세척 가능한 단일 재질(재활용 표기 1개).

**검증 계획**
같은 용기 3개로 ① 물 200ml ② 소분 떡 ③ 조각 과일을 넣고 24시간 뒤 누수·변색을 기록. 3회 반복 후 접착력 변화 측정.

**0원 예산**
시제품은 3D 프린팅 대학·메이커스페이스 대여(무료), 사진은 휴대폰, 영상은 1분 화면 녹화.

**권리 100% 검증**
도면·사진 자체 제작, 기존 특허 검색 결과 1쪽 첨부(KIPRIS 무료), 근무처·거래처명 0건.""",
        "cta": [{"label": "James Dyson Award", "url": "https://www.jamesdysonaward.org"}],
    },
    {
        "id": "k18-lexus",
        "title": "Lexus Design Award — 1등 패키지 (남은 재고를 빛으로 알리는 선반)",
        "when": "",
        "prize": "공고 원문 확인(멘토링·전시)",
        "url": "https://www.lexus.co.kr",
        "state": "제출 전 — 3개 국어 요약·도판 4장",
        "tags": ["국제", "디자인", "공간"],
        "body": """**한 줄 컨셉**
"팔리지 않은 것이 사라지지 않게, 선반 모서리가 남은 수량만큼 천천히 어두워집니다."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 콘셉트 | 30 | 한 문장으로 설명되는 아이디어 |
| 구현 가능성 | 25 | 부품 3개·전원 1개 |
| 미학 | 25 | 형태·색·소재 도판 |
| 사회성 | 20 | 폐기 감소라는 결과 |

**구현**
- 선반 앞면에 저전력 LED 1줄, 남은 수량을 버튼으로 입력.
- 수량이 줄면 빛이 줄고, 0이 되면 꺼집니다.
- 배터리 방식이라 배선 공사 없음.

**제출 도판 4장**
① 문제 장면 ② 구조 단면 ③ 매장 적용 목업 ④ 사용 순서 3단계.

**0원 예산**
목업은 골판지+LED 스트립, 사진은 매장 한 곳 협조(비영업 시간).

**권리 100% 검증**
목업 사진에 실제 상품·상표가 보이지 않게 촬영, 도판 자체 제작, 인용 이미지 0건.""",
        "cta": [{"label": "Lexus Design Award", "url": "https://www.lexus.co.kr"}],
    },
    {
        "id": "k19-hult",
        "title": "Hult Prize ($1M) — 1등 패키지 (10원 기부의 증식 구조)",
        "when": "",
        "prize": "$1,000,000(공고 확인)",
        "url": "https://www.hultprize.org",
        "state": "자격 확인 필요 — 재학생 팀 요건(공고 원문)",
        "tags": ["국제", "소셜벤처", "학생"],
        "body": """**한 줄 컨셉**
"10원이 모이면 하루치 물이 됩니다. 짤푼은 소액 기부를 '습관'으로 바꾸는 앱입니다."

**먼저 확인할 것**
Hult Prize는 대학 재학생 팀 요건이 있는 대회입니다. 팀 구성 자격이 맞지 않으면 같은 답안을 다른 소셜벤처 공모로 돌립니다(초안은 그대로 사용 가능).

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 문제 | 25 | 기부 단절: 한 번 하고 끝나는 구조 |
| 해법 | 25 | 10원 단위·자동 적립·증빙 |
| 지속가능성 | 25 | 수수료 0원 구조 설명 |
| 팀 | 15 | 실행 이력 |
| 발표 | 10 | 3분 피치 |

**피치 뼈대**
1. "기부는 마음이 아니라 습관의 문제입니다."
2. 앱에서 10원을 넣으면 사용 내역이 쌓이고, 1000원이 되면 단체로 넘어갑니다.
3. 단체는 영수증 1장으로 확인, 기부자는 기록을 봅니다.
4. 운영비는 후원 배너가 아니라 사용자 0원 원칙으로.
5. 1년 목표: 1만 명 × 월 300원.

**0원 예산**
이미 만든 앱 사용, 파일럿 100명, 영상은 화면 녹화.

**권리 100% 검증**
단체 로고는 협약 전 미사용, 기부 예시 금액은 가정값 표기, 앱 소스 자체 제작.""",
        "cta": [{"label": "Hult Prize", "url": "https://www.hultprize.org"}],
    },
    {
        "id": "k20-mitsolve",
        "title": "MIT Solve — 1등 패키지 (경력 전환 매칭 WorthWeave)",
        "when": "",
        "prize": "챌린지별 상금(공고 확인)",
        "url": "https://solve.mit.edu",
        "state": "제출 전 — 챌린지 선택·영문 1쪽 요약",
        "tags": ["국제", "소셜임팩트", "일자리"],
        "body": """**한 줄 컨셉**
"40대 이후의 경력은 이력서에 안 적히는 일이 더 많습니다. WorthWeave는 그 일을 증명 가능한 기록으로 바꿉니다."

**챌린지 선택**
Solve는 해마다 챌린지가 바뀝니다. '경제적 기회(Economic Prosperity)' 계열이 열려 있으면 여기에, 아니면 가장 가까운 챌린지 1개만 골라 지원합니다(여러 챌린지 중복 지원 금지).

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 임팩트 | 30 | 대상 규모·측정 지표 |
| 실행 | 25 | 6개월 로드맵 |
| 기술 | 20 | 기록→매칭 3단계 |
| 지속성 | 15 | 수수료 모델 |
| 팀 | 10 | 실행 이력 |

**영문 요약 뼈대(1쪽)**
Problem — Experience after 40 is invisible to hiring systems.
Solution — Turn informal work into verified skill records; match to local employers.
Evidence — 5 pilot records, 3 employer interviews.
Model — Employer pays per successful hire; job seekers pay nothing.
Ask — $10k to run a 3-month pilot in Daegu.

**0원 예산**
파일럿은 지인·지역 고용센터 협조, 영문 교정은 무료 도구 + 직접 확인.

**권리 100% 검증**
영문 문구 자체 작성(번역기 결과 그대로 사용 금지), 인터뷰 익명 처리, 개인 이력 데이터는 동의 후 최소 수집.""",
        "cta": [{"label": "MIT Solve", "url": "https://solve.mit.edu"}],
    },
    {
        "id": "k21-fastcompany",
        "title": "Fast Company World Changing Ideas — 출품 패키지 (SEOROMARKET)",
        "when": "",
        "prize": "상금 없음·수상 인증(공고 확인)",
        "url": "https://www.fastcompany.com/world-changing-ideas",
        "state": "제출 전 — 영문 300단어·지표 3개",
        "tags": ["국제", "브랜드", "K-마켓"],
        "body": """**한 줄 컨셉**
"작은 농가와 공방이 해외로 팔 때, 언어·배송·통관에서 멈추지 않게 하는 K-마켓."

**먼저 확인할 것**
이 상은 상금보다 '이름이 걸리는 것'이 목적입니다. 그래서 답안도 수상 후 활용(보도자료·투자·B2B 문의)까지 함께 설계합니다.

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 참신성 | 25 | '수출 대행'이 아니라 '12개국 배송 표준화' |
| 영향 | 30 | 소상공인 10곳의 추가 판매 경로 |
| 실행 | 25 | 지금 켜져 있는 기능 3개 |
| 확장 | 20 | 국가 추가 시 바뀌는 것 1장 |

**영문 300단어 뼈대**
- One-line: A storefront that lets small Korean producers sell abroad without hiring an export team.
- Problem: Language, shipping, and customs stop small makers at the first order.
- What we do: Standardized listing, customs-ready labels, 12-country shipping rates.
- Traction: Live site, X products listed, Y inquiries.
- Why now: Cross-border checkout is cheap; producers are not.

**0원 예산**
이미 있는 사이트·상품 사진 사용, 영문 교정은 직접, 제출비만 확인.

**권리 100% 검증**
입점 농가·공방의 사진·상표는 동의 범위 안에서만, 영문 문구 자체 작성, 인용 통계는 출처 표기.""",
        "cta": [{"label": "SEOROMARKET", "url": "https://wewinjps.github.io/seoromarket/"}],
    },
    {
        "id": "k22-local-idea",
        "title": "대구·경남 생활 아이디어 공모 — 1등 패키지 (새벽 공동 발주)",
        "when": "",
        "prize": "공고 원문 확인(시상금)",
        "url": "https://www.gyeongnam.go.kr",
        "state": "제출 전 — 1쪽 기획·도식 2장",
        "tags": ["국내", "지역", "아이디어"],
        "body": """**한 줄 컨셉**
"동네 가게 5곳이 새벽에 같은 도매상에서 함께 받으면, 배송비도 최소 주문량도 같이 줄어듭니다."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 지역성 | 30 | 대구·경남 상권의 실제 구조 |
| 실현성 | 30 | 4주 안에 되는 범위 |
| 참신성 | 20 | '공동 발주'를 한 장으로 |
| 효과 | 20 | 건당 비용·차량 대수 감소 |

**기획 1쪽 뼈대**
1. 지금: 가게마다 따로 발주 → 최소 주문량 못 채워 과잉 재고.
2. 제안: 오후 8시까지 주문을 모아 다음 날 새벽 1회 배송.
3. 운영: 상인회 1명이 접수, 도매상 1곳과 시간 협의.
4. 검증: 4주간 차량 대수·건당 비용·폐기량 기록.
5. 확장: 시장 단위 → 구 단위.

**도식 2장**
① 지금의 배송 흐름(가게 5 → 차 5) ② 제안 흐름(가게 5 → 차 1).

**0원 예산**
접수는 무료 폼, 홍보는 상인회 게시판, 기록은 스프레드시트.

**권리 100% 검증**
상호·주소 익명화, 지도는 공개 지도 캡처, 도식 자체 제작.""",
        "cta": [{"label": "경남도 공고", "url": "https://www.gyeongnam.go.kr"}],
    },
    {
        "id": "k23-datascience",
        "title": "데이터 경진대회(Kaggle 등) — 상위권 제출 패키지",
        "when": "",
        "prize": "대회별 상금(공고 확인)",
        "url": "https://www.kaggle.com/competitions",
        "state": "제출 전 — 공개 데이터 1개 선택·베이스라인",
        "tags": ["국제", "데이터", "분석"],
        "body": """**한 줄 컨셉**
"새 모델을 만들지 않습니다. 공개 데이터에서 '설명 가능한 베이스라인 + 개선 3단계'로 상위 20%를 노립니다."

**심사 공략(가정 배점)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 검증 방식 | 30 | 교차검증·리더보드 전략 |
| 재현성 | 25 | 노트북 1개로 재현 |
| 해석 | 25 | 변수 중요도·오류 사례 |
| 개선 | 20 | 3단계 실험 기록 |

**3단계 실험**
1. 베이스라인: 평균/최빈값 예측으로 기준선 확인.
2. 특성 3개 추가: 요일·가격대·이전 값.
3. 모델 2개 비교(선형·트리) → 앙상블은 마지막에만.

**규칙 준수 체크**
- 대회 규정상 외부 데이터 사용 가능 여부 확인.
- 팀 공개·코드 공개 조건 확인(일부 대회는 비공개 요구).
- 리더보드 과적합 방지를 위해 최종 제출은 검증 점수 기준으로.

**0원 예산**
무료 노트북 환경(Colab 등) + 공개 데이터. 유료 GPU 사용 0회.

**권리 100% 검증**
데이터 라이선스 표기, 코드에 출처 주석, 타인 커널 복사 금지(아이디어 참고는 출처 표기).""",
        "cta": [{"label": "Kaggle 대회 목록", "url": "https://www.kaggle.com/competitions"}],
    },
    # ── 2026-12-12 대표 지시(#31842) 신규 4건 — 캡틴·나이트가 0원으로 100점 기획안까지,
    #    포털 업로드만 피클(blocked-for-pickle)로 넘긴다. 마감 임박 순으로 둔다.
    {
        "id": "k24-mof-safety",
        "focus": True,          # 대표 지시(#31842) — 마감 임박, 회차마다 앞자리에 포함
        "title": "해양안전 마일리지앱 서비스 기획 공모전 — 대상 200만원 패키지",
        "when": "2026-12-15T17:00:00+09:00",
        "prize": "총 790만원 (대상 200만 · 최우수 2팀 각 100만 · 우수 2팀 각 70만 · 장려 5팀 각 50만)",
        "url": "https://docs.google.com/forms/d/e/1FAIpQLSdH0WiNblrJTTlQ6GK6glqW05YFxTqYnTFaM-sfSsZLmRnSrw/viewform",
        "state": "⚠️ 자격 확인 필요 — 부산지역 대학 재학생 3인 이내 팀만(총 10팀). 기획안·베타 시나리오는 완성",
        "tags": ["국내", "해양안전", "앱기획", "부산"],
        "blocked_note": "참가자격이 '부산지역 대학 재학생 3인 이내 팀'입니다(총 10팀 선발·팀 배분). 대표 단독 접수 불가 — 재학생 팀원 구성 여부를 결정해야 접수할 수 있습니다(문의 051-410-5399). 기획서·UI/UX·시범운영 시나리오·베타 화면은 아래 본문대로 완성되어 있습니다.",
        "eligibility": "부산지역 대학 재학생 · 팀 3인 이내 · 총 10팀",
        "body": """**한 줄 컨셉**
"QR 한 번 찍으면 '오늘 어디서 무엇을 조심해야 하는지'가 3초에 나오고, 실천하면 마일리지가 쌓입니다."

**공모 핵심(원문 확인)**
- 주제: QR로 인증하고 마일리지로 보상받는 해양안전 앱 서비스 기획 및 베타 버전 제작
- 주최·운영: 부산앵커센터·앵커사업단(한국해양교통안전공단·국립한국해양대·부경대 등) / 시상 명의 3종
- 제출물: 서비스 기획서 · UI/UX 설계 · 핵심 기능 설계 · 시범운영 시나리오 · 베타 버전
- 마감: 2026-12-15(화) 17:00 · 발대식 12/19 · AI 교육 3회(12/22·12/29·1/5) · 제작·멘토링 1/6~1/29
- 특전: 우수 아이디어는 2027년 해양수산부 해양안전마일리지 부산지역 시범사업과 연계

**심사 공략(공고에 배점 미공개 → 가정 배점, 원문으로 확정)**
| 항목 | 가정 배점 | 보여줄 것 |
|---|---|---|
| 문제 정의 | 20 | 부산 연안 사고 유형별 실제 통계 1장(출처 표기) |
| 서비스 구체성 | 25 | 화면 5장 + QR 인증 흐름 3단계 |
| 실천 유도 | 25 | 마일리지 적립·교환 규칙표(남용 방지 포함) |
| 실행 가능성 | 20 | 6주 제작 일정·역할·사용 데이터 |
| 발표 | 10 | 3분: 문제→서비스→검증 계획 |

**서비스 기획서 골자(그대로 옮겨 쓰기)**
1. 문제 — 해양안전 교육은 '들었지만 기억나지 않는다'. 구명조끼 착용·입수 전 확인 같은 행동은 반복해야 습관이 됩니다.
2. 해법 — ① 해변·항포구에 붙은 QR을 찍으면 그 장소의 위험 요소 3개와 오늘 조위·풍속이 뜹니다. ② 실천 항목 3개를 체크하면 마일리지 10점. ③ 30점마다 지역 상권 할인·체험 프로그램으로 교환.
3. 차별점 — 새 앱 설치 없이 QR→웹으로 시작(진입 장벽 0), 위치 기반이라 '그 장소에서만' 인증이 됩니다.
4. 검증 — 2주 시범운영에서 QR 스캔 수, 실천 체크 완료율, 재방문율 3개만 측정합니다.
5. 확장 — 부산 5개 해변 → 전국 항포구 → 낚시·레저 사업자 제휴.

**UI/UX 설계(화면 5장)**
- 홈: 오늘의 위험 3개 + 실천 체크 3칸 + 내 마일리지(큰 숫자 1개)
- QR 인증: 카메라 → 장소 확인 → 인증 성공 애니메이션(1초)
- 실천 기록: 체크 3개 → +10점 → 주간 달성률 그래프
- 교환: 30점 단위 쿠폰·체험 3종, 잔여 수량 표시
- 안전 정보: 조위·풍속·구명조끼 대여소 위치(공공데이터)

**시범운영 시나리오(2주)**
- 1주차: 해변 1곳 QR 10개 부착, 참여 50명 목표, 현장 안내 1명
- 2주차: 실천 완료자 20명에게 지역 상권 쿠폰 지급, 재방문 측정
- 기록: 일별 스캔·체크·교환 수를 스프레드시트 1장으로

**베타 버전(0원 제작)**
정적 웹(HTML 1장 + QR 인식 라이브러리)으로 제작. 서버 없이 기기 저장(localStorage)으로 마일리지 계산 → 심사장에서 바로 시연 가능.

**권리 100% 검증**
화면·문구·아이콘 전부 자체 제작, 공공데이터는 출처(해양수산부·기상청) 표기, 지도는 공개 지도 캡처만. 개인정보 최소 수집(위치·닉네임만).""",
        "cta": [{"label": "공모전 원문(링커리어)", "url": "https://linkareer.com/activity/369547"},
                {"label": "온라인 참가신청", "url": "https://docs.google.com/forms/d/e/1FAIpQLSdH0WiNblrJTTlQ6GK6glqW05YFxTqYnTFaM-sfSsZLmRnSrw/viewform"}],
    },
    {
        "id": "k25-com2us-aidea",
        "focus": True,          # 대표 지시(#31842) — 마감 임박, 회차마다 앞자리에 포함
        "title": "아르콘의 AI디어 어워즈(컴투스) — 1,000만원 9:16 작품 패키지",
        "when": "2026-12-31T23:59:00+09:00",
        "prize": "총 1,000만원 (대상 300만 · 최우수 200만 · 우수 3명 각 100만 · 특별상 4명 각 50만)",
        "url": "https://zeus.com2us.com/events/aidea-awards",
        "state": "제작 전 — 9:16 숏폼 1편 + 4컷 만화 1편 + 등록 문안",
        "tags": ["국내", "AI영상", "게임", "컴투스"],
        "blocked_note": "'제우스: 오만의 신' 공식 홈페이지 가입 → 팬아트 게시판에 제목 앞 [응모]로 등록해야 마감됩니다(계정·게시 필요). 작품 콘티·문안·해시태그는 완성.",
        "eligibility": "만 19세 이상 국내 거주자 누구나(1인 1회 수상)",
        "body": """**한 줄 컨셉**
"AI 모드로 하루가 30분씩 남는 사람의 하루 — 남는 시간에 '진짜 게임'을 하는 20초."

**공모 핵심(원문 확인)**
- 주최: 컴투스 <제우스: 오만의 신> / 주제: AI 모드의 매력(편리한 성장·24시간 플레이)을 생성형 AI로 표현
- 형식: 이미지·4컷 만화·짧은 영상 자유(권장 비율 이미지 1:1·4:5, 영상 16:9·9:16)
- 응모: 공식 홈페이지 팬아트 게시판에 제목 맨 앞 **[응모]** → 등록. 사용한 AI 툴 기재 권장
- 기간: 2026-12-10 ~ 12-31 23:59 / 발표 2027-01-07 / 상금 제세공과금 주최 측 부담
- 유의: 생성형 AI로 만든 작품만 인정 · 본인 창작만 · 영상은 YouTube 링크(공개 유지)

**심사 공략(공고 배점 그대로)**
| 항목 | 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 창의성 | 40 | 'AI가 대신 해주는 동안 사람이 하는 일'이라는 반전 구조 |
| 주제 적합성(AI 모드 홍보) | 30 | AI 모드 기능 3개를 장면으로 직접 보여주기 |
| AI 활용도 | 20 | 이미지·영상·보이스 제작 과정 3줄 기재 |
| 완성도 | 10 | 자막·색보정·사운드까지 마감 |

**작품 A — 9:16 숏폼 20초(콘티)**
- 0:00 검은 화면, 자막 "어제는 3시간 걸렸다"
- 0:03 캐릭터가 자동 사냥·자동 성장 화면을 켜 두고 커피를 든다
- 0:08 시계가 빨라지고 레벨이 오른다(화면 녹화 아님·자체 제작 모션)
- 0:13 "남는 30분에 나는 신전에 간다" — 직접 조작 장면
- 0:17 로고 + "AI 모드, 켜 두면 알아서 자란다"
- 화면 하단 고정: 제작에 사용한 AI 툴 3종

**작품 B — 4컷 만화(대사)**
1컷 "연말인데 나만 바쁘다" / 2컷 AI 모드 ON, 폰을 내려놓는다 / 3컷 다음 날 접속 — 레벨이 올라 있다 / 4컷 "AI가 성장을 맡고, 재미는 내가 맡는다"

**등록 문안(팬아트 게시판)**
제목: [응모] AI가 대신 자라는 동안, 나는 진짜 게임을 한다
본문: 작품 소개 3줄 + 사용 AI 툴(Gemini·이미지 생성·편집 도구) + "영상은 YouTube 링크 참조" + 해시태그 #제우스오만의신 #AI디어어워즈 #아르콘

**0원 제작**
이미지·영상은 무료 크레딧으로 생성, 음악은 자체 합성(저작권 0건), 자막은 무료 폰트(상업용 허용 확인).

**권리 100% 검증**
게임 로고·캐릭터 원본 이미지는 주최 측 가이드 범위에서만 사용, 타 대회 수상작·타인 팬아트 미사용, AI 툴 약관상 상업적 사용 가능 여부 확인 후 게시.""",
        "cta": [{"label": "AI디어 어워즈 안내", "url": "https://zeus.com2us.com/events/aidea-awards"},
                {"label": "제우스 공식 홈페이지", "url": "https://zeus.com2us.com"}],
    },
    {
        "id": "k26-cheonan-ai",
        "focus": True,          # 대표 지시(#31842) — 마감 임박, 회차마다 앞자리에 포함
        "title": "천안시 AI 기본사회 아이디어 경진대회 — 대상 150만원 기획서 패키지",
        "when": "2027-01-02T23:59:00+09:00",
        "prize": "총 300만원 상당 (대상 150만 · 최우수 100만 · 우수 50만 · 장려 상품)",
        "url": "https://walla.my/v/tl4z1eDix3EfJ11qyOrR",
        "state": "⚠️ 자격 확인 필요 — 전국 대학(원)생 2~4인 팀·전원 재학증명서. 요약서 1쪽·기획서 10쪽은 완성",
        "tags": ["국내", "지자체", "AI", "천안"],
        "blocked_note": "참가자격이 '전국 대학(원)생 2~4인 팀 + 팀원 전원 재학증명서'입니다 — 대표 단독 접수 불가(팀 구성 결정 필요). 아이디어 요약서 1쪽·기획서 10쪽·PDF 형식은 아래대로 완성되어 있습니다.",
        "eligibility": "전국 대학(원)생 2~4인 팀(전원 재학증명서) · 참가비 무료",
        "body": """**한 줄 컨셉**
"천안 어르신도, 장애인도, 다문화 가정도 — 같은 AI를 '말로' 쓸 수 있게 하는 시민용 AI 창구."

**공모 핵심(원문 확인)**
- 주최·주관: 한국기술교육대학교 앵커사업단 / 주제: 천안시 AI 기본사회 실현을 위한 AI 활용 아이디어
- 분야(택1): AI복지 · AI교육 · AI안전·환경 · AI생활·행정 · AI건강·돌봄 · 기타
- 제출: 참가신청서류 PDF · 아이디어 요약서(A4 1쪽) + 기획서(A4 10쪽) PDF · 팀원 재학증명서 PDF
- 일정: 2026-12-08 ~ 2027-01-02 23:59 → 서류평가 1/7 → 발표 1/11 → 리빙랩 1/16·1/23 → 본선 2/2
- 유의: 타 경진대회 제출·수상작 재사용 금지, 본선 3일 오프라인 참석 필수, 개발·시제품 제작 필수 아님

**선택 분야** AI복지(고령자·장애인·취약계층 생활 불편 해소)

**심사 기준 대응(공고의 판단 기준 5개에 1:1 대응)**
| 판단 기준 | 우리 답안 |
|---|---|
| 사회문제 해결 | 천안 65세 이상 인구 비율과 디지털 취약 실태를 공표 통계로 제시 |
| 누구나 혜택 | 앱 설치 없이 전화·문자·키오스크 3경로 |
| 기본 삶과 연결 | 병원 예약·복지 신청·대중교통 3개만 다룬다 |
| AI의 실질 역할 | 음성→서류 초안 변환, 누락 항목 점검 |
| 사회적 책임 | 개인정보 최소 수집·보호자 동의·사람 확인 단계 유지 |

**아이디어 요약서(1쪽) 구성**
문제 3줄 → 해법 3줄 → 작동 방식 3단계 → 기대효과 2줄 → 검증 방법 2줄.

**기획서 10쪽 목차(그대로 쓰면 됨)**
1. 천안의 디지털 격차 현황(공표 통계·출처)
2. 사용자 3명 페르소나(익명)
3. 서비스 흐름도(전화·문자·키오스크)
4. AI가 하는 일과 사람이 하는 일 구분표
5. 화면 5장(큰 글씨·3버튼 원칙)
6. 개인정보·보안 설계(수집 항목·보관 기간)
7. 유사 서비스 비교 3종과 차별점
8. 리빙랩 6주 실행계획(측정 지표 포함)
9. 확장 — 천안시청·복지관·도서관 3곳
10. 예산(0원 시작 + 확장 시 항목별 단가)

**측정 지표(리빙랩)**
완료율(시작→신청 완료), 평균 소요시간(분), 직원 개입 건수 3개만 봅니다.

**권리 100% 검증**
통계는 공표 자료 출처 표기, 페르소나는 완전 창작·익명, 화면은 자체 제작. 타 공모 제출 이력 0건.""",
        "cta": [{"label": "접수 페이지(와라)", "url": "https://walla.my/v/tl4z1eDix3EfJ11qyOrR"},
                {"label": "공모 요강(코드씨)", "url": "https://www.code-c.kr/post/contest/558806"}],
    },
    {
        "id": "k27-dacon-hitl",
        "focus": True,          # 대표 지시(#31842) — 마감 임박, 회차마다 앞자리에 포함
        "title": "데이콘 월간 해커톤 HUMAN IN THE LOOP — 1차 기획서(20쪽) 패키지",
        "when": "2027-01-04T10:00:00+09:00",
        "prize": "총 100만원 (대상 60만 · 최우수 30만 · 우수 10만) + 데이콘 채용 전형 기회",
        "url": "https://teaser.daker.ai/dacon-human-in-the-loop",
        "state": "1차 기획서 작성 가능 — 데이콘 회원 로그인 후 PDF 제출(1인 1팀)",
        "tags": ["국내", "해커톤", "데이콘", "AI"],
        "blocked_note": "데이커 회원가입·로그인 후 기획서 PDF(20쪽 이내)를 제출해야 접수됩니다 — 포털 업로드만 남음. 단계: 1차 기획(~1/4 10:00) → UX/UI(~1/12) → 프로토타입(~1/20) → 최종 발표(1/29 오프라인).",
        "eligibility": "데이커 회원 누구나 · 1인 1팀",
        "body": """**한 줄 컨셉**
"대회 참가자가 마감 3일 전에 '빠진 서류'를 먼저 알게 하는 제출 점검 비서 — 우리가 이미 돌리는 품질 게이트를 그대로 쓰는 아이디어."

**공모 핵심(원문 확인)**
- 주최: 데이콘 / 주제: AI를 활용한 대회 서비스 및 대회 운영 개선(참가자·운영진 관점)
- 1차: 문제 정의 + 서비스·AI 활용 기획, 기획서 PDF 20쪽 이내 → **LLM AI 50% + 심사위원 50%, 30명 선발**
- 이후: UX/UI 설계(1/12) → 프로토타입(1/20) → 발표자료(1/23) → 오프라인 발표(1/29)
- 조건: 1인 팀만, 로그인·서버·플랫폼 연동 필수 아님, 심사위원이 결제·개인 API 키 없이 체험 가능해야 함
- 생성형 AI·바이브코딩 허용(외부 데이터·코드·API는 라이선스·출처 표기)

**문제 정의(참가자 관점)**
참가자는 '무엇이 빠졌는지'를 마감 직전에 압니다. 대회마다 양식·파일명·용량 규칙이 달라서, 같은 실수가 반복됩니다.

**기획서 20쪽 목차**
1. 문제(참가자 인터뷰 3건 요약·익명) 2. 기존 대회 경험 분석 3. 서비스 개요 4. 핵심 기능 4개
5. 화면 흐름 6. AI 역할과 사람 확인 지점 7. 데이터·개인정보 처리 8. 운영진용 기능
9. 측정 지표 10. 4단계 개발 일정 11. 리스크와 대응 12. 라이선스·출처

**핵심 기능 4개(심사위원이 바로 체험 가능하게)**
1. 공고문 붙여넣기 → 요구 서류·형식·마감을 표로 추출(룰 + AI 요약)
2. 제출 파일 업로드 → 파일명·용량·페이지·개인정보 포함 여부 점검
3. 마감 리마인드(3일·1일·6시간 전) 문구 자동 생성
4. 제출 후 체크리스트 PDF 1장(접수번호 기록란 포함)

**AI 역할 구분(휴먼 인 더 루프)**
AI는 '추출·요약·누락 후보'까지만, 최종 제출 판단은 참가자가 누릅니다. AI가 틀릴 수 있는 항목(규정 해석)은 근거 문장을 함께 보여 줍니다.

**측정 지표**
점검 소요시간(분), 누락 발견 건수, 제출 후 반려율(운영진 관점), 재사용률.

**0원 제작**
정적 웹 1장 + 브라우저 내 파일 점검(서버 0). 심사위원이 별도 키 없이 체험 가능.

**권리 100% 검증**
이 아이디어는 나이트호크의 기존 품질 게이트(자체 제작)에서 출발 — 외부 코드 미사용, 공고문은 참가자 입력값으로만 처리.""",
        "cta": [{"label": "데이콘 대회 페이지", "url": "https://teaser.daker.ai/dacon-human-in-the-loop"},
                {"label": "데이콘", "url": "https://dacon.io"}],
    },

    {
        "id": "k28-sme-shortform",
        "focus": True,
        "title": "2026 지역 중소기업 숏폼 영상 공모전 『우리 지역 알짜 챔피언』 — AI 영상 1편",
        "when": "2026-12-24T12:00:00+09:00",
        "prize": "총 6,000만원 · AI 분야 12작품(대상 400만·최우수 300만×2·우수 200만×4·장려 100만×5)",
        "url": "https://www.tipa.or.kr/s040101/view/id/17931",
        "state": "접수 진행 · 소재 기업 동의 확인서 대기(남선 공개 이메일 없음 → 대표 결정)",
        "tags": ["국내", "AI영상", "지역", "숏폼"],
        "blocked_note": "공고 원문 확인: 접수 2026-12-04~12-24 12:00, 구글폼 https://forms.gle/GpRaZ4nxpKMbaZ5q9. 제출물=신청서·기획안(hwp)·영상 원본(1~2분·9:16·1080x1920↑·mp4)·소재 기업 동의 확인서. 동의서가 없으면 심사 제외 가능. 신청서 양식은 downloads/(신청서)_2026_지역_중소기업_숏폼_영상_공모전_신청서_및_기획안.hwp, 동의서만 뽑은 PDF는 deliverables/contests/2026-지역중소기업-숏폼/01-소재기업-동의확인서.pdf.",
        "eligibility": "대한민국 국민 누구나(개인 또는 3인 이내 팀). AI 영상 분야는 직접 촬영 없이 AI로 생성한 영상만.",
        "body": """**한 줄 컨셉**
"동네 공장이 20년 동안 같은 것을 만들어 온 이유를, 1분 30초 안에 보여 줍니다."

**심사 배점(공고 원문·AI 영상 분야)**
| 항목 | 배점 | 답안에서 보여줄 것 |
|---|---|---|
| 기획·스토리 구성력 | 15 | 첫 3초에 '누가 무엇을 만드는지' |
| AI 생성물의 자연스러움 | 15 | 인물 얼굴·손·기계 동작의 어색함 0 |
| 소재 기업 이해도·정보 정확성 | 20 | 설립연도·제품·수출국·직원 수를 화면 자막으로 |
| 공모 취지·기획 의도 일치 | 10 | '지역 중소기업의 숨은 가치'를 마지막 3초에 |
| 창의성 | 20 | 다른 출품작이 안 쓰는 시점(제품 1개의 이동 경로 등) |
| AI 도구 활용의 적절성·난이도 | 20 | 사용 도구 3종과 역할을 엔딩 크레딧에 |

**구성(1분 30초·9:16)**
0:00 현장음 + 자막 "이 공장은 20년째 같은 것을 만듭니다"
0:12 제품이 태어나는 3단계(소재→가공→완성)를 AI 컷 3개로
0:40 숫자 3개(업력·직원 수·수출국)를 큰 글씨로
1:05 사람 손 클로즈업, "기계가 아니라 사람이 맞춘다"
1:20 로고 + "대구 ○○, 우리 지역의 알짜 챔피언"

**0원 제작**
AI 영상 생성 무료 크레딧 + 자체 합성 음악 + 무료 상업용 폰트. 소재 기업 자료는 회사가 준 사실만 사용.

**권리 검증**
회사 로고·제품 사진은 동의 확인서 범위 안에서만, 타 대회 수상작·타인 영상 0건. 수상작 홍보 활용 조항은 공모전 공통 조건임을 확인.""",
        "cta": [{"label": "공고 원문(TIPA)", "url": "https://www.tipa.or.kr/s040101/view/id/17931"},
                {"label": "접수 구글폼", "url": "https://forms.gle/GpRaZ4nxpKMbaZ5q9"}],
    },
    {
        "id": "k29-codegeist-2026",
        "focus": True,
        "title": "Codegeist 2026 — Precedent 심사 대응·보안 설문 마무리",
        "when": "2026-12-22T23:59:00+09:00",
        "prize": "$120,000 (Devpost) + Marketplace 보너스 $1,500",
        "url": "https://codegeist2026.devpost.com/",
        "state": "Devpost 제출 완료 · Atlassian 보안 설문 22/22 제출(2026-12-14 09:46) · Partner Verification 남음",
        "tags": ["해외", "해커톤", "Atlassian", "Forge"],
        "eligibility": "개인·팀 누구나, Forge 앱 제출. Marketplace 리스팅은 심사 승인 필요.",
        "body": """**현재 상태(실측)**
- Devpost 제출 5/5 완료(앱 `Precedent — Decision Memory for Jira`, 설치 링크·영상·저장소)
- Marketplace 리스팅 앱 `1511777439` 제출, 심사 티켓 `ECOHELP-193628`
- 보안 설문: Forge 탭 22/22 응답 후 **Submit for Review 완료**(2026-12-14 09:46:41, "Submission Successful")
- 남은 것: Partner Verification(`ECOHELP-193629`, 기한 2027-01-04) — 사업자등록번호·Tax ID·대표자 영문명·DOB·주소 제출. 2027-01-02 ㈜선행 설립 후 낼지 결정 필요.

**심사 공략**
| 항목 | 답안에서 보여줄 것 |
|---|---|
| 문제 정의 | 결정이 사라져 같은 논의를 반복하는 팀의 시간 |
| 차별성 | 이슈 패널에서 '이 결정을 뒤집는가'를 즉시 판정 |
| 완성도 | 실제 Jira 화면 3장 + 설치 3분 안내 |
| 확장성 | Rovo 에이전트·MCP로 외부 코딩 에이전트까지 연결 |

**주의**
보안 설문의 자동 의존성 스캔·취약점 스캔 항목은 사실대로 No로 제출했다. 실제로 도입하면 리스팅 신뢰 등급이 올라가므로 다음 사이클 과제로 둔다.""",
        "cta": [{"label": "Devpost", "url": "https://codegeist2026.devpost.com/"},
                {"label": "Marketplace 리스팅", "url": "https://marketplace.atlassian.com/apps/1511777439"}],
    },
    {
        "id": "k30-ewc-2027",
        "title": "Entrepreneurship World Cup 2027 — 접수 완료 · 파이널 대비",
        "when": "2027-05-31T23:59:00+09:00",
        "prize": "$1,000,000 풀 (Idea/Seed/Growth 트랙)",
        "url": "https://entrepreneurshipworldcup.com/",
        "state": "접수 완료(2026-12-14) · Idea 트랙 · 피치덱 10장 제출",
        "tags": ["해외", "창업", "소셜벤처", "피치"],
        "eligibility": "18세 이상 개인 또는 법인. Idea 트랙은 매출 없이 개념 검증 단계도 가능. 상금은 법인 계좌로만 지급.",
        "body": """**접수 내용(2026-12-14)**
- 기업명 `Sunhaeng`, 대표 Pyeongse Jang, 한국 거주, Idea 단계
- 21문항 전부 작성: 문제(1인 운영의 인건비 한계·수출 통로 부재·불투명한 참여), 해법(자동화 레이어 + 5개 플랫폼), 수익 3원, 경쟁 우위, 성과(7개 라이브 플랫폼), 팀 1인
- 피치덱: `deliverables/contests/ewc-2026/Sunhaeng-EWC2027-Pitch-Deck.pdf` (10장, 16:9)

**다음 단계**
- Top 250 → 버추얼 부트캠프 → Top 100 → 리야드 파이널. 선정 시 영어 피치 3분과 재무 가정 검증 자료가 필요하다.
- 상금 수령은 법인 계좌만 가능 → 2027-01-02 ㈜선행 설립과 일정이 맞물린다.

**준비물(선정 시 즉시 필요)**
영문 사업계획 1장, 파일럿 10개 점포 계약서, 2027 상반기 실사용 지표.""",
        "cta": [{"label": "EWC", "url": "https://entrepreneurshipworldcup.com/"},
                {"label": "규정", "url": "https://entrepreneurshipworldcup.com/rules/"}],
    },
    {
        "id": "k31-aws-amplify-2027",
        "title": "AWS Amplify Your Ideas Hackathon — 라이브 앱 제출",
        "when": "2027-01-15T23:59:00+09:00",
        "prize": "$100,000 (카테고리 챔피언 $15,000×5 · 러너업 $5,000×5)",
        "url": "https://builder.aws.com/build/hackathons",
        "state": "참가 등록 완료(@Studio Haebom) · AWS 계정·Amplify 배포·라이브 URL 미완",
        "tags": ["해외", "해커톤", "AWS", "Amplify"],
        "blocked_note": "제출 요건 8개 중 3개가 미완: ① AWS Agent Toolkit에 Amplify 스킬 설치 증빙 ② AWS Amplify 무료 티어 배포 ③ 심사 기간 공개 URL. AWS 계정+결제수단 등록이 필요해 대표 결정 사항. 나머지(깃허브 저장소·README, 3분 데모 영상, 500단어 아티클, 카테고리 태그)는 0원으로 준비 가능.",
        "eligibility": "18세 이상 builder.aws.com 프로필 보유자. 일부 국가 제외.",
        "body": """**심사 배점(공고 원문·각 25%)**
| 항목 | 답안에서 보여줄 것 |
|---|---|
| 기술 혁신·독창성 | Amplify를 예상 밖 조합으로 쓰는 지점 1개 |
| 완성도·실행력 | 공개 URL의 응답 속도·에러 처리·README 재현성 |
| 유용성·임팩트 | 특정 사용자 1명을 이름 붙여 보여주기 |
| 창의성·스토리텔링 | 아티클·영상에서 '아하' 순간 1개 |

**후보 앱**
「한 장 정산」 — 소상공인이 영수증 사진 1장을 올리면 품목·금액·부가세를 뽑아 월 장부로 쌓고, 마감일에 맞춰 요약을 보내는 앱. Amplify Hosting + Auth + Data + Storage만으로 구현하고 별도 서버를 두지 않는다.

**왜 심사에서 통할까**
- 기술: Amplify Data의 소유자 기반 접근 제어를 '가게 단위'로 쓰는 조합이 흔치 않다. 같은 데이터를 사장과 직원이 다른 권한으로 본다.
- 실행력: 로그인 → 영수증 1장 → 장부 1줄까지 3클릭. 용량 초과·인식 실패 같은 실패 지점마다 안내 문구를 둔다.
- 유용성: 사용자를 '하루 마감에 40분을 쓰는 1인 매장 사장'으로 특정한다.
- 스토리: 아티클에는 '영수증을 모으는 게 문제가 아니라 마감일에 뒤늦게 아는 게 문제'라는 아하 순간을 쓴다.

**비용 설계(아티클에 그대로 적을 수치)**
Amplify Hosting 무료 티어, Auth 월간 활성 사용자 무료 구간, Data 저장 용량 무료 구간 안에서 운영 → 파일럿 10개 매장까지 월 0원.

**남은 준비(0원)**
깃허브 저장소·README(스크린샷 3장·재현 절차), 3분 데모 영상(문제 30초·시연 90초·비용 30초), 500단어 아티클, 카테고리 태그 `#workplace-efficiency`.""",
        "cta": [{"label": "해커톤", "url": "https://builder.aws.com/build/hackathons"}],
    },
    {
        "id": "k32-kaggle-name-that-llm",
        "title": "Kaggle Name That LLM — 18개 모델 저자 판별",
        "when": "2027-01-13T23:59:00+09:00",
        "prize": "$50,000 (1~10위 각 $5,000)",
        "url": "https://www.kaggle.com/competitions/name-that-llm",
        "state": "미참가 · 계정 신원인증 필요(대표 1회 인증 후 자동 제출 가능)",
        "tags": ["해외", "데이터", "Kaggle", "NLP"],
        "blocked_note": "Kaggle이 이 대회에 신원인증(identity verification)을 요구한다. 계정이 미인증 상태라 참가·데이터 다운로드·노트북 제출이 모두 막힌다(API 403 확인). 인증은 본인만 가능.",
        "eligibility": "Kaggle 계정 + 신원인증. 팀 최대 인원은 규정 확인 필요.",
        "body": """**과제**
40~250단어 지문을 18개 프런티어 모델(OpenAI 5·Google 4·Anthropic 5·Qwen·ZAI 2·Moonshot) 중 어느 것이 썼는지 분류. 평가지표는 클래스별 재현율 평균(Balanced Accuracy).

**베이스라인 설계(CPU)**
1. 문자 3~5gram TF-IDF + 로지스틱 회귀(다항) → 1차 기준선
2. 문장부호·줄바꿈·마크다운 습관 등 표층 특징을 수치로 추가
3. 클래스 불균형 보정(class_weight)과 확률 보정으로 Balanced Accuracy 최적화

**왜 이 접근인가**
지문이 40~250단어로 짧고 주제가 제각각이라, 의미보다 표층 습관(문장 길이 분포, 쉼표·세미콜론·대시 사용, 소제목·목록 표기, 따옴표 스타일)이 더 잘 갈린다. 그래서 대형 모델보다 문자 n-gram + 선형 분류가 먼저다.

**검증 방법**
훈련 데이터를 모델별로 층화 추출해 5-fold로 나누고 Balanced Accuracy를 그대로 지표로 쓴다. 재현율이 낮은 모델(같은 연구소의 flash 계열 등)을 따로 뽑아 그 구간만 특징을 보강한다.

**주의**
test.csv는 상호작용 세션에서 1행만 보이고 제출 시 약 4,000행으로 재실행된다. 인터넷 차단 환경이므로 외부 모델·사전학습 가중치 다운로드는 불가하고, 공개 배포된 것만 쓸 수 있다.""",
        "cta": [{"label": "대회", "url": "https://www.kaggle.com/competitions/name-that-llm"}],
    },
    {
        "id": "k33-kaggle-santa-2026",
        "title": "Kaggle Santa 2026 — The Elf Calculator (최단 산술 프로그램)",
        "when": "2027-01-28T23:59:00+09:00",
        "prize": "$50,000 (1위 $12,000 · 2~3위 $10,000 · 4위 $8,000 + 루돌프상 $10,000)",
        "url": "https://www.kaggle.com/competitions/santa-2026",
        "state": "미참가 · 계정 신원인증 필요",
        "tags": ["해외", "데이터", "Kaggle", "최적화"],
        "blocked_note": "Kaggle 신원인증 필요(참가·다운로드 403). 인증은 본인만 가능.",
        "eligibility": "Kaggle 계정 + 신원인증.",
        "body": """**과제**
1,000개 퍼즐마다 48개 레지스터와 사칙연산만으로 목표 숫자를 만들어야 하고, 점수는 전체 명령 수 합(낮을수록 좋음).

**접근**
1. 목표값을 인수분해해 곱셈 사슬로 구성(나눗셈은 정확히 나눠질 때만)
2. 공통 부분식(subexpression)을 레지스터에 남겨 목표들이 함께 쓰도록
3. 남은 목표는 덧셈·뺄셈으로 보정, 명령 수 상한 4,096과 레지스터 48개를 넘지 않게 관리

**왜 이 순서인가**
샘플 제출이 퍼즐당 최대 2,873명령을 쓴다. 같은 목표를 곱셈 사슬로 만들면 명령이 수십 개로 줄어드는 퍼즐이 많으므로, 먼저 곱셈 구조를 찾고 남는 것만 덧셈으로 메우는 편이 전체 합을 가장 크게 줄인다.

**검증 절차(제출 전 필수)**
자체 리플레이어로 1,000개 프로그램을 그대로 실행해 ① 모든 명령의 레지스터가 정의된 값을 갖는지 ② 값이 퍼즐의 value_limit을 넘지 않는지 ③ 목표들이 모두 한 번 이상 등장하는지 확인한다. 하나라도 어긋나면 그 퍼즐만 다시 생성하고, 통과한 파일만 제출한다(무효 프로그램 1개면 제출 전체가 거부된다).

**0원·시간 계획**
CPU만 사용, 퍼즐당 3초 예산. 남는 시간에 상위 50개 퍼즐만 탐색 폭을 넓힌다.""",
        "cta": [{"label": "대회", "url": "https://www.kaggle.com/competitions/santa-2026"}],
    },
    {
        "id": "k34-kaggle-nfl-bdb-2027",
        "title": "Kaggle NFL Big Data Bowl 2027",
        "when": "2027-01-06T23:59:00+09:00",
        "prize": "$100,000",
        "url": "https://www.kaggle.com/competitions/nfl-big-data-bowl-2027",
        "state": "미참가 · 계정 신원인증 필요 · 데이터 규모 큼(추적 데이터)",
        "tags": ["해외", "데이터", "Kaggle", "스포츠"],
        "blocked_note": "Kaggle 신원인증 필요. 또한 추적 데이터 용량이 커서 로컬 학습보다 노트북 실행이 안전하다.",
        "eligibility": "Kaggle 계정 + 신원인증.",
        "body": """**접근**
1. 플레이 단위 집계 특징(속도·가속도·분리 거리·방향 변화·수비수와의 각도) 생성
2. LightGBM 베이스라인으로 먼저 제출해 리더보드 기준선을 확보한 뒤 특징을 늘린다
3. 상위권과 오차가 큰 플레이 구간을 뽑아 '무엇이 빠졌는지'를 한 줄로 정리

**평가 기준**
회차 공지의 채점식을 먼저 확인하고, 점수가 RMSE인지 분류 정확도인지에 따라 목적함수를 바꾼다. 어느 쪽이든 리더보드 전체 순위보다 '오차 상위 20개 플레이'를 먼저 읽는 습관을 유지한다.

**작업 순서**
데이터 로딩 → 플레이 단위 재구성 → 특징 20개 → 베이스라인 제출 → 오차 분석 → 특징 교체. 각 단계마다 제출 파일을 남겨 되돌릴 수 있게 한다.

**주의**
2027 시즌 규정상 제출 형식(노트북 필수 여부·외부 데이터 허용 범위)은 참가 후 공지로 확인해야 한다. 과거 회차처럼 피처 설계형이면 노트북 1개로 끝나고, 예측형이면 추적 데이터 전처리가 절반을 차지한다. CPU 환경에서는 학습 시간이 길어지므로 플레이 단위로 잘라 병렬 처리한다.""",
        "cta": [{"label": "대회", "url": "https://www.kaggle.com/competitions/nfl-big-data-bowl-2027"}],
    },
]

# 🏆 공모전 최우선 1순위 (2026-12-16 대표 지시 #42863·#42879·#43060)
#   data/dawn-contests.json 의 1순위(완성·승인 대기 → 제작 착수) 공모전을 **은행 맨 앞**에 둔다.
#   회차마다 이 중 1건이 공모전 패키지로 나오고, 마지막 상태는 항상 '완성본 + 대표 승인 대기'다.
#   (제출·메일·SNS 게시는 대표 승인 전 코드로 차단 — pending_publish 의 승인 잠금)
if DC is not None:
    try:
        CONTESTS = DC.merge_into_bank(CONTESTS)
    except Exception as _dc_exc:                      # noqa: BLE001 - 파일이 깨져도 기존 은행으로 돈다
        print(f"[production] 공모전 1순위 연결 실패({type(_dc_exc).__name__}: {_dc_exc}) — 기존 은행으로 진행")

# ─────────────────────────────────────────────────────────────────────────────
# 3. 신규 수익화·외주·제휴·마트/소상공인 영업 발굴 (12종 중 회차마다 5건)
# ─────────────────────────────────────────────────────────────────────────────
GROWTH = [
    {
        "id": "g01-grant-writing",
        "kind": "B2B 외주",
        "title": "소상공인 정부지원 신청서 대행 — 15만원 상품",
        "tags": ["외주", "지원금", "소상공인"],
        "body": """**고객** 정부지원 공고를 봤지만 서류에서 멈춘 소상공인.

**상품** 신청서 + 사업계획서 10쪽 작성 대행 15만원. 1차 상담 30분, 초안 3일, 수정 2회.

**왜 지금** 연말·연초 공고가 몰리고, 대부분은 '무엇을 써야 하는지'에서 시간을 다 씁니다.

**첫 단계(20분)**
최근 공고 1건을 골라 요구 서류 목록만 표로 뽑아 둡니다. 그 표가 그대로 상품 소개가 됩니다.

**보낼 문자 초안**
"사장님, ○○지원 공고 서류 목록 정리해 봤습니다. 신청서·계획서·증빙 3종인데 계획서가 배점의 절반입니다. 초안 3일 안에 드리고, 사장님은 확인만 하시면 됩니다. 필요하시면 목록부터 보내드릴까요?"

**가격 근거** 10쪽 × 1.5만원. 첫 3건은 12만원으로 사례를 만듭니다.

**0원** 등록비 없는 외주 플랫폼(돌파구)에서 시작.""",
        "cta": [{"label": "돌파구 외주", "url": "https://dolpagu.com"}],
    },
    {
        "id": "g02-subtitle",
        "kind": "B2B 외주",
        "title": "유튜브 자막 번역 — 2.5만원 고정가",
        "tags": ["외주", "번역", "자막"],
        "body": """**고객** 해외 유입을 늘리고 싶은 국내 채널, 한국어 자막이 필요한 해외 채널.

**상품** 10분 영상 자막 번역·타임코드 2.5만원. 납기 48시간.

**첫 단계(30분)**
공개 영상 1편(3분)을 직접 번역해 샘플 1장을 만듭니다. 샘플이 상품입니다.

**보낼 메시지 초안**
"○○ 채널 잘 보고 있습니다. 최근 영상 3편에 영어 자막이 없어서 해외 시청자에게는 내용이 닿지 않는 것 같습니다. 3분 샘플 한 편 무료로 만들어 보내드릴까요? 마음에 드시면 10분 기준 2.5만원입니다."

**가격 근거** 10분 번역 2시간 × 시급 1.2만원 + 검수.

**0원** 샘플은 공개 영상 링크만 받아 작업. 별도 장비 없음.

**주의** 남의 영상을 재업로드하지 않고 자막 파일만 납품합니다.""",
        "cta": [{"label": "돌파구 외주", "url": "https://dolpagu.com"}],
    },
    {
        "id": "g03-mart-ricecake",
        "kind": "마트·소상공인",
        "title": "소포장 떡 납품처 5곳 — 방문 멘트 포함",
        "tags": ["그린마트", "납품", "B2B"],
        "body": """**목표** 소포장 떡을 납품할 지역 매장 5곳을 정하고, 방문 1회로 담당자 이름과 납품 조건을 확보.

**후보 유형**
1. 아침에 여는 편의점·미니마트 2. 학교·학원가 카페 3. 병원·요양시설 구내매점 4. 지역 베이커리 5. 급식 납품 업체.

**방문 멘트(30초)**
"사장님, 저는 그린마트에서 근무합니다. 소포장 떡을 낱개로 드리는 상품인데, 아침에 1~2개만 필요하신 손님이 많더라고요. 샘플 2개 드리고 납품 조건만 여쭤보려고 왔습니다. 하루 몇 개 정도 나가실 것 같으세요?"

**확인할 것**
납품 단가·최소 수량·유통기한·반품 조건·결제 주기.

**첫 단계(40분)**
반경 1km 안에서 후보 10곳을 적고 5곳을 고릅니다. 샘플 2개씩 준비합니다.

**0원** 샘플은 매장 재고로. 차량은 기존 이동 동선에 붙입니다.

**주의** 위생·표시 기준은 매장 기준을 따르고, 초과 생산은 하지 않습니다.""",
        "cta": [{"label": "그린마트 업무 메모", "url": "https://wewinjps.github.io/nighthawk-command/#view-ops"}],
    },
    {
        "id": "g04-mart-subsidy",
        "kind": "마트·소상공인",
        "title": "2027 농축산물 할인지원 — 매장 신청 준비",
        "tags": ["그린마트", "지원금", "농축산"],
        "body": """**목표** 매장이 직접 받을 수 있는 할인지원을 1건 신청해, 고객 할인과 매출을 동시에 만든다.

**준비물**
사업자등록증, 매장 임대차계약서, 최근 매출 증빙, 정산 계좌, 취급 품목 목록.

**확인 순서**
1. 올해 공고의 신청 자격(매장 규모·품목) 확인.
2. 지원 한도와 자부담 비율 확인.
3. 신청서 작성 후 증빙 첨부.
4. 정산 방법(카드사·지원기관) 확인.

**첫 단계(30분)**
공고 PDF에서 '신청 자격'과 '제출 서류' 두 항목만 캡처해 매장 서류함에 넣습니다.

**매장 적용 예시**
"이번 주 토요일, ○○ 품목 10% 할인 — 지원사업 참여 매장" POP 1장.

**0원** 신청 자체는 무료. 유료 대행은 쓰지 않습니다.

**주의** 지원금은 정산 후 지급되는 경우가 많아, 자부담 현금 흐름을 먼저 계산합니다.""",
        "cta": [{"label": "일정·업무에서 확인", "url": "https://wewinjps.github.io/nighthawk-command/#view-ops"}],
    },
    {
        "id": "g05-review-care",
        "kind": "소상공인 서비스",
        "title": "리뷰 관리 대행 — 월 5만원 미니 서비스",
        "tags": ["소상공인", "리뷰", "구독"],
        "body": """**고객** 리뷰는 쌓이는데 답글을 못 다는 가게.

**상품** 주 1회 리뷰 확인 + 답글 초안 10건 + 월간 요약 1장, 월 5만원.

**첫 단계(25분)**
주변 가게 3곳의 공개 리뷰를 보고, 답글이 없는 리뷰 수를 셉니다. 그 숫자가 영업 자료입니다.

**보낼 메시지 초안**
"사장님, ○○ 가게 리뷰 20개 중 답글이 없는 게 12개였습니다. 별점 낮은 리뷰에 답글만 달아도 다음 손님 판단이 달라집니다. 이번 주 10건 초안을 무료로 만들어 보여드릴까요?"

**왜 0원으로 시작되나** 공개 리뷰만 읽고 글만 씁니다. 서버·광고비 없음.

**주의** 리뷰 조작·대가성 답글은 하지 않습니다. 사실만 확인해 정중히 답합니다.""",
        "cta": [{"label": "돌파구 외주", "url": "https://dolpagu.com"}],
    },
    {
        "id": "g06-qr-calculator",
        "kind": "마트·소상공인",
        "title": "매장 QR 계산기 — 오프라인 고객을 온라인으로",
        "tags": ["그린마트", "QR", "유입"],
        "body": """**아이디어** 계산대 옆 QR 1장으로 무료 계산기를 열게 하고, 계산기 하단에서 전자책으로 연결.

**QR 내용** "이번 달 카드값, 3분이면 계산됩니다" → 무료 웹툴 허브.

**설치**
A5 안내판 1장, 계산대 우측, 문구 3줄(무료·가입 없음·30초).

**측정**
QR 전용 주소(UTM)로 열린 수와 상품 클릭 수를 주 1회 확인.

**첫 단계(20분)**
QR을 만들고 매장에서 직원 1명에게 직접 열어 보게 합니다. 안 열리면 문구를 바꿉니다.

**0원** QR 생성·인쇄(매장 프린터)만.

**주의** 고객 개인정보를 받지 않습니다. 화면에 입력한 숫자는 브라우저에만 남습니다.""",
        "cta": [{"label": "무료 웹툴 허브", "url": "https://wewinjps.github.io/moneytools/"}],
    },
    {
        "id": "g07-coupang",
        "kind": "제휴",
        "title": "쿠팡파트너스 — 계산기 글 3편에 제휴 링크",
        "tags": ["제휴", "쿠팡", "SEO"],
        "body": """**구조** 검색으로 들어오는 계산기 글 3편에 실제로 필요한 물품 링크를 1개씩 붙입니다.

**글 3편**
1. 가계부 시작 → 다이어리·스티커
2. 전세 준비 → 서류 보관 파일
3. 프리랜서 세금 → 영수증 정리함

**첫 단계(25분)**
이미 쓴 글 3편을 고르고, 각 글에 어울리는 상품 1개를 정합니다. 억지로 끼워 넣지 않습니다.

**전환 문장 예**
"계산은 여기서 끝내고, 영수증은 한 곳에 모아두면 3월이 편합니다. (제휴 링크)"

**주의**
제휴 고지를 글 상단에 넣습니다. 구매 없이도 글이 유용해야 합니다.

**0원** 가입·링크 발급 무료.""",
        "cta": [{"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"}],
    },
    {
        "id": "g08-audiobook",
        "kind": "신규 수익화",
        "title": "퍼블릭 도메인 명저 — 짧은 오디오북 1편",
        "tags": ["번역", "오디오북", "퍼블릭도메인"],
        "body": """**아이디어** 이미 번역한 퍼블릭 도메인 명저 1편을 20~30분 분량의 오디오북으로 만들어 같은 상품군을 넓힙니다.

**왜** 같은 원고로 새 상품이 되고, 이동·취침 시간에 듣는 수요가 있습니다.

**첫 단계(40분)**
번역본 1편에서 20분 분량(약 3,000단어)을 고르고, 낭독 대본으로 문장을 다듬습니다.

**제작**
직접 낭독 → 조용한 방에서 휴대폰 녹음 → 무료 편집으로 앞뒤 자르기. 배경음악은 직접 만든 것 또는 무료 라이선스만.

**판매**
기존 전자책에 '오디오북 추가' 옵션으로 묶어 가격을 올립니다.

**주의** 원저작자가 퍼블릭 도메인인지, 번역·낭독 권리가 본인에게 있는지 먼저 확인합니다.""",
        "cta": [{"label": "크티 전자책", "url": "https://ctee.kr/place/moneyarchivelab"}],
    },
    {
        "id": "g09-notion-b2b",
        "kind": "신규 수익화",
        "title": "Notion 템플릿 B2B 라이선스 — 팀 10인 팩",
        "tags": ["Notion", "B2B", "템플릿"],
        "body": """**아이디어** 개인용으로 만든 예산·부업 트래커를 '팀 10인 팩'으로 바꿔 소규모 사업장에 판매.

**상품** 팀 예산 보드 + 지출 요청 흐름 + 월간 리포트 1장. 1팀 3만원, 10팀 한정.

**첫 단계(30분)**
기존 템플릿에서 개인 정보를 지우고, 팀용 화면 2개(지출 요청·월간 요약)만 추가합니다.

**보낼 메시지 초안**
"대표님, 팀 지출을 카톡으로 받고 계시면 월말에 정리가 안 됩니다. 요청→승인→기록이 한 화면에서 되는 Notion 보드를 만들어 봤습니다. 10분 화면 공유로 보여드릴까요?"

**0원** Notion 무료 플랜으로 시연.

**주의** 고객 데이터를 템플릿에 넣지 않습니다. 빈 양식으로 납품합니다.""",
        "cta": [{"label": "Notion 템플릿", "url": "https://moneyarchivelab.gumroad.com"}],
    },
    {
        "id": "g10-kmong-correction",
        "kind": "B2B 외주",
        "title": "사업계획서 1:1 첨삭 — 건당 3만원",
        "tags": ["외주", "첨삭", "사업계획서"],
        "body": """**고객** 초안은 있는데 배점 기준을 모르는 창업자.

**상품** 10쪽 첨삭 + 배점표 대조 3만원, 72시간.

**첫 단계(20분)**
공고 배점표를 표로 옮기고, 각 항목에 '초안에서 보이는 문장'을 하나씩 연결합니다. 이 표가 상품 설명이 됩니다.

**보낼 메시지 초안**
"계획서 초안 보내주시면 공고 배점표와 문장을 하나씩 대조해 '빠진 항목'만 표로 정리해 드립니다. 3만원, 72시간입니다. 먼저 1쪽만 무료로 봐드릴까요?"

**차별점** 대필이 아니라 첨삭입니다. 지원자 본인의 말이 남아야 면접에서 답이 나옵니다.

**주의** 허위 실적·과장 수치를 넣지 않습니다.""",
        "cta": [{"label": "크몽", "url": "https://kmong.com"}],
    },
    {
        "id": "g11-noodle-shop",
        "kind": "가족 매장",
        "title": "진주 국시집 — 배달앱 메뉴판·사진 개선",
        "tags": ["진주면사무소국시집", "배달", "사진"],
        "body": """**목표** 배달앱에서 '메뉴 이름만 보고는 뭔지 모르는' 문제를 줄여 주문 전환을 올린다.

**할 일 3개**
1. 대표 메뉴 5개의 설명을 한 줄씩 새로 씁니다(재료·맛·양).
2. 휴대폰 자연광으로 사진 5장을 다시 찍습니다(위에서, 그릇 가득).
3. 세트 구성 1개를 만듭니다(국수+사이드).

**메뉴 설명 예**
"멸치·다시마 육수에 잔치국수 — 국물이 담백해서 매일 먹어도 부담 없는 한 그릇."

**첫 단계(30분)**
현재 배달앱 화면을 캡처해 설명이 없는 메뉴를 표시하고, 5개만 고칩니다.

**0원** 사진은 휴대폰, 설명은 직접 작성.

**주의** 실제와 다른 사진·과장 설명은 환불·평점 하락으로 돌아옵니다.""",
        "cta": [{"label": "진주 국시집 메모", "url": "https://wewinjps.github.io/nighthawk-command/"}],
    },
    {
        "id": "g12-local-class",
        "kind": "신규 수익화",
        "title": "동네 1시간 클래스 — 「가계부 3칸」 오프라인",
        "tags": ["강의", "지역", "가계부"],
        "body": """**아이디어** 온라인 상품을 1시간 오프라인 클래스로 바꿔 지역에서 먼저 검증합니다.

**구성** 10분 문제, 30분 3칸 가계부 작성, 15분 질의, 5분 다음 안내.

**가격** 1인 1만원(교재 포함) 또는 카페 공간 협찬 시 무료 + 교재 판매.

**첫 단계(25분)**
동네 카페 2곳에 '평일 저녁 1시간, 6명' 조건으로 공간 협찬을 문의합니다.

**보낼 메시지 초안**
"사장님, 평일 저녁 비는 시간에 6명짜리 가계부 클래스를 열고 싶습니다. 참가자는 음료를 주문하고, 저는 교재를 준비합니다. 공간만 쓸 수 있을까요? 1회 1시간입니다."

**0원** 공간 협찬 + 교재는 이미 만든 PDF.

**주의** 모집은 지역 커뮤니티 1곳에만 올려 과장하지 않습니다.""",
        "cta": [{"label": "2027 가계부 트래커", "url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"}],
    },
    {
        "id": "g13-ondal-grant",
        "kind": "지원사업",
        "title": "「온달맛집 버섯재배사」(478-91-01893) 사업자로 받을 수 있는 지원사업 매칭표",
        "tags": ["온달맛집", "버섯재배사", "지원금"],
        "body": """**전제(사실)** 사업자등록은 있지만 실제 영업실적이 없는 상태다. 매출·고용 실적을 요구하는 사업은 지금 단계에서 대상이 아니다 — 먼저 '신규·예비' 트랙만 본다.

**매칭표 뼈대(공고마다 요건은 원문 확인)**
| 사업 유형 | 요구하는 것 | 우리 상태 | 지금 신청 가능? |
|---|---|---|---|
| 농업·농촌 창업 지원 | 사업장·품목·재배계획 | 사업자 있음, 재배 실적 없음 | 재배계획서 준비 후 |
| 소상공인 정책자금 | 매출·신용 | 매출 없음 | 보증 상담 필요 |
| 지자체 신규 창업 지원 | 사업자등록 후 기간 | 등록연도 확인 필요 | 등록일 확인 후 |
| 공공조달(나라장터) | 사업자·품목 등록 | 품목 미등록 | 품목 등록부터 |

**첫 단계(오늘 30분)** ① 사업자등록증상 업종코드 확인(버섯 재배·농산물 도소매 여부) ② 등록일자 확인 ③ 품목 등록 가능 여부 확인.

**주의** 실적을 꾸며 쓰지 않는다. 매출 0원을 숨기면 나중에 환수·불이익 대상이 된다.""",
        "cta": [{"label": "기업마당 공고", "url": "https://www.bizinfo.go.kr"}],
    },
    {
        "id": "g14-mushroom-0won",
        "kind": "수익화",
        "title": "버섯재배사 사업자를 쓰는 0원 수익화 3트랙 (그린마트·지역 연계)",
        "tags": ["버섯", "직거래", "그린마트"],
        "est_min": 40,
        "body": """**1) 지역 소매 납품** 점장으로 일하는 매트에 '버섯 소포장' 납품 제안 — 단가는 시세 확인, 최소 수량·납기·결제주기 3개만 문서로 합의. 매트 입장에서도 신선품 직거래는 이점이 있다.

**2) 체험·교육** 재배사가 있으면 '버섯 키우기 1일 체험'이 된다. 재료비만 받고 공간은 자기 것 — 학교·아파트 커뮤니티 대상, 모집은 지역 카페 1곳에만.

**3) B2B 소량 납품** 식당·급식에 '샘플 1kg 무료'로 시작해 재주문만 받는다. 견적서에는 등급·보관·납기만 적는다.

**손익 계산 틀** 재료비+배송+수수료를 빼고 1팩당 남는 돈을 먼저 계산한다. 남는 돈이 500원 이하면 수량을 늘리지 않는다.

**주의** 식품 판매는 표시·보관 기준을 지켜야 한다 — 포장 표시사항은 판매 전에 확인한다.""",
        "cta": [{"label": "그린마트 떡·신선품 납품 메모", "url": "https://wewinjps.github.io/nighthawk-command/"}],
    },
    {
        "id": "g15-age44-policy",
        "kind": "정책 탐색",
        "title": "만 44세·직장인(월 400)·대구·사천 — 지금 맞는 지원정책 5종 찾기",
        "tags": ["44세", "직장인", "대구", "사천"],
        "est_min": 35,
        "body": """**조건 정리** 만 44세 · 직장인(월 소득 400만원대) · 거주 대구 서구 · 사천에 토지 보유 · 사업자 1개(실적 없음).

**찾을 5개 분야(요건은 공고·기관 확인)**
1. 중장년·재직자 직무전환 훈련(고용센터·HRD) — 무료·훈련수당 여부 확인
2. 대구 청년·중장년 창업·소상공인 교육 — 사업자 유지 상태로 수강 가능한지
3. 주택·전세자금·이자지원(대구) — 소득·무주택 요건
4. 사천 농지·영농 관련 지원(시청 농정과) — 보유 토지 활용
5. 국민연금·건강보험 절감(겸업·지역가입) — 사업자 유지 비용 점검

**표 만들기** 분야 | 담당 기관·사이트 | 마감 | 내 요건 충족 여부(○/×/확인) | 필요한 서류 | 담당자

**첫 단계(오늘)** ③번 주거 1건만 요건을 읽고 ○/×를 채운다. 5개를 동시에 시작하면 아무것도 안 된다.

**주의** 소득·자산 기준 넘으면 받을 수 없다 — 과장 없이 있는 그대로 확인한다.""",
        "cta": [{"label": "보조금24", "url": "https://www.gov.kr/portal/rcvfvrSvc/main"}],
    },
    {
        "id": "g16-local-calendar",
        "kind": "정책 탐색",
        "title": "대구·사천 지자체 공고 주기 점검 — 월 1회 신청 캘린더",
        "tags": ["대구", "사천", "캘린더"],
        "est_min": 25,
        "body": """**왜 주기인가** 지자체 지원사업은 공고 기간이 2~3주로 짧다. 매주 같은 요일에만 확인해도 놓치지 않는다.

**확인처 4곳** ① 대구시청 고시·공고 ② 서구청 공지 ③ 사천시청 고시·공고 ④ 경남·경북 중장년·소상공인 지원기관.

**캘린더 규칙** 매주 월요일 10분 — 새 공고 제목만 훔어 보고, 조건이 맞는 것만 표에 옮긴다. 접수는 마감 5일 전에만 한다.

**표 형식** 공고명 | 기관 | 마감 | 지원 내용 | 자격(내 조건 대비 ○/×) | 필요 서류 | 진행 상태

**자동화** 나이트호크가 공고 제목·마감을 긁어 기록하고, 사람이 필요한 신청서만 피클에게 넘긴다.

**주의** 마감일이 '상시'인 사업도 예산 소진 시 닫힌다 — 일찍 넣는다.""",
        "cta": [{"label": "대구시 고시·공고", "url": "https://www.daegu.go.kr"}],
    },
    # ── 아래는 크몽·돌파구 외주, 온달맛집·마트·국시집 영업, 지역 B2B ──
    {
        "id": "g17-kmong-cover",
        "kind": "크몽 외주",
        "title": "크몽 — 전자책 표지·내지 편집 (건당 3만원)",
        "tags": ["크몽", "외주", "편집"],
        "est_min": 30,
        "body": """**상품** "전자책 표지 1종 + 내지 20쪽 정리" 30,000원. 납기 2일, 수정 1회.

**왜 파는가** 9,900원짜리 전자책을 만든 사람은 표지에서 막힙니다. 이건 이미 13권을 만든 쪽이 가장 빨리 답할 수 있는 일입니다.

**상품 첫 3줄**
① 결과물: 표지 PNG 1장(1600×2400) + 내지 PDF
② 소요: 원고 주시면 2일
③ 수정: 1회 무료

**작업 순서**
1. 원고 제목·부제·대상 독자 3줄 받기
2. 표지 시안 2개(색 2가지) 보내고 1개 선택
3. 내지: 폰트 2종·여백 통일·목차 자동 생성
4. 납품: PNG·PDF·원본 파일

**첫 문의 응대**
"원고 분량과 독자층만 알려주시면 표지 시안 2개를 먼저 보여드리고 시작하겠습니다."

**주의**
남의 이미지·폰트를 쓰지 않습니다. 상업 이용 가능 폰트 목록을 상품 설명에 미리 적어 두면 분쟁이 줄어듭니다.""",
        "cta": [{"label": "크몽(직접 등록)", "url": "https://kmong.com"}],
    },
    {
        "id": "g18-dolpagu-thumb",
        "kind": "돌파구 외주",
        "title": "돌파구 — 썸네일·숏폼 편집 (건당 5만원)",
        "tags": ["돌파구", "외주", "숏폼"],
        "est_min": 35,
        "body": """**상품** "롱폼 1편 → 썸네일 1장 + 숏폼 3편(15~30초)" 50,000원. 납기 3일.

**왜 이 조합인가** 유튜버가 가장 자주 시키는 일이 '같은 영상으로 숏폼 3편'입니다. 편집 난이도는 낮고 반복 주문이 나옵니다.

**작업 순서**
1. 원본 영상 링크 + 자막 파일 받기
2. 훅 3개 지점 표시(첫 3초가 살아 있는 구간)
3. 세로 크롭·자막·무음 구간 제거
4. 납품: mp4 3개 + 썸네일 PNG 1장

**상품 첫 3줄**
① 결과물: 숏폼 3편 + 썸네일 1장
② 소요: 영상 1편 기준 3일
③ 수정: 자막 오타 수정 무료

**주의**
배경음은 채널이 가진 라이선스 음원만 사용. 남의 영상·음악을 섞지 않습니다.""",
        "cta": [{"label": "돌파구", "url": "https://dolpagu.com"}],
    },
    {
        "id": "g19-ondal-delivery",
        "kind": "온달맛집 영업",
        "title": "온달맛집(버섯재배사) — 지역 식당·급식 소분 납품 제안서",
        "tags": ["온달맛집", "납품", "B2B"],
        "est_min": 45,
        "body": """**사업자** 「온달맛집 버섯재배사」(478-91-01893). 실제 영업 실적이 없는 상태이므로 **거래 전 재고·생산 가능량을 먼저 확정**합니다.

**제안 대상 3곳 유형**
① 진주·대구 국수집·국밥집(버섯 소분 1kg) ② 지역 급식(주 1회 5kg) ③ 마트 반찬코너(200g 소포장).

**제안 문구(방문·메일 공통)**
"지역에서 버섯을 소분해 드립니다. ① 1kg 단위 ② 주 2회 배송 ③ 당일 채취분. 샘플 500g 먼저 드리고 결정하셔도 됩니다."

**가격 계산**
원가 + 포장 + 배송 ÷ 수량 → 최소가. 무료 웹툴 「소분 납품 마진 계산기」로 확인.

**첫 단계(오늘)**
- 거래처 후보 5곳을 표로 적기(상호·거리·현재 버섯 사용 여부)
- 샘플 500g 2개 준비
- 방문은 영업이 끝나는 오후 3시 이후

**주의**
식품 접객업·표시 기준을 확인하고, 실제 생산량보다 많이 약속하지 않습니다. 세금계산서 발행 가능 여부도 미리 정리합니다.""",
        "cta": [{"label": "마트 업무 자료", "url": "https://wewinjps.github.io/nighthawk-command/"}],
    },
    {
        "id": "g20-mart-school",
        "kind": "그린마트 영업",
        "title": "그린마트 — 어린이집·학교 간식 소분 납품 제안",
        "tags": ["그린마트", "납품", "지역"],
        "est_min": 40,
        "body": """**제안** 매장에서 이미 취급하는 과일·떡·주스를 '간식 소분 세트'로 묶어 어린이집·초등 돌봄교실에 주 1~2회 납품.

**세트 3종**
- A(간식): 과일컵 200g + 떡 2개
- B(생일): 미니케이크 대체 떡 + 과일컵
- C(행사): 30인 세트(소분·라벨 포함)

**제안 문구(원장·담임 선생님께)**
"매장에서 바로 소분해 아침에 드립니다. 알레르기 성분표와 유통기한 라벨을 붙여 보내드리고, 첫 주는 10인분으로 작게 시작하셔도 됩니다."

**가격**
A 3,500원/인, B 5,000원/인, C 30인 90,000원(배송 포함). 마진은 「소분 납품 마진 계산기」로 확인.

**첫 단계(이번 주)**
- 반경 2km 어린이집 10곳 목록(공개 정보)
- A세트 샘플 2개 + 성분표 1장
- 방문은 오전 10~11시(원장님이 계신 시간)

**주의**
어린이 식품 알레르기 표시는 필수. 우유·견과류 포함 여부를 라벨에 적고, 보관 온도 기준을 지킵니다.""",
        "cta": [{"label": "마트 업무 자료", "url": "https://wewinjps.github.io/nighthawk-command/"}],
    },
    {
        "id": "g21-noodle-goods",
        "kind": "국시집 영업",
        "title": "진주면사무소국시집 — 상표·로고를 굿즈·포장으로",
        "tags": ["국시집", "상표", "굿즈"],
        "est_min": 40,
        "body": """**현 상태** 가게 로고 시안과 상표 조회를 진행한 이력이 있습니다. 상표 출원 전에는 등록 표시(®)를 쓰지 않습니다.

**굿즈 3종(재고 0원)**
① 앞치마(로고 1도) ② 포장 스티커(지름 40mm, 100장) ③ 머그(손글씨 메뉴).

**포장 개선**
- 테이크아웃 용기 뚜껑에 스티커 1장 → 사진 찍어 올리기 쉬운 디자인.
- 봉투에 '진주 · 국수' 한 줄과 전화번호만. 지도·QR은 나중에.

**매출로 이어지는 순서**
1. 스티커 → 2. 사진 다시 찍기(메뉴 5컷) → 3. 배달앱 메뉴판 교체 → 4. 굿즈는 그다음.

**부모님께 올릴 3줄(카톡)**
"① 스티커 100장 3만원 안쪽으로 맞춰볼게요. ② 사진만 다시 찍으면 배달앱에서 보이는 게 달라집니다. ③ 굿즈는 손님이 물어볼 때만 만들면 됩니다."

**주의** 가게 이름·사진 사용은 부모님 동의 후. 상표 등록 전 유사 상표 사용 금지.""",
        "cta": [{"label": "부크크 종이책", "url": "https://bookk.co.kr/bookStore/6b0f51847c32e1dbc536acc3"}],
    },
    {
        "id": "g22-daegu-audit",
        "kind": "지역 B2B",
        "title": "대구 소상공인 디지털 점검 — 5만원 미니 서비스",
        "tags": ["대구", "B2B", "소상공인"],
        "est_min": 35,
        "body": """**상품** "가게 온라인 입구 30분 점검 + 고칠 것 5개" 50,000원. 방문 없이 사진·링크만 받고 1일 안에 문서로.

**점검 5항목**
1. 네이버 플레이스 사진·영업시간·메뉴 최신인가
2. 배달앱 메뉴판 첫 화면에 대표 메뉴가 있는가
3. 인스타그램 프로필에 '무엇을·어디서'가 한 줄로 있는가
4. 리뷰 답글이 최근 10건에 달려 있는가
5. 예약·문의 링크가 하나로 정리돼 있는가

**결과물**
A4 1장: 항목별 O/X, 고칠 것 5개(문구 그대로 복사 가능), 다음 주 할 일 1개.

**영업 문구**
"사장님 가게 온라인 입구만 30분 봐드립니다. 사진과 링크만 주시면 내일 문서로 드리고, 고칠 문구는 그대로 붙여넣으실 수 있게 써드립니다."

**첫 단계**
- 대구 서구·중구 가게 20곳 목록(공개 정보)
- 샘플 점검서 1장(내 매장으로 만들어 보여주기)

**주의**
매출·손님 수 같은 내부 정보는 요구하지 않습니다. 공개된 정보만으로 점검합니다.""",
        "cta": [{"label": "대구시 소상공인 지원", "url": "https://www.daegu.go.kr"}],
    },
    # ── 2026-12-14 대표 지시: "지금 없는 돈 되는 분야를 더 추가해라" — 신규 6종 ──
    {
        "id": "g23-b2b-automation",
        "kind": "해외 B2B 자동화",
        "title": "영문 자동화 템플릿 1종 — Gumroad 0원 등록, 19달러",
        "tags": ["해외", "B2B", "자동화", "Gumroad"],
        "est_min": 60,
        "body": """**고객** 직원 1~3명인 해외 소규모 회사 — 주문·문의·재고를 손으로 옮기는 곳.

**상품** 자동화 흐름 설명서 + 붙여넣기용 설정 1세트(영문 PDF 12쪽 + JSON 1개) 19달러. 주제는 회차마다 하나만: 주문 확인 메일 → 시트 기록 → 재고 알림.

**왜 지금** 환율이 높고, 같은 문서를 한 번 만들어 두면 계속 팔립니다. 등록·판매 수수료는 Gumroad 가 붙지만 등록비는 0원입니다.

**첫 단계(60분)**
내가 실제로 쓰는 흐름 1개를 골라 화면 캡처 6장 + 설정 JSON 을 만듭니다. 그게 상품 전부입니다.

**판매 문구(영문 1줄)**
Save 3 hours a week: the exact 4-step order-confirmation flow, with the config file.

**가격 근거** 같은 카테고리 영문 템플릿 12~29달러. 첫 10건은 14달러.

**0원** Gumroad 등록비 0 · 결제·구독 도구를 새로 사지 않고 무료 플랜만 설명합니다.

**주의** 남의 템플릿을 사서 다시 파는 형태는 금지. 캡처·문장·설정 모두 직접 만든 것만 씁니다.""",
        "cta": [{"label": "Gumroad", "url": "https://gumroad.com"}],
    },
    {
        "id": "g24-edge-extension",
        "kind": "해외 B2B 자동화",
        "title": "브라우저 도우미 — Edge Add-ons 무료 등록(수수료 0원)",
        "tags": ["확장", "무료등록", "Edge", "도구"],
        "est_min": 90,
        "body": """**상품** 매일 쓰는 웹 화면 하나를 덜어 주는 작은 확장 1개. 예: 상품 페이지에서 이름·가격·옵션을 표 1줄로 복사.

**왜 Edge 부터** Chrome 웹스토어는 등록비가 있고, Edge Add-ons 는 개발자 등록비가 없습니다(0원 원칙). 같은 패키지로 양쪽에 올릴 수 있습니다.

**첫 단계(90분)**
manifest v3 + content script 60줄. 권한은 activeTab·scripting 두 개만 요청합니다(개인정보를 읽지 않는다는 문구가 심사에 유리).

**심사 대비**
- 개인정보처리방침 1장(수집 항목: 없음)
- 스크린샷 2장(실제 화면)
- 설명에 '무엇을 하는지' 한 문단 · '수집하지 않는 것' 한 문단

**수익 경로**
확장 하단 한 줄 → 무료 웹툴 → 전자책·템플릿 구매 동선(구매전환 규칙).

**0원** 개발·등록 모두 0원. 서버 없이 브라우저 안에서만 동작하게 만듭니다.

**주의** 다른 사이트의 데이터를 몰래 모으는 형태 금지 — 화면에 보이는 값만, 사용자가 누를 때만 읽습니다.""",
        "cta": [{"label": "Edge Add-ons 개발자", "url": "https://partner.microsoft.com/dashboard/microsoftedge/public/login"}],
    },
    {
        "id": "g25-notion-sheet-bundle",
        "kind": "노션·시트 번들",
        "title": "노션 + 구글시트 2종 번들 — 소상공인 매출·재고(국·영문)",
        "tags": ["노션", "구글시트", "템플릿", "번들"],
        "est_min": 70,
        "body": """**고객** 엑셀은 있는데 매일 쓰지 않는 가게·1인 사업자.

**상품** 매출일지(시트) + 재고·발주판(시트) + 노션 대시보드 1장, 국문·영문 두 판. 9,900원(해외 9달러).

**왜 파는가** 시트 2장과 노션 1장이면 '한 번 사면 계속 쓰는' 도구가 됩니다. 전자책보다 반품·문의가 적습니다.

**첫 단계(70분)**
내 매장 숫자로 2주치를 채워 보고, 수식이 깨지는 곳만 고칩니다. 빈 칸이 남으면 상품이 아닙니다.

**상세페이지 4블록**
① 무엇이 들어 있나(화면 3장) ② 누구에게 맞나 ③ 하루 3분 사용법 ④ 받는 방법·환불 규정.

**가격 근거** 국내 노션 템플릿 5,000~15,000원. 첫 20건 6,900원.

**0원** 노션 무료 플랜·구글 계정으로 배포합니다. 유료 구독을 요구하지 않습니다.

**주의** 템플릿 안에 실제 손님 이름·전화번호가 남지 않도록 빈 판으로 만듭니다.""",
        "cta": [{"label": "크티", "url": "https://m.ktown4u.com"}],
    },
    {
        "id": "g26-ai-grant-proposal",
        "kind": "AI 지원사업",
        "title": "기업·기관 AI 도입 지원사업 — 제안서 1건 패키지",
        "tags": ["지원사업", "AI", "B2B", "제안서"],
        "est_min": 80,
        "body": """**노리는 공고 유형** 정부·지자체·공공기관의 '중소기업 AI 활용 지원', '소상공인 디지털 전환', '지역 AI 인재양성' — 참여기업·수행기관을 모집하는 공고.

**제안 구조(배점 순)**
① 한 문장 정의(무엇을 자동화하는가) ② 실제 하루(직원 1명의 15분 절감 장면) ③ 작동 3단계 ④ 0원 예산표 ⑤ 일정표 ⑥ 개인정보·보안 처리 ⑦ 유지보수·성과지표.

**첫 단계(80분)**
공고 원문에서 '신청 자격'과 '평가지표' 두 표만 뽑아 캡처. 그 표의 단어를 제안서 소제목으로 그대로 씁니다.

**차별점**
'이미 만든 자체 도구(캡틴 AI·마트팝·돈줄스캐너)로 바로 시연 가능' — 새로 개발하겠다는 말보다 강합니다.

**0원** 제안·시연 모두 기존 도구로. 서버 신규 계약 없음.

**주의** 공고의 권리 이전형 조항은 먼저 확인하고, 넘어가는 권리가 있으면 대표 승인 없이는 제출하지 않습니다.""",
        "cta": [{"label": "기업마당", "url": "https://www.bizinfo.go.kr"}],
    },
    {
        "id": "g27-highcpa-leadgen",
        "kind": "고단가 제휴·리드젠",
        "title": "고단가 제휴 — 보험·렌탈·상조 CPA 단가 확인 후 랜딩 1장",
        "tags": ["제휴", "CPA", "리드젠", "전환"],
        "est_min": 60,
        "body": """**하는 일** CPA 네트워크에서 단가가 높은 카테고리(보험·렌탈·상조·인터넷) 3곳의 실제 단가와 승인 조건을 확인하고, 그중 1곳으로 무료 랜딩 1장을 만듭니다.

**확인할 것**
- 건당 단가와 정산 주기
- 승인 기준(가입 완료·상담 신청·설치 중 무엇인지)
- 금지 표현(보장·확정·최저가)

**랜딩 1장 구성**
① 한 줄 약속 ② 비교표 3행 ③ 계산 예시 ④ 신청 버튼 ⑤ 대가성 고지.

**첫 단계(60분)**
이미 가입한 네트워크(애드픽·링크프라이스·DBDBDeep)에서 단가표만 캡처해 비교표를 만듭니다.

**0원** 가입·게시 모두 무료. 광고비를 쓰지 않고 검색·블로그 유입만 씁니다.

**주의** 보험은 '권유·중개'가 아니라 정보 제공으로만 씁니다. 수익을 약속하는 문구 0건, 대가성 고지는 글자 그대로 넣습니다.""",
        "cta": [{"label": "애드픽", "url": "https://adpick.co.kr"}],
    },
    {
        "id": "g28-en-newsletter",
        "kind": "해외 B2B 자동화",
        "title": "영문 뉴스레터 리커링 — 자동화 팁 8편 + 유료 번들",
        "tags": ["해외", "뉴스레터", "구독", "번들"],
        "est_min": 50,
        "body": """**구조** Substack 무료 뉴스레터에 '직접 해 본 자동화 1개'를 주 1회 8편 → 8편이 쌓이면 같은 내용을 PDF 번들(9달러)로 묶어 판다.

**한 편 구성(영문 600단어)**
① 문제 장면 1문단 ② 4단계 해결 ③ 설정 파일/스크린샷 1장 ④ 시간 절감 숫자 ⑤ 다음 편 예고.

**첫 단계(50분)**
1편을 끝까지 써서 발행합니다. 8편 계획만 세우고 0편인 상태를 만들지 않습니다.

**수익 경로**
무료 8편 → Gumroad 번들 9달러 → 상단 고정 CTA 1줄.

**0원** Substack·Gumroad 무료. 유료 구독 기능은 켜지 않고 번들 판매만 합니다.

**주의** 남의 뉴스레터 문장·이미지를 쓰지 않습니다. 숫자는 내가 실제로 잰 값만 씁니다.""",
        "cta": [{"label": "Substack", "url": "https://substack.com"}],
    },
]

# ─────────────────────────────────────────────────────────────────────────────
# 2. 스토어 입구·상세페이지 전환 업그레이드 (8종 중 회차마다 4건)
#    검로드·크티·마플샵·그로블·돌파구·영문 블로그의 '입구'(프로필·배너·상세·썸네일·카피)를
#    매 회차 다른 각도로 다시 진단하고, 바로 붙여넣을 수 있는 문구까지 만든다.
# ─────────────────────────────────────────────────────────────────────────────
STOREFRONT = [
    {
        "id": "s01-gumroad-header",
        "kind": "스토어 입구",
        "title": "검로드 프로필 입구 — 첫 화면 3초 카피 + 바이오 재설계",
        "tags": ["검로드", "프로필", "전환카피"],
        "est_min": 25,
        "body": """**지금 상태** 스토어 상단 h1이 'Free calculators first — then the workbook that keeps the system going.'로 가치 제안은 좋지만, 무엇을 파는지(엑셀·시트)와 가격대가 첫 화면에 없다. 바이오는 3문장으로 길어 모바일에서 잘린다.

**입구 3초 규칙** — ① 누구를 위한 것인지 ② 무엇을 받는지 ③ 얼마인지. 이 셋이 스크롤 없이 보여야 한다.

**h1 후보(택1)**
1. Spreadsheets that run your money — not another app to learn.
2. Your 2027 budget, dividends and side income in one workbook.
3. Test the calculator free. Buy the workbook for $9.

**바이오 초안(그대로 붙여넣기)**
"Money systems, not money advice. One-time Excel workbooks that also open in Google Sheets — budget, freelance income, tax reserve, debt payoff, dividends. No subscription, no account. Start with a free calculator, then buy the $9 workbook that fixes the number you were stuck on."

**적용 위치** 검로드 → Profile → Bio, 그리고 Pages의 커스텀 헤더 h1.

**모니터링** 적용 전후 7일간 스토어 방문 대비 상품 클릭률, 프로필 이탈 지점(스크롤 깊이).""",
        "cta": [
            {"label": "검로드 스토어", "url": "https://moneyarchivelab.gumroad.com"},
            {"label": "대표 상품 $9", "url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
        ],
    },
    {
        "id": "s02-gumroad-product",
        "kind": "상세페이지",
        "title": "검로드 대표 상품 상세 — 혜택 3줄·미리보기·FAQ·번들 연결 점검",
        "tags": ["검로드", "상세페이지", "FAQ"],
        "est_min": 30,
        "body": """**상세페이지 4층 구조** — ① 한 줄 약속 ② 혜택 3줄(불릿) ③ 미리보기(이미지·시트 목록) ④ FAQ·환불·번들. 이 순서가 없으면 읽는 사람은 '내 이야기인가'를 확인하다 나간다.

**혜택 3줄 초안(영문, 불릿 그대로)**
- Type a transaction once — month, year and 50/30/20 bucket fill in themselves.
- Opens in Excel, Google Sheets or Numbers. No add-ons, no macros, no subscription.
- Answers three questions only: what came in, what went out, what you kept.

**FAQ 3개(판매 페이지 하단)**
1. Do I need Excel? — No. The same file opens in Google Sheets (free) and Apple Numbers.
2. What if my income changes every month? — Set a base month, then adjust only the income cell; every total recalcs.
3. Is there a subscription? — No. One payment, lifetime file, free updates for the 2027 edition.

**번들 연결** 상세 하단에 'Bundle: this + Side Hustle Tracker for $14' 링크를 **클릭 가능한 링크**로 둔다(검로드는 본문 URL을 자동 링크하지 않으므로 Insert link로 걸어야 한다).

**미리보기** 표지 1장 + 시트 2장(Dashboard·Ledger) 스크린샷을 추가해 '산 뒤에 뭘 받는지'를 보여준다.

**모니터링** 상품 페이지 조회→구매 전환율, 번들 클릭 수, FAQ 적용 후 환불·문의 감소.""",
        "cta": [
            {"label": "대표 상품 상세", "url": "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"},
            {"label": "번들 상품", "url": "https://moneyarchivelab.gumroad.com/l/freelancer-bundle-2027"},
        ],
    },
    {
        "id": "s03-ctee-home",
        "kind": "스토어 입구",
        "title": "크티 크리에이터 홈 — 소개·배너·대표 전자책 상세 3종 정리",
        "tags": ["크티", "전자책", "상세페이지"],
        "est_min": 30,
        "body": """**지금 상태** 크티에는 전자책 13종이 올라가 있지만 첫 화면에서 '무엇부터 읽어야 하는지' 순서가 보이지 않는다. 상품이 많을수록 입구에서 순서를 정해 줘야 한다.

**크리에이터 소개 초안(3줄)**
"돈이 새는 곳을 숫자로 찾는 전자책을 씁니다. 연말정산·지원금·가계부·배당 — 각 권은 A4 23~50쪽, 오늘 바로 쓸 수 있는 체크리스트와 표로 끝납니다. 처음이라면 「2027 지원금·연말정산 실전 가이드」부터."

**입구 순서(홈 상단 고정 3종)**
1. 2027 지원금·연말정산 실전 가이드 — 가장 넓은 독자
2. 2027 가계부·저축 시스템 — 매달 쓰는 기본기
3. 번역 명저 2종 — 가격 저항이 낮은 입문 상품

**상세페이지 3요소** — 목차(장 제목 그대로) · 대상 독자(한 문장) · 기대 효과(읽고 나서 할 수 있게 되는 일 3개). 표지 아래 첫 3줄에 이 셋이 다 보이게 배치한다.

**모니터링** 크티 상품별 조회→구매율, 어떤 권이 '찜'만 하고 안 사는지, 소개 문구 적용 전후 체류 시간.""",
        "cta": [
            {"label": "크티 스토어", "url": "https://ctee.kr/place/moneyarchivelab"},
        ],
    },
    {
        "id": "s04-marpple-shop",
        "kind": "상세페이지",
        "title": "마플샵 브랜드 샵 — 샵 소개 + 4호·10호 상세/미리보기 점검",
        "tags": ["마플샵", "굿즈", "상세페이지"],
        "est_min": 25,
        "body": """**지금 상태** 마플샵에는 티셔츠·머그컵 등 굿즈 5종과 디지털 상품(전자책 10호·배경화면·스티커·가계부 엑셀)이 섞여 있다. 굿즈와 디지털이 같은 진열대에 있으면 둘 다 설득력이 떨어진다.

**샵 소개 초안**
"숫자를 정리하는 사람의 굿즈와 파일. 매일 쓰는 컵·가방에는 '돈 관리' 문장을, 매달 쓰는 파일에는 계산식을 담았습니다. 디지털 상품은 결제 후 바로 내려받고, 굿즈는 주문 후 제작됩니다."

**진열 순서 제안** — ① 디지털(바로 받는 것) ② 굿즈(기다리는 것) ③ 세트. 상품명 앞에 [디지털]/[굿즈]를 붙여 결제 전에 배송 여부를 알 수 있게 한다.

**4호·10호 상세 체크** — 표지 이미지가 상품명과 같은지, 구성(쪽수·형식)이 첫 2줄에 있는지, '이런 분께' 1줄, 배송/다운로드 안내가 맨 아래에 있는지. 없다면 그 4줄만 추가해도 문의가 줄어든다.

**모니터링** 상품별 조회→장바구니→결제 단계 이탈률, 디지털과 굿즈의 반품·문의 비율.""",
        "cta": [
            {"label": "마플샵", "url": "https://marpple.shop/kr/moneyarchivelab"},
        ],
    },
    {
        "id": "s05-groble-maker",
        "kind": "스토어 입구",
        "title": "그로블 메이커 프로필·상품 4종 카피 점검 (판매 개시 대비)",
        "tags": ["그로블", "프로필", "상세페이지"],
        "est_min": 25,
        "body": """**지금 상태** 그로블에 전자책 4종이 '판매예정'으로 올라가 있고 판매자 인증(정산 계좌·주민번호·통장 사본)만 남았다. 인증이 끝나는 순간이 첫 노출이므로 그 전에 입구를 완성해 둔다.

**메이커 소개 초안**
"정부지원금·연말정산·전세 사기·배당 — 생활에서 실제로 돈이 걸린 주제만 골라 A4 20쪽 안팎의 실전 가이드로 만듭니다. 목차와 체크리스트가 먼저 보이게 구성했고, 사고팔라는 조언이 아니라 공부용 자료입니다."

**상품 상세 공통 4줄**
1. 이 책으로 알게 되는 것 3개(불릿)
2. 목차 5줄
3. 대상 독자 1문장 + 해당 없으면 사지 말라는 문장 1개
4. 형식·분량·환불 안내

**투자 2종 주의** '교육용, 매매 판단의 근거가 아님' 문장을 첫 화면과 하단에 두 번 넣는다.

**모니터링** 인증 완료 직후 7일간 상품별 조회수·구매 전환, 첫 구매까지 걸린 시간, 어떤 상품이 조회만 많은지.""",
        "cta": [
            {"label": "그로블 상품 1호", "url": "https://www.groble.im/products/kWwmFx"},
        ],
    },
    {
        "id": "s06-dolpagu-offer",
        "kind": "상세페이지",
        "title": "돌파구 판매자 페이지 — 첫 주문을 부르는 제안 문구·패키지 구성",
        "tags": ["돌파구", "외주", "제안서"],
        "est_min": 25,
        "body": """**지금 상태** 돌파구 자막 번역 1건은 활성, 고단가 4종(사업계획서 150,000·엑셀 자동화 100,000·숏폼 70,000·AI 자동화 190,000)은 검토중이고 주문은 0건이다. 조회가 있어도 주문이 없다면 '무엇을 받는지'가 흐릿한 것이다.

**상품 첫 3줄 템플릿**
① 결과물: "A4 8~12쪽 사업계획서 초안 + 발표용 요약 1장"
② 소요: "자료 주시면 영업일 3일"
③ 수정: "1회 무료 수정 포함"

**패키지 구성 제안** — 단품 하나만 사게 하지 말고 '자막 번역 + 숏폼 제작'처럼 이어지는 2단 구성으로 묶는다. 가격은 낮은 쪽(25,000원)이 입구, 높은 쪽이 본체.

**응대 템플릿(첫 답장 3줄)**
"안녕하세요. 자료 확인했습니다. ① 결과물 형태 ② 납기 ③ 금액 — 이 셋을 먼저 확정해 드리고 시작하겠습니다. 초안은 납기 전날 미리 보여드립니다."

**모니터링** 상품 조회→문의 전환, 문의→주문 전환, 첫 응답까지 걸린 시간(빠를수록 주문률이 올라간다).""",
        "cta": [
            {"label": "돌파구", "url": "https://dolpagu.com"},
        ],
    },
    {
        "id": "s07-blog-pin-funnel",
        "kind": "유입 동선",
        "title": "영문 Blogger·핀터레스트 → 스토어로 이어지는 입구 동선 점검",
        "tags": ["블로그", "핀터레스트", "유입"],
        "est_min": 20,
        "body": """**지금 상태** 영문 블로그 18편 + 무료 웹툴 10종, 핀 14개가 각각 따로 돌고 있다. 글마다 '다음 행동'이 하나로 정해져 있지 않으면 읽고 나서 나간다.

**글 하단 3단 동선**
1. 무료 계산기(가장 가벼운 클릭) → 2. 같은 주제의 $9 워크북 → 3. 번들($14).

**핀 설명 첫 문장 공식** — "Save this if you …" + 구체적 상황. 예: "Save this if your paycheck disappears before the 20th."

**사이드바·상단 고정** 가장 실적이 좋은 상품 1개만 고정한다. 세 개를 걸면 아무것도 눌리지 않는다.

**금칙어 주의** 이익을 약속하는 말, 시점을 지정하는 말(언제 사고팔라)은 쓰지 않는다. 대신 'how to check'·'what to compare'처럼 확인 방법을 말한다.

**모니터링** 글별 아웃바운드 클릭 수, 핀 저장→클릭 비율, 계산기→상품 클릭 전환.""",
        "cta": [
            {"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"},
            {"label": "무료 계산기 10종", "url": "https://wewinjps.github.io/moneytools/"},
        ],
    },
    {
        "id": "s08-store-audit",
        "kind": "전환 점검표",
        "title": "전 채널 공통 — 입구 전환 5문항 자체 점검 + 가격 사다리 정합성",
        "tags": ["점검표", "가격", "전환율"],
        "est_min": 20,
        "body": """**5문항 점검(스토어마다 O/X)**
1. 스크롤 없이 '무엇을·얼마에'가 보이는가
2. 첫 이미지가 상품 그 자체인가(로고·풍경 아님)
3. 상세 첫 3줄에 혜택·형식·대상이 있는가
4. 다음 상품(번들·상위)으로 가는 링크가 1개 이상 있는가
5. 환불·전달 방식이 결제 버튼 근처에 있는가

**가격 사다리 정합성** 검로드 $9 → $12 → $14 번들 → $17 → $19 → $29. 채널이 달라도 '가장 싼 입구'는 하나로 통일한다(현재 $9). 크티·그로블은 9,900원으로 같은 심리 가격대를 유지한다.

**이번 주 실행 1개** 5문항 중 X가 가장 많은 스토어를 골라 그 하나만 고친다. 다섯 개를 동시에 고치면 무엇이 효과였는지 모른다.

**모니터링** 스토어별 방문→상품 클릭→결제 3단 숫자를 주 1회 같은 요일에 적는다. 숫자가 없으면 개선도 없다.""",
        "cta": [
            {"label": "검로드", "url": "https://moneyarchivelab.gumroad.com"},
            {"label": "크티", "url": "https://ctee.kr/place/moneyarchivelab"},
        ],
    },
    {
        "id": "s09-gumroad-cover",
        "kind": "커버·썸네일",
        "title": "검로드 커버 5종 — 글자 3단 규칙과 썸네일 크기 맞추기",
        "tags": ["검로드", "커버", "썸네일"],
        "est_min": 30,
        "body": """**문제** 검로드 목록에서 커버 글자가 작으면 제목이 두 번 보입니다(이미지 글자 + 상품명). 상품명이 이미 있으니 커버에는 '결과'만 남깁니다.

**커버 글자 3단 규칙**
1. 큰 글씨 1줄(6~10자): 결과 — "2027 가계부"
2. 중간 1줄(10~16자): 형식 — "Excel · Numbers · Sheets"
3. 작은 1줄: 약속 — "Set income once"

**5종 커버 배치**
| 상품 | 큰 글씨 | 배경 |
|---|---|---|
| Budget Tracker | 2027 Budget | 연회색 표 격자 |
| Side Hustle | Income Log | 짙은 남색 + 흰 글자 |
| Bundle | 2-in-1 | 두 색 반반 |
| Notion OS | Budget OS | 종이 질감 |
| Dividend OS | Dividends | 차분한 초록 |

**제작 규칙**
1280×720(검로드 권장 비율)로 만들고, 목록에서 1/4 크기로 줄여도 큰 글씨가 읽히는지 확인. 폰트는 상업 이용 가능 무료 폰트 2종 이내.

**측정**
커버 교체 전후 7일의 상품 클릭 수를 비교합니다. 한 번에 5개를 다 바꾸면 무엇이 효과였는지 알 수 없으니 2개씩 나눠 바꿉니다.""",
        "cta": [{"label": "검로드", "url": "https://moneyarchivelab.gumroad.com"}],
    },
    {
        "id": "s10-ctee-detail",
        "kind": "상세페이지",
        "title": "크티 상세 첫 3줄 — 목차 미리보기와 가격 표기 정리",
        "tags": ["크티", "상세", "전자책"],
        "est_min": 30,
        "body": """**크티에서 이탈나는 지점** 목록에서 누르면 상세가 열리는데, 첫 화면이 표지와 긴 소개문이라 '내가 뭘 받는지'가 늦게 보입니다.

**상세 첫 3줄(그대로 붙여넣기)**
① 무엇: 40쪽 PDF 전자책 1권(휴대폰·PC 열람)
② 누구: 12월 연말정산을 혼자 준비하는 직장인
③ 얻는 것: 준비 순서 7가지 + 서류 체크표 1장

**목차 미리보기**
2~3쪽짜리 미리보기 이미지를 3번째 이미지에 넣습니다. 목차가 보이면 '얇은 책'이라는 불안이 줄어듭니다.

**가격 표기**
9,900원 · 추가 결제 없음 · 평생 열람. 구독처럼 보이는 단어(월, 멤버십)는 쓰지 않습니다.

**환불·문의**
결제 버튼 아래에 "파일 오류 시 1:1 문의로 다시 보내드립니다" 한 줄. 환불 규정은 크티 정책을 그대로 따릅니다.

**점검**
13종 상세를 같은 3줄 구조로 통일합니다. 종류마다 다르면 비교가 안 됩니다.""",
        "cta": [{"label": "크티", "url": "https://ctee.kr/place/moneyarchivelab"}],
    },
    {
        "id": "s11-marpple-listing",
        "kind": "상품 리스팅",
        "title": "마플샵 상품명·태그·이미지 8장 순서 — 굿즈 검색에 걸리게",
        "tags": ["마플샵", "리스팅", "굿즈"],
        "est_min": 30,
        "body": """**상품명 공식**
[캐릭터/브랜드] + [상품] + [특징] — 예: "콩몽이 머그 350ml · 손글씨 한 줄"
검색어를 상품명 앞쪽에 둡니다(사람은 앞 3단어만 읽습니다).

**태그 10개**
캐릭터명, 굿즈, 머그, 스티커, 다이어리, 선물, 귀여운, 학생, 직장인, 2027

**이미지 8장 순서**
1 상품 전체 컷 2 사용 장면 3 디테일(인쇄면) 4 사이즈 표 5 다른 색·상품 6 포장 모습 7 캐릭터 소개 8 배송·교환 안내

**첫 이미지 규칙**
흰 배경 + 상품이 화면의 70%. 글자는 넣지 않습니다(마플샵은 상품명이 바로 아래 보입니다).

**묶음 판매**
스티커+머그를 '선물 세트'로 묶으면 객단가가 올라갑니다. 세트는 이미지 5번에 배치.

**주의**
캐릭터 도안은 전부 자체 제작분만. 유행 캐릭터와 닮은 도안은 등록 후 내려갈 수 있습니다.""",
        "cta": [{"label": "마플샵", "url": "https://marpple.shop/kr/moneyarchivelab"}],
    },
    {
        "id": "s12-groble-ladder",
        "kind": "가격 사다리",
        "title": "그로블 4종 — 9,900원 사다리와 번들·쿠폰 동선",
        "tags": ["그로블", "가격", "번들"],
        "est_min": 25,
        "body": """**현재** 그로블에 9,900원 전자책 4종. 단품만 있고 묶음·상위 상품이 없어 객단가가 9,900원에서 멈춥니다.

**사다리 제안**
- 입구: 단품 9,900원 (그대로)
- 본체: 2종 번들 14,900원 (단품 2개보다 4,900원 저렴)
- 상위: 4종 전체 24,900원 (단품 4개 39,600원 대비)
- 부가: 표·체크리스트만 3,900원 (미끼 상품)

**번들 문구**
"따로 사면 19,800원, 같이 사면 14,900원. 같은 순서로 이어집니다."

**쿠폰 동선**
첫 구매자에게만 다음 상품 10% 쿠폰을 결제 완료 메일에 넣습니다. 공개 쿠폰은 가격 신뢰를 깎으므로 쓰지 않습니다.

**정합성**
검로드 $9(≈13,000원)와 크티 9,900원의 차이를 설명하는 문구를 넣습니다(통화·플랫폼 차이). 같은 상품이 채널마다 다른 가격이면 환불 요구가 생깁니다.""",
        "cta": [{"label": "그로블 전자책", "url": "https://www.groble.im/products/kWwmFx"}],
    },
    {
        "id": "s13-dolpagu-profile",
        "kind": "판매자 프로필",
        "title": "돌파구 프로필 — 첫 주문을 부르는 3문장과 응답 시간",
        "tags": ["돌파구", "프로필", "외주"],
        "est_min": 25,
        "body": """**프로필 3문장**
① 무엇을: "자막·번역, 사업계획서 초안, 숏폼 편집"
② 어떻게: "자료 주시면 영업일 3일, 초안 먼저 보여드리고 수정 1회"
③ 누구: "1인 사업자·소상공인·유튜버"

**응답 시간이 전환율을 바꿉니다**
돌파구는 문의 후 첫 답이 빠른 판매자가 이깁니다. 영업시간 내 1시간 안에 답하는 것을 원칙으로 하고, 프로필에 "평일 10~18시, 1시간 내 답변"을 적습니다.

**후기 요청 문구**
"납품 후 3일 안에 한 줄 후기 부탁드립니다. 다음 분이 고르는 데 가장 도움이 됩니다."

**상품 정리**
자막 번역(25,000원)을 입구로 고정하고, 고단가 4종은 '자막 번역 구매자에게만' 안내.

**점검**
프로필 사진·이름·한 줄 소개가 모바일 첫 화면에서 다 보이는지 확인. 긴 자기소개는 읽히지 않습니다.""",
        "cta": [{"label": "돌파구", "url": "https://dolpagu.com"}],
    },
    {
        "id": "s14-bookk-entry",
        "kind": "종이책 입구",
        "title": "부크크·플레이북스 입구 — 종이책에서 전자책으로 잇기",
        "tags": ["부크크", "플레이북스", "동선"],
        "est_min": 25,
        "body": """**현재** 부크크 1호는 진열됐지만, 종이책을 본 사람이 전자책·다른 권으로 이어지는 동선이 없습니다.

**책 뒤쪽 1페이지(가장 중요한 광고면)**
- "이 책의 표와 체크리스트만 따로 필요하시면 QR 1개"
- "다른 권 3종: 지원금·전세·청약"
- 가격을 쓰지 않습니다(종이책 안 가격은 금방 낡습니다).

**플레이북스 입구**
- 표지·책 소개 첫 3줄을 부크크와 동일하게(같은 책으로 보이게).
- '종이책 / 전자책' 선택 버튼을 소개문 맨 위에.
- 배송·제본 안내는 접어 두고, 첫 화면에는 내용만.

**QR 만들기**
무료 QR 생성으로 전자책 모음 페이지 1개를 연결. QR은 흑백·여백 4칸 이상(인쇄에서 잘 읽히게).

**측정**
QR 링크에 채널 표시를 붙여 종이책→전자책 유입을 셉니다. 3개월 뒤 0건이면 QR을 메일 안내로 바꿉니다.""",
        "cta": [
            {"label": "부크크 1호", "url": "https://bookk.co.kr/bookStore/6b0f51847c32e1dbc536acc3"},
            {"label": "크티 전자책", "url": "https://ctee.kr/place/moneyarchivelab"},
        ],
    },
]

# ─────────────────────────────────────────────────────────────────────────────
# 4. 마트 POP 신규 틀·테마 — 매 회차 3종(텍스트 전용 · 사진형 · 계절/특정데이/이미지 테마)
#    매대 POP는 매번 새로 만들어야 손님이 안 지루하다. 그래서 배경×테두리×배지×레이아웃×
#    업종×시즌을 회차마다 다른 조합으로 뽑고, 같은 조합이 다시 나오면 한 칸씩 밀어 피한다.
#    생산분은 data/pop-templates-queue.json 에 쌓여 '틀 창고'가 된다(최근 400종 유지).
# ─────────────────────────────────────────────────────────────────────────────
POP_PER_RUN = 3
POP_QUEUE_KEEP = 400
POP_TYPE_LABEL = {
    "텍스트 전용": "텍스트 전용",
    "사진형": "사진형",
    "계절·특정데이": "계절·특정데이",
    "이미지 테마": "이미지 테마",
}

POP_PALETTES = [
    {"name": "새벽 청록", "bg": "#F3FBF8", "accent": "#0E7C66", "sub": "#F2B544",
     "text": "#12302A", "note": "채소·과일. 초록 글자가 멀리서 먼저 읽힙니다."},
    {"name": "숯검정 판", "bg": "#1D1F21", "accent": "#FFFFFF", "sub": "#FFC845",
     "text": "#F4F4F4", "note": "정육·수산. 사진을 붙여도 글자가 죽지 않습니다."},
    {"name": "버터 크림", "bg": "#FFF8E7", "accent": "#8A4B12", "sub": "#D9822B",
     "text": "#3B2A17", "note": "베이커리·델리. 아침 매대에 어울리는 따뜻한 톤입니다."},
    {"name": "토마토 레드", "bg": "#FFF4F1", "accent": "#C0362C", "sub": "#1F4E3D",
     "text": "#3A1410", "note": "과일·특가. 빨강은 가격 숫자에만 씁니다(전체를 칠하면 안 읽힙니다)."},
    {"name": "바다 파랑", "bg": "#F2F7FC", "accent": "#155A94", "sub": "#E8A33D",
     "text": "#10293F", "note": "수산·냉동. 흰 바탕에 파랑 한 색이면 충분합니다."},
    {"name": "올리브 그린", "bg": "#F6F8EE", "accent": "#4F6B2A", "sub": "#C9762E",
     "text": "#26310F", "note": "쌀·잡곡·건강식품. 차분한 톤으로 오래 붙여 둘 수 있습니다."},
    {"name": "먹색 금장", "bg": "#22252A", "accent": "#E8C46A", "sub": "#9AA3AE",
     "text": "#F6F3EC", "note": "선물세트·명절. 금색은 테두리와 배지에만 씁니다."},
    {"name": "라벤더", "bg": "#F7F4FC", "accent": "#5B4B9A", "sub": "#D98C5F",
     "text": "#2A2440", "note": "꽃·생활용품. 부드러운 인상이 필요할 때."},
    {"name": "크림 커피", "bg": "#FBF6EF", "accent": "#4A3322", "sub": "#B07C3B",
     "text": "#2B1E14", "note": "카페·디저트. 커피 색 계열로 통일합니다."},
    {"name": "민트 네이비", "bg": "#EFFAF7", "accent": "#123C5A", "sub": "#39A88A",
     "text": "#0F2C33", "note": "유제품·냉장. 시원한 인상이 먼저 옵니다."},
    {"name": "체리 핑크", "bg": "#FFF5F7", "accent": "#C2185B", "sub": "#3E7D3A",
     "text": "#3B0E1E", "note": "간식·선물. 아이 손님이 많은 시간대에."},
    {"name": "버건디", "bg": "#FAF3F3", "accent": "#7B1F2B", "sub": "#C9A227",
     "text": "#2E0E13", "note": "주류·정육. 가격은 크게, 색은 절제해서."},
]

# 원색 세련 팔레트 — 선명한 원색 1색 + 흰 여백(2026-12-12 지시)
POP_CLEAN_PALETTES = [
    {"name": "코발트 원색", "bg": "#FFFFFF", "accent": "#1741D1", "sub": "#0B2A8A",
     "text": "#14161C", "note": "흰 바탕 + 코발트 한 색. 굵은 제목과 큰 가격만으로 채웁니다."},
    {"name": "무지 먹색", "bg": "#FFFFFF", "accent": "#111111", "sub": "#555555",
     "text": "#111111", "note": "배경색 0% · 검정 1도. 색지·잉크 절약, 가장 안 틀리는 기본."},
    {"name": "비비드 레드", "bg": "#FFFFFF", "accent": "#E01B2E", "sub": "#F4B400",
     "text": "#14161C", "note": "빨강은 가격에만 크게. 나머지는 흰 여백으로 둡니다."},
    {"name": "에메랄드 원색", "bg": "#FFFFFF", "accent": "#00875A", "sub": "#0B5D3B",
     "text": "#12221C", "note": "신선·채소. 초록 한 색 + 흰 여백이면 촌스럽지 않습니다."},
]

# 깔끔한 틀 — 무지·미니멀·원색 면 (군더더기 0)
POP_CLEAN_LAYOUTS = [
    {"name": "무지 한 색", "spec": "배경 없이 흰 종이 · 마트명·품목명·판매가·행사명만 검정 1도, 장식 0"},
    {"name": "미니멀 와이드", "spec": "얇은 선 1개 · 큰 글씨 · 여백 60% 이상(사진 없음)"},
    {"name": "원색 면", "spec": "위 55%만 원색 1색으로 채우고 아래는 흰 여백 · 가격은 원색"},
    {"name": "흰 여백 카드", "spec": "가운데 정렬 · 테두리 없는 흰 바탕 · 품목명·판매가 두 줄만"},
]

POP_BACKS = [
    {"name": "단색 평면", "how": "한 색으로 꽉 채웁니다. 잉크 1도 인쇄로도 색이 살아 있습니다."},
    {"name": "위→아래 페이드", "how": "위 60%는 옅은 톤, 아래는 흰색으로 빠집니다. 글자는 흰 쪽에 둡니다."},
    {"name": "가로 띠 2개", "how": "강조색 10% 톤 띠를 위·아래에 깔고, 띠 사이에 문구를 넣습니다."},
    {"name": "오른쪽 아래 큰 원", "how": "강조색 12% 톤 원 하나만 장식으로. 글자는 왼쪽에 모읍니다."},
    {"name": "5mm 격자", "how": "강조색 15% 톤의 가는 격자. 계산대 미니 크기에서 특히 잘 보입니다."},
    {"name": "오른쪽 위 사선 컷", "how": "모서리를 45도로 잘라 낸 느낌(강조색 10% 톤). 배지 자리와 겹치지 않게."},
    {"name": "종이색 그대로", "how": "배경 인쇄 없이 미색지에 검정 1도로만. 가장 싸고 가장 안 틀립니다."},
    {"name": "전체 무지", "how": "배경색 0% · 장식 0%. 흰 종이에 마트명·품목명·판매가·행사명만 단색으로 큼직하게."},
]

POP_BORDERS = [
    {"name": "여백만", "spec": "테두리 없이 사방 18mm 여백으로 구분"},
    {"name": "2mm 실선", "spec": "사방 2mm 실선, 직각 모서리, 안쪽 여백 12mm"},
    {"name": "이중선", "spec": "바깥 3mm 실선 + 안쪽 1mm 선(간격 5mm)"},
    {"name": "굵은 띠 테두리", "spec": "사방 8mm 강조색 띠(글자는 띠 안쪽 12mm부터)"},
    {"name": "상단 띠", "spec": "위쪽에만 14mm 강조색 띠, 나머지는 여백"},
    {"name": "하단 띠", "spec": "아래 18mm 강조색 띠 — 가격·조건을 띠 안에 넣습니다"},
    {"name": "좌측 세로 띠", "spec": "왼쪽 12mm 세로 띠, 띠 안에 품목명을 세로쓰기"},
    {"name": "모서리 둥글림", "spec": "모서리 반경 8mm + 1.5mm 실선"},
    {"name": "사선 스트라이프", "spec": "15도 사선 8mm 폭(강조색 15% 톤), 테두리 선 없음"},
    {"name": "이중 사각 프레임", "spec": "바깥 4mm · 안 1mm 사각 프레임(간격 6mm), 모서리 직각"},
]

POP_BADGES = [
    {"name": "오른쪽 위 삼각 리본", "spec": "모서리에서 60mm 삼각 리본, 문구 3자 이내"},
    {"name": "왼쪽 위 원형 스탬프", "spec": "지름 45mm 원, 테두리 2mm, 문구 4자 이내"},
    {"name": "상단 중앙 직사각 배지", "spec": "가로 90mm · 세로 24mm, 모서리 4mm"},
    {"name": "오른쪽 아래 꼬리표", "spec": "가격 옆에 붙는 작은 꼬리표(가로 60mm), 문구 5자 이내"},
    {"name": "제목 앞 네모", "spec": "제목 왼쪽 14mm 사각 1개 + 짧은 글자(NEW 등)"},
    {"name": "가격 옆 원", "spec": "가격 오른쪽 지름 40mm 원, '1+1' 같은 짧은 표기"},
    {"name": "하단 띠 오른쪽", "spec": "하단 띠 오른쪽 끝에 40mm 사각(카드할인 등)"},
    {"name": "깃발형", "spec": "상단 왼쪽에서 30mm 내려오는 깃발, 폭 50mm"},
    {"name": "테두리 걸친 라벨", "spec": "상단 테두리에 걸치는 라벨(가로 80mm), 위로 12mm 튀어나오게"},
    {"name": "배지 없음", "spec": "배지를 쓰지 않고 문구 굵기로만 강조(가장 깔끔)"},
]

POP_INDUSTRIES = [
    {"name": "청과·과일", "headline": "사과 5개", "price": "3,900", "unit": "5개 기준", "sub": "국내산 · 아삭한 식감", "caution": "산지·등급 표기 확인"},
    {"name": "정육·축산", "headline": "삼겹살 100g", "price": "1,280", "unit": "100g당", "sub": "국내산 냉장 · 당일 손질", "caution": "원산지·등급 표기"},
    {"name": "수산·건어물", "headline": "고등어 2마리", "price": "4,500", "unit": "2마리", "sub": "국산 · 손질 완료", "caution": "해동·보관 안내"},
    {"name": "베이커리", "headline": "식빵 한 줄", "price": "2,800", "unit": "1개", "sub": "오늘 구운 것", "caution": "제조 시간 표기"},
    {"name": "델리·반찬", "headline": "반찬 3팩", "price": "5,000", "unit": "1팩", "sub": "매일 조리 · 소분 포장", "caution": "알레르기 유발 재료"},
    {"name": "유제품·냉장", "headline": "우유 1L", "price": "1,980", "unit": "1개", "sub": "냉장 보관 · 신선", "caution": "유통기한 표기"},
    {"name": "주류·음료", "headline": "소주 1병", "price": "1,850", "unit": "1병 / 1캔", "sub": "시원하게 진열", "caution": "19세 미만 판매 금지 문구"},
    {"name": "과자·간식", "headline": "과자 1봉", "price": "1,500", "unit": "1봉", "sub": "낱개로도 판매", "caution": "중량 표기"},
    {"name": "쌀·잡곡", "headline": "쌀 10kg", "price": "32,900", "unit": "10kg", "sub": "국산 · 당해 수확", "caution": "도정일 표기"},
    {"name": "생활용품", "headline": "주방세제", "price": "2,900", "unit": "1개", "sub": "매일 쓰는 기본", "caution": "용량·사용 기한"},
    {"name": "반려동물", "headline": "사료 1봉", "price": "9,900", "unit": "1봉", "sub": "급여량 확인", "caution": "급여량 안내"},
    {"name": "화훼·꽃", "headline": "꽃 한 단", "price": "5,000", "unit": "1단", "sub": "오늘 입고 · 물올림 완료", "caution": "보관 방법 안내"},
    {"name": "문구·학용품", "headline": "연필 3자루", "price": "1,000", "unit": "1개", "sub": "학년별로 골라 담기", "caution": "학년·과목 표기"},
    {"name": "카페·디저트", "headline": "아메리카노", "price": "1,500", "unit": "1잔", "sub": "ICE · HOT 선택", "caution": "사이즈·가격 구분"},
    {"name": "약국·건강", "headline": "비타민 한 통", "price": "8,900", "unit": "1개", "sub": "매장 상담 가능", "caution": "효능 표현은 법적 제한 — 표시 기준 확인"},
    {"name": "세탁·수선", "headline": "와이셔츠", "price": "2,500", "unit": "1벌", "sub": "맡김 당일 접수", "caution": "찾는 날짜 표기"},
]

POP_FONTS = [
    {"name": "Pretendard Black", "spec": "제목 180pt · 본문 34pt · 단위 40pt"},
    {"name": "Noto Sans KR Black", "spec": "제목 160pt · 본문 32pt · 단위 38pt"},
    {"name": "나눔스퀘어 ExtraBold", "spec": "제목 170pt · 본문 32pt · 단위 36pt"},
    {"name": "Noto Serif KR Black", "spec": "제목만 명조 150pt · 본문은 고딕 32pt"},
    {"name": "검은고딕", "spec": "제목 190pt(가장 굵게) · 본문 30pt"},
    {"name": "IBM Plex Sans KR Bold", "spec": "제목 160pt · 본문 32pt · 숫자는 표(table) 숫자로"},
    {"name": "나눔손글씨 붓", "spec": "손글씨형 전용 — 제목만 150pt, 본문은 고딕 34pt"},
]

POP_SIZES = [
    {"name": "A3 세로", "spec": "297×420mm — 매장 입구·기둥"},
    {"name": "A4 세로", "spec": "210×297mm — 매대 기본"},
    {"name": "A5 세로", "spec": "148×210mm — 좁은 매대·진열 칸"},
    {"name": "계산대 미니", "spec": "100×150mm — 계산대·봉투 옆"},
    {"name": "매대 띠", "spec": "600×150mm 가로 — 선반 앞면 띠"},
    {"name": "X배너", "spec": "600×1600mm — 출입구(문구는 위 1/3에만)"},
]

# 가격 대문짝 레이아웃 — 마트명·품목명·판매가가 가장 크게 나오는 실전형(2026-12-12 지시)
POP_PRICE_LAYOUTS = [
    {"name": "대문짝 가격", "spec": "마트명 12% · 품목명 30% · 판매가 40% — 판매가가 화면 폭을 거의 다 쓰고, 할인 배지는 품목명 위 오른쪽"},
    {"name": "마트명 3단", "spec": "상단 마트명 띠 20% · 중앙 품목명 · 하단 가격 밴드(판매가 가장 크게)"},
    {"name": "품목명 원톱", "spec": "품목명을 위 1/3에 초대형 · 가운데 정상가 취소선 · 아래 판매가 초대형"},
    {"name": "가격 밴드형", "spec": "품목명 두 줄까지 · 아래 강조색 밴드 안에 판매가+할인율 원을 나란히(겹치지 않게)"},
    {"name": "무지 가격", "spec": "배경 0% 흰 종이 · 마트명(위) · 품목명(중간, 가장 큼) · 판매가(아래, 초대형) · 행사명은 적었을 때만"},
    {"name": "미니멀 가격", "spec": "얇은 선 1개 · 여백 55% · 품목명과 판매가만 두 덩어리로"},
]

POP_TEXT_LAYOUTS = [
    {"name": "가격 원톱", "spec": "상단 20% 제목 · 중앙 55% 가격 숫자 · 하단 25% 조건·기간"},
    {"name": "3단 세로", "spec": "제목 / 혜택 / 기간 3단, 단 사이에 1mm 가는 선"},
    {"name": "좌측 정렬 카드", "spec": "왼쪽 60%에 글자, 오른쪽 40%는 비움(도형 1개까지)"},
    {"name": "헤드라인 신문형", "spec": "위쪽 1/3은 비우고, 아래에 굵은 한 줄 + 작은 정보 3줄"},
    {"name": "손글씨 메모", "spec": "메모지를 3도 기울여 붙인 느낌, 위 모서리에 테이프 1개"},
    {"name": "표형 4행", "spec": "품목·중량·가격 4행 표, 표 머리만 강조색 바탕"},
    {"name": "큰 숫자 원", "spec": "숫자를 지름 120mm 원 안에, 아래에 설명 2줄"},
    {"name": "세로 배너", "spec": "위에서 아래로 읽는 3:10 세로 구성 — X배너·기둥용"},
]

POP_PHOTO_LAYOUTS = [
    {"name": "사진 60 : 글자 40", "spec": "위 60% 사진, 아래 40% 글자(가격 가장 크게)"},
    {"name": "글자 40 : 사진 60", "spec": "위 40% 글자, 아래 60% 사진 — 계산대 미니에 적합"},
    {"name": "좌우 5:5 분할", "spec": "왼쪽 사진 / 오른쪽 글자, 경계에 1mm 선"},
    {"name": "사진 위 하단 띠", "spec": "사진 전체 + 아래 22% 반투명 띠(밝은 사진이면 흰 85%)"},
    {"name": "중앙 반투명 박스", "spec": "사진 전체 + 가운데 폭 70% 반투명 박스(글자 3줄까지)"},
    {"name": "4컷 격자", "spec": "사진 4컷 격자 + 아래 캡션 1줄(품목 4개 이상일 때)"},
    {"name": "원형 마스크", "spec": "사진을 지름 130mm 원으로 자르고 오른쪽에 글자"},
    {"name": "폴라로이드", "spec": "흰 테두리 12mm · 아래 여백 30mm(그 자리에 손글씨 한 줄)"},
]

POP_PHOTO_SCENES = [
    {"scene": "아침 햇빛이 드는 진열대", "how": "창가 자연광, 가로 3:2, 피사체를 왼쪽 1/3에"},
    {"scene": "매대의 과일을 집는 손", "how": "얼굴 없이 팔꿈치까지, 손끝에 초점"},
    {"scene": "김이 오르는 조리대", "how": "역광으로 김을 살리고, 배경은 어둡게"},
    {"scene": "계산대 위 영수증과 카드 단말기", "how": "상표·전화번호가 보이면 촬영 후 잘라냄"},
    {"scene": "소분 용기와 주방 저울", "how": "위에서 수직으로, 흰 바탕"},
    {"scene": "비 오는 창가의 김 서린 유리", "how": "유리에 맺힌 물방울에 초점, 안쪽은 흐리게"},
    {"scene": "장바구니에 담기는 순간", "how": "손만 나오게, 바구니 안쪽은 살짝 보이게"},
    {"scene": "포장 봉투에 테이프 붙이는 손", "how": "옆에서 45도, 봉투 질감이 보이게"},
    {"scene": "밤 조명 아래 과일 단면", "how": "따뜻한 조명 1개, 그림자는 오른쪽으로"},
    {"scene": "가족 식탁 위 한 접시", "how": "사람은 넣지 않고, 수저·물컵만 살짝"},
    {"scene": "꽃다발을 감싸는 손", "how": "포장지 색과 꽃 색을 2색 이내로"},
    {"scene": "냉장고 문을 여는 손", "how": "문 안쪽 빛만, 유통기한 라벨은 잘라냄"},
]

POP_THEMES = [
    {"label": "새해·신정", "fit": ["청과·과일", "정육·축산", "델리·반찬"], "months": (1,), "kind": "계절", "photo": False,
     "motif": "겨울 아침 해, 붉은 인장", "copies": ["새해 복 많이 받으세요", "1월, 첫 장을 열었습니다", "올해도 같은 자리에서"],
     "note": "1/1~1/7에만 붙이고, 지나면 바로 내립니다."},
    {"label": "설 연휴", "fit": ["정육·축산", "청과·과일", "수산·건어물", "델리·반찬"], "months": (1, 2), "kind": "명절", "photo": True,
     "motif": "보자기, 차례상, 금색 테두리", "copies": ["설 선물, 미리 준비하세요", "명절 전 주문 마감 안내", "가족과 나눌 한 상"],
     "note": "설 2주 전부터 붙이고, 연휴 시작 전날 내립니다(음력 날짜는 해마다 확인)."},
    {"label": "졸업·입학", "fit": ["화훼·꽃", "문구·학용품", "베이커리"], "months": (2, 3), "kind": "계절", "photo": True,
     "motif": "꽃다발, 연한 꽃잎, 교복 색", "copies": ["졸업, 축하합니다", "입학 준비 한 번에", "새 학년 첫 장바구니"],
     "note": "2월 넷째 주~3월 첫째 주. 꽃은 입고 당일 촬영합니다."},
    {"label": "밸런타인", "fit": ["과자·간식", "카페·디저트", "화훼·꽃"], "months": (2,), "kind": "특정데이", "photo": True,
     "motif": "초콜릿 리본, 하트 1개", "copies": ["2/14, 마음을 고르는 날", "초콜릿 한 상자", "작은 선물, 큰 마음"],
     "note": "2/1~2/14. 하트는 1개만 — 여러 개면 싸구려로 보입니다."},
    {"label": "삼겹살데이", "fit": ["정육·축산", "델리·반찬"], "months": (3,), "kind": "특정데이", "photo": True,
     "motif": "불판, 숫자 3 세 개", "copies": ["3/3 삼겹살데이", "오늘은 삼겹살", "3겹을 3월 3일에"],
     "note": "3/1~3/3. 불판 사진은 연기·기름이 과하지 않게."},
    {"label": "신학기", "fit": ["문구·학용품", "과자·간식", "유제품·냉장"], "months": (3,), "kind": "계절", "photo": False,
     "motif": "연필, 줄공책, 파란 체크", "copies": ["신학기 준비 한 번에", "학년별로 골라 담기", "3월, 책가방 안에"],
     "note": "3월 첫 2주. 학년 표기를 꼭 넣습니다."},
    {"label": "벚꽃·나들이", "fit": ["청과·과일", "델리·반찬", "과자·간식"], "months": (4,), "kind": "계절", "photo": True,
     "motif": "연분홍 꽃잎, 도시락", "copies": ["벚꽃 아래 도시락", "나들이 간식 준비", "4월은 밖에서"],
     "note": "4월. 개화 시기는 해마다 달라 매장 앞 상황을 보고 붙입니다."},
    {"label": "어린이날", "fit": ["과자·간식", "카페·디저트", "문구·학용품"], "months": (5,), "kind": "특정데이", "photo": False,
     "motif": "풍선 3개, 크레파스 색", "copies": ["5/5 어린이날", "아이 손에 딱 맞는 크기", "하루만큼은 아이가 골라요"],
     "note": "4월 마지막 주~5/5. 알레르기 표시를 크게."},
    {"label": "가정의 달·어버이날", "fit": ["화훼·꽃", "정육·축산", "델리·반찬"], "months": (5,), "kind": "특정데이", "photo": True,
     "motif": "카네이션, 손편지 종이", "copies": ["5/8, 감사 한 송이", "부모님 식탁에", "카네이션과 함께"],
     "note": "5/1~5/8. 꽃은 물올림 상태로 촬영합니다."},
    {"label": "초복·중복·말복", "fit": ["정육·축산", "수산·건어물", "델리·반찬"], "months": (7, 8), "kind": "계절", "photo": True,
     "motif": "김이 오르는 냄비", "copies": ["복날엔 따뜻한 한 그릇", "오늘은 보양식", "더위를 이기는 한 끼"],
     "note": "복날 3일 전부터. 날짜는 해마다 다르니 달력 확인."},
    {"label": "여름·휴가", "fit": ["청과·과일", "주류·음료", "유제품·냉장"], "months": (7, 8), "kind": "계절", "photo": True,
     "motif": "수박 단면, 파란 물빛", "copies": ["여름엔 시원한 것", "휴가 준비 한 번에", "수박 한 통, 가족 한 상"],
     "note": "7~8월. 냉장 진열 사진은 김 서림을 살립니다."},
    {"label": "추석", "fit": ["정육·축산", "청과·과일", "수산·건어물", "델리·반찬"], "months": (9, 10), "kind": "명절", "photo": True,
     "motif": "송편, 보름달, 한지 질감", "copies": ["추석 선물, 미리 준비하세요", "명절 전 주문 마감", "가족과 나눌 한 상"],
     "note": "추석 3주 전부터. 음력 날짜는 해마다 확인하고, 연휴 전날 내립니다."},
    {"label": "김장철", "fit": ["청과·과일", "델리·반찬"], "months": (11, 12), "kind": "계절", "photo": True,
     "motif": "배추 단면, 붉은 고춧가루", "copies": ["김장 준비, 한 번에", "배추·무·양념 모음", "겨울 한 장, 김장"],
     "note": "11월 중순~12월 초. 절임배추 입고일에 맞춥니다."},
    {"label": "수능", "fit": ["문구·학용품", "과자·간식", "카페·디저트"], "months": (11,), "kind": "특정데이", "photo": False,
     "motif": "연필, 시계, 응원 문구", "copies": ["수능 응원합니다", "시험 전날 준비물", "끝까지 힘내세요"],
     "note": "수능 전 주. 날짜는 해마다 다르니 공고 확인. 특정 학교·학원 이름은 쓰지 않습니다."},
    {"label": "빼빼로데이", "fit": ["과자·간식", "카페·디저트"], "months": (11,), "kind": "특정데이", "photo": False,
     "motif": "막대 과자, 숫자 1 네 개", "copies": ["11/11 빼빼로데이", "한 개씩, 마음대로", "낱개로 골라 담기"],
     "note": "11/1~11/11. 특정 브랜드 이름·로고는 쓰지 않습니다."},
    {"label": "크리스마스", "fit": ["베이커리", "카페·디저트", "과자·간식"], "months": (12,), "kind": "명절", "photo": True,
     "motif": "전구 줄, 리스, 초록+빨강", "copies": ["12/25, 함께하는 저녁", "크리스마스 케이크 예약", "연말 선물 한 번에"],
     "note": "12/1~12/25. 빨강과 초록은 포인트에만, 바탕은 비워 둡니다."},
    {"label": "연말 결산·송년", "fit": ["과자·간식", "주류·음료", "카페·디저트"], "months": (12,), "kind": "계절", "photo": False,
     "motif": "달력 마지막 장, 숫자 12", "copies": ["12월, 한 해를 정리하며", "올해 마지막 장", "송년 인사 드립니다"],
     "note": "12월 넷째 주부터. 1월 1일에는 새해 틀로 바꿉니다."},
    {"label": "상시 기본", "months": tuple(range(1, 13)), "kind": "상시", "photo": False,
     "motif": "없음(문구와 여백만)", "copies": ["오늘의 매대", "매일 같은 자리", "골라 담는 재미"],
     "note": "계절이 없어 아무 때나 붙일 수 있습니다. POP가 처음이라면 이 틀부터."},
    {"label": "이미지 테마 — 아침 시장", "months": tuple(range(1, 13)), "kind": "이미지 테마", "photo": True,
     "motif": "아침 햇빛, 진열대의 그림자", "copies": ["아침에 들어온 것", "오늘 첫 진열", "해 뜨면 가장 먼저"],
     "note": "사진 1장이 주인공. 글자는 3줄까지만."},
    {"label": "이미지 테마 — 비 오는 날", "months": tuple(range(1, 13)), "kind": "이미지 테마", "photo": True,
     "motif": "김 서린 유리, 따뜻한 한 그릇", "copies": ["비 오는 날엔 따뜻하게", "젖은 우산, 따뜻한 한 끼", "창가 자리에서"],
     "note": "비 예보 있는 날 아침에 붙이면 반응이 좋습니다."},
    {"label": "이미지 테마 — 가족 식탁", "months": tuple(range(1, 13)), "kind": "이미지 테마", "photo": True,
     "motif": "한 접시, 사람 없는 식탁", "copies": ["오늘 저녁 한 접시", "식탁 위에 계절을", "가족이 모이는 시간"],
     "note": "사람 얼굴 없이 접시와 손만. 그릇 색을 2색 이내로."},
    {"label": "이미지 테마 — 손과 매대", "months": tuple(range(1, 13)), "kind": "이미지 테마", "photo": True,
     "motif": "얼굴 없는 손, 집는 순간", "copies": ["손이 먼저 가는 것", "집어 드는 순간", "오늘도 손님 손끝에"],
     "note": "초상권 걱정 없이 찍는 방법 — 손등만, 소매까지."},
    {"label": "이미지 테마 — 밤 진열", "months": tuple(range(1, 13)), "kind": "이미지 테마", "photo": True,
     "motif": "조명 아래 과일 단면", "copies": ["불을 켜면 달라지는 것", "저녁 8시의 매대", "내일 아침을 위해"],
     "note": "저녁 시간대 매장 사진. 조명 1개만 쓰고 그림자를 살립니다."},
    {"label": "이미지 테마 — 포장하는 손", "months": tuple(range(1, 13)), "kind": "이미지 테마", "photo": True,
     "motif": "봉투, 테이프, 영수증", "copies": ["담아 드리는 마음", "포장까지 정성", "가져가기 편하게"],
     "note": "포장대에서 촬영. 상표가 보이면 잘라냅니다."},
]


def _pop_pick(pool, n):
    return pool[n % len(pool)]


def _pop_sig(type_label: str, pal: dict, back: dict, layout: dict, theme: dict, ind: dict) -> str:
    return "|".join([type_label, pal["name"], back["name"], layout["name"], theme["label"], ind["name"]])


def _pop_body(*, type_label, pal, back, border, badge, layout, font, size, ind, theme, photo_scene) -> str:
    month_note = theme["note"]
    is_photo = type_label in ("사진형", "이미지 테마") or (type_label == "계절·특정데이" and theme.get("photo"))
    copy_title = theme["copies"][0]
    lines = [
        f"**틀 한 줄** {pal['name']} · {layout['name']} · {badge['name']} — {ind['name']} 매대에 {size['name']} 한 장.",
        "",
        "| 항목 | 사양 |",
        "|---|---|",
        f"| 유형 | {type_label}{'' if is_photo else ' (사진 없음)'} |",
        f"| 크기 | {size['name']} {size['spec']} |",
        f"| 배경 | {pal['bg']} · {back['name']} — {back['how']} |",
        f"| 강조색 | {pal['accent']} (제목·가격) · 보조 {pal['sub']} (배지·밑줄) |",
        f"| 글자색 | {pal['text']} |",
        f"| 테두리 | {border['name']} — {border['spec']} |",
        f"| 배지 | {badge['name']} — {badge['spec']} |",
        f"| 레이아웃 | {layout['name']} — {layout['spec']} |",
        f"| 글꼴 | {font['name']} — {font['spec']} |",
        f"| 추천 업종 | {ind['name']} ({ind['unit']} 단위로) |",
        f"| 시즌·테마 | {theme['label']} ({theme['kind']}) — 모티프: {theme['motif']} |",
        "| 배경바탕 전환 | 같은 그림을 POP 전체 배경으로 깔 수 있습니다(2026-12-12 추가) — 위에 마트명·품목명·판매가를 얹고, 글자 뒤에 반투명 판(검정 60%)을 깝니다. |",
        "| 할인 배지 규칙 | 할인율 원형 배지는 **품목명을 절대 가리지 않습니다** — 품목명 사각형 위로 16mm 띄우고, 자리가 없으면 오른쪽 위 코너로 보냅니다. |",
        "",
        "**문구 슬롯 — 이대로 채우면 됩니다**",
        f"- 매대 제목 (12~16자): {ind.get('headline') or copy_title}",
        f"- 이벤트 한 줄 (배지·띠, 12자 이내): {copy_title}",
        f"- 부제 (18자 이내): {ind['sub']}",
        f"- 가격 (숫자만, 가장 크게): {ind.get('price') or '3,900'}",
        f"- 단위·조건 (10자 이내): {ind['unit']}",
        "- 기간 (10자 이내): 이번 주말까지",
        f"- 하단 한 줄 (20자 이내): {ind['caution']}",
        "",
        "**배치 비율**",
        "가격이 가장 커야 합니다(제목의 1.5배 이상). 여백은 사방 15mm 이상, 글자는 테두리 안쪽 12mm부터.",
        "마트 이름은 위쪽에 (품목명의 60% 크기), 품목명은 두 번째로 크게, 판매가는 가장 크게 — 이 세 줄이 3m 거리에서 읽혀야 합니다.",
        "할인율 배지를 놓을 때는 **품목명 글자 상자를 먼저 상상해 그리고**, 그 위/오른쪽 빈 곳에만 놓습니다. 품목명과 겹치면 배지를 옆으로 옮기거나 작게 줄입니다.",
        "",
        "**20분 만드는 순서**",
        "1. 캔버스를 위 크기로 엽니다.",
        "2. 배경을 사양대로 채웁니다.",
        "3. 테두리·배지를 글자보다 먼저 놓습니다.",
        "4. 가격 숫자를 가장 크게, 제목은 그 절반 크기로.",
        "5. 100% 크기로 뽑아 3m 거리에서 읽히는지 확인합니다.",
        "",
    ]
    if is_photo and photo_scene:
        lines += [
            "**사진 촬영 메모**",
            f"- 장면: {photo_scene['scene']}",
            f"- 방법: {photo_scene['how']}",
            "- 금지: 손님 얼굴, 다른 매장 간판, 브랜드 로고, 유통기한 라벨",
            "",
        ]
    else:
        lines += [
            "**사진 없이 만드는 법**",
            "- 숫자 크기와 여백만으로 시선을 잡습니다. 사진을 넣고 싶으면 '사진형' 틀을 고르세요.",
            "- 품목 사진을 곁들일 때는 얼굴·상표·가격표가 함께 찍히지 않게 잘라냅니다.",
            "",
        ]
    lines += [
        "**인쇄 전 확인**",
        "- 잘림선 안쪽 5mm에는 글자를 넣지 않습니다.",
        "- 검정은 K 100% 1도, 색은 2도 이내(단가·불량이 같이 줄어듭니다).",
        "- 라미네이팅은 무광으로 — 유광은 조명 반사로 가격이 안 보입니다.",
        "",
        "**붙이는 기간**",
        f"- {month_note}",
        "",
        "**하지 말 것**",
        "- 한 장에 품목 3개 이상 넣지 않습니다.",
        "- '최저가'·'1위'처럼 근거 없는 표현은 쓰지 않습니다.",
        "- 다른 매장 POP를 그대로 베끼지 않습니다(문구·색·배치는 이 사양에서 새로 만듭니다).",
    ]
    return "\n".join(lines)


def build_pop_templates(slot: int, now: datetime | None = None, seen: set | None = None) -> list:
    """회차마다 새 POP 틀 3종을 만든다.

    ① 텍스트 전용(사진 없음) ② 사진형 ③ 계절·특정데이 또는 이미지 테마.
    같은 조합(색×배경×레이아웃×테마×업종)이 이미 창고에 있으면 한 칸씩 밀어 피한다.
    """
    now = now or datetime.now(KST)
    used = set(seen or ())
    stamp = now.strftime("%Y%m%d-%H%M")
    month = now.month
    text_pool = [t for t in POP_THEMES if not t["photo"]]
    photo_pool = [t for t in POP_THEMES if t["photo"]]
    nxt = month % 12 + 1                     # 다음 달 — 명절·신학기 틀은 미리 만들어 둔다
    out: list = []

    for i in range(POP_PER_RUN):
        clean_run = False
        for attempt in range(8):
            k = slot + attempt
            if i == 0:
                # 텍스트 전용 — 사진 없이 마트명·품목명·판매가만 크게. 계절 문구를 붙여도 사진은 넣지 않는다.
                type_label = "텍스트 전용"
                pool = [t for t in text_pool if month in t["months"] or nxt in t["months"]] if k % 3 else text_pool
                theme = dict(_pop_pick(pool or text_pool, k * 29 + 1))
                # 매 생성마다 최소 1종은 '가격 대문짝' 레이아웃으로 뽑는다.
                layout = _pop_pick(POP_PRICE_LAYOUTS, k * 23 + 8)
                photo_scene = None
            elif i == 1:
                # 사진형 — 사진이 주인공인 틀.
                type_label = "사진형"
                pool = [t for t in photo_pool if month in t["months"] or nxt in t["months"]] if k % 4 else photo_pool
                theme = dict(_pop_pick(pool or photo_pool, k * 31 + 2))
                layout = _pop_pick(POP_PHOTO_LAYOUTS, k * 23 + 16)
                photo_scene = _pop_pick(POP_PHOTO_SCENES, k * 37 + 4)
            else:
                # 두 회차에 한 번은 '깔끔한 틀'(무지·미니멀·원색 면)을 반드시 섞는다.
                clean_run = (slot % 2 == 1)
                if clean_run:
                    type_label = "텍스트 전용"
                    theme = dict(_pop_pick([t for t in POP_THEMES if t["label"] == "상시 기본"], k))
                    layout = _pop_pick(POP_CLEAN_LAYOUTS, k * 37 + 12)
                    photo_scene = None
                elif k % 2 == 0:
                    seas = [t for t in POP_THEMES if t["kind"] in ("계절", "명절", "특정데이")]
                    pool = [t for t in seas if month in t["months"] or nxt in t["months"]] or seas
                    theme = dict(_pop_pick(pool, k * 29 + 3))
                    type_label = "계절·특정데이"
                else:
                    imgs = [t for t in POP_THEMES if t["kind"] == "이미지 테마"]
                    theme = dict(_pop_pick(imgs, k * 29 + 5))
                    type_label = "이미지 테마"
                use_photo = bool(theme.get("photo")) or type_label == "이미지 테마"
                layout = _pop_pick(POP_PHOTO_LAYOUTS if use_photo else POP_TEXT_LAYOUTS, k * 37 + 12)
                photo_scene = _pop_pick(POP_PHOTO_SCENES, k * 41 + 7) if use_photo else None

            if clean_run:
                pal = _pop_pick(POP_CLEAN_PALETTES, k * 3 + i)
                back = _pop_pick([b for b in POP_BACKS
                                  if b["name"] in ("전체 무지", "단색 평면", "종이색 그대로")], k + i)
            else:
                pal = _pop_pick(POP_PALETTES, k * 3 + i)
                back = _pop_pick(POP_BACKS, k * 5 + i * 2)
            border = _pop_pick(POP_BORDERS, k * 7 + i * 3)
            badge = _pop_pick(POP_BADGES, k * 11 + i * 4)
            fit = theme.get("fit") or []
            ind_pool = [x for x in POP_INDUSTRIES if x["name"] in fit] or POP_INDUSTRIES
            ind = _pop_pick(ind_pool, k * 13 + i * 5)
            font = _pop_pick(POP_FONTS, k * 17 + i * 6)
            size = _pop_pick(POP_SIZES, k * 19 + i * 7)
            # 손글씨 폰트는 손글씨 레이아웃에만 — 레이아웃과 크기도 짝을 맞춘다.
            if font["name"] == "나눔손글씨 붓" and layout["name"] != "손글씨 메모":
                font = POP_FONTS[0]
            if layout["name"] == "세로 배너":
                size = POP_SIZES[5]                  # 세로 배너는 X배너·기둥용
            elif size["name"] == "계산대 미니" and layout["name"] in ("4컷 격자", "표형 4행"):
                size = POP_SIZES[2]                  # 좁은 계산대에는 표·격자를 쓰지 않는다
            sig = _pop_sig(type_label, pal, back, layout, theme, ind)
            if sig not in used:
                used.add(sig)
                break

        title = f"[POP 틀] {pal['name']} · {layout['name']} · {badge['name']} — {ind['name']} ({type_label})"
        body = _pop_body(type_label=type_label, pal=pal, back=back, border=border, badge=badge,
                         layout=layout, font=font, size=size, ind=ind, theme=theme, photo_scene=photo_scene)
        out.append({
            "id": f"pop-{stamp}-{slot % 10000}-{i + 1}",
            "created_at": now.isoformat(timespec="seconds"),
            "slot": slot,
            "type": type_label,
            "kind": "POP 틀",
            "title": title,
            "industry": ind["name"],
            "season": theme["label"],
            "theme": theme["label"],
            "spec": {
                "type": type_label,
                "size": f"{size['name']} {size['spec']}",
                "background": f"{pal['bg']} · {back['name']}",
                "accent": pal["accent"],
                "sub": pal["sub"],
                "text_color": pal["text"],
                "border": f"{border['name']} ({border['spec']})",
                "badge": f"{badge['name']} ({badge['spec']})",
                "layout": f"{layout['name']} ({layout['spec']})",
                "font": f"{font['name']} ({font['spec']})",
                "industry": ind["name"],
                "season": theme["label"],
                "photo": (photo_scene or {}).get("scene", ""),
                "bg_base": "같은 그림을 POP 전체 배경바탕으로 전환 가능 — 위에 마트명·품목명·판매가, 글자 뒤에 반투명 판",
                "badge_rule": "할인율 배지는 품목명을 가리지 않는다 — 품목명 사각형 위 16mm 이격, 자리가 없으면 오른쪽 위 코너",
            },
            "copy_slots": {
                "headline": ind.get("headline") or theme["copies"][0],
                "event": theme["copies"][0],
                "sub": ind["sub"],
                "price": ind.get("price") or "3,900",
                "unit": ind["unit"],
                "period": "이번 주말까지",
                "footer": ind["caution"],
            },
            "sig": sig,
            "body": body,
            "tags": ["POP", type_label, ind["name"], theme["label"]],
            "est_min": 20,
            "cta": [{"label": "마트 업무 화면", "url": "https://wewinjps.github.io/nighthawk-command/#view-ops"}],
        })
    return out


# ── 유튜브 4채널 역할 분리 · 채널별 자동 제작 ────────────────────────────────
# 2026-12-11 사용자 지시로 역할을 확정했다.
#  ① Haebom Studio        = 공모전 전용(자동 제작·자동 업로드 대상에서 제외)
#  ② 해피트리Music        = 음악 전량 통합(2026-12-21) — 수면·힐링 앰비언트/로파이 롱폼 + 3~4분 창작곡 + 리릭 비디오 + 숏츠
#  ③ Elysian              = 실버버튼(10만 구독자) 도전 — 글로벌 AI 반전·미스터리 & 임팩트 숏폼
#                            (25~40초 · 영문 메인 + 다국어 자막 · 첫 3초 시각 후킹 + 7비트 클리프행어/반전 루프 + 구독 CTA)
#  ④ 마음백과(구 장대양봉)  = 1분 생활심리·인간관계 팩트 숏츠 + 10~12분 해설 롱폼
# 곡은 배경음(BGM)이 아니라 대중화를 노리는 '곡'으로 만든다 — 8마디 훅, 따라 부를 수 있는 후렴,
# 서정적 가사, 코드 진행·편곡·믹스까지 적고 숏츠용 15초 킬링파트를 따로 설계한다.
YOUTUBE_CHANNELS = [
    {
        "key": "haebom", "name": "Haebom Studio", "handle": "@haebom.studio",
        "account": "wewinjps@gmail.com", "role": "공모전 전용", "produce": False,
        "url": "https://www.youtube.com/@haebom.studio",
        "note": "공모전 출품작만 올린다. 일상·수익용 숏츠 자동 업로드 대상에서 뺀다.",
        "channel_id": "UC1aFEGEGIhqMEPNaHsW4egg",
    },
    {
        "key": "happytree", "name": "해피트리Music", "handle": "채널 UC4cQt1L8MTdHUtU_gUlVC1g",
        "account": "wewinjps100458@gmail.com", "role": "수면·힐링 음악", "produce": True,
        "flavor": "sleep",
        "url": "https://www.youtube.com/channel/UC4cQt1L8MTdHUtU_gUlVC1g",
        "note": "잠들기 전·쉬는 시간에 계속 틀어두는 1시간 플레이리스트가 본체. 숏츠는 후렴 15초로 유입.",
        "channel_id": "UC4cQt1L8MTdHUtU_gUlVC1g",
    },
    {
        "key": "elysian", "name": "Elysian Healing Music", "handle": "@elysian1004music",
        "account": "vudtpvudtp@naver.com", "role": "실버버튼 도전 — 글로벌 AI 반전·미스터리 숏폼", "produce": True,
        "flavor": "mystery",
        "url": "https://www.youtube.com/@elysian1004music",
        "note": ("실버버튼(10만 구독자) 도전 — 글로벌 AI 반전·미스터리 & 임팩트 숏폼(25~40초 · 영문 메인 + 다국어 자막 · "
                 "첫 3초 시각 후킹 + 7비트 클리프행어/반전 루프 + 구독 CTA)."),
        "channel_id": "UCJdK5nlAcw4nQr6YFQuXjeQ",
    },
    {
        "key": "maeumbaekgwa", "name": "마음백과", "handle": "@maeumbaekgwa",
        "account": "wewinjps1@gmail.com", "role": "1분 생활심리·인간관계", "produce": True,
        "flavor": "mind",
        "url": "https://www.youtube.com/@maeumbaekgwa",
        "note": "구 '장대양봉'. 45~60초 생활심리·인간관계 팩트 숏츠 + 10~12분 해설 롱폼. 대본·이미지 100% 자체 창작.",
        "channel_id": "",
    },
]

# 해피트리Music — 수면·힐링 (테마, 편성, BPM, 조성, 듣는 상황, 4음 모티프)
HAPPYTREE_THEMES = [
    ("비 오는 밤 창가", "felt piano · warm pad · rain field recording", "62", "D♭ major", "잠들기 전", "레-파-솔-파, 물방울처럼 올라갔다 내려오는 4음"),
    ("벽난로 옆", "warm electric piano · vinyl noise · fireplace crackle", "58", "F major", "겨울밤 휴식", "도-라-솔-미, 천천히 앉아 내려오는 4음"),
    ("새벽 세 시의 방", "music box · soft pad · room tone", "54", "A♭ major", "잠 못 드는 새벽", "미-솔-라-도, 작은 오르골이 두 번 도는 4음"),
    ("겨울 창가", "felt piano · cello drone", "60", "B♭ major", "추운 날 오후", "파-미-레-도, 유리창에 입김처럼 내려앉는 4음"),
    ("숲속 아침", "harp · acoustic guitar · birds field recording", "66", "G major", "아침 준비", "솔-라-시-라, 새소리 사이로 반복되는 4음"),
    ("한강 야경", "synth pad · Rhodes · distant city hum", "64", "E♭ major", "퇴근길", "도-시-라-솔, 도시 불빛을 훑는 4음"),
    ("눈 내리는 골목", "celesta · string pad · snow crunch", "56", "C major", "눈 오는 밤", "미-레-도-레, 발자국처럼 남는 4음"),
    ("오래된 다락방", "detuned piano · dusthisss · music box", "52", "D minor", "혼자 있는 오후", "라-도-레-파, 먼지 앉은 상자를 여는 4음"),
    ("바닷가 밤", "nylon guitar · waves field recording", "58", "A major", "잠들기 전", "라-시-도-시, 파도가 밀려오는 4음"),
    ("온천", "bamboo flute · water field recording · pad", "50", "F major", "몸을 녹일 때", "솔-파-레-도, 김이 퍼지듯 내려가는 4음"),
    ("기차 안", "soft piano · brushed hats · rail rhythm", "70", "G major", "이동 중", "레-미-솔-미, 선로를 따라 흔들리는 4음"),
    ("캠핑 불멍", "nylon guitar · fire crackle · night insects", "60", "D major", "주말 밤", "파-솔-라-파, 불꽃이 튀는 4음"),
    ("달빛 정원", "harp · choir pad", "54", "A♭ major", "명상", "도-레-미-솔, 달이 떠오르는 4음"),
    ("시골 밤", "gayageum · pad · crickets field recording", "56", "E minor", "잠들기 전", "미-솔-라-도, 귀뚜라미 사이로 얹히는 4음"),
    ("카페 창가 오후", "lo-fi piano · vinyl crackle · soft brush", "72", "B♭ major", "공부·작업", "솔-파-미-파, 창가에 머무는 4음"),
    ("장마", "felt piano · rain on window · low pad", "58", "F minor", "비 오는 날 종일", "라-도-시-라, 창문을 두드리는 4음"),
]

# Elysian — 실버버튼 도전: 글로벌 AI 반전·미스터리 & 임팩트 숏폼 7비트 케이스 (2026-12-21 개편)
# (제목, 첫 3초 훅, 반전, 루프 질문, 장면 모티프)
ELYSIAN_CASES = [
    ("The Photo From Tomorrow", "This photo is dated tomorrow.", "The picture changed — it was her, holding the camera.",
     "If she takes it tomorrow, who took it yesterday?", "old film camera on a dark table, dust in a beam of light"),
    ("The Hallway Clock", "The hallway clock runs backwards.", "It stopped at 2:14 the night she passed — then it ran forward.",
     "Whose night is it counting?", "hallway wall clock in dim light, long shadow"),
    ("The Last Bus", "The last bus stopped for no one.", "The seat behind her was still warm.",
     "Who sits behind you tonight?", "empty bus at midnight, single headlight in fog"),
    ("The Floor 13 Button", "This elevator has a button for floor 13.", "Through the peephole she saw herself leaving for work.",
     "Who pressed it first?", "old elevator buttons glowing in a dim lobby"),
    ("The Radio That Knew", "The radio read the news one day early.", "The anchor said her name — before she told anyone.",
     "What does tomorrow's broadcast say?", "old radio on a kitchen counter at night, warm dial light"),
    ("The Letter From Tomorrow", "The letter was postmarked tomorrow.", "The handwriting was her own — ten years older.",
     "Who is writing back?", "sealed envelope and a pen on a wooden desk, low lamp light"),
    ("The Weekly Recap", "Seven cases. One question.", "Every twist from this week points to the same town.",
     "Which door opens next?", "foggy small-town street at night, one streetlight"),
]

# 해피트리Music — 수면·힐링 (테마, 편성, BPM, 조성, 듣는 상황, 4음 모티프) 은 그대로 두고 아래에서 이어 쓴다.
# 마음백과 — 1분 생활심리·인간관계 (주제, 심리 개념, 관찰 포인트, 반전 한 줄)
MIND_TOPICS = [
    ("연락을 먼저 안 하는 사람", "관계 주도권과 애착", "먼저 연락하면 관계에서 밀린다고 느끼는 감각", "기다리는 시간이 길수록 상대는 실제보다 커진다"),
    ("칭찬을 못 받는 사람", "자기가치감", "칭찬이 들리면 겸손부터 꺼내고 화제를 돌린다", "칭찬을 밀어내는 순간 그 말은 내 것이 되지 않는다"),
    ("눈치를 보는 사람", "사회적 위협 감지", "말을 고르기 전에 상대 표정을 먼저 읽는다", "그건 배려가 아니라 안전을 확인하는 습관에 가깝다"),
    ("약속을 자꾸 미루는 사람", "미루기와 정서 조절", "시작하기 전에 완성된 결과부터 그린다", "미루는 건 게으름보다 감정을 피하는 방식에 가깝다"),
    ("질투를 숨기는 사람", "사회적 비교", "잘된 소식에 축하와 함께 표정이 굳는다", "질투는 부러움의 다른 이름이고, 관계의 끝은 아니다"),
    ("말이 적은 사람", "침묵의 기능", "대화에서 자기 이야기 비중을 스스로 줄인다", "말이 적은 이유가 무관심이라는 단서는 없다"),
    ("거절을 못 하는 사람", "관계 유지 비용", "부탁을 받으면 손해를 계산하기 전에 수락부터 한다", "한 번의 거절이 관계를 깨는 경우는 생각보다 드물다"),
    ("자기 이야기를 안 하는 사람", "자기노출과 신뢰", "가까운 사이에도 자기 쪽 정보는 거의 내놓지 않는다", "정보를 아끼는 사람은 신뢰를 천천히 쌓는 쪽이다"),
    ("무기력이 오래가는 사람", "학습된 무기력", "해봐야 안 된다는 결론을 경험보다 먼저 꺼낸다", "작은 성공 하나가 결론을 흔드는 경우가 많다"),
    ("완벽하게 하려는 사람", "완벽주의의 두 얼굴", "시작을 미루면서 기준만 높인다", "높은 기준은 나를 살리고, 완벽은 나를 멈춘다"),
    ("모임에서 조용한 사람", "내향과 사회적 피로", "대화가 끝난 뒤에야 하고 싶은 말이 떠오른다", "조용함은 준비 시간이 필요한 사람의 방식이다"),
    ("사과를 먼저 하는 사람", "관계 회복 우선", "잘못이 없어도 분위기를 먼저 정리한다", "먼저 사과하는 사람이 지는 게 아니라 관계를 고르는 것이다"),
    ("화가 나면 남을 탓하는 사람", "자기방어", "불편한 감정이 생기면 원인을 밖에서 찾는다", "비난은 약한 자리일수록 커진다"),
    ("기대를 안 하는 사람", "실망 회피", "좋은 일 앞에서도 먼저 최악을 준비한다", "기대를 접는 건 안전하지만, 기쁨도 같이 접힌다"),
    ("싫은데 웃는 사람", "정서 억제", "불편한 순간에 웃음이 먼저 나온다", "웃음으로 넘긴 감정은 사라지지 않고 쌓인다"),
    ("좋아하는데 티를 안 내는 사람", "호감 은폐", "좋아할수록 관심 없는 척 거리를 둔다", "숨긴 호감은 상대에게는 그냥 무관심으로 보인다"),
]

TRACK_TITLES = ["첫 번째 창", "물빛", "천천히", "남은 불빛", "새벽 세 시", "돌아오는 길",
                "조용한 방", "숨", "겨울 손", "오래된 라디오", "비 그친 뒤", "작은 등불",
                "지나간 계절", "너의 창가", "달의 뒷면", "이불 속", "내일의 나", "낮은 목소리"]

LYRIC_CHORUS = [
    ("천천히 와도 괜찮아", "오늘은 여기서 쉬어가"),
    ("불 꺼진 방에 남은 말", "내일은 조금 더 가벼울 거야"),
    ("창밖은 아직 어두워도", "너의 숨소리가 제일 가까워"),
    ("돌아보면 늘 그 자리", "아무 말 없이 서 있던 너"),
    ("한 걸음씩 늦어도 돼", "우린 같은 방향을 보고 있어"),
    ("비가 그친 뒤의 골목", "젖은 냄새가 너를 닮았어"),
    ("아침이 오면 말할게", "어젯밤 꿈에 네가 있었어"),
    ("작은 등불 하나면 돼", "길은 천천히 밝아질 테니까"),
]

LYRIC_VERSE = [
    ("늦은 버스 창에 기대어", "지나간 이름을 하나씩 세어 봐", "돌아오지 않는 것들도", "가끔은 나를 데우러 와"),
    ("식은 커피를 두 손에 쥐고", "오늘의 나를 천천히 접어", "서랍 맨 아래 넣어 두면", "내일의 내가 꺼내 볼 거야"),
    ("골목 끝 가로등 아래", "그림자만 길게 늘어놓고", "하고 싶던 말은 삼킨 채", "집으로 돌아가는 길"),
    ("계절이 한 번 바뀌는 동안", "나는 조금 자랐을까", "아직 서툰 말투로라도", "너에게 닿고 싶어"),
]

YT_PER_RUN = 8          # 해피트리 3 + 엘리시안 3 + 마음백과 2

# 해피트리 싱글의 기본 코드 진행 — 회차마다 돌린다(가제와 어울리는 것으로 교체해 쓴다).
CHORD_BANK = [
    "C – G/B – Am7 – F",
    "D♭ – A♭/C – B♭m7 – G♭",
    "E♭ – B♭/D – Cm7 – A♭",
    "F – C/E – Dm7 – B♭",
    "G – D/F# – Em7 – C",
    "B♭ – F/A – Gm7 – E♭",
]


def _yt(theme, salt: int) -> tuple:
    """회차(slot)마다 테마가 돌아가게 고른다. 같은 회차는 같은 결과(재현 가능)."""
    return theme[salt % len(theme)]


def _yt_tracks(theme_name: str, bpm: str, salt: int) -> list:
    rows = []
    for i in range(8):
        t = TRACK_TITLES[(salt * 3 + i * 5) % len(TRACK_TITLES)]
        rows.append((i + 1, t, f"{6 + (i % 3)}:{'0' if i % 2 == 0 else '2'}0",
                     f"{int(bpm) + (i % 3) * 2} BPM",
                     ["도입 — 테마를 세운다", "전개 — 악기 하나 추가", "후렴 — 감정선 최고점",
                      "간주 — 숨 고르기", "반복 — 톤만 바꿔 다시", "브리지 — 조성을 흔든다",
                      "후렴2 — 한 옥타브 위", "아웃트로 — 도입으로 돌아간다"][i]))
    return rows


def _yt_track_table(rows: list) -> str:
    out = ["| # | 가제 | 길이 | BPM | 이 곡의 역할 |", "|---|---|---|---|---|"]
    for n, t, ln, bpm, role in rows:
        out.append(f"| {n} | {t} | {ln} | {bpm} | {role} |")
    return "\n".join(out)


def _yt_playlist_body(ch: dict, t: tuple, salt: int) -> str:
    name, instr, bpm, key_name, when, motif = t
    rows = _yt_tracks(name, bpm, salt)
    hours = "1시간"
    chorus = LYRIC_CHORUS[salt % len(LYRIC_CHORUS)]
    return (
        f"**채널** {ch['name']} ({ch.get('handle') or '채널'}) · **형식** 롱폼 플레이리스트 {hours} · 8트랙 · **테마** 「{name}」\n"
        f"**듣는 상황** {when} · **BPM·조성** {bpm} BPM / {key_name} · **편성** {instr}\n\n"
        f"**이 플레이리스트의 약속** 잠들기 전에 화면을 보지 않아도 되는 음악. 광고음악·기존곡 샘플 없이 "
        f"전부 새로 만든다(저작권 0건). 곡마다 후렴이 있어 흘려듣다가도 한 번은 귀에 걸린다.\n\n"
        f"**트랙 8곡**\n{_yt_track_table(rows)}\n\n"
        f"**대중성 설계 — BGM이 아니라 곡으로**\n"
        f"- **4음 모티프** {motif}. 도입 0:08과 첫 후렴에서 두 번 들려준다.\n"
        f"- **후렴** 첫 음을 3도 위로 올려 한 번 더 크게. 8마디 후렴을 두 번 반복해 따라 부를 틈을 준다.\n"
        f"- **리듬** 8분음표 한 패턴만 쓴다. 손가락으로 두드릴 수 있으면 성공이다.\n"
        f"- **가사(부른다면)** “{chorus[0]} / {chorus[1]}” — 두 줄이 후렴 전체가 되게 짧게 남긴다.\n"
        f"- **편곡** 1절은 악기 1~2개, 후렴에서 하나 더, 브리지에서 전부 빼고 다시 쌓는다.\n"
        f"- **믹스** 유튜브 기준 -14 LUFS, 저역 60Hz 아래는 살짝 덜어 잠들기 좋게.\n\n"
        f"**15초 킬링파트** 0:48~1:03 (첫 후렴) — 이 구간을 잘라 숏츠로 올린다.\n\n"
        f"**제목 3안**\n1. {name} | 잠 잘 오는 피아노 {hours} (수면·힐링)\n"
        f"2. {name} — 불 끄고 듣는 {hours} 플레이리스트\n"
        f"3. 잠들기 전 {hours} | {name} (광고 없이 계속)\n\n"
        f"**썸네일 문구** ① {name} ② 잠 잘 오는 {hours} ③ 불 끄고 듣기\n"
        f"**태그** 수면음악, 힐링음악, 잠잘오는음악, 피아노, {name}, 공부음악, 명상, 릴랙스, 불면, "
        f"카페음악, 빗소리, 1시간, playlist, sleep music, relaxing piano\n"
        f"**업로드** 매일 21:30 KST · 재생목록 「{name}」에 넣고 이전 영상 카드로 연결\n\n"
        f"**연출 디테일** 화면은 정지 이미지 1장 + 아주 느린 줌(9:16이면 6:19). 글자는 첫 10초에만 넣고 바로 지운다. "
        f"컷 없이 1시간 가도록 만들고, 중간 광고는 30분 간격. 썸네일은 어두운 배경에 창문 빛 한 줄.\n\n"
        f"**캡틴 AI 지시문 — 그대로 복사해 실행**\n"
        f"> 역할 — 수면·힐링 채널 100만 구독을 가진다 가정한 음악 PD 겸 작곡가.\n"
        f"> 목표 — 「{name}」 1시간 플레이리스트 8트랙을 **실제 음원 프롬프트로** 완성한다. 설명문만 쓰지 않는다.\n"
        f"> 입력 — 위 트랙표·4음 모티프·{bpm} BPM·{key_name}·{instr}.\n"
        f"> 제약 — 샘플·기존곡·특정 아티스트 모방 0건, 보컬 없음, 곡당 6~8분, 곡 사이 이음새 없이 루프 가능.\n"
        f"> 출력 — 트랙마다 ① 영문 60~90단어 생성 프롬프트 ② 한 줄 설명 ③ 썸네일용 6자 문구. 마지막에 재생목록 설명 3줄.\n"
        f"> 품질 기준 — (1) 첫 10초 안에 소리가 시작되고 (2) 8마디 안에 4음 모티프가 들리고 (3) 후렴에서 한 번 커지고 "
        f"(4) 마지막 곡이 첫 곡으로 매끄럽게 돌아간다. 하나라도 빠지면 다시 만든다.\n"
        f"> 자체 검수 — 8곡의 BPM·조성이 서로 부딪히지 않는가 / 이어 들을 때 같은 곡처럼 들리지 않는가 / 저역이 과하지 않은가 / "
        f"썸네일 문구가 6자 이내인가 / 정책 위반 요소(타 작품 멜로디·샘플)가 0건인가\n\n"
        f"**음악 생성기 프롬프트(기본값)**\n"
        f"`original composition, {instr}, {bpm} bpm, {key_name}, instrumental, no vocals, gentle rubato intro, `\n"
        f"`hummable 4-note motif repeated in intro and chorus, slow build, seamless loop, 8 minutes, `\n"
        f"`no copyrighted melody or sample, warm analog mix, -14 LUFS`\n\n"
        f"**검수** 자체 창작 0건 인용 · 기계식 TTS 금지(내레이션 없음) · 썸네일 글자 6자 이내 · 도입 10초 안에 소리 시작\n"
    )


def _yt_song_body(ch: dict, t: tuple, salt: int) -> str:
    name, genre, chords, instr, when, hook, vocal = t
    verse = LYRIC_VERSE[salt % len(LYRIC_VERSE)]
    chorus = LYRIC_CHORUS[(salt + 3) % len(LYRIC_CHORUS)]
    return (
        f"**채널** {ch['name']} · **형식** 싱글 1곡 ({genre} · {'보컬' if vocal == '보컬' else '연주'}) · **가제** 「{name}」\n"
        f"**목표** 배경음이 아니라 대중화를 노리는 곡. 후렴만 기억나도 성공, 한 번 더 듣고 싶으면 성공.\n\n"
        f"**8마디 훅 설계**\n"
        f"- 1~2마디: 4음 모티프만 제시(가사 없이). \n"
        f"- 3~4마디: 같은 모티프를 3도 위로 한 번 더. \n"
        f"- 5~8마디: 후렴 첫 소절로 넘기며 한 번 크게. **{hook}** 이 지점이 킬링파트다.\n\n"
        f"**코드 진행**\n"
        f"| 구간 | 진행 | 비고 |\n|---|---|---|\n"
        f"| 벌스 | {chords} | 4마디 반복, 마지막 마디는 변화음 |\n"
        f"| 프리코러스 | {chords.split(' – ')[0]} – {chords.split(' – ')[-1]} | 위로 올리는 두 마디 |\n"
        f"| 코러스 | {chords} | 벌스와 같은 진행, 멜로디만 올린다 |\n"
        f"| 브리지 | {chords.split(' – ')[-1]} – {chords.split(' – ')[0]} | 조성을 반음 올려도 좋다 |\n\n"
        f"**가사 초안(자체 창작)**\n"
        f"1절\n- {verse[0]}\n- {verse[1]}\n- {verse[2]}\n- {verse[3]}\n\n"
        f"후렴\n- {chorus[0]}\n- {chorus[1]}\n\n"
        f"**따라 부르기 쉬운 이유** 후렴 음역이 한 옥타브 안쪽이고, 같은 음을 두 번 반복하는 구간을 일부러 남긴다.\n\n"
        f"**편곡** {instr}. 2절부터 드럼(브러시) 합류, 브리지에서 전부 빼고 보컬(또는 멜로디)만, 마지막 후렴에 화음 겹침.\n"
        f"**길이** 3:10~3:30 (숏츠·릴스에 쓰기 좋은 구간이 두 번 나온다)\n"
        f"**믹스** 보컬 -14 LUFS 기준 앞으로, 리버브는 짧게.\n\n"
        f"**15초 킬링파트** 후렴 1절(약 0:52~1:07) — 세로 영상용으로 따로 잘라 둔다.\n"
        f"**숏츠 연결** 같은 회차 숏츠 카드와 묶어 올린다(롱폼 설명란에 숏츠, 숏츠에 롱폼 링크).\n\n"
        f"**연출 디테일** 보컬은 1절에서 살짝 뒤로, 후렴에서 앞으로. 2절 마지막 두 마디에만 화음을 겁다. "
        f"드럼은 브러시만(스네어 강타 금지). 마스터는 -14 LUFS, 트루 피크 -1dB.\n\n"
        f"**캡틴 AI 지시문 — 그대로 복사해 실행**\n"
        f"> 역할 — 대중 가요 차트를 노리는 작곡가 겸 프로듀서.\n"
        f"> 목표 — 「{name}」({genre})을 **완성된 한 곡**으로 만든다. 후렴을 먼저 보여 주는 훅 편집까지 포함한다.\n"
        f"> 입력 — 위 8마디 훅 설계·코드 진행표·가사 초안·편곡 지시.\n"
        f"> 제약 — 멜로디·가사 자체 창작(기존곡·특정 가수 모방 0), 곡길이 3:10~3:30, 후렴 음역은 한 옥타브 안.\n"
        f"> 출력 — ① 영문 곡 프롬프트 90~120단어 ② 가사 최종본(1절·후렴·2절·브리지) ③ 15초 킬링파트 타임코드 "
        f"④ 쇼츠 자막 2줄 ⑤ 썸네일 문구 3안.\n"
        f"> 품질 기준 — (1) 후렴 첫 소절을 들은 사람이 다음 소절을 예상할 수 있고 (2) 두 번 듣면 따라 부를 수 있고 "
        f"(3) 3초 훅 편집만 들어도 곡이 기억난다. 하나라도 빠지면 다시 만든다.\n"
        f"> 자체 검수 — 후렴 음역이 한 옥타브를 넘지 않는가 / 같은 음 반복 구간이 있는가 / 가사에 구체적 장면이 있는가 / "
        f"타 작품과 멜로디가 겹치지 않는가 / 숏츠 15초가 그 자체로 완결되는가\n\n"
        f"**음악 생성기 프롬프트(기본값)**\n"
        f"`original {genre} song, {chords}, {instr}, {'korean female vocal, clear diction' if vocal == '보컬' else 'instrumental'}, `\n"
        f"`memorable 4-note hook, singable chorus in one octave, 3:20 length, warm mix, `\n"
        f"`no copyrighted melody, no sample, no artist imitation`\n\n"
        f"**검수** 멜로디·가사 자체 창작 · 특정 가수 모창 금지 · 기계식 TTS 내레이션 없음 · 후렴을 먼저 들려주는 편집(훅 3초)\n"
    )


def _yt_music_short_body(ch: dict, t: tuple, salt: int) -> str:
    name = t[0]
    chorus = LYRIC_CHORUS[(salt + 5) % len(LYRIC_CHORUS)]
    return (
        f"**채널** {ch['name']} · **형식** 숏츠 15~25초 · **원본** 「{name}」 후렴 구간\n"
        f"**목적** 롱폼으로 데려오는 입구. 숏츠 하나로 끝내지 않고 재생목록 재생으로 넘긴다.\n\n"
        f"**초 단위 구성**\n"
        f"| 초 | 화면 | 소리 |\n|---|---|---|\n"
        f"| 0~3 | 어두운 방, 창밖 불빛만 (천천히 줌인) | 후렴 첫 음부터 바로(도입 없음) |\n"
        f"| 3~10 | 손, 컵, 이불 등 작은 사물 클로즈업 3컷 | 4음 모티프 반복 |\n"
        f"| 10~18 | 같은 장면에 자막 “{chorus[0]}” | 후렴 절정 |\n"
        f"| 18~23 | 화면 어두워지며 자막 “{name} · 전체 듣기” | 마지막 음 여운 |\n\n"
        f"**자막** 2줄만. “{chorus[0]}” / “{chorus[1]}”. 폰트는 명조 계열, 흰색 90%.\n"
        f"**제목** {name} 후렴만 15초 #shorts\n"
        f"**태그** #수면음악 #힐링 #피아노 #shorts #잠잘오는음악\n"
        f"**올리는 법** 롱폼 업로드 후 3시간 뒤. 설명란 첫 줄에 롱폼 링크, 고정 댓글에 재생목록 링크.\n\n"
        f"**연출 디테일** 컷은 3~4초마다 바꾸되 같은 방 안에서만 움직인다(장소를 바꾸지 않는다). "
        f"색온도 3200K, 채도 -20%, 자막은 하단 1/4에 두고 한 번에 12자. 시작 0.3초는 검은 화면으로 버린다(자동재생 대응).\n\n"
        f"**캡틴 AI 지시문 — 그대로 복사해 실행**\n"
        f"> 역할 — 숏츠로 롱폼 시청자를 데려오는 편집자.\n"
        f"> 목표 — 「{name}」 후렴 15초로 세로 영상 1편을 조립한다(새 곡을 만들지 않고 원본 마스터를 쓴다).\n"
        f"> 제약 — 15~25초, 9:16, 첫 프레임 글자 최소, 도입 3초 안에 후렴 첫 음.\n"
        f"> 출력 — ① 초 단위 편집표(화면·소리·자막) ② 자막 2줄 ③ 썸네일용 프레임 지정 ④ 설명문 3줄(첫 줄에 롱폼 링크).\n"
        f"> 품질 기준 — 소리를 끄고 봐도 분위기가 전달되고, 3초 안에 다음 장면이 궁금해야 한다. 아니면 컷을 다시 짠다.\n"
        f"> 자체 검수 — 원본 곡과 같은 마스터인가 / 후렴 시작이 3초 안에 나오는가 / 자막이 12자를 넘지 않는가 / "
        f"롱폼 링크가 첫 줄에 있는가 / 세로 안전영역을 침범하지 않았는가\n\n"
        f"**검수** 원본 곡과 같은 마스터 사용(새로 만들지 않음) · 세로 9:16 · 첫 프레임 글자 최소화\n"
    )



def _yt_mystery_short_body(ch: dict, t: tuple, salt: int) -> str:
    """Elysian 7비트 AI 반전·미스터리 숏폼 — 제작 카드(25~40초 · 영문 메인 + 다국어 자막)."""
    title, hook, twist, loop, motif = t
    return (
        f"**채널** {ch['name']} (`@elysian1004music`) · **실버버튼 도전** 글로벌 AI 반전·미스터리 & 임팩트 숏폼 · **케이스** 「{title}」\n"
        f"**형식** `impact_mystery_7beat` · 25~40초 · 세로 1080×1920 · 영문 메인 + 다국어 자막(en·ko·ja·es) · `mystery_impact` 스타일(HUD 스캔라인·0.18초 반전 컷·틱)\n"
        f"**첫 3초 시각 후킹** “{hook}” — 결론의 절반을 화면에 먼저 던진다.\n\n"
        f"**7비트 구성**\n"
        f"| 비트 | 화면(영문 메인) | 내레이션(영문, 짧게) |\n|---|---|---|\n"
        f"| 1 HOOK (0~3초) | {hook} | {hook} |\n"
        f"| 2 BEAT 1 | 사건의 시작 — 사물 하나를 클로즈업 | 한 문장(8~12단어) |\n"
        f"| 3 BEAT 2 | 시각·숫자 하나가 단서 | 한 문장 |\n"
        f"| 4 BEAT 3 | 눈에 보이는 이상한 점 | 한 문장 |\n"
        f"| 5 BEAT 4 | 인물이 확인하려는 순간 | 한 문장 |\n"
        f"| 6 TWIST | {twist} | {twist} |\n"
        f"| 7 PART 2? | {loop} + Subscribe for Part 2 | {loop} Subscribe for part two. |\n\n"
        f"**자막** en(화면 메인) · ko · ja · es 4개 트랙을 같은 타임라인에 올린다. 화면 글자는 한 줄 16자 이내, 2~3줄.\n"
        f"**장면 모티프** {motif} — `cinema_assets.MOTIFS['elysian']` (얼굴 특정·실제 인물·실제 사건 0).\n"
        f"**소리** 영문 신경망 음성(en-US-AndrewNeural · 자연 톤) 내레이션 + 합성 BGM `motivation_emotional` 고정.\n"
        f"**제목** {hook} — AI Mystery Short\n"
        f"**태그** mystery short, ai story, twist ending, cliffhanger, storytime, unexplained, ai shorts, plot twist, suspense\n"
        f"**업로드** 매일 19:00 KST · `status.containsSyntheticMedia: True`(AI 생성물 공개 · 2026-12-21 #56974) · 현지화 ko·ja·es.\n\n"
        f"**검수** 창작 소설(실제 사건·인물 아님) 표기 · 7비트 = 25~40초 · 첫 3초 안에 훅 · 마지막 문장이 첫 장면으로 되돌아가는 루프 · 구독 CTA · 개인정보·피클 홍보 0건\n"
    )


def _yt_mystery_slot_body(ch: dict, salt: int) -> str:
    """Elysian 주간 슬롯 카드 — 월~일 19:00, 7케이스 순환."""
    rows = "\n".join(f"| {d} | 19:00 | {c[0]} | {c[1]} |" for d, c in
                     zip(("월", "화", "수", "목", "금", "토", "일"), ELYSIAN_CASES))
    return (
        f"**채널** {ch['name']} · **슬롯** 매일 19:00 KST · 시리즈 `UNSOLVED FILES`\n"
        f"**구조** 25~40초 · 영문 메인 + 다국어 자막(en·ko·ja·es) · 첫 3초 시각 후킹 · 7비트 클리프행어/반전 루프 · 구독 유도 CTA\n\n"
        f"| 요일 | 시각 | 케이스 | 첫 3초 훅 |\n|---|---|---|---|\n{rows}\n\n"
        f"**주간 운영** 주 7편 = 7케이스 1회전. 같은 문안·제목·설명·장면 반복은 다양성 게이트(14일 쿨다운·유사도 0.90)가 막는다.\n"
        f"**성장 목표** 실버버튼(10만 구독자) — 첫 3초 이탈을 줄이고(훅 문장), 루프로 재시청·체류를 늘리고, 마지막 비트 구독 CTA 로 유입을 전환한다.\n"
    )

def _yt_mind_long_body(t: tuple, salt: int) -> str:
    topic, concept, observe, twist = t
    return (
        f"**채널** 마음백과 (`@maeumbaekgwa`) · **형식** 롱폼 10~12분 해설 · **주제** 「{topic}」\n"
        f"**한 줄 정의** {twist}\n\n"
        f"**3초 훅(첫 문장)** “{topic}. 이 사람이 조용히 하는 행동 하나가 관계의 방향을 정합니다.”\n"
        f"**오프닝 15초** 장면 하나로 시작한다(말로 설명하지 않는다). 예: 약속 시간 10분 전, 휴대폰만 보는 손.\n\n"
        f"**본론 3막**\n"
        f"1. **관찰** — {observe}. 시청자가 ‘나 이야기’라고 느끼는 구체적 장면 2개를 먼저 보여준다.\n"
        f"2. **왜 그런가** — 심리 개념은 **{concept}** 하나만 쓴다. 개념 설명은 3문장을 넘기지 않는다. "
        f"연구·수치를 말할 때는 원문을 확인한 것만 쓰고, 확인하지 못했으면 ‘일반적으로 이렇게 설명한다’로 말한다.\n"
        f"3. **그래서 어떻게** — 오늘 바로 해볼 3가지. ① 한 번은 먼저 말해보기 ② 거절을 한 문장으로 연습하기 "
        f"③ 상대의 반응을 해석하지 않고 물어보기(이 주제에 맞게 조정).\n\n"
        f"**사례 2명(가상 인물)**\n"
        f"- A: 30대 직장인. {observe} → 관계가 편해지는 대신 늘 피곤하다.\n"
        f"- B: 20대 후반. 반대 방식으로 같은 문제를 겪는다. 두 사람을 대비시켜 결론을 만든다.\n\n"
        f"**중간 반전** “{twist}” 를 6분 지점에 한 번 더, 다른 말로.\n"
        f"**마무리** 질문 하나로 끝낸다 — “당신은 어느 쪽에 가깝나요?” 고정 댓글에 답을 유도.\n\n"
        f"**내레이션** Typecast 등 자연스러운 음성만. 기계식 TTS 금지. 1분에 320~340자, 문장은 25자 안쪽으로 끊는다.\n"
        f"**화면** AI 생성 이미지 18장(3초 간격) + 큰 자막. 인물은 뒷모습·손·사물 중심으로(얼굴 특정 금지).\n"
        f"- 이미지 프롬프트 예: `korean woman in her 30s sitting alone at a kitchen table at night, warm lamp, `\n"
        f"  `shot from behind, shallow depth of field, muted colors, no text, vertical 9:16, cinematic`\n"
        f"- 장면 목록: 약속 장소 / 휴대폰 화면 / 식탁 / 창가 / 걸어가는 뒷모습 / 문 닫히는 손 / 겨울 외투 / 지하철 …\n"
        f"**자막 스타일** 핵심 문장만 화면 중앙, 나머지는 하단. 한 화면에 12자 이내.\n\n"
        f"**제목 3안**\n1. {topic} — 심리학이 설명하는 이유\n2. {twist}\n3. {topic}, 당신만 몰랐던 한 가지\n"
        f"**썸네일 문구** ① {topic} ② {twist[:18]}…\n"
        f"**태그** 심리학, 인간관계, {topic}, 생활심리, 관계, 자기이해, 마음백과, 심리, 대인관계, "
        f"공감, 자존감, 감정, psychology, korean shorts, 마음\n"
        f"**업로드** 화·목·토 19:00 KST (롱폼), 다음 날 숏츠\n\n"
        f"**연출 디테일** 컷 길이 2.5~3.5초, 모든 컷에 1.02배 느린 줌. 자막은 화면 중앙 1줄(12자 이내)과 하단 보조줄 1개만. "
        f"배경음은 목소리보다 -22dB, 문장 사이 0.4초 쉼. 6분 지점에 배경음을 2초 끊어 반전을 강조한다.\n\n"
        f"**캡틴 AI 지시문 — 그대로 복사해 실행**\n"
        f"> 역할 — 한국 심리 채널 100만 구독의 작가 겸 PD. 근거 없는 단정을 가장 싫어한다.\n"
        f"> 목표 — 「{topic}」 10~12분 해설 한 편을 **바로 녹음할 수 있는 완성 원고**로 쓴다.\n"
        f"> 입력 — 위 관찰 포인트·개념({concept})·반전 한 줄·가상 사례 A/B.\n"
        f"> 제약 — 실제 인물·실명 금지, 진단·치료 단정 금지, 통계·연구는 원문을 확인한 것만 인용(확인 못 하면 ‘일반적으로 이렇게 설명한다’로 서술). "
        f"문장은 25자 이내로 끊고 1분에 320~340자.\n"
        f"> 출력 — ① 15초 훅 원고 ② 본론 3막 완성 원고(각 2~3분 분량) ③ 18장 이미지 프롬프트(영문, 9:16) ④ 자막 18줄 "
        f"⑤ 제목 3안·썸네일 문구 2안·태그 15개 ⑥ 고정 댓글 문구.\n"
        f"> 품질 기준 — (1) 첫 문장에 결론의 절반이 있고 (2) 시청자가 ‘내 이야기’라고 느끼는 장면이 2개 이상 있고 "
        f"(3) 개념은 하나만 쓰고 (4) 마지막에 질문 하나로 끝난다. 하나라도 빠지면 다시 쓴다.\n"
        f"> 자체 검수 — 실명·실제 인물 0건인가 / 진단·치료 표현이 없는가 / 인용에 출처를 확인했는가 / "
        f"기계식 TTS가 아닌 자연스러운 음성인가 / 숏츠로 잘라 쓸 15초 구간이 있는가\n\n"
        f"**검수** 실명·실제 인물 금지(사례는 가상) · 진단·치료 표현 금지 · 인용·수치는 원문 확인 후에만 · 자체 대본\n"
    )


def _yt_mind_short_body(t: tuple, salt: int) -> str:
    topic, concept, observe, twist = t
    return (
        f"**채널** 마음백과 · **형식** 숏츠 45~60초 · **주제** 「{topic}」\n"
        f"**한 줄 결론** {twist}\n\n"
        f"**대본(초 단위)**\n"
        f"| 초 | 내레이션 | 화면 |\n|---|---|---|\n"
        f"| 0~3 | “{topic}, 이거 성격 문제가 아닙니다.” | 인물 뒷모습 클로즈업 |\n"
        f"| 3~12 | “{observe}.” | 손·휴대폰·식탁 3컷 |\n"
        f"| 12~28 | “이걸 심리학에서는 {concept}라고 부릅니다.” | 개념 자막 + 사물 컷 |\n"
        f"| 28~45 | “{twist}” | 같은 장면, 밝기만 올린다 |\n"
        f"| 45~52 | “당신은 어느 쪽인가요? 댓글로.” | 검은 화면 + 채널 로고 |\n\n"
        f"**첫 3초 규칙** 설명·인사·채널 소개 금지. 결론의 절반을 먼저 던진다.\n"
        f"**자막** 한 줄 12자 이내, 화면 중앙. 핵심 단어만 굵게.\n"
        f"**목소리** 자연스러운 한국어 음성(Typecast). 1초에 4~5자, 문장 끝을 흐리지 않는다.\n"
        f"**화면** AI 이미지 6장 + 천천히 줌. 인물 얼굴은 넣지 않는다(재현·초상 문제 회피).\n"
        f"**제목** {topic} | 1분 심리 #shorts\n"
        f"**태그** #심리학 #인간관계 #shorts #생활심리 #마음백과\n"
        f"**시리즈 연결** 「마음백과 #회차」 번호를 자막 우상단에. 롱폼 설명란에 이 숏츠를 걸어 서로 유입.\n\n"
        f"**연출 디테일** 6장 모두 같은 색온도로. 자막은 중앙, 폰트 크기 화면 높이의 7%. 문장이 바뀔 때만 컷을 바꾼다(장면과 자막을 따로 놀게 하지 않는다). "
        f"마지막 2초는 무음에 가깝게 줄여 반복 재생을 유도한다.\n\n"
        f"**캡틴 AI 지시문 — 그대로 복사해 실행**\n"
        f"> 역할 — 숏츠 전담 작가. 3초 안에 이탈하지 않게 만드는 사람.\n"
        f"> 목표 — 「{topic}」 45~60초 세로 영상을 대본·화면·자막까지 한 번에 완성한다.\n"
        f"> 입력 — 위 초 단위 대본과 결론 한 줄({twist[:30]}…).\n"
        f"> 제약 — 인사·채널 소개 금지, 3초 안에 결론의 절반, 실제 인물·실명 0건, 진단·치료 단정 금지, 자체 대본·자체 이미지.\n"
        f"> 출력 — ① 내레이션 최종 대본(45~52초 분량, 문장 25자 이내) ② 6장 이미지 프롬프트(영문, 9:16, 얼굴 미노출) "
        f"③ 자막 6줄 ④ 제목·태그 ⑤ 고정 댓글 유도 문구.\n"
        f"> 품질 기준 — (1) 첫 3초에 결론의 절반이 있고 (2) 45초 안에 결론에 도달하고 (3) 마지막 문장이 댓글을 부른다. "
        f"아니면 다시 쓴다.\n"
        f"> 자체 검수 — 45초를 넘기지 않는가 / 자막이 12자를 넘지 않는가 / 얼굴이 나오지 않는가 / "
        f"기계식 TTS가 아닌가 / 롱폼으로 이어지는 문구가 있는가\n\n"
        f"**검수** 진단·치료 단정 금지 · 실제 인물·실명 금지 · 자체 대본·자체 이미지 · 45초 안에 결론 도달\n"
    )


def _yt_book_items(ch: dict, slot: int, wave: int, stamp: str, now: datetime, limit: int = 40) -> list:
    """영구 기본 테마 — 베스트셀러·명저 핵심 팩트 → 책 소개 + 구입 링크 (2026-12-13 대표 지시).

    매 회차(기본 30분)마다 data/book-bank.json 에서 아직 안 쓴 책을 뽑아
    ① 45초 숏츠 문안을 만들어 data/youtube-channels.json 에 넣고(다음 yt-channels 회차가 렌더·업로드)
    ② 같은 책으로 10분 해설 롱폼 개요 카드를 만든다.
    책 풀이 비었거나 모듈이 없으면 빈 목록 — 호출부가 기존 심리 주제로 폴백한다.
    """
    try:
        import book_shorts as BS                       # 같은 scripts/ 폴더
    except Exception:                                  # noqa: BLE001 - 책 모듈이 없으면 기존 방식 유지
        return []
    books = BS.pick(2)
    if not books:
        return []
    out: list = []
    main = books[0]
    script = BS.build_script(main)
    installed = False
    try:
        cfg = BS.load(BS.CONFIG, {})
        ch_cfg = (cfg.get("channels") or {}).get(BS.CHANNEL) or {}
        if len(ch_cfg.get("scripts") or []) < limit:
            BS.install(script)
            installed = True
    except Exception:                                  # noqa: BLE001
        installed = False
    facts = main.get("facts") or []
    rows = "\n".join(f"{i + 1}. " + re.sub(r"\\s*\\n\\s*", " ", str(f[0])) + (" — " + str(f[1]) if len(f) > 1 and f[1] else "")
                     for i, f in enumerate(facts[:3]))
    body = "\n".join([
        f"**책** {main.get('title')} · {main.get('author')} · {main.get('year')}",
        f"**한 줄** {main.get('one_line')}",
        "",
        "**구성** 훅 1.5초 → 핵심 팩트 20초(2~3초 컷) → 반전 → 여운 → 책 제목 카드 → CTA",
        f"**길이** {BS.script_seconds(script)}초 · 9:16 1080×1920 · 사람 말 내레이션(Hyunsu · 장면마다 -12~0%)",
        "",
        "**핵심 팩트**",
        rows,
        "",
        "**구입 경로(설명란 + 고정 댓글 같은 주소)**",
        f"· {BS.BOOK_LINK}",
        f"· 쿠팡 도서 검색: {script.get('book_search')}",
        "· 고지: 이 영상의 구입 링크는 제휴(쿠팡 도서·동종 제휴)이며, 구매 시 일정 수수료를 받을 수 있습니다.",
        "",
        (f"**이번 회차 처리** 숏츠 문안 `{script['id']}` 를 채널 설정에 넣었습니다 — 다음 유튜브 회차가 렌더·검증 후 업로드합니다."
         if installed else "**이번 회차 처리** 대기 문안이 상한(40건)에 가까워 문안 추가는 건너뛰고 카드만 만들었습니다."),
        f"**본문 복제 0건** — 요약·해설은 자체 작성, 직접 인용은 짧게(1문장 이내).",
    ])
    out.append({
        "id": f"yt-w{wave}-book-1-{stamp}", "kind": "책 소개 숏츠", "category": "youtube",
        "track": ch["name"], "channel": ch["name"], "wave": wave, "wave_label": WAVE_LABEL[wave - 1],
        "title": f"마음백과 숏츠 — {script['title'][:70]}", "body": body,
        "cta": [{"label": "책 구입 경로(리틀리)", "url": BS.BOOK_LINK}],
        "tags": ["유튜브", "숏츠", "책추천", main.get("category") or ""], "est_min": 25,
        "made_at": now.isoformat(timespec="seconds"),
        "book_id": main.get("id"), "script_id": script["id"],
    })
    if len(books) > 1:
        b2 = books[1]
        f2 = b2.get("facts") or []
        outline = "\n".join(f"{i + 1}장 · " + re.sub(r"\\s*\\n\\s*", " ", str(f[0])) + " — 해설 3분"
                            for i, f in enumerate(f2[:5]))
        body2 = "\n".join([
            f"**책** {b2.get('title')} · {b2.get('author')}",
            f"**형식** 10분 해설 롱폼(9:16 세로 또는 16:9) · 도입 1분 → 5장 해설 → 마무리 1분",
            "", "**5장 구성**", outline or "1장 · 책의 핵심 개념 — 해설 3분",
            "", "**도입 1분 대본** 이 책이 던지는 질문 하나로 시작한다: "
            + re.sub(r"\\s*\\n\\s*", " ", str((f2[0] if f2 else [""])[0])),
            "**마무리 1분** 오늘 바로 해볼 한 가지 행동으로 닫고, 구입 경로와 재생목록을 안내한다.",
            "",
            f"**구입 경로** {BS.BOOK_LINK}",
            "· 고지: 제휴 링크이며 구매 시 일정 수수료를 받을 수 있습니다.",
        ])
        out.append({
            "id": f"yt-w{wave}-book-2-{stamp}", "kind": "책 해설 롱폼", "category": "youtube",
            "track": ch["name"], "channel": ch["name"], "wave": wave, "wave_label": WAVE_LABEL[wave - 1],
            "title": f"마음백과 롱폼 — 「{b2.get('title')}」 10분 해설", "body": body2,
            "cta": [{"label": "책 구입 경로(리틀리)", "url": BS.BOOK_LINK}],
            "tags": ["유튜브", "롱폼", "책해설", b2.get("category") or ""], "est_min": 45,
            "made_at": now.isoformat(timespec="seconds"),
        })
    return out


def build_youtube_packages(slot: int, now: datetime | None = None, wave: int = 1) -> list:
    """유튜브 3채널(해피트리·엘리시안·마음백과) 자동 제작 패키지 7건(한 겹).

    해피트리 3(플레이리스트·싱글·숏츠) + 엘리시안 2(7비트 미스터리 대본·주간 슬롯) + 마음백과 2(롱폼·숏츠) = 7건.
    Haebom Studio 는 공모전 전용이라 여기서 만들지 않는다.
    회차 안에서 3겹을 돌리므로 겹마다 slot 이 달라져 테마·가사·장면이 바뀐다(24건/회차).
    """
    now = now or datetime.now(KST)
    stamp = now.strftime('%m%d%H%M')
    items: list = []

    def add(ch: dict, kind: str, title: str, body: str, tags: list, est: int, cta_label: str) -> None:
        items.append({
            "id": f"yt-w{wave}-{ch['key']}-{len(items) + 1}-{stamp}",
            "kind": kind,
            "category": "youtube",
            "track": ch["name"],
            "channel": ch["name"],
            "wave": wave,
            "wave_label": WAVE_LABEL[wave - 1],
            "title": title,
            "body": body,
            "cta": [{"label": cta_label, "url": ch.get("url") or "https://studio.youtube.com"}],
            "tags": tags,
            "est_min": est,
            "made_at": now.isoformat(timespec="seconds"),
        })

    by_key = {c["key"]: c for c in YOUTUBE_CHANNELS}
    happy, ely, mind = by_key["happytree"], by_key["elysian"], by_key["maeumbaekgwa"]

    ht = _yt(HAPPYTREE_THEMES, slot)
    add(happy, "롱폼 플레이리스트", f"해피트리Music 롱폼 — 「{ht[0]}」 1시간 수면·힐링 8트랙",
        _yt_playlist_body(happy, ht, slot), ["유튜브", "롱폼", "수면", "플레이리스트"], 45, "유튜브 스튜디오 열기")
    add(happy, "싱글 곡", f"해피트리Music 싱글 — 「{ht[0]}」 후렴 설계·가사·코드 진행",
        _yt_song_body(happy, (ht[0], "piano ballad" if slot % 2 else "acoustic", CHORD_BANK[slot % len(CHORD_BANK)],
                              ht[1], ht[4], ht[5], "보컬" if slot % 2 else "연주"), slot),
        ["유튜브", "싱글", "작곡", "훅"], 40, "유튜브 스튜디오 열기")
    add(happy, "숏츠", f"해피트리Music 숏츠 — 「{ht[0]}」 후렴 15초 클립",
        _yt_music_short_body(happy, ht, slot), ["유튜브", "숏츠", "수면"], 20, "유튜브 스튜디오 열기")

    el = _yt(ELYSIAN_CASES, slot + 5)
    add(ely, "숏폼 대본(7비트)", f"Elysian AI 미스터리 — 「{el[0]}」 7비트 대본",
        _yt_mystery_short_body(ely, el, slot + 5),
        ["유튜브", "숏츠", "미스터리", "AI"], 25, "유튜브 스튜디오 열기")
    add(ely, "주간 슬롯", "Elysian 주간 슬롯 — 19:00 7케이스(UNSOLVED FILES)",
        _yt_mystery_slot_body(ely, slot + 5),
        ["유튜브", "숏츠", "주간슬롯"], 20, "유튜브 스튜디오 열기")

    mt = _yt(MIND_TOPICS, slot + 11)
    book_items = _yt_book_items(mind, slot, wave, stamp, now)
    if book_items:
        items.extend(book_items)
    else:                                              # 책 풀이 비었을 때만 기존 심리 주제로 폴백
        add(mind, "롱폼 해설", f"마음백과 롱폼 — 「{mt[0]}」 10분 심리 해설",
            _yt_mind_long_body(mt, slot), ["유튜브", "롱폼", "심리", "인간관계"], 40, "유튜브 스튜디오 열기")
        add(mind, "숏츠 대본", f"마음백과 숏츠 — 「{mt[0]}」 45초 대본",
            _yt_mind_short_body(mt, slot), ["유튜브", "숏츠", "심리"], 20, "유튜브 스튜디오 열기")
    return items


# ── 쿠팡파트너스 2트랙 생산 라인 (2026-12-11 개편) ───────────────────────────
# 평세님 지시: 채널을 두 트랙으로 나눈다.
#   ① 국내 직구 트랙 — 국내 유저가 많은 채널(인스타·틱톡 부계정, 네이버 블로그·티스토리·핀터레스트)
#      → 해외에서 한국으로 오는 '로켓직구' 상품(coupang global)만 다룬다. 파트너스 ID AF2714729.
#   ② 해외 K-상품 트랙 — 페이스북·스레드·X·영문 블로그
#      → 한국에서 해외로 실제 배송되는 K-뷰티·K-푸드·K-리빙만 다룬다. 영어 카피.
# 회차마다 국내 3건(릴스 대본·5채널 복붙·링크/승인) + 해외 3건(영문 포스트·제휴 링크·점검) = 6건.
# 원칙: 써 보지 않은 것을 '써 봤다'고 쓰지 않는다. 가격·배송조건은 '오늘 기준'으로만 적고,
#       상품 페이지 표기를 넘어 효과·성능을 단정하지 않는다. 고지 문구는 자동 삽입.
CU_DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
CU_DISCLOSURE_SHORT = "쿠팡파트너스 활동으로 수수료를 받습니다"
CU_DISCLOSURE_EN = ("Disclosure: this post contains affiliate links. If you buy through them, "
                    "I may earn a commission at no extra cost to you.")
CU_DISCLOSURE_EN_SHORT = "#ad — affiliate link, commission at no extra cost to you."
CU_SITE = "https://partners.coupang.com"
CU_LINK_PAGE = CU_SITE + "/#affiliate/ws/link"
CU_LITTLY = "https://litt.ly/moneyarchivelab"
CU_EXAMPLE_LINK = "https://link.coupang.com/a/jn8UDHEk5k"   # 2026-12-11 실제 발급 확인(테스트)
CU_FREE_SHIP_LINE = "29,800원 이상 무료배송, 그 외 2,500원"   # 로켓직구 상품 페이지 표기
CU_PRICE_DATE = "2026-12-11 쿠팡 화면 기준"

# ── 🔗 제휴 링크 2곳 필수 (2026-12-13 대표 지시) ─────────────────────────────
# "쿠팡은 앞으로 올릴 때 본문, 댓글창에 이동경로가 작동되는 링크를 필수로 띄워라."
#   · 쿠팡 = 쿠팡파트너스 + 동종 제휴(아마존·알리·링크프라이스·리틀리 등 같은 수익 구조) 통칭.
#   · 문구만 있고 주소가 없으면 클릭이 0이다 → **본문 1곳 + 댓글창 1곳**에 https 주소를 글자로 넣는다.
#   · 인스타·틱톡은 본문 링크가 눌리지 않으므로 프로필(리틀리) + 첫 댓글 두 곳으로 만든다.
AFF_LINK_RULE = (
    "제휴 링크는 본문과 댓글창 두 곳에 https 주소 그대로 넣는다(본문 1개 · 첫 댓글/고정 댓글 1개). "
    "댓글에는 '가격·배송은 상품 페이지 기준' 한 줄을 붙인다. 본문 링크가 눌리지 않는 채널(인스타·틱톡)은 "
    "프로필 링크(리틀리) + 댓글 링크 두 곳으로 만든다. 같은 상품 링크를 여러 계정에 동시에 도배하지 않는다."
)
AFF_LINK_MARK_KO = "**🔗 링크 2곳 필수"
AFF_LINK_MARK_EN = "**Link in two places"


def aff_link_pair(link: str, en: bool = False) -> str:
    """본문 + 댓글창에 넣는 클릭 작동 링크 블록(카드 본문에 그대로 붙는다)."""
    link = (link or CU_LITTLY).strip()
    if en:
        return ("\n\n" + AFF_LINK_MARK_EN + " (both clickable https — body + comment)**\n"
                f"· Body: {link}\n"
                f"· First / pinned comment: {link}\n"
                "· Put the disclosure line right above each link; prices and shipping come from the store page on the day.\n"
                "· Where a body link is not clickable (Instagram, TikTok), use the profile link ("
                + CU_LITTLY + ") + the comment link.")
    return ("\n\n" + AFF_LINK_MARK_KO + " — 본문 + 댓글창(둘 다 눌리는 https 주소)**\n"
            f"· 본문 링크: {link}\n"
            f"· 댓글창 링크(첫 댓글·고정 댓글): {link}\n"
            "· 댓글에는 '가격·배송은 상품 페이지 기준' 한 줄을 붙이고, 본문과 댓글에 같은 주소를 씁니다.\n"
            "· 인스타·틱톡처럼 본문 링크가 눌리지 않으면 프로필(리틀리 " + CU_LITTLY + ") + 댓글 링크 두 곳으로 만듭니다.\n"
            "· " + AFF_LINK_RULE)


def aff_first_link(*texts) -> str:
    """카드 안에서 실제로 눌리는 첫 https 링크 — 없으면 리틀리 허브."""
    for t in texts:
        for m in re.finditer(r"https?://[^\s)\]\"'<>]+", str(t or "")):
            u = m.group(0).rstrip(".,;")
            if "partners.coupang.com" in u:      # 파트너스 관리 화면 주소는 상품 링크가 아니다
                continue
            return u
    return CU_LITTLY


# ── 🌐 국가별 통합 상품 허브 (2026-12-12 대표 지시 #30496) ─────────────────
#  국내(로켓직구 18종)·해외(아마존·K-뷰티) 상품 입구를 한 페이지로 모은다.
#  접속 언어·시간대로 '섹션 순서'만 바꾸고 자동 리디렉션은 하지 않는다
#  (Amazon Associates 운영협약 · 쿠팡파트너스 정책 → 제휴 링크는 방문자 직접 클릭).
#  상품·링크·가격의 단일 출처는 아래 DK_PRODUCTS 이고, deals.html 은
#  `python3 scripts/build_deals.py` 로 재생성한다(링크를 새로 만들지 않음).
DEALS_HUB = "https://wewinjps.github.io/nighthawk-command/deals.html"
DEALS_HUB_BUILDER = "scripts/build_deals.py"
DEALS_PRICE_DATE = "2026-12-11"
AMAZON_TAG = "moneyarchivel-20"
JOLSE_CODE = "MONEYARCHIVE10"
DEALS_DISCLOSURE_EN = "As an Amazon Associate I earn from qualifying purchases."
DEALS_CHANNELS = ("Medium", "Substack", "Lemon8", "Quora", "Reddit")
DEALS_RULES = (
    "자동 리디렉션 금지 — 언어·시간대는 섹션 순서만 정한다. 제휴 링크는 방문자가 직접 클릭할 때만 열린다"
    "(Amazon Associates 운영협약 · 쿠팡파트너스 정책).",
    "대가성 고지 — 허브 상·하단에 한국어 문구와 영어 문구를 글자 그대로 표시한다: "
    "'이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.' / '"
    + DEALS_DISCLOSURE_EN + "'",
    "가격 표기 — 쿠팡 가격은 '" + DEALS_PRICE_DATE + " 쿠팡 화면 기준'으로만 적고, "
    "아마존 상품의 가격·재고는 페이지에 적지 않는다.",
    "판매처 지면 등록 — 쿠팡파트너스·아마존 어소시에이트 계정의 채널/지면 목록에 허브 주소를 "
    "등록한 뒤 홍보한다(미등록 채널은 수익금 지급이 막힌다).",
    "채널 한도 — 인스타 1~2 · 틱톡 2~3 · 페이스북/스레드/X 2~4 · 글 1~2 · 핀 3장 · 영상 채널당 1편, "
    "최소 간격(글 30분·영상 2시간·SNS 1시간)을 지킨다.",
)


def deals_hub_block(en: bool = False) -> str:
    """모든 직구·제휴 문안 끝에 붙는 '통합 허브 동선 + 약관 유의사항'."""
    lines = ["**🌐 통합 상품 허브 — 국내·해외 한 페이지** " + DEALS_HUB,
             "> 국내는 리틀리 `" + CU_LITTLY + "`, 해외는 허브(아마존 `tag=" + AMAZON_TAG
             + "` · Jolse 코드 `" + JOLSE_CODE + "`)로 모읍니다."]
    lines += ["> " + r for r in DEALS_RULES]
    lines.append("> 추가 무료 매체: " + " · ".join(DEALS_CHANNELS)
                 + " — 같은 링크를 여러 계정·여러 글에 동시에 도배하지 않습니다.")
    if en:
        lines.append("> " + DEALS_DISCLOSURE_EN)
    return "\n\n" + "\n".join(lines)

# ── 🛒 쿠팡 2트랙 중점 모드 (2026-12-12 대표 지시 #30104) ──────────────────
# "쿠팡파트너스 자동화 걸리지 않는 선에서 최대한 내가 올릴 수 있는 최대치를 틱톡·인스타에,
#  페이스북·X·외국 유저 사이트에는 국내제품/배송 가능한 인기 순으로 — 한동안 중점적으로"
#  → 회차 구성을 6건에서 8건(국내 4 + 해외 4)으로 올리고, 카드마다 채널별 '하루 게시 상한'을 붙인다.
#  자동화는 문안·순서·점검까지만. 로그인·게시 버튼은 사람이 누른다(매크로 미사용 = 탐지 대상 행위 없음).
COUPANG_FOCUS = {
    "on": True,
    "label": "최우선 중점 트랙",
    "since": "2026-12-12",
    "review": "2027-01-31 재검토(그때까지 중점 유지)",
    "why": "쿠팡파트너스는 최종승인과 단축 링크 발급이 끝나 '오늘 바로 클릭이 수익으로 이어지는' 유일한 제휴 채널입니다.",
    "share": "회차 33건 중 8건(24%) — 9개 구성 중 단일 최대 비중",
    "rule": "게시는 사람이 직접, 채널별 하루 상한과 최소 간격을 넘기지 않는다. 같은 상품·같은 문구를 두 채널에 동시에 올리지 않는다.",
}

# 채널별 하루 게시 상한 — '자동화에 걸리지 않는 선'의 우리 쪽 보수 운영선.
# (트랙, 채널, 하루 상한, 최소 간격, 메모)
COUPANG_DAILY_QUOTA = [
    ("① 국내 직구", "인스타그램 @hamster.711739", "1~2건", "2시간", "쿠팡·동종 제휴 전용 · 릴스 1 + 캐러셀 1"),
    ("① 국내 직구", "틱톡 @dangahunter_kr", "2~3건", "2시간", "같은 9:16을 재업로드(자막만 다르게)"),
    ("① 국내 직구", "네이버 블로그", "1~2건", "30분", "색인 먼저 · 본문 1,800자"),
    ("① 국내 직구", "티스토리", "1~2건", "30분", "네이버와 제목·첫 문단 다르게"),
    ("① 국내 직구", "핀터레스트", "3장 이내", "20분", "세로 1000×1500"),
    ("② 해외 K-상품", "페이스북 머니아카이브랩", "2~4건", "1시간", "쿠팡·동종 제휴 전용 · 영문 · 본문+댓글 링크"),
    ("② 해외 K-상품", "스레드 @ps._.1982", "2~4건", "1시간", "짧은 글 연속 금지"),
    ("② 해외 K-상품", "X @jangpyeongse2", "2~4건", "1시간", "링크는 첫 답글"),
    ("② 해외 K-상품", "영문 블로그", "1건", "1시간", "검색 색인용 장문"),
]
COUPANG_DAILY_TOTAL = "하루 상한 합계 14~24건(국내 7~11 · 해외 7~13) — 채널 중복 없이 역할을 나눠 쓴다"

# ── 🎁 피클 친구추천 — 링크 유효성·리셋 주기 (2026-12-12) ─────────────────
# 대표 지시: "피클친추버튼도 리셋자주(관리)시켜서 되게 해주고".
# 초대 링크는 2026-12-12 직접 열어 '피클 초대장' 페이지(HTTP 200)를 확인했다.
# 링크 자체의 만료는 공지된 바 없지만, 초대 보상(전체 초기화 티켓)은 '친구가 링크로 가입을 마쳐야' 들어오므로
# 7일마다 ① 링크가 열리는지 ② 가입·티켓 지급 이력이 늘었는지 ③ 문구·게시 위치를 바꿀지를 점검한다.
#
# 2026-12-12(#31839)부터 실제 값은 data/referral-config.json 한 곳에서 온다.
#  코드·URL·version 이 바뀌면 대시보드·발행 대기열·홍보 카드가 같은 회차에 자동 리셋된다.
def referral_cfg() -> dict:
    """현재 추천 코드·링크·버전 — 항상 진실 원천에서 읽는다(하드코딩 금지)."""
    if RC is not None:
        try:
            return RC.load_config()
        except Exception:                             # noqa: BLE001 - 설정이 깨져도 생산은 계속
            pass
    return {"code": "3VKG6LFQJ482", "url": "https://pickle.com/i/3VKG6LFQJ482",
            "version": 1, "updated_at": "", "source": "fallback"}


_RC0 = referral_cfg()
REFERRAL_CODE = _RC0["code"]
REFERRAL_LINK = _RC0["url"]
REFERRAL_VERSION = int(_RC0.get("version") or 1)
REFERRAL_CHECK_DAYS = 7
REFERRAL_ANCHOR = date(2026, 12, 12)      # 첫 점검일 — 7일마다 같은 요일
REFERRAL_APP = "https://pickle.com"

# ① 국내 직구 트랙 채널 표 (2026-12-11 부계정 개설분 반영).
# 핸들이 바뀌면 이 표만 고치면 5채널 복붙·링크 동선 문안에 그대로 반영된다.
DK_CHANNELS = [
    {"key": "insta", "label": "인스타그램(부계정)", "handle": "@hamster.711739",
     "url": "https://www.instagram.com/hamster.711739/",
     "use": "릴스 9:16 + 카드 3~5장(캐러셀)"},
    {"key": "tiktok", "label": "틱톡(부계정)", "handle": "@dangahunter_kr",
     "url": "https://www.tiktok.com/@dangahunter_kr",
     "use": "같은 9:16 영상 재업로드"},
    {"key": "naver", "label": "네이버 블로그", "handle": "", "url": "",
     "use": "본문 1,800자 · 색인 먼저"},
    {"key": "tistory", "label": "티스토리", "handle": "", "url": "",
     "use": "같은 글 재구성(문장 복사 금지)"},
    {"key": "pinterest", "label": "핀터레스트", "handle": "", "url": "",
     "use": "세로 핀 1000×1500 3장"},
    {"key": "youtube", "label": "유튜브(해피트리Music)", "handle": "@해피트리Music",
     "url": "https://www.youtube.com/@해피트리Music", "use": "숏츠(선택)"},
]
DK_HANDLE = {c["key"]: c["handle"] for c in DK_CHANNELS if c["handle"]}
DK_URL = {c["key"]: c["url"] for c in DK_CHANNELS if c["url"]}

# ① 국내 직구 트랙 — 해외→한국. 'link'가 있으면 2026-12-11 파트너스에서 실제 발급해
#    리틀리에 올려 둔 단축 링크, 없으면 링크를 새로 만들어야 하는 후보(검색어만 확인).
DK_PRODUCTS = [
    # ── 2026-12-11 실측 갱신: 쿠팡파트너스 '상품 링크' → 키워드 검색 → coupang global 필터 ON +
    #    쿠팡랭킹순 상위 상품만 골라 각 상품의 단축 링크를 실제 발급(2026-12-11). 가격·할인율은
    #    같은 날 파트너스 화면 표기 그대로. 검색 키워드: 세제·커피·비타민·로션·초콜릿·파이롯트.
    #    18종을 slot + wave 로 순차 회전(회차마다 2종 × 3겹 = 6종, 9회차에 풀 1바퀴).
    {
        "id": "dk01", "cat": "주방·생활", "origin": "일본", "name": "큐큣토 내추럴 데이즈 + 주방세제 리필용, 1.25L, 2개",
        "search": "큐큣토 주방세제", "band": "1만 3천원대", "price": "13,390원(33% · 정가 19,990원)", "checked": "2026-12-14",
        "link": "https://link.coupang.com/a/jokGHLpRtc", "posted": True,
        "why": "일본 주방세제는 국내 살림 커뮤니티에서 꾸준히 회자되는 직구 품목이고, 리필 2개 구성이라 1L당 단가로 비교하기 좋습니다.",
        "hook": "주방세제, 국내 거랑 뭐가 다르길래 직구할까요?",
        "short": "일본 세제 이유", "problem": "기름때 남는 수세미",
        "crit": ["리필 호환(전용 펌프 필요 여부)", "향·성분 표기", "1L당 단가"],
        "cuts": ["기름 묻은 프라이팬", "국내 세제로 한 번 닦기", "직구 세제 리필 붓기", "거품 적게 헹구기", "물기 없는 싱크대", "구매 링크 안내"],
        "tags": ["주방세제", "일본직구", "살림템", "로켓직구"],
    },
    {
        "id": "dk02", "cat": "주방·생활", "origin": "일본", "name": "큐큣토 클리어 주방세제 녹차 향 리필용, 1.25L, 2개",
        "search": "큐큣토 클리어", "band": "1만 5천원대", "price": "15,930원(20% · 정가 19,920원)", "checked": "2026-12-14",
        "link": "https://link.coupang.com/a/jov3X53ndA",
        "why": "같은 브랜드 안에서도 향·세정 타입이 갈려서 '무엇이 다른지' 비교하는 콘텐츠가 검색에 강합니다. 2개 구성이라 1L당 단가 계산이 바로 됩니다.",
        "hook": "녹차향 세제, 향이 오래 남는 이유가 따로 있습니다",
        "short": "녹차향 세제", "problem": "향만 세고 기름때는 그대로",
        "crit": ["1L당 단가(총 용량÷가격)", "리필 호환 펌프 규격", "향·성분 표기"],
        "cuts": ["싱크대 위 두 병", "뚜껑 열어 향 확인", "기름 묻은 접시", "한 번 닦기", "물로 헹구기", "구매 링크 안내"],
        "tags": ["주방세제", "일본직구", "녹차향", "로켓직구"],
    },
    {
        "id": "dk03", "cat": "주방·생활", "origin": "일본", "name": "카오 큐큣토 주방세제 핸드 마일드 카모마일향 리필 680ml",
        "search": "카오 큐큣토 핸드 마일드", "band": "7천원대", "price": "7,320원(15% · 정가 8,650원)", "checked": "2026-12-14",
        "link": "https://link.coupang.com/a/jowqQkFmEK",
        "why": "향이 부드러운 세제를 찾는 사람이 늘었고, 680ml 단일 용량이라 '한 달에 얼마' 계산으로 바꾸기 좋습니다.",
        "hook": "카모마일향 세제, 손이 트지 않는지가 먼저입니다",
        "short": "향 vs 손", "problem": "향만 보고 고르기",
        "crit": ["총 용량과 1회 사용량(펌프 1회 기준)", "향 강도 표기", "리필 호환"],
        "cuts": ["리필 파우치", "펌프에 붓기", "설거지하는 손", "헹굼", "개수대 물기", "구매 링크 안내"],
        "tags": ["주방세제", "일본직구", "향", "로켓직구"],
    },
    {
        "id": "dk04", "cat": "커피·스낵", "origin": "일본", "name": "네스카페 골드 블랜드 커피, 80g 2개",
        "search": "네스카페 골드 블랜드", "band": "1만 2천원대", "price": "12,120원(47% · 정가 22,960원)",
        "link": "https://link.coupang.com/a/jokEHMRTXg", "posted": True,
        "why": "인스턴트 커피는 무게가 가볍고 보관이 쉬워 직구 첫 구매로 많이 선택되고, 2개 구성이라 단가 비교가 쉽습니다.",
        "hook": "인스턴트 커피, 100g당 얼마인지 계산해 본 적 있으세요?",
        "short": "100g당 얼마", "problem": "용량 다른 커피값",
        "crit": ["총 중량과 1잔당 양", "분쇄도·블렌드 표기", "소비기한"],
        "cuts": ["커피 한 잔 내리기", "봉투 뒷면 중량 확인", "숟가락으로 1잔 분량", "잔 두 개 나란히", "계산 화면", "구매 링크 안내"],
        "tags": ["커피", "일본직구", "가성비", "로켓직구"],
    },
    {
        "id": "dk05", "cat": "커피·스낵", "origin": "일본", "name": "네스카페 골드 디럭스 오리지널 커피, 200g",
        "search": "네스카페 골드 디럭스", "band": "1만 3천원대", "price": "13,970원(34% · 정가 21,440원)",
        "link": "https://link.coupang.com/a/jowr67LXc4",
        "why": "같은 '골드' 라인이라도 용량·병 타입이 다르면 100g당 값이 크게 벌어집니다. 병 제품은 보관·리필 여부까지 비교거리가 됩니다.",
        "hook": "골드 블랜드와 골드 디럭스, 100g당 값이 얼마나 벌어질까요?",
        "short": "100g당 격차", "problem": "이름만 보고 고르는 커피",
        "crit": ["총 중량과 100g당 단가", "타입(병·리필) 표기", "소비기한"],
        "cuts": ["두 통 나란히", "라벨 중량 확인", "숟가락 1스푼", "물 붓기", "잔 두 개 비교", "구매 링크 안내"],
        "tags": ["커피", "일본직구", "단가비교", "로켓직구"],
    },
    {
        "id": "dk06", "cat": "커피·스낵", "origin": "일본", "name": "AGF 조금 사치스러운 커피점 스페셜 블랜드, 80g",
        "search": "AGF 조금 사치스러운 커피점", "band": "1만 1천원대", "price": "11,150원(10% · 정가 12,390원)",
        "link": "https://link.coupang.com/a/jov7iUlI8O",
        "why": "일본 드립·인스턴트 커피는 국내 커피 커뮤니티에서 이름이 알려져 있어 검색 유입이 꾸준합니다.",
        "hook": "이름이 특이한 커피, 맛보다 먼저 볼 것은",
        "short": "이름보다 먼저", "problem": "이름만 보고 사는 커피",
        "crit": ["원두 종류·배전도 표기", "총 중량", "소비기한"],
        "cuts": ["봉투 앞면 이름", "뒷면 원두 표기", "한 잔 내리기", "향 확인 동작", "잔 정리", "구매 링크 안내"],
        "tags": ["커피", "일본직구", "드립커피", "로켓직구"],
    },
    {
        "id": "dk07", "cat": "커피·스낵", "origin": "미국", "name": "스타벅스 에스프레소 리치 앤드 카라멜리 노트 다크 로스트 아라비카, 홀빈(분쇄안함), 200g",
        "search": "스타벅스 에스프레소", "band": "8천원대", "price": "8,510원(49% · 정가 16,890원)",
        "link": "https://link.coupang.com/a/jowaCcTCIC",
        "why": "홀빈 200g은 무게 대비 단가를 비교하기 가장 쉬운 포맷입니다. 분쇄품과 갈아 쓰는 비용까지 함께 계산할 수 있습니다.",
        "hook": "홀빈이 분쇄품보다 싼 이유, 200g으로 계산해 봤습니다",
        "short": "홀빈 vs 분쇄", "problem": "분쇄품만 사는 습관",
        "crit": ["100g당 단가", "로스팅·소비기한 표기", "분쇄 여부 표기"],
        "cuts": ["원두 봉투", "홀빈 한 줌", "그라인더에 붓기", "분쇄된 원두", "추출하는 잔", "구매 링크 안내"],
        "tags": ["원두", "미국직구", "홀빈", "로켓직구"],
    },
    {
        "id": "dk08", "cat": "커피·스낵", "origin": "일본", "name": "칼디 포션 커피 무설탕 10개입x2봉, 18g",
        "search": "칼디 포션 커피", "band": "1만 3천원대", "price": "13,570원(39% · 정가 22,450원)",
        "link": "https://link.coupang.com/a/jowcuTqN2a",
        "why": "개별 포션은 1잔당 단가로 바로 환산돼서 '회사 커피값' 비교 콘텐츠가 잘 읽힙니다. 무설탕이라 성분 표기 비교도 함께 다룰 수 있습니다.",
        "hook": "하루 한 잔 커피값, 포션으로 계산하면 얼마일까요?",
        "short": "1잔당 얼마", "problem": "커피값이 새는 지출",
        "crit": ["1포(1잔)당 단가", "성분 표기(설탕 유무)", "소비기한"],
        "cuts": ["포션 1개 뜯기", "컵에 붓기", "물 붓기", "젓기", "완성된 한 잔", "구매 링크 안내"],
        "tags": ["커피", "일본직구", "포션커피", "로켓직구"],
    },
    {
        "id": "dk09", "cat": "건강·영양제", "origin": "미국", "name": "센트룸 실버 우먼 50+ 멀티비타민, 200정",
        "search": "센트룸 실버 우먼", "band": "3만원대", "price": "31,310원(5% · 정가 32,960원)",
        "link": "https://link.coupang.com/a/jokCxZAIii", "posted": True,
        "why": "미국 직구 영양제는 국내 정가와 차이가 커서 '정당 단가'로 비교하는 콘텐츠가 잘 읽힙니다. 200정 대용량이라 단가 차이가 눈에 보입니다.",
        "hook": "영양제, 1정당 얼마인지로 보면 판이 바뀝니다",
        "short": "1정당 단가", "problem": "비교 없이 사는 영양제",
        "crit": ["1정당 단가(총 가격÷총 정수)", "1일 섭취량 표기", "소비기한·보관 조건"],
        "cuts": ["영양제 통 쌓인 선반", "라벨 1일 섭취량 확인", "한 통에 든 정수 세기", "계산기 두드리기", "정리된 통", "구매 링크 안내"],
        "tags": ["영양제", "미국직구", "단가비교", "로켓직구"],
        "note": "건강 관련 표현은 상품 페이지 표기를 넘지 않습니다 — '효과'가 아니라 '단가·섭취량 표기'만 다룹니다.",
    },
    {
        "id": "dk10", "cat": "건강·영양제", "origin": "미국", "name": "닥터스베스트 비타민 D3 5000 IU 소프트젤, 360정",
        "search": "닥터스베스트 비타민D", "band": "1만 3천원대", "price": "13,440원(44% · 정가 24,130원)",
        "link": "https://link.coupang.com/a/joweW2B1tl",
        "why": "미국 직구 비타민은 같은 이름으로 함량이 여러 단계로 팔립니다. 1정당 단가와 하루 섭취량을 같이 계산하면 비교가 쉬워집니다.",
        "hook": "같은 비타민D, 함량 단계가 다르면 뭘 봐야 할까요",
        "short": "함량 단계", "problem": "함량 안 보고 고르기",
        "crit": ["1정 함량(IU)과 1일 섭취량 표기", "1정당 단가", "소비기한"],
        "cuts": ["라벨 함량 클로즈업", "정 하나 꺼내기", "물 한 컵", "통 뚜껑 닫기", "정리함 보관", "구매 링크 안내"],
        "tags": ["비타민D", "미국직구", "함량비교", "로켓직구"],
        "note": "함량·섭취 기준은 제품 라벨과 식약처 안내로만 언급하고, 복용 권유로 읽힐 표현은 쓰지 않습니다.",
    },
    {
        "id": "dk11", "cat": "건강·영양제", "origin": "미국", "name": "솔가 마그네슘 비타민 B6 포함 타블렛, 100정",
        "search": "솔가 마그네슘", "band": "9천원대", "price": "9,670원(18% · 정가 11,800원)",
        "link": "https://link.coupang.com/a/jowhxDDvKS",
        "why": "마그네슘은 1정당 단가 차이가 크게 벌어지는 품목입니다. B6처럼 함께 든 성분을 표기대로 비교하는 기준형 콘텐츠가 잘 맞습니다.",
        "hook": "마그네슘 100정, 1정당 얼마까지가 적정선일까요",
        "short": "1정당 단가", "problem": "총 가격만 보고 고르기",
        "crit": ["1정당 단가", "1일 섭취 정수 표기", "함께 든 성분(B6) 표기"],
        "cuts": ["통과 라벨", "1일 섭취량 확인", "정 세기", "물 한 컵", "보관함", "구매 링크 안내"],
        "tags": ["마그네슘", "미국직구", "단가비교", "로켓직구"],
        "note": "효능 표현 없이 함량·섭취량 표기만 다룹니다.",
    },
    {
        "id": "dk12", "cat": "뷰티·바디", "origin": "미국", "name": "바세린인텐시브케어 코코아 래디언트 바디로션, 600ml",
        "search": "바세린 코코아 래디언트", "band": "8천원대", "price": "8,960원(50% · 정가 17,970원)",
        "link": "https://link.coupang.com/a/jowjQcOodU",
        "why": "대용량 바디로션은 100ml당 단가로 비교할 때 차이가 가장 선명합니다. 600ml 한 통이면 '한 달에 얼마' 계산까지 이어집니다.",
        "hook": "600ml 로션, 100ml당 얼마인지 계산해 보셨나요?",
        "short": "100ml당 단가", "problem": "용량 안 보고 고르는 로션",
        "crit": ["100ml당 단가", "향·성분 표기", "펌프형·용량 표기"],
        "cuts": ["병 옆모습", "펌프 누르기", "손에 덜어 바르기", "라벨 성분 확인", "선반에 정리", "구매 링크 안내"],
        "tags": ["바디로션", "미국직구", "단가비교", "로켓직구"],
    },
    {
        "id": "dk13", "cat": "뷰티·바디", "origin": "일본", "name": "하다라보 고쿠쥰 히알루론액, 170ml",
        "search": "하다라보 고쿠쥰", "band": "8천원대", "price": "8,400원(19% · 정가 10,380원)",
        "link": "https://link.coupang.com/a/jowk3O0t2G",
        "why": "일본 스킨케어는 '한 병에 몇 번 쓸 수 있는지'로 비교하는 콘텐츠가 강합니다. 170ml면 1회 사용량 기준 계산이 바로 됩니다.",
        "hook": "히알루론액 170ml, 한 병에 며칠 쓸까요?",
        "short": "며칠 쓰나", "problem": "용량 안 보고 사는 스킨",
        "crit": ["총 용량과 1회 사용량 표기", "전성분 표기", "펌프형·용량"],
        "cuts": ["병 앞면", "펌프로 덜기", "손바닥 위 제형", "얼굴에 두드리기", "뚜껑 닫기", "구매 링크 안내"],
        "tags": ["스킨케어", "일본직구", "히알루론", "로켓직구"],
    },
    {
        "id": "dk14", "cat": "커피·스낵", "origin": "미국", "name": "리세스 피넛 버터 컵 밀크 초콜릿, 297g",
        "search": "리세스 피넛버터", "band": "1만 4천원대", "price": "14,560원(5% · 정가 15,330원)",
        "link": "https://link.coupang.com/a/jowmsPPwFE",
        "why": "미국 초콜릿은 100g당 단가로 비교하면 국내 판매분과 차이가 드러납니다. 297g 대용량이라 계산이 단순합니다.",
        "hook": "리세스 297g, 100g당 얼마인지 아세요?",
        "short": "100g당 얼마", "problem": "봉지만 보고 고르기",
        "crit": ["100g당 단가", "원재료·알레르기 표기", "소비기한"],
        "cuts": ["봉투 앞면", "한 개 꺼내기", "단면 보여주기", "접시에 담기", "봉투 접어 보관", "구매 링크 안내"],
        "tags": ["초콜릿", "미국직구", "단가비교", "로켓직구"],
    },
    {
        "id": "dk15", "cat": "커피·스낵", "origin": "일본", "name": "일본과자 메이지 초콜릿 카카오 72% 대용량팩, 225g",
        "search": "메이지 카카오 72", "band": "1만 4천원대", "price": "14,630원(20% · 정가 18,290원)",
        "link": "https://link.coupang.com/a/jowoUy4RW0",
        "why": "카카오 함량이 다른 초콜릿은 맛보다 '함량 표기' 비교가 검색에 강합니다. 225g 대용량은 100g당 단가 계산이 바로 됩니다.",
        "hook": "카카오 72%, 숫자가 높으면 무조건 좋을까요?",
        "short": "72%의 의미", "problem": "함량 숫자만 보는 초콜릿",
        "crit": ["카카오 함량 표기", "100g당 단가", "원재료·알레르기 표기"],
        "cuts": ["포장 앞면", "한 조각 부러뜨리기", "단면 클로즈업", "접시에 담기", "포장 밀봉", "구매 링크 안내"],
        "tags": ["초콜릿", "일본직구", "카카오", "로켓직구"],
    },
    {
        "id": "dk16", "cat": "커피·스낵", "origin": "일본", "name": "일본롯데 초코파이 진한 말차 9개입, 279g",
        "search": "롯데 초코파이 말차", "band": "9천원대", "price": "9,310원(30% · 정가 13,300원)",
        "link": "https://link.coupang.com/a/jowyxPnkJw",
        "why": "같은 초코파이도 일본 판은 맛과 개수·중량이 달라서 1개당 단가로 비교하면 차이가 보입니다. 9개입이라 계산이 쉽습니다.",
        "hook": "일본 초코파이 9개입, 1개당 얼마인지 계산해 봤습니다",
        "short": "1개당 얼마", "problem": "국내 판과 비교 안 하기",
        "crit": ["1개당 단가(총 가격÷개수)", "총 중량과 개수 표기", "소비기한"],
        "cuts": ["박스 앞면", "한 개 꺼내기", "반으로 가르기", "접시에 담기", "박스 보관", "구매 링크 안내"],
        "tags": ["초코파이", "일본직구", "말차", "로켓직구"],
    },
    {
        "id": "dk17", "cat": "문구·사무", "origin": "일본", "name": "제트스트림 4&1 볼펜 0.5mm, 나이트 블루, 2개",
        "search": "제트스트림 4&1", "band": "1만 3천원대", "price": "13,580원(34% · 정가 20,710원)",
        "link": "https://link.coupang.com/a/jowuXQpiua",
        "why": "4색+샤프 멀티펜은 리필 심 가격까지 포함해야 실제 비용이 보입니다. 2개 구성이라 1자루당 단가로 비교하기 좋습니다.",
        "hook": "멀티펜 2자루, 1자루당 얼마인지 계산해 보셨나요?",
        "short": "1자루당 얼마", "problem": "리필값 빼고 고르기",
        "crit": ["1자루당 단가", "리필 심 규격 표기", "심 두께 표기"],
        "cuts": ["펜 두 자루", "심 교체 장면", "노트에 필기", "색 바꿔 쓰기", "펜 케이스 보관", "구매 링크 안내"],
        "tags": ["볼펜", "일본직구", "멀티펜", "로켓직구"],
    },
    {
        "id": "dk18", "cat": "문구·사무", "origin": "일본", "name": "파이롯트 키레나 형광펜 5색 세트, 베이직",
        "search": "파이롯트 키레나", "band": "6천원대", "price": "6,190원(40% · 정가 10,330원)",
        "link": "https://link.coupang.com/a/jowwrEbC7o",
        "why": "형광펜은 5색 세트와 낱개 구매의 단가 차이가 커서 비교 콘텐츠가 잘 읽힙니다. 세트는 1색당 단가로 환산하면 바로 보입니다.",
        "hook": "형광펜 5색 세트, 낱개로 사면 얼마나 더 들까요?",
        "short": "1색당 단가", "problem": "낱개로 사 모으는 형광펜",
        "crit": ["1색당 단가(세트 가격÷5)", "잉크 타입·건조 속도 표기", "펜촉 모양 표기"],
        "cuts": ["세트 케이스", "5색 늘어놓기", "노트에 긋기", "손에 쥐기", "케이스에 정리", "구매 링크 안내"],
        "tags": ["형광펜", "일본직구", "문구", "로켓직구"],
    },
]

# ② 해외 K-상품 트랙 — 한국→해외 실제 배송. 브랜드명을 단정하지 않고 '상품 유형'으로 쓰고,
#    판매처·제휴 경로를 함께 적는다(가격·재고는 그날 판매처 화면이 우선).
OK_PRODUCTS = [
    {
        "id": "ok01", "cat": "K-뷰티·스킨케어", "name": "hydrating serum (30ml)",
        "kr": "수분 세럼 30ml", "search": "korean hydrating serum",
        "why": "K-뷰티에서 가장 먼저 검색되는 카테고리이고, 30ml 소용량이라 해외 배송비 부담이 작습니다.",
        "angle": "what to check before buying a K-beauty serum",
        "crit": ["full ingredient list (not just 'key ingredients')", "volume and price per 10ml", "skin type the label targets"],
        "hook": "K-beauty serums all look the same online — check these three lines on the label.",
        "tags": ["K-beauty", "skincare", "serum", "ships worldwide"],
        "ships": "한국에서 해외로 직접 배송되는 몰(올리브영 글로벌·StyleKorean·Jolse)에서 판매",
    },
    {
        "id": "ok02", "cat": "K-뷰티·마스크팩", "name": "sheet mask set (10 sheets)",
        "kr": "마스크팩 10매 세트", "search": "korean sheet mask set",
        "why": "10매 세트는 선물·체험용으로 묶여 팔려 장바구니 금액이 커지고, 무게가 가벼워 배송비 비중이 낮습니다.",
        "angle": "how to compare a 10-sheet mask set",
        "crit": ["price per sheet", "essence volume per sheet (ml)", "expiry date printed on the box"],
        "hook": "A 10-sheet mask set can cost twice as much per sheet as the one next to it. Here is the math.",
        "tags": ["K-beauty", "sheet mask", "skincare set"],
        "ships": "한국에서 해외로 직접 배송되는 몰에서 판매",
    },
    {
        "id": "ok03", "cat": "K-뷰티·선케어", "name": "sunscreen SPF50+ PA++++",
        "kr": "선크림 SPF50+", "search": "korean sunscreen SPF50",
        "why": "K-선케어는 해외에서 재구매가 많은 품목이고, SPF·PA 표기와 용량 비교로 정보형 콘텐츠를 만들기 좋습니다.",
        "angle": "reading a Korean sunscreen label",
        "crit": ["SPF and PA grading printed on the tube", "volume (ml) and price per ml", "white cast / finish described by the brand"],
        "hook": "SPF50+ on the tube is not the whole story. Check the PA grade and the ml.",
        "tags": ["K-beauty", "sunscreen", "SPF50"],
        "ships": "한국에서 해외로 직접 배송되는 몰에서 판매",
    },
    {
        "id": "ok04", "cat": "K-뷰티·클렌징", "name": "low-pH cleanser (150ml)",
        "kr": "약산성 클렌저 150ml", "search": "korean low pH cleanser",
        "why": "약산성 클렌저는 성분표를 비교하는 콘텐츠가 해외 뷰티 커뮤니티에서 잘 읽힙니다.",
        "angle": "what 'low pH' actually means on a label",
        "crit": ["pH range stated by the brand", "surfactant type in the ingredient list", "price per 100ml"],
        "hook": "'Low pH' is printed on almost every Korean cleanser now. Here is how to check it.",
        "tags": ["K-beauty", "cleanser", "skincare"],
        "ships": "한국에서 해외로 직접 배송되는 몰에서 판매",
    },
    {
        "id": "ok05", "cat": "K-푸드", "name": "ramyun & snack bundle",
        "kr": "라면·스낵 묶음", "search": "korean ramyun bundle",
        "why": "K-푸드는 무게가 무거워 배송비 비중이 크고, 그래서 '총 중량 대비 가격' 비교가 구매 판단에 바로 쓰입니다.",
        "angle": "how shipping weight changes the price of a K-food bundle",
        "crit": ["total weight (g) and number of packs", "shipping cost and free-shipping threshold", "expiry date and customs limits"],
        "hook": "Two ramyun bundles, same price online — one weighs twice as much. Shipping decides the rest.",
        "tags": ["K-food", "ramyun", "snacks"],
        "ships": "해외 배송을 표기한 K-푸드몰에서 판매 — 주문 전 배송 가능 국가·통관 한도 확인",
    },
    {
        "id": "ok06", "cat": "K-리빙", "name": "kitchen & stationery set",
        "kr": "주방·문구 세트", "search": "korean kitchen stationery set",
        "why": "K-리빙 소품은 단가가 낮아 충동 구매가 나고, 사진이 예뻐 핀터레스트·인스타그램 저장이 잘 됩니다.",
        "angle": "small K-living items worth the shipping",
        "crit": ["shipping weight and box size", "material and dishwasher-safe marking", "whether the store ships to your country"],
        "hook": "The cheapest K-living item online can double in price once shipping is added. Check weight first.",
        "tags": ["K-living", "kitchen", "stationery"],
        "ships": "해외 배송을 표기한 K-리빙몰에서 판매 — 주문 전 배송 가능 국가 확인",
    },
]

# 해외 트랙 제휴 경로 — 2026-12-11 각 사 페이지에서 확인한 표기만 적는다.
GLOBAL_AFFILIATES = [
    ("OLIVE YOUNG Global Affiliate", "global.oliveyoung.com/influencer", "5~13%(매출 구간별)",
     "$20 이상 PayPal, 월 1회, 쿠키 30일", "약관에 '한국 PayPal 계정으로는 수취 불가' 명시 → 해외 PayPal 계정 필요"),
    ("O.Y Creators (Creatable)", "global.oliveyoung.com/event/planning?plndpNo=3153", "3~11%(등급·신규/재구매)",
     "Creatable 대시보드에서 은행계좌 또는 PayPal", "신청 심사제 · 기존 어필리에이트와 정산 체계 별도"),
    ("Jolse (Awin)", "ui.awin.com/merchant-profile/90337", "7%",
     "Awin 경유 정산", "Awin 퍼블리셔 가입·심사 필요"),
    ("StyleKorean", "stylekorean.com/affiliate", "최대 12%(등급별, 신규 5.5~6%)",
     "자체 대시보드", "링크+코드 조합 시 10.5~12%"),
    ("Coréelle (Refersion)", "coreelle.refersion.com", "10~15%",
     "PayPal, 매월 말일 다음 영업일", "쿠키 30일"),
    ("Theglowk", "theglowk.com/pages/affiliate-program", "최대 15%(신규·특별 15%, 기본 10%)",
     "월 정산(PayPal 또는 계좌)", "쿠키 90일"),
    ("BuyBeautyKorea", "buybeautykorea.com/pages/affiliate-program", "10~15%($300 이상 15%)",
     "PayPal $50 이상", "자기 주문도 커미션 인정"),
]


def _dk_pick(slot: int, n: int) -> list:
    """국내 직구 트랙 — 회차마다 다른 로켓직구 상품 n개(재현 가능)."""
    k = len(DK_PRODUCTS)
    start = slot % k
    return [DK_PRODUCTS[(start + i) % k] for i in range(n)]


def _ok_pick(slot: int, n: int) -> list:
    """해외 K-상품 트랙 — 회차마다 다른 상품 n개(재현 가능).

    3겹을 돌 때 겹마다 두 칸씩 밀어, 같은 회차 안에서 같은 상품이 두 번 나오지 않게 한다.
    """
    k = len(OK_PRODUCTS)
    start = slot % k
    return [OK_PRODUCTS[(start + i) % k] for i in range(n)]


def _cu_tags(p: dict, extra: list | None = None) -> str:
    base = list(p.get("tags", [])) + (extra or []) + ["쿠팡파트너스", "제휴", "추천템"]
    seen, out = set(), []
    for t in base:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return " ".join("#" + t.replace(" ", "") for t in out[:12])


def _en_tags(p: dict, extra: list | None = None) -> str:
    base = list(p.get("tags", [])) + (extra or []) + ["ad", "affiliate", "Kbeauty"]
    seen, out = set(), []
    for t in base:
        key = t.lower().replace(" ", "")
        if key not in seen:
            seen.add(key)
            out.append("#" + key)
    return " ".join(out[:12])


def _dk_link_line(p: dict) -> str:
    if p.get("link"):
        tail = ("\n리틀리 페이지 맨 위 '✈️ 로켓직구 인기 상품' 블록에 같은 링크가 올라가 있습니다."
                if p.get("posted") else
                "\n리틀리 '✈️ 로켓직구 인기 상품' 블록에 올릴 때 이 링크를 그대로 씁니다.")
        return ("**단축 링크(2026-12-11 발급)** " + p["link"] + tail)
    return ("**링크 발급** " + CU_LINK_PAGE + " → 상품 검색 → `" + p["search"] + "` → "
            "'coupang global' 필터 켜기 → 링크 생성.\n"
            "예시 단축 링크(형식 참고): " + CU_EXAMPLE_LINK)


def _cu_funnel(p: dict) -> str:
    """구매 동선 — 카드가 '텍스트'로 끝나지 않고 실제 클릭까지 이어지는 순서를 박아 둔다.

    2026-12-13 대표 지시: "쿠팡 트랙이 단순 텍스트가 아니라 리틀리/구매 동선 + 후킹 첫 문장이 들어가
    실제 클릭이 나오도록". 인스타·틱톡 본문 링크는 눌리지 않으므로 '프로필→리틀리→상품→쿠팡' 한 줄 동선을
    모든 국내 트랙 카드에 같은 문구로 남긴다(채널마다 말이 달라지면 사람이 헷갈린다).
    """
    link = p.get("link") or CU_EXAMPLE_LINK
    return (
        "\n\n**구매 동선(클릭이 나는 순서)**\n"
        f"1. 인스타 {DK_HANDLE['insta']} · 틱톡 {DK_HANDLE['tiktok']} 프로필 → 링크 `{CU_LITTLY}` "
        "(본문·설명란 링크는 눌리지 않습니다)\n"
        "2. 리틀리 맨 위 '✈️ 로켓직구 인기 상품' 블록에서 이 상품 카드 찾기\n"
        f"3. 카드 클릭 → 쿠팡 상품 페이지 (이 상품 단축 링크 `{link}`)\n"
        "4. 릴스·틱톡은 고정 댓글 1개, 스토리는 링크 스티커로 같은 주소\n"
        "**첫 2초**에 숫자 하나(1개당·100g당 단가 또는 할인율)를 말하고, 마지막 2초에 "
        "'리틀리에 정리해뒀습니다'로 닫습니다. 클릭 0이면 상품을 바꾸지 말고 이 두 문장을 먼저 바꿉니다."
        + aff_link_pair(link)
    )


def _cu_footer(mention_rocket: bool = True) -> str:
    ship = ("\n\n**직구 표기 원칙** 로켓직구는 배송이 며칠 걸리는지, 배송 조건(" + CU_FREE_SHIP_LINE +
            ")이 무엇인지 영상·본문에 함께 적습니다. 해외 배송 상품이라 교환·반품 조건도 상품 페이지 표기를 그대로 옮깁니다.") \
        if mention_rocket else ""
    return ("\n\n**필수 고지(자동 삽입)**\n> " + CU_DISCLOSURE +
            ship +
            "\n\n**지키는 선** 직접 써 보지 않은 것을 '써 봤다'고 쓰지 않습니다. 대본·카피는 '무엇을 해결하는지'와 "
            "'고르는 기준'으로 만들고, 경험 한 줄은 비워 둡니다. 효과·성능은 상품 페이지 표기를 넘어 단정하지 않고, "
            "가격·할인은 '" + CU_PRICE_DATE + "'으로만 적습니다.") + deals_hub_block()


def _cu_gl_footer() -> str:
    return ("\n\n**필수 고지(자동 삽입, 영어)**\n> " + CU_DISCLOSURE_EN +
            "\n\n**지키는 선** Do not describe an item as tested unless it was. Write about what to check "
            "(label lines, price per unit, shipping weight), not about results. Prices and stock come from the "
            "store page on the day of posting, so always add 'as of <date>' and 'check the product page'.") \
        + aff_link_pair(DEALS_HUB, en=True) + deals_hub_block(en=True)


# ── 국내 직구 트랙 ① 릴스 20초 대본 ─────────────────────────────────────────
def _cu_kr_reels_body(p: dict, slot: int) -> str:
    subs = [p["short"], p["problem"], p["crit"][0], p["crit"][1], p["crit"][2], CU_DISCLOSURE_SHORT]
    sounds = ["효과음 1개", "잔잔한 배경", "배경 유지", "손소리", "한 단계 올림", "자막만"]
    rows = list(zip(["0~2초", "2~6초", "6~11초", "11~16초", "16~19초", "19~20초"], p["cuts"], subs, sounds))
    table = "| 초 | 화면(무엇을 찍나) | 자막 | 소리 |\n|---|---|---|---|\n" + "\n".join(
        f"| {a} | {b} | {c} | {d} |" for a, b, c, d in rows)
    shots = "\n".join(f"- 컷 {i + 1} · {c}" for i, c in enumerate(p["cuts"]))
    price_line = p.get("price", "")
    note = p.get("note")
    extra = ("\n\n**주의** " + note) if note else ""
    return (
        f"**첫 문장(후킹)** {p['hook']}\n"
        "**이 문장을 첫 2초 자막·첫 줄에 그대로 씁니다(다른 문장으로 시작하면 넘기면 지나갑니다).**\n"
        "**트랙** ① 국내 직구 — 해외→한국 배송(로켓직구)\n"
        f"**상품** {p['name']} · **원산지** {p['origin']} · **분야** {p['cat']}\n"
        f"**오늘 가격** {price_line} · **검색어** `{p['search']}`\n\n"
        f"**왜 이 상품인가** {p['why']}\n\n"
        f"**릴스 20초 대본**\n\n{table}\n\n"
        f"**장면 컷 6개**\n{shots}\n\n"
        "**연출 지시(찍기 전 1분 — 창작 최상 기준)**\n"
        "- 0~2초: 제품을 손에 쥔 **클로즈업 + 측광(창가 자연광)**. 자막은 질문 한 줄, 소리는 무음 0.5초 뒤 현장음.\n"
        "- 3~11초: 컷마다 **와이드 → 미디엄 → 클로즈업**으로 화면 크기를 바꿉니다(같은 화면이 4초를 넘기면 이탈).\n"
        "- 12~18초: **증거 컷** — 단가·용량·개수를 손으로 가리키며 숫자 하나만 크게.\n"
        "- 색보정: 따뜻한 톤(5600K) · 채도 -5 · 그림자 살리기. 밝기만 올리면 싸구려로 보입니다.\n"
        "- 감정선: **불편(지금 쓰는 것의 번거로움) → 발견(대안) → 증거(숫자) → 여운(한 문장)**. 마지막 0.5초는 자막 없이 빈 화면.\n\n"
        "**찍는 법(촬영 없이 15분)**\n"
        "1. 집에 있는 같은 종류 제품을 흰 벽 앞에서 찍습니다(직접 촬영분만 사용).\n"
        "2. 컷마다 3초 고정 촬영 → 잘라 붙이면 20초. 세로 9:16.\n"
        "3. 자막은 화면 가운데, 한 줄 12자 이내. 첫 2초에 질문을 넣어야 넘깁니다.\n"
        "4. 제품 카드 컷에 **가격·배송 조건**을 자막으로 넣습니다: `" + price_line + "` / `" + CU_FREE_SHIP_LINE + "`\n"
        f"5. 마지막 2초에 '{CU_DISCLOSURE_SHORT}' 자막.\n"
        "6. 이 상품을 직접 써 보지 않았다면 '써 봤다'는 말 없이 '고르는 기준' 릴스로 만듭니다.\n\n"
        "**올리는 순서** 리틀리 블록 갱신 → 인스타 릴스 → 틱톡 부계정에 같은 9:16 재업로드 → "
        "유튜브 숏츠(선택) → 스토리 링크 스티커 → 하이라이트 '구매링크'.\n\n"
        + _dk_link_line(p) + _cu_funnel(p) + extra + _cu_footer()
    )


# ── 국내 직구 트랙 ② 5채널 복붙 세트 ────────────────────────────────────────
def _cu_kr_channels_body(p: dict, slot: int) -> str:
    c0, c1, c2 = p["crit"]
    name, band = p["name"], p["band"]
    origin = p["origin"]
    price = p.get("price", "오늘 가격 확인")
    naver = (
        f"**제목 후보 3**\n"
        f"1. {name} 직구 전에 보는 3가지 — {origin} 직구 {p['cat']}\n"
        f"2. {band}로 끝내는 {p['cat']} 직구, 단가로 비교하는 법\n"
        f"3. {p['hook']}\n\n"
        "**본문 구조(1,800자 이상)**\n"
        f"1) 도입: 왜 {origin} 직구 {p['cat']}을 찾는지 한 문단\n"
        "2) 고르는 기준 3가지 + 비교 표\n"
        f"   | 기준 | 확인할 점 |\n   |---|---|\n   | {c0} | 상품 페이지 표기 |\n"
        f"   | {c1} | 후기에서 반복 언급되는지 |\n   | {c2} | 직접 계산해 본 값 |\n"
        f"3) 오늘 가격: {price} ({CU_PRICE_DATE}, 가격은 바뀔 수 있음)\n"
        f"4) 배송·반품: 로켓직구 배송 조건: {CU_FREE_SHIP_LINE}, 도착 예정일 화면 표기 그대로\n"
        "5) 정리 + 리틀리 링크\n\n"
        "**고지 위치** 첫 화면(제목 아래) 한 번, 링크 바로 위 한 번 더.\n\n"
        f"{CU_DISCLOSURE}"
    )
    tistory = (
        f"**제목** {name}, {origin} 직구라서 싼 걸까 — 단가로 따져봤습니다\n\n"
        "**구성**\n"
        "· 표 1: 국내 동종 제품 vs 이 상품의 1회 사용당 단가\n"
        f"· 표 2: 고르는 기준 3가지({c0} / {c1} / {c2}) 체크리스트\n"
        "· 본문: 계산 과정을 숫자로 남기기(총 가격÷총량)\n"
        "· 마무리: 배송 기간·무료배송 기준·교환 조건\n\n"
        f"**링크** 글 상단 1회, 본문 끝 1회. 고지: {CU_DISCLOSURE}"
    )
    pin = (
        "**핀 3장(세로 1000×1500)**\n"
        f"1. 표지: `{p['short']}` 큰 글씨 + 제품 실루엣(직접 촬영·직접 그린 그래픽만)\n"
        f"2. 기준 카드: 기준 3가지({c0}·{c1}·{c2}) 목록\n"
        f"3. 가격 카드: `{price}` + `{CU_FREE_SHIP_LINE}`\n\n"
        "**설명란** 위 3장을 한 문단으로 + 리틀리 링크 + 고지 문구. 핀 제목은 검색어(`"
        + p["search"] + "`)를 그대로 넣습니다."
    )
    insta = (
        f"{p['hook']}\n\n"
        f"{name} — {origin} 직구로 들어오는 {p['cat']}입니다.\n"
        "고를 때 보는 기준은 세 가지예요.\n"
        f"· {c0}\n· {c1}\n· {c2}\n\n"
        "직접 써 본 한 줄은 여기에 채우세요: (            )\n\n"
        f"오늘 가격 {price} ({CU_PRICE_DATE}, 바뀔 수 있어요)\n"
        f"배송은 로켓직구 기준 무료배송 {CU_FREE_SHIP_LINE}.\n"
        "링크는 프로필(리틀리)에 모아뒀습니다.\n\n"
        f"{CU_DISCLOSURE}\n\n"
        f"{_cu_tags(p, ['직구', '직구추천'])}\n"
        f"프로필: {DK_HANDLE['insta']} · 링크: {CU_LITTLY}"
    )
    tiktok = (
        f"{p['hook']} {origin} 직구 {p['cat']} 고르는 기준 3가지 👇\n\n"
        f"1. {c0}\n2. {c1}\n3. {c2}\n\n"
        f"{price} · 무료배송 {CU_FREE_SHIP_LINE}\n"
        "링크는 프로필에 있어요.\n\n"
        f"{CU_DISCLOSURE}\n"
        f"(영상 자막에도 '{CU_DISCLOSURE_SHORT}' 한 줄)\n\n"
        f"{_cu_tags(p, ['틱톡', '직구템'])}\n"
        f"프로필: {DK_HANDLE['tiktok']} · 링크: {CU_LITTLY}"
    )
    return (
        f"**첫 문장(후킹)** {p['hook']}\n"
        "**트랙** ① 국내 직구 — 국내 채널 5종 복붙 세트(한국어)\n"
        f"**상품** {p['name']} · **검색어** `{p['search']}`\n\n"
        "**① 네이버 블로그**\n" + naver + "\n\n"
        "**② 티스토리**\n" + tistory + "\n\n"
        "**③ 핀터레스트**\n" + pin + "\n\n"
        f"**④ 인스타그램(릴스 본문) — {DK_HANDLE['insta']}**\n```\n" + insta + "\n```\n"
        f"가이드: {DK_URL['insta']} 에 올립니다. 본문 링크는 눌리지 않습니다 → 프로필 링크·스토리 스티커로 보냅니다.\n\n"
        f"**⑤ 틱톡(부계정) — {DK_HANDLE['tiktok']}**\n```\n" + tiktok + "\n```\n"
        f"가이드: {DK_URL['tiktok']} 에 같은 9:16 영상을 재업로드합니다. 설명란 링크는 클릭되지 않으니 프로필 링크를 씁니다.\n\n"
        "**업로드 순서** 네이버 블로그(색인 먼저) → 티스토리 → 인스타 릴스 → 틱톡 → 핀터레스트(3장). "
        "같은 문장을 그대로 붙이지 말고 채널별 세트를 각각 씁니다.\n\n"
        + _dk_link_line(p) + _cu_funnel(p) + _cu_footer()
    )


# ── 국내 직구 트랙 ③ 링크 동선·파트너스 채널 등록 ──────────────────────────
def _cu_kr_flow_body(p: dict, slot: int) -> str:
    return (
        "**트랙** ① 국내 직구 — 링크 동선과 파트너스 채널 등록\n"
        f"**이번 회차 기준 상품** {p['name']} (`{p['search']}`)\n"
        + _dk_link_line(p) + "\n\n"
        "**리틀리 페이지 동선(`" + CU_LITTLY + "`)**\n"
        "| 위치 | 내용 | 규칙 |\n|---|---|---|\n"
        "| 맨 위 소개문 | '해외에서 오는 로켓직구 아이템 중 쓸 만한 것만 골라 소개합니다' + 고지 문구 | 문구는 항상 노출 |\n"
        "| 블록 '✈️ 로켓직구 인기 상품' | 로켓직구 3~6개(회차마다 교체) | 상품마다 '로켓직구' 태그 |\n"
        "| 고지 블록 | 공정위 문구 전문 | 지우지 않음 |\n"
        f"| SNS 아이콘 | 인스타 {DK_HANDLE['insta']} · 틱톡 {DK_HANDLE['tiktok']} · 유튜브 (2026-12-11 교체·추가 완료) | 개인 인스타·스레드·페북은 국내 트랙에서 쓰지 않음 |\n\n"
        "**새 상품 올리는 절차(3분)**\n"
        "1. " + CU_LINK_PAGE + " 에서 상품 검색 → **coupang global 필터** 켜기(로켓직구만 보기)\n"
        "2. '링크 생성' → 단축 링크 복사\n"
        "3. app.litt.ly → 그룹 링크 '링크 추가' → URL 붙이고 이미지 업로드 → 생성 (가격은 자동으로 채워짐)\n"
        "4. 대표 문구에 규격(용량·수량)을 직접 보완 → 강조 태그 '로켓직구' → 저장\n\n"
        "**파트너스 채널 등록 체크(최종승인 필수)**\n"
        f"- [ ] 내 정보 관리 → 웹사이트 목록에 **인스타 {DK_HANDLE['insta']}**·**틱톡 {DK_HANDLE['tiktok']}**·**리틀리 {CU_LITTLY}** 추가(소셜 최대 5개)\n"
        "- [ ] 기존 등록 3곳(유튜브 해피트리Music·네이버 블로그·티스토리) 상태 '추가완료' 유지\n"
        "- [ ] 각 채널 '스크린샷' 버튼 → 링크·고지 문구가 보이는 화면 업로드\n"
        "- [ ] 우측 상단 색점: 회색(기준 미달) → 노랑(심사 대기) → 초록(승인)\n"
        "- [ ] 대금 지급: 최종승인 + 직전 월 누계 1만원 이상 → **매월 15일** 결제정보 입력\n\n"
        "**주의** 개인 인스타(`ps._.1982`) 소개란의 대가성 문구는 2026-12-11 제거했습니다. "
        "국내 트랙 활동은 부계정에서 하고, 개인 계정은 일상 콘텐츠로 둡니다. "
        f"부계정 핸들: 인스타 `{DK_HANDLE['insta']}` · 틱톡 `{DK_HANDLE['tiktok']}`. "
        "등록하지 않은 채널에서 파트너스 링크를 쓰면 수익금 지급이 막힙니다(공지 #93).\n\n"
        "**주 1회 점검** 리틀리 클릭 수 · 파트너스 리포트 클릭 · 유입 채널. 클릭 0이면 상품이 아니라 첫 2초 문장을 바꿉니다."
        + _cu_footer()
    )


# ── 해외 K-상품 트랙 ① 영문 포스트 세트 ────────────────────────────────────
def _cu_gl_post_body(p: dict, slot: int) -> str:
    c0, c1, c2 = p["crit"]
    name = p["name"]
    x = (
        f"{p['hook']}\n\n"
        f"1) {c0}\n2) {c1}\n3) {c2}\n\n"
        "Ships from Korea to most countries — check your country on the store page.\n\n"
        f"{CU_DISCLOSURE_EN_SHORT}"
    )
    threads = (
        f"{p['hook']}\n\n"
        f"I keep the checklist to three lines:\n"
        f"① {c0}\n② {c1}\n③ {c2}\n\n"
        f"Items in this category ({p['kr']}) ship worldwide from Korea — the store page shows the countries "
        "and the shipping weight before you pay.\n\n"
        f"{CU_DISCLOSURE_EN}\n\n"
        f"{_en_tags(p)}"
    )
    facebook = (
        f"{p['kr']} — what to check before you order from Korea\n\n"
        f"{p['why']}\n\n"
        "Three lines on the label decide most of it:\n"
        f"1. {c0}\n2. {c1}\n3. {c2}\n\n"
        "Shipping: sold by stores that ship from Korea to overseas addresses — open the store page, "
        "select your country, and the site shows the shipping cost and weight limit before checkout. "
        "Customs thresholds differ by country; the store page and your local customs office are the source.\n\n"
        f"{CU_DISCLOSURE_EN}"
    )
    blog = (
        "**Title options**\n"
        f"1. {name}: three label lines to check before you buy\n"
        f"2. Buying {p['kr']} from Korea — what shipping weight does to the price\n"
        f"3. {p['hook']}\n\n"
        "**Structure (900+ words)**\n"
        f"1) Why people outside Korea look for {p['kr']}\n"
        "2) A table: what to check | where it is printed | why it matters\n"
        f"   | {c0} | ingredient/label panel | often the only comparable number |\n"
        f"   | {c1} | volume + price | gives price per 10ml / per sheet |\n"
        f"   | {c2} | product page | decides whether it fits your routine |\n"
        "3) Shipping and customs: what the store page states, what it does not\n"
        "4) Where to buy: the stores that ship from Korea (affiliate link)\n"
        "5) One thing I would check again\n\n"
        "**Disclosure placement** top of the post, and again directly above the link."
    )
    return (
        "**트랙** ② 해외 K-상품 — 한국→해외 실제 배송(영문 4채널)\n"
        f"**상품 유형** {p['kr']} ({name}) · **검색어** `{p['search']}`\n"
        f"**판매 경로** {p['ships']}\n\n"
        "**① X (280자 · 링크는 첫 답글)**\n```\n" + x + "\n```\n\n"
        "**② Threads**\n```\n" + threads + "\n```\n\n"
        "**③ Facebook (Page·그룹)**\n```\n" + facebook + "\n```\n\n"
        "**④ 영문 블로그(Blogger·Medium)**\n" + blog + "\n\n"
        "**업로드 순서** 블로그 먼저(검색 색인) → X(링크는 첫 답글) → Threads → Facebook. "
        "X·Threads는 같은 문장을 그대로 쓰지 말고 길이만 다르게 다듬습니다.\n\n"
        "**사진·영상** 직접 찍은 사진이나 직접 그린 그래픽만 사용합니다. 판매처 상품컷은 링크 카드 밖에 쓰지 않습니다."
        + _cu_gl_footer()
    )


# ── 해외 K-상품 트랙 ② 제휴 경로·배송 확인 ────────────────────────────────
def _cu_gl_affiliate_body(p: dict, slot: int) -> str:
    rows = "\n".join(
        f"| {a} | {b} | {c} | {d} | {e} |" for a, b, c, d, e in GLOBAL_AFFILIATES)
    table = ("| 프로그램 | 신청 페이지 | 커미션 | 정산 | 주의 |\n|---|---|---|---|---|\n" + rows)
    return (
        "**트랙** ② 해외 K-상품 — 수익화 경로(2026-12-11 각 사 페이지 확인)\n"
        f"**이번 회차 상품** {p['kr']} (`{p['search']}`)\n\n"
        "**왜 쿠팡파트너스로는 안 되나** 쿠팡은 국내 배송만 합니다. 해외 독자에게 K-상품을 팔려면 "
        "'한국에서 해외로 배송하는' 몰의 제휴 프로그램이 필요합니다.\n\n"
        f"{table}\n\n"
        "**추천 순서**\n"
        "1. **StyleKorean·Jolse** — 가입 문턱이 낮고 K-뷰티 카탈로그가 넓습니다. 먼저 여기서 링크를 만듭니다.\n"
        "2. **O.Y Creators(Creatable)** — 올리브영 글로벌 공식 제휴. 심사제지만 은행계좌 정산이 가능합니다.\n"
        "3. **OLIVE YOUNG Global Affiliate** — 요율은 좋지만 약관상 **한국 PayPal 계정으로 수취 불가**라 "
        "해외 PayPal 계정이 없으면 보류합니다.\n"
        "4. Coréelle·Theglowk·BuyBeautyKorea — 요율이 높은 편이라 위 셋이 자리 잡은 뒤 확장용으로 씁니다.\n\n"
        "**가입 전에 정할 것**\n"
        "- [ ] 정산 받을 계정: PayPal(국가 제한 확인) / 은행계좌 / 둘 다\n"
        "- [ ] 세금: 해외 소득 신고 방식(사업소득 또는 기타소득) — 금액이 커지면 세무 확인\n"
        "- [ ] 채널: 페이스북·Threads·X·영문 블로그 중 어디를 '활동 채널'로 신고할지\n\n"
        f"**이번 상품 링크 절차** 판매처에서 상품 검색(`{p['search']}`) → 해외 배송 국가에 한국 외 국가가 "
        "찍히는지 확인 → 제휴 링크 생성 → 링크에 배송 국가·가격 확인일을 함께 적기."
        + _cu_gl_footer()
    )


# ── 해외 K-상품 트랙 ③ 배송·통관·정산 점검 ────────────────────────────────
def _cu_gl_check_body(p: dict, slot: int) -> str:
    return (
        "**트랙** ② 해외 K-상품 — 점검 카드\n"
        f"**이번 회차 상품** {p['kr']} (`{p['search']}`)\n\n"
        "**게시 전 3분 점검**\n"
        "- [ ] 판매처 페이지에서 **배송 가능 국가**에 독자 국가가 있는지 직접 선택해 확인\n"
        "- [ ] **배송 무게·부피**와 배송비, 무료배송 기준 확인(무거운 K-푸드·리빙은 여기서 단가가 뒤집힘)\n"
        "- [ ] **통관 한도**는 나라마다 다름 — 단정하지 말고 '현지 세관 기준 확인'으로 적기\n"
        "- [ ] **유효기간·보관 조건**(K-푸드·뷰티) 표기 확인\n"
        "- [ ] 반품·교환 주소가 한국인지 확인(해외 반품은 배송비가 더 큼)\n"
        "- [ ] 영어 문안에 **가격 확인일**과 'store page may change' 문장 넣기\n"
        "- [ ] 대가성 고지(영어) 본문 상단 + 링크 앞 두 번\n\n"
        "**수익 계산 예시(가정)** 트래픽 1,000명 · 클릭률 2% = 20클릭 · 전환 5% = 1건 · "
        "객단가 $40 · 커미션 7% → 회차당 약 $2.8. 채널 수와 게시 빈도를 늘리는 것이 요율 인상보다 먼저입니다.\n\n"
        "**금지** ① 써 보지 않은 제품을 '내가 써 봤다'고 쓰기 ② '피부가 좋아졌다' 같은 결과 단정 "
        "③ 통관·관세를 단정 ④ 같은 상품 링크를 여러 계정에 동시 도배(플랫폼 스팸 정책).\n\n"
        "**주간 점검** 채널별 클릭 → 전환 → 커미션. 전환이 0이면 상품이 아니라 첫 문장과 사진을 바꿉니다."
        + _cu_gl_footer()
    )


def _cu_kr_pin_body(p: dict, slot: int) -> str:
    """국내 직구 트랙 ④ 핀·숏폼 보조 세트 — 같은 상품을 '저장'과 '숏폼'으로 한 번 더 잡는 카드.

    릴스·5채널 카드와 상품이 겹치지 않게 두 번째 상품(b)으로만 만든다.
    핀은 이미지 3장, 틱톡은 같은 9:16의 2차 업로드(자막만 교체), 스토리는 링크 스티커 한 장.
    """
    c0, c1, c2 = p["crit"]
    price = p.get("price", "오늘 가격 확인")
    return (
        "**트랙** ① 국내 직구 — 핀·숏폼 보조 세트(같은 상품을 저장·재업로드로 한 번 더)\n"
        f"**상품** {p['name']} · **검색어** `{p['search']}` · **오늘 가격** {price} ({CU_PRICE_DATE})\n\n"
        "**① 핀터레스트 3장(세로 1000×1500 · 직접 촬영·직접 그린 그래픽만)**\n"
        f"- 1번(표지): 큰 글씨 `{p['short']}` + 아래 작게 `{p['origin']} 직구 {p['cat']}`\n"
        f"- 2번(체크리스트): `{c0}` / `{c1}` / `{c2}` 세 줄 + 체크박스 그림\n"
        f"- 3번(가격·배송): `{price}` / `{CU_FREE_SHIP_LINE}` — 가격은 캡처한 날짜를 이미지 안에 작게 넣습니다\n"
        f"- 핀 제목은 검색어(`{p['search']}`)를 그대로, 설명 첫 문장은 `{p['hook']}`로 시작합니다.\n"
        "- 설명란 2번째 줄에 대가성 문구: " + CU_DISCLOSURE + "\n"
        "- 링크는 리틀리 페이지(" + CU_LITTLY + ")로 연결합니다(핀에서 단축 링크 직접 노출하지 않음).\n\n"
        "**연출 지시(핀 이미지·영상 공통)**\n"
        "- 표지 컷은 **미디엄 + 아이레벨**, 배경은 단색 벽(잡동사니 0). 조명은 창가 측광 하나만.\n"
        "- 색은 따뜻한 톤으로 통일하고, 글씨는 화면 위 1/3에 크게(모바일에서 읽히게).\n"
        "- 흐름: 불편(지금 방식) → 발견(이 상품) → 증거(가격·용량 숫자) → 여운(한 문장). 3초마다 화면이 바뀝니다.\n\n"
        "**② 틱톡 2차 업로드(같은 9:16 · 자막만 교체)**\n"
        f"- 0~3초 자막: `{p['problem']}` → 3~12초: 세 기준을 한 줄씩 → 12~18초: `{price}` · 배송 조건\n"
        f"- 마지막 2초: `{CU_DISCLOSURE_SHORT}`\n"
        "- 인스타 릴스와 같은 영상을 올릴 때는 첫 자막·첫 소리를 바꿉니다(같은 파일 그대로 재업로드는 도달이 줄어듭니다).\n\n"
        "**③ 인스타 스토리·하이라이트**\n"
        "- 스토리 1장: 상품 사진 + ‘프로필 링크’ 스티커 → 리틀리 해당 상품 블록으로 바로 연결\n"
        "- 하이라이트 이름 ‘구매링크’는 하나만 유지하고, 상품이 바뀌면 그 안에 추가합니다(지우고 다시 만들지 않음).\n\n"
        "▸ 실행(오늘 12분)\n"
        "1. 핀 3장을 만든 뒤 20분 간격으로 하나씩 올립니다(하루 3장 상한).\n"
        "2. 틱톡은 인스타 릴스 후 최소 2시간 뒤에 올립니다.\n"
        "3. 스토리는 상품이 바뀔 때만 1장, 하이라이트는 그대로 둡니다.\n\n"
        "▸ 점검\n"
        "- 핀 저장수 vs 클릭수: 저장만 늘고 클릭이 0이면 3번(가격) 카드의 문구를 바꿉니다.\n"
        "- 게시 후 24시간 안에 파트너스 리포트 클릭을 확인합니다(리틀리 클릭과 숫자가 다를 수 있음).\n"
        + _cu_footer()
    )


def build_coupang_packs(slot: int, now: datetime | None = None, wave: int = 1) -> list:
    """쿠팡파트너스 2트랙 생산 팩 8건 — 국내 직구 4 + 해외 K-상품 4(중점 모드).

    2026-12-12 대표 지시(#30104)로 6건 → 8건. 국내는 상품 2종에 카드 4장(릴스·5채널·링크동선·핀/숏폼),
    해외는 상품 2종에 카드 4장(영문 포스트 2종·제휴 경로·배송/통관 점검)이다.
    카드마다 `quota`(채널별 하루 게시 상한)와 `focus`(중점 트랙 표시)가 붙는다.
    고지 문구(공정위 대가성 표기)와 비체험 허위후기 금지 원칙은 모든 카드에 그대로 붙는다.
    """
    now = now or datetime.now(KST)
    stamp = now.strftime('%m%d%H%M')
    base = slot + (wave - 1) * 2      # 겹마다 두 칸씩 밀어 같은 회차 안 중복 상품 제거
    a, b = _dk_pick(base, 2)
    g, h = _ok_pick(base, 2)
    specs = [
        ("국내 직구", "로켓직구 릴스", a["cat"],
         f"①국내 직구 릴스 20초 — {a['name']} ({a['origin']} 직구)",
         _cu_kr_reels_body(a, slot),
         ["국내직구", "로켓직구", "릴스", a["cat"]], 20,
         [{"label": "쿠팡 상품 링크 만들기", "url": CU_LINK_PAGE},
          {"label": "리틀리 페이지", "url": CU_LITTLY}]),
        ("국내 직구", "국내 5채널 복붙", a["cat"],
         f"①국내 직구 5채널 복붙 — {a['name']} (네이버·티스토리·핀터레스트·인스타·틱톡)",
         _cu_kr_channels_body(a, slot),
         ["국내직구", "복붙", "네이버블로그", "핀터레스트", "틱톡"], 15,
         [{"label": "리틀리 페이지", "url": CU_LITTLY}]),
        ("국내 직구", "링크 동선·채널등록", b["cat"],
         f"①국내 직구 링크 동선·파트너스 채널 등록 — {b['name']}",
         _cu_kr_flow_body(b, slot),
         ["국내직구", "리틀리", "최종승인", "채널등록"], 10,
         [{"label": "쿠팡파트너스(내 정보 관리)", "url": CU_SITE},
          {"label": "리틀리 편집", "url": "https://app.litt.ly"}]),
        ("국내 직구", "핀·숏폼 보조 세트", b["cat"],
         f"①국내 직구 핀·숏폼 보조 세트 — {b['name']} (핀터레스트 3장 + 틱톡 2차 + 스토리)",
         _cu_kr_pin_body(b, slot),
         ["국내직구", "핀터레스트", "숏폼", "스토리", b["cat"]], 12,
         [{"label": "리틀리 페이지", "url": CU_LITTLY},
          {"label": "핀터레스트", "url": "https://www.pinterest.com"}]),
        ("해외 K-상품", "K-상품 영문 포스트", g["cat"],
         f"②해외 K-상품 영문 포스트 — {g['kr']} (X·스레드·페북·영문 블로그)",
         _cu_gl_post_body(g, slot),
         ["해외K상품", "영문", "X", "스레드", "페이스북"], 15,
         [{"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"},
          {"label": "X 열기", "url": "https://x.com"}]),
        ("해외 K-상품", "제휴 경로·배송", g["cat"],
         f"②해외 K-상품 제휴 경로 — {g['kr']} (올리브영 글로벌·Jolse·StyleKorean 요율표)",
         _cu_gl_affiliate_body(g, slot),
         ["해외K상품", "제휴", "올리브영글로벌", "Jolse", "StyleKorean"], 15,
         [{"label": "StyleKorean 제휴", "url": "https://www.stylekorean.com/affiliate"},
          {"label": "OLIVE YOUNG Global 제휴", "url": "https://global.oliveyoung.com/influencer/main"}]),
        ("해외 K-상품", "배송·통관 점검", g["cat"],
         f"②해외 K-상품 배송·통관·정산 점검 — {g['kr']}",
         _cu_gl_check_body(g, slot),
         ["해외K상품", "배송", "통관", "정산"], 10,
         [{"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"}]),
        ("해외 K-상품", "K-상품 영문 포스트 2차", h["cat"],
         f"②해외 K-상품 영문 포스트(2차 상품) — {h['kr']} (X·스레드·페북)",
         _cu_gl_post_body(h, slot + 1),
         ["해외K상품", "영문", "X", "스레드", "페이스북", h["cat"]], 15,
         [{"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"},
          {"label": "Threads 열기", "url": "https://www.threads.net"}]),
    ]
    items = []
    for i, (track, kind, cat, title, body, tags, est, cta) in enumerate(specs, 1):
        items.append({
            "id": f"cu-w{wave}-{i}-{stamp}",
            "kind": kind,
            "category": "coupang",
            "track": track,
            "sub_track": cat,
            "wave": wave,
            "wave_label": WAVE_LABEL[wave - 1],
            "focus": COUPANG_FOCUS["label"],
            "priority": 1,
            "title": title,
            "body": body,
            "cta": cta,
            "tags": tags,
            "est_min": est,
            "quota": [{"channel": c, "daily": d, "gap": g_} for t, c, d, g_, _n in COUPANG_DAILY_QUOTA
                      if t == track],
            "made_at": now.isoformat(timespec="seconds"),
        })
    return items



# ── 🛍️ 해외 제휴·광고수익 무인화 파이프라인 (2026-12-12 대표 지시 #30104) ─────
# "아마존이나 외국쇼핑몰쪽 무인화도 생각좀해봐 난 중간에서 수익보는 형태든지, 판매사이트 더 많이 찾아 올려라.
#  할수있다면 광고수익도 나게 같이해주고" → 매 회차 2건을 돌려, 승인 준비 → 링크 배치 → 정산 확인 순서로 굴린다.
# 값은 2026-12-12 각 사 공식 도움말에서 확인한 것만 적었다. 못 확인한 것은 '확인 필요'로 남긴다.
AMAZON_ASSOCIATES = {
    "program": "Amazon Associates (amazon.com 미국 프로그램)",
    "signup": "https://affiliate-program.amazon.com",
    "approval": "가입 후 180일 안에 '적격 판매 3건'을 만들어야 심사한다. 그 뒤 1~2일 안에 결과 회신. 180일 내 3건을 못 채우면 신청이 철회되고 같은 ID로 복구되지 않는다.",
    "site_rule": "심사 대상 사이트는 공개 상태이고, 광고를 빼도 읽히는 독창적 글이 10편 이상, 최근(대략 60일 안) 글이어야 한다. 비공개 그룹·유료벽 안쪽은 불가.",
    "tracking": "링크 클릭 후 24시간 세션, 장바구니에 담으면 89일 안 결제까지 적립 대상. 내가 산 것은 적립 제외.",
    "pay": "월말 마감 후 약 60일 뒤 지급. 미국 프로그램 최소액은 입금 $10 / 기프트카드 $10(최대 $2,000) / 수표 $100(수표 수수료 $15).",
    "pay_kr": "국제 은행송금(Fx4Cash) 지원 국가 목록에 한국이 없다 → 한국 계좌 자동 입금은 이 목록 기준으로 안 된다. 남는 선택지는 아마존 기프트카드(최소 $10) 또는 수표(최소 $100·수수료 $15).",
    "rules": "가격·재고를 직접 적지 않는다(페이지에서 자동 표시). 링크를 이메일·PDF·오프라인에 쓰지 않는다. 'As an Amazon Associate I earn from qualifying purchases.' 고지 필수.",
    "so_what": "수익이 '현금'이 아니라 '아마존 기프트카드'로 쌓이는 구조라는 점을 먼저 알고 시작해야 한다. 현금 정산이 목적이면 K-뷰티·Awin 계열이 먼저다.",
}

# K-상품·해외몰 제휴 — 2026-12-11 각 사 페이지 + 2026-12-12 네트워크 도움말 확인분.
AFFILIATE_NETWORKS = [
    ("아마존 어소시에이트", "affiliate-program.amazon.com", "카테고리별(미국: 의류 4% · 도서 4.5% · 홈 3% · 식료품 1%)",
     "기프트카드 $10 / 수표 $100", "3건 판매 후 심사 · 한국 계좌 송금 불가", 1),
    ("StyleKorean", "stylekorean.com/affiliate", "최대 12%(등급별 · 신규 5.5~6%)",
     "자체 대시보드", "가입 문턱 낮음 · K-뷰티 카탈로그 넓음", 1),
    ("Jolse", "ui.awin.com/merchant-profile/90337", "7%", "Awin 경유",
     "Awin 퍼블리셔 심사 필요 · 쿠키 30일", 2),
    ("YesStyle", "yesstyle.com/en/affiliate-program.html", "본문 사이트 최대 10%(소셜 10% · 쿠폰 2~4%)",
     "Awin/ShareASale/Commission Factory 경유", "쿠키 30일 · 셀프레퍼럴 제외", 2),
    ("OLIVE YOUNG Global", "global.oliveyoung.com/influencer", "5~13%(매출 구간별)", "$20 이상 PayPal",
     "한국 PayPal 계정 수취 불가 명시", 3),
    ("Rakuten Advertising", "rakutenadvertising.com", "광고주별", "네트워크 정산",
     "가입 무료·세금정보(W-8BEN) 필수 · 광고주별 트래픽 기준", 3),
    ("Impact.com", "impact.com", "브랜드별", "브랜드 계약별",
     "검증된 미디어 프로퍼티 1개 필수 · 2026-12-09 신청 후 심사 대기 확인(재신청 금지·상태만 확인)", 3),
    ("PartnerStack", "partnerstack.com", "파트너 프로그램별", "Stripe/PayPal",
     "2026-12-03 신청 거절 이력 — 재신청은 실적 쌓인 뒤", 4),
]

# 추가 판매·유입·광고수익 사이트 — '지금 있는 글을 어디에 더 놓을 수 있나'.
REVENUE_SITES = [
    ("Medium", "영문 장문 재게시 + Partner Program", "1일 1건", "Stripe 정산 국가 확인 필요", "https://medium.com"),
    ("Substack", "영문 뉴스레터(재게시 + 구독자 확보)", "1일 1건", "유료화는 Stripe 국가 확인 뒤 · 제휴 링크는 공개 편에만", "https://substack.com"),
    ("Lemon8", "K-상품 사진·짧은 글로 해외 신규 유입", "1일 1건", "제휴 고지 문장을 본문 첫줄·해시태그에 #ad 병기", "https://www.lemon8-app.com"),
    ("Reddit", "서브레딧별 규정 안에서 답변·경험 공유", "1일 1개 서브레딧", "자기홍보 규정 확인 · 링크는 본문에 성격 표기", "https://www.reddit.com"),
    ("Quora", "질문에 직접 답하는 글 + 링크", "1일 1답변", "질문-답변 관련성 없으면 스팸", "https://www.quora.com"),
    ("YouTube Shorts", "세로 15~40초 K-상품·직구 팁", "채널당 1편", "수익화: 500구독자+3M 숏츠뷰(팬펀딩) · 1,000구독자+10M(광고)", "https://studio.youtube.com"),
    ("Google AdSense", "영문 블로그·티스토리 광고 수익", "배치 점검 1회", "콘텐츠·배치 정책 · 클릭 유도 금지", "https://adsense.google.com"),
    ("Pinterest", "K-상품 세로 핀 3장(제휴 고지 필수)", "1일 3장", "#ad 또는 '제휴 링크' 문장을 설명 2번째 줄에", "https://www.pinterest.com"),
]


def _aff_amazon(now: datetime) -> dict:
    A = AMAZON_ASSOCIATES
    body = "\n".join([
        "▸ 초안 — 아마존 어소시에이트는 '가입'이 아니라 '3건 판매 후 심사'다.",
        f"· 신청: {A['signup']} → 사이트·SNS 목록 등록(공개 상태 · 독창 글 10편 이상 · 최근 글).",
        f"· 승인: {A['approval']}",
        f"· 추적: {A['tracking']}",
        "",
        "▸ 실행(오늘 20분 — 0원)",
        "1. amazon.com 어소시에이트에 신청하고, 심사 사이트로 **영문 블로그(moneyarchivelab.blogspot.com)** 를 적는다.",
        "2. 블로그 글 10편이 '광고를 빼도 읽히는 글'인지 확인한다. 부족하면 이번 주 3편을 먼저 채운다(제휴 글만 10편이면 반려된다).",
        "3. 승인 전에는 링크를 만들 수 없으므로, 그동안 링크를 넣을 글 3편의 위치(첫 문단 아래·표 아래·마무리)만 정해 둔다.",
        "4. 승인 후 첫 링크는 'K-뷰티·주방 소품' 같은 실제로 사는 카테고리 1개로만 만든다.",
        "",
        "▸ 점검",
        f"· 정산: {A['pay']}",
        f"· 한국 계좌: {A['pay_kr']}",
        f"· 금지: {A['rules']}",
        f"· 판단: {A['so_what']}",
    ])
    return {
        "kind": "아마존 파이프라인",
        "track": "아마존 어소시에이트",
        "title": "아마존 어소시에이트 — 승인 조건·정산 수단 점검(한국 계좌 송금 불가 확인)",
        "body": body,
        "tags": ["아마존", "어소시에이트", "해외제휴", "정산"],
        "cta": [{"label": "Amazon Associates 신청", "url": A["signup"]},
                {"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"}],
        "est_min": 20,
    }


def _aff_amazon_place(now: datetime) -> dict:
    body = "\n".join([
        "▸ 초안 — 아마존 링크는 '글 안'에서만 산다. 이메일·PDF·오프라인은 정책 위반이다.",
        "넣을 곳 3곳(지금 있는 글 기준)",
        "① 영문 블로그: 리뷰·비교 글의 표 아래(가격 비교표 바로 다음) — 클릭이 가장 많이 나는 자리.",
        "② Pinterest: 핀 설명 2번째 줄에 제휴 문장 + 링크(핀은 '저장'이 많아 시간이 지나도 클릭이 남는다).",
        "③ Quora: 질문에 직접 답하는 답변 끝 1줄. 질문과 무관하면 달지 않는다.",
        "",
        "| 놓는 곳 | 왜 여기인가 | 하루 한도 | 하면 안 되는 것 |",
        "|---|---|---|---|",
        "| 블로그 표 아래 | 표를 보고 '가격'을 확인하려는 순간이라 클릭이 가장 자연스럽다 | 글 1편당 링크 1~2개 | 글마다 같은 링크 반복 |",
        "| 핀 설명 2번째 줄 | 핀은 저장이 오래 남아 몇 주 뒤에도 클릭이 온다 | 하루 3장 이내 | 이미지에 링크 주소를 직접 쓰기 |",
        "| Quora 답변 끝 | 검색으로 계속 유입되는 질문에 붙는다 | 하루 1답변 | 질문과 무관한 링크 |",
        "",
        "▸ 실행(오늘 15분)",
        "1. 위 3곳 중 1곳을 골라, 이미 있는 글 1편에 링크 1개만 넣는다(한 글에 링크 3개 이상 넣지 않는다).",
        "2. 링크 바로 위에 고지 1줄: “As an Amazon Associate I earn from qualifying purchases.”",
        "3. 가격·재고는 직접 쓰지 않는다 — 아마존 위젯/링크 카드가 표시하게 둔다.",
        "4. 다음 시도에서 다른 1곳으로 넘어간다(같은 날 3곳 동시 배치 금지).",
        "",
        "▸ 점검",
        "· 24시간 뒤 클릭 0이면 상품이 아니라 '첫 문단'을 바꾼다(누가 왜 사는지 먼저).",
        "· 링크가 죽었는지(상품 페이지 404) 7일마다 확인한다 — 아마존 상품은 자주 내려간다.",
        "· 같은 링크를 여러 계정에 동시에 올리지 않는다(정책 위반·계정 정지 사유).",
    ]) + deals_hub_block(en=True)
    return {
        "kind": "아마존 링크 배치",
        "track": "아마존 링크 배치",
        "title": "아마존 링크 배치 — 영문 블로그·핀터레스트·Quora 3곳 동선",
        "body": body,
        "tags": ["아마존", "링크배치", "영문블로그", "핀터레스트", "Quora"],
        "cta": [{"label": "영문 블로그 글쓰기", "url": "https://www.blogger.com"},
                {"label": "Quora", "url": "https://www.quora.com"}],
        "est_min": 15,
    }


def _aff_kbeauty(now: datetime) -> dict:
    rows = "\n".join(f"| {n} | {site} | {rate} | {pay} | {_note} |" for n, site, rate, pay, _note, _p in AFFILIATE_NETWORKS[:4])
    body = "\n".join([
        "▸ 초안 — K-뷰티 제휴는 '가입 문턱' 순서로 간다. 요율이 높은 곳부터 가면 심사에서 막힌다.",
        "| 프로그램 | 신청 페이지 | 요율 | 정산 | 메모 |",
        "|---|---|---|---|---|",
        rows,
        "",
        "▸ 실행(2026-12-12 현재 상태 — 다시 신청하지 않는다)",
        "1. StyleKorean — 신청 제출 완료(결과 14일 내 메일). 승인 전에는 링크를 쓰지 않는다.",
        "2. Awin — 신청이 반려됨(사유 미기재 · 재신청은 60일 뒤 같은 이메일). Awin 경유 Jolse·YesStyle 신청은 중단.",
        "3. Jolse — 자체 포털(afl.jolse.com)로 0원 가입·전자서명 완료(Login ID moneyarchivelab, 코드 MONEYARCHIVE10, 심사 7일). 승인 메일 오면 링크를 허브 해외 섹션에 연결한다.",
        "4. YesStyle — Webgains 퍼블리셔 신청 완료(5영업일 내 심사) → 승인되면 YesStyle 프로그램을 신청한다.",
        "5. 승인된 곳의 링크로 이번 주 영문 포스트 1편에 배송 가능 국가를 직접 선택해 확인하고, 그 화면을 근거로 남긴다.",
        "6. OLIVE YOUNG Global은 요율이 좋지만 한국 PayPal 계정 수취가 안 되므로, 해외 PayPal이 생기기 전에는 보류한다.",
        "",
        "▸ 점검",
        "· 승인 상태(신청함/심사중/승인/반려)를 카드마다 적는다 — 반려 사유가 '콘텐츠 부족'이면 글 3편을 먼저 늘린다.",
        "· 쿠키 기간(30일)이 지나면 클릭이 사라진다 → 글 발행 후 30일 안에 유입을 몰아주는 게 중요하다.",
        "· 정산 계좌는 그 프로그램이 받는 통화(원화·달러)에 맞춰 본인이 직접 등록한다(계좌 정보는 화면·문서에 쓰지 않는다).",
    ]) + deals_hub_block(en=True)
    return {
        "kind": "K-뷰티 제휴 신청",
        "track": "K-뷰티 제휴",
        "title": "K-뷰티 제휴 — 승인 현황(StyleKorean 신청·Jolse 서명·Webgains 신청, Awin 반려)과 다음 한 수",
        "body": body,
        "tags": ["K뷰티", "제휴", "StyleKorean", "Jolse", "YesStyle"],
        "cta": [{"label": "StyleKorean 제휴", "url": "https://www.stylekorean.com/affiliate"},
                {"label": "Awin 퍼블리셔", "url": "https://www.awin.com"}],
        "est_min": 30,
    }


def _aff_networks(now: datetime) -> dict:
    body = "\n".join([
        "▸ 초안 — Rakuten Advertising와 Impact.com은 '네트워크'다. 하나의 계정으로 여러 브랜드에 지원한다.",
        "· Rakuten Advertising: 가입 무료·오픈 네트워크. 가입 시 사이트 URL·월 방문자·페이지뷰·소개를 적고, 세금정보(W-8BEN)를 내야 지급된다. 브랜드마다 트래픽 기준이 따로 있다.",
        "· Impact.com: 2026-12-09에 이미 신청해 심사 대기 중이다(재신청 금지 — 계정 상태만 확인). 마켓플레이스 지원 전 '검증된 미디어 프로퍼티 1개'가 필수이고, 심사는 보통 2영업일 안팎이다.",
        "· 두 곳 모두 '트래픽이 적으면 브랜드가 자동 거절'한다 — 가입은 지금, 브랜드 지원은 글 10편 뒤가 순서다.",
        "",
        "▸ 실행(오늘 25분)",
        "1. Rakuten Advertising 퍼블리셔 가입 → 사이트: 영문 블로그. 세금정보는 W-8BEN으로 제출.",
        "2. Impact.com 가입 → 영문 블로그 소유 확인(메타 태그 또는 파일 업로드).",
        "3. 브랜드 지원은 'K-뷰티·홈리빙' 카테고리에서 트래픽 기준이 낮은 곳 2곳만. 대형 브랜드는 지금 지원하지 않는다.",
        "4. 승인 전에는 링크를 쓰지 않는다(네트워크 정책 위반 시 계정 전체가 정지된다).",
        "",
        "▸ 점검",
        "· 계정 상태(가입/검증/심사/승인)와 반려 사유를 기록한다. 반려 사유가 '트래픽'이면 3개월 뒤 재지원한다.",
        "· W-8BEN을 안 내면 수익이 쌓여도 지급이 멈춘다 — 승인 직후에 낸다.",
        "· Rakuten 브랜드가 impact.com으로 이전 중이므로, 같은 브랜드를 두 곳에서 중복 지원하지 않는다.",
    ])
    return {
        "kind": "제휴 네트워크",
        "track": "제휴 네트워크",
        "title": "Rakuten Advertising·Impact.com — 퍼블리셔 등록 준비(세금정보·프로퍼티 검증)",
        "body": body,
        "tags": ["Rakuten", "Impact", "퍼블리셔", "해외제휴"],
        "cta": [{"label": "Rakuten Advertising", "url": "https://rakutenadvertising.com"},
                {"label": "Impact.com", "url": "https://impact.com"}],
        "est_min": 25,
    }


def _aff_sites(now: datetime) -> dict:
    rows = "\n".join(f"| {n} | {d} | {daily} | {note} |" for n, d, daily, note, _u in REVENUE_SITES)
    body = "\n".join([
        "▸ 초안 — 지금 쓴 글을 '한 번 더' 파는 곳. 새로 쓰지 않고 있는 글을 옮겨 심는다.",
        "| 사이트 | 무엇을 올리나 | 하루 | 기준 |",
        "|---|---|---|---|",
        rows,
        "",
        "▸ 실행(오늘 20분)",
        "1. Medium: 영문 블로그 글 1편을 '다시 쓴' 버전으로 올린다(그대로 복사 금지). 캐노니컬 링크를 원문에 걸어 중복을 피한다.",
        "2. Reddit: 내가 실제로 아는 주제의 서브레딧 1곳에만 답변·경험 글을 쓴다. 링크는 규정이 허용할 때만 1개.",
        "3. Quora: 질문 1개에 300자 이상 답변 + 필요하면 링크 1개(질문과 직접 관련될 때만).",
        "4. YouTube Shorts: 이미 만든 9:16 직구 릴스를 15~40초로 잘라 올린다(자막은 새로).",
        "5. Substack: Medium에 올린 글을 뉴스레터로 한 번 더 보낸다(같은 날 같은 링크를 두 곳에 동시에 올리지 않는다).",
        "6. Lemon8: 상품 사진 3장 + 첫 줄 고지(#ad)로 한국 상품을 소개한다(모델·남의 사진 금지).",
        "",
        "▸ 허브 동선",
        f"· 모든 글의 링크는 통합 허브({DEALS_HUB})로 보낸다 — 국내는 리틀리, 해외는 아마존·K-뷰티.",
        "· 허브는 방문자가 직접 버튼을 누를 때만 이동한다(자동 리디렉션 없음). 대가성 고지는 허브 상·하단에 이미 있다.",
        "· 사이트마다 '링크가 클릭되는지'가 다르다 — Reddit·Quora는 링크보다 답변 품질이 먼저다(계정 정지가 가장 큰 손실).",
        "· Medium Partner Program 정산은 Stripe 기준 국가 확인이 필요하다 — 확인 전엔 수익화 신청을 하지 않는다.",
        "· YouTube 수익화 기준: 500구독자+3백만 숏츠뷰(90일) → 팬펀딩·쇼핑, 1,000구독자+1천만 뷰 → 광고. 지금은 '도달'만 본다.",
    ])
    return {
        "kind": "추가 판매 사이트",
        "track": "추가 판매 사이트",
        "title": "추가 판매·유입 사이트 — Medium·Substack·Lemon8·Reddit·Quora·Shorts 온보딩",
        "body": body,
        "tags": ["Medium", "Substack", "Lemon8", "Reddit", "Quora", "Shorts", "유입"],
        "cta": [{"label": "Medium", "url": "https://medium.com"},
                {"label": "통합 허브", "url": DEALS_HUB},
                {"label": "Reddit", "url": "https://www.reddit.com"}],
        "est_min": 20,
    }


def _aff_ads(now: datetime) -> dict:
    body = "\n".join([
        "▸ 초안 — 광고수익은 '글 수'가 아니라 '정책 준수 + 배치'에서 나온다.",
        "· AdSense는 최소 트래픽 기준이 공지되어 있지 않다(승인은 콘텐츠·정책 심사). 그래서 지금 신청해도 되고, 글이 부족하면 반려된다.",
        "· 영문 블로그(Blogger)는 AdSense 신청이 가장 빠른 길이고, 티스토리는 국내 광고 단가가 낮다.",
        "· 배치 원칙: 첫 화면에 광고 3개 이상 넣지 않는다. 제목 바로 아래 1개 + 본문 중간 1개 + 마무리 1개.",
        "",
        "▸ 실행(오늘 20분)",
        "1. 영문 블로그 글 10편 이상인지 확인 → AdSense 신청(사이트 소유 확인).",
        "2. 승인되면 광고 단위를 3곳(제목 아래·본문 중간·마무리)에만 놓는다.",
        "3. '클릭해 주세요' 같은 유도 문구·광고와 구분 안 되는 이미지 배치는 하지 않는다(계정 정지 사유).",
        "4. 애드센스와 제휴 링크를 같은 글에 둘 때는 제휴 고지를 먼저, 광고는 레이아웃으로 분리한다.",
        "",
        "▸ 점검",
        "· 주 1회: 페이지 RPM·노출 대비 클릭률·정책 알림 0건을 확인한다.",
        "· 정책 알림이 오면 그 글을 즉시 수정·비공개로 돌린다(경고를 쌓으면 계정 전체가 정지된다).",
        "· 광고수익은 결제 전까지 '0원'이다 — 수익이 생기면 금액과 지급 시점을 바로 보고한다.",
    ])
    return {
        "kind": "광고수익",
        "track": "광고수익",
        "title": "광고수익 — AdSense 신청·배치·정책 점검(영문 블로그 우선)",
        "body": body,
        "tags": ["AdSense", "광고수익", "영문블로그", "정책"],
        "cta": [{"label": "Google AdSense", "url": "https://adsense.google.com"},
                {"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"}],
        "est_min": 20,
    }


AFFILIATE_ANGLES = [_aff_amazon, _aff_amazon_place, _aff_kbeauty, _aff_networks, _aff_sites, _aff_ads]
AFFILIATE_CATEGORY_LABEL = "해외 제휴·광고수익 무인화 (아마존·K-뷰티·네트워크·추가 사이트)"


def build_affiliate_packs(slot: int, now: datetime | None = None) -> list:
    """해외 제휴·광고수익 파이프라인 카드 2건 — 6각도를 회차마다 두 칸씩 돌린다(3회차=6시간에 한 바퀴)."""
    now = now or datetime.now(KST)
    stamp = now.strftime('%m%d%H%M')
    items = []
    for k in range(2):
        fn = AFFILIATE_ANGLES[(slot * 2 + k) % len(AFFILIATE_ANGLES)]
        o = fn(now)
        items.append({
            "id": f"fa-{k}-{stamp}",
            "kind": o["kind"],
            "category": "affiliate",
            "track": o["track"],
            "title": o["title"],
            "body": o["body"],
            "cta": o["cta"],
            "tags": o["tags"],
            "est_min": o["est_min"],
            "made_at": now.isoformat(timespec="seconds"),
        })
    return items


CATEGORY_LABEL = {
    "content": "무인 수익 콘텐츠·카피",
    "storefront": "스토어 입구·상세페이지 전환 업그레이드",
    "contest": "고상금 공모전 1등 패키지",
    "growth": "신규 수익·영업 발굴",
    "youtube": "유튜브 3채널 자동 제작 (롱폼·곡·숏츠)",
    "coupang": "🛒 쿠팡파트너스 2트랙 — 최우선 중점 (①국내 직구 · ②해외 K-상품)",
    "affiliate": AFFILIATE_CATEGORY_LABEL,
    "brief": "오늘의 계산 브리핑",
}

# 2026-12-16 대표 지시: "하루 성공입점률 일단 10개씩 총 4군데 총합40개"
#   → 회차마다 정해진 양을 찍어내는 모드를 끄고, **분야별 하루 10건 예산**안에서만 만든다.
#   실제 숫자는 scripts/field_budget.py(원장)에서 온다 — 여기서는 기본값만 둔다.
BASE_CATEGORY_COUNT = {"content": 2, "storefront": 1, "contest": 1, "growth": 1,
                       "youtube": 1, "coupang": 1, "affiliate": 1, "brief": 1}
try:                                     # 분야 예산 모듈 — 없으면 기존 회차 단위로 계속 돈다
    import field_budget as FB
    import faith_bank as FTH
    FIELD_PLAN = FB.plan()
    CATEGORY_COUNT = FB.plan_categories()
    # content 칸은 대빵(상품)·믿음(블로그)이 나눠 쓴다 — 카드마다 field 가 이미 붙어 오므로
    # 기본값은 대빵(상품 은행)으로 두고, 믿음 카드는 생성기가 field='faith' 를 직접 단다.
    FIELD_OF = {s["category"]: s["field"] for s in FIELD_PLAN["slots"] if s["category"] != "content"}
    FIELD_DEFAULT_CONTENT = "daebbang"
    FIELD_SLOTS = FB.slots_for
    FIELD_SERIAL = lambda field: (FB.load_day()["fields"].get(field) or {}).get("used", 0)
    FIELD_ENABLED = True
    assert sum(CATEGORY_COUNT.values()) <= FB.FIELDS_TOTAL
except Exception as _fb_exc:             # noqa: BLE001 - 예산 모듈이 깨져도 생산 자체를 멈추지 않는다
    FB = FTH = None
    FIELD_PLAN = {"counts": {}, "slots": [], "fields": {}, "remaining": {}, "skipped": {}, "total": 0}
    CATEGORY_COUNT = dict(BASE_CATEGORY_COUNT)
    FIELD_OF = {}
    FIELD_DEFAULT_CONTENT = "daebbang"
    FIELD_ENABLED = False
    print(f"[production] 분야 예산 미적용({type(_fb_exc).__name__}: {_fb_exc}) — 기본 회차 설정으로 돈다")
RUNS_PER_DAY = 12                     # (구) 2시간 주기 12회 — 지금은 field_budget 이 하루 40건을 센다
PER_RUN_TOTAL = sum(CATEGORY_COUNT.values())   # 이번 회차 생산 건수(=분야 예산이 정한 만큼)
PER_DAY_TOTAL = FB.FIELDS_TOTAL if FIELD_ENABLED else PER_RUN_TOTAL * RUNS_PER_DAY  # 40건/일 상한

# ── 🏆 공모전 집중 모드 (2026-12-16 #43238·#43256·#43281·#43292) ──────────────
#   data/focus-mode.json 의 contest_only=true 이면 일반 카드는 하나도 만들지 않고,
#   4종(대빵·믿음·나이트호크·새벽엔진)이 자기 몫의 공모전 카드만 만든다.
#   카드는 항상 approval_required=True · audience=internal · up='대표 승인 대기' 로 끝난다.
try:
    import focus_mode as FOCUS
except Exception:                                        # noqa: BLE001 - 없으면 일반 모드
    FOCUS = None


def focus_on() -> bool:
    try:
        return bool(FOCUS and FOCUS.active())
    except Exception:                                    # noqa: BLE001
        return False

# ── 2026-12-12 대표 지시: 생산량(2,000건) → 고품질·실제 업로드 중심으로 전면 재편 ──
#  · 3겹(초안/실행/점검)을 '카드 3장'으로 복제하지 않고, 한 장 안의 3단계(▸초안/▸실행/▸점검)로 합쳤다.
#    → 같은 내용을 세 번 세던 171건/회차가 28건/회차의 완성 패키지가 됐다.
#  · 모든 카드에 '어디에 어떻게 올리는지'(UPLOAD_PLAN)와 품질 점수(quality)를 붙인다.
#    점수 미달 카드는 버리지 않고 missing 을 적어 다시 채우게 한다(통과율 80% 미만이면 실행 중단).
#  · 쿠팡파트너스 18종 베스트셀러 회전 · 광고수익 연동(제휴 링크·공정위 고지) · 피클 친구추천 카드 포함.
WAVES_MERGED = (1, 2, 3)          # 한 카드 안에서 합쳐 쓰는 3단계
YT_PER_RUN_LIMIT = 3              # 유튜브는 회차마다 3채널 대표 패키지 1건씩
QUALITY_PASS = 80                 # 품질 통과 점수(100점 만점)

# 트랙 → 실제로 올릴 곳. 카드마다 '어디에 어떻게'를 박아 둔다(추측 금지: 확인된 사이트만).
UPLOAD_PLAN = [
    # ── 해외 제휴·광고수익 (2026-12-12) — 카드마다 '어디에 무엇을' 확인된 곳만 ──
    (("아마존 어소시에이트", "아마존 링크 배치"), {"site": "영문 블로그 · 핀터레스트 · Quora (Amazon Associates 링크)",
                                                "how": "어소시에이트 승인 → 링크 1개 생성 → 글 1편 표 아래 배치 → 고지 1줄 → 24시간 뒤 클릭 확인",
                                                "proof": "링크 클릭 리포트 + 게시 URL"}),
    (("K-뷰티 제휴",), {"site": "StyleKorean · Awin(Jolse·YesStyle) · OLIVE YOUNG Global",
                       "how": "StyleKorean 신청 → Awin 퍼블리셔 → Jolse·YesStyle 신청 → 승인 뒤 첫 링크 · 배송 국가 화면 캡처", "proof": "승인 화면 + 링크 클릭"}),
    (("제휴 네트워크",), {"site": "Rakuten Advertising · Impact.com 퍼블리셔",
                         "how": "가입 → 사이트 소유 확인 → W-8BEN 제출 → 트래픽 기준 낮은 브랜드 2곳 지원", "proof": "계정 상태 화면"}),
    (("추가 판매 사이트",), {"site": "Medium · Reddit · Quora · YouTube Shorts",
                            "how": "원문 재작성 → 캐노니컬 → 서브레딧 1곳 답변 → Quora 답변 → 숏츠 1편", "proof": "게시 URL"}),
    (("광고수익",), {"site": "Google AdSense(영문 블로그·티스토리)",
                    "how": "AdSense 신청 → 승인 → 광고 3곳 배치 → 정책 알림 0건 확인", "proof": "AdSense 승인 화면 + 배치 캡처"}),
    (("쿠팡", "국내 직구"), {"site": "인스타 @hamster.711739 · 틱톡 @dangahunter_kr · 네이버·티스토리 블로그 · 핀터레스트",
                            "how": "상품 링크를 리틀리(litt.ly/moneyarchivelab)에 먼저 넣고 → 인스타 릴스 → 티스토리 글 → 핀터레스트保存",
                            "proof": "게시물 URL + 리틀리 링크"}),
    (("쿠팡", "해외 K-상품"), {"site": "페이스북 Ps Jang · 스레드 @ps._.1982 · X @jangpyeongse2 · 영문 블로그",
                             "how": "영문 포스트 → 페이스북·스레드 동시 게시 → 영문 블로그 상품 페이지 1건",
                             "proof": "게시물 URL + 제휴 링크 클릭 기록"}),
    (("번역 명저",), {"site": "검로드($) · 크티(9,900원) · Google Play 북스 · 부크크",
                    "how": "표지·본문 PDF 확정 → 크티 등록 → 검로드 등록 → 부크크 종이책(선택)", "proof": "상품 URL 4곳"}),
    (("해외 굿즈",), {"site": "Spreadshirt · Printful",
                    "how": "디자인 원본 업로드 → 목업 → 판매가 설정 → 상품 URL", "proof": "상품 URL"}),
    (("이모티콘",), {"site": "OGQ마켓 · 카카오 이모티콘 스튜디오",
                    "how": "24컷 세트 → OGQ 심사 → 카카오 스튜디오 제안", "proof": "심사 접수 화면"}),
    (("어도비 스톡",), {"site": "Adobe Stock 기여자 포털",
                      "how": "시리즈 10장 묶음 → 키워드 30개 → 업로드", "proof": "승인 대기 수"}),
    (("숏폼",), {"site": "YouTube Shorts · 인스타 릴스 · 틱톡",
                "how": "15초 대본 → 촬영/합성 → 자막 → 3채널 동시 게시", "proof": "영상 URL 3개"}),
    (("웹툴",), {"site": "GitHub Pages(moneytools) — wewinjps",
                "how": "단일 HTML 작성 → 커밋 → 라이브 주소 확인 → 블로그에 링크", "proof": "라이브 URL"}),
    (("노션·엑셀",), {"site": "크몽 · 검로드 · 노션 템플릿",
                   "how": "템플릿 완성본 → 사용법 1장 → 크몽/검로드 등록", "proof": "상품 URL"}),
    (("AI 프롬프트",), {"site": "PromptBase · 검로드",
                     "how": "프롬프트 30종 정리 → 샘플 3개 → 등록", "proof": "상품 URL"}),
    (("블로그 유입", "핀 유입"), {"site": "네이버 블로그 · 티스토리 · Blogspot · 핀터레스트",
                               "how": "본문 완성 → 티스토리 발행 → 네이버 재게시 → 핀 3장 → 영문은 Blogspot",
                               "proof": "글 URL + 유입 수"}),
    (("전자책",), {"site": "크티 · 검로드 · Groble · Google Play 북스",
                  "how": "원고 → 표지 → 4채널 등록 → 가격 통일(9,900원/$9)", "proof": "상품 URL 4곳"}),
    (("상품 카피",), {"site": "각 판매 페이지(검로드·크티·크몽)",
                    "how": "제목·부제·상세 첫 문단 교체 → A/B 문구 교체", "proof": "전환·조회 기록"}),
    (("검로드", "크티", "마플샵", "그로블", "돌파구", "공통 동선"), {"site": "해당 스토어 입구",
                                                                     "how": "입구·상세·가격표 문구 교체 → 반영 화면 확인", "proof": "반영 스크린샷"}),
    (("해외 해커톤", "해외 AI영상", "해외 디자인", "해외 소셜임팩트", "해외 브랜드", "국내 공공", "국내 기업", "국내 지자체", "데이터 분석", "창업지원"),
     {"site": "공모전 공식 접수 페이지",
      "how": "공고 조항 확인 → (권리 이전형이면 대표 승인) → 제출본 확정 → 접수 → 접수번호와 화면 저장",
      "proof": "접수번호·제출 화면"}),
    (("크몽", "돌파구 외주"), {"site": "크몽 · 돌파구",
                             "how": "상품 등록(이미지 3장)·첫 답장 문안 → 가격표 → 링크", "proof": "상품 URL"}),
    (("온달맛집", "그린마트", "진주 국시집", "B2B", "지역"), {"site": "거래처·관공서·지역 커뮤니티",
                                                              "how": "대상 확정 → 첫 메일·문자 발송 → 회신 기록", "proof": "보낸 메일·회신"}),
    (("피클 친구추천",), {"site": "카톡 상태메시지 · 인스타 스토리 · 블로그 하단",
                        "how": "내 추천 링크를 넣어 3곳에 게시 → 가입 확인", "proof": "가입·티켓 지급 기록"}),
    (("youtube", "해피트리", "Elysian", "마음백과"), {"site": "YouTube Studio(해피트리Music · Elysian Healing Music · 마음백과)",
                                                      "how": "롱폼·숏츠 제작 → 제목·설명·태그 붙여넣기 → 공개 일정 등록 → 48시간 후 지표 점검",
                                                      "proof": "영상 URL + 조회·구독"}),
]


# ── 사이트별 업로드 안전 기준 (2026-12-12 대표 지시 #30052) ──────────────────
# 원칙: 플랫폼이 공지한 한도·정책이 항상 우선한다. 아래 값은 '우리 쪽 보수 운영선'이고,
#       실제 한도는 각 사이트 정책 화면에서 확인한 값으로 바꾼다(확인 전에는 아래 선을 넘지 않는다).
# · 같은 문구·같은 이미지를 여러 사이트에 그대로 복사하지 않는다(중복 콘텐츠·스팸 판정 회피).
# · 자동화는 '작성·초안'까지만. 로그인·게시 버튼은 사람이 누른다(매크로·봇 탐지 대상 행위 금지).
# · 발행 간격을 지킨다: 글은 최소 30분, 영상은 채널당 1일 1편, 핀은 1일 3장 이내.
# · 저작권·초상권·상표 0건: 자체 촬영·자체 작성·퍼블릭 도메인만. 인용은 출처·라이선스 표기.
# · 대가성 표기(공정위) 누락 금지. 수익·수익률 보장 표현 금지(금칙어 검사 통과 필수).
UPLOAD_SAFETY = {
    "네이버 블로그": {"daily": "1일 1~2건", "gap": "최소 30분", "dedupe": "같은 글 재게시·복붙 금지, 사진은 직접 촬영본",
                     "legal": "대가성 표기(제휴·체험), 광고성 문구는 본문 상단 표시"},
    "티스토리": {"daily": "1일 1~2건", "gap": "최소 30분", "dedupe": "네이버 글과 제목·첫 문단을 다르게",
                 "legal": "애드센스 정책(성인·도박·저작권) 준수, 인용 출처 표기"},
    "Blogspot": {"daily": "1일 1건", "gap": "최소 1시간", "dedupe": "영문 원문만, 기계 번역 그대로 금지",
                 "legal": "AdSense 정책, 제휴 링크 고지 문구"},
    "핀터레스트": {"daily": "1일 3장 이내", "gap": "20분 이상", "dedupe": "같은 이미지 반복 핀 금지(스팸 판정)",
                   "legal": "이미지 출처 표기, 타인 사진 사용 금지"},
    "인스타그램": {"daily": "1일 1~2건(릴스 1 포함) — 중점 기간에도 상한 2건", "gap": "최소 2시간", "dedupe": "같은 캡션·해시태그 세트 반복 금지",
                   "legal": "대가성 표기 #광고/#제휴, 음악은 인앱 라이브러리만"},
    "틱톡": {"daily": "1일 2~3건 — 중점 기간 상한 3건", "gap": "최소 2시간", "dedupe": "타 계정 영상 재업로드 금지",
             "legal": "대가성 표기, 상표·로고 노출 주의"},
    "유튜브": {"daily": "채널당 1일 1편", "gap": "최소 4시간", "dedupe": "같은 영상 재업로드·제목 복제 금지",
               "legal": "저작권(음원·영상)·광고주 적합성 정책, 아동 대상 아님 설정 확인"},
    "페이스북": {"daily": "1일 2~4건 — 중점 기간 상한 4건", "gap": "최소 1시간", "dedupe": "인스타와 같은 문구 그대로 복사 금지",
                 "legal": "대가성 표기, 개인 계정 노출 최소화"},
    "스레드": {"daily": "1일 2~4건 — 중점 기간 상한 4건", "gap": "최소 1시간", "dedupe": "짧은 글 연속 도배 금지", "legal": "대가성 표기"},
    "X": {"daily": "1일 2~4건 — 중점 기간 상한 4건", "gap": "최소 1시간", "dedupe": "동일 문구 반복 트윗 금지", "legal": "제휴 고지(#ad)"},
    "검로드": {"daily": "1일 1~2개", "gap": "상품 간 30분", "dedupe": "같은 파일 재업로드·가격만 바꿔 중복 등록 금지",
               "legal": "자체 제작·퍼블릭 도메인만, 표지에 타인 이미지 금지"},
    "크티": {"daily": "1일 1~2개", "gap": "30분 이상", "dedupe": "검로드와 동일 상품은 가격·구성 명시",
             "legal": "심사 규정(표지·미리보기·환불) 준수"},
    "그로블": {"daily": "1일 1~2개", "gap": "30분 이상", "dedupe": "중복 상품 금지", "legal": "정산 계좌·사업자 정보 일치"},
    "마플샵": {"daily": "1일 2~3개", "gap": "20분 이상", "dedupe": "같은 디자인 색만 바꿔 다량 등록 금지",
               "legal": "상표·캐릭터 침해 0건(자체 캐릭터만)"},
    "부크크": {"daily": "1일 1권", "gap": "-", "dedupe": "동일 원고 중복 제출 금지", "legal": "ISBN·저작권자 표기, 표지 저작권"},
    "Google Play 북스": {"daily": "1일 1권", "gap": "-", "dedupe": "타 채널과 동일 파일 가능하나 가격·권리 명시",
                         "legal": "세금 프로필·정산 계좌 일치, DRM 없음"},
    "크몽": {"daily": "1일 1~2개", "gap": "30분 이상", "dedupe": "같은 서비스 복수 등록 금지(비승인 사유)",
             "legal": "금지 업종·표현(1위·최저가·무제한·외부 링크) 금지"},
    "돌파구": {"daily": "1일 1~2개", "gap": "30분 이상", "dedupe": "중복 제안 금지", "legal": "표준 계약·저작권 귀속 조항 확인"},
    "쿠팡파트너스": {"daily": "채널당 1일 1~2건", "gap": "최소 2시간", "dedupe": "같은 상품·같은 문구 반복 금지",
                     "legal": "공정위 대가성 문구 필수, 체험하지 않은 후기 금지, 최저가 단정 금지"},
    "OGQ마켓": {"daily": "세트 단위 제출", "gap": "-", "dedupe": "유사 세트 중복 제출 금지", "legal": "자체 캐릭터만, 표정·동작 규격 준수"},
    "Adobe Stock": {"daily": "1일 10~20장", "gap": "배치 단위", "dedupe": "유사 이미지 대량 업로드 금지(반려 사유)",
                    "legal": "초상권·재산권 릴리스, AI 생성 표기 정책"},
    "Spreadshirt": {"daily": "1일 3~5개", "gap": "20분 이상", "dedupe": "같은 도안 색만 바꿔 다량 금지", "legal": "상표·유명인·문구 침해 0건"},
    "Printful": {"daily": "1일 3~5개", "gap": "20분 이상", "dedupe": "동일 목업 반복 금지", "legal": "디자인 자체 제작, 사이즈·인쇄 규격 확인"},
    "리틀리": {"daily": "수정 1~2회", "gap": "-", "dedupe": "-", "legal": "공정위 문구 상단 고정, 링크 유효성"},
    "flick.art": {"daily": "작품 1~2편", "gap": "-", "dedupe": "동일 작품 중복 출품 금지", "legal": "AI 사용 고지, 음원 라이선스"},
    "submit.chromaawards.com": {"daily": "작품 1~2편", "gap": "-", "dedupe": "동일 작품 중복 출제 금지", "legal": "출품 약관(권리 이전형) 확인, 대표 승인"},
    "공모전 공식 접수 페이지": {"daily": "공고당 1회", "gap": "-", "dedupe": "동일 작품 중복 접수 금지",
                              "legal": "권리 이전형이면 대표 승인 전 제출 금지, 참가 자격(연령·거주) 확인"},
    # ── 글로벌 무인자동화 발굴 트랙(2026-12-12) ──
    "Gumroad": {"daily": "1일 1개", "gap": "상품 간 30분", "dedupe": "같은 파일 재등록·가격만 바꾼 중복 금지",
                "legal": "자체 제작·퍼블릭 도메인만, 표지 타인 이미지 금지"},
    "PromptBase": {"daily": "1일 1팩", "gap": "-", "dedupe": "유사 프롬프트 팩 복수 등록 금지",
                   "legal": "자체 작성 프롬프트만, 결과 예시는 직접 생성한 것"},
    "Etsy": {"daily": "1일 1~2개", "gap": "30분 이상", "dedupe": "타인 템플릿 모방·재판매 금지",
             "legal": "디지털 상품 정책, 상표·폰트 라이선스 확인"},
    "AppSumo": {"daily": "1일 1건", "gap": "-", "dedupe": "동일 툴 중복 글 금지", "legal": "체험하지 않은 후기 금지, 제휴 고지"},
    "PartnerStack": {"daily": "신청 2곳", "gap": "-", "dedupe": "-", "legal": "프로그램 약관·표시 광고 규정 준수"},
    "itch.io": {"daily": "1일 1세트", "gap": "-", "dedupe": "같은 에셋 재업로드 금지", "legal": "폰트·사운드 라이선스 확인"},
    "Payhip": {"daily": "1일 1~2개", "gap": "30분 이상", "dedupe": "타 채널과 동일 상품은 구성 명시", "legal": "환불 정책·사업자 정보 표기"},
    "Amazon KDP": {"daily": "1일 1권", "gap": "-", "dedupe": "동일 원고 중복 등록 금지", "legal": "표지·내지 저작권, AI 생성 표기 정책"},
    "Fiverr": {"daily": "1일 1개", "gap": "-", "dedupe": "동일 서비스 복수 등록 금지", "legal": "샘플은 자체 작업물만, 외부 링크 금지"},
    "Algora": {"daily": "진행 1건", "gap": "-", "dedupe": "동시에 여러 건 수주 금지", "legal": "오픈소스 라이선스·CLA 확인"},
    "Adobe Stock 외": {"daily": "1일 10~20장", "gap": "배치 단위", "dedupe": "유사 이미지 대량 업로드 금지", "legal": "초상권·재산권 릴리스"},
    "링크프라이스": {"daily": "1일 1건", "gap": "-", "dedupe": "동일 캠페인 중복 글 금지", "legal": "대가성 표기, 금지 매체 확인"},
    # ── 해외 제휴·광고수익 무인화 (2026-12-12 대표 지시 #30104) ──
    # 아마존은 '같은 세션 24시간·장바구니 89일' 추적이고, 가격·재고를 캐시하지 못한다(공식 정책).
    # 링크는 공개 페이지에만: 이메일·PDF·오프라인 사용 금지. 대가성 고지는 문장으로 쓴다.
    "Amazon Associates": {"daily": "1일 1~2건(링크가 들어간 글 기준)", "gap": "최소 2시간",
                         "dedupe": "같은 상품 링크를 여러 글·여러 계정에 동시 도배 금지(정책 위반)",
                         "legal": "'As an Amazon Associate I earn from qualifying purchases.' 문구 필수 · 가격·재고 직접 기재 금지(페이지에서 자동 표시) · 이메일·PDF·오프라인 배포 금지"},
    "Amazon Storefront": {"daily": "수정 1회", "gap": "-", "dedupe": "-",
                         "legal": "인플루언서 프로그램은 별도 심사(팔로워 기준 있음) — 승인 전엔 일반 어소시에이트 링크만"},
    "StyleKorean": {"daily": "신청 1회", "gap": "-", "dedupe": "-", "legal": "제휴 약관·요율 등급 확인, 대가성 고지"},
    "Jolse": {"daily": "신청 1회", "gap": "-", "dedupe": "-", "legal": "Awin 퍼블리셔 심사 필요 — 승인 전 링크 사용 금지"},
    "YesStyle": {"daily": "신청 1회", "gap": "-", "dedupe": "-", "legal": "Awin/ShareASale 경유 · 본문 사이트 요율 최대 10% · 셀프레퍼럴·쿠폰사이트 요율 별도"},
    "Rakuten Advertising": {"daily": "신청 1회", "gap": "-", "dedupe": "-", "legal": "세금 정보(W-8BEN) 미제출 시 지급 보류 · 광고주별 트래픽 기준 있음"},
    "Impact.com": {"daily": "신청 1회", "gap": "-", "dedupe": "-", "legal": "검증된 미디어 프로퍼티 1개 필수 · 마켓플레이스 심사 2영업일 내외"},
    "Medium": {"daily": "1일 1건", "gap": "최소 1시간", "dedupe": "블로그 글 그대로 복사 금지",
                "legal": "Partner Program은 Stripe 정산 국가 확인 필요 · 제휴 고지 본문 상단"},
    "Substack": {"daily": "1일 1건", "gap": "최소 2시간", "dedupe": "Medium 게시본 그대로 복사 금지(캐노니컬 링크)",
                 "legal": "유료 구독은 Stripe 정산 국가 확인 뒤 · 제휴 링크는 공개 편에만 · 대가성 고지 각 편 상단"},
    "Lemon8": {"daily": "1일 1건", "gap": "최소 2시간", "dedupe": "같은 사진·문구를 여러 계정에 복붙 금지",
               "legal": "#ad 또는 제휴 문장을 첫 줄에 · 모델·남의 사진 금지(자체 촬영·자체 제작만)"},
    "Reddit": {"daily": "1일 1개 서브레딧 1곳", "gap": "-", "dedupe": "같은 링크 여러 서브레딧 동시 게시 금지(스팸)",
               "legal": "서브레딧별 자기홍보 규정 확인 · 수익성 링크는 본문에 성격 표기 · 계정 카르마 확인 전 게시 금지"},
    "Quora": {"daily": "1일 1답변", "gap": "-", "dedupe": "같은 답변 복사 금지",
              "legal": "질문과 직접 관련된 답변에만 링크 · 제휴 관계 표기"},
    "YouTube Shorts": {"daily": "채널당 1편", "gap": "최소 4시간", "dedupe": "같은 영상 재업로드 금지",
                      "legal": "음원 자체 창작·인앱만 · 수익화는 YPP 기준(500구독자+3백만 숏츠뷰, 광고는 1,000구독자+1천만 뷰)"},
    "Google AdSense": {"daily": "정책 점검 1회", "gap": "-", "dedupe": "-",
                       "legal": "콘텐츠 정책(성인·프록시·저작권)·광고 배치 정책 · 클릭 유도 문구 금지"},
}


def safety_for(site: str) -> dict:
    """올릴 곳 이름으로 안전 기준을 찾는다(없으면 공통 보수 기준)."""
    t = str(site or "")
    for key, val in UPLOAD_SAFETY.items():
        if key in t:
            return dict(val)
    return {"daily": "1일 1건", "gap": "최소 30분", "dedupe": "같은 문구·이미지 반복 금지",
            "legal": "자체 제작·출처 표기·대가성 고지"}


def upload_plan(category: str, track: str) -> dict:
    """카드 한 장이 실제로 '어디에 어떻게' 올라가는지. 확인된 사이트만 적는다."""
    t = f"{category} {track}"
    for keys, plan in UPLOAD_PLAN:
        if any(k in t for k in keys):
            out = dict(plan)
            if category == "storefront" and out.get("site") == "해당 스토어 입구":
                out["site"] = track + " 입구·상세 페이지"
            out["safety"] = safety_for(out.get("site", ""))
            return out
    return {"site": "해당 판매·게시 사이트", "how": "문안 확정 → 게시 → URL 저장", "proof": "게시 URL",
            "safety": safety_for("")}


def apply_productization_gate(items: list) -> list:
    """생산 카드마다 무승인 0원 상품화 게이트 판정을 붙인다 (#49434).

    · APPROVED_AUTO(0원·저위험 디지털 상품) → 승인 잠금 해제(approval_required=False, 바로 상품화·발행 대기열로)
    · WAITING_APPROVAL·REJECTED → 기존 상태 유지(공모전·유료결제·광고비·계약·금융거래·전화·법적책임 등)
    게이트가 없는 환경에서는 아무 것도 바꾸지 않는다(기존 승인 잠금 그대로).
    """
    if APG is None:
        return items
    for row in items:
        if not isinstance(row, dict):
            continue
        try:
            res = APG.evaluate_card(row)
        except Exception as exc:                       # noqa: BLE001 - 게이트 실패는 보수적(기존 상태 유지)
            row["productization"] = {"gate": getattr(APG, "GATE_BUILD", ""),
                                     "decision": "WAITING_APPROVAL", "status": "WAITING_APPROVAL",
                                     "auto_publish": False,
                                     "error": (type(exc).__name__ + ": " + str(exc))[:120]}
            continue
        row["productization"] = APG.compact(res)
        if res.get("decision") == "APPROVED_AUTO":
            row["approval_required"] = False
            row["approval_state"] = "auto_productized"
        elif row.get("approval_required") is True and not row.get("approval_state"):
            row["approval_state"] = "awaiting_ceo"
    return items


def quality_of(it: dict) -> dict:
    """'바로 올릴 수 있는 완성본인가'를 100점으로 매긴다. 미달이면 무엇이 빠졌는지 남긴다."""
    body = str(it.get("body") or "")
    score, missing = 0, []
    if len(body) >= 900:
        score += 40
    elif len(body) >= 450:
        score += 28
        missing.append("본문 900자 이상(근거·수치 보강)")
    else:
        score += 10
        missing.append("본문 450자 미만 — 껍데기")
    if it.get("cta"):
        score += 15
    else:
        missing.append("판매·게시 링크(CTA)")
    if len(it.get("tags") or []) >= 3:
        score += 15
    else:
        missing.append("태그 3개")
    up = it.get("up") or {}
    if up.get("site") and up.get("how"):
        score += 20
    else:
        missing.append("업로드 대상·순서")
    if ("▸ 실행" in body and "▸ 점검" in body) or it.get("category") in ("brief", "contest"):
        score += 10
    elif it.get("artifact") == "product" and PB is not None and PB.is_product_shaped(body):
        score += 10          # 상품 설계 카드 — 파일 구성·첫 3분·숫자가 있으면 같은 가점
    # 🔗 제휴는 본문 + 댓글창 링크가 둘 다 있어야 통과 — 없으면 무엇이 빠졌는지 남긴다.
    if str(it.get("category") or "") in ("coupang", "affiliate"):
        has = (AFF_LINK_MARK_KO in body) or (AFF_LINK_MARK_EN in body)
        if has and len(re.findall(r"https?://", body)) >= 2:
            score = min(100, score + 5)
        else:
            missing.append("본문 + 댓글창 제휴 링크(클릭 작동 https)")
    else:
        missing.append("실행·점검 단계")
    # 🏆 1등 프리미엄 기준 (2026-12-16 대표 지시 #43570·#43583) — 공모전 카드는 프리미엄 미달이면 88점 상한.
    if str(it.get("category") or "") == "contest" and PG is not None:
        try:
            pg = PG.check(it)
            if not pg.get("ok"):
                score = min(score, 88)
                missing.append("1등 프리미엄 미달 — " + ", ".join(pg.get("missing") or [])[:3])
        except Exception:                                # noqa: BLE001 - 게이트 오류가 채점을 멈추지 않는다
            pass
    return {"score": score, "pass": score >= QUALITY_PASS, "missing": missing,
            "chars": len(body)}


# ── 분야 커버리지 ────────────────────────────────────────────────────────────
# 매 회차 모든 분야가 최소 1건씩 나온다. 후보는 회차마다 돌아가며 쓰인다.
# steering(2026-12-11): 수익화 전 분야 총망라 — 번역 명저·굿즈·이모티콘·스톡·숏폼·
# 웹툴·노션/엑셀·프롬프트·블로그/핀 유입·공모전·스토어 입구·외주·마트/국시집.
CONTENT_TRACKS = [
    ("번역 명저", ["c17-tr-pd-24hours", "c18-tr-pd-wealth-workbook"]),
    ("해외 굿즈", ["c19-good-spreadshirt", "c20-good-printful"]),
    ("이모티콘", ["c21-emoji-concepts", "c22-emoji-motion"]),
    ("어도비 스톡", ["c23-stock-plan", "c24-stock-series"]),
    ("숏폼 대본", ["c13-shortform", "c25-short-reels"]),
    ("웹툴·계산기", ["c26-webcalc-delivery", "c27-webcalc-tax"]),
    ("노션·엑셀 템플릿", ["c28-notion-shop-stock", "c29-excel-ebook-sales"]),
    ("AI 프롬프트", ["c30-prompt-pack-blog", "c31-prompt-pack-shop"]),
    ("블로그 유입", ["c01-yearend", "c05-blog-jeonse", "c09-blog-en-budget", "c32-blog-naver-daegu"]),
    ("핀 유입", ["c02-pin-budget3", "c06-pin-jeonse", "c10-pin-en-freelance", "c33-pin-etsy-en"]),
    ("전자책 판매", ["c40-ebook-sell", "c41-tr-outsource", "c03-ebook-automation", "c07-ebook-cheongyak",
                  "c34-ebook-mart-display"]),
    ("번역 외주 판매", ["c41-tr-outsource", "c40-ebook-sell"]),
    ("굿즈 판매", ["c42-goods-sell", "c19-good-spreadshirt", "c20-good-printful"]),
    ("상품 카피·기획", ["c04-copy-tracker", "c08-copy-bundle", "c11-newsletter",
                    "c12-idea-mart-waste", "c14-title-test", "c15-cover-copy", "c16-affiliate-flow"]),
]

STOREFRONT_TRACKS = [
    ("검로드 입구", ["s01-gumroad-header", "s02-gumroad-product", "s09-gumroad-cover"]),
    ("크티 입구", ["s03-ctee-home", "s10-ctee-detail"]),
    ("마플샵 입구", ["s04-marpple-shop", "s11-marpple-listing"]),
    ("그로블 입구", ["s05-groble-maker", "s12-groble-ladder"]),
    ("돌파구 입구", ["s06-dolpagu-offer", "s13-dolpagu-profile"]),
    ("공통 동선·종이책", ["s07-blog-pin-funnel", "s08-store-audit", "s14-bookk-entry"]),
]

CONTEST_TRACKS = [
    ("국내 공공·데이터", ["k01-kwater", "k12-data-contest", "k24-mof-safety"]),
    ("국내 기업·캐릭터", ["k07-maekyung", "k08-creditguarantee", "k09-heritage", "k13-techforimpact",
                    "k28-sme-shortform"]),
    ("국내 지자체", ["k14-daegu-livinglab", "k22-local-idea", "k26-cheonan-ai"]),
    ("해외 해커톤", ["k02-ugreen", "k03-codegeist", "k05-agentic", "k10-cloud9", "k15-devpost-agent",
                    "k29-codegeist-2026", "k31-aws-amplify-2027"]),
    ("해외 AI영상·미디어", ["k04-chroma", "k06-nexmuse", "k16-ai-film"]),
    ("해외 디자인", ["k17-dyson", "k18-lexus"]),
    ("해외 소셜임팩트", ["k19-hult", "k20-mitsolve"]),
    ("해외 브랜드·아이디어", ["k21-fastcompany", "k25-com2us-aidea"]),
    ("데이터 분석", ["k23-datascience", "k27-dacon-hitl", "k32-kaggle-name-that-llm",
                  "k33-kaggle-santa-2026", "k34-kaggle-nfl-bdb-2027"]),
    ("창업지원", ["k11-chojangup", "k30-ewc-2027"]),
]

GROWTH_TRACKS = [
    ("크몽 외주", ["g10-kmong-correction", "g17-kmong-cover"]),
    ("돌파구 외주", ["g02-subtitle", "g18-dolpagu-thumb"]),
    ("온달맛집", ["g13-ondal-grant", "g14-mushroom-0won", "g19-ondal-delivery"]),
    ("그린마트", ["g03-mart-ricecake", "g04-mart-subsidy", "g06-qr-calculator", "g20-mart-school"]),
    ("진주 국시집", ["g11-noodle-shop", "g21-noodle-goods"]),
    ("B2B·지역영업", ["g01-grant-writing", "g05-review-care", "g07-coupang", "g08-audiobook",
                   "g09-notion-b2b", "g12-local-class", "g15-age44-policy", "g16-local-calendar",
                   "g22-daegu-audit"]),
    # ── 2026-12-14 신규 수익 분야(대표 지시) — 회차마다 돌아가며 최소 1건씩 생산 ──
    ("해외 B2B 자동화", ["g23-b2b-automation", "g24-edge-extension", "g28-en-newsletter"]),
    ("노션·시트 번들", ["g25-notion-sheet-bundle"]),
    ("AI 지원사업", ["g26-ai-grant-proposal"]),
    ("고단가 제휴·리드젠", ["g27-highcpa-leadgen"]),
]


def _pick(bank: list, count: int, seed: int, salt: str = "") -> list:
    """회차마다 다른 조합을 뽑는다.

    은행을 회차(slot)로 섞어 앞에서 count개를 쓴다. 앞에서부터 잘라 쓰는 방식과 달리
    연속 회차·다음 날 회차가 거의 같은 조합으로 돌아오지 않는다(중복은 우연 수준).
    seed는 회차 번호라 같은 시간대에 두 번 돌려도 같은 결과가 나온다(재현 가능).
    """
    import random
    n = len(bank)
    count = min(count, n)
    order = list(range(n))
    random.Random(f"{seed}-{salt}").shuffle(order)
    return [bank[i] for i in order[:count]]


def _cover(tracks: list, bank_by_id: dict, seed: int, limit: int | None = None) -> tuple[list, list]:
    """분야(track)마다 최소 1건씩 뽑는다 — 그리고 **회차마다 분야 순서를 돌린다**.

    tracks 는 [(분야 이름, [후보 id...]), ...] 이고, 회차(seed)에 따라 후보 안에서
    하나씩 돌아가며 고른다. 그래서 매 회차 모든 분야가 빠짐없이 나오면서,
    같은 분야라도 회차마다 다른 결과물이 나온다.

    2026-12-12 수정: 앞에서부터 limit 개만 잘라 쓰면 뒤쪽 분야(전자책·굿즈 판매, 그린마트,
    진주 국시집, B2B)가 영원히 안 나왔다. 회차마다 시작점을 돌려(seed % 분야 수) 모든 분야가
    하루 안에 몇 번씩은 돌게 한다.
    """
    n = len(tracks)
    if not n:
        return [], set()
    off = seed % n
    rotated = tracks[off:] + tracks[:off]
    if limit:
        rotated = rotated[:limit]
    picked, chosen = [], set()
    for i, (track, ids) in enumerate(rotated):
        oid = ids[(seed + i) % len(ids)]
        o = bank_by_id.get(oid)
        if o is None:
            raise KeyError(f"생산 은행에 없는 id: {oid} ({track})")
        if oid in chosen:
            continue
        chosen.add(oid)
        picked.append((track, o))
    return picked, chosen


def _expired(o: dict, now: datetime) -> bool:
    """마감이 지난 공모전 카드는 새 회차에서 뽑지 않는다(2026-12-15 상금몰이 개편).

    날짜를 확인하지 못한 카드('공고 원문 확인')는 다음 회차 대비용이므로 남긴다.
    """
    when = str(o.get("when") or o.get("deadline_iso") or "").strip()
    m = re.match(r"(\d{4}-\d{2}-\d{2})", when)
    if not m:
        return False
    try:
        return datetime.fromisoformat(m.group(1)).replace(tzinfo=KST) < now
    except ValueError:
        return False


def _contest_focus(covered: list, bank_by_id: dict, tracks: list, need_n: int,
                   slot: int, now: datetime) -> list:
    """마감이 임박한 '대표 지시 공모전'을 매 회차 최소 1~2건 앞에 세운다.

    _cover 는 트랙 순서대로 앞에서 need_n 만큼만 잘라 쓰기 때문에, 뒤쪽 트랙에 넣은
    공모전은 영원히 안 나온다. 그래서 focus=True 인 건(마감 임박·대표 지시분)은
    회차마다 돌아가며 앞자리에 넣고, 나머지 칸은 기존 커버리지로 채운다.
    """
    flagged = [o for o in bank_by_id.values() if o.get("focus")]
    flagged = [o for o in flagged if not o.get("when") or str(o["when"]) >= now.isoformat(timespec="seconds")]
    if not flagged:
        return covered
    # 2026-12-15: 날짜순이 아니라 '우선순위 점수' 우선(같으면 마감 임박순).
    flagged.sort(key=lambda o: (-(float(o.get("priority") or 0.0)), str(o.get("when") or ""), str(o.get("id"))))
    take = min(2, need_n, len(flagged))
    start = slot % len(flagged)
    picks = [flagged[(start + i) % len(flagged)] for i in range(take)]
    track_of = {oid: name for name, ids in tracks for oid in ids}
    out = [(track_of.get(o["id"], "마감 임박"), o) for o in picks]
    picked = {o["id"] for o in picks}
    for track, o in covered:
        if len(out) >= need_n:
            break
        if o["id"] in picked or o.get("focus"):
            continue
        out.append((track, o))
    return out[:need_n]


def _fill(bank: list, need: int, seed: int, salt: str, exclude: set) -> list:
    """분야 커버리지 뒤에 남는 자리를 은행 전체에서 겹치지 않게 채운다."""
    if need <= 0:
        return []
    rest = [o for o in bank if o["id"] not in exclude]
    return _pick(rest, need, seed, salt)


def _dday_text(iso: str, now: datetime) -> str:
    try:
        t = datetime.fromisoformat(iso)
    except ValueError:
        return ""
    if t.tzinfo is None:
        t = t.replace(tzinfo=KST)
    d = (t - now).days
    if d > 0:
        return f"D-{d}"
    if d == 0:
        return "D-DAY"
    return f"마감 {abs(d)}일 지남 — 결과·재사용 확인"


RIGHTS_NOTICE = (
    "본 출품작(기획서·제안서·문서·이미지·코드·영상·음원 포함)에 대한 저작권(2차적 저작물 작성권 포함)과 "
    "특허·실용신안·디자인·상표 등 산업재산권, 아이디어·기획·노하우·영업비밀, 사업권 및 그로부터 발생하는 모든 수익은 "
    "100% 창작자 장평세(대표)에게 귀속됩니다. 위 권리는 ㈜선행(설립 예정 법인)과 창작자의 법정 상속인에게 승계됩니다. "
    "주최·주관 기관은 수상 사실의 공표와 수상작 소개·홍보 목적 범위 안에서만 이 출품작을 이용할 수 있으며, "
    "창작자의 별도 서면 동의 없이 2차적 저작물 작성·상업화·제3자 제공·독점 사용을 할 수 없습니다."
)

RIGHTS_BLOCK = (
    "**권리 고지 (Rights Notice) — 출품작 맨 끝에 글자 그대로 넣기**\n" + RIGHTS_NOTICE
)

RIGHTS_GATE = (
    "**권리 이전형 점검 — 하나라도 있으면 대표 승인 전 제출 금지**\n"
    "공고·이용약관·참가 동의서에서 ① 출품작 저작권(2차적 이용권 포함)의 주최 측 귀속·양도 "
    "② 아이디어·기획의 무상 사용·2차 활용 ③ 독점·전용 실시 ④ 출품·응모만으로 권리가 넘어가는 조항 "
    "⑤ 향후 사업권·활용 범위 제한 — **하나라도 있으면 '권리 이전형'입니다.** "
    "이 경우 아이디어 정리·기획서 작성·제출·접수·서명·메일 발송을 하지 말고, "
    "(공모전명 | 주최 | 상금·혜택 | 문제 조항 원문 | 넘어가는 권리 | 선택지: 조항 삭제 요청·비독점 협의·포기)를 "
    "표로 정리해 대표에게 먼저 묻고 명시적 승인 뒤에만 진행합니다. 조항을 확인하지 못했으면 "
    "'확인 필요 — 권리 이전형'으로 보고 진행하지 않습니다.\n"
    "권리 검증: 글·이미지·코드·영상은 자체 제작분만 쓰고, 인용·외부 소재는 출처와 라이선스를 표로 남깁니다."
)


def _contest_head(o: dict, now: datetime) -> str:
    """공모전 카드 머리말. 마감일을 확인하지 못한 항목은 날짜를 만들지 않는다."""
    when = (o.get("when") or "").strip()
    if not when:
        return (f"**마감** 공고 원문 확인(차기 회차 대비) · **상금** {o['prize']} · **현재** {o['state']}\n\n")
    dd = _dday_text(when, now)
    head = f"**마감** {when[:10]} ({dd}) · **상금** {o['prize']} · **현재** {o['state']}\n\n"
    if dd.startswith("마감"):
        head += "> 이 공고는 이미 마감됐습니다. 아래 초안은 다음 유사 공모전에 그대로 재사용하는 용도입니다.\n\n"
    return head


def _contest_body(o: dict, body: str | None = None) -> str:
    """모든 공모전 패키지에 0원 예산·권리 고지·권리 이전형 게이트·1등 프리미엄 기준을 빠짐없이 붙인다.

    2026-12-11 대표 지시: 모든 출품작에 지적재산권·아이디어·사업권·법적 승계권이 창작자에게
    100% 있음을 증명하는 문구를 넣고, 주최 측에 권리가 넘어가는 공모전은 대표 승인 없이 진행하지 않는다.
    문구 원본은 data.js 의 NH.ipPolicy · autopilot.js 의 IP_GUARD 와 같다(셋을 함께 고친다).
    2026-12-16 대표 지시 #43570·#43583: "목표는 1등이야. 허접한 거 만들지마" — 모든 공모전 카드에
    1등 프리미엄 기준(배점표 1:1·요강·실제 근거·미사여구/자리표시 금지·100점 미만 승인대기 금지)을 붙인다.
    """
    body = o["body"] if body is None else body
    if "0원 예산" not in body:
        body += ("\n\n**0원 예산**\n참가비·제출비만 공고에서 확인하고, 제작은 무료 도구와 자체 창작물로 합니다. "
                 "유료 API·광고비·대행비는 쓰지 않습니다.")
    if "권리 고지" not in body:
        body += "\n\n" + RIGHTS_BLOCK
    if "권리 이전형" not in body:
        body += "\n\n" + RIGHTS_GATE
    # 4종 역할 분배 — 대표 지시(2026-12-15) "4종 역할 분배로 각 업무 풀가동".
    # 공모전 카드는 누가 무엇을 남기는지 없으면 1등작이 아니라 '아이디어 메모'로 끝나므로 전 카드에 붙인다.
    if CP is not None and CP.ROLES_MARK not in body:
        body += "\n\n" + CP.roles_block(o.get("title", ""))
    # 🏆 1등 프리미엄 기준 — 전 공모전 카드 공통 지시문.
    pm = "1등 프리미엄 기준"
    if pm not in body:
        if PG is not None:
            body += "\n\n" + PG.prompt_block()
        else:
            body += ("\n\n**1등 프리미엄 기준 — 전 공모전 공통**\n"
                     "목표는 무조건 1등 — 허접한 초안·일반론·추상적 미사여구·자리표시 금지. "
                     "주최 측 심사 배점표·요강·실제 근거에 맞춘 최상급 프리미엄 퀄리티만 통과.\n"
                     "100점 미만이면 승인대기로 올리지 않고 다시 쓴다.")
    return body


# ── 3겹 생산(웨이브) ─────────────────────────────────────────────────────────
# 2026-12-11 대표 지시: 0원 그대로 회차당 171건(하루 2,052건)으로 3배 증설.
# 카드를 복사해 숫자만 늘리지 않는다. 한 회차 안에서 산출물 단계를 세 겹으로 나눠
#   1겹 — 초안·진단(원본 초안 그대로)
#   2겹 — 실행 팩(발행·상세·심사 대응·첫 접촉까지 바로 쓸 수 있는 문안)
#   3겹 — 점검·확장 팩(재활용·가격 실험·제출 실행·후속 관리)
# 을 서로 다른 작업 카드로 만든다. id 에 웨이브가 들어가 한 회차 안에서 겹치지 않는다.
WAVES_PER_RUN = 3

WAVE_KIND = {
    "content": ("초안", "발행·배포 팩", "재활용·확장 팩"),
    "storefront": ("입구 진단", "상세·FAQ 팩", "가격·번들 실험"),
    "contest": ("공모전 패키지", "심사 대응 팩", "제출 실행 팩"),
    "growth": ("발굴 각도", "첫 접촉·제안 팩", "후속·성과 점검"),
}
WAVE_LABEL = ("1겹 — 초안·진단", "2겹 — 실행", "3겹 — 점검·확장")
# 스토어 입구 항목이 '디자인'인지 '문안'인지 가르는 키 — 실험 순서를 바꾼다
SOC_DESIGN_KEYS = ("커버", "이미지", "썸네일", "배너", "표지", "색상", "색 ")
# 문의가 들어오는 외주 항목(첫 접촉이 아니라 '첫 답장·견적'으로 쓴다)
SOC_INBOUND_KEYS = ("크몽", "돌파구", "외주")


def _tags_line(o: dict) -> str:
    tags = [str(t).strip().replace(" ", "") for t in (o.get("tags") or []) if str(t).strip()]
    return " ".join("#" + t for t in tags) or "#기록"


def _first_cta(o: dict) -> tuple[str, str]:
    cta = (o.get("cta") or [{}])[0]
    return str(cta.get("label") or "대표 상품"), str(cta.get("url") or "")


def _content_publish_body(o: dict, slot: int, track: str, now: datetime) -> str:
    """2겹 — 초안을 채널별 발행본으로 다듬는 팩(그대로 복붙해서 올린다)."""
    title = o["title"]
    short = (title.split("—")[0] or title).strip()
    cta_label, cta_url = _first_cta(o)
    cta_line = f"- 첫 링크: {cta_label}" + (f" — {cta_url}" if cta_url else "")
    return "\n".join([
        f"**이 카드에서 하는 일** 「{title}」 초안을 그대로 올리지 않고, 채널별 발행본으로 다듬어 같은 날 90분 안에 순서대로 내보냅니다. 초안은 재료이고, 발행본이 이 카드의 결과물입니다.",
        "",
        "**발행 순서(같은 날 90분)**",
        "| 순서 | 채널 | 할 일 | 시간 |",
        "|---|---|---|---|",
        "| 1 | 네이버 블로그 | 본문 1,800자 이상 · 발행 직후 색인 요청 | 25분 |",
        "| 2 | 티스토리 | 문단 순서 바꿔 재구성(문장 복사 금지) · 예시 1개 교체 | 20분 |",
        "| 3 | 핀터레스트 | 세로 핀 3장(1000×1500) · 보드 2곳 | 15분 |",
        "| 4 | 인스타·스레드 | 캐러셀 4장 + 캡션 3줄 | 15분 |",
        "| 5 | X | 영문 1문장 + 링크 | 5분 |",
        "| 6 | 기록 | 발행 표에 URL·시간 적기 | 10분 |",
        "",
        "**채널별 문안**",
        f"- 네이버 제목안 ① {short} ② {short} — 3분 요약 ③ {short}, 순서만 바꿔도 쉬워집니다",
        f"- 네이버 도입 2문장: 「{short}」로 찾아온 사람이 30초 안에 답을 얻어야 합니다. 결론부터 쓰고 준비물은 그다음에 적습니다.",
        "- 티스토리: 결론 → 이유 → 절차 순으로 뒤집고, 예시를 하나 바꿉니다. 같은 문장을 그대로 옮기면 중복 문서가 됩니다.",
        f"- 핀 3장: ① 제목만 크게 — {short} ② 숫자 강조 — 준비 3단계 ③ 저장 유도 — 나중에 다시 볼 체크리스트",
        f"- 인스타 캡션 3줄: ① {short} ② 저장해 두고 순서대로만 하세요 ③ 다음 편은 점검표입니다",
        f"- X: One checklist, no signup — {short}",
        f"- 해시태그: {_tags_line(o)} #기록 #체크리스트",
        "",
        "**링크 동선**",
        cta_line,
        "- 본문 링크는 1개만 넣습니다(같은 글에 링크가 2개 이상이면 이탈이 늘어납니다).",
        "",
        "**발행 직후 10분**",
        "1. 네이버·티스토리 색인 요청을 각각 한 번.",
        "2. 이전 글 2개에서 이 글로 내부 링크를 겁니다.",
        "3. 다른 사람 글 3개를 실제로 읽고 댓글을 남깁니다(복붙 금지).",
        "",
        "**기록(빈칸 채우기)**",
        "| 날짜 | 채널 | URL | 조회 | 저장·클릭 |",
        "|---|---|---|---|---|",
        "|  |  |  |  |  |",
        "",
        "**금지** 남의 글·이미지 재사용, 확인하지 않은 수치, 후기·실적을 지어내는 문장.",
    ])


def _content_series_body(o: dict, slot: int, track: str, now: datetime) -> str:
    """3겹 — 같은 재료를 시리즈·묶음 상품·영문판으로 다시 쓰는 확장 팩."""
    title = o["title"]
    cta_label, _ = _first_cta(o)
    return "\n".join([
        f"**이 카드에서 하는 일** 「{title}」 하나로 끝내지 않고, 같은 재료를 3편 시리즈·묶음 상품·영문판으로 다시 씁니다. 새로 쓰는 시간보다 잘라 쓰는 시간이 짧습니다.",
        "",
        "**① 3편 시리즈로 쪼개기**",
        "1. 1편 — 기준 잡기: 무엇을 비교할지 3개만 정하고 표 1개로 끝냅니다.",
        "2. 2편 — 실제 적용: 1편의 표를 실제 숫자로 채우고 화면 캡처 1장을 넣습니다.",
        "3. 3편 — 점검: 7일 뒤 달라진 숫자와 다음에 할 일.",
        "→ 세 편 모두 끝에 1편 링크를 겁니다(1편이 유입, 2·3편이 체류).",
        "",
        "**② 묶음 상품(번들) 구성 2안**",
        "| 안 | 구성 | 가격 예시 | 비고 |",
        "|---|---|---|---|",
        "| A | 이 콘텐츠 + 기존 전자책 1종 | 12,900원 | 단품 9,900원보다 3,000원 높게 |",
        "| B | 이 콘텐츠 + 계산기·템플릿 2종 | 14,900원 | 도구를 붙여 재구매를 만든다 |",
        "→ 가격은 초안입니다. 판매처 수수료(서비스 1.5% + 결제 2.9% + 부가세 10%)를 빼고 남는 금액으로 확정합니다.",
        "",
        "**③ 영문판(해외 스토어)**",
        "- 제목은 직역하지 않고 무엇이 해결되는지로 다시 씁니다(예: Checklist first, numbers second).",
        "- 통화·세금·기관 이름은 현지 기준으로 바꾸고, 한국 제도 설명은 한 문단으로 줄입니다.",
        "- 가격은 $9~$12 구간에서 시작하고, 환율은 발행일 기준 값만 적습니다.",
        "",
        "**재료 재사용표(원본에서 잘라 쓸 5조각)**",
        "1. 표 → 핀 1장 · 캐러셀 1장",
        "2. 체크리스트 → 전자책 부록 · 배포용 PDF",
        "3. 자주 묻는 질문 3개 → 상세페이지 FAQ · 숏폼 대본 1편",
        "4. 요약 3줄 → 뉴스레터 첫 문단",
        "5. 화면 캡처 1장 → 스토어 상세 첫 이미지",
        "",
        "**다음 연결**",
        f"- 이 확장판을 붙일 상품: {cta_label}",
        "- 확장판마다 새 제목을 붙이고, 원본 링크를 함께 걸어 원본 유입을 끊지 않습니다.",
        "",
        "**하지 않을 것**",
        "- 이미 낸 글을 문장만 바꿔 다시 올리기(중복 문서로 색인이 밀립니다).",
        "- 다른 사람 상품·이미지를 붙여 새 상품처럼 만들기.",
        "- 확인하지 않은 효과·수치를 제목에 넣기.",
    ])


def _store_detail_body(o: dict, slot: int, track: str, now: datetime) -> str:
    """2겹 — 상세페이지 첫 3줄·이미지 순서·FAQ 문안 팩."""
    title = o["title"]
    design = any(k in title for k in SOC_DESIGN_KEYS)
    first_step = ("이 항목은 디자인이다. 첫 3줄 다음에 썸네일·커버를 먼저 바꾸고 상세 본문은 그 뒤에 다듬는다."
                  if design else
                  "이 항목은 문안이다. 첫 3줄과 FAQ를 먼저 붙이고 이미지 순서는 그 뒤에 맞춘다.")
    return "\n".join([
        f"**이 카드에서 하는 일** 「{title}」 진단에서 끝내지 않고, 상세페이지에 그대로 붙일 문안(첫 3줄·이미지 순서·FAQ·환불 안내)을 완성합니다.",
        f"**작업 순서** {first_step}",
        "",
        "**첫 3줄(스크롤 없이 보이는 곳)**",
        "1. 한 줄 약속: 무엇이 해결되는지 한 문장(20자 안쪽).",
        "2. 누구를 위한 것인지: 이런 상황인 사람에게 — 한 줄.",
        "3. 무엇이 들어 있는지: 파일·시트·페이지 수를 숫자로.",
        "→ 3줄 안에 가격이 없으면 4번째 줄에 가격과 '한 번 결제, 구독 없음'을 붙입니다.",
        "",
        "**이미지 순서 5장**",
        "| 순서 | 보여줄 것 | 문구 |",
        "|---|---|---|",
        "| 1 | 결과 화면 1장(표·대시보드) | 이 화면 하나로 끝납니다 |",
        "| 2 | 목차·구성 | 무엇이 들어 있는지 한눈에 |",
        "| 3 | 사용 장면(손·노트북) | 설치 없이 바로 열립니다 |",
        "| 4 | 비교표(전/후) | 같은 표를 손으로 만들면 40분 |",
        "| 5 | 가격·번들 | 9,900원 · 묶음 14,900원 |",
        "",
        "**자주 묻는 질문 5개(답까지 그대로)**",
        "1. 어떤 프로그램이 필요한가요 → 엑셀·구글 시트·PDF 뷰어면 됩니다. 추가 설치 없음.",
        "2. 모바일에서도 되나요 → 읽기·확인은 되고, 편집은 PC를 권합니다.",
        "3. 환불은 어떻게 되나요 → 파일을 내려받기 전에는 환불, 받은 뒤에는 판매처 규정을 따릅니다(판매처 문구를 그대로 옮겨 적습니다).",
        "4. 업데이트는 무료인가요 → 같은 연도 판은 수정본을 다시 받을 수 있다고 적습니다.",
        "5. 문의는 어디로 하나요 → 연락처·응답 시간(영업일 기준)을 명시합니다.",
        "",
        "**환불·배송 안내 문구**",
        "- 디지털 파일이라 배송은 없고, 결제 후 내려받기 링크가 발급된다고 적습니다.",
        "- 환불 조건은 판매처 약관을 그대로 옮깁니다(추측해서 쓰지 않습니다).",
        "",
        "**적용 위치** 스토어 상품 설명 상단 → 첫 3줄, 이미지 1~5번, 하단 FAQ 순서로 붙입니다.",
        "",
        "**금지** 체험하지 않은 후기, 실제로 주지 않은 혜택, 기간을 속이는 할인 표시(표시광고법·공정위 기준).",
    ])


def _store_price_body(o: dict, slot: int, track: str, now: datetime) -> str:
    """3겹 — 가격·번들 7일 실험 설계 팩."""
    title = o["title"]
    design = any(k in title for k in SOC_DESIGN_KEYS)
    first_step = ("이 항목은 디자인이다. 첫 실험은 커버·썸네일 교체로 하고, 가격 실험은 다음 단계로 미룬다."
                  if design else
                  "이 항목은 문안·구성이다. 첫 실험은 첫 3줄·번들 구성으로 하고, 가격 인상은 다음 단계로 미룬다.")
    return "\n".join([
        f"**이 카드에서 하는 일** 「{title}」을 고친 뒤, 한 번에 하나만 바꾸는 7일 실험으로 전환을 확인합니다.",
        f"**첫 실행** {first_step}",
        "",
        "**가격 3안**",
        "| 안 | 가격 | 언제 맞는가 | 위험 |",
        "|---|---|---|---|",
        "| A | 현행 유지(9,900원) | 클릭은 오는데 구매가 적을 때 | 그대로면 변화 없음 |",
        "| B | 12,900원 + 구성 1개 추가 | 구매는 되는데 마진이 얇을 때 | 구매 수가 줄 수 있음 |",
        "| C | 9,900원 + 묶음 14,900원(2종) | 재구매·추가 구매가 있을 때 | 묶음 설명을 길게 써야 함 |",
        "→ 세 안을 동시에 하지 않습니다. 7일 씩 순서대로 합니다.",
        "",
        "**번들 구성 규칙**",
        "1. 같은 목적의 도구를 붙입니다(가계부 + 부업 수입 + 세금 적립).",
        "2. 낱개 합계보다 15~25% 낮게 잡습니다.",
        "3. 묶음 페이지에는 낱개 가격과 묶음 가격을 나란히 보여줍니다.",
        "",
        "**7일 실험 설계**",
        "| 구간 | 바꾸는 것 | 재는 것 |",
        "|---|---|---|",
        "| 1~7일 | 첫 3줄 문안만 | 방문 → 상품 클릭률 |",
        "| 8~14일 | 가격 B 또는 C | 클릭 → 구매 전환, 환불 수 |",
        "| 15일 | 판단 | 위 두 지표가 함께 올랐는지 |",
        "",
        "**판단 기준(미리 정해 둡니다)**",
        "- 클릭률이 오르고 구매가 그대로면 → 문안 유지, 가격 실험으로 넘어갑니다.",
        "- 클릭률은 그대로인데 구매가 줄면 → 가격을 되돌립니다.",
        "- 7일간 방문이 100명 미만이면 표본이 부족하니 판단하지 않고 7일 더 봅니다.",
        "",
        "**기록 양식**",
        "| 날짜 | 방문 | 상품 클릭 | 구매 | 매출 | 환불 |",
        "|---|---|---|---|---|---|",
        "|  |  |  |  |  |  |",
        "",
        "**금지** 가짜 후기·가짜 재고·상시 할인처럼 보이는 표시, 체험하지 않은 효과 서술.",
    ])


def _contest_review_body(o: dict, slot: int, track: str, now: datetime) -> str:
    """2겹 — 심사위원 예상 질문·답변 골격·발표 구성 팩(목표는 1등·배점 1:1 대응)."""
    title = o["title"]
    prize = o.get("prize") or "공고 원문 확인"
    state = o.get("state") or "공고 원문 확인"
    return "\n".join([
        f"**이 카드에서 하는 일** 「{title}」 출품 초안을 **1등 목표로** 심사장에서 방어합니다. "
        "배점표 항목을 1:1로 겨냥한 예상 질문 10개와 답변 골격, 3분 발표 구성을 미리 만들어 둡니다. "
        "허접한 초안·일반론·추상적 미사여구는 쓰지 않고, 100점 미만이면 승인대기로 올리지 않고 다시 씁니다.",
        f"**현재 상태** 상금 {prize} · {state}",
        "",
        "**예상 질문 10개(유형별 2개)**",
        "| 유형 | 질문 | 답변 첫 문장 골격 |",
        "|---|---|---|",
        "| 문제 정의 | 이 문제가 왜 지금인가요 | 지금은 (수치)라서 (누가) (무엇을) 못 합니다 |",
        "| 문제 정의 | 실제로 겪은 일인가요 | (누가) (언제) (어떻게) 겪은 일에서 시작했습니다 |",
        "| 차별성 | 기존 방식과 무엇이 다른가요 | 기존은 (방식)인데, 저희는 (한 가지)만 바꿨습니다 |",
        "| 차별성 | 비슷한 서비스가 이미 있는데요 | 있습니다. 다만 (조건)에서는 동작하지 않습니다 |",
        "| 실현성 | 6개월 안에 가능한가요 | 1단계 (범위)만 먼저 하고, 2단계는 (조건)이 되면 갑니다 |",
        "| 실현성 | 돈은 얼마나 드나요 | 시작은 0원으로 (도구)만 씁니다. 유료가 필요한 지점은 (곳)입니다 |",
        "| 검증 | 숫자는 어떻게 확인했나요 | (데이터 출처·기간)로 (방법)을 돌려 (결과)를 봤습니다 |",
        "| 검증 | 실패하면 어떻게 되나요 | 실패해도 (자산)이 남습니다 — (문서·데이터·코드) |",
        "| 권리 | 결과물 권리는 어떻게 되나요 | 창작자에게 100% 남기고, 주최 측에는 소개 목적만 허락합니다 |",
        "| 확장 | 다음 단계는 무엇인가요 | (첫 적용처) 1곳에서 (지표)를 확인한 뒤 (다음 적용처)로 갑니다 |",
        "",
        "**답변 규칙 3가지**",
        "1. 첫 문장에 결론, 두 번째 문장에 근거, 세 번째 문장에 다음 행동. 3문장을 넘기지 않습니다.",
        "2. 모르는 것은 '확인해서 정리해 보내드리겠습니다'로 끝냅니다(그 자리에서 지어내지 않습니다).",
        "3. 숫자는 출처와 기간을 함께 말합니다.",
        "",
        "**3분 발표 구성**",
        "| 구간 | 내용 | 준비물 |",
        "|---|---|---|",
        "| 0:00~0:20 | 문제 한 문장 + 지금 손해 | 사진 1장 |",
        "| 0:20~1:00 | 해법이 바꾸는 한 가지 | 화면 1장 |",
        "| 1:00~1:50 | 검증 결과(표) | 표 1장 |",
        "| 1:50~2:30 | 실현 계획·0원 예산 | 일정표 |",
        "| 2:30~3:00 | 권리·확장·마무리 한 문장 | 없음 |",
        "",
        "**감점 방지 6항목**",
        "- [ ] 공고의 제출 형식(페이지 수·파일명·용량) 재확인",
        "- [ ] 실명·연락처 등 개인정보가 본문에 남아 있지 않은지",
        "- [ ] 확인하지 않은 수치에 가정 표기",
        "- [ ] 다른 사람 이미지·글 미사용(자체 제작분만)",
        "- [ ] 배점표 항목별 1:1 대응·실제 근거(수치·출처) 100점 확인 — 미달이면 승인대기 금지, 재생성",
        "- [ ] 발표 시간 초과 없음(연습 2회)",
        "- [ ] 권리 이전 조항 확인(있으면 대표 승인 전 제출 금지)",
    ])


def _contest_submit_body(o: dict, slot: int, track: str, now: datetime) -> str:
    """3겹 — 제출 실행 팩(서류·파일명·형식검사·메일 문안·기록)."""
    title = o["title"]
    when = (o.get("when") or "").strip()
    dday = _dday_text(when, now) if when else "공고 원문 확인"
    url = o.get("url") or ""
    return "\n".join([
        f"**이 카드에서 하는 일** 「{title}」을 실제로 접수합니다. 서류 목록부터 파일명·형식검사·제출 메일 문안·제출 후 기록까지 한 번에 처리합니다.",
        f"**접수처** {url or '공고 원문 확인'} · **공고 마감 표기** {when[:10] if when else '공고 원문 확인'} ({dday})",
        "",
        "**제출 서류 목록**",
        "| 순서 | 서류 | 준비 상태 | 비고 |",
        "|---|---|---|---|",
        "| 1 | 참가 신청서 | 공고 양식 사용 | 서명란 확인 |",
        "| 2 | 기획서·제안서 본문 | 초안 완료 | 페이지 수·용량 확인 |",
        "| 3 | 요약 1장 |  | 심사 첫 화면 |",
        "| 4 | 시연·화면 캡처 |  | 개인정보 가림 |",
        "| 5 | 개인정보 수집·이용 동의 | 공고 양식 | 필수/선택 구분 |",
        "| 6 | 권리 고지문 | 본문 맨 끝 | 글자 그대로 넣기 |",
        "",
        "**파일명 규칙(공고에 규칙이 있으면 공고가 우선)**",
        "- 기획서: 공모전명_기획서_[이름]_제출일.pdf",
        "- 요약: 공모전명_요약1장_[이름].pdf",
        "- 캡처: 공모전명_시연_01.png (번호 두 자리)",
        "- 한글 파일명이 거부되면 영문으로 바꾸고, 본문 첫 장에 한글 제목을 적습니다.",
        "",
        "**형식 검사 10항목**",
        "1. 페이지 수가 공고 기준 이내인가",
        "2. 파일 용량이 제한 이내인가(압축은 이미지만)",
        "3. PDF로 변환했을 때 글꼴이 깨지지 않는가",
        "4. 표·이미지가 페이지 밖으로 넘치지 않는가",
        "5. 개인정보(주민번호·계좌·연락처)가 본문에 없는가",
        "6. 다른 사람 저작물이 없는가",
        "7. 권리 고지문이 맨 끝에 있는가",
        "8. 목차·쪽번호가 맞는가",
        "9. 파일명 규칙을 지켰는가",
        "10. 제출 후 다시 내려받아 열어 봤는가",
        "",
        "**제출 메일 문안(그대로 수정해서 사용)**",
        "제목: [공모전명] 출품작 제출 — 장평세",
        "본문:",
        "안녕하세요. [공모전명] 담당자님.",
        "[작품명]을 아래와 같이 제출합니다.",
        "- 참가 신청서 / 기획서 / 요약 1장 / 시연 캡처 (총 4개 파일, 압축 1개)",
        "- 파일 용량: (  )MB · 제출 마감: (  )",
        "확인 부탁드립니다. 감사합니다.",
        "장평세 · (연락처) · (이메일)",
        "",
        "**제출 후 기록**",
        "| 제출일 | 접수처 | 파일 수 | 접수 확인 | 후속 일정 |",
        "|---|---|---|---|---|",
        "|  |  |  | 메일 회신·사이트 표시 | 결과 발표일 |",
        "",
        "**주의** 공고에 권리 귀속·양도·독점 조항이 있으면 제출 전에 대표 승인을 받습니다(아래 권리 점검 참조).",
    ])


def _growth_outreach_body(o: dict, slot: int, track: str, now: datetime) -> str:
    """2겹 — 첫 접촉 팩. 카드 주제에 맞는 문안만 붙인다(온라인 제휴 ≠ 매장 방문).

    2026-12-13 대표 지시: "엉뚱한 주제로 현실성없는 내용" 제거.
    제휴·어필리에이트·스토어·블로그 카드에 동네 매장 방문 문안을 붙이면 그 자체가 불량이다.
    """
    title = o["title"]
    cta_label, cta_url = _first_cta(o)
    online = bool(re.search(r"제휴|어필리에이트|affiliate|appsumo|partnerstack|impact|saas|블로그|영문|온라인|"
                            r"스토어|검로드|gumroad|크티|마플샵|계산기|웹툴|쿠팡|아마존", title, re.I))
    head = [
        f"**이 카드에서 하는 일** 「{title}」 제안을 실제 연락으로 바꿉니다. 상대를 정하고, 첫 문장을 만들고, 1장 제안으로 이어 붙입니다.",
        f"**분야** {track}",
        "",
    ]
    if online:
        body = [
            "**대상 정리(2곳부터 — 제휴 프로그램·파트너 담당)**",
            "| 대상 | 왜 이곳인가 | 연락 경로 |",
            "|---|---|---|",
            "| 1곳 | 우리 상품군과 같은 고객을 모은다 | 프로그램 신청 페이지 · 제휴 담당 이메일 |",
            "| 2곳 | 우리 채널(블로그·핀·유튜브)과 형식이 맞는다 | 사이트 하단 `Affiliates`·`Partners` 링크 |",
            "",
            "**신청 전에 확인하는 3가지(화면에서 직접)**",
            "- 승인 조건(사이트 트래픽·콘텐츠 기준)이 우리 채널로 충족되는가",
            "- 수수료율·쿠키 기간·정산 최소액(확인한 값만 적는다)",
            "- 금지 행위(자기 구매·가짜 후기·상표 도용) 목록",
            "",
            "**제휴 신청 메일 문안(제목 + 4줄, 값만 교체)**",
            "제목: Affiliate application — MoneyArchiveLab (finance templates & ebooks)",
            "1. 사이트·채널: (우리 블로그·핀·유튜브 주소)",
            "2. 무엇을 하는 곳인가: 재테크 엑셀·노션 트래커와 전자책을 직접 만들어 파는 1인 스토어",
            "3. 어떻게 소개할 것인가: 실제 사용 화면·계산 예시 중심 글 1편(과장·보장 표현 없음)",
            "4. 링크: (대표 상품 1개 URL) — 계약서·세금 서류 진행 방법 문의",
            "",
            "**1장 제안 구성(5줄)**",
            "1. 우리 채널 한 줄(누가 보는지) 2. 소개할 상품·프로그램 한 줄 3. 독자에게 남는 것 한 줄",
            "4. 수수료·정산 조건(확인한 값) 5. 다음 한 걸음(승인 링크·서류)",
            "",
            "**규칙**",
            "- 같은 곳에 하루 1회만 보내고, 3일 뒤 후속 1회로 끝냅니다.",
            "- 승인 전에는 수익을 단정하지 않고, 자기 구매로 수수료를 만들지 않습니다.",
        ]
    else:
        body = [
            ("**플랫폼 외주 항목** — 크몽·돌파구처럼 문의가 들어오는 채널이면 아래 ①②를 '첫 답장'으로 바꿔 씁니다. "
             "첫 답장 3문장: ① 문의 감사 + 납기 확인 ② 작업 범위(무엇을·몇 장·몇 회 수정) ③ 견적 1장 링크."
             if any(k in title for k in SOC_INBOUND_KEYS) else
             "**대상 정리(3곳부터)**"),
            "| 대상 | 왜 이 사람인가 | 연락 경로 |",
            "|---|---|---|",
            "| 1곳 | 이미 비슷한 일을 하고 있다 | 홈페이지 문의·DM |",
            "| 2곳 | 규모가 작아 결정이 빠르다 | 전화·방문 |",
            "| 3곳 | 소개로 닿을 수 있다 | 지인 소개 |",
            "",
            "**첫 접촉 문안 3안(값만 바꿔 사용)**",
            "1. 문자·DM(3문장)",
            "   \"안녕하세요, {상호} 사장님. {지역}에서 {업종} 관련 일을 하고 있습니다. \"",
            "   \"{상호} 매장에서 {관찰한 것 1가지}를 보고 연락드렸습니다. \"",
            "   \"{제안 한 줄} — 5분이면 설명드릴 수 있는데, 언제가 편하실까요?\"",
            "2. 메일(제목 + 4줄)",
            "   제목: {상호} {제안 한 줄} — 1장으로 정리해 왔습니다",
            "   본문: 무엇을 / 왜 이곳인지 / 얼마·기간 / 다음 한 걸음. 링크는 1개만.",
            "3. 방문(30초 말하기)",
            "   \"이거 하나만 보여드리고 갈게요\" → 1장 제안을 손에 들고 30초 안에 끝냅니다.",
            "",
            "**1장 제안 구성(5줄)**",
            "1. 지금 상황 한 줄(상대가 겪는 것)",
            "2. 제안 한 줄(무엇을 해주는지)",
            "3. 결과 한 줄(무엇이 달라지는지 — 확인 가능한 것만)",
            "4. 비용·기간 한 줄(0원부터 시작 가능한 범위 포함)",
            "5. 다음 한 걸음(언제 5분 통화)",
            "",
            "**규칙**",
            "- 하루 3곳까지만 연락합니다(답장을 받을 시간을 남깁니다).",
            "- 3일 뒤 후속 1회, 그 뒤로는 보내지 않습니다.",
            "- 거절하면 대안 1개만 제시하고 끝냅니다(재차 요청 금지).",
        ]
    tail = [
        "",
        f"**연결** {cta_label}" + (f" — {cta_url}" if cta_url else ""),
        "",
        "**0원 원칙** 광고비·대행비 없이, 이미 있는 채널(문자·메일·DM·방문)만 씁니다.",
    ]
    return "\n".join(head + body + tail)


def _growth_followup_body(o: dict, slot: int, track: str, now: datetime) -> str:
    """3겹 — 후속·성과 점검 팩(3·7·14일 관리)."""
    title = o["title"]
    return "\n".join([
        f"**이 카드에서 하는 일** 「{title}」 연락이 나간 뒤의 관리입니다. 답장·계약·재문의를 표로 남겨, 같은 실수를 반복하지 않습니다.",
        f"**분야** {track}",
        "",
        "**3·7·14일 점검표**",
        "| 시점 | 할 일 | 남길 기록 |",
        "|---|---|---|",
        "| 3일 | 후속 1회(같은 실에 한 줄만 추가) | 보낸 시각·문안 |",
        "| 7일 | 결과 확인(회신·거절·무응답) | 상대 반응 한 줄 |",
        "| 14일 | 재접촉 여부 결정 | 다음 분기 후보로 옮길지 |",
        "",
        "**지표 4개**",
        "1. 회신율 = 회신 수 ÷ 연락 수",
        "2. 상담 전환 = 5분 통화 수 ÷ 회신 수",
        "3. 계약 전환 = 계약 수 ÷ 상담 수",
        "4. 재문의 = 같은 상대가 다시 물어본 수",
        "",
        "**기록 양식**",
        "| 날짜 | 대상 | 경로 | 문안 | 반응 | 다음 |",
        "|---|---|---|---|---|---|",
        "|  |  | 문자·메일·방문 | 1·2·3안 | 회신·거절·무응답 | 3일·7일·종료 |",
        "",
        "**중단·전환 기준**",
        "- 10곳에 보내 회신 0이면 문안을 바꿉니다(대상은 그대로).",
        "- 20곳에 회신 0이면 대상을 바꿉니다.",
        "- 상담은 오는데 계약이 0이면 1장 제안의 3번(결과) 문장을 고칩니다.",
        "",
        "**다음 단계로 넘길 것**",
        "- 회신이 온 대상은 이 팩에서 제외하고 별도 관리표로 옮깁니다.",
        "- 거절 사유는 한 줄로 남겨, 다음 접촉에 반영합니다.",
        "",
        "**금지** 같은 상대에게 반복 발송, 실적을 부풀린 제안, 확인하지 않은 후기 인용.",
    ])


_WAVE_BODY = {
    ("content", 2): _content_publish_body,
    ("content", 3): _content_series_body,
    ("storefront", 2): _store_detail_body,
    ("storefront", 3): _store_price_body,
    ("contest", 2): _contest_review_body,
    ("contest", 3): _contest_submit_body,
    ("growth", 2): _growth_outreach_body,
    ("growth", 3): _growth_followup_body,
}


def _wave_body(category: str, o: dict, slot: int, track: str, now: datetime, wave: int) -> str:
    """웨이브별 본문 — 1겹은 원본 초안, 2·3겹은 단계별 실행·점검 팩."""
    if wave <= 1:
        return o["body"]
    fn = _WAVE_BODY.get((category, wave))
    return fn(o, slot, track, now) if fn else o["body"]


REFERRAL_SLOTS = ["카카오톡 상태메시지", "인스타그램 스토리", "블로그 글 하단", "단톡방 공지", "크몽 프로필 소개"]
REFERRAL_ANGLES = [
    ("피클 친구추천 — 1분 안에 보내는 3종 문구",
     "추천 링크를 받은 친구가 가입을 마치면 나와 친구 모두에게 전체 초기화 티켓이 들어옵니다. "
     "과장 없이 '쓰고 있다'는 사실만 전달합니다."),
    ("피클 친구추천 — 단골·지인에게 부담 없이 보내는 문장",
     "매일 쓰는 AI 비서인데 하루 한도를 늘리는 방법이 추천이라고 짧게 알립니다. "
     "링크는 내 추천 링크만 쓰고, 상대가 원하지 않으면 더 보내지 않습니다."),
    ("피클 친구추천 — 블로그·프로필 하단 고정 문구",
     "글을 다 읽은 사람이 자연스럽게 누를 수 있는 한 문단. 링크는 하나만, 보상은 실제 제도대로만 적습니다."),
]


# ── 🌐 글로벌 신생 무인자동화 상품 발굴 (2026-12-12 대표 지시 #30052) ──────────
# 매 회차 전 세계의 '무인으로 돌아가는' 디지털 상품·제휴·수익원을 하나씩 새로 발굴해
# 다른 트랙과 동시다발로 병렬 가동한다. 원칙: 0원 시작 · 자체 제작 · 로그인은 사람 · 실명 비노출.
# 가격·수수료·모집 여부는 변동되므로 카드에는 '확인할 곳'을 적고, 확인 전 값은 단정하지 않는다.
GLOBAL_ANGLES = [
    ("Gumroad 무인 디지털 상품 — 이번 주 새 카테고리",
     "Gumroad", "https://gumroad.com/discover",
     "Gumroad Discover에서 이번 주 새로 뜨는 디지털 상품 카테고리 3개를 보고, 그중 우리가 0원으로 만들 수 있는 것 1개를 고른다.",
     "노션/엑셀 템플릿·체크리스트·프린터블 1종을 자체 제작해 $9로 올린다(이미 있는 상품은 리메이크 금지).",
     "건당 $3~$9 · 수수료는 Gumroad 정책 확인 · 추가 비용 0원"),
    ("PromptBase 프롬프트 팩 — 수요 있는 용도만",
     "PromptBase", "https://promptbase.com",
     "PromptBase에서 판매 중인 프롬프트 팩의 용도(마케팅·이커머스·디자인)를 보고, 아직 비어 있는 용도 1개를 고른다.",
     "그 용도 전용 프롬프트 30종을 자체 작성하고, 결과 예시 3개를 붙여 팩으로 등록한다.",
     "팩당 $4.99~$9.99 · 심사 후 판매 · 제작비 0원"),
    ("Etsy 디지털 플래너·트래커 — 검색 수요 확인 후 1종",
     "Etsy", "https://www.etsy.com/market/digital_planner",
     "Etsy에서 최근 리뷰가 붙는 디지털 플래너·트래커 유형을 보고, 우리가 만들 수 있는 것 1개를 고른다.",
     "PDF·굿노트 속지 1종을 자체 디자인해 등록한다(타인 템플릿 모방 금지).",
     "건당 $3~$12 · 등록 수수료·거래 수수료는 Etsy 정책 확인"),
    ("AppSumo 제휴 — 승인 후 건당 수수료",
     "AppSumo", "https://appsumo.com/partners/",
     "AppSumo 제휴 프로그램의 현재 모집 여부와 수수료율을 확인하고, 우리 블로그·유튜브와 맞는 툴 1개를 고른다.",
     "그 툴의 소개 글 1편(실사용 후기 아님·기능 설명 중심)을 쓰고 제휴 링크를 넣는다.",
     "건당 수수료율은 프로그램 화면 확인 · 가입 0원"),
    ("SaaS 제휴 프로그램 — PartnerStack·Impact 등록 후보 2곳",
     "PartnerStack", "https://partnerstack.com",
     "PartnerStack·Impact·Awin에서 1인 미디어도 승인되는 프로그램 2곳을 찾아 신청 조건을 적는다.",
     "승인되면 블로그 글 1편과 리틀리 링크에 제휴 링크를 넣는다.",
     "승인 후 건당 수수료 · 신청 0원"),
    ("itch.io 게임·개발 에셋 — 자체 제작 에셋",
     "itch.io", "https://itch.io",
     "itch.io에서 수요가 있는 에셋 유형(아이콘·사운드·UI 킷)을 보고, 우리가 만들 수 있는 것 1개를 고른다.",
     "아이콘 24종 또는 UI 킷 1세트를 자체 제작해 무료·유료 버전으로 올린다.",
     "세트당 $3~$10 · 플랫폼 수수료는 설정에서 조정"),
    ("Payhip·Ko-fi 디지털 숍 — 두 번째 진열장",
     "Payhip", "https://payhip.com",
     "Payhip·Ko-fi 중 수수료가 낮은 쪽을 확인해 두 번째 진열장을 연다.",
     "이미 만든 전자책·템플릿 3종을 그대로 올리고 리틀리에 링크를 추가한다.",
     "수수료는 무료 플랜 정책 확인 · 추가 제작비 0원"),
    ("Amazon KDP 로우콘텐츠 — 자체 편집 저작물",
     "Amazon KDP", "https://kdp.amazon.com",
     "KDP 로우콘텐츠(노트·플래너·로그북) 중 우리가 만들 수 있는 주제 1개를 고른다.",
     "내지 100쪽 내외를 자체 편집해 표지까지 만들어 등록한다(타인 표지·이미지 금지).",
     "로열티 35~70% · 인쇄비는 주문 발생 시 차감"),
    ("Fiverr·Upwork 자동화 외주 — 달러 단가 상품",
     "Fiverr", "https://www.fiverr.com",
     "Fiverr에서 'automation·spreadsheet·notion' 카테고리의 인기 상품 구성을 보고, 우리 상품 1개를 정한다.",
     "엑셀·구글시트 자동화 1건 상품을 만들고, 작업 샘플 1개를 첨부한다(남의 작업물 금지).",
     "건당 $30~$120 · 수수료는 플랫폼 정책"),
    ("Algora·GitHub Bounty — 코드 바운티",
     "Algora", "https://algora.io/bounties",
     "Algora·GitHub Bounties에서 @wewinjps로 참여 가능한 오픈소스 바운티 2건을 찾는다.",
     "조건(언어·테스트·기한)을 확인하고, 0원으로 풀 수 있는 1건에 착수한다.",
     "건당 $50~$500 · 지급은 플랫폼 정산"),
    ("microstock 확장 — Adobe Stock 외 1곳",
     "Adobe Stock", "https://contributor.stock.adobe.com",
     "Adobe Stock 외에 무료 가입 가능한 microstock 1곳(예: Dreamstime·Freepik Contributor)의 조건을 확인한다.",
     "이미 만든 시리즈 10장을 같은 키워드 세트로 올린다.",
     "장당 $0.1~$1 · 가입 0원"),
    ("해외 제휴 마켓 — CJ·링크프라이스 등 국내외 CPA",
     "링크프라이스", "https://www.linkprice.com",
     "국내외 CPA 네트워크에서 1인 미디어도 승인되는 캠페인 2개를 찾아 조건을 적는다.",
     "승인되면 블로그·핀터레스트 글 1편에 해당 링크를 넣는다.",
     "건당 수수료 · 가입 0원"),
]


def build_global_discovery(slot: int, now: datetime) -> dict:
    """회차마다 글로벌 무인자동화 수익원 1건을 새로 발굴한다(같은 각도는 12회차 뒤 재등장)."""
    stamp = now.strftime('%m%d%H%M')
    title, market, url, angle, product, money = GLOBAL_ANGLES[slot % len(GLOBAL_ANGLES)]
    body = "\n".join([
        "▸ 시작",
        f"이번에 확인할 곳: **{market}** — {title}",
        f"· 왜 지금: {angle}",
        f"· 만들 것: {product}",
        f"· 수익 구조: {money}",
        "",
        "▸ 실행 (오늘 30분)",
        f"1. {url} 를 열어 위 조건(수요·모집 여부·수수료)을 직접 확인하고 화면을 저장한다.",
        "2. 우리가 이미 가진 재료(전자책·템플릿·프롬프트·이미지) 중 이 시장에 맞는 것 1개를 고른다.",
        "3. 새로 만들 것이면 30분 안에 만들 수 있는 최소 버전으로 만든다(표지·설명·가격 3줄).",
        "4. 등록은 사람이 직접 누른다 — 자동화는 문안·이미지 준비까지만.",
        "",
        "▸ 점검",
        "· 등록 후 48시간 안에 조회·클릭을 확인하고, 반응이 없으면 다음 시도에서 각도를 바꾼다.",
        "· 남의 상품·문구·이미지를 복제하지 않는다(저작권 0건). 가격·수수료는 확인한 값만 적는다.",
        "· 결제·구독이 필요한 단계는 하지 않는다(0원 원칙).",
    ])
    # 🌐 실시간 근거 — 추측 대신 오늘 열리는 기사·공고 링크를 카드에 붙인다(캐시 60분, 실패하면 생략).
    try:
        import web_grounding as WG
        g = WG.cached_brief(f"{market} {title}", limit=4)
        if g:
            body += g
    except Exception:                             # noqa: BLE001 - 근거 수집 실패가 카드 생성을 막지 않는다
        pass
    return {
        "id": f"pr-global-{stamp}",
        "kind": "글로벌 발굴",
        "category": "growth",
        "track": "🌐 글로벌 무인자동화",
        "title": f"🌐 글로벌 무인자동화 발굴 — {market}: {title}",
        "body": body,
        "cta": [{"label": market + " 열기", "url": url}],
        "tags": ["글로벌", "무인자동화", "신규수익", market],
        "est_min": 30,
        "made_at": now.isoformat(timespec="seconds"),
        "up": {"site": market,
               "how": f"{url} 열기 → 모집·수수료 조건 확인 → 자체 상품 1종 등록 → 링크·조회 기록",
               "proof": f"{market} 상품 URL + 조회·클릭 수",
               "safety": safety_for(market)},
    }


# ── 지원금 탐색 (2026-12-13 대표 지시: 연쇄 분야에 '지원금 탐색' 포함) ──────────
#   공고 금액·마감을 지어내지 않는다. 확인할 공식 창구와 확인 항목만 카드로 만든다.
#   실제 신청·접수는 외부 로그인·본인인증이 필요하므로 피클(blocked-for-pickle) 몫이다.
FUNDING_PORTALS = [
    ("기업마당", "https://www.bizinfo.go.kr", "지원사업 공고 — 소상공인·중소기업·1인 창업"),
    ("K-Startup", "https://www.k-startup.go.kr", "창업지원사업 공고 — 사업화·멘토링·보육"),
    ("소상공인24", "https://www.sbiz24.kr", "소상공인 정책자금·경영지원"),
    ("대구광역시", "https://www.daegu.go.kr", "지역 지원사업·보조금 공고"),
]


# ── 고전 완역 — '현시점 실수요·인기순' 선택 (2026-12-13 대표 지시) ────────────────
#   아무 고전이 아니라 ① 지금 팔리는(역주행) 고전 ② Gutenberg 최근 30일 다운로드 순위
#   순으로 고른다. 근거(순위·다운로드 수·수집 시각)를 카드 본문에 그대로 적는다.
CLASSIC_FALLBACK = [
    {"ko": "하루 24시간을 쓰는 법", "en": "How to Live on 24 Hours a Day", "author": "아놀드 베넷",
     "year": "1908", "gid": 2273, "rank": None, "downloads": None, "in_bestseller": ""},
    {"ko": "생각하는 대로", "en": "As a Man Thinketh", "author": "제임스 앨런",
     "year": "1903", "gid": 4507, "rank": None, "downloads": None, "in_bestseller": ""},
]


def classic_demand(now: datetime | None = None) -> dict:
    """인기순 고전 목록을 읽는다(없거나 실패하면 내장 목록 — 숫자 없이)."""
    try:
        import top50 as T50
        doc = T50.classics(limit=8)
        if doc.get("items"):
            return doc
    except Exception:                                     # noqa: BLE001
        pass
    return {"updated_at": "", "source": "내장 목록(피드 미확인)", "items": list(CLASSIC_FALLBACK)}


def build_classic_demand(slot: int, now: datetime) -> list[dict]:
    """회차마다 인기순 상위 고전 2종으로 '번역·해설 3장' 생산 카드를 만든다."""
    doc = classic_demand(now)
    pool = doc.get("items") or []
    ranked = [c for c in pool if c.get("rank")]
    pick_pool = ranked or pool
    if not pick_pool:
        return []
    out = []
    for k in range(min(2, len(pick_pool))):
        c = pick_pool[(slot + k) % len(pick_pool)]
        ko = str(c.get("ko") or c.get("en") or "고전")
        author = str(c.get("author") or "지은이 미상")
        year = str(c.get("year") or "")
        gid = c.get("gid")
        rank, dl = c.get("rank"), c.get("downloads")
        basis = []
        if rank:
            basis.append("Project Gutenberg 최근 30일 다운로드 **%d위**(%s회)" % (rank, format(dl or 0, ",")))
        if c.get("in_bestseller"):
            basis.append("지금 TOP50 피드에서 판매 중 — %s" % c["in_bestseller"])
        if not basis:
            basis.append("순위권 밖 스테디셀러 후보 — 다음 회차에 순위 재확인")
        why = " · ".join(basis)
        body = "\n".join([
            "**원저 정보(퍼블릭 도메인)**",
            "· 『%s』(%s, %s) — Project Gutenberg #%s" % (c.get("gt_title") or c.get("en") or ko, author, year or "연도 미상", gid),
            "· 선정 근거(현시점 실수요·인기순): %s · 확인 %s" % (why, (doc.get("updated_at") or "")[:10] or "이번 회차"),
            "· 원문·번역 상태: 원문은 퍼블릭 도메인. 번역·해설·예시·표는 전부 이번에 새로 만든다(남의 번역문 사용 금지).",
            "",
            "**이번 상품(3장 구성안)**",
            "1. 1장 **핵심 개념 3개** — 원문에서 오늘 독자가 바로 쓸 수 있는 문장만 골라 우리말로 옮기고, 한 문장씩 해설을 붙인다.",
            "2. 2장 **오늘 적용 3단계** — 독자가 오늘 30분 안에 해 볼 수 있는 행동으로 바꾼다(예: 기록표 1장, 체크 3개).",
            "3. 3장 **표·체크리스트** — 7일 기록표와 자주 막히는 지점 3가지와 대응.",
            "",
            "**번역 원칙**",
            "· 직역을 기본으로 하되 지금 쓰는 생활 어휘로 바꾼다(시대가 지난 예시는 같은 뜻의 현대 사례로).",
            "· 원문 인용은 장마다 3문장 이내, 해설을 더 길게 둔다. 인용한 판본·출처를 표지 다음 장에 적는다.",
            "· 애매한 문장은 의역임을 밝히고 원문을 함께 적는다(독자가 확인할 수 있게).",
            "",
            "**저작권 검증**",
            "· 원저자 사망 후 70년이 지난 퍼블릭 도메인 원문만 쓴다(Gutenberg 판본 연도 표기).",
            "· 표지·삽화·예시는 자체 제작(외부 이미지 0건). '공식 해설판 아님'을 표지에 명시한다.",
            "",
            "▸ 실행",
            "- 1장 초안(원문 3문장 + 해설 300자) → 2장 행동 3단계 → 3장 7일 표 → 표지·목차 → 검로드·크티 업로드",
            "▸ 점검",
            "- 7일 뒤 조회·클릭·구매를 표로 남기고, 팔린 문장·안 팔린 문장을 한 줄씩 기록해 다음 권 구성에 반영한다.",
        ])
        out.append({
            "id": "cd-%s-%s" % (gid or "x", now.strftime('%m%d%H%M')),
            "kind": "번역·해설 장",
            "category": "content",
            "track": "번역 명저",
            "title": "고전 완역 — 『%s』(%s) 3장 해설판%s" % (
                ko, author, (" · Gutenberg 30일 %d위" % rank) if rank else " · 스테디셀러 후보"),
            "body": body,
            "cta": [{"label": "검로드 번역 명저", "url": "https://moneyarchivelab.gumroad.com"},
                    {"label": "크티 전자책 전체", "url": "https://ctee.kr/place/moneyarchivelab"}],
            "tags": ["번역", "퍼블릭도메인", "고전", ko],
            "est_min": 70,
            "made_at": now.isoformat(timespec="seconds"),
            "demand": {"rank": rank, "downloads": dl, "in_bestseller": c.get("in_bestseller") or "",
                       "source": doc.get("source") or "", "checked_at": doc.get("updated_at") or ""},
            "up": upload_plan("content", "번역 명저"),
        })
    return out


def build_funding_scan(slot: int, now: datetime) -> dict:
    """회차마다 지원금·정책 공고 확인 카드 1건 — 확인 창구를 돌아가며 앞세운다.

    금액·마감일은 적지 않는다(확인 전 단정 금지). 대신 '무엇을 보고 무엇을 남기는지'를
    정해 두어, 다음 회차에 같은 공고를 다시 조사하는 일이 없게 한다.
    """
    stamp = now.strftime('%m%d%H%M')
    order = [FUNDING_PORTALS[(slot + i) % len(FUNDING_PORTALS)] for i in range(len(FUNDING_PORTALS))]
    focus = order[0]
    rows = "\n".join(f"| {name} | {url} | {what} |" for name, url, what in order)
    body = "\n".join([
        "▸ 시작",
        f"이번 회차 확인 창구: **{focus[0]}** — {focus[2]}",
        "",
        "**확인 창구 4곳(순서대로)**",
        "| 창구 | 주소 | 무엇을 보나 |",
        "|---|---|---|",
        rows,
        "",
        "▸ 실행 (오늘 20분)",
        f"1. {focus[1]} 를 열어 '지원사업 공고' 목록에서 오늘 기준 **접수 중**인 것만 본다.",
        "2. 조건 4개를 표로 적는다: ① 지원 대상(업종·규모·지역) ② 지원 내용 ③ 접수 기간 ④ 제출 서류.",
        "3. 우리 상황(1인 사업·온라인 판매·콘텐츠 제작)에 맞는 것 0~2건만 남긴다 — 안 맞으면 버린다.",
        "4. 남긴 건은 제목·마감일·공고 주소를 그대로 저장한다(금액은 공고 원문 표기만 인용).",
        "5. 신청·접수는 로그인·본인인증이 필요하므로 자동으로 누르지 않고 대기열로 넘긴다.",
        "",
        "▸ 점검",
        "· 같은 공고를 다시 조사하지 않도록 '확인일·공고번호·결론(대상/비대상)'을 남긴다.",
        "· 마감 7일 전 공고는 최우선으로 올리고, 지난 공고는 목록에서 지운다.",
        "· 금액·자격은 공고 원문에 적힌 값만 쓴다 — 요약 블로그·카페 값은 근거로 쓰지 않는다.",
        "· 지원금은 '받는 돈'이 아니라 '쓰는 계획'으로 심사된다 — 신청서에는 항목별 단가 근거를 붙인다.",
    ])
    return {
        "id": f"pr-funding-{stamp}",
        "kind": "지원금 탐색",
        "category": "growth",
        "track": "지원금·정책 공고",
        "title": f"지원금 탐색 — {focus[0]} 접수 중 공고 확인 + 대상 판정표",
        "body": body,
        "cta": [{"label": "기업마당 공고 열기", "url": "https://www.bizinfo.go.kr"},
                {"label": "지원금·연말정산 가이드", "url": "https://www.groble.im/products/kWwmFx"}],
        "tags": ["지원금", "정책자금", "소상공인", "공고확인"],
        "est_min": 20,
        "made_at": now.isoformat(timespec="seconds"),
        "up": {"site": focus[0],
               "how": f"{focus[1]} 열기 → 접수 중 공고 확인 → 대상·기간·서류 표 작성 → 로그인 필요 건은 대기열로",
               "proof": "공고번호·마감일·공고 URL",
               "safety": safety_for("공모전 공식 접수 페이지")},
    }


def referral_cycle(now: datetime | None = None) -> dict:
    """피클 친구추천 링크의 7일 점검 주기를 계산한다(2026-12-12 대표 지시 #30104).

    ① 7일마다 링크가 실제로 열리는지 ② 가입·티켓 지급이 늘었는지 ③ 문구·게시 위치를 바꿀지를 본다.
    링크 자체는 만료 공지가 없지만, 7일 주기로 열어 보는 것이 '리셋 관리'의 최소선이다.
    """
    now = now or datetime.now(KST)
    cfg = referral_cfg()
    today = now.date()
    days = (today - REFERRAL_ANCHOR).days
    cycle_day = days % REFERRAL_CHECK_DAYS          # 0 이면 점검일
    due = cycle_day == 0
    next_check = today if due else today + timedelta(days=REFERRAL_CHECK_DAYS - cycle_day)
    return {
        "link": cfg["url"],
        "code": cfg["code"],
        "version": int(cfg.get("version") or 1),
        "code_updated_at": cfg.get("updated_at", ""),
        "check_days": REFERRAL_CHECK_DAYS,
        "anchor": REFERRAL_ANCHOR.isoformat(),
        "today": today.isoformat(),
        "cycle_day": cycle_day + 1,                  # 1~7
        "is_check_day": due,
        "next_check": next_check.isoformat(),
        "status": "오늘 점검일" if due else f"{REFERRAL_CHECK_DAYS - cycle_day}일 뒤 점검",
        "how": "① 링크를 새 창에서 열어 '피클 초대장' 페이지가 뜨는지 ② 피클 앱 → 사용량 → 초기화 티켓 획득 이력이 늘었는지 "
               "③ 그 주에 쓴 문구·게시 위치를 바꿀지 — 이 3가지만 7일마다 확인한다.",
        "reset": "친구가 링크로 가입을 마치면 나와 친구 모두에게 전체 초기화 티켓이 들어온다. "
                 "티켓은 그날 바로 쓰지 말고 하루 업무가 몰릴 때 쓰면 한도를 두 배로 쓴다.",
    }


def build_referral(slot: int, now: datetime) -> dict:
    """피클 친구추천 카드 — 실제 초대 링크(2026-12-12 확인)를 문구에 그대로 넣는다."""
    stamp = now.strftime('%m%d%H%M')
    title, intro = REFERRAL_ANGLES[slot % len(REFERRAL_ANGLES)]
    place = REFERRAL_SLOTS[slot % len(REFERRAL_SLOTS)]
    cyc = referral_cycle(now)
    link = cyc["link"]
    code = cyc["code"]
    body = "\n".join([
        "▸ 초안",
        intro,
        f"내 초대 링크: {link} (코드 {code} · v{cyc['version']} · {cyc['code_updated_at']} 갱신 · 7일마다 재확인)",
        "",
        "문구 3종(그대로 복사 — 코드·링크는 진실 원천 data/referral-config.json 의 실제 값입니다)",
        f"1) {place}: \"요즘 피클이라는 AI 비서랑 일 정리하고 있어. 하루 한도가 있어서 그런데, "
        f"아래 링크로 시작하면 둘 다 초기화 티켓을 받아. 추천코드 {code} · 필요할 때만 봐줘 → {link}\"",
        f"2) 짧은 버전: \"AI 비서 피클 써보고 있는데 추천으로 하루 한도가 늘어. 추천코드 {code} · 관심 있으면 이 링크 → {link}\"",
        f"3) 블로그 하단: \"이 글에서 정리한 작업은 피클로 돌리고 있습니다. 추천코드 {code} · 추천 링크로 시작하면 양쪽에 초기화 티켓이 들어옵니다 → {link}\"",
        "▸ 실행",
        f"1. {place}에 위 문구를 그대로 올립니다(링크 클릭 가능 여부는 채널마다 다르니, 링크가 막히는 곳은 프로필·스토리로 보냅니다).",
        "2. 같은 날 여러 곳에 동시에 뿌리지 않습니다 — 하루 1곳, 순서를 돌립니다.",
        f"3. 게시 화면을 캡처해 둡니다. 가입이 확인되면 피클 앱 → 사용량에서 티켓 수량을 확인합니다.",
        "",
        "▸ 점검(7일 주기 — 리셋 관리)",
        f"- 다음 점검일 {cyc['next_check']} (오늘은 주기 {cyc['cycle_day']}/7일차). 링크를 새 창에서 열어 페이지가 뜨는지 확인합니다.",
        "- 티켓 지급 이력이 없으면 문구를 바꿉니다(보상 설명 → 쓰는 장면 1줄로). 그래도 없으면 게시 위치를 바꿉니다.",
        "- 보상은 '친구가 초대 링크로 가입을 마치면 양쪽에 전체 초기화 티켓'으로만 설명합니다. 현금 보상이나 돈을 벌어준다는 표현은 쓰지 않습니다.",
    ])
    return {
        "id": f"pr-ref-{stamp}",
        "kind": "친구추천 팩",
        "category": "growth",
        "track": "피클 친구추천",
        "title": title,
        "body": body,
        "cta": [{"label": "내 초대 링크 열기", "url": link},
                {"label": "피클 앱 열기", "url": REFERRAL_APP}],
        "tags": ["피클", "친구추천", "초대링크"],
        "est_min": 10,
        "referral": cyc,
        "referral_version": cyc["version"],
        "referral_code": code,
        "made_at": now.isoformat(timespec="seconds"),
    }


def build_pickle_promo(slot: int, now: datetime) -> list:
    """🥒 피클 홍보 트랙 — 쇼츠·릴스·틱톡·블로그·스레드 문안을 회차마다 0원으로 한 건씩 만든다.

    문안·영상 파일 안내·링크는 전부 referral_config.promo_items 가 현재 코드로 만든다.
    코드가 바뀌면(version 변경) 발행 대기열의 구코드 카드는 referral_config.sync 가 폐기하고
    이 함수가 다음 회차에 새 코드 카드를 다시 만든다.
    """
    if RC is None:
        return []
    try:
        return RC.promo_items(slot, now, count=1)
    except Exception:                                 # noqa: BLE001 - 홍보 카드가 없어도 회차는 계속
        return []


def _focus_card(app: str, item: dict | None, slot: int, now: datetime,
                kind: str, stamp: str) -> dict:
    """집중 모드 카드 1장 — 공모전 제작 / 승인 요청 / 다음 발굴.

    모든 카드는 **승인 잠금**으로 끝난다(제출·발송·게시는 코드가 막는다).
    """
    label = DC.APP_LABEL.get(app, app) if DC is not None else app
    if item is not None:
        bank = DC.bank_card(item, now) if DC is not None else {"body": "", "title": ""}
        did = str(item.get("id"))
        title = (f"🏆 {item.get('title')} — {label} 제작 패키지" if kind == "제작"
                 else f"🏆 {item.get('title')} — {label} 검수·승인 요청")
        body = bank.get("body") or ""
        body += ("\n\n**이번 회차 작업(" + label + ")** "
                 + ("① 공고 요건·배점표를 원문에서 다시 대조 ② 배점 항목과 1:1로 대응하는 최상급 프리미엄 출품물 제작(0원 도구만) "
                    "③ 규격·오탈자·권리 고지·100점 검수(100점 미만이면 승인대기 금지·재생성) ④ 완성본을 대표 확인 목록에 올리고 멈춘다"
                    if kind == "제작" else
                    "① 완성본 파일·미리보기를 열어 규격·배점 대비 100점 확인 ② 권리 조항 재확인 "
                    "③ 제출 문안 최종 손질(허접한 초안은 승인대기로 올리지 않음) ④ 대표 승인 뒤 사람이 접수 화면에서 제출"))
        if "1등 프리미엄 기준" not in body:
            body += ("\n\n**1등 프리미엄 기준** "
                     + (PG.RULE_KO if PG is not None else
                        "목표는 무조건 1등 — 허접한 초안·일반론·추상적 미사여구·자리표시 금지. "
                        "주최 측 심사 배점표·요강·실제 근거에 맞춘 최상급 프리미엄 퀄리티만 통과.")
                     + " 100점 미만이면 승인대기로 올리지 않고 다시 씁니다.")
        cta = [{"label": "공모전 보드 보기",
                "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"}]
        tags = [t for t in ("공모전", "1순위", str(item.get("scope") or ""), label) if t]
        up = {"site": "🏆 대표 승인 대기 — 제출 금지(자동 제출·발송·게시 차단)",
              "how": ("완성본·검수표를 대표 확인 목록에 올림 → 대표 승인 → 그 뒤에 사람이 접수 화면에서 제출 → "
                      "접수번호·화면 캡처 저장"),
              "proof": "대표 승인 기록(approved_at·approved_by) + 접수번호"}
        extra = {"approval_required": True, "approval_state": "awaiting_ceo",
                 "dawn_id": did, "assigned_to": [app],
                 "deadline_iso": item.get("deadline_iso") or "",
                 "next_action": item.get("next_action") or ""}
        row_id = f"fc-{app}-{did}-{stamp}"
    else:
        title = f"🏆 {label} — 다음 공모전 발굴·요강 검증"
        body = ("**왜 이 카드인가** 배정된 1순위 공모전을 이번 회차에 다 만들었습니다. 멈추지 않고 다음 건을 찾습니다.\n\n"
                "**발굴 소스(0원·무로그인 우선)** 위비티·씽굿·콘테스트코리아·올콘·K-Startup·기업마당·소통24·지자체 공고 / "
                "Devpost·Kaggle·Lablab.ai·DoraHacks·DrivenData·Zindi·HeroX·Challenge.gov·FilmFreeway·AI 영화제.\n\n"
                "**거를 기준** ① 참가비 0원 ② 저작권 양도·독점귀속 없음 ③ 생성형 AI 허용 ④ 개인(만 19세 이상) 참여 가능 "
                "⑤ 마감 2027-02-28 이전 ⑥ 이미 접수한 건 제외(dawn-contests.json·memory 대조).\n\n"
                "**이번 회차 작업** ① 후보 3건을 찾아 제목·주최·마감·상금·자격·권리 조항을 원문에서 확인 "
                "② 통과한 건을 data/dawn-contests.json 에 status=candidate 로 넣기 "
                "③ 원문 확인이 끝난 건만 ready_for_creation 으로 승격 ④ 대표 확인 목록에 보고.\n\n"
                "**금지** 확인되지 않은 마감·상금을 적지 않는다. 권리 양도형은 넣지 않는다. 제출·발송·게시 금지.\n\n"
                "**1등 프리미엄 기준** 목표는 무조건 1등 — 허접한 초안·일반론·추상적 미사여구·자리표시 금지. "
                "주최 측 심사 배점표·요강·실제 근거에 맞춘 최상급 프리미엄 퀄리티만 100점으로 통과한다.")
        cta = [{"label": "공모전 보드 보기",
                "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"}]
        tags = ["공모전", "발굴", "검증", label]
        up = {"site": "🏆 내부 작업 — 외부 게시 없음(승인 대기 목록에만 보고)",
              "how": "발굴 결과를 data/dawn-contests.json 후보로 저장 → 보드·보고에 반영",
              "proof": "dawn-contests.json 의 candidate 항목과 source URL"}
        extra = {"approval_required": True, "approval_state": "awaiting_ceo",
                 "dawn_id": "", "assigned_to": [app]}
        row_id = f"fc-{app}-scout-{stamp}"
    row = {
        "id": row_id, "kind": kind, "category": "contest", "field": app,
        "track": f"🏆 공모전 · {label}", "title": title, "body": body, "cta": cta,
        "tags": tags, "est_min": 45, "made_at": now.isoformat(timespec="seconds"),
        "audience": "internal", "artifact": "work-card", "up": up,
    }
    row.update(extra)
    # 🌊 에코 1순위 기획·초안 (#57133) — NH_CONTEST_ECHO_DRAFT=1 이고 에코가 켜져 있을 때만.
    #   (테스트·비상용 기본 0 → 네트워크 0 · 기존 템플릿 카드 그대로. 실패 시에도 원본 유지)
    if kind == "제작":
        try:
            import contest_echo as CE
            if CE.draft_enabled():
                row = CE.enrich_card(row, now=now)
        except Exception:                                # noqa: BLE001 - 에코 실패로 카드 생산을 막지 않는다
            pass
    row["quality"] = quality_of(row)
    return row


def build_focus_production(slot: int, now: datetime | None = None) -> list:
    """공모전 집중 모드의 회차 생산 — 4종이 각자 자기 몫의 공모전 카드 1장씩.

    순서: ① 제작 착수(ready_for_creation) → ② 완성본 승인 요청 → ③ 다음 발굴.
    같은 공모전을 24시간 안에 또 만들지 않는다(dawn_contests 생산 장부).
    """
    now = now or datetime.now(KST)
    stamp = now.strftime("%m%d%H%M")
    items: list = []
    if DC is None:
        return items
    plan = FIELD_PLAN if isinstance(FIELD_PLAN, dict) else {}
    if (plan.get("backpressure") or {}).get("limited"):
        return []                # 백프레셔(2026-12-18 #49916·#49930) — 대기열 정리·검수 우선, 새 생산 0건
    fields = [s.get("field") for s in (plan.get("slots") or []) if s.get("field")]
    if not fields:
        fields = list(DC.APP_KEYS)          # 예산 모듈이 없어도 4종은 돈다
    taken: set = set()          # 같은 회차에 같은 공모전을 두 앱이 동시에 만들지 않는다(중복 노동 방지)
    for app in fields:
        mine = DC.for_app(app, now)
        todo = [x for x in mine if str(x.get("status") or "") == "ready_for_creation"
                and not DC.fresh(str(x.get("id") or ""), now)]
        pend = [x for x in mine if str(x.get("status") or "") in
                ("completed_awaiting_approval", "ready_for_submission")]
        fresh_todo = [x for x in todo if str(x.get("id")) not in taken] or todo
        if fresh_todo:
            todo = fresh_todo
            pick = todo[int(slot or 0) % len(todo)]
            taken.add(str(pick.get("id")))
            try:
                DC.mark_produced([pick.get("id")], now, [f"fc-{app}-{pick.get('id')}-{stamp}"])
            except Exception:                            # noqa: BLE001 - 장부 실패로 회차를 멈추지 않는다
                pass
            items.append(_focus_card(app, pick, slot, now, "제작", stamp))
        elif pend:
            pick = pend[int(slot or 0) % len(pend)]
            items.append(_focus_card(app, pick, slot, now, "승인요청", stamp))
        else:
            items.append(_focus_card(app, None, slot, now, "발굴", stamp))
    return apply_productization_gate(items)


def build_production(slot: int, now: datetime | None = None) -> list:
    """회차(slot)마다 핵심 묶음 33건을 만든다 — 3겹은 카드 3장이 아니라 한 장 안의 3단계다.

    콘텐츠 6 + 스토어 입구 3 + 공모전 4 + 발굴 5(피클 추천·글로벌 무인자동화 포함) + 유튜브 3
    + 쿠팡 2트랙 8(국내 4·해외 4) + 해외 제휴·광고수익 2 = 31, 브리핑 2를 더해 33건/회차. 하루 12회 = 396건 상한.
    건수를 늘리는 대신 카드 하나하나에 ▸초안 / ▸실행 / ▸점검, 업로드 대상·순서, 품질 점수를 넣는다.
    2026-12-12 대표 지시(#30104)로 쿠팡 2트랙을 6→8건(중점)으로, 해외 제휴·광고수익을 2건 신설했다.
    """
    now = now or datetime.now(KST)
    if focus_on():
        # 🏆 집중 모드 — 일반 카드(블로그·전자책·쿠팡·제휴·유튜브·스토어·성장)는 만들지 않는다.
        return build_focus_production(slot, now)
    stamp = now.strftime('%m%d%H%M')
    items: list = []

    def add(track: str, o: dict, category: str, kind: str | None = None, field: str | None = None, **extra) -> None:
        wslot = slot
        parts = []
        for w in WAVES_MERGED:
            piece = _wave_body(category, o, wslot * len(WAVES_MERGED) + (w - 1), track, now, w)
            if w == 1:
                parts.append(piece)
            else:
                label = ("▸ 실행", "▸ 점검")[w - 2]
                parts.append(label + "\n" + piece)
        body = "\n\n".join(parts)
        audience = "internal"
        artifact = "work-card"
        product_spec = None
        # 2026-12-14 대표 지시: "뇌구조부터 고쳐놔 진짜 상품을 설계하라"
        #  팔 수 있는 칸(content·storefront)은 결과물을 '상품 설계'로 만든다 — 보고서 형태 금지.
        if PB is not None and category in ("content", "storefront"):
            sp = PB.spec(o["title"], o.get("tags"), archetype=PB.pick_archetype(o["title"], o.get("tags")))
            # 옛 카드의 '▸실행/▸점검' 문구(발행 순서·채널 문안)는 붙이지 않는다 —
            # 그것이 바로 '리포트/작업 지시서'였고, 상품 페이지를 망친 원인이다.
            # 2026-12-15: 손님이 읽는 본문은 상세페이지 글로 쓴다(설계 카드는 700자·기획서투라 판매 페이지에 못 쓴다).
            body = PB.render_listing(sp)
            # 2026-12-18 #49930 — 상품 은행이 미리 빈 cta: [] 를 넣어 둬서 setdefault 가 먹히지 않았다.
            #   그 결과 상품 카드가 늘 'CTA 없음'으로 85점에 머물러 정예 기준(90점+)을 못 넘었다.
            #   진입로(CTA)가 비어 있을 때만 채운다.
            if not o.get("cta"):
                o["cta"] = [
                    {"label": "관련 가이드 보기", "url": "https://wewinjps.github.io/nighthawk-command/guides/index.html"},
                    {"label": "전체 상품", "url": "https://wewinjps.github.io/nighthawk-command/shop.html"},
                ]
            artifact = "product"
            product_spec = sp
        # 🔗 제휴 카드는 본문·댓글창 링크가 없으면 자동으로 붙인다(대표 지시 2026-12-13).
        if category in ("coupang", "affiliate") and AFF_LINK_MARK_KO not in body and AFF_LINK_MARK_EN not in body:
            body += aff_link_pair(aff_first_link(o.get("title"), body), en=(category == "affiliate"))
        row = {
            "id": f"pr-{o['id']}-{stamp}",
            "kind": kind or o.get("kind") or "초안",
            "category": category,
            # 2026-12-16: 어느 분야가 만든 카드인가 — 예산·검수·화면이 이 값으로 4분업을 센다.
            "field": field or FIELD_OF.get(category) or o.get("field") or (
                FIELD_DEFAULT_CONTENT if category == "content" else ""),
            "track": track,
            "title": o["title"],
            "body": _contest_body(o, body) if category == "contest" else body,
            "cta": o.get("cta", []),
            "tags": o.get("tags", []),
            "est_min": o.get("est_min", 30),
            "made_at": now.isoformat(timespec="seconds"),
            "audience": audience,
            "artifact": artifact,
            "up": o.get("up") or upload_plan(category, track),
        }
        # 🎬 창작 카드는 '창작 디렉터' 지시서를 함께 단다(2026-12-15 대표 지시).
        #   영상·음반·소설·웹툰·전자책은 정보 전달이 아니라 작품이므로, 생성 엔진이 쓸
        #   페르소나·구성 지시를 카드에 붙여 둔다(발행 본문에는 넣지 않는다 — 손님 글을 오염시키지 않게).
        if PB is not None:
            try:
                import creative_director as CD
                _dom = CD.detect(o.get("title", ""), category, kind or o.get("kind") or "", track)
                if _dom:
                    row["creative_domain"] = _dom
                    row["creative_brief"] = PB.creative_brief(
                        o.get("title", ""), _dom,
                        {"platform": row["up"] if isinstance(row.get("up"), str) else "",
                         "audience": o.get("audience") or ""})
            except Exception:                            # noqa: BLE001 - 창작 지시서 부착 실패는 카드 생성을 막지 않는다
                pass
        if category == "contest":
            row["deadline"] = o.get("when", "")
            row["prize"] = o.get("prize", "")
            row["url"] = o.get("url", "")
            row["body"] = _contest_head(o, now) + row["body"]
            if o.get("approval_required") is True:
                # 🏆 1순위 공모전 카드 — 제작만 하고 멈춘다. 제출·발송·게시는 대표 승인 뒤 사람이 한다.
                row["approval_required"] = True
                row["approval_state"] = "awaiting_ceo"
                row["dawn_id"] = o.get("dawn_id") or ""
                row["assigned_to"] = o.get("assigned_to") or []
                row["audience"] = "internal"
                row["up"] = {"site": "🏆 대표 승인 대기 — 제출 금지(자동 제출·발송·게시 차단)",
                             "how": ("완성본·검수표를 대표 확인 목록에 올림 → 대표 승인 → 그 뒤에 사람이 접수 화면에서 제출 → "
                                     "접수번호·화면 캡처 저장"),
                             "proof": "대표 승인 기록(approved_at·approved_by) + 접수번호"}
            else:
                row["up"] = {"site": "공모전 공식 접수 페이지",
                             "how": "공고 조항 확인 → 권리 이전형이면 대표 승인 → 제출본 확정 → 접수 → 접수번호 저장",
                             "proof": "접수번호·제출 화면"}
        # 통과 필드 — 공모전 자격·마감 사유와 피클 홍보 코드 버전을 대기열까지 가지고 간다.
        # (pending_publish → quality100 이 이 값을 그대로 blocked_note·referral_version 으로 쓴다)
        for k in ("blocked_note", "referral", "referral_version", "referral_code",
                  "platform_override", "ref_track", "deadline_iso", "eligibility", "focus", "demand",
                  # 💵 달러 틈새 채널 카드의 표식과 조건 — 게이트·화면이 이 값을 그대로 본다(2026-12-15)
                  "venue", "venue_key", "fee", "verified_at", "needs_human", "risk",
                  # 2026-12-15 상금몰이 — 카드에 티어·우선순위 점수를 실어 화면이 그대로 보여준다
                  "tier", "priority"):
            if k in o:
                row[k] = o[k]
        if product_spec:
            row["product"] = product_spec
        row.update(extra)
        row["quality"] = quality_of(row)
        items.append(row)
        # 🏆 1순위 공모전을 실제로 패키지로 만들었으면 장부에 남긴다 —
        #    같은 공모전을 24시간 안에 또 찍어내지 않게 하는 근거(2026-12-16).
        if category == "contest" and o.get("dawn_id") and DC is not None:
            try:
                DC.mark_produced([o["dawn_id"]], now, [row["id"]])
            except Exception:                        # noqa: BLE001 - 장부 실패로 회차를 멈추지 않는다
                pass

    # 고전 완역 — 이번 회차 인기순 상위 고전 2종(2026-12-13 지시). 실패하면 기존 고정 카드로 내려간다.
    classic_cards = build_classic_demand(slot, now)
    classic_switch = {"c17-tr-pd-24hours": 0, "c18-tr-pd-wealth-workbook": 1}
    # 2026-12-14 대표 지시 — "뱅크 전면 교체, 뭘 뽑든 상업용 완성품만 나오게"
    #  content·storefront 는 옛 작업 카드(CONTENT/STOREFRONT) 대신 '팔 수 있는 상품' 은행에서 뽑는다.
    if PB is not None:
        product_bank = []
        for idea in PB.PRODUCT_IDEAS:
            o = dict(idea)
            o["kind"] = "상품"
            o["body"] = PB.listing_body(idea)
            o["est_min"] = 40
            o["cta"] = []
            o["tracks"] = "상품"
            product_bank.append(o)
    else:
        product_bank = CONTENT
    for cat, bank, tracks, salt in (
        ("content", product_bank, [], "content"),        ("storefront", product_bank, [], "storefront"),
        ("contest", CONTESTS, CONTEST_TRACKS, "contest"),
        ("growth", GROWTH, GROWTH_TRACKS, "growth"),
    ):
        by_id = {o["id"]: o for o in bank}
        # 2026-12-20 번들 편중 수리 — 공유 카테고리(storefront·contest·growth) 카드에도 슬롯 주인을 단다.
        #   예전에는 FIELD_OF 가 카테고리당 마지막 분야 하나만 남아, 같은 회차에 대빵·새벽이 둘 다
        #   storefront 를 받으면 둘 다 한 분야로 찍혔다(예산은 한쪽만 줄고 한쪽은 넘쳤다).
        try:
            _slot_map = (FIELD_SLOTS(cat) or {}) if (FIELD_ENABLED and cat != "content") else {}
        except Exception:                                  # noqa: BLE001
            _slot_map = {}
        slot_fields: list = []
        for _f, _n in (_slot_map or {}).items():
            slot_fields.extend([_f] * int(_n or 0))
        _fcur = [0]

        def _next_field():
            if _fcur[0] < len(slot_fields):
                f = slot_fields[_fcur[0]]
                _fcur[0] += 1
                return f
            return None

        # 성장 칸은 은행 카드 + 피클 친구추천·글로벌 발굴·지원금 탐색(최대 3)로 구성된다.
        # 2026-12-16: 분야 예산이 작아져(회차 1건 수준) '음수 칸'이 생기지 않게 보정한다.
        extra_growth = min(3, max(0, int(CATEGORY_COUNT.get("growth", 0)))) if cat == "growth" else 0
        need_n = max(0, int(CATEGORY_COUNT[cat]) - extra_growth)
        # 내용 칸은 두 분야가 나눠 쓴다 — 대빵(전자책·템플릿 상품) + 믿음(블로그·SEO 가이드).
        if cat == "content" and FIELD_ENABLED:
            slot_map = FIELD_SLOTS("content") or {}
            faith_n = int(slot_map.get("faith") or 0)
            need_n = max(0, int(CATEGORY_COUNT["content"]) - faith_n)
            if faith_n and FTH is not None:
                for card in FTH.build_cards(faith_n, FIELD_SERIAL("faith"), now):
                    card["field"] = "faith"
                    card["up"] = upload_plan("content", card.get("track") or "블로그")
                    card["quality"] = quality_of(card)
                    items.append(card)
            if not need_n:
                continue
        elif need_n <= 0 and cat != "growth":
            # 2026-12-20 수리: growth 는 need_n 이 0이어도 아래 보강(글로벌 발굴·달러 틈새·지원금·
            #   친구추천)을 채워야 한다. 예전엔 여기서 continue 해 growth 가 3건 이하인 날에는
            #   보강 카드가 통째로 건너뛰어졌다(달러 틈새 카드가 영원히 0건이던 원인).
            continue
        if cat in ("content", "storefront") and PB is not None:
            # 상품 은행 — 회차마다 다른 상품이 나오고, 본문은 product_brain 이 상품 설계로 만든다.
            offset = 0 if cat == "content" else 3
            norm = {x["id"]: x for x in product_bank}
            picked = PB.idea_slice(slot + offset, need_n)
            for o in picked:
                item = norm.get(o["id"], o)
                # 2026-12-20 번들 편중 수리 — storefront 도 슬롯 주인(대빵·새벽 등)을 단다.
                #   content 는 슬롯 주인이 없어 _next_field()=None → 기본값 대빵.
                add(item.get("title") or o["title"], item, cat, field=_next_field())
            continue
        if cat == "contest":
            # 마감 지난 카드는 빼고 고른다. 남는 후보가 없을 때만 원래 은행을 쓴다.
            live = {oid: o for oid, o in by_id.items() if not _expired(o, now)}
            if live:
                by_id = live
                bank = [o for o in bank if o["id"] in live]
                tracks = [(name, [i for i in ids if i in live]) for name, ids in tracks]
                tracks = [(name, ids) for name, ids in tracks if ids]
        if need_n > 0:
            # 회차마다 분야 순서를 돌려(limit) 뒤쪽 분야도 반드시 나오게 한다.
            covered, chosen = _cover(tracks, by_id, slot, need_n)
            if cat == "contest":
                # 상금·마감·자격·권리 점수로 상위 2건을 자동 focus (2026-12-15 상금몰이 개편).
                if CP is not None:
                    try:
                        CP.apply_focus(by_id, now, top=2)
                    except Exception:                      # noqa: BLE001 - 계산 실패해도 기존 동작 유지
                        pass
                # 마감 임박·대표 지시 공모전을 앞세운다.
                covered = _contest_focus(covered, by_id, tracks, need_n, slot, now)
                chosen = {o["id"] for _, o in covered}
                # 🏆 dawn 1순위 공모전은 **맨 앞자리** — 일반 콘텐츠보다 먼저, 회차마다 다른 건이 돈다.
                if DC is not None:
                    try:
                        covered, chosen = DC.lead(covered, by_id, chosen, need_n, slot, now)
                    except Exception:                  # noqa: BLE001 - 연결 실패해도 기존 순서로 돈다
                        pass
            for track, o in covered:
                # 2026-12-14: 고전 수요 카드(TOP1 「…」 수요 → …)는 상품이 아니므로 content 칸에 넣지 않는다.
                add(track, o, cat, "공모전 패키지" if cat == "contest" else None, field=_next_field())
            if cat == "contest" and CP is not None and need_n - len(covered) > 0:
                # 남는 칸도 라운드로빈이 아니라 '고상금 우선' 점수순으로 채운다.
                try:
                    rest = CP.rank_excluding(bank, now, chosen, need_n - len(covered))
                except Exception:                          # noqa: BLE001
                    rest = []
                for o in rest:
                    add(_track_of(o, tracks), o, cat, "공모전 패키지", field=_next_field())
                chosen |= {o["id"] for o in rest}
                for o in _fill(bank, need_n - len(covered) - len(rest), slot, salt, chosen):
                    add(_track_of(o, tracks), o, cat, field=_next_field())
            else:
                for o in _fill(bank, need_n - len(covered), slot, salt, chosen):
                    add(_track_of(o, tracks), o, cat, field=_next_field())
        if cat == "growth":
            # 분야 예산이 허용한 만큼만 보강 카드를 붙인다(예전처럼 회차마다 3장 고정 금지).
            # 2026-12-20 — 네 가지 보강(글로벌 발굴·달러 틈새·지원금·친구추천)을 회차(slot)로 돌려
            #   "달러 틈새 7곳"이 영원히 0건이 되지 않게 한다(예전엔 앞 3개가 매번 차서 4번째가 굶었다).
            left = int(extra_growth)
            # 세 갈래(달러 틈새 채널 · 글로벌 발굴 · B2B 영업은행)를 회차 흐름으로 돌린다.
            #   지원금·친구추천 보강 카드는 TOP50 주제 게이트에서 떨어져 실질 산출 0건이었으므로
            #   (2026-12-20 실측) 돌리지 않고, 게이트를 통과하는 세 갈래만 쓴다.
            rot = (int(slot or 0) // 5) % 3
            keys = ("venue", "global", "b2b")
            venue_used: set = set()
            for k in range(left):
                kindkey = keys[(rot + k) % 3]
                fld = _next_field() or "dawn"
                if kindkey == "venue":
                    spec = None
                    try:
                        import revenue_desk as RD2
                        for s in (RD2.build_venue_cards(slot, now) or []):
                            if str(s.get("venue_key")) not in venue_used:
                                spec = s
                                break
                    except Exception as _exc:          # noqa: BLE001
                        print(f"[production] 달러 틈새 카드 건너뜀: {type(_exc).__name__}: {_exc}")
                    if spec is None:
                        add("🌐 글로벌 무인자동화", build_global_discovery(slot, now), "growth", "글로벌 발굴", field=fld)
                    else:
                        venue_used.add(str(spec.get("venue_key")))
                        add(f"💵 달러 틈새 · {spec.get('venue_key')}", spec, "growth", "달러 틈새", field=fld)
                elif kindkey == "b2b":
                    # B2B·제휴 영업(TOP50 테마 판로) 카드 — 마지막 TOP50 게이트를 통과하는 문장으로 만든다.
                    tg = []
                    try:
                        import top50 as _T50
                        tg = _top50_growth_cards(1, _T50.load(), now)
                    except Exception:                  # noqa: BLE001
                        tg = []
                    if tg:
                        add(tg[0].get("track") or "TOP50 · 영업", tg[0], "growth",
                            tg[0].get("kind") or "TOP50 영업", field=fld)
                    else:
                        add("🌐 글로벌 무인자동화", build_global_discovery(slot, now), "growth", "글로벌 발굴", field=fld)
                else:
                    add("🌐 글로벌 무인자동화", build_global_discovery(slot, now), "growth", "글로벌 발굴", field=fld)
            # 피클 홍보 영상/카드 생성 비활성화 (2026-12-12 #32039 대표 지시)

    # 유튜브 — 분야 예산이 허용한 만큼만(2026-12-16: 회차 3건 고정 → 하루 10건 안에서).
    yt_all = build_youtube_packages(slot, now)
    by_ch: dict[str, list] = {}
    for it in yt_all:
        by_ch.setdefault(it.get("channel") or it.get("track") or "", []).append(it)
    picked = []
    yt_limit = min(YT_PER_RUN_LIMIT, int(CATEGORY_COUNT.get("youtube", 0)))
    for n, (ch, group) in enumerate(by_ch.items()):
        if len(picked) >= yt_limit:
            break
        picked.append(group[(slot + n) % len(group)])
    for it in picked:
        it["up"] = upload_plan("youtube", it.get("track", ""))
        it["quality"] = quality_of(it)
        it.setdefault("field", "nighthawk")
        items.append(it)
    # 쿠팡·제휴 — 분야 예산이 정한 만큼만, **전환형 실전 포맷**(2026-12-16 대표 지시:
    #   "쿠팡도 어설프게 하지 말고 잘 만든 것의 구조를 배워라" → 100% 자체 창작).
    #   훅 → 비교 3점(수치) → 맞는 사람/비추 → 본문·댓글 링크 + 대가성 고지.
    cu_n = max(0, int(CATEGORY_COUNT.get("coupang", 0)))
    af_n = max(0, int(CATEGORY_COUNT.get("affiliate", 0)))
    conv: list = []
    try:
        import coupang_studio as CUS
        conv = CUS.build_coupang_posts(slot, n_kr=cu_n, n_gl=af_n, now=now)
    except Exception as _exc:                                  # noqa: BLE001 - 스튜디오가 없으면 기존 팩으로
        print(f"[production] 전환형 제휴 포스트 생겸: {type(_exc).__name__}: {_exc}")
    for it in conv:
        it["up"] = it.get("up") or upload_plan(it.get("category", "coupang"), it.get("track", ""))
        it["quality"] = quality_of(it)
        it.setdefault("field", "nighthawk")
        it["format"] = "conversion"
        items.append(it)
    cu_left = max(0, cu_n - sum(1 for x in conv if x.get("category") == "coupang"))
    af_left = max(0, af_n - sum(1 for x in conv if x.get("category") == "affiliate"))
    # 예산이 남았을 때만 기존 운영 카드(링크 동선·점검)로 채운다.
    for it in build_coupang_packs(slot, now)[:cu_left]:
        it["up"] = upload_plan("coupang", it.get("track", ""))
        it["quality"] = quality_of(it)
        it.setdefault("field", "nighthawk")
        items.append(it)
    # 해외 제휴·광고수익 무인화 — 분야 예산이 정한 만큼만
    for it in build_affiliate_packs(slot, now)[:af_left]:
        it["up"] = upload_plan("affiliate", it.get("track", ""))
        it["quality"] = quality_of(it)
        it.setdefault("field", "nighthawk")
        items.append(it)
    # 💵 글로벌 달러 틈새(8대 수익 사냥꾼 데스크) — 회차마다 3건을 돌린다 (2026-12-15 대표 지시)
    #   채널 조건·사람 손 구간·금지 항목의 단일 진실 원천은 scripts/revenue_desk.py 다.
    #   여기서는 그 채널을 '바로 제출할 수 있는 카드'로 만들어 대기열까지 흐르게만 한다.
    try:
        import revenue_desk as RD  # noqa: WPS433
        for spec in RD.build_venue_cards(slot, now):
            if int(CATEGORY_COUNT.get("growth", 0)) - sum(
                    1 for x in items if x.get("category") == "growth") <= 0:
                break
            add(f"💵 달러 틈새 · {spec.get('venue_key')}", spec, "growth", "달러 틈새", field="dawn")
    except Exception as _exc:                            # noqa: BLE001 - 데스크가 없어도 회차는 돈다
        print(f"[production] 달러 틈새 카드 건너뜀: {type(_exc).__name__}: {_exc}")
    # 🔗 마지막 링크 관문 — 쿠팡·동종 제휴 카드는 **본문 + 댓글창** 클릭 링크가 둘 다 있어야 나간다.
    #    (대표 지시 2026-12-13: "쿠팡은 올릴 때 본문, 댓글창에 이동경로가 작동되는 링크를 필수로")
    for it in items:
        if str(it.get("category") or "") not in ("coupang", "affiliate"):
            continue
        body = str(it.get("body") or "")
        if AFF_LINK_MARK_KO in body or AFF_LINK_MARK_EN in body:
            continue
        link = aff_first_link(it.get("title"), body, " ".join(
            str(c.get("url") or "") for c in (it.get("cta") or []) if isinstance(c, dict)))
        it["body"] = body + aff_link_pair(link, en=(it.get("category") == "affiliate"))
        it["quality"] = quality_of(it)
    # 마지막 관문 — 개인 생활 상업화 0건 · TOP50 주제만 (2026-12-13 대표 지시)
    #   보충 상한도 분야 예산을 따른다(예산이 0인 회차에 6건을 지어내지 않는다).
    items = apply_universe_gate(items, slot=slot, now=now,
                                min_content=max(0, int(CATEGORY_COUNT.get("content", 0))),
                                min_growth=max(0, int(CATEGORY_COUNT.get("growth", 0))))
    # 🛒 무승인 0원 상품화 게이트 (#49434) — 마지막 관문에서 카드마다 APPROVED_AUTO·WAITING_APPROVAL 판정을 붙인다.
    return apply_productization_gate(items)



# ════════════════════════════════════════════════════════════════════════════
# 상업 산출물 게이트 — 2026-12-13 대표 지시
#   ① 주제는 글로벌 TOP50(실시간 베스트셀러·급상승 검색) 안에서만 고른다.
#   ② 대표의 개인 생활(가족 사업·근무 매장·부동산·계좌·실명)은 상업화하지 않는다 — 무조건 폐기.
#   공모전·제출 서류(contest)는 실명이 필요한 제출물이라 personal(scope="submission")로 이름만 허용한다.
# ════════════════════════════════════════════════════════════════════════════
GATED_CATEGORIES = ("content", "growth")
# 우리가 실제로 파는 상품군과 맞는 테마만 영업·상품 카드로 만든다.
# 소설·요리·육아·뷰티(자체제작)·홈·건강은 판매 상품이 없으므로 카드를 만들지 않는다
# (2026-12-13 대표 지시: "엉뚱한 주제로 현실성없는 무언가를 만들어 파는 것" 제거).
FIT_THEMES = ("money", "selfhelp", "productivity", "business", "ai", "language")


def _top50_growth_cards(n: int, t50: dict, now: datetime) -> list:
    """TOP50 테마에서 뽑는 '영업·제휴' 카드 — 우리 상품군과 맞는 테마만."""
    all_themes = [t for t in (t50.get("themes") or []) if t.get("count", 0) > 0]
    themes = [t for t in all_themes if str(t.get("id") or "") in FIT_THEMES][:6]
    if not themes:                                   # 레이더가 테마 id를 안 주면 ko 이름으로 거른다
        ok_ko = ("돈", "재테크", "자기계발", "생산성", "사업", "마케팅", "AI", "언어", "학습")
        themes = [t for t in all_themes if any(k in str(t.get("ko") or "") for k in ok_ko)][:6]
    if not themes:
        return []                                    # 맞는 테마가 없으면 카드를 만들지 않는다
    out = []
    for i in range(max(0, n)):
        t = themes[i % len(themes)] if themes else {"ko": "돈·재테크", "count": 0}
        ko = t.get("ko") or "상업 주제"
        body = (
            f"**왜 이 카드인가**\n- 글로벌 TOP50에서 {ko} 수요가 확인됐다({t.get('count', 0)}건). "
            f"이 수요에 맞는 상품을 파는 판매처·제휴처를 직접 찾아 접촉한다.\n\n"
            f"**할 일 (3곳부터)**\n1. {ko} 상품을 이미 파는 사이트·스토어 3곳을 찾아 링크를 저장한다.\n"
            f"2. 각 곳의 입점·제휴 안내 페이지에서 조건(수수료·정산·심사)을 확인해 표로 적는다.\n"
            f"3. 1곳에 보낼 3문장 제안: 무엇을(상품 1종) · 왜 여기(그 카테고리 취급) · 다음 단계(샘플 1개).\n\n"
            f"**오늘 여는 곳**\n- 1차: 크몽·검로드·Payhip·Etsy 중 우리 상품군과 맞는 곳 1곳(무료 등록)\n"
            f"- 2차: 그 카테고리를 이미 파는 블로그·뉴스레터 2곳(제휴·기고 문의)\n\n"
            f"**확인 필요**\n- 수수료·정산 주기·최소 판매량은 사이트 화면에서 확인한 값만 적는다.\n"
            f"- 확인 전에는 매출·수익을 단정하지 않는다.\n"
            f"- 남의 상품·문구·이미지를 복제하지 않는다(자체 제작만).\n\n"
            f"▸ 실행\n- 후보 3곳 표 작성 → 1곳에 제안 문안 복사·발송 → 답장·거절 사유 기록\n"
            f"▸ 점검\n- 7일 뒤 답장률·계약 여부를 표로 남기고, 안 되면 다음 3곳으로 넘어간다"
        )
        out.append({
            "id": f"top50-g{i + 1}-{now.strftime('%m%d%H%M')}",
            "kind": "TOP50 영업", "category": "growth", "track": f"TOP50 · {ko} 판로",
            "title": f"TOP50 {ko} — 판매처·제휴 3곳 접촉 카드",
            "body": body, "tags": [ko, "TOP50", "제휴", "판로"],
            "cta": [{"label": "무료 웹툴", "url": "https://wewinjps.github.io/moneytools/"}],
            "made_at": now.isoformat(timespec="seconds"),
        })
        out[-1]["up"] = upload_plan("growth", out[-1]["track"])
        out[-1]["quality"] = quality_of(out[-1])
    return out


def apply_universe_gate(items: list, *, slot: int = 0, now: datetime | None = None, min_content: int = 6,
                        min_growth: int = 0) -> list:
    """생산 라인의 마지막 관문 — 개인 생활 차단 + TOP50 주제 제한 + 부족분 보충."""
    import security_gate as SG
    try:
        import top50 as T50
        t50 = T50.load()
    except Exception:                                     # noqa: BLE001 - 레이더가 없어도 개인 차단은 계속
        T50, t50 = None, {}
    now = now or datetime.now(KST)
    out: list = []
    dropped = {"personal": 0, "top50": 0}
    for it in items:
        cat = it.get("category") or ""
        text = " ".join([str(it.get("title") or ""), str(it.get("body") or ""),
                         " ".join(str(t) for t in (it.get("tags") or []))])
        scope = "submission" if cat == "contest" else "commercial"
        if SG.personal(text, scope):
            dropped["personal"] += 1
            continue
        # 상품 은행에서 뽑은 카드(artifact=product)는 실수요로 고른 것이라 TOP50 주제 제한을 받지 않는다.
        # 수익 '채널' 카드(venue)도 마찬가지다 — 채널은 주제가 아니고, 그 채널에서 만들 주제는
        # 데스크가 TOP50 테마에서 고른다(개인 차단 검사는 그대로 받는다).
        if T50 and cat in GATED_CATEGORIES and it.get("artifact") != "product" and not it.get("venue"):
            ok, why = T50.allowed(text, t50)
            if not ok:
                dropped["top50"] += 1
                continue
            it["top50"] = why
        it["gate"] = {"personal": "ok", "top50": it.get("top50", "제한 없음")}
        out.append(it)
    # 콘텐츠가 너무 적으면 TOP50 항목에서 바로 만들 수 있는 상품 기획으로 채운다.
    if sum(1 for x in out if x.get("category") == "content") < min_content:
        need = min_content - sum(1 for x in out if x.get("category") == "content")
        if PB is not None:
            # 보충도 '상품'으로 채운다 — 수요 카드(TOP1 「…」)를 상품 자리에 넣지 않는다.
            have = {x.get("title") for x in out}
            for idea in PB.idea_slice(slot + 11, need * 3):
                if len([x for x in out if x.get("category") == "content"]) >= min_content:
                    break
                if idea["title"] in have:
                    continue
                sp = PB.spec(idea["title"], idea.get("tags"))
                out.append({"id": idea["id"], "kind": "상품", "category": "content",
                            "field": "daebbang",
                            "title": idea["title"], "body": PB.render_listing(sp),
                            "tags": idea.get("tags") or [], "cta": [], "est_min": 40,
                            "made_at": now.isoformat(timespec="seconds"),
                            "audience": "internal", "artifact": "product", "product": sp,
                            "up": upload_plan("content", "상품"),
                            "quality": quality_of({"title": idea["title"], "body": PB.render_listing(sp),
                                                   "tags": idea.get("tags") or [], "cta": []}),
                            "gate": {"personal": "ok", "top50": "상품 은행"}})
        elif T50:
            for idea in T50.ideas(need, t50):
                idea["made_at"] = now.isoformat(timespec="seconds")
                idea["up"] = upload_plan("content", idea.get("track", ""))
                idea["quality"] = quality_of(idea)
                idea["gate"] = {"personal": "ok", "top50": "TOP50 보충"}
                out.append(idea)
    # 발굴(growth) 보충도 분야 예산을 넘지 않는다(2026-12-16: '회차 최소 5건' 고정 폐지).
    if T50 and sum(1 for x in out if x.get("category") == "growth") < int(min_growth or 0):
        need_g = int(min_growth) - sum(1 for x in out if x.get("category") == "growth")
        extra = _top50_growth_cards(need_g, t50, now)
        for x in extra:
            x.setdefault("field", "dawn")
        out.extend(extra)
    # ── 마지막 레이아웃 관문 (2026-12-16 대표 지시 #41701) ─────────────────────
    #   "팔려는제품 대표이미지가 상단에 이미지로 나오고 · 클릭하면 바로구매 가능 진입로 ·
    #    모든게 그사이트규정에 맞게" — 분야·엔진과 무관하게 모든 카드에 같은 규칙을 적용한다.
    #   공모전 제출물·내부 요약은 제외(제출 요강 위반이 되므로).
    if HL is not None:
        rep = HL.apply_all(out)
        if rep.get("applied"):
            print(f"[production] 레이아웃 적용 {rep['applied']}건 — 이미지 {rep['images']} · "
                  f"진입로 {rep['cta']} · 고지 {rep['disclosure']} · 문단 재분할 {rep['split']}")
    return out

def _track_of(o: dict, tracks: list) -> str:
    for track, ids in tracks:
        if o["id"] in ids:
            return track
    return "기타"


def production_counts(items: list) -> dict:
    out = {"content": 0, "storefront": 0, "contest": 0, "growth": 0, "youtube": 0,
           "coupang": 0, "affiliate": 0, "brief": 0}
    for it in items:
        c = it.get("category") or "brief"
        out[c] = out.get(c, 0) + 1
    out["total"] = len(items)
    return out
