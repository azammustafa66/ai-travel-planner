"""Application factory. Health and documentation work without credentials."""

import sqlite3
from contextlib import ExitStack, asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from langgraph.checkpoint.sqlite import SqliteSaver
from langsmith import Client
from pydantic import ValidationError

from app.api import system, trips
from app.config import Settings
from app.services.providers import Providers
from app.services.trips import Trips

DB = Path(__file__).resolve().parents[1] / 'data' / 'trips.db'


def create_app(*, providers=None, db_path=DB) -> FastAPI:
    """Create an isolated API instance with injectable providers and SQLite storage."""

    @asynccontextmanager
    async def lifespan(app):
        app.state.trips = None
        with ExitStack() as stack:
            try:
                settings = providers.settings if providers else Settings.load()
            except ValidationError:
                # Keep the schema and health check available during local setup.
                # Trip endpoints report 503 until the settings are valid.
                yield
                return
            provider = providers or Providers(
                settings, stack.enter_context(httpx.Client(timeout=45))
            )
            conn = sqlite3.connect(db_path, check_same_thread=False)
            stack.callback(conn.close)
            saver = SqliteSaver(conn)
            saver.setup()
            trace_client = None
            if settings.langsmith_tracing and settings.langsmith_api_key is not None:
                trace_client = Client(
                    api_key=settings.langsmith_api_key.get_secret_value(),
                    hide_inputs=True,
                    hide_outputs=True,
                )
                stack.callback(trace_client.close)
            app.state.trips = Trips(provider, saver, trace_client)
            yield

    app = FastAPI(title='AI Travel Planner', version='0.1.0', lifespan=lifespan)
    app.include_router(system.router)
    app.include_router(trips.router)
    return app
