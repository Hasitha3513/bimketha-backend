# Stage I • Reporting, evidence and scenario reviews

[110 sandbox workflows](stage-i.csv) · [Stage H review](stage-h-review.csv) · [Interactive checklist](backend-checklist.html) · [API contract](openapi.json)

| Step | Verified locally | Acceptance |
|---|---:|---|
| ✓ I.01 | 26/26 (100%) | Select an outlet and period, inspect source fields, preview, save, submit and review independently |
| ✓ I.02 | 15/15 (100%) | Inspect opening balance and movements, match the closing total to independent evidence and verify approval without posting |
| ✓ I.03 | 10/10 (100%) | Look up an exact authorized reference, verify the source and reject expired or revoked authority |
| ✓ I.04 | 20/20 (100%) | Bind issuer, edition, effective dates and evidence. Reject withdrawn and superseded copies |
| ✓ I.05 | 13/13 (100%) | Change a measured input, compare the outcome and keep the original intact |
| ✓ I.06 | 16/16 (100%) | Bind sample inputs to an independently approved sandbox policy and repeat preview after revision |
| ✓ I.07 | 10/10 (100%) | Bind a signed test event to the same operation and subject. Keep manual review available for missing and delayed results |

Stage I covers 110/110 sandbox workflows. All 138 reviews offer sources or comparisons. All 310 admin workflows have an operation or assistance option. These counts measure software coverage. Live device and provider evidence is still 0/10. Release checks remain 74/77 (96.10%) with physical receipts (09.05), owner decisions (13.03) and rollout approval (13.06) open.

## Review a device or provider result

1. Use synthetic aliases only. Configure the API outside Git with `OBSERVATION_KEYS`, a JSON map from `outlet/UX-07-029/provider` to an independent random secret of at least 32 characters per scope. Substitute the actual test identifiers. The default empty map disables intake. Give the matching test adapter only its own secret through `OBSERVATION_SECRET`.
2. Provide a JSON object with UUID strings `event` and `operation`, identifiers `outlet`, `code`, `provider`, an opaque `subject` alias, timezone-aware `observed` and a `fields` object. Use exactly the signed field names in the [matrix](stage-i.csv) and string values. Keep thresholds and staff inputs separate. Use LKR, minutes, °C, percentages, integer counts and milliseconds for latency. Use safe references in place of customer, card or backup details.
3. Send a test fixture with `python -m scripts.observation_adapter https://localhost:8443 --ca-file test-ca.pem < event.json` against a local TLS listener. POST `/api/v1/observations/callback` takes Unix seconds in X-Timestamp and lowercase hex HMAC-SHA256 in X-Signature over the timestamp, a dot and exact body bytes. The sandbox allows five minutes of signature skew. Future observations fail. Delivery more than five minutes after observation produces a delayed receipt. This test window measures delivery time only. A historical result does not establish current availability.
4. Retry with the same event and payload and a fresh signature to recover a lost receipt. Each operation accepts one terminal event per outlet and workflow. Changed retries and conflicting results return 409. Preserve the original and investigate discrepancies.
5. In Operations, enter the operation UUID and subject. A manager can POST these to `/api/v1/outlets/{outlet}/workspaces/{code}/observation`. Missing or delayed events cannot supply verified fields. Keep unknown results manual. Check signed values and remaining inputs, preview, save and submit. A different authorized reviewer verifies the evidence. Approval records an assessment only.

The [business checklist](backend-business.csv) separates the software check from the blank live evidence column. Verify actual provider acknowledgements for payment selection, held bills and failures. Observe the display, POS peripherals, warehouse sensors and calibration on real equipment. Obtain integration, restore and system health results from the responsible services before recording live acceptance.

Run `pytest -q tests/test_observations.py` and `BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py -k observations` with the paired API build and disposable PostgreSQL. The browser fixture uses a loopback HTTPS adapter and independent accounts. Back up before migration. Downgrade 0032 only on an empty observation table. Preserve existing receipts and use a forward fix if populated.

## Compare staff assumptions

1. Use Operations to save a manual worksheet with explicit amounts, quantities and evidence. Have another authorized person verify it. This approved original is the baseline. The [matrix](stage-i.csv) gives the units and inputs for each workflow.
2. Choose the original in the same workflow and outlet. Change at least one numeric assumption. The remaining context stays fixed. Select Check worksheet to see the original outcome, changed values, units and new outcome. Equivalent numbers such as 10 and 10.00 do not count as a change.
3. Save the comparison separately and submit for independent review. The original is preserved. A withdrawn or version-changed original requires a new preview. There is no purchase, quotation acceptance, stock movement or external AI request.

## Simulate an approved policy

1. Under Simulation policy, enter an action reason and the policy terms. Draft the revision. Another authorized staff member uses Review policy and history to inspect and approve it. Governance key `sim-UX-xx-xxx` holds only the term fields listed in the matrix, as a JSON object of strings. An unapproved or structurally invalid latest revision leaves no eligible selection.
2. Refresh Operations, select the approved revision and enter sample inputs. Only the locked fields come from the policy. Other entries, including sample dates, describe the test. Check the worksheet, then save and submit an eligible outcome separately. A new revision prevents stale approvals even when the values match. For example, the rollout test changes the preview for 100 sample users from 10 to 25 without enabling a feature.
3. Manual worksheets remain available as staff evidence. They cannot establish policy authority. No simulation changes governance, prices, access, risk decisions, payouts, royalties, points, settings or flags. The commercial sandbox and the [owner register](decisions.md) remain separate, including D01, D02, D08, D09, D10 and D13. The fee sample does not change INT-55.

### Scenario API and verification

API 0.37.0 uses the manager-only sources route for original records and simulation templates. POST `/api/v1/outlets/{outlet}/workspaces/{code}/scenario` with `fields` and the selected `source`. The response includes the recalculated summary, allowed state and a new source bound to the inputs and rules. Save that returned source with unchanged fields. The server repeats the calculation on save, submit and approval. Invalid comparisons return 422, stale selections return 409 and unauthorized lookups return 403.

Run `pytest -q tests/test_scenarios.py` and `BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py -k scenarios` against the paired build. The [API suite](../tests/test_scenarios.py) checks all 29 workflows, permission and edit boundaries, unchanged originals, policy replacement and blocked self-referral. The [browser suite](../tests/browser_stage_d.mjs) checks independent approvals, input invalidation and a new policy revision. [PostgreSQL assertions](../tests/browser_catalog.py) compare stored fields and sources and check that no execution result exists.

No new schema migration is needed. For rollback hold pending comparisons and simulations, revert the paired frontend and backend, keep the governance and record history, and restore compatible versions before resuming.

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
