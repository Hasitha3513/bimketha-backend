# P05 customer orders

API 0.5.0 adds the customer address book, saved packs, cart, checkout quotes and unpaid orders. Follow the [foundation](foundation.md), [identity](identity.md), [catalog](catalog.md) and [inventory](inventory.md) guides first. Apply `uv run alembic upgrade head`. The API requires PostgreSQL at revision 0005.

## Scope

The [API storefront](https://github.com/Hasitha3513/bimketha-frontend/commit/de56cecfee5b14a6f2d832493bd94b2fa0f7629f) at /catalog.html?outlet=hq requires a published mass pack and released stock. The original demo homepage remains independent. Sign in with an existing verified account and use fictional details. All writes require the browser protections in P02.

P05 creates test orders only. Totals represent LKR merchandise after published pack promotions. D03 tax and D06 delivery fees, service areas and commercial cancellation terms remain unapproved. Collection means the selected outlet for this test. Selecting a saved address snapshots the recipient, phone and destination. No payment, shipment, alternate-site handover, refund, tax posting or reward is triggered.

## API workflow

All paths below are relative to /api/v1. See [OpenAPI](openapi.json) for exact schemas. Generate one UUID key for each new keyed request. Reuse it and the same body on transport retries.

| Action | API and behavior |
|---|---|
| Addresses | GET /addresses, POST /addresses with key, recipient, phone and address. PATCH /addresses/{id} with the full details and version. DELETE /addresses/{id}?version=1 archives the address. Historical quotes keep their snapshot. |
| Wishlist | GET /saved?outlet=hq and POST /saved with outlet, slug, sku and saved boolean. |
| Customer cart | GET /cart?outlet=hq, then POST /cart/line with outlet, version, slug, sku and absolute units. Zero removes a line. The initial version is zero. Refresh after a stale write. |
| Guest merge | The tab holds a guest draft per outlet in sessionStorage. On sign-in POST /cart/merge with outlet, key and items containing slug, sku and units. A successful merge adds quantities once and clears the local draft. Reusing the same key for changed content or another account conflicts. Cart limits are 50 distinct packs and 999 units per line. |
| Quote | POST /quotes with outlet, current cart version, locale, key and optional address_id. The server validates ownership and derives prices, product revisions, promotional discounts and availability. Quotes last up to ten minutes, ending earlier at promotion or publication boundaries. A quote does not hold inventory. |
| Place order | POST /orders with quote_id and key. Only one order can use a quote. Replaying the same key returns the same order identity and current state. Changed input conflicts. |
| History | GET /orders for the current account across outlets or GET /orders/{id} for a single snapshot. Other accounts receive 404. |
| Cancel | POST /orders/{id}/cancel with key and reason while pending. A matching retry returns the cancelled order. Another cancellation cannot release the stock again. |

Example after adding a pack to a new cart and receiving version 1.

```json
{"outlet":"hq","version":1,"locale":"si","key":"74abf502-7549-4958-b42c-92d1982de173"}
```

## Transactions and expiry

The account lock serializes cart mutations and retries. Checkout takes the outlet inventory lock, checks the current catalog and address against the quote, locks lots and reserves by earliest expiry. Order, allocations, cart clearing, audit and outbox are committed together. Staff reservation commands cannot directly consume order allocations.

Unpaid orders expire after 15 minutes. Availability excludes expired holds immediately and order reads show expiry even if the worker is offline. Start the expiry worker separately alongside the API to persist terminal states, movement records, audit and outbox events.

```bash
uv run --locked python -m app.features.orders.expire --watch
```

Omit --watch to drain once. The worker polls every 30 seconds when idle and skips locked orders. Previously released allocations are never credited twice. Outbox rows contain order IDs and states only. External delivery and payment processing are separate work.

## Verification and recovery

Revision 0005 adds customer_addresses, saved_packs, shopping_carts, cart_merges, checkout_quotes, customer_orders and order_outbox. The test database was downgraded to 0004 and upgraded twice. Downgrade drops the seven tables. Use a disposable database only. For shared data preserve order history and linked P04 allocations with a verified backup and reviewed forward migration.

Use the disposable checks in foundation.md and run `uv run --locked pytest -q tests/browser_catalog.py` against the built sibling frontend before tearing down the database. Local results were 48 backend tests, one Chromium journey, frontend lint, build and 26 frontend test files. The browser journey checked merge after sign-in, reload, wishlist, address create, edit and delete, retained recipient, checkout, cancellation and stock recovery. INT-09 and INT-10 are verified in [coverage](integrations.csv). See [P06](payments.md) for INT-21 and INT-51 payment coverage. UX-12-010 staff order management remains separate from customer history.
