import os
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request, Response

from .access import Identity, resolve
from .store import transaction


def private(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/planning", dependencies=[Depends(private)])
Actor = Annotated[Identity, Depends(resolve)]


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


def install(app: FastAPI, *, demo=False, database=None):
    app.state.planning_demo = demo
    app.state.planning_db = database or (
        "planning-demo.sqlite3" if demo else os.getenv("PLANNING_DB", "planning.sqlite3")
    )
    app.include_router(router)
