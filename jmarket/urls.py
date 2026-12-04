from django.urls import path

from . import views


urlpatterns = [

    path(
        "",
        views.main,
        name="main"
    ),

    path(
        "signup/",
        views.signup,
        name="signup"
    ),

    path(
        "login/",
        views.login_view,
        name="login"
    ),

    path(
        "logout/",
        views.logout_view,
        name="logout"
    ),

    path(
            "",
            views.main,
            name="main"
        ),
    
        path(
            "products/",
            views.product_list,
            name="product_list"
        ),
    
        path(
            "products/new/",
            views.product_create,
            name="product_create"
        ),
    
        path(
            "products/<int:product_id>/",
            views.product_detail,
            name="product_detail"
        ),
    
        path(
            "products/<int:product_id>/edit/",
            views.product_update,
            name="product_update"
        ),
    
        path(
            "products/<int:product_id>/delete/",
            views.product_delete,
            name="product_delete"
        ),
    
        path(
            "products/<int:product_id>/wishlist/",
            views.wishlist_toggle,
            name="wishlist_toggle"
        ),
    
        path(
            "products/<int:product_id>/chat/",
            views.chat_start,
            name="chat_start"
        ),
    
        path(
            "products/<int:product_id>/goblin-ad/",
            views.goblin_ad_buy,
            name="goblin_ad_buy"
        ),

        path(
            "products/<int:product_id>/status/",
            views.product_status,
            name="product_status"
        ),

        path(
            "chats/",
            views.chat_list,
            name="chat_list"
        ),
    
        path(
            "chats/<int:room_id>/",
            views.chat_room,
            name="chat_room"
        ),

        path(
            "chats/<int:room_id>/pay/",
            views.pay_send,
            name="pay_send"
        ),

        path(
            "pay/",
            views.pay_wallet,
            name="pay_wallet"
        ),

        path(
            "products/<int:product_id>/review/",
            views.review_write,
            name="review_write"
        ),

        path(
            "me/",
            views.my_page,
            name="my_page"
        ),

        path(
            "pay/balance/",
            views.pay_balance,
            name="pay_balance"
        ),

        path(
            "pay/goblin/spawn/",
            views.goblin_spawn,
            name="goblin_spawn"
        ),

        path(
            "pay/goblin/claim/",
            views.goblin_claim,
            name="goblin_claim"
        ),

        path(
            "state/",
            views.state,
            name="state"
        ),

        path(
            "healthz/",
            views.healthz,
            name="healthz"
        ),
]
