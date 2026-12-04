"""황금고블린 / 가상 당근페이 테스트.

실행: python manage.py test --settings=config.test_settings
"""

import threading
import uuid
from datetime import timedelta
from unittest import mock, skipUnless

from django.conf import settings
from django.contrib.auth.models import User
from django.db import connection
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import pay
from .models import (
    ChatMessage,
    ChatRoom,
    GoblinAd,
    GoblinSpawn,
    PayTransaction,
    Product,
    Wallet,
    Wishlist,
)


def make_user(name):
    return User.objects.create_user(username=name, password="pw-12345678")


class GoblinSpawnTests(TestCase):

    def setUp(self):
        self.user = make_user("jusang")
        self.now = timezone.now()

    def test_first_request_spawns_goblin_with_token(self):
        result = pay.spawn_goblin(self.user, now=self.now)
        self.assertTrue(result["spawn"])
        self.assertTrue(GoblinSpawn.objects.filter(token=result["token"]).exists())
        self.assertNotIn("reward", result)  # 금액은 정산 전에 공개하지 않는다

    def test_second_request_before_interval_does_not_spawn(self):
        pay.spawn_goblin(self.user, now=self.now)
        result = pay.spawn_goblin(self.user, now=self.now + timedelta(seconds=5))
        self.assertFalse(result["spawn"])
        self.assertGreater(result["retry_in"], 0)
        self.assertEqual(GoblinSpawn.objects.count(), 1)

    @override_settings(GOBLIN_INTERVAL=(10, 30))
    def test_spawns_again_after_interval(self):
        pay.spawn_goblin(self.user, now=self.now)
        result = pay.spawn_goblin(self.user, now=self.now + timedelta(seconds=31))
        self.assertTrue(result["spawn"])

    @override_settings(GOBLIN_INTERVAL=(10, 30))
    def test_wait_from_slower_mode_is_capped_to_current_interval(self):
        # 일반 모드(5~10분)에서 잡힌 대기가 시연 모드로 바꾼 뒤에도 남아 있으면 안 된다
        wallet = pay.get_wallet(self.user)
        wallet.next_goblin_at = self.now + timedelta(seconds=500)
        wallet.save()
        waiting = pay.spawn_goblin(self.user, now=self.now)
        self.assertFalse(waiting["spawn"])
        self.assertLessEqual(waiting["retry_in"], 30)
        self.assertTrue(pay.spawn_goblin(self.user, now=self.now + timedelta(seconds=30))["spawn"])

    def test_demo_mode_is_default_and_env_flag_is_lenient(self):
        from config.settings import env_flag
        with mock.patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("X_FLAG", None)
            self.assertTrue(env_flag("X_FLAG", default=True))
            for value in ("1", "true", " TRUE ", "yes", "on"):
                os.environ["X_FLAG"] = value
                self.assertTrue(env_flag("X_FLAG", default=False), value)
            for value in ("0", "false", "off", "no"):
                os.environ["X_FLAG"] = value
                self.assertFalse(env_flag("X_FLAG", default=True), value)

    def test_reward_is_within_60_to_300(self):
        for i in range(60):
            pay.spawn_goblin(self.user, now=self.now + timedelta(hours=i))
        rewards = GoblinSpawn.objects.values_list("reward", flat=True)
        self.assertTrue(all(60 <= r <= 300 for r in rewards))

    def test_no_spawn_when_daily_limit_reached(self):
        wallet = pay.get_wallet(self.user)
        PayTransaction.objects.create(
            user=self.user, kind=PayTransaction.KIND_GOBLIN,
            amount=3000, balance_after=3000,
        )
        result = pay.spawn_goblin(self.user, now=self.now)
        self.assertFalse(result["spawn"])
        self.assertEqual(result.get("reason"), "limit")
        self.assertEqual(wallet.balance, 0)


