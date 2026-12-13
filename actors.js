/* 🥒🤖🦅 담당 주체 — 모든 완료·진행·대기 줄에 '누가 지금 돌리는지 / 누가 마무리 지었는지'를 배지로 붙인다.
   규칙(2026-12-12 대표 지시 #30948):
     · 🦅 새벽 = GitHub Actions 무인 실행·생성·라이브 배포(웹툴·가이드·POP·점검·브리핑)
     · 🤖 믿음   = 기획·검수(심사 공략·전환 카피·가격 설계 · 품질 80점 미만 탈락)
     · 🥒 피클   = 외부 로그인·게시·제출·최종 마무리
   데이터에 actor / made_by 가 있으면 그대로 쓰고, 없으면 kind·bundle·category 로만 추정한다(지어내지 않음). */
(function () {
  "use strict";

  var DEF = {
    pickle: { key: "pickle", label: "피클", emoji: "🥒", cls: "a-pickle" },
    captain: { key: "captain", label: "믿음", emoji: "🤖", cls: "a-captain" },
    night: { key: "night", label: "새벽", emoji: "🦅", cls: "a-night" }
  };
  var ORDER = ["pickle", "captain", "night"];

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* '피클' '믿음AI' '새벽' 'night' … 를 세 키로 정규화 */
  function norm(v) {
    var s = String(v == null ? "" : v).trim().toLowerCase();
    if (!s) return "";
    if (s.indexOf("피클") >= 0 || s === "pickle" || s === "main") return "pickle";
    if (s.indexOf("캡틴") >= 0 || s.indexOf("믿음") >= 0 || s === "captain" || s === "capin" || s === "cap") return "captain";
    if (s.indexOf("나이트") >= 0 || s.indexOf("새벽") >= 0 || s === "night" || s === "nighthawk" || s === "auto") return "night";
    return "";
  }

  /* 믿음이 기획·검수하는 묶음 — 공모전 심사 공략·전환 카피·가격/상품 설계 */
  var PLAN_CATS = { contest: 1, content: 1, storefront: 1 };

  function inferActor(item) {
    var kind = String((item && item.kind) || "");
    var bundle = String((item && (item.bundle || item.track || item.category)) || "");
    if (/믿음/.test(bundle)) return "captain";
    if (kind === "자동" || /라이브 발행|무인 회차|무인 점검/.test(bundle)) return "night";
    return "pickle";
  }

  function inferMade(item) {
    var kind = String((item && item.kind) || "");
    var bundle = String((item && (item.bundle || item.track)) || "");
    var cat = String((item && item.category) || "");
    if (kind === "자동") return "night";
    if (/믿음/.test(bundle)) return "captain";
    if (PLAN_CATS[cat]) return "captain";
    return "night";
  }

  function of(item) {
    var k = norm(item && item.actor);
    return k || inferActor(item || {});
  }
  function madeOf(item) {
    var k = norm(item && (item.made_by || item.madeBy));
    return k || inferMade(item || {});
  }
  function meta(key) { return DEF[key] || DEF.night; }

  /* 작은 배지 — opts: {made:true(제작 표기), xs:true(좁은 줄), title:'…'} */
  function badge(key, opts) {
    var m = meta(norm(key) || key);
    opts = opts || {};
    var cls = "actor " + m.cls + (opts.made ? " a-made" : "") + (opts.xs ? " xs" : "");
    var text = opts.made ? (m.emoji + " 제작") : (m.emoji + " " + m.label);
    var title = opts.title || (m.label + (opts.made ? " 제작" : " 담당"));
    return '<span class="' + cls + '" title="' + esc(title) + '">' + esc(text) + "</span>";
  }
  /* 아이콘만 — 표(table)처럼 폭이 좁은 곳 */
  function icon(key, opts) {
    var m = meta(norm(key) || key);
    opts = opts || {};
    return '<span class="actor-ico ' + m.cls + '" title="' + esc(opts.title || m.label) + '" aria-label="' + esc(m.label) + '">' + m.emoji + "</span>";
  }
  function label(key) {
    var m = meta(norm(key) || key);
    return m.emoji + " " + m.label;
  }
  /* 제작자 ≠ 마무리 담당이면 둘 다, 같으면 하나 */
  function pair(item, opts) {
    var a = of(item), b = madeOf(item);
    var html = badge(a, opts || {});
    if (b !== a) html = badge(b, Object.assign({}, opts, { made: true })) + html;
    return html;
  }

  window.NH_ACTOR = {
    KEYS: ORDER, DEF: DEF,
    norm: norm, of: of, madeOf: madeOf, infer: inferActor, inferMade: inferMade,
    badge: badge, icon: icon, pair: pair, label: label, esc: esc
  };
})();
