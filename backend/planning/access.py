import hashlib
import json
import os
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field


class Identity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_min_length=1)
    tenant: str
    venue: str
    subject: str
    role: Literal["planner", "reviewer", "executor"]


DEMO = {
    "demo-planner": Identity(tenant="Orchid", venue="Hall A", subject="Mei", role="planner"),
    "demo-reviewer": Identity(tenant="Orchid", venue="Hall A", subject="Alex", role="reviewer"),
    "demo-executor": Identity(tenant="Orchid", venue="Hall A", subject="Sam", role="executor"),
    "demo-other": Identity(tenant="Lotus", venue="Hall B", subject="Lee", role="reviewer"),
}


def resolve(request: Request) -> Identity:
    value = request.headers.get("authorization", "")
    scheme, _, token = value.partition(" ")
    if scheme.lower() != "bearer" or not token or len(token) > 512:
        raise HTTPException(401, "Sign in required")
    if request.app.state.planning_demo:
        actor = DEMO.get(token)
    else:
        # Server-side inventory maps high-entropy credential digests to memberships.
        # Role, venue and tenant never come from a request payload.
        inventory = json.loads(os.getenv("PLANNING_IDENTITIES", "{}"))
        entry = inventory.get(hashlib.sha256(token.encode()).hexdigest())
        actor = Identity.model_validate(entry) if entry else None
    if not actor:
        raise HTTPException(401, "Invalid credential")
    return actor


def require(actor, role):
    if actor.role != role:
        raise HTTPException(403, "Role cannot perform this action")
