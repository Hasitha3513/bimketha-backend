"""An explicit service boundary for each workspace, separate from form validation."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.features.catalog.models import Product
from app.features.delivery.models import Shipment
from app.features.engagement.models import Entry
from app.features.finance.models import FinanceEvent
from app.features.governance.models import Grant
from app.features.inventory.commands import check
from app.features.inventory.models import Movement
from app.features.orders.models import Order
from app.features.packaging.models import Batch
from app.features.partners.models import Agreement, Proposal
from app.features.payments.models import Payment
from app.features.pos.models import Receipt, Shift
from app.features.warehouse.models import Purchase, Supplier

from .models import WorkItem
from .schemas import Source

# Only operations with a corresponding server object require an existing ID.
OWNERS = {
    "agreement": (
        Agreement,
        "05-003 05-004 05-005 05-006 05-032 06-004 06-005 06-007 10-006 10-007 12-021 12-022 12-031",
    ),
    "partner request": (
        Proposal,
        "05-011 05-013 05-014 05-021 05-022 05-025 05-030 06-006 06-035 06-036 10-002 10-004 10-008 10-012 12-019 12-029 12-032 13-018 13-019 13-022",
    ),
    "receipt": (
        Receipt,
        "07-009 07-012 07-013 07-014 07-016 07-017 07-019 07-025 07-027 12-038",
    ),
    "shift": (Shift, "07-004 07-023"),
    "shipment": (
        Shipment,
        "06-027 06-028 07-028 09-013 11-002 11-005 11-006 11-008 11-009 11-010",
    ),
    "order": (Order, "06-026 12-010 12-023"),
    "payment": (Payment, "12-012"),
    "purchase": (Purchase, "06-016 06-017 08-003 08-006 09-018"),
    "movement": (Movement, "06-020 06-021 06-022 09-015"),
    "batch": (
        Batch,
        "08-004 08-005 08-011 08-014 08-015 08-016 08-017 08-020 08-021 08-022 08-023 08-024 08-025 08-026 09-010",
    ),
    "product": (Product, "06-013 08-002 08-009 10-003 12-007"),
    "staff grant": (Grant, "12-005 15-006"),
    "finance event": (FinanceEvent, "13-007 13-009"),
    "content": (Entry, "12-044 14-010 14-011 14-013 15-003"),
    "work item": (WorkItem, "06-010 06-044 12-047 12-048"),
}
REFERENCES = {
    code: name for name, (_, codes) in OWNERS.items() for code in codes.split()
}
DESKS = {
    "partners": "05 06-002 06-003 06-004 06-005 06-006 06-007 06-012 06-015 06-035 06-036 06-037 07-008 07-009 10 12-019 12-020 12-021 12-022 12-023 12-024 12-025 12-026 12-027 12-028 12-029 12-030 12-031 12-032 12-033 13-018 13-019 13-022",
    "supply": "08 09 06-016 06-017 06-018 06-019 06-020 06-021 06-022 07-024 12-039 12-040",
    "pos": "07 06-023 06-024 06-025 12-035 12-036 12-037 12-038",
    "delivery": "11 06-027 06-028 07-028 09-013 12-041",
    "catalog": "06-011 06-013 07-005 10-003 12-007 12-008",
    "orders": "06-026 12-010",
    "finance": "13 06-032 06-033 06-034 12-011 12-012 12-013",
    "staff": "12-005 12-006 15-006 15-007",
    "content": "14 05-034 05-035 12-044 12-046 15-003",
    "people": "06-009 06-010 06-044 12-047 12-048",
    "support": "15-001 15-002 05-036 06-043",
}
TOOLS = {c: desk for desk, codes in DESKS.items() for c in codes.split()}


def desk(code: str) -> str:
    return TOOLS.get(code, TOOLS.get(code[:2], "review"))


def reference(db: Session, outlet: str, code: str, id: UUID) -> Source:
    name = REFERENCES[code[3:]]
    model = OWNERS[name][0]
    row = db.get(model, id)
    if not row or getattr(row, "outlet", None) != outlet:
        raise HTTPException(404)
    if isinstance(row, WorkItem):
        check(
            row.kind
            in {
                "06-010": {"shift", "leave"},
                "06-044": {"document"},
                "12-047": {"employee", "payroll"},
                "12-048": {"document"},
            }[code[3:]],
            422,
        )
    if isinstance(row, Proposal):
        kinds = {
            "05-011": "assist",
            "05-013": "lead",
            "05-014": "follow",
            "05-021": "withdraw",
            "05-022": "statement",
            "05-025": "bonus",
            "05-030": "sample",
            "06-006": "apply",
            "06-035": "statement",
            "06-036": "settle",
            "10-002": "apply",
            "10-004": "commit",
            "10-008": "commit",
            "10-012": "payment",
            "12-019": "apply",
            "12-029": "apply",
            "12-032": "settle",
            "13-018": "withdraw",
            "13-019": "settle",
            "13-022": "dispute",
        }
        check(row.kind == kinds[code[3:]], 422)
    version = "/".join(
        str(getattr(row, k, ""))
        for k in ("version", "state", "stage", "active", "revoked", "expires")
    )
    return Source(id=str(id), label=name + " · " + str(id), fields={}, version=version)


def verify_effect(db: Session, outlet: str, code: str, id: UUID, record: UUID) -> str:
    short = code[3:]
    models = {
        "07-003": Shift,
        "07-021": Shift,
        "07-022": Shift,
        "08-013": Batch,
        "09-002": Supplier,
        "09-006": Purchase,
        "09-007": Purchase,
        "09-008": Purchase,
    }
    model = models.get(short, WorkItem)
    row = db.get(model, id)
    check(row and getattr(row, "outlet", None) == outlet)
    if isinstance(row, WorkItem):
        kinds = {
            "05-031": "quote",
            "10-005": "quote",
            "06-009": "employee",
            "13-004": "journal",
            "13-005": "allocation",
            "13-006": "allocation",
            "13-008": "allocation",
            "13-010": "asset",
            "13-012": "budget",
            "14-012": "lesson",
            "14-014": "quiz",
            "15-002": "ticket",
        }
        check(
            row.kind == kinds[short]
            and (row.origin == record if short != "15-002" else row.state == "resolved")
        )
    return str(model.__tablename__)


REVERSALS = {
    "05-031": "Void draft quote",
    "10-005": "Void draft quote",
    "06-009": "Withdraw unhired application",
    "07-003": "Close unused shift",
    "07-021": "Offset open drawer movement",
    "07-022": "Final · closed shifts cannot be reopened",
    "08-013": "Cancel untouched pack reservation",
    "09-002": "Final · preserve supplier identity",
    "09-006": "Cancel unreceived purchase",
    "09-007": "Reject uninspected receipt for supplier return",
    "09-008": "Return whole unused lot",
    "13-004": "Cancel or offset journal",
    "13-005": "Release or offset allocation",
    "13-006": "Release or offset allocation",
    "13-008": "Release or offset allocation",
    "13-010": "Cancel or offset asset",
    "13-012": "Retire budget",
    "14-012": "Void draft lesson",
    "14-014": "Void draft quiz",
    "15-002": "Reopen ticket",
}
