"""Isolate model sessions and project untrusted responses onto explicit contracts."""
import asyncio
import json
from typing import Literal

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel, Field, ConfigDict


class Result(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1, strict=True)


class Zone(Result):
    zone: str
    level: str


class Forecast(Result):
    risk_level: str
    congestion_zones: list[str | Zone] = Field(max_length=50)


class Incident(Result):
    incident_type: str
    severity: str
    location: str
    required_units: list[str]
    actions: list[str]
    escalation_needed: bool
    playbook_found: bool


class Resources(Result):
    security_staff: int = Field(ge=0)
    medical_teams: int = Field(ge=0)
    traffic_controllers: int = Field(ge=0)
    deployment_zone: str
    deployment_priority: str
    deployment_plan: list[str]
    template_found: bool


class Action(Result):
    action: str = Field(max_length=500)
    location: str
    impact: str
    priority: Literal["low", "medium", "high", "critical"] = "medium"

    def event(self, index):
        return dict(action_id=f"ACT-{index + 1:03d}", description=self.action,
                    location=self.location, priority=self.priority, impact=self.impact)


class Draft(Result):
    mission_name: str
    objective: str
    actions: list[Action] = Field(min_length=1, max_length=30)
    deployment_summary: list[str]
    success_criteria: list[str]


async def invoke(agent, payload, schema, mission_id):
    """No previous agent history or write tools are needed for these steps."""
    for attempt in range(3):
        try:
            async with asyncio.timeout(45):
                sessions = InMemorySessionService()
                session = await sessions.create_session(app_name="crowdpilot", user_id=mission_id)
                runner = Runner(agent=agent, app_name="crowdpilot", session_service=sessions)
                message = types.Content(role="user", parts=[types.Part(text=json.dumps(payload))])
                output = ""
                async for event in runner.run_async(
                    user_id=mission_id, session_id=session.id, new_message=message
                ):
                    if event.is_final_response() and event.content:
                        output = "".join(p.text or "" for p in event.content.parts or [] if not p.thought)
                raw = output.strip().removeprefix("```json").removesuffix("```").strip()
                return schema.model_validate_json(raw)
        except Exception as exc:
            if attempt == 2 or getattr(exc, "code", None) not in (429, 503):
                raise
            await asyncio.sleep(2 ** attempt)
