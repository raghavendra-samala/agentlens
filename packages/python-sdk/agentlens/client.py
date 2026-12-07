import asyncio
import functools
import json
import re
import secrets
import threading
import time
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def redact(value, depth=0):
    if depth > 10:
        return "[truncated]"
    if isinstance(value, dict):
        return {
            str(k): "[redacted]"
            if re.search(r"secret|passw(or)?d|api.?key|token|authorization|cookie", str(k), re.I)
            else redact(v, depth + 1)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(v, depth + 1) for v in value]
    if value is None or isinstance(value, (int, float, bool, str)):
        return value
    return "[unsupported value]"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class AgentLens:
    def __init__(
        self,
        api_key,
        base_url="http://127.0.0.1:8000",
        *,
        batch_size=16,
        capacity=256,
        timeout=3,
        retries=2,
        capture=False,
        environment="local",
    ):
        if not 1 <= batch_size <= min(capacity, 100) or not 0 <= retries <= 5 or timeout <= 0:
            raise ValueError("Invalid delivery bounds")
        self.api_key, self.url = api_key, base_url.rstrip("/") + "/v1/traces"
        self.batch_size, self.capacity, self.timeout, self.retries = batch_size, capacity, timeout, retries
        self.capture, self.environment = capture, environment
        self.context: ContextVar[tuple[dict[str, Any], str] | None] = ContextVar(
            "agentlens_context", default=None
        )
        self.queue: deque[dict[str, Any]] = deque()
        self.lock = threading.Lock()
        self.sender = threading.Lock()
        self.dropped = 0
        self.closed = False
        self.transport = build_opener(NoRedirect())

    def _finish(self, event):
        event["end"] = timestamp()
        if not self.capture:
            event.pop("input", None)
            event.pop("output", None)
        for k in ("attributes", "input", "output"):
            if k in event:
                event[k] = redact(event[k])

    @contextmanager
    def trace(self, name, **attributes):
        event = {
            **attributes,
            "uid": secrets.token_hex(16),
            "name": name,
            "environment": self.environment,
            "start": timestamp(),
            "status": "ok",
            "spans": [],
        }
        token = self.context.set((event, ""))
        try:
            yield event
        except BaseException as exc:
            event.update(status="error", error=type(exc).__name__)
            raise
        finally:
            self.context.reset(token)
            self._finish(event)
            with self.lock:
                if self.closed or len(self.queue) >= self.capacity:
                    self.dropped += 1
                else:
                    self.queue.append(event)
                ready = len(self.queue) >= self.batch_size
            if ready:
                self.flush()

    @contextmanager
    def span(self, name, kind="custom", **attributes):
        active = self.context.get()
        if active is None:
            raise RuntimeError("Open a trace before a span")
        trace, parent = active
        event = {
            **attributes,
            "uid": secrets.token_hex(8),
            "name": name,
            "kind": kind,
            "parent": parent,
            "start": timestamp(),
            "status": "ok",
        }
        token = self.context.set((trace, event["uid"]))
        try:
            yield event
        except BaseException as exc:
            event.update(status="error", error=type(exc).__name__)
            raise
        finally:
            self.context.reset(token)
            self._finish(event)
            trace["spans"].append(event)

    def instrument(self, name=None, kind="custom"):
        def decorate(func):
            def scope():
                return (
                    self.span(name or func.__name__, kind)
                    if self.context.get()
                    else self.trace(name or func.__name__)
                )

            if asyncio.iscoroutinefunction(func):

                @functools.wraps(func)
                async def asynchronous(*args, **kwargs):
                    with scope():
                        return await func(*args, **kwargs)

                return asynchronous

            @functools.wraps(func)
            def synchronous(*args, **kwargs):
                with scope():
                    return func(*args, **kwargs)

            return synchronous

        return decorate

    def _send(self, batch):
        payload = json.dumps({"traces": batch}, allow_nan=False).encode()
        req = Request(
            self.url,
            data=payload,
            headers={"Authorization": "Bearer " + self.api_key, "Content-Type": "application/json"},
        )
        with self.transport.open(req, timeout=self.timeout) as response:
            response.read(2048)

    def flush(self):
        with self.sender:
            with self.lock:
                remaining = len(self.queue)
            while remaining:
                with self.lock:
                    batch = list(self.queue)[: min(remaining, self.batch_size)]
                for attempt in range(self.retries + 1):
                    try:
                        self._send(batch)
                        break
                    except HTTPError as exc:
                        if exc.code not in (408, 429, 500, 502, 503, 504):
                            with self.lock:
                                self.dropped += len(batch)
                            break
                    except (OSError, TimeoutError):
                        pass
                    except (TypeError, ValueError, RecursionError):
                        with self.lock:
                            self.dropped += len(batch)
                        break
                    if attempt == self.retries:
                        return False
                    time.sleep(0.05 * 2**attempt)
                with self.lock:
                    for _ in batch:
                        self.queue.popleft()
                remaining -= len(batch)
        return True

    def shutdown(self):
        with self.lock:
            self.closed = True
        return self.flush()
