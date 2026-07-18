# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 1.0.0-rc1 | ✅ |
| < 1.0 (pre-release history) | ❌ |

## Reporting a vulnerability

**Do not open a public issue for security vulnerabilities.**

Please report suspected vulnerabilities privately through GitHub's private
vulnerability reporting on this repository:

1. Go to the repository's **Security** tab.
2. Click **Report a vulnerability** (Private vulnerability reporting).
3. Provide a description, reproduction steps, and impact assessment.

You can expect an acknowledgement of your report and, once triaged, a
coordinated disclosure timeline.

## What to include

- The affected component (e.g. `jeevs.security`, the API, a provider).
- Reproduction steps or a proof of concept.
- The impact (what an attacker could achieve).
- Any suggested remediation.

## Security posture

Jeevs ships automated security certification you can run yourself:

```bash
python -m jeevs.certification --select security
```

It verifies fail-closed RBAC/ABAC, Ed25519 signed-request verification,
tamper-evident audit-chain integrity, vault encryption-at-rest, and
fuzz/injection resistance of the sandboxed expression evaluator and cron
parser. Secret scanning runs over the source tree. Note the honest scope: the
dependency check is an **inventory, not a CVE scan** — pair it with your own
dependency-vulnerability tooling (e.g. `pip-audit`).
