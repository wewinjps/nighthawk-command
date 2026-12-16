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
      ".dcp-f{font-size:11px;color:#7E8DA4;margin-top:10px}",
      ".dcp-focus{position:sticky;top:0;z-index:60;display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 14px;background:linear-gradient(90deg,rgba(255,190,80,.22),rgba(255,92,114,.14));border-bottom:1px solid rgba(255,190,80,.45);font-size:12.5px;color:#FFE0B0;backdrop-filter:blur(6px)}",
      ".dcp-focus b{font-size:13px;color:#FFD08A;white-space:nowrap}",
      ".dcp-fx-sub{color:#C9D3E2;font-size:11.5px}",
      ".dcp-fx-q{margin-left:auto;font-size:11px;padding:2px 9px;border-radius:999px;background:rgba(255,92,114,.2);border:1px solid rgba(255,92,114,.45);color:#FFB3BF;white-space:nowrap}",
      ".dcp-fx-apps{display:flex;gap:6px;flex-wrap:wrap;font-size:11px;color:#AFC0D6}",
      ".dcp-fx-app{padding:1px 7px;border-radius:999px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12)}",
      ".dcp-fx-how{font-size:10.5px;color:#8FA1B8;width:100%}"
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

  /* 🏆 집중 모드 배너 — 화면 맨 위에 붙는다(대표 지시 #43238·#43256: "전 앱 공모전 100% 집중").
     꺼져 있으면 배너도 사라진다(contest_only=false). */
  function focusBanner(board) {
    var f = (board && board.focus) || {};
    var box = document.getElementById("dcpFocus");
    if (!f.contest_only) { if (box) box.remove(); return; }
    if (!box) {
      box = document.createElement("div");
      box.id = "dcpFocus";
      box.className = "dcp-focus";
      var body = document.body;
      body.insertBefore(box, body.firstChild);
    }
    var apps = (f.apps || []).slice(0, 6).map(function (a) {
      return '<span class="dcp-fx-app">' + esc(a.emoji || "") + " " + esc(a.name || "") + "</span>";
    }).join("");
    var q = ((board && board.approval_queue) || []).length;
    box.innerHTML = '<b>🏆 전 앱 공모전 100% 집중 가동 중</b>' +
      '<span class="dcp-fx-sub">일반 작업(블로그·전자책·쿠팡·제휴·유튜브) 일시 중지 · 승인 전 제출·발송·게시 금지</span>' +
      '<span class="dcp-fx-q">대표 확인 대기 ' + esc(String(q)) + "건</span>" +
      '<div class="dcp-fx-apps">' + apps + "</div>" +
      '<span class="dcp-fx-how">되돌리기: data/focus-mode.json → contest_only=false</span>';
  }

  /* 대표 확인 목록 — 완성본·제출 준비가 끝난 건만. 여기서 승인 버튼은 만들지 않는다(사람 기록). */
  function approvalBox(board) {
    var host = document.querySelector("#view-contests");
    if (!host) return;
    var rows = (board && board.approval_queue) || [];
    var box = document.getElementById("dcpApprove");
    if (!rows.length) { if (box) box.remove(); return; }
    if (!box) {
      box = document.createElement("div");
      box.id = "dcpApprove";
      box.className = "dcp";
      var anchor = document.getElementById("dawnContestBoard");
      if (anchor && anchor.nextSibling) host.insertBefore(box, anchor.nextSibling);
      else host.insertBefore(box, host.firstChild);
    }
    var html = '<div class="dcp-h"><b>📤 대표 확인 목록 (' + esc(String(rows.length)) + '건)</b>' +
      '<span class="dcp-sub">피클이 손봐서 올리는 목록 · 승인 전 자동 제출 0건</span></div>' +
      '<div class="dcp-grid">';
    rows.forEach(function (r) {
      html += '<div class="dcp-app"><div class="dcp-app-h"><b>' + esc(r.title) + "</b><em>" + esc(r.d_day || "") + "</em></div>" +
        '<div class="dcp-meta"><span class="dcp-b warn">' + esc(r.status_label || "") + "</span>" +
        '<span class="dcp-b dim">' + esc((r.assigned_to || []).join("·")) + "</span>" +
        (r.prize_text ? '<span class="dcp-b dim">' + esc(String(r.prize_text).slice(0, 28)) + "</span>" : "") +
        "</div>" +
        '<div class="dcp-empty" style="margin-top:6px">' + esc(r.next_action || "") + "</div>" +
        (r.packet ? '<div class="dcp-f">📁 ' + esc(r.packet) + "</div>" : "") +
        "</div>";
    });
    html += "</div>";
    box.innerHTML = html;
  }

  function render(board) {
    css();
    focusBanner(board);
    approvalBox(board);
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
