"""Independently reviewed compensation. Original receipts and postings stay intact."""

from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.finance.models import FinanceEvent
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, lock
from app.features.packaging import service as packaging
from app.features.packaging.schemas import BatchDecision
from app.features.pos import service as pos
from app.features.pos.models import Shift
from app.features.pos.schemas import Drawer
from app.features.warehouse import desk
from app.features.warehouse import service as warehouse
from app.features.warehouse.models import Purchase
from app.features.warehouse.schemas import ReturnBulk

from . import repository as repo
from .models import Revision, WorkspaceRecord
from .operations import FINANCIAL, create
from .routing import REVERSALS, verify_effect
from .schemas import WorkView


def change(
    db: Session, row: WorkspaceRecord, actor: UUID, action: str, reason: str
) -> None:
    code = row.code[3:]
    rule = REVERSALS.get(code)
    check(rule and not rule.startswith("Final") and row.result)
    assert row.result
    if action == "request_reverse":
        check(row.state == "applied" and actor == row.maker)
        row.state = "reversal_requested"
        return
    if action in ("approve_reverse", "deny_reverse"):
        check(row.maker != actor, 403)
        check(row.state == "reversal_requested")
        row.state = "reversal_approved" if action == "approve_reverse" else "applied"
        return
    check(row.maker == actor, 403)
    if action == "cancel_reverse":
        check(row.state in ("reversal_requested", "reversal_approved"))
        row.state = "applied"
        return
    check(row.state == "reversal_approved")
    approval = db.scalar(
        select(Revision).filter_by(target=row.id, version=row.version - 1)
    )
    check(approval and approval.command["action"] == "approve_reverse")
    assert approval
    active_account(db, approval.actor)
    require(db, approval.actor, row.outlet, *REVIEWERS, area="records")
    lock(db, "outlet:" + row.outlet)
    verify_effect(db, row.outlet, row.code, row.result, row.id)
    compensate(db, row, actor, reason)
    row.state = "reversed"


def compensate(db: Session, row: WorkspaceRecord, actor: UUID, reason: str) -> None:
    code, outlet, target = row.code[3:], row.outlet, row.result
    assert target
    key = uuid4()
    if code in ("07-003", "07-021"):
        shift = db.get_one(Shift, target)
        check(not shift.closed and shift.cashier == actor)
        if code == "07-003":
            check(shift.version == 0)
            command = Drawer(
                action="close",
                amount=shift.expected,
                key=key,
                reason=reason,
                shift=target,
                version=shift.version,
            )
        else:
            command = Drawer(
                action="cash_out" if row.fields["Type"] == "Cash in" else "cash_in",
                amount=Decimal(row.fields["Amount"]),
                key=key,
                reason=reason,
                shift=target,
                version=shift.version,
            )
        pos.command(db, actor, outlet, command)
        return
    if code == "08-013":
        packaging.command(
            db,
            actor,
            outlet,
            BatchDecision(action="cancel_pack", batch=target, key=key, reason=reason),
        )
        return
    if code in ("09-006", "09-007"):
        warehouse.undo_intake(db, outlet, target, code == "09-007")
        return
    if code == "09-008":
        order = db.get_one(Purchase, target)
        desk.command(
            db,
            actor,
            outlet,
            ReturnBulk(
                action="return_bulk",
                key=key,
                reason=reason,
                order=target,
                grams=order.grams,
            ),
        )
        return
    item = repo.item(db, outlet, target)
    if item.kind == "asset":
        rows = repo.items(db, outlet)
        reversed_ids = {
            r.parent for r in rows if r.kind == "charge_offset" and r.state == "posted"
        }
        check(
            not any(
                r.kind == "depreciation"
                and r.parent == item.id
                and r.state != "denied"
                and r.id not in reversed_ids
                for r in rows
            )
        )
    if item.kind == "ticket":
        check(item.details.get("response_record") == str(row.id))
        item.details = {
            k: v
            for k, v in item.details.items()
            if k not in ("response", "response_record")
        }
        item.state = "open"
    elif item.kind in FINANCIAL:
        check(item.state in ("pending", "approved", "posted"))
        if item.state == "posted":
            check(
                not any(
                    e.details.get("reversal_of") == str(target)
                    for e in db.scalars(select(FinanceEvent).filter_by(outlet=outlet))
                )
            )
            counter = create(
                db,
                outlet,
                actor,
                "correction",
                str(target),
                {
                    "debit": item.details["credit"],
                    "credit": item.details["debit"],
                    "reversal_of": str(target),
                },
                item.amount,
                "posted",
                parent=target,
            )
            repo.finish(
                db,
                actor,
                {"action": "offset", "data": {"key": str(key), "reason": reason}},
                WorkView.model_validate(counter),
            )
        else:
            item.state = "denied"
        if item.kind == "allocation":
            assert item.parent
            doc = repo.item(db, outlet, item.parent)
            doc.remaining += item.amount
            doc.version += 1
        if item.state == "posted":
            return
    else:
        check(
            item.state
            == (
                "active"
                if item.kind == "budget"
                else "pending"
                if item.kind == "employee"
                else "draft"
            )
        )
        item.state = "void"
    item.reference += "/withdrawn/" + str(item.id) if item.kind != "ticket" else ""
    item.version += 1
