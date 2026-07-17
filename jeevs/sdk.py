"""The Jeevs Python SDK — one client, two modes, against the same platform.

``JeevsClient`` is how a program drives Jeevs:

- **Remote mode** (``JeevsClient(base_url=..., api_key=...)``) talks to a
  running control plane over HTTP with an injected :class:`httpx.AsyncClient`
  transport, so it is testable against the in-process app and identical in
  shape to the real network client.
- **Local mode** (``JeevsClient.local(...)``) drives an in-process
  :class:`JeevsPlatform` directly — the same operations without a server,
  for scripts, notebooks, and tests.

Both modes expose the same async surface: submit an objective and await its
report, resolve escalations, read the dashboard and analytics, manage
projects/sessions, and stream events. The methods return plain dicts —
the platform's JSON-safe shapes — so a caller never depends on internal
types.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from jeevs.organization import work_item_for
from jeevs.platform import JeevsPlatform
from jeevs.prime import Objective, WorkItem


class JeevsError(RuntimeError):
    """A control-plane call failed; carries the status and server detail."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"HTTP {status_code}: {detail}")


def build_objective(platform: JeevsPlatform, *, statement: str,
                    success_criteria: tuple[str, ...] = (),
                    constraints: tuple[str, ...] = (),
                    project: str = "",
                    work_items: tuple[dict[str, Any], ...] = ()) -> Objective:
    """Assemble an :class:`Objective` from a plain spec, routing each work

    item through the organization exactly as the API does."""
    items: list[WorkItem] = []
    for item in work_items:
        items.append(work_item_for(
            platform.org, item["specialist_id"], item["item_id"],
            item["description"], depends_on=tuple(item.get("depends_on", ())),
        ))
    return Objective(
        statement=statement, success_criteria=success_criteria,
        constraints=constraints, work_items=tuple(items), project=project,
    )


