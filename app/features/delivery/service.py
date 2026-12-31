from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.finance.service import recognize
from app.features.governance import delivery as policies
from app.features.governance import refunds
from app.features.governance.audit import record
from app.features.governance.boundaries import enforce
from app.features.governance.roles import admin
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import OPERATORS, REVIEWERS, check, lock, now
from app.features.inventory.service import fulfillment_stock, pick_list
from app.features.orders import service as orders
from app.features.orders.schemas import QuoteView
from app.features.partners import rewards
from app.features.payments import service as payments
from app.features.payments.credits import remaining
from app.features.payments.models import Payment

from . import cod, collection, planning
from . import repository as repo
from .models import Option, OptionRevision, Shipment, Step
from .schemas import (
    Configure,
    CustomerRequest,
    DeliveryOption,
    DispatchView,
    Evidence,
    Fulfill,
    Milestone,
    Progress,
    ReturnRequest,
    Tracking,
)


def configure(db: Session, actor: UUID, outlet: str, data: Configure) -> DeliveryOption:
    require(db, actor, outlet, "manager", area="delivery")
    check(
        data.kind in ("zone", "courier") or (data.code != outlet and data.rate == 0),
        422,
    )
    check(
        data.kind in ("zone", "site")
        or (data.capacity is None and data.location is None),
        422,
    )
    check(data.kind != "zone" or (data.location and data.capacity), 422)
    lock(db, "delivery:" + outlet)
    if data.kind in ("zone", "courier") and policies.active(db, outlet):
        check(admin(db, actor, outlet).role == "business_owner", 403)
    payload = data.model_dump(mode="json")
    prior = db.scalar(
        select(OptionRevision).where(
            OptionRevision.actor == actor, OptionRevision.key == data.key
        )
    )
    if prior:
        check(
            Configure.model_validate(prior.payload) == data
            and prior.snapshot["outlet"] == outlet
        )
        return DeliveryOption.model_validate(prior.snapshot)
    row = planning.option(db, outlet, data.kind, data.code)
    if not row:
        check(data.version == 0)
        row = Option(
            id=uuid4(), outlet=outlet, kind=data.kind, code=data.code, version=0
        )
        db.add(row)
    check(row.version == data.version)
    row.capacity = data.capacity
    row.location = data.location
    row.rate = data.rate
    row.name = data.name
    row.enabled = data.enabled
    row.version += 1
    db.flush()
    db.refresh(row)
    record(db, actor, "delivery." + data.kind, row.id, outlet, data.reason)
    result = DeliveryOption.model_validate(row)
    db.add(
        OptionRevision(
            option_id=row.id,
            version=row.version,
            actor=actor,
            key=data.key,
            payload=payload,
            snapshot=result.model_dump(mode="json"),
            at=now(),
        )
    )
    return result


def sites(db: Session, source: str) -> list[DeliveryOption]:
    from app.features.governance.collection import active

    config = active(db, source)
    if config and not config.proposal.rules.cross:
        return []
    links = select(Option.code).where(
        Option.kind == "link", Option.outlet == source, Option.enabled
    )
    query = (
        select(Option)
        .where(
            Option.kind == "site",
            Option.enabled,
            Option.code == source,
            Option.outlet.in_(links),
        )
        .order_by(Option.name)
    )
    return [
        DeliveryOption.model_validate(o)
        for o in db.scalars(query)
        if planning.space(db, o)
        and (
            not config
            or planning.available(db, source, o.outlet, config.proposal.rules.capacity)
        )
    ]


def options(db: Session, actor: UUID, outlet: str) -> list[DeliveryOption]:
    require(db, actor, outlet, *OPERATORS, area="delivery")
    return [
        DeliveryOption.model_validate(o)
        for o in db.scalars(select(Option).where(Option.outlet == outlet))
    ]


