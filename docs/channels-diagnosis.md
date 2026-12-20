# 외부 채널 13곳 진단 — 2026-12-20

`data/pipeline-health.json` 의 `external.ready_count` 는 **키가 연결돼 자동 발행이 실제로 되는 채널**
(`ready and auto`)만 센다. 2026-12-20 10:52 KST 기준 **6 / 13** (아침 4 / 12 → +2).
2026-12-20 23:05 KST Cloudflare Pages 개통 → **7 / 13**.

| 채널 | 자동 발행 | 지금 상태 | 막혀 있는 원인 | 다음에 열려면 (0원 기준) |
|---|---|---|---|---|
| youtube (Haebom) | ✅ | 가동 (오늘 1) | — | — |
| telegraph | ✅ | 가동 (오늘 5, 상한) | — | — |
| indexnow | ✅ | 가동 (200 응답) | (수리) 키 파일 2개 중 f38c 로 쏨 → 403. seo_commerce 의 e6be 키를 먼저 쓰게 고쳤다 | — |
| instagram (@hamster.711739) | ✅ | 가동 (오늘 1) | — | — |
| **facebook** (머니아카이브랩) | ✅ | **가동 (오늘 6)** | 어댑터 표에 빠져 미가동처럼 보였다 → 등록 | — |
| **devto** | ✅ | **가동 (오늘 1 — 첫 실제 공개 글)** | ① API 키가 없어 RSS 수입으로만 확인하느라 '대기'였음 → **새 API 키를 발급해 Secrets `DEVTO_API_KEY` 등록** ② 첫 시도 403(빈 본문)의 원인은 `_req` 가 User-Agent 없이(urllib 기본값) 보낸 것 → 기본 UA 추가 후 201 성공 ③ RSS Import 는 정상 동작하지만 **가져온 글을 초안(Draft)으로만** 만든다(오늘 한국어 글 40여 건이 초안으로 들어옴) | (수리됨) API 키로 `published: True` 즉시 게시. 오늘 테스트: https://dev.to/moneyarchivelab/eobmu-peurompeuteu-100-imeilhoeyirogsangsepeiji-bogsayong-mk5 |
| blogger | ❌ | 대기 (OAuth 동의 1회만 남음) | 2026-12-20: Blogger API v3 사용 설정 완료(Default Gemini Project) · blogId `1279264845123114658` 확보 · 어댑터는 `GOOGLE_REFRESH_TOKEN`으로 액세스 토큰 자동 갱신 구현 | Google OAuth 동의 1회(scope `blogger`) → `BLOGGER_BLOG_ID`·`GOOGLE_REFRESH_TOKEN` Secrets 등록. 테스트 모드라 refresh token 7일 만료 |
| hashnode | ❌ | 막힘(유료) | 2026-05-13부터 API 가 Pro($5/월) 전용 — 0원 원칙 위반 | $5/월 결제만 가능 → 0원으로는 불가 |
| pinterest | ❌ | 막힘(심사 거절) | 앱·토큰 표준 접근 심사가 2026-12-17 거절됨 | 재심사 또는 사람이 직접 핀 게시(브라우저) |
| cloudflare_pages | ✅ | **가동 (오늘 1 — 첫 실제 공개 글)** | — (2026-12-20 개통) | Pages:Edit(+Workers AI) 토큰 발급 → Secrets `CLOUDFLARE_API_TOKEN`·`CLOUDFLARE_ACCOUNT_ID` 등록 · 프로젝트 `moneyarchivelab` 생성 · Direct Upload 어댑터 구현 · 첫 글 https://moneyarchivelab.pages.dev/p/20261220-62272230 · 누적 보관 `data/cloudflare-pages-site/` |
| github_pages | ⚪ (auto 아님) | 항상 가동 — 회차마다 라이브 페이지 생성·푸시 | 발행 '어댑터'가 아니라 자체 사이트라 준비(ready)만 집계 | — |
| feeds | ⚪ (auto 아님) | 항상 가동 — RSS·Atom·JSON (수리 후 회차마다 커밋) | 위와 같음(자체 피드) | — |
| blogger_mail | ⚪ (auto 아님) | 확인만 — Blogger 공개 피드 읽기 | mail-to-blogger 메일 경로는 12-02 부터 차단(5.7.0 Message blocked) | Blogger API(OAuth)가 열리면 부활 |

## 이번에 실제로 고친 것
- `publish_adapters.py`
  - `facebook` 어댑터 신규 등록(`META_ACCESS_TOKEN`·`FACEBOOK_PAGE_ID` 이미 Secrets → 가동).
  - `devto` 어댑터를 **무키 RSS 자동수입 확인형**으로 전환(키가 있으면 즉시 게시 API 로 동작).
  - `indexnow_key()` 가 루트의 다른 키 파일(f38c…)을 먼저 집어 403 이 나던 것 → `seo_commerce.INDEXNOW_KEY`(e6be…, 200) 우선.
- `live_publish.py` — `GIT_PATHS` 에 `feed.xml`·`atom.xml`·`feed.json` 추가(피드가 12-16 이후 커밋되지 않던 것).
- `external_publish.py` — RSS 자동수입 대기(DEV.to)를 실패로 기록하지 않고 note 로 남겨 파이프 경보를 울리지 않게.
- `seo_commerce.py` — sitemap 에 `en/guides/*.html` 포함.
- `en_daily_guide.py` (신규) — 하루 1편 영문 가이드 → `/en/guides/<slug>.html` + Telegraph(영문) + IndexNow + 피드(→ DEV.to RSS 수입).

## 사람 손이 꼭 필요한 것 (자동 불가)
1. Blogger OAuth 동의 1회 (Google 계정 로그인 · scope https://www.googleapis.com/auth/blogger) — API 사용 설정·blogId·리프레시 토큰 어댑터까지 끝남.
2. ~~Cloudflare **Pages 권한** 토큰 발급~~ → 2026-12-20 개통 완료.
3. Pinterest 심사 상태 확인/재신청.
4. Hashnode 는 유료 전환하지 않으면 불가(0원 원칙상 제외).
