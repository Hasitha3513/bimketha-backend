# Phase 19 catalog CSV import

This optional extension supports UX-12-007 and the INT-01 publication boundary. D10 production authorization remains open. No existing catalog data is replaced, deleted or automatically published. Use only synthetic catalog data in the sandbox.

## Operator workflow

1. Open Staff controls and select Catalog imports. Sign in with a manager grant for the chosen outlet. Create the needed categories separately.
2. Download the header. Supply UTF-8 CSV with one new product and one pack per row. Use at most 100 records and 100,000 characters. Use an existing category slug, an unused product slug and SKU, a whole LKR price and a local /media/ path. Provide all three languages. Quote fields containing commas or line breaks.
3. Run the dry check. Fix header, field, category and duplicate errors. No catalog or review rows are created by preview.
4. Submit with a reason. A different reviewer or manager checks the saved rows and approves or rejects the batch. A manager can withdraw a pending or approved submission.
5. A manager other than the approver chooses Create drafts. Compare the returned slug and draft IDs to the CSV. Normal catalog publication remains a separate operation. No stock, sales or financial records are imported.

```csv
slug,category,sku,size,unit,price,media,name_en,name_si,name_ta,description_en,description_si,description_ta
ceylon-black,tea,TEA100,100,g,1250,/media/2.jpeg,Ceylon Black Tea,ලංකා කළු තේ,இலங்கைக் கறுப்புத் தேயிலை,Black tea,කළු තේ,கறுப்புத் தேயிலை
```

## API and recovery

The [OpenAPI contract](openapi.json) uses the base path `/api/v1/outlets/{outlet}/catalog/imports`. Authenticate with a browser session and supply CSRF headers on writes.

| Request | Result |
|---|---|
| GET | CSV columns, staff role and latest step per batch. Zero-based pages of 20. |
| POST /preview | Send csv_text for row-level validation. |
| POST | Submit source.csv_text with version zero, action, reason and UUID key. Further actions identify the batch and latest version. |
| GET /{batch} | Review normalized rows, actor history and any created draft IDs. |

Submission validates the file again and persists the original CSV and normalized rows. Do not include private customer information. Identical command retries replay the original result. Changed key reuse or stale versions conflict. Application rechecks the original grants, category versions and outlet conflicts, including SKUs from old product revisions. Correct stale files in a new submission. All drafts, pack checks and audit events commit together. A failed reconciliation rolls back the whole batch.

Alembic 0022 adds an immutable catalog_import_events table. Back up before migrating. Prefer forward repair. A downgrade drops review evidence and leaves catalog drafts intact. Only rehearse it on disposable copies. Inspect the batch and linked draft IDs before any correction. Do not delete products to reverse a batch.

## Evidence

Run `bash scripts/check.sh` against disposable PostgreSQL. tests/test_catalog_imports.py checks validation, revoked access, self-review denial, concurrent replay, stale sources, unpublished drafts and rollback. The Chromium project cases in tests/browser_catalog.py import the paired frontend's demo Ceylon Black Tea and Whole Black Pepper in separate test outlets. They confirm public reads fail before an explicit test publication, then exercise checkout, simulated payment, stock and sandbox email records.

CI pairs the API with [frontend 52ae667](https://github.com/Hasitha3513/bimketha-frontend/commit/52ae667974183f08af261e7cde9c9d7fc66dc9e4).

## Stage H • File preparation

[Download the empty template](catalog-template.csv) or examine the [synthetic two-row sample](catalog-synthetic.csv). The sample assumes the tea and pepper categories and the packaged demo images. Keep the sample out of any real catalog. No product file or identity data needs to be committed.

Prepare one outlet per batch. Obtain a signed SKU list, localized copy, pack units, whole LKR prices, media rights and an independent expected count of products and categories. Compare those counts with the preview. The browser checks each distinct image for decoding errors. A missing image blocks Submit import on this screen. Direct API callers still need to verify the media package separately. Correcting the CSV invalidates the previous preview. Verify the approved batch, draft mapping, pack prices and publication separately. Never use this file for opening stock or balances.

See the [cleanup sequence](stage-h-cleanup.md) for terminal queues and the [Stage H checklist](stage-h.md) for production limits.
