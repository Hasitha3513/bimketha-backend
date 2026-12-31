# BIMKETHA backend architecture

Proposed design for the [development plan](resource/roadmap.md). The [P01 foundation](resource/foundation.md) implements infrastructure and health checks. [P02](resource/identity.md) adds identity and governance. [P03](resource/catalog.md) adds catalog publication and public reads. [P04](resource/inventory.md) adds supply, lot traceability and stock controls. [P05](resource/orders.md) adds carts and unpaid order transactions. [P06](resource/payments.md) adds sandbox settlement, invoices, refunds and cash reconciliation. [P07](resource/fulfillment.md) adds fulfillment, proof, collection sites and inspected returns. [P08](resource/pos.md) adds outlet registers, cashier shifts, offline reconciliation and daily close. [P09](resource/partners.md) adds partner agreements, attribution, benefits, statements and wholesale credit. [P10](resource/records.md) adds versioned workspaces, operations, workforce and member support. [P11](resource/engagement.md) adds content publication, community, learning, gifts, refill plans, automation and outlet reporting. [P13 controls](resource/controls.md) completes the sandbox integration matrix against BIMKETHA-FRONTEND at 513fb6c. [P14 infrastructure](resource/staging.md) pairs the API with the frontend packaging at 8a73912.

## Deployment and structure

Start with one feature-based FastAPI application and one PostgreSQL database. This allows orders, reservations and audit records to commit together. Use Pydantic v2, SQLAlchemy 2 and Alembic. A separate worker process reads a durable PostgreSQL outbox for notifications and provider retries. Add caching only when measurements justify it.

    app/
      main.py                     application factory and router registration
      core/                       settings, auth dependencies, errors, logging
      db/                         engine, session and transaction helpers
      features/
        orders/
          router.py               HTTP parameters, dependencies and responses
          schemas.py              request and response contracts
          service.py              use cases and transaction boundaries
          domain.py               state transitions and calculations
          models.py               SQLAlchemy mappings
          repository.py           scoped queries and persistence
        inventory/                same pattern as needed
      workers/                    outbox dispatcher and scheduled tasks
    migrations/                   Alembic revisions
    tests/                        unit, integration, contract and journey suites

Routers call services. Services use repositories and public operations of other features. Only the owning feature writes its tables. The outer use case controls commit and rollback. Nested services share the session. Keep core free of commercial rules.

## Ownership

| Features | Authoritative data and responsibilities |
|---|---|
| identity, people, governance, records | Accounts, staff, outlet grants, delegations, versioned policies, review history and audit |
| catalog, promotions, content | Products, packs, translations, publication, seasonal pages, guides and price rules |
| warehouse, packaging, inventory | Procurement, bulk lots, yields, waste, quarantine, stock movements and reservations |
| customers, cart, orders, delivery | Addresses, quotes, order snapshots, collection, routing, cancellations and returns |
| payments, finance | Provider events, refunds, balanced journals, invoices and reconciliation |
| pos, partners, trade, rewards | Shifts, receipts, attribution, franchises, wholesale credit, points and commissions |
| engagement, subscriptions, reporting | Gifts, recurring orders, community, notifications, analytics and read models |

## API contract

Use /api/v1 and publish OpenAPI for a typed frontend client. Return stable IDs, UTC timestamps, currency codes and decimal strings for money. Use Decimal internally and NUMERIC in PostgreSQL. Record units explicitly and normalize quantities before comparison. Keep EN, SI and TA content separate from stable error codes.

| Proposed route | Contract |
|---|---|
| GET /health/live and GET /health/ready | Process health and dependency readiness |
| GET /api/v1/products | Published, enabled products with locale, filters and cursor pagination |
| POST /api/v1/quotes | Validate cart, delivery and promotions. Return total, revision and expiry |
| POST /api/v1/orders | Accept quote ID and idempotency key. Return order snapshot or conflict |
| POST /api/v1/outlets/{outlet}/pos/receipts | Validate prices, shift and tender and issue available lots once |
| POST /api/v1/pos/receipts/sync | Return accepted, already processed or review required per receipt |
| POST /api/v1/records/{id}/review | Check version, evidence and reviewer independence |
| POST /api/v1/records/{id}/apply | Recheck permission and source version before explicit action |

Use secure HttpOnly browser sessions, CSRF checks for writes and explicit allowed origins. Scope every query to the authorized account and location. Return errors with code, message, field_errors and request_id. Distinguish unauthenticated (401), forbidden (403), missing (404), stale or conflicting (409) and invalid input (422). Version editable records and reject stale writes.

