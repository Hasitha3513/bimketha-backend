# Stage I • Period reports and statement reconciliation

[41 workflow checks](stage-i.csv) · [Stage H review](stage-h-review.csv) · [Interactive checklist](backend-checklist.html) · [API contract](openapi.json)

| Step | Verified locally | Acceptance |
|---|---:|---|
| ✓ I.01 | 26/26 (100%) | Select an outlet and period, inspect source fields, preview, save, submit and review independently |
| ✓ I.02 | 15/15 (100%) | Inspect opening balance and movements, match the closing total to independent evidence and verify approval without posting |

The 41 workflows cover 37.27% of the 110 manual worksheets identified in Stage H. The 69 blank entries cover restricted lookups and documents (30), assumptions and simulations (29), and device or provider evidence (10). Of the original 138 reviews, 28 existing lookups and 41 period sources provide system assistance for 69 (50%). The release checklist remains at 74/77. Receipt printing, owner decisions and rollout approval remain open. No deployment or live commercial changes were made.

## Operator procedure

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
