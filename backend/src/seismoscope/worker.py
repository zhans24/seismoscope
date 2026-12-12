"""Worker process: takes queued analyses from the database one at a time."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from seismoscope.analysis import repository
from seismoscope.analysis.pipeline import mark_failed, run_analysis
from seismoscope.core.config import settings
from seismoscope.core.database import SessionLocal

logger = logging.getLogger(__name__)

STALE_JOB_AFTER = timedelta(minutes=15)


async def process_next() -> bool:
    """Run one queued analysis; return whether there was anything to do."""
    async with SessionLocal() as session, session.begin():
        job_id = await repository.claim_job(session, datetime.now(timezone.utc), STALE_JOB_AFTER)
    if job_id is None:
        return False
    try:
        await run_analysis(job_id)
    except Exception:
        logger.exception("analysis %s failed", job_id)
        await mark_failed(job_id, "unexpected processing error")
    return True


async def worker_loop() -> None:
    logger.info("analysis worker started")
    while True:
        try:
            has_work = await process_next()
        except Exception:
            logger.exception("worker cycle failed")
            has_work = False
        if not has_work:
            await asyncio.sleep(settings.worker_poll_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(worker_loop())
