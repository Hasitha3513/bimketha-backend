# Stage A · Admin business outcomes

**5/5 verified (100%)** · [Frontend 4f9d96e](https://github.com/Hasitha3513/bimketha-frontend/tree/4f9d96ed4bf260d9efbf9691b1c989f92cef40e5) · FastAPI 0.31.0 · PostgreSQL 0031

| Done | Step | Workspace | Verified result |
| --- | --- | --- | --- |
| ✓ | A.01 | UX-05-031 Corporate sales | A manager issued a priced quotation after independent recipient approval. The addressed account confirmed receipt. |
| ✓ | A.02 | UX-06-009 Staff and roles | An incorrect role was rejected. An existing warehouse grant matched. Revocation removed personal access and appeared in the manager view. |
| ✓ | A.03 | UX-10-005 Wholesale | The approved reply reached the designated buyer inbox. Receipts persisted across reload and repeat delivery requests. |
| ✓ | A.04 | UX-13-010 Fixed assets | LKR 11 less residual 1 over three months produced 3.33, 3.34 and 3.33. Duplicate charges failed. A posted offset permitted replacement. |
| ✓ | A.05 | UX-13-012 Budget | LKR 10 budget less 10 in posted expense and 3.33 depreciation left −3.33. Offsetting the charge restored zero remaining. Reversing a separate journal restored its budget. |

[Business register](backend-business.csv) moved from 23 to 28 verified outcomes out of 310 (9.03%). The [development checklist](backend-checklist.md) remains 74/77 (96.10%). Steps 09.05, 13.03 and 13.06 still need a physical print check, owner decisions and rollout authorization respectively. No deployment. No real customer records or external communications.

## Operator procedure

1. In Operations choose the outlet and workspace, save the draft with its supporting evidence, submit for independent review and apply the approved record. Enter an action reason for each change.
2. For a corporate or wholesale quotation use the originating manager account to submit the intended buyer's account UUID. A separate reviewer checks it against the request and approves or rejects it. Rejection clears the recipient for resubmission. The manager issues a cleared, unexpired quote. The buyer opens My account → My quotations in that outlet and confirms receipt. This records delivery only. The workflow uses a manually verified account association and in-app delivery. It does not place an order, send email or grant credit. Void only drafts.
3. In Staff & approvals manage access separately. Hire the approved employee, then link an active account with the same outlet and role. Linking never creates authority. Check Grant status after refresh. Expiry, revocation or mismatch prevents access to the linked file.
4. Post an approved asset with a starting month, centre, cost, residual and useful life. Prepare a charge for a month within the useful life through the current Colombo month. Review separately and post. Each amount is the difference between consecutive cumulative straight-line values rounded half up to cents. For corrections request an offset, review and post before replacement or asset reversal. Original postings remain intact.
5. For UX-13-004 provide both month and centre to attribute an expense, or omit both for an unallocated journal. The active budget shows net posted expenses in the same outlet, month and case-insensitive centre, including depreciation and corrections. Negative remaining budget indicates overspending. Untagged entries and worksheet Actual are excluded. The accounting period comes from the allocation fields, independently of the audit timestamp.

## Contract, controls and recovery

[OpenAPI](openapi.json) adds GET /api/v1/outlets/{outlet}/quotations and POST /api/v1/outlets/{outlet}/quotations/{item}/receive. The buyer session determines visibility. A receipt supplies the current version, reason and unique command key. Operations commands use existing authentication, CSRF, outlet locks, permission checks, independent approval and revision receipts. See [integration controls](integrations.csv) INT-30, INT-45 and INT-58. [Owner decisions](production-decisions.csv) D10 and D14 remain open.

[Migration 0031](../migrations/versions/0031_quote_recipient.py) adds a nullable account reference and an outlet, recipient and state index. Upgrade before enabling clients. Suspend new writes before reverting both clients and API. Preserve the database and audit history. Downgrade to 0030 removes the derived reference and index. Upgrade rebuilds the recipient from retained quotation details. Older builds cannot interpret new financial item kinds. Keep posting disabled until the compatible build is restored.

## Local results

Backend 247 passed, including six Stage A cases. Ruff, formatting, mypy, Alembic upgrade and drift, 0031 → 0030 → 0031 and the OpenAPI snapshot passed. Frontend 30 passed, lint and API build passed. The paired Chromium case passed separately. All four offline register tabs matched their CSV sources. Of 154 versioned API operations, 149 have browser success evidence.

## Reproduce with synthetic data

Build the paired frontend with `npm run build:api`. On disposable PostgreSQL run `bash scripts/check.sh` and `BIMKETHA_API_BUILD=1 pytest -q 'tests/browser_catalog.py::test_storefront[stage-a]'`. [API tests](../tests/test_stage_a.py) cover rejection, scope, stale versions, retries, grant removal, monthly allocation and reversals. [Chromium](../tests/browser_stage_a.mjs) uses API-prepared records, exercises operations and buyer controls, and revokes the grant through the authenticated API. The [browser fixture](../tests/browser_catalog.py) independently reads persisted recipients, receipts, staff grant and posted charge from SQL. Original screen coverage stays separately tracked in the [screen register](backend-by-screen.csv).
