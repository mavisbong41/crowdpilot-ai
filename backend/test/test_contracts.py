import unittest
from unittest.mock import patch, AsyncMock

from models.mission import CoordinatorInput
from services.agent_steps import Forecast, Incident, Resources, Draft
from services.mission_runtime import MissionRuntime, mongodb_mcp


class Contracts(unittest.IsolatedAsyncioTestCase):
    async def test_projected_handoffs_and_draft_write(self):
        runtime = MissionRuntime()
        mission = runtime._register(CoordinatorInput(expected_attendance=50, venue_capacity=60,
                                                     event_name="private"))
        outputs = [
            Forecast(risk_level="low", congestion_zones=["desk"]),
            Incident(incident_type="queue", severity="low", location="desk",
                     required_units=[], actions=[], escalation_needed=False, playbook_found=True),
            Resources(security_staff=0, medical_teams=0, traffic_controllers=0,
                      deployment_zone="desk", deployment_priority="low",
                      deployment_plan=[], template_found=True),
            Draft(mission_name="demo", objective="inform", deployment_summary=[],
                  success_criteria=[], actions=[dict(action="Check queue", location="desk",
                                                    impact="Review demand", confidence=94)]),
        ]
        with patch("services.mission_runtime.invoke", side_effect=outputs) as run, patch.object(
            mongodb_mcp, "insert_one", new_callable=AsyncMock
        ) as write:
            await runtime._run(mission)
            self.assertNotIn("private", str(run.await_args_list))
            self.assertNotIn("actions", run.await_args_list[2].args[1])
            self.assertEqual(write.await_args.args[0], "missions")
            action = mission.events[-2]["action"]
            self.assertEqual(action["description"], "Check queue")
            self.assertNotIn("confidence", action)

    async def test_failed_write_is_not_success(self):
        with patch("mcp_tools.mongodb_tool.mongodb_mcp_client.call_tool") as call:
            call.return_value.isError = True
            with self.assertRaises(RuntimeError):
                await mongodb_mcp.insert_one("missions", {})
