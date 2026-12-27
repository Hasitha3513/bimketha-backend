# Individual screen audit

The [391-row register](acceptance-evidence.csv) records the observed result and its limits. This audit uses the [API frontend f093ac2](https://github.com/Hasitha3513/bimketha-frontend/tree/f093ac21599626fddd31d34b3ab0576fb14b8013), API 0.30.0 and Alembic 0030. The storefront extension reuses the published content, catalog, cart, checkout and support APIs. No production deployment, live provider calls, owner approval or deletion of demo data.

| Evidence | Rows | Scope |
| --- | ---: | --- |
| Local review and API draft SQL | 310 | Workspace input, draft and revision. Final business effects need separate checks. See [workspace decisions](workspace-decisions.csv). |
| Browser and SQL checkpoint | 72 | Specific browser behavior paired with queries on synthetic test records. Each row states the exact assertion. |
| UI regression | 9 | Presentation behavior has separate UI evidence. |
| Related suite only | 0 | Each former gap has an individual checkpoint. |

All 72 former gaps have scoped checkpoints. Paired database evidence covers 382/391 (97.70%) including 310 draft checks. Together with nine UI checks, technical evidence covers 391/391 (100%). This measures coverage of the stated assertions only.

## Storefront checklist · 8/8

| Done | ID | Verified outcome |
| --- | --- | --- |
| ✓ | UX-01-007 | Zoom the original image to 2× and close with Escape. Focus, TEA1 and two units persist in the owner cart. |
| ✓ | UX-01-011 | Switch two published story scenes and compare both English bodies and release numbers. |
| ✓ | UX-01-014 | Read two approved town pages backed by enabled delivery sites and reciprocal links. Missing search clears hours. Disabled link removes Galle without reserving stock. |
| ✓ | UX-01-019 | Match the approved academy introduction in EN, SI and TA. Only signed-in users see the course action. |
| ✓ | UX-01-020 | Only the approved brewing answer appears. Draft, withdrawn and other outlet content stay hidden. |
| ✓ | UX-01-021 | Sign in from Contact us. One owner ticket survives reload and stays hidden from a second account. |
| ✓ | UX-01-022 | Read terms and privacy v1 while replacement is a draft. Only approved privacy v2 replaces v1. |
| ✓ | UX-01-023 | Match published refund and shipping revisions between the storefront and checkout review. |

See [storefront configuration](storefront-information.md) for page naming, activation, isolation and rollback. Run the [information journeys](../tests/browser_information.mjs) using `BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py -k information`.

## Local results

The storefront update passed 235 backend tests, eight targeted paired browser cases and 96 frontend regression cases. The three information cases each exercise all eight scenarios in Chromium, Firefox or WebKit. Frontend lint, unit tests and both builds passed. The contract remains at API 0.30.0 and Alembic 0030.

The earlier baseline suite passed 234 tests including OpenAPI compatibility. Ruff, formatting, mypy and Alembic drift checks passed. The baseline paired run passed 10 cases across Chromium, Firefox and WebKit with all 310 workspace drafts. After adding the checkpoints the targeted Chromium run passed six cases, including the two new collections and rewards cases. These runs overlap. The checklist browser check confirmed all 77 steps, 391 requirements and 152 API operations.

## Reproduce

1. In the paired frontend run `npm ci` and `npm run build:api`. Install the Playwright Chromium, Firefox and WebKit browsers. Use a disposable PostgreSQL database and fictional data only.
2. In the backend run `bash scripts/check.sh`. This checks the schema, OpenAPI snapshot and [index consistency](../tests/test_opening.py).
3. Run `FULL_WORKSPACES=1 BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py`. The [browser driver](../tests/browser_catalog.py) runs the UI and then opens a fresh database session. Match the mode in each register result with its ID in [screen_proofs.py](../tests/screen_proofs.py). For the 72 checkpoints alone use `BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py -k 'information or collections or rewards or club or network or chromium-None or chromium-0'`.
4. The CI job runs the Chromium cases and a sample of workspace drafts. The full local workspace run covers all 310. Cloud rollout remains on [hold](rollout-hold.md).

## Interpretation

The password recovery scenarios use the existing passwordless email flow. Partner applications start with authenticated synthetic accounts. Reward tests create a sale and return via API helpers, verify balances in the browser and read the ledger. Threshold checks additionally seed loyalty entries for Silver and Gold. The assistant search uses published guides. The confirmation case simulates a lost response and checks that retry creates one order. Read the expected result per ID before accepting broader criteria such as public role introductions, voucher redemption, invalid transfer inputs and multiple bag lines.

The [77-step checklist](backend-checklist.md) stays at 74/77 (96.10%). Physical receipt print and reprint (09.05), decisions D01–D14 (13.03) and explicit rollout authority (13.06) remain open. Owner signatures are blank.

[Admin business audit](admin-business-audit.md) · [310 workflow results](backend-business.csv). The separate business checklist distinguishes domain effects, verified reads and open evidence.
