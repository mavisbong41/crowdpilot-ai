import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
from config import settings
from models.mission import CoordinatorInput
from mcp_tools.mongodb_tool import mongodb_mcp
from services.agent_steps import Action, Draft, Forecast, Incident, Resources, invoke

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
            logging.error("Mission %s failed", record.mission_id)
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

    async def decide_action(self, mission_id: str, action_index: int, decision: str) -> bool:
        record = self.get(mission_id)
        if record is None or record.result is None:
            return False

        # 改成直接读取 operation 的 actions
        actions = record.result["operation"].get("actions", [])
        if action_index < 0 or action_index >= len(actions):
            return False

        if not settings.demo_mode:
            await mongodb_mcp.update_one(
                "missions", {"mission_id": mission_id},
                {f"action_decisions.{action_index}": decision},
            )
        record.action_decisions[action_index] = decision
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

        for index, description in enumerate(operation_json["actions"]):
            action = Action(action=description, location="Demo venue",
                            priority="high", impact="Illustrative only")
            await self._emit(record, "action_generated", action_index=index, action=action.event(index))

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
        from adk_agents.forecast_agent import forecast_agent
        from adk_agents.incident_agent import incident_agent
        from adk_agents.resource_agent import resource_agent
        from adk_agents.operation_agent import operation_agent

        data = record.payload
        await self._emit(record, "mission_started", mission_id=record.mission_id,
                         message="Preparing draft for review.")
        await self._emit(record, "agent_completed", agent="coordinator")

        async def step(previous, name, agent, payload, schema):
            await self._emit(record, "agent_handoff", from_agent=previous, to_agent=name)
            await self._emit(record, "agent_running", agent=name, thought=f"Running {name}")
            output = await invoke(agent, payload, schema, record.mission_id)
            if isinstance(output, Incident) and not output.playbook_found:
                raise ValueError("Missing playbook")
            if isinstance(output, Resources) and not output.template_found:
                raise ValueError("Missing resource template")
            await self._emit(record, "agent_completed", agent=name)
            return output

        forecast = await step("coordinator", "forecast", forecast_agent,
                              data.model_dump(include={"expected_attendance", "venue_capacity",
                                                       "weather_condition", "time_window"}), Forecast)
        context = {"forecast": dict(forecast.model_dump(), attendance=data.expected_attendance,
                                    capacity=data.venue_capacity,
                                    utilization_ratio=data.expected_attendance / data.venue_capacity)}
        incident = await step("forecast", "incident", incident_agent, {
            **context, "incidents": [item.model_dump(include={"location", "severity", "status"})
                                     for item in data.incident_data],
        }, Incident)
        context["incident"] = incident.model_dump()
        resource = await step("incident", "resource", resource_agent, incident.model_dump(
            include={"severity", "location", "required_units", "incident_type"}), Resources)
        context["resource"] = resource.model_dump()
        draft = await step("resource", "action", operation_agent, context, Draft)
        result = {"agents": context, "operation": draft.model_dump()}
        await mongodb_mcp.insert_one("missions", {
            "mission_id": record.mission_id, "status": "draft", "result": result,
            "updated_at": utc_timestamp(),
        })
        record.result = result
        for index, action in enumerate(draft.actions):
            await self._emit(record, "action_generated", action_index=index, action=action.event(index))
        record.status = "completed"
        await self._emit(record, "mission_completed", result=result)

    @staticmethod
    def _current_agent(record: MissionRecord) -> str:
        for event in reversed(record.events):
            if event["type"] == "agent_running":
                return event["agent"]
        return "coordinator"
    
    


mission_runtime = MissionRuntime()