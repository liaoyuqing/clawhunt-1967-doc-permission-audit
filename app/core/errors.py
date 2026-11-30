"""Uniform error envelope.

Every denial that must not leak existence (resource not visible to the caller,
resource that does not exist at all) is rendered by the SAME handler, with the
SAME body, so a client cannot tell the two situations apart.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

# Single generic message used for both forbidden-invisible and absent.
GENERIC_NOT_FOUND = "resource not found"
GENERIC_FORBIDDEN = "permission denied"
GENERIC_CODE_BY_STATUS = {401: "unauthenticated", 403: "forbidden", 404: "not_found"}


def error_body(status: int, code: str, message: str, request_id: str | None = None) -> dict[str, Any]:
    """The one and only error envelope shape.

    Keys are deliberately distinct from any business field name (no `status`,
    no `data`) so that a scan of a denial body for business keys returns
    nothing -- which is what the AC1/AC2 tests assert.
    """
    return {
        "error": {
            "code": code,
            "message": message,
            "http_status": status,
            "request_id": request_id or str(uuid.uuid4()),
        }
    }


def install_error_handlers(app: FastAPI) -> FastAPI:
    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        status = int(exc.status_code)
        code = GENERIC_CODE_BY_STATUS.get(status, "error")
        detail = exc.detail if isinstance(exc.detail, str) else GENERIC_NOT_FOUND
        if status == 403:
            detail = GENERIC_FORBIDDEN
        if status == 404:
            detail = GENERIC_NOT_FOUND
        return JSONResponse(status_code=status, content=error_body(status, code, detail))

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content=error_body(422, "invalid_request", "invalid request"))

    return app
