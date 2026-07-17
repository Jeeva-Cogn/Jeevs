"""Admin routes — identity, secrets, configuration, and the audit log.

The sensitive surface, so the scope rules are strict:

- **Keys** need ``admin`` — except the very first key, mintable without
  auth while the platform is unconfigured (bootstrap; the opening closes
  the moment a key exists).
- **Secrets** need ``manage`` to write, rotate, or delete, and ``manage``
  to *list metadata*. There is deliberately **no read-value route** — the
  vault's ``reveal`` is for in-process composition only, never HTTP.
- **Settings** need ``read`` to view, ``manage`` to change.
- **Audit** needs ``admin``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from jeevs.api.schemas import KeyIssued, KeyIssueIn, SecretIn, SettingsIn
from jeevs.api.security import current_identity, get_platform, require
from jeevs.platform import AuthError, Identity, JeevsPlatform, SecretError, SettingsError

router = APIRouter(prefix="/admin", tags=["admin"])

# 422 as a literal: the named constant was renamed across the supported
# FastAPI range (…_UNPROCESSABLE_ENTITY deprecated for …_CONTENT), so the
# integer is the one spelling that is correct everywhere.
_HTTP_422 = 422


# -- API keys -------------------------------------------------------------------

@router.post("/keys", response_model=KeyIssued,
             status_code=status.HTTP_201_CREATED)
async def issue_key(body: KeyIssueIn, request: Request) -> KeyIssued:
    platform = get_platform(request)
    # Bootstrap: the first key is mintable without credentials. Once any
    # key exists, issuance requires an admin identity.
    if await platform.keys.any_keys():
        identity = await current_identity(request)
        if not identity.allows("admin"):
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "scope 'admin' required to issue keys")
        actor = identity.name
    else:
        actor = "bootstrap"
    try:
        key_id, token = await platform.keys.issue(body.name, body.scopes)
    except AuthError as exc:
        raise HTTPException(_HTTP_422, str(exc)) from exc
    await platform.audit.record(actor=actor, action="key.issue",
                                resource=key_id, outcome="issued",
                                detail=f"scopes={list(body.scopes)}")
    return KeyIssued(key_id=key_id, token=token, scopes=body.scopes)


@router.get("/keys")
async def list_keys(
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("admin")),
) -> dict:
    return {"keys": await platform.keys.list_keys()}


@router.delete("/keys/{key_id}")
async def revoke_key(
    key_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    identity: Identity = Depends(require("admin")),
) -> dict:
    revoked = await platform.keys.revoke(key_id)
    if not revoked:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no key {key_id!r}")
    await platform.audit.record(actor=identity.name, action="key.revoke",
                                resource=key_id, outcome="revoked")
    return {"key_id": key_id, "revoked": True}


# -- secrets --------------------------------------------------------------------

@router.get("/secrets")
async def list_secrets(
    environment: str | None = None,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("manage")),
) -> dict:
    """Metadata only — values never leave the vault over HTTP."""
    return {"secrets": await platform.secrets.inventory(environment=environment)}


@router.put("/secrets")
async def store_secret(
    body: SecretIn,
    platform: JeevsPlatform = Depends(get_platform),
    identity: Identity = Depends(require("manage")),
) -> dict:
    try:
        await platform.secrets.store(body.name, body.value,
                                     environment=body.environment,
                                     provider=body.provider)
    except SecretError as exc:
        raise HTTPException(_HTTP_422, str(exc)) from exc
    await platform.audit.record(
        actor=identity.name, action="secret.store",
        resource=f"{body.environment}.{body.name}", outcome="stored",
        detail=f"provider={body.provider}",   # never the value
    )
    return {"name": body.name, "environment": body.environment, "stored": True}


@router.delete("/secrets/{environment}/{name}")
async def delete_secret(
    environment: str, name: str,
    platform: JeevsPlatform = Depends(get_platform),
    identity: Identity = Depends(require("manage")),
) -> dict:
    try:
        deleted = await platform.secrets.delete(name, environment=environment)
    except SecretError as exc:
        raise HTTPException(_HTTP_422, str(exc)) from exc
    if not deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"no secret {name!r} in {environment!r}")
    await platform.audit.record(actor=identity.name, action="secret.delete",
                                resource=f"{environment}.{name}", outcome="deleted")
    return {"name": name, "environment": environment, "deleted": True}


@router.post("/secrets/rotate")
async def rotate_secrets(
    platform: JeevsPlatform = Depends(get_platform),
    identity: Identity = Depends(require("admin")),
) -> dict:
    count = await platform.secrets.rotate()
    await platform.audit.record(actor=identity.name, action="secret.rotate",
                                resource="vault", outcome="rotated",
                                detail=f"{count} secret(s)")
    return {"rotated": count}


# -- settings -------------------------------------------------------------------

@router.get("/settings/{scope}/{scope_id}")
async def get_settings(
    scope: str, scope_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    try:
        return await platform.settings.describe(scope, scope_id)
    except SettingsError as exc:
        raise HTTPException(_HTTP_422, str(exc)) from exc


@router.put("/settings")
async def set_settings(
    body: SettingsIn,
    platform: JeevsPlatform = Depends(get_platform),
    identity: Identity = Depends(require("manage")),
) -> dict:
    try:
        updated = await platform.settings.set(body.scope, body.scope_id, body.values)
    except SettingsError as exc:
        raise HTTPException(_HTTP_422, str(exc)) from exc
    await platform.audit.record(
        actor=identity.name, action="settings.set",
        resource=f"{body.scope}.{body.scope_id}", outcome="updated",
        detail=f"version={updated['version']}",
    )
    return updated


@router.get("/audit")
async def audit_log(
    limit: int = 100,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("admin")),
) -> dict:
    return {"entries": await platform.audit.entries(limit=limit)}
