# Medigo
**Django medicine-discovery web application for India**

Medigo helps customers find nearby verified pharmacies, compare pharmacy-reported medicine availability and prices, and physically visit the shop. It does not sell, deliver, or accept payment for medicines. The only payment workflow is pharmacy subscription billing.

This source archive includes a runnable local development implementation, not a deployed or independently security-certified production service. See `docs/validation.md` for the exact checks performed and known gaps.

## Updating an existing Medigo installation — Razorpay popup hotfix
If the Razorpay bank authentication window opens blank, copy the three updated source files listed in `docs/razorpay.md` to the corresponding existing folders, restart Django, and press Ctrl+F5. Keep your existing .env and database. No migration is required for the popup fix. Follow the troubleshooting section to check the response header and capture gateway failure codes.

## Import the central medicine catalog
The supplied 253,973-row CSV is included in `data/`. After applying migrations, run
`python manage.py import_medicine_catalog` (or `import_medicines.bat` on Windows).
For upgrades, preserve your existing database and .env. See [catalog import instructions](docs/medicine_catalog.md).
The catalog does not create shop stock or verify medical claims.

## Quick start — Windows (recommended)
1. Extract the ZIP; open the **Medigo** folder.
2. Install Python 3.11 or 3.12.
3. Double-click `setup_windows.bat` (or run it from Command Prompt). The script creates a virtual environment, installs dependencies, copies the example environment settings, applies migrations, seeds initial plans/content, and asks you to create a superuser.
4. Double-click `run_windows.bat`.
5. Open **http://127.0.0.1:8000/**.

For manual setup in Command Prompt:

```bat
cd Medigo
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_medigo
python manage.py createsuperuser
python manage.py runserver
```

Do not overwrite an existing `.env` or database when upgrading. If Python 3.12 is not installed, use your Python 3.11 installation.

### Linux/macOS
```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_medigo
python manage.py createsuperuser
python manage.py runserver
```

## Sign-in pages
| Portal | Local URL | Authentication |
|---|---|---|
| Public | http://127.0.0.1:8000/ | Public |
| Super Admin | http://127.0.0.1:8000/login/admin/ | Username and password created with createsuperuser |
| Pharmacy Partner | http://127.0.0.1:8000/login/partner/ | Verified mobile OTP |
| Delegated staff | http://127.0.0.1:8000/login/partner/?staff=1 | Owner-created staff username and password |
| Customer | http://127.0.0.1:8000/login/customer/ | Verified mobile OTP |

**Local OTP testing:** When DEBUG=1 and no SMS adapter is configured, six-digit codes appear only in the runserver console. They expire in five minutes. No real SMS is sent. Never enable DEBUG in production.

## Optional fictional demo
```sh
python manage.py seed_medigo --demo
```
In development only, this creates fictional customer/mobile **9999999997** and partner/mobile **9999999998**, a fictional pharmacy in **Demo City**, and fictional medicines. Sign in via the respective mobile OTP screens using the code in the server console. The fictional partner has Premium access to exercise inventory, bulk import, analytics, and staff. For a fresh real trial workflow, use a different test mobile number and submit your own dummy license document (do not use real personal data for development).

The archive has no pre-created administrative password, secrets, runtime database, or live stock records.

## Core workflows
- **Customer:** OTP → profile → location/GPS or city/PIN → medicine search → exact product comparison → pharmacy details/directions → favorites, reviews and data reports → notifications and support.
- **Partner:** OTP → pharmacy profile → license document upload → submit for review → approval and one-time trial → stock/price listings, catalog requests, plans, offers, eligible Excel/CSV imports, staff/branches, aggregated analytics, reviews, support and payment receipts.
- **Super Admin:** custom dashboard → verify/reject/suspend/reinstate pharmacies → manage accounts and catalog/categories/classes → manage plans and subscription adjustments → payment oversight, inventory/offer moderation, reviews and reports → broadcasts, public content, announcements, support and dedicated managers → audit records and exports.