## Critical transactions

- Checkout locks relevant stock rows in a consistent order, revalidates the quote, checks free stock and writes the order, reservation, audit and outbox together. Enforce a unique operation key per actor and command. Replay the saved result for matching input and reject changed input under the same key. Cancellation or expiry releases the reservation once. Dispatch or collection consumes the original reservation. Serialize fulfillment with payment and order locks before locking lots. Post inspected returns and linked reversals together.
- Call payment providers outside database transactions. Verify callback signatures, amounts, currency and order references. Deduplicate provider event IDs. Resolve late payments after expiry through reconciliation. Keep journal entries immutable and reverse with linked entries.
- Offline POS retains a durable client receipt ID scoped to outlet and device. Revalidate cashier authority, policy and stock on sync. Preserve rejected receipts for review. A replay must never duplicate stock, cash, points or commission.
- Freeze partner attribution at checkout. Record benefits at handover and linked reversals at refund in the same transaction as stock and payment changes. Serialize credit commitments, invoice conversion and payments within each outlet.
- Store effective policy versions on transactions. Separate draft, review, approval and application. Capture actor, scope, reason, revision and timestamp. Retry outbox events with bounded backoff and surface exhausted jobs for review.

## Workspace decisions

The records feature owns draft and revision storage, ticket replies, workforce items and supplementary sandbox books. The API evaluates a pinned policy snapshot using Node 24 with JSON over standard input. The snapshot is generated offline. Its digest is stored with each assessment. Clients submit named fields, evidence and source snapshots. Python validates permissions, versions and live source values, calculates financial amounts with Decimal and delegates stock and drawer commands to their existing services. The action, record version, audit and replay result share one database transaction. [P10 operations](resource/records.md) describes the lifecycle and runtime.

## Engagement

The engagement feature owns versioned entries and immutable command history. A unique plan and due-date slot protects refill preparation. Collection calls the existing cart service in the same transaction. Published content uses a locale-specific public projection. Editorial releases replace the prior slot after checking the base release and current grants. The assistant searches this projection. Reporting reads the existing outlet journals, till entries and operational records. [Engagement contracts and recovery](resource/engagement.md) describe the sandbox boundaries.

## Release verification

[Phase 12](resource/release.md) adds a startup rules probe, per-request timing and redacted route events. Readiness requires the expected schema head. Keep traffic away from an incompatible slot during migration. Versioned packaging reservations serialize machine and worker conflicts in the existing supply transaction. Bin relocation counts reserved inputs until the associated batch finishes. Only persisted server receipts are printable in the API register. A disposable Compose project exercises the previous and candidate APIs, load, restore failure and rollback in CI.

## Client migration

Replace synchronous writes in the frontend's src/shared/storage.ts one feature at a time through asynchronous adapters. Start with public catalog reads, then authenticated commands. Use one write authority per feature. Keep demo mode isolated and never silently fall back to local success on API failure. Preserve intentional offline queues. Import only reviewed data through a validated dry run with duplicate checks and reconciliation.

## Phase 13 boundaries

Operations owns versioned control cases, personal preference checkpoints and immutable retry evidence. Promotions owns campaign overlap, access and redemption. Checkout revalidates the saving and redeems after creating the order within the same transaction. Reporting joins the canonical order state. POS stores estimates separately from the partner ledger. Inventory owns sample allocations and movements. Public shelf and spotlight reads expose published catalog data only. See [contracts and recovery](resource/controls.md).

## Staging infrastructure

A dedicated Compose project isolates PostgreSQL, internal test SMTP, the non-root API and the TLS web proxy. The application role and migration owner use separate credentials. Only the proxy publishes a loopback port. Pair images by source revision and require schema compatibility before switching builds. The CI job runs only a disposable fixture. Deployment stays deferred until project completion. See [staging operations and evidence](resource/staging.md).

## Commercial policy history

The commercial feature owns a versioned PostgreSQL event stream per outlet and decision. Commands serialize on the stream, recheck actor grants and append audit evidence in the same transaction. The API resolves effective revisions and calculates simulations. A sandbox approval grants no authority to change checkout, stock, payroll, payouts or ledger entries. See the [commercial contract and recovery guide](resource/commercial.md).

## Order notification delivery

Orders owns its PostgreSQL outbox, in-app delivery state and retry evidence. A separate worker claims ready events using row locks and commits one publication at a time. Inbox queries enforce both account and outlet membership of the order. Manager requeue is independent of order state and financial processing. See [Phase 16 worker and recovery](resource/notifications.md).

