# 🌐 SNS 옴니버스 · 친밀 댓글 자동화 (2026-12-21 대표 지시 #57009)

> "유튜브 및 틱톡·인스타·그외 전부 … 자동화업로드, 팔로우 유입을 위한 댓글작업으로 다들 팔로우하게
> 친밀한 영상에 맞는 댓글작업"
>
> 원칙: **0원 · 공식 API만 · 스팸/봇 제재 0건 · 100% 자체 창작 · 개인정보 0건**
> 실측으로 확인한 것만 '자동'이라고 부른다. 키·심사가 없으면 **1클릭 게시 큐**로 보낸다.

## 1. 지금 실제로 되는 것 (2026-12-21 23:30 KST 실측)

### 1-1. 채널별 자동 업로드 현황

| 채널 | 실제 방식 | 지금 상태 | 더 필요한 것(정확히) |
| --- | --- | --- | --- |
| **YouTube 쇼츠(9:16)** | `yt-channels.yml` · `social_dispatch` · `sns_omnibus` | ✅ **자동** (Haebom Studio 토큰, `youtube.force-ssl` 재동의 완료 2026-12-21) | — |
| **YouTube 마음백과** | `yt-channels.yml`(업로드)·`sns_omnibus` | ✅ **자동** (토큰 `YOUTUBE_REFRESH_TOKEN_MAEUM`, 2026-12-21 `youtube.force-ssl` 재동의 완료 → 댓글 응대·CTA 도 가능) | — |
| **YouTube 롱폼(16:9) — 해피트리Music** | `yt-channels.yml`(롱폼)·`sns_omnibus` | ✅ **자동** (`YOUTUBE_REFRESH_TOKEN_HAPPYTREE` 2026-12-21 등록·force-ssl 완료) | — |
| **YouTube 롱폼(16:9) — Elysian** | `yt-channels.yml`(롱폼) | ⛔ 토큰 없음 | Elysian 계정 OAuth 1회 → `YOUTUBE_REFRESH_TOKEN_ELYSIAN`(vudtpvudtp@naver.com) 등록 |
| **Instagram 릴스(@hamster.711739)** | Graph API (`instagram_publish_reel`) — `social_crosspost` 가 카드형 게시 중, 옴니버스가 `reels/omni-*.mp4` 를 릴스로 게시 | ✅ **자동** (`META_ACCESS_TOKEN`+`IG_USER_ID` 등록됨) | 댓글 답글·첫 댓글 쓰기는 **`instagram_manage_comments` 권한 추가 후 토큰 재발급** (현재 댓글 읽기만 됨) |
| **Facebook 페이지(머니아카이브랩)** | Graph API `pages_manage_posts` — `social_crosspost` 가 하루 6건 자동 게시 중 | ✅ **자동** (글·이미지) | 댓글 읽기 `pages_read_user_content` · 댓글·답글 쓰기 `pages_manage_engagement` 권한 추가 후 토큰 재발급 · 동영상 직접 업로드는 어댑터 추가 필요 |
| **Threads** | `THREADS_ACCESS_TOKEN` 있으면 자동, 없으면 1클릭 큐 | 📋 **1클릭 큐** (토큰 없음) | Threads 테스터 초대 수락 → 사용자 토큰 60일 발급 → `THREADS_ACCESS_TOKEN`·`THREADS_USER_ID` 등록 (docs/social-channels.md §2 절차) |
| **TikTok(@dangahunter_kr)** | TikTok Content Posting API는 개발자 앱 **감사(audit) 통과 후에만** 공개 게시 가능 | 📋 **1클릭 큐** | TikTok 개발자 앱 등록 + Content Posting API 감사 통과 → `TIKTOK_ACCESS_TOKEN`·`TIKTOK_CLIENT_KEY`·`TIKTOK_CLIENT_SECRET` (+ 감사 확인 `TIKTOK_AUDIT_OK=1`). 감사 전에는 비공개·자기계정 전용 게시만 가능해 자동 업로드를 켜지 않는다 |
| **X(트위터)** | X API 토큰 없음(현재 X 연결은 읽기 전용) | 📋 **1클릭 큐** | X 개발자 앱 토큰 `X_ACCESS_TOKEN`·`X_ACCESS_TOKEN_SECRET` |
| **Pinterest** | Pinterest API v5 — 앱 **Trial/Standard 액세스 심사 대기**(2026-12-17 확인) | 📋 **1클릭 큐** | 심사 통과 후 `PINTEREST_ACCESS_TOKEN`(+ `data/sns-funnel.json` 의 `pinterest_board_id`) 등록 |

