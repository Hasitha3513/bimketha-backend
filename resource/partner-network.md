# Section 10 · Agents, franchises and wholesale

[Checklist](backend-checklist.md) · [Frontend ab40f75](https://github.com/Hasitha3513/bimketha-frontend/tree/ab40f7565ecf3b145589a539b6f4fa09736d4658) · [API 0.28.0](openapi.json) · Alembic 0029

This extends the [partner portal](partners.md). The main screens are UX-03-025–027, UX-05-002–006, 011, 013–019, 021, 025, 030, 032, UX-06-004–007, 035, 037, UX-10-002, 004–008, UX-12-019–023, 026, 029–031 and UX-13-018. Related [integration checks](integrations.csv) include INT-13, 15, 17, 37, 40–42 and 55–57. [D01–05, D09–10 and D13–14](decisions.md) remain open. Sandbox credit, earnings and settlements authorize no external transfers or live commercial terms.

## 10.03 · Applications and contracts

Open /partners.html?outlet=hq as the applicant. Use a fictional identity evidence UUID, business name, territory code and agreement revision, starting at zero. The evidence is a reference for manual review. No identity file is uploaded or verified by an external service. An independent reviewer approves and posts the application. No access is granted yet. A manager selects the verified application, proposes the commercial terms and dates, and an independent reviewer approves and posts the agreement. Renewal uses the current revision. A new revision requires fresh profile moderation. A single active franchise owner is allowed per outlet. Suspend an old franchise before changing owners.

Legacy staff-originated agreements without an application remain supported for existing fixtures. Application-based profiles stay private until an owner submits a display name and a reviewer posts it. Changes reference the previous publication. The public storefront excludes owner, evidence and private terms. Suspension or expiry blocks protected activity. Owners retain their request history.

## 10.04 · Agent work

Create a lead with buyer UUID and follow-up date. The server binds the lead to an active agent, outlet and exact territory code. Follow-ups append to the lead. Won and lost leads close the pipeline. A sample request binds the lead, published pack and quantity. Approval alone has no stock effect. Posting issues eligible lots and a separately reviewed return restores those lots once. For a handoff, the buyer places the matching order using the approved link. Attributed sales expose order ID, date, status, quoted value and original benefit. Use the ledger for actual earnings and reversals.

## 10.05 · Sandbox reconciliation

Once approved, [D04](d04.md) governs clearing, holds and withdrawal posting. Without D04, commission moves from pending to cleared at eligible handover under the existing fixture rule. An independently reviewed discretionary bonus may reference an unreversed commission once and cannot exceed it. This sandbox limit is a test assumption. Automated commercial policy simulations remain non-posting. Full refunds compensate commission and bonus through linked entries. Withdrawals reserve availability and post as debits. Negative liability after a paid reversal remains visible.

After the first [D05 settlement approval](d05.md), use the configured period and dispute workflow. The following describes the original behavior. Franchise statements snapshot turnover and royalty estimates. A dispute can adjust only unreversed fees. Settlement requires complete statement coverage, no open disputes or competing payment and a positive liability. Approval and posting recalculate that amount. The payout debits the partner ledger. Reversals reduce the effective fee adjustment without rewriting the original statement. No bank or general ledger transfer occurs.

## 10.06 · Wholesale

The server prices a quote from the active trade schedule. Dates, territory, minimum, version and SKU are checked. An application-based distributor uses a posted, unexpired quote for one order. Credit is reserved at submission, independent of physical fulfillment. Legacy direct commitments retain their prior behavior. Cancellation releases the reservation. Invoice posting moves exposure into outstanding debt. Partial payment allocations reduce it only when posted. Aging lists remaining debt and overdue days. Two simultaneous LKR 3,200 commitments under a LKR 3,500 ceiling allow one. LKR 1,000 paid leaves LKR 2,200 outstanding and LKR 1,300 available.

## Verification and recovery

Use scripts/check.sh on disposable PostgreSQL and run BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py against the sibling API build. See [network tests](../tests/test_partner_network.py), [existing financial cases](../tests/test_partners.py) and [mobile browser journey](../tests/browser_network.mjs). The four existing partner operations use additive request and response fields. No new database schema is needed. Preserve request snapshots, operation keys and ledger history. Resolve pending reviews before switching clients and keep a compatible server for new request kinds. Prefer a forward correction or restore a verified backup in isolation.

[Monthly franchise royalties](d02.md) supersede the POS preview deduction on configured outlets and add signed terms, turnover snapshots and independent receipt and credit review.

[Monthly agent bonuses](d01.md) replace manual sale bonuses after the first approved D01 revision and preserve historic credits.
