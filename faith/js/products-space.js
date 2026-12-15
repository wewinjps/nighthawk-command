/* 📦 내 상품 · 발행 목록 — 앱별 전용 큰 화면 (2026-12-16 대표 지시 #41351 · #41363 · #41376 · #41387)
 *
 * 무엇을 하나
 *   각 앱(대빵 · 믿음 · 나이트호크 · 새벽엔진) 안에서 1탭으로 열리는 **전용 큰 화면**에서
 *   그 앱이 만든 것만 **최신순 번호(1, 2, 3…)**로 본다. 다른 앱 몫은 절대 섞이지 않는다.
 *   항목을 누르면 상세 확인 → 수정·보완 사항을 적어 **[🚀 보완·조치 요청]** 을 보낸다.
 *
 * 데이터 (실시간 · 캐시 금지)
 *   https://wewinjps.github.io/nighthawk-command/data/app-count.json        (오늘 요약: 생산·발행·등록·대기)
 *   https://wewinjps.github.io/nighthawk-command/data/live-published.json   (실제 발행 대장)
 *   https://wewinjps.github.io/nighthawk-command/data/results-ledger.json    (실제 등록·게시 원장)
 *   https://wewinjps.github.io/nighthawk-command/data/pending-publish.json   (생산 창고 = 대기 카드)
 *   https://wewinjps.github.io/nighthawk-command/data/production-bank.json   (있으면 함께 — 없으면 조용히 건너뛴다)
 *   전부 ?t=Date.now() 로 부른다.
 *
 * 분야 귀속 (scripts/field_budget.py · app_count.py 와 같은 규칙)
 *   · 발행 채널 소유권 OWNER — 한 채널은 한 분야만 쓴다.
 *   · 실적 원장의 플랫폼 이름 → 분야 (Gumroad·크티… = 대빵 / Telegraph·Blogger… = 믿음 / 인스타·유튜브… = 나이트 / Devpost·크몽… = 새벽)
 *   · 대기 카드 — field 표식 → category → content 는 글 성격으로 대빵/믿음 구분
 *
 * 보완 요청 (2단계 · 크레딧 0원)
 *   ① donjul-api 서버가 자기 AI(무료 키)로 제목·본문·링크 보완안을 즉시 만들어 '🟢 자체 보완 완료'.
 *      자동화가 손댈 수 없는 것(외부 로그인·삭제·비공개 등)만 '🟠 피클 확인 대기'로 남긴다.
 *   ② 자체 보완안은 nighthawk-command 회차가 data/pending-publish.json 재발행 큐에 넣는다 → '🔄 자동 재발행 대기'.
 *   ③ 그래도 남은 건만 1시간 감시(check.sh)가 피클에게 올린다.
 *
 * 이 파일은 네 앱 폴더(captain-ai: js/ · night/js/ · nighthawk-command: dawn/js/ · faith/js/)에 같은 내용으로 있다.
 */
