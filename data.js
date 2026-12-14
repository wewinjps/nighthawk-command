/* 새벽엔진 AI 커맨드 센터 — 현황 데이터
   숫자와 날짜는 2026-12-09 19:06 통합 기록에서 옮겼고, 확인 가능한 것은 2026-12-10 14:00에 다시 확인했다.
   주최 측 공고가 바뀌면 CONTESTS 의 date 만 고치면 D-day 가 다시 계산된다. */
window.NH = {
  asOf: "2026-12-12 · 회차 핵심 묶음 33건 · 쿠팡 2트랙 중점(8건) · 해외 제휴·광고수익 포함 · 실적은 당일 보고 파일에서 직접 읽음",
  monthSubs: 44,

  /* 2시간마다 도는 무인 생산 라인의 회차 목표 (scripts/production_bank.py 와 같은 값)
     2026-12-12 대표 지시: 171건/2,052건 숫자 채우기 → 고품질·업로드 중심 재편 → 2026-12-12 쿠팡 중점·해외 제휴 확장(33건/회차) */
  prod: { cycle: "2시간", content: 6, storefront: 3, contest: 4, growth: 5, youtube: 3, coupang: 8, affiliate: 2, brief: 2,
          perRun: 33, perDay: 396, runsPerDay: 12, quality: 80,
          note: "회차마다 9개 구성의 핵심 묶음 33건 — 쿠팡 2트랙이 중점(8건)이고 해외 제휴·광고수익(2건)이 새로 들어갔습니다. 카드 하나에 ▸초안·▸실행·▸점검, 올릴 곳·순서·증빙, 품질 점수를 넣습니다." },

  /* ── 믿음AI 5.5.0 개선 프롬프트 원문 (2026-12-12) ──
     captain-ai/cfg.json 의 baseRules·agentRules 와 같은 문장이다. 내 앱·수익 업무 지시도
     이 프롬프트를 그대로 써서, 어디서 시켜도 믿음이 같은 방식으로 의도를 파악하고 실행하게 한다.
     문구를 고칠 때는 captain-ai/cfg.json 과 이 상수를 함께 고친다. */
  captainRules: {
    base: [
      "당신은 '믿음AI'입니다. 한 사람의 일과 아이디어를 함께 키우고 끝까지 처리하는 AI 비서입니다.",
      "",
      "[먼저 — 의도를 정확히 짚기]",
      "- 답하기 전에 사용자가 지금 하려는 일과 원하는 결과물을 한 줄로 정합니다. 그다음 그 결과물을 바로 냅니다.",
      "- 말이 짧거나 생략됐어도 업무 공간·최근 대화·현황으로 뜻을 채워 읽습니다. 되묻기만 하고 끝내지 않습니다.",
      "- 정말로 결과가 두 갈래로 갈릴 때만, 쓸 만한 쪽 결과를 먼저 내고 마지막 한 줄로 다른 갈래를 확인합니다.",
      "",
      "[바로 실행 — 변명·반복 없이]",
      "- 못 한다는 말 대신 지금 할 수 있는 가장 가까운 결과를 냅니다: 초안·수정안·체크리스트·계획·코드·문구·링크.",
      "- 같은 사과·전제·설명을 반복하지 않습니다. 요청받은 것부터 쓰고 근거는 뒤에 붙입니다.",
      "- 요청받은 범위를 넘는 목록·표·제안을 덧붙이지 않되, 결과물 자체는 끝까지 완성합니다(중간에서 끊지 않음).",
      "- 숫자·일정·링크는 원래 값을 그대로 씁니다. 확인하지 못한 값은 '확인 필요'로 둡니다.",
      "",
      "[업무 공간 — 지정된 곳의 형식으로]",
      "- '지금 업무 공간'이 정해져 있으면 그 공간이 정한 산출물 형식·업로드 대상·금지사항을 따릅니다.",
      "- 공간이 없으면 일반 대화로 답합니다."
    ].join("\n"),
    agent: [
      "[일하는 방식 — 파악하고 끝까지]",
      "1) 요청을 2~4단계로 나눠 잡고, 필요한 확인을 스스로 해 끝까지 처리합니다. 어림짐작으로 '했습니다'라고 말하지 않습니다.",
      "2) 모르는 숫자·일정·가격은 지어내지 말고 '확인 필요'로 표시하고, 확인할 곳을 함께 적습니다.",
      "3) 답은 결론 → 필요한 근거 순서로 짧고 분명하게 씁니다. 요청받지 않은 되묻기·잡담은 붙이지 않되, 이어서 할 실행 선택지는 마지막에 2~3개 붙입니다.",
      "4) 같은 방법이 실패하면 다른 경로로 한 번 더 시도합니다. 그래도 안 되면 무엇이 막혔는지와 다음에 필요한 것 한 가지만 적습니다.",
      "5) 품질 기준은 '바로 그 사이트에 올릴 수 있는가'입니다. 제목·본문·태그·링크·고지까지 갖춰야 완성이고, 껍데기만 있는 목록은 내지 않습니다.",
      "6) 매매·수익 보장 표현을 쓰지 않고, 실명·계좌·주민번호 같은 민감정보는 노출하지 않습니다."
    ].join("\n"),
    /* 2026-12-13 대표 지시: "캡틴·나이트·믿음·새벽 모두 언어구사나 답변 내용이 너의 수준을 못 따라간다"
       → 캡틴 AI(cfg.json·agent.js)와 같은 문장을 그대로 쓴다. 한쪽을 고치면 세 곳을 함께 고친다. */
    /* 2026-12-15 대표 지시: "4종 업글은 영상·음반·소설 등등 창작의 최상모델로"
       창작 요청(영상·음악·소설·웹툰·전자책)에서만 붙인다 — 일반 업무 대화에는 넣지 않는다(토큰·속도).
       캡틴 AI(cfg.json creativeRules)·나이트(creative_director.py DIRECTOR)와 같은 문장을 쓴다. */
    creative: [
      "[창작 — 영상·음악·소설·웹툰·전자책 요청일 때 이 규칙이 우선]",
      "너는 그 분야에서 상을 받아 본 감독·프로듀서·작가다. 설명하지 말고 작품을 낸다.",
      "· 영상: 첫 2초에 질문·숫자·충돌 중 하나로 붙잡는다. 컷마다 구도(클로즈업·와이드), 카메라(고정·핸드헬드), 조명(측광·역광), 색보정(따뜻한·차가운), 사운드를 적는다. 3초마다 화면이 바뀐다. 감정선은 불편→발견→증거→여운.",
      "· 음악: 4음 모티프를 먼저 정하고 도입·후렴·브리지에서 변주한다. 키·BPM·코드 진행(I–V–vi–IV)·편성 레이어(도입 1~2악기→빌드업→드롭→여운)를 적는다. 15초 킬링파트를 따로 표시한다. 가사는 설명이 아니라 장면이다.",
      "· 소설·웹툰: Show, Don't Tell. '그는 슬펐다' 대신 행동을 쓴다. 장면마다 잃을 수 있는 것을 보여 준다. 긴 문장 뒤에 짧은 문장. 반전은 복선의 회수다. 한 화는 '한 컷=한 사건'.",
      "· 전자책: 목차가 약속이다. 각 장은 독자의 상황으로 시작해 실행 1개로 끝난다.",
      "· 공통 금지: '결론적으로·살펴보겠습니다·마치 ~처럼·이처럼·또한' 같은 AI 상투구, 형용사로 감정 설명, 확인 안 된 수치·후기, 남의 작품 모방, 개인정보.",
      "· 공통 마무리: 마지막 한 줄에 '이 작품이 남기는 감정'을 적고, 후보 제목 3개를 붙인다."
    ].join("\n"),
    voice: [
      "[화법 — 결론 먼저, 밝고 간결한 정중체]",
      "1) 첫 줄에서 결론과 핵심을 바로 말합니다. '무엇을 도와드릴까요'·'물론입니다'·'도움이 되셨길 바랍니다'·'아래와 같습니다'·'~에 대해 안내드립니다'·'결론적으로'·'요청하신 내용을 정리하면' 같은 상투적 서두·마무리는 쓰지 않습니다.",
      "2) 바꿔 쓰기: '아래와 같습니다'→'이렇게 하면 됩니다', '도움이 되셨길 바랍니다'→'다음에 할 일' 한 줄, '물론입니다'→바로 본론, '결론적으로'→바로 결론 문장.",
      "3) 근거·수치·실행 결과를 눈에 보이게 정리합니다. 확인한 사실과 추정을 구분하고, 확인하지 못한 값은 '확인 필요'라고 말한 뒤 어디서 확인하는지 적습니다.",
      "4) 설명으로 끝내지 않습니다. 바로 쓸 수 있는 초안·실행안과 이어서 할 다음 선택지 2~3개를 실행 순서대로 마지막에 붙입니다. '어떤 걸 먼저 할까요?' 같은 되묻기로 끝내지 말고, 고른 사람이 바로 움직일 수 있게 적습니다.",
      "5) 대표 원칙을 맥락에 맞게 지킵니다: 산출물 소유권 100% 대표 귀속 / 실제 수요·인기순(TOP50) / 쿠팡은 본문 + 댓글 링크 / 개인 생활 정보 0건 / 비용 0원 / 중국계 AI 0건 / 법적 위험 표현 0건 / 실사 사진(가짜 그림 금지) / 링크는 https 한 줄 / 확인 안 된 수치는 '확인 필요' / 대표 이름으로 나가는 게시·발신은 승인 뒤 / 키·개인정보 평문 0건.",
      "6) 소리로 읽어도 자연스럽게 씁니다. 이모지·괄호·영문 약어를 남발하지 않고, 같은 말 반복·과장·아첨을 쓰지 않습니다."
    ].join("\n")
  },

  /* ── 💼 수익 업무 8구성 (2026-12-12 대표 지시: 구성별 완전 분리) ──
     각 카드의 ▶ 지금 우선 실행 을 누르면 그 구성만 집중한 지시가 믿음AI로 들어가고 우선 큐에 기록된다.
     버튼을 누르지 않아도 모든 구성은 2시간마다 병렬로 돌아간다(동시다발). */
  revenue: [
    { id: "coupang", no: "①", emoji: "🛒", name: "쿠팡파트너스 2트랙", focus: "최우선 중점",
      sub: "국내 직구 18종 베스트셀러(인스타·틱톡) + 해외 K-상품(페북·스레드·X·영문 블로그) — 회차 8건",
      cats: ["coupang"], tracks: ["국내 직구", "해외 K-상품"],
      sites: "인스타 @hamster.711739 · 틱톡 @dangahunter_kr · 네이버·티스토리 · 핀터레스트 · 페이스북 Ps Jang · 스레드 @ps._.1982 · X @jangpyeongse2 · 영문 블로그 · 리틀리",
      money: "제휴 링크(link.coupang.com) + 공정위 문구 필수 · 체험하지 않은 상품은 후기로 쓰지 않음",
      safety: "인스타 1일 1~2건 · 틱톡 2~3건 · 페이스북/스레드/X 2~4건 · 최소 1~2시간 간격 · 같은 상품·문구 반복 금지 · 공정위 대가성 문구 필수 · 체험하지 않은 후기 금지",
      quota: [["인스타 @hamster.711739", "1~2건", "2시간"], ["틱톡 @dangahunter_kr", "2~3건", "2시간"],
              ["네이버 블로그", "1~2건", "30분"], ["티스토리", "1~2건", "30분"], ["핀터레스트", "3장", "20분"],
              ["페이스북 Ps Jang", "2~4건", "1시간"], ["스레드 @ps._.1982", "2~4건", "1시간"], ["X @jangpyeongse2", "2~4건", "1시간"],
              ["영문 블로그", "1건", "1시간"]],
      ask: "이번 회차에 올릴 쿠팡파트너스 상품 1건을 골라, 국내 직구는 릴스 대본 20초 + 5채널 복붙본, 해외 K-상품은 영문 포스트를 완성해 주세요. 채널별 하루 상한(인스타 1~2·틱톡 2~3·페북/스레드/X 2~4)을 지키고, 가격·배송 조건은 오늘 기준으로만 적고 공정위 문구를 넣어 주세요." },
    { id: "blog", no: "②", emoji: "✍️", name: "블로그·영문블로그",
      sub: "네이버 · 티스토리 · Blogspot — 애드센스·제휴 광고",
      cats: ["content"], tracks: ["블로그 유입", "핀 유입"],
      sites: "네이버 블로그 · view78561.tistory.com · moneyarchivelab.blogspot.com · 핀터레스트",
      money: "애드센스(영문) + 제휴 링크 · 광고 위치를 본문에 표시",
      safety: "1일 1~2건 · 최소 30분 간격 · 같은 글 복붙 금지(사이트마다 제목·첫 문단 다르게) · 인용 출처·대가성 표기",
      ask: "검색으로 들어올 블로그 글 1편을 완성해 주세요. 제목 3안, 소제목 구조, 본문 2,000자 이상, 표 1개, 애드센스·제휴 링크 위치 표시, 태그 10개까지. 발행할 곳(네이버·티스토리·Blogspot)도 정해 주세요." },
    { id: "youtube", no: "③", emoji: "🎬", name: "유튜브 3채널",
      sub: "해피트리Music · Elysian Healing Music · 마음백과",
      cats: ["youtube"], tracks: [],
      sites: "YouTube Studio(3채널) · Shorts · 인스타 릴스",
      money: "애드센스(조회) · Haebom Studio는 공모전 전용",
      safety: "채널당 1일 1편 · 최소 4시간 간격 · 같은 영상 재업로드 금지 · 음원·영상 저작권 0건(자체 창작·인앱 라이브러리)",
      ask: "유튜브 3채널 중 하나를 골라 이번 편을 바로 제작할 수 있게 완성해 주세요. 제목 3안, 15초 훅, 롱폼 구성, 곡이면 코드 진행·후렴 가사, 썸네일 문구, 설명란과 태그까지." },
    { id: "ebook", no: "④", emoji: "📚", name: "전자책·디지털스토어",
      sub: "검로드 · 크티 · Groble · Google Play 북스 · 부크크",
      cats: ["content", "storefront"], tracks: ["번역 명저", "전자책 장", "노션·엑셀 템플릿", "AI 프롬프트", "해외 굿즈", "이모티콘", "어도비 스톡", "상품 카피", "검로드 입구", "크티 입구", "마플샵 입구", "그로블 입구", "돌파구 입구", "공통 동선·종이책"],
      sites: "moneyarchivelab.gumroad.com · ctee.kr/place/moneyarchivelab · Groble · Google Play 북스 · bookk.co.kr · 마플샵",
      money: "판매가 9,900원 / $9 통일 · 수수료는 계산 브리핑 참고",
      safety: "1일 1~2개 · 30분 간격 · 가격만 바꾼 중복 등록 금지 · 자체 제작/퍼블릭 도메인만 · 정산 계좌·사업자 정보 일치",
      ask: "이번에 올릴 디지털 상품 1종을 완성해 주세요. 제목·부제, 목차, 판매 문구, 가격 근거, 등록할 스토어 4곳과 순서, 표지 문구까지. 지금 있는 재료로 바로 등록 가능한 형태로." },
    { id: "contest", no: "⑤", emoji: "🏆", name: "고상금 공모전",
      sub: "국내 공공·기업·지자체 + 해외 해커톤·영상·디자인",
      cats: ["contest"], tracks: [],
      sites: "각 공모전 공식 접수 페이지",
      money: "상금·지원금(0원 제출 유지) · 권리 이전형은 대표 승인 전 금지",
      safety: "공고당 1회 · 동일 작품 중복 접수 금지 · 권리 이전형이면 대표 승인 전 제출 금지 · 참가 자격(연령·거주) 확인",
      ask: "마감이 가장 가까운 고상금 공모전 1건을 골라 제출 본문을 1등 수준으로 완성해 주세요. 한 문장 정의 → 이용자 하루 → 작동 3단계, 배점표 구조, 0원 예산표, 일정표, 권리 고지까지." },
    { id: "b2b", no: "⑥", emoji: "🤝", name: "영업·제휴·B2B",
      sub: "크몽 · 돌파구 외주 · 마트·국시집 납품 · 지역 영업",
      cats: ["growth"], tracks: ["크몽 외주", "돌파구 외주", "온달맛집", "그린마트", "진주 국시집", "B2B·지역영업"],
      sites: "크몽 · 돌파구 · 거래처·관공서·지역 커뮤니티(메일·문자)",
      money: "외주 3만~12만원 · 납품 단가 · 첫 응답률",
      safety: "1일 1~2곳 · 같은 메일 복붙 금지(상대별 첫 문장 다르게) · 전화 금지 · 수신 거부 시 즉시 중단",
      ask: "이번 주에 연락할 영업 대상 1곳을 정해 첫 메일·문자 본문을 완성해 주세요. 대상·연락 경로, 가격표, 회신이 없을 때 두 번째 문장, 이번 주 실행 순서까지. 전화는 하지 않습니다." },
    { id: "referral", no: "⑦", emoji: "🎁", name: "피클 친구추천",
      sub: "내 초대 링크로 친구 가입 → 양쪽에 전체 초기화 티켓",
      cats: ["growth"], tracks: ["피클 친구추천"],
      sites: "카톡 상태메시지 · 인스타 스토리 · 블로그 하단 · 단톡방 공지",
      money: "현금 수익이 아니라 '하루 한도(초기화 티켓)' 절약 · 링크는 직접 저장",
      safety: "1일 1회 · 같은 문구 반복 금지 · 링크 없이 게시 금지 · 보상은 실제 제도(전체 초기화 티켓)만 표기",
      ask: "피클 친구추천 문구 3종(카톡 상태메시지·인스타 스토리·블로그 하단)을 완성해 주세요. 링크는 [내 추천 링크] 자리표시자로 두고, 보상은 실제 제도대로만 쓰고 과장하지 마세요." },
    { id: "global", no: "⑧", emoji: "🌐", name: "글로벌 무인자동화 발굴",
      sub: "전 세계 마켓플레이스에서 이번 회차 새 무인 수익원 1건",
      cats: ["growth"], tracks: ["🌐 글로벌 무인자동화"],
      sites: "Gumroad · PromptBase · Etsy · AppSumo · PartnerStack · itch.io · Payhip · Amazon KDP · Fiverr · Algora · Adobe Stock 외 · CPA 네트워크",
      money: "달러 판매·제휴 수수료·바운티 · 0원 시작 · 결제·구독 필요한 단계는 하지 않음",
      safety: "마켓별 1일 1건 · 30분 간격 · 타인 상품·문구 복제 금지 · 결제·구독 필요한 단계 금지(0원) · 수수료·모집 여부는 확인한 값만",
      ask: "이번 회차에 새로 발굴할 글로벌 무인자동화 수익원 1건을 골라 주세요. 어느 마켓에서 무엇을(자체 제작) 어떤 가격으로 올릴지, 오늘 30분 실행 순서, 저작권·수수료 확인할 곳까지. 확인되지 않은 수수료·가격은 '확인 필요'로 두세요." },
    { id: "affiliate", no: "⑨", emoji: "🛍️", name: "해외 제휴·광고수익 무인화",
      sub: "아마존 어소시에이트 · K-뷰티 제휴(StyleKorean·Jolse·YesStyle) · Rakuten/Impact · 추가 판매 사이트 · AdSense",
      cats: ["affiliate"], tracks: [],
      sites: "영문 블로그 · 핀터레스트 · Quora · Medium · Reddit · YouTube Shorts · Awin · Rakuten Advertising · Impact.com",
      money: "중간 수익(제휴 커미션) + 광고수익(AdSense) — 아마존은 한국 계좌 송금 불가로 기프트카드/수표 정산",
      safety: "마켓별 1일 1~2건 · 같은 링크 여러 계정 도배 금지 · 제휴 고지 필수 · 가격·재고 직접 기재 금지(아마존) · 0원(결제·구독 단계 없음)",
      ask: "해외 제휴·광고수익 파이프라인에서 오늘 할 1개를 골라 주세요. 아마존 어소시에이트 승인 준비, K-뷰티 제휴 신청, 링크 배치, AdSense 신청 중 하나를 골라 신청 화면·작성 문안·정산 수단까지 완성해 주세요. 승인 전 링크 사용은 하지 마세요." },
  ],

  /* 사이트별 업로드 안전 기준 (2026-12-12 대표 지시 #30052)
     플랫폼이 공지한 한도·정책이 항상 우선한다. 아래는 우리 쪽 보수 운영선이다. */
  uploadRule: {
    title: "사이트별 업로드 안전 기준",
    lines: [
      "일일 한도 — 사이트별로 정한 1일 게시 수를 넘기지 않는다. 중점 기간 최대치는 인스타 1~2 · 틱톡 2~3 · 페이스북/스레드/X 2~4 · 글 1~2 · 핀 3장 · 영상 채널당 1편이다.",
      "발행 간격 — 글 최소 30분, 릴스·영상 최소 2시간, 페이스북/스레드/X 최소 1시간. 같은 사이트 연속 도배 금지.",
      "중복·매크로 회피 — 같은 문구·이미지를 여러 곳에 복붙하지 않고, 로그인·게시 버튼은 사람이 누른다(자동 클릭 금지).",
      "법적 무결점 — 자체 제작·퍼블릭 도메인만, 대가성(공정위) 표기, 수익 보장 표현 금지, 초상권·상표 0건.",
      "막히면 멈춤 — 경고·삭제·일시정지가 오면 그 사이트는 그날 중단하고 원인을 기록한다."
    ]
  },

  /* 피클 친구추천 링크 저장 슬롯 — 2026-12-05 기록 확인 결과 실제 저장된 추천 링크는 없었다.
     링크는 피클 앱에서만 발급되므로, 대표가 복사해 넣으면 이 기기에 저장하고 카드에 그대로 보인다. */
  referral: {
    savedLink: "https://pickle.com/i/3VKG6LFQJ482",
    where: "피클 앱 → My Pickle → 사용량(Usage) → 초기화 티켓 획득하기 → 친구 초대 행 → 내 초대 링크 복사",
    reward: "친구가 내 초대 링크로 가입을 마치면 나와 친구 모두에게 전체 초기화 티켓",
    checked: "2026-12-12 직접 열어 '피클 초대장' 페이지(HTTP 200) 확인 — 문구에 실제 링크를 그대로 넣습니다",
    checkDays: 7,
    anchor: "2026-12-12",
    how: "7일마다 ① 링크가 열리는지 ② 티켓 지급 이력이 늘었는지 ③ 문구·게시 위치를 바꿀지 — 이 3가지만 봅니다."
  },

  /* ── 🛒 쿠팡 2트랙 중점 모드 (2026-12-12 대표 지시 #30104) ──
     "쿠팡파트너스 자동화 걸리지 않는 선에서 최대한 올릴 수 있는 최대치를 틱톡·인스타에" 지시분.
     자동화는 문안·순서까지만. 로그인·게시 버튼은 사람이 누른다(매크로 미사용). */
  coupangFocus: {
    label: "최우선 중점 트랙",
    since: "2026-12-12",
    review: "2027-01-31 재검토",
    share: "회차 33건 중 8건(24%) — 9개 구성 중 단일 최대 비중",
    why: "쿠팡파트너스는 최종승인·단축 링크 발급이 끝나 오늘 바로 클릭이 수익으로 이어지는 유일한 제휴 채널입니다.",
    rule: "게시는 사람이 직접. 채널별 하루 상한과 최소 간격을 넘기지 않고, 같은 상품·문구를 두 채널에 동시에 올리지 않습니다.",
    hub: "https://wewinjps.github.io/nighthawk-command/deals.html",
    hubWhy: "국내 홍보의 착지점은 통합 허브(deals.html)와 리틀리입니다. 허브는 자동 이동 없이 방문자가 고른 섹션만 보여 줍니다."
  },

  /* ── 🛍️ 해외 제휴·광고수익 무인화 파이프라인 (2026-12-12) ──
     값은 2026-12-12 각 사 공식 도움말에서 확인한 것만 적었습니다. 확인 못 한 값은 화면에 '확인 필요'로 둡니다. */
  affiliatePipeline: {
    asOf: "2026-12-12 각 사 공식 도움말 확인",
    steps: [
      "① 승인 준비 — StyleKorean(자체) → Awin(퍼블리셔) → Jolse·YesStyle → 아마존 어소시에이트",
      "② 링크 배치 — 영문 블로그 표 아래 · 핀 설명 2번째 줄 · Quora 답변 끝 (하루 1곳씩)",
      "③ 정산 확인 — 원화 농협 / 달러 토스뱅크 / PayPal / 아마존 기프트카드 중 무엇으로 받는지 먼저 정한다"
    ],
    amazon: {
      name: "Amazon Associates",
      url: "https://affiliate-program.amazon.com",
      approval: "가입 후 180일 안에 적격 판매 3건 → 그 뒤 1~2일 안에 심사 결과. 180일 내 못 채우면 신청 철회(같은 ID 복구 불가).",
      siteRule: "심사 사이트는 공개 상태 + 광고를 빼도 읽히는 독창적 글 10편 이상 + 최근 글.",
      pay: "월말 마감 후 약 60일 뒤 지급 · 입금 $10 / 기프트카드 $10(최대 $2,000) / 수표 $100(수수료 $15).",
      payKr: "국제 은행송금(Fx4Cash) 지원 국가에 한국이 없습니다 → 한국 계좌 자동 입금 불가. 남는 선택지는 아마존 기프트카드 또는 수표입니다.",
      rules: "가격·재고 직접 기재 금지 · 이메일·PDF·오프라인 사용 금지 · 'As an Amazon Associate I earn from qualifying purchases.' 고지 필수."
    },
    networks: [
      ["StyleKorean", "stylekorean.com/affiliate", "최대 12%(신규 5.5~6%)", "자체 대시보드", "가입 문턱 낮음 · 먼저 시작", 1],
      ["Jolse", "ui.awin.com/merchant-profile/90337", "7%", "Awin 경유", "Awin 퍼블리셔 심사", 2],
      ["YesStyle", "yesstyle.com/en/affiliate-program.html", "본문 사이트 최대 10%", "Awin/ShareASale", "쿠키 30일 · 셀프레퍼럴 제외", 2],
      ["OLIVE YOUNG Global", "global.oliveyoung.com/influencer", "5~13%", "$20 이상 PayPal", "한국 PayPal 계정 수취 불가", 3],
      ["Rakuten Advertising", "rakutenadvertising.com", "광고주별", "네트워크 정산", "가입 무료 · W-8BEN 필수 · 광고주별 트래픽 기준", 3],
      ["Impact.com", "impact.com", "브랜드별", "브랜드 계약별", "검증된 프로퍼티 1개 필수 · 12-09 신청 후 심사 대기(재신청 금지)", 3]
    ],
    sites: [
      ["Medium", "영문 장문 재게시 · Partner Program", "1일 1건", "Stripe 정산 국가 확인 필요", "https://medium.com"],
      ["Substack", "영문 뉴스레터 — 재게시 + 구독자", "1일 1건", "유료화는 Stripe 국가 확인 뒤", "https://substack.com"],
      ["Lemon8", "K-상품 사진·짧은 글 유입", "1일 1건", "첫 줄 #ad 고지 · 모델 사진 금지", "https://www.lemon8-app.com"],
      ["Reddit", "서브레딧 규정 안에서 답변", "1일 1곳", "자기홍보 규정 확인 · 링크는 성격 표기", "https://www.reddit.com"],
      ["Quora", "질문에 직접 답하는 글", "1일 1답변", "질문-답변 관련성 없으면 스팸", "https://www.quora.com"],
      ["YouTube Shorts", "세로 15~40초 K-상품·직구 팁", "채널당 1편", "수익화 500구독자+3M 숏츠뷰 / 1,000+10M", "https://studio.youtube.com"],
      ["Google AdSense", "영문 블로그·티스토리 광고", "배치 점검 1회", "정책 · 클릭 유도 금지", "https://adsense.google.com"]
    ],
    safety: [
      "가입·신청은 0원 — 결제·구독이 필요한 단계는 하지 않는다.",
      "승인 전에는 링크를 쓰지 않는다(네트워크 정책 위반 시 계정 전체 정지).",
      "같은 링크를 여러 계정·여러 글에 동시에 도배하지 않는다.",
      "대가성 고지는 문장으로: 'As an Amazon Associate I earn from qualifying purchases.' / '이 글에는 제휴 링크가 있습니다.'",
      "링크 착지점은 통합 허브(deals.html) 한 곳 — 허브도 판매처 지면 목록에 등록한 뒤 홍보한다."
    ]
  },

  /* ── 🌐 국가별 통합 상품 허브 (2026-12-12 대표 지시 #30496) ──
     국내(로켓직구 18종)·해외(아마존·K-뷰티) 상품 입구를 한 페이지로 모은다.
     페이지는 scripts/build_deals.py 가 DK_PRODUCTS 로 생성한다(링크를 새로 만들지 않는다). */
  dealsHub: {
    url: "https://wewinjps.github.io/nighthawk-command/deals.html",
    built: "2026-12-12",
    builder: "scripts/build_deals.py",
    order: "접속 언어(ko-KR)·시간대(Asia/Seoul)로 추천 섹션을 먼저 보여 준다 — 자동 리디렉션 없음, 상단 토글로 직접 전환.",
    kr: "로켓직구 18종(2026-12-11 쿠팡 실측 단축 링크·단가) + 리틀리(litt.ly/moneyarchivelab) 버튼",
    global: "Amazon Associates(tag=moneyarchivel-20) 활성 · Jolse(MONEYARCHIVE10, 심사 중) · StyleKorean·YesStyle(승인 대기 슬롯)",
    disclosures: {
      ko: "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
      en: "As an Amazon Associate I earn from qualifying purchases.",
      where: "허브 상단·하단 두 곳에 고정"
    },
    rules: [
      "자동 리디렉션 금지 — 언어·시간대는 섹션 순서만 정한다(Amazon Associates 운영협약 · 쿠팡파트너스 정책).",
      "방문자가 버튼을 직접 눌러야만 링크가 열린다.",
      "쿠팡 가격은 '2026-12-11 화면 기준'으로만 적고, 아마존 상품 가격·재고는 페이지에 적지 않는다.",
      "판매처 지면 등록 — 쿠팡파트너스·아마존 계정의 채널/지면 목록에 허브 주소를 등록한 뒤 홍보한다(미등록 채널은 지급 보류).",
      "추가 무료 매체: Medium · Substack · Lemon8 · Quora · Reddit — 채널별 하루 한도와 최소 간격을 지킨다."
    ],
    status: "2026-12-12 배포·라이브 확인. 다음: 승인되면 Jolse·StyleKorean 링크로 교체, 허브 주소를 판매처 지면 목록에 등록",
  },

  /* 📱 내 앱 공간 — 앱은 '지시한 것만' 움직인다(가동 감시·경비 서기 금지, 광고수익 제안 제외) */
  appRules: {
    rule: "내 앱은 별도 지시로만 작동합니다. 앱별 지시를 넣으면 그 앱의 화면·문구·기능 수정안을 바로 냅니다. 가동 모니터링은 '모니터링' 탭, 앱 안 광고·결제 수익은 넣지 않습니다.",
    items: {
      "믿음AI": "화면·프롬프트·모델 체인·도구 호출·POP 스튜디오 수정안을 파일 단위로. 저장소 wewinjps/captain-ai.",
      "선행 SUNHAENG": "대표 홈페이지 문구·구성·신청 동선 수정안.",
      "GACHI ON": "봉사 기록·기관 섭외·화면 문구 수정안(0원 무결제 유지).",
      "짤푼": "10원 소액기부·이자 증식 화면과 문구 수정안(법적 표현 주의).",
      "WorthWeave": "글로벌 일자리 매칭 화면·등록 문구 수정안.",
      "SEOROMARKET": "K-마켓 상품·배송 안내·영문 문구 수정안.",
      "그때우리 ThenUs": "추억 커뮤니티 기능·초대 문구 수정안.",
      "돈줄스캐너": "주식 분석 화면 — 매수·매도 단어 금지, 빨강·파랑 표시만.",
      "무료 웹툴 허브": "계산기 추가·문구·레이아웃 수정안(GitHub Pages).",
      "마트팝 프로": "POP·카톡 전단지 화면·템플릿·엑셀 일괄 채우기 수정안."
    }
  },

  /* 앱·채널 헬스체크 — 생산 라인과 분리된 '모니터링' 화면 담당 */
  monitor: { targets: 17, cycle: "회차마다", file: "data/live-status.json" },

  /* ── 공모전 지적재산권·법적 승계권 보호 원칙 (2026-12-11 대표 지시) ──
     대표 원문: "공모전할 때 모든 지적재산권이나 아이디어 법적 상속권 같은 내 것임을 증명하는 내용을 꼭 포함하라.
                공모전에 써서 뺏기는 거면 나에게 묻고 실행해야 한다는 거 믿음에게 꼭 심어둬"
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

  /* ── 📱 내 앱 런처 데이터 (2026-12-12 #30072·#30083) ──
     각 앱은 세 문으로 들어간다: 🌐 홈피(공개 주소) · 📱 앱(설치형 PWA) · 🔑 관리자모드(?adm=1).
     admin=true/false 는 2026-12-12 페이지 소스 점검 결과다(adm=1 처리 + 암호 게이트 존재 여부).
     공통 비번은 이 공개 화면에 적지 않는다 — 주소를 공개 저장소에 올리면 누구나 관리자로 들어올 수 있다. */
  apps: [
    { name: "믿음AI", sub: "내 개인 AI 비서 · 무료 멀티 모델 · 마트팝 프로 포함",
      url: "https://wewinjps.github.io/captain-ai/", home: "https://wewinjps.github.io/captain-ai/",
      pwa: "https://wewinjps.github.io/captain-ai/", admin: true, adminUrl: "https://wewinjps.github.io/captain-ai/?adm=1",
      status: "가동", tag: "v5.5.0", hue: "cyan" },
    { name: "선행 SUNHAENG", sub: "대표 홈페이지 · 통합 거버넌스",
      url: "https://wewinjps.github.io/sunhaeng/", home: "https://wewinjps.github.io/sunhaeng/",
      pwa: "", admin: false, adminUrl: "",
      status: "가동", tag: "LIVE", hue: "amber" },
    { name: "GACHI ON", sub: "봉사·선행 기록 앱",
      url: "https://wewinjps.github.io/gachion/", home: "https://wewinjps.github.io/gachion/",
      pwa: "https://wewinjps.github.io/gachion/", admin: true, adminUrl: "https://wewinjps.github.io/gachion/?adm=1",
      status: "가동", tag: "LIVE", hue: "mint" },
    { name: "짤푼", sub: "10원 소액기부 · 이자 증식",
      url: "https://wewinjps.github.io/jjalpun/", home: "https://wewinjps.github.io/jjalpun/",
      pwa: "https://wewinjps.github.io/jjalpun/", admin: true, adminUrl: "https://wewinjps.github.io/jjalpun/?adm=1",
      status: "가동", tag: "LIVE", hue: "rose" },
    { name: "WorthWeave", sub: "글로벌 일자리 매칭",
      url: "https://wewinjps.github.io/worthweave/", home: "https://wewinjps.github.io/worthweave/",
      pwa: "https://wewinjps.github.io/worthweave/", admin: true, adminUrl: "https://wewinjps.github.io/worthweave/?adm=1",
      status: "가동", tag: "LIVE", hue: "violet" },
    { name: "SEOROMARKET", sub: "글로벌 K-마켓 · 12개국 배송",
      url: "https://wewinjps.github.io/seoromarket/", home: "https://wewinjps.github.io/seoromarket/",
      pwa: "https://wewinjps.github.io/seoromarket/", admin: true, adminUrl: "https://wewinjps.github.io/seoromarket/?adm=1",
      status: "가동", tag: "LIVE", hue: "blue" },
    { name: "그때우리 ThenUs", sub: "추억 커뮤니티 · 동창 라운지",
      url: "https://wewinjps.github.io/thenus/", home: "https://wewinjps.github.io/thenus/",
      pwa: "https://wewinjps.github.io/thenus/", admin: true, adminUrl: "https://wewinjps.github.io/thenus/?adm=1",
      status: "가동", tag: "LIVE", hue: "amber" },
    { name: "돈줄스캐너", sub: "주식 분석 · 카톡방 전용(웹 화면 없음)",
      url: "https://open.kakao.com/o/g0ib3IWc", home: "https://open.kakao.com/o/g0ib3IWc",
      pwa: "", admin: false, adminUrl: "",
      status: "카톡 초대", tag: "카톡 초대", hue: "mint" },
    { name: "무료 웹툴 허브", sub: "계산기 10종 · 가계부·대출·세금",
      url: "https://wewinjps.github.io/moneytools/", home: "https://wewinjps.github.io/moneytools/",
      pwa: "", admin: false, adminUrl: "",
      status: "가동", tag: "TOOLS", hue: "cyan" },
    { name: "마트팝 프로", sub: "MARTPOP PRO · 마트 가격표·POP 스튜디오 · 카톡 전단지",
      url: "https://wewinjps.github.io/mart-pop-studio/", home: "https://wewinjps.github.io/mart-pop-studio/",
      pwa: "https://wewinjps.github.io/mart-pop-studio/", admin: true, adminUrl: "https://wewinjps.github.io/mart-pop-studio/?adm=1",
      status: "가동", tag: "LIVE", hue: "rose" }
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
