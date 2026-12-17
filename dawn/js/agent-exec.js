/* 캡틴 AI — ⚡ Action-First 실행 엔진 (2026-12-17 · #46676·#46689·#46739)
 *
 *  2번 AI 에이전트가 '이론 나열'로 끝나지 않도록, 서버의 실제 실행기(/api/captain/agent/exec)에
 *  지시를 넘기고 단계(검색 → 원문 → 번역 → 파일 → 금고 → 브라우저 → 3번 커맨드센터)를 실시간으로 그린다.
 *
 *  · 서버가 실제로 하는 일: web_search / find_original / fetch_page / translate / compose /
 *    build_artifact(PDF) / vault_lookup / browser_execute(Playwright) / dispatch_to_command_center
 *  · 비밀번호 원문은 앱으로 오지 않는다. 금고 참조(vault_ref)만 서버 안에서 브라우저 입력칸에 주입된다.
 *  · 2FA·캡차·결제는 서버가 awaiting_approval 로 멈추고 '다음 액션 1건'만 돌려준다.
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var base = function () { return (C.live && C.live.base) || "https://donjul-api.onrender.com"; };
  function token() { try { return (global.CPT_AUTH && global.CPT_AUTH.token) ? global.CPT_AUTH.token() : ""; } catch (e) { return ""; } }

  var ICON = {
    web_search: "🔎", find_original: "📚", fetch_page: "📄", translate: "🌐",
    compose: "✍️", build_artifact: "📕", vault_lookup: "🔐",
    browser_execute: "🖥", dispatch_to_command_center: "🛰"
  };

  /* 이 지시를 '실행형'으로 보낼지 — 잡담까지 파일로 만들면 안 된다. */
  var ACT = /(번역|고서|원문|고전|전자책|pdf|PDF|ebook|문서|보고서|기획서|제안서|사업계획|만들|작성|제작|팔|판매|출판|올려|업로드|등록|찾아|찾아서|검색해|조사해|모아|모아서|추출|다운로드|스크랩|크몽|리디|교보|예스24|gumroad|아마존|쿠팡|이베이|감시|추적|매일|24시간)/;
  function support(text) {
    var s = String(text || "").trim();
    if (s.length < 4) return false;
    if (!ACT.test(s)) return false;
    return s.length <= 1500;
  }

  function headers() {
    var h = { "Content-Type": "application/json", "X-Proxy-Token": C.api && C.api.token };
    var tk = token();
    if (tk) h["Authorization"] = "Bearer " + tk;
    /* 가입 없는 관리자 모드 — 서버가 발급한 관리자 토큰(검증은 서버가 한다) */
    try { if (global.CPT_ADMIN_HDR) h = global.CPT_ADMIN_HDR.add(h); } catch (e) {}
    return h;
  }

  function post(path, body) {
    return fetch(base() + path, { method: "POST", headers: headers(), cache: "no-store",
      body: JSON.stringify(body || {}) }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, body: j }; });
    });
  }
  function get(path) {
    return fetch(base() + path, { headers: headers(), cache: "no-store" }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, body: j }; });
    });
  }
  function delay(ms) { return new Promise(function (res) { setTimeout(res, ms); }); }

  /* 실행 시작 → 단계 폴링. onStep(state) 는 1.4초마다, 완료되면 resolve(state). */
  function run(opts) {
    opts = opts || {};
    var instruction = String(opts.instruction || "").slice(0, 1900);
    var stop = false;
    var api = { stop: function () { stop = true; } };
    var body = { instruction: instruction, base: base() };
    if (opts.resumeTools && opts.resumeTools.length) body.resume_tools = opts.resumeTools;
    var p = post("/api/captain/agent/exec", body)
      .then(function (r) {
        var b = r.body || {};
        if (r.status === 401) { var e1 = new Error("login"); e1.code = "login"; throw e1; }
        if (r.status === 402) { var e2 = new Error(b.error && b.error.message || "paywall"); e2.code = "paywall"; throw e2; }
        if (r.status === 403) { var e3 = new Error("gate"); e3.code = "gate"; throw e3; }
        if (r.status !== 200 || !b.task_id) {
          var e4 = new Error((b.error && b.error.message) || "agent_unavailable");
          e4.code = "unavailable";
          throw e4;
        }
        var taskId = b.task_id;
        var deadline = Date.now() + (opts.timeoutMs || 210000);
        var lastCount = -1;
        function tick() {
          if (stop) { var es = new Error("abort"); es.code = "abort"; throw es; }
          if (Date.now() > deadline) { var et = new Error("timeout"); et.code = "timeout"; throw et; }
          return get("/api/captain/agent/exec/" + taskId).then(function (g) {
            var s = g.body || {};
            if (s.steps && s.steps.length !== lastCount) {
              lastCount = s.steps.length;
              if (opts.onStep) { try { opts.onStep(s); } catch (e) {} }
            }
            if (s.status === "running") return delay(1400).then(tick);
            if (opts.onStep) { try { opts.onStep(s); } catch (e) {} }
            return s;
          });
        }
        return tick();
      });
    p.cancel = api.stop;
    return p;
  }

  /* 2번 → 3번: 유저가 [실행]을 누른 순간에만 실제 24시간 업무를 등록한다. */
  function dispatch(opts) {
    opts = opts || {};
    return post("/api/captain/agent/dispatch", {
      instruction: String(opts.instruction || "").slice(0, 900),
      title: String(opts.title || "").slice(0, 46),
      every_min: Math.max(15, Math.min(1440, Number(opts.every_min) || 60)),
      approve: true
    }).then(function (r) { return r.body || {}; });
  }

  /* 🔐 금고 열기 — 사이트·항목 이름을 미리 채워 두고 사용자는 비밀번호만 넣으면 된다. */
  function vaultOpen(prefill) {
    prefill = prefill || {};
    try {
      if (global.CPT_SCREENS && global.CPT_SCREENS.openSheet) global.CPT_SCREENS.openSheet("vaultSheet");
      else {
        var b = document.querySelector('[data-sheet="vaultSheet"]');
        if (b) b.click();
      }
    } catch (e) {}
    setTimeout(function () {
      var lab = document.getElementById("vaultLabel");
      var site = document.getElementById("vaultSite");
      var val = document.getElementById("vaultValue");
      if (lab && prefill.label) lab.value = String(prefill.label).slice(0, 80);
      if (site && prefill.site) site.value = String(prefill.site).slice(0, 200);
      if (val) { try { val.focus(); } catch (e) {} }
    }, 260);
  }

  /* 말풍선 안 실행 기록 — 실제로 돈 단계만 보여 준다(끝난 단계 ✓, 실패 ✕, 진행 중 …). */
  function stepsHtml(m) {
    var rows = m.steps || [];
    if (!rows.length) return "";
    return '<div class="agx-steps">' + rows.map(function (s) {
      var ic = ICON[s.tool] || "•";
      var cls = s.ok ? "ok" : "bad";
      var note = String(s.note || "").replace(/\s+/g, " ").slice(0, 140);
      return '<div class="agx-step ' + cls + '"><span class="agx-ic">' + ic + '</span>' +
        '<span class="agx-lb">' + esc(s.label || s.tool) + "</span>" +
        (note ? '<span class="agx-nt">' + esc(note) + "</span>" : "") +
        '<span class="agx-ms">' + (s.ok ? "✓" : "✕") + "</span></div>";
    }).join("") + "</div>";
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }

  /* 파일 주소 — 서버가 준 path(/api/...)는 API 주소로 붙인다.
     * (앱 주소로 붙이면 github.io/api/... 로 가서 404 가 된다) */
  function fileUrl(a) {
    if (!a) return "";
    var p = a.path ? String(a.path) : "";
    if (p && p.charAt(0) === "/") return base() + p;
    var u = String(a.url || "");
    if (u && u.indexOf("/api/") === 0) return base() + u;
    return u;
  }

  function filesHtml(m) {
    var arts = m.artifacts || [];
    var shots = m.screenshots || [];
    if (!arts.length && !shots.length) return "";
    var h = '<div class="agx-files">';
    arts.forEach(function (a) {
      h += '<a class="agx-file" href="' + esc(fileUrl(a)) + '" target="_blank" rel="noopener" download>' +
        '<b>📕 ' + esc(a.name) + "</b><span>" + esc(a.size || "") + " · 내려받기</span></a>";
    });
    shots.slice(0, 3).forEach(function (s) {
      var su = esc(fileUrl(s));
      h += '<a class="agx-shot" href="' + su + '" target="_blank" rel="noopener">' +
        '<img src="' + su + '" alt="' + esc(s.label || "화면") + '" loading="lazy"></a>';
    });
    return h + "</div>";
  }

  function nextHtml(m) {
    var na = m.nextAction || {};
    if (!na.type || na.type === "none") return "";
    if (na.type === "vault_add") {
      /* 이론으로 끝내지 않는다 — 그 자리에서 아이디·비밀번호를 받아 저장하고 바로 이어서 로그인한다 */
      return '<div class="agx-next agx-login" data-login="' + m.id + '">' +
        '<b>🔐 ' + esc(na.site || "대상 사이트") + ' 로그인이 필요해요</b>' +
        '<span>' + esc(na.message || "") + "</span>" +
        '<label>아이디·이메일 <input class="agx-in" data-f="user" type="text" autocomplete="username" ' +
          'placeholder="아이디 또는 이메일"></label>' +
        '<label>비밀번호 <input class="agx-in" data-f="pw" type="password" autocomplete="current-password" ' +
          'placeholder="비밀번호"></label>' +
        '<div class="agx-acts">' +
          '<button type="button" class="agx-btn" data-loginsave="' + m.id + '" data-site="' + esc(na.site || "") +
            '" data-label="' + esc(na.label || "") + '">저장하고 바로 로그인</button>' +
          '<button type="button" class="agx-btn ghost" data-vaultadd="' + m.id + '" data-site="' + esc(na.site || "") +
            '" data-label="' + esc(na.label || "") + '">금고 열기</button>' +
        "</div>" +
        '<span class="agx-hint">비밀번호는 암호화되어 금고에만 저장되고, 제가 서버 안에서 로그인 칸에 직접 넣습니다. ' +
        '이 화면·기록에는 원문이 남지 않아요.</span>' +
        '<span class="agx-err" data-loginerr="' + m.id + '" hidden></span></div>';
    }
    if (na.type === "approval" || na.type === "human") {
      return '<div class="agx-next"><b>🛑 여기서 멈췄어요</b><span>' + esc(na.message || "") + "</span>" +
        (na.url ? '<a class="agx-link" href="' + esc(na.url) + '" target="_blank" rel="noopener">사이트 열기</a>' : "") +
        "</div>";
    }
    return '<div class="agx-next"><b>다음</b><span>' + esc(na.message || "") + "</span></div>";
  }

  function bind(root, getMsg) {
    Array.prototype.forEach.call(root.querySelectorAll("[data-vaultadd]"), function (b) {
      b.addEventListener("click", function () {
        vaultOpen({ site: b.getAttribute("data-site"), label: b.getAttribute("data-label") });
      });
    });
    Array.prototype.forEach.call(root.querySelectorAll("[data-loginsave]"), function (b) {
      b.addEventListener("click", function () {
        var id = b.getAttribute("data-loginsave");
        var m = getMsg && getMsg(id);
        var card = b.closest(".agx-login") || root;
        var u = card.querySelector('[data-f="user"]');
        var pw = card.querySelector('[data-f="pw"]');
        var err = card.querySelector("[data-loginerr]");
        var site = b.getAttribute("data-site") || "";
        var label = b.getAttribute("data-label") || (site ? site + " 로그인" : "로그인");
        if (!u || !u.value.trim() || !pw || !pw.value) {
          if (err) { err.hidden = false; err.textContent = "아이디와 비밀번호를 모두 넣어 주세요."; }
          return;
        }
        b.disabled = true;
        b.textContent = "저장 중…";
        if (err) err.hidden = true;
        saveLogin({ label: label, site: site, username: u.value.trim(), value: pw.value })
          .then(function (r) {
            if (!r.ok) {
              b.disabled = false;
              b.textContent = "저장하고 바로 로그인";
              if (err) { err.hidden = false; err.textContent = r.error || "저장하지 못했습니다."; }
              if (r.code === "vault_locked") vaultOpen({ site: site, label: label });
              return;
            }
            /* 저장 성공 → 자동으로 금고에서 꺼내 로그인·입력 단계만 이어서 실행 */
            if (pw) pw.value = "";
            b.textContent = "이어서 실행 중…";
            if (m) { m.nextAction = { type: "note", message: "금고에 저장했어요 — 이어서 로그인합니다." }; }
            if (global.CPT_AGENT && global.CPT_AGENT.paint) global.CPT_AGENT.paint();
            run({ instruction: (m && m.instruction) || "", resumeTools: ["vault_lookup", "browser_execute"],
                  onStep: function (st) {
                    if (!m) return;
                    m.steps = st.steps || m.steps;
                    if (global.CPT_AGENT && global.CPT_AGENT.paint) global.CPT_AGENT.paint();
                  } })
              .then(function (fin) {
                if (!m || !fin) return;
                m.steps = fin.steps || m.steps;
                if (fin.reply) m.text = fin.reply;
                m.artifacts = fin.artifacts && fin.artifacts.length ? fin.artifacts : m.artifacts;
                m.screenshots = fin.screenshots && fin.screenshots.length ? fin.screenshots : m.screenshots;
                m.nextAction = fin.next_action || null;
                if (global.CPT_AGENT && global.CPT_AGENT.paint) global.CPT_AGENT.paint();
              })
              .catch(function () {
                b.disabled = false;
                b.textContent = "다시 저장하고 로그인";
                if (err) { err.hidden = false; err.textContent = "이어서 실행하지 못했어요. 금고에는 저장됐습니다."; }
                if (global.CPT_AGENT && global.CPT_AGENT.paint) global.CPT_AGENT.paint();
              });
          });
      });
    });
  }

  /* 금고에 로그인 저장 — 잠금이 켜져 있으면 해제 토큰을 함께 보낸다 */
  function saveLogin(p) {
    var h = headers();
    try {
      var ut = global.CPT_VAULT && global.CPT_VAULT.unlockToken ? global.CPT_VAULT.unlockToken() : "";
      if (ut) h["X-Vault-Unlock"] = ut;
    } catch (e) {}
    return fetch(base() + "/api/captain/vault", {
      method: "POST", headers: h, cache: "no-store",
      body: JSON.stringify({ label: p.label, kind: "login", site: p.site, username: p.username, value: p.value })
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (r.status === 200 && j && j.ok) return { ok: true, item: j.item };
        return { ok: false, code: (j && j.code) || "", error: (j && j.error) || "저장하지 못했습니다." };
      });
    }).catch(function () { return { ok: false, error: "네트워크 오류로 저장하지 못했습니다." }; });
  }

  global.CPT_AGENT_EXEC = {
    support: support, run: run, dispatch: dispatch, vaultOpen: vaultOpen, saveLogin: saveLogin,
    stepsHtml: stepsHtml, filesHtml: filesHtml, fileUrl: fileUrl, nextHtml: nextHtml, bind: bind, ICON: ICON
  };
})(window);
