/* 🔄 캡틴 AI 자동 업데이트 — 나이트호크가 캡틴 AI가 만든 새 모듈을 스스로 받아 붙인다.
   · data/custom-modules.json 을 읽어 대시보드에 '자동화 모듈' 카드로 그린다(새로고침 없이 다시 그린다).
   · [🔄 지금 업데이트] → 캡틴 AI가 새 모듈 2~3개를 JSON으로 만든다 → 바로 카드로 붙는다(이 기기).
   · GitHub 토큰이 있으면 data/custom-modules.json 에 커밋해 영구 반영(다음 방문에도 유지).
   · 소스 구조까지 바꿔야 하면 🤖 피클에게 코드 반영을 맡긴다.
   원칙: 0원 · 자체 창작 · 금칙어 0건 · 실명/토큰 하드코딩 금지. */
(function () {
  "use strict";
  var REPO = "wewinjps/nighthawk-command";
  var BRANCH = "main";
  var FILE = "data/custom-modules.json";
  var LOCAL_KEY = "nh.modules.local";
  var PAT_KEY = "nh.gh.pat";

  var $ = function (s) { return document.querySelector(s); };
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function toast(msg) {
    var t = document.getElementById("toast");
    if (!t) { console.log(msg); return; }
    t.textContent = msg; t.classList.add("on");
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.classList.remove("on"); }, 2600);
  }
  function pat() { try { return (localStorage.getItem(PAT_KEY) || "").trim(); } catch (e) { return ""; } }
  function b64utf8(s) {
    var bytes = new TextEncoder().encode(s), bin = "";
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  }

  var S = { base: { schema: 1, modules: [] }, local: [], busy: false, preview: [] };

  function merged() {
    var out = [], seen = {};
    (S.base.modules || []).concat(S.local || []).forEach(function (m) {
      if (!m || !m.title || seen[m.id]) return;
      seen[m.id] = 1; out.push(m);
    });
    return out;
  }

  function render() {
    var box = $("#autoModules");
    if (!box) return;
    var list = merged();
    var head = '<div class="mod-head"><b>' + list.length + '개 모듈</b>' +
      '<span>' + (S.base.updated_at ? "마지막 갱신 " + esc(String(S.base.updated_at).slice(0, 16).replace("T", " ")) : "기본 모듈") + "</span></div>";
    box.innerHTML = head + '<div class="mod-grid">' + list.map(function (m) {
      return '<article class="mod-card">' +
        '<div class="mod-top"><span class="mod-tag">' + esc(m.tag || m.kind || "모듈") + "</span>" +
        '<b>' + esc(m.title) + "</b></div>" +
        '<p>' + esc(m.desc || "") + "</p>" +
        '<div class="mod-steps">' + (m.steps || []).slice(0, 5).map(function (s) {
          return "<span>" + esc(s) + "</span>";
        }).join("") + "</div>" +
        '<div class="mod-acts"><button type="button" class="btn-mini accent" data-mod-run="' + esc(m.id) + '">▶ 실행</button>' +
        (m.where ? '<a class="btn-mini" href="' + esc(m.where) + '" target="_blank" rel="noopener">열기</a>' : "") +
        "</div></article>";
    }).join("") + "</div>";
    box.querySelectorAll("[data-mod-run]").forEach(function (b) {
      b.addEventListener("click", function () { run(b.getAttribute("data-mod-run")); });
    });
  }

  function run(id) {
    var m = merged().filter(function (x) { return x.id === id; })[0];
    if (!m) return;
    var AI = window.NH_AI;
    if (!AI) { toast("AI 엔진을 불러오지 못했습니다"); return; }
    if (window.NH_CHAT && window.NH_CHAT.open) window.NH_CHAT.open();
    var prompt = (m.prompt || m.title) +
      "\n\n[조건] 0원·자체 창작·금칙어 0건(매수·매도·수익보장·목표가·손절) · 확인되지 않은 숫자는 '확인 필요' · 마지막에 '다음에 할 일 3개'.";
    if (window.NH_CHAT && window.NH_CHAT.send) {
      window.NH_CHAT.send(prompt);
      toast("「" + m.title + "」 실행을 대화에 보냈습니다");
    }
  }

  function load() {
    return fetch(FILE + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (j) {
        if (j && Array.isArray(j.modules)) { S.base = j; render(); }
      })
      .catch(function () { /* 파일이 없거나 실패하면 이 기기 모듈만 보여 준다 */ })
      .then(function () {
        try {
          var l = JSON.parse(localStorage.getItem(LOCAL_KEY) || "[]");
          if (Array.isArray(l)) S.local = l;
        } catch (e) { S.local = []; }
        render();
      });
  }

  function sysPrompt() {
    return [
      "너는 '나이트호크 AI 커맨드 센터'의 수익 자동화 설계자다. 새 자동화 모듈(파이프라인)을 JSON으로 만든다.",
      "[규칙] 1. JSON 하나만 출력: {\"modules\":[{\"id\":\"m-영문슬러그\",\"title\":\"...\",\"kind\":\"pipeline\",\"tag\":\"...\",\"desc\":\"...\",\"steps\":[\"5개 이내\"],\"prompt\":\"캡틴 AI에게 시킬 한 문단\",\"where\":\"관련 링크(없으면 빈 문자열)\"}]}",
      "2. 0원으로 시작 가능하고, 남의 저작물을 쓰지 않으며, 참가비·구독·카드 등록이 필요한 것은 만들지 않는다.",
      "3. 금칙어 금지: 매수 매도 수익보장 원금보장 목표가 손절 익절 투자권유.",
      "4. 이미 있는 모듈과 겹치지 않게, 실제로 오늘 시작할 수 있는 것만.",
      "5. prompt 는 한국어 한 문단, 결과물이 바로 나오도록 구체적으로."
    ].join("\n");
  }

  function update() {
    var AI = window.NH_AI;
    if (!AI) { toast("AI 엔진을 불러오지 못했습니다"); return; }
    if (S.busy) return;
    S.busy = true;
    var btn = $("#modUpdate"), out = $("#modOut");
    if (btn) { btn.disabled = true; btn.textContent = "만드는 중…"; }
    if (out) out.innerHTML = "캡틴 AI가 지금 현황을 보고 새 모듈을 설계하는 중…";
    var have = merged().map(function (m) { return "- " + m.title + " (" + (m.tag || "") + ")"; }).join("\n");
    var user = "[지금 있는 모듈]\n" + have + "\n\n[현황]\n" + (function () { try { return AI.factsBlock(); } catch (e) { return ""; } })() +
      "\n\n[요청] 겹치지 않는 새 모듈 2~3개를 만들어 줘. 특히 글로벌(해외 판매·해외 공모전·다국어) 쪽을 1개 이상 넣어 줘.";
    AI.callAI(sysPrompt(), user).then(function (res) {
      var t = String(res.text || "").trim().replace(/^```(?:json)?/i, "").replace(/```$/, "");
      var a = t.indexOf("{"), b = t.lastIndexOf("}");
      if (a < 0) throw new Error("JSON을 찾지 못했습니다");
      var j = JSON.parse(t.slice(a, b + 1));
      var mods = (j.modules || []).filter(function (m) { return m && m.title && m.prompt; }).slice(0, 3);
      if (!mods.length) throw new Error("새 모듈이 없습니다");
      S.preview = mods.map(function (m, i) {
        return Object.assign({}, m, { id: m.id || ("m-new-" + Date.now().toString(36) + i), kind: "pipeline", tag: m.tag || "캡틴 제안" });
      });
      if (out) {
        out.innerHTML = '<div class="mod-preview"><b>새 모듈 ' + S.preview.length + "개 제안</b>" +
          S.preview.map(function (m) { return "<div>· <b>" + esc(m.title) + "</b> — " + esc(m.desc || "") + "</div>"; }).join("") +
          '</div><div class="mod-acts"><button type="button" class="btn-mini accent" id="modApply">① 바로 붙이기(새로고침 없이)</button>' +
          '<button type="button" class="btn-mini" id="modSave">② GitHub에 저장</button>' +
          '<button type="button" class="btn-mini" id="modHand">🤖 피클에게 코드 반영</button></div>';
        var ap = $("#modApply"), sv = $("#modSave"), hd = $("#modHand");
        if (ap) ap.addEventListener("click", applyLocal);
        if (sv) sv.addEventListener("click", saveRemote);
        if (hd) hd.addEventListener("click", handoff);
      }
    }).catch(function (err) {
      if (out) out.innerHTML = '<span class="mod-bad">새 모듈을 만들지 못했습니다 · ' + esc((err && err.message) || err) + "</span>";
    }).then(function () {
      S.busy = false;
      if (btn) { btn.disabled = false; btn.textContent = "🔄 지금 업데이트"; }
    });
  }

  function applyLocal() {
    if (!S.preview.length) return;
    S.local = S.local.concat(S.preview);
    try { localStorage.setItem(LOCAL_KEY, JSON.stringify(S.local)); } catch (e) {}
    S.preview = [];
    render();
    var out = $("#modOut");
    if (out) out.innerHTML = '<span class="mod-ok">붙였습니다 — 새 카드가 바로 생겼습니다. (이 기기) 영구 반영은 GitHub에 저장을 누르세요.</span>';
    toast("새 모듈을 붙였습니다");
    var box = $("#autoModules");
    if (box) box.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function saveRemote() {
    var token = pat();
    var out = $("#modOut");
    if (!token) {
      if (out) out.innerHTML = '<span class="mod-bad">GitHub 토큰이 없습니다. 아래 [토큰 넣기]로 발행용 PAT를 넣으면 저장됩니다. (또는 🤖 피클에게 맡기기)</span>';
      return;
    }
    var payload = {
      schema: 1,
      updated_at: new Date().toISOString(),
      by: "캡틴 AI",
      note: S.base.note || "무인 자동화 파이프라인 모듈. 0원·자체 창작·금칙어 0건 원칙.",
      modules: merged().concat(S.preview)
    };
    var url = "https://api.github.com/repos/" + REPO + "/contents/" + FILE;
    var headers = { "Authorization": "token " + token, "Accept": "application/vnd.github+json", "Content-Type": "application/json" };
    if (out) out.innerHTML = "GitHub에 저장하는 중…";
    fetch(url + "?ref=" + BRANCH, { headers: headers })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (g) {
        if (!g.ok) throw new Error((g.j && g.j.message) || "파일을 읽지 못했습니다");
        return fetch(url, {
          method: "PUT", headers: headers,
          body: JSON.stringify({
            message: "feat(modules): 캡틴 AI 자동 업데이트 — 새 모듈 " + S.preview.length + "개",
            content: b64utf8(JSON.stringify(payload, null, 2) + "\n"),
            sha: g.j.sha, branch: BRANCH
          })
        });
      })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error((j && j.message) || "커밋 실패"); return j; }); })
      .then(function () {
        S.base = payload; S.preview = [];
        try { localStorage.removeItem(LOCAL_KEY); S.local = []; } catch (e) {}
        render();
        if (out) out.innerHTML = '<span class="mod-ok">GitHub에 저장했습니다 — 다른 기기에서도 1~2분 뒤 같은 모듈이 보입니다.</span>';
        toast("모듈을 저장했습니다");
      })
      .catch(function (err) {
        if (out) out.innerHTML = '<span class="mod-bad">저장하지 못했습니다 · ' + esc((err && err.message) || err) + "</span>";
      });
  }

  function handoff() {
    var list = (S.preview.length ? S.preview : merged()).slice(0, 5);
    var text = [
      "[피클에게 — 나이트호크 자동 업데이트]",
      "· 파일: deliverables/pages-nighthawk-command/data/custom-modules.json",
      "· 요청: 아래 모듈을 파일에 넣고, 화면(대시보드) 카드로 바로 보이게 해줘. 새 모듈을 실제 파이프라인으로 실행할 수 있게 필요하면 modules.js도 고쳐 줘.",
      "· 모듈:",
      list.map(function (m) { return "  - " + m.title + " / " + (m.desc || "") + " / prompt: " + String(m.prompt || "").slice(0, 200); }).join("\n"),
      "· 조건: 0원·자체 창작·금칙어 0건 · 콘솔 오류 0건 · 390/1280 가로 넘침 0건 확인 후 푸시.",
      "· API 키 평문은 절대 커밋하지 마."
    ].join("\n");
    (navigator.clipboard && window.isSecureContext ? navigator.clipboard.writeText(text) : Promise.reject())
      .then(function () { toast("피클에 넘길 요청을 복사했습니다 — 채팅에 붙여넣으세요"); })
      .catch(function () {
        var out = $("#modOut");
        if (out) out.innerHTML = '<div class="mod-preview"><b>복사가 막혔습니다 — 길게 눌러 복사하세요</b><pre class="up-pre">' + esc(text) + "</pre></div>";
      });
  }

  function init() {
    var b = $("#modUpdate");
    if (b) b.addEventListener("click", update);
    var r = $("#modRefresh");
    if (r) r.addEventListener("click", function () { load(); toast("모듈 파일을 다시 읽었습니다"); });
    load();
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) load();     // 다른 기기·자동화가 올린 새 모듈을 그때 다시 읽는다
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  window.NH_MODULES = { reload: load, render: render, update: update, state: S };
})();
