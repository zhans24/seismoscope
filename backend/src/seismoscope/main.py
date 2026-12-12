from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from seismoscope.analysis.router import router as analysis_router
from seismoscope.catalogue.router import router as catalogue_router
from seismoscope.core.cache import close_cache
from seismoscope.core.config import settings
from seismoscope.core.error_handlers import install_error_handlers
from seismoscope.core.health import router as health_router
from seismoscope.places.router import router as places_router
from seismoscope.stations.router import router as stations_router
from seismoscope.tectonics.router import router as tectonics_router

ROUTERS = (health_router, catalogue_router, places_router, stations_router, tectonics_router, analysis_router)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    await close_cache()


def create_app() -> FastAPI:
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    application = FastAPI(title="SeismoScope API", version="0.2.0", openapi_url="/api/v1/openapi.json", lifespan=lifespan)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:15173"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    install_error_handlers(application)
    for router in ROUTERS:
        application.include_router(router, prefix="/api/v1")
    return application


app = create_app()


def run() -> None:
    import uvicorn

    uvicorn.run("seismoscope.main:app", host="0.0.0.0", port=8000, reload=True)
