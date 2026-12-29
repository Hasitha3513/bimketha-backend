# Stage M • Final business operation audit

[Evidence by ID](stage-m.csv) · [Admin outcomes](backend-business.csv) · [Release checklist](backend-checklist.html)

**Scope** — frontend 690aae1, FastAPI 0.38.0 and PostgreSQL 17 at revision 0032. This audit uses synthetic outlets only. It covers customer journeys, stored business results, independent reviews and reversals. Deployment, deletion of project data and activation of commercial settings remain on hold.

## Checklist

Each INT scenario has one primary section for counting. A scenario can exercise several modules. The last column counts existing integration scenarios, not the number of underlying tests. M.09 reconciles evidence and records outstanding checks.

| Section | Observed business result | INT |
| --- | --- | ---: |
| ✓ M.01 Customer shopping | [Catalog](../tests/test_catalog.py) and [checkout](../tests/test_checkout_center.py) checked search, publication, localized choices, guest cart merge, coupon eligibility and frozen totals. A failed checkout preserved the cart and available stock. | 16/16 |
| ✓ M.02 Order, payment and refund | [Orders](../tests/test_orders.py), [payment](../tests/test_payments.py) and [returns](../tests/test_delivery.py) covered simultaneous retries, independent payment review, failed delivery, pickup and refunds. A failed finance reversal left the return approved for retry. Restock and no-restock paths produced different stock balances. | 7/7 |
| ✓ M.03 POS and offline recovery | [Register](../tests/test_register.py) and [POS](../tests/test_pos.py) checked changed prices, offline limits, insufficient stock and shift closure. Three syncs produced one receipt and one posting. A split-tender reversal restored inventory once. Physical printing remains open. | 5/5 |
| ✓ M.04 Inventory, warehouse and manufacturing | [Supply](../tests/test_supply_desk.py), [inventory](../tests/test_inventory.py) and [capacity](../tests/test_release.py) checked purchase and bulk returns, packing loss, QC, worker and machine conflicts, traceability, bin limits and recalls. Quarantined units became available only after independent release. | 12/12 |
| ✓ M.05 Agent, franchise and wholesale | [Partner ledger](../tests/test_partners.py) and [network](../tests/test_partner_network.py) checked earning, withdrawal, dispute, settlement reversal, credit and access. Two conflicting distributor requests produced one success and one conflict. | 10/10 |
| ✓ M.06 Finance | [Reconciliation](../tests/test_finance_desk.py) checked receipt and bank mismatches, one posting on concurrent review, linked invoices, credit and period close. Changed inputs after approval prevented closing. Sandbox figures do not establish tax treatment. | 5/5 |
| ✓ M.07 Permissions and audit history | [Identity](../tests/test_identity.py), [nonposting paths](../tests/audit_workspaces.py) and [workspace outcomes](../tests/test_workspace_outcomes.py) checked outlet scope, independent review, expiry and ordered revision history. All 310 modules require a saved draft and matching first SQL revision in this run. | 4/4 |
| ✓ M.08 Cross-module consistency | [One order through return](../tests/test_stage_m.py) compared owner, outlet, quote, shipment, payment, invoice, stock, ledger, refund, audit and notification events after repeated requests. | 1/1 |
| ✓ M.09 Remaining gaps | [Evidence matching](../scripts/business_audit.py) compared the paired requirement IDs and named tests with passing results. External approvals and live checks below stay open. | 60/60 reviewed |

## Local test results

| Suite | Passed | Scope |
| --- | ---: | --- |
| Backend | 322/322 | Includes the new single-order test and six checks of the evidence tool. Ruff, mypy, OpenAPI, repeat migration and drift checks passed. |
| Nonposting audit | 1/1 | Separate exhaustive test covering 290 workflows without an Apply command. |
| Frontend tests | 304/304 | Lint and API build passed on the pinned checkout. |
| API browser cases | 29/29 | Chromium 23 including the full 310-workspace check, Firefox 3 and WebKit 3. The extra Firefox and WebKit runs cover selected journeys only. |
| Demo browser cases | 119/119 | Chromium against a separate build of the frontend checkout. These are presentation and demo checks. |

Three WebKit launches initially failed before any application interaction because the host lacked matching native libraries. The rerun used an isolated temporary launcher with Ubuntu Noble libraries and passed all three. The report uses the final disjoint runs only. No unresolved test failure was observed in this scope. The complete local run exceeds the browser selection in CI. CI now requests the full workspace SQL comparison.

## What the numbers mean

The 391 requirement IDs include 310 admin workflows and 81 customer-facing requirements. The 81 comprise 72 browser and SQL checkpoints, seven Stage E scenarios and two published UI checks. The 60 INT scenarios overlap those requirements. Do not add these counts into a system completion score.

The 310 admin outcomes include 20 direct business effects, 27 reads, 101 reference reviews and 162 review workflows. Of the 162 reviews, 24 have separate [execution paths](stage-d-actions.md). The other 138 support [assisted review](stage-i.md). An approved review alone does not execute the underlying business transaction. One test can cover multiple requirements. Matching an evidence reference confirms the scoped check, not every possible input or production configuration.

### Reconciliation example

The agent-linked order used one unit at LKR 1,600. Availability changed from nine to eight and returned to nine after an approved, restocked return. The charge and reversal used the same payment, opposite debit and credit accounts and equal amounts. Sales recognition and its reversal matched. The invoice retained its ID. The agent received LKR 80 and the buyer earned 16 points. Both balances returned to zero. SQL showed nine ordered fulfillment versions, one return audit event and one outbox event for each of pending, paid and refunded. The test exercises an isolated sandbox payment.

## Remaining gaps

| Release item | Evidence still required |
| --- | --- |
| 09.05 | Physical receipt print and reprint on the intended hardware. Browser print evidence is retained. |
| 13.03 | [Owner decisions](stage-l.md) D01–D14 remain open. No policy becomes live through these tests. |
| 13.06 | [Rollout authorization](rollout-hold.md), production target verification, recovery objectives and rollback window. |
| External checks | [Ten device and provider workflows](stage-i.md) have signed synthetic evidence. Live confirmation remains 0/10. |
| Data | [Stage K](stage-k.md) covers rehearsals. Real catalog, device queues, provenance, opening balances and actual migration remain unverified. Preserve existing records. |

Release checks remain **74/77 (96.10%)**. The last two lines describe dependencies and are not additional checklist steps.

## Repeat on fresh fixtures

Use the paired frontend and disposable database settings only. Run frontend lint, tests and the API build. Build the demonstration separately and run the Chromium suite against its preview. Never treat that preview as API evidence.

From the backend root with the disposable database configured, collect trusted local pytest results as follows. Set the paired frontend path explicitly if the repositories are elsewhere.

```sh
set -e
reports=$(mktemp -d)
export FRONTEND_DIR=../BIMKETHA-FRONTEND
PYTEST_ADDOPTS="--junitxml=$reports/backend.xml" bash scripts/check.sh
pytest -q tests/audit_workspaces.py --junitxml="$reports/nonposting.xml"
FULL_WORKSPACES=1 BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py --junitxml="$reports/browser.xml"
python -m scripts.business_audit "$FRONTEND_DIR" "$reports"/*.xml > "$reports/evidence.csv"
```

The browser run needs Chromium, Firefox, WebKit and their native dependencies. It can be split across isolated databases using disjoint test selections. Supply only final result files from the same checkout. The checker rejects skipped, failed, duplicated or missing required checks and rejects a sampled workspace run. Keep raw logs, traces and JUnit files outside Git. The public CSV contains only repository evidence references.
