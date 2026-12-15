/* Captain AI — 설정 한 곳
 * 결제·가격·AI 게이트웨이 주소는 전부 이 파일에서만 바꾼다. (나머지 코드 수정 불필요)
 *
 * 결제 공급자 2곳을 동시에 넣을 수 있다.
 *   · gumroad — 계정만 있으면 즉시 판매. 상품마다 '라이선스 키'를 켜면 앱이 키를 직접 검증한다.
 *   · paddle  — 정식 MoR(세금·환불·분쟁 대행). 계정 활성화(도메인 심사 + 신원 인증) 뒤 링크를 넣는다.
 * active 를 바꾸면 화면의 결제 버튼이 그쪽으로 붙는다. 비어 있는 쪽은 자동으로 다른 쪽을 쓴다.
 */
window.CPT_CONFIG = {
  version: "2.1.0",
  build: "2026-12-16",

  brand: {
    name: "새벽 AI",
    sub: "무인자동화 커맨드센터",
    nameLocal: {
      ko: "새벽 AI", ja: "ドーンAI", zh: "黎明 AI",
      es: "Dawn AI", fr: "Dawn AI", de: "Dawn AI", en: "Dawn AI"
    },
    subLocal: {
      ko: "무인자동화 커맨드센터", ja: "無人自動化コマンドセンター", zh: "无人自动化指挥中心",
      es: "Centro de automatización desatendida", fr: "Centre d'automatisation autonome",
      de: "Zentrale für unbeaufsichtigte Automatisierung", en: "Unattended Automation Command"
    },
    operator: "MoneyArchiveLab",
    contact: "wewinjps@gmail.com",
    site: "https://wewinjps.github.io/nighthawk-command/"
  },

  /* AI 호출 — 키는 서버에만 있고 앱은 게이트 토큰만 가진다. */
  api: {
    url: "https://donjul-api.onrender.com/api/v1/chat/completions",
    warm: "https://donjul-api.onrender.com/api/ai/warm",
    status: "https://donjul-api.onrender.com/api/ai/status",
    /* 주소가 죽었을 때 넘어갈 백업 주소(같은 OpenAI 호환 규격이어야 함). 비어 있어도 동작. */
    fallbackUrls: [],
    token: "FklXY-saxtpIB4tanzAVCmU1",
    timeoutMs: 45000,
    retry: 2,
    /* 기기당 실행 빈도 제한 — 오작동·스크립트 남용으로 크레딧·엔진을 낭비하는 것을 막는다 */
    maxRunsPerMinute: 12
  },

  /* 문서 출력 — 채팅 산출물을 진짜 .pdf 파일로 만드는 경로(한글 폰트·표 서식 유지) */
  report: {
    url: "https://donjul-api.onrender.com/api/report/pdf"
  },

  /* 운영 API — 익명 접속 집계 · 연령대(선택) · 7개 언어 공지 (js/captain-live.js, js/admin.js) */
  live: {
    base: "https://donjul-api.onrender.com",
    event: "/api/captain/event",
    notice: "/api/captain/notice",
    stats: "/api/captain/admin-stats",
    issues: "/api/captain/issues"
  },

  /* ── 앱 진입 동선 ────────────────────────────────────────
   * 로고 부팅 화면(2.5~3초) → 신규 유저 소개·간단 가입 → 메인 채팅.
   *  · bootMs: 일반 접속 부팅 길이. ?adm=1 은 bootAdminMs 로 빠르게 통과한다.
   *  · ?noboot=1 로 부팅 화면을 건너뛸 수 있다(관리·검증·파워유저용).
   *  · 부팅은 탭 세션당 1회만 — 새로고침으로 매번 기다리게 하지 않는다.
   */
  app: {
    bootMs: 5200,            /* 대문 오프닝 — 골드 방패가 반으로 갈라지며 열린다(화면에 약 3초) */
    bootAdminMs: 900,
    bootReducedMs: 900,
    introAgeBands: ["10s", "20s", "30s", "40s", "50s", "60s+"]
  },

  /* ── 채팅 첨부 ──────────────────────────────────────────
   * 파일은 기기에 남고, 내용(텍스트)과 기기에서 계산한 이미지·동영상 특성만 AI 로 보낸다.
   * vision: 게이트웨이가 이미지 픽셀을 전달할 수 있게 되면 true 로 바꾼다(현재 엔진은 전달하지 않는다).
   */
  chat: {
    vision: false,
    maxFiles: 5,
    maxFileMB: 25,
    maxTextChars: 12000,
    maxImagePx: 1400
  },

  /* 크레딧 정책 */
  credits: {
    trialHours: 120,         // 무료 무한 체험 5일(120시간)
    dailyRuns: 10,           // 6일째부터 하루 10회 = 100% 게이지 (자정 리셋)
    halfRuns: 5,             // 반 충전 팩 = 오늘 사용량 50%(5회) 복구
    fullRuns: 10,            // 올 충전 팩 = 오늘 사용량 100%(10회) 복구
    perRun: 1,               // 채팅 실행 1회 = 게이지 1칸
    browserRun: 2,           // 🖥️ 브라우저 작업 = 게이지 2칸
    maxInputChars: 8000,
    tokens: { fast: 1600, precise: 4096, creative: 3600 }
  },

  /* ── 결제 ─────────────────────────────────────────────
   * 해외: Gumroad · Payhip · Paddle / 국내: 크티(ctee.kr) — 카카오페이·토스·네이버페이
   * 각 공급자의 checkout.<상품ID> 에 링크를 넣으면 화면에 그 결제 수단이 나타난다.
   * active 는 '기본 버튼'이 향할 공급자. 국내(ko) 접속자는 direct_kr 이 먼저 노출된다.
   */
  payment: {
    active: "",
    providers: {
      gumroad: {
        label: "Gumroad",
        merchantOfRecord: "Gumroad, Inc.",
        /* 화면에 노출하는 4종 — 반 충전 · 올 충전 · 한 달 이용권 · 1년 이용권 */
        checkout: { half: "", full: "", pass30: "", passYear: "" },
        /* Gumroad 상품 설정에서 'Generate a unique license key' 를 켠 뒤 상품ID를 넣는다 */
        products: {
          /* 지금 판매 중인 4종 — 이용권은 기간 무한, 충전 팩은 오늘 사용량 복구 */
          "Whk_hUl2iwYOQDgEulXreQ==": { plan: "pass", days: 30 },     // 한 달 이용권 (30일)
          "dHk35lM02oGwHNMzs4wTNQ==": { plan: "pass", days: 365 },    // 1년 이용권
          "azYneStX3YaQo5joFy9a5g==": { runs: 5 },   // 반 충전 팩 (50%)
          "EWWai-o6VQxVs8JygWNTXQ==": { runs: 10 },  // 올 충전 팩 (100%)
          /* 구 상품 — 이미 발급된 활성키가 계속 열리도록 검증 목록에만 남긴다(화면에는 없음) */
          "9_I_OrE9JwHEk6VZFl60OA==": { runs: 50 },
          "50oHJ9kTb6FiovRQ06aplA==": { runs: 150 },
          "0-PlbNyjG-vsiAHkufTcZg==": { runs: 500 },
          "a9d9-BhcVKA6SgTR0z22GQ==": { plan: "pass", days: 30 }
        },
        licenseApi: "https://api.gumroad.com/v2/licenses/verify",
        maxUses: 3,
        planDays: 30
      },
      payhip: {
        label: "Payhip",
        merchantOfRecord: "Payhip Ltd.",
        checkout: { half: "", full: "", pass30: "", passYear: "" },
        /* Payhip 결제도 활성키 원장으로 지급한다(구매 후 tools/issue_key.py) */
        unlockLedger: "data/licenses.json",
        planDays: 30
      },
      paddle: {
        label: "Paddle",
        merchantOfRecord: "Paddle.com Market Ltd.",
        checkout: { half: "", full: "", pass30: "", passYear: "" },
        unlockLedger: "data/licenses.json",
        planDays: 30
      },
      direct_kr: {
        label: "크티 · 간편결제",
        merchantOfRecord: "크티(ctee.kr)",
        onlyFor: ["ko"],                 // 한국어 접속자에게만 노출
        checkout: { half: "", full: "", pass30: "", passYear: "" },
        /* 크티는 결제 후 주문번호가 오므로, 활성키를 발급해 메일로 전달한다 */
        unlockLedger: "data/licenses.json",
        planDays: 30
      }
    },
    ledgerUrl: "data/licenses.json",
    refundWindowDays: 7
  },

  /* ── 가격표 ──────────────────────────────────────────────
   * 실제 결제 통화는 USD. 표시 금액은 언어에 맞춘 근사치이며 결제 화면 금액이 기준이다.
   * 월 구독은 1회성 팩보다 크레딧당 단가가 확실히 싸다(최대 75%).
   */
  catalog: {
    /* 피클식 — 부족하면 충전하고, 정기적으로 쓰면 이용권. 기능은 넷 다 100% 동일하다. */
    packs: [
      { id: "half", labelKey: "packHalf", noteKey: "packHalfNote", runs: 5, usd: 1.99,
        price: { USD: "$1.99", KRW: "₩2,500", JPY: "¥300", CNY: "¥15", EUR: "€1.99" } },
      { id: "full", labelKey: "packFull", noteKey: "packFullNote", runs: 10, usd: 3.49,
        price: { USD: "$3.49", KRW: "₩4,500", JPY: "¥530", CNY: "¥26", EUR: "€3.49" } }
    ],
    plans: [
      { id: "pass30", labelKey: "planMonthTitle", unlimited: true, usd: 28.99, popular: true,
        plan: "pass", term: "month", termDays: 30,
        price: { USD: "$28.99", KRW: "₩39,900", JPY: "¥4,400", CNY: "¥210", EUR: "€28.99" } }
    ],
    /* 1년 이용권 — 한 달 이용권 12번보다 약 20% 저렴. 크레딧은 12개월치를 한 번에 지급한다. */
    planYears: [
      { id: "passYear", labelKey: "planYearTitle", unlimited: true, usd: 289.90, popular: true,
        plan: "pass", term: "year", termDays: 365, savePct: 20,
        price: { USD: "$289.90", KRW: "₩399,000", JPY: "¥44,000", CNY: "¥2,100", EUR: "€289.90" } }
    ]
  },

  /* ── 첫 가입 1회 반값(50%) 이벤트 ─────────────────────────
   * Gumroad 상품 5종에 Offer Code WELCOME50 을 걸어 두었다(새 고객 1인 1회,
   * 구독은 첫 결제에만). 실제 결제창에서 2026-12-15 확인한 금액:
   *   $9.99→$4.99 · $24.99→$12.49 · $69.99→$34.99 · $19.99→$9.99(첫 달) · $49.99→$24.99(첫 달)
   * 앱은 아직 유료 활성키를 한 번도 쓰지 않은 첫 가입·무료 체험자에게만 반값을 보여준다(1회성).
   * price 의 현지 금액은 표시용 근사치이고, 실제 청구 금액은 결제 화면이 기준이다.
   */
  firstDeal: {
    /* 기본은 꺼짐 — 팬이 생기면 ?adm=1 관리자 스위치(or donjul-api /api/captain/deal)로 언제든 켠다.
       켜면 반값 배지·WELCOME50 링크가 즉시 살아난다. 코드/링크는 그대로 둔다. */
    enabled: false,
    percent: 50,
    code: "WELCOME50",
    /* 적용 대상 — 2026-12-15 최종: 충전 팩 2종만. 30일·1년 이용권은 제외(항상 정가). */
    applyTo: ["half", "full"],
    /* 공급자별 할인 링크 규칙 — gumroad 는 상품 주소 뒤에 /코드 를 붙인다 */
    urlStyle: { gumroad: "path" },
    price: {
      half:     { USD: "$0.99",  KRW: "₩1,250",  JPY: "¥150",  CNY: "¥8",  EUR: "€0.99"  },
      full:     { USD: "$1.74",  KRW: "₩2,250",  JPY: "¥265",  CNY: "¥13", EUR: "€1.74"  },
      /* 이용권은 이벤트 제외 — 가격표에 반값이 뜨지 않는다. */
      pass30: null,
      passYear: null
    }
  },

  /* ── 지인 VIP (friends.html) ─────────────────────────────
   * 결제·체험 제한 없이 무제한. 초대 코드를 한 번 넣으면 그 기기에 VIP 패스가 남는다.
   * ?adm=1 관리자 모드는 이 코드를 화면에서 확인·변경할 수 있다(기기 저장값이 우선).
   */
  /* 추천코드는 해시로만 둔다 — 소스(view-source)에 평문이 남지 않는다.
     기본 코드는 관리자 모드(?adm=1)에서 새 코드로 바꿀 수 있고, 그 해시도 이 기기에만 저장된다. */
  vip: {
    auto: true,          /* 이 앱은 처음부터 VIP — 가입·충전·5일 제한 없이 무제한 */
    hash: "eda11df67045db050abbf81f4cfa0962bec374fb1b744fc7b4bcd74a4e431592",
    passKey: "dwn.vip.v1",
    hashKey: "dwn.vip.hash.v1"
  },

  /* ── 창 2 · 무인자동화 커맨드센터 ────────────────────────
   * base 는 현황판이 읽는 공개 실적 JSON 의 위치. "" = 이 사이트(새벽 자신의 data/),
   * 나이트(captain-ai)는 nighthawk-command 의 data/ 를 절대주소로 읽는다(공개·읽기 전용).
   * actions 는 2차 복구에서 여는 공장 재가동 화면이다. 앱은 공장을 직접 켜지 않는다.
   */
  cmd: {
    base: "",
    refreshMs: 60000,
    staleMin: 120,
    queueMax: 40,
    actions: "https://github.com/wewinjps/nighthawk-command/actions/workflows/autopilot.yml"
  },

  storage: {
    lang: "dwn.lang",
    cmdQueue: "dwn.cmd.queue.v1",
    cmdCache: "dwn.cmd.cache.v1",
    cmdWatch: "dwn.cmd.watch.v1",
    user: "dwn.user.v1",
    jobs: "dwn.jobs.v1",
    auto: "dwn.auto.v1",
    firstDeal: "dwn.firstdeal.v1",
    credits: "dwn.credits.v1",
    history: "dwn.history.v1",
    unlocked: "dwn.unlocked.v1",
    plan: "dwn.plan.v1",
    mode: "dwn.mode",
    installDismissed: "dwn.install.dismissed"
  }
};
