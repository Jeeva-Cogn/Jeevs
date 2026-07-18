"""Security: issue a service identity, sign a request, verify it, check RBAC.

    python -m examples.security_signed_request
"""

from __future__ import annotations

from typing import Any


async def main() -> dict[str, Any]:
    from jeevs.persistence import InMemoryKeyValueStore
    from jeevs.security import (
        AccessController,
        AccessRequest,
        IdentityRegistry,
        RoleRegistry,
        sign_request,
    )

    kv = InMemoryKeyValueStore()
    identities = IdentityRegistry(kv, max_skew_seconds=30)
    identity, private_key = await identities.issue("ci-bot", roles=("deployer",))

    # The client signs a request with its private key.
    headers = sign_request(private_key, method="POST", path="/api/v1/deploys",
                           body=b'{"target":"prod"}')

    # The server authenticates the signature.
    authed = await identities.verify_request(
        identity.identity_id, method="POST", path="/api/v1/deploys",
        body=b'{"target":"prod"}', timestamp=headers["timestamp"],
        nonce=headers["nonce"], signature=headers["signature"])

    # RBAC authorizes the action.
    roles = RoleRegistry()
    roles.define_role("deployer", ("deploy:create",))
    roles.assign(identity.identity_id, "deployer")
    decision = AccessController(roles).authorize(
        AccessRequest(principal=identity.identity_id, action="deploy:create"))

    result = {"authenticated": authed.identity_id == identity.identity_id,
              "authorized": decision.allowed}
    print(f"authenticated={result['authenticated']} "
          f"authorized={result['authorized']}")
    return result


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
