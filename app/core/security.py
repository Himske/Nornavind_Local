import hmac

from fastapi import Request


def valid_media_csrf(request: Request, token: object) -> bool:
    cookie = request.cookies.get("media_form_csrf")
    return isinstance(token, str) and bool(cookie) and hmac.compare_digest(token.encode(), cookie.encode())
