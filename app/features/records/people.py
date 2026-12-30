"""Employee identity links never grant access by themselves."""

import csv
import io
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.models import Grant
from app.features.governance.roles import access, current
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, now

from . import costing
from . import repository as repo
from .models import WorkItem
from .schemas import StaffLink, WorkView

STAFF = (*REVIEWERS, "cashier", "warehouse", "editor", "driver")


def bind(db: Session, outlet: str, actor: UUID, data: StaffLink) -> WorkItem:
    row = repo.item(db, outlet, data.employee)
    check(
        row.kind == "employee"
        and row.state == "active"
        and row.version == data.version
        and "account" not in row.details
    )
    active_account(db, data.account)
    grant = require(db, data.account, outlet, *STAFF, area="personal")
    check(row.details["Role"].casefold() == grant.role, 422)
    check(actor != data.account, 403)
    check(
        not any(
            x.kind == "employee"
            and x.state == "active"
            and x.details.get("account") == str(data.account)
            for x in repo.items(db, outlet)
        )
    )
    row.details = {**row.details, "account": str(data.account)}
    row.version += 1
    return row


def visible(
    db: Session, outlet: str, actor: UUID, personal: bool = False
) -> list[WorkView]:
    grant = require(
        db,
        actor,
        outlet,
        *(STAFF if personal else REVIEWERS),
        area="personal" if personal else "workforce",
    )
    rows = repo.items(db, outlet)
    if personal:
        ids = {
            r.id
            for r in rows
            if r.kind == "employee"
            and r.state == "active"
            and r.details.get("account") == str(actor)
        }
        rows = [
            r
            for r in rows
            if r.id in ids
            or (
                r.parent in ids
                and (
                    r.kind in ("shift", "leave", "document")
                    or (r.kind == "payroll" and r.state == "posted")
                )
            )
        ]
    elif grant.role != "manager":
        rows = [
            r
            for r in rows
            if r.kind not in ("employee", "shift", "document")
            and (r.kind not in ("payroll", "leave") or r.state == "pending")
        ]
    views = [WorkView.model_validate(r) for r in rows]
    if not personal:
        if access(db, current(db, actor, outlet)).get("records"):
            costing.balances(db, outlet, rows, views)
        else:
            views = [
                r
                for r in views
                if r.kind in ("employee", "shift", "leave", "document", "payroll")
            ]
    if personal or grant.role == "manager":
        grants = {
            str(g.account): g
            for g in db.scalars(select(Grant).filter_by(outlet=outlet))
        }
        for v in views:
            if v.kind == "employee":
                linked = grants.get(v.details.get("account", ""))
                status = (
                    "Unlinked"
                    if not linked
                    else "Revoked"
                    if linked.revoked
                    else "Expired"
                    if linked.expires <= now()
                    else "Mismatch"
                    if linked.role != v.details["Role"].casefold()
                    else "Matched"
                )
                v.details = {
                    **v.details,
                    "Grant status": status,
                    "Granted role": linked.role if linked else "",
                }
    if personal and not any(
        v.kind == "employee" and v.details["Grant status"] == "Matched" for v in views
    ):
        return []
    return views


def export(db: Session, outlet: str, actor: UUID) -> str:
    require(db, actor, outlet, "manager", area="exports")
    require(db, actor, outlet, "manager", area="workforce")
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["id", "employee", "kind", "state", "period", "amount_lkr"])
    for r in repo.items(db, outlet):
        if r.kind in ("employee", "shift", "leave", "payroll", "document"):
            writer.writerow(
                [
                    r.id,
                    r.parent or r.id,
                    r.kind,
                    r.state,
                    r.details.get("day", r.details.get("month", "")),
                    r.amount,
                ]
            )
    return stream.getvalue()
