"""Server-side CSV preview, independent review and atomic creation of new drafts."""

import csv
from io import StringIO
from uuid import UUID, uuid4

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now

from . import repository as repo
from . import service
from .import_schemas import (
    ImportBatch,
    ImportCommand,
    ImportDesk,
    ImportDraft,
    ImportFile,
    ImportPreview,
    ImportRow,
    ImportStep,
)
from .models import CatalogImportEvent as Event
from .schemas import Slug

COLUMNS = [
    "slug",
    "category",
    "sku",
    "size",
    "unit",
    "price",
    "media",
    "name_en",
    "name_si",
    "name_ta",
    "description_en",
    "description_si",
    "description_ta",
]
STAFF = ("manager", "reviewer")
SLUG = TypeAdapter(Slug)


def parse(source: ImportFile) -> ImportPreview:
    reader = csv.reader(
        StringIO(source.csv_text.removeprefix("\ufeff"), newline=""), strict=True
    )
    result = ImportPreview(rows=[], errors=[])
    slugs: set[str] = set()
    skus: set[str] = set()
    try:
        if next(reader, None) != COLUMNS:
            result.errors.append("Use the exact CSV header")
            return result
        for i, values in enumerate(reader, 1):
            if i > 100:
                result.errors.append("At most 100 products per file")
                break
            line = reader.line_num
            if len(values) != len(COLUMNS):
                result.errors.append(f"Line {line}: expected {len(COLUMNS)} columns")
                continue
            data = dict(zip(COLUMNS, values, strict=True))
            try:
                slug = SLUG.validate_python(data["slug"])
                draft = ImportDraft.model_validate(
                    {
                        "version": 0,
                        "reason": "CSV import",
                        "category": data["category"],
                        "media": [data["media"]],
                        "name": {l: data["name_" + l] for l in ("en", "si", "ta")},
                        "description": {
                            l: data["description_" + l] for l in ("en", "si", "ta")
                        },
                        "packs": [
                            {k: data[k] for k in ("sku", "size", "unit", "price")}
                        ],
                    }
                )
            except ValidationError as exc:
                for error in exc.errors()[:4]:
                    field = ".".join(map(str, error["loc"])) or "slug"
                    result.errors.append(f"Line {line}: invalid {field}")
                continue
            sku = draft.packs[0].sku
            if slug in slugs or sku in skus:
                result.errors.append(f"Line {line}: duplicate slug or SKU")
            slugs.add(slug)
            skus.add(sku)
            result.rows.append(
                ImportRow(line=line, slug=slug, draft=draft, category_version=0)
            )
    except csv.Error:
        result.errors.append(f"Line {reader.line_num}: malformed CSV")
    if not result.rows and not result.errors:
        result.errors.append("At least one product is required")
    return result


def preview(db: Session, outlet: str, source: ImportFile) -> ImportPreview:
    result = parse(source)
    existing = repo.existing_skus(
        db, outlet, {r.draft.packs[0].sku for r in result.rows}
    )
    products, categories = repo.import_sources(
        db,
        outlet,
        {r.slug for r in result.rows},
        {r.draft.category for r in result.rows},
    )
    for row in result.rows:
        if row.draft.category not in categories:
            result.errors.append(f"Line {row.line}: unknown category")
        else:
            row.category_version = categories[row.draft.category]
        if row.slug in products or row.draft.packs[0].sku in existing:
            result.errors.append(f"Line {row.line}: existing slug or SKU")
    return result


def desk(db: Session, actor: UUID, outlet: str, page: int) -> ImportDesk:
    grant = require(db, actor, outlet, *STAFF, area="catalog")
    return ImportDesk(
        actor=actor,
        role=grant.role,
        columns=COLUMNS,
        batches=[
            ImportStep.model_validate(r) for r in repo.import_batches(db, outlet, page)
        ],
    )


def detail(
    db: Session, outlet: str, batch: UUID, version: int | None = None
) -> ImportBatch:
    rows = repo.import_steps(db, outlet, batch)[:version]
    check(rows, 404)
    return ImportBatch(
        history=[ImportStep.model_validate(r) for r in rows],
        rows=rows[0].payload["rows"],
        drafts=rows[-1].payload.get("drafts", []),
    )


def verify(db: Session, row: Event, *roles: str) -> None:
    active_account(db, row.actor)
    check(
        require(db, row.actor, row.outlet, *roles, area="catalog").id == row.grant_id,
        403,
    )


def command(db: Session, actor: UUID, outlet: str, data: ImportCommand) -> ImportBatch:
    lock(db, f"catalog-import:{actor}:{data.key}")
    repo.lock(db, outlet, "@imports")
    roles = STAFF if data.action in ("approve", "reject") else ("manager",)
    grant = require(db, actor, outlet, *roles, area="catalog")
    old = db.scalar(select(Event).where(Event.actor == actor, Event.key == data.key))
    if old:
        check(
            old.outlet == outlet
            and old.payload["request"] == data.model_dump(mode="json")
        )
        return detail(db, outlet, old.batch, old.version)
    batch = data.batch or uuid4()
    event = Event(
        id=uuid4(),
        actor=actor,
        outlet=outlet,
        grant_id=grant.id,
        batch=batch,
        key=data.key,
        version=data.version + 1,
        reason=data.reason,
        action=data.action,
        at=now(),
        payload={"request": data.model_dump(mode="json")},
    )
    if data.source:
        trial = preview(db, outlet, data.source)
        check(not trial.errors, 422)
        event.payload["rows"] = trial.model_dump(mode="json")["rows"]
    else:
        steps = repo.import_steps(db, outlet, batch)
        check(steps, 404)
        maker, last = steps[0], steps[-1]
        check(data.version == last.version)
        if data.action == "withdraw":
            check(last.action in ("submit", "approve"))
        elif data.action in ("approve", "reject"):
            check(last.action == "submit")
            check(maker.actor != actor, 403)
            if data.action == "approve":
                verify(db, maker, "manager")
        else:
            check(last.action == "approve")
            check(last.actor != actor, 403)
            verify(db, maker, "manager")
            verify(db, last, *STAFF)
            repo.lock(db, outlet, "@product-writes")
            for category in sorted(
                {r["draft"]["category"] for r in maker.payload["rows"]}
            ):
                repo.lock(db, outlet, category)
            trial = preview(
                db,
                outlet,
                ImportFile.model_validate(maker.payload["request"]["source"]),
            )
            check(
                not trial.errors
                and trial.model_dump(mode="json")["rows"] == maker.payload["rows"]
            )
            drafts = [
                service.save(db, actor, outlet, row.slug, row.draft).model_dump(
                    mode="json"
                )
                for row in trial.rows
            ]
            db.flush()
            packs = repo.packs(db, [UUID(d["draft"]) for d in drafts])
            for row, d in zip(trial.rows, drafts, strict=True):
                saved = packs.get(UUID(d["draft"]), [])
                check(
                    len(saved) == 1
                    and saved[0].sku == row.draft.packs[0].sku
                    and saved[0].price == row.draft.packs[0].price
                    and d["published"] is None
                )
            event.payload["drafts"] = drafts
    db.add(event)
    record(db, actor, "catalog.import." + data.action, event.id, outlet, data.reason)
    db.flush()
    return detail(db, outlet, batch)
