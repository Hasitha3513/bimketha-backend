# Data inventory and cleanup plan

Scope covers the two code repositories and isolated tests. No persistent BIMKETHA Compose database was running during this review. No operator browser profile, remote production database or customer export was inspected. Unknown row counts remain unknown.

| Source | Evidence | Treatment |
| --- | --- | --- |
| Demo catalog | Frontend src/features/catalog/defaults.ts defines 12 products and 10 category labels. src/features/inventory/stock.ts assumes 40 units per base HQ item before journal movement. | Retain for tests. Never copy default quantities, customer identities, SKUs or display prices into opening stock or finance. |
| Browser keys | bimketha.web.1. and bimketha.browser. may include workflows, profiles, local orders and settings. | Use Count local data in Catalog imports on each origin and device. Key counts cannot distinguish fixtures from genuine records. Keep unknown or shared records on hold. |
| Terminals | bimketha.pos.v1. can include unsent bills. | Reconcile every client ID against server receipts and payments. Investigate duplicates and rejected bills. Preserve queues until reconciled. |
| Browser media | bimketha-files, bk-offline-v1, bk-api-shelf and bk-terminal caches | Identify local-only photos, rights and offline work before switching devices. A cache name alone does not prove a backup exists. |
| PostgreSQL | [Count-only inventory](../scripts/db_review.py) checks the Alembic revision, application table set and runtime restrictions. | Counts include all rows visible to the fixture role. Keep provenance, primary keys and outlet scope in a private reconciliation record. Never infer synthetic status from a name or email suffix. |
| Test sources | [Opening sample](opening-sample.json), [catalog sample](catalog-synthetic.csv), browser fixtures and tests | Keep test files versioned. Do not upload them to a live target. Only disposable test volumes are removed automatically. |

## Future cutover sequence

1. Obtain owner sign-off on environment, outlet, source cutoff, retention and the exact candidate list. Record terminal counts and unresolved queues. Stop on any ambiguous row.
2. Freeze writes for the agreed window. Back up source data and media in restricted storage. Verify a separate restore and reconcile counts, references, stock, reservations and financial controls by outlet. Keep source and restore independent.
3. Prefer an empty destination. Prepare approved categories, translations, packs and media, then use the [import process](catalog-import.md) for new products. Rehearse [opening relationships](opening-map.md) separately. Never transfer credentials, sessions or device grants.
4. Require an independent review of the ID crosswalk, opening balances and selected records. Retain audit, payment and legal records according to owner policy. Never reset a shared schema or clear an entire browser profile.
5. Only after separate authorization, retire the confirmed demo environment or approved records. Compare post-change controls, run login, catalog, order, refund and reporting checks, and retain evidence. If any check fails, stop writes, preserve the failed copy, reconcile new transactions and restore the reviewed snapshot to an isolated destination before any switch back.
