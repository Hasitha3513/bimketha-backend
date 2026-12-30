from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.inventory import service as stock
from app.features.inventory.commands import REVIEWERS, check, lock, now
from app.features.partners import repository as partners
from app.features.partners.rewards import store
from app.features.promotions import service as promos

from . import recovery
from . import repository as repo
from .models import Case, Journal
from .schemas import (
    Desk,
    Legacy,
    Operation,
    OperationView,
    Restore,
    Sample,
    Save,
    Spotlight,
    Transition,
    Undo,
    Voucher,
)


def read(db: Session, outlet: str, actor: UUID, staff: bool) -> Desk:
    if staff:
        require(db, actor, outlet, *REVIEWERS, area="operations")
    lock(db, "outlet:" + outlet)
    rows = repo.cases(db, outlet, None if staff else actor)
    return Desk(
        cases=[OperationView.model_validate(x) for x in rows],
        available=repo.balance(db, outlet) if staff else None,
        redemptions=promos.report(db, outlet) if staff else [],
        issues=recovery.issues(db, rows),
    )


def featured(db: Session, code: UUID) -> dict[str, str]:
    public = store(db, code)
    row = repo.current_spotlight(db, public.outlet, code)
    if not row:
        return {}
    slug, sku = row.details["slug"], row.details["sku"]
    published_pack(db, row.outlet, slug, sku)
    return {"slug": slug, "sku": sku}


def transition(db: Session, outlet: str, actor: UUID, data: Transition) -> Case:
    row = repo.get(db, outlet, data.target, data.version)
    check(row.kind in ("voucher", "sample", "spotlight"), 404)
    check(row.maker != actor, 403)
    if data.action in ("approve", "reject"):
        check(row.state == "pending")
        row.state = "approved" if data.action == "approve" else "rejected"
        row.reviewer = actor
    elif data.action == "return":
        check(row.kind == "sample" and row.state == "issued")
        stock.till_reverse(db, actor, outlet, row.id, True, sample=True)
        row.state = "returned"
    else:
        check(
            data.action == "post" and row.state == "approved" and row.reviewer == actor
        )
        if row.kind == "voucher":
            check(row.amount is not None)
            row.state = "posted"
        else:
            lock(db, "partners:" + outlet)
            a = partners.active(db, outlet, row.maker, "agent")
            d = row.details
            check(str(a.id) == d["agent"] and a.version == d["revision"])
            if row.kind == "sample":
                lots = stock.till_issue(
                    db,
                    actor,
                    outlet,
                    row.id,
                    d["slug"],
                    d["sku"],
                    d["units"],
                    sample=True,
                )
                row.details = {**d, "lots": lots}
                row.state = "issued"
            else:
                published_pack(db, outlet, d["slug"], d["sku"])
                other = repo.current_spotlight(db, outlet, a.id)
                check(d.get("base") == (str(other.id) if other else None))
                if other:
                    other.state = "replaced"
                    other.version += 1
                row.state = "posted"
    row.version += 1
    return row


def apply(db: Session, outlet: str, actor: UUID, data: Operation) -> Case:
    fields = data.model_dump(mode="json", exclude={"key", "action"})
    if isinstance(data, (Save, Restore, Undo)):
        return recovery.settings(db, outlet, actor, data)
    if isinstance(data, (promos.Launch, promos.Stop, promos.Rollout)):
        promos.administer(db, outlet, data)
        return repo.create(db, outlet, actor, data.action, "applied", fields)
    if isinstance(data, Voucher):
        amount = data.amount if data.action == "fund" else -data.amount
        check(repo.balance(db, outlet) + amount >= 0)
        return repo.create(
            db, outlet, actor, "voucher", "pending", fields, data.reference, amount
        )
    if isinstance(data, Transition) and data.action not in ("dismiss", "archive"):
        return transition(db, outlet, actor, data)
    lock(db, "partners:" + outlet)
    a = partners.active(db, outlet, actor, "agent")
    if isinstance(data, (Spotlight, Sample)):
        published_pack(db, outlet, data.slug, data.sku)
        if isinstance(data, Spotlight):
            prior = repo.current_spotlight(db, outlet, a.id)
            fields["base"] = str(prior.id) if prior else None
        return repo.create(
            db,
            outlet,
            actor,
            data.action,
            "pending",
            {**fields, "agent": str(a.id), "revision": a.version},
        )
    if isinstance(data, Legacy):
        return repo.create(
            db,
            outlet,
            actor,
            data.action,
            "active",
            fields,
            f"{actor}/{data.reference}",
        )
    row = repo.get(db, outlet, data.target, data.version)
    check(row.maker == actor and row.kind in ("lead", "document"), 404)
    recovery.repair(db, row, data)
    return row


def command(db: Session, outlet: str, actor: UUID, data: Operation) -> OperationView:
    lock(db, f"operation:{actor}/{data.key}")
    if isinstance(data, (Voucher, promos.Launch, promos.Stop, promos.Rollout)):
        require(db, actor, outlet, "manager", area="operations")
    elif isinstance(data, Transition) and data.action not in ("dismiss", "archive"):
        require(db, actor, outlet, *REVIEWERS, area="operations")
    if isinstance(data, Transition) and data.action == "post":
        # Validate funding authority before taking the stock and cash lock.
        target = db.scalar(
            select(Case.maker).where(
                Case.id == data.target, Case.outlet == outlet, Case.kind == "voucher"
            )
        )
        if target:
            require(db, target, outlet, "manager", area="operations")
    lock(db, "outlet:" + outlet)
    if isinstance(data, (Legacy, Sample, Spotlight)) or data.action in (
        "merge",
        "correct",
        "archive",
        "dismiss",
    ):
        lock(db, "partners:" + outlet)
        partners.active(db, outlet, actor, "agent")
    payload = data.model_dump(mode="json")
    old = db.get(Journal, (actor, data.key))
    if old:
        check(old.outlet == outlet and old.payload == payload)
        return OperationView.model_validate(old.result)
    row = apply(db, outlet, actor, data)
    result = OperationView.model_validate(row)
    db.add(
        Journal(
            actor=actor,
            key=data.key,
            outlet=outlet,
            payload=payload,
            result=result.model_dump(mode="json"),
            at=now(),
        )
    )
    record(db, actor, "operations." + data.action, row.id, outlet, data.reason)
    return result
