from datetime import timedelta
from secrets import token_urlsafe
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.core.http import Problem
from app.db.models import LoginSession, PasswordReset, User
from app.modules.auth.mail import deliver_reset
from app.modules.auth.security import (
    DB,
    Active,
    clear,
    csrf,
    digest,
    dummy,
    lifetime,
    now,
    passwords,
    sign_in,
    unauthorized,
    verify_csrf,
)

router = APIRouter(prefix="/auth", tags=["Identity"])
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f]+$"
    ),
]
Password = Annotated[str, Field(min_length=12, max_length=128)]


class Address(BaseModel, extra="forbid"):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalized(cls, value):
        return value.lower()


class Credentials(Address):
    password: str = Field(min_length=1, max_length=128)


class Registration(Address):
    password: Password
    name: Name = "Analyst"


class Profile(BaseModel, extra="forbid"):
    name: Name


class Change(BaseModel, extra="forbid"):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password


class Reset(BaseModel, extra="forbid"):
    token: str = Field(pattern="^[A-Za-z0-9_-]{43}$")
    new_password: Password


def public(user: User):
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "created_at": user.created_at,
    }


@router.post("/register", status_code=201)
def register(data: Registration, request: Request, db: DB):
    request.app.state.limiter.check("register", data.email)
    user = User(
        email=data.email, name=data.name, password_hash=passwords.hash(data.password)
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        raise Problem(
            409, "email_taken", "An account already uses that email."
        ) from exc
    return public(user)


@router.post("/login")
def login(data: Credentials, request: Request, response: Response, db: DB):
    request.app.state.limiter.check("login", data.email)
    user = db.scalar(select(User).where(User.email == data.email).with_for_update())
    valid = passwords.verify(data.password, user.password_hash if user else dummy)
    if not user or user.disabled_at or not valid:
        raise Problem(401, "credentials", "Incorrect email or password.")
    token = token_urlsafe(48)
    session = LoginSession(
        user_id=user.id,
        refresh_hash=digest(token),
        expires_at=now() + lifetime,
        device=request.headers.get("user-agent", "Unknown browser")[:180],
    )
    db.add(session)
    db.commit()
    return {
        "user": public(user),
        **sign_in(response, request.app.state.settings, session, token),
    }


@router.post("/refresh")
def refresh(request: Request, response: Response, db: DB):
    old = request.cookies.get("dm_refresh")
    if not old:
        raise unauthorized()
    session = db.scalar(
        select(LoginSession)
        .join(User)
        .where(
            LoginSession.refresh_hash == digest(old),
            LoginSession.expires_at > now(),
            LoginSession.revoked_at.is_(None),
            User.disabled_at.is_(None),
        )
        .with_for_update(of=LoginSession)
    )
    if not session:
        raise unauthorized()
    verify_csrf(request, session.id)
    token = token_urlsafe(48)
    session.refresh_hash = digest(token)
    db.commit()
    return sign_in(response, request.app.state.settings, session, token)


@router.post("/logout", status_code=204)
def logout(active: Active, response: Response, db: DB):
    active.revoked_at = now()
    db.commit()
    clear(response)


@router.get("/me")
def me(active: Active, db: DB, request: Request):
    return {
        **public(db.get(User, active.user_id)),
        "csrf_token": csrf(request.app.state.settings, active.id),
    }


@router.patch("/me")
def profile(data: Profile, active: Active, db: DB):
    user = db.get(User, active.user_id)
    user.name = data.name
    db.commit()
    return public(user)


@router.get("/sessions")
def sessions(active: Active, db: DB):
    rows = db.scalars(
        select(LoginSession)
        .where(
            LoginSession.user_id == active.user_id,
            LoginSession.revoked_at.is_(None),
            LoginSession.expires_at > now(),
        )
        .order_by(LoginSession.created_at.desc())
    )
    return {
        "items": [
            {
                "id": s.id,
                "device": s.device,
                "created_at": s.created_at,
                "expires_at": s.expires_at,
                "current": s.id == active.id,
            }
            for s in rows
        ]
    }


@router.delete("/sessions/{sid}", status_code=204)
def revoke(sid: UUID, active: Active, db: DB, response: Response):
    result = db.execute(
        update(LoginSession)
        .where(
            LoginSession.user_id == active.user_id,
            LoginSession.id == sid,
            LoginSession.revoked_at.is_(None),
        )
        .values(revoked_at=now())
    )
    if not result.rowcount:
        raise Problem(404, "missing", "Session not found.")
    db.commit()
    if sid == active.id:
        clear(response)


def invalidate_links(db, uid):
    db.execute(
        update(PasswordReset)
        .where(PasswordReset.user_id == uid, PasswordReset.used_at.is_(None))
        .values(used_at=now())
    )


def replace_password(db, user, password):
    user.password_hash = passwords.hash(password)
    invalidate_links(db, user.id)
    db.execute(
        update(LoginSession)
        .where(LoginSession.user_id == user.id, LoginSession.revoked_at.is_(None))
        .values(revoked_at=now())
    )
    db.commit()


@router.post("/change-password", status_code=204)
def change_password(
    data: Change, active: Active, db: DB, request: Request, response: Response
):
    request.app.state.limiter.check("change", str(active.user_id))
    user = db.get(User, active.user_id, with_for_update=True)
    if not passwords.verify(data.current_password, user.password_hash):
        raise Problem(400, "credentials", "Current password is incorrect.")
    replace_password(db, user, data.new_password)
    clear(response)


@router.post("/forgot-password", status_code=202)
def forgot(data: Address, request: Request, db: DB):
    request.app.state.limiter.check("forgot", data.email, 4)
    user = db.scalar(
        select(User)
        .where(User.email == data.email, User.disabled_at.is_(None))
        .with_for_update()
    )
    if user:
        token = token_urlsafe(32)
        invalidate_links(db, user.id)
        db.add(
            PasswordReset(
                user_id=user.id,
                token_hash=digest(token),
                expires_at=now() + timedelta(minutes=20),
            )
        )
        db.flush()
        deliver_reset(request.app.state.settings, user.email, token)
        db.commit()
    return {"message": "If the account exists, a reset link has been sent."}


@router.post("/reset-password", status_code=204)
def reset(data: Reset, db: DB):
    # Lock the user before checking the link again so concurrent resets serialize.
    key = digest(data.token)
    user = db.scalar(
        select(User)
        .join(PasswordReset)
        .where(PasswordReset.token_hash == key, User.disabled_at.is_(None))
        .with_for_update(of=User)
    )
    if not user or not db.scalar(
        select(PasswordReset.id).where(
            PasswordReset.token_hash == key,
            PasswordReset.used_at.is_(None),
            PasswordReset.expires_at > now(),
        )
    ):
        raise Problem(
            400, "invalid_link", "This link is invalid or expired. Request a new one."
        )
    replace_password(db, user, data.new_password)
