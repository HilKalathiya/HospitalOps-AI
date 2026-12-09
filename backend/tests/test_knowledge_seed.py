"""Synthetic SOP seed: every document ingests, and policy questions find the right source."""

from __future__ import annotations

import importlib.util
import shutil
import tempfile
from pathlib import Path

import pytest

from app.knowledge.generation.contracts import AnswerStatus, KnowledgeAnswerRequest
from app.knowledge.vectorstore.chroma import ChromaVectorStore
from app.models.user import Role, UserDocument
from app.repositories.knowledge import KnowledgeRepository
from app.services.knowledge import KnowledgeService

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "seed_knowledge.py"
spec = importlib.util.spec_from_file_location("seed_knowledge", SCRIPT)
seed_mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
spec.loader.exec_module(seed_mod)  # type: ignore[union-attr]

ADMIN = UserDocument(user_id="u", email="a@x.test", name="A", password_hash="h", role=Role.ADMIN)


@pytest.fixture
def service():
    d = tempfile.mkdtemp(prefix="chroma_seed_")
    yield KnowledgeService(knowledge_repo=KnowledgeRepository(db=None), vector_store=ChromaVectorStore(persist_directory=d))
    shutil.rmtree(d, ignore_errors=True)


@pytest.mark.asyncio
async def test_seed_ingests_all_and_is_idempotent(service) -> None:
    first = await seed_mod.seed(service)
    assert len(first) == len(seed_mod.DOCUMENTS) == 6
    assert all(outcome == "COMPLETED" and chunks > 0 for _, outcome, chunks in first)
    again = await seed_mod.seed(service)
    assert all(outcome.startswith("skipped") for _, outcome, _ in again)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "expected_title", "expected_text"),
    [
        ("Who can approve opening more than 4 surge beds?", "Surge Capacity Activation Policy", "Director of Operations"),
        ("What is the nurse to bed ratio in ICU?", "Nurse Staffing and Escalation SOP", "1 nurse : 1 bed"),
        ("How many ventilators must be kept in reserve?", "Equipment Allocation", "1 in ICU, 1 in Emergency"),
    ],
)
async def test_policy_questions_are_answered_from_the_right_sop(service, question, expected_title, expected_text) -> None:
    await seed_mod.seed(service)
    resp = await service.generate_answer(KnowledgeAnswerRequest(query=question), current_user=ADMIN)
    assert resp.status == AnswerStatus.ANSWERED
    assert resp.citations and resp.citations[0].document_title.startswith(expected_title)
    assert expected_text in resp.answer  # extractive mock quotes the document, it never invents text
    assert resp.confidence_assessment == "HIGH"


@pytest.mark.asyncio
async def test_unrelated_question_is_not_answered(service) -> None:
    await seed_mod.seed(service)
    resp = await service.generate_answer(
        KnowledgeAnswerRequest(query="What is the protocol for drone deliveries on the helipad?"), current_user=ADMIN
    )
    assert resp.status != AnswerStatus.ANSWERED or "drone" not in resp.answer.lower()
    if resp.status != AnswerStatus.ANSWERED:
        assert resp.confidence_assessment == "NONE"


@pytest.mark.asyncio
async def test_startup_reseed_after_vector_store_is_wiped() -> None:
    """Cloud Run restart: Mongo keeps the records, Chroma is empty -> seed must load again."""
    import uuid

    from motor.motor_asyncio import AsyncIOMotorClient

    from app.services.knowledge_seed import ensure_seed_knowledge

    client = AsyncIOMotorClient("mongodb://localhost:27017", serverSelectionTimeoutMS=800)
    try:
        await client.admin.command("ping")
    except Exception:
        pytest.skip("MongoDB not available")
    name = f"hospitalops_seedtest_{uuid.uuid4().hex[:8]}"
    db = client[name]
    dirs = [tempfile.mkdtemp(prefix="chroma_seed_"), tempfile.mkdtemp(prefix="chroma_seed_")]
    try:
        def svc(d: str) -> KnowledgeService:
            return KnowledgeService(knowledge_repo=KnowledgeRepository(db), vector_store=ChromaVectorStore(persist_directory=d))

        assert await ensure_seed_knowledge(db, svc(dirs[0])) == 6
        assert await ensure_seed_knowledge(db, svc(dirs[0])) == 0  # already populated
        fresh = svc(dirs[1])  # "restart": same Mongo, empty vector store
        assert await ensure_seed_knowledge(db, fresh) == 6
        assert fresh.vector_store.count() > 0
        assert await db["knowledge_documents"].count_documents({}) == 6
    finally:
        await client.drop_database(name)
        client.close()
        for d in dirs:
            shutil.rmtree(d, ignore_errors=True)
