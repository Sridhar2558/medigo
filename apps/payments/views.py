import hashlib
import hmac
import io
import json
from datetime import timedelta
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpResponse, FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.views.decorators.cache import never_cache
from reportlab.pdfgen import canvas

from apps.core.services import account_shop, audit, role, terms
from apps.core.ui import table, link
from apps.shops.models import MedicalShop
from apps.shops.partner_views import shop_or_redirect
from apps.subscriptions.models import ShopSubscription, SubscriptionPlan
from apps.payments.models import PaymentTransaction
from apps.payments import gateway
from apps.payments.services import apply_payment, assert_current_mode


def payment_queryset(request):
    if request.user.platform_role == "admin":
        return PaymentTransaction.objects.all()
    if hasattr(request.user, "staff_membership"):
        raise PermissionDenied
    return PaymentTransaction.objects.filter(shop__owner=request.user)


@role("partner")
def subscription(request):
    shop, r = shop_or_redirect(request, owner=True)
    if r:
        return r
    base = account_shop(shop)
    s = ShopSubscription.objects.filter(shop=base).first()
    return render(request, "partner/subscription_detail.html", {
        "title": "Subscription center", "shop": base, "subscription": s,
        "plans": SubscriptionPlan.objects.filter(active=True).exclude(code="trial").order_by("price"),
    })


@role("partner")
def checkout(request, pk):
    shop, r = shop_or_redirect(request, owner=True)
    if r:
        return r
    shop = account_shop(shop)
    p = get_object_or_404(SubscriptionPlan, pk=pk, active=True)
    if p.code in ("trial", "enterprise") or p.price <= 0:
        raise PermissionDenied
    if shop.status != "approved":
        return render(request, "partner/feature_locked.html", {
            "title": "Pharmacy approval required", "description": "Your pharmacy must be verified before purchasing a subscription."
        }, status=403)
    configured = gateway.configured()
    if request.method == "POST" and configured:
        try:
            with transaction.atomic():
                # Serialize duplicate checkout clicks for the same shop. Reuse recent
                # unpaid orders with the same plan snapshot to avoid duplicate charges.
                locked_shop = MedicalShop.objects.select_for_update().get(pk=shop.pk)
                if locked_shop.status != "approved" or locked_shop.owner_id != request.user.pk:
                    raise PermissionDenied
                amount = int(p.price * 100)
                snapshot = terms(p)
                recent = PaymentTransaction.objects.filter(
                    shop=locked_shop, plan=p, status__in=["pending", "failed", "authorized"],
                    gateway_mode=gateway.mode(), amount=amount, duration=p.duration,
                    created__gte=timezone.now() - timedelta(hours=24),
                ).order_by("-created")
                t = next((row for row in recent if row.terms == snapshot), None)
                if t is None:
                    order = gateway.create_order(amount=amount, shop_id=locked_shop.pk, plan_id=p.pk)
                    t = PaymentTransaction.objects.create(
                        shop=locked_shop, plan=p, plan_name=p.name, amount=amount,
                        duration=p.duration, terms=snapshot, order_id=order["id"], gateway_mode=gateway.mode(),
                    )
                    audit(request.user, "payment_order_created", t.pk)
            return redirect("partner-payment", pk=t.pk)
        except (gateway.GatewayUnavailable, gateway.PaymentMismatch, IntegrityError):
            messages.error(request, "Payment order could not be created. No subscription was activated. Try again.")
    return render(request, "partner/checkout.html", {
        "title": "Review subscription", "plan": p, "configured": configured, "gateway_mode": gateway.mode(),
    })


