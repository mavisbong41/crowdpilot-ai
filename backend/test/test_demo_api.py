import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from config import settings
from main import app


class DemoApiTests(unittest.TestCase):
    def test_start_stream_decide_and_replay(self):
        with patch.object(settings, "demo_mode", True), TestClient(app) as client:
            response = client.post("/api/mission/start", json={
                "event_name": "Test event", "expected_attendance": 35, "venue_capacity": 50,
            })
            self.assertEqual(response.status_code, 202)
            mission_id = response.json()["mission_id"]
            url = f"/api/mission/ws/{mission_id}"
            events = []
            with client.websocket_connect(url) as socket:
                for _ in range(50):
                    event = socket.receive_json()
                    events.append(event)
                    if event["type"] in ("mission_completed", "agent_failed"):
                        break
            self.assertEqual(events[-1]["type"], "mission_completed")
            self.assertEqual(events[-1]["result"]["agents"]["forecast"]["utilization_ratio"], 0.7)
            self.assertEqual(sum(e["type"] == "action_generated" for e in events), 3)
            path = f"/api/mission/{mission_id}"
            decision = client.post(path + "/actions/0/decision", json={"decision": "approved"})
            self.assertEqual(decision.status_code, 200)
            self.assertEqual(client.get(path).json()["action_decisions"], {"0": "approved"})
            with client.websocket_connect(url) as socket:
                self.assertEqual([socket.receive_json() for _ in events], events)
