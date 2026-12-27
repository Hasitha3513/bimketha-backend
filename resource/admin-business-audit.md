# Admin business operations audit

**Workflows inspected 310/310. Verified business outcomes 28/310 (9.03%). Open evidence 282/310 (90.97%).** [Stage A](stage-a.md) verified five additional outcomes with frontend [4f9d96e](https://github.com/Hasitha3513/bimketha-frontend/tree/4f9d96ed4bf260d9efbf9691b1c989f92cef40e5), API 0.31.0 and Alembic 0031. The initial audit used synthetic records, the [paired frontend f093ac2](https://github.com/Hasitha3513/bimketha-frontend/tree/f093ac21599626fddd31d34b3ab0576fb14b8013), the backend at 9526170 plus audit tests, API 0.30.0 and disposable PostgreSQL at Alembic 0030. No deployment or production changes.

Open [Business · 310](backend-checklist.html) in a browser or filter [the full CSV](backend-business.csv) by area and evidence class. Expand a workflow to see its task, observed result, next check, desk, source, test and correction rules. Select **Complete** for business outcomes or **Apply verified** for execution evidence. Empty cells remain unchecked.

## How to read the numbers

A check requires evidence for an individual workspace result in its owning service, or a verified read where the requested task is a check of current data. For reads we checked a known fixture, saved its actual source, independently reviewed it, reopened the SQL snapshot and confirmed that Apply was rejected. For actions we verified database effects and inspected subsequent operations where the receipt alone only established an intermediate step.

Every module passed the browser draft and first revision check. The other assertions use API and SQL tests. Final clicks in all 310 original screens were not exercised. The percentage describes the strict evidence threshold for these workflows. It cannot measure how much of the entire application is implemented. A blank can mean a separate service already performs the operation, a review-only requirement needs confirmation, or further implementation is needed. A zero for an area means none of its workspace outcomes met this threshold. Related service tests are retained for investigation.

| Evidence class | Rows | Complete | Pending | Finding |
| --- | ---: | ---: | ---: | --- |
| Business effect | 20 | 20 | 0 | Results cover register shifts, supply, postings, training and support. |
| Verified read | 8 | 8 | 0 | Attributed order, till assignment, two stock counts and four accounting checks. |
| Source only | 19 | 0 | 19 | Live data returned. The remaining task or calculation needs its own evidence. |
| Reference required | 101 | 0 | 101 | Unknown IDs and submissions without references were blocked. A successful linked business journey remains unverified per module. |
| Review only | 162 | 0 | 162 | Independent approval persisted. Self-approval and Apply were blocked. Confirm the intended end state before adding a transaction. |
| **Total** | **310** | **28** | **282** | **All 20 explicit actions have receipts. 20/20 meet the broader outcome check.** |

These categories are disjoint. The [routing register](workspace-decisions.csv) has 36 lookup mappings. Nine are already included in the 20 actions. The remaining 27 comprise eight verified reads and 19 source-only workflows. Existing technical evidence for the 391 requirements, the 77 development steps and production decisions remain separate.

## Results by area

| Area | Audited | Verified | Open | Verified share |
| --- | ---: | ---: | ---: | ---: |
| Marketing agent | 39 | 2 | 37 | 5.13% |
| Franchise member | 47 | 2 | 45 | 4.26% |
| Outlet POS | 33 | 4 | 29 | 12.12% |
| Bulk & packaging | 34 | 2 | 32 | 5.88% |
| Warehouse & procurement | 22 | 4 | 18 | 18.18% |
| Wholesale & distribution | 13 | 1 | 12 | 7.69% |
| Delivery & fulfillment | 10 | 0 | 10 | 0.00% |
| Head office ERP | 59 | 0 | 59 | 0.00% |
| Finance & settlement | 23 | 10 | 13 | 43.48% |
| Marketing & academy | 16 | 2 | 14 | 12.50% |
| Support & governance | 14 | 1 | 13 | 7.14% |

## Stage A results

[Five verified workflows, evidence and correction steps](stage-a.md)

Next, test the 19 live-source tasks with fresh and stale inputs. For the 101 references, follow a valid same-outlet object from the named desk, verify its version and result, and reject another outlet’s object. For the 162 reviews, establish whether a recorded decision is the final deliverable. Where it is, verify the decision evidence against its source. Preserve read-only dashboards. Do not create duplicate financial or inventory postings just to obtain a check mark.

## Local checks

The initial backend suite passed 241 tests. Ruff, formatting, strict mypy, Alembic head and drift checks and the OpenAPI snapshot passed. Separate runs passed the full 310-module Chromium and PostgreSQL draft comparison and the 290-path negative audit. The offline checklist passed its Chromium filter and detail checks. All four HTML tables matched their CSV files.

## Reproduce

1. Build the paired frontend with `npm run build:api`. Run `FULL_WORKSPACES=1 BIMKETHA_API_BUILD=1 pytest -q 'tests/browser_catalog.py::test_storefront[workspaces]'` on the backend for the [browser path](../tests/browser_workspaces.mjs) and [SQL comparison](../tests/browser_catalog.py).
2. Run `pytest -q tests/audit_workspaces.py` separately for the [290 non-posting paths](../tests/audit_workspaces.py). This exhaustive audit is outside the default pytest collection.
3. Run `bash scripts/check.sh` with disposable PostgreSQL. The [action tests](../tests/test_workspace_controls.py) verify all four revisions and the business row before any correction. [Operations tests](../tests/test_records.py) check independent posting, [read tests](../tests/test_workspace_outcomes.py) verify the eight reads and checklist integrity, and [learning tests](../tests/test_engagement.py) verify publication and attempts.
4. In the offline checklist verify the four tabs, status filters, area filter, workflow search, expanded evidence and CSV link. For the business tab expect 28 checked and 282 unchecked. The Apply filter should show 20.
