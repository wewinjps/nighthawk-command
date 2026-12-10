/* 나이트호크 AI 커맨드 센터 — 현황 데이터
   숫자와 날짜는 2026-12-09 19:06 통합 기록에서 옮겼고, 확인 가능한 것은 2026-12-10 14:00에 다시 확인했다.
   주최 측 공고가 바뀌면 CONTESTS 의 date 만 고치면 D-day 가 다시 계산된다. */
window.NH = {
  asOf: "2026-12-09 19:06 기준 · 2026-12-10 14:00 링크 확인",
  monthSubs: 44,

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
    { name: "검로드", note: "가계부·트래커·번들 12종 (번역 명저 2종 포함)", status: "판매중", tone: "ok", url: "https://moneyarchivelab.gumroad.com" },
    { name: "크티", note: "전자책·디지털 13종 · 정산 계좌·이메일 미완", status: "일부 대기", tone: "wait", url: "https://ctee.kr/place/moneyarchivelab" },
    { name: "돌파구", note: "자막 번역 1종 활성 · 고단가 4종 검토중", status: "검토중", tone: "wait", url: "https://dolpagu.com" },
    { name: "그로블", note: "한국 원화 결제 · 상품 4종 등록 · 판매자 인증 대기", status: "인증 대기", tone: "wait", url: "https://www.groble.im/products/kWwmFx" },
    { name: "부크크", note: "1·2호 판매중 · 3호 심사 제출", status: "판매중", tone: "ok", url: "https://bookk.co.kr/bookStore/6b0f51847c32e1dbc536acc3" },
    { name: "Google Play 북스", note: "전자책 9권 + 번역 명저 2종 제출 · 정산·세금 대기", status: "정산 대기", tone: "wait" },
    { name: "유페이퍼", note: "7권 판매신청 · 12월 무료 등록 한도 소진", status: "판매중", tone: "ok", url: "https://moneyarchivelab.upaper.kr" },
    { name: "영문 블로그", note: "Smart Money & Productivity Lab · 20편 · 웹툴 10종 연결", status: "20편", tone: "ok", url: "https://moneyarchivelab.blogspot.com" },
    { name: "티스토리", note: "내 돈 지키는 머니노트 · 14편 발행", status: "14편", tone: "ok", url: "https://view78561.tistory.com" },
    { name: "네이버 블로그", note: "꿀팁노트 · 12편 · 로그인 영수증 캡차로 막힘", status: "발행 대기", tone: "wait", url: "https://blog.naver.com/vudtpvudtp" },
    { name: "핀터레스트", note: "비즈니스 계정 · 자체 핀 14개 · 검로드 연결", status: "14핀", tone: "ok", url: "https://www.pinterest.com/moneyarchivelab/" },
    { name: "어도비 스톡", note: "MoneyArchiveLab · 8차 4장 In review · 진열 6건", status: "심사중", tone: "wait" },
    { name: "유튜브", note: "Haebom Studio · 해피트리Music(구독 83) · ELYSIAN SOUND", status: "3채널", tone: "ok", url: "https://www.youtube.com/@haebom.studio" },
    { name: "마플샵", note: "굿즈 5종 + 전자책·배경화면·스티커 · 정산 인증 남음", status: "정산 대기", tone: "wait", url: "https://marpple.shop/kr/moneyarchivelab" },
    { name: "itch.io", note: "유료 6종 + 무료 웹툴 2종 · PayPal 정산", status: "판매중", tone: "ok", url: "https://moneyarchivelab.itch.io/" },
    { name: "크몽", note: "전문가 인증 완료 · 사업계획서 #903925 심사중", status: "심사중", tone: "wait", url: "https://kmong.com" }
  ],

  /* kind: 마감 | 발표 | 일정 */
  contests: [
    { name: "K-water AI 경진대회", date: "2026-12-13T10:00:00+09:00", kind: "마감", note: "최종 ZIP 제출 · 형식검사 10/10 통과", tag: "국내" },
    { name: "㈜선행 법인 설립", date: "2026-12-14T09:30:00+09:00", kind: "일정", note: "startbiz 셀프 설립 → 사업자등록 → 통신판매업 → 법인통장", tag: "창업" },
    { name: "종근당 깨노니 CM송 본선", date: "2026-12-14T12:00:00+09:00", kind: "일정", note: "유튜브 Shorts · 인스타 릴스 출품작", tag: "국내" },
    { name: "춘천MBC AI영상 「면발」", date: "2026-12-17T12:00:00+09:00", kind: "발표", note: "김창중 국장 접수 회신", tag: "국내" },
    { name: "신용보증재단 캐릭터 3종", date: "2026-12-18T12:00:00+09:00", kind: "발표", note: "캐릭터 3종 출품", tag: "국내" },
    { name: "매경 AladdinX 「닫는 날」", date: "2026-12-20T23:59:00+09:00", kind: "마감", note: "4쪽 완성 · 인증 메일 미수신으로 보류", tag: "국내" },
    { name: "제주어 AI 음악", date: "2026-12-20T23:59:00+09:00", kind: "마감", note: "JEJU2026-0193 · 활동명 해봄", tag: "국내" },
    { name: "Codegeist 2026", date: "2026-12-23T23:59:00+09:00", kind: "마감", note: "$120,000 · 「Precedent」 제출 완료", tag: "$120K" },
    { name: "NEXMUSE 2027", date: "2026-12-28T23:59:00+09:00", kind: "마감", note: "「ANALOG HEART」 NEX-2027-000149", tag: "국제" },
    { name: "국가유산 재난안전 포스터", date: "2026-12-28T23:59:00+09:00", kind: "마감", note: "「유산 쌍둥이 관제」 기획안·목업 2종", tag: "국내" },
    { name: "Chroma Awards S2", date: "2027-01-08T23:59:00+09:00", kind: "마감", note: "$450,000+ · 8편 Pending", tag: "$450K" },
    { name: "Open Agentic Web Challenge", date: "2027-01-12T01:00:00+09:00", kind: "마감", note: "$10,000+ · NeighborCover 제출 · 1/11 16:00 UTC", tag: "국제" },
    { name: "Cloud9 × JetBrains", date: "2027-01-12T23:59:00+09:00", kind: "마감", note: "$25,000 · DraftRoom · PC 활성화 필요", tag: "$25K" },
    { name: "AWS Amplify Your Ideas", date: "2027-01-16T16:59:00+09:00", kind: "마감", note: "$100,000 · Baton · 라이브 배포 남음", tag: "$100K" },
    { name: "밝은성모안과 디자인", date: "2027-01-22T23:59:00+09:00", kind: "마감", note: "「ㅅㅁ 시력표」 포스터·카드뉴스 10장", tag: "국내" },
    { name: "해냄 인문·사회 도서", date: "2027-02-04T23:59:00+09:00", kind: "마감", note: "89쪽 패키지 완성 · 캡차 접수만 남음", tag: "국내" },
    { name: "상주시 대표축제 「삼백 밥상」", date: "2027-02-20T12:00:00+09:00", kind: "발표", note: "본선 6팀 시 PPT 발표 · 총상금 6,000만", tag: "국내" },
    { name: "Cascade Greenlight", date: "2027-02-28T23:59:00+09:00", kind: "발표", note: "「THE BEEKEEPER」 제출 · 2027년 2월 발표", tag: "국제" }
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
    "내가 직접 해야 할 일만 뽑아서 알려줘"
  ],

  tasks: [
    { id: "t1", text: "그린마트 농할 신청 — 투게더포스 시험 영수증·판매내역 엑셀 첨부", due: "12/10 18:00" },
    { id: "t2", text: "KALIS 공모전 인증 마무리 (통신사 + SMS)", due: "12/10 24:00" },
    { id: "t3", text: "K-water 최종 ZIP 10:00 제출 · kwater-train.zip PC 다운로드", due: "12/13 10:00" },
    { id: "t4", text: "㈜선행 법인 설립 서류 확인 (감사 1명 = 부모님, 지분 0%)", due: "12/14 09:30" },
    { id: "t5", text: "매경 AladdinX 인증 메일 확인 후 제출", due: "12/20" }
  ]
};
