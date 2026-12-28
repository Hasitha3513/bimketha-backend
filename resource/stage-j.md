# Stage J • Local security, performance and recovery audit

**Release on hold.** Seven local audit checks passed for API 0.38.0, Alembic 0032 and PostgreSQL 17. The [release checklist](backend-checklist.md) remains at 74/77. No production connection, real data, live provider, hardware, commercial change or deployment was involved.

## Local checklist

| Check | Result | Evidence and scope |
| --- | --- | --- |
| J.01 Authentication and permissions | ✓ | [Identity](../tests/test_identity.py) covers session expiry, device revocation, CSRF, suspension and independent review. [Observation tests](../tests/test_observations.py) deny a different outlet manager and recheck expired or revoked grants even while the same session stays signed in. UX-15-006, UX-09-021 and D10 |
| J.02 Concurrent transactions | ✓ | [Checkout retries](../tests/test_orders.py) synchronize two and twelve callers on one key and quote. Each run returned one order ID, one allocation and one pending outbox event. Available stock dropped from nine to seven once. INT-09 |
| J.03 Database performance | ✓ | [Query plan](../scripts/rehearse.sh) for the published library returned ten of 1,000 synthetic guides using a backward scan on ix_engagement_library. Local execution took 0.023 ms with three shared buffer hits. This measures one indexed query on a small fixture. |
| J.04 Load and bounded stress | ✓ | [Loopback probe](../scripts/probe.py) checked 880 HTTP responses and the corresponding redacted status logs. Results below. |
| J.05 Data integrity | ✓ | [Inventory](../tests/test_inventory.py) covers last-pack races and shortage rollback. [Order tests](../tests/test_orders.py) cover cancellation and failed checkout rollback. The [opening drill](opening-map.md) compared restored controls and rows. |
| J.06 Backup recovery | ✓ | [Recovery drill](../scripts/rehearse.sh) checked the dump manifest, atomic rollback on a conflicting restore, matching fixture data and schema, and one synthetic UX-15-012 receipt after restore. A downgrade to 0031 failed as required and preserved the receipt. A copy with no observations completed 0032 → 0021 → 0032. UX-12-054 |
| J.07 Production configuration review | ✓ | The [offline plan](database-plan.example.json) passed the design validator. [Configuration tests](../tests/test_stage_h.py) reject unsafe plans and an unsupported production mode. The application supports sandbox and staging only. Target verification is open. |

## Local HTTP sample

One Uvicorn process on loopback, fresh HTTP connections, 660 published library reads and 220 readiness requests. Each phase used 20 requests per worker. A failed status, timeout or incorrect published result fails the run. Latencies are inclusive percentiles in milliseconds. No production service objective was supplied.

| Phase | Workers | Requests | Requests/s | p50 | p95 | p99 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 4 | 80 | 321.8 | 10.0 | 15.9 | 57.9 | 58.1 |
| Load | 12 | 240 | 432.8 | 27.9 | 39.9 | 42.9 | 43.7 |
| Burst | 24 | 480 | 429.2 | 56.2 | 73.7 | 80.3 | 86.6 |
| Recovery | 4 | 80 | 318.6 | 12.4 | 15.8 | 17.8 | 18.9 |

Throughput stayed near 430 requests/s as workers doubled from 12 to 24, while p95 rose from 39.9 to 73.7 ms. Recovery p95 returned close to baseline. Before sizing a target, repeat with a representative data volume, mixed authenticated writes and reads, sustained traffic and agreed latency and recovery goals. These figures cover a short synthetic read workload only.

## Repeat and release limits

Run `bash scripts/check.sh` only with the disposable test PostgreSQL configuration. Run `bash scripts/rehearse.sh` with Docker and full Git history. It starts its own temporary Compose project, prints the plan and sample, verifies the backup and removes its own fixture. Set DRILL_PORT to an unused loopback port if needed.

The [database review](stage-h.md) still requires an authorized target, separate effective roles, verified TLS hostname and CA, secret management, backup retention and measured recovery objectives. The sample configuration is a design check only. For a populated 0032 database, preserve history and use a forward fix. Keep [owner decisions](production-decisions.csv), [live device evidence](stage-i.md), physical receipts and [rollout approval](rollout-hold.md) open. This scoped regression audit does not certify production security or capacity.
