# BIMKETHA · Frontend අනුව backend වැඩ ලැයිස්තුව

[Final checks · 09.05, 13.03, 13.06](acceptance-handover.md) · ✓ Sandbox register and restore rehearsal · Physical verification and owner decisions pending · HOLD

[D14 · Wholesale credit](d14.md) · ✓ Owner settings · ✓ separate Finance and Owner decisions · ✓ prepaid quotes · ✓ invoice allocation · ✓ aging and reminders · ✓ timed exceptions and write-offs

[D13 · Referrals](d13.md) · ✓ Owner revisions · ✓ web, POS and sync · ✓ first qualifying buyer · ✓ independent review · ✓ reversals · ✓ ledger integration

[D12 · Collection](d12.md) · ✓ Owner settings · ✓ independent approval · ✓ capacity · ✓ handover · ✓ delegate codes · ✓ reminders · ✓ expiry and inspection

[D01 · Agent bonuses](d01.md) · ✓ Owner settings · ✓ eligible sales · ✓ monthly targets and caps · ✓ return holds · ✓ independent review · ✓ statement adjustments · ✓ agent progress

[D02 · Franchise royalties](d02.md) · ✓ Owner settings · ✓ signed agreement reference · ✓ turnover · ✓ monthly statements · ✓ receivables · ✓ credit offsets · ✓ partner history

[D03 · Retail tax](d03.md) · ✓ Owner settings · ✓ independent approval · ✓ product and category rules · ✓ storefront and register · ✓ invoice and tax credits

[D04 · Commission payouts](d04.md) · ✓ Owner settings · ✓ clearing and weekly limits · ✓ holds · ✓ verified payees · ✓ independent approval · ✓ reviewed reversals

[D05 · Settlement controls](d05.md) · ✓ Owner settings · ✓ cash and COD reconciliation · ✓ statement cycles · ✓ linked adjustments · ✓ disputes and escalation

[D07 · Batch provenance](d07.md) · ✓ Owner settings · ✓ independent approval · ✓ supplier and QC evidence · ✓ sample separation · ✓ order trace and public QR

[D09 · Advanced loyalty](d09.md) · ✓ Owner settings · ✓ independent approval · ✓ POS and fulfillment · ✓ tiers and expiry · ✓ redemption and clawback review

[D08 · Refund settings](d08.md) · ✓ Owner settings · ✓ independent approval · ✓ cumulative caps · ✓ inspected reversals · ✓ automatic replacement · ✓ partial posting · ✓ rewards reversal · ✓ member store credit

[D06 · Delivery and returns](d06.md) · ✓ Owner settings · ✓ independent review · ✓ checkout and COD · ✓ returns and cancellation

[D10 · Role administration and verification](d10.md) · 20 profiles · 20 areas · 18 action and visibility checks · ✓ 7 approval limits · ✓ timed sensitive access · ✓ shifts and warehouse bins

[D11 · Controlled offline POS](d11.md) · ✓ Owner settings · ✓ independent review · ✓ register limits · ✓ encrypted queue and reconnect

