# Backend delivery plan

P00 covers repository setup and planning. [P01 foundation](foundation.md) is implemented. [P02 identity and governance](identity.md) is implemented for the backend. [P03 catalog](catalog.md) is implemented with an isolated API storefront. [P04 supply and inventory](inventory.md) is implemented. [P05 customer orders](orders.md) is implemented for test orders. [P06 payments and accounting](payments.md) is implemented for sandbox orders. [P07 fulfillment](fulfillment.md) is implemented for sandbox orders. [P08 POS](pos.md) is implemented for sandbox sales. [P09 partners and trade](partners.md) is implemented in the sandbox. [P10 admin and operations](records.md) is implemented in the sandbox. [P11 engagement](engagement.md) is implemented in the sandbox. [P12 release verification](release.md) covers the local staging rehearsal. [P13 controls](controls.md) adds sandbox API coverage for the remaining ten scenarios. [P14 staging infrastructure](staging.md) is prepared for isolated verification. Deployment is deferred by owner request until project completion. Live release still requires environment, hardware and business approvals. Follow [governance](../agent.md) and [architecture](../architecture.md). Deliver each phase as small tested changes. Start integration with the matching frontend screen during each phase.

The [original roadmap](https://github.com/Hasitha3513/bimketha-backend/blob/41ff9e652ab7cc5ff484195249e0ca28a3be927a/resource/roadmap.md) included P00 planning and twelve delivery phases ending at P12. P13 onward records later extensions. Hardware checks, owner approvals and external deployment are tracked separately.

| Phase | Development sequence | Exit evidence |
|---|---|---|
| P00 Baseline | Compare client features with workflows, record owner decisions and establish Git tracking | 310 distinct workspaces and 60 integration cases inventoried |
| P01 Foundation | Create pyproject and lockfile, FastAPI factory, settings, local PostgreSQL Compose service, Alembic, health routes, structured errors and CI | Clean checkout starts, empty database upgrades, readiness detects database failure and CI runs tests |
| P02 Identity and governance | Add registration, login, logout, recovery, customer and staff profiles, outlet grants, delegation, audit and versioned policy drafts | Expired grants, cross-outlet access and self-approval fail. Revoked sessions stop working. D10 |
| P03 Catalog | Add multilingual products, categories, packs, media, promotions, seasonal publishing, search and public storefront adapter | Published price matches detail view. Disabled products cannot be reached by saved URL. INT-01–03 |
| P04 Supply and inventory | Receive supplier lots, track bulk use, packaging waste, QC release, transfers, counts, reservations, passport and recalls | Duplicate receipt has one effect. Quarantined stock stays unavailable. Trace a recalled pack to its lot. D07 |
| P05 Customer orders | Add addresses, saved items, guest cart merge, quotes, checkout, order history, reservation expiry and cancellation | Two buyers competing for the last pack produce one reservation. Retry returns the same order. D03, D06 |
| P06 Payments and accounting | Build journal and invoice snapshots, sandbox payment adapter, callbacks, refunds, cash reconciliation and discrepancy queue | Duplicate and late callbacks are safe. Balanced entries and linked reversals reconcile to orders. D03, D08 |
| P07 Fulfillment | Implement picking, dispatch, delivery proof, collection sites, returns and restock decisions | Handover never reserves twice. Returns reconcile stock and refunds. D06, D08, D12 |
| P08 POS | Add outlets, shifts, cashier sales, receipts, offline cash queue sync, conflict review and daily close | Replay after disconnect produces one sale. Test full reversal and partial review separately. D08, D11, D13 |
| P09 Partners and trade | Implement agent storefronts, attribution, rewards, withdrawals, franchise agreements, royalties, wholesale commitments and aging | Reversals preserve history. Statements require independent review. INT-55–57 remain previews. D01–05, D09, D13–14 |
| P10 Admin and operations | Extend shared records with assignment, evidence, lookups, explicit actions, revision history, exports, HR and support | Verify all 310 rows, including 36 lookup and 20 action capabilities with nine overlapping. Review alone never posts |
| P11 Engagement | Add gifting, subscriptions, recipes, guides, community moderation, website editor, academy, assistant data access, automation and analytics | Retry creates one renewal. Unpublished content stays private. Reports match source records and respect scope |
| P12 Release | Run full API-backed frontend suite, concurrency and load tests, backup restore, migration rehearsal, staging rollout, monitoring and rollback drill | All applicable coverage rows have evidence. Verify real devices and receipt printing. Enable only approved policies |
| P13 Integration and production readiness | Close INT-29, 37, 39, 42, 46–48, 50, 53 and 59. Rehearse migration, restore and rollback | 60 sandbox integrations, immutable financial and recovery evidence, explicit hold on production |
| P14 Staging infrastructure | Build paired images, TLS proxy, isolated PostgreSQL, SMTP capture, backup and health checks | Ephemeral CI tests and rollback only. External deployment deferred |
| P15 Business policies and commercial configuration | [Sandbox policy review, calculations, dated guidance and snapshots](commercial.md) | Independent approval and explicit application. D01–D14 remain open for production |
| P16 Order notifications | [Worker, customer inbox and exhausted delivery recovery](notifications.md) | Concurrent claims, read isolation, bounded retries and audited manager requeue. D10 remains open |
| P17 Order email sandbox | [Preferences, localized capture, automatic retries and history](order-mail.md) | Consent withdrawal, scoped history and concurrent workers. No external delivery |
| P18 Order email templates | [Localized preview, review, publication and history](order-templates.md) | Independent review, pinned jobs and demo checkout through PostgreSQL. No external delivery |
| P19 Catalog import | [CSV dry run, independent review and draft reconciliation](catalog-import.md) | Duplicate and stale data rejection, atomic rollback and separate publication |

## First implementation milestone

1. Create the P01 project and test configuration. Document exact startup and test commands in resource/ once they run.
2. Run PostgreSQL locally, apply migrations twice and confirm the second run has no pending changes.
3. Exercise liveness, readiness and invalid requests in CI. Save the OpenAPI baseline.
4. Deliver the first end-to-end slice through P02–P03. An authorized editor publishes a fictional product and the storefront reads it from the API. Verify access denial and unpublishing before expanding to stock.

## Tracking

[Workspace coverage](workspaces.csv) and [integration coverage](integrations.csv) are planning snapshots from BIMKETHA-FRONTEND eef135a, docs/WORKSPACE-RULES.md and docs/FINAL-FRONTEND-REGRESSION.md. Replace pending with verified only alongside a backend test reference and result. Keep frontend fixture values confined to tests. Review [open decisions](decisions.md) before enabling each affected feature. A pending decision allows sandbox development.
