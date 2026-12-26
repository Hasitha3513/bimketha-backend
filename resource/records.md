# P10 admin and operations

API 0.10.0 and the [operations client](https://github.com/Hasitha3513/bimketha-frontend/commit/3f500b2e3a1e109804edf4e0078a71db19b4d82f) use fictional accounts, evidence and transactions. D10 permissions and the other [production decisions](decisions.md) remain open. Do not enter live OTPs, bank details, employee data or customer information. Evidence is a short text reference. This phase has no attachment storage, bank transfers, payroll disbursement or live commercial publication.

Sign in at /catalog.html?outlet=hq and choose Support and operations. Substitute your outlet for hq. The English page at /operations.html?outlet=hq&code=UX-09-002 opens Suppliers. Choose a workspace, fill the named fields, optional source, action inputs, assignee, due date, evidence and reason. Save the draft and open the queue row to submit. Use another authorized account to review, then return to the maker for Apply. A member without staff access can create and read their own tickets. The local demo remains isolated.

## Runtime and contracts

Use the [foundation setup](foundation.md), PostgreSQL and Node 24 on PATH for the FastAPI process. Install Node on the server running FastAPI. No frontend checkout or npm install is needed in the running backend. The checked-in rules.cjs contains a reviewed snapshot of pure workspace policies. Each assessment starts Node with a five second timeout, passes data through stdin and uses the server date in Asia/Colombo. A missing evaluator fails closed with 503. Review throughput before production scaling.

When policies change, review the sibling frontend source, install its locked dependencies, then run node scripts/sync_workspaces.cjs from the backend root. Inspect the changes to rules.cjs, directory.json and tests/workspaces.json. Only the tests consume synthetic vectors. Rerun both suites. Existing drafts must be reassessed after a policy digest change. Withdraw a submitted record before editing it. Archive an obsolete approval and submit a fresh record.

Use [authenticated sessions and CSRF](identity.md) with the [OpenAPI contract](openapi.json). Paths below are relative to /api/v1. Use a UUID key and reason for each command. Repeat an identical command with the same key after a lost response. Changed input with that key conflicts. Every transition requires the current integer version.

| Resource | Operation |
| --- | --- |
| /outlets/{outlet}/workspaces | GET the 310 indexed forms with field kinds, options, evidence prompts, source and action capabilities |
| /outlets/{outlet}/workspaces/{code}/sources | GET available scoped source snapshots. Pass one whole snapshot and its matching named values. A changed or unavailable source conflicts |
| /outlets/{outlet}/records | GET the queue, optionally filtered by code. POST a draft with every named field as a string, optional blanks, options, due, evidence and optional assignee and source |
| /records/{id}/edit, /submit, /withdraw, /review, /apply, /archive, /restore | POST each suffix under /records/{id}. Review uses decision approve or reject. Edit accepts a complete revision of a draft or rejected record |
| /records/{id}/history | GET immutable snapshots with actor, reason, action and UTC time |
| /outlets/{outlet}/records.csv | GET an audited manager export, optionally by code. Each line contains one field. Formula prefixes are escaped |
| /outlets/{outlet}/tickets | POST ticket with subject and message. GET only the caller's tickets for this outlet |
| /outlets/{outlet}/operations | GET staff items. POST invoice, bill, shift, leave, payroll or an item decision with item and version |

Managers create records. A manager or reviewer distinct from the maker can review. Selecting another assignee restricts review to that person. Assigning yourself keeps independent review open to other authorized reviewers. A hold allows editing. Submission requires evidence, a passing assessment and the action inputs. Manual drafts work on all screens. The nine combined capabilities need a current linked source before submission. Review never posts. Apply rechecks active grants, assessment, source and version. Only the maker executes, except receipt inspection where the reviewer executes and the warehouse also checks receiver independence.

## Explicit effects

- UX-05-031 and UX-10-005 prepare draft quotes using the English product name, slug, sku, ISO valid date, integer discount percentage, freight and consent Confirmed. The active catalog price must match the reviewed total.
- UX-06-009 creates a staff application using the outlet key and daily rate. Hire and exit change workforce status without granting system access. Schedule one shift or leave per active employee and day. Present and absent require a due shift. Leave requires independent approval or denial. Payroll uses present days times daily rate plus extra less deductions. Pending and posted payroll lock the employee month.
- UX-07-003, UX-07-021 and UX-07-022 use the [register](pos.md) and the signed-in cashier. Configure the outlet and terminal first.
- UX-09-002, UX-09-006, UX-09-007, UX-09-008 and UX-08-013 use [supply services](inventory.md). Use the supplier UUID, product slug, grams per unit and unique PO reference. Receive the full order into a configured bin. Reserve an inspected lot with batch, sku, waste and rejects.
- UX-13-004 submits a balanced journal. UX-13-005, UX-13-006 and UX-13-008 reserve posted invoice or bill balances. Denial releases the reservation. UX-13-010 submits an asset purchase. UX-13-012 sets a monthly centre budget. These supplementary sandbox books include posted web and till entries in trial totals. Financial items require a separate independent approval and manager post. No automated depreciation runs or statutory reports are generated.
- UX-14-012 and UX-14-014 produce lesson and quiz drafts for P11. UX-15-002 resolves a linked member ticket once. The ticket owner cannot act as maker or reviewer for their reply.

## Verification and recovery

[Workspace coverage](workspaces.csv) measures the record engine. All 310 rules have positive and malformed vectors and an API draft round trip. The 36 lookup routes, 20 explicit actions and nine overlaps are checked in [test_records.py](../tests/test_records.py). A record-only approval preserves the decision. It does not implement every business tool named by a form. [Integration coverage](integrations.csv) adds INT-23 and INT-30. Broader delegation scenarios remain pending. The optional [browser test](../tests/browser_catalog.py) uses the built sibling client, HTTPS Chromium, two staff sessions and supplier history.

Run uv run --locked bash scripts/check.sh against disposable PostgreSQL. Build the frontend and run uv run --locked pytest tests/browser_catalog.py -q separately. [Migration 0012](../migrations/versions/0012_workspace_records.py) adds workspace_records, workspace_revisions and operations_items. It protects history and posted entries, permitting versioned outstanding balance changes. Upgrade to head and check for drift. Roll back the client and API first, retaining the additive tables. Downgrading to 0011 destroys P10 records and cannot undo applied warehouse or POS actions. Use downgrade only for disposable rehearsals or an explicitly authorized recovery after backup and reconciliation.
