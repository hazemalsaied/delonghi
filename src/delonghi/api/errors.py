"""Error format (API-05): every error response is `{"error": {code, message, details}}`."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from delonghi.core.errors import DelonghiError

# Business errors mapped to a specific HTTP status; anything else maps to 400.
_STATUS_BY_CODE: dict[str, int] = {
    "DOCUMENT_NOT_FOUND": 404,
    "ARTIFACT_NOT_FOUND": 404,
    "JOB_NOT_FOUND": 404,
    "SUMMARY_NOT_FOUND": 404,
    # The document already exists, which is a conflict rather than a bad request (NAM-07).
    "DUPLICATE_DOCUMENT": 409,
}


class APIError(Exception):
    """An error with an explicit HTTP status, surfaced in the API-05 shape."""

    def __init__(
        self, status_code: int, code: str, message: str, details: dict[str, object] | None = None
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


def _error_response(status_code: int, code: str, message: str, details: object) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details}},
    )


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIError)
    async def _handle_api_error(request: Request, exc: APIError) -> JSONResponse:
        return _error_response(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(DelonghiError)
    async def _handle_delonghi_error(request: Request, exc: DelonghiError) -> JSONResponse:
        status_code = _STATUS_BY_CODE.get(exc.code, 400)
        return _error_response(status_code, exc.code, str(exc), {})

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = {"errors": jsonable_encoder(exc.errors())}
        return _error_response(422, "VALIDATION_ERROR", "invalid request", details)

    @app.exception_handler(Exception)
    async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        return _error_response(500, "INTERNAL_ERROR", "internal server error", {})
