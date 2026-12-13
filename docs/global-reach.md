# 🌍 글로벌 유입 설계 — 유튜브·SNS·웹 전채널 (2026-12-13)

대표 지시: "유튜브, 그외 전부 전세계인이 내꺼 잘 볼수있는 자체설계를 해줘"
추가 지시: "유튜브보면 #머시기 이런것도있고 국제설정 모든글 자기나라위주로 보게 설정하고 올릴때 영상설명이나 이런것도 매번해라"

기존 안전장치(2·3중 현실성 게이트, 폰트 픽셀·오디오 검증, 피클 홍보 차단, 개인생활 차단)는 **그대로** 두고,
그 위에 '전세계 노출' 층을 얹었다. 전부 0원·무키(공식 무료 API·정적 HTML).

---

## 1. 유튜브 — 매 영상마다 다국어로 올린다

| 항목 | 내용 | 파일 |
|---|---|---|
| 제목 | 한국어 채널은 `한국어 제목 \| English title` 병기 (95자 상한) | `scripts/yt_channels.py` `_meta()` |
| 설명 | **핵심 요약 + 영문 요약 + 해외 결제/제휴 허브 CTA + #해시태그 5~8개** (빈 설명 금지) | 같은 곳 + `scripts/social_publish.py` |
| 태그 | 영문+한국어 **10개 이상** (최대 15개) | `_search_tags()` |
| 현지화 | `localizations` = `en`·`ko`·`ja`·`es` 제목·설명을 **매 업로드 동시 전송** | `data/youtube-channels.json` `i18n` |
| 기준 언어 | `snippet.defaultLanguage` / `snippet.defaultAudioLanguage` | 채널 `global` 블록 |
| 자막 | 이중언어 자막 트랙 utf-8 SRT 업로드(`captions.insert`) — 실패해도 영상은 그대로 | `social_publish.youtube_caption_upload()` |
| 화면 | 한국어 채널은 각 장면에 **영문 한 줄**(이중언어 화면 키워드) | `render_slide()` `en` 줄 |

채널별 방침

- **Elysian Healing Music** — 100% 영문 콘텐츠(기준 언어 `en-US`) + `ko/ja/es` 현지화.
- **해피트리Music(힐링트리)** — 100% 영문·비주얼로 전환(기준 `en-US`), 한국어 원본은 `scripts_ko` 로 보존하고 **한국어 현지화(ko)** 로 그대로 살아 있음.
- **Haebom Studio · 마음백과** — 한국어 기준 + 영문 병기(화면 영문 줄·영문 제목·영문 요약) + `en/ja/es` 현지화.

업로드 실패 안전장치
- 현지화가 400으로 거절되면 **현지화만 빼고 한 번 더** 시도한다(영상은 반드시 나간다).
- 자막이 403(권한 범위 없음)이면 기록만 남기고 계속 — 영상·설명의 이중언어가 이미 화면·설명에 있다.
- 설명이 비어 있으면 업로드 자체를 거부한다.

---

## 2. 인스타·페이스북·스레드 — 캡션 앞 2줄 훅 + 영문 요약 + 글로벌 태그

`scripts/global_social.py`

- `hook2()` — 캡션 맨 위 **2줄 훅**(본문 첫 두 문장).
- `en_line()` — 테마별로 검수한 영문 문구 + Gumroad 링크("Global readers: …").
- `tags()` — 글로벌 상위 태그 은행(50여 개)에서 주제 태그 + 범용 태그. 채널별 상한: 인스타 15 · 페이스북 8 · 스레드 4 · 유튜브 8.
- `peak_slot()` / `next_peaks()` — KR 아침·저녁, US 동부·서부 저녁, EU 저녁, JP 밤을 함께 보는 발행 슬롯. 피크가 아니어도 발행을 막지 않고 장부에 슬롯을 기록한다.
- 큐 카드 유튜브 업로드도 `defaultLanguage=ko-KR` + `en` 현지화(영문 주제명 + 영문 요약)를 함께 보낸다.

---

## 3. 웹 — 모든 페이지에 같은 머리말(검색·발견·AEO)

`scripts/seo_global.py` · `scripts/live_publish.py` · `scripts/build_deals.py` · `scripts/seo_backfill.py`

모든 HTML(`guides/` · `live-tools/` · `deals/` · `pop-templates/` · `deals.html` · `pop-catalog.html` · `en/index.html`)에:

- OpenGraph 전체(`site_name` · `locale ko_KR` + `alternate en_US` · `image` 512 · `image:alt`)
- Twitter Card(`summary_large_image`)
- schema.org JSON-LD `@graph` — `Organization` + `WebSite` + `WebPage`(+ `BreadcrumbList` · `FAQPage` · `Article` · `WebApplication`)
- `keywords` — 한국어 + 영어 검색어(도구 18종은 검수한 영문 표기)
- `hreflang` — `ko` · `x-default`(자기 자신), 영어판이 실제로 있는 허브에만 `ko ↔ en` 짝
- `sitemap.xml` — `xmlns:xhtml` + `<xhtml:link rel="alternate" hreflang=…>` 를 URL 마다
- IndexNow 자동 핑(회차마다 새 URL + 영문 허브)
- 방문자 언어 안내 — 브라우저 언어가 한국어가 아니면 페이지 맨 위에 "This page is in Korean · English hub →" 한 줄(쿠키·추적 0)

영문 진입 페이지: `https://wewinjps.github.io/nighthawk-command/en/index.html`
(Gumroad · litt.ly CTA + 계산기 18종 영문 소개 + 사용법 안내)

---

## 4. 블로그(영문) — 언어 분리 발행

`scripts/blogger_send.py`

- 영문 블로그(`moneyarchivelab.blogspot.com`)에는 **한글 비율 6% 미만** 글만 보낸다.
- 한국어 글은 `BLOGGER_POST_EMAIL_KO`(한국어 전용 블로그 주소)가 설정돼 있으면 그쪽으로, 없으면 **발행하지 않고 사유를 장부에 남긴다**.
- 2026-12-12까지 영문 블로그에 섞여 나간 한국어 글 2편
  (`/2026/12/spreadshirt-12-0.html`, `/2026/12/4-gumroadgoogle-play.html`)은 mail-to-blogger 로 지울 수 없어 **사람이 삭제 또는 한국어 블로그로 이전**해야 한다.

---

## 5. 검증(회차마다 자동)

| 확인 | 방법 |
|---|---|
| 폰트 커버리지·글자 픽셀·오디오 | `yt_channels.py` (PNG 대비 diff ≥0.5%, 프레임 ≥0.4%, ffprobe + volumedetect) |
| 영상 규격 | h264 1080×1920 · 15~61초 · aac 스트림 |
| 문안 게이트 | content_policy(피클 홍보 금지) + security_gate(개인정보) + reality_gate + TOP50 |
| 페이지 머리말 | `seo_global.audit()` — `seo_backfill.py --check` 로 전 페이지 0건 확인 |
| 색인 | `sitemap.xml` + `robots.txt` + IndexNow 핑 결과를 회차 결과에 기록 |
