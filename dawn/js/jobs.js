/* 새벽 AI — 실행 기록(관제 · 지시 · 가동 · 결과) 저장소
 *
 * 한 곳(이 기기 localStorage)에 모든 실행을 같은 모양으로 쌓는다.
 *   chat      — 메인 채팅창에서 보낸 지시
 *   work      — 작업실(고급 입력창)에서 실행
 *   browser   — 🖥️ 브라우저 작업
 *   auto      — 자동화 설정의 예약 실행 / 대기열 자동 실행
 *
 * 기록은 서버로 보내지 않는다(개인정보 0건). 기기 저장 용량을 지키려고 최근 300건만 남긴다.
 * 상태: queued(지시) → running(가동) → done | failed | stopped(결과)
 */
(function (global) {
  "use strict";
  var C = global.CPT_CONFIG || {};
  var KEY = (C.storage && C.storage.jobs) || "dwn.jobs.v1";
  var MAX = 300;

  function read() {
    try {
      var d = JSON.parse(localStorage.getItem(KEY) || "null");
      if (d && Array.isArray(d.items)) return d.items;
      if (Array.isArray(d)) return d;          // 구버전 배열 형태도 읽는다
    } catch (e) {}
    return [];
  }

  function write(list) {
    var items = list.slice(0, MAX);
    try {
      localStorage.setItem(KEY, JSON.stringify({ v: 1, items: items }));
    } catch (e) {
      /* 저장 공간이 찼다 — 큰 결과물 때문에 기록 전체를 잃지 않도록 단계적으로 줄인다 */
      try {
        var light = items.map(function (it) {
          var c = {};
          Object.keys(it).forEach(function (k) { c[k] = it[k]; });
          if (typeof c.text === "string" && c.text.length > 20000) c.text = c.text.slice(0, 20000) + "\n\n…(저장 공간 때문에 줄임)";
          return c;
        });
        localStorage.setItem(KEY, JSON.stringify({ v: 1, items: light }));
        items = light;
      } catch (e2) {
        try {
          var fewer = items.slice(0, 40).map(function (it) {
            var c = {};
            Object.keys(it).forEach(function (k) { c[k] = it[k]; });
            if (typeof c.text === "string") c.text = c.text.slice(0, 8000);
            return c;
          });
          localStorage.setItem(KEY, JSON.stringify({ v: 1, items: fewer }));
          items = fewer;
        } catch (e3) {}
      }
    }
    emit();
    return items;
  }

  function emit() {
    try { global.dispatchEvent(new Event("cpt:jobs")); } catch (e) {}
  }

  function uid() {
    return "j" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  }

  function clean(v, n) {
    return String(v == null ? "" : v).replace(/\s+/g, " ").trim().slice(0, n || 400);
  }

  /* add({kind, instruction, status, text, model, sec, attachments, meta}) → 저장된 항목 */
  function add(job) {
    job = job || {};
    var now = Date.now();
    var item = {
      id: uid(),
      at: now,
      day: dayKey(now),
      kind: job.kind || "chat",
      instruction: clean(job.instruction, 1200),
      status: job.status || "running",
      text: typeof job.text === "string" ? job.text.slice(0, 120000) : "",
      model: clean(job.model, 80),
      sec: Number(job.sec) || 0,
      attachments: Array.isArray(job.attachments) ? job.attachments.slice(0, 8).map(function (a) {
        return { kind: a.kind, name: clean(a.name, 120), size: Number(a.size) || 0 };
      }) : [],
      note: clean(job.note, 200)
    };
    var list = read();
    list.unshift(item);
    write(list);
    return item;
  }

  function update(id, patch) {
    var list = read();
    var hit = null;
    list = list.map(function (it) {
      if (it.id !== id) return it;
      hit = it;
      Object.keys(patch || {}).forEach(function (k) {
        if (k === "text") it.text = String(patch.text || "").slice(0, 120000);
        else if (k === "sec") it.sec = Number(patch.sec) || 0;
        else if (k === "instruction") it.instruction = clean(patch.instruction, 1200);
        else if (k === "status" || k === "model" || k === "note" || k === "kind") it[k] = patch[k];
      });
      it.endedAt = Date.now();
      return it;
    });
    write(list);
    return hit;
  }

  function get(id) {
    return read().filter(function (it) { return it.id === id; })[0] || null;
  }

  function dayKey(ts) {
    var d = new Date(ts || Date.now());
    var p = function (n) { return ("0" + n).slice(-2); };
    return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate());
  }

  function all() { return read(); }

  function today() {
    var k = dayKey();
    return read().filter(function (it) { return it.day === k || dayKey(it.at) === k; });
  }

  function counts() {
    var list = read(), k = dayKey();
    var out = { today: 0, all: list.length, running: 0, queued: 0, done: 0, failed: 0 };
    list.forEach(function (it) {
      if (dayKey(it.at) === k) out.today++;
      if (it.status === "running") out.running++;
      if (it.status === "queued") out.queued++;
      if (it.status === "done") out.done++;
      if (it.status === "failed" || it.status === "stopped") out.failed++;
    });
    return out;
  }

  function queued() {
    return read().filter(function (it) { return it.status === "queued"; }).reverse();
  }

  function clear() { write([]); }

  function fmt(ts) {
    var d = new Date(ts);
    var p = function (n) { return ("0" + n).slice(-2); };
    return p(d.getHours()) + ":" + p(d.getMinutes());
  }

  function fmtDay(ts) {
    var d = new Date(ts);
    return (d.getMonth() + 1) + "/" + d.getDate();
  }

  global.CPT_JOBS = {
    add: add, update: update, get: get, all: all, today: today, counts: counts,
    queued: queued, clear: clear, dayKey: dayKey, fmtTime: fmt, fmtDay: fmtDay, emit: emit
  };
})(window);
