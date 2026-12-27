# Stage C · Reference-based admin workflows

**101/101 linked reviews verified** · [Frontend 1ff5c09](https://github.com/Hasitha3513/bimketha-frontend/tree/1ff5c09887f620ace6138d647b6664f76b788908) · API 0.31.0 · PostgreSQL 0031

The [business checklist](backend-business.csv) now has 148/310 verified workspace outcomes (47.74%). They comprise 20 business effects, 27 live reads and 101 linked reviews. The other 162 rows await assessment of their intended outcomes. The separate development checklist remains 74/77. These figures do not certify production readiness.

## What was verified

Each row below represents a manager selecting an eligible outlet record and an independent reviewer approving the resulting worksheet. Server-derived fields are listed explicitly. Other values and supporting evidence come from the operator. A review stores a decision and its calculation. Only the owning service can perform the underlying action such as a payment, release, permission grant, transfer or publication. The Apply column remains empty for all 101.

The tests used synthetic records in disposable PostgreSQL. The setup exercised actual sandbox services for the catalogue, roles, stock, transfer, POS sales and reversal, agreements, attributed sale, payment and staff operations. It also inserted synthetic lifecycle examples for partner requests, shipment variants, held or queued lots, offline receipts, finance events and content. These verify linking to an existing state. They do not test creation of every source through its own UI. The figures below are representative worksheet outputs from the SQL run. Identifiers and date-dependent countdowns are omitted.

## Operator steps and controls

1. Select the outlet and workspace. Use the Linked selector to pick the correct record. Confirm the identity and locked values. For product worksheets the primary pack is the first published pack by position. For trade credit the worksheet subtracts committed credit before outstanding invoices. Bulk delivery and supplier-return quantities are in grams.
2. Add the other observations and evidence, set a due date and supply an action reason. Save, check the calculation and submit. A manual draft can be saved without a reference.
3. A separate authorized reviewer checks the snapshot and evidence. The server resolves the source again on submission and approval. If it changed, reject or withdraw and refresh the draft. Revisions preserve prior decisions.
4. Only managers can browse reference choices. Reviewers see records subject to the existing privacy window. The browser does not enumerate private sources for reviewers. New reviews using old snapshots may need to be edited and resubmitted after the policy bundle changes.

## Implementation and recovery

[Reference resolution](../app/features/records/references.py) extends the existing GET /api/v1/outlets/{outlet}/workspaces/{code}/sources contract. Pass the selected business_id, source snapshot and worksheet fields to the records endpoint. The server re-resolves the model, outlet, subtype and locked fields. Order scope comes from its checkout quote. Shipment identity is the order UUID. The opaque version includes record state and projected values. Existing JSON snapshots and revisions require no schema migration. Roll back paired builds together, preserve approved history and refresh in-flight reviews before proceeding.

Session authentication uses PostgreSQL FOR NO KEY UPDATE so a refresh can serialize account and session edits without blocking the foreign key check on a review. The regression test checks concurrent key reads and conflicting write locks. The paired [form rules](../app/features/records/rules.cjs) accept zero refunds, outstanding invoices and payroll deductions. Commercial guidance in [D01–D14](decisions.md) is unchanged. Related [integration coverage](integrations.csv) includes INT-06, INT-11, INT-15, INT-30, INT-35, INT-45 and INT-58.

## Reproduce

Build the paired frontend with npm run build:api. On a disposable database run bash scripts/check.sh and pytest -q tests/audit_workspaces.py. [Stage C API tests](../tests/test_stage_c.py) reject cross-outlet IDs, stale snapshots, tampered values, self-approval and Apply. They check the saved result and three revision snapshots. The [browser test](../tests/browser_stage_c.mjs) runs with `BIMKETHA_API_BUILD=1 pytest -q 'tests/browser_catalog.py::test_storefront[stage-c]'`. The [fixture](../tests/browser_catalog.py) checks the resulting database state. No external deployment or production records are involved.

Local verification passed 255 backend tests and 30 frontend tests, the 290-path negative audit, the paired Chromium run for all 101 linked reviews, lint, type checks, API build, migration drift, contract snapshot and offline checklist filters. The browser run was repeated after fixing a concurrent refresh and approval deadlock.

## Results by workflow

Step numbers follow the order of the original reference-required rows.

| Done | Step | Workspace | Source | Server-bound fields | Sample reviewed result |
| --- | --- | --- | --- | --- | --- |
| ✓ | C.01 | UX-05-003 · Digital agent ID | agreement | Credential expiry, Member | ID valid for checked |
| ✓ | C.02 | UX-05-004 · Agreement | agreement | Agreement version, Renewal date | Agreement 1 valid until 2099-12-31 |
| ✓ | C.03 | UX-05-005 · Digital storefront | agreement | Store status | Affiliate storefront can receive traffic |
| ✓ | C.04 | UX-05-006 · Store customization | agreement | Store name | Remaining display slots · 0 |
| ✓ | C.05 | UX-05-011 · Assisted orders | partner request | Product, Reference, Units | Stock after assisted order · 7 units |
| ✓ | C.06 | UX-05-013 · Leads & pipeline | partner request | Lead | Weighted pipeline · 1 LKR |
| ✓ | C.07 | UX-05-014 · Follow-ups | partner request | Lead, Status, Task | Follow-up window checked |
| ✓ | C.08 | UX-05-021 · Payout history | partner request | Amount, Approved payout, Date, Reference | Payout discrepancy · 0 LKR |
| ✓ | C.09 | UX-05-022 · Statements | partner request | Amount, Date, Reference | Closing statement · 10 LKR |
| ✓ | C.10 | UX-05-025 · Bonuses | partner request | Amount, Date, Reference | Bonus due · 10 LKR |
| ✓ | C.11 | UX-05-030 · Sample requests | partner request | Product, Quantity | Samples remaining · 2 units |
| ✓ | C.12 | UX-05-032 · Territory | agreement | Responsible team, Territory code | Territory does not conflict |
| ✓ | C.13 | UX-06-004 · Agreement & renewal | agreement | Agreement, Effective date, Expiry date | Franchise term checked |
| ✓ | C.14 | UX-06-005 · My outlets | agreement | Manager, Outlet | Sales per trading day · 1 LKR |
| ✓ | C.15 | UX-06-006 · New outlet application | partner request | Location, Outlet name | Funding headroom · 0 |
| ✓ | C.16 | UX-06-007 · Territory & location | agreement | Responsible team | Territory range left · 0 km |
| ✓ | C.17 | UX-06-010 · Attendance | work item | Date, Employee, Status | Shift length · 1 hours |
| ✓ | C.18 | UX-06-013 · Retail pricing | product | Product | Price floor headroom · 0 |
| ✓ | C.19 | UX-06-016 · Purchase orders | purchase | PO, Status, Supplier, Total | Credit after purchase · 600 LKR |
| ✓ | C.20 | UX-06-017 · Goods received | purchase | Batch, Ordered quantity, PO | 1,190 g still due in the worksheet |
| ✓ | C.21 | UX-06-020 · Stock adjustments | movement | Batch, Batch units, Quantity, SKU | Stock after shrinkage · 5 units |
| ✓ | C.22 | UX-06-021 · Stock transfers | movement | Destination, Free units, Quantity, SKU, Source | Transfer of 1 unit confirmed |
| ✓ | C.23 | UX-06-022 · Damage & returns | movement | Batch, Delivered units, Quantity | Good units retained · 5 units |
| ✓ | C.24 | UX-06-026 · Retail orders | order | Customer, Payment, Receipt, Status, Total | Retail order balance · 0 LKR |
| ✓ | C.25 | UX-06-027 · Click & collect | shipment | Customer, Order, Status, Total | Collection authorised |
| ✓ | C.26 | UX-06-028 · Local fulfillment | shipment | Details, Event | Stops available · 0 |
| ✓ | C.27 | UX-06-035 · Fees & royalties | partner request | Amount, Date, Reference | Royalty payable · 1 LKR |
| ✓ | C.28 | UX-06-036 · Settlements | partner request | Amount, Date, Reference | Net franchise settlement · 0 LKR |
| ✓ | C.29 | UX-06-044 · Document center | work item | Document, Status, Type, Version | Document validity checked |
| ✓ | C.30 | UX-07-004 · Billing terminal | shift | Operator, Outlet, Terminal | Gross basket · 100 LKR |
| ✓ | C.31 | UX-07-009 · Agent attribution | receipt | Agent code, Order reference | Independent referral |
| ✓ | C.32 | UX-07-012 · Cash payment | receipt | Amount, Cash tendered, Receipt | Change to return · 0 LKR |
| ✓ | C.33 | UX-07-013 · Card & QR payment | receipt | Amount, Receipt | Terminal payment variance · 0 LKR |
| ✓ | C.34 | UX-07-014 · Split payment | receipt | Amount, Bill total, Card portion, Cash portion, QR portion, Receipt | Unallocated amount · 0 LKR |
| ✓ | C.35 | UX-07-016 · Receipt preview | receipt | Amount, Issued date, Net purchases, Receipt tax, Reference | Receipt total · 3,200 LKR |
| ✓ | C.36 | UX-07-017 · Payment success | receipt | Reference | Payment confirmed once |
| ✓ | C.37 | UX-07-019 · Returns & exchanges | receipt | Receipt, Returnable quantity | Returnable balance · 1 units |
| ✓ | C.38 | UX-07-023 · Shift report | shift | Date, Gross takings, Reference, Returns | Net shift takings · 3,200 LKR |
| ✓ | C.39 | UX-07-025 · Offline mode & sync | receipt | Terminal, Transaction | Offline conflicts · 0 |
| ✓ | C.40 | UX-07-027 · Sales history | receipt | Cashier, Date, Receipt, Refunded to date, Total | Net receipt value · 3,200 LKR |
| ✓ | C.41 | UX-07-028 · Click & collect | shipment | Customer, Order, Pickup, Status, Total | Order ready for handover |
| ✓ | C.42 | UX-08-002 · Bulk product master | product | Location, SKU | Standard lot weight · 10,000 g |
| ✓ | C.43 | UX-08-003 · Supplier batches | purchase | Batch, Expiry date, Supplier, Weight | Incoming batch life checked |
| ✓ | C.44 | UX-08-004 · Internal batch creation | batch | Expiry, Product, Received kg, Supplier batch | Internal lot quantity · 1,200 g |
| ✓ | C.45 | UX-08-005 · Batch genealogy | batch | Batch, Child batch, Expiry date, Parent batch, Supplier, Weight | Parent linked to finished batch |
| ✓ | C.46 | UX-08-006 · Bulk stock | purchase | Bulk grams, Location, Reserved grams, SKU | Free bulk · 170 g |
| ✓ | C.47 | UX-08-009 · Packaging specifications & BOM | product | Grams per pack, Product | BOM material demand · 1,000 g |
| ✓ | C.48 | UX-08-011 · Packaging orders | batch | Order, Pack size, Planned units, Source batch, Status | Unfinished units · 8 units |
| ✓ | C.49 | UX-08-014 · Staff assignments | batch | Order, Planned output, Status | Output per operator · 0.9 packs |
| ✓ | C.50 | UX-08-015 · Packaging workbench | batch | Batch, Planned packs, Waste | Outstanding packs · 8 units |
| ✓ | C.51 | UX-08-016 · Actual output & consumption | batch | Batch, Good grams, Input grams, Reject grams, Returned grams, Waste, Waste grams | Unaccounted mass · 0 g |
| ✓ | C.52 | UX-08-017 · Finished stock conversion | batch | Batch, Expiry date, Packed units, Rejected units, Supplier, Weight | Cost per released unit · 1.11 LKR |
| ✓ | C.53 | UX-08-020 · Wastage & yield | batch | Batch, Input kg, Lost kg, Waste | Net yield · 87.379 % |
| ✓ | C.54 | UX-08-021 · Variance management | batch | Actual kg, Order | Mass variance · 0 % |
| ✓ | C.55 | UX-08-022 · Quality inspection | batch | Batch | Defect headroom · 0 |
| ✓ | C.56 | UX-08-023 · Batch release | batch | Batch, Finished expiry, Source expiry | Within parent shelf life |
| ✓ | C.57 | UX-08-024 · Quarantine | batch | Affected quantity, Location, SKU | Units awaiting isolation · 0 units |
| ✓ | C.58 | UX-08-025 · Shelf life | batch | Location, SKU, Use by | Shelf life checked |
| ✓ | C.59 | UX-08-026 · Product recall | batch | Lot, Traceable units | Untraced recall stock · 0 units |
| ✓ | C.60 | UX-09-010 · Finished goods | batch | Location, Released units, Reserved units, SKU | Sellable units · 4 units |
| ✓ | C.61 | UX-09-013 · Pick pack dispatch | shipment | Details, Event, Manifest quantity | Dispatch discrepancy · 0 units |
| ✓ | C.62 | UX-09-015 · Stock adjustment | movement | Batch, Current quantity | Quantity after write-off · 4 units |
| ✓ | C.63 | UX-09-018 · Supplier returns | purchase | Batch, Receipt quantity, Supplier | 1,190 g retained in the worksheet |
| ✓ | C.64 | UX-10-002 · Business onboarding | partner request | Business name, Documents | Trade buyer cleared |
| ✓ | C.65 | UX-10-003 · Wholesale catalog | product | List price, Price, Product | Wholesale unit price · 1,800 LKR |
| ✓ | C.66 | UX-10-004 · Bulk ordering | partner request | Minimum order, Ordered units, Product, Reference, Units | Units above minimum · 1 |
| ✓ | C.67 | UX-10-006 · Credit accounts | agreement | Credit facility, Outstanding invoices, Reference | Remaining facility · 990 LKR |
| ✓ | C.68 | UX-10-007 · Distributor territories | agreement | Assigned region, Responsible team | Territory available |
| ✓ | C.69 | UX-10-008 · Distributor orders | partner request | Distributor, Order, Status, Total | Remaining payload · 0 kg |
| ✓ | C.70 | UX-10-012 · Distribution settlements | partner request | Amount, Date, Gross remittance, Reference | Distributor settlement · 0 LKR |
| ✓ | C.71 | UX-11-002 · Order routing | shipment | Order, Status, Stock location | Routing saving · 0 LKR |
| ✓ | C.72 | UX-11-005 · Driver assignments | shipment | Order, Status | Free vehicle capacity · 0 units |
| ✓ | C.73 | UX-11-006 · Live tracking | shipment | Responsible team | Tracking validity · 0 minutes |
| ✓ | C.74 | UX-11-008 · Failed delivery | shipment | Order | Retry window checked |
| ✓ | C.75 | UX-11-009 · COD reconciliation | shipment | Amount, Expected COD, Reference | COD discrepancy · 0 LKR |
| ✓ | C.76 | UX-11-010 · Return to origin | shipment | Details, Dispatched units, Event | Outstanding RTO quantity · 0 units |
| ✓ | C.77 | UX-12-005 · Users & roles | staff grant | Role, Scope, Status, User | Role approved independently |
| ✓ | C.78 | UX-12-007 · Products & variants | product | Location, Parent SKU, SKU, Variant SKU | Distinct variant confirmed |
| ✓ | C.79 | UX-12-010 · Orders command center | order | Order, Payment, Requested lines, Status | Unallocated order lines · 0 lines |
| ✓ | C.80 | UX-12-012 · Online payment transactions | payment | Amount, Date, Merchant payment ID, Reference | Capture linked to merchant record |
| ✓ | C.81 | UX-12-019 · Agent applications | partner request | Reference, Requested change | Agent ready for agreement |
| ✓ | C.82 | UX-12-021 · Agent agreement | agreement | Agent, Expiry, Version | Agreement renewal countdown checked |
| ✓ | C.83 | UX-12-022 · Agent storefront moderation | agreement | Reference | Agent storefront cleared |
| ✓ | C.84 | UX-12-023 · Sales attribution | order | Order, Rule version, Status, Tracked agent | Sales attribution verified |
| ✓ | C.85 | UX-12-029 · Franchise applications | partner request | Reference, Requested change | Application capital margin · 0 |
| ✓ | C.86 | UX-12-031 · Outlet control | agreement | Manager, Outlet | Revenue per stocked unit · 1 LKR |
| ✓ | C.87 | UX-12-032 · Franchise settlement | partner request | Amount, Date, Reference | Outlet remittance · 25 LKR |
| ✓ | C.88 | UX-12-038 · POS refund review | receipt | Original POS sale, Reference, Requested return | Sale balance after return · 0 LKR |
| ✓ | C.89 | UX-12-044 · Visual CMS builder | content | Title | Broken links · 0 |
| ✓ | C.90 | UX-12-047 · HR & payroll | work item | Amount, Employee, Pay period, Payroll deductions, Status | Net pay · 100 LKR |
| ✓ | C.91 | UX-12-048 · Document vault | work item | Document, Owner, Status, Version | Vault retention remaining checked |
| ✓ | C.92 | UX-13-007 · Bank reconciliation | finance event | Amount, Date, Reference, Statement amount | Unmatched bank value · 0 LKR |
| ✓ | C.93 | UX-13-009 · Expenses & petty cash | finance event | Amount, Date, Reference | Cash after expense · 0 LKR |
| ✓ | C.94 | UX-13-018 · Agent commission payout | partner request | Payout requested, Reference, Requested change | Unpaid commission · 0 LKR |
| ✓ | C.95 | UX-13-019 · Franchise settlement | partner request | Amount, Date, Reference | Net settlement due · 0 LKR |
| ✓ | C.96 | UX-13-022 · Settlement disputes | partner request | Amount, Case, Partner, Status | Amount in dispute · 0 LKR |
| ✓ | C.97 | UX-14-010 · CMS homepage | content | Title | Translation gaps · 0 |
| ✓ | C.98 | UX-14-011 · Content preview & publish | content | Title | Content ready for publishing |
| ✓ | C.99 | UX-14-013 · Training library | content | Course | Published lesson coverage · 100 % |
| ✓ | C.100 | UX-15-003 · Knowledge base | content | Category, Question | Helpfulness · 100 % |
| ✓ | C.101 | UX-15-006 · Role & permissions | staff grant | Role, Scope, Status | Separation of duties checked |
