# Individual screen audit

The [391-row register](acceptance-evidence.csv) records the observed result and its limits. This audit uses the [API frontend d3cbd42](https://github.com/Hasitha3513/bimketha-frontend/tree/d3cbd42628f07062cdb704b4cec541ee6922f1d9), API 0.30.0 and Alembic 0030. It changes tests and documentation only. No production deployment, live provider calls, owner approval or deletion of demo data.

| Evidence | Rows | Scope |
| --- | ---: | --- |
| Local review and API draft SQL | 310 | Workspace input, draft and revision. Final business effects need separate checks. See [workspace decisions](workspace-decisions.csv). |
| Browser and SQL checkpoint | 64 | Specific browser behavior paired with queries on synthetic test records. Each row states the exact assertion. |
| UI regression | 9 | Presentation behavior has separate UI evidence. |
| Related suite only | 8 | The original scenario still needs a direct paired check. |

Of the 72 previously supported only by related suites, 64 now have an individual checkpoint (88.89%). Overall, 374/391 (95.65%) have some paired database evidence including the 310 draft checks. Counting UI evidence gives 383/391 (97.95%). These figures measure evidence coverage. They cannot establish system completion or production readiness.

## Open storefront scenarios

| Done | ID | Missing proof and next test |
| --- | --- | --- |
|  | UX-01-007 | Open the published photo at full size in the API product detail, close it and verify selected pack and bag quantity survive. The demo zoom test runs separately. |
|  | UX-01-011 | Navigate between two independently published story scenes. Compare visible locale and revision with each page and exclude drafts. |
|  | UX-01-014 | Select two towns in the public finder and verify outlet-specific hours, closure and missing towns. Collection desk selection covers only checkout. |
|  | UX-01-019 | Reach a localized public academy introduction from the store. Match published content and gate member actions. Course completion has separate coverage. |
|  | UX-01-020 | Open a published FAQ answer. Confirm drafts, withdrawn replies and other outlets stay hidden. |
|  | UX-01-021 | Follow public contact through sign-in, submit once, reopen the owner ticket and check isolation. The account support test starts after login. |
|  | UX-01-022 | Open privacy and terms from the public store and match active locale and revision. Verify the replacement only appears after approval. |
|  | UX-01-023 | Open refund and shipping policies from the store and checkout. Verify the effective published revision and outlet. |

## Local results

The backend suite passed 234 tests including OpenAPI compatibility. Ruff, formatting, mypy and Alembic drift checks passed. The baseline paired run passed 10 cases across Chromium, Firefox and WebKit with all 310 workspace drafts. After adding the checkpoints the targeted Chromium run passed six cases, including the two new collections and rewards cases. These runs overlap. The checklist browser check confirmed all 77 steps, 391 requirements and 152 API operations.

## Reproduce

1. In the paired frontend run `npm ci` and `npm run build:api`. Install the Playwright Chromium, Firefox and WebKit browsers. Use a disposable PostgreSQL database and fictional data only.
2. In the backend run `bash scripts/check.sh`. This checks the schema, OpenAPI snapshot and [index consistency](../tests/test_opening.py).
3. Run `FULL_WORKSPACES=1 BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py`. The [browser driver](../tests/browser_catalog.py) runs the UI and then opens a fresh database session. Match the mode in each register result with its ID in [screen_proofs.py](../tests/screen_proofs.py). For the 64 checkpoints alone use `BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py -k 'collections or rewards or club or network or chromium-None or chromium-0'`.
4. The CI job runs the Chromium cases and a sample of workspace drafts. The full local workspace run covers all 310. Cloud rollout remains on [hold](rollout-hold.md).

## Interpretation

The password recovery scenarios use the existing passwordless email flow. Partner applications start with authenticated synthetic accounts. Reward tests create a sale and return via API helpers, verify balances in the browser and read the ledger. Threshold checks additionally seed loyalty entries for Silver and Gold. The assistant search uses published guides. The confirmation case simulates a lost response and checks that retry creates one order. Read the expected result per ID before accepting broader criteria such as public role introductions, voucher redemption, invalid transfer inputs and multiple bag lines.

The [77-step checklist](backend-checklist.md) stays at 74/77 (96.10%). Physical receipt print and reprint (09.05), decisions D01–D14 (13.03) and explicit rollout authority (13.06) remain open. Owner signatures are blank.
