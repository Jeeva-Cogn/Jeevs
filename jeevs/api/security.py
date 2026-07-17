"""Authentication and authorization dependencies for the control plane.

One authentication scheme: a bearer API key in the ``Authorization`` header,
verified against the platform's :class:`ApiKeyService`. Authorization is
scope-based — :func:`require` builds a dependency that admits a request
only if the caller's identity carries the scope (``admin`` implies all).
Every scope check that guards a mutation records to the audit log at the
route, so the audit trail reflects *authorized* actions.

Bootstrap: when no API keys exist yet, the platform is unconfigured and
the key-issuance route is open so the first ``admin`` key can be minted;
the moment one key exists, that opening closes. This is the standard
first-run pattern, made explicit rather than left as a backdoor.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, Request, status

from jeevs.platform import AuthError, Identity, JeevsPlatform


def get_platform(request: Request) -> JeevsPlatform:
    platform = getattr(request.app.state, "platform", None)
    if platform is None:                       # pragma: no cover — app misuse
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "platform not attached to the application")
    return platform


async def current_identity(request: Request) -> Identity:
    """Resolve the caller from the bearer API key.

    Reads the header off the request directly (not via a ``Header``
    parameter) so it works both as a FastAPI dependency and when a route
    calls it explicitly (the bootstrap key-issuance path)."""
    platform = get_platform(request)
    authorization = request.headers.get("authorization")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "missing bearer API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization[len("bearer "):].strip()
    try:
        return await platform.keys.verify(token)
    except AuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc),
                            headers={"WWW-Authenticate": "Bearer"}) from exc


def require(scope: str) -> Callable[..., Awaitable[Identity]]:
    """A dependency admitting only identities that carry ``scope``."""

    async def dependency(
        identity: Identity = Depends(current_identity),
    ) -> Identity:
        if not identity.allows(scope):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"scope {scope!r} required; key {identity.name!r} has "
                f"{list(identity.scopes)}",
            )
        return identity

    return dependency
