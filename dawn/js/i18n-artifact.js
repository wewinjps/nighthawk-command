/* 새벽 AI — 산출물(HTML·PDF·공유 링크) · 브라우저 연결 문구 (7개 언어)
 * js/i18n.js 사전(CPT_I18N.dict)에 합쳐 새 키만 넣는다. 기존 문구는 건드리지 않는다.
 */
(function (global) {
  "use strict";
  var I = global.CPT_I18N;
  if (!I || !I.dict) return;

  var K = {
    ko: {
      pdfMaking: "PDF 파일을 만드는 중…",
      pdfSaved: "PDF 저장 완료 · {kb}KB",
      pdfPrintFallback: "PDF 서버에 못 닿아 인쇄 화면으로 열었습니다. 인쇄 창에서 'PDF로 저장'을 고르세요.",
      pdfFailedFallback: "PDF를 만들지 못해 인쇄 화면으로 열었습니다.",
      printBlocked: "새 창이 차단되었습니다. 팝업을 허용한 뒤 다시 눌러 주세요.",
      artTag: "이 답변의 실행 파일",
      artDownload: "⬇ HTML 파일",
      artPreview: "👁 미리보기",
      artShare: "🔗 공유 링크",
      artNone: "내보낼 HTML이 이 답변에 없습니다.",
      shareMaking: "공유 링크를 만드는 중…",
      shareCopied: "공유 링크를 복사했습니다. 누구나 열어 볼 수 있습니다.",
      shareCopyManual: "아래 주소를 복사해 보내세요:",
      shareTooLong: "파일이 커서 링크로 담기지 않습니다. HTML 파일로 저장했습니다.",
      shareFailed: "공유 링크를 만들지 못했습니다.",
      chatWebRun: "🌐 브라우저로 직접 확인합니다…",
      chatWebRunning: "브라우저 실행 중 {d}/{t}단계",
      chatWebDone: "브라우저 작업 완료 · {s}초 · 실제 접속 결과입니다",
      chatWebOpen: "🖥️ 브라우저 작업 탭에서 열기",
      chatWebOffer: "이 요청은 실제 사이트 접속이 필요합니다 — 🌐 브라우저로 실행할까요?",
      chatWebOfferBtn: "🌐 브라우저로 실행",
      chatWebCredits: "브라우저 작업은 크레딧 {c}가 필요합니다.",
      browserRowsTotal: "전체 {n}건 중 {k}건 표시",
      browserRowsMore: "요청한 {n}건까지만 표시했습니다(원래 {t}건).",
      browserColLink: "열기",
      browserNoTable: "표를 찾지 못했습니다. 화면 글자를 확인하세요.",
      browserLinksFull: "링크 {n}개",
      browserShowAll: "전문 보기",
      browserHideAll: "접기",
      chatPlaceholderNote: "⚠ 확인이 필요한 값: {v} — 실제 정보로 채워 주세요.",
      chatCutWarning: "⚠ 응답이 길이 한도에서 끊겼습니다. 코드가 중간에 끝났다면 ‘계속’이라고 한 번 더 보내 주세요.",
      artPartial: "응답이 끝까지 오지 않아 코드가 잘렸을 수 있습니다. ‘계속’이라고 보내면 이어서 완성합니다.",
      artPartialTag: "일부 잘림"
    },
    en: {
      pdfMaking: "Building the PDF file…",
      pdfSaved: "PDF saved · {kb} KB",
      pdfPrintFallback: "Could not reach the PDF service, so the print view opened. Choose 'Save as PDF'.",
      pdfFailedFallback: "Could not build the PDF, so the print view opened.",
      printBlocked: "The new window was blocked. Allow pop-ups and try again.",
      artTag: "Runnable file in this answer",
      artDownload: "⬇ HTML file",
      artPreview: "👁 Preview",
      artShare: "🔗 Share link",
      artNone: "This answer has no HTML to export.",
      shareMaking: "Building the share link…",
      shareCopied: "Share link copied. Anyone can open it.",
      shareCopyManual: "Copy this address:",
      shareTooLong: "The file is too large for a link, so it was saved as an HTML file.",
      shareFailed: "Could not build the share link.",
      chatWebRun: "🌐 Checking the live site in a real browser…",
      chatWebRunning: "Browser running step {d}/{t}",
      chatWebDone: "Browser task done · {s}s · collected from the live site",
      chatWebOpen: "🖥️ Open in the Browser task tab",
      chatWebOffer: "This needs a real visit to the site — run it with 🌐 Browser?",
      chatWebOfferBtn: "🌐 Run in browser",
      chatWebCredits: "A browser task uses {c} credits.",
      browserRowsTotal: "Showing {k} of {n}",
      browserRowsMore: "Showing the {n} rows you asked for (page had {t}).",
      browserColLink: "Open",
      browserNoTable: "No table found — read the page text below.",
      browserLinksFull: "{n} links",
      browserShowAll: "Show all",
      browserHideAll: "Collapse",
      chatPlaceholderNote: "⚠ Values to confirm: {v} — fill these with your real details.",
      chatCutWarning: "⚠ The answer was cut at the length limit. If the code stops mid-way, send ‘continue’ once.",
      artPartial: "The answer ended early, so the code may be cut. Send ‘continue’ to finish it.",
      artPartialTag: "partial"
    },
    ja: {
      pdfMaking: "PDFファイルを作成中…", pdfSaved: "PDFを保存しました · {kb}KB",
      pdfPrintFallback: "PDFサーバーに届かなかったため印刷画面を開きました。「PDFに保存」を選んでください。",
      pdfFailedFallback: "PDFを作成できなかったため印刷画面を開きました。",
      printBlocked: "新しいウィンドウがブロックされました。ポップアップを許可して再度お試しください。",
      artTag: "この回答の実行ファイル", artDownload: "⬇ HTMLファイル", artPreview: "👁 プレビュー",
      artShare: "🔗 共有リンク", artNone: "書き出せるHTMLがありません。",
      shareMaking: "共有リンクを作成中…", shareCopied: "共有リンクをコピーしました。誰でも開けます。",
      shareCopyManual: "このアドレスをコピーしてください:", shareTooLong: "ファイルが大きいためリンクにできません。HTMLファイルとして保存しました。",
      shareFailed: "共有リンクを作成できませんでした。",
      chatWebRun: "🌐 実際のブラウザで確認しています…", chatWebRunning: "ブラウザ実行中 {d}/{t}",
      chatWebDone: "ブラウザ作業完了 · {s}秒 · 実際のアクセス結果です", chatWebOpen: "🖥️ ブラウザ作業タブで開く",
      chatWebOffer: "実際のサイトアクセスが必要です — 🌐 ブラウザで実行しますか?",
      chatWebOfferBtn: "🌐 ブラウザで実行", chatWebCredits: "ブラウザ作業はクレジット{c}が必要です。",
      browserRowsTotal: "全{n}件中{k}件表示", browserRowsMore: "依頼の{n}件のみ表示(元は{t}件)。",
      browserColLink: "開く", browserNoTable: "表が見つかりません。画面のテキストをご確認ください。",
      browserLinksFull: "リンク{n}件", browserShowAll: "全文表示", browserHideAll: "閉じる",
      chatPlaceholderNote: "⚠ 確認が必要な値: {v} — 実際の情報で埋めてください。"
    },
    zh: {
      pdfMaking: "正在生成 PDF 文件…", pdfSaved: "PDF 已保存 · {kb}KB",
      pdfPrintFallback: "无法连接 PDF 服务,已打开打印视图。请选择“另存为 PDF”。",
      pdfFailedFallback: "无法生成 PDF,已打开打印视图。",
      printBlocked: "新窗口被拦截。请允许弹窗后重试。",
      artTag: "本回答中的可运行文件", artDownload: "⬇ HTML 文件", artPreview: "👁 预览",
      artShare: "🔗 分享链接", artNone: "本回答没有可导出的 HTML。",
      shareMaking: "正在生成分享链接…", shareCopied: "分享链接已复制,任何人都可以打开。",
      shareCopyManual: "请复制以下地址:", shareTooLong: "文件过大无法放入链接,已保存为 HTML 文件。",
      shareFailed: "无法生成分享链接。",
      chatWebRun: "🌐 正在用真实浏览器检查…", chatWebRunning: "浏览器执行中 {d}/{t}",
      chatWebDone: "浏览器任务完成 · {s}秒 · 来自真实访问", chatWebOpen: "🖥️ 在浏览器任务页打开",
      chatWebOffer: "此请求需要真实访问网站 — 用 🌐 浏览器执行吗?",
      chatWebOfferBtn: "🌐 用浏览器执行", chatWebCredits: "浏览器任务需要 {c} 个额度。",
      browserRowsTotal: "共 {n} 条,显示 {k} 条", browserRowsMore: "仅显示您要求的 {n} 条(原有 {t} 条)。",
      browserColLink: "打开", browserNoTable: "未找到表格,请查看下方页面文字。",
      browserLinksFull: "{n} 个链接", browserShowAll: "查看全文", browserHideAll: "收起",
      chatPlaceholderNote: "⚠ 需要确认的值: {v} — 请填入真实信息。"
    },
    es: {
      pdfMaking: "Creando el archivo PDF…", pdfSaved: "PDF guardado · {kb} KB",
      pdfPrintFallback: "No se pudo contactar el servicio PDF; se abrió la vista de impresión. Elige «Guardar como PDF».",
      pdfFailedFallback: "No se pudo crear el PDF; se abrió la vista de impresión.",
      printBlocked: "Se bloqueó la ventana nueva. Permite las ventanas emergentes e inténtalo de nuevo.",
      artTag: "Archivo ejecutable de esta respuesta", artDownload: "⬇ Archivo HTML", artPreview: "👁 Vista previa",
      artShare: "🔗 Enlace para compartir", artNone: "Esta respuesta no tiene HTML para exportar.",
      shareMaking: "Creando el enlace…", shareCopied: "Enlace copiado. Cualquiera puede abrirlo.",
      shareCopyManual: "Copia esta dirección:", shareTooLong: "El archivo es demasiado grande para un enlace; se guardó como HTML.",
      shareFailed: "No se pudo crear el enlace.",
      chatWebRun: "🌐 Comprobando el sitio real en un navegador…", chatWebRunning: "Navegador: paso {d}/{t}",
      chatWebDone: "Tarea del navegador lista · {s}s · datos del sitio real", chatWebOpen: "🖥️ Abrir en la pestaña Navegador",
      chatWebOffer: "Esto requiere visitar el sitio — ¿ejecutar con 🌐 Navegador?",
      chatWebOfferBtn: "🌐 Ejecutar en el navegador", chatWebCredits: "Una tarea de navegador usa {c} créditos.",
      browserRowsTotal: "Mostrando {k} de {n}", browserRowsMore: "Se muestran las {n} filas pedidas (la página tenía {t}).",
      browserColLink: "Abrir", browserNoTable: "No se encontró tabla: lee el texto de la página.",
      browserLinksFull: "{n} enlaces", browserShowAll: "Ver todo", browserHideAll: "Contraer",
      chatPlaceholderNote: "⚠ Valores por confirmar: {v} — complétalos con tus datos reales."
    },
    fr: {
      pdfMaking: "Création du fichier PDF…", pdfSaved: "PDF enregistré · {kb} Ko",
      pdfPrintFallback: "Service PDF injoignable : la vue d'impression s'est ouverte. Choisissez « Enregistrer au format PDF ».",
      pdfFailedFallback: "PDF impossible à créer : la vue d'impression s'est ouverte.",
      printBlocked: "La nouvelle fenêtre a été bloquée. Autorisez les pop-ups puis réessayez.",
      artTag: "Fichier exécutable de cette réponse", artDownload: "⬇ Fichier HTML", artPreview: "👁 Aperçu",
      artShare: "🔗 Lien de partage", artNone: "Cette réponse ne contient pas de HTML à exporter.",
      shareMaking: "Création du lien…", shareCopied: "Lien copié. Tout le monde peut l'ouvrir.",
      shareCopyManual: "Copiez cette adresse :", shareTooLong: "Fichier trop volumineux pour un lien : enregistré en HTML.",
      shareFailed: "Impossible de créer le lien.",
      chatWebRun: "🌐 Vérification du site réel dans un navigateur…", chatWebRunning: "Navigateur : étape {d}/{t}",
      chatWebDone: "Tâche navigateur terminée · {s}s · données du site réel", chatWebOpen: "🖥️ Ouvrir dans l'onglet Navigateur",
      chatWebOffer: "Cela nécessite une visite réelle — lancer avec 🌐 Navigateur ?",
      chatWebOfferBtn: "🌐 Lancer dans le navigateur", chatWebCredits: "Une tâche navigateur coûte {c} crédits.",
      browserRowsTotal: "{k} sur {n}", browserRowsMore: "Seules les {n} lignes demandées (la page en avait {t}).",
      browserColLink: "Ouvrir", browserNoTable: "Aucun tableau trouvé — lisez le texte de la page.",
      browserLinksFull: "{n} liens", browserShowAll: "Tout voir", browserHideAll: "Réduire",
      chatPlaceholderNote: "⚠ Valeurs à confirmer : {v} — complétez avec vos vraies informations."
    },
    de: {
      pdfMaking: "PDF-Datei wird erstellt…", pdfSaved: "PDF gespeichert · {kb} KB",
      pdfPrintFallback: "PDF-Dienst nicht erreichbar — Druckansicht geöffnet. Wähle „Als PDF speichern“.",
      pdfFailedFallback: "PDF konnte nicht erstellt werden — Druckansicht geöffnet.",
      printBlocked: "Das neue Fenster wurde blockiert. Erlaube Pop-ups und versuche es erneut.",
      artTag: "Ausführbare Datei dieser Antwort", artDownload: "⬇ HTML-Datei", artPreview: "👁 Vorschau",
      artShare: "🔗 Freigabelink", artNone: "Diese Antwort enthält kein HTML zum Exportieren.",
      shareMaking: "Freigabelink wird erstellt…", shareCopied: "Link kopiert. Jeder kann ihn öffnen.",
      shareCopyManual: "Kopiere diese Adresse:", shareTooLong: "Datei zu groß für einen Link — als HTML gespeichert.",
      shareFailed: "Freigabelink konnte nicht erstellt werden.",
      chatWebRun: "🌐 Echte Website wird im Browser geprüft…", chatWebRunning: "Browser läuft: Schritt {d}/{t}",
      chatWebDone: "Browser-Aufgabe fertig · {s}s · Daten von der echten Website", chatWebOpen: "🖥️ Im Browser-Tab öffnen",
      chatWebOffer: "Dafür muss die Website wirklich besucht werden — mit 🌐 Browser starten?",
      chatWebOfferBtn: "🌐 Im Browser starten", chatWebCredits: "Eine Browser-Aufgabe kostet {c} Credits.",
      browserRowsTotal: "{k} von {n}", browserRowsMore: "Nur die angeforderten {n} Zeilen (Seite hatte {t}).",
      browserColLink: "Öffnen", browserNoTable: "Keine Tabelle gefunden — lies den Seitentext.",
      browserLinksFull: "{n} Links", browserShowAll: "Alles zeigen", browserHideAll: "Zuklappen",
      chatPlaceholderNote: "⚠ Zu bestätigende Werte: {v} — mit echten Angaben füllen."
    }
  };

  Object.keys(K).forEach(function (lang) {
    if (!I.dict[lang]) return;
    Object.keys(K[lang]).forEach(function (k) { I.dict[lang][k] = K[lang][k]; });
  });
  /* 잘린 산출물 표시 — 위 7개 언어 중 나머지 언어 보충 */
  var PARTIAL = {
    ja: { artPartial: "回答が途中で終わったため、コードが切れている可能性があります。「続けて」と送ると仕上げます。", artPartialTag: "一部切れ" },
    zh: { artPartial: "回答中途结束,代码可能被截断。发送“继续”即可补完。", artPartialTag: "部分截断" },
    es: { artPartial: "La respuesta terminó antes: el código puede estar cortado. Envía «continúa» para terminarlo.", artPartialTag: "parcial" },
    fr: { artPartial: "La réponse s’est arrêtée avant la fin : le code est peut-être tronqué. Envoyez « continue ».", artPartialTag: "partiel" },
    de: { artPartial: "Die Antwort endete vorzeitig — der Code kann abgeschnitten sein. Sende „weiter“.", artPartialTag: "teilweise" }
  };
  Object.keys(PARTIAL).forEach(function (lang) {
    if (!I.dict[lang]) return;
    Object.keys(PARTIAL[lang]).forEach(function (k) { if (!I.dict[lang][k]) I.dict[lang][k] = PARTIAL[lang][k]; });
  });
})(window);
