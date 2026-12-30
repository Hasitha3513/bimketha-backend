from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.db.session import DB

from .models import Account
from .service import authenticate

COOKIE = "__Host-bimketha"


def guard(request: Request) -> None:
    if request.method not in {"GET", "HEAD"} and (
        request.headers.get("origin") != request.app.state.config.browser_origin
        or request.headers.get("x-bimketha-csrf") != "1"
    ):
        raise HTTPException(403)


def current(request: Request, db: DB) -> Account:
    user = authenticate(db, request.cookies.get(COOKIE, ""))
    db.info["actor"] = user.id
    return user


User = Annotated[Account, Depends(current, scope="function")]
