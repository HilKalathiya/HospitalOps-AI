"""Startup seed of the demo hospital: runs once, never overwrites."""

from typing import Any

from app.services.operational_seed import ensure_operational_seed


class _Coll:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    async def count_documents(self, q: dict, limit: int = 0) -> int:
        return min(len(self.docs), limit or len(self.docs))

    async def insert_many(self, docs: list[dict]) -> None:
        self.docs.extend(docs)


class _Db(dict):
    def __missing__(self, key: str) -> _Coll:
        self[key] = _Coll()
        return self[key]


async def test_seeds_an_empty_database_once() -> None:
    db = _Db()
    assert await ensure_operational_seed(db) is True
    assert len(db["departments"].docs) == 7
    assert len(db["beds"].docs) > 200
    assert db["admissions"].docs
    beds = len(db["beds"].docs)
    assert await ensure_operational_seed(db) is False
    assert len(db["beds"].docs) == beds


async def test_never_touches_existing_data() -> None:
    db = _Db()
    db["beds"].docs.append({"bed_id": "real"})
    assert await ensure_operational_seed(db) is False
    assert db["beds"].docs == [{"bed_id": "real"}]
