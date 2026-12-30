from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select, update
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.config import Settings
from app.db.engine import build_engine
from app.db.models import Base, LoginSession, PasswordReset, User
from app.main import create_app
from app.modules.auth.security import now

auth = "/api/v1/auth"
projects = "/api/v1/projects"
password = "correct-horse-battery"
new_password = "correct-battery-horse"
address = "analyst@example.com"
credentials = {"email": address, "password": password}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    settings = Settings(storage_root=tmp_path, secure_cookies=False)
    engine = build_engine(settings)
    schema = "test_" + uuid4().hex
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    engine.dispose()

    @event.listens_for(engine, "connect")
    def use_schema(conn, _):
        conn.autocommit = True
        conn.execute(f'SET search_path TO "{schema}"')
        conn.autocommit = False

    monkeypatch.setattr("app.main.build_engine", lambda _: engine)
    try:
        Base.metadata.create_all(engine)
        with TestClient(
            create_app(settings), headers={"origin": "http://localhost:3000"}
        ) as client:
            yield client
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()


def login(c, data=credentials):
    result = c.post(auth + "/login", json=data)
    assert result.status_code == 200, result.text
    c.headers["x-csrf-token"] = result.json()["csrf_token"]
    return result


def register(c, email=address):
    data = {**credentials, "email": email}
    assert c.post(auth + "/register", json=data).status_code == 201
    return login(c, data)


def test_registration_authentication_logout(client):
    c = client
    assert c.get(projects).status_code == 401
    assert (
        c.post(
            auth + "/register", json={**credentials, "password": "short"}
        ).status_code
        == 422
    )
    response = register(c)
    assert (
        c.post(
            auth + "/register", json={**credentials, "email": address.upper()}
        ).status_code
        == 409
    )
    assert c.get(auth + "/me").json()["email"] == address
    assert c.patch(auth + "/me", json={"name": "Ada"}).json()["name"] == "Ada"
    assert "password" not in response.text
    assert all(
        "HttpOnly" in h
        for h in response.headers.get_list("set-cookie")
        if not h.startswith("dm_csrf")
    )
    with Session(c.app.state.engine) as db:
        assert db.scalar(select(User.password_hash)).startswith("$argon2id$")
        assert db.scalar(select(LoginSession.refresh_hash)) != c.cookies["dm_refresh"]
    assert (
        c.post(
            projects, json={"name": "x"}, headers={"origin": "https://outside.invalid"}
        ).status_code
        == 403
    )
    assert (
        c.post(
            projects, json={"name": "x"}, headers={"x-csrf-token": "invalid"}
        ).status_code
        == 403
    )
    access = c.cookies["dm_access"]
    refresh = c.cookies["dm_refresh"]
    assert c.post(auth + "/logout").status_code == 204
    assert not list(c.cookies)
    assert (
        c.get(auth + "/me", headers={"cookie": "dm_access=" + access}).status_code
        == 401
    )
    assert (
        c.post(
            auth + "/refresh", headers={"cookie": "dm_refresh=" + refresh}
        ).status_code
        == 401
    )


def test_bad_login_and_rate_limit(client):
    register(client)
    for _ in range(7):
        assert (
            client.post(
                auth + "/login", json={**credentials, "password": "incorrect"}
            ).status_code
            == 401
        )
    assert client.post(auth + "/login", json=credentials).status_code == 429


def test_expiry_rotation_and_replay(client):
    c = client
    register(c)
    secret = c.app.state.settings.jwt_secret.get_secret_value()
    token = c.cookies["dm_access"]
    claims = jwt.decode(token, secret, algorithms=["HS256"], audience="datamind-web")
    expired = jwt.encode(
        {**claims, "exp": now() - timedelta(minutes=1)}, secret, algorithm="HS256"
    )
    assert (
        c.get(projects, headers={"cookie": "dm_access=" + expired}).status_code == 401
    )
    previous = c.cookies["dm_refresh"]
    assert c.post(auth + "/refresh", headers={"x-csrf-token": ""}).status_code == 403
    assert c.post(auth + "/refresh").status_code == 200
    assert c.cookies["dm_refresh"] != previous
    assert (
        c.post(
            auth + "/refresh", headers={"cookie": "dm_refresh=" + previous}
        ).status_code
        == 401
    )
    with Session(c.app.state.engine) as db:
        db.execute(update(LoginSession).values(expires_at=now() - timedelta(seconds=1)))
        db.commit()
    assert c.post(auth + "/refresh").status_code == 401
    assert c.get(projects).status_code == 401


