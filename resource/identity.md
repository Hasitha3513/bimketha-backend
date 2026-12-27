# P02 identity and governance

The [foundation guide](foundation.md) covers installation and database startup. Run `uv sync --locked` and `uv run alembic upgrade head`. Revision 0002 adds accounts, email challenges, browser sessions, outlet grants, policy revisions and audit events. The original P02 release used 0.2.0. The [account and staff update](account-access.md) uses 0.20.0 under /api/v1 and revision 0023. See the [contract](openapi.json).

## Browser access

Use HTTPS on the same site for the UI and API. Set BROWSER_ORIGIN to the exact frontend origin including scheme and port without a trailing slash. Configure SMTP_HOST and MAIL_SENDER for an authorized TLS relay on port 465. Set SMTP_USER and SMTP_PASSWORD together when required. Store these in the environment or the ignored .env file. Requests fail with 503 when delivery is unavailable. The API has no demo-code fallback.

The [browser adapter](identity-client.mjs) is ready for frontend integration. The separate demo still uses browser simulation. The API build mounts Login, Security and Staff through the shared authenticated client. Do not pass browser demo roles or simulated social, SMS or backup codes to this API.

1. Instantiate identityClient with the API origin. Call register(email, name), login(email) or recover(email). Each sends a challenge request with a distinct purpose. The same address can request one code per minute. Only the latest code is valid.
2. Call verify(email, code) within ten minutes. Verification creates a customer on registration. Login requires an existing active account. Passwordless recovery revokes all prior sessions and starts a new one. A verified code is consumed once.
3. Use profile() to read the authenticated ID, name, version and current outlet roles. Pass the current version to rename(name, version). Reload on 409. Call logout() to revoke the current session.
4. Send credentials on requests. The server stores token digests and sets a Secure, HttpOnly, SameSite=Strict host cookie for eight hours. Writes require the configured Origin and X-Bimketha-CSRF header with value 1. The adapter handles these fetch options. Render profile and policy text as plain text.

## Staff and policy review

Use a verified synthetic account and an isolated database for development. An operator with trusted database access provisions an outlet manager using the following command with an account UUID, outlet key and future timestamp.

```bash
uv run python -m app.features.governance.bootstrap ACCOUNT_UUID OUTLET_KEY YYYY-MM-DDT00:00:00Z
```

- Managers list and grant staff access under /outlets/{outlet}/staff. Supply account UUID, role, expires and reason. Revoke using POST /staff/{grant_id}/revoke under the same outlet. The browser cannot grant manager status. One current grant is allowed per account per outlet.
- Editors and managers create revisions with POST /outlets/{outlet}/policies/{key} using content, reason and expected version (0 for the first draft). GET returns history. Cashiers have no policy permission.
- Managers may POST to /policies/{key}/{revision}/delegate with reviewer, deadline and reason. A current delegation blocks competing assignments. After expiry a manager may reassign. Revoking a grant immediately blocks its decisions. Regranting access does not reactivate that delegation. Create a new revision to supersede a blocked draft.
- Managers and reviewers may POST to /policies/{key}/{revision}/approve with a reason. Only the current named reviewer can decide an assigned revision. Authors cannot approve their own revisions. Approval records a decision only. No live business setting changes.
- Managers can inspect the last 100 outlet events at /outlets/{outlet}/audit. Identity events remain separate in the audit table. Never include secrets in reasons.

## Verification and release boundaries

Run the isolated PostgreSQL checks in the foundation guide. The P02 run passed 19 tests including concurrent code redemption, recovery, suspension, stale writes, delegation deadlines and revoked grants. A separate Chromium HTTPS check exercised the adapter against Uvicorn with a test mailbox, registration, profile read and edit, logout and subsequent 401. No external email was sent.

Rollback was exercised on a disposable database with `alembic downgrade 0001`, followed by two upgrades and a schema drift check. Downgrade drops all six tables. Preserve shared data using a tested backup and a reviewed forward repair.

D10 remains open. Roles and time limits are development defaults. Before live use approve the role matrix, validate real delivery, set gateway abuse limits and define expired-record retention. UX-06-009, UX-12-005, UX-15-006 and INT-45/58 have supporting access controls only. Keep full workflow coverage pending until the operational screens and transaction services are integrated.
