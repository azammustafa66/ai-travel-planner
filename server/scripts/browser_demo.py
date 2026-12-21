"""Serve the fixed Goa example to the browser tests without live credentials."""

from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import uvicorn

from app.config import Settings
from app.main import create_app
from app.services.providers import Providers
from scripts.demo import upstream


def main():
    settings = Settings.load(
        env_file=None,
        gemini_api_key='demo',
        firecrawl_api_key='demo',
        langsmith_tracing=False,
    )
    # Use the real workflow and persistence with isolated, fictional research.
    with (
        TemporaryDirectory() as folder,
        httpx.Client(transport=httpx.MockTransport(upstream)) as http,
    ):
        app = create_app(
            providers=Providers(settings, http),
            db_path=Path(folder) / 'demo.db',
        )
        uvicorn.run(app, host='127.0.0.1', port=8417, log_level='warning')


if __name__ == '__main__':
    main()
