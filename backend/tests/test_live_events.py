"""Live event hub and the /api/v1/live/ws WebSocket feed."""

import asyncio
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.security import create_access_token
from app.main import app
from app.services.live_events import QUEUE_SIZE, LiveHub, hub


async def test_hub_delivers_to_every_subscriber_and_cleans_up() -> None:
    h = LiveHub()
    a, b = h.subscribe(), h.subscribe()
    assert h.publish("alert.acknowledged", alert_id="ALT-1") == 2
    for q in (a, b):
        event = q.get_nowait()
        assert event["type"] == "alert.acknowledged"
        assert event["alert_id"] == "ALT-1"
        assert "at" in event
    h.unsubscribe(a)
    assert h.subscriber_count == 1


async def test_slow_subscriber_keeps_newest_events() -> None:
    h = LiveHub()
    q = h.subscribe()
    for i in range(QUEUE_SIZE + 5):
        h.publish("tick", n=i)
    assert q.qsize() == QUEUE_SIZE
    assert q.get_nowait()["n"] == 5  # the five oldest were dropped


async def test_publish_from_another_thread_reaches_the_loop() -> None:
    h = LiveHub()
    q = h.subscribe()
    await asyncio.to_thread(h.publish, "from.thread")
    event = await asyncio.wait_for(q.get(), timeout=1)
    assert event["type"] == "from.thread"


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _wait_for_subscriber(count: int) -> None:
    deadline = time.monotonic() + 2
    while hub.subscriber_count < count and time.monotonic() < deadline:
        time.sleep(0.01)


def test_ws_rejects_a_bad_token(client: TestClient) -> None:
    with client.websocket_connect("/api/v1/live/ws") as ws:
        ws.send_json({"type": "auth", "token": "not-a-jwt"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 4401


def test_ws_requires_auth_as_the_first_message(client: TestClient) -> None:
    with client.websocket_connect("/api/v1/live/ws") as ws:
        ws.send_json({"type": "hello"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 4401


def test_ws_streams_published_events(client: TestClient) -> None:
    token = create_access_token(subject="usr_admin", role="ADMIN")
    before = hub.subscriber_count
    with client.websocket_connect("/api/v1/live/ws") as ws:
        ws.send_json({"type": "auth", "token": token})
        assert ws.receive_json()["type"] == "ready"
        _wait_for_subscriber(before + 1)
        hub.publish("recommendation.created", recommendation_id="REC-1", severity="HIGH")
        event = ws.receive_json()
        assert event["type"] == "recommendation.created"
        assert event["recommendation_id"] == "REC-1"
