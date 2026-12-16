/* 🛰 지휘실 (HQ) — 캡틴 AI · 믿음 AI 공통 2026-12-14
 *
 * 대표 지시
 *   "나이트·새벽이 창으로 넘어가면 캡틴·믿음 AI 창이 동일하게 떠 있고 거기서 편하게 지시한다.
 *    그 공간 이름을 정해주고 … 그 아래·옆 탭으로 실시간 관제(이중 감시모드·4대 공간·
 *    ⏸️ 피클 보류 업무·성과/매출/클릭/색인 지표)가 깔끔하게 붙는다."
 *   "지휘실에서 내가 별도 지시하는 걸 다 할 수 있게 — 일반 작업은 즉시 AI가,
 *    커맨드센터 지시(회차 실행·보류 재시도·성능 업글·신규 분야)는 실제로 실행."
 *
 * 이 파일 하나를 두 앱이 같이 쓴다. 브랜드·연결점만 각 앱의 페이지가 window.HQCFG 로 정한다.
 *   captain-ai      : HQCFG = {brand:{hq:'🛰 나이트 지휘실', …}, mode:'flow', deckParent:'#main'}
 *   nighthawk-command: HQCFG = {brand:{hq:'🦅 새벽 지휘실', …}, mode:'fixed', chatPane:'#chatPane'}
 *
 * 원칙
 *   · 화면에 넣는 값은 textContent 또는 esc() 로만 넣는다(사용자 데이터·외부 JSON).
 *   · 숫자는 실제 파일(data/*.json)에서만 읽는다. 없으면 '—'.
 *   · 실행(회차·재시도·설정)은 이 기기에 저장된 GitHub 토큰이 있을 때만 실제로 나간다.
 *     토큰이 없으면 '무엇이 필요한지'를 정확히 쓰고, 피클 인계 3줄을 복사해 준다(가짜 성공 없음).
 *   · 돈이 드는 조치는 하지 않는다.
 */
