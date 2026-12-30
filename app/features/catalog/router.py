from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.governance.service import require
from app.features.identity.dependencies import User

from . import assets, imports, repository, service
from .import_schemas import (
    ImportBatch,
    ImportCommand,
    ImportDesk,
    ImportFile,
    ImportPreview,
)
from .models import Asset
from .schemas import (
    AssetRef,
    AssetUpload,
    CatalogAlias,
    CategoryEdit,
    CategoryState,
    CategoryView,
    Change,
    DraftSnapshot,
    EditView,
    Locale,
    Page,
    ProductDraft,
    ProductView,
    Shelf,
    Slug,
    State,
)

router = APIRouter(tags=["catalog"])
admin = APIRouter(prefix="/outlets/{outlet}/catalog")


@admin.get("/categories")
def category_list(db: DB, user: User, outlet: Key) -> list[CategoryState]:
    return service.category_list(db, user.id, outlet)


@admin.post("/categories/{slug}")
def edit_category(
    db: DB, user: User, outlet: Key, slug: Slug, data: CategoryEdit
) -> CategoryState:
    return service.category_edit(db, user.id, outlet, slug, data)


@admin.post("/products/{slug}")
def save_product(
    db: DB, user: User, outlet: Key, slug: Slug, data: ProductDraft
) -> State:
    return service.save(db, user.id, outlet, slug, data)


@admin.get("/products/{slug}")
def edit_product(db: DB, user: User, outlet: Key, slug: Slug) -> EditView:
    return service.edit_view(db, user.id, outlet, slug)


@admin.post("/products/{slug}/{action}")
def publish_product(
    db: DB,
    user: User,
    outlet: Key,
    slug: Slug,
    action: Literal["publish", "unpublish"],
    data: Change,
) -> State:
    return service.release(db, user.id, outlet, slug, data, action == "publish")


@admin.get("/imports")
def import_desk(
    db: DB, user: User, outlet: Key, page: int = Query(0, ge=0, le=1000000)
) -> ImportDesk:
    return imports.desk(db, user.id, outlet, page)


@admin.get("/imports/{batch}")
def import_detail(db: DB, user: User, outlet: Key, batch: UUID) -> ImportBatch:
    require(db, user.id, outlet, *imports.STAFF, area="catalog")
    return imports.detail(db, outlet, batch)


@admin.post("/imports/preview")
def preview_import(db: DB, user: User, outlet: Key, data: ImportFile) -> ImportPreview:
    require(db, user.id, outlet, "manager", area="catalog")
    return imports.preview(db, outlet, data)


@admin.post("/imports")
def catalog_import(db: DB, user: User, outlet: Key, data: ImportCommand) -> ImportBatch:
    return imports.command(db, user.id, outlet, data)


@router.get("/categories")
def categories(db: DB, outlet: Key, locale: Locale = "en") -> list[CategoryView]:
    return service.categories(db, outlet, locale)


@router.get("/products")
def products(
    db: DB,
    outlet: Key,
    locale: Locale = "en",
    category: Slug | None = None,
    q: Annotated[str, Query(max_length=120, pattern=r"^[^\x00]*$")] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    cursor: Slug | None = None,
) -> Page:
    return service.listing(db, outlet, locale, limit, category, q, cursor)


@router.get("/products/{slug}")
def detail(db: DB, outlet: Key, slug: Slug, locale: Locale = "en") -> ProductView:
    page = service.listing(
        db, outlet, locale, 1, slug=repository.resolve(db, outlet, slug)
    )
    if not page.items:
        raise HTTPException(404)
    return page.items[0]


@router.get("/shelf")
def saved_prices(db: DB, outlet: Key, cursor: str | None = None) -> Shelf:
    return service.shelf(db, outlet, cursor)


@admin.get("/products")
def product_index(db: DB, user: User, outlet: Key) -> list[State]:
    return service.product_states(db, user.id, outlet)


@admin.get("/products/{slug}/history")
def revisions(db: DB, user: User, outlet: Key, slug: Slug) -> list[DraftSnapshot]:
    return service.history(db, user.id, outlet, slug)


@admin.post("/aliases/{slug}")
def link_product(
    db: DB, user: User, outlet: Key, slug: Slug, data: CatalogAlias
) -> State:
    return service.alias(db, user.id, outlet, slug, data)


@admin.post("/assets")
def upload(db: DB, user: User, outlet: Key, data: AssetUpload) -> AssetRef:
    return assets.store(db, user.id, outlet, data)


def image(db: DB, outlet: Key, asset_id: UUID, preview: bool) -> Response:
    row = db.get(Asset, asset_id)
    if not row or row.outlet != outlet:
        raise HTTPException(404)
    if not preview:
        from app.features.engagement.publishing import references

        path = assets.reference(row)
        if not repository.live_asset(db, outlet, path) and not references(
            db, outlet, path
        ):
            raise HTTPException(404)
    return Response(
        row.content,
        media_type="image/webp",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@admin.get("/assets/{asset_id}", response_class=Response)
def preview_asset(db: DB, user: User, outlet: Key, asset_id: UUID) -> Response:
    require(db, user.id, outlet, "editor", "manager", "reviewer", area="catalog")
    return image(db, outlet, asset_id, True)


@router.get("/assets/{outlet}/{asset_id}", response_class=Response)
def public_asset(db: DB, outlet: Key, asset_id: UUID) -> Response:
    return image(db, outlet, asset_id, False)


@router.get("/offers")
def offers(
    db: DB,
    outlet: Key,
    locale: Locale = "en",
    category: Slug | None = None,
    q: Annotated[str, Query(max_length=120, pattern=r"^[^\x00]*$")] = "",
    cursor: Slug | None = None,
) -> Page:
    return service.offers(db, outlet, locale, category, q, cursor)


router.include_router(admin)
