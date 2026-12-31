# Final acceptance · Local evidence and sign-off

Local candidate tested with API 0.54.0, [backend 6b2d5f9](https://github.com/Hasitha3513/bimketha-backend/commit/6b2d5f9f94fdf33e4c80b275a2960156f9145974), [frontend 3ce5b07](https://github.com/Hasitha3513/bimketha-frontend/commit/3ce5b0789ab73c329f5f2257bc128017864a6e88) and schema 0045. The three open [checklist](backend-checklist.md) rows require evidence from the owner, on-site operator and release reviewer.

## 09.05 · Physical register

Against a new local PostgreSQL instance, 33 tests passed across register, POS, D11, D14 and Chromium register and wholesale workflows. A further 25 checks passed across the owner worksheet, opening checks and Chromium storefront. The synthetic 80 mm PDF contained a single receipt. Chromium intercepted the first print and reprint with matching content and verified the shift close. The [register test](../tests/browser_register.mjs) exercised keyboard input, a second tab, a narrow viewport and training isolation. The local CUPS scheduler was unavailable and there was no default printer.

For the physical check, record outlet, terminal model, printer and paper width, scanner, customer display, mobile device, operator, timestamp and both client and API revisions in a private evidence file. Use sandbox test stock. Save only synthetic receipt details.

1. Scan TEA1 once on the real scanner. Verify the buyer display and a mobile checkout. Check one unit at LKR 1,600 with LKR 1,400 cash tendered and LKR 400 electronic, LKR 200 change and LKR 1,200 net cash.
2. Print from the POS and reprint the same sale from history. Compare the two physical copies for receipt ID, SKU, units, tax, total, payment split, change, legibility, cutting and feed. Compare IDs between those two copies. A separate sample run generates its own ID.
3. Compare register totals and stock before and after the reprint. Only one sale should count. Repeat a practice payment in training mode. Verify that the business totals and stock match the baseline taken immediately before training.
4. Record actual results and evidence references. Investigate differences before signing. Keep the test records intact.

The final compatibility run passed 48 checks. Chromium exercised the mobile register with a scanner and five PDF paper profiles. Chromium, Firefox and WebKit exercised the catalog-to-POS workflow, including simulated offline printing and preview. The run used isolated PostgreSQL. WebKit used the bundled MiniBrowser and a local ICU compatibility library. The API client build, lint and 309 frontend tests passed. Physical device sign-off stays open.

### Browser compatibility checks before hardware arrives

[Frontend 1e9b91b](https://github.com/Hasitha3513/bimketha-frontend/commit/1e9b91b282a0d6ac37d0cf59ce25fca3747c2472) adds paper profiles and local preview. Use [the Chromium, Firefox and WebKit storefront tests](../tests/browser_catalog.mjs) for receipt isolation, reprint and failed-print recovery. Chromium additionally checks PDF text and page counts for Auto, 58 mm, 80 mm, A4 and Letter. The [mobile register journey](../tests/browser_register.mjs) covers Enter and Tab, ambiguous code rejection, training, customer display and drawer checks. The 80 mm sample comes from an earlier synthetic checkout. Its expected values are listed above.

In the API register choose **Receipt paper**. Auto uses the driver default. Select 58 mm, 80 mm, A4 or Letter and match the OS paper. Leave roll length to the printer driver. Use 100% scale and disable headers and footers. This profile is stored per browser. Text wraps at the printable width. In History, preview the selected sale before printing. When the print API is unavailable, save only that receipt as text. Retain synthetic paper samples separately from business receipts.

Use a keyboard-mode USB or Bluetooth scanner with Enter, or turn on **Scanner ends with Tab** for Tab suffixes. Test a pack ID, plain batch and a single-batch URL. Duplicate batch parameters must show an error. Manual entry remains available. Verify mobile and tablet layouts with touch and on-screen keyboard. Open Customer display from an active shift in a separate window of the same browser profile on the second monitor. Isolate the display from staff access. Verify that closing the sale clears the previous total.

Record driver, paper width, device identifiers and evidence references privately in the [physical worksheet](device-acceptance.csv). Compare the sale totals and stock movement before and after reprinting. Keep the row open until the actual device results have been reviewed.

## 13.03 · Commercial decisions

The [planning report](owner-recommendations.md) contains sandbox recommendations. The [approval register](production-decisions.csv) has 14 open decisions, zero effective approvals and all live flags off. Complete a private [worksheet](owner-review-blank.csv) with the owner and authorized reviewers. Keep private records outside Git. Check structure using `python scripts/owner_review.py --check /private/decisions.csv --as-of YYYY-MM-DD`. The checker validates dates and fields. Authority and evidence need independent verification.

## 13.06 · Recovery and release

The [isolated rehearsal](../scripts/rehearse.sh) passed the old-version smoke, current upgrade, load, backup checksum, conflicting restore rollback, successful restore, source comparison and opening dry run. A matched restored database preserved seeded rows and schema. This was a synthetic local exercise. The [rollout hold](rollout-hold.md) still applies. Record the target, immutable versions, prior images, authorized operator and reviewer, time window, snapshot, reconciliation evidence, recovery objectives and monitoring contacts before requesting a separate release decision.
