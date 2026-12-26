# P04 supply and inventory

API 0.4.0 adds warehouse, packaging and inventory commands. Start with [foundation](foundation.md), [identity](identity.md) and [catalog](catalog.md). Run `uv sync --locked` and `uv run alembic upgrade head`. Migration 0004 adds nine tables for suppliers, orders, bins, pouches, batches, balances, allocations, movements and replay records. It imports no sample stock. A catalog pack starts with zero available units.

## Authorization and retries

Use the [OpenAPI contract](openapi.json) for request types. The following routes accept GET for current records and POST for commands.

- /api/v1/outlets/{outlet}/warehouse
- /api/v1/outlets/{outlet}/packaging
- /api/v1/outlets/{outlet}/inventory

Use a current P02 session, configured browser origin and X-Bimketha-CSRF header. Managers and warehouse operators can execute day-to-day actions. Managers and reviewers can inspect deliveries, decide QC and counts, lift holds, decide damaged stock and recall lots. Receiving staff cannot approve their own receipt. The pack maker, count reporter and damage reporter cannot approve their own records. The quoting actor cannot accept that transfer. Only managers, warehouse staff and reviewers can read operational data in their assigned outlet.

Every POST includes action, key (a fresh UUID per intent) and reason. Retry the exact same payload with the same key. The actor, outlet, action and key identify the operation. The API returns the original id and state on replay. Read current state with GET. Changed input under the same key returns 409. Business conflicts roll back the transaction. Each successful change saves audit evidence. Inventory changes add movements with deltas, balances and references. The inventory response includes the latest 200 local movements.

## Exercise a fictional lot

Start with a published product slug black in the same outlet and pack SKU TEA1 at 100 g. Use a second authorized account for review. Send the extra fields below alongside the common command fields. IDs refer to the id returned by the named creation command.

| Route | Action | Data or effect |
|---|---|---|
| warehouse | supplier | name and contact |
| warehouse | bin | code A and capacity 2000 in grams |
| warehouse | order | supplier UUID, reference PO-1, slug black, grams 1200 and total LKR cost "2400" |
| warehouse | receive | order UUID, code BULK-84, bin A and future ISO expiry date. The whole order enters inspection once |
| warehouse | approve_receipt | order UUID. Alternatively reject_receipt then return_supplier |
| warehouse | materials | pouches 12 |
| packaging | pack | order UUID, code PACK-84, sku TEA1, units 9, rejects 1, waste 30 in grams |
| packaging | review | batch UUID. Stock remains unavailable |
| packaging | release | batch UUID. Independent approval credits nine units. A reject consumes inputs without stock credit |

Example request after replacing the order UUID with an actual order ID and generating a new key.

```json
{
  "action": "pack",
  "key": "aafeed37-9805-4274-968d-294f25417965",
  "reason": "Sample packing run",
  "order": "2b80d115-c031-4124-a183-55436358f69e",
  "code": "PACK-84",
  "sku": "TEA1",
  "units": 9,
  "rejects": 1,
  "waste": 30
}
```

The server normalizes g and kg packs to grams. The sample consumes (9 + 1) × 100 + 30 = 1030 g and ten pouches. It leaves 170 g and two pouches. The cancel_pack command reverses a reserved run once before review. Reserved input still occupies bin space. Lot codes are case-insensitive and unique across bulk and finished stock. Expiry includes the stated date in Asia/Colombo. This phase supports whole-order receiving and weight-based packing. Liquids, per-item conversion and commercial costing need separate rules.

## Stock lifecycle

- POST reserve with slug, sku, units and optional minutes (1–1440, default 15). Matching released packs are allocated by earliest expiry and then batch code. Shortages roll back all lines. Use the returned group UUID in consume or cancel_reservation. Expired reservations stop reducing availability immediately. Their release movements are recorded on the next successful inventory command at that outlet.
- POST transfer with batch UUID, destination outlet, units and quote in LKR. The quote reserves units. Use allocation with accept at destination, dispatch at source and receive_transfer at destination. The receiving product must have the same published slug, SKU and normalized mass. A single batch identity follows the stock. Source staff may cancel_transfer before dispatch.
- POST count with batch, current physical balance version and counted total. Use approve_count or reject_count with allocation. Stale physical counts and corrections below reserved units are refused.
- POST damage with batch and units. This removes the affected units from sale. Use return_damage at the reporting outlet, receive_damage at the original packing outlet and then release_damage or discard_damage after inspection. Receipt alone never releases damaged stock.
- POST hold, lift_hold or recall with batch on the original packaging route. POST recall_source with order on the warehouse route to block every child batch, including transfers and pending consumption. Removing a temporary hold never clears a recall.

## Storefront and checks

The [API storefront](https://github.com/Hasitha3513/bimketha-frontend/commit/b8fc375f0841ba482b29b2ae6a06e10b0bc5e883) shows available quantities on /catalog.html and looks up GET /api/v1/passport/{code}. The public result shows a released pack's source code, SKU, size, expiry and blocked and recalled flags. Supplier contacts and costs stay private. The [P05 cart](orders.md) reserves stock only when placing a test order. The existing simulation-only admin pages are unchanged. Staff commands are available through FastAPI. Use synthetic data until D07 provenance rights and D10 permissions are approved.

Run the disposable database checks in foundation.md and the optional two-repository HTTPS test in catalog.md. Local verification passed 36 backend tests and the Chromium journey covering QC, release, sign-in, language switching, source recall and withdrawal. The frontend build, lint and 26 test files passed. See [integration coverage](integrations.csv) for case references. UX-08 and UX-09 operational screens remain separate from the API checks.

The rollback rehearsal used `uv run alembic downgrade 0003` on a disposable database followed by two upgrades and drift verification. Downgrade drops the nine tables including inventory history. Preserve shared records with verified backups and a reviewed forward migration.
