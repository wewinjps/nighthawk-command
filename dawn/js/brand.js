/* 새벽 AI — 브랜드 문구(7개 언어). 캡틴 사전을 덮어쓴다. */
(function (global) {
  "use strict";
  var I = global.CPT_I18N;
  if (!I || !I.dict) return;
  var P = {
  "ko": {
    "brand": "새벽 AI",
    "brandLatin": "Dawn AI",
    "brandSub": "무인 자동화 에이전트",
    "heroTitle": "일반 AI · AI 에이전트",
    "bootTagline": "질문은 1번, 실행은 2번 — 새벽부터 밤까지 스스로 돌아가는 AI",
    "bootChip1": "무제한 무료",
    "introHeadline": "새벽 AI — 1번 일반 AI, 2번 AI 에이전트",
    "introBody": "묻고 싶으면 1번, 실행은 2번. 사진·동영상·파일을 올려도 읽고, 1회 실행은 1/30 크레딧입니다.",
    "wFreeLabel": "새벽 AI",
    "wFreeVip": "무제한 · 무료",
    "wSug4Prompt": "동이 트는 새벽 하늘과 수평선 빛이 있는 프리미엄 브랜드 로고 이미지를 그려 줘."
  },
  "en": {
    "brand": "Dawn AI",
    "brandLatin": "Dawn AI",
    "brandSub": "Always-on Automation Agent",
    "heroTitle": "General AI · AI Agent",
    "bootTagline": "Ask in window 1, delegate in window 2 — an AI that keeps working around the clock",
    "bootChip1": "Free · unlimited",
    "introHeadline": "Dawn AI — window 1 general AI, window 2 AI agent",
    "introBody": "Ask in window 1, execute in window 2. Photos, videos and files are read; one agent run costs 1/30 credit.",
    "wFreeLabel": "Dawn AI",
    "wFreeVip": "Unlimited · free"
  },
  "ja": {
    "brand": "ドーンAI",
    "brandLatin": "Dawn AI",
    "brandSub": "無人自動化エージェント",
    "heroTitle": "一般AI · AIエージェント",
    "wFreeLabel": "ドーンAI",
    "wFreeVip": "無制限・無料"
  },
  "zh": {
    "brand": "黎明 AI",
    "brandLatin": "Dawn AI",
    "brandSub": "无人自动化智能体",
    "heroTitle": "通用 AI · AI 智能体",
    "wFreeLabel": "黎明 AI",
    "wFreeVip": "无限 · 免费"
  },
  "es": {
    "brand": "Dawn AI",
    "brandLatin": "Dawn AI",
    "brandSub": "Always-on Automation Agent",
    "heroTitle": "IA general · Agente IA",
    "wFreeLabel": "Dawn AI",
    "wFreeVip": "Ilimitado · gratis"
  },
  "fr": {
    "brand": "Dawn AI",
    "brandLatin": "Dawn AI",
    "brandSub": "Always-on Automation Agent",
    "heroTitle": "IA générale · Agent IA",
    "wFreeLabel": "Dawn AI",
    "wFreeVip": "Illimité · gratuit"
  },
  "de": {
    "brand": "Dawn AI",
    "brandLatin": "Dawn AI",
    "brandSub": "Always-on Automation Agent",
    "heroTitle": "Allgemeine KI · KI-Agent",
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
