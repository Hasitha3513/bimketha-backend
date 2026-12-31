# Phase 15 commercial policy sandbox

API 0.15.0 adds four paths to [OpenAPI](openapi.json). Open staff controls for the outlet and select Commercial policies. Use synthetic samples and evidence references only. [Owner decisions](decisions.md) D01–D14 stay open. No real transaction sources, automatic enforcement or live posting are connected.

## Review workflow

Under `/api/v1/outlets/{outlet}/commercial/{decision}`, GET returns the current user's role, allowed fields, modes, scopes and newest events first. POST a draft with the latest stream version (zero for an empty stream), a fresh key, reason and plan. Reuse that key and identical payload only for a retry. Reload on a version conflict. Snapshots also advance the version.

The drafting manager submits the revision. Another reviewer or manager approves or rejects it. A manager other than the approver explicitly applies the approved revision to the sandbox. Review commands target an event ID and record evidence. Applying checks the original maker and approver grants again. Withdraw a pending submission or approval before replacement. Restore copies a historical plan into a linked draft and requires fresh review. Applied history is immutable.

## Simulations

| Decision | Scope in descending priority | Coverage |
|---|---|---|
| D01 bonus | Agent, all | INT-56, UX-05-025 |
| D02 royalty | Outlet, franchise, all | INT-55, UX-06-035, UX-12-033 |
| D03 tax | Invoice, product, category, all | INT-57, UX-13-011 |
| D04–D14 | Outlet guidance only | Decision-specific fields and inclusive dates |

POST `/preview` evaluates a sample without saving. Use the freeze command for D01–D03 to save a calculation from an applied revision. The server resolves eligible dates and scope, preferring the latest application at equal priority. LKR amounts use decimal half-up rounding. POST `/{target}/adjustment` previews a refund against the frozen terms. GET `/mine` limits partner statements to the active partner's own snapshots.

For D04–D14, GET with `?as_of=2026-05-31` selects the newest applied guidance covering that date. The default is the current Sri Lankan date. Drafts do not replace applied guidance. These fields document proposals only.

## Verification and recovery

Run `bash scripts/check.sh` against disposable PostgreSQL. See `tests/test_commercial.py` for review permissions, race handling, historical calculations, duplicate prevention and INT-60 revision recovery. The partners journey in `tests/browser_catalog.mjs` exercises separate actors through snapshot creation. Use `scripts/rehearse.sh` only with disposable data.

Alembic 0018 adds commercial_events and a trigger blocking changes and deletes. Back up before migration. Prefer a forward repair that retains history. Downgrade to 0017 drops the table and destroys its evidence. Rehearse downgrade only on disposable copies. For incident recovery preserve the original, restore a verified backup to an isolated database, reconcile later events and obtain authorization before switching.

CI pairs this API with [frontend a302d25](https://github.com/Hasitha3513/bimketha-frontend/commit/a302d2520dca9182bb135a8b912841f948e701a9).

## D01–D14 recommended drafts

The paired API frontend supplies editable examples for every decision in the [owner planning report](owner-recommendations.md). These use existing CommercialPlan fields and the commercial event stream. The revision date, reason and review evidence come from the operator. Loading an example never writes to PostgreSQL. Saving a draft appends a sandbox revision. A separate reviewer must still check it. Changes to the recommendation file do not rewrite prior revisions.

D01–D03 support numeric previews. D04–D14 store guidance text. The operational D10 editor is linked separately. No schema change, production approval, live execution or automatic migration of previous settings is included.

Verified with [frontend ae87182](https://github.com/Hasitha3513/bimketha-frontend/commit/ae8718294dfa08fe60be496863074e69261abd1c). The D10 Chromium journey uses an owner session to edit D08, save all 14 examples and read the sandbox history through FastAPI on disposable PostgreSQL 17. Each decision retained the disabled live flag. The targeted commercial and foundation suite passed 34 tests. Frontend lint, API build and 33 tests passed.

See [D03 retail tax](d03.md) for the independently approved sandbox calculation and invoice credit workflow.
