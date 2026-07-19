# Infrastructure Connectivity — honest matrix

Phase 2 asks to connect real infrastructure **only where it exists** and to
report honestly when credentials are missing. This environment has none of the
external services, so every adapter correctly reports *unconfigured* — nothing
is faked. Reproduce with the availability probes.

| Service | Adapter (real) | Status here | To connect |
|---|---|---|---|
| Anthropic (model) | `jeevs.providers` | not configured | set `ANTHROPIC_API_KEY` |
| OpenAI-compatible | `jeevs.providers.OpenAICompatibleProvider` | not configured | base URL + key |
| GitHub | `jeevs.integrations.GitHubIntegration` | needs a token | PAT / app token |
| Slack | `jeevs.integrations.SlackIntegration` | needs a webhook | incoming-webhook URL |
| PostgreSQL | `jeevs.integrations.PostgresIntegration` | driver absent | `pip install 'psycopg[binary]'` + DSN |
| Redis | `jeevs.integrations.RedisIntegration` | driver absent | `pip install redis` + URL |
| HashiCorp Vault | `jeevs.enterprise.HashicorpVaultBackend` | SDK absent | `pip install hvac` + address/token |
| AWS Secrets Manager | `jeevs.enterprise.AwsSecretsManagerBackend` | SDK absent | `pip install boto3` + AWS creds |
| Azure Key Vault | `jeevs.enterprise.AzureKeyVaultBackend` | SDK absent | `pip install azure-keyvault-secrets azure-identity` |
| GCP Secret Manager | `jeevs.enterprise.GcpSecretManagerBackend` | SDK absent | `pip install google-cloud-secret-manager` |
| Voice (Whisper/Vosk/pyttsx3) | `jeevs.interface.voice_engines` | engines absent | install the engine (see voice guide) |
| GitLab / Jira / Linear / Teams / Discord / Calendar / Email / Docker / K8s / Terraform / Ansible / MySQL / Mongo / Supabase / Elasticsearch / Playwright / Figma / Notion / Confluence | documented adapter pattern | not shipped as a bundled client | same pattern as the shipped adapters (`docs/enterprise/integrations.md`) |
| OAuth2 / OIDC / SSO | `jeevs.security` identity + RBAC primitives | primitives real; IdP integration not bundled | plug an IdP over the identity layer |

**No connectivity is fabricated.** Where a service is present, the adapter uses
it for real; where it is not, the adapter says so and the platform continues
safely (the audit categorizes these as `requires_credentials`, not failures).
