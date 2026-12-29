# Production decision register

[Offline review questions](owner-review.html) · [Private-copy instructions](stage-l.md)

Source: BIMKETHA-FRONTEND eef135a, docs/FINAL-FRONTEND-OWNER-DECISIONS.md. All items remain open. Keep affected live operations disabled until approval is recorded under [governance](../agent.md).
Phase 15 provides [sandbox review and evidence](commercial.md). Applying a simulation leaves every production decision open.


| ID | Required decision | Status |
|---|---|---|
| D01 · UX-05-025 | Define qualifying fulfilled sales, period, thresholds, rates, cap, return window, reversals and approver. | Open |
| D02 · UX-06-035 and UX-12-033 | Agree turnover basis, exclusions, deductions and refunds, tiers, fee, settlement interval, due date, offsets, receivable treatment and sign-off. | Open |
| D03 · UX-13-011 | Obtain jurisdiction, taxable items, rates, evidence for exemptions, effective dates, rounding, invoice disclosure and return treatment. | Open |
| D04 | Confirm clearing delay, holds, payout approval and reversal handling. | Open |
| D05 | Confirm settlement cycle, deductions and dispute authority. | Open |
| D06 | Approve service areas, timing, charges, cancellation and return criteria and final customer copy. | Open |
| D07 | Supply verified batch details and provenance rights before replacing demonstrations. | Open |
| D08 | Approve tender allocation, discounts, rewards, restock, differences and approval threshold. | Open |
| D09 | Confirm exclusions, expiry, clawbacks and prospective changes. | Open |
| D10 | Approve permissions, separation of duties and delegation periods. | Open |
| D11 | Confirm exposure and exception process. | Open |
| D12 | Agree responsible stock location, uncollected goods, liability and release timing. | Open |
| D13 | Confirm online and offline eligibility, commission basis, self-referral rules and clearance. | Open |
| D14 | Approve credit terms, aging, enforcement and override authority. | Open |

## Section 13 decision evidence

The [live decision register](production-decisions.csv) records the scope and required evidence for every decision in the table. Blank approver, evidence, effective date and revision cells mean no signed decision has been supplied. The designated business owner must provide the approver identity, evidence reference, precise scope, effective date and immutable policy revision together. Record a new revision for a change. Keep sensitive documents outside Git.

The sandbox Commercial policies view shows required fields and scope options. Its signed-in maker and checker, simulation dates and sandbox revision IDs have no production authority. [Register checks](../tests/test_commercial.py) compare all fourteen entries with the permission-scoped API and verify live execution stays disabled. A future signed decision requires separate review of enforcement and rollout authorization.
