/* 🧭 3공간 허브 — 4곳(캡틴·나이트·새벽·믿음)에서 똑같이 쓰는 화면
 *   2026-12-14 대표 지시: "4녀석다 보기쉽게 좀 동일화해 — 지시공간 / 가동공간(실시간) / 결과공간(전체/오늘),
 *   좀 자세히 만든것도 눌러서 볼수있게"
 *
 * 구조(어디서든 같다)
 *   💬 지시 — 큰 입력창 + 보낸 지시/응답 기록 (일반 채팅창 크기)
 *   ⚡ 가동 — 지금 실시간으로 무엇이 돌고 있는지(회차·트랙·분야·최근 산출물) 30초 자동 갱신
 *   📊 결과 — 「전체(기존 누적)」 / 「오늘(2026-12-14~)」 탭 + 4대 주체별 실적 + 결과물 목록,
 *              항목을 누르면 상세(본문 미리보기·링크·출처)가 열린다.
 *
 * 쓰는 곳
 *   nighthawk-command(새벽·믿음): HUB.open({app:'dawn'})            — 상단 버튼
 *   captain-ai(캡틴·나이트):       HUB.embed(host, {app:'night'})    — 잠금 해제된 나이트 공간 안에 그대로
 *
 * 원칙: 값은 공개 JSON(data/*.json)만 읽는다. 없는 숫자는 '—'. 개인정보·실명 0건.
 */
