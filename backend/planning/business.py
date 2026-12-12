"""An optional read-only ADK agent selects supporting statements, never amounts."""
import asyncio
import os
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Brief(BaseModel):
    model_config = ConfigDict(extra="forbid")
    emphasis: Literal["coverage", "cost"]
    evidence: Literal["base", "plus"]


def projection(result):
    return {
        "selected": result["selected"],
        "objective": result["reason"],
        "candidates": [{k: item[k] for k in ("id", "headcount", "reserve")}
                       for item in result["options"] if item["feasible"]],
    }


async def explain(result, demo, reference):
    if result["reason"] not in ("min_cost", "reserve"):
        return {"source": "rules", "summary": result["reason"]}
    expected = "cost" if result["reason"] == "min_cost" else "coverage"
    if demo or not os.getenv("PLANNING_MODEL"):
        return {"source": "rules", "summary": expected}
    try:
        from google.adk.agents import LlmAgent
        from services.agent_steps import invoke
        from uuid import uuid4

        agent = LlmAgent(
            name="business_planner", model=os.environ["PLANNING_MODEL"], output_schema=Brief,
            instruction="Cite the selected candidate. Emphasize cost for min_cost and coverage for reserve.",
        )
        async with asyncio.timeout(20):
            answer = await invoke(agent, {**projection(result), "approved_reference": reference}, Brief, uuid4().hex)
        if answer.evidence == result["selected"] and answer.emphasis == expected:
            return {"source": "adk", "summary": answer.emphasis}
    except Exception:
        # The deterministic result remains usable without sending provider text to the client.
        pass
    return {"source": "fallback", "summary": expected}
