# 거래 상태 · 고블린 광고 · 나의 당근 · 후기/레벨 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 거래를 끝까지(예약→완료→후기) 이어지게 하고, 당근페이 소비처(고블린 광고)와 인벤식 레벨을 더한다.

**Architecture:** 규칙은 서비스 모듈에 모은다 — 거래 상태 `jmarket/trade.py`, 광고는 `jmarket/pay.py` 확장, 레벨 `jmarket/level.py`. 뷰는 얇게, 폼 POST + 리다이렉트(PRG).

**Tech Stack:** Django 5.2, Channels, Supabase PostgreSQL, 순수 JS/CSS. 테스트: `python manage.py test --settings=config.test_settings` (+ PostgreSQL)

**Spec:** `docs/superpowers/specs/2026-12-04-trade-flow-ads-level-design.md`

## Global Constraints

- 상태 값 `selling / reserved / sold`, 구매자 FK 컬럼 `reserved_buyer_id` (Supabase에 이미 존재 → 없을 때만 추가)
- selling ⇔ 구매자 없음, reserved/sold ⇔ 구매자 있음, 판매자 ≠ 구매자 (DB CHECK와 동일)
- 광고 500원 = 노출 5회, 자기 상품 광고는 자기에게 안 나옴
- EXP: 거래완료 +30, 후기 최고 +40 / 좋아요 +20 / 별로 −30, 칭찬 1개 +5, 출석 +5(1일 1회), 판매글 +2(1일 5회), 0 미만 불가
- 레벨: 누적 25·N·(N−1), 최대 30, 단계 씨앗(1~4)·새싹(5~9)·당근(10~14)·큰당근(15~19)·황금당근(20+)
- 후기 테이블 이름 `jmarket_tradereview` (`jmarket_review`는 기존 학교 버전 테이블)

## Review Focus

- 판매자가 아닌 사람의 상태 변경 POST → 403 (Task A 테스트)
- 거래완료 상품에 새 채팅 시작 → 상세로 돌려보냄 (Task A 테스트)
- 잔액 500원 미만 광고 구매·남의 상품 광고·판매중 아닌 상품 광고 → 거부, 잔액 불변 (Task ① 테스트)
- 같은 상품 후기 중복·거래 당사자 아닌 사람의 후기 → 거부 (Task C 테스트)
- 별로예요 연속으로 EXP가 음수 → 0에서 멈춤 (Task C 테스트)

---

### Task A: 거래 상태
**Files:** `jmarket/models.py`, `jmarket/migrations/0005_product_status.py`, `jmarket/trade.py`, `jmarket/views.py`, `jmarket/urls.py`, 템플릿(product_card/detail/list, chat_room), `jmarket/tests.py`
**Produces:** `Product.STATUS_*`, `Product.reserved_buyer`; `trade.change_status(product, actor, status, buyer=None) -> Product` (`TradeError`); URL `product_status` (POST `status`, 선택 `room_id`)
- [ ] 테스트: 예약/완료/되돌리기, 비판매자 403, 판매자=구매자 거부, 완료 상품 채팅 시작 차단, hide_sold 필터
- [ ] 마이그레이션(PostgreSQL IF NOT EXISTS + 제약), 구현, SQLite·PostgreSQL 통과, 커밋

### Task ①: 고블린 광고
**Files:** `jmarket/models.py`(GoblinAd, GoblinSpawn.ad, PayTransaction.KIND_AD), migration, `jmarket/pay.py`, views/urls, `goblin.js`, `goblin.html`, `pay.css`, product_detail
**Produces:** `pay.buy_goblin_ad(user, product) -> GoblinAd`; `spawn_goblin` 응답에 `ad` 객체; `claim_goblin` 응답에 `ad_url`
- [ ] 테스트: 구매 시 500원 차감·노출 5회, 다른 사용자 출현 시 광고 부착·횟수 감소, 본인에게 미부착, 정산 시 catches+1, 거부 케이스
- [ ] 구현, 통과, 브라우저 확인, 커밋

### Task B: 나의 당근
**Files:** views/urls(`my_page` → `/me/`), `templates/market/my_page.html`, base 계정 메뉴 링크
- [ ] 테스트: 탭별 목록(판매중/예약중/완료/구매/찜) 내용
- [ ] 구현, 통과, 커밋

### Task C: 후기 + 레벨
**Files:** models(TradeReview, UserLevel, ExpLog), migration, `jmarket/level.py`, trade.py(완료 시 EXP), views/urls(`review_write`), 템플릿(review_form, 레벨 배지 partial), context processor(출석)
**Produces:** `level.add_exp(user, kind, amount, memo='') -> UserLevel`, `level.level_info(exp) -> dict(level, tier, tier_key, exp, floor, next, percent)`, `level.daily_attendance(user)`
- [ ] 테스트: 레벨 공식(49→1, 50→2, 500→5, 2250→10), 완료 시 양쪽 +30 1회, 후기 점수·칭찬, 0 하한, 출석 1일 1회, 판매글 1일 5회, 후기 권한·중복
- [ ] 구현, 통과, 브라우저 확인, 커밋 → PR
