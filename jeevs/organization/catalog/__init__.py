"""The complete engineering organization catalog.

Six divisions, assembled in the order work flows: design first, then build
(backend, client, intelligence), then assure (quality & security), then
ship and operate (platform). :data:`ORGANIZATION` is the input to
:class:`jeevs.organization.OrganizationRegistry`, which validates it and is
the single source of truth for every consumer, Prime included.
"""

from jeevs.organization.catalog import (
    architecture,
    backend,
    client,
    intelligence,
    platform,
    quality_security,
)
from jeevs.organization.model import Division

ORGANIZATION: tuple[Division, ...] = (
    architecture.DIVISION,
    backend.DIVISION,
    client.DIVISION,
    intelligence.DIVISION,
    quality_security.DIVISION,
    platform.DIVISION,
)

__all__ = ["ORGANIZATION"]
