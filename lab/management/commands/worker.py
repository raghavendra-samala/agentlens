import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections, OperationalError
from lab.alerts import check_alerts
from lab.evaluations import process_one


class Command(BaseCommand):
    help = "Process durable evaluation jobs and check alert windows"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        next_check = 0.0
        while True:
            close_old_connections()
            try:
                work = process_one()
                if time.monotonic() >= next_check:
                    check_alerts()
                    next_check = time.monotonic() + 10
            except OperationalError:
                if options["once"]:
                    raise
                self.stderr.write("Database unavailable; retrying")
                work = False
            if options["once"]:
                return
            if not work:
                time.sleep(1)