### 1-2. 댓글 자동화 현황 (실측)

| 채널 | 댓글 읽기 | 댓글·답글 쓰기 | 근거(실호출) |
| --- | --- | --- | --- |
| YouTube Haebom Studio | ✅ `commentThreads.list` 200 | ✅ `comments.insert`·`commentThreads.insert` 가능(force-ssl 스코프 보유) | 토큰 scope `youtube.force-ssl`+`youtube.readonly`+`youtube.upload`, 최신 영상 댓글 조회 200 |
| YouTube 해피트리Music | ✅ `commentThreads.list` 200 | ✅ force-ssl 스코프 보유 | 2026-12-21 토큰 등록·재동의 완료 (조회 200, 내 첫 댓글 1건은 내 채널 댓글이라 건너뜀) |
| YouTube 마음백과 | ✅ `commentThreads.list` 200 | ✅ force-ssl 스코프 보유 | 2026-12-21 `force-ssl` 재동의 완료(이전엔 403 `insufficient authentication scopes` 였음) |
| YouTube Elysian | — | — | `YOUTUBE_REFRESH_TOKEN_ELYSIAN` 없음 → OAuth 1회 필요 |
| Instagram | ✅ `GET /{media}/comments` 200 | ⛔ `instagram_manage_comments` 권한 없음 | 토큰 granted: `instagram_basic`·`instagram_content_publish`·`pages_show_list`·`pages_read_engagement`·`pages_manage_posts`·`public_profile` (게시물 댓글 수 0 — 첫 댓글 시도가 권한 부족으로 조용히 실패하던 것 확인) |
| Facebook 페이지 | ⛔ `(#10) pages_read_user_content` 필요 | ⛔ `pages_manage_engagement` 필요 | Graph `GET /{post}/comments` → 400 |
| Threads | — | — | 토큰 없음 |

**고정(pin)에 대한 정직한 한계**: YouTube Data API v3 에는 댓글 고정 명령이 **없다**(Studio UI 전용).
그래서 엔진은 ① 첫 댓글을 API로 자동 게시하고, ② 장부에 `pin_manual: true` · `pin_url`(댓글 딥링크)을 남기고
결과에 "Studio에서 고정 1클릭" 안내를 출력한다.

### 1-3. 실증 기록 (2026-12-21 23:28~23:33 KST · GitHub Actions 실제 실행)

- 워크플로 `SNS Omnibus` (id 462600676) 를 3회 수동 dispatch 해 실호출을 확인했다(모두 success, 기록 커밋·푸시 성공).
- PART A — 내 채널 고정 CTA 댓글 **9개 게시 완료**(유튜브 3채널 각 3영상):
  - Haebom Studio `QkXzq9pXVTc` · `jBw5rnx_LE0` · `2yu_Phb5r_s`
  - 해피트리Music `tgdAyql-sXw` · `rQ26piK63rI` · `4ovM4yQpkTk`
  - 마음백과 `9vpMqTcDaZE` · `xHaJZnGVLJo` · `3LyEkzkKZ3s`
  - 문안 예: “Q. 오늘 영상 3가지 중 제일 먼저 해볼 건 몇 번이에요? / 다음 편은 ‘앱 3개로 끝내는 정리’ 예정이에요. /
    👉 다음 편도 놓치지 않게 구독 + 알림 한 번만 눌러두세요!” (`_next_teaser` 가 채널 문안 목록에서 실제 다음 편 제목을 찾아 넣음)
  - 모든 CTA 댓글에 `pin_manual: true` · `pin_url`(댓글 딥링크) 기록 — 유튜브 API 는 고정(pin) 미지원, Studio 에서 1클릭.
  - 첫 실행에서 기록 커밋이 누락되던 버그(없는 경로 포함 시 git add 통째 실패)를 발견해 수정했고,
    재실행에서 기존 CTA 댓글을 감지해 장부에 채택(중복 게시 0건)하는 멱등성까지 확인했다.
