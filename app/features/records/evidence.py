"""Current, outlet-bound evidence. A lookup never grants a business permission."""

import re
from datetime import date
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.customers.models import Interests
from app.features.governance.boundaries import on_duty
from app.features.governance.models import Grant
from app.features.governance.roles import effective
from app.features.identity.models import Account
from app.features.inventory.commands import check, lock, now, today
from app.features.pos.models import Register, Shift

from .assistance import snapshot
from .models import WorkspaceRecord
from .schemas import Source

LIVE = {"05-012": "Customer account ID", "07-001": "Open shift ID"}
# Keep the comparison input independent where it must be checked against the source.
RESTRICTED = {
    "05-020": ("Verified payee", "Bank", "Branch", "Account number"),
    "06-002": ("Registry reference", "Business name"),
    "06-003": ("NIC", "Business registration", "Document check"),
    "07-006": ("Membership ID", "Mobile number", "QR code"),
    "07-010": ("Permitted discount",),
    "07-020": (
        "Request",
        "Amount",
        "Requesting cashier",
        "Approving manager",
        "Approval",
    ),
    "12-006": ("Reference", "Reviewed reference"),
    "14-006": ("Audience", "Channel", "Audience size", "Consenting recipients"),
}
# Values supplied by the new inspection must remain independent of the copy.
DOCUMENTS = {
    "05-029": (),
    "05-034": ("Finished lessons",),
    "05-035": ("Exam score",),
    "06-008": (),
    "06-039": ("Compliant elements",),
    "06-042": (),
    "08-034": ("Unchecked batch events",),
    "09-003": (),
    "09-004": (),
    "12-014": (),
    "12-030": ("Outlets",),
    "12-034": ("Inspection score", "Findings"),
    "12-041": (),
    "12-045": (),
    "12-051": ("Resource",),
    "14-007": (),
    "14-008": ("Encoded agent",),
    "14-015": (),
    "15-009": ("Version",),
    "15-010": ("Provided placeholder",),
}
EXPIRY = {
    "06-042": "Certificate expiry",
    "09-003": "Expiry date",
    "12-045": "License end",
    "14-007": "Usage rights end",
    "14-015": "Expiry",
}
OPTIONS = {"Evidence ID", "Issuer", "Edition", "Effective", "Expires"}
MASKED = {"Account number", "Mobile number", "QR code", "NIC"}


def kind(short: str) -> str | None:
    if short in LIVE:
        return LIVE[short]
    if short in RESTRICTED:
        return "Restricted reference"
    if short in DOCUMENTS:
        return "Document"
    return None


def reject_personal_numbers(short: str, fields: dict[str, str]) -> None:
    if short not in RESTRICTED:
        return
    for k in MASKED:
        check(len(re.findall(r"\d", fields.get(k, ""))) <= 4, 422)


def aliases(short: str, fields: dict[str, str]) -> None:
    if short not in RESTRICTED:
        return
    for k in MASKED:
        if fields.get(k):
            check(
                re.fullmatch(r"REF-[A-Za-z][A-Za-z_-]{1,32}[0-9]{0,4}", fields[k]), 422
            )


def register(short: str, options: dict[str, str], fields: dict[str, str]) -> None:
    check(short in DOCUMENTS or short in RESTRICTED, 422)
    check(OPTIONS == options.keys(), 422)
    check(re.fullmatch(r"[A-Z][A-Z0-9_-]{2,47}", options["Evidence ID"]), 422)
    check(re.fullmatch(r"[1-9][0-9]{0,7}", options["Edition"]), 422)
    try:
        first, last = (date.fromisoformat(options[k]) for k in ("Effective", "Expires"))
        check(
            first.isoformat() == options["Effective"]
            and last.isoformat() == options["Expires"],
            422,
        )
        check(first <= today() <= last, 422)
        if short in EXPIRY:
            check(last <= date.fromisoformat(fields.get(EXPIRY[short], "")), 422)
    except ValueError:
        check(False, 422)
    aliases(short, fields)
    if short in RESTRICTED:
        check(
            not any(
                re.search(r"\d{6}|@|https?://", s)
                for s in [*fields.values(), options["Issuer"], options["Evidence ID"]]
            ),
            422,
        )


def latest(
    db: Session, outlet: str, code: str, reference: str | None
) -> dict[str, WorkspaceRecord]:
    q = (
        select(WorkspaceRecord)
        .filter_by(outlet=outlet, code=code)
        .where(
            WorkspaceRecord.options["Evidence ID"].astext.is_not(None),
            (WorkspaceRecord.state == "approved")
            | (WorkspaceRecord.archived_from == "approved"),
        )
    )
    if reference is not None:
        q = q.where(WorkspaceRecord.options["Evidence ID"].astext == reference)
    rows: dict[str, WorkspaceRecord] = {}
    for row in db.scalars(q):
        ref = row.options["Evidence ID"]
        if ref not in rows or int(row.options["Edition"]) > int(
            rows[ref].options["Edition"]
        ):
            rows[ref] = row
    return rows


