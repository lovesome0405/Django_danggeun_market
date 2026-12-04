from django.shortcuts import (render, redirect, get_object_or_404,)

from django.contrib.auth import (
    authenticate,
    login,
    logout,
)

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.http import HttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from .models import (
    Product,
    Wishlist,
    ChatRoom,
    GoblinSpawn,
    TradeReview,
)
from . import level
from . import pay
from . import trade
from django.db import IntegrityError

from django.contrib import messages

from .forms import SignUpForm
from .forms import ProductForm
from .storage import upload_product_image
# Create your views here.


def main(request):
    products = Product.objects.select_related("seller").all()[:6]
    return render(request, 'market/main.html', {"products": products})

def signup(request):

    if request.user.is_authenticated:
        return redirect("main")

    if request.method == "POST":

        form = SignUpForm(
            request.POST
        )

        if form.is_valid():

            user = form.save()

            login(
                request,
                user
            )

            return redirect(
                "main"
            )

    else:

        form = SignUpForm()

    return render(
        request,
        "market/signup.html",
        {
            "form": form
        }
    )

def login_view(request):

    if request.user.is_authenticated:
        return redirect("main")

    if request.method == "POST":

        username = request.POST.get(
            "username"
        )

        password = request.POST.get(
            "password"
        )

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None:

            login(
                request,
                user
            )

            return redirect(
                "main"
            )

        messages.error(
            request,
            "아이디 또는 비밀번호가 올바르지 않습니다."
        )

    return render(
        request,
        "market/login.html"
    )

def logout_view(request):

    if request.method == "POST":

        logout(request)

    return redirect(
        "main"
    )

def product_list(request):

    products = (
        Product.objects
        .select_related("seller")
        .all()
    )

    query = request.GET.get("q", "").strip()[:100]
    region = request.GET.get("region", "").strip()[:100]
    if query:
        products = products.filter(Q(title__icontains=query) | Q(content__icontains=query))
    if region:
        products = products.filter(region__icontains=region)
    if request.GET.get("negotiable") == "1":
        products = products.filter(negotiable=True)
    if request.GET.get("hide_sold") == "1":
        products = products.exclude(status=Product.STATUS_SOLD)
    for parameter, lookup in (("min_price", "price__gte"), ("max_price", "price__lte")):
        value = request.GET.get(parameter, "")
        if value.isdigit() and len(value) <= 10 and int(value) <= 2147483647:
            products = products.filter(**{lookup: int(value)})
    ordering = {"low": "price", "high": "-price", "popular": "-view_count"}
    products = products.order_by(ordering.get(request.GET.get("sort"), "-created_at"), "-id")
    regions = Product.objects.order_by("region").values_list("region", flat=True).distinct()
    paginator = Paginator(products, 36)
    page_obj = paginator.get_page(request.GET.get("page"))
    page_links = paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1)

    return render(
        request,
        "market/product_list.html",
        {
            "products": page_obj.object_list,
            "page_obj": page_obj,
            "page_links": page_links,
            "query": query,
            "selected_region": region,
            "regions": regions,
        }
    )

@login_required
def product_create(request):

    if request.method == "POST":

        form = ProductForm(
            request.POST,
            request.FILES
        )

        if form.is_valid():

            product = form.save(
                commit=False
            )

            product.seller = request.user

            image = form.cleaned_data.get(
                "image"
            )

            if image:

                product.image_url = (
                    upload_product_image(
                        image,
                        request.user.id
                    )
                )

            product.save()

            if level.reward_post(request.user, product):
                messages.success(request, f"판매글을 올렸어요! 경험치 +{level.POST_EXP}")

            return redirect(
                "product_detail",
                product_id=product.id
            )

    else:

        form = ProductForm()

    return render(
        request,
        "market/product_form.html",
        {
            "form": form,
            "page_title": "중고상품 등록",
        }
    )

def product_detail(request, product_id):

    product = get_object_or_404(
        Product,
        id=product_id
    )

    Product.objects.filter(
        id=product.id
    ).update(
        view_count=F("view_count") + 1
    )

    product.refresh_from_db(
        fields=["view_count"]
    )

    is_wished = False

    if request.user.is_authenticated:

        is_wished = (
            Wishlist.objects.filter(
                user=request.user,
                product=product
            ).exists()
        )

    ad_stats = None
    if request.user == product.seller:
        ad_stats = product.goblin_ads.aggregate(
            count=Count("id"),
            shows=Sum("shows"),
            catches=Sum("catches"),
            shows_left=Sum("shows_left"),
        )

    return render(
        request,
        "market/product_detail.html",
        {
            "product": product,
            "is_wished": is_wished,
            "ad_stats": ad_stats,
            "ad_price": settings.GOBLIN_AD_PRICE,
            "ad_shows": settings.GOBLIN_AD_SHOWS,
        }
    )

