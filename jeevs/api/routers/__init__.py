"""Control-plane routers, grouped by concern.

Each module builds an ``APIRouter``; :func:`jeevs.api.app.create_app`
mounts them under ``/api/v1``. Routers depend on the platform and identity
through the dependencies in :mod:`jeevs.api.security` — no router reaches
around the platform or constructs OS state itself.
"""

from jeevs.api.routers.admin import router as admin_router
from jeevs.api.routers.catalog import router as catalog_router
from jeevs.api.routers.directives import router as directives_router
from jeevs.api.routers.escalations import router as escalations_router
from jeevs.api.routers.intelligence import router as intelligence_router
from jeevs.api.routers.projects import router as projects_router
from jeevs.api.routers.system import router as system_router

__all__ = [
    "admin_router",
    "catalog_router",
    "directives_router",
    "escalations_router",
    "intelligence_router",
    "projects_router",
    "system_router",
]
