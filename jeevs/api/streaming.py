"""Live event streaming — Server-Sent Events and WebSocket.

Both surfaces read the same :class:`EventStreamBridge` the platform
attaches to the OS event bus. A consumer catches up from the bounded ring
(``after_sequence``) then follows live events from a private queue; a slow
consumer only ever loses its own backlog, never the bus.

Authentication for streams is the API key as a query parameter
(``?token=…``): the ``EventSource`` and ``WebSocket`` browser APIs cannot
set an ``Authorization`` header, so the token rides the URL — over TLS in
production. ``read`` scope is required, same as any inspection route.
"""

from __future__ import annotations

import asyncio
import json

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import StreamingResponse

from jeevs.api.security import get_platform
from jeevs.platform import AuthError, Identity, JeevsPlatform

router = APIRouter(prefix="/events", tags=["streaming"])

_HEARTBEAT_SECONDS = 15.0


async def _authorize(platform: JeevsPlatform, token: str) -> Identity:
    identity = await platform.keys.verify(token)   # raises AuthError
    if not identity.allows("read"):
        raise AuthError("scope 'read' required for the event stream")
    return identity


async def _sse_body(request: Request, platform: JeevsPlatform,
                    after_sequence: int):
    bridge = platform.events
    queue = bridge.subscribe()
    try:
        # Catch-up: replay buffered events the client missed.
        for event in bridge.recent(after_sequence=after_sequence):
            yield f"id: {event.sequence}\ndata: {json.dumps(event.as_dict())}\n\n"
        while True:
            if await request.is_disconnected():
                break
            try:
                event = await asyncio.wait_for(queue.get(),
                                               timeout=_HEARTBEAT_SECONDS)
            except TimeoutError:
                yield ": heartbeat\n\n"     # keep the connection warm
                continue
            yield f"id: {event.sequence}\ndata: {json.dumps(event.as_dict())}\n\n"
    finally:
        bridge.unsubscribe(queue)


@router.get("/stream")
async def stream_sse(
    request: Request,
    token: str = Query(...),
    after_sequence: int = Query(0, ge=0),
) -> StreamingResponse:
    platform = get_platform(request)
    try:
        await _authorize(platform, token)
    except AuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    return StreamingResponse(
        _sse_body(request, platform, after_sequence),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.websocket("/ws")
async def stream_ws(
    websocket: WebSocket,
    token: str = Query(...),
    after_sequence: int = Query(0, ge=0),
) -> None:
    platform = get_platform(websocket)
    try:
        await _authorize(platform, token)
    except AuthError:
        await websocket.close(code=4401)      # policy-violation / unauthorized
        return
    await websocket.accept()
    bridge = platform.events
    queue = bridge.subscribe()
    try:
        for event in bridge.recent(after_sequence=after_sequence):
            await websocket.send_json(event.as_dict())
        while True:
            try:
                event = await asyncio.wait_for(queue.get(),
                                               timeout=_HEARTBEAT_SECONDS)
            except TimeoutError:
                await websocket.send_json({"kind": "heartbeat"})
                continue
            await websocket.send_json(event.as_dict())
    except WebSocketDisconnect:
        pass
    finally:
        bridge.unsubscribe(queue)
