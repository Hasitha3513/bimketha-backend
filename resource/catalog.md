# P03 catalog and publishing

API 0.3.0 adds outlet-specific catalogs. Follow the [database guide](foundation.md) and [identity guide](identity.md). Apply `uv run alembic upgrade head` before serving requests. Revision 0003 adds catalog_categories, catalog_products, catalog_revisions and catalog_packs. Deferred foreign keys ensure draft and published pointers belong to the correct product. The downgrade to 0002 deletes all catalog data. Exercise it only on disposable databases. For shared deployments take a verified backup and plan a forward repair.

## Editor workflow

Use a verified P02 editor or manager with a current grant for the target outlet. Use HTTPS, include credentials and send the configured Origin and X-Bimketha-CSRF header as in P02. The following example assumes outlet hq. Use authorized media already available under the frontend /media/ path. P03 stores references only. No file upload or remote image fetching is performed.

1. POST /api/v1/outlets/hq/catalog/categories/tea with the following JSON. Category changes take effect immediately. GET /api/v1/outlets/hq/catalog/categories returns current versions including paused categories.

```json
{"version":0,"reason":"Test collection","enabled":true,"name":{"en":"Tea","si":"තේ","ta":"தேயிலை"}}
```

2. POST /api/v1/outlets/hq/catalog/products/black with a complete draft. This fictional example includes a promotion. Adjust its dates for local testing.

```json
{
  "version": 0,
  "reason": "Initial sample",
  "category": "tea",
  "name": {"en":"Black tea","si":"කළු තේ","ta":"கறுப்புத் தேயிலை"},
  "description": {"en":"Loose leaf tea","si":"තේ කොළ","ta":"தேயிலை இலைகள்"},
  "media": ["/media/1.jpeg"],
  "packs": [{
    "sku": "BLACK-100",
    "size": 100,
    "unit": "g",
    "price": "2000",
    "offers": [{
      "kind": "percent",
      "amount": 20,
      "label": {"en":"Seasonal","si":"වාරික","ta":"பருவகாலம்"},
      "starts": "2026-01-01T00:00:00+05:30",
      "ends": "2027-01-01T00:00:00+05:30"
    }]
  }]
}
```

3. POST /api/v1/outlets/hq/catalog/products/black/publish with `{"version":1,"reason":"Release sample"}`. Replace the version with the latest response value. The response includes the stable product ID and draft and published revision IDs. GET the editor product URL to retrieve current draft content. Send only editable fields, reason and current version when saving another draft. A new draft preserves the prior public release.
4. POST to the same product's /unpublish action with the current version and a reason to withdraw it. Stale or duplicate writes return 409. All successful changes write an audit event in the same transaction. A category pause hides all releases under it without discarding them.

## Public contract

- GET /api/v1/categories?outlet=hq&locale=si lists enabled categories.
- GET /api/v1/products?outlet=hq&locale=en&category=tea&q=black&limit=20 searches names, descriptions, slugs and SKUs. Pass next_cursor as cursor with identical filters for the next page. Limits range from 1 to 50.
- GET /api/v1/products/black?outlet=hq&locale=ta uses identical visibility and price rules. Missing, unpublished, paused, future and expired products return 404. Locale defaults to en.
- A variant is identified by product ID and SKU. Prices are decimal strings in whole LKR, consistent with the current frontend. Fixed and percent savings compete without stacking. Percent savings round half up and ties favor the first offer. Product and promotion windows include the start and exclude the end. Product starts and ends are optional. All supplied timestamps must carry offsets.
- D03 tax, D07 provenance and D10 production role approvals remain open. Catalog prices are display values. P04 owns stock and P05 must reprice and validate orders on the server.

## Storefront and verification

The [frontend adapter](https://github.com/Hasitha3513/bimketha-frontend/commit/3b391d0d7842d0140a1b4337b439b551da745e4a) adds /catalog.html?outlet=hq. Serve the frontend and /api/v1 on one HTTPS origin or set VITE_CATALOG_API to a same-site HTTPS API origin before building and configure BROWSER_ORIGIN on the backend. The existing demo homepage and admin studio remain independent. The new page shows the first image, language, search, filters, packs, detail and email login. The bag count is a transient detail-page preview. It resets on navigation. No stock reservation or checkout occurs.

Run the [foundation checks](foundation.md) with a disposable database. Before removing the database, build the sibling BIMKETHA-FRONTEND checkout using npm run build with no VITE_CATALOG_API override. With OpenSSL, Node, Playwright and Chromium available, run `uv run --locked pytest -q tests/browser_catalog.py` from the backend. It starts a temporary HTTPS server, uses synthetic identities and a test mailbox, and requires no external delivery. The optional cross-repository test runs locally, separately from backend CI.

The P03 local run passed 27 backend tests and one Chromium journey. INT-01–03 cover paused publication, saved URLs after withdrawal and LKR 2000 becoming 1600 across listing, detail, preview quantity and login. UX-12-007 and UX-12-008 have API support. Their full admin workflows remain pending.
