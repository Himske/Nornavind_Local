import logging
import re
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import HTMLResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import get_tmdb_token
from app.core.templates import templates
from app.database.session import get_db
from app.models.actor import Actor, MediaActor
from app.models.media import Media
from app.services.actors import save_person_details
from app.services.tmdb import get_person_details, get_tmdb_client

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/actors/{person_id:int}", response_class=HTMLResponse)
async def actor_detail(
    request: Request,
    person_id: Annotated[int, PathParam(gt=0, le=2147483647)],
    db: Annotated[Session, Depends(get_db)],
    client: Annotated[httpx.AsyncClient, Depends(get_tmdb_client)],
    token: Annotated[str | None, Depends(get_tmdb_token)],
    back: Annotated[str, Query(max_length=100)] = "",
) -> HTMLResponse:
    back_url = back if re.fullmatch(r"/(?:movies|tv)/[1-9][0-9]*", back) else "/"
    actor = None
    media: list[Media] = []
    error = None
    status_code = 200
    try:
        actor = await run_in_threadpool(db.get, Actor, person_id)
        if actor is None or not actor.details_loaded:
            if not token or not token.strip():
                error = "TMDB is not configured. Set TMDB_READ_ACCESS_TOKEN on the server."
                status_code = 503
            else:
                try:
                    person = await get_person_details(client, token.strip(), person_id)
                    actor = await run_in_threadpool(save_person_details, db, person)
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code == 404:
                        error = "This actor was not found on TMDB."
                        status_code = 404
                    else:
                        error = "Actor details are unavailable. Please try again later."
                        status_code = 502
                except (httpx.HTTPError, ValidationError, ValueError):
                    error = "Actor details are unavailable or invalid. Please try again later."
                    status_code = 502
        if error is None:
            statement = (
                select(Media)
                .join(MediaActor, MediaActor.media_id == Media.id)
                .where(MediaActor.actor_id == person_id, Media.media_type.in_(("movie", "tv")))
                .order_by(Media.title, Media.id)
            )
            media = await run_in_threadpool(lambda: list(db.scalars(statement)))
    except SQLAlchemyError:
        await run_in_threadpool(db.rollback)
        logger.exception("Could not load or save actor details")
        actor = None
        error = "Database unavailable. Run migrations and check the server logs."
        status_code = 503

    return templates.TemplateResponse(
        request,
        "actor_detail.html",
        {"active": "", "actor": actor, "media": media, "error": error, "back_url": back_url},
        status_code=status_code,
    )
