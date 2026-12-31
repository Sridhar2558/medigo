"""Shared, transactional settlement logic for Checkout, polling and signed webhooks."""
from django.db import transaction
from django.utils import timezone

from apps.core.services import activate, audit, notify
from apps.payments.models import PaymentEvent, PaymentTransaction
from apps.payments.gateway import PaymentMismatch, gateway_id, mode


def validate_payment(t, entity):
    if (not isinstance(entity, dict) or not gateway_id(entity.get("id"), "pay")
            or entity.get("order_id") != t.order_id
            or type(entity.get("amount")) is not int or entity["amount"] != t.amount
            or entity.get("currency") != t.currency):
        raise PaymentMismatch("Payment does not match this subscription order.")
    status = entity.get("status")
    if status not in ("created", "authorized", "captured", "failed", "refunded"):
        raise PaymentMismatch("Unexpected gateway payment status.")
    return status


@transaction.atomic
def apply_payment(transaction_id, entity, *, source, event_id=None, event_name=None):
    """Validate the trusted gateway entity and settle at most once.

    Caller must authenticate the source (server API or HMAC-verified webhook).
    """
    t = PaymentTransaction.objects.select_for_update().get(pk=transaction_id)
    status = validate_payment(t, entity)
    pid = entity["id"]
    event_id = event_id or f"{source}:{pid}:{status}"
    event_name = event_name or f"{source}.{status}"
    prior = PaymentEvent.objects.filter(event_id=event_id).first()
    if prior:
        if prior.transaction_id != t.pk:
            raise PaymentMismatch("Payment event already belongs to a different order.")
        return t
    # Already fulfilled orders are immutable: a late failure cannot revoke or
    # extend a subscription, and another captured ID is not a second purchase.
    if t.status == "paid":
        if status == "captured" and t.payment_id != pid:
            raise PaymentMismatch("This order was already settled with another payment.")
    elif status == "captured":
        if entity.get("captured") is False or entity.get("amount_refunded", 0) != 0:
            raise PaymentMismatch("Payment is not fully captured and unrefunded.")
        if PaymentTransaction.objects.filter(payment_id=pid).exclude(pk=t.pk).exists():
            raise PaymentMismatch("Payment was already linked to a different order.")
        t.status = "paid"
        t.payment_id = pid
        t.paid_at = timezone.now()
        t.save(update_fields=["status", "payment_id", "paid_at"])
        activate(t.shop, t.plan, "Verified Razorpay payment " + t.order_id,
                 duration=t.duration, snapshot=t.terms, extend=True)
        audit(None, "payment_verified", t.pk, source=source, payment_id=pid)
        notify(t.shop.owner, "Subscription activated", t.plan_name)
    elif status == "authorized":
        t.status = "authorized"
        t.save(update_fields=["status"])
    elif status == "failed" and t.status != "authorized":
        t.status = "failed"
        t.save(update_fields=["status"])
        audit(None, "payment_failed", t.pk, source=source)
    # No authorization, failed attempt, refund or client-side cancellation grants access.
    PaymentEvent.objects.create(event_id=event_id, transaction=t, event=event_name)
    return t


def assert_current_mode(t):
    if t.gateway_mode not in ("unknown", mode()):
        raise PaymentMismatch("This order belongs to a different Razorpay mode.")
