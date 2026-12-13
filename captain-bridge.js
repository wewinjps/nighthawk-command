/*! 🌉 믿음AI 자율 에이전트(agent.js) ↔ 새벽엔진 엔진 다리 (2026-12-12 · V2)
 *  · agent.js 는 captain-ai 저장소와 **같은 파일**을 그대로 쓴다(엔진 하나, 화면 둘). 기능을 고칠 때는
 *    captain-ai/agent.js 를 고쳐 이 파일로 복사한다. 이 파일만 새벽엔진 사정(엔진·PAT·관리자 표시)을 안다.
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
    var o = { nh: "새벽엔진 엔진", pollinations: "무키 백업", gemini: "Gemini", groq: "Groq", github: "GitHub Models", openrouter: "OpenRouter" };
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
    /* 📎 멀티모달 — 사진·동영상 프레임·문서 본문을 Gemini 무료 키로 실제 분석(agent.js 전용).
       키는 이 함수 밖으로 나가지 않는다 · Gemini 전용(inlineData) · 중국계 모델 0건. */
    vision: function (req) {
      var out = { ok: false, text: "", provider: "gemini", model: "", label: "", detail: "" };
      var A = ai(), keys = [];
      try { keys = (A && typeof A.geminiKeys === "function" ? A.geminiKeys() : []) || []; } catch (e) { keys = []; }
      if (!keys.length) { out.detail = "Gemini 키 없음"; return Promise.resolve(out); }
      var imgs = (req && Array.isArray(req.images) ? req.images : [])
        .filter(function (x) { return x && typeof x.data === "string" && x.data.length > 32; })
        .slice(0, 4)
        .map(function (x) { return { inlineData: { mimeType: /^image\//.test(String(x.mimeType || "")) ? String(x.mimeType) : "image/jpeg", data: x.data } }; });
      var text = String((req && req.text) || "").slice(0, 16000);
      var prompt = String((req && req.prompt) || "이 자료를 분석한다.") + (text.trim() ? "\n\n[자료 본문]\n" + text : "");
      if (!imgs.length && !text.trim()) { out.detail = "보낼 자료 없음"; return Promise.resolve(out); }
      var models = ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-flash-lite-latest", "gemini-flash-latest"];
      var wait = Math.max(8000, Math.min(60000, +((req || {}).timeout_ms) || 45000));
      var maxTok = Math.max(600, Math.min(2000, +((req || {}).maxTokens) || 1200));
      function one(ki, mi) {
        if (ki >= keys.length) return Promise.resolve(out);
        if (mi >= models.length) return one(ki + 1, 0);
        var ctl = new AbortController();
        var timer = setTimeout(function () { ctl.abort(); }, wait);
        var url = "https://generativelanguage.googleapis.com/v1beta/models/" + encodeURIComponent(models[mi]) +
          ":generateContent?key=" + encodeURIComponent(keys[ki]);
        return fetch(url, {
          method: "POST", headers: { "Content-Type": "application/json" }, signal: ctl.signal,
          body: JSON.stringify({ contents: [{ role: "user", parts: [{ text: prompt }].concat(imgs) }],
            generationConfig: { temperature: 0.4, maxOutputTokens: maxTok } })
        }).then(function (r) {
          clearTimeout(timer);
          if (r.status === 200) {
            return r.json().catch(function () { return null; }).then(function (j) {
              var cand = ((j && j.candidates) || [])[0] || {};
              var txt = (((cand.content || {}).parts) || []).map(function (x) { return (x && typeof x.text === "string") ? x.text : ""; }).join("").trim();
              if (txt) { out.ok = true; out.text = txt; out.model = models[mi]; out.label = "Gemini"; return out; }
              out.detail = "빈 응답"; return one(ki, mi + 1);
            });
          }
          out.status = r.status; out.detail = "HTTP " + r.status;
          if (r.status === 400 || r.status === 404) return one(ki, mi + 1);   // 이미지 미지원 모델 → 다음 모델
          return one(ki + 1, 0);                                              // 401·403·429 → 다음 키
        }, function (e) {
          clearTimeout(timer);
          out.detail = (e && e.name === "AbortError") ? "응답 시간 초과" : "연결 실패";
          return one(ki, mi + 1);
        });
      }
      return one(0, 0);
    },
    ask: function (o) {
      var A = ai();
      var t0 = Date.now();
      if (!A || typeof A.callAI !== "function") {
        return Promise.resolve({ ok: false, detail: "새벽엔진 엔진이 아직 준비되지 않았습니다", provider: "nh" });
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
    /* 🌐 실시간 웹 그라운딩 — 추측 전에 공개 출처를 읽는다(위키·DDG·구글뉴스 RSS). */
    search: function (q) {
      var query = String((q && q.query) || q || "").trim();
      if (!query) return Promise.resolve({ ok: false, results: [], detail: "검색어 없음" });
      var strip = function (s) { return String(s || "").replace(/<[^>]*>/g, " ").replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/\s+/g, " ").trim(); };
      var out = [];
      function wiki(lang, base) {
        return fetch(base + "?action=query&format=json&origin=*&list=search&srlimit=4&srsearch=" + encodeURIComponent(query))
          .then(function (r) { return r.ok ? r.json() : null; })
          .then(function (j) {
            var hits = ((j && j.query || {}).search) || [];
            hits.forEach(function (h) {
              out.push({ title: h.title, url: base.replace("/w/api.php", "/wiki/") + encodeURIComponent(String(h.title).replace(/ /g, "_")), snippet: strip(h.snippet), source: "wikipedia-" + lang });
            });
          }).catch(function () {});
      }
      return wiki("ko", "https://ko.wikipedia.org/w/api.php")
        .then(function () { return out.length ? null : wiki("en", "https://en.wikipedia.org/w/api.php"); })
        .then(function () {
          return fetch("https://api.duckduckgo.com/?no_html=1&skip_disambig=1&format=json&q=" + encodeURIComponent(query))
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (j) {
              if (j && j.AbstractText && j.AbstractURL) out.push({ title: j.Heading || query, url: j.AbstractURL, snippet: strip(j.AbstractText).slice(0, 240), source: "duckduckgo" });
            }).catch(function () {});
        })
        .then(function () {
          var feed = "https://news.google.com/rss/search?q=" + encodeURIComponent(query) + "&hl=ko&gl=KR&ceid=KR:ko";
          return fetch("https://api.allorigins.win/raw?url=" + encodeURIComponent(feed))
            .then(function (r) { return r.ok ? r.text() : ""; })
            .then(function (xml) {
              (String(xml || "").match(/<item>[\s\S]*?<\/item>/g) || []).slice(0, 4).forEach(function (it) {
                var t = (it.match(/<title>([\s\S]*?)<\/title>/) || [])[1] || "";
                var l = (it.match(/<link>([\s\S]*?)<\/link>/) || [])[1] || "";
                var d = (it.match(/<pubDate>([\s\S]*?)<\/pubDate>/) || [])[1] || "";
                if (l) out.push({ title: strip(t).slice(0, 120), url: strip(l), snippet: strip(d).slice(0, 80), published: strip(d), source: "google-news" });
              });
            }).catch(function () {});
        })
        .then(function () {
          var uniq = [], seen = {};
          out.forEach(function (x) { if (x.url && !seen[x.url]) { seen[x.url] = 1; uniq.push(x); } });
          return { ok: uniq.length > 0, query: query, results: uniq.slice(0, 6), sources: uniq.map(function (x) { return x.source; }) };
        });
    },
    read: function (u, n) {
      var url = String(u || "").trim();
      if (!/^https?:\/\//i.test(url)) return Promise.resolve({ ok: false, error: "주소 오류" });
      var strip = function (s) { return String(s || "").replace(/<script[\s\S]*?<\/script>/gi, " ").replace(/<style[\s\S]*?<\/style>/gi, " ").replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim(); };
      var chain = ["https://api.allorigins.win/raw?url=" + encodeURIComponent(url), "https://r.jina.ai/" + url];
      function one(i) {
        if (i >= chain.length) return Promise.resolve({ ok: false, error: "본문을 읽지 못했습니다(차단·프록시 제한)" });
        return fetch(chain[i]).then(function (r) { return r.ok ? r.text() : ""; }).then(function (raw) {
          var text = strip(raw).slice(0, Math.max(1000, Math.min(8000, +n || 6000)));
          if (text && text.length > 80) return { ok: true, url: url, chars: text.length, text: text };
          return one(i + 1);
        }).catch(function () { return one(i + 1); });
      }
      return one(0);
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