def tracking(db: Session, actor: UUID) -> list[Tracking]:
    return [
        Tracking(
            pickup=collection.view(db, s),
            order_id=s.order_id,
            stage=s.stage,
            version=s.version,
            desk=s.desk,
            site=DeliveryOption.model_validate(s.site) if s.site else None,
            tracking=s.tracking,
            events=[Milestone.model_validate(e) for e in repo.history(db, s.order_id)],
        )
        for s in repo.own(db, actor)
    ]


def queue(db: Session, actor: UUID, outlet: str) -> list[DispatchView]:
    grant = require(
        db,
        actor,
        outlet,
        "manager",
        "warehouse",
        "reviewer",
        "cashier",
        "driver",
        area="delivery",
    )
    result = []
    for s, q in repo.queue(db, outlet):
        if grant.role == "driver" and (
            s.driver != actor
            or s.outlet != outlet
            or s.stage not in ("packed", "dispatched", "failed")
        ):
            continue
        if (
            grant.role == "cashier"
            and s.desk != outlet
            and not (s.outlet == outlet and s.collector)
        ):
            continue
        events = [
            Evidence(
                action=e.action,
                at=e.at,
                actor=e.actor,
                version=e.version,
                stage=e.stage,
                reason=e.data["reason"],
                proof=e.data.get("proof"),
                kind=e.data.get("kind"),
                reference=e.data.get("evidence"),
            )
            for e in repo.history(db, s.order_id)
            if s.outlet == outlet or e.outlet == outlet
        ]
        result.append(
            DispatchView(
                pickup=collection.view(db, s),
                driver=s.driver,
                collector=s.collector,
                settlement=s.settlement,
                cod=db.scalar(
                    select(Payment.id).filter_by(order_id=s.order_id, method="cod")
                )
                is not None,
                lots=pick_list(db, outlet, s.order_id) if s.outlet == outlet else [],
                order_id=s.order_id,
                stage=s.stage,
                version=s.version,
                desk=s.desk,
                site=DeliveryOption.model_validate(s.site) if s.site else None,
                courier=DeliveryOption.model_validate(s.courier) if s.courier else None,
                tracking=s.tracking,
                restock=s.restock,
                events=events,
                quote=QuoteView.model_validate(q),
            )
        )
    return result


