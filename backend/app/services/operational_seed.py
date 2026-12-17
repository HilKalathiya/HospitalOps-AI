"""
HospitalOps AI — load the synthetic demo hospital on first start.

For a hosted demo (Cloud Run + Atlas) there is no shell to run
scripts/seed_operational_data.py, so with SEED_OPERATIONAL_DATA_ON_STARTUP=true
the backend runs the same generator once, only when the departments collection
is empty. It never overwrites existing data.
"""

from __future__ import annotations

import importlib.util
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "seed_operational_data.py"


def _load_generator() -> Any:
    spec = importlib.util.spec_from_file_location("seed_operational_data", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    sys.modules[spec.name] = mod  # dataclasses in the script look their module up here
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


async def ensure_operational_seed(db: Any) -> bool:
    """Seed the demo hospital if there are no departments yet. Returns True if it seeded."""
    if await db["departments"].count_documents({}, limit=1):
        return False
    mod = _load_generator()
    data = mod.generate(120, 10, 1.5, 13, datetime.now(tz=UTC).replace(microsecond=0))
    for name in mod.COLLECTIONS:
        if await db[name].count_documents({}, limit=1):
            logger.warning("Operational seed skipped: %s already has data.", name)
            return False
    for name in mod.COLLECTIONS:
        docs = [{k: v for k, v in doc.items() if v is not None} for doc in data[name]]
        if docs:
            await db[name].insert_many(docs)
    logger.info("Demo hospital seeded: %s", {k: len(data[k]) for k in mod.COLLECTIONS})
    return True
