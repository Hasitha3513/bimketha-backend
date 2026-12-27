# Phase 18 order email templates

UX-15-010 and INT-49 cover localized order notifications. UX-03-024 retains the account owner's order email consent. D10 remains open for production. The templates affect only the Phase 17 sandbox mailbox.

## Staff workflow

In Staff controls choose Order email templates. An outlet manager drafts English, Sinhala and Tamil subjects and plain text bodies as one revision. Each body requires exactly one `{order_id}` and one `{state}`. Subjects are single-line text without tokens. The preview uses a synthetic order ID and the same localized order state labels as the worker.

Save the draft with a reason. The author submits it. A different active reviewer or manager approves or rejects it. A manager other than the approver publishes explicitly. The API checks the original author and reviewer grants again before publication. Withdrawing an in-progress revision leaves the prior published version in effect. To revert, load the defaults or a historical copy and repeat review and publication.

## API and persistence

Use session authentication and CSRF protection. See [OpenAPI](openapi.json) for the schemas under `/api/v1/outlets/{outlet}/order-notices/email/templates`.

| Request | Result |
|---|---|
| GET | Current publication, defaults, actor, role and newest history first. Page numbers start at zero with 25 entries per page. |
| POST /preview | Validate all translations and render the selected locale and order state without writing. |
| POST | Supply action, reason, latest outlet version or zero, and a fresh UUID key. Include content only for draft. Replay identical input with the same key after uncertainty. Reload on conflict. |

The outlet stream is append-only. Each entry links to its draft. Each opted-in mail job references the published entry selected when the order event was queued. A null reference keeps the original default text. A later publication never rewrites pending jobs. A later consent change still invalidates pending copies as described in [order mail](order-mail.md).

## Verification and recovery

Run `bash scripts/check.sh` against disposable PostgreSQL. tests/test_mail_templates.py covers token validation, preview, concurrency, grant revocation, review, immutability and queued revision selection. The optional browser suite in tests/browser_catalog.py reads the first two demo catalog items from the paired frontend. Each uses a separate test outlet and a synthetic stock lot. The browser compares checkout and API amounts. The test then checks the paid order, stock and captured messages against PostgreSQL.

Alembic 0021 adds order_mail_templates and a nullable reference on order_mail_jobs. Back up first. Stop workers before recovery. Prefer forward repair preserving the published revisions. Downgrading to 0020 removes history and queue references, so practice only with disposable copies. Reconcile pending mail and restore the correct references before restarting workers.

CI pairs the API with [frontend 063c0f3](https://github.com/Hasitha3513/bimketha-frontend/commit/063c0f37a0fed6105525a6c574d2a3ffe8079827).

Local Chromium evidence using the paired demo catalog and simulated payment

| Product | Pack | Browser, API and PostgreSQL total | Stock | Sandbox emails |
|---|---|---|---|---|
| Ceylon Black Tea | 100 g | LKR 1,250.00 | 9 to 8 | Pending and paid |
| Whole Black Pepper | 100 g | LKR 750.00 | 9 to 8 | Pending and paid |