## Order email sandbox

Orders snapshots an opted-in account and outlet preference revision when emitting an order event. Each event can have one email job. The notification worker rechecks that revision before writing a localized MIME message to a database-only mailbox. Preferences and attempts are append-only. Inbox publication and email capture use separate transactions. See [Phase 17 processing and recovery](resource/order-mail.md).

## Localized order templates

Orders owns an append-only per-outlet template history. The preview and sandbox worker share a plain-text renderer. A queued job pins the publication at order-event creation. The worker independently rechecks order email consent. See [Phase 18 review and recovery](resource/order-templates.md).

## Catalog import

Catalog owns CSV parsing, validation, immutable batch decisions and draft creation. An outlet lock serializes import application with ordinary product saves. Draft creation uses the existing catalog service and shared transaction. The import never publishes a product. See [review, reconciliation and recovery](resource/catalog-import.md).

## Account and staff access

[Steps 02.03–02.06](resource/account-access.md) keep identity responsible for proofs, contact bindings, device sessions and privacy review cases. Governance owns outlet permissions, policy revisions and audit. A verified contact never supplies a staff grant. Device identifiers are separate from session credentials. The browser uses a fresh authentication after switching. Identity reviews record decisions only. No documents, production KYC decisions, automatic erasure or new payment permissions are introduced.

## Storefront publishing

[Steps 03.04–03.07](resource/catalog-editor.md) keep product revisions, prices, alias reservations and immutable raster assets in catalog. Engagement owns localized CMS slots and their independent review history. An asset has an authenticated preview and a separate public route gated by a currently visible product or published slot. The API storefront resolves aliases to canonical product slugs before issuing cart commands. The service worker stores public shelf snapshots per outlet. Checkout never consumes a snapshot price.

## Customer accounts and benefits

[Steps 04.03–04.06](resource/customer-account.md) add customer-owned, outlet-scoped membership events and interest settings. Partners continues to own loyalty, referral and redemption balances. Records owns ticket responses. Orders owns transactional notices and email jobs. Engagement retains marketing consent. Only the published catalog and current inventory supply stock alerts and personalized offers. The customer credit ledger has no external payment adapter or checkout tender authority.

## Checkout selections and order review

[Steps 05.04–05.06](resource/checkout-center.md) keep the immutable purchase choices on the server quote. Orders rechecks the cart, catalog, promotions, partner agreement and collection site before accepting the quote. Activity reads reuse order events, payment audit records and fulfillment steps. An outlet review is an append-only exception workflow. It cannot approve payments or change reservations, fulfillment, or customer entitlements.

## Payment evidence and financial statements

[Steps 06.03–06.07](resource/finance-desk.md) keep evidence, decisions and credit requests in payments. Inventory adjusts the reserved lots under the order lock. Finance posts immutable linked reversals, recognizes net sales at handover and combines web, till and posted workspace entries. Period close captures an independently reviewed set of entries, with server posting time as the cutoff. The API storefront and operations desk use the same outlet data.

## Supply desk

[Steps 07.03–07.06](resource/supply-desk.md) use warehouse for quotations, purchase orders, receipts, quantity returns and bin capacity. Packaging owns the SKU bill of materials, input reservations, worker slots, QC and release. Inventory owns FEFO, holds on stock, movement history and transfers. The supply desk links immutable evidence to those records. Commands share the existing outlet lock, actor-scoped replay key and audit transaction. Public QR links use the restricted passport projection.

## Delivery and collection controls

[Steps 08.02–08.04](resource/delivery-desk.md) extend versioned delivery options with capacity and locality matching. Orders freezes the fee and zone revision and rechecks eligibility before reserving stock. Delivery owns assignment, proof and return transitions. A COD commitment retains the original lots until handover or inspected cancellation. Payments and finance capture only upon receipt. Settlement and refunds use POS shift locks and append linked ledger entries in the same transaction. Customer tracking excludes proof and staff notes.

### POS terminal and benefits

[Section 09](resource/register.md) uses the server register at the admin POS route. POS owns shift-bound holds and independent discount reviews. Catalog controls revisions, inventory issues lots by expiry and finance records net tenders. Partners serializes approved redemptions and earnings by outlet, keyed to the receipt for reversal. A failed command rolls back the whole sale. Offline cash uses the existing device-scoped receipt identity. Training stays outside all write paths.

### Partner network and settlement

