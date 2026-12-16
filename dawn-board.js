/* 🏆 공모전 최우선 1순위 보드 — data/dawn-contests-board.json 을 읽어 '앱별 1순위·승인 대기'를 보여준다.
   2026-12-16 대표 지시 #42863·#42879·#43060: "가장 우선적으로 전체 앱에 공모전 다 추려서 가동시켜",
   "공모전 작품은 만들면 내게 보여줘 그리고 승인받고 올려".

   · 이 파일은 화면만 담당한다(값은 공개 JSON 만 읽고, 아무것도 쓰지 않는다).
   · 승인 버튼은 두지 않는다 — 대표 승인은 사람이 남기는 기록이고, 화면에서 자동으로 만들면 안 된다.
   · 값은 전부 textContent 또는 esc() 로만 넣는다. */
(function () {
  "use strict";
  if (window.NH_DAWN_BOARD) return;
  window.NH_DAWN_BOARD = true;

  var BASE = "data/dawn-contests-board.json";
  var ID = "dawnContestBoard";

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function css() {
    if (document.getElementById("dcpCss")) return;
    var st = document.createElement("style");
    st.id = "dcpCss";
    st.textContent = [
      ".dcp{margin:0 0 14px;border:1px solid rgba(255,190,80,.38);border-radius:16px;background:linear-gradient(180deg,rgba(255,190,80,.10),rgba(255,190,80,.02));padding:14px 16px}",
      ".dcp-h{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:0 0 10px}",
      ".dcp-h b{font-size:15px;color:#FFD08A}",
      ".dcp-h span.dcp-sub{font-size:11.5px;color:#93A4BD}",
      ".dcp-pill{margin-left:auto;font-size:11.5px;padding:3px 10px;border-radius:999px;background:rgba(255,92,114,.16);border:1px solid rgba(255,92,114,.42);color:#FF9AA9}",
      ".dcp-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px}",
      ".dcp-app{background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.08);border-radius:12px;padding:10px 12px;min-width:0}",
      ".dcp-app-h{display:flex;align-items:center;gap:6px;font-size:12.5px;margin:0 0 6px}",
      ".dcp-app-h b{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}",
      ".dcp-app-h em{font-style:normal;font-size:11px;color:#93A4BD}",
      ".dcp-top{font-size:12.5px;line-height:1.55;color:#E8EEF6;min-height:34px}",
      ".dcp-meta{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:6px}",
      ".dcp-b{font-size:10.5px;padding:2px 7px;border-radius:999px;background:rgba(124,232,176,.14);border:1px solid rgba(124,232,176,.34);color:#7FE0A8;white-space:nowrap}",
      ".dcp-b.warn{background:rgba(255,92,114,.14);border-color:rgba(255,92,114,.36);color:#FF9AA9}",
      ".dcp-b.dim{background:rgba(255,255,255,.05);border-color:rgba(255,255,255,.12);color:#93A4BD}",
      ".dcp-empty{font-size:12px;color:#7E8DA4}",
      ".dcp-f{font-size:11px;color:#7E8DA4;margin-top:10px}"
    ].join("");
    (document.head || document.documentElement).appendChild(st);
  }

  function fmt(n) {
    if (n == null || n === "" || isNaN(Number(n))) return "—";
    return Number(n).toLocaleString("ko-KR");
  }

  function badge(item) {
    var st = String(item.status || "");
    if (item.approved) return { t: "승인 완료", c: "" };
    if (st === "completed_awaiting_approval") return { t: "승인 대기", c: "warn" };
    if (st === "ready_for_creation") return { t: "제작 착수", c: "" };
    return { t: item.status_label || "진행", c: "dim" };
  }

  function render(board) {
    css();
    var host = document.querySelector("#view-contests");
    if (!host) return;
    var box = document.getElementById(ID);
    if (!box) {
      box = document.createElement("div");
      box.id = ID;
      box.className = "dcp";
      // 화면 머리(view-head) 바로 아래, 지적재산권 카드보다 위 — 공모전은 이 화면의 첫 번째 일이다.
      var head = host.querySelector(".view-head");
      if (head && head.nextSibling) host.insertBefore(box, head.nextSibling);
      else host.insertBefore(box, host.firstChild);
    }
    var c = (board && board.counts) || {};
    var rows = (board && board.by_app) || [];
    var html = '<div class="dcp-h"><b>🏆 공모전 최우선 1순위</b>' +
      '<span class="dcp-sub">승인 대기 → 제작 순 · 승인 전 제출·발송·게시 금지</span>' +
      (c.awaiting_approval ? '<span class="dcp-pill">승인 대기 ' + esc(fmt(c.awaiting_approval)) + "건</span>" : "") +
      "</div>";

    if (!rows.length) {
      html += '<div class="dcp-empty">공모전 배정 파일(data/dawn-contests.json)을 읽는 중입니다 — 무인 회차가 한 번 돌면 표시됩니다.</div>';
    } else {
      html += '<div class="dcp-grid">';
      rows.forEach(function (r) {
        var top = r.top;
        html += '<div class="dcp-app"><div class="dcp-app-h"><span>' + esc(r.emoji) + "</span><b>" +
          esc(r.name) + "</b><em>1순위 " + esc(fmt(r.assigned)) + "</em></div>";
        if (top) {
          var b = badge(top);
          html += '<div class="dcp-top">' + esc(top.d_day || "") + " · " + esc(top.title) + "</div>" +
            '<div class="dcp-meta"><span class="dcp-b ' + b.c + '">' + esc(b.t) + "</span>" +
            (r.ready_for_creation ? '<span class="dcp-b dim">제작 ' + esc(fmt(r.ready_for_creation)) + "</span>" : "") +
            (r.awaiting_approval ? '<span class="dcp-b dim">승인 대기 ' + esc(fmt(r.awaiting_approval)) + "</span>" : "") +
            "</div>" +
            '<div class="dcp-empty" style="margin-top:6px">' + esc(top.next_action || "") + "</div>";
        } else {
          html += '<div class="dcp-empty">' + esc(r.note || "배정된 1순위 공모전 없음") + "</div>";
        }
        html += "</div>";
      });
      html += "</div>";
      html += '<div class="dcp-f">1순위 ' + esc(fmt(c.priority)) + "건 · 전체 " + esc(fmt(c.total)) +
        "건 · 차단 " + esc(fmt(c.blocked)) + " · 기출품 " + esc(fmt(c.done)) +
        " — 완성본은 대표 확인 목록에만 쌓이고 자동 제출은 0건입니다.</div>";
    }
    box.innerHTML = html;
  }

  function load() {
    fetch(BASE + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(render)
      .catch(function () { /* 파일이 없거나 오프라인이면 조용히 넘긴다 */ });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
  // 공모전 화면으로 들어올 때 한 번 더 새로 읽는다(무인 회차가 방금 만든 값을 바로 보게).
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (t && t.closest && t.closest('[data-scroll="view-contests"]')) setTimeout(load, 60);
  });
})();
