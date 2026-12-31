import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from apps.core.models import AuditLog
from apps.core.services import terms
from apps.payments.models import PaymentEvent, PaymentTransaction
from apps.payments import gateway
from apps.shops.models import MedicalShop, ShopStaff
from apps.subscriptions.models import SubscriptionHistory, SubscriptionPlan, ShopSubscription

User = get_user_model()


@override_settings(RAZORPAY_KEY_ID="rzp_test_fixture", RAZORPAY_KEY_SECRET="fixture-key-secret", RAZORPAY_WEBHOOK_SECRET="fixture-webhook-secret")
class RazorpayIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_medigo", verbosity=0)
        cls.owner = User.objects.create_user("merchant", role="partner")
        cls.other = User.objects.create_user("other_merchant", role="partner")
        cls.customer = User.objects.create_user("buyer", role="customer")
        cls.admin = User.objects.create_superuser("admin_test")
        cls.shop = MedicalShop.objects.create(owner=cls.owner, name="Example shop", owner_name="Example",
            phone="0000000000", email="example@example.invalid", address="Test", city="Test", district="Test",
            state="Test", pin="123456", registration_number="TEST-REGISTER", license_number="TEST-LICENSE",
            license_valid_until=timezone.localdate()+timedelta(days=365), pharmacist="Test", status="approved")
        cls.plan = SubscriptionPlan.objects.get(code="basic")
        cls.t = PaymentTransaction.objects.create(shop=cls.shop, plan=cls.plan, plan_name=cls.plan.name,
            amount=49900, duration=30, terms=terms(cls.plan), order_id="order_fixture", gateway_mode="test")
        cls.staff = User.objects.create_user("fixture_staff", role="partner")
        ShopStaff.objects.create(shop=cls.shop, user=cls.staff, active=True)

    def setUp(self):
        self.client.force_login(self.owner)

    def entity(self, **kwargs):
        return {"id":"pay_fixture","order_id":self.t.order_id,"currency":"INR","amount":49900,
                "status":"captured","captured":True,"amount_refunded":0,**kwargs}

    def signature(self, payment_id="pay_fixture", order_id=None):
        return hmac.new(b"fixture-key-secret",f"{order_id or self.t.order_id}|{payment_id}".encode(),hashlib.sha256).hexdigest()

    def verify(self, **kwargs):
        return self.client.post(reverse("payment-verify",args=[self.t.pk]), {"razorpay_order_id":self.t.order_id,
            "razorpay_payment_id":"pay_fixture","razorpay_signature":self.signature(),**kwargs})

    def assert_unpaid(self):
        self.t.refresh_from_db()
        self.assertNotEqual(self.t.status,"paid")
        self.assertFalse(ShopSubscription.objects.filter(shop=self.shop).exists())

    def webhook(self, entity, event="payment.captured", event_id="evt_fixture", secret=b"fixture-webhook-secret"):
        raw=json.dumps({"event":event,"payload":{"payment":{"entity":entity}}}).encode()
        sig=hmac.new(secret,raw,hashlib.sha256).hexdigest()
        return self.client.post(reverse("payment-webhook"),data=raw,content_type="application/json",
             HTTP_X_RAZORPAY_SIGNATURE=sig,HTTP_X_RAZORPAY_EVENT_ID=event_id)

    @override_settings(RAZORPAY_WEBHOOK_SECRET="")
    def test_checkout_available_without_webhook(self):
        page=self.client.get(reverse("partner-checkout",args=[self.plan.pk]))
        self.assertContains(page,"Continue to secure payment")
        self.assertContains(page,"Test Mode")
        self.assertNotContains(page,"fixture-key-secret")
        page=self.client.get(reverse("partner-payment",args=[self.t.pk]))
        self.assertContains(page,reverse("payment-verify",args=[self.t.pk]))
        self.assertContains(page,"rzp_test_fixture")
        self.assertNotContains(page,"fixture-key-secret")

    @override_settings(SECURE_CROSS_ORIGIN_OPENER_POLICY="same-origin")
    def test_checkout_popup_policy_is_scoped(self):
        url = reverse("partner-payment", args=[self.t.pk])
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.headers.get("Cross-Origin-Opener-Policy"), "same-origin-allow-popups")
        self.assertIn("no-store", page.headers.get("Cache-Control", ""))
        self.assertContains(page, "popup-fix-2")
        self.assertEqual(self.client.get(reverse("home")).headers.get("Cross-Origin-Opener-Policy"), "same-origin")
        self.client.force_login(self.admin)
        admin_page = self.client.get(url)
        self.assertEqual(admin_page.headers.get("Cross-Origin-Opener-Policy"), "same-origin")
        self.assertNotContains(admin_page, "pay-button")

    def test_order_uses_trusted_plan_and_reuses_pending(self):
        self.t.delete()
        with patch("apps.payments.gateway.create_order",return_value={"id":"order_created"}) as create:
            url=reverse("partner-checkout",args=[self.plan.pk])
            self.assertEqual(self.client.post(url,{"amount":"1","currency":"USD"}).status_code,302)
            create.assert_called_once_with(amount=49900,shop_id=self.shop.pk,plan_id=self.plan.pk)
            self.assertEqual(self.client.post(url).status_code,302)
            self.assertEqual(create.call_count,1)
        t=PaymentTransaction.objects.get(order_id="order_created")
        self.assertEqual(t.amount,49900)
        self.assertEqual(t.currency,"INR")
        self.assertEqual(t.gateway_mode,"test")

    def test_order_adapter_contract(self):
        with patch("apps.payments.gateway.client") as mock:
            mock.return_value.order.create.return_value={"id":"order_new","amount":49900,"currency":"INR"}
            gateway.create_order(amount=49900,shop_id=self.shop.pk,plan_id=self.plan.pk)
            payload=mock.return_value.order.create.call_args.args[0]
            self.assertEqual(payload["amount"],49900)
            self.assertFalse(payload["partial_payment"])
            self.assertEqual(payload["notes"]["purpose"],"pharmacy_subscription")

    def test_order_provider_error_does_not_activate(self):
        self.t.delete()
        with patch("apps.payments.gateway.create_order",side_effect=gateway.GatewayUnavailable):
            r=self.client.post(reverse("partner-checkout",args=[self.plan.pk]))
        self.assertContains(r,"Payment order could not be created")
        self.assertFalse(PaymentTransaction.objects.exists())
        self.assertFalse(ShopSubscription.objects.filter(shop=self.shop).exists())

    @override_settings(RAZORPAY_WEBHOOK_SECRET="")
    def test_checkout_signature_and_capture_activate_without_webhook(self):
        with patch("apps.payments.gateway.fetch_payment",return_value=self.entity()) as fetch:
            self.assertRedirects(self.verify(),reverse("partner-payment",args=[self.t.pk]))
            fetch.assert_called_once_with("pay_fixture")
        self.t.refresh_from_db()
        self.assertEqual(self.t.status,"paid")
        self.assertIsNotNone(self.t.paid_at)
        self.assertEqual(self.t.payment_id,"pay_fixture")
        self.assertTrue(ShopSubscription.objects.get(shop=self.shop).eligible)
        self.assertEqual(self.client.get(reverse("receipt",args=[self.t.pk])).status_code,200)
        self.assertTrue(AuditLog.objects.filter(action="payment_verified").exists())

    def test_bad_signature_rejected_without_provider_request(self):
        with patch("apps.payments.gateway.fetch_payment") as fetch:
            self.assertEqual(self.verify(razorpay_signature="0"*64).status_code,400)
            fetch.assert_not_called()
        self.assert_unpaid()

    def test_wrong_order_rejected(self):
        with patch("apps.payments.gateway.fetch_payment") as fetch:
            self.assertEqual(self.verify(razorpay_order_id="order_other").status_code,400)
            fetch.assert_not_called()
        self.assert_unpaid()

    def test_gateway_amount_currency_or_order_mismatch(self):
        for bad in ({"amount":100},{"currency":"USD"},{"order_id":"order_other"},{"captured":False},{"amount_refunded":100}):
            with self.subTest(bad=bad):
                with patch("apps.payments.gateway.fetch_payment",return_value=self.entity(**bad)):
                    self.assertEqual(self.verify().status_code,302)
                self.assert_unpaid()

    def test_authorized_payment_not_activated(self):
        with patch("apps.payments.gateway.fetch_payment",return_value=self.entity(status="authorized",captured=False)):
            self.assertEqual(self.verify().status_code,302)
        self.t.refresh_from_db()
        self.assertEqual(self.t.status,"authorized")
        self.assert_unpaid()
        self.assertNotContains(self.client.get(reverse("partner-payment",args=[self.t.pk])),'id="pay-button"')

    def test_checkout_and_webhook_duplicate_no_double_renewal(self):
        with patch("apps.payments.gateway.fetch_payment",return_value=self.entity()):
            self.verify(); self.verify()
        end=ShopSubscription.objects.get(shop=self.shop).ends
        self.assertEqual(self.webhook(self.entity()).status_code,200)
        self.assertEqual(self.webhook(self.entity()).status_code,200)
        self.assertEqual(self.webhook(self.entity(),event="order.paid",event_id="evt_paid").status_code,200)
        self.assertEqual(ShopSubscription.objects.get(shop=self.shop).ends,end)
        self.assertEqual(SubscriptionHistory.objects.filter(subscription__shop=self.shop).count(),1)
        self.assertEqual(PaymentEvent.objects.count(),3)

    def test_reconcile_captured_without_browser_return(self):
        url=reverse("payment-check",args=[self.t.pk])
        with patch("apps.payments.gateway.list_order_payments",return_value=[
            self.entity(id="pay_failed",status="failed",captured=False),self.entity()
        ]) as fetch:
            self.assertEqual(self.client.post(url).status_code,302)
            fetch.assert_called_once_with(self.t.order_id)
        self.t.refresh_from_db()
        self.assertEqual(self.t.status,"paid")
        self.assertEqual(self.t.payment_id,"pay_fixture")

    def test_late_failed_webhook_does_not_downgrade_paid(self):
        self.assertEqual(self.webhook(self.entity()).status_code,200)
        end=ShopSubscription.objects.get(shop=self.shop).ends
        self.assertEqual(self.webhook(self.entity(id="pay_oldfail",status="failed",captured=False),
             event="payment.failed",event_id="evt_fail").status_code,200)
        self.t.refresh_from_db()
        self.assertEqual(self.t.status,"paid")
        self.assertEqual(ShopSubscription.objects.get(shop=self.shop).ends,end)

    def test_failed_webhook_and_retry(self):
        self.assertEqual(self.webhook(self.entity(id="pay_oldfail",status="failed",captured=False),
             event="payment.failed",event_id="evt_fail").status_code,200)
        self.t.refresh_from_db()
        self.assertEqual(self.t.status,"failed")
        self.assert_unpaid()
        self.assertContains(self.client.get(reverse("partner-payment",args=[self.t.pk])),'id="pay-button"')
        self.assertEqual(self.webhook(self.entity(),event_id="evt_retry").status_code,200)
        self.t.refresh_from_db()
        self.assertEqual(self.t.status,"paid")

    def test_webhook_signature_and_status_mismatch(self):
        self.assertEqual(self.webhook(self.entity(),secret=b"incorrect").status_code,400)
        self.assertEqual(self.webhook(self.entity(status="authorized")).status_code,400)
        self.assert_unpaid()

    def test_other_roles_cannot_verify_or_check(self):
        for user in (self.other,self.customer,self.staff):
            self.client.force_login(user)
            self.assertIn(self.verify().status_code,(403,404))
            self.assertIn(self.client.post(reverse("payment-check",args=[self.t.pk])).status_code,(403,404))
        self.assert_unpaid()

    def test_csrf_required_and_get_rejected(self):
        c=Client(enforce_csrf_checks=True)
        c.force_login(self.owner)
        self.assertEqual(c.post(reverse("payment-verify",args=[self.t.pk]),{}).status_code,403)
        self.assertEqual(c.post(reverse("payment-check",args=[self.t.pk]),{}).status_code,403)
        self.assertEqual(c.get(reverse("payment-check",args=[self.t.pk])).status_code,405)

    @override_settings(RAZORPAY_KEY_ID="rzp_live_fixture")
    def test_cannot_reconcile_different_mode(self):
        with patch("apps.payments.gateway.list_order_payments") as fetch:
            self.assertEqual(self.client.post(reverse("payment-check",args=[self.t.pk])).status_code,302)
            fetch.assert_not_called()
        self.assert_unpaid()

    def test_api_error_does_not_activate(self):
        with patch("apps.payments.gateway.fetch_payment",side_effect=gateway.GatewayUnavailable):
            response=self.verify()
            self.assertEqual(response.status_code,302)
        self.assert_unpaid()