class GoblinClaimTests(TestCase):

    def setUp(self):
        self.user = make_user("jusang")
        self.now = timezone.now()
        self.token = pay.spawn_goblin(self.user, now=self.now)["token"]
        self.spawn = GoblinSpawn.objects.get(token=self.token)

    def test_claim_adds_server_decided_reward(self):
        result = pay.claim_goblin(self.user, self.token, now=self.now + timedelta(seconds=2))
        self.assertEqual(result["amount"], self.spawn.reward)
        self.assertEqual(pay.get_wallet(self.user).balance, self.spawn.reward)
        tx = PayTransaction.objects.get(user=self.user)
        self.assertEqual(tx.kind, PayTransaction.KIND_GOBLIN)
        self.assertEqual(tx.balance_after, self.spawn.reward)

    def test_double_claim_is_rejected(self):
        pay.claim_goblin(self.user, self.token, now=self.now + timedelta(seconds=2))
        with self.assertRaises(pay.PayError):
            pay.claim_goblin(self.user, self.token, now=self.now + timedelta(seconds=3))
        self.assertEqual(pay.get_wallet(self.user).balance, self.spawn.reward)

    def test_too_fast_click_is_rejected_as_macro(self):
        with self.assertRaises(pay.PayError):
            pay.claim_goblin(self.user, self.token, now=self.now + timedelta(seconds=0.1))
        self.assertEqual(pay.get_wallet(self.user).balance, 0)

    def test_expired_goblin_is_rejected(self):
        with self.assertRaises(pay.PayError):
            pay.claim_goblin(self.user, self.token, now=self.now + timedelta(seconds=60))

    def test_other_users_token_is_not_found(self):
        other = make_user("other")
        with self.assertRaises(GoblinSpawn.DoesNotExist):
            pay.claim_goblin(other, self.token, now=self.now + timedelta(seconds=2))

    def test_reward_is_capped_by_remaining_daily_limit(self):
        PayTransaction.objects.create(
            user=self.user, kind=PayTransaction.KIND_GOBLIN,
            amount=2950, balance_after=2950,
        )
        result = pay.claim_goblin(self.user, self.token, now=self.now + timedelta(seconds=2))
        self.assertEqual(result["amount"], 50)
        self.assertEqual(pay.today_goblin_total(self.user), 3000)


class SendPayTests(TestCase):

    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        self.product = Product.objects.create(
            seller=self.seller, title="자전거", content="튼튼함",
            region="역삼동", price=50000,
        )
        self.room = ChatRoom.objects.create(
            product=self.product, seller=self.seller, buyer=self.buyer,
        )

    def fund(self, user, amount):
        wallet = pay.get_wallet(user)
        wallet.balance = amount
        wallet.save()

    def test_send_moves_money_and_creates_pay_message(self):
        self.fund(self.buyer, 1500)
        message = pay.send_pay(self.buyer, self.room, 1200)
        self.assertEqual(pay.get_wallet(self.buyer).balance, 300)
        self.assertEqual(pay.get_wallet(self.seller).balance, 1200)
        self.assertEqual(message.kind, ChatMessage.KIND_PAY)
        self.assertIn("1,200원", message.content)
        kinds = set(PayTransaction.objects.values_list("kind", flat=True))
        self.assertEqual(kinds, {PayTransaction.KIND_SEND, PayTransaction.KIND_RECEIVE})

    def test_seller_can_send_to_buyer(self):
        self.fund(self.seller, 1000)
        pay.send_pay(self.seller, self.room, 1000)
        self.assertEqual(pay.get_wallet(self.buyer).balance, 1000)

    def test_balance_below_unlock_is_rejected(self):
        self.fund(self.buyer, 999)
        with self.assertRaises(pay.PayError):
            pay.send_pay(self.buyer, self.room, 500)
        self.assertEqual(pay.get_wallet(self.buyer).balance, 999)

    def test_invalid_amounts_are_rejected(self):
        self.fund(self.buyer, 2000)
        for amount in (0, -100, 2001):
            with self.assertRaises(pay.PayError):
                pay.send_pay(self.buyer, self.room, amount)
        self.assertEqual(pay.get_wallet(self.buyer).balance, 2000)
        self.assertEqual(pay.get_wallet(self.seller).balance, 0)

    def test_non_participant_cannot_send(self):
        stranger = make_user("stranger")
        self.fund(stranger, 5000)
        with self.assertRaises(pay.PayError):
            pay.send_pay(stranger, self.room, 1000)


