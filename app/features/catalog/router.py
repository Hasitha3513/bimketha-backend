from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User

from . import service
from .schemas import (
    CategoryEdit,
    CategoryState,
    CategoryView,
    Change,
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


router.include_router(admin)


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
    page = service.listing(db, outlet, locale, 1, slug=slug)
    if not page.items:
        raise HTTPException(404)
    return page.items[0]


@router.get("/shelf")
def saved_prices(db: DB, outlet: Key, cursor: str | None = None) -> Shelf:
    return service.shelf(db, outlet, cursor)
