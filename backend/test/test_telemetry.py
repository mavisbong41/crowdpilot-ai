import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from planning.api import install


class TelemetryTests(unittest.TestCase):
    def test_no_secrets_or_object_ids(self):
        app = FastAPI()
        install(app)
        with self.assertLogs("uvicorn.error", "INFO") as logs:
            response = TestClient(app).get("/api/planning/plans/private-object",
                                          headers={"Authorization": "Bearer demo-planner"})
        self.assertEqual(response.status_code, 401)
        self.assertIn(response.headers["x-request-id"], str(logs.output))
        self.assertNotIn("private-object", str(logs.output))
        self.assertNotIn("demo-planner", str(logs.output))
