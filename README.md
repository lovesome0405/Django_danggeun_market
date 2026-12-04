# Django_danggeun_market

Django로 만든 학습용 당근 UI 클론 (공식 당근 서비스 아님).

## 기능

- 회원가입 / 로그인, 중고상품 등록·수정·삭제, 찜, 실시간 채팅 (Channels)
- **황금고블린 이벤트 + 가상 당근페이** (추가 아이디어)
  - 로그인하면 황금고블린이 가끔 화면을 지나간다. 클릭하면 60~300원 (희귀 고블린 10%: 250~300원)
  - 잔액이 1,000원 이상이면 채팅방에서 거래 상대에게 당근페이 송금 → 채팅에 실시간 표시
  - `/pay/` 내 당근페이: 잔액, 송금 해제 진행도, 오늘 획득량/한도, 이용 내역
  - 부정 이용 방지: 서버가 금액 결정, 일회용 토큰, 만료(8+3초), 0.3초 미만 클릭 거부, 하루 3,000원 한도
  - 재화는 시뮬레이션이며 실제 돈과 연결되지 않는다

설계 문서: `docs/superpowers/specs/2026-12-03-golden-goblin-pay-design.md`

## 실행

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

`.env`에 `SECRET_KEY`, `DB_*`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`가 필요하다.

### 시연 모드

고블린 출현 간격을 5~10분에서 10~30초로 줄인다.

```bash
GOBLIN_DEMO_MODE=true python manage.py runserver
```

Render에서는 환경변수 `GOBLIN_DEMO_MODE=true`를 추가하면 된다.

## 테스트

SQLite 메모리 DB를 쓰는 테스트 설정으로 돌린다 (운영 DB·Supabase 키 불필요).

```bash
python manage.py test --settings=config.test_settings
```

운영 DB(Supabase)와 같은 PostgreSQL에서 돌리면 동시 요청 테스트 2개가 추가로 실행된다
(같은 고블린 8번 동시 클릭 → 1번만 지급, 동시 송금 → 잔액 음수 없음). SQLite에서는 건너뛴다.
