import json
import logging
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

logger = logging.getLogger("datamind")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.propagate = False


def error(request: Request, status: int, code: str, message: str, headers=None):
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "request_id": request.state.request_id,
            }
        },
        status_code=status,
        headers=headers,
    )


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def configure_http(app: FastAPI):
    @app.exception_handler(Problem)
    async def problem(request: Request, exc: Problem):
        return error(request, exc.status, exc.code, exc.message)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        if exc.status_code == 503:
            return error(request, 503, "database_unavailable", "Database unavailable")
        return error(
            request, exc.status_code, "http_error", "Request failed", exc.headers
        )

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        return error(request, 422, "validation_error", "Invalid request")

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        request.state.request_id = str(uuid4())
        start = perf_counter()
        failure = None
        try:
            response = await call_next(request)
        except Exception as exc:  # noqa: BLE001 - sanitize unexpected failures at the HTTP boundary
            failure = type(exc).__name__
            response = error(request, 500, "internal_error", "Unexpected server error")
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request.state.request_id,
                    "method": request.method,
                    "route": getattr(request.scope.get("route"), "path", "unknown"),
                    "status": response.status_code,
                    "duration_ms": round((perf_counter() - start) * 1000, 2),
                    "exception": failure,
                }
            )
        )
        return response
