# 구매 전환 · 검색 색인 파이프라인 (2026-12-14 확정)

대표 지시: "내가 커맨드센터를 활용해 제작된 구매가능한 요소들이 전부 대형 검색엔진들 … 에서 볼수있게 연동",
"바로 들어가서 구매가되게끔", "광고제작이 되서 구매충동까지 이어지게", "지금껏 만든 모든게 다 그리되게. 차후 생성되는 모든것까지".

## 한 줄 구조

`data/purchase-catalog.json` (단일 출처) → `scripts/seo_commerce.py` → 상품 페이지·전 페이지 광고 블록·Schema.org·sitemap.xml·IndexNow → `data/seo-status.json` → 관제판 패널(`#seoPanel`).

## 회차마다 자동으로 하는 일 (사람 손 0)

`.github/workflows/autopilot.yml` 의 `seo-index` 잡이 `finalize` 뒤에 돈다.

1. `--check-links` — 카탈로그의 모든 판매 링크를 실제로 열어 HTTP 200·제목을 확인한다(죽은 링크 0).
2. `--build`
   - `shop/<slug>.html` 상품 페이지 생성/갱신: 광고 카피(제목·설명) + 상단 광고 블록 + 모바일 하단 고정 「지금 바로 구매하기」 + Product/Book/SoftwareApplication + Offer + Breadcrumb + FAQ JSON-LD.
   - `shop.html` 허브: 전체 상품 + ItemList JSON-LD + 상품별 1클릭 구매 버튼.
   - 저장소의 **모든 HTML**(루트 · guides · live-tools · deals · pop-templates · en)에 같은 블록을 소급 주입(마커 `<!-- NH-AD:BEGIN -->` 교체 방식 · 중복 없음). 가이드/웹툴은 키워드로 가장 가까운 상품 CTA 를 붙인다.
   - `deals.html` 은 검색 제목·설명 자체를 구매 전환 카피로 바꾼다.
   - `sitemap.xml` 재생성(실제 파일 기준 · 내용 해시가 바뀐 페이지만 `lastmod` 갱신).
3. `--ping` — 바뀐 URL 만 `https://api.indexnow.org/indexnow` 로 핑(키 파일 `e6be7b9fe86bc6ad5ef4c73dd44f424f.txt` 사이트 루트).
4. 기록 커밋(`shop/`, `shop.html`, `sitemap.xml`, 주입된 페이지, `data/seo-status.json`).

## 새 상품을 올릴 때 (캡틴·믿음·새벽 공통)

`data/purchase-catalog.json` 의 `products` 에 한 항목을 추가하면, 다음 회차에 페이지·광고 카피·구조화 데이터·사이트맵·IndexNow 가 자동으로 나온다.

필수 필드: `id, slug, type(Product|Book|SoftwareApplication), title, meta_title(60자), meta_desc(150자), pain, outcomes[3], value, trust[3], store, url(확인된 판매처 실주소), price, currency, price_label, verified`.
선택: `alt`(다른 판매처), `tags`.

규칙:
- 가격은 판매처 화면 표기 그대로. 확인하지 못했으면 `verified` 에 확인 방법·시점을 적는다.
- 수익·성과 보장 문구 0건. 페이지에 실제로 들어 있는 내용만 쓴다.
- 실명·연락처·주소·계좌 0건.
- 죽은 링크·"준비 중" 금지 — `--check-links` 가 DEAD 로 잡으면 그 항목은 고치거나 뺀다.

## AI 에이전트 지침 반영

- `nighthawk-command/chat.js` — `SYS_COMMERCE` 블록이 `SYS_CHAT_BASE`·`SYS_CMD_BASE` 양쪽에 들어가, 수동 요청으로 무엇을 만들든 위 5종(광고 카피·상단 CTA·1클릭 구매·Offer·sitemap/IndexNow)을 함께 만들게 한다.
- `captain-ai/agent.js` — `COMMERCE_RULES` 가 `vaultBlock()` 에 들어가 모든 AI 호출의 system 앞에 붙는다(브라우저 저장소가 아니라 코드에 있어 지워지지 않는다).

## 피클의 역할 (1회성)

웹마스터 계정 등록·소유권 인증(Google Search Console · Bing Webmaster · 네이버 서치어드바이저)과 막힌 예외 돌파만 한다. 등록 상태는 `data/seo-engines.json` 에 남고 관제판 `🌐 검색엔진 색인` 카드에 표시된다. 등록 뒤로는 위 회차가 무인으로 돌린다.
