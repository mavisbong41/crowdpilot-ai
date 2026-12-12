import os
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request, Response

from .access import Identity, resolve, require
from .optimizer import Proposal, solve, current_rates
from .business import explain
from .store import transaction
from .review import register


def private(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/planning", dependencies=[Depends(private)])
Actor = Annotated[Identity, Depends(resolve)]


@router.get("/mode")
def mode(request: Request):
    return {"demo": request.app.state.planning_demo}


@router.get("/session")
def session(actor: Actor, request: Request):
    return {**actor.model_dump(), "demo": request.app.state.planning_demo}


@router.get("/plans")
def recent(actor: Actor, request: Request):
    with transaction(request.app.state.planning_db) as db:
        rows = db.execute(
            "SELECT id,revision,state FROM plans WHERE tenant=? AND venue=? ORDER BY rowid DESC LIMIT 20",
            (actor.tenant, actor.venue),
        )
        return [dict(row) for row in rows]


@router.post("/options")
def options(body: Proposal, actor: Actor):
    require(actor, "planner")
    return solve(body, current_rates())


@router.post("/brief")
async def brief(body: Proposal, actor: Actor, request: Request):
    result = options(body, actor)
    return await explain(result, request.app.state.planning_demo)


register(router, Depends(resolve))


def install(app: FastAPI, *, demo=False, database=None):
    app.state.planning_demo = demo
    app.state.planning_db = database or (
        os.getenv("PLANNING_DEMO_DB", "planning-demo.sqlite3") if demo else os.getenv("PLANNING_DB", "planning.sqlite3")
    )
    app.include_router(router)
