"""
HospitalOps AI — background worker.

    python -m app.worker

Takes job ids from the Redis list `hospitalops:jobs` and runs them one at a
time (simulations and optimizer solves are CPU-bound, so more than one per
process would only make each slower). Start more worker processes to scale.
Needs a real Redis; with the in-memory dev store the API runs jobs itself.
"""

from __future__ import annotations

import asyncio
import logging
import signal

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.client import close_db, get_database, init_db
from app.database.redis_client import close_redis, get_redis, init_redis
from app.services import jobs

logger = logging.getLogger("app.worker")

# Below the Redis client socket timeout (1.5 s), so an empty BRPOP returns instead of timing out.
POLL_SECONDS = 1


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    await init_db(settings)
    await init_redis(settings)
    db = await get_database()
    redis = await get_redis()
    if not jobs.uses_real_redis(redis):
        logger.error("Worker needs Redis at %s; the API will run jobs inline instead.", "REDIS_URL")
        return

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows
            pass

    requeued = await jobs.requeue_stale(db, redis)
    logger.info("Worker ready | requeued=%s", requeued)
    while not stop.is_set():
        item = await redis.brpop(jobs.QUEUE_KEY, timeout=POLL_SECONDS)
        if item is None:
            continue
        _, job_id = item
        logger.info("Job %s started", job_id)
        done = await jobs.run_job(db, job_id, redis)
        logger.info("Job %s %s", job_id, done["status"] if done else "skipped (already claimed)")

    await close_redis()
    await close_db()


if __name__ == "__main__":
    asyncio.run(main())
