import asyncio
import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.services.event_service import subscribe, unsubscribe

router = APIRouter(prefix="/events", tags=["Real-time Events"])


@router.get("/map")
async def map_events():
    """SSE stream — clients refresh heatmap within seconds of verified reports (NFR-01)."""

    async def stream():
        queue = subscribe()
        try:
            yield f"data: {json.dumps({'type': 'connected'})}\n\n"
            while True:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=25)
                    yield f"data: {json.dumps(message)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            unsubscribe(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )
