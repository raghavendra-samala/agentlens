from datetime import timedelta
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from lab.models import Trace


class Command(BaseCommand):
    help = "Preview or apply operator-selected telemetry retention"

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, required=True)
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        if options["days"] < 1:
            raise CommandError("Retention must be at least one day")
        rows = Trace.objects.filter(end__lt=timezone.now() - timedelta(days=options["days"]))
        self.stdout.write(f"Matching traces: {rows.count()}")
        if options["apply"]:
            rows.delete()
