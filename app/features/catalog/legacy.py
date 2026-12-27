"""Same-origin storefront links when FastAPI hosts the API bundle."""

from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from .schemas import Locale, Slug

router = APIRouter(include_in_schema=False)


def destination(
    request: Request, kind: str, slug: str, locale: Locale
) -> RedirectResponse:
    query = {
        k: v
        for k, v in request.query_params.items()
        if k in ("outlet", "sku", "ref", "assist", "utm_source", "utm_campaign")
    }
    if kind:
        query[kind] = slug
    query["locale"] = locale
    return RedirectResponse(
        "/?" + urlencode(query), status_code=307, headers={"Cache-Control": "no-store"}
    )


@router.get("/product/{slug}/")
@router.get("/{locale}/product/{slug}/")
def product(request: Request, slug: Slug, locale: Locale = "en") -> RedirectResponse:
    return destination(request, "product", slug, locale)


@router.get("/category/{slug}/")
@router.get("/{locale}/category/{slug}/")
def category(request: Request, slug: Slug, locale: Locale = "en") -> RedirectResponse:
    return destination(request, "category", slug, locale)


@router.get("/en/")
@router.get("/si/")
@router.get("/ta/")
def home(request: Request) -> RedirectResponse:
    path = request.url.path
    return destination(
        request, "", "", "si" if path == "/si/" else "ta" if path == "/ta/" else "en"
    )


@router.get("/shop/")
@router.get("/{locale}/shop/")
def shop(request: Request, locale: Locale = "en") -> RedirectResponse:
    return destination(request, "shop", "1", locale)


@router.get("/offers/")
@router.get("/{locale}/offers/")
def offers(request: Request, locale: Locale = "en") -> RedirectResponse:
    return destination(request, "offers", "1", locale)


@router.get("/guide/tea/")
@router.get("/{locale}/guide/tea/")
def tea_guide(request: Request, locale: Locale = "en") -> RedirectResponse:
    return destination(request, "guide", "tea", locale)