[Section 10](resource/partner-network.md) extends the partner command and desk contracts. Existing immutable requests retain identity references, agreement revisions, storefront decisions, lead events, samples, quotes and payment evidence. The active agreement binds outlet, owner and territory. Inventory owns sample movements. Order attribution drives reports and the partner ledger. The sandbox links manual bonus entries to the original commission source for refund compensation. Commercial policy previews remain isolated. Franchise settlements recheck statement coverage and net liability. Distributor commitments reserve credit once under the same outlet lock as invoices and payments.

## Admin workspace boundaries

[Steps 11.04–11.08](resource/workspace-controls.md) use the same record and revision store for the admin selector and operations page. Routing identifies review-only work, live lookups, references to existing domain objects and explicit commands. Recheck references at submission and approval. The owning operation and its receipt share a transaction. A separate reviewed correction preserves the original effect and audit trail. Staff links rely on existing outlet grants. The personal file and manager export have separate projections.

## Scheduled engagement and reporting

[Steps 12.02–12.05](resource/engagement-operations.md) reuse engagement entries for one-shot jobs with indexed due times and sealed, revision-specific consent snapshots. The worker and operator share the outlet transaction lock and the same execution logic. Templates use the existing local inbox and rules use the existing alert slot. Orders keeps separate transactional consent. Customers owns gift card balance redemption and cart owns bundle collection. Aggregate reports read posted journals, inventory movements, staff revisions and partner ledger entries for one authorized outlet. The UI forecast never enters those queries.

## Final acceptance and opening data

[Section 13](resource/final-acceptance.md) keeps production decisions outside simulation history. The API reports the live gate as disabled. The paired frontend must confirm both sandbox mode and the disabled gate before presenting the commercial editor. Only explicit owner evidence can support a future production change.

The [opening data rehearsal](resource/opening-map.md) creates a transactional verification schema on local PostgreSQL. No API writes, Alembic application tables, background workers or live import routes are added. Only the disposable recovery drill persists synthetic rows in a separate database. Activation and rollback are governed separately by the [release plan](resource/rollout-hold.md).

[Storefront information](resource/storefront-information.md) uses approved engagement pages per outlet and locale. Delivery owns mutual site visibility and checkout capacity. Public opening hours remain editorial. Catalog owns original product media, the customer cart owns quantities, and authenticated operations owns support tickets. Checkout displays the same published policies as the storefront.

## Stage A · Quotation receipt, staff and cost allocation

[Stage A](resource/stage-a.md) extends the records feature with reviewed recipient assignment and an authenticated outlet inbox. Only the designated account may acknowledge an issued quotation. Governance owns outlet grants. The employee link checks the current role and cannot grant authority. Records calculates monthly depreciation, reviewed offsets and net tagged spending. Finance consumes posted entries with their original reversal references. Browser estimates have no posting authority. Migration 0031 indexes the buyer projection. Existing unallocated journals remain valid.

## Stage B · Source-backed reviews

[Stage B](resource/stage-b.md) keeps source selection and assessment in records. The server verifies outlet, current values and proof at each transition. Delivery events, sent allocations, bank receipts and net refund eligibility come from the owning domains. Physical inventory and unreserved availability are separate measures. Approved calculations and evidence remain immutable revision snapshots. Only an explicit domain command can post changes. No storage migration is required.

## Stage C · Linked review boundaries

[Stage C](resource/stage-c.md) uses manager-only outlet choices for 101 reference-based workspaces. Records resolves the selected domain identity again at save, submission and approval. It validates the projected fields and version, and preserves evidence in the existing JSON revisions. Orders derive their outlet from checkout quotes. The reviewer sees the authorized snapshot and cannot enumerate staff or domain records through the picker. Approval records a decision without issuing a domain command. Session authentication locks account and session rows with PostgreSQL FOR NO KEY UPDATE to allow concurrent foreign key checks during refresh.

## Stage D · Manual evidence and review receipts

[Stage D](resource/stage-d.md) covers 162 worksheets with no lookup, reference or Apply. The records service rechecks the submitted version, independent reviewer, grants and current assessment. Approval requires the reviewer to confirm the exact evidence and summary. A mismatch aborts the transaction. The existing revision stores the verification, reviewer, reason, timestamp and assessed snapshot together. History retains the original decision after archival. Earlier approvals receive no retroactive verification.

The manual evidence may refer to a document outside the system. A match confirms what the reviewer saw and attested to. It cannot establish authenticity of that document. Proposal receipts identify the next action in the owning process. No receipt authorizes a payment, changes consent, activates a commercial term or runs recovery.

## Stage D · Separate business actions

