# P06 sandbox payments and accounting

API 0.6.0 extends [P05 orders](orders.md). Apply `uv run --locked alembic upgrade head` to the development database before serving the [storefront](https://github.com/Hasitha3513/bimketha-frontend/commit/6c63c10687f764d26fe76e496e67212d66b9a077). Use fictional data. All tenders are simulated. The API does not contact a bank, collect card data, send refunds externally or issue statutory invoices. D03 and D08 in the [decision register](decisions.md) remain open. Restrict this build to isolated test environments.

## Customer journey

Sign in at `/catalog.html?outlet=hq`, place a test order, simulate payment, view the invoice and request a full refund. Staff workflows and manual tenders are available through the API. Use [session and CSRF protection](identity.md) on browser writes. Paths below are relative to `/api/v1`. See the [OpenAPI contract](openapi.json) for bodies.

- POST /payments takes a UUID key, order_id and method. Only transfer requires a reference of 4–64 uppercase letters, digits or hyphens starting with a letter or digit. Cash and sandbox omit it. Amount and outlet come from the locked order. An identical retry returns the same intent. Reused keys with changed data and competing active intents conflict.
- GET /payments returns the owner's attempts and latest refund per attempt. POST /payments/{id}/simulate creates a deterministic local success event for a sandbox payment. The customer cannot provide an amount. A failed attempt permits a new intent.
- GET /payments/{id}/invoice returns the original quote snapshot and issue identifiers. POST /payments/{id}/refunds takes a fresh UUID key and reason. A rejected request permits a new request. Only full refunds before fulfillment are supported. No physical returns or restock decisions are recorded.
- The existing order response adds paid and refunded states. Upgrade clients that use exhaustive state switches. Paid holds retain their original batches without time expiry until refund or [P07 dispatch or collection](fulfillment.md). After issue use the P07 return flow.

## Signed callback

POST /payments/callback is the only payment write without browser CSRF. Set SANDBOX_CALLBACK_SECRET to an independent random secret of at least 32 characters in the test environment. An unset secret disables signed callbacks. Supply X-Timestamp in Unix seconds within five minutes and X-Signature as the lowercase hex HMAC-SHA256 of timestamp bytes, a period and the exact JSON request bytes. Send id, payment_id, order_id, amount, currency and outcome (success or failed). Use a UUID for each event and decimal strings for amounts.

Matching replays return the recorded result. Changed content for a recorded ID conflicts. Wrong order, amount or currency opens a case. A late success after failure, elapsed reservation, cancellation or recall cannot reopen an order. Staff can match the case reference to the callback ID at GET /outlets/{outlet}/payments/events. Manual late cases reference the payment and cash cases reference the count. Sandbox callback audits use the customer as subject and record the event ID. The local adapter performs no network I/O.

## Outlet operations

Managers and reviewers can read /outlets/{outlet}/payments and /outlets/{outlet}/finance. POST /outlets/{outlet}/payments/{id}/review takes an action and reason. The order owner is excluded. For cash or transfer, approve or reject first. Use post separately after approval. For refunds include refund_id and use approve_refund or reject_refund, then post_refund after approval. The independent reviewer may also execute the separate posting step.

Each capture debits cash, bank or sandbox_clearing and credits customer_deposits for one positive LKR amount. Refund posting swaps the accounts and links the original entry. The order, stock, outbox, audit and journal commit together. PostgreSQL prevents edits and deletes of posted journals, invoices and callback evidence.

Managers and cashiers POST key and counted to /outlets/{outlet}/finance/cash. Expected cash is cumulative outlet cash debits less credits from a zero opening balance. Shift closing belongs to P08. Differences enter the finance queue. An independent manager or reviewer can POST a reason to /outlets/{outlet}/finance/cases/{id}/resolve. Resolution records the investigation without adjusting balances.

## Verification and recovery

Revision 0006 extends the order check and adds seven tables. A disposable 0005 → 0006 → 0005 → 0006 rehearsal passed before posting data. Downgrade drops finance history and the old state constraint excludes paid and refunded rows. For populated environments retain records, stop writes and use a forward repair or an authorized backup restore.

Run `uv run --locked bash scripts/check.sh` against disposable PostgreSQL, then `uv run --locked pytest -q tests/browser_catalog.py` after building the sibling frontend. Local checks passed twice for 54 backend tests. The mobile Chromium journey and frontend lint, build and 26 tests passed. [Payment tests](../tests/test_payments.py) cover races, rollback, scoped review, expiry, invalid signatures, reversal, cash count and immutable evidence. INT-11, INT-21 and INT-51 have API evidence. UX-12-011 and UX-12-012 have sandbox API support. Full return management (UX-12-013) and general manual journals (UX-13-004, INT-30) remain outside this order payment flow.
