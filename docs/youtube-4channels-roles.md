# 유튜브 4채널 역할 고정 · 마음백과 판매 연동 · 인스타 부계정 릴스 규칙 (2026-12-14)

대표 지시(2026-12-14 19:58)를 저장소에 영구 반영한 기록이다. 코드는 이 문서의 규칙을 기준으로 돈다.

## 1. 채널 역할 (고정)

| 채널 | 핸들 | 계정 | 역할 | 오늘부터의 실행 규칙 |
| --- | --- | --- | --- | --- |
| **Haebom Studio** | `@haebom.studio` | wewinjps@gmail.com | **공모전 출품작 전용** | 공모전·해커톤 제출 영상만 올린다. 일상 콘텐츠·쇼츠 정기 발행 없음. `contest_only: true` |
| **해피트리Music** | `@해피트리music` | wewinjps100458@gmail.com | **수면·명상·힐링 롱폼 + 연관 쇼츠** | 30분 트랙 × 6 = 3시간 재생목록을 꾸준히 올리고, 롱폼으로 유입을 끄는 쇼츠를 계속 낸다 |
| **ELYSIAN SOUND** | `@elysian1004music` | vudtpvudtp@naver.com | **3~4분 트렌디 창작곡(롱폼) + 훅 쇼츠** | 곡은 `music` 명령으로 100% 새로 생성, 영상은 `scripts/song_video.py` 로 롱폼 + 쇼츠 동시 제작 |
| **마음백과** | `@maeumbaekgwa` | wewinjps1@gmail.com | **1분 생활심리·명저 인사이트 → 도서·전자책 즉시 구매 연동** | 영상 CTA 장면 + 설명란 + 고정 댓글이 **같은 구매 링크**를 쓴다 |

채널별 컨셉·색·폰트·오디오·문안 규칙의 단일 출처는 `data/youtube-channels.json` 이고, 이 문서의 표는 요약이다.

## 2. 마음백과 — 책·전자책이 영상에서 바로 팔리게

대표 지시: *"맘페카 같은 경우에는 책하고 연동해서 바로 판매도 이루어질 수 있게끔 설계를 해야 되겠지."*

한 편이 완성되는 조건(코드로 강제):

1. **영상 안 CTA 장면** — `book_shorts.build_script()` 가 `kind: "cta"` 장면을 한 장 더 넣고, `render_book_slide()` 가 책 카드·구매 장면에 **금색 구매 버튼**(`지금 구매 ↓ 설명란 · 고정 댓글`)을 그린다.
2. **설명란** — `_book_cta()` 가 ①자체 전자책 바로 구매(있으면) ②책 구입·목록(리틀리) ③쿠팡 도서 검색 ④제휴 고지 순으로 넣는다.
3. **고정 댓글** — `book_comment()` 가 설명란과 **같은 링크**를 댓글창에 남긴다(인스타·틱톡은 캡션 링크가 안 눌리므로 첫 댓글이 동선).
4. **책별 링크** — `data/book-bank.json` 의 `ebook` 블록이 그 책의 자체 전자책 상품을 가리킨다. 지금 연결된 것: `bk-shortlife`(세네카) → `ct-seneca`(인생은 왜 이렇게 짧은가 완역, 9,900원, `https://ctee.kr/item/store/122043`). 나머지 책은 `shop.html` 전체 목록으로 보낸다.
5. **제휴 고지** — 쿠팡 도서 검색 링크는 제휴이며, 고지 문구가 설명란·댓글에 고정으로 들어간다.

## 3. ELYSIAN — 저작권·상업화 검토 결과

- **곡 생성 경로**: `music` 명령(자체 생성 모델). 외부 음원·샘플·커버를 쓰지 않으므로 유튜브 Content ID·저작권 클레임 대상이 없다.
- **권리**: 생성된 곡은 대표(사용자)가 채널 운영 목적으로 자유롭게 쓰고 **상업화(광고 수익·유료 판매·OST 사용)** 할 수 있다. 곡마다 생성 프롬프트·가사·파일을 `deliverables/` 에 남겨 제작 이력을 증빙한다.
- **하지 않는 것**: 스톡 음원 사이트에 음원 자체를 재판매(재라이선스)하는 행위. 생성 서비스 약관상 재판매 조항을 확인하기 전까지 보류한다. (지금 파는 것은 **영상·음원 파일이 아니라 채널 콘텐츠와 광고 수익**이다.)
- **영상**: `scripts/song_video.py` — 생성 이미지 + 천천히 움직이는 카메라 + 타이틀/엔드 카드, 오디오는 `loudnorm(-14 LUFS, TP -1dB)` 통과. 롱폼 1920×1080, 쇼츠 1080×1920(훅 32초).

