# 13.04 · Opening snapshot and reconciliation

Use pseudonymous data in an isolated local sandbox. Preserve browser fixtures and the original source. The [sample](opening-sample.json) is a dry-run contract, with no authority to activate accounts, import balances, release stock or update commercial terms. Product master CSV uses the separate [catalog process](catalog-import.md).

## Source mapping

The source is a single JSON object. Record one cutoff date, nine row lists, and independently obtained controls. Use consistent external keys across files. Trim and case-fold identifiers before comparing them. Resolve IDs to newly assigned or verified destination keys during a separately authorized migration. Store the source ID to UUID crosswalk in the restricted migration workspace. Never reuse a browser identity or UUID as proof of ownership.

| Source and key | Proposed owner and mapping | Hold or reject |
| --- | --- | --- |
| outlets.code | Outlet scope for governance, inventory, POS and reporting | Duplicate or absent outlet. Match the destination scope before creating a grant |
| users.id, email | identity.accounts after a new proof of ownership | Unique pseudonyms ending in @example.invalid for tests. Never copy passwords, OTPs, sessions or linked identity proofs |
| grants.outlet, user_id | governance.outlet_grants role and expires after permission review | Unknown account or outlet, expired assignment or duplicate pair. An opening row grants no authority |
| partners.outlet, user_id, kind | partners.partner_agreements owner and kind | Missing account, incompatible scope or duplicate relationship. Terms and single-franchise ownership must be reviewed before activation |
| suppliers.outlet, id | warehouse.suppliers name and normalized identity | Repeated name or key. Resolve contact and ownership from approved master data |
| packs.outlet, sku | catalog_products slug and published catalog_packs SKU, grams per unit | A reference to the separate catalog import. Reconcile against the approved revision before cutover |
| lots.outlet, id | purchase_orders source lot, supplier, product, grams and expiry | Missing supplier or expired lot. Prove provenance, quality, receipt, cost and bin before release |
| stock.outlet, batch | packaging_batches source and SKU, inventory_balances units and reserved | Reject unknown outlet, lot or SKU, mismatched product, repeated batch, invalid reservations or excess packed mass. Reconcile reservations with open orders and stock_allocations before posting |
| balances.outlet, account | Finance opening control account with debit_cents or credit_cents | Exactly one positive side. Match debits and credits per outlet. Do not fabricate payments, invoices or finance_journals for opening figures |

Resolve branch, customer and supplier duplicates with the owner first. Financial control totals require a reviewed subledger breakdown for customer instruments, partner credit, trade receivables, payables, inventory valuation and till cash. Retain unallocated differences in the exception report. No automated ledger posting or historical order replay is included.

## Dry run

From the backend root, with the local disposable PostgreSQL environment configured, run `python -m scripts.opening`. For another pseudonymous fixture pass its path. The [validator](../scripts/opening.py) accepts only the defined fields. Duplicate errors identify the table, key columns and row numbers. Fix the source copy and rerun. Foreign keys and checks are enforced in [opening_check](../scripts/opening.sql), independently of the application schema. Any rejection rolls back. Successful normal runs roll back too.

The order of the six controls for each outlet is source grams, packed grams, physical units, reserved units, debit cents and credit cents. Include empty outlets and compare counts for every table. The sample has 12 records across nine tables, two outlets, two accounts, one assignment and one partner relationship. Sample HQ has 2,000 g received, 1,200 g packed, 12 units with two reserved and LKR 15,000 on each ledger side. Sample West has zero movement.

[Negative tests](../tests/test_opening.py) exercise duplicate email and batch reports, extra fields, expiry, invalid numeric types, missing parents, wrong outlets, product mismatch, mass, reservations and reconciliation failures. [Recovery rehearsal](../scripts/rehearse.sh) creates a dedicated Compose project, compares the rolled-back output with a fixed seed database, restores a custom-format backup into a fresh database, then compares all restored rows and totals. The temporary databases are removed on exit. The application database stays on Alembic 0030.
