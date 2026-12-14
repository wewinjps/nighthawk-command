/* 새벽엔진 AI 커맨드 센터 — 화면 로직 (의존성 0) */
(function () {
  "use strict";
  // 점검용: 화면에서 난 오류를 세어 두면 ?debug=1 이나 외부 점검 페이지에서 바로 확인할 수 있다.
  window.__NH_ERRORS = [];
  window.addEventListener("error", function (e) {
    window.__NH_ERRORS.push(String((e && e.message) || (e && e.error) || "error"));
  });
  window.addEventListener("unhandledrejection", function (e) {
    window.__NH_ERRORS.push("promise: " + String((e && e.reason) || "rejection"));
  });
  var D = window.NH || {};
  var KST = "Asia/Seoul";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var TASK_KEY = "nh.tasks.v1";
  var MEMO_KEY = "nh.memo.v1";

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function safeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function safeSet(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } }

  /* ── 시계 (기기 시간대와 무관하게 한국 시간) ── */
  var timeFmt = new Intl.DateTimeFormat("ko-KR", { timeZone: KST, hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
  var dateFmt = new Intl.DateTimeFormat("ko-KR", { timeZone: KST, month: "long", day: "numeric", weekday: "short" });
  function tickClock() {
    var now = new Date();
    var t = timeFmt.format(now).replace(/^24/, "00");
    var el = $("#clockTime");
    if (el) el.textContent = t;
    var de = $("#clockDate");
    if (de) de.textContent = dateFmt.format(now) + " · KST";
  }

  /* ── D-day ── */
  function msUntil(iso) { return new Date(iso).getTime() - Date.now(); }
  function ddayLabel(ms) {
    var d = ms / 86400000;
    if (d >= 0) return "D-" + Math.ceil(d);
    return "D+" + Math.floor(-d);
  }
  function fmtDate(iso) {
    var f = new Intl.DateTimeFormat("ko-KR", { timeZone: KST, month: "2-digit", day: "2-digit", weekday: "short" });
    var t = new Intl.DateTimeFormat("ko-KR", { timeZone: KST, hour12: false, hour: "2-digit", minute: "2-digit" });
    return f.format(new Date(iso)) + " " + t.format(new Date(iso));
  }

  /* ── 앱 카드 ── */
  function mono(name) {
    var n = name.replace(/[^A-Za-z가-힣]/g, "");
    return n.slice(0, 2).toUpperCase();
  }
  function appCard(a) {
    var host = "";
    try { host = new URL(a.url).hostname.replace(/^www\./, ""); } catch (e) { host = ""; }
    var el = document.createElement("div");
    el.className = "app-card hue-" + a.hue + " is-openable";
    el.setAttribute("role", "button");
    el.setAttribute("tabindex", "0");
    el.setAttribute("aria-label", a.name + " — 상세·명령 열기");
    var tier = function (href, label, cls) {
      if (href) return '<a class="app-tier ' + cls + '" href="' + esc(href) + '" target="_blank" rel="noopener">' + label + "</a>";
      return '<span class="app-tier is-off" title="아직 없음">' + label + "</span>";
    };
    el.innerHTML =
      '<div class="app-mono">' + esc(mono(a.name)) + "</div>" +
      '<div><div class="app-name">' + esc(a.name) +
        '<span class="app-status tone-' + (a.status === "가동" ? "ok" : "wait") + '">' + esc(a.status || "") + "</span></div>" +
      '<div class="app-sub">' + esc(a.sub) + "</div></div>" +
      '<div class="app-tiers">' +
        tier(a.home || a.url, "🌐 홈피", "t-home") +
        tier(a.pwa, "📱 앱", "t-app") +
        tier(a.adminUrl, a.admin ? "🔑 관리자모드" : "🔑 관리자모드 없음", "t-admin") +
      "</div>" +
      '<div class="app-foot"><span class="app-tag">' + esc(a.tag) + "</span>" +
      '<button type="button" class="app-ask" data-appask="' + esc(a.name) + '">지시</button>' +
      '<button type="button" class="app-copy" data-appcopy="' + esc(a.home || a.url) + '" title="홈피 주소 복사">📋</button>' +
      '<a class="app-go" href="' + esc(a.url) + '" target="_blank" rel="noopener">열기 ↗</a></div>';
    el.title = host + " · 눌러서 상세·명령";
    var ask = el.querySelector("[data-appask]");
    if (ask) ask.addEventListener("click", function (e) {
      e.preventDefault(); e.stopPropagation();
      if (window.NH_SPACES_INSTRUCT) window.NH_SPACES_INSTRUCT(a.name);
    });
    var cp = el.querySelector("[data-appcopy]");
    if (cp) cp.addEventListener("click", function (e) {
      e.preventDefault(); e.stopPropagation();
      if (window.NH_SPACES_COPY) window.NH_SPACES_COPY(cp.getAttribute("data-appcopy"));
    });
    $$(".app-tier", el).forEach(function (t) {
      t.addEventListener("click", function (e) { e.stopPropagation(); });
    });
    if (window.NH_ITEM) window.NH_ITEM.attach(el, window.NH_ITEM.fromApp(a));
    return el;
  }
  function renderApps() {
    /* 앱은 '내 앱' 탭에서만 그린다. 대시보드에는 앱 카드를 두지 않는다(수익 업무 공간과 분리). */
    var grid = $("#appsGrid");
    var quick = $("#quickApps");
    if (!grid) return;
    (D.apps || []).forEach(function (a) { grid.appendChild(appCard(a)); });
    $("#tabApps").textContent = String((D.apps || []).length);
    var c = $("#appsCount");
    if (c) c.textContent = "(" + (D.apps || []).length + ")";
  }

  /* ── 채널 ── */
  function renderChannels() {
    var box = $("#channelsList");
    if (!box) return;
    (D.channels || []).forEach(function (c) {
      var row = document.createElement("div");
      row.className = "ch-row";
      var nameHtml = c.url
        ? '<a href="' + esc(c.url) + '" target="_blank" rel="noopener">' + esc(c.name) + " ↗</a>"
        : '<span class="ch-no-link">' + esc(c.name) + "</span>";
      row.classList.add("is-openable");
      row.setAttribute("role", "button");
      row.setAttribute("tabindex", "0");
      row.setAttribute("aria-label", c.name + " — 상세·명령 열기");
      row.innerHTML =
        '<div class="ch-main"><div class="ch-name">' + nameHtml + "</div>" +
        '<div class="ch-note">' + esc(c.note) + "</div></div>" +
        '<span class="ch-count">' + ((c.items || []).length ? c.items.length + "종" : "") + "</span>" +
        '<span class="ch-status tone-' + esc(c.tone || "off") + '">' + esc(c.status) + "</span>";
      if (window.NH_ITEM) window.NH_ITEM.attach(row, window.NH_ITEM.fromChannel(c));
      box.appendChild(row);
    });
    $("#statChannels").textContent = String((D.channels || []).length);
    var ok = (D.channels || []).filter(function (c) { return c.tone === "ok"; }).length;
    var wait = (D.channels || []).filter(function (c) { return c.tone === "wait"; }).length;
    var sub = $("#statChannelsSub");
    if (sub) sub.textContent = "판매·가동 " + ok + " · 대기 " + wait;
    var cat = catalogStats();
    var line = $("#channelsNote");
    if (line) line.textContent = "전자책 " + cat.titles + "권 · 등록 " + cat.listings + "건 · 판매 " + cat.revenue +
      " · 적립 " + cat.points + " — 채널을 누르면 권별 가격·수익·링크가 전부 열립니다";
  }

  /* 카탈로그 전체를 드로어 한 장에 */
  function catalogItem() {
    var list = [];
    (D.channels || []).forEach(function (c) {
      (c.items || []).forEach(function (it) {
        list.push({
          title: it.title,
          sub: c.name + " · " + it.price + " · 수익 " + (it.rev || "0원") + (it.state ? " · " + it.state : ""),
          url: it.url || c.url || ""
        });
      });
    });
    return window.NH_ITEM.mk({
      id: "catalog:all",
      kind: "상품 카탈로그",
      title: "전자책·디지털 상품 전체",
      sub: "채널별 등록 상품과 가격·수익·바로 보기 링크",
      status: list.length + "건",
      tone: "ok",
      note: "가격은 채널 등록 기준입니다. 실제 정산 금액과 재고·심사 상태는 각 판매처 화면이 우선입니다.",
      list: list
    });
  }

  /* ── 공모전 ── */
  var contestFilter = "all";
  var contestSort = "date";

  /* ── 지적재산권·법적 승계권 보호 원칙 카드 (data.js 의 NH.ipPolicy 가 원본) ── */
  function renderIpPolicy() {
    var box = $("#ipPolicyBox");
    if (!box) return;
    var p = D.ipPolicy || {};
    if (!p.notice) { box.innerHTML = '<p class="hint">원칙 문구를 불러오지 못했습니다.</p>'; return; }
    var asOf = $("#ipAsOf");
    if (asOf && p.asOf) asOf.textContent = p.asOf;
    var esc2 = esc;
    box.innerHTML =
      '<div class="ip-row"><span class="ip-k">소유·상속</span><p class="ip-v">' +
        esc2(p.owner || "") + " → " + esc2(p.successor || "") +
        '<br><small>' + esc2(p.scope || "") + "</small></p></div>" +
      '<div class="ip-row"><span class="ip-k">① 권리 고지</span><div class="ip-v"><p class="ip-notice" id="ipNoticeText">' +
        esc2(p.noticeTitle || "권리 고지") + " — " + esc2(p.notice) + "</p>" +
        '<button class="btn-mini" type="button" id="ipCopy">권리 고지 복사</button></div></div>' +
      '<div class="ip-row"><span class="ip-k">② 권리 이전형</span><div class="ip-v"><p>' +
        "공고·약관에 아래 중 <b>하나라도</b> 있으면 <b>권리 이전형</b>입니다 — 대표 승인 전에는 아이디어 정리·기획서·제출·접수·서명·메일 발송을 하지 않습니다.</p><ul class=\"ip-list\">" +
        (p.gate || []).map(function (g) { return "<li>" + esc2(g) + "</li>"; }).join("") +
        "</ul><p class=\"hint\">" + esc2(p.ask || "") + "</p>" +
        "<p class=\"hint\">판정 표기: " + esc2((p.statuses || []).join(" · ")) + "</p></div></div>" +
      '<p class="hint">이 원칙은 화면뿐 아니라 믿음AI(직통 대화·항목 명령)·오토파일럿 프롬프트·2시간 무인 생산 라인(공모전 12건)에 같은 문구로 들어가 있습니다.</p>';
    var btn = $("#ipCopy");
    if (btn) {
      btn.addEventListener("click", function () {
        copyText(p.notice).then(function () { toast("권리 고지를 복사했습니다 — 출품작 맨 끝에 붙여넣으세요"); })
          .catch(function () { toast("복사가 막혔습니다. 길게 눌러 직접 복사해 주세요"); });
      });
    }
  }

  function contestSortVal(c) {
    if (contestSort === "result") { var r = new Date(c.result || "").getTime(); return isFinite(r) ? r : 9e15; }
    if (contestSort === "submit") { var s = new Date(c.submit || "").getTime(); return isFinite(s) ? s : 9e15; }
    return new Date(c.date).getTime();
  }
  function renderContests() {
    renderIpPolicy();
    var grid = $("#contestGrid");
    if (!grid) return;
    var list = (D.contests || []).slice().sort(function (a, b) { return contestSortVal(a) - contestSortVal(b); });
    grid.innerHTML = "";
    var shown = 0;
    list.forEach(function (c) {
      if (contestFilter !== "all" && c.kind !== contestFilter) return;
      var ms = msUntil(c.date);
      var d = ms / 86400000;
      var cls = "contest card";
      if (ms < 0) cls += " is-past";
      else if (d <= 3) cls += " is-urgent";
      else if (d <= 7) cls += " is-soon";
      var el = document.createElement("article");
      el.className = cls + " is-openable";
      el.setAttribute("role", "button");
      el.setAttribute("tabindex", "0");
      el.setAttribute("aria-label", c.name + " — 상세·명령 열기");
      el.innerHTML =
        '<div class="dday"><b>' + esc(ddayLabel(ms)) + "</b><small>" + esc(c.kind) + "</small></div>" +
        '<div><div class="c-top"><span class="c-kind k-' + esc(c.kind) + '">' + esc(c.kind) + "</span>" +
        '<span class="c-tag">' + esc(c.tag || "") + "</span></div>" +
        '<div class="c-name">' + esc(c.name) + "</div>" +
        '<div class="c-note">' + esc(c.note) + "</div>" +
        '<div class="c-facts">' +
          (c.prize && c.prize !== "—" && c.prize !== "확인 필요" ? '<span class="c-prize">' + esc(c.prize) + "</span>" : '') +
          (c.result && c.result !== "—" ? '<span class="c-res">발표 ' + esc(c.result) + "</span>" : '') +
        "</div>" +
        '<div class="c-date">' + esc(fmtDate(c.date)) + (c.state ? " · " + esc(c.state) : "") + "</div></div>";
      if (window.NH_ITEM) window.NH_ITEM.attach(el, window.NH_ITEM.fromContest(c));
      grid.appendChild(el);
      shown++;
    });
    $("#tabContests").textContent = String(list.length);
    if (!shown) {
      var p = document.createElement("p");
      p.className = "hint";
      p.textContent = "이 종류의 일정이 없습니다.";
      grid.appendChild(p);
    }
  }

  /* ── 히어로 + 지표 ── */
  function renderHero() {
    var list = (D.contests || []).slice().sort(function (a, b) { return new Date(a.date) - new Date(b.date); });
    var next = null;
    for (var i = 0; i < list.length; i++) { if (new Date(list[i].date).getTime() > Date.now()) { next = list[i]; break; } }
    var title = $("#heroTitle"), meta = $("#heroMeta"), kind = $("#heroKind"), dateEl = $("#heroDate");
    if (!next) {
      if (title) title.textContent = "예정된 일정 없음";
      if (meta) meta.textContent = "새 일정을 추가하면 여기에 표시됩니다.";
      return;
    }
    if (title) title.textContent = next.name;
    if (meta) meta.textContent = next.note || "";
    if (kind) kind.textContent = next.kind;
    if (dateEl) dateEl.textContent = fmtDate(next.date) + " 마감 기준";
    var t = msUntil(next.date);
    var days = Math.floor(t / 86400000);
    var hours = Math.floor((t % 86400000) / 3600000);
    var mins = Math.floor((t % 3600000) / 60000);
    var secs = Math.floor((t % 60000) / 1000);
    setText("#cdD", days); setText("#cdH", pad(hours)); setText("#cdM", pad(mins)); setText("#cdS", pad(secs));
    var bar = $("#heroBar");
    if (bar) bar.style.width = Math.max(2, Math.min(100, (1 - Math.min(t, 604800000) / 604800000) * 100)).toFixed(1) + "%";
  }
  function pad(n) { return n < 10 ? "0" + n : String(n); }
  function setText(sel, v) { var el = $(sel); if (el) el.textContent = String(v); }

  function renderStats() {
    var pr = D.prod || {};
    setText("#statProd", (pr.perDay != null ? pr.perDay : pr.perRun) != null ? (pr.perDay || pr.perRun) + "건" : "—");
    var psub = $("#statProdSub");
    if (psub && pr.content != null) {
      psub.textContent = "회차 " + pr.perRun + "건 × " + (pr.runsPerDay || 12) + "회 · 콘텐츠 " + pr.content +
        " · 스토어 " + (pr.storefront || 0) + " · 공모전 " + pr.contest + " · 발굴 " + pr.growth +
        (pr.youtube ? " · 유튜브 " + pr.youtube : "") + (pr.coupang ? " · 쿠팡 " + pr.coupang : "") + (pr.affiliate ? " · 해외 제휴 " + pr.affiliate : "");
    }
    setText("#statSubs", D.monthSubs || 0);
    var now = Date.now();
    var week = (D.contests || []).filter(function (c) {
      var t = new Date(c.date).getTime() - now;
      return t > 0 && t < 7 * 86400000;
    }).length;
    setText("#statUpcoming", week);
    var tm = $("#tabMonitor");
    if (tm && D.monitor && D.monitor.targets) tm.textContent = String(D.monitor.targets);
    var asOf = $("#asOf");
    if (asOf) asOf.textContent = "데이터 기준 — " + (D.asOf || "—");
  }

  /* ── 할 일 ── */
  function loadTasks() {
    var raw = safeGet(TASK_KEY);
    if (raw) {
      try {
        var v = JSON.parse(raw);
        if (v && Array.isArray(v.items)) return v.items;
      } catch (e) { /* 깨진 저장값은 기본값으로 */ }
    }
    return (D.tasks || []).map(function (t) { return { id: t.id, text: t.text, due: t.due, done: false }; });
  }
  function saveTasks(items) { safeSet(TASK_KEY, JSON.stringify({ items: items })); }
  var tasks = loadTasks();

  function taskRow(t, list, onChange) {
    var li = document.createElement("li");
    li.className = "task" + (t.done ? " is-done" : "");
    var cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = !!t.done;
    cb.setAttribute("aria-label", t.text);
    cb.addEventListener("change", function () {
      t.done = cb.checked;
      li.classList.toggle("is-done", cb.checked);
      saveTasks(tasks);
      syncAllTaskViews();
    });
    var label = document.createElement("label");
    label.className = "task-label";
    label.textContent = t.text;
    var right = document.createElement("span");
    right.style.display = "flex";
    right.style.alignItems = "center";
    right.style.gap = "6px";
    if (t.due) {
      var due = document.createElement("span");
      due.className = "task-due";
      due.textContent = t.due;
      right.appendChild(due);
    }
    var del = document.createElement("button");
    del.type = "button";
    del.className = "task-del";
    del.textContent = "×";
    del.title = "삭제";
    del.setAttribute("aria-label", "삭제: " + t.text);
    del.addEventListener("click", function () {
      tasks = tasks.filter(function (x) { return x.id !== t.id; });
      saveTasks(tasks);
      syncAllTaskViews();
    });
    right.appendChild(del);
    li.appendChild(cb);
    li.appendChild(label);
    li.appendChild(right);
    return li;
  }
  function fillTaskList(el) {
    if (!el) return;
    el.innerHTML = "";
    if (!tasks.length) {
      var li = document.createElement("li");
      li.className = "tasks-empty";
      li.textContent = "남은 항목이 없습니다. 명령·메모 탭에서 추가할 수 있습니다.";
      el.appendChild(li);
      return;
    }
    tasks.forEach(function (t) { el.appendChild(taskRow(t)); });
    var left = tasks.filter(function (t) { return !t.done; }).length;
    setText("#taskCount", left + " / " + tasks.length + " 남음");
  }
  function syncAllTaskViews() { fillTaskList($("#todayTasks")); fillTaskList($("#deskTasks")); }

  /* ── 퀵 커맨드 ── */
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (res, rej) {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      document.body.removeChild(ta);
      ok ? res() : rej(new Error("copy failed"));
    });
  }
  function renderCommands() {
    var box = $("#cmdList");
    if (!box) return;
    (D.commands || []).forEach(function (c) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "cmd";
      b.innerHTML = "<span>" + esc(c) + "</span>" +
        '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg>';
      b.addEventListener("click", function () {
        copyText(c).then(function () {
          toast("복사됨 — 믿음AI에 붙여넣으세요");
        }).catch(function () {
          toast("복사가 막혔습니다. 길게 눌러 직접 복사해 주세요");
        });
      });
      box.appendChild(b);
    });
  }

  /* ── 메모 ── */
  function initMemo() {
    var ta = $("#memo");
    if (!ta) return;
    ta.value = safeGet(MEMO_KEY) || "";
    var count = function () {
      var n = ta.value.length;
      setText("#memoCount", n + "자");
    };
    count();
    var timer = null;
    ta.addEventListener("input", function () {
      count();
      clearTimeout(timer);
      timer = setTimeout(function () {
        var ok = safeSet(MEMO_KEY, ta.value);
        setText("#memoState", ok ? "저장됨 · 이 기기에만" : "저장 공간 부족");
      }, 400);
    });
    $("#memoClear").addEventListener("click", function () {
      if (!ta.value) return;
      if (!window.confirm("메모를 비울까요? 되돌릴 수 없습니다.")) return;
      ta.value = "";
      safeSet(MEMO_KEY, "");
      count();
      setText("#memoState", "비웠습니다");
    });
  }

  /* ── 토스트 ── */
  var toastTimer = null;
  function toast(msg) {
    var el = $("#toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove("is-on"); }, 2200);
  }

  /* ── 탭 ── */
  /* 2026-12-12 #30948 — 9개 탭을 5개 묶음으로 통합. 한 묶음이 여러 화면을 보여준다. */
  var GROUP = {
    main: ["dash"],
    revenue: ["revenue", "contests"],
    apps: ["apps"],
    reports: ["reports", "ops"],
    settings: ["autopilot", "monitor", "desk"]
  };
  var VIEW_GROUP = {
    dash: "main", revenue: "revenue", contests: "revenue", apps: "apps",
    reports: "reports", ops: "reports", autopilot: "settings", monitor: "settings", desk: "settings"
  };
  var TAB_GUIDE = {
    main: "지금 누가 몇 %로 돌고 무엇이 실제로 나왔는지 — 결과가 1순위인 화면입니다.",
    revenue: "지금 바로 결과를 내는 일 — 수익화 트랙 · 마감 임박 공모전 · 무인 생산 33건.",
    apps: "앱 10개의 주소·관리자모드·POP 카탈로그를 복사해 바로 엽니다.",
    reports: "누가(피클·믿음·새벽) 무엇을 끝냈는지 날짜별로 보고, 앞으로 할 일을 봅니다.",
    settings: "동시 실행·속도, AI 키·PAT, 모니터링, 메모 — 평소엔 건드리지 않습니다."
  };
  function showView(name) {
    var group = GROUP[name] ? name : (VIEW_GROUP[name] || "main");
    var ids = GROUP[group].map(function (v) { return "view-" + v; });
    $$(".view").forEach(function (v) { v.classList.toggle("is-active", ids.indexOf(v.id) >= 0); });
    $$(".tab").forEach(function (t) { t.classList.toggle("is-active", t.dataset.view === group); });
    var guide = $("#tabGuide");
    if (guide) guide.textContent = TAB_GUIDE[group] || "";
    try { history.replaceState(null, "", "#view-" + group); } catch (e) {}
    if (name !== group) {
      var el = $("#view-" + name);
      if (el) { el.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
    }
    window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
  }
  function initTabs() {
    $$(".tab").forEach(function (t) {
      t.addEventListener("click", function () { showView(t.dataset.view); });
    });
    $$("[data-goto]").forEach(function (a) {
      a.addEventListener("click", function (e) { e.preventDefault(); showView(a.dataset.goto); });
    });
    /* 묶음 안 이동 칩 — 같은 탭 안의 섹션으로 스크롤 */
    $$("[data-scroll]").forEach(function (b) {
      b.addEventListener("click", function () {
        var el = document.getElementById(b.getAttribute("data-scroll"));
        if (!el) return;
        var box = el.closest(".view");
        if (box && !box.classList.contains("is-active")) {
          showView(box.id.replace("view-", ""));
        }
        setTimeout(function () { el.scrollIntoView({ behavior: "smooth", block: "start" }); }, 40);
        $$(".subnav-b").forEach(function (x) { x.classList.toggle("is-on", x === b); });
      });
    });
    var h = (location.hash || "").replace("#view-", "");
    if (h && ($("#view-" + h) || GROUP[h])) showView(h);
  }

  /* 다른 모듈(직통 대화·항목 상세)이 탭 전환과 토스트를 쓸 수 있게 내보낸다 */
  window.NH_UI = { showView: showView, toast: toast, report: buildReport, search: renderSearch, summary: renderSummary3 };

  /* ── 설치 ── */
  var deferredPrompt = null;
  var isStandalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  function initInstall() {
    var btn = $("#installBtn");
    var sheet = $("#iosSheet");
    if (!btn) return;
    if (isStandalone) { btn.hidden = true; }
    window.addEventListener("beforeinstallprompt", function (e) {
      e.preventDefault();
      deferredPrompt = e;
      btn.hidden = false;
    });
    window.addEventListener("appinstalled", function () {
      deferredPrompt = null;
      btn.hidden = true;
      toast("설치 완료 — 홈 화면에서 여세요");
    });
    btn.addEventListener("click", function () {
      if (deferredPrompt) {
        deferredPrompt.prompt();
        deferredPrompt.userChoice.then(function () { deferredPrompt = null; btn.hidden = true; });
      } else {
        sheet.hidden = false;
      }
    });
    $("#iosClose").addEventListener("click", function () { sheet.hidden = true; });
    sheet.addEventListener("click", function (e) { if (e.target === sheet) sheet.hidden = true; });
    // iOS 사파리는 beforeinstallprompt 가 없으므로 안내 버튼을 직접 노출
    var iOS = /iphone|ipad|ipod/i.test(navigator.userAgent);
    if (iOS && !isStandalone) btn.hidden = false;
  }

  /* ── 오프라인 표시 ── */
  function initNetwork() {
    var bar = $("#offlineBar");
    var dot = $("#liveDot");
    var txt = $("#liveText");
    function paint() {
      var on = navigator.onLine;
      if (bar) bar.hidden = on;
      if (dot) dot.style.background = on ? "#4fe0b0" : "#ffb020";
      if (txt) txt.textContent = on ? "SYSTEM ONLINE" : "OFFLINE MODE";
    }
    window.addEventListener("online", paint);
    window.addEventListener("offline", paint);
    paint();
  }

  /* ══ 요약 3카드 · 통합 검색 · 보고서 · 빠른 명령 ── */

  /* 카탈로그 집계 — 채널 items 에서 권수·등록건·판매처를 센다 */
  function catalogStats() {
    var chs = D.channels || [];
    var withItems = chs.filter(function (c) { return (c.items || []).length; });
    var listings = 0, maxNo = 0;
    withItems.forEach(function (c) {
      listings += c.items.length;
      c.items.forEach(function (it) {
        var m = /(\d+)\s*호/.exec(String(it.title || ""));
        if (m) maxNo = Math.max(maxNo, parseInt(m[1], 10));
      });
    });
    return { channels: withItems.length, listings: listings, titles: maxNo || 0, revenue: "0원", points: "2,500원" };
  }

  function kstToday() {
    var f = new Intl.DateTimeFormat("en-CA", { timeZone: KST, year: "numeric", month: "2-digit", day: "2-digit" });
    return f.format(new Date());
  }
  function dayDiff(iso) {
    var t = new Date(iso).getTime();
    if (!isFinite(t)) return NaN;
    return Math.ceil((t - Date.now()) / 86400000);
  }

  function renderSummary3() {
    var cat = catalogStats();
    var money = $("#sumMoney");
    if (money) money.textContent = "수익 " + cat.revenue + " · 적립 " + cat.points;
    var msub = $("#sumMoneySub");
    if (msub) msub.textContent = "전자책 " + cat.titles + "권 · 판매처 " + cat.channels + "곳 · 등록 " + cat.listings + "건";

    var open = (D.contests || []).filter(function (c) { return dayDiff(c.date) >= 0; });
    var today = open.filter(function (c) { return dayDiff(c.date) === 0; }).length;
    var week = open.filter(function (c) { return dayDiff(c.date) <= 7; }).length;
    var near = open.slice().sort(function (a, b) { return new Date(a.date) - new Date(b.date); })[0];
    var dd = $("#sumDday");
    if (dd) dd.textContent = "오늘 " + today + "건 · 이번 주 " + week + "건";
    var dsub = $("#sumDdaySub");
    if (dsub) dsub.textContent = near ? "가장 가까운: " + near.name + " (" + ddayLabel(msUntil(near.date)) + ")" : "예정된 마감 없음";
    /* 메인 핵심 지표의 4번째 칸 — 같은 계산을 그대로 쓴다(중복 카드 대신 한 곳에만) */
    var kd = $("#kDday");
    if (kd) kd.textContent = near ? ddayLabel(msUntil(near.date)) : "—";
    var kds = $("#kDdaySub");
    if (kds) kds.textContent = near ? (near.name.length > 22 ? near.name.slice(0, 22) + "…" : near.name) + " · 이번 주 " + week + "건" : "예정된 마감 없음";
  }

  /* ── 통합 검색 ── */
  function searchIndex() {
    var out = [];
    (D.apps || []).forEach(function (a) {
      out.push({ kind: "앱", text: a.name + " " + a.sub, label: a.name, sub: a.sub, item: function () { return window.NH_ITEM.fromApp(a); } });
    });
    (D.channels || []).forEach(function (c) {
      out.push({ kind: "채널", text: c.name + " " + (c.note || ""), label: c.name, sub: c.note, item: function () { return window.NH_ITEM.fromChannel(c); } });
      (c.items || []).forEach(function (it) {
        out.push({
          kind: "상품", text: it.title + " " + c.name + " " + (it.price || ""), label: it.title,
          sub: c.name + " · " + it.price + " · 수익 " + (it.rev || "0원"),
          item: function () { return window.NH_ITEM.fromChannel(c); }
        });
      });
    });
    (D.contests || []).forEach(function (c) {
      out.push({
        kind: "공모전", text: c.name + " " + (c.note || "") + " " + (c.prize || "") + " " + (c.state || ""),
        label: c.name, sub: (c.prize || "상금 확인 필요") + " · " + (c.state || c.kind),
        item: function () { return window.NH_ITEM.fromContest(c); }
      });
    });
    (D.exec || []).forEach(function (e) {
      out.push({
        kind: "대기", text: e.title + " " + (e.note || ""), label: e.title, sub: e.note,
        item: function () { return window.NH_ITEM.fromChannel({ name: e.title, note: e.note, status: "대기", tone: "wait", url: e.url }); }
      });
    });
    return out;
  }
  function renderSearch(q) {
    var box = $("#searchOut");
    if (!box) return;
    q = String(q || "").trim();
    var clr = $("#searchClear");
    if (clr) clr.hidden = !q;
    if (q.length < 1) { box.hidden = true; box.innerHTML = ""; return; }
    if (!window.NH_ITEM) return;
    var key = q.toLowerCase();
    var hits = searchIndex().filter(function (r) { return r.text.toLowerCase().indexOf(key) >= 0; });
    box.hidden = false;
    if (!hits.length) { box.innerHTML = '<p class="hint">「' + esc(q) + '」와 맞는 항목이 없습니다.</p>'; return; }
    var html = '<p class="find-n">' + hits.length + '건</p><div class="find-list">';
    hits.slice(0, 24).forEach(function (r, i) {
      html += '<button type="button" class="find-row" data-hit="' + i + '"><span class="find-badge">' + esc(r.kind) + '</span>' +
        '<span class="find-main"><b>' + esc(r.label) + '</b><small>' + esc(r.sub || "") + '</small></span></button>';
    });
    html += "</div>";
    box.innerHTML = html;
    $$(".find-row", box).forEach(function (btn) {
      btn.addEventListener("click", function () {
        var r = hits[parseInt(btn.dataset.hit, 10)];
        if (!r) return;
        try { window.NH_ITEM.open(r.item()); } catch (e) { toast("열지 못했습니다"); }
        box.hidden = true;
      });
    });
  }

  /* ── 전체 현황 1장 보고서 ── */
  function buildReport() {
    var cat = catalogStats();
    var now = new Date();
    var stamp = new Intl.DateTimeFormat("ko-KR", { timeZone: KST, dateStyle: "full", timeStyle: "short" }).format(now);
    var L = [];
    L.push("# 새벽엔진 현황 보고서", "", "- 기준: " + stamp + " (KST)", "- 브랜드: 머니아카이브랩 · 선행", "");
    L.push("## 1. 수익·자산", "");
    L.push("- 판매처 " + cat.channels + "곳 · 등록 상품 " + cat.listings + "건 · 전자책 " + cat.titles + "권");
    L.push("- 지금까지 판매 수익: " + cat.revenue + " · 포인트 적립: " + cat.points + "(링크프라이스 · 출금 전)");
    L.push("");
    (D.channels || []).forEach(function (c) {
      if (!(c.items || []).length) return;
      L.push("### " + c.name + " (" + c.items.length + "종 · " + c.status + ")");
      if (c.url) L.push(c.url);
      c.items.forEach(function (it) {
        L.push("- " + it.title + " — " + it.price + " · 수익 " + (it.rev || "0원") + " · " + it.state + (it.url ? " · " + it.url : ""));
      });
      L.push("");
    });
    L.push("## 2. 공모전·지원사업 (" + (D.contests || []).length + "건)", "");
    L.push("| 발표일 | 마감·일정 | 이름 | 상금 | 출품일 | 상태 |");
    L.push("|---|---|---|---|---|---|");
    (D.contests || []).slice().sort(function (a, b) { return new Date(a.date) - new Date(b.date); }).forEach(function (c) {
      L.push("| " + (c.result || "확인 필요") + " | " + fmtDate(c.date) + " | " + c.name + " | " + (c.prize || "확인 필요") + " | " + (c.submit || "—") + " | " + (c.state || c.kind) + " |");
    });
    L.push("");
    L.push("## 3. 24시간 무인 가동", "");
    var live = null;
    try { live = JSON.parse(safeGet("nh.live.v1") || "null"); } catch (e) { live = null; }
    if (live && live.summary) {
      L.push("- " + live.summary.up + "/" + live.summary.total + " 정상 · 평균 " + live.summary.avg_ms + "ms · 점검 " + live.generated_at);
      if (live.summary.down_names && live.summary.down_names.length) L.push("- 응답 없음: " + live.summary.down_names.join(", "));
      (live.targets || []).forEach(function (t) {
        L.push("- " + t.name + ": " + (t.status || "응답없음") + " · " + t.ms + "ms" + (t.note ? " · " + t.note : ""));
      });
      var fx = (live.metrics && live.metrics.fx) || {};
      if (fx.usd_krw) L.push("- 환율 USD/KRW " + fx.usd_krw + " · EUR " + fx.eur_krw + " · JPY100 " + fx.jpy_krw_100);
    } else {
      L.push("- 점검 기록을 아직 읽지 못했습니다.");
    }
    L.push("");
    L.push("## 4. 오늘 할 일", "");
    (tasks || []).forEach(function (t) { L.push("- [" + (t.done ? "x" : " ") + "] " + t.text + (t.due ? " (" + t.due + ")" : "")); });
    L.push("", "---", "_새벽엔진 AI 커맨드 센터 · 이 기기에서 만든 보고서. 금액·일정은 각 사이트 원문이 우선입니다._");
    return L.join("\n");
  }
  function exportReport() {
    var md = buildReport();
    var blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "새벽엔진-현황-" + kstToday().replace(/-/g, "") + ".md";
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 1200);
    var done = function () { toast("현황 보고서를 저장하고 복사했습니다"); };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(md).then(done).catch(function () { toast("보고서 .md 를 저장했습니다"); });
    } else {
      toast("보고서 .md 를 저장했습니다");
    }
  }

  /* ── 빠른 명령 바 ── */
  function initCmdBar() {
    var form = $("#cmdBar");
    var input = $("#cmdBarInput");
    if (!form || !input) return;
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var v = (input.value || "").trim();
      if (!v) return;
      input.value = "";
      if (!window.NH_CHAT) { toast("대화를 불러오지 못했습니다"); return; }
      window.NH_CHAT.open();
      window.NH_CHAT.send(v);
    });
  }

  /* ── 무인 생산 누적 — 회차 생산량은 '회차 핵심 묶음' 카드에만 쓰고, ──
     ── 실제 실적(완료·누적·자동 반영)은 당일 보고 파일에서 직접 읽어 맨 앞에 보여준다. ── */
  function loadProdLive() {
    var pr = D.prod || {};
    fetch("data/auto-content.json?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) {
        var p = (d && d.production) || {};
        var q = p.quality || {};
        setText("#statProd", (p.total_this_run || pr.perRun) + "건");
        var psub = $("#statProdSub");
        if (psub) {
          psub.textContent = "오늘 " + (p.runs_today || 1) + "회차 · 품질 " + (q.passed || 0) + "/" + (q.scored || 0) +
            " · 같은 카드는 회차가 돌아도 한 번만 셉니다";
        }
      })
      .catch(function () { /* 오프라인이면 data.js 목표치를 그대로 둔다 */ })
      .then(loadTodayActual);
  }

  function fetchSoft(url) {
    return fetch(url + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .catch(function () { return null; });
  }

  function loadTodayActual() {
    var day = kstToday();
    Promise.all([fetchSoft("data/daily-reports/" + day + ".json"), fetchSoft("data/reports-index.json"),
                 fetchSoft("data/runs-status.json"), fetchSoft("data/results-ledger.json")])
      .then(function (out) {
        var rep = out[0], idx = out[1], st = out[2] || {}, led = out[3] || {};
        var pub = st.published || {}, pend = st.pending || {};
        var t = (rep && rep.totals) || {};
        var doneN = t.done != null ? t.done : ((rep && rep.done) || []).length;
        var doneExec = t.done_exec != null ? t.done_exec : null;
        var autoN = t.done_auto != null ? t.done_auto : ((rep && rep.auto) || []).length;
        var queued = t.queued != null ? t.queued : ((rep && rep.queue) || []).length;
        var produced = t.produced != null ? t.produced : 0;
        var cum = null;
        if (idx && idx.days && idx.days.length) {
          cum = 0;
          idx.days.forEach(function (x) { cum += Number(x.done || 0); });
        }
        var liveN = pub.today || 0;
        var lv = $("#sumLive"), ls = $("#sumLiveSub");
        if (lv) lv.textContent = liveN + "개";
        if (ls) {
          ls.textContent = "실제 게시·제출 " + (doneExec != null ? doneExec : "—") + "건 · 올릴 준비 " +
            (pend.pending || 0) + "건 · 누적 완료 " + (cum != null ? cum + "건" : "—");
        }
        /* 메인 핵심 지표 4칸 — '오늘 실적'은 내가 가입한 사이트에 실제로 올린 것만 센다(2026-12-14 대표 지시) */
        var kd = $("#kDone");
        if (kd) kd.textContent = (led.today_count != null ? led.today_count : 0) + "건";
        var kds = $("#kDoneSub");
        if (kds) kds.textContent = "판매처·블로그·영상 · 최근 7일 " + (led.recent_count != null ? led.recent_count : 0) + "건";
        var kl = $("#kLive");
        if (kl) kl.textContent = liveN != null ? liveN + "개" : "—";
        var kls = $("#kLiveSub");
        if (kls) kls.textContent = "카탈로그 " + ((pub.catalog || {}).count || 0) + "종 · HTTP 검증 " + ((pub.verified || []).length || 0) + "건";
        var kp = $("#kPending");
        if (kp) kp.textContent = (pend.pending != null ? pend.pending : queued) + "건";
        var kps = $("#kPendingSub");
        if (kps) kps.textContent = "대기 카드 " + (queued != null ? queued : "—") + "건 · 누적 완료 " + (cum != null ? cum + "건" : "—");
        var asOf = $("#asOf");
        if (asOf) {
          var stamp = rep && rep.updated_at ? fmtDate(rep.updated_at) : "";
          asOf.textContent = "실적 기준 — " + (stamp ? "마지막 회차 " + stamp + " · " : "") +
            "오늘 라이브 배포 " + liveN + "개(카탈로그 " + ((pub.catalog || {}).count || 0) + "종) · 실제 게시·제출 " +
            (doneExec != null ? doneExec : "—") + "건 · 올릴 준비 " + (pend.pending || 0) + "건 · 생산 " + produced + "건(고유)";
        }
      });
  }

  /* ── 시작 ── */
  function init() {
    tickClock();
    setInterval(tickClock, 1000);
    renderApps();
    renderChannels();
    renderContests();
    renderHero();
    renderStats();
    renderSummary3();
    loadProdLive();
    syncAllTaskViews();
    renderCommands();
    initMemo();
    initTabs();
    initInstall();
    initNetwork();
    initCmdBar();

    var search = $("#nhSearch");
    if (search) {
      var t = null;
      search.addEventListener("input", function () {
        clearTimeout(t);
        t = setTimeout(function () { renderSearch(search.value); }, 110);
      });
      search.addEventListener("keydown", function (e) {
        if (e.key === "Enter") {
          var first = $("#searchOut .find-row");
          if (first) first.click();
        }
        if (e.key === "Escape") { search.value = ""; renderSearch(""); }
      });
    }
    var clr = $("#searchClear");
    if (clr) clr.addEventListener("click", function () { if (search) search.value = ""; renderSearch(""); if (search) search.focus(); });
    var ex = $("#exportBtn");
    if (ex) ex.addEventListener("click", exportReport);
    var brief = $("#briefBtn");
    if (brief) brief.addEventListener("click", function () {
      if (window.NH_CHAT && window.NH_CHAT.brief) window.NH_CHAT.brief();
    });
    $$("[data-brief]").forEach(function (b) {
      b.addEventListener("click", function () { if (window.NH_CHAT && window.NH_CHAT.brief) window.NH_CHAT.brief(); });
    });
    var catBtn = $("#catalogBtn");
    if (catBtn) catBtn.addEventListener("click", function () { if (window.NH_ITEM) window.NH_ITEM.open(catalogItem()); });
    setInterval(renderSummary3, 30000);

    var topChat = $("#chatTopBtn");
    if (topChat && window.NH_CHAT) {
      topChat.addEventListener("click", function () { window.NH_CHAT.open(); });
    }

    $$("#contestFilters .filter").forEach(function (f) {
      f.addEventListener("click", function () {
        if (f.dataset.sort) {
          contestSort = f.dataset.sort;
          $$("#contestFilters .filter.sort").forEach(function (x) { x.classList.toggle("is-active", x === f); });
        } else {
          contestFilter = f.dataset.filter;
          $$("#contestFilters .filter:not(.sort)").forEach(function (x) { x.classList.toggle("is-active", x === f); });
        }
        renderContests();
      });
    });

    $("#addTaskForm").addEventListener("submit", function (e) {
      e.preventDefault();
      var input = $("#addTaskInput");
      var v = (input.value || "").trim();
      if (!v) return;
      tasks.push({ id: "c" + Date.now().toString(36), text: v, due: "", done: false });
      saveTasks(tasks);
      input.value = "";
      syncAllTaskViews();
      toast("추가했습니다");
    });

    setInterval(function () {
      renderHero();
      if (document.querySelector("#view-contests.is-active")) renderContests();
    }, 1000);

    if ("serviceWorker" in navigator) {
      window.addEventListener("load", function () {
        var hadController = !!navigator.serviceWorker.controller;
        var reloaded = false;
        // 새 서비스워커가 제어를 잡으면(폰에 옛 화면이 남아 있을 때) 한 번 새로고침 — 옛 캐시에 갇히지 않게.
        navigator.serviceWorker.addEventListener("controllerchange", function () {
          if (!hadController || reloaded) return;
          reloaded = true;
          location.reload();
        });
        navigator.serviceWorker.register("sw.js", { updateViaCache: "none" }).then(function (reg) {
          reg.update().catch(function () {});
          setInterval(function () { reg.update().catch(function () {}); }, 30 * 60 * 1000);
          document.addEventListener("visibilitychange", function () {
            if (document.visibilityState === "visible") reg.update().catch(function () {});
          });
        }).catch(function () { /* 파일로 열면 등록되지 않음 */ });
      });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
