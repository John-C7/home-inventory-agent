"""ASGI entry point: `uvicorn lastseen.main:app`."""
from .api import create_app

app = create_app()
