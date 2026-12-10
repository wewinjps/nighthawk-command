/* 📰 무인 자동 수익 콘텐츠 — GitHub Actions 가 만든 data/auto-content.json 을 그린다. */
(function () {
  "use strict";
  var CACHE_KEY = "nh.content.v1";
  var $ = function (s) { return document.querySelector(s); };

  function safeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function safeSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function inline(s) {
    return esc(s)
      .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
      .replace(/`(.+?)`/g, "<code>$1</code>");
  }
  function mdToHtml(md) {
    var lines = String(md || "").split("\n");
    var out = [];
    var i = 0;
    while (i < lines.length) {
      var l = lines[i];
      if (/^\s*\|/.test(l)) {
        var rows = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) { rows.push(lines[i]); i++; }
        var cells = rows.filter(function (r) { return !/^\s*\|[\s|:-]+\|\s*$/.test(r); })
          .map(function (r) {
            return r.trim().replace(/^\||\|$/g, "").split("|").map(function (c) { return c.trim(); });
          });
        if (cells.length) {
          var html = "<div class=\"tblwrap\"><table><thead><tr>";
          cells[0].forEach(function (c) { html += "<th>" + inline(c) + "</th>"; });
          html += "</tr></thead><tbody>";
          cells.slice(1).forEach(function (r) {
            html += "<tr>" + r.map(function (c) { return "<td>" + inline(c) + "</td>"; }).join("") + "</tr>";
          });
          out.push(html + "</tbody></table></div>");
        }
        continue;
      }
      if (/^\s*[-*]\s+/.test(l)) {
        var items = [];
        while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*]\s+/, "")); i++;
        }
        out.push("<ul>" + items.map(function (x) { return "<li>" + inline(x) + "</li>"; }).join("") + "</ul>");
        continue;
      }
      if (/^\s*\d+\.\s+/.test(l)) {
        var oitems = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          oitems.push(lines[i].replace(/^\s*\d+\.\s+/, "")); i++;
        }
        out.push("<ol>" + oitems.map(function (x) { return "<li>" + inline(x) + "</li>"; }).join("") + "</ol>");
        continue;
      }
      if (!l.trim()) { i++; continue; }
      out.push("<p>" + inline(l) + "</p>");
      i++;
    }
    return out.join("");
  }

  function render(d) {
    var head = $("#contentWhen");
    if (head) {
      head.textContent = (d.edition || "") + " · " + (d.runner === "github-actions" ? "무인 생성" : "수동 생성");
    }
    var note = $("#contentHow");
    if (note) note.textContent = d.how || "";
    var box = $("#contentFeed");
    if (!box) return;
    box.innerHTML = "";
    (d.items || []).forEach(function (it) {
      var card = document.createElement("article");
      card.className = "feedcard";
      var cta = (it.cta || []).map(function (c, idx) {
        return '<a class="cta' + (idx === 0 ? " primary" : "") + '" href="' + esc(c.url) + '" target="_blank" rel="noopener">' +
          esc(c.label) + " ↗</a>";
      }).join("");
      card.innerHTML = '<div class="feed-head"><span class="fkind">' + esc(it.kind) + "</span>" +
        "<h4>" + esc(it.title) + "</h4></div>" +
        '<div class="feed-body">' + mdToHtml(it.body) + "</div>" +
        '<div class="feed-cta">' + cta + "</div>";
      if (window.NH_ITEM) window.NH_ITEM.attach(card, window.NH_ITEM.fromFeed(it, d.edition));
      box.appendChild(card);
    });
    var legal = $("#contentLegal");
    if (legal) {
      legal.textContent = (d.notice || "") + " (금칙어 검사: 위험 표현 " + ((d.legal && d.legal.hits) || []).length + "건)";
    }
    renderOpps(d.opportunities || []);
  }

  function renderOpps(list) {
    var box = $("#contentOpps");
    if (!box) return;
    if (!list.length) { box.innerHTML = ""; return; }
    box.innerHTML = '<div class="opps-title">🔍 다분야 발굴 각도 <span>6시간마다 3개씩 돌아갑니다</span></div>';
    list.forEach(function (o) {
      var card = document.createElement("article");
      card.className = "opp";
      card.innerHTML = '<div class="opp-top"><span class="opp-dom">' + esc(o.domain) + "</span></div>" +
        '<p class="opp-angle">' + esc(o.angle) + "</p>" +
        '<div class="opp-row"><b>첫 단계</b><span>' + esc(o.first_step) + "</span></div>" +
        '<div class="opp-row"><b>0원 이유</b><span>' + esc(o.why_free) + "</span></div>" +
        (o.where ? '<a class="cta" href="' + esc(o.where) + '" target="_blank" rel="noopener">관련 페이지 열기 ↗</a>' : "");
      if (window.NH_ITEM) window.NH_ITEM.attach(card, window.NH_ITEM.fromOpp(o));
      box.appendChild(card);
    });
  }

  function load() {
    fetch("data/auto-content.json?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) { safeSet(CACHE_KEY, JSON.stringify(d)); render(d); })
      .catch(function () {
        var raw = safeGet(CACHE_KEY);
        if (raw) { try { render(JSON.parse(raw)); return; } catch (e) {} }
        var box = $("#contentFeed");
        if (box) box.innerHTML = '<p class="hint">첫 무인 생성이 끝나면 여기에 오늘의 콘텐츠가 채워집니다.</p>';
      });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
  setInterval(load, 30 * 60 * 1000);
})();
