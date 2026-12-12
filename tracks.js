/* 🧩 가동 요소 추가·확장 — 8개 기본 트랙 밖에 새 가동 요소를 켜고 끄고, 캡틴 AI에게 바로 지시한다.
   저장: 이 기기(localStorage) + GitHub PAT가 있으면 data/autopilot-settings.json 에도 남겨 다른 기기에서도 같게 본다.
   원칙: 여기서 켜고 끄는 것은 '화면 표시 + 캡틴 AI 지시서에 넣을 요소'다.
        실제 무인 실행은 GitHub Actions(autopilot.yml)가 하므로, 실행 자체를 멈춘다고 말하지 않는다. */
(function () {
  "use strict";

  var KEY = "nh.tracks.v1";
  var CORE = [
    { key: "monitor", name: "앱·채널 점검", emoji: "📡", desc: "앱 9곳·수익 채널 응답 확인" },
    { key: "content", name: "콘텐츠·블로그", emoji: "✍️", desc: "블로그·전자책·카피 초안" },
    { key: "brief", name: "일일 브리핑", emoji: "🧮", desc: "환율·마진·세금 계산" },
    { key: "affiliate", name: "쿠팡·해외제휴", emoji: "🛒", desc: "로켓직구·K-상품 문안" },
    { key: "youtube", name: "유튜브 3채널", emoji: "🎬", desc: "롱폼·곡·숏츠 패키지" },
    { key: "contests", name: "공모전 패키지", emoji: "🏆", desc: "심사 공략·발표 구성" },
    { key: "discovery", name: "수익 발굴", emoji: "🚀", desc: "새 수익원 5건 조사" },
    { key: "pop", name: "POP 틀", emoji: "🖼️", desc: "마트 POP 틀 — 이틀에 1회 3종(가격 대문짝 우선)" }
  ];
  var SUGGEST = [
    { id: "pop-category", title: "마트 업종별 POP 확장", emoji: "🏪",
      desc: "청과·정육·수산·베이커리·반찬처럼 업종별로 나눠 POP 틀을 만들고, 매장 진열 위치까지 표시합니다." },
    { id: "webtool-bank", title: "무료 웹툴 뱅크 확장", emoji: "🧮",
      desc: "단위가격·마진·부가세 말고도 20종을 더 만들어 검색 유입을 넓힙니다(전부 0원·자체 계산)." },
    { id: "k-global", title: "해외 K-상품 제휴", emoji: "🌍",
      desc: "올리브영 글로벌·Jolse·StyleKorean 같은 실제 배송 가능한 제휴를 넓히고 통관·배송 문구를 점검합니다." },
    { id: "contest-ip", title: "공모전 IP 검수", emoji: "🛡️",
      desc: "출품 전에 표절·상표·초상권·타사 이미지 사용을 한 번 더 검사해 감점·분쟁을 막습니다." }
  ];

  var $ = function (s) { return document.querySelector(s); };
  var A = window.NH_ACTOR;
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function read() {
    try {
      var j = JSON.parse(localStorage.getItem(KEY) || "null");
      if (j && typeof j === "object") {
        j.off = Array.isArray(j.off) ? j.off : [];
        j.extra = Array.isArray(j.extra) ? j.extra : [];
        j.on = Array.isArray(j.on) ? j.on : [];
        return j;
      }
    } catch (e) { /* 기본값 */ }
    return { off: [], on: [], extra: [] };
  }
  function write(v) { try { localStorage.setItem(KEY, JSON.stringify(v)); } catch (e) {} }

  function state() {
    var s = read();
    var extras = SUGGEST.map(function (x) {
      var mine = null;
      for (var i = 0; i < s.extra.length; i++) if (s.extra[i].id === x.id) mine = s.extra[i];
      return { id: x.id, title: x.title, emoji: x.emoji, desc: x.desc, on: s.on.indexOf(x.id) >= 0, custom: false };
    });
    s.extra.forEach(function (x) {
      if (x && x.id && !SUGGEST.some(function (y) { return y.id === x.id; })) {
        extras.push({ id: x.id, title: x.title, emoji: x.emoji || "🧩", desc: x.desc || "", on: s.on.indexOf(x.id) >= 0, custom: true });
      }
    });
    return { off: s.off, on: s.on, extras: extras };
  }
  function offSet() {
    var o = {};
    read().off.forEach(function (k) { o[k] = 1; });
    return o;
  }

  function badgeFor(kind) {
    return A ? A.badge(kind, { xs: true }) : "";
  }

  /* ── 화면 ── */
  function render() {
    var boxC = $("#trackCores"), boxE = $("#trackExtra");
    if (!boxC && !boxE) return;
    var st = state();
    var off = {};
    st.off.forEach(function (k) { off[k] = 1; });

    if (boxC) {
      boxC.innerHTML = CORE.map(function (t) {
        var on = !off[t.key];
        return '<div class="tk-row' + (on ? "" : " is-off") + '">' +
          '<span class="tk-emoji" aria-hidden="true">' + t.emoji + "</span>" +
          '<span class="tk-main"><b>' + esc(t.name) + "</b><small>" + esc(t.desc) + "</small></span>" +
          '<span class="tk-who">' + (A ? A.badge("night", { xs: true }) : "") + "</span>" +
          '<button type="button" class="tk-switch' + (on ? " is-on" : "") + '" role="switch" aria-checked="' + on + '" data-core="' + esc(t.key) + '">' +
            '<i></i><span>' + (on ? "ON" : "OFF") + "</span></button>" +
          "</div>";
      }).join("");
    }

    if (boxE) {
      boxE.innerHTML = st.extras.map(function (x) {
        return '<div class="tk-card' + (x.on ? " is-on" : "") + '">' +
          '<div class="tk-card-top"><span class="tk-title">' + esc(x.emoji) + " " + esc(x.title) + "</span>" +
            '<button type="button" class="tk-switch small' + (x.on ? " is-on" : "") + '" role="switch" aria-checked="' + x.on + '" data-extra="' + esc(x.id) + '">' +
            '<i></i><span>' + (x.on ? "ON" : "OFF") + "</span></button></div>" +
          '<p class="tk-desc">' + esc(x.desc) + "</p>" +
          '<div class="tk-card-foot">' +
            '<span class="tk-who">' + (A ? A.badge("night", { xs: true }) : "🦅") + '<span class="tk-arrow" aria-hidden="true">→</span>' + (A ? A.badge("pickle", { xs: true }) : "🥒") + "</span>" +
            '<button type="button" class="btn-mini accent tk-go" data-send="' + esc(x.id) + '">🤖 캡틴에게 지시</button>' +
            (x.custom ? '<button type="button" class="btn-mini tk-del" data-del="' + esc(x.id) + '">삭제</button>' : "") +
          "</div></div>";
      }).join("");
    }

    var note = $("#trackAddNote");
    if (note) {
      var onN = st.extras.filter(function (x) { return x.on; }).length;
      note.textContent = "기본 " + (CORE.length - st.off.length) + "/" + CORE.length + " 가동 · 새 요소 " + onN + "/" + st.extras.length + " 켜짐";
    }
    var nav = $("#trackAddNav");
    if (nav) {
      var onN2 = st.extras.filter(function (x) { return x.on; }).length;
      nav.textContent = onN2 ? "켜짐 " + onN2 : "";
    }

    boxC && boxC.querySelectorAll("[data-core]").forEach(function (b) {
      b.addEventListener("click", function () {
        var k = b.getAttribute("data-core");
        var cur = read();
        var i = cur.off.indexOf(k);
        if (i >= 0) cur.off.splice(i, 1); else cur.off.push(k);
        write(cur); render(); window.NH_PROGRESS && window.NH_PROGRESS.render(); pushToRepo();
      });
    });
    boxE && boxE.querySelectorAll("[data-extra]").forEach(function (b) {
      b.addEventListener("click", function () {
        var id = b.getAttribute("data-extra");
        var cur = read();
        var i = cur.on.indexOf(id);
        if (i >= 0) cur.on.splice(i, 1); else cur.on.push(id);
        write(cur); render(); window.NH_PROGRESS && window.NH_PROGRESS.render(); pushToRepo();
      });
    });
    boxE && boxE.querySelectorAll("[data-send]").forEach(function (b) {
      b.addEventListener("click", function () { instruct(b.getAttribute("data-send")); });
    });
    boxE && boxE.querySelectorAll("[data-del]").forEach(function (b) {
      b.addEventListener("click", function () {
        var id = b.getAttribute("data-del");
        var cur = read();
        cur.extra = cur.extra.filter(function (x) { return x.id !== id; });
        cur.on = cur.on.filter(function (x) { return x !== id; });
        write(cur); render(); window.NH_PROGRESS && window.NH_PROGRESS.render(); pushToRepo();
      });
    });
  }

  function findExtra(id) {
    var list = state().extras;
    for (var i = 0; i < list.length; i++) if (list[i].id === id) return list[i];
    return null;
  }

  /* 캡틴 AI에게 새 가동 요소를 지시 — 실제로 만드는 건 캡틴(기획·검수) → 나이트(제작·배포) → 피클(업로드) */
  function instruct(id) {
    var x = findExtra(id);
    if (!x) return;
    var msg = "가동 요소를 하나 추가해줘 — 「" + x.title + "」. " +
      (x.desc ? "설명: " + x.desc + " " : "") +
      "조건: 0원·자체 창작만(남의 이미지·글 사용 금지), 개인정보·실명 0건, 법적 위험 표현 0건. " +
      "결과는 오늘 올릴 카드로 만들어 나이트 대기열에 넣고, 실제 배포 URL과 함께 오늘 업무 보고에 🥒 피클 마무리로 남겨줘.";
    if (window.NH_CHAT && window.NH_CHAT.open) {
      window.NH_CHAT.open();
      if (window.NH_CHAT.send) { window.NH_CHAT.send(msg); return; }
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(msg).then(function () {
        if (window.NH_UI && window.NH_UI.toast) window.NH_UI.toast("지시문을 복사했습니다 — 캡틴 AI에 붙여넣으세요");
      }).catch(function () {});
    }
  }

  /* ── 저장소 동기화(선택) — PAT 있을 때만. 없으면 조용히 이 기기에만. ── */
  function pushToRepo() {
    var token = "";
    try { token = (localStorage.getItem("nh.gh.pat") || "").trim(); } catch (e) { token = ""; }
    var status = $("#trackAddOut");
    if (!token) { if (status) status.textContent = "이 기기에 저장했습니다. GitHub PAT가 있으면 다른 기기에서도 같은 설정으로 보입니다."; return; }
    var api = "https://api.github.com/repos/wewinjps/nighthawk-command/contents/data/autopilot-settings.json";
    var H = { Authorization: "token " + token, Accept: "application/vnd.github+json" };
    var st = state();
    fetch(api, { headers: H, cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : { sha: null, content: "" }; })
      .then(function (cur) {
        var body = {};
        try { body = JSON.parse(decodeURIComponent(escape(atob(String(cur.content || "").replace(/\n/g, ""))))) || {}; } catch (e) { body = {}; }
        body.tracks_ui = {
          off: st.off,
          extra_on: st.on,
          extra: st.extras.map(function (x) { return { id: x.id, title: x.title, on: x.on }; }),
          updated_at: new Date().toISOString(),
          note: "가동 요소 화면 설정. 실제 무인 실행은 autopilot.yml 이 하며, 이 값은 캡틴 지시서·화면 표시에 쓰입니다."
        };
        var b64 = btoa(unescape(encodeURIComponent(JSON.stringify(body, null, 2) + "\n")));
        var payload = { message: "chore(tracks): 가동 요소 설정 — ON " + st.on.length + " · OFF " + st.off.length, content: b64, branch: "main" };
        if (cur && cur.sha) payload.sha = cur.sha;
        return fetch(api, { method: "PUT", headers: Object.assign({ "Content-Type": "application/json" }, H), body: JSON.stringify(payload) })
          .then(function (res) {
            if (status) status.textContent = res.ok ? "✅ 이 기기 + 저장소에 저장했습니다." : "이 기기에만 저장했습니다(저장소 반영 실패: HTTP " + res.status + ").";
          });
      })
      .catch(function () { if (status) status.textContent = "이 기기에만 저장했습니다(저장소 연결 실패)."; });
  }

  function init() {
    if (!$("#trackAddBlock")) return;
    render();
    var form = $("#trackAddForm");
    if (form) form.addEventListener("submit", function (e) {
      e.preventDefault();
      var inp = $("#trackAddInput");
      var v = (inp.value || "").trim();
      if (!v) return;
      var cur = read();
      var id = "c-" + Date.now().toString(36);
      cur.extra.push({ id: id, title: v.slice(0, 40), desc: "내가 추가한 가동 요소", emoji: "🧩" });
      cur.on.push(id);
      write(cur); inp.value = ""; render();
      if (window.NH_UI && window.NH_UI.toast) window.NH_UI.toast("가동 요소를 추가했습니다 — 캡틴에게 지시를 누르세요");
      pushToRepo();
    });
  }

  window.NH_TRACKS = { coreOff: offSet, state: state, render: render };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
