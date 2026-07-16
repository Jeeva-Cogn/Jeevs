"""The complete procedure catalog: one behavior per specialist, indexed.

Assembled from the six division modules; the factory validates this index
against the organization registry (exact coverage, no orphans, ids match)
before a single executor is built.
"""

from jeevs.agents.base import Procedure
from jeevs.agents.procedures import (
    architecture,
    backend,
    client,
    intelligence,
    platform,
    quality_security,
)

_ALL: tuple[type[Procedure], ...] = (
    architecture.PROCEDURES
    + backend.PROCEDURES
    + client.PROCEDURES
    + intelligence.PROCEDURES
    + quality_security.PROCEDURES
    + platform.PROCEDURES
)

PROCEDURES: dict[str, type[Procedure]] = {}
for _cls in _ALL:
    if _cls.specialist_id in PROCEDURES:
        raise RuntimeError(f"duplicate procedure for {_cls.specialist_id!r}")
    PROCEDURES[_cls.specialist_id] = _cls

__all__ = ["PROCEDURES"]
