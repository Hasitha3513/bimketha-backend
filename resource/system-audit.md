# BIMKETHA • Final integration audit

[Interactive results](system-audit.html) · [391 requirements](system-audit-screens.csv) · [154 API operations](system-audit-api.csv)

## Current status after Stage M

[Stage M](stage-m.md) covers 391 scoped requirements and 60 overlapping integration scenarios. The admin browser run checked 310 first revisions against PostgreSQL. The [evidence list](stage-m.csv) separates direct actions, reads, reference checks and reviews. Release checks remain 74/77.

[Stage L](stage-l.md) prepared 14 owner review questions and an offline evidence check. The production register remains open for all 14 decisions. Section 13.03 stays pending.

[Stage K](stage-k.md) completed seven migration preparation checks. All 78 application tables remained empty after the synthetic opening rehearsal on a fresh database. Real data migration and cleanup remain on hold.

[Stage J](stage-j.md) verified seven local checks including 880 loopback requests, twelve concurrent checkout retries and restoration of a Stage I.07 receipt. Target verification and release remain on hold.

[Stage I](stage-i.md) covers 110/110 workflows including 10 signed test observations. All 138 review worksheets offer sources or comparisons. All 310 admin workflows now have an action, read, reference or assistance option in the sandbox. Live device and provider verification remains open for all ten. [Current API checks](backend-api-checks.csv) cover 160 operations excluding health probes.

## Browser API coverage

The [current register](backend-api-checks.csv) records successful browser HTTP responses for 158/160 operations (98.75%) across runs. The two signed server callbacks are outside the browser scope. This gives 158/158 eligible operations with response evidence. The historical [baseline trace](system-audit-api.csv) remains unchanged. A response alone does not prove that a UI exposes every API action.

| Added Chromium check | Evidence |
| --- | --- |
| Agent bonus (D01) | A partner opened the saved sandbox calculation in Controls. Both the response and displayed amount matched LKR 60.00. Production approval remains open. |
| Order notification retry | After three failed attempts and account recovery, a manager requeued the event. PostgreSQL held one retry receipt for the manager. The worker delivered one inbox item and the next drain found nothing. |
| Owner order detail | A direct authenticated GET matched the fixture order ID. The customer UI also uses history and activity views. |
| Catalog edit detail | A direct manager GET returned the expected pack SKU. The editor uses the list and history routes. |

Reproduce with the pinned frontend API build, disposable PostgreSQL and `BIMKETHA_API_BUILD=1 pytest -q tests/browser_catalog.py -k coverage`. The [Chromium checks](../tests/browser_catalog.mjs) and [SQL fixture](../tests/browser_catalog.py) use synthetic data. No external delivery is required. [Contract tests](../tests/test_foundation.py) compare the HTML and CSV register against OpenAPI. The [payment](../tests/test_payments.py) and [observation](../tests/test_observations.py) callbacks use server authentication. Their browser columns remain empty.

## Earlier results

[Stage H](stage-h.md) completed six local preparation checks. The [110 manual workflows](stage-h-review.csv) were classified before Stage I. Target verification and rollout remain on hold. The [inventory](stage-h-cleanup.md) covers demo sources and disposable fixtures only.

[Stage G](stage-g.md) closed the packaging gap locally. All nine API entries load in the Docker fixture. The packaged admin uses authenticated, outlet-scoped data. A browser ticket survived reload, restore and the release pointer drill. Deployment remains on hold.

[Stage F](stage-f.md) added worksheet previews for all 138 reviews. Of these, 28 support optional outlet evidence and 110 require staff inputs. The API reached 155 operations at that point. The earlier traffic counts below remain historical.

[Stage E](stage-e.md) verified the seven outstanding requirements on Chromium, Firefox and WebKit. The [current register](system-audit-screens.csv) combines the earlier 384 checks with these seven for 391/391 scoped requirements (100%). The storefront now covers 23/23 public and 10/10 additional features, bringing the customer-facing subtotal to 81/81. The package, manual workflows and release gates below remain separate. No deployment was made.

## Original audit before Stage E

**Decision at baseline — keep release on hold.** The local API build passed 382 mapped database checkpoints and two additional UI checks against published content. Seven requirements still need work or confirmation. The staging package omits two entry points used in the audit. No deployment or production data was used.

This snapshot covers frontend `6596dda37148` and backend `db31958fc80a` on a disposable PostgreSQL 17 database at Alembic 0031. The denominator is the unique IDs in the frontend FINAL-FRONTEND-REQUIREMENTS.csv. Several IDs share one screen. One successful checkpoint can cover a narrower behavior than the entire original demo. These figures measure evidence coverage, not a probability of correctness or launch readiness.

