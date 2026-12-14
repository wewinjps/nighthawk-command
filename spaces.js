/* 새벽엔진 AI 커맨드 센터 — 공간 로직 (2026-12-12 개편)
   ┌ 📱 내 앱 : 앱은 '지시한 것만' 움직인다. 앱별 지시 → 그 앱의 수정안/코드/문구.
   ├ 💼 수익 업무 : 8개 구성 카드. ▶ 지금 우선 실행 = 그 구성만 집중한 지시 + 우선 큐 기록.
   ├ 📋 업무 보고 : 당일(완료·업로드 대기) / 🗂️ 전체(일자별) — data/daily-reports/*.json
   └ 🎁 피클 친구추천 : 링크 저장 슬롯(앱에서 발급) — 이 기기에만 저장.
   의존성 0. AI는 window.NH_AI(믿음AI와 같은 키 저장소)를 쓴다. */
(function () {
  "use strict";
  var D = window.NH || {};
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var K = { ref: "nh.referral.v1", queue: "nh.priority.v1", done: "nh.done.v1" };
  var LIVE = { items: [], production: null, at: "", loaded: false, slot: null };
  var busy = false;

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function get(k, d) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } }
  function set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } }
  function toast(m) { if (window.NH_UI && window.NH_UI.toast) window.NH_UI.toast(m); }
  function kstToday() {
    var f = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit" });
    return f.format(new Date());   // en-CA → YYYY-MM-DD
  }
  function kstWhen(iso) {
    try {
      return new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(iso));
    } catch (e) { return String(iso || ""); }
  }
  function ai() { return window.NH_AI || null; }
  function copyText(t, msg) {
    var s = String(t || "");
    var done = function () { toast(msg || "복사했습니다"); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(s).then(done).catch(function () { fallback(); });
    } else { fallback(); }
    function fallback() {
      var ta = document.createElement("textarea");
      ta.value = s; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.top = "-1000px";
      document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); done(); } catch (e) { toast("복사할 수 없습니다 — 길게 눌러 선택하세요"); }
      ta.remove();
    }
  }

  /* ── 데이터 ── */
  function loadContent(cb) {
    if (LIVE.loaded) { if (cb) cb(); return; }
    fetch("data/auto-content.json?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) {
        LIVE.items = (d && d.items) || [];
        LIVE.production = (d && d.production) || null;
        LIVE.at = (d && d.generated_at) || "";
        LIVE.slot = d && d.slot != null ? d.slot : null;
        LIVE.daily = (d && d.daily_report) || null;
        LIVE.index = (d && (d.reports_index || d.reportsIndex)) || null;
        LIVE.loaded = true;
        if (cb) cb();
      })
      .catch(function () { LIVE.loaded = true; if (cb) cb(); });
  }
  function itemsOf(rev) {
    if (!rev) return [];
    var cats = rev.cats || [], tracks = rev.tracks || [];
    return LIVE.items.filter(function (it) {
      var c = it.category || "brief";
      if (cats.indexOf(c) < 0) return false;
      if (!tracks.length) return true;
      return tracks.some(function (t) { return String(it.track || "").indexOf(t) >= 0; });
    });
  }

  /* ── AI 프롬프트 ── */
  function ipBlock(spaceId) {
    if (spaceId !== "contest") return "";
    var P = (D.ipPolicy || {});
    return "\n[공모전·지원사업 산출물 — 이때만 적용]\n" +
      "· 산출물 끝에 권리 고지를 글자 그대로 넣습니다: \"" + (P.notice || "지적재산권·아이디어·사업권·법적 승계권은 100% 창작자 장평세(대표)와 ㈜선행에 귀속됩니다.") + "\"\n" +
      "· 주최 측에 권리 귀속·양도·독점·2차 이용·출품만으로 이전 조항이 있으면 제출·접수·서명·메일을 진행하지 말고 대표에게 먼저 묻습니다.";
  }
  function spaceSystem(spaceId, spaceLabel, spaceRule) {
    // 믿음AI 5.5.0 과 같은 프롬프트(NH.captainRules)를 그대로 쓰고, 그 뒤에 이 공간의 규칙만 덧붙인다.
    var R = (D.captainRules) || {};
    return [
      R.base || "당신은 '믿음AI'입니다. 한 사람의 일과 아이디어를 함께 키우고 끝까지 처리하는 AI 비서입니다.",
      "[지금 업무 공간] " + spaceLabel,
      spaceRule ? "[이 공간의 규칙] " + spaceRule : "",
      R.creative || "",
      R.agent || "",
      "[출력 조건]",
      "- 한국어 마크다운. 바로 복사해 쓸 수 있는 완성본.",
      "- 표가 유용한 곳에는 표를 쓴다.",
      "- 실명·계좌·주민번호 같은 민감정보는 쓰지 않는다. 브랜드명은 '머니아카이브랩'만 쓴다.",
      ipBlock(spaceId)
    ].filter(Boolean).join("\n");
  }
  function ask(title, system, user, onDone) {
    var A = ai();
    if (!A) { toast("믿음AI 엔진이 아직 준비되지 않았습니다"); return; }
    if (!A.engines().length) {
      openSheet(title, '<p class="hint">무료 AI 키가 없습니다. <b>오토파일럿 → 1. 키 연결</b>에서 Gemini·Groq·OpenRouter 중 하나를 넣으면 바로 답합니다.</p>', []);
      return;
    }
    if (busy) { toast("아직 생성 중입니다"); return; }
    busy = true;
    openSheet(title, '<div class="d-run"><i class="sdot run"></i><span>믿음AI가 만드는 중…</span></div>', []);
    (A.callEnsemble || A.callAI)(system, user).then(function (res) {
      // ✨ 2단 추론·문체 정제 — 1차 답을 최상위 무료 모델이 한 번 더 다듬는다.
      return (A.polish ? A.polish(system, user, res && res.text) : Promise.resolve(null))
        .catch(function () { return null; })
        .then(function (pol) {
      var clean = A.sanitize ? A.sanitize(pol ? pol.text : res.text) : { text: (pol ? pol.text : res.text), hits: 0 };
      busy = false;
      var body = '<div class="rep-md">' + mdToHtml(clean.text) + '</div>' +
        '<p class="hint">' + esc((res.engine || "AI") + (pol ? " · ✍️ 문체 정제" : "")) + (clean.hits ? " · 위험 표현 " + clean.hits + "건 자동 교정" : "") + "</p>";
      openSheet(title, body, [
        { label: "복사", fn: function () { copyText(clean.text, "결과를 복사했습니다"); } },
        { label: "🤖 피클에게 넘기기", fn: function () { copyText(pickleLine(title, clean.text), "피클에 보낼 요청을 복사했습니다"); } }
      ], clean.text);
      if (onDone) onDone(clean.text);
        });
    }).catch(function (err) {
      busy = false;
      openSheet(title, '<div class="d-err"><b>실패</b><span>' + esc(String((err && err.message) || err)).replace(/\n/g, "<br>") + "</span></div>", [
        { label: "🤖 피클에게 넘기기", fn: function () { copyText(pickleLine(title, String((err && err.message) || err)), "피클에 보낼 요청을 복사했습니다"); } }
      ]);
    });
  }
  function pickleLine(title, text) {
    return "[피클] 새벽엔진 · " + title + "\n" +
      "· 지금 상태: " + String(text || "").replace(/\s+/g, " ").slice(0, 300) + "\n" +
      "· 부탁: 위 결과로 실제 사이트에 올리고(또는 믿음 수정안을 적용하고) 결과 링크만 정리해줘. 조건 0원·전화 금지·권리는 대표 유지.";
  }

  /* 아주 작은 마크다운 → HTML (chat.js와 같은 규칙의 축소판) */
  function mdToHtml(md) {
    var lines = String(md || "").replace(/\r/g, "").split("\n");
    var out = [], list = null, table = [];
    function inline(s) {
      return esc(s)
        .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/(https?:\/\/[^\s<>"')]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
    }
    function flushList() { if (list) { out.push("<ul>" + list.map(function (x) { return "<li>" + inline(x) + "</li>"; }).join("") + "</ul>"); list = null; } }
    function flushTable() {
      if (!table.length) return;
      var rows = table.filter(function (r) { return !/^\s*\|[\s|:-]+\|\s*$/.test(r); })
        .map(function (r) { return r.trim().replace(/^\||\|$/g, "").split("|").map(function (c) { return c.trim(); }); });
      if (rows.length) {
        var t = "<table><thead><tr>" + rows[0].map(function (c) { return "<th>" + inline(c) + "</th>"; }).join("") + "</tr></thead><tbody>";
        rows.slice(1).forEach(function (r) { t += "<tr>" + r.map(function (c) { return "<td>" + inline(c) + "</td>"; }).join("") + "</tr>"; });
        out.push(t + "</tbody></table>");
      }
      table = [];
    }
    lines.forEach(function (l) {
      if (/^\s*\|/.test(l)) { flushList(); table.push(l); return; }
      flushTable();
      var m = l.match(/^\s*[-*]\s+(.*)$/);
      if (m) { (list = list || []).push(m[1]); return; }
      flushList();
      if (/^\s*#{1,6}\s+/.test(l)) { out.push("<h4>" + inline(l.replace(/^\s*#{1,6}\s+/, "")) + "</h4>"); return; }
      if (/^\s*$/.test(l)) return;
      out.push("<p>" + inline(l) + "</p>");
    });
    flushList(); flushTable();
    return out.join("");
  }

  /* ── 결과 시트 ── */
  function sheetEl() {
    var el = $("#nhSheet");
    if (el) return el;
    el = document.createElement("div");
    el.id = "nhSheet";
    el.className = "nh-sheet";
    el.hidden = true;
    el.innerHTML = '<div class="nh-sheet-bg" data-close="1"></div>' +
      '<div class="nh-sheet-card" role="dialog" aria-modal="true">' +
        '<div class="nh-sheet-head"><b id="nhSheetTitle">결과</b><button type="button" class="btn-mini icon" data-close="1" aria-label="닫기">✕</button></div>' +
        '<div class="nh-sheet-body" id="nhSheetBody"></div>' +
        '<div class="nh-sheet-foot" id="nhSheetFoot"></div>' +
      '</div>';
    document.body.appendChild(el);
    el.addEventListener("click", function (e) {
      if (e.target && e.target.getAttribute("data-close")) closeSheet();
    });
    return el;
  }
  var lastText = "";
  function openSheet(title, html, actions, rawText) {
    var el = sheetEl();
    lastText = rawText || lastText;
    $("#nhSheetTitle", el).textContent = title || "결과";
    $("#nhSheetBody", el).innerHTML = html || "";
    var foot = $("#nhSheetFoot", el);
    foot.innerHTML = "";
    (actions || []).forEach(function (a) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "btn-mini" + (a.accent === false ? "" : " accent");
      b.textContent = a.label;
      b.addEventListener("click", function () { a.fn(); });
      foot.appendChild(b);
    });
    var c = document.createElement("button");
    c.type = "button"; c.className = "btn-mini"; c.textContent = "닫기";
    c.addEventListener("click", closeSheet);
    foot.appendChild(c);
    el.hidden = false;
    document.body.classList.add("sheet-open");
    el.querySelector(".nh-sheet-card").scrollTop = 0;
  }
  function closeSheet() {
    var el = $("#nhSheet");
    if (el) el.hidden = true;
    document.body.classList.remove("sheet-open");
  }

  /* ── 📱 내 앱 런처 (#30083) — 전체 앱·홈피를 한눈에, 열기·복사 버튼 ── */
  function renderLauncher() {
    var box = $("#appLauncher");
    if (!box) return;
    var apps = D.apps || [];
    box.innerHTML = apps.map(function (a, i) {
      var home = a.home || a.url;
      return '<div class="launch-row">' +
        '<span class="launch-no">' + (i + 1) + '</span>' +
        '<span class="launch-main"><b>' + esc(a.name) + '</b>' +
          '<small>' + esc(a.sub) + '</small>' +
          '<code>' + esc(home) + '</code></span>' +
        '<span class="launch-tiers">' +
          '<a class="app-tier t-home" href="' + esc(home) + '" target="_blank" rel="noopener">🌐 홈피</a>' +
          (a.pwa ? '<a class="app-tier t-app" href="' + esc(a.pwa) + '" target="_blank" rel="noopener">📱 앱</a>' : '<span class="app-tier is-off">📱 앱</span>') +
          (a.admin ? '<a class="app-tier t-admin" href="' + esc(a.adminUrl) + '" target="_blank" rel="noopener" title="관리자모드 — 공통 비번은 앱 화면에서 입력">🔑 관리자모드</a>' : '<span class="app-tier is-off">🔑 없음</span>') +
        '</span>' +
        '<span class="launch-acts">' +
          '<a class="btn-mini" href="' + esc(home) + '" target="_blank" rel="noopener">🔗 열기</a>' +
          '<button type="button" class="btn-mini" data-copy="' + esc(home) + '">📋 링크 복사</button>' +
        '</span>' +
      '</div>';
    }).join("");
    $$("[data-copy]", box).forEach(function (b) {
      b.addEventListener("click", function () {
        copyText(b.getAttribute("data-copy"), "링크를 복사했습니다");
        b.classList.add("is-copied");
        setTimeout(function () { b.classList.remove("is-copied"); }, 1200);
      });
    });
  }

  /* ── 📱 내 앱 ── */
  function initAppSpace() {
    var sel = $("#appPick");
    if (!sel) return;
    var apps = (D.apps || []);
    sel.innerHTML = apps.map(function (a) { return '<option value="' + esc(a.name) + '">' + esc(a.name) + "</option>"; }).join("");
    var note = $("#appSpaceNote");
    if (note) note.textContent = (D.appRules && D.appRules.rule) || "";
    var run = $("#appRun");
    if (run) run.addEventListener("click", function () { runAppAsk(); });
    var ta = $("#appAsk");
    if (ta) ta.addEventListener("keydown", function (e) {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); runAppAsk(); }
    });
  }
  function runAppAsk(appName, text) {
    var sel = $("#appPick"), ta = $("#appAsk");
    var name = appName || (sel ? sel.value : "");
    var q = (text != null ? text : (ta ? ta.value : "")).trim();
    if (!name) { toast("앱을 고르세요"); return; }
    if (!q) { toast("지시할 내용을 적어 주세요"); if (ta) ta.focus(); return; }
    var rule = ((D.appRules && D.appRules.items) || {})[name] || "";
    var sys = spaceSystem("apps", "📱 내 앱 · " + name,
      "지시받은 앱 하나의 다음 수정(화면·문구·기능·버그)을 바로 적용할 수 있는 형태로 낸다: 무엇을 어느 화면·파일에서 어떻게 바꾸는지, 바뀐 문구·코드 원문까지. 앱 가동 감시·경비 보고는 하지 않는다. 앱 안에 광고·결제 수익을 넣자는 제안은 하지 않는다. " + rule);
    var user = "[앱] " + name + "\n[대표 지시]\n" + q + "\n\n[출력]\n- 바꿀 화면·파일과 위치\n- 바뀐 문구 또는 코드 원문(그대로 붙여넣을 수 있게)\n- 적용 후 확인할 것 1줄";
    ask("📱 " + name + " — 즉시 적용안", sys, user);
  }
  window.NH_SPACES_INSTRUCT = function (appName) {
    if (window.NH_UI) window.NH_UI.showView("apps");
    var sel = $("#appPick");
    if (sel) sel.value = appName;
    var sec = $("#appSpaceBlock");
    if (sec) sec.scrollIntoView({ behavior: "smooth", block: "center" });
    setTimeout(function () { var ta = $("#appAsk"); if (ta) ta.focus(); }, 260);
  };
  window.NH_SPACES_PRIORITY = function (revId) { runPriority(revId); };

  /* ── 💼 수익 업무 ── */
  function renderRevenue() {
    var box = $("#revGrid");
    if (!box) return;
    var revs = D.revenue || [];
    box.innerHTML = "";
    revs.forEach(function (rev) {
      var got = itemsOf(rev);
      var card = document.createElement("article");
      card.className = "rev-card card" + (rev.focus ? " is-focus" : "");
      card.setAttribute("data-rev", rev.id);
      var list = got.length
        ? got.slice(0, 4).map(function (it) { return '<li><span class="tagchip">' + esc(it.track || it.category || "") + '</span> ' + esc(it.title) + "</li>"; }).join("")
        : '<li class="hint">다음 회차에 이 구성의 카드가 채워집니다.</li>';
      var quotaRows = (rev.quota && rev.quota.length)
        ? '<details class="rev-quota"><summary>🚦 채널별 하루 상한(자동화 미탐지 기준)</summary><table><thead><tr><th>채널</th><th>1일</th><th>간격</th></tr></thead><tbody>' +
          rev.quota.map(function (q) { return "<tr><td>" + esc(q[0]) + "</td><td>" + esc(q[1]) + "</td><td>" + esc(q[2]) + "</td></tr>"; }).join("") +
          "</tbody></table></details>"
        : "";
      card.innerHTML =
        '<div class="rev-head"><span class="rev-no">' + esc(rev.no) + '</span>' +
          '<h3>' + esc(rev.emoji + " " + rev.name) + '</h3>' +
          (rev.focus ? '<span class="focus-badge">🔥 ' + esc(rev.focus) + '</span>' : "") +
          '<span class="chip">' + (got.length ? "이번 회차 " + got.length + "건" : "자동 대기") + '</span></div>' +
        '<p class="rev-sub">' + esc(rev.sub) + '</p>' +
        '<ul class="rev-items">' + list + "</ul>" +
        '<div class="rev-meta"><span><b>올릴 곳</b> ' + esc(rev.sites) + '</span><span><b>수익 구조</b> ' + esc(rev.money) + '</span></div>' +
        '<div class="rev-safe"><b>🚦 업로드 안전선</b> ' + esc(rev.safety || "사이트별 1일 한도·발행 간격·중복 회피·법적 무결점") + '</div>' +
        quotaRows +
        '<div class="rev-actions">' +
          '<button type="button" class="btn-mini accent" data-priority="' + esc(rev.id) + '">▶ 지금 우선 실행</button>' +
          '<button type="button" class="btn-mini" data-askrev="' + esc(rev.id) + '">지시 직접 쓰기</button>' +
          '<button type="button" class="btn-mini" data-actions="' + esc(rev.id) + '">⚡ Actions 지금 실행</button>' +
        "</div>";
      box.appendChild(card);
    });
    $$("[data-priority]", box).forEach(function (b) {
      b.addEventListener("click", function () { runPriority(b.getAttribute("data-priority")); });
    });
    // 공통 안전 기준 — 접어서 맨 아래에 둔다(중점 구성이 첫 칸에 오게)
    var rule = D.uploadRule || null;
    if (rule && rule.lines && rule.lines.length) {
      var det = document.createElement("details");
      det.className = "card upload-rule";
      det.innerHTML = "<summary><b>🚦 " + esc(rule.title || "사이트별 업로드 안전 기준") + "</b><span>모든 트랙 공통 · 눌러서 보기</span></summary>" +
        "<ul>" + rule.lines.map(function (l) { return "<li>" + esc(l) + "</li>"; }).join("") + "</ul>";
      box.appendChild(det);
    }
    $$("[data-askrev]", box).forEach(function (b) {
      b.addEventListener("click", function () { askRevenue(b.getAttribute("data-askrev"), true); });
    });
    $$("[data-actions]", box).forEach(function (b) {
      b.addEventListener("click", function () { triggerActions(); });
    });
  }
  function revById(id) { return (D.revenue || []).filter(function (r) { return r.id === id; })[0]; }
  function priorityQueue() { return get(K.queue, []); }
  function addPriority(rec) {
    var q = priorityQueue();
    q.unshift(rec);
    set(K.queue, q.slice(0, 60));
  }
  function askRevenue(id, forceAsk) {
    var rev = revById(id);
    if (!rev) return;
    if (forceAsk) {
      openSheet("💼 " + rev.name + " — 지시", '<p class="hint">이 구성에만 적용할 지시를 그대로 보냅니다. 비워 두면 기본 지시가 들어갑니다.</p>' +
        '<textarea id="revAskBox" class="rev-ask" rows="4" placeholder="' + esc(rev.ask) + '"></textarea>',
        [{ label: "▶ 이 지시로 실행", fn: function () {
          var t = $("#revAskBox"); var q = t ? t.value.trim() : "";
          closeSheet(); runPriority(id, q || rev.ask);
        } }]);
      return;
    }
    runPriority(id);
  }
  function runPriority(id, overrideAsk) {
    var rev = revById(id);
    if (!rev) return;
    var got = itemsOf(rev);
    var mine = (overrideAsk || rev.ask || "").trim();
    var sys = spaceSystem(id, rev.no + " " + rev.name,
      "이 구성만 다룬다. 올릴 곳: " + rev.sites + ". 수익 구조: " + rev.money +
      ". 업로드 안전선: " + rev.safety + ". 한도·간격을 지키고, 게시·로그인 버튼은 사람이 누른다.");
    var user = [
      "[수익 업무 구성] " + rev.no + " " + rev.name + " — " + rev.sub,
      got.length ? "[이번 회차 카드]\n" + got.map(function (it) { return "- " + it.title + (it.up ? " (올릴 곳: " + it.up.site + ")" : ""); }).join("\n") : "[이번 회차 카드] 없음 — 지금 재료로 새로 만든다",
      "[업로드 안전선] " + (rev.safety || "") + " — 일일 한도·발행 간격·중복 금지를 지키고, 게시는 사람이 한다.",
      "[대표 지시]\n" + mine,
      "[출력]\n- 오늘 바로 할 일 1개(무엇을·어디에·어떤 순서로)\n- 붙여넣을 완성본(제목·본문·태그·고지까지)\n- 올린 뒤 확인할 것 1줄"
    ].join("\n\n");
    addPriority({ at: new Date().toISOString(), revId: id, no: rev.no, name: rev.name, ask: mine.slice(0, 200), status: "우선 실행" });
    var title = rev.no + " " + rev.name + " — 우선 실행";
    ask(title, sys, user, function (text) {
      addPriority({ at: new Date().toISOString(), revId: id, no: rev.no, name: rev.name, status: "결과 나옴", output: String(text || "").slice(0, 200) });
      renderReports();
    });
  }
  function triggerActions() {
    var tok = "";
    try { tok = (localStorage.getItem("cap.gh.pat") || localStorage.getItem("nh.gh.pat") || localStorage.getItem("mas.ghKey") || "").trim(); } catch (e) { tok = ""; }
    if (!tok) {
      openSheet("⚡ Actions 지금 실행", '<p class="hint">GitHub 토큰이 없어 이 기기에서 바로 실행할 수 없습니다.<br>' +
        '① 아래 요청을 복사해 피클에게 보내면 피클이 <b>autopilot.yml</b>을 바로 돌립니다.<br>' +
        '② 또는 토큰을 넣으면 이 버튼이 직접 실행합니다(저장소 Actions 쓰기 권한 필요).</p>',
        [{ label: "🤖 피클에게 넘기기", fn: function () {
          copyText("[피클] 새벽엔진 autopilot.yml 지금 1회 실행해줘 — wewinjps/nighthawk-command, workflow_dispatch(ref: main). 실행 뒤 data/daily-reports·auto-content.json 반영 확인해서 결과만 알려줘.", "복사했습니다");
        } }]);
      return;
    }
    openSheet("⚡ Actions 지금 실행", '<p class="hint">autopilot.yml을 지금 1회 실행합니다…</p>', []);
    fetch("https://api.github.com/repos/wewinjps/nighthawk-command/actions/workflows/autopilot.yml/dispatches", {
      method: "POST",
      headers: { Authorization: "Bearer " + tok, Accept: "application/vnd.github+json", "Content-Type": "application/json" },
      body: JSON.stringify({ ref: "main" })
    }).then(function (r) {
      if (r.status === 204) openSheet("⚡ Actions 지금 실행", '<p>실행을 요청했습니다. 2~3분 뒤 <b>📋 업무 보고</b>에 새 회차가 쌓입니다.</p>', []);
      else openSheet("⚡ Actions 지금 실행", '<p class="hint">요청이 거부됐습니다(HTTP ' + r.status + '). 토큰 권한(Actions: write)을 확인하거나 피클에게 넘기세요.</p>', []);
    }).catch(function (e) {
      openSheet("⚡ Actions 지금 실행", '<p class="hint">연결 실패: ' + esc(String(e && e.message || e)) + "</p>", []);
    });
  }

  /* ── 🎁 피클 친구추천 ── */
  function renderReferral() {
    var box = $("#refBox");
    if (!box) return;
    var info = (D.referral || {});
    // 🔗 단일 진실 원천(referral.js → data/referral-config.json)이 있으면 그 값을 먼저 쓴다.
    //    대시보드 ⚙️설정에서 코드를 바꾸면 이 칸도 같이 바뀐다.
    var saved = (window.NH_REF && window.NH_REF.get ? window.NH_REF.get().url : "") || get(K.ref, info.savedLink || "");
    box.innerHTML =
      '<div class="ref-row"><label for="refLink">내 추천 링크</label>' +
        '<input id="refLink" type="url" inputmode="url" placeholder="https://... (피클 앱에서 복사)" value="' + esc(saved) + '">' +
        '<button type="button" class="btn-mini accent" id="refSave">저장</button></div>' +
      '<div class="ref-row"><span class="ref-now" id="refNow">' + (saved ? '저장됨: <a href="' + esc(saved) + '" target="_blank" rel="noopener">' + esc(saved) + "</a>" : "아직 저장된 링크가 없습니다.") + '</span></div>' +
      '<p class="hint"><b>어디서 받나요</b> ' + esc(info.where || "") + "<br><b>보상</b> " + esc(info.reward || "") +
      "<br><b>확인</b> " + esc(info.checked || "") +
      "<br><b>7일 점검 주기</b> " + esc(refCycleLine()) + "</p>" +
      '<div class="rev-actions"><button type="button" class="btn-mini" id="refAsk">🎁 추천 문구 3종 만들기</button>' +
      '<a class="btn-mini" href="https://wepickle.app" target="_blank" rel="noopener">피클 앱 열기 ↗</a></div>';
    var save = $("#refSave");
    if (save) save.addEventListener("click", function () {
      var v = ($("#refLink") || {}).value || "";
      v = String(v).trim();
      if (v && !/^https?:\/\//.test(v)) { toast("https:// 로 시작하는 주소만 저장합니다"); return; }
      set(K.ref, v);
      renderReferral();
      toast(v ? "추천 링크를 이 기기에 저장했습니다" : "저장을 비웠습니다");
    });
    var b = $("#refAsk");
    if (b) b.addEventListener("click", function () {
      var link = get(K.ref, "");
      var rev = revById("referral") || { ask: "" };
      var sys = spaceSystem("referral", "🎁 피클 친구추천",
        "내 추천 링크를 넣어 3곳에 올릴 문구를 만든다. 링크가 없으면 '[내 추천 링크]' 자리표시자로 두고 게시하지 말라고 적는다. 보상은 '친구가 초대 링크로 가입을 마치면 양쪽에 전체 초기화 티켓'으로만 쓴다.");
      var user = "[대표 지시]\n" + (rev.ask || "피클 친구추천 문구 3종을 만들어 주세요.") +
        "\n\n[내 추천 링크] " + (link || (D.referral || {}).savedLink || "");
      ask("🎁 피클 친구추천 문구", sys, user);
    });
  }

  /* ── 📋 업무 보고 ── */
  /* 7일 주기 다음 점검일 — data.js referral.anchor / checkDays 기준 */
  function refCycleLine() {
    var info = (D.referral || {});
    var days = info.checkDays || 7;
    var anchor = info.anchor || "";
    if (!anchor) return (info.how || "");
    var am = String(anchor).split("-");
    if (am.length !== 3) return (info.how || "");
    var t = new Date(Date.UTC(+am[0], (+am[1]) - 1, +am[2]));   // 앵커는 KST 날짜 그대로
    if (isNaN(t.getTime())) return (info.how || "");
    var kst = new Date(Date.now() + 9 * 3600 * 1000);           // 기기 시간대와 무관하게 KST 날짜로 센다
    var today = new Date(Date.UTC(kst.getUTCFullYear(), kst.getUTCMonth(), kst.getUTCDate()));
    var gap = Math.round((today - t) / 86400000);
    if (gap < 0) gap = 0;
    var left = (days - (gap % days)) % days;
    var next = new Date(today.getTime() + left * 86400000);
    var label = next.getUTCFullYear() + "-" + ("0" + (next.getUTCMonth() + 1)).slice(-2) + "-" + ("0" + next.getUTCDate()).slice(-2);
    return (left === 0 ? "오늘입니다 — 링크를 새 창에서 열어 확인하세요(" + label + ")" : label + " (주기 " + ((gap % days) + 1) + "/" + days + "일차)") +
      " · " + (info.how || "");
  }

  /* ── 🛍️ 해외 제휴·광고수익 무인화 파이프라인 ── */
  function renderAffiliate() {
    var box = $("#affBox");
    if (!box) return;
    var P = (D.affiliatePipeline || {});
    if (!P.networks) { box.innerHTML = ""; return; }
    var A = P.amazon || {};
    var rows = (P.networks || []).map(function (n) {
      return "<tr><td><b>" + esc(n[0]) + "</b></td><td>" + esc(n[2]) + "</td><td>" + esc(n[3]) + "</td><td>" + esc(n[4]) + "</td></tr>";
    }).join("");
    var sites = (P.sites || []).map(function (s) {
      return '<li><a href="' + esc(s[4]) + '" target="_blank" rel="noopener"><b>' + esc(s[0]) + "</b></a> — " + esc(s[1]) +
        ' <span class="tagchip">' + esc(s[2]) + "</span> <span class=\"hint\">" + esc(s[3]) + "</span></li>";
    }).join("");
    box.innerHTML =
      '<p class="hint">' + esc(P.asOf || "") + " · 전부 0원으로 시작하고, 로그인·신청 버튼은 사람이 누릅니다.</p>" +
      '<ol class="aff-steps">' + (P.steps || []).map(function (t) { return "<li>" + esc(t) + "</li>"; }).join("") + "</ol>" +
      '<div class="aff-amazon card">' +
        '<div class="rev-head"><h3>📦 ' + esc(A.name || "Amazon Associates") + '</h3><span class="chip">승인 = 180일 내 3건 판매</span></div>' +
        '<ul class="rev-items">' +
          "<li><b>승인</b> " + esc(A.approval || "") + "</li>" +
          "<li><b>사이트 기준</b> " + esc(A.siteRule || "") + "</li>" +
          "<li><b>정산</b> " + esc(A.pay || "") + "</li>" +
          "<li><b>한국 계좌</b> " + esc(A.payKr || "") + "</li>" +
          "<li><b>금지</b> " + esc(A.rules || "") + "</li>" +
        "</ul>" +
        '<div class="rev-actions"><a class="btn-mini accent" href="' + esc(A.url || "https://affiliate-program.amazon.com") + '" target="_blank" rel="noopener">Amazon Associates 열기 ↗</a></div>' +
      "</div>" +
      '<div class="aff-table-wrap"><table class="aff-table"><thead><tr><th>프로그램</th><th>요율</th><th>정산</th><th>메모</th></tr></thead><tbody>' +
        rows + "</tbody></table></div>" +
      '<h4 class="aff-h4">추가 판매·광고수익 사이트</h4><ul class="aff-sites">' + sites + "</ul>" +
      '<div class="rev-safe"><b>🚦 안전선</b> ' + (P.safety || []).map(esc).join(" · ") + "</div>";
  }

  var REP = { tab: "today", day: "", index: null, actor: "전체" };
  function actorPass(item) {
    if (REP.actor === "전체") return true;
    var A = window.NH_ACTOR;
    if (!A) return true;
    var k = A.of(item);
    if (k === A.norm(REP.actor)) return true;
    return A.madeOf(item) === A.norm(REP.actor);
  }
  function fetchJson(url) {
    return fetch(url + "?t=" + Date.now(), { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }
  function renderReports() {
    var todayBox = $("#repToday"), allBox = $("#repAll");
    if (!todayBox) return;
    if (allBox) allBox.hidden = REP.tab !== "all";
    todayBox.hidden = REP.tab !== "today";
    if (REP.tab === "today") renderToday(); else renderAllDays();
  }
  function doneRow(e) {
    var isAuto = e.kind === "자동";
    var A = window.NH_ACTOR;
    return '<li class="rep-done-row' + (isAuto ? " is-auto" : "") + '">' +
      '<span class="rep-done-top">' + (A ? A.badge(A.of(e), { xs: true }) : "") +
        (A && A.madeOf(e) !== A.of(e) ? A.badge(A.madeOf(e), { xs: true, made: true }) : "") +
        '<span class="tagchip">' + esc(e.bundle || e.track || "업무") + "</span>" +
        (isAuto ? '<span class="rep-kind">자동</span>' : "") + "</span>" +
      '<b>' + esc(e.title) + '</b>' +
      '<span class="rep-done-meta">' + esc(e.status || "") + (e.at ? " · " + esc(kstWhen(e.at)) : "") + "</span>" +
      (e.evidence ? '<span class="rep-done-ev">근거: ' + esc(e.evidence) + "</span>" : "") +
      (e.link ? '<a class="rep-link" href="' + esc(e.link) + '" target="_blank" rel="noopener">근거 열기 ↗</a>' : "") + "</li>";
  }
  function queueRow(q) {
    var A = window.NH_ACTOR;
    return '<li class="rep-q-row"><span class="rep-done-top">' +
      (A ? A.pair(q, { xs: true }) : "") +
      '<span class="tagchip">' + esc(q.track || q.category || "") + "</span></span>" +
      '<b>' + esc(q.title) + '</b>' +
      '<span class="rep-done-meta">' + esc(q.site || "올릴 곳 확인 필요") + (q.score ? " · 품질 " + q.score + "점" : "") +
      (q.rounds > 1 ? " · 회차 " + q.rounds + "번" : "") + "</span>" +
      (q.how ? '<span class="rep-done-ev">순서: ' + esc(q.how) + "</span>" : "") +
      (q.proof ? '<span class="rep-done-ev">증빙: ' + esc(q.proof) + "</span>" : "") +
      (q.safety && q.safety.daily ? '<span class="rep-done-ev">🚦 ' + esc(q.safety.daily) + " · " + esc(q.safety.gap || "") + " · " + esc(q.safety.legal || "") + "</span>" : "") + "</li>";
  }
  /* 누적 성과 — 일자별 색인(data/reports-index.json)의 완료 합계 */
  function cumulativeDone() {
    var days = (REP.index && REP.index.days) || [];
    var s = 0;
    days.forEach(function (d) { s += Number(d.done || 0); });
    return days.length ? s : null;
  }
  function ensureIndex(cb) {
    if (REP.index) { cb(); return; }
    fetchJson("data/reports-index.json").then(function (d) { REP.index = d; cb(); }).catch(function () { cb(); });
  }
  function renderToday() {
    var box = $("#repToday");
    var day = kstToday();
    box.innerHTML = '<div class="block-head"><h3>📋 당일 업무 보고 <span class="muted">' + day + " · KST</span></h3>" +
      '<span class="block-note" id="repWhen">불러오는 중…</span></div>' +
      '<div class="rep-sum" id="repSum"></div>' +
      '<div class="rep-sec"><h4>✅ 실제로 완료·업로드·제출 <span class="rep-sec-n" id="repDoneN"></span></h4><ul class="rep-list" id="repDone"></ul></div>' +
      '<div class="rep-sec"><h4>🤖 무인 회차 반영 <span class="rep-sec-n" id="repAutoN"></span></h4><ul class="rep-list" id="repAuto"></ul></div>' +
      '<div class="rep-sec"><h4>📤 올릴 카드(중복 합침) <span class="rep-sec-n" id="repQueueN"></span></h4><ul class="rep-list" id="repQueue"></ul></div>' +
      '<div class="rep-sec"><h4>🦅 회차 기록</h4><div id="repRuns" class="rep-runs"></div></div>';
    fetchJson("data/daily-reports/" + day + ".json").then(paintToday).catch(function () {
      // 워크플로가 별도 파일을 커밋하지 못하는 환경에서도 오늘 보고가 보이게 —
      // auto-content.json 안에 같이 넣어 둔 daily_report 를 쓴다.
      var fb = LIVE.daily;
      if (fb && fb.date === day) { paintToday(fb); return; }
      paintTodayEmpty(day);
    });
  }
  function paintToday(d) {
    var t = d.totals || {};
    var when = $("#repWhen"); if (when) when.textContent = d.updated_at ? "갱신 " + kstWhen(d.updated_at) : "";
    var sum = $("#repSum");
    var doneN = t.done != null ? t.done : (d.done || []).length;
    var autoN = t.done_auto != null ? t.done_auto : (d.auto || []).length;
    var execN = t.done_exec != null ? t.done_exec : doneN;
    if (sum) sum.innerHTML = [
      ["실제 완료", doneN + "건", "is-done"], ["무인 반영", autoN + "회", "is-auto"],
      ["누적 성과", "—", "is-cum", "repCum"],
      ["올릴 카드", (t.queued != null ? t.queued : (d.queue || []).length) + "건", ""],
      ["회차", (t.runs || 0) + "회", ""],
      ["오늘 생산(고유)", (t.produced != null ? t.produced : "—") + "건", "is-mute"]
    ].map(function (x) {
      return '<span class="prod-chip ' + (x[2] || "") + '"><small>' + esc(x[0]) + "</small><b" + (x[3] ? ' id="' + x[3] + '"' : "") + ">" + esc(x[1]) + "</b></span>";
    }).join("");
    var cum = cumulativeDone();
    var cumEl = $("#repCum");
    if (cumEl) cumEl.textContent = cum != null ? cum + "건" : "—";
    ensureIndex(function () {
      var el = $("#repCum");
      var c = cumulativeDone();
      if (el && c != null) el.textContent = c + "건";
    });
    var done = $("#repDone");
    var doneList = (d.done || []).slice().reverse().filter(actorPass);
    if (done) done.innerHTML = doneList.length ? doneList.map(doneRow).join("") :
      '<li class="hint">' + (REP.actor !== "전체" ? "🥒🤖🦅 " + esc(REP.actor) + " 주체의 완료 기록이 없습니다." : "오늘 기록된 완료 건이 아직 없습니다. 실제로 올림·제출한 건은 근거와 함께 여기에 남깁니다.") + "</li>";
    var dn = $("#repDoneN"); if (dn) dn.textContent = execN ? execN + "건" : "";
    var auto = $("#repAuto");
    var autoList = (d.auto || []).slice().reverse().filter(actorPass);
    if (auto) auto.innerHTML = autoList.length ? autoList.slice(0, 12).map(doneRow).join("") :
      '<li class="hint">' + (REP.actor !== "전체" ? "이 주체의 무인 반영 기록이 없습니다." : "아직 회차 기록이 없습니다. 무인 회차가 돌면 POP 창고 적재·라이브 응답 확인 같은 실제 반영만 한 줄씩 남깁니다.") + "</li>";
    var an = $("#repAutoN"); if (an) an.textContent = autoN ? autoN + "회" : "";
    var q = $("#repQueue");
    var qList = (d.queue || []).filter(actorPass);
    if (q) q.innerHTML = qList.length ? qList.slice(0, 12).map(queueRow).join("") : '<li class="hint">' + (REP.actor !== "전체" ? "이 주체가 맡은 올릴 카드가 없습니다." : "이번 회차 생산 카드가 아직 없습니다.") + "</li>";
    var qn = $("#repQueueN"); if (qn) qn.textContent = (d.queue || []).length ? (t.queued != null ? t.queued : d.queue.length) + "건" : "";
    var runs = $("#repRuns");
    if (runs) runs.innerHTML = (d.runs || []).length ? d.runs.slice().reverse().map(function (r) {
      return '<div class="rep-run"><b>#' + esc(r.slot != null ? r.slot : "-") + "</b><span>" + esc(kstWhen(r.at)) + " · " + esc(r.runner || "") +
        " · " + esc(r.items || 0) + "건 · 품질 " + esc((r.quality || {}).passed || 0) + "/" + esc((r.quality || {}).scored || 0) + "</span></div>";
    }).join("") : '<p class="hint">회차 기록이 없습니다.</p>';
    if (q && (d.queue || []).length > 12) {
      q.insertAdjacentHTML("beforeend", '<li class="hint">외 ' + (d.queue.length - 12) + "건 — 🗂️ 전체 업무 보고에서 일자별로 확인</li>");
    }
  }
  function paintTodayEmpty(day) {
    var when = $("#repWhen"); if (when) when.textContent = "아직 오늘 기록 없음";
    var sum = $("#repSum"); if (sum) sum.innerHTML = "";
    var done = $("#repDone"); if (done) done.innerHTML = '<li class="hint">오늘 보고 파일(data/daily-reports/' + day + '.json)이 아직 없습니다. 무인 점검(2시간마다)이 돌면 자동으로 채워집니다.</li>';
    var q = $("#repQueue");
    if (q) {
      var local = priorityQueue();
      q.innerHTML = local.length ? local.slice(0, 10).map(function (e) {
        return '<li class="rep-q-row"><span class="tagchip">' + esc(e.no || "우선") + '</span><b>' + esc(e.name || "") + '</b><span class="rep-done-meta">이 기기 기록 · ' + esc(kstWhen(e.at)) + "</span></li>";
      }).join("") : '<li class="hint">생산 카드가 아직 없습니다.</li>';
    }
    var runs = $("#repRuns"); if (runs) runs.innerHTML = "";
  }
  function renderAllDays() {
    var box = $("#repAll");
    if (!box) return;
    if (!REP.index) {
      box.innerHTML = '<div class="block-head"><h3>🗂️ 전체 업무 보고</h3><span class="block-note">불러오는 중…</span></div>';
      fetchJson("data/reports-index.json").then(function (d) { REP.index = d; renderAllDays(); })
        .catch(function () {
          var fb = LIVE.index;
          if (fb && fb.length) { REP.index = { days: fb }; renderAllDays(); return; }
          box.innerHTML = '<p class="hint">일자별 색인(data/reports-index.json)이 아직 없습니다. 첫 무인 점검이 돌면 만들어집니다.</p>';
        });
      return;
    }
    var days = (REP.index.days || []);
    var cum = cumulativeDone();
    box.innerHTML = '<div class="block-head"><h3>🗂️ 전체 업무 보고 <span class="muted">일자별 영구 보존</span></h3><span class="block-note">' + days.length + "일" + (cum != null ? " · 누적 완료 " + cum + "건" : "") + "</span></div>" +
      '<div class="rep-days">' + (days.length ? days.map(function (d) {
        return '<button type="button" class="rep-day' + (REP.day === d.date ? " is-on" : "") + '" data-day="' + esc(d.date) + '">' +
          "<b>" + esc(d.date) + "</b><span>완료 " + esc(d.done) + "건 · 자동 반영 " + esc(d.done_auto != null ? d.done_auto : 0) + "회 · 생산 " + esc(d.produced) + "건</span></button>";
      }).join("") : '<p class="hint">기록이 없습니다.</p>') + "</div>" +
      '<div id="repDayBody" class="rep-day-body"></div>';
    $$("[data-day]", box).forEach(function (b) {
      b.addEventListener("click", function () {
        REP.day = b.getAttribute("data-day");
        renderAllDays();
        loadDayDetail(REP.day);
      });
    });
    if (REP.day) loadDayDetail(REP.day);
  }
  function loadDayDetail(date) {
    var body = $("#repDayBody");
    if (!body) return;
    body.innerHTML = '<p class="hint">불러오는 중…</p>';
    fetchJson("data/daily-reports/" + date + ".json").then(function (d) {
      var t = d.totals || {};
      body.innerHTML = '<div class="rep-sum">' + [
        ["실제 완료", (t.done != null ? t.done : (d.done || []).length) + "건", "is-done"],
        ["무인 반영", (t.done_auto != null ? t.done_auto : (d.auto || []).length) + "회", "is-auto"],
        ["올릴 카드", (t.queued || 0) + "건", ""], ["생산(고유)", (t.produced != null ? t.produced : 0) + "건", "is-mute"]
      ].map(function (x) { return '<span class="prod-chip ' + x[2] + '"><small>' + esc(x[0]) + "</small><b>" + esc(x[1]) + "</b></span>"; }).join("") + "</div>" +
        '<div class="rep-sec"><h4>✅ 완료·업로드·제출</h4><ul class="rep-list">' +
        ((d.done || []).length ? d.done.slice().reverse().map(doneRow).join("") : '<li class="hint">기록 없음</li>') + "</ul></div>" +
        '<div class="rep-sec"><h4>🤖 무인 회차 반영</h4><ul class="rep-list">' +
        ((d.auto || []).length ? d.auto.slice().reverse().map(doneRow).join("") : '<li class="hint">기록 없음</li>') + "</ul></div>" +
        '<div class="rep-sec"><h4>📤 올릴 카드</h4><ul class="rep-list">' +
        ((d.queue || []).length ? d.queue.slice(0, 40).map(queueRow).join("") : '<li class="hint">기록 없음</li>') + "</ul></div>" +
        '<div class="rep-sec"><h4>🦅 회차</h4>' + ((d.runs || []).length ? d.runs.slice().reverse().map(function (r) {
          return '<div class="rep-run"><b>#' + esc(r.slot != null ? r.slot : "-") + "</b><span>" + esc(kstWhen(r.at)) + " · " + esc(r.items || 0) + "건 · 품질 " + esc((r.quality || {}).passed || 0) + "/" + esc((r.quality || {}).scored || 0) + "</span></div>";
        }).join("") : '<p class="hint">회차 기록 없음</p>') + "</div>";
    }).catch(function () {
      var fb = LIVE.daily;
      if (fb && fb.date === date) { body.innerHTML = '<div class="rep-sum">' + [[
        "완료·제출", ((fb.totals || {}).done || 0) + "건"], ["업로드 대기", ((fb.totals || {}).queued || 0) + "건"]
      ].map(function (x) { return '<span class="prod-chip"><small>' + esc(x[0]) + "</small><b>" + esc(x[1]) + "</b></span>"; }).join("") +
        '</div><div class="rep-sec"><h4>📤 업로드 대기</h4><ul class="rep-list">' +
        ((fb.queue || []).length ? fb.queue.slice(0, 40).map(queueRow).join("") : '<li class="hint">기록 없음</li>') + "</ul></div>";
        return; }
      body.innerHTML = '<p class="hint">이 날짜의 기록을 읽지 못했습니다.</p>';
    });
  }
  function initReportTabs() {
    $$("[data-rep]").forEach(function (b) {
      b.addEventListener("click", function () {
        REP.tab = b.getAttribute("data-rep");
        $$("[data-rep]").forEach(function (x) { x.classList.toggle("is-on", x === b); });
        renderReports();
      });
    });
    $$("[data-actor-filter]").forEach(function (b) {
      b.addEventListener("click", function () {
        REP.actor = b.getAttribute("data-actor-filter");
        $$("[data-actor-filter]").forEach(function (x) { x.classList.toggle("is-on", x === b); });
        renderReports();
      });
    });
  }

  /* ── 시작 ── */
  function init() {
    renderLauncher();
    initAppSpace();
    initReportTabs();
    renderReferral();
    document.addEventListener("nh:referral", renderReferral);
    renderAffiliate();
    loadContent(function () {
      renderRevenue();
      renderReports();
      var note = $("#revLive");
      if (note) {
        note.textContent = LIVE.production
          ? "이번 회차 " + (LIVE.production.total_this_run || 0) + "건 · 품질 " + ((LIVE.production.quality || {}).passed || 0) + "/" + ((LIVE.production.quality || {}).scored || 0) +
            (LIVE.at ? " · " + kstWhen(LIVE.at) : "")
          : "첫 무인 생성이 끝나면 구성별 카드가 채워집니다.";
      }
    });
  }
  function setReportTab(tab) {
    REP.tab = tab === "all" ? "all" : "today";
    $$("[data-rep]").forEach(function (x) { x.classList.toggle("is-on", x.getAttribute("data-rep") === REP.tab); });
    renderReports();
  }
  window.NH_SPACES = { priority: runPriority, instruct: runAppAsk, render: renderRevenue, reports: renderReports, today: kstToday, affiliate: renderAffiliate, setReportTab: setReportTab };
  window.NH_SPACES_COPY = function (text) { copyText(text, "링크를 복사했습니다"); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
