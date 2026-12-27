# Stage E · Storefront integration checklist

**7/7 verified (100%)** in the local API build. [All 391 requirements](system-audit.html) · [Initial findings](system-audit.md) · [Frontend revision](https://github.com/Hasitha3513/bimketha-frontend/tree/342b7e4b13bf5486c1d80196dfa6859e1e906757)

| Done | ID | Feature | Verified result |
| --- | --- | --- | --- |
| ✓ | UX-01-008 | Tea finder | EN, SI and TA tea routes loaded. A style with no eligible pack showed an empty result. The shopper added the available black tea to the guest bag. |
| ✓ | UX-01-009 | Gift box builder | A guest pack merged at sign-in. Adding a second pack and choosing two Ocean ribbon hampers saved the recipient, quantity and LKR 4,700 total. Three packages were blocked. SQL confirmed a single pending order and seven packs left. |
| ✓ | UX-01-018 | Sample agent earnings | A reviewed 7% illustration displayed LKR 84.00 on LKR 1,200. Negative input cleared the result. The calculation stays in the browser. |
| ✓ | EXT-002 | Guide comparisons | Tea sample photos decoded, the selected left sample survived reload and the zoom dialog opened and closed at mobile width. |
| ✓ | EXT-006 | Day and night wildlife | Day and night scenes rendered. Night survived reload. Automatic mode followed the device clock. |
| ✓ | EXT-007 | 503 recovery | Two catalog script failures left Retry available. Restoring the asset opened the requested designer URL without changing the route. |
| ✓ | EXT-010 | Seasonal themes | The draft stayed private. Reviewed releases changed festive to classic and restored festive in a new revision. |

## Operation and limits

- Open /guide/tea/ or its en, si and ta variants. The [same-origin redirects](../app/features/catalog/legacy.py) preserve the outlet and allowlisted attribution. Tea selection uses the current page of in-stock packs in the tea category. Unspecified styles remain visible. Grade photographs are educational examples. The tab retains only sample indices.
- Open /?discover=designer to use the whole bag. Guest lines merge on sign-in. Wrapping and recipient belong to the signed-in checkout. Review obtains the authoritative price, packaging fee and stock. Submit reuses the quote key on retry. The fixture starts with nine packs and pays no real money. Two packs at LKR 1,600 and two packaging fees at LKR 750 produce LKR 4,700.
- The studio accepts two localized page slugs through the existing engagement API. For seasonal-theme use classic or festive. For agent-example use a whole percentage from 1 to 100. Save a draft against the latest release, submit it, obtain independent approval and publish it. To restore, submit the previous value against the current release and repeat review. The theme defaults to classic. The educational default is 5%. The rate cannot change a partner agreement, create a commission or approve D01.
- Automatic appearance uses local device time with daylight from 06:00 to 18:00. Manual preference stays in browser storage. Retry requests the same origin's catalog module with a fresh query value. Reload remains available for other entry failures.
- INT-01, INT-02, INT-03 and INT-20 retain existing publication and price controls. No new versioned API path, table or migration was needed. Alembic stays at 0031. The two page slugs now have [validation](../app/features/engagement/publishing.py). Roll back the paired code together if required. Keep existing quotes and publication history.

## Reproduction

Build the adjacent frontend with `npm run build:api`. Against an isolated, migrated PostgreSQL 17 database run `BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py -k stage-e` with the three Playwright engines installed. The [browser steps](../tests/browser_stage_e.mjs) run on loopback TLS. The [fixture](../tests/browser_catalog.py) checks the order and quote in PostgreSQL. [Negative checks](../tests/test_engagement.py) cover invalid draft and revision values, self-approval and redirect parameters.

The 74/77 release checklist, 138 manual reviews and restricted staging package are unchanged. This confirms local integration within the listed scope. Live deployment and real commercial terms remain disabled.
