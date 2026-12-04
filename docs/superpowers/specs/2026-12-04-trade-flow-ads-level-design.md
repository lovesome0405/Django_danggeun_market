# 거래 상태 · 고블린 광고 · 나의 당근 · 후기와 레벨 설계

- 작성일: 2026-12-04 / 제출 기한: 2026-12-05
- 순서: A 거래 상태 → ① 고블린 광고 → B 나의 당근 → C 후기 + 레벨 (하나 끝날 때마다 커밋)

## 의도

- 완성도: 중고거래의 시작(등록·채팅)만 있고 끝(예약·완료·후기)이 없던 흐름을 완성한다.
- 창의성: 고블린으로 모은 당근페이를 **판매자 광고**에 쓰게 해 "모으기 → 쓰기" 경제를 닫는다.
- 신뢰: 매너온도 대신 인벤식 **레벨**(경험치와 재화 분리, 하루 한도, 감점)을 둔다.

## 결정 출처

| 항목 | 결정 |
|---|---|
| A + ① 먼저, 이어서 B, C | 주상 |
| 매너온도 → 게임식 레벨, 인벤 참고 | 주상 |
| 경험치 = 거래 + 활동(2안) | 주상 |
| 그 외 수치·화면 구성 | Claude 제안, 주상 이견 없음 |

## 기존 DB와의 관계 (Supabase에서 확인)

- `jmarket_product`에 `status`(selling/reserved/sold, 기본 selling), `reserved_buyer_id`(auth_user FK, null 허용)와
  CHECK 제약 `product_status_buyer_consistent`(selling ⇔ 구매자 없음), `product_no_self_buyer`가 이미 있다.
  → 같은 이름·의미로 재사용. 마이그레이션은 **없을 때만 추가**(PostgreSQL `IF NOT EXISTS`, 그 외 DB는 일반 AddField).
- `jmarket_review`가 이미 있다 → 후기 테이블은 `jmarket_tradereview`.

## A. 거래 상태

- `Product.status` (selling/reserved/sold), `Product.reserved_buyer` (FK User, null)
- 판매자만 변경. 채팅방에서 [예약중으로] [거래완료] → 구매자 = 그 채팅방 구매자.
  상세 화면에서 [판매중으로 되돌리기].
- 목록 카드 배지(예약중/거래완료), 목록 필터 `hide_sold=1`(거래완료 숨기기).
- 거래완료 상품은 새 채팅 시작 불가(기존 채팅방은 유지).

## ① 고블린 광고

- 판매중인 내 상품에 광고 구매: **500원 → 노출 5회**. `PayTransaction(kind=ad, amount=-500)`.
- `GoblinAd(product, seller, shows_left, shows, catches, created_at)`
- 고블린 출현 시: 다른 사람의 판매중 상품 광고 중 `shows_left > 0`인 것을 오래된 순으로 1개 골라
  `shows_left -1, shows +1`, `GoblinSpawn.ad`에 연결. 응답에 상품 `{id, title, price, image_url, url}`.
- 정산 성공 시 `catches +1`, 알림에 "상품 보러가기".
- 보상은 평소와 같다(시스템 지급). 광고비는 소멸.
- 상세 화면(판매자): 광고 구매 버튼, 노출/잡힘 현황.

## B. 나의 당근 `/me/`

- 레벨 카드, 판매내역(판매중/예약중/거래완료 탭), 구매내역(내가 구매자인 거래완료), 관심목록, 당근페이 링크.

## C. 거래 후기 + 레벨

- `TradeReview(product, reviewer, reviewee, rating[best/good/bad], praise_time, praise_kind, praise_desc, comment)`,
  (product, reviewer) 유일. 거래완료 상품의 판매자↔구매자만 작성.
- `UserLevel(user 1:1, exp)`, `ExpLog(user, kind, amount, memo, created_at)`
- 경험치

| 행동 | EXP | 한도 |
|---|---|---|
| 거래완료 (판매자·구매자 각각) | +30 | 상품당 1회 |
| 받은 후기: 최고예요 / 좋아요 / 별로예요 | +40 / +20 / **−30** | 후기당 1회 |
| 받은 칭찬 항목 1개 | +5 | |
| 출석 (하루 첫 방문) | +5 | 하루 1회 |
| 판매글 등록 | +2 | 하루 5회 |

- 경험치는 0 아래로 내려가지 않는다. 고블린은 경험치 없음(재화와 신뢰 분리).
- 레벨: Lv.N 누적 EXP = 25·N·(N−1). 최대 Lv.30.
- 단계: 씨앗(1~4) → 새싹(5~9) → 당근(10~14) → 큰당근(15~19) → 황금당근(20+). 직접 만든 배지, 단계마다 화려해짐.
- 표시: 상세 판매자 정보, 채팅 상대, 나의 당근(진행 막대 + 경험치 내역).

## 비목표

- 인벤 아이콘·명칭 사용, 이미지 여러 장, 카테고리, 학교 기능
