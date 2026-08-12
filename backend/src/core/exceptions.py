from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


class GTISException(Exception):
    """Base application exception."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class NotFoundError(GTISException):
    def __init__(self, resource: str, resource_id: int | str | None = None) -> None:
        detail = f"{resource} not found"
        if resource_id is not None:
            detail = f"{resource} with id '{resource_id}' not found"
        super().__init__(detail, 404)


class DuplicateError(GTISException):
    def __init__(self, resource: str, field: str = "id") -> None:
        super().__init__(f"{resource} with this {field} already exists", 409)


class ValidationError(GTISException):
    def __init__(self, message: str) -> None:
        super().__init__(message, 422)


async def gtis_exception_handler(request: Request, exc: GTISException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "type": type(exc).__name__},
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred", "type": "InternalServerError"},
    )
