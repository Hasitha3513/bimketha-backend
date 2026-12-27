# Storefront, publishing and offline prices · 03.04–03.07

[Checklist](backend-checklist.md) · [API 0.21.0](openapi.json) · [Migration 0024](../migrations/versions/0024_catalog_assets_and_aliases.py) · [Original catalog rules](catalog.md)

[Frontend ed8aec1](https://github.com/Hasitha3513/bimketha-frontend/tree/ed8aec16902bcab6d0f61096fe553d69bc648111)

පියවර 4/4 සහ Catalog කොටස 7/7 තහවුරු විය. Checklist 33/77 (42.86%) සිට 37/77 (48.05%) දක්වා වැඩි විය. ඉතිරි 40යි. එක් පියවරකට සමාන බරක් දී ඇත. මේ අගය production readiness මැනීමට භාවිත නොකරන්න.

## 03.04 · Customer reads

The API build serves home, shop, category, search, product and offers through catalog. It renders page slots from the engagement public projection in the requested locale. EN, SI and TA views share product IDs, packs, enabled categories, release windows and server pricing. GET /api/v1/offers filters active discounted packs after pricing, retaining outlet, search, category and cursor filters. Product detail still shows all public packs. Inactive or withdrawn items cannot be purchased by following a saved URL.

## 03.05 · Staff editor

Use the paired API frontend at `/admin.html?catalog&outlet=hq` as a manager or editor. A reason is required. Create or edit a category, then pick a CSV-created draft or enter a new product. Set translated names and descriptions, media paths, SKU, quantity, unit, whole-rupee price, offer and optional publication windows. Browser date controls convert local time to UTC. Save explicitly. After a conflict reload the current version before editing. Publishing or withdrawing uses the product version. The existing [import workflow](catalog-import.md) retains independent review. Import approval creates drafts only.

GET /outlets/{outlet}/catalog/products lists draft and publication pointers. GET /outlets/{outlet}/catalog/products/{slug}/history supplies scoped snapshots. Load a revision into the form, save it as a new version and publish separately. Existing slots and product history are preserved. All application routes in this report use /api/v1.

## 03.06 · Content, offers and media

Use `/admin.html?studio&outlet=hq`. Select page and locale. Use slot home, shop, offers, category-SLUG or product-SLUG. Enter base 0 for a new slot, otherwise the current release including a withdrawn one. Preview the saved draft, submit it, approve from an independent manager or reviewer and publish as a manager. Restore as draft copies the selected release into a new draft against the current slot. It requires a fresh decision. No automatic publication occurs. Scheduled discounts use the existing server pack offer rules.

POST /outlets/{outlet}/catalog/assets accepts a base64 JPEG, PNG or WebP and a reason. The input limit is 1,050,000 bytes and eight million pixels. Pillow rejects animation, applies orientation and creates a metadata-free WebP at up to 1920 pixels per side. The resulting bytes are deduplicated per outlet in PostgreSQL. Keep existing static paths under /media/. Uploaded paths use /media/upload-UUID.webp as a logical reference. The client resolves that reference against the correct outlet.

Only a manager, editor or reviewer can GET /outlets/{outlet}/catalog/assets/{asset_id}. Public GET /assets/{outlet}/{asset_id} requires an enabled, in-window published product or published CMS reference. Existing offline copies of formerly public content can remain until the user refreshes. No external images are fetched. The current sandbox stores the assets in PostgreSQL. Capacity, cleanup and usage rights need review before live use.

## 03.07 · Redirects, metadata and offline refresh

POST /outlets/{outlet}/catalog/aliases/{slug} accepts a canonical product slug and reason. An old slug cannot shadow a product, another alias or a new CSV import. It resolves by product ID within the outlet. There are no external destinations or redirect chains. Legacy /product/SLUG/ and /category/SLUG/ links, including /si/ and /ta/ prefixes, redirect to the API shell in the paired fixture. Static hosts need the API app shell fallback. Private browser-only demo IDs are never mapped to arbitrary server products.

The client updates document title, language, description, Open Graph, canonical and alternate links. Unavailable content removes canonical links and receives noindex. This metadata is rendered in the browser. Server rendering for crawlers that skip JavaScript is outside this sandbox. The default demo and deployment proxy were left separate.

Save offline catalog and Refresh saved prices fetch the server shelf page by page. The worker stores only public images and the snapshot for that outlet. A disconnected visit shows the dated snapshot. The live cart and quote service validate current prices, stock and authorization independently.

## Tests and recovery

Related requirements include UX-01-001 through UX-01-007, UX-01-010, EXT-004, EXT-008 and integration scenarios INT-01–03, INT-20, INT-29 and INT-53. This work covers API-build behavior. The legacy screen audit remains a separate baseline. D07 provenance, D09 benefits and D10 live permissions remain open.

Use the [disposable PostgreSQL procedure](foundation.md#verification). In the frontend run `npm run lint`, `npm test`, `npm run build:api` and install Playwright browsers. In the backend run `uv run --locked bash scripts/check.sh` and `BIMKETHA_API_BUILD=1 uv run --locked pytest -q tests/browser_catalog.py`. The [editor journey](../tests/browser_editor.mjs) and [catalog tests](../tests/test_catalog.py) exercise publication, availability, pricing, assets, history, aliases and offline isolation. Only test identities and synthetic commercial fixtures are used.

For shared data preserve revision 0024 and the media when rolling back a client. The new tables are catalog_assets and catalog_aliases. Downgrade to 0023 drops both and can strand references. Use it only in disposable fixtures. No deployment or production changes were made.

## Verification results

Backend 178 passed. Frontend 295 passed. Demo Chromium 119 passed. Paired API suite 5 passed across Chromium, Firefox and WebKit, including two Chromium editor and checkout journeys. Earlier runs had intermittent Chromium page loads and a WebKit form timeout. The final run used the disposable certificate fingerprint throughout Chromium and waited for page assets before interacting. Alembic upgrade, downgrade to 0023, re-upgrade and drift checks passed. The checklist records browser success for 108 of 133 operations. The remaining 25 have no recorded browser success yet.
