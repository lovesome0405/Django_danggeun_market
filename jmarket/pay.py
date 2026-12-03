"""가상 당근페이 + 황금고블린 규칙.

돈이 움직이는 모든 계산은 이 파일에만 있다. 뷰는 요청을 받아 여기 함수를 부르고,
결과를 JSON이나 화면으로 바꾸기만 한다.

핵심 원칙
- 보상 금액은 서버가 정한다. 브라우저는 토큰만 보낸다.
- 잔액을 바꿀 때는 트랜잭션 + 행 잠금(select_for_update)으로 동시 요청을 막는다.
- 실제 돈과 무관한 시뮬레이션 재화다.
"""

import math
import random
import uuid
from datetime import datetime, time, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import ChatMessage, GoblinSpawn, PayTransaction, Wallet


class PayError(Exception):
    """사용자에게 그대로 보여줄 수 있는 거절 사유."""


def get_wallet(user):
    wallet, _ = Wallet.objects.get_or_create(user=user)
    return wallet


def _lock_wallet(user):
    get_wallet(user)
    return Wallet.objects.select_for_update().get(user=user)


def _start_of_today(now):
    """Asia/Seoul 기준 오늘 0시."""
    local = timezone.localtime(now)
    return timezone.make_aware(
        datetime.combine(local.date(), time.min),
        timezone.get_current_timezone(),
    )


def today_goblin_total(user, now=None):
    now = now or timezone.now()
    total = PayTransaction.objects.filter(
        user=user,
        kind=PayTransaction.KIND_GOBLIN,
        created_at__gte=_start_of_today(now),
    ).aggregate(total=Sum("amount"))["total"]
    return total or 0


def _seconds_until(target, now):
    return max(1, math.ceil((target - now).total_seconds()))


def spawn_goblin(user, now=None):
    """고블린을 내보낼지 서버가 결정한다.

    반환: {"spawn": bool, "retry_in": 다음 요청까지 기다릴 초, ...}
    보상 금액은 여기서 공개하지 않는다.
    """
    now = now or timezone.now()

    with transaction.atomic():
        wallet = _lock_wallet(user)

        if wallet.next_goblin_at and now < wallet.next_goblin_at:
            return {
                "spawn": False,
                "retry_in": _seconds_until(wallet.next_goblin_at, now),
            }

        if today_goblin_total(user, now) >= settings.GOBLIN_DAILY_LIMIT:
            tomorrow = _start_of_today(now) + timedelta(days=1)
            return {
                "spawn": False,
                "reason": "limit",
                "retry_in": _seconds_until(tomorrow, now),
            }

        is_rare = random.random() < settings.GOBLIN_RARE_CHANCE
        low, high = (
            settings.GOBLIN_RARE_REWARD if is_rare else settings.GOBLIN_REWARD
        )

        spawn = GoblinSpawn.objects.create(
            user=user,
            token=uuid.uuid4(),
            reward=random.randint(low, high),
            is_rare=is_rare,
            spawned_at=now,
            expires_at=now + timedelta(
                seconds=settings.GOBLIN_LIFETIME + settings.GOBLIN_CLAIM_GRACE
            ),
        )

        interval = random.randint(*settings.GOBLIN_INTERVAL)
        wallet.next_goblin_at = now + timedelta(seconds=interval)
        wallet.save(update_fields=["next_goblin_at"])

    return {
        "spawn": True,
        "token": str(spawn.token),
        "rare": is_rare,
        "lifetime": settings.GOBLIN_LIFETIME,
        "retry_in": interval,
    }


def claim_goblin(user, token, now=None):
    """클릭한 고블린을 정산한다.

    남의 토큰이나 없는 토큰이면 GoblinSpawn.DoesNotExist,
    규칙 위반이면 PayError.
    """
    now = now or timezone.now()

    try:
        token = uuid.UUID(str(token))
    except ValueError:
        raise PayError("알 수 없는 고블린이에요.")

    with transaction.atomic():
        wallet = _lock_wallet(user)
        spawn = GoblinSpawn.objects.select_for_update().get(
            token=token,
            user=user,
        )

        if spawn.claimed_at:
            raise PayError("이미 잡은 고블린이에요.")

        if now > spawn.expires_at:
            raise PayError("고블린이 도망갔어요.")

        if (now - spawn.spawned_at).total_seconds() < settings.GOBLIN_MIN_REACTION:
            raise PayError("너무 빨라요! 자동 클릭은 막혀 있어요.")

        remaining = settings.GOBLIN_DAILY_LIMIT - today_goblin_total(user, now)
        if remaining <= 0:
            raise PayError("오늘 받을 수 있는 당근페이를 모두 받았어요.")

        amount = min(spawn.reward, remaining)

        wallet.balance += amount
        wallet.save(update_fields=["balance"])

        PayTransaction.objects.create(
            user=user,
            kind=PayTransaction.KIND_GOBLIN,
            amount=amount,
            balance_after=wallet.balance,
        )

        spawn.claimed_at = now
        spawn.save(update_fields=["claimed_at"])

    return {
        "amount": amount,
        "balance": wallet.balance,
        "rare": spawn.is_rare,
    }


def send_pay(sender, room, amount):
    """채팅방 상대에게 당근페이를 보내고, 채팅에 남길 송금 메시지를 만든다."""

    if sender.id == room.seller_id:
        receiver = room.buyer
    elif sender.id == room.buyer_id:
        receiver = room.seller
    else:
        raise PayError("이 채팅방 참여자만 송금할 수 있어요.")

    if not isinstance(amount, int) or amount <= 0:
        raise PayError("1원 이상 입력해주세요.")

    unlock = settings.PAY_SEND_UNLOCK

    with transaction.atomic():
        get_wallet(sender)
        get_wallet(receiver)

        # 두 지갑을 항상 같은 순서(user_id)로 잠가 교착 상태를 피한다.
        wallets = {
            w.user_id: w
            for w in Wallet.objects.select_for_update()
            .filter(user_id__in=[sender.id, receiver.id])
            .order_by("user_id")
        }
        sender_wallet = wallets[sender.id]
        receiver_wallet = wallets[receiver.id]

        if sender_wallet.balance < unlock:
            raise PayError(
                f"당근페이는 {unlock:,}원 이상 모아야 송금할 수 있어요. "
                f"(현재 {sender_wallet.balance:,}원)"
            )

        if amount > sender_wallet.balance:
            raise PayError("잔액이 부족해요.")

        sender_wallet.balance -= amount
        receiver_wallet.balance += amount
        sender_wallet.save(update_fields=["balance"])
        receiver_wallet.save(update_fields=["balance"])

        PayTransaction.objects.create(
            user=sender,
            kind=PayTransaction.KIND_SEND,
            amount=-amount,
            balance_after=sender_wallet.balance,
            counterpart=receiver,
            room=room,
        )
        PayTransaction.objects.create(
            user=receiver,
            kind=PayTransaction.KIND_RECEIVE,
            amount=amount,
            balance_after=receiver_wallet.balance,
            counterpart=sender,
            room=room,
        )

        return ChatMessage.objects.create(
            room=room,
            sender=sender,
            kind=ChatMessage.KIND_PAY,
            content=f"당근페이 {amount:,}원을 보냈어요.",
        )
