"""
HospitalOps AI — Seed the knowledge base with synthetic SOP documents.

The documents in backend/seed/sop/ are written for the demo and describe a
fictional hospital. Re-running is safe: identical content is skipped by the
ingestion service's content-hash deduplication.

Usage (from backend/):
    python scripts/seed_knowledge.py
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.models.knowledge import AccessLevel, DocumentCategory  # noqa: E402

SEED_DIR = Path(__file__).resolve().parent.parent / "seed" / "sop"

# filename -> (category, department_id, tags)
DOCUMENTS: dict[str, tuple[DocumentCategory, str | None, list[str]]] = {
    "bed_management_escalation.md": (DocumentCategory.CAPACITY_PLANNING, None, ["beds", "occupancy", "escalation"]),
    "surge_capacity_activation.md": (DocumentCategory.POLICY, None, ["surge", "capacity", "approval"]),
    "discharge_planning.md": (DocumentCategory.SOP, None, ["discharge", "patient flow", "discharge lounge"]),
    "equipment_allocation.md": (DocumentCategory.EQUIPMENT_MANUAL, None, ["ventilators", "monitors", "equipment"]),
    "staffing_escalation.md": (DocumentCategory.SOP, None, ["staffing", "nurse ratio", "agency"]),
    "ai_recommendation_governance.md": (DocumentCategory.POLICY, None, ["ai", "approval", "audit", "alerts"]),
}


def _title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


async def seed(knowledge_service) -> list[tuple[str, str, int]]:  # type: ignore[no-untyped-def]
    """Ingest every seed document. Returns (filename, outcome, chunks) per file."""
    results = []
    for filename, (category, dept, tags) in DOCUMENTS.items():
        raw = (SEED_DIR / filename).read_bytes()
        res = await knowledge_service.ingest_document(
            filename=filename,
            file_bytes=raw,
            category=category,
            access_level=AccessLevel.INTERNAL,
            title=_title(raw.decode("utf-8"), filename),
            description="Synthetic SOP for the HospitalOps AI demo (fictional Demo General Hospital).",
            tags=[*tags, "synthetic"],
            department_id=dept,
            author="HospitalOps AI demo seed",
            change_summary="Initial synthetic seed",
            user_id="usr_seed",
        )
        outcome = "skipped (already loaded)" if res.is_duplicate else str(res.status.value if hasattr(res.status, "value") else res.status)
        results.append((filename, outcome, res.chunks_count))
    return results


async def main() -> None:
    from motor.motor_asyncio import AsyncIOMotorClient

    from app.core.config import get_settings
    from app.repositories.audit_logs import AuditLogsRepository
    from app.repositories.knowledge import KnowledgeRepository
    from app.services.knowledge import KnowledgeService

    settings = get_settings()
    client = AsyncIOMotorClient(settings.mongodb_uri)
    db = client[settings.mongodb_database]
    service = KnowledgeService(knowledge_repo=KnowledgeRepository(db), audit_repo=AuditLogsRepository(db))
    for filename, outcome, chunks in await seed(service):
        logging.info("%-36s %-26s %d chunks", filename, outcome, chunks)
    client.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    asyncio.run(main())
