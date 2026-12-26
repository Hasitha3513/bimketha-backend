# P07 order fulfillment

API 0.7.0 adds a delivery record for every [order](orders.md). The [sandbox payment](payments.md) state remains separate from the physical stage. Keep test data fictional. Decisions D06, D08 and D12 in the [decision register](decisions.md) remain open. This release implements full-order handovers and full refunds. It does not set commercial delivery zones, charges, deadlines, return eligibility, partial allocations or liability for uncollected goods.

## Customer journey

Use the [API storefront](https://github.com/Hasitha3513/bimketha-frontend/commit/9d81b6e4e0418f91abc89b9e38fb13906ded3c85) at /catalog.html?outlet=hq. Sign in, select an address, the source outlet or a listed collection site and place a test order. Simulate payment, refresh status and expand the timeline. A delivered order offers a return request. Staff actions use the API. The separate demo homepage keeps its own state.

Use the [session and CSRF rules](identity.md) and [OpenAPI schemas](openapi.json). Paths below are relative to /api/v1.

- GET /collection-sites?outlet=hq lists enabled two-way agreements. POST /orders adds the optional collection_site outlet key to the existing checkout body. A quote with an address routes to home delivery. Without an address or alternate site, the source outlet handles collection. Incompatible choices roll back checkout. Changing the site under the same checkout key conflicts.
- GET /deliveries returns the owner's tracking milestones and tracking reference. It includes alternate desk choices before payment. Follow the order's payment state to determine whether fulfillment can start. Staff notes, proof references and courier rates stay private.
- POST /orders/{id}/returns accepts a UUID key, current delivery version and reason after handover. A rejected request leaves the order delivered.

## Staff workflow

Use /outlets/{outlet}/delivery as the base. GET the queue for IDs, current versions, lot codes, quantities and evidence. A desk outside the source sees its assigned collections and local evidence. Cashiers see collections at their desk. Managers and warehouse users can read /options. Managers POST /options with key, kind, code, name, enabled, reason, version and optional courier rate in LKR. Use version zero for creation. Revised settings keep the previous snapshot.

1. For a branch desk, its manager enables a site with the source as code. The source manager enables a link with the desk as code. Both records must be enabled at checkout. Existing site snapshots survive later changes. For home delivery the source manager enables a courier with its own code. The rate is reference data only.
2. POST /{order_id} under the staff base with a fresh UUID key, version, action and reason for each step. Identical retries return the original stage and version. Conflicting retries and stale versions return 409. Order owners cannot execute staff actions on their own orders.
3. Source warehouse staff or managers pick and pack paid orders. An open P06 refund blocks picking. Direct refunds require the queued stage. Use unpick before issue to return a picked or packed order to the queue while preserving the reservation.
4. For home delivery, assign a courier code and tracking reference before dispatch. The assignment freezes the courier rate. Dispatch issues the original lots once. Use checkpoint with a reason for each stop. Deliver requires a proof reference. A failed dispatch can retry without a second issue or proceed to return receipt.
5. For collection, packing sets ready. Only the selected desk can collect with proof. Its manager, warehouse operator or cashier consumes the original source reservation. The desk receives no new saleable stock. Use fictional receipt references for proof. No images, signatures, GPS feed or live courier integrations are collected.
6. A source manager or reviewer can authorize or reject the customer's return. Warehouse staff or managers receive with proof after authorization or failed delivery. Received goods stay outside available stock. Inspect with an explicit restock boolean. A different manager or reviewer must approve. Reinspection clears approval.
7. A manager or reviewer explicitly posts the approved decision. This transaction records restock or discard, the full refund, linked journal reversal, order outbox and audit. Recalled, held or expired lots cannot reenter available stock. A posting failure rolls back inventory and payment changes together.

## Migration and verification

Run `uv run --locked alembic upgrade head` before serving the new API. Revision 0007 creates options, fulfillment records and steps, then backfills existing orders from quote addresses. Revision 0008 stores option revision history. The disposable 0008 → 0006 → 0008 rehearsal verified 27 synthetic order mappings. Downgrade drops delivery history and cannot reconstruct issued stock or reverse refunds. Retain a backup and use a forward repair for populated deployments.

Run `uv run --locked bash scripts/check.sh` against disposable PostgreSQL and build the sibling frontend before `uv run --locked pytest -q tests/browser_catalog.py`. See [delivery tests](../tests/test_delivery.py) and [browser journey](../tests/browser_catalog.mjs). INT-28 and INT-34 through INT-36 cover explicit restock, concurrent handover, courier snapshots and failed delivery. INT-12 and INT-15 still need reward rules. The 44 previous API paths are unchanged. Checkout adds one optional property.

The local run passed 62 PostgreSQL tests, two consecutive mobile Chromium journeys, frontend lint, build and 26 frontend tests.
