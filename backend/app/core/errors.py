"""Uniform JSON error envelope and domain exception hierarchy."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.core.logging import request_id_var


class CareIQError(Exception):
    """Base domain error mapped directly to the standard JSON error envelope."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        field_errors: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.field_errors = field_errors or {}


def error_response(
    status_code: int,
    code: str,
    message: str,
    field_errors: dict[str, Any] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "code": code,
            "message": message,
            "field_errors": field_errors or {},
            "request_id": request_id_var.get("-"),
        },
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(CareIQError)
    async def _handle_careiq_error(_request: Request, exc: CareIQError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message, exc.field_errors)

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        field_errors: dict[str, str] = {}
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body") or "request"
            field_errors[loc] = err.get("msg", "Invalid value")
        return error_response(422, "VALIDATION_ERROR", "One or more input fields are invalid.", field_errors)

    @app.exception_handler(HTTPException)
    async def _handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        code_map = {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            413: "PAYLOAD_TOO_LARGE",
            415: "UNSUPPORTED_MEDIA_TYPE",
            429: "RATE_LIMITED",
        }
        return error_response(
            exc.status_code,
            code_map.get(exc.status_code, "HTTP_ERROR"),
            str(exc.detail) if exc.detail else "Request failed.",
        )

    @app.exception_handler(IntegrityError)
    async def _handle_integrity_error(_request: Request, _exc: IntegrityError) -> JSONResponse:
        return error_response(
            409,
            "DATA_CONFLICT",
            "The requested operation violates a uniqueness or relational integrity constraint.",
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(_request: Request, _exc: Exception) -> JSONResponse:
        return error_response(
            500,
            "INTERNAL_ERROR",
            "An unexpected server error occurred. Please check server logs with the request ID.",
        )
