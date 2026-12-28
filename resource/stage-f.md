# Stage F • Admin worksheet checks

[138 individual checks](stage-f.csv) · [Business filters](backend-checklist.html) · [Integration audit](system-audit.html)

The 162 Stage D workflows include 24 with a separate execution step. Stage F covers the other 138. All 138 support a server preview before saving. This is 100% of the review scope. It does not authorize a transaction.

| Check | Coverage | Evidence |
|---|---:|---|
| ✓ Preview and review using staff evidence | 138/138 | [Browser journeys](../tests/browser_stage_d.mjs) |
| ✓ Optional outlet evidence | 28/138 (20.29%) | 73 field mappings across eight sources |
| ✓ Staff evidence required without automatic matching | 110/138 (79.71%) | Each row identifies the input and reason in the CSV |
| ✓ Recheck authority, stale values and approval | 28 linked journeys plus negative cases | [PostgreSQL tests](../tests/test_stage_f.py) |

Outlet evidence covers agent agreements (6), registers (6), published packs (4), released batches (4), stock (3), POS totals (3), the delivery queue (1) and open purchases (1). Across 310 admin workflows, 20 Apply actions, 27 live reads, 101 references, 24 executions and 28 assisted reviews give 200/310 (64.52%) with an action or system evidence option. Only 44 are classified as business actions. Staff must still confirm external evidence, reporting periods, physical counts and policy assumptions.

## Reproduce locally

1. Use the adjacent frontend at `b3b6fbb` and run `npm run build:api`. Use a disposable migrated PostgreSQL 17 database and Chromium.
2. From the backend run `pytest -q tests/test_stage_f.py` and `FULL_WORKSPACES=1 BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py -k 'stage-d or stage-f or followups'`. Fixtures use synthetic data.
3. As an outlet manager open UX-06-018. Choose stock before entering observations. Check worksheet shows the outcome and distinguishes outlet fields from staff inputs. Zero reserved units are valid. A discrepancy with selected stock puts the worksheet on hold. Editing clears the preview. An independent reviewer must check the evidence.
4. With external evidence only, confirm no outlet verification is claimed. Use approval references without entering a PIN.

## Compatibility and release

API 0.34.0 adds manager-only POST `/api/v1/outlets/{outlet}/workspaces/{code}/preview`. Send fields and an optional source. The response includes allowed, summary, verified_fields, supplied_fields and policy_version. Preview writes no record. Save, submit and approve revalidate linked data. An older policy digest is accepted only for a recognized predecessor with an otherwise identical assessment.

Revision 0031 already stores the snapshot and assessment. No schema change is needed. For rollback pause affected reviews, restore the paired builds, retain signed records and recheck outstanding drafts before resuming. Release gates remain 74/77 (96.10%). Physical receipt verification, business owner decisions and rollout approval remain open. No deployment.
