# 13.06 · Rollout hold and rollback plan

**Decision — HOLD.** The user explicitly deferred deployment. No environment, production window, production dataset, operator or approval has been authorized. A GitHub commit, sandbox policy review or passing test run never authorizes rollout.

[API 0.54.0 local register and recovery checks](acceptance-handover.md)

## Evidence required before any future release

| Required record | Current state |
| --- | --- |
| Owner and independent release approver, approval reference, exact release scope and window | Pending |
| Authorized environment and operator, frontend and backend SHAs, immutable image digests and database revision | Pending |
| [Business approvals](production-decisions.csv), [acceptance](acceptance-evidence.csv) and physical receipt printer result | Pending |
| Approved snapshot cutoff, source totals, reviewed exceptions and restore evidence for the target | Synthetic rehearsal only |
| Recovery time and data-loss objectives, monitoring owner and incident contact | Pending |

## Proposed sequence for an authorized window

1. Confirm target identity and record the prior image pair, schema revision, worker configuration and queues. Preserve demo fixtures. Freeze source changes and reconcile the final signed delta against the [opening map](opening-map.md).
2. Take a consistent encrypted backup with a manifest. Verify restoration to an isolated database. Compare foreign keys, row counts, per-outlet balances, lot mass, reservations, open orders and payment states before the release owner can proceed.
3. In an approved staging environment first, test the exact paired builds with external sends disabled. Check readiness, session revocation, permissions, localized checkout, inventory, refunds, notice retries and device acceptance. Production needs separate explicit authorization.
4. During a separately authorized rollout, keep writes and workers paused until health, schema compatibility and read-only smoke checks pass. Reopen in controlled steps. Monitor errors, queue age, authorization failures, stock and ledger controls. Record timestamps, decisions and evidence.

## Abort and recovery

Stop on an authorization mismatch, failed readiness, unreconciled totals, duplicate effect, missing audit evidence or unexpected provider traffic. Pause writes and workers, retain logs and request IDs, preserve new events and notify the authorized incident owner.

For an application-only failure with compatible schema, restore both prior images and configuration together while retaining the database. For data corruption, isolate the affected database. Restore the verified backup into a separate target. Reconcile subsequent orders, payment callbacks, reservations and message keys exactly once. Compare all control totals and review any differences with finance and operations. Obtain authorization before switching data sources. Never downgrade or overwrite a live database as part of this rehearsal.

Recheck authentication, readiness, outlet isolation, pending queues and balances before reopening. Record sign-off, actual recovery time and any lost or delayed operations. The local [drill](../scripts/rehearse.sh) tests recovery mechanics only.
