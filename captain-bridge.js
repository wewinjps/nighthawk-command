/*! 🌉 캡틴 AI 자율 에이전트(agent.js) ↔ 나이트호크 엔진 다리 (2026-12-12 · V2)
 *  · agent.js 는 captain-ai 저장소와 **같은 파일**을 그대로 쓴다(엔진 하나, 화면 둘). 기능을 고칠 때는
 *    captain-ai/agent.js 를 고쳐 이 파일로 복사한다. 이 파일만 나이트호크 사정(엔진·PAT·관리자 표시)을 안다.
 *  · 엔진 호출: 이미 이 화면이 쓰는 window.NH_AI 를 그대로 통과시킨다. 키는 이 파일을 거치지 않는다.
 *  · GitHub 쓰기(PAT): 이미 연결한 토큰(nh.gh.pat · mas.ghKey)을 **이 탭의 sessionStorage 로만** 옮겨 쓴다.
 *    저장소·경로·커밋 메시지는 실행 전 🛡️ 승인 게이트에서 다시 보여 주고, 승인 없이는 아무것도 올리지 않는다.
 *  · 관리자 표시(body.adm-ok): ?adm=1 또는 ⚙️ 설정의 ‘🔐 관리자 표시’ 버튼. 일반 화면에서는 GitHub 쓰기 카드가 숨는다.
 */
