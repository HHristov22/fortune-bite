"""ASGI entrypoint for the standalone API."""

from fastapi import APIRouter, Depends, FastAPI

from bootstrap import EXCEPTION_HANDLERS, configure
from config.settings import local
from presentation.dependencies import authenticate, dispatch_after_commit
from presentation.errors import ErrorResponse
from presentation.middleware.observe import observe
from presentation.routers import (
    audio,
    auth,
    draws,
    events,
    feedback,
    groups,
    operations,
)


def create_app() -> FastAPI:
    app = FastAPI(
        title="FortuneBite",
        version="1.0",
        docs_url="/api/docs" if local else None,
        openapi_url="/api/openapi.json" if local else None,
        redoc_url=None,
        responses={"default": {"model": ErrorResponse}},
        exception_handlers=EXCEPTION_HANDLERS,
    )

    configure(app)
    app.middleware("http")(observe)
    app.include_router(operations.router)

    api = APIRouter(
        prefix="/api/v1",
        dependencies=[Depends(authenticate), Depends(dispatch_after_commit)],
        responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    )

    api.include_router(audio.processing)
    api.include_router(auth.router)
    api.include_router(feedback.router)
    api.include_router(groups.router)
    api.include_router(events.router)
    api.include_router(draws.router)
    api.include_router(audio.router)
    app.include_router(api)
    return app


app = create_app()