[24 follow-ups](resource/stage-d-actions.md) use the existing records transition route with an explicit execute command. Apply retains its original 20 routes through the action dispatcher. The maker prepares action inputs before submission. An independent reviewer checks them and signs the proposal. The maker must then explicitly execute the approved version. The service checks live grants, the immutable approval snapshot, due date, assessment and owning source before committing the effect, result ID, execution revision and audit event together. Replays of the same actor and command return the saved result.

Warehouse, packaging, delivery, partner, engagement, identity and operations retain their domain rules. Records stores calendar visits, clearance and artwork, inspections, time and financial references and verification receipts. Financial entries use the existing immutable journal and posted invoice balance controls. Verification of a member choice, session revocation or agreement cannot create that permission. Restore tests use operator settings in an isolated PostgreSQL temporary table. The full database rehearsal remains a separate local operator command.

## Stage E · Storefront recovery and presentation

[Stage E](resource/stage-e.md) links the published tea catalog to the guest bag and the existing authenticated gift quote. Only orders computes packaging and confirms inventory. The browser retains reference photo choices and device appearance. Engagement validates two outlet and locale scoped page slugs at draft, revision and publication. The seasonal value selects a fixed presentation. The sample percentage is educational and has no financial authority. Module retry accepts only the current build’s same-origin catalog preload. Admin and public builds retain their existing access boundaries.

## Stage F • Review worksheets

The records feature exposes a manager-only worksheet preview. It runs the same server policy as save, without writing a draft. The outlet projections in records/assistance.py read existing domain data for the [listed workflows](resource/stage-f.csv). Use an explicit selection, bind the outlet, ID, version and projected fields, and re-read on save, submission and approval. Reject mismatches. Never infer that the remaining staff observations were verified. Signed review and domain execution stay separate. Preserve existing snapshots at revision 0031. See [compatibility and verification](resource/stage-f.md).

## Stage G • Paired Docker package

The web image serves the API build from the same TLS origin as FastAPI. Nginx resolves the storefront and admin entry points and their supported aliases. Unknown routes retain 404 responses. The public admin HTML contains no grant or session. The server resolves account, outlet and role for each protected request. The [local verification](resource/stage-g.md) runs on disposable volumes with a synthetic, short-lived manager grant. It verifies a ticket through Chromium, FastAPI, PostgreSQL and a separate restored database. No API or schema change is required.

## Stage H • Data preparation and release review

[Stage H](resource/stage-h.md) keeps catalog validation and independent approval in the existing import service. The browser checks image availability on the package and reports local storage counts on demand. Neither signal grants authority. The database inventory uses a read-only repeatable snapshot in a disposable fixture and returns table counts without row values. A separate offline plan checks proposed database settings without opening a connection. The runtime remains sandbox or staging only. Any future live connection, import or cleanup needs a separate release decision.

## Stage I • Period evidence and statement matching

The [41 worksheet scopes](resource/stage-i.csv) are read projections in the records feature. The manager-only period endpoint reads authorized outlet events, posted journals and approved evidence. It uses Colombo dates, decimal totals and the existing worksheet source snapshot. The client may select evidence and supply a control total. The server independently re-reads the source at preview, save, submit and approval. A mismatch requires a new review. Other outlets require separate grants and never enter the saved snapshot. Review cannot execute a posting.

[Stage I](resource/stage-i.md) describes scope exclusions, daily statements, test evidence and rollback. API 0.35.0 is additive. Alembic stays at 0031.

## Stage I.03–04 • Restricted and document evidence

The [evidence register](resource/stage-i.md) uses the records command, approval and revision boundaries. A manually checked extract has a stable key per outlet and workflow. The records lock serializes edition approval, withdrawal and linked decisions. A registered approval binds the maker and independent signer's current grants. A newer approved edition, archive, expiry or grant change invalidates existing selections. The server checks the latest edition before filtering out withdrawn copies to prevent fallback.

Managers use exact restricted references. Customer offers and POS shifts are checked against the owning tables. For the other restricted workflows, the registering manager can retrieve only the configured projection. Document review keeps comparison fields separate from registered values. Reviewers can inspect assigned submissions. The lookup confers no execution authority. External verification stays with staff and the issuer. Existing API 0.35.0 period reads continue in 0.36.0. No migration is required.

## Stage I.05–06 • Comparisons and policy simulations

The [scenario workflows](resource/stage-i.md) use approved original worksheets or the latest independently approved outlet governance revision under a workflow-specific simulation key. The records service owns the source projection and rechecks changes against the existing worksheet rules. The governance repository serializes policy reads and revisions. A newer pending policy pauses simulation. Each bound source records the selected ID, the calculation and a version derived from the template, rules and submitted fields. A comparison is saved as a separate review. Existing record commands supply the audit, retry and independent approval boundaries.

