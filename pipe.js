/* 나이트호크 — 4단계 협업 파이프라인 상태바 (2026-12-12c)
   피클 지시·100점 검수 → 캡틴 100점 생성 → 나이트 결과물 발행 → 처리불능·피클 돌파 대기
   data/quality-gate.json 을 그대로 읽어 숫자를 채운다. 24시간 상시 — 60초마다 다시 읽는다. */
(function () {
  'use strict';
  var URL = 'data/quality-gate.json';

  function $(s, r) { return (r || document).querySelector(s); }
  function txt(id, v) { var e = document.getElementById(id); if (e) e.textContent = v; }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function paint(g) {
    if (!g || !g.counts) return;
    var c = g.counts;
    txt('pipeBrief', c.scored + '건');
    txt('pipeGen', c.regenerate + '건');
    txt('pipePub', c.perfect + '건');
    txt('pipeBlk', c.blocked + '건');
    var blk = document.querySelector('.pipe-step[data-stage="blocked"]');
    if (blk) blk.classList.toggle('has-block', c.blocked > 0);
    var when = $('#pipeWhen');
    if (when) when.textContent = (g.updated_at || '').replace('T', ' ').slice(0, 16) + ' 기준';
    var rule = $('#pipeRule');
    if (rule && g.rule) rule.textContent = g.rule;

    var box = $('#pipeBlockedList');
    if (!box) return;
    var items = (g.regen || []).slice(0, 3).map(function (r) {
      return '<li class="pipe-regen">↻ 캡틴 재생성 ' + esc(r.score) + '점 · ' + esc(r.title) +
        '<small>' + esc((r.missing || []).join(' · ')) + '</small></li>';
    });
    fetch('data/blocked-for-pickle.json?t=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (q) {
        var rows = (q.items || []).slice(0, 6).map(function (it) {
          return '<li><b>' + esc(it.platform) + '</b> ' + esc(it.title) +
            '<small>' + esc(it.reason) + ' · <code>' + esc(it.fix_cmd) + '</code></small></li>';
        });
        box.innerHTML = '<div class="pipe-blocked-h">🥒 피클이 뚫을 건 (' + (q.count || 0) + ')</div>' +
          ((rows.length || items.length)
            ? '<ul>' + items.join('') + rows.join('') + '</ul>'
            : '<p class="pipe-none">지금 막힌 건이 없습니다. 24시간 상시 감시 중입니다.</p>');
      })
      .catch(function () {
        box.innerHTML = items.length ? '<ul>' + items.join('') + '</ul>' : '';
      });
  }

  function load() {
    fetch(URL + '?t=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(paint)
      .catch(function () {});
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', load);
  else load();
  setInterval(load, 60000);
})();
