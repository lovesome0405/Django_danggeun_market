"""거래 상태 규칙: 판매중 → 예약중 → 거래완료.

- 판매자만 바꿀 수 있다.
- 예약중·거래완료에는 구매자가 반드시 있고, 판매자 본인은 구매자가 될 수 없다.
- 거래완료는 되돌릴 수 없다(후기·경험치가 이 사실에 기대므로).
"""

from django.core.exceptions import PermissionDenied
from django.db import transaction

from .models import Product


class TradeError(Exception):
    """사용자에게 그대로 보여줄 수 있는 거절 사유."""


# 거래가 완료될 때 실행할 함수들 (레벨 경험치 등이 여기에 연결된다)
completion_hooks = []


def change_status(product, actor, status, buyer=None):
    if actor.id != product.seller_id:
        raise PermissionDenied

    valid = {value for value, _ in Product.STATUS_CHOICES}
    if status not in valid:
        raise TradeError("알 수 없는 거래 상태예요.")

    if product.status == Product.STATUS_SOLD:
        raise TradeError("거래완료된 상품은 상태를 바꿀 수 없어요.")

    if status == Product.STATUS_SELLING:
        buyer = None
    else:
        buyer = buyer or product.reserved_buyer
        if buyer is None:
            raise TradeError("채팅방에서 거래할 이웃을 정해주세요.")
        if buyer.id == product.seller_id:
            raise TradeError("내 상품은 내가 살 수 없어요.")

    with transaction.atomic():
        product.status = status
        product.reserved_buyer = buyer
        product.save(update_fields=["status", "reserved_buyer", "updated_at"])

        if status == Product.STATUS_SOLD:
            for hook in completion_hooks:
                hook(product)

    return product
