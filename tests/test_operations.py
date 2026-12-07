import json
from io import StringIO
from unittest.mock import patch
from urllib.error import HTTPError

from django.core.management import call_command, CommandError
from django.test import TransactionTestCase
from django.utils import timezone
from datetime import timedelta

from agentlens import AgentLens
from lab.models import Trace, Run
from lab.scoring import judge
from lab.usage import target_stats


class OperationsTests(TransactionTestCase):
    def test_seed_worker_regression_and_retention(self):
        with patch.dict("os.environ", {"AGENTLENS_DEMO_PASSWORD": "synthetic-only-for-tests"}):
            call_command("seed", count=12, stdout=StringIO())
            with self.assertRaises(CommandError):
                call_command("seed", count=12, stdout=StringIO())
        for _ in range(2):
            call_command("worker", once=True)
        self.assertEqual(list(Run.objects.order_by("id").values_list("score", flat=True)), [1, 0.875])
        with self.assertRaises(CommandError):
            call_command("regress", "examples/support-routing.json", stdout=StringIO())
        call_command("regress", "examples/support-routing.json", max_drop=0.125, stdout=StringIO())
        Trace.objects.update(end=timezone.now() - timedelta(days=45))
        call_command("prune", days=30, stdout=StringIO())
        self.assertEqual(Trace.objects.count(), 12)
        call_command("prune", days=30, apply=True, stdout=StringIO())
        self.assertEqual(Trace.objects.count(), 0)

    def test_optional_judge_contract(self):
        from io import BytesIO

        result = {
            "choices": [
                {"message": {"content": json.dumps({"score": 0.75, "explanation": "Partial support"})}}
            ],
            "usage": {"prompt_tokens": 200, "completion_tokens": 10},
        }
        with (
            patch.dict(
                "os.environ",
                {
                    "JUDGE_MODEL": "atlas-sim",
                    "JUDGE_KEY": "fixture",
                    "JUDGE_URL": "https://example.invalid/judge",
                },
            ),
            patch("lab.scoring.urlopen", return_value=BytesIO(json.dumps(result).encode())),
        ):
            value, reason, details = judge("groundedness", {"input": "a", "expected": "b"}, "b")
        self.assertEqual((value, reason, details["prompt_version"]), (0.75, "Partial support", "1"))
        self.assertAlmostEqual(details["estimated_cost"], 0.000115)

    def test_comparison_usage(self):
        stats = target_stats(
            [{"usage": {"input_tokens": 5, "latency_ms": 2}}, {"usage": {"input_tokens": 3, "latency_ms": 6}}]
        )
        self.assertEqual(stats["input_tokens"], 8)
        self.assertEqual(stats["latency_ms"], 4)
        self.assertIsNone(stats["estimated_cost"])

    def test_non_retryable_sdk_rejection_and_overflow(self):
        client = AgentLens("fixture", batch_size=1, capacity=1, retries=0)
        with patch.object(client, "_send", side_effect=HTTPError("http://localhost", 401, "no", {}, None)):
            with client.trace("rejected"):
                pass
        self.assertEqual(client.dropped, 1)
        with patch.object(client, "_send", side_effect=OSError):
            with client.trace("pending"):
                pass
            with client.trace("overflow"):
                pass
            self.assertFalse(client.shutdown())
        self.assertEqual(client.dropped, 2)
