# Account and staff access · 02.03–02.06

[Checklist](backend-checklist.md) · [Identity baseline](identity.md) · [API contract](openapi.json) · [Migration 0023](../migrations/versions/0023_identity_access.py)

[Frontend 5d6f55d](https://github.com/Hasitha3513/bimketha-frontend/tree/5d6f55db3f6ba8c75579b7bc92a7a086c4e3979b) · API 0.20.0 · Alembic 0023

පියවර 4/4 සහ Accounts කොටස 6/6 තහවුරු විය. Checklist 29/77 (37.66%) සිට 33/77 (42.86%) දක්වා වැඩි විය. ඉතිරි 44යි. එක් පියවරකට සමාන බරක් දී ඇත. මේ අගය production readiness මැනීමට භාවිත නොකරන්න.

## API build walkthrough

1. **02.03** · Run `npm run build:api` in the matching frontend. Open the sandbox shop with `/?outlet=hq`. Choose Register, enter a name and fictional email, then verify the delivered single-use code. Sign in and Recover account use the same purpose-specific email flow. Recovery invalidates previous sessions and pending contact challenges. No password is required.
2. **02.04** · Use Profile & security to inspect the account UUID and active memberships. Save the display name using the server version. Refresh on a conflict. Switch account revokes the current session and discards mounted customer state before fresh authentication. Other tabs receive an invalidation message without account data. The customer client uses server cart, order and address scopes.
3. **02.05** · Revoke another device using its public UUID. Use Sign out for the current device. Link a secondary email or an international mobile number through a separate contact challenge. Unlink from the authenticated owner's profile. Submit an opaque synthetic evidence UUID for verification, data access, correction or erasure review. One pending request per owner, outlet and kind is allowed. Managers and reviewers in the named outlet may decide someone else's request exactly once.
4. **02.06** · Open `/admin.html?access&outlet=hq` or use Staff & approvals from Workspaces. Managers grant and revoke scoped staff access, delegate and read audit events. Supply a reason first. Select a policy key, draft as a manager or editor and review from an independent manager or reviewer account. A delegated review checks the grant, assignee and deadline again. Deadlines use the browser's local time and are sent as UTC instants.

## Contract and decisions

The shop and admin API entry points use existing identity and governance APIs plus ten new operations under /api/v1/auth. See the [router](../app/features/identity/router.py) and [use cases](../app/features/identity/access.py).

| Route | Method | Scope |
| --- | --- | --- |
| /sessions and /sessions/{session_id} | GET, DELETE | Active sessions of the current account. Browser name is informational. The cookie and its digest are never returned. |
| /links and /links/{target} | GET, DELETE | Masked owner contacts and revocation |
| /links/challenge and /links/verify | POST | Account-bound contact proof. Ten digits, five minutes, five wrong attempts and a one-minute resend interval for an outstanding challenge. |
| /requests | GET, POST | Own requests and opaque references |
| /reviews/{outlet} and /reviews/{outlet}/{target} | GET, POST | Staff queue and independent decision |

UX-02-001 through UX-02-012, staff scopes UX-06-009, UX-12-005 and UX-15-006, INT-26, INT-45 and INT-58 are related. The sandbox uses passwordless email recovery. Secondary accounts are verified contact bindings. They cannot confer another account's data, login or roles. Third-party social sign-in and SMS-only login are outside this implementation. The identity review records a sandbox decision on an external reference. Never submit document contents. Review does not perform KYC, export, correction or erasure. Consent remains with the existing preferences services. D10 production permissions and live delivery approval remain open.

The optional HTTPS relay uses server settings SMS_GATEWAY and SMS_TOKEN. The relay accepts a bearer-authenticated JSON POST with to, code and expires_seconds and returns 200, 201, 202 or 204. Redirects are rejected. An unconfigured relay returns 503 and the transaction rolls back. Use the [SMTP settings](identity.md) for email. Tests substitute isolated in-process deliveries, without calling real providers. Before production, approve the provider and evidence process, configure gateway abuse controls and define retention for contacts, challenges, reviews and audit.

## Verification and rollback

Use a [disposable database](foundation.md#verification) and the paired frontend. Run `bash scripts/check.sh` in the locked environment and `BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py` after building the API frontend and installing Playwright browsers and pdftotext. See [identity tests](../tests/test_identity.py) and [Chromium workflow](../tests/browser_identity.mjs). The CI job runs the Chromium case. The original demo and original route audit remain separate.

Revision 0023 adds public session UUIDs with a default for existing rows, device labels, contact challenges, verified bindings and scoped requests. The original 116 operations and schemas remain compatible. Upgrade, downgrade to 0022, re-upgrade and drift checks are for isolated fixtures only. Downgrade drops new data. For shared environments roll back the client and preserve the expanded database for forward repair. No deployment or production data migration is authorized by this report.

## Local results

- 176 backend tests passed, including ownership, expired codes, five failed attempts, duplicate contacts, revoked sessions, role checks and review conflicts.
- 292 frontend tests and 119 Chromium demo regression cases passed. Both bundles, ESLint and TypeScript checks passed.
- Five paired cases passed across Chromium, Firefox and WebKit. The final Chromium rerun also exercised removal of a phone link, a secondary email and session revocation. The delegation fixture uses UTC timestamps in a UTC browser context.
- All 126 application operations excluding two health routes are indexed. Browser success evidence now exists for 97 across the baseline audit and paired journeys. This is HTTP observation coverage only.
