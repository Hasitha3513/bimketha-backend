# Stage L • Owner decision preparation

[Review questions](owner-review.html) · [Blank private-copy template](owner-review-blank.csv) · [Production register](production-decisions.csv)

**Preparation 4/4. Verified owner approvals 0/14. Release on hold.** Checklist 13.03 stays open. Neither the worksheet nor the validator can approve a policy, change live settings or authorize a rollout. No private records were inspected.

| Local check | Evidence |
|---|---|
| ✓ L.01 Map required evidence | D01–D14 match the [decision register](decisions.md) and associated approval questions. |
| ✓ L.02 Prepare the worksheet | Search, mobile layout, CSV download, offline operation and print rendering checked in Chromium. Print rendering does not close the physical receipt check. |
| ✓ L.03 Validate a private copy | [16 synthetic tests](../tests/test_owner_review.py) include duplicates, missing decisions, incorrect titles, incomplete evidence, future dates and malformed inputs. |
| ✓ L.04 Verify the release hold | All 14 synthetic records can be structurally complete while authority, activation and release remain false. The [commercial tests](../tests/test_commercial.py) check sandbox permissions separately. |

## Review process

1. Search or print the questions. Clear the filter before printing all 14. Store a copy of the CSV outside Git and keep actual approvals in restricted storage. Use opaque references only. Do not put passwords, contact details, documents or customer data in the file.
2. Keep exactly one row per ID and its original subject. Leave unresolved decisions as Open with empty evidence fields. Only after the designated owner signs the exact scope and policy revision, enter Approved, the scope, approver reference, signed evidence reference, effective date (YYYY-MM-DD) and policy revision. References accept 1–80 ASCII letters, digits, dots, underscores, slashes and hyphens, starting with a letter or digit. Use a new private copy for each revision.
3. From the backend root run `python -m scripts.owner_review --check /private/decisions.csv --as-of YYYY-MM-DD` with the actual review date. The [offline tool](../scripts/owner_review.py) reads UTF-8 CSV. An invalid file exits with an error. A valid file may still have open decisions. Output lists IDs in open, future and dated_records groups. The last group contains records dated on or before the review date. It does not authenticate signatures, evaluate commercial terms or verify authority.
4. Independently check the signed originals, authorized scope, version history and any superseding decisions before a separate controlled register update. Do not paste private evidence into the public worksheet. [Rollout approval](rollout-hold.md) remains separate.

The worksheet covers D01–D14 including UX-05-025, UX-06-035, UX-12-033 and UX-13-011. No API, integration scenario, database schema or commercial execution change. Regenerate the public artifacts with `python -m scripts.owner_review --template` and `python -m scripts.owner_review --worksheet` on standard output. Keep the HTML and blank CSV together.
