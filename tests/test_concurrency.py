import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.contrib.auth.models import User
from django.db import connections
from django.test import Client, TransactionTestCase
from lab.accounts import workspace
from lab.models import Span, Trace
from lab.telemetry import issue_key
from tests.test_platform import envelope


class ConcurrentIntake(TransactionTestCase):
    def test_retrying_same_envelope_has_one_result(self):
        project = workspace(User.objects.create_user("load-user"), "load")
        secret = issue_key(project)
        event = envelope()
        ready = Barrier(4)

        def deliver(_):
            client = Client()
            ready.wait(timeout=10)
            try:
                for attempt in range(10):
                    response = client.post(
                        "/v1/traces",
                        {"traces": [event]},
                        content_type="application/json",
                        HTTP_AUTHORIZATION="Bearer " + secret,
                    )
                    if response.status_code != 503:
                        self.assertEqual(response.status_code, 200)
                        return response.json()["added_spans"]
                    time.sleep(0.03 * (attempt + 1))
                self.fail("Transient contention did not resolve")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(4) as workers:
            self.assertEqual(sum(workers.map(deliver, range(4))), 2)
        self.assertEqual((Trace.objects.count(), Span.objects.count()), (1, 2))