@role("partner", "admin")
@never_cache
def payment(request, pk):
    t = get_object_or_404(payment_queryset(request), pk=pk)
    compatible = t.gateway_mode in ("unknown", gateway.mode())
    owner = request.user.platform_role == "partner"
    can_pay = gateway.configured() and compatible and owner and t.status in ("pending", "failed")
    response = render(request, "partner/payment_detail.html", {
        "title": "Subscription payment", "payment": t, "key": settings.RAZORPAY_KEY_ID if owner else "",
        "can_pay": can_pay,
        "can_check": gateway.configured() and compatible and t.status != "paid",
        "events": t.paymentevent_set.all().order_by("-created"),
        "gateway_mode": t.gateway_mode if t.gateway_mode != "unknown" else gateway.mode(),
    })
    if can_pay:
        # Standard Checkout can open a bank authentication popup. Keep the
        # default opener isolation on all other pages.
        response["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
    return response


@role("partner")
@require_POST
def verify_checkout(request, pk):
    t = get_object_or_404(payment_queryset(request), pk=pk)
    order_id = request.POST.get("razorpay_order_id", "")
    payment_id = request.POST.get("razorpay_payment_id", "")
    signature = request.POST.get("razorpay_signature", "")
    # A checkout response alone is not proof that a payment was captured.
    if order_id != t.order_id or not gateway.verify_checkout_signature(t.order_id, payment_id, signature):
        audit(request.user, "payment_signature_rejected", t.pk)
        return HttpResponse("Payment verification failed. No subscription was activated.", status=400)
    try:
        assert_current_mode(t)
        entity = gateway.fetch_payment(payment_id)
        t = apply_payment(t.pk, entity, source="checkout")
        if t.status == "paid":
            messages.success(request, "Payment verified. Your subscription has been activated.")
        else:
            messages.info(request, "Payment is not captured yet. Check payment status before trying again.")
    except (gateway.GatewayUnavailable, gateway.PaymentMismatch, IntegrityError):
        messages.warning(request, "Payment could not be confirmed yet. Check payment status; do not pay again until you verify the previous attempt.")
    return redirect("partner-payment", pk=t.pk)


@role("partner", "admin")
@require_POST
def reconcile(request, pk):
    t = get_object_or_404(payment_queryset(request), pk=pk)
    if t.status == "paid":
        return redirect("partner-payment", pk=t.pk)
    try:
        assert_current_mode(t)
        items = gateway.list_order_payments(t.order_id)
        if not items:
            messages.info(request, "No payment has been recorded for this order yet.")
        else:
            # Prefer a captured charge, then an authorized payment, then other attempts.
            rank = {"captured": 3, "authorized": 2, "failed": 1, "created": 0, "refunded": 0}
            for entity in sorted(items, key=lambda p: rank.get(p.get("status"), -1) if isinstance(p, dict) else -1, reverse=True):
                t = apply_payment(t.pk, entity, source="reconcile")
                if t.status in ("paid", "authorized"):
                    break
            if t.status == "paid":
                messages.success(request, "Payment verified. Your subscription has been activated.")
            else:
                messages.info(request, "No captured payment yet. Check again before making another payment.")
    except (gateway.GatewayUnavailable, gateway.PaymentMismatch, IntegrityError):
        messages.warning(request, "Unable to confirm payment status. Please try again; no additional payment is needed to check.")
    return redirect("partner-payment", pk=t.pk)


@role("partner")
def history(request):
    if hasattr(request.user, "staff_membership"):
        raise PermissionDenied
    return table(request, "Payments and receipts", ["Plan", "Amount (₹)", "Mode", "Status", "Date"], [
        ([t.plan_name,t.rupees,t.get_gateway_mode_display(),t.status,t.created],[link("View","partner-payment",t.pk)]+([link("Receipt","receipt",t.pk)] if t.status=="paid" else []))
        for t in PaymentTransaction.objects.filter(shop__owner=request.user).order_by("-created")
    ])


@role("admin", "partner")
def receipt(request, pk):
    t = get_object_or_404(payment_queryset(request), pk=pk, status="paid")
    out = io.BytesIO()
    c = canvas.Canvas(out)
    c.setFont("Helvetica-Bold", 22)
    c.drawString(50, 790, "Medigo | Subscription receipt")
    c.setFont("Helvetica", 12)
    lines = [f"Receipt #{t.pk}", f"Pharmacy: {t.shop.name}", f"Plan: {t.plan_name}",
             f"Amount: INR {t.rupees}", f"Gateway payment: {t.payment_id}",
             f"Paid: {(t.paid_at or t.created).date()}", f"Mode: {t.get_gateway_mode_display()}",
             "This is a subscription receipt, not a medicine purchase."]
    for i, line in enumerate(lines):
        c.drawString(50, 750-i*25, line)
    c.save()
    out.seek(0)
    audit(request.user, "receipt_downloaded", t.pk)
    return FileResponse(out, as_attachment=True, filename=f"medigo_receipt_{t.pk}.pdf")


@csrf_exempt
@require_POST
def webhook(request):
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    raw = request.body
    sig = request.headers.get("X-Razorpay-Signature", "")
    if not secret or not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest(), sig):
        return HttpResponse(status=400)
    try:
        data = json.loads(raw)
        kind = data["event"]
        if kind not in ("payment.captured", "payment.failed", "payment.authorized", "order.paid"):
            return HttpResponse(status=200)
        entity = data["payload"]["payment"]["entity"]
        order_id = entity["order_id"]
        event_id = request.headers.get("X-Razorpay-Event-Id") or hashlib.sha256(raw).hexdigest()
        if not gateway.gateway_id(order_id, "order") or len(event_id) > 180:
            return HttpResponse(status=400)
        expected = {"payment.captured": "captured", "order.paid": "captured",
                    "payment.failed": "failed", "payment.authorized": "authorized"}[kind]
        if entity.get("status") != expected:
            return HttpResponse(status=400)
    except (KeyError, TypeError, ValueError, AttributeError):
        return HttpResponse(status=400)
    t = PaymentTransaction.objects.filter(order_id=order_id).first()
    if not t:
        return HttpResponse(status=200) # signed event for another application/order
    try:
        # Legacy records are allowed; new records are tied to test/live mode.
        if gateway.configured():
            assert_current_mode(t)
        apply_payment(t.pk, entity, source="webhook", event_id="webhook:" + event_id, event_name=kind)
    except (gateway.PaymentMismatch, IntegrityError):
        return HttpResponse(status=400)
    return HttpResponse(status=200)
