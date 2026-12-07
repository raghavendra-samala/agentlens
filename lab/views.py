from pathlib import Path

from django.db import connection
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie

from .http import body, endpoint
from .models import Key
from .telemetry import digest, ingest


@ensure_csrf_cookie
def index(request):
    return render(request, "console.html")


def asset(request, name):
    if name not in ("app.js", "ui.js", "app.css"):
        raise Http404
    path = Path(__file__).with_name("assets") / name
    return FileResponse(
        path.open("rb"), content_type="text/css" if name.endswith(".css") else "text/javascript"
    )


@csrf_exempt
@endpoint("POST", public=True)
def intake(request):
    header = request.headers.get("Authorization", "")
    key = (
        Key.objects.select_related("project").filter(digest=digest(header[7:]), revoked=False).first()
        if header.startswith("Bearer ")
        else None
    )
    if not key:
        return JsonResponse({"error": "Invalid project key"}, status=401)
    return {"added_spans": ingest(key.project, body(request).get("traces"))}


def health(request, probe):
    if probe not in ("live", "ready"):
        raise Http404
    if probe == "ready":
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})


@endpoint("GET")
def metrics(request):
    from .models import Trace, Run

    projects = {"project__workspace__membership__user": request.user}
    queued = Run.objects.filter(
        revision__dataset__project__workspace__membership__user=request.user, status="queued"
    ).count()
    return HttpResponse(
        f"# TYPE agentlens_traces gauge\nagentlens_traces {Trace.objects.filter(**projects).count()}\n# TYPE agentlens_queued_runs gauge\nagentlens_queued_runs {queued}\n",
        content_type="text/plain; version=0.0.4",
    )
