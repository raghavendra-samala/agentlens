from django.conf import settings
from django.db import models


class Workspace(models.Model):
    name = models.CharField(max_length=120)


class Membership(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, default="owner")

    class Meta:
        unique_together = [("workspace", "user")]


class Project(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)


class Key(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    prefix = models.CharField(max_length=14)
    revoked = models.BooleanField(default=False)


class Trace(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    uid = models.CharField(max_length=32)
    name = models.CharField(max_length=160)
    session = models.CharField(max_length=120, blank=True)
    environment = models.CharField(max_length=64)
    start = models.DateTimeField()
    end = models.DateTimeField()
    status = models.CharField(max_length=8)
    duration = models.FloatField()
    details = models.JSONField(default=dict)

    class Meta:
        unique_together = [("project", "uid")]
        indexes = [models.Index(fields=["project", "-start"]), models.Index(fields=["project", "session"])]


class Span(models.Model):
    trace = models.ForeignKey(Trace, on_delete=models.CASCADE, related_name="spans")
    uid = models.CharField(max_length=16)
    parent = models.CharField(max_length=16, blank=True)
    name = models.CharField(max_length=160)
    kind = models.CharField(max_length=16)
    model = models.CharField(max_length=120, blank=True)
    provider = models.CharField(max_length=80, blank=True)
    start = models.DateTimeField()
    end = models.DateTimeField()
    status = models.CharField(max_length=8)
    input_tokens = models.PositiveIntegerField(null=True)
    output_tokens = models.PositiveIntegerField(null=True)
    cost = models.DecimalField(max_digits=18, decimal_places=9, null=True)
    details = models.JSONField(default=dict)

    class Meta:
        unique_together = [("trace", "uid")]
        indexes = [models.Index(fields=["model", "trace"])]


class Dataset(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)


class Revision(models.Model):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="revisions")
    created = models.DateTimeField(auto_now_add=True)
    cases = models.JSONField()


class Run(models.Model):
    revision = models.ForeignKey(Revision, on_delete=models.CASCADE)
    target = models.CharField(max_length=80)
    prompt = models.CharField(max_length=100)
    evaluator = models.CharField(max_length=40)
    version = models.CharField(max_length=10, default="1")
    created = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=16, default="queued", db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    lease = models.DateTimeField(null=True)
    score = models.FloatField(null=True)
    elapsed_ms = models.FloatField(null=True)
    results = models.JSONField(default=list)
    error = models.CharField(max_length=200, blank=True)
    review = models.JSONField(default=dict)


class Rule(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    metric = models.CharField(max_length=32)
    threshold = models.FloatField()
    minutes = models.PositiveIntegerField(default=60)
    enabled = models.BooleanField(default=True)
    last_fired = models.DateTimeField(null=True)


class Alert(models.Model):
    rule = models.ForeignKey(Rule, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    value = models.FloatField()
    acknowledged = models.BooleanField(default=False)
