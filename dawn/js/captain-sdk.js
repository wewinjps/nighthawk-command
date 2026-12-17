/* 👑 captain-sdk.js — 캡틴 Agent OS 공용 SDK (v2.2 / 2026-12-17 · CAPTAIN Ω ULTIMATE)
 *
 * 66 커맨드센터 · 61/63 대빵·믿음 · 62/64 나이트·새벽 · 65 세계 · 돈줄 · 마트팝 · 국시집이
 * 같은 코어(/api/captain/core)를 안전하게 부른다. 키는 없다 — 서버에만 있다.
 *
 * 쓰는 법
 *   <script src="js/captain-sdk.js" data-app="captain-command" defer></script>
 *   CaptainSDK.health().then(function (h) { console.log(h.ram); });
 *   CaptainSDK.ask({ goal: "서울 날씨" }).then(function (r) { ... });
 *
 * v2.0 추가 (Phase 2)
 *   · web({url, goal, steps, login})   싼 경로(HTTP→파서)부터 시도하고 필요할 때만 진짜 브라우저
 *   · browser(url, goal)              웹 실행 단축형
 *   · creative({prompt, kind, n})     Best-of-N + 프롬프트 보완(문안/이미지)
 *   · pipeline({goal, image})         조사 → 문안 → (이미지) 앱 간 협업
 *   · league() / bench(role)          역할별 모델 순위표 · 자동 벤치
 *   · registry() / addProvider(cand)  Provider Mesh · Tool Registry (새 무료 AI/툴 꽂기)
 *   · strategy()                      Strategy Memory — 어떤 전략·모델이 통했나
 *   · hunter() / hunterTest(provider) Free Hunter — 무료 후보 시험(통과하면 자동 등록)
 *   · selftest()                      Self-Test(LLM 0회) — 배포 직후 카나리
 *   · toolsCatalog() / routeTool(role) 도구 경쟁표(역할·속도·품질·쿼터·신뢰도) · 역할별 선택
 *   · media({goal, scenes}) / video()  영상 단계 파이프라인(기획→스토리보드→프롬프트→생성→검사→재생성)
 *   · learn()                         실전 성공률 학습 루프(헌터→벤치→리그→라우터) 즉시 실행
 *   · watch(id, cb)                   작업이 끝날 때까지 폴링(진행률 포함)
 *
 * 원칙
 *   · 실패해도 절대 throw 하지 않는다(앱 화면이 코어 때문에 멈추면 안 된다).
 *   · 모든 요청은 타임아웃 + 1회 재시도(Render 무료 서버 첫 기동 대비).
 *   · 개인정보·비밀은 서버가 [REDACTED] 로 지운 뒤 돌려준다.
 *   · 승인 게이트는 '결제·송금·삭제·계약' 같은 되돌릴 수 없는 일에만 남아 있다.
 *     로그인·인증·탐색·수집은 정상 실행이다(자격증명은 서버가 저장하지 않는다).
 *     게이트에 걸리면 응답의 state 가 'awaiting_approval' 이고, 사용자가 approve(id) 를 부른다.
 */
