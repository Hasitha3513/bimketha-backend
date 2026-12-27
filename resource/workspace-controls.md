# Section 11 · Admin review and workforce controls

Steps 11.04–11.08 · API 0.29.0 · Alembic 0029 · [Frontend 22a6aee](https://github.com/Hasitha3513/bimketha-frontend/tree/22a6aee515aa841fdc81f767cbbefb7a04ae7d47)

Applies to UX-05 through UX-15 in the [module register](workspace-decisions.csv) and integration cases INT-23, INT-30, INT-45 and INT-58. The sandbox permission model assumes existing outlet grants. [Decision D10](decisions.md) stays open for production. No deployment or real employee files are involved.

## 11.04 and 11.05 · Route by business responsibility

In the API build open `/admin.html?outlet=hq#records?module=UX-05-001`. The selector searches 310 server codes. Session identity determines maker and reviewer. Pins last until the component closes. The standalone demo retains its separate data.

| Modules | Required before approval | Outcome |
| ---: | --- | --- |
| 162 | Review evidence | Record a decision only, including dashboard observations |
| 101 | Existing business_id in the named service and outlet | Verify the UUID, applicable type and source revision again during submission and review |
| 27 | Current lookup | Review against a live source |
| 20 | Action inputs and current lookup where applicable | Apply separately, verify the resulting business row |

Nine actions use lookups, giving 36 lookups overall. Manual drafts remain possible. Create or change the underlying business object in its owning tool. A saved draft proves persistence only. See [routing](../app/features/records/routing.py) and [record lifecycle](../app/features/records/service.py).

## 11.06 · Recovery

A maker submits, another authorized actor decides, then an explicit apply returns the result ID. Retry an uncertain command with its original key and body. Read history before issuing a new command. Stale versions fail. For a supported correction, POST to `/api/v1/records/{id}/corrections/{decision}` with the current version, a new key and reason. The maker requests, an independent checker approves or denies, and the maker executes or cancels. Each step records a revision. Execution checks authorization and downstream use again.

[Correction rules](../app/features/records/corrections.py) allow 18 conditional compensations. Closed shifts and supplier master identities stay final. Rejected stock still occupies capacity until returned. Financial offsets retain original entries. When later activity makes compensation unsafe, reconcile in the owning service and keep the audit trail. No schema changes. Existing revisions, sources and work items hold all new metadata. Resolve outstanding corrections before reverting application code.

## 11.07 · Workforce

Manager operations include attendance, leave, payroll, employee linking and document registration. Binding an active staff account grants no permissions. Evidence is a category and UUID only. File upload, storage and download are outside this workflow. Reviewers see pending leave and payroll for decision. Sensitive workspace history is limited to authorized review windows for non-managers. The personal view at `workforce/mine` shows the active linked employee, their shifts, leave, document references and posted pay. Recheck the grant on each read. Manager-only workforce.csv excludes names and evidence. See [projections](../app/features/records/people.py).

## 11.08 · Reproduce acceptance

Build the paired frontend with `npm run build:api`. In a disposable PostgreSQL environment run `bash scripts/check.sh` and `FULL_WORKSPACES=1 BIMKETHA_API_BUILD=1 pytest -q 'tests/browser_catalog.py::test_storefront[workspaces]'`. The shorter CI sample includes all 46 business Reason fields. The full run compares 310 form values and first revisions with SQL, including action reason and actor. Two sessions edit UX-05-030, preserve the stale input and reload history. UX-14-012 exercises approval, apply and reversal. The browser checks both exports and invoice creation.

- [Selector and browser actions](../tests/browser_workspaces.mjs) and [database comparisons](../tests/browser_catalog.py)
- [All 20 action outcomes, references and HR scope](../tests/test_workspace_controls.py) and [duplicate and rejection cases](../tests/test_records.py)
- [API contract](openapi.json) and [checklist](backend-checklist.md)

[Admin business audit](admin-business-audit.md) · [310 workflow results](backend-business.csv). The separate business checklist distinguishes domain effects, verified reads and open evidence.
