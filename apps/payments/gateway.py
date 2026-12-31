"""Razorpay API adapter. Never log credentials, raw gateway errors or payment payloads."""
import hashlib
import hmac
import os
import re
from uuid import uuid4

import razorpay
from django.conf import settings


class GatewayUnavailable(Exception):
    pass


class PaymentMismatch(Exception):
    pass


def configured():
    return bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET)


def mode():
    key = settings.RAZORPAY_KEY_ID
    if key.startswith("rzp_test_"):
        return "test"
    if key.startswith("rzp_live_"):
        return "live"
    return "unknown"


def client():
    if not configured():
        raise GatewayUnavailable("Razorpay is not configured.")
    c = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    ca_bundle = settings.RAZORPAY_CA_BUNDLE or os.getenv("REQUESTS_CA_BUNDLE", "")
    if ca_bundle:
        c.cert_path = ca_bundle
    return c


def _call(fn):
    try:
        return fn()
    except Exception as exc:
        # Provider responses can contain personal/financial information. Do not echo them.
        raise GatewayUnavailable("Razorpay could not be reached. Try checking the payment status again.") from exc


def gateway_id(value, prefix):
    return isinstance(value, str) and bool(re.fullmatch(prefix + r"_[A-Za-z0-9_]{1,120}", value))


def create_order(*, amount, shop_id, plan_id):
    if type(amount) is not int or amount < 100:
        raise PaymentMismatch("The subscription must cost at least ₹1.")
    c = client()
    data = {
        "amount": amount,
        "currency": "INR",
        "receipt": "medigo_" + uuid4().hex,
        "partial_payment": False,
        "notes": {"shop_id": str(shop_id), "plan_id": str(plan_id), "purpose": "pharmacy_subscription"},
    }
    response = _call(lambda: c.order.create(data, timeout=(5, 15)))
    if (not isinstance(response, dict) or not gateway_id(response.get("id"), "order")
            or response.get("amount") != amount or response.get("currency") != "INR"):
        raise PaymentMismatch("The provider returned an unexpected order. No subscription was activated.")
    return response


def verify_checkout_signature(order_id, payment_id, signature):
    """Use the database's order ID, not an untrusted browser-supplied order ID."""
    if not configured() or not gateway_id(payment_id, "pay") or not isinstance(signature, str):
        return False
    if not re.fullmatch(r"[0-9a-f]{64}", signature):
        return False
    expected = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def fetch_payment(payment_id):
    if not gateway_id(payment_id, "pay"):
        raise PaymentMismatch("Invalid payment identifier.")
    c = client()
    result = _call(lambda: c.payment.fetch(payment_id, timeout=(5, 15)))
    if not isinstance(result, dict) or result.get("id") != payment_id:
        raise PaymentMismatch("The provider returned an unexpected payment.")
    return result


def list_order_payments(order_id):
    if not gateway_id(order_id, "order"):
        raise PaymentMismatch("Invalid order identifier.")
    c = client()
    result = _call(lambda: c.order.payments(order_id, timeout=(5, 15)))
    if not isinstance(result, dict) or not isinstance(result.get("items"), list):
        raise PaymentMismatch("The provider returned an unexpected payment list.")
    return result["items"]


def check_credentials():
    """Read-only diagnostic: test authentication without creating orders or payments."""
    c = client()
    result = _call(lambda: c.order.all({"count": 1}, timeout=(5, 15)))
    if not isinstance(result, dict) or "items" not in result:
        raise GatewayUnavailable("Unexpected Razorpay response.")
