import json
import os
import time
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .http import body, endpoint
from .models import Dataset, Revision, Run
from .scoring import JUDGES, RULES, compare, evaluate, parse_cases
from .telemetry import label
from .usage import target_stats


@endpoint("GET", "POST", project=True)
def datasets(request, project):
    if request.method == "GET":
        return [
            {
                "id": d.pk,
                "name": d.name,
                "versions": [
                    {
                        "id": v.pk,
                        "created": v.created,
                        "count": len(v.cases),
                        "targets": sorted(set.intersection(*(set(c["outputs"]) for c in v.cases))),
                    }
                    for v in d.revisions.all()
                ],
            }
            for d in Dataset.objects.filter(project=project).prefetch_related("revisions").order_by("-id")
        ]
    data = body(request)
    cases = parse_cases(data["cases"], data.get("format", "json"))
    with transaction.atomic():
        ds = (
            get_object_or_404(Dataset, project=project, id=data["id"])
            if data.get("id")
            else Dataset.objects.create(project=project, name=label(data, "name", 120))
        )
        rev = Revision.objects.create(dataset=ds, cases=cases)
    return {"id": ds.pk, "revision": rev.pk}


@endpoint("GET", project=True)
def export(request, project, rid):
    rev = get_object_or_404(Revision, dataset__project=project, id=rid)
    return HttpResponse(
        json.dumps(rev.cases, indent=2),
        content_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="dataset-r{rid}.json"'},
    )


@endpoint("GET", "POST", project=True)
def runs(request, project):
    qs = Run.objects.filter(revision__dataset__project=project)
    if request.method == "GET":
        return {
            "runs": list(
                qs.order_by("-id").values(
                    "id",
                    "revision_id",
                    "revision__dataset__name",
                    "target",
                    "prompt",
                    "evaluator",
                    "version",
                    "created",
                    "status",
                    "score",
                    "elapsed_ms",
                    "error",
                )[:200]
            ),
            "evaluators": list(RULES)
            + (list(JUDGES) if all(os.getenv(k) for k in ("JUDGE_KEY", "JUDGE_URL", "JUDGE_MODEL")) else []),
        }
    data = body(request)
    if data.get("action") == "cancel":
        return {
            "changed": qs.filter(pk=data["id"], status__in=("queued", "running")).update(status="cancelled")
        }
    if data.get("action") == "review":
        run = get_object_or_404(qs, pk=data["id"])
        value = float(data["score"])
        if not 0 <= value <= 1:
            raise ValueError("Score must be between 0 and 1")
        run.review = {
            "reviewer": request.user.username,
            "score": value,
            "note": label(data, "note", 1000, ""),
        }
        run.save(update_fields=["review"])
        return {"ok": True}
    rev = get_object_or_404(Revision, id=data["revision"], dataset__project=project)
    target = label(data, "target", 80)
    rule = data.get("evaluator")
    if any(target not in c["outputs"] for c in rev.cases) or rule not in RULES + JUDGES:
        raise ValueError("Unsupported target or evaluator")
    if rule in JUDGES and not all(os.getenv(k) for k in ("JUDGE_KEY", "JUDGE_URL", "JUDGE_MODEL")):
        raise ValueError("Judge provider unavailable")
    run = Run.objects.create(revision=rev, target=target, prompt=label(data, "prompt", 100), evaluator=rule)
    return {"id": run.pk}


@endpoint("GET", project=True)
def run_detail(request, project, rid):
    qs = Run.objects.filter(revision__dataset__project=project)
    run = get_object_or_404(qs, id=rid)
    result = {
        "results": run.results,
        "target_usage": target_stats(run.results),
        "status": run.status,
        "review": run.review,
        "score": run.score,
        "error": run.error,
    }
    if request.GET.get("baseline"):
        base = get_object_or_404(qs, pk=request.GET["baseline"])
        if (
            base.revision_id != run.revision_id
            or base.evaluator != run.evaluator
            or base.version != run.version
            or (base.status, run.status) != ("complete", "complete")
        ):
            raise ValueError("Compare completed runs on the same revision and evaluator")
        candidate = target_stats(run.results)
        baseline = target_stats(base.results)
        deltas = {
            key: candidate[key] - baseline[key] if None not in (candidate[key], baseline[key]) else None
            for key in candidate
        }
        result.update(
            comparison=compare(base.results, run.results),
            score_delta=run.score - base.score,
            latency_delta_ms=run.elapsed_ms - base.elapsed_ms,
            estimated_target_cost_delta=deltas["estimated_cost"],
            target_delta=deltas,
        )
    return result


def process_one():
    now = timezone.now()
    eligible = Q(status="queued") | Q(status="running", lease__lt=now)
    Run.objects.filter(eligible, attempts__gte=3).update(status="failed", error="Worker retry limit reached")
    run = Run.objects.filter(eligible, attempts__lt=3).order_by("id").first()
    if not run:
        return False
    attempt = run.attempts + 1
    if not Run.objects.filter(eligible, pk=run.pk, attempts=run.attempts).update(
        status="running", attempts=attempt, lease=now + timedelta(seconds=90)
    ):
        return True
    owned = Run.objects.filter(pk=run.pk, status="running", attempts=attempt)

    def check():
        if not owned.exists():
            raise InterruptedError()

    start = time.monotonic()
    try:
        results = evaluate(run.revision.cases, run.target, run.evaluator, check)
        owned.update(
            status="complete",
            score=sum(r["score"] for r in results) / len(results),
            results=results,
            elapsed_ms=(time.monotonic() - start) * 1000,
            error="",
        )
    except InterruptedError:
        pass
    except Exception as exc:
        retry = isinstance(exc, (OSError, TimeoutError)) and attempt < 3
        owned.update(status="queued" if retry else "failed", error=type(exc).__name__)
    return True
