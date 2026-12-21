"""Public endpoints that work without service credentials."""

from fastapi import APIRouter, Request

router = APIRouter(tags=['System'])


@router.get('/')
async def application_info(request: Request) -> dict[str, str]:
    """Return the same application name and version shown in the API docs."""
    return {'name': request.app.title, 'version': request.app.version}


@router.get('/health')
async def health() -> dict[str, str]:
    """Confirm the API responds without calling external services."""
    return {'status': 'ok'}