class GoblinViewTests(TestCase):

    def setUp(self):
        self.user = make_user("jusang")

    def test_guest_spawn_shows_goblin_without_reward_or_ad(self):
        # 로그인 안 한 방문자에게도 고블린은 지나가지만, 토큰·보상·광고 노출은 없다
        seller = make_user("adseller")
        product = Product.objects.create(seller=seller, title="광고 상품", price=1000)
        ad = GoblinAd.objects.create(product=product, seller=seller, shows_left=5)

        response = self.client.post(reverse("goblin_spawn"))

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["spawn"])
        self.assertTrue(data["guest"])
        self.assertNotIn("token", data)
        self.assertIsNone(data["ad"])
        low, high = settings.GOBLIN_INTERVAL
        self.assertTrue(low <= data["retry_in"] <= high)
        self.assertFalse(GoblinSpawn.objects.exists())
        ad.refresh_from_db()
        self.assertEqual(ad.shows_left, 5)

    def test_guest_claim_still_needs_login(self):
        response = self.client.post(reverse("goblin_claim"), {"token": str(uuid.uuid4())})
        self.assertEqual(response.status_code, 401)

    def test_guest_page_has_goblin_layer_in_guest_mode(self):
        response = self.client.get(reverse("main"))
        self.assertContains(response, 'id="goblin-layer"')
        self.assertContains(response, 'data-guest="1"')
        self.assertContains(response, "market/js/goblin.js")

    def test_member_page_goblin_layer_is_not_guest(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("main"))
        self.assertContains(response, 'id="goblin-layer"')
        self.assertNotContains(response, 'data-guest="1"')

    def test_spawn_then_claim_through_http(self):
        self.client.force_login(self.user)
        data = self.client.post(reverse("goblin_spawn")).json()
        self.assertTrue(data["spawn"])
        spawn = GoblinSpawn.objects.get(token=data["token"])
        later = spawn.spawned_at + timedelta(seconds=2)
        with mock.patch("jmarket.pay.timezone.now", return_value=later):
            response = self.client.post(reverse("goblin_claim"), {"token": data["token"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["amount"], spawn.reward)
        self.assertEqual(response.json()["balance"], spawn.reward)

    def test_claim_with_unknown_token_is_404(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("goblin_claim"), {"token": str(uuid.uuid4())})
        self.assertEqual(response.status_code, 404)

    def test_claim_with_malformed_token_is_400(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("goblin_claim"), {"token": "not-a-uuid"})
        self.assertEqual(response.status_code, 400)

    def test_spawn_requires_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("goblin_spawn")).status_code, 405)


class PayViewTests(TestCase):

    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        product = Product.objects.create(
            seller=self.seller, title="책상", content="원목",
            region="역삼동", price=30000,
        )
        self.room = ChatRoom.objects.create(
            product=product, seller=self.seller, buyer=self.buyer,
        )
        wallet = pay.get_wallet(self.buyer)
        wallet.balance = 1500
        wallet.save()

    def test_send_via_form_redirects_to_room(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse("pay_send", args=[self.room.id]), {"amount": "1000"})
        self.assertRedirects(response, reverse("chat_room", args=[self.room.id]))
        self.assertEqual(pay.get_wallet(self.seller).balance, 1000)

    def test_non_numeric_amount_is_rejected(self):
        self.client.force_login(self.buyer)
        self.client.post(reverse("pay_send", args=[self.room.id]), {"amount": "abc"})
        self.assertEqual(pay.get_wallet(self.buyer).balance, 1500)

    def test_stranger_gets_403(self):
        stranger = make_user("stranger")
        self.client.force_login(stranger)
        response = self.client.post(reverse("pay_send", args=[self.room.id]), {"amount": "1000"})
        self.assertEqual(response.status_code, 403)

    def test_wallet_page_shows_balance_and_history(self):
        self.client.force_login(self.buyer)
        pay.send_pay(self.buyer, self.room, 1000)
        response = self.client.get(reverse("pay_wallet"))
        self.assertContains(response, "500원")
        self.assertContains(response, "송금")

    def test_balance_endpoint_returns_own_balance(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("pay_balance")).json(), {"balance": 1500})
        self.client.logout()
        self.assertEqual(self.client.get(reverse("pay_balance")).status_code, 401)

    def test_header_shows_balance_chip(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("main"))
        self.assertContains(response, "1,500원")