(function (w, d) {
  "use strict";

  var SCRIPT = d.currentScript || null;
  var S = {
    version: "2.2",
    build: "2026-12-17-captain-omega-ultimate",
    base: "https://donjul-api.onrender.com",
    app: "captain-command",
    booted: false,
    health: null,
    lastError: ""
  };

  function pick(o, k, def) { return (o && o[k] !== undefined && o[k] !== null && o[k] !== "") ? o[k] : def; }

  function init(opts) {
    opts = opts || {};
    S.base = String(pick(opts, "base", S.base)).replace(/\/+$/, "");
    S.app = String(pick(opts, "app", S.app));
    if (opts.autoboot === false) S.booted = true;
    return S;
  }

  if (SCRIPT) {
    S.app = SCRIPT.getAttribute("data-app") || S.app;
    S.base = SCRIPT.getAttribute("data-base") || S.base;
  }

  /* ── 요청: fetch + AbortController + 1회 재시도 ─────────────────────── */
  function request(path, body, timeoutMs) {
    var url = S.base + "/api/captain/core" + path;
    var ms = timeoutMs || 12000;
    var ctrl = (typeof AbortController !== "undefined") ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctrl) { try { ctrl.abort(); } catch (e) {} } }, ms);
    var opt = {
      method: body === undefined ? "GET" : "POST",
      cache: "no-store",
      credentials: "omit",
      headers: { "Accept": "application/json" },
      signal: ctrl ? ctrl.signal : undefined
    };
    if (body !== undefined) {
      opt.headers["Content-Type"] = "application/json";
      opt.body = JSON.stringify(body || {});
    }
    return fetch(url, opt).then(function (r) {
      return r.text().then(function (txt) {
        var j = {};
        try { j = txt ? JSON.parse(txt) : {}; } catch (e) { j = { ok: false, error: "응답 해석 실패" }; }
        j.__status = r.status;
        return j;
      });
    }).then(function (j) {
      clearTimeout(timer);
      return j;
    }, function (err) {
      clearTimeout(timer);
      S.lastError = String((err && err.name) || err);
      return { ok: false, error: "코어 연결 실패(" + S.lastError + ")", offline: true };
    });
  }

  function withRetry(path, body, timeoutMs) {
    return request(path, body, timeoutMs).then(function (j) {
      if (j && (j.ok || (j.__status && j.__status < 500) || j.offline === false)) return j;
      return new Promise(function (res) { setTimeout(res, 1500); })
        .then(function () { return request(path, body, timeoutMs); });
    });
  }

  /* ── 앱 이름은 서버가 권한·예산을 가르는 기준이다 ───────────────────── */
  function appBody(extra) {
    var b = { app: S.app };
    if (extra) { for (var k in extra) { if (Object.prototype.hasOwnProperty.call(extra, k)) b[k] = extra[k]; } }
    return b;
  }

  function health() {
    return withRetry("/health").then(function (j) {
      if (j && j.ok) {
        S.health = j; S.online = true;
        try { ensureChips(); } catch (e) {}      // 연결이 늦게 살아나도 칩을 실제 값으로 다시 칠한다
      }
      return j;
    });
  }

  function status() { return withRetry("/status", undefined, 15000); }
  function tools() { return withRetry("/tools"); }
  function tool(name, args) { return withRetry("/tool/" + encodeURIComponent(name), args || {}); }

  /* L0 즉답은 선택이 아니라 서버가 알아서 고른다(날씨·환율·계산이면 LLM 0회) */
  function task(payload) {
    var b = appBody(payload || {});
    return withRetry("/task", b, 25000);
  }

  function taskGet(id) { return withRetry("/task/" + encodeURIComponent(id)); }
  function approve(id) { return withRetry("/task/" + encodeURIComponent(id) + "/approve", {}); }
  function cancel(id) { return withRetry("/task/" + encodeURIComponent(id) + "/cancel", {}); }

  /* 짧은 질문·요약 — 앱 예산 안에서만. 외부 실행(결제·발송)은 하지 않는다. */
  function ask(opts) {
    opts = opts || {};
    return withRetry("/bus", { app: S.app, action: "ask", payload: opts }, 30000);
  }

  function verify(opts) { return withRetry("/bus", { app: S.app, action: "verify", payload: opts || {} }); }
  function cross(opts) { return withRetry("/bus", { app: S.app, action: "cross", payload: opts || {} }, 30000); }
  function scan(text) { return withRetry("/security/scan", { text: String(text || ""), source: S.app }); }
  function guardUrl(url) { return withRetry("/guard/url", { url: String(url || "") }); }
  function bus(action, payload) { return withRetry("/bus", { app: S.app, action: action, payload: payload || {} }, 30000); }

  /* ── v2.0: 웹 실행 · 창작 스왐 · 파이프라인 · 모델 리그 ───────────────
   * 서버가 경로를 스스로 고른다: 직접 API/HTTP → 파서 → (필요할 때만) Playwright.
   * 응답에는 path·tried 가 들어 있어 '어떤 경로로 갔는지' 화면에 그대로 보여 줄 수 있다. */
  function web(opts) {
    opts = opts || {};
    var b = { app: S.app, url: opts.url || "", goal: opts.goal || opts.q || "",
              prefer: opts.prefer || "auto" };
    if (opts.steps) b.steps = opts.steps;
    if (opts.login) b.login = opts.login;          /* 메모리에서만 쓰고 서버는 저장하지 않는다 */
    return withRetry("/web", b, opts.timeoutMs || 180000);
  }

  function browser(url, goal) { return web({ url: url, goal: goal, prefer: "auto" }); }

  function creative(opts) {
    opts = opts || {};
    return withRetry("/creative", { prompt: opts.prompt || opts.goal || "", kind: opts.kind || "copy",
                                    n: opts.n || 3, min_score: opts.minScore || 78 }, 180000);
  }

  function pipeline(opts) {
    opts = opts || {};
    return withRetry("/pipeline", { goal: opts.goal || opts.prompt || "", image: !!opts.image }, 240000);
  }

  function league() { return withRetry("/league", undefined, 15000); }
  function registry() { return withRetry("/registry", undefined, 15000); }
  function addProvider(cand) { return withRetry("/registry/provider", cand || {}, 60000); }
  function strategy() { return withRetry("/strategy", undefined, 15000); }
  function hunter() { return withRetry("/hunter", undefined, 15000); }
  function hunterTest(provider) { return withRetry("/hunter/test", { provider: provider || "" }, 90000); }
  function selftest() { return withRetry("/selftest", undefined, 40000); }
  function toolsCatalog() { return withRetry("/tools/catalog", undefined, 15000); }
  function routeTool(role, maxMs) { return withRetry("/tool/route", { role: role || "search", max_ms: maxMs || 0 }, 15000); }
  function media(opts) {
    opts = opts || {};
    return withRetry("/media", { goal: opts.goal || opts.prompt || "", scenes: opts.scenes || 2,
                                 time_budget: opts.timeBudget || 95 }, 120000);
  }
  function video(goal, scenes) { return media({ goal: goal, scenes: scenes || 2 }); }
  function learn(opts) { return withRetry("/league/learn", opts || {}, 180000); }
  function bench(role) { return withRetry("/league/bench", { role: role || "", limit: 2 }, 120000); }
  function webHealth() { return withRetry("/web/health", undefined, 25000); }

  /* 작업이 끝날 때까지 폴링 — 앱이 setInterval 로 직접 쓰지 않아도 된다 */
  function watch(id, cb, opt) {
    opt = opt || {};
    var gap = opt.gapMs || 2500, max = opt.maxMs || 300000, t0 = Date.now(), stop = false;
    function tick() {
      if (stop) return Promise.resolve(null);
      return taskGet(id).then(function (r) {
        try { if (cb) cb(r); } catch (e) {}
        var st = (r && r.task && r.task.state) || (r && r.state) || "";
        if (st === "done" || st === "failed" || st === "canceled" || st === "shed") return r;
        if (Date.now() - t0 > max) return r;
        return new Promise(function (res) { setTimeout(res, gap); }).then(tick);
      }, function () {
        if (Date.now() - t0 > max) return null;
        return new Promise(function (res) { setTimeout(res, gap * 2); }).then(tick);
      });
    }
    return tick().then(function (r) { return { stop: function () { stop = true; }, result: r }; });
  }

  /* ── 상태 칩: [data-captain-core] 요소가 있을 때만 그린다 ─────────────
   * 앱이 자기 화면을 다시 그리면 칩이 지워질 수 있어, 몇 초 동안은 비어 있는 칩을 다시 채운다.
   * (네트워크를 다시 부르지 않고 마지막 health 값으로만 그린다) */
  function paint(el, h) {
    if (!el) return null;
    h = h || S.health || {};
    var lv = ((h.ram || {}).level) || 0;
    var color = lv === 0 ? "#16a34a" : lv === 1 ? "#ca8a04" : lv === 2 ? "#ea580c" : "#dc2626";
    var label = lv === 0 ? "정상" : lv === 1 ? "주의" : lv === 2 ? "높음" : "위험";
    var txt = h.ok ? (label + " · RAM " + ((h.ram || {}).pct || "?") + "% · 워커 " + (h.workers || 0) + " · 도구 " + (h.tools || 0))
                   : "연결 대기";
    el.innerHTML = "";
    var span = d.createElement("span");
    span.setAttribute("role", "status");
    span.style.cssText = "display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:999px;" +
      "font:600 12px/1.2 system-ui,-apple-system,sans-serif;border:1px solid " + color +
      ";color:" + color + ";background:rgba(0,0,0,.04)";
    span.innerHTML = '<b style="font-size:13px">👑</b> Agent OS 코어 · ' + txt;
    el.appendChild(span);
    return span;
  }

  var _chipTries = 0;
  function ensureChips() {
    var els = d.querySelectorAll("[data-captain-core]");
    for (var i = 0; i < els.length; i++) {
      if (!/Agent OS 코어/.test(els[i].textContent || "")) paint(els[i], S.health);
    }
    _chipTries++;
    if (_chipTries < 12) setTimeout(ensureChips, 2500);
  }

  function mount(el) {
    el = el || d.querySelector("[data-captain-core]");
    if (!el) return null;
    return health().then(function (h) {
      var span = paint(el, h);
      setTimeout(ensureChips, 1200);
      return span;
    });
  }

  function boot() {
    if (S.booted) { try { ensureChips(); } catch (e) {} return Promise.resolve(S.health); }
    S.booted = true;
    return health().then(function (h) {
      try {
        var ev = d.createEvent("CustomEvent");
        ev.initCustomEvent("captain-core-ready", true, true, { sdk: S, health: h });
        w.dispatchEvent(ev);
      } catch (e) {}
      try { mount(); } catch (e) {}
      return h;
    });
  }

  /* 앱이 먼저 health() 를 불러도 칩이 비지 않게 — 부팅과 무관하게 한 번은 칩을 채운다 */
  setTimeout(function () { try { ensureChips(); } catch (e) {} }, 2500);

  w.CaptainSDK = {
    version: S.version, build: S.build,
    init: init, state: S, boot: boot, mount: mount,
    health: health, status: status, tools: tools, tool: tool,
    task: task, taskGet: taskGet, approve: approve, cancel: cancel, watch: watch,
    ask: ask, verify: verify, cross: cross, scan: scan, guardUrl: guardUrl, bus: bus,
    web: web, browser: browser, creative: creative, pipeline: pipeline,
    league: league, bench: bench, webHealth: webHealth,
    registry: registry, addProvider: addProvider, strategy: strategy,
    hunter: hunter, hunterTest: hunterTest, selftest: selftest,
    toolsCatalog: toolsCatalog, routeTool: routeTool, media: media, video: video, learn: learn,
    base: function () { return S.base; }, app: function () { return S.app; }
  };

  if (d.readyState === "loading") {
    d.addEventListener("DOMContentLoaded", function () { setTimeout(boot, 400); });
  } else {
    setTimeout(boot, 400);
  }
  d.addEventListener("visibilitychange", function () {
    if (d.visibilityState === "visible") setTimeout(ensureChips, 600);
  });
})(window, document);
