# Central medicine catalog — supplied Indian medicine CSV

The original CSV is bundled unchanged at `data/updated_indian_medicine_data.csv`.
It contains 253,973 source rows with 13 fields. This is a reference dataset, not a
pharmacy inventory or independently validated medical database.

## Upgrade your current Medigo project (Windows)

1. Stop the running Django server. Back up your existing project, database and .env privately.
   Copy the updated ZIP's contents into the existing project, preserving your local .env,
   db.sqlite3 (or configured database), .venv, media and private files. The ZIP has no live database
   or credentials and includes the previously working Razorpay popup fix. Review any custom local
   changes before overwriting source files.
2. Open Command Prompt in the folder containing manage.py. Activate your existing virtual environment.
3. Run:

```cmd
python manage.py migrate
python manage.py import_medicine_catalog
python manage.py runserver
```

Or double-click import_medicines.bat after backing up the database, then run the server.
The import defaults to the included CSV. To import from an alternate location, use
`python manage.py import_medicine_catalog "C:\path\updated_indian_medicine_data.csv"`.
Use `--dry-run` to perform a transactional validation that rolls back instead of committing.
The full import can take a few minutes and requires disk space; allow at least 1 GB free.
Use the same database settings as your running app. There is no need to reset or replace db.sqlite3.

## Data mapping and safeguards

- Original source ID and all original CSV values are saved in MedicineSourceRecord (raw JSON).
- MedicineMaster keeps medicine name, manufacturer, pack size, type, full composition (salt
  composition if provided; otherwise the two supplied short compositions), explicitly stated
  strength when extractable, formulation when unambiguous, and reference dataset price.
- No barcodes, images, prescription rules, stock levels or current MRP are fabricated.
- Clinical descriptions, side effects and interactions stay in administrator-only raw source records.
  The dataset does not establish medical accuracy, currency or licensing. Independently review the
  source and its permitted usage before public/production release.
- Source prices are historical/unverified references, not actual selling prices or verified MRPs.
  Missing, zero, negative or conflicting prices are left blank. Source data remains preserved.
- Different compositions and pack sizes remain separate. Exact normalized product matches
  (name, manufacturer, pack, composition and type) share a master entry; their distinct source
  IDs are retained. Where sources conflict over discontinuation, the product remains inactive.
- Discontinued entries are excluded from active search and new listings.
- New dataset IDs are imported atomically in batches; unchanged IDs are skipped on a rerun.
  A changed previously imported ID or invalid CSV aborts the entire import for review.
  Existing manual catalog records and shop inventory stay untouched; imported source records
  are not automatically merged with preexisting manual records.
- Import records a system audit entry.

## Application pages

- Super Admin > Medicines: searchable, paginated master catalog, active/discontinued filters,
  reference prices, edit and raw source detail.
- Pharmacy Partner > Inventory > Add medicine: search or page through active central medicines,
  select an exact pack, then enter actual stock, MRP and selling price. The central catalog import
  does not create any pharmacy listing. Subscription and authorization checks still apply.
- Pharmacy Partner > Excel import > Catalog IDs: search the master catalog and use **Medigo ID**
  in the shop's inventory spreadsheet, not the original CSV ID.
- Customer > Medicine catalog: browse active medicines and find pharmacy listings. An imported
  medicine without a participating pharmacy listing has no confirmed stock or shop price.

## Verified isolated import

253,973 source rows, 253,944 unique master products, 29 duplicate normalized product rows,
246,039 active products and 7,905 inactive/discontinued products. Four source rows have no
positive price. Zero pharmacy inventory records were created. The validation database is not
included, so existing user accounts, subscriptions and payment records are not overwritten.
