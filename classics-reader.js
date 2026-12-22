/* ============================================================================
   classics-reader.js — 고서 단일 언어 판본 웹 리더·오디오 (2026-12-22 대표 지시)

   · 기본 판본 언어 = en. 화면 UI 는 i18n-global.js 가 브라우저 언어/?lang= 로 전환하고,
     이 스크립트는 그 언어(`nh:lang` 이벤트)에 맞춰 상품 문구·읽기·음성을 다시 그린다.
   · 언어 선택 = 본문 텍스트 언어 + 음성 언어 1:1
       - 접속 언어 L 의 판본이 있으면 L 판본(본문 L + 음성 L)을 쓴다.
       - L 판본이 없으면 기본 판본(en)의 본문과 같은 영어 음성만 쓴다(섞지 않는다).
   · 오디오 우선순위: ① 미리 생성된 언어별 MP3(audio/<slug>/<lang>/track-NN.mp3)
                     ② 없으면 Web Speech API — speechSynthesis 음성 중 해당 lang(ko-KR 등)과
                        일치하는 음성이 있을 때만 읽는다. 일치 음성이 없으면 다른 언어 음성으로
                        읽지 않고 멈춘다.
   · 검증용 훅: window.NH_CLASSICS_UI (state, editionFor, pickVoice, setLang, speak, stop)
   ========================================================================== */
