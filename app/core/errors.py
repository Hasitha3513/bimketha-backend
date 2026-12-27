import json
import logging
from http import HTTPStatus
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint


class ErrorResponse(BaseModel):
    code: str
    message: str
    field_errors: dict[str, str]
    request_id: str


def error(
    request: Request,
    status: int,
    fields: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    reason = HTTPStatus(status)
    body = ErrorResponse(
        code=reason.name.lower(),
        message=reason.phrase,
        field_errors=fields or {},
        request_id=request.state.request_id,
    )
    return JSONResponse(
        body.model_dump(),
        status_code=status,
        headers={**(headers or {}), "X-Request-ID": body.request_id},
    )


def install_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def identify(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request.state.request_id = uuid4().hex
        start = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            elapsed = round((perf_counter() - start) * 1000, 2)
            # Use route templates only. Unknown paths and query strings may contain PII.
            route = getattr(request.scope.get("route"), "path", "unmatched")
            logging.getLogger("uvicorn.error").log(
                logging.ERROR if status >= 500 else logging.INFO,
                json.dumps(
                    {
                        "event": "api_response",
                        "route": route,
                        "status": status,
                        "duration_ms": elapsed,
                        "request_id": request.state.request_id,
                    }
                ),
            )
        response.headers["Server-Timing"] = f"app;dur={elapsed}"
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return error(request, exc.status_code, headers=dict(exc.headers or {}))

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error(
            request,
            422,
            {".".join(map(str, e["loc"])): e["type"] for e in exc.errors()},
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        return error(request, 500)
