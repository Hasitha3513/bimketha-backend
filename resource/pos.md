# P08 point of sale

API 0.8.0 and the [sandbox register](https://github.com/Hasitha3513/bimketha-frontend/commit/3a6814717c8c58778bdbf591461706bf56c03135) use [identity](identity.md), published [catalog](catalog.md) prices, [inventory](inventory.md) lots and a separate POS drawer journal. Use fictional data. D08, D11 and D13 in the [decision register](decisions.md) are open. No live card processing, tax invoice, agent attribution, discounts entered by cashiers, points or commissions are enabled.

## Getting started

1. Run `uv run --locked alembic upgrade head` on development PostgreSQL. Serve the built sibling frontend over HTTPS with the existing API origin and CSRF configuration. Use an outlet with a published pack and released stock.
2. Sign in through /catalog.html with an active manager grant. Open /pos.html?outlet=hq&device=T1 using the actual outlet and terminal codes. This English sandbox entry point is separate from the local demo. Enable the outlet and terminal, then open a shift with counted opening cash. Cashiers can use enabled terminals. A manager can suspend sales on an open terminal.
3. Find a product by name or SKU. Select quantities and enter cash tendered and simulated electronic amounts. Inspect the receipt and change. Cash movements require a reason. Clear saved tickets before counting the drawer and closing the shift.
4. A different manager or reviewer inspects requests, approves or rejects them and executes approved postings separately. A manager can close the outlet day after all its shifts are closed and posting conflicts are settled. A discrepancy goes to the [finance queue](payments.md).

## API rules

See the [OpenAPI contract](openapi.json). Browser writes require an authenticated session, allowed Origin and X-Bimketha-CSRF. Paths below are relative to /api/v1.

- GET /outlets/{outlet}/pos returns scoped settings, shifts, movements, receipts, reviews, tender postings and manager or reviewer daily reports. Cashiers see their own shift activity. Business dates use Asia/Colombo and shifts belong to their opening day.
- POST /outlets/{outlet}/pos accepts an action, UUID key and reason. Configure uses version zero for creation and the current version for changes. Omit device for the outlet. Open takes device and opening. `cash_in`, `cash_out` and `close` take shift, its current version and amount. Use `close_day` with a business date in `day`. Reuse the original key and body to recover a result after a lost response.
- POST /outlets/{outlet}/pos/receipts accepts client_id, shift, device, outlet_version, device_version, cash, electronic and items with slug, sku, units and quoted unit price. The server checks the active cashier, open shift, enabled policy revisions, published prices and unreserved usable lots. It issues by earliest expiry. Electronic tender cannot exceed the total. The cash posting equals total less electronic. Change stays outside revenue.
- POST /pos/receipts/sync accepts outlet and up to ten receipts. Each result identifies the client receipt and reports accepted, already_processed, review_required or rejected. A receipt UUID is unique within outlet and device. Identical replays do not move stock or cash. Changed offline replays are preserved for investigation and cannot be approved. Unauthorized shifts return a rejection without exposing another cashier's data.
- Load the register online before disconnecting. See [D11 offline controls](d11.md) for encrypted tickets, owner limits, automatic sync, manual recovery and independent review.
- A stale price, changed policy, insufficient stock, invalid offline tender or closed shift creates a review. Approving a recoverable conflict only records the decision. Post validates current eligibility again. Reject unrecoverable conflicts and investigate the cash separately. Late tickets cannot rewrite closed shifts or day totals.
- Reverse requests identify a receipt, an active refund shift and an explicit restock decision. Approval and post are separate requests referencing the review ID. Posting checks drawer funds and original lots, reverses each tender once and restores only inspected eligible units when selected. A manager can request a partial exchange estimate with returns and replacements. Acceptance rechecks the estimate and has no posting, stock or cash effect.
- Drawer journals debit drawer or sandbox clearing and credit POS sales. Refunds link and reverse these entries. The order payment cash balance remains separate. Day reports retain gross sales, refunds, net cash sales, net electronic, expected cash, count and variance. Opening cash and cash movements affect expected cash only.

## Verification and recovery

Revision 0009 adds seven tables and protects receipts, journals, command results and daily closes against edits and deletion. A disposable 0008 → 0009 → 0008 → 0009 rehearsal passed. Downgrade loses POS history and cannot reverse stock movements. For a populated system stop writes, retain backups and prefer a forward repair.

Run `uv run --locked bash scripts/check.sh` on disposable PostgreSQL. Build the sibling frontend and run `uv run --locked pytest -q tests/browser_catalog.py`. Local results were 73 backend tests including 11 [POS tests](../tests/test_pos.py), frontend lint, build and 26 frontend tests. The [Chromium journey](../tests/browser_catalog.mjs) disconnects the browser, saves a cash ticket, reconnects, reloads and syncs, checks stock, then exercises split tender and zero-variance closure. All 50 existing OpenAPI paths and 94 existing schemas were unchanged. INT-07, INT-08, INT-24 and INT-54 have sandbox evidence. INT-37 still requires partner eligibility rules.
