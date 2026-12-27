# Stage D · Manual admin reviews

**162/162 reviews verified (100%).** [Paired frontend ee341da](https://github.com/Hasitha3513/bimketha-frontend/tree/ee341da8d958ec3a0118f184cec67308cadefdf2) · API 0.32.0 · PostgreSQL 0031

The [admin register](backend-business.csv) covers 310/310 worksheet outcomes. Only 20 have a verified Apply operation. The [development checklist](backend-checklist.md) remains at 74/77 (96.10%). Physical receipt checks, owner decisions and rollout approval remain open. No deployment.

[Separate actions verified for all 24 proposals](stage-d-actions.md). The table below retains the original review scope and shows what execution requires.

## What counts

111 calculation reviews and 27 decision reviews end with a recorded independent assessment. For 24 proposals the review ends with instructions for a separate action. These classifications describe worksheet scope and do not establish owner acceptance. For example an outstanding balance calculation does not allocate a payment, and the restore worksheet records supplied drill evidence without running a restore. The 24 follow-ups are listed below. These rows have an empty Apply column.

The test data are synthetic. The reviewer confirms the evidence and computed summary. The system cannot check authenticity of an external document or guarantee a human examined it. The [regression expectations](../tests/decision_results.json) were captured from the worksheet rules with [fixed inputs](../tests/workspaces.json). Seven calendar results use the current business date. Additional independent examples cover nonuniform amounts, duration, dispatch workload, invalid identity, missing consent and failed recovery. These checks do not validate every business formula against real records.

## API and recovery

For these 162 codes, POST `/api/v1/records/{id}/review` with an approve decision now requires `verification` containing the submitted evidence and assessment summary. Missing verification returns 422. Mismatched values or stale versions return 409. Reject and other workflows omit verification. Use the paired UI with this API. Reopen a changed record and review the new version before retrying. Reuse the same key only for identical retries. History retains prior decisions. If rollback is necessary, restore both application versions together and preserve revision history. Existing JSON columns support the change without DDL or data backfill.

The [records service](../app/features/records/service.py) owns access, locking and reassessment. [Decision rules](../app/features/records/decisions.py) supply the proof label, reviewed version and follow-up. Existing controls for INT-23, INT-30, INT-45 and INT-58 remain separate. No D01–D14 decision was approved here.

## Local results

The backend suite passed 258 tests. The separate 290-path audit passed. Chromium and PostgreSQL verified all 162 review sequences. The frontend passed 30 tests, lint and the API build. Ruff, formatting, mypy, OpenAPI, Alembic head and schema drift checks passed. The disposable database restore, rollback and re-upgrade rehearsal passed. The offline checklist matched all four CSV files.

## Reproduce

1. Build the paired frontend with `npm run build:api`. Run `npm run lint` and `npm test`.
2. On disposable PostgreSQL run `bash scripts/check.sh` and `pytest -q tests/audit_workspaces.py`. [API and SQL cases](../tests/test_stage_d.py) check result mismatches, revisions, replay, rejection, resubmission and archive.
3. Run `BIMKETHA_API_BUILD=1 pytest -q 'tests/browser_catalog.py::test_storefront[stage-d]'` for [two Chromium sessions](../tests/browser_stage_d.mjs) and SQL verification. Each row requires a draft, submission and separate approval. The reviewer must acknowledge the evidence before approving.

## Review checklist

| Done | Step | Workflow | Evidence label | Synthetic assessment | Scope | Follow-up |
| --- | --- | --- | --- | --- | --- | --- |
| ✓ | D.01 | UX-05-002 · Verify the agent code | Profile check | Profile linked to agent ID | Decision | Review complete. No posting. |
| ✓ | D.02 | UX-05-008 · Review commission bands | Approved rate | Commission at effective rate · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.03 | UX-05-009 · Validate a commission estimate | Gross and net | Net commission · 10 LKR | Calculation | Review complete. No posting. |
| ✓ | D.04 | UX-05-012 · Check contact permissions | Customer alias | Customer eligible for follow-up | Decision | Review complete. No posting. |
| ✓ | D.05 | UX-05-015 · Schedule a sales visit | Visit result | Visit duration · 1 hours | Proposal | Confirm the visit in the sales calendar. |
| ✓ | D.06 | UX-05-016 · Reconcile accrued earnings | Statement period | Net earnings · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.07 | UX-05-017 · Compare postings to sales | Ledger reference | Commission accrual · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.08 | UX-05-018 · Investigate held commissions | Release decision | Commission hold · 2 days | Calculation | Review complete. No posting. |
| ✓ | D.09 | UX-05-020 · Verify payout destination | Masked reference | Payee name verified | Decision | Review complete. No posting. |
| ✓ | D.10 | UX-05-023 · Measure the sales gap | Target variance | Target attainment · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.11 | UX-05-024 · Validate ranking points | Ranking period | Agents outranked · 0 | Calculation | Review complete. No posting. |
| ✓ | D.12 | UX-05-026 · Approve campaign materials | Campaign ID | Campaign usage remaining · days until expiry or service | Proposal | Obtain publication clearance before distribution. |
| ✓ | D.13 | UX-05-027 · Test a tracking link | Tracking code | Referral conversion · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.14 | UX-05-028 · Prepare a branded poster | Artwork revision | Poster cleared for export | Proposal | Produce the approved artwork separately. |
| ✓ | D.15 | UX-05-029 · Check the campaign audience | Offer code | Campaign duration · 2 days | Calculation | Review complete. No posting. |
| ✓ | D.16 | UX-05-033 · Evaluate the retail location | Site review | Headroom above break-even · 0 | Calculation | Review complete. No posting. |
| ✓ | D.17 | UX-05-034 · Review learning progress | Course result | Course progress · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.18 | UX-05-035 · Validate certification | Certificate ID | Certificate score margin · 0 points | Calculation | Review complete. No posting. |
| ✓ | D.19 | UX-05-036 · Resolve an agent inquiry | Support outcome | SLA remaining · 0 minutes | Proposal | Send the resolution and close the agent ticket separately. |
| ✓ | D.20 | UX-05-037 · Compare conversion trends | Conversion insight | Average attributed order · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.21 | UX-05-038 · Match expenses to receipts | Receipt reference | Expense allowance left · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.22 | UX-05-039 · Review recommended prospects | Follow-up plan | Expected lead revenue · 10 LKR | Calculation | Review complete. No posting. |
| ✓ | D.23 | UX-06-001 · Review outlet performance | Reporting period | Outlet gross margin · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.24 | UX-06-002 · Confirm trading details | Business reference | Business registration checked | Decision | Review complete. No posting. |
| ✓ | D.25 | UX-06-003 · Verify business documents | Review result | Business documents accepted | Decision | Review complete. No posting. |
| ✓ | D.26 | UX-06-008 · Review trading hours | Approved schedule | Daily opening time · 1 hours | Calculation | Review complete. No posting. |
| ✓ | D.27 | UX-06-012 · Apply trade terms | Price schedule | Retail margin · 0 % | Proposal | Obtain owner authorization before activating trade terms. |
| ✓ | D.28 | UX-06-014 · Review product margin | Margin result | Gross margin · 0 % | Calculation | Review complete. No posting. |
| ✓ | D.29 | UX-06-015 · Request replenishment | Transfer reference | Stock order value · 100 LKR | Proposal | Raise the replenishment order in supply. |
| ✓ | D.30 | UX-06-018 · Compare shelf and book stock | Stock count | Free outlet stock · 0 units | Calculation | Review complete. No posting. |
| ✓ | D.31 | UX-06-019 · Review expiring batches | Lot disposition | Remaining shelf life · days until expiry or service | Calculation | Review complete. No posting. |
| ✓ | D.32 | UX-06-023 · Check terminal readiness | Terminal ID | POS ready for an opening float | Decision | Review complete. No posting. |
| ✓ | D.33 | UX-06-029 · Review outlet membership | Member reference | Visits above tier threshold · 0 | Calculation | Review complete. No posting. |
| ✓ | D.34 | UX-06-030 · Check outlet offer eligibility | Promotion reference | Promotional total · 9 LKR | Calculation | Review complete. No posting. |
| ✓ | D.35 | UX-06-031 · Validate the daily sales report | Net sales | Net basket · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.36 | UX-06-032 · Check outlet expense claims | Expense voucher | Total outlet expenditure · 20 LKR | Calculation | Review complete. No posting. |
| ✓ | D.37 | UX-06-033 · Review profit drivers | Net result | Operating profit · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.38 | UX-06-034 · Allocate a payment | Settlement reference | Outstanding invoice · 0 LKR | Proposal | Post the allocation in finance after reconciliation. |
| ✓ | D.39 | UX-06-037 · Review outstanding credit | Credit decision | Credit available · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.40 | UX-06-038 · Select approved artwork | Asset ID | Posters in storage · 0 units | Proposal | Release the selected artwork separately. |
| ✓ | D.41 | UX-06-039 · Check brand compliance | Brand review | Brand coverage · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.42 | UX-06-040 · Resolve inspection findings | Correction report | Compliance score margin · 0 points | Proposal | Verify remediation before closing the inspection. |
| ✓ | D.43 | UX-06-041 · Calculate incentive eligibility | Incentive result | Earned incentive · 10 LKR | Calculation | Review complete. No posting. |
| ✓ | D.44 | UX-06-042 · Verify course completion | Training evidence | Training validity · days until expiry or service | Calculation | Review complete. No posting. |
| ✓ | D.45 | UX-06-043 · Resolve a franchise request | Ticket result | Outlet accepted resolution | Proposal | Respond and close the franchise ticket separately. |
| ✓ | D.46 | UX-06-045 · Compare outlet demand | Outlet comparison | Profit per outlet · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.47 | UX-06-046 · Test expansion assumptions | Scenario name | Break-even units · 1 | Calculation | Review complete. No posting. |
| ✓ | D.48 | UX-06-047 · Review operational recommendations | Business decision | Projected turnover · 11 LKR | Calculation | Review complete. No posting. |
| ✓ | D.49 | UX-07-001 · Confirm cashier identity | Operator alias | Cashier session marked active | Decision | Review complete. No posting. |
| ✓ | D.50 | UX-07-002 · Verify terminal assignment | Outlet and device | Register belongs to outlet | Decision | Review complete. No posting. |
| ✓ | D.51 | UX-07-005 · Test product identification | Scanned SKU | Barcode identifies product | Decision | Review complete. No posting. |
| ✓ | D.52 | UX-07-006 · Match a membership | Member alias | Member located | Decision | Review complete. No posting. |
| ✓ | D.53 | UX-07-007 · Record member consent | Registration ID | Membership enrollment allowed | Proposal | Record the member's actual consent in membership. |
| ✓ | D.54 | UX-07-010 · Check discount authority | Manager reference | Unused approval amount · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.55 | UX-07-011 · Confirm tender method | Tender type | Cash available | Decision | Review complete. No posting. |
| ✓ | D.56 | UX-07-015 · Check parked items | Bill ID | Hold remaining · 0 minutes | Calculation | Review complete. No posting. |
| ✓ | D.57 | UX-07-018 · Check unsuccessful payment | Retry result | Further retries allowed · 0 | Calculation | Review complete. No posting. |
| ✓ | D.58 | UX-07-020 · Review till exception | Review decision | Independent manager review | Decision | Review complete. No posting. |
| ✓ | D.59 | UX-07-026 · Confirm screen pairing | Display terminal | Customer display total · 9 LKR | Calculation | Review complete. No posting. |
| ✓ | D.60 | UX-07-029 · Check print and scanner settings | Device result | Receipt printer and scanner ready | Decision | Review complete. No posting. |
| ✓ | D.61 | UX-07-030 · Verify mobile till | Mobile terminal | Mobile limit remaining · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.62 | UX-07-031 · Review self-scanned items | Handover ID | Unchecked items · 0 units | Calculation | Review complete. No posting. |
| ✓ | D.63 | UX-07-032 · Compare counter demand | Retail projection | Basket value · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.64 | UX-07-033 · Complete a practice basket | Training result | Practice transaction excludes real stock | Decision | Review complete. No posting. |
| ✓ | D.65 | UX-08-001 · Review released output | Production period | Usable yield · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.66 | UX-08-007 · Verify weight conversion | Grams per unit | Converted quantity · 100 | Calculation | Review complete. No posting. |
| ✓ | D.67 | UX-08-012 · Reserve a work slot | Planned start | Machine time · 1 hours | Proposal | Confirm capacity and reserve the slot in production scheduling. |
| ✓ | D.68 | UX-08-018 · Allocate material cost | Cost per pack | Full cost per pack · 3 LKR | Proposal | Post any cost allocation separately in finance. |
| ✓ | D.69 | UX-08-019 · Allocate labour hours | Labour cost | Allocated labour · 1,000 LKR | Proposal | Record actual labour in the time ledger. |
| ✓ | D.70 | UX-08-027 · Test a pack QR code | Scanned lot | Label matches the batch | Decision | Review complete. No posting. |
| ✓ | D.71 | UX-08-028 · Proof the print layout | Layout revision | Label ready for proof print | Decision | Review complete. No posting. |
| ✓ | D.72 | UX-08-029 · Review copy counts | Print reason | Unused print allowance · 0 | Calculation | Review complete. No posting. |
| ✓ | D.73 | UX-08-031 · Compare material needs | Shortage quantity | Pouches required · 100 pieces | Calculation | Review complete. No posting. |
| ✓ | D.74 | UX-08-032 · Forecast pack demand | Planned packs | Required run · 0 packs | Calculation | Review complete. No posting. |
| ✓ | D.75 | UX-08-033 · Review packing performance | Output trend | Estimated reject cost · 10 LKR | Calculation | Review complete. No posting. |
| ✓ | D.76 | UX-08-034 · Verify batch activity | Audit finding | Events awaiting reconciliation · 0 | Calculation | Review complete. No posting. |
| ✓ | D.77 | UX-09-001 · Review warehouse exceptions | Stock position | Mean carrying value · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.78 | UX-09-003 · Verify contract terms | Agreement version | Contract period · 2 days | Calculation | Review complete. No posting. |
| ✓ | D.79 | UX-09-004 · Validate replenishment need | Requisition ID | Procurement lead window · 1 days | Calculation | Review complete. No posting. |
| ✓ | D.80 | UX-09-005 · Compare landed costs | Chosen quotation | Saving against alternative · -100 LKR | Calculation | Review complete. No posting. |
| ✓ | D.81 | UX-09-009 · Confirm putaway location | Zone and bin | Bin capacity available · 0 kg | Proposal | Record putaway in inventory. |
| ✓ | D.82 | UX-09-016 · Check inventory valuation | Valuation date | Inventory carrying value · 100 LKR | Calculation | Review complete. No posting. |
| ✓ | D.83 | UX-09-017 · Prioritize earliest expiry | Chosen lot | FEFO selection confirmed | Decision | Review complete. No posting. |
| ✓ | D.84 | UX-09-019 · Review supplier quality | Quality score | Mean delivery and quality score · 10 % | Calculation | Review complete. No posting. |
| ✓ | D.85 | UX-09-021 · Check storage conditions | Reading and unit | Temperature · 10 °C | Calculation | Review complete. No posting. |
| ✓ | D.86 | UX-09-022 · Verify calibration status | Service due date | Days to service · days until expiry or service | Calculation | Review complete. No posting. |
| ✓ | D.87 | UX-10-001 · Review trade performance | Trade period | Average trade order · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.88 | UX-10-009 · Review reseller eligibility | Reseller ID | Reseller rebate · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.89 | UX-10-010 · Cost corporate gift packs | Gift quote | Gift commitment · 100 LKR | Calculation | Review complete. No posting. |
| ✓ | D.90 | UX-10-011 · Plan the distribution route | Route sheet | Route duration · 160 minutes | Proposal | Assign the route in dispatch. |
| ✓ | D.91 | UX-10-013 · Evaluate volume trends | Forecast result | Distribution profit · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.92 | UX-11-001 · Review dispatch workload | Dispatch window | Unresolved deliveries · 30 orders | Calculation | Review complete. No posting. |
| ✓ | D.93 | UX-11-003 · Check service coverage | Zone and fee | Distance km · 10 km | Calculation | Review complete. No posting. |
| ✓ | D.94 | UX-11-004 · Review carrier details | Carrier reference | Courier charge · 100 LKR | Calculation | Review complete. No posting. |
| ✓ | D.95 | UX-12-001 · Review operating results | Executive decision | Group gross margin · 0 % | Calculation | Review complete. No posting. |
| ✓ | D.96 | UX-12-002 · Resolve pending approvals | Decision reference | Independent approval recorded | Proposal | Decide each original request in its approval queue. |
| ✓ | D.97 | UX-12-003 · Compare the target to demand | Target gap | Business target attainment · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.98 | UX-12-004 · Review the customer timeline | Member reference | Customer basket average · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.99 | UX-12-006 · Review identity evidence | Verification result | Identity references agree | Decision | Review complete. No posting. |
| ✓ | D.100 | UX-12-009 · Review product contribution | Margin calculation | Product margin · 0 % | Calculation | Review complete. No posting. |
| ✓ | D.101 | UX-12-014 · Check recurring order status | Subscription ID | Subscription interval · 1 days | Calculation | Review complete. No posting. |
| ✓ | D.102 | UX-12-015 · Test point awards | Loyalty rule | Points to award · 1 points | Calculation | Review complete. No posting. |
| ✓ | D.103 | UX-12-016 · Review tier eligibility | Tier threshold | Tier qualification margin · 0 | Calculation | Review complete. No posting. |
| ✓ | D.104 | UX-12-017 · Test referral criteria | Referral outcome | No direct self-referral | Decision | Review complete. No posting. |
| ✓ | D.105 | UX-12-018 · Reconcile wallet balances | Credit reference | Remaining stored value · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.106 | UX-12-020 · Review network activity | Agent status | Network earnings · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.107 | UX-12-024 · Test commission terms | Effective rate | Accrued commission · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.108 | UX-12-025 · Compare payout scenarios | Estimated payout | Proposed commission · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.109 | UX-12-027 · Review agent conversion | Agent result | Revenue per active agent · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.110 | UX-12-028 · Review the affiliate link | Affiliate reference | Affiliate contribution rate · 0 % | Calculation | Review complete. No posting. |
| ✓ | D.111 | UX-12-030 · Check franchise coverage | Network report | Additional outlet allowance · 0 | Calculation | Review complete. No posting. |
| ✓ | D.112 | UX-12-033 · Validate fee components | Royalty due | Fees receivable · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.113 | UX-12-034 · Review corrective action | Inspection outcome | Compliance margin · 0 points | Calculation | Review complete. No posting. |
| ✓ | D.114 | UX-12-035 · Review active terminals | Till report | Utilisation · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.115 | UX-12-036 · Check terminal configuration | Device ID | Device time remaining · 0 hours | Calculation | Review complete. No posting. |
| ✓ | D.116 | UX-12-040 · Review open procurement | Purchase reference | Budget after commitment · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.117 | UX-12-041 · Check delivery exceptions | Dispatch action | Planned delivery window · 1 days | Calculation | Review complete. No posting. |
| ✓ | D.118 | UX-12-042 · Evaluate territory expansion | Location assessment | Forecast revenue per site · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.119 | UX-12-043 · Check campaign schedule | Campaign ID | Campaign return · 0 % | Calculation | Review complete. No posting. |
| ✓ | D.120 | UX-12-045 · Check asset rights | Usage agreement | Marketing license remaining · days until expiry or service | Calculation | Review complete. No posting. |
| ✓ | D.121 | UX-12-046 · Review academy activity | Course outcome | Academy participation · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.122 | UX-12-049 · Test an automation rule | Matched records | No direct automation loop | Decision | Review complete. No posting. |
| ✓ | D.123 | UX-12-050 · Investigate suspicious activity | Case finding | Risk threshold margin · 0 | Calculation | Review complete. No posting. |
| ✓ | D.124 | UX-12-051 · Inspect activity history | Audit reference | Audit source verified | Decision | Review complete. No posting. |
| ✓ | D.125 | UX-12-052 · Check integration availability | Service result | Availability headroom · 0 points | Calculation | Review complete. No posting. |
| ✓ | D.126 | UX-12-053 · Confirm system configuration | Settings version | English · LKR · Asia/Colombo | Decision | Review complete. No posting. |
| ✓ | D.127 | UX-12-054 · Check backup readiness | Recovery reference | Restore rehearsal recorded | Decision | Review complete. No posting. |
| ✓ | D.128 | UX-12-055 · Verify report filters | Report title | Gross profit in report · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.129 | UX-12-056 · Resolve data quality findings | Correction reference | Duplicate records · 0 | Proposal | Correct and recheck the affected source records. |
| ✓ | D.130 | UX-12-057 · Review executive recommendations | Decision summary | Growth since prior period · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.131 | UX-12-058 · Compare operating assumptions | Scenario delta | Simulated operating result · 90 LKR | Calculation | Review complete. No posting. |
| ✓ | D.132 | UX-12-059 · Model capacity and demand | Simulation outcome | Projected stock surplus or shortfall · 10 units | Calculation | Review complete. No posting. |
| ✓ | D.133 | UX-13-001 · Review account totals | Reporting date | Net liquid position · 10 LKR | Calculation | Review complete. No posting. |
| ✓ | D.134 | UX-13-002 · Check account classifications | Account code | Asset · Debit normal balance | Decision | Review complete. No posting. |
| ✓ | D.135 | UX-13-003 · Trace ledger movements | Posting ID | Net ledger movement · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.136 | UX-13-011 · Validate the tax split | Tax amount | Tax due · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.137 | UX-13-016 · Compare receipts and payments | Cash change | Net cash movement · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.138 | UX-13-020 · Review earned rewards | Outstanding points | Outstanding reward liability · 110 LKR | Calculation | Review complete. No posting. |
| ✓ | D.139 | UX-13-021 · Check unused balances | Credit liability | Unspent credit liability · 0 LKR | Calculation | Review complete. No posting. |
| ✓ | D.140 | UX-13-023 · Compare cost centre performance | Centre variance | Cost center contribution · 0 % | Calculation | Review complete. No posting. |
| ✓ | D.141 | UX-14-001 · Compare campaign response | Performance period | Return on investment · 0 % | Calculation | Review complete. No posting. |
| ✓ | D.142 | UX-14-002 · Verify campaign terms | Campaign reference | Budget per impression · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.143 | UX-14-003 · Validate coupon rules | Discount code | Price after coupon · 9 LKR | Calculation | Review complete. No posting. |
| ✓ | D.144 | UX-14-004 · Resolve promotion overlaps | Approved dates | Campaign flight · 2 days | Proposal | Resolve the overlap in the campaign configuration. |
| ✓ | D.145 | UX-14-005 · Check segment eligibility | Recipient count | Segment spend per member · 1 LKR | Calculation | Review complete. No posting. |
| ✓ | D.146 | UX-14-006 · Review message consent | Audience ID | Opted-in audience · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.147 | UX-14-007 · Verify usage permissions | Asset reference | Licensed usage remaining · days until expiry or service | Calculation | Review complete. No posting. |
| ✓ | D.148 | UX-14-008 · Review personalized artwork | Poster version | Poster tracking confirmed | Decision | Review complete. No posting. |
| ✓ | D.149 | UX-14-009 · Compare website engagement | Conversion change | Search click share · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.150 | UX-14-015 · Verify completion criteria | Certificate number | Certificate validity · days until expiry or service | Calculation | Review complete. No posting. |
| ✓ | D.151 | UX-14-016 · Review completion rates | Training result | Completion rate · 100 % | Calculation | Review complete. No posting. |
| ✓ | D.152 | UX-15-001 · Triage incoming support | Ticket assignment | Time to first response breach · 0 minutes | Proposal | Assign the ticket in support. |
| ✓ | D.153 | UX-15-004 · Confirm privacy request outcome | Request disposition | Privacy response window · 2 days | Proposal | Confirm fulfilment in the original privacy case. |
| ✓ | D.154 | UX-15-005 · Review the risk finding | Case decision | Risk tolerance · 0 | Calculation | Review complete. No posting. |
| ✓ | D.155 | UX-15-007 · Test approval routing | Routing outcome | Unused approval authority · 0 | Calculation | Review complete. No posting. |
| ✓ | D.156 | UX-15-008 · Review enabled features | Flag revision | Enabled audience · 1 users | Calculation | Review complete. No posting. |
| ✓ | D.157 | UX-15-009 · Check configuration changes | Change summary | New configuration revision | Decision | Review complete. No posting. |
| ✓ | D.158 | UX-15-010 · Preview the notification | Template reference | Template token resolved | Decision | Review complete. No posting. |
| ✓ | D.159 | UX-15-011 · Verify a session revocation | Device alias | Device eligible for demo session | Proposal | Confirm the session is inactive in identity. |
| ✓ | D.160 | UX-15-012 · Inspect local health checks | Health result | Service margin · 0 points | Calculation | Review complete. No posting. |
| ✓ | D.161 | UX-15-013 · Test a backup restore | Restore result | Recovery test completed | Proposal | Run and document a separate isolated restore drill. |
| ✓ | D.162 | UX-15-014 · Verify recovery steps | Drill result | Recovery time headroom · 0 minutes | Proposal | Validate recovery in the isolated environment. |
