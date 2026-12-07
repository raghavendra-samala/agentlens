from collections import defaultdict
from datetime import timedelta
from math import ceil

from django.core.paginator import Paginator
from django.db.models import Count, F, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .http import endpoint
from .models import Span, Trace

BILLABLE = ("llm", "embedding")


def strict_sum(values):
    values = list(values)
    return None if any(v is None for v in values) else sum(values)


def percentile(values, fraction):
    return sorted(values)[ceil(len(values) * fraction) - 1] if values else None


def scoped(project, params):
    days = int(params.get("days", 7))
    if not 1 <= days <= 365:
        raise ValueError("Window must be 1 to 365 days")
    now = timezone.now()
    rows = Trace.objects.filter(project=project, start__gte=now - timedelta(days=days), start__lte=now)
    for field in ("environment", "status", "session"):
        if params.get(field):
            rows = rows.filter(**{field: params[field]})
    if params.get("q"):
        rows = rows.filter(Q(name__icontains=params["q"]) | Q(uid__icontains=params["q"]))
    if params.get("model"):
        matched = Span.objects.filter(trace__project=project, model=params["model"]).values("trace_id")
        rows = rows.filter(pk__in=matched)
    return rows


def trace_rows(rows):
    rows = rows.annotate(
        span_count=Count("spans"),
        known_cost=Sum("spans__cost"),
        missing_cost=Count("spans", filter=Q(spans__kind__in=BILLABLE, spans__cost__isnull=True)),
    )
    return rows.values(
        "id",
        "uid",
        "name",
        "session",
        "environment",
        "start",
        "end",
        "duration",
        "status",
        "span_count",
        "known_cost",
        "missing_cost",
    )


def serialize(row):
    row["cost"] = None if row.pop("missing_cost") else float(row.pop("known_cost") or 0)
    row.pop("known_cost", None)
    return row


@endpoint("GET", project=True)
def traces(request, project):
    rows = trace_rows(scoped(project, request.GET))
    sort = {"duration": "-duration", "cost": F("known_cost").desc(nulls_last=True), "start": "-start"}.get(
        request.GET.get("sort"), "-start"
    )
    if request.GET.get("sort") == "cost":
        rows = rows.order_by("missing_cost", sort, "id")
    else:
        rows = rows.order_by(sort, "id")
    if request.GET.get("session"):
        rows = rows.annotate(turn_details=F("details")).values(
            "id",
            "uid",
            "name",
            "session",
            "environment",
            "start",
            "end",
            "duration",
            "status",
            "span_count",
            "known_cost",
            "missing_cost",
            "turn_details",
        )
    page = Paginator(rows, 25).get_page(request.GET.get("page", 1))
    return {
        "rows": [serialize(x) for x in page],
        "pages": page.paginator.num_pages,
        "page": page.number,
        "total": page.paginator.count,
    }


@endpoint("GET", project=True)
def detail(request, project, uid):
    trace = get_object_or_404(Trace, project=project, uid=uid)
    item = serialize(trace_rows(Trace.objects.filter(pk=trace.pk)).get())
    return {
        **item,
        **trace.details,
        "spans": list(
            trace.spans.order_by("start", "id").values(
                "uid",
                "parent",
                "name",
                "kind",
                "model",
                "provider",
                "status",
                "start",
                "end",
                "input_tokens",
                "output_tokens",
                "cost",
                "details",
            )
        ),
    }


def summarize(rows):
    values = [r["duration"] for r in rows]
    errors = sum(r["status"] == "error" for r in rows)
    return {
        "count": len(rows),
        "errors": errors,
        "avg": sum(values) / len(values) if values else None,
        "p50": percentile(values, 0.5),
        "p95": percentile(values, 0.95),
        "p99": percentile(values, 0.99),
        "error_rate": 100 * errors / len(rows) if rows else None,
        "cost": strict_sum(r["cost"] for r in rows),
    }


@endpoint("GET", project=True)
def overview(request, project):
    qs = scoped(project, request.GET)
    rows = [serialize(x) for x in trace_rows(qs).order_by("-start")]
    spans = Span.objects.filter(trace__in=qs)
    billable = spans.filter(kind__in=BILLABLE)
    days = int(request.GET.get("days", 7))
    end_day = timezone.now().date()
    start_day = end_day - timedelta(days=days)
    step = max(1, ceil((days + 1) / 16))
    buckets = (
        {(start_day + timedelta(days=offset)).isoformat(): [] for offset in range(0, days + 1, step)}
        if rows
        else {}
    )
    for row in reversed(rows):
        offset = (row["start"].date() - start_day).days
        bucket = (start_day + timedelta(days=step * (offset // step))).isoformat()
        buckets.setdefault(bucket, []).append(row)
    return {
        **summarize(rows),
        "spans": sum(r["span_count"] for r in rows),
        "sessions": len({r["session"] for r in rows if r["session"]}),
        "input_tokens": strict_sum(billable.values_list("input_tokens", flat=True)),
        "output_tokens": strict_sum(billable.values_list("output_tokens", flat=True)),
        "models": list(billable.values("model").annotate(n=Count("id")).order_by("-n")),
        "failures": list(
            spans.filter(status="error").values("name").annotate(n=Count("id")).order_by("-n")[:6]
        ),
        "trend": [{"day": day, **summarize(group)} for day, group in buckets.items()],
        "recent": rows[:8],
        "environments": list(project.trace_set.values_list("environment", flat=True).distinct()),
        "model_choices": list(
            Span.objects.filter(trace__project=project)
            .exclude(model="")
            .values_list("model", flat=True)
            .distinct()
        ),
    }


@endpoint("GET", project=True)
def sessions(request, project):
    groups = defaultdict(list)
    for row in trace_rows(scoped(project, request.GET).exclude(session="")).order_by("-start"):
        groups[row["session"]].append(serialize(row))
    return [{"session": s, **summarize(group), "latest": group[0]["start"]} for s, group in groups.items()]
