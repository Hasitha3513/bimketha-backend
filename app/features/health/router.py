from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.core.errors import ErrorResponse
from app.features.health.service import is_ready

router = APIRouter(prefix="/health", tags=["health"])


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@router.get("/live")
def live() -> Health:
    return Health()


@router.get("/ready", responses={503: {"model": ErrorResponse}})
def ready(request: Request) -> Health:
    state = request.app.state
    if not state.rules_ready or not is_ready(state.engine, state.head):
        raise HTTPException(503)
    return Health()
