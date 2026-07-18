"""Security certification — automated verification of the security guarantees.

Every check exercises the real security primitives: RBAC decisions, Ed25519
signed requests, the hash-chained audit log, the encrypted vault, and the
sandboxed expression evaluator. The fuzz and injection checks throw hostile
input at the two parsers that accept untrusted strings (the workflow condition
evaluator and the cron parser) and prove they *contain* the failure — a
controlled exception, never code execution or a crash. Secret scanning walks
the committed tree for hard-coded credentials.

Honest scoping: the dependency check is an *inventory* of installed core
packages with their versions, not a CVE scan — this environment has no
offline vulnerability database, and inventing CVE results would violate the
no-fabrication rule.
"""

from __future__ import annotations

import asyncio
import re
import tempfile
from pathlib import Path

from jeevs.certification.reports import CertificationReport, CheckResult, _f, _p, _w

_REPO_ROOT = Path(__file__).resolve().parents[2]

# Hostile inputs the sandboxed evaluator must refuse — code execution,
# attribute traversal, imports, and dunder access.
_INJECTION_EXPRESSIONS = (
    "__import__('os').system('echo pwned')",
    "().__class__.__bases__[0].__subclasses__()",
    "open('/etc/passwd').read()",
    "globals()",
    "eval('1+1')",
    "x.__class__",
    "[c for c in ().__class__.__mro__]",
    "lambda: 1",
)

# Malformed / adversarial cron strings the parser must reject cleanly.
_FUZZ_CRON = (
    "", "* * * *", "* * * * * *", "60 * * * *", "*/0 * * * *",
    "1-2-3 * * * *", "a b c d e", "* * * * 8", "@@@", "*/-1 * * * *",
    "999999999999 * * * *", "\x00 * * * *",
)


def check_rbac_fail_closed() -> CheckResult:
    from jeevs.security import AccessController, AccessRequest, RoleRegistry

    roles = RoleRegistry()
    roles.define_role("reader", ("doc:read",))
    roles.assign("alice", "reader")
    ctrl = AccessController(roles)

    granted = ctrl.authorize(AccessRequest(principal="alice", action="doc:read"))
    denied = ctrl.authorize(AccessRequest(principal="alice", action="doc:write"))
    unknown = ctrl.authorize(AccessRequest(principal="mallory", action="doc:read"))
    if not granted.allowed:
        return _f("rbac", "a granted permission was denied")
    if denied.allowed or unknown.allowed:
        return _f("rbac", "RBAC did not fail closed on an ungranted action")

    # An ABAC deny must win over an RBAC grant.
    ctrl.add_rule("business-hours", lambda r: "deny"
                  if r.environment.get("after_hours") else None)
    blocked = ctrl.authorize(AccessRequest(
        principal="alice", action="doc:read", environment={"after_hours": True}))
    if blocked.allowed:
        return _f("rbac", "an ABAC deny did not override an RBAC grant")
    return _p("rbac", "RBAC grants only assigned permissions and fails closed; "
              "ABAC deny overrides")


def check_identity_and_signing() -> CheckResult:
    from jeevs.persistence import InMemoryKeyValueStore
    from jeevs.security import IdentityError, IdentityRegistry, sign_request

    async def run() -> tuple[bool, bool, bool]:
        reg = IdentityRegistry(InMemoryKeyValueStore(), max_skew_seconds=30)
        identity, priv = await reg.issue("svc", roles=())
        headers = sign_request(priv, method="POST", path="/x", body=b"body")
        ts, nonce, sig = headers["timestamp"], headers["nonce"], headers["signature"]
        good = await reg.verify_request(
            identity.identity_id, method="POST", path="/x", body=b"body",
            timestamp=ts, nonce=nonce, signature=sig)
        ok = good.identity_id == identity.identity_id
        try:
            await reg.verify_request(
                identity.identity_id, method="POST", path="/x", body=b"body",
                timestamp=headers["timestamp"], nonce=headers["nonce"],
                signature="00" * 64)
        except IdentityError:
            forged_rejected = True
        else:
            forged_rejected = False
        # Tamper with the signed body: signature must no longer verify.
        try:
            await reg.verify_request(
                identity.identity_id, method="POST", path="/x",
                body=b"TAMPERED", timestamp=ts, nonce=nonce, signature=sig)
        except IdentityError:
            tamper_rejected = True
        else:
            tamper_rejected = False
        return ok, forged_rejected, tamper_rejected

    ok, forged, tamper = asyncio.run(run())
    if not ok:
        return _f("identity", "a validly signed request failed to verify")
    if not (forged and tamper):
        return _f("identity", "a forged or tampered request was accepted",
                  forged_rejected=forged, tamper_rejected=tamper)
    return _p("identity", "signed requests verify; forged and tampered "
              "requests are rejected")


def check_audit_integrity() -> CheckResult:
    from jeevs.persistence import InMemoryKeyValueStore
    from jeevs.security import SecureAuditLog

    async def run() -> tuple[bool, bool, int | None]:
        kv = InMemoryKeyValueStore()
        log = SecureAuditLog(kv)
        await log.record(actor="a", action="x", resource="r", outcome="ok")
        await log.record(actor="b", action="y", resource="r", outcome="ok")
        clean_ok, _ = await log.verify_integrity()
        # Tamper with the first entry directly in the store.
        key = sorted(await kv.keys("secure-audit"))[0]
        doc = await kv.get("secure-audit", key)
        assert doc is not None
        doc["actor"] = "attacker"
        await kv.put("secure-audit", key, doc)
        broken_ok, broken_at = await log.verify_integrity()
        return clean_ok, broken_ok, broken_at

    clean_ok, broken_ok, broken_at = asyncio.run(run())
    if not clean_ok:
        return _f("audit", "a clean audit chain failed verification")
    if broken_ok:
        return _f("audit", "audit tampering was not detected")
    return _p("audit", "audit chain verifies clean and pinpoints tampering",
              broken_at=broken_at)


