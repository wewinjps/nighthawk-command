/* Faith AI — ③ AI 커맨드센터 (24시간 무한가동)
 *
 *  상단(화면 절반) = 업무지시창 · 하단 = 실시간 현황판.
 *  · 지시를 넣으면 먼저 "이렇게 진행해서 결과를 내겠습니다" 실행 계획을 보여 주고, 등록하면
 *    서버(donjul-api)가 앱을 닫아도 계속 회차를 돌린다(무료 엔진, 0원).
 *  · 현황판: 가동 중 업무 · 회차 · 성공/대기/실패 · 진행률 · 결과물 링크 · 실시간 로그.
 *  · 자가수리 모드: 1차(믿음이 스스로 진단·복구) → 안 되면 2차 심층 복구 시스템(서버 큐)으로 넘긴다.
 *    화면에는 2차 시스템의 이름만 보인다(내부 존재·내부 이름은 절대 노출하지 않는다).
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var I = global.CPT_I18N;
  var CORE = global.CPT_CORE;
  var $ = function (id) { return document.getElementById(id); };
  var t = function (k, v) { return I && I.t ? I.t(k, v) : k; };

  var K_KEY = "fth.loop.key.v1";
  var K_WATCH = "fth.loop.watch.v1";
  var EVERY = [15, 30, 60, 180, 360, 720, 1440];

  var state = {
    key: "",
    jobs: [],
    kpi: { active: 0, rounds: 0, ok: 0, fail: 0, waiting: 0, running: 0 },
    logs: [],
    plan: "",
    busy: false,
    polling: null,
    watch: true,
    repairing: false,
    lastRepair: 0,
    failStreak: 0,
    escalated: {},
    planText: ""
  };

  function base() { return (C.live && C.live.base) || ""; }
  function api(path) { return base() + path; }

  function loopKey() {
    try {
      var k = localStorage.getItem(K_KEY);
      if (k && k.length >= 20) return k;
      var bytes = new Uint8Array(24);
      (global.crypto || {}).getRandomValues ? global.crypto.getRandomValues(bytes) : null;
      var s = Array.prototype.map.call(bytes, function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
      if (s.length < 20) s = String(Date.now()) + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
      localStorage.setItem(K_KEY, s);
      return s;
    } catch (e) { return "fallback" + Date.now(); }
  }

  function fetchJson(url, opts) {
    return fetch(url, Object.assign({ cache: "no-store" }, opts || {})).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, status: r.status, body: j }; });
    });
  }

  /* ── 로그 ─────────────────────────────────────────────── */
  function pushLog(msg, level) {
    var d = new Date();
    var p = function (n) { return ("0" + n).slice(-2); };
    state.logs.push({ at: p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds()), msg: msg, level: level || "info" });
    if (state.logs.length > 160) state.logs = state.logs.slice(-160);
    paintLog();
  }

  function paintLog() {
    var box = $("boardLog");
    if (!box) return;
    var atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
    box.innerHTML = state.logs.map(function (l) {
      return '<div class="' + (l.level || "info") + '"><span class="t">' + l.at + "</span> " + CORE.esc(l.msg) + "</div>";
    }).join("");
    if (atBottom) box.scrollTop = box.scrollHeight;
  }

  /* ── 계획 ─────────────────────────────────────────────── */
  function plan() {
    var ta = $("cmdInput");
    var text = (ta && ta.value || "").trim();
    if (text.length < 4) { CORE.toast(t("wCmdNeedText"), "warn"); if (ta) ta.focus(); return; }
    var box = $("cmdPlan");
    if (box) {
      box.hidden = false;
      box.innerHTML = '<h4>' + CORE.esc(t("wCmdPlanTitle")) + "</h4><div class='thinking'><i></i><i></i><i></i><span>" + CORE.esc(t("wCmdPlanning")) + "</span></div>";
    }
    pushLog(t("wCmdPlanning"), "gold");
    var t0 = Date.now();
    fetchJson(api("/api/captain/loop/plan"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ instruction: text })
    }).then(function (r) {
      var sec = ((Date.now() - t0) / 1000).toFixed(1);
      if (!r.ok || !r.body || !r.body.ok) {
        if (box) box.innerHTML = '<h4>' + CORE.esc(t("wCmdPlanTitle")) + '</h4><p class="bubble-err">' + CORE.esc(t("wCmdPlanFail")) + "</p>";
        pushLog(t("wCmdPlanFail"), "bad");
        return;
      }
      state.planText = r.body.plan || "";
      if (box) {
        box.hidden = false;
        box.innerHTML = '<h4>' + CORE.esc(t("wCmdPlanTitle")) + "</h4>" +
          '<div class="bubble-md">' + global.CPT_MD.render(state.planText) + "</div>" +
          '<p class="cmd-plan-hint">' + CORE.esc(t("wCmdPlanHint")) + " · " + sec + "s</p>";
      }
      pushLog(t("wCmdPlanOk", { s: sec }), "ok");
    }).catch(function () {
      if (box) box.innerHTML = '<h4>' + CORE.esc(t("wCmdPlanTitle")) + '</h4><p class="bubble-err">' + CORE.esc(t("wCmdPlanFail")) + "</p>";
      pushLog(t("wCmdPlanFail"), "bad");
    });
  }

  /* ── 등록·가동 ────────────────────────────────────────── */
  function registerJob() {
    var ta = $("cmdInput");
    var text = (ta && ta.value || "").trim();
    if (text.length < 4) { CORE.toast(t("wCmdNeedText"), "warn"); if (ta) ta.focus(); return; }
    var sel = $("cmdEvery");
    var every = sel ? Number(sel.value) || 60 : 60;
    var btn = $("cmdRunBtn");
    if (btn) btn.disabled = true;
    pushLog(t("wCmdRegistering"), "gold");
    fetchJson(api("/api/captain/loop/job"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key: state.key, instruction: text, every_min: every })
    }).then(function (r) {
      if (btn) btn.disabled = false;
      if (!r.ok || !r.body || !r.body.ok) {
        CORE.toast((r.body && r.body.error) || t("wCmdRegisterFail"), "warn");
        pushLog((r.body && r.body.error) || t("wCmdRegisterFail"), "bad");
        return;
      }
      CORE.toast(t("wCmdRegistered"), "ok");
      pushLog(t("wCmdRegistered") + " · " + r.body.job.title, "ok");
      if (ta) ta.value = "";
      refresh(true);
    }).catch(function () {
      if (btn) btn.disabled = false;
      CORE.toast(t("wCmdRegisterFail"), "warn");
      pushLog(t("wCmdRegisterFail"), "bad");
    });
  }

  /* ── 현황판 ───────────────────────────────────────────── */
  function when(iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "—";
    var p = function (n) { return ("0" + n).slice(-2); };
    return (d.getMonth() + 1) + "/" + d.getDate() + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }

  function progressOf(j) {
    if (!j.enabled) return 0;
    if (j.running) return 100;
    var last = j.last_at ? new Date(j.last_at).getTime() : (j.created ? new Date(j.created).getTime() : 0);
    if (!last) return 0;
    var span = Math.max(60, (j.every_min || 60) * 60) * 1000;
    return Math.max(0, Math.min(100, Math.round(((Date.now() - last) / span) * 100)));
  }

  function artifactUrl(j, a) {
    return api("/api/captain/loop/artifact?key=" + encodeURIComponent(state.key) + "&id=" + encodeURIComponent(j.id) + "&round=" + encodeURIComponent(a.round || ""));
  }

  function jobHtml(j) {
    var p = progressOf(j);
    var st = j.enabled ? (j.running ? t("wCmdRunning") : t("wCmdOn")) : t("wCmdOff");
    var arts = (j.artifacts || []).slice(-3).reverse().map(function (a) {
      return '<a href="' + CORE.esc(artifactUrl(j, a)) + '" target="_blank" rel="noopener">📄 ' + CORE.esc(t("wCmdRoundN", { n: a.round })) + "</a>";
    }).join("");
    return '<li class="job' + (j.enabled ? "" : " off") + '" data-job="' + j.id + '">' +
      '<div class="job-top"><span class="job-state ' + (j.enabled ? "on" : "off") + '">' + CORE.esc(st) + "</span>" +
      "<b>" + CORE.esc(j.title) + "</b>" +
      '<span class="job-num">' + CORE.esc(t("wCmdEveryN", { n: j.every_min })) + " · " +
      CORE.esc(t("wCmdRounds", { n: j.rounds })) + " · ✅" + (j.ok || 0) + " · ⚠" + (j.fail || 0) + "</span>" +
      '<span class="job-acts">' +
      '<button type="button" data-jobact="run">' + CORE.esc(t("wCmdRunNow")) + "</button>" +
      '<button type="button" data-jobact="toggle">' + CORE.esc(j.enabled ? t("wCmdStop") : t("wCmdStart")) + "</button>" +
      '<button type="button" data-jobact="delete">✕</button>' +
      "</span></div>" +
      '<div class="job-bar"><i style="width:' + p + '%"></i></div>' +
      '<div class="job-line">' + CORE.esc(t("wCmdNext")) + " <b>" + CORE.esc(when(j.next_at)) + "</b> · " +
      CORE.esc(t("wCmdLast")) + " <b>" + CORE.esc(when(j.last_at)) + "</b>" +
      (j.last_error ? ' · <span style="color:#ffb4ae">' + CORE.esc(j.last_error).slice(0, 90) + "</span>" : "") + "</div>" +
      (j.last_text ? '<div class="job-line">' + CORE.esc(String(j.last_text).replace(/\s+/g, " ").slice(0, 150)) + "…</div>" : "") +
      (arts ? '<div class="job-files">' + arts + "</div>" : "") +
      "</li>";
  }

  function bindJobs() {
    Array.prototype.forEach.call(document.querySelectorAll("#boardJobs [data-jobact]"), function (b) {
      b.addEventListener("click", function () {
        var row = b.closest("[data-job]");
        if (!row) return;
        var id = row.getAttribute("data-job");
        var job = state.jobs.filter(function (x) { return x.id === id; })[0];
        if (!job) return;
        var act = b.getAttribute("data-jobact");
        if (act === "run") {
          pushLog(t("wCmdRunNow") + " · " + job.title, "gold");
          fetchJson(api("/api/captain/loop/job/run"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: state.key, id: id }) })
            .then(function () { setTimeout(function () { refresh(true); }, 900); });
        } else if (act === "toggle") {
          fetchJson(api("/api/captain/loop/job/toggle"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: state.key, id: id, enabled: !job.enabled }) })
            .then(function () { refresh(true); });
        } else if (act === "delete") {
          if (!global.confirm(t("wCmdDeleteConfirm"))) return;
          fetchJson(api("/api/captain/loop/job/delete"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: state.key, id: id }) })
            .then(function () { refresh(true); });
        }
      });
    });
  }

  function paintKpi() {
    var k = state.kpi || {};
    var set = function (id, v) { var e = $(id); if (e) e.textContent = v; };
    set("kpiRun", (k.active || 0) + (k.running ? " · " + k.running : ""));
    set("kpiRounds", k.rounds || 0);
    set("kpiOk", k.ok || 0);
    set("kpiFail", (k.fail || 0) + " / " + (k.waiting || 0));
  }

  function paintJobs() {
    var ul = $("boardJobs");
    if (!ul) return;
    if (!state.jobs.length) {
      ul.innerHTML = '<li class="board-empty">' + CORE.esc(t("wCmdEmpty")) + "</li>";
      return;
    }
    ul.innerHTML = state.jobs.map(jobHtml).join("");
    bindJobs();
  }

  function paintClock() {
    var el = $("bhTime");
    if (!el) return;
    var d = new Date();
    var p = function (n) { return ("0" + n).slice(-2); };
    el.textContent = p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds());
  }

  function refresh(loud) {
    if (!state.key) return Promise.resolve();
    return fetchJson(api("/api/captain/loop/jobs?key=" + encodeURIComponent(state.key))).then(function (r) {
      if (!r.ok || !r.body || !r.body.ok) return;
      var prev = state.jobs.map(function (j) { return j.id + ":" + j.rounds + ":" + j.fail; }).join("|");
      state.jobs = r.body.jobs || [];
      state.kpi = r.body.kpi || state.kpi;
      paintKpi();
      paintJobs();
      /* 새 회차·실패가 생기면 로그에 남긴다 */
      state.jobs.forEach(function (j) {
        (j.logs || []).slice(-4).forEach(function (l) {
          if (!l || !l.at) return;
          var sig = j.id + l.at + l.msg;
          if (state.escalated[sig]) return;
          state.escalated[sig] = 1;
          if (state.logs.some(function (x) { return x.raw === sig; })) return;
          var d = new Date(l.at);
          var p = function (n) { return ("0" + n).slice(-2); };
          state.logs.push({ at: p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds()), msg: j.title + " · " + l.msg, level: l.level || "info", raw: sig });
        });
      });
      if (state.logs.length > 160) state.logs = state.logs.slice(-160);
      paintLog();
      if (loud && prev !== state.jobs.map(function (j) { return j.id + ":" + j.rounds + ":" + j.fail; }).join("|")) {
        CORE.toast(t("wCmdRefreshed"), "ok");
      }
    }).catch(function () {});
  }

  /* ── 자가진단 · 자가수리(1차 → 2차) ───────────────────── */
  function check(name, ok, detail) { return { name: name, ok: !!ok, detail: detail || "" }; }

  function repairBox(html) {
    var box = $("repairBox");
    if (!box) return;
    box.hidden = false;
    box.innerHTML = html;
  }

  function firstPass() {
    var checks = [];
    var t0 = Date.now();
    pushLog(t("wRepairStart"), "gold");
    repairBox('<b>' + CORE.esc(t("wRepairRunning")) + "</b>");

    var apiCheck = fetchJson(api("/api/ai/status")).then(function (r) {
      var engines = (r.body && r.body.engines) || [];
      var ready = engines.filter(function (e) { return e.ready; }).map(function (e) { return e.id; });
      if (ready.length) return check(t("wRepairApi"), true, ready.join("·"));
      return fetchJson(api("/api/ai/warm")).then(function () {
        return fetchJson(api("/api/ai/status"));
      }).then(function (r2) {
        var ready2 = ((r2.body && r2.body.engines) || []).filter(function (e) { return e.ready; }).map(function (e) { return e.id; });
        return check(t("wRepairApi"), ready2.length > 0, ready2.join("·") || "none");
      });
    }).catch(function () { return check(t("wRepairApi"), false, "net"); });

    var bw = String((C.browser && C.browser.base) || "https://captain-browser.onrender.com");
    var browserCheck = fetch(bw + "/health", { cache: "no-store" }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        return check(t("wRepairBrowser"), r.ok && (j.ok !== false), "v" + ((j && j.version) || "?"));
      });
    }).catch(function () { return check(t("wRepairBrowser"), false, "offline"); });

    var jobsCheck = fetchJson(api("/api/captain/loop/jobs?key=" + encodeURIComponent(state.key))).then(function (r) {
      var jobs = (r.body && r.body.jobs) || [];
      var stuck = jobs.filter(function (j) { return j.running; });
      var failing = jobs.filter(function (j) { return j.enabled && (j.consec_fail || 0) >= 2; });
      var fixes = [];
      stuck.forEach(function (j) {
        fixes.push(fetchJson(api("/api/captain/loop/job/run"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: state.key, id: j.id }) }));
      });
      failing.forEach(function (j) {
        fixes.push(fetchJson(api("/api/captain/loop/job/run"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: state.key, id: j.id }) }));
      });
      return Promise.all(fixes).then(function () {
        return check(t("wRepairJobs"), stuck.length === 0 && failing.length === 0,
          jobs.length ? (jobs.length + " · " + t("wRepairFixed", { n: stuck.length + failing.length })) : t("wRepairNoJobs"));
      });
    }).catch(function () { return check(t("wRepairJobs"), false, "net"); });

    return Promise.all([apiCheck, browserCheck, jobsCheck]).then(function (list) {
      checks = list;
      var failed = checks.filter(function (c) { return !c.ok; });
      var sec = ((Date.now() - t0) / 1000).toFixed(1);
      var html = "<b>" + CORE.esc(t("wRepairFirst")) + " · " + (failed.length ? t("wRepairFailN", { n: failed.length }) : t("wRepairPass")) + " (" + sec + "s)</b>" +
        "<ul>" + checks.map(function (c) {
          return "<li>" + (c.ok ? "✅" : "❌") + " " + CORE.esc(c.name) + (c.detail ? " · " + CORE.esc(c.detail) : "") + "</li>";
        }).join("") + "</ul>";
      repairBox(html);
      pushLog(t("wRepairFirst") + " · " + (failed.length ? "FAIL " + failed.length : "PASS"), failed.length ? "bad" : "ok");
      if (!failed.length) { state.failStreak = 0; refresh(); return { ok: true, checks: checks, sec: sec }; }
      state.failStreak += 1;
      return { ok: false, checks: checks, sec: sec };
    });
  }

  function escalate(checks, sec) {
    var failed = (checks || []).filter(function (c) { return !c.ok; });
    var symptom = failed.map(function (c) { return c.name + (c.detail ? "(" + c.detail + ")" : ""); }).join(", ") || "command-center";
    repairBox('<b>' + CORE.esc(t("wRepairFirst")) + " · " + CORE.esc(t("wRepairFailN", { n: failed.length })) + "</b>" +
      "<ul>" + failed.map(function (c) { return "<li>❌ " + CORE.esc(c.name) + " · " + CORE.esc(c.detail) + "</li>"; }).join("") + "</ul>" +
      '<div class="rb-2nd">🛠 ' + CORE.esc(t("wRepairSecondRun")) + "</div>");
    pushLog(t("wRepairSecondRun"), "gold");
    return fetchJson(api("/api/captain/escalate"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        symptom: symptom,
        checks: checks,
        tries: state.failStreak,
        kind: "command-center",
        page: location.pathname,
        version: C.version || "",
        ua: navigator.userAgent
      })
    }).then(function (r) {
      if (!r.ok || !r.body || !r.body.ok) {
        pushLog(t("wRepairSecondFail"), "bad");
        repairBox('<b>' + CORE.esc(t("wRepairSecond")) + '</b><p class="bubble-err">' + CORE.esc(t("wRepairSecondFail")) + "</p>");
        return;
      }
      var id = r.body.id;
      pushLog(t("wRepairSecondOk", { id: id }), "gold");
      repairBox('<b>' + CORE.esc(t("wRepairFirst")) + " · " + CORE.esc(t("wRepairFailN", { n: failed.length })) + "</b>" +
        '<div class="rb-2nd">🛠 ' + CORE.esc(t("wRepairSecond")) + " · " + CORE.esc(t("wRepairTicket", { id: id })) +
        "<br>" + CORE.esc(t("wRepairSecondNote")) + "</div>");
      pollTicket(id);
    }).catch(function () {
      pushLog(t("wRepairSecondFail"), "bad");
    });
  }

  function pollTicket(id) {
    var tries = 0;
    var timer = setInterval(function () {
      tries += 1;
      if (tries > 30) { clearInterval(timer); return; }
      fetchJson(api("/api/captain/escalate/status?id=" + encodeURIComponent(id))).then(function (r) {
        if (!r.ok || !r.body || !r.body.ok) return;
        if (r.body.status === "done") {
          clearInterval(timer);
          pushLog(t("wRepairDone2") + (r.body.note ? " · " + r.body.note : ""), "ok");
          CORE.toast(t("wRepairDone2"), "ok");
          repairBox('<b>' + CORE.esc(t("wRepairDone2")) + "</b>" +
            (r.body.note ? '<div class="rb-2nd">' + CORE.esc(r.body.note) + "</div>" : ""));
          refresh();
        }
      }).catch(function () {});
    }, 20000);
  }

  function selfRepair() {
    if (state.repairing) return;
    state.repairing = true;
    var btn = $("selfRepair");
    if (btn) btn.disabled = true;
    firstPass().then(function (res) {
      state.lastRepair = Date.now();
      if (!res.ok) return escalate(res.checks, res.sec);
      CORE.toast(t("wRepairPass"), "ok");
    }).finally(function () {
      state.repairing = false;
      if (btn) btn.disabled = false;
    });
  }

  /* 24시간 자동 감시 — 60초마다 조용히 1차 진단, 두 번 연속 못 고치면 2차로 넘긴다 */
  function watchTick() {
    if (!state.watch || state.repairing) return;
    if (document.hidden) return;
    firstPass().then(function (res) {
      state.lastRepair = Date.now();
      if (!res.ok && state.failStreak >= 2) escalate(res.checks, res.sec);
    });
  }

  function bindWatch() {
    var b = $("repairAuto");
    if (!b) return;
    try { state.watch = localStorage.getItem(K_WATCH) !== "0"; } catch (e) {}
    paintWatch();
    b.addEventListener("click", function () {
      state.watch = !state.watch;
      try { localStorage.setItem(K_WATCH, state.watch ? "1" : "0"); } catch (e) {}
      paintWatch();
      pushLog(state.watch ? t("wWatchOnLog") : t("wWatchOffLog"), "gold");
    });
    setInterval(function () { if (state.watch) watchTick(); }, 60000);
  }

  function paintEvery() {
    var sel = $("cmdEvery");
    if (!sel) return;
    var cur = sel.value || "60";
    sel.innerHTML = EVERY.map(function (n) {
      return '<option value="' + n + '"' + (String(n) === String(cur) ? " selected" : "") + ">" + CORE.esc(t("wCmdEveryOpt", { n: n })) + "</option>";
    }).join("");
  }

  function paintWatch() {
    var b = $("repairAuto");
    if (!b) return;
    b.setAttribute("aria-pressed", state.watch ? "true" : "false");
    b.textContent = state.watch ? t("wWatchOn") : t("wWatchOff");
  }

  /* ── 초기화 ───────────────────────────────────────────── */
  function bind() {
    state.key = loopKey();
    var form = $("cmdForm");
    if (form) form.addEventListener("submit", function (e) { e.preventDefault(); registerJob(); });
    var p = $("cmdPlan");
    if (p) p.hidden = true;
    var pb = $("cmdPlanBtn");
    if (pb) pb.addEventListener("click", plan);
    var rb = $("cmdRunBtn");
    if (rb) rb.addEventListener("click", function (e) { e.preventDefault(); registerJob(); });
    var sr = $("selfRepair");
    if (sr) sr.addEventListener("click", selfRepair);
    paintEvery();
    bindWatch();
    setInterval(paintClock, 1000);
    paintClock();
    document.addEventListener("cpt:lang", function () {
      paintWatch();
      paintEvery();
      paintKpi();
      paintJobs();
      paintLog();
    });
    global.addEventListener("cpt:screen", function (e) {
      if (e.detail && e.detail.screen === "ops") refresh(true);
    });
    var ta = $("cmdInput");
    if (ta) ta.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); plan(); }
    });
    refresh();
    setInterval(function () { if (!document.hidden) refresh(); }, 12000);
    /* i18n 이 언어를 확정한 뒤에 그린다(첫 프레임이 영어로 남지 않게) */
    setTimeout(function () { paintEvery(); pushLog(t("wCmdLogReady"), "ok"); }, 320);
  }

  function init() {
    if (!$("panelOps")) return;
    bind();
  }

  global.CPT_CMD = {
    refresh: refresh,
    plan: plan,
    register: registerJob,
    repair: selfRepair,
    firstPass: firstPass,
    escalate: escalate,
    state: function () { return state; }
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
