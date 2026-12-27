# Phase 17 order email sandbox

UX-03-024 covers customer notifications. This adds a separate opt-in for order updates related to INT-09, INT-10 and INT-51. INT-49 supplies the localized consent scenario. Existing marketing and template permissions are independent. D10 remains open for production.

In account controls open **Order inbox** and expand **Order emails · Sandbox**. Choose English, Sinhala or Tamil and enable capture. Inspect the history and email source after placing a test order. Captured means a MIME message is stored in the sandbox database. It does not indicate acceptance by a provider. Both addresses use example.invalid. No SMTP, SMS or push provider is invoked.

## Contract and processing

All requests use the authenticated session and outlet. See [OpenAPI](openapi.json) for schemas. The base path is `/api/v1/outlets/{outlet}/order-notices/email`.

| Method | Operation |
|---|---|
| GET | Read the current preference. Defaults are disabled, English, version zero. |
| POST | Save enabled, locale, version and a new UUID key. Identical retries return the original revision. Conflicting reuse or stale versions return 409. |
| GET /history | Page through 25 events at a time using the zero-based page parameter. Includes outcome, next scheduled attempt and captured source for the owner only. |

A new order transition queues one job per outbox event when capture is enabled. There is no backfill. Each job references the exact preference revision. Any subsequent save invalidates still-pending copies, including when a user opts out and opts in again. The worker records cancellation on its next eligible attempt. Completed history remains available. The in-app inbox is independent.

Run `python -m app.workers.notifications --once` against the disposable database after upgrading. Each of up to 100 iterations can handle one inbox event and one email job in separate transactions. Omit the flag for polling. Workers skip locked jobs, serialize consent checks with updates, and commit capture and history together. An inactive account triggers retry after 30 and 60 seconds. The third failure ends the job. After a database error, restore connectivity and restart the worker.

## Verification and recovery

Run `bash scripts/check.sh` with disposable PostgreSQL. See tests/test_order_mail.py for concurrent replay, checkout, opt-out, isolation, rollback, retry, exhaustion and immutable attempts. The partners journey in tests/browser_catalog.mjs enables Sinhala capture, reads a paid order email and opts out.

Alembic 0020 adds order_mail_preferences, order_mail_jobs and order_mail_attempts. Preferences and attempt evidence reject updates and deletes. Stop workers before recovery. Keep a verified backup and prefer forward repair. Downgrading to 0019 removes these three tables and all consent and delivery history. Use disposable copies for rollback practice. Reconcile consent and attempts before any restart. No live delivery is authorized.

CI pairs the API with [frontend b2418ec](https://github.com/Hasitha3513/bimketha-frontend/commit/b2418ec90f01d203b893dc4a4d3a45e7fd970fa9).