(function () {
  "use strict";
  if (window.HQ) return;

  var CFG = window.HQCFG || {};
  var B = CFG.brand || {};
  var BASE = CFG.base || "https://wewinjps.github.io/nighthawk-command/data/";
  var REPO = CFG.repo || "wewinjps/nighthawk-command";
  var WF = "autopilot.yml";
  var BR = {
    hq: B.hq || "🛰 나이트 지휘실",
    hqShort: B.hqShort || (B.hq || "지휘실").replace(/^[^\s]+\s/, ""),
    ai: B.ai || "캡틴 AI",
    center: B.center || "나이트호크",
    app: B.app || "night",
    sub: B.sub || "지휘실에서 바로 지시하고, 실행까지 확인합니다"
  };

  function $(s, r) { return (r || document).querySelector(s); }
  function el(t, c, h) { var n = document.createElement(t); if (c) n.className = c; if (h != null) n.innerHTML = h; return n; }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function fmt(n) {
    if (n == null || n === "" || isNaN(Number(n))) return "—";
    return Number(n).toLocaleString("ko-KR");
  }
  function pct(n) { return (n == null || isNaN(Number(n))) ? "—" : Math.round(Number(n)) + "%"; }
  function hhmm(iso) {
    var d = new Date(iso || "");
    if (!isFinite(d.getTime())) return "—";
    return new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit" }).format(d);
  }
  function ago(iso) {
    var t = Date.parse(iso || "");
    if (!isFinite(t)) return "";
    var m = Math.max(0, Math.round((Date.now() - t) / 60000));
    return m < 1 ? "방금" : m < 60 ? m + "분 전" : m < 1440 ? Math.round(m / 60) + "시간 전" : Math.round(m / 1440) + "일 전";
  }

  /* ── 데이터 ─────────────────────────────────────────────── */
  var D = { at: 0, rs: null, tg: null, hold: null, up: null, perf: null, qg: null, live: null, seo: null, desk: null };
  var CACHE = {};
  function getJSON(name, force) {
    if (!force && CACHE[name]) return Promise.resolve(CACHE[name]);
    return fetch(BASE + name + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) { CACHE[name] = d; return d; })
      .catch(function () { return null; });
  }
  function refresh(force) {
    return Promise.all([
      getJSON("runs-status.json", force), getJSON("three-gate.json", force),
      getJSON("pickle-hold.json", force), getJSON("upgrade-log.json", force),
      getJSON("performance.json", force), getJSON("quality-gate.json", force),
      getJSON("live-status.json", force), getJSON("seo-status.json", force),
      getJSON("revenue-desk.json", force),
      getJSON("dawn-contests-board.json", force)   /* 🏆 공모전 1순위 보드 */
    ]).then(function (res) {
      D.rs = res[0]; D.tg = res[1]; D.hold = res[2]; D.up = res[3];
      D.perf = res[4]; D.qg = res[5]; D.live = res[6]; D.seo = res[7]; D.desk = res[8];
      D.dawnContests = res[9];
      D.at = Date.now();
      paintBadges();
      if (MODE === "hq") render();
      return D;
    });
  }

  /* ── GitHub 연결(있을 때만 실제 실행) ───────────────────── */
  function token() {
    try {
      var t = sessionStorage.getItem("mas.agent.pat") || localStorage.getItem("mas.ghKey") ||
        localStorage.getItem("nh.gh.pat") || localStorage.getItem("mas.gh.pat") || "";
      return String(t || "").trim();
    } catch (e) { return ""; }
  }
  function ghHeaders(t) {
    return { Authorization: "Bearer " + t, Accept: "application/vnd.github+json", "Content-Type": "application/json" };
  }
  function dispatch(inputs) {
    var t = token();
    if (!t) return Promise.resolve({ ok: false, code: 0, why: "no-token" });
    var body = { ref: "main", inputs: {} };
    ["max_parallel", "speed_mode"].forEach(function (k) {
      if (inputs && inputs[k] != null && inputs[k] !== "") body.inputs[k] = String(inputs[k]);
    });
    return fetch("https://api.github.com/repos/" + REPO + "/actions/workflows/" + WF + "/dispatches",
      { method: "POST", headers: ghHeaders(t), body: JSON.stringify(body) })
      .then(function (r) { return { ok: (r.status === 204 || r.ok), code: r.status }; })
      .catch(function (e) { return { ok: false, code: 0, why: String((e && e.message) || "네트워크") }; });
  }
  /* 요청 파일 쓰기 — 워크플로 입력을 늘리지 않고도 '지금 업글·이 건 재시도'를 실제로 전달한다.
     파이프라인(finalize)이 이 파일을 읽어 실행하고 지운다. */
  function putFile(path, data, message) {
    var t = token();
    if (!t) return Promise.resolve({ ok: false, why: "no-token" });
    var url = "https://api.github.com/repos/" + REPO + "/contents/" + path;
    return fetch(url + "?ref=main", { headers: ghHeaders(t), cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : { sha: null }; })
      .then(function (cur) {
        var b64 = btoa(unescape(encodeURIComponent(JSON.stringify(data, null, 2) + "\n")));
        var body = { message: message || "chore(hq): 지휘실 요청", content: b64, branch: "main" };
        if (cur && cur.sha) body.sha = cur.sha;
        return fetch(url, { method: "PUT", headers: ghHeaders(t), body: JSON.stringify(body) });
      })
      .then(function (r) { return { ok: r.ok, code: r.status }; })
      .catch(function (e) { return { ok: false, code: 0, why: String((e && e.message) || e) }; });
  }
  function putSettings(patch) {
    var t = token();
    if (!t) return Promise.resolve({ ok: false, why: "no-token" });
    var path = "data/autopilot-settings.json";
    var url = "https://api.github.com/repos/" + REPO + "/contents/" + path;
    return fetch(url + "?ref=main", { headers: ghHeaders(t), cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status)); })
      .then(function (cur) {
        var data = {};
        try { data = JSON.parse(decodeURIComponent(escape(atob(String(cur.content || "").replace(/\n/g, ""))))); } catch (e) { data = {}; }
        for (var k in patch) data[k] = patch[k];
        data.updated_at = new Date().toISOString();
        data.applied_by = "지휘실";
        var b64 = btoa(unescape(encodeURIComponent(JSON.stringify(data, null, 2) + "\n")));
        return fetch(url, {
          method: "PUT", headers: ghHeaders(t),
          body: JSON.stringify({ message: "chore(settings): 지휘실 설정 — " + JSON.stringify(patch), content: b64, sha: cur.sha, branch: "main" })
        });
      })
      .then(function (r) { return { ok: r.ok, code: r.status }; })
      .catch(function (e) { return { ok: false, code: 0, why: String((e && e.message) || e) }; });
  }
  function actionsUrl() { return "https://github.com/" + REPO + "/actions/workflows/" + WF; }
  function noTokenHelp() {
    return "\n\n**실행은 이 기기의 GitHub 연결이 있어야 나갑니다.** 지금은 연결 토큰이 없습니다.\n" +
      "· 넣는 곳: 캡틴 AI → ☰ › 설정 › GitHub 연결(`actions:write` 권한) · 믿음 AI → 🔧 오토파일럿 › 1. 키 연결\n" +
      "· 바로 보기: " + actionsUrl() + " (왼쪽 [Run workflow])\n" +
      "· 지금 바로 맡기려면 아래 문장을 피클에게 붙여넣으세요 — " + pickleLine("지휘실 실행 요청");
  }
  function pickleLine(what, extra) {
    return "[피클] " + BR.center + " — " + (what || "지휘실 실행") +
      "\n· 막힘: " + (extra || "지휘실에서 원클릭 실행 · 토큰 없음") +
      "\n· 부탁: 끝까지 처리하고 결과만 3줄로. 조건 0원·전화 금지·권리는 대표 유지.";
  }
  function copy(text, msg) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(function () { toast(msg || "복사했습니다"); }, function () { toast("복사가 막혔습니다 — 문장을 길게 눌러 복사하세요"); });
        return;
      }
    } catch (e) {}
    try {
      var ta = document.createElement("textarea");
      ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select(); document.execCommand("copy"); document.body.removeChild(ta);
      toast(msg || "복사했습니다");
    } catch (e) { toast("복사가 막혔습니다"); }
  }
  function toast(msg) {
    var t = document.getElementById("hqToast");
    if (!t) {
      t = el("div", null, ""); t.id = "hqToast";
      t.style.cssText = "position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:200;background:#111;color:#fff;" +
        "padding:9px 14px;border-radius:999px;font-size:12px;font-weight:700;opacity:0;transition:opacity .18s;pointer-events:none;max-width:86vw;text-align:center";
      document.body.appendChild(t);
    }
    t.textContent = msg; t.style.opacity = "1";
    clearTimeout(t._h); t._h = setTimeout(function () { t.style.opacity = "0"; }, 2200);
  }

  /* ── 화면 ───────────────────────────────────────────────── */
  var MODE = "home";        // home | hq
  var TAB = "live";
  var deck = null, bodyEl = null;
  var restore = { pane: null };

  function buildDeck() {
    if (deck) return;
    deck = el("section", "hq-deck" + (CFG.mode === "fixed" ? " is-fixed" : ""));
    deck.id = "hqDeck";
    deck.setAttribute("aria-label", BR.hqShort);
    deck.hidden = true;
    deck.innerHTML =
      '<div class="hq-deck-head"><b>' + esc(BR.hq) + '</b><small id="hqSub">' + esc(BR.sub) + '</small>' +
      '<span class="sp"></span><button class="hq-x" id="hqExit" type="button">채팅만</button></div>' +
      '<div class="hq-tabs" role="tablist">' +
      '<button class="hq-tab on" role="tab" data-t="live" type="button">🛰 관제</button>' +
      '<button class="hq-tab" role="tab" data-t="hold" type="button">⏸️ 피클 보류 <em id="hqTabHold">0</em></button>' +
      '<button class="hq-tab" role="tab" data-t="perf" type="button">📊 성과</button>' +
      '<button class="hq-tab" role="tab" data-t="up" type="button">⬆️ 업그레이드</button>' +
      '</div><div class="hq-body" id="hqBody"></div>';
    var parent = null;
    if (CFG.mode === "fixed") parent = document.body;
    else parent = (CFG.deckParent && $(CFG.deckParent)) || document.body;
    parent.appendChild(deck);
    if (CFG.mode !== "fixed") { deck.style.flex = "0 0 52%"; deck.style.minHeight = "0"; }
    bodyEl = $("#hqBody", deck);
    deck.querySelectorAll(".hq-tab").forEach(function (b) {
      b.addEventListener("click", function () { TAB = b.dataset.t; paintTabs(); render(); });
    });
    $("#hqExit", deck).addEventListener("click", exit);
  }

  function paintTabs() {
    if (!deck) return;
    deck.querySelectorAll(".hq-tab").forEach(function (b) { b.classList.toggle("on", b.dataset.t === TAB); });
  }
  function paintBadges() {
    var n = (D.hold && D.hold.count) || 0;
    var h = document.getElementById("hqTabHold");
    if (h) h.textContent = fmt(n);
    var s = document.getElementById("hqSub");
    if (s) {
      var ov = (D.rs && D.rs.overall) || {};
      s.textContent = "회차 " + pct(ov.percent) + " · " + (ov.state || "대기") + " · 갱신 " + (D.at ? hhmm(new Date(D.at).toISOString()) : "—");
    }
  }

  function enter() {
    buildDeck();
    try { var nb = document.querySelector(".nil-bar"); if (nb) nb.classList.remove("in"); } catch (e) {}
    if (MODE === "hq") return;
    MODE = "hq";
    document.body.classList.add("hq-on");
    document.body.classList.remove("hq-home");
    deck.hidden = false;
    if (CFG.mode === "fixed") {
      var pane = CFG.chatPane && $(CFG.chatPane);
      if (pane) {
        if (restore.pane == null) restore.pane = pane.getAttribute("style") || "";
        pane.hidden = false;
        pane.classList.add("is-on");
        pane.style.cssText = "position:fixed;left:0;right:0;top:0;width:100%;height:48%;max-height:48%;" +
          "border-radius:0;border:0;z-index:88;opacity:1;transform:none;padding-top:env(safe-area-inset-top)";
        deck.style.top = "48%"; deck.style.bottom = "0"; deck.style.height = "auto"; deck.style.maxHeight = "none";
        /* 넓은 화면에서도 채팅과 같은 폭으로 — 판만 오른쪽에 작게 떠 보이지 않게 */
        if (window.innerWidth >= 701) { deck.style.left = "12px"; deck.style.right = "12px"; deck.style.width = "auto"; }
      }
    }
    paintTabs(); refresh(false);
    if (CFG.onEnter) { try { CFG.onEnter(); } catch (e) {} }
  }
  function exit() {
    if (!deck) return;
    MODE = "home";
    document.body.classList.remove("hq-on");
    deck.hidden = true;
    deck.style.top = ""; deck.style.bottom = ""; deck.style.height = ""; deck.style.maxHeight = "";
    deck.style.left = ""; deck.style.right = ""; deck.style.width = "";
    if (CFG.mode === "fixed") {
      var pane = CFG.chatPane && $(CFG.chatPane);
      if (pane && restore.pane != null) { pane.setAttribute("style", restore.pane); restore.pane = null; }
      document.body.classList.add("hq-home");
    }
    if (CFG.onExit) { try { CFG.onExit(); } catch (e) {} }
  }
  function isOpen() { return MODE === "hq"; }

  /* ── 탭 그리기 ──────────────────────────────────────────── */
  function render() {
    if (!bodyEl) return;
    bodyEl.replaceChildren();
    if (TAB === "hold") return renderHold();
    if (TAB === "perf") return renderPerf();
    if (TAB === "up") return renderUp();
    return renderLive();
  }

  function card(title, sub) {
    var c = el("div", "hq-card");
    c.appendChild(el("h4", null, esc(title) + (sub ? ' <small>' + esc(sub) + '</small>' : '')));
    return c;
  }

  function renderLive() {
    var rs = D.rs || {}, ov = rs.overall || {}, run = rs.run || {};
    var tg = D.tg || {}, c = tg.counts || {}, st = tg.stages || [];

    /* 이중 감시모드 */
    var g = card("👁 이중 감시모드", "바깥(GitHub Actions)과 안(상태 파일)을 함께 본다");
    g.appendChild(el("div", "hq-kpis", "" +
      kpi(pct(ov.percent), "회차 진행 · " + (ov.state || "대기")) +
      kpi(run.id ? "#" + String(run.id).slice(-6) : "—", "실제 회차" + (run.speed_mode ? " · " + run.speed_mode : "")) +
      kpi(rs.generated_at ? hhmm(rs.generated_at) : "—", "상태 파일 기록")));
    if (run.url) {
      var a = el("a", "hq-note", "실제 회차 로그 열기 →");
      a.href = run.url; a.target = "_blank"; a.rel = "noopener"; a.style.display = "inline-block"; a.style.marginTop = "6px";
      g.appendChild(a);
    }
    bodyEl.appendChild(g);

    /* 3단 검증 */
    var s3 = card("🧪 3단 검증 · 보완", "생성 → 1차(캡틴·믿음) → 2차(피클) → 100점만 발행");
    var strip = el("div", "hq-strip");
    [0, 1, 2, 3].forEach(function (i) {
      var s = st[i] || { label: "—", n: null };
      var d = el("div", "hq-step" + (i === 3 ? " hold" : ""));
      d.appendChild(el("b", null, fmt(s.n)));
      d.appendChild(el("span", null, esc(s.label || "")));
      strip.appendChild(d);
    });
    s3.appendChild(strip);
    var holdBtn = el("div", "hq-chips");
    holdBtn.style.marginTop = "8px";
    var hb = el("button", "hq-chip", "⏸️ 보류 " + fmt(c.hold) + "건 보기"); hb.type = "button";
    hb.addEventListener("click", function () { TAB = "hold"; paintTabs(); render(); });
    var qb = el("button", "hq-chip", "🚧 피클 돌파 큐 " + fmt(c.pickle_queue) + "건"); qb.type = "button";
    qb.addEventListener("click", function () { command("보류함 보여줘"); });
    holdBtn.appendChild(hb); holdBtn.appendChild(qb);
    if (tg.updated_at) holdBtn.appendChild(el("span", "hq-note", "기록 " + ago(tg.updated_at)));
    s3.appendChild(holdBtn);
    bodyEl.appendChild(s3);

    /* 4대 공간 */
    var sp = card("🧭 4대 공간", "지시 · 가동 · 결과 · 수리 — 누르면 그 공간으로");
    var grid = el("div", "hq-spaces");
    var today = (rs.today) || {};
    [['cmd', '💬 지시', fmt((rs.tracks || []).length ? "—" : "—"), '지휘실 대화'],
     ['run', '⚡ 가동', fmt((rs.tracks || []).length || 8), '트랙'],
     ['out', '📊 결과', fmt(today.done != null ? today.done : ov.done), '오늘'],
     ['fix', '🛠️ 수리', fmt(c.hold), '보류']].forEach(function (x) {
      var b = el("button", "hq-space");
      b.type = "button";
      b.innerHTML = "<b>" + esc(x[1]) + "</b><span>" + esc(x[2]) + "</span><em>" + esc(x[3]) + "</em>";
      b.addEventListener("click", function () { openSpace(x[0]); });
      grid.appendChild(b);
    });
    sp.appendChild(grid);
    bodyEl.appendChild(sp);

    /* 오늘 숫자 */
    var k = card("📊 오늘 숫자", "실제 기록에서만");
    var up = (D.up && D.up.latest) || {};
    k.appendChild(el("div", "hq-kpis", "" +
      kpi(fmt(ov.done) + "/" + fmt(ov.target), "이번 회차 생산") +
      kpi(fmt(today.direct_live), "오늘 라이브") +
      kpi(fmt(c.perfect), "100점 발행") +
      kpi(fmt(c.hold), "⏸️ 보류") +
      kpi(fmt(c.pickle_queue), "돌파 대기") +
      kpi(up.score != null ? up.score : "—", "자가 업글 점수")));
    bodyEl.appendChild(k);

    /* 🏆 공모전 최우선 1순위 (2026-12-16 대표 지시 #42863·#42879) — 4종 담당 공모전을 맨 앞에 */
    var cb = D.dawnContests || null;
    var ccard = card("🏆 공모전 최우선 1순위", "승인 대기 → 제작 순 · 승인 전 제출·발송·게시 금지");
    if (!cb || !cb.counts) {
      ccard.appendChild(el("div", "hq-empty", "data/dawn-contests-board.json 을 읽는 중입니다 — 무인 회차가 한 번 돌면 채워집니다."));
    } else {
      var cc = cb.counts || {};
      ccard.appendChild(el("div", "hq-kpis", "" +
        kpi(fmt(cc.priority), "1순위 공모전") +
        kpi(fmt(cc.awaiting_approval), "승인 대기") +
        kpi(fmt(cc.ready_for_creation), "제작 착수") +
        kpi(fmt(cc.blocked), "차단") +
        kpi(fmt(cc.done), "기출품")));
      var cwrap = el("div", "hq-note");
      cwrap.style.margin = "8px 0 0"; cwrap.style.paddingLeft = "16px";
      (cb.by_app || []).forEach(function (r) {
        var li = document.createElement("li");
        var t = r.top;
        li.innerHTML = esc(r.emoji) + " <b>" + esc(r.name) + "</b> — " + (t
          ? esc(t.d_day || "") + " " + esc(t.title || "") + ' <small style="opacity:.65">[' + esc(t.status_label || "") + "]</small>"
          : '<small style="opacity:.65">' + esc(r.note || "배정된 1순위 공모전 없음") + "</small>");
        cwrap.appendChild(li);
      });
      if (cwrap.children.length) ccard.appendChild(cwrap);
      ccard.appendChild(el("div", "hq-empty", "완성본은 대표 확인 목록에만 쌓입니다 · 자동 제출·발송·게시 0건"));
    }
    bodyEl.appendChild(ccard);

    /* 💵 8대 수익 사냥꾼 데스크 (2026-12-15 대표 지시) — 역할 8 + 달러 틈새 7곳 */
    var dk = D.desk || null;
    var dcard = card("💵 8대 수익 사냥꾼 데스크", "찾고·자르고·만들고·올리는 8역할 + 달러 채널 7곳");
    if (!dk) {
      dcard.appendChild(el("div", "hq-empty", "데스크 파일(data/revenue-desk.json)을 읽는 중입니다 — 무인 회차가 한 번 돌면 채워집니다."));
    } else {
      var dt = dk.totals || {}, dh = dk.head || {};
      dcard.appendChild(el("div", "hq-kpis", "" +
        kpi(fmt(dt.confirmed), "확정 액션") +
        kpi(fmt(dt.waiting_human), "사람 손 필요") +
        kpi(fmt(dt.venues), "달러 채널") +
        kpi(fmt(dt.cards_this_run), "이번 회차 카드") +
        kpi(fmt(dt.contests_open), "열린 공모전") +
        kpi(fmt(dt.whales), "$5,000+")));
      var dchips = el("div", "hq-chips");
      dchips.style.marginTop = "8px";
      (dk.venues || []).forEach(function (v) {
        var chip = el("span", "hq-chip", (v.this_run ? "★ " : "") + v.emoji + " " + v.name);
        chip.title = v.kind + " · " + v.fee + " · 확인 " + v.verified_at;
        dchips.appendChild(chip);
      });
      dcard.appendChild(dchips);
      var acts = el("ul", "hq-note");
      acts.style.margin = "8px 0 0"; acts.style.paddingLeft = "16px";
      (dh.confirmed || []).slice(0, 5).forEach(function (a) {
        var li = document.createElement("li");
        li.innerHTML = "✅ " + esc(a.action) + ' <small style="opacity:.65">— ' + esc(a.who) + "</small>";
        acts.appendChild(li);
      });
      (dh.waiting_human || []).slice(0, 3).forEach(function (a) {
        var li = document.createElement("li");
        li.innerHTML = "⏳ " + esc(a.action) + ' <small style="opacity:.65">— 막힘: ' + esc(a.blocked_by) + "</small>";
        acts.appendChild(li);
      });
      if (acts.children.length) dcard.appendChild(acts);
      dcard.appendChild(el("p", "hq-note", "가입·등록 0원만 · 지갑·계정·제출 버튼은 사람이 누릅니다 · 확인일 " +
        ((dk.venues || [])[0] || {}).verified_at));
    }
    bodyEl.appendChild(dcard);

    /* 빠른 명령 */
    var q = card("⚡ 지휘실 즉시 명령", "채팅창에 말해도 되고, 눌러도 됩니다");
    var chips = el("div", "hq-chips");
    [["회차 지금 실행", "run"], ["속도 최대", "speed"], ["성능 업글 실행", "upgrade"],
     ["보류함 보여줘", "hold"], ["신규 수익 분야", "newfields"], ["현황 보고", "status"],
     ["피클에게 인계", "handoff"]].forEach(function (x) {
      var b = el("button", "hq-chip", x[0]);
      b.type = "button";
      b.addEventListener("click", function () { command(x[0]); });
      chips.appendChild(b);
    });
    q.appendChild(chips);
    q.appendChild(el("p", "hq-note", "실행은 이 기기의 GitHub 연결(actions:write)이 있을 때만 실제로 나갑니다. 없으면 피클 인계 문장을 만들어 드립니다."));
    bodyEl.appendChild(q);
  }

  function kpi(v, label) {
    return '<div class="hq-kpi"><b>' + esc(v) + '</b><small>' + esc(label) + '</small></div>';
  }

  function renderHold() {
    var h = D.hold || {};
    var items = h.items || [];
    var head = card("⏸️ 피클 보류 업무", items.length + "건 · 파이프라인은 여기서 멈추지 않습니다");
    var acts = el("div", "hq-chips");
    var rb = el("button", "hq-chip", "전체 재시도 요청"); rb.type = "button";
    rb.addEventListener("click", function () { command("보류 전부 재시도"); });
    acts.appendChild(rb);
    var cb = el("button", "hq-chip", "피클에게 넘기기"); cb.type = "button";
    cb.addEventListener("click", function () { command("피클에게 인계"); });
    acts.appendChild(cb);
    head.appendChild(acts);
    head.appendChild(el("p", "hq-note", h.note || "끝내지 못한 건만 모입니다."));
    bodyEl.appendChild(head);

    if (!items.length) {
      bodyEl.appendChild(el("div", "hq-empty", "지금은 보류 업무가 없습니다 — 생성물이 1·2차 검증을 모두 통과했습니다."));
      return;
    }
    var list = el("div", "hq-list");
    items.slice(0, 40).forEach(function (it, i) {
      var row = el("div", "hq-item");
      row.appendChild(el("div", "t", (i + 1) + ". " + esc(it.title || it.id)));
      var meta = [it.platform, it.category, it.score != null ? it.score + "점" : "", it.retries ? "재시도 " + it.retries + "회" : "",
        it.at ? ago(it.at) : ""].filter(Boolean).join(" · ");
      row.appendChild(el("div", "m", esc(meta)));
      if (it.why) row.appendChild(el("div", "m", "사유 — " + esc(it.why)));
      var ab = it.checks && typeof it.checks === "object" ? Object.keys(it.checks).filter(function (k2) {
        return k2.charAt(0) !== "_" && it.checks[k2] === "fail";     /* 걸린 것만 보여 준다 */
      }).join(" · ") : "";
      if (ab) row.appendChild(el("div", "m", "절대기준 — " + esc(ab)));
      var bts = el("div", "acts");
      var b1 = el("button", "hq-btn pri", "↻ 재시도"); b1.type = "button";
      b1.addEventListener("click", function () { command("보류 " + (i + 1) + "번 재시도"); });
      var b2 = el("button", "hq-btn", "복사(피클)"); b2.type = "button";
      b2.addEventListener("click", function () { copy(pickleLine(it.title, it.why || "3단 검증 미달"), "피클 인계 문장을 복사했습니다"); });
      bts.appendChild(b1); bts.appendChild(b2);
      row.appendChild(bts);
      list.appendChild(row);
    });
    bodyEl.appendChild(list);
  }

  function renderPerf() {
    var p = D.perf || {};
    var tot = p.total || {};
    var vals = tot.by_metric || {};
    var keys = ["생산", "라이브", "게시", "접수", "응모", "완제품", "검수", "완료", "수익", "전환"]
      .filter(function (k) { return vals[k] != null; });
    var c = card("📊 성과 — 누적", "실제 기록 합계" + (p.updated_at ? " · " + ago(p.updated_at) : ""));
    var rows = el("div", "hq-bars");
    var max = 0;
    keys.forEach(function (k) { max = Math.max(max, Number(vals[k]) || 0); });
    keys.forEach(function (k) {
      var v = Number(vals[k]) || 0;
      var row = el("div", "hq-bar");
      row.innerHTML = '<div><div class="tr"><i style="width:' + (max ? Math.round(v / max * 100) : 0) + '%"></i></div>' +
        '<div style="font-size:10.5px;color:var(--ink-3,#999);margin-top:2px">' + esc(k) + '</div></div>' +
        '<div class="n">' + fmt(v) + '</div>';
      rows.appendChild(row);
    });
    if (!rows.children.length) c.appendChild(el("div", "hq-empty", "성과 기록을 읽는 중입니다 — 첫 회차가 끝나면 채워집니다."));
    else {
      c.appendChild(rows);
      if (p.note) c.appendChild(el("p", "hq-note", p.note));
    }
    bodyEl.appendChild(c);

    var s = D.seo || {};
    var l = D.live || {};
    var sm = l.summary || {};
    var k = card("🔎 클릭·색인·라이브", "구매 동선이 실제로 열리는지");
    k.appendChild(el("div", "hq-kpis", "" +
      kpi(fmt(s.pages_scanned), "색인 점검 페이지") +
      kpi(fmt(s.offers_total), "Offer(구매) 노출") +
      kpi(fmt(s.sitemap_urls), "sitemap URL") +
      kpi(fmt(sm.up) + "/" + fmt(sm.total), "라이브 정상") +
      kpi(sm.avg_ms ? sm.avg_ms + "ms" : "—", "평균 응답") +
      kpi(fmt((D.qg && D.qg.counts && D.qg.counts.scored) || ""), "이번 회차 채점")));
    bodyEl.appendChild(k);
  }

  function renderUp() {
    var up = D.up || {};
    var days = (up.days || []).slice().reverse();
    var latest = up.latest || days[0] || {};
    var head = card("⬆️ 하루 1회 자가 업그레이드", "측정 → 자동 수리 → 자동 조정 → 기록");
    head.appendChild(el("div", "hq-kpis", "" +
      kpi(latest.score != null ? latest.score : "—", "시스템 점수") +
      kpi(latest.delta == null ? "—" : (latest.delta > 0 ? "+" + latest.delta : String(latest.delta)), "전일 대비") +
      kpi(days.length ? days.length + "일" : "—", "기록 보관")));
    head.appendChild(el("p", "hq-note", up.rule || "하루 1회만 실행합니다."));
    // 6대 축 점수 — 대표 지시(2026-12-15) "100%가 되야지"의 진행을 화면에서 바로 본다.
    var ax = (latest.metrics && latest.metrics.axes) || latest.axes || {};
    var axOrder = [["function", "기능"], ["agent", "에이전트"], ["creative", "창작"], ["selfdev", "자아발전"], ["throughput", "처리능력"], ["speed", "속도"]];
    var axWrap = el("div", "hq-kpis");
    axOrder.forEach(function (pair) {
      var v = ax[pair[0]];
      if (!v) return;
      var sc = (v.score != null ? v.score : v);
      axWrap.innerHTML += kpi(sc != null ? sc + "점" : "—", pair[1]);
    });
    if (axWrap.innerHTML) head.appendChild(axWrap);
    var rb = el("div", "hq-chips"); rb.style.marginTop = "7px";
    var b = el("button", "hq-chip", "지금 업그레이드 실행"); b.type = "button";
    b.addEventListener("click", function () { command("성능 업글 실행"); });
    rb.appendChild(b); head.appendChild(rb);
    bodyEl.appendChild(head);

    if (!days.length) { bodyEl.appendChild(el("div", "hq-empty", "업그레이드 기록이 아직 없습니다 — 오늘 첫 회차가 기록합니다.")); return; }
    var list = el("div", "hq-list");
    days.slice(0, 14).forEach(function (d) {
      var row = el("div", "hq-item");
      row.appendChild(el("div", "t", d.date + " · " + (d.score != null ? d.score + "점" : "—") +
        (d.delta ? " (" + (d.delta > 0 ? "+" : "") + d.delta + ")" : "")));
      (d.actions || []).slice(0, 6).forEach(function (a) {
        row.appendChild(el("div", "m", "· [" + (a.kind || "") + "] " + (a.what || "")));
      });
      if (d.next && d.next.length) row.appendChild(el("div", "m", "다음 후보 — " + d.next.join(" / ")));
      var mt = d.metrics || {};
      var line = [];
      if (mt.quality) line.push("품질 " + fmt(mt.quality.score) + "점");
      if (mt.speed && mt.speed.median_ms) line.push("응답 " + mt.speed.median_ms + "ms");
      if (mt.engines) line.push("엔진 " + Math.round((mt.engines.rate || 0) * 100) + "%");
      if (mt.live) line.push("라이브 " + fmt(mt.live.up) + "/" + fmt(mt.live.total));
      if (line.length) row.appendChild(el("div", "m", line.join(" · ")));
      list.appendChild(row);
    });
    bodyEl.appendChild(list);
  }

  function openSpace(tab) {
    if (window.HUB && typeof window.HUB.open === "function") {
      try {
        window.HUB.open({ app: BR.app });
        if (typeof window.HUB.setTab === "function") window.HUB.setTab(tab);
        return;
      } catch (e) {}
    }
    command("현황 보고");
  }

  /* ── 명령 라우터 ────────────────────────────────────────── */
  function norm(t) { return String(t || "").replace(/^\/+/, "").replace(/\s+/g, " ").trim(); }

  function kindOf(text) {
    var t = norm(text);
    if (!t || t.length > 120) return null;
    if (/^(도움말|도움|명령|help|\?)$/i.test(t)) return "help";
    if (/(지금|바로|즉시)?\s*(회차|자동화|가동)\s*(를|을)?\s*(지금|바로|즉시|한번|한 번)?\s*(실행|돌려|돌리|돌린|가동|시작)/.test(t)) return "run";
    if (/^회차$|^실행$|^run$/i.test(t)) return "run";
    if (/(속도|모드)\s*(를|을)?\s*(표준|빠름|최대|최대속도|상시)/.test(t)) return "speed";
    if (/(성능|자가)\s*(업글|업그레이드|점검|튜닝)|업그레이드\s*(해|실행|진행|지금)/.test(t)) return "upgrade";
    if (/(피클\s*)?보류\s*(함|업무|목록|보여|확인|재시도|전부|다시)|^보류$/.test(t)) return "hold";
    if (/(신규|새)\s*(수익\s*)?(분야|수익원|섹터|트랙)/.test(t)) return "newfields";
    if (/^(현황|상태|관제|진행률|보고|요약)(\s*(보고|보여|알려|정리))?$/.test(t)) return "status";
    if (/피클\s*(에게|한테|로)\s*(넘|인계|보내|전달)/.test(t)) return "handoff";
    return null;
  }
  function isCommand(text) { return !!kindOf(text); }

  function command(text) {
    var k = kindOf(text);
    if (!k) return Promise.resolve(null);
    return route(text, k).then(function (answer) {
      say(answer, text);
      return answer;
    });
  }

  /* 채팅에서 부르는 길 — 명령이면 결과 문자열, 아니면 null */
  function route(text, kind) {
    var k = kind || kindOf(text);
    if (!k) return Promise.resolve(null);
    if (k === "help") return Promise.resolve(helpText());
    if (k === "status") return refresh(false).then(statusText);
    if (k === "hold") return holdText(text);
    if (k === "run") return doRun();
    if (k === "speed") return doSpeed(norm(text));
    if (k === "upgrade") return doUpgrade();
    if (k === "newfields") return newFieldsText();
    if (k === "handoff") return Promise.resolve("**피클 인계 문장** (복사해서 피클에게 붙여넣으세요)\n\n```\n" + pickleLine("지휘실에서 맡긴 일", "지휘실에서 처리 요청") + "\n```");
    return Promise.resolve(null);
  }

  function helpText() {
    return "**지휘실에서 바로 되는 것**\n" +
      "· `회차 지금 실행` — " + BR.center + " 무인 회차를 실제로 띄웁니다(GitHub Actions)\n" +
      "· `속도 최대` — 실행 속도를 최대(10분)로 바꾸고 다음 회차부터 적용\n" +
      "· `성능 업글 실행` — 하루 1회 자가 점검을 지금 강제 실행\n" +
      "· `보류함 보여줘` / `보류 3번 재시도` — ⏸️ 피클 보류 업무 확인·재시도\n" +
      "· `신규 수익 분야` — 이번에 새로 넣은 분야와 첫 실행\n" +
      "· `현황 보고` — 진행률·품질·보류·색인을 한 번에\n" +
      "· `피클에게 인계` — 붙여넣으면 바로 실행되는 3줄 문장\n" +
      "그 밖의 일(기획·글·광고·코드·문서·분석)은 그냥 말하면 AI가 바로 처리합니다.";
  }

  function statusText() {
    var rs = D.rs || {}, ov = rs.overall || {}, tg = D.tg || {}, c = tg.counts || {};
    var up = (D.up && D.up.latest) || {};
    var sm = (D.live && D.live.summary) || {};
    var seo = D.seo || {};
    return "**" + BR.center + " 현황** (갱신 " + (D.at ? hhmm(new Date(D.at).toISOString()) : "—") + ")\n" +
      "· 회차 — " + pct(ov.percent) + " · " + (ov.state || "대기") + (ov.done != null ? " · 생산 " + fmt(ov.done) + "/" + fmt(ov.target) : "") + "\n" +
      "· 3단 검증 — 생성 " + fmt(c.scored) + " → 100점 발행 " + fmt(c.perfect) + " · 재시도 " + fmt(c.retry) + "\n" +
      "· ⏸️ 피클 보류 " + fmt(c.hold) + "건 · 🚧 돌파 큐(로그인·접수) " + fmt(c.pickle_queue) + "건\n" +
      "· 라이브 " + fmt(sm.up) + "/" + fmt(sm.total) + " · 색인 페이지 " + fmt(seo.pages_scanned) + " · Offer " + fmt(seo.offers_total) + "\n" +
      "· 자가 업글 점수 " + (up.score != null ? up.score : "—") + (up.date ? " (" + up.date + ")" : "");
  }

  function holdText(text) {
    return refresh(false).then(function () {
      var items = (D.hold && D.hold.items) || [];
      var m = /(\d+)\s*번/.exec(text || "");
      if (m && /재시도/.test(text)) return retryHold(parseInt(m[1], 10) - 1);
      if (/전부|모두|다\s*재시도/.test(text)) return retryHold(-1);
      if (!items.length) return "⏸️ **피클 보류 업무** — 지금은 없습니다. 생성물이 1·2차 검증을 모두 통과했습니다.";
      var L = ["⏸️ **피클 보류 업무 " + items.length + "건** — 파이프라인은 여기서 멈추지 않고 다음 업무로 갑니다."];
      items.slice(0, 8).forEach(function (it, i) {
        L.push((i + 1) + ". " + (it.title || it.id) + " — " + (it.why || "사유 미기록") + (it.score != null ? " (" + it.score + "점)" : ""));
      });
      L.push("\n`보류 1번 재시도` 처럼 번호로 다시 시키면 다음 회차가 그 건부터 다시 만듭니다.");
      return L.join("\n");
    });
  }

  function retryHold(idx) {
    var items = (D.hold && D.hold.items) || [];
    var targets = idx < 0 ? items.slice(0, 5) : (items[idx] ? [items[idx]] : []);
    if (!targets.length) return Promise.resolve("그 번호의 보류 건이 없습니다 — `보류함 보여줘`로 목록을 먼저 확인해 주세요.");
    var ids = targets.map(function (x) { return x.id; });
    return putFile("data/hold-retry-request.json",
      { ids: ids, at: new Date().toISOString(), by: "지휘실" }, "chore(hq): 보류 재시도 요청")
      .then(function (w) {
        if (!w.ok) return "재시도 요청을 보내지 못했습니다(HTTP " + (w.code || "—") + ")." + noTokenHelp();
        return dispatch({ speed_mode: "turbo" }).then(function (r) {
          var head = "↻ **재시도 요청을 실제로 넣었습니다** — " + targets.length + "건(" + ids.join(", ") + ")\n";
          var body = "다음 회차가 요청 파일을 읽어 이 건부터 다시 만들고, 결과는 3단 검증을 거쳐 발행됩니다.\n";
          if (r.ok) return head + body + "· 회차를 띄웠습니다: " + actionsUrl();
          return head + body + "· 회차는 띄우지 못했습니다(다음 정기 회차에 실행됩니다) — " + actionsUrl();
        });
      });
  }

  function doRun() {
    var sp = (D.rs && D.rs.settings && D.rs.settings.speed_mode) || "turbo";
    return dispatch({ speed_mode: sp, max_parallel: 8 }).then(function (r) {
      if (r.ok) {
        setTimeout(function () { refresh(true); }, 20000);
        return "✅ **회차를 실제로 띄웠습니다** (" + BR.center + " · " + sp + " · 8트랙)\n" +
          "1~2분 뒤 현황이 갱신됩니다.\n· 진행 보기: " + actionsUrl() + "\n· 검증은 생성 → 캡틴·믿음 1차 → 피클 2차 → 100점만 발행 순서로 돕니다.";
      }
      if (r.code === 401 || r.code === 403) return "실행 요청이 거부됐습니다(HTTP " + r.code + ") — 토큰에 `actions:write` 권한이 필요합니다.\n· 바로 보기: " + actionsUrl();
      if (r.code === 404) return "워크플로를 찾지 못했습니다(" + WF + "). 저장소 이름·권한을 확인해 주세요.";
      return "실행을 띄우지 못했습니다(HTTP " + (r.code || "—") + ")." + noTokenHelp();
    });
  }

  function doSpeed(text) {
    var m = /표준|빠름|최대|상시/.exec(text || "");
    var label = m ? m[0] : "최대";
    var mode = label === "표준" ? "standard" : label === "빠름" ? "fast" : label === "상시" ? "always" : "turbo";
    var span = { standard: "30분", fast: "15분", turbo: "10분", always: "5분" }[mode];
    return putSettings({ speed_mode: mode, always_run: true }).then(function (r) {
      if (r.ok) return "⚡ 속도를 **" + label + "(" + span + " 간격)**으로 바꿔 저장했습니다 — 다음 회차부터 적용됩니다.";
      return "속도 설정을 저장하지 못했습니다(HTTP " + (r.code || "—") + ")." + noTokenHelp();
    });
  }

  function doUpgrade() {
    return putFile("data/upgrade-request.json",
      { at: new Date().toISOString(), by: "지휘실", force: true }, "chore(hq): 성능 업글 요청")
      .then(function (w) {
        if (!w.ok) return "업그레이드 요청을 보내지 못했습니다(HTTP " + (w.code || "—") + ")." + noTokenHelp();
        return dispatch({ speed_mode: "turbo" }).then(function (r) {
          setTimeout(function () { refresh(true); }, 25000);
          var head = "⬆️ **하루 1회 자가 업그레이드를 지금 실행하도록 넣었습니다** — 측정 → 자동 수리 → 자동 조정 → 기록.\n";
          return head + (r.ok ? "· 회차를 띄웠습니다: " + actionsUrl() : "· 회차는 띄우지 못했습니다(다음 정기 회차에 실행됩니다) — " + actionsUrl()) +
            "\n결과는 ⬆️ 업그레이드 탭에 이력으로 남습니다.";
        });
      });
  }

  function newFieldsText() {
    return getJSON("new-sectors.json").then(function (d) {
      var list = (d && d.sectors) || [];
      var L = ["🌍 **신규 수익 분야** — 이번에 " + BR.center + " 트랙·카탈로그에 넣은 분야입니다."];
      if (!list.length) {
        L.push("· 해외 B2B 자동화 템플릿(Gumroad) · 브라우저 확장(Edge Add-ons 무료 등록) · 노션·구글시트 번들");
        L.push("· 기업·기관 AI 도입 지원사업 제안서 · 고단가 제휴·리드젠(CPA) · 영문 뉴스레터 리커링");
      } else {
        list.forEach(function (s) { L.push("· " + s.name + " — " + s.why); });
      }
      L.push("\n지금 회차를 띄워 바로 생산하게 하려면 `회차 지금 실행`이라고 하세요.");
      return L.join("\n");
    });
  }

  /* 채팅에 결과를 남긴다 — 각 앱이 정한 연결점 사용 */
  function say(text, question) {
    try {
      if (typeof CFG.say === "function") { CFG.say(text, question); return; }
      if (typeof window.__HQ_SAY__ === "function") { window.__HQ_SAY__(text, question); return; }
      if (typeof window.NH_CHAT_SAY === "function") { window.NH_CHAT_SAY(text, question); return; }
    } catch (e) {}
    toast(String(text || "").slice(0, 80));
  }

  /* ── 부트 ───────────────────────────────────────────────── */
  function boot() {
    buildDeck();
    var b = document.getElementById("hqGo");
    if (b) b.addEventListener("click", function () { enter(); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && MODE === "hq" && !document.querySelector(".hub.on, .hub-detail.on")) exit();
    });
    refresh(false);
    setInterval(function () { if (!document.hidden) refresh(true); }, 60000);
    if (CFG.homeOnLoad) {
      setTimeout(function () { if (CFG.onHome) { try { CFG.onHome(); } catch (e) {} } }, 80);
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  window.HQ = {
    version: "1.0.0",
    enter: enter, exit: exit, isOpen: isOpen,
    route: function (t) { return route(t); },
    isCommand: isCommand,
    command: command,
    refresh: function () { return refresh(true); },
    say: say, pickleLine: pickleLine, copy: copy,
    brand: BR,
    data: function () { return D; }
  };
})();