(function (global) {
  "use strict";

  var tag = document.currentScript;
  var CFG = {
    field: (tag && tag.getAttribute("data-field")) || "",
    app: (tag && tag.getAttribute("data-app")) || "",
    emoji: (tag && tag.getAttribute("data-emoji")) || "📦",
    api: (tag && tag.getAttribute("data-api")) || "https://donjul-api.onrender.com",
    data: (tag && tag.getAttribute("data-data")) || "https://wewinjps.github.io/nighthawk-command/data/"
  };
  if (!CFG.field) { return; }

  var FIELD = CFG.field;
  var $ = function (id) { return document.getElementById(id); };
  var LS_KEY = "cpt.prodfix." + FIELD;

  /* ── 분야 귀속표 (field_budget.py 와 같은 값) ───────────────────── */
  var CH_OWNER = {
    store: "daebbang", smartstore: "daebbang",
    naver_blog: "faith", tistory: "faith", blogger: "faith", medium: "faith",
    telegraph: "faith", devto: "faith", hashnode: "faith", indexnow: "faith",
    youtube: "nighthawk", youtube_happytree_music: "nighthawk", youtube_elysian: "nighthawk",
    youtube_maeum: "nighthawk", instagram: "nighthawk", tiktok: "nighthawk", facebook: "nighthawk",
    threads: "nighthawk", x: "nighthawk", sns: "nighthawk", pinterest: "nighthawk",
    contest: "dawn", admin: "dawn", email: "dawn"
  };
  var CH_LABEL = {
    store: "스토어", smartstore: "스마트스토어", naver_blog: "네이버 블로그", tistory: "티스토리",
    blogger: "Blogger", medium: "Medium", telegraph: "Telegraph", devto: "DEV.to",
    hashnode: "Hashnode", indexnow: "IndexNow", youtube: "유튜브",
    youtube_happytree_music: "유튜브(해피트리)", youtube_elysian: "유튜브(Elysian)",
    youtube_maeum: "유튜브(마음백과)", instagram: "인스타그램", tiktok: "틱톡", facebook: "페이스북",
    threads: "스레드", x: "X", sns: "SNS", pinterest: "핀터레스트", contest: "공모전 접수",
    admin: "운영", email: "메일"
  };
  var PLAT_FIELD = {
    "Gumroad": "daebbang", "크티": "daebbang", "그로블": "daebbang", "부크크": "daebbang",
    "유페이퍼": "daebbang", "마플샵": "daebbang", "네이버 스마트스토어": "daebbang",
    "itch.io": "daebbang", "Payhip": "daebbang", "Etsy": "daebbang", "Redbubble": "daebbang",
    "Spreadshirt": "daebbang", "Printful": "daebbang", "Amazon KDP": "daebbang", "리틀리": "daebbang",
    "네이버 블로그": "faith", "티스토리": "faith", "Blogger": "faith", "Medium": "faith",
    "DEV.to": "faith", "Hashnode": "faith", "Substack": "faith", "Telegraph": "faith",
    "유튜브": "nighthawk", "인스타그램": "nighthawk", "틱톡": "nighthawk", "페이스북": "nighthawk",
    "스레드": "nighthawk", "핀터레스트": "nighthawk", "X": "nighthawk",
    "Devpost": "dawn", "Chroma Awards": "dawn", "미디어스탯 공모": "dawn", "Flick": "dawn", "크몽": "dawn"
  };
  var CAT_FIELD = {
    storefront: "daebbang", brief: "faith", contest: "dawn", growth: "dawn",
    youtube: "nighthawk", coupang: "nighthawk", affiliate: "nighthawk"
  };
  /* 대기 카드의 '플랫폼(올릴 곳)' 이름 → 분야 — 채널 소유권이 카테고리보다 우선한다.
     예: content 카드라도 네이버 블로그·티스토리에 올라갈 카드는 믿음 몫이다(다른 앱 목록에 섞이면 안 된다). */
  var PENDING_PLATFORM_FIELD = {
    "네이버 블로그": "faith", "티스토리": "faith", "Blogger": "faith", "Blogspot 영문": "faith",
    "Medium": "faith", "Telegraph": "faith", "DEV.to": "faith", "Hashnode": "faith",
    "유튜브": "nighthawk", "유튜브 업로드": "nighthawk", "유튜브 쇼츠": "nighthawk",
    "유튜브 업로드(숏츠)": "nighthawk", "인스타그램": "nighthawk", "인스타 릴스": "nighthawk",
    "틱톡": "nighthawk", "페이스북": "nighthawk", "스레드": "nighthawk", "핀터레스트": "nighthawk",
    "공모전 접수": "dawn", "제안 메일": "dawn", "메일": "dawn",
    "스마트스토어": "daebbang", "네이버 스마트스토어": "daebbang",
    "Gumroad": "daebbang", "크티": "daebbang", "그로블": "daebbang", "부크크": "daebbang",
    "유페이퍼": "daebbang", "리틀리": "daebbang", "마플샵": "daebbang",
    "Devpost": "dawn", "Chroma Awards": "dawn", "미디어스탯 공모": "dawn", "Flick": "dawn", "크몽": "dawn"
  };
  var LEGACY = {
    night: "nighthawk", nighthawk: "nighthawk", dawn: "dawn", faith: "faith", daebbang: "daebbang",
    "대빵": "daebbang", "믿음": "faith", "새벽": "dawn", "나이트": "nighthawk", "나이트호크": "nighthawk", "새벽엔진": "dawn"
  };
  var RETIRED = { captain: 1, "캡틴": 1 };

  function fieldOf(v) {
    var s = String(v || "").trim().toLowerCase();
    if (RETIRED[s]) { return ""; }
    return LEGACY[s] || "";
  }
  function fieldOfPending(it) {
    var f = fieldOf(it.field);
    if (f) { return f; }
    // ① 카드가 올라갈 곳(채널)의 주인이 있으면 그 분야 — 채널 소유권이 먼저다
    var pf = PENDING_PLATFORM_FIELD[String(it.platform || "").trim()];
    if (pf) { return pf; }
    var cat = String(it.category || "");
    if (cat === "content") {
      var blob = [it.track, it.kind, it.title].join(" ");
      if (/블로그|SEO|가이드|웹툴|칼럼/.test(blob)) { return "faith"; }
      return "daebbang";
    }
    return CAT_FIELD[cat] || "";
  }

  /* ── 문구 (한국어 · 영어, 그 밖의 언어는 영어) ─────────────────── */
  var L = {
    ko: {
      title: "내 상품 · 발행 목록", sub: "이 앱이 만든 것만 · 최신순",
      todayProd: "오늘 생산", todayPub: "오늘 실발행", listed: "오늘 등록", waiting: "대기", total: "목록",
      fAll: "전체", fLive: "실제 발행", fWait: "대기", refresh: "새로고침", close: "닫기",
      open: "🔗 실제 페이지 열기", openShort: "🔗 열기",
      stPub: "실발행", stList: "등록", stWait: "대기", stSub: "접수", stFix: "🟡 보완 요청됨",
      stAuto: "🟢 자체 보완 완료", stQueue: "🔄 자동 재발행 대기", stEsc: "🟠 피클 확인 대기",
      fixLabel: "✏️ 수정·보완 사항", fixPh: "예: 제목이 너무 길어 모바일에서 잘립니다. 24자 이내로 줄이고, 첫 문장에 '2027 가계부'를 넣어 주세요.",
      send: "🚀 보완·조치 요청 보내기", sending: "보내는 중…", noUrl: "링크 없음(아직 발행 전)",
      empty: "아직 이 앱 몫으로 등록된 상품이 없습니다.\n무인 공장이 만든 카드는 다음 회차에 여기에 올라옵니다.",
      err: "목록을 불러오지 못했습니다. 잠시 뒤 [새로고침]을 눌러 주세요.",
      errNet: "서버에 닿지 않았습니다. 잠시 뒤 다시 시도해 주세요.",
      needMemo: "보완할 점을 한 줄 이상 적어 주세요.",
      sent: "접수되었습니다.", note: "숫자는 무인 공장이 남긴 공개 기록에서만 읽습니다. 값이 없으면 '—'로 두고 지어내지 않습니다.",
      chips: ["문구/제목 보완", "링크 깨짐", "이미지/영상 수정", "내용 보강", "삭제/비공개"],
      revised: "자체 보완안", serverNote: "1차 자체 보완", sum: "요약", time: "시각", channel: "채널"
    },
    en: {
      title: "My products · published", sub: "Only what this app made · newest first",
      todayProd: "Made today", todayPub: "Published today", listed: "Listed today", waiting: "Queued", total: "Items",
      fAll: "All", fLive: "Live", fWait: "Queued", refresh: "Refresh", close: "Close",
      open: "🔗 Open the real page", openShort: "🔗 Open",
      stPub: "Live", stList: "Listed", stWait: "Queued", stSub: "Submitted", stFix: "🟡 Fix requested",
      stAuto: "🟢 Auto-fixed", stQueue: "🔄 Re-publish queued", stEsc: "🟠 Needs Pickle",
      fixLabel: "✏️ What to fix", fixPh: "e.g. The title is cut off on mobile. Keep it under 24 characters and put '2027 budget' in the first sentence.",
      send: "🚀 Send fix request", sending: "Sending…", noUrl: "No link yet (not published)",
      empty: "No products for this app yet.\nCards the factory makes show up here next round.",
      err: "Could not load the list. Press Refresh in a moment.",
      errNet: "Server did not answer. Please try again shortly.",
      needMemo: "Write at least one line about what to fix.",
      sent: "Request received.", note: "Numbers come only from the factory's public records. Missing values stay '—'.",
      chips: ["Wording / title", "Broken link", "Image / video", "More content", "Delete / hide"],
      revised: "Auto-fix draft", serverNote: "Stage 1 auto-fix", sum: "Summary", time: "Time", channel: "Channel"
    }
  };
  function lang() {
    // 앱의 실제 표시 언어를 먼저 본다(html lang 은 en 으로 남아 있어도 화면은 한국어일 수 있다).
    var v = "";
    try {
      var sel = document.getElementById("langSelect");
      if (sel && sel.value) { v = String(sel.value); }
    } catch (e) {}
    if (!v) {
      var tab = document.querySelector(".app-tab b") || document.querySelector(".prod-title");
      if (tab && /[가-힣]/.test(tab.textContent || "")) { v = "ko"; }
    }
    if (!v) { v = String(document.documentElement.getAttribute("lang") || "ko"); }
    var l = v.slice(0, 2).toLowerCase();
    return L[l] ? l : "en";
  }
  var T = L[lang()];
  var T_REF = null;   // (미사용 · 호환용)

  /* ── 작은 도구 ───────────────────────────────────────────────── */
  function el(tagName, cls, text) {
    var n = document.createElement(tagName);
    if (cls) { n.className = cls; }
    if (text != null) { n.textContent = String(text); }
    return n;
  }
  function kst(iso) {
    if (!iso) { return "—"; }
    var d = new Date(iso);
    if (isNaN(d.getTime())) { var d2 = new Date(String(iso).slice(0, 19)); if (isNaN(d2.getTime())) { return String(iso).slice(0, 16); } d = d2; }
    var t = new Date(d.getTime() + (9 * 3600 + d.getTimezoneOffset() * 60) * 1000);
    var pad = function (n) { return (n < 10 ? "0" : "") + n; };
    var now = new Date(Date.now() + (9 * 3600 + new Date().getTimezoneOffset() * 60) * 1000);
    var md = pad(t.getMonth() + 1) + "-" + pad(t.getDate()) + " " + pad(t.getHours()) + ":" + pad(t.getMinutes());
    return (t.getFullYear() === now.getFullYear() && t.getMonth() === now.getMonth() && t.getDate() === now.getDate())
      ? "오늘 " + pad(t.getHours()) + ":" + pad(t.getMinutes()) : md;
  }
  function getJson(url) {
    return fetch(url, { cache: "no-store", credentials: "omit" }).then(function (r) {
      if (!r.ok) { throw new Error("HTTP " + r.status); }
      return r.json();
    });
  }
  function dev() {
    try {
      var k = "cpt.prod.dev", v = localStorage.getItem(k);
      if (!v) { v = "d" + Math.random().toString(36).slice(2) + Date.now().toString(36); localStorage.setItem(k, v); }
      return v;
    } catch (e) { return "anon"; }
  }
  function readLocal() {
    try { return JSON.parse(localStorage.getItem(LS_KEY) || "{}") || {}; } catch (e) { return {}; }
  }
  function writeLocal(o) {
    try { localStorage.setItem(LS_KEY, JSON.stringify(o)); } catch (e) { /* 저장 못 해도 화면은 돈다 */ }
  }

  /* ── 상태 ─────────────────────────────────────────────────── */
  var state = {
    items: [], filter: "all", loaded: 0, at: 0, busy: false, lang: "",
    req: {},           // item_key → {id, status, memo/quick, at, revised_title}
    queued: {},        // fix_request_id → true (재발행 큐에 들어감)
    counts: null, err: ""
  };

  /* ── 데이터 → 목록 ──────────────────────────────────────────── */
  function build(files) {
    var ac = files["app-count.json"] || {};
    var lp = files["live-published.json"] || {};
    var rl = files["results-ledger.json"] || {};
    var pp = files["pending-publish.json"] || {};
    var pb = files["production-bank.json"] || null;
    var rows = [], seen = {};

    function push(o) {
      var k = o.url ? "u:" + o.url : (o.key || ("t:" + o.title + "|" + o.at));
      if (seen[k]) { return; }
      seen[k] = 1;
      o.key = o.key || k;
      rows.push(o);
    }

    // ① 실제 발행 — 라이브 발행 대장(외부 채널만)
    var lit = (lp.items || []);
    for (var i = 0; i < lit.length; i++) {
      var it = lit[i] || {};
      var ch = String(it.channel || "");
      var f = ch ? (CH_OWNER[ch] || fieldOf(ch)) : "";
      if (!f || f !== FIELD || !it.url) { continue; }
      var ty = String(it.type || "");
      if (ty && ty !== "external" && ty !== "backlog") { continue; }
      push({ key: "lp:" + (it.slug || it.url), title: it.title || "", channel: CH_LABEL[ch] || ch,
        status: "published", at: it.at || it.verified_at || "", url: it.url,
        summary: it.excerpt || "", verified: it.verified || "" });
    }

    // ② 실제 등록·게시 — 실적 원장(플랫폼 이름 → 분야)
    var rlit = (rl.items_recent || []).concat(rl.items_today || []);
    for (var j = 0; j < rlit.length; j++) {
      var rr = rlit[j] || {};
      if (PLAT_FIELD[rr.platform] !== FIELD || !rr.url) { continue; }
      push({ key: "rl:" + rr.url, title: rr.title || "", channel: rr.platform || "",
        status: (rr.kind === "상품" ? "listed" : "published"), at: rr.at || rr.date || "",
        url: rr.url, summary: "", kind: rr.kind || "" });
    }
    var prods = (rl.products || []);
    for (var k = 0; k < prods.length; k++) {
      var pd = prods[k] || {};
      if (PLAT_FIELD[pd.platform] !== FIELD || !pd.url) { continue; }
      push({ key: "rl:" + pd.url, title: pd.title || "", channel: pd.platform || "",
        status: "listed", at: pd.date || "", url: pd.url, summary: "", kind: "상품" });
    }

    // ③ 대기 — 생산 창고(pending-publish) 중 이 분야 카드
    var qit = (pp.items || []);
    for (var q = 0; q < qit.length; q++) {
      var p = qit[q] || {};
      if (fieldOfPending(p) !== FIELD) { continue; }
      var st = String(p.status || "");
      if (st === "완료" || st === "종결" || st === "폐기") { continue; }
      push({ key: "pp:" + (p.id || p.title), id: p.id || "", title: p.title || "",
        channel: p.platform || "", status: (String(p.category || "") === "contest" ? "submitted" : "pending"),
        at: p.created_at || "", url: p.publish_url || "", summary: p.body || "",
        fix_request_id: p.fix_request_id || "", bundle: p.bundle || "" });
    }

    // ④ 생산 창고 파일(production-bank.json)이 생기면 함께 — 같은 규칙으로
    if (pb && Array.isArray(pb.items)) {
      for (var z = 0; z < pb.items.length; z++) {
        var b = pb.items[z] || {};
        if (fieldOfPending(b) !== FIELD) { continue; }
        push({ key: "pp:" + (b.id || b.title), id: b.id || "", title: b.title || "",
          channel: b.platform || b.channel || "", status: "pending", at: b.created_at || b.at || "",
          url: b.url || b.publish_url || "", summary: b.body || "" });
      }
    }

    // 재발행 큐에 이미 들어간 보완 요청 표시
    for (var m = 0; m < (pp.items || []).length; m++) {
      var card = pp.items[m] || {};
      if (card.fix_request_id) { state.queued[String(card.fix_request_id)] = 1; }
    }

    rows.sort(function (a, b) { return String(b.at).localeCompare(String(a.at)); });
    if (rows.length > 300) { rows = rows.slice(0, 300); }
    rows.forEach(function (r, n) { r.n = n + 1; });

    var by = (ac.by_app || {})[FIELD] || {};
    state.counts = {
      produced: by.produced, limit: by.limit, published: by.published,
      listed: by.listed, pending: by.pending, total: rows.length
    };
    state.at = Date.parse(ac.updated_at || "") || 0;
    state.items = rows;
    state.err = "";
  }

  function load(force) {
    if (state.busy) { return Promise.resolve(); }
    var now = Date.now();
    if (!force && state.loaded && now - state.loaded < 25000) { return Promise.resolve(); }
    state.busy = true;
    renderList(true);
    var names = ["app-count.json", "live-published.json", "results-ledger.json", "pending-publish.json", "production-bank.json"];
    var jobs = names.map(function (n) {
      return getJson(CFG.data + n + "?t=" + Date.now()).then(function (d) { return [n, d]; })
        .catch(function () { return [n, null]; });
    });
    return Promise.all(jobs).then(function (pairs) {
      var files = {}, okCount = 0;
      pairs.forEach(function (p) { files[p[0]] = p[1]; if (p[1]) { okCount++; } });
      if (!files["app-count.json"] && !files["pending-publish.json"] && !files["results-ledger.json"]) {
        state.err = T.err; state.busy = false; renderList(); return;
      }
      build(files);
      state.loaded = Date.now();
      state.busy = false;
      return loadFixStatus().then(function () { renderAll(); });
    }).catch(function () {
      state.err = T.err; state.busy = false; renderList();
    });
  }

  function loadFixStatus() {
    return getJson(CFG.api + "/api/products/fix-status?app=" + encodeURIComponent(FIELD) + "&t=" + Date.now())
      .then(function (d) {
        var items = (d && d.items) || [];
        items.forEach(function (x) {
          if (!x || !x.item_key) { return; }
          var prev = state.req[x.item_key] || {};
          state.req[x.item_key] = {
            id: x.id || prev.id || "", status: x.status || "open", at: x.at || prev.at || "",
            memo: prev.memo || "", quick: x.quick || prev.quick || [],
            revised_title: x.revised_title || prev.revised_title || "",
            revised_body: x.revised_body || prev.revised_body || "",
            message: x.message || prev.message || ""
          };
        });
      })
      .catch(function () { /* 서버가 잠들었어도 목록은 보여 준다 */ });
  }

  /* ── 요약 배지 ─────────────────────────────────────────────── */
  function kpi(label, value, sub, cls) {
    var c = el("div", "prod-kpi" + (cls ? " " + cls : ""));
    c.appendChild(el("em", null, label));
    c.appendChild(el("b", null, value));
    if (sub) { c.appendChild(el("small", null, sub)); }
    return c;
  }
  function renderKpis(box) {
    box.textContent = "";
    var c = state.counts;
    if (!c) { return; }
    box.appendChild(kpi(T.todayProd, (c.produced == null ? "—" : c.produced) + "/" + (c.limit == null ? "—" : c.limit), "오늘 목표", "gold"));
    box.appendChild(kpi(T.todayPub, c.published == null ? "—" : c.published, T.stPub));
    box.appendChild(kpi(T.listed, c.listed == null ? "—" : c.listed, T.stList, "mint"));
    box.appendChild(kpi(T.waiting, c.pending == null ? "—" : c.pending, T.stWait));
    box.appendChild(kpi(T.total, c.total == null ? "—" : c.total, "최신순"));
  }

  /* ── 목록 ─────────────────────────────────────────────────── */
  function statusTag(item) {
    var r = state.req[item.key];
    if (r) {
      if (r.status === "escalate") { return el("span", "prod-tag fix", T.stEsc); }
      if (r.status === "open") { return el("span", "prod-tag fix", T.stFix); }
      if (state.queued[r.id]) { return el("span", "prod-tag list", T.stQueue); }
      if (r.status === "auto_fixed") { return el("span", "prod-tag ok", T.stAuto); }
      if (r.status === "done") { return el("span", "prod-tag ok", T.stAuto); }
      return el("span", "prod-tag fix", T.stFix);
    }
    if (item.status === "listed") { return el("span", "prod-tag list", T.stList); }
    if (item.status === "published") { return el("span", "prod-tag ok", T.stPub); }
    if (item.status === "submitted") { return el("span", "prod-tag list", T.stSub); }
    return el("span", "prod-tag wait", T.stWait);
  }
  function matches(item) {
    if (state.filter === "live") { return item.status === "published" || item.status === "listed"; }
    if (state.filter === "wait") { return item.status === "pending" || item.status === "submitted"; }
    return true;
  }
  function renderList(skeleton) {
    var box = $("prodList");
    if (!box) { return; }
    box.textContent = "";
    var errBox = $("prodErr");
    if (errBox) { errBox.hidden = !state.err; if (state.err) { errBox.textContent = state.err; } }
    if (skeleton && !state.items.length) {
      box.appendChild(el("div", "prod-empty", "…"));
      return;
    }
    var rows = state.items.filter(matches);
    if (!rows.length) {
      box.appendChild(el("div", "prod-empty", state.err ? state.err : T.empty));
      return;
    }
    var frag = document.createDocumentFragment();
    rows.forEach(function (it) {
      var card = el("button", "prod-card" + (it.status === "pending" || it.status === "submitted" ? " pending" : ""));
      card.type = "button";
      card.setAttribute("data-key", it.key);
      card.appendChild(el("span", "prod-num", String(it.n)));
      var body = el("span", "prod-body");
      body.appendChild(el("span", "prod-title", it.title || "(제목 없음)"));
      var meta = el("span", "prod-meta");
      meta.appendChild(statusTag(it));
      if (it.channel) { meta.appendChild(el("span", "prod-tag", it.channel)); }
      meta.appendChild(el("span", null, kst(it.at)));
      body.appendChild(meta);
      if (it.url) {
        var u = el("span", "prod-url");
        u.appendChild(el("span", "prod-link", it.url));
        body.appendChild(u);
      }
      var r = state.req[it.key];
      if (r && (r.memo || (r.quick && r.quick.length))) {
        var memo = r.memo || (r.quick || []).join(" · ");
        body.appendChild(el("span", "prod-memo", "✏️ " + String(memo).slice(0, 140)));
      }
      card.appendChild(body);
      card.addEventListener("click", function () { openDetail(it); });
      frag.appendChild(card);
    });
    box.appendChild(frag);
  }

  function renderFilters() {
    var box = $("prodFilters");
    if (!box) { return; }
    box.textContent = "";
    var defs = [["all", T.fAll], ["live", T.fLive], ["wait", T.fWait]];
    defs.forEach(function (d) {
      var b = el("button", "prod-chip" + (state.filter === d[0] ? " on" : ""), d[1]);
      b.type = "button";
      b.addEventListener("click", function () { state.filter = d[0]; renderFilters(); renderList(); });
      box.appendChild(b);
    });
    var live = state.items.filter(function (i) { return i.status === "published" || i.status === "listed"; }).length;
    var wait = state.items.length - live;
    box.appendChild(el("span", "grow"));
    box.appendChild(el("span", "prod-stamp", T.fLive + " " + live + " · " + T.fWait + " " + wait + " · " + T.total + " " + state.items.length));
  }
  function renderAll() {
    renderKpis($("prodKpis"));
    renderFilters();
    renderList();
    var pill = $("prodPillN");
    if (pill) { pill.textContent = state.items.length ? String(state.items.length) : "—"; }
  }

  /* ── 상세 + 보완 요청 ───────────────────────────────────────── */
  var detail = { item: null, quick: {} };

  function openDetail(item) {
    detail.item = item;
    detail.quick = {};
    var wrap = $("prodDetail");
    if (!wrap) { return; }
    var head = $("prodDetailTitle");
    if (head) { head.textContent = item.title || "(제목 없음)"; }

    var meta = $("prodDetailMeta");
    if (meta) {
      meta.textContent = "";
      meta.appendChild(statusTag(item));
      if (item.channel) { meta.appendChild(el("span", "prod-tag", item.channel)); }
      meta.appendChild(el("span", null, T.time + " " + kst(item.at)));
      if (item.url) { meta.appendChild(el("span", null, "· " + item.url)); }
    }
    var sum = $("prodDetailSummary");
    if (sum) {
      var text = String(item.summary || "").replace(/\s+\n/g, "\n").trim();
      sum.textContent = text ? text.slice(0, 2400) : (item.url ? item.url : T.noUrl);
      sum.hidden = false;
    }
    var link = $("prodDetailLink");
    if (link) {
      if (item.url) { link.href = item.url; link.hidden = false; link.textContent = T.open; }
      else { link.hidden = true; link.removeAttribute("href"); }
    }
    // 빠른 칩
    var qbox = $("prodQuick");
    if (qbox) {
      qbox.textContent = "";
      T.chips.forEach(function (c, idx) {
        var b = el("button", "prod-qs", c);
        b.type = "button";
        b.addEventListener("click", function () {
          detail.quick[c] = !detail.quick[c];
          b.classList.toggle("on", !!detail.quick[c]);
        });
        qbox.appendChild(b);
      });
    }
    var ta = $("prodMemo");
    if (ta) {
      var r = state.req[item.key];
      ta.value = r && r.memo ? r.memo : "";
      ta.placeholder = T.fixPh;
    }
    var msg = $("prodSendMsg");
    if (msg) { msg.textContent = ""; msg.className = "msg"; }
    var rev = $("prodRevision");
    if (rev) {
      var r2 = state.req[item.key];
      if (r2 && (r2.revised_title || r2.revised_body)) {
        rev.hidden = false;
        rev.textContent = T.revised + ": " + (r2.revised_title || "") + "\n" + (r2.revised_body || "");
      } else { rev.hidden = true; rev.textContent = ""; }
    }
    wrap.hidden = false;
    try { document.body.style.overflow = "hidden"; } catch (e) {}
  }
  function closeDetail() {
    var wrap = $("prodDetail");
    if (wrap) { wrap.hidden = true; }
    try { document.body.style.overflow = ""; } catch (e) {}
    detail.item = null;
  }

  function sendFix() {
    var item = detail.item;
    if (!item) { return; }
    var ta = $("prodMemo");
    var memo = ta ? String(ta.value || "").trim() : "";
    var quick = Object.keys(detail.quick).filter(function (k) { return detail.quick[k]; });
    var msg = $("prodSendMsg");
    if (!memo && !quick.length) {
      if (msg) { msg.textContent = T.needMemo; msg.className = "msg bad"; }
      if (ta) { try { ta.focus(); } catch (e) {} }
      return;
    }
    var btn = $("prodSendBtn");
    if (btn) { btn.disabled = true; }
    if (msg) { msg.textContent = T.sending; msg.className = "msg"; }

    var body = {
      app: FIELD, field: FIELD,
      item_key: item.key, item_title: item.title || "", item_status: item.status || "",
      channel: item.channel || "", url: item.url || "",
      memo: memo, quick: quick, at: item.at || "",
      summary: String(item.summary || "").slice(0, 1500),
      dev: dev(), ua: String(navigator.userAgent || "").slice(0, 200)
    };
    fetch(CFG.api + "/api/products/fix-request", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      body: JSON.stringify(body)
    }).then(function (r) { return r.json().catch(function () { return { ok: false, error: "HTTP " + r.status }; }); })
      .then(function (d) {
        if (!d || !d.ok) {
          if (msg) { msg.textContent = (d && d.error) ? d.error : T.errNet; msg.className = "msg bad"; }
          if (btn) { btn.disabled = false; }
          return;
        }
        state.req[item.key] = {
          id: d.id || "", status: d.status || "open", at: d.at || "",
          memo: memo, quick: quick, revised_title: d.revised_title || "",
          revised_body: d.revised_body || "", message: d.message || ""
        };
        var loc = readLocal();
        loc[item.key] = { id: d.id || "", status: d.status || "open", at: d.at || "", memo: memo, quick: quick };
        writeLocal(loc);
        if (msg) { msg.textContent = T.sent + " " + (d.message || ""); msg.className = "msg ok"; }
        if (btn) { btn.disabled = false; }
        var rev = $("prodRevision");
        if (rev && (d.revised_title || d.revised_body)) {
          rev.hidden = false;
          rev.textContent = T.revised + ": " + (d.revised_title || "") + "\n" + (d.revised_body || "");
        }
        renderFilters(); renderList();
      })
      .catch(function () {
        if (msg) { msg.textContent = T.errNet; msg.className = "msg bad"; }
        if (btn) { btn.disabled = false; }
      });
  }

  /* ── 화면 만들기 ───────────────────────────────────────────── */
  function buildSpace() {
    var space = el("div");
    space.id = "prodSpace";
    space.hidden = true;
    space.setAttribute("role", "dialog");
    space.setAttribute("aria-modal", "true");
    space.setAttribute("aria-labelledby", "prodTitle");

    var shell = el("div", "prod-shell");
    var head = el("header", "prod-head");
    var hl = el("div", "ph-l");
    hl.appendChild(el("span", "ph-emoji", CFG.emoji));
    var hbox = el("div");
    var h1 = el("h1", null, T.title);
    h1.id = "prodTitle";
    hbox.appendChild(h1);
    hbox.appendChild(el("span", "ph-sub", CFG.app + " · " + T.sub));
    hl.appendChild(hbox);
    head.appendChild(hl);
    var hr = el("div", "ph-r");
    var rb = el("button", "prod-btn icon", "🔄");
    rb.type = "button"; rb.title = T.refresh; rb.setAttribute("aria-label", T.refresh);
    rb.addEventListener("click", function () { load(true); });
    hr.appendChild(rb);
    var cb = el("button", "prod-btn icon", "✕");
    cb.type = "button"; cb.title = T.close; cb.setAttribute("aria-label", T.close);
    cb.addEventListener("click", closeSpace);
    hr.appendChild(cb);
    head.appendChild(hr);
    shell.appendChild(head);

    var err = el("div", "prod-err");
    err.id = "prodErr"; err.hidden = true;
    shell.appendChild(err);

    var kp = el("div", "prod-kpis"); kp.id = "prodKpis";
    shell.appendChild(kp);
    var fl = el("div", "prod-filters"); fl.id = "prodFilters";
    shell.appendChild(fl);
    var ls = el("div", "prod-list"); ls.id = "prodList";
    shell.appendChild(ls);
    shell.appendChild(el("p", "prod-note", T.note));
    space.appendChild(shell);

    space.addEventListener("click", function (e) { if (e.target === space) { closeSpace(); } });
    return space;
  }

  function buildDetail() {
    var wrap = el("div");
    wrap.id = "prodDetail";
    wrap.hidden = true;
    wrap.setAttribute("role", "dialog");
    wrap.setAttribute("aria-modal", "true");
    wrap.setAttribute("aria-labelledby", "prodDetailTitle");

    var modal = el("div", "prod-modal");
    var head = el("div", "prod-m-head");
    var h2 = el("h2", null, "");
    h2.id = "prodDetailTitle";
    head.appendChild(h2);
    head.appendChild(el("span", "grow"));
    var cb = el("button", "prod-btn icon", "✕");
    cb.type = "button"; cb.title = T.close; cb.setAttribute("aria-label", T.close);
    cb.addEventListener("click", closeDetail);
    head.appendChild(cb);
    modal.appendChild(head);

    var body = el("div", "prod-m-body");
    var meta = el("div", "prod-m-meta"); meta.id = "prodDetailMeta";
    body.appendChild(meta);
    var sum = el("p", "prod-m-summary"); sum.id = "prodDetailSummary";
    body.appendChild(sum);

    var act = el("div", "prod-m-act");
    var link = el("a", "prod-btn gold", T.open);
    link.id = "prodDetailLink";
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    act.appendChild(link);
    body.appendChild(act);

    body.appendChild(el("label", "prod-m-label", T.fixLabel));
    var qbox = el("div", "prod-quick"); qbox.id = "prodQuick";
    body.appendChild(qbox);
    var ta = el("textarea", "prod-memo-in");
    ta.id = "prodMemo"; ta.maxLength = 1200; ta.rows = 4;
    ta.setAttribute("aria-label", T.fixLabel);
    body.appendChild(ta);
    var rev = el("p", "prod-m-summary"); rev.id = "prodRevision"; rev.hidden = true;
    body.appendChild(rev);

    var row = el("div", "prod-send-row");
    var send = el("button", "prod-btn primary", T.send);
    send.type = "button"; send.id = "prodSendBtn";
    send.addEventListener("click", sendFix);
    row.appendChild(send);
    var msg = el("span", "msg", ""); msg.id = "prodSendMsg";
    row.appendChild(msg);
    body.appendChild(row);

    modal.appendChild(body);
    wrap.appendChild(modal);
    wrap.addEventListener("click", function (e) { if (e.target === wrap) { closeDetail(); } });
    return wrap;
  }

  function openSpace() {
    // 첫 로드 때 문서 언어는 en 이고, 앱이 사용자 언어(ko 등)를 정한 뒤 열린다.
    //   → 언어가 달라졌으면 이 공간을 그 언어 문구로 다시 만든다(영어 배지가 섞여 보이지 않게).
    if (state.lang !== lang()) {
      state.lang = lang();
      T = L[state.lang] || L.en;
      var oldSpace = $("prodSpace"), oldDetail = $("prodDetail");
      if (oldSpace && oldSpace.parentNode) { oldSpace.parentNode.removeChild(oldSpace); }
      if (oldDetail && oldDetail.parentNode) { oldDetail.parentNode.removeChild(oldDetail); }
    }
    if (!$("prodSpace")) { (document.body || document.documentElement).appendChild(buildSpace()); }
    if (!$("prodDetail")) { (document.body || document.documentElement).appendChild(buildDetail()); }
    var sp = $("prodSpace");
    if (!sp) { return; }
    sp.hidden = false;
    try { document.body.style.overflow = "hidden"; } catch (e) {}
    var shell = sp.querySelector(".prod-shell");
    if (shell) { shell.scrollTop = 0; }
    load(false);
  }
  function closeSpace() {
    closeDetail();
    var sp = $("prodSpace");
    if (sp) { sp.hidden = true; }
    try { document.body.style.overflow = ""; } catch (e) {}
  }

  /* ── 앱 안의 입구 (탭 수는 그대로 — 창 구조를 건드리지 않는다) ────── */
  function installEntry() {
    var tools = document.querySelector(".topbar .tools") || document.querySelector(".tools");
    if (tools && !$("prodPill")) {
      var pill = el("button", "prod-entry");
      pill.id = "prodPill";
      pill.type = "button";
      pill.title = T.title;
      pill.setAttribute("aria-label", T.title);
      pill.appendChild(el("span", null, CFG.emoji));
      var n = el("span", "n", "—"); n.id = "prodPillN";
      pill.appendChild(n);
      pill.addEventListener("click", openSpace);
      tools.insertBefore(pill, tools.firstChild);
    }
    var menu = $("moreMenu");
    if (menu && !menu.querySelector("[data-open-products]")) {
      var mb = el("button", null);
      mb.type = "button";
      mb.setAttribute("data-open-products", "1");
      mb.appendChild(el("span", null, CFG.emoji));
      mb.appendChild(el("span", null, " " + T.title));
      mb.addEventListener("click", function (e) {
        e.preventDefault();
        try { menu.hidden = true; } catch (er) {}
        var btn = $("moreBtn"); if (btn) { btn.setAttribute("aria-expanded", "false"); }
        openSpace();
      });
      menu.insertBefore(mb, menu.firstChild);
    }
    var acts = document.querySelector(".board-head .acts");
    if (acts && !$("prodBoardBtn")) {
      var bb = el("button", "cmd-btn");
      bb.id = "prodBoardBtn";
      bb.type = "button";
      bb.appendChild(el("span", null, CFG.emoji + " "));
      bb.appendChild(el("span", null, T.title));
      bb.addEventListener("click", openSpace);
      acts.insertBefore(bb, acts.firstChild);
    }
  }

  function installStyle() {
    if ($("prodSpaceStyle")) { return; }
    var href = (tag && tag.getAttribute("data-css")) || "";
    if (!href) { return; }
    var l = document.createElement("link");
    l.id = "prodSpaceStyle";
    l.rel = "stylesheet";
    l.href = href;
    document.head.appendChild(l);
  }

  function init() {
    state.lang = lang();
    installStyle();
    var root = document.body || document.documentElement;
    if (!$("prodSpace")) { root.appendChild(buildSpace()); }
    if (!$("prodDetail")) { root.appendChild(buildDetail()); }
    installEntry();
    var ls = $("langSelect");
    if (ls && !ls.getAttribute("data-prod-bound")) {
      ls.setAttribute("data-prod-bound", "1");
      ls.addEventListener("change", function () {
        if (lang() === state.lang) { return; }
        var wasOpen = $("prodSpace") && !$("prodSpace").hidden;
        state.loaded = 0;                       // 다음에 열 때 새 문구로 만든다
        if (wasOpen) { closeSpace(); openSpace(); }
      });
    }
    // 저장해 둔 보완 요청(이 기기) — 서버가 잠들어도 배지가 바로 보이게
    state.req = readLocal();
  }

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") { return; }
    var d = $("prodDetail"), s = $("prodSpace");
    if (d && !d.hidden) { closeDetail(); }
    else if (s && !s.hidden) { closeSpace(); }
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else { init(); }

  global.CPT_PRODUCTS = { open: openSpace, close: closeSpace, load: load, config: CFG, state: state };
})(window);
