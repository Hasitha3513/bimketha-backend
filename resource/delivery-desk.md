# Section 08 · Delivery and collection

[Checklist](backend-checklist.md) · [Frontend beae78b](https://github.com/Hasitha3513/bimketha-frontend/tree/beae78b1f0831dc1b48bcb525e042e96940b1518) · API 0.26.0 · Alembic 0029

The API desk covers UX-01-014, UX-06-027/028, UX-07-028, UX-09-013, UX-10-011, UX-11-001 through 010 and UX-12-041. Related [integration checks](integrations.csv) are INT-28 and INT-34 through INT-36. D06, D08, D10 and D12 in the [decision register](decisions.md) remain open. Use synthetic addresses, proof references, staff, couriers and cash amounts.

## 08.02 · Service area and capacity

Open Operations → Delivery desk as an outlet manager. Create a zone with a locality phrase, LKR fee and simultaneous active order limit. Set courier cost separately. Create a site at the pickup outlet with the source outlet as code, then a reciprocal link at the source. Disable either side to stop new bookings. Site capacity applies to that source and desk pair.

GET /api/v1/delivery-zones uses the authenticated customer's saved address ID and outlet. Matching uses case-insensitive whole locality phrases in address text. A configured outlet requires an enabled matching zone with remaining capacity. Before any zone is configured the legacy sandbox supports free address delivery. The quote freezes the selected code, name, revision and fee. Checkout validates the current selection again under locks. Active pending reservations, COD orders and paid jobs consume capacity until expiry, cancellation, handover or intake for inspection.

## 08.03 · Dispatch

Managers grant the driver role and assign a route with a courier and tracking ID. Warehouse operators can take unassigned routes themselves. Only the assigned actor can record checkpoints, failure and handover for the route. Drivers see only their assigned packed, dispatched or failed jobs. A manager can reassign a failed route. Retry rechecks authority and lot safety. Collection requires the correct desk. Customer tracking shows only owned milestones, with no staff notes, driver IDs or proof. Tracking is event based. No GPS or external courier service is connected.

Delivery commands require the current version, a reason and an actor-scoped replay key. Changing an accepted payload conflicts. On failure, either retry or record sealed receipt at origin. Hold goods for inspection, choose restock or discard, and require independent approval before posting.

## 08.04 · Cash and stock

POST /api/v1/payments accepts method cod for local collection or home delivery. Cross-outlet pickup requires prepayment pending custody approval. Order state cod reserves the original lots with cash outstanding. Cash requires exact payment and proof on delivery or collection. Only this step creates the invoice, capture to cod_in_transit, sales recognition and rewards. A separate cashier or manager records settle_cod with the amount and their own current open source shift. The POS expected balance and drawer history update atomically. Outstanding cash in transit blocks a period close.

For a paid COD return, settle first. Post the approved refund from a funded open source drawer. The reversal links to the original settlement. An uncollected ready order moves reserved items to inspection once. An unpaid return cancels the commitment with no invoice, drawer entry or refund. A prepaid return reverses the remaining payment. Replay cannot duplicate stock or cash.

## Verification and recovery

Run scripts/check.sh with disposable PostgreSQL. See [dispatch tests](../tests/test_delivery.py) and [delivery desk tests](../tests/test_delivery_desk.py). Build the paired frontend with npm run build:api. Run BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py. The dedicated [Chromium journey](../tests/browser_delivery.mjs) configures zones, courier, two-way site linkage, driver access and drawer through the UI. It checks failed delivery, retry, proof privacy, settlement and a refunded return. Other cases exercise the storefront in Chromium, Firefox and WebKit.

Back up before upgrading. Migration 0029 adds nullable route, capacity, driver and cash custody fields, expands the order state check and uses the latest assignment actor for prior routes. The new enum values require compatible clients. Before new workflow data exists the migration can roll back to 0028. Preserve new data by fixing forward or restoring a verified pre-upgrade backup in isolation. No external deployment is required.

See [D12 collection](d12.md) for approved pickup rules, handover, release codes and exception handling.