@skipUnless(connection.vendor == "postgresql", "행 잠금은 PostgreSQL(Supabase)에서만 의미가 있다")
class ConcurrencyTests(TransactionTestCase):
    """같은 요청이 동시에 들어와도 돈이 두 번 지급되거나 음수가 되지 않는지 확인."""

    def run_parallel(self, func, count):
        barrier = threading.Barrier(count)
        results = []

        def worker():
            barrier.wait()
            try:
                results.append(func())
            except Exception as error:  # noqa: BLE001
                results.append(error)
            finally:
                connection.close()

        threads = [threading.Thread(target=worker) for _ in range(count)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return results

    def test_same_goblin_clicked_at_once_pays_only_once(self):
        user = make_user("jusang")
        now = timezone.now()
        token = pay.spawn_goblin(user, now=now)["token"]
        reward = GoblinSpawn.objects.get(token=token).reward

        results = self.run_parallel(
            lambda: pay.claim_goblin(user, token, now=now + timedelta(seconds=2)), 8
        )

        successes = [r for r in results if isinstance(r, dict)]
        self.assertEqual(len(successes), 1)
        self.assertEqual(pay.get_wallet(user).balance, reward)

    def test_parallel_sends_never_overdraw(self):
        seller = make_user("seller")
        buyer = make_user("buyer")
        product = Product.objects.create(
            seller=seller, title="의자", content="새것", region="역삼동", price=10000,
        )
        room = ChatRoom.objects.create(product=product, seller=seller, buyer=buyer)
        wallet = pay.get_wallet(buyer)
        wallet.balance = 2500
        wallet.save()

        results = self.run_parallel(lambda: pay.send_pay(buyer, room, 1000), 6)

        successes = [r for r in results if isinstance(r, ChatMessage)]
        self.assertEqual(len(successes), 2)  # 2,500 → 1,500 → 500 (1,000 미만이라 잠김)
        self.assertEqual(pay.get_wallet(buyer).balance, 500)
        self.assertEqual(pay.get_wallet(seller).balance, 2000)


@skipUnless(connection.vendor == "postgresql", "RLS는 PostgreSQL(Supabase) 기능이다")
class RowLevelSecurityTests(TestCase):
    """Supabase Data API(anon key)로 테이블에 직접 접근하지 못하게 모든 public 테이블에 RLS를 켠다."""

    def test_every_public_table_has_rls_enabled(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "select c.relname from pg_class c "
                "join pg_namespace n on n.oid = c.relnamespace "
                "where n.nspname = current_schema() and c.relkind = 'r' "
                "and not c.relrowsecurity"
            )
            unprotected = [row[0] for row in cursor.fetchall()]
        self.assertEqual(unprotected, [])

    def test_django_still_reads_and_writes_as_table_owner(self):
        user = make_user("owner-check")
        wallet = pay.get_wallet(user)
        wallet.balance = 10
        wallet.save()
        self.assertEqual(Wallet.objects.get(user=user).balance, 10)


class HttpsProxyCsrfTests(TestCase):
    """Render는 앞단 프록시에서 HTTPS를 처리하고 Django에는 http로 넘긴다.
    X-Forwarded-Proto를 믿지 않으면 https Origin이 '다른 출처'로 보여 로그인 POST가 403이 된다."""

    def test_login_post_behind_https_proxy_passes_csrf(self):
        make_user("jusang")
        client = Client(enforce_csrf_checks=True)
        client.get(reverse("login"))
        token = client.cookies["csrftoken"].value
        response = client.post(
            reverse("login"),
            {"csrfmiddlewaretoken": token, "username": "jusang", "password": "pw-12345678"},
            HTTP_HOST="testserver",  # 실제 브라우저는 항상 Host 헤더를 보낸다
            HTTP_ORIGIN="https://testserver",
            HTTP_X_FORWARDED_PROTO="https",
        )
        self.assertEqual(response.status_code, 302)


# ───────────── A. 거래 상태 ─────────────

from django.core.exceptions import PermissionDenied  # noqa: E402

from . import trade  # noqa: E402


class TradeStatusTests(TestCase):

    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        self.product = Product.objects.create(
            seller=self.seller, title="자전거", content="튼튼", region="역삼동", price=50000,
        )
        self.room = ChatRoom.objects.create(product=self.product, seller=self.seller, buyer=self.buyer)

    def test_new_product_is_selling_without_buyer(self):
        self.assertEqual(self.product.status, Product.STATUS_SELLING)
        self.assertIsNone(self.product.reserved_buyer)

    def test_reserve_then_complete_then_cannot_reopen(self):
        trade.change_status(self.product, self.seller, Product.STATUS_RESERVED, buyer=self.buyer)
        self.assertEqual(self.product.reserved_buyer, self.buyer)
        trade.change_status(self.product, self.seller, Product.STATUS_SOLD)
        self.assertEqual(Product.objects.get(id=self.product.id).status, Product.STATUS_SOLD)
        with self.assertRaises(trade.TradeError):
            trade.change_status(self.product, self.seller, Product.STATUS_SELLING)

    def test_back_to_selling_clears_buyer(self):
        trade.change_status(self.product, self.seller, Product.STATUS_RESERVED, buyer=self.buyer)
        trade.change_status(self.product, self.seller, Product.STATUS_SELLING)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.STATUS_SELLING)
        self.assertIsNone(self.product.reserved_buyer)

    def test_only_seller_can_change(self):
        with self.assertRaises(PermissionDenied):
            trade.change_status(self.product, self.buyer, Product.STATUS_RESERVED, buyer=self.buyer)

    def test_reserving_needs_a_buyer_who_is_not_the_seller(self):
        with self.assertRaises(trade.TradeError):
            trade.change_status(self.product, self.seller, Product.STATUS_RESERVED)
        with self.assertRaises(trade.TradeError):
            trade.change_status(self.product, self.seller, Product.STATUS_RESERVED, buyer=self.seller)

    def test_status_view_from_chat_room_sets_room_buyer(self):
        self.client.force_login(self.seller)
        response = self.client.post(
            reverse("product_status", args=[self.product.id]),
            {"status": "reserved", "room_id": self.room.id},
        )
        self.assertRedirects(response, reverse("chat_room", args=[self.room.id]))
        self.product.refresh_from_db()
        self.assertEqual((self.product.status, self.product.reserved_buyer), ("reserved", self.buyer))

    def test_status_view_by_non_seller_is_403(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse("product_status", args=[self.product.id]), {"status": "selling"})
        self.assertEqual(response.status_code, 403)

    def test_sold_product_blocks_new_chat_but_keeps_existing(self):
        trade.change_status(self.product, self.seller, Product.STATUS_SOLD, buyer=self.buyer)
        newcomer = make_user("newcomer")
        self.client.force_login(newcomer)
        response = self.client.get(reverse("chat_start", args=[self.product.id]))
        self.assertRedirects(response, reverse("product_detail", args=[self.product.id]))
        self.assertFalse(ChatRoom.objects.filter(buyer=newcomer).exists())
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("chat_start", args=[self.product.id]))
        self.assertRedirects(response, reverse("chat_room", args=[self.room.id]))

    def test_list_can_hide_sold_and_shows_badges(self):
        other = Product.objects.create(seller=self.seller, title="책상", content="원목", region="역삼동", price=1000)
        trade.change_status(other, self.seller, Product.STATUS_SOLD, buyer=self.buyer)
        response = self.client.get(reverse("product_list"))
        self.assertContains(response, "거래완료")
        response = self.client.get(reverse("product_list"), {"hide_sold": "1"})
        self.assertNotContains(response, "책상")
        self.assertContains(response, "자전거")