(function () {
  "use strict";
  if (window.HUB) return;

  var ABS = "https://wewinjps.github.io/nighthawk-command/data/";
  var CTX = { app: "dawn", base: "", mode: "overlay", tab: "dash", range: "all", items: [], perf: null, div: null, rs: null, chain: null, guard: null, repair: null, timer: null, tick: null, lastAt: 0, sel: null };

  var WHO = { dawn: ["🦅", "새벽"], faith: ["🤖", "믿음"], night: ["🛰", "나이트"], captain: ["🦸", "캡틴"], pickle: ["🥒", "피클"] };
  function whoName(k) { return (WHO[k] || ["", k || "—"])[0] + " " + (WHO[k] || ["", k || "—"])[1]; }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function el(t, c, h) { var n = document.createElement(t); if (c) n.className = c; if (h != null) n.innerHTML = h; return n; }
  function num(v) { return (v == null || v === "" || isNaN(Number(v))) ? "—" : Number(v).toLocaleString("ko-KR"); }
  function hhmm(iso) {
    if (!iso) return "—";
    try { return new Date(iso).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }); }
    catch (e) { return String(iso).slice(5, 16); }
  }
  function getJSON(name) {
    var b = CTX.base || ABS;
    return fetch(b + name + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .catch(function () { return null; });
  }

  var CSS = ''
    + '.hub{position:fixed;inset:0;z-index:98;display:none;flex-direction:column;background:#0B1220;color:#E8EEF6}'
    + 'html.hub-on .nil-bar{display:none!important}'
    + '.hub.on{display:flex}'
    + '.hub.embed{position:relative;inset:auto;z-index:auto;display:flex;height:100%;min-height:0;background:transparent;border-radius:0}'
    + '.hub-bar{flex:0 0 auto;display:flex;align-items:center;gap:10px;padding:calc(10px + env(safe-area-inset-top)) 16px 10px;background:#0E1B2E;border-bottom:1px solid rgba(255,255,255,.1)}'
    + '.hub.embed .hub-bar{padding:4px 2px 10px;background:transparent;border-bottom:1px solid rgba(255,255,255,.08)}'
    + '.hub-bar b{font-size:15.5px}.hub-bar .sub{font-size:11.5px;color:#93A4BD}'
    + '.hub-bar .right{margin-left:auto;display:flex;align-items:center;gap:8px}'
    + '.hub-pill{font-size:11px;padding:4px 10px;border-radius:999px;background:rgba(56,189,120,.16);color:#7FE0A8;border:1px solid rgba(56,189,120,.4)}'
    + '.hub-x{height:32px;padding:0 11px;border-radius:9px;border:1px solid rgba(255,255,255,.16);background:#16263D;color:#D8E2EE;font-size:12.5px;cursor:pointer}'
    + '.hub-tabs{flex:0 0 auto;display:flex;gap:6px;padding:10px 16px 0;background:#0E1B2E;overflow-x:auto}'
    + '.hub.embed .hub-tabs{padding:2px 0 0;background:transparent}'
    + '.hub-tab{flex:1 1 0;min-width:104px;max-width:220px;height:42px;border-radius:12px 12px 0 0;border:1px solid rgba(255,255,255,.12);border-bottom:none;background:#152238;color:#B9C6D8;font-size:13.5px;font-weight:700;cursor:pointer;white-space:nowrap}'
    + '.hub-tab.on{background:#111B2C;color:#fff;border-color:rgba(124,232,176,.45)}'
    + '.hub-body{flex:1;min-height:0;overflow:auto;padding:16px 18px 22px;background:#0B1220}'
    + '.hub.embed .hub-body{padding:12px 2px 8px;background:transparent}'
    + '.hub-wrap{width:100%;max-width:1240px;margin:0 auto;display:flex;flex-direction:column;gap:14px}'
    + '.hub-grid2{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,.9fr);gap:14px;align-items:start}'
    + '.hub-card{background:#111B2C;border:1px solid rgba(255,255,255,.09);border-radius:16px;padding:15px 17px;min-width:0}'
    + '.hub-card h3{margin:0 0 10px;font-size:14px;display:flex;align-items:center;gap:8px}'
    + '.hub-card h3 small{font-weight:500;font-size:11.5px;color:#93A4BD}'
    + '.hub-input{width:100%;box-sizing:border-box;min-height:170px;resize:vertical;border-radius:14px;border:1px solid rgba(255,255,255,.16);background:#0B1220;color:#E8EEF6;padding:14px 15px;font-size:15px;line-height:1.7;font-family:inherit}'
    + '.hub-input:focus{outline:none;border-color:rgba(124,232,176,.55)}'
    + '.hub-actions{display:flex;align-items:center;gap:10px;margin-top:12px;flex-wrap:wrap}'
    + '.hub-send{height:46px;padding:0 20px;border-radius:12px;border:1px solid #7CE8B0;background:#7CE8B0;color:#08231A;font-weight:800;font-size:14px;cursor:pointer}'
    + '.hub-ghost{height:46px;padding:0 16px;border-radius:12px;border:1px solid rgba(255,255,255,.16);background:#16263D;color:#D8E2EE;font-size:13px;cursor:pointer}'
    + '.hub-hint{font-size:11.5px;color:#7E8DA4;line-height:1.5}'
    + '.hub-chips{display:flex;flex-wrap:wrap;gap:7px;margin-bottom:12px}'
    + '.hub-chip{font-size:12.5px;padding:7px 11px;border-radius:999px;border:1px solid rgba(255,255,255,.16);background:#16263D;color:#D8E2EE;cursor:pointer}'
    + '.hub-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:10px}'
    + '.hub-kpi{background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.07);border-radius:12px;padding:11px 12px}'
    + '.hub-kpi em{display:block;font-style:normal;font-size:11px;color:#93A4BD}'
    + '.hub-kpi strong{display:block;font-size:21px;margin-top:2px}'
    + '.hub-kpi span{font-size:10.5px;color:#7E8DA4}'
    + '.hub-pipe{display:flex;align-items:stretch;gap:6px;flex-wrap:wrap}'
    + '.hub-step{flex:1 1 150px;min-width:130px;border:1px solid rgba(255,255,255,.12);border-radius:12px;padding:10px 12px;background:rgba(255,255,255,.03)}'
    + '.hub-step em{display:block;font-style:normal;font-size:11px;color:#93A4BD}'
    + '.hub-step b{font-size:12.5px;line-height:1.45}'
    + '.hub-step.on{border-color:rgba(124,232,176,.5);background:rgba(124,232,176,.08)}'
    + '.hub-step.warn{border-color:rgba(231,198,106,.5);background:rgba(231,198,106,.08)}'
    + '.hub-arrow{align-self:center;color:#4b5a70;font-size:14px}'
    + '.hub-watch{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}'
    + '.hub-w{border:1px solid rgba(255,255,255,.1);border-radius:12px;padding:11px 12px;display:flex;flex-direction:column;gap:5px;background:rgba(255,255,255,.03)}'
    + '.hub-w b{font-size:13px}.hub-w small{font-size:11px;color:#7E8DA4}'
    + '.hub-row{display:flex;align-items:center;gap:8px;font-size:12.5px;padding:8px 0;border-bottom:1px dashed rgba(255,255,255,.08)}'
    + '.hub-row:last-child{border-bottom:none}'
    + '.hub-row .t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}'
    + '.hub-tag{font-size:11px;padding:2px 7px;border-radius:999px;background:rgba(124,232,176,.14);color:#7FE0A8;white-space:nowrap}'
    + '.hub-tag.warn{background:rgba(231,198,106,.16);color:#E7C66A}'
    + '.hub-bar2{height:4px;border-radius:99px;background:rgba(255,255,255,.1);overflow:hidden;min-width:46px}'
    + '.hub-bar2 i{display:block;height:100%;background:#7CE8B0}'
    + '.hub-seg{display:inline-flex;border:1px solid rgba(255,255,255,.16);border-radius:11px;overflow:hidden;margin-bottom:12px}'
    + '.hub-seg button{height:36px;padding:0 16px;border:none;background:#16263D;color:#B9C6D8;font-size:13px;font-weight:700;cursor:pointer}'
    + '.hub-seg button.on{background:#7CE8B0;color:#08231A}'
    + '.hub-tbl{width:100%;border-collapse:collapse;font-size:13px}'
    + '.hub-tbl th,.hub-tbl td{padding:9px 8px;border-bottom:1px solid rgba(255,255,255,.08);text-align:right}'
    + '.hub-tbl th:first-child,.hub-tbl td:first-child{text-align:left}'
    + '.hub-tbl th{font-size:11.5px;color:#93A4BD}'
    + '.hub-list{display:flex;flex-direction:column;gap:8px}'
    + '.hub-item{display:flex;align-items:center;gap:10px;background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.07);border-radius:12px;padding:10px 12px;cursor:pointer;text-align:left;width:100%;color:inherit}'
    + '.hub-item:hover{border-color:rgba(124,232,176,.45)}'
    + '.hub-item .kind{font-size:10.5px;padding:3px 7px;border-radius:8px;background:#16263D;color:#B9C6D8;white-space:nowrap}'
    + '.hub-item .tt{flex:1;min-width:0;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}'
    + '.hub-item .meta{font-size:11px;color:#7E8DA4;white-space:nowrap}'
    + '.hub-detail{position:fixed;inset:0;z-index:101;background:rgba(5,10,18,.72);display:none}'
    + '.hub-detail.on{display:flex;justify-content:flex-end}'
    + '.hub-detail .sheet{width:min(720px,100vw);height:100%;background:#0F1A2B;border-left:1px solid rgba(255,255,255,.1);display:flex;flex-direction:column}'
    + '.hub-detail header{display:flex;align-items:center;gap:10px;padding:calc(12px + env(safe-area-inset-top)) 16px 12px;border-bottom:1px solid rgba(255,255,255,.1)}'
    + '.hub-detail header .x{margin-left:auto;height:32px;padding:0 11px;border-radius:9px;border:1px solid rgba(255,255,255,.16);background:#16263D;color:#D8E2EE;font-size:12.5px;cursor:pointer}'
    + '.hub-detail .body{flex:1;min-height:0;overflow:auto;padding:16px 18px 28px}'
    + '.hub-detail h2{margin:0 0 6px;font-size:18px;line-height:1.4}'
    + '.hub-detail .dmeta{font-size:12px;color:#93A4BD;margin-bottom:14px}'
    + '.hub-detail .prev{background:#0B1220;border:1px solid rgba(255,255,255,.1);border-radius:12px;padding:14px;font-size:13px;line-height:1.8;white-space:pre-wrap;word-break:keep-all;overflow-wrap:break-word;max-height:46vh;overflow:auto}'
    + '.hub-detail .link{display:inline-block;margin-top:12px;color:#7CE8B0;font-size:13px;text-decoration:none;word-break:break-all}'
    + '@media (max-width:900px){'
    + '.hub-grid2{grid-template-columns:1fr}.hub-body{padding:12px 12px 16px}.hub.embed .hub-body{padding:10px 0 6px}'
    + '.hub-input{min-height:130px;font-size:16px}.hub-chips{flex-wrap:nowrap;overflow-x:auto}.hub-chip{white-space:nowrap;flex:0 0 auto}'
    + '.hub-bar b{font-size:15px}.hub-bar .sub{display:none}.hub-tab{font-size:12px;height:40px;min-width:88px;padding:0 6px}'
    + '.hub-item .meta{display:none}.hub-detail .sheet{width:100vw}'
    + '}';

  /* 🛰 2026-12-14 대표 지시 — 첫 화면(관제) · 이중 감시모드 · ⚡ 수동 요청(예외)
     기본은 100% 자동(무인 회차·자가복구·상한 확인). 손대고 싶을 때만 수동 요청을 쓴다. */
  var CSS2 = ''
    + '.hub.embed.inline{height:auto;min-height:0}'
    + '.hub.embed.inline .hub-body{overflow:visible;padding-bottom:4px}'
    + '.bd-top{display:flex;flex-direction:column;gap:9px}'
    + '.bd-live{display:flex;align-items:center;gap:9px;flex-wrap:wrap}'
    + '.bd-live b{font-size:14.5px}'
    + '.bd-dot{width:9px;height:9px;border-radius:50%;background:#7CE8B0;box-shadow:0 0 0 4px rgba(124,232,176,.14);animation:bdb 1.6s infinite}'
    + '@keyframes bdb{0%,100%{opacity:1}50%{opacity:.3}}'
    + '.bd-flag{font-size:11px;padding:3px 9px;border-radius:999px;background:rgba(56,189,120,.16);color:#7FE0A8;border:1px solid rgba(56,189,120,.4)}'
    + '.bd-flag.man{background:rgba(231,198,106,.16);color:#E7C66A;border-color:rgba(231,198,106,.42)}'
    + '.bd-note{font-size:11.5px;color:#93A4BD}'
    + '.bd-clock{margin-left:auto;font-size:11.5px;color:#93A4BD;font-variant-numeric:tabular-nums}'
    + '.bd-bar{height:6px;border-radius:99px;background:rgba(255,255,255,.09);overflow:hidden}'
    + '.bd-bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#7CE8B0,#4FB6F8);transition:width .5s}'
    + '.bd-spaces{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}'
    + '.bd-space{border:1px solid rgba(255,255,255,.12);background:#111B2C;border-radius:14px;padding:11px 12px;color:inherit;text-align:left;cursor:pointer;display:flex;flex-direction:column;gap:2px;min-width:0}'
    + '.bd-space:hover{border-color:rgba(124,232,176,.5)}'
    + '.bd-space.on{border-color:rgba(124,232,176,.6);background:#152238}'
    + '.bd-space b{font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'
    + '.bd-space em{font-style:normal;font-size:11px;color:#93A4BD;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'
    + '.bd-space .n{font-size:17px;font-weight:800;line-height:1.2}'
    + '.bd-lanes{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:9px}'
    + '.bd-lane{border:1px solid rgba(255,255,255,.1);border-radius:12px;padding:10px 12px;background:rgba(255,255,255,.03);display:flex;flex-direction:column;gap:3px}'
    + '.bd-lane b{font-size:12.5px}.bd-lane small{font-size:11px;color:#7E8DA4}'
    + '.mn-auto{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px}'
    + '.mn-auto b{font-size:13px}'
    + '.mn-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin-bottom:9px}'
    + '.mn-f{display:flex;flex-direction:column;gap:4px;font-size:11.5px;color:#93A4BD}'
    + '.mn-sel{height:38px;border-radius:10px;border:1px solid rgba(255,255,255,.16);background:#0B1220;color:#E8EEF6;font-size:13px;padding:0 9px;font-family:inherit}'
    + '.mn-ta{min-height:78px;font-size:14.5px}'
    + '.mn-queue .hub-row .t{white-space:normal;overflow:visible;text-overflow:clip;line-height:1.5}'
    + '.hub-tab .ts{display:none}'
    + '@media (max-width:760px){'
    + '.bd-spaces{grid-template-columns:repeat(2,minmax(0,1fr))}'
    + '.bd-live b{font-size:13.5px}.bd-clock{margin-left:0;width:100%}'
    + '.hub.embed.inline .hub-tabs{position:sticky;top:0;z-index:3;background:#0B1220}'
    + '.hub-tab .tf{display:none}.hub-tab .ts{display:inline}'
    + '.hub-tab{min-width:0;font-size:12px;padding:0 4px;flex:1 1 0}'
    + '.hub-card h3{flex-wrap:wrap}.hub-card h3 small{flex:1 1 100%}'
    + '}';

  /* 결과공간 — 순번 · 누가 · 업무이름 · 설명 · 링크 (2026-12-14 대표 지시) */
  var CSS3 = ''
    + '.out-note{font-size:11.5px;color:#93A4BD;margin:10px 0 0;line-height:1.6}'
    + '.out-list{display:flex;flex-direction:column}'
    + '.out-item{display:grid;grid-template-columns:28px 56px 1fr auto;grid-template-areas:"no who main lnk";'
    + 'gap:10px;align-items:center;padding:12px 4px;border-bottom:1px solid rgba(255,255,255,.07);cursor:pointer;text-align:left}'
    + '.out-item:last-child{border-bottom:0}'
    + '.out-item:hover{background:rgba(124,232,176,.05)}'
    + '.out-item:focus-visible{outline:2px solid rgba(124,232,176,.5);outline-offset:2px}'
    + '.out-no{grid-area:no;font-size:12.5px;font-weight:800;color:#7E8DA4;font-variant-numeric:tabular-nums;text-align:right}'
    + '.out-who{grid-area:who;font-size:11.5px;font-weight:800;padding:4px 0;border-radius:8px;text-align:center;'
    + 'white-space:nowrap;border:1px solid rgba(255,255,255,.16);color:#CFE0F0;background:rgba(255,255,255,.04)}'
    + '.out-who.pickle{color:#FFD9A0;border-color:rgba(255,176,32,.45);background:rgba(255,176,32,.10)}'
    + '.out-who.captain{color:#BFE8FF;border-color:rgba(86,196,255,.45);background:rgba(86,196,255,.10)}'
    + '.out-who.faith{color:#CFC6FF;border-color:rgba(155,140,255,.45);background:rgba(155,140,255,.10)}'
    + '.out-who.night{color:#A8F0D2;border-color:rgba(79,224,176,.45);background:rgba(79,224,176,.10)}'
    + '.out-who.dawn{color:#FFC9D2;border-color:rgba(255,143,163,.45);background:rgba(255,143,163,.10)}'
    + '.out-main{grid-area:main;min-width:0;display:flex;flex-direction:column;gap:3px}'
    + '.out-t{font-size:13.5px;font-weight:750;line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#EAF0FF}'
    + '.out-d{font-size:11.5px;color:#93A4BD;line-height:1.45;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}'
    + '.out-lnk{grid-area:lnk;font-size:11.5px;font-weight:750;color:#7CE8B0;text-decoration:none;white-space:nowrap;'
    + 'padding:6px 10px;border:1px solid rgba(124,232,176,.35);border-radius:9px}'
    + '.out-lnk:hover{background:rgba(124,232,176,.12)}'
    + '.out-lnk.mute{color:#93A4BD;border-color:rgba(255,255,255,.16)}'
    + '@media (max-width:640px){'
    + '.out-item{grid-template-columns:22px 1fr auto;grid-template-areas:"no who lnk" "no main lnk";gap:4px 8px;padding:11px 2px;align-items:start}'
    + '.out-who{justify-self:start;padding:3px 8px}'
    + '.out-t{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}'
    + '.out-d{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}'
    + '}';

  function ensureCss() {
    if (document.getElementById("hubCss")) return;
    var st = el("style"); st.id = "hubCss"; st.textContent = CSS + CSS2 + CSS3; document.head.appendChild(st);
  }

  /* ── 데이터 → 결과물 목록 ─────────────────────────────── */
  function channelOwner(div) {
    var map = {};
    (div && div.actors || []).forEach(function (a) {
      (a.platforms || []).forEach(function (p) { map[p.key] = a.key; });
    });
    return map;
  }
  /* 결과공간에는 '대표가 가입한 실제 사이트에 올린 것'만 넣는다(2026-12-14 대표 지시).
     우리 사이트 페이지 갱신·리포트·점검·완제품 파일은 실적이 아니다 → 여기서 제외. */
  var PLATFORM_HOSTS = ["gumroad.com","ctee.kr","groble.im","bookk.co.kr","upaper.co.kr","kmong.com",
    "marpple.shop","smartstore.naver.com","blog.naver.com","tistory.com","blogspot.com","medium.com",
    "substack.com","youtube.com","youtu.be","instagram.com","tiktok.com","facebook.com","threads.net",
    "pinterest.com","x.com","twitter.com","devpost.com","chromaawards.com","mediastat.or.kr","flick.art",
    "telegra.ph","itch.io","payhip.com","etsy.com","redbubble.com","spreadshirt.com","printful.com",
    "amazon.com","litt.ly"];
  function hostOf(u) {
    var m = String(u || "").match(/^https?:\/\/([^\/]+)/i);
    return m ? m[1].toLowerCase().replace(/^www\./, "") : "";
  }
  function isPlatform(u) {
    var h = hostOf(u);
    if (!h) return false;
    for (var i = 0; i < PLATFORM_HOSTS.length; i++) {
      if (h === PLATFORM_HOSTS[i] || h.slice(-(PLATFORM_HOSTS[i].length + 1)) === "." + PLATFORM_HOSTS[i]) return true;
    }
    return false;
  }
  function platName(u) {
    var h = hostOf(u);
    var map = { "ctee.kr": "크티", "gumroad.com": "Gumroad", "blogspot.com": "Blogger", "blog.naver.com": "네이버 블로그",
      "youtu.be": "유튜브", "youtube.com": "유튜브", "instagram.com": "인스타그램", "tiktok.com": "틱톡",
      "kmong.com": "크몽", "groble.im": "그로블", "smartstore.naver.com": "스마트스토어" };
    for (var k in map) { if (h === k || h.slice(-(k.length + 1)) === "." + k) return map[k]; }
    return h;
  }

  function buildItems(live, reports, deliv, div) {
    var own = channelOwner(div);
    var out = [], seenUrl = {};
    (live && live.items || []).forEach(function (it) {
      if (!isPlatform(it.url)) return;                 // 우리 사이트·깃허브 페이지 갱신은 실적이 아니다
      if (seenUrl[it.url]) return;
      seenUrl[it.url] = 1;
      out.push({ id: "L:" + (it.slug || it.url), kind: "게시", actor: own[it.channel] || "pickle",
                 title: it.title || it.slug || "", at: it.at || "", url: it.url || "",
                 preview: platName(it.url), src: "외부 게시" });
    });
    (reports || []).forEach(function (rep) {
      var day = rep.date || "";
      (rep.done || []).forEach(function (x) {
        if (!x || !x.title || !isPlatform(x.link)) return;   // 링크 없는 보고·점검은 제외
        if (seenUrl[x.link]) return;
        var st = String(x.status || "");
        if (!/게시|배포|제출|등록|업로드|발행|완료/.test(st)) return;
        seenUrl[x.link] = 1;
        out.push({ id: "R:" + (x.key || x.title), kind: /제출|접수/.test(st) ? "접수" : "게시", actor: "pickle",
                   title: String(x.title), at: x.at || day, url: x.link || "",
                   preview: platName(x.link), src: "외부 게시" });
      });
    });
    out.sort(function (a, b) { return String(b.at).localeCompare(String(a.at)); });
    return out;
  }

  /* ── 화면 ─────────────────────────────── */
  function shell() {
    /* 같은 화면에 판이 두 번 만들어지면 getElementById 가 엉뚱한 것을 잡는다.
       (인라인으로 붙은 판 + 전체 화면 판이 공존하던 문제 — 2026-12-14) */
    document.querySelectorAll("section.hub, .hub-detail").forEach(function (n) { n.remove(); });
    var box = el("section", "hub"); box.id = "hub";
    box.innerHTML = ''
      + '<div class="hub-bar"><b>🧭 작업 허브</b><span class="sub">지시 · 가동 · 결과 — 4곳이 같은 구조</span>'
      + '<div class="right"><span class="hub-pill" id="hubState">연결 확인</span>'
      + '<button class="hub-x" id="hubClose" type="button">닫기</button></div></div>'
      + '<div class="hub-tabs" role="tablist">'
      + '<button class="hub-tab on" role="tab" data-tab="dash" type="button"><span class="tf">🛰 실시간 관제</span><span class="ts">🛰 관제</span></button>'
      + '<button class="hub-tab" role="tab" data-tab="cmd" type="button"><span class="tf">💬 지시공간</span><span class="ts">💬 지시</span></button>'
      + '<button class="hub-tab" role="tab" data-tab="run" type="button"><span class="tf">⚡ 가동공간</span><span class="ts">⚡ 가동</span></button>'
      + '<button class="hub-tab" role="tab" data-tab="out" type="button"><span class="tf">📊 결과공간</span><span class="ts">📊 결과</span></button>'
      + '<button class="hub-tab" role="tab" data-tab="fix" type="button"><span class="tf">🛠️ 수리공간</span><span class="ts">🛠️ 수리</span></button>'
      + '</div>'
      + '<div class="hub-body"><div class="hub-wrap" id="hubWrap"></div></div>';
    var det = el("div", "hub-detail"); det.id = "hubDetail";
    det.innerHTML = '<div class="sheet"><header><b id="hdKind">상세</b><button class="x" id="hdClose" type="button">닫기</button></header>'
      + '<div class="body" id="hdBody"></div></div>';
    document.body.appendChild(box); document.body.appendChild(det);
    box.querySelectorAll(".hub-tab").forEach(function (b) {
      b.addEventListener("click", function () { setTab(b.dataset.tab); });
    });
    box.querySelector("#hubClose").addEventListener("click", close);
    det.querySelector("#hdClose").addEventListener("click", function () { det.classList.remove("on"); });
    det.addEventListener("click", function (e) { if (e.target === det) det.classList.remove("on"); });
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape") return;
      if (det.classList.contains("on")) { det.classList.remove("on"); return; }
      if (box.classList.contains("on") && CTX.mode === "overlay") close();
    });
  }

  function setTab(t) {
    CTX.tab = t;
    var det = document.getElementById("hubDetail");
    if (det) det.classList.remove("on");
    var box = document.getElementById("hub");
    box.querySelectorAll(".hub-tab").forEach(function (b) { b.classList.toggle("on", b.dataset.tab === t); });
    render();
  }

  function render() {
    var wrap = document.getElementById("hubWrap");
    if (!wrap) return;
    if (CTX.tab === "dash") renderDash(wrap);
    else if (CTX.tab === "cmd") renderCmd(wrap);
    else if (CTX.tab === "run") renderRun(wrap);
    else if (CTX.tab === "fix") renderFix(wrap);
    else renderOut(wrap);
  }

  /* 🛰 ① 실시간 관제 — 첫 화면. 눌러야 보이던 것을 처음부터 보이게 한다.
     기본 자동화(무인 회차·자가복구·상한 확인) + 이중 감시모드 + 4대 공간 탭 + 트랙·섹터 + 최근 실적 + 수동 요청. */
  function todayKST() { return new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Seoul" }); }
  function speedMap() {
    return { standard: ["30분", "표준"], fast: ["15분", "빠름"], turbo: ["10분", "최대속도"], always: ["5분", "상시"] };
  }
  function autoState() {
    var rs = CTX.rs || {}, ov = rs.overall || {};
    var pct = (ov.percent == null) ? null : Number(ov.percent);
    var doneWord = (ov.state === "자율 완료" || ov.state === "자동 복구 완료");
    var running = pct != null && pct < 100 && !doneWord;
    var sm = (rs.settings || {}).speed_mode || "standard";
    var sp = speedMap()[sm] || speedMap().standard;
    return { pct: pct, running: running, state: ov.state || (running ? "가동중" : "대기"), every: sp[0], modeLabel: sp[1], modeKey: sm };
  }
  function renderDash(wrap) {
    var rs = CTX.rs || {}, chain = CTX.chain || {}, guard = CTX.guard || {}, rep = CTX.repair || {};
    var ov = rs.overall || {}, today = rs.today || {}, a = autoState();
    var tiers = rep.tiers || {}, t2 = tiers.t2 || {}, t3 = tiers.t3 || {};
    var t2n = (t2.items || []).length, t3n = (t3.queue || []).length;
    var gaps = chain.gaps || [];
    var pct = a.pct == null ? 0 : Math.max(0, Math.min(100, a.pct));
    var aiName = CTX.app === "night" ? "캡틴 AI" : (CTX.app === "dawn" ? "믿음 AI" : "관리 AI");
    var center = CTX.app === "night" ? "나이트호크" : (CTX.app === "dawn" ? "새벽엔진" : "커맨드센터");
    var day = todayKST();
    var todayItems = (CTX.items || []).filter(function (x) { return String(x.at || "").slice(0, 10) === day; });
    var queued = (readLS(LOG, []) || []).length;
    var openFix = t2n + t3n;
    wrap.innerHTML = ''
      + '<div class="hub-card bd-top">'
      +   '<div class="bd-live"><span class="bd-dot" aria-hidden="true"></span><b>🤖 기본 자동화 가동중</b>'
      +     '<span class="bd-flag">자동화 기본 · ⚡ 수동은 예외</span>'
      +     '<span class="bd-note">' + esc(a.every + "마다 무인 회차 · 막힘 자동 복구 · 상한 자동 확인 — 24시간 돌고 있습니다") + '</span>'
      +     '<span class="bd-clock" id="bdClock">불러오는 중…</span></div>'
      +   '<div class="bd-live"><span class="bd-note">회차 <b style="color:#E8EEF6">' + esc(a.state) + '</b> · ' + esc(pct) + '% · 트랙 ' + num(ov.tracks_done) + '/' + num(ov.tracks_total || 8) + ' · 품질 ' + esc(ov.quality != null ? ov.quality + "%" : "—") + (rs.generated_at ? " · 시작 " + esc(hhmm(rs.generated_at)) : "") + '</span></div>'
      +   '<div class="bd-bar"><i id="bdBar" style="width:' + pct + '%"></i></div>'
      + '</div>'
      + '<div class="bd-spaces" role="tablist" aria-label="4대 공간">'
      +   '<button class="bd-space" role="tab" type="button" data-space="cmd"><b>💬 지시공간</b><span class="n">' + num(queued) + '</span><em>보낸 지시·응답</em></button>'
      +   '<button class="bd-space" role="tab" type="button" data-space="run"><b>⚡ 가동공간</b><span class="n">' + num((rs.tracks || []).length || 8) + '</span><em>트랙 · 파이프라인 · 감시</em></button>'
      +   '<button class="bd-space" role="tab" type="button" data-space="out"><b>📊 결과공간</b><span class="n">' + num(todayItems.length) + '</span><em>오늘 결과물 · 누적</em></button>'
      +   '<button class="bd-space" role="tab" type="button" data-space="fix"><b>🛠️ 수리공간</b><span class="n">' + num(openFix) + '</span><em>1·2·3차 수리</em></button>'
      + '</div>'
      + '<div class="hub-card"><h3>👁 이중 감시모드 <small>바깥(GitHub Actions)과 안(상태 파일)을 동시에 본다 · 30초 자동 갱신</small></h3>'
      +   '<div class="bd-lanes">'
      +   '<div class="bd-lane"><b>🛰 감시 A · 실제 회차</b><small>' + esc(rs.run && rs.run.event ? (rs.run.event === "workflow_dispatch" ? "수동 회차" : rs.run.event) : "회차 기록 대기") + (rs.run && rs.run.speed_mode ? " · " + esc(rs.run.speed_mode) : "") + (rs.run && rs.run.id ? " · #" + esc(String(rs.run.id).slice(-6)) : "") + '</small><small>지금 GitHub Actions 잡이 몇 %인지</small></div>'
      +   '<div class="bd-lane"><b>📄 감시 B · 상태 파일</b><small>' + esc(rs.generated_at ? "기록 " + hhmm(rs.generated_at) + " · " + num((rs.tracks || []).length) + "트랙" : "기록 대기") + '</small><small>runs-status · sector-chain · repair-room</small></div>'
      +   '<div class="bd-lane"><b>🤖 ' + esc(aiName) + '</b><small>' + esc(t2n ? "1차 보완중 " + t2n + "건" : (gaps.length ? "보완 대기 " + gaps.length + "건" : "감시중 · 막힘 없음")) + '</small><small>지시·검수·1차 우회 재시도</small></div>'
      +   '<div class="bd-lane"><b>🥒 피클</b><small>' + esc(t3n ? "돌파 대기 " + t3n + "건" : "감시중 · 대기 0") + '</small><small>외부 인증·권한·코드만</small></div>'
      +   '</div></div>'
      + '<div class="hub-card"><h3>📊 오늘 숫자 <small>눈으로 바로</small></h3><div class="hub-kpis">'
      +     kpi("회차 진행", a.pct != null ? a.pct + "%" : "—", a.state)
      +     kpi("이번 회차 생산", num(ov.done), "목표 " + num(ov.target))
      +     kpi("오늘 라이브", num(today.direct_live), "배포 페이지")
      +     kpi("오늘 올린 것", num((CTX.ledger || {}).today_count), "판매처·블로그·영상 " + num((CTX.ledger || {}).recent_count) + "건(7일)")
      +     kpi("대기열", num(today.queued), "로그인 필요 " + num(today.blocked_login))
      +     kpi("오늘 발행", num(guard.today_used), "상한 " + num(guard.today_cap))
      +   '</div></div>'
      + '<div class="hub-grid2">'
      +   '<div class="hub-card"><h3>🛰 지금 도는 트랙 <small>누가 · 몇 %</small></h3><div id="bdTracks"></div></div>'
      +   '<div class="hub-card"><h3>🔗 분야 섹터 <small>담당 · 건수</small></h3><div id="bdSectors"></div></div>'
      + '</div>'
      + '<div class="hub-grid2">'
      +   '<div class="hub-card"><h3>📡 최근 실적 <small>누르면 상세</small></h3><div class="hub-list" id="bdFeed"></div></div>'
      +   '<div class="hub-card"><h3>🚧 막힘·돌파 <small>자동 복구 → AI 보완 → 피클</small></h3><div class="hub-list" id="bdBreaks"></div></div>'
      + '</div>'
      + manualFormHtml("mnDash");

    wrap.querySelectorAll("[data-space]").forEach(function (b) {
      b.addEventListener("click", function () { setTab(b.dataset.space); });
    });
    var t = wrap.querySelector("#bdTracks");
    t.innerHTML = (rs.tracks || []).slice(0, 12).map(function (x) {
      var p = Math.max(0, Math.min(100, Number(x.percent) || 0));
      var actor = String(x.actor || "").replace("나이트", "dawn").replace("캡틴", "faith").replace("피클", "");
      var nm = (WHO[actor] ? WHO[actor][0] + " " + WHO[actor][1] : (x.actor || ""));
      return '<div class="hub-row"><span class="t">' + esc((x.idx ? x.idx + ". " : "") + (x.name || x.key)) + '</span><span class="hub-tag">' + esc(nm) + '</span>'
        + '<span class="hub-bar2"><i style="width:' + p + '%"></i></span><span style="min-width:38px;text-align:right">' + p + '%</span>'
        + '<span class="meta" style="font-size:11px;color:#7E8DA4;min-width:44px;text-align:right">' + esc(x.state || "") + '</span></div>';
    }).join("") || '<div class="hub-hint">트랙 기록을 아직 못 읽었습니다 — 첫 회차가 돌면 채워집니다.</div>';
    var s = wrap.querySelector("#bdSectors");
    s.innerHTML = (chain.sectors || []).map(function (x) {
      return '<div class="hub-row"><span class="t">' + esc(x.order + ". " + x.name) + '</span><span class="hub-tag' + (x.state === "완료" ? "" : " warn") + '">' + esc(x.owner || "") + '</span>'
        + '<span style="min-width:44px;text-align:right">' + esc(String(x.count != null ? x.count + "건" : "—")) + '</span></div>';
    }).join("") || '<div class="hub-hint">섹터 연쇄 기록을 아직 못 읽었습니다.</div>';
    var f = wrap.querySelector("#bdFeed");
    f.innerHTML = (CTX.items || []).slice(0, 6).map(itemHtml).join("") || '<div class="hub-hint">최근 산출물이 없습니다.</div>';
    f.querySelectorAll(".hub-item").forEach(bindItem);
    var br = wrap.querySelector("#bdBreaks");
    var rows = [];
    gaps.slice(0, 2).forEach(function (g) { rows.push({ who: "🤖 " + aiName, what: (g.owner ? "[" + g.owner + "] " : "") + (g.why || g.key || ""), st: "1차 보완" }); });
    (t2.items || []).slice(0, 2).forEach(function (x) { rows.push({ who: "🤖 " + aiName, what: x.diagnosis || x.why || x.id, st: "2차 진단" }); });
    (t3.queue || []).slice(0, 3).forEach(function (x) { rows.push({ who: "🥒 피클", what: x.title || x.id, st: "3차 돌파 대기" }); });
    br.innerHTML = rows.length ? rows.slice(0, 5).map(function (r) {
      return '<div class="hub-row"><span class="hub-tag' + (r.who.indexOf("피클") >= 0 ? ' warn' : '') + '">' + esc(r.who) + '</span><span class="t">' + esc(r.what) + '</span><span class="meta" style="font-size:11px;color:#7E8DA4">' + esc(r.st) + '</span></div>';
    }).join("") : '<div class="hub-hint">막힌 곳이 없습니다 — 지시한 일이 상한 안에서 그대로 돌고 있습니다.</div>';
    bindManual(wrap.querySelector("#mnDash"));
    paintClock();
  }

  function paintClock() {
    var box = document.getElementById("bdClock");
    if (!box) return;
    if (!CTX.lastAt) { box.textContent = "불러오는 중…"; return; }
    var d = new Date(CTX.lastAt);
    var hh = (d.getHours() < 10 ? "0" : "") + d.getHours();
    var mm = (d.getMinutes() < 10 ? "0" : "") + d.getMinutes();
    var ss = (d.getSeconds() < 10 ? "0" : "") + d.getSeconds();
    var ago = Math.max(0, Math.round((Date.now() - CTX.lastAt) / 1000));
    box.textContent = "실시간 감시 중 · " + (ago < 5 ? "방금 갱신" : ago + "초 전 갱신") + " · " + hh + ":" + mm + ":" + ss + " KST";
  }

  /* ── ⚡ 수동 요청 — 기본은 100% 자동. 대표가 직접 개입할 때만 쓰는 예외 통로 ── */
  var MQ = "hub.manual.v1", MN_DRAFT = "hub.manual.draft.v1";
  function mqRead() { var q = readLS(MQ, []); return Array.isArray(q) ? q : []; }
  function mqWrite(q) { writeLS(MQ, q.slice(0, 40)); }
  function ghToken() {
    try { return (localStorage.getItem("cap.gh.pat") || localStorage.getItem("nh.gh.pat") || localStorage.getItem("mas.ghKey") || "").trim(); }
    catch (e) { return ""; }
  }
  function targetOptions() {
    var rs = CTX.rs || {}, chain = CTX.chain || {};
    var out = ['<option value="all">전체 — 지금 회차 전체 트랙</option>'];
    (rs.tracks || []).forEach(function (t) {
      out.push('<option value="track:' + esc(t.key) + '">트랙 · ' + esc((t.idx ? t.idx + ". " : "") + (t.name || t.key)) + '</option>');
    });
    (chain.sectors || []).forEach(function (s) {
      out.push('<option value="sector:' + esc(s.key) + '">섹터 · ' + esc(s.order + ". " + s.name) + (s.owner ? " (" + esc(s.owner) + ")" : "") + '</option>');
    });
    return out.join("");
  }
  function manualFormHtml(id) {
    var a = autoState();
    return '<div class="hub-card mn-card" id="' + id + '">'
      + '<h3>⚡ 수동 요청 <small>기본은 자동 — 이건 대표가 직접 넣는 예외</small></h3>'
      + '<div class="mn-auto"><span class="bd-dot" aria-hidden="true"></span><b>🤖 기본 자동화 가동중</b>'
      + '<span class="hub-hint">' + esc(a.every + "마다 무인 회차 · 자가 복구 · 상한 확인은 그대로 돕니다") + '</span>'
      + '<span class="bd-flag man">예외만 수동</span></div>'
      + '<div class="mn-grid"><label class="mn-f"><span>대상 — 트랙·섹터</span><select class="mn-sel" data-mn-target>' + targetOptions() + '</select></label>'
      + '<label class="mn-f"><span>동시 실행</span><select class="mn-sel" data-mn-par><option value="8">8트랙(기본)</option><option value="4">4트랙</option><option value="2">2트랙</option><option value="1">1개만</option></select></label></div>'
      + '<textarea class="hub-input mn-ta" data-mn-text rows="3" placeholder="예) 쿠팡 제휴 카드 3건만 지금 만들기 · https://... 이 URL로 비교 가이드 1편 · 공모전 접수 서류 점검">' + esc(readLS(MN_DRAFT, "")) + '</textarea>'
      + '<div class="hub-actions"><button class="hub-send" type="button" data-mn-run>⚡ 지금 실행 요청</button>'
      + '<button class="hub-ghost" type="button" data-mn-queue>큐에만 넣기</button>'
      + '<button class="hub-ghost" type="button" data-mn-copy>피클에게 넘기기(복사)</button>'
      + '<span class="hub-hint" data-mn-hint>GitHub 토큰이 연결돼 있으면 회차를 바로 띄웁니다. 없으면 복사해 피클에게 넘기면 됩니다.</span></div>'
      + '<div class="mn-queue" data-mn-queue-list></div></div>';
  }
  function dispatchRun(parallel) {
    var tok = ghToken();
    if (!tok) return Promise.resolve({ ok: false, why: "no-token" });
    return fetch("https://api.github.com/repos/wewinjps/nighthawk-command/actions/workflows/autopilot.yml/dispatches", {
      method: "POST",
      headers: { Authorization: "Bearer " + tok, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json" },
      body: JSON.stringify({ ref: "main", inputs: { max_parallel: String(parallel || 8), speed_mode: "turbo" } })
    }).then(function (r) { return { ok: (r.status === 204 || r.ok), code: r.status }; })
      .catch(function (e) { return { ok: false, code: 0, why: String((e && e.message) || "네트워크") }; });
  }
  function bindManual(root) {
    if (!root) return;
    var sel = root.querySelector("[data-mn-target]");
    var par = root.querySelector("[data-mn-par]");
    var ta = root.querySelector("[data-mn-text]");
    var hintEl = root.querySelector("[data-mn-hint]");
    var list = root.querySelector("[data-mn-queue-list]");
    if (!ta) return;
    /* 30초 자동 갱신이 화면을 다시 그려도 쓰던 요청이 날아가지 않게 이 기기에 남긴다 */
    ta.addEventListener("input", function () { writeLS(MN_DRAFT, ta.value); });
    function setHint(t) { if (hintEl) hintEl.textContent = t; }
    function paint() {
      if (!list) return;
      var q = mqRead();
      list.innerHTML = q.length
        ? '<div class="hub-hint" style="margin:10px 0 2px">최근 수동 요청 — 이 기기에만 저장</div>' + q.slice(0, 8).map(function (x) {
            return '<div class="hub-row"><span class="hub-tag' + (String(x.status || "").indexOf("실행") === 0 ? "" : " warn") + '">' + esc(x.status || "접수") + '</span>'
              + '<span class="t">' + esc(x.text || "") + '</span><span class="meta" style="font-size:11px;color:#7E8DA4">' + esc((x.target || "") + " · " + hhmm(x.at)) + '</span></div>';
          }).join("")
        : '<div class="hub-hint" style="margin-top:8px">수동 요청 기록이 없습니다 — 지금은 자동화만 돌고 있습니다.</div>';
    }
    function label() { return (sel && sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].text : "전체"); }
    function add(status) {
      var text = String(ta.value || "").trim();
      if (!text) { setHint("요청 내용을 먼저 적어 주세요."); ta.focus(); return null; }
      var item = { id: "m" + Date.now(), at: new Date().toISOString(), target: label(), targetKey: sel ? sel.value : "all", par: par ? par.value : "8", text: text, status: status };
      var q = mqRead(); q.unshift(item); mqWrite(q); paint();
      writeLS(MN_DRAFT, ""); ta.value = "";
      return item;
    }
    function setStatus(id, status) {
      mqWrite(mqRead().map(function (x) { if (x.id === id) x.status = status; return x; }));
      paint();
    }
    var bRun = root.querySelector("[data-mn-run]");
    if (bRun) bRun.addEventListener("click", function () {
      var item = add("요청 접수"); if (!item) return;
      if (!ghToken()) {
        setStatus(item.id, "피클 인계 대기");
        setHint("토큰이 없어 바로 띄우지 못했습니다 — 「피클에게 넘기기(복사)」로 그대로 보내면 바로 실행됩니다.");
        return;
      }
      setHint("실행 요청 중…");
      dispatchRun(item.par).then(function (r) {
        setStatus(item.id, r.ok ? "실행 요청됨" : ("실행 실패 " + (r.code || "")));
        setHint(r.ok ? "접수했습니다 — 1~2분 뒤 위 진행률이 움직입니다."
                     : "요청이 거부됐습니다(HTTP " + (r.code || "—") + "). 토큰 권한(Actions: write)을 확인하거나 피클에게 넘겨 주세요.");
        if (r.ok) load();
      });
    });
    var bQ = root.querySelector("[data-mn-queue]");
    if (bQ) bQ.addEventListener("click", function () {
      if (add("큐에 넣음")) setHint("이 기기 큐에 넣었습니다 — 피클에게 넘길 때 이 내용이 그대로 갑니다.");
    });
    var bC = root.querySelector("[data-mn-copy]");
    if (bC) bC.addEventListener("click", function () {
      var text = String(ta.value || "").trim();
      if (!text) { setHint("요청 내용을 먼저 적어 주세요."); return; }
      var line = "[피클] 새벽엔진 수동 요청 1건 — " + label() + " · 동시 " + (par ? par.value : 8) + "트랙\n" + text
        + "\n요청: wewinjps/nighthawk-command autopilot.yml 지금 1회 실행(workflow_dispatch · ref main · turbo)하고 data/runs-status.json 반영 확인해서 결과만 알려줘.";
      var ok = false;
      try { if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(line); ok = true; } } catch (e) {}
      if (!ok) { try { var t = document.createElement("textarea"); t.value = line; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove(); ok = true; } catch (e) {} }
      add("피클 인계");
      setHint(ok ? "복사했습니다 — 피클에게 붙여넣으면 바로 실행됩니다." : "복사가 막혔습니다 — 아래 기록의 내용을 그대로 전달해 주세요.");
    });
    paint();
  }

  /* 💬 지시공간 */
  var DRAFT = "hub.draft.v1", LOG = "hub.log.v1";
  function readLS(k, d) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } }
  function writeLS(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
  function renderCmd(wrap) {
    var target = CTX.app === "night" ? "나이트" : (CTX.app === "dawn" ? "새벽" : "담당");
    var chips = CTX.app === "night"
      ? ["오늘 남은 상한 안에서 제휴 카드 3건 만들고 인스타·틱톡 순서까지 정해줘", "지금 돌고 있는 회차와 막힌 곳을 정리해줘", "피클 인계함에서 로그인 필요한 건만 뽑아 지시서로 만들어줘"]
      : ["오늘 실적을 주체별(새벽·믿음·나이트·캡틴)로 나눠 요약해줘", "끊긴 분야와 다음 회차에 이어서 할 일을 정리해줘", "상한에 닿은 채널과 남은 여력을 표로 보여줘"];
    wrap.innerHTML = ''
      + manualFormHtml("mnCmd")
      + '<div class="hub-card"><h3>📝 지시 입력 <small>Ctrl/⌘+Enter 로 보내기 · 초안은 이 기기에 저장</small></h3>'
      + '<div class="hub-chips" id="hubChips"></div>'
      + '<textarea class="hub-input" id="hubInput" placeholder="예) 오늘 남은 상한 안에서 영문 가이드 2편만 올리고, 실적은 주체별로 정리해줘"></textarea>'
      + '<div class="hub-actions"><button class="hub-send" id="hubSend" type="button">' + esc(target) + '에게 지시 보내기</button>'
      + '<button class="hub-ghost" id="hubRun" type="button">지시 + 바로 실행</button>'
      + '<span class="hub-hint" id="hubHint">보낸 지시와 결과는 아래에 쌓입니다.</span></div></div>'
      + '<div class="hub-card"><h3>💬 지시·응답 <small>이 기기에만 저장</small></h3><div class="hub-list" id="hubLog"></div></div>';
    var inp = wrap.querySelector("#hubInput");
    inp.value = readLS(DRAFT, "") || "";
    inp.addEventListener("input", function () { writeLS(DRAFT, inp.value); });
    inp.addEventListener("keydown", function (e) { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); send(false); } });
    var ch = wrap.querySelector("#hubChips");
    chips.forEach(function (t) {
      var b = el("button", "hub-chip", esc(t.length > 24 ? t.slice(0, 24) + "…" : t)); b.type = "button"; b.title = t;
      b.addEventListener("click", function () { inp.value = t; inp.focus(); });
      ch.appendChild(b);
    });
    wrap.querySelector("#hubSend").addEventListener("click", function () { send(false); });
    wrap.querySelector("#hubRun").addEventListener("click", function () { send(true); });
    bindManual(wrap.querySelector("#mnCmd"));
    paintLog();
  }

  function paintLog() {
    var box = document.getElementById("hubLog");
    if (!box) return;
    var L = readLS(LOG, []) || [];
    if (!L.length) { box.innerHTML = '<div class="hub-hint">아직 보낸 지시가 없습니다. 위에 적고 보내면 여기에 쌓입니다.</div>'; return; }
    box.innerHTML = L.slice(0, 30).map(function (x) {
      return '<div class="hub-row"><span class="t">' + esc(String(x.text).slice(0, 160)) + '</span><span class="hub-tag">' + esc(x.status || "") + '</span><span class="meta" style="font-size:11px;color:#7E8DA4">' + esc(hhmm(x.at)) + "</span></div>";
    }).join("");
  }

  function send(now) {
    var inp = document.getElementById("hubInput");
    var text = (inp && inp.value || "").trim();
    if (!text) { hint("지시할 내용을 먼저 적어 주세요."); return; }
    var status = "보관됨";
    if (CTX.send) {
      try { status = CTX.send(text, now) || status; } catch (e) { status = "전송 실패 — 보관됨"; }
    } else if (window.NH_CHAT && window.NH_CHAT.send) {
      try { window.NH_CHAT.send(text); status = "전송됨"; } catch (e) {}
    }
    var L = readLS(LOG, []) || [];
    L.unshift({ at: new Date().toISOString(), text: text, status: status });
    writeLS(LOG, L.slice(0, 40));
    hint(status.indexOf("전송") === 0 ? "전송했습니다 — 응답은 AI 대화에서 이어집니다." : status);
    if (status.indexOf("전송") === 0 || now) { inp.value = ""; writeLS(DRAFT, ""); }
    paintLog();
    if (now) load();
  }
  function hint(t) { var h = document.getElementById("hubHint"); if (h) h.textContent = t; }

  /* ⚡ 가동공간 */
  function renderRun(wrap) {
    var rs = CTX.rs || {}, chain = CTX.chain || {}, guard = CTX.guard || {}, rep = CTX.repair || {};
    var today = rs.today || {}, ov = rs.overall || {};
    var tiers = rep.tiers || {}, t2 = (tiers.t2 || {}), t3 = (tiers.t3 || {});
    var gaps = chain.gaps || [];
    var t2n = (t2.items || []).length, t3n = (t3.queue || []).length;
    var aiName = CTX.app === "night" ? "캡틴 AI" : (CTX.app === "dawn" ? "믿음 AI" : "기존 AI");
    var center = CTX.app === "night" ? "나이트호크" : (CTX.app === "dawn" ? "새벽엔진" : "커맨드센터");
    var aiState = t2n ? ("1차 AI 보완중 " + t2n + "건") : (gaps.length ? "보완 대기 " + gaps.length + "건" : "감시중 · 막힘 없음");
    var pkState = t3n ? ("피클 돌파 대기 " + t3n + "건") : "감시중 · 대기 0";
    var running = (ov.percent != null && ov.percent < 100) || (rs.run && rs.run.id);
    wrap.innerHTML = ''
      + '<div class="hub-card"><h3>⚡ 가동 파이프라인 <small>기존 AI 지시 → 커맨드센터 가동 → 막힘 시 1차 보완 → 피클 돌파</small></h3>'
      + '<div class="hub-pipe" id="hubPipe"></div>'
      + '<div class="hub-kpis" style="margin-top:12px">' + kpi("회차 진행", ov.percent != null ? ov.percent + "%" : "—", ov.state || "—")
      + kpi("이번 회차 생산", num(ov.done), "목표 " + num(ov.target))
      + kpi("오늘 라이브", num(today.direct_live), "배포 페이지")
      + kpi("오늘 올린 것", num((CTX.ledger || {}).today_count), "판매처·블로그·영상 " + num((CTX.ledger || {}).recent_count) + "건(7일)")
      + kpi("대기열", num(today.queued), "로그인 필요 " + num(today.blocked_login))
      + kpi("오늘 발행", num(guard.today_used), "상한 " + num(guard.today_cap)) + "</div></div>"
      + '<div class="hub-card"><h3>👁 감시모드 <small>기존 AI와 피클이 동시에 본다 · 30초 자동 갱신</small></h3>'
      + '<div class="hub-watch">'
      + '<div class="hub-w"><b>🤖 ' + esc(aiName) + '</b><span class="hub-tag' + (t2n ? ' warn' : '') + '">' + esc(aiState) + '</span><small>지시·검수·1차 보완(우회 재시도)</small></div>'
      + '<div class="hub-w"><b>🥒 피클</b><span class="hub-tag' + (t3n ? ' warn' : '') + '">' + esc(pkState) + '</span><small>최종 차단 건만 돌파(외부 인증·권한·코드)</small></div>'
      + '<div class="hub-w"><b>🛰 ' + esc(center) + '</b><span class="hub-tag">' + (running ? "가동중" : "대기") + '</span><small>무인 회차 · 상한·중복 확인 뒤 발행</small></div>'
      + "</div></div>"
      + '<div class="hub-grid2">'
      + '<div class="hub-card"><h3>🛰 트랙 <small>누가·몇 %로</small></h3><div id="hubTracks"></div></div>'
      + '<div class="hub-card"><h3>🔗 분야 연쇄 <small>담당 주체</small></h3><div id="hubSectors"></div></div>'
      + "</div>"
      + '<div class="hub-card"><h3>🚧 막힘·돌파 로그 <small>1차 AI 보완 → 2차 진단 → 피클</small></h3><div class="hub-list" id="hubBreaks"></div></div>'
      + '<div class="hub-card"><h3>📡 방금 나온 것 <small>최근 8건</small></h3><div class="hub-list" id="hubFeed"></div></div>';

    var steps = [
      ["1. 지시", (CTX.app === "night" ? "캡틴 AI" : "믿음 AI") + "가 지시", "ok"],
      ["2. 가동", center + " 무인 회차", running ? "on" : "ok"],
      ["3. 1차 보완", aiName + " 우회·재시도", t2n || gaps.length ? "warn" : "ok"],
      ["4. 피클 돌파", "최종 차단 건만", t3n ? "warn" : "ok"]
    ];
    wrap.querySelector("#hubPipe").innerHTML = steps.map(function (s) {
      return '<div class="hub-step ' + s[2] + '"><em>' + esc(s[0]) + "</em><b>" + esc(s[1]) + "</b></div>";
    }).join('<span class="hub-arrow">→</span>');

    var t = wrap.querySelector("#hubTracks");
    t.innerHTML = (rs.tracks || []).slice(0, 12).map(function (x) {
      var p = Math.max(0, Math.min(100, Number(x.percent) || 0));
      return '<div class="hub-row"><span class="t">' + esc(x.name || x.key) + '</span><span class="hub-tag">' + esc(whoName(String(x.actor || "").replace("나이트", "dawn").replace("캡틴", "faith").replace("피클", "")) ) + "</span>"
        + '<span class="hub-bar2"><i style="width:' + p + '%"></i></span><span style="min-width:38px;text-align:right">' + p + "%</span></div>";
    }).join("") || '<div class="hub-hint">트랙 기록을 아직 못 읽었습니다.</div>';
    var s = wrap.querySelector("#hubSectors");
    s.innerHTML = (chain.sectors || []).map(function (x) {
      return '<div class="hub-row"><span class="t">' + esc(x.order + ". " + x.name) + "</span>"
        + '<span class="hub-tag' + (x.state === "완료" ? "" : " warn") + '">' + esc(x.owner || "") + "</span>"
        + '<span style="min-width:44px;text-align:right">' + esc(String(x.count != null ? x.count + "건" : "—")) + "</span></div>";
    }).join("") || '<div class="hub-hint">연쇄 기록을 아직 못 읽었습니다.</div>';

    var br = wrap.querySelector("#hubBreaks");
    var rows = [];
    gaps.forEach(function (g) {
      rows.push({ who: "🤖 " + aiName, what: (g.key || "") + " · " + (g.why || ""), how: g.how || "다음 회차에 재시도", st: "1차 보완" });
    });
    (t2.items || []).forEach(function (x) {
      rows.push({ who: "🤖 " + aiName, what: x.why || x.id, how: x.plan || "", st: "1차 AI 진단" });
    });
    (t3.queue || []).forEach(function (x) {
      rows.push({ who: "🥒 피클", what: x.title || x.id, how: x.why || "", st: "피클 돌파 대기" });
    });
    br.innerHTML = rows.length ? rows.slice(0, 10).map(function (r) {
      return '<div class="hub-row"><span class="hub-tag' + (r.who.indexOf("피클") >= 0 ? ' warn' : '') + '">' + esc(r.who) + '</span><span class="t">' + esc(r.what) + '</span><span class="meta" style="font-size:11px;color:#7E8DA4">' + esc(r.st) + '</span></div>';
    }).join("") + (rows.length > 10 ? '<div class="hub-hint">외 ' + (rows.length - 10) + '건은 수리공간에서</div>' : '')
      : '<div class="hub-hint">막힌 곳이 없습니다 — 지시한 일이 상한 안에서 그대로 돌고 있습니다.</div>';

    var f = wrap.querySelector("#hubFeed");
    f.innerHTML = (CTX.items || []).slice(0, 8).map(itemHtml).join("") || '<div class="hub-hint">최근 산출물이 없습니다.</div>';
    f.querySelectorAll(".hub-item").forEach(bindItem);
  }

  function kpi(l, v, s) {
    return '<div class="hub-kpi"><em>' + esc(l) + "</em><strong>" + esc(v) + "</strong><span>" + esc(s) + "</span></div>";
  }

  /* 📊 결과공간 */
  function renderOut(wrap) {
    var perf = CTX.perf || {};
    var b = perf.baseline || {}, since = perf.since_block || {}, t = perf.total || {};
    var since_day = perf.since || "2026-12-14";
    var range = CTX.range;
    var items = (CTX.items || []).filter(function (x) {
      if (range === "today") return String(x.at || "").slice(0, 10) >= since_day;
      return true;
    });
    /* 2026-12-14 대표 지시 — "오늘 한 일 누르면 잡다하게 넘 나오지 말고
       누가 했는지 · 업무이름 · 약간의 설명 · 링크, 그렇게 순번식으로 나열".
       그래서 이 목록은 배지·수치·장식을 걷어내고 1,2,3… 4요소만 남긴다. */
    wrap.innerHTML = ''
      + '<div class="hub-card"><h3>📊 결과공간 <small>전체(기존 누적) / 오늘(' + esc(since_day) + '~)</small></h3>'
      + '<div class="hub-seg"><button type="button" data-range="all" class="' + (range === "all" ? "on" : "") + '">전체 · 기존 누적</button>'
      + '<button type="button" data-range="today" class="' + (range === "today" ? "on" : "") + '">오늘 · ' + esc(since_day) + '~</button></div>'
      + '<div class="hub-kpis">' + kpi("이전 한 일", num(b.total), "기준선 고정 " + hhmm(b.frozen_at))
      + kpi("오늘 한 일", num(since.total), since_day + "부터")
      + kpi("총 누적", num(t.total), "이전 + 오늘")
      + kpi("목록", num(items.length), range === "today" ? "오늘 나온 것" : "전체") + "</div>"
      + '<p class="out-note">' + esc(ownerLine(perf.actors)) + '</p></div>'
      /* 🏆 공모전 출품 확인함 — 2026-12-14 로컬본(products/nighthawk-command/hub.js)에만 있던 카드를
         저장소 본선(명령실 개편본)에 그대로 살린다(2026-12-15 아침 배치). 접수 원문·증빙·발표
         D-day·결과 보고판을 한 화면(미니앱)으로 넘긴다. */
      + '<div class="hub-card" id="hubContestVault"><h3>🏆 공모전 출품 확인함 <small>실제 접수 39건 · 증빙 43장 · 제출 원문</small></h3>'
      + '<div class="hub-hint">접수한 공모전의 실제 제출 원문(기획서·원고·피치덱)과 접수 확인 화면을 한 곳에 모았습니다. 발표 일정·D-day와 결과 보고판(선정·입상·점수·탈락)도 같은 화면에 있습니다.</div>'
      + '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">'
      + '<a class="hub-x" href="pickle://mini-app?id=62611c4f-551c-4f8a-9091-f408fc629d1e" style="text-decoration:none;display:inline-flex;align-items:center">📂 확인함 열기</a>'
      + '<span class="hub-x" style="opacity:.75;cursor:default">D-day 자동 계산 · 결과 보고판 포함</span>'
      + '</div></div>'
      + '<div class="hub-card"><h3>🗂 ' + (range === "today" ? "오늘 한 일" : "전체 한 일") + ' <small>'
      + esc(items.length) + '건 · 누르면 상세, 링크는 바로 열립니다</small></h3>'
      + '<div class="out-list" id="hubItems"></div></div>';

    wrap.querySelectorAll("[data-range]").forEach(function (btn) {
      btn.addEventListener("click", function () { CTX.range = btn.dataset.range; render(); });
    });
    var list = wrap.querySelector("#hubItems");
    list.innerHTML = items.slice(0, 120).map(itemHtml).join("") || '<div class="hub-hint">이 구간에 결과물이 없습니다.</div>';
    list.querySelectorAll(".out-item").forEach(bindItem);
  }

  /* 주체 이름 — 피클·캡틴·믿음·나이트·새벽 다섯만 쓴다(요청 표기). */
  var OWNER = { pickle: "피클", captain: "캡틴", faith: "믿음", night: "나이트", dawn: "새벽" };
  var OWNER_EMOJI = { pickle: "🥒", captain: "🦸", faith: "🤖", night: "🛰", dawn: "🦅" };
  function ownerOf(k) {
    var key = String(k || "").trim();
    if (OWNER[key]) return key;
    if (key === "피클") return "pickle";
    if (key === "캡틴") return "captain";
    if (key === "믿음" || key === "캡틴 AI") return "faith";
    if (key === "나이트" || key === "나이트호크") return "night";
    if (key === "새벽" || key === "새벽엔진") return "dawn";
    return "dawn";
  }
  function ownerLine(actors) {
    if (!actors || !actors.length) return "";
    return "주체별 누적 — " + actors.map(function (a) {
      var k = ownerOf(a.key || a.name);
      var nm = (a.name || OWNER[k] || k);
      return nm + " " + num(a.total) + (a.today ? "(오늘 " + num(a.today) + ")" : "");
    }).join(" · ");
  }
  /* 설명 1줄 — 마크다운 기호·줄바꿈을 지우고 90자에서 끊는다. */
  function oneDesc(x) {
    var s = String(x.preview || x.kind || "").replace(/[#>*`_\[\]|]/g, " ").replace(/\s+/g, " ").trim()
      .replace(/회차 완제품\s*/g, "완제품 ").replace(/\s*·\s*\d+\s*bytes/g, "").trim();
    if (!s) s = x.src || "결과물";
    return s.length > 90 ? s.slice(0, 90) + "…" : s;
  }
  function itemHtml(x, i) {
    var k = ownerOf(x.actor);
    var hasUrl = !!x.url;
    return '<div class="out-item" data-id="' + esc(x.id) + '" role="button" tabindex="0">'
      + '<span class="out-no">' + (i + 1) + "</span>"
      + '<span class="out-who ' + k + '">' + esc(OWNER[k]) + "</span>"
      + '<span class="out-main"><b class="out-t">' + esc(x.title || "(제목 없음)") + "</b>"
      + '<span class="out-d">' + esc(oneDesc(x)) + "</span></span>"
      + (hasUrl
        ? '<a class="out-lnk" href="' + esc(x.url) + '" target="_blank" rel="noopener">열기 ↗</a>'
        : '<span class="out-lnk mute">상세</span>')
      + "</div>";
  }
  function bindItem(b) {
    b.addEventListener("click", function (e) {
      var a = e.target && e.target.closest ? e.target.closest(".out-lnk") : null;
      if (a && a.tagName === "A") return;          /* 링크는 링크대로 열린다 */
      openDetail(b.dataset.id);
    });
    b.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDetail(b.dataset.id); }
    });
  }

  function openDetail(id) {
    var it = (CTX.items || []).filter(function (x) { return x.id === id; })[0];
    if (!it) return;
    CTX.sel = it;
    var det = document.getElementById("hubDetail");
    var body = document.getElementById("hdBody");
    document.getElementById("hdKind").textContent = (it.kind || "결과") + " · " + (it.src || "");
    body.innerHTML = '<h2>' + esc(it.title) + "</h2>"
      + '<div class="dmeta">' + esc(whoName(it.actor)) + " · " + esc(hhmm(it.at)) + " · " + esc(it.src || "") + "</div>"
      + '<div class="prev" id="hdPrev">' + (it.preview ? esc(it.preview) : "본문 미리보기를 불러오는 중…") + "</div>"
      + (it.url ? '<a class="link" href="' + esc(it.url) + '" target="_blank" rel="noopener">🔗 원문 열기 — ' + esc(it.url) + "</a>" : "");
    det.classList.add("on");
    if (!it.preview && it.url) {
      fetch(it.url, { cache: "no-store" }).then(function (r) { return r.ok ? r.text() : Promise.reject(0); })
        .then(function (html) {
          var doc = new DOMParser().parseFromString(html, "text/html");
          doc.querySelectorAll("script,style,nav,header,footer,aside").forEach(function (n) { n.remove(); });
          var txt = (doc.body ? doc.body.textContent : "").replace(/\s+/g, " ").trim().slice(0, 1400);
          var p = document.getElementById("hdPrev");
          if (p) p.textContent = txt || "본문을 읽지 못했습니다 — 원문 링크로 확인해 주세요.";
        })
        .catch(function () {
          var p = document.getElementById("hdPrev");
          if (p) p.textContent = "본문을 읽지 못했습니다(외부 사이트) — 원문 링크로 확인해 주세요.";
        });
    }
  }

  /* 🛠️ 수리공간 — 보안/상태/진단/수리 1·2·3차 */
  function renderFix(wrap) {
    var rep = CTX.repair;                   /* data/repair-room.json */
    var checks = (rep && rep.checks) || {};
    var tiers = (rep && rep.tiers) || {};
    var t1 = tiers.t1 || {}, t2 = tiers.t2 || {}, t3 = tiers.t3 || {};
    var ok = !!(rep && (rep.health || {}).ok);
    wrap.innerHTML = ''
      + '<div class="hub-card"><h3>🛠️ 수리공간 <small>보안 · 상태 · 진단 · 수리</small></h3>'
      + '<div class="hub-kpis">' + kpi("상태", ok ? "정상" : (rep ? "문제 있음" : "—"), rep ? ("열린 항목 " + num((rep.health || {}).open_issues)) : "데이터 없음")
      + kpi("1차 · 시스템", num((t1.open != null ? t1.open : 0)), "자동 복구 " + num((t1.fixed || []).length))
      + kpi("2차 · 관리 AI", num((t2.items || []).length), "진단·우회안")
      + kpi("3차 · 피클", num((t3.queue || []).length), "최종 에스컬레이션") + "</div>"
      + '<div class="hub-actions"><button class="hub-ghost" id="hubFixReload" type="button">🔄 수동 재진단</button>'
      + '<button class="hub-ghost" id="hubFixManual" type="button">⚡ 수리 수동 요청</button>'
      + '<span class="hub-hint">기본은 자동 복구입니다 — 1차에서 되는 것은 사람 손 없이 고칩니다. 1차로 안 되면 내부 관리 AI가 진단하고, 그것으로도 안 되는 것만 피클에게 올립니다.</span></div></div>'
      + '<div class="hub-grid2">'
      + '<div class="hub-card"><h3>🔐 보안·상태 점검 <small>HTTP · JSON · 개인정보 · 한도 · 분담</small></h3><div id="hubChecks"></div></div>'
      + '<div class="hub-card"><h3>🧰 1차 수리 <small>시스템 직접 · 자동</small></h3><div id="hubT1"></div></div>'
      + '</div>'
      + '<div class="hub-card"><h3>🧠 2차 수리 <small>내부 관리 AI — 진단·우회안 (누르면 상세)</small></h3><div class="hub-list" id="hubT2"></div></div>'
      + '<div class="hub-card"><h3>🥒 3차 수리 <small>피클 — 외부 인증·권한·코드 버그만</small></h3><div class="hub-list" id="hubT3"></div></div>';

    var cbox = wrap.querySelector("#hubChecks");
    function line(label, okv, note) {
      return '<div class="hub-row"><span class="t">' + esc(label) + '</span><span class="hub-tag' + (okv ? '' : ' warn') + '">' + (okv ? '정상' : '점검') + '</span><span class="meta">' + esc(note || '') + '</span></div>';
    }
    if (!rep) {
      cbox.innerHTML = '<div class="hub-hint">수리 기록(data/repair-room.json)을 아직 못 읽었습니다. 무인 회차가 한 번 돌면 채워집니다.</div>';
    } else {
      var js = checks.json || {}, ht = checks.http || {}, sc = checks.security || {}, gd = checks.guard || {}, dv = checks.division || {}, ld = checks.ledger || {};
      var urls = ht.urls || [];
      var urlBad = urls.filter(function (u) { return !u.ok; }).length;
      cbox.innerHTML = line("JSON 무결성", !!js.ok, (js.bad || 0) + "개 확인 · 복구 " + (js.fixed || 0))
        + line("공개 URL", !!ht.ok, urls.length + "곳 중 실패 " + urlBad)
        + line("개인정보·금칙어", !!sc.ok, (sc.hits || []).length + "건")
        + line("플랫폼 한도", !gd.error && !(gd.over || []).length, (gd.checked || 0) + "채널 · 초과 " + (gd.over || []).length)
        + line("업무 분담", !!dv.ok, (dv.violations || []).length + "건 위반")
        + line("실적 원장", !!ld.ok, ld.ok ? ("누적 " + num(ld.total)) : (ld.error || ""))
        + urls.map(function (u) { return line(u.label, u.ok, "HTTP " + (u.code || "—")); }).join("");
    }
    var b1 = wrap.querySelector("#hubT1");
    var fixed = t1.fixed || [];
    b1.innerHTML = fixed.length ? fixed.map(function (f) {
      return '<div class="hub-row"><span class="t">' + esc(f.id) + '</span><span class="hub-tag' + (f.ok ? '' : ' warn') + '">' + (f.ok ? '고침' : '보류') + '</span><span class="meta">' + esc(f.how || '') + '</span></div>';
    }).join("") : '<div class="hub-hint">이번 회차 1차 수리 항목이 없습니다. 한도 장부 정리·분담표·실적 원장 재생성은 항상 돌았습니다.</div>';
    var b2 = wrap.querySelector("#hubT2");
    var items2 = t2.items || [];
    b2.innerHTML = items2.length ? items2.map(function (x, i) {
      return '<button class="hub-item" type="button" data-fix="2:' + i + '"><span class="kind">' + esc(x.kind) + '</span><span class="tt">' + esc(x.diagnosis) + '</span><span class="meta">' + esc(x.state || '') + '</span></button>';
    }).join("") : '<div class="hub-hint">2차로 넘길 문제가 없습니다 — 1차에서 모두 처리됐습니다.</div>';
    var b3 = wrap.querySelector("#hubT3");
    var items3 = t3.queue || [];
    b3.innerHTML = items3.length ? items3.map(function (x, i) {
      return '<button class="hub-item" type="button" data-fix="3:' + i + '"><span class="kind">피클</span><span class="tt">' + esc(x.title || x.id) + '</span><span class="meta">' + esc(x.source || '') + '</span></button>';
    }).join("") : '<div class="hub-hint">피클에게 올릴 건이 없습니다.</div>';

    var rl = wrap.querySelector("#hubFixReload");
    if (rl) rl.addEventListener("click", function () {
      rl.textContent = "진단 중…";
      Promise.all([getJSON("repair-room.json"), getJSON("runs-status.json")]).then(function (r) {
        if (r[0]) CTX.repair = r[0];
        if (r[1]) CTX.rs = r[1];
        CTX.lastAt = Date.now();
        render();
      });
    });
    var fm = wrap.querySelector("#hubFixManual");
    if (fm) fm.addEventListener("click", function () {
      setTab("cmd");
      var ta = document.querySelector("#mnCmd [data-mn-text]");
      if (ta) { ta.value = "수리 요청 — "; ta.focus(); try { ta.setSelectionRange(ta.value.length, ta.value.length); } catch (e) {} }
    });
    wrap.querySelectorAll("[data-fix]").forEach(function (b) {
      b.addEventListener("click", function () {
        var t = b.dataset.fix.split(":"), i = Number(t[1]);
        var src = t[0] === "2" ? items2[i] : items3[i];
        if (src) showFixDetail(src, t[0]);
      });
    });
  }

  function showFixDetail(x, tier) {
    var det = document.getElementById("hubDetail"), body = document.getElementById("hdBody");
    document.getElementById("hdKind").textContent = tier === "2" ? "2차 · 내부 관리 AI 진단" : "3차 · 피클 복구 요청";
    var rows = [];
    if (x.why) rows.push("원인: " + x.why);
    if (x.diagnosis) rows.push("진단: " + x.diagnosis);
    if (x.plan) rows.push("우회안·패치안: " + x.plan);
    if (x.state) rows.push("상태: " + x.state);
    if (x.by) rows.push("진단 주체: " + x.by);
    if (x.source) rows.push("출처: " + x.source);
    if (x.at) rows.push("시각: " + hhmm(x.at));
    body.innerHTML = '<h2>' + esc(x.title || x.id || "항목") + '</h2><div class="dmeta">' + esc(tier === "2" ? "1차로 안 끝나 내부 AI가 진단한 항목" : "사람 손이 필요한 항목") + '</div>'
      + '<div class="prev">' + esc(rows.join("\n\n") || "기록 없음") + '</div>';
    det.classList.add("on");
  }

  /* ── 열기/닫기/데이터 ─────────────────────────────── */
  function load() {
    return Promise.all([getJSON("runs-status.json"), getJSON("sector-chain.json"), getJSON("division-of-labor.json"),
      getJSON("performance.json"), getJSON("platform-guard.json"), getJSON("live-published.json"), getJSON("deliverables.json"),
      getJSON("repair-room.json"), getJSON("results-ledger.json")])
      .then(function (r) {
        CTX.rs = r[0]; CTX.chain = r[1]; CTX.div = r[2]; CTX.perf = r[3]; CTX.guard = r[4]; CTX.repair = r[7];
        CTX._live = r[5]; CTX._deliv = r[6]; CTX.ledger = r[8] || null;
        var reportsReady = (CTX.reportsCache || null);
        CTX.items = buildItems(r[5], reportsReady, r[6], r[2]);
        var st = document.getElementById("hubState");
        if (st) st.textContent = r[0] ? "실시간 연결" : "데이터 대기";
        CTX.lastAt = Date.now();
        beforeRender();
        return loadReports();
      });
  }
  function loadReports() {
    if (CTX.reportsCache) return Promise.resolve();
    var day = new Date().toISOString().slice(0, 10);
    var days = [];
    for (var i = 0; i < 3; i++) {
      var d = new Date(Date.now() - i * 86400000);
      days.push(d.toLocaleDateString("en-CA", { timeZone: "Asia/Seoul" }));
    }
    return Promise.all(days.map(function (d) { return getJSON("daily-reports/" + d + ".json"); })).then(function (arr) {
      CTX.reportsCache = arr.filter(Boolean);
      CTX.items = buildItems(CTX._live || null, CTX.reportsCache, CTX._deliv || null, CTX.div);
      beforeRender();
    });
  }
  function beforeRender() {
    /* 타이핑 중(수동 요청·지시 입력)에는 다시 그리지 않는다 — 30초 갱신이 쓰던 글을 지우지 않게 */
    var ae = document.activeElement;
    try {
      if (ae && ae.closest && ae.closest("#hubWrap") && /^(INPUT|TEXTAREA|SELECT)$/.test(ae.tagName)) return;
    } catch (e) {}
    render();
  }

  function open(opts) {
    ensureCss(); shell();
    /* 전체 화면 위에 설치 띠가 겹쳐 탭을 가리지 않게 잠시 내린다(2026-12-14) */
    try { var nb = document.querySelector(".nil-bar"); if (nb) nb.classList.remove("in"); } catch (e) {}
    CTX.app = (opts && opts.app) || CTX.app;
    CTX.base = (opts && typeof opts.base === "string") ? opts.base : CTX.base;
    if (opts && typeof opts.send === "function") CTX.send = opts.send;
    CTX.mode = "overlay";
    var box = document.getElementById("hub");
    try { document.documentElement.classList.add("hub-on"); } catch (e) {}
    /* 인라인으로 붙어 있던 판을 전체 화면으로 띄울 때는 body 로 옮긴다.
       (안 옮기면 좁은 컨테이너 안에 갇혀 화면에 안 보인다 — 2026-12-14) */
    if (box.parentNode && box.parentNode !== document.body) document.body.appendChild(box);
    box.classList.remove("embed"); box.classList.remove("inline"); box.classList.add("on");
    document.body.style.overflow = "hidden";
    CTX.timer = setInterval(function () { if (!document.hidden) load(); }, 30000);
    load();
    return window.HUB;
  }
  function embed(host, opts) {
    ensureCss(); shell();
    CTX.app = (opts && opts.app) || CTX.app;
    CTX.base = (opts && typeof opts.base === "string") ? opts.base : CTX.base;
    if (opts && typeof opts.send === "function") CTX.send = opts.send;
    if (opts && opts.tab) CTX.tab = opts.tab;
    CTX.mode = "embed";
    var box = document.getElementById("hub");
    box.classList.remove("on"); box.classList.add("embed");
    if (!(opts && opts.inline)) box.classList.remove("inline");
    box.classList.toggle("inline", !!(opts && opts.inline));
    box.querySelector("#hubClose").style.display = "none";
    box.querySelectorAll(".hub-tab").forEach(function (b) { b.classList.toggle("on", b.dataset.tab === CTX.tab); });
    host.replaceChildren(box);
    if (!CTX.timer) CTX.timer = setInterval(function () { if (!document.hidden) load(); }, 30000);
    if (!CTX.tick) CTX.tick = setInterval(paintClock, 1000);
    load();
    return window.HUB;
  }
  /* 첫 화면에 그대로 붙이는 판 — 높이를 내용에 맞춘다(새벽엔진 메인) */
  function embedInline(host, opts) {
    var o = {};
    for (var k in (opts || {})) o[k] = opts[k];
    o.inline = true;
    return embed(host, o);
  }
  function close() {
    var box = document.getElementById("hub");
    if (box) box.classList.remove("on");
    try { document.documentElement.classList.remove("hub-on"); } catch (e) {}
    document.body.style.overflow = "";
    if (CTX.timer) { clearInterval(CTX.timer); CTX.timer = null; }
  }

  window.HUB = { open: open, embed: embed, embedInline: embedInline, close: close, load: load, setTab: setTab, ctx: CTX };

  /* 상단 버튼(새벽엔진) — 판이 화면에 붙어 있으면 그리로 데려간다(누를 필요 없이 이미 떠 있다) */
  function boot() {
    var b = document.getElementById("cmdRoomBtn");
    if (b) b.addEventListener("click", function () {
      var host = document.getElementById("boardHost");
      var box = document.getElementById("hub");
      if (CTX.mode === "embed" && host && box && host.contains(box)) {
        setTab("cmd");
        var y = host.getBoundingClientRect().top + window.pageYOffset - 64;
        try { window.scrollTo({ top: y < 0 ? 0 : y, behavior: "smooth" }); } catch (e) { window.scrollTo(0, y); }
        return;
      }
      open({ app: "dawn" });
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
