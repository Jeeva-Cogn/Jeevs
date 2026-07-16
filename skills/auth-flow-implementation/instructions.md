# Authentication Flow Implementation

## Purpose
Implement how callers prove identity — by established protocol and
maintained library, never by invention. The deliverable includes the
authenticated-context contract that authorization consumes.

## Scope
In: OIDC/OAuth2 flows, token issuance/verification/rotation/revocation,
password handling where unavoidable, session posture, service-to-service
identity.
Out: what callers may *do* (access-control-implementation), provider
provisioning (operator concern), transport security (SEC-10, platform).

## Standards
Binding rules: SEC-1..4, SEC-7 (`knowledge/standards/security-standards.md`);
Constitution Article II (`knowledge/dna/engineering-constitution.md`);
API-7 401/403 semantics (`knowledge/standards/fastapi-standards.md`);
changing provider/protocol is Type 1 (`knowledge/dna/decision-framework.md`).

## Patterns
- **OIDC Authorization Code + PKCE** for user-facing login; the app never
  sees the password. Validate `iss`, `aud`, `exp`, `nonce`; fetch keys from
  the provider's JWKS endpoint and honor rotation via cache-with-refetch on
  unknown `kid`.
- **Short-lived access + rotated refresh**: access tokens minutes-scale;
  refresh tokens rotated on use with reuse detection (a reused refresh
  token revokes the family).
- **Client Credentials for service-to-service**, one identity per service,
  scoped minimally (SEC-3).
- **Passwords only where they must exist**: argon2id or bcrypt via a
  maintained library; verify-then-rehash on parameter upgrades; uniform
  timing and uniform error ("invalid credentials") for unknown-user vs
  wrong-password.
- **The AuthContext contract**: verification produces one frozen object
  (`subject`, `scopes`, `token_id`, `expires_at`) injected via `Depends`;
  downstream code never touches raw tokens.

## Anti-patterns
- Hand-rolled JWT parsing/crypto, or `alg` taken from the token header
  without an allowlist.
- Long-lived bearer tokens with no revocation story.
- Tokens in URLs or logs (SEC-6) — headers/cookies only; log `token_id`,
  never the token.
- 200-with-error-body on failed auth; it is 401, envelope per API-7.
- Storing verification state (JWKS, revocation) per-worker without TTL —
  key rotation then breaks one worker at a time.

## Templates
```python
async def require_authenticated(
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
    verifier: TokenVerifier = Depends(get_verifier),
) -> AuthContext:
    try:
        return await verifier.verify(credentials.credentials)
    except TokenInvalid as exc:
        # uniform 401: no oracle about *why* verification failed
        raise UnauthenticatedError() from exc
```
Denial-path tests are part of the deliverable: absent header, malformed
token, expired token, wrong audience, revoked token — each proven 401 by
probe.

## Checklist
- [ ] Protocol flow implemented via a maintained library (SEC-7)
- [ ] `iss`/`aud`/`exp` validated; algorithm allowlisted
- [ ] Refresh rotation with reuse detection; revocation path tested
- [ ] Uniform 401s; no user-existence oracle in errors or timing
- [ ] No credential in code, config, logs, or fixtures (Article II)
- [ ] AuthContext contract documented for the authorization layer

## Validation
Probe evidence (api-endpoint gate): each denial path returns 401 with the
envelope; a valid token reaches a protected route; expiry and revocation
demonstrated by tests that advance/revoke and re-probe.

## Review
Judgment checks: enumerate what an attacker holding {an expired token, a
refresh token, the JWKS URL} can do — the answers must be "nothing new".
Is any error message telling an attacker which part failed? Does logout
actually revoke, or just delete a cookie?

## Failure modes
- Provider key rotation breaks verification → JWKS cache without
  unknown-`kid` refetch; fix the cache policy, not by pinning keys.
- Clock skew rejections at scale → bounded leeway (≤60s) on `exp`/`nbf`,
  never disabled validation.
- Refresh-token theft undetected → rotation-with-reuse-detection missing;
  this is the pattern, not an enhancement.
- "Temporary" auth bypass for testing reaches a shared branch → Article
  III/V violation; test paths use the dependency-override seam instead.
