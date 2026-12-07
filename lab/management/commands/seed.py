import json
import os
import random
import secrets
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from lab.accounts import workspace
from lab.models import Dataset, Revision, Rule, Run
from lab.telemetry import ingest

WORKFLOWS = [
    ("Customer support", "resolve-ticket"),
    ("Research assistant", "synthesize-evidence"),
    ("Document extraction", "extract-fields"),
    ("SQL analytics", "explain-query"),
    ("Knowledge retrieval", "rank-documents"),
    ("Order assistant", "check-inventory"),
]


def envelope(rng, index, base):
    name, op = WORKFLOWS[index % len(WORKFLOWS)]
    start = base - timedelta(minutes=rng.randrange(0, 7 * 1440))
    length = rng.randrange(220, 3500) * (3 if index % 19 == 0 else 1)
    failed = index % 13 == 0

    def uid(n):
        return format(rng.getrandbits(n), f"0{n // 4}x")

    def t(f):
        return (start + timedelta(milliseconds=length * f)).isoformat()

    root = uid(64)

    def span(name, kind, a, b, parent=root, **extra):
        return dict(uid=uid(64), name=name, kind=kind, start=t(a), end=t(b), parent=parent, **extra)

    return dict(
        uid=uid(128),
        name=name,
        start=t(0),
        end=t(1),
        status="error" if failed else "ok",
        session=f"conversation-{1 + index // 3:03}",
        environment="staging" if index % 5 == 0 else "production",
        tags=["synthetic"],
        input=f"Fixture request {index + 1}",
        output="Tool timeout" if failed else "Completed",
        spans=[
            dict(
                uid=root,
                name="execute-workflow",
                kind="agent",
                start=t(0),
                end=t(1),
                status="error" if failed else "ok",
            ),
            span("retrieve-context", "retrieval", 0.04, 0.28),
            span("load-policy", "tool", 0.09, 0.36),
            span(
                op,
                "llm",
                0.38,
                0.97,
                model="atlas-sim" if index % 3 else "swift-sim",
                provider="fixture",
                input_tokens=rng.randrange(80, 1300),
                output_tokens=rng.randrange(10, 280),
                status="error" if failed else "ok",
                error="Tool deadline exceeded" if failed else "",
            ),
        ],
    )


class Command(BaseCommand):
    help = "Create an isolated synthetic workspace and print the new account password once"

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--count", type=int, default=220)
        parser.add_argument("--username", default="demo")

    @transaction.atomic
    def handle(self, *args, **o):
        if not 1 <= o["count"] <= 10000:
            raise CommandError("Choose 1 to 10000 traces")
        if User.objects.filter(username=o["username"]).exists():
            raise CommandError("Account exists. Use --username for an independent seeded workspace.")
        password = os.getenv("AGENTLENS_DEMO_PASSWORD") or secrets.token_urlsafe(16)
        user = User.objects.create_user(username=o["username"], password=password)
        project = workspace(user, "Synthetic lab")
        project.name = "Agent operations"
        project.save()
        rng = random.Random(o["seed"])
        anchor = timezone.now().replace(second=0, microsecond=0)
        for i in range(o["count"]):
            ingest(project, [envelope(rng, i, anchor)])
        cases = json.loads((Path(settings.BASE_DIR) / "examples/support-routing.json").read_text())
        ds = Dataset.objects.create(project=project, name="Support routing")
        rev = Revision.objects.create(dataset=ds, cases=cases)
        for target in ("baseline", "candidate"):
            Run.objects.create(revision=rev, target=target, prompt=f"triage-{target}", evaluator="normalized")
        Rule.objects.create(project=project, metric="error_rate", threshold=5, minutes=10080)
        self.stdout.write(f"Created {o['count']} traces. Username: {user.username}")
        if not os.getenv("AGENTLENS_DEMO_PASSWORD"):
            self.stdout.write(f"Local demo password (shown once): {password}")
