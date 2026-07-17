"""RBAC and ABAC access control."""

from jeevs.security import AccessController, AccessRequest, RoleRegistry


def registry() -> RoleRegistry:
    r = RoleRegistry()
    r.define_role("viewer", ("project:read", "artifact:read"))
    r.define_role("operator", ("project:read", "project:execute"))
    r.define_role("admin", ("*:*",))
    return r


# -- RBAC -----------------------------------------------------------------------

def test_role_grants_permission() -> None:
    r = registry()
    r.assign("alice", "viewer")
    assert r.can("alice", "project:read") is True
    assert r.can("alice", "project:execute") is False


def test_wildcard_permission() -> None:
    r = registry()
    r.assign("root", "admin")
    assert r.can("root", "anything:destroy") is True


def test_multiple_roles_union() -> None:
    r = registry()
    r.assign("bob", "viewer")
    r.assign("bob", "operator")
    assert r.can("bob", "project:execute") is True
    assert r.can("bob", "artifact:read") is True


def test_revoke() -> None:
    r = registry()
    r.assign("alice", "operator")
    r.revoke("alice", "operator")
    assert r.can("alice", "project:execute") is False


def test_resource_wildcard() -> None:
    r = RoleRegistry()
    r.define_role("project-admin", ("project:*",))
    r.assign("p", "project-admin")
    assert r.can("p", "project:delete") is True
    assert r.can("p", "secret:read") is False


# -- ABAC + combined ------------------------------------------------------------

def test_abac_deny_overrides_rbac() -> None:
    r = registry()
    r.assign("alice", "admin")            # RBAC would allow everything
    controller = AccessController(r)

    def business_hours_only(req: AccessRequest) -> str | None:
        if req.environment.get("after_hours"):
            return "deny"
        return None

    controller.add_rule("business-hours", business_hours_only)
    # Within hours: allowed.
    ok = controller.authorize(AccessRequest("alice", "project:delete"))
    assert ok.allowed is True
    # After hours: ABAC denies despite admin.
    denied = controller.authorize(AccessRequest(
        "alice", "project:delete", environment={"after_hours": True}))
    assert denied.allowed is False
    assert "ABAC" in denied.reason


def test_combined_requires_rbac_grant() -> None:
    r = registry()
    r.assign("alice", "viewer")
    controller = AccessController(r)
    # No ABAC deny, but RBAC does not grant execute.
    decision = controller.authorize(AccessRequest("alice", "project:execute"))
    assert decision.allowed is False
    assert "no role grants" in decision.reason


def test_abac_on_resource_attributes() -> None:
    r = registry()
    r.assign("alice", "operator")
    controller = AccessController(r)

    def own_projects_only(req: AccessRequest) -> str | None:
        if req.resource_attrs.get("owner") != req.principal:
            return "deny"
        return None

    controller.add_rule("ownership", own_projects_only)
    mine = AccessRequest("alice", "project:read",
                         resource_attrs={"owner": "alice"})
    theirs = AccessRequest("alice", "project:read",
                           resource_attrs={"owner": "bob"})
    assert controller.permitted(mine) is True
    assert controller.permitted(theirs) is False
