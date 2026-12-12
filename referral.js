/* 🔗 피클 친구추천 코드·링크 관리 + 전체 리셋 (2026-12-12 대표 지시 #31839)
   ─ 단일 진실 원천: 저장소의 data/referral-config.json
     · 사용자가 새 코드(또는 전체 URL)를 넣고 [저장 · 전체 리셋]을 누르면
       ① 이 기기(localStorage)에 즉시 반영 → 대시보드의 모든 홍보 문구·CTA·공유 링크가 새 코드로 바뀐다
       ② GitHub PAT 가 있으면 data/referral-config.json 을 version+1 로 커밋 → 다음 회차부터 나이트가 새 코드로 생산
       ③ PAT 가 없으면 같은 JSON 을 내려받기/복사해서 저장소에 올리면 된다(즉시 프리뷰는 이 기기에서 계속 동작)
   ─ 문자 그대로의 규칙: 실명·전화번호·주소 0건. 보상은 '친구가 초대 링크로 가입을 마치면 양쪽에 전체 초기화 티켓'으로만 쓴다. */
(function () {
  "use strict";
  var $ = function (s) { return document.querySelector(s); };
  var LS = "nh.referral.config.v1";          // 이 기기의 최신 설정(저장소 파일보다 우선)
  var PAT_KEYS = ["nh.gh.pat", "mas.ghKey"];
  var OWNER = "wewinjps", REPO = "nighthawk-command", PATH = "data/referral-config.json";
  var DEFAULT = { code: "3VKG6LFQJ482", url: "https://pickle.com/i/3VKG6LFQJ482", version: 1, updated_at: "" };
  var BASE = "https://pickle.com/i/";
  var state = { cfg: Object.assign({}, DEFAULT), source: "기본값", at: "" };

  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function toast(m) { if (window.NH_UI && window.NH_UI.toast) window.NH_UI.toast(m); }
  function pat() {
    for (var i = 0; i < PAT_KEYS.length; i++) { var v = (lsGet(PAT_KEYS[i]) || "").trim(); if (v) return v; }
    return "";
  }
  function kstNow() {
    var f = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit" });
    return f.format(new Date());
  }

  /* ── 값 정규화: 코드만 넣어도, 전체 URL 을 넣어도 ── */
  function normalize(raw) {
    var v = String(raw || "").trim();
    if (!v) return null;
    var m = v.match(/pickle\.com\/i\/([A-Za-z0-9_-]+)/);
    var code = m ? m[1] : v.replace(/\s+/g, "");
    if (!/^[A-Za-z0-9_-]{4,40}$/.test(code)) return null;
    return { code: code, url: BASE + code };
  }

  /* ── 읽기: ① 이 기기 저장값 ② 저장소 파일 ③ 기본값 ── */
  function loadLocal() {
    try {
      var o = JSON.parse(lsGet(LS) || "null");
      if (o && o.code) return o;
    } catch (e) {}
    return null;
  }
  function fetchRepo() {
    return fetch(PATH + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .catch(function () { return null; });
  }
  function apply(cfg, source, broadcast) {
    state.cfg = {
      code: cfg.code || DEFAULT.code,
      url: cfg.url || BASE + (cfg.code || DEFAULT.code),
      version: Math.max(1, parseInt(cfg.version || 1, 10)),
      updated_at: cfg.updated_at || ""
    };
    state.source = source;
    // 기존 공간(spaces.js)의 추천 링크 저장 슬롯과 맞춘다 — 한 곳만 고치면 전체가 같은 값
    lsSet("nh.referral.v1", JSON.stringify(state.cfg.url));
    if (broadcast) {
      try { document.dispatchEvent(new CustomEvent("nh:referral", { detail: state.cfg })); } catch (e) {}
    }
    render();
    return state.cfg;
  }
  function boot() {
    var local = loadLocal();
    if (local) { apply(local, "이 기기 저장값", true); }
    fetchRepo().then(function (remote) {
      if (!remote || !remote.code) { if (!local) apply(DEFAULT, "기본값", true); return; }
      // 저장소가 이 기기보다 새 버전이면 저장소 값을 따른다(다른 기기에서 바꾼 경우)
      if (!local || parseInt(remote.version || 1, 10) > parseInt(local.version || 1, 10)) {
        apply(remote, "저장소 파일", true);
      } else {
        apply(local, "이 기기 저장값", true);
      }
    });
  }

  /* ── 저장: 이 기기 즉시 + (PAT 있으면) 저장소 커밋 ── */
  function save(raw, opts) {
    opts = opts || {};
    var norm = normalize(raw);
    if (!norm) return { ok: false, msg: "코드(영문·숫자) 또는 https://pickle.com/i/... 주소를 넣어 주세요." };
    var cur = state.cfg;
    var next = {
      code: norm.code,
      url: norm.url,
      version: parseInt(cur.version || 1, 10) + 1,   // 버전을 올려야 나이트가 자동 리셋한다
      updated_at: new Date().toISOString(),
      previous: { code: cur.code, url: cur.url, version: cur.version },
      source: "dashboard"
    };
    lsSet(LS, JSON.stringify(next));
    apply(next, "이 기기 저장값(방금)", true);
    var out = $("#refAdminOut");
    var needPush = pat();
    if (needPush) {
      pushRepo(next).then(function (msg) {
        if (out) out.innerHTML = '✅ 저장 · 전체 리셋 완료 — 새 코드 <b>' + esc(next.code) + '</b> (v' + next.version + ')<br>' +
          '<span class="hint">' + esc(msg) + '</span>';
        toast("추천 코드를 바꾸고 전체 리셋했습니다");
      }).catch(function (err) {
        if (out) out.innerHTML = '⚠️ 이 기기에는 저장했지만 저장소 커밋은 실패했습니다 — <b>' + esc(String(err && err.message || err)) + '</b><br>' +
          '<span class="hint">아래 [JSON 복사]·[JSON 내려받기]로 data/referral-config.json 을 직접 올리면 다음 회차부터 자동 반영됩니다.</span>';
      });
    } else {
      if (out) out.innerHTML = '✅ 이 기기에 저장 · 전체 리셋 완료 — 새 코드 <b>' + esc(next.code) + '</b> (v' + next.version + ')<br>' +
        '<span class="hint">GitHub 토큰이 없어 저장소 파일은 커밋하지 않았습니다. [JSON 복사]로 내용을 복사해 저장소 <b>' + PATH + '</b> 에 붙여 넣으면 나이트도 새 코드로 생산합니다.</span>';
      toast("이 기기에서 새 코드로 리셋했습니다");
    }
    return { ok: true, cfg: next };
  }

  function b64utf8(str) {
    var bytes = new TextEncoder().encode(str), bin = "";
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  }
  function jsonText(cfg) {
    return JSON.stringify({
      schema: 1, code: cfg.code, url: cfg.url, version: cfg.version,
      updated_at: cfg.updated_at || new Date().toISOString(), source: "dashboard",
      note: "피클 친구추천 단일 진실 원천. code·url 을 바꾸고 version 을 올리면 나이트호크의 모든 홍보물이 자동 리셋됩니다."
    }, null, 2) + "\n";
  }
  function pushRepo(cfg) {
    var t = pat();
    if (!t) return Promise.reject(new Error("GitHub 토큰 없음"));
    var api = "https://api.github.com/repos/" + OWNER + "/" + REPO + "/contents/" + PATH;
    var headers = { Authorization: "token " + t, Accept: "application/vnd.github+json", "Content-Type": "application/json" };
    return fetch(api + "?ref=main", { headers: headers })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        var body = {
          message: "feat(referral): 피클 친구추천 코드 " + cfg.code + " (v" + cfg.version + ") — 홍보물 전체 리셋",
          content: b64utf8(jsonText(cfg)),
          branch: "main"
        };
        if (j && j.sha) body.sha = j.sha;
        return fetch(api, { method: "PUT", headers: headers, body: JSON.stringify(body) });
      })
      .then(function (r) {
        if (!r.ok) return r.json().then(function (e) { throw new Error((e && e.message) || ("HTTP " + r.status)); });
        return "저장소 커밋 완료 — 다음 회차부터 나이트가 새 코드로 홍보 카드·대기열을 다시 만듭니다(1~2분 뒤 반영).";
      });
  }

  function copy(text, msg) {
    var s = String(text || "");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(s).then(function () { toast(msg || "복사했습니다"); })
        .catch(function () { fallback(); });
    } else { fallback(); }
    function fallback() {
      var ta = document.createElement("textarea");
      ta.value = s; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); toast(msg || "복사했습니다"); } catch (e) { toast("복사 실패 — 길게 눌러 선택해 주세요"); }
      document.body.removeChild(ta);
    }
  }

  /* ── 커뮤니티별 홍보 팩(대시보드에서 바로 복사) ──
     커뮤니티마다 톤·금기사항이 다르므로 문안을 따로 둔다. {code} {url} 만 치환된다. */
  var PACKS = [
    {
      key: "thread", label: "① 스레드 · X (짧은 후기형)", tone: "담백한 1인칭 후기 · 광고 냄새 최소",
      text: "요즘 일 정리를 이렇게 하고 있습니다.\n" +
        "메일·일정·공모전 마감이 한 화면에 정리되니까, 퇴근 후에 '뭐부터 하지'로 30분씩 날리는 일이 없어졌어요.\n" +
        "AI 비서 피클 쓰고 있는데, 하루 한도가 있어서 추천으로 시작하면 나와 친구 모두 전체 초기화 티켓이 들어옵니다.\n" +
        "필요한 사람만 보세요 → {url}\n(추천코드 {code})",
      avoid: ["'수익 보장'·'돈 벌어준다' 같은 표현 금지", "링크는 첫 답글에 두고 본문에는 '첫 답글 참고'만", "같은 문구를 하루에 여러 계정에 올리지 않기"]
    },
    {
      key: "reels", label: "② 인스타 릴스 · 유튜브 쇼츠 (캡션+고정댓글)", tone: "짧은 훅 → 쓰는 장면 → 링크 안내",
      text: "[캡션]\n퇴근하고 두 번째 출근하는 사람을 위한 20초.\n메일·일정·공모전 마감을 대신 정리해 두면, 아침엔 확인만 하면 됩니다.\n프로필 링크에서 추천코드 {code} 로 시작하면 양쪽에 전체 초기화 티켓이 들어와요.\n\n[고정댓글]\n프로필 링크 → {url}\n추천코드 {code} (링크로 들어가면 자동 입력)\n하루 한도가 있는 서비스라 추천으로 시작하면 둘 다 이득입니다.",
      avoid: ["인스타 캡션에는 외부 링크가 눌리지 않는다 — '프로필 링크'로만 안내", "해시태그는 8개 이내(도배 금지)", "같은 영상을 두 계정에 같은 날 올리지 않기"]
    },
    {
      key: "tiktok", label: "③ 틱톡 (캡션+해시태그)", tone: "15~20초 훅 · 자막 중심",
      text: "잠들기 전 10분, 내일 할 일을 대신 정리해 두는 AI.\n아침에 확인만 하면 끝 — 하루가 달라집니다.\n프로필 링크 + 추천코드 {code}\n{url}\n\n#AI비서 #일정관리 #직장인루틴 #생산성 #자동화 #피클",
      avoid: ["틱톡은 캡션 링크가 제한될 수 있음 — 프로필 링크 우선", "하루 2~3건·2시간 간격", "같은 영상 재업로드 시 자막 위치만 바꾸기"]
    },
    {
      key: "blog", label: "④ 네이버 블로그 · 카페 (정보공유형)", tone: "정보 글 1,800자 · 링크는 마지막 한 줄",
      text: "제목: 밀린 일을 30분에 정리하는 순서 (AI 비서 활용)\n\n" +
        "1. 무엇이 밀렸는지 한 화면에 모으기 — 메일·일정·마감 공고를 각각 열어 보지 않고 한 목록으로 만듭니다.\n" +
        "2. 반복 업무를 넘기는 기준 3가지 — ① 매주 같은 형식 ② 사람이 안 봐도 되는 확인 ③ 결과물이 문서로 남는 일.\n" +
        "3. 결과 확인 5분 루틴 — 아침에 목록만 훑고, 틀린 것 1개만 고칩니다.\n\n" +
        "저는 이 방식을 피클로 돌리고 있습니다. 하루 한도가 있어서 추천 링크로 시작하면 양쪽에 전체 초기화 티켓이 들어옵니다.\n" +
        "▶ 참고: {url} (추천코드 {code})\n\n#AI비서 #일정관리 #공모전 #직장인",
      avoid: ["카페는 운영진 홍보 규정을 먼저 확인(무단 홍보는 삭제·강퇴 사유)", "본문에 같은 문장 반복·키워드 도배 금지", "블로그는 발행 후 검색 등록까지"]
    },
    {
      key: "work", label: "⑤ 대학생 · 직장인 커뮤니티 (에브리타임·블라인드·클리앙 톤)", tone: "과장 금지 · 실제 사용 경험담 구조",
      text: "제목: 공모전 마감 놓치는 사람이 쓰면 좋은 방법 (경험담)\n\n" +
        "저는 공모전·메일·일정이 각각 흩어져 있어서 마감을 자꾸 놓쳤습니다.\n" +
        "지금은 세 가지를 한 목록으로 모으고, 아침에 5분만 확인합니다. 그 목록을 만드는 일은 AI 비서(피클)에 맡겼습니다.\n" +
        "써보니 좋았던 점: 밀린 일이 한 화면에 보여서 '뭐부터 하지' 고민이 줄었습니다.\n" +
        "아쉬운 점: 하루 사용 한도가 있어서 몰아서 쓰는 날은 부족합니다(초기화 티켓으로 보완).\n" +
        "추천 링크로 시작하면 나와 상대 모두 전체 초기화 티켓이 들어오는 구조입니다. 필요하면 참고하세요.\n" +
        "▶ {url} (추천코드 {code})",
      avoid: ["'대박'·'무조건'·'수익 보장' 등 과장 표현 금지(커뮤니티 신고 1순위)", "체험하지 않은 기능을 후기처럼 쓰지 않기", "블라인드·에브리타임은 홍보 게시판 규정 확인 후 게시"]
    }
  ];

  function packText(p) {
    var cfg = state.cfg;
    return String(p.text).replace(/\{code\}/g, cfg.code).replace(/\{url\}/g, cfg.url);
  }

  function renderPacks() {
    var box = $("#refPacks");
    if (!box) return;
    box.innerHTML = PACKS.map(function (p) {
      return '<div class="ref-pack card">' +
        '<div class="rev-head"><h4>' + esc(p.label) + '</h4>' +
        '<span class="chip">' + esc(p.tone) + '</span></div>' +
        '<pre class="ref-pack-text">' + esc(packText(p)) + '</pre>' +
        '<div class="rev-actions">' +
        '<button type="button" class="btn-mini accent" data-pack="' + esc(p.key) + '">📋 이 문안 복사</button>' +
        '<button type="button" class="btn-mini" data-pack-avoid="' + esc(p.key) + '">⚠️ 금기사항</button>' +
        '</div>' +
        '<p class="hint" data-avoid-box="' + esc(p.key) + '" hidden>' + p.avoid.map(esc).join(" · ") + '</p>' +
        '</div>';
    }).join("");
    Array.prototype.forEach.call(box.querySelectorAll("[data-pack]"), function (b) {
      b.addEventListener("click", function () {
        var p = PACKS.filter(function (x) { return x.key === b.getAttribute("data-pack"); })[0];
        copy(packText(p), p.label + " 문안을 복사했습니다");
      });
    });
    Array.prototype.forEach.call(box.querySelectorAll("[data-pack-avoid]"), function (b) {
      b.addEventListener("click", function () {
        var box2 = box.querySelector('[data-avoid-box="' + b.getAttribute("data-pack-avoid") + '"]');
        if (box2) box2.hidden = !box2.hidden;
      });
    });
  }

  function cycleLine() {
    var c = state.cfg;
    var days = 7;
    if (!c.updated_at) return "코드 갱신일 기록 없음 — 7일마다 링크가 열리는지 확인하세요";
    var d = new Date(c.updated_at);
    if (isNaN(d.getTime())) return "코드 갱신일을 읽지 못했습니다";
    var gap = Math.max(0, Math.floor((Date.now() - d.getTime()) / 86400000));
    var left = gap % days;
    return "코드 갱신 " + c.updated_at.slice(0, 10) + " · 주기 " + (left + 1) + "/" + days + "일차 (7일마다 링크 열림 확인)";
  }

  function render() {
    var box = $("#refAdminPanel");
    if (!box) return;
    var c = state.cfg;
    box.innerHTML =
      '<div class="ref-row"><label for="refAdminInput">추천 코드 또는 초대 URL</label>' +
        '<input id="refAdminInput" type="text" inputmode="text" spellcheck="false" placeholder="예: 3VKG6LFQJ482 또는 https://pickle.com/i/…" value="' + esc(c.url) + '">' +
      '</div>' +
      '<div class="ref-row"><span class="ref-now">현재 코드 <b>' + esc(c.code) + '</b> · v' + esc(c.version) + ' · 출처 ' + esc(state.source) + '</span></div>' +
      '<div class="rev-actions">' +
        '<button type="button" class="btn-mini accent" id="refAdminSave">💾 저장 · 전체 리셋</button>' +
        '<button type="button" class="btn-mini" id="refAdminReset">🔄 같은 코드로 다시 리셋(v+1)</button>' +
        '<a class="btn-mini" href="' + esc(c.url) + '" target="_blank" rel="noopener noreferrer">🔎 링크 열어 확인</a>' +
        '<button type="button" class="btn-mini" id="refAdminCopyJson">📋 JSON 복사</button>' +
        '<button type="button" class="btn-mini" id="refAdminDlJson">⬇️ JSON 내려받기</button>' +
      '</div>' +
      '<p class="hint">' + esc(cycleLine()) + '<br>' +
        '리셋하면 이 대시보드의 홍보 문안·CTA·공유 링크와 나이트호크 <b>pickle-promo</b> 대기 카드가 새 코드로 다시 만들어집니다. ' +
        'GitHub PAT가 있으면 저장소 <b>' + PATH + '</b> 까지 원클릭 커밋, 없으면 내려받은 JSON을 그 경로에 올리면 됩니다.</p>' +
      '<p class="hint" id="refAdminOut">코드를 바꾸면 옛 코드로 만든 홍보물은 폐기되고(기록은 pickle-promo-archive.json) 새 카드가 생성됩니다.</p>';

    var saveB = $("#refAdminSave");
    if (saveB) saveB.addEventListener("click", function () {
      var v = ($("#refAdminInput") || {}).value || "";
      save(v);
    });
    var resetB = $("#refAdminReset");
    if (resetB) resetB.addEventListener("click", function () { save(c.code); });
    var cj = $("#refAdminCopyJson");
    if (cj) cj.addEventListener("click", function () { copy(jsonText(c), "data/referral-config.json 내용을 복사했습니다"); });
    var dl = $("#refAdminDlJson");
    if (dl) dl.addEventListener("click", function () {
      var blob = new Blob([jsonText(c)], { type: "application/json" });
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = "referral-config.json";
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1500);
      toast("referral-config.json 내려받기 시작");
    });
    renderPacks();
  }

  /* ── 공개 API — 다른 스크립트는 이 값만 보면 된다 ── */
  window.NH_REF = {
    get: function () { return Object.assign({}, state.cfg); },
    save: save,
    normalize: normalize,
    packs: PACKS,
    packText: function (key) {
      var p = PACKS.filter(function (x) { return x.key === key; })[0];
      return p ? packText(p) : "";
    },
    reload: boot
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
  document.addEventListener("nh:referral-local", function () { boot(); });
})();
