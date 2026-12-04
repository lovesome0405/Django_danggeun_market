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
- **거래 상태**: 채팅방에서 판매자가 예약중 → 거래완료로 변경, 목록 배지와 "거래완료 숨기기" 필터
- **고블린 광고**: 당근페이 500원으로 내 상품 광고 구매 → 다른 이웃의 고블린 5마리가 상품 팻말을 들고 지나감
- **나의 당근** `/me/`: 판매중·예약중·거래완료·구매내역·관심목록 탭, 레벨 카드
- **거래 후기 + 레벨** (매너온도 대신 인벤식 레벨)
  - 거래완료 후 서로 후기(최고예요/좋아요/별로예요 + 칭찬 항목)
  - 경험치: 거래완료 +30, 받은 후기 +40/+20/−30, 칭찬 1개 +5, 출석 +5(하루 1회), 판매글 +2(하루 5회), 0 미만 없음
  - Lv.N 누적 25·N·(N−1) EXP, 최대 Lv.30, 단계 씨앗·새싹·당근·큰당근·황금당근
  - 경험치(신뢰)와 당근페이(재화)는 분리: 고블린은 경험치를 주지 않음

설계 문서: `docs/superpowers/specs/2026-12-03-golden-goblin-pay-design.md`,
`docs/superpowers/specs/2026-12-04-trade-flow-ads-level-design.md`

## 실행

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

`.env`에 `SECRET_KEY`, `DB_*`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`가 필요하다.

### 시연 모드

수업 시연용이라 **기본값이 시연 모드**다: 고블린이 10~30초마다 나온다.
운영 간격(5~10분)으로 돌리려면 환경변수 `GOBLIN_DEMO_MODE=false`를 준다 (`0`, `no`, `off`도 같다).

```bash
GOBLIN_DEMO_MODE=false python manage.py runserver
```

모드를 바꾼 뒤에도 예전의 긴 대기는 새 최대 간격으로 줄어들어 바로 반영된다.

> **정식 출시 계획:** 현재 배포본은 시연을 위해 10~30초 간격을 유지한다.
> 정식 출시 때는 Render 환경변수에 `GOBLIN_DEMO_MODE=false`를 넣어 **5~10분 간격**으로 되돌리고,
> 필요하면 `config/settings.py`의 `GOBLIN_INTERVAL` 운영값(현재 300~600초)을 서비스 지표에 맞춰 조정한다.
> 하루 보상 한도(3,000원)·희귀 확률(10%)도 같은 파일에서 함께 점검한다.

## 테스트

SQLite 메모리 DB를 쓰는 테스트 설정으로 돌린다 (운영 DB·Supabase 키 불필요).

```bash
python manage.py test --settings=config.test_settings
```

운영 DB(Supabase)와 같은 PostgreSQL에서 돌리면 동시 요청 테스트 2개가 추가로 실행된다
(같은 고블린 8번 동시 클릭 → 1번만 지급, 동시 송금 → 잔액 음수 없음). SQLite에서는 건너뛴다.
