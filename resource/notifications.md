# Phase 16 order notifications

Scope covers UX-03-024 (customer notifications), INT-09, INT-10 and INT-51. D10 remains open for live permissions. This feature publishes in-app order events only. It sends no SMS, email or push messages and does not retry payment or physical delivery.

## Running the worker locally

Use the same disposable PostgreSQL settings as the API. Apply `alembic upgrade head` before starting either process. Run `python -m app.workers.notifications --once` to process up to 100 ready events or omit `--once` to poll every two seconds when idle. Stop with Ctrl+C. The API does not start a worker. No service has been deployed.

Each order transition writes an outbox row in the owning transaction. The worker claims one ready row with FOR UPDATE SKIP LOCKED. Setting delivered and committing publishes that row to the inbox. A rollback leaves it eligible. Concurrent workers cannot publish duplicates. The inbox sorts by event creation, even after delayed delivery.

Unavailable recipients are retried after 30 and 60 seconds. Three failed attempts exhaust the cycle. A database failure rolls back the current transaction and exits the worker. Restore connectivity and restart it. The worker does not store exception text. An operator should check recipient availability before requeuing. Requeue changes only the delivery cycle and records the manager, event, reason and timestamp. It never changes the order.

## UI and API

Open controls.html for the desired outlet. Choose **Order inbox** in account controls or **Failed order notifications** in staff controls. Refresh after the worker runs. Managers can requeue exhausted events. Reviewers have read-only queue access.

All routes below use `/api/v1/outlets/{outlet}/order-notices`. Lists accept a zero-based page and return up to 25 items. See [OpenAPI](openapi.json).

| Method and suffix | Behavior |
|---|---|
| GET on the base route | Delivered events for the current account and outlet |
| POST /{event}/read | Persist the first read time, including across repeated requests |
| GET /failed | Exhausted events for the authorized outlet |
| POST /{event}/retry | Supply a fresh UUID key, current cycle and reason. Identical retries return the same receipt. Changed input or stale cycles return 409. |

## Verification and recovery

Run `bash scripts/check.sh` against disposable PostgreSQL. The tests in `tests/test_notifications.py` exercise concurrent claims, rollback, read isolation, cancellation, backoff, exhaustion, role checks and concurrent retry replay. The partners journey in `tests/browser_catalog.py` runs a scoped worker while the buyer reads a paid order notification and verifies persistence after reload.

Alembic 0019 adds delivery tracking to order_outbox and immutable order_notice_retries. Existing undelivered rows become eligible on worker startup. Review the backlog before any future rollout. Stop workers before recovery and preserve a verified database backup. Prefer forward repair. Downgrade to 0018 retains the original outbox and delivered times but removes read, attempt and retry history. Rehearse only on disposable copies. Reconcile history from the backup before restarting.

CI pairs this API with [frontend 2fed553](https://github.com/Hasitha3513/bimketha-frontend/commit/2fed5530d36ac816087cd3eb6e3b749460531a3d).

[Phase 17](order-mail.md) adds optional email capture inside the sandbox and extends the worker. The Phase 16 inbox remains independent.
