"""A transaction covers the version check, state change, receipt and audit row."""
import hashlib
import json
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from .access import require
from .optimizer import Contract, Proposal, current_rates, solve
from .store import audit, scoped, transaction


class Version(Contract):
    revision: int = Field(ge=1)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class Revision(Version):
    proposal: Proposal


class Decision(Version):
    decision: Literal["approved", "rejected"]


def snapshot(proposal):
    quote = solve(proposal, current_rates())
    if not quote["selected"]:
        raise HTTPException(409, "Unresolved constraints require manual review")
    payload = json.dumps({"proposal": proposal.model_dump(), "quote": quote},
                         sort_keys=True, separators=(",", ":"))
    return payload, hashlib.sha256(payload.encode()).hexdigest()


def guard(row, expected, *, refresh=True):
    if expected.revision != row["revision"] or expected.digest != row["digest"]:
        raise HTTPException(409, "Plan changed. Reload the current version")
    if refresh:
        proposal = Proposal.model_validate(json.loads(row["payload"])["proposal"])
        if row["expires"] <= time.time() or snapshot(proposal)[1] != row["digest"]:
            raise HTTPException(409, "Quote expired or changed. Request a new revision")


def view(db, actor, plan_id):
    row = scoped(db, actor, plan_id)
    data = {key: row[key] for key in ("id", "revision", "state", "digest", "expires", "receipt")}
    data["events"] = [dict(event) for event in db.execute(
        "SELECT seq,revision,actor,event,created FROM events WHERE plan_id=? ORDER BY seq", (plan_id,)
    )]
    payload = json.loads(row["payload"])
    if actor.role == "executor":
        data["selected"] = payload["quote"]["selected"]
    else:
        data.update(payload)
    return data


def archive(db, actor, plan_id):
    row = scoped(db, actor, plan_id)
    db.execute("INSERT INTO versions(plan_id,revision,digest,payload) VALUES (?,?,?,?)",
               (plan_id, row["revision"], row["digest"], row["payload"]))
    audit(db, actor, row, "submitted")
    return view(db, actor, plan_id)


def register(router: APIRouter, actor_dependency):
    @router.post("/plans", status_code=201)
    def create(body: Proposal, request: Request, actor=actor_dependency):
        require(actor, "planner")
        payload, digest = snapshot(body)
        plan_id = uuid4().hex
        with transaction(request.app.state.planning_db, True) as db:
            db.execute("""INSERT INTO plans
                (id,tenant,venue,author,revision,state,digest,payload,expires)
                VALUES (?,?,?,?,1,'pending',?,?,?)""",
                       (plan_id, actor.tenant, actor.venue, actor.subject, digest, payload,
                        int(time.time()) + 1800))
            return archive(db, actor, plan_id)

    @router.get("/plans/{plan_id}")
    def read(plan_id: str, request: Request, actor=actor_dependency):
        with transaction(request.app.state.planning_db) as db:
            return view(db, actor, plan_id)

    @router.post("/plans/{plan_id}/revise")
    def revise(plan_id: str, body: Revision, request: Request, actor=actor_dependency):
        require(actor, "planner")
        with transaction(request.app.state.planning_db, True) as db:
            row = scoped(db, actor, plan_id)
            if row["author"] != actor.subject:
                raise HTTPException(403, "Only the author can revise")
            guard(row, body, refresh=False)
            if row["receipt"]:
                raise HTTPException(409, "Completed plan is immutable")
            payload, digest = snapshot(body.proposal)
            db.execute("""UPDATE plans SET revision=revision+1,state='pending',reviewer=NULL,
                       digest=?,payload=?,expires=? WHERE id=?""",
                       (digest, payload, int(time.time()) + 1800, plan_id))
            return archive(db, actor, plan_id)

    @router.post("/plans/{plan_id}/decision")
    def decide(plan_id: str, body: Decision, request: Request, actor=actor_dependency):
        require(actor, "reviewer")
        with transaction(request.app.state.planning_db, True) as db:
            row = scoped(db, actor, plan_id)
            if row["author"] == actor.subject:
                raise HTTPException(403, "Independent review required")
            guard(row, body)
            if row["state"] != "pending":
                raise HTTPException(409, "Decision already recorded")
            db.execute("UPDATE plans SET state=?,reviewer=? WHERE id=?",
                       (body.decision, actor.subject, plan_id))
            audit(db, actor, row, body.decision)
            return view(db, actor, plan_id)

    @router.post("/plans/{plan_id}/simulate")
    def simulate(plan_id: str, body: Version, request: Request, actor=actor_dependency):
        require(actor, "executor")
        with transaction(request.app.state.planning_db, True) as db:
            row = scoped(db, actor, plan_id)
            if actor.subject in (row["author"], row["reviewer"]):
                raise HTTPException(403, "Independent execution required")
            guard(row, body, refresh=not row["receipt"])
            if row["receipt"]:
                return view(db, actor, plan_id)
            if row["state"] != "approved":
                raise HTTPException(409, "An approved revision is required")
            db.execute("UPDATE plans SET state='simulated',receipt=? WHERE id=?",
                       (uuid4().hex, plan_id))
            audit(db, actor, row, "simulated")
            return view(db, actor, plan_id)
