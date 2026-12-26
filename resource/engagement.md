# P11 engagement

API 0.11.0 adds an [engagement client](https://github.com/Hasitha3513/bimketha-frontend/commit/27ebe544c92f7dfac7d1862b49d5eec86082fd1d). Choose Community and refills in the API catalog or open /engagement.html?outlet=hq&locale=en. Substitute your outlet. The controls are in English and the content selector supports English, Sinhala and Tamil. Sign in through the catalog for personal and staff actions. The previous local demos remain isolated.

Use fictional data. [D10 and other owner decisions](decisions.md) remain open. The sandbox sends no email, SMS, push or physical gifts, and never automatically charges a member. Media references point to existing public assets. Keep confidential files out of public media. There is no upload service or external AI provider.

## Access and contracts

The [OpenAPI contract](openapi.json) defines commands under /api/v1/outlets/{outlet}/engagement. Follow the existing [identity and CSRF conventions](identity.md). Supply a UUID key, reason and action on each POST. Retry with identical input and the same key. A changed payload conflicts. Transitions require target UUID and current integer version. The transaction commits the change, audit and immutable replay result together.

| Path | Behavior |
| --- | --- |
| GET /published | Public titles, bodies, media and course questions for the selected locale. Excludes unpublished entries, account IDs and answer keys |
| GET /assistant | Search q across published pages, recipes and guides for one outlet and locale. Returns up to ten matching source entries |
| GET and POST /mine | Personal bundles, plans, renewal collection, community submissions, flags, certificates, consent and inbox |
| GET and POST /staff | Manager and reviewer desk for editorial and moderation work, courses, rules and consent-based messaging |
| GET /report | Outlet-scoped lifetime web and POS net amounts in LKR plus current operational counters |

## Member journeys

- Gift bundles and plans accept up to 50 distinct catalog slug and SKU pairs with quantities. The client creates one product line per bundle. Gifts store a recipient alias and message in the member's private record. Collect merges product lines into the buyer's cart. Recipient details stay with the gift record. Checkout and delivery are separate.
- Plans repeat every 7, 14, 30 or 60 days. Prepare uses the Colombo date and a unique plan and due-date slot. Concurrent calls return the same renewal. Pause blocks collection, resume re-enables it, and cancellation closes an outstanding renewal. Successful collection advances to the next future interval. A failed cart merge rolls back the collection.
- Members submit a product review or community recipe for independent moderation. Rejected submissions can be revised. Other members can flag a publication. Staff can dismiss flags and managers can withdraw content.
- A manager imports a lesson or quiz by its [P10 operations](records.md) UUID. The library exposes a published course question. A correct attempt earns one certificate per member and course. Awards are sandbox records.
- Members choose a language and opt in or out using consent version zero initially. Three-language templates require {name} in every line and disallow other placeholders. A current opt-in is checked at delivery. One template revision creates at most one local inbox message per member. Read and archive actions are owner-scoped.

## Staff workflows and evidence

Use page, guide or recipe to draft plain text, a slug, locale and optional local image. Enter base zero for a new publication or the most recent release number for a replacement. The maker submits. A second manager or reviewer approves or rejects. A manager explicitly publishes an approved version. A stale base conflicts. Discarding an unpublished draft preserves the prior release. Unpublish hides a release immediately. Keep the last release number for future edits even after withdrawal. The website editor affects the engagement library only.

Rules use the same approval process. Managers evaluate rules on demand against available stock, nearest expiry days, payment or refund review amounts, failed deliveries, open tickets, absolute cash variance, pending withdrawals or maximum trade overdue days. Empty metrics yield zero. A matching rule creates a task, review request or risk item once per observed matching period. Resolve records the reason. An evaluation outside the threshold resets the period. Scheduled execution is outside this sandbox. Reports sum captures less refunds and till sales less reversals, using ledger amounts rather than current product prices.

[API tests](../tests/test_engagement.py) cover concurrent preparation, failed collection, scope, revocation, moderation, release conflicts, private answers, messaging and refund reconciliation. [Integration coverage](integrations.csv) adds INT-20, INT-22 and INT-49. The mobile [browser journey](../tests/browser_catalog.mjs) checks a guide before and after publication with separate manager, reviewer and guest sessions.

## Migration and recovery

[Revision 0013](../migrations/versions/0013_engagement.py) adds engagement_entries and engagement_history, scoped uniqueness and an immutable history trigger. Use the [foundation setup](foundation.md) and P10 Node runtime. Against disposable PostgreSQL run uv run --locked bash scripts/check.sh. Build the sibling frontend and run uv run --locked pytest tests/browser_catalog.py -q separately. Rehearse upgrade, downgrade to 0012 and re-upgrade on isolated data.

Roll back the client and API first while retaining additive tables. A downgrade drops engagement data and history and cannot undo existing cart changes. Use it only for disposable testing or an authorized recovery after backup and reconciliation.