@login_required
def product_update(request, product_id):

    product = get_object_or_404(
        Product,
        id=product_id
    )

    if product.seller != request.user:
        raise PermissionDenied

    if request.method == "POST":

        form = ProductForm(
            request.POST,
            request.FILES,
            instance=product
        )

        if form.is_valid():

            product = form.save(
                commit=False
            )

            image = form.cleaned_data.get(
                "image"
            )

            if image:

                product.image_url = (
                    upload_product_image(
                        image,
                        request.user.id
                    )
                )

            product.save()

            return redirect(
                "product_detail",
                product_id=product.id
            )

    else:

        form = ProductForm(
            instance=product
        )

    return render(
        request,
        "market/product_form.html",
        {
            "form": form,
            "page_title": "상품 수정",
        }
    )

@login_required
def product_delete(request, product_id):

    product = get_object_or_404(
        Product,
        id=product_id
    )

    if product.seller != request.user:
        raise PermissionDenied

    if request.method == "POST":

        product.delete()

        return redirect(
            "product_list"
        )

    return render(
        request,
        "market/product_delete.html",
        {
            "product": product
        }
    )

@login_required
def wishlist_toggle(request, product_id):

    product = get_object_or_404(
        Product,
        id=product_id
    )

    if product.seller == request.user:

        return redirect(
            "product_detail",
            product_id=product.id
        )

    if request.method == "POST":

        wishlist, created = (
            Wishlist.objects
            .get_or_create(
                user=request.user,
                product=product
            )
        )

        if not created:
            wishlist.delete()

    return redirect(
        "product_detail",
        product_id=product.id
    )

@login_required
def chat_start(request, product_id):

    product = get_object_or_404(
        Product,
        id=product_id
    )

    if product.seller == request.user:

        return redirect(
            "product_detail",
            product_id=product.id
        )

    # 거래완료된 상품은 새 대화를 시작할 수 없다 (기존 대화방은 그대로 열린다)
    existing = ChatRoom.objects.filter(product=product, buyer=request.user).first()
    if existing:
        return redirect("chat_room", room_id=existing.id)

    if product.status == Product.STATUS_SOLD:
        messages.error(request, "거래가 완료된 상품이에요.")
        return redirect("product_detail", product_id=product.id)

    room, created = (
        ChatRoom.objects
        .get_or_create(
            product=product,
            buyer=request.user,
            defaults={
                "seller": product.seller
            }
        )
    )

    return redirect(
        "chat_room",
        room_id=room.id
    )

@login_required
@require_POST
def product_status(request, product_id):
    """판매자가 거래 상태를 바꾼다. 채팅방에서 누르면 그 채팅 상대가 구매자가 된다."""

    product = get_object_or_404(Product, id=product_id)
    room = None
    buyer = None

    room_id = request.POST.get("room_id", "")
    if room_id.isdigit():
        room = get_object_or_404(ChatRoom, id=int(room_id), product=product)
        buyer = room.buyer

    try:
        trade.change_status(product, request.user, request.POST.get("status", ""), buyer=buyer)
    except trade.TradeError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"거래 상태를 '{product.get_status_display()}'(으)로 바꿨어요.")

    if room:
        return redirect("chat_room", room_id=room.id)
    return redirect("product_detail", product_id=product.id)


@login_required
def chat_list(request):

    rooms = (
        ChatRoom.objects
        .filter(
            Q(seller=request.user)
            |
            Q(buyer=request.user)
        )
        .select_related(
            "product",
            "seller",
            "buyer"
        )
        .order_by("-created_at")
    )

    return render(
        request,
        "market/chat_list.html",
        {
            "rooms": rooms
        }
    )

def _review_target(product, user):
    """거래완료 상품의 판매자↔구매자만 서로 후기를 쓴다. 상대방을 돌려준다."""

    if product.status != Product.STATUS_SOLD or product.reserved_buyer_id is None:
        return None
    if user.id == product.seller_id:
        return product.reserved_buyer
    if user.id == product.reserved_buyer_id:
        return product.seller
    return None


