"""Period movement totals in Colombo time from canonical ledgers."""

import csv
import io
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.features.finance.models import Journal, TillEntry
from app.features.inventory.commands import check
from app.features.inventory.models import Movement
from app.features.partners.models import Entry as Ledger
from app.features.pos.models import Shift
from app.features.records.models import Revision, WorkItem

Area = Literal["all", "finance", "stock", "sales", "outlet", "staff", "partner"]


class Metric(BaseModel):
    area: str
    metric: str
    unit: str
    value: Decimal


def period(
    db: Session, outlet: str, start: date, end: date, area: Area
) -> list[Metric]:
    check(start <= end < date.max and (end - start).days <= 365, 422)
    zone = ZoneInfo("Asia/Colombo")
    lo = datetime.combine(start, time.min, zone)
    hi = datetime.combine(end + timedelta(days=1), time.min, zone)
    result = []

    def add(group: str, metric: str, value: Decimal | int, unit: str = "LKR") -> None:
        if area in ("all", group):
            result.append(Metric(area=group, metric=metric, value=value, unit=unit))

    if area in ("all", "finance", "sales", "outlet"):
        web = select(
            case((Journal.kind == "capture", "capture"), else_="web refund").label(
                "kind"
            ),
            Journal.amount.label("amount"),
            Journal.payment_id.label("ref"),
        ).where(Journal.outlet == outlet, Journal.posted >= lo, Journal.posted < hi)
        pos = (
            select(
                case((TillEntry.kind == "sale", "sale"), else_="till refund"),
                TillEntry.amount,
                TillEntry.receipt,
            )
            .join(Shift, Shift.id == TillEntry.shift)
            .where(
                Shift.outlet == outlet, TillEntry.posted >= lo, TillEntry.posted < hi
            )
        )
        entries = web.union_all(pos).subquery()
        values = {
            kind: (amount, count)
            for kind, amount, count in db.execute(
                select(
                    entries.c.kind,
                    func.sum(entries.c.amount),
                    func.count(func.distinct(entries.c.ref)),
                ).group_by(entries.c.kind)
            )
        }
        for kind, (amount, count) in values.items():
            add("sales", kind, count, "transactions")
            add("finance", kind, amount)
        online = values.get("capture", (0, 0))[0] - values.get("web refund", (0, 0))[0]
        till = values.get("sale", (0, 0))[0] - values.get("till refund", (0, 0))[0]
        add("outlet", "online_net", online)
        add("outlet", "till_net", till)
        add("outlet", "net", online + till)
    if area in ("all", "stock"):
        movements = db.execute(
            select(
                Movement.action,
                func.sum(Movement.delta),
                func.sum(Movement.reserved_delta),
            )
            .where(Movement.outlet == outlet, Movement.at >= lo, Movement.at < hi)
            .group_by(Movement.action)
        )
        for action, delta, reserved in movements:
            add("stock", action, delta, "units")
            add("stock", action, reserved, "reserved units")
    if area in ("all", "staff"):
        events = db.execute(
            select(
                WorkItem.kind,
                Revision.snapshot["state"].astext.label("staff_state"),
                func.count(),
            )
            .join(WorkItem, WorkItem.id == Revision.target)
            .where(
                WorkItem.outlet == outlet,
                WorkItem.kind.in_(("shift", "leave", "payroll", "employee")),
                Revision.at >= lo,
                Revision.at < hi,
            )
            .group_by(WorkItem.kind, "staff_state")
        )
        for kind, state, count in events:
            add("staff", kind + " " + state, count, "events")
    if area in ("all", "partner"):
        amounts = db.execute(
            select(Ledger.kind, func.sum(Ledger.amount))
            .where(Ledger.outlet == outlet, Ledger.created >= lo, Ledger.created < hi)
            .group_by(Ledger.kind)
        )
        for kind, amount in amounts:
            add(
                "partner",
                kind,
                amount,
                "points"
                if kind.removesuffix("_reversal") in ("loyalty", "referral", "redeem")
                else "LKR",
            )
    return sorted(result, key=lambda r: (r.area, r.metric, r.unit))


def export(outlet: str, start: date, end: date, rows: list[Metric]) -> str:
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["outlet", "from", "through", "area", "metric", "unit", "value"])
    for r in rows:
        writer.writerow(
            [
                ("'" if outlet.startswith("-") else "") + outlet,
                start,
                end,
                r.area,
                r.metric,
                r.unit,
                r.value,
            ]
        )
    return stream.getvalue()
