"""The FastAPI control plane (Phase 4).

``jeevs.api`` is the HTTP surface over a :class:`jeevs.platform.JeevsPlatform`:
REST for directives, escalations, the catalog (organization/skills/plugins),
intelligence (dashboard/analytics), projects/workspaces/sessions, and admin
(keys/secrets/settings/audit); SSE and WebSocket for live event streaming;
``/health`` and ``/metrics`` for operations. Build it with
:func:`create_app`.

This package requires the ``api`` extra (``pip install -e ".[api]"``);
importing it without FastAPI installed fails loudly rather than degrading.
"""

from jeevs.api.app import API_PREFIX, create_app

__all__ = ["API_PREFIX", "create_app"]