def advance(
    db: Session, actor: UUID, id: UUID, outlet: str | None, data: ReturnRequest
) -> Progress:
    action = data.action if isinstance(data, Fulfill) else "request"
    lock(db, "delivery-step:" + str(actor) + ":" + str(data.key))
    if outlet:
        if action in ("settle_cod", "post"):
            lock(db, "pos:" + outlet)
        roles = (
            ("manager", "cashier")
            if action == "settle_cod"
            or (action == "post" and isinstance(data, Fulfill) and data.shift)
            else ("driver", *OPERATORS)
            if action in ("deliver", "checkpoint", "fail")
            else REVIEWERS
            if action in ("authorize", "reject", "approve", "post")
            else ("manager", "cashier", "warehouse")
            if action in collection.DESK
            else OPERATORS
        )
        grant = require(db, actor, outlet, *roles, area="delivery")
    payload = (
        collection.payload(data)
        if isinstance(data, Fulfill)
        else data.model_dump(mode="json")
    )
    previous = db.scalar(select(Step).where(Step.actor == actor, Step.key == data.key))
    if previous:
        check(
            previous.order_id == id
            and previous.outlet == outlet
            and previous.action == action
            and (
                previous.data == payload
                if isinstance(data, Fulfill) and data.pickup_code
                else type(data).model_validate(previous.data) == data
            )
        )
        return Progress.model_validate(previous)
    if not outlet:
        orders.detail(db, actor, id)
    else:
        check(
            db.scalar(
                select(Shipment.order_id).where(
                    Shipment.order_id == id,
                    (
                        Shipment.desk
                        if action in collection.DESK
                        else Shipment.pickup_custodian
                        if action in collection.ISSUES
                        else Shipment.outlet
                    )
                    == outlet,
                )
            ),
            404,
        )
    # Serialize with direct refunds, then lock order, fulfillment and original lots.
    payment = payments.fulfillment_payment(db, id)
    row, q = orders.payment_order(db, id)
    s = repo.shipment(db, id)
    check(
        s.version == data.version
        and s.outlet == q.outlet
        and row.state in ("paid", "cod")
    )
    options = QuoteView.model_validate(q).options
    frozen = options.delivery_terms if options else None
    if isinstance(data, Fulfill):
        check(actor != row.owner, 403)
        if frozen:
            if action == "assign" and frozen.courier:
                check(data.courier == frozen.courier)
            if action == "retry":
                check(
                    sum(e.action == "fail" for e in repo.history(db, id))
                    < frozen.attempts
                )
            if action == "unpick" and s.stage == "packed":
                check(grant.role == "manager", 403)
            if s.stage == "cancel_requested":
                check(action in ("authorize", "reject"))
                check(grant.role == "manager", 403)
                if action == "authorize":
                    enforce(db, actor, s.outlet, "cancellation", q.total)

        if action == "assign":
            # Warehouse operators can take unassigned jobs but never override another driver.
            check(
                grant.role == "manager"
                or (s.driver in (None, actor) and data.driver in (None, actor)),
                403,
            )
            driver = data.driver or actor
            check(driver != row.owner, 403)
            active_account(db, driver)
            require(
                db, driver, s.outlet, "driver", "warehouse", "manager", area="delivery"
            )
            s.driver = driver
        if action in ("deliver", "checkpoint", "fail"):
            check(s.driver == actor, 403)
        if action in ("dispatch", "retry") and s.driver:
            active_account(db, s.driver)
            require(
                db,
                s.driver,
                s.outlet,
                "driver",
                "warehouse",
                "manager",
                area="delivery",
            )
        if action in ("inspect", "approve", "post"):
            sealed = (
                data.sealed
                if action == "inspect"
                else next(
                    (
                        e.data.get("sealed", False)
                        for e in reversed(repo.history(db, id))
                        if e.action == "inspect"
                    ),
                    False,
                )
            )
            refunds.check_case(
                db,
                s.outlet,
                "returned",
                restock=bool(data.restock if action == "inspect" else s.restock),
                sealed=sealed,
            )
        if action in ("approve", "post"):
            balance = remaining(db, payment)
        if action == "approve":
            refunds.limit(
                db,
                actor,
                s.outlet,
                balance,
                payment.amount - balance,
            )
        if action == "post":
            check(s.reviewer)
            check(s.reviewer != row.owner, 403)
            assert s.reviewer
            require(db, s.reviewer, s.outlet, *REVIEWERS, area="delivery")
            active_account(db, s.reviewer)
            refunds.limit(
                db,
                s.reviewer,
                s.outlet,
                balance,
                payment.amount - balance,
            )
            refunds.proof(db, actor, s.outlet, id, data.reference)
        if action == "resolve_pickup":
            check(grant.role in ("manager", "business_owner", "super_admin"), 403)
        if action in collection.CUSTOM:
            check(row.state == "paid" or not s.site)
        assert outlet
        if not collection.route(db, actor, s, data, outlet):
            transition(db, actor, s, data)
            if action == "pack" and s.pickup_policy:
                if s.site:
                    s.stage = "packed"
                else:
                    collection.ready(db, s)
        if s.pickup_policy and s.stage != "ready":
            s.pickup_reminder = None
        post = cod.process(db, actor, s, row, q, payment, data)
        if action in ("collect", "deliver"):
            net = remaining(db, payment)
            recognize(db, q.outlet, actor, id, net)
            rewards.deliver(db, q.outlet, row.owner, id, net)
        if post:
            assert s.reviewer is not None
            payments.refund_return(db, payment, actor, s.reviewer, data.reason)
    else:
        check(row.owner == actor, 404)
        if isinstance(data, CustomerRequest) and data.kind == "cancel":
            check(
                frozen
                and frozen.cancellations
                and s.stage in ("queued", "picked", "packed")
            )
            if s.stage == "packed":
                s.stage = "cancel_requested"
            else:
                fulfillment_stock(db, actor, s.outlet, id, "uncollected")
                s.stage = "held"
        else:
            check(s.stage == "delivered")
            if frozen:
                assert isinstance(data, CustomerRequest)
                delivered = next(
                    (e.at for e in repo.history(db, id) if e.action == "deliver"), None
                )
                check(
                    delivered
                    and now() <= delivered + timedelta(days=frozen.return_days)
                )
                check(not frozen.evidence or data.evidence, 422)
            # Serialize a newly opened return with commission withdrawal posting.
            lock(db, "partners:" + s.outlet)
            s.stage = "requested"
    s.version += 1
    db.add(
        Step(
            order_id=id,
            actor=actor,
            key=data.key,
            outlet=outlet,
            action=action,
            data=payload,
            version=s.version,
            stage=s.stage,
            at=now(),
        )
    )
    if (
        s.pickup_policy
        and action in (*collection.CUSTOM, "collect", "uncollected", "pack")
    ) or (
        frozen and frozen.notify and action not in ("settle_cod", "inspect", "approve")
    ):
        orders.delivery_notice(db, id, s.stage, s.version)
    record(db, actor, "delivery." + action, id, outlet or s.outlet, data.reason)
    return Progress.model_validate(s)


