from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from uuid import uuid4

# Ensure sentence-transformers uses PyTorch-only backend cleanly before any imports
os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("TRANSFORMERS_NO_TF", "1")
os.environ.setdefault("USE_TORCH", "1")

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from core.config import get_settings
from core.exceptions import TailorCVError
from core.logging import configure_logging, get_logger, request_id_ctx
from database import init_db
from routers import exports, health, profiles, resumes, settings as settings_router, tailor, versions

cfg = get_settings()
configure_logging(cfg.log_level)
logger = get_logger("tailorcv.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    logger.info(
        "TailorCV API started",
        extra={
            "extra_data": {
                "provider": cfg.llm_provider,
                "embedding_provider": cfg.embedding_provider,
                "database": "sqlite" if cfg.is_sqlite else "postgresql",
            }
        },
    )
    yield


app = FastAPI(
    title="TailorCV — AI Resume Tailoring Studio API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Export-Engine", "Content-Disposition", "X-Request-ID"],
)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid4().hex[:12]
    token = request_id_ctx.set(req_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        response.headers["X-Request-ID"] = req_id
        logger.info(
            "HTTP request completed",
            extra={
                "extra_data": {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            },
        )
        return response
    finally:
        request_id_ctx.reset(token)


@app.exception_handler(TailorCVError)
async def handle_domain_error(_request: Request, exc: TailorCVError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            }
        },
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "validation_error",
                "message": "Invalid request payload.",
                "details": {"errors": exc.errors()},
            }
        },
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server exception")
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "internal_error",
                "message": "An unexpected internal error occurred.",
            }
        },
    )


app.include_router(health.router)
app.include_router(settings_router.router)
app.include_router(resumes.router)
app.include_router(profiles.router)
app.include_router(tailor.router)
app.include_router(versions.router)
app.include_router(exports.router)
