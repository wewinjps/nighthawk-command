/* ⚡ 새벽엔진 — 젤 첫 상단 '실시간 가동' 별도공간 (모든 탭에서 보임)
   읽는 것: data/runs-status.json(트랙 %·상태·오늘 실적) · data/daily-reports/{오늘}.json(실제 완료)
            data/reports-index.json(누적 성과) · data/live-status.json(자체 사이트 점검) · GitHub 공개 API(실행 중 잡 %)
   원칙: 숫자를 지어내지 않는다. 없으면 '—'. 0원(공개 API만, 토큰 없음). 30초 자동 갱신, 실행 중일 때만 20초. */
(function () {
  "use strict";

  var REPO = "wewinjps/nighthawk-command";
  var WF = "autopilot.yml";
  var TTL_IDLE = 45000;      // 실행 중이 아닐 때 갱신 주기
  var TTL_LIVE = 20000;      // 실행 중일 때
  var COLLAPSE_KEY = "nh.dock.collapsed.v1";
  var SPEED_MIN = { always: 5, standard: 30, fast: 15, turbo: 10 };

  var $ = function (s, r) { return (r || document).querySelector(s); };
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function kstHMS(d) { return pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds()); }

  var timeFmt = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", hour12: false, hour: "2-digit", minute: "2-digit" });
  function hhmm(iso) {
    var d = iso ? new Date(iso) : null;
    if (!d || isNaN(d.getTime())) return "—";
    return timeFmt.format(d).replace(/^24/, "00");
  }
  function kstToday() {
    var p = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    return p; // YYYY-MM-DD
  }

  var state = {
    status: null, today: null, index: null, live: null,
    api: null,            // 실행 중 회차 {percent, current, jobs}
    apiAt: 0, dataAt: 0, liveAt: 0,
    apiBlockedUntil: 0,   // 공개 API 한도(403/429)에 걸리면 10분 쉰다 — 실패 요청을 반복하지 않는다
    errs: 0,
    // 폰에서는 첫 화면이 너무 길어지지 않게 트랙 목록을 접은 채로 시작한다(사용자가 펼치면 그 선택을 기억).
    collapsed: (function () {
      var v = lsGet(COLLAPSE_KEY);
      if (v != null) return v === "1";
      return window.innerWidth < 760;
    })()
  };

  function fetchJson(url) {
    return fetch(url + "?t=" + Date.now(), { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  /* ── GitHub 공개 API (ETag 로 바뀐 것만) — 실행 중 잡 % ── */
  var apiCache = {};
  function apiGet(path) {
    var hit = apiCache[path];
    var headers = { Accept: "application/vnd.github+json" };
    if (hit && hit.etag) headers["If-None-Match"] = hit.etag;
    return fetch("https://api.github.com" + path, { headers: headers, cache: "no-store" }).then(function (r) {
      if (r.status === 304 && hit) return hit.body;
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json().then(function (body) {
        var etag = r.headers.get("ETag");
        if (etag) apiCache[path] = { etag: etag, body: body };
        return body;
      });
    });
  }
  function jobPct(job) {
    if (!job) return 0;
    if (job.status === "completed") return 100;
    var steps = job.steps || [];
    if (!steps.length) return job.status === "in_progress" ? 8 : (job.status === "queued" ? 2 : 0);
    var done = 0;
    for (var i = 0; i < steps.length; i++) {
      if (steps[i].status === "completed") done++;
      else if (steps[i].status === "in_progress") done += 0.5;
    }
    return Math.max(4, Math.min(97, Math.round(100 * done / steps.length)));
  }
  var TRACK_NAME = {
    monitor: "앱·채널 점검", content: "콘텐츠·블로그", brief: "일일 브리핑", affiliate: "쿠팡·해외제휴",
    youtube: "유튜브 3채널", contests: "공모전 패키지", discovery: "수익 발굴", pop: "POP 틀", finalize: "마무리 합치기"
  };

  function loadApi() {
    state.apiAt = Date.now();
    if (state.apiBlockedUntil && Date.now() < state.apiBlockedUntil) return Promise.resolve();
    return apiGet("/repos/" + REPO + "/actions/workflows/" + WF + "/runs?per_page=2").then(function (d) {
      var runs = (d && d.workflow_runs) || [];
      if (!runs.length) { state.api = null; return; }
      var r = runs[0];
      if (r.status !== "in_progress" && r.status !== "queued" && r.status !== "waiting") { state.api = null; return; }
      return apiGet("/repos/" + REPO + "/actions/runs/" + r.id + "/jobs?per_page=20").then(function (j) {
        var jobs = (j && j.jobs) || [];
        var sum = 0, cur = "", liveJobs = {};
        jobs.forEach(function (jb) {
          var p = jobPct(jb);
          sum += p;
          liveJobs[jb.name] = p;
          if (!cur && jb.status === "in_progress") cur = (jb.name.indexOf("track-") === 0 ? TRACK_NAME[jb.name.slice(6)] : TRACK_NAME[jb.name]) || jb.name;
        });
        state.api = {
          percent: jobs.length ? Math.min(99, Math.round(sum / jobs.length)) : 3,
          current: cur || (r.status === "queued" ? "회차 대기 중" : "잡 준비 중"),
          jobs: liveJobs, started: r.run_started_at || r.created_at, url: r.html_url
        };
      }).catch(function () { state.api = null; });
    }).catch(function (e) {
      state.api = null;
      state.errs++;
      if (/40[13]|429/.test(String(e && e.message))) state.apiBlockedUntil = Date.now() + 10 * 60000;
    });
  }

  function loadData() {
    var day = kstToday();
    return Promise.all([
      fetchJson("data/runs-status.json").catch(function () { return null; }),
      fetchJson("data/daily-reports/" + day + ".json").catch(function () { return null; }),
      fetchJson("data/reports-index.json").catch(function () { return null; }),
      fetchJson("data/live-status.json").catch(function () { return null; })
    ]).then(function (out) {
      if (out[0]) state.status = out[0];
      if (out[1]) state.today = out[1];
      if (out[2]) state.index = out[2];
      if (out[3]) state.live = out[3];
      state.dataAt = Date.now();
    });
  }

  function totals() {
    var t = (state.today && state.today.totals) || {};
    var api = (state.status && state.status.today) || {};
    return {
      done: t.done != null ? t.done : (api.done || 0),
      doneExec: t.done_exec != null ? t.done_exec : (api.done_exec || 0),
      auto: t.done_auto != null ? t.done_auto : (api.done_auto || 0),
      queued: t.queued != null ? t.queued : (api.queued || 0),
      produced: t.produced != null ? t.produced : (api.produced || 0),
      runs: t.runs != null ? t.runs : (api.runs || 0)
    };
  }
  /* 🌐 실제로 인터넷에 올라간 것 — 상태 파일의 published(회차마다 새로 배포된 URL) */
  function livePub() {
    var s = state.status || {};
    var p = s.published || {};
    var pend = s.pending || {};
    var by = p.by_type || {};
    return {
      today: p.today || 0,
      thisRun: p.this_run || 0,
      cap: p.cap || 0,
      tools: by.tool || 0,
      guides: by.guide || 0,
      pops: by.pop || 0,
      catalog: (p.catalog || {}).count || 0,
      verified: (p.verified || []).length,
      recent: p.recent || [],
      pending: pend.pending || 0,
      pendingTotal: pend.count || 0,
      pendingDone: pend.done || 0
    };
  }
  function cumulative() {
    var days = (state.index && state.index.days) || [];
    var sum = 0;
    days.forEach(function (d) { sum += Number(d.done || 0); });
    return sum;
  }

  /* ── 다음 회차까지 남은 시간 (설정 간격 기준 · 스케줄러 지연은 감안해서 표시) ── */
  function nextRunInfo() {
    var s = state.status || {};
    var st = s.settings || {};
    var mode = st.speed_mode || "always";
    var always = st.always_run !== false;          // 게이트가 매 트리거마다 도는지
    var gap = always ? 5 : (SPEED_MIN[mode] || 30); // 무조건 실행이면 cron 5분
    var last = s.generated_at ? new Date(s.generated_at) : null;
    if (!last || isNaN(last.getTime())) return { text: "매 " + gap + "분 트리거", left: null };
    var next = new Date(last.getTime() + gap * 60000);
    var left = next.getTime() - Date.now();
    var label = always ? "무조건 실행 · " + gap + "분 트리거" : gap + "분 간격";
    return { text: label, left: left, next: next, gap: gap, mode: mode };
  }

  function stateBadge(track, livePct) {
    if (livePct != null) {
      if (livePct >= 100) return { label: "완료", cls: "done" };
      if (livePct > 4) return { label: "가동중", cls: "live" };
      return { label: "대기", cls: "idle" };
    }
    var st = track && track.state;
    if (st === "완료") return { label: "완료", cls: "done" };
    if (st === "자동 복구") return { label: "복구", cls: "warn" };
    if (st) return { label: st, cls: "idle" };
    return { label: "대기", cls: "idle" };
  }

  function renderTracks() {
    var box = $("#ldTracks");
    if (!box) return;
    var s = state.status || {};
    var tracks = (s.tracks || []).slice();
    if (!tracks.length) {
      tracks = Object.keys(TRACK_NAME).filter(function (k) { return k !== "finalize"; }).map(function (k) {
        return { key: k, name: TRACK_NAME[k], percent: 0, state: "대기", done: 0, target: 0 };
      });
    }
    var liveJobs = (state.api && state.api.jobs) || null;
    var A = window.NH_ACTOR;
    var html = "";
    tracks.forEach(function (t) {
      var livePct = liveJobs ? (liveJobs["track-" + t.key] != null ? liveJobs["track-" + t.key] : null) : null;
      var pct = livePct != null ? livePct : (typeof t.percent === "number" ? t.percent : 0);
      var b = stateBadge(t, livePct);
      var n = t.target ? (t.done || 0) + "/" + t.target : "";
      html += '<div class="ld-tr">' +
        '<span class="ld-tr-act">' + (A ? A.icon(t.actor || "night", { title: (t.name || "") + " · " + (A.label(t.actor || "night")) }) : "") + '</span>' +
        '<span class="ld-tr-name">' + esc(t.name || TRACK_NAME[t.key] || t.key) + '</span>' +
        '<span class="ld-tr-bar"><i class="' + b.cls + '" style="width:' + Math.max(0, Math.min(100, pct)) + '%"></i></span>' +
        '<span class="ld-tr-pct">' + pct + '%</span>' +
        '<span class="ld-tr-st ' + b.cls + '">' + esc(b.label) + '</span>' +
        '<span class="ld-tr-n">' + esc(n) + '</span>' +
        '</div>';
    });
    if (liveJobs) {
      var fp = liveJobs["finalize"];
      if (fp != null) {
        html += '<div class="ld-tr is-final">' +
          '<span class="ld-tr-act">' + (A ? A.icon("night", { title: "마무리 합치기 · 새벽" }) : "") + '</span>' +
          '<span class="ld-tr-name">마무리 합치기</span>' +
          '<span class="ld-tr-bar"><i class="' + (fp >= 100 ? "done" : "live") + '" style="width:' + fp + '%"></i></span>' +
          '<span class="ld-tr-pct">' + fp + '%</span>' +
          '<span class="ld-tr-st ' + (fp >= 100 ? "done" : "live") + '">' + (fp >= 100 ? "완료" : "가동중") + '</span>' +
          '<span class="ld-tr-n"></span></div>';
      }
    }
    box.innerHTML = html;
  }

  /* 🌐 방금 배포된 실제 라이브 URL — 누르면 바로 열린다 */
  function renderLinks() {
    var box = $("#ldLinks");
    if (!box) return;
    var lp = livePub();
    var items = lp.recent || [];
    var html = '<span class="ld-links-k">🌐 방금 올라간 페이지</span>';
    if (!items.length) {
      html += '<span class="ld-links-empty">첫 발행을 기다리는 중…</span>';
    } else {
      items.slice(0, 5).forEach(function (p) {
        var label = String(p.title || "페이지");
        if (label.length > 26) label = label.slice(0, 26) + "…";
        html += '<a class="ld-chip" href="' + esc(p.url || "#") + '" target="_blank" rel="noopener">' + esc(label) + '</a>';
      });
    }
    html += '<a class="ld-chip is-go" href="live-tools/index.html">무료 웹툴 전체 →</a>';
    html += '<a class="ld-chip is-go" href="tools/creative-tools.html">무료 창작도구 45 →</a>';
    html += '<a class="ld-chip is-go" href="pop-catalog.html">POP 카탈로그 ' + lp.catalog + '종 →</a>';
    box.innerHTML = html;
  }

  function intervalLabel() {
    var info = nextRunInfo();
    return "자동 갱신 " + Math.round(TTL_IDLE / 1000) + "초 · " + info.text;
  }

  function render() {
    var card = $("#ldCard");
    if (!card) return;
    var s = state.status || {};
    var o = s.overall || {};
    var t = totals();

    var running = !!state.api;
    var percent = running ? state.api.percent : (typeof o.percent === "number" ? o.percent : 0);
    if (running && percent >= 100) percent = 99;

    card.classList.toggle("is-live", running);
    card.classList.toggle("is-done", !running && (o.state === "자율 완료" || o.state === "자동 복구 완료"));

    var st = $("#ldState");
    if (st) {
      if (running) st.innerHTML = '<b>' + esc(state.api.current) + '</b> 진행 중 · 🦅 새벽 8트랙';
      else if (!state.status) st.textContent = "기록 불러오는 중…";
      else if (o.state) st.textContent = "마지막 회차 " + o.state + " · " + hhmm(s.generated_at) + " 시작 · 🦅 새벽";
      else st.textContent = "첫 회차를 기다리는 중";
    }

    var pctEl = $("#ldPercent");
    if (pctEl) pctEl.textContent = percent + "%";
    var bar = $("#ldBar");
    if (bar) bar.style.width = Math.max(0, Math.min(100, percent)) + "%";
    var wrap = $("#ldBarWrap");
    if (wrap) wrap.classList.toggle("is-live", running);

    var dEl = $("#ldLive");
    var lp = livePub();
    var loaded = !!state.status;
    if (dEl) dEl.textContent = loaded ? lp.today + "개" : "—";
    var dSub = $("#ldLiveSub");
    if (dSub) dSub.textContent = loaded ? ("이번 회차 " + lp.thisRun + "개 · 카탈로그 " + lp.catalog + "종") : "불러오는 중…";
    var poEl = $("#ldPosted");
    if (poEl) poEl.textContent = loaded ? t.doneExec + "건" : "—";
    var poSub = $("#ldPostedSub");
    if (poSub) poSub.textContent = loaded ? ("업로드·제출 " + t.doneExec + "건 · 오늘 완료 " + t.done + "건") : "불러오는 중…";
    var cEl = $("#ldTotal");
    if (cEl) cEl.textContent = loaded ? cumulative() + "건" : "—";
    var pSub = $("#ldPercentSub");
    if (pSub) pSub.textContent = (o.tracks_done || 0) + "/" + (o.tracks_total || 8) + " 트랙 · 품질 " + (o.quality || 0) + "%";

    var next = $("#ldNext");
    if (next) {
      var info = nextRunInfo();
      if (running) next.textContent = "실행 중 · 남은 잡 " + Object.keys(state.api.jobs).filter(function (k) { return state.api.jobs[k] < 100; }).length + "개";
      else next.textContent = info.left != null ? (info.left > 0 ? "다음 회차까지 " + mmss(info.left) : "다음 회차 시작 대기 중") : info.text;
    }

    renderTracks();
    renderLinks();
    var foot = $("#ldFoot");
    if (foot) {
      var lv = state.live || {};
      var ls = lv.summary || {};
      var bits = [];
      bits.push("📮 올릴 준비 " + lp.pending + "건 대기(완료 " + lp.pendingDone + ")");
      bits.push("자체 앱·채널 " + (ls.total ? ls.up + "/" + ls.total + "곳 정상" : "—"));
      bits.push("회차 " + t.runs + "회 · 딜카드 고유 " + t.produced + "건 · HTTP 검증 " + lp.verified + "건");
      var txt = bits.filter(Boolean).join(" · ");
      foot.innerHTML = esc(txt) + ' <a class="ld-link" href="#view-reports" data-goto="reports">완료 내역 보기 →</a>' +
        (s.run && s.run.url ? ' <a class="ld-link" href="' + esc(s.run.url) + '" target="_blank" rel="noopener">마지막 실행 로그 ↗</a>' : "");
      var go = foot.querySelector("[data-goto]");
      if (go) go.addEventListener("click", function (e) {
        e.preventDefault();
        if (window.NH_UI && window.NH_UI.showView) window.NH_UI.showView("reports");
      });
    }
    tick();
  }

  function mmss(ms) {
    var s = Math.max(0, Math.floor(ms / 1000));
    var m = Math.floor(s / 60);
    var r = s % 60;
    if (m <= 0) return r + "초";
    return m + "분 " + (r < 10 ? "0" + r : r) + "초";
  }

  /* 매초 도는 실시간 표시 — 1초마다 '몇 초 전 갱신'과 카운트다운이 실제로 움직인다 */
  function tick() {
    var el = $("#ldTick");
    if (!el) return;
    var base = Math.max(state.dataAt || 0, state.apiAt || 0);
    if (!base) { el.textContent = "실시간 감시 준비 중…"; return; }
    var sec = Math.floor((Date.now() - base) / 1000);
    var now = new Date();
    var label = state.api ? "실시간 감시 중" : "실시간 감시 중";
    el.innerHTML = '<i class="ld-tick-dot" aria-hidden="true"></i>' + label + " · " + (sec <= 1 ? "방금 갱신" : sec + "초 전 갱신") +
      ' · <span class="ld-clock">' + kstHMS(now) + " KST</span>";
    var next = $("#ldNext");
    if (next && !state.api) {
      var info = nextRunInfo();
      if (info.left != null) next.textContent = info.left > 0 ? "다음 회차까지 " + mmss(info.left) : "다음 회차 시작 대기 중";
    }
  }

  function applyCollapse() {
    var body = $("#ldCollapse");
    var btn = $("#ldToggle");
    if (body) body.hidden = state.collapsed;
    if (btn) {
      btn.textContent = state.collapsed ? "펼치기" : "접기";
      btn.setAttribute("aria-expanded", state.collapsed ? "false" : "true");
    }
  }

  function refresh() {
    var jobs = [loadData().then(render, render)];
    jobs.push(loadApi().then(render, render));
    return Promise.all(jobs);
  }

  /* KPI 카드 → 상세로 이동 (#31012). 누르면 바로 그 목록이 보이게 탭·필터·스크롤을 함께 움직인다. */
  function goDetail(kind) {
    var ui = window.NH_UI || {};
    function scrollTo(id, delay) {
      setTimeout(function () {
        var el = document.getElementById(id);
        if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      }, delay || 60);
    }
    if (kind === "percent") {
      if (state.collapsed) { state.collapsed = false; lsSet(COLLAPSE_KEY, "0"); applyCollapse(); }
      if (ui.showView) ui.showView("main");
      scrollTo("progressBoard");
      return;
    }
    if (kind === "total") {
      if (ui.showView) ui.showView("reports");
      if (window.NH_SPACES && window.NH_SPACES.setReportTab) window.NH_SPACES.setReportTab("all");
      scrollTo("repAll", 140);
      return;
    }
    if (ui.showView) ui.showView("main");
    if (window.NH_RESULTS && window.NH_RESULTS.setFilter) window.NH_RESULTS.setFilter(kind === "posted" ? "피클" : "새벽");
    scrollTo("resultBlock", 140);
  }

  function init() {
    if (!$("#liveTopDock")) return;
    applyCollapse();
    var kp = document.querySelectorAll("[data-kpi]");
    for (var k = 0; k < kp.length; k++) {
      kp[k].addEventListener("click", function () { goDetail(this.getAttribute("data-kpi")); });
    }
    var btn = $("#ldToggle");
    if (btn) btn.addEventListener("click", function () {
      state.collapsed = !state.collapsed;
      lsSet(COLLAPSE_KEY, state.collapsed ? "1" : "0");
      applyCollapse();
    });

    render();
    refresh();

    setInterval(tick, 1000);
    (function loop() {
      var ttl = state.api ? TTL_LIVE : TTL_IDLE;
      setTimeout(function () {
        if (document.hidden) { loop(); return; }
        refresh().then(loop);
      }, ttl);
    })();

    document.addEventListener("visibilitychange", function () {
      if (document.hidden) return;
      if (Date.now() - state.dataAt > 15000) refresh();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
