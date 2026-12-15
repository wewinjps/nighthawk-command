/* 새벽 AI — 창 2 · 무인자동화 커맨드센터 (2026-12-16)
 *
 *  화면은 딱 둘이다: ① AI 에이전트(대화형 실행) ② 무인자동화 커맨드센터.
 *  · 상단 = 업무지시창 — 지시 → 실행 계획(AI) → 지시 등록 → ①번 에이전트가 실제 실행.
 *  · 하단 = 실시간 현황판 — 공개 실적 JSON(공장 data/*.json)만 읽는다. 없는 숫자는 '—'.
 *      오늘 게시·생산·회차·품질·사이트 가동·사람 손 대기 / 채널 발행 / 플랫폼별 게시 /
 *      최근 게시 / 엔진 상태 / 공장 자가수리 / 최근 로그 — 구색용 기능은 두지 않는다.
 *  · 1차 자가수리 — 앱 안에서 실제로 고치는 것만 한다(데이터 재적재·캐시 복구·스키마 대체·
 *      화면 재렌더·서비스워커 갱신·큐 손상 복구·기기 시계 점검).
 *  · 2차 심층 복구 — 앱이 공장(GitHub Actions)을 직접 켤 수는 없다. 진단서를 만들어
 *      공장 재가동 링크·복사·파일 저장·①번 에이전트 복구 지시로 넘긴다.
 *  · 저장키는 앱마다 분리한다(config.keys.cmd*) — 새벽/나이트 데이터가 섞이지 않게.
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var I = global.CPT_I18N;
  var CORE = global.CPT_CORE;
  var API = global.CPT_API;
  var MD = global.CPT_MD;
  var CFG = C.cmd || {};
  var K = C.storage || {};

  var $ = function (id) { return document.getElementById(id); };
  var t = function (k, v) { return I && I.t ? I.t(k, v) : k; };
  /* 사전에 없는 키는 한국어 기본값으로 — 화면에 키 이름이 그대로 나오지 않게 한다 */
  function tt(k, dflt, vars) {
    var v = t(k, vars);
    if (v && v !== k) return v;
    return String(dflt || "").replace(/\{(\w+)\}/g, function (_, n) {
      return vars && vars[n] !== undefined ? vars[n] : "";
    });
  }
  function esc(s) {
    if (CORE && CORE.esc) return CORE.esc(s);
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }

  var DATA_BASE = CFG.base || "";           /* "" = 같은 사이트(새벽) · 절대주소 = 나이트(captain-ai) */
  var FILES = ["pipeline-health.json", "results-ledger.json", "performance.json", "runs-status.json",
    "live-status.json", "engine-stats.json", "repair-room.json", "selfheal.json",
    "blocked-for-pickle.json", "reports-index.json"];
  var EXTRA = ["engine-log.json"];
  var REFRESH_MS = Math.max(15000, Number(CFG.refreshMs) || 60000);
  var STALE_MIN = Number(CFG.staleMin) || 120;
  var Q_MAX = Number(CFG.queueMax) || 40;

  var Q_KEY = K.cmdQueue || "dwn.cmd.queue.v1";
  var C_KEY = K.cmdCache || "dwn.cmd.cache.v1";
  var W_KEY = K.cmdWatch || "dwn.cmd.watch.v1";

  var state = {
    data: {},
    queue: [],
    plan: "",
    planText: "",
    busy: false,
    repairing: false,
    watch: true,
    timer: null,
    lastLoad: 0,
    failures: [],
    repairRows: [],
    evidence: ""
  };

  /* ── 저장소 ─────────────────────────────────────────── */
  function lsGet(k, dflt) {
    try { var v = global.localStorage.getItem(k); return v == null ? dflt : v; } catch (e) { return dflt; }
  }
  function lsSet(k, v) { try { global.localStorage.setItem(k, v); return true; } catch (e) { return false; } }
  function jparse(s, dflt) { try { var o = JSON.parse(s); return o == null ? dflt : o; } catch (e) { return dflt; } }

  function loadQueue() {
    var raw = lsGet(Q_KEY, "[]");
    var arr = jparse(raw, null);
    if (!Array.isArray(arr)) {
      /* 큐가 깨졌다 — 원본은 .bak 으로 남기고 빈 큐로 시작한다(1차 자가수리에서 보고) */
      lsSet(Q_KEY + ".bak", String(raw || "").slice(0, 20000));
      arr = [];
      state.queueBroken = true;
      lsSet(Q_KEY, "[]");
    }
    state.queue = arr.filter(function (q) { return q && q.id && q.text; }).slice(-Q_MAX);
    return state.queue;
  }
  function saveQueue() {
    try { global.localStorage.setItem(Q_KEY, JSON.stringify(state.queue.slice(-Q_MAX))); } catch (e) {}
  }
  function readCache() { return jparse(lsGet(C_KEY, "{}"), {}) || {}; }
  function writeCache(file, body) {
    try {
      var c = readCache();
      c[file] = { at: Date.now(), body: body };
      var keys = Object.keys(c);
      if (keys.length > 24) { keys.slice(0, keys.length - 24).forEach(function (k) { delete c[k]; }); }
      global.localStorage.setItem(C_KEY, JSON.stringify(c));
    } catch (e) {}
  }

  /* ── 작은 도우미 ─────────────────────────────────────── */
  function n(v) {
    if (v == null || v === "" || isNaN(Number(v))) return "—";
    return Number(v).toLocaleString("ko-KR");
  }
  function ago(iso) {
    var t0 = Date.parse(String(iso || ""));
    if (!t0) return "";
    var m = Math.round((Date.now() - t0) / 60000);
    if (m < 0) return tt("wAgoFuture", "시각 확인 필요");
    if (m < 1) return tt("wAgoNow", "방금");
    if (m < 60) return tt("wAgoMin", "{n}분 전", { n: m });
    var h = Math.floor(m / 60);
    if (h < 24) return tt("wAgoHour", "{n}시간 전", { n: h });
    return tt("wAgoDay", "{n}일 전", { n: Math.floor(h / 24) });
  }
  function hhmmss(d) {
    var p = function (x) { return ("0" + x).slice(-2); };
    return p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds());
  }
  function body(name) {
    var d = state.data[name];
    return d && d.ok && d.body && typeof d.body === "object" ? d.body : null;
  }
  function num(v) { return (v == null || isNaN(Number(v))) ? null : Number(v); }

  function toast(msg, kind) { if (CORE && CORE.toast) CORE.toast(msg, kind); }

  /* ── 데이터 ─────────────────────────────────────────── */
  function one(name, noStore) {
    var url = DATA_BASE + "data/" + name + "?t=" + Date.now();
    return fetch(url, { cache: "no-store", credentials: "omit", mode: "cors" })
      .then(function (r) {
        if (!r.ok) { var e = new Error("HTTP " + r.status); e.status = r.status; throw e; }
        return r.json();
      })
      .then(function (j) {
        if (!j || typeof j !== "object") throw new Error("bad json");
        state.data[name] = { ok: true, body: j, at: Date.now(), err: "" };
        writeCache(name, j);
        return true;
      })
      .catch(function (e) {
        var cache = readCache()[name];
        state.data[name] = {
          ok: false, body: cache && cache.body ? cache.body : null,
          cached: !!(cache && cache.body), cacheAt: cache ? cache.at : 0,
          at: Date.now(), err: String((e && e.message) || e || "fail")
        };
        return false;
      });
  }

  function loadAll(files) {
    var list = files || FILES;
    return Promise.all(list.map(function (f) { return one(f); })).then(function (flags) {
      state.failures = list.filter(function (_, i) { return !flags[i]; });
      state.lastLoad = Date.now();
      return flags;
    });
  }

  /* ── 현황판 그리기 ───────────────────────────────────── */
  function paintBoard() {
    if (!$("panelCmd")) return;
    var pipe = body("pipeline-health.json"), led = body("results-ledger.json"),
      perf = body("performance.json"), reps = body("reports-index.json"),
      live = body("live-status.json"), runs = body("runs-status.json"),
      eng = body("engine-stats.json"), rep = body("repair-room.json"),
      sh = body("selfheal.json"), blk = body("blocked-for-pickle.json"),
      log = body("engine-log.json");

    /* 머리 · 갱신 시각 */
    var upd = $("boardClock");
    if (upd) {
      var stamp = new Date(state.lastLoad || Date.now());
      upd.textContent = tt("wCmdUpdated", "갱신 {t}", { t: hhmmss(stamp) }) +
        (state.failures.length ? " · " + tt("wCmdPartial", "{n}개 파일 지연", { n: state.failures.length }) : "");
    }

    /* 경보 줄 — 파이프 정체 · 끊긴 채널 · 오래된 원장 */
    var alertBox = $("boardAlert");
    if (alertBox) {
      var alerts = [];
      if (pipe && pipe.alerts && pipe.alerts.length) {
        alerts.push(tt("wCmdPipeStall", "발행 파이프 정체 {n}건", { n: pipe.alerts.length }) + " — " +
          esc(String((pipe.alerts[0] || {}).key || "").slice(0, 40)));
      }
      var ledgerMeta = pipe && pipe.files && pipe.files.results_ledger;
      if (ledgerMeta && ledgerMeta.stale) {
        alerts.push(tt("wCmdLedgerStale", "실적 원장 갱신 지연 — {n}분째", { n: n(ledgerMeta.age_min) }));
      }
      if (live && live.summary && live.summary.down > 0) {
        alerts.push(tt("wCmdDown", "응답 없는 화면 {n}곳", { n: live.summary.down }) + " · " +
          esc((live.summary.down_names || []).join(", ")));
      }
      if (state.failures.length) {
        alerts.push(tt("wCmdFailFiles", "현황 파일 {n}개를 받지 못했습니다", { n: state.failures.length }));
      }
      if (alerts.length) {
        alertBox.hidden = false;
        alertBox.className = "alert-line";
        alertBox.innerHTML = "<span aria-hidden='true'>⚠</span><span>" + alerts.join("<br>") + "</span>";
      } else {
        alertBox.hidden = true;
        alertBox.innerHTML = "";
      }
    }

    /* KPI 6칸 */
    var todayPost = led ? num(led.today_count) : (ledgerMeta ? num(ledgerMeta.today_count) : null);
    var recent7 = led ? num(led.recent_count) : (ledgerMeta ? num(ledgerMeta.recent_count) : null);
    var perfToday = perf && perf.since_block && perf.since_block.today ? num(perf.since_block.today.total) : null;
    var perfTotal = perf && perf.total ? num(perf.total.total) : null;
    var day0 = reps && reps.days && reps.days[0] ? reps.days[0] : null;
    var rounds = day0 ? num(day0.runs) : null;
    var produced = day0 ? num(day0.produced) : null;
    var qPass = day0 ? num(day0.quality_pass) : null;
    var liveUp = live && live.summary ? num(live.summary.up) : null;
    var liveTotal = live && live.summary ? num(live.summary.total) : null;
    var liveMs = live && live.summary ? num(live.summary.avg_ms) : null;
    var waitN = blk ? num(blk.count) : (blk && blk.items ? blk.items.length : null);

    setKpi("kpiPost", n(todayPost), tt("wKpiPostSub", "최근 7일 {n}건", { n: n(recent7) }), "gold");
    setKpi("kpiProd", n(perfToday), tt("wKpiProdSub", "누적 {n}", { n: n(perfTotal) }), "");
    setKpi("kpiRounds", n(rounds), tt("wKpiRoundsSub", "생산 {n}건", { n: n(produced) }), "");
    setKpi("kpiQuality", n(qPass), tt("wKpiQualitySub", "품질 기준 통과"), "mint");
    setKpi("kpiSites", (liveUp == null ? "—" : liveUp + "/" + n(liveTotal)),
      tt("wKpiSitesSub", "평균 {ms}ms", { ms: n(liveMs) }), "");
    setKpi("kpiWait", n(waitN), tt("wKpiWaitSub", "사람이 확인할 건"), waitN ? "bad" : "");

    /* 오늘 회차 진행 */
    var bar = $("runBar"), txt = $("runText"), link = $("runLink");
    var ov = runs && runs.overall ? runs.overall : null;
    if (bar) bar.style.width = (ov ? Math.max(0, Math.min(100, Number(ov.percent) || 0)) : 0) + "%";
    if (txt) {
      txt.innerHTML = ov
        ? "<span class='state'>" + esc(ov.state || "") + "</span>" +
          "<span class='meta'> · " + tt("wCmdDone", "완료 {d}/{t}", { d: n(ov.done), t: n(ov.target) }) +
          " · " + tt("wCmdTracks", "트랙 {d}/{t}", { d: n(ov.tracks_done), t: n(ov.tracks_total) }) +
          " · " + tt("wCmdQualityScore", "품질 {q}", { q: n(ov.quality) }) +
          (runs.run && runs.run.id ? " · #" + esc(String(runs.run.id).slice(-6)) : "") + "</span>"
        : "<span class='meta'>" + tt("wCmdNoRun", "회차 정보를 아직 받지 못했습니다") + "</span>";
    }
    if (link) {
      if (runs && runs.run && runs.run.url) { link.href = runs.run.url; link.hidden = false; }
      else { link.hidden = true; link.removeAttribute("href"); }
    }

    /* 채널 */
    var chBox = $("blkChannels");
    if (chBox) {
      var ext = pipe && pipe.external ? pipe.external : null;
      var rows = [];
      if (ext) {
        rows.push(rowLine(tt("wCmdChReady", "바로 발행되는 채널"),
          n(ext.ready_count) + "/" + n(ext.total_channels), (ext.ready_count || 0) > 0 ? "ok" : "warn"));
        rows.push(rowLine(tt("wCmdChSent", "오늘 발행"), n(ext.sent_today_total), (ext.sent_today_total || 0) > 0 ? "ok" : "warn"));
        rows.push(rowLine(tt("wCmdChList", "채널"), esc((ext.ready_channels || []).join(" · ")), "", true));
      }
      if (live && live.summary) {
        rows.push(rowLine(tt("wCmdSites", "화면 점검"),
          n(live.summary.up) + "/" + n(live.summary.total),
          live.summary.down > 0 ? "warn" : "ok"));
        if (live.summary.down_names && live.summary.down_names.length) {
          rows.push(rowLine(tt("wCmdDownNames", "응답 없음"), esc(live.summary.down_names.join(" · ")), "bad"));
        }
      }
      chBox.innerHTML = rows.join("") || emptyLine();
    }

    /* 플랫폼별 게시 */
    var pBox = $("blkPlatforms");
    if (pBox) {
      var bp = led && led.by_platform ? led.by_platform : (ledgerMeta && ledgerMeta.by_platform ? ledgerMeta.by_platform : null);
      if (bp) {
        var pairs = Object.keys(bp).map(function (k) { return [k, Number(bp[k]) || 0]; })
          .sort(function (a, b) { return b[1] - a[1]; });
        var max = pairs.length ? pairs[0][1] : 1;
        var total = pairs.reduce(function (s, p) { return s + p[1]; }, 0);
        pBox.innerHTML =
          "<div class='pbars'>" + pairs.slice(0, 8).map(function (p) {
            return "<div class='pbar'><em title='" + esc(p[0]) + "'>" + esc(p[0]) + "</em>" +
              "<span class='track'><i style='width:" + Math.max(4, Math.round(p[1] / (max || 1) * 100)) + "%'></i></span>" +
              "<b>" + n(p[1]) + "</b></div>";
          }).join("") + "</div>" +
          "<p class='cmd-note'>" + tt("wCmdPlatNote", "최근 7일 실제 게시 {n}건 · 플랫폼 {p}곳", { n: n(total), p: pairs.length }) + "</p>";
      } else {
        pBox.innerHTML = emptyLine();
      }
    }

    /* 최근 게시 */
    var rBox = $("blkRecent");
    if (rBox) {
      var items = led && led.items_today ? led.items_today.slice(0, 5) : [];
      rBox.innerHTML = items.length ? items.map(function (it) {
        return "<div class='row'><span class='tag'>" + esc(it.platform || "") + "</span>" +
          (it.url
            ? "<a class='t' href='" + esc(it.url) + "' target='_blank' rel='noopener noreferrer'>" + esc(it.title || it.kind || "") + "</a>"
            : "<span class='t'>" + esc(it.title || it.kind || "") + "</span>") +
          "<span class='tag " + (it.status && String(it.status).indexOf("완료") >= 0 ? "ok" : "") + "'>" + esc(it.status || "") + "</span></div>";
      }).join("") : emptyLine();
    }

    /* 엔진 */
    var eBox = $("blkEngines");
    if (eBox) {
      var rows2 = [];
      if (eng) {
        var names = Object.keys(eng);
        var now = Date.now(), okRecent = 0, isolated = 0, totalOk = 0, totalFail = 0;
        names.forEach(function (k) {
          var e = eng[k] || {};
          totalOk += Number(e.ok) || 0;
          totalFail += Number(e.fail) || 0;
          if (e.resolved) isolated++;
          var lastOk = Date.parse(String(e.last_ok_at || ""));
          if (lastOk && now - lastOk < 2 * 3600000) okRecent++;
        });
        rows2.push(rowLine(tt("wCmdEngines", "무료 엔진"), n(names.length) + tt("wCmdEnginesUnit", "종"), ""));
        rows2.push(rowLine(tt("wCmdEnginesLive", "2시간 내 성공"), n(okRecent) + " / " + n(names.length),
          okRecent > 0 ? "ok" : "warn"));
        rows2.push(rowLine(tt("wCmdEnginesQuarantine", "한도 소진 격리"), n(isolated), isolated > 3 ? "warn" : ""));
        var rate = (totalOk + totalFail) > 0 ? Math.round(totalOk / (totalOk + totalFail) * 100) : null;
        rows2.push(rowLine(tt("wCmdEnginesRate", "호출 성공률"), rate == null ? "—" : rate + "%", ""));
      }
      if (log && log.items) {
        var recent = log.items.slice(-4).reverse();
        log && (state.lastLog = recent);
      }
      eBox.innerHTML = rows2.join("") || emptyLine();
    }

    /* 공장 자가수리 */
    var sBox = $("blkSelfheal");
    if (sBox) {
      var rows3 = [];
      if (rep && rep.health) {
        rows3.push(rowLine(tt("wCmdFactoryHealth", "공장 건강"),
          rep.health.ok ? tt("wCmdOk", "정상") : tt("wCmdNeedFix", "점검 필요"),
          rep.health.ok ? "ok" : "bad"));
        rows3.push(rowLine(tt("wCmdOpenIssues", "열린 문제"), n(rep.health.open_issues),
          (rep.health.open_issues || 0) > 0 ? "warn" : "ok"));
      }
      if (rep && rep.tiers && rep.tiers.t1) {
        rows3.push(rowLine(tt("wCmdTier1", "1차(시스템 자동)"),
          tt("wCmdFixed", "고침 {n}", { n: n((rep.tiers.t1.fixed || []).length) }) + " · " +
          tt("wCmdLeft", "남음 {n}", { n: n(rep.tiers.t1.open) }), "", true));
      }
      if (rep && rep.tiers && rep.tiers.t3 && rep.tiers.t3.queue) {
        rows3.push(rowLine(tt("wCmdTier3", "사람 손 대기"),
          n((rep.tiers.t3.queue || []).length), (rep.tiers.t3.queue || []).length ? "warn" : "ok"));
      }
      if (sh && sh.stats && sh.stats.last_run) {
        var lr = sh.stats.last_run;
        rows3.push(rowLine(tt("wCmdSelfhealLast", "최근 자동 교체"),
          n(lr.replaced) + " · " + tt("wCmdRejected", "폐기 {n}", { n: n(lr.rejected) }) + " · " + esc(ago(lr.at)), ""));
      }
      sBox.innerHTML = rows3.join("") || emptyLine();
    }

    /* 최근 로그 */
    var lBox = $("boardLog");
    if (lBox) {
      var lines = [];
      if (log && log.items) {
        lines = log.items.slice(-8).map(function (it) {
          return "<div class='" + (it.ok ? "ok" : "bad") + "'><span class='at'>" +
            esc(String(it.at || "").slice(11, 19)) + "</span>" + esc(it.engine || "") + " · " +
            esc(String(it.ok ? "OK" : (it.err || "fail")).slice(0, 90)) + "</div>";
        });
      }
      if (!lines.length && !log) {
        lines = ["<div><span class='at'>—</span>" + esc(tt("wCmdNoLog", "로그를 아직 받지 못했습니다")) + "</div>"];
      }
      lBox.innerHTML = lines.join("");
    }

    paintQueue();
    paintWatch();
  }

  function setKpi(id, value, sub, cls) {
    var cell = $(id);
    if (!cell) return;
    cell.className = "kpi-cell" + (cls ? " " + cls : "");
    var b = cell.querySelector("b"), s = cell.querySelector("small");
    if (b) b.textContent = value;
    if (s) s.textContent = sub || "";
  }
  function rowLine(label, value, cls, plain) {
    var right = cls
      ? "<span class='tag " + cls + "'>" + value + "</span>"
      : "<span class='v" + (plain ? " wide" : "") + "'>" + value + "</span>";
    return "<div class='row'><span class='t'>" + label + "</span>" + right + "</div>";
  }
  function emptyLine() {
    return "<div class='q-empty'>" + esc(tt("wCmdNoData", "아직 받은 값이 없습니다 — 새로고침을 눌러 주세요")) + "</div>";
  }

  /* ── 지시 큐 ─────────────────────────────────────────── */
  function paintQueue() {
    var box = $("cmdQueue"), cnt = $("cmdQueueCount");
    if (!box) return;
    if (cnt) cnt.textContent = state.queue.length ? "(" + state.queue.length + ")" : "";
    if (!state.queue.length) {
      box.innerHTML = "<div class='q-empty'>" + esc(tt("wCmdQueueEmpty",
        "등록한 지시가 없습니다. 위 지시창에 적고 [지시 등록]을 누르면 여기에 쌓입니다.")) + "</div>";
      return;
    }
    box.innerHTML = state.queue.slice().reverse().map(function (q) {
      var st = q.status || "pending";
      var tagCls = st === "done" ? "ok" : (st === "failed" ? "bad" : (st === "sent" ? "warn" : ""));
      var stTxt = st === "done" ? tt("wCmdStDone", "완료") :
        st === "failed" ? tt("wCmdStFail", "실패") :
          st === "sent" ? tt("wCmdStSent", "에이전트 실행 중") : tt("wCmdStWait", "대기");
      return "<div class='q-item' data-id='" + esc(q.id) + "'>" +
        "<div class='q-body'><div class='q-text'>" + esc(String(q.text).slice(0, 400)) + "</div>" +
        "<div class='q-meta'><span class='tag " + tagCls + "'>" + esc(stTxt) + "</span>" +
        "<span>" + esc(ago(new Date(q.at).toISOString())) + "</span>" +
        (q.result ? "<span>· " + esc(String(q.result).slice(0, 120)) + "</span>" : "") + "</div></div>" +
        "<div class='q-acts'>" +
        "<button class='cmd-btn' type='button' data-q='run'>▶ " + esc(tt("wCmdQRun", "실행")) + "</button>" +
        "<button class='cmd-btn' type='button' data-q='copy'>" + esc(tt("wCmdQCopy", "복사")) + "</button>" +
        "<button class='cmd-btn' type='button' data-q='del'>" + esc(tt("wCmdQDel", "삭제")) + "</button>" +
        "</div></div>";
    }).join("");
  }

  function addQueue(text) {
    var q = { id: "q" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), at: Date.now(), text: text, status: "pending" };
    state.queue.push(q);
    if (state.queue.length > Q_MAX) state.queue = state.queue.slice(-Q_MAX);
    saveQueue();
    paintQueue();
    return q;
  }

  /* ①번 에이전트로 실행 넘기기 — 실제 실행은 그 창이 한다 */
  function handToAgent(text, q) {
    if (!global.CPT_AGENT || !global.CPT_SCREENS) { toast(tt("wCmdAgentMissing", "에이전트 창을 찾지 못했습니다"), "warn"); return; }
    if (q) { q.status = "sent"; q.at = Date.now(); saveQueue(); paintQueue(); watchAgent(q); }
    try { global.CPT_SCREENS.go("agent", { focus: true, instant: true }); } catch (e) {}
    setTimeout(function () {
      try { global.CPT_AGENT.fill(text); global.CPT_AGENT.send(); } catch (e) {}
    }, 200);
  }

  /* 실행 결과를 큐에 되돌려 적는다(에이전트 대화의 마지막 답변을 읽는다) */
  function watchAgent(q) {
    var start = Date.now();
    var before = (global.CPT_AGENT.messages ? global.CPT_AGENT.messages().length : 0);
    var timer = setInterval(function () {
      var msgs = global.CPT_AGENT && global.CPT_AGENT.messages ? global.CPT_AGENT.messages() : [];
      var last = msgs.length ? msgs[msgs.length - 1] : null;
      var grew = msgs.length > before;
      if (grew && last && last.role === "ai" && !last.thinking) {
        clearInterval(timer);
        q.status = last.error ? "failed" : "done";
        q.result = String(last.error || last.text || "").replace(/\s+/g, " ").slice(0, 160);
        saveQueue(); paintQueue();
        return;
      }
      if (Date.now() - start > 180000) { clearInterval(timer); }
    }, 1800);
  }

  /* ── 계획 ───────────────────────────────────────────── */
  function planSystem() {
    var pipe = body("pipeline-health.json"), led = body("results-ledger.json"),
      perf = body("performance.json"), live = body("live-status.json");
    var facts = [];
    if (led) facts.push("오늘 외부 게시 " + n(led.today_count) + "건, 최근 7일 " + n(led.recent_count) + "건");
    if (perf && perf.since_block && perf.since_block.today) facts.push("오늘 생산 " + n(perf.since_block.today.total) + "건");
    if (pipe && pipe.external) facts.push("바로 발행되는 채널 " + n(pipe.external.ready_count) + "/" + n(pipe.external.total_channels) + ", 오늘 발행 " + n(pipe.external.sent_today_total) + "건");
    if (live && live.summary) facts.push("화면 " + n(live.summary.up) + "/" + n(live.summary.total) + " 정상");
    return [
      "당신은 무인자동화 커맨드센터의 실행 설계자입니다. 사용자의 지시를 '지금 이 앱에서 바로 돌릴 수 있는 실행 계획'으로 바꿉니다.",
      "지금 공장의 실제 상태: " + (facts.join(" · ") || "확인된 수치 없음"),
      "이 앱이 실제로 할 수 있는 일: ① 1번 AI 에이전트에게 넘겨 실제 실행(자료 조사·문서·표 작성) ② 공장이 남긴 기록 확인 ③ 공장 재가동 요청(사람이 한 번 누름).",
      "규칙:",
      "1) 3~5단계. 각 단계는 '무엇을 해서 → 무엇을 남기는지' 한 줄.",
      "2) 없는 도구·서버·폴더·파일 이름을 지어내지 않습니다. 결과물은 표·문서·파일 수준으로만 적습니다.",
      "3) 로그인·결제·서명·전화는 '사람 확인'으로 표시합니다.",
      "4) 확인하지 못한 수치·마감·보수는 쓰지 말고 '확인 필요'라고 적습니다.",
      "5) 인사말·머리글 없이 1번 줄부터 단계로 시작합니다. 마지막 두 줄은 '결과물:' 과 '확인 필요:'. 전체 12줄 이내. 사용자의 언어로."
    ].join("\n");
  }

  function localPlan(text) {
    return [
      "1. 지시 확인 — \"" + String(text).slice(0, 60) + "\"의 대상·기한·결과물 형식을 확정합니다.",
      "2. 자료 수집 — 공장의 공개 실적(오늘 게시 " + n(body("results-ledger.json") ? body("results-ledger.json").today_count : null) +
        "건)과 채널 상태를 기준으로 겹치지 않는 각도를 고릅니다.",
      "3. 실행 — ①번 AI 에이전트가 실제 브라우저·자료 조사로 처리합니다.",
      "4. 결과물 — 표·문서·파일로 남기고 이 기기에 저장합니다.",
      "5. 보고 — 끝난 것·남은 것·사람이 확인할 것을 한 줄씩 적습니다.",
      "결과물: 실행 결과 문서 1건",
      "확인 필요: 지시의 범위가 넓으면 첫 단계에서 한 번 좁혀 확인합니다."
    ].join("\n");
  }

  /* 모델이 붙이는 '이렇게 진행해서 결과를 내겠습니다' 같은 머리글 한 줄을 걷어낸다 */
  function cleanPlan(s) {
    var lines = String(s || "").split("\n");
    if (lines.length > 1) {
      var raw = lines[0];
      var first = raw.replace(/^[#>*\s\-•]+/, "").replace(/\*+/g, "").trim();
      if (first && !/^[0-9①-⑤]/.test(first) &&
        /(이렇게|다음과|아래와|진행해서|진행하겠|계획입니다|정리하겠습니다)/.test(first)) lines.shift();
    }
    return lines.join("\n").trim();
  }

  function paintPlan(text, opts) {
    var box = $("cmdPlan");
    if (!box) return;
    text = cleanPlan(text);
    box.hidden = false;
    var html = MD ? MD.render(text) : "<p>" + esc(text) + "</p>";
    box.innerHTML = "<h4>" + esc(tt("wCmdPlanTitle2", "실행 계획")) + "</h4>" +
      "<div class='body'>" + html + "</div>" +
      "<div class='foot'>" +
      "<button class='cmd-btn primary' type='button' id='cmdRun'>▶ " + esc(tt("wCmdRunNow", "지금 실행(에이전트)")) + "</button>" +
      "<button class='cmd-btn' type='button' id='cmdReg'>" + esc(tt("wCmdRegister", "지시 등록")) + "</button>" +
      "<button class='cmd-btn' type='button' id='cmdCopyPlan'>" + esc(tt("wCmdCopy", "지시서 복사")) + "</button>" +
      "<span class='note'>" + esc((opts && opts.note) || "") + "</span></div>";
    bindPlanButtons();
  }

  function bindPlanButtons() {
    var run = $("cmdRun"), reg = $("cmdReg"), cp = $("cmdCopyPlan");
    if (run) run.addEventListener("click", function () {
      var text = ($("cmdInput") && $("cmdInput").value || "").trim();
      if (!text) { toast(tt("wCmdNeedText", "지시할 내용을 먼저 적어 주세요"), "warn"); return; }
      var q = addQueue(text);
      handToAgent(text, q);
    });
    if (reg) reg.addEventListener("click", function () {
      var text = ($("cmdInput") && $("cmdInput").value || "").trim();
      if (!text) { toast(tt("wCmdNeedText", "지시할 내용을 먼저 적어 주세요"), "warn"); return; }
      addQueue(text);
      toast(tt("wCmdRegistered", "지시를 등록했습니다 — 아래 지시 큐에서 실행할 수 있습니다"), "ok");
    });
    if (cp) cp.addEventListener("click", function () {
      var text = ($("cmdInput") && $("cmdInput").value || "").trim();
      if (!state.planText) state.planText = text;
      copyText(text);
    });
  }

  function copyText(s) {
    if (CORE && CORE.copyText) return CORE.copyText(s);
    try { global.navigator.clipboard.writeText(s); } catch (e) {}
  }

  function makePlan() {
    var ta = $("cmdInput");
    var text = (ta && ta.value || "").trim();
    if (text.length < 4) { toast(tt("wCmdNeedText", "지시할 내용을 먼저 적어 주세요"), "warn"); if (ta) ta.focus(); return; }
    if (state.busy) return;
    state.busy = true;
    var btn = $("cmdPlanBtn");
    if (btn) { btn.disabled = true; btn.textContent = tt("wCmdPlanning", "계획 세우는 중…"); }
    paintPlan("### " + tt("wCmdPlanning", "계획 세우는 중…"));

    var done = function (plan, note) {
      state.busy = false;
      if (btn) { btn.disabled = false; btn.textContent = tt("wCmdPlanBtn", "계획 세우기"); }
      state.planText = plan;
      paintPlan(plan, { note: note || "" });
    };

    if (!API || !API.chat) { done(localPlan(text), tt("wCmdLocalPlan", "AI 계획을 쓰지 못해 기본 계획으로 채웠습니다")); return; }
    API.chat({
      mode: "fast", maxTokens: 700, temperature: 0.4, timeoutMs: 60000,
      messages: [
        { role: "system", content: planSystem() },
        { role: "user", content: text.slice(0, 2000) }
      ]
    }).then(function (r) {
      var out = cleanPlan(String((r && r.text) || ""));
      done(out || localPlan(text), out ? "" : tt("wCmdLocalPlan", "AI 계획을 쓰지 못해 기본 계획으로 채웠습니다"));
    }).catch(function () {
      done(localPlan(text), tt("wCmdLocalPlan", "AI 계획을 쓰지 못해 기본 계획으로 채웠습니다"));
    });
  }

  /* ── 1차 자가수리 ────────────────────────────────────── */
  function paintRepair(rows, summary) {
    var box = $("repairOut");
    if (!box) return;
    box.hidden = false;
    var icon = function (s) { return s === "fixed" ? "✅" : (s === "fail" ? "⛔" : "·"); };
    box.innerHTML = (summary ? "<div class='rep-row fixed'><span class='dot'>🔧</span><span><b>" + esc(summary) + "</b></span></div>" : "") +
      rows.map(function (r) {
        return "<div class='rep-row " + r.state + "'><span class='dot'>" + icon(r.state) + "</span>" +
          "<span>" + esc(r.name) + (r.detail ? " <span class='d'>— " + esc(r.detail) + "</span>" : "") + "</span></div>";
      }).join("");
  }

  async function repair1() {
    if (state.repairing) return;
    state.repairing = true;
    var t0 = Date.now();
    var rows = [];
    var push = function (name, st, detail) { rows.push({ name: name, state: st, detail: detail || "" }); paintRepair(rows); };
    var btn = $("cmdRepair1");
    if (btn) { btn.disabled = true; btn.textContent = tt("wCmdRepairing", "고치는 중…"); }
    push(tt("wR1Start", "1차 자가수리 시작"), "fixed", hhmmss(new Date()));

    /* 1) 공개 실적 다시 받기(캐시 무시) */
    var beforeFail = state.failures.slice();
    await loadAll(FILES);
    var fails = state.failures.slice();
    push(tt("wR1Refetch", "현황 데이터 다시 받기"),
      fails.length ? "skip" : "fixed",
      fails.length ? tt("wR1RefetchFail", "{n}개 실패: {f}", { n: fails.length, f: fails.join(", ") }) : tt("wR1All", "{n}개 모두 정상", { n: FILES.length }));

    /* 2) 실패한 파일은 기기에 남은 스냅샷으로 복구 */
    var restored = 0;
    fails.forEach(function (f) {
      var d = state.data[f];
      if (d && d.cached) { restored++; push(tt("wR1Cache", "{f} 기기 저장본으로 복구", { f: f }), "fixed", ago(new Date(d.cacheAt).toISOString())); }
    });
    if (fails.length && !restored) push(tt("wR1NoCache", "기기 저장본도 없습니다"), "fail", fails.join(", "));

    /* 3) 스키마 점검 — 필수 값이 없으면 다른 파일로 대체 */
    var pipe = body("pipeline-health.json");
    var led = body("results-ledger.json");
    if (led && led.today_count == null && pipe && pipe.files && pipe.files.results_ledger) {
      push(tt("wR1Schema", "실적 원장 형식이 달라 파이프 기록으로 대체"), "fixed", "pipeline-health.files.results_ledger");
    }
    var reps = body("reports-index.json");
    if (reps && !Array.isArray(reps.days)) push(tt("wR1Reports", "일별 기록 형식 이상 — 회차 칸을 비웁니다"), "skip", "");

    /* 4) 신선도 — 오래된 파일은 표시하고 강제로 다시 받는다 */
    var staleList = [];
    ["results-ledger.json", "publish-adapters.json"].forEach(function () {});
    if (pipe && pipe.files) {
      Object.keys(pipe.files).forEach(function (k) {
        var meta = pipe.files[k] || {};
        if (meta.stale) staleList.push(k + "(" + n(meta.age_min) + "분)");
      });
    }
    if (staleList.length) {
      await loadAll(["results-ledger.json", "runs-status.json"]);
      push(tt("wR1Stale", "공장 기록 갱신 지연"), "fail",
        tt("wR1StaleDetail", "{f} — 공장 회차가 돌면 풀립니다(2차 복구로 요청)", { f: staleList.join(", ") }));
    } else {
      push(tt("wR1Fresh", "기록 신선도 정상"), "fixed", "");
    }

    /* 5) 화면 다시 그리기 */
    try { paintBoard(); push(tt("wR1Repaint", "현황판 다시 그리기"), "fixed", ""); }
    catch (e) { push(tt("wR1RepaintFail", "현황판 다시 그리기 실패"), "fail", String(e && e.message || e)); }

    /* 6) 서비스워커(설치본) 갱신 */
    try {
      if (global.navigator.serviceWorker && global.navigator.serviceWorker.getRegistration) {
        var reg = await global.navigator.serviceWorker.getRegistration();
        if (reg && reg.update) { await reg.update(); push(tt("wR1SW", "설치본 화면 새로 고침 요청"), "fixed", ""); }
        else push(tt("wR1SWNone", "설치본으로 열지 않아 건너뜀"), "skip", "");
      }
    } catch (e) { push(tt("wR1SWFail", "설치본 갱신 요청 실패"), "skip", String(e && e.message || e)); }

    /* 7) 지시 큐 손상 복구 */
    if (state.queueBroken) {
      state.queueBroken = false;
      push(tt("wR1Queue", "지시 큐 손상 — 원본을 .bak 으로 남기고 새로 시작"), "fixed", Q_KEY + ".bak");
    } else {
      push(tt("wR1QueueOk", "지시 큐 정상"), "fixed", tt("wR1QueueN", "{n}건", { n: state.queue.length }));
    }

    /* 8) 기기 저장소 · 시계 */
    var probe = "dwn.cmd.probe." + Date.now();
    var storable = lsSet(probe, "1");
    try { global.localStorage.removeItem(probe); } catch (e) {}
    push(tt("wR1Storage", "기기 저장소 쓰기"), storable ? "fixed" : "fail", storable ? "" : tt("wR1StorageFail", "저장이 막혀 있습니다(시크릿 모드 의심)"));

    var newest = 0;
    FILES.forEach(function (f) {
      var d = state.data[f];
      if (!d || !d.body) return;
      var at = Date.parse(String(d.body.updated_at || d.body.generated_at || ""));
      if (at > newest) newest = at;
    });
    if (newest && newest - Date.now() > 10 * 60000) {
      push(tt("wR1Clock", "기기 시계가 기록보다 느립니다"), "skip", tt("wR1ClockDetail", "시각을 자동 설정으로 두면 시각 표시가 맞습니다"));
    } else if (newest) {
      push(tt("wR1ClockOk", "시각 정상"), "fixed", ago(new Date(newest).toISOString()));
    }

    var fixedN = rows.filter(function (r) { return r.state === "fixed"; }).length;
    var failN = rows.filter(function (r) { return r.state === "fail"; }).length;
    var sec = ((Date.now() - t0) / 1000).toFixed(1);
    paintRepair(rows, tt("wR1Summary", "1차 자가수리 완료 — 고침 {f}건 · 남은 문제 {b}건 · {s}초",
      { f: fixedN, b: failN, s: sec }));
    state.repairRows = rows;
    if (btn) { btn.disabled = false; btn.textContent = "🔧 " + tt("wCmdRepair1", "1차 자가수리"); }
    state.repairing = false;
    if (failN) toast(tt("wR1ToastFail", "1차로 못 고친 {n}건이 있습니다 — 2차 심층 복구로 넘기세요", { n: failN }), "warn");
    else toast(tt("wR1ToastOk", "1차 자가수리 완료"), "ok");
    return { fixed: fixedN, fail: failN };
  }

  /* ── 2차 심층 복구 ───────────────────────────────────── */
  function evidence() {
    var snap = {};
    FILES.concat(EXTRA).forEach(function (f) {
      var d = state.data[f];
      snap[f] = d ? { ok: d.ok, cached: !!d.cached, err: d.err || "",
        updated_at: (d.body && (d.body.updated_at || d.body.generated_at)) || "" } : { ok: false, err: "not loaded" };
    });
    return JSON.stringify({
      schema: 1,
      app: (C.brand && C.brand.name) || "Dawn AI",
      kind: "command-center-repair",
      at: new Date().toISOString(),
      screen: location.href,
      failures: state.failures,
      last_load_ms: state.lastLoad,
      repair1: state.repairRows,
      files: snap,
      ua: String(navigator.userAgent || "").slice(0, 180),
      note: "1차 자가수리로 해결되지 않은 건 — 공장 회차 재가동 또는 데이터 재생성이 필요합니다."
    }, null, 1);
  }

  function repair2() {
    var ev = evidence();
    state.evidence = ev;
    var actUrl = (CFG.actions) || "https://github.com/wewinjps/nighthawk-command/actions/workflows/autopilot.yml";
    var out = $("repairOut");
    if (out) {
      out.hidden = false;
      out.innerHTML = "<div class='repair-box'>" +
        "<b>🔁 " + esc(tt("wR2Title", "2차 심층 복구 — 공장 재가동 요청")) + "</b>" +
        "<p>" + esc(tt("wR2Body", "앱은 공장(GitHub Actions)을 직접 켤 수 없습니다. 아래 '공장 재가동'을 누르고 Run workflow 를 한 번 실행하면, 1차로 남은 기록·발행이 다시 채워집니다. 진단서는 복사해 붙이거나 파일로 저장하세요.")) + "</p>" +
        "<div class='acts'>" +
        "<a class='cmd-btn primary' href='" + esc(actUrl) + "' target='_blank' rel='noopener noreferrer'>🚀 " + esc(tt("wR2Run", "공장 재가동 열기")) + "</a>" +
        "<button class='cmd-btn' type='button' id='r2Copy'>" + esc(tt("wR2Copy", "진단서 복사")) + "</button>" +
        "<button class='cmd-btn' type='button' id='r2Save'>" + esc(tt("wR2Save", "진단서 저장(.json)")) + "</button>" +
        "<button class='cmd-btn' type='button' id='r2Agent'>🤖 " + esc(tt("wR2Agent", "① 에이전트에 복구 지시")) + "</button>" +
        "</div></div>";
    }
    var c = $("r2Copy");
    if (c) c.addEventListener("click", function () {
      copyText(ev);
      toast(tt("wR2Copied", "진단서를 복사했습니다"), "ok");
    });
    var s = $("r2Save");
    if (s) s.addEventListener("click", function () {
      var name = "cmd-repair-" + new Date().toISOString().slice(0, 19).replace(/[:T]/g, "") + ".json";
      if (CORE && CORE.saveFile) CORE.saveFile(name, ev, "application/json");
      else {
        try {
          var b = new Blob([ev], { type: "application/json" });
          var a = document.createElement("a");
          a.href = URL.createObjectURL(b); a.download = name; a.click();
          setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
        } catch (e) {}
      }
    });
    var g = $("r2Agent");
    if (g) g.addEventListener("click", function () {
      var text = "무인 공장이 1차 자가수리로 해결되지 않은 상태다. 아래 진단서를 근거로 원인을 좁히고, 지금 바로 할 수 있는 복구 절차를 순서대로 3단계로 만들어 실행해 줘.\n\n" + ev.slice(0, 3500);
      handToAgent(text);
    });
    var anc = $("repairOut");
    if (anc && anc.scrollIntoView) { try { anc.scrollIntoView({ behavior: "smooth", block: "center" }); } catch (e) {} }
  }

  /* ── 자동 감시 · 새로고침 ─────────────────────────────── */
  function onCmd() {
    try { return global.CPT_SCREENS && global.CPT_SCREENS.current().screen === "cmd"; } catch (e) { return false; }
  }

  function paintWatch() {
    var b = $("cmdWatch");
    if (!b) return;
    b.classList.toggle("on", !!state.watch);
    b.textContent = (state.watch ? "👁 " : "⏸ ") + tt("wCmdWatch", "자동 감시");
  }

  function schedule() {
    if (state.timer) { clearInterval(state.timer); state.timer = null; }
    state.timer = setInterval(function () {
      if (!state.watch) return;
      if (document.hidden) return;
      if (!onCmd()) return;
      loadAll(FILES).then(function () { paintBoard(); });
    }, REFRESH_MS);
  }

  function refresh(manual) {
    var btn = $("boardRefresh");
    if (btn) btn.disabled = true;
    loadAll(FILES).then(function () {
      return loadAll(EXTRA);
    }).then(function () {
      paintBoard();
      if (btn) btn.disabled = false;
      if (manual) toast(tt("wCmdRefreshed", "현황을 새로 받았습니다"), "ok");
    }).catch(function () {
      if (btn) btn.disabled = false;
      paintBoard();
    });
  }

  /* ── 묶기 ───────────────────────────────────────────── */
  function bind() {
    var form = $("cmdForm");
    if (form) form.addEventListener("submit", function (e) {
      e.preventDefault();
      var ta = $("cmdInput");
      var text = (ta && ta.value || "").trim();
      if (!text) { makePlan(); return; }
      var q = addQueue(text);
      handToAgent(text, q);
    });

    var planBtn = $("cmdPlanBtn");
    if (planBtn) planBtn.addEventListener("click", makePlan);

    var regBtn = $("cmdRegBtn");
    if (regBtn) regBtn.addEventListener("click", function () {
      var ta = $("cmdInput");
      var text = (ta && ta.value || "").trim();
      if (text.length < 2) { toast(tt("wCmdNeedText", "지시할 내용을 먼저 적어 주세요"), "warn"); if (ta) ta.focus(); return; }
      addQueue(text);
      toast(tt("wCmdRegistered", "지시를 등록했습니다 — 아래 지시 큐에서 실행할 수 있습니다"), "ok");
      var q = $("cmdQueue");
      if (q && q.scrollIntoView) { try { q.scrollIntoView({ behavior: "smooth", block: "center" }); } catch (e) {} }
    });

    var chips = $("cmdChips");
    if (chips) {
      chips.addEventListener("click", function (e) {
        var b = e.target && e.target.closest ? e.target.closest("[data-fill]") : null;
        if (!b) return;
        var ta = $("cmdInput");
        if (ta) { ta.value = b.getAttribute("data-fill"); ta.focus(); }
      });
    }

    var rf = $("boardRefresh");
    if (rf) rf.addEventListener("click", function () { refresh(true); });

    var wb = $("cmdWatch");
    if (wb) wb.addEventListener("click", function () {
      state.watch = !state.watch;
      lsSet(W_KEY, state.watch ? "1" : "0");
      paintWatch();
      toast(state.watch ? tt("wCmdWatchOn", "자동 감시를 켰습니다") : tt("wCmdWatchOff", "자동 감시를 껐습니다"), "ok");
    });

    var r1 = $("cmdRepair1");
    if (r1) r1.addEventListener("click", function () { repair1(); });
    var r2 = $("cmdRepair2");
    if (r2) r2.addEventListener("click", repair2);

    var q = $("cmdQueue");
    if (q) q.addEventListener("click", function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-q]") : null;
      if (!b) return;
      var item = b.closest(".q-item");
      var id = item && item.getAttribute("data-id");
      var rec = null;
      for (var i = 0; i < state.queue.length; i++) if (state.queue[i].id === id) { rec = state.queue[i]; break; }
      if (!rec) return;
      var act = b.getAttribute("data-q");
      if (act === "run") handToAgent(rec.text, rec);
      else if (act === "copy") { copyText(rec.text); toast(tt("wR2Copied2", "지시서를 복사했습니다"), "ok"); }
      else if (act === "del") {
        state.queue = state.queue.filter(function (x) { return x.id !== id; });
        saveQueue(); paintQueue();
      }
    });

    document.addEventListener("cpt:screen", function (e) {
      var d = e && e.detail ? e.detail : {};
      if (d.screen === "cmd") {
        paintBoard();
        if (Date.now() - state.lastLoad > REFRESH_MS) refresh(false);
        else if (Date.now() - state.lastLoad > 5000) loadAll(EXTRA).then(paintBoard);
      }
    });
    document.addEventListener("cpt:lang", function () { paintBoard(); });
    global.addEventListener("cpt:admin", function () { paintBoard(); });
  }

  function init() {
    if (!$("panelCmd")) return;
    loadQueue();
    var w = lsGet(W_KEY, "1");
    state.watch = w !== "0";
    bind();
    loadAll(FILES).then(function () {
      paintBoard();
      return loadAll(EXTRA);
    }).then(paintBoard).catch(paintBoard);
    schedule();
  }

  global.CPT_CMD = {
    refresh: refresh,
    repair: repair1,
    evidence: evidence,
    state: function () { return state; },
    paint: paintBoard
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