@login_required
def review_write(request, product_id):

    product = get_object_or_404(
        Product.objects.select_related("seller", "reserved_buyer"),
        id=product_id
    )

    if request.user.id not in (product.seller_id, product.reserved_buyer_id):
        raise PermissionDenied

    reviewee = _review_target(product, request.user)
    if reviewee is None:
        messages.error(request, "거래완료된 상품에만 후기를 남길 수 있어요.")
        return redirect("product_detail", product_id=product.id)

    if product.trade_reviews.filter(reviewer=request.user).exists():
        messages.info(request, "이미 후기를 보냈어요.")
        return redirect("product_detail", product_id=product.id)

    ratings = TradeReview.RATING_CHOICES
    praises = [
        (name, TradeReview._meta.get_field(name).verbose_name)
        for name in TradeReview.PRAISE_FIELDS
    ]
    context = {
        "product": product,
        "reviewee": reviewee,
        "ratings": ratings,
        "praises": praises,
        "selected": request.POST.get("rating", ""),
        "comment": request.POST.get("comment", "")[:300],
    }

    if request.method == "POST":
        rating = request.POST.get("rating")
        if rating not in {value for value, _ in ratings}:
            context["error"] = "거래 평가를 골라주세요."
            return render(request, "market/review_form.html", context)

        # 별로예요에는 칭찬을 붙이지 않는다
        praise = {
            name: rating != TradeReview.RATING_BAD and request.POST.get(name) == "on"
            for name, _ in praises
        }
        try:
            with transaction.atomic():
                review = TradeReview.objects.create(
                    product=product,
                    reviewer=request.user,
                    reviewee=reviewee,
                    rating=rating,
                    comment=context["comment"].strip(),
                    **praise,
                )
                level.reward_review(review)
        except IntegrityError:
            messages.info(request, "이미 후기를 보냈어요.")
            return redirect("product_detail", product_id=product.id)

        messages.success(request, f"{reviewee.username}님에게 후기를 보냈어요.")
        room = product.chat_rooms.filter(buyer=product.reserved_buyer).first()
        if room:
            return redirect("chat_room", room_id=room.id)
        return redirect("product_detail", product_id=product.id)

    return render(request, "market/review_form.html", context)


@login_required
def chat_room(request, room_id):

    room = get_object_or_404(
        ChatRoom.objects.select_related(
            "product",
            "seller",
            "buyer"
        ),
        id=room_id
    )

    if (
        request.user != room.seller
        and
        request.user != room.buyer
    ):
        raise PermissionDenied

    chat_messages = (
        room.messages
        .select_related("sender")
        .all()
    )

    return render(
        request,
        "market/chat_room.html",
        {
            "room": room,
            "chat_messages": chat_messages,
            "partner": room.buyer if request.user == room.seller else room.seller,
            "can_review": _review_target(room.product, request.user) is not None,
            "my_review": room.product.trade_reviews.filter(reviewer=request.user).first(),
            "pay_unlock": settings.PAY_SEND_UNLOCK,
            "unlock_percent": min(
                100,
                pay.get_wallet(request.user).balance * 100 // settings.PAY_SEND_UNLOCK
            ),
        }
    )

from django.http import HttpResponse
def state(request):
    return HttpResponse("server OK", content_type="text/plain")


# ───────────── 황금고블린 / 가상 당근페이 ─────────────

def _json_login_required(request):
    if request.user.is_authenticated:
        return None
    return JsonResponse({"error": "로그인이 필요해요."}, status=401)


@require_POST
def goblin_spawn(request):
    """고블린을 내보낼지 서버가 결정한다. 금액은 알려주지 않는다."""

    if not request.user.is_authenticated:
        # 비회원에게도 지나가지만 보상이 없는 구경용 고블린
        return JsonResponse(pay.guest_goblin())

    return JsonResponse(pay.spawn_goblin(request.user))


@require_POST
def goblin_claim(request):
    """브라우저는 토큰만 보낸다. 금액·유효성은 전부 서버가 판단한다."""

    denied = _json_login_required(request)
    if denied:
        return denied

    try:
        result = pay.claim_goblin(request.user, request.POST.get("token", ""))
    except GoblinSpawn.DoesNotExist:
        return JsonResponse({"error": "알 수 없는 고블린이에요."}, status=404)
    except pay.PayError as error:
        return JsonResponse({"error": str(error)}, status=400)

    return JsonResponse(result)


