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
    { id: "op-batch", owner: "공동", kind: "무인 배치", title: "⚡ 일일 자동화 통합 배치 (트랙 A·B·C+D)", repeat: "매일 04:05", when: "", status: "가동", tone: "ok",
      detail: "피클이 매일 04:05에 하루치 수익화 작업을 한 번에 묶어 돌립니다. 트랙 A=상품·전자책 발행, B=공모전·지원사업 접수, C+D=콘텐츠·발굴·정산 점검. 결과는 그날 보고에 누적됩니다.",
      checklist: ["전날 밀린 접수·발행 0건 확인", "새 공고 마감 3일 내 3건 점검", "정산·승인 상태 변화 확인"], url: "" },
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
    { id: "op-bookk3", owner: "피클", kind: "채널", title: "부크크 3호 판매중 · 명저 1호 심사중", repeat: "", when: "", status: "판매·심사", tone: "ok",
      detail: "부크크 3호는 판매 중이고, 번역 명저 1호는 심사 중입니다. 심사 통과 시 판매 페이지가 열립니다.",
      checklist: ["심사 결과 메일 확인", "판매 페이지 링크 점검", "정산 계좌·세금 정보 확인"], url: "https://bookk.co.kr/bookStore/6b0f51847c32e1dbc536acc3" },
    { id: "op-dolpagu", owner: "피클", kind: "채널", title: "돌파구 5종 승인", repeat: "", when: "", status: "승인", tone: "ok",
      detail: "돌파구(외주 플랫폼)에서 5종이 승인되어 응대·견적이 가능한 상태입니다.",
      checklist: ["첫 견적 1건 보내기", "응대 문구 템플릿 저장", "정산 주기 확인"], url: "https://dolpagu.com" },
    { id: "op-kmong", owner: "피클", kind: "채널", title: "크몽 #903925 심사중", repeat: "", when: "", status: "심사 대기", tone: "wait",
      detail: "크몽 상품 #903925가 심사 중입니다. 승인되면 바로 판매가 시작됩니다.",
      checklist: ["심사 결과 알림 확인", "승인 시 첫 홍보 문구 준비"], url: "https://kmong.com" },
    { id: "op-groble", owner: "피클", kind: "채널", title: "그로블 4종 판매자 인증 대기", repeat: "", when: "", status: "인증 대기", tone: "wait",
      detail: "그로블에 상품 4종이 올라가 있고 판매자 인증 단계에서 대기 중입니다(주민번호 1회용 인증 필요).",
      checklist: ["판매자 인증 완료", "상품 설명·가격 재확인", "정산 계좌 등록"], url: "https://www.groble.im/products/kWwmFx" },
    { id: "op-gplay", owner: "피클", kind: "채널", title: "Google Play 북스 세금승인 완료", repeat: "", when: "", status: "승인", tone: "ok",
      detail: "세금 정보 승인이 끝나 정산이 가능한 상태입니다. 전자책 9권 + 번역 명저 2종이 제출되어 있습니다.",
      checklist: ["판매 리포트 확인", "다음 권 업로드 준비"], url: "" },
    { id: "op-notion", owner: "피클", kind: "채널", title: "Notion 마켓플레이스 게시 완료", repeat: "", when: "", status: "게시", tone: "ok",
      detail: "Notion 템플릿이 마켓플레이스에 게시되었습니다.", checklist: ["조회수·복제 수 확인", "다음 템플릿 기획"], url: "" },
    { id: "op-realty", owner: "피클", kind: "부동산", title: "부동산 매각 — 사천·마산·하동", repeat: "", when: "", status: "문의 진행", tone: "wait",
      detail: "사천 구랑리 2필지·마산 삼호로 241·하동 선창길 17 매각 진행. 부산상가부동산·땅앤야랜드에 문의한 상태이고, 무단경작 민원은 별도 확인이 필요합니다.",
      checklist: ["중개사 회신 확인", "농지은행 매도 조건 확인", "무단경작 민원 진행 상황"], url: "" },
    { id: "op-funding", owner: "피클", kind: "지원금", title: "창업지원금·정부지원 일정", repeat: "", when: "", status: "준비", tone: "wait",
      detail: "초기창업패키지·사회적기업·대구 상주기업 등 지원사업은 법인 설립 후 순서로 진행합니다. 마감이 급한 것만 먼저 접수합니다.",
      checklist: ["법인 설립 후 신청 가능 여부 확인", "사업계획서 최신본 유지", "마감 30일 내 공고 3건 추적"], url: "" },
    { id: "op-actions", owner: "캡틴 AI", kind: "무인", title: "📡 모니터링 — 앱·채널 15곳 헬스체크 (2시간 순환)", repeat: "2시간마다", when: "", status: "가동", tone: "ok",
      detail: "autopilot_sync.py가 자체 앱 9개·수익 채널 6곳의 응답·지연·환율·블로그 글 수를 점검해 data/live-status.json에 남깁니다. 생산 라인과 분리해 '모니터링' 화면에서만 봅니다. Render 무료 티어는 슬립을 재시도로 가려냅니다.",
      checklist: ["마지막 실행 성공 확인", "응답 없는 사이트 확인", "Render 콜드 스타트 여부 확인"], url: "https://github.com/wewinjps/nighthawk-command/actions" },
    { id: "op-discover", owner: "캡틴 AI", kind: "무인", title: "🦅 무인 생산 라인 — 회차당 24건 (콘텐츠 10·공모전 5·발굴 5·브리핑 4)", repeat: "2시간마다", when: "", status: "가동", tone: "ok",
      detail: "production_bank.py가 회차마다 콘텐츠·카피 10건, 고상금 공모전 1등 초안·배점 패키지 5건, 신규 수익·외주·제휴·마트/소상공인 영업 각도 5건을 새로 만들어 data/auto-content.json에 남깁니다. 0원·자체 창작·금칙어 0건, 확인 안 된 수치는 '공고 원문 확인'으로 표시합니다.",
      checklist: ["이번 회차 24건 확인", "첫 단계 1개 실제로 실행", "공모전 마감 임박 1건 점검"], url: "https://wewinjps.github.io/nighthawk-command/#view-dash" }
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
