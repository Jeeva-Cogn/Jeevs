"""Enterprise security — access control, identity, integrity, and quotas.

Composes the frozen governance discipline (strictest-wins, fail-closed) and
the Phase 4 auth/secrets/audit primitives into an enterprise security layer,
over shared cryptographic primitives (:mod:`jeevs.security.crypto`):

- :mod:`.access` — RBAC (roles → permissions) and ABAC (attribute rules),
  combined fail-closed by :class:`AccessController`.
- :mod:`.identity` — service identities and signed requests (Ed25519), with
  replay protection.
- :mod:`.audit` — a tamper-evident, hash-chained audit log.
- :mod:`.quota` — durable API quotas / rate limiting.

Secret rotation is not reimplemented here — the Phase 4 :class:`SecretsVault`
already rotates and re-encrypts under a fresh key; this layer composes it.
"""

from jeevs.security.access import (
    AbacRule,
    AccessController,
    AccessRequest,
    Decision,
    Role,
    RoleRegistry,
)
from jeevs.security.audit import AuditEntry, SecureAuditLog
from jeevs.security.crypto import (
    generate_ed25519_keypair,
    hmac_sign,
    hmac_verify,
    sha256_hex,
    sign_bytes,
    verify_bytes,
)
from jeevs.security.identity import (
    IdentityError,
    IdentityRegistry,
    ServiceIdentity,
    canonical_request,
    sign_request,
)
from jeevs.security.quota import QuotaDecision, QuotaEnforcer

__all__ = [
    "AbacRule",
    "AccessController",
    "AccessRequest",
    "AuditEntry",
    "Decision",
    "IdentityError",
    "IdentityRegistry",
    "QuotaDecision",
    "QuotaEnforcer",
    "Role",
    "RoleRegistry",
    "SecureAuditLog",
    "ServiceIdentity",
    "canonical_request",
    "generate_ed25519_keypair",
    "hmac_sign",
    "hmac_verify",
    "sha256_hex",
    "sign_bytes",
    "sign_request",
    "verify_bytes",
]
