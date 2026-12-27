# Storefront information and checkout

[Eight acceptance scenarios](individual-acceptance.md) use the API storefront. The product viewer reads the published pack and media path, supports 2× zoom, scrolling and keyboard dismissal, and leaves the existing cart alone. Contact routes through sign-in to the owner support inbox (INT-23). Checkout and the public page use the same published policy list.

## Publish store content

In the engagement studio choose Page, the source outlet and a locale (en, si or ta). Set the title, body and optional image. Use base 0 for new content or the current release number for a revision. Submit the draft, obtain independent review and publish as manager. Repeat for each locale. Unpublished and missing translations remain hidden. Sign-in guidance is available even without custom contact text.

| Page slug | Public use |
| --- | --- |
| story-01, story-02, … | Scene titles and text, in slug order |
| faq-brew, faq-delivery, … | Title is the question and body is the answer |
| academy | Public introduction with a signed-in course link |
| contact | Public contact instructions and the authenticated support link |
| privacy, terms, refund, shipping | Individual policies in the store and shopping bag |
| outlet- followed by the collection site UUID | Title is the town. Body contains the address, hours and closure notices. |

For a store listing, set up a site at the collection outlet and the reciprocal link at the source. Copy the exact page slug shown under Delivery settings for the site. Publish the page at the source. Both sides must be enabled. The public service filters these pages on each read without sending operational capacity, staff details or internal settings. A temporary full counter remains discoverable. The existing authenticated collection endpoint checks capacity when shopping. Hours and closure notices are editorial text and do not automate order restrictions.

## Compatibility and rollback

The existing published engagement read reserves the outlet- page prefix for mutually enabled sites. Review older pages using this prefix and move unrelated content to a different slug before rollout. Other page types keep their existing behavior. The API shape, database schema and production decisions are unchanged. No new migration or seed import is required. Unpublish a page to withdraw it, or restore a prior revision as a draft and repeat review. Disable a site or its link to withdraw a listing on the next read. Revert the paired code changes together for an application rollback. No database downgrade is needed.

The [browser test](../tests/browser_information.mjs), [database checks](../tests/screen_proofs.py) and [directory isolation test](../tests/test_engagement.py) use disposable records. Example towns, hours, translations and policies are fixtures only. No live business content is authorized by these tests.
