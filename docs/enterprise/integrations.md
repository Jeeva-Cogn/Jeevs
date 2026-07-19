# Tool integrations

Every external tool is an adapter behind one honest contract
(`jeevs.integrations.Integration`): configuration, a truthful health report,
and — via `resilient_call` — retries, timeouts, and telemetry for free
(composing the frozen hardening guards). An adapter never pretends to be
connected: with no credentials it reports `configured=False`; with a missing
SDK it raises an actionable `IntegrationError`.

## Shipped adapters (representative set)

| Adapter | Requires | Notes |
|---|---|---|
| `GitHubIntegration` | a token (httpx installed) | REST; `get_authenticated_user()` |
| `SlackIntegration` | an incoming-webhook URL | `post_message()` |
| `PostgresIntegration` | `pip install 'psycopg[binary]'` + DSN | `connect()` |
| `RedisIntegration` | `pip install redis` + URL | `client()` |

`available_integrations()` returns the honest health of each with default
(empty) configuration.

## Adding an integration

Every adapter follows the same shape, so GitLab, Bitbucket, Jira, Linear,
Microsoft Teams, Discord, Email, Google Calendar/Outlook, AWS/Azure/GCP,
Docker/Kubernetes/Terraform/Ansible, MySQL/MongoDB/Supabase/Elasticsearch,
Playwright/Chrome/Firefox/Edge, Figma/Notion/Confluence are each a copy of this
pattern with a different client:

```python
class MyIntegration:
    name = "mytool"
    def __init__(self, token: str = "", config=None): ...
    def configured(self) -> bool: ...       # real credential/SDK check
    def health(self) -> IntegrationHealth: ...  # honest, no fake reachability
    async def do_thing(self):
        if not self.configured():
            raise IntegrationError("mytool is not configured")
        ...
```

Wrap real calls in `resilient_call(fn, config=..., telemetry=...)` to inherit
retries, a timeout, and latency telemetry. Nothing here fabricates a
connection; adapters not yet shipped are documented as the same pattern, not
claimed as working.
