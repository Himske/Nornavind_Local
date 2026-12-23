import re
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from app.core.config import get_tmdb_token
from app.core.templates import templates
from app.services.tmdb import get_person_details, get_tmdb_client

router = APIRouter()


@router.get("/actors/{person_id:int}", response_class=HTMLResponse)
async def actor_detail(
    request: Request,
    person_id: Annotated[int, PathParam(gt=0, le=2147483647)],
    client: Annotated[httpx.AsyncClient, Depends(get_tmdb_client)],
    token: Annotated[str | None, Depends(get_tmdb_token)],
    back: Annotated[str, Query(max_length=100)] = "",
) -> HTMLResponse:
    back_url = back if re.fullmatch(r"/(?:movies|tv)/[1-9][0-9]*", back) else "/"
    actor = None
    error = None
    status_code = 200
    if not token or not token.strip():
        error = "TMDB is not configured. Set TMDB_READ_ACCESS_TOKEN on the server."
        status_code = 503
    else:
        try:
            actor = await get_person_details(client, token.strip(), person_id)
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

    return templates.TemplateResponse(
        request,
        "actor_detail.html",
        {"active": "", "actor": actor, "error": error, "back_url": back_url},
        status_code=status_code,
    )
