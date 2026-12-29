# Admin business operations audit

[Stage M business audit](stage-m.md) · [Current evidence by ID](stage-m.csv)

**Workflows inspected 310/310. Verified workspace outcomes 310/310 (100%).** [Stage D](stage-d.md) verified 162 manual reviews, including 24 proposals with [verified separate actions](stage-d-actions.md). [Stage C](stage-c.md) verified 101 linked reviews. [Stage B](stage-b.md) verified 19 live reviews. [Stage A](stage-a.md) verified five additional outcomes with frontend [4f9d96e](https://github.com/Hasitha3513/bimketha-frontend/tree/4f9d96ed4bf260d9efbf9691b1c989f92cef40e5), API 0.31.0 and Alembic 0031. The initial audit used synthetic records, the [paired frontend f093ac2](https://github.com/Hasitha3513/bimketha-frontend/tree/f093ac21599626fddd31d34b3ab0576fb14b8013), the backend at 9526170 plus audit tests, API 0.30.0 and disposable PostgreSQL at Alembic 0030. No deployment or production changes.

Open [Business · 310](backend-checklist.html) in a browser or filter [the full CSV](backend-business.csv) by area and evidence class. Expand a workflow to see its task, observed result, next check, desk, source, test and correction rules. Select **Complete** for business outcomes or **Apply verified** for execution evidence. Empty cells remain unchecked.

## How to read the numbers

The register distinguishes business effects, live reads, linked reviews and manual decisions. A linked review requires a valid same-outlet source, server-controlled values, an independent approval with evidence and a verified persisted decision. Domain execution is counted separately in Apply verified. For reads we checked a known fixture, saved its actual source, independently reviewed it, reopened the SQL snapshot and confirmed that Apply was rejected. For actions we verified database effects and inspected subsequent operations where the receipt alone only established an intermediate step.

Every module passed the browser draft and first revision check. Stages C and D additionally exercised forms, submission and approval in two Chromium sessions and checked all three SQL revisions. Final clicks in all 310 original screens were not exercised. The percentage describes the strict evidence threshold for these workflows. It cannot measure how much of the entire application is implemented. The 20 Apply cases and 24 separate Execute cases have distinct evidence. Execute includes verification and sandbox actions. The remaining 266 are reads or reviews.

| Evidence class | Rows | Complete | Pending | Finding |
| --- | ---: | ---: | ---: | --- |
| Business effect | 20 | 20 | 0 | Results cover register shifts, supply, postings, training and support. |
| Verified read | 27 | 27 | 0 | 8 prior checks and 19 reviewed live calculations or evidence checks. |
| Verified reference | 101 | 101 | 0 | Reviewed snapshots across 15 reference types. Domain posting remains separate. |
| Verified review | 162 | 162 | 0 | 111 calculations, 27 decisions and 24 proposals. Manual evidence attested by a second user. |
| **Total** | **310** | **310** | **0** | **All 20 explicit actions have receipts. 20/20 meet the broader outcome check.** |

These categories are disjoint. The [routing register](workspace-decisions.csv) has 36 lookup mappings. Nine are already included in the 20 actions. The other 27 have verified read outcomes. Existing technical evidence for the 391 requirements, the 77 development steps and production decisions remain separate.

## Results by area

| Area | Audited | Verified | Open | Verified share |
| --- | ---: | ---: | ---: | ---: |
| Marketing agent | 39 | 39 | 0 | 100% |
| Franchise member | 47 | 47 | 0 | 100% |
| Outlet POS | 33 | 33 | 0 | 100% |
| Bulk & packaging | 34 | 34 | 0 | 100% |
| Warehouse & procurement | 22 | 22 | 0 | 100% |
| Wholesale & distribution | 13 | 13 | 0 | 100% |
| Delivery & fulfillment | 10 | 10 | 0 | 100% |
| Head office ERP | 59 | 59 | 0 | 100% |
| Finance & settlement | 23 | 23 | 0 | 100% |
| Marketing & academy | 16 | 16 | 0 | 100% |
| Support & governance | 14 | 14 | 0 | 100% |

## Stage A results

[Five verified workflows, evidence and correction steps](stage-a.md)

## Stage B results

[19 verified live reviews and reproducible evidence](stage-b.md)

## Stage C results

[101 verified reference workflows, field mappings and test results](stage-c.md)

## Stage D results

[162 manual reviews, independent decisions and follow-up actions](stage-d.md). This count covers the worksheet outcome. The [separate action register](stage-d-actions.md) covers all 24 proposals through a fourth revision and checks the relevant domain result.

## Local checks

The initial backend suite passed 241 tests. Ruff, formatting, strict mypy, Alembic head and drift checks and the OpenAPI snapshot passed. Separate runs passed the full 310-module Chromium and PostgreSQL draft comparison and the 290-path negative audit. The offline checklist passed its Chromium filter and detail checks. All four HTML tables matched their CSV files.

## Reproduce

1. Build the paired frontend with `npm run build:api`. Run `FULL_WORKSPACES=1 BIMKETHA_API_BUILD=1 pytest -q 'tests/browser_catalog.py::test_storefront[workspaces]'` on the backend for the [browser path](../tests/browser_workspaces.mjs) and [SQL comparison](../tests/browser_catalog.py).
2. Run `pytest -q tests/audit_workspaces.py` separately for the [290 non-posting paths](../tests/audit_workspaces.py). This exhaustive audit is outside the default pytest collection.
3. Run `bash scripts/check.sh` with disposable PostgreSQL. The [action tests](../tests/test_workspace_controls.py) verify all four revisions and the business row before any correction. [Operations tests](../tests/test_records.py) check independent posting, [read tests](../tests/test_workspace_outcomes.py) verify the eight reads and checklist integrity, and [learning tests](../tests/test_engagement.py) verify publication and attempts.
4. In the offline checklist verify the four tabs, status filters, area filter, workflow search, expanded evidence and CSV link. For the business tab expect 310 checked and 0 unchecked. The Apply filter should show 20 and Stage D execution should show 24.