@login_required
@require_POST
def pay_send(request, room_id):

    room = get_object_or_404(
        ChatRoom.objects.select_related("seller", "buyer"),
        id=room_id
    )

    if request.user not in (room.seller, room.buyer):
        raise PermissionDenied

    raw_amount = request.POST.get("amount", "").replace(",", "").strip()

    try:
        if not raw_amount.isdigit() or len(raw_amount) > 9:
            raise pay.PayError("송금할 금액을 숫자로 입력해주세요.")

        message = pay.send_pay(request.user, room, int(raw_amount))

    except pay.PayError as error:
        messages.error(request, str(error))

    else:
        # 상대방 채팅 화면에도 송금 메시지를 실시간으로 띄운다.
        async_to_sync(get_channel_layer().group_send)(
            f"chat-{room.id}",
            {
                "type": "chat.message",
                "kind": message.kind,
                "message": message.content,
                "username": request.user.username,
                "created_at": timezone.localtime(message.created_at).strftime("%H:%M"),
            }
        )

    return redirect("chat_room", room_id=room.id)


def pay_balance(request):
    """송금을 받은 쪽 화면이 헤더 잔액을 새로고침 없이 갱신할 때 쓴다."""

    denied = _json_login_required(request)
    if denied:
        return denied

    return JsonResponse({"balance": pay.get_wallet(request.user).balance})


@login_required
@require_POST
def goblin_ad_buy(request, product_id):

    product = get_object_or_404(Product, id=product_id)

    try:
        pay.buy_goblin_ad(request.user, product)
    except pay.PayError as error:
        messages.error(request, str(error))
    else:
        messages.success(
            request,
            f"고블린 광고를 시작했어요! 이웃의 고블린 {settings.GOBLIN_AD_SHOWS}마리가 이 상품을 들고 다녀요."
        )

    return redirect("product_detail", product_id=product.id)


MY_PAGE_TABS = (
    ("selling", "판매중"),
    ("reserved", "예약중"),
    ("sold", "거래완료"),
    ("bought", "구매내역"),
    ("wish", "관심목록"),
)


def _my_products(user, key):
    """나의 당근 탭별 상품 쿼리셋"""

    if key in ("selling", "reserved", "sold"):
        return Product.objects.filter(seller=user, status=key)
    if key == "bought":
        # 예약만 된 상품은 아직 산 게 아니다
        return Product.objects.filter(reserved_buyer=user, status=Product.STATUS_SOLD)
    return Product.objects.filter(wishlists__user=user)


@login_required
def my_page(request):

    keys = [key for key, _ in MY_PAGE_TABS]
    tab = request.GET.get("tab")
    if tab not in keys:
        tab = "selling"

    tabs = [
        {"key": key, "label": label, "count": _my_products(request.user, key).count()}
        for key, label in MY_PAGE_TABS
    ]
    products = (
        _my_products(request.user, tab)
        .select_related("seller")
        .order_by("-updated_at", "-id")
    )

    return render(
        request,
        "market/my_page.html",
        {
            "tab": tab,
            "tabs": tabs,
            "products": products,
            "wallet": pay.get_wallet(request.user),
            "level": level.info_for(request.user),
            "tier_steps": [
                (key, name, start) for start, key, name in reversed(level.TIERS)
            ],
            "exp_logs": request.user.exp_logs.select_related("product")[:10],
            "review_counts": {
                row["rating"]: row["n"]
                for row in request.user.reviews_received.values("rating").annotate(n=Count("id"))
            },
            "reviews": request.user.reviews_received.select_related("reviewer", "product")[:5],
        }
    )


@login_required
def pay_wallet(request):

    wallet = pay.get_wallet(request.user)
    unlock = settings.PAY_SEND_UNLOCK
    today_total = pay.today_goblin_total(request.user)

    transactions = (
        request.user.pay_transactions
        .select_related("counterpart", "room__product", "product")
        [:50]
    )

    return render(
        request,
        "market/pay_wallet.html",
        {
            "wallet": wallet,
            "unlock": unlock,
            "unlocked": wallet.balance >= unlock,
            "unlock_percent": min(100, wallet.balance * 100 // unlock),
            "unlock_left": max(0, unlock - wallet.balance),
            "today_total": today_total,
            "daily_limit": settings.GOBLIN_DAILY_LIMIT,
            "today_percent": min(100, today_total * 100 // settings.GOBLIN_DAILY_LIMIT),
            "transactions": transactions,
        }
    )




@never_cache
@require_safe
def healthz(request):
    """서버가 살아 있는지만 알려준다.

    Render 무료 인스턴스는 15분간 요청이 없으면 잠들기 때문에
    외부 무료 크론(cron-job.org 등)이 10분마다 이 주소를 찌른다.
    DB·세션·템플릿을 건드리지 않아 아주 가볍다.
    """
    return HttpResponse("ok", content_type="text/plain")