- PART A — 시청자 댓글 답글 0건: 현재 3채널 영상에 **시청자 댓글이 아직 없음**(해피트리 최신 댓글 1건은 채널 본인 첫 댓글이라 제외).
  답글 생성·게시 로직은 자체 점검 69항목(질문·경험·칭찬·유머·짧은 댓글 의도별 응답, 링크·금지어 폴백, 영상당 1회·재실행 중복 0)으로 검증.
- PART A — 권한 부족은 장부에 그대로 기록: 인스타 `댓글 HTTP 400 (#10) Application does not have permission`(→ `instagram_manage_comments`),
  페이스북 `댓글 조회 HTTP 400 (#10) pages_read_user_content`, 스레드·엘리시안 토큰 없음.
- PART B — 외부 인기 영상 소통 댓글 **초안 5건**(하루 상한) 생성·승인대기(자동 게시 0건). 예:
  - “불평 대신 덕분입니다, 고맙습니다 같은 감사를 선택해야겠어요 ☘️” (운이 트이는 사람들의 말버릇 · 70,456회)
  - “소비로 스트레스를 푸는 습관부터 당장 고쳐야겠네요. 뇌를 바꾸려면 환경부터 바꿔야 한다는 말이 뼈를 때립니다 💸” (가난을 벗어나지 못하게 만드는 습관 3가지 · 32,183회)
  - “모델별 답변 비교랑 AI 체험형 콘텐츠까지 무료라니 당장 써봐야겠네요 🤖” (EBS AI이솦 · 90,989회)
- 옴니버스 분배 — **실제 1건 끝까지 완주**(마음백과 「싸움이 커지는 건 말투 때문입니다 — 비폭력대화」, yt-channels 업로드 직후 자동 등록):
  - YouTube: 기존 업로드 유지(`https://youtu.be/QQlnJm-G0Nc`)
  - Instagram 릴스 자동 게시: **https://www.instagram.com/reel/DhNwkGBKs2z/** (reels/omni-*.mp4 → 공개 URL 확인 후 Graph API 릴스)
  - Facebook 페이지 자동 게시: https://www.facebook.com/1507113559152434_122107192101581643
  - 1클릭 게시 큐 4건 생성(승인대기): TikTok · X · Threads · Pinterest — `data/sns-omnibus-board.md` 에 복사용 문안·게시 화면 주소
  - 참고: GitHub Pages 반영이 늦어 reels URL 이 404 일 때는 raw URL(206 Partial Content 허용) 로 폴백하는 것을 실제로 확인.
- 채널 현황(워크플로 실행 로그): ✅ 자동 = YouTube 쇼츠 · YouTube 롱폼 · Instagram 릴스 · Facebook 페이지 /
  📋 1클릭 큐 = Threads · TikTok · X · Pinterest.

## 2. 구조

