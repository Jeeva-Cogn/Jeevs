"""Firebase — the real implementation of the frozen ``FirebaseProvider``.

Two honest transports, chosen per operation:

- ``get_document`` is the Firestore REST API
  (``firestore.googleapis.com/v1/<resource-path>``) with an OAuth bearer
  token — a plain read, so REST is right.
- ``deploy`` is the ``firebase`` CLI through the governed terminal
  provider — Firebase deployments are a CLI workflow (build, upload,
  release) with no single REST equivalent, and pretending otherwise would
  fabricate an API. The terminal is injected, so deploys inherit the
  terminal's argv-only, timeout-bounded discipline.
"""

from __future__ import annotations

import httpx

from jeevs.cloud.rest import RestClient
from jeevs.plugins import ProviderResult
from jeevs.plugins.interfaces import TerminalProvider


class FirebaseClient:
    def __init__(self, project_id: str, *, access_token: str,
                 terminal: TerminalProvider,
                 base_url: str = "https://firestore.googleapis.com/v1",
                 client: httpx.AsyncClient | None = None) -> None:
        self._project_id = project_id
        self._terminal = terminal
        self._rest = RestClient(base_url, client=client, headers={
            "Authorization": f"Bearer {access_token}",
        })

    async def get_document(self, path: str) -> ProviderResult:
        """``path`` is relative to the project's default database, e.g.

        ``users/alovelace``."""
        resource = (f"projects/{self._project_id}/databases/(default)/"
                    f"documents/{path.lstrip('/')}")
        result = await self._rest.call(
            "GET", f"/{resource}", action=f"firebase.get_document {path}",
        )
        if not result.ok:
            return result
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"document {result.data.get('name', path)}",
            output=result.output,
            data={"fields": result.data.get("fields", {}),
                  "name": result.data.get("name", "")},
        )

    async def deploy(self, target: str) -> ProviderResult:
        run = await self._terminal.run((
            "firebase", "deploy",
            "--only", target,
            "--project", self._project_id,
            "--non-interactive",
        ))
        return ProviderResult(
            ok=run.ok, action=f"firebase.deploy {target}",
            summary=run.summary, output=run.output, data=run.data,
        )