## 4. 해피트리Music — 롱폼 파이프라인

`scripts/longform_ambient.py`

```
python3 scripts/longform_ambient.py --minutes 30 \
  --title "3 AM Rain — Sleep in 30 Minutes" --style ambient_night --out <폴더>
```

- 5분 베드를 서로 다른 시드로 합성 → 2초 크로스페이드로 30분 연결(끊김 0).
- 화면은 2400×1350 그림을 아주 느리게 훑는 crop 이동(정지 영상 아님). 5분 조각으로 인코딩 후 concat — 한 번에 30분을 인코딩하면 프로세스가 죽는 것을 실측으로 확인했다.
- 30분 트랙 6편이 모이면 `3 Hours Rain` 재생목록으로 묶는다. 쇼츠는 기존 `scripts/yt_channels.py` 라인이 계속 담당한다.

## 5. 인스타 부계정 `@hamster.711739` — 고급 카드형 릴스

- **개인 계정 `@ps._.1982` 는 손대지 않는다.** 부계정만 쓴다.
- **형식**: `scripts/ig_reels.py` — 검정·금색 팔레트, 얇은 선, 큰 제목 한 줄, 작은 정보 한 줄. 4장면(훅 → 이유 → 가격 → 프로필 링크) 12초, 자체 생성 BGM.
- **대상 상품**: `deals.html` 카드 id(쿠팡 파트너스 단축 링크). 예: `dk07` 스타벅스 홀빈 8,510원.
- **고지**: 화면 하단 + 캡션에 `쿠팡파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.` 고정.
- **발행**: `social_publish.instagram_publish_reel(video_url, caption, comment)` — 영상은 저장소 Pages 의 공개 URL 이어야 한다(`reels/` 폴더에 올리고 push → `https://wewinjps.github.io/nighthawk-command/reels/<파일>`).
- **상한**: 인스타 하루 2건(`data/platform-rate-guard.json`). 상한에 걸리면 실제 게시하지 않고 **다음 슬롯 1순위**로 대기열(`data/ig-reels-queue.json`)에 넣는다.

## 6. 업로드 토큰 현황 (2026-12-14 20:40 실측)

| 채널 | 토큰 env | 상태 |
| --- | --- | --- |
| Haebom Studio | `YOUTUBE_REFRESH_TOKEN` | **연결됨** — `force-ssl` 포함 (2026-12-21 재동의) |
| 해피트리Music | `YOUTUBE_REFRESH_TOKEN_HAPPYTREE` | **연결됨** — 2026-12-21 `wewinjps100458@gmail.com` OAuth (영상 23편) |
| ELYSIAN SOUND | `YOUTUBE_REFRESH_TOKEN_ELYSIAN` | 없음 — `vudtpvudtp@naver.com` Google 로그인 미보유(비밀번호 없음) |
| 마음백과 | `YOUTUBE_REFRESH_TOKEN_MAEUM` | **연결됨** — `force-ssl` 포함 (2026-12-21 재동의, 영상 11편) |

OAuth 는 **각 채널의 Google 계정으로 1회 동의**해야 한다(클라이언트는 Haebom 과 동일: `621484276433-…apps.googleusercontent.com`, 리디렉션 `https://developers.google.com/oauthplayground`). 2026-12-21 기준 앱 게시 상태는 **프로덕션(미인증)** 이라 refresh token 7일 만료는 없다. 스코프는 `youtube.force-ssl` + `youtube.upload` + `youtube.readonly` 3개를 한 번에 요청한다. 동의 절차: 인증 URL을 브라우저로 열어 해당 계정 선택 → 동의 → 리디렉션된 `code` 를 `https://oauth2.googleapis.com/token` 에서 교환 → `refresh_token` 을 GitHub Secrets 의 위 env 와 vault 에 등록.
