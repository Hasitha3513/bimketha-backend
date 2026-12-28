"""Outlet reporting and statement checks. No domain postings."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.features.customers import members
from app.features.engagement.models import Entry as Activity
from app.features.governance.models import Audit
from app.features.inventory.commands import check, lock, now, today
from app.features.inventory.models import Movement
from app.features.orders.models import Order, Quote
from app.features.packaging.models import Batch
from app.features.partners.models import Agreement, Attribution, Entry, Proposal
from app.features.warehouse.models import Purchase

from .assistance import snapshot
from .models import WorkItem, WorkspaceRecord
from .schemas import PeriodLine, Source

REPORTS = {
    "05-023",
    "05-024",
    "05-027",
    "06-001",
    "06-029",
    "06-033",
    "06-045",
    "08-001",
    "08-033",
    "09-001",
    "09-019",
    "10-001",
    "10-013",
    "12-001",
    "12-003",
    "12-004",
    "12-009",
    "12-027",
    "12-028",
    "12-043",
    "12-046",
    "12-055",
    "14-001",
    "14-005",
    "14-009",
    "14-016",
}
CHECKS = {
    "05-017",
    "05-018",
    "05-038",
    "06-032",
    "06-037",
    "09-016",
    "12-018",
    "13-001",
    "13-002",
    "13-003",
    "13-011",
    "13-016",
    "13-020",
    "13-021",
    "13-023",
}
ZONE = ZoneInfo("Asia/Colombo")
D = Decimal


def money(n: Decimal) -> Decimal:
    return n.quantize(D(".01"), rounding=ROUND_HALF_UP)


def lines(
    db: Session, outlet: str, code: str, start: date, end: date
) -> list[PeriodLine]:
    c = code[3:]
    check(code.startswith("UX-") and c in REPORTS | CHECKS, 422)
    check(
        date(1900, 1, 1) <= start <= end <= today() and (end - start).days <= 365, 422
    )
    lo = datetime.combine(start, time.min, ZONE)
    hi = datetime.combine(end + timedelta(days=1), time.min, ZONE)
    lock(db, "outlet:" + outlet)
    result: list[PeriodLine] = []

    def add(
        key: object,
        basis: str,
        fields: dict[str, Any],
        events: list[tuple[datetime, Decimal]] | None = None,
        unit: str = "LKR",
        stamp: object = "",
    ) -> None:
        identity = f"{start}/{end}/{key}"
        label = f"{outlet} · {start} – {end} · {basis}"
        closing = None
        if events is not None:
            opening = money(sum((v for t, v in events if t < lo), D()))
            plus = money(sum((v for t, v in events if lo <= t < hi and v > 0), D()))
            minus = money(sum((-v for t, v in events if lo <= t < hi and v < 0), D()))
            closing = opening + plus - minus
            label += f" · {unit} {opening:f} + {plus:f} − {minus:f} = {closing:f}"
        result.append(
            PeriodLine(
                source=snapshot(
                    code,
                    outlet,
                    identity,
                    label,
                    (stamp, sorted(events or [])),
                    **fields,
                ),
                closing=closing,
                unit=unit if events is not None else None,
            )
        )

    def finance() -> None:
        from app.features.finance.statements import report

        from .operations import ASSETS, EXPENSES, INCOME, LIABILITIES

        statement = report(db, outlet)
        entries = [r for r in statement.entries if r.posted < hi]

        def movements(
            accounts: set[str], sign: int = 1
        ) -> list[tuple[datetime, Decimal]]:
            return [
                (
                    r.posted,
                    r.amount
                    * sign
                    * (int(r.debit in accounts) - int(r.credit in accounts)),
                )
                for r in entries
                if (r.debit in accounts) != (r.credit in accounts)
            ]

        def net(accounts: set[str], sign: int = 1, all_dates: bool = False) -> Decimal:
            return sum(
                (v for t, v in movements(accounts, sign) if all_dates or t >= lo), D()
            )

        revenue = net(INCOME, -1)
        cost = net({"Cost of sales"})
        expenses = net(EXPENSES)
        cash = {"cash", "drawer", "bank", "Bank", "Cash"}
        receivable = net({"Receivables"}, 1, True)
        profit = revenue - expenses
        if c == "13-002":
            for name in sorted(ASSETS | LIABILITIES | INCOME | EXPENSES | {"Equity"}):
                category = (
                    "Asset"
                    if name in ASSETS
                    else "Liability"
                    if name in LIABILITIES
                    else "Income"
                    if name in INCOME
                    else "Expense"
                    if name in EXPENSES
                    else "Equity"
                )
                add(
                    name,
                    name + " · debit less credit",
                    {
                        "Account": name,
                        "Type": category,
                        "Balance": net({name}, 1, True),
                    },
                    movements({name}),
                )
        elif c == "13-003":
            for name in sorted(
                {a for r in entries if r.posted >= lo for a in (r.debit, r.credit)}
            ):
                ledger = movements({name})
                add(
                    name,
                    name + " · debit less credit",
                    {
                        "Reference": name,
                        "Debits": sum(v for t, v in ledger if t >= lo and v > 0),
                        "Credits": sum(-v for t, v in ledger if t >= lo and v < 0),
                    },
                    ledger,
                )
        elif c in {"13-001", "13-016"}:
            flows = movements(cash)
            fields: dict[str, Any] = (
                {
                    "Cash balance": net(cash, 1, True),
                    "Receivables": receivable,
                    "Payables": net({"Supplier payable"}, -1, True),
                    "Net profit": profit,
                }
                if c == "13-001"
                else {
                    "Inflows": sum(v for t, v in flows if t >= lo and v > 0),
                    "Outflows": sum(-v for t, v in flows if t >= lo and v < 0),
                }
            )
            add("cash", "Cash and bank · internal transfers excluded", fields, flows)
        elif c in {"05-038", "06-032", "13-023"}:
            centres = {
                w.id: str(w.details["centre"])
                for w in db.scalars(
                    select(WorkItem).filter_by(outlet=outlet, state="posted")
                )
                if w.details.get("centre")
            }
            groups: dict[str, list[tuple[datetime, Decimal]]] = defaultdict(list)
            for r in entries:
                delta = r.amount * (
                    int(r.debit in EXPENSES) - int(r.credit in EXPENSES)
                )
                if delta:
                    groups[centres.get(r.reversal_of or r.id, "Unallocated")].append(
                        (r.posted, delta)
                    )
            for centre, events in groups.items():
                amount = sum((v for t, v in events if t >= lo), D())
                add(
                    centre,
                    centre + " · posted expenses",
                    {"Costs" if c == "13-023" else "Amount": amount},
                    events,
                )
        else:
            mapped: dict[str, dict[str, Any]] = {
                "06-001": {
                    "Outlet revenue": revenue,
                    "Gross profit": revenue - cost,
                    "Inventory value": net({"Bulk stock", "Finished goods"}, 1, True),
                    "Outstanding balance": receivable,
                },
                "06-033": {"Net sales": revenue, "Operating costs": expenses},
                "06-045": {"Outlets": 1, "Revenue": revenue, "Profit": profit},
                "12-001": {
                    "Revenue": revenue,
                    "Cost of sales": cost,
                    "Gross profit": revenue - cost,
                    "Active outlets": int(bool(revenue)),
                },
                "12-003": {"Actual": revenue},
                "12-055": {
                    "Revenue": revenue,
                    **(
                        {"Margin": money((revenue - cost) * 100 / revenue)}
                        if revenue
                        else {}
                    ),
                },
            }
            if c == "06-045":
                mapped[c]["Stock"] = (
                    db.scalar(
                        select(func.sum(Movement.delta)).where(
                            Movement.outlet == outlet, Movement.at < hi
                        )
                    )
                    or 0
                )
            add(
                "outlet",
                "Posted income and expenses · single outlet",
                mapped[c],
                stamp=[r.id for r in entries],
            )

    def partner_ledger() -> None:
        by_owner: dict[str, list[Entry]] = defaultdict(list)
        points = c == "13-020"
        kinds = (
            {"loyalty", "redeem", "referral"}
            if points
            else {"commission", "withdraw", "bonus"}
        )
        for entry in db.scalars(
            select(Entry)
            .where(Entry.outlet == outlet, Entry.created < hi)
            .order_by(Entry.created, Entry.id)
        ):
            if entry.kind.removesuffix("_reversal") in kinds:
                by_owner[str(entry.owner)].append(entry)
        for owner, ledger_rows in by_owner.items():
            changes = [(e.created, e.amount) for e in ledger_rows]
            earned = sum(
                (
                    e.amount
                    for e in ledger_rows
                    if e.created >= lo and e.kind.startswith("commission")
                ),
                D(),
            )
            released = -sum(
                (
                    e.amount
                    for e in ledger_rows
                    if e.created >= lo and e.kind.startswith("withdraw")
                ),
                D(),
            )
            if c == "05-018":
                for e in ledger_rows:
                    if e.kind == "commission" and e.created >= lo:
                        add(
                            e.id,
                            f"Commission {e.id} · owner ledger incl. bonuses",
                            {
                                "Reference": e.source,
                                "Fulfilled date": e.created.astimezone(ZONE).date(),
                                "Amount": e.amount,
                            },
                            changes,
                        )
            elif points:
                add(
                    owner,
                    f"Member {owner} · reward points",
                    {"Outstanding points": sum(v for _, v in changes)},
                    changes,
                    "points",
                )
            else:
                add(
                    owner,
                    f"Partner {owner} · incl. bonuses",
                    {"Commission earned": earned, "Released amount": released},
                    changes,
                )

    def trade_sales() -> None:
        for agreement in db.scalars(
            select(Agreement).filter_by(outlet=outlet, kind="trade")
        ):
            trade = [
                (p.posted, p.amount if p.kind == "invoice" else -p.amount)
                for p in db.scalars(
                    select(Proposal).where(
                        Proposal.outlet == outlet,
                        Proposal.owner == agreement.owner,
                        Proposal.kind.in_(["invoice", "payment"]),
                        Proposal.state == "posted",
                        Proposal.posted < hi,
                    )
                )
                if p.posted
            ]
            sales = [v for t, v in trade if t >= lo and v > 0]
            if c == "06-037":
                if (
                    not agreement.active
                    or not agreement.starts <= end <= agreement.ends
                ):
                    continue
                add(
                    agreement.id,
                    f"{agreement.id} · invoiced less paid, current line excludes commitments",
                    {
                        "Credit line": agreement.terms["credit"],
                        "Drawn credit": sum(v for _, v in trade),
                    },
                    trade,
                    stamp=agreement.version,
                )
            elif sales:
                add(
                    agreement.id,
                    f"{agreement.id} · posted trade invoices",
                    {"Sales": sum(sales)}
                    if c == "10-013"
                    else {
                        "Wholesale sales": sum(sales),
                        "Orders": len(sales),
                        "Outstanding credit": sum(v for _, v in trade),
                    },
                    stamp=sorted(trade),
                )

    def member_value() -> None:
        history = [e for e in members.events(db, outlet, None) if e.created < hi]
        posts = {e.target: e.created for e in history if e.action == "post"}
        for issue in history:
            if issue.action != "issue" or issue.id not in posts:
                continue
            instrument = members.instrument(
                issue, history, min(now(), hi - timedelta(microseconds=1))
            )
            changes = [
                (posts[issue.id] if i.action == "issue" else i.created, i.amount)
                for i in instrument.entries
            ]
            if instrument.expired:
                changes.append((instrument.expires, -instrument.expired))
            redeemed = -sum((v for _, v in changes[1:]), D())
            if c == "12-018" and instrument.balance <= 0:
                continue
            add(
                issue.id,
                f"{instrument.kind} {issue.id} · expiry included in usage",
                {"Card balance": instrument.balance}
                if c == "12-018"
                else {"Issued value": changes[0][1], "Redeemed value": redeemed},
                changes,
            )

    def stock_movements() -> None:
        moves = db.execute(
            select(Movement, Batch, Purchase)
            .join(Batch, Movement.batch == Batch.id)
            .join(Purchase, Purchase.id == Batch.source)
            .where(Movement.outlet == outlet, Movement.at < hi)
            .order_by(Movement.at, Movement.id)
        )
        stock: list[tuple[datetime, Decimal]] = []
        output = rejects = grams = used = available = units = 0
        input_cost = free_cost = carrying = D()
        for move, batch, lot in moves:
            unit = lot.cost * batch.used_g / lot.grams / batch.units
            # Round cumulative balances so the closing total matches lot valuation.
            updated = carrying + unit * move.delta
            stock.append((move.at, money(updated) - money(carrying)))
            carrying = updated
            units += move.delta
            available += move.delta - move.reserved_delta
            free_cost += unit * (move.delta - move.reserved_delta)
            if move.action == "release" and move.at >= lo:
                output += batch.units
                rejects += batch.rejects
                grams += batch.size_g * batch.units
                used += batch.used_g
                input_cost += unit * batch.units
        if c == "08-001" and used:
            add(
                "yield",
                "Released batches",
                {"Bulk input grams": used, "Packed grams": grams},
            )
        if c == "08-033" and output:
            add(
                "packing",
                "Released batches · raw material only",
                {
                    "Output": output,
                    "Cost per unit": money(input_cost / output),
                    "Reject rate": money(D(100) * rejects / (rejects + output)),
                },
            )
        if c == "09-001" and available:
            add(
                "stock",
                "Unreserved physical stock · before quality and expiry restrictions",
                {"Stock value": money(free_cost), "Available units": available},
            )
        if c == "09-016" and units:
            value = money(sum((v for _, v in stock), D()))
            add(
                "value",
                "Physical units · material basis including waste",
                {
                    "Units valued": units,
                    "Weighted unit cost": money(value / units),
                    "Amount": value,
                },
                stock,
            )

    def suppliers() -> None:
        scores: dict[str, list[bool]] = defaultdict(list)
        for vendor_id, action in db.execute(
            select(Purchase.supplier, Audit.action)
            .join(Audit, Audit.target == Purchase.id)
            .where(
                Purchase.outlet == outlet,
                Audit.outlet == outlet,
                Audit.action.in_(["supply.approve_receipt", "supply.reject_receipt"]),
                Audit.at >= lo,
                Audit.at < hi,
            )
        ):
            scores[str(vendor_id)].append(action == "supply.approve_receipt")
        for vendor, checks in scores.items():
            add(
                vendor,
                f"Supplier {vendor} · {len(checks)} decisions",
                {"Quality pass": money(D(100) * sum(checks) / len(checks))},
            )

    def academy() -> None:
        awards: dict[str, set[str]] = defaultdict(set)
        for award in db.scalars(
            select(Activity).where(
                Activity.outlet == outlet,
                Activity.kind == "certificate",
                Activity.state == "awarded",
                Activity.created >= lo,
                Activity.created < hi,
            )
        ):
            awards[str(award.parent)].add(str(award.owner))
        for course, learners in awards.items():
            n = len(learners)
            add(
                course,
                f"Course {course} · distinct certificate earners",
                {"Course": course, "Active learners": n}
                if c == "12-046"
                else {"Completed": n, "Certificates": n},
                stamp=sorted(learners),
            )

    def daily_statements() -> None:
        days: dict[date, WorkspaceRecord] = {}
        for row in db.scalars(
            select(WorkspaceRecord).filter_by(
                outlet=outlet, code=code, state="approved"
            )
        ):
            if (
                row.source
                or not row.reviewer
                or row.reviewer == row.maker
                or not row.assessment.get("signoff")
            ):
                continue
            parts = row.evidence.split(" ", 2)
            if len(parts) != 3 or parts[0] != "Daily" or not parts[2].strip():
                continue
            try:
                day = date.fromisoformat(parts[1])
            except ValueError:
                continue
            if day.isoformat() != parts[1] or day > end or day < start:
                continue
            check(day not in days)
            days[day] = row
        if days:
            stamp = sorted((d, r.id, r.version) for d, r in days.items())
            if c == "14-009":
                add(
                    "traffic",
                    f"Approved traffic · {len(days)} daily statements",
                    {
                        k: sum(D(r.fields[k]) for r in days.values())
                        for k in ("Visits", "Search clicks")
                    },
                    stamp=stamp,
                )
            else:
                for rate in sorted({D(r.fields["Tax rate"]) for r in days.values()}):
                    taxable = [
                        (
                            datetime.combine(d, time.min, ZONE),
                            D(r.fields["Taxable base"]),
                        )
                        for d, r in days.items()
                        if D(r.fields["Tax rate"]) == rate
                    ]
                    add(
                        str(rate),
                        f"Approved taxable base · {rate}% · period only",
                        {"Taxable base": sum(v for _, v in taxable), "Tax rate": rate},
                        taxable,
                        stamp=stamp,
                    )

    def web_sales() -> None:
        from app.features.finance.models import FinanceEvent

        orders = db.execute(
            select(FinanceEvent, Order, Quote, Attribution)
            .join(Order, Order.id == FinanceEvent.target)
            .join(Quote, Order.quote_id == Quote.id)
            .outerjoin(Attribution, Attribution.order_id == Order.id)
            .where(
                FinanceEvent.outlet == outlet,
                Quote.outlet == outlet,
                FinanceEvent.action.in_(["sale", "return"]),
                FinanceEvent.at < hi,
                *([] if c == "12-004" else [FinanceEvent.at >= lo]),
            )
            .order_by(FinanceEvent.at, FinanceEvent.id)
        )
        buyers: dict[str, list[tuple[datetime, Decimal]]] = defaultdict(list)
        agents: dict[str, Decimal] = defaultdict(D)
        volumes: dict[str, int] = defaultdict(int)
        products: dict[str, Decimal] = defaultdict(D)
        campaigns: dict[str, Decimal] = defaultdict(D)
        conversions: dict[str, int] = defaultdict(int)
        commissions: dict[str, Decimal] = defaultdict(D)
        posted = defaultdict[str, Decimal](D)
        if c in {"12-027", "12-028"}:
            for source, amount_paid in db.execute(
                select(Entry.source, Entry.amount).where(
                    Entry.outlet == outlet,
                    Entry.kind.in_(["commission", "commission_reversal"]),
                    Entry.created >= lo,
                    Entry.created < hi,
                )
            ):
                posted[str(source)] += amount_paid
        for event, order, quote, link in orders:
            sign = 1 if event.action == "sale" else -1
            amount = sign * D(event.details["amount"])
            customer = str(order.owner)
            if event.at >= lo or c == "12-004":
                buyers[customer].append((event.at, amount))
            if event.at < lo:
                continue
            if quote.coupon:
                campaigns[quote.coupon] += amount
                conversions[quote.coupon] += sign
            if link and link.kind == "commission":
                partner = str(link.partner)
                agents[partner] += amount
                conversions[partner] += sign
                commissions[partner] += posted.pop(str(order.id), D())
            if c == "12-009":
                gross = sum(D(item["subtotal"]) for item in quote.lines)
                for item in quote.lines:
                    sku = item["sku"]
                    volumes[sku] += sign * item["units"]
                    products[sku] += amount * D(item["subtotal"]) / gross
        if c in {"05-023", "05-024", "05-027", "12-027", "12-028"}:
            ranking = sorted(agents, key=lambda k: (-agents[k], k))
            if c == "12-027" and ranking:
                add(
                    "agents",
                    "Agents with attributed movements",
                    {
                        "Sales": sum(agents.values()),
                        "Commission": sum(commissions.values()),
                        "Active agents": len(ranking),
                    },
                    stamp=ranking,
                )
            elif c != "12-027":
                for rank, partner in enumerate(ranking, 1):
                    attributed: dict[str, dict[str, Any]] = {
                        "05-023": {"Achieved": agents[partner]},
                        "05-024": {
                            "Agent": partner,
                            "Rank": rank,
                            "Agent count": len(ranking),
                            "Sales": agents[partner],
                        },
                        "05-027": {
                            "Member": partner,
                            "Attributed orders": conversions[partner],
                        },
                        "12-028": {
                            "Partner": partner,
                            "Sales": agents[partner],
                            "Commission": commissions[partner],
                        },
                    }
                    add(
                        partner,
                        f"Agent {partner} · attributed net sales",
                        attributed[c],
                    )
        elif c in {"06-029", "12-004"}:
            for customer, purchases in buyers.items():
                visits = [t for t, v in purchases if v > 0]
                if not visits or visits[-1] < lo:
                    continue
                fields = (
                    {
                        "Customer": customer,
                        "Visits": len(visits),
                        "Last purchase": visits[-1].astimezone(ZONE).date(),
                    }
                    if c == "06-029"
                    else {
                        "Member": customer,
                        "Lifetime spend": sum(v for _, v in purchases),
                        "Completed orders": len(visits),
                    }
                )
                add(
                    customer,
                    f"Buyer {customer} · web purchases"
                    + (" · lifetime through cutoff" if c == "12-004" else ""),
                    fields,
                    stamp=purchases,
                )
        elif c == "12-009":
            for sku, value in products.items():
                if volumes[sku] > 0:
                    add(
                        sku,
                        f"{sku} · prorated web receipts",
                        {
                            "Scenario": sku,
                            "Net sales": money(value),
                            "Quantity": volumes[sku],
                        },
                    )
        elif c == "14-005":
            if buyers:
                add(
                    "buyers",
                    "Web customers with sale or return",
                    {
                        "Segment": "Active web customers",
                        "Members": len(buyers),
                        "Revenue": sum(
                            v
                            for transactions in buyers.values()
                            for _, v in transactions
                        ),
                        "Last updated": end,
                    },
                    stamp=sorted(buyers),
                )
        else:
            for coupon, value in campaigns.items():
                add(
                    coupon,
                    "Coupon " + coupon,
                    {"Campaign": coupon, "Revenue": value}
                    if c == "12-043"
                    else {
                        "Campaign revenue": value,
                        "Conversions": conversions[coupon],
                    },
                )

    if c in {
        "05-038",
        "06-032",
        "06-001",
        "06-033",
        "06-045",
        "12-001",
        "12-003",
        "12-055",
        "13-001",
        "13-002",
        "13-003",
        "13-016",
        "13-023",
    }:
        finance()
    elif c in {"05-017", "05-018", "13-020"}:
        partner_ledger()
    elif c in {"10-001", "10-013", "06-037"}:
        trade_sales()
    elif c in {"12-018", "13-021"}:
        member_value()
    elif c in {"08-001", "08-033", "09-001", "09-016"}:
        stock_movements()
    elif c == "09-019":
        suppliers()
    elif c in {"12-046", "14-016"}:
        academy()
    elif c in {"14-009", "13-011"}:
        daily_statements()
    else:
        web_sales()
    return sorted(result, key=lambda line: line.source.id)


def verify(
    db: Session, outlet: str, code: str, source: Source, statement: str | None
) -> None:
    try:
        a, b, _ = source.id.split("/", 2)
        start, end = date.fromisoformat(a), date.fromisoformat(b)
    except ValueError:
        check(False, 422)
        return
    for line in lines(db, outlet, code, start, end):
        if line.source == source:
            if line.closing is None:
                check(statement is None, 422)
            else:
                import re

                check(
                    statement
                    and re.fullmatch(r"-?[0-9]{1,16}(?:[.][0-9]{1,2})?", statement),
                    422,
                )
                check(D(str(statement)) == line.closing)
            return
    check(False)
