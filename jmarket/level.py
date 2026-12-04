"""인벤식 레벨 규칙.

- 경험치는 당근페이(재화)와 분리된 신뢰 지표다. 고블린은 경험치를 주지 않는다.
- Lv.N이 되려면 누적 25·N·(N−1) EXP. 최대 Lv.30.
- 경험치는 0 아래로 내려가지 않는다.
"""

from datetime import datetime, time

from django.db import transaction
from django.utils import timezone

from .models import ExpLog, TradeReview, UserLevel
from . import trade

MAX_LEVEL = 30

TRADE_EXP = 30
RATING_EXP = {
    TradeReview.RATING_BEST: 40,
    TradeReview.RATING_GOOD: 20,
    TradeReview.RATING_BAD: -30,
}
PRAISE_EXP = 5
ATTENDANCE_EXP = 5
POST_EXP = 2
POST_DAILY_LIMIT = 5

TIERS = (
    (20, "golden", "황금당근"),
    (15, "bigcarrot", "큰당근"),
    (10, "carrot", "당근"),
    (5, "sprout", "새싹"),
    (1, "seed", "씨앗"),
)


def required_exp(n):
    return 25 * n * (n - 1)


def level_info(exp):
    n = 1
    while n < MAX_LEVEL and exp >= required_exp(n + 1):
        n += 1
    floor = required_exp(n)
    nxt = required_exp(n + 1) if n < MAX_LEVEL else None
    percent = 100 if nxt is None else (exp - floor) * 100 // (nxt - floor)
    tier_key, tier = next((key, name) for start, key, name in TIERS if n >= start)
    return {
        "level": n,
        "tier": tier,
        "tier_key": tier_key,
        "exp": exp,
        "floor": floor,
        "next": nxt,
        "percent": percent,
        "to_next": None if nxt is None else nxt - exp,
    }


def info_for(user):
    row = UserLevel.objects.filter(user=user).only("exp").first()
    return level_info(row.exp if row else 0)


def _today(now=None):
    return timezone.localtime(now or timezone.now()).date()


def add_exp(user, kind, amount, memo="", product=None):
    """경험치를 더하고(빼고) 실제 반영량을 기록한다."""

    with transaction.atomic():
        UserLevel.objects.get_or_create(user=user)
        row = UserLevel.objects.select_for_update().get(user=user)
        new_exp = max(0, row.exp + amount)
        applied = new_exp - row.exp
        row.exp = new_exp
        row.save(update_fields=["exp"])
        ExpLog.objects.create(user=user, kind=kind, amount=applied, memo=memo[:100], product=product)
    return row


def reward_trade(product):
    """거래완료: 판매자·구매자 각각 +30, 상품당 한 번."""

    for user in (product.seller, product.reserved_buyer):
        if user is None:
            continue
        already = ExpLog.objects.filter(user=user, kind=ExpLog.KIND_TRADE, product=product).exists()
        if not already:
            add_exp(user, ExpLog.KIND_TRADE, TRADE_EXP, product.title, product=product)


trade.completion_hooks.append(reward_trade)


def reward_review(review):
    """받은 후기 점수 + 칭찬 항목당 +5 (별로예요에는 칭찬이 없다)."""

    memo = f"{review.get_rating_display()} · {review.product.title}"
    add_exp(review.reviewee, ExpLog.KIND_REVIEW, RATING_EXP[review.rating], memo, product=review.product)
    praises = len(review.praise_labels)
    if praises:
        add_exp(
            review.reviewee, ExpLog.KIND_PRAISE, PRAISE_EXP * praises,
            f"칭찬 {praises}개 · {review.product.title}", product=review.product,
        )


def daily_attendance(user, now=None):
    """하루 첫 방문 +5. 지급한 EXP를 돌려준다(이미 받았으면 0)."""

    today = _today(now)
    with transaction.atomic():
        UserLevel.objects.get_or_create(user=user)
        updated = (
            UserLevel.objects
            .filter(user=user)
            .exclude(last_attendance=today)
            .update(last_attendance=today)
        )
        if not updated:
            return 0
        add_exp(user, ExpLog.KIND_ATTENDANCE, ATTENDANCE_EXP, "하루 첫 방문")
    return ATTENDANCE_EXP


def reward_post(user, product=None, now=None):
    """판매글 등록 +2, 하루 5번까지."""

    start = timezone.make_aware(datetime.combine(_today(now), time.min))
    count = ExpLog.objects.filter(user=user, kind=ExpLog.KIND_POST, created_at__gte=start).count()
    if count >= POST_DAILY_LIMIT:
        return 0
    add_exp(user, ExpLog.KIND_POST, POST_EXP, product.title if product else "", product=product)
    return POST_EXP