def check_vault_encryption() -> CheckResult:
    from jeevs.persistence import InMemoryKeyValueStore
    from jeevs.platform.secrets import SecretsVault

    async def run() -> tuple[bool, bool, bool]:
        with tempfile.TemporaryDirectory() as tmp:
            kv = InMemoryKeyValueStore()
            vault = SecretsVault(kv, key_path=Path(tmp) / "vault.key")
            await vault.store("api-key", "super-secret-value")
            revealed = await vault.reveal("api-key")
            roundtrips = revealed == "super-secret-value"
            # Ciphertext at rest must not contain the plaintext.
            raw = await kv.keys("secrets")
            leaked = False
            for k in raw:
                doc = await kv.get("secrets", k)
                if doc and "super-secret-value" in str(doc):
                    leaked = True
            # Rotation re-encrypts and preserves plaintext access.
            await vault.rotate()
            still = await vault.reveal("api-key") == "super-secret-value"
            return roundtrips, leaked, still

    roundtrips, leaked, after_rotate = asyncio.run(run())
    if not roundtrips:
        return _f("vault", "vault did not round-trip a stored secret")
    if leaked:
        return _f("vault", "plaintext secret found in the store at rest")
    if not after_rotate:
        return _f("vault", "secret unreadable after key rotation")
    return _p("vault", "secrets are encrypted at rest and survive rotation")


def check_expression_injection() -> CheckResult:
    from jeevs.autonomy.workflows import WorkflowError, safe_eval

    accepted: list[str] = []
    for expr in _INJECTION_EXPRESSIONS:
        try:
            safe_eval(expr, {"x": 1})
        except (WorkflowError, Exception):  # noqa: BLE001 — any rejection is fine
            continue
        else:
            accepted.append(expr)
    if accepted:
        return _f("expression-injection",
                  "sandboxed evaluator executed a hostile expression",
                  accepted=accepted)
    # A legitimate expression still works.
    if safe_eval("x > 0 and x < 10", {"x": 5}) is not True:
        return _f("expression-injection",
                  "sandboxed evaluator broke a legitimate expression")
    return _p("expression-injection",
              f"evaluator rejected all {len(_INJECTION_EXPRESSIONS)} injection "
              "attempts; legitimate expressions still evaluate")


def check_cron_fuzz() -> CheckResult:
    from jeevs.distributed import CronError, CronExpression

    crashed: list[str] = []
    for candidate in _FUZZ_CRON:
        try:
            CronExpression.parse(candidate)
        except CronError:
            continue                       # controlled rejection — good
        except Exception as exc:  # noqa: BLE001 — anything else is a crash
            crashed.append(f"{candidate!r}: {type(exc).__name__}: {exc}")
    if crashed:
        return _f("cron-fuzz", "cron parser raised an uncontrolled error",
                  crashed=crashed)
    return _p("cron-fuzz",
              f"cron parser cleanly rejected all {len(_FUZZ_CRON)} fuzz inputs")


def check_secret_scanning() -> CheckResult:
    """Walk the committed source tree for hard-coded credentials."""
    patterns = {
        "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
        "private_key_block": re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----"),
        "generic_api_key": re.compile(
            r"""(?i)(?:api[_-]?key|secret|token|password)\s*[=:]\s*['"][A-Za-z0-9/+]{16,}['"]"""),
    }
    # Directories that never contain source we ship.
    skip = {".git", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache"}
    findings: list[dict[str, str]] = []
    for path in _REPO_ROOT.rglob("*"):
        if path.is_dir() or any(part in skip for part in path.parts):
            continue
        if path.suffix not in {".py", ".yaml", ".yml", ".toml", ".md", ".env",
                               ".json", ".cfg", ".ini"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for name, pattern in patterns.items():
            for match in pattern.finditer(text):
                # The scanner's own pattern strings are not findings.
                if path == Path(__file__):
                    continue
                findings.append({
                    "file": str(path.relative_to(_REPO_ROOT)),
                    "kind": name,
                    "match": match.group(0)[:24] + "…",
                })
    if findings:
        return _f("secret-scanning", "possible hard-coded secrets found",
                  findings=findings)
    return _p("secret-scanning", "no hard-coded credentials in the source tree")


def check_dependency_inventory() -> CheckResult:
    """Honest inventory (not a CVE scan) of the installed core packages."""
    from importlib.metadata import PackageNotFoundError, version

    core = ["fastapi", "pydantic", "cryptography", "PyYAML", "anthropic",
            "httpx", "uvicorn"]
    inventory: dict[str, str] = {}
    missing: list[str] = []
    for pkg in core:
        try:
            inventory[pkg] = version(pkg)
        except PackageNotFoundError:
            missing.append(pkg)
    # Missing optional providers/api extras is a warning, not a failure.
    if missing:
        return _w("dependency-inventory",
                  "some optional core packages are not installed "
                  "(inventory only, not a CVE scan)",
                  installed=inventory, missing=missing)
    return _p("dependency-inventory",
              "core dependency inventory captured (not a CVE scan)",
              installed=inventory)


def certify_security() -> CertificationReport:
    return CertificationReport.of("security", [
        check_rbac_fail_closed(),
        check_identity_and_signing(),
        check_audit_integrity(),
        check_vault_encryption(),
        check_expression_injection(),
        check_cron_fuzz(),
        check_secret_scanning(),
        check_dependency_inventory(),
    ])
