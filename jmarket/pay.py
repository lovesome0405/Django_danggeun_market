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
from django.db.models import F, Sum
from django.urls import reverse
from django.utils import timezone

from .models import ChatMessage, GoblinAd, GoblinSpawn, PayTransaction, Product, Wallet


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

        # 모드를 바꾼 직후에도 예전(더 긴) 대기에 묶이지 않게 현재 최대 간격으로 자른다
        latest = now + timedelta(seconds=settings.GOBLIN_INTERVAL[1])
        if wallet.next_goblin_at and wallet.next_goblin_at > latest:
            wallet.next_goblin_at = latest
            wallet.save(update_fields=["next_goblin_at"])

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

        ad = _take_ad_for(user)

        spawn = GoblinSpawn.objects.create(
            user=user,
            token=uuid.uuid4(),
            reward=random.randint(low, high),
            is_rare=is_rare,
            spawned_at=now,
            expires_at=now + timedelta(
                seconds=settings.GOBLIN_LIFETIME + settings.GOBLIN_CLAIM_GRACE
            ),
            ad=ad,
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
        "ad": _ad_payload(ad),
    }


def guest_goblin():
    """로그인 안 한 방문자용 고블린: 화면에 지나가기만 한다.

    DB에 아무것도 남기지 않고 토큰·보상도 없으므로 잡아도 적립되지 않는다.
    광고 노출은 돈을 내고 산 것이라, 무제한으로 만들 수 있는 비회원 요청에는 쓰지 않는다.
    """
    return {
        "spawn": True,
        "guest": True,
        "rare": random.random() < settings.GOBLIN_RARE_CHANCE,
        "lifetime": settings.GOBLIN_LIFETIME,
        "retry_in": random.randint(*settings.GOBLIN_INTERVAL),
        "ad": None,
    }


def _take_ad_for(user):
    """다른 판매자의 판매중 상품 광고 중 가장 오래된 것 하나를 꺼내 노출 1회를 쓴다."""
    ad = (
        GoblinAd.objects.select_for_update()
        .filter(shows_left__gt=0, product__status=Product.STATUS_SELLING)
        .exclude(seller=user)
        .select_related("product")
        .order_by("created_at", "id")
        .first()
    )
    if ad is None:
        return None
    ad.shows_left -= 1
    ad.shows += 1
    ad.save(update_fields=["shows_left", "shows"])
    return ad


def _ad_payload(ad):
    if ad is None:
        return None
    product = ad.product
    return {
        "title": product.title,
        "price": product.price,
        "image_url": product.image_url or "",
        "url": reverse("product_detail", args=[product.id]),
    }


def buy_goblin_ad(user, product):
    """판매중인 내 상품에 고블린 광고를 산다: GOBLIN_AD_PRICE원 → 노출 GOBLIN_AD_SHOWS회."""

    if product.seller_id != user.id:
        raise PayError("내 상품에만 광고할 수 있어요.")
    if product.status != Product.STATUS_SELLING:
        raise PayError("판매중인 상품만 광고할 수 있어요.")

    price = settings.GOBLIN_AD_PRICE

    with transaction.atomic():
        wallet = _lock_wallet(user)
        if wallet.balance < price:
            raise PayError(
                f"고블린 광고는 {price:,}원이에요. (현재 {wallet.balance:,}원)"
            )

        wallet.balance -= price
        wallet.save(update_fields=["balance"])

        PayTransaction.objects.create(
            user=user,
            kind=PayTransaction.KIND_AD,
            amount=-price,
            balance_after=wallet.balance,
            product=product,
        )

        return GoblinAd.objects.create(
            product=product,
            seller=user,
            shows_left=settings.GOBLIN_AD_SHOWS,
        )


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

        ad_url = None
        if spawn.ad_id:
            GoblinAd.objects.filter(id=spawn.ad_id).update(catches=F("catches") + 1)
            ad_url = reverse("product_detail", args=[spawn.ad.product_id])

    return {
        "amount": amount,
        "balance": wallet.balance,
        "rare": spawn.is_rare,
        "ad_url": ad_url,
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