(function () {
  "use strict";

  var C = window.NH_CLASSICS || null;
  if (!C) { return; }
  var SPEECH = C.speechLang || { en: "en-US", ko: "ko-KR", ja: "ja-JP", es: "es-ES", zh: "zh-CN", de: "de-DE", fr: "fr-FR" };
  var LANG_NAME = { en: "English", ko: "한국어", ja: "日本語", es: "Español", zh: "中文", de: "Deutsch", fr: "Français" };
  var state = { lang: (C.defaultLang || "en"), auto: true, editionLang: null, lastSpeechLang: null, lastVoice: null };
  var speaking = false;

  function $(id) { return document.getElementById(id); }
  function t(key, vars) { return (window.NH_I18N && window.NH_I18N.t) ? (window.NH_I18N.t(key, vars) || "") : ""; }
  function esc(s) {
    return String(s === undefined || s === null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function normLang(x) { return String(x || "").toLowerCase().replace("_", "-"); }
  function baseLang(x) { return normLang(x).split("-")[0]; }
  function fmtDur(sec) {
    sec = Math.round(Number(sec) || 0);
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return h ? (h + "h " + m + "m") : (m + "m " + s + "s");
  }
  function langName(code) { return LANG_NAME[code] || code; }

  function editionFor(lang) {
    var eds = C.editions || {};
    if (eds[lang]) { return eds[lang]; }
    return eds[C.defaultLang] || null;
  }

  function speechCodesFor(edLang, speechLang) {
    // 중국어는 간체/번체/홍콩 로케일을 모두 같은 언어권으로 본다
    if (edLang === "zh") { return [speechLang, "zh-CN", "zh-TW", "zh-HK", "zh-SG"]; }
    if (edLang === "en") { return [speechLang, "en-US", "en-GB", "en-AU", "en-CA"]; }
    if (edLang === "es") { return [speechLang, "es-ES", "es-MX", "es-419"]; }
    if (edLang === "de") { return [speechLang, "de-DE", "de-AT", "de-CH"]; }
    if (edLang === "fr") { return [speechLang, "fr-FR", "fr-CA", "fr-BE"]; }
    return [speechLang, edLang];
  }

  function voices() {
    try { return (window.speechSynthesis && window.speechSynthesis.getVoices()) || []; } catch (e) { return []; }
  }

  /* 이 판본 언어와 '같은 언어'의 음성만 고른다. 없으면 null(다른 언어로 읽지 않는다). */
  function pickVoice(edLang) {
    var want = SPEECH[edLang] || edLang;
    var codes = speechCodesFor(edLang, want).map(normLang);
    var vs = voices(), i, v, vl;
    for (var w = 0; w < codes.length; w++) {
      for (i = 0; i < vs.length; i++) {
        v = vs[i]; vl = normLang(v.lang);
        if (vl === codes[w]) { return v; }
      }
    }
    for (i = 0; i < vs.length; i++) {
      v = vs[i]; vl = normLang(v.lang);
      if (baseLang(vl) === edLang) { return v; }
    }
    return null;
  }

  function stopSpeech() {
    speaking = false;
    try { if (window.speechSynthesis) { window.speechSynthesis.cancel(); } } catch (e) {}
  }

  function renderProduct(lang) {
    var TM = window.NH_CLASSICS_TEXT || {};
    var d = TM[lang] || TM[C.defaultLang] || null;
    if (!d) { return; }
    var slots = document.querySelectorAll("[data-cx]");
    for (var i = 0; i < slots.length; i++) {
      var el = slots[i], slot = el.getAttribute("data-cx");
      if (slot === "title") { el.textContent = d.title || ""; }
      else if (slot === "pain") { el.textContent = d.pain || ""; }
      else if (slot === "value") { el.textContent = d.value || ""; }
      else if (slot === "outcomes") {
        el.innerHTML = (d.outcomes || []).map(function (o) { return "<li>" + esc(o) + "</li>"; }).join("");
      } else if (slot === "reader_note") { el.textContent = d.reader_note || ""; }
    }
    try {
      document.title = (d.title || document.title) + " | MoneyArchiveLab";
      var md = document.querySelector('meta[name="description"]');
      if (md && d.pain) { md.setAttribute("content", String(d.pain) + " " + (d.value || "")); }
    } catch (e) {}
  }

  function renderReader(ed) {
    var box = $("reader");
    if (!box || !ed) { return; }
    box.setAttribute("lang", ed.lang);
    var tx = ed.text || { title: "", paragraphs: [] };
    var html = "";
    if (tx.title) { html += "<h3>" + esc(tx.title) + "</h3>"; }
    (tx.paragraphs || []).forEach(function (p) { html += "<p>" + esc(p) + "</p>"; });
    box.innerHTML = html;
    box.setAttribute("data-edition-lang", ed.lang);
  }

  function playTrack(btn) {
    var au = $("au");
    if (!au) { return; }
    var btns = document.querySelectorAll("#tracks .trk");
    for (var i = 0; i < btns.length; i++) { btns[i].classList.remove("on"); }
    btn.classList.add("on");
    stopSpeech();
    au.src = btn.getAttribute("data-src");
    var np = $("nowplaying");
    if (np) { np.textContent = btn.getAttribute("data-title") || ""; }
    var p = au.play();
    if (p && p.catch) { p.catch(function () {}); }
  }

  function renderAudio(ed) {
    var au = $("au"), tracksBox = $("tracks"), np = $("nowplaying");
    var note = $("audionote"), fb = $("audiofallback"), sn = $("speechnote");
    try { if (au) { au.pause(); au.removeAttribute("src"); if (au.load) { au.load(); } } } catch (e) {}
    stopSpeech();
    if (!ed) { return; }
    var tracks = ed.tracks || [];
    var base = ed.audioBase || "";
    if (tracksBox) { tracksBox.innerHTML = ""; }
    if (tracks.length && au) {
      au.hidden = false;
      if (tracksBox) { tracksBox.hidden = false; }
      tracks.forEach(function (tr, i) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "trk";
        b.setAttribute("data-src", base + (tr.web || ""));
        b.setAttribute("data-title", tr.title || "");
        b.setAttribute("data-lang", ed.lang);
        b.innerHTML = '<span class="tn">' + String(i + 1).padStart(2, "0") + "</span>" +
          '<span class="tt">' + esc(tr.title || "") + "</span>" +
          '<span class="td">' + esc(fmtDur(tr.duration_s)) + "</span>";
        b.addEventListener("click", function () { playTrack(b); });
        tracksBox.appendChild(b);
      });
      au.src = base + (tracks[0].web || "");
      au.setAttribute("data-lang", ed.lang);
      if (np) { np.textContent = t("audio_pick"); }
      if (note) { note.textContent = t("audio_note", { dur: fmtDur(ed.duration_s) }); }
      if (fb) { fb.hidden = true; }
    } else {
      if (au) { au.hidden = true; }
      if (tracksBox) { tracksBox.hidden = true; }
      if (note) { note.textContent = t("cx_no_audio_note"); }
      if (fb) { fb.hidden = false; }
    }
    if (sn) {
      if (ed.lang !== state.lang) {
        sn.textContent = t("cx_same_lang_note", { lang: langName(ed.lang) });
        sn.hidden = false;
      } else if (!tracks.length) {
        sn.textContent = t("cx_no_audio_note");
        sn.hidden = false;
      } else {
        sn.hidden = true;
      }
    }
  }

  /* Web Speech 폴백 — 판본 언어와 일치하는 음성이 있을 때만 읽는다 */
  function speak() {
    var ed = editionFor(state.lang);
    if (!ed) { return false; }
    var edLang = ed.lang;
    var sl = SPEECH[edLang] || edLang;
    var voice = pickVoice(edLang);
    var sn = $("speechnote");
    state.lastSpeechLang = sl;
    state.lastVoice = voice ? (voice.name + "|" + voice.lang) : null;
    if (!voice) {
      if (sn) { sn.textContent = t("cx_speech_unavailable", { lang: langName(edLang) }) || ("No " + sl + " voice installed"); sn.hidden = false; }
      return false;
    }
    var tx = ed.text || { title: "", paragraphs: [] };
    var text = [tx.title || ""].concat(tx.paragraphs || []).join("\n\n");
    if (!text || !window.speechSynthesis) {
      if (sn) { sn.textContent = t("cx_speech_unavailable", { lang: langName(edLang) }) || ""; sn.hidden = false; }
      return false;
    }
    stopSpeech();
    var u = new SpeechSynthesisUtterance(text);
    u.lang = sl;
    u.voice = voice;
    u.onstart = function () { speaking = true; };
    u.onend = function () { speaking = false; };
    u.onerror = function () { speaking = false; };
    if (sn) { sn.textContent = t("cx_speech_ready", { lang: langName(edLang) }) || ""; sn.hidden = false; }
    try { window.speechSynthesis.speak(u); } catch (e) { return false; }
    state.lastUtterance = { text: text, lang: u.lang, voiceName: voice.name, voiceLang: voice.lang };
    return true;
  }

  function apply(lang) {
    if (lang) { state.lang = lang; }
    var ed = editionFor(state.lang);
    state.editionLang = ed ? ed.lang : null;
    renderProduct(state.lang);
    renderReader(ed);
    renderAudio(ed);
  }

  function boot() {
    state.lang = (window.NH_I18N && window.NH_I18N.lang) || C.defaultLang || "en";
    try { if (window.NH_I18N && typeof window.NH_I18N.auto !== "undefined") { state.auto = window.NH_I18N.auto; } } catch (e) {}
    var btn = $("speechbtn");
    if (btn) { btn.addEventListener("click", function () { speak(); }); }
    if (window.speechSynthesis && window.speechSynthesis.addEventListener) {
      try { window.speechSynthesis.addEventListener("voiceschanged", function () {}); } catch (e) {}
    }
    apply(state.lang);
  }

  document.addEventListener("nh:lang", function (ev) {
    var lg = ev && ev.detail && ev.detail.lang;
    if (lg) { state.lang = lg; state.auto = !!ev.detail.auto; apply(lg); }
  });

  window.NH_CLASSICS_UI = {
    state: state,
    editionFor: editionFor,
    pickVoice: pickVoice,
    speak: speak,
    stopSpeech: stopSpeech,
    setLang: function (code) {
      if (window.NH_I18N && window.NH_I18N.setLang) { window.NH_I18N.setLang(code); }
      else { apply(code); }
    },
    apply: apply
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
