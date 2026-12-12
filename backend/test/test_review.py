import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from planning.access import DEMO
from planning.api import install
from planning.optimizer import RateCard
from test.test_access import auth


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = folder.name + "/plans.db"
        self.restart()
        self.proposal = {"budget_minor": 65000}
        self.root = "/api/planning/plans"
        self.plan = self.client.post(self.root, json=self.proposal, headers=auth("demo-planner")).json()
        self.url = self.root + "/" + self.plan["id"]
        self.version = {k: self.plan[k] for k in ("revision", "digest")}

    def restart(self):
        app = FastAPI()
        install(app, demo=True, database=self.path)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def post(self, role="reviewer", action="decision", **fields):
        if action == "decision":
            fields.setdefault("decision", "approved")
        return self.client.post(self.url + "/" + action, headers=auth("demo-" + role),
                                json={**self.version, **fields})

    def test_visibility_and_roles(self):
        self.assertEqual(self.client.get(self.url, headers=auth("demo-other")).status_code, 404)
        self.assertEqual(self.post("other").status_code, 404)
        self.assertEqual(self.post("planner").status_code, 403)
        self.assertEqual(self.post(tenant="Lotus").status_code, 422)
        with patch.dict(DEMO, {"self": DEMO["demo-reviewer"]
                               .model_copy(update={"subject": "Mei"})}):
            self.assertEqual(self.client.post(self.url + "/decision", headers=auth("self"),
                            json={**self.version, "decision": "approved"}).status_code, 403)

    def test_version_invalidates_approval(self):
        self.assertEqual(self.post().status_code, 200)
        revised = self.post("planner", "revise", proposal={"budget_minor": 58000}).json()
        self.assertEqual(revised["state"], "pending")
        self.assertEqual(self.post("executor", "simulate").status_code, 409)
        self.version = {k: revised[k] for k in self.version}
        self.assertEqual(self.post("executor", "simulate").status_code, 409)
        self.assertEqual(self.post(decision="rejected").status_code, 200)
        self.assertEqual(self.post().status_code, 409)

    def test_restart_and_parallel_retry(self):
        self.assertEqual(self.post().status_code, 200)
        self.restart()
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: self.post("executor", "simulate").json(), range(4)))
        self.assertEqual(len({item["receipt"] for item in results}), 1)
        self.assertNotIn("quote", results[0])
        self.assertEqual([e["event"] for e in results[0]["events"]], ["submitted", "approved", "simulated"])
        self.assertEqual(self.post("planner", "revise", proposal=self.proposal).status_code, 409)

    def test_revalidation(self):
        with patch("planning.review.current_rates", return_value=RateCard(version="new")):
            self.assertEqual(self.post().status_code, 409)
        with patch("planning.review.time.time", return_value=self.plan["expires"] + 1):
            self.assertEqual(self.post().status_code, 409)
        self.assertEqual(self.post(digest="f" * 64).status_code, 409)
        response = self.client.post(self.root, json={"budget_minor": 50000}, headers=auth("demo-planner"))
        self.assertEqual(response.status_code, 409)
