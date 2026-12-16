"""RFC 9457 (application/problem+json) error handling (ADR-018)."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_MEDIA_TYPE = "application/problem+json"
PROBLEM_TYPE_BASE = "https://flood-intelligence.local/problems"


class ProblemDetail(BaseModel):
    """RFC 9457 Problem Details payload with optional extension fields."""

    model_config = ConfigDict(extra="allow")

    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str | None = None
    errors: list[dict[str, Any]] | None = None


class AppError(Exception):
    """Domain or infrastructure exception rendered as RFC 9457 Problem Details."""

    def __init__(
        self,
        *,
        status_code: int,
        title: str,
        detail: str,
        error_code: str = "application-error",
        errors: list[dict[str, Any]] | None = None,
        extensions: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.title = title
        self.detail = detail
        self.error_code = error_code
        self.errors = errors
        self.extensions = extensions or {}


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return str(value) if value is not None else None


def build_problem_response(
    *,
    request: Request,
    status_code: int,
    title: str,
    detail: str,
    error_code: str,
    errors: list[dict[str, Any]] | None = None,
    extensions: dict[str, Any] | None = None,
) -> JSONResponse:
    """Create a JSONResponse with media type application/problem+json."""
    payload: dict[str, Any] = {
        "type": f"{PROBLEM_TYPE_BASE}/{error_code}",
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": str(request.url.path),
        "request_id": _request_id(request),
    }
    if errors is not None:
        payload["errors"] = errors
    if extensions:
        payload.update(extensions)

    headers: dict[str, str] = {}
    req_id = _request_id(request)
    if req_id:
        headers["X-Request-ID"] = req_id

    return JSONResponse(
        status_code=status_code,
        content=payload,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register global RFC 9457 exception handlers on the FastAPI app."""
    logger = structlog.get_logger("app.errors")

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return build_problem_response(
            request=request,
            status_code=exc.status_code,
            title=exc.title,
            detail=exc.detail,
            error_code=exc.error_code,
            errors=exc.errors,
            extensions=exc.extensions,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        formatted_errors = [
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "message": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return build_problem_response(
            request=request,
            status_code=422,
            title="Validation Error",
            detail="Request validation failed. Check the errors field for details.",
            error_code="validation-error",
            errors=formatted_errors,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        try:
            title = HTTPStatus(exc.status_code).phrase
        except ValueError:
            title = "HTTP Error"
        detail = exc.detail if isinstance(exc.detail, str) else title
        error_code = title.lower().replace(" ", "-")
        return build_problem_response(
            request=request,
            status_code=exc.status_code,
            title=title,
            detail=detail,
            error_code=error_code,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.exception("unhandled_exception", exc_type=type(exc).__name__)
        return build_problem_response(
            request=request,
            status_code=500,
            title="Internal Server Error",
            detail="An unexpected server error occurred.",
            error_code="internal-server-error",
        )