There is no execution route for these 29 reviews. The separate commercial feature remains authoritative for its own sandbox calculations. Scenario results cannot apply a commercial policy or change any live decision. API 0.37.0 reuses the policy and worksheet revision tables at Alembic 0031.

## Stage I.07 device and provider evidence

The records feature accepts signed sandbox evidence for ten reviews through a dedicated server callback. It authenticates the exact request bytes with an outlet, workflow and issuer key. The callback has no browser session or posting authority. Alembic 0032 stores immutable observations with separate operation and event uniqueness constraints. API 0.38.0 uses an exact manager lookup and rechecks the linked fields at review boundaries. Missing and late readings keep the manual route available.

The [adapter contract](resource/stage-i.md) covers evidence only. It cannot charge payments, actuate hardware, run restores or establish live health. INT-07, INT-24 and INT-54 retain their existing ownership. D04, D07, D08 and D10 still require owner decisions.

## Stage K • Migration preparation

The [preparation tools](resource/stage-k.md) have no API route, execution mode or release authority. Catalog owns the CSV schema and draft review. An offline comparison checks the supplied SKU controls. Opening stock references scoped catalog packs by SKU, product slug and grams. Financial controls remain per outlet. A paired rehearsal uses the existing transactional opening schema and rolls it back. Count-only cleanup review uses the read-only inventory, never a record-selection or deletion query. CI checks an empty application schema before any fixtures.

The API bundle excludes the named demo providers. The demo graph remains available independently. Neither a static marker, a browser key nor a source label proves that stored data is disposable. The owner retains authority over data provenance, commercial terms, media, retention and rollout.

## Stage L • Offline owner review

[Owner review preparation](resource/stage-l.md) uses the public questions and register as read-only input. The private CSV validator reports structure and date groups only. It has no application credentials, database access, signature verification or commercial execution path. The production register and deployment hold remain independent of worksheet contents.

## Stage M • Business operation evidence

The [business audit](resource/stage-m.md) checks scoped frontend operations, service outcomes and PostgreSQL revisions. A full workspace run reports its verified row count. The offline evidence checker requires all 310 and compares separate admin and integration registers to local test reports. The single-order reconciliation test uses existing commands and checks the resulting stock, fulfillment, partner, payment and accounting records. No new write path, schema revision or commercial authority is introduced.

## D10 · Outlet roles and permission revisions

[Role administration](resource/d10.md) extends UX-06-009, UX-12-005 and UX-15-006. Governance owns outlet assignments, the active position, profile revisions and their audit events. Identity projects the effective map for navigation. Each feature passes its server-owned area and, where applicable, command to the shared authorization check. Its existing account, transaction, version, inventory and independent approval rules continue to apply. An area-specific role never overwrites the stored position. Exports require both export permission and access to their source.

Migration 0033 adds the optional assigned roles to an outlet grant. Protected positions remain operator-provisioned. Staff assignment and profile approval are separate authorities. Policy revisions under the internal d10: prefix cannot be addressed through the ordinary policy key grammar. Only the latest independently approved version applies. Sandbox access changes do not authorize a production release.

### D10 · Approval and staff boundaries

Migration 0034 adds optional boundaries on the existing outlet grant. All assigned positions share one time window, POS register and set of storage bins. Governance checks duty on membership projection and each authorization. Only the Business Owner can grant temporary sensitive access to a Super Admin in the same outlet. The API verifies the approving grant, account and expiry on use. Scope edits use grant versions and require an audit reason.

