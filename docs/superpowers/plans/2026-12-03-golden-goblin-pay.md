# 황금고블린 + 가상 당근페이 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 로그인 사용자에게 황금고블린을 주기적으로 띄워 가상 당근페이를 지급하고, 잔액 1,000원 이상이면 채팅방에서 송금하게 한다.

**Architecture:** 돈 계산 규칙은 `jmarket/pay.py` 서비스 함수에 모으고(뷰는 얇게), 고블린 출현·정산은 JSON POST 엔드포인트, 송금은 폼 POST + 채널 레이어 브로드캐스트. 프론트는 `goblin.js`(전역)와 `chat.js` 확장.

**Tech Stack:** Django 5.2, Channels 4, 순수 JS/CSS, 테스트는 Django TestCase + SQLite(`config/test_settings.py`)

**Spec:** `docs/superpowers/specs/2026-12-03-golden-goblin-pay-design.md`

## Global Constraints

- 보상 60~300원 (일반 60~200 / 희귀 10% 250~300), 금액은 서버에서만 결정
- 운영 간격 300~600초, `GOBLIN_DEMO_MODE=true`면 10~30초
- 체류 8초 + 정산 유예 3초, 최소 반응 0.3초, 하루 한도 3,000원(Asia/Seoul 날짜 기준)
- 송금 해제 잔액 1,000원, 잔액은 절대 음수 불가
- 화면 문구는 한국어

## Review Focus

- 같은 토큰 두 번 정산 → 두 번째는 400, 잔액 변화 없음 (Task 2 테스트)
- 남의 토큰으로 정산 → 404 (Task 2 테스트)
- 송금 금액이 0, 음수, 숫자 아님, 잔액 초과 → 거부, 잔액 불변 (Task 3 테스트)
- 채팅방 참여자가 아닌 사람의 송금 요청 → 403 (Task 3 테스트)
- 한도 직전 정산 → 남은 한도만큼만 지급 (Task 1 테스트)

---

### Task 1: 모델 + 서비스 로직 (`pay.py`)

**Files:**
- Modify: `jmarket/models.py` (Wallet, PayTransaction, GoblinSpawn 추가, ChatMessage.kind)
- Create: `jmarket/pay.py`, `config/test_settings.py`, migration 0003
- Modify: `config/settings.py` (GOBLIN_* / PAY_* 설정), `jmarket/admin.py`
- Test: `jmarket/tests.py`

**Interfaces (Produces):**
- `get_wallet(user) -> Wallet`
- `spawn_goblin(user, now=None) -> dict` → `{"spawn": bool, "retry_in": int, "token"?: str, "rare"?: bool, "lifetime"?: int}`
- `claim_goblin(user, token, now=None) -> dict` → `{"amount": int, "balance": int, "rare": bool}`; 실패 시 `PayError(message)`
- `send_pay(sender, room, amount) -> ChatMessage`; 실패 시 `PayError`
- `today_goblin_total(user) -> int`
- 예외 `PayError(Exception)`; 존재하지 않거나 남의 토큰은 `GoblinSpawn.DoesNotExist`

- [ ] 테스트: 간격 전 재요청은 spawn False, 0.3초 전 클릭 거부, 만료 후 거부, 이중 정산 거부, 한도 잘림, 송금 잔액 보존·1,000원 미만 거부
- [ ] 실행 → 실패 확인, 구현, 통과 확인, 커밋

### Task 2: 고블린 엔드포인트 + 전역 UI

**Files:** `jmarket/views.py`, `jmarket/urls.py`, `jmarket/context_processors.py`, `templates/market/base.html`, `templates/market/goblin.html`, `jmarket/static/market/js/goblin.js`, `jmarket/static/market/css/goblin.css`

- `POST /pay/goblin/spawn/` (login_required, JSON) / `POST /pay/goblin/claim/` (body `token`)
- 컨텍스트 프로세서 `wallet_balance`
- [ ] 테스트: 비로그인 401/리다이렉트 아님(JSON 401), 정산 응답 금액이 DB와 일치, 남의 토큰 404
- [ ] 구현, 통과, 브라우저로 고블린 출현·클릭 확인, 커밋

### Task 3: 송금 + 내 당근페이 페이지

**Files:** `jmarket/views.py`, `jmarket/urls.py`, `templates/market/chat_room.html`, `templates/market/pay_wallet.html`, `jmarket/static/market/js/chat.js`, `jmarket/consumers.py`, `jmarket/static/market/css/chat.css`, `goblin.css`

- `POST /chats/<room_id>/pay/` (필드 `amount`) → 성공/실패 모두 채팅방 리다이렉트 + messages
- `GET /pay/` 잔액·진행도·오늘 획득·내역
- [ ] 테스트: 비참여자 403, 잘못된 금액 거부, 성공 시 kind=pay 메시지 생성
- [ ] 구현, 통과, 브라우저 확인, 커밋
