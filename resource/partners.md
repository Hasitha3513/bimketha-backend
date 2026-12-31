# P09 partners and trade

API 0.9.0 adds an English [partner portal](https://github.com/Hasitha3513/bimketha-frontend/commit/6b3cef52f6666a2c1608619da23eacf321b5e1ed) and multilingual catalog attribution. Use fictional accounts and isolated PostgreSQL. D01–05, D09 and D13–14 in the [decision register](decisions.md) remain open. Every agreement, reward, withdrawal, settlement and trade invoice is a sandbox record. No bank, tax authority, production pricing or external payout service is connected.

## Access and workflow

Sign in through /catalog.html?outlet=hq and choose Rewards and partners. Replace hq with the actual outlet. The account ID shown on /partners.html?outlet=hq identifies the proposed owner. Managers and reviewers can follow Staff desk. Managers propose versioned agreements for a named agent, referrer, franchise or trade buyer. Use version zero for a new agreement and the current version for changes. Dates are inclusive in Asia/Colombo. Active proposals must cover today. A suspension takes effect on posting.

Use [session and CSRF protections](identity.md) and the [OpenAPI contract](openapi.json). Paths are relative to /api/v1.

- GET /partners?outlet=hq returns personal balances, active agreements, requests, settlements, entries and credit. Members retain their own history after suspension. GET /outlets/{outlet}/partners supplies the staff view.
- POST /outlets/{outlet}/partners takes an action, UUID key, reason and action-specific fields. Retry the same body and key to retrieve the saved result. Changed input conflicts. An outlet lock serializes financial decisions. Database triggers protect original request evidence, posted decisions, attribution, ledger and command history.
- Managers and reviewers can approve or reject requests. The maker and beneficiary cannot review or post their own requests. Approval never applies the transaction. A separate post rechecks the source and permissions. The independent reviewer may execute this step. Reject a stale request before replacing it.

## Orders, commissions and rewards

GET /storefronts/{code} exposes the public name, outlet, type and code for an active agent or referrer. Share the portal's catalog link. The existing [checkout](orders.md) accepts optional ref and assist UUIDs. A buyer confirms an assisted order by placing the exact approved single-pack quantity. The handoff belongs to one buyer and is consumed once. Self-referrals, suspended links, a different outlet or a changed retry cannot create a second order.

The sandbox captures the rate revision and commission amount at checkout. Paid orders awaiting handover contribute to pending commission. [Delivery or collection](fulfillment.md) checks current eligibility and awards the buyer one point per complete LKR 100. An agent earns the agreed percentage. A referrer instead earns 50 points on the first qualifying referral per buyer and outlet. These fixture rules have no live approval.

Withdrawal and whole-point redemption requests reserve availability immediately. Rejection releases the hold. Posting adds a debit. Refund posting links negative entries to the original earnings. A refund after a withdrawal may leave a negative balance and blocks further withdrawals until recovered. POS sales do not award automatic agent commissions.

## Franchise and wholesale

A single enabled franchise agreement per outlet records [POS](pos.md) turnover and a royalty estimate under the rate revision at sale. Reversals use the original amounts. Statements snapshot unreported entries. If the entry set changes, approval or posting fails. A posted fee dispute updates the settlement view separately from the frozen statement. Royalty, threshold, progressive bonus and inclusive, exclusive or exempt tax calculations are non-posting previews. They do not change checkout, tax or general ledger balances.

The sandbox supports one private pack schedule per trade buyer and outlet. The agreement sets the SKU, minimum units, price, credit ceiling and payment days. A commitment reserves credit at submission. It does not reserve physical stock. A manager can propose cancellation or a matching invoice for a posted commitment. Invoice posting replaces committed exposure with outstanding debt. Pending payment allocations reserve invoice capacity. Only a posted payment reduces the outstanding amount. Aging reports show the invoice due date, unpaid amount and overdue days. Credit overrides and automatic delinquency enforcement remain subject to D14.

## Recovery and evidence

Apply `uv run --locked alembic upgrade head`. Revision 0010 adds agreements, attribution, partner ledger, requests and operation history. Revision 0011 adds the unique handoff link. Existing orders have no retroactive partner attribution. The disposable 0009 → 0011 → 0009 → 0011 rehearsal passed. Downgrade removes partner evidence. Stop writes, preserve backups and prefer a forward repair for populated systems.

Run `uv run --locked bash scripts/check.sh` on a disposable database. Build the sibling frontend and run `uv run --locked pytest -q tests/browser_catalog.py`. Local evidence includes 84 backend tests, 11 [partner tests](../tests/test_partners.py) within that total, frontend lint, build and 26 frontend tests. The [mobile Chromium journey](../tests/browser_catalog.mjs) uses four accounts for proposal, independent approval and posting, storefront checkout and pending commission. All 53 previous paths are unchanged. Checkout adds two optional fields.

Approved [D13 settings](d13.md) govern new qualifying sales at handover or register posting. The staff review queue tracks points and commissions until independent clearance.

## Wholesale controls

[Owner settings and finance review](d14.md) apply to wholesale commitments, quotes, invoice allocation and arrears after independent approval. A zero credit agreement supports verified prepayment. The buyer portal shows the effective limit and the account aging schedule.
