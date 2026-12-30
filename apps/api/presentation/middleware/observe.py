import json
import logging
import time
from uuid import uuid4

from starlette.background import BackgroundTask

from presentation.errors import error
from presentation.routers.feedback import oversized

log = logging.getLogger("uvicorn.error")


async def observe(request, call_next):
    request.state.rid = uuid4().hex
    start = time.monotonic()
    try:
        if oversized(request):
            response = error(request, 413, "feedback_size", "Отзивът е твърде дълъг.")
        else:
            response = await call_next(request)
    except Exception as exc:
        log.error(
            json.dumps(dict(request_id=request.state.rid, error=type(exc).__name__))
        )
        response = error(request, 500, "internal", "Възникна грешка. Опитай отново.")
    if getattr(request.state, "audio_queued", False):
        response.background = BackgroundTask(request.app.state.drain_audio)
    # Time to response headers, independent of streamed bytes and background jobs.
    elapsed = round(1000 * (time.monotonic() - start), 1)
    response.headers.update(
        {
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Server-Timing": f"app;dur={elapsed}",
            "X-Request-ID": request.state.rid,
            "Referrer-Policy": "no-referrer",
        }
    )
    log.info(
        json.dumps(
            dict(
                request_id=request.state.rid,
                route=getattr(request.scope.get("route"), "path", "unknown"),
                status=response.status_code,
                ms=elapsed,
            )
        )
    )
    return response
