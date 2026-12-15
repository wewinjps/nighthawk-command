/* 믿음 AI — 「🖥️ 브라우저 작업」 화면
 *
 * 하는 일: 사용자가 주소와 목표를 넣으면
 *   ① AI 가 '무엇을 어떤 순서로 할지' 계획(단계 목록)을 세우고
 *   ② 실행 서버(Render 무료·실제 크로미움)가 그 계획을 실제로 수행하고
 *   ③ 이 화면이 진행 상황·스크린샷·수집 데이터를 그대로 보여준다.
 *
 * 지켜야 할 선(법적 책임 0건 · 과장 0건)
 *   · 캡차·2차인증은 우회하지 않는다 → 실행기가 멈추고 '사람이 한 번 넘겨야 함'으로 보고한다.
 *   · 카드번호 입력·송금·이체 자동화는 하지 않는다.
 *   · 로그인 정보는 보내는 즉시 쓰이고 서버 메모리에서 지워진다(브라우저에 저장하지 않는다).
 *   · 막힌 것은 숨기지 않고 그대로 표시한다.
 */
(function (global) {
  "use strict";
  var C = global.CPT_CONFIG;
  var BASE = (C.browser && C.browser.base) || "https://captain-browser.onrender.com";
  var TOKEN = (C.browser && C.browser.token) || C.api.token;
  var COST = (C.credits && C.credits.browserRun) || 2;
  var TRIAL_PER_DAY = 3;
  var POLL_MS = 2500;
  var MAX_WAIT_MS = 240000;

  var state = {
    deviceId: "",
    taskId: "",
    timer: null,
    started: 0,
    polling: false,
    last: null,
    woke: 0
  };

  function $(id) { return document.getElementById(id); }
  function t(k, v) { return global.CPT_I18N ? global.CPT_I18N.t(k, v) : k; }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }
  function toast(msg, kind) {
    var el = $("toast");
    if (!el) return;
    el.textContent = msg || "";
    el.className = "toast show" + (kind ? " " + kind : "");
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(function () { el.className = "toast"; }, 4200);
  }

  /* ── 기기 식별·체험 하루 제한 ─────────────────────────────── */
  function deviceId() {
    if (state.deviceId) return state.deviceId;
    var k = "fth.bt.device.v1", v = "";
    try { v = localStorage.getItem(k) || ""; } catch (e) {}
    if (!v) {
      v = "d-" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
      try { localStorage.setItem(k, v); } catch (e) {}
    }
    state.deviceId = v;
    return v;
  }

  function paid() {
    try {
      var u = JSON.parse(localStorage.getItem(C.storage.unlocked) || "null");
      var p = JSON.parse(localStorage.getItem(C.storage.plan) || "null");
      return !!(u && (u.plan || u.unlock)) || !!(p && (p.plan || p.id));
    } catch (e) { return false; }
  }

  /* 유료 확인용 활성키(기기에만 있음). 서버는 해시를 공개 원장과 대조한다. */
  function licenseCode() {
    try { return localStorage.getItem("fth.license.v1") || ""; } catch (e) { return ""; }
  }

  function trialToday() {
    var k = "fth.bt.trial.v1";
    var today = new Date().toISOString().slice(0, 10);
    var rec = { day: today, n: 0 };
    try {
      var raw = JSON.parse(localStorage.getItem(k) || "null");
      if (raw && raw.day === today) rec = raw;
    } catch (e) {}
    return rec;
  }

  function bumpTrial() {
    var rec = trialToday();
    rec.n += 1;
    try { localStorage.setItem("fth.bt.trial.v1", JSON.stringify(rec)); } catch (e) {}
    return rec;
  }

  /* ── AI 계획(단계 목록) ─────────────────────────────────── */
  var PLAN_SYS = [
    "You are the planner of Faith AI's browser worker. Turn the user's goal into a short, safe action plan",
    "that a real Chromium browser will execute on the given starting URL.",
    "Reply with JSON only, exactly this shape: {\"steps\": [ {\"action\": \"...\", ...} ]}",
    "Allowed actions (use no others): goto{url}, click{selector|text}, fill{selector|label,value}, press{selector?,key},",
    "select{selector,value}, check{selector}, wait{ms}, wait_for{selector|text}, scroll{to:\"bottom\"|\"top\"|px},",
    "back, reload, extract{name,selector?,attr?}, extract_links{selector?}, extract_table{selector?},",
    "screenshot{name}, login{}, assert_text{text}.",
    "Rules:",
    "1) Start with goto to the starting URL (or a deeper URL you can infer from it).",
    "2) YOU CANNOT SEE THE PAGE, so never invent CSS selectors such as '#mw-content-text > div > p'.",
    "   Use visible text for clicking/filling ({\"action\":\"click\",\"text\":\"Search\"}, {\"action\":\"fill\",\"label\":\"Search\",\"value\":\"...\"}) and leave selector out of extract steps.",
    "3) For data collection use extract without a selector (the whole visible text is captured), extract_table when a table or a list is likely, and extract_links when the user asks for links.",
    "3b) If the user asks for a number of items (for example 5 or 10), you MUST pass the number in the step: {\"action\":\"extract_table\",\"limit\":10} and/or {\"action\":\"extract_links\",\"limit\":10}. Never return more items than asked.",
    "3c) When the goal mentions 제목·링크 (title and link) or prices/dates, finish with extract_table AND extract_links so every item keeps its real href.",
    "4) Include one screenshot step in the middle. Do not use wait_for with short generic words like a country name.",
    "5) If the goal needs the user's own account, put {\"action\":\"login\"} once right after the first goto. Never invent credentials.",
    "6) Never plan payment, card entry, money transfer, captcha solving, or sign-up for other people.",
    "7) At most 10 steps. Two wait{ms:800} steps are enough.",
    "8) Do not add commentary outside the JSON."
  ].join("\n");

  function parseSteps(text) {
    var s = String(text || "");
    var a = s.indexOf("{"), b = s.lastIndexOf("}");
    if (a < 0 || b <= a) return null;
    try {
      var obj = JSON.parse(s.slice(a, b + 1));
      if (!obj || !Array.isArray(obj.steps)) return null;
      var ok = obj.steps.filter(function (x) { return x && typeof x.action === "string"; });
      if (!ok.length) return null;
      return ok.slice(0, 12);
    } catch (e) { return null; }
  }

  function makePlan(url, goal, useLogin, done) {
    var ask = "Starting URL: " + url + "\nGoal: " + goal +
      (useLogin ? "\nThe user will provide their own account credentials, so include one login step." : "");
    global.CPT_API.chat({
      mode: "precise",
      maxTokens: 1200,
      messages: [
        { role: "system", content: PLAN_SYS },
        { role: "user", content: ask }
      ]
    }).then(function (r) {
      var steps = parseSteps(r.text);
      if (!steps) return done(null);
      if (useLogin && !steps.some(function (s) { return s.action === "login"; })) {
        steps.splice(1, 0, { action: "login" });
      }
      done(steps);
    }).catch(function () { done(null); });
  }

  /* ── 진행 상태 그리기 ───────────────────────────────────── */
  function setLine(text, kind) {
    var el = $("browserStatusLine");
    if (!el) return;
    el.textContent = text || "";
    el.className = "bt-status" + (kind ? " " + kind : "");
  }

  function renderSteps(list) {
    var box = $("browserSteps");
    if (!box) return;
    if (!list || !list.length) { box.innerHTML = ""; return; }
    box.innerHTML = list.map(function (s) {
      return '<li class="' + (s.ok ? "ok" : "bad") + '">' +
        '<span class="bt-i">' + (s.ok ? "✓" : "✕") + "</span>" +
        "<b>" + esc(s.action) + "</b> " + esc(s.target || "") +
        '<small>' + (s.ms ? (s.ms / 1000).toFixed(1) + "s" : "") + "</small>" +
        (s.detail ? '<small class="bt-d">' + esc(s.detail) + "</small>" : "") +
        "</li>";
    }).join("");
  }

  /* ── 수집 결과 → 표·링크 (브라우저 탭과 채팅이 같은 모양으로 쓴다) ─────
   * 서버(engine.py)가 보내는 표는 {"rows":[[칸…]], "hrefs":[[링크…]], "mode":"table|list"} 이다.
   * 예전 기록(문자열 행)도 그대로 읽는다.
   */
  function fmtCell(v) {
    var s = String(v == null ? "" : v);
    var m = s.match(/^D-(\d{1,3})$/);
    if (m) {                                  /* 위비티처럼 D-day 만 주는 곳은 실제 날짜를 옆에 붙인다 */
      var d = new Date(Date.now() + Number(m[1]) * 86400000);
      var p = function (n) { return ("0" + n).slice(-2); };
      return s + " (" + (d.getFullYear()) + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + ")";
    }
    return s;
  }

  function looksHeader(row) {
    if (!row || row.length < 2) return false;
    var filled = 0;
    for (var i = 0; i < row.length; i += 1) {
      var c = String(row[i] == null ? "" : row[i]);
      if (!c) return false;
      if (c.length > 40) return false;
      filled += 1;
    }
    return filled >= 2 && !/^\d{1,3}[.)]?$/.test(String(row[0] || ""));
  }

  function rowLink(row, hrefs) {
    if (!hrefs || !hrefs.length) return "";
    /* 제목처럼 긴 칸의 링크를 먼저 — HN 의 '댓글·투표' 링크를 기사 원문으로 착각하지 않게 */
    for (var i = 0; i < row.length; i += 1) {
      var t = String(row[i] == null ? "" : row[i]);
      if (hrefs[i] && t.length >= 10 && !/^\d{1,3}[.)]?$/.test(t)) return hrefs[i];
    }
    var best = "", len = -1;
    for (var k = 0; k < row.length; k += 1) {
      var h = hrefs[k];
      if (!h) continue;
      var l = String(row[k] || "").length;
      if (l > len) { len = l; best = h; }
    }
    if (!best) { for (var j = 0; j < hrefs.length; j += 1) if (hrefs[j]) return hrefs[j]; }
    return best;
  }

  function tableHtml(tb) {
    if (!tb) return "";
    var rows = tb.rows || tb;
    var hrefs = tb.hrefs || null;
    var legacy = rows.length && typeof rows[0] === "string";
    if (legacy) rows = rows.map(function (r) { return String(r).split(" | "); });
    if (!rows.length) return "";
    var head = (!legacy && looksHeader(rows[0])) ? rows[0] : null;
    var body = head ? rows.slice(1) : rows;
    var width = 0;
    rows.forEach(function (r) { width = Math.max(width, r.length); });
    var withLink = !!(hrefs && hrefs.length) && body.some(function (r, i) { return rowLink(r, (hrefs || [])[head ? i + 1 : i] || []); });

    var html = '<div class="tablewrap bt-tablewrap"><table class="bt-table">';
    if (head) {
      html += "<thead><tr>";
      head.forEach(function (c) { html += "<th>" + esc(fmtCell(c)) + "</th>"; });
      if (withLink) html += '<th class="bt-th-link">' + esc(t("browserColLink")) + "</th>";
      html += "</tr></thead>";
    }
    html += "<tbody>";
    body.forEach(function (r, i) {
      html += "<tr>";
      for (var k = 0; k < width; k += 1) {
        html += "<td>" + esc(fmtCell(r[k] === undefined ? "" : r[k])) + "</td>";
      }
      if (withLink) {
        var h = rowLink(r, (hrefs || [])[head ? i + 1 : i] || []);
        html += '<td class="bt-td-link">' + (h
          ? '<a href="' + esc(h) + '" target="_blank" rel="noopener">' + esc(t("browserColLink")) + " ↗</a>"
          : "") + "</td>";
      }
      html += "</tr>";
    });
    html += "</tbody></table></div>";
    var n = body.length, total = tb.total || rows.length;
    if (tb.truncated || total > n) {
      html += '<p class="bt-sub">' + esc(t("browserRowsMore", { n: n, t: total })) + "</p>";
    }
    return html;
  }

  function dataHtml(task) {
    if (!task) return "";
    var d = task.data || {}, html = "";
    if (task.final_url) {
      html += '<p class="bt-sub">' + esc(t("browserFinalUrl")) + ": " +
        '<a href="' + esc(task.final_url) + '" target="_blank" rel="noopener">' + esc(task.final_url.slice(0, 120)) + "</a></p>";
    }
    if (d.title) html += "<h4>" + esc(d.title) + "</h4>";
    var items = d.items || {};
    Object.keys(items).forEach(function (k) {
      var v = String(items[k] == null ? "" : items[k]);
      html += '<div class="bt-item"><b>' + esc(k) + "</b><span class=\"bt-val\">" + esc(v) + "</span></div>";
    });
    (d.tables || []).forEach(function (tb) { html += tableHtml(tb); });
    if (d.links && d.links.length) {
      var hasTable = (d.tables || []).some(function (tb) { return ((tb && tb.rows) || tb || []).length; });
      html += hasTable
        ? '<details class="bt-details"><summary>' + esc(t("browserLinksFull", { n: d.links.length })) + "</summary><ul class=\"bt-links\">"
        : '<p class="bt-sub"><b>' + esc(t("browserLinksFull", { n: d.links.length })) + "</b></p><ul class=\"bt-links\">";
      d.links.forEach(function (l) {
        html += '<li><a href="' + esc(l.h) + '" target="_blank" rel="noopener">' +
          esc((l.t || l.h).slice(0, 120)) + "</a> <small>" + esc(String(l.h).slice(0, 90)) + "</small></li>";
      });
      html += "</ul>" + (hasTable ? "</details>" : "");
    }
    if (d.text && !Object.keys(items).length && !(d.tables || []).length) {
      html += '<details class="bt-details"><summary>' + esc(t("browserShowAll")) + "</summary>" +
        '<p class="bt-text">' + esc(String(d.text)) + "</p></details>";
    } else if (d.text) {
      html += '<details class="bt-details"><summary>' + esc(t("browserShowAll")) + " (" + String(d.text).length + "자)</summary>" +
        '<p class="bt-text">' + esc(String(d.text)) + "</p></details>";
    }
    return html;
  }

  /* 기록(관제·내보내기)용 전문 — 잘리지 않게 표·링크를 모두 담는다 */
  function toText(task) {
    if (!task) return "";
    var d = task.data || {}, out = [];
    var title = (d.title || "").trim();
    out.push("### " + (title || "브라우저 작업 결과"));
    out.push("- 주소: " + (task.final_url || task.url || ""));
    out.push("- 상태: " + (task.status || "") + (task.elapsed_ms ? " · " + (task.elapsed_ms / 1000).toFixed(1) + "초" : ""));
    var items = d.items || {};
    Object.keys(items).forEach(function (k) { out.push("- " + k + ": " + String(items[k] == null ? "" : items[k])); });
    (d.tables || []).forEach(function (tb) {
      var rows = tb.rows || tb;
      if (!rows.length) return;
      if (typeof rows[0] === "string") rows = rows.map(function (r) { return String(r).split(" | "); });
      var hrefs = tb.hrefs || [];
      var head = looksHeader(rows[0]) ? rows[0] : null;
      var body = head ? rows.slice(1) : rows;
      var width = 0;
      rows.forEach(function (r) { width = Math.max(width, r.length); });
      out.push("");
      if (head) {
        var hd = head.slice();
        hd.push("링크");
        out.push("| " + hd.join(" | ") + " |");
        out.push("| " + hd.map(function () { return "---"; }).join(" | ") + " |");
      }
      body.forEach(function (r, i) {
        var cells = [];
        for (var k = 0; k < width; k += 1) cells.push(fmtCell(r[k] === undefined ? "" : r[k]).replace(/\|/g, "/"));
        cells.push(rowLink(r, (hrefs || [])[head ? i + 1 : i] || []));
        out.push("| " + cells.join(" | ") + " |");
      });
      if (tb.total && tb.total > body.length) out.push("\n(전체 " + tb.total + "건 중 " + body.length + "건)");
    });
    if (d.links && d.links.length) {
      out.push("");
      d.links.forEach(function (l) { out.push("- [" + String(l.t || l.h).replace(/\]/g, ")") + "](" + l.h + ")"); });
    }
    if (d.text && !Object.keys(items).length && !(d.tables || []).length) {
      out.push("");
      out.push(String(d.text));
    }
    if (task.notes && task.notes.length) {
      out.push("");
      task.notes.forEach(function (n) { out.push("> " + n); });
    }
    if (task.screenshots && task.screenshots.length) {
      out.push("");
      task.screenshots.forEach(function (s) { out.push("- 스샷: " + BASE + s.url); });
    }
    return out.join("\n");
  }

  function renderResult(task) {
    var empty = $("browserEmpty"), body = $("browserBody");
    if (empty) empty.hidden = !!task;
    if (body) body.hidden = !task;
    if (!task) return;
    state.last = task;

    var st = task.status;
    var label = st === "done" ? t("browserDone") : st === "blocked" ? t("browserBlocked")
      : st === "failed" ? t("browserFailed") : st === "cancelled" ? t("browserCancelled")
      : st === "queued" ? t("browserQueued") : t("browserRunning");
    var meta = $("browserMeta");
    if (meta) {
      meta.textContent = label + (task.elapsed_ms ? " · " + (task.elapsed_ms / 1000).toFixed(1) + "s" : "") +
        (task.progress && task.progress.total ? " · " + task.progress.done + "/" + task.progress.total : "");
    }
    renderSteps(task.steps);

    var blocked = $("browserBlockedBox");
    if (blocked) {
      if (task.blocked) {
        blocked.hidden = false;
        blocked.innerHTML = "<b>" + esc(t("browserBlockedTitle")) + "</b><p>" +
          esc(task.blocked.message || task.blocked.code) + "</p>" +
          '<p class="bt-sub">' + esc(t("browserBlockedHint")) + "</p>";
      } else { blocked.hidden = true; blocked.innerHTML = ""; }
    }

    var dataBox = $("browserData");
    if (dataBox) dataBox.innerHTML = dataHtml(task) + (task.notes && task.notes.length
      ? '<p class="bt-sub">' + task.notes.map(esc).join("<br>") + "</p>" : "");

    var shots = $("browserShots");
    if (shots) {
      shots.innerHTML = (task.screenshots || []).map(function (s) {
        return '<figure class="bt-shot"><a href="' + BASE + esc(s.url) + '" target="_blank" rel="noopener">' +
          '<img loading="lazy" src="' + BASE + esc(s.url) + '" alt="' + esc(s.name) + '"></a>' +
          "<figcaption>" + esc(s.name) + "</figcaption></figure>";
      }).join("");
    }
  }

  /* ── 작업 실행 ──────────────────────────────────────────── */
  function post(path, body) {
    return fetch(BASE + path, {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": "application/json", "X-Proxy-Token": TOKEN },
      body: JSON.stringify(body || {})
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        return { status: r.status, body: j };
      });
    });
  }

  function get(path) {
    return fetch(BASE + path, { cache: "no-store", headers: { "X-Proxy-Token": TOKEN } })
      .then(function (r) { return r.json().catch(function () { return {}; }); });
  }

  function wake() {
    var now = Date.now();
    if (now - state.woke < 120000) return;
    state.woke = now;
    fetch(BASE + "/health", { cache: "no-store", mode: "cors" }).catch(function () {});
  }

  function paintTrialRule() {
    var el = $("browserRule");
    if (!el) return;
    /* 요금제(5일 체험·크레딧 팩·Starter·Pro)와 상관없이 브라우저 작업 조건은 같다. */
    el.textContent = t("browserRuleTrial", { n: "", c: COST });
  }

  function stop() {
    if (!state.taskId) return;
    post("/api/browser/task/" + encodeURIComponent(state.taskId) + "/cancel", {});
    setLine(t("browserStopping"), "");
  }

  function poll() {
    if (!state.taskId || state.polling) return;
    state.polling = true;
    get("/api/browser/task/" + encodeURIComponent(state.taskId)).then(function (j) {
      state.polling = false;
      if (!j.ok) {
        if (j.error === "not_found") {
          setLine(t("browserLost"), "bad");
          finish();
        }
        return;
      }
      var task = j.task;
      if (task.status === "queued") {
        setLine(t("browserQueuedLine", { p: task.queue_position || 1 }));
      } else if (task.status === "running") {
        setLine(t("browserRunningLine", { d: (task.progress || {}).done || 0, t: (task.progress || {}).total || 0 }));
      }
      renderResult(task);
      if (["done", "failed", "blocked", "cancelled"].indexOf(task.status) >= 0) {
        finish(task);
        return;
      }
      if (Date.now() - state.started > MAX_WAIT_MS) {
        setLine(t("browserTimeout"), "bad");
        finish();
        return;
      }
      state.timer = setTimeout(poll, POLL_MS);
    }).catch(function () {
      state.polling = false;
      state.timer = setTimeout(poll, POLL_MS * 2);
    });
  }

  function finish(task) {
    if (state.timer) { clearTimeout(state.timer); state.timer = null; }
    if (global.CPT_JOBS && state.jobId) {
      var doneOk = !!(task && task.status === "done");
      global.CPT_JOBS.update(state.jobId, {
        status: doneOk ? "done" : "failed",
        note: task ? String(task.status || "") : "unknown",
        text: toText(task),
        sec: task && task.elapsed_ms ? task.elapsed_ms / 1000 : 0
      });
      state.jobId = null;
    }
    var btn = $("browserRunBtn");
    if (btn) { btn.disabled = false; btn.classList.remove("busy"); btn.querySelector(".run-label").textContent = t("run"); }
    var stopBtn = $("browserStopBtn");
    if (stopBtn) stopBtn.hidden = true;
    if (task) {
      setLine(task.status === "done" ? t("browserDoneLine", { s: ((task.elapsed_ms || 0) / 1000).toFixed(1) })
        : task.status === "blocked" ? t("browserBlocked") : t("browserFailed"),
        task.status === "done" ? "ok" : "bad");
      if (task.status !== "done") {
        global.CPT_CREDITS.refund(COST, "browser failed");
        toast(t("browserRefunded"), "info");
        paintCreditsUi();
      }
    }
    paintTrialRule();
  }

  function paintCreditsUi() {
    var el = $("creditCount");
    if (el && global.CPT_CREDITS) el.textContent = String(global.CPT_CREDITS.balance());
    var pill = $("creditPill");
    if (pill) pill.classList.remove("pulse");
  }

  function start() {
    if (state.timer) return;
    var urlEl = $("browserUrl"), goalEl = $("browserGoal");
    var url = (urlEl.value || "").trim();
    var goal = (goalEl.value || "").trim();
    if (!url) { toast(t("browserNeedUrl"), "warn"); urlEl.focus(); return; }
    if (!goal) { toast(t("browserNeedGoal"), "warn"); goalEl.focus(); return; }
    if (!/^https?:\/\//i.test(url)) { url = "https://" + url; urlEl.value = url; }

    var studio = global.CPT_STUDIO && global.CPT_STUDIO.settings ? global.CPT_STUDIO.settings() : null;
    if (studio && studio.browser === false) { toast(t("autoBrowserOff"), "warn"); return; }
    if (!global.CPT_CREDITS.unlimited() && global.CPT_CREDITS.leftRuns() <= 0) { toast(t("toastNoCredits"), "warn"); return; }
    if (!global.CPT_CREDITS.spend(COST)) {
      toast(t("toastNoCredits"), "warn");
      var p = $("pricing"); if (p) p.scrollIntoView({ behavior: "smooth" });
      return;
    }
    paintCreditsUi();
    if (global.CPT_JOBS) {
      var bj = global.CPT_JOBS.add({ kind: "browser", status: "running", instruction: url + " · " + goal });
      state.jobId = bj && bj.id;
    }

    var login = null;
    var luser = $("browserLoginUser"), lpass = $("browserLoginPass");
    if ($("browserLoginOn") && $("browserLoginOn").checked) {
      if (!luser.value.trim() || !lpass.value) { toast(t("browserNeedLogin"), "warn"); return; }
      login = { username: luser.value.trim(), password: lpass.value };
    }

    var btn = $("browserRunBtn");
    btn.disabled = true; btn.classList.add("busy");
    btn.querySelector(".run-label").textContent = t("browserPlanning");
    var stopBtn = $("browserStopBtn"); if (stopBtn) stopBtn.hidden = false;
    setLine(t("browserPlanning"), "");
    renderResult(null);

    makePlan(url, goal, !!login, function (steps) {
      var payload = { url: url, goal: goal, steps: steps || [], device_id: deviceId(),
                      locale: (document.documentElement.lang || "ko"),
                      plan: paid() ? "paid" : "trial", license: licenseCode() };
      if (login) payload.login = login;
      if (!steps) setLine(t("browserNoPlan"), "warn");
      post("/api/browser/task", payload).then(function (r) {
        if (lpass) lpass.value = "";
        if (r.status !== 200 || !r.body.ok) {
          finish();
          var why = (r.body && r.body.error) || ("HTTP " + r.status);
          if (why === "device_day") toast(t("browserTrialLimit"), "warn");
          else if (why === "ip_hour" || why === "ip_day") toast(t("browserRateLimit"), "warn");
          else toast(t("browserQueueFail") + " — " + why, "warn");
          global.CPT_CREDITS.refund(COST, "browser queue failed");
          paintCreditsUi();
          return;
        }
        if (!paid()) bumpTrial();
        paintTrialRule();
        state.taskId = r.body.task_id;
        state.started = Date.now();
        setLine(t("browserQueuedLine", { p: r.body.queue_position || 1 }), "");
        poll();
      }).catch(function () {
        if (lpass) lpass.value = "";
        finish();
        global.CPT_CREDITS.refund(COST, "browser net");
        paintCreditsUi();
        toast(t("browserOffline"), "warn");
      });
    });
  }

  /* ── 채팅에서 바로 부르는 실행 ────────────────────────────
   *  채팅창에서 "이 사이트 가서 최신 5건 가져와" 같은 요청이 오면
   *  "그 기능은 없다"고 끊지 않고 실제 실행기(captain-browser)로 그대로 돌린다.
   *  opts = {url, goal, limit, onStep(task), onDone(task), openTab}
   *  → Promise<{ok, task?, reason?}>
   */
  function withLimit(steps, limit) {
    if (!steps || !limit) return steps;
    var has = false;
    steps.forEach(function (s) {
      if (s.action === "extract_table" || s.action === "extract_links") {
        has = true;
        s.limit = limit;                     /* 사용자가 말한 건수를 우선한다 */
      }
    });
    if (!has && steps.length < 10) steps.push({ action: "extract_table", limit: limit });
    return steps;
  }

  function run(opts) {
    opts = opts || {};
    var url = String(opts.url || "").trim();
    var goal = String(opts.goal || "").trim();
    var limit = Math.max(0, Math.min(50, Number(opts.limit) || 0));
    if (!url) return Promise.resolve({ ok: false, reason: "url" });
    if (!/^https?:\/\//i.test(url)) url = "https://" + url;

    /* 화면의 입력칸도 같이 채운다 — 사용자가 이어서 고쳐 다시 돌릴 수 있게 */
    var uEl = $("browserUrl"), gEl = $("browserGoal");
    if (uEl) uEl.value = url;
    if (gEl) { gEl.value = goal; var n = $("browserChar"); if (n) n.textContent = String(goal.length); }
    wake();

    /* 에이전트창은 1회 = 1/30 크레딧으로 직접 청구한다 → 여기서는 차감하지 않는다(opts.noSpend) */
    var noSpend = !!opts.noSpend;
    if (!noSpend) {
      if (!global.CPT_CREDITS.unlimited() && global.CPT_CREDITS.leftRuns() <= 0) {
        return Promise.resolve({ ok: false, reason: "credits" });
      }
      if (!global.CPT_CREDITS.spend(COST)) return Promise.resolve({ ok: false, reason: "credits" });
      paintCreditsUi();
    }

    var jobId = null;
    if (global.CPT_JOBS) {
      var bj = global.CPT_JOBS.add({ kind: "browser", status: "running", instruction: url + " · " + goal });
      jobId = bj && bj.id;
    }
    setLine(t("browserPlanning"), "");
    renderResult(null);

    return new Promise(function (resolve) {
      var settled = false;
      function done(res) {
        if (settled) return;
        settled = true;
        resolve(res);
      }

      function pollTask(taskId) {
        get("/api/browser/task/" + encodeURIComponent(taskId)).then(function (j) {
          if (!j.ok) {
            if (j.error === "not_found") { if (opts.onStep) opts.onStep(null); return done({ ok: false, reason: "not_found" }); }
            setTimeout(function () { pollTask(taskId); }, 3000);
            return;
          }
          var task = j.task;
          renderResult(task);
          if (opts.onStep) opts.onStep(task);
          if (["done", "failed", "blocked", "cancelled"].indexOf(task.status) >= 0) {
            var ok = task.status === "done";
            if (global.CPT_JOBS && jobId) {
              global.CPT_JOBS.update(jobId, {
                status: ok ? "done" : "failed",
                note: String(task.status || ""),
                text: toText(task),
                sec: task.elapsed_ms ? task.elapsed_ms / 1000 : 0
              });
            }
            if (!ok) { global.CPT_CREDITS.refund(COST, "browser failed"); paintCreditsUi(); }
            setLine(ok ? t("browserDoneLine", { s: ((task.elapsed_ms || 0) / 1000).toFixed(1) }) : t("browserFailed"), ok ? "ok" : "bad");
            if (opts.onDone) opts.onDone(task);
            return done({ ok: ok, task: task, reason: task.status });
          }
          setTimeout(function () { pollTask(taskId); }, POLL_MS);
        }).catch(function () {
          setTimeout(function () { pollTask(taskId); }, POLL_MS * 2);
        });
      }

      makePlan(url, goal, false, function (steps) {
        var payload = {
          url: url, goal: goal, steps: withLimit(steps || [], limit) || [],
          device_id: deviceId(), locale: (document.documentElement.lang || "ko"),
          plan: paid() ? "paid" : "trial", license: licenseCode()
        };
        post("/api/browser/task", payload).then(function (r) {
          if (r.status !== 200 || !r.body.ok) {
            var why = (r.body && r.body.error) || ("HTTP " + r.status);
            global.CPT_CREDITS.refund(COST, "browser queue failed");
            paintCreditsUi();
            setLine(t("browserQueueFail") + " — " + why, "bad");
            return done({ ok: false, reason: why });
          }
          if (!paid()) bumpTrial();
          paintTrialRule();
          state.taskId = r.body.task_id;
          state.started = Date.now();
          setLine(t("browserQueuedLine", { p: r.body.queue_position || 1 }), "");
          pollTask(r.body.task_id);
        }).catch(function () {
          global.CPT_CREDITS.refund(COST, "browser net");
          paintCreditsUi();
          toast(t("browserOffline"), "warn");
          done({ ok: false, reason: "net" });
        });
      });
    });
  }

  function setupLogin() {
    var on = $("browserLoginOn"), box = $("browserLoginBox");
    if (!on || !box) return;
    var sync = function () { box.hidden = !on.checked; };
    on.addEventListener("change", sync);
    sync();
  }

  function init() {
    var btn = $("browserRunBtn");
    if (!btn) return;
    btn.addEventListener("click", start);
    var stopBtn = $("browserStopBtn");
    if (stopBtn) stopBtn.addEventListener("click", stop);
    var goalEl = $("browserGoal");
    if (goalEl) {
      goalEl.addEventListener("input", function () {
        var n = $("browserChar"); if (n) n.textContent = String(goalEl.value.length);
      });
    }
    var urlEl = $("browserUrl");
    if (urlEl) urlEl.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); if (goalEl) goalEl.focus(); }
    });
    setupLogin();
    paintTrialRule();
    // 언어를 바꾸면 JS로 그린 문구도 다시 그린다(HTML의 data-i18n 은 i18n 쪽에서 자동 처리)
    document.addEventListener("cpt:lang", function () {
      paintTrialRule();
      var m = $("browserMeta");
      if (m && state.last) renderResult(state.last);
    });
    // 이 화면이 보이면 실행기를 미리 깨운다(무료 플랜은 잠들어 있으면 첫 요청이 느리다)
    var sec = $("browser");
    if (sec && "IntersectionObserver" in global) {
      new IntersectionObserver(function (rows) {
        rows.forEach(function (r) { if (r.isIntersecting) wake(); });
      }, { threshold: 0.15 }).observe(sec);
    }
    document.addEventListener("cpt:sub", function (e) {
      if (e && e.detail && e.detail.sub === "browser") wake();
    });
    var link = document.querySelector('a[href="#browser"]');
    if (link) link.addEventListener("click", wake);
  }

  global.CPT_BROWSER = {
    init: init, start: start, run: run, stop: stop, wake: wake, render: renderResult,
    dataHtml: dataHtml, toText: toText, tableHtml: tableHtml, base: BASE
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
