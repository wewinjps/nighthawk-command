/* ============================================================================
   i18n-global.js — 전 세계 다국어 자동 전환 (2026-12-14 대표 지시 #36808)
   "나라 설정을 해서 그 나라에서 접속하면 그 나라 언어로 나올 수 있게끔.
    색뿐만이 아니라 다른 콘텐츠나 그런 걸 다 마찬가지로"

   · 접속 언어 정하는 순서: ① 주소의 ?lang= ② 이 기기 저장값(localStorage nh_lang)
     ③ 브라우저 언어(navigator.languages) ④ 시간대 ⑤ 한국어
   · 바꾸는 것: 페이지 제목·광고 카피·혜택 3줄·가격 표기·「지금 바로 구매하기」 CTA·
     안내 문구·표 머리·FAQ·대가성 고지.  한국어가 아닐 때도 원문은 그대로 남는다
     (번역이 없으면 한국어 원문 — 빈칸·가짜 번역 없음).
   · 우측 상단 국기 드롭다운 · 이 기기 저장(localStorage) · 주소에 ?lang= 반영.
   · 0원 · 라이브러리 없음 · 바깥 요청 없음 · 콘솔 오류 0건.
   · 데이터는 data/i18n-strings.js(문구) · data/i18n-catalog.js(상품) 가 <script> 로 먼저 넣는다.
   ========================================================================== */