def transition(db: Session, actor: UUID, s: Shipment, data: Fulfill) -> None:
    action = data.action
    stage = s.stage

    def stock(operation: str) -> None:
        fulfillment_stock(db, actor, s.outlet, s.order_id, operation)

    match action:
        case "settle_cod":
            check(
                s.stage
                in (
                    "delivered",
                    "requested",
                    "authorized",
                    "held",
                    "inspected",
                    "approved",
                )
            )
        case "uncollected":
            check(stage == "ready" and s.desk)
            stock(action)
            s.stage = "held"
        case "assign":
            check(not s.desk and stage in ("queued", "picked", "packed", "failed"))
            assert data.courier
            s.courier = planning.snapshot(
                db, s.outlet, "courier", data.courier
            ).model_dump(mode="json")
            s.tracking = data.tracking
        case "pick":
            check(stage == "queued")
            stock(action)
            s.stage = "picked"
        case "unpick":
            check(stage in ("picked", "packed", "ready"))
            s.stage = "queued"
        case "pack":
            check(stage == "picked")
            stock(action)
            s.stage = "ready" if s.desk else "packed"
        case "collect":
            check(s.desk and stage == "ready")
            stock(action)
            s.stage = "delivered"
        case "dispatch":
            check(not s.desk and stage == "packed" and s.courier)
            stock(action)
            s.stage = "dispatched"
        case "checkpoint" | "deliver" | "fail":
            check(stage == "dispatched")
            if action == "deliver":
                stock(action)
                s.stage = "delivered"
            elif action == "fail":
                s.stage = "failed"
        case "retry":
            check(stage == "failed")
            stock(action)
            s.stage = "dispatched"
        case "authorize" | "reject":
            if stage == "cancel_requested":
                if action == "authorize":
                    stock("uncollected")
                    s.stage = "held"
                else:
                    s.stage = "packed"
            else:
                check(stage == "requested")
                s.stage = "authorized" if action == "authorize" else "delivered"
        case "receive":
            check(stage in ("authorized", "failed"))
            stock(action)
            s.stage = "held"
        case "inspect":
            check(stage in ("held", "inspected", "approved"))
            s.inspector = actor
            s.reviewer = None
            s.restock = data.restock
            s.stage = "inspected"
        case "approve":
            check(stage == "inspected")
            check(s.inspector != actor, 403)
            s.reviewer = actor
            s.stage = "approved"
        case "post":
            check(stage == "approved" and s.reviewer and s.restock is not None)
            stock("restock" if s.restock else "discard")
            s.stage = "refunded"
