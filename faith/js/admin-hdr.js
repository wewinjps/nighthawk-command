/* 👑 관리자 자격 헤더 도우미 (2026-12-17 · #47004)
 *
 *  가입 계정 없이 '관리자 모드'로 들어온 경우에도 2번 AI 에이전트·금고·기억·자동화가
 *  "로그인 후 사용할 수 있습니다"로 막히지 않도록, 이미 서버가 발급한 관리자 세션 토큰을
 *  모든 요청(X-Admin-Token)에 함께 실어 보낸다.
 *
 *  지켜야 할 선
 *   · 여기서 만드는 것은 '토큰 전달'뿐이다. 관리자 여부를 클라이언트가 판정하지 않는다 —
 *     토큰이 위조·만료면 서버가 401로 막고, 화면도 관리자 모드를 열지 않는다.
 *   · 토큰 원문·PIN 은 이 파일에 없다(서버가 PBKDF2 해시로만 대조).
 */
(function (global) {
  "use strict";

  /* 앱마다 관리자 패널이 쓰는 저장 키 이름이 다르다(캡틴 cpt / 대빵 dbg). 둘 다 읽는다. */
  var KEYS = ["cpt.adm.tok.v1", "dbg.adm.tok.v1", "ngt.adm.tok.v1", "dwn.adm.tok.v1", "fth.adm.tok.v1"];

  function token() {
    for (var i = 0; i < KEYS.length; i += 1) {
      try {
        var raw = global.sessionStorage.getItem(KEYS[i]);
        if (!raw) continue;
        var o = JSON.parse(raw);
        if (o && o.token && (!o.exp || Number(o.exp) > Date.now() + 3000)) return String(o.token);
      } catch (e) {}
    }
    return "";
  }

  /* 이 기기의 지인/계정 세션 토큰 — 계정 모듈이 없는 앱도 서버가 계정을 알아보게 한다 */
  function userToken() {
    try {
      var raw = global.localStorage.getItem("cpt.session.v1");
      if (!raw) return "";
      var o = JSON.parse(raw);
      if (o && o.token && (!o.exp || Number(o.exp) > Date.now() + 3000)) return String(o.token);
    } catch (e) {}
    return "";
  }

  function add(h) {
    h = h || {};
    try {
      var u = userToken();
      if (u && !h["Authorization"]) h["Authorization"] = "Bearer " + u;
    } catch (e) {}
    try {
      var t = token();
      if (t) h["X-Admin-Token"] = t;
    } catch (e) {}
    return h;
  }

  function active() { return !!token(); }

  global.CPT_ADMIN_HDR = { token: token, userToken: userToken, add: add, active: active, KEYS: KEYS };
})(window);
