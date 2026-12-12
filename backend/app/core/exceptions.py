from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class LogicDetectiveError(Exception):
    """Base domain exception for The Logic Detective backend."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        error_code: str = "DOMAIN_ERROR",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}
        super().__init__(message)


class CircuitValidationError(LogicDetectiveError):
    """Raised when a circuit JSON fails structural or semantic validation."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="CIRCUIT_VALIDATION_ERROR",
            details=details,
        )


class ResourceNotFoundError(LogicDetectiveError):
    """Raised when a requested entity does not exist or is inaccessible."""

    def __init__(self, resource: str, resource_id: str) -> None:
        super().__init__(
            message=f"{resource} '{resource_id}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="RESOURCE_NOT_FOUND",
            details={"resource": resource, "id": resource_id},
        )


class PermissionDeniedError(LogicDetectiveError):
    """Raised when a user tries to access another user's resource."""

    def __init__(self, message: str = "You do not have permission to access this resource.") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="PERMISSION_DENIED",
        )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach standardized JSON exception handlers to the FastAPI application."""

    @app.exception_handler(LogicDetectiveError)
    async def domain_exception_handler(_request: Request, exc: LogicDetectiveError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "REQUEST_VALIDATION_ERROR",
                    "message": "Input payload validation failed.",
                    "details": {"errors": jsonable_encoder(exc.errors())},
                }
            },
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        detail_code = f"HTTP_{exc.status_code}"
        detail_message = str(exc.detail)
        detail_extra: Dict[str, Any] = {}
        if isinstance(exc.detail, dict):
            detail_code = str(exc.detail.get("code") or detail_code)
            detail_message = str(exc.detail.get("message") or detail_code)
            detail_extra = {
                k: v for k, v in exc.detail.items() if k not in {"code", "message"}
            }
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": detail_code,
                    "message": detail_message,
                    "details": detail_extra,
                }
            },
            headers=exc.headers,
        )
