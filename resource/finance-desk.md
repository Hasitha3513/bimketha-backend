# Section 06 · Sandbox payments, refunds and finance

[Checklist](backend-checklist.md) · [Frontend 94b3016](https://github.com/Hasitha3513/bimketha-frontend/tree/94b30167e17b086142ee5eaced357229997fd5e8) · API 0.24.0 · Alembic 0027

06.03–06.07 පියවර 5/5 සහ Section 06 පියවර 7/7 සම්පූර්ණයි. Checklist 44/77 (57.14%) සිට 49/77 (63.64%) දක්වා වැඩි විය. ඉතිරි පියවර 28යි. මේ ගණන checklist progress සඳහා පමණයි.

Scope covers UX-04-005 through 008, UX-12-011 through 013 and UX-13-001 through 004, 007 and 013 through 017. Related fixtures are INT-11, 15, 21, 30, 47 and 51 in [integrations](integrations.csv). Use synthetic fixtures only. [Decisions](decisions.md) D03, D06, D08, D10 and D13 remain open for commercial use.

## 06.03 · Manual payments

The paired storefront accepts a cash request or a transfer. For transfers, POST /api/v1/payments now requires a unique uppercase reference, receipt_total and a 4–180 character evidence note. Upgrade clients together. Earlier clients omitting either new transfer field receive 422. Do not submit bank exports or credentials. A mismatched receipt opens a case and blocks approval. Another operator can reject it. Submit a new intent with a fresh reference and key. Review and posting are separate operations and repeat posts return the existing result.

## 06.04 · Provider adapter

Sandbox success and decline use separate deterministic event IDs. Redirects cannot settle a payment. The external callback verifies a signed body and timestamp and checks the event ID, order, LKR and amount. Failures allow a new payment. Late success and mismatches enter reconciliation. The callback is a server interface and has no browser coverage mark.

## 06.05 · Reconciliation

Use /operations.html?finance&outlet=hq with an authorized test outlet. Match the reference and amount against the stored slip, invoice, payment and bank debit with customer deposit credit. Differences and cash count variances require separate resolution. The desk shows payment decisions, callback history, cash counts and finance events. Managers can inspect the latest 100 audit entries. Journal capture and refunds remain separate entries even when the statement arrives after a refund.

## 06.06 · Credits and returns

Before picking, submit a zero-based invoice line and positive integer units. Omit both to refund the remaining balance. Partial credit uses cumulative cent rounding on the frozen promotional subtotal less the eligible coupon share plus original line tax. Sandbox tax is zero. At least one pack must remain. Packaging stays on the order until a full credit. A legacy coupon invoice without frozen allocations supports full credit only. The original redemption stays consumed.

Only the credited reservations are released. Handover recognizes the outstanding sale, earns loyalty on net value and adjusts commission. Inspected returns use the remaining original lots, restock or discard them, then reverse the earned ledger entries and remaining payment once. Direct refunds cannot bypass an active pick or a pending decision.

## 06.07 · Statements and close

GET /api/v1/outlets/{outlet}/finance/statements combines posted web receipts, refunds, handovers, POS tenders, workspace postings and corrections. The trial balance nets each account. Equity includes current profit. Cash flow excludes transfers between cash accounts and unsettled sandbox clearing.

POST to the same endpoint with a key, reason and action. Managers propose a close. A different authorized reviewer approves or rejects it. A manager posts after the server checks grants and recomputes the entry set. Unresolved cases, unmatched paid transfers, pending financial records and changed entries block close. The immutable close stores cumulative totals and entry IDs through server posting time. There is no backdating. Use correct with the original closed manual journal ID and the same review sequence for a linked reversal. Web and POS corrections use their own refund workflows.

## Verification and recovery

Run scripts/check.sh against disposable PostgreSQL. See [finance cases](../tests/test_finance_desk.py), [provider tests](../tests/test_payments.py), [records](../tests/test_records.py) and [paired browser flow](../tests/browser_finance.mjs). Build the pinned frontend with npm run build:api and run BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py. The two product cases exercise the finance journey in Chromium. The general storefront cases cover Chromium, Firefox and WebKit.

Back up before upgrade. Migration 0027 expands the payment and refund tables and permits multiple linked credits. An unused schema can downgrade to 0026. New finance events, receipt evidence or valued refunds prevent downgrade because the old model cannot preserve them. Fix forward or restore a verified pre-upgrade backup in isolation. Earlier transfers without receipt evidence require investigation before closing affected books. No live provider, statutory filing or deployment is enabled.
