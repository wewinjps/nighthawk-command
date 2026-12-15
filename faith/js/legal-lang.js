/* 법적 문서(이용약관·개인정보·환불·AI 고지) — 언어 전환
 * ?lang= → 저장된 선택 → 브라우저 언어. 각 문서는 7개 언어 본문을 모두 담고 있다.
 */
(function () {
  "use strict";
  var LANGS = ["ko", "en", "ja", "zh", "es", "fr", "de"];
  var NAMES = { ko: "한국어", en: "English", ja: "日本語", zh: "中文", es: "Español", fr: "Français", de: "Deutsch" };
  var KEY = "fth.lang";

  function norm(code) {
    var c = String(code || "").toLowerCase();
    for (var i = 0; i < LANGS.length; i++) if (c.indexOf(LANGS[i]) === 0) return LANGS[i];
    return "";
  }

  function detect() {
    try {
      var q = new URLSearchParams(location.search).get("lang");
      if (q && norm(q)) return norm(q);
    } catch (e) {}
    try { var s = localStorage.getItem(KEY); if (s && norm(s)) return norm(s); } catch (e) {}
    var list = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || ""];
    for (var i = 0; i < list.length; i++) if (norm(list[i])) return norm(list[i]);
    return "en";
  }

  function apply(lang) {
    Array.prototype.forEach.call(document.querySelectorAll("section[data-lang]"), function (sec) {
      sec.hidden = sec.getAttribute("data-lang") !== lang;
    });
    var sel = document.getElementById("langSelect");
    if (sel) sel.value = lang;
    document.documentElement.lang = lang;
    try { localStorage.setItem(KEY, lang); } catch (e) {}
  }

  function init() {
    var sel = document.getElementById("langSelect");
    if (sel) {
      sel.innerHTML = LANGS.map(function (l) {
        return '<option value="' + l + '">' + NAMES[l] + "</option>";
      }).join("");
      sel.addEventListener("change", function () { apply(norm(sel.value) || "en"); });
    }
    apply(detect());
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