# ───────────── ① 고블린 광고 ─────────────

from .models import GoblinAd  # noqa: E402


class GoblinAdTests(TestCase):

    def setUp(self):
        self.seller = make_user("seller")
        self.viewer = make_user("viewer")
        self.product = Product.objects.create(
            seller=self.seller, title="캠핑의자", content="2회 사용", region="역삼동", price=20000,
        )
        self.now = timezone.now()

    def fund(self, user, amount):
        wallet = pay.get_wallet(user)
        wallet.balance = amount
        wallet.save()

    def test_buying_ad_costs_500_for_5_shows(self):
        self.fund(self.seller, 700)
        ad = pay.buy_goblin_ad(self.seller, self.product)
        self.assertEqual((ad.shows_left, ad.shows, ad.catches), (5, 0, 0))
        self.assertEqual(pay.get_wallet(self.seller).balance, 200)
        tx = PayTransaction.objects.get(user=self.seller)
        self.assertEqual((tx.kind, tx.amount, tx.product), (PayTransaction.KIND_AD, -500, self.product))

    def test_ad_purchase_rejections_keep_balance(self):
        self.fund(self.seller, 499)
        with self.assertRaises(pay.PayError):
            pay.buy_goblin_ad(self.seller, self.product)
        self.fund(self.viewer, 5000)
        with self.assertRaises(pay.PayError):
            pay.buy_goblin_ad(self.viewer, self.product)  # 남의 상품
        self.fund(self.seller, 5000)
        trade.change_status(self.product, self.seller, Product.STATUS_SOLD, buyer=self.viewer)
        with self.assertRaises(pay.PayError):
            pay.buy_goblin_ad(self.seller, self.product)  # 판매중 아님
        self.assertEqual(pay.get_wallet(self.seller).balance, 5000)
        self.assertEqual(pay.get_wallet(self.viewer).balance, 5000)

    def test_other_users_goblin_carries_the_ad(self):
        self.fund(self.seller, 500)
        pay.buy_goblin_ad(self.seller, self.product)
        result = pay.spawn_goblin(self.viewer, now=self.now)
        self.assertEqual(result["ad"]["title"], "캠핑의자")
        self.assertEqual(result["ad"]["url"], reverse("product_detail", args=[self.product.id]))
        ad = GoblinAd.objects.get()
        self.assertEqual((ad.shows_left, ad.shows), (4, 1))

        claimed = pay.claim_goblin(self.viewer, result["token"], now=self.now + timedelta(seconds=2))
        self.assertEqual(claimed["ad_url"], result["ad"]["url"])
        self.assertEqual(GoblinAd.objects.get().catches, 1)

    def test_seller_never_sees_own_ad_and_exhausted_ads_stop(self):
        self.fund(self.seller, 500)
        ad = pay.buy_goblin_ad(self.seller, self.product)
        self.assertIsNone(pay.spawn_goblin(self.seller, now=self.now).get("ad"))
        ad.shows_left = 0
        ad.save()
        self.assertIsNone(pay.spawn_goblin(self.viewer, now=self.now).get("ad"))

    def test_buy_view_redirects_to_detail(self):
        self.fund(self.seller, 600)
        self.client.force_login(self.seller)
        response = self.client.post(reverse("goblin_ad_buy", args=[self.product.id]))
        self.assertRedirects(response, reverse("product_detail", args=[self.product.id]))
        self.assertEqual(GoblinAd.objects.count(), 1)
        response = self.client.get(reverse("product_detail", args=[self.product.id]))
        self.assertEqual(response.context["ad_stats"]["shows_left"], 5)
        self.assertContains(response, "남은 노출")


