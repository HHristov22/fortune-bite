"""Draw and history HTTP endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from domain.services.draws import DrawQueries, DrawService
from presentation.dependencies import DB, User
from presentation.schemas.draws import (
    ArchivedFortune,
    DrawRequest,
    History,
    Personal,
    Result,
)

router = APIRouter(tags=["draws"])


def get_results(request: Request, db: DB) -> DrawQueries:
    return request.app.state.draw_queries(db)


Results = Annotated[DrawQueries, Depends(get_results)]


def get_draws(request: Request, db: DB) -> DrawService:
    return request.app.state.draws(db)


Draws = Annotated[DrawService, Depends(get_draws)]


@router.get("/events/{e}/archive", response_model=list[ArchivedFortune])
def archive(e: UUID, service: Results, user: User):
    return service.archive(e, user["id"])


@router.get("/history", response_model=list[History])
def history(
    service: Results,
    user: User,
    event: UUID | None = None,
    before: UUID | None = None,
    draw: UUID | None = None,
    limit: int = Query(40, ge=1, le=100),
):
    return service.history(
        user["id"], event=event, before=before, draw=draw, limit=limit
    )


@router.get("/events/{e}/me", response_model=Personal)
def mine(e: UUID, service: Results, user: User):
    return service.mine(e, user["id"])


@router.post(
    "/events/{e}/draw", response_model=Result, responses={201: {"model": Result}}
)
def draw(e: UUID, body: DrawRequest, response: Response, service: Draws, user: User):
    result, created = service.draw(e, user["id"], body.request_id)
    if created:
        response.status_code = 201
    return result