Baseline frontend [751fdd3](https://github.com/Hasitha3513/bimketha-frontend/tree/751fdd3474babe25eb6da2b35590065d47cc6c2b) · Backend 9931240 · [Audit 192b3ab](completion-audit.md) · PostgreSQL / Alembic 0022

**✓** ලකුණ අදාළ පියවරට පමණයි. හිස් තැනක් කියන්නේ තවම සම්පූර්ණ කළ යුතු හෝ ක්‍රියාකාරී බව තහවුරු කළ යුතු වැඩක්. කොටස් 13 අලුත් phase අංක නොවේ. පියවර 77න් 74ක් සඳහා සාක්ෂි ඇත. ඉතිරි 3 සඳහා acceptance checks දක්වා ඇත. මේ ගණන්වලින් system completion ප්‍රතිශතයක් ගණනය නොකරන්න.

[Stage A ✓ 5/5](stage-a.md) · [Stage B ✓ 19/19](stage-b.md) · [Stage C ✓ 101/101](stage-c.md) · [Stage D ✓ 162/162](stage-d.md) · [Stage D actions ✓ 24/24](stage-d-actions.md) · [Stage E ✓ 7/7](stage-e.md) · [Stage F ✓ 138/138](stage-f.md) · [Stage G ✓ 6/6](stage-g.md) · [Stage H ✓ 6/6 local](stage-h.md) · [Stage I ✓ 110/110 sandbox](stage-i.md) · [Stage J ✓ 7/7 local](stage-j.md) · [Stage K ✓ 7/7 local](stage-k.md) · [Stage L ✓ 4/4 preparation](stage-l.md) · [Stage M ✓ 9/9 audit](stage-m.md) · [Current integration status](system-audit.html) · [Admin business audit · 310/310](admin-business-audit.md) · [310 workflows CSV](backend-business.csv) · [Storefront ✓ 8/8 · Individual screen audit](individual-acceptance.md) · [Searchable checklist](backend-checklist.html) · [77 steps](backend-steps.csv) · [391 requirements](backend-by-screen.csv) · [160 API operations](backend-api-checks.csv) · [149 page checks](audit-pages.csv) · [60 integration fixtures](integrations.csv) · [14 owner decisions](decisions.md)

## භාවිත කරන පිළිවෙළ

1. මුල් screen එකේ ID එකෙන් screen CSV එක සොයන්න. අදාළ fields, task, source සහ evidence සසඳන්න.
2. Existing API එක OpenAPI සහ tests සමඟ සසඳන්න. දැනට තිබෙන service එක භාවිත කරන්න. අඩු contract හෝ rule එක පමණක් එකතු කරන්න.
3. අලුත් persistent data එකක් අවශ්‍ය නම් owning feature එකේ model, constraints සහ Alembic migration එක හදන්න. DTO, actor, outlet, permissions, version, duplicate key සහ transaction boundary පරීක්ෂා කරන්න.
4. Original UI එක session සහ CSRF සමඟ API එකට සම්බන්ධ කරන්න. Browser storage හරහා success පෙන්වන්න එපා. Offline queue සඳහා explicit pending state එකක් තබන්න.
5. Create → reload → second session → PostgreSQL row සහ audit evidence සසඳන්න. Invalid data, wrong outlet, stale update, retry සහ rollback test කරන්න. Read-only screens සඳහා source totals, filters සහ permissions බලන්න.
6. ✓ දාන්නේ අදාළ test එක pass වුණාමයි. API contract, browser observation, draft, domain effect හා production readiness එකිනෙකට වෙනස්.

API build එකේ admin selector හරහා workspace 310ම save කර PostgreSQL records සහ revisions සමඟ සසඳා ඇත. Draft SQL, lookup, apply සහ Original E2E වෙන වෙනම වාර්තා කර ඇත. [Workspace decisions](workspace-decisions.csv)

[API CSV](backend-api-checks.csv) එකේ Contract 205/205. Browser 2xx 203/205 (99.02%). Browser එකෙන් භාවිත කළ හැකි operations 203/203ට HTTP success evidence ඇත. Order detail සහ product edit detail දෙක direct authenticated reads. ඉතිරි දෙක server callbacks නිසා Browser 2xx හිස්ව තබා ඇත. [Test evidence](system-audit.md#browser-api-coverage).


## 01 · Data ownership සහ FastAPI පදනම

[01.03–01.05 API build evidence](api-foundation.md) · 5/5 ✓ ·  මුල් audit එකේ demo screens සහ API build එකේ routes වෙන් කර ඇත.

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 01.01 | FastAPI, PostgreSQL, Alembic 0022 සහ health checks සකස් කිරීම | tests/test_foundation.py, completion-audit.md |
| ✓ | 01.02 | Frontend requirements 391, page checks 149 සහ API operations 116 ලැයිස්තුගත කිරීම | audit-screens.csv, audit-pages.csv, audit-api.csv |
| ✓ | 01.03 | මුල් shop, admin සහ editor routes සඳහා භාවිත කරන API client එක සහ data හිමිකාර feature එක තීරණය කරන්න | එක් business action එකකට ලිවීමේ මාර්ගයක් පමණක් තිබිය යුතුයි. Demo mode වෙනම තබන්න. [Evidence](api-foundation.md) |
| ✓ | 01.04 | Shared API client එකට session, CSRF, 401, 403, 409, 422 සහ retry handling සම්බන්ධ කරන්න | Network එක නැති විට තහවුරු නොකළ write එකකට success නොපෙන්වන්න. එකම key එකෙන් retry කළ විට duplicate නොවිය යුතුයි. [Evidence](api-foundation.md) |
| ✓ | 01.05 | Browser storage writes එකින් එක ඉවත් කර server data නැවත කියවන්න | Browser A එකෙන් create කර Browser B එකෙන් බලන්න. අනෙක් outlet එකට ප්‍රවේශය ප්‍රතික්ෂේප කළ යුතුයි. [Evidence](api-foundation.md) |

## 02 · Accounts, staff සහ permissions

[02.03–02.06 evidence](account-access.md) · API 0.20.0 · Alembic 0023 · 6/6 ✓

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 02.01 | Email challenge, register, login, recovery, profile update සහ logout API පරීක්ෂා කිරීම | tests/test_identity.py |
| ✓ | 02.02 | Outlet grants, scoped policy review සහ delegation සඳහා backend පදනම | resource/identity.md, tests/test_identity.py |
| ✓ | 02.03 | මුල් login, register, email verification සහ recovery forms auth endpoints වලට සම්බන්ධ කරන්න | නව account එකක් හදා code එක දෙවරක් භාවිත කළ නොහැකි බව සහ expiry පරීක්ෂා කරන්න. [Evidence](account-access.md) |
| ✓ | 02.04 | Profile edit හා account switching සඳහා වත්මන් user, memberships සහ version භාවිත කරන්න | වෙනත් user කෙනෙකුගේ cart, addresses, orders පරණ session එකෙන් නොපෙන්වන්න. [Evidence](account-access.md) |
| ✓ | 02.05 | Mobile OTP, linked accounts, device/session list සහ identity verification සඳහා අනුමත ක්‍රමය හඳුනාගෙන missing contracts හදන්න | ප්‍රවේශය revoke කිරීම, වැරදි code, duplicate identity සහ privacy requests පරීක්ෂා කරන්න. [Evidence](account-access.md) |
| ✓ | 02.06 | Staff grant, revoke, audit සහ approval policy screens server roles වලට මාරු කරන්න | Browser demo role එක වෙනස් කිරීමෙන් permissions නොලැබිය යුතුයි. Self-approval සහ revoked grant අවහිර කරන්න. [Evidence](account-access.md) |

## 03 · Catalog, storefront සහ website editor

[03.04–03.07 evidence](catalog-editor.md) · API 0.21.0 · Alembic 0024 · 7/7 ✓

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 03.01 | Categories, products, variants, localized public reads, pricing, visibility සහ revision APIs | tests/test_catalog.py |
| ✓ | 03.02 | CSV dry run, duplicate checks, independent approval සහ unpublished draft import | tests/test_catalog_imports.py, resource/catalog-import.md |
| ✓ | 03.03 | Page, recipe, guide publication සහ published-content search backend | tests/test_engagement.py |
| ✓ | 03.04 | Original home, shop, category, product, search සහ offers screens server reads වලට මාරු කරන්න | EN, SI, TA භාෂා තුනෙන් direct link, search, price, unavailable සහ unpublished states පරීක්ෂා කරන්න. [Evidence](catalog-editor.md) |
| ✓ | 03.05 | Staff category create/edit, product draft, pack SKU, price, media reference සහ publish controls සම්බන්ධ කරන්න | CSV import පසු Python fixture නැතිව staff screen එකෙන් publish, revise, unpublish කරන්න. [Evidence](catalog-editor.md) |
| ✓ | 03.06 | CMS slots, revisions, scheduled offers, asset storage, preview සහ restore සම්පූර්ණ කරන්න | Draft එක public නොවිය යුතුයි. Published revision එක customer browser එකකින් බලන්න. [Evidence](catalog-editor.md) |
| ✓ | 03.07 | මුල් URL, redirects, localized metadata හා offline shelf refresh එකම published catalog එකට සම්බන්ධ කරන්න | පැරණි deep link එකෙන් නිවැරදි product එකට යා යුතුයි. Offline snapshot එකෙන් checkout price තීරණය නොකරන්න. [Evidence](catalog-editor.md) |

## 04 · Customer account සහ rewards

[04.03–04.06 evidence](customer-account.md) · API 0.22.0 · Alembic 0025 · 6/6 ✓

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 04.01 | Address book, guest cart merge, saved items, order history APIs | tests/test_orders.py, tests/browser_catalog.mjs |
| ✓ | 04.02 | Order inbox, consent revisions, localized email templates සහ sandbox capture | tests/test_notifications.py, tests/test_order_mail.py, tests/test_mail_templates.py |
| ✓ | 04.03 | Dashboard, addresses, wishlist, cart, orders, tracking සහ invoice history වත්මන් account එකට සම්බන්ධ කරන්න | CRUD, cross-device reload සහ වෙනත් account එකෙන් ID access කිරීම පරීක්ෂා කරන්න. [Evidence](customer-account.md) |
| ✓ | 04.04 | Points, tier, referrals, wallet, vouchers සහ gift cards සඳහා authoritative balances හා reversals හඳුනාගෙන හිඩැස් පුරවන්න | Redeem, duplicate redeem, refund, expiry සහ statement totals සසඳන්න. [Evidence](customer-account.md) |
| ✓ | 04.05 | Recently viewed, alerts, personalized offers සහ privacy controls සඳහා local හෝ server ownership නියම කරන්න | Opt-out කළ පසු queued messages සහ වෙනත් device එකේ settings පරීක්ෂා කරන්න. [Evidence](customer-account.md) |
| ✓ | 04.06 | Support, order notification සහ partner application views customer account එකෙන් සම්බන්ධ කරන්න | Customer A සාදන ticket එකට staff reply කර Aට පමණක් readback ලැබිය යුතුයි. [Evidence](customer-account.md) |

## 05 · Cart, checkout, orders සහ offers

[05.04–05.06 evidence](checkout-center.md) · API 0.23.0 · Alembic 0026 · 6/6 ✓.

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 05.01 | Quote validation, price snapshot, stock reservation, idempotent checkout, cancellation හා expiry | tests/test_orders.py |
| ✓ | 05.02 | Coupon eligibility, campaign access සහ redemption සඳහා sandbox controls | tests/test_controls.py |
| ✓ | 05.03 | Demo products දෙකෙන් API client checkout, simulated payment, SQL සහ stock පරීක්ෂා කිරීම | resource/order-templates.md, resource/completion-audit.md |
| ✓ | 05.04 | මුල් bag සහ checkout flow එකේ client totals වෙනුවට server quote, expiry, version සහ availability භාවිත කරන්න | Cart merge, last pack race, stale price, double-click සහ cancellation පරීක්ෂා කරන්න. [Evidence](checkout-center.md) |
| ✓ | 05.05 | Gift design, quantity, recipient, referral, coupon, collection site සහ delivery address එකම order snapshot එකට ගන්න | Order confirmation සහ order history දෙකේම quote total හා selected options ගැළපිය යුතුයි. [Evidence](checkout-center.md) |
| ✓ | 05.06 | Order command center එකට outlet-filtered queues, transition history සහ exception handling එකතු කරන්න | Staff සහ customer දෙපසම එකම order ID, payment සහ fulfillment state පෙන්වන්න. [Evidence](checkout-center.md) |

## 06 · Payments, refunds සහ finance

[06.03–06.07 evidence](finance-desk.md) · API 0.24.0 · Alembic 0027 · 7/7 ✓.

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 06.01 | Sandbox payment, transfer, cash, callback replay, decline සහ invoice backend | tests/test_payments.py |
| ✓ | 06.02 | Journal, invoice, bill, allocation සහ asset review සඳහා sandbox records | tests/test_records.py, resource/records.md |
| ✓ | 06.03 | Bank transfer reference සහ evidence, staff review, duplicate check, rejection සහ resubmission සම්පූර්ණ කරන්න | Payment එකට එක් approval එකක් පමණක් post විය යුතුයි. අදාළ invoice සහ journal සසඳන්න. [Evidence](finance-desk.md) |
| ✓ | 06.04 | Online payment provider adapter, callback verification, late payment සහ failed payment handling approved sandbox එකෙන් පරීක්ෂා කරන්න | Browser redirect එකකින් paid බව තීරණය නොකරන්න. Callback replay එකේ duplicate posting නොවිය යුතුයි. [Evidence](finance-desk.md) |
| ✓ | 06.05 | Finance screens සඳහා payments, events, cash, case resolution, reconciliation සහ audit queries සම්බන්ධ කරන්න | Payment, receipt, debit, credit සහ bank reference සසඳන්න. Difference එකක් review queue එකට යවන්න. [Evidence](finance-desk.md) |
| ✓ | 06.06 | Partial/full refunds, returns, stock, discounts, tax සහ loyalty reversal rules සම්පූර්ණ කරන්න | Original invoice rates භාවිත කරන්න. Refund එක දෙවරක් කළ විට duplicate movement නොවිය යුතුයි. [Evidence](finance-desk.md) |
| ✓ | 06.07 | Chart of accounts, trial balance, P&L, balance sheet, cash flow සහ period close සඳහා read models හා missing rules හදන්න | Posted entries වලින් reports නැවත ගණනය කරන්න. Closed period corrections linked reversals ලෙස ගන්න. [Evidence](finance-desk.md) |

## 07 · Warehouse, inventory සහ packaging

[07.03–07.06 evidence](supply-desk.md) · API 0.25.0 · Alembic 0028 · 6/6 ✓.

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 07.01 | Supplier, purchase order, receiving, QC, reservation, FEFO, transfer, count, damage සහ recall backend | tests/test_inventory.py |
| ✓ | 07.02 | Packaging run, release, schedule සහ bin relocation සඳහා backend සහ තෝරාගත් API controls | tests/test_inventory.py, tests/test_release.py, tests/browser_catalog.mjs |
| ✓ | 07.03 | Procurement screens වල supplier, quotations, PO, GRN, receiving inspection සහ supplier returns සම්බන්ධ කරන්න | Empty outlet එකකින් stock ලබාගන්න. Duplicate receipt, rejection සහ return quantity පරීක්ෂා කරන්න. [Evidence](supply-desk.md) |
| ✓ | 07.04 | Lot, location, bin, hold, transfer, count, damage සහ adjustment සඳහා stock commands සම්බන්ධ කරන්න | Opening + receipts − issues ± adjustments = closing ලෙස lot අනුව ගැළපිය යුතුයි. [Evidence](supply-desk.md) |
| ✓ | 07.05 | BOM, packaging material, reservation, worker schedule, yield, labour, waste, QC සහ finished lot release සම්පූර්ණ කරන්න | Bulk grams, output units, waste, rejected packs සහ remaining stock සසඳන්න. [Evidence](supply-desk.md) |
| ✓ | 07.06 | Batch genealogy, expiry, recall සහ label history එකම lot reference එකට සම්බන්ධ කරන්න | Recalled lot එක checkout, POS සහ dispatch වලින් block විය යුතුයි. Public passport එකෙන් අවසර ඇති දත්ත පමණක් පෙන්වන්න. [Evidence](supply-desk.md) |

## 08 · Delivery සහ collection

[08.02–08.04 evidence](delivery-desk.md) · API 0.26.0 · Alembic 0029 · 4/4 ✓.

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 08.01 | Routing, collection, handover, failed delivery සහ inspected returns sandbox backend | tests/test_delivery.py |
| ✓ | 08.02 | Delivery zones, locations, site links, courier, capacity හා delivery fee configuration සඳහා operator UI හදන්න | Test fixture එකක් නැතිව location සකසා checkout එකෙන් valid options පමණක් බලන්න. [Evidence](delivery-desk.md) |
| ✓ | 08.03 | Dispatch board, driver assignment, tracking, proof, failure, retry සහ return-to-origin flow සම්බන්ධ කරන්න | Unauthorized driver සහ stale transitions block කරන්න. Customerට අයිති order එක පමණක් පෙන්වන්න. [Evidence](delivery-desk.md) |
| ✓ | 08.04 | COD receipt, drawer, settlement සහ return stock එකට reconcile කරන්න | Failed handover, uncollected order සහ duplicate cash entry පරීක්ෂා කරන්න. [Evidence](delivery-desk.md) |

## 09 · POS සහ devices

[09.02–09.05 evidence](register.md) · API 0.27.0 · Alembic 0029 · 4/5 ✓ · 09.05 physical printer pending.

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 09.01 | Outlet register, shifts, split sales, receipts, offline sync සහ reversal backend | tests/test_pos.py, tests/browser_catalog.mjs |
| ✓ | 09.02 | මුල් POS terminal එක server cashier, terminal, shift, barcode, available lots සහ price revisions වලට සම්බන්ධ කරන්න | Expired cashier access, unknown terminal, wrong outlet සහ unavailable pack block කරන්න. [Evidence](register.md) |
| ✓ | 09.03 | Hold/resume, discounts, customer lookup, points, card/QR, split tender සහ refund approval හිඩැස් පුරවන්න | Tender sum receipt එකට ගැළපිය යුතුයි. Posting එකකට එක් stock issue එකක් පමණයි. [Evidence](register.md) |
| ✓ | 09.04 | Offline queue, conflict resolution, drawer movements, shift/day close සහ reports මුල් UI එකට සම්බන්ධ කරන්න | Offline sale එක reconnect දෙවරක් කළ පසු එක් receipt එකක් සහ එක් cash movement එකක් පමණක් තිබිය යුතුයි. [Evidence](register.md) |
|  | 09.05 | Printer, scanner, customer display, mobile POS සහ training mode වෙනම පරීක්ෂා කරන්න | Real device එකෙන් receipt print හා reprint කරන්න. Training records business totals වලට නොගන්න. [Browser checks passed · physical printer pending](register.md) |

## 10 · Agent, franchise සහ wholesale

[10.03–10.06 evidence](partner-network.md) · API 0.28.0 · Alembic 0029 · 6/6 ✓.

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 10.01 | Agreements, attribution, referrals, withdrawal rules, statements සහ trade credit sandbox backend | tests/test_partners.py |
| ✓ | 10.02 | Bonus, royalty සහ tax ප්‍රතිපත්ති සඳහා approved sandbox revisions හා snapshots | tests/test_commercial.py |
| ✓ | 10.03 | Application, identity evidence, contract renewal, territory, outlet ownership සහ storefront moderation සම්පූර්ණ කරන්න | Inactive/expired partnerට protected actions නොලැබිය යුතුයි. Approval සහ actual activation වෙන් කරන්න. [Evidence](partner-network.md) |
| ✓ | 10.04 | Leads, follow-ups, assisted orders, referral links, samples සහ sales reports partner ID සමඟ සම්බන්ධ කරන්න | Self-referral, duplicate attribution සහ wrong territory පරීක්ෂා කරන්න. [Evidence](partner-network.md) |
| ✓ | 10.05 | Commission clearing, bonus, royalty, dispute, statement, payout සහ reversal ledger සම්පූර්ණ කරන්න | Handover සහ refund පසු statement හා liability ledger ගැළපිය යුතුයි. [Evidence](partner-network.md) |
| ✓ | 10.06 | Wholesale quote, approval, credit limit, allocation, aging, distributor orders සහ settlements සම්බන්ධ කරන්න | එකවර orders දෙකක් දමා credit limit ඉක්මවීම අවහිර කරන්න. Partial payment balance බලන්න. [Evidence](partner-network.md) |

## 11 · Admin workspaces, HR සහ approvals

[Stage F](stage-f.csv) මගින් review workflows 138ම preview කළ හැකියි. 28කට outlet records තෝරාගත හැකියි. [Stage I](stage-i.csv) මගින් තවත් 41කට period reports 26ක් සහ reconciliations 15ක් එකතු කර ඇත. I.03 සඳහා restricted lookups 10ක් සහ I.04 සඳහා versioned document checks 20ක් එකතු කර ඇත. I.05 සඳහා assumptions සසඳන workflows 13ක් සහ I.06 සඳහා policy simulations 16ක් එකතු කර ඇත. I.07 සඳහා workflows 10ට signed test events එකතු කර ඇත. සැබෑ device/provider පරීක්ෂණ තවම pending.

[Business · 310](backend-checklist.html) සඳහා ✓ සලකුණ යොදා ඇත්තේ business effect 20, verified read 27, verified reference 101 සහ manual review 162 සඳහායි. එම 162 අතරින් වෙනම ක්‍රියාවක් අවශ්‍ය 24ම Execute පියවරෙන් sandbox එකේ තහවුරු කළා. පියවර 11.01–11.08 මගින් තහවුරු කළ draft, mapping සහ review controls වල ප්‍රතිඵල පහත දැක්වේ. [Audit report](admin-business-audit.md)

[11.04–11.08 evidence](workspace-controls.md) · API 0.29.0 · Alembic 0029 · 8/8 ✓.

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 11.01 | Workspace 310 සඳහා browser draft save, PostgreSQL values සහ revision snapshot සසඳා බැලීම | resource/completion-audit.md |
| ✓ | 11.02 | Source lookups 36 සහ explicit actions 20 සඳහා backend mapping හඳුනාගැනීම | app/features/records/policy.py, resource/records.md |
| ✓ | 11.03 | HR, payroll සහ support සඳහා sandbox record operations | tests/test_records.py |
| ✓ | 11.04 | මුල් admin module selector එක API workspace codes 310ට map කර demo operator වෙනුවට authenticated actor භාවිත කරන්න | මුල් screen එකෙන් save කළ record එක API client සහ දෙවැනි browser එකෙන් පෙනිය යුතුයි. [Evidence](workspace-controls.md) |
| ✓ | 11.05 | Record-only 263 සහ lookup-only 27 සඳහා review පමණක් ප්‍රමාණවත්ද තීරණය කර අවශ්‍ය domain services සම්බන්ධ කරන්න | Read-only dashboard එකකට ව්‍යාජ posting හදන්න එපා. Business transaction එකකට owning table ID එක verify කරන්න. [Evidence](workspace-controls.md) |
| ✓ | 11.06 | Actions 20 සඳහා maker, checker, explicit apply, retry සහ reversal පරීක්ෂා කරන්න | Approved record එකෙන් action එකක් execute නොවිය යුතුයි. Explicit apply පසු business reference එකක් තිබිය යුතුයි. [Evidence](workspace-controls.md) |
| ✓ | 11.07 | HR attendance, leave, payroll, staff records, documents සහ export permissions සම්පූර්ණ කරන්න | Payroll duplicate, personal data scope සහ revoked employee access පරීක්ෂා කරන්න. [Evidence](workspace-controls.md) |
| ✓ | 11.08 | Forms 46ක Reason labels දෙක වෙන් කර record history, correction සහ stale conflict UX නිවැරදි කරන්න | Action reason හා business field අගයන් දෙකම වෙන වෙනම SQL readback කරන්න. [Evidence](workspace-controls.md) |

## 12 · Engagement, reports සහ automation

[12.02–12.05 evidence](engagement-operations.md) · API 0.30.0 · Alembic 0030 · 5/5 ✓.

Sandbox inbox delivery තහවුරු කර ඇත. Live email, SMS සහ push provider delivery තවම පරීක්ෂා කර නැත.

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 12.01 | Gifts, refill plans, reviews, moderation, courses, consent, assistant සහ sandbox analytics backend | tests/test_engagement.py |
| ✓ | 12.02 | Subscriptions, gift redemption, community, recipes, support content, quiz සහ certificates customer screens වලට සම්බන්ධ කරන්න | Duplicate renewal, unapproved content, lesson eligibility සහ revoked consent පරීක්ෂා කරන්න. [Evidence](engagement-operations.md) |
| ✓ | 12.03 | Campaign audience, permission, scheduling, opt-out සහ message history සම්බන්ධ කරන්න | Marketing consent සහ order consent වෙන්ව පරීක්ෂා කරන්න. Provider delivery වෙනම තහවුරු කරන්න. [Evidence](engagement-operations.md) |
| ✓ | 12.04 | Finance, stock, sales, outlet, staff හා partner analytics සඳහා canonical queries, filters සහ exports හදන්න | Period totals SQL source එකට ගැළපිය යුතුයි. Demo forecast වෙනම පෙන්වන්න. [Evidence](engagement-operations.md) |
| ✓ | 12.05 | AI search, automation, alerts සහ scheduled tasks සඳහා scope, retries, duplicate prevention සහ manual intervention සම්පූර්ණ කරන්න | Unauthorized data නොපෙන්වන්න. එකම rule run දෙවරක් කළ විට duplicate business action නොවිය යුතුයි. [Evidence](engagement-operations.md) |

## 13 · Final acceptance සහ data migration

[13.03–13.06 evidence](final-acceptance.md) · API 0.30.0 · Alembic 0030 · 4/6 ✓ · Checklist 74/77 (96.10%).

13.05 සලකුණ automated regression සහ emulated devices සඳහා පමණයි. Physical printer check 09.05, owner approvals 13.03 සහ live rollout authorization 13.06 තවම විවෘතයි.

| ✓ | ID | වැඩේ | සාක්ෂිය හෝ පරීක්ෂණය |
|---|---|---|---|
| ✓ | 13.01 | Disposable PostgreSQL migration rehearsal, backup restore සහ rollback checks | scripts/rehearse.sh, backend CI |
| ✓ | 13.02 | Local audit baseline සහ sandbox browser journeys සටහන් කිරීම | resource/completion-audit.md |
|  | 13.03 | D01–D14 owner decisions සඳහා scope, approver, evidence, effective date සහ policy revision ලේඛනගත කරන්න | අනුමැතිය නැති live commercial rules disabled තබන්න. [Evidence](production-decisions.csv) |
| ✓ | 13.04 | CSV import හැර ඉතිරි master data, opening balances, inventory, users සහ relationships සඳහා migration mapping සකසන්න | Dry run, duplicate report, foreign keys, totals සහ restore test සම්පූර්ණ කරන්න. දැන් demo data මකන්න එපා. [Evidence](opening-map.md) |
| ✓ | 13.05 | මුල් frontend මත end-to-end regression, concurrency, network failure, localization සහ device acceptance නැවත run කරන්න | Requirement ID එකකට evidence, expected SQL result සහ sign-off සටහන් කරන්න. Presentation-only features සඳහා UI checks භාවිත කරන්න. [Evidence](acceptance-evidence.csv) |
|  | 13.06 | Live rollout සඳහා වෙනම අවසර සහ rollback plan ලබාගන්න | Deployment අනුමැතිය ලැබෙන තුරු production resources හෝ real data වෙනස් නොකරන්න. [Evidence](rollout-hold.md) |