class MyPageTests(TestCase):

    def setUp(self):
        self.me = make_user("me")
        self.other = make_user("other")
        make = lambda seller, title: Product.objects.create(
            seller=seller, title=title, content="내용", region="역삼동", price=1000,
        )
        self.selling = make(self.me, "판매중상품")
        self.reserved = make(self.me, "예약중상품")
        self.sold = make(self.me, "완료상품")
        self.bought = make(self.other, "내가산상품")
        self.wished = make(self.other, "찜한상품")
        trade.change_status(self.reserved, self.me, Product.STATUS_RESERVED, buyer=self.other)
        trade.change_status(self.sold, self.me, Product.STATUS_SOLD, buyer=self.other)
        trade.change_status(self.bought, self.other, Product.STATUS_SOLD, buyer=self.me)
        Wishlist.objects.create(user=self.me, product=self.wished)
        self.client.force_login(self.me)

    def titles(self, tab=None):
        url = reverse("my_page") + (f"?tab={tab}" if tab else "")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return [p.title for p in response.context["products"]]

    def test_login_required(self):
        self.client.logout()
        response = self.client.get(reverse("my_page"))
        self.assertEqual(response.status_code, 302)

    def test_default_tab_is_selling(self):
        self.assertEqual(self.titles(), ["판매중상품"])

    def test_each_tab_lists_its_products(self):
        self.assertEqual(self.titles("reserved"), ["예약중상품"])
        self.assertEqual(self.titles("sold"), ["완료상품"])
        self.assertEqual(self.titles("bought"), ["내가산상품"])
        self.assertEqual(self.titles("wish"), ["찜한상품"])

    def test_reserved_for_me_is_not_bought_yet(self):
        trade.change_status(self.wished, self.other, Product.STATUS_RESERVED, buyer=self.me)
        self.assertEqual(self.titles("bought"), ["내가산상품"])

    def test_unknown_tab_falls_back_and_counts_shown(self):
        response = self.client.get(reverse("my_page") + "?tab=hack")
        self.assertEqual(response.context["tab"], "selling")
        counts = {t["key"]: t["count"] for t in response.context["tabs"]}
        self.assertEqual(counts, {"selling": 1, "reserved": 1, "sold": 1, "bought": 1, "wish": 1})
        self.assertContains(response, reverse("pay_wallet"))


