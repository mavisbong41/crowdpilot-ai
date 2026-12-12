import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from planning.access import DEMO
from planning.api import install
from planning.playbooks import QUERIES, evidence, retrieve
from test.test_access import auth


class PlaybookTests(unittest.TestCase):
    def test_scope_and_no_answer(self):
        self.assertIsNone(evidence(DEMO["demo-other"], True, "min_cost"))
        self.assertEqual(retrieve(DEMO["demo-planner"], True, "parking"), [])
        for reason in QUERIES:
            self.assertIsNotNone(evidence(DEMO["demo-planner"], True, reason))

    def test_contract(self):
        app = FastAPI()
        install(app, demo=True)
        client = TestClient(app)
        for budget in [50000, 58000, 65000]:
            result = client.post("/api/planning/brief", headers=auth("demo-planner"),
                                 json={"budget_minor": budget}).json()
            self.assertIn("v1", result["evidence"]["ref"])
            self.assertNotIn("tenant", result["evidence"])

    def test_intent_expansion(self):
        actor = DEMO["demo-planner"]
        self.assertEqual(retrieve(actor, True, "floater", hybrid=False), [])
        self.assertEqual(retrieve(actor, True, "floater")[0].topic, "reserve")
