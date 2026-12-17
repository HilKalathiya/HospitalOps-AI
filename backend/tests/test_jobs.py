"""Background jobs: queueing, atomic claim, results, failures, stale-job recovery."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from app.database.redis_client import InMemoryRedis
from app.services import jobs
from app.services.live_events import LiveHub


def _match(doc: dict[str, Any], q: dict[str, Any]) -> bool:
    for k, v in q.items():
        if k == "$or":
            if not any(_match(doc, alt) for alt in v):
                return False
            continue
        cur = doc.get(k)
        if isinstance(v, dict):
            if "$lt" in v and not (cur is not None and cur < v["$lt"]):
                return False
        elif cur != v:
            return False
    return True


class _Cursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self.docs = docs

    async def to_list(self, _n: Any) -> list[dict[str, Any]]:
        return self.docs


class _Coll:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    async def insert_one(self, doc: dict[str, Any]) -> None:
        self.docs.append(dict(doc))

    async def find_one(self, q: dict[str, Any], proj: Any = None) -> dict[str, Any] | None:
        return next((dict(d) for d in self.docs if _match(d, q)), None)

    def find(self, q: dict[str, Any], proj: Any = None) -> _Cursor:
        return _Cursor([dict(d) for d in self.docs if _match(d, q)])

    async def find_one_and_update(
        self, q: dict[str, Any], upd: dict[str, Any], return_document: bool = False
    ) -> Any:
        for d in self.docs:
            if _match(d, q):
                d.update(upd["$set"])
                return dict(d)
        return None

    async def update_one(self, q: dict[str, Any], upd: dict[str, Any]) -> None:
        for d in self.docs:
            if _match(d, q):
                d.update(upd["$set"])
                return


class _Db(dict):
    def __missing__(self, key: str) -> _Coll:
        self[key] = _Coll()
        return self[key]


class _FakeRedis:
    """Stands in for a real Redis (not the in-memory dev store)."""

    def __init__(self) -> None:
        self.lists: dict[str, list[str]] = {}
        self.published: list[tuple[str, str]] = []

    async def lpush(self, key: str, value: str) -> None:
        self.lists.setdefault(key, []).insert(0, value)

    async def publish(self, channel: str, message: str) -> None:
        self.published.append((channel, message))


USER = SimpleNamespace(user_id="u1", is_active=True)


@pytest.fixture(autouse=True)
def _fakes(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict]]:
    calls: list[tuple[str, dict]] = []

    async def fake_execute(db: Any, kind: str, request: dict[str, Any], user: Any) -> str:
        calls.append((kind, request))
        if request.get("boom"):
            raise ValueError("Horizon must be positive.")
        if request.get("crash"):
            raise RuntimeError("secret internal detail")
        return f"{kind}-result-1"

    class FakeUsers:
        def __init__(self, db: Any) -> None:
            pass

        async def find_by_user_id(self, user_id: str) -> Any:
            return USER if user_id == "u1" else None

    monkeypatch.setattr(jobs, "_execute", fake_execute)
    monkeypatch.setattr("app.repositories.users.UserRepository", FakeUsers)
    return calls


async def test_worker_mode_queues_the_id_in_redis_and_does_not_run_inline(_fakes: list) -> None:
    db, redis = _Db(), _FakeRedis()
    job = await jobs.enqueue(db, redis, "simulation", {"x": 1}, USER)
    assert job["mode"] == "worker" and job["status"] == "QUEUED"
    assert redis.lists[jobs.QUEUE_KEY] == [job["job_id"]]
    await asyncio.sleep(0)
    assert _fakes == []
    assert "request" not in jobs.public(job)


async def test_run_job_claims_once_and_stores_the_result() -> None:
    db, redis = _Db(), _FakeRedis()
    job = await jobs.enqueue(db, redis, "optimization", {"x": 1}, USER)
    done = await jobs.run_job(db, job["job_id"], redis)
    assert done["status"] == "SUCCEEDED"
    assert done["result_id"] == "optimization-result-1"
    assert await jobs.run_job(db, job["job_id"], redis) is None  # second claim loses
    assert redis.published and '"job.finished"' in redis.published[0][1]


async def test_validation_error_is_shown_but_crash_detail_is_not() -> None:
    db, redis = _Db(), _FakeRedis()
    bad = await jobs.enqueue(db, redis, "simulation", {"boom": True}, USER)
    crash = await jobs.enqueue(db, redis, "simulation", {"crash": True}, USER)
    assert (await jobs.run_job(db, bad["job_id"], redis))["error"] == "Horizon must be positive."
    failed = await jobs.run_job(db, crash["job_id"], redis)
    assert failed["status"] == "FAILED"
    assert "secret" not in failed["error"]


async def test_inactive_or_missing_user_fails_the_job() -> None:
    db, redis = _Db(), _FakeRedis()
    job = await jobs.enqueue(db, redis, "simulation", {}, SimpleNamespace(user_id="gone"))
    done = await jobs.run_job(db, job["job_id"], redis)
    assert done["status"] == "FAILED"


async def test_inline_mode_runs_in_the_background_and_publishes_locally(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hub = LiveHub()
    monkeypatch.setattr(jobs.live_events, "hub", hub)
    q = hub.subscribe()
    db = _Db()
    job = await jobs.enqueue(db, InMemoryRedis(), "simulation", {}, USER)
    assert job["mode"] == "inline"
    event = await asyncio.wait_for(q.get(), timeout=2)
    assert event["type"] == "job.finished" and event["status"] == "SUCCEEDED"
    assert (await jobs.get(db, job["job_id"]))["result_id"] == "simulation-result-1"


async def test_requeue_stale_recovers_jobs_from_a_dead_worker() -> None:
    db, redis = _Db(), _FakeRedis()
    old = datetime.now(UTC) - timedelta(hours=1)
    db["jobs"].docs += [
        {
            "job_id": "J1",
            "mode": "worker",
            "status": "RUNNING",
            "started_at": old,
            "created_at": old,
        },
        {
            "job_id": "J2",
            "mode": "worker",
            "status": "QUEUED",
            "started_at": None,
            "created_at": old,
        },
        {
            "job_id": "J3",
            "mode": "worker",
            "status": "RUNNING",
            "started_at": datetime.now(UTC),
            "created_at": old,
        },
        {
            "job_id": "J4",
            "mode": "worker",
            "status": "SUCCEEDED",
            "started_at": old,
            "created_at": old,
        },
    ]
    assert await jobs.requeue_stale(db, redis) == 2
    assert sorted(redis.lists[jobs.QUEUE_KEY]) == ["J1", "J2"]
    assert (await jobs.get(db, "J1"))["status"] == "QUEUED"


async def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError):
        await jobs.enqueue(_Db(), _FakeRedis(), "training", {}, USER)
