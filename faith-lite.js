/* 💬 믿음 AI ② — 앱·홈피 내장 경량·고속 AI 고객센터 (2026-12-14 대표 지시)
 *
 * 구분(중요)
 *   🤖 믿음 AI ① = 새벽엔진(nighthawk-command)을 관리·명령하는 에이전트 — command-room.js (일반창 크기, 툴 루프 있음)
 *   💬 믿음 AI ② = 이 파일. 선행·GACHI ON·돈줄스캐너·마트팝 프로·국시집 AI 매니저·그때우리 같은 앱/홈피에 들어가는
 *                  **AI 고객센터 + 빠른 일반 AI**. 자율 에이전트 루프·툴 호출은 넣지 않는다.
 *                  → 한 번의 짧은 호출 또는 준비된 FAQ 로 즉시 답한다(빠르고 가볍다).
 *
 * 쓰는 법(앱에 한 줄)
 *   <script src="https://wewinjps.github.io/nighthawk-command/faith-lite.js" defer></script>
 *   <script>window.addEventListener('load',function(){ FAITH_LITE.mount({app:'moneyline'}); });</script>
 *
 * 호스트가 자기 모델을 붙이려면(선택)
 *   FAITH_LITE.mount({ app:'gachion', endpoint:'/api/faith', headers:{...} })
 *   endpoint 는 {question, app, history} 를 POST 로 받고 {text:"..."} 를 돌려주면 된다.
 *   endpoint 가 없으면 FAQ 로 답하고, 모르는 것은 '확인 필요' + 사람에게 전달로 끝낸다(지어내지 않음).
 *
 * 원칙
 *   · 실명·개인정보·계좌·주소는 화면에 남기지 않는다(입력값도 저장하지 않는다 — 메모리에만).
 *   · 앱 안 결제·구독 유도 없음. 0원.
 *   · 모르면 모른다고 말한다. 확인되지 않은 값은 '확인 필요'.
 */
