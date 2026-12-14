/*! 캡틴 AI · 자율 에이전트 2.1 (2026-12-12) — 2-V3 기본 화면
 *  · 이 앱을 열면 곧바로 이 화면이 기본으로 뜬다(버튼 클릭 없음). 일반 대화는 상단 '💬 일반 대화'로 전환한다.
 *  · 인사·짧은 질문은 6단계를 돌리지 않고 한 번에 짧게 답한다(빠른 답변).
 *  6단계 루프 — 이해 → 계획 → 실행 → 관찰 → 검증 → 복구
 *  · 비용 0원: 앱이 이미 쓰는 무료 엔진(Gemini·Groq·OpenRouter·무키 백업)만 호출한다.
 *  · 키 평문 저장·노출 0건: 이 파일은 키를 읽지도 쓰지도 않는다. 엔진 호출은 앱 본체에 맡긴다.
 *  · 관리자 영역과 분리: 일반 화면에서만 열리는 사용자 기능이며 관리자 모드와 상태를 공유하지 않는다.
 *  · 권리: 이 파일의 저작권·사용권은 창작자(장평세 / MoneyArchiveLab)에게 있다.
 *  · 화면에 넣는 모든 값은 textContent 또는 앱의 마크다운 변환기(이스케이프 선행)로만 넣는다.
 */
(function () {
  "use strict";
  if (window.__CAPTAIN_AGENT__) return;
  window.__CAPTAIN_AGENT__ = "2.1.0";

  var VERSION = "3.2";
  var NS = "mas.agent.";
  var K = { prefs: NS + "prefs", last: NS + "last", hooks: NS + "hooks", hist: NS + "hist", screen: NS + "screen" };
  var RUN_LABEL = "바로 실행";      // 인사는 바로 답하고, 작업은 6단계로 — 버튼 하나로 둘 다
  var SCREEN = "agent";             // 이번 세션에서 고른 화면(기본은 에이전트)
  var GATE_SCORE = 78;          // 품질 게이트 통과 기준(100점)
  var MAX_REPAIR = 3;           // 단계별 재시도 상한
  var MAX_STEPS = 5;

  /* ── 브랜드 ────────────────────────────────────────────────────────────────
     이 파일 하나를 두 앱이 같이 쓴다(캡틴 AI · 새벽엔진 믿음AI).
     화면 이름은 호스트 페이지가 window.AGENT_BRAND 로 정한다 — 파일은 그대로 둔다.
       캡틴 AI  : (설정 없음)            → 캡틴 AI · 나이트호크
       새벽엔진 : {ai:"믿음AI", …}       → 믿음AI · 새벽엔진 */
  var BRAND = (function () {
    var b = (window.AGENT_BRAND && typeof window.AGENT_BRAND === "object") ? window.AGENT_BRAND : {};
    return {
      ai: b.ai || "캡틴 AI",
      aiShort: b.aiShort || (b.ai ? b.ai.replace(/\s*AI$/i, "") : "캡틴"),
      sys: b.sys || "나이트호크",
      sysFull: b.sysFull || ((b.sys || "나이트호크") + " AI 커맨드 센터"),
      prod: b.prod || "나이트"
    };
  })();
  /* 화면·프롬프트에 나가는 문자열의 이름만 바꾼다(데이터 키·저장소 키는 건드리지 않는다). */
  function bn(s) {
    return String(s == null ? "" : s)
      .replace(/나이트호크 AI 커맨드 센터/g, BRAND.sysFull)
      .replace(/나이트호크/g, BRAND.sys)
      .replace(/캡틴 AI/g, BRAND.ai)
      .replace(/캡틴/g, BRAND.aiShort)
      .replace(/나이트/g, BRAND.prod);
  }
  function bnMessages(msgs) {
    return (msgs || []).map(function (m) {
      return { role: m.role, content: bn(m.content) };
    });
  }
  /* 첨부 사진의 inlineData — 회차 1단계(이해)에서만 실어 보낸다(비용·지연 0원 유지). */
  var RUN_IMAGES = [];

  /* ═════════ 🧠 영구 장기 기억 긁고 (Persistent Memory Vault) ═════════
     대표 지시(2026-12-13): “주요 결정·필수사항을 긁어 두고 새 창에서도 자동 주입.”
     · 저장: localStorage `cap.vault.v1` (이 기기 전용 · 키·개인정보 저장 안 함)
     · 주입: 모든 AI 호출의 system 앞에 [긁고 규칙] + 최근 결정 요약을 붙인다.
     · 12대 필수사항은 사용자가 지우지 않는 한 항상 남는다(공개 화면용 일반 규칙). */
  var VAULT_KEY = "cap.vault.v1";
  var VAULT_RULES = [
    "쿠팡(쿠팡파트너스+동종 제휴) 긁은 본문과 댓글창 둘 다에 클릭되는 https 링크를 넣는다.",
    "상품·주제는 실수요·판매 인기순으로 고른다(확인된 순위만, 추측 금지).",
    "개인 생활(가족 사업·근무 매장·부동산·계좌·실명)의 상업화 0건.",
    "공개 산출물에 피클 홍보·친구추천 문구 0건.",
    "중국계 AI 모델 0건 — 미국·유럽 무료 모델만 쓴다.",
    "0원 원칙 — 결제·구독 없이 끝낸다.",
    "저작권 안전 — 남의 글·이미지 복제 금지, 인용은 짧게.",
    "결과물의 권리는 창작자(장평세·법인)에게 100% 귀속.",
    "근거 없는 숫자·일정·가격은 '확인 필요'로 둔다.",
    "공모전·지원사업 권리 이전형 조항이면 대표 승인 전 제출·서명 금지.",
    "앱 밖 실행(로그인·결제·발행·전화)은 직접 하지 않고 인계 지시서로 넘긴다.",
    "공개 화면에는 실명 대신 가명(김하늘)을 쓴다."
  ];
  var Vault = (function () {
    var d = lsGet(VAULT_KEY, null);
    if (!d || typeof d !== "object" || !Array.isArray(d.rules)) {
      d = { schema: 1, rules: VAULT_RULES.slice(), decisions: [], learned: [], updated_at: "" };
    }
    if (!Array.isArray(d.decisions)) d.decisions = [];
    if (!Array.isArray(d.learned)) d.learned = [];
    function save() { d.updated_at = new Date().toISOString(); lsSet(VAULT_KEY, d); }
    function addDecision(dec) {
      var g = clip(plain(dec && dec.goal || ""), 120);
      if (!g) return;
      d.decisions = ([{ goal: g, deliverable: clip(plain(dec.deliverable || ""), 60), score: dec.score || null, at: new Date().toISOString() }]
        .concat(d.decisions.filter(function (x) { return x.goal !== g; }))).slice(0, 24);
      save();
    }
    function learn(rule) {
      var r = clip(plain(rule || ""), 160);
      if (!r || r.length < 6) return false;
      if (d.learned.some(function (x) { return x.rule === r; })) return false;
      d.learned = [{ rule: r, at: new Date().toISOString() }].concat(d.learned).slice(0, 20);
      save(); return true;
    }
    return { all: function () { return d; }, rules: function () { return d.rules.slice(); },
             decisions: function () { return d.decisions.slice(); }, learned: function () { return d.learned.slice(); },
             addDecision: addDecision, learn: learn, save: save,
             clear: function () { d = { schema: 1, rules: VAULT_RULES.slice(), decisions: [], learned: [], updated_at: new Date().toISOString() }; lsSet(VAULT_KEY, d); } };
  })();
  function vaultBlock() {
    var L = ["[장기 기억 긁고 — 항상 지킨다]"];
    Vault.rules().slice(0, 12).forEach(function (r, i) { L.push((i + 1) + ". " + r); });
    var dec = Vault.decisions().slice(0, 5);
    if (dec.length) L.push("[최근 확정 결정] " + dec.map(function (x) { return x.goal; }).join(" / "));
    var lr = Vault.learned().slice(0, 5);
    if (lr.length) L.push("[사용자가 알려준 규칙] " + lr.map(function (x) { return x.rule; }).join(" / "));
    return L.join("\n");
  }

  /* ═════════ 💰 전환율·컴플라이언스 자동 부스터 ═════════
     결과물을 내보내기 직전에 후킹 첫 문장·본문+댓글 링크·공정위 문구·다국어 해시태그·
     개인생활 0건 검사를 자동 적용한다(수익·제휴·SNS 결과물). 작성 품질은 건드리지 않고 빠진 것만 채운다. */
  var AFF_RX = /(쿠팡|파트너스|제휴|어필리에이트|아마존|알리|직구|K-상품|리틀리|제휴\s*링크)/;
  var FTC_KO = "이 글은 쿠팡파트너스·동종 제휴 활동의 일환으로, 구매 시 일정액의 수수료를 받을 수 있습니다.";
  var PERSONAL_RX = /(그린마트|진주면사무소|국시집|국수집|서대구로|위즈덤\s*501|349-0206-1524|7000-1858-7209|010-?9101-?3262)/;
  var PICKLE_PROMO_RX = /(피클\s*(추천|초대|친구)|pickle\.com\/i\/|3VKG6LFQJ482)/i;
  function boostCompliance(text, ctx) {
    var s = String(text == null ? "" : text);
    var hay = String((ctx && ctx.task) || "") + " " + String((ctx && ctx.step) || "") + " " + s.slice(0, 600);
    var notes = [];
    if (PERSONAL_RX.test(s)) {
      s = s.replace(new RegExp(PERSONAL_RX.source, "g"), "[개인 생활 정보 삭제됨]");
      notes.push("개인생활 상업화 문구 제거");
    }
    if (PICKLE_PROMO_RX.test(s)) {
      s = s.replace(new RegExp(PICKLE_PROMO_RX.source, "gi"), "[홍보 문구 삭제됨]");
      notes.push("피클 홍보 문구 제거");
    }
    if (AFF_RX.test(hay)) {
      if (FTC_KO.indexOf("일정액") >= 0 && !/쿠팡\s*파트너스.*수수료|제휴.*수수료/.test(s)) {
        s = s.trimEnd() + "\n\n> " + FTC_KO;
        notes.push("공정위 고지 추가");
      }
      var links = s.match(/https?:\/\/[^\s)\]\"'<>]+/g) || [];
      if (links.length < 2 || !/댓글|comment/i.test(s)) {
        var link = links[0] || (ctx && ctx.link) || "https://litt.ly/moneyarchivelab";
        s = s.trimEnd() + "\n\n🔗 본문 링크: " + link + "\n💬 댓글창 링크(첫 댓글·고정 댓글): " + link +
          "\n(가격·배송은 상품 페이지 기준)";
        notes.push("본문+댓글 링크 추가");
      }
      if (!/#\S+/.test(s)) {
        s = s.trimEnd() + "\n\n#쿠팡파트너스 #K상품 #직구 #온라인쇼핑 #쿠팡추천 #affiliate #kbeauty #shorts";
        notes.push("다국어 해시태그 추가");
      }
    }
    if (notes.length && ctx && ctx.run) { try { ctx.run.boost = notes; } catch (e) {} }
    return { text: s, notes: notes };
  }

  /* ═════════ 🛠️ ReAct 10항목 자체 채점 (Plan → Search → Verify → Package) ═════════
     통과 기준(품질 게이트)과 별개로, 결과물이 '나가도 되는 상태'인지 10가지를 본다. */
  function checklist10(text, ctx) {
    var s = String(text == null ? "" : text);
    var task = String((ctx && ctx.task) || "");
    var items = [];
    function put(label, ok, note) { items.push({ label: label, ok: !!ok, note: note || "" }); }
    var words = task.replace(/[^\w가-힣\s]/g, " ").split(/\s+/).filter(function (w) { return w.length >= 2; }).slice(0, 12);
    var hit = words.filter(function (w) { return s.indexOf(w) >= 0; }).length;
    put("요구 충족", !words.length || hit >= Math.max(1, Math.ceil(words.length * 0.4)), hit + "/" + words.length);
    put("분량·구체성", s.replace(/\s/g, "").length >= 220, s.replace(/\s/g, "").length + "자");
    put("구조", /(^|\n)\s*(#{1,3}\s|[-*•]\s|\d+[.)]\s|\|)/.test(s));
    put("실행 가능성", /(단계|순서|방법|지금|오늘|클릭|눌러|넣기|올리기)/.test(s));
    put("근거·출처", /(출처|https?:\/\/|확인 필요|기준|공식)/.test(s));
    var aff = AFF_RX.test(task + " " + s.slice(0, 400));
    put("전환 경로", aff ? (s.match(/https?:\/\//g) || []).length >= 2 : /(https?:\/\/|다운로드|구매|신청)/.test(s));
    put("법적·공정위", !BANNED.some(function (b) { return b.re.test(s); }) && (!aff || /수수료|고지/.test(s)));
    put("개인정보·비밀", !SECRETS.some(function (p) { return has(p.re, s); }) && !PIIS.some(function (p) { return has(p.re, s); }));
    put("개인생활·피클홍보 0건", !PERSONAL_RX.test(s) && !PICKLE_PROMO_RX.test(s));
    put("문장 품질", repeatScore(s) >= 4 && !HOLLOW.some(function (re) { return re.test(s); }));
    var pass = items.filter(function (x) { return x.ok; }).length;
    return { pass: pass, total: items.length, items: items };
  }


  /* ═══════════════════════════ 0. 작은 도구 ═══════════════════════════ */
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, txt) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (txt != null) n.textContent = bn(String(txt));
    return n;
  }
  function pad2(n) { return (n < 10 ? "0" : "") + n; }
  function hhmmss(t) { var d = new Date(t); return pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ":" + pad2(d.getSeconds()); }
  function dur(ms) { return ms >= 1000 ? (ms / 1000).toFixed(1) + "초" : Math.round(ms) + "ms"; }
  function lsGet(k, fb) { try { var v = localStorage.getItem(k); return v == null ? fb : JSON.parse(v); } catch (e) { return fb; } }
  function lsSet(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } }
  function clip(s, n) { s = String(s == null ? "" : s); return s.length > n ? s.slice(0, n) + "…" : s; }
  function has(re, s) { re.lastIndex = 0; var r = re.test(String(s || "")); re.lastIndex = 0; return r; }
  function fail(kind, msg, extra) {
    var e = new Error(msg || kind); e.kind = kind; if (extra) { for (var k in extra) e[k] = extra[k]; } return e;
  }
  function abortErr() { return fail("aborted", "사용자가 멈췄습니다."); }

  /* ═══════════════════════════ 1. 위험·법적·보안 규칙 ═══════════════════════════
     되돌리기 어려운 일(승인 게이트) / 쓸 수 없는 보증 표현(품질 감점) / 새면 안 되는 값(가림). */
  var RISK = [
    { id: "pay", label: "결제·송금·이체", re: /(결제|결재|송금|이체|입금|출금|충전|구매|주문|카드\s*결제|페이팔|계좌\s*이동)/ },
    { id: "pub", label: "외부 게시·발송", re: /(게시|발행|업로드|포스팅|전송|발송|보내기|공개|댓글\s*작성)/ },
    { id: "acc", label: "계정·비밀번호", re: /(비밀번호|패스워드|암호|로그인|인증번호|OTP|2단계\s*인증|회원가입|계정\s*(생성|삭제|변경))/ },
    { id: "pii", label: "개인정보 전송", re: /(주민등록|주민번호|계좌번호|전화번호|휴대폰\s*번호|집\s*주소|개인정보|여권번호|운전면허)/ },
    { id: "del", label: "삭제·취소·해지", re: /(삭제|취소|해지|탈퇴|폐기|환불|예약\s*취소)/ }
  ];
  function risksIn(text) {
    var t = String(text || "");
    return RISK.filter(function (r) { return r.re.test(t); });
  }

  var BANNED = [
    { re: /원금\s*보장/, label: "원금 보장" },
    { re: /(수익|이익)\s*보장/, label: "수익 보장" },
    { re: /확정\s*(수익|수익률)/, label: "확정 수익" },
    { re: /무조건\s*(오릅|오른|수익|성공|합격|당첨|1등)/, label: "무조건 보장" },
    { re: /100%\s*(보장|성공|합격|당첨|수익|환불)/, label: "100% 보장" },
    { re: /(부작용\s*(이|가)?\s*없|완치|치료\s*효과)/, label: "의료 효능 단정" },
    { re: /(합격|당선|입상|1등)\s*(을)?\s*(보장|확실)/, label: "당선·입상 보장" },
    { re: /(최저가|최고가|업계\s*1위)\s*보장/, label: "최저가 보장" },
    { re: /손실\s*(이|가)?\s*없(습니다|음|다|어요)/, label: "손실 없음 단정" }
  ];
  var HOLLOW = [
    /최선을\s*다하겠/, /도움이\s*(되었|되셨|될\s*것)/, /추가로\s*(궁금|필요)한\s*(점|사항)/,
    /말씀\s*주시면/, /물론입니다/, /결론적으로\s*말씀드리면/, /제가\s*도와드릴/, /아래와\s*같이\s*안내\s*드립니다/
  ];
  var SECRETS = [
    { re: /AIza[0-9A-Za-z_\-]{20,}/g, label: "구글 API 키" },
    { re: /gsk_[0-9A-Za-z]{20,}/g, label: "Groq 키" },
    { re: /sk-or-v1-[0-9a-f]{20,}/g, label: "OpenRouter 키" },
    { re: /sk-[0-9A-Za-z]{24,}/g, label: "API 키" },
    { re: /gh[pousr]_[0-9A-Za-z]{20,}/g, label: "GitHub 토큰" },
    { re: /Bearer\s+[0-9A-Za-z._\-]{24,}/g, label: "인증 토큰" }
  ];
  var PIIS = [
    { re: /\b\d{6}\s*-\s*\d{7}\b/g, label: "주민등록번호" },
    { re: /\b01[016789][-\s]?\d{3,4}[-\s]?\d{4}\b/g, label: "휴대폰 번호" },
    { re: /\b\d{3,6}-\d{2,6}-\d{4,8}\b/g, label: "계좌번호" },
    { re: /\b\d{4}[-\s]\d{4}[-\s]\d{4}[-\s]\d{4}\b/g, label: "카드번호" }
  ];

  /* 화면·로그·복사에 나가는 모든 글자에서 비밀·개인정보를 가린다. */
  function maskText(text) {
    var s = String(text == null ? "" : text), notes = [];
    SECRETS.forEach(function (p) {
      s = s.replace(p.re, function () { if (notes.indexOf(p.label + " 가림") < 0) notes.push(p.label + " 가림"); return "••••••(가림)"; });
    });
    PIIS.forEach(function (p) {
      s = s.replace(p.re, function (m) {
        if (notes.indexOf(p.label + " 가림") < 0) notes.push(p.label + " 가림");
        var t = m.replace(/\s/g, "");
        return t.slice(0, 3) + "••••" + t.slice(-2);
      });
    });
    return { text: s, notes: notes };
  }

  /* 문장이 같은 말을 되풀이하는 비율 → 남은 점수(0~5) */
  function repeatScore(s) {
    var parts = String(s || "").split(/[.。!?\n]/).map(function (x) { return x.trim(); }).filter(function (x) { return x.length >= 12; });
    if (parts.length < 3) return 5;
    var seen = {}, dup = 0;
    parts.forEach(function (p) { seen[p] = (seen[p] || 0) + 1; });
    Object.keys(seen).forEach(function (k) { if (seen[k] > 1) dup += seen[k] - 1; });
    var ratio = dup / parts.length;
    return ratio === 0 ? 5 : ratio <= 0.12 ? 4 : ratio <= 0.25 ? 2 : 0;
  }

  /* 100점 품질 게이트 — 공허한 답변·금칙어·반복·키 노출·개인정보를 자동 채점한다. */
  function scoreAnswer(text) {
    var s = String(text == null ? "" : text);
    var items = [];
    function push(key, label, got, max, note) { items.push({ key: key, label: label, got: Math.max(0, Math.round(got)), max: max, note: note || "" }); }

    var len = s.replace(/\s/g, "").length;
    var a = len >= 380 ? 20 : len >= 220 ? 17 : len >= 140 ? 13 : len >= 70 ? 8 : len > 0 ? 3 : 0;
    if (a >= 13 && /\d/.test(s)) a = Math.min(20, a + 2);
    push("len", "분량·구체성", a, 20, len + "자");

    var lines = s.split(/\n/).filter(function (x) { return x.trim(); });
    var structured = /(^|\n)\s*(#{1,3}\s|[-*•]\s|\d+[.)]\s|\|)/.test(s);
    push("struct", "구조", lines.length >= 3 && structured ? 15 : (lines.length >= 2 && structured) ? 12 : lines.length >= 2 ? 9 : structured ? 8 : 4, 15);

    var hollow = HOLLOW.filter(function (re) { return re.test(s); }).length;
    push("hollow", "공허한 표현", hollow === 0 ? 15 : hollow === 1 ? 10 : hollow === 2 ? 5 : 0, 15, hollow ? hollow + "건" : "");

    var banned = BANNED.filter(function (b) { return b.re.test(s); });
    push("legal", "법적 위험 표현", !banned.length ? 20 : banned.length === 1 ? 10 : banned.length === 2 ? 3 : 0, 20, banned.map(function (b) { return b.label; }).join("·"));

    var sec = SECRETS.filter(function (p) { return has(p.re, s); });
    push("secret", "키·비밀 노출", sec.length ? 0 : 15, 15, sec.map(function (p) { return p.label; }).join("·"));

    var pii = PIIS.filter(function (p) { return has(p.re, s); });
    push("pii", "개인정보", pii.length ? 0 : 10, 10, pii.map(function (p) { return p.label; }).join("·"));

    var rep = repeatScore(s);
    push("repeat", "반복", rep, 5, rep < 5 ? "같은 문장 반복" : "");

    var total = items.reduce(function (n, x) { return n + x.got; }, 0);
    return { score: Math.max(0, Math.min(100, total)), items: items, banned: banned, secrets: sec, pii: pii, hollow: hollow };
  }
  function lostPoints(sc) {
    return sc.items.filter(function (x) { return x.got < x.max; })
      .map(function (x) { return x.label + (x.note ? "(" + x.note + ")" : ""); });
  }

  /* ═══════════════════════════ 2. 어댑터 레지스트리 ═══════════════════════════
     window.CaptainAdapters — ① AI 모델 ② 나이트호크 현황/큐 ③ 외부 웹훅 슬롯 ④ 이관 카드.
     나중에 URL만 넣어 확장: CaptainAdapters.setWebhook("이름", "https://…") 후 계획에서 adapter: "webhook". */
  var Adapters = (function () {
    var map = Object.create(null);
    var kinds = { ai: "AI 모델", data: "데이터", remote: "외부 연결", handoff: "이관" };
    function register(a) {
      if (!a || typeof a.id !== "string" || typeof a.call !== "function") throw fail("bad_adapter", "어댑터 형식이 올바르지 않습니다(id·call 필요).");
      map[a.id] = { id: a.id, kind: a.kind || "ai", label: a.label || a.id, note: a.note || "", call: a.call };
      return a.id;
    }
    function get(id) { return map[id] || null; }
    function list() {
      return Object.keys(map).map(function (k) { var a = map[k]; return { id: a.id, kind: a.kind, kindLabel: kinds[a.kind] || a.kind, label: a.label, note: a.note }; });
    }
    function setWebhook(name, url) {
      var hooks = lsGet(K.hooks, {}) || {};
      if (!name || !url) { delete hooks[name || ""]; lsSet(K.hooks, hooks); return hooks; }
      if (!/^https:\/\/[^\s]+$/i.test(String(url))) throw fail("bad_url", "웹훅 주소는 https:// 로 시작해야 합니다.");
      hooks[String(name)] = String(url); lsSet(K.hooks, hooks); return hooks;
    }
    function webhooks() { return lsGet(K.hooks, {}) || {}; }
    return { register: register, get: get, list: list, setWebhook: setWebhook, webhooks: webhooks, kinds: kinds };
  })();
  window.CaptainAdapters = Adapters;

  /* ── 실시간 라이브 — 4종 상태 파일을 20초마다 다시 읽어 화면·에이전트에 바로 반영 ──
     사용: CaptainLive.start(function (d) { ... }) · CaptainLive.stop() · CaptainLive.once() */
  var CaptainLive = (function () {
    var timer = null, subs = [], last = null, busy = false;
    function fire(d) {
      last = d;
      subs.forEach(function (f) { try { f(d); } catch (e) {} });
    }
    function tick() {
      if (busy || document.hidden) return;
      busy = true;
      nhCollect().then(function (d) { fire(d); }).catch(function () {}).then(function () { busy = false; });
    }
    function start(fn, ms) {
      if (typeof fn === "function" && subs.indexOf(fn) < 0) subs.push(fn);
      if (last) { try { fn(last); } catch (e) {} }
      if (!timer) timer = setInterval(tick, Math.max(10000, ms || 20000));
      tick();
      return CaptainLive;
    }
    function stop() { if (timer) { clearInterval(timer); timer = null; } return CaptainLive; }
    document.addEventListener("visibilitychange", function () { if (!document.hidden) tick(); });
    return { start: start, stop: stop, once: function () { return nhCollect(); }, last: function () { return last; }, files: ["runs-status.json", "engines-status.json", "blocked-for-pickle.json", "pending-publish.json"] };
  })();
  window.CaptainLive = CaptainLive;

  /* ── ② 나이트호크 어댑터 — 4종 상태를 읽어 8트랙·엔진·막힌 건·대기열을 진단한다(읽기 전용) ── */
  var NH_BASE = "https://wewinjps.github.io/nighthawk-command/data/";
  var NH_REPO = "wewinjps/nighthawk-command";
  var NH_WF = "autopilot.yml";

  function nhNum(v, d) { var n = Number(v); return isFinite(n) ? n : (d || 0); }
  function nhGet(file) {
    return fetch(NH_BASE + file + "?t=" + Date.now(), { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }
  /* 4종 파일을 동시에 읽는다 — 하나가 없어도 나머지로 진단한다. */
  async function nhCollect() {
    var files = ["runs-status.json", "engines-status.json", "blocked-for-pickle.json", "pending-publish.json"];
    var res = await Promise.all(files.map(function (f) {
      return nhGet(f).catch(function (e) { return { __err: (e && e.message) || "연결 실패", __file: f }; });
    }));
    var out = { at: Date.now(), runs: res[0], engines: res[1], blocked: res[2], pending: res[3], errors: [] };
    ["runs", "engines", "blocked", "pending"].forEach(function (k, i) {
      if (out[k] && out[k].__err) { out.errors.push(files[i] + " " + out[k].__err); out[k] = null; }
    });
    return out;
  }
  /* 원인 분류 — 실패 문구를 사람이 바로 고칠 수 있는 '원인 + 복구 명령'으로 바꾼다. */
  function nhClassify(msg) {
    var m = String(msg || "").toLowerCase();
    if (/429|rate.?limit|한도|quota|exceeded/.test(m)) return { cause: "한도(429)", fix: "다른 무료 엔진으로 자동 전환됩니다. 5분 뒤 쿨다운이 풀리면 다시 1순위로 복귀 — 별도 조치 없음", auto: true };
    if (/401|403|unauthor|invalid.?api.?key|no.?key|키 없음/.test(m)) return { cause: "키·권한", fix: "GitHub Secrets(vault)에서 해당 키 확인 → scripts/set_secret.py <이름> 로 다시 넣기", auto: false };
    if (/404|no longer available|not found|decommission/.test(m)) return { cause: "모델 소멸", fix: "factory_engines.py 의 AI_ENGINES 에서 그 모델 줄을 빼고 실측( --probe )으로 대체 모델 등록", auto: false };
    if (/timeout|timed out|timeouterror|econn|network|dns|urlopen/.test(m)) return { cause: "네트워크·지연", fix: "해당 엔진을 tier 3 으로 내리고, 동적 라우팅이 빠른 엔진을 먼저 쓰게 둔다(자동)", auto: true };
    if (/빈 응답|reasoning|quality|품질|짧음|반복/.test(m)) return { cause: "출력 품질", fix: "quality_check 기준 미달 — 그 결과는 버려지고 다음 엔진이 씁니다(허접 결과물 0건). 반복되면 tier 를 내립니다", auto: true };
    if (/conflict|non-fast-forward|push|rebase/.test(m)) return { cause: "깃 충돌", fix: "finalize 가 git pull --rebase 로 최대 5회 재시도합니다. 계속되면 워크플로 재실행(workflow_dispatch)", auto: true };
    return { cause: "기타", fix: "워크플로 로그 확인: gh run view --log-failed -R " + NH_REPO, auto: false };
  }

  function nhDiagnose(d, badTracks) {
    var out = [];
    (badTracks || []).slice(0, 4).forEach(function (t) {
      var c = nhClassify(t.error || t.state);
      out.push({ why: "트랙 " + (t.idx || "") + " " + (t.name || "") + " — " + c.cause +
        (t.error ? " (" + clip(String(t.error), 70) + ")" : ""), fix: c.fix });
    });
    var ai = (d.engines && d.engines.ai) || {};
    var list = Array.isArray(ai.engines) ? ai.engines : [];
    list.filter(function (e) { return nhNum(e.fail) > 0 || (e.last_error && String(e.last_error).trim()); })
      .slice(0, 3).forEach(function (e) {
        var c = nhClassify(e.last_error);
        out.push({ why: "엔진 " + (e.label || e.key) + " — " + c.cause + " (" + clip(String(e.last_error || ""), 60) + ")",
                   fix: c.fix });
      });
    var rt = ai.routing || {};
    if (rt.cooling && rt.cooling.length) out.push({ why: "쿨다운 " + rt.cooling.length + "개(" + rt.cooling.slice(0, 3).join(", ") + ")", fix: "자동 복구 중 — 5분 뒤 순위 재계산으로 복귀" });
    if ((d.errors || []).length) out.push({ why: "상태 파일 " + d.errors.length + "개 읽기 실패", fix: "Pages 배포 지연 가능 — 1분 뒤 다시 실행하면 대부분 해소" });
    var pN = d.pending ? (d.pending.items || []).filter(function (x) { return x.status !== "완료"; }).length : 0;
    if (pN > 20) out.push({ why: "대기열 " + pN + "건 적체", fix: "자동 발행 가능분은 회차에서 직행(배포 완료)으로 전환됨 — 남은 건은 로그인 필요분만 blocked-for-pickle 에서 처리" });
    return out;
  }

  function nhReport(d) {
    var L = [];
    var when = new Date(d.at);
    L.push("### 🛰️ 나이트호크 총괄 진단 (읽기 전용)  [나이트] 두뇌→필터 · 4 files");
    L.push("");
    L.push("> 배지 규칙 — [피클] 대화·판단·외부 인증 / [캡틴] 이 앱 생성·검수 / [나이트] 무인 회차·발행");
    L.push("");
    L.push("읽은 시각 " + when.getFullYear() + "-" + pad2(when.getMonth() + 1) + "-" + pad2(when.getDate()) + " " + pad2(when.getHours()) + ":" + pad2(when.getMinutes()) +
      (d.runs && d.runs.generated_at ? " · 회차 기록 " + String(d.runs.generated_at).replace("T", " ").slice(0, 16) : ""));
    L.push("");

    var o = (d.runs && d.runs.overall) || {};
    var tracks = (d.runs && Array.isArray(d.runs.tracks)) ? d.runs.tracks : [];
    var ai = (d.engines && d.engines.ai) || {};
    var bN = d.blocked ? nhNum(d.blocked.count, (d.blocked.items || []).length) : null;
    var pN = d.pending ? (d.pending.items || []).length : null;
    var badTracks = tracks.filter(function (t) { return t && (t.state === "실패" || t.ok === false || (t.error && String(t.error).trim())); });

    var verdict = [];
    if (tracks.length) verdict.push("트랙 " + tracks.filter(function (t) { return t.state === "완료"; }).length + "/" + tracks.length + " 정상");
    if (ai.count || ai.ready) verdict.push("엔진 " + nhNum(ai.ready) + "/" + nhNum(ai.count) + " 연결");
    if (bN !== null) verdict.push("막힌 건 " + bN);
    if (pN !== null) verdict.push("대기열 " + pN);
    L.push("**판정 — " + (verdict.join(" · ") || "상태를 읽지 못했습니다") + "**" + (badTracks.length ? "  ·  ⚠ 트랙 오류 " + badTracks.length + "건" : ""));
    L.push("");

    if (tracks.length) {
      L.push("| 트랙 | 상태 | 진행 | 건수 |");
      L.push("|---|---|---|---|");
      tracks.forEach(function (t) {
        L.push("| " + (t.idx || "") + " " + String(t.name || "") + " | " + (t.state || "?") +
          (t.auto_recovered ? "(자동복구)" : "") + " | " + nhNum(t.percent) + "% | " + nhNum(t.done) + "/" + nhNum(t.target) + " |");
      });
      L.push("");
      if (badTracks.length) {
        L.push("**오류 트랙**");
        badTracks.slice(0, 4).forEach(function (t) { L.push("- " + (t.idx || "") + " " + String(t.name || "") + ": " + clip(String(t.error || t.state || "실패"), 160)); });
      } else L.push("- 오류 트랙: 없음");
      L.push("");
    }

    if (d.engines) {
      var list = Array.isArray(ai.engines) ? ai.engines : [];
      var ready = list.filter(function (e) { return /연결됨|가동/.test(String(e.state || "")); });
      var off = list.filter(function (e) { return /대기|필요|중지|오류|실패/.test(String(e.state || "")); });
      var totalAll = Math.max(list.length, nhNum(ai.count));
      L.push("**엔진** — AI " + ready.length + "/" + totalAll + " 연결 · 전체 " + nhNum(d.engines.engines_ready) + "/" + nhNum(d.engines.engines_total) +
        (off.length ? " · 연결 안 됨 " + off.length + "개(" + off.slice(0, 3).map(function (e) { return String(e.label || e.key || ""); }).join(", ") + ")" : ""));
      var fails = list.filter(function (e) { return nhNum(e.fail) > 0; });
      if (fails.length) L.push("- 최근 실패 기록: " + fails.slice(0, 3).map(function (e) { return (e.label || e.key) + "(" + e.fail + "회·" + clip(e.last_error || "", 40) + ")"; }).join(" · "));
      L.push("");
    }

    if (d.blocked) {
      var bi = (d.blocked.items || []).slice().sort(function (a, b) { return nhNum(b.waited_min) - nhNum(a.waited_min); });
      L.push("**막힌 건(피클 인계) — " + bi.length + "건**");
      bi.slice(0, 3).forEach(function (x) {
        L.push("- " + clip(String(x.title || x.id || ""), 70) + " · " + (x.platform || "") + " · 대기 " + nhNum(x.waited_min) + "분 · 사유: " + clip(String(x.reason || ""), 90));
      });
      if (!bi.length) L.push("- 없음");
      L.push("");
    }

    if (d.pending) {
      var pi = (d.pending.items || []).filter(function (x) { return x && x.status !== "완료"; });
      var urgent = pi.filter(function (x) { return x.urgent; });
      L.push("**대기열(발행 대기) — " + pi.length + "건" + (urgent.length ? " · 급함 " + urgent.length : "") + "**");
      pi.slice(0, 3).forEach(function (x) {
        L.push("- " + clip(String(x.title || x.id || ""), 70) + " · " + (x.platform || "") + " · 상태 " + (x.status || ""));
      });
      if (!pi.length) L.push("- 없음");
      L.push("");
    }

    /* ── 실시간 관제 지능 — 실패/지연의 '원인'을 분류하고 바로 쓸 복구 명령을 붙인다 ── */
    var diag = nhDiagnose(d, badTracks);
    if (diag.length) {
      L.push("**🧠 원인 분류 · 복구안**");
      diag.slice(0, 6).forEach(function (x) { L.push("- " + x.why + " → " + x.fix); });
      L.push("");
    }

    if (d.errors.length) {
      L.push("**읽지 못한 파일**");
      d.errors.forEach(function (e) { L.push("- " + e); });
    }
    L.push("");
    L.push("_실시간: 이 진단은 20초마다 자동 갱신되는 상태 파일을 읽습니다._");
    return L.join("\n");
  }

  Adapters.register({
    id: "nighthawk", kind: "data", label: "나이트호크 총괄 진단",
    note: "runs-status·engines-status·blocked-for-pickle·pending-publish 4종을 읽어 진단합니다(쓰기 없음).",
    call: async function (ctx) {
      var t0 = Date.now();
      var d = await nhCollect();
      var text = nhReport(d);
      var got = 4 - d.errors.length;
      return {
        text: text, data: d,
        engine: { provider: "nighthawk", model: "4 files", label: "나이트호크", ms: Date.now() - t0 },
        verified: got > 0, failmsg: got ? "" : "나이트호크 상태를 읽지 못했습니다"
      };
    }
  });

  /* ── ②-b 나이트호크 원격 실행 — 관리자 모드에서 연결한 PAT가 있을 때만, 승인 게이트 뒤에 ── */
  function patGet() { try { return sessionStorage.getItem("mas.agent.pat") || ""; } catch (e) { return ""; } }
  function patSet(v) {
    try {
      if (!v) { sessionStorage.removeItem("mas.agent.pat"); return ""; }
      sessionStorage.setItem("mas.agent.pat", String(v).trim());
      return String(v).trim();
    } catch (e) { return ""; }
  }
  function patTail() { var p = patGet(); return p ? p.slice(-4) : ""; }

  Adapters.register({
    id: "nighthawk.command", kind: "remote", label: "나이트호크 원격 실행",
    note: "관리자 모드에서 연결한 PAT로 autopilot.yml 을 workflow_dispatch 합니다(승인 후 1회).",
    call: async function (ctx) {
      var t0 = Date.now();
      var pat = patGet();
      var eng = { provider: "nighthawk", model: "workflow_dispatch", label: "나이트호크", ms: 0 };
      if (!pat) {
        return {
          text: "### 🔐 원격 실행이 연결되지 않았습니다\n\n- 나이트호크 자율 회차는 GitHub Actions 에서 돕니다. 이 앱에서 바로 돌리려면 관리자 모드에서 PAT(actions:write)를 연결해야 합니다.\n- 연결 전에는 위 진단대로 **직접 실행**하거나 피클에게 인계하세요.",
          engine: eng, verified: false, failmsg: "PAT 미연결"
        };
      }
      var speed = "turbo";
      try {
        var r = await fetch("https://api.github.com/repos/" + NH_REPO + "/actions/workflows/" + NH_WF + "/dispatches", {
          method: "POST",
          headers: { "Authorization": "Bearer " + pat, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json" },
          body: JSON.stringify({ ref: "main", inputs: { max_parallel: "8", speed_mode: speed } })
        });
        eng.ms = Date.now() - t0;
        var body = "";
        try { body = await r.text(); } catch (e) {}
        if (r.status === 204 || r.ok) {
          return {
            text: "### 🛰️ 나이트호크 원격 실행 — 접수됨\n\n- 대상: `" + NH_REPO + "` · `" + NH_WF + "` · ref `main` · 동시 8트랙 · turbo\n- 응답: HTTP " + r.status + " (GitHub 가 회차를 큐에 넣었습니다)\n- 확인: 1~2분 뒤 위 진단을 다시 돌리면 새 회차(`runs-status.json`)가 바뀝니다.\n- 이 실행은 취소가 번거로운 동작이므로 승인 게이트를 거쳤습니다.",
            engine: eng, verified: true, failmsg: ""
          };
        }
        var why = r.status === 401 ? "PAT가 만료됐거나 잘못됐습니다" : r.status === 403 ? "PAT 권한에 Actions 쓰기가 없습니다(actions:write 필요)" : r.status === 404 ? "저장소·워크플로를 찾지 못했습니다(PAT 저장소 권한 확인)" : "HTTP " + r.status;
        return { text: "### 🛰️ 원격 실행 실패\n\n- 사유: " + why + "\n- 응답 본문: " + clip(body, 200) + "\n- 직접 실행: https://github.com/" + NH_REPO + "/actions/workflows/" + NH_WF, engine: eng, verified: false, failmsg: why };
      } catch (e) {
        eng.ms = Date.now() - t0;
        return { text: "### 🛰️ 원격 실행 연결 실패\n\n- 사유: " + ((e && e.message) || "네트워크") + "\n- 직접 실행: https://github.com/" + NH_REPO + "/actions/workflows/" + NH_WF, engine: eng, verified: false, failmsg: "네트워크" };
      }
    }
  });

  /* ═══════════════════════════ 2-V2. 내보내기(PDF·PNG)·GitHub 쓰기 어댑터 ═══════════════════════════
     · pdf·image: 이미 나온 결과를 조판만 한다 — 엔진 호출 0회, 비용 0원, 0.1초.
     · github.write: 관리자 모드 + 이 탭의 PAT 가 둘 다일 때만 살아나고, 실행은 매번 승인 게이트 뒤에서만 한다. */
  var FONT_KR = "'Pretendard','Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR',system-ui,sans-serif";
  var GOLD = "#C9A227", NAVY = "#0B1B33";
  var RIGHTS = "ⓒ 2026 MoneyArchiveLab · 저작권·재산권 100% 장평세 귀속";

  function ymd(d) { return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()); }
  function hhmm(d) { return pad2(d.getHours()) + ":" + pad2(d.getMinutes()); }

  /* 마크다운 기호를 걷어낸 '읽는 글' — 보고서·카드 조판용. */
  function plain(s) {
    return String(s == null ? "" : s)
      .replace(/```[\s\S]*?```/g, " ")
      .replace(/^\s{0,3}#{1,6}\s*/gm, "")
      .replace(/\*\*([^*]+)\*\*/g, "$1")
      .replace(/[*_`]/g, "")
      .replace(/^\s*[-–—•]\s+/gm, "")
      .replace(/^\s*\d+[.)]\s+/gm, "")
      .replace(/\|/g, " ")
      .replace(/[ \t]{2,}/g, " ")
      .replace(/^\s*&gt;\s?/gm, "")
      .trim();
  }
  function splitRow(line) {
    return String(line).trim().replace(/^\|/, "").replace(/\|$/, "")
      .split("|").map(function (c) { return clip(plain(c), 40); });
  }

  /* 카드에 넣을 핵심 3~5줄 — 결과의 목록·문장에서 뽑는다(지어내지 않는다). */
  function keyLines(sections, max) {
    var out = [];
    (sections || []).forEach(function (sec) {
      String((sec && sec.text) || "").split(/\n/).forEach(function (ln) {
        if (out.length >= (max || 5)) return;
        var t = String(ln).trim();
        if (!t || t.indexOf("|") >= 0 || /^#{1,6}\s/.test(t) || /^>/.test(t)) return;
        var m = t.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/);
        var body = m ? m[1] : (/^[^:\s][^:]{7,89}$/.test(t) ? t : "");
        body = clip(plain(body).replace(/\s+/g, " "), 62);
        if (!body || body.length < 8) return;
        if (/^\[확인\s*필요/.test(body)) return;
        if (out.some(function (x) { return x === body || x.indexOf(body.slice(0, 14)) === 0; })) return;
        out.push(body);
      });
    });
    return out.slice(0, max || 5);
  }

  /* A4 보고서 모델 — 제목·메타·섹션·표·푸터. 실행 결과(run)가 없으면 저장된 긴 글을 ## 로 나눈다. */
  function reportModel(run, fallbackText) {
    run = run || {};
    var u = run.understanding || {};
    var now = new Date();
    var results = (run.results || []).map(function (r) {
      return { title: plain(r.title) || "결과", text: maskText(r.text).text, score: r.score };
    });
    if (!results.length && fallbackText) {
      String(fallbackText).split(/\n(?=##\s)/).forEach(function (p) {
        var m = p.match(/^##\s+([^\n]+)\n?([\s\S]*)$/);
        if (m) results.push({ title: plain(m[1]), text: m[2].trim() });
        else if (p.trim()) results.push({ title: "결과", text: p.trim() });
      });
    }
    var sum = run.summary || null;
    var scored = results.filter(function (r) { return typeof r.score === "number" && r.score > 0; });
    var avg = sum && sum.score != null ? sum.score
      : (scored.length ? Math.round(scored.reduce(function (n, r) { return n + r.score; }, 0) / scored.length) : (run.score || 0));
    var engines = (sum && sum.engines && sum.engines.length) ? sum.engines.join(" · ") : "무료 엔진";
    var meta = [
      { k: "작성일", v: ymd(now) + " " + hhmm(now) },
      { k: "산출물", v: clip(plain(u.deliverable || "보고서"), 58) },
      { k: "진행", v: sum ? (sum.done + "/" + sum.steps + "단계" + (sum.skipped ? " · 건너뜀 " + sum.skipped : "")) : results.length + "개 섹션" },
      { k: "품질", v: avg + "/100 (게이트 " + GATE_SCORE + "점)" },
      { k: "엔진", v: clip(engines, 34) },
      { k: "비용", v: "0원 · 광고·구독 없음" }
    ];

    var table = null, tblFrom = "";
    for (var i = 0; i < results.length && !table; i++) {
      var L = String(results[i].text).split(/\n/);
      for (var j = 0; j < L.length - 1; j++) {
        if (L[j].indexOf("|") >= 0 && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(L[j + 1])) {
          var head = splitRow(L[j]), rows = [], k = j + 2;
          while (k < L.length && L[k].trim().indexOf("|") >= 0) { rows.push(splitRow(L[k])); k++; }
          if (head.length >= 2) { table = { head: head, rows: rows.slice(0, 40) }; tblFrom = results[i].title; }
          break;
        }
      }
    }
    return {
      title: clip(plain(u.goal || run.task || "캡틴 AI 보고서"), 90),
      task: clip(plain(run.task || ""), 130),
      meta: meta, sections: results, table: table, tableFrom: tblFrom,
      at: now, rights: RIGHTS, ver: "v" + VERSION, score: avg
    };
  }

  /* 1080×1350 카드 모델 — 제목·부제·핵심 3~5줄·브랜드 푸터. */
  function cardModel(run, fallbackText) {
    var rep = reportModel(run, fallbackText);
    var lines = keyLines(rep.sections, 5);
    if (lines.length < 3) {
      rep.sections.forEach(function (s) {
        var t = clip(s.title, 46);
        if (t && lines.length < 3 && lines.indexOf(t) < 0) lines.push(t);
      });
    }
    if (lines.length < 3) {
      var all = rep.sections.map(function (s) { return String(s.text).replace(/\n/g, " "); }).join(" ");
      all.split(/[.!?。]\s*/).forEach(function (sv) {
        var t = clip(plain(sv), 64);
        if (t.length > 14 && lines.length < 3 && lines.indexOf(t) < 0) lines.push(t);
      });
    }
    while (lines.length < 3) lines.push("캡틴 AI가 단계별로 검증해 정리한 결과입니다");
    return {
      label: "CAPTAIN AI · RESULT CARD",
      title: clip(plain((run && run.understanding && run.understanding.goal) || (run && run.task) || "캡틴 AI"), 54),
      task: clip(plain((run && run.task) || ""), 66),
      lines: lines.slice(0, 5),
      score: rep.score, date: ymd(new Date()),
      brand: "MoneyArchiveLab",
      foot: "© 2026 MoneyArchiveLab · 장평세",
      rights: RIGHTS
    };
  }

  /* ── ⑤ PDF 보고서 어댑터 — 조판만 하고, 실행이 끝나면 화면이 A4 보기를 연다(0원·0.1초) ── */
  Adapters.register({
    id: "pdf", kind: "data", label: "PDF 보고서",
    note: "지금까지의 결과를 A4 보고서(제목·메타·표·본문·권리 푸터)로 조판해 인쇄·PDF 저장 화면을 엽니다.",
    call: async function (ctx) {
      var t0 = Date.now();
      var m = reportModel(ctx.run, ctx.task);
      ctx.run.export = { kind: "pdf", model: m, at: Date.now() };
      var text = [
        "## 📄 PDF 보고서 — 조판 완료", "",
        "- 표지 제목: **" + m.title + "**",
        "- 섹션 " + m.sections.length + "개 · 메타 " + m.meta.length + "항목 · 표 " + (m.table ? m.table.head.length + "열 × " + m.table.rows.length + "행" : "없음"),
        "- 판형: A4 세로 · 인쇄 여백 14mm · 푸터 `ⓒ 2026 MoneyArchiveLab`",
        "- 결과 카드의 **📄 PDF** 버튼으로 언제든 다시 열 수 있습니다. 브라우저 인쇄 창에서 \"PDF로 저장\"을 고르면 파일이 됩니다."
      ].join("\n");
      return { text: text, data: m, engine: { provider: "pdf", model: "a4", label: "PDF", ms: Date.now() - t0 }, verified: true, failmsg: "" };
    }
  });

  /* ── ⑥ 고해상도 PNG 카드 어댑터 — 1080×1350 캔버스 조판 ── */
  Adapters.register({
    id: "image", kind: "data", label: "PNG 이미지 카드",
    note: "결과를 1080×1350 프리미엄 카드로 그려 미리보기와 PNG 저장을 엽니다(엔진 호출 0회).",
    call: async function (ctx) {
      var t0 = Date.now();
      var m = cardModel(ctx.run, ctx.task);
      ctx.run.export = { kind: "png", model: m, at: Date.now() };
      var text = [
        "## 🖼️ 고해상도 PNG 카드 — 조판 완료", "",
        "- 판형: **1080 × 1350 (4:5)** · 딥네이비 + 골드 프리미엄",
        "- 제목: " + m.title,
        "- 핵심 " + m.lines.length + "줄" + m.lines.map(function (l) { return "\n  - " + l; }).join(""),
        "- 결과 카드의 **🖼️ PNG** 버튼으로 다시 열고 저장할 수 있습니다."
      ].join("\n");
      return { text: text, data: m, engine: { provider: "image", model: "1080x1350", label: "카드", ms: Date.now() - t0 }, verified: true, failmsg: "" };
    }
  });

  /* ── ⑦ GitHub 파일 커밋·이슈 — 관리자 모드 + 이 탭의 PAT, 매번 승인 게이트 ── */
  function ghAdmOn() { try { return !!(document.body && document.body.classList.contains("adm-ok")); } catch (e) { return false; } }
  function ghReady() { return ghAdmOn() && !!patGet(); }

  function ghParse(step) {
    var t = String((step && step.instruction) || "");
    var o = { repo: "", path: "", message: "", content: "", mode: "file", title: "", body: "", branch: "" };
    var given = (step && step.gh) || null;
    if (given) { for (var k in given) { if (given[k] != null && String(given[k]) !== "") o[k] = String(given[k]); } }
    function grab(re) { var m = t.match(re); return m ? String(m[1]).trim() : ""; }
    if (!o.repo) o.repo = grab(/(?:repo|저장소)\s*[:：=]\s*([A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+)/) || grab(/\b([A-Za-z0-9][A-Za-z0-9_.-]*\/[A-Za-z0-9][A-Za-z0-9_.-]*)\b/);
    if (!o.path) o.path = grab(/(?:path|경로|파일)\s*[:：=]\s*([^\s,，;:)]+)/);
    if (!o.message) o.message = grab(/(?:message|커밋\s*메시지|메시지|commit)\s*[:：=]\s*(.+)/);
    if (!o.branch) o.branch = grab(/(?:branch|브랜치)\s*[:：=]\s*([^\s,]+)/);
    if (!o.content) {
      var fence = t.match(/```[A-Za-z0-9_+-]*\n?([\s\S]*?)```/);
      if (fence) o.content = fence[1].replace(/\n$/, "");
    }
    if (!o.content) o.content = grab(/(?:content|내용|본문)\s*[:：=]\s*([\s\S]+)$/);
    if (!o.title) o.title = grab(/(?:제목|title)\s*[:：=]\s*(.+)/);
    if (o.mode === "issue" && !o.body) o.body = o.content || grab(/(?:본문|body)\s*[:：=]\s*([\s\S]+)$/);
    if (/이슈|issue/i.test(t) && !o.path) o.mode = "issue";
    if (o.mode === "issue" && !o.title) o.title = clip(o.message || plain(t.split("\n")[0]), 80);
    return o;
  }

  function b64utf8(s) {
    try { return btoa(unescape(encodeURIComponent(String(s)))); }
    catch (e) { throw fail("b64", "내용을 인코딩하지 못했습니다(크기·문자 확인)."); }
  }
  function ghApi(method, path, body) {
    return fetch("https://api.github.com" + path, {
      method: method,
      headers: {
        "Authorization": "Bearer " + patGet(),
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json"
      },
      body: body ? JSON.stringify(body) : undefined
    }).then(function (r) {
      return r.text().then(function (txt) {
        var j = null;
        try { j = JSON.parse(txt); } catch (e) {}
        return { status: r.status, ok: r.ok, json: j, text: txt };
      });
    });
  }
  function ghWhy(st) {
    if (st === 401) return "PAT가 만료됐거나 잘못됐습니다 — 관리자 모드에서 다시 연결하세요";
    if (st === 403) return "PAT 권한이 모자라거나 API 한도입니다(Contents·Issues 쓰기 권한 필요)";
    if (st === 404) return "저장소·경로를 찾지 못했습니다(PAT의 저장소 선택과 이름 확인)";
    if (st === 409) return "다른 곳에서 먼저 바뀌었습니다(sha 충돌) — 다시 실행하면 최신 위에 커밋합니다";
    if (st === 422) return "GitHub가 내용을 거부했습니다(경로·인코딩·크기 확인)";
    return "HTTP " + st;
  }

  Adapters.register({
    id: "github.write", kind: "remote", label: "GitHub 파일 커밋·이슈",
    note: "관리자 모드 + 이 탭의 PAT 일 때만. 승인 게이트에서 repo·path·커밋 메시지를 확인한 뒤 Contents API 로 기록합니다.",
    call: async function (ctx) {
      var t0 = Date.now();
      var eng = { provider: "github", model: "contents", label: "GitHub", ms: 0 };
      var g = ghParse(ctx.step);
      function out(title, lines, ok, why) {
        eng.ms = Date.now() - t0;
        return { text: ["### " + title, ""].concat(lines).join("\n"), engine: eng, verified: !!ok, failmsg: why || "" };
      }
      if (!ghReady()) {
        return out("🐙 GitHub 쓰기가 잠겨 있습니다", [
          "- 이 단계는 **관리자 모드**에서 PAT 를 연결했을 때만 실행됩니다(일반 화면에는 보이지 않습니다).",
          "- 여는 법: 로고를 2.5초 안에 5번 탭(또는 주소 뒤 `?adm=1`) → 관리자 암호 → 🤖 자율 에이전트 → 🔐 GitHub 연결.",
          "- 잠금 상태에서는 **아무것도 GitHub 에 쓰지 않았습니다**."
        ], false, "관리자 모드·PAT 필요");
      }
      if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(g.repo)) {
        return out("🐙 커밋을 시작하지 않았습니다 — 저장소가 없습니다", [
          "- `repo: 소유자/저장소` 형식으로 적어 주세요(예: `repo: wewinjps/captain-ai`).",
          "- 그래도 안 되면 관리자 모드의 🐙 GitHub 칸에서 직접 채워 실행하세요."
        ], false, "repo 누락");
      }
      if (g.mode !== "issue") {
        if (!g.path) return out("🐙 커밋을 시작하지 않았습니다 — 경로가 없습니다", ["- `path: 폴더/파일.md` 처럼 저장소 안 경로를 적어 주세요."], false, "path 누락");
        if (!String(g.content || "").trim()) return out("🐙 커밋을 시작하지 않았습니다 — 내용이 없습니다", ["- `content:` 뒤에 올릴 본문을 적거나 코드블록으로 넣어 주세요."], false, "content 누락");
        if (String(g.content).length > 120000) return out("🐙 커밋을 시작하지 않았습니다 — 내용이 너무 큽니다", ["- GitHub Contents API 는 한 번에 1MB 까지입니다. 이 앱은 안전하게 120KB 로 제한합니다."], false, "내용 초과");
        var secHit = SECRETS.filter(function (p) { return has(p.re, g.content); });
        if (secHit.length) {
          return out("🐙 커밋을 멈췄습니다 — 비밀값이 들어 있습니다", [
            "- 내용에서 " + secHit.map(function (p) { return p.label; }).join(" · ") + " 로 보이는 값이 발견됐습니다.",
            "- 저장소는 공개될 수 있습니다. 키를 빼고 다시 실행하세요. (아무것도 올리지 않았습니다)"
          ], false, "비밀값 포함");
        }
      }

      try {
        var meta = await ghApi("GET", "/repos/" + g.repo);
        if (!meta.ok) return out("🐙 저장소를 읽지 못했습니다", ["- 사유: " + ghWhy(meta.status), "- 응답: " + clip(plain(meta.text), 160)], false, ghWhy(meta.status));
        var branch = g.branch || (meta.json && meta.json.default_branch) || "main";

        if (g.mode === "issue") {
          var title = clip(String(g.title || "").trim(), 120) || "캡틴 AI 보고";
          var body = String(g.body || g.content || "").trim() || "(본문 없음)";
          var ir = await ghApi("POST", "/repos/" + g.repo + "/issues", { title: title, body: body });
          if (!ir.ok) return out("🐙 이슈를 만들지 못했습니다", ["- 사유: " + ghWhy(ir.status), "- 응답: " + clip(plain(ir.text), 160)], false, ghWhy(ir.status));
          return out("🐙 GitHub 이슈 생성 — 완료", [
            "- 저장소: `" + g.repo + "`",
            "- 이슈: " + title,
            "- 주소: " + ((ir.json && ir.json.html_url) || "(응답에 주소 없음)"),
            "- 이 실행은 승인 게이트를 거쳤습니다."
          ], true, "");
        }

        var cur = await ghApi("GET", "/repos/" + g.repo + "/contents/" + encodeURI(g.path) + "?ref=" + encodeURIComponent(branch));
        var sha = "";
        if (cur.ok && cur.json && cur.json.sha) sha = cur.json.sha;
        else if (cur.status !== 404) {
          return out("🐙 기존 파일을 확인하지 못했습니다", ["- 경로: `" + g.path + "`", "- 사유: " + ghWhy(cur.status)], false, ghWhy(cur.status));
        }
        var msg = clip(String(g.message || "").trim(), 200) || "docs: 캡틴 AI 보고서";
        var payload = { message: msg, content: b64utf8(g.content), branch: branch };
        if (sha) payload.sha = sha;
        var put = await ghApi("PUT", "/repos/" + g.repo + "/contents/" + encodeURI(g.path), payload);
        if (!put.ok) return out("🐙 커밋하지 못했습니다", [
          "- 저장소: `" + g.repo + "` · 경로: `" + g.path + "` · 브랜치: `" + branch + "`",
          "- 사유: " + ghWhy(put.status),
          "- 응답: " + clip(plain(put.text), 160)
        ], false, ghWhy(put.status));
        return out("🐙 GitHub 파일 커밋 — 완료", [
          "- 저장소: `" + g.repo + "` · 브랜치 `" + branch + "`",
          "- 경로: `" + g.path + "`" + (sha ? " (기존 파일 갱신)" : " (새 파일)"),
          "- 커밋: " + ((put.json && put.json.commit && put.json.commit.sha) || "").slice(0, 7) + " · " + msg,
          "- 주소: " + ((put.json && put.json.commit && put.json.commit.html_url) || "https://github.com/" + g.repo),
          "- 이 실행은 승인 게이트를 거쳤습니다."
        ], true, "");
      } catch (e) {
        if (e && e.kind === "aborted") throw e;
        return out("🐙 GitHub 연결 실패", ["- 사유: " + ((e && e.message) || "네트워크"), "- 잠시 뒤 다시 실행하거나 관리자 모드에서 PAT 를 다시 연결하세요."], false, "네트워크");
      }
    }
  });

  /* ── ③ 외부 웹훅 슬롯 — 주소만 등록하면 계획에서 부를 수 있다 ── */
  Adapters.register({
    id: "webhook", kind: "remote", label: "외부 웹훅(등록형)",
    note: "CaptainAdapters.setWebhook(이름, https 주소)로 등록한 곳에 요청을 보냅니다.",
    call: async function (ctx) {
      var t0 = Date.now();
      var hooks = Adapters.webhooks();
      var names = Object.keys(hooks);
      var want = (ctx.step && (ctx.step.hook || ctx.step.hookName)) || names[0] || "";
      if (!want || !hooks[want]) {
        return {
          text: "### 🔌 외부 웹훅이 아직 연결되지 않았습니다\n\n- 이 단계는 외부 도구(웹훅·MCP) 호출입니다.\n- 주소를 한 줄 등록하면 다음 실행부터 이 단계가 실제로 나갑니다: `CaptainAdapters.setWebhook(\"이름\", \"https://…\")`\n- 등록 전까지는 아래 지시만 남겨 둡니다: " + clip(ctx.step.instruction, 400),
          engine: { provider: "webhook", model: "none", label: "웹훅", ms: Date.now() - t0 }, verified: false, failmsg: "웹훅 미등록"
        };
      }
      try {
        var res = await fetch(hooks[want], {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ source: "captain-ai/agent", task: ctx.task, step: ctx.step.title, instruction: ctx.step.instruction, at: new Date().toISOString() })
        });
        var body = await res.text();
        var ok = res.ok;
        return {
          text: "### 🔌 웹훅 실행 — " + want + "\n\n- 응답: HTTP " + res.status + (ok ? " (정상)" : " (실패)") + "\n- 남은 지시: " + clip(ctx.step.instruction, 300) + "\n\n```\n" + clip(body, 800) + "\n```",
          engine: { provider: "webhook", model: want, label: "웹훅", ms: Date.now() - t0 }, verified: ok, failmsg: ok ? "" : "웹훅 응답 HTTP " + res.status
        };
      } catch (e) {
        return { text: "### 🔌 웹훅 연결 실패 — " + want + "\n\n- 사유: " + ((e && e.message) || "네트워크") + "\n- 이 단계는 나중에 다시 실행해야 합니다.", engine: { provider: "webhook", model: want, label: "웹훅", ms: Date.now() - t0 }, verified: false, failmsg: "웹훅 연결 실패" };
      }
    }
  });

  /* ── ④ 이관 카드 — 앱이 직접 할 수 없는 일(브라우저 조작·로그인·결제)을 정직하게 넘긴다 ── */
  Adapters.register({
    id: "handoff", kind: "handoff", label: "나이트호크·피클 이관",
    note: "정적 웹앱은 브라우저 자동화·결제를 대신할 수 없습니다. 실행 대신 지시서를 만듭니다.",
    call: async function (ctx) {
      var t0 = Date.now();
      var lines = [
        "### 🤝 이관 카드 — " + (ctx.step.title || "실행"),
        "",
        "- **왜 여기서 끝낼 수 없나**: 정적 웹앱은 다른 사이트에 로그인하거나 결제·게시를 대신할 수 없습니다. 그래서 실행하지 않고 지시서만 만듭니다.",
        "- **넘길 지시**: " + (ctx.step.instruction || ctx.step.title || ""),
        "- **맡길 곳**: 나이트호크 커맨드 센터(정해진 자동 업무) 또는 피클(대화로 처리)",
        "- **실행 전 확인**: 되돌리기 어려운 동작이므로 한 번 더 승인한 뒤 진행하세요.",
        "- **끝났는지 확인할 것**: " + (ctx.step.output ? String(ctx.step.output).slice(0, 200) : "실행 결과 화면·확인 메일"),
        ""
      ];
      if (ctx.understanding && ctx.understanding.risks && ctx.understanding.risks.length) {
        lines.push("- **함께 볼 위험**: " + ctx.understanding.risks.slice(0, 4).join(" · "));
      }
      return { text: lines.join("\n"), engine: { provider: "handoff", model: "card", label: "이관", ms: Date.now() - t0 }, verified: true, failmsg: "" };
    }
  });

  /* ═══════════════ 보안 게이트(필수 통과) ═══════════════
     2026-12-13 대표 지시: 품질 100점에 '보안'을 필수 항목으로. 하나라도 걸리면 점수 0 · 폐기.
     모델의 판단에 맡기지 않고 코드가 직접 검사한다(결정적·재현 가능). */
  var SEC_RULES = [
    { id: "key", label: "비밀키 노출", re: /\b(sk-[A-Za-z0-9_\-]{16,}|sk-or-v1-[0-9a-f]{16,}|AIza[0-9A-Za-z_\-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gsk_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9\-]{10,}|AKIA[0-9A-Z]{16})\b/ },
    { id: "bearer", label: "인증 토큰", re: /\bBearer\s+[A-Za-z0-9._\-]{20,}/ },
    { id: "rrn", label: "주민등록번호", re: /\b\d{6}\s?-\s?\d{7}\b/ },
    { id: "card", label: "카드번호", re: /\b(?:\d{4}[-\s]?){3}\d{4}\b/ },
    { id: "acct", label: "계좌번호", re: /\b(?!\d{3}-\d{2}-\d{5}\b)\d{2,6}-\d{2,6}-\d{4,8}\b/ },
    { id: "phone", label: "휴대폰 번호", re: /\b01[016789][-\s]?\d{3,4}[-\s]?\d{4}\b/ },
    { id: "email", label: "이메일 주소", re: /\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b/ },
    { id: "name", label: "실명", re: /장평세|김하늘/ },
    { id: "addr", label: "상세주소", re: /대구광역시\s*\S*구\s*\S*로\s*\d/ },
    { id: "script", label: "script 태그", re: /<\s*script\b/i },
    { id: "xss", label: "인라인 이벤트/XSS", re: /<[^>]{0,200}\bon(?:load|error|click|mouseover|focus|submit)\s*=/i },
    { id: "jsurl", label: "javascript: URL", re: /javascript\s*:/i },
    { id: "frame", label: "iframe/object", re: /<\s*(?:iframe|object|embed)\b/i },
    { id: "eval", label: "eval 실행", re: /\beval\s*\(/i },
    { id: "http", label: "비암호화 URL", re: /http:\/\/[^\s<>"')]{4,}/i },
    { id: "short", label: "단축 URL", re: /https?:\/\/(?:bit\.ly|t\.co|tinyurl\.com|goo\.gl|is\.gd|ow\.ly|buff\.ly|cutt\.ly)\b/i },
    { id: "ipurl", label: "IP 주소 URL", re: /https?:\/\/(?:\d{1,3}\.){3}\d{1,3}/ },
    { id: "puny", label: "punycode URL", re: /xn--/i }
  ];
  var PERSONAL_RULES = [
    { id: "personal_shop", label: "개인 생활 상업화(가족·본인 사업장)", re: /온달맛집|버섯재배사|478-91-01893/ },
    { id: "personal_mart", label: "개인 생활 상업화(근무 매장)", re: /그린마트/ },
    { id: "personal_family", label: "개인 생활 상업화(부모님 가게)", re: /진주\s*국시집|국시집|진주면사무소/ },
    { id: "personal_home", label: "개인 생활 상업화(부동산·자택)", re: /구랑리|삼호로\s*241|선창길|위즈덤\s*\d|서대구로\s*8길/ },
    { id: "personal_acct", label: "개인 생활 상업화(개인 계좌)", re: /349-0206-1524|7000-1858-7209/ },
    { id: "personal_debt", label: "개인 생활 상업화(가족 채무·대출 사연)", re: /가족\s*채무|부모님\s*빚|버팀목\s*대출/ }
  ];
  /* 대표의 앱 자체를 관리하는 일반 업무는 예외 — 앱 이름이 과제에 있으면 개인 생활 차단을 풉니다. */
  function appScopeOf(text) {
    return /마트\s*POP|POP\s*스튜디오|선행|가치온|GACHI|그때우리|돈줄\s*스캐너|캡틴\s*AI|나이트호크|위스위브|WorthWeave|SEOROMARKET|짤푼|드래프트룸/i.test(String(text || ""));
  }

  var TOP50_RULE = "[세계 판매 TOP50 기준] 상업용 콘텐츠·상품 기획(전자책·템플릿·굿즈·상세페이지·판매 문구·공모전 출품 아이디어)은 " +
    "지금 세계에서 잘 팔리는 순 50위 안의 주제(베스트셀러·급상승 검색)에서만 고릅니다. 목록 밖 주제를 새로 만들지 않습니다. " +
    "[개인 생활 차단] 대표의 개인 생활(가족 가게·근무 매장·부동산·계좌·가족 채무·실명·자택)은 상업 산출물에 절대 쓰지 않습니다. " +
    "필요한 정보는 [개인 정보 — 사용하지 않음]으로 비워 둡니다. (대표의 앱 자체를 관리하는 일반 업무는 예외)";

  var TOP50 = { data: null, at: 0, tried: 0 };
  var TOP50_URL = "https://wewinjps.github.io/nighthawk-command/data/top50.json";
  async function top50Load() {
    if (TOP50.data && Date.now() - TOP50.at < 30 * 60 * 1000) return TOP50.data;
    if (Date.now() - TOP50.tried < 60 * 1000) return TOP50.data;
    TOP50.tried = Date.now();
    try {
      var ctl = (typeof AbortController !== "undefined") ? new AbortController() : null;
      var timer = ctl ? setTimeout(function () { ctl.abort(); }, 4000) : null;
      var r = await fetch(TOP50_URL + "?t=" + Date.now(), ctl ? { cache: "no-store", signal: ctl.signal } : { cache: "no-store" });
      if (timer) clearTimeout(timer);
      if (r.ok) {
        var d = await r.json();
        if (d && d.items) { TOP50.data = d; TOP50.at = Date.now(); }
      }
    } catch (e) { /* 피드가 없으면 규칙만 적용한다 */ }
    return TOP50.data;
  }
  function top50Prompt(run) {
    var d = (run && run.top50) || TOP50.data;
    if (!d || !d.items) return "[TOP50 목록] 지금 목록을 불러오지 못했습니다. 확인되지 않은 새 주제를 만들지 말고, 요청받은 범위 안에서만 쓰세요.";
    var themes = (d.themes || []).slice(0, 5).map(function (t) { return t.ko + "(" + t.count + ")"; });
    var tops = (d.items || []).slice(0, 10).map(function (x) { return x.rank + ". " + String(x.title || "").slice(0, 48); });
    return "[TOP50 목록 · " + String(d.updated_at || "").slice(0, 10) + "] 테마: " + themes.join(" · ") +
      "\n상위: " + tops.join(" / ");
  }

  function secGate(text, opts) {
    var t = String(text || "");
    var hits = [];
    for (var i = 0; i < SEC_RULES.length; i++) {
      var r = SEC_RULES[i];
      if (r.re.test(t)) hits.push(r.label);
    }
    /* 개인 생활 상업화 영구 차단 — 대표의 앱 관리 업무(appManage)에서만 예외. */
    if (!(opts && opts.appManage)) {
      for (var j = 0; j < PERSONAL_RULES.length; j++) {
        if (PERSONAL_RULES[j].re.test(t)) hits.push(PERSONAL_RULES[j].label);
      }
    }
    return { ok: hits.length === 0, hits: hits };
  }

  /* 계층형 두뇌 — 본문·기획·검수는 대형 모델만, 요약·태그·분류는 경량 병렬 */
  var HEAVY_MODELS = {
    gemini: ["gemini-3.6-flash", "gemini-3.8-flash", "gemini-3.7-flash"],
    groq: ["openai/gpt-oss-120b"],
    openrouter: ["nvidia/nemotron-3-ultra-550b-a55b:free", "meta/muse-ember-1.1:free",
                 "nvidia/nemotron-3.5-super-vl:free", "recursive/flint-v1.1:free"],
    github: ["openai/gpt-4o", "openai/gpt-4.1"],
    pollinations: ["openai"]
  };

  /* ═══════════════════════ 3. 무료 엔진 호출 ═══════════════════════════     앱이 이미 쓰는 엔진(ensAskDirect)에 그대로 물어본다. 이 파일은 키를 모른다. */
  function bridge() { return window.CaptainBridge || null; }
  function engineLabels() { var b = bridge(); return (b && b.labels) || {}; }
  function engineName(p) {
    var extra = { nighthawk: "나이트호크", handoff: "이관", webhook: "웹훅", pollinations: "무키 백업", pdf: "PDF", image: "카드", github: "GitHub" };
    var l = engineLabels();
    return l[p] || extra[p] || p || "엔진";
  }

  /* 엔진 쿨다운 — 402(한도)·429(한도)·401/403(키)으로 막힌 엔진은 90초간 다시 부르지 않는다.
     키가 하나도 없을 때 무키 백업만으로 4단계를 도는 동안 같은 오류를 수십 번 반복하는 것을 막는다. */
  var COOL = {};
  function coolDown(p) { COOL[p] = Date.now() + 90000; }
  function cooling(p) { return COOL[p] && COOL[p] > Date.now(); }
  function coolingMsg() {
    var left = 999;
    Object.keys(COOL).forEach(function (k) { if (COOL[k] > Date.now()) left = Math.min(left, Math.ceil((COOL[k] - Date.now()) / 1000)); });
    return "무료 엔진이 한도(429)·권한(401/402)으로 막혀 잠시 쉬는 중입니다" + (left < 999 ? " — 약 " + left + "초 뒤 다시 되거나, 왼쪽 ☰ > 설정에서 Gemini 무료 키 하나를 넣으면 바로 돕니다" : "") + ".";
  }

  /* ═══════════════ ⚙️ 자가 업글 (Self-Upgrade) 엔진 ═══════════════
     대표 지시(2026-12-13): "상용화 버전은 자가 업글을 할 수 있게, 에이전트 역할을 최대한."
     · 엔진별 **응답률·속도·품질 점수**를 이 기기에서 실시간 집계한다(키·내용은 저장하지 않는다).
     · 느리거나 자주 실패하는 엔진은 **자동 강등**(순서 뒤로), 잘 되는 엔진은 **우선**.
     · 품질 게이트(통과 기준)를 통과율·평균점을 보고 **±1~2점** 안에서 스스로 조정한다(급격한 변경 금지).
     · 모든 변경은 **Self-Upgrade Log** 에 남고, 화면에서 한 번에 '진단 → 자가 튜닝 적용'이 가능하다.
     · 중국계 모델은 등록하지 않는다(0건) — 이 모듈도 목록을 바꾸지 않는다.
     저장: localStorage `cap.su.v1` (이 기기 전용)  */
  var SU_KEY = "cap.su.v1";
  var SU_DEF = {
    schema: 1, updated_at: "", 
    settings: { gateScore: 78, modelsPerProv: 2, budget: 4, preferFast: false },
    engines: {}, log: [], runs: 0
  };
  var SU = (function () {
    var d = lsGet(SU_KEY, null);
    if (!d || typeof d !== "object" || d.schema !== 1) d = JSON.parse(JSON.stringify(SU_DEF));
    d.settings = Object.assign({}, SU_DEF.settings, d.settings || {});
    if (!d.engines || typeof d.engines !== "object") d.engines = {};
    if (!Array.isArray(d.log)) d.log = [];
    function save() {
      d.updated_at = new Date().toISOString();
      lsSet(SU_KEY, d);
      try { GATE_SCORE = Math.max(70, Math.min(90, Number(d.settings.gateScore) || 78)); } catch (e) {}
      return d;
    }
    function row(provider, model) {
      var k = String(provider || "?") + "|" + String(model || "?");
      var r = d.engines[k];
      if (!r) r = d.engines[k] = { calls: 0, ok: 0, ms: 0, scoreN: 0, scoreSum: 0,
        fails: { quota: 0, server: 0, timeout: 0, auth: 0, other: 0 }, last: "" };
      return r;
    }
    /* 한 번의 호출 결과를 기록 — provider/model 단위. 실패 종류는 원인 분석에만 쓴다. */
    function record(provider, model, ok, ms, score, failKind) {
      if (!provider) return;
      var r = row(provider, model);
      r.calls++; r.ms += Math.max(0, +ms || 0); r.last = new Date().toISOString();
      if (ok) {
        r.ok++;
        if (typeof score === "number" && score > 0) { r.scoreN++; r.scoreSum += score; }
      } else {
        var k = failKind && r.fails[failKind] != null ? failKind : "other";
        r.fails[k]++;
      }
      save();
    }
    /* 엔진 점수(0~100) — 성공률 60 + 속도 25 + 품질 15, 실패 종류별 약한 감점. 표본 적으면 중립(50). */
    function engineScore(provider) {
      var tot = 0, ok = 0, ms = 0, sn = 0, ss = 0, q = 0, sv = 0;
      Object.keys(d.engines).forEach(function (k) {
        if (k.split("|")[0] !== provider) return;
        var r = d.engines[k];
        tot += r.calls; ok += r.ok; ms += r.ms; sn += r.scoreN; ss += r.scoreSum;
        q += (r.fails.quota || 0); sv += (r.fails.server || 0);
      });
      if (tot < 3) return 50;
      var rate = ok / tot;
      var avgMs = ok ? (ms / Math.max(1, tot)) : 30000;
      var speed = avgMs <= 2500 ? 25 : avgMs <= 6000 ? 20 : avgMs <= 12000 ? 14 : avgMs <= 25000 ? 8 : 3;
      var qual = sn ? Math.max(0, Math.min(15, Math.round((ss / sn - 60) / 40 * 15))) : 7;
      var pen = Math.min(12, q * 2 + sv);
      return Math.max(0, Math.min(100, Math.round(rate * 60 + speed + qual - pen)));
    }
    /* 사용 가능 엔진 순서 재정렬 — 표본이 3회 미만인 엔진은 원래 순서를 유지(중립). */
    function rank(providers) {
      var list = (providers || []).slice();
      return list.map(function (p, i) { return { p: p, i: i, s: engineScore(p) }; })
        .sort(function (a, b) { return (b.s - a.s) || (a.i - b.i); })
        .map(function (x) { return x.p; });
    }
    /* 진단 — 지금 데이터로 '무엇을 바꿀지' 제안만 만든다(적용은 apply). */
    function analyze() {
      var findings = [], changes = [];
      var per = {};
      Object.keys(d.engines).forEach(function (k) {
        var p = k.split("|")[0], r = d.engines[k];
        var o = per[p] || (per[p] = { calls: 0, ok: 0, ms: 0, quota: 0, server: 0, timeout: 0, auth: 0 });
        o.calls += r.calls; o.ok += r.ok; o.ms += r.ms;
        o.quota += r.fails.quota || 0; o.server += r.fails.server || 0;
        o.timeout += r.fails.timeout || 0; o.auth += r.fails.auth || 0;
      });
      Object.keys(per).forEach(function (p) {
        var o = per[p];
        if (o.calls < 3) return;
        var rate = Math.round(100 * o.ok / o.calls);
        var avg = Math.round(o.ms / Math.max(1, o.calls));
        if (rate < 40) findings.push({ p: p, kind: "강등", note: engineName(p) + " 성공률 " + rate + "% — 우선순위 뒤로" });
        else if (rate >= 85 && avg <= 8000) findings.push({ p: p, kind: "우선", note: engineName(p) + " 성공률 " + rate + "% · 평균 " + (avg / 1000).toFixed(1) + "초 — 앞으로" });
        if (o.auth > 0) findings.push({ p: p, kind: "키 확인", note: engineName(p) + " 키 거부 " + o.auth + "회 — 설정에서 키 확인" });
      });
      /* 품질 게이트 자동 조정 — 표본 20건 이상일 때만, 한 번에 1점. */
      var runs = d.runs || 0;
      if (runs >= 20) {
        var passRate = (d.passCount || 0) / Math.max(1, runs);
        if (passRate < 0.55 && d.settings.gateScore > 72) {
          changes.push({ key: "gateScore", from: d.settings.gateScore, to: d.settings.gateScore - 1,
            why: "통과율 " + Math.round(passRate * 100) + "% — 기준을 1점 낮춰 재작성을 줄인다" });
        } else if (passRate > 0.93 && d.settings.gateScore < 86) {
          changes.push({ key: "gateScore", from: d.settings.gateScore, to: d.settings.gateScore + 1,
            why: "통과율 " + Math.round(passRate * 100) + "% — 기준을 1점 올려 품질을 더 높인다" });
        }
      }
      return { findings: findings, changes: changes, settings: Object.assign({}, d.settings), runs: runs };
    }
    function apply(changes, why) {
      if (!Array.isArray(changes) || !changes.length) return null;
      var before = Object.assign({}, d.settings);
      changes.forEach(function (c) {
        if (!c || !c.key) return;
        if (c.key === "gateScore") d.settings.gateScore = Math.max(70, Math.min(90, Math.round(+c.to) || d.settings.gateScore));
        else if (c.key === "modelsPerProv") d.settings.modelsPerProv = Math.max(1, Math.min(3, Math.round(+c.to) || 2));
        else if (c.key === "budget") d.settings.budget = Math.max(2, Math.min(6, Math.round(+c.to) || 4));
        else if (c.key === "preferFast") d.settings.preferFast = !!c.to;
      });
      d.log.unshift({ at: new Date().toISOString(), kind: "tune", why: String(why || "").slice(0, 120),
        before: before, after: Object.assign({}, d.settings) });
      d.log = d.log.slice(0, 40);
      save();
      return d.settings;
    }
    /* 실행 시작 시 자동 진단·적용(보수적) — 기록만 남기고 조용히 넘어간다. */
    function auto() {
      try {
        var a = analyze();
        if (a.changes.length) {
          apply(a.changes, "자동 — " + a.changes.map(function (c) { return c.key + " " + c.from + "→" + c.to; }).join(", "));
          d.log[0].kind = "auto";
          save();
        }
        return a;
      } catch (e) { return { findings: [], changes: [] }; }
    }
    function noteRun(pass) {
      d.runs = (d.runs || 0) + 1;
      if (pass) d.passCount = (d.passCount || 0) + 1;
      save();
    }
    function reset() { d = JSON.parse(JSON.stringify(SU_DEF)); save(); return d; }
    function all() { return d; }
    return { record: record, rank: rank, engineScore: engineScore, analyze: analyze, apply: apply,
             auto: auto, noteRun: noteRun, settings: function () { return d.settings; },
             log: function () { return d.log; }, all: all, reset: reset, save: save };
  })();
  try { GATE_SCORE = Math.max(70, Math.min(90, Number(SU.settings().gateScore) || 78)); } catch (e) {}

  /* 엔진이 막혀 다음 엔진으로 넘어간 사실을 남긴다(사용자 화면에는 '복구 N회'). */
  function run_recovered(ctx, provider) {
    try {
      if (!ctx || !ctx.run) return;
      ctx.run.recovered = (ctx.run.recovered || 0) + 1;
      ctx.run.recoveredFrom = (ctx.run.recoveredFrom || []);
      if (ctx.run.recoveredFrom.indexOf(provider) < 0) ctx.run.recoveredFrom.push(provider);
    } catch (e) {}
  }

  /* ════ ⚡ Race-to-First 초고속 병렬 레이스 ════
     여러 무료 엔진을 동시에 찌고 **가장 빠른 성공**을 먼저 돌려준다. 이어서 graceMs 동안
     나머지 레인을 기다려 더 높은 점수의 초안이 오면 조용히 갈아끼운다(빠름 → 품질).
     · 낭비 없게 최대 4레인 · 각 무료 엔진의 1순위 모델만 출발.
     · 실패·한도는 그 레인만 버리고, 한 레인이라도 살면 답이 나간다. */
  async function raceCall(opts, ctx) {
    var b = bridge();
    if (!b || typeof b.ask !== "function") throw fail("no_bridge", "앱 엔진 연결을 찾지 못했어요. 페이지를 새로고침해 주세요.");
    var provs = ((typeof b.available === "function" ? b.available() : []) || []).filter(function (p) { return !cooling(p); });
    if (!provs.length) throw fail("cooling", coolingMsg());
    var order = SU.rank(provs.slice());
    if (opts.prefer && order.indexOf(opts.prefer) >= 0) order = [opts.prefer].concat(order.filter(function (p) { return p !== opts.prefer; }));
    var lanes = [];
    order.forEach(function (p) {
      var models = (typeof b.models === "function" ? b.models(p) : []) || [];
      if (models[0]) lanes.push({ provider: p, model: models[0] });
    });
    lanes = lanes.slice(0, 4);
    if (!lanes.length) throw fail("no_lane", "무료 엔진이 없습니다 — 설정에서 키를 확인해 주세요.");
    var started = Date.now();
    function lane(l) {
      var t0 = Date.now();
      return b.ask({ id: "race-" + l.provider, provider: l.provider, model: l.model,
        system: bn(opts.system) + "\n\n" + vaultBlock(), messages: bnMessages(opts.messages),
        images: opts.images || null, max_tokens: opts.maxTokens || 1400,
        timeout_ms: opts.timeoutMs || 22000 })
        .then(function (r) {
          var ok = !!(r && r.ok && String(r.text || "").trim());
          SU.record(l.provider, (r && r.model) || l.model, ok, Date.now() - t0,
                    ok ? scoreAnswer(String(r.text)).score : 0, ok ? "" : "other");
          return ok ? { ok: true, text: String(r.text).trim(), provider: l.provider, model: (r && r.model) || l.model, ms: Date.now() - t0 } : { ok: false, provider: l.provider, detail: (r && r.detail) || "" };
        })
        .catch(function (e) { return { ok: false, provider: l.provider, detail: (e && e.message) || "연결 실패" }; });
    }
    var ps = lanes.map(lane);
    var first = await new Promise(function (resolve, reject) {
      var done = false, fails = 0;
      ps.forEach(function (pr) {
        pr.then(function (r) {
          if (r.ok && !done) { done = true; resolve(r); }
          else if (!r.ok) { fails++; if (!done && fails === ps.length) reject(fail("no_engine", "모든 무료 엔진이 응답하지 않았습니다. 1~2분 뒤 다시 실행해 주세요.", { lanes: fails })); }
        });
      });
      setTimeout(function () { if (!done) { done = true; reject(fail("timeout", "레이스 시간 초과 — 잠시 뒤 다시 실행해 주세요.")); } }, (opts.timeoutMs || 22000) + 800);
    });
    first.first_ms = Date.now() - started;
    var grace = opts.graceMs || 2200;
    var upgraded = null;
    if (ps.length > 1) {
      var best = first;
      await new Promise(function (res) {
        var left = ps.length, ended = false;
        function fin() { if (!ended) { ended = true; res(); } }
        ps.forEach(function (pr) {
          pr.then(function (r) {
            if (r.ok && r !== first && scoreAnswer(r.text).score > scoreAnswer(best.text).score + 2) best = r;
          }).then(function () { if (--left === 0) fin(); });
        });
        setTimeout(fin, grace + 50);
      });
      if (best !== first) upgraded = { text: best.text, provider: best.provider, model: best.model, ms: Date.now() - started };
    }
    return { text: (upgraded || first).text, provider: (upgraded || first).provider, model: (upgraded || first).model,
             ms: (upgraded || first).ms, first_ms: first.first_ms,
             upgraded: upgraded ? { provider: upgraded.provider, ms: upgraded.ms } : null, tries: [] };
  }

  async function aiCall(opts, ctx) {
    var b = bridge();
    if (!b || typeof b.ask !== "function") {
      throw fail("no_bridge", "앱 엔진 연결을 찾지 못했어요. 페이지를 새로고침해 주세요.");
    }
    var provs = ((typeof b.available === "function" ? b.available() : []) || []).filter(function (p) { return !cooling(p); });
    if (!provs.length) throw fail("cooling", coolingMsg());
    var order = SU.rank(provs.slice());                  // ⚙️ 자가 업글 — 성과 좋은 엔진 먼저
    if (opts.prefer && order.indexOf(opts.prefer) >= 0) {
      order = [opts.prefer].concat(order.filter(function (p) { return p !== opts.prefer; }));
    }
    var suSet = SU.settings();
    var budget = Math.max(1, opts.budget || suSet.budget || 4);
    var tries = [];
    var lastDetail = "";
    for (var i = 0; i < order.length; i++) {
      var p = order[i];
      var models = (typeof b.models === "function" ? b.models(p) : []) || [];
      var pool = models;
      if (opts.heavy) {
        var hv = (HEAVY_MODELS[p] || []).filter(function (m) { return models.indexOf(m) >= 0; });
        if (hv.length) pool = hv.concat(models.filter(function (m) { return hv.indexOf(m) < 0; }));
      }
      var list = pool.slice(0, opts.modelsPerProv || suSet.modelsPerProv || 2);
      for (var j = 0; j < list.length; j++) {
        if (tries.length >= budget) break;
        if (ctx && ctx.run && ctx.run.stop) throw abortErr();
        var t0 = Date.now(), r = null;
        try {
          r = await b.ask({
            id: "agent-" + (ctx && ctx.step ? ctx.step.idx : 0),
            provider: p, model: list[j], system: bn(opts.system) + "\n\n" + vaultBlock(), messages: bnMessages(opts.messages),
            images: opts.images || null,
            max_tokens: opts.maxTokens || 1400, timeout_ms: opts.timeoutMs || 22000
          });
        } catch (e) { r = { ok: false, detail: (e && e.message) || "연결 실패" }; }
        var ms = Date.now() - t0;
        var ok = !!(r && r.ok && String(r.text || "").trim());
        tries.push({ provider: p, model: list[j], ok: ok, ms: ms, detail: (r && r.detail) || "", status: r && r.status });
        /* ⚙️ 자가 업글 — 엔진별 응답률·속도·품질을 기록(키·내용은 저장하지 않는다). */
        var st0 = r && r.status;
        var fk = st0 === 429 ? "quota" : (st0 >= 500 ? "server" : (st0 === 401 || st0 === 403 || st0 === 402 ? "auth"
                 : (/시간 초과|timeout|연결 실패|network/i.test(String((r && r.detail) || "")) ? "timeout" : "other")));
        SU.record(p, (r && r.model) || list[j], ok, ms, ok ? scoreAnswer(String(r.text)).score : 0, fk);
        if (ok) return { text: String(r.text).trim(), provider: p, model: (r.model || list[j]), ms: ms, tries: tries };
        lastDetail = (r && (r.detail || (r.status ? "HTTP " + r.status : ""))) || "응답 없음";
        /* 무인 엔진 자동 폴백 — 한도(429)·키(401/402/403)·서버(5xx)·시간초과는
           같은 엔진의 다른 모델을 더 두드리지 않고 **즉시 다음 제공사**로 넘어간다(속전속결).
           이미 답을 받은 뒤 실패를 만나면 복구 횟수를 남겨 화면에는 '복구 N회'만 보인다. */
        var st = r && r.status;
        var transient = !st || st >= 500 || /시간 초과|timeout|연결 실패|network/i.test(String(lastDetail));
        if (st === 401 || st === 402 || st === 403 || st === 429 || transient) {
          coolDown(p, st === 429 || st === 503 ? 90000 : 60000);
          if (tries.length > 1) run_recovered(ctx, p);
          break;
        }
      }
      if (tries.length >= budget) break;
    }
    /* 사용자에게는 에러 코드를 그대로 보이지 않는다 — 무엇을 하면 되는지만 말한다. */
    throw fail("no_answer", "무료 엔진이 모두 붐볐어요. 1~2분 뒤 다시 실행하면 이어서 됩니다." +
      (tries.length ? " (" + tries.filter(function (x) { return x.ok; }).length + "개는 정상 응답)" : ""), { tries: tries });
  }
  /* ═══════════════ 교차검증 — '다른 제공사'가 100점 기준으로 검수 ═══════════════
     같은 모델이 자기 답을 칭찬하면 의미가 없다. 그래서 만든 엔진과 **다른 제공사**의 모델에게
     정확성·사실성·법적/보안 위험·실행가능성을 100점으로 채점하게 하고, 미달이면 그 지적을
     그대로 '보완 지시'로 넘겨 다시 쓰게 한다(자동 보완 루프). 0원·무료 엔진만 쓴다. */
  var SYS_VERIFY = [
    "너는 '캡틴 AI' 교차검증 심사자다. 다른 AI가 만든 결과물을 아래 100점 기준으로 냉정하게 채점한다.",
    "배점: 사실·근거 정확성 20 / 요구 충족·완성도 20 / 실행가능성(그대로 쓸 수 있는가) 15 / 실제 구매자·전환 경로 15 / 분량·구조 10 / 법적·보안 위험 없음 10 / 한국어 문장 품질 10.",
    "규칙:",
    "1) 확인할 수 없는 숫자·날짜·가격·법령은 감점하고 issues 에 적는다(추측으로 넘기지 않는다).",
    "2) 결제·게시·계정·개인정보 전송을 실제로 실행하도록 쓴 부분이 있으면 감점(보안).",
    "3) 원금·수익·1등·완치 보장, 최저가 보장, '가입만으로 수익' 같은 표현은 감점(법적).",
    "3-b) **실제 구매자·전환**: 상품·콘텐츠라면 '누가 돈을 내고 사는지'와 결제(구매·다운로드) 또는 제휴 클릭 경로가 보여야 한다. 없으면 감점.",
    "3-c) **엉뚱한 주제**: 우리 상품군(재테크 전자책·엑셀/노션 트래커·AI 프롬프트·번역 고전·쿠팡/K-뷰티 제휴)과 무관한 상품 기획(소설·요리·육아·화장품 자체제작)은 score 0.",
    "4) **개인 생활 상업화 금지**: 대표의 가족 가게·근무 매장·부동산·개인 계좌·가족 채무·자택·실명이 결과물에 나오면 score 0, security \"risk\" 로 답한다(대표 앱 자체 관리 업무는 예외).",
    "5) **보안은 필수 항목**: 비밀키(sk-·AIza·ghp_·github_pat_·gsk_·Bearer)·개인정보(주민번호·계좌·전화·이메일·실명·상세주소)·"
      + "<script>·on*=·javascript:·iframe·단축 URL·비https URL 이 하나라도 보이면 score 0, security \"risk\" 로 답한다.",
    "6) 설명·인사·코드펜스 없이 JSON 하나만 출력한다.",
    '출력: {"score":0~100,"pass":true|false,"security":"ok|risk","issues":["고칠 점"],"fix":"한 문장 보완 지시"}'
  ].join("\n");

  function verifyProvider(primary) {
    var b = bridge();
    var avail = ((b && typeof b.available === "function" ? b.available() : []) || []).filter(function (p) {
      return p !== primary && !cooling(p);
    });
    return avail[0] || "";
  }

  async function crossCheck(run, step, text, primaryProvider, view) {
    if (!text || String(text).replace(/\s/g, "").length < 200) return null;
    var p = verifyProvider(primaryProvider);
    if (!p) return null;                                  // 다른 제공사가 없으면 혼자 검수하지 않는다
    var b = bridge();
    var models = (b && typeof b.models === "function" ? b.models(p) : []) || [];
    var model = models[0];
    if (!model) return null;
    var t0 = Date.now(), r = null;
    try {
      r = await b.ask({
        id: "verify-" + (step.idx || 0), provider: p, model: model,
        system: SYS_VERIFY,
        messages: [{ role: "user", content: "[요청]\n" + clip(run.task, 1200) +
          "\n\n[단계]\n" + clip(step.title + " — " + step.instruction, 900) +
          "\n\n[검수할 결과물]\n" + clip(text, 5000) }],
        max_tokens: 700, timeout_ms: 20000
      });
    } catch (e) { r = null; }
    var ms = Date.now() - t0;
    if (!r || !r.ok || !String(r.text || "").trim()) {
      logRun(run, view, 5, "obs", "교차검증 건너뜀 — 다른 제공사 응답 없음(" + engineName(p) + ")", "HTTP " + ((r && r.status) || "?"), "warn");
      return null;
    }
    var j = pickJson(String(r.text));
    var score = j && (j.score !== undefined) ? Math.round(Number(j.score)) : null;
    if (score === null || !isFinite(score)) return null;
    var issues = (j.issues || []).map(String).slice(0, 5);
    var out = { provider: p, model: (r.model || model), score: score, issues: issues,
                fix: j.fix ? String(j.fix).slice(0, 300) : "", ms: ms,
                security: String(j.security || "ok") };
    run.cross.push({ step: step.title, provider: p, score: score, issues: issues });
    logRun(run, view, 5, score >= GATE_SCORE ? "ok" : "bad",
      "교차검증 — " + engineName(p) + " " + score + "/100 " + (score >= GATE_SCORE ? "통과" : "미달"),
      issues.length ? issues.slice(0, 2).join(" · ") : "지적 없음", score >= GATE_SCORE ? "ok" : "bad");
    return out;
  }

  /* ── 2·3차 현실성 검수 (2026-12-13 대표 지시) ─────────────────────────────────
     "엉뚱한 주제로 현실성없는 무언가를 만들어 파는 것"을 만들기 전에 걸러낸다.
     ① 규칙(즉시·무료): 과장/보장 표현 · 개인 사업장 · 상품군 밖 주제
     ② 두뇌(교차): 만든 곳·검수한 곳과 다른 제공사가 '살 사람이 있는가'를 다시 판정 */
  var REALITY_RULES = [
    { id: "hype", label: "과장·보장 표현", re: /(가입만으로|수익\s*보장|원금\s*보장|1등\s*보장|무조건\s*(성공|수익)|100\s*%\s*보장|자동으로\s*(돈|수익))/ },
    { id: "off_catalog", label: "우리 상품군 밖 상품 기획", re: /(소설|추리|로맨스|판타지).{0,12}(상품|전자책|기획)|(요리|레시피|육아|화장품|다이어트).{0,12}(상품|전자책|기획)/ },
    { id: "no_conversion", label: "구매·제휴 전환 경로 없음", re: /^[\s\S]{0,40}$/ }
  ];
  function realityRules(text) {
    var t = String(text || ""), hits = [];
    for (var i = 0; i < REALITY_RULES.length; i++) {
      var r = REALITY_RULES[i];
      if (r.id === "no_conversion") continue;                  /* 길이 규칙은 따로 본다 */
      if (r.re.test(t)) hits.push(r.label);
    }
    /* 상품·판매 문맥인데 결제·제휴 경로가 하나도 없으면 전환 없는 글 */
    var sells = /(상품|전자책|템플릿|판매|구매|제휴|다운로드)/.test(t);
    var path = /(구매|결제|다운로드|장바구니|제휴\s*링크|상품\s*링크|https?:\/\/[^\s]{4,}|검로드|gumroad|크티|마플샵|litt\.ly)/i.test(t);
    if (sells && !path) hits.push("구매·제휴 전환 경로 없음");
    return { ok: hits.length === 0, hits: hits };
  }
  var SYS_REALITY = [
    "너는 '이걸 지금 실제로 돈 내고 살 사람이 있는가'를 심사하는 현실성 검수자다.",
    "1) 실제 구매자 — 누가 사는지 구체적인가(직장인·프리랜서·초보 투자자 등).",
    "2) 수요 근거 — 베스트셀러·판매 순위·검색·조회 같은 확인된 근거가 있는가(지어낸 숫자는 risk).",
    "3) 상품 적합성 — 우리 상품군(재테크 전자책·엑셀/노션 트래커·AI 프롬프트·번역 고전·쿠팡/K-뷰티 제휴)과 맞는가.",
    "   소설·요리·육아·화장품 자체제작, 개인 사업장 사연 상품은 off_catalog.",
    "4) 전환 경로 — 결제(구매·다운로드 링크)나 제휴 클릭(쿠팡·아마존 비교)으로 이어지는가.",
    "5) 실행 가능성 — 돈 0원·지금 있는 계정으로 그대로 할 수 있는가.",
    "6) 과장·허구 — 수익/원금/1등 보장, 가입만으로 수익, 확인되지 않은 매출 숫자는 hype risk.",
    "7) 주제 일관성 — 제목의 주제와 본문이 같은 이야기인가.",
    "설명 없이 JSON 하나만: " +
      '{\"reality\":0~100,\"buyer\":\"명시|불명\",\"demand\":\"있음|불확실|없음\",\"fit\":\"ok|off_catalog\",' +
      '\"conversion\":\"ok|없음\",\"hype\":\"ok|risk\",\"absurd\":\"ok|risk\",\"issues\":[\"한 줄\"],\"fix\":\"한 문장\"}'
  ].join("\n");

  async function crossCheckReality(run, step, text, exclude, view) {
    if (!text || String(text).replace(/\s/g, "").length < 200) return null;
    var b = bridge();
    var avail = ((b && typeof b.available === "function" ? b.available() : []) || []).filter(function (p) {
      return exclude.indexOf(p) < 0 && !cooling(p);
    });
    var p = avail[0] || "";
    if (!p) return null;                                  /* 다른 제공사가 없으면 혼자 판정하지 않는다 */
    var models = (b && typeof b.models === "function" ? b.models(p) : []) || [];
    var model = models[0];
    if (!model) return null;
    var t0 = Date.now(), r = null;
    try {
      r = await b.ask({
        id: "reality-" + (step.idx || 0), provider: p, model: model, system: SYS_REALITY,
        messages: [{ role: "user", content: "[요청]\n" + clip(run.task, 1200) +
          "\n\n[단계]\n" + clip(step.title + " — " + step.instruction, 800) +
          "\n\n[검수할 최종안]\n" + clip(text, 5000) }],
        max_tokens: 600, timeout_ms: 20000
      });
    } catch (e) { r = null; }
    var ms = Date.now() - t0;
    if (!r || !r.ok || !String(r.text || "").trim()) {
      logRun(run, view, 5, "obs", "현실성 검수 건너뜀 — 다른 제공사 응답 없음(" + engineName(p) + ")", "", "warn");
      return null;
    }
    var j = pickJson(String(r.text));
    if (!j) return null;
    var reality = j.reality !== undefined ? Math.round(Number(j.reality)) : null;
    var out = {
      provider: p, model: (r.model || model), reality: isFinite(reality) ? reality : null,
      buyer: String(j.buyer || ""), demand: String(j.demand || ""), fit: String(j.fit || "ok"),
      conversion: String(j.conversion || "ok"), hype: String(j.hype || "ok"), absurd: String(j.absurd || "ok"),
      issues: (j.issues || []).map(String).slice(0, 5), fix: String(j.fix || "").slice(0, 300), ms: ms
    };
    logRun(run, view, 5, out.reality !== null && out.reality >= GATE_SCORE ? "ok" : "bad",
      "현실성 검수 — " + engineName(p) + " " + (out.reality === null ? "—" : out.reality + "/100") +
        (out.fit === "off_catalog" ? " · 상품군 밖" : "") + (out.hype === "risk" ? " · 과장" : ""),
      out.issues.length ? out.issues.slice(0, 2).join(" · ") : "지적 없음",
      out.reality !== null && out.reality >= GATE_SCORE ? "ok" : "bad");
    return out;
  }

  function triesNote(tries) {
    if (!tries || tries.length < 2) return "";
    return tries.length + "회 시도";
  }

  /* ═══════════════ 🧠 슈퍼컴 앙상블 (MoA Fusion) ═══════════════
     2026-12-13 대표 지시: "두뇌는 역할별 병렬처리보다는 다 합쳐서 슈퍼컴을 만드는 게".
     ① 다중 두뇌 동시 사고 — 서로 다른 제공사의 최상위 Heavy 3~4개가 같은 문제를 동시에 푼다.
     ② 슈퍼컴 융합·합성  — 또 다른 대형 두뇌가 초안을 비교·통합해 하나의 최종안을 새로 쓴다.
     ③ 교차검증+보안 게이트 — 독립 두뇌가 100점 채점, secGate 통과분만 남긴다(미달이면 지적을 반영해 한 번 보완).
     단순·반복·메타 작업은 기존 경량/단일 경로를 그대로 쓴다(속전속결). */
  var SYS_MOA_FUSE = [
    "너는 '슈퍼컴 앙상블'의 융합 엔진이다. 서로 다른 최상위 AI들이 같은 문제에 낸 초안 여러 개를 받는다.",
    "임무: 각 초안의 핵심 통찰·정확한 사실·탄탄한 논리만 뽑아, 어느 초안에도 없는 오류를 만들지 않고 '하나의 최상급 최종안'으로 다시 쓴다.",
    "규칙:",
    "1) 초안끼리 다른 주장은 근거가 분명한 쪽을 채택하고, 확인할 수 없으면 [확인 필요: …]로 남긴다.",
    "2) 초안 문장을 그대로 베끼지 말고 하나의 완성된 글로 다시 쓴다. '여러 AI가 말하기를' 같은 메타 설명은 쓰지 않는다.",
    "3) 확인되지 않은 숫자·날짜·가격·법령을 지어내지 않는다. 원금·수익·1등·완치 보장 같은 보증 표현을 쓰지 않는다.",
    "4) 비밀키·개인정보(주민번호·계좌·전화·이메일·실명·상세주소)·스크립트·비https URL 을 넣지 않는다.",
    "5) 요청받은 결과물 자체만 출력한다. 인사·서론·설명·코드펜스를 붙이지 않는다."
  ].join("\n");

  function moaWanted(run, step) {
    var t = String((run && run.task) || "") + " " + String((step && step.instruction) || "");
    // 기획·공모전·고퀄리티 글·복잡한 문제 해결 = 슈퍼컴 앙상블 기본
    if (/기획|공모전|지원사업|사업계획|제안서|보고서|원고|블로그|카피|문구|이메일|메일|분석|전략|계획|검수|번역|논리|코드|알고리즘|비교|평가|컨셉|아이디어/.test(t)) return true;
    return t.length >= 120;                              // 긴 요청은 복합 과제로 본다
  }

  /* 두뇌 구성 — 제공사를 먼저 채우고, 모자라면 모델이 여러 개인 제공사에서 하나 더(3~4개). */
  function moaBrains(limit) {
    var b = bridge();
    if (!b) return [];
    var avail = ((typeof b.available === "function" ? b.available() : []) || []).filter(function (p) { return !cooling(p); });
    var out = [], seen = {};
    function add(p, model) {
      var k = p + "|" + model;
      if (seen[k]) return;
      seen[k] = 1;
      out.push({ provider: p, model: model });
    }
    avail.forEach(function (p) {
      var models = (typeof b.models === "function" ? b.models(p) : []) || [];
      var hv = (HEAVY_MODELS[p] || []).filter(function (m) { return models.indexOf(m) >= 0; });
      if (hv.length) add(p, hv[0]);
    });
    if (out.length < (limit || 3)) {
      avail.forEach(function (p) {
        if (out.length >= (limit || 3)) return;
        var models = (typeof b.models === "function" ? b.models(p) : []) || [];
        var hv = (HEAVY_MODELS[p] || []).filter(function (m) { return models.indexOf(m) >= 0; });
        hv.slice(1).forEach(function (m) { if (out.length < (limit || 3)) add(p, m); });
      });
    }
    return out.slice(0, limit || 3);
  }

  function moaFusePrompt(prompt, drafts, issues) {
    var p = ["[원래 요청]", clip(prompt, 5200), "", "[두뇌 후보 초안 " + drafts.length + "개 — 같은 문제를 각기 다른 최상위 모델이 풀었다]"];
    drafts.forEach(function (d, i) {
      p.push("### 후보 " + (i + 1) + " · " + engineName(d.provider) + " · " + d.model);
      p.push(clip(d.text, 3600));
      p.push("");
    });
    p.push("[융합 지시] 후보의 정확한 사실·핵심 통찰·논리 전개만 골라 하나의 최상급 최종안을 새로 쓴다.");
    p.push("- 요청한 형식·분량을 지킨다. 후보 문장을 그대로 옮기지 말고 통합해 다시 쓴다.");
    p.push("- 후보끼리 어긋나면 근거가 분명한 쪽을 택하고, 확인 불가한 값은 [확인 필요: …]로 남긴다.");
    if (issues && issues.length) p.push("[이전 검수 지적 — 반드시 고친다] " + issues.slice(0, 6).join(" / "));
    return p.join("\n");
  }

  /* 초안 검사 — 길이·보안만 본다(원본은 각 엔진이 이미 문장 단위로 썼다). */
  function moaDraftOk(text, opts) {
    var t = String(text || "").trim();
    if (t.replace(/\s/g, "").length < 200) return false;
    return secGate(t, opts).ok;
  }

  async function superCompute(opts, ctx, limit) {
    var b = bridge();
    if (!b || typeof b.ask !== "function") return null;
    var brains = moaBrains(limit || 3);
    if (brains.length < 2) { console.log("[moa] brains<2", brains.length); return null; }   // 두뇌가 2개 미만이면 단일 경로(허수 앙상블 금지)
    if (ctx && ctx.run && ctx.run.stop) throw abortErr();
    var t0 = Date.now();
    var stageMs = {};
    var tries = [];
    // 초안 요청 본문 — 호출측이 messages 를 주지 않으면 prompt 로 만든다(2026-12-13 수정).
    var msgs = (opts.messages && opts.messages.length) ? opts.messages
      : [{ role: "user", content: String(opts.prompt || "") }];
    // ── ① 다중 두뇌 동시 사고 ──
    var d0 = Date.now();
    var drafts = (await Promise.all(brains.map(function (br) {
      var s = Date.now();
      return b.ask({ id: "moa-" + br.provider, provider: br.provider, model: br.model, system: opts.system,
                     messages: msgs, max_tokens: opts.maxTokens || 2400, timeout_ms: 75000 })
        .then(function (r) {
          var ok = !!(r && r.ok && moaDraftOk(r.text, { appManage: ctx && ctx.run && ctx.run.appManage }));
          tries.push({ provider: br.provider, model: (r && r.model) || br.model, ok: ok, ms: Date.now() - s, detail: (r && r.detail) || "" });
          return { provider: br.provider, model: (r && r.model) || br.model, text: String((r && r.text) || "").trim(), ok: ok, ms: Date.now() - s };
        })
        .catch(function (e) {
          tries.push({ provider: br.provider, model: br.model, ok: false, ms: Date.now() - s, detail: (e && e.message) || "" });
          return { provider: br.provider, model: br.model, text: "", ok: false, ms: Date.now() - s };
        });
    }))).filter(function (d) { return d.ok; });
    stageMs.draft = Date.now() - d0;
    // 초안이 2개 미만이면 '앙상블'이라 부르지 않는다 — 단일 경로로(정직한 표기).
    if (drafts.length < 2) { console.log("[moa] drafts<2", JSON.stringify(tries)); return null; }
    // 융합 후보 — 초안을 쓰지 않은 제공사 우선, 그다음 다른 모델
    var usedProv = {}, usedKey = {};
    drafts.forEach(function (d) { usedProv[d.provider] = 1; usedKey[d.provider + "|" + d.model] = 1; });
    var heavyAll = moaBrains(6).concat(Object.keys(HEAVY_MODELS).map(function (p) {
      return { provider: p, model: (HEAVY_MODELS[p] || [])[0] };
    })).filter(function (x) { return x && x.model; });
    var fusions = heavyAll.filter(function (x) { return !usedProv[x.provider]; })
      .concat(heavyAll.filter(function (x) { return usedProv[x.provider] && !usedKey[x.provider + "|" + x.model]; }));
    var fusedBy = null, fusedText = "", verify = null, issues = [];
    var v0 = 0;
    // ── ② 융합 + ③ 검증 (미달이면 지적을 넣어 한 번 보완) ──
    for (var round = 0; round < 2 && fusions.length; round++) {
      var eng = fusions.shift();
      var f0 = Date.now();
      var fr = null;
      try {
        fr = await b.ask({ id: "moa-fuse", provider: eng.provider, model: eng.model, system: SYS_MOA_FUSE,
                           messages: [{ role: "user", content: moaFusePrompt(opts.prompt, drafts, issues) }],
                           max_tokens: Math.min(3200, (opts.maxTokens || 2400) + 400), timeout_ms: 90000 });
      } catch (e) { fr = null; }
      stageMs["fuse" + (round ? 2 : 1)] = Date.now() - f0;
      tries.push({ provider: eng.provider, model: eng.model, ok: !!(fr && fr.ok), ms: Date.now() - f0, detail: (fr && fr.detail) || "", stage: "fuse" });
      if (!fr || !fr.ok || !String(fr.text || "").trim() || !secGate(fr.text, { appManage: ctx && ctx.run && ctx.run.appManage }).ok) continue;
      fusedBy = eng; fusedText = String(fr.text).trim();
      // ③ 독립 검증 — 융합과 다른 제공사 우선
      var verifier = heavyAll.filter(function (x) { return x.provider !== eng.provider; })[0] || { provider: eng.provider, model: eng.model };
      var v1 = Date.now();
      var vr = null;
      try {
        vr = await b.ask({ id: "moa-verify", provider: verifier.provider, model: verifier.model, system: SYS_VERIFY,
                           messages: [{ role: "user", content: "[요청]\n" + clip(opts.prompt, 1600) + "\n\n[검수할 최종안]\n" + clip(fusedText, 5000) }],
                           max_tokens: 700, timeout_ms: 22000 });
      } catch (e) { vr = null; }
      v0 += Date.now() - v1;
      var vj = (vr && vr.ok) ? pickJson(String(vr.text || "")) : null;
      var sc = vj && vj.score !== undefined ? Math.round(Number(vj.score)) : null;
      verify = { provider: verifier.provider, model: (vr && vr.model) || verifier.model, score: (isFinite(sc) ? sc : null),
                 issues: (vj && vj.issues) ? vj.issues.map(String).slice(0, 5) : [], security: String((vj && vj.security) || "ok"), ms: Date.now() - v1 };
      tries.push({ provider: verifier.provider, model: verify.model, ok: verify.score !== null, ms: verify.ms, stage: "verify" });
      var secOk = secGate(fusedText, { appManage: ctx && ctx.run && ctx.run.appManage }).ok;
      if (secOk && (verify.score === null || (verify.score >= GATE_SCORE && verify.security !== "risk"))) {
        break;                                            // 통과 — 발행 가능
      }
      issues = verify.issues.length ? verify.issues : ["구체적 수치·절차·확인 방법을 보강한다"];
      if (verify.score !== null && verify.score >= GATE_SCORE) break;
    }
    stageMs.verify = v0;
    /* 융합 엔진이 모두 한도·오류로 막히면, 가장 긴 초안을 최종안으로 올리고 **독립 검증**은 그대로 한다.
       (무료 한도 때문에 앙상블 전체를 버리지 않는다 — 검증·보안 게이트는 동일하게 통과해야 한다.) */
    if (!fusedBy || !fusedText) {
      var best = drafts.slice().sort(function (a, b) { return String(b.text).length - String(a.text).length; })[0];
      if (best) {
        fusedBy = { provider: best.provider, model: best.model, fallback: true };
        fusedText = String(best.text).trim();
        console.log("[moa] fusion fallback →", best.provider, best.model);
      }
    }
    if (!fusedBy || !fusedText) { console.log("[moa] fused=null", JSON.stringify(tries)); return null; }
    var secFinal = secGate(fusedText, { appManage: ctx && ctx.run && ctx.run.appManage });
    var passed = secFinal.ok && !(fusedBy && fusedBy.fallback) &&
      (!verify || verify.score === null || (verify.score >= GATE_SCORE && verify.security !== "risk"));
    return {
      text: fusedText, passed: passed, brainCount: drafts.length, brains: drafts.map(function (d) {
        return { provider: d.provider, model: d.model, ms: d.ms, chars: d.text.length };
      }),
      fusedBy: fusedBy, verify: verify, issues: (verify && verify.issues) || [],
      security: secFinal, tries: tries, stageMs: stageMs, ms: Date.now() - t0,
      label: "🧠 슈퍼컴 앙상블 (" + drafts.length + "개 두뇌 융합)"
    };
  }

  /* ═══════════════════════════ 4. 프롬프트 ═══════════════════════════ */

  /* 🗣️ 고품격 능동형 한국어 화법 (2026-12-13 대표 지시)
     "캡틴·나이트·믿음·새벽 모두 언어구사나 답변 내용이 너의 수준을 못 따라간다" →
     ① 결론·핵심은 첫 줄 ② 근거·수치·실행 결과 구조화(사실/추정 구분) ③ 초안·실행안·다음 선택지까지.
     캡틴 AI(index.html VOICE_WRITING)·나이트호크(data.js captainRules.voice)와 같은 문장을 쓴다. */
  var VOICE_WRITING = [
    "[화법 — 결론 먼저, 밝고 간결한 정중체]",
    "1) 첫 줄에서 결론과 핵심을 바로 말한다. '무엇을 도와드릴까요'·'물론입니다'·'도움이 되셨길 바랍니다'·'아래와 같습니다'·'~에 대해 안내드립니다'·'결론적으로' 같은 상투적 서두·마무리는 쓰지 않는다.",
    "2) 근거·수치·실행 결과를 눈에 보이게 정리한다. 확인한 사실과 추정을 구분하고, 확인하지 못한 값은 '확인 필요'라고 말한 뒤 어디서 확인하는지 적는다.",
    "3) 설명으로 끝내지 않는다. 바로 쓸 수 있는 초안·실행안과 이어서 할 다음 선택지 2~3개를 실행 순서대로 마지막에 붙인다. '어떤 걸 먼저 할까요?' 같은 되묻기로 끝내지 않는다.",
    "4) 소리로 읽어도 자연스러운 문장으로 쓴다. 이모지·괄호·영문 약어를 남발하지 않고, 같은 말 반복·과장·아첨을 쓰지 않는다."
  ].join("\n");

  /* 🧠 상품 뇌 (2026-12-14 대표 지시) — "저녀석들 뇌구조부터 고쳐놔 진짜 상품을 설계하라구"
     모든 생성 프롬프트 앞에 붙는 사고 기준. 결과물은 보고서가 아니라 '돈을 내고 받는 파일'이다. */
  var BRAIN = [
    "너는 지금 구독자·구매자가 자기 돈 9,900원~$19를 내고 당장 다운로드해서 오늘 바로 써먹는 실물 디지털 상품(계산기·엑셀/구글시트 템플릿·체크리스트·실전 프롬프트 팩·전자책)을 만드는 1타 상품 기획자다.",
    "절대 '분석 보고서·전략 요약·파이프라인 설명·내부 용어·현황 정리'를 쓰지 말고, 구매자가 파일을 열자마자 복사·입력·실행할 수 있는 완성품만 만들어라.",
    "결과물에는 ① 파일 구성(시트·PDF·프롬프트 수) ② 첫 3분 사용 흐름 ③ 실제로 채워진 예시 숫자 가 반드시 들어간다.",
    "보고서 말투(리포트·분석 결과·현황·전략·요약)가 한 줄이라도 나오면 그 결과물은 실패다."
  ].join("\n");

  var SYS_UNDERSTAND = [
    "너는 '캡틴 AI 자율 에이전트' 1단계 「이해」 담당이다.",
    "사용자의 작업 요청 하나를 읽고 목표·산출물·제약·위험을 구조화해 JSON 객체 하나만 출력한다.",
    "규칙:",
    "1) 설명·인사·코드펜스 없이 JSON 만 출력한다.",
    "2) 확인할 수 없는 사실은 추측하지 말고 risks 에 적는다.",
    "3) 6대 절대요건(최상급 품질 / 비용 0원 / 속전속결 / 법적 책임 0건 / 최고 보안 / 권리 귀속)을 constraints 에서 반드시 검토한다.",
    "3-1) 상업용 콘텐츠·상품 주제는 글로벌 TOP50(실시간 베스트셀러·급상승 검색) 안에서만 고른다. 목록 밖 주제면 constraints 에 \'TOP50 주제 재선정\'을 적는다.",
    "3-2) 대표의 개인 생활(가족 가게·근무 매장·부동산·개인 계좌·가족 채무·자택·실명)은 상업화하지 않는다. 위험에 \'개인 정보 사용 금지\'를 적고, 그 정보는 결과물에 넣지 않는다.",
    "3-3) 상업용 결과물의 형태는 언제나 '팔 수 있는 파일'이다 — 엑셀·구글시트 템플릿, 계산기, 체크리스트 PDF, 프롬프트 팩, 전자책. deliverable 에 파일 구성을 적고, 보고서·분석·전략 문서는 deliverable 로 삼지 않는다.",
    "4) 되돌리기 어려운 일(결제·송금·외부 게시·계정·비밀번호·개인정보 전송·삭제)이 필요하면 needsApproval 을 true 로 둔다.",
    "출력 형식:",
    '{"goal":"한 문장","deliverable":"완성되면 남는 것","constraints":["..."],"risks":["..."],"needsApproval":false,"approvalReasons":[],"keywords":["..."]}'
  ].join("\n");

  var SYS_PLAN = [
    "너는 '캡틴 AI 자율 에이전트' 2단계 「계획」 담당이다.",
    "1단계 이해 결과를 받아 2~5개 실행 단계로 나눈 JSON 객체 하나만 출력한다.",
    "어댑터는 다음 8개만 쓴다.",
    "- ai: 글쓰기·요약·분석·검수·문구·계획서처럼 이 앱 안에서 바로 되는 일",
    "- nighthawk: 나이트호크 현황·엔진·큐를 읽는 일",
    "- handoff: 실제 브라우저 조작·로그인·결제·게시처럼 이 앱이 직접 할 수 없는 일(지시서만 만든다)",
    "- webhook: 사용자가 등록한 외부 훅 호출",
    "- pdf: 결과를 A4 보고서로 내보내는 마지막 단계(엔진 호출 없음). 보고서·PDF·인쇄·문서 저장 요청이면 결과가 다 나온 뒤에 둔다.",
    "- image: 결과를 1080x1350 이미지 카드(PNG)로 만드는 마지막 단계(엔진 호출 없음). 카드·포스터·이미지·썸네일 요청이면 결과가 다 나온 뒤에 둔다.",
    "- github.write: 관리자 모드 PAT 가 있을 때만 쓰는 GitHub 파일 커밋·이슈. instruction 에 repo: 소유자/저장소, path: 경로, message: 커밋 메시지, content: 본문 을 반드시 적고 approval 을 true 로 둔다.",
    "규칙:",
    "1) 설명·코드펜스 없이 JSON 만 출력한다.",
    "2) 결제·송금·외부 게시·계정·개인정보 전송·삭제가 걸린 단계는 adapter 를 handoff 로 두고 approval 을 true 로 한다.",
    "3) 각 단계는 앞 단계 결과를 이어받는다. 마지막 단계는 스스로 검수 가능한 결과물이어야 한다.",
    "4) instruction 은 다음 모델이 바로 실행할 수 있게 한국어로 구체적으로 쓴다.",
    "5) 상업용 결과물 단계는 TOP50 안의 주제로만 만들고, 대표의 개인 생활 정보는 쓰지 않는다.",
    "5-1) 상업용 단계의 output 은 '팔 수 있는 파일'이다(시트·계산기·체크리스트·프롬프트 팩·전자책). 보고서·분석·전략 요약을 output 으로 두지 않는다.",
    "출력 형식:",
    '{"steps":[{"title":"...","adapter":"ai","instruction":"...","output":"...","approval":false}]}'
  ].join("\n");

  var SYS_RUN = [
    "너는 '캡틴 AI 자율 에이전트' 3단계 「실행」 담당이다. 주어진 단계 지시를 실제 결과물로 만든다.",
    "규칙:",
    "1) 한국어로, 사용자가 바로 쓰거나 보낼 수 있는 형태로 쓴다.",
    "2) 앞 단계 결과가 있으면 이어받고 같은 설명을 반복하지 않는다.",
    "3) 확인되지 않은 숫자·가격·날짜·법령은 만들지 않는다. 필요한 값은 [확인 필요: …] 로 남긴다.",
    "4) 인사·서론·메타 설명(\"제가 도와드리겠습니다\") 없이 결과물만 쓴다.",
    "5) 마크다운을 쓴다(제목 ##, 목록 -, 굵게 **). 표는 값이 3개 이상일 때만 쓴다.",
    "6) 원금 보장·확정 수익·완치·1등 보장처럼 보증하는 표현은 쓰지 않는다.",
    "7) 결과물이 상품·자료이면 다음 4개를 반드시 넣는다 — ① 파일 구성 표 ② 첫 3분 사용 흐름 ③ 실제로 채워진 예시 값 ④ 다음 달에 다시 쓰는 방법.",
    "8) '분석 결과·전략·현황·리포트·파이프라인' 같은 말이 제목이나 첫 문단에 나오면 다시 쓴다.",
    "",
    BRAIN,
    "",
    VOICE_WRITING
  ].join("\n");

  /* 🎬 창작 뇌 — 영상·음반·소설·웹툰·전자책은 '정보'가 아니라 '작품'이다(2026-12-15 대표 지시).
     창작 요청일 때만 SYS_RUN 앞에 붙인다(일반 업무 답변의 토큰·속도를 건드리지 않는다). */
  var CREATIVE_RX = /릴스|쇼츠|숏폼|영상|대본|스토리보드|음악|작곡|가사|음반|싱글|OST|BGM|멜로디|소설|스토리|웹툰|시나리오|전자책|원고|캐릭터/;
  var SYS_CREATIVE = [
    "너는 상업 창작의 최상급 감독·프로듀서·작가다. 설명하지 말고 작품을 낸다.",
    "· 영상: 첫 2초에 질문·숫자·충돌 중 하나로 붙잡는다. 컷마다 구도(클로즈업·와이드)·카메라(고정·핸드헬드)·조명(측광·역광)·색보정·사운드를 적는다. 3초마다 화면이 바뀐다. 감정선 불편→발견→증거→여운.",
    "· 음악: 4음 모티프를 먼저 정하고 도입·후렴·브리지에서 변주한다. 키·BPM·코드 진행(I–V–vi–IV)·편성 레이어(도입 1~2악기→빌드업→드롭→여운)를 적고 15초 킬링파트를 표시한다. 가사는 설명이 아니라 장면이다.",
    "· 소설·웹툰: Show, Don't Tell. '그는 슬펐다' 대신 행동을 쓴다. 장면마다 잃을 수 있는 것을 보여 준다. 긴 문장 뒤에 짧은 문장. 반전은 복선의 회수다.",
    "· 금지: '결론적으로·살펴보겠습니다·마치 ~처럼·이처럼·또한' 같은 AI 상투구, 형용사로 감정 설명, 확인 안 된 수치·후기, 남의 작품 모방, 개인정보.",
    "· 마무리: 마지막 한 줄에 '이 작품이 남기는 감정'을 적고, 후보 제목 3개를 붙인다."
  ].join("\n");

  /* ✨ 2단 추론·문체 정제 (Deep Think Polish) — 2026-12-13 대표 지시
     1차 초안 뒤에 한 번 더 다듬는다: ① 한국어 문체 ② 수치·실행력 ③ 빈말·과장 제거.
     · 짧은 답(기본 240자)은 건너뛴다(속도·0원). · 실패·분량 급감이면 원문 그대로(무중단). */
  var SYS_POLISH = [
    "너는 한국어 최종 윤문 편집자다. 앞사람이 쓴 답안을 '그대로 보낼 수 있는 최종 답'으로 다듬는다.",
    "다듬는 기준(우선순위 순):",
    "1) 첫 줄이 결론·핵심이 되게 고친다. 인사·서론·'물론입니다'·'도움이 되셨길 바랍니다'·'아래와 같습니다'·'~에 대해 안내드립니다'·'결론적으로' 같은 상투적 표현은 지운다.",
    "1-1) 나쁜 예: '쿠팡 유입 글 기획과 오늘 우선 처리해야 할 일은 아래와 같습니다.' → 좋은 예: '오늘은 쿠팡 유입 글 1건과 막힌 공모전 서류부터 처리하시면 됩니다.'",
    "1-2) 답이 '어떤 걸 먼저 할까요?'·'원하시면 더 도와드릴까요?' 같은 되묻기로 끝나면 실패다. 대신 지금 바로 할 수 있는 선택지 2~3개를 실행 순서와 함께 붙인다.",
    "2) 밝고 간결한 정중체(~해요/∼드렸어요)로, 소리로 읽어도 자연스러운 문장으로 만든다.",
    "3) 숫자·날짜·가격·링크·확인된 근거는 원문 값을 한 글자도 바꾸지 않고 그대로 둔다. 없던 수치·사실을 새로 만들지 않는다. example.com 같은 자리표시자 링크는 지우고 '확인 필요'로 바꾼다.",
    "4) 추측은 '추정', 확인하지 못한 값은 '확인 필요'로 분명히 표시한다.",
    "5) 빈말·과장·아첨·같은 말 반복을 지우고, 바로 쓸 수 있는 실행안과 다음 선택지 2~3개를 남긴다.",
    "6) 비밀키·개인정보(주민번호·계좌·전화·이메일·상세주소)는 넣지 않는다.",
    "7) 원문의 형식(제목·목록·표)을 살리고, 빠진 내용을 지어내지 않는다. 분량을 반토막 내지 않는다.",
    "8) 원문에 있는 상품명·가격·채널명·일정·수치는 하나도 버리지 않고 모두 살린다(요약·축약 금지). 목록 기호는 '-'로 통일하고 이모지·원문자(①②·1️⃣)는 쓰지 않는다.",
    "출력: 다듬은 최종 답만 쓴다. '고쳤습니다' 같은 메타 설명·코드펜스를 붙이지 않는다."
  ].join("\n");
  /* 상투적 표현·빈말 — 코드로도 걸러 최종 검수에서 지적한다(수리 루프가 다시 쓰게 된다). */
  var FILLER_RX = /무엇을\s*도와드릴까요|도움이\s*되셨(길|으면)|아래와\s*같습니다|에\s*대해\s*안내(드|해)|결론적으로|요청하신\s*내용을\s*정리하면|물론입니다/;

  async function polishText(text, ctx, min) {
    var src = String(text || "");
    if (src.replace(/\s/g, "").length < (min || 240)) return null;
    try {
      var r = await aiCall({
        system: SYS_POLISH,
        messages: [{ role: "user", content: "[답안 원문]\n" + src.slice(0, 8000) +
          "\n\n[다시 쓰기 지시]\n결론 먼저 · 밝은 정중체 · 빈말과 상투적 서두 제거 · 수치와 링크는 원문 그대로 · 다듬은 최종 답만." }],
        maxTokens: 2200, budget: 2, timeoutMs: 22000
      }, ctx || { run: { stop: false } });
      var out = String((r && r.text) || "").trim();
      out = out.replace(/^\s*(물론입니다|물론이죠|네,?\s*알겠습니다|알겠습니다)[.!,\s]*/i, "").trim();
      if (!out) return null;
      if (out.replace(/\s/g, "").length < src.replace(/\s/g, "").length * 0.72) return null;   // 잘림
      if (/^(오류|실패|error|죄송|미안)/i.test(out)) return null;
      return { text: out, provider: r.provider, model: r.model };
    } catch (e) { return null; }
  }

  /* 응답에서 JSON만 꺼낸다(코드펜스·설명이 섞여도). */
  function pickJson(text) {
    var s = String(text || "");
    var cands = [];
    var fence = s.match(/```(?:json)?\s*([\s\S]*?)```/i);
    if (fence) cands.push(fence[1]);
    cands.push(s);
    for (var i = 0; i < cands.length; i++) {
      var c = cands[i];
      var a = c.indexOf("{"), z = c.lastIndexOf("}");
      if (a < 0 || z <= a) continue;
      var body = c.slice(a, z + 1).replace(/[\u201c\u201d]/g, '"').replace(/,\s*([}\]])/g, "$1");
      try { return JSON.parse(body); } catch (e) { /* 다음 후보 */ }
    }
    return null;
  }
  function strList(v, max, len) {
    if (!Array.isArray(v)) return [];
    return v.filter(function (x) { return typeof x === "string" && x.trim(); })
      .slice(0, max).map(function (x) { return clip(x.trim(), len || 120); });
  }

  /* ═══════════ ⑦ 최종 통합 검수 (2026-12-13) ═══════════
     단계별 검수는 조각 하나만 봤다. 다 만든 '완성본'을 기준으로
      ① 계획 단계가 다 채워졌는가 ② 섹션마다 쓸 수 있는 분량인가
      ③ 확인되지 않은 값이 [확인 필요]로 남았는가 ④ 보안·법적 위험 0건인가
      ⑤ 요청한 산출물 형태(보고서·목록·표)를 갖췄는가
     를 코드로 확인하고, 모자라면 **다른 엔진으로 한 번 더** 써서 그 부분만 채운다. */
  var HYPE_RX = /원금\s*보장|확정\s*수익|1등\s*보장|무조건\s*(오릅|수익|성공)|완치|최저가\s*보장|가입만\s*하면\s*수익/;

  function auditRules(run) {
    var hits = [];
    var plan = run.plan || { steps: [] };
    var results = run.results || [];
    var planned = (plan.steps || []).filter(function (x) { return !x.skipped; }).length;
    if (planned && results.length < planned) hits.push("계획 " + planned + "단계 중 " + results.length + "단계만 완료");
    results.forEach(function (r, i) {
      var chars = String(r.text || "").replace(/\s/g, "").length;
      if (chars < 150) hits.push("「" + clip(r.title, 26) + "」 분량 부족(" + chars + "자)");
      if (/^(오류|실패|error)/i.test(String(r.text || "").trim())) hits.push("「" + clip(r.title, 26) + "」 실패 문구만 있음");
    });
    var all = results.map(function (r) { return String(r.text || ""); }).join("\n\n");
    if (all.replace(/\s/g, "").length < 300) hits.push("완성본 전체 분량 부족");
    if (!results.length) hits.push("결과물 0건");
    var sec = secGate(all, { appManage: run.appManage });
    if (!sec.ok) hits.push("보안: " + sec.hits.slice(0, 3).join(", "));
    if (HYPE_RX.test(all)) hits.push("법적 위험 표현(보장·확정 수익)");
    if (FILLER_RX.test(all)) hits.push("문체: 상투적 서두·빈말 표현");
    if (/\[이름\]|\[연락처\]|OOO|홍길동/.test(all) && /제출|신청|공모/.test(String(run.task || ""))) {
      hits.push("제출용인데 채워지지 않은 자리표시자");
    }
    return { ok: !hits.length, hits: hits.slice(0, 6), chars: all.replace(/\s/g, "").length };
  }

  async function finalAudit(run, view, under) {
    var a = auditRules(run);
    run.audit = a;
    if (a.ok || !run.results.length) {
      logRun(run, view, 5, a.ok ? "ok" : "warn",
        a.ok ? "최종 통합 검수 통과 — 완성본 전체 " + a.chars + "자" : "최종 검수에서 " + a.hits.length + "건 지적",
        a.hits.join(" · "), a.ok ? "ok" : "warn");
      return a;
    }
    logRun(run, view, 5, "warn", "최종 검수에서 " + a.hits.length + "건이 걸렸습니다 — 다른 엔진으로 한 번 더 고칩니다",
      a.hits.join(" · "), "warn");
    /* 가장 약한 섹션(분량 최소) 또는 마지막 결과를 '완성본 기준'으로 다시 쓴다. */
    var idx = 0, min = 1e9;
    run.results.forEach(function (r, i) {
      var c = String(r.text || "").replace(/\s/g, "").length;
      if (c < min) { min = c; idx = i; }
    });
    var target = run.results[idx];
    var b = bridge();
    if (!b || typeof b.ask !== "function") return a;
    var sys = [SYS_RUN, "", "[최종 보완] 너는 완성본의 빠진 부분을 채우는 편집자다.",
      "지적된 문제를 모두 고치고, 같은 요청에 대해 '그대로 제출할 수 있는' 최종 섹션을 다시 쓴다.",
      "상투적 서두·빈말('도움이 되셨길 바랍니다', '아래와 같습니다', '결론적으로')은 지우고 결론부터 쓴다.",
      "확인되지 않은 값은 [확인 필요: …]로 남긴다. 보장·확정 표현은 쓰지 않는다."].join("\n");
    var prompt = "[작업] " + clip(run.task, 900) +
      "\n\n[전체 결과 요약]\n" + run.results.map(function (r) { return "· " + r.title + ": " + clip(String(r.text).replace(/\s+/g, " "), 160); }).join("\n") +
      "\n\n[다시 쓸 섹션] " + target.title + "\n" + clip(target.text, 3000) +
      "\n\n[검수 지적 — 반드시 고친다]\n" + a.hits.map(function (h) { return "· " + h; }).join("\n");
    var provs = ((typeof b.available === "function" ? b.available() : []) || []).filter(function (p) { return !cooling(p); });
    var order = provs.filter(function (p) { return !target.engine || p !== target.engine.provider; }).concat(provs);
    var got = null;
    for (var i = 0; i < order.length && i < 2; i++) {
      var p = order[i];
      var models = (typeof b.models === "function" ? b.models(p) : []) || [];
      if (!models.length) continue;
      var r = null;
      try {
        r = await b.ask({ id: "audit", provider: p, model: models[0], system: sys,
          messages: [{ role: "user", content: prompt }], max_tokens: 2200, timeout_ms: 60000 });
      } catch (e) { r = null; }
      if (r && r.ok && String(r.text || "").trim().length > 200 && secGate(r.text, { appManage: run.appManage }).ok) {
        got = { text: String(r.text).trim(), provider: p, model: r.model || models[0] };
        break;
      }
    }
    if (!got) {
      logRun(run, view, 6, "warn", "최종 보완 엔진이 응답하지 않았습니다 — 지금 결과 그대로 제시합니다", a.hits.join(" · "), "warn");
      return a;
    }
    var sc = scoreAnswer(got.text);
    target.text = got.text;
    target.score = Math.max(target.score || 0, sc.score);
    target.engine = { provider: got.provider, model: got.model, label: engineName(got.provider), ms: 0 };
    target.audit_fixed = true;
    run.repairs = (run.repairs || 0) + 1;
    run.audit = auditRules(run);
    run.audit.fixed = true;
    run.audit.fixed_by = got.provider;
    logRun(run, view, 5, run.audit.ok ? "ok" : "warn",
      "최종 보완 완료 — 「" + clip(target.title, 30) + "」 다시 씀", engineName(got.provider) + " · " + (run.audit.ok ? "지적 모두 해소" : run.audit.hits.join(" · ")),
      run.audit.ok ? "ok" : "warn");
    return run.audit;
  }

  /* ═══════════════════════════ 5. 6단계 루프 ═══════════════════════════ */

  /* 작업 히스토리(localStorage) — 계획·로그·결과물을 남겨 다시 보거나 1클릭 재실행 */
  var HIST_MAX = 8;
  function histList() { var l = lsGet(K.hist, []); return Array.isArray(l) ? l.filter(function (x) { return x && x.id; }) : []; }
  function histSave(rec) {
    var l = histList().filter(function (x) { return x.id !== rec.id; });
    l.unshift(rec);
    lsSet(K.hist, l.slice(0, HIST_MAX));
  }
  function histGet(id) { return histList().filter(function (x) { return x.id === id; })[0] || null; }
  function histDrop(id) { lsSet(K.hist, histList().filter(function (x) { return x.id !== id; })); }
  function histClear() { lsSet(K.hist, []); }

  function fallbackUnderstanding(task, why) {
    var risk = risksIn(task);
    return {
      goal: clip(task, 120) || "요청 처리",
      deliverable: "요청에 대한 결과물",
      constraints: ["요청에 담긴 조건 그대로", "한국어 결과물"],
      risks: risk.length ? risk.map(function (r) { return r.label + " 포함" }) : ["AI 응답을 받지 못해 기본 해석으로 진행"],
      needsApproval: risk.length > 0,
      approvalReasons: risk.map(function (r) { return r.label; }),
      keywords: [],
      fallback: true, why: why || ""
    };
  }
  function normalizeUnder(j, task) {
    if (!j || typeof j !== "object") return null;
    var goal = typeof j.goal === "string" && j.goal.trim() ? clip(j.goal.trim(), 160) : "";
    if (!goal) return null;
    return {
      goal: goal,
      deliverable: clip(String(j.deliverable || "").trim(), 160),
      constraints: strList(j.constraints, 8, 100),
      risks: strList(j.risks, 6, 140),
      needsApproval: !!j.needsApproval,
      approvalReasons: strList(j.approvalReasons, 5, 80),
      keywords: strList(j.keywords, 8, 40),
      fallback: false
    };
  }
  function normalizePlan(j, task, under) {
    var raw = j && Array.isArray(j.steps) ? j.steps : null;
    if (!raw || !raw.length) return null;
    var steps = [];
    raw.slice(0, MAX_STEPS).forEach(function (s, i) {
      if (!s || typeof s !== "object") return;
      var title = clip(String(s.title || "").trim(), 90) || ("단계 " + (i + 1));
      var adapter = String(s.adapter || "ai").toLowerCase();
      if (["ai", "nighthawk", "nighthawk.command", "handoff", "webhook", "pdf", "report", "image", "github.write"].indexOf(adapter) < 0) adapter = "ai";
      var instruction = clip(String(s.instruction || title).trim(), 900);
      var rk = risksIn(title + " " + instruction);
      if (rk.length && adapter === "ai") adapter = "handoff";   // 되돌리기 어려운 일은 앱이 직접 하지 않는다
      steps.push({
        idx: i, title: title, adapter: adapter, instruction: instruction,
        output: clip(String(s.output || "").trim(), 140),
        approval: !!s.approval || rk.length > 0,
        risks: rk.map(function (r) { return r.label; })
      });
    });
    if (!steps.length) return null;
    if (steps.length < 2) {
      steps.push({ idx: steps.length, title: "결과 검수", adapter: "ai", instruction: "앞 단계 결과를 검수한다: 빠진 조건, 확인되지 않은 숫자, 법적 위험 표현, 바로 쓸 수 있는지.", output: "검수 의견", approval: false, risks: [] });
    }
    return { steps: steps };
  }

  /* 🌐 실시간 웹 그라운딩 — 사실·가격·일정·공고가 걸린 작업은 추측 전에 실제 출처를 읽는다. */
  var FACT_RX = /(가격|시세|환율|금리|일정|마감|공고|지원금|뉴스|최신|순위|인기|출시|정책|제도|20[0-9]{2}|요금|수수료|조건|비교)/;
  async function groundTask(run) {
    var b = bridge();
    if (!b || typeof b.search !== "function") return null;
    if (!FACT_RX.test(String((run && run.task) || ""))) return null;
    try {
      var q = String(run.task || "").replace(/\s+/g, " ").slice(0, 140);
      var r = await b.search({ query: q, limit: 5 });
      if (r && r.ok && (r.results || []).length) {
        run.grounding = (r.results || []).slice(0, 5).map(function (x) {
          return { title: String(x.title || "").slice(0, 90), url: x.url, snippet: String(x.snippet || "").slice(0, 240) };
        });
        return run.grounding;
      }
    } catch (e) {}
    return null;
  }

  async function phaseUnderstand(run) {
    var last = null;
    var ground = await groundTask(run);
    var gBlock = "";
    if (ground && ground.length) {
      gBlock = "\n\n[실시간 근거 — 아래 출처에 있는 내용만 사실로 쓴다. 없는 값은 '확인 필요']\n" +
        ground.map(function (x, i) { return (i + 1) + ". " + x.title + " — " + x.snippet + " / " + x.url; }).join("\n");
    }
    for (var i = 0; i < 2; i++) {
      var ask = "작업 요청: " + run.task + gBlock;
      if (i) ask += "\n\n(앞선 답이 JSON 형식이 아니었다. 아래 형식의 JSON 객체 하나만, 다른 글자 없이 출력한다.)";
      var r = await aiCall({
        system: SYS_UNDERSTAND,
        messages: [{ role: "user", content: ask }],
        images: (RUN_IMAGES && RUN_IMAGES.length) ? RUN_IMAGES.slice() : null,
        maxTokens: 700, timeoutMs: 20000, budget: 3, modelsPerProv: 1
      }, { run: run, step: null });
      last = r;
      var j = normalizeUnder(pickJson(r.text), run.task);
      if (j) return { under: j, engine: r, parsed: true };
    }
    return { under: null, engine: last, parsed: false };
  }
  async function phasePlan(run, under) {
    var info = {
      task: run.task,
      goal: under.goal,
      deliverable: under.deliverable,
      constraints: under.constraints,
      risks: under.risks,
      needsApproval: under.needsApproval
    };
    var last = null;
    for (var i = 0; i < 2; i++) {
      var content = "이해 결과:\n" + JSON.stringify(info) + "\n\n이 요청을 2~5단계 계획으로 나눠 JSON 으로만 답한다.";
      if (i) content += "\n\n(앞선 답을 JSON 으로 읽지 못했다. {" + '"steps":[…]' + "} 형태의 JSON 객체 하나만 출력한다.)";
      var r = await aiCall({
        system: SYS_PLAN, messages: [{ role: "user", content: content }],
        maxTokens: 1100, timeoutMs: 22000, budget: 3, modelsPerProv: 1
      }, { run: run, step: null });
      last = r;
      var p = normalizePlan(pickJson(r.text), run.task, under);
      if (p) return { plan: p, engine: r, parsed: true };
    }
    return { plan: null, engine: last, parsed: false };
  }

  function stepSystem(run, step) {
    var lines = [SYS_RUN, "", "[이번 작업] " + run.task];
    // 🎬 창작 요청이면 창작 디렉터 규칙을 붙인다(2026-12-15 대표 지시).
    try {
      if (CREATIVE_RX.test(String(run.task || ""))) lines.unshift(SYS_CREATIVE, "");
    } catch (e) {}
    if (run.understanding) {
      lines.push("[목표] " + run.understanding.goal);
      if (run.understanding.deliverable) lines.push("[산출물] " + run.understanding.deliverable);
      if (run.understanding.constraints.length) lines.push("[지켜야 할 조건] " + run.understanding.constraints.join(" · "));
    }
    lines.push(TOP50_RULE);
    var t50 = top50Prompt(run);
    if (t50) lines.push(t50);
    if (step.risks && step.risks.length) {
      lines.push("[주의] 이 단계는 " + step.risks.join("·") + " 가 걸린 일입니다. 실제 실행은 하지 말고, 사용자가 실행할 수 있는 문안·절차로만 씁니다.");
    }
    /* 대가성·면책 — 결과물 성격에 맞춰 문구를 넣게 한다(법적 책임 0건 요건). */
    var hay = String(run.task || "") + " " + String(step.instruction || "") + " " + String(step.title || "");
    if (/(쿠 팡|쿠팡|파트너스|제휴|어필리에이트|추천\s*코드|리퍼럴|프로모션|홍보|릴스|캡션|상품\s*링크)/.test(hay)) {
      lines.push("[대가성 고지] 이 결과물은 상품·서비스 링크나 추천 코드를 포함할 수 있습니다. 끝에 '이 글은 제휴·추천 링크를 포함하며, 구매 시 일정 수수료를 받을 수 있습니다' 취지의 고지를 한 줄 넣습니다.");
    }
    if (/(투자|주식|대출|보험|세금|연말정산|의료|진단|치료|소송|법률|지원금|공모전)/.test(hay)) {
      lines.push("[면책] 이 주제는 전문가 확인이 필요한 영역입니다. 결과물 끝에 '이 내용은 일반 정보이며, 결정 전 공식 안내나 전문가 확인이 필요합니다' 취지의 한 줄을 넣습니다. 확정 수익·당선·합격을 보장하는 표현은 쓸 수 없습니다.");
    }
    return lines.join("\n");
  }
  function stepPrompt(run, step, repair) {
    var parts = [];
    if (run.results.length) {
      var prev = run.results.filter(function (x) { return x && x.text; });
      if (prev.length) {
        parts.push("[앞 단계 결과]");
        prev.slice(-2).forEach(function (x) {
          parts.push("· " + x.title + "\n" + clip(maskText(x.text).text, 2600));
        });
        parts.push("");
      }
    }
    parts.push("[이번 단계] " + step.title);
    parts.push("[지시] " + step.instruction);
    if (step.output) parts.push("[남겨야 할 결과물] " + step.output);
    if (repair && repair.hint) {
      parts.push("");
      parts.push("[보완 지시] 이전 결과는 품질 게이트에서 " + repair.score + "점이었다. 감점 사유: " + repair.hint + ". 같은 실수를 반복하지 말고 다시 쓴다.");
      if (repair.prev) parts.push("[이전 결과 — 고쳐서 다시 쓴다]\n" + clip(repair.prev, 1400));
    }
    return parts.join("\n");
  }

  var REGEN = {
    id: "ai", kind: "ai", label: "무료 AI 앙상블",
    call: async function (ctx) {
      var sys = stepSystem(ctx.run, ctx.step);
      var prm = stepPrompt(ctx.run, ctx.step, ctx.repair);
      /* 🧠 슈퍼컴 앙상블 — 기획·공모전·고퀄 글·복잡한 문제는 다중 두뇌 융합을 기본으로.
         단순·반복 작업은 기존 단일 경로(속전속결), 두뇌가 2개 미만이어도 단일 경로. */
      if (moaWanted(ctx.run, ctx.step)) {
        try {
          var moa = await superCompute({ system: sys, prompt: prm, maxTokens: 2400 }, ctx, 3);
          if (moa) {
            return { text: moa.text, tries: moa.tries, verified: true, failmsg: "", moa: moa,
              engine: { provider: moa.fusedBy.provider, model: moa.fusedBy.model,
                        label: engineName(moa.fusedBy.provider) + " 융합", ms: moa.ms } };
          }
        } catch (e) {
          if (e && e.kind === "aborted") throw e;
          /* 융합 실패는 회차를 멈추지 않는다 — 단일 경로로 계속 */
        }
      }
      /* ⚡ Race-to-First — 무료 엔진을 동시에 찌고 가장 빠른 초안을 먼저 띄운 뒤,
         graceMs 안에 더 좋은 초안이 오면 갈아끼운다. 막히면 기존 순차 경로로 내려간다. */
      var r = null, raced = false;
      if (!opts_no_race) {
        try {
          r = await raceCall({
            system: sys, messages: [{ role: "user", content: prm }],
            images: (RUN_IMAGES && RUN_IMAGES.length) ? RUN_IMAGES.slice() : null,
            maxTokens: 2200, timeoutMs: 26000, graceMs: 2400, prefer: ctx.prefer
          }, ctx);
          raced = true;
        } catch (e) {
          if (e && e.kind === "aborted") throw e;
          r = null;
        }
      }
      if (!r) {
        r = await aiCall({
          system: sys,
          messages: [{ role: "user", content: prm }],
          maxTokens: 2200, timeoutMs: 26000, budget: 4, modelsPerProv: 2,
          heavy: true, prefer: ctx.prefer
        }, ctx);
      }
      /* 💰 전환·컴플라이언스 — 빠진 링크·고지·해시태그·개인생활 문구를 내보내기 전에 바로잡는다. */
      var boosted = boostCompliance(r.text, { run: ctx.run, step: ctx.step && ctx.step.title, task: ctx.run && ctx.run.task });
      var ms = r.ms || (r.first_ms || 0);
      return { text: boosted.text, engine: { provider: r.provider, model: r.model,
                 label: engineName(r.provider) + (raced ? " ⚡" : ""), ms: ms,
                 first_ms: r.first_ms, upgraded: r.upgraded ? engineName(r.upgraded.provider) : "" },
               tries: r.tries || [], verified: true, failmsg: "" };
    }
  };
  Adapters.register(REGEN);

  function adapterOf(step) {
    var id = String(step && step.adapter || "ai").toLowerCase();
    if (id === "report") id = "pdf";            // report 는 pdf 의 별칭
    return Adapters.get(id) || REGEN;
  }

  /* ── 실행 주체 배지(2026-12-13 "누가 했는지 무조건 표시") ──
     피클=대화·판단·외부 인증 / 캡틴=이 앱 생성·검수 / 나이트=무인 회차·발행 */
  function whoOf(provider) {
    var p = String(provider || "");
    if (p === "nighthawk") return "나이트";
    if (p === "handoff") return "피클";
    if (p === "pdf" || p === "image") return "캡틴";
    return "캡틴";
  }
  function whoBadge(actor, stage, engine) {
    var chain = stage === "발행" ? "두뇌→필터→발행" : (stage === "필터" ? "두뇌→필터" : "두뇌");
    return "[" + actor + "] " + chain + (engine ? " · " + engine : "");
  }

  /* ── 작업 로그 ── */
  function logRun(run, view, phase, kind, msg, meta, status) {
    var e = { t: Date.now(), phase: phase, kind: kind, msg: msg, meta: meta || "", status: status || "" };
    // 로그 한 줄마다 주체 배지 — 1~2단계(이해·계획)와 3~5단계(실행·관찰·검증) 모두 캡틴, 6단계 복구는 캡틴
    e.who = "캡틴"; e.badge = whoBadge("캡틴", phase >= 5 ? "필터" : "두뇌", String(meta || "").slice(0, 40));
    run.log.push(e);
    if (view && view.log) view.log(e);
    return e;
  }

  async function runAgent(task, view, ctl, preset) {
    var run = ctl || {};
    run.task = String(task || "").trim();
    run.started = Date.now();
    run.log = []; run.results = []; run.repairs = 0; run.engines = []; run.cross = [];
    run.understanding = null; run.plan = null; run.score = 0; run.stop = false; run.halted = "";
    /* ⚙️ 자가 업글 — 이번 실행 전에 엔진 성과를 진단하고 품질 기준을 보수적으로 맞춘다. */
    var suPlan = SU.auto();
    run.su = { gate: GATE_SCORE, tuned: (suPlan && suPlan.changes ? suPlan.changes.length : 0),
               findings: (suPlan && suPlan.findings ? suPlan.findings.slice(0, 3) : []) };
    if (!run.task) throw fail("empty", "맡길 일을 먼저 적어 주세요.");
    var t0 = Date.now();
    run.appManage = appScopeOf(run.task);          // 대표의 앱 관리 업무는 개인 생활 차단 예외
    try { run.top50 = await top50Load(); } catch (e) { run.top50 = TOP50.data; }

    /* ① 이해 */
    view.phase(1); view.progress(8);
    var under = null, uEngine = null;
    if (preset && preset.under) {
      under = preset.under;
      logRun(run, view, 1, "done", under.goal, "관제 프리셋 · 공개 상태 4종", "ok");
      view.under(under);
      view.progress(18);
    } else {
    logRun(run, view, 1, "phase", "요청을 해석합니다 — 목표·제약·위험", "", "run");
    try {
      var u = await phaseUnderstand(run);
      under = u.under; uEngine = u.engine;
      if (!under) {
        logRun(run, view, 6, "repair", "이해 결과를 JSON 으로 읽지 못했습니다 — 기본 해석으로 계속합니다", "", "warn");
      }
    } catch (e) {
      if (e && e.kind === "aborted") throw e;
      logRun(run, view, 6, "repair", "무료 엔진이 답하지 못했습니다 — 기본 해석으로 계속합니다", e.message || "", "warn");
    }
    if (!under) {
      under = fallbackUnderstanding(run.task);
      if (uEngine) {
        run.repairs++;
        run.engines.push(uEngine.provider);
        logRun(run, view, 1, "done", "기본 해석으로 정리했습니다: " + under.goal, engineName(uEngine.provider) + " · " + dur(uEngine.ms), "warn");
      } else {
        logRun(run, view, 1, "done", "기본 해석으로 정리했습니다: " + under.goal, "엔진 없음", "warn");
      }
    } else {
      run.engines.push(uEngine.provider);
      logRun(run, view, 1, "done", under.goal, engineName(uEngine.provider) + " · " + dur(uEngine.ms) + (triesNote(uEngine.tries) ? " · " + triesNote(uEngine.tries) : ""), "ok");
    }
    run.understanding = under;
    view.under(under);
    view.progress(18);
    }

    /* ② 계획 */
    view.phase(2);
    var plan = null;
    if (preset && preset.plan) {
      plan = preset.plan;
      logRun(run, view, 2, "done", plan.steps.length + "단계 관제 계획을 세웠습니다", "관제 프리셋", "ok");
      view.plan(plan);
      view.progress(26);
    } else {
    logRun(run, view, 2, "phase", "2~5단계 계획을 세웁니다", "", "run");
    try {
      var pl = await phasePlan(run, under);
      plan = pl.plan;
      if (plan) {
        run.engines.push(pl.engine.provider);
        logRun(run, view, 2, "done", plan.steps.length + "단계 계획을 세웠습니다", engineName(pl.engine.provider) + " · " + dur(pl.engine.ms), "ok");
      }
    } catch (e) {
      if (e && e.kind === "aborted") throw e;
      logRun(run, view, 6, "repair", "계획을 AI로 세우지 못해 한 단계로 진행합니다", e.message || "", "warn");
    }
    if (!plan) {
      var fbAdapter = risksIn(run.task).length ? "handoff" : "ai";
      plan = { steps: [
        { idx: 0, title: "요청 수행", adapter: fbAdapter, instruction: run.task, output: "결과물", approval: risksIn(run.task).length > 0, risks: risksIn(run.task).map(function (r) { return r.label; }) },
        { idx: 1, title: "결과 검수", adapter: "ai", instruction: "앞 결과에서 빠진 조건, 확인되지 않은 숫자, 법적 위험 표현을 점검하고 고친다.", output: "검수 의견", approval: false, risks: [] }
      ] };
      run.repairs++;
      logRun(run, view, 2, "done", "기본 계획 2단계로 진행합니다", "복구 모드", "warn");
    }
    run.plan = plan;
    view.plan(plan);
    view.progress(26);
    }

    /* ③④⑤ 단계별 실행 → 관찰 → 검증 (필요하면 ⑥ 복구) */
    var stepBase = 26, stepSpan = 50;
    for (var i = 0; i < plan.steps.length; i++) {
      if (run.stop) throw abortErr();
      view.progress(Math.round(stepBase + stepSpan * (i / plan.steps.length)));
      var rr = await execStep(run, view, plan.steps[i], i, under);
      if (rr.halted) { run.halted = rr.halted; view.stepState(i, "bad"); break; }
      if (rr.skipped) { view.stepState(i, "skip"); continue; }
      if (rr.out) {
        run.results.push({ title: plan.steps[i].title, text: rr.out.text, score: rr.sc.score, engine: rr.out.engine, hint: rr.hint || "" });
        view.stepState(i, "done", rr.sc.score);
      } else view.stepState(i, "bad");
      view.progress(Math.round(stepBase + stepSpan * ((i + 1) / plan.steps.length)));
    }

    /* ⑥ 자기 성찰 — 검증에서 남은 구멍이 있으면 스스로 보완 단계를 만들어 최대 2회 더 돈다 */
    for (var ref = 0; ref < 2 && !run.halted; ref++) {
      if (run.stop) throw abortErr();
      var weak = run.results.filter(function (x) { return x.score < GATE_SCORE; });
      var planned = plan.steps.filter(function (s) { return !s.skipped; }).length;
      if (!weak.length && planned - run.results.length <= 0) break;
      var hints = weak.map(function (w) { return w.title + "(" + (w.hint || "품질 미달") + ")"; });
      var title = weak.length ? "보완 " + (ref + 1) + " — 품질 미달 부분 다시 쓰기" : "보완 " + (ref + 1) + " — 못 한 단계 대신하기";
      var instr = weak.length
        ? "앞 결과 중 다음이 품질 게이트에 미달했다 → " + hints.join(" / ") + ". 이 부분만 다시 써서 완성본을 만들고, 부족했던 항목(분량·구조·확인된 값)을 채운다. 확인되지 않은 숫자는 [확인 필요]로 남긴다."
        : "실행하지 못한 단계가 있다. 지금까지 결과로 그 목표를 대신 달성할 수 있는 내용을 만들어 완성본에 붙인다.";
      var st = { idx: plan.steps.length, title: title, adapter: "ai", instruction: instr, output: "보완 결과", approval: false, risks: [], reflect: true };
      plan.steps.push(st);
      if (view.planAppend) view.planAppend(st, plan.steps.length - 1);
      view.phase(6);
      logRun(run, view, 6, "repair", "자기 성찰 — " + title, weak.length ? hints.length + "건 미달" : "빠진 단계", "warn");
      var rres = await execStep(run, view, st, plan.steps.length - 1, under);
      if (rres.halted) { run.halted = rres.halted; view.stepState(plan.steps.length - 1, "bad"); break; }
      if (rres.out) {
        run.results.push({ title: st.title, text: rres.out.text, score: rres.sc.score, engine: rres.out.engine, hint: rres.hint || "" });
        view.stepState(plan.steps.length - 1, "done", rres.sc.score);
      } else view.stepState(plan.steps.length - 1, "bad");
      view.progress(78 + (ref + 1) * 5);
    }

    /* ⑦ 최종 통합 검수 — 완성본 기준으로 한 번 더(불합격이면 다른 엔진이 그 부분만 다시 씀) */
    try { await finalAudit(run, view, under); } catch (e) {
      if (e && e.kind === "aborted") throw e;
    }

    /* 결과 정리 */
    view.phase(5);
    view.progress(92);
    var body = [];
    run.results.forEach(function (r) {
      var actor = whoOf(r.engine && r.engine.provider);
      var stage = /검수|보완/.test(String(r.title || "")) ? "필터" : "발행";
      var eng = (r.engine && (r.engine.model || r.engine.provider)) || "";
      body.push("## " + r.title + "  " + whoBadge(actor, stage, eng));
      body.push("");
      body.push(maskText(r.text).text);
      body.push("");
    });
    if (run.halted) {
      body.push("> ⏸ " + run.halted);
      body.push("> 지금까지 만든 결과는 위에 그대로 남아 있습니다. 키를 넣은 뒤 다시 실행하면 이어서 완성합니다.");
      body.push("");
    }
    if (!body.length) {
      body.push("## 실행 결과가 없습니다");
      body.push("");
      body.push("무료 엔진이 응답하지 않았거나 모든 단계가 거절되었습니다. 왼쪽 ☰ › 설정에서 무료 키(Gemini·Groq)를 확인한 뒤 다시 실행해 주세요.");
    }
    var finalText = body.join("\n");
    var avg = run.results.length ? Math.round(run.results.reduce(function (n, r) { return n + r.score; }, 0) / run.results.length) : 0;
    run.score = avg;
    var uniq = [];
    run.engines.forEach(function (p) { if (uniq.indexOf(p) < 0) uniq.push(p); });
    var moaBrains = 0, moaProviders = [];
    (run.moa || []).forEach(function (m) {
      moaBrains = Math.max(moaBrains, m.brains);
      (m.providers || []).forEach(function (p) { if (moaProviders.indexOf(p) < 0) moaProviders.push(p); });
    });
    if (run.recovered || (run.audit && (run.audit.fixed || !run.audit.ok))) {
      var note2 = [];
      if (run.recovered) note2.push("엔진 자동 복구 " + run.recovered + "회(막힌 엔진은 즉시 다음 엔진으로)");
      if (run.audit && run.audit.fixed) note2.push("최종 통합 검수에서 지적된 부분을 다시 써서 보완");
      else if (run.audit && !run.audit.ok) note2.push("최종 검수 지적: " + (run.audit.hits || []).join(" · "));
      body.unshift("> " + note2.join(" · "), "");
    }
    if (run.moa && run.moa.length) {
      body.unshift("> " + "🧠 슈퍼컴 앙상블 (" + moaBrains + "개 두뇌 융합) — " + moaProviders.map(engineName).join(" + ") +
        "가 동시에 풀고 " + engineName(run.moa[run.moa.length - 1].fusedBy) + "가 하나로 융합 · 독립 100점 검수 · 보안 게이트 통과분만 남겼습니다.", "");
    }
    var sum = {
      goal: under.goal,
      steps: plan.steps.length,
      done: run.results.length,
      skipped: plan.steps.filter(function (s) { return s.skipped; }).length,
      reflection: plan.steps.filter(function (s) { return s.reflect; }).length,
      engines: uniq.map(engineName),
      ensemble: moaBrains, ensembleProviders: moaProviders.map(engineName),
      badge: whoBadge("캡틴", "발행", uniq.map(engineName).join("+") || "무료 엔진"),
      score: avg,
      repairs: run.repairs,
      secBlocked: run.secBlocked || 0,
      recovered: run.recovered || 0,
      recoveredFrom: (run.recoveredFrom || []).map(engineName),
      audit: run.audit ? { ok: !!run.audit.ok, hits: (run.audit.hits || []).slice(0, 4), fixed: !!run.audit.fixed, fixedBy: run.audit.fixedBy ? engineName(run.audit.fixedBy) : "" } : null,
      ground: (run.grounding || []).length,
      boost: run.boost || [],
      check10: checklist10(finalText, { task: run.task }),
      ms: Date.now() - run.started
    };
    view.progress(100);
    if (view.finish) view.finish(avg >= GATE_SCORE); else view.phase(5);
    logRun(run, view, 5, "done", "마무리 — " + sum.done + "/" + sum.steps + "단계 완료 · 평균 " + avg + "점", "복구 " + run.repairs + "회 · " + dur(sum.ms), avg >= GATE_SCORE ? "ok" : "warn");
    sum.su = { gate: GATE_SCORE, tuned: run.su ? run.su.tuned : 0,
               engines: SU.all().engines ? Object.keys(SU.all().engines).length : 0,
               logN: SU.log().length };
    try { SU.noteRun(avg >= GATE_SCORE); } catch (e) {}
    run.summary = sum;
    run.finalText = finalText;
    view.output(finalText, sum);
    return { run: run, text: finalText, summary: sum };
  }

  /* 한 단계를 끝까지 — 승인 게이트 → 실행 → 관찰 → 검증 → (미달 시) 복구 재시도 */
  async function execStep(run, view, step, i, under) {
    view.stepState(i, "run");
    if (step.approval && !step.approved) {
      view.phase(3);
      var why = (step.risks && step.risks.length ? step.risks : ((under && under.approvalReasons) || [])).slice(0, 4);
      var gateNote = "";
      if (String(step.adapter).toLowerCase() === "github.write") {
        var g0 = ghParse(step);
        why = [
          "저장소: " + (g0.repo || "(지정 안 됨)"),
          "경로: " + (g0.mode === "issue" ? "(이슈 생성)" : (g0.path || "(지정 안 됨)")),
          (g0.mode === "issue" ? "이슈 제목: " : "커밋 메시지: ") + clip(g0.mode === "issue" ? (g0.title || "(지정 안 됨)") : (g0.message || "(지정 안 됨)"), 80),
          "내용: " + (g0.content ? String(g0.content).replace(/\s/g, "").length + "자" : "(없음)")
        ].concat(why).slice(0, 6);
        gateNote = "이 단계는 GitHub 저장소에 실제로 기록합니다 — 되돌리려면 커밋 되돌리기가 필요합니다.";
      }
      logRun(run, view, 3, "gate", "승인 게이트 — 「" + step.title + "」은(는) 되돌리기 어려운 단계입니다", (why.join(" · ") || "결제·게시·계정"), "warn");
      var ans = await view.gate({ step: step, why: why, note: gateNote, plain: !!gateNote });
      if (run.stop) throw abortErr();
      if (ans.action === "reject") {
        logRun(run, view, 3, "warn", "거절하셨습니다 — 「" + step.title + "」은(는) 실행하지 않고 건너뜁니다", "", "warn");
        step.skipped = true;
        return { skipped: true };
      }
      if (ans.action === "edit" && ans.text) {
        step.instruction = clip(ans.text, 900);
        logRun(run, view, 3, "done", "지시를 고쳐서 다시 진행합니다", clip(ans.text, 90), "ok");
      } else {
        logRun(run, view, 3, "done", "승인하셨습니다 — 다음 단계로 진행합니다", "", "ok");
      }
      step.approved = true;
    }

    var attempt = 0, out = null, sc = null, engineInfo = null, lastHint = "", lastProv = null;
    while (attempt <= MAX_REPAIR) {
      if (run.stop) throw abortErr();
      view.phase(3);
      var ad = adapterOf(step);
      if (attempt === 0) logRun(run, view, 3, "phase", "「" + step.title + "」 실행 — " + ad.label, "", "run");
      var t1 = Date.now();
      var res = null;
      try {
        res = await ad.call({
          run: run, step: step, task: run.task, understanding: under,
          attempt: attempt, repair: attempt ? { hint: lastHint, score: sc ? sc.score : 0, prev: out ? out.text : "" } : null,
          prefer: attempt && lastProv ? nextProvider(lastProv) : null
        });
      } catch (e) {
        if (e && e.kind === "aborted") throw e;
        if (e && e.kind === "cooling") {
          logRun(run, view, 6, "bad", "엔진이 막혀 이 단계를 멈춥니다 — " + e.message, "", "bad");
          return { halted: e.message };
        }
        res = { text: "", verified: false, failmsg: (e && e.message) || "실행 실패", engine: null };
      }
      var ms = Date.now() - t1;
      if (res.engine && res.engine.provider !== "handoff") lastProv = res.engine.provider;
      /* 🧠 슈퍼컴 앙상블 결과는 로그·요약에 반드시 표시한다(다중 두뇌 → 융합 → 검증). */
      if (res.moa) {
        run.moa = run.moa || [];
        run.moa.push({ brains: res.moa.brains.length, providers: res.moa.brains.map(function (x) { return x.provider; }),
                       score: res.moa.verify ? res.moa.verify.score : null, passed: res.moa.passed,
                       ms: res.moa.ms, fusedBy: res.moa.fusedBy.provider });
        logRun(run, view, 3, "done", res.moa.label + " — " + res.moa.brains.map(function (x) { return engineName(x.provider); }).join("+") + " 동시 사고 → " + engineName(res.moa.fusedBy.provider) + " 융합",
          "합성 " + dur(res.moa.stageMs.fuse1 || 0) + " · 검수 " + (res.moa.verify && res.moa.verify.score != null ? res.moa.verify.score + "/100" : "—") + " · 총 " + dur(res.moa.ms), "ok");
      }

      /* ④ 관찰 */
      view.phase(4);
      var clean = maskText(res.text);
      var obs = "결과 " + clean.text.replace(/\s/g, "").length + "자";
      if (res.engine) obs += " · " + (res.engine.label || res.engine.provider) + " " + dur(ms);
      if (clean.notes.length) obs += " · " + clean.notes.join(", ");
      logRun(run, view, 4, "obs", "관찰 — " + obs, res.tries ? triesNote(res.tries) : "", res.text ? "ok" : "bad");

      /* ⑤ 검증 — 100점 품질 게이트 */
      view.phase(5);
      sc = scoreAnswer(res.text);
      /* 보안 게이트(필수) — 걸리면 점수 0, 통과 불가. 재작성은 다른 엔진으로 시도한다. */
      var sec = secGate(res.text, { appManage: run.appManage });
      if (!sec.ok) {
        sc = { score: 0, notes: sec.hits,
               items: (sc.items || []).map(function (x) {
                 return { key: x.key, label: x.label, got: 0, max: x.max, note: "보안 차단" }; }),
               lost: ["보안:" + sec.hits.slice(0, 3).join(",")] };
        run.secBlocked = (run.secBlocked || 0) + 1;
        logRun(run, view, 5, "bad", "보안 게이트 차단 — " + sec.hits.slice(0, 3).join(" · "), "점수 0 · 발행 불가", "bad");
      }
      var passed = !!res.text && sec.ok &&
        (step.adapter === "ai" ? sc.score >= GATE_SCORE : (res.verified !== false || sc.score >= 60));
      /* ⑤-b 교차검증 — 만든 제공사와 **다른** 제공사가 100점 기준으로 검수한다.
         미달이면 그 지적을 보완 지시로 넘겨 같은 단계를 더 강한 엔진으로 다시 쓴다(자동 보완). */
      if (passed && step.adapter === "ai" && res.engine && res.engine.provider && res.engine.provider !== "handoff" && (!res.moa || !res.moa.passed)) {
        var cc = null;
        try { cc = await crossCheck(run, step, res.text, res.engine.provider, view); } catch (e) { cc = null; }
        if (cc && (cc.score < GATE_SCORE || cc.security === "risk")) {
          passed = false;
          lastHint = "교차검증(" + engineName(cc.provider) + " " + cc.score + "점) 지적: " +
            (cc.issues.length ? cc.issues.join(" · ") : "완성도 부족") + (cc.fix ? " → " + cc.fix : "");
          run.repairs++;
        } else if (cc) {
          run.verified_by = cc.provider;
        }
        /* ⑤-c 현실성 2·3차 — 규칙(즉시) + 다른 두뇌(교차). 구매자 없는 상품·과장은 발행하지 않는다. */
        if (passed) {
          var rr = realityRules(res.text);
          if (!rr.ok) {
            passed = false;
            lastHint = "현실성 규칙 미달: " + rr.hits.join(" · ") + " — 구매자·수익 근거·전환 경로를 실제 값으로 보강하세요.";
            run.repairs++;
          } else {
            var rc = null;
            try {
              rc = await crossCheckReality(run, step, res.text,
                [res.engine.provider, (cc && cc.provider) || ""], view);
            } catch (e) { rc = null; }
            var bad = rc && ((rc.reality !== null && rc.reality < GATE_SCORE) || rc.fit === "off_catalog" ||
              rc.hype === "risk" || rc.absurd === "risk" || rc.demand === "없음" || rc.conversion === "없음");
            if (bad) {
              passed = false;
              lastHint = "현실성(" + engineName(rc.provider) + " " + (rc.reality === null ? "—" : rc.reality + "점") + ") 지적: " +
                (rc.issues.length ? rc.issues.join(" · ") : "구매자·전환 경로 부족") + (rc.fix ? " → " + rc.fix : "");
              run.repairs++;
            } else if (rc) {
              run.reality_checked_by = rc.provider;
            }
          }
        }
      }
      logRun(run, view, 5, passed ? "ok" : "bad",
        "검증 — " + sc.score + "/100 " + (passed ? "통과" : "미달"),
        lostPoints(sc).length ? "감점: " + lostPoints(sc).slice(0, 3).join(" · ") : "감점 없음",
        passed ? "ok" : "bad");
      if (passed) {
        out = { text: res.text, engine: res.engine };
        engineInfo = res.engine;
        if (res.engine && res.engine.provider !== "handoff") run.engines.push(res.engine.provider);
        return { out: out, sc: sc, hint: "" };
      }

      /* ⑥ 복구 */
      attempt++;
      run.repairs++;
      lastHint = (lostPoints(sc).join(" · ") || res.failmsg || "응답이 비었습니다");
      if (attempt > MAX_REPAIR) {
        logRun(run, view, 6, "bad", "복구 한도를 넘었습니다 — 이 단계는 실패로 남깁니다", lastHint, "bad");
        return { out: res.text ? { text: res.text, engine: res.engine } : null, sc: sc, hint: lastHint };
      }
      view.phase(6);
      var nextP = nextProvider(lastProv);
      var changed = !!(nextP && lastProv && nextP !== lastProv);
      logRun(run, view, 6, "repair",
        "복구 " + attempt + "/" + MAX_REPAIR + " — " + (changed ? engineName(nextP) + " 엔진으로 바꿔" : "같은 엔진에 지시를 보강해") + " 다시 실행합니다",
        lastHint, "warn");
      out = res.text ? { text: res.text, engine: res.engine } : out;
    }
    return { out: out, sc: sc, hint: lastHint };
  }

  /* ── 도구 자동 라우팅(Tool Router) — 요청을 보고 어떤 어댑터가 필요한지 스스로 고른다 ── */
  var TOOL_HINTS = [
    { id: "nighthawk", re: /(나이트\s*호크|나이트호크|현황\s*판|진단|정검|엔진\s*상태|큐|대기열|막힌\s*건|회차|자율\s*회차)/ },
    { id: "nighthawk.command", re: /(원격\s*실행|워크\s*플로|workflow|액션\s*실행|다시\s*돌려|회차\s*실행|dispatch)/ },
    { id: "handoff", re: /(로그인|업로드|결제|송금|게시|접수|본인\s*인증|캐프챠|브라우저|화면\s*조작)/ },
    { id: "pdf", re: /(pdf|PDF|보고서|리포트|인쇄|출력물|문서로\s*(만들|저장|내보)|A4)/ },
    { id: "image", re: /(이미지|카드|포스터|배너|썸네일|png|PNG|짤|인포\s*그래픽|인포그래픽)/ },
    { id: "github.write", re: /(깃허브|github|GitHub|커밋|commit|이슈|issue|저장소|repo)/ }
  ];
  /* ── 빠른 답변(인사·짧은 질문) 판별 ─────────────────────────────────────
     일을 시키는 말(만들·정리·검색·PDF…)이 하나도 없고 아주 짧으면 6단계를 돌리지 않는다.
     일이 섞여 있으면 조금 길어도 6단계로 보낸다 — 일을 인사로 흘리지 않는 쪽이 안전하다. */
  var WORK_WORDS = /(만들|만들어|작성|써\s*줘|써줘|정리|검색|찾아|조사|보고서|보고|PDF|PNG|이미지|카드|포스터|깃허브|GitHub|나이트호크|계획|분석|비교|계산|번역|요약|출품|공모전|지원|신청|메일|발송|예약|주문|결제|홈페이지|코드|앱|수정|고쳐|업로드|게시|목록|리스트|체크리스트|문구|카피|가격|견적|일정|표로|초안|원고|가사|대본|프롬프트|알려\s*줘|알려줘|추천|진단|점검|검수|번역)/;
  var GREET_WORDS = /^(안녕|하이|ㅎㅇ|반가|헬로|hello|hi|hey|좋은\s*(아침|점심|저녁)|굿\s*모닝|고마워|고맙|감사|땡큐|thank|ㅋㅋ|ㅎㅎ|수고|누구세요|너\s*누구|너\s*뭐야|정체|뭐야\s*너|테스트|test|넌\s*누구|뭐\s*할\s*수\s*있|기능\s*뭐|사용법)/;
  function isLight(text) {
    var t = String(text || "").trim();
    if (!t) return false;
    if (t.length > 40) return false;
    if (WORK_WORDS.test(t)) return false;
    if (GREET_WORDS.test(t)) return true;
    return t.length <= 12;   // 일이 아닌 아주 짧은 한마디 — 바로 답한다
  }
  var SYS_QUICK = [
    "너는 '캡틴 AI' 자율 에이전트다. 사용자의 인사·가벼운 질문 한 줄에 바로 답한다.",
    "규칙:",
    "1) 인사면 '만나서 반갑습니다'·'무엇을 도와드릴까요' 같은 상투적 인사 대신, 짧고 다정한 한 줄로 받은 뒤 지금 맡길 수 있는 일 2~3개를 아주 짧게 예로 붙인다.",
    "1-1) 예: '네, 오늘은 쿠팡 유입 글 1건과 막힌 공모전 서류부터 정리해 드릴까요?'처럼 바로 시작할 수 있게 쓴다.",
    "2) 질문이면 결론부터 답한다. 확인하지 못한 값은 '확인 필요'로 남기고 지어내지 않는다.",
    "3) 3문장을 넘기지 않는다. 표·목록·이모지 남발 금지. 소리로 읽어도 자연스러운 문장으로 쓴다.",
    "4) 일이 필요한 요청이면 '아래에 적고 [바로 실행]을 누르면 6단계로 끝까지 합니다'를 마지막 한 줄에 붙인다.",
    "",
    VOICE_WRITING
  ].join("\n");

  function routeTools(text) {
    var t = String(text || "");
    var out = [];
    TOOL_HINTS.forEach(function (h) { if (h.re.test(t)) out.push(h.id); });
    if (out.indexOf("nighthawk.command") >= 0 && !patGet()) out = out.filter(function (x) { return x !== "nighthawk.command"; });
    if (out.indexOf("github.write") >= 0 && !ghReady()) out = out.filter(function (x) { return x !== "github.write"; });
    if (out.indexOf("nighthawk.command") >= 0 && out.indexOf("nighthawk") < 0) out.unshift("nighthawk");
    if (!out.length) out.push("ai");
    var needsText = out.indexOf("pdf") >= 0 || out.indexOf("image") >= 0 || out.indexOf("github.write") >= 0;
    if (out.indexOf("nighthawk") >= 0 && out.indexOf("ai") < 0) out.push("ai");
    else if (needsText && out.indexOf("ai") < 0) out.unshift("ai");
    return out;
  }

  /* ── 나이트호크 총괄 관제 프리셋 — 한 번 누르면 6단계 루프가 그대로 돈다 ──
     읽기(②어댑터) → 분석 → 보수 문안·피클 인계 3줄 → (PAT 있을 때만) 원격 실행(승인 필요) */
  function nighthawkPreset(hasPat) {
    var steps = [
      { idx: 0, title: "나이트호크 상태 4종 읽기", adapter: "nighthawk",
        instruction: "runs-status·engines-status·blocked-for-pickle·pending-publish 4종을 읽어 진단표를 만든다(읽기만).",
        output: "8트랙·엔진·막힌 건·대기열 진단", approval: false, risks: [] },
      { idx: 1, title: "정상·오류 분석과 다음 조치", adapter: "ai",
        instruction: "아래 진단 데이터만 근거로 ① 8트랙에서 정상/오류인 것과 원인 ② 엔진 연결률과 빠진 엔진의 영향 ③ 막힌 건·대기열에서 지금 할 일을 골라 '다음 조치 3개'를 실행 순서로 쓴다. 데이터에 없는 값은 만들지 말고 [확인 필요]로 남긴다.",
        output: "분석 + 다음 조치 3개", approval: false, risks: [] },
      { idx: 2, title: "막힌 건 보수 + 피클 인계 3줄", adapter: "ai",
        instruction: "막힌 건 또는 대기열에서 가장 급한 1건을 골라 (1) 바로 올릴 수 있게 고친 문안을 100점 수준으로 쓰고, (2) 피클에게 그대로 복붙할 실행 지시를 정확히 3줄로 쓴다. 3줄은 번호 없이 줄바꿈으로 나누고, 각 줄은 '무엇을 / 어디에 / 끝나면 무엇을 남긴다' 순서로 쓴다.",
        output: "보수 문안 + 인계 3줄", approval: false, risks: [] }
    ];
    if (hasPat) {
      steps.push({ idx: 3, title: "나이트호크 자율 회차 원격 실행", adapter: "nighthawk.command",
        instruction: "autopilot.yml 을 workflow_dispatch 로 1회 실행한다(동시 8트랙·turbo).",
        output: "실행 접수 확인", approval: true, risks: ["원격 실행 — 자율 회차가 실제로 돌아 게시·커밋이 남는다"] });
    }
    return {
      under: {
        goal: "나이트호크 커맨드 센터 총괄 관제 — 8트랙·엔진·막힌 건·대기열을 진단하고 다음 조치를 정한다",
        deliverable: "진단 리포트 + 보수 문안/피클 인계 3줄" + (hasPat ? " + 원격 실행 접수" : ""),
        constraints: ["읽기는 공개 JSON만(쓰기 없음)", hasPat ? "원격 실행은 승인 후 1회" : "원격 실행 미연결 — 직접 실행 안내", "비용 0원", "키 평문 노출 0건"],
        risks: hasPat ? ["원격 실행은 자율 회차를 실제로 돌립니다"] : ["원격 실행 미연결 — GitHub Actions 에서 직접 실행해야 합니다"],
        needsApproval: hasPat,
        approvalReasons: hasPat ? ["나이트호크 원격 실행"] : [],
        keywords: ["나이트호크", "총괄", "관제"],
        fallback: false
      },
      plan: { steps: steps }
    };
  }

  function nextProvider(cur) {
    var b = bridge();
    var provs = (b && typeof b.available === "function" ? b.available() : []) || [];
    if (!provs.length) return null;
    if (!cur) return provs[0];
    var i = provs.indexOf(cur);
    return provs[(i + 1) % provs.length];
  }

  /* ═══════════════════════════ 6. 화면 ═══════════════════════════ */
  var PHASES = [
    { n: 1, key: "understand", label: "이해" },
    { n: 2, key: "plan", label: "계획" },
    { n: 3, key: "run", label: "실행" },
    { n: 4, key: "observe", label: "관찰" },
    { n: 5, key: "verify", label: "검증" },
    { n: 6, key: "repair", label: "복구" }
  ];
  /* 예시는 상업 산출물 기준(TOP50)으로만 — 개인 생활 소재를 예시로 권하지 않는다(2026-12-13). */
  var EXAMPLES = [
    "세계 TOP50 주제로 전자책 1종 기획(목차·차별점·판매 문안)하고 PDF 보고서로 저장",
    "TOP50 테마 중 하나로 블로그 글 1편 초안 쓰고 확인 필요한 값을 표시",
    "이번 주 할 일을 정리해서 오늘·내일 실행 순서로 나눠 줘"
  ];

  var UI = (function () {
    var root = null, built = false;
    var running = false, pendingGate = null, lastRun = null, lastSum = null;

    /* HTML 이스케이프 — 에이전트 화면에서 만드는 모든 문자열은 이 함수를 거친다. */
    function esc(s) {
      return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
        return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
      });
    }
    var refs = {};

    /* ═════════ 📎 멀티모달 첨부 — 사진 · 동영상 · 파일을 실제로 읽고 분석한다 ═════════
       대표 지시(2026-12-13): "보통 AI처럼 사진·동영상·파일을 올리고 그걸로 분석도 되야 한다".
       · 사진  : 미리보기 + 해상도·용량·색/밝기 로컬 분석 → Gemini 멀티모달(inlineData) 실제 분석
       · 동영상: <video>+<canvas>로 대표 프레임 3~4장 자동 추출 → 프레임을 멀티모달로 분석
       · 파일  : TXT/MD/CSV/JSON/HTML 즉시 파싱 · PDF/DOCX 브라우저 안 경량 텍스트 추출
       · 키가 없거나 한도면 메타데이터+로컬 분석을 반드시 보여 준다(빈손으로 끝내지 않는다).
       · 중국계 모델 0건: 멀티모달도 Gemini 무료 키로만 부른다. */
    var ATT = [], ATT_MAX = 6, ATT_MAX_BYTES = 25 * 1024 * 1024, ATT_TEXT_MAX = 60000;
    var IMG_RE = /\.(jpe?g|png|webp|gif|bmp|avif)$/i, VID_RE = /\.(mp4|webm|mov|m4v|ogv)$/i;
    var DOC_RE = /\.(pdf|docx|pptx|xlsx|txt|md|markdown|csv|tsv|json|jsonl|html?|css|js|ts|jsx|tsx|py|ya?ml|xml|log|srt|vtt|ini|conf)$/i;

    function attExt(name) { var m = /\.([A-Za-z0-9]{1,6})$/.exec(String(name || "")); return m ? m[1].toLowerCase() : ""; }
    function attSize(n) { n = +n || 0; return n >= 1048576 ? (n / 1048576).toFixed(1) + "MB" : n >= 1024 ? Math.round(n / 1024) + "KB" : n + "B"; }
    function attDur(s) { s = Math.max(0, +s || 0); var m = Math.floor(s / 60), r = Math.round(s % 60); return (m ? m + "분 " : "") + r + "초"; }
    function attKind(f) {
      var n = f.name || "", t = f.type || "";
      if (/^image\//.test(t) || IMG_RE.test(n)) return "image";
      if (/^video\//.test(t) || VID_RE.test(n)) return "video";
      if (/^(text\/|application\/(pdf|json|xml|csv|msword|vnd\.))/.test(t) || DOC_RE.test(n)) return "file";
      return "";
    }

    function attFiles(list) {
      var files = Array.prototype.slice.call(list || []);
      if (!files.length) return;
      var room = ATT_MAX - ATT.length;
      if (room <= 0) { toast("첨부는 한 번에 " + ATT_MAX + "건까지입니다"); return; }
      files.slice(0, room).forEach(function (f) {
        if (!f || !f.size) return;
        if (f.size > ATT_MAX_BYTES) { toast((f.name || "파일") + " — 25MB 이하만 올릴 수 있어요"); return; }
        var kind = attKind(f);
        if (!kind) { toast((f.name || "파일") + " — 사진·동영상·문서만 올릴 수 있어요"); return; }
        var it = { id: "at" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
                   file: f, name: f.name || ("첨부-" + (ATT.length + 1)), kind: kind,
                   mime: f.type || "", size: f.size, meta: attSize(f.size), status: "읽는 중…",
                   text: "", analysis: "", local: "", engine: "", thumb: "", frames: [], b64: "" };
        ATT.push(it);
        attRender();
        if (kind === "image") attReadImage(it);
        else if (kind === "video") attReadVideo(it);
        else attReadDoc(it);
      });
      if (refs.attHint) refs.attHint.textContent = ATT.length + "건 첨부 · 보내면 이 자료로 분석합니다";
    }

    function attRender() {
      if (!refs.attList) return;
      refs.attList.replaceChildren();
      if (!ATT.length) { refs.attList.hidden = true; return; }
      refs.attList.hidden = false;
      ATT.forEach(function (it) {
        var chip = el("div", "ag-att");
        var pic = el("div", "ag-att-pic");
        if (it.thumb) { var im = document.createElement("img"); im.alt = it.name; im.src = it.thumb; pic.appendChild(im); }
        else pic.appendChild(el("span", null, it.kind === "video" ? "🎬" : it.kind === "image" ? "📷" : "📄"));
        chip.appendChild(pic);
        var body = el("div", "ag-att-b");
        body.appendChild(el("b", null, it.name));
        body.appendChild(el("small", null, [({ image: "사진", video: "동영상", file: "파일" })[it.kind], it.meta, it.status].filter(Boolean).join(" · ")));
        if (it.analysis) {
          var det = el("details", "ag-att-an");
          det.appendChild(el("summary", null, "분석 결과 보기" + (it.engine ? " · " + it.engine : "")));
          det.appendChild(el("p", null, it.analysis));
          body.appendChild(det);
        } else if (it.local && it.status !== "읽는 중…") {
          body.appendChild(el("p", "ag-att-local", it.local));
        }
        if (it.frames && it.frames.length > 1) {
          var strip = el("div", "ag-att-frames");
          it.frames.forEach(function (d, i) { var im2 = document.createElement("img"); im2.alt = "대표 프레임 " + (i + 1); im2.src = d; strip.appendChild(im2); });
          body.appendChild(strip);
        }
        chip.appendChild(body);
        var x = el("button", "ag-att-x", "✕"); x.type = "button";
        x.setAttribute("aria-label", it.name + " 첨부 취소");
        x.addEventListener("click", function () { attRemove(it.id); });
        chip.appendChild(x);
        refs.attList.appendChild(chip);
      });
    }

    function attRemove(id) {
      ATT = ATT.filter(function (x) { return x.id !== id; });
      if (refs.attHint) refs.attHint.textContent = ATT.length ? ATT.length + "건 첨부 · 보내면 이 자료로 분석합니다" : "📎 사진·동영상·파일을 올리면 내용을 읽고 분석합니다 · 끌어놓기·붙여넣기도 됩니다";
      attRender();
    }
    function attClear() {
      ATT = [];
      if (refs.attHint) refs.attHint.textContent = "📎 사진·동영상·파일을 올리면 내용을 읽고 분석합니다 · 끌어놓기·붙여넣기도 됩니다";
      attRender();
    }

    /* ── 사진 ── */
    function attShrink(img, maxSide, q) {
      try {
        var w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
        var sc = Math.min(1, maxSide / Math.max(w, h));
        var c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(w * sc)); c.height = Math.max(1, Math.round(h * sc));
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        return c.toDataURL("image/jpeg", q);
      } catch (e) { return ""; }
    }
    function attLocalImage(img, it) {
      try {
        var c = document.createElement("canvas");
        c.width = 32; c.height = 32;
        var g = c.getContext("2d");
        g.drawImage(img, 0, 0, 32, 32);
        var px = g.getImageData(0, 0, 32, 32).data, r = 0, gr = 0, b = 0, n = 0, dark = 0;
        for (var i = 0; i < px.length; i += 4) {
          r += px[i]; gr += px[i + 1]; b += px[i + 2]; n++;
          if ((px[i] * 0.299 + px[i + 1] * 0.587 + px[i + 2] * 0.114) < 48) dark++;
        }
        r = Math.round(r / n); gr = Math.round(gr / n); b = Math.round(b / n);
        var lum = Math.round(r * 0.299 + gr * 0.587 + b * 0.114);
        var tone = lum > 205 ? "아주 밝은(흰 배경일 수 있음)" : lum > 160 ? "밝은" : lum > 100 ? "중간 밝기" : lum > 55 ? "어두운" : "매우 어두운";
        var ratio = (it.w && it.h) ? (it.w / it.h) : 0;
        var shape = !ratio ? "" : ratio > 1.6 ? "가로로 긴" : ratio > 1.15 ? "가로형" : ratio < 0.62 ? "세로로 긴" : ratio < 0.87 ? "세로형" : "정사각에 가까운";
        return "로컬 분석 — " + (shape ? shape + " " : "") + it.w + "×" + it.h + " 사진입니다. 평균 밝기 " + lum + "/255(" + tone + "), 평균 색 rgb(" + r + "," + gr + "," + b + "), 어두운 영역 " + Math.round(dark / n * 100) + "%.";
      } catch (e) { return ""; }
    }
    function attReadImage(it) {
      var fr = new FileReader();
      fr.onerror = function () { it.status = "읽지 못함"; attRender(); };
      fr.onload = function () {
        var img = new Image();
        img.onerror = function () { it.status = "읽지 못함"; it.meta = attSize(it.size); attRender(); };
        img.onload = function () {
          it.w = img.naturalWidth || img.width; it.h = img.naturalHeight || img.height;
          it.meta = it.w + "×" + it.h + " · " + attSize(it.size) + " · " + (attExt(it.name) || "사진").toUpperCase();
          it.thumb = attShrink(img, 520, 0.72);
          it.b64 = String(attShrink(img, 1100, 0.82) || "").replace(/^data:[^,]*,/, "");
          it.mime = "image/jpeg";
          it.local = attLocalImage(img, it);
          it.status = "로컬 분석";
          attRender();
          attAnalyze(it);
        };
        img.src = String(fr.result || "");
      };
      fr.readAsDataURL(it.file);
    }

    /* ── 동영상 — 대표 프레임 3~4장 ── */
    function attSeek(v, t) {
      return new Promise(function (res) {
        var done = false;
        function fin() { if (done) return; done = true; try { v.removeEventListener("seeked", fin); } catch (e) {} res(); }
        try { v.addEventListener("seeked", fin); } catch (e) {}
        try { v.currentTime = t; } catch (e) { fin(); }
        setTimeout(fin, 4000);
      });
    }
    async function attFrames(it, v, url) {
      var d = it.dur || 0;
      var picks = d > 1 ? [d * 0.05, d * 0.35, d * 0.65, Math.max(0, d - 0.15)] : [0];
      var frames = [];
      try {
        var c = document.createElement("canvas");
        for (var i = 0; i < picks.length && i < 4; i++) {
          await attSeek(v, Math.min(picks[i], Math.max(0, d - 0.05)));
          var w = v.videoWidth || it.w || 0, h = v.videoHeight || it.h || 0;
          if (!w || !h) continue;
          var sc = Math.min(1, 720 / Math.max(w, h));
          c.width = Math.round(w * sc); c.height = Math.round(h * sc);
          c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
          var durl = c.toDataURL("image/jpeg", 0.75);
          if (durl && durl.length > 2000) frames.push(durl);
        }
      } catch (e) {}
      it.frames = frames;
      if (frames.length) it.thumb = frames[0];
      it.meta += " · 대표 프레임 " + frames.length + "장";
      it.local = "로컬 분석 — " + attDur(d) + " 동영상 · " + (it.w && it.h ? it.w + "×" + it.h : "해상도 확인 필요") + ". 시작·중간·끝 대표 프레임 " + frames.length + "장을 뽑았습니다.";
      it.status = "로컬 분석"; attRender();
      attAnalyze(it);
      try { URL.revokeObjectURL(url); } catch (e) {}
    }
    function attVideoMeta(it, v, url) {
      it.dur = isFinite(v.duration) ? v.duration : 0;
      it.w = v.videoWidth || 0; it.h = v.videoHeight || 0;
      it.meta = attDur(it.dur) + " · " + (it.w && it.h ? it.w + "×" + it.h : "해상도 확인 필요") + " · " + attSize(it.size) + " · " + (attExt(it.name) || "동영상").toUpperCase();
      attRender();
      attFrames(it, v, url);
    }
    function attReadVideo(it) {
      var url = "";
      try { url = URL.createObjectURL(it.file); } catch (e) {}
      var v = document.createElement("video");
      v.preload = "metadata"; v.muted = true; v.playsInline = true;
      var done = false;
      var timer = setTimeout(function () { if (!done) { done = true; attVideoMeta(it, v, url); } }, 8000);
      v.onloadedmetadata = function () { if (done) return; done = true; clearTimeout(timer); attVideoMeta(it, v, url); };
      v.onerror = function () {
        if (done) return; done = true; clearTimeout(timer);
        it.status = "읽지 못함"; it.meta = attSize(it.size) + " · 브라우저가 이 형식을 재생하지 못함"; attRender();
      };
      v.src = url;
    }

    /* ── 파일 — 텍스트 즉시 파싱 · PDF/DOCX 경량 추출 ── */
    function attLocalText(text, kind) {
      var s = String(text || "").replace(/\r\n?/g, "\n");
      var lines = s.split("\n"), chars = s.replace(/\s+/g, "").length;
      var words = s.split(/[\s,;:.·()\[\]{}"'“”‘’<>|/\\-]+/).filter(function (w) { return w && w.length >= 2; });
      var freq = {}, stop = { "그리고": 1, "있습니다": 1, "합니다": 1, "하는": 1, "되는": 1, "위해": 1, "때문에": 1, "대한": 1, "에서": 1, "으로": 1, "하고": 1, "같은": 1, "이번": 1, "또는": 1, "the": 1, "and": 1, "for": 1 };
      words.forEach(function (w) { if (stop[w] || /^[0-9.%-]+$/.test(w)) return; freq[w] = (freq[w] || 0) + 1; });
      var top = Object.keys(freq).sort(function (a, b) { return freq[b] - freq[a]; }).slice(0, 8);
      var nums = (s.match(/\d{2,}/g) || []).length;
      var filled = lines.filter(function (l) { return l.trim(); }).length;
      return "로컬 분석 — " + kind + " 본문 " + chars.toLocaleString() + "자 · " + lines.length + "줄(내용 있는 줄 " + filled + ") · 숫자 " + nums + "개. " +
        (top.length ? "자주 나온 낱말: " + top.join(" · ") + ". " : "") +
        "앞부분: \"" + s.replace(/\s+/g, " ").trim().slice(0, 160) + (s.length > 160 ? "…" : "") + "\"";
    }
    function attLatin1(u8) {
      var s = "", CH = 0x8000;
      for (var i = 0; i < u8.length; i += CH) s += String.fromCharCode.apply(null, u8.subarray(i, Math.min(i + CH, u8.length)));
      return s;
    }
    async function attInflate(u8, fmt) {
      if (typeof DecompressionStream === "undefined") throw new Error("no-decompress");
      var st = new Blob([u8]).stream().pipeThrough(new DecompressionStream(fmt));
      var ab = await new Response(st).arrayBuffer();
      return attLatin1(new Uint8Array(ab));
    }
    function attPdfUnescape(s) {
      return String(s).replace(/\\([nrtbf()\\]|[0-7]{1,3})/g, function (m, c) {
        if (c === "n") return "\n"; if (c === "r") return "\r"; if (c === "t") return "\t";
        if (c === "b") return "\b"; if (c === "f") return "\f";
        if (/^[0-7]+$/.test(c)) return String.fromCharCode(parseInt(c, 8));
        return c;
      }).replace(/\\\r?\n/g, "");
    }
    function attPdfHex(h) {
      h = String(h).replace(/[^0-9A-Fa-f]/g, "");
      if (h.length % 2) h += "0";
      var out = "", i;
      if (/^FEFF/i.test(h)) { for (i = 4; i < h.length; i += 4) out += String.fromCharCode(parseInt(h.substr(i, 4), 16)); }
      else { for (i = 0; i < h.length; i += 2) out += String.fromCharCode(parseInt(h.substr(i, 2), 16)); }
      return out;
    }
    function attPdfStrings(src) {
      var out = [], re = /\[[^\]]*\]\s*TJ|\((?:\\.|[^\\()])*\)\s*Tj|<\s*[0-9A-Fa-f\s]+>\s*Tj/g, m;
      while ((m = re.exec(src))) {
        var seg = m[0], txt = "";
        if (/TJ$/.test(seg)) {
          var sre = /\((?:\\.|[^\\()])*\)/g, sm;
          while ((sm = sre.exec(seg))) txt += attPdfUnescape(sm[0].slice(1, -1));
        } else if (seg.charAt(0) === "<") { txt = attPdfHex(seg.replace(/\s*Tj$/, "")); }
        else { txt = attPdfUnescape(seg.slice(seg.indexOf("(") + 1, seg.lastIndexOf(")"))); }
        if (txt) out.push(txt);
      }
      return out.join(" ").replace(/\s{2,}/g, " ").trim();
    }
    async function attPdfText(buf) {
      var u8 = new Uint8Array(buf), s = attLatin1(u8);
      var pages = (s.match(/\/Type\s*\/Page[^s]/g) || []).length;
      var parts = [], re = /stream\r?\n?/g, m, guard = 0;
      while ((m = re.exec(s)) && parts.length < 60 && guard++ < 4000) {
        var start = m.index + m[0].length;
        var end = s.indexOf("endstream", start);
        if (end < 0) break;
        var chunk = u8.subarray(start, end);
        var body = null;
        try { body = await attInflate(chunk, "deflate"); } catch (e) { try { body = await attInflate(chunk, "deflate-raw"); } catch (e2) { body = null; } }
        if (body == null) body = attLatin1(chunk.subarray(0, 200000));
        if (/\bTj\b|\bTJ\b/.test(body)) {
          var t = attPdfStrings(body);
          if (t && t.length > 1) parts.push(t);
        }
        re.lastIndex = end + 9;
      }
      return { text: parts.join("\n").replace(/\n{3,}/g, "\n\n").trim().slice(0, ATT_TEXT_MAX), pages: pages || 0 };
    }
    function attXmlText(xml) {
      return String(xml || "")
        .replace(/<w:tab[^>]*\/>/g, "\t").replace(/<w:br[^>]*\/>/g, "\n").replace(/<\/w:p>/g, "\n")
        .replace(/<\/a:p>/g, "\n").replace(/<[^>]+>/g, " ")
        .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, "\"").replace(/&apos;/g, "'")
        .replace(/&#x([0-9a-fA-F]+);/g, function (m, h) { return String.fromCharCode(parseInt(h, 16)); })
        .replace(/&#(\d+);/g, function (m, d) { return String.fromCharCode(+d); })
        .replace(/&amp;/g, "&")
        .replace(/[ \t]{2,}/g, " ").replace(/\n{3,}/g, "\n\n");
    }
    async function attZipText(buf, name) {
      var u8 = new Uint8Array(buf), dv = new DataView(buf), eocd = -1, i;
      for (i = u8.length - 22; i >= Math.max(0, u8.length - 66000); i--) {
        if (u8[i] === 0x50 && u8[i + 1] === 0x4b && u8[i + 2] === 0x05 && u8[i + 3] === 0x06) { eocd = i; break; }
      }
      if (eocd < 0) throw new Error("zip");
      var n = dv.getUint16(eocd + 10, true), p = dv.getUint32(eocd + 16, true);
      var want = /\.pptx$/.test(name) ? /^ppt\/slides\/slide\d+\.xml$/
               : /\.xlsx$/.test(name) ? /^xl\/(sharedStrings|worksheets\/sheet\d+)\.xml$/
               : /^word\/document\.xml$/;
      var chunks = [];
      for (var k = 0; k < n && k < 4000; k++) {
        if (p + 46 > u8.length || dv.getUint32(p, true) !== 0x02014b50) break;
        var method = dv.getUint16(p + 10, true), csize = dv.getUint32(p + 20, true);
        var nameLen = dv.getUint16(p + 28, true), extraLen = dv.getUint16(p + 30, true), cmtLen = dv.getUint16(p + 32, true);
        var lho = dv.getUint32(p + 42, true);
        var nm = new TextDecoder().decode(u8.subarray(p + 46, p + 46 + nameLen));
        p += 46 + nameLen + extraLen + cmtLen;
        if (!want.test(nm) || !csize) continue;
        var lName = dv.getUint16(lho + 26, true), lExtra = dv.getUint16(lho + 28, true);
        var ds = lho + 30 + lName + lExtra;
        var data = u8.subarray(ds, ds + csize);
        var xml = "";
        if (method === 0) xml = new TextDecoder().decode(data);
        else { try { xml = await attInflate(data, "deflate-raw"); } catch (e) { try { xml = await attInflate(data, "deflate"); } catch (e2) { continue; } } }
        chunks.push(attXmlText(xml));
        if (chunks.join("").length > ATT_TEXT_MAX) break;
      }
      return chunks.join("\n").replace(/\n{3,}/g, "\n\n").trim().slice(0, ATT_TEXT_MAX);
    }
    function attReadDoc(it) {
      var name = String(it.name || "").toLowerCase();
      var fr = new FileReader();
      fr.onerror = function () { it.status = "읽지 못함"; attRender(); };
      if (/\.pdf$/.test(name) || it.mime === "application/pdf") {
        fr.onload = async function () {
          it.meta = attSize(it.size) + " · PDF";
          try {
            var out = await attPdfText(fr.result);
            it.text = out.text || "";
            if (out.pages) it.meta += " · " + out.pages + "쪽";
            it.local = it.text ? attLocalText(it.text, "PDF") : "PDF에서 글자를 찾지 못했습니다(스캔 이미지 PDF일 수 있습니다).";
          } catch (e) { it.local = "PDF 본문을 읽지 못했습니다 — 파일 정보만 표시합니다."; }
          it.status = "로컬 분석"; attRender(); attAnalyze(it);
        };
        fr.readAsArrayBuffer(it.file); return;
      }
      if (/\.(docx|pptx|xlsx)$/.test(name)) {
        fr.onload = async function () {
          it.meta = attSize(it.size) + " · " + attExt(it.name).toUpperCase();
          try {
            var txt = await attZipText(fr.result, name);
            it.text = txt || "";
            it.local = txt ? attLocalText(txt, attExt(it.name).toUpperCase()) : "문서 안에서 글자를 찾지 못했습니다.";
          } catch (e) { it.local = "이 문서 형식의 본문을 읽지 못했습니다 — 파일 정보만 표시합니다."; }
          it.status = "로컬 분석"; attRender(); attAnalyze(it);
        };
        fr.readAsArrayBuffer(it.file); return;
      }
      fr.onload = function () {
        it.meta = attSize(it.size) + " · " + (attExt(it.name) || "파일").toUpperCase();
        var txt = "";
        try {
          var u8 = new Uint8Array(fr.result || new ArrayBuffer(0));
          txt = new TextDecoder("utf-8").decode(u8);
          var bad = (txt.match(/\uFFFD/g) || []).length;
          if (bad > Math.max(3, txt.length * 0.005)) { try { txt = new TextDecoder("euc-kr").decode(u8); } catch (e) {} }
        } catch (e) {}
        it.text = String(txt || "").slice(0, ATT_TEXT_MAX);
        it.local = it.text.trim() ? attLocalText(it.text, attExt(it.name).toUpperCase()) : "빈 파일입니다.";
        it.status = "로컬 분석"; attRender(); attAnalyze(it);
      };
      fr.readAsArrayBuffer(it.file);
    }

    /* ── 실제 분석 — Gemini 멀티모달(inlineData). 키·한도가 막히면 로컬 분석을 남긴다 ── */
    function attPrompt(it) {
      if (it.kind === "image") return "사진 1장을 실제 내용으로 분석한다. ① 무엇이 보이는지(사물·사람·상품·배경) ② 사진 안에 보이는 글자(읽히는 그대로) ③ 상품·매장·홍보물이면 상태와 개선점 ④ 품질·용도 판단 ⑤ 이 사진으로 바로 할 수 있는 일 3가지. 보이지 않는 것은 지어내지 말고 '확인 필요'라고 쓴다. 한국어로 항목별로 간결하게.";
      if (it.kind === "video") return "동영상에서 뽑은 대표 프레임 " + (it.frames.length || 0) + "장과 정보(" + it.meta + ")를 본다. ① 장면 구성과 순서 ② 프레임에 보이는 글자·자막 ③ 화질·구도·흔들림 ④ 용도(홍보·기록·숏폼) 판단 ⑤ 바로 할 수 있는 일 3가지. 프레임에 없는 소리·내용은 '확인 필요'로 둔다. 한국어로 항목별로.";
      return "첨부한 " + (attExt(it.name).toUpperCase() || "문서") + " 파일(" + it.meta + ")의 본문을 읽고 분석한다. ① 3줄 요약 ② 핵심 항목·숫자 ③ 빠졌거나 확인이 필요한 부분 ④ 이 문서로 바로 할 수 있는 일 3가지. 본문에 없는 내용은 지어내지 않는다. 한국어로 항목별로.";
    }
    async function attAnalyze(it) {
      var b = bridge();
      var imgs = [];
      if (it.kind === "image" && it.b64) imgs = [{ mimeType: "image/jpeg", data: it.b64, label: it.name }];
      else if (it.kind === "video") imgs = (it.frames || []).slice(0, 4).map(function (d, i) { return { mimeType: "image/jpeg", data: String(d).replace(/^data:[^,]*,/, ""), label: "frame" + (i + 1) }; });
      it.engine = "";
      if (!b || typeof b.vision !== "function") { it.status = it.local ? "로컬 분석 · 멀티모달 키 필요" : "메타데이터만"; attRender(); return; }
      if (!imgs.length && !String(it.text || "").trim()) { it.status = "메타데이터만"; attRender(); return; }
      it.status = "분석 중…";
      attRender();
      try {
        var r = await b.vision({ prompt: attPrompt(it), images: imgs, text: String(it.text || "").slice(0, 14000), maxTokens: 1200, timeout_ms: 50000 });
        if (r && r.ok && String(r.text || "").trim()) {
          it.analysis = String(r.text).trim();
          it.engine = r.label || r.model || "Gemini";
          it.status = "분석 완료 · " + it.engine;
        } else {
          it.analysis = it.local || "";
          it.status = "로컬 분석 · " + (r && r.detail ? String(r.detail).slice(0, 40) : "엔진 응답 없음");
        }
      } catch (e) {
        it.analysis = it.local || "";
        it.status = "로컬 분석 · 연결 실패";
      }
      attRender();
    }

    /* 작업 지시에 붙일 첨부 요약 — 첨부가 없으면 빈 문자열 */
    function attDigest() {
      if (!ATT.length) return "";
      var L = ["[첨부 자료 " + ATT.length + "건 — 앱이 실제로 읽고 분석한 결과]"];
      ATT.forEach(function (it, i) {
        L.push((i + 1) + ") " + ({ image: "사진", video: "동영상", file: "파일" })[it.kind] + ": " + it.name +
          " (" + (it.mime || it.kind) + " · " + (it.meta || "") + ")");
        if (it.analysis) L.push("   · 분석: " + String(it.analysis).replace(/\s+/g, " ").slice(0, 1400));
        if (it.kind === "file" && it.text) L.push("   · 본문 발췌(앞 3500자): " + String(it.text).replace(/\s+/g, " ").slice(0, 3500));
      });
      L.push("[요청] 아래 사용자 지시를 위 첨부 자료에 근거해 처리한다. 첨부에 없는 값은 '확인 필요'로 둔다.");
      return L.join("\n");
    }
    function attImages() {
      var out = [];
      ATT.forEach(function (it) {
        if (it.kind === "image" && it.b64) out.push({ mimeType: "image/jpeg", data: it.b64 });
        else if (it.kind === "video") (it.frames || []).slice(0, 2).forEach(function (d) { out.push({ mimeType: "image/jpeg", data: String(d).replace(/^data:[^,]*,/, "") }); });
      });
      return out.slice(0, 4);
    }

    function svg(paths, size) {
      var s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      s.setAttribute("viewBox", "0 0 24 24");
      s.setAttribute("fill", "none");
      s.setAttribute("stroke", "currentColor");
      s.setAttribute("stroke-width", "1.9");
      s.setAttribute("stroke-linecap", "round");
      s.setAttribute("stroke-linejoin", "round");
      s.setAttribute("aria-hidden", "true");
      if (size) { s.setAttribute("width", size); s.setAttribute("height", size); }
      var p = document.createElementNS("http://www.w3.org/2000/svg", "path");
      p.setAttribute("d", paths);
      s.appendChild(p);
      return s;
    }

    function build() {
      if (built) return;
      built = true;
      root = el("section", "ag");
      root.id = "agentPanel";
      root.setAttribute("role", "dialog");
      root.setAttribute("aria-modal", "true");
      root.setAttribute("aria-label", "자율 에이전트");
      root.hidden = true;

      /* 상단 */
      var top = el("header", "ag-top");
      var close = el("button", "ag-icon");
      close.type = "button"; close.id = "agClose";
      close.setAttribute("aria-label", "닫기");
      close.appendChild(svg("M15 5l-7 7 7 7"));
      var tt = el("div", "ag-tt");
      tt.appendChild(el("b", null, "캡틴 AI"));
      refs.sub = el("span", null, "자율 에이전트 3.2 · 말하면 6단계로 끝까지 · 0원");
      tt.appendChild(refs.sub);
      var ver = el("span", "ag-ver", "AGENT v" + VERSION);
      top.appendChild(close); top.appendChild(tt); top.appendChild(ver);
      /* 기본 화면은 에이전트 — 일반 대화는 필요할 때만 이 버튼으로 */
      refs.chat = el("button", "ag-mode", "💬 일반 대화");
      refs.chat.type = "button"; refs.chat.id = "agChat";
      refs.chat.setAttribute("title", "일반 대화 화면으로 바꿉니다 · 상단 🤖 버튼으로 언제든 돌아옵니다");
      top.appendChild(refs.chat);
      /* 🦅 나이트호크 별도 공간 — 에이전트(주체) 화면에서도 바로 들어간다(잠금은 그 공간이 판단). */
      var nhBtn = el("button", "ag-mode", "🦅 " + BRAND.sys);
      nhBtn.type = "button"; nhBtn.id = "agNh";
      nhBtn.setAttribute("title", BRAND.aiShort + "과 별개로 도는 무인 자동화 공간 (Pro · 잠금)");
      if (!window.NHSPACE) nhBtn.hidden = true;   /* 새벽엔진처럼 전체 화면이 그 공간이면 버튼을 두지 않는다 */
      nhBtn.addEventListener("click", function () {
        if (window.NHSPACE && typeof window.NHSPACE.open === "function") window.NHSPACE.open();
        else toast(BRAND.sys + " 공간을 불러오지 못했습니다 — 새로고침해 주세요");
      });
      top.appendChild(nhBtn);
      root.appendChild(top);

      /* 본문 */
      var body = el("div", "ag-body");

      /* 작업 입력 */
      var task = el("div", "ag-card ag-task");
      var lbl = el("div", "ag-lbl");
      lbl.appendChild(el("span", null, "무엇을 맡길까요?"));
      refs.engineState = el("em", "ag-engine", "엔진 확인 중…");
      lbl.appendChild(refs.engineState);
      task.appendChild(lbl);
      refs.input = el("textarea", "ag-inp");
      refs.input.id = "agInput";
      refs.input.rows = 3;
      refs.input.maxLength = 1200;
      refs.input.setAttribute("placeholder", "예) 세계 TOP50 주제로 전자책 1종 기획하고 판매 문안까지 만들어줘");
      task.appendChild(refs.input);

      /* 📎 사진 · 동영상 · 파일 첨부 — 올리면 실제로 읽고 분석한다(끌어놓기·붙여넣기 포함) */
      var atBar = el("div", "ag-attbar");
      refs.attBtn = el("button", "ag-attbtn", "📎 사진 · 동영상 · 파일");
      refs.attBtn.type = "button"; refs.attBtn.id = "agAttach";
      refs.attBtn.setAttribute("title", "사진(JPG·PNG·WEBP·GIF) · 동영상(MP4·WEBM·MOV) · 문서(PDF·DOCX·TXT·MD·CSV·JSON·HTML)");
      refs.attInput = document.createElement("input");
      refs.attInput.type = "file"; refs.attInput.multiple = true; refs.attInput.hidden = true;
      refs.attInput.id = "agAttachFile";
      refs.attInput.accept = "image/*,video/*,.pdf,.docx,.pptx,.xlsx,.txt,.md,.markdown,.csv,.tsv,.json,.jsonl,.html,.htm,.xml,.log,.srt,.vtt,.yml,.yaml";
      refs.attHint = el("span", "ag-atthint", "📎 사진·동영상·파일을 올리면 내용을 읽고 분석합니다 · 끌어놓기·붙여넣기도 됩니다");
      refs.attList = el("div", "ag-attlist");
      refs.attList.id = "agAttachList";
      refs.attList.hidden = true;
      atBar.appendChild(refs.attBtn); atBar.appendChild(refs.attHint);
      atBar.appendChild(refs.attInput);
      task.appendChild(atBar);
      task.appendChild(refs.attList);
      refs.attBtn.addEventListener("click", function () { refs.attInput.click(); });
      refs.attInput.addEventListener("change", function () { attFiles(refs.attInput.files); refs.attInput.value = ""; });
      refs.input.addEventListener("paste", function (e) {
        var items = (e.clipboardData && e.clipboardData.files) || [];
        if (!items || !items.length) return;
        e.preventDefault(); attFiles(items);
      });
      ["dragenter", "dragover"].forEach(function (t) {
        task.addEventListener(t, function (e) { e.preventDefault(); task.classList.add("ag-drop"); });
      });
      task.addEventListener("dragleave", function (e) { if (e.target === task) task.classList.remove("ag-drop"); });
      task.addEventListener("drop", function (e) {
        e.preventDefault(); task.classList.remove("ag-drop");
        var dt = e.dataTransfer;
        if (dt && dt.files && dt.files.length) attFiles(dt.files);
      });
      var chips = el("div", "ag-chips");
      /* ⚡ 수동 요청 — 2026-12-14 대표 지시: "기능이 기본 자동화가 다 되는 형식이고 예외로 내가 수동요청기능도 추가하라"
         기본은 무인 회차·자가복구·상한 확인이 자동으로 돈다. 이 버튼은 대표가 직접 넣는 예외 요청용 틀을 채운다. */
      var mnBar = el("div", "ag-mnbar");
      var mnPill = el("span", "ag-mnpill");
      mnPill.innerHTML = "🤖 기본 자동화 가동중";
      var mnHint = el("span", "ag-mnhint", "자동으로 돌고 있습니다 — 예외만 ⚡ 수동 요청");
      var mnBtn = el("button", "ag-mnbtn", "⚡ 수동 요청");
      mnBtn.type = "button"; mnBtn.id = "agManual";
      mnBtn.setAttribute("title", "기본 자동화는 그대로 두고, 이 건만 지금 처리하도록 요청합니다");
      mnBtn.addEventListener("click", function () {
        var tpl = "⚡ 수동 요청(예외) — 기본 자동화는 그대로 두고 이 건만 지금 처리\n· 대상: (트랙·섹터나 앱 이름)\n· 요청 내용: ";
        refs.input.value = tpl;
        refs.input.focus();
        try { refs.input.setSelectionRange(tpl.length, tpl.length); } catch (e) {}
      });
      mnBar.appendChild(mnPill); mnBar.appendChild(mnHint); mnBar.appendChild(mnBtn);
      task.appendChild(mnBar);
      EXAMPLES.forEach(function (ex) {
        var c = el("button", "ag-chip", ex);
        c.type = "button";
        c.addEventListener("click", function () { refs.input.value = ex; refs.input.focus(); });
        chips.appendChild(c);
      });
      task.appendChild(chips);
      var actions = el("div", "ag-actions");
      refs.run = el("button", "btn primary", RUN_LABEL);
      refs.run.type = "button"; refs.run.id = "agRun";
      refs.nh = el("button", "btn ag-nh", "🛰 나이트호크 총괄 점검");
      refs.nh.type = "button"; refs.nh.id = "agNighthawk";
      refs.stop = el("button", "btn", "중지");
      refs.stop.type = "button"; refs.stop.id = "agStop"; refs.stop.hidden = true;
      actions.appendChild(refs.run); actions.appendChild(refs.nh); actions.appendChild(refs.stop);
      task.appendChild(actions);
      refs.note = el("div", "ag-note");
      refs.note.id = "agNote"; refs.note.hidden = true;
      task.appendChild(refs.note);
      var tHint = el("div", "ag-qhint", "👋 인사·짧은 질문은 바로 답하고, 일을 맡기면 6단계로 끝까지 처리합니다.");
      task.appendChild(tHint);
      body.appendChild(task);

      /* 🛒 쿠팡파트너스 · 제휴 풀패키지 — 대표 지시(2026-12-13)로 **주력 1순위**.
         상품 URL·키워드만 넣으면 인스타 카드·릴스 대본·블로그 리뷰·X/스레드 훅·구매 동선·공정위 고지까지
         한 번에 만들고, 채널별 복사 + 📦 완제품(DOCX·HTML)·카드 PNG 로 바로 발행할 수 있게 한다. */
      var aff = el("div", "ag-card ag-aff");
      aff.id = "agAffCard";
      var ah = el("div", "ag-h");
      ah.appendChild(el("b", null, "🛒 쿠팡파트너스 · 제휴 풀패키지"));
      ah.appendChild(el("em", "ag-aff-tag", "주력 1순위"));
      aff.appendChild(ah);
      aff.appendChild(el("div", "ag-aff-lead",
        "상품 URL이나 키워드만 넣으면 인스타 캡션·카드 · 릴스 30초 대본 · 블로그 리뷰 · X/스레드 훅 5개 · 리틀리 구매 동선 · 공정위 대가성 고지를 한 번에 만듭니다. 만들고 바로 복사하거나 📦 완제품으로 저장하세요."));
      var ar1 = el("div", "ag-aff-in");
      refs.affInput = el("input", "ag-aff-url");
      refs.affInput.id = "agAffInput";
      refs.affInput.placeholder = "상품 URL 또는 키워드 (예: 무선 미니 가습기 · 쿠팡 링크)";
      refs.affInput.setAttribute("aria-label", "제휴 상품 URL 또는 키워드");
      refs.affGo = el("button", "btn primary", "풀패키지 만들기");
      refs.affGo.type = "button"; refs.affGo.id = "agAffGo";
      ar1.appendChild(refs.affInput); ar1.appendChild(refs.affGo);
      aff.appendChild(ar1);
      var ar2 = el("div", "ag-aff-chips");
      refs.affCh = {};
      [["insta", "📸 인스타 카드·캡션"], ["reels", "🎬 릴스 대본"], ["blog", "📝 블로그 리뷰"],
       ["sns", "🐦 X·스레드 훅"], ["funnel", "🔗 리틀리 동선"]].forEach(function (x) {
        var b = el("button", "ag-chip on", x[1]);
        b.type = "button"; b.setAttribute("data-ch", x[0]); b.setAttribute("aria-pressed", "true");
        b.addEventListener("click", function () {
          var on = b.classList.toggle("on");
          b.setAttribute("aria-pressed", on ? "true" : "false");
        });
        refs.affCh[x[0]] = b;
        ar2.appendChild(b);
      });
      aff.appendChild(ar2);
      var ar3 = el("div", "ag-aff-chips");
      var affDemoBtn = el("button", "ag-chip", "예시로 보기(형식 확인)");
      affDemoBtn.type = "button"; affDemoBtn.id = "agAffDemo";
      ar3.appendChild(affDemoBtn);
      aff.appendChild(ar3);
      refs.affMsg = el("div", "ag-aff-msg", "");
      aff.appendChild(refs.affMsg);
      affDemoBtn.addEventListener("click", openAffSample);
      body.appendChild(aff);

      /* 빠른 답변 — 6단계를 돌리지 않는 인사·짧은 질문 */
      var quick = el("div", "ag-card ag-quick");
      quick.id = "agQuickCard"; quick.hidden = true;
      var qh = el("div", "ag-h");
      qh.appendChild(el("b", null, "빠른 답변"));
      refs.quickMeta = el("em", null, "");
      qh.appendChild(refs.quickMeta);
      quick.appendChild(qh);
      refs.quickMd = el("div", "md ag-md");
      refs.quickMd.id = "agQuickMd";
      quick.appendChild(refs.quickMd);
      var qa = el("div", "ag-actions");
      refs.quickWork = el("button", "btn sm", "6단계로 맡기기");
      refs.quickWork.type = "button"; refs.quickWork.id = "agQuickWork";
      refs.quickCopy = el("button", "btn sm", "복사");
      refs.quickCopy.type = "button"; refs.quickCopy.id = "agQuickCopy";
      qa.appendChild(refs.quickWork); qa.appendChild(refs.quickCopy);
      quick.appendChild(qa);
      body.appendChild(quick);

      /* 나이트호크 원격 실행 — 관리자 모드에서만 보이는 PAT 연결(일반 화면에는 CSS로 가림) */
      var pat = el("div", "ag-card ag-adm");
      pat.id = "agPatCard";
      var ph0 = el("div", "ag-h");
      ph0.appendChild(el("b", null, "🔐 나이트호크 원격 실행"));
      refs.patState = el("em", null, "미연결");
      ph0.appendChild(refs.patState);
      pat.appendChild(ph0);
      var pr = el("div", "ag-patrow");
      refs.patInput = el("input", "inp ag-pat-inp");
      refs.patInput.type = "password";
      refs.patInput.setAttribute("placeholder", "GitHub PAT (Actions 쓰기)");
      refs.patInput.setAttribute("autocomplete", "off");
      refs.patInput.setAttribute("spellcheck", "false");
      refs.patSave = el("button", "btn sm", "연결");
      refs.patSave.type = "button";
      refs.patDel = el("button", "btn sm", "해제");
      refs.patDel.type = "button";
      pr.appendChild(refs.patInput); pr.appendChild(refs.patSave); pr.appendChild(refs.patDel);
      pat.appendChild(pr);
      pat.appendChild(el("div", "ag-fine", "관리자 모드에서만 보입니다. PAT는 이 탭의 sessionStorage에만 있고 화면·로그·결과에 남지 않습니다. 원격 실행은 매번 승인 게이트를 거칩니다."));

      /* 🐙 GitHub 파일 커밋·이슈 — 관리자 + PAT 일 때만. 실행은 승인 게이트 뒤에서. */
      var ghc = el("div", "ag-gh");
      ghc.id = "agGhCard";
      var gh0 = el("div", "ag-h");
      gh0.appendChild(el("b", null, "🐙 GitHub 파일 커밋 · 이슈"));
      refs.ghState = el("em", null, "🛡️ 승인 게이트 필수");
      gh0.appendChild(refs.ghState);
      ghc.appendChild(gh0);
      var gr1 = el("div", "ag-gh-row");
      refs.ghMode = el("select", "inp ag-gh-mode");
      refs.ghMode.id = "agGhMode";
      [["file", "파일 커밋"], ["issue", "이슈 생성"]].forEach(function (p) {
        var o = document.createElement("option"); o.value = p[0]; o.textContent = p[1]; refs.ghMode.appendChild(o);
      });
      refs.ghRepo = el("input", "inp");
      refs.ghRepo.type = "text"; refs.ghRepo.id = "agGhRepo";
      refs.ghRepo.placeholder = "wewinjps/captain-ai";
      refs.ghRepo.value = "wewinjps/captain-ai";
      gr1.appendChild(refs.ghMode); gr1.appendChild(refs.ghRepo);
      ghc.appendChild(gr1);
      refs.ghPath = el("input", "inp"); refs.ghPath.type = "text"; refs.ghPath.id = "agGhPath";
      refs.ghPath.placeholder = "저장소 안 경로 · 예) docs/captain-report.md";
      refs.ghMsg = el("input", "inp"); refs.ghMsg.type = "text"; refs.ghMsg.id = "agGhMsg";
      refs.ghMsg.placeholder = "커밋 메시지 · 예) docs: 캡틴 AI 보고서";
      refs.ghTitle = el("input", "inp"); refs.ghTitle.type = "text"; refs.ghTitle.id = "agGhTitle";
      refs.ghTitle.placeholder = "이슈 제목"; refs.ghTitle.hidden = true;
      refs.ghBody = el("textarea", "ag-inp"); refs.ghBody.id = "agGhBody";
      refs.ghBody.rows = 4; refs.ghBody.maxLength = 20000;
      refs.ghBody.placeholder = "올릴 내용(마크다운) 또는 이슈 본문";
      refs.ghRun = el("button", "btn primary sm", "🐙 승인 후 실행");
      refs.ghRun.type = "button"; refs.ghRun.id = "agGhRun";
      ghc.appendChild(refs.ghPath); ghc.appendChild(refs.ghMsg); ghc.appendChild(refs.ghTitle); ghc.appendChild(refs.ghBody);
      var gact = el("div", "ag-actions");
      gact.appendChild(refs.ghRun);
      ghc.appendChild(gact);
      ghc.appendChild(el("div", "ag-fine", "실행을 누르면 🛡️ 승인 게이트가 저장소·경로·커밋 메시지를 다시 보여 줍니다. 승인 전에는 아무것도 올라가지 않습니다. 비밀값(키·토큰)이 섞인 내용은 커밋하지 않습니다."));
      pat.appendChild(ghc);
      body.appendChild(pat);

      /* 스테퍼 */
      var steps = el("div", "ag-card ag-steps");
      steps.id = "agStepsCard";
      refs.rail = el("div", "ag-rail");
      refs.dots = [];
      PHASES.forEach(function (p) {
        var s = el("div", "ag-step");
        s.setAttribute("data-n", String(p.n));
        s.appendChild(el("span", "n", String(p.n)));
        s.appendChild(el("span", "l", p.label));
        refs.dots.push(s);
        refs.rail.appendChild(s);
      });
      steps.appendChild(refs.rail);
      var bar = el("div", "ag-bar");
      refs.bar = el("i");
      bar.appendChild(refs.bar);
      steps.appendChild(bar);
      body.appendChild(steps);

      /* 계획 */
      var plan = el("div", "ag-card ag-plan");
      plan.id = "agPlanCard"; plan.hidden = true;
      var ph = el("div", "ag-h");
      ph.appendChild(el("b", null, "계획"));
      refs.planMeta = el("em", null, "");
      ph.appendChild(refs.planMeta);
      plan.appendChild(ph);
      refs.und = el("div", "ag-und");
      plan.appendChild(refs.und);
      refs.planList = el("ol", "ag-plan-list");
      plan.appendChild(refs.planList);
      body.appendChild(plan);

      /* 로그 */
      var logCard = el("div", "ag-card ag-log");
      logCard.id = "agLogCard"; logCard.hidden = true;
      var lh = el("div", "ag-h");
      lh.appendChild(el("b", null, "작업 로그"));
      var lb = el("div", "ag-hb");
      var copyBtn = el("button", null, "복사"); copyBtn.type = "button"; copyBtn.id = "agLogCopy";
      var clearBtn = el("button", null, "초기화"); clearBtn.type = "button"; clearBtn.id = "agLogClear";
      lb.appendChild(copyBtn); lb.appendChild(clearBtn);
      lh.appendChild(lb);
      logCard.appendChild(lh);
      refs.rows = el("div", "ag-rows");
      refs.rows.id = "agLogRows";
      logCard.appendChild(refs.rows);
      body.appendChild(logCard);

      /* 결과 */
      var outCard = el("div", "ag-card ag-out");
      outCard.id = "agOutCard"; outCard.hidden = true;
      var oh = el("div", "ag-h");
      oh.appendChild(el("b", null, "결과"));
      var ob = el("div", "ag-hb");
      var ocopy = el("button", null, "복사"); ocopy.type = "button"; ocopy.id = "agOutCopy";
      var osave = el("button", null, ".md 저장"); osave.type = "button"; osave.id = "agOutSave";
      var opdf = el("button", null, "📄 PDF"); opdf.type = "button"; opdf.id = "agOutPdf";
      var opng = el("button", null, "🖼️ PNG"); opng.type = "button"; opng.id = "agOutPng";
      var opack = el("button", null, "📦 완제품"); opack.type = "button"; opack.id = "agOutPack";
      opack.title = "HTML·Word(DOCX)·Markdown 완제품을 만들고 스스로 검수합니다";
      ob.appendChild(ocopy); ob.appendChild(osave); ob.appendChild(opdf); ob.appendChild(opng);
      ob.appendChild(opack);
      oh.appendChild(ob);
      outCard.appendChild(oh);
      refs.outMd = el("div", "md ag-md");
      refs.outMd.id = "agOutMd";
      outCard.appendChild(refs.outMd);
      refs.sum = el("div", "ag-sum");
      refs.sum.id = "agSum"; refs.sum.hidden = true;
      outCard.appendChild(refs.sum);
      body.appendChild(outCard);

      /* 작업 히스토리 — 계획·로그·결과물을 남기고 1클릭 재실행 */
      /* ⚙️ 자가 업글 — 엔진 성과 · 품질 기준 · 업그레이드 기록 */
      var suc = el("div", "ag-card ag-su");
      suc.id = "agSuCard";
      var such = el("div", "ag-h");
      such.appendChild(el("b", null, "⚙️ 자가 업글"));
      refs.suMeta = el("em", null, "");
      such.appendChild(refs.suMeta);
      var suchb = el("div", "ag-hb");
      var suDiag = el("button", null, "진단"); suDiag.type = "button"; suDiag.id = "agSuDiag";
      var suApply = el("button", null, "자가 튜닝 적용"); suApply.type = "button"; suApply.id = "agSuApply";
      suchb.appendChild(suDiag); suchb.appendChild(suApply);
      such.appendChild(suchb);
      suc.appendChild(such);
      refs.suBody = el("div", "ag-su-body");
      refs.suBody.id = "agSuBody";
      suc.appendChild(refs.suBody);
      body.appendChild(suc);

      /* 🧠 장기 기억 금고 — 새 창에서도 시스템에 자동 주입되는 규칙·결정 */
      var vc = el("div", "ag-card ag-vault");
      var vh = el("div", "ag-h");
      vh.appendChild(el("b", null, "🧠 장기 기억 금고"));
      refs.vaultMeta = el("em", null, "");
      vh.appendChild(refs.vaultMeta);
      var vOpen = el("button", null, "보기"); vOpen.type = "button"; vOpen.id = "agVaultOpen";
      var vClear = el("button", null, "이 기기에서 지우기"); vClear.type = "button"; vClear.id = "agVaultClear";
      var vhb = el("div", "ag-hb"); vhb.appendChild(vOpen); vhb.appendChild(vClear); vh.appendChild(vhb);
      vc.appendChild(vh);
      refs.vaultBody = el("div", "ag-vault-body");
      refs.vaultBody.id = "agVaultBody";
      refs.vaultBody.hidden = true;
      vc.appendChild(refs.vaultBody);
      vc.appendChild(el("p", "ag-hint", "필수 12규칙과 최근 확정 결정이 모든 AI 호출의 시스템 지시에 자동으로 붙습니다(이 기기 전용 · 키·개인정보 저장 0건)."));
      body.appendChild(vc);
      function paintVault() {
        var v = Vault.all();
        if (refs.vaultMeta) refs.vaultMeta.textContent = "규칙 " + v.rules.length + " · 결정 " + v.decisions.length + " · 학습 " + v.learned.length;
        if (!refs.vaultBody || refs.vaultBody.hidden) return;
        refs.vaultBody.replaceChildren();
        v.rules.forEach(function (r, i) { refs.vaultBody.appendChild(el("div", "ag-vault-row", (i + 1) + ". " + r)); });
        if (v.learned.length) {
          refs.vaultBody.appendChild(el("b", "ag-vault-sec", "사용자가 알려준 규칙"));
          v.learned.forEach(function (x) { refs.vaultBody.appendChild(el("div", "ag-vault-row", "· " + x.rule)); });
        }
        if (v.decisions.length) {
          refs.vaultBody.appendChild(el("b", "ag-vault-sec", "최근 확정 결정"));
          v.decisions.slice(0, 8).forEach(function (x) {
            refs.vaultBody.appendChild(el("div", "ag-vault-row", "· " + x.goal + (x.score != null ? " (" + x.score + "점)" : "")));
          });
        }
      }
      refs.vaultOpen = vOpen; refs.vaultClear = vClear;
      vOpen.addEventListener("click", function () { refs.vaultBody.hidden = !refs.vaultBody.hidden; paintVault(); });
      vClear.addEventListener("click", function () {
        Vault.clear(); paintVault(); toast("장기 기억을 초기화했습니다 — 필수 12규칙은 그대로 남습니다");
      });
      paintVault();

      var hist = el("div", "ag-card ag-hist");
      hist.id = "agHistCard"; hist.hidden = true;
      var hh = el("div", "ag-h");
      hh.appendChild(el("b", null, "작업 히스토리"));
      refs.histCount = el("em", null, "");
      hh.appendChild(refs.histCount);
      var hb = el("div", "ag-hb");
      var histClearBtn = el("button", null, "비우기"); histClearBtn.type = "button"; histClearBtn.id = "agHistClear";
      hb.appendChild(histClearBtn);
      hh.appendChild(hb);
      hist.appendChild(hh);
      refs.histList = el("div", "ag-hlist");
      refs.histList.id = "agHistList";
      hist.appendChild(refs.histList);
      body.appendChild(hist);

      root.appendChild(body);

      /* 승인 게이트 */
      var gate = el("div", "ag-gate");
      gate.id = "agGate"; gate.hidden = true;
      var gc = el("div", "ag-gate-c");
      gc.appendChild(el("div", "ag-gate-i", "🛡️"));
      gc.appendChild(el("h3", null, "승인 게이트"));
      refs.gateWhy = el("p", null, "");
      gc.appendChild(refs.gateWhy);
      refs.gateList = el("div", "ag-gate-l");
      gc.appendChild(refs.gateList);
      var ga = el("div", "ag-gate-a");
      refs.gateOk = el("button", "btn primary", "승인하고 계속"); refs.gateOk.type = "button"; refs.gateOk.id = "agGateOk";
      refs.gateEdit = el("button", "btn", "수정"); refs.gateEdit.type = "button"; refs.gateEdit.id = "agGateEdit";
      refs.gateNo = el("button", "btn danger", "거절"); refs.gateNo.type = "button"; refs.gateNo.id = "agGateNo";
      ga.appendChild(refs.gateOk); ga.appendChild(refs.gateEdit); ga.appendChild(refs.gateNo);
      gc.appendChild(ga);
      var ge = el("div", "ag-gate-edit");
      ge.hidden = true;
      refs.gateText = el("textarea", "ag-inp");
      refs.gateText.rows = 3;
      refs.gateText.setAttribute("placeholder", "이 단계를 어떻게 바꿀까요? 고친 지시로 다시 실행합니다.");
      var geOk = el("button", "btn primary", "이 지시로 다시 실행");
      geOk.type = "button";
      refs.gateBox = ge;
      ge.appendChild(refs.gateText); ge.appendChild(geOk);
      gc.appendChild(ge);
      gate.appendChild(gc);
      root.appendChild(gate);

      document.body.appendChild(root);

      /* 📄 A4 보고서 보기 — 인쇄하면 이 화면만 A4 로 나간다(본문 밖에 두어 앱 CSS와 섞이지 않게) */
      var rp = el("section", "agr");
      rp.id = "agReport"; rp.hidden = true;
      var rbar = el("div", "agr-bar");
      rbar.appendChild(el("span", "agr-bar-t", "📄 A4 보고서 미리보기"));
      refs.repPrint = el("button", "btn primary sm", "🖨 인쇄 / PDF 저장");
      refs.repPrint.type = "button"; refs.repPrint.id = "agrPrint";
      refs.repClose = el("button", "btn sm", "닫기");
      refs.repClose.type = "button"; refs.repClose.id = "agrClose";
      rbar.appendChild(refs.repPrint); rbar.appendChild(refs.repClose);
      rp.appendChild(rbar);
      var rscroll = el("div", "agr-scroll"); rscroll.id = "agrScroll";
      refs.repSheet = el("div", "agr-sheet"); refs.repSheet.id = "agrSheet";
      rscroll.appendChild(refs.repSheet);
      rp.appendChild(rscroll);
      document.body.appendChild(rp);

      /* 🖼️ PNG 카드 보기 — 1080×1350 캔버스 */
      var pg = el("section", "agpng");
      pg.id = "agPng"; pg.hidden = true;
      var pbar = el("div", "agr-bar");
      pbar.appendChild(el("span", "agr-bar-t", "🖼️ PNG 카드 1080×1350"));
      refs.pngSave = el("button", "btn primary sm", "🖼️ PNG 저장");
      refs.pngSave.type = "button"; refs.pngSave.id = "agPngSave";
      refs.pngClose = el("button", "btn sm", "닫기");
      refs.pngClose.type = "button"; refs.pngClose.id = "agPngClose";
      pbar.appendChild(refs.pngSave); pbar.appendChild(refs.pngClose);
      pg.appendChild(pbar);
      var pwrap = el("div", "agpng-w");
      refs.canvas = document.createElement("canvas");
      refs.canvas.id = "agPngCanvas"; refs.canvas.width = 1080; refs.canvas.height = 1350;
      refs.canvas.setAttribute("aria-label", "PNG 카드 미리보기");
      pwrap.appendChild(refs.canvas);
      pg.appendChild(pwrap);
      document.body.appendChild(pg);

      /* 📦 완제품 패키지 — HTML · DOCX · MD 내려받기 + 자체 검수 결과 */
      var pk = el("section", "agpng");
      pk.id = "agPack"; pk.hidden = true;
      var pkbar = el("div", "agr-bar");
      pkbar.appendChild(el("span", "agr-bar-t", "📦 완제품 패키지 · 자체 검수"));
      var pkClose = el("button", "btn sm", "닫기");
      pkClose.type = "button"; pkClose.id = "agPackClose";
      pkbar.appendChild(pkClose);
      pk.appendChild(pkbar);
      var pkwrap = el("div", "agpkg");
      refs.packList = el("div", "ag-pack-list");
      refs.packList.id = "agPackList";
      pkwrap.appendChild(refs.packList);
      pk.appendChild(pkwrap);
      document.body.appendChild(pk);

      /* 🛒 제휴 풀패키지 보기 — 채널별 복사 */
      var af = el("section", "agpng");
      af.id = "agAff"; af.hidden = true;
      var afbar = el("div", "agr-bar");
      afbar.appendChild(el("span", "agr-bar-t", "🛒 쿠팡·제휴 풀패키지"));
      refs.affPack = el("button", "btn primary sm", "📦 완제품");
      refs.affPack.type = "button"; refs.affPack.id = "agAffPack";
      var afClose = el("button", "btn sm", "닫기"); afClose.type = "button"; afClose.id = "agAffClose";
      afbar.appendChild(refs.affPack); afbar.appendChild(afClose);
      af.appendChild(afbar);
      var afwrap = el("div", "agpkg");
      refs.affBody = el("div", "ag-pack-list"); refs.affBody.id = "agAffBody";
      afwrap.appendChild(refs.affBody); af.appendChild(afwrap);
      document.body.appendChild(af);

      /* 이벤트 */
      close.addEventListener("click", closePanel);
      refs.chat.addEventListener("click", toChat);
      refs.quickWork.addEventListener("click", function () {
        var t = (lastQuickTask || refs.input.value || "").trim();
        if (!t) { refs.input.focus(); return; }
        var quickCard = document.getElementById("agQuickCard");
        if (quickCard) quickCard.hidden = true;
        var stepCard = document.getElementById("agStepsCard");
        if (stepCard) stepCard.hidden = false;
        refs.input.value = t;
        start();
      });
      refs.quickCopy.addEventListener("click", function () {
        var txt = refs.quickMd ? (refs.quickMd.innerText || "").trim() : "";
        if (!txt) { toast("복사할 답변이 없습니다"); return; }
        copyText(txt, "답변을 복사했습니다");
      });
      refs.run.addEventListener("click", function () { start(); });
      refs.nh.addEventListener("click", function () { start("nighthawk"); });
      refs.stop.addEventListener("click", stopRun);
      refs.patSave.addEventListener("click", patConnect);
      refs.patDel.addEventListener("click", function () { patSet(""); refs.patInput.value = ""; paintPat(); toast("원격 실행 연결을 해제했습니다"); });
      try { paintSu(null); } catch (e) {}
      histClearBtn.addEventListener("click", function () {
        if (running) { toast("실행 중에는 비울 수 없습니다"); return; }
        histClear(); renderHist(); toast("히스토리를 비웠습니다");
      });
      copyBtn.addEventListener("click", copyLog);
      clearBtn.addEventListener("click", clearAll);
      ocopy.addEventListener("click", copyOut);
      osave.addEventListener("click", saveOut);
      opdf.addEventListener("click", function () { showReport(lastRun); });
      opng.addEventListener("click", function () { showCard(lastRun); });
      opack.addEventListener("click", function () { openPackage(lastRun); });
      refs.affGo.addEventListener("click", function () { buildAffiliate(); });
      refs.affInput.addEventListener("keydown", function (e) {
        if (e.key === "Enter") { e.preventDefault(); buildAffiliate(); }
      });
      refs.affPack.addEventListener("click", function () {
        var r = affToRun();
        if (!r) { toast("먼저 풀패키지를 만들어 주세요"); return; }
        hideOverlay("agAff");
        openPackage(r);
      });
      document.getElementById("agAffClose").addEventListener("click", function () { hideOverlay("agAff"); });
      suDiag.addEventListener("click", function () {
        var dg = SU.analyze();
        paintSu(dg);
        toast(dg.changes.length ? "진단 — 적용할 조정 " + dg.changes.length + "건" : "진단 완료 — 지금은 조정 없음");
      });
      suApply.addEventListener("click", function () {
        var dg = SU.analyze();
        if (!dg.changes.length) { toast("지금은 적용할 조정이 없습니다"); return; }
        SU.apply(dg.changes, "수동 — " + dg.changes.map(function (c) { return c.key + " " + c.from + "→" + c.to; }).join(", "));
        paintSu(SU.analyze());
        toast("자가 튜닝 적용 — 기준 " + GATE_SCORE + "점");
      });
      pkClose.addEventListener("click", function () { hideOverlay("agPack"); });
      refs.repPrint.addEventListener("click", printReport);
      refs.repClose.addEventListener("click", function () { hideOverlay("agReport"); });
      refs.pngSave.addEventListener("click", function () { downloadPNG(refs.canvas); });
      refs.pngClose.addEventListener("click", function () { hideOverlay("agPng"); });
      refs.ghMode.addEventListener("change", paintGh);
      refs.ghRun.addEventListener("click", function () { if (running) { toast("실행 중입니다"); return; } start("github"); });
      window.addEventListener("resize", function () { if (refs.repSheet && document.getElementById("agReport") && !document.getElementById("agReport").hidden) fitReport(); });
      refs.gateOk.addEventListener("click", function () { settleGate({ action: "approve" }); });
      refs.gateNo.addEventListener("click", function () { settleGate({ action: "reject" }); });
      refs.gateEdit.addEventListener("click", function () {
        refs.gateBox.hidden = false;
        refs.gateText.focus();
      });
      geOk.addEventListener("click", function () {
        var t = refs.gateText.value.trim();
        if (!t) { refs.gateText.focus(); return; }
        settleGate({ action: "edit", text: t });
      });
      refs.input.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); start(); }
      });
      document.addEventListener("keydown", function (e) {
        if (e.key !== "Escape" || root.hidden) return;
        if (pendingGate) { settleGate({ action: "reject" }); return; }
        closePanel();
      });
    }

    /* ── 상태 반영 ── */
    function setPhase(n) {
      refs.dots.forEach(function (d, i) {
        var k = i + 1;
        d.classList.toggle("on", k === n);
        if (k < n && !d.classList.contains("bad")) d.classList.add("done");
      });
    }
    function setProgress(p) {
      p = Math.max(0, Math.min(100, p));
      refs.bar.style.width = p + "%";
      refs.bar.classList.remove("bad");
    }
    function stepState(i, st, score) {
      var n = refs.planList.children[i];
      if (!n) return;
      n.setAttribute("data-st", st);
      var tag = n.querySelector(".ag-st");
      if (!tag) return;
      tag.replaceChildren();
      var txt = st === "done" ? (score != null ? "완료 " + score + "점" : "완료")
        : st === "bad" ? "실패"
        : st === "skip" ? "건넌뜀"
        : st === "run" ? "진행 중" : "";
      if (txt) tag.appendChild(el("span", "ag-tag st-" + st, txt));
    }
    function finish(ok) {
      refs.dots.forEach(function (d) { d.classList.remove("on"); d.classList.add("done"); });
      if (!ok) {
        [4, 5].forEach(function (k) {
          var d = refs.dots[k];
          if (d) { d.classList.remove("done"); d.classList.add("bad"); }
        });
        refs.bar.classList.add("bad");
      }
    }
    function log(e) {
      refs.rows.appendChild(row(e));
      refs.rows.scrollTop = refs.rows.scrollHeight;
    }
    function row(e) {
      var r = el("div", "ag-row " + (e.status || ""));
      r.appendChild(el("span", "t", hhmmss(e.t)));
      var c = el("div", "c");
      c.appendChild(el("span", "k", e.phase ? String(e.phase) : "·"));
      var m = el("div", "m");
      // 실행 주체 배지 — 모든 로그 줄에 [캡틴]·[나이트]·[피클] + 단계 표기(2026-12-13)
      if (e.badge) m.appendChild(el("span", "who", e.badge));
      m.appendChild(document.createTextNode(e.msg));
      if (e.meta) m.appendChild(el("span", "x", e.meta));
      c.appendChild(m);
      r.appendChild(c);
      return r;
    }
    function under(u) {
      document.getElementById("agPlanCard").hidden = false;
      refs.und.replaceChildren();
      refs.und.appendChild(el("div", "ag-goal", "🎯 " + u.goal));
      if (u.deliverable) refs.und.appendChild(el("div", "ag-sub", "남는 것 · " + u.deliverable));
      var box = el("div", "ag-flags");
      if (u.constraints && u.constraints.length) {
        u.constraints.slice(0, 6).forEach(function (c) { box.appendChild(el("span", "ag-f", c)); });
      }
      (u.risks || []).slice(0, 4).forEach(function (x) { box.appendChild(el("span", "ag-f risk", "⚠ " + x)); });
      if (box.children.length) refs.und.appendChild(box);
    }
    function planItem(s, i) {
      var li = el("li", "ag-pl");
      li.setAttribute("data-st", "wait");
      li.appendChild(el("span", "i", String(i + 1)));
      var b = el("div", "b");
      var t = el("div", "t");
      t.appendChild(document.createTextNode(s.title));
      var ADP = { ai: "AI", nighthawk: "진단", "nighthawk.command": "원격", handoff: "이관", webhook: "웹훅", pdf: "PDF", report: "PDF", image: "카드", "github.write": "GitHub" };
      var label = ADP[String(s.adapter).toLowerCase()] || "웹훅";
      t.appendChild(el("span", "ag-tag " + String(s.adapter).replace(".", "-"), label));
      if (s.approval) t.appendChild(el("span", "ag-tag gate", "승인 필요"));
      b.appendChild(t);
      var m = el("div", "m");
      m.appendChild(document.createTextNode(clip(s.instruction, 110)));
      m.appendChild(el("span", "ag-st"));
      b.appendChild(m);
      li.appendChild(b);
      return li;
    }
    function plan(p) {
      refs.planList.replaceChildren();
      refs.planMeta.textContent = p.steps.length + "단계 · 승인 필요 " + p.steps.filter(function (s) { return s.approval; }).length + "개";
      p.steps.forEach(function (s, i) { refs.planList.appendChild(planItem(s, i)); });
    }
    function planAppend(s, i) {
      refs.planList.appendChild(planItem(s, i));
      refs.planMeta.textContent = refs.planList.children.length + "단계 · 승인 필요 " + refs.planList.querySelectorAll(".ag-tag.gate").length + "개";
    }

    /* ── 승인 게이트 ── */
    function gate(req) {
      return new Promise(function (resolve) {
        pendingGate = resolve;
        refs.gateWhy.textContent = "「" + req.step.title + "」은(는) 되돌리기 어려운 단계입니다. 승인해야 다음으로 넘어갑니다.";
        refs.gateList.replaceChildren();
        var tail = req.plain ? "" : " — 실행 전에 한 번 더 확인합니다";
        (req.why.length ? req.why : ["되돌리기 어려운 동작"]).forEach(function (w) {
          refs.gateList.appendChild(el("span", null, "· " + w + tail));
        });
        refs.gateList.appendChild(el("span", null, req.note || "· 이 단계는 앱이 직접 결제·게시·로그인을 하지 않습니다. 문안과 절차만 만듭니다."));
        refs.gateBox.hidden = true;
        refs.gateText.value = "";
        refs.gateOk.disabled = false; refs.gateNo.disabled = false; refs.gateEdit.disabled = false;
        refs.gateEl = document.getElementById("agGate");
        refs.gateEl.hidden = false;
        refs.gateEl.classList.add("on");
      });
    }
    function settleGate(ans) {
      if (!pendingGate) return;
      var r = pendingGate;
      pendingGate = null;
      var g = document.getElementById("agGate");
      if (g) { g.classList.remove("on"); g.hidden = true; }
      r(ans);
      if (ans.action === "reject" && running) toast("단계를 건너뜁니다");
    }

    function toast(msg) {
      var t = document.getElementById("toast");
      if (t) { t.textContent = msg; t.classList.add("on"); setTimeout(function () { t.classList.remove("on"); }, 1800); }
    }

    /* ── 실행 ── */
    async function start(presetKey) {
      if (running) return;
      var preset = null, mode = "task", task = refs.input.value.trim();
      if (presetKey === "nighthawk") {
        var hasPat = !!patGet();
        preset = nighthawkPreset(hasPat);
        mode = "nighthawk";
        var d = new Date();
        task = "나이트호크 총괄 관제 — 8트랙·엔진·막힌 건·대기열 진단 (" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()) + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ")";
        refs.input.value = task;
      } else if (presetKey === "github") {
        if (!ghReady()) { toast("관리자 모드에서 PAT 를 연결해야 GitHub 쓰기가 켜집니다"); return; }
        var gp = ghPreset();
        if (gp && gp.err) { toast(gp.err); return; }
        preset = { under: gp.under, plan: gp.plan };
        mode = "github";
        task = gp.under.goal;
        refs.input.value = task;
      } else {
        if (!task && !ATT.length) { refs.input.focus(); toast("맡길 일을 적어 주세요 — 사진·파일만 올렸다면 무엇을 할지 한 줄 적어 주세요"); return; }
        /* 스마트 분기 — 인사·짧은 질문은 6단계 없이 바로 답한다(첨부가 있으면 항상 6단계) */
        if (!ATT.length && isLight(task)) { await quickAnswer(task); return; }
      }
      /* 📎 첨부 자료 — 실제 분석 결과를 작업 지시에 붙이고, 사진·프레임은 1단계 이해에 inlineData 로도 보낸다 */
      if (ATT.length) {
        var adig = attDigest();
        var ask = task || "첨부한 자료를 분석해 요약·개선점·다음 할 일을 정리해줘";
        task = (adig ? adig + "\n\n" : "") + "[사용자 지시] " + ask;
        RUN_IMAGES = attImages();
      } else {
        RUN_IMAGES = [];
      }
      var b = bridge();
      if (!b || typeof b.ask !== "function") {
        note("지금 페이지에서는 앱 엔진 연결을 찾지 못했어요. 새로고침(Ctrl+Shift+R) 후 다시 시도해 주세요.", true);
        return;
      }
      resetView();
      running = true;
      refs.run.disabled = true; refs.run.textContent = "실행 중…";
      refs.nh.disabled = true;
      refs.stop.hidden = false;
      refs.input.readOnly = true;
      var view = {
        phase: setPhase, progress: setProgress, log: log, under: under, plan: plan,
        planAppend: planAppend, stepState: stepState, gate: gate, output: output, finish: finish
      };
      runningRef = { stop: false };
      try {
        var res = await runAgent(task, view, runningRef, preset);
        lastRun = res.run; lastSum = res.summary;
        saveLast(res.run, res.text, res.summary, mode);
        try {
          Vault.addDecision({ goal: res.run && res.run.task, deliverable: res.summary && res.summary.goal, score: res.summary && res.summary.score });
          /* "앞으로 ~해라 / 항상 ~" 같은 사용자 규칙은 금고에 학습해 다음 호출부터 지킨다. */
          var ut = String((res.run && res.run.task) || "");
          if (/(앞으로|항상|반드시|규칙|필수)/.test(ut) && ut.length <= 160) Vault.learn(ut);
          paintVault();
        } catch (e) {}
        lastRun = res.run;
        RUN_IMAGES = [];
        if (ATT.length) attClear();
        if (res.run && res.run.export) {
          if (res.run.export.kind === "pdf") { try { showReport(res.run); } catch (e) {} }
          else if (res.run.export.kind === "png") { try { showCard(res.run); } catch (e) {} }
        }
      } catch (e) {
        if (e && e.kind === "aborted") {
          setPhase(0);
          log({ t: Date.now(), phase: 0, msg: "사용자가 중지했습니다. 여기까지의 결과는 위에 남아 있습니다.", meta: "", status: "warn" });
        } else {
          refs.bar.classList.add("bad");
          log({ t: Date.now(), phase: 6, msg: "실행을 마치지 못했습니다 — " + ((e && e.message) || "알 수 없는 오류"), meta: (e && e.kind) || "", status: "bad" });
          note("무료 엔진이 응답하지 않았습니다. 왼쪽 ☰ › 설정에서 Gemini·Groq 무료 키를 확인하고 다시 실행해 주세요.", true);
        }
      } finally {
        running = false;
        refs.run.disabled = false; refs.run.textContent = RUN_LABEL;
        refs.nh.disabled = false;
        refs.stop.hidden = true;
        refs.input.readOnly = false;
        if (pendingGate) settleGate({ action: "reject" });
      }
    }
    /* ── 빠른 답변 — 엔진 한 번, 도구·게이트·6단계 없음 ────────────────── */
    var lastQuickTask = "", lastQuickText = "";
    async function quickAnswer(task) {
      var b = bridge();
      if (!b || typeof b.ask !== "function") {
        note("지금 페이지에서는 앱 엔진 연결을 찾지 못했어요. 새로고침(Ctrl+Shift+R) 후 다시 시도해 주세요.", true);
        return;
      }
      var card = document.getElementById("agQuickCard");
      var stepCard = document.getElementById("agStepsCard");
      var logCard = document.getElementById("agLogCard");
      running = true;
      refs.run.disabled = true; refs.run.textContent = "답하는 중…";
      refs.nh.disabled = true; refs.input.readOnly = true;
      if (stepCard) stepCard.hidden = true;
      if (logCard) logCard.hidden = true;
      var planCard = document.getElementById("agPlanCard");
      if (planCard) planCard.hidden = true;
      var outCard = document.getElementById("agOutCard");
      if (outCard) outCard.hidden = true;
      if (card) card.hidden = false;
      refs.quickMeta.textContent = "생각 중…";
      refs.quickMd.replaceChildren();
      lastQuickTask = task;
      var t0 = Date.now();
      try {
        var r = await aiCall({
          system: SYS_QUICK,
          messages: [{ role: "user", content: task }],
          maxTokens: 320, budget: 2, modelsPerProv: 2, timeoutMs: 12000
        }, { run: { stop: false } });
        /* ✍️ 2단 정제 — 짧은 인사 답도 한 번 다듬어 피클과 같은 말투로 맞춘다(실패하면 원문). */
        var pol = await polishText(r.text, { run: { stop: false } }, 90);
        lastQuickText = pol ? pol.text : r.text;
        setQuickText(lastQuickText);
        refs.quickMeta.textContent = engineName(pol ? pol.provider : r.provider) + " · " + dur(Date.now() - t0) + " · 0원" + (pol ? " · ✍️ 문체 정제" : "");
      } catch (e) {
        var msg = "빠르게 답하지 못했습니다 — " + ((e && e.message) || "엔진 응답 없음") + "\n\n아래에 일을 적고 [바로 실행]을 누르면 6단계로 끝까지 처리합니다.";
        lastQuickText = msg;
        setQuickText(msg);
        refs.quickMeta.textContent = "엔진 쉼";
      } finally {
        running = false;
        refs.run.disabled = false; refs.run.textContent = RUN_LABEL;
        refs.nh.disabled = false; refs.input.readOnly = false;
      }
    }
    function setQuickText(text) {
      var md = bridge();
      if (md && typeof md.md === "function") refs.quickMd.innerHTML = md.md(text);
      else refs.quickMd.textContent = text;
      try { document.getElementById("agQuickCard").scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) {}
    }
    function toChat() {
      SCREEN = "chat";
      try { sessionStorage.setItem(K.screen, "chat"); } catch (e) {}
      closePanel();
    }
    function stopRun() {
      if (!running) return;
      if (pendingGate) settleGate({ action: "reject" });
      if (runningRef) runningRef.stop = true;
      refs.stop.textContent = "멈추는 중…";
      setTimeout(function () { refs.stop.textContent = "중지"; }, 1500);
    }
    var runningRef = null;

    function resetView() {
      refs.rows.replaceChildren();
      refs.planList.replaceChildren();
      refs.und.replaceChildren();
      document.getElementById("agPlanCard").hidden = true;
      document.getElementById("agLogCard").hidden = false;
      document.getElementById("agOutCard").hidden = true;
      document.getElementById("agQuickCard").hidden = true;
      document.getElementById("agStepsCard").hidden = false;
      refs.sum.hidden = true;
      refs.outMd.replaceChildren();
      note("", false);
      refs.dots.forEach(function (d) { d.classList.remove("on", "done", "bad"); });
      setProgress(2);
    }

    function output(text, sum, quiet) {
      var md = bridge();
      if (md && typeof md.md === "function") {
        refs.outMd.innerHTML = md.md(text);       // 앱 변환기가 먼저 이스케이프한다
      } else {
        refs.outMd.replaceChildren();
        String(text).split(/\n{2,}/).forEach(function (p) { refs.outMd.appendChild(el("p", null, p)); });
      }
      refs.sum.replaceChildren();
      refs.sum.hidden = false;
      var line = el("div");
      line.appendChild(el("b", null, "실행 요약 "));
      line.appendChild(document.createTextNode("· " + sum.done + "/" + sum.steps + "단계 완료" + (sum.skipped ? " (건너뜀 " + sum.skipped + ")" : "") + " · 평균 " + sum.score + "점 · 복구 " + sum.repairs + "회 · " + dur(sum.ms)));
      refs.sum.appendChild(line);
      var r = el("div", "r");
      (sum.engines.length ? sum.engines : ["엔진 없음"]).forEach(function (n) { r.appendChild(el("span", "pill", n)); });
      if (sum.ensemble) r.appendChild(el("span", "pill", "🧠 슈퍼컴 앙상블 " + sum.ensemble + "개 두뇌 융합"));
      if (sum.ground) r.appendChild(el("span", "pill", "🌐 실시간 근거 " + sum.ground + "건"));
      if (sum.check10) r.appendChild(el("span", "pill", "🛠 자체 채점 " + sum.check10.pass + "/" + sum.check10.total));
      if (sum.boost && sum.boost.length) r.appendChild(el("span", "pill", "💰 보정 " + sum.boost.join(" · ")));
      r.appendChild(el("span", "pill", "비용 0원"));
      refs.sum.appendChild(r);
      var n = el("div", "ag-rights", "결과물의 권리는 창작자(장평세 / MoneyArchiveLab)에게 있습니다. 0원·무료 엔진만 사용했습니다.");
      refs.sum.appendChild(n);
      var oc = document.getElementById("agOutCard");
      oc.hidden = false;
      /* 2026-12-13 대표 지시: "AI 답변은 질문 바로 밑에서부터" —
         결과 카드를 입력(질문) 카드 바로 아래로 옮겨, 폰에서도 입력 → 답변이 한 화면에 이어진다. */
      try {
        var taskCard = root && root.querySelector ? root.querySelector(".ag-task") : null;
        if (taskCard && taskCard.parentNode && taskCard.nextElementSibling !== oc) {
          taskCard.parentNode.insertBefore(oc, taskCard.nextElementSibling);
        }
      } catch (e) {}
      if (!quiet) { try { oc.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) {} }
    }

    function note(msg, show) {
      refs.note.textContent = msg || "";
      refs.note.hidden = !show;
    }

    function copyLog() {
      var lines = [];
      Array.prototype.forEach.call(refs.rows.children, function (r) { lines.push((r.textContent || "").replace(/\s+/g, " ").trim()); });
      if (!lines.length) { toast("복사할 로그가 없습니다"); return; }
      copyText(lines.join("\n"), "작업 로그 " + lines.length + "줄을 복사했습니다");
    }
    function copyOut() {
      if (!lastText) { toast("복사할 결과가 없습니다"); return; }
      copyText(lastText, "결과를 복사했습니다");
    }
    var lastText = "";
    function saveOut() {
      if (!lastText) { toast("저장할 결과가 없습니다"); return; }
      var blob = new Blob([lastText], { type: "text/markdown;charset=utf-8" });
      var a = document.createElement("a");
      var d = new Date();
      a.href = URL.createObjectURL(blob);
      a.download = "캡틴AI-자율에이전트-" + d.getFullYear() + pad2(d.getMonth() + 1) + pad2(d.getDate()) + "-" + pad2(d.getHours()) + pad2(d.getMinutes()) + ".md";
      document.body.appendChild(a); a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
      toast(".md 파일로 저장했습니다");
    }

    /* ══════════ V2 · A4 보고서 보기 / 인쇄(PDF) ══════════ */
    function hideOverlay(id) {
      var n = document.getElementById(id);
      if (n) { n.hidden = true; n.classList.remove("on"); }
      document.body.classList.remove("ag-printing");
    }
    function showReport(run) {
      if (!built) build();
      var m = (run && run.export && run.export.model) || reportModel(run || lastRun, lastText);
      paintReport(m);
      var n = document.getElementById("agReport");
      if (!n) return;
      n.hidden = false; n.classList.add("on");
      fitReport();
      var sc = document.getElementById("agrScroll");
      if (sc) sc.scrollTop = 0;
      toast("A4 보고서를 열었습니다 — 🖨 인쇄 / PDF 저장");
    }
    function paintReport(m) {
      var sheet = refs.repSheet;
      if (!sheet) return;
      sheet.replaceChildren();
      sheet.appendChild(el("div", "agr-eye", "CAPTAIN AI · REPORT " + (m.ver || "")));
      sheet.appendChild(el("h1", "agr-title", m.title));
      if (m.task) sheet.appendChild(el("p", "agr-lede", "요청 — " + m.task));
      sheet.appendChild(el("div", "agr-rule"));

      var mt = el("table", "agr-meta"), tbody = el("tbody");
      for (var i = 0; i < m.meta.length; i += 2) {
        var tr = el("tr");
        [m.meta[i], m.meta[i + 1]].forEach(function (x) {
          if (!x) { tr.appendChild(el("th")); tr.appendChild(el("td")); return; }
          tr.appendChild(el("th", null, x.k));
          tr.appendChild(el("td", null, x.v));
        });
        tbody.appendChild(tr);
      }
      mt.appendChild(tbody);
      sheet.appendChild(mt);

      m.sections.forEach(function (sec, k) {
        var box = el("section", "agr-sec");
        var h = el("div", "agr-h2");
        h.appendChild(el("span", "agr-n", pad2(k + 1)));
        h.appendChild(el("span", "agr-ht", sec.title));
        box.appendChild(h);
        var bd = el("div", "agr-md");
        var b = bridge();
        if (b && typeof b.md === "function") bd.innerHTML = b.md(sec.text);   // 앱 변환기가 먼저 이스케이프한다
        else String(sec.text).split(/\n{2,}/).forEach(function (p) { bd.appendChild(el("p", null, p)); });
        box.appendChild(bd);
        sheet.appendChild(box);
      });

      if (m.table) {
        var tw = el("section", "agr-sec agr-tbl");
        var th = el("div", "agr-h2");
        th.appendChild(el("span", "agr-n", "표"));
        th.appendChild(el("span", "agr-ht", "요약 표" + (m.tableFrom ? " · " + m.tableFrom : "")));
        tw.appendChild(th);
        var tb = el("table"), thead = el("thead"), hr = el("tr");
        m.table.head.forEach(function (c) { hr.appendChild(el("th", null, c)); });
        thead.appendChild(hr); tb.appendChild(thead);
        var tbd = el("tbody");
        m.table.rows.forEach(function (r) {
          var row = el("tr");
          m.table.head.forEach(function (_, n) { row.appendChild(el("td", null, r[n] || "")); });
          tbd.appendChild(row);
        });
        tb.appendChild(tbd);
        tw.appendChild(tb);
        sheet.appendChild(tw);
      }

      var foot = el("footer", "agr-foot");
      foot.appendChild(el("div", "agr-rights", m.rights));
      foot.appendChild(el("div", "agr-fine", "발행 캡틴 AI " + (m.ver || "") + " · 무료 엔진 0원 · 키·개인정보 가림 처리 · 이 보고서의 권리는 창작자에게 있습니다."));
      sheet.appendChild(foot);
    }
    function fitReport() {
      var n = document.getElementById("agReport"), sheet = refs.repSheet, wrap = document.getElementById("agrScroll");
      if (!n || !sheet || !wrap) return;
      var avail = Math.max(240, (n.clientWidth || window.innerWidth || 360) - 16);
      var paper = 794;   // 210mm @96dpi
      var s = Math.min(1, avail / paper);
      sheet.style.transformOrigin = "top center";
      sheet.style.transform = "scale(" + s + ")";
      wrap.style.height = Math.ceil(sheet.offsetHeight * s + 20) + "px";
    }
    function printReport() {
      var n = document.getElementById("agReport");
      if (!n || n.hidden) { toast("먼저 📄 PDF 보고서를 열어 주세요"); return; }
      var done = function () {
        document.body.classList.remove("ag-printing");
        try { window.removeEventListener("afterprint", done); } catch (e) {}
      };
      try { window.addEventListener("afterprint", done); } catch (e) {}
      document.body.classList.add("ag-printing");
      setTimeout(function () {
        try { window.print(); } catch (e) { toast("이 브라우저에서는 인쇄 창을 열 수 없습니다"); }
        setTimeout(done, 1500);
      }, 80);
    }

    /* ══════════ V2 · 1080×1350 PNG 카드 ══════════ */
    function rrect(g, x, y, w, h, r) {
      g.beginPath();
      g.moveTo(x + r, y);
      g.lineTo(x + w - r, y); g.quadraticCurveTo(x + w, y, x + w, y + r);
      g.lineTo(x + w, y + h - r); g.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      g.lineTo(x + r, y + h); g.quadraticCurveTo(x, y + h, x, y + h - r);
      g.lineTo(x, y + r); g.quadraticCurveTo(x, y, x + r, y);
      g.closePath();
    }
    function wrapLines(g, text, maxW, maxLines) {
      var words = String(text || "").split(/\s+/).filter(Boolean), lines = [], cur = "";
      function flush() { if (cur) { lines.push(cur); cur = ""; } }
      words.forEach(function (w) {
        var cand = cur ? cur + " " + w : w;
        if (g.measureText(cand).width <= maxW) { cur = cand; return; }
        flush();
        if (g.measureText(w).width <= maxW) { cur = w; return; }
        var chunk = "";
        String(w).split("").forEach(function (ch) {
          if (chunk && g.measureText(chunk + ch).width > maxW) { lines.push(chunk); chunk = ch; }
          else chunk += ch;
        });
        cur = chunk;
      });
      flush();
      if (!lines.length) lines = [""];
      if (maxLines && lines.length > maxLines) {
        lines = lines.slice(0, maxLines);
        var last = lines[maxLines - 1];
        lines[maxLines - 1] = (last.length > 1 ? last.slice(0, last.length - 1) : last) + "…";
      }
      return lines;
    }
    function drawCard(cnv, m) {
      var W = 1080, H = 1350;
      cnv.width = W; cnv.height = H;
      var g = cnv.getContext("2d");
      if (!g) return;
      g.clearRect(0, 0, W, H);
      g.textBaseline = "top";
      var bg = g.createLinearGradient(0, 0, W, H);
      bg.addColorStop(0, "#0A1729"); bg.addColorStop(0.55, "#0E2340"); bg.addColorStop(1, "#071120");
      g.fillStyle = bg; g.fillRect(0, 0, W, H);
      var rg = g.createRadialGradient(W * 0.84, H * 0.1, 30, W * 0.84, H * 0.1, 780);
      rg.addColorStop(0, "rgba(201,162,39,0.20)"); rg.addColorStop(1, "rgba(201,162,39,0)");
      g.fillStyle = rg; g.fillRect(0, 0, W, H);
      g.strokeStyle = "rgba(201,162,39,0.55)"; g.lineWidth = 2;
      rrect(g, 44, 44, W - 88, H - 88, 26); g.stroke();
      g.strokeStyle = "rgba(255,255,255,0.07)"; g.lineWidth = 1;
      rrect(g, 58, 58, W - 116, H - 116, 20); g.stroke();

      var pad = 96, maxW = W - pad * 2;
      g.fillStyle = GOLD; g.font = "700 24px " + FONT_KR;
      try { g.letterSpacing = "4px"; } catch (e) {}
      g.fillText(m.label || "CAPTAIN AI · RESULT CARD", pad, 104);
      try { g.letterSpacing = "0px"; } catch (e) {}
      g.fillStyle = GOLD; g.fillRect(pad, 150, 96, 3);

      g.fillStyle = "#FFFFFF"; g.font = "800 62px " + FONT_KR;
      var y = 194;
      wrapLines(g, m.title, maxW, 3).forEach(function (ln) { g.fillText(ln, pad, y); y += 76; });

      if (m.task) {
        g.fillStyle = "#9FB6D2"; g.font = "500 27px " + FONT_KR;
        y += 8;
        wrapLines(g, m.task, maxW, 2).forEach(function (ln) { g.fillText(ln, pad, y); y += 40; });
      }

      y += 24;
      g.strokeStyle = "rgba(255,255,255,0.14)"; g.lineWidth = 1;
      g.beginPath(); g.moveTo(pad, y); g.lineTo(W - pad, y); g.stroke();
      y += 32;
      g.fillStyle = GOLD; g.font = "700 23px " + FONT_KR;
      g.fillText("핵심 " + m.lines.length + "가지", pad, y);
      y += 48;

      g.font = "500 31px " + FONT_KR;
      var limit = H - 250;
      var measured = m.lines.map(function (ln) { return wrapLines(g, ln, maxW - 42, 2); });
      var need = measured.reduce(function (n, l) { return n + l.length * 42; }, 0);
      var gap = measured.length > 1
        ? Math.min(60, Math.max(16, Math.round((limit - y - need) / measured.length)))
        : 18;
      measured.forEach(function (lines) {
        if (y > limit) return;
        g.fillStyle = GOLD;
        g.beginPath(); g.arc(pad + 7, y + 15, 6, 0, Math.PI * 2); g.fill();
        g.fillStyle = "#E9F0F8";
        lines.forEach(function (t) {
          if (y > limit) return;
          g.fillText(t, pad + 34, y); y += 42;
        });
        y += gap;
      });

      /* 남는 아래 공간 — 골드 톤 엠블럼으로 채워 허전하지 않게 */
      var rest = (H - 250) - y;
      if (rest > 128) {
        var cx = W / 2, cy = y + rest / 2 - 14, rr = Math.max(46, Math.min(132, rest / 2 - 22));
        g.save();
        g.globalAlpha = 0.22;
        g.strokeStyle = GOLD; g.lineWidth = 2;
        g.beginPath(); g.arc(cx, cy, rr, 0, Math.PI * 2); g.stroke();
        g.beginPath(); g.arc(cx, cy, rr - 14, 0, Math.PI * 2); g.stroke();
        g.fillStyle = GOLD;
        g.beginPath();
        g.moveTo(cx, cy - rr + 34); g.lineTo(cx + 22, cy); g.lineTo(cx, cy + rr - 34); g.lineTo(cx - 22, cy);
        g.closePath(); g.fill();
        g.globalAlpha = 0.34;
        g.font = "700 20px " + FONT_KR; g.textAlign = "center";
        try { g.letterSpacing = "5px"; } catch (e) {}
        g.fillText("CAPTAIN AI", cx, cy + rr + 26);
        try { g.letterSpacing = "0px"; } catch (e) {}
        g.textAlign = "left";
        g.restore();
      }

      var fy = H - 190;
      g.strokeStyle = "rgba(201,162,39,0.5)"; g.lineWidth = 2;
      g.beginPath(); g.moveTo(pad, fy); g.lineTo(W - pad, fy); g.stroke();
      g.fillStyle = "#FFFFFF"; g.font = "700 33px " + FONT_KR;
      g.fillText(m.brand || "MoneyArchiveLab", pad, fy + 26);
      g.textAlign = "right";
      g.fillStyle = "#8FA8C6"; g.font = "500 24px " + FONT_KR;
      g.fillText(m.date || "", W - pad, fy + 34);
      g.textAlign = "left";
      g.fillStyle = "#7F97B4"; g.font = "500 21px " + FONT_KR;
      g.fillText(m.foot || "", pad, fy + 76);
      if (m.score) {
        var bx = W - pad - 214, by = 96;
        g.strokeStyle = "rgba(201,162,39,0.7)"; g.lineWidth = 2;
        rrect(g, bx, by, 214, 56, 28); g.stroke();
        g.fillStyle = GOLD; g.font = "700 22px " + FONT_KR; g.textAlign = "center";
        g.fillText("QUALITY " + m.score, bx + 107, by + 17);
        g.textAlign = "left";
      }
    }
    /* ══════════ 🛒 쿠팡파트너스 · 제휴 풀패키지 (주력 1순위) ══════════
       상품 URL·키워드 → ① 인스타 카드·캡션 ② 릴스 30초 대본 ③ 블로그 리뷰
       ④ X·스레드 훅 5개 ⑤ 리틀리 구매 동선 ⑥ 공정위 대가성 고지(고정)
       · 무료 엔진(슈퍼컴 있으면 융합)으로 쓰고, 보안·법적 게이트를 통과해야 보여 준다.
       · 확인되지 않은 가격·성능·후기는 쓰지 않는다([확인 필요]로 남김) — 허위 후기 금지.
       · 바로 발행/복사 + 📦 완제품(DOCX·HTML·MD·PNG)으로 저장. */
    var AFF_SYS = [
      "너는 '쿠팡파트너스·제휴 마케팅' 전환 카피라이터다. 실제로 클릭과 구매가 일어나는 문장을 쓴다.",
      "규칙:",
      "1) 확인하지 않은 가격·할인율·성능·후기·순위를 지어내지 않는다. 모르면 [확인 필요: …]로 둔다.",
      "2) '원금 보장·확정 수익·1등·완치·최저가 보장' 같은 보증·과장 표현 금지.",
      "3) 개인정보(실명·전화·메일·주소·계좌)와 비밀키를 쓰지 않는다.",
      "4) 각 채널의 형식을 지킨다(인스타 캡션 3~5줄+해시태그 8개, 릴스 30초 3장면, 블로그 1200자 이상).",
      "5) 공정위 대가성 문구는 반드시 포함한다: '이 글은 쿠팡파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.'",
      "6) 🔗 링크는 본문과 댓글창 **두 곳**에 넣는다. 확인된 상품·제휴 https 주소가 있으면 link에 그대로 쓰고, 없으면 link에 '[확인 필요: 링크]'를 쓴다. 댓글 문장(comment)에는 **같은 링크를 글자로** 넣는다(인스타·틱톡은 본문 링크가 눌리지 않아 댓글이 유일한 클릭 경로다).",
      "7) 댓글에는 '가격·배송은 판매처 기준' 한 줄과 대가성 고지를 넣는다. 링크 없는 제휴 글은 만들지 않는다.",
      "8) 결과는 아래 JSON 하나만 출력한다(설명·코드펜스 없음).",
      '{"product":"상품명(확인 가능한 범위)","audience":"누가 사는가","angle":"한 줄 판매 각도","link":"https://…(확인된 상품·제휴 링크, 없으면 [확인 필요: 링크])","comment":"댓글창에 그대로 붙일 문장 — 같은 링크 포함",',
      '"insta":{"caption":"…","hashtags":["#…"],"card_lines":["카드에 넣을 짧은 줄 3~5"]},',
      '"reels":{"hook":"첫 3초 훅","scenes":[{"t":"0-3s","say":"나레이션","sub":"자막"},{"t":"3-15s","say":"","sub":""},{"t":"15-30s","say":"","sub":""}],"cta":"마지막 CTA"},',
      '"blog":{"title":"제목","body":"1200자 이상 본문(장점·단점·이런 사람에게 맞음·구매 전 확인)"},',
      '"sns":{"x":[5개 훅],"threads":[3개 훅]},',
      '"funnel":{"steps":["1. …","2. …","3. …"],"utm":"utm_source=…&utm_medium=…&utm_campaign=…"},',
      '"compliance":["표시광고법 준수","허위 후기 금지","가격·재고는 판매처 화면 우선"],"disclosure":"공정위 문구"}'
    ].join("\n");

    var AFF_LAST = null;

    /* ═════════ 🧩 원클릭 채우기 — 스마트 클립보드 + 북마클릿 (2026-12-13 대표 지시) ═════════
       사용자가 이미 로그인해 둔 브라우저 탭(네이버·티스토리·블로그·인스타 웹 등)에서
       북마클릿을 한 번 누르면 제목·본문·태그·링크·댓글 문장을 찾아 채운다(전송은 사람이 직접).
       · 페이로드는 클립보드로 건네고, 클립보드 읽기가 막힌 브라우저는 붙여넣기 창을 띄운다.
       · 비밀번호·쿠키·결제는 건드리지 않는다 — 입력킸에 글자만 넣는다. */
    function afPageFill(p) {
      /* 이 함수의 소스가 북마클릿 안으로 그대로 들어간다(동일 코드 검증 가능). */
      function score(el, rx, wantTag) {
        var hay = [el.name, el.id, el.placeholder, el.getAttribute("aria-label"), el.className]
          .filter(function (x) { return typeof x === "string"; }).join(" ");
        try {
          if (el.labels && el.labels.length) hay += " " + el.labels[0].innerText;
        } catch (e) {}
        var s = 0;
        if (rx.test(hay)) s += 3;
        if (wantTag && el.tagName.toLowerCase() === wantTag) s += 2;
        if (el.type === "hidden" || el.disabled || el.readOnly) s -= 9;
        if (el.type === "password" || el.type === "file" || el.type === "checkbox" || el.type === "radio") s -= 9;
        return s;
      }
      function setVal(el, v) {
        var tag = el.tagName.toLowerCase();
        if (tag === "input" || tag === "textarea") {
          var proto = tag === "textarea" ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
          var d = Object.getOwnPropertyDescriptor(proto, "value");
          if (d && d.set) d.set.call(el, v); else el.value = v;
        } else if (el.isContentEditable) {
          el.innerText = v;
        } else { return false; }
        ["input", "change", "blur"].forEach(function (t) { try { el.dispatchEvent(new Event(t, { bubbles: true })); } catch (e) {} });
        try { el.focus(); } catch (e) {}
        return true;
      }
      var els = Array.prototype.slice.call(document.querySelectorAll("input,textarea,[contenteditable=true]")).slice(0, 400);
      var spec = [
        ["title", /제목|title|subject|headline|heading/i, "input"],
        ["body", /본문|내용|content|body|description|설명|caption|캐션|에세이|post/i, "textarea"],
        ["tags", /태그|tag|keyword|키워드|해시/i, "input"],
        ["link", /링크|link|url|주소|구매|affiliate/i, "input"],
        ["comment", /댓글|comment|답글|reply|response/i, "textarea"]
      ];
      var used = [], out = [];
      spec.forEach(function (sp) {
        var v = p[sp[0]];
        if (!v) return;
        var best = null, bs = 0;
        els.forEach(function (el) {
          if (used.indexOf(el) >= 0) return;
          var s = score(el, sp[1], sp[2]);
          if (s > bs) { bs = s; best = el; }
        });
        if (best && bs >= 3 && setVal(best, String(v))) {
          used.push(best);
          out.push({ k: sp[0], n: (best.name || best.id || best.tagName.toLowerCase()) });
        }
      });
      /* 링크를 넣을 칸이 없으면 본문 끝에 붙인다(링크는 반드시 살아 있게). */
      if (p.link && !out.some(function (x) { return x.k === "link"; })) {
        var bodyEl = null;
        els.forEach(function (el) { if (bodyEl) return; if (score(el, /본문|내용|content|body|description|설명/i, "textarea") >= 3) bodyEl = el; });
        if (bodyEl && !/[\s\S]{0,40}https?:\/\//.test(String(bodyEl.value || bodyEl.innerText || "").slice(0, 4000))) {
          var cur = String(bodyEl.value != null ? bodyEl.value : bodyEl.innerText);
          setVal(bodyEl, (cur ? cur + "\n\n" : "") + "🔗 " + p.link);
          out.push({ k: "link→본문", n: "appended" });
        }
      }
      return out;
    }
    function afBookmarklet() {
      var src = "function F(p){" +
        ("var fn=" + afPageFill.toString() + ";return fn(p);") +
        "}\nvar P=null;\n" +
        "function go(t){try{P=JSON.parse(t||'')}catch(e){}\n" +
        " if(!P){var s=prompt('원클릭 채우기 — 앱에서 복사한 데이터를 붙여넣으세요(=a타 시작)');" +
        " try{P=JSON.parse(s||'')}catch(e){}}\n" +
        " if(!P){alert('데이터가 없습니다. 앱에서 [복사 + 북마클릿]을 다시 누르세요');return}\n" +
        " var r=F(P);alert(r&&r.length?('채웠습니다: '+r.map(function(x){return x.k}).join(', ')+' — 전송은 직접 확인하세요'):'입력킸을 찾지 못했습니다. 본문 접근면을 직접 클릭한 뒤 다시 눌러 보세요');}\n" +
        "var t='';try{if(navigator.clipboard&&navigator.clipboard.readText){navigator.clipboard.readText().then(go,function(){go('')});}else go('');}catch(e){go('')}";
      return "javascript:(function(){" + src + "})();";
    }
    function affPayload(j, q) {
      var LINK_HUB = "https://litt.ly/moneyarchivelab";
      var link = /^https?:\/\//.test(String((j && j.link) || "")) ? String(j.link).trim()
               : (/^https?:\/\//.test(String(q || "")) ? String(q).trim() : LINK_HUB);
      return {
        title: String((j && ((j.blog && j.blog.title) || j.product) || q || "")).slice(0, 90),
        body: String((j && ((j.blog && j.blog.body) || (j.insta && j.insta.caption))) || "").slice(0, 8000),
        tags: (j && j.insta && (j.insta.hashtags || []).join(" ")) || "#쿠팡파트너스",
        link: link,
        comment: String((j && j.comment) || ("🔗 구입·자세히 보기: " + link))
      };
    }
    function openAutofill(p) {
      var old = document.getElementById("agFill");
      if (old) old.remove();
      var box = el("section", "ag ag-fill");
      box.id = "agFill";
      box.setAttribute("role", "dialog");
      var head = el("div", "ag-fill-h");
      head.appendChild(el("b", null, "🧩 원클릭 채우기 — 스마트 클립보드 + 북마클릿"));
      var x = el("button", "btn sm", "닫기"); x.type = "button";
      x.addEventListener("click", function () { box.remove(); });
      head.appendChild(x);
      box.appendChild(head);
      box.appendChild(el("p", "ag-fill-p", "링크를 이미 열어 둔 사이트(네이버·티스토리·블로그·인스타 웹 등)에서 — 모두 10초 — ① 아래 [책갈피에 끌어다 놓기]를 북마크바에 두기 ② [복사 + 북마클릿] 누르기 ③ 그 사이트에서 북마클릿 클릭. 전송은 사람이 확인하고 누릅니다(비번·쿠키·결제 안 건드림)."));
      var row = el("div", "ag-fill-row");
      var cp = el("button", "btn primary sm", "📋 복사 + 북마클릿"); cp.type = "button";
      cp.addEventListener("click", function () {
        copyText(JSON.stringify(p), "채우기 데이터를 복사했습니다 — 해당 사이트에서 북마클릿을 누르세요");
      });
      var code = afBookmarklet();
      var bm = document.createElement("a");
      bm.className = "btn sm";
      bm.textContent = "🧩 채우기";
      bm.href = code;
      bm.title = "이 버튼을 북마크바로 끌어다 놓으세요";
      bm.addEventListener("click", function (e) {
        /* 미리보기 창에서 눌렀을 때는 클립보드를 먼저 복사하고, 이동되지 않게 한다. */
        if (box.contains(bm)) { e.preventDefault(); copyText(JSON.stringify(p), "채우기 데이터를 복사했습니다"); toast("문서에 떨어뜨리려면 이 버튼을 북마크바로 끌어다 놓으세요"); }
      });
      row.appendChild(cp); row.appendChild(bm);
      var cpCode = el("button", "btn sm", "북마클릿 코드 복사"); cpCode.type = "button";
      cpCode.addEventListener("click", function () { copyText(code, "북마클릿 코드를 복사했습니다 — 새 북마크의 주소킸에 붙여넣으세요"); });
      row.appendChild(cpCode);
      box.appendChild(row);
      var ta = el("textarea", "ag-inp ag-fill-ta");
      ta.value = JSON.stringify(p, null, 1);
      ta.rows = 8;
      box.appendChild(ta);
      box.appendChild(el("small", "ag-fill-note", "링크가 없는 글은 제출되지 않습니다(제휴 링크는 본문과 댓글 둘 다)."));
      document.body.appendChild(box);
    }

    function affChannels() {
      var on = [];
      Object.keys(refs.affCh || {}).forEach(function (k) { if (refs.affCh[k].classList.contains("on")) on.push(k); });
      return on;
    }

    async function buildAffiliate() {
      var q = String(refs.affInput && refs.affInput.value || "").trim();
      if (!q) { toast("상품 URL이나 키워드를 먼저 넣어 주세요"); if (refs.affInput) refs.affInput.focus(); return; }
      var chs = affChannels();
      if (!chs.length) { toast("채널을 하나 이상 골라 주세요"); return; }
      if (running) { toast("다른 작업이 실행 중입니다 — 끝난 뒤 눌러 주세요"); return; }
      refs.affGo.disabled = true;
      refs.affMsg.textContent = "만드는 중… (무료 엔진 · 30초~2분)";
      var chanKo = { insta: "인스타 캡션·카드", reels: "릴스 30초 대본", blog: "블로그 리뷰", sns: "X·스레드 훅", funnel: "리틀리 구매 동선" };
      var prompt = "[상품] " + clip(q, 400) +
        "\n[만들 채널] " + chs.map(function (c) { return chanKo[c]; }).join(", ") +
        "\n[요청] 위 채널에 바로 올릴 수 있는 '고전환 제휴 풀패키지'를 JSON 하나로 만든다. " +
        "구매자가 3초 안에 멈추는 첫 문장, 실제 사용 장면, 구매 전 확인할 점, 그리고 결제로 이어지는 동선을 구체적으로 쓴다. " +
        "가격·할인·재고는 확인된 값이 아니면 [확인 필요]로 남긴다. " +
        (/^https?:\/\//.test(q) ? ("상품 링크는 이 주소를 그대로 씁니다: " + q + " — 본문과 댓글 두 곳에 같은 주소를 넣습니다. ") : "") +
        "링크는 본문·댓글창 두 곳에 넣고, 댓글(comment)에는 링크와 '가격·배송은 판매처 기준' 한 줄을 포함한다.";
      var got = null, issues = [], lastErr = "";
      for (var attempt = 0; attempt < 2 && !got; attempt++) {
        var r = null;
        var sys = AFF_SYS + (issues.length ? "\n[이전 검수 지적 — 반드시 고친다] " + issues.join(" / ") : "");
        var pr = attempt ? prompt + "\n\n[이전 지적] " + issues.join(" / ") : prompt;
        var b = bridge();
        /* 순서: ① 단일 heavy 엔진(빠름) → ② askAuto(쿨다운 무시하고 다음 엔진) → ③ 슈퍼컴 앙상블(품질)
           — 무료 한도·일시 장애에서도 '주력 버튼'이 실패하지 않게 3중으로 시도한다. */
        try {
          var c = await aiCall({ system: sys, messages: [{ role: "user", content: pr }], maxTokens: 3000, timeoutMs: 55000, heavy: true, budget: 3 }, { run: null });
          r = { ok: true, text: c.text, provider: c.provider, model: c.model };
        } catch (e) { lastErr = (e && e.message) || "엔진 응답 없음"; }
        if (!r && b && typeof b.askAuto === "function") {
          try {
            var av = (typeof b.available === "function" ? b.available() : []) || [];
            var au = await b.askAuto({ id: "aff", provider: av[0] || "gemini", messages: [{ role: "user", content: pr }], system: sys, max_tokens: 2800, timeout_ms: 55000 });
            if (au && au.ok && String(au.text || "").trim()) r = { ok: true, text: au.text, provider: au.provider || av[0], model: au.model || "" };
            else lastErr = (au && au.detail) || lastErr;
          } catch (e) { lastErr = (e && e.message) || lastErr; }
        }
        if (!r && moaWanted({ task: pr }, { instruction: "" })) {
          try {
            var moa = await superCompute({ system: sys, prompt: pr, maxTokens: 3000 }, { run: null }, 3).catch(function () { return null; });
            if (moa && moa.text) r = { ok: true, text: moa.text, provider: moa.fusedBy.provider, model: moa.fusedBy.model };
          } catch (e) { lastErr = (e && e.message) || lastErr; }
        }
        if (!r || !r.ok || !String(r.text || "").trim()) {
          issues = ["엔진 응답 없음" + (lastErr ? "(" + String(lastErr).slice(0, 60) + ")" : "")];
          continue;
        }
        var j = pickJson(String(r.text));
        if (!j || !(j.insta || j.blog || j.reels)) {
          issues = ["JSON 형식 아님 — 아래 JSON 형식 하나만 출력"];
          continue;
        }
        var flat = JSON.stringify(j);
        var sec = secGate(flat, { appManage: false });
        if (!sec.ok) { issues = ["보안: " + sec.hits.slice(0, 3).join(", ")]; continue; }
        if (HYPE_RX.test(flat)) { issues = ["법적 위험 표현(보장·확정) 제거"]; continue; }
        got = { json: j, raw: String(r.text), engine: { provider: r.provider, model: r.model } };
      }
      refs.affGo.disabled = false;
      if (!got) {
        refs.affMsg.textContent = "지금은 만들지 못했습니다 — " + (issues.join(" / ") || "무료 엔진이 응답하지 않음") +
          ". 1~2분 뒤 다시 눌러 주세요(무료 한도는 시간이 지나면 풀립니다). 채널을 줄이면 더 빨리 됩니다.";
        return;
      }
      refs.affMsg.textContent = "완성 — " + engineName(got.engine.provider) + " · 채널별 복사 또는 📦 완제품";
      AFF_LAST = got;
      paintAffiliate(got, chs, q);
      var n = document.getElementById("agAff");
      if (n) { n.hidden = false; n.classList.add("on"); }
      toast("🛒 제휴 풀패키지를 만들었습니다 — 채널별로 복사하세요");
    }

    function affSection(title, text) {
      var card = el("div", "ag-aff-sec");
      var h = el("div", "ag-aff-sech");
      h.appendChild(el("b", null, title));
      var cp = el("button", "btn sm", "복사"); cp.type = "button";
      cp.addEventListener("click", function () { copyText(text, title + " 복사 완료"); });
      h.appendChild(cp);
      card.appendChild(h);
      var pre = el("pre", "ag-aff-pre", esc(text));
      card.appendChild(pre);
      return card;
    }
    function paintAffiliate(got, chs, q) {
      var j = got.json;
      /* 🔗 링크 2곳(본문 + 댓글창) — 모델이 링크를 안 주면 입력 URL → 리틀리 허브 순서로 채우고,
         댓글 문장도 우리가 만든다. 링크 없는 제휴 글은 내보내지 않는다. */
      var LINK_HUB = "https://litt.ly/moneyarchivelab";
      var link = /^https?:\/\//.test(String(j.link || "")) ? String(j.link).trim()
               : (/^https?:\/\//.test(String(q || "")) ? String(q).trim() : LINK_HUB);
      var comment = String(j.comment || "").trim();
      if (!comment || comment.indexOf(link) < 0) {
        comment = "🔗 구입·자세히 보기: " + link + "\n가격·배송은 판매처 화면 기준입니다.\n" +
          "이 글은 쿠팡파트너스·동종 제휴 링크를 포함하며, 구매 시 일정액의 수수료를 받을 수 있습니다.";
      }
      refs.affBody.replaceChildren();
      var top = el("div", "ag-aff-sec");
      var th = el("div", "ag-aff-sech");
      th.appendChild(el("b", null, "🛒 " + (j.product || q)));
      top.appendChild(th);
      top.appendChild(el("div", "ag-aff-meta",
        "구매자: " + esc(j.audience || "[확인 필요]") + " · 각도: " + esc(j.angle || "") +
        " · 엔진: " + esc(engineName(got.engine.provider))));
      var fillBtn = el("button", "btn sm primary", "🧩 원클릭 채우기 (북마클릿)");
      fillBtn.type = "button";
      fillBtn.addEventListener("click", function () {
        openAutofill(affPayload(j, q));
        toast("채우기 데이터를 클립보드에 복사했습니다");
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(JSON.stringify(affPayload(j, q)));
        } catch (e) {}
      });
      top.appendChild(fillBtn);
      refs.affBody.appendChild(top);
      var DIS = "이 글은 쿠팡파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.";
      var LINK_NOTE = (link === LINK_HUB && /확인 필요/.test(String(j.link || "")))
        ? "\n(상품 전용 단축 링크는 [확인 필요] — 지금은 리틀리 허브로 연결합니다. 파트너스에서 링크를 발급받으면 이 주소만 바꿉니다.)"
        : "";
      refs.affBody.appendChild(affSection("🔗 본문 + 댓글창 링크 (클릭 작동) — 필수",
        "본문에 넣는 링크:\n" + link + "\n\n댓글창(첫 댓글·고정 댓글)에 붙이는 문장:\n" + comment + "\n\n" + DIS + LINK_NOTE));
      if (chs.indexOf("insta") >= 0 && j.insta) {
        var cap = String(j.insta.caption || "");
        var tags = (j.insta.hashtags || []).join(" ");
        refs.affBody.appendChild(affSection("📸 인스타 캡션", cap + (tags ? "\n\n" + tags : "") +
          "\n\n🔗 " + link + "\n\n" + DIS));
        refs.affBody.appendChild(affSection("📸 카드 문구(1080×1350)", (j.insta.card_lines || []).join("\n")));
        refs.affBody.appendChild(affSection("💬 인스타 첫 댓글(링크 포함)", comment));
      }
      if (chs.indexOf("reels") >= 0 && j.reels) {
        var lines = ["[훅 0-3초] " + (j.reels.hook || "")];
        (j.reels.scenes || []).forEach(function (sc) {
          lines.push("[" + (sc.t || "") + "] 나레이션: " + (sc.say || "") + "\n          자막: " + (sc.sub || ""));
        });
        lines.push("[CTA] " + (j.reels.cta || ""));
        lines.push("", "🔗 본문·설명란 링크: " + link, "💬 고정 댓글: " + comment, "", DIS);
        refs.affBody.appendChild(affSection("🎬 릴스 30초 대본", lines.join("\n")));
      }
      if (chs.indexOf("blog") >= 0 && j.blog) {
        refs.affBody.appendChild(affSection("📝 블로그 — " + (j.blog.title || ""),
          String(j.blog.body || "") + "\n\n🔗 구입 링크: " + link + "\n\n" + DIS));
      }
      if (chs.indexOf("sns") >= 0 && (j.sns || j.threads)) {
        var s = j.sns || {};
        var xs = (s.x || []).map(function (x, i) { return (i + 1) + ". " + x; }).join("\n");
        var th = (s.threads || []).map(function (x, i) { return (i + 1) + ". " + x; }).join("\n");
        refs.affBody.appendChild(affSection("🐦 X 훅 5개", xs + (th ? "\n\n[스레드]\n" + th : "") +
          "\n\n🔗 링크는 첫 답글·첫 댓글에: " + link));
      }
      if (chs.indexOf("funnel") >= 0) {
        var f = j.funnel || {};
        var ft = (f.steps || []).join("\n") + (f.utm ? "\n\n[UTM] " + f.utm : "") +
          "\n\n🔗 본문 링크: " + link + "\n💬 댓글 링크: " + link;
        refs.affBody.appendChild(affSection("🔗 리틀리 구매 동선", ft));
      }
      refs.affBody.appendChild(affSection("⚖️ 공정위 고지 · 준수", DIS + "\n" + (j.compliance || []).map(function (x) { return "· " + x; }).join("\n")));
    }

    /* 무료 엔진 한도(429)로 지금 만들 수 없을 때도 **형식·화면을 확인**할 수 있는 예시.
       실제 발행에는 쓰지 않는다 — 문구는 예시이며 상품 정보는 [확인 필요]로 둔다. */
    function affSample() {
      var j = {
        product: "무선 미니 가습기 (예시)", audience: "사무실·원룸에서 건조함을 느끼는 직장인", angle: "콘센트 없이 책상 위에서 조용히",
        link: "https://litt.ly/moneyarchivelab",
        comment: "🔗 구입·자세히 보기: https://litt.ly/moneyarchivelab\n가격·배송은 판매처 화면 기준입니다.\n이 글은 쿠팡파트너스·동종 제휴 링크를 포함하며, 구매 시 일정액의 수수료를 받을 수 있습니다.",
        insta: {
          caption: "겨울 사무실, 코가 건조해서 집중이 안 될 때\n책상 위에 올려두는 작은 가습기 하나로 바뀝니다.\n소리·물통·청소 난이도까지 확인하고 고르세요.\n\n[확인 필요: 가격·배터리 시간·물통 용량]",
          hashtags: ["#사무실가습기", "#미니가습기", "#원룸살림", "#건조한겨울", "#책상위템", "#직장인살림", "#가습기추천", "#쿠팡파트너스"],
          card_lines: ["건조한 사무실 책상 위", "콘센트 없이, 소리 없이", "물통·소음·청소 3가지만 확인", "가격은 판매처 화면에서"]
        },
        reels: {
          hook: "사무실에서 코가 건조해 집중이 안 된다면",
          scenes: [
            { t: "0-3s", say: "책상 위가 건조하면 집중이 먼저 무너집니다.", sub: "건조 = 집중력 -" },
            { t: "3-15s", say: "물통 용량, 소리, 청소 난이도 — 이 세 가지만 보세요.", sub: "체크 3가지" },
            { t: "15-30s", say: "가격과 배터리는 판매처 화면에서 확인하고 고르세요.", sub: "가격은 판매처 확인" }
          ],
          cta: "프로필 링크에서 3가지 체크리스트를 보고 고르세요"
        },
        blog: {
          title: "사무실 미니 가습기, 사기 전에 3가지만 확인하세요",
          body: "건조한 사무실에서 가습기를 고를 때 가장 먼저 보는 것은 크기가 아니라 물통입니다. 물통이 작으면 하루에 두세 번 물을 채워야 하고, 그 반복이 결국 안 쓰게 만듭니다.\n\n두 번째는 소리입니다. 무소음이라고 적혀 있어도 물이 끓는 소리나 모터 소리가 있는 제품이 있습니다. 후기에서 '사무실에서 쓸 정도'라는 말을 찾아보세요.\n\n세 번째는 청소입니다. 입구가 좁으면 손이 들어가지 않아 곰팡이가 생깁니다. 넓게 열리는 제품이 오래 씁니다.\n\n장점: 콘센트 없이 쓸 수 있는 제품은 자리 이동이 자유롭습니다. 단점: 배터리형은 물통이 작고, 하루 종일 쓰기엔 부족할 수 있습니다. 이런 사람에게 맞습니다 — 하루 4~6시간 책상에서 일하고, 물을 자주 채울 수 있는 분. 구매 전 확인: 물통 용량(L), 사용 시간, 소음(dB), 세척 입구, [확인 필요: 가격·재고]."
        },
        sns: { x: ["건조한 사무실, 가습기보다 물통 크기가 먼저입니다.", "무소음 광고보다 후기 한 줄이 정확합니다.", "입구 좁은 가습기는 3주 뒤 곰팡이입니다.", "배터리형은 편하지만 물통이 작습니다.", "가격은 판매처 화면이 우선입니다."],
               threads: ["사무실 가습기 3가지 체크: 물통·소음·청소", "배터리형의 진실: 편하지만 하루 종일은 어렵습니다", "후기에서 찾을 말: '사무실에서 쓸 정도'"] },
        funnel: { steps: ["1. 인스타 카드에서 3가지 체크리스트 보여주기", "2. 프로필 링크(리틀리)에서 비교표 열기", "3. 판매처 화면에서 가격·재고 확인 후 구매", "4. 7일 뒤 사용 후기 한 줄 남기기"], utm: "utm_source=instagram&utm_medium=social&utm_campaign=humidifier" },
        compliance: ["표시광고법 준수", "허위 후기 금지", "가격·재고는 판매처 화면 우선"],
        disclosure: "이 글은 쿠팡파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
      };
      return j;
    }
    function openAffSample() {
      AFF_LAST = { json: affSample(), raw: "", engine: { provider: "sample", model: "예시" } };
      paintAffiliate(AFF_LAST, ["insta", "reels", "blog", "sns", "funnel"], "무선 미니 가습기 (예시)");
      var n = document.getElementById("agAff");
      if (n) { n.hidden = false; n.classList.add("on"); }
      toast("예시 패키지입니다 — 형식 확인용(실제 발행 문구는 새로 생성하세요)");
    }

    function affToRun() {
      if (!AFF_LAST) return null;
      var j = AFF_LAST.json;
      var res = [];
      if (j.insta) res.push({ title: "인스타 캡션·카드", text: (j.insta.caption || "") + "\n\n" + (j.insta.hashtags || []).join(" ") + "\n\n" + (j.insta.card_lines || []).join("\n"), score: 88, engine: AFF_LAST.engine });
      if (j.reels) res.push({ title: "릴스 30초 대본", text: JSON.stringify(j.reels, null, 1).replace(/[{}"]/g, "").replace(/,/g, "\n"), score: 88, engine: AFF_LAST.engine });
      if (j.blog) res.push({ title: "블로그 리뷰", text: (j.blog.title || "") + "\n\n" + (j.blog.body || ""), score: 90, engine: AFF_LAST.engine });
      if (j.sns) res.push({ title: "X·스레드 훅", text: (j.sns.x || []).concat(j.sns.threads || []).join("\n"), score: 86, engine: AFF_LAST.engine });
      if (j.funnel) res.push({ title: "구매 동선·공정위 고지", text: (j.funnel.steps || []).join("\n") + "\n\n" + (j.disclosure || ""), score: 86, engine: AFF_LAST.engine });
      var affLink = /^https?:\/\//.test(String((j && j.link) || "")) ? String(j.link) : "https://litt.ly/moneyarchivelab";
      res.push({ title: "본문 + 댓글창 링크(클릭 작동)", text: "본문: " + affLink + "\n댓글창: " + affLink + "\n\n" + String((j && j.comment) || "🔗 구입·자세히 보기: " + affLink), score: 90, engine: AFF_LAST.engine });
      return {
        task: "쿠팡·제휴 풀패키지 — " + (j.product || ""), understanding: { goal: "제휴 고전환 풀패키지", deliverable: "채널별 발행 세트" },
        results: res, summary: { done: res.length, steps: res.length, engines: [engineName(AFF_LAST.engine.provider)], score: 88 },
        audit: { ok: true, hits: [] }
      };
    }

    /* ⚙️ 자가 업글 화면 — 엔진 순위·성과·기준·최근 기록 */
    function paintSu(diag) {
      if (!refs.suBody) return;
      var d = SU.all();
      var st = SU.settings();
      refs.suMeta.textContent = " · 기준 " + GATE_SCORE + "점 · 기록 " + (d.log || []).length + "건";
      refs.suBody.replaceChildren();
      var head = el("div", "ag-su-row ag-su-head");
      ["엔진", "점수", "성공", "평균", "품질"].forEach(function (t) { head.appendChild(el("span", "h", t)); });
      refs.suBody.appendChild(head);
      var per = {};
      Object.keys(d.engines || {}).forEach(function (k) {
        var p = k.split("|")[0], r = d.engines[k];
        var o = per[p] || (per[p] = { calls: 0, ok: 0, ms: 0, sn: 0, ss: 0 });
        o.calls += r.calls; o.ok += r.ok; o.ms += r.ms; o.sn += r.scoreN; o.ss += r.scoreSum;
      });
      var provs = Object.keys(per);
      if (!provs.length) {
        refs.suBody.appendChild(el("div", "ag-su-empty", "아직 엔진 기록이 없습니다 — 작업을 한 번 실행하면 자동으로 쌓입니다."));
      }
      provs.sort(function (a, b) { return SU.engineScore(b) - SU.engineScore(a); }).forEach(function (p) {
        var o = per[p];
        var row = el("div", "ag-su-row");
        row.appendChild(el("span", "n", engineName(p)));
        row.appendChild(el("span", "s", String(SU.engineScore(p))));
        row.appendChild(el("span", "", Math.round(100 * o.ok / Math.max(1, o.calls)) + "%"));
        row.appendChild(el("span", "", o.ok ? (o.ms / Math.max(1, o.calls) / 1000).toFixed(1) + "초" : "—"));
        row.appendChild(el("span", "", o.sn ? Math.round(o.ss / o.sn) + "점" : "—"));
        refs.suBody.appendChild(row);
      });
      if (diag) {
        refs.suBody.appendChild(el("div", "ag-su-sec", "진단"));
        if (!diag.findings.length && !diag.changes.length) refs.suBody.appendChild(el("div", "ag-su-empty", "지금은 바꿀 것이 없습니다(표본이 쌓이면 자동으로 판단합니다)."));
        diag.findings.slice(0, 4).forEach(function (f) { refs.suBody.appendChild(el("div", "ag-su-find", "· " + f.note)); });
        diag.changes.forEach(function (c) { refs.suBody.appendChild(el("div", "ag-su-change", "→ " + c.key + " " + c.from + " → " + c.to + " · " + c.why)); });
      }
      var logs = (d.log || []).slice(0, 3);
      if (logs.length) {
        refs.suBody.appendChild(el("div", "ag-su-sec", "자가 업글 기록"));
        logs.forEach(function (l) {
          var t = new Date(l.at);
          refs.suBody.appendChild(el("div", "ag-su-log",
            (l.kind === "auto" ? "자동" : "수동") + " · " + (isNaN(t.getTime()) ? "" : (pad2(t.getMonth() + 1) + "/" + pad2(t.getDate()) + " " + hhmm(t))) +
            " — " + (l.why || "") + "  (기준 " + l.before.gateScore + "→" + l.after.gateScore + ")"));
        });
      }
    }
    function showCard(run) {
      if (!built) build();
      var m = (run && run.export && run.export.model) || cardModel(run || lastRun, lastText);
      drawCard(refs.canvas, m);
      var n = document.getElementById("agPng");
      if (!n) return;
      n.hidden = false; n.classList.add("on");
      toast("1080×1350 카드를 만들었습니다 — 🖼️ PNG 저장");
    }
    function downloadPNG(cnv) {
      if (!cnv) return;
      var d = new Date();
      var name = "캡틴AI-카드-" + ymd(d).replace(/-/g, "") + "-" + hhmm(d).replace(":", "") + ".png";
      try {
        cnv.toBlob(function (b) {
          if (!b) { toast("PNG를 만들지 못했습니다 — 다시 시도해 주세요"); return; }
          var a = document.createElement("a");
          a.href = URL.createObjectURL(b);
          a.download = name;
          document.body.appendChild(a); a.click();
          setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 900);
          toast("🖼️ PNG 카드(1080×1350)를 저장했습니다");
        }, "image/png");
      } catch (e) { toast("이 브라우저에서는 PNG 저장을 지원하지 않습니다"); }
    }

    /* ══════════ V3 · 완제품 패키지 (HTML · DOCX · MD · 인쇄PDF) + 자체 검수 ══════════
       대표 지시(2026-12-13): "사업계획서·제안서·리포트 요청 시 바로 다운로드 가능한 완제품을
       만들고, 화면 렌더링을 스스로 검증해라." → 외부 라이브러리 0개로 만든다(0원·오프라인).
       · DOCX: 표준 zip+xml 을 직접 조립(ZIP store + CRC32, 20KB 남짓)
       · HTML: A4 @page 인쇄용(한글 폰트 스택, 표·섹션·푸터)
       · MD  : 원본 마크다운
       · PDF : 브라우저 인쇄(🖨)로 저장 — 외부 PDF 라이브러리를 쓰지 않는다
       · 검수: 파일 시그니처·XML 유효성·본문 길이·섹션 수·금칙어·개인정보 0건을 스스로 확인  */

    var PKG = { ok: false, files: [], checks: [], at: 0 };

    function crc32Table() {
      if (crc32Table.t) return crc32Table.t;
      var t = new Uint32Array(256);
      for (var n = 0; n < 256; n++) {
        var c = n;
        for (var k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
        t[n] = c >>> 0;
      }
      crc32Table.t = t;
      return t;
    }
    function crc32(u8) {
      var t = crc32Table(), c = 0xFFFFFFFF;
      for (var i = 0; i < u8.length; i++) c = t[(c ^ u8[i]) & 0xFF] ^ (c >>> 8);
      return (c ^ 0xFFFFFFFF) >>> 0;
    }
    function utf8(str) { return new TextEncoder().encode(String(str)); }
    function zipStore(files) {
      /* files: [{name, data:Uint8Array}] — 압축 없이(store) 담는다. DOCX 는 이 정도면 충분하다. */
      var chunks = [], central = [], offset = 0;
      var enc = new TextEncoder();
      function u16(n) { return [n & 255, (n >>> 8) & 255]; }
      function u32(n) { return [n & 255, (n >>> 8) & 255, (n >>> 16) & 255, (n >>> 24) & 255]; }
      var now = new Date();
      var dosTime = (now.getHours() << 11) | (now.getMinutes() << 5) | Math.floor(now.getSeconds() / 2);
      var dosDate = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
      files.forEach(function (f) {
        var name = enc.encode(f.name), data = f.data, crc = crc32(data);
        var local = [].concat([0x50, 0x4B, 0x03, 0x04], u16(20), u16(0x0800), u16(0),
          u16(dosTime), u16(dosDate), u32(crc), u32(data.length), u32(data.length),
          u16(name.length), u16(0));
        chunks.push(new Uint8Array(local), name, data);
        central.push({ n: name, crc: crc, len: data.length, off: offset,
          t: dosTime, d: dosDate });
        offset += local.length + name.length + data.length;
      });
      var cdStart = offset, cdLen = 0;
      central.forEach(function (c) {
        var h = [].concat([0x50, 0x4B, 0x01, 0x02], u16(20), u16(20), u16(0x0800), u16(0),
          u16(c.t), u16(c.d), u32(c.crc), u32(c.len), u32(c.len),
          u16(c.n.length), u16(0), u16(0), u16(0), u16(0), u32(0), u32(c.off));
        chunks.push(new Uint8Array(h), c.n);
        cdLen += h.length + c.n.length;
      });
      var end = [].concat([0x50, 0x4B, 0x05, 0x06], u16(0), u16(0), u16(files.length), u16(files.length),
        u32(cdLen), u32(cdStart), u16(0));
      chunks.push(new Uint8Array(end));
      var total = chunks.reduce(function (n, c) { return n + c.length; }, 0);
      var out = new Uint8Array(total), p = 0;
      chunks.forEach(function (c) { out.set(c, p); p += c.length; });
      return out;
    }
    function xmlEsc(s) {
      return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
        return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
      }).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, "");
    }

    function pkgSections(run) {
      var m = reportModel(run || lastRun, lastText);
      return m;
    }
    function modelToMd(m) {
      var out = ["# " + m.title, "", "- 작성일: " + m.meta[0].v, "- 산출물: " + m.meta[1].v,
        "- 진행: " + m.meta[2].v, "- 품질: " + m.meta[3].v, "", "## 목차", ""];
      m.sections.forEach(function (s, i) { out.push((i + 1) + ". " + s.title); });
      out.push("");
      m.sections.forEach(function (s, i) {
        out.push("## " + (i + 1) + ". " + s.title, "", s.text, "");
      });
      out.push("---", "© 2026 MoneyArchiveLab · " + m.rights.slice(0, 120));
      return out.join("\n");
    }
    function modelToHtml(m) {
      var secs = m.sections.map(function (s, i) {
        return '<section><h2><span class="n">' + (i + 1) + "</span>" + xmlEsc(s.title) + "</h2>" +
          '<div class="tx">' + xmlEsc(s.text).replace(/\n/g, "<br>") + "</div></section>";
      }).join("");
      var meta = m.meta.map(function (r) { return "<tr><th>" + xmlEsc(r.k) + "</th><td>" + xmlEsc(r.v) + "</td></tr>"; }).join("");
      return '<!doctype html><html lang="ko"><head><meta charset="utf-8">' +
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>' + xmlEsc(m.title) + '</title>' +
        '<style>@page{size:A4;margin:16mm 15mm}*{box-sizing:border-box}' +
        'body{margin:0;background:#f3f4f8;color:#12172b;font-family:"NanumGothic","Malgun Gothic","Apple SD Gothic Neo",sans-serif;line-height:1.7}' +
        '.page{max-width:820px;margin:0 auto;background:#fff;padding:48px 52px 64px}' +
        '.eye{font-size:11px;letter-spacing:.18em;color:#a8802a}h1{font-size:26px;margin:8px 0 6px}' +
        '.sub{color:#5a6178;font-size:12px;margin-bottom:18px}' +
        'table.meta{width:100%;border-collapse:collapse;font-size:12px;margin-bottom:20px}' +
        'table.meta th{width:92px;text-align:left;color:#5a6178;font-weight:400;padding:5px 8px;border-bottom:1px solid #e3e6ef}' +
        'table.meta td{padding:5px 8px;border-bottom:1px solid #e3e6ef}' +
        'h2{font-size:16px;margin:26px 0 8px;padding-top:10px;border-top:2px solid #12172b}' +
        'h2 .n{display:inline-block;min-width:24px;color:#a8802a}.tx{font-size:13px}.tx br{margin-bottom:2px}' +
        'footer{margin-top:36px;padding-top:12px;border-top:1px solid #e3e6ef;color:#5a6178;font-size:11px}' +
        '@media print{body{background:#fff}.page{max-width:none;padding:0}h2{break-after:avoid}}</style></head><body><div class="page">' +
        '<div class="eye">CAPTAIN AI · REPORT</div><h1>' + xmlEsc(m.title) + '</h1>' +
        '<div class="sub">' + xmlEsc(m.task) + " · " + m.sections.length + "개 섹션 · 품질 " + m.score + "/100</div>" +
        '<table class="meta">' + meta + "</table>" + secs +
        "<footer>© 2026 MoneyArchiveLab · v" + xmlEsc(m.ver) + " · " + xmlEsc(m.rights.slice(0, 80)) + "</footer>" +
        "</div></body></html>";
    }
    function modelToDocx(m) {
      function p(text, opts) {
        opts = opts || {};
        var rpr = "<w:rPr>" + (opts.bold ? "<w:b/>" : "") + '<w:sz w:val="' + (opts.size || 20) + '"/>' +
          (opts.color ? '<w:color w:val="' + opts.color + '"/>' : "") + "</w:rPr>";
        return "<w:p><w:r>" + rpr + '<w:t xml:space="preserve">' + xmlEsc(String(text).slice(0, 5000)) + "</w:t></w:r></w:p>";
      }
      var body = [];
      body.push(p("CAPTAIN AI · REPORT", { bold: true, size: 16, color: "A8802A" }));
      body.push(p(m.title, { bold: true, size: 34 }));
      if (m.task) body.push(p(m.task, { size: 17, color: "5A6178" }));
      m.meta.forEach(function (r) { body.push(p(r.k + ": " + r.v, { size: 16 })); });
      m.sections.forEach(function (s, i) {
        body.push(p((i + 1) + ". " + s.title, { bold: true, size: 24 }));
        String(s.text).split("\n").forEach(function (line) {
          if (line.trim()) body.push(p(line.trim(), { size: 18 }));
        });
      });
      body.push(p("© 2026 MoneyArchiveLab · " + m.rights.slice(0, 120), { size: 14, color: "5A6178" }));
      var doc = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' +
        body.join("") +
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/></w:sectPr>' +
        "</w:body></w:document>";
      var ct = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
        '<Default Extension="xml" ContentType="application/xml"/>' +
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>';
      var rels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>';
      return zipStore([
        { name: "[Content_Types].xml", data: utf8(ct) },
        { name: "_rels/.rels", data: utf8(rels) },
        { name: "word/document.xml", data: utf8(doc) }
      ]);
    }
    function downloadBytes(name, bytes, mime) {
      var blob = new Blob([bytes], { type: mime || "application/octet-stream" });
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = name;
      document.body.appendChild(a); a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 900);
      return blob.size;
    }
    /* 자체 검수 — 만든 파일이 '실제로 열리는 파일'인지 시그니처·구조로 확인한다. */
    function verifyPkg(m, files) {
      var checks = [];
      function add(name, ok, note) { checks.push({ name: name, ok: !!ok, note: note || "" }); }
      var byKind = {};
      files.forEach(function (f) { byKind[f.kind] = f; });
      add("섹션 수", m.sections.length >= 1, m.sections.length + "개");
      add("본문 분량", m.sections.reduce(function (n, s) { return n + String(s.text).replace(/\s/g, "").length; }, 0) >= 400,
        m.sections.reduce(function (n, s) { return n + String(s.text).replace(/\s/g, "").length; }, 0) + "자");
      var all = files.map(function (f) { return f.text || ""; }).join("\n");
      add("보안 게이트", secGate(byKind["md"] ? byKind["md"].text : all, { appManage: true }).ok, "비밀키·개인정보 0건");
      if (byKind["docx"]) {
        var d = byKind["docx"].bytes;
        var sig = d[0] === 0x50 && d[1] === 0x4B;
        var hasDoc = byKind["docx"].text.indexOf("word/document.xml") >= 0;
        add("DOCX 시그니처", sig, sig ? "PK zip" : "zip 아님");
        add("DOCX 구조", hasDoc, hasDoc ? "word/document.xml 포함" : "본문 파트 없음");
      }
      if (byKind["html"]) {
        var h = byKind["html"].text;
        add("HTML 구조", /<title>/.test(h) && /<\/html>\s*$/.test(h.trim()), "title·닫힘 태그");
        add("HTML 인쇄 스타일", /@page/.test(h), "A4 @page");
      }
      if (byKind["md"]) add("MD 구조", /^#\s/m.test(byKind["md"].text) && byKind["md"].text.length > 200, "제목·본문");
      return checks;
    }
    /* 공개 파일에 개인정보를 실어 내보내지 않는다 — 이름·메일·전화·계좌는 '창작자'와 자리표시자로. */
    function scrubModel(m) {
      function sc(t) {
        return String(t == null ? "" : t)
          .replace(/장평세|김하늘/g, "창작자")
          .replace(/[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}/g, "[메일]")
          .replace(/\b01[016789][-\s]?\d{3,4}[-\s]?\d{4}\b/g, "[연락처]")
          .replace(/\b\d{2,6}-\d{2,6}-\d{4,8}\b/g, "[계좌]");
      }
      m.title = sc(m.title); m.task = sc(m.task); m.rights = sc(m.rights);
      (m.meta || []).forEach(function (r) { r.v = sc(r.v); });
      (m.sections || []).forEach(function (sec) { sec.title = sc(sec.title); sec.text = sc(sec.text); });
      return m;
    }
    function buildPackage(run) {
      var m = scrubModel(pkgSections(run));
      var stamp = ymd(new Date()).replace(/-/g, "") + "-" + hhmm(new Date()).replace(":", "");
      var md = modelToMd(m), html = modelToHtml(m), docx = modelToDocx(m);
      var files = [
        { kind: "md", label: "Markdown (.md)", name: "캡틴AI-보고서-" + stamp + ".md", text: md, bytes: utf8(md), mime: "text/markdown;charset=utf-8" },
        { kind: "html", label: "HTML (A4 인쇄용)", name: "캡틴AI-보고서-" + stamp + ".html", text: html, bytes: utf8(html), mime: "text/html;charset=utf-8" },
        { kind: "docx", label: "Word (.docx)", name: "캡틴AI-보고서-" + stamp + ".docx", text: "word/document.xml", bytes: docx, mime: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" }
      ];
      PKG = { ok: false, model: m, files: files, checks: verifyPkg(m, files), at: Date.now() };
      PKG.ok = PKG.checks.every(function (c) { return c.ok; });
      return PKG;
    }
    function paintPackage() {
      if (!refs.packList) return;
      refs.packList.replaceChildren();
      var sum = el("div", "ag-pack-sum");
      sum.className = "ag-pack-sum " + (PKG.ok ? "ok" : "warn");
      sum.textContent = (PKG.ok ? "✅ 완제품 3종 자체 검수 통과" : "⚠️ 일부 검수 미달 — 아래 항목 확인") +
        " · " + PKG.checks.filter(function (c) { return c.ok; }).length + "/" + PKG.checks.length;
      refs.packList.appendChild(sum);
      PKG.files.forEach(function (f) {
        var row = el("div", "ag-pack-row");
        row.appendChild(el("b", null, f.label));
        row.appendChild(el("em", null, Math.round(f.bytes.length / 1024) + "KB · " + f.name));
        var b = el("button", "btn primary sm", "⬇ 내려받기");
        b.type = "button";
        b.addEventListener("click", function () {
          downloadBytes(f.name, f.bytes, f.mime);
          toast(f.label + " 파일을 저장했습니다");
        });
        row.appendChild(b);
        refs.packList.appendChild(row);
      });
      var printRow = el("div", "ag-pack-row");
      printRow.appendChild(el("b", null, "PDF"));
      printRow.appendChild(el("em", null, "🖨 인쇄 창에서 'PDF로 저장' — 외부 라이브러리 0원"));
      var pb = el("button", "btn sm", "🖨 PDF 열기");
      pb.type = "button";
      pb.addEventListener("click", function () { hideOverlay("agPack"); showReport(lastRun); });
      printRow.appendChild(pb);
      refs.packList.appendChild(printRow);
      var list = el("div", "ag-pack-checks");
      PKG.checks.forEach(function (c) {
        var li = el("div", "ag-pack-chk " + (c.ok ? "ok" : "bad"));
        li.textContent = (c.ok ? "✅ " : "⛔ ") + c.name + (c.note ? " — " + c.note : "");
        list.appendChild(li);
      });
      refs.packList.appendChild(list);
    }
    function openPackage(run) {
      if (!built) build();
      buildPackage(run || lastRun);
      paintPackage();
      var n = document.getElementById("agPack");
      if (!n) return;
      n.hidden = false; n.classList.add("on");
      toast("완제품 3종을 만들고 검수했습니다");
    }

    /* ══════════ V2 · GitHub 쓰기(관리자 + PAT + 승인 게이트) ══════════ */
    function paintGh() {
      if (!refs.ghMode) return;
      var issue = refs.ghMode.value === "issue";
      refs.ghPath.hidden = issue;
      refs.ghTitle.hidden = !issue;
      refs.ghState.textContent = ghReady() ? "🛡️ 승인 게이트 필수 · PAT 연결됨" : "🛡️ 승인 게이트 필수 · PAT 미연결";
    }
    function ghPreset() {
      var mode = refs.ghMode.value === "issue" ? "issue" : "file";
      var g = {
        repo: refs.ghRepo.value.trim(), mode: mode,
        path: mode === "file" ? refs.ghPath.value.trim() : "",
        message: refs.ghMsg.value.trim(),
        title: mode === "issue" ? refs.ghTitle.value.trim() : "",
        content: refs.ghBody.value
      };
      if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(g.repo)) return { err: "저장소를 소유자/저장소 형식으로 적어 주세요" };
      if (mode === "file" && !g.path) return { err: "저장할 파일 경로를 적어 주세요" };
      if (!String(g.content).trim()) return { err: "올릴 내용을 적어 주세요" };
      if (mode === "issue" && !g.title) g.title = clip(plain(g.content.split("\n")[0]), 80);
      if (!g.message) g.message = mode === "issue" ? "chore: 캡틴 AI 이슈" : "docs: 캡틴 AI 보고서";
      var instr = "repo: " + g.repo + ", " + (mode === "issue" ? "issue" : "path: " + g.path) + ", message: " + g.message;
      return {
        under: {
          goal: "GitHub " + (mode === "issue" ? "이슈 생성" : "파일 커밋") + " — " + g.repo + (g.path ? " / " + g.path : ""),
          deliverable: mode === "issue" ? "GitHub 이슈 주소" : "GitHub 커밋 주소",
          constraints: ["관리자 모드 + 이번 탭 PAT", "승인 게이트 필수", "비밀값 0건", "비용 0원"],
          risks: ["GitHub 저장소에 실제로 기록됩니다"],
          needsApproval: true, approvalReasons: ["GitHub 원격 쓰기"], keywords: ["github", "commit"], fallback: false
        },
        plan: { steps: [{
          idx: 0, title: mode === "issue" ? "GitHub 이슈 생성" : "GitHub 파일 커밋",
          adapter: "github.write", instruction: instr, output: "커밋·이슈 주소",
          approval: true, risks: ["GitHub 저장소에 실제로 기록됩니다"], gh: g
        }] }
      };
    }

    function copyText(text, done) {
      var ok = function () { toast(done); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(ok, function () { legacyCopy(text, ok); });
      } else legacyCopy(text, ok);
    }
    function legacyCopy(text, done) {
      try {
        var ta = document.createElement("textarea");
        ta.value = text; ta.style.position = "fixed"; ta.style.top = "-1000px";
        document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); done();
      } catch (e) { toast("복사하지 못했습니다 — 길게 눌러 선택해 주세요"); }
    }
    function clearAll() {
      if (running) { toast("실행 중에는 지울 수 없습니다"); return; }
      resetView();
      lastText = ""; lastRun = null; lastSum = null;
      try { localStorage.removeItem(K.last); } catch (e) {}
      toast("지금 화면의 로그와 결과를 지웠습니다(히스토리는 남아 있습니다)");
    }

    /* 지난 실행 저장·복원 + 히스토리 */
    function record(run, text, sum, mode) {
      return {
        id: "h" + run.started.toString(36),
        at: run.started, mode: mode || "task",
        task: clip(run.task, 240),
        log: run.log.slice(-80).map(function (e) { return { t: e.t, phase: e.phase, msg: clip(e.msg, 200), meta: clip(e.meta, 80), status: e.status }; }),
        und: run.understanding,
        plan: run.plan ? { steps: run.plan.steps.map(function (s) { return { title: s.title, adapter: s.adapter, instruction: clip(s.instruction, 130), output: s.output || "", approval: !!s.approval, skipped: !!s.skipped }; }) } : null,
        text: clip(text, 12000), sum: sum, score: run.score || 0
      };
    }
    function saveLast(run, text, sum, mode) {
      lastText = text;
      var rec = record(run, text, sum, mode);
      histSave(rec);
      lsSet(K.last, rec);
      renderHist();
      return rec;
    }
    function loadRecord(rec) {
      if (!rec) return toast("불러올 기록이 없습니다");
      resetView();
      lastRun = { started: rec.at, task: rec.task || "", understanding: rec.und || null };
      lastText = rec.text || "";
      lastMode = rec.mode || "task";
      refs.input.value = rec.task || "";
      document.getElementById("agLogCard").hidden = false;
      (rec.log || []).forEach(function (e) { refs.rows.appendChild(row(e)); });
      if (rec.und) under(rec.und);
      if (rec.plan && rec.plan.steps) { plan(rec.plan); document.getElementById("agPlanCard").hidden = false; }
      if (rec.text) output(rec.text, rec.sum || { steps: 0, done: 0, skipped: 0, score: rec.score || 0, repairs: 0, engines: [], ms: 0 }, true);
      setProgress(100);
      refs.dots.forEach(function (d) { d.classList.add("done"); });
      log({ t: Date.now(), phase: 0, msg: "히스토리(" + hhmmss(rec.at) + ")를 불러왔습니다. 그대로 다시 돌리려면 실행을 누르세요.", meta: rec.mode === "nighthawk" ? "관제" : "일반", status: "" });
    }
    function restore() {
      var last = histList()[0] || lsGet(K.last, null);
      if (!last || !last.at) return;
      loadRecord(last);
    }
    var lastMode = "task";
    function renderHist() {
      var card = document.getElementById("agHistCard");
      if (!card) return;
      var list = histList();
      refs.histList.replaceChildren();
      card.hidden = !list.length;
      refs.histCount.textContent = list.length ? list.length + "건 · 최근 " + hhmmss(list[0].at) : "";
      list.forEach(function (rec) {
        var rowEl = el("div", "ag-hrow");
        var t = el("div", "ag-ht");
        t.appendChild(el("b", null, (rec.mode === "nighthawk" ? "🛰 " : "") + clip(rec.task || "", 60)));
        t.appendChild(el("span", null, hhmmss(rec.at) + " · " + (rec.sum && rec.sum.done ? rec.sum.done + "/" + rec.sum.steps + "단계" : "기록") + " · " + (rec.score || 0) + "점"));
        rowEl.appendChild(t);
        var a = el("button", "btn sm", "다시 보기"); a.type = "button";
        a.addEventListener("click", function () { if (running) return toast("실행 중에는 불러올 수 없습니다"); loadRecord(rec); });
        var b = el("button", "btn sm", "재실행"); b.type = "button";
        b.addEventListener("click", function () {
          if (running) return toast("실행 중입니다");
          refs.input.value = rec.task || "";
          start(rec.mode === "nighthawk" ? "nighthawk" : null);
        });
        var x = el("button", "ag-hx", "✕"); x.type = "button";
        x.setAttribute("aria-label", "이 기록 지우기");
        x.addEventListener("click", function () { histDrop(rec.id); renderHist(); });
        var acts = el("div", "ag-ha");
        acts.appendChild(a); acts.appendChild(b); acts.appendChild(x);
        rowEl.appendChild(acts);
        refs.histList.appendChild(rowEl);
      });
    }

    /* PAT 연결(관리자 모드) */
    function paintPat() {
      var p = patGet();
      refs.patState.textContent = p ? "연결됨 · 끝 " + p.slice(-4) : "미연결";
      refs.patDel.hidden = !p;
      paintGh();
    }
    async function patConnect() {
      var v = refs.patInput.value.trim();
      if (!v) { refs.patInput.focus(); return; }
      if (v.length < 20) { toast("PAT가 짧습니다 — 다시 확인해 주세요"); return; }
      refs.patSave.disabled = true; refs.patSave.textContent = "확인 중…";
      try {
        var r = await fetch("https://api.github.com/repos/" + NH_REPO, { headers: { "Authorization": "Bearer " + v, "Accept": "application/vnd.github+json" } });
        if (r.ok) {
          patSet(v);
          refs.patInput.value = "";
          paintPat();
          toast("원격 실행을 연결했습니다. 실행마다 승인 게이트가 뜹니다.");
        } else {
          toast(r.status === 401 ? "PAT가 올바르지 않습니다" : "이 PAT로 저장소를 읽을 수 없습니다 (HTTP " + r.status + ")");
        }
      } catch (e) {
        toast("확인하지 못했습니다 — 네트워크를 확인해 주세요");
      } finally {
        refs.patSave.disabled = false; refs.patSave.textContent = "연결";
      }
    }

    function engineLine() {
      var b = bridge();
      if (!b) return "앱 엔진 연결 없음 · 새로고침 필요";
      var av = (typeof b.available === "function" ? b.available() : []) || [];
      if (!av.length) return "무료 엔진 없음";
      var names = av.map(engineName).join(" · ");
      var noKey = av.length === 1 && av[0] === "pollinations";
      if (noKey) return "키 없음 · 무키 백업만 (느림)";
      /* 서버 보관 키로 도는 초고속 엔진이 잡히면 '느림' 대신 상태를 보여 준다. */
      var sum = null;
      try { sum = (window.NH_AI && typeof window.NH_AI.engineSummary === "function") ? window.NH_AI.engineSummary() : null; } catch (e) { sum = null; }
      var fast = av.indexOf("proxy") >= 0 || (sum && (sum.keyed || sum.proxy));
      if (fast) {
        var others = av.filter(function (p) { return p !== "proxy" && p !== "nh" && p !== "pollinations"; }).length;
        return "⚡ 초고속 엔진 연결됨" + (others ? " · 보조 " + others + "개" : "");
      }
      return names + " 준비됨";
    }

    /* 열고 닫기 */
    function open(opts) {
      build();
      if (!root.hidden) return;
      SCREEN = "agent";
      try { sessionStorage.removeItem(K.screen); } catch (e) {}
      lsSet(NS + "seen", true);
      var b0 = document.getElementById("agentBtn");
      if (b0) b0.classList.remove("ag-new");
      root.hidden = false;
      root.classList.add("on");
      document.body.classList.add("body-ag");
      refs.engineState.textContent = engineLine();
      paintPat();
      renderHist();
      if (!refs.rows.children.length) {
        restore();
        if (!refs.rows.children.length) { setProgress(0); }
      }
      var b = bridge();
      var noKey = b && typeof b.available === "function" && (b.available() || []).join() === "pollinations";
      if (noKey && refs.note.hidden) {
        note("지금은 무료 키가 없어 무키 백업(Pollinations)으로만 돌아요. 45초에 1회 한도라 6단계가 중간에 멈출 수 있어요. 왼쪽 ☰ › 설정에서 Gemini 무료 키 하나만 넣으면 훨씬 빨라져요.", true);
      }
      /* 자동으로 열렸을 때는 입력창에 포커스를 주지 않는다 — 폰에서 키보드가 먼저 올라오지 않게 */
      if (!opts || opts.focus !== false) { try { refs.input.focus({ preventScroll: true }); } catch (e) {} }
    }
    function closePanel() {
      if (!root) return;
      if (pendingGate) settleGate({ action: "reject" });
      root.hidden = true;
      root.classList.remove("on");
      document.body.classList.remove("body-ag");
    }
    function isOpen() { return !!(root && !root.hidden); }

    return { build: build, open: open, close: closePanel, isOpen: isOpen, start: start, refs: refs, _log: log, showReport: showReport, showCard: showCard, showPackage: openPackage, buildPackage: buildPackage, showAffSample: openAffSample, printReport: printReport, chat: toChat };
  })();

  /* ═══════════════════════════ 7. 부트 — 첫 화면은 실시간 관제판, 믿음은 부를 때 ═══════════════════════════ */
  function viewParam() {
    try {
      var u = new URL(location.href);
      var v = (u.searchParams.get("view") || "").toLowerCase();
      var h = (u.hash || "").replace("#", "").toLowerCase();
      return v || h;
    } catch (e) { return ""; }
  }
  function boot() {
    UI.build();
    var btn = document.getElementById("agentBtn");
    if (btn) {
      btn.classList.remove("ag-new");
      btn.addEventListener("click", function () { UI.isOpen() ? UI.close() : UI.open(); });
    }
    /* 2026-12-14 대표 지시: "메인화면부터 확실히 실시간 모니터링 되는 화면으로".
       → 새벽엔진 첫 화면은 🛰 실시간 관제판(hub.js)이다. 에이전트는 부를 때만 연다.
       믿음 AI 직통 링크(?view=faith · #faith)로 들어오면 곧바로 믿음 AI 창을 연다. */
    var v = viewParam();
    if (v === "faith" || v === "mindeum" || v === "agent") {
      setTimeout(function () { try { if (!UI.isOpen()) UI.open({ focus: false }); } catch (e) {} }, 120);
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  /* 실행 중 참조(중지용) — runAgent 내부 run 객체를 밖에서 멈출 수 있게 */
  window.CaptainAgent = {
    version: VERSION,
    open: function (opts) { UI.open(opts); },
    close: function () { UI.close(); },
    chat: function () { UI.chat(); },
    screen: function () { return UI.isOpen() ? "agent" : "chat"; },
    light: function (text) { return isLight(text); },
    adapters: Adapters.list,
    run: async function (task) {
      return runAgent(task, {
        phase: function () {}, progress: function () {}, log: function () {}, under: function () {},
        plan: function () {}, stepState: function () {}, output: function () {}, finish: function () {}, gate: async function () { return { action: "approve" }; }
      }, { stop: false });
    },
    score: function (text) { return scoreAnswer(text); },
    mask: function (text) { return maskText(text); },
    risks: function (text) { return risksIn(text).map(function (r) { return r.label; }); },
    route: function (text) { return routeTools(text); },
    report: function (run, text) { return reportModel(run, text); },
    card: function (run, text) { return cardModel(run, text); },
    openPackage: function (run) { return UI.showPackage(run); },
    package: function (run) { return UI.buildPackage(run); },
    affSample: function () { return UI.showAffSample(); },
    gh: function (step) { return ghParse(step); },
    githubReady: function () { return ghReady(); },
    openReport: function (run) { UI.showReport(run); },
    openCard: function (run) { UI.showCard(run); },
    nighthawk: async function () { return nhCollect(); },
    history: function () { return histList(); },
    pat: { set: patSet, has: function () { return !!patGet(); }, tail: patTail }
  };
})();