from . import level  # noqa: E402
from .models import ExpLog, TradeReview, UserLevel  # noqa: E402


class LevelFormulaTests(TestCase):

    def test_level_thresholds(self):
        self.assertEqual(level.level_info(0)["level"], 1)
        self.assertEqual(level.level_info(49)["level"], 1)
        self.assertEqual(level.level_info(50)["level"], 2)
        self.assertEqual(level.level_info(500)["level"], 5)
        self.assertEqual(level.level_info(2250)["level"], 10)

    def test_tiers_and_progress(self):
        info = level.level_info(75)  # Lv.2: 50 → 150
        self.assertEqual((info["floor"], info["next"], info["percent"]), (50, 150, 25))
        self.assertEqual(level.level_info(0)["tier_key"], "seed")
        self.assertEqual(level.level_info(500)["tier"], "새싹")
        self.assertEqual(level.level_info(2250)["tier_key"], "carrot")
        self.assertEqual(level.level_info(25 * 15 * 14)["tier_key"], "bigcarrot")
        self.assertEqual(level.level_info(25 * 20 * 19)["tier_key"], "golden")

    def test_max_level_30(self):
        info = level.level_info(10 ** 7)
        self.assertEqual(info["level"], 30)
        self.assertIsNone(info["next"])
        self.assertEqual(info["percent"], 100)


class ExpRulesTests(TestCase):

    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        self.product = Product.objects.create(
            seller=self.seller, title="자전거", content="튼튼", region="역삼동", price=50000,
        )

    def exp(self, user):
        return UserLevel.objects.get_or_create(user=user)[0].exp

    def test_exp_never_below_zero(self):
        level.add_exp(self.seller, ExpLog.KIND_REVIEW, 10)
        level.add_exp(self.seller, ExpLog.KIND_REVIEW, -30)
        level.add_exp(self.seller, ExpLog.KIND_REVIEW, -30)
        self.assertEqual(self.exp(self.seller), 0)
        self.assertEqual(
            list(self.seller.exp_logs.order_by("id").values_list("amount", flat=True)), [10, -10, 0]
        )

    def test_trade_complete_gives_both_30_once(self):
        trade.change_status(self.product, self.seller, Product.STATUS_SOLD, buyer=self.buyer)
        self.assertEqual(self.exp(self.seller), 30)
        self.assertEqual(self.exp(self.buyer), 30)
        level.reward_trade(self.product)  # 두 번 불려도 한 번만
        self.assertEqual(self.exp(self.seller), 30)

    def test_attendance_once_a_day(self):
        self.assertEqual(level.daily_attendance(self.buyer), 5)
        self.assertEqual(level.daily_attendance(self.buyer), 0)
        self.assertEqual(self.exp(self.buyer), 5)
        tomorrow = timezone.now() + timedelta(days=1)
        self.assertEqual(level.daily_attendance(self.buyer, now=tomorrow), 5)
        self.assertEqual(self.exp(self.buyer), 10)

    def test_post_reward_max_five_a_day(self):
        for _ in range(7):
            level.reward_post(self.seller)
        self.assertEqual(self.exp(self.seller), 10)

    def test_product_create_view_rewards_post(self):
        self.client.force_login(self.seller)
        self.client.post(reverse("product_create"), {
            "title": "책상", "content": "튼튼해요", "region": "역삼동", "price": 1000,
        })
        self.assertEqual(Product.objects.filter(title="책상").count(), 1)
        self.assertEqual(self.exp(self.seller), 2)


