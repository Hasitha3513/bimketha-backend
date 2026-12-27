# Stage D · Separate business actions

**24/24 verified in the sandbox (100%).** [Frontend 6596dda](https://github.com/Hasitha3513/bimketha-frontend/tree/6596dda371488666a0f32cadbf21194cecfaca91) · API 0.33.0 · Alembic 0031

The [business register](backend-business.csv) counts these 24 once within 162 reviews and 310 admin workflows. Select **Stage D execution** and **Complete** in the [interactive checklist](backend-checklist.html). The original Apply column remains at 20. The overall [development checklist](backend-checklist.md) stays at 74/77 (96.10%). No deployment or production approval took place.

## Operator flow

1. Select the worksheet and read the execution guidance. Enter the target IDs, versions and details before submission. The owning desk supplies the identifiers. For 22 workflows, leaving all extra inputs blank creates a review without execution authority. Partial details block submission. Sales visits and clearances use their worksheet fields directly.
2. Another authorized reviewer checks the evidence, calculation and action details. Approval produces no domain change.
3. The original manager opens the approved revision, enters a reason and selects **execute**. The API rechecks the approval snapshot, version, grants, due date and relevant source. The resulting record ID and outcome appear in the receipt and history.
4. Retry a lost response with the original key and payload. A changed version or obsolete source requires a fresh proposal. Archive retains the result. For an executed transaction use the owning service’s correction process. Never replay a payment with a fresh reference to repair a failure.

## Verified effects

| Done | ID | Task | Extra inputs | Observed result |
| --- | --- | --- | --- | --- |
| ✓ | UX-05-015 | Schedule a sales visit | Worksheet fields | Sales calendar booked for the owner. A second overlapping visit was blocked. |
| ✓ | UX-05-026 | Approve campaign materials | Worksheet fields | Campaign clearance issued with an expiry date and usage rights. |
| ✓ | UX-05-028 | Prepare a branded poster | Clearance ID | A branded SVG poster was generated from the matching clearance. |
| ✓ | UX-05-036 | Resolve an agent inquiry | Ticket ID, Ticket version, Reply | Agent reply delivered to the ticket inbox and ticket resolved. |
| ✓ | UX-06-012 | Apply trade terms | Agreement ID, Agreement version | A sandbox price sheet used the active agreement version, product, SKU and LKR 400 agreed price. Live prices stayed unchanged. |
| ✓ | UX-06-015 | Request replenishment | Supplier ID, Pack SKU | Supply created an order for ten 100 g packs, 1,000 g total at LKR 7,500. |
| ✓ | UX-06-034 | Allocate a payment | Invoice ID, Invoice version, Payment reference | LKR 750 was allocated against a posted LKR 1,250 invoice. LKR 500 remained. Duplicate payment blocked. |
| ✓ | UX-06-038 | Select approved artwork | Poster ID | The matching poster was released and downloaded in Chromium. |
| ✓ | UX-06-040 | Resolve inspection findings | Remediation, Verification evidence | Inspection closed with remediation and verification evidence after checking outlet and score. |
| ✓ | UX-06-043 | Resolve a franchise request | Ticket ID, Ticket version, Reply | Franchise reply delivered to the ticket inbox and ticket resolved. |
| ✓ | UX-07-007 | Record member consent | Member ID, Consent version | Recorded the member’s enabled consent version. Withdrawal before execution blocked registration. |
| ✓ | UX-08-012 | Reserve a work slot | Machine, Batch ID, Worker ID, Slot version | Packaging reserved machine M1 and a warehouse worker against a reserved batch. |
| ✓ | UX-08-018 | Allocate material cost | Batch reference, Cost centre | Allocated LKR 2,060 of actual bulk cost plus LKR 10 each of material and labour to finished goods for nine released packs. |
| ✓ | UX-08-019 | Allocate labour hours | Batch ID, Slot version | Supply recorded one hour at LKR 500 against the scheduled worker and batch. |
| ✓ | UX-09-009 | Confirm putaway location | Purchase ID, Source bin | Warehouse moved the remaining 170 g lot from A to B after mass and capacity checks. |
| ✓ | UX-10-011 | Plan the distribution route | Order ID, Shipment version, Courier, Tracking, Driver ID | Dispatch assigned a live fixture shipment to the driver and courier with tracking TRACK1. |
| ✓ | UX-12-002 | Resolve pending approvals | Request ID, Request version, Decision | The original pending bill was approved by a different manager. No automatic posting. |
| ✓ | UX-12-056 | Resolve data quality findings | Duplicate ID, Duplicate version, Original ID, Original version | The duplicate lead merged into its earlier original. The source scan found no remaining duplicates. |
| ✓ | UX-14-004 | Resolve promotion overlaps | Overlapping campaign | The overlapping coupon was stopped in campaign configuration. |
| ✓ | UX-15-001 | Triage incoming support | Ticket ID, Ticket version, Assignee ID | The original open ticket was assigned to an active manager. |
| ✓ | UX-15-004 | Confirm privacy request outcome | Privacy case ID, Fulfilment evidence | The original approved privacy case changed to fulfilled with an evidence reference. No account data was deleted. |
| ✓ | UX-15-011 | Verify a session revocation | Revoked session ID | Confirmed the caller had revoked the specified session and that it was absent from the identity store. |
| ✓ | UX-15-013 | Test a backup restore | Checkpoint ID | Restored one saved operator settings checkpoint into a temporary PostgreSQL table and compared typed values. |
| ✓ | UX-15-014 | Verify recovery steps | Drill ID | Replayed the drill, checked both measured durations against the recovery target and confirmed live settings were unchanged. |

## Scope and controls

The price sheet uses previously approved sandbox trade terms. No live term was activated. Consent belongs to the member. The session check requires the original identity revocation event. Inspection and privacy evidence comes from authorized operators. External fulfilment cannot be inferred from the database alone. Support replies are in-app. The merge handles the operator’s own duplicate leads. Production labour uses one scheduled worker per entry. The campaign action stops the named conflicting coupon. The approval action covers pending financial and leave work items. The recovery action tests settings checkpoints only. Run the full database backup and restore rehearsal separately on a disposable project with `bash scripts/rehearse.sh`.

The existing [records transaction](../app/features/records/service.py) handles `POST /api/v1/records/{id}/execute` with key, reason and version. [Inputs and guidance](../app/features/records/plans.py) are returned in the directory. [Execution](../app/features/records/execution.py) and [source checks](../app/features/records/safeguards.py) use existing PostgreSQL tables and immutable revisions. No schema migration or historical backfill is required. Pre-upgrade approvals cannot execute. Roll back application versions together and retain executed records. Do not restore a database snapshot over later work.

INT-23, INT-30, INT-45 and INT-58 continue to govern single replies, independent posting and authority checks. D01–D14 remain open. This scope uses synthetic data and grants no production permission.

## Local results

Passed 261 backend tests, 30 frontend tests, 24 Chromium action workflows, 162 Chromium review workflows and the separate 290-path negative audit. Ruff, mypy, type checking, API build, OpenAPI snapshot, Alembic head and drift checks passed. The disposable full PostgreSQL restore, rollback and re-upgrade rehearsal passed. Offline checklist filters and all four CSV mirrors matched.

## Reproduce

Build the paired frontend with `npm run build:api`. Run `npm run lint` and `npm test`. On disposable PostgreSQL run `bash scripts/check.sh`, `pytest -q tests/audit_workspaces.py` and `BIMKETHA_API_BUILD=1 pytest -q 'tests/browser_catalog.py::test_storefront[followups]' 'tests/browser_catalog.py::test_storefront[stage-d]'`.

[API and database tests](../tests/test_followups.py) check execution, immutable approval matching, old versions, replay, overlapping bookings, revocation, foreign outlet data, incorrect mass and rollback. [Chromium tests](../tests/browser_stage_d.mjs) exercise separate manager and reviewer sessions, the action button, download and persisted outcome.