| Area | Verified within scope | Coverage | Open |
| --- | ---: | ---: | ---: |
| Public storefront | 20/23 | 86.96% | 3 |
| Identity and access | 12/12 | 100% | 0 |
| Customer workspace | 27/27 | 100% | 0 |
| Checkout and payments | 9/9 | 100% | 0 |
| Additional features | 6/10 | 60% | 4 |
| Admin business workflows | 310/310 | 100% | 0 |
| Total | 384/391 | 98.21% | 7 (1.79%) |

The customer-facing subtotal is 74/81 (91.36%). Direct SQL coverage is 382/391 (97.70%) from 72 [screen checkpoints](../tests/screen_proofs.py) and 310 persisted admin drafts with revision history. EXT-001 opened published media at 2× and EXT-004 loaded the saved Sinhala catalog offline. Both use existing data without a separate SQL write. No missing foreign keys or database migrations can be inferred from the remaining seven UI findings.

## Original findings · item 1 closed locally by Stage G, items 2–4 closed by Stage E

1. **Resolve packaging before release testing.** The local API build exposes nine HTML entry points. The frontend Dockerfile uses the standard build and copies seven. Nginx maps the root to catalog.html. The [restricted staging probe](../deploy/staging_probe.py) explicitly requires 404 for admin.html and index.html. Decide where authenticated admin and full storefront will run, retain access restrictions and exercise the exact packaged artifact including sign-in. This is a configuration review. No external environment was probed.
2. **Restore missing customer paths (3/391, 0.77%).** UX-01-008 returned 404 at /guide/tea/. EXT-002 lacked a reachable comparison entry. Verify guide photos, eligible products, saved comparisons and cart selection. UX-01-018 had no public earnings calculator observed on the API home. Test an approved policy preview with zero ledger impact. A staff preview does not establish public availability.
3. **Complete partial flows (2/391, 0.51%).** UX-01-009 opened the ordinary catalog at /?discover=designer. Two cancelled test orders retained a hamper, recipient, ribbon and quantity in the joined quote. Prove custom contents and totals through submission. For EXT-007 the products API recovered via Retry, but a simulated 503 on the PublishedCatalog script rendered an alert with no actions. Reload recovered. Provide an in-place retry and verify the current route survives.
4. **Confirm presentation scope (2/391, 0.51%).** EXT-006 wildlife and EXT-010 seasonal themes were not observed on the API home with the test data. Exercise day/night preferences and a known seasonal publication plus rollback. Neither observation alone establishes a missing database operation.

## What the admin tests prove

All 310 IDs saved an API draft in the correct outlet. Browser and database checks covered 20 Apply actions, 27 live reads, 101 source references, 24 separate executions and 138 manual reviews. Those groups are exclusive. The 24 executions follow a signed review. See [business evidence](backend-business.csv) and [execution checks](stage-d-actions.md).

**138/310 (44.52%)** rely on staff-supplied values and independent approval. Confirm with owners which require automated reconciliation. The other 172/310 (55.48%) have a source read, reference or business action. Only 44/310 (14.19%) are in the two execution groups. Reads and approvals should not be counted as automatic postings. Negative tests covered the 290 paths without direct Apply.

## Baseline test record and limits

- Both frontend builds, lint and 30 unit tests passed. Demo mode passed 357 Playwright cases across Chromium, Firefox and WebKit plus 310 local workflow checks. Demo results alone earn no API credit.
- Backend Ruff, format, mypy, double upgrade, schema drift check and 261 pytest cases passed. The nonposting audit passed separately. The [paired suite](../tests/browser_catalog.py) passed 20 cases using FULL_WORKSPACES=1 and BIMKETHA_API_BUILD=1. The large workflow sets ran in Chromium. Individual IDs were not repeated on every browser.
- Supplemental local Chromium probes exercised 20 Apply and 27 read workflows, enrolled test partner previews and a manager retry after delivery failure. Public probes recorded DOM observations and simulated outages. A completed observation can record a gap.
- 154/154 versioned OpenAPI method/path pairs returned 2xx in tests. 151/154 (98.05%) appeared in paired HTTP traffic including Playwright request contexts. Counts include repeats. Two detail reads (order ID and product slug) only had backend evidence. Validate whether dedicated views need them. The third is the signed provider callback, which should stay server-side. Health probes are excluded.
- [Checkpoint scope](acceptance-evidence.csv) includes consent for UX-03-022, search for EXT-003 and signed-in applications for UX-01-015 to 017. Ranking, an external AI service and public introductions remain outside those proofs. Live providers, real customer data and physical devices were not certified.
- [Release checklist](backend-checklist.md) remains 74/77 (96.10%). Physical receipt print and reprint (09.05), owner decisions D01–D14 (13.03) and rollout permission with rollback plan (13.06) are open. These gates are separate from the requirement percentages.