class TradeReviewTests(TestCase):

    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        self.stranger = make_user("stranger")
        self.product = Product.objects.create(
            seller=self.seller, title="자전거", content="튼튼", region="역삼동", price=50000,
        )
        self.url = reverse("review_write", args=[self.product.id])

    def complete(self):
        trade.change_status(self.product, self.seller, Product.STATUS_SOLD, buyer=self.buyer)

    def exp(self, user):
        return UserLevel.objects.get_or_create(user=user)[0].exp

    def test_review_before_sold_is_rejected(self):
        trade.change_status(self.product, self.seller, Product.STATUS_RESERVED, buyer=self.buyer)
        self.client.force_login(self.buyer)
        response = self.client.post(self.url, {"rating": "best"})
        self.assertRedirects(response, reverse("product_detail", args=[self.product.id]))
        self.assertFalse(TradeReview.objects.exists())

    def test_buyer_reviews_seller_with_praise(self):
        self.complete()
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.client.post(self.url, {
            "rating": "best", "praise_time": "on", "praise_kind": "on", "comment": "친절해요",
        })
        review = TradeReview.objects.get()
        self.assertEqual((review.reviewer, review.reviewee), (self.buyer, self.seller))
        self.assertEqual(self.exp(self.seller), 30 + 40 + 5 + 5)
        self.assertEqual(self.exp(self.buyer), 30 + 5)  # 거래 + 폼을 연 날의 출석

    def test_bad_rating_lowers_and_ignores_praise(self):
        self.complete()
        self.client.force_login(self.seller)
        self.client.post(self.url, {"rating": "bad", "praise_time": "on"})
        self.assertEqual(self.exp(self.buyer), 0)
        self.assertFalse(TradeReview.objects.get().praise_time)

    def test_duplicate_review_rejected(self):
        self.complete()
        self.client.force_login(self.buyer)
        self.client.post(self.url, {"rating": "good"})
        self.client.post(self.url, {"rating": "best"})
        self.assertEqual(TradeReview.objects.count(), 1)
        self.assertEqual(self.exp(self.seller), 30 + 20)

    def test_stranger_cannot_review(self):
        self.complete()
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(self.url, {"rating": "best"}).status_code, 403)
        self.assertFalse(TradeReview.objects.exists())

    def test_invalid_rating_shows_form_again(self):
        self.complete()
        self.client.force_login(self.buyer)
        response = self.client.post(self.url, {"rating": "great"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(TradeReview.objects.exists())

    def test_level_shown_on_detail_and_me(self):
        self.complete()
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("product_detail", args=[self.product.id]))
        self.assertContains(response, "Lv.1")
        response = self.client.get(reverse("my_page"))
        self.assertEqual(response.context["level"]["exp"], 35)  # 거래 30 + 출석 5


class HealthzTests(TestCase):
    """외부 크론이 Render 무료 서버를 깨워 두려고 찌르는 주소."""

    def test_healthz_is_light_and_public(self):
        with self.assertNumQueries(0):
            res = self.client.get(reverse("healthz"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.content, b"ok")
        self.assertIn("no-cache", res["Cache-Control"])
        self.assertNotIn("sessionid", res.cookies)

    def test_healthz_accepts_head(self):
        # UptimeRobot 같은 모니터는 기본으로 HEAD 요청을 보낸다
        res = self.client.head(reverse("healthz"))
        self.assertEqual(res.status_code, 200)

    def test_healthz_rejects_post(self):
        res = self.client.post(reverse("healthz"))
        self.assertEqual(res.status_code, 405)
