from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from hmac import compare_digest, new
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.http import Problem
from app.db.models import LoginSession, User

passwords = PasswordHash.recommended()
dummy = passwords.hash(token_urlsafe(32))
lifetime = timedelta(days=14)


def now():
    return datetime.now(UTC)


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


class Limiter:
    """Single-process sliding window, with a global cap on distinct traffic."""

    def __init__(self):
        self.events = defaultdict(deque)
        self.lock = Lock()

    def check(self, kind: str, identity: str, limit: int = 8):
        with self.lock:
            current = monotonic()
            for key in list(self.events):
                if self.events[key][-1] <= current - 60:
                    del self.events[key]
            for key, maximum in [(kind, 100), (kind + ":" + digest(identity), limit)]:
                queue = self.events[key]
                while queue and queue[0] <= current - 60:
                    queue.popleft()
                if len(queue) >= maximum:
                    raise Problem(
                        429, "rate_limited", "Too many attempts. Try again in a minute."
                    )
                queue.append(current)


def database(request: Request):
    with Session(request.app.state.engine, expire_on_commit=False) as session:
        yield session


DB = Annotated[Session, Depends(database)]


def csrf(settings: Settings, sid: UUID):
    return new(
        settings.jwt_secret.get_secret_value().encode(), f"csrf:{sid}".encode(), sha256
    ).hexdigest()


def verify_csrf(request: Request, sid: UUID):
    if not compare_digest(
        request.headers.get("x-csrf-token", "").encode(),
        csrf(request.app.state.settings, sid).encode(),
    ):
        raise Problem(403, "csrf", "Invalid session verification. Reload the page.")


def sign_in(
    response: Response, settings: Settings, session: LoginSession, refresh: str
):
    expiry = now() + timedelta(minutes=settings.access_minutes)
    claims = {
        "sub": str(session.user_id),
        "sid": str(session.id),
        "exp": expiry,
        "iat": now(),
        "iss": "datamind",
        "aud": "datamind-web",
    }
    access = jwt.encode(
        claims, settings.jwt_secret.get_secret_value(), algorithm="HS256"
    )
    options = {"secure": settings.secure_cookies, "samesite": "strict"}
    response.set_cookie(
        "dm_access",
        access,
        max_age=settings.access_minutes * 60,
        httponly=True,
        path="/api/v1",
        **options,
    )
    ttl = max(1, int((session.expires_at - now()).total_seconds()))
    response.set_cookie(
        "dm_refresh",
        refresh,
        max_age=ttl,
        httponly=True,
        path="/api/v1/auth/refresh",
        **options,
    )
    proof = csrf(settings, session.id)
    response.set_cookie("dm_csrf", proof, max_age=ttl, path="/", **options)
    return {"csrf_token": proof, "expires_at": expiry}


def clear(response: Response):
    for key, path in [
        ("dm_access", "/api/v1"),
        ("dm_refresh", "/api/v1/auth/refresh"),
        ("dm_csrf", "/"),
    ]:
        response.delete_cookie(key, path=path)


def decode(request: Request):
    token = request.cookies.get("dm_access")
    if not token:
        return None
    try:
        claims = jwt.decode(
            token,
            request.app.state.settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            audience="datamind-web",
            issuer="datamind",
            options={"require": ["sub", "sid", "exp", "iat"]},
        )
        return UUID(claims["sub"]), UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        return None


def unauthorized():
    return Problem(401, "unauthorized", "Sign in to continue.")


def current(request: Request, db: DB) -> LoginSession:
    if not request.state.identity:
        raise unauthorized()
    uid, sid = request.state.identity
    if request.scope["type"] == "http" and request.method not in ("GET", "HEAD"):
        verify_csrf(request, sid)
    session = db.scalar(
        select(LoginSession)
        .join(User)
        .where(
            LoginSession.id == sid,
            LoginSession.user_id == uid,
            LoginSession.revoked_at.is_(None),
            LoginSession.expires_at > now(),
            User.disabled_at.is_(None),
        )
    )
    if not session:
        raise unauthorized()
    return session


Active = Annotated[LoginSession, Depends(current)]