def authority(
    db: Session, outlet: str, actor: UUID, roles: tuple[str, ...]
) -> str | None:
    grant = db.scalar(
        select(Grant)
        .join(Account, Account.id == Grant.account)
        .where(
            Grant.account == actor,
            Grant.outlet == outlet,
            ~Grant.revoked,
            Grant.expires > now(),
            Account.active,
        )
        .with_for_update()
    )
    if (
        not grant
        or not on_duty(grant)
        or not effective(db, grant, "pos" if "cashier" in roles else "records", roles)
    ):
        return None
    return sha256(
        f"{grant.id}/{grant.role}/{grant.expires.isoformat()}".encode()
    ).hexdigest()


def approve(db: Session, row: WorkspaceRecord, reviewer: UUID) -> None:
    o = row.options
    register(row.code[3:], o, row.fields)
    ref = o["Evidence ID"]
    previous = latest(db, row.outlet, row.code, ref).get(ref)
    check(
        int(o["Edition"]) == (int(previous.options["Edition"]) + 1 if previous else 1)
    )
    if previous and row.code[3:] in RESTRICTED:
        check(previous.maker == row.maker, 403)
    maker = authority(db, row.outlet, row.maker, ("manager",))
    verifier = authority(db, row.outlet, reviewer, ("manager", "reviewer"))
    check(maker and verifier, 403)
    row.assessment = {**row.assessment, "authority": [maker, verifier]}


def live(db: Session, outlet: str, code: str, ref: str) -> list[Source]:
    try:
        uid = UUID(ref)
    except ValueError:
        return []
    if code == "UX-05-012":
        pref = db.scalar(
            select(Interests)
            .join(Account, Account.id == Interests.owner)
            .where(
                Interests.outlet == outlet,
                Interests.owner == uid,
                Interests.offers,
                Account.active,
            )
            .with_for_update()
        )
        if not pref:
            return []
        return [
            snapshot(
                code,
                outlet,
                uid,
                "Offer preference only · " + str(uid),
                pref.version,
                Customer=uid,
                Consent="Opted in",
            )
        ]
    lock(db, "pos:" + outlet)
    shift = db.scalar(
        select(Shift).where(
            Shift.id == uid,
            Shift.outlet == outlet,
            Shift.closed.is_(None),
            Shift.day == today(),
        )
    )
    if not shift:
        return []
    grant = authority(db, outlet, shift.cashier, ("manager", "cashier"))
    versions = list(
        db.execute(
            select(Register.device, Register.version)
            .where(
                Register.outlet == outlet,
                Register.device.in_(["", shift.device]),
                Register.active,
            )
            .order_by(Register.device)
        )
    )
    if not grant or len(versions) != 2:
        return []
    return [
        snapshot(
            code,
            outlet,
            uid,
            "Open register · " + shift.device,
            (grant, versions, shift.version),
            **{
                "Terminal": shift.device,
                "Operator alias": shift.cashier,
                "Cashier session": "Active",
            },
        )
    ]


def choices(
    db: Session, outlet: str, code: str, actor: UUID, reference: str | None = None
) -> list[Source]:
    short = code[3:]
    check(kind(short) and (reference or short in DOCUMENTS), 422)
    if short in LIVE:
        return live(db, outlet, code, reference or "")
    result = []
    for ref, row in sorted(latest(db, outlet, code, reference).items()):
        o = row.options
        if short in RESTRICTED and row.maker != actor:
            continue
        if (
            row.state != "approved"
            or row.source
            or not row.reviewer
            or row.maker == row.reviewer
        ):
            continue
        if (
            not date.fromisoformat(o["Effective"])
            <= today()
            <= date.fromisoformat(o["Expires"])
        ):
            continue
        grants = [
            authority(db, outlet, row.maker, ("manager",)),
            authority(db, outlet, row.reviewer, ("manager", "reviewer")),
        ]
        if not all(grants) or row.assessment.get("authority") != grants:
            continue
        fields = (
            {k: row.fields[k] for k in RESTRICTED[short]}
            if short in RESTRICTED
            else {k: v for k, v in row.fields.items() if k not in DOCUMENTS[short]}
        )
        label = f"{ref} · {o['Issuer']} · v{o['Edition']} · {o['Effective']} – {o['Expires']}"
        result.append(
            snapshot(
                code,
                outlet,
                ref,
                label,
                (row.id, row.version, grants),
                **dict(sorted(fields.items())),
            )
        )
    return result


def verify(
    db: Session,
    outlet: str,
    code: str,
    actor: UUID,
    source: Source,
    fields: dict[str, str],
) -> None:
    aliases(code[3:], fields)
    check(source in choices(db, outlet, code, actor, source.id))
