# Checkout and order command center · 05.04–05.06

[Checklist](backend-checklist.md) · [API 0.23.0](openapi.json) · [Migration 0026](../migrations/versions/0026_checkout_options_and_reviews.py) · [Owner decisions](decisions.md)

[Frontend 4272511](https://github.com/Hasitha3513/bimketha-frontend/tree/4272511d9c723ec355831ec5551ff2989640d83e)

පියවර 3/3 සහ Checkout කොටස 6/6 තහවුරු විය. Checklist 41/77 (53.25%) සිට 44/77 (57.14%) දක්වා වැඩි විය. ඉතිරි 33යි. එක් පියවරකට සමාන බරක් දී ඇත. මේ අගය production readiness මැනීමට භාවිත නොකරන්න.

## 05.04 · Review the bag

Use the paired API build with the disposable HTTPS storefront. Open a product, add packs and sign in. The existing guest merge uses an idempotency key. Bag edits use the server version. Review order sends the version and selections to POST /api/v1/quotes. The result displays stock by line, expiry, quoted prices and total. The server checks the cart, offer boundaries, address, publication, coupon and stock again when placing the order. A change in available stock is acceptable only while the requested units remain available. Changing gift choices, destination, code or quantities invalidates the review. The client checks quote expiry again on resume and submit. The server clock is authoritative.

POST /api/v1/orders uses a stable key and quote ID. A lost response retries once with identical bytes. A conflict requires another review. Payment remains a separate action. [Order tests](../tests/test_orders.py) cover guest merges, stale quotes, last pack races, cancellation and concurrent submissions. [Browser checkout](../tests/browser_checkout.mjs) drops a successful response and verifies the single order, stock release and history after reload.

## 05.05 · One snapshot

RequestQuote.selected and QuoteView.options are optional additions. Legacy clients may continue to send collection and partner fields with an unbound order. New clients bind them at quote creation. The checkout rejects conflicting overrides. Older quotes keep null options. The staff view omits personal gift messages, addresses and internal payment details. The buyer receives the immutable quote at confirmation, in history and on the sandbox invoice.

The gift uses the original design palette, one recipient and message, optional hidden sender and a package count bounded by total bag units. Each pack or hamper costs LKR 350 or 750 respectively, following frontend sample settings. Packaging is added after merchandise discounts. Existing line quantities determine stock. No delivery fee, tax or external charge is introduced. Delivery address and alternate collection site are mutually exclusive. A changed site version or partner agreement requires a new quote. A collected engagement gift can prefill the recipient and message at the matching cart version. A customer can edit those fields before submitting.

## 05.06 · Order command center

Select Order timeline on a customer order to GET /api/v1/orders/{id}/activity. The staff route is `/operations.html?orders&outlet=hq`. GET /api/v1/outlets/{outlet}/order-center requires an active manager or reviewer. Query by order_id and kind (all, pending, paid, closed, exceptions), 25 rows per page. The activity projection combines order events, payment activity and delivery steps. Staff notes are only in the staff projection.

Failed or late payments, rejected payments, refund review, expiry and delivery or return exceptions are surfaced automatically. POST to the same route with /{id} appended to flag a case, acknowledge it and resolve the review. Staff cannot review their own purchases. Commands require the current context, note count, a reason and a unique key. Resolution applies to that context alone. Actual refunds, fulfillment and other actions retain their existing permissions. [Section tests](../tests/test_checkout_center.py) verify isolation, stale versions, immutable notes, automatic exceptions and matching states.

## Verification and recovery

Covers API-build paths for UX-01-009, UX-04-001–004, UX-04-009 and UX-12-010, including INT-09, INT-10, INT-13, INT-41, INT-47, INT-48 and INT-51. The legacy demo audit stays separate. D03, D06, D09, D10, D12 and D13 remain open. Only sandbox defaults and synthetic data were exercised.

Follow the [disposable PostgreSQL instructions](foundation.md#verification), run `uv run --locked bash scripts/check.sh`, build the paired frontend using `npm run build:api`, then run `BIMKETHA_API_BUILD=1 uv run --locked pytest -q tests/browser_catalog.py`. Preserve 0026 for shared data. Revert the client first. Downgrade drops quote options and order review records and is only tested on a disposable database. No deployment.

## Local run

Backend 189 passed. Frontend 300 passed. Chromium demo 119 passed. Paired Chromium, Firefox and WebKit suite 5 passed including both sample products. The browser dropped a successful checkout response, replayed the same command, observed one order and verified stock after cancellation. The combined coupon, gift and referral test matched LKR 3,700.00 on the quote, history and invoice. Ruff, mypy, compatibility, migration round trip and drift checks passed. The checklist records browser success for 116 of 140 application operations.
