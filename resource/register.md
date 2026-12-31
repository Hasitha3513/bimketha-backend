# Section 09 · Server register

[Checklist](backend-checklist.md) · [Frontend fa3589b](https://github.com/Hasitha3513/bimketha-frontend/tree/fa3589bd7a3704b1eddc1023b3fe9ab744cdd528) · [API 0.27.0](openapi.json) · Alembic 0029

The [original POS contract](pos.md) still applies except for the additions below. UX-07-001–006, 008, 010–027, 029–030 and 033 cover terminal operations. Related cases include INT-07, INT-08, INT-24, INT-37 and INT-54. [D08, D09, D10, D11 and D13](decisions.md) remain open. Use synthetic members, test card and QR amounts and fictional inventory. No live terminal, settlement or external deployment.

## 09.02 · Cashier, terminal and stock

Use the paired API build at `/admin.html?outlet=hq&device=T1#pos`, Operations → Point of sale or `/pos.html`. Choose the outlet and device. An enabled register and an open shift owned by the authenticated cashier are required to post. GET /api/v1/outlets/{outlet}/pos includes available released lots for an active shift owner. An exact SKU or unambiguous batch scan selects a published pack. Inventory still picks eligible lots by earliest expiry. Receipts retain issued batch IDs and quantities. The client sends the product revision and quoted unit price. Legacy bills without a revision retain price validation. Changed revisions, disabled policies and insufficient stock block sale.

## 09.03 · Bills, approvals and tenders

POST to the register with the existing action key and reason. Hold stores items against the shift without reserving stock. Resume checks owner, prices, revisions and stock. Discard clears an unusable hold. Holds block closure. A discount request binds the amount to priced lines and shift. A different reviewer approves or rejects it. The cashier loads the approved bill and supplies the review UUID in discount and the exact saving. Only a successful charge consumes it.

POST /api/v1/outlets/{outlet}/pos/member takes shift and exact member UUID. It returns display name and unreserved outlet points. The member requests redemption in the partner portal and an independent reviewer approves it. Enter the request UUID and reserved points before charging. Sandbox conversion uses LKR 1 per point and earns one point per whole net LKR 100. The sale checks the authorization and balance again. Full reversal compensates both ledger entries. Partial exchange remains an estimate.

The optional method identifies card or QR on electronic sales. Cash tendered minus change plus electronic must equal the positive adjusted bill. A simulated decline sends no sale. Cashiers request a reversal and another authorized reviewer approves and posts it separately.

## 09.04 · Reconnect and reconciliation

After loading online, disconnect the tab and save a cash sale. Acknowledge each saved ticket only after its receipt or review is persisted. Restore connectivity and sync. Repeated sync of the same ticket returns the existing sale. Changed replays require investigation. Stale prices or unavailable stock go to review. Inspect drawer movements and net tenders, clear outstanding holds and reviews, count the shift and close the business day. The server cannot see unsent local tickets.

## 09.05 · Device evidence and outstanding acceptance

Keyboard scanner simulation, customer display in a second tab, a 390 px mobile layout and an isolated practice payment are exercised in the [register journey](../tests/browser_register.mjs). The [storefront suite](../tests/browser_catalog.mjs) checks the print and reprint callback, selected ticket isolation and 80 mm Chromium PDF text. Browser emulation does not confirm paper output. **Physical printer acceptance remains open** at the owner's request. On a configured device, print a synthetic receipt and reprint from history. Compare the receipt ID, pack quantities, amount, change, clipping and feed. Confirm one posting. Record the printer model and result before marking 09.05.

[Current device acceptance procedure](acceptance-handover.md)

## Verification and recovery

Run scripts/check.sh against disposable PostgreSQL, including [register cases](../tests/test_register.py) and [existing POS regressions](../tests/test_pos.py). Build the sibling frontend with npm run build:api and run BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py. The extension uses existing review, receipt JSON and partner ledger storage. No schema migration is required. Before reverting clients, drain device queues and resolve holds and discounts. Keep a compatible server for stored commands, receipts and approvals. Preserve history and use forward fixes for posted transactions.

See the [physical device worksheet](device-acceptance.csv) for driver, scanner, display, POS mobile, recovery and training checks on real equipment. Keep completed copies private.
