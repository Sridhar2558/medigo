# Validation and known limitations

## Verification performed
- Dependencies installed under Python 3.12 and Django 5.2. All included migrations were generated and applied on a fresh SQLite database.
- Django system check passed; migration drift check passed.
- 52 Django automated workflow tests passed (34 existing and 18 new Razorpay integration tests). These cover all role navigation screens, role and record ownership, searches, expiry/visibility, stock/price validation, cap/downgrade, trial approval, favorites, reviews and reports, import preview/confirmation, staff restrictions, OTP expiry and verification, support/notifications, signed payment webhook checks including duplicate handling, PDF/CSV/XLSX output, demand counts and integration credential authorization.
- Development server responded and a Chromium/Playwright smoke test traversed the role navigation through 141 role-navigation checks at 1440, 768 and 390 pixel widths without runtime/page errors or document overflow on the tested screens. The browser test uses seeded fictional accounts in a development database.
- The homepage, desktop admin dashboard and mobile customer dashboard screenshots were manually inspected.

## Explicit limitations / decisions
This is a working development application covering the main workflows, not a fully production-certified or exhaustive implementation of every item from the long source prompt:

- Live SMS/email deliveries, a real Razorpay Checkout payment/webhook end-to-end, external map tiles/camera, PostgreSQL concurrent cap enforcement, Redis/Celery deployment, cloud storage, and Docker/Nginx/TLS deployment were not verified with real infrastructure. The payment tests use test-only signing secrets and mocked provider responses. The supplied Razorpay test API credentials also passed a read-only authenticated SDK request on 31 December 2026; no order or charge was created. The browser navigation figures refer to the original project validation, not the newly updated Razorpay Checkout.
- The UI uses shared reusable table/form/confirmation templates for many screens instead of a separate named template for every page listed in the original specification.
- Approval and pharmacy registration are functional profile/document/submission screens, rather than a multi-step wizard with every requested timeline or document-replacement screen. License documents can be appended; a separate replacement workflow is not implemented.
- Catalog master records and search are exact-identity based; bulk shop import references approved catalog IDs. Advanced full-text/PostGIS search, location lookup by address, sponsored/priority ranking and premium homepage placements are not implemented.
- The admin and partner dashboards display database-backed metrics/charts; advanced time-series/date-filtered admin reports, all possible individual analytics/export categories, full SLA monitoring, and advanced demand forecasting are not included.
- There is no external chat system, staff email invitation token workflow, manager SLA automation, or cross-branch consolidated analytics. Staff accounts use an owner-created credential and restricted shop assignment. Support tickets and manager assignments are functional.
- Public content and banner editing works; a separate CMS version history, full preview/publish workflow with broadcast preview, and content scheduling beyond banner date validity are not implemented.
- Customer DOB/blood group were omitted because the current specification makes sensitive attributes optional. Phone-based authentication is verified via OTP; changing the verified phone number requires a future dedicated verified-contact change flow. Email is not marked as verified.
- Custom error page handling covers 400/403/404/500. OTP attempts use expiry and throttling, but site-wide 429/rate limiting, production malware scanning and complete before/after audit diffs for every field are future hardening.
- Plan data is seeded with configurable defaults: Standard allows five offers, Premium twenty; trial is the latest brief's 14-day trial starting at approval. Paid plans have three-day grace. Renewal is manual only. A paid change starts new plan entitlements immediately and adds remaining duration.
- Advanced Stripe, Firebase, S3/Cloudinary, PostGIS, DRF/JWT and deployment integration are not included; the Django session application, Razorpay adapter, local media/private file storage, Redis/Celery settings and enterprise read-only integration token are implemented.
- No real personal information, real pharmacy listings, secrets, environment files, runtime DB or virtual environment are packaged.

## Repeat the checks
Run python manage.py test tests in a clean environment. For browser smoke checks, use a disposable DEBUG=1 DB, run python manage.py seed_medigo --demo, install requirements-dev.txt and run python -m playwright install chromium. Start the local server and run python tests/browser/smoke.py from the project root. CHROMIUM_PATH can point to a compatible local executable. The script writes screenshots to the project working directory; do not commit them. It creates a test-only admin with no known password and uses temporary authenticated test sessions. Never run it against production.

Review actual legal, security, privacy and payment requirements before deploying publicly.
