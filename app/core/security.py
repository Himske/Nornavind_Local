import hmac
import re
import secrets

from fastapi import Request
from fastapi.responses import Response


def is_local_request(request: Request) -> bool:
    return (
        request.client is not None
        and request.client.host in {"127.0.0.1", "::1"}
        and request.url.hostname in {"127.0.0.1", "::1", "localhost"}
    )


def media_csrf_token(request: Request) -> str:
    token = request.cookies.get("media_form_csrf", "")
    return token if re.fullmatch(r"[A-Za-z0-9_-]{43}", token) else secrets.token_urlsafe(32)


def set_media_csrf_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        "media_form_csrf", token, httponly=True, samesite="strict", secure=request.url.scheme == "https"
    )


def valid_media_csrf(request: Request, token: object) -> bool:
    cookie = request.cookies.get("media_form_csrf")
    return isinstance(token, str) and bool(cookie) and hmac.compare_digest(token.encode(), cookie.encode())
