"""Real cloud provider integration — the frozen contracts, finally served.

Phase 3C drew the line honestly: cloud providers were "contracts with test
fakes until their credentials and environments exist". Phase 4 supplies
the real clients, still under the same honesty rule — every method is a
documented platform API fact, failures are results (never exceptions), and
transports are injected so everything is testable without credentials:

- :mod:`.github` — the ``GitHubProvider`` contract over the GitHub REST
  API, scoped to one repository.
- :mod:`.supabase` / :mod:`.firebase` — their frozen contracts over
  PostgREST and the Firestore REST API (Firebase deploys go through the
  official CLI via the governed terminal — that *is* the supported
  surface).
- :mod:`.clis` — AWS/Azure/Google Cloud ``invoke`` through the official
  CLIs (SEC-7: request signing is never hand-rolled), argv-only through
  the injected terminal provider.
- :mod:`.platforms` — Cloudflare, Railway, Render, Vercel, Netlify, Neon.
- :mod:`.registry` — validated composition: implementations are checked
  against the frozen provider protocols before anything can use them,
  with plugin-runtime-grade availability honesty.
"""

from jeevs.cloud.clis import AwsCli, AzureCli, GcloudCli
from jeevs.cloud.firebase import FirebaseClient
from jeevs.cloud.github import GitHubClient
from jeevs.cloud.platforms import (
    CloudflareClient,
    NeonClient,
    NetlifyClient,
    RailwayClient,
    RenderClient,
    VercelClient,
)
from jeevs.cloud.registry import (
    PLATFORM_PROVIDERS,
    CloudProviderRegistry,
    CloudRegistrationError,
)
from jeevs.cloud.rest import RestClient
from jeevs.cloud.supabase import SupabaseClient

__all__ = [
    "PLATFORM_PROVIDERS",
    "AwsCli",
    "AzureCli",
    "CloudProviderRegistry",
    "CloudRegistrationError",
    "CloudflareClient",
    "FirebaseClient",
    "GcloudCli",
    "GitHubClient",
    "NeonClient",
    "NetlifyClient",
    "RailwayClient",
    "RenderClient",
    "RestClient",
    "SupabaseClient",
    "VercelClient",
]
