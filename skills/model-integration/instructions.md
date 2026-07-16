# Model Integration

## Purpose
Wire LLM providers into systems defensively: one integration layer with
timeouts and bounded retries, structured output enforced by schema and
parsed like hostile input, tool calls plumbed only through governed paths.

## Scope
In: provider client wrappers, structured-output request/parse, tool-call
plumbing, failure taxonomy (timeout, rate limit, overload, malformed),
usage capture.
Out: prompt content (prompt-engineering), model selection (routing),
retrieval (retrieval-pipeline), agent orchestration (the OS owns it).

## Standards
Binding rules: PRM-5/8/10 (`knowledge/standards/prompt-standards.md`);
SEC-12 — model output is untrusted input
(`knowledge/standards/security-standards.md`); API-12 timeout discipline
(`knowledge/standards/fastapi-standards.md`); the claude-api reference is
consulted per integration, never recalled from memory.

## Patterns
- **One client wrapper per provider, one interface for consumers**: the
  application calls `complete(request: ModelRequest) -> ModelResult`; the
  wrapper owns auth (key from environment, SEC-1), explicit timeout,
  bounded retry with jittered backoff on retryable statuses only (429/5xx —
  never on 4xx semantics), and usage extraction into the ledger's shape.
- **Structured output via the provider's native mechanism** where offered
  (tool/schema-constrained output), and *always* validated after: parse
  into a pydantic model with `extra="forbid"`; the parse is the boundary
  (PRM-5). Provider-native constraints reduce malformed rates; they do not
  replace validation.
- **Malformed-output policy decided per call site**: retry-with-feedback
  (append the validation error, once), repair (deterministic fixups like
  code-fence stripping — documented), or fail loudly. Silent acceptance of
  almost-JSON is the named defect.
- **Tool calls are proposals, not executions** (PRM-8): the model returns
  intent; execution flows through the governed tool path (hooks, risk,
  escalation). The integration layer never holds an "execute whatever came
  back" branch.
- **Failure taxonomy as typed errors**: `ModelTimeout`, `ModelRateLimited
  (retry_after)`, `ModelOverloaded`, `ModelOutputInvalid(errors)` — so
  routing/fallback logic upstream can act (skip-model semantics) without
  string matching.
- **Record-and-replay tests**: contract tests run against recorded provider
  fixtures (raw wire shapes), so the suite is deterministic (TEST-5) and
  provider drift is caught by refreshing fixtures deliberately.

## Anti-patterns
- SDK calls scattered through features — every feature pays the defensive
  tax again, badly.
- Unbounded retries on rate limits — synchronized retry storms.
- `json.loads(response.text)` and hope — no schema, no boundary.
- Model output interpolated into SQL/shell/HTML — SEC-5 applies to it
  exactly as to user input.
- Pinning behavior to one model's quirks without recording the coupling
  (PRM-10).

## Templates
```python
class ModelResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parsed: InvoiceExtraction            # the call-site schema
    usage: TokenUsage                    # input/output tokens, for the ledger

async def complete_structured(req: ModelRequest, schema: type[BaseModel]):
    async with asyncio.timeout(settings.model_timeout_seconds):
        raw = await client.complete(req)          # wrapper: retries inside
    try:
        return schema.model_validate_json(raw.output_text)
    except ValidationError as exc:
        if req.repair_attempted:
            raise ModelOutputInvalid(exc.errors()) from exc
        return await complete_structured(req.with_feedback(exc), schema)
```

## Checklist
- [ ] All provider traffic through the one wrapper; keys from env only
- [ ] Explicit timeout + bounded, jittered, retryable-only retries
- [ ] Native structured output requested where available; validated always
- [ ] Malformed policy explicit per call site; no silent repair
- [ ] Tool intents routed to governed execution; no direct-exec branch
- [ ] Usage captured per call in ledger shape
- [ ] Recorded-fixture tests for success, malformed, timeout, 429 paths

## Validation
TEST_REPORT evidence: the fixture suite covering the failure taxonomy;
COMMAND evidence of the type/lint gates. For live verification, one real
call in a sandbox environment captured — never in unit CI.

## Review
Judgment checks: trace one model output to every place it lands — is each
consumer treating it as untrusted? What happens at exactly the timeout
boundary (partial stream, retry-after-success duplication)? Is any retry
non-idempotent from the caller's view?

## Failure modes
- Provider schema/API drift → recorded fixtures fail on refresh; update the
  wrapper once, consumers unchanged (the point of the layer).
- Cost spikes from retry storms → retry budget + circuit-open state on
  sustained 429/529 (resilience-patterns owns the breaker design).
- Prompt-injection-triggered tool calls → the governed path is the
  containment; verify the no-direct-exec property in review every time.
- Truncated outputs parsed as valid → max-token exhaustion checked before
  parse; truncation is `ModelOutputInvalid`, not a shorter answer.
