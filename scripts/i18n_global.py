#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""전 세계 다국어 자동 전환(접속국 언어) — 공용 사전·머리말·에셋 생성기.

왜 만들었나 (2026-12-14 대표 지시 #36808)
  "어느 나라에서 그 국민이 봤을 때 그 나라 언어로 딱 변형돼서 번역돼서 이렇게 출간이 되면 좋겠어.
   나라 설정을 해서 그 나라에서 접속하면 그 나라 언어로 나올 수 있게끔. 색뿐만이 아니라
   다른 콘텐츠나 그런 걸 다 마찬가지로 얘기하는 거야."

무엇을 하나
  ① `LANGS` — 지원 7개 언어(ko·en·ja·es·zh·de·fr). 각 언어의 국기·원어 표기·og:locale·hreflang 태그.
  ② `UI` — 페이지 문구(제목·광고 카피 틀·혜택 3줄 틀·가격 표기·「지금 바로 구매하기」 CTA·안내 문구·
     표 머리·FAQ·대가성 고지·딜 허브 문구)를 7개 언어로 직접 쓴 사전. 기계번역 API 0원.
  ③ `i18n_products.py` — 상품 27종의 제목·고객 고민·혜택 3줄·구성(value)을 7개 언어로 쓴 사전.
  ④ `write_assets()` — 브라우저가 fetch 없이 읽는 `data/i18n-strings.js` · `data/i18n-catalog.js` 생성.
  ⑤ `hreflang_links()` · `og_locales()` — 페이지 <head> 에 넣는 다국어 대체 링크·og:locale 묶음.
  ⑥ `audit()` — 페이지가 실제로 다국어 블록을 갖췄는지 검사(회차 자체 점검).

원칙
  · 0원 — 유료 번역 API·키 없음. 사전은 이 파일에 직접 쓴다.
  · 없는 것을 있는 척하지 않는다 — 번역이 없는 상품은 한국어 원문을 그대로 보여 주고
    `missing` 으로 기록한다(빈 문구·가짜 번역 금지).
  · 실명·연락처·계좌 0건. 가격은 판매처 표기 그대로.
  · 접속 언어는 ① URL `?lang=` ② 이 기기 저장값 ③ 브라우저 언어 ④ 시간대 순으로 정한다.
"""
from __future__ import annotations

import json
import os
import re

SITE = "https://wewinjps.github.io/nighthawk-command"

# ── 1. 지원 언어 ─────────────────────────────────────────────────────────────
LANGS = [
    {"code": "ko", "hreflang": "ko", "html": "ko", "flag": "🇰🇷", "native": "한국어", "og": "ko_KR", "money": "ko"},
    {"code": "en", "hreflang": "en", "html": "en", "flag": "🇺🇸", "native": "English", "og": "en_US", "money": "en"},
    {"code": "ja", "hreflang": "ja", "html": "ja", "flag": "🇯🇵", "native": "日本語", "og": "ja_JP", "money": "ja"},
    {"code": "es", "hreflang": "es", "html": "es", "flag": "🇪🇸", "native": "Español", "og": "es_ES", "money": "es"},
    {"code": "zh", "hreflang": "zh-Hans", "html": "zh-Hans", "flag": "🇨🇳", "native": "中文", "og": "zh_CN", "money": "zh"},
    {"code": "de", "hreflang": "de", "html": "de", "flag": "🇩🇪", "native": "Deutsch", "og": "de_DE", "money": "de"},
    {"code": "fr", "hreflang": "fr", "html": "fr", "flag": "🇫🇷", "native": "Français", "og": "fr_FR", "money": "fr"},
]
CODES = [l["code"] for l in LANGS]
DEFAULT = "ko"

# 브라우저 언어 태그 → 지원 코드 (중국어 번체는 간체 사전으로 보낸다 — 1개 언어로 통합)
BROWSER_MAP = {
    "ko": "ko", "en": "en", "ja": "ja", "es": "es", "zh": "zh",
    "de": "de", "fr": "fr",
}
# 시간대 → 언어 (브라우저 언어를 못 읽었을 때만 쓰는 마지막 보조 수단)
TZ_HINT = {
    "Asia/Seoul": "ko", "Asia/Tokyo": "ja", "Asia/Shanghai": "zh", "Asia/Taipei": "zh",
    "Asia/Hong_Kong": "zh", "Europe/Berlin": "de", "Europe/Vienna": "de", "Europe/Zurich": "de",
    "Europe/Paris": "fr", "Europe/Brussels": "fr", "America/Mexico_City": "es", "Europe/Madrid": "es",
    "America/Bogota": "es", "America/Argentina/Buenos_Aires": "es", "America/Santiago": "es",
}

# ── 2. 페이지 문구 사전 (ko, en, ja, es, zh, de, fr) ──────────────────────────
UI = {
    # 공통
    "lang_aria": ("언어 선택", "Language", "言語", "Idioma", "语言", "Sprache", "Langue"),
    "lang_auto": ("자동 (브라우저 언어)", "Auto (browser language)", "自動（ブラウザ言語）",
                  "Automático (idioma del navegador)", "自动（浏览器语言）",
                  "Automatisch (Browsersprache)", "Automatique (langue du navigateur)"),
    "lang_note": ("이 기기에 저장됩니다", "Saved on this device", "この端末に保存されます",
                  "Se guarda en este dispositivo", "保存在此设备",
                  "Auf diesem Gerät gespeichert", "Enregistré sur cet appareil"),
    "brand": ("MoneyArchiveLab", "MoneyArchiveLab", "MoneyArchiveLab",
              "MoneyArchiveLab", "MoneyArchiveLab",
              "MoneyArchiveLab", "MoneyArchiveLab"),
    "nav_shop": ("전체 상품", "All products", "購入できる資料", "Todos los productos",
                 "全部商品", "Alle Produkte", "Tous les produits"),
    "nav_deals": ("오늘의 특가", "Today's deals", "今日のお買い得", "Ofertas de hoy",
                  "今日特价", "Angebote heute", "Bonnes affaires"),
    "nav_tools": ("무료 계산기", "Free calculators", "無料計算ツール", "Calculadoras gratis",
                  "免费计算器", "Kostenlose Rechner", "Calculateurs gratuits"),
    "nav_guides": ("가이드", "Guides", "ガイド", "Guías", "指南", "Ratgeber", "Guides"),
    "nav_status": ("홈", "Home", "ホーム", "Inicio", "首页", "Start", "Accueil"),

    # 광고 블록
    "ad_head": ("{pain}. <em>{title}</em> 하나로 {gain}.",
                "{pain}. <em>{title}</em>. {gain}",
                "{pain}。<em>{title}</em>。{gain}",
                "{pain}. <em>{title}</em>. {gain}",
                "{pain}。<em>{title}</em>。{gain}",
                "{pain}. <em>{title}</em>. {gain}",
                "{pain}. <em>{title}</em>. {gain}"),
    "ad_store": ("{store} 판매 중", "{store} · on sale", "{store} 販売中", "{store} · a la venta",
                 "{store} 有售", "{store} · im Verkauf", "{store} · en vente"),
    "ad_lowest": ("최저 {price}", "Lowest {price}", "最安 {price}", "Desde {price}",
                  "最低 {price}", "Ab {price}", "Dès {price}"),
    "ad_instant": ("즉시 다운로드", "Instant download", "即時ダウンロード", "Descarga inmediata",
                   "即时下载", "Sofort-Download", "Téléchargement immédiat"),
    "ad_after": ("결제 후 바로 받습니다", "Delivered right after checkout", "決済後すぐに受け取れます",
                 "Se entrega justo después del pago", "付款后立即可取", "Lieferung direkt nach dem Kauf",
                 "Livré juste après le paiement"),
    "ad_cta": ("지금 바로 구매하기 · {price} →", "Buy now · {price} →", "今すぐ購入 · {price} →",
               "Comprar ahora · {price} →", "立即购买 · {price} →", "Jetzt kaufen · {price} →",
               "Acheter maintenant · {price} →"),
    "ad_cta_short": ("지금 바로 구매하기", "Buy now", "今すぐ購入", "Comprar ahora", "立即购买",
                     "Jetzt kaufen", "Acheter maintenant"),
    "ad_cta_sub": ("{store}에서 결제 · 즉시 다운로드", "Checkout on {store} · instant download",
                   "{store}で決済 · 即時ダウンロード", "Pago en {store} · descarga inmediata",
                   "在 {store} 付款 · 即时下载", "Zahlung bei {store} · Sofort-Download",
                   "Paiement sur {store} · téléchargement immédiat"),
    "ad_alt_prefix": ("다른 판매처에서도 구매할 수 있습니다 —", "Also available at —",
                      "他の販売先でも購入できます —", "También disponible en —",
                      "也可在以下店铺购买 —", "Auch erhältlich bei —", "Également disponible sur —"),
    "ad_aria": ("구매 안내", "Purchase information", "購入のご案内", "Información de compra",
                "购买说明", "Kaufhinweis", "Informations d'achat"),
    "trust_instant": ("결제 즉시 다운로드(가입 불필요)", "Instant download after checkout (no sign-up)",
                      "決済後すぐダウンロード（登録不要）", "Descarga inmediata tras el pago (sin registro)",
                      "付款后立即下载（无需注册）", "Sofort-Download nach dem Kauf (keine Anmeldung)",
                      "Téléchargement immédiat après paiement (sans inscription)"),
    "trust_secure": ("{store} 안전 결제 · 카드·페이팔", "Secure checkout at {store} · card or PayPal",
                     "{store} の安全な決済 · カード・PayPal", "Pago seguro en {store} · tarjeta o PayPal",
                     "{store} 安全付款 · 卡或 PayPal", "Sichere Zahlung bei {store} · Karte oder PayPal",
                     "Paiement sécurisé sur {store} · carte ou PayPal"),
    "trust_refund": ("환불은 {store} 정책 기준", "Refunds follow {store} policy",
                     "返金は{store}の規定に準じます", "Reembolsos según la política de {store}",
                     "退款按 {store} 政策", "Rückerstattung nach {store}-Richtlinie",
                     "Remboursement selon la politique de {store}"),

    # 상품 허브(shop.html)
    "shop_title": ("바로 구매할 수 있는 자료 전체 — 가계부·전자책·계산서·AI 키트 | MoneyArchiveLab",
                   "All guides, trackers and kits you can buy right now | MoneyArchiveLab",
                   "すぐ購入できる資料一覧 — 家計簿・電子書・計算シート・AIキット | MoneyArchiveLab",
                   "Todos los materiales disponibles ahora — hojas de cálculo, ebooks y kits de IA | MoneyArchiveLab",
                   "现可购买的全部资料 — 记账表、电子书、计算表、AI 套件 | MoneyArchiveLab",
                   "Alle sofort kaufbaren Vorlagen, E-Books und KI-Kits | MoneyArchiveLab",
                   "Tous les guides, tableurs et kits disponibles immédiatement | MoneyArchiveLab"),
    "shop_meta": ("결제하면 바로 받는 자료 {n}종을 한 페이지에. 가계부 엑셀, 배당 트래커, 전자책, 계산서, AI 키트. 가격과 판매처를 그대로 적었습니다.",
                  "{n} digital products you receive right after payment: budget spreadsheets, dividend trackers, ebooks, calculators and AI kits. Prices and sellers listed as they are.",
                  "決済後すぐに受け取れる資料{n}種を1ページに。家計簿・配当トラッカー・電子書・計算シート・AIキット。価格と販売先をそのまま記載。",
                  "{n} productos digitales que recibes tras el pago: hojas de cálculo, trackers de dividendos, ebooks y kits de IA. Precios y vendedores tal como están.",
                  "付款后即可获得的 {n} 种数字资料：记账表、股息追踪表、电子书、计算表与 AI 套件。价格与卖家照实标注。",
                  "{n} digitale Produkte, die Sie direkt nach der Zahlung erhalten: Haushaltsvorlagen, Dividenden-Tracker, E-Books, Rechner und KI-Kits. Preise und Anbieter wie angegeben.",
                  "{n} produits numériques reçus dès le paiement : tableurs de budget, trackers de dividendes, ebooks et kits IA. Prix et vendeurs indiqués tels quels."),
    "shop_h1": ("결제하면 바로 받는 자료 {n}종", "{n} digital products, delivered right after payment",
                "決済後すぐ受け取れる資料{n}種", "{n} productos digitales, entrega inmediata tras el pago",
                "付款后立即可得的 {n} 种资料", "{n} digitale Produkte, direkt nach dem Kauf",
                "{n} produits numériques, livrés dès le paiement"),
    "shop_lede": ("가격과 판매처를 그대로 적었습니다. 버튼을 누르면 그 판매처의 결제 화면으로 바로 이동합니다. 준비 중인 상품은 넣지 않았습니다.",
                  "Prices and sellers are listed exactly as they are. A button takes you straight to that seller's checkout. Nothing unfinished is listed.",
                  "価格と販売先をそのまま記載しています。ボタンを押すと各販売先の決済画面へ直接移動します。準備中の商品は載せていません。",
                  "Los precios y vendedores están tal cual. Un botón te lleva directo al pago de ese vendedor. No incluimos productos sin terminar.",
                  "价格与卖家照实标注。按钮会直接进入该店铺的付款页。未完成的商品不列入。",
                  "Preise und Anbieter stehen genau so da. Ein Klick führt direkt zur Zahlung beim jeweiligen Anbieter. Unfertige Produkte sind nicht gelistet.",
                  "Les prix et les vendeurs sont indiqués tels quels. Un bouton mène directement au paiement du vendeur. Aucun produit inachevé n'est listé."),
    "shop_detail": ("자세히 보기", "View details", "詳細を見る", "Ver detalles", "查看详情",
                    "Details ansehen", "Voir le détail"),
    "shop_notice": ("대가성 고지 — 이 페이지의 구매 링크는 각 판매처의 판매 페이지로 연결되며, 구매가 이루어지면 판매 수수료를 받을 수 있습니다. 가격은 확인일 기준입니다.",
                    "Affiliate disclosure — purchase links go to each seller's page; if you buy through them we may earn a commission at no extra cost to you. Prices are as checked on the date shown.",
                    "アフィリエイト開示 — このページの購入リンクは各販売先のページにつながり、購入があった場合に手数料を受け取ることがあります。価格は確認日時点のものです。",
                    "Aviso de afiliación — los enlaces llevan a la página de cada vendedor; si compras por ellos podemos recibir una comisión sin coste extra para ti. Precios a la fecha indicada.",
                    "联盟披露 — 本页购买链接通往各卖家页面，通过链接购买我们可能获得佣金，价格不变。价格为核对日当时价格。",
                    "Affiliate-Hinweis — die Kauflinks führen zu den Seiten der Anbieter; bei einem Kauf erhalten wir ggf. eine Provision, ohne Mehrkosten für Sie. Preise Stand Prüfdatum.",
                    "Mention d'affiliation — les liens mènent aux pages des vendeurs ; un achat peut nous valoir une commission, sans surcoût pour vous. Prix à la date indiquée."),

    # 상품 상세
    "p_what": ("이 자료에 들어 있는 것", "What's inside", "この資料の中身", "Qué incluye",
               "资料内容", "Das ist enthalten", "Ce que contient le produit"),
    "p_form": ("형태", "Format", "形式", "Formato", "形式", "Format", "Format"),
    "p_store": ("판매처", "Seller", "販売先", "Vendedor", "卖家", "Anbieter", "Vendeur"),
    "p_price": ("가격", "Price", "価格", "Precio", "价格", "Preis", "Prix"),
    "p_how": ("받는 방법", "How you get it", "受け取り方法", "Cómo lo recibes", "获取方式",
              "So erhalten Sie es", "Comment le recevoir"),
    "p_how_val": ("결제 직후 내려받기(배송 없음)", "Download right after payment (no shipping)",
                  "決済直後にダウンロード（配送なし）", "Descarga justo después del pago (sin envío)",
                  "付款后立即下载（无配送）", "Download direkt nach der Zahlung (kein Versand)",
                  "Téléchargement juste après le paiement (sans livraison)"),
    "p_verified": ("확인일", "Checked", "確認日", "Comprobado", "核对日", "Geprüft", "Vérifié le"),
    "p_who": ("누구에게 맞나요", "Who it's for", "こんな人に", "Para quién es", "适合谁",
              "Für wen es ist", "À qui ça s'adresse"),
    "p_faq": ("자주 묻는 질문", "Frequently asked questions", "よくある質問", "Preguntas frecuentes",
              "常见问题", "Häufige Fragen", "Questions fréquentes"),
    "p_faq_q1": ("어디서 결제하나요?", "Where do I pay?", "どこで決済しますか？", "¿Dónde pago?",
                 "在哪里付款？", "Wo bezahle ich?", "Où payer ?"),
    "p_faq_a1": ("{store}에서 결제합니다. 위 버튼을 누르면 그 상품 결제 화면으로 바로 이동합니다.",
                 "You pay at {store}. The button above opens that product's checkout page directly.",
                 "{store}で決済します。上のボタンを押すと商品の決済画面に直接移動します。",
                 "El pago se hace en {store}. El botón de arriba abre directamente la página de pago del producto.",
                 "在 {store} 付款。点击上方按钮会直接进入该商品的付款页。",
                 "Die Zahlung erfolgt bei {store}. Der Button oben öffnet direkt die Kaufseite des Produkts.",
                 "Le paiement se fait sur {store}. Le bouton ci-dessus ouvre directement la page de paiement du produit."),
    "p_faq_q2": ("언제 받나요?", "When do I get it?", "いつ受け取れますか？", "¿Cuándo lo recibo?",
                 "什么时候能拿到？", "Wann erhalte ich es?", "Quand le recevoir ?"),
    "p_faq_a2": ("디지털 상품이라 결제 직후 받습니다. 배송을 기다리지 않습니다.",
                 "It is a digital product, so you receive it right after payment. Nothing is shipped.",
                 "デジタル商品のため決済直後に受け取れます。配送はありません。",
                 "Es un producto digital: lo recibes justo después del pago. No hay envío.",
                 "这是数字商品，付款后即可获得，无需等待配送。",
                 "Es ist ein digitales Produkt: Sie erhalten es direkt nach der Zahlung. Kein Versand.",
                 "Produit numérique : vous le recevez juste après le paiement. Aucune livraison."),
    "p_faq_q3": ("무엇이 들어 있나요?", "What exactly is included?", "何が入っていますか？",
                 "¿Qué incluye exactamente?", "具体包含什么？", "Was genau ist enthalten ?",
                 "Qu'est-ce qui est inclus exactement ?"),
    "p_faq_a3": ("{value}. 이 페이지의 체크리스트 3줄이 실제로 들어 있는 내용입니다.",
                 "{value}. The three bullets on this page are exactly what you get.",
                 "{value}。このページのチェックリスト3項目がそのまま中身です。",
                 "{value}. Las tres viñetas de esta página son exactamente lo que recibes.",
                 "{value}。本页的三条要点正是实际内容。",
                 "{value}. Die drei Punkte auf dieser Seite sind genau der Inhalt.",
                 "{value}. Les trois puces de cette page correspondent exactement au contenu."),
    "p_faq_q4": ("환불은?", "Refunds?", "返金は？", "¿Reembolsos?", "可以退款吗？", "Rückerstattung?",
                 "Remboursement ?"),
    "p_faq_a4": ("각 판매처의 환불 정책을 따릅니다.", "Each seller's refund policy applies.",
                 "各販売先の返金規定に準じます。", "Se aplica la política de reembolso de cada vendedor.",
                 "按各卖家的退款政策执行。", "Es gilt die Rückerstattungsrichtlinie des Anbieters.",
                 "La politique de remboursement du vendeur s'applique."),
    "p_footer1": ("가격·재고는 판매처 화면이 기준입니다. 개인정보(이름·연락처·주소)는 받지 않습니다.",
                  "The seller's screen is final for price and stock. We do not collect personal data (name, phone, address).",
                  "価格・在庫は販売先の画面が基準です。個人情報（氏名・連絡先・住所）は受け取りません。",
                  "Esta página se publica y verifica automáticamente. La pantalla del vendedor manda para precio y stock. No recogemos datos personales (nombre, teléfono, dirección).",
                  "本页自动发布并自动核对。价格与库存以卖家页面为准。我们不收集个人信息（姓名、电话、地址）。",
                  "Diese Seite wird automatisch veröffentlicht und geprüft. Für Preis und Bestand gilt die Seite des Anbieters. Wir erheben keine personenbezogenen Daten (Name, Telefon, Adresse).",
                  "Cette page est publiée et vérifiée automatiquement. L'écran du vendeur fait foi pour le prix et le stock. Nous ne collectons aucune donnée personnelle (nom, téléphone, adresse)."),
    "p_footer2": ("© 2026 MoneyArchiveLab", "© 2026 MoneyArchiveLab", "© 2026 MoneyArchiveLab",
                  "© 2026 MoneyArchiveLab", "© 2026 MoneyArchiveLab", "© 2026 MoneyArchiveLab",
                  "© 2026 MoneyArchiveLab"),

    # 딜 허브(deals.html)
    "deals_title": ("오늘 바로 살 수 있는 직구·K-뷰티 최저가 — 가격 비교 후 1클릭 구매 | MoneyArchiveLab",
                    "Today's best prices — imported goods and K-beauty, one click to buy | MoneyArchiveLab",
                    "今日買える直輸入・Kビューティーの最安値 — 価格比較して1クリック購入 | MoneyArchiveLab",
                    "Los mejores precios de hoy — importados y K-beauty, compra en un clic | MoneyArchiveLab",
                    "今日即可购买的海淘与 K-beauty 最低价 — 比价后一键购买 | MoneyArchiveLab",
                    "Heutige Bestpreise — Importware und K-Beauty, mit einem Klick kaufen | MoneyArchiveLab",
                    "Les meilleurs prix du jour — import et K-beauty, achat en un clic | MoneyArchiveLab"),
    "deals_eyebrow": ("MoneyArchiveLab · 특가 허브", "MoneyArchiveLab · Deals hub", "MoneyArchiveLab · 特価ハブ",
                      "MoneyArchiveLab · Centro de ofertas", "MoneyArchiveLab · 特价中心",
                      "MoneyArchiveLab · Angebote", "MoneyArchiveLab · Bons plans"),
    "deals_h1": ("오늘 볼 만한 직구·K-뷰티", "Imports and K-beauty worth a look today",
                 "今日見ておきたい直輸入・Kビューティー", "Importados y K-beauty que vale la pena ver hoy",
                 "今天值得一看的海淘与 K-beauty", "Heute sehenswerte Importe und K-Beauty",
                 "Import et K-beauty à voir aujourd'hui"),
    "deals_h1_sub": ("Today's pick — KR · Global", "Today's pick — KR · Global", "Today's pick — KR · Global",
                     "Today's pick — KR · Global", "Today's pick — KR · Global", "Today's pick — KR · Global",
                     "Today's pick — KR · Global"),
    "deals_lede": ("한국에서 접속하시면 로켓직구 상품을, 해외에서 접속하시면 아마존·K-뷰티를 먼저 보여 드립니다. 브라우저 언어·시간대로 순서만 바꾸고, 어떤 링크도 자동으로 열리지 않습니다 — 버튼을 직접 누를 때만 이동합니다.",
                   "From Korea you see the domestic import list first; from abroad, Amazon and K-beauty come first. We only reorder sections by browser language and time zone — no link opens by itself; you choose the button.",
                   "韓国からは国内の直輸入品を、海外からはAmazon・Kビューティーを先に表示します。ブラウザ言語とタイムゾーンで順番が変わるだけで、リンクが自動で開くことはありません — ボタンを押したときだけ移動します。",
                   "Desde Corea ves primero la lista nacional; desde el extranjero, primero Amazon y K-beauty. Solo cambiamos el orden según idioma y zona horaria: ningún enlace se abre solo, tú eliges el botón.",
                   "从韩国访问时先显示国内海淘清单，从海外访问时先显示 Amazon 与 K-beauty。仅按浏览器语言与时区调整顺序，任何链接都不会自动打开——只有你点击才会跳转。",
                   "Aus Korea sehen Sie zuerst die Inlandsliste, aus dem Ausland zuerst Amazon und K-Beauty. Wir ändern nur die Reihenfolge nach Browsersprache und Zeitzone — kein Link öffnet sich von selbst; Sie klicken.",
                   "Depuis la Corée, la liste locale s'affiche d'abord ; depuis l'étranger, Amazon et la K-beauty. Nous changeons seulement l'ordre selon la langue et le fuseau — aucun lien ne s'ouvre seul, c'est vous qui cliquez."),
    "deals_disc1": ("대가성 고지 — 이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
                    "Disclosure — this page takes part in the Coupang Partners program and receives a small commission on qualifying purchases.",
                    "開示 — このページはCoupangパートナーズ活動の一環として、一定の手数料を受け取ります。",
                    "Aviso — esta página participa en Coupang Partners y recibe una pequeña comisión por compras válidas.",
                    "披露 — 本页参与 Coupang Partners 活动，获得一定比例的佣金。",
                    "Hinweis — diese Seite nimmt am Coupang-Partnerprogramm teil und erhält eine kleine Provision.",
                    "Mention — cette page participe au programme Coupang Partners et perçoit une petite commission."),
    "deals_disc2": ("As an Amazon Associate I earn from qualifying purchases.",
                    "As an Amazon Associate I earn from qualifying purchases.",
                    "As an Amazon Associate I earn from qualifying purchases.",
                    "As an Amazon Associate I earn from qualifying purchases.",
                    "As an Amazon Associate I earn from qualifying purchases.",
                    "As an Amazon Associate I earn from qualifying purchases.",
                    "As an Amazon Associate I earn from qualifying purchases."),
    "deals_disc3": ("이 페이지의 링크는 각 판매처의 제휴 프로그램을 통해 제공되며, 구매가 이루어지면 일정 수수료를 받습니다. 상품 가격·재고·배송은 판매처 화면이 기준입니다.",
                    "Links on this page come through each seller's affiliate program, and we receive a commission when you buy. Price, stock and shipping are set on the seller's page.",
                    "このページのリンクは各販売先のアフィリエイトを通じて提供され、購入時に手数料を受け取ります。価格・在庫・配送は販売先の画面が基準です。",
                    "Los enlaces vienen del programa de afiliados de cada vendedor y recibimos una comisión al comprar. Precio, stock y envío se rigen por la página del vendedor.",
                    "本页链接来自各卖家的联盟计划，购买时我们获得佣金。价格、库存与配送以卖家页面为准。",
                    "Die Links stammen aus den Partnerprogrammen der Anbieter; bei einem Kauf erhalten wir eine Provision. Preis, Bestand und Versand gelten laut Anbieterseite.",
                    "Les liens proviennent des programmes d'affiliation des vendeurs ; un achat nous vaut une commission. Prix, stock et livraison selon la page du vendeur."),
    "deals_tab_kr": ("🇰🇷 한국 · 로켓직구 18종", "🇰🇷 Korea · domestic imports", "🇰🇷 韓国 · 国内直輸入",
                     "🇰🇷 Corea · importados locales", "🇰🇷 韩国 · 国内海淘", "🇰🇷 Korea · Inlandsimporte",
                     "🇰🇷 Corée · import local"),
    "deals_tab_global": ("🌍 Global · Amazon & K-beauty", "🌍 Global · Amazon & K-beauty",
                         "🌍 Global · Amazon & K-beauty", "🌍 Global · Amazon y K-beauty",
                         "🌍 Global · Amazon 与 K-beauty", "🌍 Global · Amazon & K-Beauty",
                         "🌍 Global · Amazon et K-beauty"),
    "deals_pick_kr": ("한국 접속으로 로켓직구 목록을 먼저 보여 드립니다.",
                      "Browsing from Korea — the domestic import list is shown first.",
                      "韓国からのアクセスのため、国内直輸入リストを先に表示しています。",
                      "Acceso desde Corea: mostramos primero la lista nacional.",
                      "从韩国访问，因此先显示国内海淘清单。",
                      "Zugriff aus Korea — die Inlandsliste steht zuerst.",
                      "Accès depuis la Corée — la liste locale s'affiche d'abord."),
    "deals_pick_global": ("해외 접속으로 Amazon·K-뷰티 목록을 먼저 보여 드립니다.",
                          "Browsing from abroad — Amazon and K-beauty are shown first.",
                          "海外からのアクセスのため、Amazon・Kビューティーを先に表示しています。",
                          "Acceso desde el extranjero: mostramos primero Amazon y K-beauty.",
                          "从海外访问，因此先显示 Amazon 与 K-beauty。",
                          "Zugriff aus dem Ausland — Amazon und K-Beauty stehen zuerst.",
                          "Accès depuis l'étranger — Amazon et K-beauty s'affichent d'abord."),
    "deals_leadcta_title": ("전체 상품은 리틀리 한 곳에", "Every product in one place", "全商品は1ページに",
                            "Todos los productos en un solo lugar", "全部商品集中在一处",
                            "Alle Produkte an einem Ort", "Tous les produits au même endroit"),
    "deals_leadcta_p": ("인스타·틱톡 프로필에서 연결되는 링크 페이지입니다.",
                        "The link page behind the Instagram and TikTok profiles.",
                        "Instagram・TikTokのプロフィールからつながるリンクページです。",
                        "La página de enlaces de los perfiles de Instagram y TikTok.",
                        "来自 Instagram、TikTok 个人资料的链接页。",
                        "Die Linkseite hinter den Instagram- und TikTok-Profilen.",
                        "La page de liens des profils Instagram et TikTok."),
    "deals_hint": ("고를 때 확인:", "Check before buying:", "選ぶときの確認:", "Antes de comprar:",
                   "购买前确认：", "Vor dem Kauf prüfen:", "À vérifier avant d'acheter :"),
    "deals_origin": ("{o} 직구", "Direct from {o}", "{o}直輸入", "Importado de {o}", "{o} 直邮",
                     "Direkt aus {o}", "{o} · import direct"),
    "deals_cta": ("쿠팡에서 보기", "View on Coupang", "Coupangで見る", "Ver en Coupang", "在 Coupang 查看",
                  "Bei Coupang ansehen", "Voir sur Coupang"),
    "deals_fine": ("{date} 쿠팡 화면 기준 · 지금 가격·배송 조건은 링크에서 확인",
                   "Based on the Coupang screen of {date} · check current price and delivery in the link",
                   "{date} のCoupang画面基準 · 現在の価格・配送条件はリンクでご確認ください",
                   "Según la pantalla de Coupang del {date} · consulta precio y envío actuales en el enlace",
                   "以 {date} Coupang 页面为准 · 现价与配送条件请在链接中确认",
                   "Stand der Coupang-Seite vom {date} · aktuellen Preis und Versand im Link prüfen",
                   "D'après l'écran Coupang du {date} · vérifiez le prix et la livraison actuels via le lien"),
    "deals_was": ("{pct}% · 정가 {price}", "{pct}% off · was {price}", "{pct}% · 定価 {price}",
                  "{pct}% · antes {price}", "{pct}% · 原价 {price}", "{pct}% · statt {price}",
                  "{pct}% · au lieu de {price}"),
    "deals_count": ("{n}종", "{n} items", "{n}点", "{n} productos", "{n} 件", "{n} Artikel",
                    "{n} articles"),
    "deals_pending": ("승인 대기", "Awaiting approval", "承認待ち", "Pendiente de aprobación", "待审核",
                      "Freigabe ausstehend", "En attente d'approbation"),
    "deals_pending_cta": ("승인되면 버튼이 열립니다", "The button opens once approved",
                          "承認されるとボタンが有効になります", "El botón se abre cuando se apruebe",
                          "审核通过后按钮才会开启", "Der Button öffnet nach der Freigabe",
                          "Le bouton s'ouvrira après approbation"),
    "deals_pending_fine": ("승인 전에는 제휴 링크를 쓰지 않습니다(네트워크 정책).",
                           "No affiliate link is used before approval (network policy).",
                           "承認前はアフィリエイトリンクを使いません（ネットワークポリシー）。",
                           "No usamos enlaces de afiliado antes de la aprobación (política de red).",
                           "审核前不使用联盟链接（网络政策）。",
                           "Vor der Freigabe werden keine Partnerlinks verwendet (Netzwerkrichtlinie).",
                           "Aucun lien d'affiliation avant approbation (politique du réseau)."),
    "deals_note_lead": ("가격은 확인일 기준입니다. 자동 구매·자동 결제는 하지 않습니다.",
                        "Prices as of the checked date. Nothing buys or pays automatically.",
                        "価格は確認日時点です。自動購入・自動決済は行いません。",
                        "Precios a la fecha de comprobación. Nada compra ni paga automáticamente.",
                        "价格为核对日价格。不会自动购买或自动付款。",
                        "Preise Stand Prüfdatum. Es wird nichts automatisch gekauft oder bezahlt.",
                        "Prix à la date de vérification. Aucun achat ni paiement automatique."),

    # 캐피 AI 앱 첫 화면(제목·입력창)
    "app_title": ("캡틴 AI", "Captain AI", "キャプテンAI", "Captain AI", "Captain AI", "Captain AI", "Captain AI"),
    "app_desc": ("말로 시킨 일을 조사·문서·계산까지 끝내는 개인 AI 비서.", "A personal AI assistant that finishes what you ask — research, documents, calculations.",
                 "頼んだことを調査・文書・計算まで仕上げる個人AIアシスタント。",
                 "Un asistente de IA personal que termina lo que pides: investigación, documentos, cálculos.",
                 "把事情做到调查、文档与计算的个人 AI 助手。",
                 "Ein persönlicher KI-Assistent, der Aufträge bis zu Recherche, Dokument und Rechnung erledigt.",
                 "Un assistant IA personnel qui mène vos demandes jusqu'à la recherche, le document et le calcul."),
    "app_placeholder": ("무엇이든 물어보세요", "Ask anything", "何でも聞いてください", "Pregunta lo que quieras",
                        "有什么想做的？", "Fragen Sie einfach", "Demandez ce que vous voulez"),
    "app_send": ("보내기", "Send", "送信", "Enviar", "发送", "Senden", "Envoyer"),

    # 딜 허브 상단 광고 블록
    "deals_ad_top": ("오늘 볼 만한 특가 · 즉시 결제", "Today's picks · pay in one step",
                     "今日の特価 · すぐ決済", "Ofertas de hoy · pago en un paso",
                     "今日特价 · 一步付款", "Angebote heute · in einem Schritt zahlen",
                     "Bons plans du jour · paiement en une étape"),
    "deals_ad_brands": ("쿠팡 · 아마존 · Gumroad", "Coupang · Amazon · Gumroad", "Coupang・Amazon・Gumroad",
                        "Coupang · Amazon · Gumroad", "Coupang · Amazon · Gumroad",
                        "Coupang · Amazon · Gumroad", "Coupang · Amazon · Gumroad"),
    "deals_ad_head": ("찾아보는 시간이 아까우면 — <em>오늘 고른 상품</em>에서 바로 결제하세요.",
                      "No time to hunt — pay right from <em>today's picks</em>.",
                      "探す時間がもったいないなら — <em>今日選んだ商品</em>からすぐ決済を。",
                      "Si buscar te quita tiempo, paga directo desde <em>las elegidas de hoy</em>.",
                      "没时间慢慢找 — 直接从<em>今日精选</em>付款。",
                      "Keine Zeit zum Suchen — zahlen Sie direkt aus <em>den heutigen Favoriten</em>.",
                      "Pas le temps de chercher — payez depuis <em>la sélection du jour</em>."),
    "deals_ad_b1": ("국내 직구 18종은 리틀리 한 페이지에서 가격 비교 후 바로 구매",
                    "The 18 Korean imports are price-compared on one litt.ly page, then bought in a click",
                    "国内直輸入18種はリトリー1ページで価格比較してそのまま購入",
                    "Los 18 importados coreanos se comparan en una página de litt.ly y se compran al instante",
                    "18 款国内海淘品在 litt.ly 一页比价后直接下单",
                    "Die 18 koreanischen Importartikel werden auf einer litt.ly-Seite verglichen und direkt gekauft",
                    "Les 18 imports coréens sont comparés sur une page litt.ly puis achetés en un clic"),
    "deals_ad_b2": ("해외는 Amazon·Jolse 제휴 링크, 디지털 자료는 Gumroad에서 즉시 다운로드",
                    "Abroad: Amazon and Jolse affiliate links; digital files download instantly on Gumroad",
                    "海外はAmazon・Jolseのアフィリエイト、デジタル資料はGumroadで即時ダウンロード",
                    "Fuera: enlaces de afiliado de Amazon y Jolse; los archivos digitales se descargan al momento en Gumroad",
                    "海外为 Amazon、Jolse 联盟链接，数字资料在 Gumroad 即时下载",
                    "Ausland: Amazon- und Jolse-Partnerlinks; digitale Dateien sofort bei Gumroad",
                    "À l'étranger : liens Amazon et Jolse ; les fichiers se téléchargent aussitôt sur Gumroad"),
    "deals_ad_cta": ("국내 최저가로 바로 구매하기", "Buy at the lowest local price",
                     "国内最安値ですぐ購入", "Comprar al mejor precio local",
                     "以国内最低价立即购买", "Zum niedrigsten Inlandspreis kaufen",
                     "Acheter au meilleur prix local"),
    "deals_ad_cta_sub": ("리틀리에서 18종 가격 비교 · 쿠팡 파트너스", "18 items compared on litt.ly · Coupang Partners",
                         "リトリーで18種を価格比較 · Coupangパートナーズ",
                         "18 productos comparados en litt.ly · Coupang Partners",
                         "在 litt.ly 比价 18 款 · Coupang 联盟",
                         "18 Artikel auf litt.ly verglichen · Coupang-Partner",
                         "18 articles comparés sur litt.ly · Coupang Partners"),
    "deals_ad_alt": ("디지털 자료 즉시 다운로드", "Instant digital downloads",
                     "デジタル資料を即時ダウンロード", "Descarga inmediata de archivos digitales",
                     "数字资料即时下载", "Digitale Dateien sofort herunterladen",
                     "Téléchargement immédiat des fichiers"),
    "deals_ad_t1": ("가격은 판매처 화면 기준", "Prices as shown on the seller's screen",
                    "価格は販売先の画面基準", "Precios según la pantalla del vendedor",
                    "价格以卖家页面为准", "Preise laut Anbieterseite", "Prix selon l'écran du vendeur"),
    "deals_ad_t2": ("대가성 고지 표시", "Affiliate disclosure shown", "アフィリエイト表示あり",
                    "Aviso de afiliación visible", "显示联盟披露", "Partnerhinweis sichtbar",
                    "Mention d'affiliation affichée"),
    "deals_ad_t3": ("죽은 링크 0건 자동 점검", "Dead links checked automatically", "リンク切れ0件を自動点検",
                    "Enlaces muertos revisados automáticamente", "自动检测死链 0 件",
                    "Tote Links automatisch geprüft", "Liens morts vérifiés automatiquement"),
    # 2026-12-21 고전 오디오북 상품 페이지 — 오디오 플레이어·미리보기·읽는 순서
    "audio_title": ("오디오북 미리듣기 · 전체 재생", "Audiobook preview · play all", "オーディオブック試聴・全曲再生",
                    "Audiolibro: escuchar muestra · reproducir todo", "有声书试听 · 全部播放",
                    "Hörbuch anhören · alle Titel abspielen", "Livre audio : extrait · tout lire"),
    "audio_pick": ("트랙을 누르면 바로 재생됩니다.", "Tap a track to play it right away.",
                   "トラックを押すとすぐ再生されます。", "Toca una pista para reproducirla al instante.",
                   "点击曲目立即播放。", "Tippen Sie auf einen Titel, um ihn sofort abzuspielen.",
                   "Touchez une piste pour la lire immédiatement."),
    "audio_note": ("자연 성우 음성 · MP3 24kHz 모노 48kbps · EBU R128 -14 LUFS 정규화 · 총 {dur}",
                   "Natural voice · MP3 24kHz mono 48kbps · EBU R128 -14 LUFS · total {dur}",
                   "自然な音声 · MP3 24kHzモノラル48kbps · EBU R128 -14 LUFS · 合計 {dur}",
                   "Voz natural · MP3 24 kHz mono 48 kbps · EBU R128 -14 LUFS · total {dur}",
                   "自然人声 · MP3 24kHz 单声道 48kbps · EBU R128 -14 LUFS · 共 {dur}",
                   "Natürliche Stimme · MP3 24 kHz mono 48 kbps · EBU R128 -14 LUFS · gesamt {dur}",
                   "Voix naturelle · MP3 24 kHz mono 48 kbps · EBU R128 -14 LUFS · total {dur}"),
    "preview_link": ("PDF 미리보기 열기 (원문 대조·요약표 포함)", "Open PDF preview (parallel text and summary tables included)",
                     "PDFプレビューを開く（原文対照・要約表付き）", "Abrir vista previa del PDF (texto paralelo y tablas de resumen)",
                     "打开 PDF 预览（含原文对照与摘要表）", "PDF-Vorschau öffnen (Paralleltext und Übersichtstabellen enthalten)",
                     "Ouvrir l'aperçu PDF (texte en regard et tableaux de synthèse inclus)"),
    "story_title": ("이 책을 읽는 순서", "How to read this book", "この本の読み方", "Cómo leer este libro",
                    "本书阅读顺序", "So lesen Sie dieses Buch", "Ordre de lecture de ce livre"),
    "story_body": ("『{title}』 {ch}{unit}을 순서대로 읽고, 각 {unit} 끝의 2026년 실전 해설과 오늘 해볼 것 3개를 따라간다. 부록에는 4주 실천 노트, 한눈에 보기, 원문 대조 24문장, 실전 워크시트가 들어 있다.",
                   "Read the {ch} chapters of {title} in order, then follow the 2026 commentary and three actions at the end of each chapter. The appendices add a 4-week practice sheet, an at-a-glance table, 24 parallel quotations and a worksheet.",
                   "『{title}』の{ch}{unit}を順に読み、各{unit}の終わりの2026年解説と「今日やること」3つをたどります。付録に4週間実践ノート、一覧表、原文対照24文、実践ワークシート。",
                   "Lee los {ch} capítulos de {title} en orden y sigue el comentario 2026 y las tres acciones al final de cada uno. Los apéndices incluyen una hoja de práctica de 4 semanas, tabla resumen, 24 citas paralelas y una hoja de trabajo.",
                   "按顺序阅读《{title}》的 {ch} 章，并跟随每章末的 2026 解读与三条行动。附录含四周实践笔记、一览表、原文对照 24 句与实战工作表。",
                   "Lesen Sie die {ch} Kapitel von {title} der Reihe nach und folgen Sie dem Kommentar 2026 und den drei Aufgaben am Ende jedes Kapitels. Im Anhang: 4-Wochen-Notizen, Übersichtstabelle, 24 Parallelzitate und ein Arbeitsblatt.",
                   "Lisez les {ch} chapitres de {title} dans l'ordre, puis suivez le commentaire 2026 et les trois actions de chaque chapitre. Annexes : feuille de 4 semaines, tableau récapitulatif, 24 citations en regard et fiche pratique."),
    # 2026-12-22 고서 단권·100쪽+·영어 기본 자동 전환 페이지 — 읽기/음성 UI
    "cx_edition_label": ("영어판 · 단일 언어 단일 권", "English Edition · single language, single volume",
                         "英語版・単一言語・単巻", "Edición en inglés · un solo idioma, un solo volumen",
                         "英文版 · 单语单册", "Englische Ausgabe · eine Sprache, ein Band",
                         "Édition anglaise · une langue, un volume"),
    "cx_reader_title": ("본문 맛보기", "Read a passage", "本文を読む", "Lee un fragmento",
                        "试读一段", "Leseprobe", "Lire un extrait"),
    "cx_reader_note": ("이 판본의 단일 언어 본문에서 고른 짧은 발췌입니다. 전체 본문은 PDF·EPUB·오디오북에 있습니다.",
                       "A short sample from this single-language edition. The complete text is in the PDF, EPUB and audiobook.",
                       "この単一言語版からの短い抜粋です。全文はPDF・EPUB・オーディオブックにあります。",
                       "Una breve muestra de esta edición en un solo idioma. El texto completo está en el PDF, EPUB y audiolibro.",
                       "这是该单一语言版本的简短节选。全文见 PDF、EPUB 与有声书。",
                       "Eine kurze Probe aus dieser einsprachigen Ausgabe. Der vollständige Text steht in PDF, EPUB und Hörbuch.",
                       "Un court extrait de cette édition en une seule langue. Le texte intégral se trouve dans le PDF, l'EPUB et le livre audio."),
    "cx_speech_title": ("이 나라 언어 음성으로 듣기 (브라우저 음성)", "Listen in your language (browser voice)",
                        "この言語の音声で聞く（ブラウザ音声）", "Escuchar en tu idioma (voz del navegador)",
                        "用本语言语音收听（浏览器语音）", "In Ihrer Sprache anhören (Browser-Stimme)",
                        "Écouter dans votre langue (voix du navigateur)"),
    "cx_speech_unavailable": ("이 브라우저에는 {lang} 음성이 설치되어 있지 않습니다. 다른 언어 음성으로 바꾸지 않고 재생을 멈춥니다.",
                              "No {lang} voice is installed in this browser. Playback stops instead of switching to a different language.",
                              "このブラウザには{lang}の音声がありません。別の言語の音声には切り替えず停止します。",
                              "Este navegador no tiene voz en {lang}. Se detiene en lugar de cambiar a otro idioma.",
                              "此浏览器未安装 {lang} 语音。不会切换到其他语言，直接停止。",
                              "In diesem Browser ist keine Stimme für {lang} installiert. Die Wiedergabe stoppt, statt in eine andere Sprache zu wechseln.",
                              "Aucune voix {lang} n'est installée dans ce navigateur. La lecture s'arrête au lieu de passer à une autre langue."),
    "cx_speech_ready": ("{lang} 음성으로 맛보기 본문을 읽습니다.", "Reading the sample aloud with the {lang} voice.",
                        "{lang}の音声で抜粋を読み上げます。", "Leyendo la muestra en voz alta con la voz en {lang}.",
                        "正在用 {lang} 语音朗读节选。", "Die Leseprobe wird mit einer Stimme für {lang} vorgelesen.",
                        "Lecture de l'extrait avec la voix {lang}."),
    "cx_same_lang_note": ("이 책은 {lang} 판본만 있어 본문과 음성이 모두 {lang}로 유지됩니다.",
                          "Only the {lang} edition exists for this title, so the text and the voice both stay in {lang}.",
                          "この本は{lang}版のみのため、本文も音声も{lang}のままです。",
                          "Solo existe la edición en {lang}, así que el texto y la voz permanecen en {lang}.",
                          "本书仅有 {lang} 版本，因此文本和语音都保持 {lang}。",
                          "Für diesen Titel gibt es nur die {lang}-Ausgabe, daher bleiben Text und Stimme auf {lang}.",
                          "Seule l'édition en {lang} existe pour ce titre : le texte et la voix restent en {lang}."),
    "cx_included": ("이 판본에 들어 있는 것", "What's inside this edition", "この版の内容", "Qué incluye esta edición",
                    "本版包含", "Inhalt dieser Ausgabe", "Contenu de cette édition"),
    "cx_details": ("판본 정보", "Edition details", "版の情報", "Detalles de la edición", "版本信息",
                   "Angaben zur Ausgabe", "Détails de l'édition"),
    "cx_lang": ("본문 언어", "Edition language", "本文の言語", "Idioma de la edición", "正文语言",
                "Sprache der Ausgabe", "Langue de l'édition"),
    "cx_pages": ("쪽수", "Pages", "ページ数", "Páginas", "页数", "Seiten", "Pages"),
    "cx_audio_tracks": ("오디오 트랙", "Audio tracks", "音声トラック", "Pistas de audio", "音轨",
                        "Hörspuren", "Pistes audio"),
    "cx_voice": ("음성", "Voice", "音声", "Voz", "语音", "Stimme", "Voix"),
    "cx_marketplaces": ("이 판본을 파는 곳", "Where this edition is sold", "この版の販売先",
                        "Dónde se vende esta edición", "本版销售渠道", "Wo diese Ausgabe erhältlich ist",
                        "Où cette édition est vendue"),
    "cx_price": ("가격", "Price", "価格", "Precio", "价格", "Preis", "Prix"),
    "cx_market_live": ("판매 중", "Live now", "販売中", "A la venta", "已开售", "Jetzt erhältlich", "En vente"),
    "cx_market_ready": ("등록 준비됨", "Ready to list", "登録準備完了", "Listo para publicar", "可上架",
                        "Bereit zum Einstellen", "Prêt à publier"),
    "cx_market_under_review": ("계정 심사 대기", "Account review pending", "アカウント審査待ち",
                               "Revisión de cuenta pendiente", "账号审核中", "Konto-Prüfung ausstehend",
                               "Examen du compte en cours"),
    "cx_market_needs_review": ("1회 점검 필요", "One-time check needed", "1回の確認が必要",
                               "Falta una comprobación", "需一次性检查", "Einmalige Prüfung nötig",
                               "Une vérification à faire"),
    "cx_market_pending": ("계정 미개설", "Account not opened yet", "アカウント未開設", "Cuenta no abierta",
                          "账号未开通", "Konto noch nicht eröffnet", "Compte non ouvert"),
    "cx_store_cta": ("판매처 열기", "Open the store", "ストアを開く", "Abrir la tienda", "打开商店",
                     "Shop öffnen", "Ouvrir la boutique"),
    "cx_listing_pending": ("이 영어판의 상품 등록이 준비 중입니다. 아래는 계정이 확인된 판매처 상태입니다.",
                           "The listing for this English edition is being prepared. Below is the verified status of each store account.",
                           "この英語版の出品準備中です。以下は確認済みのストア口座状況です。",
                           "Se está preparando la publicación de esta edición en inglés. Abajo, el estado verificado de cada tienda.",
                           "本英文版正在准备上架。以下为已核实的店铺账号状态。",
                           "Der Eintrag für diese englische Ausgabe wird vorbereitet. Unten der geprüfte Status der Shops.",
                           "La mise en vente de cette édition anglaise est en préparation. Ci-dessous l'état vérifié de chaque boutique."),
    "cx_no_audio_note": ("이 언어의 사전 생성 MP3는 아직 없습니다. 브라우저 음성으로 같은 언어 본문을 읽을 수 있습니다.",
                         "No pre-generated MP3 exists for this language yet. The browser voice can read the same-language text.",
                         "この言語の生成済みMP3はまだありません。ブラウザ音声で同じ言語の本文を読めます。",
                         "Aún no hay MP3 pregenerado en este idioma. La voz del navegador puede leer el texto en el mismo idioma.",
                         "此语言尚无预生成 MP3。可用浏览器语音朗读同语言文本。",
                         "Für diese Sprache gibt es noch keine erzeugte MP3. Die Browser-Stimme kann den Text in derselben Sprache lesen.",
                         "Aucun MP3 pré-généré dans cette langue. La voix du navigateur peut lire le texte dans la même langue."),
}

# 딜 허브 카테고리·원산지 (한국어 원문 → 번역)
CATS = {
    "주방·생활": ("Kitchen & home", "キッチン・生活", "Cocina y hogar", "厨房与生活", "Küche & Haushalt", "Cuisine et maison"),
    "커피·스낵": ("Coffee & snacks", "コーヒー・お菓子", "Café y aperitivos", "咖啡与零食", "Kaffee & Snacks", "Café et snacks"),
    "뷰티·바디": ("Beauty & body", "ビューティー・ボディ", "Belleza y cuerpo", "美妆与身体护理", "Beauty & Körper", "Beauté et corps"),
    "건강·영양제": ("Health & supplements", "健康・サプリ", "Salud y suplementos", "健康与营养品", "Gesundheit & Nahrungsergänzung", "Santé et compléments"),
    "문구·사무": ("Stationery & office", "文房具・オフィス", "Papelería y oficina", "文具与办公", "Schreibwaren & Büro", "Papeterie et bureau"),
}
ORIGIN = {
    "일본": ("Japan", "日本", "Japón", "日本", "Japan", "Japon"),
    "미국": ("USA", "アメリカ", "EE. UU.", "美国", "USA", "États-Unis"),
}


def lang_meta(code: str) -> dict:
    for l in LANGS:
        if l["code"] == code:
            return l
    return LANGS[0]


def ui(key: str, lang: str = "ko") -> str:
    """문구 하나. 번역이 없으면 한국어 원문(빈 문자열 금지)."""
    row = UI.get(key)
    if not row:
        return ""
    try:
        i = CODES.index(lang)
    except ValueError:
        i = 0
    return row[i] if i < len(row) and row[i] else row[0]


def cat_label(ko_name: str, lang: str) -> str:
    row = CATS.get(ko_name)
    if not row:
        return ko_name
    i = CODES.index(lang) - 1          # CATS 는 ko 를 뺀 6개 언어
    return row[i] if 0 <= i < len(row) else ko_name


def origin_label(ko_name: str, lang: str) -> str:
    row = ORIGIN.get(ko_name)
    if not row:
        return ko_name
    i = CODES.index(lang) - 1
    return row[i] if 0 <= i < len(row) else ko_name


# ── 3. 다국어 머리말 ─────────────────────────────────────────────────────────
def lang_url(url: str, code: str) -> str:
    """같은 페이지의 언어별 주소 — ?lang=xx (한국어는 파라미터 없는 기본 주소)."""
    base = url.split("?")[0]
    if code == DEFAULT:
        return base
    return f"{base}?lang={code}"


def hreflang_links(url: str, *, include_self_default: bool = True) -> str:
    """7개 언어 + x-default 대체 링크. 실제로 같은 페이지가 언어별로 보이는 주소만 쓴다."""
    rows = []
    for l in LANGS:
        rows.append(f'<link rel="alternate" hreflang="{l["hreflang"]}" href="{lang_url(url, l["code"])}">')
    rows.append(f'<link rel="alternate" hreflang="zh-Hant" href="{lang_url(url, "zh")}">')
    rows.append(f'<link rel="alternate" hreflang="x-default" href="{lang_url(url, DEFAULT)}">')
    return "\n".join(rows)


def og_locales(lang: str = "ko") -> str:
    """og:locale + 나머지 6개 언어 og:locale:alternate."""
    cur = lang_meta(lang)["og"]
    rows = [f'<meta property="og:locale" content="{cur}">']
    for l in LANGS:
        if l["og"] != cur:
            rows.append(f'<meta property="og:locale:alternate" content="{l["og"]}">')
    return "\n".join(rows)


# ── 4. 브라우저용 에셋 생성 ──────────────────────────────────────────────────
def strings_payload() -> dict:
    """i18n-global.js 가 읽는 문구 사전 — 7개 언어 전부."""
    blocks = {}
    for key, row in UI.items():
        blocks[key] = {code: (row[i] if i < len(row) and row[i] else row[0]) for i, code in enumerate(CODES)}
    return {
        "version": "1.0",
        "default": DEFAULT,
        "langs": [{k: l[k] for k in ("code", "hreflang", "html", "flag", "native", "og")} for l in LANGS],
        "browserMap": BROWSER_MAP,
        "tzHint": TZ_HINT,
        "ui": blocks,
    }


def catalog_payload() -> dict:
    """상품 27종의 다국어 사전 — i18n-global.js 가 상품 블록을 다시 그릴 때 쓴다."""
    import i18n_products
    out = {}
    for slug, langs in i18n_products.PRODUCT_I18N.items():
        out[slug] = {code: langs.get(code, {}) for code in CODES if code != DEFAULT}
    return out


def cartesian_cats() -> dict:
    return {ko: {code: cat_label(ko, code) for code in CODES if code != DEFAULT} for ko in CATS}


def cartesian_origins() -> dict:
    return {ko: {code: origin_label(ko, code) for code in CODES if code != DEFAULT} for ko in ORIGIN}


def write_assets(root: str) -> dict:
    """data/i18n-strings.js · data/i18n-catalog.js 를 만든다(fetch 없이 <script> 로 읽는다)."""
    import i18n_products
    payload = strings_payload()
    payload["cats"] = cartesian_cats()
    payload["origin"] = cartesian_origins()
    payload["products"] = sorted(i18n_products.PRODUCT_I18N.keys())
    js_strings = (
        "/* 자동 생성 — scripts/i18n_global.py · 페이지 문구 7개 언어 사전(fetch 없음) */\n"
        "window.NH_I18N_STRINGS = "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    js_catalog = (
        "/* 자동 생성 — scripts/i18n_products.py · 상품 27종 다국어 사전(fetch 없음) */\n"
        "window.NH_I18N_CATALOG = "
        + json.dumps(catalog_payload(), ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    data_dir = os.path.join(root, "data")
    os.makedirs(data_dir, exist_ok=True)
    a = os.path.join(data_dir, "i18n-strings.js")
    b = os.path.join(data_dir, "i18n-catalog.js")
    for path, text in ((a, js_strings), (b, js_catalog)):
        old = None
        if os.path.isfile(path):
            old = open(path, encoding="utf-8").read()
        if old != text:
            open(path, "w", encoding="utf-8").write(text)
    return {"strings_kb": round(len(js_strings.encode()) / 1024, 1),
            "catalog_kb": round(len(js_catalog.encode()) / 1024, 1),
            "langs": len(LANGS), "products": len(i18n_products.PRODUCT_I18N)}


# ── 5. 자체 점검 ────────────────────────────────────────────────────────────
def audit(page_html: str) -> dict:
    """페이지가 실제로 다국어 블록(스크립트·hreflang·data-i18n)을 갖췄는지."""
    s = page_html or ""
    missing = []
    if "i18n-global.js" not in s:
        missing.append("i18n-global.js")
    if "hreflang=\"ja\"" not in s:
        missing.append("hreflang:ja")
    if "hreflang=\"de\"" not in s:
        missing.append("hreflang:de")
    if "og:locale:alternate" not in s:
        missing.append("og:locale:alternate")
    if "data-i18n" not in s and "data-nh-product" not in s:
        missing.append("data-i18n")
    return {"ok": not missing, "missing": missing}


if __name__ == "__main__":
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    info = write_assets(root)
    print(json.dumps({**info, "hreflang_sample": hreflang_links(SITE + "/shop.html")}, ensure_ascii=False, indent=1))
    sys.exit(0)
