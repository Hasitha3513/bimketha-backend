# API foundation · 01.03–01.05

[Checklist](backend-checklist.md) · [Frontend 0e466ee](https://github.com/Hasitha3513/bimketha-frontend/tree/0e466ee1b6b867d27d8613165adee4400e8b4ede) · [Client migration](../architecture.md#client-migration)

මෙම පියවර 3/3 සම්පූර්ණයි. Foundation කොටස 5/5. සමස්ත checklist එක 26/77 (33.77%) සිට 29/77 (37.66%) දක්වා වැඩි විය. ඉතිරි පියවර 48යි. මේ ගණනයේදී එක් පියවරකට සමාන බරක් ලැබේ. වැඩ ප්‍රමාණය, screens ගණන හෝ production readiness එයින් මැනෙන්නේ නැහැ.

## 01.03 · Route ownership

The API build mounts existing API components at the shop, admin and studio URLs. The demo entry graph is separate. Browser roles and local prices confer no server authority.

| API build route | Client | Server ownership and evidence |
| --- | --- | --- |
| / and /index.html | PublishedCatalog, CustomerBag | Catalog owns categories and products. Identity owns sessions. Orders validates cart and checkout. UX-01-002, UX-01-007, INT-01 to INT-03 |
| /admin.html?code=UX-09-002 | Operations | Records owns workspace drafts and revisions. Explicit apply calls the owning service. UX-09-002 supplier workflow, D10 grants |
| /admin.html?studio | Club | Engagement owns page, guide and recipe revisions. Separate review and publication. EXT-008, INT-20 and INT-53 are related scopes. |

Use the outlet query parameter. The default is hq. Frontend route selection also recognizes /admin and /admin/ when the host serves the app shell. The browser fixture uses / and /admin.html. No deployment routing or owner decisions changed.

## 01.04 · Shared transport

The [shared client](https://github.com/Hasitha3513/bimketha-frontend/blob/0e466ee1b6b867d27d8613165adee4400e8b4ede/src/shared/api.ts) confines calls to /api/v1/, includes cookies, rejects redirects and disables response caching. Writes send X-Bimketha-CSRF. ApiError exposes status and the server's problem details. A 401 requires sign-in, 403 access review, 409 a refresh and 422 input correction. None trigger automatic replay.

One retry is allowed after a network TypeError or 502/503/504 for reads and explicitly listed keyed record and engagement commands. The serialized request is reused. For an uncertain result after both attempts, reload and reconcile before submitting a new command. A fresh manual submission can create a new key.

## 01.05 · Persistence and recovery

The API routes do not initialize the local demo store. Workspace commands reload records from FastAPI. The admin test submits a supplier draft, reloads it, opens an isolated reviewer context and checks the same supplier. A different outlet rejects both read and create with 403. Changing the payload under the same key returns 409. Missing fields return 422. Chromium also interrupts both delivery attempts before a save and verifies no success or local record. The lost-response test commits the first attempt and drops its reply. Replay leads to exactly one supplier row and revisions 1 through 4 for draft, submit, approve and apply. The studio test checks that the guide is hidden before publication and then visible, with a matching PostgreSQL entry.

The guest cart remains temporary until authenticated merge. Offline POS receipts retain their own queue. The demo build still uses local data. Legacy screen parity, layout tools and the customer display remain in later checklist steps. The screen and API inventories retain the original audit baseline. This verification covers the API build only. No customer data import, deletion, production approval or deployment occurred.

Existing API contracts and Alembic 0022 suffice. Recovery consists of reverting to the previous frontend bundle on its separate origin and reconciling any uncertain commands through server history. Never copy demo state into server tables.

## Reproduce

Use the [disposable database procedure](foundation.md#verification) and keep that database running until the browser test finishes. Use Node 24 and the locked backend environment. Run the following from the backend checkout with the matching frontend sibling.

```bash
(cd ../BIMKETHA-FRONTEND && npm ci && npm run lint && npm test && npm run build && npm run build:api && npx playwright install chromium firefox webkit)
uv run --locked bash scripts/check.sh
BIMKETHA_API_BUILD=1 uv run --locked pytest -q tests/browser_catalog.py
```

Local results were 28 frontend test files, 168 backend tests and five paired browser cases passed. The three engines covered Chromium, Firefox and WebKit. The other two Chromium cases used synthetic tea and pepper products. A further Chromium run passed after adding the blocked-write check. Ruff, formatting, mypy, OpenAPI checks, upgrade twice and Alembic drift checks passed. See [browser fixture](../tests/browser_catalog.py) and [browser actions](../tests/browser_catalog.mjs).
