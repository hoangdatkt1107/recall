"""Single-worker background job queue.

Heavy jobs (OCR, extraction, embedding) run one at a time so they don't
contend with generation for CPU. One asyncio worker is enough here.
"""

import asyncio
import logging
import uuid

from ..db import SessionLocal
from .indexing import reindex_document

logger = logging.getLogger("skw.jobs")

_queue: asyncio.Queue[uuid.UUID] = asyncio.Queue()
_pending: set[uuid.UUID] = set()
_worker_task: asyncio.Task | None = None


def enqueue_reindex(document_id: uuid.UUID) -> None:
    """Queue a document for (re)indexing; coalesce duplicate requests."""
    if document_id in _pending:
        return
    _pending.add(document_id)
    _queue.put_nowait(document_id)


async def _worker() -> None:
    while True:
        document_id = await _queue.get()
        _pending.discard(document_id)
        try:
            async with SessionLocal() as db:
                await reindex_document(db, document_id)
        except Exception:
            logger.exception("Indexing job failed for document %s", document_id)
        finally:
            _queue.task_done()


def start_worker() -> None:
    global _worker_task
    if _worker_task is None or _worker_task.done():
        _worker_task = asyncio.create_task(_worker())


async def stop_worker() -> None:
    global _worker_task
    if _worker_task is not None:
        _worker_task.cancel()
        _worker_task = None
