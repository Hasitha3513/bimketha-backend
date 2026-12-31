# Final acceptance · Local evidence and sign-off

Local candidate tested with API 0.54.0, [backend 6b2d5f9](https://github.com/Hasitha3513/bimketha-backend/commit/6b2d5f9f94fdf33e4c80b275a2960156f9145974), [frontend 3ce5b07](https://github.com/Hasitha3513/bimketha-frontend/commit/3ce5b0789ab73c329f5f2257bc128017864a6e88) and schema 0045. The three open [checklist](backend-checklist.md) rows require evidence from the owner, on-site operator and release reviewer.

## 09.05 · Physical register

Against a new local PostgreSQL instance, 33 tests passed across register, POS, D11, D14 and Chromium register and wholesale workflows. A further 25 checks passed across the owner worksheet, opening checks and Chromium storefront. The synthetic 80 mm PDF contained a single receipt. Chromium intercepted the first print and reprint with matching content and verified the shift close. The [register test](../tests/browser_register.mjs) exercised keyboard input, a second tab, a narrow viewport and training isolation. The local CUPS scheduler was unavailable and there was no default printer.

For the physical check, record outlet, terminal model, printer and paper width, scanner, customer display, mobile device, operator, timestamp and both client and API revisions in a private evidence file. Use sandbox test stock. Save only synthetic receipt details.

1. Scan TEA1 once on the real scanner. Verify the buyer display and a mobile checkout. Check one unit at LKR 1,600 with LKR 1,400 cash tendered and LKR 400 electronic, LKR 200 change and LKR 1,200 net cash.
2. Print from the POS and reprint the same sale from history. Compare the two physical copies for receipt ID, SKU, units, tax, total, payment split, change, legibility, cutting and feed. Compare IDs between those two copies. A separate sample run generates its own ID.
3. Compare register totals and stock before and after the reprint. Only one sale should count. Repeat a practice payment in training mode. Verify that the business totals and stock match the baseline taken immediately before training.
4. Record actual results and evidence references. Investigate differences before signing. Keep the test records intact.

## 13.03 · Commercial decisions

The [planning report](owner-recommendations.md) contains sandbox recommendations. The [approval register](production-decisions.csv) has 14 open decisions, zero effective approvals and all live flags off. Complete a private [worksheet](owner-review-blank.csv) with the owner and authorized reviewers. Keep private records outside Git. Check structure using `python scripts/owner_review.py --check /private/decisions.csv --as-of YYYY-MM-DD`. The checker validates dates and fields. Authority and evidence need independent verification.

## 13.06 · Recovery and release

The [isolated rehearsal](../scripts/rehearse.sh) passed the old-version smoke, current upgrade, load, backup checksum, conflicting restore rollback, successful restore, source comparison and opening dry run. A matched restored database preserved seeded rows and schema. This was a synthetic local exercise. The [rollout hold](rollout-hold.md) still applies. Record the target, immutable versions, prior images, authorized operator and reviewer, time window, snapshot, reconciliation evidence, recovery objectives and monitoring contacts before requesting a separate release decision.
