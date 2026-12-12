"""Single-origin planning UI and API. No legacy routes or credentials."""
import os

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from planning.api import install

app = FastAPI(title="CrowdPilot Planning", docs_url=None, redoc_url=None)
install(app, demo=os.getenv("PLANNING_SANDBOX") == "true")
app.mount("/", StaticFiles(directory="static", html=True), name="ui")
