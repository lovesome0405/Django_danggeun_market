from django.db import models
from django.contrib.auth.models import User


class Profile(models.Model):

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile"
    )

    birth_date = models.DateField(
        verbose_name="생년월일"
    )

    phone = models.CharField(
        max_length=20,
        unique=True,
        verbose_name="휴대폰번호"
    )

    def __str__(self):
        return self.user.username

# Create your models here.
from django.db import models
from django.contrib.auth.models import User


class Product(models.Model):

    seller = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="products"
    )

    title = models.CharField(
        max_length=100
    )

    content = models.TextField()

    image_url = models.URLField(
        blank=True,
        null=True
    )

    region = models.CharField(
        max_length=100
    )

    price = models.PositiveIntegerField()

    negotiable = models.BooleanField(
        default=False
    )

    view_count = models.PositiveIntegerField(
        default=0
    )

    # 거래 상태: 판매중 → 예약중 → 거래완료
    STATUS_SELLING = "selling"
    STATUS_RESERVED = "reserved"
    STATUS_SOLD = "sold"
    STATUS_CHOICES = [
        (STATUS_SELLING, "판매중"),
        (STATUS_RESERVED, "예약중"),
        (STATUS_SOLD, "거래완료"),
    ]

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_SELLING
    )

    # 예약중·거래완료일 때의 구매자 (판매중이면 비어 있다)
    reserved_buyer = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bought_products"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # Supabase에 이미 있는 제약과 같은 이름·의미
            models.CheckConstraint(
                condition=(
                    models.Q(reserved_buyer__isnull=True, status="selling")
                    | models.Q(reserved_buyer__isnull=False, status__in=["reserved", "sold"])
                ),
                name="product_status_buyer_consistent",
            ),
            models.CheckConstraint(
                condition=~models.Q(seller=models.F("reserved_buyer")),
                name="product_no_self_buyer",
            ),
        ]

    def __str__(self):
        return self.title

    @property
    def wish_count(self):
        return self.wishlists.count()

    @property
    def chat_count(self):
        return self.chat_rooms.count()


class Wishlist(models.Model):

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="wishlists"
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="wishlists"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"],
                name="unique_user_product_wishlist"
            )
        ]

    def __str__(self):
        return f"{self.user.username} - {self.product.title}"


class ChatRoom(models.Model):

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="chat_rooms"
    )

    seller = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="selling_chat_rooms"
    )

    buyer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="buying_chat_rooms"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["product", "buyer"],
                name="unique_product_buyer_chatroom"
            )
        ]

    def __str__(self):
        return f"{self.product.title} / {self.seller.username} - {self.buyer.username}"


class ChatMessage(models.Model):

    room = models.ForeignKey(
        ChatRoom,
        on_delete=models.CASCADE,
        related_name="messages"
    )

    sender = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="chat_messages"
    )

    KIND_TEXT = "text"
    KIND_PAY = "pay"

    kind = models.CharField(
        max_length=10,
        choices=[(KIND_TEXT, "일반"), (KIND_PAY, "당근페이 송금")],
        default=KIND_TEXT
    )

    content = models.TextField()

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.sender.username}: {self.content[:20]}"

class Wallet(models.Model):
    """가상 당근페이 지갑 (실제 돈과 무관한 시뮬레이션 재화)."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="wallet"
    )

    balance = models.PositiveIntegerField(default=0)

    # 다음 고블린이 나올 수 있는 시각. 서버가 타이머를 쥐고 있어서
    # 새로고침·탭 여러 개로 간격을 초기화할 수 없다.
    next_goblin_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.username}: {self.balance}원"


class PayTransaction(models.Model):

    KIND_GOBLIN = "goblin"
    KIND_SEND = "send"
    KIND_RECEIVE = "receive"
    KIND_AD = "ad"
    KIND_CHOICES = [
        (KIND_GOBLIN, "황금고블린 보상"),
        (KIND_SEND, "송금"),
        (KIND_RECEIVE, "받은 송금"),
        (KIND_AD, "고블린 광고"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="pay_transactions"
    )

    kind = models.CharField(max_length=10, choices=KIND_CHOICES)

    # 들어오면 +, 나가면 -
    amount = models.IntegerField()

    balance_after = models.PositiveIntegerField()

    counterpart = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+"
    )

    room = models.ForeignKey(
        "ChatRoom",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pay_transactions"
    )

    # 고블린 광고 구매처럼 상품과 관련된 거래일 때
    product = models.ForeignKey(
        "Product",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pay_transactions"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.user.username} {self.get_kind_display()} {self.amount:+}원"


class GoblinSpawn(models.Model):
    """서버가 발급한 고블린 1마리. token으로만 정산할 수 있다."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="goblin_spawns"
    )

    token = models.UUIDField(unique=True)

    reward = models.PositiveIntegerField()

    is_rare = models.BooleanField(default=False)

    spawned_at = models.DateTimeField()

    expires_at = models.DateTimeField()

    claimed_at = models.DateTimeField(null=True, blank=True)

    # 이 고블린이 들고 다닌 광고 상품 (없으면 일반 고블린)
    ad = models.ForeignKey(
        "GoblinAd",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="spawns"
    )

    class Meta:
        ordering = ["-spawned_at"]

    def __str__(self):
        state = "정산" if self.claimed_at else "미정산"
        return f"{self.user.username} {self.reward}원 ({state})"


class GoblinAd(models.Model):
    """판매자가 당근페이로 산 광고: 다른 이웃의 고블린이 이 상품 팻말을 들고 지나간다."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="goblin_ads"
    )

    seller = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="goblin_ads"
    )

    shows_left = models.PositiveIntegerField()

    shows = models.PositiveIntegerField(default=0)

    catches = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.product.title} 광고 (남은 노출 {self.shows_left})"
