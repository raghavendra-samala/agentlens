import json
from unittest.mock import patch
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from lab.accounts import workspace
from lab.models import Project
from tests.test_platform import CASES


class MembershipAndReadiness(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user("workspace-owner")
        self.editor = User.objects.create_user("workspace-editor")
        self.project = workspace(self.owner, "Shared workspace")
        self.client.force_login(self.owner)
        self.base = f"/api/p/{self.project.pk}/"

    def post(self, path, data):
        return self.client.post(path, json.dumps(data), content_type="application/json")

    def test_owner_editor_read_only_transitions(self):
        role = {"action": "member", "role": "editor", "username": self.editor.username}
        self.assertEqual(self.post(self.base + "settings", role).status_code, 200)
        self.assertEqual(
            self.post(self.base + "settings", {"action": "rename", "name": "Reviewed project"}).status_code,
            200,
        )
        self.assertEqual(Project.objects.get().name, "Reviewed project")
        self.client.force_login(self.editor)
        self.assertEqual(
            self.post(self.base + "datasets", {"name": "Eval cases", "cases": CASES}).status_code, 200
        )
        self.assertEqual(self.post(self.base + "settings", {"action": "issue"}).status_code, 403)
        self.assertEqual(
            self.post(
                "/api/projects", {"workspace_id": self.project.workspace_id, "name": "Forbidden"}
            ).status_code,
            403,
        )
        self.client.force_login(self.owner)
        self.post(self.base + "settings", {**role, "role": "viewer"})
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(self.base + "datasets").status_code, 200)
        self.assertEqual(
            self.post(self.base + "datasets", {"name": "Forbidden", "cases": CASES}).status_code, 403
        )

    def test_scoped_resource_ids_with_access_to_two_projects(self):
        sibling = Project.objects.create(workspace=self.project.workspace, name="Sibling")
        rev = self.post(self.base + "datasets", {"name": "Owned cases", "cases": CASES}).json()["revision"]
        self.assertEqual(self.client.get(f"/api/p/{sibling.pk}/revisions/{rev}").status_code, 404)
        self.assertEqual(
            self.post(
                f"/api/p/{sibling.pk}/runs",
                {"revision": rev, "evaluator": "exact", "target": "baseline", "prompt": "v1"},
            ).status_code,
            404,
        )

    def test_health_metrics_and_resource_limits(self):
        self.assertEqual(self.client.get("/health/live").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/health/ready").status_code, 200)
        self.assertEqual(self.client.get("/health/unknown").status_code, 404)
        self.assertContains(self.client.get("/metrics"), "agentlens_queued_runs 0")
        response = self.client.post("/v1/traces", b"a" * 1048577, content_type="application/json")
        self.assertEqual(response.status_code, 413)
        with patch("lab.middleware.cache.incr", return_value=601):
            self.assertEqual(self.post("/v1/traces", {}).status_code, 429)
        with patch("lab.middleware.cache.incr", return_value=36):
            self.assertEqual(self.post("/auth/login", {}).status_code, 429)
        self.client.logout()
        self.assertEqual(self.client.get("/metrics").status_code, 401)
