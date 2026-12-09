"""
HospitalOps AI — live event WebSocket (/api/v1/live/ws).

Browsers cannot set an Authorization header on a WebSocket, and a token in
the URL ends up in proxy logs, so the client sends it as the first message:

    {"type": "auth", "token": "<access token>"}

The server answers {"type": "ready"} and then streams events from the
in-process hub (see app.services.live_events). Users without the
alerts.read permission are closed with code 4403; a bad or missing token
gets 4401.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPAuthorizationCredentials

from app.api.dependencies import (
    get_current_user,
    get_optional_database,
    get_optional_user_repository,
)
from app.core.security import get_permissions_for_role
from app.services.live_events import hub

logger = logging.getLogger(__name__)

router = APIRouter()

AUTH_TIMEOUT_SECONDS = 10.0
PING_SECONDS = 25.0


async def _authenticate(websocket: WebSocket) -> Any | None:
    try:
        first = await asyncio.wait_for(websocket.receive_json(), timeout=AUTH_TIMEOUT_SECONDS)
    except (TimeoutError, ValueError, WebSocketDisconnect):
        return None
    if (
        not isinstance(first, dict)
        or first.get("type") != "auth"
        or not isinstance(first.get("token"), str)
    ):
        return None
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=first["token"])
    repo = get_optional_user_repository(await get_optional_database())
    try:
        return await get_current_user(creds, repo)
    except HTTPException:
        return None


@router.websocket("/ws")
async def live_feed(websocket: WebSocket) -> None:
    await websocket.accept()
    user = await _authenticate(websocket)
    if user is None:
        await websocket.close(code=4401, reason="Not authenticated")
        return
    if "alerts.read" not in get_permissions_for_role(user.role):
        await websocket.close(code=4403, reason="Not allowed")
        return

    queue = hub.subscribe()
    await websocket.send_json({"type": "ready", "subscribers": hub.subscriber_count})

    async def drain_client() -> None:
        # We ignore client messages after auth; this only notices a disconnect.
        while True:
            await websocket.receive_text()

    reader = asyncio.create_task(drain_client())
    try:
        while not reader.done():
            try:
                event = await asyncio.wait_for(queue.get(), timeout=PING_SECONDS)
            except TimeoutError:
                event = {"type": "ping"}
            await websocket.send_json(event)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        hub.unsubscribe(queue)
        reader.cancel()
        with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
            await reader
