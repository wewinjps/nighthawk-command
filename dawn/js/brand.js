/* 새벽 AI — 브랜드 문구(7개 언어). 캡틴 사전을 덮어쓴다.
   2026-12-16: 창이 둘로 바뀌었다 — ① AI 에이전트 ② 무인자동화 커맨드센터. */
(function (global) {
  "use strict";
  var I = global.CPT_I18N;
  if (!I || !I.dict) return;
  var P = {
  "ko": {
    "brand": "새벽 AI",
    "brandLatin": "Dawn AI",
    "brandSub": "무인자동화 커맨드센터",
    "heroTitle": "AI 에이전트 · 무인자동화 커맨드센터",
    "bootTagline": "1번은 실행, 2번은 현황 — 지시만 하면 무인 공장이 이어서 돕니다",
    "bootChip1": "AI 에이전트",
    "bootChip2": "실시간 실적",
    "bootChip3": "자가수리",
    "introHeadline": "1번 AI 에이전트 · 2번 무인자동화 커맨드센터",
    "introBody": "대화로 지시하면 계획을 세우고 실제로 실행합니다. 2번 창에서는 오늘 게시·생산·회차와 자가수리 상태를 실제 기록으로 봅니다.",
    "wFreeLabel": "새벽 AI",
    "wFreeVip": "무제한 · 무료",
    "wSug4Prompt": "동트는 새벽 하늘과 금빛 지평선이 있는 프리미엄 브랜드 로고 이미지를 그려 줘."
  },
  "en": {
    "brand": "Dawn AI",
    "brandLatin": "Dawn AI",
    "brandSub": "Unattended Automation Command",
    "heroTitle": "AI Agent · Unattended Automation Command",
    "bootTagline": "Window 1 runs, window 2 shows — the unattended factory keeps going",
    "bootChip1": "AI agent",
    "bootChip2": "Live results",
    "bootChip3": "Self-repair",
    "introHeadline": "Window 1 AI agent · window 2 unattended command",
    "introBody": "Talk and it plans, then actually executes. Window 2 shows today's posts, output, rounds and self-repair from real records.",
    "wFreeLabel": "Dawn AI",
    "wFreeVip": "Unlimited · free"
  },
  "ja": {
    "brand": "ドーンAI",
    "brandLatin": "Dawn AI",
    "brandSub": "無人自動化コマンドセンター",
    "heroTitle": "AIエージェント · 無人自動化コマンドセンター",
    "bootTagline": "1番は実行、2番は現況 — 指示ひとつで無人工場が回り続けます",
    "bootChip1": "AIエージェント",
    "bootChip2": "リアルタイム実績",
    "bootChip3": "自己修復",
    "introHeadline": "1番 AIエージェント · 2番 無人自動化コマンドセンター",
    "introBody": "話しかければ計画し、実際に実行します。2番では今日の投稿・生産・回次と自己修復の状態を実記録で見ます。",
    "wFreeLabel": "ドーンAI",
    "wFreeVip": "無制限・無料"
  },
  "zh": {
    "brand": "黎明 AI",
    "brandLatin": "Dawn AI",
    "brandSub": "无人自动化指挥中心",
    "heroTitle": "AI 智能体 · 无人自动化指挥中心",
    "bootTagline": "1号执行，2号看板 — 一句指令，无人工厂持续运转",
    "bootChip1": "AI 智能体",
    "bootChip2": "实时业绩",
    "bootChip3": "自动修复",
    "introHeadline": "1号 AI 智能体 · 2号 无人自动化指挥中心",
    "introBody": "说出指令就会制定计划并实际执行。2号窗口用真实记录显示今日发布、产量、轮次与自动修复状态。",
    "wFreeLabel": "黎明 AI",
    "wFreeVip": "无限 · 免费"
  },
  "es": {
    "brand": "Dawn AI",
    "brandLatin": "Dawn AI",
    "brandSub": "Centro de automatización desatendida",
    "heroTitle": "Agente IA · Centro de automatización desatendida",
    "bootTagline": "La ventana 1 ejecuta, la 2 muestra — la fábrica desatendida sigue funcionando",
    "bootChip1": "Agente IA",
    "bootChip2": "Resultados en vivo",
    "bootChip3": "Autorreparación",
    "introHeadline": "Ventana 1 agente IA · ventana 2 centro desatendido",
    "introBody": "Si lo cuentas, planifica y lo ejecuta de verdad. La ventana 2 muestra publicaciones, producción, rondas y autorreparación con registros reales.",
    "wFreeLabel": "Dawn AI",
    "wFreeVip": "Ilimitado · gratis"
  },
  "fr": {
    "brand": "Dawn AI",
    "brandLatin": "Dawn AI",
    "brandSub": "Centre d'automatisation autonome",
    "heroTitle": "Agent IA · Centre d'automatisation autonome",
    "bootTagline": "La fenêtre 1 exécute, la 2 montre — l'usine autonome continue",
    "bootChip1": "Agent IA",
    "bootChip2": "Résultats en direct",
    "bootChip3": "Autoréparation",
    "introHeadline": "Fenêtre 1 agent IA · fenêtre 2 centre autonome",
    "introBody": "Dites-le : il planifie puis exécute réellement. La fenêtre 2 montre publications, production, cycles et autoréparation à partir des vrais registres.",
    "wFreeLabel": "Dawn AI",
    "wFreeVip": "Illimité · gratuit"
  },
  "de": {
    "brand": "Dawn AI",
    "brandLatin": "Dawn AI",
    "brandSub": "Zentrale für unbeaufsichtigte Automatisierung",
    "heroTitle": "KI-Agent · unbeaufsichtigte Automatisierung",
    "bootTagline": "Fenster 1 führt aus, Fenster 2 zeigt — die unbeaufsichtigte Fabrik läuft weiter",
    "bootChip1": "KI-Agent",
    "bootChip2": "Live-Ergebnisse",
    "bootChip3": "Selbstreparatur",
    "introHeadline": "Fenster 1 KI-Agent · Fenster 2 unbeaufsichtigte Zentrale",
    "introBody": "Sagen Sie es — er plant und führt wirklich aus. Fenster 2 zeigt heutige Veröffentlichungen, Leistung, Runden und Selbstreparatur aus echten Aufzeichnungen.",
    "wFreeLabel": "Dawn AI",
    "wFreeVip": "Unbegrenzt · kostenlos"
  }
};
  Object.keys(P).forEach(function (lang) {
    var d = I.dict[lang];
    if (!d) return;
    Object.keys(P[lang]).forEach(function (k) { d[k] = P[lang][k]; });
  });
  try { I.apply(); } catch (e) {}
  document.addEventListener("DOMContentLoaded", function () { try { I.apply(); } catch (e) {} });
})(window);
