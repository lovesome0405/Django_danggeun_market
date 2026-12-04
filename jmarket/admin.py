from django.contrib import admin

from .models import Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):

    list_display = [
        "id",
        "user",
        "birth_date",
        "phone",
    ]

    search_fields = [
        "user__username",
        "user__first_name",
        "phone",
    ]

    from django.contrib import admin

from .models import (
    Product,
    Wishlist,
    ChatRoom,
    ChatMessage,
    Wallet,
    PayTransaction,
    GoblinSpawn,
    GoblinAd,
    UserLevel,
    ExpLog,
    TradeReview,
)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):

    list_display = [
        "id",
        "title",
        "seller",
        "region",
        "price",
        "negotiable",
        "view_count",
        "created_at",
    ]

    search_fields = [
        "title",
        "content",
        "seller__username",
        "region",
    ]

    list_filter = [
        "negotiable",
        "region",
        "created_at",
    ]


admin.site.register(Wishlist)
admin.site.register(ChatRoom)
admin.site.register(ChatMessage)


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):

    list_display = ["user", "balance", "next_goblin_at"]
    search_fields = ["user__username"]


@admin.register(PayTransaction)
class PayTransactionAdmin(admin.ModelAdmin):

    list_display = ["user", "kind", "amount", "balance_after", "counterpart", "created_at"]
    list_filter = ["kind", "created_at"]
    search_fields = ["user__username"]


@admin.register(GoblinSpawn)
class GoblinSpawnAdmin(admin.ModelAdmin):

    list_display = ["user", "reward", "is_rare", "spawned_at", "claimed_at"]
    list_filter = ["is_rare", "spawned_at"]
    search_fields = ["user__username"]



@admin.register(GoblinAd)
class GoblinAdAdmin(admin.ModelAdmin):

    list_display = ["product", "seller", "shows_left", "shows", "catches", "created_at"]


@admin.register(UserLevel)
class UserLevelAdmin(admin.ModelAdmin):

    list_display = ["user", "exp", "last_attendance"]
    search_fields = ["user__username"]


@admin.register(ExpLog)
class ExpLogAdmin(admin.ModelAdmin):

    list_display = ["user", "kind", "amount", "memo", "created_at"]
    list_filter = ["kind"]
    search_fields = ["user__username"]


@admin.register(TradeReview)
class TradeReviewAdmin(admin.ModelAdmin):

    list_display = ["product", "reviewer", "reviewee", "rating", "created_at"]
    list_filter = ["rating"]
