from fastapi import APIRouter, Request, Response

from app.db.session import DB
from app.features.governance.service import memberships

from . import service
from .dependencies import COOKIE, User
from .schemas import Edit, Profile, Start, Verify

router = APIRouter(prefix="/auth", tags=["identity"])


@router.post("/challenge", status_code=202)
def challenge(data: Start, request: Request, db: DB) -> None:
    service.issue(db, request.app.state.config, data)


@router.post("/verify")
def verify(data: Verify, response: Response, db: DB) -> Profile:
    user, token = service.verify(db, data)
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(service.TTL.total_seconds()),
        secure=True,
        httponly=True,
        samesite="strict",
    )
    return profile(db, user)


@router.get("/me")
def profile(db: DB, user: User) -> Profile:
    return Profile(
        id=user.id,
        name=user.name,
        email=user.email,
        version=user.version,
        memberships=memberships(db, user.id),
    )


@router.patch("/me")
def update(data: Edit, db: DB, user: User) -> Profile:
    service.edit(db, user, data)
    return profile(db, user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DB, user: User) -> None:
    service.logout(db, user, request.cookies[COOKIE])
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
