def wallet_balance(request):
    """헤더 잔액 칩용. 로그인한 사용자에게만 잔액을 넘긴다."""

    user = getattr(request, "user", None)

    if not user or not user.is_authenticated:
        return {}

    from .pay import get_wallet

    return {"wallet_balance": get_wallet(user).balance}
