import asyncio
import unittest
from unittest.mock import patch

from config import settings
from models.mission import CoordinatorInput
from routes.missions import mission_events, start_mission, mission_runtime


class StreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_completion_during_replay_is_delivered_once(self):
        payload = CoordinatorInput(expected_attendance=35, venue_capacity=50)
        resume = asyncio.Event()
        started = asyncio.Event()
        received = []

        async def run(record):
            await mission_runtime._emit(record, "mission_started")
            started.set()
            await resume.wait()
            record.status = "completed"
            await mission_runtime._emit(record, "mission_completed")

        class Socket:
            async def accept(self):
                pass

            async def send_json(self, event):
                received.append(event["type"])
                if len(received) == 1:
                    resume.set()
                    await asyncio.sleep(0)

        with patch.object(settings, "demo_mode", True), patch.object(mission_runtime, "_run_demo", run):
            info = await asyncio.wait_for(start_mission(payload), 2)
            self.assertEqual(info["status"], "running")
            await asyncio.wait_for(started.wait(), 2)
            await asyncio.wait_for(mission_events(Socket(), info["mission_id"]), 2)
            self.assertEqual(received, ["mission_started", "mission_completed"])
            self.assertFalse(mission_runtime.get(info["mission_id"]).subscribers)

    async def test_failed_task_has_terminal_event(self):
        with patch.object(settings, "demo_mode", True), patch.object(
            mission_runtime, "_run_demo", side_effect=RuntimeError("private")
        ), self.assertLogs(level="ERROR"):
            record = mission_runtime.start(CoordinatorInput(expected_attendance=0, venue_capacity=5))
            await asyncio.gather(*mission_runtime._tasks)
        self.assertEqual(record.status, "failed")
        self.assertEqual(record.events[-1]["type"], "agent_failed")
        self.assertNotIn("private", record.events[-1]["message"])