class _RemoteClient:
    """HTTP-backed operations against a running control plane."""

    def __init__(self, base_url: str, api_key: str,
                 http: httpx.AsyncClient | None = None) -> None:
        self._base = base_url.rstrip("/")
        self._http = http or httpx.AsyncClient(timeout=60.0)
        self._headers = {"Authorization": f"Bearer {api_key}"}

    async def _request(self, method: str, path: str,
                       **kwargs: Any) -> dict[str, Any]:
        response = await self._http.request(
            method, f"{self._base}{path}", headers=self._headers, **kwargs)
        if response.status_code >= 300:
            detail = response.text
            with contextlib.suppress(json.JSONDecodeError, ValueError,
                                     AttributeError):
                detail = response.json().get("detail", detail)
            raise JeevsError(response.status_code, detail)
        return response.json() if response.content else {}

    async def submit(self, body: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/directives", json=body)

    async def status(self, submission_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/directives/{submission_id}")

    async def report(self, submission_id: str) -> dict[str, Any]:
        return await self._request(
            "GET", f"/api/v1/directives/{submission_id}/report")

    async def call(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        return await self._request(method, path, **kwargs)

    async def stream_events(self, after_sequence: int = 0
                            ) -> AsyncIterator[dict[str, Any]]:
        token = self._headers["Authorization"][len("Bearer "):]
        url = f"{self._base}/api/v1/events/stream"
        async with self._http.stream(
            "GET", url, params={"token": token, "after_sequence": after_sequence},
        ) as response:
            if response.status_code >= 300:
                raise JeevsError(response.status_code, await response.aread())
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    yield json.loads(line[len("data: "):])

    async def aclose(self) -> None:
        await self._http.aclose()


class JeevsClient:
    """The public SDK client. Construct for remote mode; use

    :meth:`local` for in-process mode."""

    def __init__(self, *, base_url: str, api_key: str,
                 http: httpx.AsyncClient | None = None) -> None:
        self._remote = _RemoteClient(base_url, api_key, http)
        self._platform: JeevsPlatform | None = None

    @classmethod
    def local(cls, platform: JeevsPlatform) -> JeevsClient:
        """An in-process client over an already-started platform."""
        client = cls.__new__(cls)
        client._remote = None
        client._platform = platform
        return client

    @property
    def is_local(self) -> bool:
        return self._platform is not None

    # -- directives ------------------------------------------------------------------

    async def execute(self, *, statement: str,
                      success_criteria: tuple[str, ...] = (),
                      constraints: tuple[str, ...] = (),
                      project: str = "",
                      work_items: tuple[dict[str, Any], ...] = (),
                      wait: bool = True,
                      poll_interval: float = 0.1,
                      timeout: float = 300.0) -> dict[str, Any]:
        """Submit an objective. With ``wait`` (default), block until it

        concludes and return its report; otherwise return the acceptance."""
        body = {
            "statement": statement,
            "success_criteria": list(success_criteria),
            "constraints": list(constraints),
            "project": project,
            "work_items": list(work_items),
        }
        if self._platform is not None:
            objective = build_objective(
                self._platform, statement=statement,
                success_criteria=success_criteria, constraints=constraints,
                project=project, work_items=work_items,
            )
            submission = self._platform.submit(objective)
            submission_id = submission.submission_id
        else:
            accepted = await self._remote.submit(body)
            submission_id = accepted["submission_id"]

        if not wait:
            return {"submission_id": submission_id, "state": "running"}
        return await self._await_report(submission_id, poll_interval, timeout)

    async def _await_report(self, submission_id: str, poll_interval: float,
                            timeout: float) -> dict[str, Any]:
        elapsed = 0.0
        while True:
            status = await self.status(submission_id)
            if status["state"] in ("concluded", "failed"):
                if status["state"] == "failed":
                    return {"submission_id": submission_id, "state": "failed",
                            "error": status.get("error", "")}
                return await self.report(submission_id)
            if elapsed >= timeout:
                raise TimeoutError(
                    f"directive {submission_id} did not conclude in {timeout}s")
            await asyncio.sleep(poll_interval)
            elapsed += poll_interval

    async def status(self, submission_id: str) -> dict[str, Any]:
        if self._platform is not None:
            return self._platform.submission_status(submission_id)
        return await self._remote.status(submission_id)

    async def report(self, submission_id: str) -> dict[str, Any] | None:
        if self._platform is not None:
            return self._platform.submission_report(submission_id)
        return await self._remote.report(submission_id)

    # -- escalations -----------------------------------------------------------------

    async def pending_escalations(self) -> list[dict[str, Any]]:
        if self._platform is not None:
            return self._platform.pending_escalations()
        return (await self._remote.call("GET", "/api/v1/escalations"))["escalations"]

    async def resolve_escalation(self, escalation_id: str, *, approved: bool,
                                 resolver: str = "sdk", note: str = ""
                                 ) -> dict[str, Any]:
        if self._platform is not None:
            return self._platform.resolve_escalation(
                escalation_id, approved=approved,
                resolver=f"operator:{resolver}", note=note)
        return await self._remote.call(
            "POST", f"/api/v1/escalations/{escalation_id}/resolve",
            json={"approved": approved, "note": note})

    # -- intelligence ------------------------------------------------------------------

    async def dashboard(self) -> str:
        if self._platform is not None:
            return self._platform.dashboard()
        response = await self._remote.call("GET", "/api/v1/intelligence/dashboard")
        return response if isinstance(response, str) else json.dumps(response)

    async def analytics(self) -> dict[str, Any]:
        if self._platform is not None:
            engine = self._platform.analytics()
            return {
                "token_consumers": engine.token_consumers(),
                "slowest_directives": engine.slowest_directives(),
                "skill_usage": engine.skill_usage(),
                "plugin_failures": engine.plugin_failures(),
            }
        return await self._remote.call("GET", "/api/v1/intelligence/analytics")

    # -- projects / sessions -----------------------------------------------------------

    async def create_project(self, name: str, **fields: Any) -> dict[str, Any]:
        if self._platform is not None:
            return await self._platform.projects.create(name, **fields)
        return await self._remote.call("POST", "/api/v1/projects",
                                       json={"name": name, **fields})

    async def create_session(self, project_id: str) -> dict[str, Any]:
        if self._platform is not None:
            return await self._platform.sessions.create(project_id)
        return await self._remote.call("POST", "/api/v1/sessions",
                                       json={"project_id": project_id})

    # -- events ------------------------------------------------------------------------

    async def stream_events(self, after_sequence: int = 0
                            ) -> AsyncIterator[dict[str, Any]]:
        """Live events. Local mode replays the buffered ring (a bounded,

        terminating read); remote mode follows the SSE stream."""
        if self._platform is not None:
            for event in self._platform.events.recent(after_sequence=after_sequence):
                yield event.as_dict()
            return
        async for event in self._remote.stream_events(after_sequence):
            yield event

    async def aclose(self) -> None:
        if self._remote is not None:
            await self._remote.aclose()

    async def __aenter__(self) -> JeevsClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()
