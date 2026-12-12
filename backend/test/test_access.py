import hashlib
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from planning.api import install
from planning.access import DEMO
from planning.store import transaction


def auth(token):
    return {"Authorization": "Bearer " + token}


class AccessTests(unittest.TestCase):
    def test_scoped_listing_and_default_deny(self):
        with tempfile.TemporaryDirectory() as folder:
            path = folder + "/plans.db"
            app = FastAPI()
            install(app, database=path)
            client = TestClient(app)
            with transaction(path, True) as db:
                for i, scope in enumerate([("Orchid", "Hall A"), ("Lotus", "Hall A"), ("Orchid", "Hall B")]):
                    db.execute("INSERT INTO plans VALUES (?,?,?,'a',1,'draft','h','{}',0,NULL,NULL)",
                               (str(i), *scope))
            url = "/api/planning/plans"
            self.assertEqual(client.get(url).status_code, 401)
            self.assertEqual(client.get(url, headers=auth("demo-planner")).status_code, 401)
            digest = hashlib.sha256(b"fixture").hexdigest()
            entries = {digest: DEMO["demo-planner"].model_dump()}
            with patch.dict(os.environ, PLANNING_IDENTITIES=json.dumps(entries)):
                response = client.get(url, headers={**auth("fixture"), "X-Tenant": "Lotus"})
                self.assertEqual([x["id"] for x in response.json()], ["0"])
                self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(client.get(url, headers=auth("fixture")).status_code, 401)
