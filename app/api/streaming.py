import asyncio
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.providers.chain import ProgressCallback

logger = logging.getLogger(__name__)


def stream_operation(
    run: Callable[[ProgressCallback], Awaitable[BaseModel]],
) -> StreamingResponse:
    """Runs an operation and streams its progress as server-sent events.

    Events: `phase` while the work runs, then `result` with the response body,
    or `error` with the HTTP status the non-streamed endpoint would return.
    """
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    def emit(phase: dict[str, Any]) -> None:
        queue.put_nowait({"type": "phase", **phase})

    async def worker() -> None:
        try:
            result = await run(emit)
            queue.put_nowait({"type": "result", "data": result.model_dump(mode="json")})
        except HTTPException as exc:
            queue.put_nowait({"type": "error", "status": exc.status_code})
        except Exception:
            logger.exception("streamed operation failed")
            queue.put_nowait({"type": "error", "status": 500})
        finally:
            queue.put_nowait(None)

    task = asyncio.create_task(worker())

    async def events() -> AsyncIterator[str]:
        while (item := await queue.get()) is not None:
            yield f"data: {json.dumps(item)}\n\n"
        await task

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
