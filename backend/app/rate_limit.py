"""Small bounded in-process throttle for costly public routes (single worker)."""
from collections import OrderedDict
from time import monotonic

from fastapi import Request
from fastapi.responses import JSONResponse


class RateLimits:
    # (maximum requests, seconds). Keep token creation available for 40-case evals.
    RULES = {
        "/api/auth/signup": (20, 600),
        "/api/auth/login": (40, 600),
        "/api/eval/token": (100, 600),
        "/api/chat/stream": (180, 600),
    }

    def __init__(self, clock=monotonic):
        self.clock = clock
        self.buckets = OrderedDict()

    def allow(self, path, client):
        if path not in self.RULES:
            return True
        maximum, span = self.RULES[path]
        now = self.clock()
        key = (path, client)
        start, count = self.buckets.get(key, (now, 0))
        if now - start >= span:
            start, count = now, 0
        self.buckets[key] = (start, count + 1)
        self.buckets.move_to_end(key)
        while len(self.buckets) > 10000:
            self.buckets.popitem(last=False)
        return count < maximum

    async def middleware(self, request: Request, call_next):
        # Do not trust arbitrary X-Forwarded-For. Uvicorn sets request.client
        # using its configured trusted proxy addresses.
        client = request.client.host if request.client else "unknown"
        if request.method == "POST" and not self.allow(request.url.path, client):
            return JSONResponse(status_code=429, content={"detail":"Too many requests. Please try later."},
                                headers={"Retry-After":"600"})
        return await call_next(request)
