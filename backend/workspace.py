"""Restricted API entrypoint. Deliberately excludes legacy routes and demo credentials."""
from fastapi import FastAPI
from planning.api import install

app = FastAPI(title="CrowdPilot Planning")
install(app)
