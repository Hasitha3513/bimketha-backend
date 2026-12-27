# Section 12 · Customer engagement and outlet reports

Steps 12.02–12.05 · [Frontend 64f98f7](https://github.com/Hasitha3513/bimketha-frontend/tree/64f98f7d3f21e9fe790eafd155a5707b6f58cd26) · API 0.30.0 · Alembic 0030

Use [engagement](engagement.md) and [customer accounts](customer-account.md) with an isolated PostgreSQL database and synthetic accounts. Applies to UX-12-014, UX-12-049, UX-12-055, UX-14-005/006, UX-14-012–016, UX-15-003, UX-15-010, EXT-003/005/009 and INT-20/22/49. [D09, D10 and live approvals](decisions.md) stay open. These checks cover sandbox behavior. Live email, SMS and push delivery remain unverified. No external provider or scheduler was activated.

## 12.02 · Member operations

Open My account → Refills, gifts, community, courses & messages. Choose a live catalog pack. A plan prepares one renewal for its due date. Collection adds to the member’s bag without payment. A gift bundle uses the same explicit collection path. The linked account screen redeems an issued gift card against the customer's sandbox ledger. A balance of LKR 100 becomes LKR 75 after redeeming LKR 25.

Filter the published library by language and section. Community submissions need review. A course must be published and its original lesson or quiz must still be valid. A correct answer awards one personal certificate per course. Withdrawing the source prevents new awards. The public projection omits the answer key.

## 12.03 · Campaign delivery

Publish a localized template through independent review. In the staff view set the audience to all marketing opt-ins or one language. Schedule in device time. The server stores an absolute due time and privately pins the consent versions current at selection. Execution rechecks the scheduling manager, publication, staff grants, current account and matching opt-in revision. A change, withdrawal or later re-enrollment excludes that member from the queued audience. An existing delivery for that template and member is skipped. Publish a new template for a new message.

Member activity shows the received time, read/archive changes and consent history. Staff see aggregate delivery and skip counts, with no recipient list in the job view. Order email consent alone does not qualify a member. Delivery evidence is an actual local inbox row and the recipient's browser readback. External provider acceptance, receipt callbacks and opt-out propagation require a separately authorized provider test.

## 12.04 · Period report

GET `/api/v1/outlets/{outlet}/engagement/period?start=2026-01-01&end=2026-01-31&area=all` as manager or reviewer. Replace period with period.csv for an audited manager export. Both use [one query implementation](../app/features/engagement/analytics.py). Dates are inclusive in Asia/Colombo, up to 366 days. Empty activity groups have no detail rows. The outlet summary includes zero balances.

| Filter | Source and interpretation |
| --- | --- |
| finance | Web captures and refunds including partial refunds, plus POS sale and refund tender amounts in LKR |
| sales | Distinct payment or receipt references within each posting type, so split tender does not double-count a sale |
| outlet | Web and till net after refunds, plus combined net |
| stock | Signed physical and reserved unit changes by movement action |
| staff | Counts by kind and state at revision time, excluding employee names and documents |
| partner | Signed ledger movements by kind, separating points and LKR |

These are period flows. The lifetime report and live stock metrics remain separate. A UI-only scenario applies a fixed 5% increase to net for an equal period. CSV excludes that calculation.

## 12.05 · Search, jobs and recovery

BIM AI searches public pages, guides and recipes for the requested outlet and language, returning at most ten matching entries. It has no external model or access to member histories. A scheduled rule evaluates current metrics and reuses the alert until the condition clears. Review and resolve alerts explicitly.

Run `python -m app.workers.engagement --outlet hq` once per sweep in a disposable environment. Substitute the outlet key. Each sweep processes up to 100 due jobs, one transaction per job. The staff command route accepts schedule, run_due, stop_job and retry_job with version, key, reason and target. Schedule also accepts an offset-aware due timestamp and optional audience. Replaying an identical key returns the command receipt. Overlapping worker and manual calls serialize by outlet.

A rejected execution rolls back its effects to a savepoint. The first two failures defer by one then two minutes. The third blocks the job. Inspect execution history, restore valid access and have the scheduling manager retry, or cancel and schedule a new approved revision. Database outages roll back the transaction and require another sweep. See [job logic](../app/features/engagement/jobs.py) and [worker](../app/workers/engagement.py).

[Migration 0030](../migrations/versions/0030_engagement_schedule.py) adds nullable due_at and a partial index. Stop sweeps and reconcile queued jobs before rolling back the application. Retain the column for recovery. A schema downgrade loses due timestamps and is reserved for authorized recovery or disposable tests.

## Verification

Run `bash scripts/check.sh` and `BIMKETHA_API_BUILD=1 pytest -q 'tests/browser_catalog.py::test_storefront[club]'` after the paired API build. [API cases](../tests/test_engagement.py) cover separate consent, cross-outlet access, concurrent workers, replay, retries, course reversal, staff and partner results, refunds and export scope. [Browser actions](../tests/browser_club.mjs) and [SQL checks](../tests/browser_catalog.py) exercise the mobile customer and staff views. [Gift card tests](../tests/test_members.py) cover concurrent spends. See the [checklist](backend-checklist.md) and [API contract](openapi.json).
