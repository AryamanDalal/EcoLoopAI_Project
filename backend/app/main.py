"""FastAPI application entry point for the EcoLoop backend.

Wires together logging, the request-ID middleware, CORS, the versioned API
router and the startup lifespan. Startup bootstraps the local stack, creates
dev-only tables and the seeded admin, then launches the training-job and CLIP
reconciliation passes as background tasks so a slow Replicate or model load
never delays the first request.
"""

import asyncio
import logging
import time
import uuid as _uuid
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.background import spawn
from app.core.request_context import bind_request_id, reset_request_id
from app.core.settings import settings
from app.services.bootstrap_service import bootstrap_local_stack

logging.basicConfig(
    level=logging.INFO if not settings.debug else logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)

API_TITLE = f"{settings.project_name} API"


async def _reconcile_training_jobs() -> None:
    """Resume polling for training jobs that were in flight at the last shutdown."""
    try:
        from app.services.training_service import training_service

        await training_service.reconcile_pending_jobs()
    except Exception as exc:
        logger.warning("Training job reconciliation on startup failed: %s", exc)


async def _reconcile_clip_images() -> None:
    """Re-score recent images still PENDING_CLIP (never scored) after a crash."""
    try:
        from app.services.clip_service import reconcile_pending_clip_images

        await reconcile_pending_clip_images()
    except Exception as exc:
        logger.warning("CLIP image reconciliation on startup failed: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Run once at startup: bootstrap local services, seed dev data, reconcile jobs.

    Table creation and admin seeding are development-only conveniences; the
    schema is owned by backend/supabase/migrations (applied with the Supabase
    CLI), and create_all here is only a safety net for local databases. The reconciliation passes are
    spawned rather than awaited so the server starts accepting requests
    immediately (the CLIP pass in particular loads a model).
    """
    logger.info("Starting up %s …", API_TITLE)
    await asyncio.to_thread(bootstrap_local_stack)

    if settings.environment == "development":
        try:
            from app.db.database import engine, Base
            import app.db.models  # noqa: F401 — ensure models are registered

            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            logger.info("SQLAlchemy tables created (dev mode)")

            from app.db.database import AsyncSessionLocal
            from app.db.seed import seed_admin_user

            async with AsyncSessionLocal() as session:
                await seed_admin_user(session)
        except Exception as exc:
            logger.error("Failed to initialize auth database: %s", exc)

    spawn(_reconcile_training_jobs(), name="reconcile-training-jobs")
    spawn(_reconcile_clip_images(), name="reconcile-clip-images")

    yield


app = FastAPI(
    title=API_TITLE,
    description=(
        "EcoLoop API: synthetic whale image generation, community rating, "
        "and LoRA training."
    ),
    version="1.0.0",
    # Interactive docs stay on in every environment: this is an owner-facing
    # research tool and the schema is the primary reference for it.
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """Attach an X-Request-ID to every request/response and log timing.

    The ID is bound to a context variable so service-layer log lines can include
    it (see app.core.request_context). Unhandled exceptions are converted into a
    generic 500 here so the request ID still reaches the client.
    """
    request_id = request.headers.get("X-Request-ID", str(_uuid.uuid4()))
    start = time.perf_counter()
    request_id_token = bind_request_id(request_id)
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = (time.perf_counter() - start) * 1000
        logger.error(
            "Unhandled exception  method=%s path=%s request_id=%s duration_ms=%.1f",
            request.method,
            request.url.path,
            request_id,
            duration_ms,
            exc_info=True,
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
            headers={"X-Request-ID": request_id},
        )
    finally:
        reset_request_id(request_id_token)
    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "method=%s path=%s status=%s duration_ms=%.1f request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        request_id,
    )
    response.headers["X-Request-ID"] = request_id
    return response


if settings.environment == "development":
    # Permissive in development so the frontend can be served from any host/port
    # without preflight failures.
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=".*",
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

app.include_router(api_router, prefix="/api/v1")


@app.get("/health")
async def health_check():
    """Liveness probe; intentionally unauthenticated and free of I/O."""
    return {"status": "healthy", "message": f"{API_TITLE} is running"}


@app.get("/")
async def root():
    return {
        "message": f"Welcome to the {API_TITLE}",
        "docs": "/docs",
        "version": app.version,
    }


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
