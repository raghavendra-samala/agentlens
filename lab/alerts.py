import math
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from .http import body, endpoint
from .models import Alert, Rule, Run
from .queries import serialize, summarize, trace_rows

METRICS = ("error_rate", "p95", "cost", "score_drop")


@endpoint("GET", "POST", project=True)
def alerts(request, project):
    if request.method == "GET":
        return {
            "rules": list(project.rule_set.order_by("-id").values()),
            "events": list(
                Alert.objects.filter(rule__project=project)
                .order_by("-id")
                .values("id", "rule__metric", "created", "value", "acknowledged")[:100]
            ),
        }
    data = body(request)
    if data.get("action") == "toggle":
        if type(data.get("enabled")) is not bool:
            raise ValueError("Expected boolean")
        return {"changed": project.rule_set.filter(id=data["id"]).update(enabled=data["enabled"])}
    if data.get("action") == "ack":
        return {
            "changed": Alert.objects.filter(rule__project=project, id=data["id"]).update(acknowledged=True)
        }
    metric = data["metric"]
    threshold = float(data["threshold"])
    minutes = int(data["minutes"])
    if metric not in METRICS or not math.isfinite(threshold) or threshold < 0 or not 1 <= minutes <= 10080:
        raise ValueError("Invalid metric, threshold or window")
    return {
        "id": Rule.objects.create(project=project, metric=metric, threshold=threshold, minutes=minutes).pk
    }


def check_alerts():
    for rid in Rule.objects.filter(enabled=True).values_list("id", flat=True):
        with transaction.atomic():
            rule = Rule.objects.select_for_update().filter(pk=rid, enabled=True).first()
            if not rule:
                continue
            since = timezone.now() - timedelta(minutes=rule.minutes)
            if rule.last_fired and rule.last_fired >= since:
                continue
            if rule.metric == "score_drop":
                runs = Run.objects.filter(
                    revision__dataset__project=rule.project, created__gte=since, status="complete"
                ).order_by("-id")
                last = runs.first()
                prior = (
                    runs.filter(revision=last.revision, evaluator=last.evaluator).exclude(pk=last.pk).first()
                    if last
                    else None
                )
                value = prior.score - last.score if prior else None
            else:
                rows = trace_rows(rule.project.trace_set.filter(start__gte=since))
                value = summarize([serialize(r) for r in rows])[rule.metric]
            if value is not None and value > rule.threshold:
                Alert.objects.create(rule=rule, value=value)
                rule.last_fired = timezone.now()
                rule.save(update_fields=["last_fired"])
