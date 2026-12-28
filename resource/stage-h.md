# Stage H • Data and production preparation

[Release checklist](backend-checklist.md) · [Data inventory and cleanup plan](stage-h-cleanup.md) · [Workflow review](stage-h-review.csv)

**Local preparation 6/6 (100%). Production database verification remains pending.**

## Scope

Stage H covers preparation for UX-12-007 catalog imports, UX-12-054 security and backup, UX-15-006 access and INT-01 publication. The [14 production decisions](decisions.md) stay open. No existing data was removed and no deployment, real import or production connection was attempted.

| ID | Preparation | Evidence |
| --- | --- | --- |
| ✓ H.01 | Inventory and cleanup sequence | [Source inventory](stage-h-cleanup.md), read-only browser counts and database counts |
| ✓ H.02 | Product file preparation | [Empty header](catalog-template.csv), [two synthetic products](catalog-synthetic.csv), missing image and corrected import checks |
| ✓ H.03 | Database configuration review | [Offline plan](database-plan.example.json), [database checks](../scripts/db_review.py) and Docker role verification |
| ✓ H.04 | Assess 110 staff worksheets | [110 cases](stage-h-review.csv) with required evidence, candidate source and acceptance test |
| ✓ H.05 | Security and performance regression | [Identity tests](../tests/test_identity.py), [catalog controls](../tests/test_catalog_imports.py), [rehearsal](../scripts/rehearse.sh) and [Stage H tests](../tests/test_stage_h.py) |
| ✓ H.06 | Review release gates | [Rollout hold](rollout-hold.md) and 74/77 release checklist, 96.10% |

## Database findings

The disposable Docker database runs PostgreSQL 17 at Alembic 0031. The count-only transaction checks the 77 application tables against the model registry. The fixture runtime passed the role checks for schema creation, migration writes, table ownership and elevated role flags. Its internal database connection reported TLS off. The web test uses HTTPS. The two connections are separate.

Production target verification is **pending**. The current runtime supports sandbox and staging. No target endpoint, role grants, CA chain, renewal path, restore objectives or production backup was verified. Before any future rollout, add reviewed production configuration, enforce hostname and CA verification on the database connection, check the effective role against the target and rehearse restore under its actual controls. Keep rollout disabled in the meantime.

Run `python -m scripts.db_review --plan resource/database-plan.example.json` from the backend for a non-secret design check. The example is synthetic. A pass validates supplied assertions only. The plan cannot configure a deployment. Run the [paired fixture](staging.md) for the separate runtime inspection. Never put a URL, password or production data in the plan.

## Automation review

All 110 assessments preserve independent review. The implementation column now records [Stage I](stage-i.md) for all 110 rows in the sandbox. Live confirmations remain blank in the [business checklist](backend-business.csv). No new posting actions are enabled.

| Proposed treatment | Count | Required first step |
| --- | ---: | --- |
| Reporting or reconciliation | 41 | Define 26 reporting scopes and 15 financial reconciliation rules |
| Restricted lookup or document review | 30 | Confirm permissions for 10 records and versions for 20 evidence sources |
| Staff assumptions or simulation | 29 | Retain 13 sets of assumptions and 16 policy scenarios outside live posting |
| Device or provider evidence | 10 | Obtain event identity and independent acknowledgement |

## Test limits and next decisions

The local suite passed 272 backend tests, 303 frontend tests and both Chromium product journeys. [Browser checks](../tests/browser_catalog.mjs) cover storage counts, a missing image, corrected CSV, invalidated preview, independent approval and draft creation.

The local [probe](../scripts/probe.py) completed 240 requests with 12 workers. It measured 374.3 requests per second, p50 30.8 ms, p95 55.4 ms and maximum 71.6 ms across readiness and published content reads. This run measures local reads only. The restore rehearsal compared seeded records and opening controls. Browser import checks used synthetic tea and pepper in separate disposable outlets.

Release remains on hold for physical receipt printing and reprinting (09.05), owner decisions (13.03) and rollout approval (13.06). The existing 77-step denominator is unchanged. Separately verify the real target and data before requesting rollout. To undo preparation changes, revert the paired code and leave domain records intact. No migration or API change was made.