```
data/sns-funnel.json          유입 퍼널 템플릿 — 링크(리틀리·Gumroad·자사 앱·본채널) · 채널 규격 · 고정 CTA 문안 · 대가성 고지
data/sns-omnibus-queue.json   옴니버스 대기열 — 영상 자산 1개(제목·캡션·해시태그·화면비·reels 경로·이미 올라간 채널)
data/sns-omnibus-ledger.json  분배 기록(자동 게시 성공/실패·URL)
data/sns-omnibus-outbox.json  1클릭 게시 큐(TikTok·X·Pinterest·Threads/IG 권한 전 등) — 완성 문안·영상 링크·게시 화면 주소
data/sns-omnibus-board.md     1클릭 게시 보드(사람이 그대로 복사해 붙여넣는 문서)
data/sns-omnibus-status.json  채널별 연결 현황(자동 vs 1클릭 큐) + 오늘 게시 수
data/social-comment-policy.json  댓글 한도·금지어·LLM 설정
data/social-comment-ledger.json  답글·CTA 기록(중복 방지·하루 상한 계산)
data/social-comment-drafts.json  외부 영상 소통 댓글 '초안'(승인대기) — 자동 게시 아님
data/social-comment-drafts.md    승인 대기 초안 문서

scripts/sns_omnibus.py            한 영상 → 채널별 규격 분배(자동 API / 1클릭 큐) + 현황
scripts/social_comment_engine.py  PART A(내 채널 맞춤 답글·고정 CTA 자동) + PART B(외부 소통 초안·승인)
.github/workflows/sns-omnibus.yml 2시간 주기 + 수동 dispatch
```

### 흐름
1. `social_dispatch.publish_youtube()` · `yt_channels.publish()` · `maeum_queue.process()` · TOP50 쇼츠가 업로드 성공 시
   `sns_omnibus.register_from_video()` 를 호출 → mp4를 `reels/omni-*.mp4` 로 복사하고 대기열에 등록
   (같은 회차 커밋에 포함 → 다음 옴니버스 회차가 공개 URL `SITE/reels/…` 확보).
   ※ Haebom Studio 는 공모전 출품작 전용이라 옴니버스 등록에서 제외(마음백과·해피트리·Elysian·social_dispatch 만).
2. `sns-omnibus.yml` (2시간마다) →
   - `sns_omnibus.py --live`: 9:16 자산은 YouTube 쇼츠·Instagram 릴스·Facebook·TikTok·X·Threads·Pinterest,
     16:9 자산은 YouTube 롱폼·Facebook·X·Threads 로 규격을 바꿔 보낸다.
     키가 연결된 채널은 공식 API 자동 업로드(하루 상한·간격은 `platform_rate_guard`, 일시중지 스위치 준수),
     나머지는 outbox(1클릭 큐).
   - `social_comment_engine.py --live --part a`: 최근 영상 3개·미디어 3개의 시청자 댓글에
     댓글 단어를 집어 맞춤 답글(무료 LLM 우선 → 문맥 규칙 폴백) + 영상당 1회 참여형 고정 CTA 댓글 게시.
   - `social_comment_engine.py --part b`: 동종 인기 영상(검색 상위·조회수 1만+)의 제목·설명을 읽고
     **소통 댓글 초안**만 만들어 '승인대기'로 저장(하루 5건 상한). 자동 게시 0건.
3. 기록은 워크플로가 자동 커밋한다.

## 3. 안전 설계 (제재 0건)

- **내 채널 응대(PART A)만 자동 게시**. 타인 채널 댓글(PART B)은 API로도 보낼 수 있지만
  봇 대량 댓글은 유튜브·인스타·틱톡 모두 스팸/섀도밴 제재 대상이라 **초안 → 대표 승인 → 1건씩**만 게시한다.
- 댓글·CTA·외부 초안 모두 발행 전 `safety_ok()` 를 통과해야 한다:
  링크(http)·전화·이메일·홍보/도배 금지어(피클·친추·추천코드·카톡·텔레그램·구독/팔로우(답글)·제 채널 등) 0건,
  길이 상한(답글 200자·외부 220자), 이모지 상한, `content_policy`·`security_gate` 게이트.
  고정 CTA 에서는 구독/팔로우 유도만 허용(링크 금지).
