# Stage B · Live admin reviews

**19/19 verified (100%)** · [Paired frontend 2ab3f75](https://github.com/Hasitha3513/bimketha-frontend/tree/2ab3f75a1399728673c314770f1d1120927108cc) · FastAPI 0.31.0 · PostgreSQL 0031

These checks cover the 19 source-only rows in the [admin register](backend-business.csv), numbered here in register order. The verified result is an independently reviewed calculation or evidence check saved with its original outlet, source, revision and reviewer. Approval here has no financial, stock, catalogue or delivery posting authority. Execution stays in the owning desk. This raises verified admin outcomes to 47/310 (15.16%). The remaining 263 comprise 101 linked references and 162 review-only decisions.

| Done | Step | Workspace | Result from synthetic data |
| --- | --- | --- | --- |
| ✓ | B.01 | UX-05-001 · Agent overview | Attributed sales LKR 1,600. Cleared commission 80 and pending 0 reconciled to exposure 80. |
| ✓ | B.02 | UX-05-007 · Product catalog | Selected TEA1 at LKR 1,600. Sample allocation 1 left 2 saleable units. |
| ✓ | B.03 | UX-05-019 · Withdrawal request | Withdrawal of 10 against 80 available left 70. |
| ✓ | B.04 | UX-06-011 · Product catalog | Selected TEA1 with an order of 1 against free stock 3. Remaining stock 2. |
| ✓ | B.05 | UX-06-025 · Daily closing | Matched expected cash 10 to actual 10. A short count blocked submission. |
| ✓ | B.06 | UX-07-008 · Loyalty redemption | Verified 48 points available. A proposed redemption of 10 left 38. |
| ✓ | B.07 | UX-08-010 · Packaging order creation | Planned one published 100 g pack against a remaining 170 g lot and two pouches. Over-capacity and stale plans failed. |
| ✓ | B.08 | UX-08-030 · Capacity calculator | Calculated one theoretical 100 g pack from 170 g remaining. |
| ✓ | B.09 | UX-09-011 · Stock reservation | Checked 1 requested against 3 unreserved units. Free balance 2. |
| ✓ | B.10 | UX-09-012 · Stock transfer | Verified a sent transfer of one unit with source, destination, SKU, batch and matching transfer ID. Receipt invalidated a pending review. |
| ✓ | B.11 | UX-09-014 · Cycle count | Physical balance 5 included reserved units. A count of 3 gave an adjustment of −2. |
| ✓ | B.12 | UX-09-020 · Reorder suggestions | Calculated a reorder of 4 using demand 2 per day, lead 3 days, safety 2, free 3 and inbound 1. |
| ✓ | B.13 | UX-11-007 · Proof of delivery | Verified the delivered order and recipient check against the handover event ID. Dispatch alone was excluded. |
| ✓ | B.14 | UX-12-008 · Pricing & price lists | Independently reviewed a 10% proposal on LKR 1,600. The effective price was 1,440. |
| ✓ | B.15 | UX-12-011 · Manual payment review | Matched the pending bank transfer receipt to 1,600 due. Cash was excluded. |
| ✓ | B.16 | UX-12-013 · Returns & refund approvals | Reviewed a proposed 100 against 1,600 captured. A separate partial refund reduced eligibility and invalidated the old snapshot. |
| ✓ | B.17 | UX-12-026 · Withdrawals & payouts | Verified a proposed payout of 10 against 80 cleared. Remaining 70. |
| ✓ | B.18 | UX-12-037 · POS cash variance | Reconciled expected and counted float of 10. A mismatch of 1 required recount. |
| ✓ | B.19 | UX-12-039 · Inventory control | Validated 1 requested against 3 free units. Inventory headroom 2. |

## Operator workflow

Select the outlet and module in Admin. Choose a live source and check the locked values, enter the remaining inputs and evidence, then save and submit. Manual entry is available for drafts. A different authorized reviewer compares the source, calculated result and evidence, then approves or rejects. Refresh to compare the saved snapshot with current data. When the source changes, withdraw or reject a submitted review and edit it against the new source before resubmitting. Previously approved snapshots remain historical.

The transfer lookup uses the sending outlet, a dispatched allocation and the free balance immediately before reservation. Proof of delivery uses an actual delivery event. Both evidence IDs are filled automatically. No OTP or photo is copied. Manual payment review checks a pending bank transfer with recorded evidence and receipt amount. Eligible direct refunds use the queued shipment and deduct prior partial credits. Dispatched orders follow the separate returns process. Pack planning checks published mass, batch grams and pouches. The capacity worksheet reports theoretical mass yield only. Count comparisons include reserved stock in usable batches. Stock availability for new commitments excludes reservations.

## Controls and recovery

GET /api/v1/outlets/{outlet}/workspaces/{code}/sources provides the picker data. The existing records endpoints recheck the source on save, submission and approval. Source IDs and versions are opaque. Clients should reload the picker after an update. Old in-flight records may require a refreshed draft. Existing JSON snapshots hold source, assessment and evidence. No schema change or migration is needed. Revert the paired builds together if necessary and preserve approved revisions. Review pending records with fresh data.

Related [integration scenarios](integrations.csv) include INT-06, INT-09, INT-11, INT-15, INT-25, INT-35 and INT-45. [Owner decisions](production-decisions.csv) including D04, D08, D09 and D10 remain open. Local sandbox only.

## Verification

Run the paired frontend API build, lint and unit suite. Run the backend checks on disposable PostgreSQL with `bash scripts/check.sh`. The [Stage B tests](../tests/test_stage_b.py) cover all 19 source snapshots, stale version rejection, independent review, SQL persistence, reload and blocked Apply. Dedicated negative cases cover changed packaging inputs, partial credits, a completed transfer and till differences.

Run `BIMKETHA_API_BUILD=1 pytest -q 'tests/browser_catalog.py::test_storefront[stage-b]'`. The [fixture](../tests/browser_catalog.py) creates and submits records through the API. [Chromium](../tests/browser_stage_b.mjs) approves all 19 as the reviewer, reloads under the manager account, checks the result and proof, and selects the live source in each form. A fresh SQL session checks the approved revisions. The [original screen register](backend-by-screen.csv) remains separate.

Local results included 252 passing backend tests, 30 frontend tests and the separate Chromium review run. Frontend lint, typecheck, API build, Ruff, formatting, mypy, Alembic head and drift and the OpenAPI snapshot passed. All four offline checklist tabs matched their CSV sources.
