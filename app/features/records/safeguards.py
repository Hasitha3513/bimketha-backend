"""Source checks for consent, identity, recovery and data repair."""

from decimal import Decimal
from time import monotonic_ns
from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.features.engagement.models import Entry
from app.features.governance.models import Audit
from app.features.identity.access import confirm_fulfilment
from app.features.identity.models import BrowserSession
from app.features.identity.service import active_account
from app.features.inventory.commands import check
from app.features.operations import recovery, repository, service
from app.features.operations.models import Journal
from app.features.operations.schemas import MergeLead, Preferences

from . import operations
from . import repository as repo
from .models import WorkspaceRecord


def restore(db: Session, r: WorkspaceRecord, key: UUID) -> dict[str, str]:
    """Round-trip a real saved preferences checkpoint in a session-local table."""
    start = monotonic_ns()
    source = db.get(Journal, (r.maker, key))
    check(
        source
        and source.outlet == r.outlet
        and source.result["kind"] == "settings"
        and source.payload["action"] == "settings"
    )
    assert source
    expected = Preferences.model_validate(source.payload["values"])
    db.execute(
        text(
            "CREATE TEMP TABLE drill_settings(locale text not null, compact boolean not null) ON COMMIT DROP"
        )
    )
    db.execute(
        text("""INSERT INTO pg_temp.drill_settings
        SELECT result #>> '{details,values,locale}',(result #>> '{details,values,compact}')::boolean
        FROM operation_journal WHERE actor=:actor AND key=:key AND outlet=:outlet"""),
        {"actor": r.maker, "key": key, "outlet": r.outlet},
    )
    restored = (
        db.execute(text("SELECT locale,compact FROM pg_temp.drill_settings"))
        .mappings()
        .one()
    )
    check(dict(restored) == expected.model_dump())
    db.execute(text("DROP TABLE pg_temp.drill_settings"))
    return {
        "checkpoint": str(key),
        "duration_ns": str(monotonic_ns() - start),
        "rows": "1",
        "scope": "Operator settings",
    }


def execute(db: Session, r: WorkspaceRecord, reason: str) -> tuple[UUID, str]:
    code, o, f = r.code[3:], r.options, r.fields
    details: dict[str, str] = {}
    if code == "07-007":
        member = UUID(o["Member ID"])
        active_account(db, member)
        consent = db.scalar(
            select(Entry)
            .filter_by(outlet=r.outlet, kind="consent", owner=member, slot=str(member))
            .with_for_update()
        )
        check(
            consent
            and consent.state == "enabled"
            and consent.version == int(o["Consent version"])
            and f["Reference"] == str(consent.id)
        )
        assert consent
        kind, ref = "membership_consent", f"{consent.id}/{consent.version}"
        details = {"member": str(member), "version": str(consent.version)}
    elif code == "15-004":
        assert r.reviewer
        case = confirm_fulfilment(
            db,
            r.outlet,
            UUID(o["Privacy case ID"]),
            f["Reference"],
            r.maker,
            r.reviewer,
            reason,
        )
        kind, ref = "privacy_fulfilment", str(case.id)
        details = {"evidence": o["Fulfilment evidence"], "request": case.kind}
    elif code == "15-011":
        target = UUID(o["Revoked session ID"])
        check(
            db.scalar(
                select(Audit.id).filter_by(
                    actor=r.maker, target=target, action="session.revoked"
                )
            )
            and not db.scalar(select(BrowserSession.id).filter_by(id=target))
        )
        kind, ref = "revocation_check", str(target)
    elif code == "12-056":
        result = service.command(
            db,
            r.outlet,
            r.maker,
            MergeLead(
                action="merge",
                key=uuid4(),
                reason=reason,
                target=UUID(o["Duplicate ID"]),
                version=int(o["Duplicate version"]),
                into=UUID(o["Original ID"]),
                into_version=int(o["Original version"]),
            ),
        )
        issues = recovery.issues(db, repository.cases(db, r.outlet, r.maker))
        check(
            result.state == "merged"
            and str(result.id) == f["Record"]
            and "Duplicate lead" not in issues.values()
        )
        return result.id, "Duplicate merged and rechecked"
    elif code == "15-013":
        kind, ref = "restore_drill", str(r.id)
        check(f["Backup"] == o["Checkpoint ID"])
        details = restore(db, r, UUID(o["Checkpoint ID"]))
    else:
        previous = repo.item(db, r.outlet, UUID(o["Drill ID"]))
        check(
            previous.kind == "restore_drill"
            and previous.maker == r.maker
            and previous.state == "verified"
        )
        kind, ref = "recovery_check", str(previous.id)
        details = restore(db, r, UUID(previous.details["checkpoint"]))
        limit = Decimal(f["Recovery target"]) * 60_000_000_000
        check(
            details["rows"] == previous.details["rows"]
            and max(int(details["duration_ns"]), int(previous.details["duration_ns"]))
            <= limit
        )
    item = operations.create(
        db, r.outlet, r.maker, kind, ref, details, state="verified", origin=r.id
    )
    item.reviewer = r.reviewer
    return item.id, kind + " · verified"
