/* 📅 통합 일정·업무 모니터 — 피클(사람·메인 AI) 쪽 수익화 업무와
   캡틴 AI/나이트호크(무인) 업무를 한 목록에서 본다.
   · 카드를 누르면 기존 통합 드로어가 열려 담당·주기·마감·상세·체크리스트·명령·보고함을 보여 준다.
   · 내가 추가한 일정은 이 기기(localStorage)에 저장되고, 완료 체크·메모도 같이 남는다. */
(function () {
  "use strict";
  var CUSTOM_KEY = "nh.ops.custom";
  var DONE_KEY = "nh.ops.done";

  var $ = function (s) { return document.querySelector(s); };
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function toast(msg) {
    var t = document.getElementById("toast");
    if (!t) { console.log(msg); return; }
    t.textContent = msg; t.classList.add("on");
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.classList.remove("on"); }, 2400);
  }
  function read(k, d) { try { var v = JSON.parse(localStorage.getItem(k) || "null"); return v == null ? d : v; } catch (e) { return d; } }
  function write(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }

  /* ── 기준 일정·업무 (2026-12-10 확인 내용) ─────────────────── */
  var OPS = [
    { id: "op-batch", owner: "피클", kind: "감독 배치", title: "⚡ 아침 예외·복구 감독 배치 (04:05 · 최소 크레딧)", repeat: "매일 04:05", when: "", status: "가동", tone: "ok",
      detail: "하루 24시간 생산·점검은 나이트호크/캡틴 AI가 무인으로 돌립니다(2시간 회차). 피클은 04:05에 한 번만 붙어 막힌 곳(로그인·캡차·인증)을 복구하고 예외만 처리합니다 — 크레딧 최소 사용.",
      checklist: ["전날 막힌 접수·발행 0건 확인", "복구가 필요한 인증 1~3건만 처리", "나이트 생산 회차 정상 여부만 확인"], url: "" },
    { id: "op-corp", owner: "피클", kind: "설립", title: "🏛️ ㈜선행 1인 법인 설립 추진", when: "2026-12-14T09:30:00+09:00", repeat: "", status: "예정", tone: "wait",
      detail: "법인 설립 절차 진행 — 정관·발기인·자본금·사업자등록·법인 계좌 순서. 지원사업은 법인 설립 후로 미루고, 마감이 급한 공모전만 먼저 처리합니다.",
      checklist: ["법인명·목적·자본금 확정", "전자정부 법인설립 신청", "사업자등록·법인 계좌", "4대보험·세무 대리 지정"], url: "" },
    { id: "op-kwater", owner: "공동", kind: "발표", title: "K-water AI 경진대회 발표", when: "2026-12-13T10:00:00+09:00", repeat: "", status: "D-3", tone: "wait",
      detail: "제출 완료. 발표·수상 결과 발표일. 결과는 공고 원문과 메일로 확인합니다.", checklist: ["발표 안내 메일 확인", "제출본 백업", "결과 확인 후 보고"], url: "https://wewinjps.github.io/nighthawk-command/" },
    { id: "op-maekyung", owner: "공동", kind: "발표", title: "매경 공모전 발표", when: "2026-12-20T10:00:00+09:00", repeat: "", status: "예정", tone: "wait",
      detail: "매일경제 주최 공모전 결과 발표 예정.", checklist: ["공고 원문 일정 재확인", "제출본 보관", "결과 시 후속 대응"], url: "" },
    { id: "op-codegeist", owner: "공동", kind: "발표", title: "Codegeist 결과 발표", when: "2026-12-23T10:00:00+09:00", repeat: "", status: "예정", tone: "wait",
      detail: "Atlassian Codegeist 제출 결과. 해외 공모전이라 시간대 차이를 확인합니다.", checklist: ["발표 시간대(UTC) 확인", "제출 링크 살아 있는지 확인"], url: "" },
    { id: "op-nexmuse", owner: "공동", kind: "발표", title: "NEXMUSE 결과 발표", when: "2026-12-28T10:00:00+09:00", repeat: "", status: "예정", tone: "wait",
      detail: "NEXMUSE 공모전 결과 발표 예정.", checklist: ["결과 메일 확인", "수상 시 저작권·사업권 귀속 확인"], url: "" },
    { id: "op-chroma", owner: "공동", kind: "발표", title: "Chroma 뮤직비디오 공모 결과", when: "2027-01-08T10:00:00+09:00", repeat: "", status: "예정", tone: "wait",
      detail: "Chroma MV 2편 제출 완료. 발표는 1월 8일 예정.", checklist: ["제출본·원본 보관", "발표 후 채널 게시 여부 결정"], url: "" },
    { id: "op-bwbsm", owner: "공동", kind: "발표", title: "ㅂㅇㅅㅁ 공모 결과", when: "2027-01-22T10:00:00+09:00", repeat: "", status: "예정", tone: "wait",
      detail: "1월 22일 결과 예정.", checklist: ["공고 원문 일정 확인"], url: "" },
    { id: "op-store", owner: "캡틴 AI", kind: "스토어 입구", title: "🛒 스토어 입구·상세페이지 전환 카피 개선 (검로드·크티·마플샵·그로블·돌파구·영문블로그)", repeat: "2시간마다", when: "", status: "가동", tone: "ok",
      detail: "자체 앱을 뺀 외부 스토어의 입구(프로필·배너·상품명·첫 이미지·상세 첫 3줄·FAQ·번들 링크)를 회차마다 진단하고 붙여넣을 문구까지 만듭니다. 생산 라인 '스토어 입구' 18건/회차 + 오토파일럿 「스토어 입구·전환율 업그레이드」 4단계.",
      checklist: ["입구 5문항 O/X 진단", "대표 상품 상세 첫 3줄 교체안", "번들·상위 상품 링크 1개 이상", "적용 후 7일 방문→클릭→결제 숫자"], url: "https://wewinjps.github.io/nighthawk-command/#view-content" },
    { id: "op-channels", owner: "캡틴 AI", kind: "채널", title: "🛒 채널 6곳 상태·수익 모니터링 (부크크·돌파구·크몽·그로블·Google Play·Notion)", repeat: "2시간마다", when: "", status: "가동", tone: "ok",
      detail: "부크크 1·2·3호 판매중·11호 심사 · 돌파구 5종 승인 · 크몽 #903925 심사중 · 그로블 4종 판매예정 · Google Play 북스 정산 계좌(••••524) 연결·세금 인증 완료(시험입금 153원 확인) · Notion 게시. 상태 변화와 판매 수를 기록하고 사람이 필요한 지점만 피클에게 넘깁니다.",
      checklist: ["판매·심사 상태 변화 기록", "정산 금액 변동 확인", "사람이 필요한 인증만 피클 인계"], url: "https://github.com/wewinjps/nighthawk-command/actions" },
    { id: "op-groble-pay", owner: "피클", kind: "인증", title: "그로블 판매자 인증 — 통장 사본·주민번호 1회용 (1단계 남음)", repeat: "", when: "", status: "인증 대기", tone: "wait",
      detail: "상품 4종은 판매예정으로 등록 완료. 남은 것은 정산 계좌(349-0206-1524)·주민번호 1회용 인증·통장 사본 업로드입니다. 계정·실명이 걸려 나이트가 넘을 수 없는 단계라 피클이 처리합니다.",
      checklist: ["정산 계좌 등록", "주민번호 1회용 인증", "통장 사본 업로드 후 4종 판매 개시 확인"], url: "https://www.groble.im/products/kWwmFx" },
    { id: "op-submit", owner: "피클", kind: "실출품", title: "🏁 공모전 실출품·외부 인증 대행 (마감 임박만)", repeat: "", when: "", status: "진행", tone: "wait",
      detail: "나이트가 만든 출품 초안을 실제 사이트에 로그인·캡차·SMS 인증을 거쳐 제출하는 단계만 피클이 맡습니다. 마감 3일 내 급한 건만 처리하고 나머지는 다음 회차로 넘깁니다.",
      checklist: ["마감 3일 내 공모전만 처리", "접수번호·확인 메일 보관", "제출본 원본 백업"], url: "https://wewinjps.github.io/nighthawk-command/" },
    { id: "op-thenus", owner: "캡틴 AI", kind: "기획", title: "🌳 「그때우리」 리뉴얼 연구 — 추억·소중함 커뮤니티 + 기부 형태", repeat: "2시간마다", when: "", status: "연구", tone: "wait",
      detail: "기존 「그때우리」 내용은 따로 모셔두고, 추억과 소중함을 나누는 현재형 커뮤니티 공간으로 재설계 — 채울 요소(사진·이야기·기억 지도·동창 라운지)와 앱안에서의 기부 형태(10원·시간 기부·기억 나무)를 회차마다 다른 각도로 연구합니다.",
      checklist: ["콘셉트 대비 3안 유지", "채울 요소 표 갱신", "기부 형태 1개 구체화"], url: "https://wewinjps.github.io/thenus/" },

    { id: "op-realty", owner: "피클", kind: "부동산", title: "부동산 매각 — 사천·마산·하동", repeat: "", when: "", status: "문의 진행", tone: "wait",
      detail: "사천 구랑리 2필지·마산 삼호로 241·하동 선창길 17 매각 진행. 부산상가부동산·땅앤야랜드에 문의한 상태이고, 무단경작 민원은 별도 확인이 필요합니다.",
      checklist: ["중개사 회신 확인", "농지은행 매도 조건 확인", "무단경작 민원 진행 상황"], url: "" },
    { id: "op-funding", owner: "피클", kind: "지원금", title: "창업지원금·정부지원 일정", repeat: "", when: "", status: "준비", tone: "wait",
      detail: "초기창업패키지·사회적기업·대구 상주기업 등 지원사업은 법인 설립 후 순서로 진행합니다. 마감이 급한 것만 먼저 접수합니다.",
      checklist: ["법인 설립 후 신청 가능 여부 확인", "사업계획서 최신본 유지", "마감 30일 내 공고 3건 추적"], url: "" },
    { id: "op-actions", owner: "캡틴 AI", kind: "무인", title: "📡 모니터링 — 앱·채널 15곳 헬스체크 (2시간 순환)", repeat: "2시간마다", when: "", status: "가동", tone: "ok",
      detail: "autopilot_sync.py가 자체 앱 9개·수익 채널 6곳의 응답·지연·환율·블로그 글 수를 점검해 data/live-status.json에 남깁니다. 생산 라인과 분리해 '모니터링' 화면에서만 봅니다. Render 무료 티어는 슬립을 재시도로 가려냅니다.",
      checklist: ["마지막 실행 성공 확인", "응답 없는 사이트 확인", "Render 콜드 스타트 여부 확인"], url: "https://github.com/wewinjps/nighthawk-command/actions" },
    { id: "op-discover", owner: "캡틴 AI", kind: "무인", title: "🦅 무인 생산 라인 — 회차 핵심 묶음 33건 (콘텐츠 6·스토어 3·공모전 4·발굴 5·유튜브 3·쿠팡 2트랙 8·해외 제휴 2·브리핑 2) + 마트 POP 틀 3종", repeat: "2시간마다", when: "", status: "가동", tone: "ok",
      detail: "production_bank.py가 회차마다 콘텐츠·카피 45건, 스토어 입구·전환 업그레이드 18건, 고상금 공모전 1등 패키지 36건(배점표·초안·0원예산·권리100% 검증 — 36건 전부에 권리 고지·권리 이전형 게이트 부착), 외주·마트·국시집·지역 B2B 영업 18건, 유튜브 3채널 자동 제작 24건(해피트리Music·Elysian Healing Music 롱폼·곡·숏츠 + 마음백과 롱폼·숏츠), 쿠팡파트너스 2트랙 팩 18건(①국내 직구 — 로켓직구 20초 릴스·5채널 복붙·리틀리 링크 동선 / ②해외 K-상품 — X·스레드·페북·영문 블로그 영문 포스트·올리브영 글로벌/Jolse/StyleKorean 제휴·배송·통관 점검, 한·영 대가성 고지 자동 삽입), 계산 브리핑 12건 = 171건을 새로 만들어 data/auto-content.json에 남깁니다. 2시간마다 12회면 하루 2,052건. 한 회차 안에서 산출물을 3겹(초안·진단 → 실행 팩 → 점검·확장)으로 나눠, 카드를 복사해 숫자만 늘리지 않고 같은 재료로도 다른 작업 카드를 만듭니다. 유료 API·유료 크론 0원 그대로이고 생성 루프만 3배로 넓혔습니다(Actions 실행 1분 이내). Haebom Studio 는 공모전 전용이라 생산에서 뺐습니다. 번역 명저·굿즈·이모티콘·어도비 스톡·숏폼·웹툴·노션/엑셀·AI 프롬프트·블로그/핀 유입·쿠팡 제휴까지 매 회차 골고루 나옵니다. 0원·자체 창작·금칙어 0건. 여기에 더해 마트 POP 신규 틀을 회차마다 3종 새로 만들어 사양표와 함께 data/pop-templates-queue.json 에 쌓습니다(최근 400종 유지). 171건 숫자에는 포함하지 않습니다.",
      checklist: ["이번 회차 핵심 묶음 33건·품질 통과율 확인", "업로드 대기 카드의 올릴 곳·순서 확인", "쿠팡 2트랙 8건 확인(대가성 고지·채널별 하루 상한 포함)", "피클 친구추천 실제 링크·7일 주기 점검 확인 · 해외 제휴(아마존·K뷰티) 신청 상태 확인", "POP 틀 3종 확인(텍스트·사진·계절테마)", "스토어 입구 3건 중 1건 실제 적용", "공모전 4건 권리 고지·이전형 게이트 확인", "오늘 완료·업로드 내역을 업무 보고에 기록"], url: "https://wewinjps.github.io/nighthawk-command/#view-dash" }
  ];

  var S = { items: [], done: {}, filter: "전체" };

  function all() {
    var custom = read(CUSTOM_KEY, []);
    var base = OPS.concat(Array.isArray(custom) ? custom : []);
    return base;
  }
  function whenMs(it) {
    if (!it.when) return null;
    var t = new Date(it.when).getTime();
    return isNaN(t) ? null : t;
  }
  function ddayText(it) {
    var ms = whenMs(it);
    if (ms == null) return it.repeat || "";
    var d = Math.ceil((ms - Date.now()) / 86400000);
    if (d === 0) return "오늘";
    if (d > 0) return "D-" + d;
    return "지남 " + Math.abs(d) + "일";
  }

  function render() {
    var box = $("#opsList");
    if (!box) return;
    S.done = read(DONE_KEY, {}) || {};
    var list = all().filter(function (it) { return S.filter === "전체" || it.owner === S.filter; });
    list.sort(function (a, b) {
      var am = whenMs(a), bm = whenMs(b);
      if (am != null && bm != null) return am - bm;
      if (am != null) return -1;
      if (bm != null) return 1;
      return 0;
    });
    var left = list.filter(function (it) { return !S.done[it.id]; }).length;
    var sum = $("#opsSummary");
    if (sum) sum.textContent = list.length + "건 · 남은 " + left + "건";
    var tabN = $("#tabOps");
    if (tabN) tabN.textContent = String(left);
    box.innerHTML = list.map(function (it) {
      var done = !!S.done[it.id];
      var dd = ddayText(it);
      var urgent = (function () { var ms = whenMs(it); return ms != null && ms - Date.now() < 3 * 86400000; })();
      return '<article class="ops-row' + (done ? " is-done" : "") + '" data-ops="' + esc(it.id) + '" tabindex="0" role="button">' +
        '<div class="ops-left"><span class="ops-dd' + (urgent ? " hot" : "") + '">' + esc(dd) + "</span>" +
        '<span class="ops-owner ' + (it.owner === "피클" ? "own-pickle" : it.owner === "캡틴 AI" ? "own-cap" : "own-both") + '">' + esc(it.owner) + "</span></div>" +
        '<div class="ops-mid"><b>' + esc(it.title) + "</b><small>" + esc(it.kind) + (it.repeat ? " · " + esc(it.repeat) : "") +
        (it.status ? " · " + esc(it.status) : "") + "</small></div>" +
        '<button type="button" class="ops-done" data-done="' + esc(it.id) + '" aria-label="완료">' + (done ? "✓" : "○") + "</button>" +
        "</article>";
    }).join("") || '<p class="hint">해당 담당의 일정이 없습니다.</p>';

    box.querySelectorAll("[data-ops]").forEach(function (row) {
      row.addEventListener("click", function (ev) {
        if (ev.target.closest("[data-done]")) return;
        openIt(row.getAttribute("data-ops"));
      });
      row.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); openIt(row.getAttribute("data-ops")); }
      });
    });
    box.querySelectorAll("[data-done]").forEach(function (b) {
      b.addEventListener("click", function (ev) {
        ev.stopPropagation();
        var id = b.getAttribute("data-done");
        var d = read(DONE_KEY, {}) || {};
        if (d[id]) delete d[id]; else d[id] = new Date().toISOString();
        write(DONE_KEY, d);
        render();
      });
    });
  }

  function openIt(id) {
    var it = all().filter(function (x) { return x.id === id; })[0];
    if (!it) return;
    var items = window.NH_ITEM;
    if (!items) { toast("상세 화면을 불러오지 못했습니다"); return; }
    var when = it.when ? new Date(it.when) : null;
    var whenText = when ? (function () {
      var p = function (n) { return (n < 10 ? "0" : "") + n; };
      return when.getFullYear() + "-" + p(when.getMonth() + 1) + "-" + p(when.getDate()) + " " + p(when.getHours()) + ":" + p(when.getMinutes());
    })() : (it.repeat || "상시");
    items.open(items.mk({
      id: "ops:" + it.id,
      kind: "일정·업무",
      title: it.title,
      sub: it.kind,
      status: it.status || "",
      tone: it.tone || "",
      url: it.url || "",
      note: it.detail || "",
      meta: [["담당", it.owner], ["일정", whenText], ["주기", it.repeat || "-"], ["구분", it.kind]],
      facts: it.detail || "",
      checklist: it.checklist || []
    }));
  }

  function addCustom() {
    var title = ($("#opsTitle") || {}).value || "";
    var when = ($("#opsWhen") || {}).value || "";
    var owner = ($("#opsOwner") || {}).value || "피클";
    var memo = ($("#opsMemo") || {}).value || "";
    title = title.trim();
    if (!title) { toast("할 일 이름을 적어 주세요"); return; }
    var custom = read(CUSTOM_KEY, []);
    if (!Array.isArray(custom)) custom = [];
    custom.push({
      id: "cus-" + Date.now().toString(36),
      owner: owner, kind: "내 일정", title: title,
      when: when ? (when.length === 16 ? when + ":00+09:00" : when) : "",
      repeat: "", status: "추가", tone: "", detail: memo.trim() || "내가 추가한 일정입니다.",
      checklist: ["무엇을 끝내면 완료인지 한 줄로 적기", "필요한 링크·서류 준비"], url: ""
    });
    write(CUSTOM_KEY, custom);
    if ($("#opsTitle")) $("#opsTitle").value = "";
    if ($("#opsWhen")) $("#opsWhen").value = "";
    if ($("#opsMemo")) $("#opsMemo").value = "";
    render();
    toast("일정을 추가했습니다 — 카드를 누르면 상세가 열립니다");
  }

  function init() {
    var box = $("#opsList");
    if (!box) return;
    render();
    document.querySelectorAll("[data-ops-filter]").forEach(function (b) {
      b.addEventListener("click", function () {
        S.filter = b.getAttribute("data-ops-filter");
        document.querySelectorAll("[data-ops-filter]").forEach(function (x) { x.classList.toggle("is-on", x === b); });
        render();
      });
    });
    var add = $("#opsAdd");
    if (add) add.addEventListener("click", addCustom);
    /* Actions 마지막 실행 시각 — 있으면 요약 줄에 붙인다 */
    fetch("data/live-status.json?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        var el = $("#opsLive");
        if (!el || !j) return;
        var when = String(j.generated_at || j.generated_utc || "").slice(0, 16).replace("T", " ");
        var up = (j.summary && j.summary.up) || 0, tot = (j.summary && j.summary.total) || 0;
        el.textContent = "무인 점검 마지막 실행 " + when + " · " + up + "/" + tot + " 정상";
      })
      .catch(function () {});
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  window.NH_OPS = { render: render, open: openIt, add: addCustom, items: OPS, state: S };
})();