- 댓글 한도(`data/social-comment-policy.json`): 답글 유튜브 25/일·인스타 12·페이스북 8, 영상당 8,
  1회 유튜브 5·인스타 3, CTA 8/일, 외부 초안 5/일.
- 같은 댓글에 두 번 답글 금지(장부 `replied`), 같은 영상에 CTA 두 번 금지(장부 `cta`),
  이미 내가 답글 단 스레드는 건너뜀. 같은 문구 지문 중복도 차단.
- `data/social-upload-pause.json` 있으면 옴니버스·댓글 모두 게시 중지.
- 실제 게시는 GitHub Actions 안에서만(`NH_SOCIAL_ALLOW_LOCAL=1` 로컬 예외 시험용).
- 업로드 하루 상한·간격·같은 문구 도배 차단은 기존 `platform_rate_guard` 를 그대로 통과한다.
- 유튜브 API 쿼터: 조회 1~5 units, 댓글/답글 쓰기 50 units, 검색 100 units — 한도 내에서만 소량 처리.

## 4. 사용

```
python3 scripts/sns_omnibus.py --status              # 채널 연결 현황(자동 vs 1클릭 큐) + 오늘 수
python3 scripts/sns_omnibus.py --dry-run             # 무엇이 어디로 나갈지만 확인
python3 scripts/sns_omnibus.py --live --max 2        # 실제 분배(Actions 안에서만)
python3 scripts/sns_omnibus.py --board               # 1클릭 게시 보드(MD) 재생성
python3 scripts/sns_omnibus.py --ingest --live --max 2   # 최근 유튜브 업로드 기록을 대기열로 가져와 분배(선택)

python3 scripts/social_comment_engine.py --status
python3 scripts/social_comment_engine.py --dry-run --part all
python3 scripts/social_comment_engine.py --live --part a --max-replies 5
python3 scripts/social_comment_engine.py --part b --drafts 3
python3 scripts/social_comment_engine.py --approve cd-20261221-xxxx --live   # 대표 승인된 초안 1건만

python3 scripts/test_sns_omnibus.py            # 자체 점검(네트워크 0회)
python3 scripts/test_social_comment_engine.py  # 자체 점검(네트워크 0회)
```

## 5. 승인·개통 체크리스트 (사람 1회)

1. ~~YouTube 마음백과 force-ssl 재동의~~ — 2026-12-21 완료(`YOUTUBE_REFRESH_TOKEN_MAEUM` 갱신됨).
2. ~~해피트리Music OAuth~~ — 2026-12-21 완료(`YOUTUBE_REFRESH_TOKEN_HAPPYTREE` 등록됨). **Elysian OAuth 1회만 남음** → `YOUTUBE_REFRESH_TOKEN_ELYSIAN`.
3. **Meta 앱**: `instagram_manage_comments`(IG 댓글) · `pages_manage_engagement`(FB 댓글·답글) ·
   `pages_read_user_content`(FB 댓글 읽기) 추가 → 시스템 사용자 토큰 재발급 → `META_ACCESS_TOKEN` 갱신 →
   인스타·페이스북 댓글 응대 자동 개통(현재는 댓글 읽기/게시 실패 사유를 장부에 기록하고 건너뜀).
4. **Threads 테스터 초대 수락 → 토큰 발급** → `THREADS_ACCESS_TOKEN`·`THREADS_USER_ID` 등록.
5. **Pinterest 심사 통과** → `PINTEREST_ACCESS_TOKEN` + `sns-funnel.json` `pinterest_board_id`.
6. **TikTok Content Posting API 감사 통과**(선택) → 토큰 등록 + `TIKTOK_AUDIT_OK=1` (그 전까지 1클릭 큐).
7. **X API 토큰**(선택) → `X_ACCESS_TOKEN`·`X_ACCESS_TOKEN_SECRET` (그 전까지 1클릭 큐).

> 업로드 시 `status.containsSyntheticMedia: true` 는 `social_publish.youtube_upload()` 기본값으로 자동 포함된다(2026-12-21 대표 지시).
