"""Voxa FastAPI application.

Serves the JSON API, generated audio, and (in a built install) the compiled
React frontend from a single local process.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import db
from .config import APP_NAME, APP_VERSION, CORS_ORIGINS, FRONTEND_DIST
from .routers import generations, system, voices
from .services import audio
from .services.engine import EngineError, engine_manager, warm_runtime
from .services.jobs import generation_runner

logging.basicConfig(
    level=os.environ.get("VOXA_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s  %(levelname)-7s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("voxa")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    removed = audio.cleanup_temp_uploads(max_age_hours=24)
    logger.info("%s %s starting", APP_NAME, APP_VERSION)
    logger.info("Data folder: %s", db.DB_PATH.parent)
    if removed:
        logger.info("Cleaned up %s expired upload(s)", removed)
    warm_runtime()
    yield
    logger.info("Shutting down")
    generation_runner.shutdown()
    try:
        engine_manager.unload()
    except Exception:
        logger.debug("Engine unload during shutdown failed", exc_info=True)


app = FastAPI(
    title=f"{APP_NAME} API",
    version=APP_VERSION,
    description="Local voice cloning and text-to-speech. Runs entirely on this computer.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(audio.AudioError)
async def audio_error_handler(request: Request, exc: audio.AudioError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc), "code": "audio_error"})


@app.exception_handler(EngineError)
async def engine_error_handler(request: Request, exc: EngineError) -> JSONResponse:
    status_code = 503 if exc.code in {
        "out_of_memory",
        "insufficient_memory",
        "model_download_required",
        "model_load_failed",
        "engine_import_failed",
        "missing_torch",
    } else 409
    return JSONResponse(status_code=status_code, content={"detail": exc.message, "code": exc.code})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = exc.errors()
    message = "That request could not be processed."
    if errors:
        error = errors[0]
        location = [str(part) for part in error.get("loc", []) if part not in ("body",)]
        field = ".".join(location) or "input"
        reason = error.get("msg", "is invalid")
        if error.get("type") == "string_too_long":
            limit = (error.get("ctx") or {}).get("max_length")
            message = f"{field} is too long" + (f" (limit {limit} characters)." if limit else ".")
        elif field in {"name", "text"}:
            message = f"The {field} field {reason}."
        else:
            message = f"{field}: {reason}."
    return JSONResponse(status_code=422, content={"detail": message, "code": "validation_error"})


app.include_router(voices.router)
app.include_router(generations.router)
app.include_router(generations.text_router)
app.include_router(system.router)


@app.get("/api")
def api_root() -> dict[str, str]:
    return {"name": f"{APP_NAME} API", "version": APP_VERSION, "docs": "/docs"}


# --- Frontend -------------------------------------------------------------
# In development the Vite server proxies /api here. In a built install the
# compiled frontend is served by this same process, so opening
# http://127.0.0.1:8000 gives the full app with no second terminal.

if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str) -> FileResponse:
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        candidate = (FRONTEND_DIST / full_path).resolve()
        try:
            candidate.relative_to(FRONTEND_DIST.resolve())
        except ValueError:
            raise HTTPException(status_code=404, detail="Not found.")
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(
            FRONTEND_DIST / "index.html",
            media_type="text/html",
            headers={"Cache-Control": "no-cache"},
        )

else:

    @app.get("/", include_in_schema=False)
    def frontend_missing() -> JSONResponse:
        return JSONResponse(
            status_code=200,
            content={
                "app": APP_NAME,
                "status": "backend running",
                "frontend": "not built",
                "hint": "Run the frontend dev server (npm run dev in frontend/) or build it (npm run build).",
                "api_docs": "/docs",
            },
        )