(function () {
  "use strict";

  var S = window.NH_I18N_STRINGS || null;      // 문구 사전
  var P = window.NH_I18N_CATALOG || {};        // 상품 사전
  var KEY = "nh_lang";                         // 이 기기 저장 키
  if (!S || !S.langs) { return; }               // 사전이 없으면 아무것도 건드리지 않는다

  var LANGS = S.langs;                          // [{code,hreflang,html,flag,native,og}]
  var CODES = LANGS.map(function (l) { return l.code; });
  /* 페이지가 기본 언어를 달리 둘 수 있다 — 고서 영어판은 <html data-nh-lang-default="en"> (2026-12-22) */
  var PAGE_DEFAULT = (document.documentElement && document.documentElement.getAttribute("data-nh-lang-default")) || S.default || "ko";
  if (CODES.indexOf(PAGE_DEFAULT) < 0) { PAGE_DEFAULT = S.default || "ko"; }
  var state = { lang: PAGE_DEFAULT, auto: true };

  /* ── 언어 판정 ─────────────────────────────────────────────────────────── */
  function normalize(tag) {
    var t = String(tag || "").toLowerCase().replace("_", "-");
    if (!t) { return ""; }
    var base = t.split("-")[0];
    return (S.browserMap && S.browserMap[base]) || "";
  }

  function fromQuery() {
    try {
      var q = new URLSearchParams(location.search).get("lang");
      if (q) {
        var c = String(q).toLowerCase().split("-")[0];
        if (CODES.indexOf(c) >= 0) { return c; }
      }
    } catch (e) {}
    return "";
  }

  function fromStore() {
    try {
      var v = localStorage.getItem(KEY);
      if (v && CODES.indexOf(v) >= 0) { return v; }
      if (v === "auto") { return "auto"; }
    } catch (e) {}
    return "";
  }

  function fromBrowser() {
    var list = (navigator.languages && navigator.languages.length) ? navigator.languages
             : [navigator.language || navigator.userLanguage || ""];
    for (var i = 0; i < list.length; i++) {
      var c = normalize(list[i]);
      if (c) { return c; }
    }
    try {
      var tz = (window.Intl && Intl.DateTimeFormat && Intl.DateTimeFormat().resolvedOptions().timeZone) || "";
      var hint = (S.tzHint || {})[tz];
      if (hint && CODES.indexOf(hint) >= 0) { return hint; }
    } catch (e) {}
    return "";
  }

  function detect() {
    var q = fromQuery();
    if (q) { state.auto = false; return q; }
    var st = fromStore();
    if (st === "auto") { state.auto = true; return fromBrowser() || PAGE_DEFAULT; }
    if (st) { state.auto = false; return st; }
    state.auto = true;
    return fromBrowser() || PAGE_DEFAULT;
  }

  /* ── 문구 ─────────────────────────────────────────────────────────────── */
  function t(key, vars) {
    var row = (S.ui || {})[key];
    var txt = row ? (row[state.lang] || row[PAGE_DEFAULT] || "") : "";
    if (!txt) { return ""; }
    if (vars) {
      txt = txt.replace(/\{(\w+)\}/g, function (m, k) {
        return (vars[k] === undefined || vars[k] === null) ? "" : String(vars[k]);
      });
    }
    return txt;
  }

  function langMeta(code) {
    for (var i = 0; i < LANGS.length; i++) { if (LANGS[i].code === code) { return LANGS[i]; } }
    return LANGS[0];
  }

  /* 가격 표기 — 실제 통화는 그대로 두고 그 나라 표기법으로만 바꾼다 */
  function fmtPrice(raw) {
    var s = String(raw || "").trim();
    if (!s || state.lang === "ko") { return s; }
    var won = s.match(/^([\d,]+)\s*원$/);
    if (won) {
      var n = won[1];
      var dec = n.replace(/,/g, state.lang === "fr" ? " " : ".");
      if (state.lang === "en") { return "₩" + n; }
      if (state.lang === "ja") { return n + "ウォン"; }
      if (state.lang === "zh") { return n + "韩元"; }
      return dec + " KRW";
    }
    var usd = s.match(/^\$\s*([\d,.]+)$/);
    if (usd) {
      var u = usd[1];
      if (state.lang === "es" || state.lang === "de") { return u + " US$"; }
      if (state.lang === "fr") { return u + " $US"; }
      return "$" + u;
    }
    return s;
  }

  /* ── 상품 문구 ─────────────────────────────────────────────────────────── */
  function pdata(slug) {
    var bySlug = P[slug] || {};
    return bySlug[state.lang] || null;      // ko 는 null → 원문 그대로
  }

  function koOutcomes(el) {                  /* 한국어 원문 혜택 줄(되돌릴 때 쓴다) */
    if (!el.__nhKo) {
      el.__nhKo = Array.prototype.map.call(el.querySelectorAll("li"), function (li) {
        return li.textContent.trim();
      });
    }
    return el.__nhKo;
  }

  function remember(el, prop) {              /* 처음 모습을 한 번만 기억 */
    if (el["__nh" + prop] === undefined) {
      el["__nh" + prop] = (prop === "HTML") ? el.innerHTML : el.textContent;
    }
    return el["__nh" + prop];
  }

  function setText(el, txt) {
    if (!el) { return; }
    remember(el, "TXT");
    el.textContent = txt;
  }

  function setHTML(el, html) {
    if (!el) { return; }
    remember(el, "HTML");
    el.innerHTML = html;
  }

  function restore(el, prop) {
    var k = "__nh" + prop;
    if (el && el[k] !== undefined) {
      if (prop === "HTML") { el.innerHTML = el[k]; } else { el.textContent = el[k]; }
    }
  }

  function vars(el) {
    var raw = el.getAttribute("data-vars");
    if (!raw) { return null; }
    try { return JSON.parse(raw); } catch (e) { return null; }
  }

  function stripDot(s) { return String(s || "").replace(/[.。]\s*$/, ""); }

  /* 광고 블록 하나를 현재 언어로 (data-nhad="slug") */
  function applyAd(scope) {
    var slug = scope.getAttribute("data-nhad");
    var d = pdata(slug);
    var store = scope.getAttribute("data-store") || "";
    var priceRaw = scope.getAttribute("data-price") || "";
    var price = fmtPrice(priceRaw);
    var rank = scope.getAttribute("data-rank") || "";

    var sStore = scope.querySelector('[data-slot="ad-store"]');
    var sBadge = scope.querySelector('[data-slot="ad-badge"]');
    var sAfter = scope.querySelector('[data-slot="ad-after"]');
    var sHead = scope.querySelector('[data-slot="ad-head"]');
    var sOuts = scope.querySelector('[data-slot="ad-outs"]');
    var sPrice = scope.querySelector('[data-slot="ad-price"]');
    var sValue = scope.querySelector('[data-slot="ad-value"]');
    var sCta = scope.querySelector('[data-slot="ad-cta"]');
    var sAlt = scope.querySelector('[data-slot="ad-alt-prefix"]');
    var sTrust = scope.querySelector('[data-slot="ad-trust"]');

    var koPrice = priceRaw;
    if (!d) {                              /* 한국어 — 원문 복원 */
      if (sStore) { restore(sStore, "TXT"); }
      if (sBadge) { restore(sBadge, "HTML"); }
      if (sAfter) { restore(sAfter, "TXT"); }
      if (sHead) { restore(sHead, "HTML"); }
      if (sOuts) { restore(sOuts, "HTML"); }
      if (sPrice) { sPrice.textContent = koPrice || sPrice.textContent; }
      if (sValue) { restore(sValue, "TXT"); }
      if (sCta) { restore(sCta, "HTML"); }
      if (sAlt) { restore(sAlt, "TXT"); }
      if (sTrust) { restore(sTrust, "HTML"); }
      return;
    }

    var outs = d.outcomes || [];
    var gain = stripDot(outs[0] || "");
    var pain = stripDot(d.pain || "");

    if (sStore) { setText(sStore, t("ad_store", { store: localeStore(store) })); }
    if (sBadge) {
      if (rank) { setHTML(sBadge, t("ad_lowest", { price: price })); }
      else { setHTML(sBadge, t("ad_instant")); }
    }
    if (sAfter) { setText(sAfter, t("ad_after")); }
    if (sHead && pain && gain) {
      setHTML(sHead, t("ad_head", { pain: pain, title: d.title || "", gain: gain }));
    }
    if (sOuts) {
      var ko = koOutcomes(sOuts);
      setHTML(sOuts, outs.map(function (o, i) {
        return "<li>" + esc(o || ko[i] || "") + "</li>";
      }).slice(0, Math.max(3, outs.length)).join(""));
    }
    if (sPrice) { sPrice.textContent = price; }
    if (sValue && d.value) { setText(sValue, d.value); }
    if (sCta) {
      var isSticky = scope.className && String(scope.className).indexOf("nhad-sticky") >= 0;
      setHTML(sCta, esc(t("ad_cta", { price: price })) + (isSticky ? "" :
        "<small>" + esc(t("ad_cta_sub", { store: localeStore(store) })) + "</small>"));
    }
    if (sAlt) { setText(sAlt, t("ad_alt_prefix")); }
    if (sTrust) {
      setHTML(sTrust, [t("trust_instant"), t("trust_secure", { store: localeStore(store) }), t("trust_refund", { store: localeStore(store) })]
        .map(function (x) { return "<li>" + esc(x) + "</li>"; }).join(""));
    }
  }

  /* 상품 페이지·상품 카드 (data-nh-product="slug") */
  function applyProduct(scope) {
    var slug = scope.getAttribute("data-nh-product");
    var d = pdata(slug);
    var priceRaw = scope.getAttribute("data-price") || "";
    var store = scope.getAttribute("data-store") || "";
    var price = fmtPrice(priceRaw);

    var slots = scope.querySelectorAll("[data-slot]");
    for (var i = 0; i < slots.length; i++) {
      var el = slots[i];
      var slot = el.getAttribute("data-slot");
      if (slot.indexOf("ad-") === 0) { continue; }       /* 광고 블록은 applyAd 가 맡는다 */

      if (!d) {                                        /* 한국어 원문 복원 */
        if (slot === "price") { el.textContent = priceRaw || el.textContent; }
        else if (slot === "outs" || slot === "who" || slot === "faq") { restore(el, "HTML"); }
        else if (slot === "cta") { restore(el, "TXT"); }
        else { restore(el, "TXT"); }
        continue;
      }

      if (slot === "title") { setText(el, d.title || ""); }
      else if (slot === "pain") { setText(el, d.pain || ""); }
      else if (slot === "price") { el.textContent = price; }
      else if (slot === "value") { setText(el, d.value || ""); }
      else if (slot === "store") { setText(el, localeStore(localizeWon(remember(el, "TXT")))); }
      else if (slot === "cta") { setText(el, t("ad_cta", { price: price })); }
      else if (slot === "detail") { setText(el, t("shop_detail")); }
      else if (slot === "outs") {
        setHTML(el, (d.outcomes || []).map(function (o) { return "<li>" + esc(o) + "</li>"; }).join(""));
      }
      else if (slot === "who") {
        setHTML(el, [d.pain].concat((d.outcomes || []).slice(0, 2))
          .map(function (o) { return "<li>" + esc(o || "") + "</li>"; }).join(""));
      }
      else if (slot === "faq") {
        var qa = [
          [t("p_faq_q1"), t("p_faq_a1", { store: localeStore(store) })],
          [t("p_faq_q2"), t("p_faq_a2")],
          [t("p_faq_q3"), t("p_faq_a3", { value: d.value || "" })],
          [t("p_faq_q4"), t("p_faq_a4")]
        ];
        setHTML(el, qa.map(function (p) {
          return "<li><b>" + esc(p[0]) + "</b> " + esc(p[1]) + "</li>";
        }).join(""));
      }
    }
  }

  function esc(s) {
    return String(s === undefined || s === null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  var STORE = { "크티": "ctee.kr", "부크크": "Bookk" };

  function localeStore(text) {
    var t2 = String(text || "");
    if (state.lang === "ko") { return t2; }
    Object.keys(STORE).forEach(function (k) {
      t2 = t2.split(k).join(STORE[k]);
    });
    return t2;
  }

  function trim1(x) { return String(x || "").split(":")[0].trim(); }

  function localizeWon(text) {
    return String(text || "").replace(/([\d,]+)\s*원/g, function (m, n) {
      return fmtPrice(n + "원");
    });
  }

  /* ── 페이지 전체 ───────────────────────────────────────────────────────── */
  function applyTexts() {
    var els = document.querySelectorAll("[data-i18n]");
    var ko = (state.lang === PAGE_DEFAULT);
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      var key = el.getAttribute("data-i18n");
      var attr = el.getAttribute("data-i18n-attr");
      if (attr) {
        var v0 = t(key, vars(el));
        if (v0) {
          attr.split(",").forEach(function (pair) {
            var kv = pair.split(":");
            if (kv.length === 2) { el.setAttribute(kv[0].trim(), kv[1].trim() === "@key" ? key : v0); }
            else if (trim1(pair)) { el.setAttribute(trim1(pair), v0); }
          });
        }
        continue;
      }
      if (ko) {
        if (el.getAttribute("data-i18n-html")) { restore(el, "HTML"); } else { restore(el, "TXT"); }
        continue;
      }
      var v = t(key, vars(el));
      if (!v) { continue; }
      if (el.getAttribute("data-i18n-html")) { setHTML(el, v); } else { setText(el, localizeWon(v)); }
    }

    /* 카테고리·원산지·가격 표기는 사전에서 직접 찾는다(딜 허브 카드) */
    var cats = document.querySelectorAll("[data-nh-cat]");
    for (var c = 0; c < cats.length; c++) {
      var cel = cats[c], ko = (state.lang === PAGE_DEFAULT);
      if (ko) { restore(cel, "TXT"); continue; }
      var map = (S.cats || {})[cel.getAttribute("data-nh-cat")] || {};
      var label = map[state.lang];
      if (label) { setText(cel, label); }
    }
    var orgs = document.querySelectorAll("[data-nh-origin]");
    for (var o = 0; o < orgs.length; o++) {
      var oel = orgs[o], ko2 = (state.lang === PAGE_DEFAULT);
      if (ko2) { restore(oel, "TXT"); continue; }
      var omap = (S.origin || {})[oel.getAttribute("data-nh-origin")] || {};
      var olab = omap[state.lang];
      if (olab) { setText(oel, t("deals_origin", { o: olab })); }
    }
    var prs = document.querySelectorAll("[data-nh-price]");
    for (var q = 0; q < prs.length; q++) {
      var pel = prs[q];
      remember(pel, "TXT");
      pel.textContent = fmtPrice(pel.getAttribute("data-nh-price"));
    }
  }

  function applyHead() {
    var meta = langMeta(state.lang);
    var body = document.body;
    if (!body) { return; }
    var page = body.getAttribute("data-nh-page") || "";
    /* 전체 페이지를 번역하는 화면에서만 <html lang>·제목을 바꿉니다.
       가이드·계산기처럼 구매 블록만 번역되는 페이지는 한국어 문서 그대로 둡니다. */
    if (page) {
      try { document.documentElement.setAttribute("lang", meta.html); } catch (e) {}
      document.documentElement.setAttribute("data-lang", state.lang);
    }
    var bvars = vars(body) || {};
    var title = "";

    if (page === "shop") {
      title = t("shop_title", bvars);
      var h1 = document.querySelector('[data-slot="shop-h1"]');
      var lede = document.querySelector('[data-slot="shop-lede"]');
      if (state.lang !== PAGE_DEFAULT) {
        if (h1 && bvars.n) { setText(h1, t("shop_h1", bvars)); }
        if (lede) { setText(lede, t("shop_lede")); }
      } else {
        if (h1) { restore(h1, "TXT"); }
        if (lede) { restore(lede, "TXT"); }
      }
      var desc = t("shop_meta", bvars);
      var md = document.querySelector('meta[name="description"]');
      if (md && desc) { md.setAttribute("content", desc); }
    } else if (page === "deals") {
      title = t("deals_title");
    } else if (page === "product") {
      var prod = document.querySelector("[data-nh-product]");
      var d = prod ? pdata(prod.getAttribute("data-nh-product")) : null;
      if (d && d.title) {
        title = d.title + " · " + fmtPrice(prod.getAttribute("data-price") || "") + " | MoneyArchiveLab";
        var mp = document.querySelector('meta[name="description"]');
        if (mp && d.pain) { mp.setAttribute("content", stripDot(d.pain) + " " + (d.value || "") + "."); }
      } else {
        var back = document.body.getAttribute("data-ko-title");
        if (back) { title = back; }
      }
    } else {
      var key = body.getAttribute("data-nh-title-key");
      if (key) { title = t(key, bvars); }
    }

    if (!title && body.getAttribute("data-ko-title")) { title = body.getAttribute("data-ko-title"); }
    if (title) { document.title = title; }
  }

  function apply() {
    applyHead();
    applyTexts();
    var ads = document.querySelectorAll("[data-nhad]");
    for (var i = 0; i < ads.length; i++) { applyAd(ads[i]); }
    var prods = document.querySelectorAll("[data-nh-product]");
    for (var j = 0; j < prods.length; j++) { applyProduct(prods[j]); }
    var sw = document.querySelector("#nhLang .nhLang-code");
    if (sw) { sw.textContent = langMeta(state.lang).code.toUpperCase(); }
    var fl = document.querySelector("#nhLang .nhLang-flag");
    if (fl) { fl.textContent = langMeta(state.lang).flag; }
    var menu = document.getElementById("nhLangMenu");
    if (menu) {
      var opts = menu.querySelectorAll("[data-lang]");
      for (var k = 0; k < opts.length; k++) {
        var on = opts[k].getAttribute("data-lang") === (state.auto ? "auto" : state.lang);
        opts[k].setAttribute("aria-selected", on ? "true" : "false");
        opts[k].classList.toggle("is-on", on);
      }
    }
    try {
      document.dispatchEvent(new CustomEvent("nh:lang", { detail: { lang: state.lang, auto: state.auto } }));
    } catch (e) {}
  }

  /* ── 우측 상단 언어 선택 ───────────────────────────────────────────────── */
  var CSS = "" +
    "#nhLang{display:flex;justify-content:flex-end;position:relative;z-index:60;padding:8px 10px 0;font-family:-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Noto Sans KR',sans-serif;line-height:1}" +
    "#nhLang .nhLang-btn{display:flex;align-items:center;gap:5px;background:rgba(255,255,255,.96);border:1px solid #d9dee6;" +
    "border-radius:999px;padding:6px 10px;font-size:12.5px;font-weight:800;color:#12161c;cursor:pointer;box-shadow:0 2px 8px rgba(16,24,40,.10);line-height:1}" +
    "#nhLang .nhLang-btn:hover{border-color:#0f6b4f;color:#0f6b4f}" +
    "#nhLang .nhLang-flag{font-size:14px}" +
    "#nhLang .nhLang-caret{font-size:9px;color:#667085}" +
    "#nhLangMenu{position:absolute;top:100%;right:10px;min-width:196px;max-height:64vh;overflow:auto;background:#fff;border:1px solid #e3e7ee;" +
    "border-radius:12px;box-shadow:0 10px 28px rgba(16,24,40,.16);padding:6px}" +
    "#nhLangMenu[hidden]{display:none}" +
    "#nhLangMenu button{display:flex;align-items:center;gap:8px;width:100%;text-align:left;background:transparent;border:0;border-radius:8px;" +
    "padding:9px 10px;font-size:13.5px;color:#12161c;cursor:pointer;font-family:inherit}" +
    "#nhLangMenu button:hover{background:#f2f6f4}" +
    "#nhLangMenu button.is-on{background:#e7f6ee;font-weight:800;color:#0f6b4f}" +
    "#nhLangMenu .nhLang-note{font-size:11px;color:#8b95a1;padding:6px 10px 4px;border-top:1px solid #eef1f5;margin-top:4px}" +
    "@media (max-width:430px){#nhLang .nhLang-btn{padding:5px 8px;font-size:12px}#nhLang{padding:6px 8px 0}}";

  function buildSwitcher() {
    if (document.getElementById("nhLang")) { return; }
    if (document.body.getAttribute("data-nh-noswitch") === "1") { return; }   /* 앱처럼 자체 설정 안에 언어를 두는 화면 */
    var style = document.createElement("style");
    style.textContent = CSS;
    document.head.appendChild(style);

    var wrap = document.createElement("div");
    wrap.id = "nhLang";
    wrap.setAttribute("role", "navigation");
    wrap.setAttribute("aria-label", t("lang_aria") || "Language");

    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "nhLang-btn";
    btn.setAttribute("aria-haspopup", "listbox");
    btn.setAttribute("aria-expanded", "false");
    btn.setAttribute("aria-label", t("lang_aria") || "Language");
    btn.innerHTML = '<span class="nhLang-flag">' + langMeta(state.lang).flag + "</span>" +
      '<span class="nhLang-code">' + state.lang.toUpperCase() + "</span>" +
      '<span class="nhLang-caret">▾</span>';

    var menu = document.createElement("div");
    menu.id = "nhLangMenu";
    menu.setAttribute("role", "listbox");
    menu.hidden = true;

    var auto = document.createElement("button");
    auto.type = "button";
    auto.setAttribute("role", "option");
    auto.setAttribute("data-lang", "auto");
    auto.innerHTML = '<span>🌐</span><span>' + esc(t("lang_auto")) + "</span>";
    menu.appendChild(auto);

    LANGS.forEach(function (l) {
      var b = document.createElement("button");
      b.type = "button";
      b.setAttribute("role", "option");
      b.setAttribute("data-lang", l.code);
      b.innerHTML = '<span>' + l.flag + "</span><span>" + esc(l.native) + "</span>";
      menu.appendChild(b);
    });

    var note = document.createElement("div");
    note.className = "nhLang-note";
    note.textContent = t("lang_note") || "";
    menu.appendChild(note);

    btn.addEventListener("click", function (ev) {
      ev.stopPropagation();
      menu.hidden = !menu.hidden;
      btn.setAttribute("aria-expanded", menu.hidden ? "false" : "true");
    });
    menu.addEventListener("click", function (ev) {
      var b = ev.target.closest ? ev.target.closest("[data-lang]") : null;
      if (!b) { return; }
      setLang(b.getAttribute("data-lang"));
      menu.hidden = true;
      btn.setAttribute("aria-expanded", "false");
    });
    document.addEventListener("click", function () { menu.hidden = true; });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") { menu.hidden = true; }
    });

    wrap.appendChild(btn);
    wrap.appendChild(menu);
    if (document.body.firstChild) { document.body.insertBefore(wrap, document.body.firstChild); }
    else { document.body.appendChild(wrap); }
  }

  function updateUrl(code) {
    try {
      var u = new URL(location.href);
      if (!code || code === PAGE_DEFAULT) { u.searchParams.delete("lang"); }
      else { u.searchParams.set("lang", code); }
      var next = u.pathname + (u.search || "") + (u.hash || "");
      history.replaceState(null, "", next);
    } catch (e) {}
  }

  function setLang(code) {
    if (code === "auto") {
      state.auto = true;
      try { localStorage.setItem(KEY, "auto"); } catch (e) {}
      state.lang = fromBrowser() || PAGE_DEFAULT;
      updateUrl(state.lang);
    } else {
      if (CODES.indexOf(code) < 0) { return; }
      state.auto = false;
      state.lang = code;
      try { localStorage.setItem(KEY, code); } catch (e) {}
      updateUrl(code);
    }
    apply();
  }

  /* ── 시작 ─────────────────────────────────────────────────────────────── */
  function boot() {
    state.lang = detect();
    if (!state.auto) { updateUrl(state.lang); }
    buildSwitcher();
    apply();
  }

  window.NH_I18N = {
    get lang() { return state.lang; },
    get auto() { return state.auto; },
    langs: LANGS,
    t: t,
    fmtPrice: fmtPrice,
    setLang: setLang,
    apply: apply,
    detect: detect
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
