# 💚 네이버 쇼핑 커넥트 · 애드포스트 제휴 링크 슬롯 (2026-12-23)

- 원본: `data/naver-affiliate-slots.json`
- 검증기: `scripts/naver_affiliate_slots.py --check`
- 자체 점검: `scripts/test_naver_affiliate_slots.py` (preflight `네이버 제휴 슬롯` 이 매 회차 실행)

## 왜 빈 슬롯만 준비했나

2026-12-22 저녁 대표가 네이버 **쇼핑 커넥트(브랜드 커넥트)** 와 **애드포스트**에 가입했고,
2026-12-23 08:06 KST 로그인은 네이버 보안 캡차(가상 영수증)에서 멈춰 있다.
로그인 전에는 상품·수수료·링크를 확인할 수 없으므로 **추정 링크를 만들지 않는다** — 빈 슬롯과 스키마만 둔다.

## 현재 상태 (2026-12-23 08:35 KST)

- **nv-01 (N01) — 첫 실데이터 `verified`**: 스테나 하토 레인 초음파 가습기 (1L · 사용면적 10㎡) · 링크 `https://naver.me/FIcDPbAe`
  - 원글: `https://m.blog.naver.com/vudtpvudtp/224527141902` (증거로만 기록 — 블로그 글 자동 발행·수정 없음)
  - 실측: `https://naver.me/FIcDPbAe` → HTTP 307 → `https://brandconnect.naver.com/affiliates/1030734147632096?channelProductNo=13832672019` → 200
  - 가격은 확인 전이라 `null` (추정 금지)
- nv-02 … nv-12: 빈 슬롯 11개 (`status: empty`, url·title·price null)
- 필수 대가성 문구: "이 포스팅은 네이버 쇼핑 커넥트 활동의 일환으로, 판매 발생 시 수수료를 제공받습니다."

## 스키마

| 필드 | 내용 |
|---|---|
| `id` / `code` | `nv-01`…`nv-12` / `N01`…`N12` — 재사용·재번호 금지 (쿠팡 링크 허브 1~18 과 안 겹침) |
| `program` | `naver_shopping_connect` |
| `status` | `empty` · `pending` · `verified` |
| `url` | 실제 발급된 네이버 제휴 링크만 (네이버 도메인 외 차단) |
| `verified_at` / `evidence` | `verified` 는 url + 시각 + 증거 3박자 |
| `disclosure` | 쇼핑 커넥트·애드포스트 대가성 고지 문구 |
| `adpost` | 메일 인증키 수신 시각·인증 완료 여부·미디어 등록 상태 |

## 규칙

1. `status=empty` 슬롯은 `url`·`title`·`price` 모두 `null` — 화면에 노출하지 않는다.
2. `status=verified` 는 url + `verified_at` + `evidence`, url 호스트는 `naver.me` · `brandconnect.naver.com` · `shopping.naver.com` 등 네이버 도메인만.
3. 네이버 블로그 자동 포스팅은 하지 않는다 — 대표가 '버드'로 직접 작성. 이 파일은 링크 데이터만 보관한다.
4. 애드포스트는 미디어 등록·심사 상태만 기록한다 — 자동 결제·클릭 유도 문구 금지.
5. 쿠팡 링크 허브(`captain-command/links/items.json`) 와 섞지 않는다 — 허브에 붙일 때는 `nv-` 접두의 별도 구역(또는 별도 페이지)으로만.
