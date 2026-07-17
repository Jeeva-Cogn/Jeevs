# Python SDK Guide

`jeevs.sdk.JeevsClient` is how a Python program drives Jeevs. One client
class, two modes, one async surface.

## Two modes

### Local mode — in-process, no server

Drive a `JeevsPlatform` directly. For scripts, notebooks, tests, and
embedding Jeevs inside a larger Python service.

```python
import asyncio
from jeevs.platform import JeevsPlatform
from jeevs.sdk import JeevsClient

async def main():
    platform = JeevsPlatform()            # SQLite backend; model from env
    await platform.start()
    try:
        client = JeevsClient.local(platform)
        report = await client.execute(
            statement="design and implement the invoices API",
            success_criteria=("route conforms: GET /api/v1/resource -> 200",),
            work_items=(
                {"specialist_id": "api-contract-architect",
                 "item_id": "contract",
                 "description": "design the invoices api contract"},
                {"specialist_id": "fastapi-runtime-specialist",
                 "item_id": "implement",
                 "description": "implement the routes per the contract",
                 "depends_on": ("contract",)},
            ),
        )
        print(report["outcome"], report["summary"])
    finally:
        await platform.stop()

asyncio.run(main())
```

### Remote mode — over the control plane

Talk to a running control plane over HTTP. The transport is an injected
`httpx.AsyncClient`, so the same client tests hermetically against the
in-process app and speaks to the real network unchanged.

```python
from jeevs.sdk import JeevsClient

async def main():
    async with JeevsClient(base_url="https://jeevs.example.com",
                           api_key="jvs_...") as client:
        report = await client.execute(
            statement="design and implement the invoices API",
            work_items=(...),
        )
        print(report["outcome"])
```

## The surface

Both modes expose the same async methods; all return plain JSON-safe dicts,
so a caller never depends on internal types.

| Method | Purpose |
|---|---|
| `execute(statement, *, success_criteria, constraints, project, work_items, wait=True, poll_interval, timeout)` | submit an objective; with `wait`, block until it concludes and return the report |
| `status(submission_id)` | current state/phase |
| `report(submission_id)` | the report, or `None` if not yet concluded |
| `pending_escalations()` | operator decisions awaiting resolution |
| `resolve_escalation(id, *, approved, resolver, note)` | settle one |
| `dashboard()` | the intelligence dashboard (markdown) |
| `analytics()` | structured analytics answers |
| `create_project(name, **fields)` / `create_session(project_id)` | manage work scopes |
| `stream_events(after_sequence=0)` | async iterator of events |

`execute(..., wait=True)` polls the submission until it concludes and
returns the report; on failure it returns `{"state": "failed", "error": …}`
rather than raising, so a caller inspects the outcome. Remote HTTP errors
(auth, scope, validation) raise `JeevsError` carrying `status_code` and the
server's detail.

## Streaming events

```python
async for event in client.stream_events():
    print(event["sequence"], event["name"], event["payload"])
```

In remote mode this follows the SSE stream indefinitely. In local mode it
replays the platform's buffered event ring and returns — a bounded,
terminating read suited to "what has happened so far".

## The `from jeevs import Prime` question

Jeevs' top-level package stays import-light on purpose: importing `jeevs`
does **not** pull in FastAPI, httpx, or the model SDKs, so the kernel
remains usable in minimal environments. The SDK therefore lives at its own
import path:

```python
from jeevs.sdk import JeevsClient      # the SDK
from jeevs.platform import JeevsPlatform
from jeevs.prime import Prime, Objective   # the frozen Prime contract
```

`Prime` is the frozen Executive Engineering Director; its public method is
`handle(objective) -> EngineeringReport`. The SDK's `execute()` is the
convenience layer over it (build the objective, submit, poll, return the
report). Use the SDK for applications; use `Prime` directly only when you
are composing your own platform.