(function () {
  "use strict";
  if (window.FAITH_LITE) return;

  var CFG_URL = "https://wewinjps.github.io/nighthawk-command/faith-lite.json";
  var CFG = null;
  var STATE = { app: "", open: false, history: [], cfg: null };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function el(t, c, h) { var n = document.createElement(t); if (c) n.className = c; if (h != null) n.innerHTML = h; return n; }
  function norm(s) { return String(s || "").toLowerCase().replace(/[^0-9a-z가-힣]+/g, ""); }

  /* FAQ 매칭 — 글자 겹침 점수(빠름·네트워크 없음). 0.34 미만은 '모른다'로 본다. */
  function faqAnswer(q) {
    var faqs = ((STATE.cfg || {}).faqs) || [];
    var n = norm(q);
    if (!n) return null;
    var best = null, bestScore = 0;
    for (var i = 0; i < faqs.length; i++) {
      var f = faqs[i];
      var keys = [f.q].concat(f.k || []);
      for (var j = 0; j < keys.length; j++) {
        var k = norm(keys[j]);
        if (!k) continue;
        var hit = 0;
        for (var a = 0; a + 2 <= n.length; a++) if (k.indexOf(n.slice(a, a + 2)) >= 0) hit++;
        var score = hit / Math.max(4, n.length - 1);
        if (score > bestScore) { bestScore = score; best = f; }
      }
    }
    return bestScore >= 0.34 ? best.a : null;
  }

  var CSS = ''
    + '.fl-btn{position:fixed;right:16px;bottom:calc(16px + env(safe-area-inset-bottom));z-index:120;height:52px;padding:0 18px;border-radius:999px;border:none;background:#111;color:#fff;font-size:14px;font-weight:700;box-shadow:0 8px 24px rgba(0,0,0,.22);cursor:pointer;display:flex;align-items:center;gap:8px}'
    + '.fl-btn:active{transform:scale(.97)}'
    + '.fl-panel{position:fixed;right:16px;bottom:calc(78px + env(safe-area-inset-bottom));z-index:121;width:min(380px,calc(100vw - 24px));height:min(560px,calc(100vh - 120px));background:#fff;color:#111;border-radius:18px;border:1px solid #e6e6e6;box-shadow:0 18px 48px rgba(0,0,0,.22);display:none;flex-direction:column;overflow:hidden;font-family:inherit}'
    + '.fl-panel.on{display:flex}'
    + '.fl-head{display:flex;align-items:center;gap:9px;padding:14px 16px;border-bottom:1px solid #eee;background:#fafafa}'
    + '.fl-head b{font-size:14px}.fl-head small{display:block;font-size:11px;color:#777}'
    + '.fl-x{margin-left:auto;border:none;background:transparent;font-size:18px;color:#888;cursor:pointer}'
    + '.fl-body{flex:1;min-height:0;overflow:auto;padding:14px 14px 6px;display:flex;flex-direction:column;gap:10px;background:#fbfbfb}'
    + '.fl-msg{max-width:88%;padding:10px 12px;border-radius:14px;font-size:13.5px;line-height:1.6;white-space:pre-wrap;word-break:break-word}'
    + '.fl-msg.bot{background:#fff;border:1px solid #ececec;border-bottom-left-radius:6px}'
    + '.fl-msg.me{align-self:flex-end;background:#111;color:#fff;border-bottom-right-radius:6px}'
    + '.fl-chips{display:flex;flex-wrap:wrap;gap:6px;padding:0 14px 10px;background:#fbfbfb}'
    + '.fl-chip{font-size:12px;padding:6px 10px;border-radius:999px;border:1px solid #e2e2e2;background:#fff;cursor:pointer}'
    + '.fl-form{display:flex;gap:8px;padding:10px 12px calc(10px + env(safe-area-inset-bottom));border-top:1px solid #eee;background:#fff}'
    + '.fl-in{flex:1;min-width:0;min-height:44px;max-height:110px;resize:none;border:1px solid #e2e2e2;border-radius:12px;padding:11px 12px;font-size:15px;font-family:inherit}'
    + '.fl-in:focus{outline:none;border-color:#111}'
    + '.fl-send{width:48px;border:none;border-radius:12px;background:#111;color:#fff;font-size:17px;cursor:pointer}'
    + '.fl-foot{font-size:10.5px;color:#999;padding:0 14px 8px;background:#fff}'
    + '@media (max-width:520px){.fl-panel{right:0;left:0;bottom:0;width:100vw;height:88vh;border-radius:18px 18px 0 0}.fl-btn{right:14px}}';

  function ensureCss() {
    if (document.getElementById("flCss")) return;
    var st = el("style"); st.id = "flCss"; st.textContent = CSS; document.head.appendChild(st);
  }

  function loadCfg() {
    if (CFG) return Promise.resolve(CFG);
    return fetch(CFG_URL + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { CFG = d || { apps: {} }; return CFG; })
      .catch(function () { CFG = { apps: {} }; return CFG; });
  }

  function build(opts) {
    ensureCss();
    var appKey = String(opts.app || "");
    var btn = el("button", "fl-btn", "💬 믿음 AI");
    btn.type = "button"; btn.setAttribute("aria-label", "믿음 AI 고객센터 열기");
    var panel = el("section", "fl-panel"); panel.setAttribute("role", "dialog"); panel.setAttribute("aria-label", "믿음 AI 고객센터");
    panel.innerHTML = '<div class="fl-head"><span style="font-size:18px">💬</span><div><b>믿음 AI</b><small id="flSub">고객센터</small></div>'
      + '<button class="fl-x" type="button" aria-label="닫기">✕</button></div>'
      + '<div class="fl-body" id="flBody"></div><div class="fl-chips" id="flChips"></div>'
      + '<form class="fl-form" id="flForm"><textarea class="fl-in" id="flIn" rows="1" placeholder="무엇이든 물어보세요" maxlength="500"></textarea>'
      + '<button class="fl-send" type="submit" aria-label="보내기">↑</button></form>'
      + '<div class="fl-foot" id="flFoot">빠른 답변 · 모르면 확인 필요로 알려 드립니다</div>';
    document.body.appendChild(btn);
    document.body.appendChild(panel);

    var body = panel.querySelector("#flBody");
    var chips = panel.querySelector("#flChips");
    var form = panel.querySelector("#flForm");
    var input = panel.querySelector("#flIn");
    var sub = panel.querySelector("#flSub");

    function say(text, who) {
      var m = el("div", "fl-msg " + (who || "bot"), esc(text));
      body.appendChild(m); body.scrollTop = body.scrollHeight;
      return m;
    }
    function thinking() {
      var m = el("div", "fl-msg bot", "…");
      body.appendChild(m); body.scrollTop = body.scrollHeight;
      return m;
    }
    function paintChips() {
      chips.innerHTML = "";
      ((STATE.cfg || {}).faqs || []).slice(0, 4).forEach(function (f) {
        var c = el("button", "fl-chip", esc(f.q)); c.type = "button";
        c.addEventListener("click", function () { ask(f.q); });
        chips.appendChild(c);
      });
    }

    function ask(q) {
      q = String(q || "").trim();
      if (!q) return;
      say(q, "me");
      STATE.history.push({ role: "user", text: q });
      var card = STATE.cfg || {};
      var miss = card.escalate || "담당자에게 전달";
      var quick = faqAnswer(q);
      if (quick) {
        say(quick, "bot");
        STATE.history.push({ role: "bot", text: quick });
        return;
      }
      var endpoint = (STATE.cfg || {}).endpoint || opts.endpoint || window.__FAITH_ENDPOINT__ || "";
      if (!endpoint) {
        say("그 부분은 제가 확인한 내용이 없어 '확인 필요'입니다. " + miss + "을 눌러 주시면 담당자가 확인해 드립니다.", "bot");
        return;
      }
      var bubble = thinking();
      var ctrl = window.AbortController ? new AbortController() : null;
      var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, 9000) : null;
      fetch(endpoint, {
        method: "POST", headers: Object.assign({ "Content-Type": "application/json" }, (STATE.cfg || {}).headers || {}),
        body: JSON.stringify({ question: q, app: appKey, history: STATE.history.slice(-6) }),
        signal: ctrl ? ctrl.signal : undefined
      }).then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status)); })
        .then(function (d) {
          var t = String((d && (d.text || d.answer || d.reply)) || "").trim();
          bubble.remove();
          if (!t) { say("지금은 답을 만들지 못했습니다(확인 필요). 잠시 뒤 다시 물어보세요.", "bot"); return; }
          say(t, "bot"); STATE.history.push({ role: "bot", text: t });
        }).catch(function () {
          bubble.remove();
          say("답을 받지 못했습니다(확인 필요). " + miss + "을 눌러 주세요.", "bot");
        }).finally(function () { if (timer) clearTimeout(timer); });
    }

    btn.addEventListener("click", function () {
      STATE.open = !STATE.open;
      panel.classList.toggle("on", STATE.open);
      if (STATE.open && !STATE.history.length) {
        var g = (STATE.cfg || {}).greeting || "무엇이든 물어보세요. 바로 답해 드립니다.";
        say(g, "bot");
        paintChips();
        if (window.matchMedia && window.matchMedia("(min-width: 521px)").matches) input.focus();
      }
    });
    panel.querySelector(".fl-x").addEventListener("click", function () {
      STATE.open = false; panel.classList.remove("on");
    });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var v = input.value; input.value = ""; input.style.height = "auto"; ask(v);
    });
    input.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit ? form.requestSubmit() : ask(input.value); }
    });

    return loadCfg().then(function (cfg) {
      STATE.cfg = (cfg.apps || {})[appKey] || (opts.apps ? opts.apps[appKey] : null) || {};
      if (opts.faqs) STATE.cfg = Object.assign({}, STATE.cfg, { faqs: opts.faqs });
      sub.textContent = (STATE.cfg.name || opts.name || "고객센터") + ((STATE.cfg.tagline ? " · " + STATE.cfg.tagline : ""));
      panel.querySelector("#flFoot").textContent = "믿음 AI ② · 빠른 답변 · 모르는 것은 '" + (STATE.cfg.escalate || "확인 필요") + "'로 안내합니다";
      paintChips();
      return STATE;
    });
  }

  window.FAITH_LITE = {
    mount: function (opts) { return build(opts || {}); },
    ask: function (q) { var f = document.querySelector(".fl-in"); if (f) { f.value = q; } },
    config: function () { return CFG || loadCfg(); }
  };
})();
