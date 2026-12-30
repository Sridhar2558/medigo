# Web workflows and source map
All routes below are ordinary browser pages. The templates contain human-oriented labels and form actions rather than technical request documentation.

## Public and common
- / — homepage; /info/about/, /info/how-it-works/, /info/faq/, /info/contact/, /info/privacy/, /info/terms/.
- /login/customer/, /login/partner/, /login/admin/, /otp/ — separate role entry, OTP and password credentials.
- /profile/, /password/change/, /password/reset/ — personal account and notifications preference/password.
- /notifications/, /support/ — notification center and threaded support.

## Customer
- /dashboard/ — customer dashboard.
- /discover/location/ — GPS permission, city/PIN fallback and radius.
- /discover/search/ — multi-field search, barcode input, sorting and availability filters.
- /discover/medicine/<id>/ — exact identity details, price comparison, save/report.
- /discover/pharmacies/ and /discover/pharmacy/<id>/ — list/map, contact, stock, offers, weekly hours, review, favorites, directions.
- /discover/offers/, /discover/saved/pharmacies/, /discover/saved/medicines/, /discover/history/, /discover/reports/.

## Pharmacy partner
- /partner/register/, /partner/profile/, /partner/documents/, /partner/submit/ — registration, protected document upload, verification timeline and submission.
- /partner/hours/ and /partner/override/ — weekly/overnight hours and manual open/closed.
- /partner/inventory/ — add/change stock, price, deactivate, low/out-of-stock.
- /partner/catalog/ — request catalog additions.
- /partner/imports/ — sample CSV, catalog IDs, spreadsheet preview, result/error history and confirmation.
- /partner/offers/, /partner/reviews/, /partner/analytics/, /partner/demand/ — offers, replies, aggregate activity and demand.
- /partner/subscription/, /partner/payments/ — plans, payment checkout, verified status and receipts.
- /partner/staff/, /partner/branches/, /partner/integrations/ — eligible staff seats, branch switch and credential controls.
- /support/ — threaded tickets, premium/enterprise priority and assigned manager when configured.

## Platform admin
- /platform/pharmacies/ — filtering, pharmacy details and privately downloaded license, reasoned status decisions.
- /platform/customers/, /platform/partners/, /platform/staff/ — account access/profile oversight.
- /platform/records/medicines/, /platform/records/categories/, /platform/records/classes/ — global catalog only, not partner stock.
- /platform/catalog/ — catalog requests review.
- /platform/records/plans/, /platform/subscriptions/, /platform/payments/ — subscription plan/adjustments, transaction oversight.
- /platform/inventory/, /platform/offers/, /platform/reviews/, /platform/reports/ — moderation actions.
- /platform/analytics/ — aggregate chart and CSV, Excel, PDF exports.
- /platform/broadcasts/, /platform/records/content/, /platform/records/banners/ — notifications and public content.
- /platform/managers/, /support/, /platform/audit/ — manager assignments, support, audit.

## Source layout
The project uses the ten application packages specified in the latest prompt. Models, migrations and supporting code are grouped by application. The customer, partner and platform-admin pages use role-aware Django template inheritance. Shared lists, forms, confirmations, thread display, pagination, messages, status badges, cards and search components avoid duplicating HTML for every CRUD operation. Templates with custom interaction have dedicated files. All code is included.

- config/ — settings, URLs, WSGI, ASGI, Celery.
- apps/accounts — custom user, OTP, forms and session entry.
- apps/shops — pharmacies, staff, approvals, hours, license protection, partner workflows and integration credentials.
- apps/medicines — catalog, inventory, offers, search, imports.
- apps/subscriptions, payments — plans, entitlement snapshots, subscription history, signed checkout webhooks.
- apps/notifications, analytics, favorites, reviews — data models and supporting logic.
- apps/core — shared services, access checks, navigation, forms, support, admin actions and audits.
- templates/ — public, auth, role-specific, shared layouts, components and error screens.
- static/ — responsive UI stylesheet, JavaScript and licensed vendors.
- tests/ — Django tests and development browser smoke script.
