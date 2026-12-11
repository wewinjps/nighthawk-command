/* 나이트호크 AI 커맨드 센터 — 현황 데이터
   숫자와 날짜는 2026-12-09 19:06 통합 기록에서 옮겼고, 확인 가능한 것은 2026-12-10 14:00에 다시 확인했다.
   주최 측 공고가 바뀌면 CONTESTS 의 date 만 고치면 D-day 가 다시 계산된다. */
window.NH = {
  asOf: "2026-12-11 19:45 기준 · 생산 라인 3겹 증설(회차 171건 · 하루 2,052건)",
  monthSubs: 44,

  /* 2시간마다 도는 무인 생산 라인의 회차 목표 (scripts/production_bank.py 와 같은 값) */
  prod: { cycle: "2시간", content: 45, storefront: 18, contest: 36, growth: 18, youtube: 24, coupang: 18, brief: 12,
          perRun: 171, perDay: 2052, runsPerDay: 12 },
  /* 앱·채널 헬스체크 — 생산 라인과 분리된 '모니터링' 화면 담당 */
  monitor: { targets: 15, cycle: "2시간", file: "data/live-status.json" },

  /* ── 공모전 지적재산권·법적 승계권 보호 원칙 (2026-12-11 대표 지시) ──
     대표 원문: "공모전할 때 모든 지적재산권이나 아이디어 법적 상속권 같은 내 것임을 증명하는 내용을 꼭 포함하라.
                공모전에 써서 뺏기는 거면 나에게 묻고 실행해야 한다는 거 캡틴에게 꼭 심어둬"
     이 객체는 화면(app.js)·오토파일럿 프롬프트(autopilot.js)·직통 대화(chat.js)·무인 생산 라인
     (scripts/production_bank.py)의 같은 문구 원본이다. 문구를 고칠 때는 네 곳을 함께 고친다. */
  ipPolicy: {
    title: "지적재산권·법적 승계권 보호 원칙",
    asOf: "2026-12-11 대표 지시",
    owner: "장평세(대표)",
    successor: "㈜선행(설립 예정 법인) 및 창작자의 법정 상속인",
    scope: "저작권(2차적 저작물 작성권 포함)·특허·실용신안·디자인·상표 등 산업재산권, 아이디어·기획·노하우·영업비밀, 사업권과 그 수익",
    /* ① 모든 출품작·기획서·문서에 그대로 넣는 권리 고지 문단 */
    noticeTitle: "권리 고지 (Rights Notice)",
    notice: "본 출품작(기획서·제안서·문서·이미지·코드·영상·음원 포함)에 대한 저작권(2차적 저작물 작성권 포함)과 특허·실용신안·디자인·상표 등 산업재산권, 아이디어·기획·노하우·영업비밀, 사업권 및 그로부터 발생하는 모든 수익은 100% 창작자 장평세(대표)에게 귀속됩니다. 위 권리는 ㈜선행(설립 예정 법인)과 창작자의 법정 상속인에게 승계됩니다. 주최·주관 기관은 수상 사실의 공표와 수상작 소개·홍보 목적 범위 안에서만 이 출품작을 이용할 수 있으며, 창작자의 별도 서면 동의 없이 2차적 저작물 작성·상업화·제3자 제공·독점 사용을 할 수 없습니다.",
    /* ② 주최 측에 권리가 넘어가는 공모전 = '권리 이전형' 판정 기준 */
    gateTitle: "권리 이전형 판정 — 하나라도 있으면 대표 승인 전 진행 금지",
    gate: [
      "출품작 저작권(2차적 이용권 포함)의 주최 측 귀속·양도",
      "아이디어·기획의 무상 사용·2차 활용",
      "독점·전용 실시",
      "출품·응모만으로 권리가 넘어가는 조항",
      "향후 사업권·활용 범위 제한"
    ],
    ask: "아이디어 정리·기획서 작성·제출·접수·서명·메일 발송을 하기 전에 (공모전명 | 주최 | 상금·혜택 | 문제 조항 원문 | 넘어가는 권리 | 선택지: 조항 삭제 요청·비독점 협의·포기)를 표로 정리해 대표에게 묻고, 명시적 승인 뒤에만 진행한다. 조항을 확인하지 못하면 '확인 필요 — 권리 이전형으로 간주'로 처리한다.",
    statuses: ["미확인", "권리 보호형", "권리 이전형(대표 승인 대기)", "대표 승인 완료"]
  },

  apps: [
    { name: "캡틴 AI", sub: "내 개인 AI 비서 · 무료 멀티 모델", url: "https://wewinjps.github.io/captain-ai/", tag: "v5.1.0", hue: "cyan" },
    { name: "선행 SUNHAENG", sub: "대표 홈페이지 · 통합 거버넌스", url: "https://wewinjps.github.io/sunhaeng/", tag: "LIVE", hue: "amber" },
    { name: "GACHI ON", sub: "봉사·선행 기록 앱", url: "https://wewinjps.github.io/gachion/", tag: "LIVE", hue: "mint" },
    { name: "짤푼", sub: "10원 소액기부 · 이자 증식", url: "https://wewinjps.github.io/jjalpun/", tag: "LIVE", hue: "rose" },
    { name: "WorthWeave", sub: "글로벌 일자리 매칭", url: "https://wewinjps.github.io/worthweave/", tag: "LIVE", hue: "violet" },
    { name: "SEOROMARKET", sub: "글로벌 K-마켓 · 12개국 배송", url: "https://wewinjps.github.io/seoromarket/", tag: "LIVE", hue: "blue" },
    { name: "그때우리 ThenUs", sub: "추억 커뮤니티 · 동창 라운지", url: "https://wewinjps.github.io/thenus/", tag: "LIVE", hue: "amber" },
    { name: "돈줄스캐너", sub: "주식 분석 · 카톡방 전용", url: "https://open.kakao.com/o/g0ib3IWc", tag: "카톡 초대", hue: "mint" },
    { name: "무료 웹툴 허브", sub: "계산기 10종 · 가계부·대출·세금", url: "https://wewinjps.github.io/moneytools/", tag: "TOOLS", hue: "cyan" }
  ],

  channels: [
    { name: "검로드", note: "가계부·트래커·번들 13종 (번역 명저 포함) · $ 결제", status: "판매중", tone: "ok", url: "https://moneyarchivelab.gumroad.com",
      items: [
        { title: "Smart Budget & Expense Tracker 2027", price: "$9", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027" },
        { title: "Side Hustle & Freelance Income Tracker", price: "$9", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com/l/side-hustle-tracker-2027" },
        { title: "1·2호 번들 (가계부+부업 트래커)", price: "$14", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com/l/freelancer-bundle-2027" },
        { title: "Notion Budget OS 템플릿", price: "$9", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com" },
        { title: "잠금화면 팩", price: "$3", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com" },
        { title: "주식·배당 트래커", price: "$12", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com" },
        { title: "솔로프리너 OS", price: "$29", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com" },
        { title: "AI 워크플로 ROI OS", price: "$19", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com" },
        { title: "9호 트래커", price: "$17", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com" },
        { title: "Dividend ETF Rebalancing OS 2027", price: "$19", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com/l/dividend-etf-rebalancing-os-2027" },
        { title: "번역 『생각이 사람을 만든다』", price: "$8", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com" },
        { title: "번역 『부자가 되는 과학』", price: "$9", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com/l/getting-rich-korean" },
        { title: "콩몽이 스티커 23종", price: "$3", rev: "0원", state: "판매중", url: "https://moneyarchivelab.gumroad.com" }
      ] },
    { name: "크티", note: "전자책·디지털 13종 · 정산 계좌·이메일 미완", status: "일부 대기", tone: "wait", url: "https://ctee.kr/place/moneyarchivelab",
      items: [
        { title: "1호 지원금·연말정산 실전 가이드", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "2호 전세·월세 보증금 사기예방 체크북", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "3호 주식 기술적분석 실전 교과서 (118889)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "4호 미국주식·배당주 절세 & 월배당 (118887)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "5호 AI 부업·자동화 수익 파이프라인 (119222)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "6호 청약통장·줍줍·내집마련 공략집 (119647)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "7호 대출이자 반값 시나리오 (119799)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "8호 실손보험 갈아타기 계산서 (119992)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "9호 퇴직금·IRP·연금저축 수령 계산서 (120274)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "11호 번역 『생각이 사람을 만든다』 (121222)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "12호 번역 『부자가 되는 과학』 (121276)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "13호 번역 『하루 24시간을 쓰는 법』 (121539)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" },
        { title: "14호 번역 『내 발밑의 다이아몬드』 (121656)", price: "9,900원", rev: "0원", state: "판매중", url: "https://ctee.kr/place/moneyarchivelab" }
      ] },
    { name: "돌파구", note: "자막 번역 1종 활성 · 고단가 3종 검토중", status: "검토중", tone: "wait", url: "https://dolpagu.com",
      items: [
        { title: "자막 번역", price: "25,000원", rev: "0원", state: "활성", url: "https://dolpagu.com" },
        { title: "사업계획서 작성", price: "150,000원", rev: "0원", state: "검토중", url: "https://dolpagu.com" },
        { title: "업무 자동화", price: "100,000원", rev: "0원", state: "검토중", url: "https://dolpagu.com" },
        { title: "AI 숏폼", price: "70,000원", rev: "0원", state: "검토중", url: "https://dolpagu.com" }
      ] },
    { name: "그로블", note: "한국 원화 결제 · 상품 4종 등록 · 판매자 인증 대기", status: "인증 대기", tone: "wait", url: "https://www.groble.im/products/kWwmFx",
      items: [
        { title: "1호 지원금·연말정산 실전 가이드", price: "9,900원", rev: "0원", state: "판매자 인증 대기", url: "https://www.groble.im/products/kWwmFx" },
        { title: "2호 전세·월세 사기예방 체크북", price: "9,900원", rev: "0원", state: "판매자 인증 대기", url: "https://www.groble.im/products/ztfAad" },
        { title: "3호 주식 기술적분석 교과서", price: "9,900원", rev: "0원", state: "판매자 인증 대기", url: "https://www.groble.im/products/MRPLub" },
        { title: "4호 미국주식·배당주 절세", price: "9,900원", rev: "0원", state: "판매자 인증 대기", url: "https://www.groble.im/products/R5h6zG" }
      ] },
    { name: "부크크", note: "1·2·3호 판매중(서점 노출) · 4~9호 순차 제출", status: "판매중", tone: "ok", url: "https://bookk.co.kr/bookStore/6b0f51847c32e1dbc536acc3",
      items: [
        { title: "1호 지원금·연말정산 실전 가이드 (710843)", price: "9,900원", rev: "0원", state: "판매중 · 서점 노출", url: "https://bookk.co.kr/bookStore/6b0f51847c32e1dbc536acc3" },
        { title: "2호 전세·월세 보증금 체크북 (710846)", price: "9,900원", rev: "0원", state: "판매중", url: "https://bookk.co.kr" },
        { title: "3호 주식 기술적분석 교과서 (710864)", price: "9,900원", rev: "0원", state: "12/10 최종 입점", url: "https://bookk.co.kr" },
        { title: "4호 미국주식·배당주 (711150)", price: "9,900원", rev: "0원", state: "임시서재 · 제출 대기", url: "https://bookk.co.kr" },
        { title: "5호 AI 부업 (713370)", price: "9,900원", rev: "0원", state: "임시서재 · 동시 1건 제한", url: "https://bookk.co.kr" },
        { title: "6호 청약·줍줍 (715038)", price: "9,900원", rev: "0원", state: "임시서재", url: "https://bookk.co.kr" },
        { title: "11호 번역 명저 (720613)", price: "9,900원", rev: "0원", state: "심사 요청(영업일 2~3일)", url: "https://bookk.co.kr" }
      ] },
    { name: "Google Play 북스", note: "정산 계좌 ••••524 연결 · 세금 인증 완료(시험입금 153원 확인)", status: "정산 완료", tone: "ok", url: "https://play.google.com/store/books",
      items: [
        { title: "3호 주식 기술적분석 실전 교과서", price: "₩9,900", rev: "0원", state: "게시 완료", url: "https://play.google.com/store/books/details?id=KS8ARZWYS91" },
        { title: "4호 미국주식·배당주 절세 & 월배당", price: "₩9,900", rev: "0원", state: "게시 완료", url: "https://play.google.com/store/books/details?id=15F79P7NZ5E" },
        { title: "5호 AI 부업·자동화 수익 파이프라인", price: "₩9,900", rev: "0원", state: "게시 완료", url: "https://play.google.com/store/books/details?id=LH0HF7TLRYL" },
        { title: "6호 청약통장·줍줍·내집마련", price: "₩9,900", rev: "0원", state: "게시 완료", url: "https://play.google.com/store/books/details?id=76PLSNANN0B" },
        { title: "7호 대출이자 반값 시나리오", price: "₩9,900", rev: "0원", state: "계정 검토", url: "https://play.google.com/store/books/details?id=9YBBAABRQ8H" },
        { title: "8호 실손보험 갈아타기 계산서", price: "₩9,900 · 66개국", rev: "0원", state: "계정 검토", url: "https://play.google.com/store/books/details?id=PNB4JAE0259" },
        { title: "9호 퇴직금·IRP·연금저축", price: "₩9,900 · 66개국", rev: "0원", state: "계정 검토", url: "https://play.google.com/store/books/details?id=537UF2K7374" },
        { title: "11호 번역 『생각이 사람을 만든다』", price: "₩9,900", rev: "0원", state: "계정 검토", url: "https://play.google.com/store/books/details?id=LG8X6Q5LR29" },
        { title: "12호 번역 『부자가 되는 과학』", price: "₩9,900 · 66개국", rev: "0원", state: "계정 검토", url: "https://play.google.com/store/books/details?id=NWKF06ZJBJY" },
        { title: "13호 번역 『하루 24시간을 쓰는 법』", price: "₩9,900 · 66개국", rev: "0원", state: "계정 검토", url: "https://play.google.com/store/books/details?id=R275LHL0K6Q" },
        { title: "14호 번역 『내 발밑의 다이아몬드』", price: "₩9,900 · 66개국", rev: "0원", state: "계정 검토", url: "https://play.google.com/store/books/details?id=PJ3C9JEDJ44" }
      ] },
    { name: "유페이퍼", note: "7권 판매신청 · 12월 무료 한도 소진(8호부터 2027-01)", status: "판매중", tone: "ok", url: "https://moneyarchivelab.upaper.kr",
      items: [
        { title: "1호 지원금·연말정산 (355728)", price: "9,900원", rev: "0원", state: "판매신청", url: "https://moneyarchivelab.upaper.kr" },
        { title: "2호 전세·월세 체크북 (355748)", price: "9,900원", rev: "0원", state: "판매신청", url: "https://moneyarchivelab.upaper.kr" },
        { title: "5호 AI 부업 (355971)", price: "9,900원", rev: "0원", state: "판매신청", url: "https://moneyarchivelab.upaper.kr" },
        { title: "6호 청약·줍줍 (356160)", price: "9,900원", rev: "0원", state: "판매신청", url: "https://moneyarchivelab.upaper.kr" },
        { title: "7호 대출이자 반값 (356277)", price: "9,900원", rev: "0원", state: "판매신청", url: "https://moneyarchivelab.upaper.kr" },
        { title: "8·9호", price: "9,900원", rev: "0원", state: "2027-01 무료 등록 대기", url: "https://moneyarchivelab.upaper.kr" }
      ] },
    { name: "영문 블로그", note: "Smart Money & Productivity Lab · 20편 · 웹툴 10종 연결", status: "20편", tone: "ok", url: "https://moneyarchivelab.blogspot.com" },
    { name: "티스토리", note: "내 돈 지키는 머니노트 · 14편 발행", status: "14편", tone: "ok", url: "https://view78561.tistory.com" },
    { name: "네이버 블로그", note: "꿀팁노트 · 12편 · 로그인 영수증 캡차로 막힘", status: "발행 대기", tone: "wait", url: "https://blog.naver.com/vudtpvudtp" },
    { name: "핀터레스트", note: "비즈니스 계정 · 자체 핀 14개 · 검로드 연결", status: "14핀", tone: "ok", url: "https://www.pinterest.com/moneyarchivelab/" },
    { name: "어도비 스톡", note: "MoneyArchiveLab · 8차 4장 In review · 진열 6건", status: "심사중", tone: "wait" },
    { name: "유튜브", note: "Haebom Studio(공모전 전용) · 해피트리Music · Elysian Healing Music · 마음백과 — 3채널 자동 제작", status: "4채널", tone: "ok", url: "https://www.youtube.com/@haebom.studio",
      items: [
        { title: "Haebom Studio (@haebom.studio)", price: "공모전 출품작만", rev: "0원", state: "공모전 전용 · 자동 업로드 제외", url: "https://www.youtube.com/@haebom.studio" },
        { title: "해피트리Music (구독 83 · 영상 16)", price: "수면·힐링 1시간 플레이리스트", rev: "0원", state: "롱폼+곡+숏츠 매일", url: "https://www.youtube.com/channel/UC4cQt1L8MTdHUtU_gUlVC1g" },
        { title: "Elysian Healing Music (@elysian1004music)", price: "듣기 좋은 음악 (피아노·어쿠스틱·로파이·재즈)", rev: "0원", state: "롱폼+곡+숏츠 매일", url: "https://www.youtube.com/@elysian1004music" },
        { title: "마음백과 (@maeumbaekgwa) — 구 장대양봉", price: "1분 생활심리·인간관계", rev: "0원", state: "이름·핸들 적용 대기(wewinjps1@gmail.com)", url: "https://www.youtube.com/@maeumbaekgwa" }
      ] },
    { name: "마플샵", note: "굿즈 5종 + 전자책·배경화면·스티커 · 정산 인증 남음", status: "정산 대기", tone: "wait", url: "https://marpple.shop/kr/moneyarchivelab",
      items: [
        { title: "10호 고정비 다이어트 계산서", price: "9,900원", rev: "0원", state: "심사 중", url: "https://marpple.shop/kr/moneyarchivelab" },
        { title: "콩몽이 폰 배경화면 사계 8종", price: "4,900원", rev: "0원", state: "공개 판매", url: "https://marpple.shop/kr/moneyarchivelab" },
        { title: "다이어리 스티커 23종", price: "3,900원", rev: "0원", state: "공개 판매", url: "https://marpple.shop/kr/moneyarchivelab" },
        { title: "2027 가계부 엑셀", price: "4,900원", rev: "0원", state: "심사 중", url: "https://marpple.shop/kr/moneyarchivelab" },
        { title: "굿즈 5종 (티셔츠·머그·폰케이스·토트백)", price: "확인 필요", rev: "0원", state: "공개 판매", url: "https://marpple.shop/kr/moneyarchivelab" }
      ] },
    { name: "itch.io", note: "유료 6종 + 무료 웹툴 2종 · PayPal 정산", status: "판매중", tone: "ok", url: "https://moneyarchivelab.itch.io/",
      items: [
        { title: "유료 6종 ($9·$9·$29·$12·5호 $12·6호 $14)", price: "$9~$29", rev: "0원", state: "판매중", url: "https://moneyarchivelab.itch.io/" },
        { title: "무료 웹툴 fixed-cost-audit · 13-week-cash-flow", price: "무료", rev: "0원", state: "공개", url: "https://moneyarchivelab.itch.io/" }
      ] },
    { name: "크몽", note: "전문가 인증 완료 · 사업계획서 #903925 심사중", status: "심사중", tone: "wait", url: "https://kmong.com",
      items: [
        { title: "사업계획서 작성 대행 (#903925)", price: "150,000원", rev: "0원", state: "심사중", url: "https://kmong.com" },
        { title: "번역·자막 (#902152)", price: "25,000원", rev: "0원", state: "어학 증빙 미비로 비승인", url: "https://kmong.com" }
      ] }
  ],

  /* kind: 마감 | 발표 | 일정 */
  /* kind: 마감 | 발표 | 일정
     상세 필드: submit 접수·출품일 / prize 상금 / result 발표일 / state 진행 상태 / url 제출·확인 링크
     확인되지 않은 값은 "확인 필요"로 둔다(추측 금지). */
  contests: [
    { name: "K-water AI 경진대회", date: "2026-12-13T10:00:00+09:00", kind: "마감", note: "최종 ZIP 제출 · 형식검사 10/10 통과", tag: "국내",
      submit: "2026-12-03", prize: "확인 필요", result: "확인 필요", state: "최종 ZIP 제출 대기", url: "https://www.kwater.or.kr" },
    { name: "KALIS 시설물 점검보고서 지능화", date: "2026-12-11T00:00:00+09:00", kind: "마감", note: "PDF 3종 완성 · 통신사+SMS 인증 남음", tag: "국내",
      submit: "2026-12-09", prize: "확인 필요", result: "확인 필요", state: "인증 후 제출", url: "" },
    { name: "㈜선행 법인 설립", date: "2026-12-14T09:30:00+09:00", kind: "일정", note: "startbiz 셀프 설립 → 사업자등록 → 통신판매업 → 법인통장", tag: "창업",
      submit: "—", prize: "—", result: "—", state: "서류 확인", url: "https://www.startbiz.go.kr" },
    { name: "종근당 깨노니 CM송 본선", date: "2026-12-14T12:00:00+09:00", kind: "일정", note: "유튜브 Shorts · 인스타 릴스 출품 · 수상 발표 12/25", tag: "국내",
      submit: "2026-12-04", prize: "확인 필요", result: "2026-12-25", state: "본선 진출(출품 완료)", url: "" },
    { name: "UGREEN Hackathon 2026 on AI NAS", date: "2026-12-16T23:59:00+09:00", kind: "마감", note: "「Supplier Invoice Audit」 Devpost 제출", tag: "$46K",
      submit: "2026-12-09", prize: "$46,000", result: "확인 필요", state: "제출 완료 · 심사 대기", url: "https://devpost.com/software/supplier-invoice-audit" },
    { name: "춘천MBC AI영상 「면발」", date: "2026-12-17T12:00:00+09:00", kind: "발표", note: "김창중 국장 접수 회신", tag: "국내",
      submit: "2026-12-04", prize: "확인 필요", result: "2026-12-17", state: "발표 대기", url: "" },
    { name: "신용보증재단 캐릭터 3종", date: "2026-12-18T12:00:00+09:00", kind: "발표", note: "캐릭터 3종 출품", tag: "국내",
      submit: "2026-12-04", prize: "확인 필요", result: "2026-12-18", state: "발표 대기", url: "" },
    { name: "매경 AladdinX 「닫는 날」", date: "2026-12-20T23:59:00+09:00", kind: "마감", note: "4쪽 완성 · 인증 메일 미수신으로 보류", tag: "국내",
      submit: "보류", prize: "확인 필요", result: "확인 필요", state: "보류(인증 메일 필요)", url: "" },
    { name: "제주어 AI 음악", date: "2026-12-20T23:59:00+09:00", kind: "마감", note: "JEJU2026-0193 · 활동명 해봄", tag: "국내",
      submit: "2026-12-03", prize: "확인 필요", result: "확인 필요", state: "접수 완료", url: "" },
    { name: "전남대 지역사회 창업아이디어", date: "2026-12-22T13:00:00+09:00", kind: "발표", note: "「GACHI ON」 PDF 4종 · 통과 시 광주 발표평가", tag: "국내",
      submit: "2026-12-05", prize: "확인 필요", result: "2026-12-22", state: "서류 통과 시 발표평가", url: "" },
    { name: "Codegeist 2026", date: "2026-12-23T23:59:00+09:00", kind: "마감", note: "「Precedent」 제출 완료 · Marketplace 보너스 pending", tag: "$120K",
      submit: "2026-12-06", prize: "$120,000", result: "확인 필요", state: "제출 완료", url: "https://devpost.com/software/precedent-decision-memory-for-jira-v9wf0i" },
    { name: "NEXMUSE 2027", date: "2026-12-28T23:59:00+09:00", kind: "마감", note: "「ANALOG HEART」 NEX-2027-000149", tag: "국제",
      submit: "2026-12-07", prize: "확인 필요", result: "확인 필요", state: "접수 완료(서명본 재접수)", url: "" },
    { name: "국가유산 재난안전 포스터", date: "2026-12-28T23:59:00+09:00", kind: "마감", note: "「유산 쌍둥이 관제」 기획안·목업 2종", tag: "국내",
      submit: "제작 완료", prize: "확인 필요", result: "확인 필요", state: "제출 준비", url: "" },
    { name: "Flick AI Film Festival", date: "2027-01-05T23:59:00+09:00", kind: "발표", note: "2편 출품", tag: "국제",
      submit: "2026-12-05", prize: "확인 필요", result: "2027-01-05", state: "발표 대기", url: "https://flick.art" },
    { name: "Chroma Awards S2", date: "2027-01-08T23:59:00+09:00", kind: "마감", note: "8편 Pending · MV·Micro-Drama·Ad·BTS", tag: "$450K",
      submit: "2026-12-07~12-09", prize: "$450,000+", result: "확인 필요", state: "8편 Pending", url: "https://submit.chromaawards.com" },
    { name: "Open Agentic Web Challenge", date: "2027-01-12T01:00:00+09:00", kind: "마감", note: "「NeighborCover」 제출 · 1/11 16:00 UTC 마감", tag: "$10K",
      submit: "2026-12-08", prize: "$10,000+", result: "확인 필요", state: "제출 완료", url: "https://devpost.com/software/neighborcover-neighbourly-shift-cover-no-marketplace" },
    { name: "Cloud9 × JetBrains", date: "2027-01-12T23:59:00+09:00", kind: "마감", note: "「DraftRoom」 · PC JetBrains Junie 활성화 필요", tag: "$25K",
      submit: "제작 완료", prize: "$25,000", result: "확인 필요", state: "PC 활성화 후 제출", url: "https://wewinjps.github.io/draftroom/" },
    { name: "SCENE 숏드라마 「엄마의 목소리」", date: "2027-01-15T23:59:00+09:00", kind: "발표", note: "6739c70e-78da-4e9b-ae9a-8d490576e36f", tag: "국제",
      submit: "2026-12-05", prize: "확인 필요", result: "2027-01-15", state: "발표 대기", url: "" },
    { name: "AWS Amplify Your Ideas", date: "2027-01-16T16:59:00+09:00", kind: "마감", note: "「Baton」 · 라이브 배포 남음", tag: "$100K",
      submit: "2026-12-07", prize: "$100,000", result: "확인 필요", state: "등록 완료 · 라이브 배포 남음", url: "https://builder.aws.com" },
    { name: "밝은성모안과 디자인", date: "2027-01-22T23:59:00+09:00", kind: "마감", note: "「ㅅㅁ 시력표」 포스터·카드뉴스 10장", tag: "국내",
      submit: "제작 완료", prize: "확인 필요", result: "확인 필요", state: "제출 준비", url: "" },
    { name: "여성정책 숏폼 2편", date: "2027-01-31T23:59:00+09:00", kind: "발표", note: "접수 21253239 · 98862740 · 2027년 1월 발표(정확한 날짜 확인 필요)", tag: "국내",
      submit: "2026-12-04", prize: "확인 필요", result: "2027-01(확인 필요)", state: "발표 대기", url: "" },
    { name: "해냄 인문·사회 도서", date: "2027-02-04T23:59:00+09:00", kind: "마감", note: "89쪽 패키지 완성 · 캡차 접수만 남음", tag: "국내",
      submit: "제작 완료", prize: "확인 필요", result: "확인 필요", state: "캡차 접수 남음", url: "" },
    { name: "상주시 대표축제 「삼백 밥상」", date: "2027-02-20T12:00:00+09:00", kind: "발표", note: "D-20261207-0029 · 본선 6팀 PPT", tag: "국내",
      submit: "2026-12-08", prize: "총 6,000만 원(대상 3,000·최우수 2,000·우수 1,000)", result: "2027-02-20", state: "본선 6팀 발표 대기", url: "" },
    { name: "Flick AI Vertical Drama", date: "2027-02-20T23:59:00+09:00", kind: "발표", note: "「MOM'S VOICE」 EP.1 · 2027-02-20까지 공개 유지", tag: "$27.5K",
      submit: "2026-12-06", prize: "$27,500", result: "2027-02-20", state: "공개 유지 중", url: "https://flick.art" },
    { name: "Cascade Greenlight", date: "2027-02-28T23:59:00+09:00", kind: "발표", note: "「THE BEEKEEPER」 제출 · 2027년 2월 발표", tag: "국제",
      submit: "2026-12-07", prize: "확인 필요", result: "2027-02", state: "발표 대기", url: "" }
  ],

  /* 외부 접수·인증 대기 건 — 3종 런처(열기/원고 복사/피클 인계)에 쓴다.
     url은 확인된 주소만 넣는다. 주소가 없으면 열기 버튼을 숨기고 복사·인계만 남는다. */
  exec: [
    {
      id: "groble", title: "그로블 판매자 인증 — 상품 4종 판매개시 대기",
      note: "정산 은행 선택 + 본인인증 + 통장 사본. 끝나면 4종이 바로 판매됩니다.",
      due: "상시", url: "https://www.groble.im/products/kWwmFx",
      draftTitle: "그로블 판매자 인증 요청",
      draftSummary: "상품 4종(전자책) 등록 완료. 판매자 인증만 남아 판매개시 대기 중.",
      draftBody: "인증 필요 항목: ① 정산 계좌(농협) ② 본인인증 ③ 통장 사본. 완료 후 4종 자동 공개."
    },
    {
      id: "bookk3", title: "부크크 3호 「2027 주식 기술적분석 실전 교과서」 심사",
      note: "12/08 심사 제출(사업번호 710864). 1·2호는 이미 판매중입니다.",
      due: "결과 대기", url: "https://bookk.co.kr",
      draftTitle: "2027 주식 기술적분석 실전 교과서",
      draftSummary: "A4 26쪽·도해 17개. 기술적 분석 개념을 예시와 함께 정리한 교재.",
      draftBody: "저자 머니아카이브랩 · 정가 9,900원 · 판매처: 부크크·그로블·크티. [페이지 구성은 확인 필요]"
    },
    {
      id: "aladdinx", title: "매경 AladdinX 「닫는 날」 (마감 12/20)",
      note: "4쪽 완성. 인증 메일·문자가 오지 않아 보류 상태입니다.",
      due: "12/20", url: "https://aladdinx.app",
      draftTitle: "닫는 날 — 4쪽",
      draftSummary: "제출본 4쪽 완성. 인증 단계만 남음.",
      draftBody: "앱에서 인증을 마치고 4쪽 PDF를 업로드하면 접수 완료. [파일 경로는 내 PC 확인 필요]"
    },
    {
      id: "chroma", title: "Chroma Awards S2 — 8편 Pending (마감 1/8)",
      note: "MV·광고·BTS·마이크로드라마 8편 제출. 전부 심사 대기입니다.",
      due: "2027-01-08", url: "https://submit.chromaawards.com/",
      draftTitle: "Chroma Awards S2 제출 묶음",
      draftSummary: "8편 제출 완료(Pending). 추가 보완 시 같은 계정에서 수정 가능.",
      draftBody: "작품: SHE REMEMBERS IT WRONG · MYEONBAL · ANALOG HEART · MOM'S VOICE 5부작 · 우리 동네 장부 등."
    },
    {
      id: "devpost", title: "Devpost 2건 — Codegeist·Open Agentic Web",
      note: "제출 완료. 마감 전 보완(영상·설명) 수정이 가능합니다.",
      due: "12/23 · 2027-01-12", url: "https://devpost.com/software/precedent-decision-memory-for-jira-v9wf0i",
      draftTitle: "Precedent / NeighborCover",
      draftSummary: "Codegeist($120,000) 「Precedent」· Open Agentic Web($10,000+) 「NeighborCover」 제출 완료.",
      draftBody: "보완하려면 Devpost 프로젝트 Edit에서 설명·영상·링크를 수정합니다."
    },
    {
      id: "thenus-study", title: "「그때우리」 리뉴얼·기부 모델 연구 (숙제)",
      note: "컨셉: 추억과 소중함의 공간 — 우리가 현재 살아가며 만들어가는 커뮤니티. ① 커뮤니티 요소 ② 0원·법적 무결점 기부 형태 ③ 홈 구성안.",
      due: "12/16 22:00", url: "https://wewinjps.github.io/thenus/",
      draftTitle: "「그때우리」 리뉴얼·기부 모델 연구 노트",
      draftSummary: "① 일상 기억·타임캡슐·감사/응원 아카이브 ② 참여형 소액기부·ESG 매칭·선행 연계 ③ 홈페이지 구성안 + 0원 예산.",
      draftBody: "기존 버전은 deliverables/backup-thenus-v1(사이트 커밋 a5b9462 + 설계문서 + tar.gz)에 보존. 결과물은 홈 구성안 1장과 기부 모델 3안 비교표로 정리."
    }
  ],

  commands: [
    "오늘 통합배치 결과를 한 줄씩 요약해줘",
    "고상금 공모전 중 1등 가능한 것만 3건 골라 바로 접수해줘",
    "이번 주 마감 공모전 체크해서 놓치는 것 없게 정리해줘",
    "심사·승인 대기 전부 점검해서 지금 상태로 알려줘",
    "새 전자책 1권 기획부터 표지까지 완성해서 등록해줘",
    "번역 명저 완역 다음 권 진행해줘",
    "티스토리 다음 호 발행해줘",
    "막힌 인증·가입은 뚫어서 끝까지 처리해줘",
    "돈줄스캐너 오늘 시장 브리핑 정리해줘",
    "「그때우리」 리뉴얼·기부 모델 연구 숙제를 진행해줘 — ① 커뮤니티 핵심 요소(일상 기억·타임캡슐·감사/응원 아카이브) ② 0원·법적 무결점 기부 형태(참여형 소액기부·ESG 매칭·선행 연계) ③ 홈페이지 구성안을 표로 정리하고, 후원·심사용 1장 요약까지 만들어줘",
    "「그때우리」 홈페이지 구성안 1장을 만들어줘 — 히어로 문구 3안·핵심 3섹션·0원 기부 동선·6개월 일정까지, 자체 제작 0원 기준으로",
    "내가 직접 해야 할 일만 뽑아서 알려줘"
  ],

  tasks: [
    { id: "t1", text: "그린마트 농할 신청 — 투게더포스 시험 영수증·판매내역 엑셀 첨부", due: "12/10 18:00" },
    { id: "t2", text: "KALIS 공모전 인증 마무리 (통신사 + SMS)", due: "12/10 24:00" },
    { id: "t3", text: "K-water 최종 ZIP 10:00 제출 · kwater-train.zip PC 다운로드", due: "12/13 10:00" },
    { id: "t4", text: "㈜선행 법인 설립 서류 확인 (감사 1명 = 부모님, 지분 0%)", due: "12/14 09:30" },
    { id: "t5", text: "매경 AladdinX 인증 메일 확인 후 제출", due: "12/20" },
    { id: "t6", text: "「그때우리」 리뉴얼·기부 모델 연구 숙제 — 커뮤니티 요소·0원 기부 형태·홈 구성안", due: "12/16 22:00" }
  ]
};