def test_password_reset(client, tmp_path):
    c = client
    register(c)

    def forgot(email):
        return c.post(auth + "/forgot-password", json={"email": email}).json()

    assert forgot("nobody@example.com") == forgot(address)

    def link():
        (path,) = list((tmp_path / "outbox").iterdir())
        token = path.read_text().strip().split("#token=")[1]
        path.unlink()
        return {"token": token, "new_password": new_password}

    payload = link()
    with Session(c.app.state.engine) as db:
        assert db.scalar(select(PasswordReset.token_hash)) != payload["token"]
        db.execute(
            update(PasswordReset).values(expires_at=now() - timedelta(minutes=1))
        )
        db.commit()
    assert c.post(auth + "/reset-password", json=payload).status_code == 400
    forgot(address)
    payload = link()
    assert c.post(auth + "/reset-password", json=payload).status_code == 204
    assert c.post(auth + "/reset-password", json=payload).status_code == 400
    assert c.get(projects).status_code == 401
    assert c.post(auth + "/login", json=credentials).status_code == 401
    login(c, {**credentials, "password": new_password})


def test_project_boundaries(client):
    c = client
    register(c)
    data = {"name": "Forecast", "description": "Private"}
    a = c.post(projects, json=data).json()
    assert c.post(projects, json=data).status_code == 409
    assert c.post(projects, json={"name": "  "}).status_code == 422
    url = projects + "/" + a["id"]
    assert (
        c.patch(url, json={"description": "Updated"}).json()["description"] == "Updated"
    )
    sid = c.get(auth + "/sessions").json()["items"][0]["id"]
    register(c, "second@example.com")
    assert c.get(projects).json()["items"] == []
    assert c.delete(auth + "/sessions/" + sid).status_code == 404
    assert c.get(url).status_code == 404
    assert c.patch(url, json={"name": "Taken"}).status_code == 404
    assert c.delete(url).status_code == 404
    assert c.get(projects + "?cursor=" + a["id"]).status_code == 404
    assert c.post(projects, json={**data, "owner_id": a["id"]}).status_code == 422
    b = c.post(projects, json=data).json()
    assert a["id"] != b["id"]
    assert c.delete(projects + "/" + b["id"]).status_code == 204
    login(c)
    assert c.get(url).json()["description"] == "Updated"
    assert c.post(projects, json={"name": "Second"}).status_code == 201
    page = c.get(projects + "?limit=1").json()
    assert (
        c.get(projects + "?cursor=" + page["next_cursor"]).json()["items"][0]["id"]
        == a["id"]
    )


def test_sessions_and_change_password(client):
    c = client
    register(c)
    old = c.cookies["dm_access"]
    login(c)
    sessions = c.get(auth + "/sessions").json()["items"]
    assert len(sessions) == 2
    other = next(s for s in sessions if not s["current"])
    assert c.delete(auth + "/sessions/" + other["id"]).status_code == 204
    assert c.get(projects, headers={"cookie": "dm_access=" + old}).status_code == 401
    payload = {"current_password": password, "new_password": new_password}
    assert (
        c.post(
            auth + "/change-password", json={**payload, "current_password": "wrong"}
        ).status_code
        == 400
    )
    assert c.post(auth + "/change-password", json=payload).status_code == 204
    assert c.get(projects).status_code == 401
    login(c, {**credentials, "password": new_password})


def test_new_reset_invalidates_previous_link_and_all_sessions(client, tmp_path):
    c = client
    register(c)
    first = c.cookies["dm_access"]
    login(c)
    links = []
    for _ in range(2):
        assert (
            c.post(auth + "/forgot-password", json={"email": address}).status_code
            == 202
        )
        (path,) = (tmp_path / "outbox").iterdir()
        assert path.stat().st_mode & 0o077 == 0
        links.append(path.read_text().strip().split("#token=")[1])
        path.unlink()
    for token, status in zip(links, (400, 204), strict=True):
        assert (
            c.post(
                auth + "/reset-password",
                json={"token": token, "new_password": new_password},
            ).status_code
            == status
        )
    assert c.get(projects, headers={"cookie": "dm_access=" + first}).status_code == 401
    assert c.post(auth + "/refresh").status_code == 401
