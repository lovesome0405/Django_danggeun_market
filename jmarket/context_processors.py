def wallet_balance(request):
    """헤더 잔액 칩용. 로그인한 사용자에게만 잔액을 넘긴다."""

    user = getattr(request, "user", None)

    if not user or not user.is_authenticated:
        return {}

    from .pay import get_wallet

    from .level import daily_attendance

    # 하루 첫 화면에서 출석 경험치를 주고, 그 화면에만 알림을 띄운다
    return {
        "wallet_balance": get_wallet(user).balance,
        "attendance_exp": daily_attendance(user),
    }
