/* 나이트호크 AI 커맨드 센터 — 화면 로직 (의존성 0) */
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
    el.innerHTML =
      '<div class="app-mono">' + esc(mono(a.name)) + "</div>" +
      '<div><div class="app-name">' + esc(a.name) + "</div>" +
      '<div class="app-sub">' + esc(a.sub) + "</div></div>" +
      '<div class="app-foot"><span class="app-tag">' + esc(a.tag) + "</span>" +
      '<a class="app-go" href="' + esc(a.url) + '" target="_blank" rel="noopener">열기 ↗</a></div>';
    el.title = host + " · 눌러서 상세·명령";
    if (window.NH_ITEM) window.NH_ITEM.attach(el, window.NH_ITEM.fromApp(a));
    return el;
  }
  function renderApps() {
    var grid = $("#appsGrid");
    var quick = $("#quickApps");
    if (!grid || !quick) return;
    (D.apps || []).forEach(function (a) { grid.appendChild(appCard(a)); });
    (D.apps || []).slice(0, 4).forEach(function (a) { quick.appendChild(appCard(a)); });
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
        '<span class="ch-status tone-' + esc(c.tone || "off") + '">' + esc(c.status) + "</span>";
      if (window.NH_ITEM) window.NH_ITEM.attach(row, window.NH_ITEM.fromChannel(c));
      box.appendChild(row);
    });
    $("#statChannels").textContent = String((D.channels || []).length);
    var ok = (D.channels || []).filter(function (c) { return c.tone === "ok"; }).length;
    var wait = (D.channels || []).filter(function (c) { return c.tone === "wait"; }).length;
    var sub = $("#statChannelsSub");
    if (sub) sub.textContent = "판매·가동 " + ok + " · 대기 " + wait;
  }

  /* ── 공모전 ── */
  var contestFilter = "all";
  function renderContests() {
    var grid = $("#contestGrid");
    if (!grid) return;
    var list = (D.contests || []).slice().sort(function (a, b) {
      return new Date(a.date) - new Date(b.date);
    });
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
        '<div class="c-date">' + esc(fmtDate(c.date)) + "</div></div>";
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
    setText("#statApps", (D.apps || []).length);
    setText("#statSubs", D.monthSubs || 0);
    var now = Date.now();
    var week = (D.contests || []).filter(function (c) {
      var t = new Date(c.date).getTime() - now;
      return t > 0 && t < 7 * 86400000;
    }).length;
    setText("#statUpcoming", week);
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
          toast("복사됨 — 캡틴 AI에 붙여넣으세요");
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
  function showView(name) {
    $$(".view").forEach(function (v) { v.classList.toggle("is-active", v.id === "view-" + name); });
    $$(".tab").forEach(function (t) { t.classList.toggle("is-active", t.dataset.view === name); });
    window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
  }
  function initTabs() {
    $$(".tab").forEach(function (t) {
      t.addEventListener("click", function () { showView(t.dataset.view); });
    });
    $$("[data-goto]").forEach(function (a) {
      a.addEventListener("click", function (e) { e.preventDefault(); showView(a.dataset.goto); });
    });
    var h = (location.hash || "").replace("#view-", "");
    if (h && $("#view-" + h)) showView(h);
  }

  /* 다른 모듈(직통 대화·항목 상세)이 탭 전환과 토스트를 쓸 수 있게 내보낸다 */
  window.NH_UI = { showView: showView, toast: toast };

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

  /* ── 시작 ── */
  function init() {
    tickClock();
    setInterval(tickClock, 1000);
    renderApps();
    renderChannels();
    renderContests();
    renderHero();
    renderStats();
    syncAllTaskViews();
    renderCommands();
    initMemo();
    initTabs();
    initInstall();
    initNetwork();

    var topChat = $("#chatTopBtn");
    if (topChat && window.NH_CHAT) {
      topChat.addEventListener("click", function () { window.NH_CHAT.open(); });
    }

    $$("#contestFilters .filter").forEach(function (f) {
      f.addEventListener("click", function () {
        contestFilter = f.dataset.filter;
        $$("#contestFilters .filter").forEach(function (x) { x.classList.toggle("is-active", x === f); });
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
        navigator.serviceWorker.register("sw.js").catch(function () { /* 파일로 열면 등록되지 않음 */ });
      });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
