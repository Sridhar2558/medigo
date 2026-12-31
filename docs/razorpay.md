# Razorpay integration — Medigo

The integration is for one-time pharmacy **subscription payments only**. It is not a medicine payment, delivery checkout, or automatic renewal mandate.

## Local configuration

For a fresh project, run setup_windows.bat. For an existing project, back up your database, preserve your .env, copy the updated source files, activate your virtual environment, install requirements if needed, and run:

    python manage.py migrate
    python manage.py check

On Windows, double-click configure_razorpay.bat. Or run:

    python manage.py configure_razorpay
    python manage.py check_razorpay
    python manage.py runserver

The configuration command prompts for a Key ID, a hidden Key Secret, and an optional separate webhook secret. It updates the local .env without replacing unrelated settings. Environment variables already set outside .env take precedence. The credential-check command is read-only: it checks an order-list response without creating a payment or order. Restart Django after configuration.

You can instead edit your private .env manually:

    RAZORPAY_KEY_ID=your_test_key_id
    RAZORPAY_KEY_SECRET=your_test_key_secret
    RAZORPAY_WEBHOOK_SECRET=

The archive does not contain actual credentials. Never put the Key Secret into HTML, JavaScript, GitHub, logs or a shared ZIP. The Key ID is public. Rotate a secret if it was accidentally shared or committed. Only configure your own provider credentials.

## Purchase workflow

1. Sign in to the Pharmacy Partner account at /login/partner/. The shop must be approved; use an eligible development shop.
2. Visit /partner/subscription/, choose Basic, Standard, or Premium, and review the price and duration. Trial and Enterprise have separate handling.
3. Continue to secure payment. The server creates a Razorpay order with the amount in paise from the subscription plan (not a browser-submitted amount), currency INR and partial payment disabled. The order and a snapshot of entitlements are saved in the database. Matching recent unpaid orders are reused.
4. Pay with Razorpay opens Standard Checkout. Test credentials display a Test Mode warning. Use official Razorpay test payment details only.
5. On a successful Checkout callback, the browser submits payment ID, order ID and signature through a CSRF-protected form. The backend verifies the HMAC using the original database order ID and secret, fetches the payment through Razorpay, then verifies the exact order, amount, currency, payment ID and captured/refund state.
6. A captured, matching payment activates the subscription, records an audit event and sends a notification. Authorized but not captured payments do not activate access.
7. If the browser is closed, the gateway is unavailable, or confirmation is delayed, open Payments & Receipts and use Check payment status. This fetches the saved order's payments directly from Razorpay. Check before retrying, to avoid a duplicate payment.
8. View the verified transaction and download its PDF receipt. A test-mode receipt is labelled as such.

All settlement paths share a transaction and a database lock. Unique gateway payment/event identifiers prevent replay from extending access twice. Payment failure, cancellation and unverified responses do not activate a plan. Successful paid status is not overwritten by a late failure event. A test/live mode marker guards against checking orders with the wrong mode. Legacy orders have an unknown mode. Test transactions are excluded from the admin's verified live receipts KPI.

## Automatic capture

Configure automatic capture in Razorpay Dashboard's payment capture settings. An authorized payment is not a captured payment. Medigo deliberately does not force capture on ambiguous transactions or blindly trust the browser callback. If an order remains authorized, check the provider dashboard and revisit the payment page.

## Webhooks (deployed HTTPS site)

A webhook is recommended for reconciliation when a user closes their browser. It is optional on localhost, where Razorpay cannot directly reach 127.0.0.1.

- Choose a strong dedicated webhook signing secret. It is **not** the API Key Secret.
- In Razorpay Dashboard → Webhooks, set the URL to the actual public HTTPS Medigo domain plus /payments/razorpay/webhook/.
- Subscribe to payment.captured, payment.authorized, payment.failed and order.paid.
- Keep the webhook signing secret in the server's private .env (RAZORPAY_WEBHOOK_SECRET) and set the matching secret in the provider dashboard. Restart Django.
- The endpoint validates HMAC-SHA256 over the raw request bytes and deduplicates the provider event identifier. No session is required for that endpoint; it accepts authenticated provider events only. Unknown signed order events are acknowledged without activating anything.

Use separate test/staging and live databases and credentials. Before opening live payment collection, verify provider account activation, SSL/TLS, secure deployment, capture configuration, refunds and accounting procedures, and a real end-to-end sandbox payment. Automatic refund handling, recurring mandates, chargeback reconciliation and automatic revocation after refunds are not implemented; review them manually with the provider before production.

## Diagnostics and troubleshooting

- Invalid or missing keys: run configure_razorpay and check_razorpay; verify your provider mode and restart.
- No payment methods visible: check the Razorpay account and connection.
- Payment pending: check the existing order rather than create a second purchase.
- Browser closed: use Check payment status, or allow the configured signed webhook to settle.
- Network/TLS error: ensure access to api.razorpay.com and checkout.razorpay.com. If your authorized managed network uses a custom trust chain, set the path using RAZORPAY_CA_BUNDLE or REQUESTS_CA_BUNDLE; do not disable TLS certificate validation.
- Visible test payments are simulated transactions and must not be counted as real revenue.

### Blank authentication pop-up (about:blank)
The payment detail view now sends `Cross-Origin-Opener-Policy: same-origin-allow-popups` only when the pharmacy owner is eligible to open Checkout. Django retains its usual policy on other views. The payment detail page is not cached, and the Checkout JavaScript URL has a new version to refresh the browser cache.

Upgrade the existing project by stopping Django, backing up the existing source and copying the updated `apps/payments/views.py`, `static/js/razorpay-checkout.js` and `templates/partner/payment_detail.html` from the archive to the corresponding locations. Preserve your existing database, .env and virtual environment. No database migration is needed for this hotfix. Remove any previous global COOP workaround if present. Restart Django and reload the payment page with Ctrl+F5.

After logging in and checking the existing payment status, open the unpaid payment page. In browser developer tools (F12), select Network, reload, choose the payment page document request, and look for the response header `Cross-Origin-Opener-Policy: same-origin-allow-popups`. If absent, verify that the correct Django project is running and that no reverse proxy changes the header. If the correct header is present but the mock bank popup still fails, allow popups for the site and test from a clean browser profile and a different trusted connection. Close Checkout to see the gateway error code, source, step and reason on the payment page (when Razorpay sends a failure event). If no such event is delivered, collect the browser console/network error and the provider dashboard payment status. Do not share API secrets, card information, cookies, or raw authenticated requests.

The page never treats a popup, failed callback, or client diagnostic as proof of payment. Verification and capture checks are unchanged.

## Verification

- A read-only authenticated SDK request against Razorpay Test Mode using the supplied keys succeeded on 31 Dec 2026. No order or payment was created for that diagnostic.
- 19 Razorpay-specific tests cover authenticated callback, CSRF, roles/ownership, server pricing, order reuse, capture gating, invalid signatures, provider failures, webhook duplication and failure, mode isolation, manual reconciliation and receipt generation; 34 existing project tests also passed (53 total). A local JavaScript regression check also confirms failure diagnostics survive modal dismissal, exclude raw error data, and do not submit the verification form; success submits once. Real payment completion through the hosted Checkout and live webhook delivery still need a user-operated test transaction.

Official reference:
- Standard Checkout integration: https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps/
- Razorpay order states: https://razorpay.com/docs/payments/orders/
