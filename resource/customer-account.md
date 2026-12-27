# Customer account and rewards · 04.03–04.06

[Checklist](backend-checklist.md) · [API 0.22.0](openapi.json) · [Migration 0025](../migrations/versions/0025_member_events_and_interests.py) · [Owner decisions](decisions.md)

[Frontend 25b5ceb](https://github.com/Hasitha3513/bimketha-frontend/tree/25b5ceb5aea2e836209c37e3795e3bd9d1fe9918)

පියවර 4/4 සහ Customer account කොටස 6/6 තහවුරු විය. Checklist 37/77 (48.05%) සිට 41/77 (53.25%) දක්වා වැඩි විය. ඉතිරි 36යි. එක් පියවරකට සමාන බරක් දී ඇත. මේ අගය production readiness මැනීමට භාවිත නොකරන්න.

## 04.03 · Customer workspace

Use the API build on a disposable HTTPS origin. Sign in and choose My account or visit `/?account&outlet=hq`. Account shortcuts open the existing bag, address forms, saved packs and order rows. The customer profile remains under the sign-in header. The session selects the account. Addresses and order history are account-wide. Cart, wishlist, membership and product interests also require outlet scope. Tracking uses shipment events and invoices use the payment snapshot. Cross-account IDs are tested in [orders](../tests/test_orders.py) and [payments](../tests/test_payments.py).

## 04.04 · Member statements

All new routes are relative to `/api/v1/outlets/{outlet}`. GET membership returns the current customer's tier, balances, applications and credits. The existing partner ledger supplies referral and loyalty entries, linked reversals and points available after pending holds. Green, Silver at 250 and Gold at 1,000 follow the demo thresholds on net loyalty earned. Referral points count towards redemption, separately from tier. The partner portal handles point requests and referral links.

POST membership accepts an actor-specific key. Repeating a matching command returns the original receipt. Changed payload or outlet conflicts. A manager proposes a wallet, voucher or gift card credit for another member. A distinct reviewer or manager approves then posts after the server checks current grants and expiry. Staff open Membership review from Operations or use `/?account&memberStaff&outlet=hq`. GET membership with staff=true requires an active staff grant. The staff view includes outlet cases and their instrument statements.

Only the owner can spend a posted credit. Server time, available balance and statement version are checked under an outlet transaction lock. A staff reversal references one spend, returns the full amount once and preserves the original expiry. Sum issue, negative spends and refunds to obtain the remaining principal. After expiry this principal moves to expired and available becomes zero. PostgreSQL protects the event log from updates and deletes. The staff voucher funding pool is separate. Sandbox redemption exercises the statement only. No production tender, settlement, order discount or real transfer is enabled.

## 04.05 · Product privacy

GET and POST interests use server preferences, initially off. A version check prevents stale writes from re-enabling a withdrawn setting. Recent views keep ten distinct published slugs. In-stock alerts watch up to twenty products. Turning off either setting clears its list. Personalized offers match published discounts against recent products and the first twenty saved packs. Only in-account results are computed at read time. Reload to see changes from another device. There is no outgoing product message queue. Marketing consent remains in Engagement. Order email opt-out cancels previously queued mail even after renewed consent, verified by [withdrawal tests](../tests/test_order_mail.py). Transactional inbox records remain available.

## 04.06 · Help and applications

Open Support tickets to submit a subject and message. Staff review and apply the response through UX-15-002. [Support tests](../tests/test_records.py) check readback for the maker, isolation after response and duplicate application. Order notifications opens the existing inbox and email preferences. Apply to be a partner creates a pending application for agent, referrer, franchise or trade. Independent approval records an assessment only. Enabling a partner agreement still requires the partner workflow. Live terms and permissions remain open under D08, D09, D10 and D13.

## Verification and recovery

Covers API-build journeys for UX-03-001–006, 008–017, 021–024 and the UX-15-002 reply path, including INT-13 and INT-51. The original browser-storage audit remains a historical baseline. Use [disposable PostgreSQL](foundation.md#verification), run `uv run --locked bash scripts/check.sh`, then build the paired frontend with `npm run build:api` and run `BIMKETHA_API_BUILD=1 uv run --locked pytest -q tests/browser_catalog.py`. [Member journeys](../tests/browser_members.mjs) use separate sessions for the same buyer. [Member tests](../tests/test_members.py) exercise races, expiry, statements, privacy and authorization. [Partner tests](../tests/test_partners.py) verify referral reversal and pending holds.

Preserve the additive tables when rolling back a client. Downgrading 0025 drops member_events and customer_interests including credit history. Exercise downgrade only on disposable fixtures. No external deployment.

## Local run

Backend 185 passed. Frontend 297 passed. Demo Chromium 119 passed. The final paired run passed all five cases across Chromium, Firefox and WebKit, including both sample-product journeys. One earlier Firefox run timed out waiting for the POS tea button during parallel regression runs. The unchanged suite passed when rerun separately. Ruff, mypy, OpenAPI compatibility, upgrade, downgrade to 0024, re-upgrade and schema drift checks passed. Browser success evidence covers 113 of 137 application operations.
