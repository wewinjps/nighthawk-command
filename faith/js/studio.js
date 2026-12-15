/* 믿음 AI — 상용화 앱 화면 (1 채팅 · 2 자동화 설정 · 3 관제·지시·가동·결과)
 *
 * 원칙
 *  · 첨부 파일 원본은 기기를 떠나지 않는다. AI 로는 텍스트 내용과, 기기에서 직접 계산한
 *    이미지·동영상 특성만 보낸다. (현재 게이트웨이는 이미지 픽셀을 전달하지 않으므로
 *    그 사실을 숨기지 않고 답변에 밝히도록 시스템 지시에 넣는다 — config.chat.vision)
 *  · 크레딧·체험 잠금은 기존 js/credits.js 와 같은 규칙을 쓴다(1회 = 1크레딧).
 *  · 모든 실행은 js/jobs.js 에 쌓여 「관제」의 오늘/전체 기록으로 남는다.
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var I = global.CPT_I18N;
  var CR = global.CPT_CREDITS;
  var API = global.CPT_API;
  var MD = global.CPT_MD;
  var JOBS = global.CPT_JOBS;

  var t = function (k, v) { return I && I.t ? I.t(k, v) : k; };
  var $ = function (id) { return document.getElementById(id); };

  var CH = C.chat || {};
  var MAX_FILES = CH.maxFiles || 5;
  var MAX_MB = CH.maxFileMB || 25;
  var MAX_TEXT = CH.maxTextChars || 12000;

  var DEFAULTS = {
    mode: "fast",
    length: "normal",
    lang: "auto",
    title: true,
    cite: false,
    browser: true,
    shot: true,
    out: "copy",
    stamp: true,
    filename: "faith-ai",
    schedOn: false,
    schedTime: "09:00",
    schedInstr: "",
    schedLast: "",
    queueAuto: false,
    notify: true,
    sound: false
  };

  var state = {
    tab: "chat",
    msgs: [],
    atts: [],
    running: false,
    ctrl: null,
    opsFilter: "today",
    opsKind: "",
    detail: null,
    engine: "",
    schedTimer: null,
    queueBusy: false
  };

  /* ══ 공통 ═══════════════════════════════════════════════ */
  var toastTimer = null;
  function toast(msg, kind) {
    var el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.className = "toast show" + (kind ? " " + kind : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.className = "toast"; }, 4200);
  }

  function esc(s) { return MD ? MD.esc(s) : String(s == null ? "" : s); }

  function adminOn() { return !!(global.CPT_ADMIN && global.CPT_ADMIN.active()); }

  function creditsUI() {
    if (global.CPT_APP && global.CPT_APP.paintCredits) global.CPT_APP.paintCredits();
    if (global.CPT_APP && global.CPT_APP.paintTrial) global.CPT_APP.paintTrial();
  }

  function lockedNow() { return !adminOn() && !CR.unlimited() && CR.leftRuns() <= 0; }

  function openLock() {
    var m = $("lockModal");
    if (m) { m.hidden = false; m.classList.add("open"); }
  }

  function kb(n) {
    if (!n) return "0";
    if (n < 1024) return n + "B";
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + "KB";
    return (n / 1024 / 1024).toFixed(1) + "MB";
  }

  function pct(x) { return Math.round(x * 100) + "%"; }

  /* ══ 설정 ══════════════════════════════════════════════ */
  var K_AUTO = (C.storage && C.storage.auto) || "fth.auto.v1";

  function loadSettings() {
    var s = {};
    try { s = JSON.parse(localStorage.getItem(K_AUTO) || "null") || {}; } catch (e) { s = {}; }
    var out = {};
    Object.keys(DEFAULTS).forEach(function (k) {
      out[k] = (s[k] === undefined || s[k] === null) ? DEFAULTS[k] : s[k];
    });
    return out;
  }

  function saveSettings(patch) {
    state.settings = Object.assign({}, state.settings, patch || {});
    try { localStorage.setItem(K_AUTO, JSON.stringify(state.settings)); } catch (e) {}
    return state.settings;
  }

  /* ══ 창 전환 — ① 채팅 ② 지시 ③ 관제 (js/screens.js) ══ */
  function setTab(name, opts) {
    if (["chat", "auto", "ops"].indexOf(name) < 0) name = "chat";
    state.tab = name;
    if (global.CPT_SCREENS) {
      global.CPT_SCREENS.go(name, { focus: !!(opts && opts.focus), instant: true });
    } else {
      Array.prototype.forEach.call(document.querySelectorAll(".app-tab"), function (b) {
        var on = b.getAttribute("data-tab") === name;
        b.classList.toggle("on", on);
        b.setAttribute("aria-selected", on ? "true" : "false");
      });
    }
    if (name === "ops") { paintOps(); if (!state.engine) pingEngine(); }
    if (name === "auto") paintAuto();
    if (name === "chat" && opts && opts.focus) {
      var ta = $("chatInput");
      if (ta && !lockedNow()) { try { ta.focus(); } catch (e) {} }
    }
  }

  /* 프리셋 · 템플릿이 채팅창을 채우고 그 창으로 데려간다 */
  function fill(text) {
    setTab("chat");
    var ta = $("chatInput");
    if (!ta) return;
    ta.value = String(text || "");
    autoGrow();
    try { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); } catch (e) {}
    var log = $("chatLog");
    if (log) log.scrollTop = log.scrollHeight;
  }

  /* ══ 채팅 ══════════════════════════════════════════════ */
  function user() {
    try { return JSON.parse(localStorage.getItem((C.storage && C.storage.user) || "fth.user.v1") || "null"); } catch (e) { return null; }
  }

  function greetText() {
    var u = user();
    if (u && u.nick) return t("chatGreet", { n: u.nick });
    return t("chatIntro");
  }

  function emptyBlock() {
    var sug = [
      { icon: "📊", key: 0 },
      { icon: "✍️", key: 1 },
      { icon: "🌐", key: 2 },
      { icon: "📑", key: 5 }
    ];
    var tpl = (I && I.templates) || [];
    var u = user();
    var title = (u && u.nick) ? greetText() : t("chatEmptyTitle");
    var html = '<div class="chat-empty">' +
      '<div class="chat-empty-mark"><img src="icons/mark-256.png" width="56" height="56" alt="" aria-hidden="true"></div>' +
      '<b class="chat-empty-title">' + esc(title) + "</b>" +
      '<p class="chat-empty-body">' + esc(t("chatEmptyBody")) + "</p>" +
      '<p class="chat-sug-title">' + esc(t("chatSuggest")) + "</p>" +
      '<div class="chat-sugs">';
    sug.forEach(function (s) {
      var tp = tpl[s.key];
      if (!tp) return;
      var loc = tp[I.lang] || tp.en;
      html += '<button class="chat-sug" type="button" data-sug="' + s.key + '">' +
        '<span aria-hidden="true">' + tp.icon + "</span>" + esc(loc.label) + "</button>";
    });
    html += "</div></div>";
    return html;
  }

  function attChip(a) {
    if (a.kind === "image") {
      return '<figure class="att att-img">' +
        (a.thumb ? '<img src="' + a.thumb + '" alt="' + esc(a.name) + '">' : '<span class="att-ph">🖼</span>') +
        '<figcaption>' + esc(a.name) + " · " + kb(a.size) + (a.w ? " · " + a.w + "×" + a.h : "") + "</figcaption></figure>";
    }
    if (a.kind === "video") {
      return '<figure class="att att-vid">' +
        (a.thumb ? '<img src="' + a.thumb + '" alt="' + esc(a.name) + '">' : '<span class="att-ph">🎬</span>') +
        '<figcaption>' + esc(a.name) + " · " + kb(a.size) +
        (a.dur ? " · " + a.dur.toFixed(1) + "s" : "") + (a.w ? " · " + a.w + "×" + a.h : "") + "</figcaption></figure>";
    }
    return '<span class="att att-file"><span aria-hidden="true">📄</span>' + esc(a.name) + " · " + kb(a.size) + "</span>";
  }

  /* ── 자리표시(미완성 값) 점검 ─────────────────────────────
   * 2026-12-15 검증: "[가게 주소 입력]", "총 00페이지" 같은 빈칸이 그대로 나왔다.
   * 프롬프트로 먼저 막고, 그래도 남으면 답변 아래에 "확인이 필요한 값"으로 분명히 알린다.
   */
  var PH_PATTERNS = [
    /\[[^\]\n()]{1,20}(?:입력|기재|작성|주소|지역|상호|메뉴|가격|영업|연락|날짜|시간|이름)[^\]\n()]{0,12}\]/g,
    /\[(?:지역명|가게 ?이름|가게 ?주소|주소|전화번호|상호명|날짜|시간)\]/g,
    /총\s*0+\s*(?:페이지|쪽|p)\b/gi,
    /\b0{2,}\s*(?:원|개|건|명|페이지|쪽)\b/g,
    /\bXX+\b/g,
    /ㅇㅇ+/g
  ];

  function placeholders(text) {
    var s = String(text || ""), found = [], seen = {};
    PH_PATTERNS.forEach(function (re) {
      var m;
      re.lastIndex = 0;
      while ((m = re.exec(s))) {
        var v = String(m[0]).trim();
        if (!v || seen[v]) continue;
        seen[v] = 1;
        found.push(v);
        if (found.length >= 8) break;
      }
    });
    return found;
  }

  function bubble(m) {
    if (m.role === "user") {
      return '<div class="msg me" data-id="' + m.id + '">' +
        '<div class="bubble">' +
        (m.text ? '<div class="bubble-text">' + esc(m.text).replace(/\n/g, "<br>") + "</div>" : "") +
        (m.atts && m.atts.length ? '<div class="bubble-atts">' + m.atts.map(attChip).join("") + "</div>" : "") +
        "</div></div>";
    }
    var body = "";
    if (m.thinking) {
      body = '<div class="thinking"><i></i><i></i><i></i><span>' + esc(m.stage || t("chatThinking")) + "</span></div>";
    } else if (m.error) {
      body = '<p class="bubble-err">' + esc(m.error) + "</p>";
    } else {
      var taskHtml = m.task ? '<div class="bt-data chat-bt">' + global.CPT_BROWSER.dataHtml(m.task) + "</div>" : "";
      var shots = "";
      if (m.task && m.task.screenshots && m.task.screenshots.length) {
        var base = global.CPT_BROWSER.base;
        shots = '<div class="chat-shots">' + m.task.screenshots.slice(0, 3).map(function (s) {
          return '<a href="' + esc(base + s.url) + '" target="_blank" rel="noopener">' +
            '<img loading="lazy" src="' + esc(base + s.url) + '" alt="' + esc(s.name) + '">' +
            "<span>" + esc(s.name) + "</span></a>";
        }).join("") + "</div>";
      }
      var warn = (m.warn || "").trim();
      body = '<div class="bubble-md">' + MD.render(m.text || "") + "</div>" + taskHtml + shots +
        (warn ? '<p class="bubble-warn">' + esc(warn).replace(/\n/g, "<br>") + "</p>" : "") +
        '<div class="bubble-meta">' + esc(m.meta || "") + "</div>" +
        (global.CPT_DELIVER ? global.CPT_DELIVER.artifactBar(m) : "") +
        (m.offer ? '<div class="bubble-offer"><button type="button" data-webrun="' + m.id + '">' +
          esc(t("chatWebOfferBtn")) + "</button><span>" + esc(t("chatWebOffer")) + "</span></div>" : "") +
        '<div class="bubble-acts">' +
        (m.task ? '<button type="button" data-act="tab" data-mid="' + m.id + '">' + esc(t("chatWebOpen")) + "</button>" : "") +
        '<button type="button" data-act="copy" data-mid="' + m.id + '">' + esc(t("copy")) + "</button>" +
        '<button type="button" data-act="md" data-mid="' + m.id + '">' + esc(t("autoOutMd")) + "</button>" +
        '<button type="button" data-act="txt" data-mid="' + m.id + '">' + esc(t("autoOutTxt")) + "</button>" +
        '<button type="button" data-act="pdf" data-mid="' + m.id + '">' + esc(t("autoOutPdf")) + "</button>" +
        "</div>";
    }
    return '<div class="msg ai" data-id="' + m.id + '">' +
      '<div class="who"><img src="icons/mark-256.png" width="20" height="20" alt="" aria-hidden="true"><b>' +
      esc(t("chatLabelAi")) + "</b></div>" +
      '<div class="bubble' + (m.error ? " bad" : "") + '">' + body + "</div></div>";
  }

  function paintChat() {
    var log = $("chatLog");
    if (!log) return;
    if (!state.msgs.length) {
      /* 피클처럼 비어 있고 깔끔한 첫 화면 — 인사는 빈 화면 안에 한 번만 */
      log.innerHTML = emptyBlock();
      bindSugs();
      return;
    }
    log.innerHTML = state.msgs.map(bubble).join("");
    bindBubbleActs();
    log.scrollTop = log.scrollHeight;
  }

  function bindSugs() {
    Array.prototype.forEach.call(document.querySelectorAll("#chatLog [data-sug]"), function (b) {
      b.addEventListener("click", function () {
        var tp = (I.templates || [])[Number(b.getAttribute("data-sug"))];
        if (!tp) return;
        var loc = tp[I.lang] || tp.en;
        var ta = $("chatInput");
        if (ta) { ta.value = loc.prompt; autoGrow(); ta.focus(); }
      });
    });
  }

  function bindBubbleActs() {
    Array.prototype.forEach.call(document.querySelectorAll("#chatLog [data-act]"), function (b) {
      b.addEventListener("click", function () {
        var m = state.msgs.filter(function (x) { return x.id === b.getAttribute("data-mid"); })[0];
        if (!m) return;
        var act = b.getAttribute("data-act");
        var out = m.doc || m.text || "";
        if (act === "copy") copyText(out);
        else if (act === "md") download(out, "md", "text/markdown;charset=utf-8");
        else if (act === "txt") download(out, "txt", "text/plain;charset=utf-8");
        else if (act === "pdf") {
          if (global.CPT_DELIVER) global.CPT_DELIVER.pdf(out, { title: global.CPT_DELIVER.docTitle(out) });
          else printText(out);
        } else if (act === "tab") {
          setTab("auto");
          var sec = $("browser");
          if (sec) sec.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      });
    });
    /* HTML 산출물 버튼(파일·미리보기·공유·PDF) */
    if (global.CPT_DELIVER) global.CPT_DELIVER.bindArtifactBar($("chatLog"), function (id) {
      return state.msgs.filter(function (x) { return x.id === id; })[0] || null;
    });
    /* "브라우저로 실행할까요?" 제안 */
    Array.prototype.forEach.call(document.querySelectorAll("#chatLog [data-webrun]"), function (b) {
      b.addEventListener("click", function () {
        var m = state.msgs.filter(function (x) { return x.id === b.getAttribute("data-webrun"); })[0];
        if (!m || !m.offer) return;
        var o = m.offer;
        m.offer = null;
        if ($("chatInput")) $("chatInput").value = o.goal || o.url;
        paintChat();
        var ta = $("chatInput");
        if (ta) { ta.value = o.goal || o.url; }
        send();
      });
    });
  }

  function copyText(text) {
    var done = function () { toast(t("copied"), "ok"); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function () { fallbackCopy(text); });
    } else fallbackCopy(text);
  }

  function fallbackCopy(text) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.top = "-1000px";
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand("copy");
      ta.remove();
      toast(ok ? t("copied") : t("copiedFallback"), ok ? "ok" : "warn");
    } catch (e) { toast(t("copiedFallback"), "warn"); }
  }

  function stamp() {
    var d = new Date(), p = function (n) { return ("0" + n).slice(-2); };
    return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + "-" + p(d.getHours()) + p(d.getMinutes());
  }

  function fileName(ext) {
    var s = state.settings || DEFAULTS;
    var base = String(s.filename || "faith-ai").replace(/[^\w\uac00-\ud7a3.-]+/g, "-").slice(0, 40) || "faith-ai";
    return base + (s.stamp ? "-" + stamp() : "") + "." + ext;
  }

  function download(text, ext, mime) {
    var blob = new Blob([text], { type: mime });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = fileName(ext);
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
    toast(t("toastSaved"), "ok");
  }

  function printText(text) {
    var w = window.open("", "_blank");
    if (!w) { toast(t("toastPrint"), "info"); return; }
    w.document.write('<!doctype html><meta charset="utf-8"><title>' + esc(fileName("pdf")) + "</title>" +
      '<style>body{font-family:-apple-system,"Noto Sans KR",sans-serif;line-height:1.7;padding:28px;max-width:780px;margin:auto;color:#111}' +
      'pre{white-space:pre-wrap;background:#f4f6fa;padding:10px;border-radius:8px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:6px}</style>' +
      "<pre>" + esc(text) + "</pre>");
    w.document.close();
    setTimeout(function () { try { w.focus(); w.print(); } catch (e) {} }, 350);
  }

  /* ── 첨부 읽기 ─────────────────────────────────────── */
  function thumbFrom(img, max) {
    try {
      var r = Math.min(1, max / Math.max(img.naturalWidth || img.width, img.naturalHeight || img.height));
      var c = document.createElement("canvas");
      c.width = Math.max(1, Math.round((img.naturalWidth || img.width) * r));
      c.height = Math.max(1, Math.round((img.naturalHeight || img.height) * r));
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      return c.toDataURL("image/jpeg", 0.72);
    } catch (e) { return ""; }
  }

  function hexOf(r, g, b) {
    var h = function (n) { return ("0" + Math.min(255, Math.max(0, n)).toString(16)).slice(-2); };
    return "#" + h(r) + h(g) + h(b);
  }

  /* 기기에서 직접 계산하는 이미지 특성 — 픽셀을 볼 수 없는 엔진에도 전달할 수 있는 사실값 */
  function featuresFromCanvas(canvas) {
    try {
      var ctx = canvas.getContext("2d");
      var w = canvas.width, h = canvas.height;
      var data = ctx.getImageData(0, 0, w, h).data;
      var buckets = {}, total = 0, sumL = 0, light = 0, dark = 0, sat = 0;
      for (var i = 0; i < data.length; i += 4) {
        var r = data[i], g = data[i + 1], b = data[i + 2];
        var mx = Math.max(r, g, b), mn = Math.min(r, g, b);
        var l = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
        sumL += l; total++;
        if (l > 0.85) light++;
        if (l < 0.12) dark++;
        sat += mx ? (mx - mn) / mx : 0;
        var key = (r >> 5) + "," + (g >> 5) + "," + (b >> 5);
        if (!buckets[key]) buckets[key] = { n: 0, r: 0, g: 0, b: 0 };
        var bk = buckets[key];
        bk.n++; bk.r += r; bk.g += g; bk.b += b;
      }
      var top = Object.keys(buckets).map(function (k) {
        var b2 = buckets[k];
        return { n: b2.n, hex: hexOf(Math.round(b2.r / b2.n), Math.round(b2.g / b2.n), Math.round(b2.b / b2.n)) };
      }).sort(function (a, b) { return b.n - a.n; }).slice(0, 3);
      return {
        colors: top.map(function (c) { return c.hex + " " + pct(c.n / total); }).join(", "),
        brightness: (sumL / total).toFixed(2),
        light: pct(light / total),
        dark: pct(dark / total),
        saturation: pct(sat / total)
      };
    } catch (e) { return null; }
  }

  function fmtFeatures(f) {
    if (!f) return "";
    return "dominant colors " + f.colors + "; mean brightness " + f.brightness +
      "; light-pixel ratio " + f.light + "; dark-pixel ratio " + f.dark + "; mean saturation " + f.saturation;
  }

  function readImage(file) {
    return new Promise(function (resolve) {
      var url = URL.createObjectURL(file);
      var img = new Image();
      img.onload = function () {
        var thumb = thumbFrom(img, 320);
        var c = document.createElement("canvas");
        c.width = 64; c.height = 64;
        try { c.getContext("2d").drawImage(img, 0, 0, 64, 64); } catch (e) {}
        var f = featuresFromCanvas(c);
        URL.revokeObjectURL(url);
        resolve({
          kind: "image", name: file.name, size: file.size, type: file.type,
          thumb: thumb, w: img.naturalWidth, h: img.naturalHeight, features: f
        });
      };
      img.onerror = function () {
        URL.revokeObjectURL(url);
        resolve({ kind: "image", name: file.name, size: file.size, type: file.type, thumb: "", features: null, undecodable: true });
      };
      img.src = url;
    });
  }

  function readVideo(file) {
    return new Promise(function (resolve) {
      var url = URL.createObjectURL(file);
      var v = document.createElement("video");
      v.preload = "metadata";
      v.muted = true;
      v.playsInline = true;
      var settled = false;
      function finish(extra) {
        if (settled) return;
        settled = true;
        URL.revokeObjectURL(url);
        resolve(Object.assign({
          kind: "video", name: file.name, size: file.size, type: file.type,
          dur: v.duration || 0, w: v.videoWidth || 0, h: v.videoHeight || 0,
          thumb: "", features: null
        }, extra || {}));
      }
      v.onloadedmetadata = function () {
        try { v.currentTime = Math.min(0.2, (v.duration || 1) * 0.1); } catch (e) { finish(); }
        var grab = function () {
          var thumb = "", f = null;
          try {
            var c = document.createElement("canvas");
            c.width = 320;
            c.height = Math.max(1, Math.round(320 * (v.videoHeight || 9) / (v.videoWidth || 16)));
            c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
            thumb = c.toDataURL("image/jpeg", 0.7);
            var s = document.createElement("canvas");
            s.width = 64; s.height = 64;
            s.getContext("2d").drawImage(v, 0, 0, 64, 64);
            f = featuresFromCanvas(s);
          } catch (e) {}
          finish({ thumb: thumb, features: f });
        };
        v.onseeked = grab;
        setTimeout(grab, 1500);
      };
      v.onerror = function () { finish({ undecodable: true }); };
      v.src = url;
    });
  }

  function readText(file) {
    return new Promise(function (resolve) {
      var fr = new FileReader();
      fr.onload = function () {
        var txt = String(fr.result || "");
        var binary = txt.indexOf("\u0000") >= 0;
        if (binary) return resolve({ kind: "other", name: file.name, size: file.size, type: file.type, binary: true });
        resolve({
          kind: "text", name: file.name, size: file.size, type: file.type,
          text: txt.slice(0, MAX_TEXT), truncated: txt.length > MAX_TEXT, chars: txt.length
        });
      };
      fr.onerror = function () { resolve({ kind: "other", name: file.name, size: file.size, type: file.type }); };
      fr.readAsText(file.slice(0, Math.min(file.size, MAX_TEXT * 4)));
    });
  }

  function readFile(file, expect) {
    if (expect === "image" || /^image\//.test(file.type)) return readImage(file);
    if (expect === "video" || /^video\//.test(file.type)) return readVideo(file);
    if (/^text\//.test(file.type) || /\.(txt|md|csv|json|log|html?|js|mjs|ts|py|css|ya?ml|sql|srt|vtt|xml|ini|cfg)$/i.test(file.name)) {
      return readText(file);
    }
    return Promise.resolve({ kind: "other", name: file.name, size: file.size, type: file.type });
  }

  function addFiles(fileList, expect) {
    var files = Array.prototype.slice.call(fileList || []);
    if (!files.length) return;
    if (state.atts.length + files.length > MAX_FILES) {
      toast(t("chatAttachMax", { n: MAX_FILES }), "warn");
      files = files.slice(0, Math.max(0, MAX_FILES - state.atts.length));
    }
    var jobs = [];
    files.forEach(function (f) {
      if (f.size > MAX_MB * 1024 * 1024) { toast(t("chatAttachBig", { n: MAX_MB }), "warn"); return; }
      jobs.push(readFile(f, expect));
    });
    if (!jobs.length) return;
    Promise.all(jobs).then(function (list) {
      list.forEach(function (a) { if (a) state.atts.push(a); });
      paintTray();
      var txt = list.filter(function (a) { return a.kind === "text"; })[0];
      if (txt) toast(t("chatFileRead", { n: txt.text.length }), "ok");
      var meta = list.filter(function (a) { return a.kind === "other"; })[0];
      if (meta) toast(t("chatFileMeta", { t: (meta.type || "?").split("/").pop() }), "info");
    });
  }

  function paintTray() {
    var tray = $("chatTray");
    if (!tray) return;
    if (!state.atts.length) { tray.hidden = true; tray.innerHTML = ""; return; }
    tray.hidden = false;
    tray.innerHTML = state.atts.map(function (a, i) {
      var inner = a.kind === "image" || a.kind === "video"
        ? (a.thumb ? '<img src="' + a.thumb + '" alt="">' : '<span class="tray-ph">' + (a.kind === "image" ? "🖼" : "🎬") + "</span>")
        : '<span class="tray-ph">📄</span>';
      return '<span class="tray-item" data-i="' + i + '">' + inner +
        '<em>' + esc(a.name.length > 18 ? a.name.slice(0, 16) + "…" : a.name) + "</em>" +
        '<button type="button" class="tray-x" data-remove="' + i + '" aria-label="remove">✕</button></span>';
    }).join("");
    Array.prototype.forEach.call(tray.querySelectorAll("[data-remove]"), function (b) {
      b.addEventListener("click", function () {
        state.atts.splice(Number(b.getAttribute("data-remove")), 1);
        paintTray();
      });
    });
  }

  /* ── 프롬프트 조립 ─────────────────────────────────── */
  var LANG_NAME = { ko: "Korean", en: "English", ja: "Japanese", zh: "Chinese", es: "Spanish", fr: "French", de: "German" };

  function systemExtra() {
    var s = state.settings || DEFAULTS;
    var lines = [];
    if (s.lang && s.lang !== "auto" && LANG_NAME[s.lang]) lines.push("Answer in " + LANG_NAME[s.lang] + ".");
    if (s.length === "short") lines.push("Keep it short: at most 180 words unless the user asks for more.");
    if (s.length === "detailed") lines.push("Be thorough: include assumptions, steps and a short checklist.");
    if (s.title) lines.push("Begin with one short heading line (# Title) that names the deliverable.");
    if (s.cite) lines.push("Mark anything you are not certain about explicitly as 'needs checking' rather than guessing.");
    if (state.atts.some(function (a) { return a.kind === "image" || a.kind === "video"; }) && !(CH.vision)) {
      lines.push("The attached image/video pixels are NOT visible to you. Work only from the file name, size and the device-computed features given in the message, and state that limitation plainly if the user asks about visual content.");
    }
    return lines.join(" ");
  }

  function attachBlock(atts) {
    if (!atts.length) return "";
    var out = ["[Attachments — read on the user's device. The original files never left the device.]"];
    atts.forEach(function (a, i) {
      var head = "[" + (i + 1) + "] type=" + a.kind + ' name="' + a.name + '" size=' + kb(a.size);
      if (a.kind === "image") {
        head += " dimensions=" + (a.w || "?") + "x" + (a.h || "?");
        out.push(head);
        if (a.features) out.push("    device-computed features: " + fmtFeatures(a.features));
        if (a.undecodable) out.push("    note: the image could not be decoded on this device.");
        out.push("    note: pixel content is not visible to the AI engine; only the values above are available.");
      } else if (a.kind === "video") {
        head += " duration=" + (a.dur ? a.dur.toFixed(1) + "s" : "?") + " dimensions=" + (a.w || "?") + "x" + (a.h || "?");
        out.push(head);
        if (a.features) out.push("    first-frame features: " + fmtFeatures(a.features));
        out.push("    note: only the first frame and playback metadata are available; the AI engine cannot watch the video.");
      } else if (a.kind === "text") {
        head += " chars=" + (a.chars || (a.text || "").length);
        out.push(head);
        out.push(a.truncated ? "    content (truncated):" : "    content:");
        out.push("<<<");
        out.push(a.text || "");
        out.push(">>>");
      } else {
        head += " mime=" + (a.type || "unknown");
        out.push(head);
        out.push("    note: this file type cannot be read; only the name and size are available.");
      }
    });
    return out.join("\n");
  }

  function buildContent(text, atts) {
    var block = attachBlock(atts);
    if (!block) return text;
    return block + "\n\n[User instruction]\n" + text;
  }

  function tokensFor(mode) {
    var s = state.settings || DEFAULTS;
    var base = (C.credits && C.credits.tokens && C.credits.tokens[mode]) || 1400;
    if (s.length === "short") return Math.min(base, 900);
    if (s.length === "detailed") return Math.max(base, 4096);
    return base;
  }

  /* ── 보내기 ────────────────────────────────────────── */
  function newId() { return "m" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5); }

  /* ── 채팅 → 브라우저 작업 연결 ─────────────────────────────
   * 2026-12-15 검증 결함: 채팅에서 "실제로 접속해서 5건 가져와"라고 하면
   * "그런 기능은 제공되지 않는다"고만 답하고, 실제로 있는 브라우저 작업 탭을 안내하지도 않았다.
   * 수리: 주소 + 접속/수집 의도가 보이면 채팅에서 곧바로 실행기로 넘겨 결과를 그 자리에서 가져온다.
   */
  var WEB_VERBS = ["접속", "들어가", "방문", "열어", "조회", "검색해", "긁", "수집", "추출", "크롤", "스크래핑",
    "가져와", "가져다", "최신", "확인해", "가서", "에서", "사이트", "페이지",
    "visit", "open the", "browse", "scrape", "crawl", "extract", "collect", "fetch", "latest", "go to"];

  function webIntent(text) {
    var s = String(text || "");
    var m = s.match(/https?:\/\/[^\s<>"')\]]+/i);
    if (!m) {
      m = s.match(/\b((?:[a-z0-9-]+\.)+(?:com|net|org|kr|io|co|jp|me|ai|dev|app|shop|news|xyz|gg)(?:\/[^\s]*)?)/i);
    }
    if (!m) return null;
    var url = m[0].replace(/[.,)]+$/, "");
    if (!/^https?:/i.test(url)) url = "https://" + url;
    var low = s.toLowerCase();
    var hit = WEB_VERBS.some(function (v) { return low.indexOf(v.toLowerCase()) >= 0; });
    if (!hit) return null;
    var limit = 0;
    var lm = s.match(/(\d{1,2})\s*(?:건|개|개씩|줄|항목|items?|results?|links?|rows?)/i);
    if (lm) limit = Math.max(1, Math.min(30, Number(lm[1])));
    return { url: url, limit: limit };
  }

  function browserAnswer(task) {
    var d = (task && task.data) || {};
    var rows = 0, links = (d.links || []).length;
    (d.tables || []).forEach(function (tb) { rows += ((tb && tb.rows) || tb || []).length; });
    var out = [];
    if (d.title) out.push("**" + String(d.title).slice(0, 120) + "**");
    out.push(t("chatWebDone", { s: ((task.elapsed_ms || 0) / 1000).toFixed(1) }));
    var bits = [];
    if (rows) bits.push(rows + "행");
    if (links) bits.push(links + "링크");
    if (bits.length) out.push(bits.join(" · "));
    if (task.final_url) out.push("출처: " + task.final_url);
    var notes = (task.notes || []).filter(Boolean);
    if (notes.length) out.push("_" + notes.slice(0, 3).join(" / ") + "_");
    return out.join("\n\n");
  }

  function sendBrowserPlan(plan, text) {
    var um = { id: newId(), role: "user", text: text, atts: [] };
    var am = { id: newId(), role: "ai", thinking: true, stage: t("chatWebRun"), text: "" };
    state.msgs.push(um, am);
    var ta = $("chatInput");
    if (ta) { ta.value = ""; autoGrow(); }
    paintChat();
    state.running = true;
    setRunningUI();

    var t0 = Date.now();
    var job = JOBS ? JOBS.add({ kind: "browser", status: "running", instruction: plan.url + " · " + text }) : null;

    global.CPT_BROWSER.run({
      url: plan.url,
      goal: text,
      limit: plan.limit,
      onStep: function (task) {
        if (!task) return;
        var pr = task.progress || {};
        am.stage = t("chatWebRunning", { d: pr.done || 0, t: pr.total || 0 });
        paintChat();
      }
    }).then(function (res) {
      state.running = false;
      am.thinking = false;
      if (res && res.ok && res.task) {
        am.task = res.task;
        am.text = browserAnswer(res.task);
        am.doc = global.CPT_BROWSER.toText(res.task);
        am.meta = "captain-browser · " + ((res.task.elapsed_ms || 0) / 1000).toFixed(1) + "s · " +
          t("chars", { n: am.doc.length });
      } else {
        var why = (res && res.reason) || "unknown";
        am.text = "🌐 " + t("browserFailed") + " (" + why + ")";
        am.warn = (why === "credits") ? t("chatWebCredits", { c: (C.credits && C.credits.browserRun) || 2 })
          : why === "device_day" ? t("browserTrialLimit", { n: "" })
            : why === "net" || why === "offline" ? t("browserOffline")
              : t("browserBlockedHint");
        am.meta = "";
        if (job && JOBS) JOBS.update(job.id, { status: "failed", note: why });
      }
      paintChat();
      setRunningUI();
      creditsUI();
      paintOps();
    }).catch(function () {
      state.running = false;
      am.thinking = false;
      am.text = "🌐 " + t("browserFailed");
      am.warn = t("browserOffline");
      paintChat();
      setRunningUI();
    });
  }

  function send() {
    if (state.running) { toast(t("chatThinking"), "info"); return; }
    if (lockedNow()) { openLock(); return; }
    var ta = $("chatInput");
    var text = (ta.value || "").trim();
    if (!text && !state.atts.length) { toast(t("toastEmpty"), "warn"); if (ta) ta.focus(); return; }
    if (text.length > (C.credits.maxInputChars || 8000)) { toast(t("toastTooLong"), "warn"); return; }
    if (!adminOn() && !CR.unlimited() && CR.leftRuns() <= 0) { openLock(); return; }

    /* 외부 사이트 접속·수집 요청은 채팅 AI에게 물어보지 않고 실제 브라우저로 실행한다 */
    var plan = state.atts.length ? null : webIntent(text);
    if (plan && global.CPT_BROWSER && global.CPT_BROWSER.run) { sendBrowserPlan(plan, text); return; }

    var mode = (state.settings || DEFAULTS).mode || "fast";
    if (!CR.spend(C.credits.perRun)) {
      toast(t("toastNoCredits"), "warn");
      var p = $("pricing");
      if (p) p.scrollIntoView({ behavior: "smooth" });
      return;
    }
    creditsUI();

    var atts = state.atts.slice();
    var attMeta = atts.map(function (a) { return { kind: a.kind, name: a.name, size: a.size }; });
    var content = buildContent(text || "(첨부한 파일을 확인해 주세요.)", atts);

    var um = { id: newId(), role: "user", text: text, atts: atts.map(function (a) {
      return { kind: a.kind, name: a.name, size: a.size, thumb: a.thumb, w: a.w, h: a.h, dur: a.dur };
    }) };
    var am = { id: newId(), role: "ai", thinking: true, text: "" };
    state.msgs.push(um, am);
    state.atts = [];
    paintTray();
    if (ta) { ta.value = ""; autoGrow(); }
    paintChat();
    state.running = true;
    setRunningUI();

    var job = JOBS ? JOBS.add({ kind: "chat", status: "running", instruction: text || "(첨부 파일 분석)", attachments: attMeta }) : null;
    var t0 = Date.now();
    state.ctrl = new AbortController();

    API.chat({
      mode: mode,
      maxTokens: tokensFor(mode),
      signal: state.ctrl.signal,
      messages: [
        { role: "system", content: (API.system || "") + (systemExtra() ? "\n\n" + systemExtra() : "") },
        { role: "user", content: String(content).slice(0, 20000) }
      ]
    }).then(function (r) {
      var sec = (r.elapsed || Date.now() - t0) / 1000;
      am.thinking = false;
      am.text = r.text;
      am.meta = (r.model || "ai") + " · " + sec.toFixed(1) + "s · " + t("chars", { n: r.text.length });
      /* 미완성 자리표시가 남으면 숨기지 않고 알린다 */
      var warns = [];
      var ph = placeholders(r.text);
      if (ph.length) warns.push(t("chatPlaceholderNote", { v: ph.join(", ") }));
      if (((r.text.match(/```/g) || []).length) % 2 === 1) warns.push(t("chatCutWarning"));
      if (warns.length) am.warn = warns.join("\n");
      /* 접속 불가라고만 답했는데 주소가 있었다면 → 실제 브라우저 실행을 한 번에 제안 */
      var refused = /(제공되지 않|접속할 수 없|접속이 불가|가져올 수 없|확인할 수 없|not available|cannot access|can't access|unable to (?:access|browse)|no (?:web )?access)/i.test(r.text);
      var hadUrl = /https?:\/\/[^\s]+/i.test(text || "");
      if (refused && hadUrl) am.offer = { url: (String(text).match(/https?:\/\/[^\s<>"')\]]+/i) || [""])[0], goal: text };
      paintChat();
      if (job && JOBS) JOBS.update(job.id, { status: "done", text: r.text, model: r.model || "", sec: sec });
      donePing();
    }).catch(function (e) {
      var code = (e && e.code) || "net";
      am.thinking = false;
      am.error = t("failedTitle") + " — " + t("toastNet") + " " + t("refunded");
      CR.refund(C.credits.perRun, "chat:" + code);
      creditsUI();
      paintChat();
      if (job && JOBS) JOBS.update(job.id, { status: "failed", note: code });
    }).finally(function () {
      state.running = false;
      state.ctrl = null;
      setRunningUI();
      creditsUI();
      paintOps();
      maybeRunQueue();
    });
  }

  function setRunningUI() {
    var btn = $("chatSend");
    if (!btn) return;
    btn.classList.toggle("busy", state.running);
    btn.disabled = state.running || lockedNow();
  }

  function donePing() {
    var s = state.settings || DEFAULTS;
    if (s.notify) toast(t("opsStatusDone"), "ok");
    if (s.sound) beep();
  }

  function beep() {
    try {
      var AC = global.AudioContext || global.webkitAudioContext;
      if (!AC) return;
      var ac = new AC();
      var o = ac.createOscillator(), g = ac.createGain();
      o.type = "sine";
      o.frequency.value = 880;
      g.gain.value = 0.05;
      o.connect(g);
      g.connect(ac.destination);
      o.start();
      setTimeout(function () { try { o.stop(); ac.close(); } catch (e) {} }, 180);
    } catch (e) {}
  }

  function autoGrow() {
    var ta = $("chatInput");
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(180, ta.scrollHeight) + "px";
  }

  /* ══ 자동화 설정 ═══════════════════════════════════════ */
  function fillModeSelect(sel) {
    if (!sel) return;
    sel.innerHTML = ["fast", "precise", "creative"].map(function (m) {
      var key = m === "fast" ? "modeFast" : m === "precise" ? "modePrecise" : "modeCreative";
      return '<option value="' + m + '">' + esc(t(key)) + "</option>";
    }).join("");
  }

  function paintAuto() {
    var s = state.settings || DEFAULTS;
    fillModeSelect($("autoMode"));
    fillModeSelect($("chatMode"));
    var am = $("autoMode"), cm = $("chatMode");
    if (am) am.value = s.mode;
    if (cm) cm.value = s.mode;

    var len = $("autoLength"); if (len) len.value = s.length;
    var lang = $("autoLang");
    if (lang) {
      lang.innerHTML = '<option value="auto">' + esc(t("autoLangAuto")) + "</option>" +
        (I.LANGS || []).map(function (l) {
          return '<option value="' + l + '">' + esc((I.dict[l] && I.dict[l].langName) || l) + "</option>";
        }).join("");
      lang.value = s.lang;
    }
    check("autoTitleOn", s.title);
    check("autoCite", s.cite);
    check("autoBrowserOn", s.browser);
    check("autoShot", s.shot);
    var out = $("autoOut"); if (out) out.value = s.out;
    check("autoStamp", s.stamp);
    var fn = $("autoFilename"); if (fn) fn.value = s.filename;
    check("autoSchedOn", s.schedOn);
    var st = $("autoSchedTime"); if (st) st.value = s.schedTime || "09:00";
    var si = $("autoSchedInstr"); if (si && document.activeElement !== si) si.value = s.schedInstr || "";
    check("autoQueueAuto", s.queueAuto);
    check("autoNotify", s.notify);
    check("autoSound", s.sound);

    var pv = $("autoPresets");
    if (pv) {
      pv.innerHTML = (I.templates || []).map(function (tp, i) {
        var loc = tp[I.lang] || tp.en;
        return '<button type="button" class="auto-preset" data-preset="' + i + '"><span aria-hidden="true">' + tp.icon + "</span>" +
          '<b>' + esc(loc.label) + "</b><em>" + esc(loc.hint) + "</em></button>";
      }).join("");
      Array.prototype.forEach.call(pv.querySelectorAll("[data-preset]"), function (b) {
        b.addEventListener("click", function () {
          var tp = (I.templates || [])[Number(b.getAttribute("data-preset"))];
          if (!tp) return;
          var loc = tp[I.lang] || tp.en;
          fill(loc.prompt);
        });
      });
    }
  }

  function check(id, on) {
    var el = $(id);
    if (el) el.checked = !!on;
  }

  function bindAuto() {
    function on(id, ev, fn) {
      var el = $(id);
      if (el) el.addEventListener(ev, fn);
    }
    on("autoMode", "change", function () { saveSettings({ mode: $("autoMode").value }); toast(t("autoSaved"), "ok"); paintModeSync(); });
    on("chatMode", "change", function () { saveSettings({ mode: $("chatMode").value }); paintModeSync(); });
    on("autoLength", "change", function () { saveSettings({ length: $("autoLength").value }); toast(t("autoSaved"), "ok"); });
    on("autoLang", "change", function () { saveSettings({ lang: $("autoLang").value }); toast(t("autoSaved"), "ok"); });
    on("autoTitleOn", "change", function () { saveSettings({ title: $("autoTitleOn").checked }); });
    on("autoCite", "change", function () { saveSettings({ cite: $("autoCite").checked }); });
    on("autoBrowserOn", "change", function () { saveSettings({ browser: $("autoBrowserOn").checked }); });
    on("autoShot", "change", function () { saveSettings({ shot: $("autoShot").checked }); });
    on("autoOut", "change", function () { saveSettings({ out: $("autoOut").value }); toast(t("autoSaved"), "ok"); });
    on("autoStamp", "change", function () { saveSettings({ stamp: $("autoStamp").checked }); });
    on("autoFilename", "input", function () { saveSettings({ filename: $("autoFilename").value }); });
    on("autoSchedOn", "change", function () {
      saveSettings({ schedOn: $("autoSchedOn").checked });
      if ($("autoSchedOn").checked) toast(t("autoSchedNote"), "info");
    });
    on("autoSchedTime", "change", function () { saveSettings({ schedTime: $("autoSchedTime").value }); });
    on("autoSchedInstr", "input", function () { saveSettings({ schedInstr: $("autoSchedInstr").value }); });
    on("autoQueueAuto", "change", function () {
      saveSettings({ queueAuto: $("autoQueueAuto").checked });
      if ($("autoQueueAuto").checked) maybeRunQueue();
    });
    on("autoNotify", "change", function () { saveSettings({ notify: $("autoNotify").checked }); });
    on("autoSound", "change", function () { saveSettings({ sound: $("autoSound").checked }); if ($("autoSound").checked) beep(); });
    on("autoReset", "click", function () {
      state.settings = Object.assign({}, DEFAULTS);
      try { localStorage.setItem(K_AUTO, JSON.stringify(state.settings)); } catch (e) {}
      paintAuto();
      toast(t("autoResetDone"), "ok");
    });
  }

  function paintModeSync() {
    var s = state.settings || DEFAULTS;
    var am = $("autoMode"), cm = $("chatMode");
    if (am) am.value = s.mode;
    if (cm) cm.value = s.mode;
  }

  /* ══ 관제 · 지시 · 가동 · 결과 ═══════════════════════════ */
  function statusPill(st) {
    var key = st === "queued" ? "opsStatusQueued" : st === "running" ? "opsStatusRunning"
      : st === "failed" ? "opsStatusFailed" : st === "stopped" ? "opsStatusStopped" : "opsStatusDone";
    return '<em class="pill-' + st + '">' + esc(t(key)) + "</em>";
  }

  function kindLabel(k) {
    return t(k === "chat" ? "opsKindChat" : k === "browser" ? "opsKindBrowser" : k === "auto" ? "opsKindAuto" : "opsKindWork");
  }

  function paintOps() {
    if (!JOBS) return;
    var c = JOBS.counts();
    var s = state.settings || DEFAULTS;

    var cEl = $("opsCredits");
    if (cEl) cEl.textContent = (adminOn() || CR.unlimited()) ? "∞" : CR.percentLeft() + "%";
    var trEl = $("opsTrial");
    if (trEl) {
      if (adminOn()) trEl.textContent = "∞";
      else if (CR.passActive()) trEl.textContent = t("opsPass", { d: CR.passDaysLeft() });
      else if (CR.trialActive()) trEl.textContent = t("opsTrialLeft", { d: Math.max(0, CR.trialDaysLeft() - 1) });
      else trEl.textContent = t("opsGauge", { p: CR.percentLeft() });
    }
    var enEl = $("opsEngine");
    if (enEl) enEl.textContent = state.engine || "—";
    var qEl = $("opsQueueN");
    if (qEl) qEl.textContent = t("opsQueueN", { n: c.queued });
    var rEl = $("opsRunningN");
    if (rEl) rEl.textContent = t("opsRunningN", { n: c.running });
    var ws = $("opsWatchState");
    if (ws) {
      var warn = (!state.engine || state.engine === "—" || (!CR.unlimited() && CR.leftRuns() <= 0)) && !adminOn();
      ws.textContent = warn ? t("opsWatchWarn") : t("opsWatchOk");
      ws.className = warn ? "warn" : "ok";
    }
    var dc = $("opsDoneCount");
    if (dc) dc.textContent = String(c.done);
    var ds = $("opsDoneState");
    if (ds) ds.textContent = t("opsCountAll", { n: c.all });
    var os = $("opsOrderState");
    if (os) os.textContent = t("opsQueueN", { n: c.queued });
    var rs = $("opsRunState");
    if (rs) rs.textContent = t("opsRunningN", { n: c.running });

    var ct = $("cntToday"), ca = $("cntAll");
    if (ct) ct.textContent = String(c.today);
    if (ca) ca.textContent = String(c.all);

    var runList = $("opsRunList");
    if (runList) {
      var q = JOBS.queued().slice(0, 6);
      var running = JOBS.all().filter(function (j) { return j.status === "running"; }).slice(0, 4);
      var rows = running.map(function (j) {
        return '<li class="run-item"><span class="run-dot2"></span><b>' + esc(kindLabel(j.kind)) + "</b>" +
          '<span class="run-txt">' + esc(j.instruction.slice(0, 48)) + "</span>" + statusPill("running") + "</li>";
      }).concat(q.map(function (j) {
        return '<li class="run-item"><b>' + esc(kindLabel(j.kind)) + "</b>" +
          '<span class="run-txt">' + esc(j.instruction.slice(0, 48)) + "</span>" +
          '<button class="btn btn-soft btn-sm" type="button" data-run="' + j.id + '">' + esc(t("opsStart")) + "</button></li>";
      }));
      runList.innerHTML = rows.length ? rows.join("") : '<li class="run-empty">' + esc(t("opsEmpty")) + "</li>";
      Array.prototype.forEach.call(runList.querySelectorAll("[data-run]"), function (b) {
        b.addEventListener("click", function () { runQueued(b.getAttribute("data-run")); });
      });
    }

    paintOpsList();
  }

  function paintOpsList() {
    var list = $("opsList");
    if (!list) return;
    var items = state.opsFilter === "today" ? JOBS.today() : JOBS.all();
    if (state.opsKind) items = items.filter(function (j) { return j.kind === state.opsKind; });
    items = items.slice(0, 60);
    if (!items.length) {
      list.innerHTML = '<li class="ops-empty">' + esc(t("opsEmpty")) + "</li>";
      return;
    }
    list.innerHTML = items.map(function (j) {
      return '<li class="ops-row" data-job="' + j.id + '">' +
        '<span class="ops-time">' + JOBS.fmtDay(j.at) + " " + JOBS.fmtTime(j.at) + "</span>" +
        '<span class="ops-kind">' + esc(kindLabel(j.kind)) + "</span>" +
        '<span class="ops-instr">' + esc(j.instruction || j.note || "—") + "</span>" +
        statusPill(j.status) +
        '<span class="ops-dur">' + (j.sec ? Number(j.sec).toFixed(1) + "s" : "") + "</span></li>";
    }).join("");
    Array.prototype.forEach.call(list.querySelectorAll("[data-job]"), function (row) {
      row.addEventListener("click", function () { openDetail(row.getAttribute("data-job")); });
    });
  }

  function openDetail(id) {
    var j = JOBS.get(id);
    if (!j) return;
    state.detail = id;
    var box = $("opsDetail");
    var title = $("opsDetailTitle");
    var body = $("opsDetailBody");
    if (!box || !title || !body) return;
    box.hidden = false;
    title.textContent = JOBS.fmtDay(j.at) + " " + JOBS.fmtTime(j.at) + " · " + kindLabel(j.kind) + " · " + t(j.status === "done" ? "opsStatusDone" : j.status === "failed" ? "opsStatusFailed" : "opsStatusQueued");
    body.innerHTML = '<p class="ops-instr-full">' + esc(j.instruction || "—") + "</p>" +
      (j.text ? '<div class="result-body">' + MD.render(j.text) + "</div>" : '<p class="ops-instr-full">' + esc(t("opsNoRun")) + "</p>") +
      (j.text ? '<div class="bubble-acts"><button type="button" data-detailact="copy">' + esc(t("copy")) + "</button>" +
        '<button type="button" data-detailact="md">' + esc(t("autoOutMd")) + "</button>" +
        '<button type="button" data-detailact="pdf">' + esc(t("autoOutPdf")) + "</button></div>" : "");
    Array.prototype.forEach.call(body.querySelectorAll("[data-detailact]"), function (b) {
      b.addEventListener("click", function () {
        var act = b.getAttribute("data-detailact");
        if (act === "copy") copyText(j.text || "");
        else if (act === "md") download(j.text || "", "md", "text/markdown;charset=utf-8");
        else if (global.CPT_DELIVER) global.CPT_DELIVER.pdf(j.text || "", { title: global.CPT_DELIVER.docTitle(j.text || "") });
        else printText(j.text || "");
      });
    });
  }

  function queueOrder() {
    var ta = $("opsOrderText");
    var text = (ta && ta.value || "").trim();
    if (!text) { toast(t("opsOrderEmpty"), "warn"); if (ta) ta.focus(); return; }
    var sel = $("opsOrderPreset");
    if (sel && sel.value) {
      var tp = (I.templates || [])[Number(sel.value)];
      if (tp) {
        var loc = tp[I.lang] || tp.en;
        text = loc.prompt + "\n" + text;
      }
    }
    JOBS.add({ kind: "auto", status: "queued", instruction: text });
    if (ta) ta.value = "";
    toast(t("opsQueued"), "ok");
    paintOps();
    maybeRunQueue();
  }

  function runQueued(id) {
    if (state.queueBusy) return;
    var j = JOBS.get(id);
    if (!j || j.status !== "queued") return;
    if (lockedNow()) { openLock(); return; }
    if (!CR.spend(C.credits.perRun)) { toast(t("toastNoCredits"), "warn"); return; }
    creditsUI();
    state.queueBusy = true;
    JOBS.update(id, { status: "running" });
    paintOps();
    var t0 = Date.now();
    var mode = (state.settings || DEFAULTS).mode || "fast";
    API.chat({
      mode: mode,
      maxTokens: tokensFor(mode),
      messages: [
        { role: "system", content: (API.system || "") + (systemExtra() ? "\n\n" + systemExtra() : "") },
        { role: "user", content: j.instruction }
      ]
    }).then(function (r) {
      JOBS.update(id, { status: "done", text: r.text, model: r.model || "", sec: (r.elapsed || Date.now() - t0) / 1000 });
      donePing();
    }).catch(function (e) {
      JOBS.update(id, { status: "failed", note: (e && e.code) || "net" });
      CR.refund(C.credits.perRun, "queue failed");
      toast(t("failedTitle") + " — " + t("toastNet"), "warn");
    }).finally(function () {
      state.queueBusy = false;
      creditsUI();
      paintOps();
      maybeRunQueue();
    });
  }

  function maybeRunQueue() {
    var s = state.settings || DEFAULTS;
    if (!s.queueAuto || state.queueBusy || state.running) return;
    var next = JOBS.queued()[0];
    if (!next) return;
    var c = JOBS.counts();
    if (c.queued > 0 && (CR.unlimited() || CR.leftRuns() > 0) && !lockedNow()) runQueued(next.id);
  }

  function pingEngine() {
    var el = $("opsEngine");
    if (el) el.textContent = t("opsPingBusy");
    var url = (C.api && C.api.status) || "";
    if (!url) return;
    fetch(url, { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        var ready = (j.engines || []).filter(function (e) { return e.ready; }).map(function (e) { return e.id; });
        state.engine = ready.length ? ready.join("·") : "none";
        if (el) el.textContent = ready.length ? t("opsPingOk", { e: state.engine }) : t("opsPingFail");
        paintOps();
      })
      .catch(function () {
        state.engine = "";
        if (el) el.textContent = t("opsPingFail");
        paintOps();
      });
  }

  /* ── 예약 실행(앱이 열려 있을 때만) ────────────────── */
  function tickSchedule() {
    var s = state.settings || DEFAULTS;
    if (!s.schedOn || !s.schedInstr || s.schedInstr.trim().length < 4) return;
    var now = new Date();
    var hh = ("0" + now.getHours()).slice(-2), mm = ("0" + now.getMinutes()).slice(-2);
    var today = JOBS.dayKey();
    if (s.schedLast === today) return;
    if ((s.schedTime || "09:00") !== hh + ":" + mm) return;
    if (lockedNow() || (!CR.unlimited() && CR.leftRuns() < 1)) return;
    saveSettings({ schedLast: today });
    JOBS.add({ kind: "auto", status: "queued", instruction: s.schedInstr });
    paintOps();
    maybeRunQueue();
    if (!(state.settings || DEFAULTS).queueAuto) toast(t("opsQueued"), "info");
  }

  /* ══ 초기화 ════════════════════════════════════════════ */
  function bindTabs() {
    Array.prototype.forEach.call(document.querySelectorAll(".app-tab"), function (b) {
      b.addEventListener("click", function () { setTab(b.getAttribute("data-tab"), { focus: true }); });
    });
  }

  function bindChat() {
    var form = $("chatForm");
    if (form) form.addEventListener("submit", function (e) { e.preventDefault(); send(); });

    var ta = $("chatInput");
    if (ta) {
      ta.addEventListener("input", autoGrow);
      ta.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
      });
      ta.addEventListener("paste", function (e) {
        var items = (e.clipboardData && e.clipboardData.files) || [];
        if (items.length) { e.preventDefault(); addFiles(items, "image"); }
      });
    }

    var plus = $("chatPlus"), menu = $("chatAttachMenu");
    if (plus && menu) {
      plus.addEventListener("click", function (e) {
        e.stopPropagation();
        var open = menu.hidden;
        menu.hidden = !open;
        plus.setAttribute("aria-expanded", open ? "true" : "false");
      });
      document.addEventListener("click", function (e) {
        if (!menu.hidden && !menu.contains(e.target) && e.target !== plus) {
          menu.hidden = true;
          plus.setAttribute("aria-expanded", "false");
        }
      });
      Array.prototype.forEach.call(menu.querySelectorAll("[data-attach]"), function (b) {
        b.addEventListener("click", function () {
          var kind = b.getAttribute("data-attach");
          var input = $(kind === "image" ? "fileImage" : kind === "file" ? "fileDoc" : "fileVideo");
          menu.hidden = true;
          plus.setAttribute("aria-expanded", "false");
          if (input) input.click();
        });
      });
    }
    [["fileImage", "image"], ["fileDoc", "file"], ["fileVideo", "video"]].forEach(function (p) {
      var el = $(p[0]);
      if (!el) return;
      el.addEventListener("change", function () {
        addFiles(el.files, p[1]);
        el.value = "";
      });
    });

    var panel = $("panelChat"), drop = $("chatDrop");
    if (panel && drop) {
      ["dragenter", "dragover"].forEach(function (ev) {
        panel.addEventListener(ev, function (e) { e.preventDefault(); drop.hidden = false; });
      });
      ["dragleave", "dragend"].forEach(function (ev) {
        panel.addEventListener(ev, function (e) {
          if (e.target === panel || e.target === drop) drop.hidden = true;
        });
      });
      panel.addEventListener("drop", function (e) {
        e.preventDefault();
        drop.hidden = true;
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) addFiles(e.dataTransfer.files, "");
      });
    }

    var nb = $("chatNew");
    if (nb) nb.addEventListener("click", function () {
      if (!state.msgs.length) return;
      if (!global.confirm(t("chatClearConfirm"))) return;
      state.msgs = [];
      state.atts = [];
      paintTray();
      paintChat();
    });
  }

  function bindOps() {
    var ping = $("opsPing");
    if (ping) ping.addEventListener("click", function () { pingEngine(); toast(t("opsPingBusy"), "info"); });
    var qb = $("opsOrderQueue");
    if (qb) qb.addEventListener("click", queueOrder);
    Array.prototype.forEach.call(document.querySelectorAll(".ops-filter"), function (b) {
      b.addEventListener("click", function () {
        state.opsFilter = b.getAttribute("data-filter") === "all" ? "all" : "today";
        Array.prototype.forEach.call(document.querySelectorAll(".ops-filter"), function (x) {
          x.classList.toggle("on", x === b);
        });
        paintOpsList();
      });
    });
    var kd = $("opsKind");
    if (kd) kd.addEventListener("change", function () { state.opsKind = kd.value; paintOpsList(); });
    var cl = $("opsClear");
    if (cl) cl.addEventListener("click", function () {
      if (!global.confirm(t("opsClearConfirm"))) return;
      JOBS.clear();
      if (state.detail) { var d = $("opsDetail"); if (d) d.hidden = true; state.detail = null; }
      paintOps();
    });
    var dc = $("opsDetailClose");
    if (dc) dc.addEventListener("click", function () {
      var d = $("opsDetail");
      if (d) d.hidden = true;
      state.detail = null;
    });
  }

  function paintPresetSelect() {
    var sel = $("opsOrderPreset");
    if (!sel) return;
    sel.innerHTML = '<option value="">— ' + esc(t("autoSecPreset")) + " —</option>" +
      (I.templates || []).map(function (tp, i) {
        var loc = tp[I.lang] || tp.en;
        return '<option value="' + i + '">' + esc(loc.label) + "</option>";
      }).join("");
  }

  function paintAll() {
    paintAuto();
    paintChat();
    paintPresetSelect();
    paintOps();
    setRunningUI();
  }

  /* 앱이 중간에 닫혀 '실행 중'으로 남은 기록 정리 — 10분이 지난 실행 중은 '중단'으로 본다 */
  function sweepStale() {
    if (!JOBS) return;
    var now = Date.now();
    JOBS.all().forEach(function (j) {
      if (j.status !== "running") return;
      if (now - (j.at || 0) < 10 * 60 * 1000) return;
      JOBS.update(j.id, { status: "failed", note: "중단(앱 종료)" });
    });
  }

  function init() {
    sweepStale();
    if (!$("panelChat")) return;
    state.settings = loadSettings();
    bindTabs();
    bindChat();
    bindAuto();
    bindOps();
    autoGrow();
    paintAll();
    setTab("chat");

    document.addEventListener("cpt:lang", function () { paintAll(); });
    global.addEventListener("cpt:jobs", function () { paintOps(); });
    global.addEventListener("cpt:admin", function () { paintAll(); });
    global.addEventListener("cpt:signup", function () { paintChat(); paintOps(); });
    global.addEventListener("cpt:unlocked", function () { paintAll(); });

    setInterval(function () { paintOps(); }, 20000);
    setInterval(tickSchedule, 30000);
    setTimeout(paintOps, 800);
  }

  global.CPT_STUDIO = {
    tab: function () { return state.tab; },
    setTab: setTab,
    fill: fill,
    send: send,
    addFiles: addFiles,
    settings: function () { return state.settings; },
    messages: function () { return state.msgs; },
    attachments: function () { return state.atts; },
    paint: paintAll,
    refreshOps: paintOps
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
