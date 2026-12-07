"""Validate complete trace envelopes before one atomic, idempotent batch write."""

import hashlib
import re
import secrets
from datetime import datetime, timezone

from django.conf import settings
from django.db import transaction

from .models import Key, Span, Trace

from .usage import estimate

KINDS = {"llm", "agent", "retrieval", "tool", "embedding", "chain", "custom"}
PRIVATE = re.compile(r"passw(or)?d|secret|token|authorization|cookie|api.?key", re.I)


def digest(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def issue_key(project):
    secret = "al_" + secrets.token_urlsafe(32)
    Key.objects.create(project=project, digest=digest(secret), prefix=secret[:12])
    return secret


def clean(value, depth=0):
    if depth > 12:
        raise ValueError("Metadata exceeds nesting limit")
    if isinstance(value, dict):
        return {k: "[redacted]" if PRIVATE.search(k) else clean(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v, depth + 1) for v in value]
    return value


def label(obj, key, limit, default=None):
    value = obj.get(key, default)
    if not isinstance(value, str) or len(value) > limit or (default is None and not value.strip()):
        raise ValueError(f"Invalid {key}")
    return value


def identifier(value, width):
    if not isinstance(value, str) or not re.fullmatch(f"[0-9a-f]{{{width}}}", value) or int(value, 16) == 0:
        raise ValueError("Invalid trace or span identifier")
    return value


def interval(obj):
    def stamp(key):
        dt = datetime.fromisoformat(label(obj, key, 40).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError("Timestamp needs a UTC offset")
        return dt.astimezone(timezone.utc)

    start, end = stamp("start"), stamp("end")
    if end < start:
        raise ValueError("End precedes start")
    return start, end


def fields(obj):
    start, end = interval(obj)
    status = obj.get("status", "ok")
    if status not in ("ok", "error"):
        raise ValueError("Invalid status")
    allowed = {"attributes", "tags", "user_id", "error"}
    if settings.CAPTURE_PAYLOADS:
        allowed.update(("input", "output"))
    return dict(
        start=start,
        end=end,
        status=status,
        name=label(obj, "name", 160),
        details=clean({k: v for k, v in obj.items() if k in allowed}),
    )


def tokens(obj, key):
    value = obj.get(key)
    if value is not None and (type(value) is not int or not 0 <= value <= 2147483647):
        raise ValueError(f"Invalid {key}")
    return value


def span_fields(obj):
    data = fields(obj)
    kind = label(obj, "kind", 16)
    if kind not in KINDS:
        raise ValueError("Invalid span kind")
    parent = obj.get("parent", "")
    if parent:
        identifier(parent, 16)
    model = label(obj, "model", 120, "")
    input_count, output_count = tokens(obj, "input_tokens"), tokens(obj, "output_tokens")
    cost = (
        estimate(model, input_count, output_count, data["start"].date().isoformat())
        if kind in ("llm", "embedding")
        else None
    )
    return dict(
        **data,
        parent=parent or "",
        model=model,
        provider=label(obj, "provider", 80, ""),
        kind=kind,
        input_tokens=input_count,
        output_tokens=output_count,
        cost=cost,
    )


def acyclic(parents):
    finished = set()
    for node in parents:
        path = set()
        while node in parents and node not in finished:
            if node in path:
                raise ValueError("Span parent cycle")
            path.add(node)
            node = parents[node]
        finished.update(path)


@transaction.atomic
def ingest(project, envelopes):
    if not isinstance(envelopes, list) or not 1 <= len(envelopes) <= 100:
        raise ValueError("Send 1 to 100 trace envelopes")
    added = 0
    for obj in envelopes:
        if not isinstance(obj, dict):
            raise ValueError("Expected a trace object")
        uid = identifier(obj.get("uid"), 32)
        data = fields(obj)
        trace, _ = Trace.objects.get_or_create(
            project=project,
            uid=uid,
            defaults=dict(
                **data,
                duration=(data["end"] - data["start"]).total_seconds() * 1000,
                session=label(obj, "session", 120, ""),
                environment=label(obj, "environment", 64, "local"),
            ),
        )
        trace = Trace.objects.select_for_update().get(pk=trace.pk)
        items = obj.get("spans", [])
        if not isinstance(items, list) or len(items) > 1000:
            raise ValueError("Expected up to 1000 spans per envelope")
        parents = dict(trace.spans.values_list("uid", "parent"))
        new = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("Expected a span object")
            sid = identifier(item.get("uid"), 16)
            values = span_fields(item)
            if sid not in parents:
                parents[sid] = values["parent"]
                new.append(Span(trace=trace, uid=sid, **values))
        if len(parents) > 10000:
            raise ValueError("Trace exceeds 10000 spans")
        acyclic(parents)
        Span.objects.bulk_create(new, batch_size=100)
        added += len(new)
    return added
