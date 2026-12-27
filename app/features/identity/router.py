from uuid import UUID

from fastapi import APIRouter, Request, Response

from app.core.errors import error
from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.governance.service import memberships

from . import access, service
from .dependencies import COOKIE, User
from .schemas import (
    CaseStart,
    Contact,
    Device,
    Edit,
    IdentityCaseView,
    IdentityDecision,
    LinkStart,
    LinkVerify,
    Profile,
    Start,
    Verify,
)

router = APIRouter(prefix="/auth", tags=["identity"])


@router.post("/challenge", status_code=202)
def challenge(data: Start, request: Request, db: DB) -> None:
    service.issue(db, request.app.state.config, data)


@router.post("/verify")
def verify(data: Verify, response: Response, db: DB, request: Request) -> Profile:
    agent = request.headers.get("user-agent", "")
    device = next(
        (
            label
            for key, label in [
                ("Edg/", "Edge"),
                ("Firefox/", "Firefox"),
                ("Chrome/", "Chrome"),
                ("Safari/", "Safari"),
            ]
            if key in agent
        ),
        "Browser",
    )
    user, token = service.verify(db, data, device)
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


@router.get("/sessions")
def sessions(request: Request, db: DB, user: User) -> list[Device]:
    return access.devices(db, user, request.cookies[COOKIE])


@router.delete("/sessions/{session_id}", status_code=204)
def revoke(session_id: UUID, request: Request, db: DB, user: User) -> None:
    access.revoke(db, user, session_id, request.cookies[COOKIE])


@router.get("/links")
def links(db: DB, user: User) -> list[Contact]:
    return access.contacts(db, user)


@router.post("/links/challenge", status_code=202)
def start_link(data: LinkStart, request: Request, db: DB, user: User) -> None:
    access.begin(db, user, request.app.state.config, data.destination)


@router.post("/links/verify", status_code=204)
def verify_link(data: LinkVerify, request: Request, db: DB, user: User) -> Response:
    # Return an error response so failed-attempt counters commit.
    if not access.confirm(db, user, data.code):
        return error(request, 401)
    return Response(status_code=204)


@router.delete("/links/{target}", status_code=204)
def unlink(target: UUID, db: DB, user: User) -> None:
    access.unlink(db, user, target)


@router.get("/requests")
def my_requests(db: DB, user: User) -> list[IdentityCaseView]:
    return access.history(db, user)


@router.post("/requests", status_code=201)
def submit(data: CaseStart, db: DB, user: User) -> IdentityCaseView:
    return access.submit(db, user, data)


@router.get("/reviews/{outlet}")
def reviews(outlet: Key, db: DB, user: User) -> list[IdentityCaseView]:
    return access.history(db, user, outlet)


@router.post("/reviews/{outlet}/{target}")
def decide(
    outlet: Key, target: UUID, data: IdentityDecision, db: DB, user: User
) -> IdentityCaseView:
    return access.decide(db, user, outlet, target, data)
