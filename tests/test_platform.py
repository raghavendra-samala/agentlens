from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import OperationalError
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from lab.accounts import workspace
from lab.alerts import check_alerts
from lab.evaluations import process_one
from lab.models import Alert, Membership, Rule, Run, Span, Trace
from lab.scoring import parse_cases, score
from lab.telemetry import issue_key

CASES = [
    {
        "id": "a",
        "input": "Invoice",
        "expected": "billing",
        "outputs": {"baseline": "billing", "candidate": "shipping"},
    }
]


def envelope():
    now = timezone.now()
    start, end = now.isoformat(), (now + timedelta(seconds=1)).isoformat()
    common = {"name": "classify", "start": start, "end": end, "status": "ok"}
    return {
        **common,
        "uid": "a" * 32,
        "session": "session-a",
        "environment": "test",
        "spans": [
            {
                **common,
                "uid": "1" * 16,
                "parent": "2" * 16,
                "kind": "llm",
                "model": "atlas-sim",
                "input_tokens": 100,
                "output_tokens": 20,
            },
            {**common, "uid": "2" * 16, "kind": "agent"},
        ],
    }


class PlatformTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("owner")
        self.project = workspace(self.user, "space")
        self.other = workspace(User.objects.create_user("other"), "another")
        self.client.force_login(self.user)
        self.secret = issue_key(self.project)
        self.base = f"/api/p/{self.project.pk}/"

    def post(self, path, data):
        return self.client.post(path, data, content_type="application/json")

    def ingest(self, *items):
        return self.client.post(
            "/v1/traces",
            {"traces": list(items)},
            content_type="application/json",
            HTTP_AUTHORIZATION="Bearer " + self.secret,
        )

    def test_auth(self):
        self.client.logout()
        self.assertEqual(self.client.get("/api/projects").status_code, 401)
        creds = {"username": "new", "password": "local-registered-fixture"}
        self.assertEqual(self.post("/auth/register", creds).status_code, 200)
        self.assertEqual(len(self.client.get("/api/projects").json()["projects"]), 1)
        self.post("/auth/logout", {})
        self.assertEqual(self.post("/auth/login", {**creds, "password": "wrong"}).status_code, 401)
        self.assertEqual(self.post("/auth/login", creds).status_code, 200)
        self.assertEqual(self.post("/auth/register", creds).status_code, 400)

    def test_isolation_and_revocation(self):
        for suffix in ("traces", "overview", "sessions", "settings", "datasets", "runs", "alerts"):
            self.assertEqual(self.client.get(f"/api/p/{self.other.pk}/{suffix}").status_code, 404)
        self.assertEqual(self.post("/v1/traces", {"traces": []}).status_code, 401)
        key = self.project.key_set.get()
        self.assertNotEqual(key.digest, self.secret)
        self.post(self.base + "settings", {"action": "revoke", "id": key.pk})
        self.assertEqual(self.ingest(envelope()).status_code, 401)
        Membership.objects.filter(user=self.user).update(role="viewer")
        self.assertEqual(self.post(self.base + "settings", {"action": "issue"}).status_code, 403)
        self.assertEqual(self.post(self.base + "datasets", {}).status_code, 403)

    def test_late_parent_duplicate_and_analytics(self):
        obj = envelope()
        child, parent = obj["spans"]
        self.assertEqual(self.ingest({**obj, "spans": [child]}).json()["added_spans"], 1)
        self.assertEqual(self.ingest({**obj, "spans": [parent, child]}).json()["added_spans"], 1)
        self.assertEqual(self.ingest(obj).json()["added_spans"], 0)
        d = self.client.get(self.base + "overview?model=atlas-sim").json()
        self.assertEqual(
            (d["count"], d["spans"], d["p95"], d["input_tokens"], d["sessions"]), (1, 2, 1000, 100, 1)
        )
        self.assertAlmostEqual(d["cost"], 0.00008)
        self.assertEqual(
            self.client.get(self.base + "traces/" + obj["uid"]).json()["spans"][0]["parent"], parent["uid"]
        )
        self.assertEqual(self.client.get(self.base + "traces?environment=absent").json()["total"], 0)
        self.assertEqual(self.client.get(self.base + "sessions").json()[0]["count"], 1)

    def test_cycle_and_inverted_time_roll_back(self):
        obj = envelope()
        obj["spans"][1]["parent"] = obj["spans"][0]["uid"]
        self.assertEqual(self.ingest(obj).status_code, 400)
        self.assertEqual(Trace.objects.count(), 0)
        obj = envelope()
        obj["spans"][0]["end"] = "2000-01-01T00:00:00Z"
        self.assertEqual(self.ingest(obj).status_code, 400)
        self.assertEqual(Span.objects.count(), 0)

    @override_settings(CAPTURE_PAYLOADS=False)
    def test_unknown_cost_and_privacy(self):
        obj = envelope()
        obj["input"] = "private"
        obj["attributes"] = {"api_key": "private"}
        obj["spans"][0].pop("output_tokens")
        self.ingest(obj)
        trace = Trace.objects.get()
        self.assertNotIn("input", trace.details)
        self.assertEqual(trace.details["attributes"]["api_key"], "[redacted]")
        d = self.client.get(self.base + "overview").json()
        self.assertIsNone(d["cost"])
        self.assertIsNone(d["output_tokens"])

    def test_pagination_and_search(self):
        obj = envelope()
        self.ingest(*[{**obj, "spans": [], "uid": f"{i + 1:032x}", "name": f"lookup-{i}"} for i in range(29)])
        data = self.client.get(self.base + "traces?page=2&q=lookup").json()
        self.assertEqual((data["total"], len(data["rows"])), (29, 4))

    def test_dataset_runs_alerts_and_comparison(self):
        created = self.post(self.base + "datasets", {"name": "Routing", "cases": CASES}).json()
        rev = created["revision"]
        self.assertEqual(self.client.get(self.base + f"revisions/{rev}").json(), CASES)
        other = self.client.get(f"/api/p/{self.other.pk}/revisions/{rev}")
        self.assertEqual(other.status_code, 404)
        ids = []
        for target in ("baseline", "candidate"):
            item = self.post(
                self.base + "runs",
                {"revision": rev, "target": target, "evaluator": "normalized", "prompt": "triage"},
            ).json()
            ids.append(item["id"])
            self.assertTrue(process_one())
        comparison = self.client.get(self.base + f"runs/{ids[1]}?baseline={ids[0]}").json()
        self.assertTrue(comparison["comparison"][0]["new_failure"])
        rid = self.post(
            self.base + "alerts", {"metric": "score_drop", "threshold": 0.1, "minutes": 60}
        ).json()["id"]
        check_alerts()
        check_alerts()
        self.assertEqual(Alert.objects.filter(rule_id=rid).count(), 1)
        self.post(self.base + "alerts", {"action": "ack", "id": Alert.objects.get().pk})
        self.assertTrue(Alert.objects.get().acknowledged)
        self.post(self.base + "alerts", {"action": "toggle", "id": rid, "enabled": False})
        self.assertFalse(Rule.objects.get().enabled)

    def test_worker_recovery_cancel_and_timeout(self):
        rev = self.post(self.base + "datasets", {"name": "check", "cases": CASES}).json()["revision"]
        run = Run.objects.create(
            revision_id=rev,
            target="baseline",
            evaluator="exact",
            status="running",
            attempts=1,
            lease=timezone.now() - timedelta(seconds=1),
        )
        with patch("lab.evaluations.evaluate", side_effect=TimeoutError):
            self.assertTrue(process_one())
            self.assertTrue(process_one())
        run.refresh_from_db()
        self.assertEqual((run.attempts, run.status), (3, "failed"))
        run.status = "queued"
        run.save()
        self.post(self.base + "runs", {"action": "cancel", "id": run.pk})
        self.assertFalse(process_one())

    def test_invalid_and_database_failure(self):
        response = self.client.post(
            "/v1/traces",
            data=b"{",
            content_type="application/json",
            HTTP_AUTHORIZATION="Bearer " + self.secret,
        )
        self.assertEqual(response.status_code, 400)
        with patch("lab.views.ingest", side_effect=OperationalError):
            self.assertEqual(self.ingest(envelope()).status_code, 503)
        csrf = Client(enforce_csrf_checks=True)
        self.assertEqual(csrf.post("/auth/login", {}).status_code, 403)
        self.assertEqual(self.post(self.base + "datasets", {"cases": [{"input": "bad"}]}).status_code, 400)


class ScoringTests(TestCase):
    def test_evaluator_contracts(self):
        for rule, expected, actual, meta, wanted in [
            ("exact", "A", "B", {}, 0),
            ("normalized", " A ", "a", {}, 1),
            ("contains", "cat", "a cat", {}, 1),
            ("fields", "", {"x": 1}, {"required": ["x"]}, 1),
            ("schema", "", 1, {"schema": {"type": "string"}}, 0),
            ("length", "", "abc", {"max": 2}, 0),
            ("rules", "", "one", {"keywords": ["one", "two"]}, 0.5),
        ]:
            with self.subTest(rule=rule):
                self.assertEqual(score(rule, {"expected": expected, "metadata": meta}, actual)[0], wanted)
        with self.assertRaises(ValueError):
            score("schema", {"expected": "", "metadata": {"schema": {"$ref": "external"}}}, "x")

    def test_csv_and_duplicate_case_validation(self):
        rows = parse_cases('id,input,expected,outputs\na,question,yes,"{""baseline"":""yes""}"', "csv")
        self.assertEqual(rows[0]["outputs"]["baseline"], "yes")
        with self.assertRaises(ValueError):
            parse_cases(rows + rows)
