"""Postconditions for individual API browser journeys on the disposable outlet."""

from sqlalchemy import text
from sqlalchemy.orm import Session
from test_inventory import Flow

from app.features.identity.models import BrowserSession
from app.features.identity.service import digest

# One row per ID and checkpoint. Count only records scoped to the fixture.
ORDERS = """customer_orders c join checkout_quotes q on c.quote_id=q.id
where q.outlet=:o and c.owner=:shopper and q.owner=c.owner and """
PAY = "payments where outlet=:o and owner=:shopper and "
MEMBER = "customer_interests where outlet=:o and owner=:buyer and "
CLUB = "engagement_entries where outlet=:o and "
APPLICATION = """partner_requests where outlet=:o and owner=:partner and
kind='apply' and state='posted' and reviewer<>maker and snapshot->>'kind'="""
CONTRACT = "partner_agreements where outlet=:o and owner=:partner and active and kind="
LEDGER = "partner_ledger where outlet=:o and "
CATALOG = """catalog_products p join catalog_revisions r on r.id=p.published
join catalog_categories k on k.slug=r.category join catalog_packs s on s.revision=r.id
where p.outlet=:o and k.outlet=p.outlet and k.enabled and """
PAGE = (
    CLUB
    + """kind='page' and state='published' and reviewer<>owner
and details->>'release'='1' and """
)
CHECKS: dict[str, dict[str, tuple[int, str]]] = {
    "information": {
        "UX-01-007": (
            1,
            CATALOG
            + """p.slug='black' and s.sku='TEA1' and r.media->>0='/media/1.jpeg'
              and exists (select 1 from shopping_carts where outlet=:o and owner=:shopper
              and items->0->>'sku'=s.sku and items->0->>'units'='2')""",
        ),
        "UX-01-011": (
            2,
            PAGE
            + """(slot,details->>'body') in (('en/story-01','Hand-picked leaves'),
             ('en/story-02','Packed at source'))""",
        ),
        "UX-01-014": (
            2,
            """engagement_entries e join delivery_options s on e.slot='en/outlet-'||cast(s.id as text)
            join delivery_options l on l.code=s.outlet and l.outlet=s.code
            where e.outlet=:o and s.code=:o and e.kind='page' and e.state='published' and e.reviewer<>e.owner
            and s.kind='site' and l.kind='link' and l.enabled and s.enabled
            and (s.name,e.details->>'body') in (('Galle','Harbour Road · 09:00–17:00'),('Kandy','Hill Road · Closed'))""",
        ),
        "UX-01-019": (
            3,
            PAGE
            + """(slot,details->>'body') in (('en/academy','Learn to brew'),
             ('si/academy','තේ හදමු'),('ta/academy','தேநீர் தயாரிப்போம்'))""",
        ),
        "UX-01-020": (
            1,
            PAGE
            + """slot='en/faq-brew' and details->>'body'='Steep for three minutes'
             and exists (select 1 from engagement_entries where outlet=:o and state='withdrawn' and slot='en/faq-old')
             and exists (select 1 from engagement_entries where outlet=:o and state='draft' and details->>'slug'='faq-private')""",
        ),
        "UX-01-021": (
            1,
            """operations_items where outlet=:o and maker=:shopper and kind='ticket'
             and details->>'subject'='Store enquiry'""",
        ),
        "UX-01-022": (
            2,
            PAGE
            + """(slot,details->>'body') in (('en/privacy','First approved policy'),
             ('en/terms','Sample conditions'))""",
        ),
        "UX-01-023": (
            2,
            PAGE
            + """(slot,details->>'body') in (('en/refund','Sample refund rules'),
             ('en/shipping','Sample shipping rules'))""",
        ),
    },
    "replacement": {
        "UX-01-014": (
            1,
            "delivery_options where outlet=:o and kind='link' and name='Galle' and not enabled and version=2",
        ),
        "UX-01-022": (
            1,
            CLUB
            + """kind='page' and state='published' and reviewer<>owner and slot='en/privacy'
             and details->>'release'='2' and details->>'body'='Second approved policy'
             and exists (select 1 from engagement_entries where outlet=:o and state='replaced'
             and details->>'body'='First approved policy')""",
        ),
    },
    "collections": {
        "UX-01-002": (1, CATALOG + "r.name->>'en'='Cinnamon' and p.slug='cinnamon'"),
        **{
            code: (1, CATALOG + f"k.slug='{category}' and p.slug='{slug}'")
            for code, category, slug in [
                ("UX-01-003", "tea", "black"),
                ("UX-01-004", "pepper", "pepper"),
                ("UX-01-005", "cinnamon", "cinnamon"),
                ("UX-01-006", "gifts", "gifts"),
            ]
        },
    },
    "manage": {
        "UX-01-001": (
            1,
            CLUB
            + "kind='page' and slot='en/home' and state='published' and details->>'body'='Small harvest'",
        ),
        "EXT-008": (
            1,
            CLUB
            + "kind='page' and state='draft' and details->>'slug'='home' and details->>'body'='Small harvest'",
        ),
    },
    "review": {
        "UX-01-013": (
            1,
            "packaging_batches where outlet=:o and code=:batch and state='review' and not recalled",
        )
    },
    "recalled": {
        "UX-01-012": (
            1,
            """packaging_batches b join purchase_orders p on p.id=b.source
        where b.outlet=:o and b.code=:batch and b.recalled and p.recalled and p.code=:source""",
        )
    },
    "network": {
        "UX-01-015": (1, APPLICATION + "'agent'"),
        "UX-01-016": (1, APPLICATION + "'franchise'"),
        "UX-01-017": (1, APPLICATION + "'trade'"),
        "UX-03-025": (1, CONTRACT + "'trade'"),
        "UX-03-026": (1, CONTRACT + "'agent'"),
        "UX-03-027": (1, CONTRACT + "'franchise'"),
    },
    "identity": {
        "UX-02-002": (1, "accounts where email=:new and active"),
        "UX-02-003": (
            1,
            "email_challenges where email=:new and purpose='register' and consumed",
        ),
        "UX-02-004": (
            1,
            "email_challenges where email=:recovered and purpose='recover' and consumed",
        ),
        "UX-02-005": (1, "browser_sessions where account=:recovery and expires>now()"),
        "UX-02-006": (
            1,
            """audit_events where actor=:registered and action='identity.linked.mobile'
            and not exists (select 1 from identity_links where account=:registered and kind='mobile')""",
        ),
        "UX-02-007": (
            0,
            "browser_sessions where account=:registered and expires>now()",
        ),
        "UX-02-008": (
            1,
            "identity_links where account=:registered and kind='email' and destination=:alias",
        ),
        "UX-02-009": (
            1,
            "audit_events where actor=:manager and action='session.revoked'",
        ),
        "UX-02-010": (
            1,
            "identity_cases where outlet=:o and account=:registered and reviewer=:manager and state='approved'",
        ),
        "UX-02-011": (
            1,
            "accounts where id=:recovery and id<>:registered and active and name='Recovered'",
        ),
        "UX-03-002": (
            1,
            "accounts where id=:registered and name='Fixture member' and version=2",
        ),
    },
    "open": {
        "UX-01-010": (3, ORDERS + "q.total=1600"),
        "UX-02-001": (
            1,
            "email_challenges where email=:email and purpose='login' and consumed",
        ),
        "UX-03-003": (
            1,
            "customer_addresses where owner=:shopper and archived and address='Sample Street 2'",
        ),
        "UX-03-004": (1, ORDERS + "c.state='cancelled'"),
        "UX-03-005": (
            1,
            """order_fulfillments f join customer_orders c on c.id=f.order_id
        where f.outlet=:o and c.owner=:shopper and f.stage='requested'""",
        ),
        "UX-03-006": (2, PAY + "state='paid' and amount=1600"),
        "UX-03-008": (
            2,
            """invoice_snapshots i join payments p on p.id=i.payment_id
        where p.outlet=:o and p.owner=:shopper and p.state='paid' and p.order_id=i.order_id""",
        ),
        "UX-03-009": (
            1,
            "saved_packs where outlet=:o and owner=:shopper and slug='black' and sku='TEA1'",
        ),
        "UX-03-011": (
            1,
            "shopping_carts where outlet=:o and owner=:shopper and version>1 and items::text='[]'",
        ),
        "UX-03-019": (
            1,
            """payment_refunds r join payments p on p.id=r.payment_id
        where p.outlet=:o and p.owner=:shopper and r.owner=p.owner and r.state='pending'""",
        ),
        "UX-04-001": (
            1,
            "cart_merges where outlet=:o and owner=:shopper and items->0->>'units'='1' and items->0->>'sku'='TEA1'",
        ),
        "UX-04-002": (1, ORDERS + "q.address->>'address'='Sample Street 2'"),
        "UX-04-003": (
            1,
            ORDERS + "q.options->>'site_name'='North desk' and c.state='paid'",
        ),
        "UX-04-005": (2, PAY + "method='sandbox' and state='paid'"),
        "UX-04-007": (
            2,
            """finance_journals j join payments p on p.id=j.payment_id
        where j.outlet=:o and p.owner=:shopper and j.kind='capture' and p.amount=j.amount""",
        ),
    },
    "partners": {
        "UX-03-024": (
            1,
            """order_outbox e join customer_orders c on c.id=e.order_id join checkout_quotes q on q.id=c.quote_id
        where q.outlet=:o and c.owner=:buyer and e.state='paid' and e.read_at is not null""",
        ),
    },
    "members": {
        "UX-02-012": (1, MEMBER + "history and offers and not alerts"),
        "UX-03-001": (
            1,
            """customer_orders c join checkout_quotes q on q.id=c.quote_id
        where q.outlet=:o and c.owner=:buyer and c.state='paid'""",
        ),
        "UX-03-010": (1, MEMBER + "recent->>0='black'"),
        "UX-03-016": (
            1,
            """member_events where outlet=:o and owner=:buyer and action='refund'""",
        ),
        "UX-03-021": (1, MEMBER + "not alerts and watches::text='[]'"),
        "UX-03-022": (1, MEMBER + "offers"),
        "UX-03-023": (
            1,
            "operations_items where outlet=:o and maker=:buyer and kind='ticket' and details->>'subject'='Member question'",
        ),
    },
    "checkout": {
        "UX-04-004": (
            1,
            """customer_orders c join checkout_quotes q on q.id=c.quote_id where q.outlet=:o and c.owner=:buyer
        and q.options->'selected'->'gift'->>'kind'='hamper' and c.state='cancelled'""",
        ),
        "UX-04-009": (
            1,
            """customer_orders c join checkout_quotes q on q.id=c.quote_id where q.outlet=:o and c.owner=:buyer
        and q.options->'selected'->'gift'->>'ribbon'='Ocean' and c.reason='Sandbox cancellation'""",
        ),
    },
    "finance": {
        "UX-03-007": (
            1,
            """payments a join payments b on a.order_id=b.order_id where a.outlet=:o and a.owner=:buyer
        and a.reference='TEST-001' and a.state='rejected' and b.reference='TEST-002' and b.state='refunded'""",
        ),
        "UX-04-006": (
            2,
            "payments where outlet=:o and owner=:buyer and method='transfer' and reviewer<>owner",
        ),
        "UX-04-008": (
            1,
            "payments where outlet=:o and owner=:buyer and method='sandbox' and state='failed'",
        ),
    },
    "club": {
        "UX-03-017": (
            1,
            """member_events s join member_events i on i.id=s.target where s.outlet=:o and s.owner=:partner
            and s.action='spend' and s.payload->>'amount'='25' and i.payload->>'kind'='gift_card' and i.payload->>'amount'='100'""",
        ),
        "UX-03-018": (
            1,
            CLUB + "owner=:partner and kind='renewal' and state='collected'",
        ),
        "UX-03-020": (
            1,
            CLUB
            + "owner=:partner and kind='review' and state='published' and reviewer<>owner and details->>'slug'='black'",
        ),
        "EXT-003": (
            1,
            CLUB
            + "kind='guide' and state='published' and details->>'body'='Brew carefully'",
        ),
        "EXT-005": (
            1,
            CLUB
            + "kind='recipe' and state='published' and details->>'body'='Brew carefully'",
        ),
        "EXT-009": (
            1,
            CLUB
            + "kind='consent' and owner=:partner and state='disabled' and version=2",
        ),
    },
    **{
        stage: {
            "UX-03-013": (
                1,
                LEDGER
                + "owner=:partner and kind in ('loyalty','loyalty_reversal') group by owner having sum(amount)="
                + amount,
            )
        }
        for stage, amount in [("silver", "250"), ("gold", "1000"), ("downgrade", "250")]
    },
    "earned": {
        "UX-03-012": (1, LEDGER + "owner=:manager and kind='loyalty' and amount=16"),
        "UX-03-014": (
            1,
            """order_attributions a join partner_agreements p on p.id=a.partner
            where p.outlet=:o and p.owner=:partner and p.kind='referrer'""",
        ),
        "UX-03-015": (1, LEDGER + "owner=:partner and kind='referral' and amount=50"),
    },
    "reversed": {
        "UX-03-012": (
            1,
            LEDGER + "owner=:manager and kind='loyalty_reversal' and amount=-16",
        ),
        "UX-03-015": (
            1,
            LEDGER + "owner=:partner and kind='referral_reversal' and amount=-50",
        ),
    },
}


def verify(flow: Flow, mode: str, email: str) -> None:
    if mode not in CHECKS:
        return
    with Session(flow.engine) as db:
        params: dict[str, object] = {
            "o": flow.src,
            "email": email,
            "batch": flow.code,
            "source": flow.source,
            "new": "new-" + email,
            "recovered": "recover-" + email,
            "alias": "alias-" + email,
        }
        for key, index in [("manager", 0), ("partner", 2), ("buyer", 3)]:
            params[key] = db.get_one(BrowserSession, digest(flow.tokens[index])).account
        for key, address in [
            ("shopper", "email"),
            ("registered", "new"),
            ("recovery", "recovered"),
        ]:
            params[key] = db.scalar(
                text("select id from accounts where email=:address"),
                {"address": params[address]},
            )
        for code, (expected, source) in CHECKS[mode].items():
            count = db.scalar(
                text("select count(*) from (select 1 from " + source + ") as matches"),
                params,
            )
            assert count == expected, (mode, code, expected, count)
