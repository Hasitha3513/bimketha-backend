# Stage I • Reporting, reconciliation and evidence review

[71 workflow checks](stage-i.csv) · [Stage H review](stage-h-review.csv) · [Interactive checklist](backend-checklist.html) · [API contract](openapi.json)

| Step | Verified locally | Acceptance |
|---|---:|---|
| ✓ I.01 | 26/26 (100%) | Select an outlet and period, inspect source fields, preview, save, submit and review independently |
| ✓ I.02 | 15/15 (100%) | Inspect opening balance and movements, match the closing total to independent evidence and verify approval without posting |
| ✓ I.03 | 10/10 (100%) | Look up an exact authorized reference, verify the source and reject expired or revoked authority |
| ✓ I.04 | 20/20 (100%) | Bind issuer, edition, effective dates and evidence. Reject withdrawn and superseded copies |

The 71 workflows cover 64.55% of the 110 manual worksheets identified in Stage H. Of 138 reviews, 99 (71.74%) offer system evidence. The remaining 39 cover assumptions (13), simulations (16) and device or provider evidence (10). Across 310 workflows, 271 (87.42%) have a system operation or evidence option. The 74/77 release checklist is unchanged. Physical receipt checks, owner decisions and rollout approval remain open.

## Restricted and document evidence

1. In Operations, choose a workflow. For UX-05-012 check the customer account ID against the outlet's explicit offer preference. For UX-07-001 check the open shift ID, operator grant, register and outlet status. Neither check grants permission to send messages or log in.
2. For the other eight restricted references and 20 document workflows, obtain the original from the issuing party. Use the manual worksheet and select **Register a checked copy for reuse**. Record the issuer, a stable uppercase evidence ID, edition 1 and inclusive validity dates in Colombo. Enter redacted worksheet values and a proof reference. Never enter credentials, raw identifiers or personal files. Use aliases such as `REF-SAMPLE` for bank numbers, NIC, mobile and QR fields. Check the original separately. The register stores a structured extract. It has no external issuer API or binary file store.
3. Submit for independent verification. A manager can select a current document in the same outlet. For restricted copies the registering manager must supply the exact reference. Reviewer and manager grants must still be active. A grant change requires a new approval. Use the [field matrix](stage-i.csv) to check which values are populated. Enter the comparison inputs and evidence separately.
4. To replace a copy, use the same ID and the next edition. Only an approved replacement supersedes the earlier edition. Archive the current approved register entry to withdraw it permanently. Earlier copies never return automatically. If approval of a linked worksheet fails, withdraw it and recheck the current reference. Historical decisions retain their snapshot.
5. Manual reviews remain available separately. Review approval cannot issue discounts, transfer funds, authenticate identity, establish external consent or publish content. Owner decisions D04, D08 and D10 remain open alongside all other decisions.

### API and tests

API 0.36.0 adds manager-only POST `/api/v1/outlets/{outlet}/workspaces/{code}/evidence` with JSON `{"reference":"REG-SAMPLE"}`. Unavailable or invalidated references return an empty list. The existing sources route lists current documents only for these 20 document workflows. Restricted enumeration is rejected. Registration uses the five options `Evidence ID`, `Issuer`, `Edition`, `Effective` and `Expires` on a manual worksheet. A linked review cannot register itself. The source is revalidated at preview, save, submission and approval. Stale snapshots return 409.

Run `pytest -q tests/test_evidence.py` and `BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py -k evidence` using the paired build below. The [API tests](../tests/test_evidence.py) cover role, outlet, expiry, invalidation, duplicate edition conflicts, tampering and consent changes. The browser suite checks all 30 linked approvals against PostgreSQL, then replaces and withdraws an edition. The existing JSON revision store supports these changes at Alembic 0031. Before reverting, hold all open registered and linked reviews. Preserve history and resume only with a compatible backend.

## Period operator procedure

1. In Operations, choose the workflow and load a period. Dates are inclusive in Asia/Colombo, through today, at most 366 days. Today can be incomplete. A manager grant is checked separately for each outlet. UX-06-045 compares authorized outlets on screen. Only the current outlet enters the review.
2. Select the population or account. Check the basis, exclusions and dates. The [field list](stage-i.csv) distinguishes source fields from remaining worksheet inputs, including optional fields. Every review needs a separate evidence reference.
3. For statement checks, compare opening plus increases less decreases with an independent statement in LKR or points. Enter the signed closing amount with at most two decimal places. Any difference holds the linked review. Resolve discrepancies upstream, reload, and repeat. A matching total cannot establish that an external document is genuine.
4. Preview, save and submit. A different authorized reviewer checks the original and confirms the assessment. Changed source data requires a refresh. Previously approved snapshots remain historical. The existing manual evidence route remains available and carries no automated matching claim.

## Source boundaries

- Posted journals drive income, expenses and debit-minus-credit balances. Cash excludes internal transfers. Costs lacking a centre remain unallocated. Staff supply budget targets and centre revenue. Wholesale sales use posted invoices, credit uses invoices less payments and current terms, excluding commitments.
- Commission and reward movements include reversals. Partner balances include bonuses and withdrawals. The pending commission view references an earning and the owner's ledger. It does not allocate withdrawals to individual orders. Stored value includes expiry in usage.
- Packaging uses released batches. Physical stock uses raw lot cost including waste, rounded on cumulative balances. Available units exclude reservations, before quality or expiry restrictions. Supplier scores use receipt decisions.
- Web sale and return events supply order metrics, agent attribution and coupon results. Product revenue is prorated by line subtotal. Lifetime spend covers active buyers through the cutoff. Campaign totals exclude unattributed sales. Course counts use distinct certificate recipients.
- UX-14-009 and UX-13-011 roll up independently approved manual entries with evidence formatted as `Daily YYYY-MM-DD reference`. Use one per outlet, workflow and day. Duplicate days block the read. The tax control compares the period taxable base per recorded rate. No external analytics feed or live tax rate is inferred. Only recorded days count. Verify coverage against the register before sign-off.

## Contract and reproduction

API 0.35.0 adds GET `/api/v1/outlets/{outlet}/workspaces/{code}/period?start=YYYY-MM-DD&end=YYYY-MM-DD`. Supply the returned source to preview and save. For reconciliation send the preview field `statement` and save option `Statement total`. Expect 403 for missing manager access, 422 for invalid windows or malformed controls and 409 for changed sources, duplicate days or unmatched totals. Existing record revisions store the source and options at Alembic 0031.

Use synthetic data and a disposable PostgreSQL database. Run `bash scripts/check.sh` and the [period tests](../tests/test_stage_i.py). In the paired frontend run `npm run lint && npm test && npm run build:api`. From the backend run `BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py -k stage-i`. The [Chromium flow](../tests/browser_stage_d.mjs) exercises each workflow with separate sessions. [The fixture](../tests/browser_catalog.py) checks approved database records. Existing INT-01–60 scenarios and [D01–D14](decisions.md) remain unchanged.

For rollback, finish or hold linked reviews, revert the paired builds and retain the revision history. An older API cannot refresh period sources. Restore the compatible pair before resuming pending linked reviews. No schema downgrade or data deletion is needed.
