# Section 07 · Warehouse, inventory and packaging

[Checklist](backend-checklist.md) · [Frontend 8121ba1](https://github.com/Hasitha3513/bimketha-frontend/tree/8121ba161809e7da399af6ab3bdfad4f873df946) · FastAPI 0.25.0 · Alembic 0028

The API build exposes Supply desk from Operations for active warehouse, manager and reviewer grants. The paired client reads and writes PostgreSQL through FastAPI. Use the existing published test SKU and an outlet with no stock. Use synthetic suppliers, costs and lots. [Decisions](decisions.md) D07, D08, D10 and D12 remain open for real provenance, commercial rules, grants and custody.

## 07.03 · Procurement

Use GET and POST /api/v1/outlets/{outlet}/warehouse/desk alongside warehouse commands. Register a supplier and a bin. Compare unexpired total prices in LKR for one request code with identical SKU family and grams. A different reviewer awards one quotation per request. The server takes supplier, product, weight and price from the stored offer. The existing direct purchase path remains available for compatibility.

Receive a purchase in full against its unique supplier lot. Inspection holds the shipment outside available stock. A different reviewer accepts or rejects the receipt. Return rejected bulk or the unused portion of accepted bulk in grams. Reserved and consumed quantities are excluded. Partial returns release bin capacity. A retry with the same actor, action and key has one effect.

## 07.04 · Stock control

The inventory API tracks FEFO reservations, consumption, cancellation, temporary holds, transfers, damage quarantine and disposition, and independent counted adjustments against a physical stock version. Transfer acceptance and receipt belong to the destination outlet. Dispatch belongs to the source. For each batch the desk compares opening zero plus all positive movements less issues plus signed count adjustments against the current balance. It uses the full ledger, even though the recent movement list displays up to 200 records. Bin moves preserve space occupied by unfinished runs.

## 07.05 · Packaging

The BOM uses the published gram weight and one pouch for each good or rejected pack. A 100 g run with nine good units, one reject and 30 g waste reserves 1,030 g and ten pouches. Starting with 1,200 g leaves 170 g. Yield is good grams divided by all input grams. A cancelled unused run restores its inputs. QC rejection consumes them without creating saleable stock.

Use a manager to book an active warehouse worker and machine. Time is in minutes from midnight in Sri Lanka. The current worker or maker can record labour once against the active slot version. Worked minutes cannot exceed the booking. The hourly amount is a sandbox cost estimate rounded to cents. Recording labour prevents rescheduling or restoring used inputs. A separate reviewer must release finished stock. A recalled worked run can be rejected.

## 07.06 · Trace and recall

Finished lot, supplier lot, expiry, SKU, QC, labour and label requests share server references. A label request is bounded by run size and 200 copies per request. The append-only log records the requested layout and quantity. Browser printing cannot confirm physical output. QR codes open the public passport with the finished lot code, SKU, weight, permitted [D07](d07.md) fields and safety flags. Staff, prices, supplier contacts and evidence remain private. Recall follows the batch into destination inventory, blocks new labels and stops checkout, POS and dispatch.

## Evidence and recovery

Relevant screens include UX-06-015–022, UX-07-024, UX-08-001/003–006/008–013/015–017/020/022–029, UX-09-001/002/005–012/014/015/017/018 and UX-12-039/040. See [integration fixtures](integrations.csv) INT-04, 05, 06, 25, 27, 31, 43 and 44. The API desk is tracked separately from the original demo screen flags.

Run scripts/check.sh against disposable PostgreSQL. Inspect [supply tests](../tests/test_supply_desk.py), [inventory](../tests/test_inventory.py), [scheduling](../tests/test_release.py) and [checkout](../tests/test_orders.py). After npm run build:api in the paired frontend, run BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py. The two product cases use [the Chromium supply journey](../tests/browser_supply.mjs) and check the resulting SQL rows and audit event. The other cases exercise the general storefront in Chromium, Firefox and WebKit.

Back up before migration. Revision 0028 adds returned grams, backfills earlier full returns and creates immutable supply entries. Downgrade to 0027 is supported before writing new evidence. Once evidence exists, fix forward or restore a verified pre-upgrade backup in isolation. No external deployment or live data is required.