(function () {
  "use strict";
  var ADM_KEY = "nh.agent.adm";

  function ls(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function ssGet(k) { try { return sessionStorage.getItem(k) || ""; } catch (e) { return ""; } }
  function ssSet(k, v) { try { if (v) sessionStorage.setItem(k, v); else sessionStorage.removeItem(k); } catch (e) {} }
  function toast(msg) {
    if (window.NH_UI && window.NH_UI.toast) { window.NH_UI.toast(msg); return; }
    var t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg; t.classList.add("on", "is-on");
    setTimeout(function () { t.classList.remove("on", "is-on"); }, 2000);
  }

  function ai() { return window.NH_AI || null; }
  function engines() {
    var A = ai();
    if (!A || typeof A.engines !== "function") return [];
    try { return A.engines() || []; } catch (e) { return []; }
  }
  function engineLabels() {
    var o = { nh: "나이트호크 엔진", pollinations: "무키 백업", gemini: "Gemini", groq: "Groq", github: "GitHub Models", openrouter: "OpenRouter" };
    engines().forEach(function (e) { if (e && e.id) o[e.id] = e.label || e.id; });
    return o;
  }

  /* ── 결과 렌더러(에이전트 전용) — 먼저 이스케이프하고 최소 마크다운만 그린다 ── */
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function inline(s) {
    return esc(s)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|\s)_([^_]+)_(?=\s|$)/g, "$1<em>$2</em>");
  }
  function mdToHtml(src) {
    var raw = String(src == null ? "" : src).replace(/\r\n?/g, "\n");
    var codes = [];
    raw = raw.replace(/```[A-Za-z0-9_+-]*\n?([\s\S]*?)```/g, function (_, code) {
      codes.push('<pre class="code"><code>' + esc(code.replace(/\n$/, "")) + "</code></pre>");
      return "\u0000" + (codes.length - 1) + "\u0000";
    });
    var lines = raw.split("\n"), out = [], para = [], list = null, i = 0;
    function flush() { if (para.length) { out.push("<p>" + inline(para.join(" ")) + "</p>"); para = []; } }
    function closeList() { if (list) { out.push("</" + list + ">"); list = null; } }
    function openList(k) { if (list !== k) { closeList(); out.push("<" + k + ">"); list = k; } }
    while (i < lines.length) {
      var t = lines[i].trim();
      if (!t) { flush(); closeList(); i++; continue; }
      var cm = t.match(/^\u0000(\d+)\u0000$/);
      if (cm) { flush(); closeList(); out.push(codes[+cm[1]] || ""); i++; continue; }
      if (/^\|/.test(t) && i + 1 < lines.length && /^\|?[\s:|-]+\|[\s:|-]*$/.test(lines[i + 1].trim())) {
        flush(); closeList();
        var rows = [], k = i;
        while (k < lines.length && /^\s*\|/.test(lines[k])) { rows.push(lines[k]); k++; }
        var cells = rows.filter(function (r) { return !/^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(r); })
          .map(function (r) { return r.trim().replace(/^\||\|$/g, "").split("|").map(function (c) { return c.trim(); }); });
        if (cells.length) {
          var html = '<div class="tw"><table><thead><tr>' +
            cells[0].map(function (c) { return "<th>" + inline(c) + "</th>"; }).join("") + "</tr></thead><tbody>";
          cells.slice(1).forEach(function (r) {
            html += "<tr>" + cells[0].map(function (_, ci) { return "<td>" + inline(r[ci] || "") + "</td>"; }).join("") + "</tr>";
          });
          out.push(html + "</tbody></table></div>");
        }
        i = k; continue;
      }
      var h = t.match(/^(#{1,6})\s+(.*)$/);
      if (h) { flush(); closeList(); out.push('<p class="md-h">' + inline(h[2]) + "</p>"); i++; continue; }
      if (/^(---+|\*\*\*+)$/.test(t)) { flush(); closeList(); out.push("<hr>"); i++; continue; }
      if (/^>\s?/.test(t)) { flush(); closeList(); out.push("<blockquote>" + inline(t.replace(/^>\s?/, "")) + "</blockquote>"); i++; continue; }
      var ul = t.match(/^[-*•]\s+(.*)$/);
      if (ul) { flush(); openList("ul"); out.push("<li>" + inline(ul[1]) + "</li>"); i++; continue; }
      var ol = t.match(/^\d+[.)]\s+(.*)$/);
      if (ol) { flush(); openList("ol"); out.push("<li>" + inline(ol[1]) + "</li>"); i++; continue; }
      if (list) closeList();
      para.push(t); i++;
    }
    flush(); closeList();
    return out.join("");
  }

  /* ── 다리 본체 — 에이전트가 보는 유일한 엔진 창구 ── */
  var bridge = {
    version: "nighthawk-v2",
    providers: function () { return ["nh"]; },
    available: function () { return engines().length ? ["nh"] : []; },
    models: function (p) { return p === "nh" ? ["auto"] : []; },
    ask: function (o) {
      var A = ai();
      var t0 = Date.now();
      if (!A || typeof A.callAI !== "function") {
        return Promise.resolve({ ok: false, detail: "나이트호크 엔진이 아직 준비되지 않았습니다", provider: "nh" });
      }
      var system = o.system || "";
      var user = "";
      (o.messages || []).forEach(function (m) { if (m && m.role === "user") user = m.content || user; });
      return Promise.resolve(A.callAI(system, user, { maxTokens: o.max_tokens || 2200 }))
        .then(function (r) {
          var text = String((r && r.text) || "").trim();
          return {
            ok: !!text, text: text, provider: "nh", model: (r && r.model) || "auto",
            ms: Date.now() - t0, status: text ? 200 : 0,
            detail: text ? "" : "빈 응답"
          };
        })
        .catch(function (e) {
          return { ok: false, provider: "nh", detail: String((e && e.message) || e).slice(0, 180), ms: Date.now() - t0 };
        });
    },
    md: function (s) { return mdToHtml(s); }
  };
  try {
    Object.defineProperty(bridge, "labels", { get: engineLabels, enumerable: true });
  } catch (e) {
    bridge.labels = engineLabels();
  }
  window.CaptainBridge = bridge;

  /* ── 이미 연결한 GitHub 토큰을 이 탭에만 넘긴다(저장소에 쓰지 않는다) ── */
  function seedPat() {
    try {
      var stored = (ls("nh.gh.pat") || ls("mas.ghKey") || "").trim();
      if (!stored) return false;
      if (!ssGet("mas.agent.pat")) ssSet("mas.agent.pat", stored);
      return true;
    } catch (e) { return false; }
  }

  /* ── 관리자 표시 — GitHub 쓰기 카드(.ag-adm)는 이 표시가 있을 때만 보인다 ── */
  function adm(on) {
    var v = on == null ? !document.body.classList.contains("adm-ok") : !!on;
    document.body.classList.toggle("adm-ok", v);
    lsSet(ADM_KEY, v ? "1" : "0");
    var b = document.getElementById("agentAdmBtn");
    if (b) b.textContent = v ? "🔓 관리자 표시 끄기(GitHub 쓰기)" : "🔐 관리자 표시(GitHub 쓰기)";
    var note = document.getElementById("agentAdmState");
    if (note) note.textContent = v ? "관리자 표시 켜짐 · GitHub 쓰기 카드가 열렸습니다(실행은 매번 승인)" : "일반 화면 · GitHub 쓰기 카드는 숨겨져 있습니다";
    return v;
  }

  function boot() {
    seedPat();
    var byUrl = false;
    try { byUrl = /[?&#]adm=1(?:&|$)/.test(String(location.search) + String(location.hash)); } catch (e) {}
    var saved = false;
    try { saved = sessionStorage.getItem(ADM_KEY) === "1"; } catch (e) { saved = false; }
    adm(byUrl || saved);
    var b = document.getElementById("agentAdmBtn");
    if (b) b.addEventListener("click", function () {
      var on = adm();
      if (on) seedPat();
      toast(on ? "관리자 표시를 켰습니다 — GitHub 쓰기는 승인 게이트를 거칩니다" : "관리자 표시를 껐습니다");
    });
    var pull = document.getElementById("agentPatPull");
    if (pull) pull.addEventListener("click", function () {
      if (seedPat()) { toast("이 기기에 연결된 GitHub 토큰을 에이전트에 넘겼습니다(이 탭에서만)"); adm(true); }
      else toast("먼저 설정에서 GitHub 토큰을 연결해 주세요");
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  window.NH_CAPTAIN = { bridge: bridge, seedPat: seedPat, adm: adm, md: mdToHtml };
})();
