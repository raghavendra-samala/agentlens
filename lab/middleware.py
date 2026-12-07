import json
import logging
import time
import uuid

from django.conf import settings
from django.core.cache import cache
from django.db import OperationalError
from django.http import JsonResponse

log = logging.getLogger("agentlens")


class RequestGuard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        rid = uuid.uuid4().hex
        began = time.monotonic()
        try:
            size = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            return JsonResponse({"error": "Invalid Content-Length"}, status=400)
        if size > settings.DATA_UPLOAD_MAX_MEMORY_SIZE:
            return JsonResponse({"error": "Body exceeds 1 MiB"}, status=413)
        if request.method == "POST":
            lane = "auth" if request.path.startswith("/auth/") else "write"
            limit = 35 if lane == "auth" else 600
            key = f"rate:{lane}:{request.META.get('REMOTE_ADDR')}:{int(time.time()) // 60}"
            cache.add(key, 0, 65)
            if cache.incr(key) > limit:
                return JsonResponse(
                    {"error": "Retry in one minute"}, status=429, headers={"Retry-After": "60"}
                )
        response = self.get_response(request)
        response["X-Request-ID"] = rid
        response["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        response["Cache-Control"] = "no-store"
        log.info(
            json.dumps(
                {
                    "request_id": rid,
                    "route": getattr(request.resolver_match, "route", None),
                    "status": response.status_code,
                    "elapsed_ms": round((time.monotonic() - began) * 1000, 2),
                }
            )
        )
        return response

    def process_exception(self, request, exception):
        if isinstance(exception, OperationalError):
            return JsonResponse({"error": "Database temporarily unavailable"}, status=503)