Every common list/form uses reusable responsive HTML templates, not API documentation. Bootstrap 5, Chart.js and Leaflet are bundled locally with license notices. No CDN is required for the core UI; external payment checkout and optional maps use their provider services.

## Seeded plans
| Plan | Price | Product limit | Staff | Branches | Offer limit | Duration |
|---|---:|---:|---:|---:|---:|---:|
| Free Trial | ₹0 | 50 | 0 | 1 | 0 | 14 days |
| Basic | ₹499 | 500 | 0 | 1 | 1 | 30 days |
| Standard | ₹999 | Unlimited | 2 | 1 | 5 | 30 days |
| Premium | ₹1,999 | Unlimited | 5 | 1 | 20 | 30 days |
| Enterprise | Custom | Unlimited | Unlimited | Unlimited | Unlimited | Admin-managed |

Initial trial starts when an administrator approves a new primary pharmacy. Paid plans have three-day access grace; trials have no grace. Standard and Premium offer caps are configurable defaults where the source spec did not state values. Paid plans require manual renewal. A verified paid plan change applies the new entitlement immediately and carries remaining paid access time into the new term. Plan limits/feature values are captured in the active entitlement snapshot. Admin adjustments are separate from gateway transactions. Expired, suspended, unapproved or over-cap listings are not returned as eligible discovery stock.

## Bulk import
Premium/Enterprise partners can open **Excel import → Catalog IDs**, download the sample CSV, or upload the equivalent XLSX with exactly these columns:

| medicine_id | quantity | mrp | price |
|---:|---:|---:|---:|
| Catalog ID | 20 | 100.00 | 80.00 |

Use a real ID shown in your database catalog, not the text above. A preview validates exact catalog identity, duplicate IDs, bounded integer stock, decimal price, active medicine and price rules. Confirmation is transactional. Invalid previews are not imported; error CSV is available. Maximum 5,000 rows and 2 MB upload.

## Razorpay payment setup (updated)

The updated checkout supports a real server-created Razorpay Order, Standard Checkout, signed browser confirmation, captured-payment verification through the API, signed webhooks and a manual payment-status check. Test mode works on localhost without a webhook. A successful redirect alone never activates a plan.

1. Run setup_windows.bat for a fresh installation. If upgrading, preserve your current .env and database, then run python manage.py migrate.
2. Run **configure_razorpay.bat** (or python manage.py configure_razorpay inside the virtual environment).
3. Enter your Razorpay Key ID and Key Secret; the secret entry is hidden and written only to the ignored .env. Leave webhook secret blank for local testing.
4. Optionally run python manage.py check_razorpay to check API authentication without creating an order or payment.
5. Restart run_windows.bat. Sign in as an approved Pharmacy Partner, open Subscription Center, choose a paid plan, and use Razorpay Checkout. Test Mode must be clearly shown when using test keys.
6. For uncertain or interrupted payments, open Payments & Receipts → View → Check payment status. Activate the plan only after a verified captured payment.

Use Razorpay's official test payment details. Do not enter real card details in a test transaction. Configure automatic capture in the Razorpay dashboard. Downloadable test receipts are labelled as test transactions; test receipts are excluded from the admin live-receipt metric.

See docs/razorpay.md for the complete workflow, webhook configuration, and security notes. The archive deliberately excludes secret keys and .env, including the values provided in chat. Rotate any key secret that has been shared before using production credentials.

## Configuration and deployment
Read `docs/configuration.md` before deploying. SQLite is convenient for local testing; PostgreSQL plus Redis and Celery is intended for multi-user use. Never deploy with the example secret, DEBUG enabled, development media URLs, or insecure SMS adapter. The Docker Compose setup is provided for local staging; configure TLS, backups, monitoring, legal content, and provider credentials before public use.

## Commands
```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test tests
python manage.py seed_medigo
python manage.py maintain_medigo
python manage.py configure_razorpay
python manage.py check_razorpay
celery -A config worker -l INFO
celery -A config beat -l INFO
```

See `docs/validation.md` for tests, `docs/workflows.md` for routes and `docs/configuration.md` for env/provider setup. The supplied specification is retained in `docs/requirements-original.txt`.
