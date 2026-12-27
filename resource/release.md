# P12 release verification

> Historical P12 results. [P13 controls](controls.md) supersedes the pending integration list and updates the rehearsal to 0015 → 0017. Production remains on hold.

**Production decision — hold.** This is a local release candidate for BIMKETHA API 0.12.0, PostgreSQL 17, Node 24 and Alembic 0015. External staging, real device acceptance and paper receipt verification have no evidence yet. [Business decisions D01–D14](decisions.md) remain open. No live policy, commercial service, external deployment, customer import or production database change is part of this rehearsal.

## Evidence

The [frontend candidate](https://github.com/Hasitha3513/bimketha-frontend/commit/21c93cc1e538c2cadef4a43ca8c6d7c9fc7fea22) passed lint, type checking, production build and 26 Node test files. The local backend run passed Ruff, strict mypy, 116 pytest cases and three additional HTTPS browser journeys. The prior 72 paths and 163 schemas remain unchanged in the contract snapshot.

| Check | Sandbox result |
| --- | --- |
| [Coverage](workspaces.csv) | 310 workspace record engines exercised. Domain-specific integration status is tracked separately |
| [Integration matrix](integrations.csv) | 50 of 60 scenarios have backend evidence. The remaining ten have client-only evidence |
| [Release tests](../tests/test_release.py) | Offer selection and exclusive end, account isolation, variant sale, bin capacity, machine and worker conflicts, concurrent schedule writes and historical policy restoration |
| [Governance](../tests/test_identity.py) | Independent approval, expired assignment, expired deadline, suspension and revoke/regrant. These demonstrate the shared checks for INT-45 and INT-58. They do not approve live delegation rules |
| [Frontend](../tests/browser_catalog.py) | The API journey uses a loopback HTTPS server and synthetic sessions. The separate local-demo suite exercised 119 cases per engine in Chromium, Firefox and WebKit |
| [Monitoring](../tests/test_foundation.py) | Database outage, revision mismatch, missing rules runtime, request IDs, server timing and redaction |
| [Recovery drill](../scripts/rehearse.sh) | Previous API 0.11.0 at 0013, candidate rejecting an old schema, migration to 0015, staged load, logical backup, conflict rollback, separate restored database, downgrade and re-upgrade |
| [Load](../scripts/probe.py) | 240 loopback requests, 12 workers, 180 library reads and 60 readiness reads. One run measured 384.5 requests/s, median 30.9 ms, p95 45.0 ms and maximum 59.2 ms. All responses passed content and status assertions |

Load figures are a local sample. The probe uses a single API process with 1,000 synthetic guide rows, ten published. It does not establish production capacity, latency objectives or write throughput. The bin cancellation test checks both restored and unreceived purchase balances by order ID, independent of database row order. The concurrent PostgreSQL tests cover duplicate requests, last-stock competition, schedule collisions, credit and payment races separately.

### Client-only cases

These remain pending in the API column. A passing local-storage demo does not authorize the corresponding production behavior.

| IDs | Missing API acceptance evidence |
| --- | --- |
| INT-29 | Offline translated saved catalog, names and stale price notice. The standalone demo passed e2e/shelf.spec.ts |
| INT-37 | QR attribution through offline POS sync, refund and commission reconciliation |
| INT-39 | Petty cash reservation and approved expense reconciliation |
| INT-42 | Lot-tracked sample issue, follow-up and one reversal |
| INT-46, INT-47, INT-48 | Category campaign conflict, best eligible coupon, redemption reversal and per-member rollout |
| INT-50 | Signed-off application settings export, tamper handling, restore and undo. The PostgreSQL drill covers database recovery only |
| INT-53 | Reviewed partner product spotlight with unchanged live selection after rejection |
| INT-59 | Legacy duplicate lead merge, repair, archive and rescan |

## Reproduce locally

Use a disposable database and fictional accounts as in [foundation](foundation.md). The frontend and backend checkouts must be siblings. Install Node 24, the frontend's locked dependencies and matching Playwright browser builds with OS libraries. Install Poppler pdftotext for print verification. The WebKit runtime on the test host required temporary Ubuntu Noble shared libraries. No system packages were replaced.

1. Run npm run lint, npm run build, npm test and npm run e2e from the frontend. The preview uses port 4281.
2. From the backend, use uv sync --locked and a fresh Compose project with a free loopback port. Run uv run --locked bash scripts/check.sh and uv run --locked pytest tests/browser_catalog.py -q. Use the expected API snapshot in [openapi.json](openapi.json).
3. For the standalone staging drill run uv run --locked bash scripts/rehearse.sh. The checkout needs the previous Git object 1da28da47d63a8816bb6b52d6ad0a44806b0adb9, Docker Compose and an available port 55489, configurable via DRILL_PORT. The script generates a fresh project and password, binds only to loopback, and removes its own temporary data on exit. The drill creates no durable backup.
4. Run the CI verification on the pushed commit. The backend workflow executes the API suite and rehearsal. Browser checks require the sibling frontend and run separately.

## API and operating notes

[0014](../migrations/versions/0014_release_indexes.py) adds four indexes on audit, engagement and workspace queues. [0015](../migrations/versions/0015_packaging_slots.py) adds versioned batch slots. All prior paths and component schemas are preserved. Paths below start at /api/v1/outlets/{outlet}. Use the existing session, CSRF header, reason and UUID command key.

- GET /packaging/schedule returns current reserved and in-review slots. POST takes batch, worker, machine, day, start_minute, end_minute and version, initially zero. Managers schedule active warehouse workers. Use Sri Lanka dates and a half-open minute interval within a day. Machines are outlet-local. A worker cannot overlap across outlets. Finishing, recalling or cancelling removes the batch from active occupancy.
- POST /warehouse/relocate takes order, source_bin and destination_bin. A stale source or insufficient combined capacity conflicts. Reserved material occupies space until release or rejection. The operations page exposes both controls to managers.
- Use the register at /pos.html?outlet=hq with a fictional shift. Expand one confirmed receipt and select Print receipt. The copy uses the server sale ID, SKU, tender breakdown and change. An unsynced offline ticket has no printable sale. The automated print test inspects a Chromium PDF at 80 mm width. It never spools a paper job.

## Rollout and rollback

Use /health/live for process checks and /health/ready for the database head and startup policy probe. Start Uvicorn with --no-access-log to avoid logging unsanitized URLs. Collect api_response events with route template, status, duration_ms and request_id. Investigate failed probes, unexpected 5xx responses, new latency regressions and differing ledger or stock counts. The probe verifies local log output. No external monitoring destination is configured.

Before a separately authorized rollout, obtain an approved staging target and business approvals, verify database backups in independent storage and rehearse using representative sizes. Plan an appropriate write pause for index creation. Drain requests before changing the head. Keep incompatible applications out of traffic. Verify the migration, readiness, account isolation, stock, ledger reconciliation and printed receipts before admitting users.

The rehearsal uses pg_dump custom format with an integrity manifest and pg_restore in a single transaction. It verifies a deliberate late-table conflict leaves no account table, compares all seeded data and the revision on a separate restored database, and checks Alembic drift and API reads. Recovery of a live system requires protected off-host retention, approved restore objectives and a tested cutover plan. Do not run the drill as a production restore.

A downgrade to 0013 drops slot data and indexes. The previous API expects exactly 0013. On rollback, stop writes and preserve the current database and any new slots. Prefer a forward correction or an independently restored compatible environment with reconciled writes. Only perform destructive rollback with explicit authorization. The disposable test database contains no real schedules.

## Remaining acceptance

Record the external staging URL and release SHA, monitor evidence, rollback result and owner approval. On the actual phone and POS hardware, exercise sign-in, offline cash, reconnect twice, single sale and stock reconciliation. Print one original and a copy using the intended printer and paper width. Inspect wrapping, identifiers, totals, change and clipping. Attach anonymized results and resolve the pending integration rows before live sign-off.
