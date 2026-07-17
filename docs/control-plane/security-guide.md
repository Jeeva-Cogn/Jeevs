# Security Guide

The control plane is the point where Jeevs becomes reachable from outside
the process, so its security properties are structural, not advisory. This
guide states them and shows where each is enforced in code.

## Identity: keys are never stored

`jeevs.platform.auth.ApiKeyService` issues keys of the form
`jvs_<key_id>_<secret>`, where the secret is 32 bytes of URL-safe
randomness. **Only the SHA-256 digest of the secret is stored**; the
plaintext exists exactly once, in the issuance response. Verification hashes
the presented secret and compares in constant time
(`hmac.compare_digest`). Hashing a high-entropy random token with a fast
hash is the right choice here — there is nothing to brute-force offline, and
a slow KDF would only tax every request.

Keys carry scopes (`read` < `execute` < `manage` < `admin`, with `admin`
implying all). Authorization is checked per route by the `require(scope)`
dependency; an under-scoped request gets `403` naming the scope. Revocation
is immediate — a revoked key fails verification on its next use.

### Bootstrap without a backdoor

The first key must come from somewhere. `POST /admin/keys` is open **only
while no key exists**; the moment one does, it requires `admin`. This is the
standard first-run pattern made explicit and self-closing, not a permanent
hole.

## Secrets: encrypted, rotatable, never exposed

`jeevs.platform.secrets.SecretsVault` encrypts every secret with **Fernet**
(AES-128-CBC + HMAC-SHA256, from the `cryptography` package). Per SEC-7,
the cryptography is a vetted library, never hand-rolled. The vault key lives
in a `0600` file under the state directory (or is injected for deployments
with an external KMS); ciphertext lives in the persistence layer, so the
database alone reveals nothing.

Three exposure rules are structural:

1. **`inventory()` returns names and metadata only** — never values. It is
   the only listing operation.
2. **There is no HTTP route that returns a secret value.** The vault's
   `reveal()` is reachable only from in-process composition (building a
   provider client). An HTTP client attempting to read a secret value hits
   a route that does not exist (`405`/`404`), because the route was never
   written — a guarantee by construction, not by permission.
3. **Rotation re-encrypts everything under a fresh key** and atomically
   replaces the key file; the old key never coexists with new state. A
   rotation that cannot decrypt an entry aborts before writing anything.

Secret values never enter the audit log, event stream, or any response
body. The audit records for `secret.store` carry the provider name, never
the value.

## Audit: every authorized mutation is recorded

`jeevs.platform.auth.AuditLog` appends a record — actor, action, resource,
outcome, timestamp — for every authenticated mutation (key issuance and
revocation, secret writes/rotations/deletes, settings changes, project
lifecycle, directive submission, escalation resolution). Records are
append-only and chronologically keyed. Reading the audit log requires
`admin`.

## Governance is not bypassed by the API

The control plane adds a network surface; it does not add authority. Every
directive still runs through Prime's frozen pipeline, every specialist
capability call still passes the fail-closed `PRE_TOOL_USE` governance
chain carrying the specialist's identity, and every escalation still
requires an external resolver — the API records the resolver as
`operator:<key-name>`, so the OS's `SelfResolutionError` guard sees a
genuine human authority and Prime can never approve its own escalations.
The API is a client of the OS, subject to the same governance as any other
client.

## Workspace isolation

Specialist filesystem and terminal access is jailed to a workspace by the
plugin runtime's real providers (`WorkspaceFilesystem` rejects paths outside
its root; `LocalTerminal` runs argument vectors only, with a timeout and
bounded output). The platform gives each deployment a workspace under its
state directory; capability bundles are constructed against it. Cloud
clients are similarly scoped — the GitHub client, for instance, is bound to
one `owner/name` repository, not an account.

## Transport and streaming

- Run the control plane behind TLS. The bearer token authenticates every
  request; streaming endpoints take it as a `?token=` query parameter
  because the browser `EventSource`/`WebSocket` APIs cannot set headers — so
  those URLs must travel over TLS, where the query string is encrypted.
- The event stream carries OS events (directive lifecycle, step outcomes).
  It requires `read` scope and never includes secret values; event payloads
  are the same JSON-safe projections the intelligence layer records.
- A slow or malicious stream consumer cannot back-pressure the OS: each
  consumer has a bounded queue with drop-oldest semantics, so the event bus
  is never blocked by a reader.

## Denial and failure posture

- **Fail closed.** Governance hooks that error deny the action. A missing
  credential produces a failed result naming the gap, not a silent success.
- **Failures are results.** Providers and bundles return failure as data,
  so a flaky external service degrades a directive honestly (with evidence
  of the failure) rather than crashing a specialist or corrupting a report.
- **No fabricated evidence.** A specialist cannot claim success it cannot
  back; the executor raises on an unbacked claim, and gates reject unbacked
  verification results. The network surface does not change this.

## Deployment checklist

- [ ] Serve behind TLS; never expose the plain HTTP port publicly.
- [ ] Issue the bootstrap `admin` key from a trusted network, then restrict
      key issuance to `admin`.
- [ ] Store provider credentials in the vault, not in environment variables
      on a shared host, once the platform is running (the vault key file
      itself must be protected — `0600`, or an injected KMS key).
- [ ] Grant each integration the narrowest scope that works (`read` for
      dashboards, `execute` for submitters, `manage`/`admin` sparingly).
- [ ] Rotate the vault key on a schedule and after any suspected exposure.
- [ ] Ship the audit log to durable storage; review `admin`-scoped actions.
