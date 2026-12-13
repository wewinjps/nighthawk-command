# 틱톡 · 커뮤니티(Reddit 등) 자동화 가능 범위 — 실측 (2026-12-13)

기준: **공식 API·RSS·웹훅으로 로그인 없이(GitHub Actions 무인) 돌릴 수 있는가.** 로그인 없이 하는 가짜 활동·스팸 도배는 하지 않는다.

## 1. 틱톡 — ❌ 자동 게시 불가(공식 문서상 불가)

공식 문서(Content Sharing Guidelines, 2026-11-30 갱신 / Direct Post reference, 2026-11-25 갱신)에서 확인한 사실:

| 항목 | 값 |
| --- | --- |
| 미심사(unaudited) 클라이언트 게시 범위 | **SELF_ONLY(비공개) 만** |
| 미심사 클라이언트 → 공개 계정 게시 | **차단** (`unaudited_client_can_only_post_to_private_accounts`) |
| 미심사 24시간 게시 가능 사용자 | 5명 |
| 계정당 24시간 게시 상한 | 약 15건(모든 클라이언트 합산) |
| 필요한 것 | 앱 등록 + Content Posting API 제품 + Direct Post 설정 + `video.publish` 스코프 승인 + 사용자 OAuth |

**결정적 제약**: 심사를 통과해도 "우리 팀/내가 관리하는 계정에 올리는 도구"는 **허용되지 않는 사용 사례**로 명시돼 있다
("A utility tool to help upload contents to the account(s) you or your team manages. ❌").
따라서 **본인 계정 자동 업로드는 심사 대상 자체가 아니다.** 미심사 상태로는 비공개 초안만 들어가고 공개 게시는 불가능하다.

→ 틱톡은 **자동화 대상에서 제외**한다. 필요하면 사람이 앱에서 직접 올린다(우리가 만든 영상 파일은 그대로 넘겨줄 수 있다).

## 2. Reddit — △ 조건부 (승인 + 사람 규칙 준수)

| 항목 | 값(실측) |
| --- | --- |
| 접근 | **사전 승인 필요** — Responsible Builder Policy(2026-10-05 갱신): "You must request access and get explicit approval" |
| 인증 | OAuth 필수(미인증 트래픽 차단), 고유 User-Agent `platform:appid:version (by /u/name)` |
| 무료 한도 | 100 QPM per OAuth client id |
| 상업적 이용 | **서면 승인 필요** |
| 금지 | 여러 서브레딧에 **같은/유사 문구 자동 게시**(스팸), 투표·카르마 조작, 앱 계정 혼용 |

→ 자동화할 수 있는 것: **읽기(모니터링)** — 공개 RSS(`/r/<sub>/.rss`, 키 불필요)로 주제·반응 수집은 지금도 가능.
→ 게시: 승인된 OAuth 앱과 서브레딧별 규칙이 있어야 하고, **같은 문구를 여러 곳에 뿌리면 정책 위반**이다. 우리 카드 문안은 채널별로 다시 써야 한다.
→ 제안: Reddit은 **모니터링·반응 수집**만 무인으로 돌리고, 게시는 승인된 앱 + 사람 확인 후 1건씩.

## 3. 그 밖의 커뮤니티 — 무인 가능/불가

| 채널 | 무인 가능? | 근거·방법 |
| --- | --- | --- |
| **Telegraph** | ✅ 즉시 | 공식 API, 로그인·캡차 없음 — `publish_adapters.telegraph` 로 이미 글 발행 중 |
| **IndexNow(Bing·Yandex)** | ✅ 즉시 | 키 파일 소유 증명만 — `publish_adapters.indexnow_ping` |
| **RSS/Atom/JSON Feed** | ✅ 즉시 | 우리 사이트 피드 자동 갱신 |
| **Pinterest** | ⏸ | v5 API 토큰 필요 + Trial/Standard 심사(현재 `consumer type not supported` 401) |
| **Instagram** | ✅ | Graph API 연결 완료(하루 2건) |
| **Facebook 페이지** | ✅ | 2026-12-13 `pages_manage_posts` 확보 → 게시 가능 |
| **Threads** | ⏸ | 앱·권한·콜백 URL 준비 완료, **Threads 테스터 초대 수락 1단계** 남음 |
| **YouTube 4채널** | 1/4 | Haebom 만 토큰, 나머지 3채널 계정별 OAuth 필요 |
| **네이버 블로그·티스토리** | ❌ | 공식 글쓰기 API 없음(캡차·로그인) → 사람이 올린다. 대신 Blogger 메일 게시로 대체 |
| **당근·중고나라** | ❌ | 공식 API 없음, 로그인 필수 → 자동화 금지(계정 제재) |
| **디스코드** | ✅(웹훅) | 서버 웹훅 URL만 있으면 무인 공지 가능 |
| **텔레그램** | ✅(봇) | 봇 토큰만 있으면 무인 공지 가능 |
| **X(트위터)** | ⏸ | 무료 API 등급이 쓰기 불가(유료) — 계정 연결은 되어 있으나 게시 API 미보유 |

## 4. 결론(실행 순서)

1. **지금 무인으로 실제 나가는 곳**: 인스타 · 페이스북(신규) · 유튜브 Haebom · Blogger 메일 게시 · Telegraph · IndexNow · 우리 사이트 피드.
2. **한 단계만 더 하면 되는 곳**: Threads(테스터 수락) · 유튜브 3채널(계정별 OAuth) · Pinterest(심사).
3. **자동화하지 않는 곳**: 틱톡(정책상 본인 계정 게시 도구 불가) · 네이버·티스토리·중고거래(API 없음).
4. 커뮤니티 확장은 Reddit 읽기 모니터링부터(공개 RSS) — 게시는 승인·규칙 확인 후.
