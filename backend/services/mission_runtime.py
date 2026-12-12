import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
from config import settings
from models.mission import CoordinatorInput
from mcp_tools.mongodb_tool import mongodb_mcp
from google.adk.sessions import InMemorySessionService
from google.genai import types

def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class MissionRecord:
    mission_id: str
    payload: CoordinatorInput
    status: str = "running"
    events: list[dict[str, Any]] = field(default_factory=list)
    subscribers: list[asyncio.Queue] = field(default_factory=list)
    result: "Any | None" = field(default=None)
    action_decisions: dict[int, str] = field(default_factory=dict)


class MissionRuntime:
    def __init__(self) -> None:
        self._tasks: set[asyncio.Task] = set()
        self.missions: dict[str, MissionRecord] = {}
        self.session_service = InMemorySessionService()

    def _register(self, payload: CoordinatorInput) -> MissionRecord:
        mission_id = uuid4().hex
        record = MissionRecord(
            mission_id=mission_id,
            payload=payload,
        )
        self.missions[mission_id] = record
        return record

    async def create(self, payload: CoordinatorInput) -> MissionRecord:
        """CLI callers wait for completion."""
        record = self._register(payload)
        await self._execute(record)
        return record

    def start(self, payload: CoordinatorInput) -> MissionRecord:
        """HTTP callers can subscribe while agents are running."""
        record = self._register(payload)
        task = asyncio.create_task(self._execute(record))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return record

    async def _execute(self, record: MissionRecord) -> None:
        try:
            if settings.demo_mode:
                await self._run_demo(record)
            else:
                await self._run(record)
        except Exception:
            logging.exception("Mission %s failed", record.mission_id)
            record.status = "failed"
            await self._emit(record, "agent_failed", agent=self._current_agent(record),
                             message="Mission failed. Check the backend logs.")

    def get(self, mission_id: str) -> MissionRecord | None:
        return self.missions.get(mission_id)

    async def subscribe(self, mission_id: str) -> asyncio.Queue | None:
        record = self.get(mission_id)
        if record is None:
            return None
        queue: asyncio.Queue = asyncio.Queue()
        record.subscribers.append(queue)
        return queue

    def unsubscribe(self, mission_id: str, queue: asyncio.Queue) -> None:
        record = self.get(mission_id)
        if record and queue in record.subscribers:
            record.subscribers.remove(queue)

    def decide_action(self, mission_id: str, action_index: int, decision: str) -> bool:
        record = self.get(mission_id)
        if record is None or record.result is None:
            return False

        # 改成直接读取 operation 的 actions
        actions = record.result["operation"].get("actions", [])
        if action_index < 0 or action_index >= len(actions):
            return False

        record.action_decisions[action_index] = decision

        if settings.demo_mode:
            return True

        asyncio.create_task(
            mongodb_mcp.update_one(
                "missions",
                {"mission_id": mission_id},
                {f"action_decisions.{action_index}": decision},
            )
        )

        return True

    async def _emit(self, record: MissionRecord, event_type: str, **data: Any) -> None:
        event = {"type": event_type, "timestamp": utc_timestamp(), **data}
        record.events.append(event)
        for queue in list(record.subscribers):
            await queue.put(event)

    async def _run_demo(self, record: MissionRecord) -> None:
        await self._emit(
            record,
            "mission_started",
            mission_id=record.mission_id,
            message="Demo mission started."
        )

        agents = [
            ("coordinator", "Loading event context..."),
            ("forecast", "Forecasting crowd density..."),
            ("incident", "Evaluating incident playbooks..."),
            ("resource", "Allocating resources..."),
            ("action", "Generating operation plan...")
        ]

        for i, (agent, thought) in enumerate(agents):
            await self._emit(
                record,
                "agent_running",
                agent=agent,
                thought=thought,
            )

            await asyncio.sleep(1)

            await self._emit(
                record,
                "activity",
                agent=agent,
                message=f"{agent} completed analysis."
            )

            await self._emit(
                record,
                "agent_completed",
                agent=agent,
            )

            if i < len(agents) - 1:
                await self._emit(
                    record,
                    "agent_handoff",
                    from_agent=agent,
                    to_agent=agents[i + 1][0],
                )

        forecast_json = {
    "risk_level": "critical",
    "utilization_ratio": record.payload.expected_attendance / record.payload.venue_capacity,
    "attendance": record.payload.expected_attendance,
    "capacity": record.payload.venue_capacity,
    "congestion_zones": [
        {
            "zone": "Gate A",
            "level": "critical"
        },
        {
            "zone": "Food Court",
            "level": "high"
        },
        {
            "zone": "North Concourse",
            "level": "medium"
        }
    ]
}

        incident_json = {
            "incident_type": "Crowd Surge",
            "severity": "High",
            "probability": 0.87,
            "location": "Gate A",
            "required_units": [
                "Security Staff",
                "Medical Team",
            ],
        }

        resource_json = {
            "security_staff": 20,
            "medical_teams": 3,
            "traffic_controllers": 10,
            "deployment_zone": "Gate A",
            "deployment_priority": "High",
            "deployment_plan": [
                "Deploy 10 guards to Gate A",
                "Deploy 10 guards to North Concourse",
                "Position medical team near food court",
            ],
        }

        operation_json = {
            "mission_name": f"{record.payload.event_name or 'Event'} Safety Plan",
            "priority": "High",
            "objective": "Prevent crowd surge and maintain safe movement.",
            "actions": [
                "Open Gate C immediately",
                "Deploy additional security at Gate A",
                "Redirect spectators to North Entrance",
            ],
            "deployment_summary": [
                "20 security staff deployed",
                "3 medical teams activated",
            ],
            "success_criteria": [
                "Density below threshold",
                "Queue length under 100m",
            ],
        }

        for index, action_str in enumerate(operation_json["actions"]):
            await self._emit(
                record,
                "action_generated",
                action_index=index,
                action={
                    "action_id": f"ACT-00{index+1}",
                    "description": action_str,
                    "priority": "high",
                    "impact": "Mitigates congestion.",
                },
            )

        record.result = {
            "agents": {
                "forecast": forecast_json,
                "incident": incident_json,
                "resource": resource_json,
            },
            "operation": operation_json,
        }

        record.status = "completed"

        await self._emit(
            record,
            "mission_completed",
            result=record.result,
        )

    async def _run(self, record: MissionRecord) -> None:
        """
        PRODUCTION NATIVE FLOW (No Mock Data)
        Fully compliant with Google Cloud ADK & MongoDB MCP Server specifications.
        """
        import json
        from google.adk.runners import Runner

        from adk_agents.forecast_agent import forecast_agent
        from adk_agents.incident_agent import incident_agent
        from adk_agents.resource_agent import resource_agent
        from adk_agents.operation_agent import operation_agent

        data = record.payload
        try:
            await self._emit(
                record,
                "mission_started",
                mission_id=record.mission_id,
                message=f"Mission compiled for {data.event_name or 'selected event'}.",
            )

            await self._emit(record, "agent_running", agent="coordinator", thought="Analyzing operational context...")

            historical_events = await mongodb_mcp.find("events", {})
            print("STEP 1")
            await self._emit(
                record,
                "activity",
                agent="coordinator",
                message=f"Loaded {len(historical_events)} historical events from MongoDB MCP for pattern comparison."
            )
            print("STEP 2")
            await self._emit(record, "agent_completed", agent="coordinator")
            print("STEP 3")
            await self._emit(record, "agent_handoff", from_agent="coordinator", to_agent="forecast")
            print("STEP 4")
            await self._emit(record, "agent_running", agent="forecast", thought="Invoking Forecast Agent for crowd density analysis...")
            
            record.session = await self.session_service.create_session(
                app_name="crowdpilot",
                user_id="crowdpilot",
            )
            print(f"[SESSION CREATED] {record.session.id}")

            forecast_runner = Runner(
                agent=forecast_agent,
                app_name="crowdpilot",
                session_service=self.session_service
            )
            forecast_prompt = types.Content(
                role="user",
                parts=[types.Part(text=json.dumps(record.payload.model_dump(mode="json")))])
            
            print(f"[FORECAST RUNNER] using session.id = {record.session.id}")
            
            forecast_response = ""
            async for event in forecast_runner.run_async(user_id="crowdpilot", session_id=record.session.id, new_message=forecast_prompt):
                if event.is_final_response():
                    if event.content and hasattr(event.content, 'parts') and event.content.parts:
                        forecast_response = event.content.parts[0].text or ""
                    
            if not forecast_response.strip():
                raise RuntimeError("Forecast Agent returned an empty response (likely 429 Rate Limit).")

            try:
                clean = forecast_response.strip().replace("```json", "").replace("```", "").strip()
                forecast_json = json.loads(clean)
            except json.JSONDecodeError as e:
                raise RuntimeError(f"Forecast agent returned invalid JSON: {forecast_response!r}") from e

            forecast_json.update(
                attendance=data.expected_attendance,
                capacity=data.venue_capacity,
                utilization_ratio=data.expected_attendance / data.venue_capacity,
            )
            await self._emit(record, "activity", agent="forecast", message=f"Risk assessment concluded: {forecast_json.get('risk_level', 'unknown')} risk layer generated.")
            await self._emit(record, "agent_completed", agent="forecast", output=forecast_json)
            await self._emit(record, "agent_handoff", from_agent="forecast", to_agent="incident")
            
            print("[RATE LIMIT PROTECTION] waiting 15 seconds...")
            await asyncio.sleep(15)
            
            await self._emit(record, "agent_running", agent="incident", thought="Evaluating risks against MongoDB playbooks...")

            incident_runner = Runner(
                agent=incident_agent,
                app_name="crowdpilot",
                session_service=self.session_service,
            )
            incident_prompt = types.Content(
                role="user",
                parts=[
                    types.Part(
                        text=json.dumps({"forecast": forecast_json, "incidents": [
                            item.model_dump(mode="json") for item in data.incident_data
                        ]})
                    )
                ]
            )
            print(f"[INCIDENT RUNNER] using session.id = {record.session.id}")

            incident_response = ""
            async for event in incident_runner.run_async(user_id="crowdpilot", session_id=record.session.id, new_message=incident_prompt):
                if event.is_final_response():
                    if event.content and hasattr(event.content, 'parts') and event.content.parts:
                        incident_response = event.content.parts[0].text or ""
                    
            if not incident_response.strip():
                raise RuntimeError("Incident Agent returned an empty response (likely 429 Rate Limit).")
                    
            try:
                clean = incident_response.strip().replace("```json", "").replace("```", "").strip()
                incident_json = json.loads(clean)
            except json.JSONDecodeError as e:
                raise RuntimeError(f"Incident agent returned invalid JSON: {incident_response!r}") from e

            await self._emit(record, "activity", agent="incident", message=f"Incident pattern classified: {incident_json.get('incident_type', 'None')}. Review the proposed response.")
            await self._emit(record, "agent_completed", agent="incident", output=incident_json)
            await self._emit(record, "agent_handoff", from_agent="incident", to_agent="resource")
            
            print("[RATE LIMIT PROTECTION] waiting 15 seconds...")
            await asyncio.sleep(15)
            
            await self._emit(record, "agent_running", agent="resource", thought="Calculating security and medical assets...")

            resource_runner = Runner(
                agent=resource_agent,
                app_name="crowdpilot",
                session_service=self.session_service,
            )
            resource_prompt = types.Content(
                role="user",
                parts=[
                    types.Part(
                        text=json.dumps(incident_json)
                    )
                ]
            )
            print(f"[RESOURCE RUNNER] using session.id = {record.session.id}")

            resource_response = ""
            async for event in resource_runner.run_async(user_id="crowdpilot", session_id=record.session.id, new_message=resource_prompt):
                if event.is_final_response():
                    if event.content and hasattr(event.content, 'parts') and event.content.parts:
                        resource_response = event.content.parts[0].text or ""
                    
            if not resource_response.strip():
                raise RuntimeError("Resource Agent returned an empty response (likely 429 Rate Limit).")

            try:
                clean = resource_response.strip().replace("```json", "").replace("```", "").strip()
                resource_json = json.loads(clean)
            except json.JSONDecodeError as e:
                raise RuntimeError(f"Resource agent returned invalid JSON: {resource_response!r}") from e

            await self._emit(record, "activity", agent="resource", message=f"Resource allocation finalized. Required units mapped to affected sectors.")
            await self._emit(record, "agent_completed", agent="resource", output=resource_json)
            await self._emit(record, "agent_handoff", from_agent="resource", to_agent="action")

            print("[RATE LIMIT PROTECTION] waiting 15 seconds...")
            await asyncio.sleep(15)
            
            await self._emit(record, "agent_running", agent="action", thought="Compiling final operational deployment plan...")

            operation_runner = Runner(
                agent=operation_agent,
                app_name="crowdpilot",
                session_service=self.session_service,
            )
            combined_context = {
                "forecast": forecast_json,
                "incident": incident_json,
                "resource": resource_json
            }
            operation_prompt = types.Content(
                role="user",
                parts=[types.Part(text=json.dumps(combined_context))]
                )
            print(f"[OPERATION RUNNER] using session.id = {record.session.id}")

            operation_response = ""
            async for event in operation_runner.run_async(user_id="crowdpilot", session_id=record.session.id, new_message=operation_prompt):
                if event.is_final_response():
                    if event.content and hasattr(event.content, 'parts') and event.content.parts:
                        operation_response = event.content.parts[0].text or ""
                    
            if not operation_response.strip():
                raise RuntimeError("Operation Agent returned an empty response (likely 429 Rate Limit).")

            try:
                clean = operation_response.strip().replace("```json", "").replace("```", "").strip()
                operation_json = json.loads(clean)
            except json.JSONDecodeError as e:
                raise RuntimeError(f"Operation agent returned invalid JSON: {operation_response!r}") from e

            for index, action_str in enumerate(operation_json.get("actions", [])):
                action = {
                    "action_id": f"ACT-00{index+1}",
                    "description": action_str,
                    "priority": operation_json.get("priority", "medium"),
                    "impact": "Mitigates critical congestion layer."
                }
                await self._emit(
                    record,
                    "action_generated",
                    action_index=index,
                    action=action
                )

            await self._emit(record, "activity", agent="action", message="Draft plan generated for operator review.")
            await self._emit(record, "agent_completed", agent="action", output=operation_json)

            await mongodb_mcp.insert_one(
                "mission_results",
                {
                    "mission_id": record.mission_id,
                    "event_name": data.event_name,
                    "status": "completed",
                    "updated_at": utc_timestamp(),
                    "pipeline_payload": combined_context
                }
            )

            record.result = {
                "agents": {
                    "forecast": forecast_json,
                    "incident": incident_json,
                    "resource": resource_json
                },
                "operation": operation_json
            }
            record.status = "completed"

            await self._emit(
                record,
                "mission_completed",
                result=record.result
            )

        except Exception as exc:
            import traceback
            print("\n========== FULL ERROR ==========")
            traceback.print_exc()
            print("ERROR:", exc)
            print("================================\n")
            
            record.status = "failed"
            await self._emit(
                record,
                "agent_failed",
                agent=self._current_agent(record),
                message="Agent execution failed. Check the backend logs."
                )
            
    @staticmethod
    def _current_agent(record: MissionRecord) -> str:
        for event in reversed(record.events):
            if event["type"] == "agent_running":
                return event["agent"]
        return "coordinator"
    
    


mission_runtime = MissionRuntime()