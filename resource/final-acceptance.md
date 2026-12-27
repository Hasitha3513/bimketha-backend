# Section 13 · Final technical acceptance

**Production decision — HOLD.** No deployment, activation of live commercial terms, deletion of demo records or import of real data was performed. The paired [frontend d3cbd42](https://github.com/Hasitha3513/bimketha-frontend/tree/d3cbd42628f07062cdb704b4cec541ee6922f1d9) uses API 0.30.0 and Alembic 0030. This work adds verification tooling and a sandbox status display. It does not change the API contract or application schema.

## Disposition

| Step | Technical evidence | Outstanding authority |
| --- | --- | --- |
| 13.03 | [14 decision records](production-decisions.csv) mapped to [policy requirements](decisions.md). Manager and reviewer checks use the API. Unapproved live effects remain disabled even after a simulation. | All 14 production decisions are open. Approver, evidence, effective date and revision are intentionally empty. |
| 13.04 | [Opening map](opening-map.md), duplicate diagnostics, references, balances, rollback and isolated restore passed with synthetic data. | Actual data migration is outside the rehearsal. |
| 13.05 | [391 requirement records](acceptance-evidence.csv) identify the original scenario, test scope, evidence and expected SQL or UI behavior. See the technical results below. | Owner sign-off remains separate. The receipt printer check belongs to 09.05. |
| 13.06 | [Rollback plan and abort criteria](rollout-hold.md) prepared. | No rollout approval. Keep the hold in place. |

The final backend check passed 234 tests plus Ruff, mypy, repeated Alembic upgrade, drift and OpenAPI checks. A first run read a new lot fixture while the old validator was loaded. Repeating from a consistent checkout resolved all four fixture failures. In the expanded paired run the 310-workspace SQL comparison passed. A partner navigation check timed out waiting for a generic account label. The revised [test](../tests/browser_network.mjs) waits for both reads, checks both HTTP statuses and verifies the displayed ID against the authenticated profile. The isolated rerun passed.

## Test boundary and reproduction

The original frontend and API build have separate entry points. Use the same frontend commit for both. Run all tests with synthetic identities and disposable storage. The original [baseline](completion-audit.md) remains historical.

| Check | Evidence |
| --- | --- |
| Original frontend | npm run lint, npm test, npm run build and npm run e2e. 300 unit tests and 357 browser cases passed, 119 per project. Chromium 1440×900, Firefox 768×1024, WebKit 390×844 with mobile touch emulation. |
| Local workflow proof | With the localhost preview running, use REVIEW_PORT for its port and run node --import tsx scripts/verify-workspace-evidence.mjs. 310 distinct workflows passed with final state, review proof, history and no implicit posting. The additional verify-review-decisions.mjs exercise checked 152 cases. |
| Language and interruptions | English, Sinhala and Tamil flows cover language changes, mobile controls, published content and offline recovery. See frontend e2e/flows.spec.ts, completion.spec.ts, zoom.spec.ts, shelf.spec.ts and downloads.spec.ts. The [API browser tests](../tests/browser_catalog.mjs) also exercise lost responses, retried writes and server readback. |
| Authorization and races | [Identity](../tests/test_identity.py), [commercial](../tests/test_commercial.py), [inventory](../tests/test_inventory.py), [member spending](../tests/test_members.py) and [orders](../tests/test_orders.py) cover competing requests, expiry, outlet isolation and replay. |
| Paired frontend | Run npm run build:api in the frontend, then FULL_WORKSPACES=1 BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py in the backend. [SQL readback](../tests/browser_catalog.py) checks each initial draft revision. The commercial scenario checks the disabled indicator across D01–D14 and a fictional LKR 50 tax preview adjusted to LKR 40 after a refund. |
| Database | Run bash scripts/check.sh against an isolated PostgreSQL instance. Run bash scripts/rehearse.sh separately with Docker. It checks schema drift, backup, rollback, a failed restore, re-upgrade and the opening snapshot. |
| Load sample | 240 loopback requests at 12 workers against a generated library. One run measured 196.2 requests/s, median 57.0 ms and p95 99.8 ms. This describes the local run only. |

### Reading the evidence register

The 310 workspace rows cover original local review and separate API draft persistence. They do not certify 310 distinct business postings. [Action tests](../tests/test_workspace_controls.py) cover the 20 explicit effects. Nine presentation checks have UI outcomes. The [individual audit](individual-acceptance.md) adds paired browser and SQL checkpoints for all 72 remaining rows, including [eight storefront journeys](storefront-information.md). The owner column is reserved for human acceptance. No physical device, live provider or production availability claim is made.

[Admin business audit](admin-business-audit.md) · [310 workflow results](backend-business.csv). The separate business checklist distinguishes domain effects, verified reads and open evidence.
