"""FastAPI application factory."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import __version__
from .api import (
    auth,
    datasets,
    experiments,
    forecasting,
    health,
    inventory,
    optimization,
    products,
    reports,
    simulation,
)
from .core.config import get_settings

log = logging.getLogger("optistock")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="OptiStock AI API", version=__version__,
                  description="Forecasting-driven inventory decision support. All metrics are "
                              "computed from stored data; see /docs for schemas.",
                  docs_url="/docs", redoc_url=None, openapi_url="/openapi.json")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_list, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Content-Type", "Authorization"])

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:  # unhandled → generic 500 without stack trace
            log.exception("unhandled error rid=%s path=%s", rid, request.url.path)
            response = JSONResponse({"error": {"code": "internal_error",
                                               "message": "Internal server error",
                                               "request_id": rid}}, status_code=500)
        ms = (time.perf_counter() - start) * 1000
        log.info("%s %s %s %.0fms rid=%s", request.method, request.url.path,
                 response.status_code, ms, rid)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if s.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        return JSONResponse({"error": {"code": exc.status_code, "message": exc.detail}},
                            status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        errs = [{"loc": list(e.get("loc", [])), "msg": e.get("msg")} for e in exc.errors()]
        return JSONResponse({"error": {"code": 422, "message": "Validation failed",
                                       "details": errs}}, status_code=422)

    for r in (health, auth, products, datasets, forecasting, inventory, optimization, simulation,
              experiments, reports):
        app.include_router(r.router, prefix=API_PREFIX)
    return app


app = create_app()
