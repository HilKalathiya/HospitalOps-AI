"""
HospitalOps AI — Re-load the synthetic SOPs when the vector store is empty.

On hosts with ephemeral disks (Cloud Run), ChromaDB and stored files are lost on
every restart while MongoDB keeps the document records. Content-hash dedupe would
then skip re-ingestion and leave search empty. This removes the stale seed records
and ingests the seed again. Only documents written by the seed script are touched.
"""

from __future__ import annotations

import importlib.util
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SEED_AUTHOR = "HospitalOps AI demo seed"
_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "seed_knowledge.py"


def _load_seed_module() -> Any:
    spec = importlib.util.spec_from_file_location("seed_knowledge", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


async def ensure_seed_knowledge(db: Any, service: Any = None) -> int:
    """Seed the SOPs if the vector store has no chunks. Returns documents ingested."""
    from app.repositories.audit_logs import AuditLogsRepository
    from app.repositories.knowledge import KnowledgeRepository
    from app.services.knowledge import KnowledgeService

    service = service or KnowledgeService(KnowledgeRepository(db), AuditLogsRepository(db))
    if service.vector_store.count() > 0:
        return 0

    stale = [d["document_id"] async for d in db["knowledge_documents"].find({"author": SEED_AUTHOR}, {"document_id": 1})]
    if stale:
        await db["knowledge_documents"].delete_many({"document_id": {"$in": stale}})
        await db["knowledge_document_versions"].delete_many({"document_id": {"$in": stale}})
        await db["knowledge_ingestion_runs"].delete_many({"document_id": {"$in": stale}})
        logger.info("Removed %d stale seed records (vector store was empty)", len(stale))

    results = await _load_seed_module().seed(service)
    done = sum(1 for _, outcome, _ in results if outcome == "COMPLETED")
    logger.info("Seeded %d SOP documents into the knowledge base", done)
    return done
