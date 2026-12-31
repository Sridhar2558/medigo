# Deployment and provider configuration
## Environment
Copy .env.example to .env. Use a randomly generated secret (for example, Python secrets.token_urlsafe(64)), set DEBUG=0 for production, configure ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS to real domains. Restrict access to the environment file. Keep DB credentials and all provider credentials secret.

For PostgreSQL populate DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT. Run migrations against a new database or back up existing data. Use HTTPS and a reverse proxy; secure-cookie and HTTPS settings are enabled outside DEBUG. Set trusted forwarded headers only at your own proxy. Ensure private storage is never mounted as a public web directory. Media should be served from a safe separate origin or validated storage. Run python manage.py collectstatic. Configure regular backups and a migration rollback strategy.

The provided Compose stack uses PostgreSQL, Redis, Django/Gunicorn, Celery worker/beat and Nginx on local port 8080. For local testing use DEBUG=1 and provide DB_PASSWORD. For production adapt nginx to actual domain and TLS, set DEBUG=0, and run database/worker health checks. Create the admin with docker compose exec web python manage.py createsuperuser. Compose deployment has not been executed here.

## OTP
The local console development mode requires no keys and prints codes to server logs. In production set SMS_WEBHOOK_URL to your own authorized SMS gateway adapter and SMS_WEBHOOK_TOKEN to its credential. Adapter contract: accept the mobile and six-digit code in JSON and use the correct registered template/provider to deliver a message. A successful response only means the adapter accepted it. Medigo never stores the plaintext OTP; the database retains a password-hash and attempt/expiry status. Production SMS provider selection, onboarding, provider templates, and delivery tests are necessary.

## Email
Set EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend, EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, DEFAULT_FROM_EMAIL. The development default is console email. Email password reset is available for password accounts; partner/customer mobile sign-ins continue via OTP.

## Razorpay

Run python manage.py configure_razorpay or configure_razorpay.bat on Windows. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET in your private .env. Use test keys first. The browser receives only the public Key ID, order reference, amount and currency. Signed browser verification and a read-only provider lookup work on localhost; webhook configuration is not required for local checkout.

For a deployed site, configure HTTPS and a dedicated RAZORPAY_WEBHOOK_SECRET with the same value in the Razorpay Dashboard webhook configuration. Subscribe to payment.captured, payment.failed, payment.authorized and order.paid. Use the HTTPS /payments/razorpay/webhook/ URL. Configure automatic payment capture in the provider dashboard. The system verifies amount, currency, order, payment identifier and captured status before activating access and prevents duplicate event activation.

Optional RAZORPAY_CA_BUNDLE is a path to an authorized CA bundle (or the adapter honors REQUESTS_CA_BUNDLE). TLS verification must never be disabled. See docs/razorpay.md for setup, credential checking, sandbox testing, and manual reconciliation. Do not mix production and test databases.

## Background maintenance
REDIS_URL configures the Celery broker. The scheduled task runs hourly and sends one reminder per subscription end date at 7, 3 and 1 days, plus an expiry notification. Eligibility is calculated on each access even if the worker is unavailable. For local manual runs use python manage.py maintain_medigo.

## Maps and browser
GPS and camera barcode scanning require browser permission (generally HTTPS or localhost). Manual city/PIN and barcode search work without location or camera permission. Leaflet map tiles load from OpenStreetMap only when the user chooses to open the map; tiles depend on network access and external service policy. Pharmacy location pins are based only on real supplied coordinates. Directions use an external Google Maps link. Use an approved tile provider before production at scale.

## Enterprise API
The Enterprise owner can generate and revoke hashed read-only inventory credentials under Subscription Center → Enterprise integration settings. Credential generation displays the key once. The configured integration service authorizes the account's active shop and checks entitlement on every request. The read-only inventory URL is /integration/inventory/ and accepts the Bearer credential. Use HTTPS. No ordinary web workflow depends on this interface.

## Third-party libraries
Bootstrap, Chart.js and Leaflet static distribution files include their licenses in static/vendor/. The app uses the browser's BarcodeDetector when present, not a guaranteed universal scanner. No Firebase, S3 or Cloudinary adapter is included; private/local storage is configured. Add these only after choosing providers and establishing security requirements.

## Before launch
Obtain professional review of privacy policy, regulatory/licensing and support procedures; the seeded copy is an editable draft. Configure production-grade anti-abuse controls, monitoring, CSRF and HTTPS validation, backups, file scanning, retention policies, provider sandbox tests and load/concurrency tests against PostgreSQL. Never use fictional demo data in production.
