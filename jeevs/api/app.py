"""The FastAPI control plane — one app over one :class:`JeevsPlatform`.

``create_app`` builds the application, mounts every router under
``/api/v1``, and manages the platform's lifecycle: the platform starts on
application startup and stops on shutdown, so a running server always has
Prime started, intelligence collecting, and the event bridge attached.

A platform may be injected (tests, embedding, custom composition) or built
from defaults. The app never holds OS state itself — it holds the platform
on ``app.state.platform`` and every route reaches it through the
dependency in :mod:`jeevs.api.security`.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from jeevs.api.routers import (
    admin_router,
    catalog_router,
    directives_router,
    escalations_router,
    intelligence_router,
    projects_router,
    system_router,
)
from jeevs.api.streaming import router as streaming_router
from jeevs.platform import JeevsPlatform

API_PREFIX = "/api/v1"

_ROUTERS = (
    system_router,
    directives_router,
    escalations_router,
    catalog_router,
    intelligence_router,
    projects_router,
    admin_router,
    streaming_router,
)


def create_app(platform: JeevsPlatform | None = None, *,
               title: str = "Jeevs Control Plane") -> FastAPI:
    """Build the control-plane application.

    If ``platform`` is None, a default platform is constructed at startup
    (durable SQLite backend, model backing from the environment). Inject a
    platform to control composition — the standard pattern for tests and
    for embedding the control plane in a larger service.
    """

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        instance = platform or JeevsPlatform()
        await instance.start()
        application.state.platform = instance
        try:
            yield
        finally:
            await instance.stop()

    app = FastAPI(
        title=title,
        version="0.1.0",
        summary="The enterprise control plane for Jeevs Software: submit "
                "directives to Prime, resolve escalations, inspect the "
                "organization, and stream engineering events.",
        lifespan=lifespan,
    )
    for router in _ROUTERS:
        app.include_router(router, prefix=API_PREFIX)

    @app.get("/", tags=["system"])
    async def root() -> dict:
        return {
            "name": "Jeevs Software Control Plane",
            "version": "0.1.0",
            "api": API_PREFIX,
            "docs": "/docs",
        }

    return app
