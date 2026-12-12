import json
import logging
from time import perf_counter
from uuid import uuid4

from fastapi import Request

logger = logging.getLogger("uvicorn.error")


async def observe(request: Request, call_next):
    if not request.url.path.startswith("/api/planning/"):
        return await call_next(request)
    started = perf_counter()
    trace = uuid4().hex
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = trace
        response.headers["Cache-Control"] = "no-store"
        return response
    finally:
        route = request.scope.get("route")
        logger.info(json.dumps({
            "request_id": trace, "route": getattr(route, "path", "unknown"),
            "method": request.method, "status": status,
            "latency_ms": round((perf_counter() - started) * 1000, 2),
        }))