The seven approval ceilings share the role revision and its independent approval. Feature services derive values from the transaction, including the original supply cost for stock and the original basket for discounts. POS checks shift and receipt references before replay. Supply follows the source lot to the bin and blocks operations without an attributable location for restricted staff. See [D10 defaults and limitations](resource/d10.md#approval-limits).

## D11 · Controlled offline POS

The [offline controls](resource/d11.md) extend the existing POS read, command and receipt sync contracts for UX-07-025, UX-12-036 and INT-24. Governance owns the reserved d11: policy stream. POS owns register activation, server timestamps, rolling exposure and conflict posting. Proposal, approval and renewal share the audited POS command transaction and idempotency keys. Existing policy revisions, POS actions and receipts provide the source of truth at schema 0034. No browser timestamp, local queue count or published guidance authorizes posting.

The API browser caches the current shift window and stock. It serializes queue updates by outlet and register across tabs, protects new stored tickets with Web Crypto and retains uncertain submissions. The server checks the active role, grant, shift, terminal, rules, prices and stock under the same POS lock before issuing a receipt. Replays resolve to the previous outcome before spending additional exposure. Independent review cannot bypass current issuance checks. Production decision D11 remains open.

## D06 · Delivery and return configuration

[Owner delivery settings](resource/d06.md) use the governance policy log and a separate approval under the outlet delivery lock. Delivery owns serviceability, tariffs and shipment transitions. Orders pass discounted merchandise and packaging to the delivery calculation, revalidate the quote on checkout and freeze the result in order options. Payments enforce the selected COD mode. A delivery step and its optional customer inbox event commit together. Returns use the original terms, fulfillment stock inspection and existing independent disposition and settlement controls.

API 0.42.0 extends the 0034 schema through existing versioned policies, quote options and fulfillment evidence. No backfill or migration is required. Keep the previous paired API and UI only for outlets without D06 orders. For an active outlet restore earlier rates through another approved revision so old orders remain readable.

## D08 · Refund settings

[Refund governance](resource/d08.md) owns the outlet policy stream `d08:refunds`. Its key cannot be written with a generic policy key. The Business Owner proposes a version and an independent administrator approves it. The latest approved policy supplements D10 controls when requesting, reviewing and posting a refund. The original order, receipt, inventory and tender records stay authoritative. A policy revision has no posting side effects.

Payments computes the cumulative refund against the invoice. POS owns net exchange estimates, review and original tender reversal. Delivery checks the last inspection before posting and retains the D06 handover window and COD settlement requirements. Each posting records its evidence in the same transaction. API 0.43.0 reuses the 0034 policy, audit, action and shipment tables. No data rewrite or schema change is required.

## D08 · POS exchange posting and store credit

[Exchange posting](resource/d08.md) extends the existing register and refund policy. POS serializes operations per outlet, rechecks D10 scope on the original receipt and refund shift, and links partial adjustments through the exchange review ID. The immutable receipt remains the price and lot source. Inventory owns the reservation, release, quarantine and issue transitions. Partners posts cumulative reward deltas. Finance records matching clearing entries, drawer movements, external tender refunds and store credit liabilities. Approval only reserves stock. Posting commits all effects and the command result together.

The signed-in member owns the [credit wallet](resource/d08.md). Amount-specific consent covers one refund case. A separate ten-minute permit covers one payment. Online authorization and current balance are checked during checkout. Offline synchronization cannot issue or spend credit. Migration 0035 adds immutable credit events and a nullable exchange reference on POS journals. PostgreSQL 17 enforces uniqueness even for original entries with a null exchange. Older policies default to both features off.

## D09 · Outlet loyalty

[Advanced loyalty](resource/d09.md) reuses reviewed governance revisions and the append-only partner ledger. Governance owns outlet configuration. Checkout stores its earning revision, fulfillment computes eligible paid merchandise, and the register posts against server prices. A connected register checks the approved reservation, current revision and basket cap together. Offline intake earns only on successful posting. The member and partner views share a FIFO projection of awards, redemptions, linked adjustments and calendar expiry. Expiry does not rewrite entries. Owner review of a negative balance creates an audit record and never grants points.

Migration 0036 adds nullable revision references to customer orders and partner entries, plus the origin of a partial adjustment. Existing records retain legacy treatment. The API version is 0.45.0. Independent sandbox approval is separate from production consent.

## D07 · Batch provenance and public passports

[Batch controls](resource/d07.md) extend [the supply desk](resource/supply-desk.md) and INT-04, INT-05, INT-06 and INT-25. Governance owns reviewed outlet policy revisions. Packaging holds the evidence snapshot, generates the reference in the existing serialized supply transaction and checks the current policy at release. Warehouse remains authoritative for supplier lot, accepted receipt, bin, expiry and input quantities. Inventory owns allocations, holds and recalls. Trace results respect the actor's outlet and storage restrictions.

API 0.46.0 removes supplier lot codes from all public passports. The allowlist restricts origin and date fields to the intersection of the independent release decision and the current disclosure policy for configured runs. The batch code itself includes the manufacturing date. Migration 0037 adds nullable evidence without changing existing stock. The public view has no supplier, verifier, certificate or evidence fields. Approval of a sandbox revision does not establish commercial rights or production readiness.

## D05 · Settlement cycles, reconciliation and disputes

[Settlement controls](resource/d05.md) extend the [partner network](resource/partner-network.md). Governance owns reviewed settings per outlet. Finance remains the source of posted cash, COD and remittance entries. Partners derives completed calendar periods, freezes statement terms and calculates available amounts from reconciled entries. The existing partner workflow posts approved adjustments and payouts under its outlet lock. The review desk takes the outlet lock before the partner lock. Immutable events record the finance investigation, manager decision, escalation and independent Owner outcome.

API 0.47.0 adds owner policy and staff settlement review endpoints. Migration 0038 adds an append-only event table. The first approval applies to unreported activity. Historic posted statements retain their original dispute process. No background transfer or external payment is initiated.

## D04 · Commission payouts

[Commission controls](resource/d04.md) use outlet policy revisions and the existing partner requests and immutable ledger. Checkout preserves the commission rate. Paid handover links the earning to the current clearing policy. The withdrawal snapshot records the agreement revision, payee verification event, payout revision and exact earning allocation. A return request takes the partner lock before changing the shipment state. Finance review and posting acquire the outlet lock before the partner lock. Transfer recording revalidates roles, availability, caps, posted [D05 statements](resource/d05.md) where enabled and independent decisions.

Migration 0039 adds a nullable payout policy reference and immutable payout events with actor replay keys and unique transfer references per outlet. The public partner view omits bank verification references and evidence. API 0.48.0 records sandbox transfer evidence only. Owner approval of the sandbox controls does not approve actual disbursements.

## D03 retail tax

[Tax settings](resource/d03.md) use the independently approved governance stream for each outlet. The commercial simulator stays isolated. Orders and POS calculate discounted merchandise per line and freeze public tax details in the existing JSON snapshots. Payments owns the linked refund credit in migration 0040. Exchanges use original allocations and separately price replacements. Partner rewards exclude the recorded tax. The server rejects stale quotes, mismatched tenders and offline issue with active tax. Registration and accountant references remain in governance. Sandbox rules confer no production approval.

## D02 monthly franchise royalties

[Franchise royalties](resource/d02.md) bind outlet policy revisions to a signed agreement reference and version. POS issue and fulfilled web sales record eligible turnover under the partner lock. Reversals follow the original ledger link. Monthly calculations retain historical rates. Configured turnover carries no separate per-sale royalty deduction. Finance prepares statements, receipts and credit offsets. Business Owner review and Finance posting recheck authorization, amounts and D05 reconciliation. Migration 0041 adds a nullable ledger policy reference and append-only events with actor replay keys and outlet evidence uniqueness. Partners see their own posted amounts. Live terms remain open.

## D01 monthly agent bonus

[Agent bonus settings](resource/d01.md) use independent outlet governance approval. Each included handover or register issue records a non-payable sales basis in the partner ledger. The first included revision for an agent and month determines the award terms. The partner service evaluates net sales and holds again at review, approval and posting. Monthly awards reference the original basis. Reviewed reversals reference the award. D04 withdrawal and D05 statement logic recognize the award and reserve it when eligibility is lost. Migration 0042 adds a nullable policy link and append-only bonus events. Activation disables the manual bonus path for that outlet. The commercial simulator and live decision register remain separate.

## D12 collection and release

[Collection policy](resource/d12.md) uses independent source-outlet governance approval. Checkout serializes capacity with the inventory outlet lock and pins the approved revision to each new pickup shipment. Delivery owns custody, exceptions, proof, hold deadlines and order-bound pass digests. A recipient change rotates the code. The notification worker consumes due reminders in the inbox transaction. Expiry blocks release without releasing inventory. Evidence of return or recovery enters the existing inspection, payment and rewards workflow.

## D13 referral decisions

[Referral rules](resource/d13.md) use outlet policy revisions. Partners serializes reservations across paid handovers and posted register receipts. One row per outlet and buyer records the net basis, policy, deadline and payout reference. Review, append-only reward entry and audit share a transaction. Refund processing uses the same partner lock. POS sync relies on the original receipt identity. Staff supply a reason and the expected state on every decision.

## D14 · Wholesale credit

[Wholesale credit](resource/d14.md) uses independent governance revisions per outlet. Partners owns buyer facilities, commitments, matched invoices, receipts, allocations and write-offs. The finance review route checks D10 permissions, agreement revision and the Business Owner decision separately from ordinary partner posting. All changes take the partner transaction lock. An approved quote authorization is evaluated against the order amount and revision at reservation, approval and posting. Invoice conversion transfers exposure from the commitment to its invoice. The notification worker adds dated notices in the same PostgreSQL database. Review records use the existing request, operation and audit tables. The additive migration retains prior sale and allocation history.
