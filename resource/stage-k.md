# Stage K • Migration readiness report

**Hold real migration and rollout.** All seven preparation checks ran locally on synthetic data. The application stays at API 0.38.0 and Alembic 0032. No project records were deleted, copied into production or activated. [Release checks](backend-checklist.md) remain 74/77 (96.10%).

| Check | Local result | Evidence |
| --- | --- | --- |
| K.01 Demo inventory | ✓ | [12 products](stage-k-demo.csv) and [106 source files to review](stage-k-source-review.csv). No browser or customer values exported. |
| K.02 Separate demo providers | ✓ | [Frontend 690aae1](https://github.com/Hasitha3513/bimketha-frontend/commit/690aae13d169d4f6493de42efa99ccfebf1fc1f1) checks emitted API chunks. The browser import page identifies the sandbox. |
| K.03 Product templates | ✓ | [Product CSV](catalog-template.csv) and [independent controls CSV](catalog-controls-template.csv). The two [browser import cases](../tests/browser_catalog.mjs) check the exact download header, invalid media, independent approval and unpublished drafts. |
| K.04 Stock and balances | ✓ | [Paired synthetic snapshot](opening-catalog-synthetic.json) checked against [two products](catalog-synthetic.csv) and [control rows](catalog-controls-synthetic.csv). The original opening example is unchanged. |
| K.05 Cleanup dry run | ✓ | [Count-only review](../scripts/migration_review.py) on empty and populated fixtures. Every visible row retained, zero candidates authorized. [Tests](../tests/test_stage_k.py) verify read-only SQL. |
| K.06 Fresh initialization | ✓ | Empty PostgreSQL 17 → Alembic 0032. All 78 application tables empty both before and after the paired rehearsal. The populated fixture correctly failed the empty-table check. |
| K.07 Readiness report | ✓ | Preparation complete. Owner evidence, actual source reconciliation, production configuration and release authorization remain open. |

Local run evidence — 299 backend tests, 304 frontend tests and two targeted Chromium import journeys passed. After the full backend suite, the isolated fixture held 22,686 synthetic rows across 78 populated tables. The cleanup review reported all 22,686 on hold, zero deletions and zero imports. Fixture counts can vary between runs. These figures do not describe the user database.

## Data inventory and handling

The source snapshot covers 88 frontend and 18 backend files at this revision. From the backend run `python -m scripts.source_review ../BIMKETHA-FRONTEND` to refresh the list. It reports marker locations in tracked source, including labels, checks and legitimate sample workflows. Numeric constants and dynamically supplied data require separate review. From the frontend run `node --import tsx scripts/demo-inventory.mjs` for the catalog inventory. Keep both reports separate from import files.

| Source | Treatment |
| --- | --- |
| Frontend catalog defaults, storeData, demo bootstrap and stock.ts | Excluded from API chunks by the build guard. Preserve the 10 category labels, example prices and assumed 40 units per HQ item in the demo only. The tea guide recognizes some names for display. It supplies no prices or stock. |
| Browser storage, cached media, local orders, documents and POS queues | Use Catalog imports → Check browser storage before migration on each device. [Stage H](stage-h-cleanup.md) lists key families. Reconcile unsent bills and media ownership. Leave all uncertain data in place. |
| Demo gift cards, handover labels, partner rules, sandbox clearing and placeholder mail recipients | Review finance, permission and integration settings with their owners. Never infer opening balances, real contact destinations or approved documents from demo values. |
| Catalog and opening fixtures | Use only for rehearsals. The offline candidate check reserves TEST- and DEMO- SKU prefixes to reduce accidental fixture reuse. A passing validation cannot establish provenance. |

## Prepare a private candidate

1. Keep actual files outside both repositories. Use the empty templates above. Supply UTF-8, one outlet per catalog, up to 100 rows and one pack per new product. Follow [catalog rules](catalog-import.md) for three languages, whole LKR prices, category slugs and image paths. Assemble the second file from an independent price and SKU list. Use exact SKU, slug, category, positive integer size, unit and whole price. Do not derive both files from the same export.
2. Review the catalog offline with `python -m scripts.migration_review --catalog /private/products.csv --controls /private/controls.csv`. This mode opens no database. Omit controls only for a preliminary format check. A missing, extra, repeated or differently priced pack fails comparison. Verify category availability, actual media, rights, collisions with existing records and publication permissions separately.
3. Only for pseudonymous rehearsals on a disposable loopback sandbox, add `--opening /private/rehearsal.json --outlet OUTLET`. Use the [opening contract](opening-map.md), replace OUTLET with the normalized outlet code and provide independent per-outlet totals. All opening packs must match the selected outlet. Only g and kg map to stock mass. Hold ml, l and item packs for a reviewed conversion. A product without opening stock is allowed. The tool never derives stock or ledger value from price.
4. For a fixed local test run `python -m scripts.migration_review --synthetic`. The sample covers 12 rows in nine opening tables and two outlets. Sample HQ received 2,000 g, packed 1,200 g, and held 12 units with two reserved and ten free. Both ledger sides were LKR 15,000. Sample West had zero movement. Tea matched one pack, pepper stayed catalog-only. Staging rolled back. These historical fixtures validate at their cutoff only.
5. On the disposable migrated sandbox use `python -m scripts.migration_review --fresh` before loading fixtures and again after rollback. Use `--cleanup-review` to report only counts on a populated sandbox. These commands check existing tables without initializing or resetting them. [CI](../.github/workflows/ci.yml) runs fresh checks before the test suite. A failed check requires investigation, never a reset of the source.

## Before a real migration

- [ ] Verify source ownership, cutoff, per-outlet ID mapping, actual catalog, supplier, stock, open-order reservations and independently signed balance controls. Resolve all differences. Do not transfer credentials or browser sessions.
- [ ] Review each shared device and local queue. No persistent device, customer export or production database was inspected. Physical printing (09.05) and ten live device or provider checks remain open.
- [ ] Obtain [D01–D14 decisions](production-decisions.csv) under 13.03, including provenance D07 and access D10. UX-12-007 and INT-01 remain subject to independent draft approval. UX-12-054 and UX-15-006 require verified recovery and role boundaries.
- [ ] Confirm production roles, TLS, media storage, backup and recovery targets, and an approved destination. [Stage J](stage-j.md) covers local recovery only. Preserve all originals. Follow the [rollout hold](rollout-hold.md) until separate authorization under 13.06.
